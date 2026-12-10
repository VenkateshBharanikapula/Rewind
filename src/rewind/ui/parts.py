"""Shared building blocks for the History screens: chips, tabs, expandable change cards, empty states, activity strip."""
from __future__ import annotations

from datetime import datetime, timedelta

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QGuiApplication, QPainter
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from rewind.core.clock import fmt_local
from rewind.core.constants import Severity
from rewind.timeline.engine import TimelineEntry
from rewind.ui import tokens as tk
from rewind.ui.controls import Btn
from rewind.ui.kit import Card, Chevron, PrimaryButton, Text
from rewind.ui.tokens import C, font, u

SEV_ROLE = {Severity.INFO: "muted", Severity.LOW: "blue", Severity.MEDIUM: "amber", Severity.HIGH: "red", Severity.CRITICAL: "red"}

CATEGORY_GROUPS = [
    ("Software", ("application",)), ("Services", ("service",)), ("Startup", ("startup",)), ("Drivers", ("driver",)),
    ("Network", ("network_config", "network_adapter")), ("Tasks", ("scheduled_task",)),
    ("Security", ("security", "environment")), ("System", ("os", "hardware", "storage_volume")),
]


def scroll_area(inner: QWidget) -> QScrollArea:
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QFrame.NoFrame)
    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    sa.setWidget(inner)
    sa.setStyleSheet("QScrollArea{background:transparent;border:none;} QScrollArea > QWidget > QWidget{background:transparent;}")
    return sa


def clear_layout(lay) -> None:
    while lay.count():
        item = lay.takeAt(0)
        w = item.widget()
        if w is not None:
            w.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


class SeverityChip(QFrame):
    """Icon + text label; colour is never the only signal."""

    def __init__(self, sev: Severity):
        super().__init__()
        self.sev = sev
        lay = QHBoxLayout(self)
        lay.setContentsMargins(u(12), u(3), u(14), u(3))
        self.text = Text(f"{sev.icon}  {sev.name}", 13, 700, SEV_ROLE[sev])
        lay.addWidget(self.text)
        self.setFixedHeight(u(28))
        self.restyle()

    def restyle(self) -> None:
        c = C(getattr(tk.T, SEV_ROLE[self.sev]))
        self.setStyleSheet(f"SeverityChip{{background:rgba({c.red()},{c.green()},{c.blue()},38);border-radius:{u(14)}px;}}")
        self.text.restyle()


class RangeTabs(QWidget):
    """Segmented single-choice control built from animated tab buttons."""

    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], default: int = 0, size: float = 16):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(u(8))
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.size = size
        for i, (label, key) in enumerate(options):
            b = Btn(label, "tab", size)
            b.setCheckable(True)
            b.setProperty("key", key)
            b.setAccessibleName(label)
            self.group.addButton(b, i)
            lay.addWidget(b)
            if i == default:
                b.setChecked(True)
        lay.addStretch()
        self.group.buttonClicked.connect(lambda b: self.changed.emit(b.property("key")))

    def current(self) -> str:
        return self.group.checkedButton().property("key")

    def set_current(self, key: str) -> None:
        for b in self.group.buttons():
            if b.property("key") == key:
                b.setChecked(True)

    def restyle(self) -> None:
        self.update()


class ChipBar(QWidget):
    """Multi-select filter chips. Empty selection = everything."""

    changed = Signal()

    def __init__(self, labels: list[str]):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(u(8))
        self.buttons: dict[str, Btn] = {}
        for lab in labels:
            b = Btn(lab, "tab", 13)
            b.setCheckable(True)
            b.toggled.connect(lambda _on: self.changed.emit())
            lay.addWidget(b)
            self.buttons[lab] = b
        lay.addStretch()

    def selected(self) -> set[str]:
        return {k for k, b in self.buttons.items() if b.isChecked()}

    def clear(self) -> None:
        for b in self.buttons.values():
            b.blockSignals(True)
            b.setChecked(False)
            b.blockSignals(False)
        self.changed.emit()

    def restyle(self) -> None:
        self.update()


