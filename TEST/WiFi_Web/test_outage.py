"""Feed synthetic radio events into C2. No serial port, credentials or network needed."""
import contextlib
import io
import json
import unittest
from unittest.mock import patch

import outage as o

READY = ["BOOT 1", "INIT 1", "APS 4", "WATCH_READY 1"]
ARMED = READY + ["IP 1", "ARMED 1"]
LOST = ARMED + ["OUTAGE 200", "ATTEMPT 1", "REASON 201", "ATTEMPT 2"]
REJOIN = LOST + ["LOSS_MS 12820", "IP 2"]
OK = ["DNS 1", "TCP 1", "DONE 1"]


class Link:
    def __init__(self, steps):
        self.steps = iter(steps)
        self.commands = []

    def write(self, data):
        self.commands.append(bytes(data))

    def flush(self):
        pass

    def read_until(self, end, size):
        return b"#WF " + next(self.steps).encode() + b"\r\n"


class Outage(unittest.TestCase):
    def setUp(self):
        self.record = {}
        self.log = io.StringIO()
        self.params = o.d.pack(dict(ssid="Lab-TEST", password="exampleAAAA"))
        self.original = bytes(self.params)

    def simulate(self, events, marked=False):
        link = Link(events)
        self.link = link
        with contextlib.redirect_stdout(self.log):
            o.watch(link, self.params, self.record, lambda _: None, lambda: marked)
        self.assertNotIn(self.original.decode().strip(), json.dumps(self.record) + self.log.getvalue())
        self.assertNotIn("exampleAAAA", json.dumps(self.record) + self.log.getvalue())

    def test_recovery(self):
        self.simulate(REJOIN + OK, True)
        self.assertEqual(self.record["loss_to_ip_ms"], 12820)
        self.assertEqual(self.record["retry_reasons"], [201])
        self.assertEqual(self.record["attempts"], 2)
        self.assertIn("open_mark_to_ip_ms", self.record)
        self.assertIn("close_mark_to_loss_ms", self.record)
        self.assertLessEqual(self.record["close_mark_ms"], self.record["open_mark_ms"])
        self.assertTrue(self.record["tcp443"])
        self.assertEqual(self.record["result"], "REJOINED")
        self.assertFalse(any(self.params))
        self.assertEqual(self.link.commands, [b"!\n", self.original])

    def test_dns_failure_keeps_rejoin(self):
        self.simulate(REJOIN + ["DNS 0", "DONE 1"])
        self.assertFalse(self.record["dns"])
        self.assertIsNone(self.record["tcp443"])
        self.assertNotIn("open_mark_to_ip_ms", self.record)
        self.assertEqual(self.record["result"], "REJOINED")

    def test_tcp_failure_separate(self):
        self.simulate(REJOIN + ["DNS 1", "TCP 0", "DONE 1"])
        self.assertTrue(self.record["dns"])
        self.assertFalse(self.record["tcp443"])

    def test_no_disconnect(self):
        with self.assertRaisesRegex(o.d.Stop, "掉线"):
            self.simulate(ARMED + ["NO_OUTAGE 1"])

    def test_old_mode_no_credentials(self):
        with self.assertRaises(o.d.Stop):
            self.simulate(["INIT 1", "APS 2", "READY 1"])
        self.assertEqual(self.link.commands, [b"!\n"])

    def test_fragmented_status_and_boot_noise(self):
        link = Link([])
        parts = [b"boot status\r#WF INIT 1\r\n", b"#WF AP", b"S 8\r\n",
                 b"#WF WATCH_RE", b"ADY 1\r\n"] + [
                     f"#WF {line}\r\n".encode() for line in REJOIN[len(READY):] + OK]
        link.read_until = lambda *args: parts.pop(0)
        with contextlib.redirect_stdout(self.log):
            o.watch(link, self.params, self.record, lambda _: None, lambda: False)
        self.assertEqual(self.record["scan_count"], 8)
        self.assertEqual(self.record["result"], "REJOINED")

    def test_optional_scan_count(self):
        self.simulate([e for e in REJOIN + OK if not e.startswith("APS ")])
        self.assertIsNone(self.record["scan_count"])
        self.assertEqual(self.record["result"], "REJOINED")

    def test_no_init_no_credentials(self):
        with self.assertRaises(o.d.Stop):
            self.simulate(["WATCH_READY 1"])
        self.assertEqual(self.link.commands, [b"!\n"])

    def test_short_loss_is_unconfirmed(self):
        self.simulate(ARMED + ["OUTAGE 200", "ATTEMPT 1", "LOSS_MS 10", "IP 2"] + OK)
        self.assertEqual(self.record["result"], "SHORT_LOSS")

    def test_reset_during_recovery(self):
        with self.assertRaises(o.d.Stop):
            self.simulate(LOST + ["BOOT 1"])
        self.assertTrue(self.record["reset_seen"])

    def test_cannot_skip_events(self):
        for code in ("IP 2", "DROP 1", "ATTEMPT 5", "DONE 1", "NO_LINK 2"):
            with self.subTest(code=code), self.assertRaises(o.d.Stop):
                self.simulate(LOST + [code])

    def test_timeout(self):
        with patch.object(o.time, "monotonic", side_effect=[0, 80]):
            with self.assertRaisesRegex(o.d.Stop, "超时"):
                self.simulate([])


if __name__ == "__main__":
    unittest.main(verbosity=2)
