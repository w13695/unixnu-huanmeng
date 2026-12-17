# 小米平板 6S Pro（`sheng` / SM8550）原生 USB-C DisplayPort Alt-Mode 拓展屏实施计划

- **立项日期**：2026-12-17
- **目标平台**：小米平板 6S Pro（`sheng`，SM8550，12 GiB RAM），macOS 27.3（`26C5035r`，双系统 `winesp` / `UniXNU`）
- **开发分级**：**T2（多子系统、多文件协同新模块）**——严格按「先方案评审 → 分 3 阶段逐步实现 → 每阶段主机单测 + 实机门槛验收 → 单项 commit」推进；默认以启动参数 `dp=1` 门控，不开启时零行为变化。
- **当前状态**：已完成跨仓查重、SM8550 硬件寄存器与 `sheng` 板级外设核对、以及 `breezeczz/UniXNU-caihong` 架构剖析；**尚未改写任何驱动代码（Not run on hardware）**，待当前 `cd88cg20`（`Weather.app`）验收闭环及用户确认方案后启动 Phase 1。

---

## 1. 上游查重与参考出处（开工前核对）

已核查以下仓库与分支（2026-12-17）：
- **上游 `UniXNU/*`**（`UniXNU`、`UniXNU-sheng`、`UniXNU-sm8550-common`、`GopFramebuffer`、`QcomDwc3`、`LLM-Docs`）：
  - **无任何 DisplayPort 视频输出或多屏 `IOMobileFramebuffer` 实现**（`mdss_dp` / `dispext0` / `displayport` 搜索均为 0 命中）。
  - 仅存在两个 2026-12-16 提交的 Draft PR：`UniXNU/QcomDwc3#2` 与 `UniXNU/UniXNU-sheng#190`，其作用仅为在接入 4-lane DP Alt-Mode 扩展坞时停止 USB3 PHY 反复复位、保留 USB 2.0 XHCI 主机通信，不包含任何 DP PHY/DPTX/DPU/外屏显示代码。
- **社区 `CrossDarwin/*`、`rponeawa/*`**：查过，没有 SM8550 DisplayPort Alt-Mode 驱动。
- **核心架构蓝本：`breezeczz/UniXNU-caihong`**（一加平板 Pro / OPD2404 / SM8650，`main @ d6e55af8`）：
  - 已完整实现 5 层原生 USB-C DP 拓展屏：`package/PadPmicGlink.cpp`（AltMode owner `32780`）、`package/PadDp.{h,cpp}`（QMP Combo DP PHY + DISPCC DPTX0 + DP 1.4 AUX/EDID/Link Training/TPG + DPU `CTL_1/INTF_0` 第二扫描管线）、`package/PadDpuVblank.inc`（MDSS SPI 83 `INTF_0` VSync bit 25）、`package/PadExternalDisplay.cpp` + `package/PadLegacyDisplay.cpp`（动态挂接 `/arm-io/dispext0` 发布第二块 `IOMobileFramebufferLegacy`）。
  - 本计划在架构与协议层明确借鉴 `breezeczz/UniXNU-caihong`（实现后将在提交说明与文档中写明出处），所有寄存器地址、板级开关芯片与时钟/DPU 目录均按主线 Linux SM8550 源码逐项独立核对。
- **SM8550 / `sheng` 硬件事实出处**：
  - `torvalds/linux`：`arch/arm64/boot/dts/qcom/sm8550.dtsi`、`drivers/clk/qcom/dispcc-sm8550.c`、`drivers/gpu/drm/msm/disp/dpu1/catalog/dpu_9_0_sm8550.h`、`drivers/phy/qualcomm/phy-qcom-qmp-combo.c`、`drivers/gpu/drm/msm/dp/dp_reg.h`、`drivers/usb/typec/mux/fsa4480.c`；
  - `ianchb/sm8550-mainline`：`arch/arm64/boot/dts/qcom/sm8550-xiaomi-sheng.dts`、`drivers/usb/typec/mux/ps5169.c`；
  - 本地仓库：`UniXNU-sheng/drivers/QcomDwc3/{QcomDwc3.cpp,QcomQmpUsb3.h}`、`UniXNU-sheng/package/{ShengBattery.cpp,AppleARMBacklight.cpp,ShengDisplayStandby.h,ShengDisplayStandby.cpp,LegacyDisplayProbe.cpp,DisplayTimingProbe.cpp}`、`UniXNU-sheng/drivers/ShengUfs/NativeUfs.cpp`、`UniXNU-sheng/scripts/build-gop-legacy-display-27.py`。

