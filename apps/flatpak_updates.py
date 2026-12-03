"""Update Flatpak apps and runtimes in a selected installation."""
import subprocess
import sys


def has_updates(scope):
    return bool(subprocess.run(
        ["flatpak", "remote-ls", scope, "--updates", "--columns=ref"],
        check=True, capture_output=True, text=True, timeout=45,
    ).stdout.strip())


def update(scope, *, output=None):
    try:
        subprocess.run(
            ["flatpak", "update", scope, "--noninteractive", "--assumeyes"],
            stdin=subprocess.DEVNULL, stdout=output, stderr=sys.stderr,
            check=True, timeout=1800,
        )
    except (OSError, subprocess.SubprocessError) as error:
        scope_label = "System" if scope == "--system" else "User"
        raise ValueError(f"{scope_label} Flatpak updates failed: {error}") from error
