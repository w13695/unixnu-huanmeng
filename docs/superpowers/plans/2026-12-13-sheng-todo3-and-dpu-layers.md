# sheng TODO-3.1b / 3.2 / 3.3 + 2 层 DPU 合成：落地实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**状态（2026-12-13）**：任务 1–9 完成，主机测试与编译检查通过，Not run on hardware。提交与测试结果见 HANDOFF §0-cd88cg。偏离计划的地方：
- A 不改 ArmCpu，lid 的 PDC 线改用 `armcpu_spi_attach` 挂在运行时；
- C 切的是 AVDD/AVEE 的使能 GPIO（Linux 的做法），KTZ8866 寄存器不动；
- D 用 DMA 管线承载第二层，不用 VIG2/VIG3，开关是 `kern.unixnu_dpu_layers` 的 1、2、3 三档。

**Goal:** 把 Wave C 计划第 5 节只有设计的 4 项功能落地成代码：全部默认关闭，用 root 可写的 sysctl 或启动参数打开，带主机测试。

**Architecture:** 每项功能在自己的 worktree 和 `feat/…` 分支里做，基于各仓库本地 `main`（依赖还没进上游的 Wave C 提交）。纯逻辑放进无内核依赖的 C 头文件，用 `scripts/check-*-host.py` 在主机上以 ASan/UBSan 测试；驱动只负责读写寄存器，再调用这些纯函数。

**Tech Stack:** C11 / C++17 内核扩展（XNU IOKit）、Python 3 标准库测试脚本。

**Spec:** [`2026-12-12-sheng-power-game-wave-c.md`](2026-12-12-sheng-power-game-wave-c.md) 第 5 节；参考源 `ianchb/sm8550-mainline @ 42f3b40c`，caihong `breezeczz/UniXNU-caihong`（BSD-2-Clause-Patent）。

## Global Constraints

- 新功能默认关闭；不改任何现有默认值；启动参数行已用 985/1000 字节，新开关一律走运行时 sysctl（`CTLFLAG_RW | CTLFLAG_LOCKED`，不加 `CTLFLAG_ANYBODY`）。
- 内核 `__DATA` 只剩 248 B：新增状态放在堆上或 `volatile` 计数数组里，数组总和不超过 64 B；能放栈上就放栈上。
- 提交说明英文、`type(scope): subject`，不写 AI 署名；逐个列出文件；不 `--amend`，不推送。
- 不碰 `UniXNU-sheng/scripts/policies/macos-27.3-26C5035r/` 下的 9 份策略文件。
- TODO-3.3：用户 2026-12-13 同意切面板偏压，只允许新文件 `ShengPanelPower.{h,cpp}` 碰偏压和面板复位；`ShengDisplayStandby.cpp`、`AppleARMBacklight.cpp` 仍禁止出现 `LCD_BIAS`、`0x09`、`TLMM_BASE`。MDSS GDSC 断电这一轮不做。
- 上机须用户当次同意；本计划只到主机测试和驱动编译检查，结果写 "Not run on hardware"。

## Review Focus

1. 唤醒集没有恢复某个活跃投票：醒来后 DDR/视频/USB 停在休眠值。期望：唤醒集里每个地址都有休眠集里的同一个地址，值等于当前活跃投票。（任务 1 的测试 `sleep_wake_pairs_match`）
2. 开盖在睡前已经是打开的：PDC 线按高电平触发会立刻唤醒。期望：只有合盖入睡时才配 PDC 开盖引脚。（任务 2 的测试 `pdc_lid_only_when_closed`）
3. MHI M3 失败或 PCIe 进不了 L2：期望逐级退回（L2 失败→回 D0 留在 M3 前状态；M3 失败→只关射频），并计数。（任务 4 的测试 `l2_fallback_levels`）
4. 面板上电序列顺序错（先放复位再上偏压）：期望 AVDD→AVEE→复位脉冲→初始化序列→SLPOUT→120 ms→DISPON。（任务 6 的测试 `panel_power_order`）
5. 第二层跨过双 LM 的分界：期望左右两半各自裁剪、源坐标连续，完全落在一边时另一边不占管线。（任务 8 的测试 `split_across_mixers`）

---

## 功能 A：TODO-3.1 第二阶段（worktree `UniXNU-sheng-feat-sleep-system`，分支 `feat/sleep-system-rpmh-pdc`）

