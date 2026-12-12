"""GLSS (Glacier Linux System Setup)"""
import argparse
import json
import os
import select
import signal
import subprocess
import sys
import termios
import tty
from contextlib import contextmanager

from client import CHANNEL_LABELS, UPDATE_CHECK_TIMEOUT, available_update, request, restart
from flatpak_updates import update as update_flatpaks
from preferences import FIELDS, validate

FEATURES = {
    "decky": ("decky", "Decky Loader", "Extend Steam Gaming Mode with Decky plugins"),
    "sunshine": ("sunshine", "Sunshine", "Stream games to Moonlight clients"),
    "ssh": ("ssh", "SSH server", "Allow remote login with an SSH key"),
    "lutris": ("lutris", "Lutris", "Install the Lutris game launcher"),
    "vlc": ("vlc", "VLC", "Install the VLC media player"),
    "performance-epp": ("performanceEpp", "Intel performance EPP", "Request faster Intel CPU response on Balanced at startup"),
    "adaptive-sync": ("adaptiveSync", "Adaptive sync", "Use variable refresh in Gaming Mode where supported"),
}
ACTIONS = (
    ("restore-gamemode-shortcut", "Restore Gaming Mode shortcut",
     "Put Return to Gaming Mode back on the Plasma desktop", ("restore-gamemode-shortcut",)),
    ("check", "Check for updates", "Check the current signed OTA channel", ("check",)),
    ("update", "Install an update", "Update Glacier, Flatpaks and personal Nix packages", ("update",)),
    ("channel", "Change update channel", "Choose Glacier Stable or Glacier Pre-release", ("channel", None)),
    ("reboot", "Reboot Glacier", "Restart the system and activate any prepared generation", ("reboot",)),
    ("pending", "Pending changes", "Show a staged generation and its preferences", ("pending",)),
    ("rollback", "Rollback a generation", "Choose an earlier generation for the next reboot", ("rollback", None)),
    ("selinux", "SELinux mode", "Choose an SELinux mode to apply at next boot", ("selinux", None)),
    ("status", "System information", "Show kernel, generation, release and feature status", ("status",)),
    ("reset", "Reset preferences", "Restore defaults and keep personal data", ("reset",)),
    ("power", "Change performance profile", "Use the system's native power profile service", ("power", None)),
    ("sunshine-setup", "Open Sunshine setup", "Open Sunshine's local configuration and pairing page", ("sunshine-setup",)),
)


@contextmanager
def terminal_auth():
    if os.geteuid() == 0 or not sys.stdin.isatty():
        yield
        return
    read_fd, write_fd = os.pipe()
    agent = None
    try:
        try:
            agent = subprocess.Popen(
                ["pkttyagent", "--process", str(os.getpid()), "--notify-fd", str(write_fd), "--fallback"],
                pass_fds=(write_fd,),
            )
        finally:
            os.close(write_fd)
        select.select([read_fd], [], [], 2)
        yield
    finally:
        os.close(read_fd)
        if agent:
            agent.terminate()
            agent.wait()


def mutate(operation, payload=None):
    command = ["/run/wrappers/bin/pkexec", "glacier-terminal-update", operation]
    if payload is not None:
        command.append(json.dumps(payload))
    subprocess.run(command, check=True)


def close_terminal():
    service = os.environ.get("KONSOLE_DBUS_SERVICE")
    session = os.environ.get("KONSOLE_DBUS_SESSION")
    if not service or not session:
        return False
    result = subprocess.run(
        ["busctl", "--user", "get-property", service, session, "org.kde.konsole.Session", "processId"],
        capture_output=True, text=True, timeout=5,
    )
    kind, _, value = result.stdout.strip().partition(" ")
    if result.returncode or kind != "i" or not value.isdecimal():
        return False
    pid = int(value)
    if pid <= 1 or pid != os.getsid(0):
        return False
    os.kill(pid, signal.SIGHUP)
    return True


def update_done():
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return
    fd = sys.stdin.fileno()
    previous = termios.tcgetattr(fd)
    print("[R] Reboot   [S] Return to shell   [E] Close terminal", flush=True)
    try:
        tty.setcbreak(fd)
        while True:
            key = os.read(fd, 1).lower()
            if key in (b"r", b"s", b"e", b""):
                break
    except KeyboardInterrupt:
        return
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, previous)
    if key == b"r":
        run("reboot")
    elif key == b"e":
        try:
            if close_terminal():
                return
        except (OSError, subprocess.SubprocessError):
            pass
        print("This terminal could not be closed automatically. Type exit to close it.")


