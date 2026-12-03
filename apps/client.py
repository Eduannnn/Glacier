"""Wire protocol shared by the desktop client and its smoke tests."""
import json
import socket
import subprocess

CHANNEL_LABELS = {"stable": "Glacier Stable", "beta": "Glacier Pre-release"}
UPDATE_CHECK_TIMEOUT = 185
ADDRESS = "/run/nixos-user-settings/backend.sock"


def request(operation, payload=None, timeout=3):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(timeout)
        client.connect(ADDRESS)
        client.sendall(json.dumps({"operation": operation, "payload": payload}).encode() + b"\n")
        with client.makefile("rb") as stream:
            response = json.loads(stream.readline(1048577))
    if "error" in response:
        raise ValueError(response["error"])
    return response


def available_update(status):
    update = status.get("update")
    if not status.get("pending") and update and update != "invalid":
        return update
    return None


def restart():
    try:
        result = subprocess.run(["systemctl", "reboot"], capture_output=True, text=True, timeout=45)
    except subprocess.TimeoutExpired:
        raise ValueError("The system did not respond to the restart request.") from None
    if result.returncode:
        raise ValueError(result.stderr.strip() or "The system declined the restart request.")
