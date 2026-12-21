# V2.1 原生固件编译验收 · 2026-12-22

## 目的

区分 V2 的默认安全诊断配置与真正执行 DSI 初始化、横屏、触摸校验的配置；在同一 ESP-IDF 5.5.7 基准下构建两次，不操作实体硬件，不改变既有业务逻辑。

| 项目 | diagnostic | landscape |
| --- | --- | --- |
| ESP32-P4 ESP-IDF 5.5.7 | 是 | 是 |
| 4.3-DSI-TOUCH-A BSP，RGB565，3 帧缓冲 | 是 | 是 |
| DSI 初始化 | 禁用 | 启用 |
| 90° 横屏 / 五点触摸门槛 | 不运行 | 启用 |
| 构建行为 | 只编译 | 只编译 |
| 实板验收 | 未测试 | 未测试 |

## 执行位置

`D:\Levi\self\DesktopAssistant\TEST\FamilyLab\native`

打开 ESP-IDF v5.5.7 PowerShell，进入工程目录：

```powershell
python tools/verify_build.py
```

默认输出为 build/verify/run-*/，每个配置独立生成 sdkconfig 与构建目录。报告包含实际 IDF 版本、目标、配置、结果、构建产物哈希；对 SDK 版本、实际生效配置、产物以及依赖锁一致性做检查。已安装工具链及网络可访问 ESP Component Registry 是实际编译的前提。

GitHub Actions 方案使用官方 ESP-IDF Docker 镜像 v5.5.7，对 prototype/native-build 分支进行两种配置的编译验证。只有实际运行结果为成功，并且 report.json 的 status 为 passed，才把目标编译标为通过；Actions 未运行或镜像/依赖下载失败都不能算通过。未提交虚构 dependencies.lock 或固件。

## 已完成的本机检查

- 构建验收脚本语法检查通过。
- 4 个 Python 验收器单元测试通过（独立配置、有效配置检查、错误配置阻止构建、缺产物时报告失败）；进程调用为测试替身，不代表目标编译。
- V1 家庭服务回归测试 5/5 通过。
- 当前云端没有 ESP-IDF、RISC-V ESP32-P4 工具链或 Docker；直接执行验收脚本返回 2（环境缺失），没有产生 bin。
- 不接触已采购屏幕、主板 COM7、C6 固件或电池。
