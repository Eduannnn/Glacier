"""Serve the update helper invoked by Steam's native System settings."""
import subprocess
import sys
import time

from client import CHANNEL_LABELS, UPDATE_CHECK_TIMEOUT, available_update, request
from flatpak_updates import has_updates, update as update_flatpaks


def channel_command(action):
    if action in ("-c", "-l"):
        channel = request("status")["osUpdateChannel"]
        branches = {"stable": "rel", "beta": "beta"}
        if action == "-c":
            label = branches.get(channel)
        else:
            # Steam adds its built-in Stable entry independently. Report
            # native branch names so it can deduplicate the current entry.
            label = branches["beta"] if channel in branches else None
        if label:
            print(label)
    else:
        targets = {"rel": "stable", "stable": "stable", "beta": "beta"}
        targets.update({label.lower(): name for name, label in CHANNEL_LABELS.items()})
        target = targets.get(action.lower())
        if target is None:
            raise ValueError("Unsupported Glacier update channel.")
        if request("status")["osUpdateChannel"] == target:
            return 0
        request("steam-select-channel", target, timeout=10)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            status = request("status")["status"]
            if status["stage"] == "error":
                raise ValueError(status["message"])
            if status["stage"] == "idle":
                return 0
            time.sleep(0.2)
        raise ValueError("Changing the update channel timed out.")
    return 0


def main(arguments):
    if len(arguments) == 2 and arguments[0] == "--channel":
        try:
            return channel_command(arguments[1])
        except (OSError, ValueError) as error:
            print(str(error), file=sys.stderr)
            return 1
    if arguments == ["--supports-duplicate-detection"]:
        return 0
    if not set(arguments) <= {"--enable-duplicate-detection", "check"}:
        print("Unsupported update request.", file=sys.stderr)
        return 1
    checking = "check" in arguments
    try:
        if checking:
            result = request("steam-check-update", timeout=UPDATE_CHECK_TIMEOUT)
            if available_update(result):
                version = result.get("updateVersion")
                print(f"Update available: Glacier {version}" if version else "Glacier update available")
                return 0
            if result.get("update") == "invalid":
                raise ValueError("Glacier could not determine whether an update is available.")
            if has_updates("--system") or has_updates("--user"):
                print("Flatpak updates available")
                return 0
            return 7
        request("steam-update", timeout=125)
        deadline = time.monotonic() + 3600
        progress = None
        while time.monotonic() < deadline:
            result = request("status")
            status = result["status"]
            stage = status["stage"]
            if stage == "error":
                raise ValueError(status["message"])
            if stage == "idle" or (stage == "scheduled" and result["pending"]):
                # Steam expects only percentage lines on stdout during installation.
                update_flatpaks("--user", output=sys.stderr)
                print("100%", flush=True)
                return 0
            percentage = {"preparing": 5, "updating-flatpaks": 10, "evaluating": 15, "building": 35}.get(stage)
            if percentage is not None and percentage != progress and (progress is None or percentage > progress):
                print(f"{percentage}%", flush=True)
                progress = percentage
            time.sleep(1)
        raise ValueError("The update request timed out. Check Glacier Settings for its current status.")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
