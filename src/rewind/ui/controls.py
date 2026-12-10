"""Interactive controls with animated, theme-aware painting: Btn, Spinner, SearchField (with suggestions), Toast."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, QTimer, Qt, Signal
from PySide6.QtGui import QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget

from rewind.ui import anim
from rewind.ui import tokens as tk
from rewind.ui.icons import paint_icon
from rewind.ui.palettes import mix
from rewind.ui.tokens import C, font, u


def _a(c, alpha: float):
    col = C(c)
    col.setAlphaF(alpha)
    return col


class Spinner(QWidget):
    def __init__(self, size: float = 22, role: str = "accent"):
        super().__init__()
        self.role, self._angle = role, 0
        self.setFixedSize(u(size), u(size))
        self._timer = QTimer(self, interval=16)
        self._timer.timeout.connect(self._tick)

    def start(self) -> None:
        self._timer.start()
        self.show()

    def stop(self) -> None:
        self._timer.stop()
        self.hide()

    def _tick(self) -> None:
        self._angle = (self._angle - 9) % 360
        self.update()

    def paintEvent(self, ev):
        paint_spinner(self, QPainter(self), self.rect(), getattr(tk.T, self.role), self._angle)


def paint_spinner(_w, p: QPainter, rect, color, angle: int) -> None:
    p.setRenderHint(QPainter.Antialiasing)
    w = max(2.0, rect.height() * 0.12)
    r = QRectF(rect).adjusted(w, w, -w, -w)
    p.setPen(QPen(_a(color, 0.22), w))
    p.drawEllipse(r)
    p.setPen(QPen(C(color), w, Qt.SolidLine, Qt.RoundCap))
    p.drawArc(r, int(angle * 16), int(-100 * 16))


class Btn(QPushButton):
    """variant: primary | secondary | ghost | tab. Hover/press/focus are animated; colours are read at paint time."""

    def __init__(self, text: str = "", variant: str = "secondary", size: float = 16, icon: str | None = None, trailing: bool = False):
        super().__init__(text)
        self.variant, self._size, self._icon, self._trailing = variant, size, icon, trailing
        self._hover = 0.0
        self._busy = False
        self._angle = 0
        self._kbd_focus = False
        self.setCursor(Qt.PointingHandCursor)
        self.setFont(font(size, 600))
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_Hover, True)
        self._anim = anim.make(self, anim.FAST)
        self._anim.valueChanged.connect(lambda v: (setattr(self, "_hover", float(v)), self.update()))
        self._spin = QTimer(self, interval=16)
        self._spin.timeout.connect(self._spin_tick)

    # --- state
    def set_busy(self, on: bool) -> None:
        self._busy = on
        self.setEnabled(not on)
        (self._spin.start if on else self._spin.stop)()
        self.update()

    def _spin_tick(self) -> None:
        self._angle = (self._angle - 9) % 360
        self.update()

    def restyle(self) -> None:  # compatibility with older call sites
        self.update()

    def enterEvent(self, e):
        self._go(1.0)

    def leaveEvent(self, e):
        self._go(0.0)

    def _go(self, to: float) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(to)
        self._anim.setDuration(anim.dur(anim.FAST))
        self._anim.start()

    def focusInEvent(self, e):
        self._kbd_focus = e.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason, Qt.ShortcutFocusReason)
        super().focusInEvent(e)
        self.update()

    def focusOutEvent(self, e):
        self._kbd_focus = False
        super().focusOutEvent(e)
        self.update()

    def sizeHint(self):
        """Computed from font metrics only. NEVER call minimumSizeHint() here: QPushButton::minimumSizeHint() calls sizeHint(),
        so doing so recurses until Python raises RecursionError on every layout pass (this was the main source of UI lag)."""
        fm = QFontMetrics(self.font())
        w = fm.horizontalAdvance(self.text()) + u(44) + (u(26) if self._icon or self._busy else 0) + (u(20) if self._trailing else 0)
        return QSize(max(w, u(64)), u(self._size * 2.5))

    def minimumSizeHint(self):
        return self.sizeHint()

    # --- painting
    def paintEvent(self, ev):
        t = tk.T
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        down = self.isDown()
        if down:
            r = r.adjusted(0.8, 0.8, -0.8, -0.8)
        rad = r.height() / 2 if self.variant == "tab" else u(14)
        path = QPainterPath()
        path.addRoundedRect(r, rad, rad)
        h = self._hover
        fg = C(t.text)
        checked = self.isChecked()
        if self.variant == "primary":
            top, bot = C(mix(t.accent_dark, t.accent, 0.55 + 0.35 * h)), C(mix(t.accent_dark, t.accent, 0.15 + 0.35 * h))
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            g.setColorAt(0, bot)
            g.setColorAt(1, top)
            p.fillPath(path, g)
            fg = C(t.on_accent)
        elif self.variant == "tab":
            if checked:
                p.fillPath(path, C(t.accent_soft))
                p.setPen(QPen(C(t.accent), 1.2))
                p.drawPath(path)
            else:
                bg = C(mix(t.chip, t.chip_hover, h)) if self._size >= 15 else _a(t.text, 0.0 + 0.06 * h)
                p.fillPath(path, bg)
                p.setPen(QPen(C(t.faint if self._size < 15 else t.border), 1.0))
                p.drawPath(path)
            fg = C(t.text if checked else t.text2)
        elif self.variant == "ghost":
            p.fillPath(path, _a(t.accent, 0.12 * h))
            fg = C(mix(t.text2, t.text, h))
        else:  # secondary
            p.fillPath(path, C(mix(t.chip, t.chip_hover, h)))
            p.setPen(QPen(_a(t.accent, 0.55 * h) if h > 0.02 else C(t.border), 1.0))
            p.drawPath(path)
        if not self.isEnabled() and not self._busy:
            p.setOpacity(0.42)
        # content
        p.setFont(self.font())
        fm = p.fontMetrics()
        text = self.text()
        icon_w = u(22) if (self._icon or self._busy) else 0
        arrow_w = u(18) if self._trailing else 0
        total = fm.horizontalAdvance(text) + (icon_w + u(8) if icon_w else 0) + (arrow_w + u(6) if arrow_w else 0)
        x = r.center().x() - total / 2
        cy = r.center().y()
        p.setPen(fg)
        if self._busy:
            paint_spinner(self, p, QRectF(x, cy - icon_w / 2, icon_w, icon_w), fg, self._angle)
            x += icon_w + u(8)
        elif self._icon:
            paint_icon(p, self._icon, QRectF(x, cy - icon_w / 2, icon_w, icon_w), fg)
            x += icon_w + u(8)
        p.drawText(QRectF(x, r.top(), fm.horizontalAdvance(text) + 2, r.height()), Qt.AlignVCenter | Qt.AlignLeft, text)
        if self._trailing:
            ax = x + fm.horizontalAdvance(text) + u(6) + arrow_w / 2
            p.setPen(QPen(fg, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            s = u(4.5)
            path2 = QPainterPath(QPointF(ax - s / 2, cy - s))
            path2.lineTo(ax + s / 2, cy)
            path2.lineTo(ax - s / 2, cy + s)
            p.drawPath(path2)
        if self._kbd_focus:
            p.setOpacity(1.0)
            p.setPen(QPen(C(t.accent), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(-1.5, -1.5, 1.5, 1.5), rad + 1, rad + 1)

class PrimaryButton(Btn):
    def __init__(self, text: str):
        super().__init__(text, "primary", 17)
        self.setObjectName("primary")


class ArrowButton(Btn):
    def __init__(self, text: str):
        super().__init__(text, "secondary", 17, trailing=True)


# ----------------------------------------------------------------- search

class _SuggestRow(QWidget):
    chosen = Signal(object)

    def __init__(self, title: str, kind: str, payload):
        super().__init__()
        self.title, self.kind, self.payload, self.sel, self._hover = title, kind, payload, False, False
        self.setFixedHeight(u(40))
        self.setAttribute(Qt.WA_Hover, True)
        self.setCursor(Qt.PointingHandCursor)

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def mouseReleaseEvent(self, e):
        self.chosen.emit(self.payload)

    def paintEvent(self, ev):
        t = tk.T
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(4, 1, -4, -1)
        if self.sel or self._hover:
            path = QPainterPath()
            path.addRoundedRect(r, u(10), u(10))
            p.fillPath(path, C(t.accent_soft) if self.sel else C(t.accent_hover))
        p.setFont(font(15, 500))
        p.setPen(C(t.text))
        kind_w = u(110)
        fm = p.fontMetrics()
        p.drawText(QRectF(r.left() + u(12), 0, r.width() - kind_w - u(20), r.height()), Qt.AlignVCenter | Qt.AlignLeft,
                   fm.elidedText(self.title, Qt.ElideRight, int(r.width() - kind_w - u(24))))
        p.setFont(font(12, 600))
        p.setPen(C(t.muted))
        p.drawText(QRectF(r.right() - kind_w - u(10), 0, kind_w, r.height()), Qt.AlignVCenter | Qt.AlignRight, self.kind.replace("_", " ").upper())


class SuggestPopup(QFrame):
    activated = Signal(object)

    def __init__(self):
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(u(6), u(8), u(6), u(8))
        self.lay.setSpacing(0)
        self.rows: list[_SuggestRow] = []
        self.index = -1

    def paintEvent(self, ev):
        t = tk.T
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), u(16), u(16))
        p.fillPath(path, C(t.sidebar))
        p.setPen(QPen(C(t.border), 1))
        p.drawPath(path)

    def set_rows(self, header: str, rows: list[tuple[str, str, object]]) -> None:
        while self.lay.count():
            w = self.lay.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.rows, self.index = [], -1
        if header:
            from rewind.ui.kit import Text

            h = Text(header.upper(), 12, 700, "muted")
            h.setContentsMargins(u(14), u(2), 0, u(4))
            self.lay.addWidget(h)
        for title, kind, payload in rows:
            r = _SuggestRow(title, kind, payload)
            r.chosen.connect(self.activated)
            self.lay.addWidget(r)
            self.rows.append(r)

    def step(self, delta: int) -> None:
        if not self.rows:
            return
        if 0 <= self.index < len(self.rows):
            self.rows[self.index].sel = False
            self.rows[self.index].update()
        self.index = (self.index + delta) % len(self.rows)
        self.rows[self.index].sel = True
        self.rows[self.index].update()

    def current(self):
        return self.rows[self.index].payload if 0 <= self.index < len(self.rows) else None


class SearchField(QWidget):
    """Pill search box: animated focus glow, icon, clear button, shortcut hint, live suggestions and recent searches."""

    submitted = Signal(str)
    chosen = Signal(object)

    def __init__(self, placeholder: str = "Search…", hint: str = "Ctrl K", width: float = 430):
        super().__init__()
        self.hint = hint
        self._focus = 0.0
        self._hover = 0.0
        self._provider: Callable[[str], list] | None = None
        self._recent: list[str] = []
        self.setFixedHeight(u(48))
        self.setFixedWidth(u(width))
        self.setAttribute(Qt.WA_Hover, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(u(50), 0, u(16), 0)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(placeholder)
        self.edit.setFrame(False)
        self.edit.setStyleSheet(f"QLineEdit{{background:transparent;border:none;padding:0;font-size:{tk.fu(17)}px;}}")
        self.edit.setAccessibleName("Search")
        self.edit.installEventFilter(self)
        self.edit.textChanged.connect(self._text_changed)
        lay.addWidget(self.edit)
        lay.addSpacing(u(78))
        self._anim = anim.make(self, anim.NORMAL)
        self._anim.valueChanged.connect(lambda v: (setattr(self, "_focus", float(v)), self.update()))
        self.popup = SuggestPopup()
        self.popup.activated.connect(self._pick)
        self._debounce = QTimer(self, singleShot=True, interval=180)
        self._debounce.timeout.connect(self._suggest)

    # ---- api
    def set_provider(self, fn) -> None:
        self._provider = fn

    def set_recent(self, items: list[str]) -> None:
        self._recent = items[:6]

    def text(self) -> str:
        return self.edit.text()

    def set_text(self, text: str) -> None:
        self.edit.setText(text)

    def focus_field(self) -> None:
        self.edit.setFocus(Qt.ShortcutFocusReason)
        self.edit.selectAll()

    # ---- events
    def eventFilter(self, obj, ev):
        if obj is self.edit:
            t = ev.type()
            if t == QEvent.FocusIn:
                self._set_focus(1.0)
                self._suggest()
            elif t == QEvent.FocusOut:
                self._set_focus(0.0)
                QTimer.singleShot(150, self.popup.hide)
            elif t == QEvent.KeyPress:
                k = ev.key()
                if k == Qt.Key_Down and self.popup.isVisible():
                    self.popup.step(1)
                    return True
                if k == Qt.Key_Up and self.popup.isVisible():
                    self.popup.step(-1)
                    return True
                if k in (Qt.Key_Return, Qt.Key_Enter):
                    cur = self.popup.current() if self.popup.isVisible() else None
                    if cur is not None:
                        self._pick(cur)
                    elif self.edit.text().strip():
                        self._submit(self.edit.text().strip())
                    return True
                if k == Qt.Key_Escape:
                    if self.popup.isVisible():
                        self.popup.hide()
                    else:
                        self.edit.clear()
                        self.edit.clearFocus()
                    return True
        return super().eventFilter(obj, ev)

    def _set_focus(self, to: float) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._focus)
        self._anim.setEndValue(to)
        self._anim.setDuration(anim.dur(anim.NORMAL))
        self._anim.start()

    def enterEvent(self, e):
        self._hover = 1.0
        self.update()

    def leaveEvent(self, e):
        self._hover = 0.0
        self.update()

    def mouseReleaseEvent(self, e):
        if self.edit.text() and e.position().x() > self.width() - u(44):
            self.edit.clear()
        self.edit.setFocus(Qt.MouseFocusReason)

    def _text_changed(self, _t: str) -> None:
        self.update()
        self._debounce.start()

    def _suggest(self) -> None:
        if not self.edit.hasFocus():
            return
        q = self.edit.text().strip()
        self._req = getattr(self, "_req", 0) + 1
        req = self._req
        if not q:
            self._show_rows("Recent searches" if self._recent else "", [(r, "recent", ("recent", r)) for r in self._recent])
            return
        if not self._provider:
            return
        from rewind.ui.aio import run_query

        provider = self._provider

        def ok(hits):
            if req != self._req or not self.edit.hasFocus():
                return                              # a newer keystroke superseded this lookup
            rows = [(h.title, h.kind, ("hit", h)) for h in hits]
            rows.append((f"Search everything for “{q}”", "all results", ("all", q)))
            self._show_rows(f"Top results for “{q}”" if hits else "", rows)

        run_query(lambda svc: provider(svc, q)[:7], ok, None, "suggest")

    def _show_rows(self, header: str, rows: list) -> None:
        if not rows:
            self.popup.hide()
            return
        self.popup.set_rows(header, rows)
        self.popup.setFixedWidth(self.width())
        self.popup.adjustSize()
        self.popup.move(self.mapToGlobal(QPointF(0, self.height() + 6).toPoint()))
        self.popup.show()
        self.popup.raise_()

    def _pick(self, payload) -> None:
        kind, val = payload
        self.popup.hide()
        if kind == "hit":
            self.chosen.emit(val)
        else:
            self._submit(val)

    def _submit(self, text: str) -> None:
        self.popup.hide()
        self.edit.clearFocus()
        self.submitted.emit(text)

    # ---- painting
    def paintEvent(self, ev):
        t = tk.T
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        f = self._focus
        if f > 0.01:  # soft glow ring
            for i, a in ((3, 0.10), (2, 0.16), (1, 0.22)):
                path = QPainterPath()
                path.addRoundedRect(r.adjusted(-i * 1.4, -i * 1.4, i * 1.4, i * 1.4), r.height() / 2 + i, r.height() / 2 + i)
                p.setPen(Qt.NoPen)
                p.setBrush(_a(t.accent, a * f))
                p.drawPath(path)
        path = QPainterPath()
        path.addRoundedRect(r, r.height() / 2, r.height() / 2)
        p.fillPath(path, C(mix(t.chip, t.card_a, f)) if self._hover < 0.5 else C(mix(t.chip_hover, t.card_a, f)))
        edge = C(t.accent) if f > 0.5 else (C(t.faint) if self._hover else C(t.border))
        p.setPen(QPen(edge, 1.4 if f > 0.5 else 1.0))
        p.drawPath(path)
        icon_col = C(mix(t.muted, t.accent, f))
        paint_icon(p, "search", QRectF(u(18), r.center().y() - u(10), u(20), u(20)), icon_col)
        if self.edit.text():
            paint_icon(p, "x", QRectF(self.width() - u(38), r.center().y() - u(8), u(16), u(16)), C(t.muted), 1.6)
        elif self.hint:
            fnt = font(12, 700)
            p.setFont(fnt)
            fm = QFontMetrics(fnt)
            w = fm.horizontalAdvance(self.hint) + u(20)
            chip = QRectF(self.width() - w - u(16), r.center().y() - u(12), w, u(24))
            p.setOpacity(1.0 - 0.7 * f)
            cp = QPainterPath()
            cp.addRoundedRect(chip, u(8), u(8))
            p.fillPath(cp, _a(t.text, 0.07))
            p.setPen(C(t.muted))
            p.drawText(chip, Qt.AlignCenter, self.hint)


# ------------------------------------------------------------------ toast

class Toast(QFrame):
    """Transient confirmation anchored to the bottom-right of a window. kind: ok | info | warn | error."""

    _current: "Toast | None" = None

    def __init__(self, parent: QWidget, text: str, kind: str = "ok"):
        super().__init__(parent)
        self.text, self.kind = text, kind
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFont(font(16, 600))
        fm = QFontMetrics(self.font())
        self.setFixedSize(min(u(620), fm.horizontalAdvance(text) + u(96)), u(58))
        self._pos = 0.0
        self._anim = anim.make(self, anim.SLOW)
        self._anim.valueChanged.connect(self._step)
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._leave)

    @classmethod
    def show_in(cls, window: QWidget, text: str, kind: str = "ok", ms: int = 2600) -> None:
        if cls._current is not None:
            try:
                cls._current.deleteLater()
            except RuntimeError:
                pass
        t = cls(window, text, kind)
        cls._current = t
        t.raise_()
        t._enter(ms)

    def _anchor(self) -> tuple[int, int]:
        par = self.parentWidget()
        return par.width() - self.width() - u(34), par.height() - self.height() - u(34)

    def _step(self, v) -> None:
        self._pos = float(v)
        x, y = self._anchor()
        self.move(x, int(y + (1 - self._pos) * u(24)))
        self.update()

    def _enter(self, ms: int) -> None:
        self.show()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()
        self._timer.start(ms)

    def _leave(self) -> None:
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(0.0)
        self._anim.finished.connect(self.deleteLater)
        self._anim.start()

    def paintEvent(self, ev):
        t = tk.T
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(max(0.0, min(1.0, self._pos)))
        role = {"ok": t.green, "info": t.blue, "warn": t.amber, "error": t.red}.get(self.kind, t.accent)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(r, u(18), u(18))
        p.fillPath(path, C(t.sidebar))
        p.setPen(QPen(C(t.border), 1))
        p.drawPath(path)
        p.setPen(Qt.NoPen)
        p.setBrush(C(role))
        p.drawRoundedRect(QRectF(r.left() + 1, r.top() + u(12), u(4), r.height() - u(24)), 2, 2)
        icon = {"ok": "check", "info": "info", "warn": "info", "error": "x"}.get(self.kind, "info")
        paint_icon(p, icon, QRectF(u(24), r.center().y() - u(11), u(22), u(22)), C(role), 2.0)
        p.setPen(C(t.text))
        p.setFont(self.font())
        p.drawText(QRectF(u(58), 0, self.width() - u(72), self.height()), Qt.AlignVCenter | Qt.AlignLeft, self.text)


_HOST: "QWidget | None" = None


def set_toast_host(w: "QWidget | None") -> None:
    global _HOST
    _HOST = w


def toast(text: str, kind: str = "ok", ms: int = 2600) -> None:
    """Show a transient confirmation in the main window (no-op if no window is registered)."""
    if _HOST is not None:
        Toast.show_in(_HOST, text, kind, ms)
