"""AST mutation operators applied to a reference solution.

Only nodes inside the solution body are mutated (not helper code in the prompt).
Each mutant changes exactly one site with one operator.
"""
import ast
import copy

CMP_SWAP = {
    ast.Lt: [ast.LtE, ast.Gt], ast.LtE: [ast.Lt, ast.GtE],
    ast.Gt: [ast.GtE, ast.Lt], ast.GtE: [ast.Gt, ast.LtE],
    ast.Eq: [ast.NotEq], ast.NotEq: [ast.Eq],
    ast.In: [ast.NotIn], ast.NotIn: [ast.In],
    ast.Is: [ast.IsNot], ast.IsNot: [ast.Is],
}
BIN_SWAP = {
    ast.Add: [ast.Sub], ast.Sub: [ast.Add], ast.Mult: [ast.FloorDiv, ast.Add],
    ast.FloorDiv: [ast.Mult, ast.Mod], ast.Div: [ast.Mult], ast.Mod: [ast.FloorDiv],
    ast.Pow: [ast.Mult],
}
BOOL_SWAP = {ast.And: ast.Or, ast.Or: ast.And}
NAME_SWAP = {"min": "max", "max": "min", "any": "all", "all": "any",
             "True": "False", "False": "True"}


def _sites(tree, first_line):
    """Yield (node_index, operator_name, apply_fn) for every mutable site."""
    nodes = [n for n in ast.walk(tree) if getattr(n, "lineno", 0) > first_line]
    out = []
    for i, n in enumerate(nodes):
        if isinstance(n, ast.Compare):
            for j, op in enumerate(n.ops):
                for new in CMP_SWAP.get(type(op), []):
                    out.append((i, f"cmp:{type(op).__name__}->{new.__name__}",
                                lambda m, j=j, new=new: m.ops.__setitem__(j, new())))
        elif isinstance(n, ast.BinOp) and type(n.op) in BIN_SWAP:
            for new in BIN_SWAP[type(n.op)]:
                out.append((i, f"bin:{type(n.op).__name__}->{new.__name__}",
                            lambda m, new=new: setattr(m, "op", new())))
        elif isinstance(n, ast.AugAssign) and type(n.op) in BIN_SWAP:
            for new in BIN_SWAP[type(n.op)]:
                out.append((i, f"aug:{type(n.op).__name__}->{new.__name__}",
                            lambda m, new=new: setattr(m, "op", new())))
        elif isinstance(n, ast.BoolOp):
            new = BOOL_SWAP[type(n.op)]
            out.append((i, f"bool:{type(n.op).__name__}->{new.__name__}",
                        lambda m, new=new: setattr(m, "op", new())))
        elif isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            out.append((i, "not:drop", "DROP_NOT"))
        elif isinstance(n, ast.Constant) and type(n.value) is int:
            for d in (1, -1):
                out.append((i, f"const:{d:+d}",
                            lambda m, d=d: setattr(m, "value", m.value + d)))
        elif isinstance(n, ast.Constant) and type(n.value) is bool:
            out.append((i, "const:bool-flip",
                        lambda m: setattr(m, "value", not m.value)))
        elif isinstance(n, ast.Name) and n.id in NAME_SWAP and isinstance(n.ctx, ast.Load):
            out.append((i, f"name:{n.id}->{NAME_SWAP[n.id]}",
                        lambda m: setattr(m, "id", NAME_SWAP[m.id])))
    return out


class _DropNot(ast.NodeTransformer):
    def __init__(self, target):
        self.target = target

    def visit_UnaryOp(self, node):
        self.generic_visit(node)
        if node is self.target:
            return node.operand
        return node


def generate(prompt: str, solution: str):
    """Return a list of dicts {op, source} with unique, syntactically new mutants."""
    src = prompt + solution
    tree = ast.parse(src)
    base = ast.unparse(tree)
    first_line = len(prompt.splitlines())
    seen, out = {base}, []
    for idx, op, fn in _sites(tree, first_line):
        t2 = copy.deepcopy(tree)
        nodes = [n for n in ast.walk(t2) if getattr(n, "lineno", 0) > first_line]
        target = nodes[idx]
        if fn == "DROP_NOT":
            t2 = _DropNot(target).visit(t2)
        else:
            fn(target)
        try:
            ast.fix_missing_locations(t2)
            m = ast.unparse(t2)
            compile(m, "<mutant>", "exec")
        except Exception:
            continue
        if m in seen:
            continue
        seen.add(m)
        out.append({"op": op, "line": getattr(target, "lineno", 0) - first_line,
                    "source": m})
    return out
