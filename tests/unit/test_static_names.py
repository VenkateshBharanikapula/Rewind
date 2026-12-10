"""Undefined-name check over the whole code base (a poor-man's pyflakes). It caught two real bugs while the UI was being
refactored: helpers swallowed by a text replacement and an import removed as 'unused'. Runs without any Qt."""
import ast
import builtins
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


def undefined(path: pathlib.Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    defined = set(dir(builtins)) | {"__file__"}
    for n in ast.walk(tree):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            defined.update((a.asname or a.name).split(".")[0] for a in n.names)
        elif isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            defined.add(n.name)
        elif isinstance(n, ast.arg):
            defined.add(n.arg)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            defined.add(n.id)
        elif isinstance(n, ast.ExceptHandler) and n.name:
            defined.add(n.name)
    return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in defined}


class StaticNameTests(unittest.TestCase):
    def test_no_undefined_names_anywhere(self):
        problems = {}
        for folder in ("src", "tests", "scripts"):
            for f in sorted((ROOT / folder).rglob("*.py")):
                missing = undefined(f)
                if missing:
                    problems[str(f.relative_to(ROOT))] = sorted(missing)
        self.assertEqual(problems, {})


if __name__ == "__main__":
    unittest.main()