def pick(choices, prompt, *, preview=False):
    options = []
    if preview:
        options = ["--no-height", "--layout=default", "--with-nth=1",
                   "--color=pointer:cyan,hl:cyan,hl+:cyan,prompt:cyan",
                   "--preview-window=right,50%,border-rounded,wrap",
                   "--preview=printf '%s\\n\\nglss %s\\n' {2} {3}"]
    result = subprocess.run(
        ["fzf", "--prompt", prompt + "> ", "--height", "70%", "--layout=reverse",
         "--no-multi", "--delimiter", "\t", "--with-nth", "2..", *options],
        input="".join("\t".join(choice) + "\n" for choice in choices),
        text=True, stdout=subprocess.PIPE,
    )
    if result.returncode in (1, 130):
        return None
    result.check_returncode()
    return result.stdout.partition("\t")[0]


def parse_changes(values):
    changes = {}
    for entry in values:
        name, separator, value = entry.partition("=")
        key = FEATURES[name][0] if name in FEATURES else name
        if not separator or key not in FIELDS or key == "schemaVersion" or key in changes:
            raise ValueError(f"Invalid or duplicate preference: {entry}")
        if FIELDS[key].get("type") == "boolean":
            if value.lower() not in ("true", "false", "on", "off"):
                raise ValueError(f"Use on or off for {name}.")
            value = value.lower() in ("true", "on")
        if FIELDS[key].get("type") == "integer":
            value = int(value)
        changes[key] = value
    return {key: value for key, value in validate(changes).items() if key != "schemaVersion"}


def print_pending(view):
    if not view["pending"]:
        print("No restart changes pending.")
        return
    print(f"Pending activation. {view['status']['message']}")
    current = view["settings"]
    raw = view.get("pendingSettings") or {}
    defaults = view.get("defaults", {})
    desired = defaults | raw | view.get("pendingEffectiveSettings", {})
    for key in sorted(current.keys() & desired.keys()):
        if desired[key] != current[key]:
            print(f"  {key}: {current[key]} → {desired[key]}")


def show_status(view):
    info = os.uname()
    version = view.get("releaseVersion") or "(version unavailable)"
    print(f"Glacier {version} · {info.nodename} · Linux {info.release}")
    print(f"Generation {view['current']} · NixOS pin {view['release'][:12]}")
    channel = view.get("osUpdateChannel")
    print(f"OS channel: {CHANNEL_LABELS.get(channel, 'unconfigured')}")
    print(f"SELinux: {view.get('selinuxMode', 'unknown').capitalize()}")
    for key, title, _ in FEATURES.values():
        print(f"{title}: {'enabled' if view['settings'][key] else 'disabled'}")
    if available_update(view):
        version = view.get("updateVersion")
        print(f"Available update: Glacier {version}" if version else "Glacier update available.")
    print(view["status"]["message"])
    print_pending(view)


