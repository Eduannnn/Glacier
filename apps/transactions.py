"""Schedule validated NixOS generations and commit preferences after boot."""
import fcntl
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from flatpak_updates import update as update_flatpaks
from preferences import FIELDS, decode, validate
from release_source import SOURCE_LIMIT, decode_source, release_version, write_source

ROOT = Path("/var/lib/user-settings")
CORE = Path("/etc/nixos")
PROFILE = Path("/nix/var/nix/profiles/system")
RECOVERY_MARKER = Path("/run/glacier-boot-recovery")
BOOTED = Path("/run/booted-system")
CURRENT = Path("/run/current-system")
SELINUX_ENFORCE = Path("/sys/fs/selinux/enforce")
BOOT_ID = Path("/proc/sys/kernel/random/boot_id")
SYSTEM_PATH = re.compile(r"/nix/store/[0-9a-z]{32}-nixos-system-[^/\n]+")
GENERATION_LIMIT = 10
LIVE_PREFERENCES = frozenset({"decky", "sunshine", "lutris", "vlc", "automaticUpdates", "bluetooth", "ssh"})
LIVE_PHASES = {"activating", "activated"}
LIVE_UNITS = {
    "decky": "decky-loader.service", "ssh": "sshd.service",
    "bluetooth": "bluetooth.service", "automaticUpdates": "nixos-user-settings-auto.timer",
}


def sync_parent(path):
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_json(path, data, mode=None):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            if mode is not None:
                os.fchmod(stream.fileno(), mode)
            json.dump(data, stream, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temp, path)
            sync_parent(path)
        finally:
            temp.unlink(missing_ok=True)


def read_json(path, limit=65536):
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{path.name} is too large.")
    return decode(data)


def lock_revision(lock):
    try:
        entry = lock["nodes"]["nixpkgs"]
        original = entry["original"]
        pinned = entry["locked"]
        valid = (
            lock["version"] == 7 and lock["root"] == "root"
            and set(lock["nodes"]) == {"root", "nixpkgs"}
            and lock["nodes"]["root"] == {"inputs": {"nixpkgs": "nixpkgs"}}
            and original == {"owner": "NixOS", "repo": "nixpkgs", "ref": "nixos-26.05", "type": "github"}
            and {key: pinned[key] for key in ("owner", "repo", "type")}
                == {"owner": "NixOS", "repo": "nixpkgs", "type": "github"}
            and set(pinned) == {"owner", "repo", "type", "rev", "narHash", "lastModified"}
            and re.fullmatch(r"[a-f0-9]{40}", pinned["rev"])
            and re.fullmatch(r"sha256-[A-Za-z0-9+/]{43}=", pinned["narHash"])
            and type(pinned["lastModified"]) is int and pinned["lastModified"] > 0
        )
    except (TypeError, KeyError):
        valid = False
    if not valid:
        raise ValueError("The release lock does not match the supported NixOS 26.05 release format.")
    return pinned["rev"]


def release_epoch(lock):
    return lock["nodes"]["nixpkgs"]["locked"]["lastModified"]


def checked_system(path):
    value = str(path)
    if not SYSTEM_PATH.fullmatch(value) or not (path / "bin/switch-to-configuration").is_file():
        raise ValueError("The requested system generation is unavailable.")
    return path


