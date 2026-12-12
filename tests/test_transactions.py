import hashlib
import json
import socket
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

SOURCE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SOURCE / "apps"), str(SOURCE / "schema"), str(SOURCE / "installer")]
from backend import Request
from glss import main as glss_main, parse_changes
from install import partitions, write_system
from preferences import decode, validate
from release_source import decode_source, release_version
from transactions import Store, atomic_json, lock_revision, read_json


class FakeSystem(Store):
    def __init__(self, working):
        self.running = working / "booted"
        self.boot_token = working / "boot-id"
        self.boot_token.write_text("first-boot")
        self.core = working / "core"
        self.core.mkdir()
        profile = working / "system"
        super().__init__(working / "settings", self.core, profile, self.running, self.boot_token)
        self.fake_lock = read_json(SOURCE / "flake.lock")
        self.first = self.system("initial", {"schemaVersion": 1}, self.fake_lock)
        self.link_generation(1, self.first)
        self.select(1)
        self.running.symlink_to(self.first)
        self.next_boot = self.first
        self.fail_build = False
        self.fail_boot = False
        self.interrupt_boot = False

    def system(self, name, settings, lock):
        path = self.profile.parent / f"stub-nixos-system-{name}"
        path.mkdir(exist_ok=True)
        (path / "bin").mkdir(exist_ok=True)
        (path / "bin/switch-to-configuration").touch()
        atomic_json(path / "user-settings.json", settings)
        atomic_json(path / "release-lock.json", lock)
        return path

    def link_generation(self, number, path):
        (self.profile.parent / f"system-{number}-link").symlink_to(path)

    def select(self, number):
        self.profile.unlink(missing_ok=True)
        self.profile.symlink_to(f"system-{number}-link")

    def build(self, settings, lock):
        if self.fail_build:
            raise subprocess.CalledProcessError(1, "nix build")
        identity = json.dumps([settings, lock], sort_keys=True).encode()
        return self.system(hashlib.sha256(identity).hexdigest()[:16], settings, lock)

    def supports_boot_trial(self):
        return False

    def run(self, *args, capture=False):
        if args[0] != "nix-env":
            raise AssertionError(args)
        if args[3] == "--set":
            number = max(self.generations()) + 1
            self.link_generation(number, Path(args[4]))
            self.select(number)
        elif args[3] == "--delete-generations":
            for value in args[4:]:
                if int(value) == self.selected_number():
                    raise AssertionError("Deleting the selected generation")
                self.profile.with_name(f"system-{value}-link").unlink()
        else:
            self.select(int(args[4]))

    def boot(self, target):
        if self.fail_boot:
            self.fail_boot = False
            raise subprocess.CalledProcessError(1, "boot")
        self.next_boot = target
        if self.interrupt_boot:
            self.interrupt_boot = False
            raise KeyboardInterrupt()

    def reboot(self, selected=None):
        self.boot_token.write_text(self.boot_session() + "-next")
        self.running.unlink()
        self.running.symlink_to(selected or self.next_boot)
        self.recover()