已核对的事实（`sm8550.dtsi`、`qcom-pdc.c`、`pinctrl-sm8550.c`、`rpmh-rsc.c`、`rpmh.c`、`tcs.h`）：
- apps RSC DRV2 `0x17a20000`，TCS 块偏移 `0xd00`，TCS 0–2 活跃（本机：AdspProbe 用 1，其他驱动共用 2），3–4 休眠集，5–6 唤醒集；`CONTROL_TCS 0`，所以不写下次唤醒时间。
- 休眠/唤醒集只写 CMD_MSGID/ADDR/DATA 和 CMD_ENABLE，不写 CONTROL、不触发；休眠集不要响应（msgid `0x10008`），唤醒集要响应（msgid `0x10108`）；作废时 CMD_ENABLE 写 0。
- BCM 命令 `commit<<30 | valid<<29 | x<<14 | y`；同一 VCD 的最后一条带 commit。
- PDC `0x0b220000`，版本寄存器 `+0x1000`（主版本 23:16，次版本 15:8）；版本 < 3.2 用 `IRQ_ENABLE_BANK 0x10 + 4*(pin/32)` 的位，≥ 3.2 用 `IRQ_i_CFG 0x110 + 4*pin` 的 bit 3；类型在 `IRQ_i_CFG` 2:0（高电平 `0b100`）。
- GPIO 171（开盖）→ PDC pin 120 → GIC SPI 609+26 = **635**（INTID 667）；电源键 SPMI 仲裁器 → PDC pin 1 → SPI 481。SM8550 的 TLMM 没有 wakeup 位，PDC 直接看 GPIO 原始电平。

### Task 1：RPMh 休眠/唤醒集的纯逻辑

**Files:** Modify `package/QcomRpmh.{h,c}`；Create `package/ShengSleepSystem.h`；Test `package/tests/sheng_sleep_system_host.c`、`scripts/check-sleep-system-host.py`

**Interfaces（Produces）：**
- `unsigned qcom_rpmh_set_request(const QcomRscLayout *l, unsigned tcs, const uint32_t *addresses, const uint32_t *values, unsigned count, int response, QcomRpmhWrite *writes, unsigned capacity)`：count ≤ 4，返回写入条数，参数错返回 0。
- `unsigned qcom_rpmh_invalidate(const QcomRscLayout *l, unsigned tcs, QcomRpmhWrite *writes, unsigned capacity)`。
- `ShengSleepSystem.h`：`typedef struct {uint32_t address, active, sleep; uint8_t vcd, bcm;} ShengRpmhVote;`；`unsigned sheng_sleep_bcm_commit(ShengRpmhVote *votes, unsigned count)`（给每个 VCD 的最后一条 BCM 置 commit）；`unsigned sheng_sleep_rpmh_plan(const QcomRscLayout *l, const ShengRpmhVote *votes, unsigned count, QcomRpmhWrite *writes, unsigned capacity)`（休眠集分到 TCS 3、4，唤醒集分到 TCS 5、6，每个 TCS 最多 4 条，超过 8 条返回 0）。

- [x] 写失败测试：`set_request_sleep`（msgid 0x10008、无 CONTROL 写）、`set_request_wake`（msgid 0x10108）、`invalidate_clears_enable`、`bcm_commit_last_of_vcd`、`sleep_wake_pairs_match`、`plan_splits_tcs`（5 条→TCS 3 四条、TCS 4 一条）、`plan_rejects_over_8`。
- [x] 跑 `python3 scripts/check-sleep-system-host.py`，确认失败。
- [x] 实现上述函数。
- [x] 测试通过；`check-adsp-host.py`、`check-cpufreq-snapshot-host.py` 仍通过（共用 QcomRpmh.c）。
- [x] 提交 `feat(sleep): add RPMh sleep and wake set requests`。

### Task 2：PDC 唤醒引脚的纯逻辑

**Files:** Modify `package/ShengSleepSystem.h`；Test 同上

**Interfaces（Produces）：**
- `#define SHENG_PDC_LID_PIN 120u`、`SHENG_PDC_LID_SPI 635u`、`SHENG_PDC_POWER_PIN 1u`。
- `int sheng_pdc_v32(uint32_t version)`；`uint32_t sheng_pdc_cfg_word(uint32_t cfg, uint32_t type, int enable, int v32)`；`uint32_t sheng_pdc_bank_word(uint32_t bank, uint32_t pin, int enable)`；`int sheng_pdc_lid_arm(int closed_when_sleep_began)`。

- [x] 写失败测试：`pdc_version_split`（0x30200 是 v3.2，0x30100 不是）、`pdc_cfg_keeps_upper_bits`、`pdc_bank_bit`（pin 120 → bank 3 bit 24）、`pdc_lid_only_when_closed`、`pdc_spi_mapping`（pin 120 → 635，pin 1 → 481）。
- [x] 实现；测试通过；提交 `feat(sleep): describe PDC wake pins for system-level sleep`。

