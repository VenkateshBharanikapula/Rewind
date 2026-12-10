"""Design tokens: scale, fonts and the active palette. Every colour in the UI comes from `T` at paint/build time."""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont

from rewind.ui import palettes
from rewind.ui.palettes import Palette, rgba_css

SCALE = 0.64          # reference units -> device-independent pixels (set by set_scale)
BASE_SCALE = 0.64


def u(n: float) -> int:
    return max(1, round(n * SCALE))


def fu(n: float) -> int:
    return max(8, round(n * SCALE))


def auto_scale(screen_height: int) -> float:
    """Pick a comfortable scale from the screen's logical height (1080 -> 0.64, 1440 -> 0.85)."""
    return max(0.56, min(0.95, screen_height / 1080 * BASE_SCALE))


def set_scale(percent: int, screen_height: int = 1080) -> float:
    """percent 0 = automatic; otherwise a multiplier of the base scale (100 = base)."""
    global SCALE
    SCALE = auto_scale(screen_height) if not percent else BASE_SCALE * percent / 100
    return SCALE


FONT_FAMILIES = ["Inter", "Segoe UI Variable Display", "Segoe UI", "Helvetica Neue", "Arial"]


def font(size_ref: float, weight: int = 400) -> QFont:
    f = QFont()
    f.setFamilies(FONT_FAMILIES)
    f.setPixelSize(fu(size_ref))
    f.setWeight(QFont.Weight(weight))
    return f


def C(v) -> QColor:
    if isinstance(v, QColor):
        return QColor(v)
    if isinstance(v, tuple):
        return QColor(*v)
    return QColor(v)


NOIR = palettes.build(True)
DAYLIGHT = palettes.build(False)
PALETTES = {"Neo's Noir": NOIR, "Daylight": DAYLIGHT}
T: Palette = NOIR
MODE = "dark"


def set_theme(mode: str = "dark", accent: str = "Emerald", system_dark: bool = True) -> Palette:
    """mode: dark | light | system (system uses `system_dark`)."""
    global T, MODE
    dark = system_dark if mode == "system" else mode != "light"
    MODE = "dark" if dark else "light"
    T = palettes.build(dark, accent)
    return T


def set_palette(name: str) -> Palette:  # backwards compatibility
    return set_theme("light" if name == "Daylight" else "dark", T.accent_name)


