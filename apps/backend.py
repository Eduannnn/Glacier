"""Local Polkit-gated interface for the NixOS generation manager."""
import argparse
import json
import logging
import os
import socket
import socketserver
import struct
import subprocess
import sys
import threading
from pathlib import Path

from preferences import decode
from transactions import Store

ADDRESS = "/run/nixos-user-settings/backend.sock"
MUTATIONS = {"apply", "patch", "reset", "update", "rollback", "cancel", "select-release-channel", "verify-recovery"}
STEAM_ACTIONS = {
    "steam-select-channel": "select-release-channel",
}
LIMIT = 65536


def authorised(pid, uid, action="org.nixos.user-settings.manage", *, interactive=True):
    if uid == 0:
        return True
    proc_stat = Path(f"/proc/{pid}/stat").read_text()
    start_time = proc_stat.rsplit(")", 1)[1].split()[19]
    result = subprocess.run([
        "pkcheck", "--action-id", action,
        "--process", f"{pid},{start_time},{uid}",
        *(("--allow-user-interaction",) if interactive else ()),
    ], stdin=subprocess.DEVNULL, timeout=120)
    return result.returncode == 0


def job(store, operation, payload):
    logging.info("GLSS transaction started: %s", operation)
    try:
        store.apply(operation, payload)
        logging.info("GLSS transaction finished: %s", operation)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        logging.exception("System operation %s failed", operation)
        if isinstance(exc, ValueError):
            message = str(exc)
        else:
            message = "The operation failed. See journalctl -u nixos-user-settings for details."
        store.status("error", message)


class Request(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(5)
        data = self.rfile.readline(LIMIT + 1)
        if not data or len(data) > LIMIT:
            return
        try:
            result = self.process(decode(data))
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            result = {"error": str(exc)}
        self.wfile.write((json.dumps(result) + "\n").encode())

    def process(self, request):
        if not isinstance(request, dict) or set(request) - {"operation", "payload"}:
            raise ValueError("Invalid system settings request.")
        operation = request.get("operation")
        if operation == "status":
            return self.server.store.view()
        if operation in ("check-update", "steam-check-update"):
            if request.get("payload") is not None:
                raise ValueError("An update check takes no arguments.")
            if not self.server.operation_lock.acquire(blocking=False):
                raise ValueError("Another system operation is in progress.")
            try:
                return self.server.store.check_for_updates()
            finally:
                self.server.operation_lock.release()
        if not isinstance(operation, str) or (operation not in MUTATIONS and operation not in STEAM_ACTIONS
                                              and operation != "steam-update"):
            raise ValueError("Unsupported system operation.")
        if operation == "steam-update" and request.get("payload") is not None:
            raise ValueError("An update install takes no arguments.")
        pid, uid, _ = struct.unpack("3i", self.request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        if operation in STEAM_ACTIONS:
            payload = request.get("payload")
            valid_payload = payload in ("stable", "beta") if operation == "steam-select-channel" else payload is None
            allowed = valid_payload and authorised(pid, uid, "org.nixos.user-settings.steam-update")
            operation = STEAM_ACTIONS[operation]
        elif operation == "steam-update":
            allowed = authorised(pid, uid, "org.nixos.user-settings.install-signed-update", interactive=False)
            operation = "update-all"
        else:
            allowed = authorised(pid, uid)
        if not allowed:
            raise ValueError("Linux administrator authorisation is required.")
        if not self.server.operation_lock.acquire(blocking=False):
            raise ValueError("Another system operation is in progress.")
        if operation == "verify-recovery":
            try:
                return self.server.store.verify_recovery(request.get("payload"))
            finally:
                self.server.operation_lock.release()
        try:
            self.server.store.status("preparing", "Checking the requested operation…")
            threading.Thread(
                target=self.server.start_job, args=(operation, request.get("payload")), daemon=True
            ).start()
        except Exception:
            self.server.operation_lock.release()
            raise
        return {"accepted": True}


class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True
    request_queue_size = 8

    def __init__(self, store):
        self.store = store
        self.operation_lock = threading.Lock()
        self.client_slots = threading.BoundedSemaphore(8)
        # systemd creates the restricted socket, keeping it available across restarts.
        if int(os.environ.get("LISTEN_PID", 0)) != os.getpid() or int(os.environ.get("LISTEN_FDS", 0)) != 1:
            raise RuntimeError("Start the settings service through its systemd socket.")
        super().__init__(ADDRESS, Request, bind_and_activate=False)
        self.socket.close()
        self.socket = socket.socket(fileno=3)

    def process_request(self, request, client_address):
        if self.client_slots.acquire(blocking=False):
            super().process_request(request, client_address)
        else:
            self.shutdown_request(request)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.client_slots.release()

    def start_job(self, operation, payload):
        try:
            job(self.store, operation, payload)
        finally:
            self.operation_lock.release()


def main():
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["serve", "reconcile", "automatic-update", "refresh-release", "status",
                                             "apply", "patch", "reset", "update", "update-all", "rollback", "cancel",
                                             "select-release-channel"])
    parser.add_argument("--foreground", action="store_true")
    parser.add_argument("payload", nargs="?")
    commands = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("This recovery command requires Linux administrator access.")
    if commands.foreground:
        without_payload = {"update", "update-all", "reset", "cancel"}
        with_payload = {"patch", "rollback", "select-release-channel"}
        allowed = with_payload if commands.payload is not None else without_payload
        if commands.operation not in allowed:
            parser.error("Unsupported terminal operation or arguments.")
    os.umask(0o077)
    store = Store(foreground=commands.foreground)
    if commands.operation == "serve":
        store.recover()
        Server(store).serve_forever()
    elif commands.operation == "reconcile":
        store.recover()
    elif commands.operation == "status":
        print(json.dumps(store.view(), indent=2))
    else:
        try:
            payload = decode(commands.payload) if commands.payload is not None else None
            if commands.operation == "refresh-release":
                store.refresh_release()
            else:
                store.apply(commands.operation, payload)
        except KeyboardInterrupt:
            logging.error("Operation interrupted.")
            return 130
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            logging.error("%s", exc)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
