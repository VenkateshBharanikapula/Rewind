"""Virtualised views: only the rows on screen are ever painted, so 10 000 changes cost the same as 10.

* ChangeList: model/view + delegate for What Changed and Timeline (replaces hundreds of per-row card widgets).
* DictTableModel + FilterSortProxy: instant search and sort for Software/Services/Drivers/... tables.
"""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import QAbstractListModel, QAbstractTableModel, QModelIndex, QRectF, QSize, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QFontMetrics, QPainter, QPainterPath
from PySide6.QtWidgets import QAbstractItemView, QFrame, QListView, QStyle, QStyledItemDelegate, QTableView

from rewind.core.clock import fmt_local
from rewind.timeline.engine import TimelineEntry
from rewind.ui import tokens as tk
from rewind.ui.palettes import mix
from rewind.ui.parts import SEV_ROLE
from rewind.ui.tokens import C, font, u

ROW_ROLE = Qt.UserRole + 1


class ChangeModel(QAbstractListModel):
    """Rows are ("header", text, role, count) or ("entry", TimelineEntry, is_new)."""

    def __init__(self):
        super().__init__()
        self.rows: list[tuple] = []

    def set_rows(self, rows: list[tuple]) -> None:
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        if role == ROW_ROLE:
            return self.rows[index.row()]
        if role == Qt.DisplayRole:
            r = self.rows[index.row()]
            return r[1] if r[0] == "header" else r[1].title
        return None

    def flags(self, index):
        r = self.rows[index.row()] if index.isValid() else None
        if r and r[0] == "header":
            return Qt.ItemIsEnabled
        return Qt.ItemIsEnabled | Qt.ItemIsSelectable

    def nearest_entry(self, ts) -> int:
        best, best_d = -1, None
        for i, r in enumerate(self.rows):
            if r[0] == "entry":
                d = abs((r[1].ts - ts).total_seconds())
                if best_d is None or d < best_d:
                    best, best_d = i, d
        return best


class ChangeDelegate(QStyledItemDelegate):
    def __init__(self, show_date: bool = False):
        super().__init__()
        self.show_date = show_date

    def sizeHint(self, option, index):
        row = index.data(ROW_ROLE)
        return QSize(option.rect.width(), u(40) if row and row[0] == "header" else u(84))

    def paint(self, p: QPainter, option, index):
        row = index.data(ROW_ROLE)
        if not row:
            return
        t = tk.T
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(option.rect).adjusted(0, u(3), -u(4), -u(3))
        if row[0] == "header":
            p.setFont(font(14, 700))
            p.setPen(C(getattr(t, row[2])))
            head = f"{row[1]}   "
            p.drawText(QRectF(option.rect).adjusted(u(6), u(10), 0, 0), Qt.AlignLeft | Qt.AlignVCenter, head)
            p.setPen(C(t.muted))
            p.drawText(QRectF(option.rect).adjusted(u(6) + QFontMetrics(p.font()).horizontalAdvance(head), u(10), 0, 0),
                       Qt.AlignLeft | Qt.AlignVCenter, str(row[3]))
            p.restore()
            return
        e: TimelineEntry = row[1]
        selected, hover = bool(option.state & QStyle.State_Selected), bool(option.state & QStyle.State_MouseOver)
        path = QPainterPath()
        path.addRoundedRect(r, u(18), u(18))
        p.fillPath(path, C(t.accent_soft) if selected else C(mix(t.chip, t.chip_hover, 1.0 if hover else 0.0)))
        sev = C(getattr(t, SEV_ROLE[e.severity]))
        p.setPen(Qt.NoPen)
        p.setBrush(sev)
        p.drawRoundedRect(QRectF(r.left(), r.top() + u(14), u(4), r.height() - u(28)), u(2), u(2))
        x = r.left() + u(18)
        p.setFont(font(17, 700))
        p.setPen(C(t.text))
        when = fmt_local(e.ts, "%d %b  %H:%M") if self.show_date else fmt_local(e.ts, "%H:%M")
        tw = u(104 if self.show_date else 66)
        p.drawText(QRectF(x, r.top(), tw, u(38)), Qt.AlignLeft | Qt.AlignVCenter, when)
        x += tw + u(6)
        label = f"{e.severity.icon}  {e.severity.name}"      # icon + text: never colour alone
        p.setFont(font(12, 800))
        cw = QFontMetrics(p.font()).horizontalAdvance(label) + u(24)
        chip = QRectF(x, r.top() + u(10), cw, u(24))
        cp = QPainterPath()
        cp.addRoundedRect(chip, u(12), u(12))
        c = C(sev)
        c.setAlphaF(0.17)
        p.fillPath(cp, c)
        p.setPen(sev)
        p.drawText(chip, Qt.AlignCenter, label)
        x += cw + u(14)
        right = r.right() - u(16)
        if row[2]:
            p.setFont(font(12, 800))
            nw = QFontMetrics(p.font()).horizontalAdvance("NEW") + u(16)
            np_ = QRectF(right - nw, r.top() + u(12), nw, u(20))
            p.setPen(Qt.NoPen)
            p.setBrush(C(t.accent))
            p.drawRoundedRect(np_, u(10), u(10))
            p.setPen(C(t.on_accent))
            p.drawText(np_, Qt.AlignCenter, "NEW")
            right -= nw + u(10)
        p.setFont(font(16, 700))
        p.setPen(C(t.text))
        avail = int(max(10, right - x))
        p.drawText(QRectF(x, r.top() + u(4), avail, u(36)), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(p.font()).elidedText(e.title, Qt.ElideRight, avail))
        lines = e.detail.splitlines()
        sub = (lines[0] if lines else "") + (f"   (+{len(lines) - 1} more)" if len(lines) > 1 else "")
        p.setFont(font(14, 400))
        p.setPen(C(t.text2))
        w = int(r.width() - u(34))
        p.drawText(QRectF(r.left() + u(18), r.top() + u(40), w, u(34)), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(p.font()).elidedText(sub, Qt.ElideRight, w))
        p.restore()


