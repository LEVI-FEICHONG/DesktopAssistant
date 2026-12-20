# 桌面学习伙伴 · DeskP4

> 当前先运行独立的 [C1 主板自检与 H02 纯色检查](../../TEST/BoardCheck/README.md)。本目录是应用工程。构建脚本默认选 H02，实际写入需显式指定屏幕。正式 4.3 英寸 DSI LCD 尚未到货。

## H02 横屏体验

双击 [H02.html](H02.html) 即可离线体验。点击屏幕底部操作区或使用键盘 1～4。页面使用本地示例数据，刷新后重新开始，不访问硬件。切换到 800 × 480 时，画面居中放大为 640 × 480，左右各留 80 像素。仅用于检查留边和输入映射，未接入 DSI 面板和触摸控制器。

1. 首页按 4 开始数学专注，按 2 暂停或继续，按 1 暂停并回清单。数学 20 分钟，阅读 15 分钟，整理书包不计时。可以在预览页快进到计时结束。到点后仍是「完成中」，按 4 确认完成。
2. 清单中用 2、3 选择事项，按 4 进入编辑。允许直接改为已完成。按 1 从清单返回首页，三项做完再按 4 整单提交。
3. 在「模拟家长审核」退回数学，补做后重交，再通过。提交前后余额均为 2 星，通过后变为 6 星。「模拟重启」用当前内存快照演示恢复，计时恢复为暂停状态。

### H02 固件

在本目录下使用 ESP-IDF 5.5.7 PowerShell。以下命令只编译和校验，生成 `build-r31-16mb-h02/DeskP4.bin`。H02 使用独立输出目录和配置。实物仅接 H02，不能同时接墨水屏。两种固件不能混用联调页面。

```powershell
.\build.ps1 -Revision r31 -FlashSizeMB 16 -Display h02
```

- H02 为 KAC-N200-2432KHWIG20-A8，SPI2、10 MHz、RGB565。CLK / MOSI / CS / DC / RES 分别为 GPIO20 / 21 / 22 / 23 / 32。输入与显示通过只保留最新画面的队列分开。小鱼眨眼和摆尾仅发送局部区域。收到 `#H02 LCD_OK` 表示初始化和首帧发送完成，仍需目视确认。
- UART0 保持 115200、8N1、LF。向串口分行发送 `HELLO`、`4`、`2`、`STATUS`、`2`，依次查询、进入专注、暂停、读状态、继续。除原有 `#D6` 外，`#H02 RUN 1 1200` 表示第 1 项正在计时，剩余 1200 秒。其他状态为 `PAUSE`、`END`、`IDLE`。`PAPER V2` 在该构建下始终被拒绝。家长命令只供开发联调。
- 任务和审核版本沿用 `desk6_demo/snapshot`。计时另存于 `focus1`，开始、暂停、状态切换、到点及运行中每 30 秒保存。突然断电最多可能回退约 30 秒，重启后需要手动继续。原任务快照不匹配时忽略旧计时。存储出错时停止写入并提示检查，不自动擦除。
- [任务及时间逻辑](main/lcd/study.h)、[RGB565 绘制](main/lcd/view.cpp)、[面板接口](main/lcd/panel.h)和 [SPI 驱动](main/lcd/h02.cpp)彼此分开。后续正式屏需要实现面板输出、触摸读取和旋转校准。将校准后的横屏坐标交给 `Viewport::fit(800,480).key(x,y)`，只在一次点击释放时分发非零操作。

### 预览与主机测试

固件和预览编译相同的 C++ 状态与绘制源码。已附带字模和单文件预览。修改绘图或状态后，使用 Zig 0.13.0 重新打包（可用环境变量 `ZIG` 指定可执行文件）。只有修改文字时才需要先用 Pillow 和 Noto Sans SC 可变字体执行 `python tools/lcd_labels.py`。非 Windows 环境用 `DESK_LCD_FONT` 指定字体文件。字体授权见 [OFL.txt](tools/OFL.txt)。

```powershell
python tools/package_lcd.py
node tests/lcd.cjs
python tests/lcd_board.py
```

最后一项使用 C++17 编译器和 Node.js，模拟串口、定时器和 NVS，并比较原生与预览的待审核画面。主机测试不覆盖实际 SPI 电气时序、意外断电或实体按键。

## 原墨水屏固件与串口联调页

双击 DeskP4.html。离线模式无需开发板、服务器、网络或账号。点屏幕下方四个圆键，或按键盘 1、2、3、4。先试「直接体验审核」再「退回一项补做」。点「重新体验」后可从头逐项操作。接线见 Wiring.pdf。

