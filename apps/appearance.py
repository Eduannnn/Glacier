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
