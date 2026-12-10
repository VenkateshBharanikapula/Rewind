"""Painted components that reproduce the reference UI kit: cards, ring gauges, dots, bars, toggles, charts."""
from __future__ import annotations

import math
from typing import Sequence

from PySide6.QtCore import (
    QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal,
)
from PySide6.QtGui import QPixmap, QColor, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QAbstractButton, QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from rewind.ui import tokens as tk
from rewind.ui.controls import ArrowButton, Btn, PrimaryButton, Spinner  # noqa: F401
from rewind.ui.tokens import C, font, u


def _t():
    return tk.T


def label(text: str, size: float = 16, weight: int = 400, color: str | None = None, wrap: bool = False) -> QLabel:
    lab = QLabel(text)
    lab.setFont(font(size, weight))
    lab.setProperty("role", color or "text")
    lab.setWordWrap(wrap)
    return lab


class Text(QLabel):
    """QLabel whose colour follows the active palette (role = text|text2|muted|faint|green|red|blue)."""

    def __init__(self, text: str = "", size: float = 16, weight: int = 400, role: str = "text", wrap: bool = False):
        super().__init__(text)
        self._role = role
        self.setFont(font(size, weight))
        self.setWordWrap(wrap)
        # Colour comes from ONE global rule per role (QLabel[role="muted"] {...} in tokens.stylesheet). Per-label
        # setStyleSheet() creates a style object per widget and re-polishes it, which is very slow with hundreds of labels.
        self.setProperty("role", role)

    def restyle(self) -> None:  # palette changes rebuild the UI; nothing to do (kept for API compatibility)
        pass

    def set_role(self, role: str) -> None:
        if role == self._role:
            return
        self._role = role
        self.setProperty("role", role)
        self.style().unpolish(self)
        self.style().polish(self)


class Card(QFrame):
    """Rounded gradient card with a hairline border. `deep=True` is the near-black art card."""

    clicked = Signal()

    def __init__(self, radius: float = 28, deep: bool = False, art: str | None = None, clickable: bool = False):
        super().__init__()
        self.radius, self.deep, self.art, self._hover = radius, deep, art, 0.0
        self._clickable = clickable
        self.setAttribute(Qt.WA_Hover, True)
        self._anim = QVariantAnimation(self, duration=160)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.valueChanged.connect(lambda v: (setattr(self, "_hover", float(v)), self.update()))
        if clickable:
            self.setCursor(Qt.PointingHandCursor)

    def enterEvent(self, e):
        self._anim.setDirection(QVariantAnimation.Forward)
        self._anim.start()

    def leaveEvent(self, e):
        self._anim.setDirection(QVariantAnimation.Backward)
        self._anim.start()

    def mouseReleaseEvent(self, e):
        if self._clickable and e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()

    _cache: "dict[tuple, QPixmap]" = {}

    def _background(self) -> QPixmap:
        """Gradient + art rendered once per (size, theme) and reused; hover animation only redraws the 1px border."""
        t = _t()
        dpr = self.devicePixelRatioF()
        key = (self.width(), self.height(), self.radius, self.deep, self.art, id(t), dpr)
        pm = Card._cache.get(key)
        if pm is None:
            if len(Card._cache) > 96:
                Card._cache.clear()
            pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            path = QPainterPath()
            path.addRoundedRect(r, u(self.radius), u(self.radius))
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            a, b = (t.card_deep, t.card_deep) if self.deep else (t.card_a, t.card_b)
            g.setColorAt(0, C(a))
            g.setColorAt(1, C(b))
            p.fillPath(path, g)
            if self.art:
                p.setClipPath(path)
                ArtPainter.paint(p, r, self.art)
            p.end()
            Card._cache[key] = pm
        return pm

    def paintEvent(self, ev):
        t = _t()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, u(self.radius), u(self.radius))
        p.drawPixmap(0, 0, self._background())
        border = C(t.border)
        if self._hover:
            border = C(t.nav_active_border)
            border.setAlphaF(0.25 + 0.5 * self._hover)
        p.setPen(QPen(border, 1))
        p.drawPath(path)