这是单日固定样例。设备上的小禾起始有 2 星，数学、阅读、整理书包分别值 2、1、1 星。三项都完成才能提交。这里用本机确认模拟服务端接收，直接进入待审核。只有一项被退回时，其他项不变。家长审核一次通过后可用 6 星，已审清单只读。愿望只做展示。保留网页和固件的版本配对，页面读取开发板状态编号并显示该版本对应的帧，不能用来证明实屏物理显示正常。

- 一次提交的按键顺序为 1 4 4 3 4 4 3 4 4 1 4。家长模拟退回数学，再按 1 4 4 1 4，审核通过。按 2 检查余额。
- 真实开发板连接时，网页按键等同串口调试命令，网页会等待开发板回执。接线检查项保存在浏览器本地。离线演示本身刷新后重新开始。开发板将状态变更作为一个快照写入 NVS，重启回首页，保留清单、提交版本和审核结果。重置仅重置演示数据，提交版本不回滚。
- 模拟家长命令没有身份认证，供桌面开发人员验收使用。无网络、真实账号、跨天、动态任务、云端账本、计时或 App。不要在正式设备开启该调试通道。

## 旧墨水屏硬件顺序（存档）

仅适配微雪 ESP32-P4-WIFI6-DEV-KIT 32054 标准板与 13353 黑白 V2 模块。板上集成 C6，此轮仅烧写 P4。通过 UART Type-C 供电和调试。只接裸板调通串口，再断电接键，最后断电接屏。每次接线前拔掉所有供电。若实物与图或背标不符，先核对，勿按线色猜测。

| 外接 | GPIO 或电源 | 位置，元件朝上、网口朝右、排针在上 |
|---|---|---|
| K1 / K2 / K3 / K4 | 2 / 3 / 4 / 5 | 内 11 / 内 10 / 外 9 / 外 8 |
| VCC / GND | 3V3 / GND | 内 1 / 内 5 |
| DIN / CLK | 21 / 20 | 内 6 / 内 7 |
| CS / DC | 22 / 23 | 外 6 / 内 4 |
| RST / BUSY | 32 / 33 | 外 13 / 内 15 |

每个按键按下时独立短接自己的输入与 GND。使用上拉和 35 ms 消抖。启用时若已按住，先全部松开。不支持组合键。排针内侧指朝向芯片一侧，外侧指靠板边一侧。GPIO32、33 与 I3C 共享，J9 不接。连接真实设备后点「启用实体四键」，每次上电均需重新启用。

墨水屏输出需主动点「刷写当前画面到 V2 屏」并确认。2 MHz SPI2，模式 0，黑白 400 × 300，每行 50 字节。仅全刷，结束后让屏幕休眠。实屏保持快照，操作四键请看电脑同步预览。全刷时按键停用，收到结束回执后松开再操作。两次刷屏之间至少间隔 180 秒，设备重启后倒计时会清空，仍应等待足够时间。任何刷屏故障都会锁住本次开机的刷屏功能，先断电查线。GPIO33 板载上拉可能影响功耗读数，本版不做低功耗评价。

本轮不接锂电池、CK42、灯带、TTP223、摄像头与扬声器。不要将整机锂电池接到 RTC BAT，不要在此阶段同时通过充放电板与电脑双路供电。本工程不启动 Wi-Fi、摄像头、麦克风、功放或 AI。

## 构建与烧录

以下用于复现旧版固件，当前 H02 不使用这组接线或烧录命令。

首台样机实测为 ESP32-P4 v3.2、16 MB Flash。复现时使用 ESP-IDF 5.5.7、riscv32-esp-elf GCC 14.4.0、esptool 4.14.0。在 ESP-IDF PowerShell 进入本目录，以下命令只在电脑上构建和检查，无需连接主板。

```powershell
.\build.ps1 -Revision r31 -FlashSizeMB 16 -Display epd
python tests/build_test.py
```

| 目标 | 配置文件 | 输出目录 |
| --- | --- | --- |
| 首台样机，显式指定 `-FlashSizeMB 16` | `sdkconfig.r31-16mb` | `build-r31-16mb` |
| 原有 4 MB 档，省略容量或指定 `-FlashSizeMB 4` | `sdkconfig.r31` | `build-r31` |

16 MB 档在通用和修订号配置之后加载 [flash16.defaults](flash16.defaults)。[校验脚本](tools/verify_build.py)会核对实际生成的芯片版本范围、Flash 容量、DIO 80 MHz、UART、写入地址、镜像边界、校验和与摘要。分区表必须与已实测的 A2 版本逐字节一致。NVS 在 `0x9000`，PHY 在 `0xf000`，factory 应用自 `0x10000` 起占用 1 MiB。增大 Flash 容量不会扩大应用分区。若已有配置与目标不符，请保留原文件，在干净目录重新构建。

直接使用 IDF 命令复现 16 MB 档时，依次运行以下两行。

