"""Small, consistent animation helpers. All durations go through `dur()` so the Animations setting can switch them off."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QVariantAnimation
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

ENABLED = True
FAST, NORMAL, SLOW = 140, 220, 340


def set_enabled(on: bool) -> None:
    global ENABLED
    ENABLED = on


def dur(ms: int) -> int:
    return ms if ENABLED else 0


def make(parent, ms: int = NORMAL, curve=QEasingCurve.OutCubic) -> QVariantAnimation:
    a = QVariantAnimation(parent)
    a.setDuration(dur(ms))
    a.setEasingCurve(curve)
    return a


def fade_in(w: QWidget, ms: int = NORMAL) -> None:
    if not ENABLED:
        return
    eff = QGraphicsOpacityEffect(w)
    w.setGraphicsEffect(eff)
    anim = QPropertyAnimation(eff, b"opacity", w)
    anim.setDuration(ms)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.OutCubic)
    anim.finished.connect(lambda: w.setGraphicsEffect(None))
    anim.start(QPropertyAnimation.DeleteWhenStopped)
    w._fade = anim


def expand(w: QWidget, show: bool, ms: int = NORMAL, on_done=None) -> None:
    """Animate a widget's height open/closed (used by nav groups, cards, sections)."""
    anim = getattr(w, "_expand_anim", None)
    if anim is not None:
        anim.stop()
    if not ENABLED:
        w.setMaximumHeight(16777215 if show else 0)
        w.setVisible(show)
        if on_done:
            on_done()
        return
    if show:
        w.setMaximumHeight(0)
        w.setVisible(True)
        target = max(w.sizeHint().height(), w.minimumSizeHint().height())
    else:
        target = 0
    a = QVariantAnimation(w)
    a.setDuration(ms)
    a.setEasingCurve(QEasingCurve.OutCubic)
    a.setStartValue(w.height() if w.isVisible() else 0)
    a.setEndValue(target)
    a.valueChanged.connect(lambda v: w.setMaximumHeight(int(v)))

    def done():
        w.setMaximumHeight(16777215 if show else 0)
        w.setVisible(show)
        if on_done:
            on_done()

    a.finished.connect(done)
    w._expand_anim = a
    a.start()
