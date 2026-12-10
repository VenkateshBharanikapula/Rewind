"""Small reusable widgets."""
from __future__ import annotations

from PySide6.QtWidgets import QFrame, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QHeaderView

from rewind.core.constants import Severity


def sev_text(s: Severity) -> str:
    return f"{s.icon} {s.name}"


def h1(text: str) -> QLabel:
    """Page titles now live in the shell header; keep the call sites but render nothing."""
    lab = QLabel(text)
    lab.hide()
    return lab


def muted(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("muted")
    lab.setWordWrap(True)
    return lab


class Card(QFrame):
    def __init__(self, title: str, value: str):
        super().__init__()
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        self.value = QLabel(value)
        self.value.setStyleSheet("font-size:24px;font-weight:600")
        lay.addWidget(self.value)
        lay.addWidget(muted(title))

    def set(self, value: str) -> None:
        self.value.setText(value)


def make_table(headers: list[str]) -> QTableWidget:
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.setSelectionBehavior(QTableWidget.SelectRows)
    t.setAlternatingRowColors(True)
    t.verticalHeader().setVisible(False)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    t.horizontalHeader().setStretchLastSection(True)
    return t


def fill_table(t: QTableWidget, rows: list[list]) -> None:
    t.setSortingEnabled(False)
    t.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            t.setItem(r, c, QTableWidgetItem(str(v)))
    t.resizeColumnsToContents()
    t.setSortingEnabled(True)


class Page(QWidget):
    """Base page: `refresh()` reloads from the service."""

    def __init__(self, svc):
        super().__init__()
        self.svc = svc

    def refresh(self) -> None:  # pragma: no cover
        pass
