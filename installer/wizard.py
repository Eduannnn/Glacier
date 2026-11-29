"""Live desktop installer for the pinned NixOS gaming system."""
import json
import os
import sys
from pathlib import Path
from zoneinfo import available_timezones

from PyQt6.QtCore import QProcess, Qt
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFormLayout, QLabel, QLineEdit,
    QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from appearance import apply_appearance
from preferences import FIELDS, validate

BACKEND = os.environ["NIXOS_INSTALLATION_BACKEND"]


def enum_box(field):
    box = QComboBox()
    box.addItems(FIELDS[field]["enum"])
    return box


class Installer(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Install NixOS")
        self.resize(760, 700)
        self.disk = QComboBox()
        self.refresh = QPushButton("Refresh disks")
        self.username = QLineEdit()
        self.host = QLineEdit("nixos")
        self.password = QLineEdit()
        self.password_again = QLineEdit()
        for field in (self.password, self.password_again):
            field.setEchoMode(QLineEdit.EchoMode.Password)
            field.setMaxLength(256)
        self.timezone = QComboBox()
        self.timezone.setEditable(True)
        self.timezone.addItems(sorted(available_timezones()))
        self.timezone.setCurrentText("Etc/UTC")
        self.keyboard = enum_box("keyboard")
        self.locale = enum_box("locale")
        self.graphics = QComboBox()
        for key, label in [
            ("auto", "Automatic"), ("mesa", "Mesa (AMD, Intel or virtual GPU)"),
            ("nvidia-open", "NVIDIA with open kernel modules"),
            ("nvidia-proprietary", "NVIDIA with proprietary kernel modules"),
        ]:
            self.graphics.addItem(label, key)
        self.detected = QLabel()
        self.autologin = QCheckBox("Start Steam automatically without a Linux login")
        self.autologin.setChecked(True)
        self.decky = QCheckBox("Install Decky Loader for Steam plugins")
        self.decky.setToolTip("Requires internet access. Only install plugins you trust.")
        self.swap_size = QSpinBox()
        swap = FIELDS["swapGiB"]
        self.swap_size.setRange(swap["minimum"], swap["maximum"])
        self.swap_size.setValue(swap["default"])
        self.swap_size.setSuffix(" GiB")
        self.swap_size.setSpecialValueText("Disabled")
        self.confirm = QLineEdit()
        self.wipe = QLabel()
        self.wipe.setWordWrap(True)
        self.form = QWidget()
        form = QFormLayout(self.form)
        for label, field in [
            ("Target disk", self.disk), ("", self.refresh), ("Username", self.username),
            ("Linux password", self.password), ("Repeat password", self.password_again),
            ("Hostname", self.host), ("Time zone", self.timezone), ("Keyboard layout", self.keyboard),
            ("Language", self.locale), ("Graphics profile", self.graphics), ("Detected", self.detected),
            ("Startup", self.autologin), ("Optional software", self.decky), ("Swap size", self.swap_size), ("", self.wipe), ("Confirm disk erase", self.confirm),
        ]:
            form.addRow(label, field)
        self.start = QPushButton("Erase selected disk and install")
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.progress = QProgressBar()
        self.progress.hide()
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.document().setMaximumBlockCount(500)
        layout = QVBoxLayout(self)
        layout.addWidget(self.form)
        layout.addWidget(self.start)
        layout.addWidget(self.status)
        layout.addWidget(self.progress)
        layout.addWidget(self.log, 1)
        self.restart = QPushButton("Restart")
        self.restart.hide()
        layout.addWidget(self.restart)
        self.restart.clicked.connect(lambda: QProcess.startDetached("systemctl", ["reboot"]))
        self.refresh.clicked.connect(self.reload)
        self.disk.currentIndexChanged.connect(self.selected)
        self.confirm.textChanged.connect(self.confirmed)
        self.start.clicked.connect(self.install)
        self.lookup = QProcess(self)
        self.lookup.finished.connect(self.populate)
        self.lookup.errorOccurred.connect(lambda _: self.status.setText(self.lookup.errorString()))
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.drain)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(lambda _: self.failed(self.process.errorString()))
        self.reload()

    def reload(self):
        self.refresh.setEnabled(False)
        self.disk.clear()
        self.disk.addItem("Select a disk", None)
        self.status.setText("Looking for eligible disks…")
        self.lookup.start(BACKEND, ["disks"])

    def populate(self, code, _status):
        self.refresh.setEnabled(True)
        if code:
            self.status.setText(bytes(self.lookup.readAllStandardError()).decode(errors="replace"))
            return
        found = json.loads(bytes(self.lookup.readAllStandardOutput()))
        self.detected.setText(found["graphics"])
        for disk in found["disks"]:
            label = f'{disk["path"]} • {disk["model"] or "Disk"} • {disk["size"] / 10**9:.1f} GB'
            label += f' • {disk["wwn"] or disk["serial"]}'
            self.disk.addItem(label, disk)
        self.status.setText(
            "Select the disk you want to erase." if found["disks"] else
            "No eligible disks. Use an unmounted disk of at least 24 GiB with a hardware identifier."
        )

    def selected(self):
        self.confirm.clear()
        disk = self.disk.currentData()
        self.wipe.setText(
            f'Every partition and file on {disk["path"]} will be erased. Type ERASE {Path(disk["path"]).name} to continue.'
            if disk else ""
        )
        self.confirmed()

    def confirmed(self):
        disk = self.disk.currentData()
        self.start.setEnabled(bool(disk and self.confirm.text() == f'ERASE {Path(disk["path"]).name}'))

    def install(self):
        password = self.password.text()
        if password != self.password_again.text() or len(password) < 8:
            QMessageBox.warning(self, "Check password", "Enter matching passwords of at least eight characters.")
            return
        try:
            values = validate({
                "hostname": self.host.text(), "timezone": self.timezone.currentText(),
                "keyboard": self.keyboard.currentText(), "locale": self.locale.currentText(),
                "autoLogin": self.autologin.isChecked(), "decky": self.decky.isChecked(),
                "swapGiB": self.swap_size.value(),
            })
        except ValueError as exc:
            QMessageBox.warning(self, "Check preferences", str(exc))
            return
        disk = self.disk.currentData()
        if QMessageBox.question(
            self, "Confirm disk erase", f'Erase {self.disk.currentText()} and install NixOS?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        ) != QMessageBox.StandardButton.Yes:
            return
        request = dict(values, disk=disk, password=password, username=self.username.text(),
                       confirm=self.confirm.text(), graphics=self.graphics.currentData())
        self.password.clear()
        self.password_again.clear()
        self.form.setEnabled(False)
        self.start.setEnabled(False)
        self.progress.setRange(0, 0)
        self.progress.show()
        self.log.clear()
        self.status.setText("Installing. Leave the installer open until it finishes.")
        self.process.start("sudo", ["-n", BACKEND, "install"])
        self.process.write(json.dumps(request).encode() + b"\n")
        self.process.closeWriteChannel()

    def drain(self):
        self.log.moveCursor(self.log.textCursor().MoveOperation.End)
        self.log.insertPlainText(bytes(self.process.readAllStandardOutput()).decode(errors="replace"))

    def finished(self, code, status):
        self.drain()
        if status != QProcess.ExitStatus.NormalExit or code:
            self.failed("Installation stopped. Review the details below before retrying.")
            return
        self.progress.hide()
        self.restart.show()
        self.status.setText("Installation complete. Restart and remove the installation media.")

    def failed(self, message):
        self.progress.hide()
        self.form.setEnabled(True)
        self.confirm.clear()
        self.status.setText(message)

    def closeEvent(self, event):
        if self.process.state() != QProcess.ProcessState.NotRunning:
            event.ignore()
        else:
            event.accept()


app = QApplication(sys.argv)
apply_appearance(app)
window = Installer()
window.show()
sys.exit(app.exec())
