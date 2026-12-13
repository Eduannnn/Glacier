"""The native Steam updater must handle a successful Flatpak-only update."""
import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

APPS = Path(__file__).resolve().parents[1] / "apps"
sys.path.insert(0, str(APPS))
steam_update = runpy.run_path(str(APPS / "steam-update.py"))
main = steam_update["main"]


class SteamUpdateTests(unittest.TestCase):
    def test_channel_list_uses_glacier_names(self):
        for channel, branch in (("stable", "Glacier Stable"), ("beta", "Glacier Pre-release")):
            with self.subTest(channel=channel), patch.dict(main.__globals__) as namespace:
                namespace["request"] = Mock(return_value={"osUpdateChannel": channel})
                with patch("builtins.print") as output:
                    self.assertEqual(main(["--channel", "-c"]), 0)
                    self.assertEqual(main(["--channel", "-l"]), 0)
                self.assertEqual([call.args for call in output.call_args_list], [(branch,), ("Glacier Stable\nGlacier Pre-release",)])

    def test_reselecting_stable_does_not_start_a_transaction(self):
        with patch.dict(main.__globals__) as namespace:
            namespace["request"] = Mock(return_value={"osUpdateChannel": "stable"})
            self.assertEqual(main(["--channel", "Glacier Stable"]), 0)
            namespace["request"].assert_called_once_with("status")

    def test_check_reports_user_flatpak_updates_without_an_os_update(self):
        status = {"status": {"stage": "idle"}, "pending": False}
        with patch.dict(main.__globals__) as namespace, patch("builtins.print") as output:
            namespace["request"] = Mock(return_value=status)
            namespace["has_updates"] = Mock(side_effect=[False, True])
            self.assertEqual(main(["check"]), 0)
        output.assert_called_once_with("Flatpak updates available")

    def test_flatpak_only_install_finishes_without_a_pending_generation(self):
        status = {"status": {"stage": "idle"}, "pending": False}
        with patch.dict(main.__globals__) as namespace, patch("builtins.print") as output:
            namespace["request"] = Mock(side_effect=[{"accepted": True}, status])
            update = namespace["update_flatpaks"] = Mock()
            self.assertEqual(main([]), 0)
        update.assert_called_once_with("--user", output=sys.stderr)
        output.assert_called_once_with("100%", flush=True)
