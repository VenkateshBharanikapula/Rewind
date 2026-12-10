"""Application shell: sidebar navigation, header (back, title, search, tooltip mode, user) and the page stack."""
from __future__ import annotations

import getpass

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QScrollArea, QStackedWidget, QVBoxLayout, QWidget

from rewind.ui import anim
from rewind.ui import tokens as tk
from rewind.ui.controls import PrimaryButton, SearchField
from rewind.ui.icons import NAV_ICON, paint_icon
from rewind.ui.kit import Text, Toggle
from rewind.ui.navmap import GROUPS, NAV_TITLES, SIDEBAR
from rewind.ui.palettes import mix
from rewind.ui.tokens import C, font, u


def _alpha(c, a: float):
    col = C(c)
    col.setAlphaF(a)
    return col


class Logo(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(u(66))

    def paintEvent(self, ev):
        t = tk.T
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        # badge: rounded square with two rewind chevrons
        sz = u(40)
        r = QRectF(u(6), (self.height() - sz) / 2, sz, sz)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, C(t.accent))
        g.setColorAt(1, C(t.accent_dark))
        path = QPainterPath()
        path.addRoundedRect(r, u(13), u(13))
        p.fillPath(path, g)
        p.setPen(QPen(C(t.on_accent), u(2.6), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        cy, h = r.center().y(), u(7.5)
        for dx in (-u(4.5), u(5.5)):
            pp = QPainterPath(QPointF(r.center().x() + dx + u(3.5), cy - h))
            pp.lineTo(r.center().x() + dx - u(3.5), cy)
            pp.lineTo(r.center().x() + dx + u(3.5), cy + h)
            p.drawPath(pp)
        p.setFont(font(31, 800))
        p.setPen(C(t.text))
        p.drawText(QRectF(r.right() + u(14), 0, self.width() - sz - u(20), self.height()), Qt.AlignLeft | Qt.AlignVCenter, "Rewind")


class NavItem(QFrame):
    """Flat navigation row: icon + label, animated hover, accent pill + bar when active. No outlines."""

    clicked = Signal(str)
    toggled = Signal(str)

    def __init__(self, key: str, text: str, level: int = 0, expandable: bool = False, help_: str = ""):
        super().__init__()
        self.key, self.text, self.level, self.expandable = key, text, level, expandable
        self.icon = NAV_ICON.get(key, "dot")
        self.badge = ""
        self.active = False
        self.expanded = False
        self._hover = 0.0
        self._act = 0.0
        self._rot = 0.0
        self._kbd = False
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_Hover, True)
        self.setFixedHeight(u(52 if level == 0 else 42))
        self.setProperty("navkey", key)
        self.setAccessibleName(text)
        self.setAccessibleDescription(help_)
        self._ah, self._aa, self._ar = (anim.make(self, anim.FAST), anim.make(self, anim.NORMAL), anim.make(self, anim.NORMAL))
        self._ah.valueChanged.connect(lambda v: self._set("_hover", v))
        self._aa.valueChanged.connect(lambda v: self._set("_act", v))
        self._ar.valueChanged.connect(lambda v: self._set("_rot", v))

    def _set(self, name: str, v) -> None:
        setattr(self, name, float(v))
        self.update()

    @staticmethod
    def _run(a, frm: float, to: float) -> None:
        a.stop()
        a.setStartValue(frm)
        a.setEndValue(to)
        a.start()

    def set_active(self, on: bool) -> None:
        if on != self.active:
            self.active = on
            self._run(self._aa, self._act, 1.0 if on else 0.0)

    def set_expanded(self, on: bool) -> None:
        self.expanded = on
        self._run(self._ar, self._rot, 1.0 if on else 0.0)

    def set_badge(self, text: str) -> None:
        self.badge = text
        self.update()

    def restyle(self) -> None:
        self.update()

    def enterEvent(self, e):
        self._run(self._ah, self._hover, 1.0)

    def leaveEvent(self, e):
        self._run(self._ah, self._hover, 0.0)

    def focusInEvent(self, e):
        self._kbd = e.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason, Qt.ShortcutFocusReason)
        super().focusInEvent(e)
        self.update()

    def focusOutEvent(self, e):
        self._kbd = False
        super().focusOutEvent(e)
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        if self.expandable and e.position().x() > self.width() - u(60):
            self.toggled.emit(self.key)
        else:
            self.clicked.emit(self.key)

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit(self.key)
        elif k == Qt.Key_Right and self.expandable and not self.expanded:
            self.toggled.emit(self.key)
        elif k == Qt.Key_Left and self.expandable and self.expanded:
            self.toggled.emit(self.key)
        elif k == Qt.Key_Down:
            self.focusNextPrevChild(True)
        elif k == Qt.Key_Up:
            self.focusNextPrevChild(False)
        else:
            super().keyPressEvent(e)

    def paintEvent(self, ev):
        t = tk.T
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        child = self.level > 0
        r = QRectF(self.rect()).adjusted(u(2), u(2), -u(2), -u(2))
        if child:
            r.adjust(u(22), 0, 0, 0)
        rad = u(14)
        path = QPainterPath()
        path.addRoundedRect(r, rad, rad)
        if self._hover > 0.01 and self._act < 0.99:
            p.fillPath(path, _alpha(t.text, 0.055 * self._hover))
        if self._act > 0.01:
            g = QLinearGradient(r.topLeft(), r.topRight())
            a1, a2 = C(t.accent_soft), C(t.accent_soft)
            a1.setAlphaF(a1.alphaF() * self._act * 1.25)
            a2.setAlphaF(a2.alphaF() * self._act * 0.35)
            g.setColorAt(0, a1)
            g.setColorAt(1, a2)
            p.fillPath(path, g)
            bar_h = r.height() * (0.38 + 0.22 * self._act)
            p.setPen(Qt.NoPen)
            p.setBrush(_alpha(t.accent, self._act))
            p.drawRoundedRect(QRectF(r.left() - u(1), r.center().y() - bar_h / 2, u(4), bar_h), u(2), u(2))
        isz = u(22 if not child else 19)
        x = r.left() + u(16 if not child else 12)
        col = C(mix(t.muted, t.text2, self._hover))
        if self._act > 0.01:
            col = C(mix(t.text2 if self._hover else t.muted, t.accent, self._act))
        paint_icon(p, self.icon, QRectF(x, r.center().y() - isz / 2, isz, isz), col, 1.9)
        p.setFont(font(18 if not child else 16, 600 if self.active else 500))
        p.setPen(C(mix(t.text2, t.text, max(self._hover * 0.7, self._act))))
        tx = x + isz + u(14)
        p.drawText(QRectF(tx, 0, r.right() - tx - u(54), self.height()), Qt.AlignLeft | Qt.AlignVCenter, self.text)
        right = r.right() - u(14)
        if self.expandable:
            cx, cy = right - u(10), r.center().y()
            p.save()
            p.translate(cx, cy)
            p.rotate(90 * self._rot)
            p.setPen(QPen(C(t.muted), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            s = u(4.5)
            cp = QPainterPath(QPointF(-s / 2, -s))
            cp.lineTo(s / 2, 0)
            cp.lineTo(-s / 2, s)
            p.drawPath(cp)
            p.restore()
            right -= u(34)
        if self.badge:
            p.setFont(font(12, 800))
            w = max(u(24), p.fontMetrics().horizontalAdvance(self.badge) + u(14))
            pill = QRectF(right - w, r.center().y() - u(11), w, u(22))
            p.setPen(Qt.NoPen)
            p.setBrush(C(t.accent))
            p.drawRoundedRect(pill, u(11), u(11))
            p.setPen(C(t.on_accent))
            p.drawText(pill, Qt.AlignCenter, self.badge)
        if self._kbd:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(C(t.accent), 2))
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), rad, rad)


