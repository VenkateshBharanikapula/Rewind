"""Import every UI module. Uses lightweight Qt stand-ins when PySide6 is not installed, so broken imports,
misspelled names and bad cross-module references are caught on any machine (it cannot catch layout/visual problems)."""
import importlib
import importlib.util
import sys
import types
import unittest

MODULES = ["tokens", "kit", "shell", "tooltips", "parts", "history", "browser", "snapshots_ui", "investigate", "screens", "screens2",
           "settings_ui", "system_screens", "controls", "icons", "anim", "palettes", "widgets", "background", "aio", "states", "lists",
           "profiling", "app"]


class _Stub:
    """Permissive stand-in: any attribute is a callable returning another stub; instances are callable (decorators like @Slot)."""

    def __init__(self, *a, **k):
        pass

    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        return _Stub()

    def __call__(self, *a, **k):
        return _Stub()

    def __or__(self, o):
        return self

    __add__ = __radd__ = __sub__ = __or__


class _Meta(type):
    def __getattr__(cls, n):
        if n.startswith("__"):
            raise AttributeError(n)
        v = _Meta(n, (_Stub,), {})
        setattr(cls, n, v)
        return v

    def __or__(a, b):
        return a

    __add__ = __radd__ = __sub__ = __or__


class _Mod(types.ModuleType):
    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        c = _Meta(n, (_Stub,), {})
        setattr(self, n, c)
        return c


class UiImportTests(unittest.TestCase):
    def test_all_ui_modules_import(self):
        stubbed = importlib.util.find_spec("PySide6") is None
        saved = {k: v for k, v in sys.modules.items() if k.startswith("rewind.ui")}
        for k in saved:
            del sys.modules[k]
        if stubbed:
            for m in ("PySide6", "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets"):
                sys.modules[m] = _Mod(m)
        try:
            for name in MODULES:
                with self.subTest(name):
                    importlib.import_module(f"rewind.ui.{name}")
        finally:
            for k in [k for k in sys.modules if k.startswith("rewind.ui")]:
                del sys.modules[k]
            sys.modules.update(saved)
            if stubbed:
                for m in ("PySide6", "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets"):
                    sys.modules.pop(m, None)


if __name__ == "__main__":
    unittest.main()
