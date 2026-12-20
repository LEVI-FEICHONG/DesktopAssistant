"""C3 speaker test. Only --temporary writes the P4. Recording needs --mic and Enter."""
import argparse
import datetime
from importlib import metadata
import json
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "WiFi_Web"))
sys.path.insert(0, str(ROOT.parents[1] / "firmware" / "DeskP4" / "tools"))
import device as d

NOTES = [440, 660, 880] * 2
MIC_STEPS = [
    ("PGA", 24), ("QUIET", 2), ("QUIET", 1),
    *(("SPEAK", second) for second in range(6, 0, -1)),
    ("MIC_OFF", 128000), ("QUIET_RMS", range(32769)), ("SPEECH_RMS", range(32769)),
    ("PEAK", range(32769)), ("CLIPS", range(128001)),
    ("QUIET_ACTIVE", range(32769)), ("SPEECH_ACTIVE", range(32769)),
    ("REF", 440), ("REPLAY", 8), ("OUT_RMS", range(8193)), ("OUT_PEAK", range(8193)),
    ("REF", 880), ("CLEARED", 128000),
]


def verify(build=ROOT / "build"):
    from verify_build import verify_image
    path = build / "DeskSpk.bin"
    sha = d.digest(path.read_bytes())
    verify_image(build, "r31", 16, "DeskSpk", "C3", {})
    return path, sha


def wait_for_enter():
    import msvcrt
    # Discard keystrokes made while flashing. Only a fresh Enter starts capture.
    while msvcrt.kbhit():
        msvcrt.getwch()
    print("\n准备好了。请在 90 秒内按回车开始，按 Esc 取消。", flush=True)
    print("按回车后有 3 秒准备时间。录音时先安静 2 秒，再说话 6 秒。", flush=True)
    print("例如，看到「现在请说话」后，从一数到六。", flush=True)
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if msvcrt.kbhit():
            key = msvcrt.getwch()
            if key == "\r":
                for second in (3, 2, 1):
                    print(f"准备中，{second} 秒后开始录音。", flush=True)
                    time.sleep(1)
                return
            if key == "\x1b":
                break
        time.sleep(0.05)
    raise d.Stop("取消或等待超时，未启动录音。")


def play(link, record, *, mic=False):
    steps = [("ID", 0x8311), ("VOLUME", -18)]
    if mic:
        steps += MIC_STEPS
    else:
        steps += [("TONE", hz) for hz in NOTES] + [("TX_DONE", 6)]
        record["sent_hz"] = []
    deadline, retry = time.monotonic() + 18, 0
    started = False
    partial = b""
    while time.monotonic() < deadline:
        if not started and time.monotonic() >= retry:
            link.write(b"\nSPK?\n")
            retry = time.monotonic() + 1
        partial = (partial + link.read_until(b"\n", 240))[-240:]
        if not partial.endswith(b"\n"):
            continue
        match = re.search(rb"#SPK ([A-Z_]+) (-?\d{1,10})\r?\n\Z", partial)
        partial = b""
        if not match:
            continue
        code, value = match[1].decode("ascii"), int(match[2])
        if code == "ERROR":
            record["error_code"] = value
            raise d.Stop(f"音频硬件或传输异常，错误码 {value}。")
        if not started and (code, value) == ("READY", 1):
            if mic:
                wait_for_enter()
                link.write(b"SPK RECORD 8\n")
            else:
                print("即将播放两组三声短音，请留意喇叭。", flush=True)
                link.write(b"SPK PLAY\n")
            started = True
            deadline = time.monotonic() + (25 if mic else 15)
            continue
        expected, limit = steps.pop(0)
        valid = value in limit if isinstance(limit, range) else value == limit
        d.require(started and code == expected and valid, "音频回执顺序或参数异常。")
        if not mic:
            print(code, value, flush=True)
        if code == "ID":
            record["codec"] = value
        elif code == "VOLUME":
            record["dac_db"] = value
        elif code == "TONE":
            record["sent_hz"].append(value)
        elif code == "PGA":
            record["pga_db"] = value
        elif code == "QUIET":
            print(f"[1/3] 正在录音，请保持安静 ... {value}", flush=True)
        elif code == "SPEAK":
            print(f">>> [2/3] 现在请说话！剩余 {value} 秒 <<<", flush=True)
        elif code == "MIC_OFF":
            record["captured_samples"] = value
            print("录音结束，麦克风已关闭。", flush=True)
        elif code in ("QUIET_RMS", "SPEECH_RMS", "PEAK", "CLIPS", "QUIET_ACTIVE",
                      "SPEECH_ACTIVE", "OUT_RMS", "OUT_PEAK"):
            record[code.lower()] = value
        elif code == "REF":
            record.setdefault("reference_hz", []).append(value)
            print("回放开始提示音（低）" if value == 440 else "回放结束提示音（高）", flush=True)
        elif code == "REPLAY":
            print("\n[3/3] 低音量回放，前 2 秒是安静段。", flush=True)
        elif code in ("TX_DONE", "CLEARED"):
            if code == "CLEARED":
                record["cleared_samples"] = value
                print("回放结束，录音缓冲已清空。请保持 USB 连接，等待恢复。", flush=True)
            record["playback"] = "TX_DONE_NEEDS_LISTENING_CHECK"
            return
    raise d.Stop("音频测试超时。")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    task = parser.add_mutually_exclusive_group(required=True)
    task.add_argument("--verify", action="store_true", help="仅校验镜像")
    task.add_argument("--temporary", metavar="COM", help="备份、临时写入、低音量放音并恢复")
    parser.add_argument("--mic", action="store_true", help="按回车后主板录音 8 秒，随后低音量回放一次")
    args = parser.parse_args()
    if args.mic:
        if not args.temporary or sys.platform != "win32" or not sys.stdin.isatty() or not sys.stdout.isatty():
            parser.error("--mic 需要 --temporary 和本机 Windows 交互终端。")
        print("主板麦克风测试。请保持供电，备份结束并提示准备好后再按回车。", flush=True)
    image = verify()
    if args.verify:
        return
    import serial
    from serial.tools.list_ports import comports
    port = args.temporary.upper()
    d.require(port in {p.device.upper() for p in comports()}, "未发现该串口。")
    d.SERIAL = serial
    d.TOOL = int(metadata.version("esptool").split(".")[0])
    d.require(d.TOOL in (4, 5), "请使用 ESP-IDF 5.5.7 的 esptool。")
    folder = ROOT / "reports"
    folder.mkdir(exist_ok=True)
    prefix = "C3_Mic_" if args.mic else "C3_"
    path = folder / datetime.datetime.now().strftime(prefix + "%Y%m%d_%H%M%S_%f.json")
    record = dict(playback="INCOMPLETE", restore="NOT_STARTED", app_bytes=image[0].stat().st_size)
    with d.exclusive():
        try:
            with d.temporary_app(port, record, image):
                with d.serial_link(port) as link:
                    play(link, record, mic=args.mic)
        finally:
            path.write_text(json.dumps(record, indent=2), encoding="utf-8")
            print("本机报告", path)


if __name__ == "__main__":
    try:
        main()
    except (d.Stop, OSError, ValueError, ImportError, KeyError, KeyboardInterrupt) as error:
        print("已停止。", error)
        if d.pending_file().exists():
            print("保留备份并接回原主板，通过 BoardCheck/check.py --restore 对应端口恢复。")
        sys.exit(1)
