"""C2: test a real hotspot outage. Credentials are read only from a local console."""
import argparse
import datetime
import getpass
from importlib import metadata
import json
import os
import re
import sys
import time

import device as d


def credentials():
    d.require(sys.stdin.isatty() and sys.stdout.isatty(), "请在本机交互终端中输入临时热点信息。")
    while True:
        name = input("手机热点名称（SSID）> ")
        password = getpass.getpass("热点密码（输入时不显示，输入后按回车）> ")
        try:
            return d.pack({"ssid": name, "password": password})
        except d.Stop as e:
            print(e)
        finally:
            del name, password


def enter_pressed():
    import msvcrt
    pressed = False
    while msvcrt.kbhit():
        if msvcrt.getwch() == "\r":
            pressed = True
    return pressed


def watch(link, params, record, save, pressed=enter_pressed):
    # Only WATCH_READY can unlock a single JOIN. Never retry with the old active-drop protocol.
    phase = "BOOT"
    start = time.monotonic()
    deadline = start + 70
    retry = 0
    requested = None
    closed = None
    reminded = False
    opened = None
    failed = []
    partial = b""
    record.update(events=[], initial_failures=[], retry_reasons=failed, attempts=0,
                  scan_count=None, reset_seen=False, dns=None, tcp443=None)
    while time.monotonic() < deadline:
        now = time.monotonic()
        if phase in ("BOOT", "INIT") and now >= retry:
            link.write(b"!\n")
            retry = now + 2
        marked = pressed()
        if marked and not failed and closed is None and phase in ("TURN_OFF", "RETRY", "ATTEMPT"):
            closed = now
            record["close_mark_ms"] = round((closed - start) * 1000)
            save("CLOSED_MARK")
            print("已记录关停时间。请保持热点关闭，等待【2/2】。", flush=True)
        if closed is not None and not reminded and phase == "TURN_OFF" and now - closed >= 15:
            reminded = True
            print("尚未检测到掉线。请核对手机的个人热点或 WLAN 热点开关，保持关闭。", flush=True)
        if marked and failed and opened is None and phase in ("RETRY", "ATTEMPT"):
            opened = now
            record["open_mark_ms"] = round((opened - start) * 1000)
            save("OPEN_MARK")
            print("已记录重开时间，等待主板自动获取 IP。")
        # A timeout can split one UART status across multiple reads. Keep only
        # the tail and never persist unrelated output from the boot console.
        partial = (partial + link.read_until(b"\n", 240))[-240:]
        if not partial.endswith(b"\n"):
            continue
        match = re.search(rb"#WF ([A-Z_]{2,16}) (-?\d{1,10})\r?\n\Z", partial)
        partial = b""
        if not match:
            continue
        code, value = match[1].decode("ascii"), int(match[2])
        now = time.monotonic()
        record["events"].append([round((now - start) * 1000), code, value])
        if code == "BOOT" or code == "INIT" and phase != "BOOT":
            if phase != "BOOT":
                record["reset_seen"] = True
                raise d.Stop("中途收到新的启动事件。")
            continue
        if code == "NO_OUTAGE":
            raise d.Stop("两分钟内未收到外部掉线事件。")
        if code == "NO_LINK" and value == 2:
            raise d.Stop("重连达到时限或次数上限。")
        if code in d.FAIL:
            raise d.Stop(f"{d.FAIL[code]}（{code} {value}）。")
        if phase == "BOOT" and (code, value) == ("INIT", 1):
            phase = "INIT"
        elif phase == "INIT" and code == "APS":
            record["scan_count"] = value
        elif phase == "INIT" and (code, value) == ("WATCH_READY", 1):
            # WATCH_READY is emitted only after RAM storage is configured.
            # APS is optional telemetry, not a prerequisite for a directed join.
            requested = now
            link.write(params)
            link.flush()
            d.clear(params)
            deadline = now + 85
            phase = "CONNECT"
            print("正在首次连接，请保持热点开启。")
        elif phase == "CONNECT" and (code, value) == ("WATCH_READY", 1):
            continue  # A second readiness reply may already be queued.
        elif phase == "CONNECT" and code == "REASON":
            record["initial_failures"].append(value)
        elif phase == "CONNECT" and (code, value) == ("IP", 1):
            record["first_ip_ms"] = round((now - requested) * 1000)
            phase = "FIRST_IP"
        elif phase == "FIRST_IP" and (code, value) == ("ARMED", 1):
            deadline = now + 130
            phase = "TURN_OFF"
            print("\n【1/2】现在关闭手机的个人热点开关，关好后在此按回车。\n"
                  "请保持热点关闭，直到出现【2/2】的操作指令。保持 USB 连接。", flush=True)
        elif phase == "TURN_OFF" and code == "OUTAGE":
            record["loss_reason"] = value
            if closed is not None:
                record["close_mark_to_loss_ms"] = round((now - closed) * 1000)
            deadline = now + 165
            phase = "RETRY"
            print("主板已检测到掉线，请保持热点关闭，等待首次重试。")
        elif phase == "RETRY" and code == "ATTEMPT" and value == record["attempts"] + 1:
            record["attempts"] = value
            phase = "ATTEMPT"
        elif phase == "ATTEMPT" and code == "REASON":
            failed.append(value)
            phase = "RETRY"
            if len(failed) == 1:
                print("\n【2/2】现在重新打开手机热点，开启后在此按回车。", flush=True)
        elif phase == "ATTEMPT" and code == "LOSS_MS" and 0 <= value <= 151000:
            record["loss_to_ip_ms"] = value
            phase = "TIMED"
        elif phase == "TIMED" and (code, value) == ("IP", 2):
            if opened is not None:
                record["open_mark_to_ip_ms"] = round((now - opened) * 1000)
            deadline = now + 55
            phase = "SECOND_IP"
            print("已再次获取 IP，正在检查连接稳定性、DNS 和 TCP 443。")
        elif phase == "SECOND_IP" and code == "DNS" and value in (0, 1):
            record["dns"] = bool(value)
            phase = "DNS" if value else "NETWORK"
        elif phase == "DNS" and code == "TCP" and value in (0, 1):
            record["tcp443"] = bool(value)
            phase = "NETWORK"
        elif phase == "NETWORK" and (code, value) == ("DONE", 1):
            # A brief loss without an unsuccessful retry is not proof of a sustained AP outage.
            record["result"] = "REJOINED" if failed else "SHORT_LOSS"
            save("RESTORING")
            print("主板已自动重连。外网 TCP 443", "可达" if record["tcp443"] else "未确认")
            return
        else:
            raise d.Stop("串口事件顺序异常，不能判定自动重连通过。")
        save(phase)
    raise d.Stop("等待串口回执超时，最后阶段 " + phase)