class NavGroup(QWidget):
    """Header item + animated body of child items."""

    def __init__(self, header: NavItem, children: list[NavItem]):
        super().__init__()
        self.header, self.kids = header, children
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(u(2))
        lay.addWidget(header)
        self.body = QWidget()
        bl = QVBoxLayout(self.body)
        bl.setContentsMargins(0, 0, 0, u(2))
        bl.setSpacing(u(1))
        for k in children:
            bl.addWidget(k)
        lay.addWidget(self.body)
        self.body.setVisible(False)
        self.body.setMaximumHeight(0)

    def set_open(self, on: bool, animate: bool = True) -> None:
        self.header.set_expanded(on)
        if animate:
            anim.expand(self.body, on)
        else:
            self.body.setMaximumHeight(16777215 if on else 0)
            self.body.setVisible(on)


class ThemeSwitch(QWidget):
    """Three-way Dark / Light / Auto switch with a sliding pill."""

    changed = Signal(str)
    OPTS = [("dark", "Dark", "moon"), ("light", "Light", "sun"), ("system", "Auto", "monitor")]

    def __init__(self, mode: str = "dark"):
        super().__init__()
        self.mode = mode
        self._pos = float(self._idx())
        self.setFixedHeight(u(46))
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Theme")
        self._a = anim.make(self, anim.NORMAL)
        self._a.valueChanged.connect(lambda v: (setattr(self, "_pos", float(v)), self.update()))

    def _idx(self) -> int:
        return [k for k, _, _ in self.OPTS].index(self.mode) if self.mode in [k for k, _, _ in self.OPTS] else 0

    def set_mode(self, mode: str, emit: bool = False) -> None:
        self.mode = mode
        self._a.stop()
        self._a.setStartValue(self._pos)
        self._a.setEndValue(float(self._idx()))
        self._a.start()
        if emit:
            self.changed.emit(mode)

    def mouseReleaseEvent(self, e):
        i = min(2, max(0, int(e.position().x() / max(self.width() / 3, 1))))
        new = self.OPTS[i][0]
        if new != self.mode:
            self.set_mode(new, emit=True)

    def keyPressEvent(self, e):
        d = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(e.key())
        if d:
            self.set_mode(self.OPTS[(self._idx() + d) % 3][0], emit=True)
        else:
            super().keyPressEvent(e)

    def paintEvent(self, ev):
        t = tk.T
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        bg = QPainterPath()
        bg.addRoundedRect(r, u(16), u(16))
        p.fillPath(bg, C(t.chip))
        w = r.width() / 3
        pill = QRectF(r.left() + self._pos * w + 3, r.top() + 3, w - 6, r.height() - 6)
        pp = QPainterPath()
        pp.addRoundedRect(pill, u(13), u(13))
        p.fillPath(pp, C(t.accent_soft))
        p.setPen(QPen(_alpha(t.accent, 0.5), 1))
        p.drawPath(pp)
        p.setFont(font(14, 700))
        for i, (key, label, icon) in enumerate(self.OPTS):
            sel = 1.0 - min(1.0, abs(self._pos - i))
            col = C(mix(t.muted, t.text, sel))
            cell = QRectF(r.left() + i * w, r.top(), w, r.height())
            ic = u(16)
            tw = QFontMetrics(p.font()).horizontalAdvance(label)
            x0 = cell.center().x() - (ic + u(5) + tw) / 2
            paint_icon(p, icon, QRectF(x0, cell.center().y() - ic / 2, ic, ic), col, 1.9)
            p.setPen(col)
            p.drawText(QRectF(x0 + ic + u(5), cell.top(), tw + 4, cell.height()), Qt.AlignVCenter | Qt.AlignLeft, label)