---

## 2. SM8550（`sheng`）vs SM8650（`caihong`）硬件逐项核对

### 2.1 核对结果：高度同源（以下寄存器/偏移 100% 一致）

| 子系统 | `caihong` (SM8650) | `sheng` (SM8550) 核对结果 | 出处 |
| --- | --- | --- | --- |
| PMIC GLINK AltMode | `PMIC_RTR_ADSP_APPS`，owner `32780`，`ALTMODE_PAN_EN=0x10`，`PAN_ACK=0x11`，`USBC_NOTIFY_IND=0x16`（32 B） | **100% 一致**（可直接接入 `ShengBattery.cpp` 现有 GLINK 接收循环，旁路现有 owner `32779` UCSI） | `ShengBattery.cpp:662`、`pmic_glink_altmode.c` |
| QMP Combo PHY 基址与表 | `0x088e8000`（`0x3000` B），`qmp_combo_offsets_v3`，`qmp_v6_dp_{serdes,tx,rbr,hbr,hbr2,hbr3}`，`qmp_v4_dp_aux_init` | **除 `swing_hbr_rbr` 用 `qmp_dp_v5_voltage_swing_hbr_rbr` 外，其余 100% 一致** | `sm8550.dtsi:4495`、`phy-qcom-qmp-combo.c:3254-3340` |
| DISPCC DPTX0 时钟 | `0x0af00000`：`LINK 0x8040`、`ROUTER 0x8044`、`LINK_INTF 0x8048`、`CRYPTO 0x804c`、`PIXEL0 0x8050`、`AUX 0x8058`、`LINK_RCG 0x8170`、`LINK_DIV 0x8188`、`PIXEL0_RCG 0x818c`、`AUX_RCG 0x81bc`、`MDSS_GDSC 0x9000` | **全部偏移 100% 字节一致** | `dispcc-sm8550.c:331-1040,1625` |
| DPTX0 内部寄存器偏移 | `HW_VERSION 0x00`、`SW_RESET 0x10`、`PHY_CTRL 0x14`、`INTR_STATUS 0x20`、`AUX_* 0x30..0x40`、`MAINLINK_CTRL 0x00`、`STATE_CTRL 0x04`、`LANE_MAPPING 0x38`、`P0_*` | **块内寄存器偏移 100% 一致**（仅 4 个子块基址不同，见下表） | `dp_reg.h` |
| DPU 第二扫描管线 | MDSS `0x0ae00000`（MDP `0x0ae01000`）：`CTL_1 (+0x16000)`、`DMA4/5 (+0x2c000/+0x2e000)`、`INTF_0 (+0x34000)`、`LM_4/5 (+0x48000/+0x49000)`、`MERGE_3D_2 (+0x50000)`、`PP_4/5 (+0x6d000/+0x6e000)` | **SM8550 DPU 9.0 偏移 100% 一致**，与主屏 `CTL_0/VIG0-1/DMA0-1/LM0-1/INTF1-2` 完全隔离 | `dpu_9_0_sm8550.h:35-315` |
| `INTF_0` VSync / Underrun 中断 | MDSS GIC SPI `83`（`INTID 115`），`MDP_SSPP_TOP0_INTR` bit `25`（VSync）/ bit `24`（Underrun） | **100% 一致**（`ShengDisplayStandby.cpp:1124` 已挂载 GIC SPI 83） | `dpu_9_0_sm8550.h:313-314`、`ShengDisplayStandby.h:67` |

### 2.2 必须按 `sheng` 专属适配的 5 个关键差异点

