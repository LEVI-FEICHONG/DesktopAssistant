"""Local, manual ES8311 audio console for the Waveshare P4 dev kit."""
import argparse
import contextlib
import http.server
from importlib import metadata
import json
import re
import secrets
import threading
from time import monotonic
import webbrowser

import serial
from serial.tools.list_ports import comports
from speaker import ROOT, d, verify

ACTIVE = ("ready", "recording", "playing")
PORT = 8766
HANDSHAKE = (("READY", 1), ("ID", 0x8311), ("VOLUME", -18), ("PGA", 24), ("WEB", 2))


def ports():
    return sorted([p.device.upper() for p in comports()
                   if p.vid is not None and re.fullmatch(r"COM[0-9]+", p.device, re.I)])


class Desk:
    def __init__(self):
        self.lock = threading.RLock()
        self.finish = threading.Event()
        self.worker = self.command = self.gain = None
        self.seen = self.used = monotonic()
        self.info = dict(mode="recovery" if d.pending_file().exists() else "idle",
                         ports=[], port="", detail="", error="", volume=64, length=0,
                         position=0, levels=[], pending="", remaining=600, pga_db=None)

    def update(self, **kw):
        with self.lock:
            self.info.update(kw)

    def state(self):
        with self.lock:
            self.seen = monotonic()
            return dict(self.info, levels=self.info["levels"][:],
                        remaining=max(0, 600-int(self.seen-self.used)))

    def action(self, body):
        op = body.get("op")
        with self.lock:
            st = self.info
            mode = st["mode"]
            if op in ("refresh", "connect", "restore"):
                d.require(self.worker is None and mode not in ACTIVE, "请先结束当前调试。")
                st["ports"] = ports()
                recovery = d.pending_file().exists()
                if op == "refresh":
                    if recovery:
                        self.update(mode="recovery")
                    return
                port = body.get("port")
                d.require(body.get("confirmed") is True, "请确认临时写入或恢复操作。")
                d.require(port in st["ports"], "请选择已连接的 USB 串口。")
                d.require(recovery == (op == "restore"), "恢复状态已变化，请刷新页面。")
                self.finish.clear()
                self.command = self.gain = None
                self.seen = self.used = monotonic()
                self.update(port=port, mode="working", pending="", error="", levels=[], position=0, pga_db=None,
                            length=0, volume=64, detail="正在核对固件、主板与原程序，请保持供电。")
                self.worker = threading.Thread(target=self.run, args=(port, recovery), daemon=False)
                self.worker.start()
                return
            d.require(mode in ACTIVE and not self.finish.is_set(), "主板尚未就绪。")
            self.used = monotonic()
            if op == "finish":
                self.finish.set()
                self.update(mode="restoring", pending="", detail="正在关闭音频并清空录音，请保持连接。")
                return
            if op == "volume":
                value = body.get("value")
                d.require(type(value) is int and 0 <= value <= 100, "音量范围为 0–100。")
                d.require(mode != "recording" and not st["pending"], "请稍后调节音量。")
                self.gain = bytes([128 + value])
                return
            d.require(not st["pending"], "请等待上一个操作完成。")
            if op == "stop":
                d.require(mode in ("playing", "recording"), "没有运行中的录音或回放。")
            else:
                d.require(mode == "ready" and op in ("record", "clear", "play"), "请先停止当前操作。")
                d.require(op == "record" or st["length"] > 0, "请先录一段声音。")
            self.command = {"record": b"r", "play": b"p", "stop": b"s", "clear": b"c"}[op]
            self.update(pending=op)

    def pop(self):
        with self.lock:
            if self.gain is not None:
                out, self.gain = self.gain, None
            else:
                out, self.command = self.command, None
            return out

    def event(self, name, value):
        with self.lock:
            st = self.info
            if name == "VOL":
                d.require(0 <= value <= 100, "主板音量回执无效。")
                self.update(volume=value)
            elif name in ("PLAY", "REC"):
                d.require(0 <= value <= 8000, "录放时长无效。")
                if not value:
                    if name == "REC":
                        self.update(length=0, levels=[])
                    self.update(mode="recording" if name == "REC" else "playing", pending="")
                self.update(position=value)
            elif name == "METER" and st["mode"] == "recording":
                if len(st["levels"]) < 80 and 0 <= value <= 32768:
                    st["levels"].append(value)
            elif name == "MIC_OFF":
                d.require(0 < value <= 128000 and value % 160 == 0, "麦克风采样回执无效。")
                self.update(length=value // 16)
            elif name == "IDLE":
                expected = 0 if st["pending"] == "clear" else st["length"]
                d.require(value == expected, "录音长度与主板回执不一致。")
                self.update(mode="ready", pending="", position=0, length=value)
                if not value:
                    self.update(levels=[])
            elif name != "PONG":
                raise d.Stop(f"主板在 {st['mode']} 阶段返回了未预期的状态 {name} {value}。")

    def check_browser(self):
        d.require(not self.finish.is_set() and monotonic()-self.seen < 45,
                  "网页已离线，已取消写入。")
        self.update(detail="备份校验通过，正在临时写入 P4 音频程序。")

    def run_device(self, link):
        link.timeout = 0.04
        online = False
        step = 0
        self.update(mode="working", detail="正在初始化音频芯片、麦克风和喇叭，请稍候。")
        deadline, next_ping = monotonic() + 15, 0
        quitting = False
        partial = b""
        while monotonic() < deadline:
            now = monotonic()
            if online and not quitting:
                if self.finish.is_set() or now-self.seen > 45 or now-self.used > 600:
                    self.update(mode="restoring", detail="正在关闭麦克风、功放并清空录音。")
                    quitting = True
                    link.write(b"q")
                    deadline = now + 4
                else:
                    command = self.pop()
                    if command:
                        link.write(command)
                    if now >= next_ping:
                        link.write(b".")
                        next_ping = now + 1
            elif step == 0 and now >= next_ping:
                link.write(b"\nSPK?\n")
                next_ping = now + 1
            partial = (partial + link.read_until(b"\n", 240))[-240:]
            if not partial.endswith(b"\n"):
                continue
            match = re.search(rb"#SPK ([A-Z_]+) (-?\d{1,10})\r?\n\Z", partial)
            partial = b""
            if not match:
                continue
            name, value = match[1].decode("ascii"), int(match[2])
            if name == "ERROR":
                raise d.Stop(f"音频硬件返回错误码 {value}。")
            if not online:
                expected, setting = HANDSHAKE[step]
                d.require((name, value) == (expected, setting),
                          f"音频初始化未通过，期望 {expected} {setting}，收到 {name} {value}。请重新构建音频固件。")
                step += 1
                if name == "READY":
                    link.write(b"SPK WEB\n")
                if step == len(HANDSHAKE):
                    self.used = monotonic()
                    self.update(mode="ready", pga_db=24, detail="录放音初始化完成，点击开始录音。")
                    online = True
                    deadline = monotonic() + 6
            elif quitting:
                if (name, value) == ("BYE", 1):
                    return
            else:
                self.event(name, value)
                deadline = monotonic() + 6
        raise d.Stop("主板没有按时响应，已停止调试。")

    def run(self, port, recovery):
        record = {}
        previous = d.note
        d.note = lambda line: self.update(detail=line)
        try:
            with d.exclusive():
                if recovery:
                    self.update(mode="restoring", detail="正在核对主板和原应用备份。")
                    d.restore(port)
                else:
                    with d.temporary_app(port, record, verify(), before_write=self.check_browser):
                        try:
                            with d.serial_link(port) as link:
                                self.run_device(link)
                        finally:
                            self.update(mode="restoring", detail="正在恢复原程序并校验，请勿断电。")
                self.update(mode="done", detail="原程序已恢复，应用分区和打卡状态校验通过。")
        except Exception as error:
            reason = str(error) if isinstance(error, d.Stop) else (
                "未找到音频固件，请用 Start.cmd 重新构建。" if isinstance(error, FileNotFoundError)
                else f"操作失败（{type(error).__name__}），请检查串口占用、数据线和本机环境。")
            pending = d.pending_file().exists()
            self.update(mode="recovery" if pending else "idle", error=reason,
                        detail="原程序已恢复并通过校验。" if record.get("restore") == "VERIFIED" else "")
        finally:
            d.note = previous
            with self.lock:
                self.update(pending="", levels=[], length=0, position=0, volume=64, pga_db=None)
                self.worker = None


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, data, html=False):
        raw = data if html else json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", ("text/html" if html else "application/json") + "; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "microphone=(), camera=()")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; connect-src 'self'; frame-ancestors 'none'; "
                         "base-uri 'none'; style-src 'unsafe-inline'; img-src data:; "
                         f"script-src 'nonce-{self.server.key}'")
        self.end_headers()
        with contextlib.suppress(ConnectionError):
            self.wfile.write(raw)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.reply(403, {})
        if self.path == "/":
            page = (ROOT / "audio.html").read_bytes().replace(b"__SESSION__", self.server.key.encode())
            return self.reply(200, page, True)
        if self.path == "/state" and self.headers.get("X-Desk") == self.server.key:
            return self.reply(200, self.server.desk.state())
        self.reply(404, {})

    def do_POST(self):
        if (self.path != "/action" or self.headers.get("Host") != self.server.host or
                self.headers.get("Origin") != "http://" + self.server.host or
                self.headers.get("X-Desk") != self.server.key):
            return self.reply(403, {})
        try:
            n = int(self.headers.get("Content-Length", 0))
            if not 0 < n <= 512 or self.headers.get_content_type() != "application/json":
                raise ValueError()
            body = json.loads(self.rfile.read(n))
            if not isinstance(body, dict):
                raise ValueError()
            self.server.desk.action(body)
            self.reply(200, self.server.desk.state())
        except d.Stop as error:
            self.reply(409, {"error": str(error)})
        except (TypeError, ValueError):
            self.reply(400, {"error": "操作参数无效。"})


def server(port, desk):
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    httpd.host = f"127.0.0.1:{httpd.server_port}"
    httpd.key = secrets.token_hex(24)
    httpd.desk = desk
    return httpd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    d.SERIAL = serial
    d.TOOL = int(metadata.version("esptool").split(".")[0])
    d.require(d.TOOL in (4, 5), "请使用 ESP-IDF 5.5.7 环境。")
    desk = Desk()
    desk.action({"op": "refresh"})
    with server(PORT, desk) as httpd:
        url = "http://" + httpd.host + "/"
        print("本机音频调试台", url, flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            desk.finish.set()
            worker = desk.worker
            if worker:
                worker.join()


if __name__ == "__main__":
    main()