class ChangeList(QListView):
    """Virtualised list of changes; emits `selected(entry)` (None for headers/cleared)."""

    selected = Signal(object)

    def __init__(self, show_date: bool = False):
        super().__init__()
        self._model = ChangeModel()
        self.setModel(self._model)
        self.setItemDelegate(ChangeDelegate(show_date))
        self.setFrameShape(QFrame.NoFrame)
        self.setMouseTracking(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setUniformItemSizes(False)
        self.setAccessibleName("List of changes")
        self.selectionModel().currentChanged.connect(self._cur)

    def set_rows(self, rows: list[tuple]) -> None:
        self._model.set_rows(rows)
        self.selected.emit(None)

    def _cur(self, cur: QModelIndex, _prev) -> None:
        row = cur.data(ROW_ROLE) if cur.isValid() else None
        self.selected.emit(row[1] if row and row[0] == "entry" else None)

    def jump_to(self, ts) -> None:
        i = self._model.nearest_entry(ts)
        if i >= 0:
            idx = self._model.index(i)
            self.setCurrentIndex(idx)
            self.scrollTo(idx, QAbstractItemView.PositionAtCenter)

    def count(self) -> int:
        return sum(1 for r in self._model.rows if r[0] == "entry")


class DictTableModel(QAbstractTableModel):
    """rows = list of dicts; columns = [(accessor(row)->str, header)]."""

    def __init__(self, columns: list[tuple[Any, str]]):
        super().__init__()
        self.columns, self.rows = columns, []

    def set_rows(self, rows: list[dict]) -> None:
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.columns)

    def data(self, index, role=Qt.DisplayRole):
        if index.isValid() and role in (Qt.DisplayRole, Qt.ToolTipRole):
            return self.columns[index.column()][0](self.rows[index.row()])
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return self.columns[section][1]
        return None


class FilterSortProxy(QSortFilterProxyModel):
    def __init__(self):
        super().__init__()
        self.setFilterCaseSensitivity(Qt.CaseInsensitive)
        self.setFilterKeyColumn(-1)
        self.setSortCaseSensitivity(Qt.CaseInsensitive)


def make_table_view(model: DictTableModel, widths: list[int]) -> tuple[QTableView, FilterSortProxy]:
    proxy = FilterSortProxy()
    proxy.setSourceModel(model)
    view = QTableView()
    view.setModel(proxy)
    view.setFrameShape(QFrame.NoFrame)
    view.setSortingEnabled(True)
    view.setAlternatingRowColors(True)
    view.setSelectionBehavior(QAbstractItemView.SelectRows)
    view.setSelectionMode(QAbstractItemView.SingleSelection)
    view.setEditTriggers(QAbstractItemView.NoEditTriggers)
    view.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    view.setShowGrid(False)
    view.verticalHeader().hide()
    view.verticalHeader().setDefaultSectionSize(u(40))
    view.horizontalHeader().setStretchLastSection(True)
    view.horizontalHeader().setHighlightSections(False)
    for i, w in enumerate(widths):
        view.setColumnWidth(i, u(w))
    return view, proxy