1. **DPTX0 控制器物理基址不同（SM8550 `0x0ae90000` vs SM8650 `0x0af54000`）**：
   - `dp_ahb` = `0x0ae90000`（`0x200` B）
   - `dp_aux` = `0x0ae90200`（`0x200` B）
   - `dp_link` = `0x0ae90400`（`0xc00` B）
   - `dp_p0` = `0x0ae91000`（`0x400` B）
   - `dp_p1` = `0x0ae91400`（`0x400` B）
   - MDSS summary interrupt：bit `12`（`MDSS_HW_INTR_STATUS` at `0x0ae00010`）。
   - 只需映射连续 2 页（`0x0ae90000`，大小 `0x2000`）即可覆盖全部 5 个子块。

2. **板级 Type-C 硬件是「`PS5169` Retimer + `FSA4480` SBU Mux」双芯片组合（非 WCD939x）**：
   - **`PS5169` Retimer**（高速通道路由，`i2c0 @ 0x00a80000`，地址 `0x28`，reset `TLMM GPIO 7` active-low）：
     - `QcomDwc3.cpp:229-302` 已经完成时钟、复位与芯片 ID（`0xac..0xad == 0x6987`）及初始化表写入，当前只写了 USB-only（`0x40 = 0xc0 / 0xd0`）。
     - 按 `ps5169.c` 补全模式切换寄存器：
       - `SAFE`（断开）：`0x40=0x80`, `0xa0=0x02`, `0xa1=0x00`
       - `USB-only`：`0x40 = reverse ? 0xd0 : 0xc0`
       - `DP 4-lane (Pin C / E)`：`0x40 = reverse ? 0xb0 : 0xa0`, `0xa0=0x00`, `0xa1=0x04`
       - `USB3 + DP 2-lane (Pin D / F)`：`0x40 = reverse ? 0xf0 : 0xe0`, `0xa0=0x00`, `0xa1=0x04`
   - **`FSA4480` USB-C SBU AUX Mux**（DP AUX 差分线路由，`i2c_hub_2 @ 0x00988000`，地址 `0x42`，供电 `vreg_bob1`）：
     - **重大发现**：`FSA4480 @ 0x42` 与右半屏背光芯片 `KTZ8866B @ 0x11` **挂在同一条 `i2c_hub_2`（`0x00988000`）总线上**！
     - `AppleARMBacklight.cpp` 已经使能了 `i2c_hub_2` 的时钟与 GENI I2C 引擎，因此 **绝不能**另起一套映射裸写 `0x00988000`（会与背光调节并发踩寄存器导致背光卡死或 I2C 超时）。
     - **正确方案**：在 `AppleARMBacklight.cpp` 内部通过其自身的 `IOWorkLoop` 序列化导出一个轻量的 `sheng_i2c_hub2_xfer(uint8_t addr, ...)` 同步接口，供 `ShengDp` 在 DP 插拔切 SBU 时复用（背光只在亮度变化/亮灭屏时发少量字节，完全无性能冲突）。
     - 按 `fsa4480.c` 切 SBU 时严格遵守先断 SBU（清除 `SWITCH_ENABLE 0x04` 的 `bits[6:5]`）→ 等 `>= 35 µs` → 写 `SWITCH_SELECT 0x05`（`0x18` 正插 / `0x78` 反插）→ 写 `SWITCH_ENABLE 0x04`（`0xf8` = `DEVICE|SBU|USB`）→ 等 `>= 15 µs`。

3. **PCB 高速线序 `data-lanes = <3 2 1 0>`**：
   - `sm8550-xiaomi-sheng.dts:1138` 明确标注 `PS5169` 的 `redriver_ss_in` 为 `data-lanes = <3 2 1 0>`。
   - 需在 Phase 2 核对 DPTX0 `REG_DP_LOGICAL2PHYSICAL_LANE_MAPPING (dp_link + 0x038)` 应取 `0x1b`（`{3,2,1,0}`）还是 `0xe4`（`{0,1,2,3}`，若 `PS5169` 内部已翻转），并通过 `kern.unixnu_dp_ctrl` 保留免重编切换项以便实机秒测。

