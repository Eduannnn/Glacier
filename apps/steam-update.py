"""Serve the update helper invoked by Steam's native System settings."""
import sys
import time

from client import available_update, request


CHANNEL_LABELS = {"stable": "Glacier Stable", "beta": "Glacier Pre-release"}


def channel_command(action):
    if action in ("-c", "-l"):
        channel = request("status")["osUpdateChannel"]
        if action == "-c":
            label = CHANNEL_LABELS.get(channel, channel)
        else:
            # Steam hides a custom option when it is not the current branch.
            label = {"stable": "beta", "beta": "rel"}.get(channel)
        if label:
            print(label)
    else:
        targets = {"rel": "stable", "stable": "stable", "beta": "beta"}
        targets.update({label.lower(): name for name, label in CHANNEL_LABELS.items()})
        target = targets.get(action.lower())
        if target is None:
            raise ValueError("Unsupported Glacier update channel.")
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
        request("steam-check-update" if checking else "steam-update", timeout=10)
        deadline = time.monotonic() + (75 if checking else 3600)
        progress = None
        while time.monotonic() < deadline:
            result = request("status")
            status = result["status"]
            stage = status["stage"]
            if stage == "error":
                raise ValueError(status["message"])
            if checking and stage == "idle":
                if available_update(result):
                    version = result.get("updateVersion")
                    print(f"Update available: Glacier {version}" if version else "Glacier update available")
                    return 0
                return 7
            if not checking:
                if stage == "scheduled" and result["pending"]:
                    print("100%", flush=True)
                    return 0
                if stage == "idle":
                    raise ValueError(status["message"])
                percentage = {"preparing": 5, "evaluating": 15, "building": 35}.get(stage)
                if percentage is not None and percentage != progress and (progress is None or percentage > progress):
                    print(f"{percentage}%", flush=True)
                    progress = percentage
            time.sleep(1)
        raise ValueError("The update request timed out. Check Glacier Settings for its current status.")
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
