"""Qt Quick live session. The standalone preview never imports this bridge."""
import json
import os
import sys
from pathlib import Path

from PyQt6.QtCore import QObject, QProcess, QLockFile, QUrl, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QGuiApplication, QFont, QFontDatabase
from PyQt6.QtQml import QQmlApplicationEngine
from PyQt6.QtQuick import QQuickWindow


class Live(QObject):
    drives = pyqtSignal("QVariantList")
    progress = pyqtSignal(str, str)
    finished = pyqtSignal(bool)
    problem = pyqtSignal(str)
    returned = pyqtSignal()

    def __init__(self, backend):
        super().__init__()
        self.backend = backend
        self.account = None
        self.rows = []
        self.job = ""
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.drain)
        self.process.finished.connect(self.done)
        self.process.errorOccurred.connect(self.error)

    def start(self, action, program, args, data=None):
        if self.job:
            return
        self.job = action
        self.buffer = bytearray()
        self.process.start(program, args)
        if data is not None:
            self.process.write(json.dumps(data).encode() + b"\n")
        self.process.closeWriteChannel()

    @pyqtSlot()
    def scan(self):
        if not self.job:
            self.rows = []
            self.start("scan", self.backend, ["inventory"])

    @pyqtSlot(str, str)
    def remember(self, username, password):
        self.account = (username, password) if username and password else None

    @pyqtSlot(int, str)
    def install(self, index, phrase):
        if self.job or not self.account or not 0 <= index < len(self.rows):
            self.progress.emit("", "Select the destination and enter the account details again.")
            self.finished.emit(False)
            return
        row = self.rows[index]
        username, password = self.account
        self.account = None
        if row["protectedMedia"] or phrase != "ERASE " + row["path"]:
            self.progress.emit("", "The destination confirmation did not match.")
            self.finished.emit(False)
            return
        request = dict(username=username, password=password, disk=row["identity"], confirm=phrase,
                       hostname="nixos", timezone="Etc/UTC", keyboard="us", locale="en_US.UTF-8",
                       autoLogin=True, decky=False, graphics="auto")
        self.start("install", "sudo", ["-n", "systemd-inhibit", "--what=sleep:shutdown:idle",
                   "--who=Glacier", "--why=Installing Glacier", self.backend, "install"], request)

    @pyqtSlot(str, int)
    def tool(self, name, index):
        if name == "terminal":
            self.start(name, "konsole", ["--separate", "--workdir", str(Path.home())])
        elif name == "parted" and 0 <= index < len(self.rows):
            row = self.rows[index]
            if not row["protectedMedia"]:
                self.selected = row["identity"]
                self.start("recheck", self.backend, ["inventory"])
        elif name in ("Restart", "Shut Down"):
            self.start("power", "systemctl", ["reboot" if name == "Restart" else "poweroff"])

    def drain(self):
        self.buffer.extend(bytes(self.process.readAllStandardOutput()))
        if self.job == "install":
            while b"\n" in self.buffer:
                line, _, self.buffer = self.buffer.partition(b"\n")
                text = line.decode(errors="replace").strip()
                self.progress.emit(text[14:] if text.startswith("GLACIER_STAGE ") else "", text)
        elif self.job not in ("scan", "recheck"):
            del self.buffer[:-4096]

    def error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.done(1, QProcess.ExitStatus.CrashExit)

    def done(self, code, status):
        self.drain()
        job, self.job = self.job, ""
        success = code == 0 and status == QProcess.ExitStatus.NormalExit
        if job == "install":
            if self.buffer:
                self.progress.emit("", self.buffer.decode(errors="replace"))
            if status == QProcess.ExitStatus.CrashExit:
                self.progress.emit("", self.process.errorString())
            self.finished.emit(success)
        elif job in ("scan", "recheck"):
            try:
                items = json.loads(self.buffer) if success else None
                if not isinstance(items, list):
                    raise ValueError()
            except ValueError:
                self.problem.emit("Unable to read the drive list. Refresh to try again.")
                return
            if job == "scan":
                self.rows = items
                self.drives.emit(items)
            elif any(item["identity"] == self.selected and not item["protectedMedia"] for item in items):
                self.start("parted", "gparted", [self.selected["path"]])
            else:
                self.problem.emit("Drive changed or in use. Refresh the drive list.")
        else:
            self.returned.emit()
            if not success:
                self.problem.emit("The requested action could not be completed.")


def main():
    app = QGuiApplication(sys.argv[:1])
    lock = QLockFile(os.path.join(os.environ["XDG_RUNTIME_DIR"], "glacier-installer.lock"))
    if not lock.tryLock(0):
        return 1
    app.setApplicationName("Glacier Installer")
    ui = Path(os.environ["GLACIER_UI"])
    for font in ("Inter.ttf", "IBMPlexMono-Regular.ttf"):
        QFontDatabase.addApplicationFont(str(ui / "assets" / font))
    app.setFont(QFont("Inter"))
    live = Live(os.environ["NIXOS_INSTALLATION_BACKEND"])
    engine = QQmlApplicationEngine()
    engine.setInitialProperties({"capturing": False, "failDemo": False, "live": live})
    engine.load(QUrl.fromLocalFile(str(ui / "Main.qml")))
    if not engine.rootObjects():
        return 1
    window: QQuickWindow = engine.rootObjects()[0]
    window.showFullScreen()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
