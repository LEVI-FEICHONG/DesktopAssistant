"""Offline checks for 10-minute station and codec sampling."""
import contextlib
import io
import unittest
from unittest.mock import patch

import soak as s


def frames():
    lines = ["#WF BOOT 1", "#WF INIT 1", "#WF APS 4", "#WF SOAK_READY 1",
             "#WF SOAK_READY 1", "#WF IP 1"]
    for i in range(21):
        probes = "1 1" if i % 2 == 0 else "-1 -1"
        lines.append(f"#MON {i} {30000*i} 1 -49 381000 262144 340000 {probes} 0 33553")
    return lines + ["#WF SOAK_DONE 0"]


class TestSoak(unittest.TestCase):
    def test_codec_only_without_join(self):
        for code, result in [(33553, "PASS"), (-1, "CHECK")]:
            with self.subTest(code=code), contextlib.redirect_stdout(io.StringIO()):
                with patch("soak.d.serial_link") as link:
                    link.read_until.return_value = f"#WF CODEC {code}\r\n".encode()
                    s.codec_only(link, bytearray(), self.record, lambda _: None)
                    link.write.assert_called_once_with(b"%\n")
                    self.assertEqual(self.record["result"], result)

    def setUp(self):
        self.record = {}
        self.writes = []
        self.data = s.d.pack({"ssid": "test", "password": "testonly1"})

    def run_trace(self, steps):
        chunks = iter(x.encode() + b"\r\n" for x in steps)
        link = type("MockLink", (), {})()
        link.read_until = lambda *args: next(chunks)
        link.write = lambda data: self.writes.append(bytes(data))
        link.flush = lambda: None
        with contextlib.redirect_stdout(io.StringIO()):
            s.monitor(link, self.data, self.record, lambda _: None)

    def test_all_samples(self):
        self.run_trace(frames())
        self.assertEqual(self.record["result"], "STABLE")
        self.assertEqual(self.record["audio_id"], "PASS")
        self.assertEqual(self.record["tcp_success"], 11)
        self.assertEqual(self.record["codec_matches"], 21)
        self.assertEqual(len(self.writes), 2)
        self.assertFalse(any(self.data))

    def test_missing_measurement(self):
        trace = frames()
        trace.pop(-2)
        self.run_trace(trace)
        self.assertEqual(self.record["coverage"], "INCOMPLETE")
        self.assertEqual(self.record["result"], "CHECK")

    def test_dropout_between_samples(self):
        trace = frames()
        trace[-1:] = ["#WF LINK_LOST 200", "#WF SOAK_DONE 1"]
        self.run_trace(trace)
        self.assertEqual(self.record["result"], "CHECK")
        self.assertEqual(self.record["audio_id"], "PASS")

    def test_codec_failure_independent(self):
        trace = frames()
        trace[6] = trace[6].replace("33553", "-1")
        self.run_trace(trace)
        self.assertEqual(self.record["audio_id"], "CHECK")
        self.assertEqual(self.record["result"], "STABLE")

    def test_external_failure(self):
        trace = frames()
        trace[6] = trace[6].replace(" 1 1 0 ", " 1 0 0 ")
        self.run_trace(trace)
        self.assertEqual(self.record["tcp_success"], 10)
        self.assertEqual(self.record["result"], "CHECK")

    def test_reboot(self):
        with self.assertRaises(s.d.Stop):
            self.run_trace(frames()[:8] + ["#WF BOOT 1"])
        self.assertTrue(self.record["reset_seen"])

    def test_identification_before_hotspot_appears(self):
        trace = frames()
        trace.insert(2, "#WF CODEC 33553")
        trace[6:6] = ["#WF REASON 201"] * 4
        self.run_trace(trace)
        self.assertEqual(self.record["initial_codec"], 0x8311)
        self.assertEqual(self.record["initial_failures"], [201] * 4)
        self.assertEqual(self.record["result"], "STABLE")
        self.assertEqual(len(self.writes), 2)

    def test_absent_hotspot_keeps_initial_id(self):
        trace = frames()[:5]
        trace.insert(2, "#WF CODEC 33553")
        with self.assertRaisesRegex(s.d.Stop, "指定热点"):
            self.run_trace(trace + ["#WF REASON 201", "#WF SOAK_NO_LINK 1"])
        self.assertEqual(self.record["initial_codec"], 0x8311)
        self.assertEqual(self.record["samples"], [])

    def test_duplicate(self):
        with self.assertRaises(s.d.Stop):
            self.run_trace(frames()[:7] + frames()[6:])

    def test_wrong_mode(self):
        with self.assertRaises(s.d.Stop):
            self.run_trace(["#WF INIT 1", "#WF WATCH_READY 1"])
        self.assertEqual(self.writes, [b"~\n"])

    def test_deadline(self):
        with patch.object(s.time, "monotonic", side_effect=[0, 80]), self.assertRaises(s.d.Stop):
            self.run_trace([])


if __name__ == "__main__":
    unittest.main(verbosity=2)
