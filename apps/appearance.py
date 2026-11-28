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
        QFrame[glacierEdgeToEdge="true"] { border: 0; }
        QWidget[glacierTitleBar="true"] { background: #101c27; }
        #preferencesSidebar QWidget[glacierTitleBar="true"] { background: transparent; }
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
        #preferencesSidebar {
            background: #111f2a; border-right: 1px solid #294454;
        }
        #preferencesSidebar QLineEdit {
            background: #09151f; border: 1px solid #345060; border-radius: 7px;
            color: #eaf3f6; placeholder-text-color: #a0b4c2; padding: 7px 8px;
        }
        #preferencesSidebar QLineEdit:focus { border-color: #b9eff6; }
        #preferencesSidebar QListWidget { background: transparent; border: 0; outline: 0; }
        #preferencesSidebar QListWidget::item {
            border: 1px solid transparent; border-radius: 6px; padding-left: 8px;
        }
        #preferencesSidebar QListWidget::item:hover { background: #1a303f; }
        #preferencesSidebar QListWidget::item:selected {
            background: #1a3949; border-left: 3px solid #8bdaeb; color: #d6faff; padding-left: 6px;
        }
        #preferencesSidebar QListWidget::item:focus { border-top-color: #79acbe; border-bottom-color: #79acbe; }
        #preferencesContent QScrollArea, #preferencesContent QWidget[glacierSection="true"] { background: #0b151f; }
        #preferencesContent QGroupBox { margin-top: 0; padding: 0; }
        #preferencesContent QGroupBox[glacierTitled="true"] { margin-top: 9px; padding: 10px; }
        QLabel[glacierHeading="true"] { font-size: 21px; font-weight: 600; }
        QTabBar::tab { padding: 7px 13px; }
        QTabBar::tab:selected { color: #b9eff6; border-bottom: 2px solid #b9eff6; }
    """)


class TitleBar(QWidget):
    def __init__(self, window, resizable, title_inset, *, brand=None, title=None, controls=True):
        super().__init__(window)
        self.setProperty("glacierTitleBar", True)
        self.resizable = resizable
        row = QHBoxLayout(self)
        row.setContentsMargins(title_inset, 8, 8, 8)
        if brand:
            logo = QLabel()
            logo.setPixmap(window.windowIcon().pixmap(26, 26))
            logo.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            row.addWidget(logo, alignment=Qt.AlignmentFlag.AlignVCenter)
        text = window.windowTitle() if title is None else title
        if text:
            label = QLabel(text)
            label.setProperty("glacierHeading", True)
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            row.addWidget(label, alignment=Qt.AlignmentFlag.AlignVCenter)
        row.addStretch()
        if not controls:
            return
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


def window_layout(window, *, resizable=False, brand=None, title_inset=14, sidebar=None):
    window.setWindowFlag(Qt.WindowType.FramelessWindowHint)
    shell = QVBoxLayout(window)
    shell.setContentsMargins(0, 0, 0, 0)
    frame = QFrame()
    frame.setProperty("glacierWindow", True)
    shell.addWidget(frame)
    frame_layout = QVBoxLayout()
    frame_layout.setSpacing(0)
    if sidebar is None:
        frame.setLayout(frame_layout)
        frame_layout.setContentsMargins(1, 1, 1, 1)
        frame_layout.addWidget(TitleBar(window, resizable, title_inset, brand=brand, title=brand))
    else:
        frame.setProperty("glacierEdgeToEdge", True)
        columns = QHBoxLayout(frame)
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setSpacing(0)
        columns.addWidget(sidebar)
        columns.addLayout(frame_layout, 1)
        sidebar.layout().insertWidget(0, TitleBar(window, resizable, 0, brand=brand, title=brand, controls=False))
        frame_layout.addWidget(TitleBar(window, resizable, title_inset, title=""))
    content = QVBoxLayout()
    frame_layout.addLayout(content, 1)
    if resizable:
        grip = QSizeGrip(window)
        grip.setAccessibleName("Resize window")
        frame_layout.addWidget(grip, alignment=Qt.AlignmentFlag.AlignRight)
    return content