class ArtPainter:
    """Procedural versions of the reference's decorative artwork (the original raster art is not reproducible)."""

    @staticmethod
    def paint(p: QPainter, r: QRectF, kind: str) -> None:
        if kind == "tunnel":
            ArtPainter.tunnel(p, r)
        elif kind in ("dots-wave", "dots-orange", "dots-grid"):
            ArtPainter.dots(p, r, kind)

    @staticmethod
    def tunnel(p: QPainter, r: QRectF) -> None:
        c = QPointF(r.center().x() + r.width() * 0.12, r.center().y() + r.height() * 0.02)
        p.save()
        for i in range(26):
            s = r.height() * (0.50 - i * 0.017)
            ang = 12 + i * 3.2
            col = C(_t().art_a)
            col.setAlphaF(max(0.05, 0.34 - i * 0.011))
            p.setPen(QPen(col, 0.9))
            p.save()
            p.translate(c)
            p.rotate(ang)
            p.drawRect(QRectF(-s, -s, 2 * s, 2 * s))
            p.restore()
        p.restore()

    @staticmethod
    def dots(p: QPainter, r: QRectF, kind: str) -> None:
        p.save()
        step = max(5.0, u(9))
        cols, rows = int(r.width() / step), int(r.height() / step)
        warm = kind == "dots-orange"
        for i in range(cols):
            for j in range(rows):
                x, y = r.left() + i * step, r.top() + j * step
                nx, ny = i / max(cols, 1), j / max(rows, 1)
                if kind == "dots-grid":
                    a = max(0.0, 0.18 - abs(nx - 0.62) * 0.3) * (1 - ny * 0.4)
                    off = 0.0
                else:
                    off = math.sin(nx * 7 + ny * 3) * step * 1.6
                    d = abs(ny - (0.55 + 0.25 * math.sin(nx * 5))) if not warm else abs(nx - (0.78 + 0.1 * math.sin(ny * 6)))
                    a = max(0.0, 0.5 - d * 1.6) * (0.4 + 0.6 * (nx if not warm else 1 - abs(nx - 0.8)))
                if a <= 0.02:
                    continue
                col = C(_t().art_warm if warm else _t().art_b)
                col.setAlphaF(min(0.55, a))
                p.setPen(Qt.NoPen)
                p.setBrush(col)
                p.drawEllipse(QPointF(x + off * 0.3, y + off), 0.9, 0.9)
        p.restore()


class Dot(QWidget):
    def __init__(self, role: str = "green", d: float = 18):
        super().__init__()
        self.role = role
        self.setFixedSize(u(d), u(d))

    def set_role(self, role: str) -> None:
        self.role = role
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = C(getattr(_t(), self.role))
        glow = QRadialGradient(QPointF(self.width() / 2, self.height() / 2), self.width() / 2)
        gc = QColor(c)
        gc.setAlphaF(0.35)
        glow.setColorAt(0.5, gc)
        gc.setAlphaF(0)
        glow.setColorAt(1, gc)
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(self.rect())
        p.setBrush(c)
        d = self.width() * 0.62
        p.drawEllipse(QRectF((self.width() - d) / 2, (self.height() - d) / 2, d, d))


def status_for(percent: float | None) -> tuple[str, str]:
    if percent is None:
        return "Unavailable", "muted"
    if percent < 85:
        return "Optimal", "green"
    if percent < 95:
        return "High load", "amber"
    return "Critical", "red"


class StatusLine(QWidget):
    """● Optimal"""

    def __init__(self, text: str = "Optimal", role: str = "green", size: float = 20, weight: int = 600):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(u(12))
        self.dot = Dot(role)
        self.text = Text(text, size, weight)
        lay.addWidget(self.dot)
        lay.addWidget(self.text)
        lay.addStretch()

    def set(self, text: str, role: str) -> None:
        self.text.setText(text)
        self.dot.set_role(role)


