# sheng Wave C：息屏/亮屏能耗再优化 + 游戏性能（参考 caihong）+ HANDOFF TODO 落地

日期：2026-12-12
状态：实施中（主机测试逐项通过；镜像构建等外置构建盘接回；上机须用户当次同意）

## 0. 出发点（2026-12-11/12 实测，`cd88ce5-psci4-t2t3-reclaim-12g`）

| 状态 | 功耗 | 每小时掉电 | 来源 |
|---|---|---|---|
| 合盖真休眠（5 h 56 min） | 约 0.73 W | 约 1.9% | PowerLog 与电量差 |
| 息屏未休眠 | 1.26–1.38 W | 3.4–3.5% | PowerLog、内核电量计 |
| 亮屏（有 Steam、活动监视器） | 约 4.8 W | 约 13% | PowerLog |

- 电池档 `pmset -b sleep 0`，息屏后从不自动休眠，后台用户进程（活动监视器、Steam）一直跑在 A510 上。
- 亮屏时只要 GPU 出帧（WindowServer 合成），`framing` 就把 DDR 拉到 tier 2（68.8 GB/s，ACV perfmode），L3 拉到顶档。
- 休眠时主核只跑 WFI 循环（Gunyah 截获 WFI，只能浅睡），没有簇级或系统级 PSCI 挂起，也没有 RPMh 休眠投票。

## 1. 已查重范围

- `git fetch upstream`：`UniXNU`、`UniXNU-sheng`、`NativeMetal`、`LLM-Docs`（2026-12-12）。上游最近只有许可证统一和社区驱动登记，没有下列任何一项。
- caihong（`breezeczz/UniXNU-caihong`，SM8650）只读审计：
  - 有零拷贝 4 路 UFS、2 层 DPU 合成、ACD 的 AOSS 通知、16K 页、GPU AB 投票；
  - 本机已有的：调频、DCVS、LLCC、IFPC、TimedPresent，以及 NativeMetal #69–#71。
  - HANDOFF 里写的"`UniXNU PR #377` / caihong v110"实际是 caihong 仓的 commit `de73d3f27a`，UniXNU 并没有 #377。

## 2. 任务

### C0 基线存档（完成）
- `ShengUfs 65640b4`：在 Stage-1 一致性模式下，UTRL 保持 WB-IS；另外预留一个专用 SMMU bank。
- `UniXNU-sheng`：
  - `9bd5d89` DFPS AVR 按行数编程；
  - `bb053fc` 息屏和休眠时清除自动充电旁路；
  - `dbaf173` 显示唤醒后 TDDI 固件重载；
  - `334fcb0` ShengUfs 指针更新。
- 以上就是平板正在跑的 `cd88ce5` 的源码。

### C1 亮屏：桌面合成带宽节能（`bright_save=2`，完成：`UniXNU-sheng 9abafe9`）
- **判定为桌面合成**的条件：`framing` 成立、没有持续渲染负载（`renderFraming`）、没有 HID boost、GPU 低于 40%、没有核 ≥ 70%。
- 桌面合成时：
  - DDR 用 tier 1（34.4 GB/s），走桌面去抖，保持 240 ms；
  - L3 用一半（有核 ≥ 35% 时用三分之二）。
- 游戏和触控交互保持 B1 行为。
- 默认值仍为 1。用 `cpufreq-bright-save=2` 或 `sysctl kern.unixnu_bright_save=2` 开启，计数见 `kern.unixnu_cpufreq` 的 `desk=`。
- 上机验收：
  - 亮屏静置和桌面动画（时钟、滚动）下，功耗比 `=1` 低；
  - 拖窗口、滚动 120 Hz 不掉帧（`window_drag_bench.js`）；
  - 2077 FPS 不回退。

### C2 息屏自动休眠策略（HANDOFF TODO-2，完成：工作区 `eb45326`）
- 用 `scripts/tablet-power-policy.sh --check|--apply|--revert` 设置电池档策略：`sleep 5`、`powernap 0`、`tcpkeepalive 0`。
- `--apply` 需要用户在平板上输 sudo 密码。

### C3 休眠深度：主核 PSCI 簇级挂起（HANDOFF TODO-3.1 第一阶段）
- `ArmCpu`：新增 `platform-sleep-psci=<power_state>`，默认 0 表示不变。
- **流程**：
  1. 休眠等待时，主核用 `CPU_SUSPEND(state, 复位向量)` 代替 WFI。其他核已经 `CPU_OFF`，Gunyah 和固件才能把簇断电。
  2. 固件提前返回（有挂起的中断，或被降级）时，照常检查中断；出错就在本次休眠里退回 WFI。
  3. 真断电后醒来，走 XNU `start_cpu → arm_init_cpu`（`cpu_sleep()` 已把主核复位处理程序设成 `start_cpu`），在 `ArmCpu::initCPU(!boot)` 里补做原循环后的清理：GPIO 中断使能恢复、GIC 使能恢复、唤醒源记录。
- **看门狗**：深睡期间关闭 Gunyah 看门狗，醒后重开。不再需要 10 s 喂狗定时器，否则每次喂狗都会整机唤醒；关不掉就不进深睡。
- **计数**：`armcpu_sleep_deep[]` 记录模式、状态、尝试、断电、提前返回、最近返回码，导出为 `[sleep psci]`。
- **后续阶段（本次只设计）**：
  - 3.1b：`0x4100c344` 系统级，需要 RPMh 休眠/唤醒 TCS（apps DRV2，TCS 3–6）和 PDC 唤醒映射（TLMM GPIO 171、SPMI → PDC pin 1）；
  - 3.2：WCN7850 MHI M3 + PCIe L2；
  - 3.3：MDSS GDSC。

### C4 游戏：ACD 通知 AOSS（caihong `PadA750HfiStartup.inc`，Linux `a6xx_gmu.c`）
- `gpu-acd=1` 时，在 GMU HFI 发 ACD 表成功后，经 `QcomQmp` 发送 `{class: gpu, res: acd, val: 1}`，让 AOP 降低 GX 电压裕量。
- 失败时只记录，不拦启动。
- 计数导出在 `[gpu acd]`。
- 上机验收：2077 下同频 GPU 功耗和温度下降，`therm_cap` 更晚触发，FPS 不回退；留意 caihong 在原神里见过的 208/289 MHz 掉压。

### C5 游戏：UFS 传输上限与大块读（caihong `DirectUfsData.inc` 第一步）
- 块设备声明 `kIOMaximumByteCountRead/Write`、块数和段数上限，减少上层拆分。
- 再评估多槽流水读。
- 上机验收：64 MiB 顺序读吞吐，以及 2077 读档时间和 1% Low。

## 3. 验证与提交规则

- 每项先写主机测试（红），再实现（绿）；提交说明不写 AI 署名，按仓库逐项提交。
- 镜像在外置构建盘接回后构建（`hdiutil attach /Volumes/12873/UniXNU-build.sparsebundle`）。
- 上机前取得用户当次同意。没上机的写 "Not run on hardware"。