### Task 3：驱动接线与 sysctl

**Files:** Create `package/ShengSleepSystem.cpp`；Modify `package/ShengSleep.cpp`（board prepare/restore、wake_spis 加 SPI 635、should_wake 认 667 为开盖）、`package/CpuFreqProbe.cpp`（导出 `sheng_cpufreq_mem_votes()`）、`package/VideoProbe.cpp`（导出 `sheng_video_rpmh_votes()`）、`package/BootDiagExport.c`（`kern.unixnu_sleep_system`、`[sleep sys]` 行）、构建清单（把新 .cpp 加进去）。

- sysctl 位：1 = RPMh 休眠/唤醒集（SH0/MC0/ACV、mmcx/mxc/MM1），2 = PDC 开盖引脚，4 = 休眠集里加 `xo.lvl=0`（唤醒值 3，QcomDwc3 的投票）。默认 0。
- 计数 `sheng_sleep_system_stats[8]`：[0] 写入休眠集次数，[1] 作废次数，[2] 休眠集条数，[3] PDC 版本，[4] 开盖引脚配置次数，[5] 恢复次数，[6] 最近一次错误，[7] 由 PDC 开盖唤醒的次数。

- [x] 在 `check-sleep-system-host.py` 加源码检查（sysctl 为 root 读写、prepare/restore 成对、默认 0）并确认失败。
- [x] 接线实现；`check-sheng-sleep-host.py`、新测试通过；新 .cpp 编译检查无告警。
- [x] 提交 `feat(sleep): vote RPMh sleep/wake sets and arm the lid PDC pin across platform sleep`。

## 功能 B：TODO-3.2 完整版（worktree `UniXNU-sheng-feat-wifi-sleep-l2` + `Ath12kWifi-feat-mhi-m3`）

`kern.unixnu_wifi_sleep_off`：1 = 只关射频（已有）；2 = 再进 MHI M3 + 端点 D3hot；3 = 再发 PME_Turn_Off 进 L2 并拉低 PERST#。醒来按相反顺序恢复，不重载固件。

已核对的事实：Ath12kWifi 编进了主线 `drivers/bus/mhi/`（含 `pm.c` 的 `mhi_pm_suspend/resume`）；PCIe0 ELBI `0x60000f20`，`ELBI_SYS_CTRL` +4 的 bit 4 = PME_TURNOFF_MSG；LTSSM `L2_IDLE = 0x15`（port debug 0 的 5:0）；PERST# 是 GPIO 94，PERST# 拉低后端点配置空间丢失，要写回。

### Task 4：链路状态机纯逻辑

**Files:** Create `package/ShengWifiSleepLink.h`；Test `package/tests/wifi_sleep_link_host.c`、`scripts/check-wifi-sleep-link-host.py`

**Interfaces（Produces）：** `enum {WifiLinkOn, WifiLinkM3, WifiLinkD3, WifiLinkL2}`；`int sheng_wifi_sleep_target(int level)`；`int sheng_wifi_sleep_after_step(int target, int step, int ok)`（失败时退回的层级）；`unsigned sheng_pcie_cfg_restore_list(uint8_t msi_cap, uint8_t pcie_cap, uint16_t *offsets, unsigned capacity)`（要写回的配置空间偏移：命令、BAR0/1、MSI 控制/地址/数据、DevCtl、LnkCtl、DevCtl2）；`uint32_t sheng_pcie_pmcsr_word(uint32_t pmcsr, int d3)`；`int sheng_pcie_ltssm_l2(uint32_t port_debug0)`。

- [x] 测试：`target_levels`、`l2_fallback_levels`、`restore_list_contents`、`pmcsr_d3_d0`、`ltssm_l2_idle`；实现；通过；提交 `feat(wifi): describe the MHI M3 and PCIe L2 sleep steps`。

### Task 5：Ath12kWifi M3 接口 + WifiProbe/WifiNet 接线

**Files:** Ath12kWifi：Modify `src/nw_mhi.{c,h}`（`nw_mhi_suspend/resume`）、导出 `int nw_wifi_link_suspend(int enter)`（等射频关闭处理完再 M3）；UniXNU-sheng：Modify `package/WifiNet.cpp`、`package/WifiProbe.cpp`（`sheng_wifi_link_sleep(int enter, int level)`：D3hot/PME_Turn_Off/PERST#/重训练/写回配置）、`package/BootDiagExport.c`（`[wifi sleep]` 增加 m3/l2 计数）；子模块指针。

- [x] 源码检查测试先失败；实现；`check-wifi-sleep-link-host.py` 与已有 Wi-Fi 主机测试通过；Ath12kWifi 的 `tools/check-mhi.sh` 通过（若依赖齐全）；提交两仓。