def run(port, record, save, monitor=watch, *, use_hotspot=True):
    import serial
    from serial.tools.list_ports import comports
    d.SERIAL = serial
    d.TOOL = int(metadata.version("esptool").split(".")[0])
    d.require(d.TOOL in (4, 5), "请使用 ESP-IDF 5.5.7 的 esptool。")
    d.require(port in {p.device.upper() for p in comports()}, "指定串口未连接。")
    with d.exclusive():
        d.require(not d.pending_file().exists(), "请先恢复上次备份。")
        image = d.build()
        record["app_bytes"] = image[0].stat().st_size
        if use_hotspot:
            save("CREDENTIALS")
            if monitor is watch:
                print("C2 手机热点中断测试。请先开启 2.4 GHz 测试热点，按提示操作，勿关闭窗口。")
            else:
                print("10 分钟持续联网和音频芯片识别。请保持 2.4 GHz 热点和 USB 连接，勿关闭窗口。")
            params = credentials()
        else:
            params = bytearray()
        try:
            save("BACKUP")
            with d.temporary_app(port, record, image):
                save("WAIT_RADIO" if use_hotspot else "WAIT_CODEC")
                with d.serial_link(port) as link:
                    monitor(link, params, record, save)
        finally:
            d.clear(params)


def main(monitor=watch, prefix="Outage", description=__doc__, *, codec_probe=None):
    parser = argparse.ArgumentParser(description=description, allow_abbrev=False)
    parser.add_argument("--temporary", metavar="COM", required=True, help="临时测试后恢复原程序")
    if codec_probe is not None:
        parser.add_argument("--codec-only", action="store_true", help="仅识别 ES8311，不启动无线模块")
    args = parser.parse_args()
    use_hotspot = not getattr(args, "codec_only", False)
    if not use_hotspot:
        monitor, prefix = codec_probe, "Codec"
    folder = d.BASE / "reports"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / datetime.datetime.now().strftime(prefix + "_%Y%m%d_%H%M%S_%f.json")
    record = dict(result="INCOMPLETE", restore="NOT_STARTED")

    def save(stage):
        record["stage"] = stage
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(record, indent=2), encoding="utf-8")
        os.replace(tmp, path)

    try:
        save("PREPARE")
        run(args.temporary.upper(), record, save, monitor, use_hotspot=use_hotspot)
        save("FINISHED")
        return 0
    except (d.Stop, ValueError, OSError, EOFError, ImportError, KeyboardInterrupt) as e:
        record["error"] = str(e) if isinstance(e, d.Stop) else type(e).__name__
        save("STOPPED")
        print("测试已停止。", record["error"])
        if d.pending_file().exists():
            print("尚有待恢复记录，请保持原板连接，用 BoardCheck/check.py --restore 对应端口恢复。")
        return 1
    finally:
        print("本机报告", path)


if __name__ == "__main__":
    sys.exit(main())
