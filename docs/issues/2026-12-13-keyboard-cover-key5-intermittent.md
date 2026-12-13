# 键盘壳按键 `5` 间歇性失灵，重吸键盘壳后恢复（2026-12-13）

状态：**已定位（键盘壳侧硬件/壳内 MCU 未上报，非 macOS 驱动问题）**。

## 现象

- 用户 2026-12-13 报告：小米原装磁吸键盘壳上的数字键 **`5`** 存在**间歇性失灵**现象（按下无响应）。
- **临时恢复方法**：将键盘壳取下重新吸合后，`5` 键恢复正常。
- 发生时环境：`cd88cg2-safe`（及近期日常使用期间）；在位 `ShengKeyboardCover` 正常枚举为 `VID 0x15d9 / PID 0x00a3`、`Transport = I2C`、`MaxInputReportSize = 9`、`HIDDefaultBehavior = Yes`。
- **2026-12-13 18:23–18:28 补充观测**：
  - 18:23 再次出现 `5` 键失灵；期间日志显示 18:21:47 曾有一次 `lid closed` → 367 ms 后 `lid open`（本轮开机 `sleeps=1`）。
  - 18:28 未拔插键盘壳即自行恢复；SSH 读 `ShengTouchpadTiming` 显示本次开机全程 `i2c failures=0`、`last i2c error=0x0`、`attached=1 after 1 attaches`、`auth=4`、无链路中断或重连日志。说明并非主机 I2C 故障或 Pogo 断连，更偏向键盘壳内键轴/矩阵接触或壳内 MCU 扫描状态偶发异常（下次再复现时趁失灵瞬间由 SSH 实时比对 `native_keyboard_stats[7]` 低 8 位即可 100% 锁死）。
- **2026-12-13 19:21–19:22 失灵现场决定性取证（`cd88cg2-safe` 重启后开机 18 min）**：
  - 趁 `5` 键处于失灵状态且未拔插键盘壳，经 SSH 在按键前后读取 `ShengKeyboardCover` 的 `ShengTouchpadTiming`（完整导出 `native_keyboard_stats[0..16]`）：
    - **按 `5` 之前**：`interrupts=1803`, `frames=1894`, `kbd_rep (stats[7]&0xff)=130`, `cons_rep=0`, `tp_rep=688`, `attach=0x101`, `inputEnabled=1`, `i2c_fail=0`, `cmds=224`, `auth=4`, `other=441`。
    - 用户连续按下并松开 `5` 键 **5 次**（全程未碰触控板和其他键），等待保活 `tick()` 自动刷出最新计数后读取：
    - **按 `5` 之后**：`interrupts=1847 (+44)`, `frames=1945 (+51)`, **`kbd_rep=130 (+0)`**, `cons_rep=0 (+0)`, `tp_rep=688 (+0)`, `attach=0x101`, `i2c_fail=0 (+0)`, `cmds=238 (+14)`, `auth=4 (+0)`, **`other=469 (+28)`**（`+28` 严格等于 `2 × cmds(+14)` 的保活应答，其余 `+23` 为加速度计帧）。
  - **结论**：连按 5 次 `5` 键期间，键盘壳 MCU（`0x38`）/ WN8030 向平板主板发送的键盘 HID 报告（Report `0x05`）和异常帧数量均为严格 **`0`**，同时 I2C 零错、认证正常、`inputEnabled=1`。**100% 排除 macOS 系统与 `KeyboardProbe` / `ShengKeyboardCover` 驱动问题**，故障位于小米键盘壳内部（`5` 键物理按键/矩阵接触不良，或壳内 MCU `0x38` 矩阵扫描偶发失效）。

## 驱动代码核查（只读）

- 链路：键盘壳内 MCU（`0x38`，背部 3 针 pogo 供电）→ 主板 I2C9（`0x884000`，`0x4c`）桥接芯片 Nanosic WN8030 → `UniXNU-sheng/package/KeyboardProbe.cpp` → `KeyboardCover.cpp`（`ShengKeyboardCover` `IOHIDDevice`）。
- 核查 `UniXNU-sheng/package/KeyboardProbe.cpp:862-905` 与 `KeyboardCover.cpp:49-62`：
  - 键盘输入报告为 Report ID `0x05`（9 字节：Report ID + 8-bit modifiers + reserved + 6-key rollover 数组，Usage Page `0x07`，范围 `0x00..0xa4`，数字键 `5` 对应 HID Usage `0x22`）。
  - 驱动只改写触控板报告（`0x19`），对 `Wn8030Keyboard` 报告（`0x05`）**不做任何单键过滤或改写**，直接原样传给 `sheng_keyboard_cover_input()` → `IOHIDDevice::handleReport()`。
- **重吸键盘壳能恢复的物理/软件含义**：重吸会同时完成两件事——（1）键盘壳内 MCU（`0x38`）经 pogo 断电重启；（2）驱动收到 `Wn8030Attach` 拔插事件，销毁并重建 `ShengKeyboardCover` HID 实例、重做一次 `devauth` 认证。因此仅凭“重吸恢复”尚不能区分是壳内 MCU/矩阵扫描卡死还是主机侧 HID 状态异常。

## 候选原因

1. **键盘壳内 MCU（`0x38`）固件/扫描矩阵状态异常**（或硬件焊盘/排线接触漂移）：MCU 停止在 Report `0x05` 中上报 Usage `0x22`（或去抖/防鬼键状态锁死），断电重吸后 MCU 复位恢复。
2. **报告槽位或 macOS `IOHIDEventSystem` 状态粘滞**：若在失灵前发生过丢帧（例如某次抬起报告丢失导致 6-key 数组或 HID 客户端状态异常），或 `Shift+5` 组合键状态异常，重建 `ShengKeyboardCover` 后清空。
3. **跨休眠/息屏后的链路半失同步**：`KeyboardProbe.cpp` 在链路中断重连但不经过 detach 时保留原 HID 设备；需确认失灵是否总发生在休眠/息屏唤醒之后。

## 下次复现时取证步骤（重吸键盘壳之前先做）

1. **确认范围**：分别试按 `5`、`Shift+5`（`%`），以及同排/同列邻键（`4`、`6`、`R`、`T`、`F`、`G`、`V`、`B`），确认是严格单键还是整行/整列。
2. **确认触发前史**：记录失灵前是否刚经历过合盖休眠、熄屏唤醒、键盘背光熄灭或触控板使用。
3. **判断主机是否收到 Report `0x05`**（通过 SSH 或触屏终端执行，不要先拔键盘）：
   - 核对内核统计或系统日志中是否有 `keyboard` 链路中断/重连记录；
   - 在用户态用 `CGEventTap` / `IOHIDManager` 或 `hidutil` 观察按下 `5` 键时 `ShengKeyboardCover` 是否有任何事件到达（若连 `keyboard` 报告计数都不增，基本锁定壳内 MCU / 物理矩阵；若报告到达但未出字，则转向 `ShengKeyboardCover` / macOS HID 层排查）。
4. **对比 Android / HyperOS**：如条件允许，留意在原厂系统下是否也会出现 `5` 键间歇失灵，以排除纯硬件接触问题。