```powershell
idf.py -B build-r31-16mb -D "SDKCONFIG=sdkconfig.r31-16mb" -D "SDKCONFIG_DEFAULTS=sdkconfig.defaults;r31.defaults;flash16.defaults" build
python tools/verify_build.py build-r31-16mb r31 16
```

### 连接实物时

先用 `python -m esptool --chip esp32p4 --port COM6 flash_id` 实读修订号和容量，COM6 换为实际 UART 端口。v0.x 或 v1.x 选 pre3，v3.0 选 r30，v3.1 及后续 v3.x 选 r31。其他修订号先核实工具链。编译检查只读构建产物，无法识别当前接入的板卡。

**只有需要重刷且已完成备份时才执行下行。** 该命令会写入启动程序、分区表和应用。不要在有待恢复记录时执行。示例适用于已确认的 r31、16 MB 板卡。

```powershell
.\build.ps1 -Revision r31 -FlashSizeMB 16 -Display epd -Flash -Port COM6
```

烧录后关闭串口监视器。用桌面版 Edge 或 Chrome 本地打开 DeskP4.html，点「连接开发板」，只选板上的 UART 端口。若预览容器无权限，请下载后从本地打开。如浏览器不支持 Web Serial，可用 115200、8N1、无流控、行尾 LF 的串口终端单独联调。不要同时打开两个串口工具。

## 调试协议

| 发给板卡的行 | 用途 |
|---|---|
| HELLO | 读状态 |
| 1、2、3 或 4 | 一行一个数字，模拟左至右四键 |
| KEYS | 启用实体四键 |
| PAPER V2 | 仅确认屏型、接线和间隔后执行一次全刷 |
| CHECK 1 0 | 审核通过第 1 次提交。用实际版本替换 1 |
| CHECK 1 1 | 退回第 1 次提交的数学，末位 2、3 分别退回阅读、书包 |
| RESET DEMO | 清空当前样例进度，重回 2 星 |

回执格式为 #D6 画面状态编号 提交版本 按键开关 剩余冷却秒数 事件。按键开关为 0 或 1。冷却为 -1 表示屏幕已锁定。待审核、通过状态不接受修改。旧版本、重复、尚未提交的审核均返回 STALE。NVS_ERROR 时保留记录并核查原有分区，不会自动擦除。PAPER_OK 表示观察到 BUSY 由高转低并完成休眠命令，仍需目视检查。更多错误见 Wiring.pdf。

## 开发者复测

main/flow.h 为状态与消抖，screen.cpp 为帧生成，main.cpp 为 UART、NVS 及主循环，epd.cpp 为屏驱动，pins.h 为针脚定义。工具链直接编译已有 labels.h，无需安装字体。

以下是 Linux 主机复测命令。需要 Python 3、g++、Node 20 或以上。工具会从 C++ 穷举可达状态，导出单个离线 HTML。修改文案才需要额外运行 tools/labels.py，需要 Pillow 和已安装的 Noto Sans CJK SC 字体，参见 tools/OFL.txt。

```bash
python tools/export.py DeskP4.html
python tests/io_test.py
python tests/panel_test.py
mkdir -p /tmp/desk-frames
g++ -std=c++17 -Imain tests/host.cpp main/screen.cpp -o /tmp/desk-host
/tmp/desk-host /tmp/desk-frames > /tmp/desk-graph.txt
node tests/web.cjs DeskP4.html /tmp/desk-frames
```

初版主机测试详见 TESTS.txt。网页测试使用 Node 模拟 DOM，驱动测试使用软件模拟 GPIO/SPI/UART/NVS。目标构建与首台样机的实测结果见[项目进度](../../TEST/PROJECT_STATUS.md)。使用 H02 临时彩屏时不要触发本页的墨水屏刷写命令。

## 校核依据

- [微雪 32054 板卡与排针](https://docs.waveshare.com/ESP32-P4-WIFI6-DEV-KIT)
- [板卡电路图与 PCB](https://files.waveshare.com/wiki/ESP32-P4-WIFI6-DEV-KIT/ESP32-P4-WIFI6-DEV-KIT-datasheet.pdf)
- [微雪 ESP-IDF 版本与芯片修订号](https://docs.waveshare.com/ESP32-P4-WIFI6-DEV-KIT/ESP-IDF)
- [乐鑫 v5.5.4 修订选项](https://github.com/espressif/esp-idf/blob/v5.5.4/components/esp_hw_support/port/esp32p4/Kconfig.hw_support)
- [微雪 13353 黑白屏注意事项](https://docs.waveshare.net/4.2inch_e-Paper_Module/)
- [微雪 V2 初始化与全刷命令参考](https://github.com/waveshareteam/e-Paper/blob/master/RaspberryPi_JetsonNano/c/lib/e-Paper/EPD_4in2_V2.c)
