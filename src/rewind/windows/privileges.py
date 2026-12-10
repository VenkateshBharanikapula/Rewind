import sys


def is_admin() -> bool:
    if sys.platform != "win32":
        import os

        return hasattr(os, "geteuid") and os.geteuid() == 0
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False
