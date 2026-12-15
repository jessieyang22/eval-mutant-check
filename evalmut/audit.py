"""Mutation audit of HumanEval tests, with HumanEval+ inputs as the oracle.

Pipeline per task:
 1. expected outputs = EvalPlus canonical solution on base + plus inputs
 2. original HumanEval canonical solution checked on the same inputs (reference bugs)
 3. mutants of the original canonical solution
 4. each mutant run on the ORIGINAL HumanEval check(); survivors are accepted
 5. each survivor run on HumanEval+ inputs; any wrong output or exception means
    the benchmark accepted a provably wrong program
Writes results/*.json and results/*.csv.
"""
import argparse
import csv
import gzip
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor

from . import compare, mutants, sandbox

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
RES = os.path.join(ROOT, "results")


def load():
    he = {t["task_id"]: t for t in map(json.loads, gzip.open(os.path.join(DATA, "HumanEval.jsonl.gz")))}
    hp = {t["task_id"]: t for t in map(json.loads, gzip.open(os.path.join(DATA, "HumanEvalPlus-v0.1.10.jsonl.gz")))}
    return he, hp


def first_bad(task_id, inputs, expected, got, atol):
    """Index of the first input where got disagrees with expected, else None."""
    for i, (inp, e, g) in enumerate(zip(inputs, expected, got)):
        if e is None:
            continue  # reference itself failed on this input; skip
        if g[0] == "e" or not compare.same(task_id, inp, e, g[1], atol):
            return i
    return None


def audit_task(args):
    task_id, he_t, hp_t, max_mutants = args
    t0 = time.time()
    entry = he_t["entry_point"]
    inputs = hp_t["base_input"] + hp_t["plus_input"]
    atol = float(hp_t["atol"] or 0)
    rec = {"task_id": task_id, "entry_point": entry, "n_inputs": len(inputs)}

    ref_src = hp_t["prompt"] + hp_t["canonical_solution"]
    st, ref = sandbox.outputs(ref_src, entry, inputs, timeout=120)
    if st != "ok":
        rec["error"] = f"reference {st}"
        return rec, []
    expected = [v if k == "v" else None for k, v in ref]
    rec["ref_errors"] = sum(1 for e in expected if e is None)

    # original HumanEval canonical vs EvalPlus inputs
    orig_src = he_t["prompt"] + he_t["canonical_solution"]
    st, got = sandbox.outputs(orig_src, entry, inputs, timeout=120)
    if st == "ok":
        bad = first_bad(task_id, inputs, expected, got, atol)
        n_bad = sum(1 for i in range(len(inputs)) if expected[i] is not None and
                    (got[i][0] == "e" or not compare.same(task_id, inputs[i], expected[i], got[i][1], atol)))
        rec["orig_canonical_wrong_inputs"] = n_bad
        rec["orig_canonical_example"] = None if bad is None else repr(inputs[bad])[:300]
        if bad is not None:
            rec["orig_canonical_expected"] = repr(expected[bad])[:200]
            rec["orig_canonical_got"] = repr(got[bad][1])[:200]
        # Mutants are made from the ORIGINAL solution, so only judge them on inputs
        # where the original solution and the HumanEval+ reference agree.
        for i in range(len(inputs)):
            if expected[i] is not None and (got[i][0] == "e" or not compare.same(
                    task_id, inputs[i], expected[i], got[i][1], atol)):
                expected[i] = None
        rec["inputs_used_for_mutants"] = sum(e is not None for e in expected)
    else:
        rec["orig_canonical_wrong_inputs"] = -1  # original too slow / crashed on the full input set
        rec["orig_canonical_example"] = f"status {st}"
        rec["inputs_used_for_mutants"] = sum(e is not None for e in expected)
    rec["orig_canonical_passes_base"] = sandbox.passes_base_tests(
        orig_src, he_t["test"] + f"\n", entry)

    muts = mutants.generate(he_t["prompt"], he_t["canonical_solution"])[:max_mutants]
    rec["n_mutants"] = len(muts)
    rows = []
    for k, m in enumerate(muts):
        row = {"task_id": task_id, "mutant": k, "op": m["op"], "line": m["line"]}
        row["passes_base"] = sandbox.passes_base_tests(m["source"], he_t["test"], entry, timeout=10)
        row["plus_status"] = ""
        row["kill_input"] = ""
        if row["passes_base"]:
            st, got = sandbox.outputs(m["source"], entry, inputs, timeout=60)
            if st == "timeout":
                row["plus_status"] = "timeout"
            elif st != "ok":
                row["plus_status"] = "crash"
            else:
                bad = first_bad(task_id, inputs, expected, got, atol)
                if bad is None:
                    row["plus_status"] = "survives_plus"
                else:
                    row["plus_status"] = "wrong"
                    row["kill_input"] = repr(inputs[bad])[:300]
                    row["kill_index"] = bad
                    row["expected"] = repr(expected[bad])[:200]
                    row["got"] = repr(got[bad][1])[:200]
                    row["killers"] = [i for i in range(len(inputs)) if expected[i] is not None and
                                      (got[i][0] == "e" or not compare.same(task_id, inputs[i], expected[i], got[i][1], atol))]
            row["source"] = m["source"]
        rows.append(row)
    rec["seconds"] = round(time.time() - t0, 1)
    return rec, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", type=int, default=164)
    ap.add_argument("--max-mutants", type=int, default=400)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    he, hp = load()
    ids = list(he)[: a.tasks]
    jobs = [(i, he[i], hp[i], a.max_mutants) for i in ids]
    tasks, rows = [], []
    with ProcessPoolExecutor(a.workers) as ex:
        for rec, rr in ex.map(audit_task, jobs):
            tasks.append(rec)
            rows.extend(rr)
            print(rec["task_id"], rec.get("n_mutants"), rec.get("seconds"), flush=True)
    os.makedirs(RES, exist_ok=True)
    tasks.sort(key=lambda r: int(r["task_id"].split("/")[1]))
    with open(os.path.join(RES, "tasks.json"), "w") as f:
        json.dump(tasks, f, indent=1)
    with open(os.path.join(RES, "mutants.jsonl"), "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print("wrote", len(tasks), "tasks,", len(rows), "mutants")


if __name__ == "__main__":
    main()