class Sidebar(QFrame):
    navigate = Signal(str)
    theme_changed = Signal(str)
    expansion_changed = Signal(str)

    GROUPS = GROUPS

    def __init__(self, on_help, open_groups: str = "history", theme_mode: str = "dark"):
        super().__init__()
        from rewind.ui.helptext import NAV_HELP

        self.setObjectName("sidebar")
        self.setFixedWidth(u(282))
        self.items: dict[str, NavItem] = {}
        self.group_widgets: dict[str, NavGroup] = {}
        self.sections: list[Text] = []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(u(14), u(18), u(8), u(16))
        outer.setSpacing(0)
        outer.addWidget(Logo())
        outer.addSpacing(u(4))

        inner = QWidget()
        inner.setObjectName("navinner")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, u(6), u(8), u(8))
        lay.setSpacing(u(2))
        help_of = lambda k: NAV_HELP.get(k, ("", ""))[1]

        def reg(item: NavItem) -> NavItem:
            item.clicked.connect(self._clicked)
            item.toggled.connect(self._toggle)
            self.items[item.key] = item
            return item

        for sect, keys in SIDEBAR:
            if sect:
                lab = Text(sect, 12, 700, "faint")
                lab.setContentsMargins(u(16), u(16), 0, u(4))
                self.sections.append(lab)
                lay.addWidget(lab)
            for k in keys:
                if k in self.GROUPS:
                    label, kids = self.GROUPS[k]
                    head = reg(NavItem(k, label, expandable=True, help_=help_of(k)))
                    kid_items = [reg(NavItem(ck, ct, level=1, help_=help_of(ck))) for ck, ct in kids]
                    g = NavGroup(head, kid_items)
                    self.group_widgets[k] = g
                    lay.addWidget(g)
                else:
                    lay.addWidget(reg(NavItem(k, NAV_TITLES[k], help_=help_of(k))))
        lay.addStretch()

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setWidget(inner)
        self.scroll.setStyleSheet("QScrollArea{background:transparent;border:none;} #navinner{background:transparent;}")
        outer.addWidget(self.scroll, 1)
        outer.addSpacing(u(8))
        cap = Text("APPEARANCE", 12, 700, "faint")
        cap.setContentsMargins(u(6), 0, 0, u(4))
        self.sections.append(cap)
        outer.addWidget(cap)
        self.theme = ThemeSwitch(theme_mode)
        self.theme.changed.connect(self.theme_changed)
        outer.addWidget(self.theme)
        outer.addSpacing(u(10))
        self.help = QFrame()
        self.help.setObjectName("helpcard")
        hl = QVBoxLayout(self.help)
        hl.setContentsMargins(u(16), u(14), u(16), u(14))
        hl.setSpacing(u(8))
        hl.addWidget(Text("Something feels off?", 18, 700))
        hl.addWidget(Text("Rewind lines up what changed with when it started.", 14, 400, "text2", wrap=True))
        btn = PrimaryButton("Investigate a problem")
        btn.clicked.connect(on_help)
        hl.addWidget(btn)
        outer.addWidget(self.help)
        for g in open_groups.split(","):
            if g in self.group_widgets:
                self.items[g].expanded = True
                self.group_widgets[g].set_open(True, animate=False)
                self.items[g]._rot = 1.0

    def paintEvent(self, ev):
        t = tk.T
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), u(32), u(32))
        p.fillPath(path, C(t.sidebar))
        p.setPen(QPen(C(t.border), 1))
        p.drawPath(path.translated(0, 0))
        # help card background drawn here so it follows the theme without inline stylesheets
        r = self.help.geometry()
        hp = QPainterPath()
        hp.addRoundedRect(QRectF(r), u(22), u(22))
        p.fillPath(hp, _alpha(t.accent, 0.08 if t.dark else 0.07))
        p.setPen(QPen(C(t.help_border), 1))
        p.drawPath(hp)

    # ---------------------------------------------------------------- behaviour
    def _clicked(self, key: str) -> None:
        if key in self.group_widgets and not self.items[key].expanded:
            self._set_open(key, True)
        self.navigate.emit(key)

    def _toggle(self, key: str) -> None:
        self._set_open(key, not self.items[key].expanded)

    def _set_open(self, key: str, on: bool) -> None:
        self.items[key].expanded = on
        self.group_widgets[key].set_open(on)
        self.expansion_changed.emit(",".join(k for k in self.group_widgets if self.items[k].expanded))

    def select(self, key: str) -> None:
        for k, it in self.items.items():
            it.set_active(k == key)
        for gk, g in self.group_widgets.items():
            if any(i.key == key for i in g.kids) and not self.items[gk].expanded:
                self._set_open(gk, True)
        it = self.items.get(key)
        if it:
            self.scroll.ensureWidgetVisible(it, 0, u(50))

    def set_badge(self, key: str, text: str) -> None:
        if key in self.items:
            self.items[key].set_badge(text)

    def restyle(self) -> None:
        for w in self.sections:
            w.restyle()
        for w in self.findChildren(Text):
            w.restyle()
        self.update()


