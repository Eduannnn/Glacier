"""Run the standalone, simulated Glacier installer. No system operations."""
import argparse
import sys
from pathlib import Path

from PyQt6.QtCore import QTimer, QUrl, QRectF
from PyQt6.QtGui import QFont, QFontDatabase, QGuiApplication, QPainter, QPainterPath
from PyQt6.QtQml import QQmlApplicationEngine
from PyQt6.QtQuick import QQuickWindow

ROOT = Path(__file__).resolve().parent

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--windowed", action="store_true")
parser.add_argument("--fail", action="store_true", help="Simulate a write failure")
parser.add_argument("--size", default="1440x900", help="Window size in logical pixels")
parser.add_argument("--capture", type=Path, help="Save the design review screens")
args = parser.parse_args()
width, height = map(int, args.size.split("x"))
app = QGuiApplication(sys.argv[:1])
QQuickWindow.setDefaultAlphaBuffer(True)
app.setApplicationName("Glacier Installer Preview")
QFontDatabase.addApplicationFont(str(ROOT / "assets/Inter.ttf"))
QFontDatabase.addApplicationFont(str(ROOT / "assets/IBMPlexMono-Regular.ttf"))
app.setFont(QFont("Inter"))
engine = QQmlApplicationEngine()
engine.setInitialProperties({
    "width": width, "height": height, "capturing": bool(args.capture),
    "failDemo": args.fail
})
engine.load(QUrl.fromLocalFile(str(ROOT / "Main.qml")))
if not engine.rootObjects():
    sys.exit(1)
window: QQuickWindow = engine.rootObjects()[0]
if args.capture:
    args.capture.mkdir(parents=True, exist_ok=True)
    screens = iter([
        "menu", "power", "shutdown", "restart", "welcome", "mode", "repair",
        "disks", "account", "review", "confirm",
        "installing", "log", "error", "complete", "terminal", "parted", "desktop",
        "parted-new", "parted-format", "parted-usb"
    ])

    def advance():
        name = next(screens, None)
        if name is None:
            app.exit(0)
            return
        window.reviewScreen(name)

        def capture():
            image = window.grabWindow()

            if name == "terminal":
                # The software renderer returns an opaque rectangle for a
                # separate window. Composite only its rounded surface.
                terminal = next(win for win in app.topLevelWindows()
                                if win.objectName() == "terminalWindow")
                bounds = QRectF(terminal.geometry().translated(-window.position()))
                radius = terminal.property("cornerRadius")
                clip = QPainterPath()
                clip.addRoundedRect(bounds, radius, radius)
                painter = QPainter(image)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setClipPath(clip)
                painter.drawImage(bounds.topLeft(), terminal.grabWindow())
                painter.end()
            if image.isNull() or not image.save(str(args.capture / f"{name}.png")):
                app.exit(2)
                return
            advance()

        QTimer.singleShot(180, capture)

    window.show()
    QTimer.singleShot(300, advance)
elif args.windowed:
    window.show()
else:
    window.showFullScreen()
sys.exit(app.exec())
