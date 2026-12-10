"""Tooltip Mode.

Why the first version did nothing: it waited for Qt's QEvent.ToolTip, which child widgets without mouse tracking never
receive, and most tiles had no explanation text. This version listens for Enter/Leave events (always delivered), shows its
own floating explanation bubble, and resolves text from (1) an explicit `explain` property on the widget or a parent,
(2) the widget type (gauges, bars, chips, nav items, buttons) and (3) a glossary keyed by the visible label.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPoint, QTimer, Qt
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout, QWidget

from rewind.ui import tokens as tk
from rewind.ui.helptext import BUTTON_HELP, GLOSSARY, NAV_HELP, match_glossary
from rewind.ui.tokens import font, u

class Bubble(QFrame):
    def __init__(self):
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(u(18), u(14), u(18), u(14))
        lay.setSpacing(u(4))
        self.title = QLabel()
        self.body = QLabel()
        self.body.setWordWrap(True)
        self.title.setFont(font(17, 700))
        self.body.setFont(font(15, 400))
        lay.addWidget(self.title)
        lay.addWidget(self.body)
        self.setFixedWidth(u(440))
        self.hide_timer = QTimer(self, singleShot=True)
        self.hide_timer.timeout.connect(self.hide)

    def restyle(self) -> None:
        t = tk.T
        self.setStyleSheet(
            f"Bubble{{background:{t.sidebar};border:1px solid {t.accent};border-radius:{u(18)}px;}}"
            f"QLabel{{background:transparent;color:{t.text};}}")
        self.body.setStyleSheet(f"color:{t.text2};background:transparent;")
        self.title.setStyleSheet(f"color:{t.accent};background:transparent;")

    def show_at(self, title: str, text: str, pos: QPoint, auto_hide_ms: int = 0) -> None:
        self.restyle()
        self.title.setText(title)
        self.body.setText(text)
        self.adjustSize()
        screen = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        geo = screen.availableGeometry()
        x = min(pos.x() + u(22), geo.right() - self.width() - 8)
        y = pos.y() + u(26)
        if y + self.height() > geo.bottom() - 8:
            y = pos.y() - self.height() - u(14)
        self.move(max(geo.left() + 8, x), max(geo.top() + 8, y))
        self.show()
        self.raise_()
        if auto_hide_ms:
            self.hide_timer.start(auto_hide_ms)


def auto_explain(w: QWidget):
    """Explanation derived from what the widget is / says. Returns (title, text) or None."""
    name = type(w).__name__
    key = w.property("navkey")
    if key and key in NAV_HELP:
        return NAV_HELP[key]
    if name == "Gauge":
        unit = getattr(w, "unit", "")
        return GLOSSARY.get("celsius") if unit == "Celsius" else GLOSSARY["% load"]
    if name == "ValueBar":
        return match_glossary(getattr(w, "name", ""))
    if name == "SeverityChip":
        return GLOSSARY.get(w.sev.name.lower())
    if isinstance(w, QPushButton):
        t = w.text().lower()
        for k, v in BUTTON_HELP.items():
            if k in t:
                return (w.text().replace("›", "").strip(), v)
    if isinstance(w, QLabel):
        m = match_glossary(w.text())
        if m:
            return m
    return None


class TooltipEngine(QObject):
    def __init__(self, delay_ms: int = 350):
        super().__init__()
        self.enabled = False
        self.bubble = Bubble()
        self.timer = QTimer(self, singleShot=True, interval=delay_ms)
        self.timer.timeout.connect(self._show)
        self._pending: tuple[str, str] | None = None

    def set_enabled(self, on: bool) -> None:
        self.enabled = on
        if not on:
            self._hide()

    @staticmethod
    def resolve(obj: QWidget):
        w = obj
        hops = 0
        while w is not None and hops < 8:
            ex = w.property("explain")
            if ex:
                return ex if isinstance(ex, tuple) else (str(w.property("explain_title") or ""), str(ex))
            a = auto_explain(w)
            if a:
                return a
            w, hops = w.parentWidget(), hops + 1
        return None

    def eventFilter(self, obj, ev):
        if not self.enabled or not isinstance(obj, QWidget):
            return False
        t = ev.type()
        if t == QEvent.Enter:
            res = self.resolve(obj)
            if res:
                self._pending = res
                self.timer.start()
            else:
                self._hide()
        elif t in (QEvent.Leave, QEvent.MouseButtonPress, QEvent.Wheel, QEvent.KeyPress, QEvent.WindowDeactivate):
            self._hide()
        return False

    def _show(self) -> None:
        if self.enabled and self._pending:
            title, text = self._pending
            self.bubble.show_at(title or "What is this?", text, QCursor.pos())

    def _hide(self) -> None:
        self.timer.stop()
        self._pending = None
        self.bubble.hide()

    def announce(self, pos: QPoint) -> None:
        self.bubble.show_at("Tooltip Mode is on",
                            "Hover over any tile, number, button or menu item for a plain-language explanation. Turn it off with the same switch.",
                            pos, 5000)
