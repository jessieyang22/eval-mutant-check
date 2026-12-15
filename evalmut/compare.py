"""Output comparison that mirrors EvalPlus: exact match, or atol for float outputs."""
import math


def _is_floats(x):
    if isinstance(x, float):
        return True
    if isinstance(x, (list, tuple)) and x:
        return all(isinstance(i, float) for i in x)
    return False


def _close(a, b, atol):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        if math.isnan(a) and math.isnan(b):
            return True
        return abs(a - b) <= atol + 1e-07 * abs(b)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_close(x, y, atol) for x, y in zip(a, b))
    return a == b


def poly(xs, x):
    return sum(coeff * math.pow(x, i) for i, coeff in enumerate(xs))


def same(task_id, inp, expected, got, atol):
    """True if `got` is an acceptable output given the reference `expected`."""
    if task_id == "HumanEval/32":  # find_zero: any root is fine
        try:
            return abs(poly(inp[0], got)) <= 1e-4
        except Exception:
            return False
    if atol == 0 and _is_floats(expected):
        atol = 1e-6
    if atol:
        try:
            return _close(got, expected, atol)
        except Exception:
            return False
    try:
        return bool(got == expected)
    except Exception:
        return False