class Avatar(QWidget):
    def __init__(self, initial: str):
        super().__init__()
        self.initial = initial
        self.setFixedSize(u(52), u(52))

    def paintEvent(self, ev):
        t = tk.T
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        g = QLinearGradient(0, 0, self.width(), self.height())
        g.setColorAt(0, C(t.accent))
        g.setColorAt(1, C(t.accent_dark))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(self.rect())
        p.setPen(C(t.on_accent))
        p.setFont(font(22, 700))
        p.drawText(self.rect(), Qt.AlignCenter, self.initial)


class BackButton(QWidget):
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedSize(u(46), u(46))
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.setAccessibleName("Back")
        self._h = 0.0
        self._a = anim.make(self, anim.FAST)
        self._a.valueChanged.connect(lambda v: (setattr(self, "_h", float(v)), self.update()))

    def enterEvent(self, e):
        self._a.stop(); self._a.setStartValue(self._h); self._a.setEndValue(1.0); self._a.start()

    def leaveEvent(self, e):
        self._a.stop(); self._a.setStartValue(self._h); self._a.setEndValue(0.0); self._a.start()

    def mouseReleaseEvent(self, e):
        self.clicked.emit()

    def paintEvent(self, ev):
        t = tk.T
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(C(mix(t.chip, t.chip_hover, self._h)))
        p.drawEllipse(self.rect().adjusted(1, 1, -1, -1))
        p.setPen(QPen(C(t.text), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        c, s = self.rect().center(), u(5.5)
        path = QPainterPath(QPointF(c.x() + s / 2, c.y() - s))
        path.lineTo(c.x() - s / 2, c.y())
        path.lineTo(c.x() + s / 2, c.y() + s)
        p.drawPath(path)


class TooltipSwitch(QFrame):
    """Capsule with caption + Toggle."""

    toggled = Signal(bool)

    def __init__(self, on: bool):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(u(18), u(8), u(16), u(8))
        lay.setSpacing(u(12))
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(Text("Tooltip Mode", 16, 700))
        self.sub = Text("", 12, 500, "muted")
        col.addWidget(self.sub)
        lay.addLayout(col)
        self.toggle = Toggle(on)
        self.toggle.setAccessibleName("Tooltip Mode")
        self.toggle.toggled.connect(self._t)
        lay.addWidget(self.toggle)
        self._set(on)

    def _set(self, on: bool) -> None:
        self.sub.setText("On · hover for help" if on else "Off")
        self.sub.set_role("accent" if on else "muted")

    def _t(self, on: bool) -> None:
        self._set(on)
        self.toggled.emit(on)

    def paintEvent(self, ev):
        t = tk.T
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.height() / 2, self.height() / 2)
        p.fillPath(path, C(t.card_a))
        p.setPen(QPen(C(t.border), 1))
        p.drawPath(path)


class Header(QWidget):
    tooltip_toggled = Signal(bool)
    search_requested = Signal(str)
    search_chosen = Signal(object)

    def __init__(self, hostname: str, tooltip_on: bool):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(u(4), 0, 0, 0)
        lay.setSpacing(u(16))
        self.back = BackButton()
        self.back.hide()
        lay.addWidget(self.back)
        left = QVBoxLayout()
        left.setSpacing(0)
        self.sub = Text(hostname, 19, 500, "muted")
        self.title = Text("Home", 36, 700)
        left.addWidget(self.sub)
        left.addWidget(self.title)
        lay.addLayout(left)
        lay.addStretch()
        self.search = SearchField("Search changes, apps, services…", "Ctrl K", 400)
        self.search.submitted.connect(self.search_requested)
        self.search.chosen.connect(self.search_chosen)
        lay.addWidget(self.search)
        self.tip = TooltipSwitch(tooltip_on)
        self.tip.toggled.connect(self.tooltip_toggled)
        self.toggle = self.tip.toggle
        lay.addWidget(self.tip)
        user = getpass.getuser()
        lay.addWidget(Avatar(user[:1].upper() or "U"))
        self.ucol = QWidget()
        ul = QVBoxLayout(self.ucol)
        ul.setContentsMargins(0, 0, 0, 0)
        ul.setSpacing(0)
        ul.addWidget(Text(hostname, 13, 500, "muted"))
        ul.addWidget(Text(user, 17, 600))
        lay.addWidget(self.ucol)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        narrow = self.width() < u(1180)
        self.ucol.setVisible(not narrow)
        self.search.setFixedWidth(u(300 if narrow else 400))

    def focus_search(self) -> None:
        self.search.focus_field()

    def restyle(self) -> None:
        for w in self.findChildren(Text):
            w.restyle()
        self.update()

    def set_page(self, title: str, sub: str | None = None, back: bool = False) -> None:
        self.title.setText(title)
        if sub is not None:
            self.sub.setText(sub)
        self.back.setVisible(back)


class Pages(QStackedWidget):
    """Stack with a short fade when switching pages."""

    def fade_to(self, index: int) -> None:  # kept for API compatibility: page switches are instant by design
        self.setCurrentIndex(index)