4. **DPU SMMU 槽位扩展（`UniXNU-sheng/drivers/ShengUfs/NativeUfs.cpp:316`）**：
   - 当前 `sheng` 的 `kDpuSlots = 4`（`kDpuWindow = 0x10000000U`，`kDpuSlotBytes = 32 MiB`，占用 `0x10000000..0x18000000`），仅够内屏 `NativeLegacyDisplay` 使用。
   - Phase 3 需将其扩展为 **`kDpuSlots = 8`**（总计 `256 MiB`，`0x10000000..0x20000000`，远低于 `0x80000000` 恒等映射区；仅额外增加 `4 × 16 × 4 KiB = 256 KiB` 静态 L3 页表内存）：
     - `slots 0..3`：保持内屏 DSI 独占（零改动兼容现有 `NativeLegacyDisplay`）；
     - `slots 4..6`：外屏 3 个零拷贝直扫槽（支持最高 `3840×2160` BGRA：`3840×4×2160 = 33,177,600 B < 32 MiB`）；
     - `slot 7`：外屏 scratch / 黑屏 / `RGhA` 半浮点转换槽（若后续要支持 4K 10-bit/UBWC 或 5K，再考虑为外屏槽升至 `64 MiB`）。

5. **内核 `__TEXT` / `__DATA` 段余量约束（关键工程防线）**：
   - 当前 `cd88cg20` 构建实测 `kernel.macho` 剩余余量极紧（`__TEXT +5,640 B`、`__DATA +1,720 B`），`build-gop-legacy-display-27.py:776` 注释亦提醒 `native text is short of room`。
   - **必须执行的代码体积纪律**：
     - 所有新增 DP / ExternalDisplay 源码一律以 **`-Os`** 编译，不引入 `iostreams`/冗余字符串模板；
     - 寄存器初始化表用紧凑 `struct { uint16_t off; uint8_t val; }` 放只读常量段（不占 `__DATA`）；
     - 运行时大缓冲（EDID / pageList / scratch）走 `IOMallocData`，静态全局状态控制在极小体积（`< 512 B`）；
     - **开工前第一步**：先核查 `build-gop-legacy-display-27.py` 与 `XnuPrelink` 的文本段放置上限——若 Phase 1–3 总代码量（预计 `~15–25 KiB` `-Os`）会超出当前 `__TEXT` 固定余量，必须先在 `UniXNU` / `XnuPrelink` 评估放宽原生文本槽或压缩冗余日志/诊断代码，避免做到一半链接失败。

---

## 3. 三阶段实施路线与验收门槛

### Phase 1：AltMode + `FSA4480` + `PS5169` + QMP DP PHY → 读通 DPCD 与真实 EDID

**目标**：插上 USB-C 转 DP/HDMI 线或拓展坞，不崩系统、不干扰内屏与背光、不破坏原有 USB 通信，在 macOS 终端通过 `sysctl kern.unixnu_dp_status` 稳定读出外接显示器的 **DPCD 能力** 与 **完整 EDID（厂商、型号、物理尺寸、DTD/CEA 分辨率与刷新率列表）**。

**具体任务拆解**：
1. **Task 1.0（前置核查，无板端变更）**：确认 `libNativeLegacyDisplay.late.a` 链接进 `kernel.macho` 时的精确 `__TEXT`/`__DATA` 可用上限，验证扩容或 `-Os` 预算方案。
2. **Task 1.1（纯 C 协议核心 + 主机单测）**：新增 `UniXNU-sheng/package/ShengDpCore.h`（零内核依赖，纯 C11/C++17）：
   - PMIC GLINK AltMode 消息编码/解码（owner `32780`：`ALTMODE_PAN_EN 0x10`、`ALTMODE_PAN_ACK 0x11`、`USBC_NOTIFY_IND 0x16` 解析 `svid/port/orientation/pin_assignment/hpd_state/hpd_irq`）；
   - `FSA4480` 与 `PS5169` 状态规划器（给定 `connected / dpActive / fourLane / reverse` 输出寄存器写入序列）；
   - EDID 1.4 Base Block + CEA-861 Extension 解析器（提取 3 字母厂商码、型号名、宽高 cm、多组 `ShengDpTiming` 并按像素时钟过滤排序，拒绝畸形/校验和失败块）；
   - 主机单测 `UniXNU-sheng/package/tests/sheng_dp_core_host.c`（Clang ASan + UBSan `-Werror`，覆盖 AltMode 包解析、正反插/2-lane/4-lane 切换、真实 1080p/2K/4K EDID 样本与畸形边界）。
