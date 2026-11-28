"""Show a KDE notification once for each offered Glacier update."""
import logging
import os
import subprocess
from pathlib import Path

from client import available_update, request


def main():
    marker = Path(os.environ["STATE_DIRECTORY"]) / "last-update"
    try:
        status = request("status")
        update = available_update(status)
        if not update or (marker.exists() and marker.read_text().strip() == update):
            return
        version = status.get("updateVersion")
        title = f"Glacier {version} is available" if version else "Glacier update available"
        subprocess.run(
            ["notify-send", "--app-name=Glacier", "--icon=glacier-launcher",
             title, "Open System Preferences → Updates and recovery to prepare it."],
            check=True, timeout=8,
        )
        pending = marker.with_suffix(".tmp")
        pending.write_text(update + "\n")
        pending.replace(marker)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        logging.warning("Could not check for a Glacier update notification: %s", exc)


if __name__ == "__main__":
    main()
