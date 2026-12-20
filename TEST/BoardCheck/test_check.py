"""Offline only. Run after build.ps1. The test flash and serial port are in memory."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import check as c

BOARD = dict(rev=302, cores=2, reset=1, flash=16 << 20, configured=16 << 20,
             flash_err=0, header_err=0, psram_init=1, psram=32 << 20,
             psram_free=31 << 20, psram_largest=30 << 20, internal_free=300000,
             internal_largest=250000, sample=1536000, test="OK")
IDENTITY = "ESP32-P4 (revision v3.2)\nMAC: 00:00:00:00:00:01\n"


class Link:
    def __init__(self):
        self.writes = []
        self.lines = [b"#BOOT {}\r\n", b"#C1 " + json.dumps(BOARD).encode() + b"\r\n"]
        self.lines.extend(b"#H02 " + color.encode() + b"\r\n" for color in c.COLORS)

    def write(self, message):
        self.writes.append(message)

    def read_until(self, delimiter, length):
        return self.lines.pop(0)


class Checks(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        base = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.marker = base / "restore.json"
        self.link = Link()
        self.record = {}
        self.original = b"O" * c.d.SIZE
        self.flash = self.original
        self.events = []
        self.fail_restore = False
        self.table = (c.ROOT / "build/partition_table/partition-table.bin").read_bytes().ljust(4096, b"\xff")
        stack.enter_context(patch.multiple(c.d, BASE=base, LEGACY=base / "old", PENDING=self.marker,
                                           esptool=self.tool, hello=lambda _: [1, 2],
                                           serial_link=lambda _: contextlib.nullcontext(self.link),
                                           validate_image=self.original_stub))

    def original_stub(self, data, name):
        self.assertEqual(name, b"DeskP4")
        self.assertEqual(data, self.original)

    def tool(self, port, action, address, *args):
        path = Path(args[-1])
        if action == "read_flash":
            if address == "0x8000":
                path.write_bytes(self.table)
            else:
                self.assertEqual(address, "0x10000")
                path.write_bytes(self.flash)
        elif action == "verify_flash":
            self.assertEqual(address, "0x10000")
            self.assertEqual(self.flash, path.read_bytes())
        elif action == "write_flash":
            self.assertEqual(address, "0x10000")
            self.assertTrue(self.marker.exists())
            info = json.loads(self.marker.read_text())
            self.assertEqual(c.d.saved_image(info).read_bytes(), self.original)
            self.events.append(path.name)
            if self.fail_restore and path.name == "DeskP4.bin":
                raise c.d.Stop("disconnected")
            self.flash = path.read_bytes().ljust(c.d.SIZE, b"\xff")
        else:
            self.fail(action)
        return IDENTITY

    def test_board_only_restores_without_panel(self):
        c.temporary("FAKE", False, self.record)
        self.assertEqual(self.link.writes, [b"\nC1\n"])
        self.assertEqual(self.events, ["DeskHW.bin", "DeskP4.bin"])
        self.assertFalse(self.marker.exists())
        self.assertEqual(self.flash, self.original)
        self.assertEqual(self.record["restore"], "VERIFIED")

    def test_display_needs_visual_confirmation(self):
        c.temporary("FAKE", True, self.record)
        self.assertEqual(self.link.writes, [b"\nC1\n", b"H02\n"])
        self.assertEqual(self.record["h02"], "TX_DONE_NEEDS_VISUAL_CHECK")

    def test_three_rounds_in_one_flash_session(self):
        self.link.lines.extend(self.link.lines[2:] * 2)
        c.temporary("FAKE", True, self.record, rounds=3)
        self.assertEqual(self.link.writes, [b"\nC1\n"] + [b"H02\n"] * 3)
        self.assertEqual(self.events, ["DeskHW.bin", "DeskP4.bin"])
        self.assertEqual(self.record["rounds_completed"], 3)
        self.assertEqual(self.record["restore"], "VERIFIED")

    def test_second_round_error_still_restores(self):
        self.link.lines.append(b"#H02 SPI_ERROR\n")
        with self.assertRaises(c.d.Stop):
            c.temporary("FAKE", True, self.record, rounds=3)
        self.assertEqual(self.record["rounds_completed"], 1)
        self.assertEqual(self.record["h02"], "INCOMPLETE")
        self.assertEqual(self.record["restore"], "VERIFIED")
        self.assertEqual(self.flash, self.original)

    def test_incomplete_or_failed_reports(self):
        for key, bad in (("rev", 301), ("reset", 9), ("flash", 4 << 20),
                         ("configured", 4 << 20), ("flash_err", 1), ("psram_init", 0),
                         ("psram", 0), ("psram_largest", 1000), ("sample", 0),
                         ("test", "MISMATCH"), ("test", "NO_BLOCK"), ("cores", True)):
            with self.subTest(key=key), self.assertRaises(c.d.Stop):
                c.validate({**BOARD, key: bad})
        with self.assertRaises(c.d.Stop):
            c.validate({})

    def test_psram_error_blocks_h02_and_restores(self):
        self.link.lines[1] = self.link.lines[1].replace(b'"OK"', b'"MISMATCH"')
        with self.assertRaises(c.d.Stop):
            c.temporary("FAKE", True, self.record)
        self.assertNotIn(b"H02\n", self.link.writes)
        self.assertEqual(self.flash, self.original)
        self.assertFalse(self.marker.exists())

    def test_out_of_order_or_reset_during_colors(self):
        for message in (b"#H02 BLUE\n", b"#H02 SPI_ERROR\n", b"#BOOT {}\n"):
            link = Link()
            link.lines = [b"#H02 RED\n", message]
            with self.assertRaises(c.d.Stop):
                c.colors(link)

    def test_timeout_restores(self):
        with patch.object(c.time, "monotonic", side_effect=[0, 16]):
            with self.assertRaisesRegex(c.d.Stop, "C1"):
                c.temporary("FAKE", False, self.record)
        self.assertEqual(self.flash, self.original)
        self.assertFalse(self.marker.exists())

    def test_disconnected_recovery_must_precede_new_test(self):
        self.fail_restore = True
        with self.assertRaisesRegex(c.d.Stop, "disconnected"):
            c.temporary("FAKE", False, self.record)
        self.assertTrue(self.marker.exists())
        self.assertEqual(self.record["restore"], "UNCONFIRMED")
        with self.assertRaisesRegex(c.d.Stop, "待恢复"):
            c.temporary("FAKE", False, self.record)
        self.fail_restore = False
        c.d.restore("FAKE")
        self.assertFalse(self.marker.exists())
        self.assertEqual(self.flash, self.original)

    def test_wrong_board_before_write(self):
        with patch.object(c.d, "guard", side_effect=c.d.Stop("wrong board")):
            with self.assertRaisesRegex(c.d.Stop, "wrong board"):
                c.temporary("FAKE", True, self.record)
        self.assertEqual(self.events, [])
        self.assertFalse(self.marker.exists())

    def test_damaged_partition_never_writes(self):
        self.table = bytes(4096)
        with self.assertRaises(c.d.Stop):
            c.temporary("FAKE", False, self.record)
        self.assertEqual(self.events, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