3. **Task 1.2（总线与 PHY 协同钩子）**：
   - `UniXNU-sheng/package/ShengBattery.cpp`：在 `PMIC_RTR_ADSP_APPS` 通道就绪后按需发送 `ALTMODE_PAN_EN`，在 RX 分发循环（第 662 行 `32779u` 旁）分流 owner `32780u` 至弱符号 `sheng_dp_altmode_rx(...)`，并回发 `ALTMODE_PAN_ACK`；
   - `UniXNU-sheng/package/AppleARMBacklight.cpp`：导出 `sheng_i2c_hub2_write_reg(uint8_t addr, uint8_t reg, uint8_t val)` 与 `sheng_i2c_hub2_read_reg(...)`，在背光自身 `IOWorkLoop` 串行化访问 `0x00988000`（保证绝不与 `KTZ8866B @ 0x11` 抢总线）；
   - `UniXNU-sheng/drivers/QcomDwc3/QcomDwc3.cpp`：导出 `qcom_ps5169_set_dp_mode(bool dpActive, bool fourLane, bool reverse)` 与 `qcom_qmp_set_dp_mode(bool dpActive, bool fourLane, bool reverse)`，并与 USB3 逻辑协同（4-lane DP 期间不重置 QMP COM/DP 通道，仅维持 eUSB2 HS 通信；拔出时恢复安全/USB 模式）。
4. **Task 1.3（`ShengDp.cpp` Phase 1：QMP DP AUX + DISPCC AUX + DPTX0 AUX/DPCD/EDID）**：
   - 新增 `UniXNU-sheng/package/ShengDp.h`、`UniXNU-sheng/package/ShengDp.cpp` 与生成脚本 `UniXNU-sheng/scripts/gen-qmp-dp-table.py`（从 Linux `phy-qcom-qmp-combo.c` 生成 SM8550 QMP v6 DP + v5 swing 只读表）；
   - 仅在 `boot-args` 显式携带 `dp=1` 时启动后台工作线程；
   - 收到 DP AltMode 接入事件后依次执行：`FSA4480` 切 SBU → `PS5169` 切 4-lane/2-lane DP → `QcomDwc3` QMP 切 DP 模式 → 初始化 QMP DP AUX & DISPCC `AUX_CLK (0x8058/0x81bc)` → 映射 `0x0ae90000 (0x2000)`，配置 HPD + DPTX0 AUX → 读 `DPCD 0x00000..0x0000f` 与 I2C-over-AUX `EDID (0x50)`（含 E-DDC segment 指针与 128 B 扩展块）；
   - 通过 `BootDiagExport.c` 暴露只读 `sysctl kern.unixnu_dp_status`（输出连接态、正反插、pin、FSA4480 ID、PS5169 ID、DPCD rev/rate/lanes、EDID 型号与模式表）与受控诊断项 `kern.unixnu_dp_ctrl`（手动重读 EDID / 强制状态输出）。

**Phase 1 验收门槛（全部通过才进 Phase 2）**：
- 主机测试：`sheng_dp_core_host` ASan/UBSan `-Werror` 100% PASS；`check-log-formats.py` PASS；`dp=0` 回归无任何行为变化；
- 实机验证（`dp=1`）：
  1. 内屏亮灭屏、背光调节、蓝牙/Wi-Fi、桌面流畅度零回归；
  2. 插入 USB-C→DP/HDMI 线或拓展坞（**正插、反插各测一次**），`sysctl kern.unixnu_dp_status` 成功打印真实 `DPCD` 与显示器真实 `EDID` 分辨率列表（`aux_err = 0`）；
  3. 连续热拔插 5 次，无 kernel panic、无背光卡死、无 I2C 超时。