class Gauge(QWidget):
    """270° ring that starts bottom-left and sweeps clockwise, with a knob at the value end."""

    def __init__(self, diameter: float = 150, stroke: float = 11, unit: str = "Celsius", suffix: str = "°",
                 big: float = 32, small: float = 15):
        super().__init__()
        self.setFixedSize(u(diameter), u(diameter))
        self.stroke, self.unit, self.suffix, self.big, self.small = stroke, unit, suffix, big, small
        self._value = 0.0       # 0..1 fill
        self._target = -1.0
        self._shown = "--"
        self._anim = QVariantAnimation(self, duration=650)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(lambda v: (setattr(self, "_value", float(v)), self.update()))

    def set(self, frac: float, shown: str | None = None, unit: str | None = None) -> None:
        frac = max(0.0, min(1.0, frac))
        new_shown = shown if shown is not None else f"{frac * 100:.0f}"
        if unit is not None:
            self.unit = unit
        if new_shown == self._shown and abs(frac - self._target) < 0.004:
            return                      # unchanged: no animation, no repaint (this runs every second)
        self._shown, self._target = new_shown, frac
        self._anim.stop()
        self._anim.setStartValue(self._value)
        self._anim.setEndValue(frac)
        self._anim.start()

    def paintEvent(self, ev):
        t = _t()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = u(self.stroke)
        rect = QRectF(self.rect()).adjusted(w, w, -w, -w)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(C(t.gauge_track), w, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(rect, 225 * 16, -270 * 16)
        if self._value > 0.001:
            p.setPen(QPen(C(t.blue), w, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(rect, 225 * 16, int(-270 * 16 * self._value))
            ang = math.radians(225 - 270 * self._value)
            r = rect.width() / 2
            kx, ky = rect.center().x() + r * math.cos(ang), rect.center().y() - r * math.sin(ang)
            p.setPen(Qt.NoPen)
            p.setBrush(C(t.knob if t.dark else t.blue))
            p.drawEllipse(QPointF(kx, ky), w * 0.22, w * 0.22)
        p.setPen(C(t.text))
        p.setFont(font(self.big, 700))
        p.drawText(QRectF(0, self.height() * 0.30, self.width(), self.height() * 0.28), Qt.AlignCenter,
                   f"{self._shown}{self.suffix}")
        p.setPen(C(t.muted))
        p.setFont(font(self.small, 400))
        p.drawText(QRectF(0, self.height() * 0.54, self.width(), self.height() * 0.16), Qt.AlignCenter, self.unit)


class ValueBar(QWidget):
    """Thin progress bar with label on the left and value on the right, as in the 'Utilization 87%' rows."""

    def __init__(self, name: str, size: float = 17, bar_h: float = 7, show_value: bool = True):
        super().__init__()
        self.name, self.size, self.bar_h, self.show_value = name, size, bar_h, show_value
        self._frac, self._text = 0.0, "--"
        self.setFixedHeight(u(size * 2.35 + bar_h))
        self._anim = QVariantAnimation(self, duration=500)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(lambda v: (setattr(self, "_frac", float(v)), self.update()))

    def set(self, frac: float, text: str) -> None:
        frac = max(0.0, min(1.0, frac))
        if text == self._text and abs(frac - self._frac) < 0.004:
            return
        self._text = text
        self._anim.stop()
        self._anim.setStartValue(self._frac)
        self._anim.setEndValue(max(0.0, min(1.0, frac)))
        self._anim.start()

    def paintEvent(self, ev):
        t = _t()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        top = u(self.size * 1.25)
        p.setFont(font(self.size, 400))
        p.setPen(C(t.text2))
        p.drawText(QRectF(0, 0, self.width(), top), Qt.AlignLeft | Qt.AlignVCenter, self.name)
        if self.show_value:
            p.setFont(font(self.size, 600))
            p.setPen(C(t.text))
            p.drawText(QRectF(0, 0, self.width(), top), Qt.AlignRight | Qt.AlignVCenter, self._text)
        h = u(self.bar_h)
        y = self.height() - h - u(2)
        p.setPen(Qt.NoPen)
        p.setBrush(C(t.track))
        p.drawRoundedRect(QRectF(0, y, self.width(), h), h / 2, h / 2)
        p.setBrush(C(t.fill))
        p.drawRoundedRect(QRectF(0, y, self.width() * self._frac, h), h / 2, h / 2)


class Toggle(QAbstractButton):
    def __init__(self, checked: bool = False):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(u(58), u(34))
        self._pos = 1.0 if checked else 0.0
        self._anim = QVariantAnimation(self, duration=140)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(lambda v: (setattr(self, "_pos", float(v)), self.update()))
        self.toggled.connect(self._go)

    def _go(self, on: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def paintEvent(self, ev):
        t = _t()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        off, on = C(t.toggle_off), C(t.accent)
        mix = QColor(int(off.red() + (on.red() - off.red()) * self._pos), int(off.green() + (on.green() - off.green()) * self._pos),
                     int(off.blue() + (on.blue() - off.blue()) * self._pos))
        p.setPen(Qt.NoPen)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, mix.darker(130) if self._pos > 0.5 else mix)
        g.setColorAt(1, mix)
        p.setBrush(g)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        d = r.height() - u(8)
        x = r.left() + u(4) + (r.width() - d - u(8)) * self._pos
        p.setBrush(C(t.knob))
        p.drawEllipse(QRectF(x, r.top() + u(4), d, d))


class Chevron(QWidget):
    def __init__(self, direction: str = "right", size: float = 22):
        super().__init__()
        self.direction = direction
        self.setFixedSize(u(size), u(size))

    def set_direction(self, d: str) -> None:
        self.direction = d
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(C(_t().text2), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        c, s = self.rect().center(), self.width() * 0.17
        pts = {"right": [(-s, -2 * s), (s, 0), (-s, 2 * s)], "left": [(s, -2 * s), (-s, 0), (s, 2 * s)],
               "down": [(-2 * s, -s), (0, s), (2 * s, -s)], "up": [(-2 * s, s), (0, -s), (2 * s, s)]}[self.direction]
        path = QPainterPath(QPointF(c.x() + pts[0][0], c.y() + pts[0][1]))
        for x, y in pts[1:]:
            path.lineTo(c.x() + x, c.y() + y)
        p.drawPath(path)


# ----------------------------------------------------------------- charts

def _smooth_path(pts: list[QPointF]) -> QPainterPath:
    path = QPainterPath(pts[0])
    for i in range(1, len(pts)):
        mid = QPointF((pts[i - 1].x() + pts[i].x()) / 2, (pts[i - 1].y() + pts[i].y()) / 2)
        path.quadTo(pts[i - 1], mid)
    path.lineTo(pts[-1])
    return path


class AreaChart(QWidget):
    """Smooth line + gradient fill (network graph in purple, CPU live view in blue)."""

    def __init__(self, role: str = "purple", grid: bool = False, y_labels: bool = False, vmax: float | None = None,
                 bars: bool = False):
        super().__init__()
        self.role, self.grid, self.y_labels, self.vmax, self.bars_on = role, grid, y_labels, vmax, bars
        self.values: list[float] = []
        self.bars: list[float] = []
        self.setMinimumHeight(u(90))

    def set_values(self, values: Sequence[float], bars: Sequence[float] | None = None) -> None:
        self.values = list(values)
        if bars is not None:
            self.bars = list(bars)
        self.update()

    def paintEvent(self, ev):
        t = _t()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        left = u(56) if self.y_labels else 0
        r = QRectF(left, u(8), self.width() - left, self.height() - u(16))
        vmax = self.vmax or max(max(self.values, default=1.0), 1e-9) * 1.15
        if self.grid:
            p.setFont(font(15, 500))
            for i in range(6):
                y = r.bottom() - r.height() * i / 5
                p.setPen(QPen(C(t.divider), 1, Qt.DashLine))
                p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
                if self.y_labels:
                    p.setPen(C(t.blue))
                    p.drawText(QRectF(0, y - u(10), left - u(10), u(20)), Qt.AlignRight | Qt.AlignVCenter, f"{int(i * 20)}%")
            for i in range(6):
                x = r.left() + r.width() * i / 5
                p.setPen(QPen(C(t.divider), 1, Qt.DashLine))
                p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
        if self.bars_on and self.bars:
            n = len(self.bars)
            slot = r.width() / n
            bw = min(slot * 0.42, u(44))
            for i, v in enumerate(self.bars):
                h = r.height() * max(0.0, min(1.0, v / 100.0))
                x = r.left() + slot * (i + 0.5) - bw / 2
                g = QLinearGradient(0, r.bottom() - h, 0, r.bottom())
                g.setColorAt(0, C(t.accent))
                g.setColorAt(1, C(t.accent_dark))
                p.setPen(Qt.NoPen)
                p.setBrush(g)
                p.drawRoundedRect(QRectF(x, r.bottom() - h, bw, h), bw * 0.28, bw * 0.28)
        if len(self.values) >= 2:
            n = len(self.values)
            pts = [QPointF(r.left() + r.width() * i / (n - 1), r.bottom() - r.height() * min(1.0, v / vmax))
                   for i, v in enumerate(self.values)]
            line = _smooth_path(pts)
            fill = QPainterPath(line)
            fill.lineTo(r.right(), r.bottom())
            fill.lineTo(r.left(), r.bottom())
            fill.closeSubpath()
            base = C(getattr(t, self.role))
            g = QLinearGradient(0, r.top(), 0, r.bottom())
            top = QColor(base)
            top.setAlphaF(0.55 if self.role == "purple" else 0.45)
            bot = QColor(base)
            bot.setAlphaF(0.02)
            g.setColorAt(0, top)
            g.setColorAt(1, bot)
            p.setPen(Qt.NoPen)
            p.fillPath(fill, g)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(base.lighter(125) if self.role == "purple" else base, u(2.4), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(line)


class LineChart(QWidget):
    """Time-series line with dashed grid, axis labels and vertical markers (used for investigation metrics)."""

    def __init__(self):
        super().__init__()
        self.points: list[tuple[float, float]] = []   # (x 0..1, value)
        self.markers: list[tuple[float, str]] = []    # (x 0..1, severity role)
        self.x_labels: list[str] = []
        self.y_max = 100.0
        self.y_unit = ""
        self.setMinimumHeight(u(220))

    def set_data(self, points, markers, x_labels, y_max, unit=""):
        self.points, self.markers, self.x_labels, self.y_max, self.y_unit = points, markers, x_labels, max(y_max, 1e-6), unit
        self.update()

    def paintEvent(self, ev):
        t = _t()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        left, bottom = u(70), u(34)
        r = QRectF(left, u(10), self.width() - left - u(14), self.height() - bottom - u(10))
        p.setFont(font(15, 500))
        for i in range(4):
            y = r.bottom() - r.height() * i / 3
            p.setPen(QPen(C(t.divider), 1, Qt.DashLine))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(C(t.purple))
            p.drawText(QRectF(0, y - u(10), left - u(10), u(20)), Qt.AlignRight | Qt.AlignVCenter, f"{self.y_max * i / 3:.0f}{self.y_unit}")
        for i, lab in enumerate(self.x_labels):
            x = r.left() + r.width() * i / max(len(self.x_labels) - 1, 1)
            p.setPen(QPen(C(t.divider), 1, Qt.DashLine))
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
            p.setPen(C(t.purple))
            p.drawText(QRectF(x - u(40), r.bottom() + u(6), u(80), u(22)), Qt.AlignCenter, lab)
        for x, role in self.markers:
            c = C(getattr(t, role))
            c.setAlphaF(0.8)
            p.setPen(QPen(c, u(2)))
            X = r.left() + r.width() * x
            p.drawLine(QPointF(X, r.top()), QPointF(X, r.bottom()))
        if len(self.points) >= 2:
            pts = [QPointF(r.left() + r.width() * x, r.bottom() - r.height() * min(1.0, v / self.y_max)) for x, v in self.points]
            line = _smooth_path(pts)
            fill = QPainterPath(line)
            fill.lineTo(pts[-1].x(), r.bottom())
            fill.lineTo(pts[0].x(), r.bottom())
            fill.closeSubpath()
            g = QLinearGradient(0, r.top(), 0, r.bottom())
            a = C(t.purple)
            a.setAlphaF(0.45)
            b = C(t.purple)
            b.setAlphaF(0.02)
            g.setColorAt(0, a)
            g.setColorAt(1, b)
            p.fillPath(fill, g)
            p.setPen(QPen(C(t.purple), u(2.4), Qt.SolidLine, Qt.RoundCap))
            p.drawPath(line)
        elif not self.points:
            p.setPen(C(t.muted))
            p.setFont(font(17))
            p.drawText(r, Qt.AlignCenter, "No data recorded for this period")


class HBarChart(QWidget):
    """Horizontal gradient bars with a label column and a 0-100 axis (the P95 / Average bar panel)."""

    def __init__(self):
        super().__init__()
        self.rows: list[tuple[str, float]] = []
        self.setMinimumHeight(u(300))

    def set_rows(self, rows):
        self.rows = rows
        self.update()

    def paintEvent(self, ev):
        t = _t()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        lw, ax = u(190), u(30)
        r = QRectF(lw, u(6), self.width() - lw - u(12), self.height() - ax - u(6))
        n = max(len(self.rows), 1)
        slot = r.height() / n
        p.setFont(font(15, 500))
        for i in range(5):
            x = r.left() + r.width() * i / 4
            p.setPen(QPen(C(t.divider), 1, Qt.DashLine))
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
            p.setPen(C(t.text2))
            p.drawText(QRectF(x - u(24), r.bottom() + u(4), u(48), u(22)), Qt.AlignCenter, str(i * 25))
        fm = QFontMetrics(font(15, 500))
        for i, (name, val) in enumerate(self.rows):
            y = r.top() + slot * i
            p.setPen(C(t.text2))
            p.drawText(QRectF(0, y, lw - u(14), slot), Qt.AlignLeft | Qt.AlignVCenter, fm.elidedText(name, Qt.ElideRight, lw - u(14)))
            h = min(slot * 0.55, u(28))
            w = r.width() * max(0.0, min(100.0, val)) / 100.0
            g = QLinearGradient(r.left(), 0, r.left() + max(w, 1), 0)
            g.setColorAt(0, C(t.accent_dark))
            g.setColorAt(1, C(t.accent))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawRoundedRect(QRectF(r.left(), y + (slot - h) / 2, w, h), u(7), u(7))


class PieChart(QWidget):
    def __init__(self):
        super().__init__()
        self.slices: list[tuple[float, str]] = []
        self.setMinimumSize(u(260), u(260))

    def set_slices(self, slices):
        self.slices = slices
        self.update()

    def paintEvent(self, ev):
        t = _t()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        side = min(self.width(), self.height()) - u(24)
        rect = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        p.setPen(Qt.NoPen)
        p.setBrush(C(t.card_deep))
        p.drawEllipse(rect.adjusted(-u(12), -u(12), u(12), u(12)))
        total = sum(v for v, _ in self.slices)
        if total <= 0:
            p.setBrush(C(t.gauge_track))
            p.drawEllipse(rect)
        else:
            start = 90.0
            for v, role in self.slices:
                span = 360.0 * v / total
                g = QLinearGradient(rect.topLeft(), rect.bottomRight())
                c = C(getattr(t, role))
                g.setColorAt(0, c)
                g.setColorAt(1, c.darker(125))
                p.setBrush(g)
                p.drawPie(rect, int(start * 16), int(-span * 16))
                start -= span
        p.setBrush(C(t.card_deep))
        hole = side * 0.17
        p.drawEllipse(rect.center(), hole, hole)


class Panel(QFrame):
    """Flat rounded surface (role colour read at paint time, so it always follows the theme)."""

    def __init__(self, radius: float = 22, role: str = "chip"):
        super().__init__()
        self.radius, self.role = radius, role

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), u(self.radius), u(self.radius))
        p.fillPath(path, C(getattr(_t(), self.role)))


class Chip(QFrame):
    """Rounded info tile: small caption on top, status line below (Overall Status / Driver Version)."""

    clicked = Signal()

    def __init__(self, caption: str, value: str = "", role: str = "green", chevron: bool = False):
        super().__init__()
        self.setCursor(Qt.PointingHandCursor if chevron else Qt.ArrowCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(u(22), u(18), u(18), u(18))
        col = QVBoxLayout()
        col.setSpacing(u(8))
        self.caption = Text(caption, 17, 400, "text2")
        self.line = StatusLine(value, role, 20, 700)
        col.addWidget(self.caption)
        col.addWidget(self.line)
        lay.addLayout(col, 1)
        if chevron:
            lay.addWidget(Chevron("right"))
        self.restyle()

    def restyle(self) -> None:
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), u(22), u(22))
        p.fillPath(path, C(_t().chip))

    def mouseReleaseEvent(self, e):
        self.clicked.emit()


class KeyValueList(QWidget):
    def __init__(self, rows: Sequence[str]):
        super().__init__()
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(u(14))
        self.vals: dict[str, Text] = {}
        for name in rows:
            row = QHBoxLayout()
            row.addWidget(Text(name, 18, 400, "text2"))
            row.addStretch()
            v = Text("--", 18, 700)
            self.vals[name] = v
            row.addWidget(v)
            self.lay.addLayout(row)

    def set(self, name: str, value: str) -> None:
        if name in self.vals:
            self.vals[name].setText(value)
