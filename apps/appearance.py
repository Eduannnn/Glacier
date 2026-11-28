"""Shared Glacier appearance for the desktop tools."""
from pathlib import Path

from PyQt6.QtGui import QColor, QIcon, QPalette


def apply_appearance(app):
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("glacier-icon.svg"))))
    palette = QPalette()
    for role, color in {
        "Window": "#0b151f", "WindowText": "#eaf3f6", "Base": "#101c27",
        "AlternateBase": "#172735", "Text": "#eaf3f6", "Button": "#172735",
        "ButtonText": "#eaf3f6", "Highlight": "#b9eff6", "HighlightedText": "#142c3b",
        "Link": "#b9eff6", "ToolTipBase": "#172735", "ToolTipText": "#eaf3f6",
    }.items():
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(color))
    for role in ("WindowText", "Text", "ButtonText"):
        palette.setColor(QPalette.ColorGroup.Disabled, getattr(QPalette.ColorRole, role), QColor("#8699a5"))
    app.setPalette(palette)

    app.setStyleSheet("""
        QGroupBox, QFrame[glacierCard="true"] {
            background-color: #101c27;
            border: 1px solid #294454;
            border-radius: 8px;
        }
        QGroupBox { margin-top: 12px; padding: 12px 8px 6px; }
        QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 5px; }
        QPushButton { border: 1px solid #395366; border-radius: 6px; padding: 6px 12px; }
        QPushButton:hover:enabled { background-color: #244257; }
        QPushButton:focus, QTabBar::tab:focus { border: 1px solid #b9eff6; }
        QPushButton[glacierPrimary="true"]:enabled {
            background-color: #b9eff6; color: #142c3b; border-color: #b9eff6;
        }
        QPushButton[glacierPrimary="true"]:hover { background-color: #e1faff; }
        QPushButton[glacierDestructive="true"]:enabled {
            background-color: #ae3544; color: #ffffff; border-color: #ef8b95;
        }
        QPushButton[glacierDestructive="true"]:hover:enabled { background-color: #922737; }
        QPushButton[glacierDestructive="true"]:focus { border-color: #ffffff; }
        QLabel[glacierHeading="true"] { font-size: 21px; font-weight: 600; }
        QTabBar::tab { padding: 7px 13px; }
        QTabBar::tab:selected { color: #b9eff6; border-bottom: 2px solid #b9eff6; }
    """)
