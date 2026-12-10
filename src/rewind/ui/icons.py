"""Vector line icons on a 24-unit grid, drawn with QPainter so they follow the theme and scale crisply."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPainterPath, QPen


def _poly(p: QPainter, s, pts, close=False):
    path = QPainterPath(s(*pts[0]))
    for x, y in pts[1:]:
        path.lineTo(s(x, y))
    if close:
        path.closeSubpath()
    p.drawPath(path)


def paint_icon(p: QPainter, name: str, rect: QRectF, color, stroke: float = 1.8) -> None:
    k = rect.width() / 24.0
    s = lambda x, y: QPointF(rect.left() + x * k, rect.top() + y * k)
    R = lambda x, y, w, h: QRectF(rect.left() + x * k, rect.top() + y * k, w * k, h * k)
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(color, max(1.2, stroke * k / 1.0 * 0.9), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    L = lambda a, b, c, d: p.drawLine(s(a, b), s(c, d))
    if name == "home":
        _poly(p, s, [(3, 11), (12, 3.5), (21, 11)])
        _poly(p, s, [(5.5, 9.5), (5.5, 20), (18.5, 20), (18.5, 9.5)])
        _poly(p, s, [(10, 20), (10, 14), (14, 14), (14, 20)])
    elif name == "monitor":
        p.drawRoundedRect(R(3, 4, 18, 12), 2.4 * k, 2.4 * k)
        L(9, 20, 15, 20)
        L(12, 16, 12, 20)
    elif name == "cpu":
        p.drawRoundedRect(R(6, 6, 12, 12), 2 * k, 2 * k)
        p.drawRect(R(9.5, 9.5, 5, 5))
        for v in (9.5, 14.5):
            L(v, 2.5, v, 6)
            L(v, 18, v, 21.5)
            L(2.5, v, 6, v)
            L(18, v, 21.5, v)
    elif name == "gpu":
        p.drawRoundedRect(R(2.5, 6.5, 19, 10), 2 * k, 2 * k)
        p.drawEllipse(R(7.5, 8.5, 6, 6))
        L(17, 10, 19, 10)
        L(17, 13, 19, 13)
        L(5, 19.5, 11, 19.5)
    elif name == "ram":
        p.drawRoundedRect(R(2.5, 7, 19, 8.5), 1.6 * k, 1.6 * k)
        for x in (6, 10, 14, 18):
            L(x, 10, x, 12.5)
        for x in (5, 9, 13, 17):
            L(x, 15.5, x, 18.5)
    elif name == "storage":
        p.drawRoundedRect(R(3, 6, 18, 12), 2.4 * k, 2.4 * k)
        L(3, 13, 21, 13)
        p.drawPoint(s(17, 15.5))
        L(6.5, 15.5, 11, 15.5)
    elif name == "network":
        p.drawEllipse(R(10, 3, 4, 4))
        p.drawEllipse(R(3, 16, 4, 4))
        p.drawEllipse(R(17, 16, 4, 4))
        L(12, 7, 12, 12)
        L(12, 12, 5, 16)
        L(12, 12, 19, 16)
    elif name == "diff":
        L(4, 8, 19, 8)
        _poly(p, s, [(15, 4.5), (19, 8), (15, 11.5)])
        L(20, 16, 5, 16)
        _poly(p, s, [(9, 12.5), (5, 16), (9, 19.5)])
    elif name == "clock":
        p.drawEllipse(R(3.5, 3.5, 17, 17))
        _poly(p, s, [(12, 7.5), (12, 12), (15.5, 14)])
    elif name == "search":
        p.drawEllipse(R(3.5, 3.5, 12.5, 12.5))
        L(14, 14, 20.5, 20.5)
    elif name == "archive":
        p.drawRoundedRect(R(3, 4, 18, 5), 1.5 * k, 1.5 * k)
        _poly(p, s, [(4.5, 9), (4.5, 19), (19.5, 19), (19.5, 9)])
        L(10, 13, 14, 13)
    elif name == "pulse":
        _poly(p, s, [(2.5, 12.5), (7, 12.5), (9.5, 5), (13, 19), (15.5, 12.5), (21.5, 12.5)])
    elif name == "power":
        p.drawArc(R(4.5, 4.5, 15, 15), int(120 * 16), int(-300 * 16))
        L(12, 3, 12, 11)
    elif name == "box":
        _poly(p, s, [(12, 3), (20.5, 7.5), (20.5, 16.5), (12, 21), (3.5, 16.5), (3.5, 7.5)], True)
        _poly(p, s, [(3.5, 7.5), (12, 12), (20.5, 7.5)])
        L(12, 12, 12, 21)
    elif name in ("cog", "gear"):
        p.drawEllipse(R(8, 8, 8, 8))
        for i in range(8):
            a = math.radians(i * 45)
            p.drawLine(s(12 + math.cos(a) * 6.3, 12 + math.sin(a) * 6.3), s(12 + math.cos(a) * 9.2, 12 + math.sin(a) * 9.2))
        p.drawEllipse(R(5.5, 5.5, 13, 13)) if name == "gear" else None
    elif name == "rocket":
        _poly(p, s, [(12, 2.5), (16.5, 8), (16.5, 14), (7.5, 14), (7.5, 8)], True)
        p.drawEllipse(R(10.5, 7.5, 3, 3))
        _poly(p, s, [(7.5, 11), (4.5, 15), (7.5, 14)])
        _poly(p, s, [(16.5, 11), (19.5, 15), (16.5, 14)])
        L(12, 15, 12, 20.5)
    elif name == "chip":
        p.drawRoundedRect(R(5, 5, 14, 14), 2.4 * k, 2.4 * k)
        _poly(p, s, [(9, 12), (11, 14), (15, 9.5)])
        for v in (8.5, 15.5):
            L(v, 2.5, v, 5)
            L(v, 19, v, 21.5)
            L(2.5, v, 5, v)
            L(19, v, 21.5, v)
    elif name == "globe":
        p.drawEllipse(R(3, 3, 18, 18))
        p.drawEllipse(R(8, 3, 8, 18))
        L(3, 12, 21, 12)
    elif name == "camera":
        p.drawRoundedRect(R(2.5, 7, 19, 12.5), 2.6 * k, 2.6 * k)
        p.drawEllipse(R(8, 9.5, 8, 8))
        _poly(p, s, [(8, 7), (9.5, 4.5), (14.5, 4.5), (16, 7)])
    elif name == "doc":
        _poly(p, s, [(6, 3), (14, 3), (19, 8), (19, 21), (6, 21)], True)
        _poly(p, s, [(14, 3), (14, 8), (19, 8)])
        L(9, 13, 16, 13)
        L(9, 16.5, 16, 16.5)
    elif name == "grid":
        for x in (3.5, 13):
            for y in (3.5, 13):
                p.drawRoundedRect(R(x, y, 7.5, 7.5), 2 * k, 2 * k)
    elif name == "stack":
        for y in (6, 12, 18):
            L(4, y, 20, y)
    elif name == "bell":
        _poly(p, s, [(5.5, 17), (7, 15), (7, 10), (12, 4.5), (17, 10), (17, 15), (18.5, 17), (5.5, 17)])
        L(10, 20, 14, 20)
    elif name == "sun":
        p.drawEllipse(R(7.5, 7.5, 9, 9))
        for i in range(8):
            a = math.radians(i * 45)
            p.drawLine(s(12 + math.cos(a) * 6.5, 12 + math.sin(a) * 6.5), s(12 + math.cos(a) * 9, 12 + math.sin(a) * 9))
    elif name == "moon":
        path = QPainterPath(s(18.5, 15.5))
        path.arcTo(R(4, 4, 16, 16), -40, 280)
        p.drawPath(path)
    elif name == "check":
        _poly(p, s, [(4.5, 12.5), (10, 18), (19.5, 6.5)])
    elif name == "x":
        L(6, 6, 18, 18)
        L(18, 6, 6, 18)
    elif name == "info":
        p.drawEllipse(R(3.5, 3.5, 17, 17))
        L(12, 11, 12, 16.5)
        p.drawPoint(s(12, 7.8))
    elif name == "shield":
        _poly(p, s, [(12, 3), (20, 6), (20, 12), (12, 21), (4, 12), (4, 6)], True)
        _poly(p, s, [(8.5, 12), (11, 14.5), (15.5, 9.5)])
    elif name == "wrench":
        p.drawEllipse(R(13.5, 3, 7, 7))
        L(15, 8.5, 4, 19.5)
        L(4, 19.5, 6, 21)
    elif name == "folder":
        _poly(p, s, [(3, 6.5), (9, 6.5), (11, 9), (21, 9), (21, 19), (3, 19)], True)
    else:  # generic dot
        p.setBrush(p.pen().color())
        p.drawEllipse(R(9, 9, 6, 6))
    p.restore()


NAV_ICON = {
    "home": "home", "mypc": "monitor", "cpu": "cpu", "gpu": "gpu", "ram": "ram", "storage": "storage", "net": "network",
    "whatchanged": "diff", "timeline": "clock", "investigate": "search", "history": "archive", "health": "pulse",
    "boot": "power", "software": "box", "services": "cog", "startup": "rocket", "drivers": "chip", "netconfig": "globe",
    "snapshots": "camera", "reports": "doc", "settings": "gear", "search": "search", "security": "shield", "diagnostics": "wrench",
}
