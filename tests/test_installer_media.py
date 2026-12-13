"""Installer safety checks. These tests never open a block device."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "installer"), str(ROOT / "schema")]
import install


def device(**fields):
    return dict({"type": "disk", "path": "/dev/vda", "model": "Test",
                 "size": 32 * 1024**3, "serial": "virtual", "wwn": "", "rm": False,
                 "ro": False, "maj:min": "9999:42", "mountpoints": [None]}, **fields)


class Protection(unittest.TestCase):
    def test_iso_on_removable_disk_is_never_eligible_even_when_unmounted(self):
        media = install.describe(device(rm=True, tran="usb", children=[
            device(type="part", path="/dev/vda1", fstype="iso9660", partn=1)]))
        self.assertTrue(media["media"])
        with patch.object(install, "inventory", return_value=[media]):
            self.assertEqual(install.disks(), {})

    def test_reject_mounted_mapped_and_unidentifiable_media(self):
        for row in [device(ro=True), device(size=1024), device(serial=None),
                    device(mountpoints=["/iso"]), device(type="rom"),
                    device(children=[device(type="crypt")]),
                    device(children=[device(type="part", mountpoints=["/data"])])]:
            with self.subTest(row=row):
                self.assertTrue(install.describe(row)["protectedMedia"])

    def test_snapshot_tracks_actual_partitions_without_guessing_an_os(self):
        row = device(children=[device(type="part", path="/dev/vda2", partn=2,
                                     fstype="ntfs", partuuid="test", label="Games")])
        shown = install.describe(row)
        self.assertFalse(shown["protectedMedia"])
        self.assertEqual(shown["parts"][0]["name"], "Games")
        self.assertEqual(shown["parts"][0]["format"], "NTFS")
        self.assertNotIn("Windows", shown["system"])
        row["children"][0]["partuuid"] = "changed"
        self.assertNotEqual(shown["identity"], install.describe(row)["identity"])

    @patch("install.os.geteuid", return_value=0)
    @patch("install.Path.glob", return_value=[])
    @patch("install.Path.is_dir", return_value=True)
    @patch("install.write_system")
    def test_confirmation_and_replaced_disk_rejected_before_any_writes(self, write, *unused):
        expected = install.describe(device())["identity"]
        request = {"disk": expected, "confirm": "ERASE vdb"}
        with self.assertRaisesRegex(ValueError, "confirmation"):
            install.install(request)
        request["confirm"] = "ERASE vda"
        actual = dict(expected, serial="replacement")
        with patch("install.disks", return_value={"/dev/vda": actual}):
            with self.assertRaisesRegex(ValueError, "changed"):
                install.install(request)
        write.assert_not_called()
