"""Glacier's local boot recovery report and diagnostic viewer."""
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout,
)

from client import request

MARKER = Path("/run/glacier-boot-recovery")
REPORT = Path("/var/log/glacier/boot-recovery.log")
JOURNAL = Path("/var/log/journal")


def read_report(path=MARKER):
    text = path.read_text().strip()
    report = json.loads(text)
    if isinstance(report, int):  # Transitional support for the original marker.
        return {"generation": report}
    if not isinstance(report, dict) or type(report.get("generation")) is not int:
        raise ValueError("The recovery report does not identify the running generation.")
    return report


def journal_excerpt(*args):
    try:
        result = subprocess.run(
            ["journalctl", "--no-pager", "-n", "150", "-o", "short-iso", *args],
            capture_output=True, text=True, errors="replace", timeout=3,
        )
        output = result.stdout.strip()
        error = result.stderr.strip()
        return "\n".join(part for part in (output, error) if part) or "No readable entries."
    except (OSError, subprocess.TimeoutExpired):
        return "The journal could not be read."


def show_recovery(app, report):
    dialog = QDialog()
    dialog.setWindowTitle("Glacier Safe Mode")
    dialog.setWindowFlag(Qt.WindowType.CustomizeWindowHint)
    dialog.setWindowFlag(Qt.WindowType.WindowTitleHint)
    dialog.resize(690, 360)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(22, 20, 22, 18)
    layout.setSpacing(12)
    header = QHBoxLayout()
    layout.addLayout(header)
    heading = QLabel("Glacier Safe Mode")
    heading.setProperty("glacierHeading", True)
    header.addWidget(heading)
    header.addStretch()
    verify_title = f"Verify safe generation ({report['generation']})"
    verify = QPushButton(verify_title)
    verify.setAutoDefault(False)
    verify.setMinimumWidth(196)
    verify.setProperty("glacierPrimary", True)
    header.addWidget(verify)
    dismiss = QPushButton("×")
    dismiss.setAccessibleName("Dismiss")
    dismiss.setToolTip("Dismiss")
    dismiss.setAutoDefault(False)
    dismiss.setFixedWidth(36)
    dismiss.clicked.connect(dialog.accept)
    header.addWidget(dismiss)
    attempted = report.get("attemptedGeneration")
    subject = f"Generation {attempted}" if type(attempted) is int else "The scheduled generation"
    card = QFrame()
    card.setProperty("glacierCard", True)
    details = QVBoxLayout(card)
    details.setContentsMargins(14, 12, 14, 12)
    active = QLabel(f"Running in Safe Mode: Generation {report['generation']}")
    active.setStyleSheet("color: #b9eff6; font-weight: 600;")
    details.addWidget(active)
    failed_entry = QLabel(f"Startup did not complete: {subject}")
    details.addWidget(failed_entry)
    layout.addWidget(card)

    summary = (
        f"{subject} did not complete startup. Glacier booted into the last known safe "
        f"generation (Generation {report['generation']}).\n\n"
        "Desktop Mode started automatically so you can troubleshoot. Your personal files were left in place."
    )
    message = QLabel(summary)
    message.setWordWrap(True)
    layout.addWidget(message)
    paths = QLabel(f"Recovery report: {REPORT}\nSystem journal: {JOURNAL}/")
    paths.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    layout.addWidget(paths)
    actions = QHBoxLayout()
    layout.addLayout(actions)
    view = QPushButton("View diagnostic logs")
    copy = QPushButton("Copy diagnostic information")
    verify.setEnabled(type(attempted) is int and bool(report.get("bootId")) and not report.get("verified"))
    actions.addWidget(view)
    actions.addWidget(copy)
    actions.addStretch()
    dismiss_button = QPushButton("Dismiss")
    dismiss_button.clicked.connect(dialog.accept)
    actions.addWidget(dismiss_button)
    feedback = QLabel()
    feedback.setWordWrap(True)
    layout.addWidget(feedback)

    def show_verified():
        active.setText(f"Running in Safe Mode · Latest verified generation {report['generation']}")
        failed_entry.setText(f"Removed failed boot entry: {subject}")
        verify.setText("Generation verified")
        verify.setEnabled(False)

    if report.get("verified"):
        show_verified()

    confirmation = QTimer(dialog)
    confirmation.setSingleShot(True)

    def set_confirmation_style(confirming):
        verify.setProperty("glacierDestructive", confirming)
        verify.setText("Confirm verification?" if confirming else verify_title)
        verify.style().unpolish(verify)
        verify.style().polish(verify)

    def reset_confirmation():
        set_confirmation_style(False)
        feedback.clear()

    confirmation.timeout.connect(reset_confirmation)

    def verify_generation():
        if not confirmation.isActive():
            set_confirmation_style(True)
            feedback.setText(f"Confirm to keep generation {report['generation']} as the latest verified "
                             f"generation and remove {subject.lower()} from the boot menu.")
            confirmation.start(12000)
            return
        confirmation.stop()
        set_confirmation_style(False)
        verify.setEnabled(False)
        feedback.setText("Waiting for administrator authentication and boot menu cleanup…")
        executor = ThreadPoolExecutor(max_workers=1)
        future = executor.submit(request, "verify-recovery", report["bootId"], timeout=180)
        executor.shutdown(wait=False)

        def complete():
            if not future.done():
                return
            timer.stop()
            timer.deleteLater()
            try:
                feedback.setText(future.result()["message"])
            except (OSError, ValueError, KeyError) as exc:
                feedback.setText(f"Generation verification could not be completed. {exc}")
                verify.setEnabled(True)
                return
            report["verified"] = True
            show_verified()

        timer = QTimer(dialog)
        timer.timeout.connect(complete)
        timer.start(150)

    verify.clicked.connect(verify_generation)

    def copy_summary():
        # Clipboard includes the local report and commands, without journal contents.
        app.clipboard().setText(f"{summary}\n\n{json.dumps(report, indent=2)}\n"
                                f"Recovery report: {REPORT}\nSystem journal: {JOURNAL}/\n"
                                "journalctl -b -1\n"
                                "journalctl -u nixos-user-settings.service -u glacier-boot-recovery.service")
        feedback.setText("Diagnostic summary copied.")

    def view_logs():
        viewer = QDialog(dialog)
        viewer.setWindowTitle("Glacier diagnostic logs")
        viewer.resize(820, 560)
        panel = QVBoxLayout(viewer)
        text = QPlainTextEdit()
        text.setReadOnly(True)
        previous = report.get("previousBootId") or "-1"
        try:
            with REPORT.open(encoding="utf-8") as stream:
                stream.seek(0, 2)
                stream.seek(max(0, stream.tell() - 65536))
                history = stream.read()
        except (OSError, UnicodeError):
            history = "The persistent recovery report is unavailable."
        text.setPlainText(
            f"Boot failure and fallback report\n{history}\n\n"
            f"Previous boot journal ({previous})\n{journal_excerpt('-b', previous)}\n\n"
            "OTA updates and GLSS transactions\n"
            f"{journal_excerpt('-u', 'nixos-user-settings.service')}\n\n"
            "Glacier boot recovery\n"
            f"{journal_excerpt('-u', 'glacier-boot-recovery.service')}"
        )
        panel.addWidget(text)
        viewer.exec()

    def cancel_confirmation():
        if confirmation.isActive():
            confirmation.stop()
            reset_confirmation()

    copy.clicked.connect(cancel_confirmation)
    copy.clicked.connect(copy_summary)
    view.clicked.connect(cancel_confirmation)
    view.clicked.connect(view_logs)
    return dialog.exec()