---

### Phase 2：SM8550 DPTX0 Link Training + 硬件 TPG 彩条出图

**目标**：无需碰 DPU，直接由 SM8550 `mdss_dp0` 控制器完成物理层链路训练并打开 P0 硬件测试图发生器（TPG），**让外接物理显示器真正点亮并稳定显示彩条**。

**具体任务拆解**：
1. **Task 2.1（纯 C 链路数学与校验 + 主机单测）**：在 `ShengDpCore.h` 补充：
   - Link rate / lane count 降级选择策略（HBR3 8.1 → HBR2 5.4 → HBR 2.7 → RBR 1.62 Gbps；优先匹配外接屏首选模式且不超 SM8550 `mdss_dp0` 带宽上限）；
   - MSA / TU（Transfer Unit）/ `valid_boundary` / `SW_MVID` / `SW_NVID` 纯整数 64-bit 计算（零浮点）；
   - 主机单测覆盖 `1920×1080@60`、`2560×1440@60/120`、`3840×2160@30/60` 的 TU/MVID/NVID 合法性断言。
2. **Task 2.2（QMP DP PLL + DISPCC DPTX0 时钟 + Link Training）**：
   - 在 `ShengDp.cpp` 实现 QMP v6 DP SERDES PLL 锁定（按速率加载 RBR/HBR/HBR2/HBR3 表，轮询 `C_READY_STATUS`）；
   - 使能 DISPCC `DPTX0_LINK_CLK (0x8040)`、`ROUTER (0x8044)`、`LINK_INTF (0x8048)`、`PIXEL0_CLK (0x8050)` 及对应 RCG/DIV（`0x8170/0x8188/0x818c`），确保 `RPMHPD_MMCX` 与 `MDSS_GDSC (0x9000)` 在线；
   - 实现 DP 1.4 Link Training：写 `DPCD 0x00600 = D0` → `DPCD 0x00100/0x00101`（速率与通道数+Enhanced Framing）→ CR 阶段（TPS1 + 按 Sink `ADJUST_REQUEST` 迭代 `qmp_dp_v5` swing & `v6/v5` pre-emphasis）→ EQ 阶段（TPS2/TPS3/TPS4）→ 清 `TRAINING_PATTERN_SET = 0`；
   - 核验 `REG_DP_LOGICAL2PHYSICAL_LANE_MAPPING (dp_link + 0x038)` 在 `sheng` 上的实际值（默认按 `data-lanes = <3 2 1 0>` 验证 `0x1b` vs `0xe4`，支持 `kern.unixnu_dp_ctrl` 现场切换验证），遵守 `HBR2_COMPLIANCE_SCRAMBLER_RESET = 0x2000` 与 `DP_MAINLINK_CTRL` 不设 `FLUSH_MODE=3`。
3. **Task 2.3（P0 时序编程 + 硬件 TPG 彩条与 MISR/CRC 自检）**：
   - 按选定 EDID 模式编程 `dp_link` MSA 与 `dp_p0` 时序寄存器，开启 `kDpP0TpgMainCtrl` / `kDpP0TpgVideoCfg` 输出标准彩条；
   - 读取 `MAINLINK_READY`、`DP_MISR` / `SRC_CRC` 输出至 `kern.unixnu_dp_status`；
   - 支持 `kern.unixnu_dp_ctrl` 在线切换 TPG 开关、切换 EDID 模式、下电（Sink D3 + 关 link_clk 前先清 `DP_STATE_CTRL = 0`）。