def run(action, target=None):
    if action in ("enable", "disable"):
        mutate("patch", {FEATURES[target][0]: action == "enable"})
    elif action == "set":
        mutate("patch", parse_changes(target))
    elif action == "restore-gamemode-shortcut":
        subprocess.run(["restore-gamemode-shortcut"], check=True)
    elif action == "status":
        show_status(request("status"))
    elif action in ("reboot", "restart"):
        with terminal_auth():
            restart()
    elif action == "check":
        print("Checking for a signed Glacier update…", flush=True)
        view = request("check-update", timeout=UPDATE_CHECK_TIMEOUT)
        if view["pending"]:
            print("A system change is ready to apply on reboot.")
        elif available_update(view):
            version = view.get("updateVersion")
            print(f"Glacier {version} is available." if version else "A Glacier update is available.")
        elif view.get("update") == "invalid":
            raise ValueError("Glacier could not determine whether an update is available.")
        else:
            print("Glacier is up to date.")
    elif action == "update":
        mutate("update")
        failures = []
        print("Updating user Flatpak apps and runtimes…", flush=True)
        try:
            update_flatpaks("--user")
        except ValueError as error:
            failures.append(str(error))
        print("Updating packages in your Nix profile…", flush=True)
        try:
            subprocess.run(["nix", "profile", "upgrade", "--all"], check=True)
        except (OSError, subprocess.CalledProcessError) as error:
            failures.append(f"Personal Nix package updates failed: {error}")
        if failures:
            raise ValueError(" ".join(failures))
        if request("status")["pending"]:
            update_done()
    elif action == "pending":
        print_pending(request("status"))
    elif action == "channel":
        target = target or pick([("stable", f"{CHANNEL_LABELS['stable']} · tested releases"),
                                 ("beta", f"{CHANNEL_LABELS['beta']} · early releases")], "Update channel")
        if target:
            mutate("select-release-channel", target)
    elif action == "rollback":
        view = request("status")
        earlier = [g for g in view["generations"] if g["number"] < view["current"]]
        if target is None:
            if not earlier:
                raise ValueError("No earlier system generation is available.")
            target = max(item["number"] for item in earlier)
        mutate("rollback", target)
    elif action == "selinux":
        target = target or pick([
            ("disabled", "Disabled"),
            ("permissive", "Permissive (experimental)"),
            ("enforcing", "Enforcing (experimental)"),
        ], "SELinux")
        if target:
            mutate("patch", {"selinuxMode": target})
    elif action == "power":
        target = target or pick([(name, title) for name, title in (
            ("balanced", "Balanced"), ("performance", "Performance"), ("power-saver", "Power Saver")
        )], "Power profile")
        if target:
            subprocess.run(["powerprofilesctl", "set", target], check=True)
    elif action == "sunshine-setup":
        if not request("status")["settings"]["sunshine"]:
            raise ValueError("Enable Sunshine and restart before opening its setup page.")
        subprocess.run(["xdg-open", "https://localhost:47990"], check=True)
    else:
        mutate(action)


def choose():
    view = request("status")
    commands = {key: args for key, _, _, args in ACTIONS}
    choices = [(key, f"{title} · {description}", key) for key, title, description, _ in ACTIONS]
    generations = [g for g in view["generations"] if g["number"] != view["current"]]
    for name, (key, title, description) in FEATURES.items():
        enabled = view["settings"][key]
        action = "disable" if enabled else "enable"
        commands[name] = (action, name)
        choices.append((name, f"{action.title()} {title} · {description}", f"{action} {name}"))
    selection = pick(choices, "GLSS", preview=True)
    if selection is None:
        return
    if selection == "rollback":
        generation = pick([(str(g["number"]), f"Generation {g['number']} · {g['name']}")
                           for g in generations], "Restore generation") if generations else None
        if generation:
            run("rollback", int(generation))
        return
    if selection == "reboot" and pick([("reboot", "Restart now after saving your work")],
                                       "Confirm restart") is None:
        return
    if selection == "reset" and pick([("reset", "Restore defaults and keep all personal files")],
                                     "Confirm reset") is None:
        return
    run(*commands[selection])


def main(argv=None):
    parser = argparse.ArgumentParser(prog="glss", description=__doc__)
    parser.add_argument("--choose", action="store_true", help="open a searchable action menu")
    commands = parser.add_subparsers(dest="action")
    for verb in ("enable", "disable"):
        commands.add_parser(verb, help=f"{verb} an optional feature").add_argument("target", choices=FEATURES)
    commands.add_parser("set", help="batch changes, e.g. set decky=on sunshine=on").add_argument("target", nargs="+")
    for name, _, description, _ in ACTIONS:
        command = commands.add_parser(name, help=description)
        if name == "channel":
            command.add_argument("target", choices=("stable", "beta"))
        elif name == "rollback":
            command.add_argument("target", type=int, nargs="?")
        elif name == "selinux":
            command.add_argument("target", choices=FIELDS["selinuxMode"]["enum"], nargs="?")
        elif name == "power":
            command.add_argument("target", choices=("balanced", "performance", "power-saver"))
    commands.add_parser("restart", help="alias for reboot")
    commands.add_parser("cancel", help="discard the staged restart change")
    args = parser.parse_args(argv)
    if args.choose and args.action:
        parser.error("--choose takes no subcommand")
    try:
        if args.choose:
            choose()
        elif args.action:
            run(args.action, getattr(args, "target", None))
        else:
            parser.print_help()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"glss: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