## 功能 C：TODO-3.3 休眠时切面板偏压（worktree `UniXNU-sheng-feat-panel-bias-sleep`）

已核对的事实（`sm8550-xiaomi-sheng.dts`、`panel-novatek-nt36532e.c`、`drm_dsc_helper.c`）：AVDD = GPIO 30、AVEE = GPIO 31（固定稳压器，高有效，233 µs 爬升），面板复位 GPIO 133（低有效）；VDDIO（`vreg_s3g_0p7`）不动。上电顺序：AVDD→AVEE→复位 10 ms 高 / 3 ms 低 / 3 ms 高 / 15 ms 低（逻辑值，低有效）→初始化序列（含 DSC PPS：1524×2032、切片 762×16、8 bpc、8 bpp、block pred、DSC 1.1）→SLPOUT→120 ms→DISPON。断电：DISPOFF→50 ms→SLPIN→120 ms→复位拉低→AVEE→AVDD。

### Task 6：面板电源与命令序列纯逻辑

**Files:** Create `package/ShengPanelPower.h`；Test `package/tests/panel_power_host.c`、`scripts/check-panel-power-host.py`

**Interfaces（Produces）：** `sheng_dsi_pack_long(uint8_t vc, uint8_t dt, const uint8_t *payload, uint16_t len, int last, uint8_t *out, size_t cap)`（MSM DMA 格式，4 字节对齐，填 0xff）；`int sheng_nt36532e_pps(uint8_t out[128])`（按 drm_dsc 算法算出的 PPS）；`unsigned sheng_nt36532e_init_cmds(ShengPanelCmd *cmds, unsigned cap)`；`unsigned sheng_panel_power_plan(int on, ShengPanelStep *steps, unsigned cap)`。

- [x] 测试：`long_packet_layout`、`pps_fields`（版本 0x11、宽高、切片、bpp 128、rc_model_size 8192、initial_xmit_delay 512 等）、`init_sequence_matches_linux`、`panel_power_order`；实现；通过；提交。

### Task 7：驱动接线

**Files:** Create `package/ShengPanelPower.cpp`（GPIO 30/31/133；对外 `sheng_panel_power_sleep()` / `sheng_panel_power_wake()`）；Modify `package/ShengDisplayStandby.cpp`（休眠 SLPIN 后、唤醒 SLPOUT 前调用；新增长包发送 `sendDualDsiPacket`）、`package/BootDiagExport.c`（`kern.unixnu_panel_bias_sleep`，默认 0；`[panel power]` 行）、`scripts/check-display-standby-host.py`（旧文件的禁止规则不变，新文件单独检查顺序与开关）。

- [x] 测试先失败；实现；通过；提交。

## 功能 D：2 层 DPU 合成（worktree `GopFramebuffer-feat-dpu-two-layer`）

已核对的事实：本机直出用 VIG0（0x4000）左半、VIG1（0x6000）右半，CTL0 在 0x15000，flush 在 +0x18（VIG0/1 是 bit 0/1）；caihong `PadDpuScanout.inc` 用同样的 `IOMFB` 层掩码判断第二层。

### Task 8：两层规划纯逻辑

**Files:** Create `NativeDpuLayers.h`；Test `Test/test_dpu_layers.cpp`

**Interfaces（Produces）：** `struct NativeDpuRect {int32_t x,y,w,h;}`；`int native_dpu_two_layer_plan(const NativeDpuLayer *base, const NativeDpuLayer *top, uint32_t width, uint32_t height, NativeDpuPlan *out)`（每个 LM 的第二路管线源/目标矩形、是否启用；需要缩放或格式不支持时返回负数让调用方退回单层）；`unsigned native_dpu_plan_writes(const NativeDpuPlan *p, NativeDpuWrite *w, unsigned cap)`（SSPP VIG2/VIG3 寄存器、LM 第 1 级混合、CTL 层配置与 flush 位）。

- [x] 测试：`full_screen_top_rejected_when_scaled`、`split_across_mixers`、`only_left_mixer`、`flush_mask_bits`；实现；通过；提交。

### Task 9：`gop-max-layers` 与送显接线

**Files:** Modify `NativeLegacyDisplay.cpp`（`gop-max-layers=2` 时发布 `MaxNumLayers=2`，记录收到的第二层；能硬件合成时按规划写寄存器，否则走原单层路径并计数）。

- [x] 主机测试与编译检查；提交。

## 收尾

- [x] 各 worktree 跑全部相关主机测试，结果写进 `HANDOFF.md` 新的一节（主机测试 / 编译检查 / 未上机 分开写），提交工作区。