class PreferencesTests(unittest.TestCase):
    def test_selinux_mode_choices(self):
        self.assertEqual(validate({"selinuxMode": "permissive"})["selinuxMode"], "permissive")
        self.assertEqual(validate({"selinuxMode": "disabled"})["selinuxMode"], "disabled")
        self.assertEqual(validate({"selinuxMode": "enforcing"})["selinuxMode"], "enforcing")
        with patch("glss.mutate") as apply:
            self.assertEqual(glss_main(["selinux", "permissive"]), 0)
        apply.assert_called_once_with("patch", {"selinuxMode": "permissive"})

    def test_glss_check_displays_available_release_without_running_admin_helper(self):
        from glss import UPDATE_CHECK_TIMEOUT, run

        view = {"pending": False, "update": "candidate", "updateVersion": "1.0.0"}
        with patch("glss.request", return_value=view) as request, patch("glss.subprocess.run") as command, patch(
            "builtins.print"
        ) as output:
            run("check")
        request.assert_called_once_with("check-update", timeout=UPDATE_CHECK_TIMEOUT)
        command.assert_not_called()
        output.assert_called_with("Glacier 1.0.0 is available.")

    def test_glss_update_updates_user_flatpaks_and_prompts_only_for_pending_system(self):
        from glss import run
        for pending in (False, True):
            with self.subTest(pending=pending), patch("glss.subprocess.run", return_value=Mock(returncode=0)) as system, patch(
                "glss.update_flatpaks"
            ) as flatpaks, patch("glss.request", return_value={"pending": pending}), patch("glss.update_done") as done:
                run("update")
            self.assertEqual(system.call_count, 2)
            system.assert_any_call(["/run/wrappers/bin/pkexec", "glacier-terminal-update", "update"], check=True)
            system.assert_any_call(["nix", "profile", "upgrade", "--all"], check=True)
            flatpaks.assert_called_once_with("--user")
            self.assertEqual(done.call_count, int(pending))

    def test_glss_update_stops_when_admin_helper_fails(self):
        from glss import run
        with patch("glss.mutate", side_effect=subprocess.CalledProcessError(126, "pkexec")), patch(
            "glss.update_flatpaks"
        ) as flatpaks, patch("glss.request") as status:
            with self.assertRaises(subprocess.CalledProcessError):
                run("update")
        flatpaks.assert_not_called()
        status.assert_not_called()

    def test_cli_mutations_execute_in_the_terminal(self):
        from glss import mutate

        for operation, payload in (("patch", {"ssh": True}), ("rollback", 1),
                                   ("select-release-channel", "beta"), ("cancel", None), ("reset", None)):
            with self.subTest(operation=operation), patch("glss.subprocess.run") as run, patch("glss.request") as request:
                mutate(operation, payload)
            arguments = ["/run/wrappers/bin/pkexec", "glacier-terminal-update", operation]
            if payload is not None:
                arguments.append(json.dumps(payload))
            run.assert_called_once_with(arguments, check=True)
            request.assert_not_called()

    def test_cli_uses_release_channel_display_names(self):
        from glss import FEATURES, show_status

        for channel, label in (("stable", "Glacier Stable"), ("beta", "Glacier Pre-release")):
            with self.subTest(channel=channel), patch("builtins.print") as output:
                show_status({
                    "current": 1, "release": "a" * 40, "osUpdateChannel": channel,
                    "settings": {key: False for key, _, _ in FEATURES.values()},
                    "status": {"message": "Ready"}, "pending": False,
                })
            output.assert_any_call(f"OS channel: {label}")

    def test_cli_batches_validated_preferences(self):
        with patch("glss.mutate") as mutate:
            self.assertEqual(glss_main(["set", "decky=on", "adaptive-sync=off", "vlc=true"]), 0)
        mutate.assert_called_once_with("patch", {"decky": True, "adaptiveSync": False, "vlc": True})
        for args in (["ssh=maybe"], ["decky=on", "decky=off"], ["schemaVersion=1"]):
            with self.subTest(args=args), self.assertRaises(ValueError):
                parse_changes(args)

    def test_validation_and_migration(self):
        self.assertEqual(validate({"hostName": "bedroom"}), {"schemaVersion": 1, "hostname": "bedroom"})
        self.assertEqual(validate({"locale": "en_GB.UTF-8", "timezone": "Europe/London"})["schemaVersion"], 1)
        for value in ({}, {"schemaVersion": 1}):
            self.assertEqual(validate(value), {"schemaVersion": 1})
        for value in [
            {"schemaVersion": True}, {"schemaVersion": 9}, {"bluetooth": "false"},
            {"hostname": "bad;hostname"}, {"timezone": "../localtime"}, {"timezone": "Europe/Nowhere"},
            {"unknown": False}, {"hostName": "a", "hostname": "b"}, [],
        ]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate(value)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            decode('{"schemaVersion": 1, "schemaVersion": 1}')

    def test_release_lock(self):
        lock = json.loads((SOURCE / "flake.lock").read_text())
        self.assertEqual(len(lock_revision(lock)), 40)
        lock["nodes"]["nixpkgs"]["locked"]["owner"] = "other"
        with self.assertRaisesRegex(ValueError, "release"):
            lock_revision(lock)


