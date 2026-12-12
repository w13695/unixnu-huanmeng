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

## 4. 第二轮实现（2026-12-12 下午）

- **C3 补充**：
  - 深睡上下文改成只在配置时从堆上分配（`ArmCpu f245418`）。原因是 `__DATA` 原本只剩 320 B，静态数组把预链接撑爆了。
  - 新增运行时开关 `kern.unixnu_sleep_psci`（`ArmCpu 404cf28`、`UniXNU-sheng 049f51a`），因为参数行已经用了 985/1000 字节。
- **TODO-3.2 第一步**（`UniXNU-sheng dc47b06`）：`kern.unixnu_wifi_sleep_off=1`。
  - 休眠时像 Wi-Fi 开关那样关射频：显式断链，再 `nw_wifi_power(0)`。醒来如果原来是开的就重新打开。
  - 不改 airportd 看到的电源状态，醒后它会自己重连。
  - 计数在 `[wifi sleep]`。
- **C5 第二步**（caihong `DirectUfsData` 的流水读）：
  - ShengUfs `85c782b`：新增 `hostReadRuns`，一个调用方最多 4 条 READ(10) 同时在途。
    - 第一段像原来一样等槽位，后面的段只取当时空闲的槽位，所以不会和别的线程互等。
    - 失败的段交给 `hostRead4k` 单独重读，用它的重试逻辑。
    - 对外接口是 `native_ufs_store_readv`。
  - RamBlock `91c01ff`：已改写段填满一个暂存缓冲且后面还有已改写页时，非阻塞地多借最多 3 个暂存缓冲，一次 `readv`，再按顺序拷回。
  - 运行时总开关 `kern.unixnu_ufs_readv`（ShengUfs `a1113eb`、`UniXNU-sheng 00e8eac`）。
  - 主机测试：
    - ShengUfs 主机模型覆盖了：三段分别用三个不同槽位、只剩一个槽位、BUSY 后重试、超大段回退、坏参数、隔离；
    - RamBlock 和平坦模型对拍 3000 次随机操作，含 `readv` 失败和中途短拷贝。

## 5. 需要上机迭代才能做的部分（只有设计，带测量门槛）

### 5.1 TODO-3.1 第二阶段：系统级 `0x4100c344` + RPMh 休眠/唤醒集 + PDC
- **门槛**：第一阶段 `kern.unixnu_sleep_psci=0x41000044` 实测要满足 `[sleep psci] pd>0 err=0`、唤醒正常，并且比 0.73 W 有下降。
- **RPMh 投票**：apps DRV2 在 `0x17a20000`，TCS 0–2 已用于活跃投票，3–4 是休眠集，5–6 是唤醒集。`QcomRpmh.c` 新增 `qcom_rpmh_write_sleep_wake()`：
  - 休眠集：`xo.lvl=0`（QcomDwc3 的活跃投票）、`mmcx`/`mxc`=0（VideoProbe）、`SH0`/`MC0`/`ACV`=0；
  - 唤醒集：恢复当前的活跃值。
  - 写入时机：`sleepBootWait` 发 `CPU_SUSPEND` 之前，由主核写；醒后清掉。
- **PDC 唤醒**：PDC 在 `0xb220000`。
  - 开盖：TLMM GPIO 171，对应的 PDC pin 按 pinctrl-sm8550 的 wakeirq 表取；
  - 电源键：SPMI 仲裁器 = PDC pin 1，即 GIC SPI 481（`qcom,pdc-ranges <0 480 94>`）。
  - 要做的：打开这两个 pin 的 `IRQ_ENABLE` 并设好触发类型；TLMM 那一侧打开 wakeup 位。
- **失败预案**：唤不醒只能长按电源键，所以每次只开一个 pin 验证。

### 5.2 TODO-3.2 完整版：WCN7850 MHI M3 + PCIe L2
- **门槛**：先用 `kern.unixnu_wifi_sleep_off` 在休眠里做开/关 A/B，射频关掉后的节省低于 30 mW 就不做。
- **为什么不能直接用主线 ath12k**：主线 `ath12k_core_suspend_late` 走 `hif_power_down`，醒来要重载固件。但本机的固件是 WifiProbe 第 5 阶段自己经 BHI/BHIe 加载的，主线上电路径接不上。
- **做法**：
  1. 休眠前把 MHICTRL 设为 M3，等 MHISTATUS 和设备事件回报 M3；
  2. 根端口发 `PME_Turn_Off`，等链路进 L23 Ready；
  3. 醒来先恢复链路，再从 M3 切回 M0，不重载固件。
- **前提**：要先在 `MhiBoot.h` 补上 M3 状态定义，以及 ath12k 那边 `mhi_pm_suspend/resume` 的对应部分。

### 5.3 TODO-3.3：休眠时的显示电源域
- **门槛**：先量出 Stage 1D 休眠里面板和 MDSS 各占多少。
- **为什么还没做**：切 KTZ8866 的 `AVDD`/`AVEE` 违反了现有主机测试里明确写的约束"源码不碰 `LCD_BIAS`"，要改这个约束必须先得到用户明确同意。
- **步骤**：
  1. 在 SLPIN 之后关偏压；
  2. 醒来先开偏压，按 Linux `panel-novatek-nt36532e.c` 的初始化序列，经 CMD DMA 重发；
  3. 触控走已有的 TDDI 固件重载。
- MDSS GDSC 断电需要在醒来时按 UEFI GOP 的配置重新初始化 DPU、DSI PHY PLL 和时序引擎，工作量相当于一个完整的 DPU 驱动，放到最后。

### 5.4 caihong：2 层 DPU 硬件合成（detach）
- **先验前提**：本机设了 `vmm-present=1`（CADeviceIsVirtualized），caihong 没有。QuartzCore 可能因此拒绝把图层交给显示硬件单独合成。
  - 验证办法：只把 `MaxNumLayers` 改成 2，看 WindowServer 有没有请求第二层（例如 swap 里的 layer 数）。
  - 不请求就停，不做后面的硬件编程。
- **实现**：GopFramebuffer 发布 `MaxNumLayers=2`；第二层用 VIG SSPP 加 QSEED 缩放，两个 LM 各接一路 DSI，并补上混合阶段和 CTL flush 掩码。参考 caihong 的 `PadDpuScanout.inc`。
- **收益**：caihong 没单独测过；本机按每帧少一次 WindowServer 合成估算，约 +2–5% FPS。