**Phase 2 验收门槛（全部通过才进 Phase 3）**：
- 主机测试：TU/MVID/NVID + Link Training 状态机模拟测试 ASan/UBSan `-Werror` PASS；
- 实机验证（`dp=1`）：
  1. 外接显示器从待机自动唤醒并**稳定显示完整无撕裂、无色偏的硬件彩条图**（正反插均通过）；
  2. `kern.unixnu_dp_status` 显示 Link Training 一次收敛（CR+EQ PASS）、`MAINLINK_READY` 置位、无闪屏/掉线；
  3. 拔线干净停时钟、下电，重插自动重新训练并再次点亮彩条（连续 5 轮零异常）。

---

### Phase 3：SM8550 DPU 9.0 `CTL_1/INTF_0` + `/arm-io/dispext0` 接入 macOS 真正扩屏

**目标**：关闭 TPG、接通 SM8550 DPU 9.0 第二套独立显示管线并向 macOS WindowServer 发布第二块 `IOMobileFramebufferLegacy`，**实现插线即扩屏、系统设置可调分辨率/刷新率、窗口流畅跨屏、拔线自动还原的原生体验**。

**具体任务拆解**：
1. **Task 3.1（DPU SMMU 外屏独立槽位）**：
   - 修改 `UniXNU-sheng/drivers/ShengUfs/NativeUfs.cpp`：`kDpuSlots` 由 `4` 增至 `8`（`0..3` 内屏不变，`4..7` 外屏独占；保持内屏零回退），同步更新/补充主机单测验证边界 `slot >= 8` 拒绝与各槽 IOVA 无重叠。
2. **Task 3.2（MDSS `INTF_0` 硬件 VSync 中断接线）**：
   - 修改 `UniXNU-sheng/package/ShengDisplayStandby.{h,cpp}`：在已挂载的 GIC SPI `83`（`INTID 115`）ISR 中增加 `INTF_0 VSYNC (bit 25)` 与 `INTF_0 UNDERRUN (bit 24)`（带 64 次风暴熔断）分发，导出线程安全的 `sheng_ext_vblank_register(cb, ctx)`、`sheng_ext_vblank_enable(bool)`、`sheng_ext_vblank_count()`（不影响现有 `INTF_1` 120 Hz / DFPS 路径）。
3. **Task 3.3（SM8550 DPU 9.0 第二套硬件扫描管线 `sheng_dp_dpu_*`）**：
   - 在 `ShengDp.cpp` 实现与主屏 `CTL_0/VIG0-1/DMA0-1/LM0-1/INTF1-2` 100% 物理隔离的第二管线：
     - 单管线（`width <= 2560`）：`CTL_1 + SSPP_DMA4 + LM_4 + PP_4 + INTF_0`；
     - 双管线拼接（`width > 2560`，如 4K）：`CTL_1 + SSPP_DMA4/DMA5 + LM_4/LM_5 + PP_4/PP_5 + MERGE_3D_2 + INTF_0`；
     - 参照 `PadDp.cpp` 从 ABL 已调优的 `VIG0` 只读克隆 QoS/LUT 模板并配置 `CTL_1` ACTIVE 模式 + `INTF_0` 时序（含 `prog_fetch_lines = 24`）+ `BGRA / &BGA` 格式解包 + 无毛刺地址翻页 `sheng_dp_dpu_flip(...)` 与安全停管线 `sheng_dp_dpu_stop()`；
     - 在纯 C 头文件补 DPU 9.0 寄存器编程逻辑的主机单测（验证单/双管线拆分宽度、stride、`CTL_1` flush 掩码绝不触碰任何主屏 bit）。
