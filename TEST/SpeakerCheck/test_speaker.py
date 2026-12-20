"""Offline serial protocol tests. No port or speaker is accessed."""
import contextlib
import io
import unittest
from unittest.mock import Mock, patch

import speaker as s

EVENTS = ["READY 1", "ID 33553", "VOLUME -18", "TONE 440", "TONE 660", "TONE 880",
          "TONE 440", "TONE 660", "TONE 880", "TX_DONE 6"]
MIC_EVENTS = EVENTS[:3] + ["PGA 24", "QUIET 2", "QUIET 1", "SPEAK 6", "SPEAK 5", "SPEAK 4",
                          "SPEAK 3", "SPEAK 2", "SPEAK 1", "MIC_OFF 128000", "QUIET_RMS 23",
                          "SPEECH_RMS 340", "PEAK 4100", "CLIPS 0", "QUIET_ACTIVE 32",
                          "SPEECH_ACTIVE 575", "REF 440", "REPLAY 8", "OUT_RMS 1130",
                          "OUT_PEAK 7510", "REF 880", "CLEARED 128000"]


class SpeakerTest(unittest.TestCase):
    def simulate(self, states, mic=False):
        self.link = Mock()
        self.record = {}
        self.link.read_until.side_effect = [f"#SPK {line}\r\n".encode() for line in states]
        with contextlib.redirect_stdout(io.StringIO()):
            s.play(self.link, self.record, mic=mic)

    def test_complete_requires_listening(self):
        self.simulate(EVENTS)
        self.assertEqual(self.record["sent_hz"], [440, 660, 880] * 2)
        self.assertEqual(self.record["playback"], "TX_DONE_NEEDS_LISTENING_CHECK")
        self.assertEqual([call.args[0] for call in self.link.write.call_args_list],
                         [b"\nSPK?\n", b"SPK PLAY\n"])

    def test_no_command_for_other_device(self):
        with self.assertRaises(s.d.Stop):
            self.simulate(["ID 33553"])
        self.link.write.assert_called_once_with(b"\nSPK?\n")

    def test_no_repeat_for_wrong_parameters_or_reset(self):
        for fault in ("VOLUME -10", "ERROR 263", "READY 1", "TX_DONE 6"):
            with self.subTest(fault=fault), self.assertRaises(s.d.Stop):
                self.simulate(EVENTS[:2] + [fault])
            self.assertEqual(self.link.write.call_count, 2)
            self.assertNotIn("playback", self.record)

    def test_no_early_success(self):
        with self.assertRaises(s.d.Stop):
            self.simulate(EVENTS[:6] + ["TX_DONE 6"])

    def test_timeout(self):
        with patch.object(s.time, "monotonic", side_effect=[0, 20]), self.assertRaises(s.d.Stop):
            self.simulate([])
        self.link.write.assert_not_called()

    @patch.object(s, "wait_for_enter")
    def test_mic_once_with_local_trigger(self, wait):
        self.simulate(MIC_EVENTS, mic=True)
        wait.assert_called_once_with()
        self.assertEqual([call.args[0] for call in self.link.write.call_args_list],
                         [b"\nSPK?\n", b"SPK RECORD 8\n"])
        self.assertEqual(self.record["pga_db"], 24)
        self.assertEqual(self.record["speech_rms"], 340)
        self.assertEqual(self.record["out_rms"], 1130)
        self.assertEqual(self.record["reference_hz"], [440, 880])
        self.assertEqual(self.record["cleared_samples"], 128000)
        self.assertEqual(self.record["playback"], "TX_DONE_NEEDS_LISTENING_CHECK")
        self.assertNotIn("sent_hz", self.record)

    @patch.object(s, "wait_for_enter", side_effect=s.d.Stop("cancelled"))
    def test_cancel_never_starts_mic(self, _):
        with self.assertRaises(s.d.Stop):
            self.simulate(MIC_EVENTS, mic=True)
        self.link.write.assert_called_once_with(b"\nSPK?\n")

    @patch.object(s, "wait_for_enter")
    def test_mic_rejects_missing_shutdown_invalid_metrics_or_missing_clear(self, _):
        for index, fault in [(3, "PGA 30"), (6, "SPEAK 5"), (12, "REPLAY 8"), (13, "QUIET_RMS -1"),
                             (15, "PEAK 32769"), (16, "CLIPS 128001"), (17, "READY 1"),
                             (19, "REF 660"), (22, "OUT_PEAK 8200"), (23, "CLEARED 128000"),
                             (24, "ERROR 263"), (24, "CLEARED 80000")]:
            with self.subTest(fault=fault), self.assertRaises(s.d.Stop):
                self.simulate(MIC_EVENTS[:index] + [fault], mic=True)
            self.assertEqual(self.link.write.call_count, 2)
            self.assertNotIn("playback", self.record)


if __name__ == "__main__":
    unittest.main(verbosity=2)
