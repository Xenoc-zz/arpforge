"""Shared visual tokens + Qt theme for ArpIDE (and future plugin editors).

Pure-Python token dicts are importable without PySide6. ``build_qss``
builds the stylesheet string from the tokens; ``build_palette`` and
``apply_theme`` style a running QApplication. Kept in sync with
``docs/ui-review/04-design-tokens.svg``.
"""
from __future__ import annotations

import re

# --------------------------------------------------------------------------
# Color tokens (04-design-tokens.svg · 01 COLOR TOKENS)
# --------------------------------------------------------------------------
COLORS: dict[str, str] = {
    "bg_0": "#0B0E13",        # app chrome / deep background
    "bg_1": "#101318",        # panels
    "surface": "#151920",     # cards
    "surface_2": "#1F252F",   # controls / raised
    "border": "#2B313B",      # hairline borders
    "text": "#E6E6E6",
    "text_muted": "#9AA3B2",  # 5.4:1 on surface (AA)
    "accent": "#00D1B2",      # teal identity
    "anchor": "#3B82F6",      # blue  — anchor role
    "movement": "#F97316",    # orange — movement role
    "warning": "#FFD166",
    "danger": "#EF4444",
}

# Role / lane colours for the note grid and piano. Never colour alone —
# role is also encoded by marker shape (anchor=square, movement=round).
LANE_COLORS: dict[str, str] = {
    "anchor": COLORS["anchor"],
    "movement": COLORS["movement"],
    "accent": COLORS["accent"],
    "playhead": COLORS["accent"],
    "rest": "#3A4150",        # muted tick
    "lane_black": "#1A1F28",  # black-key lane shading
    "lane_white": "#12161E",  # white-key lane shading
    "held": COLORS["anchor"],
}

# --------------------------------------------------------------------------
# Metrics (04-design-tokens.svg · layout)
# --------------------------------------------------------------------------
METRICS: dict[str, int] = {
    "space": 4,               # base 4 px grid
    "radius_card": 10,
    "radius_control": 6,
    "focus_ring": 2,          # px accent focus ring
    "hit_target_plugin": 24,
    "hit_target_desktop": 28,
}

# --------------------------------------------------------------------------
# Typography (04-design-tokens.svg · type)
# --------------------------------------------------------------------------
FONTS: dict[str, object] = {
    "family": "Inter, 'Noto Sans', system-ui, sans-serif",
    "mono": "'JetBrains Mono', 'Noto Sans Mono', 'DejaVu Sans Mono', monospace",
    "size_display": 20,
    "size_title": 15,
    "size_body": 13,
    "size_label": 11,
    "size_value": 10,
}


def build_qss() -> str:
    """Return the application stylesheet string derived from the tokens."""
    qss = """* { font-family: $family; font-size: $size_body px; color: $text; }
QMainWindow, QDockWidget, QWidget { background: $bg_0; }
QToolBar { background: $bg_1; border: none; }
QWidget[card="true"] { background: $surface; border-radius: $radius_card px; }
QGroupBox {
    border: 1px solid $border;
    border-radius: $radius_card px;
    margin-top: 12px;
    background: $surface;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 4px;
    color: $text_muted;
    font-size: $size_label px;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}
QLabel { background: transparent; }
QLabel[muted="true"] { color: $text_muted; }
QPushButton {
    background: $surface_2;
    border: 1px solid $border;
    border-radius: $radius_control px;
    padding: 5px 12px;
    min-height: 20px;
}
QPushButton:hover { border-color: $accent; }
QPushButton:pressed { background: $bg_1; }
QPushButton:focus { border: $focus_ring px solid $accent; }
QPushButton:checked { background: $accent; color: $bg_0; font-weight: bold; border-color: $accent; }
QPushButton[primary="true"] { background: $accent; color: $bg_0; font-weight: 600; }
QPushButton[danger="true"] { border-color: $danger; color: $danger; }
QPushButton:disabled { color: $text_muted; }
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {
    background: $surface_2;
    border: 1px solid $border;
    border-radius: $radius_control px;
    padding: 3px 6px;
    min-height: 20px;
}
QComboBox::drop-down { border: none; width: 20px; }
QComboBox QAbstractItemView {
    background: $surface;
    border: 1px solid $border;
    selection-background-color: $surface_2;
}
QSlider::groove:horizontal {
    height: 4px;
    background: $surface_2;
    border-radius: 2px;
}
QSlider::sub-page:horizontal { background: $accent; border-radius: 2px; }
QSlider::handle:horizontal {
    background: $text;
    width: 12px;
    height: 12px;
    margin: -4px 0;
    border-radius: 6px;
}
QTabWidget::pane { border: 1px solid $border; }
QTabBar::tab {
    background: $bg_1;
    padding: 6px 14px;
    border: 1px solid $border;
    border-bottom: none;
    color: $text_muted;
}
QTabBar::tab:selected {
    background: $surface;
    color: $text;
    border-top: 2px solid $accent;
}
QScrollBar:vertical { background: $bg_0; width: 10px; }
QScrollBar::handle:vertical { background: $border; border-radius: 5px; min-height: 24px; }
QScrollBar:horizontal { background: $bg_0; height: 10px; }
QScrollBar::handle:horizontal { background: $border; border-radius: 5px; min-width: 24px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }
QScrollBar::handle:vertical:hover { background: $text_muted; }
QScrollArea { border: none; background: transparent; }
QCheckBox::indicator {
    width: 14px;
    height: 14px;
    border: 1px solid $border;
    border-radius: 3px;
    background: $surface_2;
}
QCheckBox::indicator:checked { background: $accent; border-color: $accent; }
QToolTip { background: $surface_2; color: $text; border: 1px solid $border; }
QStatusBar { background: $bg_1; color: $text_muted; }
"""
    tokens: dict[str, str] = {k: v for k, v in COLORS.items()}
    tokens.update({
        "radius_card": str(METRICS["radius_card"]),
        "radius_control": str(METRICS["radius_control"]),
        "focus_ring": str(METRICS["focus_ring"]),
        "family": str(FONTS["family"]),
        "size_body": str(FONTS["size_body"]),
        "size_label": str(FONTS["size_label"]),
    })
    return re.sub(r"\$(\w+)", lambda mt: tokens.get(mt.group(1), mt.group(0)), qss)


def build_palette():
    """Return a QPalette derived from the tokens (requires PySide6)."""
    from PySide6.QtGui import QColor, QPalette

    def q(hexcode: str):
        return QColor(hexcode)

    c = COLORS
    p = QPalette()
    p.setColor(QPalette.Window, q(c["bg_0"]))
    p.setColor(QPalette.WindowText, q(c["text"]))
    p.setColor(QPalette.Base, q(c["surface"]))
    p.setColor(QPalette.AlternateBase, q(c["bg_1"]))
    p.setColor(QPalette.Text, q(c["text"]))
    p.setColor(QPalette.Button, q(c["surface_2"]))
    p.setColor(QPalette.ButtonText, q(c["text"]))
    p.setColor(QPalette.Highlight, q(c["accent"]))
    p.setColor(QPalette.HighlightedText, q(c["bg_0"]))
    p.setColor(QPalette.PlaceholderText, q(c["text_muted"]))
    p.setColor(QPalette.ToolTipBase, q(c["surface_2"]))
    p.setColor(QPalette.ToolTipText, q(c["text"]))
    p.setColor(QPalette.Link, q(c["accent"]))
    return p


def apply_theme(app) -> None:
    """Apply the token stylesheet + palette to a running QApplication."""
    app.setStyleSheet(build_qss())
    app.setPalette(build_palette())
