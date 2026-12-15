# 开机禁用后台任务没有生效（2026-12-10）

状态：**未定位**；2026-12-15 在主机上排除了 4 个方向，剩下的要在平板上读文件（见文末）。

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

## 2026-12-15 主机侧排查（没有碰平板）

**新认识**：平板上那份 328 B 的文件是 launchd 写的，不是内核写的。

- 按 launchd 的 XML 写法（换行加制表符）写出这 3 项，正好 328 B；内核的紧凑写法是 313 B。
- `com.apple.CSCSupportd` 和 `com.apple.mdmclient.daemon.runatboot` 是 macOS 自带的默认禁用项，一台 macOS 27.2.1 的 Mac 上也有。
- `com.openssh.sshd` 有两个来源：启动参数 `enable-jobs=`，或自动登录附加包每次开机执行的 `launchctl enable`（`UniXNU/scripts/make-macos-autologin-addon.py`）。
- 所以 launchd 这次开机没有读到内核写的 13 项，后来按自己的表重写了文件。这是推断，还没有直接证据。

**已排除**：

1. **`disabled.migrated` 标记**（待查第 2 项）：27.2.1 的 `launchd` 反汇编显示，标记存在只会跳过旧库迁移，随后照常加载 `%s/disabled.plist`。那台 Mac 上标记也在，列表照样生效。`e5` 的记录（删掉标记后才生效）是 iPadOS，不适用。
2. **属主或权限**：launchd 只要求属主是 root、组和其他人不可写；内核写完已经用 `fstat` 核对过。
3. **XML 格式**：用系统 libxpc 的 `xpc_create_from_plist` 解析内核写法，得到 13 项的字典。
4. **写到了别的卷**：内核在 Data 挂载、firmlink 建好之后才写，路径和 launchd 用的相同。

上面先看的是 27.2.1 的 launchd；随后用 27.3（26C5035r）系统映像里的 `launchd` 核对过，加载函数和 plist 读取函数的指令相同，结论对平板成立。

**下一次开机后在平板上读**（只读，需要用户当次同意；开机后尽早执行一次，登录后再执行一次）：

```bash
sudo ls -lT /private/var/db/com.apple.xpc.launchd/ && sudo cat /private/var/db/com.apple.xpc.launchd/disabled.plist
```

- 文件里有内核写的 13 项，但 `launchctl print-disabled system` 没有：launchd 没加载成功。
- 文件已经是 launchd 的写法：看修改时间，和自动登录附加包的日志 `/Users/Shared/unixnu-test/daemon.log` 对照，确认是谁触发的重写。
- 用户域的 11 项也没撑过那次重启，但更早的 `PasswordBreachAgent` 撑过了。要一起查"重启前刚写的文件有没有落盘"。
