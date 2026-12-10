"""Structured (JSON-lines) rotating logs. Never log secrets or document contents."""
from __future__ import annotations

import json
import logging
import logging.handlers
import re
from pathlib import Path

_SECRET = re.compile(r"(password|passwd|token|secret|api[_-]?key)\s*[=:]\s*\S+", re.I)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "msg": _SECRET.sub(r"\1=<redacted>", record.getMessage()),
        }
        extra = getattr(record, "ctx", None)
        if isinstance(extra, dict):
            payload.update(extra)
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def setup_logging(log_dir: Path | None = None, level: str = "INFO", console: bool = False) -> None:
    root = logging.getLogger("rewind")
    root.setLevel(level.upper())
    for h in list(root.handlers):
        root.removeHandler(h)
    if log_dir is not None:
        fh = logging.handlers.RotatingFileHandler(
            Path(log_dir) / "rewind.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8"
        )
        fh.setFormatter(JsonFormatter())
        root.addHandler(fh)
    if console or log_dir is None:
        ch = logging.StreamHandler()
        ch.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        root.addHandler(ch)
    root.propagate = False


def log_ctx(**kwargs):
    """Usage: log.info('msg', extra=log_ctx(collector='services', ms=12))"""
    return {"ctx": kwargs}
