# C1 主板自检与 H02 点屏

适用首台微雪 [ESP32-P4-WIFI6-DEV-KIT](https://docs.waveshare.net/ESP32-P4-WIFI6-DEV-KIT/) 32054，PCB Rev1.2，实读芯片 v3.2。现在只有 H02，正式 LCD 未到。C1 可只接主板运行。无需按键、网络、DSI 屏或电池。

## 先核对接线

用数据线连接主板的 **USB TO UART**。H02 已经点亮过，保留原接线即可。需要调整时先断电，断开原灵鱼 S3 和旧屏，J9 保持空闲。下表摘自首轮 `DeskP4_Screen_Web.zip` 的使用说明，仅适用于手上这块八针 H02（KAC-N200-2432KHWIG20-A8）。GPIO 编号按板上丝印读取。

| H02 | P4 | 用途 |
| --- | --- | --- |
| VCC、BLK | 3V3 | 模块电源、背光。上电后背光可能常亮 |
| GND | GND | 共地 |
| SCL | GPIO20 | SPI2 时钟 |
| SDA | GPIO21 | SPI2 MOSI |
| CS | GPIO22 | 片选 |
| DC | GPIO23 | 数据或命令选择 |
| RES | GPIO32 | 屏幕复位 |

不使用 GPIO33、GPIO2～5、触摸和 C6。H02 接入期间不要向原应用发送 `PAPER V2`。主板自检默认不会初始化 SPI 屏幕。

## 在电脑上准备

在项目根目录打开 ESP-IDF 5.5.7 PowerShell。以下命令依次完成离线构建与镜像校验、模拟测试和串口枚举。都不会打开串口或烧录。

```powershell
.\TEST\BoardCheck\build.ps1
python .\TEST\BoardCheck\test_check.py
python .\TEST\BoardCheck\check.py
```

重新插拔时根据串口列表变化识别实际端口，下文以之前的 COM7 为例。关闭其他串口工具后，可单独查询原程序。此命令只发 `HELLO`，不会切换固件。

```powershell
python .\TEST\BoardCheck\check.py --hello COM7
```

## 实板时只选一条测试命令

**`--temporary` 会临时改写 P4 应用区。** 原应用需能回应 `#D6 HELLO`。先退出点屏工具和 Wi-Fi 调试工具，确保没有待恢复记录。测试期间保持供电，勿切换设备、复位或关闭窗口。不要直接运行 `idf.py flash`。

| 目标 | 命令 |
| --- | --- |
| 仅检查主板 | `python .\TEST\BoardCheck\check.py --temporary COM7` |
| 已核对 H02，主板通过后追加纯色检查 | `python .\TEST\BoardCheck\check.py --temporary COM7 --h02` |
| 连续看三轮，每轮约 10 秒 | `python .\TEST\BoardCheck\check.py --temporary COM7 --h02 --rounds 3` |

`--rounds` 仅用于 H02，可选 1 至 5 轮，默认 1 轮。同一次测试只临时写入一次，重复发送色序。某一轮发送异常时停止后续轮次并尝试恢复。

工具复用 [C2 的设备校验和恢复代码](../WiFi_Web/device.py)，核对芯片、分区表、应用名称和原状态。备份并比对整个 1 MiB factory 分区，创建恢复记录后，只从 `0x10000` 写入临时应用。不写启动程序、分区表、NVS 或 C6 固件。正常完成和测试出错时都会尝试恢复原应用，再校验整个分区和原程序回执。

若中途断电，保留 `TEST/WiFi_Data/backup_*` 和 `restore.json`。接回原板并核实端口，执行 `python .\TEST\BoardCheck\check.py --restore COM7`。此命令会写回原应用。若已提示分区恢复完成但状态不一致，保留备份和现场记录，先核对原应用状态。

## 看结果

`reports/C1_*.json` 仅在本机生成。单独检查 `c1`、`h02`、`restore` 三个字段。

- **主板**　`c1=PASS` 要求双核 P4 v3.2、Flash 实读与配置均为 16 MiB、PSRAM 初始化成功且容量 32 MiB。报告中的容量单位均为字节。`internal_free`、`psram_free` 表示可用堆，`*_largest` 表示最大连续块。`reset` 只反映本次启动，串口工具本身会触发复位。
- **内存**　只在新分配的 1,536,000 字节连续 PSRAM 上写入位置相关数据及其反码，分两轮读回比对后释放。相当于两帧 800 × 480 RGB565 的容量。没有覆盖全部内存、DSI 带宽或组合负载。
- **H02**　`SKIPPED` 表示未测。`rounds_requested` 和 `rounds_completed` 分别记录计划轮数与成功发送的轮数。`TX_DONE_NEEDS_VISUAL_CHECK` 表示 SPI 已发送，需目视确认红、绿、蓝、白、黑依次铺满，每色约 2 秒，无明显缺行、色偏和闪烁。此接线没有读回线，目视结果另记在[项目进度](../PROJECT_STATUS.md)，原始报告保留串口实测值。
- **恢复**　`restore=VERIFIED` 表示原应用整段校验和回执状态均一致。`UNCONFIRMED` 时优先检查控制台和恢复记录。

## 正式屏到货后

按 [4.3-DSI-TOUCH-A（34353）](https://docs.waveshare.net/4.3-DSI-TOUCH-A/) 核对背标、排线与供电线，横放记录 [实物尺寸和排线空间](../../mechanical/到货实测记录.csv)。[微雪的 P4 示例](https://docs.waveshare.net/4.3-DSI-TOUCH-A/User-Guide-ESP32-P4/)使用 Module 开发板，接线前要对照手上的 WIFI6-DEV-KIT Rev1.2。单独验证背光、DSI 色条、四角及中心触摸、休眠唤醒和供电。H02 引脚表和本工具的 `--h02` 只适用于当前 SPI 屏。
