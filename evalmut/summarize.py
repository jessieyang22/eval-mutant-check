"""Collapse results/ into results/summary.json (the numbers the README quotes)."""
import json
import os
from collections import Counter

from .audit import RES


def main():
    tasks = json.load(open(os.path.join(RES, "tasks.json")))
    rows = [json.loads(l) for l in open(os.path.join(RES, "mutants.jsonl"))]
    sug = json.load(open(os.path.join(RES, "suggested_tests.json")))["summary"]
    st = Counter(r["plus_status"] for r in rows if r["passes_base"])
    n = len(rows)
    passed = sum(r["passes_base"] for r in rows)
    wrong_tasks = {r["task_id"] for r in rows if r["plus_status"] == "wrong"}
    surv_tasks = {r["task_id"] for r in rows if r["passes_base"]}
    s = {
        "tasks": len(tasks),
        "mutants": n,
        "mutants_accepted": passed,
        "pct_accepted": round(100 * passed / n, 1),
        "accepted_wrong": st["wrong"],
        "accepted_timeout": st["timeout"],
        "accepted_crash": st["crash"],
        "accepted_survive_plus": st["survives_plus"],
        "pct_accepted_wrong": round(100 * st["wrong"] / passed, 1),
        "tasks_with_accepted_mutant": len(surv_tasks),
        "tasks_with_accepted_wrong": len(wrong_tasks),
        "pct_tasks_with_accepted_wrong": round(100 * len(wrong_tasks) / len(tasks), 1),
        "orig_canonical_disagree_tasks": sum(1 for t in tasks if t.get("orig_canonical_wrong_inputs", 0) > 0),
        "orig_canonical_timeout_tasks": sum(1 for t in tasks if t.get("orig_canonical_wrong_inputs", 0) < 0),
        "asserts_added": sug["asserts_added"],
        "killed_after": sug["killed_after"],
    }
    with open(os.path.join(RES, "summary.json"), "w") as f:
        json.dump(s, f, indent=1)
    by_op = Counter(r["op"].split(":")[0] for r in rows if r["plus_status"] == "wrong")
    with open(os.path.join(RES, "wrong_by_operator.json"), "w") as f:
        json.dump(dict(by_op.most_common()), f, indent=1)
    print(json.dumps(s, indent=1))


if __name__ == "__main__":
    main()
