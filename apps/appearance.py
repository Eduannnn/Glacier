"""Shared Glacier appearance for the desktop tools."""
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QIcon, QPalette
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizeGrip, QVBoxLayout, QWidget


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
        QFrame[glacierWindow="true"] { border: 1px solid #395366; background: #0b151f; }
        QWidget[glacierTitleBar="true"] { background: #101c27; }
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


class TitleBar(QWidget):
    def __init__(self, window, action, resizable):
        super().__init__(window)
        self.setProperty("glacierTitleBar", True)
        self.resizable = resizable
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 8, 8, 8)
        title = QLabel(window.windowTitle())
        title.setProperty("glacierHeading", True)
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(title)
        row.addStretch()
        if action is not None:
            row.addWidget(action)
        if resizable:
            self.add_control(row, "−", "Minimize", window.showMinimized)
            self.add_control(row, "□", "Maximize or restore", self.toggle_maximized)
        self.add_control(row, "×", "Close", window.close)

    def add_control(self, row, glyph, label, callback):
        control = QPushButton(glyph)
        control.setAccessibleName(label)
        control.setToolTip(label)
        control.setAutoDefault(False)
        control.setFixedWidth(34)
        control.clicked.connect(callback)
        row.addWidget(control)

    def toggle_maximized(self):
        window = self.window()
        if window.isMaximized():
            window.showNormal()
        else:
            window.showMaximized()

    def mousePressEvent(self, event):
        handle = self.window().windowHandle()
        if event.button() == Qt.MouseButton.LeftButton and handle and handle.startSystemMove():
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self.resizable and event.button() == Qt.MouseButton.LeftButton:
            self.toggle_maximized()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)


def window_layout(window, action=None, resizable=False):
    window.setWindowFlag(Qt.WindowType.FramelessWindowHint)
    shell = QVBoxLayout(window)
    shell.setContentsMargins(0, 0, 0, 0)
    frame = QFrame()
    frame.setProperty("glacierWindow", True)
    shell.addWidget(frame)
    frame_layout = QVBoxLayout(frame)
    frame_layout.setContentsMargins(1, 1, 1, 1)
    frame_layout.setSpacing(0)
    frame_layout.addWidget(TitleBar(window, action, resizable))
    content = QVBoxLayout()
    frame_layout.addLayout(content, 1)
    if resizable:
        grip = QSizeGrip(window)
        grip.setAccessibleName("Resize window")
        frame_layout.addWidget(grip, alignment=Qt.AlignmentFlag.AlignRight)
    return content
