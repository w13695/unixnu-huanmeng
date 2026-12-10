# 锁屏登录页按电源键不进入睡眠（2026-12-10）

状态：**未定位**（只做了只读取证，没改代码）。

## 现象

用户 2026-12-10 15:0x 报告：在锁屏登录页面按电源键（开关机键），平板不进入睡眠。

当时平板运行 `cd88bw-xnustrip-12g`（`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bw-xnustrip-12g.img`，SHA-256 `a9e711fb…`，新内核 `0413dc0d…` 剥离了 DEVELOPMENT 调试开销，UEFI `472370e2`），开机约 13 分钟，接着充电器（`AC attached; not charging`，27%）。

## 当时读到的状态（只读，平板时间 22:59）

- `kern.bootargs` 里有 `buttons=1`，**没有 `platform-sleep=1`**。
- `pmset -g`：`sleep 0`，`displaysleep 2`，`SleepDisabled 0`，`lowpowermode 0`。
- `pmset -g assertions`：`UserIsActive 1`，`PreventSystemSleep 0`，`PreventUserIdleDisplaySleep 0`。当时没有 `caffeinate` 在跑：基准脚本 `scripts/nm-perf/cp2077_bench.sh --cool 50` 正在等降温，只在开头执行过一次 `pmset displaysleepnow`，所以屏幕先黑了，用户按键后回到锁屏。
- 控制台用户 `huanmeng` 已登录（`who`：`console Dec 9 22:49`）。

## 已知的相关背景（据文档，未在这次复核）

- [`2026-11-19-unlocated-root-causes.md`](2026-11-19-unlocated-root-causes.md) 第 9 条：日常镜像没开 `platform-sleep=1`，`sleep 0 (sleep prevented by powerd)`，合盖不睡。
- `HANDOFF.md` 归档里 `cd86-features` 的 Phase 1 写过"电源键单击睡眠/唤醒（`platform-sleep=1`、`ButtonProbe.cpp` 420 ms 短按、`ShengSleep.cpp`）"。**已核对（本地代码）**：`UniXNU-sheng/package/BootWatchdogPolicy.c:84` 的 macOS 内置启动参数 `PE_builtin_boot_args` 里有 `platform-sleep=1`（`b5b3c66` 加入），内置参数不出现在 `kern.bootargs`，所以系统睡眠是开着的；第 9 条"日常镜像没开 platform-sleep"的结论已被这个提交取代。
- 这次是第一次在 `cd88bw`（剥离 `iokitstats`/`iotracking`/`lock_stats`/`importance_trace`/`ubsan_minimal`，开 `config_skip_precise_user_kernel_time`）上试。是否在旧内核（`cd88bu`/`cd88bv`）上同样复现，还不知道。

## 下一步（基准跑完后做）

1. 在 `cd88bw-12g` 上分别在桌面和锁屏按一次电源键，用 `log show --last 2m --predicate 'process == "powerd" OR process == "loginwindow" OR sender == "IOPMrootDomain"'` 看有没有收到电源键事件、睡眠请求是被谁拒的。
2. 读 `pmset -g cap`、`sysctl kern.unixnu_disp_diag` 里的 `[sleep]` / `[buttons]` 行，确认 `ShengSleep` 是否启用。
3. ~~核对内置启动参数里有没有 `platform-sleep=1`~~（已核对：有）。
4. 如需区分是否是内核剥离引起：经用户同意启动 `cd88bv-cleanonly-evsig-12g`（同 UEFI、旧内核）重复第 1 步。