class InstallerTests(unittest.TestCase):
    def test_partition_lookup_requests_the_device_tree(self):
        disk = "/dev/nvme0n1"
        response = {"blockdevices": [{"path": disk, "partn": None, "children": [
            {"path": disk + "p1", "partn": 1},
            {"path": disk + "p2", "partn": 2},
        ]}]}
        with patch("install.output", return_value=json.dumps(response)) as lsblk:
            self.assertEqual(partitions(disk), {"1": disk + "p1", "2": disk + "p2"})
        self.assertIn("--tree", lsblk.call_args.args)


    def test_install_mounts_the_new_filesystems_by_type(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            parts = {"1": "/dev/nvme0n1p1", "2": "/dev/nvme0n1p2"}
            def stop_after_mount(*args, **kwargs):
                if args[:3] == ("mount", "-t", "vfat"):
                    raise RuntimeError("stop after mount")
            with patch("install.partitions", return_value=parts), patch(
                "install.run", side_effect=stop_after_mount,
            ) as command:
                with self.assertRaisesRegex(RuntimeError, "stop after mount"):
                    write_system("/dev/nvme0n1", root, "testplayer", "", {}, "mesa")
            command.assert_any_call("mount", "-t", "ext4", parts["2"], str(root))
            command.assert_any_call("mount", "-t", "vfat", parts["1"], str(root / "boot"))


class ProtocolTests(unittest.TestCase):
    def test_update_checks_return_fresh_results_without_polkit(self):
        req = object.__new__(Request)
        req.request = Mock()
        req.server = Mock()
        with patch("backend.authorised") as polkit:
            for operation in ("check-update", "steam-check-update"):
                self.assertIs(req.process({"operation": operation}), req.server.store.check_for_updates.return_value)
        polkit.assert_not_called()
        req.request.getsockopt.assert_not_called()
        self.assertEqual(req.server.operation_lock.release.call_count, 2)

    def test_steam_install_uses_only_noninteractive_update_authorisation(self):
        req = object.__new__(Request)
        req.request = Mock()
        req.request.getsockopt.return_value = struct.pack("3i", 42, 1000, 1000)
        req.server = Mock()
        with patch.object(socket, "SO_PEERCRED", 17, create=True), patch("backend.authorised", return_value=False) as polkit:
            with self.assertRaisesRegex(ValueError, "authorisation"):
                req.process({"operation": "steam-update"})
        polkit.assert_called_once_with(42, 1000, "org.nixos.user-settings.install-signed-update", interactive=False)
        req.server.operation_lock.acquire.assert_not_called()

    def test_authorised_steam_install_starts_the_standard_update_transaction(self):
        req = object.__new__(Request)
        req.request = Mock()
        req.request.getsockopt.return_value = struct.pack("3i", 42, 1000, 1000)
        req.server = Mock()
        with (patch.object(socket, "SO_PEERCRED", 17, create=True),
              patch("backend.authorised", return_value=True),
              patch("backend.threading.Thread") as worker):
            self.assertEqual(req.process({"operation": "steam-update"}), {"accepted": True})
        worker.assert_called_once_with(target=req.server.start_job, args=("update-all", None), daemon=True)
        worker.return_value.start.assert_called_once_with()

    def test_mutation_is_rejected_before_state_access_when_polkit_denies_it(self):
        req = object.__new__(Request)
        req.request = Mock()
        req.request.getsockopt.return_value = struct.pack("3i", 42, 1000, 1000)
        req.server = Mock()
        with patch.object(socket, "SO_PEERCRED", 17, create=True), patch("backend.authorised", return_value=False) as polkit:
            with self.assertRaisesRegex(ValueError, "authorisation"):
                req.process({"operation": "apply", "payload": {"hostname": "lounge"}})
        polkit.assert_called_once_with(42, 1000)
        req.server.operation_lock.acquire.assert_not_called()
        req.server.store.status.assert_not_called()

    def test_steam_update_request_cannot_carry_extra_arguments(self):
        req = object.__new__(Request)
        req.request = Mock()
        req.request.getsockopt.return_value = struct.pack("3i", 42, 1000, 1000)
        req.server = Mock()
        with patch.object(socket, "SO_PEERCRED", 17, create=True), patch("backend.authorised") as polkit:
            with self.assertRaisesRegex(ValueError, "takes no arguments"):
                req.process({"operation": "steam-update", "payload": {"url": "https://other.example"}})
        polkit.assert_not_called()
        req.server.operation_lock.acquire.assert_not_called()


class TransactionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        verifier = patch("transactions.checked_system", side_effect=lambda path: path)
        verifier.start()
        self.addCleanup(verifier.stop)
        self.store = FakeSystem(Path(directory.name).resolve())
        self.store.recover()

    def test_invalid_request_leaves_running_generation(self):
        with self.assertRaises(ValueError):
            self.store.apply("apply", {"hostname": "a/value"})
        self.assertEqual(self.store.selected_number(), 1)
        self.assertFalse(self.store.pending.exists())

    def test_batched_optional_features_keep_existing_preferences(self):
        self.store.apply("apply", {"hostname": "lounge"})
        self.store.reboot()
        with patch.object(self.store, "build", wraps=self.store.build) as build:
            self.store.apply("patch", {"decky": True, "vlc": True, "ssh": False})
        build.assert_called_once()
        self.assertFalse(self.store.view()["settings"]["decky"])
        self.assertTrue(self.store.view()["pendingSettings"]["decky"])
        self.assertEqual(self.store.view()["pendingSettings"]["hostname"], "lounge")
        self.store.reboot()
        self.assertTrue(self.store.view()["settings"]["decky"])

    def test_interrupted_live_activation_restores_boot_and_running_preferences(self):
        self.store.current = self.store.root / "current-system"
        self.store.current.symlink_to(self.store.first)

        def activate(target, changed):
            self.store.current.unlink()
            self.store.current.symlink_to(target)
            if target != self.store.first:
                raise KeyboardInterrupt

        with patch.object(self.store, "can_activate_live", return_value=True):
            with patch.object(self.store, "activate", side_effect=activate):
                with self.assertRaises(KeyboardInterrupt):
                    self.store.apply("patch", {"decky": True})
                self.assertNotEqual(self.store.active(), self.store.first)
                self.assertEqual(self.store.booted.resolve(), self.store.first)
                self.store.recover()

        self.assertEqual(self.store.active(), self.store.first)
        self.assertEqual(self.store.next_boot, self.store.first)
        self.assertEqual(self.store.selected_number(), 1)
        self.assertFalse(self.store.journal.exists())
        self.assertFalse(self.store.view()["settings"]["decky"])

    def test_stage_commit_rollback_and_preserve_files(self):
        sentinels = []
        for filename in [
            "home/player/.local/share/Steam/config/loginusers.vdf",
            "home/player/.local/share/Steam/steamapps/common/Game/save",
            "home/player/.config/sunshine/sunshine_state.json",
            "var/lib/bluetooth/device/info", "etc/NetworkManager/system-connections/wifi",
        ]:
            path = self.store.root.parent / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("sentinel")
            sentinels.append(path)
        self.store.apply("apply", {"hostname": "lounge", "bluetooth": False})
        self.assertEqual(self.store.selected_number(), 2)
        self.assertEqual(read_json(self.store.settings), {"schemaVersion": 1})
        self.assertTrue(self.store.view()["pending"])
        self.store.recover()
        self.assertTrue(self.store.view()["pending"])
        self.store.reboot()
        self.assertEqual(read_json(self.store.settings), {"schemaVersion": 1, "hostname": "lounge", "bluetooth": False})
        self.assertTrue((self.store.history / "2.json").exists())
        self.store.apply("rollback", 1)
        self.store.reboot()
        self.assertEqual(read_json(self.store.settings), {"schemaVersion": 1})
        self.assertEqual(self.store.view()["current"], 1)
        self.assertEqual([item.read_text() for item in sentinels], ["sentinel"] * len(sentinels))

    def test_reset_and_cancel(self):
        self.store.apply("apply", {"hostname": "lounge"})
        self.store.reboot()
        self.store.apply("reset", None)
        self.store.apply("cancel", None)
        self.assertEqual(self.store.view()["settings"]["hostname"], "lounge")
        self.store.apply("reset", None)
        self.store.reboot()
        self.assertEqual(self.store.view()["settings"]["hostname"], "nixos")

    def test_missing_and_corrupt_settings(self):
        self.store.apply("apply", {"hostname": "lounge"})
        self.store.reboot()
        for corrupt in (False, True):
            if corrupt:
                self.store.settings.write_text("{")
            else:
                self.store.settings.unlink()
            self.store.recover()
            self.assertEqual(read_json(self.store.settings)["hostname"], "lounge")

    def test_failed_build_and_boot(self):
        for attribute in ("fail_build", "fail_boot"):
            setattr(self.store, attribute, True)
            with self.assertRaises(subprocess.SubprocessError):
                self.store.apply("apply", {"hostname": "lounge"})
            self.store.recover()
            self.assertEqual(self.store.selected_number(), 1)
            self.assertFalse(self.store.journal.exists())
            self.assertEqual(read_json(self.store.settings), {"schemaVersion": 1})

    def test_interruption_before_reboot_recovers_base(self):
        self.store.interrupt_boot = True
        with self.assertRaises(KeyboardInterrupt):
            self.store.apply("apply", {"hostname": "lounge"})
        self.store.recover()
        self.assertEqual(self.store.selected_number(), 1)
        self.assertEqual(self.store.next_boot, self.store.first)

    def test_interruption_followed_by_successful_boot_commits(self):
        self.store.interrupt_boot = True
        with self.assertRaises(KeyboardInterrupt):
            self.store.apply("apply", {"hostname": "lounge"})
        self.store.reboot()
        self.assertEqual(self.store.selected_number(), 2)
        self.assertEqual(read_json(self.store.settings)["hostname"], "lounge")

    def test_trial_keeps_previous_generation_as_firmware_default(self):
        real_run = self.store.run
        bootctl = Mock()
        def run(*args, **kwargs):
            if args[0] == "bootctl":
                return bootctl(*args[1:])
            return real_run(*args, **kwargs)

        with patch.object(self.store, "supports_boot_trial", return_value=True), patch.object(self.store, "run", side_effect=run):
            self.store.apply("apply", {"hostname": "lounge"})
            self.assertEqual(bootctl.call_args_list[0].args, ("set-default", "nixos-generation-1.conf"))
            self.assertEqual(bootctl.call_args_list[1].args, ("set-oneshot", "nixos-generation-2.conf"))
            self.store.reboot(selected=self.store.first)

        self.assertEqual(self.store.selected_number(), 1)
        self.assertFalse(self.store.journal.exists())
        self.assertEqual(bootctl.call_args_list[-2].args, ("set-oneshot", ""))
        self.assertEqual(bootctl.call_args_list[-1].args, ("set-default", ""))

    def test_boot_menu_rollback_restores_snapshot_and_default(self):
        self.store.apply("apply", {"hostname": "lounge"})
        self.store.reboot()
        self.store.reboot(selected=self.store.first)
        self.assertEqual(self.store.view()["current"], 1)
        self.assertEqual(self.store.view()["settings"]["hostname"], "nixos")
        self.assertEqual(self.store.selected_number(), 1)

    def test_prunes_overflow_after_boot_and_retains_rollback_while_pending(self):
        for number in range(2, 11):
            self.store.link_generation(number, self.store.system(str(number), {}, self.store.fake_lock))
        self.store.apply("apply", {"hostname": "lounge"})
        self.store.recover()
        self.assertEqual(set(self.store.generations()), set(range(1, 12)))
        self.store.reboot()
        self.assertEqual(set(self.store.generations()), set(range(2, 12)))
        self.assertEqual(self.store.selected_number(), 11)
        self.assertFalse((self.store.history / "1.json").exists())

    def test_prune_keeps_an_older_running_generation_and_retries_boot_refresh(self):
        for number in range(2, 12):
            self.store.link_generation(number, self.store.system(str(number), {}, self.store.fake_lock))
        self.store.fail_boot = True
        with self.assertLogs(level="ERROR"):
            self.store.recover()
        self.assertEqual(set(self.store.generations()), {1, *range(3, 12)})
        self.assertTrue(self.store.prune_pending.exists())
        self.assertTrue((self.store.history / "1.json").is_file())
        self.store.recover()
        self.assertFalse(self.store.prune_pending.exists())
        self.assertEqual(self.store.next_boot, self.store.first)

    def test_new_edits_merge_into_pending_configuration_with_one_reboot(self):
        self.store.apply("patch", {"hostname": "lounge"})
        self.store.apply("patch", {"vlc": True})
        view = self.store.view()
        self.assertFalse(view["settings"]["vlc"])
        self.assertEqual(view["pendingGeneration"], 3)
        self.assertTrue(view["pendingSettings"]["vlc"])
        self.assertEqual(view["pendingSettings"]["hostname"], "lounge")
        self.store.reboot()
        self.assertTrue(self.store.view()["settings"]["vlc"])
        self.assertEqual(self.store.view()["settings"]["hostname"], "lounge")

    def test_failed_replacement_keeps_previously_staged_changes(self):
        self.store.apply("patch", {"hostname": "lounge"})
        original = self.store.view()["pendingGeneration"]
        self.store.fail_build = True
        with self.assertRaises(subprocess.CalledProcessError):
            self.store.apply("patch", {"vlc": True})
        self.store.fail_build = False
        self.store.fail_boot = True
        with self.assertRaises(subprocess.CalledProcessError):
            self.store.apply("patch", {"vlc": True})
        self.assertEqual(self.store.selected_number(), original)
        self.assertEqual(self.store.view()["pendingSettings"]["hostname"], "lounge")
        self.assertNotIn("vlc", self.store.view()["pendingSettings"])

    def test_concurrent_and_pending_operations(self):
        with self.store.take_lock(), self.assertRaisesRegex(ValueError, "in progress"):
            self.store.apply("reset", None)
        self.store.apply("apply", {"hostname": "lounge"})
        with self.assertRaisesRegex(ValueError, "pending"):
            self.store.apply("apply", {"hostname": "another"})
        self.assertEqual(read_json(self.store.pending)["hostname"], "lounge")

    def test_staged_release_preserves_preferences(self):
        self.store.apply("apply", {"hostname": "lounge", "automaticUpdates": True})
        self.store.reboot()
        pinned = read_json(SOURCE / "flake.lock")
        pinned["nodes"]["nixpkgs"]["locked"]["rev"] = "a" * 40
        pinned["nodes"]["nixpkgs"]["locked"]["lastModified"] += 1
        self.store.staged_lock.parent.mkdir()
        atomic_json(self.store.staged_lock, pinned)
        with patch("transactions.subprocess.run", return_value=subprocess.CompletedProcess([], 1)):
            self.store.apply("automatic-update", None)
        self.store.reboot()
        self.assertEqual(self.store.view()["release"], "a" * 40)
        self.assertEqual(self.store.view()["settings"]["hostname"], "lounge")

    def test_ota_rejects_alternate_endpoints_before_contacting_them(self):
        self.store.channel_config.parent.mkdir()
        urls = (
            "https://192.168.1.106:8443/beta/", "https://gameos.local:8443/beta/",
            "https://updates.glacieros.org.evil.example/beta/",
            "https://updates.glacieros.org:8443/beta/", "https://updates.glacieros.org/beta/../stable/",
            "https://updates.glacieros.org/beta/?other=1",
        )
        with patch.object(self.store, "run") as run:
            for url in urls:
                atomic_json(self.store.channel_config, {"baseUrl": url})
                with self.subTest(url=url), self.assertRaisesRegex(ValueError, "public channel"):
                    self.store.check_release()
            run.assert_not_called()

    def test_manual_update_can_stage_an_upstream_nix_pin_when_enabled(self):
        self.store.apply("patch", {"upstreamNixUpdates": True})
        self.store.reboot()
        upstream = read_json(SOURCE / "flake.lock")
        pin = upstream["nodes"]["nixpkgs"]["locked"]
        pin["rev"] = "1" * 40
        pin["lastModified"] += 1
        self.store.foreground = True
        with patch("transactions.update_flatpaks"), patch.object(self.store, "check_release"), patch.object(
            self.store, "upstream_nix_lock", return_value=upstream
        ) as lookup:
            self.store.apply("update-all", None)
        lookup.assert_called_once_with(self.store.fake_lock)
        self.assertTrue(self.store.view()["pending"])
        self.store.reboot()
        self.assertEqual(self.store.active_lock(self.store.active()), upstream)

    def test_manual_update_skips_upstream_nix_when_disabled(self):
        self.store.foreground = True
        with patch("transactions.update_flatpaks"), patch.object(self.store, "check_release"), patch.object(
            self.store, "upstream_nix_lock"
        ) as lookup:
            self.store.apply("update-all", None)
        lookup.assert_not_called()
        self.assertFalse(self.store.view()["pending"])

    def test_full_update_updates_flatpaks_when_glacier_is_current(self):
        with patch("transactions.update_flatpaks") as flatpaks, patch.object(
            self.store, "check_release"
        ) as ota:
            self.store.apply("update-all", None)

        flatpaks.assert_called_once_with("--system")
        ota.assert_called_once_with()
        self.assertEqual(self.store.view()["status"]["stage"], "idle")
        self.assertFalse(self.store.view()["pending"])

    def test_automatic_update_leaves_pending_generation_alone(self):
        self.store.apply("apply", {"automaticUpdates": True})
        self.store.reboot()
        self.store.apply("patch", {"autoLogin": False})
        pending = self.store.journal.read_bytes()
        status = self.store.status_file.read_bytes()

        with patch.object(self.store, "check_release") as check, patch.object(self.store, "build") as build:
            self.store.apply("automatic-update", None)

        check.assert_not_called()
        build.assert_not_called()
        self.assertEqual(self.store.journal.read_bytes(), pending)
        self.assertEqual(self.store.status_file.read_bytes(), status)

    def test_full_update_preserves_pending_system_generation(self):
        self.store.apply("patch", {"autoLogin": False})
        pending = self.store.journal.read_bytes()
        with patch("transactions.update_flatpaks") as flatpaks, patch.object(
            self.store, "check_release"
        ) as ota:
            self.store.apply("update-all", None)

        flatpaks.assert_called_once_with("--system")
        ota.assert_not_called()
        self.assertEqual(self.store.journal.read_bytes(), pending)
        self.assertEqual(self.store.view()["status"]["stage"], "scheduled")

    def test_selinux_requires_uefi_before_staging(self):
        self.assertEqual(self.store.view()["settings"]["selinuxMode"], "disabled")
        with patch.object(self.store, "build") as build:
            with self.assertRaisesRegex(ValueError, "UEFI boot trial"):
                self.store.apply("patch", {"selinuxMode": "permissive"})
        build.assert_not_called()
        self.assertFalse(self.store.view()["pending"])

    def test_selinux_mode_is_boot_bound_and_running_status_comes_from_kernel(self):
        enforce = self.store.root / "enforce"
        def run(*args, **kwargs):
            if args[0] != "bootctl":
                return FakeSystem.run(self.store, *args, **kwargs)
        with patch("transactions.SELINUX_ENFORCE", enforce), patch.object(
            self.store, "supports_boot_trial", return_value=True
        ), patch.object(self.store, "run", side_effect=run), patch.object(self.store, "activate") as activate:
            self.store.apply("patch", {"selinuxMode": "permissive"})
            before = self.store.view()
            self.assertTrue(before["pending"])
            self.assertEqual(before["pendingSettings"]["selinuxMode"], "permissive")
            self.assertEqual(before["selinuxMode"], "disabled")
            enforce.write_text("0")
            self.store.reboot()
            after = self.store.view()
            self.assertFalse(after["pending"])
            self.assertEqual(after["selinuxMode"], "permissive")
            self.assertEqual(after["settings"]["selinuxMode"], "permissive")
        activate.assert_not_called()

    def test_empty_https_channel_reports_no_update(self):
        self.store.channel_config.parent.mkdir()
        atomic_json(self.store.channel_config, {"baseUrl": "https://updates.glacieros.org/stable/"})
        atomic_json(self.store.downloaded_lock, self.store.fake_lock)
        self.store.downloaded_source.write_text("withdrawn")
        with patch.object(self.store, "run", return_value="204") as run:
            self.store.check_for_updates()
        run.assert_called_once()
        self.assertIn("X-Glacier-OTA: 2", run.call_args.args)
        self.assertFalse(self.store.downloaded_source.exists())
        self.assertFalse(self.store.downloaded_lock.exists())
        self.assertIsNone(self.store.view()["update"])
        self.assertEqual(self.store.view()["status"]["stage"], "idle")

    def test_https_channel_missing_route_reports_error(self):
        self.store.channel_config.parent.mkdir()
        atomic_json(self.store.channel_config, {"baseUrl": "https://updates.glacieros.org/beta/"})
        with patch.object(self.store, "run", return_value="404"):
            with self.assertRaisesRegex(ValueError, "HTTP 404"):
                self.store.check_release()
        self.assertFalse(self.store.downloaded_lock.exists())

    def test_https_check_pins_all_files_to_the_selected_release(self):
        self.store.channel_config.parent.mkdir()
        base = "https://updates.glacieros.org/beta"
        atomic_json(self.store.channel_config, {"baseUrl": f"{base}/"})
        lock = json.dumps(self.store.fake_lock).encode()
        source = json.dumps({name: "{}" for name in
                             ("flake.nix", "configuration.nix", "hardware-configuration.nix")}).encode()
        manifest = json.dumps({"version": "v0.1.0-beta.15", "sourceSequence": 15,
                               "lockSha256": hashlib.sha256(lock).hexdigest(),
                               "sourceSha256": hashlib.sha256(source).hexdigest()}).encode()
        digest = hashlib.sha256(manifest).hexdigest()
        immutable = f"{base}/releases/{digest}"
        location = f"/beta/releases/{digest}/flake.lock"
        for header, root, mixed in ((location, immutable, False), (None, base, False),
                                    (f"/stable/releases/{digest}/flake.lock", base, False),
                                    (location, immutable, True)):
            with self.subTest(header=header, mixed=mixed):
                urls = []
                self.store.downloaded_source.unlink(missing_ok=True)
                self.store.downloaded_lock.unlink(missing_ok=True)

                def request(*args, **kwargs):
                    if args[0] == "openssl":
                        return
                    urls.append(args[-1])
                    output = Path(args[args.index("--output") + 1])
                    if len(urls) == 1:
                        headers = Path(args[args.index("--dump-header") + 1])
                        headers.write_text(f"Content-Location: {header}\n" if header else "")
                        output.write_bytes(lock)
                        return "200"
                    if output.name == "release.json":
                        output.write_bytes(manifest.replace(b"beta.15", b"beta.16") if mixed else manifest)
                        return "200"
                    output.write_bytes(source if output.name == "source.json" else b"fixture signature")

                with patch.object(self.store, "run", side_effect=request):
                    if mixed:
                        with self.assertRaisesRegex(ValueError, "does not match the selected release"):
                            self.store.check_release(quiet=True)
                    else:
                        self.store.check_release(quiet=True)

                expected = ["flake.lock.sig", "release.json", "release.json.sig"]
                if not mixed:
                    expected.append("source.json")
                self.assertEqual(urls, [f"{base}/flake.lock", *(f"{root}/{name}" for name in expected)])
                self.assertEqual(self.store.downloaded_source.is_file(), not mixed)
                self.assertEqual(self.store.downloaded_lock.is_file(), not mixed)

    def test_switching_from_beta_cannot_offer_its_cached_update_on_stable(self):
        self.store.channel_config.parent.mkdir()
        atomic_json(self.store.channel_config, {"baseUrl": "https://updates.glacieros.org/stable/"})
        self.store.apply("select-release-channel", "beta")
        self.assertEqual(self.store.release_channel_url().geturl(), "https://updates.glacieros.org/beta/")
        self.assertEqual(self.store.view()["osUpdateChannel"], "beta")
        atomic_json(self.store.downloaded_lock, self.store.fake_lock)
        self.store.apply("select-release-channel", "stable")
        self.assertFalse(self.store.downloaded_lock.exists())
        self.assertEqual(self.store.release_channel_url().geturl(), "https://updates.glacieros.org/stable/")
        self.assertEqual(self.store.view()["osUpdateChannel"], "stable")
        self.assertEqual(self.store.channel_config.stat().st_mode & 0o777, 0o644)
        with self.assertRaises(ValueError):
            self.store.apply("select-release-channel", "https://other.example/beta/")

    def test_release_version_handles_legacy_and_semantic_tags(self):
        for tag in (None, "glacier-ota-beta-20261128.18", "v01.0.0", "v0.1.0-beta.01"):
            self.assertIsNone(release_version({"manifest": {"version": tag}}))
        self.assertEqual(release_version({"manifest": {"version": "v1.2.3+build.01"}}), "1.2.3+build.01")

    def test_source_update_with_same_pin_and_digest_validation(self):
        files = {name: "{}" for name in ("flake.nix", "configuration.nix", "hardware-configuration.nix")}
        source = json.dumps(files)
        manifest = {"sourceSequence": 1, "sourceSha256": hashlib.sha256(source.encode()).hexdigest(),
                    "version": "v0.1.0-beta.1"}
        release = {"source": source, "manifest": manifest, "lock": self.store.fake_lock}
        atomic_json(self.store.downloaded_source, release)
        self.assertEqual(self.store.view()["update"], manifest["sourceSha256"])
        self.assertEqual(self.store.view()["updateVersion"], "0.1.0-beta.1")
        self.assertIsNone(self.store.view()["releaseVersion"])
        atomic_json(self.store.first / "glacier-source.json", release)
        view = self.store.view()
        self.assertIsNone(view["update"])
        self.assertIsNone(view["updateVersion"])
        self.assertEqual(view["releaseVersion"], "0.1.0-beta.1")
        self.assertEqual(view["current"], 1)
        with self.assertRaisesRegex(ValueError, "does not match"):
            decode_source((source + "\n").encode(), manifest)
        files["modules/../escape.nix"] = "{}"
        unsafe = json.dumps(files).encode()
        manifest["sourceSha256"] = hashlib.sha256(unsafe).hexdigest()
        with self.assertRaisesRegex(ValueError, "Invalid file"):
            decode_source(unsafe, manifest)


if __name__ == "__main__":
    unittest.main()
