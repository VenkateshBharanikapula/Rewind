"""Security and Diagnostics screens."""
from __future__ import annotations

import json

from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QMessageBox, QTabWidget, QVBoxLayout

from rewind.ui.aio import run_query
from rewind.ui.browser import EntityBrowser
from rewind.ui.controls import Btn, PrimaryButton, toast
from rewind.ui.kit import Card, StatusLine, Text
from rewind.ui.screens import Screen
from rewind.ui.tokens import u
from rewind.ui.widgets import fill_table, make_table


class SecurityBrowser(EntityBrowser):
    def __init__(self, svc, open_timeline):
        super().__init__(svc, "security", "security setting", [("value", "Value")], open_timeline, [("weak", "Needs attention")], title="Security")

    def match_extra(self, key, row):
        from rewind.significance.engine import SECURITY_WEAKENING

        return SECURITY_WEAKENING.get(row["key"]) == row["attrs"].get("value")

    def status_of(self, row):
        from rewind.significance.engine import SECURITY_WEAKENING

        return "check this" if SECURITY_WEAKENING.get(row["key"]) == row["attrs"].get("value") else "ok"


class SecurityScreen(Screen):
    title = "Security"

    def __init__(self, svc, open_timeline):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget()
        self.sec = SecurityBrowser(svc, open_timeline)
        self.env = EntityBrowser(svc, "environment", "environment variable", [("scope", "Scope"), ("value", "Value")], open_timeline, title="Environment")
        self.tabs.addTab(self.sec, "Security settings")
        self.tabs.addTab(self.env, "Environment variables")
        lay.addWidget(self.tabs)

    def refresh(self) -> None:
        self.sec.refresh()
        self.env.refresh()


class DiagnosticsScreen(Screen):
    title = "Diagnostics"

    def __init__(self, svc):
        super().__init__()
        self.svc, self._checks = svc, []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        card = Card(28)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(u(26), u(22), u(26), u(22))
        cl.setSpacing(u(12))
        head = QHBoxLayout()
        head.addWidget(Text("Self-check", 26, 700))
        head.addStretch()
        self.btn = PrimaryButton("Run diagnostics")
        self.btn.clicked.connect(self.run)
        self.btn_export = Btn("Export JSON", "secondary", 15)
        self.btn_export.clicked.connect(self._export)
        self.btn_export.setEnabled(False)
        head.addWidget(self.btn_export)
        head.addWidget(self.btn)
        cl.addLayout(head)
        cl.addWidget(Text("Checks every collector on this PC and explains anything that cannot run. It only reads; it takes up to two minutes "
                          "(drivers and scheduled tasks are the slowest).", 15, 400, "text2", wrap=True))
        self.summary = StatusLine("Not run yet", "muted", 18, 700)
        cl.addWidget(self.summary)
        self.table = make_table(["Check", "Status", "Detail", "ms"])
        cl.addWidget(self.table, 1)
        lay.addWidget(card)

    def run(self) -> None:
        self.btn.setText("Running…")
        self.btn.set_busy(True)
        self.summary.set("Running diagnostics…", "blue")

        def done(checks):
            self.btn.set_busy(False)
            self.btn.setText("Run diagnostics")
            self._checks = checks
            self.btn_export.setEnabled(True)
            self._render()

        def err(exc):
            self.btn.set_busy(False)
            self.btn.setText("Run diagnostics")
            self.summary.set(f"Diagnostics failed: {exc}", "red")

        run_query(lambda w: w.doctor(), lambda r: _safe(done, r), lambda e: _safe(err, e), "doctor")

    def _render(self) -> None:
        icon = {"ok": "● OK", "warn": "▲ WARN", "fail": "✕ FAIL", "skip": "– skipped"}
        fill_table(self.table, [[c.name, icon[c.status], c.detail, c.ms or ""] for c in self._checks])
        worst = "fail" if any(c.status == "fail" for c in self._checks) else "warn" if any(c.status == "warn" for c in self._checks) else "ok"
        self.summary.set({"ok": "Everything looks healthy", "warn": "Works, with warnings", "fail": "Problems found"}[worst], {"ok": "green", "warn": "amber", "fail": "red"}[worst])

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save diagnostics", "rewind-diagnostics.json", "*.json")
        if path:
            try:
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump([c.__dict__ for c in self._checks], fh, indent=2)
                toast("Diagnostics saved", "ok")
            except OSError as exc:
                QMessageBox.warning(self, "Rewind", f"Could not save: {exc}")

    def refresh(self) -> None:
        pass


def _safe(fn, arg) -> None:
    try:
        fn(arg)
    except RuntimeError:
        pass
