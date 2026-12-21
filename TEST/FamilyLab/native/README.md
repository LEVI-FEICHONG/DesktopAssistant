# FamilyLab V2 · ESP32-P4 原生界面工程（首轮真机待验收）

## 目标

在 V1（浏览器双端联调）基础上增加可移植到 ESP-IDF 的 LVGL 9 设备端源代码。保留家长 Web App 与已有 SQLite 家庭服务；服务端增加仅限绑定设备的轻量读取接口。旧 H02/墨水屏/WiFi/音频工程不做修改。

| 硬件/软件 | 基准 |
|---|---|
| 主板 | 项目记录：微雪 ESP32-P4-WIFI6-DEV-KIT PCB Rev1.2，芯片 v3.2，16 MB Flash，32 MiB PSRAM，板载 ESP32-C6 |
| 正式屏 | 微雪 4.3-DSI-TOUCH-A / 34353，原生 480×800，逻辑 800×480 横屏 |
| SDK | ESP-IDF 5.5.7（与前期实板一致） |
| LCD/BSP | waveshare/esp32_p4_platform 2.1.0，选择 `BSP_LCD_TYPE_480_800_4_3_INCH_A` |
| LVGL | 9.3.0；esp_lvgl_adapter 0.8.0~1；RGB565 三缓冲 partial |
| WiFi | esp_wifi_remote 1.6.3 / esp_hosted 2.12.11（沿用前期调试版本） |

显示采用微雪公布的该屏 BSP（厂商说明以 Module-DEV-KIT 为例），仍必须核对用户手中 WIFI6-DEV-KIT Rev1.2 的排线针序、方向、供电和屏幕实物型号。不能仅凭共用接口将其视作已验证。原生 480×800 的 90/270 度旋转、触摸映射由 adapter 与 BSP 初始化。4.3 屏未到货前无需拆改原有硬件连接。不要把本固件用于 H02 或墨水屏。三帧 RGB565 约 2.20 MiB，加绘制缓冲、UI 栈和服务状态；此前只验证过两帧内存容量，仍须实测三帧/联网并发余量。

厂商与 SDK 参考：

- https://docs.waveshare.net/4.3-DSI-TOUCH-A/User-Guide-ESP32-P4/
- https://www.waveshare.com/wiki/ESP32-P4-WIFI6-DEV-KIT
- https://components.espressif.com/components/waveshare/esp32_p4_platform/versions/2.1.0
- https://components.espressif.com/components/espressif/esp_lvgl_adapter
- https://docs.espressif.com/projects/esp-idf/en/release-v5.5/esp32p4/api-reference/protocols/esp_http_client.html

## 1. 现有成果

- 原生四页：主页、今日事项、专注、我的；中文、800×480、任务滚动列表、状态弹窗、完整详情与家长退回留言、提交确认、奖励视图和愿望进度。
- 使用 LVGL 控件，点击伙伴会反馈漂浮/眨眼/表情变化；家长审核后展示星星下落与奖励提示。当前仍使用临时星形、圆形（树叶色）、月形，不是正式宠物。
- 本地专注计时采用单调时钟，支持 5/15/25 分钟、暂停/继续/重置及返回事项手动确认；网络失败不影响独立计时。当前计时只保存在 RAM，重启不续接。
- 网络任务独立于 LVGL 任务；C6 WiFi 经现有 hosted/remote 方式连接。约 1.5 秒轮询（HTTP 中断时退避重试）；触摸提交不在 LVGL 线程进行 HTTP。
- 服务端为唯一星星权威。设备只允许任务三状态和提交，不允许自行发星、兑换、修改家长信息。提交版本及清单修订绑定，响应丢失保留同一请求 key 自动重试，失败或未确认状态明确展示。重启后从服务端读取最新状态；没有跨重启离线操作队列。
- 首次连接/无配置显示提示；断网保留已读取的清单供查看并锁住修改，认证失效清空档案。合法家长操作同步显示。
- 可选首启色条 + 五点触摸验证，五个目标全通过才进入应用和启动网络。默认 DSI 关闭，避免误接时自动驱动接口。

## 2. Windows 工程路径及构建

完整目录为 `D:\Levi\self\DesktopAssistant\TEST\FamilyLab\native`。工程依赖通过 ESP Component Registry 下载，不需要手动复制显示芯片初始化表。Windows 使用已安装的 ESP-IDF 5.5.7 PowerShell，先在本目录执行：

```powershell
.\build.ps1
```

脚本只构建，不操作串口、不擦除或烧录。默认 DSI 禁用，构建出的诊断固件启动时只提示禁用，不应作为应用烧入。当前云端未安装 ESP-IDF/目标工具链，未完成目标编译；第一次本机编译需要验证依赖解析及 BSP/工具链兼容性，以实际输出为准。生成的 `dependencies.lock` 应在首次成功编译后提交，编译前不填写伪造锁文件。

### V2.1 双配置编译验收（建议先执行）

在 ESP-IDF v5.5.7 PowerShell 中进入此目录：

```powershell
python tools/verify_build.py
```

脚本独立构建 `diagnostic`（DSI 禁用）及 `landscape`（DSI 启用，90°、五点触摸验证启用），不会改写原 `sdkconfig`，不会连接串口或烧录。仅编译正式横屏分支也可以使用 `python tools/verify_build.py --profile landscape`。每次输出至 `build/verify/run-*/`，包含 `report.json` 与各配置的 `compile.log`、`sdkconfig` 和构建产物。仅当指定配置检查、编译、产物及依赖锁验证全部成功时才返回 0；查看日志中首个错误定位问题。

