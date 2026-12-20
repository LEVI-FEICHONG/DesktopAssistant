"""Run after build.ps1 -Revision r31 -FlashSizeMB 16 -Display epd. Only modifies temporary copies."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from verify_build import FILES, verify


class BuildChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.build = Path(tmp.name)
        for name in ("config/sdkconfig.json", "flasher_args.json", *FILES.values()):
            target = self.build / name
            target.parent.mkdir(exist_ok=True)
            shutil.copyfile(ROOT / "build-r31-16mb" / name, target)

    def test_a2(self):
        verify(self.build, "r31", 16)

    def test_cached_profile(self):
        with self.assertRaisesRegex(ValueError, "FLASHSIZE"):
            verify(self.build, "r31", 4)
        with self.assertRaisesRegex(ValueError, "REV_MIN"):
            verify(self.build, "r30", 16)

    def test_write_into_nvs(self):
        path = self.build / "flasher_args.json"
        args = json.loads(path.read_text(encoding="utf-8"))
        args["flash_files"]["0x9000"] = "DeskP4.bin"
        path.write_text(json.dumps(args), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "offsets"):
            verify(self.build, "r31", 16)

    def test_changed_partition_table(self):
        (self.build / FILES["0x8000"]).write_bytes(bytes(3072))
        with self.assertRaisesRegex(ValueError, "partition table"):
            verify(self.build, "r31", 16)

    def test_oversized_app(self):
        (self.build / "DeskP4.bin").write_bytes(bytes(0x100001))
        with self.assertRaisesRegex(ValueError, "outside"):
            verify(self.build, "r31", 16)

    def test_wrong_project_name(self):
        path = self.build / "DeskP4.bin"
        data = bytearray(path.read_bytes())
        data[80:89] = b"DeskWiFi\0"
        path.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "DeskP4 application"):
            verify(self.build, "r31", 16)

    def test_damaged_app(self):
        path = self.build / "DeskP4.bin"
        data = bytearray(path.read_bytes())
        data[-1] ^= 1
        path.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "digest"):
            verify(self.build, "r31", 16)


if __name__ == "__main__":
    unittest.main()
