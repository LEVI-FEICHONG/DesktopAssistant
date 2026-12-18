# 桌面学习伙伴 · 首轮联调 0.1

## 先体验

双击 DeskP4.html。离线模式无需开发板、服务器、网络或账号。点屏幕下方四个圆键，或按键盘 1、2、3、4。先试「直接体验审核」再「退回一项补做」。点「重新体验」后可从头逐项操作。接线见 Wiring.pdf。

这是单日固定样例。设备上的小禾起始有 2 星，数学、阅读、整理书包分别值 2、1、1 星。三项都完成才能提交。这里用本机确认模拟服务端接收，直接进入待审核。只有一项被退回时，其他项不变。家长审核一次通过后可用 6 星，已审清单只读。愿望只做展示。保留网页和固件的版本配对，页面读取开发板状态编号并显示该版本对应的帧，不能用来证明实屏物理显示正常。

- 一次提交的按键顺序为 1 4 4 3 4 4 3 4 4 1 4。家长模拟退回数学，再按 1 4 4 1 4，审核通过。按 2 检查余额。
- 真实开发板连接时，网页按键等同串口调试命令，网页会等待开发板回执。接线检查项保存在浏览器本地。离线演示本身刷新后重新开始。开发板将状态变更作为一个快照写入 NVS，重启回首页，保留清单、提交版本和审核结果。重置仅重置演示数据，提交版本不回滚。
- 模拟家长命令没有身份认证，供桌面开发人员验收使用。无网络、真实账号、跨天、动态任务、云端账本、计时或 App。不要在正式设备开启该调试通道。

## 硬件顺序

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

建议使用微雪推荐的 ESP-IDF v5.5.4，安装 esp32p4 工具链。工程不依赖外部组件库。Windows 请将工程解压到短英文路径，进入 ESP-IDF PowerShell。替换 COM6 为开发板 UART 的实际串口。

```powershell
cd C:\work\DeskP4
python -m esptool --chip esp32p4 --port COM6 flash_id
```

如果当前 esptool 提示使用连字符，改用 flash-id。查看连接输出的芯片 revision。v0.x 或 v1.x 选 pre3，v3.0 选 r30，v3.1 及后续 v3.x 选 r31。其他修订号先核实工具链。脚本对每个版本使用独立的配置和构建目录。不要强制忽略版本错误。以下仅以 r31 演示。

```powershell
.\build.ps1 -Revision r31
.\build.ps1 -Revision r31 -Flash -Port COM6
```

第一行只编译。第二行会覆盖开发板原有应用和分区表，若需保留原厂内容先备份。无需擦除整片闪存。若本机无法运行 PowerShell 脚本，可从 ESP-IDF 环境直接执行以下等价命令，按修订号替换所有 r31。

```powershell
idf.py -B build-r31 -D "SDKCONFIG=sdkconfig.r31" -D "SDKCONFIG_DEFAULTS=sdkconfig.defaults;r31.defaults" build
idf.py -B build-r31 -D "SDKCONFIG=sdkconfig.r31" -D "SDKCONFIG_DEFAULTS=sdkconfig.defaults;r31.defaults" -p COM6 flash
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

本次已执行上述主机测试，详见 TESTS.txt。网页测试使用 Node 模拟 DOM，驱动测试使用软件模拟 GPIO/SPI/UART/NVS。当前生成环境无 ESP-IDF 目标工具链，未生成或烧录二进制，未进行真实浏览器串口、物理按键、实屏、断电和组合负载试验。

## 校核依据

- [微雪 32054 板卡与排针](https://docs.waveshare.com/ESP32-P4-WIFI6-DEV-KIT)
- [板卡电路图与 PCB](https://files.waveshare.com/wiki/ESP32-P4-WIFI6-DEV-KIT/ESP32-P4-WIFI6-DEV-KIT-datasheet.pdf)
- [微雪 ESP-IDF 版本与芯片修订号](https://docs.waveshare.com/ESP32-P4-WIFI6-DEV-KIT/ESP-IDF)
- [乐鑫 v5.5.4 修订选项](https://github.com/espressif/esp-idf/blob/v5.5.4/components/esp_hw_support/port/esp32p4/Kconfig.hw_support)
- [微雪 13353 黑白屏注意事项](https://docs.waveshare.net/4.2inch_e-Paper_Module/)
- [微雪 V2 初始化与全刷命令参考](https://github.com/waveshareteam/e-Paper/blob/master/RaspberryPi_JetsonNano/c/lib/e-Paper/EPD_4in2_V2.c)