class StatCard(Card):
    clicked_key = Signal(str)

    def __init__(self, key: str, caption: str, role: str):
        super().__init__(24, clickable=True)
        self.key = key
        self.clicked.connect(lambda: self.clicked_key.emit(self.key))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(u(22), u(14), u(22), u(14))
        lay.setSpacing(0)
        self.value = Text("0", 40, 700, role)
        lay.addWidget(self.value)
        lay.addWidget(Text(caption, 15, 500, "text2"))

    def set(self, n: int) -> None:
        self.value.setText(str(n))


class EmptyState(Card):
    def __init__(self, title: str, text: str, button: str | None = None, on_click=None, role: str = "green"):
        super().__init__(26)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(u(30), u(26), u(30), u(26))
        lay.setSpacing(u(10))
        lay.addWidget(Text(title, 22, 700, role))
        lay.addWidget(Text(text, 16, 400, "text2", wrap=True))
        if button and on_click:
            b = PrimaryButton(button)
            b.clicked.connect(on_click)
            lay.addWidget(b, alignment=Qt.AlignLeft)


class Section(QFrame):
    """Collapsible group header with a count, used by What Changed."""

    def __init__(self, title: str, count: int, expanded: bool = True, role: str = "muted"):
        super().__init__()
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(u(10))
        self.head = QFrame()
        self.head.setCursor(Qt.PointingHandCursor)
        hl = QHBoxLayout(self.head)
        hl.setContentsMargins(u(4), u(4), u(4), u(4))
        self.chev = Chevron("down" if expanded else "right", 22)
        hl.addWidget(self.chev)
        hl.addWidget(Text(f"{title}", 15, 700, role))
        hl.addWidget(Text(f"{count}", 15, 600, "muted"))
        hl.addStretch()
        self.head.mouseReleaseEvent = lambda e: self.toggle()
        self.lay.addWidget(self.head)
        self.body = QWidget()
        self.body_l = QVBoxLayout(self.body)
        self.body_l.setContentsMargins(0, 0, 0, 0)
        self.body_l.setSpacing(u(10))
        self.body.setVisible(expanded)
        self.lay.addWidget(self.body)

    def toggle(self) -> None:
        on = not self.body.isVisible()
        self.body.setVisible(on)
        self.chev.set_direction("down" if on else "right")

    def add(self, w: QWidget) -> None:
        self.body_l.addWidget(w)


class ChangeCard(QFrame):
    """Expandable entry: collapsed = time + chip + title + first line; expanded = every line, WHY and actions."""

    investigate = Signal(object)
    open_timeline = Signal(str)

    def __init__(self, entry: TimelineEntry, reviewed_up_to: int = 10**12, expanded: bool = False, show_date: bool = False):
        super().__init__()
        self.entry = entry
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(f"{entry.severity.name} {entry.title}")
        self._expanded = expanded
        root = QVBoxLayout(self)
        root.setContentsMargins(u(20), u(14), u(20), u(14))
        root.setSpacing(u(8))
        head = QHBoxLayout()
        head.setSpacing(u(14))
        when = fmt_local(entry.ts, "%d %b  %H:%M") if show_date else fmt_local(entry.ts, "%H:%M")
        self.time = Text(when, 17, 700)
        self.time.setMinimumWidth(u(86 if show_date else 56))
        head.addWidget(self.time)
        head.addWidget(SeverityChip(entry.severity))
        head.addWidget(Text(entry.title, 17, 700), 1)
        self.is_new = any((c.id or 0) > reviewed_up_to for c in entry.children)
        if self.is_new:
            new = Text("NEW", 12, 800, "green")
            head.addWidget(new)
        self.chev = Chevron("down" if expanded else "right", 22)
        head.addWidget(self.chev)
        root.addLayout(head)
        lines = entry.detail.splitlines()
        self.summary = Text(lines[0] if lines else "", 15, 400, "text2", wrap=True)
        if len(lines) > 1:
            self.summary.setText(f"{lines[0]}   (+{len(lines) - 1} more)")
        root.addWidget(self.summary)
        self.more = QWidget()
        ml = QVBoxLayout(self.more)
        ml.setContentsMargins(0, u(4), 0, 0)
        ml.setSpacing(u(6))
        for ln in lines[1:] if len(lines) > 1 else []:
            ml.addWidget(Text(ln, 15, 400, "text2", wrap=True))
        for c in entry.children:
            if c.why:
                ml.addWidget(Text("Why this rating: " + c.why, 14, 400, "muted", wrap=True))
        btns = QHBoxLayout()
        if entry.kind != "event":
            b1 = Btn("Investigate from here")
            b1.clicked.connect(lambda: self.investigate.emit(entry.ts))
            btns.addWidget(b1)
        b2 = Btn("Copy")
        b2.clicked.connect(self.copy)
        btns.addWidget(b2)
        btns.addStretch()
        ml.addLayout(btns)
        root.addWidget(self.more)
        self.more.setVisible(expanded)
        self.restyle()

    def copy(self) -> None:
        text = f"{fmt_local(self.entry.ts, '%Y-%m-%d %H:%M')}  [{self.entry.severity.name}] {self.entry.title}\n{self.entry.detail}"
        QGuiApplication.clipboard().setText(text)

    def set_expanded(self, on: bool) -> None:
        self._expanded = on
        self.more.setVisible(on)
        self.chev.set_direction("down" if on else "right")

    def mouseReleaseEvent(self, e):
        child = self.childAt(e.position().toPoint())
        if isinstance(child, QPushButton):
            return
        self.set_expanded(not self._expanded)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.set_expanded(not self._expanded)
        else:
            super().keyPressEvent(e)

    def restyle(self) -> None:
        t = tk.T
        c = C(getattr(t, SEV_ROLE[self.entry.severity]))
        self.setStyleSheet(
            f"ChangeCard{{background:{t.chip};border-radius:{u(22)}px;border-left:{u(5)}px solid rgb({c.red()},{c.green()},{c.blue()});}}"
            f"ChangeCard:focus{{border:1px solid {t.accent};border-left:{u(5)}px solid rgb({c.red()},{c.green()},{c.blue()});}}")
        for w in self.findChildren(Text):
            w.restyle()
        for w in self.findChildren(SeverityChip):
            w.restyle()


