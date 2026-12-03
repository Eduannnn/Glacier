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
    def test_check_reports_user_flatpak_updates_without_an_os_update(self):
        status = {"status": {"stage": "idle"}, "pending": False}
        with patch.dict(main.__globals__) as namespace, patch("builtins.print") as output:
            namespace["request"] = Mock(side_effect=[{"accepted": True}, status])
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
