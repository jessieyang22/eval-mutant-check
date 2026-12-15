import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from evalmut import compare, mutants, sandbox  # noqa: E402
from evalmut.suggest import greedy_cover  # noqa: E402

PROMPT = 'def f(xs, t):\n    """doc"""\n'
SOL = "    return sum(1 for x in xs if x < t) + 0\n"
TEST = "def check(candidate):\n    assert candidate([1, 5], 3) == 1\n"


def test_mutants_only_touch_solution_and_are_unique():
    ms = mutants.generate(PROMPT, SOL)
    srcs = [m["source"] for m in ms]
    assert len(srcs) == len(set(srcs))
    assert all('"""doc"""' in s for s in srcs)
    ops = {m["op"] for m in ms}
    assert "cmp:Lt->LtE" in ops and "const:+1" in ops


def test_helper_in_prompt_not_mutated():
    prompt = "def helper(a):\n    return a + 1\n\ndef f(a):\n    \"\"\"d\"\"\"\n"
    ms = mutants.generate(prompt, "    return helper(a)\n")
    assert all("return a + 1" in m["source"] for m in ms)


def test_sandbox_pass_fail_timeout():
    assert sandbox.passes_base_tests(PROMPT + SOL, TEST, "f")
    assert not sandbox.passes_base_tests(PROMPT + "    return 0\n", TEST, "f")
    st, _ = sandbox.run(_loop, (), timeout=1)
    assert st == "timeout"


def _loop():
    while True:
        pass


def test_lt_to_lte_survives_weak_test_but_is_wrong():
    ms = {m["op"]: m["source"] for m in mutants.generate(PROMPT, SOL)}
    weak = ms["cmp:Lt->LtE"]
    assert sandbox.passes_base_tests(weak, TEST, "f")
    st, out = sandbox.outputs(weak, "f", [[[3], 3]])
    assert st == "ok" and out[0] == ("v", 1)  # reference gives 0


def test_compare_rules():
    assert compare.same("x", None, 0.1 + 0.2, 0.3, 0)       # float default atol
    assert not compare.same("x", None, 1, 2, 0)
    assert compare.same("HumanEval/32", [[-1, 1]], 1.0, 1.00001, 0)  # root check
    assert not compare.same("HumanEval/32", [[-1, 1]], 1.0, 2.0, 0)


def test_greedy_cover():
    chosen = greedy_cover({"a": [1, 2], "b": [2, 3], "c": [4]})
    assert set(chosen) == {2, 4}
