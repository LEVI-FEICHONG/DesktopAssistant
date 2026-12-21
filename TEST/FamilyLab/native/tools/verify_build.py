"""Compile both ESP32-P4 profiles without accessing serial ports or flashing."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
PROFILES = {
    "diagnostic": {"CONFIG_DESK_ENABLE_DSI": "n"},
    "landscape": {
        "CONFIG_DESK_ENABLE_DSI": "y",
        "CONFIG_DESK_TOUCH_CHECK": "y",
        "CONFIG_DESK_ROTATE_270": "n",
    },
}
REQUIRED = {
    "CONFIG_IDF_TARGET": '"esp32p4"',
    "CONFIG_SPIRAM": "y",
    "CONFIG_BSP_LCD_TYPE_480_800_4_3_INCH_A": "y",
    "CONFIG_BSP_LCD_COLOR_FORMAT_RGB565": "y",
    "CONFIG_BSP_LCD_DPI_BUFFER_NUMS": "3",
    "CONFIG_LV_FONT_SOURCE_HAN_SANS_SC_16_CJK": "y",
}
VERSION = re.compile(r"\bESP-IDF v5\.5\.7(?=\s|$)")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def settings(path):
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("CONFIG_") and "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
        elif line.startswith("# CONFIG_") and line.endswith(" is not set"):
            values[line[2:-11]] = "n"
    return values


def write_defaults(source, output, overrides):
    # 只修改临时配置，不改变项目 sdkconfig.defaults 或用户 sdkconfig。
    lines = source.read_text(encoding="utf-8").splitlines()
    lines = [line for line in lines if line.split("=", 1)[0] not in overrides]
    lines.extend(f"{k}={v}" for k, v in overrides.items())
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")


def assert_config(path, profile):
    values = settings(path)
    expected = dict(REQUIRED, **PROFILES[profile])
    # 诊断版本依赖的触摸选项会被 Kconfig 隐藏，不应强制要求存在。
    mismatch = [f"{k}: expected {v}, got {values.get(k, 'missing')}"
                for k, v in expected.items() if values.get(k) != v]
    if mismatch:
        raise RuntimeError("Configuration mismatch: " + "; ".join(mismatch))
    return {k: values[k] for k in expected}


def run_logged(command, directory, log, env):
    with log.open("a", encoding="utf-8") as out:
        out.write("\n> " + " ".join(map(str, command)) + "\n")
        out.flush()
        process = subprocess.Popen(command, cwd=directory, env=env,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, encoding="utf-8", errors="replace")
        for line in process.stdout:
            out.write(line)
            out.flush()
            try:
                print(line, end="", flush=True)
            except UnicodeEncodeError:
                print(line.encode(sys.stdout.encoding or "ascii", "replace").decode(
                    sys.stdout.encoding or "ascii"), end="", flush=True)
        rc = process.wait()
        if rc:
            raise RuntimeError(f"ESP-IDF command failed: exit {rc}")


def compile_profile(root, work, profile, idf, env):
    directory = work / profile
    directory.mkdir()
    log = directory / "compile.log"
    config = directory / "sdkconfig"
    defaults = directory / "sdkconfig.defaults"
    # 使用独立构建目录及配置，避免上次 menuconfig 的遗留值。
    write_defaults(root / "sdkconfig.defaults", defaults, PROFILES[profile])
    args = [*idf, "-B", str(directory / "out"),
            "-D", f"SDKCONFIG={config.as_posix()}",
            "-D", f"SDKCONFIG_DEFAULTS={defaults.as_posix()}",
            "-D", "IDF_TARGET=esp32p4"]
    start = time.monotonic()
    result = {"profile": profile, "status": "failed"}
    try:
        run_logged([*args, "reconfigure"], root, log, env)
        result["config"] = assert_config(config, profile)
        run_logged([*args, "build"], root, log, env)
        result["config"] = assert_config(config, profile)
        result["files"] = {}
        for file in ("DeskFamilyNative.elf", "DeskFamilyNative.bin", "flasher_args.json"):
            path = directory / "out" / file
            if not path.is_file() or path.stat().st_size == 0:
                raise RuntimeError(f"Build output is missing: {file}")
            result["files"][file] = {"bytes": path.stat().st_size, "sha256": digest(path)}
        result["status"] = "passed"
    except (OSError, RuntimeError, ValueError) as exc:
        result["error"] = str(exc)
        print(f"{profile}: {exc}", file=sys.stderr)
    lock = root / "dependencies.lock"
    if lock.is_file():
        result["dependency_lock_sha256"] = digest(lock)
    result["seconds"] = round(time.monotonic() - start, 2)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=["both", *PROFILES], default="both")
    args = parser.parse_args()
    # ESP-IDF PowerShell 和官方 Docker 镜像均通过 IDF_PATH 提供工具。
    idf_path = os.environ.get("IDF_PATH")
    if not idf_path or not (Path(idf_path) / "tools/idf.py").is_file():
        print("Missing ESP-IDF environment. Open ESP-IDF v5.5.7 PowerShell or source export.sh.",
              file=sys.stderr)
        return 2
    idf = [sys.executable, str(Path(idf_path) / "tools/idf.py")]
    env = dict(os.environ, IDF_TARGET="esp32p4", PYTHONIOENCODING="utf-8")
    version = subprocess.run([*idf, "--version"], cwd=ROOT, env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
    if version.returncode or not VERSION.search(version.stdout):
        print("Unsupported ESP-IDF version: " + version.stdout.strip(), file=sys.stderr)
        return 2
    if (ROOT / "main/local_config.h").exists():
        print("WARNING: build output may contain private WiFi/device credentials. Do not share binaries.")
    parent = ROOT / "build/verify"
    parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="run-", dir=parent))
    report = {"idf_version": version.stdout.strip(), "target": "esp32p4",
              "actual_hardware_tested": False, "profiles": []}
    print(f"Verification directory: {work}")
    profiles = PROFILES if args.profile == "both" else [args.profile]
    for profile in profiles:
        report["profiles"].append(compile_profile(ROOT, work, profile, idf, env))
        (work / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                                         encoding="utf-8")
    # 两种配置都经过相同的依赖锁；确认解析器没有切换依赖版本。
    hashes = {p.get("dependency_lock_sha256") for p in report["profiles"]}
    passed = all(p["status"] == "passed" for p in report["profiles"])
    if passed and (None in hashes or len(hashes) != 1):
        report["error"] = "Dependency lock missing or differs between profiles."
        passed = False
    report["status"] = "passed" if passed else "failed"
    (work / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                                     encoding="utf-8")
    print(f"Result: {report['status']}. See {work / 'report.json'}. No device was flashed.")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
