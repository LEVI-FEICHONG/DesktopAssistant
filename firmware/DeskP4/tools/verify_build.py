"""Offline checks against the DeskP4 A2 single-app layout. Never opens a port."""
import argparse
import hashlib
import json
from pathlib import Path

from esptool.bin_image import LoadFirmwareImage
from esptool.targets.esp32p4 import ESP32P4ROM


REVISIONS = {"pre3": (0, 199), "r30": (300, 399), "r31": (301, 399)}
FILES = {
    "0x2000": "bootloader/bootloader.bin",
    "0x8000": "partition_table/partition-table.bin",
    "0x10000": "DeskP4.bin",
}
# A2 partition-table.bin: NVS 0x9000+0x6000, PHY 0xf000+0x1000, factory 0x10000+1 MiB.
TABLE_SHA256 = "7f00b6c042a89b15b0cac534f82ed988caf29278ff5700b0c511eb1b5bb7c820"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def verify(build, revision, size_mb, display="epd"):
    verify_image(build, revision, size_mb, "DeskP4", display, {"DESK_H02": display == "h02"})


def verify_image(build, revision, size_mb, app, profile, options):
    files = {**FILES, "0x10000": f"{app}.bin"}
    config = json.loads((build / "config/sdkconfig.json").read_text(encoding="utf-8"))
    args = json.loads((build / "flasher_args.json").read_text(encoding="utf-8"))
    size = f"{size_mb}MB"
    for key, enabled in options.items():
        check(bool(config.get(key)) == enabled, f"wrong {profile} profile ({key})")
    expected = {
        "IDF_TARGET": "esp32p4", "ESPTOOLPY_FLASHSIZE": size,
        "ESP32P4_REV_MIN_FULL": REVISIONS[revision][0],
        "ESP32P4_REV_MAX_FULL": REVISIONS[revision][1],
        "ESP_CONSOLE_UART_DEFAULT": True, "ESP_CONSOLE_UART_BAUDRATE": 115200,
        "PARTITION_TABLE_SINGLE_APP": True, "PARTITION_TABLE_OFFSET": 0x8000,
    }
    for key, value in expected.items():
        check(config.get(key) == value, f"{key}: expected {value}, got {config.get(key)}")
    check(args["extra_esptool_args"]["chip"] == "esp32p4", "wrong chip")
    check(args["flash_files"] == files, "unexpected flash files or offsets")
    check(args["flash_settings"] == {
        "flash_size": size, "flash_mode": "dio", "flash_freq": "80m"
    }, f"expected {size} DIO 80 MHz")
    table = (build / files["0x8000"]).read_bytes()
    check(hashlib.sha256(table).hexdigest() == TABLE_SHA256,
          "partition table differs from A2, check NVS, PHY and factory layout")

    for offset, capacity in (("0x2000", 0x6000), ("0x10000", 0x100000)):
        path = build / files[offset]
        length = path.stat().st_size
        check(0 < length <= capacity, f"{path.name} outside its partition")
        image = LoadFirmwareImage("esp32p4", str(path))
        check(image.chip_id == ESP32P4ROM.IMAGE_CHIP_ID and
              (image.min_rev_full, image.max_rev_full) == REVISIONS[revision],
              f"{path.name}: unexpected target or revision")
        check(image.flash_mode == 2 and image.flash_size_freq ==
              (ESP32P4ROM.FLASH_SIZES[size] | ESP32P4ROM.FLASH_FREQUENCY["80m"]),
              f"{path.name}: wrong DIO, flash size or frequency")
        if offset == "0x10000":
            # esp_app_desc_t starts at the first segment, independent of the filename.
            desc = image.segments[0].data
            check(desc[:4] == b"\x32\x54\xcd\xab" and
                  desc[48:80].split(b"\0", 1)[0] == app.encode("ascii"),
                  f"expected a {app} application in the factory partition")
        check(image.calculate_checksum() == image.checksum and image.append_digest and
              image.stored_digest == image.calc_digest and image.data_length + 32 == length,
              f"{path.name}: invalid checksum, digest or length")
        print(f"{offset} {path.name}: {length}/{capacity} bytes, checksum and SHA-256 OK")
    print(f"{app} {profile} esp32p4 {revision} {size} DIO 80 MHz, UART0 115200, A2 layout OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("revision", choices=REVISIONS)
    parser.add_argument("size_mb", type=int, choices=[4, 16])
    parser.add_argument("--display", choices=["epd", "h02"], default="epd")
    options = parser.parse_args()
    try:
        verify(options.build, options.revision, options.size_mb, options.display)
    except (OSError, KeyError, ValueError) as error:
        parser.exit(1, f"Build check failed: {error}\n")
