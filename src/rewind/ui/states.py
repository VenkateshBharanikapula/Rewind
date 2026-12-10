"""ViewState: one consistent loading / content / empty / error experience for every data screen."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QRectF, QTimer, Qt
from PySide6.QtGui import QPainter, QPainterPath
from PySide6.QtWidgets import QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from rewind.ui import tokens as tk
from rewind.ui.controls import PrimaryButton, Spinner
from rewind.ui.kit import Text
from rewind.ui.tokens import C, u


class _Skeleton(QWidget):
    """Shimmering placeholder rows shown while data loads (only animates while visible)."""

    def __init__(self):
        super().__init__()
        self._phase = 0.0
        self._t = QTimer(self, interval=40)
        self._t.timeout.connect(self._tick)

    def showEvent(self, e):
        self._t.start()

    def hideEvent(self, e):
        self._t.stop()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.03) % 1.0
        self.update()

    def paintEvent(self, ev):
        t = tk.T
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rows, h = max(3, self.height() // u(92)), u(70)
        for i in range(min(rows, 8)):
            path = QPainterPath()
            path.addRoundedRect(QRectF(0, i * u(92), self.width(), h), u(20), u(20))
            c = C(t.chip)
            c.setAlphaF(0.55 + 0.35 * abs(((self._phase + i * 0.12) % 1.0) - 0.5) * 2)
            p.fillPath(path, c)


class _Message(QWidget):
    def __init__(self, role: str):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        lay.setSpacing(u(10))
        self.title = Text("", 24, 700, role)
        self.body = Text("", 16, 400, "text2", wrap=True)
        self.title.setAlignment(Qt.AlignCenter)
        self.body.setAlignment(Qt.AlignCenter)
        self.body.setMaximumWidth(u(720))
        self.button = PrimaryButton("")
        lay.addWidget(self.title)
        lay.addWidget(self.body, alignment=Qt.AlignHCenter)
        lay.addWidget(self.button, alignment=Qt.AlignHCenter)
        self.button.hide()

    def set(self, title: str, text: str, button: str | None, cb: Callable | None) -> None:
        self.title.setText(title)
        self.body.setText(text)
        try:
            self.button.clicked.disconnect()
        except (TypeError, RuntimeError):
            pass
        if button and cb:
            self.button.setText(button)
            self.button.clicked.connect(cb)
            self.button.show()
        else:
            self.button.hide()


class ViewState(QStackedWidget):
    """Wrap a content widget. The loading UI appears only after 150 ms so quick loads never flicker, and existing content
    stays visible while it refreshes."""

    LOADING, CONTENT, EMPTY, ERROR = range(4)

    def __init__(self, content: QWidget):
        super().__init__()
        self.content = content
        loading = QWidget()
        ll = QVBoxLayout(loading)
        ll.setContentsMargins(0, u(8), 0, 0)
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(u(6), 0, 0, 0)
        self.spinner = Spinner(22)
        rl.addWidget(self.spinner)
        rl.addWidget(Text("Loading…", 16, 600, "muted"))
        rl.addStretch()
        ll.addWidget(row)
        ll.addWidget(_Skeleton(), 1)
        self.empty = _Message("text")
        self.error = _Message("red")
        for w in (loading, content, self.empty, self.error):
            self.addWidget(w)
        self.setCurrentIndex(self.CONTENT)
        self._delay = QTimer(self, singleShot=True, interval=150)
        self._delay.timeout.connect(lambda: self.setCurrentIndex(self.LOADING))
        self._has_content = False

    def show_loading(self) -> None:
        if not self._has_content:
            self._delay.start()
            self.spinner.start()

    def show_content(self) -> None:
        self._delay.stop()
        self.spinner.stop()
        self._has_content = True
        self.setCurrentIndex(self.CONTENT)

    def show_empty(self, title: str, text: str, button: str | None = None, cb: Callable | None = None) -> None:
        self._delay.stop()
        self.spinner.stop()
        self._has_content = False
        self.empty.set(title, text, button, cb)
        self.setCurrentIndex(self.EMPTY)

    def show_error(self, text: str, retry: Callable | None = None) -> None:
        self._delay.stop()
        self.spinner.stop()
        self._has_content = False
        self.error.set("Something went wrong", text, "Try again", retry)
        self.setCurrentIndex(self.ERROR)