如果存在 `main/local_config.h`，固件可能含私有 WiFi 与设备访问码，禁止分享固件、构建目录及私有配置。CI 使用无私有配置的仓库代码。编译通过不代表排线、显示、触摸、WiFi 或电源实际可用。

确认正式屏实物、官方排线及供电后，在断电状态连接；先备份现有固件及数据，再配置：

```powershell
.\build.ps1 -MenuConfig
```

- Component config / Board Support Package(ESP32-P4) / Display：确认 4.3-DSI-TOUCH-A、RGB565、3 帧缓冲。
- DesktopAssistant Native：启用 `Enable verified 4.3-DSI-TOUCH-A connection`；保留默认五点验证。
- 旋转初始 90°；若物理方向错误，测试 270°，必须重新执行色条与五点触摸检查。仅根据实测结果调整 raw touch swap/mirror，不随意猜测组合。
- 原程序及数据备份核对无误后才由用户确认实际烧录和串口监视。禁止直接擦除整片 Flash 或升级 C6 固件。本工程不包含自动刷写脚本。

## 3. 对接家长 Web App

电脑项目 `TEST\FamilyLab` 下：

```powershell
python server.py --lan-demo --no-browser
```

启动窗口显示家长访问码及孩子设备访问码。使用同一隔离、可信的测试局域网，电脑打开 `http://127.0.0.1:8765/parent`，手机可打开电脑局域网 IP 的 /parent。HTTP 仅用于虚构测试数据，不能用于真实儿童资料、联网正式服务或公网映射。

然后在 native 目录：

```powershell
python tools\configure.py
.\build.ps1 -MenuConfig
```

通过脚本输入测试 WiFi SSID、密码、电脑私有 IPv4 和孩子设备访问码。配置写入被 Git 忽略的 `main/local_config.h`；编译固件暂含这些演示凭据，不得分享 build 或访问码，不可提交到 Git。初次编译无配置时不会启动 WiFi；仍可点屏与校验、查看独立计时。已产生的旧版 16 位访问码需在家长端更新为 32 位再输入（当前服务默认生成 32 位）。正式版本应改成运行时配网、设备认证和 HTTPS。

## 4. 验收顺序（尚未实板执行）

| 顺序 | 操作 | 预期 |
|---|---|---|
| 1 | 编译，核对目标 esp32p4、修订档、16 MB flash | 完整成功，无错误，未自动刷机 |
| 2 | 按此前调试流程备份应用，再确认实物 FPC/供电 | 备份可校验，供电/接口匹配 |
| 3 | 首启显示五列红绿蓝白黑、依次四角中心目标 | 色条铺满，方向正确；串口有 touch 1/5 … 5/5，点击响应一致 |
| 4 | 连接测试热点及 FamilyLab | 首页显示绑定孩子；家长端修改事项，约 1.5 秒同步（不含网络耗时） |
| 5 | 连续点击状态、翻页、滚动长清单 | 状态正确；无需频繁整屏刷新；无界面死锁 |
| 6 | 完成三项 → 提交 → 家长退回 → 重做 → 审核 | 审核前 2 星，审核后 6 星，设备出现奖励动画，同一日只发一次 |
| 7 | 家长兑换价值 5 星愿望 | 两端余额 1 星，愿望标记已兑换 |
| 8 | 断开热点/服务 → 恢复 | 离线写入禁用，已有状态可查看，未确认请求沿用 key，恢复后刷新 |
| 9 | 计时、伙伴动画、联网同时运行 | 检查触摸稳定、FPS、CPU/PSRAM/内部堆、峰值电流及 30 分钟持续运行 |
| 10 | 重启 | 已审核星星和任务从服务端重载；计时重置符合当前限制 |

屏幕亮度初始 40%，不测功率前不改变最终电源设计。摄像头、音频/BLE、顶部触摸、RGB 灯带、远程语音、豆包 AI 暂不接入这个工程，避免混淆显示和联网故障定位。

## 5. 源代码与接口

- `main/main.c`：DSI 显示安全门、BSP 配置、内存检查、横屏、触摸诊断入口。
- `main/ui.c`：LVGL 原生交互和动画；只有 LVGL 任务使用其控件。
- `main/model.c`：严格 JSON 解码、校验、状态操作构造、计时、庆祝条件。
- `main/net.c`：WiFi、HTTP、状态邮箱和单未确认请求重试。
- `main/desk_font.c`：基于 OFL Noto Sans CJK SC 的 20px 中文 UI/示例文字子集、112px 伙伴图形字体。额外回退至 LVGL 内置 16px 思源黑体子集。不常见姓名/任务字符可能缺字；可以使用 `tools/make_font.py --gb2312` 生成常用一级汉字扩展字体（需 Pillow 与合规 Noto 字体，首次提交并核对字库/Flash 体积）。详见 FONT_LICENSE.txt。
- `server.py`：保留 V1 原有接口；新增 `GET /api/device/state`（Bearer 绑定设备，schema=1）。
- `/api/device/state`：当天全部事项（最多30）、昵称、形象、余额、清单 phase/revision/version/note、前24愿望（未兑换优先）与最近12条星星流水。不会返回详细提交历史或其他孩子。家长端仍可查询更多。
- `POST /api/action`：保持 V1 规则，设备只使用 task_status 和 submit；请求 key 及 revision/version 不可由界面重复发星。
- `tests/test_native.py`：桌面 GCC + cJSON，真实本地 HTTP 服务和原生 C 模型来回联调。Linux 安装 C 编译器与 libcjson-dev 可直接运行；其他系统用 CC、CJSON_CFLAGS、CJSON_LIBS 指向对应头文件/库（不依赖目标板）。

本轮没有目标编译或真机运行截图；代码级 UI 是原型复用方向，并非已在面板上确认的显示效果。
