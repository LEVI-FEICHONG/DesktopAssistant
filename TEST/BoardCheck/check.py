"""ESP32-P4 C1. List ports by default. Only --temporary and --restore write flash."""
import argparse
import datetime
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "WiFi_Web"))
sys.path.insert(0, str(ROOT.parents[1] / "firmware" / "DeskP4" / "tools"))
import device as d

MIB = 1024 * 1024
COLORS = ("RED", "GREEN", "BLUE", "WHITE", "BLACK", "TX_DONE")
RESET = ("UNKNOWN", "POWERON", "EXT", "SW", "PANIC", "INT_WDT", "TASK_WDT", "WDT",
         "DEEPSLEEP", "BROWNOUT", "SDIO", "USB", "JTAG", "EFUSE", "PWR_GLITCH", "CPU_LOCKUP")


def verify(build=ROOT / "build"):
    from verify_build import verify_image
    path = build / "DeskHW.bin"
    sha = d.digest(path.read_bytes())
    verify_image(build, "r31", 16, "DeskHW", "C1", {
        "SPIRAM": True, "SPIRAM_BOOT_INIT": True, "SPIRAM_USE_CAPS_ALLOC": True,
        "SPIRAM_SPEED_200M": True, "SPIRAM_IGNORE_NOTFOUND": True,
        "SPIRAM_MEMTEST": False,
    })
    return path, sha


def validate(report):
    fields = ("rev", "cores", "reset", "flash", "configured", "flash_err", "header_err",
              "psram_init", "psram", "psram_free", "psram_largest", "internal_free",
              "internal_largest", "sample")
    d.require(isinstance(report, dict) and all(type(report.get(k)) is int for k in fields),
              "C1 报告字段缺失或类型错误。")
    d.require(report["rev"] == 302 and report["cores"] == 2, "芯片与首台样机 P4 v3.2 不符。")
    d.require(report["flash_err"] == report["header_err"] == 0 and
              report["flash"] == report["configured"] == 16 * MIB, "Flash 容量或读取异常。")
    d.require(report["psram_init"] == 1 and report["psram"] == 32 * MIB,
              "PSRAM 未初始化或识别容量不符。")
    d.require(report["sample"] == 800 * 480 * 2 * 2 and report.get("test") == "OK",
              "PSRAM 连续块申请或读写比对失败。")
    d.require(0 < report["internal_largest"] <= report["internal_free"] and
              report["sample"] <= report["psram_largest"] <= report["psram_free"] <= report["psram"],
              "堆内存统计异常。")
    code = report["reset"]
    reason = RESET[code] if 0 <= code < len(RESET) else "UNKNOWN"
    print("本次启动复位原因", reason)
    d.require(reason in {"POWERON", "EXT", "SW", "USB", "JTAG"},
              "复位原因需要复核，停止后续测试。")


def read_report(link):
    end = time.monotonic() + 15
    next_query = 0
    while time.monotonic() < end:
        if time.monotonic() >= next_query:
            link.write(b"\nC1\n")
            next_query = time.monotonic() + 2
        line = link.read_until(b"\n", 512)
        if line.startswith(b"#C1 ") and line.endswith(b"\n"):
            return json.loads(line[4:])
    raise d.Stop("未收到完整 C1 报告。")


def colors(link):
    link.write(b"H02\n")
    end = time.monotonic() + 20
    for expected in COLORS:
        while time.monotonic() < end:
            line = link.read_until(b"\n", 512).strip()
            d.require(not line.startswith((b"#BOOT ", b"#C1 ")), "色测中收到新的主板报告。")
            if line.startswith(b"#H02 "):
                print(line.decode("ascii", errors="replace"), flush=True)
                d.require(line == b"#H02 " + expected.encode(), "H02 初始化或色序传输异常。")
                break
        else:
            raise d.Stop("H02 发送超时。")
    print("五色已发送。显示效果须目视确认。")


def probe(port, h02, record, rounds=1):
    with d.serial_link(port) as link:
        report = read_report(link)
        print(json.dumps(report, ensure_ascii=False), flush=True)
        record["board"] = report
        validate(report)
        record["c1"] = "PASS"
        if h02:
            record["h02"] = "INCOMPLETE"
            record.update(rounds_requested=rounds, rounds_completed=0)
            for number in range(1, rounds + 1):
                print(f"H02 五色检查 第 {number}/{rounds} 轮", flush=True)
                colors(link)
                record["rounds_completed"] = number
            record["h02"] = "TX_DONE_NEEDS_VISUAL_CHECK"


def temporary(port, h02, record, rounds=1):
    d.require(1 <= rounds <= 5 and (h02 or rounds == 1), "H02 测试轮数无效。")
    d.require(not d.pending_file().exists(), "存在待恢复记录，请先恢复原应用。")
    with d.temporary_app(port, record, verify()):
        probe(port, h02, record, rounds)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    task = parser.add_mutually_exclusive_group()
    task.add_argument("--verify", action="store_true", help="离线校验构建")
    task.add_argument("--hello", metavar="COM", help="仅查询原程序 HELLO")
    task.add_argument("--temporary", metavar="COM", help="备份、临时写入 C1、测试并恢复")
    task.add_argument("--restore", metavar="COM", help="仅恢复中断前的原应用")
    parser.add_argument("--h02", action="store_true", help="仅限已核对 H02 接线，追加五色检查")
    parser.add_argument("--rounds", type=int, choices=range(1, 6),
                        help="同一次临时写入内循环五色检查，默认 1 轮")
    args = parser.parse_args()
    if args.h02 and not args.temporary:
        parser.error("--h02 需要 --temporary")
    if args.rounds is not None and not args.h02:
        parser.error("--rounds 需要 --h02")
    if args.verify:
        verify()
        return
    from importlib import metadata
    import serial
    from serial.tools.list_ports import comports
    ports = {p.device.upper(): p.description for p in comports()}
    port = args.temporary or args.restore or args.hello
    if not port:
        for name, description in sorted(ports.items()):
            print(name, description)
        if not ports:
            print("未发现串口。")
        return
    port = port.upper()
    d.require(port in ports, "未发现指定串口。")
    d.SERIAL = serial
    d.TOOL = int(metadata.version("esptool").split(".")[0])
    d.require(d.TOOL in (4, 5), "请在 ESP-IDF 5.5.7 PowerShell 中操作。")
    with d.exclusive():
        if args.restore:
            d.require(d.pending_file().exists(), "没有待恢复记录。")
            d.restore(port)
        elif args.hello:
            d.hello(port)
            print("收到 #D6 HELLO。")
        else:
            reports = ROOT / "reports"
            reports.mkdir(exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = reports / f"C1_{stamp}.json"
            record = dict(c1="INCOMPLETE", h02="SKIPPED", restore="NOT_STARTED")
            try:
                temporary(port, args.h02, record, args.rounds or 1)
            finally:
                path.write_text(json.dumps(record, indent=2), encoding="utf-8")
                print("本机报告", path)


if __name__ == "__main__":
    try:
        main()
    except (d.Stop, OSError, ValueError, KeyError, ImportError, KeyboardInterrupt) as error:
        print("已停止。", error)
        if d.pending_file().exists():
            print("尚有恢复记录。保留备份，接回原主板，用 --restore 对应端口恢复。")
        sys.exit(1)