4. **Task 3.4（`ShengExternalDisplay.cpp` + `/arm-io/dispext0` + 构建脚本接入）**：
   - 移植 `caihong` 的 `PadExternalDisplay.cpp` 为 `UniXNU-sheng/package/ShengExternalDisplay.cpp`（`-Os` 编译，独立子类 `ShengExternalDisplay : IOMobileFramebufferLegacy`，`isMainDisplay() == false`）：
     - 绑定外屏专属 SMMU 槽位 `slots 4..6`（直扫零拷贝）+ `slot 7`（scratch / 黑屏 / `RGhA` 半浮点转换）；
     - 接入 `native_adreno_fences` GPU 写完成同步，避免外屏撕裂或读到未完成帧；
     - 发布真实 EDID 模式表（`native_legacy_ioav_timing` / `native_legacy_ioav_color`）、动态热插拔（`native_legacy_hotplug_notify(this, 1/0)`）、硬件 `INTF_0` VSync + 回退定时器、`RelbufInfo` 释放通知；
   - 更新 `UniXNU-sheng/scripts/build-gop-legacy-display-27.py`：复用 `legacy-display-26C5035r.json` 为 `ShengExternalDisplay` 校验 PAC vtable diversity 并生成 late-init 目标文件（仅 `MACOS` 且启用外屏时链接）；
   - 更新 `UniXNU-sheng/package/LegacyDisplayProbe.cpp`：主屏启动成功后，当 `dp=1` 时动态在 `/arm-io` 下创建 `dispext0`（`device_type = "ext-display-subsystem"`, `external = true`）并挂接 `ShengExternalDisplay`。

**Phase 3 验收门槛（最终交付标准）**：
- 主机测试：全部新老 `UniXNU-sheng` / `ShengUfs` / `GopFramebuffer` 主机单测 ASan/UBSan `-Werror` PASS，`check-log-formats.py` PASS，`porting-record.py check` PASS；
- 实机验收（`dp=1`）：
  1. **动态热插拔**：开机后插入外接显示器，无需重启，macOS 自动识别第二块显示器（系统设置中显示真实显示器名称与多档分辨率/刷新率）；拔线后窗口自动回归平板主屏，连续拔插 5 次零崩溃；
  2. **扩展与镜像**：扩展桌面下窗口、Safari、终端、Metal 应用可平滑跨屏拖动，分辨率/刷新率在线切换（如 1080p60 ↔ 原生分辨率）正常生效；
  3. **硬件健康度**：外屏运行期间内屏 120 Hz 无掉帧无闪烁、`INTF_0`/`INTF_1`/`INTF_2` `underrun = 0`、DPU SMMU `fsr = 0`、Adreno GPU 零挂起；
  4. **安全回滚**：不传 `dp=1`（或 `dp=0`）时，系统不创建 `dispext0`、不触碰 `FSA4480`/`PS5169`/DPTX0/`CTL_1`，与基线行为 100% 一致。

---

## 4. Phase 4（远期可选，不纳入首期范围）

- **DisplayPort 外接音频**：复用 `PadDp.cpp` 的 `DPTX0 SDP/ACR/AUDIO_CFG` 逻辑并对接 `AudioProbe.cpp` / ADSP `DISPLAY_PORT_RX_0`。
- **2-lane DP + USB 3.0 拓展坞并发**：在验证完 4-lane 纯 DP 线与 2-lane 拓展坞视频后，与上游 `UniXNU/QcomDwc3#2` 对齐 USB3 + 2-lane DP 共存及休眠唤醒恢复。
- **高分辨率扩展（>4K 或 4K 10-bit/UBWC）**：按需将外屏 SMMU 槽大小从 `32 MiB` 升至 `64 MiB`，并验证 `DMA4/5` UBWC 解压直扫。

---

## 5. 开工前需用户确认的 3 个小问题

1. **启动顺序**：是否按约定先完成刚写入的 **`cd88cg20`（`Weather.app`）实机验收**，闭环当前 11 项后再开独立特性分支动工 Phase 1？
2. **手头外接测试硬件**：你手头用来实测的是 **USB-C 直连显示器 / USB-C→DP 或 HDMI 转接线**（走 4-lane DP，Pin C/E），还是 **带 USB 口的 Type-C 拓展坞**（通常走 2-lane DP + USB3，Pin D），还是两者都有？（便于决定 Phase 1/2 优先验证哪种 Pin Assignment。）
3. **默认开关策略**：前三个 Phase 开发期全部由 `boot-args` 的 **`dp=1`** 显式门控（默认关闭，随时可无风险回退），等 Phase 3 实机全绿后再评估是否默认开启，是否同意？
