"""Run untrusted-ish benchmark code in a forked child with a wall-clock timeout."""
import multiprocessing as mp
import random
import sys

_CTX = mp.get_context("fork")


def _child(fn, args, conn):
    sys.setrecursionlimit(10000)
    random.seed(0)
    try:
        res = fn(*args)
        conn.send(("ok", res))
    except BaseException as e:  # noqa: BLE001
        try:
            conn.send(("err", f"{type(e).__name__}: {str(e)[:200]}"))
        except Exception:
            conn.send(("err", type(e).__name__))
    finally:
        conn.close()


def run(fn, args=(), timeout=10.0):
    """Return ("ok", value) | ("err", msg) | ("timeout", None)."""
    parent, child = _CTX.Pipe(duplex=False)
    p = _CTX.Process(target=_child, args=(fn, args, child))
    p.start()
    child.close()
    if parent.poll(timeout):
        try:
            status = parent.recv()
        except EOFError:
            status = ("err", "child died")
    else:
        status = ("timeout", None)
    p.kill()
    p.join()
    parent.close()
    return status


def _base_check(code, entry):
    ns = {}
    exec(code, ns)  # noqa: S102
    ns["check"](ns[entry])
    return True


def passes_base_tests(source, test, entry, timeout=10.0):
    """True iff `source` passes the original HumanEval check()."""
    status, _ = run(_base_check, (source + "\n" + test, entry), timeout)
    return status == "ok"


def _call_all(source, entry, inputs):
    import copy as _c
    ns = {}
    exec(source, ns)  # noqa: S102
    f = ns[entry]
    out = []
    for inp in inputs:
        try:
            out.append(("v", f(*_c.deepcopy(inp))))
        except BaseException as e:  # noqa: BLE001
            out.append(("e", type(e).__name__))
    return out


def outputs(source, entry, inputs, timeout=30.0):
    """Per-input outputs ("v", value) / ("e", exc_name), or a timeout status."""
    return run(_call_all, (source, entry, inputs), timeout)
