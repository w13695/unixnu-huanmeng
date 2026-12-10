# 开机禁用后台任务没有生效（2026-12-10）

状态：**未定位**。

## 现象（`cd88bx-trim-12g`，开机 2 分钟，只读取证）

- 内核启动策略（`UniXNU-sheng/package/BootWatchdogPolicy.c`，`22423eb`）应在开机时写 `/private/var/db/com.apple.xpc.launchd/disabled.plist`，禁用 `macos_disabled_jobs` 里的 11 项（原有的 `cameracaptured`、`ReportMemoryException`，加上本次新增的 9 个系统守护进程）。
- 实际 `disabled.plist`（328 B，23:30 写入）只有 `com.apple.CSCSupportd`、`com.apple.mdmclient.daemon.runatboot` 禁用和 `com.openssh.sshd` 允许，**一项默认禁用都没有**；`launchctl print-disabled system` 也看不到它们。`ReportMemoryException` 正在跑，占 95% CPU（HANDOFF 记 `cd43/cd44` 起它是被禁用的）；`PerfPowerServices`、`tailspind`、`analyticsd`、`modelcatalogd` 也在跑（`perfpowermetricd` 没跑）。
- 新内核里确实有新标签（`grep -a` 命中），`build/sheng-source-storage/BootWatchdogPolicy.o` 也重编过。
- 用户域：上次开机（`cd88bw-12g`）用 `scripts/nm-perf/tablet-bench-agents.sh stop` 对 11 个用户代理执行了 `launchctl disable gui/501/…`（当时 `print-disabled` 显示已禁用），经 System Events 重启后 `disabled.501.plist`（23:30 重写）里只剩更早的 `PasswordBreachAgent` 等几项，这 11 个又在跑。

## 待查

1. 策略写入结果：`printf("sheng bring-up watchdogd launch policy: %d")` 只进内核 msgbuf，开机早于 logd，`log show` 查不到；需要 `kern.unixnu_prev_log` 或把 `sheng_watchdog_policy_status` 导出成 sysctl。
2. 有 `disabled.migrated` 时 launchd（26C5035r）是否还读 `disabled.plist`，还是开机后用它自己的覆盖数据库重写了这个文件。
3. 用户域的 `launchctl disable` 为什么没撑过一次 System Events 重启（`PasswordBreachAgent` 那次撑过了）。
4. 这是本次改动引入的，还是 `ReportMemoryException` 早就没被禁用了：在 `cd88bu` 上读同样两个文件对比。