def stylesheet() -> str:
    t, r = T, rgba_css
    ctl_bg = t.chip
    return f"""
    * {{ color: {t.text}; selection-background-color: {t.accent_dark}; selection-color: #ffffff; outline: 0; }}
    QMainWindow, QWidget#root {{ background: {t.page}; }}
    QDialog, QMessageBox, QFileDialog, QInputDialog {{ background: {t.window}; }}
    QMessageBox QLabel, QDialog QLabel {{ background: transparent; color: {t.text}; }}
    QToolTip {{ background: {t.sidebar}; color: {t.text}; border: 1px solid {r(t.border)}; padding: {u(8)}px; border-radius: {u(8)}px; }}
    QMenu {{ background: {t.sidebar}; border: 1px solid {r(t.border)}; border-radius: {u(12)}px; padding: {u(6)}px; }}
    QMenu::item {{ padding: {u(9)}px {u(26)}px; border-radius: {u(8)}px; }}
    QMenu::item:selected {{ background: {r(t.accent_soft)}; }}
    QMenu::separator {{ height: 1px; background: {r(t.divider)}; margin: {u(6)}px {u(10)}px; }}
    QScrollBar:vertical {{ background: transparent; width: {u(11)}px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {t.track}; border-radius: {u(4)}px; min-height: 34px; }}
    QScrollBar::handle:vertical:hover {{ background: {t.faint}; }}
    QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; width: 0; background: none; }}
    QScrollBar:horizontal {{ background: transparent; height: {u(11)}px; margin: 2px; }}
    QScrollBar::handle:horizontal {{ background: {t.track}; border-radius: {u(4)}px; min-width: 34px; }}
    QTableWidget, QTableView, QTreeWidget, QListWidget, QListView, QPlainTextEdit, QTextEdit {{
        background: transparent; border: none; alternate-background-color: {t.table_alt};
        gridline-color: transparent; }}
    QListWidget::item {{ background: {t.chip}; border-radius: {u(14)}px; padding: {u(10)}px {u(14)}px; margin: 1px 0; }}
    QListWidget::item:hover {{ background: {t.chip_hover}; }}
    QListWidget::item:selected {{ background: {r(t.accent_soft)}; color: {t.text}; }}
    QHeaderView::section {{ background: transparent; color: {t.muted}; border: none; padding: {u(8)}px {u(10)}px; font-size: {fu(14)}px; font-weight: 600; }}
    QTableWidget::item, QTreeWidget::item {{ padding: {u(6)}px {u(8)}px; border: none; }}
    QTableView::item:selected, QTableWidget::item:selected, QTreeWidget::item:selected {{ background: {r(t.accent_soft)}; color: {t.text}; }}
    QTableWidget::item:hover, QTreeWidget::item:hover {{ background: {r(t.accent_hover)}; }}
    QComboBox, QLineEdit, QSpinBox, QDateTimeEdit {{
        background: {ctl_bg}; border: 1px solid {r(t.border)}; border-radius: {u(14)}px;
        padding: {u(8)}px {u(14)}px; font-size: {fu(16)}px; min-height: {u(26)}px; }}
    QComboBox:hover, QLineEdit:hover, QSpinBox:hover, QDateTimeEdit:hover {{ border-color: {t.faint}; }}
    QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QDateTimeEdit:focus {{ border: 1px solid {t.accent}; }}
    QComboBox::drop-down, QDateTimeEdit::drop-down {{ border: none; width: {u(30)}px; }}
    QComboBox QAbstractItemView {{ background: {t.sidebar}; border: 1px solid {r(t.border)}; border-radius: {u(10)}px;
        selection-background-color: {r(t.accent_soft)}; selection-color: {t.text}; padding: {u(4)}px; }}
    QCalendarWidget QWidget {{ background: {t.sidebar}; color: {t.text}; }}
    QCalendarWidget QAbstractItemView:enabled {{ selection-background-color: {t.accent_dark}; selection-color: #ffffff; }}
    QSpinBox::up-button, QSpinBox::down-button {{ width: {u(18)}px; border: none; background: transparent; }}
    QCheckBox {{ spacing: {u(10)}px; font-size: {fu(16)}px; }}
    QCheckBox::indicator {{ width: {u(22)}px; height: {u(22)}px; border-radius: {u(6)}px; border: 1px solid {t.faint}; background: transparent; }}
    QCheckBox::indicator:checked {{ background: {t.accent}; border-color: {t.accent}; }}
    QSlider::groove:horizontal {{ height: {u(6)}px; background: {t.track}; border-radius: {u(3)}px; }}
    QSlider::sub-page:horizontal {{ background: {t.accent}; border-radius: {u(3)}px; }}
    QSlider::handle:horizontal {{ background: {t.knob}; width: {u(20)}px; height: {u(20)}px; margin: -{u(7)}px 0; border-radius: {u(10)}px;
        border: 2px solid {t.accent}; }}
    QProgressBar {{ background: {t.track}; border: none; border-radius: {u(4)}px; height: {u(8)}px; text-align: center; }}
    QProgressBar::chunk {{ background: {t.accent}; border-radius: {u(4)}px; }}
    QTabBar::tab {{ background: transparent; color: {t.muted}; padding: {u(14)}px {u(30)}px; font-size: {fu(16)}px; font-weight: 600;
        border-bottom: 2px solid transparent; }}
    QTabBar::tab:hover {{ color: {t.text}; }}
    QTabBar::tab:selected {{ color: {t.text}; border-bottom: 2px solid {t.accent}; }}
    QTabWidget::pane {{ border: none; }}
    QSplitter::handle {{ background: transparent; }}
    QLabel {{ background: transparent; }}
    QLabel#muted {{ color: {t.muted}; }}
    {"".join(f'QLabel[role="{k}"] {{ color: {getattr(t, k)}; }}' for k in ("text", "text2", "muted", "faint", "green", "red", "amber", "blue", "purple", "accent"))}
    """