class Store:
    def __init__(self, root=ROOT, core=CORE, profile=PROFILE, booted=BOOTED, boot_id=BOOT_ID, current=None, *, foreground=False):
        self.foreground = foreground
        self.root, self.core, self.profile, self.booted, self.boot_id = root, core, profile, booted, boot_id
        self.current = current if current is not None else (CURRENT if booted == BOOTED else booted)
        self.root.mkdir(mode=0o700, exist_ok=True)
        self.history = root / "history"
        self.history.mkdir(mode=0o700, exist_ok=True)
        self.prune_pending = root / "generation-cleanup.json"
        self.verified = root / "latest-verified-generation.json"
        self.recovery_marker = RECOVERY_MARKER
        self.journal = root / "transaction.json"
        self.pending = root / "pending-settings.json"
        self.settings = root / "settings.json"
        self.status_file = root / "status.json"
        self.candidate_root = root / "candidate-system"
        self.staged_lock = core / "releases/flake.lock"
        self.channel_config = core / "releases/channel.json"
        self.channel_key = core / "releases/public.pem"
        self.downloaded_lock = root / "available-release.json"
        self.downloaded_source = root / "available-source-release.json"

    @contextmanager
    def take_lock(self):
        with (self.root / "lock").open("a") as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("Another system operation is in progress.") from None
            yield

    def status(self, stage, message):
        atomic_json(self.status_file, {"stage": stage, "message": message})
        if self.foreground:
            print(message, flush=True)

    def boot_session(self):
        return self.boot_id.read_text().strip()

    def active(self):
        return checked_system(self.current.resolve() if self.current.is_symlink() else self.booted.resolve())

    def generations(self):
        entries = {}
        pattern = re.compile(re.escape(self.profile.name) + r"-(\d+)-link")
        for path in self.profile.parent.iterdir():
            match = pattern.fullmatch(path.name)
            if match and path.is_symlink() and path.exists():
                try:
                    entries[int(match[1])] = checked_system(path.resolve())
                except ValueError:
                    continue
        return entries

    def selected_number(self):
        match = re.fullmatch(re.escape(self.profile.name) + r"-(\d+)-link", Path(os.readlink(self.profile)).name)
        if not match:
            raise ValueError("The NixOS system profile is unavailable.")
        return int(match[1])

    def number_for(self, system, entries=None):
        entries = self.generations() if entries is None else entries
        selected = self.selected_number()
        if entries.get(selected) == system:
            return selected
        matches = [number for number, path in entries.items() if path == system]
        if not matches:
            raise ValueError("The running system has no native generation.")
        return max(matches)

    def snapshot(self, system):
        return validate(read_json(system / "user-settings.json"))

    def active_lock(self, system):
        lock = read_json(system / "release-lock.json")
        lock_revision(lock)
        return lock

    def defaults(self):
        defaults = {
            "hostname": "nixos", "timezone": "Etc/UTC", "locale": "en_US.UTF-8", "keyboard": "us",
            "bluetooth": True, "sunshine": False, "automaticUpdates": False, "upstreamNixUpdates": False, "autoLogin": True,
            "selinuxMode": FIELDS["selinuxMode"]["default"],
            "swapGiB": FIELDS["swapGiB"]["default"],
            "decky": False, "ssh": False, "lutris": False, "vlc": False,
            "defaultSession": "gaming", "graphicsDriver": "auto", "adaptiveSync": False, "performanceEpp": False,
        }
        installed = self.core / "installation.json"
        if installed.is_file():
            local = read_json(installed)
            for name in ("hostname", "timezone", "locale", "keyboard", "autoLogin"):
                defaults[name] = local.get(name, defaults[name])
        return defaults

    def latest_release(self):
        locks = [read_json(path) for path in (self.staged_lock, self.downloaded_lock) if path.is_file()]
        for lock in locks:
            lock_revision(lock)
        return max(locks, key=release_epoch, default=None)

    def source_release(self, path):
        if not path.is_file():
            return None
        release = read_json(path, 4 * SOURCE_LIMIT)
        lock_revision(release["lock"])
        decode_source(release["source"].encode("utf-8"), release["manifest"])
        return release

    def offered_source(self, active, installed):
        candidate = self.source_release(self.downloaded_source)
        if candidate is None:
            return None
        if installed and candidate["manifest"]["sourceSequence"] <= installed["manifest"]["sourceSequence"]:
            return None
        # A new signed source release can bring its own tested pin after an
        # upstream package refresh. Compare it to the last signed source pin.
        baseline = installed["lock"] if installed else self.active_lock(active)
        if release_epoch(candidate["lock"]) < release_epoch(baseline):
            return None
        return candidate

    def release_channel_url(self):
        if not self.channel_config.is_file():
            return urlsplit("https://updates.glacieros.org/stable/") if self.channel_key.is_file() else None
        configured = read_json(self.channel_config)
        if (not isinstance(configured, dict) or set(configured) != {"baseUrl"}
                or not isinstance(configured["baseUrl"], str)):
            raise ValueError("The configured release channel is invalid.")
        if not re.fullmatch(r"https://updates\.glacieros\.org/(stable|beta|development)/",
                            configured["baseUrl"]):
            raise ValueError("Glacier OTA requires a public channel on updates.glacieros.org.")
        return urlsplit(configured["baseUrl"])

    def select_release_channel(self, channel):
        base = self.release_channel_url()
        if base is None or channel not in ("stable", "beta"):
            raise ValueError("No selectable release channel is configured.")
        parent, current = base.path.rstrip("/").rsplit("/", 1)
        if current not in ("stable", "beta"):
            raise ValueError("The configured channel is pinned by the maintainer.")
        if current != channel:
            self.downloaded_lock.unlink(missing_ok=True)
            self.downloaded_source.unlink(missing_ok=True)
            sync_parent(self.downloaded_lock)
            new_url = base._replace(path=f"{parent}/{channel}/").geturl()
            atomic_json(self.channel_config, {"baseUrl": new_url}, mode=0o644)

    def refresh_release(self):
        with self.take_lock():
            if not self.journal.exists():
                self.check_release(quiet=True)

    def check_for_updates(self):
        with self.take_lock():
            if self.release_channel_url() is None:
                raise ValueError("No signed Glacier update channel is configured.")
            self.check_release(quiet=True)
            return self.view()

    def check_release(self, *, quiet=False):
        base = self.release_channel_url()
        if base is None:
            return
        if not quiet:
            self.status("checking", "Checking for a signed system release…")
        with tempfile.TemporaryDirectory(prefix="release-", dir=self.root) as directory:
            path = Path(directory)
            url = base.geturl().rstrip("/")
            curl = ("curl", "--disable", "--proto", "=https", "--silent", "--show-error",
                    "--max-time", "30", "--max-filesize", "65536")
            status = self.run(*curl, "--header", "X-Glacier-OTA: 2",
                              "--write-out", "%{http_code}", "--output",
                              str(path / "flake.lock"), "--suppress-connect-headers",
                              "--dump-header", str(path / "headers"), f"{url}/flake.lock", capture=True)
            if status == "204":
                self.downloaded_lock.unlink(missing_ok=True)
                self.downloaded_source.unlink(missing_ok=True)
                sync_parent(self.downloaded_lock)
                return
            if status != "200":
                raise ValueError(f"The release server returned HTTP {status}.")
            # New servers provide an origin-relative immutable location. Restrict it
            # to this channel, and retain the original workflow on legacy servers.
            expected = re.escape(base.path.rstrip("/")) + r"/releases/([a-f0-9]{64})/flake\.lock"
            locations = [
                value.strip().decode("latin-1")
                for line in (path / "headers").read_bytes().splitlines()
                for name, sep, value in [line.partition(b":")]
                if sep and name.lower() == b"content-location"
            ]
            pinned = re.fullmatch(expected, locations[0]) if len(locations) == 1 else None
            if pinned:
                url = base._replace(path=locations[0].removesuffix("/flake.lock")).geturl()
            self.run(*curl, "--fail", "--output", str(path / "flake.lock.sig"),
                     f"{url}/flake.lock.sig")
            self.run(
                "openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(self.channel_key),
                "-rawin", "-in", str(path / "flake.lock"), "-sigfile", str(path / "flake.lock.sig"),
            )
            new = read_json(path / "flake.lock")
            lock_revision(new)
            manifest_status = self.run(*curl, "--write-out", "%{http_code}", "--output",
                                       str(path / "release.json"), f"{url}/release.json", capture=True)
            if manifest_status not in ("200", "404") or (pinned and manifest_status != "200"):
                raise ValueError(f"The release manifest returned HTTP {manifest_status}.")
            if manifest_status == "200":
                self.run(*curl, "--fail", "--output", str(path / "release.json.sig"), f"{url}/release.json.sig")
                self.run("openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(self.channel_key),
                         "-rawin", "-in", str(path / "release.json"), "-sigfile", str(path / "release.json.sig"))
                if pinned and hashlib.sha256((path / "release.json").read_bytes()).hexdigest() != pinned[1]:
                    raise ValueError("The signed manifest does not match the selected release.")
                manifest = read_json(path / "release.json")
                if manifest.get("lockSha256") != hashlib.sha256((path / "flake.lock").read_bytes()).hexdigest():
                    raise ValueError("The signed manifest and lockfile do not match.")
                if "sourceSha256" in manifest:
                    self.run(*curl[:-2], "--max-filesize", str(SOURCE_LIMIT), "--fail", "--output",
                             str(path / "source.json"), f"{url}/source.json")
                    data = (path / "source.json").read_bytes()
                    decode_source(data, manifest)
                    cached = self.source_release(self.downloaded_source)
                    if not cached or manifest["sourceSequence"] > cached["manifest"]["sourceSequence"]:
                        atomic_json(self.downloaded_source, {"manifest": manifest, "lock": new,
                                                            "source": data.decode("utf-8")})
            saved = read_json(self.downloaded_lock) if self.downloaded_lock.is_file() else None
            if saved is None or release_epoch(new) > release_epoch(saved):
                atomic_json(self.downloaded_lock, new)

    def view(self):
        active = self.active()
        entries = self.generations()
        current = self.number_for(active, entries)
        status = read_json(self.status_file) if self.status_file.exists() else {
            "stage": "idle", "message": "Ready.",
        }
        running_lock = self.active_lock(active)
        revision = lock_revision(running_lock)
        update = None
        installed = None
        update_version = None
        channel = None
        try:
            installed = self.source_release(active / "glacier-source.json")
            base = self.release_channel_url()
            if base:
                channel = base.path.rstrip("/").rsplit("/", 1)[-1] or None
            latest = self.latest_release()
            if latest and release_epoch(latest) > release_epoch(running_lock):
                update = lock_revision(latest)
            source_update = self.offered_source(active, installed)
            if source_update:
                update = source_update["manifest"]["sourceSha256"]
                update_version = release_version(source_update)
        except (OSError, ValueError):
            update = "invalid"
        journal = read_json(self.journal) if self.journal.exists() else None
        if journal and journal.get("previous"):
            journal = journal["previous"]
        pending = bool(journal and journal["phase"] == "scheduled")
        pending_effective = checked_system(Path(journal["target"])) / "effective-preferences.json" if pending else None
        effective = active / "effective-preferences.json"
        verified = read_json(self.verified) if self.verified.is_file() else {}
        verified_number = verified.get("generation")
        try:
            selinux = {"0": "permissive", "1": "enforcing"}.get(SELINUX_ENFORCE.read_text().strip(), "unknown")
        except FileNotFoundError:
            selinux = "disabled"
        except OSError:
            selinux = "unknown"
        return {
            "selinuxMode": selinux,
            "latestVerifiedGeneration": verified_number
                if str(entries.get(verified_number)) == verified.get("system") else None,
            "settings": dict(self.defaults(), **self.snapshot(active))
                | (read_json(effective) if effective.is_file() else {}),
            "preferences": self.snapshot(active),
            "defaults": self.defaults(),
            "current": current,
            "generations": [
                {"number": number, "name": system.name.split("-nixos-system-", 1)[-1],
                 "hasSettings": (self.history / f"{number}.json").is_file()}
                for number, system in sorted(entries.items(), reverse=True)
            ],
            "pending": pending,
            "pendingGeneration": journal["targetGeneration"] if pending else None,
            "pendingSettings": self.snapshot(Path(journal["target"])) if pending else None,
            "pendingEffectiveSettings": read_json(pending_effective)
                if pending_effective and pending_effective.is_file() else {},
            "status": status,
            "release": revision,
            "releaseVersion": release_version(installed),
            "update": update,
            "updateVersion": update_version,
            "updateChannel": channel is not None,
            "osUpdateChannel": channel,
        }

    def run(self, *args, capture=False):
        return subprocess.run(
            args, check=True, text=True, stdout=subprocess.PIPE if capture else None,
            stdin=subprocess.DEVNULL,
        ).stdout

    def set_profile(self, number):
        if number not in self.generations():
            raise ValueError("That system generation no longer exists.")
        self.run("nix-env", "--profile", str(self.profile), "--switch-generation", str(number))

    def boot(self, target):
        self.run(str(checked_system(target) / "bin/switch-to-configuration"), "boot")
        self.run("sync", "-f", "/boot")

    def can_activate_live(self, before, target):
        for artifact in ("kernel", "kernel-modules", "initrd",
                         "etc/systemd/system/display-manager.service",
                         "etc/systemd/system/nixos-user-settings.service"):
            old, new = before / artifact, target / artifact
            if old.exists() != new.exists() or (old.exists() and old.resolve() != new.resolve()):
                return False
        try:
            return (before / "kernel-params").read_bytes() == (target / "kernel-params").read_bytes()
        except FileNotFoundError:
            return False

    def activate(self, target, changed):
        # NixOS 'test' activates services and packages while retaining the current boot default.
        self.run(str(checked_system(target) / "bin/switch-to-configuration"), "test")
        if self.active() != target:
            raise ValueError("The new configuration did not become active.")

        # New optional units can be wanted by targets that were already active.
        for key in LIVE_UNITS.keys() & set(changed):
            unit = LIVE_UNITS[key]
            self.set_live_unit(target / "etc/systemd/system", ["systemctl"], unit)
        if "sunshine" in changed:
            users = json.loads(self.run("loginctl", "list-users", "--json=short", capture=True))
            for user in users:
                command = ["systemctl", "--user", f"--machine={user['user']}@.host"]
                if self.unit_active(command, "graphical-session.target"):
                    self.set_live_unit(target / "etc/systemd/user", command, "sunshine.service")

    def unit_active(self, command, unit):
        try:
            self.run(*command, "is-active", "--quiet", unit)
        except subprocess.CalledProcessError as error:
            if error.returncode in (3, 4):
                return False
            raise
        return True

    def set_live_unit(self, directory, command, unit):
        definition = directory / unit
        if definition.is_file():
            self.run(*command, "start", unit)
        elif self.unit_active(command, unit):
            self.run(*command, "stop", unit)

    def restore_live(self, journal):
        self.restore(journal)
        self.activate(checked_system(Path(journal["base"])), journal["livePreferences"])

    def upstream_nix_lock(self, active_lock):
        # Write a lock in a throwaway directory. The running configuration and
        # the OTA cache must keep their original pins.
        with tempfile.TemporaryDirectory(prefix="upstream-nix-", dir=self.root) as directory:
            source = Path(directory)
            (source / "flake.nix").write_text(
                '{ inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05"; '
                'outputs = { self, nixpkgs }: {}; }\n'
            )
            atomic_json(source / "flake.lock", active_lock)
            self.status("evaluating", "Checking the upstream NixOS 26.05 package pin…")
            self.run("nix", "flake", "update", "nixpkgs", "--flake", f"path:{source}")
            candidate = read_json(source / "flake.lock")
            if lock_revision(candidate) == lock_revision(active_lock):
                return active_lock
            if release_epoch(candidate) <= release_epoch(active_lock):
                return active_lock
            return candidate

    def build(self, settings, lock, source_release=None):
        if not all((self.core / name).is_file() for name in ("flake.nix", "configuration.nix")):
            raise ValueError("The installed configuration in /etc/nixos is missing.")
        with tempfile.TemporaryDirectory(prefix="build-", dir=self.root) as directory:
            source = Path(directory) / "source"
            if source_release is None:
                shutil.copytree(
                    self.core, source, symlinks=True,
                    ignore=shutil.ignore_patterns(".git", "releases", "result*", "candidate-settings.json"),
                )
            else:
                data = source_release["source"].encode("utf-8")
                write_source(source, decode_source(data, source_release["manifest"]))
                site = self.core / "site"
                if site.is_dir():
                    shutil.copytree(site, source / "site")
                install = self.core / "installation.json"
                if install.is_file():
                    shutil.copyfile(install, source / "installation.json")
                atomic_json(source / "glacier-source.json", source_release)
            atomic_json(source / "candidate-settings.json", settings)
            atomic_json(source / "flake.lock", lock)
            flake = f"path:{source}#nixosConfigurations.installed.config.system.build.toplevel"
            self.status("evaluating", "Evaluating the candidate settings…")
            self.run("nix", "eval", "--no-write-lock-file", "--raw", flake + ".drvPath", capture=True)
            self.status("building", "Building and verifying the candidate system…")
            build_helper = os.environ.get("GLACIER_NIX_BUILD")
            build_command = [build_helper] if build_helper else ["nix", "build"]
            try:
                target = self.run(
                    *build_command, *(("--print-build-logs",) if self.foreground else ()),
                    "--no-write-lock-file", "--out-link", str(self.candidate_root),
                    "--print-out-paths", flake, capture=True,
                ).strip()
            except subprocess.CalledProcessError as error:
                raise ValueError(
                    "Nix could not build the candidate generation. "
                    "See journalctl -u nixos-user-settings for details, then retry the update."
                ) from error
        return checked_system(Path(target))

    def commit(self, system, number):
        settings = self.snapshot(system)
        atomic_json(self.history / f"{number}.json", {
            "generation": number, "system": str(system), "settings": settings,
            "release": lock_revision(self.active_lock(system)),
        })
        atomic_json(self.settings, settings)

    def cleanup(self):
        self.journal.unlink(missing_ok=True)
        sync_parent(self.journal)
        self.pending.unlink(missing_ok=True)
        self.candidate_root.unlink(missing_ok=True)
        sync_parent(self.pending)

    def finish_recovery(self, active):
        self.cleanup()
        try:
            self.prune_generations(active)
        except (OSError, ValueError, subprocess.SubprocessError):
            logging.exception("Could not finish removing old system generations")

    def prune_generations(self, active, remove=()):
        entries = self.generations()
        running = self.number_for(active, entries)
        if running != self.selected_number():
            return
        expired = list(remove)
        if not expired:
            older = sorted(entries.keys() - {running}, reverse=True)
            expired = older[GENERATION_LIMIT - 1:]
        previous = read_json(self.prune_pending) if self.prune_pending.exists() else []
        if not expired and not previous:
            return
        if expired:
            previous = sorted(set(previous).union(expired))
            atomic_json(self.prune_pending, previous)
            self.run("nix-env", "--profile", str(self.profile), "--delete-generations",
                     *map(str, expired))
        remaining = self.generations()
        for number in previous:
            if number not in remaining:
                snapshot = self.history / f"{number}.json"
                snapshot.unlink(missing_ok=True)
                sync_parent(snapshot)
        self.boot(active)
        self.prune_pending.unlink()
        sync_parent(self.prune_pending)

    def supports_boot_trial(self):
        return Path("/sys/firmware/efi/efivars").is_dir()

    def clear_boot_trial(self):
        self.run("bootctl", "set-oneshot", "")
        self.run("bootctl", "set-default", "")

    def restore(self, journal):
        base = checked_system(Path(journal["base"]))
        self.set_profile(journal["baseGeneration"])
        if self.profile.resolve() != base:
            raise ValueError("The previous system profile could not be restored.")
        self.boot(base)
        if journal.get("trial"):
            self.clear_boot_trial()

    def record_boot_recovery(self, journal, active):
        # A report is only written after booted-system matches the restored base.
        if self.booted.resolve() != active or active != Path(journal["base"]) or self.profile.resolve() != active:
            return
        report = {
            "time": datetime.now(timezone.utc).isoformat(),
            "bootId": self.boot_session(),
            "stagedFromBootId": journal["bootId"],
            "system": str(active),
            "generation": journal["baseGeneration"],
            "attemptedGeneration": journal.get("targetGeneration"),
            "attemptedSystem": journal.get("target"),
            "previousBootId": None,
        }
        try:
            previous = self.run("journalctl", "-b", "-1", "-o", "json", "-n", "1",
                                "--no-pager", capture=True)
            if previous.strip():
                boot_id = json.loads(previous)["_BOOT_ID"]
                if re.fullmatch(r"[0-9a-f]{32}", boot_id):
                    report["previousBootId"] = boot_id
        except (KeyError, ValueError, OSError, subprocess.SubprocessError):
            logging.info("The previous boot journal is unavailable")
        try:
            atomic_json(self.recovery_marker, report, mode=0o644)
        except OSError:
            logging.exception("Could not create the boot recovery notification")
        try:
            with Path("/var/log/glacier/boot-recovery.log").open("a", encoding="utf-8") as stream:
                os.fchmod(stream.fileno(), 0o644)
                stream.write(json.dumps(report) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
        except OSError:
            logging.exception("Could not persist the boot recovery report")

    def verify_recovery(self, boot_id):
        with self.take_lock():
            if not self.recovery_marker.is_file():
                raise ValueError("Verification is only available during a Glacier Safe Mode boot.")
            report = read_json(self.recovery_marker)
            if not isinstance(report, dict) or report.get("bootId") != self.boot_session() or boot_id != report["bootId"]:
                raise ValueError("The Safe Mode report is out of date.")
            if self.journal.exists():
                raise ValueError("Restart or cancel the pending generation first.")
            active = self.active()
            number = self.selected_number()
            entries = self.generations()
            if report.get("system") != str(active) or report.get("generation") != number or entries.get(number) != active:
                raise ValueError("The Safe Mode generation is no longer the active boot entry.")
            failed = report.get("attemptedGeneration")
            target = report.get("attemptedSystem")
            if type(failed) is not int or failed <= 0 or failed == number or not target or target == str(active):
                raise ValueError("The failed boot entry could not be identified safely.")
            if failed in entries and str(entries[failed]) != target:
                raise ValueError("The failed generation number now points to a different system.")

            # Keep the cleanup retryable if the boot menu cannot be written on the first attempt.
            if failed in entries:
                self.prune_generations(active, [failed])
            else:
                self.prune_generations(active)
            atomic_json(self.verified, {"generation": number, "system": str(active)})
            report["verified"] = True
            atomic_json(self.recovery_marker, report, mode=0o644)
            message = f"Generation {number} is the latest verified generation. Generation {failed} was removed."
            self.status("idle", message)
            return {"message": message}

    def restore_staged(self, journal):
        previous = journal["previous"]
        target = checked_system(Path(previous["target"]))
        self.set_profile(previous["targetGeneration"])
        self.boot(target)
        if previous.get("trial"):
            self.run("bootctl", "set-default", f'nixos-generation-{previous["baseGeneration"]}.conf')
            self.run("bootctl", "set-oneshot", f'nixos-generation-{previous["targetGeneration"]}.conf')
        atomic_json(self.pending, self.snapshot(target))
        atomic_json(self.journal, previous)

    def recover(self):
        # Called once per service start and at boot, before accepting requests.
        with self.take_lock():
            active = self.active()
            if not self.journal.exists():
                self.align(active)
                self.finish_recovery(active)
                if not self.status_file.exists() or read_json(self.status_file)["stage"] in {
                    "evaluating", "building", "preparing", "checking", "activating",
                }:
                    self.status("idle", "Ready.")
                return
            journal = read_json(self.journal)
            same_boot = journal["bootId"] == self.boot_session()
            if same_boot and journal["phase"] == "scheduled":
                return
            if same_boot and journal.get("previous"):
                self.restore_staged(journal)
                self.status("scheduled", "The earlier changes are ready. Restart when convenient.")
                return
            if same_boot and journal["phase"] in LIVE_PHASES:
                if journal["phase"] == "activated" and journal["target"] == str(active):
                    self.boot(active)
                    self.commit(active, self.number_for(active))
                    self.finish_recovery(active)
                    self.status("idle", "Changes applied. No restart needed.")
                else:
                    self.restore_live(journal)
                    self.align(self.active())
                    self.finish_recovery(self.active())
                    self.status("error", "Activation was interrupted. The previous configuration was restored.")
                return
            if journal.get("target") == str(self.booted.resolve()) and not same_boot:
                number = self.number_for(active)
                if journal.get("trial"):
                    self.clear_boot_trial()
                self.commit(active, number)
                self.finish_recovery(active)
                self.status("idle", f"Generation {number} is running.")
                return
            if journal["phase"] != "building" and active == Path(journal["base"]):
                self.restore(journal)
                if not same_boot and journal["phase"] == "scheduled" and self.profile == PROFILE:
                    self.record_boot_recovery(journal, active)
            self.align(active)
            self.finish_recovery(active)
            self.status("error", "The scheduled generation was not started. The running generation was retained.")

    def align(self, active):
        number = self.number_for(active)
        if self.profile.resolve() != active:
            self.set_profile(number)
            self.boot(active)
        self.commit(active, number)

    def apply(self, operation, payload):
        with self.take_lock():
            active = self.active()
            if operation == "cancel":
                journal = read_json(self.journal) if self.journal.exists() else None
                if not journal or journal["phase"] != "scheduled" or active != Path(journal["base"]):
                    raise ValueError("There is no pending generation to cancel.")
                self.restore(journal)
                self.cleanup()
                self.status("idle", "The restart change was cancelled.")
                return
            previous = read_json(self.journal) if self.journal.exists() else None
            if operation == "automatic-update" and previous:
                return
            full_update = operation == "update-all"
            if full_update:
                self.status("updating-flatpaks", "Updating system Flatpak apps and runtimes…")
                update_flatpaks("--system")
                operation = "update"
            if ((full_update or (self.foreground and operation == "update"))
                    and previous and previous["phase"] == "scheduled"):
                self.status("scheduled", "An update or configuration change is already staged. Run glss reboot to apply it.")
                return
            if previous:
                if (operation != "patch" or previous["phase"] != "scheduled"
                        or previous["bootId"] != self.boot_session()
                        or previous["base"] != str(active)
                        or self.selected_number() != previous["targetGeneration"]
                        or self.profile.resolve() != Path(previous["target"])):
                    raise ValueError("Restart or cancel the pending generation first.")
            elif self.profile.resolve() != active:
                raise ValueError("The running system and boot profile differ. Reboot or select a known-good entry.")
            if operation == "select-release-channel":
                self.select_release_channel(payload)
                self.status("idle", "Update channel selected.")
                return
            configuration = checked_system(Path(previous["target"])) if previous else active
            current = self.snapshot(configuration)
            lock = self.active_lock(configuration)
            target = None
            number = None
            released_source = self.source_release(configuration / "glacier-source.json")
            source_changed = False
            if operation == "apply":
                settings = validate(payload)
            elif operation == "patch":
                if not isinstance(payload, dict) or not payload or "schemaVersion" in payload:
                    raise ValueError("Expected preference changes.")
                settings = validate(current | payload)
            elif operation == "reset":
                settings = {"schemaVersion": 1}
            elif operation in {"update", "automatic-update"}:
                if operation == "automatic-update" and not current.get("automaticUpdates", False):
                    return
                if operation == "automatic-update":
                    if subprocess.run(["pgrep", "-x", "steam|gamescope(-wl)?"], stdout=subprocess.DEVNULL).returncode == 0:
                        return
                    self.check_release()
                elif full_update:
                    self.check_release()
                elif self.foreground:
                    if self.release_channel_url() is None:
                        raise ValueError("No signed Glacier update channel is configured.")
                    self.check_release()
                latest = self.latest_release()
                source_update = self.offered_source(active, released_source)
                if source_update:
                    released_source = source_update
                    source_changed = True
                    lock = source_update["lock"]
                elif latest and release_epoch(latest) > release_epoch(lock):
                    lock = latest
                elif (full_update and self.foreground and current.get("upstreamNixUpdates", False)
                      and (upstream_lock := self.upstream_nix_lock(lock)) != lock):
                    lock = upstream_lock
                else:
                    if full_update or self.foreground:
                        self.status("idle", "Glacier is up to date. System Flatpak updates finished." if full_update else "Glacier is up to date.")
                        return
                    if operation == "automatic-update":
                        self.status("idle", "No newer tested release is available.")
                        return
                    raise ValueError("No newer maintainer-tested release is available.")
                settings = current
            elif operation == "rollback":
                if type(payload) is not int:
                    raise ValueError("Select a generation number.")
                target = self.generations().get(payload)
                if target is None:
                    raise ValueError("That system generation no longer exists.")
                settings = self.snapshot(target)
                number = payload
            else:
                raise ValueError("Unsupported system operation.")
            if previous and settings == current:
                self.status("scheduled", "The pending configuration already matches those settings.")
                return
            if target == active or (target is None and not source_changed
                                    and not previous and settings == current and lock == self.active_lock(active)):
                self.commit(active, self.number_for(active))
                self.status("idle", "The running generation already matches those settings.")
                return

            if settings.get("selinuxMode", "disabled") != "disabled" and not self.supports_boot_trial():
                raise ValueError("Experimental SELinux requires a UEFI boot trial so Glacier can restore the previous generation.")

            changed = {key for key in current.keys() | settings.keys() if current.get(key) != settings.get(key)}
            wants_live = not previous and operation in {"apply", "patch"} and changed <= LIVE_PREFERENCES
            journal = {
                "phase": "building", "bootId": self.boot_session(), "base": str(active),
                "baseGeneration": previous["baseGeneration"] if previous else self.selected_number(),
            }
            if not previous:
                atomic_json(self.pending, settings)
                atomic_json(self.journal, journal)
            try:
                if target is None:
                    target = self.build(settings, lock, released_source) if released_source else self.build(settings, lock)
                if self.snapshot(target) != settings:
                    raise ValueError("The built system does not contain the requested settings snapshot.")
                if number is None and self.active_lock(target) != lock:
                    raise ValueError("The built system does not contain the requested release lock.")
                if released_source and number is None and self.source_release(target / "glacier-source.json") != released_source:
                    raise ValueError("The built system does not contain the requested Glacier source release.")
                live = wants_live and self.can_activate_live(active, target)
                if previous:
                    journal["previous"] = previous
                journal.update(phase="preparing", target=str(target))
                atomic_json(self.journal, journal)
                self.status("preparing", "Preparing activation…" if live else "Preparing the next boot…")
                if number is None:
                    self.run("nix-env", "--profile", str(self.profile), "--set", str(target))
                    number = self.selected_number()
                else:
                    self.set_profile(number)
                if self.profile.resolve() != target:
                    raise ValueError("The candidate profile did not point to the expected generation.")
                if live:
                    journal.update(phase="activating", targetGeneration=number, livePreferences=sorted(changed))
                    atomic_json(self.journal, journal)
                    self.status("activating", "Applying changes without restarting…")
                    self.activate(target, changed)
                    journal["phase"] = "activated"
                    atomic_json(self.journal, journal)
                    self.boot(target)
                    self.commit(target, number)
                    self.finish_recovery(target)
                    self.status("idle", "Changes applied. No restart needed.")
                    return
                trial = self.supports_boot_trial()
                if trial:
                    journal["trial"] = True
                    atomic_json(self.journal, journal)
                    self.run("bootctl", "set-default", f'nixos-generation-{journal["baseGeneration"]}.conf')
                self.boot(target)
                if trial:
                    self.run("bootctl", "set-oneshot", f"nixos-generation-{number}.conf")
                atomic_json(self.pending, settings)
                scheduled = dict(journal, phase="scheduled", targetGeneration=number)
                scheduled.pop("previous", None)
                atomic_json(self.journal, scheduled)
                version = release_version(released_source) if source_changed else None
                ready = f"Glacier {version}" if version else f"Generation {number}"
                restart = "Run glss reboot when you are ready." if self.foreground else "Restart when convenient."
                self.status("scheduled", f"{ready} is ready. {restart}")
            except (Exception, KeyboardInterrupt) as error:
                if isinstance(error, KeyboardInterrupt) and not self.foreground:
                    raise
                if previous:
                    if "previous" in journal:
                        self.restore_staged(journal)
                    raise
                if journal["phase"] in LIVE_PHASES:
                    if self.journal.exists():
                        self.restore_live(journal)
                        self.align(self.active())
                elif journal["phase"] != "building":
                    # Keep the journal if restoring the bootloader also fails.
                    self.restore(journal)
                self.cleanup()
                raise
