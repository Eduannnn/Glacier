"""Desktop settings client. All privileged work happens in the system service."""
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import available_timezones

from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QProgressBar, QPushButton, QScrollArea, QTabWidget, QVBoxLayout, QWidget,
)

from appearance import apply_appearance
from client import request
from preferences import FIELDS, validate

BUSY = {"checking", "evaluating", "building", "preparing"}


class Results(QObject):
    received = pyqtSignal(str, object)


def button(title, callback, parent):
    control = QPushButton(title)
    control.clicked.connect(callback)
    parent.addWidget(control)
    return control


class Preferences(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("System Preferences")
        self.resize(760, 640)
        self.setMinimumSize(520, 440)
        self.executor = ThreadPoolExecutor(max_workers=2)
        self.results = Results()
        self.results.received.connect(self.receive)
        self.current = None
        self.reading = False
        self.waiting = False
        self.loaded = None
        self.fields = {}

        self.tabs = QTabWidget()
        preferences = QWidget()
        panel = QVBoxLayout(preferences)
        panel.setContentsMargins(20, 20, 20, 20)
        panel.setSpacing(14)
        groups = {
            "System": ("hostname", "timezone", "locale", "keyboard", "bluetooth", "ssh"),
            "Gaming and display": ("autoLogin", "defaultSession", "graphicsDriver", "adaptiveSync"),
            "Apps and services": ("decky", "sunshine", "lutris", "vlc", "automaticUpdates"),
        }
        labels = {
            "hostname": "Hostname", "timezone": "Time zone", "locale": "Language",
            "keyboard": "Keyboard layout", "bluetooth": "Bluetooth service",
            "decky": "Decky Loader", "ssh": "SSH server",
            "lutris": "Lutris", "vlc": "VLC media player",
            "sunshine": "Sunshine streaming", "automaticUpdates": "Prepare staged releases automatically",
            "autoLogin": "Sign in to Linux automatically", "defaultSession": "Default graphical session",
            "graphicsDriver": "Graphics driver", "adaptiveSync": "Gamescope adaptive sync",
        }
        for title, keys in groups.items():
            group = QGroupBox(title)
            form = QFormLayout(group)
            form.setVerticalSpacing(10)
            panel.addWidget(group)
            for key in keys:
                self.add_preference(form, key, labels[key])
        panel.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(preferences)
        page = QWidget()
        preferences_layout = QVBoxLayout(page)
        preferences_layout.addWidget(scroll)
        row = QHBoxLayout()
        row.addStretch()
        preferences_layout.addLayout(row)
        self.undo = button("Discard edits", self.fill, row)
        self.apply_button = button("Apply changes", self.apply, row)
        self.tabs.addTab(page, "Preferences")

        self.build_maintenance()

        self.state = QLabel("Connecting to the system settings service…")
        self.state.setWordWrap(True)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        heading = QLabel("System Preferences")
        heading.setStyleSheet("font-size: 22px; font-weight: 600;")
        layout.addWidget(heading)
        layout.addWidget(self.tabs)
        layout.addWidget(self.state)
        layout.addWidget(self.progress)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(1500)
        self.controls()
        self.poll()

    def add_preference(self, form, key, label):
        field = FIELDS[key]
        if field.get("type") == "boolean":
            control = QCheckBox()
        elif key == "timezone" or "enum" in field:
            control = QComboBox()
            control.setEditable(key == "timezone")
            control.addItems(sorted(available_timezones()) if key == "timezone" else field["enum"])
        else:
            control = QLineEdit()
        self.fields[key] = control
        form.addRow(label, control)

    def build_maintenance(self):
        maintenance = QWidget()
        page = QVBoxLayout(maintenance)
        page.setContentsMargins(20, 20, 20, 20)
        page.setSpacing(14)
        updates = QGroupBox("System updates")
        actions = QVBoxLayout(updates)
        page.addWidget(updates)
        self.release = QLabel()
        self.update_label = QLabel()
        self.update_label.setWordWrap(True)
        self.generation = QComboBox()
        self.generation.currentIndexChanged.connect(self.controls)
        actions.addWidget(self.release)
        actions.addWidget(self.update_label)
        self.channels = QComboBox()
        self.channels.addItem("Glacier Stable", "stable")
        self.channels.addItem("Glacier Beta", "beta")
        actions.addWidget(self.channels)
        self.channel_button = button("Set update channel",
                                     lambda: self.change("select-release-channel", self.channels.currentData()), actions)
        self.check_button = button("Check for updates", lambda: self.change("check-update"), actions)
        self.update_button = button("Prepare update", lambda: self.change("update"), actions)
        recovery = QGroupBox("Recovery")
        actions = QVBoxLayout(recovery)
        page.addWidget(recovery)
        actions.addWidget(QLabel("Choose a generation to start on the next restart."))
        actions.addWidget(self.generation)
        self.rollback = button("Restore selected generation", self.do_rollback, actions)
        self.reset = button("Restore default preferences", self.do_reset, actions)
        self.cancel = button("Cancel pending restart change", lambda: self.change("cancel"), actions)
        page.addStretch()
        self.tabs.addTab(maintenance, "Updates and Recovery")

    def submit(self, operation, payload=None):
        future = self.executor.submit(request, operation, payload, 3 if operation == "status" else 125)

        def complete(done):
            try:
                result = done.result()
            except (OSError, ValueError) as exc:
                result = exc
            self.results.received.emit(operation, result)

        future.add_done_callback(complete)

    def poll(self):
        if not self.reading:
            self.reading = True
            self.submit("status")

    def change(self, operation, payload=None):
        self.waiting = True
        self.state.setText("Waiting for administrator authentication…")
        self.controls()
        self.submit(operation, payload)

    def receive(self, operation, result):
        if operation != "status":
            self.waiting = False
            if isinstance(result, Exception):
                QMessageBox.warning(self, "System operation", str(result))
            self.poll()
            self.controls()
            return
        self.reading = False
        if isinstance(result, Exception):
            self.current = None
            self.state.setText("The settings service is unavailable. " + str(result))
            self.controls()
            return
        if self.current is None or self.current.get("osUpdateChannel") != result.get("osUpdateChannel"):
            self.channels.setCurrentIndex(self.channels.findData(result.get("osUpdateChannel")))
        self.current = result
        generation = result["current"]
        if self.loaded != generation:
            self.fill()
            self.loaded = generation
        self.release.setText(f'NixOS revision {result["release"][:12]} · running generation {generation}')
        update = result["update"]
        if update == "invalid":
            self.update_label.setText("The staged release has an invalid lock file.")
        elif update:
            self.update_label.setText(f"Maintainer-staged update available ({update[:12]}).")
        else:
            self.update_label.setText("No newer tested release is staged.")
        entries = [(f'{item["number"]} · {item["name"]}', item["number"])
                   for item in result["generations"] if item["hasSettings"]]
        current_entries = [(self.generation.itemText(i), self.generation.itemData(i))
                           for i in range(self.generation.count())]
        if entries != current_entries:
            selected = self.generation.currentData()
            self.generation.clear()
            for title, number in entries:
                self.generation.addItem(title, number)
            index = self.generation.findData(selected)
            if index != -1:
                self.generation.setCurrentIndex(index)
        if not self.waiting:
            self.state.setText(result["status"]["message"])
        self.controls()

    def fill(self):
        if not self.current:
            return
        for key, value in self.current["settings"].items():
            if key not in self.fields:
                continue
            widget = self.fields[key]
            if isinstance(widget, QCheckBox):
                widget.setChecked(value)
            elif isinstance(widget, QComboBox):
                widget.setCurrentText(value)
            else:
                widget.setText(value)

    def controls(self):
        available = bool(self.current) and not self.waiting
        pending = bool(self.current and self.current["pending"])
        busy = bool(self.current and self.current["status"]["stage"] in BUSY and not pending)
        enabled = available and not busy and not pending
        for widget in self.fields.values():
            widget.setEnabled(enabled)
        for widget in (self.apply_button, self.undo, self.reset, self.generation):
            widget.setEnabled(enabled)
        self.rollback.setEnabled(bool(enabled and self.generation.currentData() not in (None, self.current["current"])))
        selectable = bool(enabled and self.current.get("osUpdateChannel") in ("stable", "beta"))
        self.channels.setEnabled(selectable)
        self.channel_button.setEnabled(selectable)
        self.check_button.setEnabled(bool(enabled and self.current.get("updateChannel")))
        self.update_button.setEnabled(bool(enabled and self.current.get("update") not in (None, "invalid")))
        self.cancel.setEnabled(available and pending and not busy)
        self.progress.setVisible(self.waiting or busy)

    def apply(self):
        values = {}
        original = self.current["settings"]
        for key, widget in self.fields.items():
            if isinstance(widget, QCheckBox):
                value = widget.isChecked()
            elif isinstance(widget, QComboBox):
                value = widget.currentText()
            else:
                value = widget.text()
            if value != original[key]:
                values[key] = value
        try:
            self.change("apply", validate(dict(self.current["preferences"], **values)))
        except ValueError as exc:
            QMessageBox.warning(self, "Check preferences", str(exc))

    def do_reset(self):
        if self.confirm("Restore the default system preferences on the next restart?"):
            self.change("reset")

    def do_rollback(self):
        number = self.generation.currentData()
        if self.confirm(f"Start generation {number} and restore its system preferences on the next restart?"):
            self.change("rollback", number)

    def confirm(self, message):
        return QMessageBox.question(
            self, "Confirm change", message,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        ) == QMessageBox.StandardButton.Yes


app = QApplication([sys.argv[0]])
apply_appearance(app)
if sys.argv[1:] == ["--boot-recovery"]:
    generation = Path("/run/glacier-boot-recovery").read_text().strip()
    dialog = QMessageBox()
    dialog.setWindowTitle("Glacier boot recovery")
    dialog.setIcon(QMessageBox.Icon.Warning)
    dialog.setText(f"Glacier booted into the last safe generation (Generation {generation}).")
    dialog.setInformativeText("The scheduled update did not complete. You can review it in System Preferences.\n\n"
                              "Recovery report: /var/log/glacier/boot-recovery.log\n"
                              "System journal: /var/log/journal/")
    dialog.setDetailedText("Previous boot: journalctl -b -1\n"
                           "Glacier update service: journalctl -u nixos-user-settings.service\n"
                           "Current recovery service: journalctl -b -u glacier-boot-recovery.service")
    sys.exit(dialog.exec())
window = Preferences()
window.show()
sys.exit(app.exec())