class ActivityStrip(QWidget):
    """Mini histogram of activity over the selected range. Click a bar to jump to that time."""

    jump = Signal(object)

    def __init__(self, bins: int = 60):
        super().__init__()
        self.bins = bins
        self.start: datetime | None = None
        self.end: datetime | None = None
        self.counts: list[int] = [0] * bins
        self.sev: list[int] = [0] * bins
        self.setMinimumHeight(u(74))
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Activity overview. Click to jump to a time.")

    def set_data(self, entries: list[TimelineEntry], start: datetime, end: datetime) -> None:
        self.start, self.end = start, end
        self.counts, self.sev = [0] * self.bins, [0] * self.bins
        span = max((end - start).total_seconds(), 1)
        for e in entries:
            i = min(self.bins - 1, max(0, int((e.ts - start).total_seconds() / span * self.bins)))
            self.counts[i] += 1
            self.sev[i] = max(self.sev[i], int(e.severity))
        self.update()

    def mouseReleaseEvent(self, e):
        if self.start and self.end:
            x = max(0.0, min(1.0, e.position().x() / max(self.width(), 1)))
            self.jump.emit(self.start + (self.end - self.start) * x)

    def paintEvent(self, ev):
        t = tk.T
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height() - u(18)
        bw = w / self.bins
        mx = max(max(self.counts), 1)
        for i, n in enumerate(self.counts):
            if not n:
                p.setPen(Qt.NoPen)
                p.setBrush(C(t.track))
                p.drawRoundedRect(QRectF(i * bw + 1, h - u(3), bw - 2, u(3)), 1.5, 1.5)
                continue
            bh = max(u(6), h * n / mx)
            role = SEV_ROLE[Severity(self.sev[i])] if self.sev[i] >= 2 else "green"
            p.setBrush(C(getattr(t, role)))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(QRectF(i * bw + 1, h - bh, bw - 2, bh), 3, 3)
        if self.start and self.end:
            p.setPen(C(t.muted))
            p.setFont(font(13, 500))
            fmt = "%d %b %H:%M" if (self.end - self.start) < timedelta(days=3) else "%d %b"
            p.drawText(QRectF(0, h + u(2), w / 2, u(16)), Qt.AlignLeft, fmt_local(self.start, fmt))
            p.drawText(QRectF(w / 2, h + u(2), w / 2, u(16)), Qt.AlignRight, fmt_local(self.end, fmt))
