"""Tests for the manual, browser-driven controller. No physical port."""
import contextlib
import unittest
from unittest.mock import Mock, patch
import threading
import urllib.error
import urllib.request

import audio_web as web


INIT = [b"#SPK READY 1\n", b"#SPK ID 33553\n", b"#SPK VOLUME -18\n",
        b"#SPK PGA 24\n", b"#SPK WEB 2\n"]


class ManualTest(unittest.TestCase):
    def setUp(self):
        self.desk = web.Desk()
        self.desk.update(mode="ready")
        self.act = self.desk.action
        self.event = self.desk.event

    def test_manual_take_no_automatic_playback(self):
        with self.assertRaises(web.d.Stop):
            self.act({"op": "play"})
        self.act({"op": "record"})
        self.assertEqual(self.desk.pop(), b"r")
        self.event("REC", 0)
        self.event("METER", 225)
        self.event("REC", 100)
        self.act({"op": "stop"})
        self.assertEqual(self.desk.pop(), b"s")
        self.event("MIC_OFF", 1760)
        self.event("IDLE", 110)
        self.assertIsNone(self.desk.pop())
        self.assertEqual(self.desk.state()["length"], 110)
        for _ in range(2):
            self.act({"op": "play"})
            self.assertEqual(self.desk.pop(), b"p")
            self.event("PLAY", 0)
            self.event("IDLE", 110)
        self.act({"op": "clear"})
        self.assertEqual(self.desk.pop(), b"c")
        self.event("IDLE", 0)
        self.assertEqual(self.desk.state()["levels"], [])
        self.assertEqual(self.desk.state()["length"], 0)

    def test_live_volume_and_mute(self):
        self.desk.update(mode="playing")
        for v in [-1, 101, True, "12", 14.5]:
            with self.assertRaises(web.d.Stop):
                self.act({"op": "volume", "value": v})
        for v in [0, 64, 88, 100]:
            self.act({"op": "volume", "value": v})
            self.assertEqual(self.desk.pop(), bytes([128 + v]))
            self.event("VOL", v)
            self.assertEqual(self.desk.state()["volume"], v)

    def test_double_record_and_record_during_playback_rejected(self):
        self.act({"op": "record"})
        with self.assertRaises(web.d.Stop):
            self.act({"op": "record"})
        self.assertEqual(self.desk.pop(), b"r")
        self.event("REC", 0)
        with self.assertRaises(web.d.Stop):
            self.act({"op": "play"})
        self.event("MIC_OFF", 128000)
        self.event("IDLE", 8000)
        self.act({"op": "play"})
        self.desk.pop()
        self.event("PLAY", 0)
        with self.assertRaises(web.d.Stop):
            self.act({"op": "record"})

    def test_refuse_record_without_online_board(self):
        for mode in ("idle", "working", "restoring", "recovery", "done"):
            self.desk.update(mode=mode)
            with self.assertRaises(web.d.Stop):
                self.act({"op": "record"})

    def test_firmware_handshake_is_silent_and_finish_wipes(self):
        link = Mock()
        replies = iter(INIT + [b"#SPK BYE 1\n"])
        def recv(*args):
            line = next(replies)
            if line.startswith(b"#SPK WEB"):
                self.desk.finish.set()
            return line
        link.read_until.side_effect = recv
        self.desk.run_device(link)
        writes = [c.args[0] for c in link.write.call_args_list]
        self.assertIn(b"SPK WEB\n", writes)
        self.assertNotIn(b"r", writes)
        self.assertEqual(writes[-1], b"q")

    def test_web_ready_requires_mic_initialization(self):
        for unexpected in [b"WEB 1", b"WEB 2", b"PGA 18", b"REC 0"]:
            with self.subTest(unexpected=unexpected):
                self.desk.update(mode="working")
                link = Mock()
                link.read_until.side_effect = INIT[:3] + [b"#SPK " + unexpected + b"\n"]
                with self.assertRaises(web.d.Stop):
                    self.desk.run_device(link)
                self.assertEqual(self.desk.state()["mode"], "working")
                self.assertNotIn(b"r", [call.args[0] for call in link.write.call_args_list])

    def test_first_record_and_rerecord_need_no_setup(self):
        self.desk.update(mode="working")
        link = Mock()
        def sequence():
            for line in INIT:
                self.assertEqual(self.desk.state()["mode"], "working")
                yield line
            self.assertEqual(self.desk.state()["pga_db"], 24)
            for _ in range(2):
                self.assertEqual(self.desk.state()["mode"], "ready")
                self.act({"op":"record"})
                yield b"#SPK PONG 1\n"
                self.assertEqual(link.write.call_args.args[0], b"r")
                yield b"#SPK REC 0\n"
                self.assertEqual(self.desk.state()["mode"], "recording")
                yield b"#SPK METER 230\n"
                yield b"#SPK REC 100\n"
                self.act({"op":"stop"})
                yield b"#SPK PONG 1\n"
                self.assertEqual(link.write.call_args.args[0], b"s")
                yield b"#SPK MIC_OFF 1760\n"
                yield b"#SPK IDLE 110\n"
                self.assertEqual(self.desk.state()["length"], 110)
            self.act({"op":"finish"})
            yield b"#SPK PONG 1\n"
            yield b"#SPK BYE 1\n"
        link.read_until.side_effect = sequence()
        self.desk.run_device(link)
        self.assertEqual(link.write.call_args.args[0], b"q")

    def test_offline_page_blocks_flash_or_ends_session(self):
        self.desk.seen -= 46
        with self.assertRaises(web.d.Stop):
            self.desk.check_browser()
        link = Mock()
        link.read_until.side_effect = INIT + [b"#SPK BYE 1\n"]
        self.desk.run_device(link)
        self.assertEqual([c.args[0] for c in link.write.call_args_list],
                         [b"\nSPK?\n", b"SPK WEB\n", b"q"])

    def test_bad_board_event_uses_restoration_context(self):
        restored = []
        @contextlib.contextmanager
        def temporary(port, record, image, before_write):
            before_write()
            try:
                yield
            finally:
                restored.append(port)
                record["restore"] = "VERIFIED"

        link = Mock()
        link.read_until.side_effect = [b"#SPK READY 1\n", b"#SPK ERROR 263\n"]
        with patch.object(web.d, "exclusive", contextlib.nullcontext), \
             patch.object(web.d, "temporary_app", temporary), \
             patch.object(web.d, "serial_link", return_value=contextlib.nullcontext(link)), \
             patch.object(web, "verify", return_value=None):
            self.desk.run("COM7", False)
        self.assertEqual(restored, ["COM7"])
        self.assertIn("263", self.desk.state()["error"])
        self.assertNotIn(b"r", [c.args[0] for c in link.write.call_args_list])

    def test_http_origin_and_key_and_confirmation(self):
        server = web.server(0, self.desk)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = "http://" + server.host
            with urllib.request.urlopen(base) as page:
                self.assertIn(server.key.encode(), page.read())
            headers = {"Content-Type": "application/json", "Origin": base, "X-Desk": server.key}
            for change, status in [({"Origin": "http://example.invalid"},403),
                                   ({"X-Desk":"x"},403), ({},409)]:
                req = urllib.request.Request(base + "/action", b'{"op":"connect","port":"COM7"}',
                                            headers={**headers, **change})
                with self.assertRaises(urllib.error.HTTPError) as err:
                    urllib.request.urlopen(req)
                self.assertEqual(err.exception.code, status)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    unittest.main(verbosity=2)
