"""Ten-minute P4 Wi-Fi test with read-only ES8311 identification. Requires USB TO UART."""
import re
import sys
import time

import device as d
import outage

FIELDS = "index ms up rssi free largest minimum dns tcp disconnects codec".split()
LAST = 20
INTERVAL_MS = 30000


def codec_only(link, params, record, save):
    """Request identification without starting radio or audio streaming."""
    until = time.monotonic() + 15
    retry = 0
    while time.monotonic() < until:
        if time.monotonic() >= retry:
            link.write(b"%\n")
            retry = time.monotonic() + 1
        match = re.search(rb"#WF CODEC (-?\d{1,10})\r?\n\Z", link.read_until(b"\n", 240))
        if match:
            value = int(match[1])
            record["initial_codec"] = value
            record["audio_id"] = record["result"] = "PASS" if value == 0x8311 else "CHECK"
            print("音频芯片识别", "ES8311" if value == 0x8311 else f"需要核对 ({value})")
            save("RESTORING")
            return
    raise d.Stop("音频芯片识别回执超时。")


def summarize(record):
    samples = record["samples"]
    continuous = len(samples) == LAST + 1 and samples[-1]["ms"] >= LAST * INTERVAL_MS
    record["coverage"] = "COMPLETE" if continuous else "INCOMPLETE"
    probes = [s for s in samples if s["index"] % 2 == 0]
    record["dns_success"] = sum(s["dns"] == 1 for s in probes)
    record["tcp_success"] = sum(s["tcp"] == 1 for s in probes)
    record["codec_matches"] = sum(s["codec"] == 0x8311 for s in samples)
    record["online_samples"] = sum(s["up"] for s in samples)
    record["audio_id"] = "PASS" if continuous and record["codec_matches"] == LAST + 1 else "CHECK"
    record["result"] = "STABLE" if (
        continuous and not record["disconnects"] and not record["loss_reasons"]
        and not record["reset_seen"] and record["online_samples"] == LAST + 1
        and record["dns_success"] == record["tcp_success"] == LAST // 2 + 1
    ) else "CHECK"


def sample(line, record):
    values = list(map(int, line.split()))
    d.require(len(values) == len(FIELDS), "持续联网采样字段不完整。")
    row = dict(zip(FIELDS, values))
    rows = record["samples"]
    index = row["index"]
    d.require(0 <= index <= LAST and abs(row["ms"] - index * INTERVAL_MS) <= 10000,
              "主板采样时间异常。")
    d.require(not rows or index > rows[-1]["index"] and row["ms"] > rows[-1]["ms"]
              and row["disconnects"] >= rows[-1]["disconnects"], "采样顺序异常。")
    d.require(row["up"] in (0, 1) and row["dns"] in (-1, 0, 1)
              and row["tcp"] in (-1, 0, 1) and row["disconnects"] >= 0
              and 0 <= row["largest"] <= row["free"] and 0 <= row["minimum"] <= row["free"],
              "主板状态数据无效。")
    rows.append(row)
    signal = str(row["rssi"]) + " dBm" if row["rssi"] != -128 else "未读到"
    codec = "ES8311" if row["codec"] == 0x8311 else f"待核对 ({row['codec']})"
    print(f"{row['ms']/1000:.0f}/600 秒  信号 {signal}  断开事件 {row['disconnects']}  "
          f"内部堆 {row['free']} B  音频 {codec}", flush=True)


def monitor(link, params, record, save):
    record.update(samples=[], loss_reasons=[], initial_failures=[], retry_errors=[], reset_seen=False)
    stage = "BOOT"
    retry = 0
    requested = None
    end = time.monotonic() + 70
    partial = b""
    while time.monotonic() < end:
        now = time.monotonic()
        if stage in ("BOOT", "INIT") and now >= retry:
            link.write(b"~\n")
            retry = now + 2
        partial = (partial + link.read_until(b"\n", 240))[-240:]
        if not partial.endswith(b"\n"):
            continue
        raw, partial = partial, b""
        data = re.search(rb"#MON ((?:-?\d{1,10} ){10}-?\d{1,10})\r?\n\Z", raw)
        if data:
            d.require(stage == "MEASURING", "未完成首次取址，收到意外采样。")
            sample(data[1], record)
            save(stage)
            continue
        msg = re.search(rb"#WF ([A-Z_]{2,16}) (-?\d{1,10})\r?\n\Z", raw)
        if not msg:
            continue
        code, value = msg[1].decode("ascii"), int(msg[2])
        if code in d.FAIL:
            raise d.Stop(f"{d.FAIL[code]}（{code} {value}）。")
        if code in ("BOOT", "INIT") and stage != "BOOT":
            record["reset_seen"] = True
            raise d.Stop("检测到主板重新启动。")
        if code == "BOOT":
            continue
        if stage == "BOOT" and (code, value) == ("INIT", 1):
            stage = "INIT"
        elif stage == "INIT" and code == "CODEC":
            record["initial_codec"] = value
            print("首次音频识别", "ES8311" if value == 0x8311 else f"需核对 ({value})", flush=True)
        elif stage == "INIT" and code == "APS":
            record["scan_count"] = value
        elif stage == "INIT" and (code, value) == ("SOAK_READY", 1):
            requested = time.monotonic()
            link.write(params)
            link.flush()
            d.clear(params)
            stage = "CONNECT"
            end = requested + 100
        elif stage == "CONNECT" and (code, value) == ("SOAK_READY", 1):
            continue
        elif stage == "CONNECT" and code == "REASON":
            record["initial_failures"].append(value)
            if value == 201:
                print("暂未找到目标热点。请保持 2.4 GHz 热点开启，正在自动重试。", flush=True)
        elif stage == "CONNECT" and code == "SOAK_NO_LINK":
            raise d.Stop("未能连接指定热点，已达到重试时限或次数上限。")
        elif stage == "CONNECT" and (code, value) == ("IP", 1):
            now = time.monotonic()
            record["first_ip_ms"] = round((now - requested) * 1000)
            stage = "MEASURING"
            end = now + 690
            print("首次取址成功。开始计时，保持热点开启即可。", flush=True)
        elif stage == "MEASURING" and code == "LINK_LOST":
            record["loss_reasons"].append(value)
        elif stage == "MEASURING" and code == "RETRY_ERR":
            record["retry_errors"].append(value)
        elif stage == "MEASURING" and code == "SOAK_DONE":
            record["disconnects"] = value
            d.require(value >= 0 and all(s["disconnects"] <= value for s in record["samples"]),
                      "断开事件计数不一致。")
            summarize(record)
            save("RESTORING")
            print("测量结束。等待原程序恢复和校验。", flush=True)
            return
        else:
            raise d.Stop("未收到预期的持续联网测试回执。")
        save(stage)
    raise d.Stop("持续联网测试超时。最后阶段 " + stage)


if __name__ == "__main__":
    sys.exit(outage.main(monitor, "Soak", __doc__, codec_probe=codec_only))
