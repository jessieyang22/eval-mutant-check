# eval-mutant-check

How many wrong programs does a coding benchmark accept? This repo answers that for OpenAI's HumanEval (164 Python tasks). It mutates each reference solution one small edit at a time, runs every mutant against the benchmark's own `check()` tests, and then uses the much larger HumanEval+ input set (EvalPlus v0.1.10) as an oracle. A mutant that passes HumanEval but gives a wrong answer on a HumanEval+ input is a wrong program the benchmark would have scored as correct. The repo then picks the fewest extra asserts that close every gap and re-runs to prove they do.

## Why this exists

[Tokenless](https://usetokenless.com) (YC Summer 2026, San Francisco) is an applied research lab that finds flaws in RL environments and evals, with the stated goal of ending reward hacking ([YC profile](https://www.ycombinator.com/companies/tokenless)). Their posts include an audit of 110 reward hacks and grading bugs in Terminal-Bench, DeepSWE, and BFCL, and the EnvCheck auditing tool. A weak test suite is the simplest form of that problem. If an RL environment rewards "passes the tests," every wrong program the tests accept is a policy that gets full reward for a bug. Mutation testing measures that gap directly, with no model in the loop, so it is cheap to run on any environment that ships a reference solution and a grader.

## Results (HumanEval, all 164 tasks)

<!-- numbers:start -->
| Metric | Value |
|---|---|
| Tasks audited | `tasks=164` |
| Single-edit mutants of the reference solutions | `mutants=2038` |
| Mutants that pass the original HumanEval tests | `mutants_accepted=256` (`pct_accepted=12.6`%) |
| ...of those, wrong on at least one HumanEval+ input | `accepted_wrong=86` (`pct_accepted_wrong=33.6`%) |
| ...of those, too slow on HumanEval+ inputs (60 s cap) | `accepted_timeout=20` |
| ...of those, crashed the harness | `accepted_crash=0` |
| ...of those, match HumanEval+ on every input (equivalent, or HumanEval+ also misses) | `accepted_survive_plus=150` |
| Tasks that accept at least one mutant | `tasks_with_accepted_mutant=63` |
| Tasks that accept at least one provably wrong mutant | `tasks_with_accepted_wrong=35` (`pct_tasks_with_accepted_wrong=21.3`% of 164) |
| Extra asserts needed to reject all of those wrong mutants | `asserts_added=47` |
| Wrong mutants rejected once those asserts are added | `killed_after=86` |
| Tasks where the original HumanEval reference disagrees with the HumanEval+ reference | `orig_canonical_disagree_tasks=16` |
| Tasks where the original reference timed out on the full HumanEval+ input set (120 s) | `orig_canonical_timeout_tasks=4` |
<!-- numbers:end -->

Basis for every number. Counts come from `results/mutants.jsonl` (one row per mutant) and `results/tasks.json` (one row per task), collapsed by `evalmut/summarize.py` into `results/summary.json`. Percent accepted is 256 / 2,038. Percent wrong is 86 / 256. Task share is 35 / 164. The 47 asserts and 86 kills come from `results/suggested_tests.json`, which re-runs every wrong mutant against the original tests plus the new asserts, and also checks the HumanEval+ reference still passes them (it does, on all 35 tasks).

### Examples of wrong programs HumanEval scores as correct

Each line is one edit to the reference solution that still passes every original test.

| Task | Edit | Input that exposes it | Right answer | Mutant's answer |
|---|---|---|---|---|
| HumanEval/31 `is_prime` | `if n < 2` to `if n <= 2` | `2` | `True` | `False` |
| HumanEval/0 `has_close_elements` | `distance < threshold` to `<=` | `[1.0, 2.0, 3.0, 4.0, 5.0], 1.0` | `False` | `True` |
| HumanEval/163 `generate_integers` | `range(lower, upper + 1)` to `upper + 2` | `5, 5` | `[]` | `[6]` |
| HumanEval/35 `max_element` | `m = l[0]` to `m = l[1]` | `[100]` | `100` | `IndexError` |
| HumanEval/134 `check_if_last_char_is_a_letter` | `<= 122` to `< 122` | `'Z'` | `True` | `False` |
| HumanEval/81 `numerical_letter_grade` | `gpa > 3.7` to `gpa >= 3.7` | GPA list with `3.7` | `'A-'` | `'A'` |

The full list with the exposing input for each mutant is in `results/mutants.jsonl` (`plus_status == "wrong"`). Most wrong survivors are boundary edits. By operator, 54 of 86 are integer constant shifts of plus or minus one and 17 are comparison swaps like `<` to `<=` (`results/wrong_by_operator.json`).

### The fix is small

`results/suggested_tests.py` lists 47 plain asserts across the 35 tasks, picked by greedy set cover over HumanEval+ inputs (`evalmut/suggest.py`). Appending them to each task's `check()` rejects all 86 wrong mutants, and the HumanEval+ reference solution still passes.

### Reference disagreements

On 16 tasks the original HumanEval reference solution gives a different answer than the HumanEval+ reference on some HumanEval+ inputs (for example `filter_integers` keeps `True` and `False` as integers, and `multiply` mishandles negative numbers). Many of these are inputs the original prompt does not clearly cover, so they are disagreements, not proven bugs. EvalPlus documented and fixed these in their reference. To avoid blaming mutants for the original reference's behavior, mutants are only judged on inputs where the two references agree (`inputs_used_for_mutants` in `results/tasks.json`).

## How it works

1. `evalmut/mutants.py` parses prompt plus reference solution and applies one operator at one site inside the solution body (helper functions in the prompt are never touched). Operators are comparison swaps, arithmetic swaps, augmented-assignment swaps, `and`/`or` swaps, dropping `not`, integer constants plus or minus 1, boolean flips, and `min`/`max` and `any`/`all` swaps. Duplicate and non-compiling mutants are dropped.
2. `evalmut/sandbox.py` runs code in a forked child process with a wall-clock timeout (10 s for HumanEval `check()`, 60 s for the HumanEval+ inputs, 120 s for references).
3. `evalmut/audit.py` computes expected outputs with the HumanEval+ reference, compares with EvalPlus's rules (exact match, `atol` for float tasks, and the root check for `find_zero`), and writes `results/`.
4. `evalmut/suggest.py` builds the minimal extra asserts and verifies them.
5. `evalmut/summarize.py` writes `results/summary.json`, the only source for the table above.

## Run it

```bash
python3 -m evalmut.audit --workers 8     # about 16 minutes on a laptop, writes results/
python3 -m evalmut.suggest               # extra asserts plus verification
python3 -m evalmut.summarize             # results/summary.json
python3 -m pytest -q                     # unit tests plus README-vs-results check
```

Python 3.10+ and pytest. No network access, API keys, or model calls. Data files are in `data/`.

## Limits

- The oracle is HumanEval+. Mutants that match HumanEval+ on every input (150) are either equivalent to the reference or wrong in ways HumanEval+ also misses. This repo does not separate the two, so 86 is a lower bound on accepted-but-wrong mutants.
- Mutants are single edits to the reference. Real model mistakes are often bigger, and those are easier to catch, so the 12.6% acceptance rate is a measure of test sensitivity near the right answer, not a model error rate.
- 20 accepted mutants time out on HumanEval+ inputs. Some are infinite loops and some are only slow. They are not counted as wrong.
- Four original references are too slow on the full HumanEval+ input set to compare (`fib`, `fibfib`, `find_zero`, `intersection`). Mutants on those tasks are judged on every input.
- Generated code is run locally in a child process, not in a container. Only run mutants of trusted reference code with this harness.

## Data and licenses

- `data/HumanEval.jsonl.gz` from [openai/human-eval](https://github.com/openai/human-eval), MIT License (`data/human-eval-LICENSE`).
- `data/HumanEvalPlus-v0.1.10.jsonl.gz` from [evalplus/humanevalplus_release](https://github.com/evalplus/humanevalplus_release) v0.1.10, Apache License 2.0 (`data/evalplus-LICENSE`).

This repo's code is MIT licensed (`LICENSE`). It is an independent project and is not affiliated with Tokenless, OpenAI, or EvalPlus.
