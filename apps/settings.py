"""Desktop settings client. All privileged work happens in the system service."""
import sys
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import available_timezones

from PyQt6.QtCore import QObject, QSignalBlocker, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QFrame, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QProgressBar, QPushButton,
    QScrollArea, QSpinBox, QStackedWidget, QVBoxLayout, QWidget,
)

from appearance import apply_appearance, window_layout
from client import CHANNEL_LABELS, UPDATE_CHECK_TIMEOUT, available_update, request, restart
from preferences import FIELDS, validate
from recovery_dialog import read_report, show_recovery

BUSY = {"checking", "evaluating", "building", "preparing", "activating"}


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
        self.setWindowTitle("Glacier Settings")
        self.resize(880, 600)
        self.setMinimumSize(620, 440)
        self.executor = ThreadPoolExecutor(max_workers=2)
        self.results = Results()
        self.results.received.connect(self.receive)
        self.current = None
        self.reading = False
        self.waiting = False
        self.loaded = None
        self.fields = {}
        self.preference_sections = []
        self.applied_section = None

        sidebar = QFrame()
        sidebar.setObjectName("preferencesSidebar")
        sidebar.setFixedWidth(198)
        navigation = QVBoxLayout(sidebar)
        navigation.setContentsMargins(12, 4, 12, 10)
        navigation.setSpacing(12)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a setting")
        self.search.setAccessibleName("Find a setting")
        self.search.setClearButtonEnabled(True)
        navigation.addWidget(self.search)
        self.sections = QListWidget()
        self.sections.setAccessibleName("Settings sections")
        self.sections.setSpacing(3)
        navigation.addWidget(self.sections, 1)
        self.update_notice = button("Update available", self.open_updates, navigation)
        self.update_notice.setProperty("glacierPrimary", True)
        self.update_notice.hide()

        main = window_layout(self, resizable=True, brand="Glacier", sidebar=sidebar)
        main.setContentsMargins(24, 19, 24, 12)
        main.setSpacing(12)
        self.pages = QStackedWidget()
        self.pages.setObjectName("preferencesContent")
        main.addWidget(self.pages, 1)

        groups = {
            "System": ("hostname", "timezone", "locale", "keyboard", "bluetooth", "ssh", "swapGiB", "selinuxMode"),
            "Gaming and display": ("autoLogin", "defaultSession", "graphicsDriver", "adaptiveSync", "performanceEpp"),
            "Apps and services": ("decky", "sunshine", "lutris", "vlc", "automaticUpdates", "upstreamNixUpdates"),
        }
        labels = {
            "swapGiB": "Swap size",
            "selinuxMode": "SELinux mode",
            "hostname": "Hostname", "timezone": "Time zone", "locale": "Language",
            "keyboard": "Keyboard layout", "bluetooth": "Bluetooth service",
            "decky": "Decky Loader", "ssh": "SSH server",
            "lutris": "Lutris", "vlc": "VLC media player",
            "sunshine": "Sunshine streaming", "automaticUpdates": "Prepare staged releases automatically",
            "upstreamNixUpdates": "Update Nix packages independently",
            "autoLogin": "Sign in to Linux automatically", "defaultSession": "Default graphical session",
            "graphicsDriver": "Graphics driver", "adaptiveSync": "Gamescope adaptive sync",
            "performanceEpp": "Intel performance EPP on Balanced at startup",
        }
        for title, keys in groups.items():
            self.preference_sections.append(keys)
            panel = self.add_section(title, " ".join(labels[key] for key in keys))
            group = QGroupBox()
            form = QFormLayout(group)
            form.setContentsMargins(16, 15, 16, 15)
            form.setVerticalSpacing(14)
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
            panel.insertWidget(panel.count() - 1, group)
            for key in keys:
                self.add_preference(form, key, labels[key])

        self.update_section = self.sections.count()
        self.build_maintenance()
        self.no_matches = QLabel("No settings match your search.")
        self.no_matches.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pages.addWidget(self.no_matches)
        self.sections.currentRowChanged.connect(self.select_section)
        self.search.textChanged.connect(self.filter_sections)

        self.state = QLabel("Connecting to the system settings service…")
        self.state.setWordWrap(True)
        main.addWidget(self.state)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        main.addWidget(self.progress)
        row = QHBoxLayout()
        row.addStretch()
        main.addLayout(row)
        self.restart_button = button("Restart now", self.do_restart, row)
        self.restart_button.setProperty("glacierPrimary", True)
        self.undo = button("Discard edits", lambda: self.fill(self.section_fields()), row)
        self.apply_button = button("Apply changes", self.apply, row)
        self.apply_button.setProperty("glacierPrimary", True)
        self.sections.setCurrentRow(0)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(1500)
        self.controls()
        self.poll()

    def add_section(self, title, keywords):
        item = QListWidgetItem(title)
        item.setSizeHint(QSize(0, 37))
        item.setData(Qt.ItemDataRole.UserRole, f"{title} {keywords}".casefold())
        self.sections.addItem(item)
        page = QWidget()
        page.setProperty("glacierSection", True)
        panel = QVBoxLayout(page)
        panel.setContentsMargins(0, 0, 2, 1)
        panel.setSpacing(14)
        heading = QLabel(title)
        heading.setProperty("glacierHeading", True)
        panel.addWidget(heading)
        panel.addStretch()
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(page)
        self.pages.addWidget(scroll)
        return panel

    def select_section(self, row):
        previous = self.pages.currentIndex()
        destination = row if row >= 0 else self.pages.count() - 1
        if previous == destination:
            self.controls()
            return
        keys = self.section_fields()
        if keys != self.applied_section and self.section_changes(keys):
            prompt = QMessageBox(self)
            prompt.setWindowTitle("Unsaved changes")
            prompt.setText("You have unsaved changes on this page.")
            save = prompt.addButton("Save changes", QMessageBox.ButtonRole.AcceptRole)
            discard = prompt.addButton("Discard changes", QMessageBox.ButtonRole.DestructiveRole)
            cancel = prompt.addButton(QMessageBox.StandardButton.Cancel)
            prompt.setEscapeButton(cancel)
            prompt.setDefaultButton(save)
            prompt.exec()
            choice = prompt.clickedButton()
            if choice is discard:
                self.fill(keys)
            elif choice is not save or not self.apply():
                if self.sections.item(previous).isHidden():
                    with QSignalBlocker(self.search):
                        self.search.clear()
                    for index in range(self.sections.count()):
                        self.sections.item(index).setHidden(False)
                with QSignalBlocker(self.sections):
                    self.sections.setCurrentRow(previous)
                return
        self.pages.setCurrentIndex(destination)
        self.controls()

    def filter_sections(self, query):
        terms = query.casefold().split()
        visible = []
        for row in range(self.sections.count()):
            item = self.sections.item(row)
            match = all(term in item.data(Qt.ItemDataRole.UserRole) for term in terms)
            item.setHidden(not match)
            if match:
                visible.append(row)
        if self.sections.currentRow() not in visible:
            self.sections.setCurrentRow(visible[0] if visible else -1)

    def section_fields(self):
        row = self.pages.currentIndex()
        return self.preference_sections[row] if 0 <= row < len(self.preference_sections) else ()

    def open_updates(self):
        with QSignalBlocker(self.search):
            self.search.clear()
        for row in range(self.sections.count()):
            self.sections.item(row).setHidden(False)
        self.sections.setCurrentRow(self.update_section)

    def add_preference(self, form, key, label):
        field = FIELDS[key]
        if field.get("type") == "boolean":
            control = QCheckBox()
        elif field.get("type") == "integer":
            control = QSpinBox()
            control.setRange(field["minimum"], field["maximum"])
            control.setSuffix(" GiB")
            control.setSpecialValueText("Disabled")
            control.setToolTip("Takes effect after restarting Glacier.")
        elif key == "selinuxMode":
            control = QComboBox()
            control.addItem("Disabled", "disabled")
            control.addItem("Permissive (experimental)", "permissive")
            control.setToolTip("Requires a restart. Permissive logs policy violations.")
            self.selinux_status = QLabel()
            form.addRow("Running SELinux mode", self.selinux_status)
        elif key == "timezone" or "enum" in field:
            control = QComboBox()
            control.setEditable(key == "timezone")
            control.addItems(sorted(available_timezones()) if key == "timezone" else field["enum"])
        else:
            control = QLineEdit()
        self.fields[key] = control
        form.addRow(label, control)

    def build_maintenance(self):
        page = self.add_section("Updates and recovery", "channel release rollback generation reset")
        updates = QGroupBox("System updates")
        updates.setProperty("glacierTitled", True)
        actions = QVBoxLayout(updates)
        page.insertWidget(1, updates)
        self.release = QLabel()
        self.running_generation = QLabel()
        self.update_label = QLabel()
        self.update_label.setWordWrap(True)
        self.generation = QComboBox()
        self.generation.currentIndexChanged.connect(self.controls)
        actions.addWidget(self.release)
        actions.addWidget(self.update_label)
        self.channels = QComboBox()
        for channel, label in CHANNEL_LABELS.items():
            self.channels.addItem(label, channel)
        actions.addWidget(self.channels)
        self.channel_button = button("Set update channel",
                                     lambda: self.change("select-release-channel", self.channels.currentData()), actions)
        self.check_button = button("Check for updates", lambda: self.change("check-update"), actions)
        self.update_button = button("Prepare update", lambda: self.change("update"), actions)
        recovery = QGroupBox("Recovery")
        recovery.setProperty("glacierTitled", True)
        actions = QVBoxLayout(recovery)
        page.insertWidget(2, recovery)
        actions.addWidget(self.running_generation)
        actions.addWidget(QLabel("Choose a generation to start on the next restart."))
        actions.addWidget(self.generation)
        self.rollback = button("Restore selected generation", self.do_rollback, actions)
        self.reset = button("Restore default preferences", self.do_reset, actions)
        self.cancel = button("Cancel pending restart change", lambda: self.change("cancel"), actions)

    def submit(self, operation, payload=None):
        timeout = {"status": 3, "check-update": UPDATE_CHECK_TIMEOUT}.get(operation, 125)
        future = (self.executor.submit(restart) if operation == "restart"
                  else self.executor.submit(request, operation, payload, timeout))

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
        self.state.setText("Checking for a signed Glacier update…" if operation == "check-update"
                           else "Waiting for administrator authentication…")
        self.controls()
        self.submit(operation, payload)

    def receive(self, operation, result):
        if operation != "status":
            self.waiting = False
            if isinstance(result, Exception):
                if operation == "patch":
                    self.applied_section = None
                QMessageBox.warning(self, "System operation", str(result))
            self.poll()
            self.controls()
            return
        self.reading = False
        if isinstance(result, Exception):
            self.current = None
            self.update_notice.hide()
            self.state.setText("The settings service is unavailable. " + str(result))
            self.controls()
            return
        if self.current is None or self.current.get("osUpdateChannel") != result.get("osUpdateChannel"):
            self.channels.setCurrentIndex(self.channels.findData(result.get("osUpdateChannel")))
        previous = self.current
        self.current = result
        self.selinux_status.setText(result.get("selinuxMode", "unknown").capitalize())
        generation = result["current"]
        snapshot = (generation, result.get("pendingGeneration"))
        if self.loaded != snapshot:
            preserve = set()
            if previous and self.applied_section:
                preserve = {key for key in self.fields.keys() - set(self.applied_section)
                            if self.field_value(key) != self.editable_settings(previous).get(key, self.field_value(key))}
            self.fill(self.fields.keys() - preserve)
            self.applied_section = None
            self.loaded = snapshot
        elif result["status"]["stage"] == "error":
            self.applied_section = None
        version = result.get("releaseVersion")
        self.release.setText(f"Glacier {version}" if version else "Glacier · version unavailable")
        self.running_generation.setText(f"Running generation {generation}")
        update = result["update"]
        self.update_notice.setVisible(bool(available_update(result)))
        if result["pending"]:
            self.update_label.setText("A system change is waiting for a restart.")
        elif update == "invalid":
            self.update_label.setText("The staged release has an invalid lock file.")
        elif update:
            version = result.get("updateVersion")
            self.update_label.setText(f"Glacier {version} is available." if version else "Glacier update available.")
        else:
            self.update_label.setText("No newer tested release is staged.")
        verified = result.get("latestVerifiedGeneration")
        entries = [(f'{item["number"]} · {item["name"]}'
                    + (" · Latest verified" if item["number"] == verified else ""), item["number"])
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

    def field_value(self, key):
        widget = self.fields[key]
        if isinstance(widget, QCheckBox):
            return widget.isChecked()
        if isinstance(widget, QSpinBox):
            return widget.value()
        if isinstance(widget, QComboBox):
            return widget.currentData() if key == "selinuxMode" else widget.currentText()
        return widget.text()

    def editable_settings(self, status):
        if status["pending"]:
            return status["defaults"] | (status["pendingSettings"] or {}) | status["pendingEffectiveSettings"]
        return status["settings"]

    def fill(self, keys=None):
        if not self.current:
            return
        for key, value in self.editable_settings(self.current).items():
            if key not in self.fields or (keys is not None and key not in keys):
                continue
            widget = self.fields[key]
            if isinstance(widget, QCheckBox):
                widget.setChecked(value)
            elif isinstance(widget, QSpinBox):
                widget.setValue(value)
            elif key == "selinuxMode":
                enforcing = widget.findData("enforcing")
                if value == "enforcing" and enforcing < 0:
                    widget.addItem("Enforcing (existing configuration)", "enforcing")
                    widget.model().item(widget.findData("enforcing")).setEnabled(False)
                elif value != "enforcing" and enforcing >= 0:
                    widget.removeItem(enforcing)
                widget.setCurrentIndex(widget.findData(value))
            elif isinstance(widget, QComboBox):
                widget.setCurrentText(value)
            else:
                widget.setText(value)

    def controls(self):
        available = bool(self.current) and not self.waiting
        pending = bool(self.current and self.current["pending"])
        busy = bool(self.current and self.current["status"]["stage"] in BUSY)
        editable = available and not busy
        enabled = editable and not pending
        for widget in self.fields.values():
            widget.setEnabled(editable)
        self.apply_button.setEnabled(editable)
        self.undo.setEnabled(editable)
        for widget in (self.reset, self.generation):
            widget.setEnabled(enabled)
        self.rollback.setEnabled(bool(enabled and self.generation.currentData() not in (None, self.current["current"])))
        selectable = bool(enabled and self.current.get("osUpdateChannel") in ("stable", "beta"))
        self.channels.setEnabled(selectable)
        self.channel_button.setEnabled(selectable)
        self.check_button.setEnabled(bool(enabled and self.current.get("updateChannel")))
        self.update_button.setEnabled(bool(enabled and self.current.get("update") not in (None, "invalid")))
        self.cancel.setEnabled(available and pending and not busy)
        self.restart_button.setVisible(pending)
        self.restart_button.setEnabled(available and pending and not busy)
        editing = bool(self.section_fields())
        self.undo.setVisible(editing)
        self.apply_button.setVisible(editing)
        self.progress.setVisible(self.waiting or busy)

    def section_changes(self, keys):
        if not self.current:
            return {}
        original = self.editable_settings(self.current)
        return {key: self.field_value(key) for key in keys
                if key in original and self.field_value(key) != original[key]}

    def apply(self):
        keys = self.section_fields()
        values = self.section_changes(keys)
        if not values:
            return False
        try:
            validate((self.current.get("pendingSettings") or self.current["preferences"]) | values)
            self.applied_section = keys
            self.change("patch", values)
        except ValueError as exc:
            QMessageBox.warning(self, "Check preferences", str(exc))
            return False
        return True

    def do_restart(self):
        if self.confirm("Restart Glacier now to apply the prepared changes? Save your work first."):
            self.waiting = True
            self.state.setText("Requesting restart…")
            self.controls()
            self.submit("restart")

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
    try:
        report = read_report()
    except (OSError, ValueError):
        sys.exit(0)
    sys.exit(show_recovery(app, report))
window = Preferences()
window.show()
window.sections.setFocus()
sys.exit(app.exec())
