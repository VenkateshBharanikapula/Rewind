"""Remove unused imports and stale lint-suppression comments (the bulk of the 262 auto-fixable Ruff findings).

    python scripts/tidy_imports.py [--check]

--check only reports. Skips __init__.py, `from __future__`, and imports carrying `# noqa: F401`.
"""
from __future__ import annotations

import ast
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
STALE = re.compile(r"\s*# noqa: (?:PLC0415|BLE001)(?: - (?P<why>.*))?$")


def used_names(tree: ast.AST) -> set[str]:
    names = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Name):
            names.add(n.id)
        elif isinstance(n, ast.Attribute):
            pass
        elif isinstance(n, ast.Constant) and isinstance(n.value, str):
            names.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", n.value) if len(n.value) < 60 and " " not in n.value.strip() else [])
    return names


def fix(path: pathlib.Path, check: bool) -> int:
    src = path.read_text(encoding="utf-8")
    lines = src.splitlines()
    tree = ast.parse(src)
    used = used_names(tree)
    edits, removed = [], 0
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.ImportFrom) and node.module == "__future__":
                continue
            first = lines[node.lineno - 1]
            if "noqa: F401" in first or "noqa" in lines[node.end_lineno - 1] and "F401" in lines[node.end_lineno - 1]:
                continue
            keep = [a for a in node.names if (a.asname or a.name.split(".")[0]) in used or a.name == "*"]
            if len(keep) == len(node.names):
                continue
            removed += len(node.names) - len(keep)
            indent = re.match(r"\s*", first).group(0)
            if not keep:
                new = []
            else:
                parts = [f"{a.name} as {a.asname}" if a.asname else a.name for a in keep]
                head = f"from {'.' * node.level}{node.module or ''} import " if isinstance(node, ast.ImportFrom) else "import "
                one = f"{indent}{head}{', '.join(parts)}"
                new = [one] if len(one) <= 140 else [f"{indent}{head}("] + [f"{indent}    {p}," for p in parts] + [f"{indent})"]
            edits.append((node.lineno - 1, node.end_lineno, new))
    for start, end, new in sorted(edits, reverse=True):
        lines[start:end] = new
    out = []
    for ln in lines:
        m = STALE.search(ln)
        if m:
            ln = STALE.sub(f"  # {m.group('why')}" if m.group("why") else "", ln)
        ln = ln.replace("# noqa: F401", "# noqa: F401")
        out.append(ln)
    text = "\n".join(out) + "\n"
    if text != src and not check:
        path.write_text(text, encoding="utf-8")
    return removed + (1 if text != src and not removed else 0)


def main() -> None:
    check = "--check" in sys.argv
    total = 0
    for p in sorted(list((ROOT / "src").rglob("*.py")) + list((ROOT / "tests").rglob("*.py")) + list((ROOT / "scripts").glob("*.py"))):
        if p.name == "__init__.py":
            continue
        n = fix(p, check)
        if n:
            print(f"{'would fix' if check else 'fixed'} {p.relative_to(ROOT)}: {n}")
        total += n
    print(f"{total} change(s)")


if __name__ == "__main__":
    main()
