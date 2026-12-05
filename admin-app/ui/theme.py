"""Dark engineering theme: palette, fonts and global stylesheet."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

BG = "#070a0f"
BG_ALT = "#0b1018"
PANEL = "#0f151f"
PANEL_ALT = "#141c28"
RAISED = "#192231"
BORDER = "#243244"
BORDER_LIGHT = "#31445c"
TEXT = "#dce6f2"
MUTED = "#7f91a8"
DIM = "#5a6a7e"
ACCENT = "#ff7a1a"
ACCENT_DIM = "#b8560f"
CYAN = "#3fc6e8"
GREEN = "#4fd18b"
AMBER = "#ffb347"
RED = "#ff5d5d"
PURPLE = "#a78bfa"

MONO = "Cascadia Mono, Consolas, monospace"
BODY = "Segoe UI"


def qcolor(value: str, alpha: int = 255) -> QColor:
    color = QColor(value)
    color.setAlpha(alpha)
    return color


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    font = QFont(BODY, 10)
    app.setFont(font)

    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(BG))
    palette.setColor(QPalette.WindowText, QColor(TEXT))
    palette.setColor(QPalette.Base, QColor(PANEL))
    palette.setColor(QPalette.AlternateBase, QColor(PANEL_ALT))
    palette.setColor(QPalette.Text, QColor(TEXT))
    palette.setColor(QPalette.Button, QColor(PANEL_ALT))
    palette.setColor(QPalette.ButtonText, QColor(TEXT))
    palette.setColor(QPalette.Highlight, QColor(ACCENT))
    palette.setColor(QPalette.HighlightedText, QColor("#0a0d12"))
    palette.setColor(QPalette.ToolTipBase, QColor(PANEL_ALT))
    palette.setColor(QPalette.ToolTipText, QColor(TEXT))
    palette.setColor(QPalette.PlaceholderText, QColor(DIM))
    app.setPalette(palette)
    app.setStyleSheet(STYLESHEET)


STYLESHEET = f"""
* {{
    outline: none;
}}
QWidget {{
    color: {TEXT};
    background: transparent;
    selection-background-color: {ACCENT};
    selection-color: #0a0d12;
}}
QMainWindow, QDialog {{
    background: {BG};
}}
QFrame#Card, QFrame#Panel {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 6px;
}}
QFrame#SubCard {{
    background: {PANEL_ALT};
    border: 1px solid {BORDER};
    border-radius: 4px;
}}
QLabel#PageTitle {{
    font-size: 20px;
    font-weight: 600;
    letter-spacing: 1px;
    color: {TEXT};
}}
QLabel#SectionTitle {{
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 2px;
    color: {MUTED};
}}
QLabel#Mono {{
    font-family: {MONO};
    color: {TEXT};
}}
QLabel#Muted {{ color: {MUTED}; }}
QLabel#Dim {{ color: {DIM}; }}
QLabel#Accent {{ color: {ACCENT}; font-weight: 600; }}
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QComboBox {{
    background: {BG_ALT};
    border: 1px solid {BORDER};
    border-radius: 4px;
    padding: 7px 9px;
    color: {TEXT};
    selection-background-color: {ACCENT_DIM};
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus,
QDoubleSpinBox:focus, QDateEdit:focus, QComboBox:focus {{
    border-color: {ACCENT};
}}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{
    color: {DIM};
    background: {PANEL};
}}
QComboBox::drop-down {{
    border: none;
    width: 22px;
}}
QComboBox QAbstractItemView {{
    background: {PANEL_ALT};
    border: 1px solid {BORDER_LIGHT};
    selection-background-color: {ACCENT_DIM};
    padding: 4px;
}}
QPushButton {{
    background: {PANEL_ALT};
    border: 1px solid {BORDER_LIGHT};
    border-radius: 4px;
    padding: 7px 14px;
    color: {TEXT};
    font-weight: 500;
}}
QPushButton:hover {{
    border-color: {ACCENT};
    color: #ffffff;
}}
QPushButton:pressed {{
    background: {RAISED};
}}
QPushButton:disabled {{
    color: {DIM};
    border-color: {BORDER};
}}
QPushButton#Primary {{
    background: {ACCENT};
    border: 1px solid {ACCENT};
    color: #12100c;
    font-weight: 700;
}}
QPushButton#Primary:hover {{
    background: #ff8f3d;
}}
QPushButton#Primary:disabled {{
    background: #3a2a1a;
    border-color: #4a3a28;
    color: #8a7a68;
}}
QPushButton#Danger {{
    border-color: #5c2a2a;
    color: {RED};
}}
QPushButton#Danger:hover {{
    border-color: {RED};
    background: #2a1515;
}}
QPushButton#Danger:disabled {{
    border-color: #3a2424;
    color: #7a5a5a;
}}
QPushButton#Ghost {{
    background: transparent;
    border: 1px solid {BORDER};
}}
QPushButton#Nav {{
    background: transparent;
    border: none;
    border-left: 3px solid transparent;
    border-radius: 0;
    padding: 11px 16px;
    text-align: left;
    color: {MUTED};
    font-weight: 600;
    letter-spacing: 1px;
}}
QPushButton#Nav:hover {{
    color: {TEXT};
    background: {PANEL};
}}
QPushButton#Nav:checked {{
    color: {ACCENT};
    border-left: 3px solid {ACCENT};
    background: {PANEL};
}}
QTableWidget, QListWidget, QTreeWidget {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 4px;
    gridline-color: {BORDER};
    alternate-background-color: {PANEL_ALT};
}}
QTableWidget::item, QListWidget::item {{
    padding: 6px;
    border: none;
}}
QTableWidget::item:selected, QListWidget::item:selected {{
    background: {ACCENT_DIM};
    color: #ffffff;
}}
QHeaderView::section {{
    background: {BG_ALT};
    color: {MUTED};
    border: none;
    border-bottom: 1px solid {BORDER};
    border-right: 1px solid {BORDER};
    padding: 7px 8px;
    font-size: 9px;
    font-weight: 700;
    letter-spacing: 1px;
}}
QTableCornerButton::section {{
    background: {BG_ALT};
    border: none;
}}
QScrollBar:vertical {{
    background: {BG_ALT};
    width: 10px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: {BORDER_LIGHT};
    min-height: 28px;
    border-radius: 4px;
}}
QScrollBar::handle:vertical:hover {{ background: {ACCENT_DIM}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar:horizontal {{
    background: {BG_ALT};
    height: 10px;
}}
QScrollBar::handle:horizontal {{
    background: {BORDER_LIGHT};
    min-width: 28px;
    border-radius: 4px;
}}
QCheckBox {{
    spacing: 8px;
    color: {TEXT};
}}
QCheckBox::indicator {{
    width: 15px;
    height: 15px;
    border: 1px solid {BORDER_LIGHT};
    border-radius: 3px;
    background: {BG_ALT};
}}
QCheckBox::indicator:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
}}
QTabWidget::pane {{
    border: 1px solid {BORDER};
    border-radius: 4px;
    top: -1px;
}}
QTabBar::tab {{
    background: {BG_ALT};
    color: {MUTED};
    padding: 8px 16px;
    border: 1px solid {BORDER};
    border-bottom: none;
}}
QTabBar::tab:selected {{
    color: {ACCENT};
    background: {PANEL};
}}
QGroupBox {{
    border: 1px solid {BORDER};
    border-radius: 4px;
    margin-top: 14px;
    padding-top: 10px;
    color: {MUTED};
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 5px;
    font-size: 9px;
    font-weight: 700;
    letter-spacing: 1px;
}}
QToolTip {{
    background: {PANEL_ALT};
    color: {TEXT};
    border: 1px solid {BORDER_LIGHT};
    padding: 6px;
}}
QMenu {{
    background: {PANEL_ALT};
    border: 1px solid {BORDER_LIGHT};
}}
QMenu::item:selected {{
    background: {ACCENT_DIM};
}}
QProgressBar {{
    background: {BG_ALT};
    border: 1px solid {BORDER};
    border-radius: 3px;
    text-align: center;
    color: {MUTED};
    height: 14px;
}}
QProgressBar::chunk {{
    background: {ACCENT};
    border-radius: 2px;
}}
QMessageBox {{
    background: {PANEL};
}}
"""
