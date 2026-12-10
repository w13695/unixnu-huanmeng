# cd88bx：GPU 发热优化与 Wave 3B 调参 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 降低 2077 基准中的整机发热与温控降频（`therm_cap`），让凉机成绩超过 `cd88bu` 的 `18.95 Avg FPS`。

**Architecture:** 三条线，各自可单独回退：① 系统级后台守护进程经内核启动策略禁用（`BootWatchdogPolicy.c` 的 `macos_disabled_jobs`），用户级 LaunchAgent 用 `launchctl disable gui/501/…` 持久禁用；② `gpu-dcvs-span` 调参（启动参数变体，不重编）；③ 只读查清 GMEM 每 tile 一次 `CACHE_INVALIDATE7` 是否必要，再决定是否改 NativeMetal。基准脚本在 MID 记录占 CPU 最多的进程，用来确认游戏期间还有谁在跑。

**Tech Stack:** C（`UniXNU-sheng/package/BootWatchdogPolicy.c`，内核内编译），`launchctl`，`make-payload-variant.py`，zsh 脚本。

**Spec:** [`2026-12-10-sheng-20fps-kernel-and-nm-opt-plan.md`](2026-12-10-sheng-20fps-kernel-and-nm-opt-plan.md) Wave 3B；基线与问题见 `HANDOFF.md` `0-cd88bv / 0-cd88bw`。

## Global Constraints

- 基线：`cd88bu` Run 3 `18.95 Avg FPS`（起跑 GPU `49.1 °C`、`busy=0%`、`therm_cap +0`，1024×768 FSR2 性能档，解锁桌面起跑）。新镜像按同条件比较，并记 `therm_cap` 增量与 MID 温度。
- 只禁用确认存在于 26C5035r 且与日常功能无关的任务；**保留** iCloud（`cloudd`）、查找、隔空投送/接力（`coreduetd`、`sharingd`）、快捷指令（`linkd`）、软件更新（`softwareupdated`）。
- 每次 `fastboot boot` 前经用户同意；往平板写持久状态（`launchctl disable`）前在回复里列清楚，并写明恢复命令。
- 提交规则同前（英文说明、逐个列文件、无 AI 署名、不 amend、不 push）。镜像用 `scripts/build-nm-image.sh`（默认已是 10.32 GiB 的 UEFI）。

## 已核对的事实（2026-12-10，26C5035r 只读挂载）

- 系统级 LaunchDaemon：`PerfPowerServices`、`PerfPowerServicesExtended`、`perfpowermetricd`、`tailspind`、`spindump`、`analyticsd`、`osanalytics.osanalyticshelper`、`coreduetd`、`modelcatalogd`、`triald.system`。
- 用户级 LaunchAgent（系统 `disabled.plist` 管不到）：`duetexpertd`、`photoanalysisd`、`mediaanalysisd`、`siriinferenced`、`siriknowledged`、`siriactionsd`、`biomesyncd`、`ndoagent`、`amsengagementd`、`financed`、`triald`、`linkd`。
- macOS 上不存在：`softwareupdateservicesd`、`eyereliefd`（RXieT 名单来自 iOS）。
- 空闲桌面（`cd88bw-12g`，开机 26 分钟）：`WindowServer` 113% CPU、`WallpaperAerialsExtension` 34%、Steam Helper 合计约 50%、`PerfPowerServices` 16%；累计 CPU 时间 `duetexpertd` 1:32、`analyticsd` 0:38、`triald` 0:28。

## Tasks

### Task 1：系统级守护进程禁用（`UniXNU-sheng`）
- Modify: `UniXNU-sheng/package/BootWatchdogPolicy.c` 的 `macos_disabled_jobs`（及与之同步的 `PE_builtin_boot_args` 注释/内容，如两处需一致）。
- 追加：`com.apple.PerfPowerServices,com.apple.PerfPowerServicesExtended,com.apple.perfpowermetricd,com.apple.tailspind,com.apple.spindump,com.apple.analyticsd,com.apple.osanalytics.osanalyticshelper,com.apple.modelcatalogd,com.apple.triald.system`。
- 先确认 `policy[6144]` 足够（按最终 plist 长度算），不够再扩；跑现有的 `boot_watchdog_policy` 主机测试（找 `UniXNU-sheng/scripts/check-*watchdog*` 或 `package/tests/`），新增断言：这些标签出现在生成的 `disabled.plist` 里，`enable-jobs` 仍能逐个恢复。
- 提交：`perf(macos): disable power-log, tailspin, analytics and trial daemons at boot`，说明写明出处 `RXieT/UniXNU-sheng d2f49500` 与删掉的 iOS 专有标签。

### Task 2：基准脚本 MID 记录进程
- Modify: `scripts/nm-perf/cp2077_bench.sh`：MID 与 POST 各追加 `ps -axo pcpu,comm -r | head -8`；结束游戏改为先发 `SIGINT`、等 10 s 再 `pkill`，避免每轮留下 `abort` 崩溃报告。

### Task 3：构建 `cd88bx-trim-12g` 与 `cd88bx-trim-span1-12g`
- 重编内核（Task 1），按上一轮的两个陷阱操作：保留本机 `.config`（Data UUID `9862D68A…`），编译记录已是新的，所以只需确认 `check-kernel-archive-flags.py` 通过。
- `build-nm-image.sh cd88bx-trim-12g`，再用 `make-payload-variant.py --arg gpu-dcvs-span=1` 出 `cd88bx-trim-span1-12g`（启动参数基线校验对这个变体放宽为"只多一个参数"）。

### Task 4：用户级 LaunchAgent 持久禁用（平板上，可逆）
- 在平板执行 `launchctl disable gui/501/<label>` + `launchctl bootout gui/501/<label>`：`duetexpertd`、`photoanalysisd`、`mediaanalysisd`、`siriinferenced`、`siriknowledged`、`siriactionsd`、`biomesyncd`、`ndoagent`、`amsengagementd`、`financed`、`triald`。恢复：`launchctl enable gui/501/<label>`。
- 记下执行前后 `launchctl print-disabled gui/501`。

### Task 5：GMEM 每 tile `CACHE_INVALIDATE7` 只读分析（子代理）
- 对照 Mesa Turnip（`UniXNU/.cache/mesa-work/src/freedreno/vulkan/tu_cmd_buffer.cc` 的 tile 循环、`tu_clear_blit.cc` 的 GMEM load/store）判断 `gmem_a740.cpp` `emit_gmem_tile_begin` 与 `emit_gmem_store_cp_blit_resolve` 里的 `CACHE_INVALIDATE7` 在什么条件下必要；输出可删/可降级的条件与风险，不改代码。

### Task 6：上机 A/B（每次启动前问用户）
- `cd88bx-trim-12g`：解锁桌面、GPU < 50 °C 起跑 Run 3；记 FPS、`therm_cap` 增量、MID 温度与 MID 进程表。
- `cd88bx-trim-span1-12g`：同条件 Run 3。
- 两轮都与 `cd88bu` `18.95` 比；结果写进 `HANDOFF.md`。
