# 小米平板 6S Pro（sheng / SM8550 / A740）macOS 27.3 全场景性能调优、测试闭环与游戏生态设计方案（v2 · 决策锁定版）

## 0. 已确认决策与执行约束（Locked Decisions）

| 决策项 | 已确认结论 | 对方案与脚本的约束 |
|---|---|---|
| **1. 推进顺序** | **先 A 后 B** | **阶段 A（Wave 0）**：先同步已就绪的 `cd88cg18` 载荷并验证 `UEFI-sheng 819961e`（恢复 `10.46 GiB` 物理内存 + 7 项日用修复 + `1c59d40` 无失真 P0-1），同步做 `disabled.plist` 只读定因、平板已装游戏/工具只读盘点，并采集干净的 Wave 0 全场景基线。<br>**阶段 B（Wave 1→4）**：基于 Wave 0 真实基线，在主机/`macmini` 合入 `NativeMetal PR #74/#75` + `Adreno740 PR #38` + `UniXNU-sheng` 桌面高频交互调度 + 新测试编排套件，构建新镜像上机做同条件 A/B，按实测新日志迭代 Wave 2→4。 |
| **2. 2077 ≥30 FPS 口径与画质档位** | **以凉/温机短测均帧 ≥30.0 FPS 为主验收口径**；双档并行 | **主档 A（历史延续）**：`1024×768 / Low / FSR2 Performance`（内部 `512×384`，与所有历史 `cd88*` 日志连续对比）。<br>**对照档 B（`caihong` 同构）**：新增 **`1024×724 / Low / FSR2 Quality 3`**（内部 `512×362`，直接同构对标 A750 `caihong v413/v414` 的 `41.78–41.95 FPS`）。<br>仍同步采录 18 分钟连续热态均帧、人群段切片、1% Low 与 P99 作为热稳态防回退护栏，不以凉机分数掩盖热态退化。 |
| **3. 优先支持的游戏生态矩阵** | **全量 ARM64 主线优先**：CP2077 + Minecraft + 3DMark + Geekbench 6 + 原生 Metal 3 大作 + MoltenVK（模拟器 / Dota 2）+ PlayCover iOS ARM64 手游 | Phase 0 先做平板已装应用/缓存只读盘点；优先覆盖 **E1 原生 Metal 3（含 3DMark SNL/WLE、Geekbench 6、生化危机 / 博德之门 3 / 无人深空等）**、**E2 OpenGL-over-Metal（Minecraft）**、**E3 MoltenVK（Dota 2 / Dolphin / PPSSPP / Switch 模拟器）**、**E4 PlayCover iOS ARM64 手游（原神 / 鸣潮 / 星铁等）** 及 **E6 手柄/低延迟音频/Metal HUD**（Rosetta 2 仅作 Phase 0 一条只读边界记录，不占主线资源）。 |
| **4. 压测环境与后台代理控制** | **双环境标签隔离 + 允许自动 `tablet-bench-agents.sh stop`/`restore`** | 默认主对照档案为 **`unplugged-ambient`（不插电、室温自然散热）**，与历史数据严格可比；另支持显式标记 **`cooler-or-ac`（外接散热背夹或固定供电）** 用于硅片极限/峰值摸底，**严禁跨档案混算 A/B**（`cp2077_compare.py` 强制校验标签一致）。脚本启动自动执行 `tablet-bench-agents.sh stop`，`EXIT` 钩子无条件执行 `restore`。 |

---

## 1. 目标与硬件基线

本方案面向小米平板 6S Pro（`sheng`，SM8550 / Adreno 740 @ `680 MHz` / **12 GiB LPDDR5X** / native 4 KiB 页）上的 **macOS 27.3（`26C5035r`）** 镜像，围绕三个可量化目标建立**「测试采集 → 真实日志归因 → 改进落地 → 上机验证 → 持续迭代」**闭环：

1. **全场景 CPU/GPU 资源调度测试闭环**：覆盖桌面 120 Hz 静置/高频交互/后台高负载叠加交互、CPU/内存/UFS 持续调度、GPU 微架构基准、《2077》双档短测+热稳态+P0-1 归因、以及 6 大 ARM64 游戏生态兼容性与性能回归。
2. **根治桌面高负载 / 高操作频率下的偶发卡顿**：针对 Mission Control、Finder 缩放/绿钮全屏/平滑 Resize、毛玻璃拖窗以及后台高 CPU 负载叠加交互，消除 `WindowServer` 主线程提交阻塞与 GPU/CPU 冷唤醒迟滞（目标：120 Hz 命中率 ≥80%、`>16.7 ms` 压至近零、`>33.3 ms == 0`）。
3. **游戏性能跃升与生态落地**：
   - **《赛博朋克 2077》**：在凉/温机短测下，从当前 A740 历史最佳 `19.44 FPS`（`51.4 ms/f`）提升至 **平均 ≥30.0 FPS**（`≤33.3 ms/f`，主档 A `1024×768` 与对照档 B `1024×724` 分别立账），并明显改善人群段切片与 1% Low。
   - **常见游戏生态**：打通 3DMark、Geekbench 6、原生 Metal 3 大作（含修复 `MTLFX` 8×8 网格）、Minecraft、MoltenVK 模拟器 / Dota 2、PlayCover iOS ARM64 手游（ETC2/ASTC/imageblock/iOS GPUFamily）及蓝牙/USB 手柄 + `MTL_HUD_ENABLED=1` + 低延迟音频。

> [!IMPORTANT]
> **上游查重结论（2026-12-17 实核）**：
> - `UniXNU/NativeMetal` 主线于 2026-12-16 刚合入 [**PR #74 (`2728550`)**](https://github.com/UniXNU/NativeMetal/pull/74)（A740/A750 双芯片运行时统一：`wave128`、LICM、`ARGBUF_TP_PTR`、`air_imageblock`、`_gpuUboStageBo`、全无锁 `prepare_batch_impl`、`AtomicBloom128K`、`-O3` PM4、非 WindowServer **`PRI 48R`** 提交执行器）与 [**PR #75 (`9ab2d5a`)**](https://github.com/UniXNU/NativeMetal/pull/75)（桌面 120 Hz 专项：`CAWindowServerDisplay finishExternalUpdate` **`PRI 79R`** 异步提交卸载、`<32K px` `MTLHeap` 回退 `TILE6_3` 消除每 CB 30+ 次 UBWC `BLIT_FILL`/WFI、`heap_root_idle` 快速路径）。**均尚未合入本地 `NativeMetal`（`a883938`）**。
> - `UniXNU/Adreno740` 于 2026-12-16 合入 [**PR #38**](https://github.com/UniXNU/Adreno740/pull/38)（`observe*()` 瞬态 SMMU `StateMismatch` 重试），**尚未合入本地**。
> - `breezeczz/UniXNU-caihong`（SM8650/A750，`v413–v424`）在内核侧落地了 `highRateAnim` GPU 瞬时升频 + IFPC 暂停 + 50 µs 冷唤醒跳频，以及 `uiDeadlineBoost` 1st-tick P/Prime 瞬时升频（`58d3692`、`b8519d5`），且 A750 《2077》在 `1024×724 / Low / FSR2 Q3` 实测达 **`41.78–41.95 FPS`**。

---

## 2. 基于现有运行日志的真实问题定位

以下根因全部提取自本工作区 `UniXNU/out/bench/` 与 `UniXNU/out/nm-perf/` 的实机运行日志及对应源码核对：

| 编号 | 真实日志来源 | 实机观测事实 | 根因定位 | 对应落地 Wave |
|---|---|---|---|---|
| **P1 桌面高频交互主线程阻塞** | `UniXNU/out/nm-perf/cd80c-perf-w23-20261201-152226/drag_t1_disp_diag.txt` | 20,119 次翻转中 `[mfb lag] +1..4+` 占 **32.6%**；`waits>=8ms` 达 **2,196 次（10.9%）**，最长卡顿 **1.19 s**；`Adreno740 Method 21` 均耗 `165.3 µs/submit`，`publish()` 占 **80.7%**。 | `WindowServer` 线程 0 同步串行执行 Rust plan + PM4 emit + Method 21 提交；缩放/全屏动画每 CB 产生 30+ 个 `<32K px` `MTLHeap` UBWC4 `BLIT_FILL` + WFI 屏障（缺 **PR #75**）。 | **Wave 1A**（合入 PR #75）+ **Wave 3**（优化 `publish()`） |
| **P2 桌面冷唤醒与动画调频迟滞** | `UniXNU/out/bench/power-cd88cg11-idle-bs1/samples.txt`、[GpuDcvsPolicy.h](../../../UniXNU-sheng/package/GpuDcvsPolicy.h)、[CpuFreqProbe.cpp](../../../UniXNU-sheng/package/CpuFreqProbe.cpp) | 空闲时 GPU 降 L1（220 MHz）+ IFPC + **`100 ms` 轮询间隔**（`sheng_gpu_dcvs_poll_ms`）；桌面叠加后台应用时 `WindowServer 75.7%`、`cpu3-6 = 91.1°C`、`d1` LMh 压至 `2457/2188 MHz`。 | 缺由 DPU `fence_miss` / GPU `>8 ms` 帧 / 高频 display swaps 触发的 **GPU `highRateAnim` 升频 + IFPC 暂停 + 50 µs 冷唤醒跳频**，也缺 CPU 侧 **1st-tick `uiDeadlineBoost`**（兄弟 P 核冷置 499 MHz 致迁移卡顿）。 | **Wave 1B**（移植至 `UniXNU-sheng`，严守 `__DATA` 预算） |
| **P3 2077 70%+ 帧时为非纯像素填充瓶颈** | `cd88bu-run3`（`1024×768`）vs `cd88bu-run3-hot-1524`（`1524×1016`） | `1024×768` = `18.95 FPS`（`52.8 ms/f`），`1524×1016` = `14.78 FPS`（`67.7 ms/f`）：像素面积 **2.21×** 仅增 **`+14.9 ms`（+28%）**。 | `1024×768` 下纯像素填充仅占 `~12–15 ms/f`，其余 **`~36–39 ms/f`** 耗在 CPU 提交/锁争用/timeshare 衰减、GPU 计算/间接派发、UBWC/DDR 带宽与 `W64` 寄存器压力。 | **Wave 1A + Wave 2** |
| **P4 P0-1 GPU 耗时集中且缺 PR #74 突破** | `cd88bu-run4-p01/p01.txt` & `cd88bv-run4-log/p01.txt`（[parse_nm_prof.py](../../../scripts/nm-perf/parse_nm_prof.py) 实算） | **`SYS+LRZ` 占 45.7–49.6%**（头号 `512×384 mrt=4 fs=32/0i141 W64` 约 `9.75 ms/f`，主 G-buffer 全 `W64`）；**`COMPUTE + CS_IND` 占 38.7–42.4%**（`CS_IND 64x1x1` 约 `5.26 ms/f`、`8x8x1` 约 `3.19 ms/f`）。 | 本地缺 **PR #74** 的 `wave128`、LICM、`ARGBUF_TP_PTR`、`_gpuUboStageBo`、全无锁 `prepare_batch_impl`、`-O3` PM4 及 **`PRI 48R`** 提交线程；旧 P0-1 串行等待致 `gap` 失真，须在 `cd88cg18`（`1c59d40`）重采。 | **阶段 A 重采 + Wave 1A + Wave 2** |
| **P5 热态 LMh 断崖 + 后台风暴 + 内存缺口** | `cd88by-e0-acd-cool`、`cd88cd3-disp3-cp2077-1` `telemetry.txt`、[launchd-disabled-jobs](../../issues/2026-12-10-launchd-disabled-jobs-not-applied.md) | 跑分 87 s 时 `cpu7=92.7–94.3°C`、`gpu=88.0–88.4°C`，LMh 将 `d1` 从 `2803 MHz` 腰斩至 **`1401–1920 MHz`**，人群段跌至 `12.7–13.4 FPS`（P99 `102–111 ms`）；退出期 `ReportCrashService`（60–85%）+ `coresymbolicationd`（42–49%）爆发；11 项 `BootWatchdogPolicy` 禁用项未生效；现网仅 `9.84 GiB`（缺 `632 MiB`）。 | ① `disabled.plist` 被 `launchd` 覆写；② CPU+GPU 争抢 ~11.6 W 散热包络，CPU 先撞 LMh 断崖；③ `mem_bcm` 档位卡滞待 `de1098d` 实证；④ 退出 `libc++abi: mutex lock failed` 引发崩溃风暴。 | **阶段 A（恢复 10.46 GiB + 修 `disabled.plist` + 退出清理）+ Wave 3（联合热控）** |
| **P6 测试流程碎片化与盲区** | [cp2077_matrix.sh](../../../scripts/nm-perf/cp2077_matrix.sh)、[run_nm_120hz_bench.sh](../../../scripts/nm-perf/run_nm_120hz_bench.sh)、[window_drag_bench.js](../../../scripts/nm-perf/window_drag_bench.js) | 各脚本孤立；缺「后台 CPU 负载叠加高频交互」自动化复现；缺 Mission Control / Finder Zoom / Bounds Resize 脚本；缺 `1024×724` 同构对照档与环境档案隔离；缺自动日志归因分类器与多游戏生态探测套件。 | 工具系历史分阶段搭建，尚未整合为全场景编排与自动归因平台。 | **阶段 A/B 落地 `scripts/perf-suite/`** |

---

## 3. A740《2077》凉/温态 ≥30 FPS 定量拆解与双档对标

| 维度 | A750 对照（`caihong` / SM8650） | A740 主档 A（`sheng` 历史延续） | A740 对照档 B（`caihong` 同构） |
|---|---|---|---|
| GPU 峰值与页粒度 | Adreno 750 @ `903 MHz`，HW-VSC CB，native 16 KiB，`14.33 GiB` | Adreno 740 @ **`680 MHz`**（`0.753×` 频率），1× SYSMEM，native 4 KiB，**`10.46 GiB`** | 同左（仅对齐分辨率与 FSR2 档位） |
| 分辨率与 FSR2 设定 | `1024×724` / Low / FSR2 Quality 3（内部 **`512×362`**） | `1024×768` / Low / FSR2 Performance（内部 **`512×384`**，像素多 6%） | **`1024×724` / Low / FSR2 Quality 3**（内部 **`512×362`**，逐像素对齐） |
| 当前 / 参考成绩 | `v206` `29.04 FPS` → `v413/v414` **`41.78–41.95 FPS`**（`23.8 ms/f`） | `cd88bx` **`19.44 FPS`**（`51.4 ms/f`，P99 `101.97 ms`） | Wave 0 首建基线（预计 ~`20.2–20.8 FPS`） |
| 硅片理论上限与目标 | — | 硅片换算上限 ~`29.5–31.8 FPS` → 凉/温态冲击 **≥30.0 FPS** | 硅片换算上限 ~**`30.1–32.6 FPS`** → 凉/温态冲击 **≥30.0 FPS**（`≤33.3 ms/f`） |

```mermaid
flowchart LR
    B0["阶段 A · Wave 0 基线\ncd88cg18 + UEFI 819961e (10.46 GiB)\n档A ~19.5 FPS / 档B 首建基线\n+ 无失真 P0-1 + mem_bcm 实采"] --> W1["阶段 B · Wave 1\n合入 NativeMetal #74/#75 + Adreno740 #38\n+ sheng 桌面瞬时调度 + 清后台风暴\n预计省 9.5–13.5 ms/f"]
    W1 --> R1["Wave 1 里程碑\n凉/温态 24–27 FPS\n桌面高负载卡顿根治"]
    R1 --> W2["Wave 2 · A740 专属编译与 Pass 调优\nPREAMBLE_CONSTS / EARLY_PREAMBLE(非VSC)\nPREDICATION / 12-slot LRZ / Top3 Pass\n预计再省 3.5–5.5 ms/f"]
    W2 --> R2["Wave 2 里程碑\n凉/温态 27–30+ FPS"]
    R2 --> W3["Wave 3 · 热控协同与 4K 内核优化\nmem_bcm 调优 / CPU-GPU 联合热预算防 LMh\npmap 批量回收 / Adreno publish 瘦身\n预计再省 1.5–3.0 ms/f + 人群段抬升"]
    W3 --> R3["主验收达成\n凉/温态均帧 ≥30.0 FPS\n热稳态与 1% Low 同步达标"]
    R3 -. "仅若凉/温态仍 <30 FPS 或需更高热态稳帧" .-> W4["Wave 4 条件支线\nA740 HW-VSC 最小复现攻关\n(默认关闭，全绿前不切换)"]
```

---

## 4. 全场景性能测试与日志采集闭环设计

### 4.1 闭环工作流架构

```mermaid
flowchart TD
    A["1. 统一场景编排器\nsheng_perf_suite.py\n(S1 桌面 / S2 CPU内存 / S3 GPU微测 / S4 2077双档 / S5 生态)"] --> B["2. 标准化前置与单连接采集\nControlMaster SSH + 环境标签(unplugged-ambient / cooler-or-ac)\n自动 tablet-bench-agents.sh stop → 采集 → trap restore"]
    B --> C["3. 自动日志归因引擎\nanalyze_run.py\n对齐 P1DISP01 + frames.csv + samples + P0-1 + ps -M + disp_diag"]
    C --> D{"门禁判定与瓶颈分类"}
    D -- "故障/花屏/回退" --> E["自动标红阻断\n保留原始日志于 UniXNU/out/bench/"]
    D -- "输出 Top 瓶颈" --> F["4. 单变量定向优化\n(NativeMetal / UniXNU-sheng / Adreno740)"]
    F --> G["5. 本机 & macmini 编译与单测\n(ASan/UBSan + __DATA 检查 + 离线审计)"]
    G --> H["6. 用户当次授权后上机 A/B 复测"]
    H --> A
```

### 4.2 六大测试套件规范（S1–S6）

统一入口放在 `scripts/perf-suite/`，底层直接复用 [cp2077_bench.sh](../../../scripts/nm-perf/cp2077_bench.sh)、[cp2077_matrix.sh](../../../scripts/nm-perf/cp2077_matrix.sh)、[run_nm_120hz_bench.sh](../../../scripts/nm-perf/run_nm_120hz_bench.sh)、[nm-gpubench](../../../scripts/nm-gpubench/README.md) 与 [tablet-bench-agents.sh](../../../scripts/nm-perf/tablet-bench-agents.sh)：

| 套件 | 场景与核心用例 | 关键遥测采集 | 验收/调优门禁 |
|---|---|---|---|
| **S1 `desktop_stress`** | ① 静置亮屏 60 s（`bright_save=1/2/3` 对比）<br>② **高频 UI 动画连击**：Mission Control 5 轮切换 + Finder 绿钮缩放/全屏 + Smooth Bounds Resize + 180 步毛玻璃拖窗<br>③ **高负载叠加高频交互（重点复现当前卡顿）**：后台启动 4 线程 CPU 压测（模拟编译/Steam Helper）+ 前台同步跑拖窗/缩放/切屏<br>④ 压测后桌面 `screencapture` 与 `WindowServer` 零错误复核 | `P1DISP01`（帧间隔 P50/P95/P99、120 Hz 命中率、`>8.3`/`>16.7`/`>33.3 ms` 占比）、`[mfb lag]`、`[direct scanout] waits>=8ms`、`WindowServer` Thr0/全线程 `ps -M`、`gov10s`、GPU DCVS/IFPC、`screencapture` | 动画 120 Hz 命中率 ≥80%、`>16.7 ms` 近零、`>33.3 ms == 0`、`WindowServer` 0 报错、`gpu_fault_reset == 0`、截图 0 花屏 |
| **S2 `cpu_mem_sched`** | ① 原生 ARM64 1T / 8T 算力（Geekbench 6 CPU / 7-Zip / 5 min 连续热浸）<br>② `mem_bcm` 档位请求/限幅/失败探测<br>③ 4K 页大内存映射/释放（模拟游戏流式加载 `pmap_remove` 抖动）<br>④ UFS 顺序与并发小块读吞吐 | `kern.unixnu_cpufreq`（`gov10s`、`mem_bcm want/cap/clamps/fails`、L3）、`[thermal lmh]`、电池功率（`mv × ma`）、`vm_stat` | 消除非预期 `mem_bcm` 卡滞；热浸期 `d1`/`d2` 平滑控频，无断崖式跌频 |
| **S3 `gpu_micro`** | 复用 `nm-gpubench`（1K pass fusion、3K 7-pass blur、720p×64 fb-fetch、3K Private vs Linear）+ **新增 3 项针对性微测**：<br>① `<32K px` `MTLHeap` RT 批量分配/渲染（验证 PR #75）<br>② 跨 CB UBO 写后读同步延迟（验证 PR #74 `_gpuUboStageBo`）<br>③ `CS_IND` (`64x1x1`/`8x8x1`) + Tier-2 ArgBuf 计算吞吐（验证 PR #74 `wave128`/`ARGBUF_TP_PTR`） | `CP_ALWAYS_ON_COUNTER` GPU p50/p95、CPU 录制 p50、墙钟 p50、逐像素校验 | 像素错误 `== 0`，量化每项驱动微架构净提速 |
| **S4 `game_cp2077`** | ① **双档案 + 双画质**：<br>&emsp;- 画质 A：`1024×768 / Low / FSR2 Performance`（历史延续）<br>&emsp;- 画质 B：**`1024×724 / Low / FSR2 Quality 3`**（`caihong` 同构对照）<br>&emsp;- 环境标签：`--env-profile unplugged-ambient`（默认）或 `--env-profile cooler-or-ac`（单列不混算）<br>② **计分轮（严禁开剖析）**：起跑 GPU `<50°C`（温差 `≤3°C`）交错 3 轮 A/B + 1 轮 18 min 热态护栏<br>③ **独立剖析轮**：`1c59d40`+ 无串行化 P0-1 抓酒吧（~63 s）+ 人群（~98 s）+ `ps -M`（核验 `PRI 48R`）+ 游戏双截图 | Avg/Min/Max FPS、1% Low、P50/P95/P99、`>33.3ms`/`>50ms`、8 段切片（重点人群 Slice 6）、逐帧排队 vs 执行、逐 pass GPU ms、2 s 频温功耗 | A/B 门槛：FPS ≥+3% 或 P99 ≤-5% 且超噪声；**主目标：凉/温态短测均帧 ≥30.0 FPS**，零故障/零破面 |
| **S5 `game_eco`** | 完整 ARM64 游戏生态矩阵（详见第 5 节）：<br>- **E1 原生 Metal 3**：3DMark（Steel Nomad Light & Wild Life Extreme）、Geekbench 6（Metal 8/8 & CPU 16/16）、原生 Metal 3 大作（生化危机系列 / 博德之门 3 / 无人深空等）<br>- **E2 OpenGL-over-Metal**：Minecraft Java（`1524×1016` 森林 + 20 TPS / MSPT P95）<br>- **E3 MoltenVK**：`vulkaninfo` 能力探测 + Dota 2 / 模拟器（Dolphin / PPSSPP / Switch 模拟器）<br>- **E4 PlayCover iOS ARM64**：ETC2/ASTC/imageblock 探针 + 原神 / 鸣潮 / 星铁等 iOS ARM64 手游<br>- **E6 外设与体验**：蓝牙/USB 手柄（`GameController`）、`MTL_HUD_ENABLED=1`、CoreAudio 低延迟 | 离线 `.metallib` 语料编译通过率、运行时 AIR 错误清单、跑分/FPS/P99、视觉截图、手柄事件、`gpu_fault_reset` | 产出《sheng 游戏生态支持与缺口矩阵》，逐项攻克高频阻塞特性，压测后桌面 0 退化 |
| **S6 `analyze_run.py`** | 自动化多源日志联合分析与瓶颈分类器 | 聚合 S1–S5 全部遥测并执行时间轴对齐与跨组校验（强制拦截画质/环境标签/驱动 CDHash 不一致对比） | 输出 Markdown + JSON 归因报告，自动打标瓶颈类型并推荐下一轮优化动作 |

---

## 5. 常见游戏生态支持专项设计（E1–E4 + E6）

采用**「Phase 0 实机盘点 → 离线 Shader 语料扫描 → API/编译缺口定点补齐 → 上机逐类验收」**策略，避免盲目试错：

| 生态分类 | 目标应用 / 游戏 | 关键技术依赖与已知缺口 | 具体落地与测试方案 |
|---|---|---|---|
| **E1. 基准测试与原生 Metal 3 AAA 游戏** | **3DMark**（Steel Nomad Light & Wild Life Extreme）、**Geekbench 6**（Metal 8/8 & CPU 16/16）、**生化危机系列（RE Village/4/2）**、**博德之门 3**、**无人深空**、**死亡搁浅**等 | ① `MTLFXTemporalScaler`（MetalFX）存在遗留 `8×8` 砖纹网格，直接影响 RE/无人深空/死亡搁浅等强依赖 MetalFX 的作品；<br>② 部分游戏检查 `MTLGPUFamilyApple7/8`、`MTLIndirectCommandBuffer`（ICB）、`MTLCounterSampleBuffer`、纹理格式（如 BC6H/BC7/sRGB/depth-stencil 组合）或特定 AIR intrinsic；<br>③ 3DMark/Geekbench 在 A750 `caihong` PR #74 中已跑通 100% 验收，合入 PR #74 可直接继承绝大部分修复。 | 1. **Wave 1** 合入 PR #74 后立即跑通 **3DMark SNL/WLE + Geekbench 6 Metal 8/8 & CPU 16/16**（建立对标 `caihong` 的跨设备基准）；<br>2. **离线语料扫描**：使用 `eco_probe.py` 扫描目标已装游戏的 `.metallib` / Shader 缓存，按缺失频次补齐 `air-to-nir` intrinsic；<br>3. **Wave 4 根治 `MTLFX` 8×8 网格**，并补齐实测命中的 Metal 3 API 缺口，留存游戏内与压测后桌面截图。 |
| **E2. OpenGL-over-Metal** | **Minecraft Java**（LWJGL）、Factorio、Hollow Knight、Stardew Valley | `sheng` 已实现 `IOAccelSurface` broker + `AppleMetalOpenGLRenderer`（历史森林 79–83 FPS / 天际 115 FPS）；合入 PR #74/#75 需防回归并检验帧稳态。 | 将 Minecraft `1524×1016` 森林场景（含 20 TPS / MSPT P95 / 1% Low）纳入 S5 自动化回归脚本。 |
| **E3. Vulkan / MoltenVK 游戏与模拟器** | **Dota 2（Vulkan）**、**Dolphin**、**PPSSPP**、**Ryujinx / Eden / Azahar**、**VulkanMod（MC）**、RetroArch | MoltenVK 强依赖 `MTLArgumentBuffersTier2`、Push Constants / UBO、`MTLIndirectCommandBuffer`、`bufferDeviceAddress`、Storage Images（`read_write` 纹理与原子操作）、`ETC2/ASTC`（PR #71 已合）、`depthClipMode`、Tessellation 与 `primitiveRestart`。 | 1. 编写 `moltenvk_probe` 输出 `vulkaninfo` 能力差异表；<br>2. 优先验证 **PPSSPP / Dolphin**（轻量低风险）与 **Dota 2 / Switch 模拟器**（重度 Shader/ICB 覆盖），按日志补齐 `NativeMetal` 与 `air-to-nir` 阻塞点。 |
| **E4. PlayCover iOS / iPadOS ARM64 手游** | **原神**、**鸣潮**、**崩坏：星穹铁道**、**绝区零**等（经 PlayCover / ARM64 IPA） | ① PR #71 已合入 `ETC2/ASTC/PVRTC1`，PR #74 已引入 `air_imageblock.inc`（Tile Shader / Imageblock）与双芯片 `iOS GPUFamily` 运行时门控；<br>② 须核验 A740 上 `iOS GPUFamily` 门控默认值、Memoryless RenderTarget 行为、`supportsTileShaders` 及键鼠/手柄映射兼容性（参考本地已有 `LLM-Docs/m2v/UKE_GENSHIN_UPSTREAM_REVIEW.md`）。 | 1. 运行 ETC2/ASTC/Imageblock 硬件微测探针；<br>2. 核对并放开 A740 安全的 `iOS GPUFamily` / Imageblock 路径；<br>3. 在 PlayCover 环境下实机验证代表性手游登录、大世界渲染截图与帧率稳态。 |
| **E6. 游戏外设、HUD 与低延迟体验** | 蓝牙/USB 手柄（Xbox / DualSense / Switch Pro）、`MTL_HUD_ENABLED=1`、CoreAudio 低延迟 | PR #71 已具备 FramePacing HUD；`UniXNU-sheng#182`（~18 ms RT 音频）已开 PR 尚待评估合入；后台 `Steam Helper` 在日志中占 30–50% CPU。 | 1. 验证 `GameController.framework` 手柄输入与零断连；<br>2. 验证 `MTL_HUD_ENABLED=1` 叠层显示无伪影；<br>3. Wave 3 评估合入低延迟音频，压测/游戏启动脚本按需限流或暂关非关键代理。 |

---

## 6. 「先 A 后 B」分阶段实施路线（Phase 0A → Wave 4）

### 阶段 A（Phase 0A）：现有镜像就绪、止血与 Wave 0 干净基线
> 所有平板写入/重启/SSH 采集均先获用户当次授权。

1. **同步 `cd88cg18` 载荷并实机验证 `UEFI-sheng 819961e`**：
   - 按 `HANDOFF.md` 在 Windows 11 运行 `1-Update-MacOS-Payloads-cd88cg18.bat`（同步 `38,166,280 B` `kernel.macho.gpuaddon` 与 `82,524 B` `wn8030_mcu.bin`），单次 `fastboot boot UEFI-sheng.img (819961e)` 验证磁吸键盘菜单 + `hw.memsize ≈ 10.46 GiB`（`+632 MiB`）+ 7 项日用修复。
2. **现场只读排查 3 项关键信息**：
   - ① 按 [2026-12-10-launchd-disabled-jobs-not-applied.md](../../issues/2026-12-10-launchd-disabled-jobs-not-applied.md) 核查开机前后 `disabled.plist` 与 `daemon.log`，定位覆写源；
   - ② 只读盘点平板已安装的游戏与基准工具（`/Applications`、`~/Applications`、Steam 库、PlayCover、3DMark、Geekbench 等）+ 顺带一条只读命令记录 `arch -x86_64` / `oahd` 边界；
   - ③ 确认 `UserSettings.json.bench-1024x724-caihong` 配置模板（对齐 `1024×724 / Low / FSR2 Quality 3`）。
3. **本机先落地 `scripts/perf-suite/` 核心编排与归因工具 + 升级 `cp2077_bench.sh`/`cp2077_matrix.sh`**（含双档画质、环境档案标签隔离、`tablet-bench-agents.sh stop/restore`、`ps -M` 采集、修复退出防 `ReportCrashService` 崩溃噪声，且通过全套主机 `unittest`）。
4. **上机采集 Wave 0 干净基线（`cd88cg18`）**：
   - 跑 S1（桌面静置 `gov10s` + 高频 UI 动画 + 4 线程高负载叠加拖窗/缩放）→ 拿到**桌面卡顿真实基线**；
   - 跑 S4（`unplugged-ambient` 下档 A `1024×768` + 档 B `1024×724` 凉/温短测 3 轮 + 18 min 热态 + **新版无串行化 P0-1 酒吧/人群双剖析** + `mem_bcm want/cap/clamps/fails` 采样）→ 拿到**真实 GPU 空闲/排队/Pass 归因基线**；
   - 跑 S3 `nm-gpubench` + S5 已装生态基线；
   - 用 `analyze_run.py` 输出 **Wave 0 归因报告**，锁定 Wave 1–3 精确目标。

---

### 阶段 B · Wave 1（核心突破：上游 `NativeMetal #74/#75` + `Adreno740 #38` + `sheng` 桌面瞬时调度）

1. **`NativeMetal` 融合上游 `PR #74 (2728550)` + `PR #75 (9ab2d5a)`**：
   - 将本地 3 项独有提交（`1c59d40` 无串行化 P0-1 帧关联、`2284059` VFX/Weather AIR、`a883938` 多级 mip `TILED_6_3` D/S + compute-only `MTLHeap` `TILED_6_3` 保护）干净重放到 `upstream/main @ 9ab2d5a` 之上；
   - 核对 A740 运行时默认：开启 `wave128` / LICM / `ARGBUF_TP_PTR` / `air_imageblock` / `_gpuUboStageBo` / 全无锁 `prepare_batch_impl` / `AtomicBloom128K` / `-O3` PM4 / 非 WindowServer **`PRI 48R`** 提交执行器 / PR #75 **`finishExternalUpdate` PRI 79R 异步卸载 + `<32K px` `TILE6_3` + `heap_root_idle`**，并保留本地已验证的 **A740 12 槽 LRZ**（防 PR #74 默设 8 槽回退）；
   - 在 `macmini` 跑全量 C++/Rust/ObjC 编译与单测。
2. **合入 `Adreno740 PR #38`**：`observe*()` 瞬态 SMMU `StateMismatch` 重试。
3. **`UniXNU-sheng` 桌面高频交互瞬时调度 + `disabled.plist` 根治**：
   - **`GpuDcvsPolicy.h` / `GpuPowerProbe.cpp`**：新增 `highRateAnim` / `activeDisplaySwaps` GPU 瞬时升频（L6 550 / L7 615 MHz）+ 活跃动画暂停 IFPC + `CP_RB_WPTR` 50 µs 冷唤醒跳频（`<75°C`），彻底消除 100 ms 空闲轮询迟滞与动画首帧 `>16/33 ms` 卡顿；静止桌面 200–400 ms 后照常回落 L1 + IFPC；
   - **`CpuFreqSnapshot.h` / `CpuFreqProbe.cpp`**：新增 DPU `fence_miss` / GPU `>8 ms` 驱动的 **250 ms `uiDeadlineBoost`**：1st-tick 瞬时绕过 EWMA 与 `bright_save=3` 突发过滤（忙 P 核 ≥85%）、兄弟 P 核 ≥58% 温热保底（防 `WindowServer`/`_rtSubmitExecutor` 迁移至冷核）、忙 E 核 70% 保底；
   - **`BootWatchdogPolicy.c`**：按阶段 A 实测结论根治 `disabled.plist` 覆写问题；
   - **严格守住 `__DATA` 预算（当前仅余 `+120 B`）**：只读阈值全放 `__DATA_CONST,__const`，动态状态打包进既有结构体并用位掩码控制字，通过 `kernel-segment-slack.py` 确认余量 `≥ 64 B`。
4. **构建新镜像并在用户授权后上机 A/B 验收 Wave 1**：
   - 对比 Wave 0：验证桌面高负载高频交互卡顿大幅消除（S1），验证 2077 跃升至 ~**24–27 FPS**（S4 档 A/B），并首次跑通 **3DMark SNL/WLE + Geekbench 6 Metal/CPU**（S5 E1）。

---

### 阶段 B · Wave 2（A740 专属编译参数与 Top Pass 深度调优 — 冲击 ≥30 FPS）

基于 Wave 1 后新版无串行化 P0-1 归因表，单变量 A/B 逐项验证：
1. **A740 门控编译器开关隔离实测**：
   - `NM_AIR_ENABLE_A740_PREAMBLE_CONSTS=1`（Preamble 常量提升）；
   - `NM_AIR_A740_EARLY_PREAMBLE=1`（仅在无 HW-VSC 的 1× SYSMEM 下隔离验证，严格零故障与多场景截图门禁）；
   - `NM_AIR_ENABLE_PREDICATION=1`（IR3 谓词化降分支分歧）；
   - 核查 Top 5 重型 shader 的 `W64 → W128` 转化率与 `pvtmem` spill，针对滞留 `W64` 的 G-buffer/计算 shader 定向调优寄存器压力。
2. **攻克 Wave 1 后 P0-1 排名前 3 的剩余重 Pass**：
   - `SYS+LRZ` G-buffer：`gl_FragDepth` 后丢失 LRZ 语义保活、单 pass 合法合路与冗余 load/store 裁剪；
   - `COMPUTE / CS_IND`：基于 `cpu_submit_us` vs `gpu_ts` 定位间接参数等待、冗余 UCHE/WFI 屏障与 `INDIRECT_READ` 精细化；
   - `BLIT / CLEAR`：核对 A740 寄存器手册后评估安全适配硬件通用清屏路径。

---

### 阶段 B · Wave 3（CPU/GPU 联合热预算、内存带宽与 4K XNU 调度 — 锁定 ≥30 FPS 并稳住热态/人群段）

1. **`mem_bcm` 与 L3 带宽治理**：依据 Wave 0/1 `want/cap/clamps/fails` 实测数据修复 Tier 2 潜在卡滞/失败，保障 DDR/LLCC 高带宽供给。
2. **CPU-GPU 联合热预算协同（消除 94°C LMh 断崖腰斩）**：在持续游戏负载下当 `cpuss`/`cpu7` 逼近 LMh 线（~`86–88°C`）时，平滑温和控顶过冲涡轮档位（保 `d1`/`d2` 处于高效甜点区而非撞 94°C 被硬件腰斩至 `1.40 GHz`），叠加温和 GPU DCVS 让步保护人群段 1% Low 与热态帧率。
3. **4K 内核与提交/音频热路径瘦身**：
   - 评估移植 `opd2404-pmap-remove-batch.patch` 思路减少 native 4K 页 TLB shootdown 开销；
   - 审计 `Adreno740` `publish()`（占 Method 21 80.7%）及上游 `#31`/`#35`；
   - 评估合入 `UniXNU-sheng#182`（~18 ms RT 低延迟 CoreAudio）。

---

### 阶段 B · Wave 4（游戏生态全面扩容 & 条件触发 A740 HW-VSC 研究 & 上游同步）

1. **生态全面落地（E1–E4 + E6）**：
   - 修复 `MTLFX` 8×8 网格伪影 → 实测原生 Metal 3 大作（RE / 博德之门 3 / 无人深空等）；
   - 按 `eco_probe.py` 离线 `.metallib` 语料扫描排行补齐高频缺失 AIR intrinsic / Metal 3 能力；
   - 完成 **MoltenVK（`vulkaninfo` + 模拟器 / Dota 2）**、**PlayCover iOS ARM64 手游（ETC2/ASTC/imageblock/iOS GPUFamily）**、**Minecraft** 与 **手柄 / `MTL_HUD`** 全套上机验收并留存视觉截图。
2. **A740 HW-VSC 独立研究支线（条件触发）**：仅当 Wave 1–3 收口后凉/温态仍未达 `≥30.0 FPS` 或需进一步提升热态能效时启动；基于 PR #74 新 VSC 伪寄存器 + stripped `BinningVS` 做最小复现攻关，全绿前绝不默认开启。
3. **上游回馈与 `LLM-Docs` 同步**：经用户批准后，按专题分支整理已实机验证的通用改动（设备仓必过 `porting-record.py check`），同步向 `UniXNU/LLM-Docs` 提文档 PR，全程严禁 AI 署名。

---

## 7. 拟改动的组件与文件清单

### 7.1 测试框架与自动归因工具（本工作区 `scripts/`）
- #### [NEW] `scripts/perf-suite/sheng_perf_suite.py`
  统一场景编排入口（`--suite desktop|cpu|gpu|cp2077|eco|all`、`--env-profile unplugged-ambient|cooler-or-ac`、`--preset a-768|b-724|both`、`--dry-run`、`--compare A B`），封装单连接 `ControlMaster` SSH、自动 `tablet-bench-agents.sh stop` + `EXIT` 强制 `restore`，原始日志隔离存至 `UniXNU/out/bench/`。
- #### [NEW] `scripts/perf-suite/desktop_interaction_bench.js`
  在 [window_drag_bench.js](../../../scripts/nm-perf/window_drag_bench.js) 基础上新增 Mission Control 5 轮连击、Finder 缩放/绿钮全屏、平滑 Bounds Resize，以及后台 4 线程 CPU 压测叠加器（高负载高频交互复现）。
- #### [NEW] `scripts/perf-suite/analyze_run.py`
  联合解析 `frames.csv`、`samples.txt`、`p01-*.txt`、`p1disp01.bin`、`disp_diag`、`cpufreq`、`ps -M` 与 `WindowServer` 日志，强制校验环境档案/画质/CDHash 一致性，输出自动瓶颈分类与 A/B 门禁报告。
- #### [NEW] `scripts/perf-suite/eco_probe.py`
  ① 平板已装游戏与工具只读盘点；② 离线 `.metallib` 着色器批量编译扫描（输出缺失 AIR intrinsic 排行）；③ 上机只读探测（`vulkaninfo`/MoltenVK、ETC2/ASTC/Imageblock、手柄、`MTL_HUD`、Rosetta 2 边界记录）。
- #### [MODIFY] [cp2077_bench.sh](../../../scripts/nm-perf/cp2077_bench.sh)、[cp2077_matrix.sh](../../../scripts/nm-perf/cp2077_matrix.sh)、[cp2077_compare.py](../../../scripts/nm-perf/cp2077_compare.py)
  新增 `--preset 1024x768|1024x724-q3`、`--env-profile unplugged-ambient|cooler-or-ac`、`--manage-agents`（自动 `stop`/`restore`）、`ps -M` 提交线程优先级采样（核验 `PRI 48R`）、退出防崩溃噪声处理与自动游戏截屏；`cp2077_compare.py` 强制禁止跨环境档案/跨画质档混算。
- #### [MODIFY] [nm_gpubench.mm](../../../scripts/nm-gpubench/nm_gpubench.mm)
  新增 `<32K px` `MTLHeap` RT、跨 CB UBO 同步、`CS_IND` + Tier-2 ArgBuf 三项微基准。
- #### [NEW] `scripts/tests/test_perf_suite.py`
  覆盖编排 dry-run、双档与环境档案隔离校验、自动归因分类器与 `tablet-bench-agents` 启停钩子的 `unittest` 套件。

### 7.2 原生图形驱动栈（`NativeMetal/`）
- #### [MODIFY] `NativeMetal/`（基于 `upstream/main @ 9ab2d5a`［PR #74 + #75］重放本地 `1c59d40`、`2284059`、`a883938`）
  - `cpp/air-to-nir/src/{air_to_nir.cpp, ir3_pipeline.cpp, air_metadata.cpp, air_imageblock.inc}`
  - `cpp/pm4-a740/src/{emitter.cpp, gmem_a740.cpp, sysmem_3d.cpp, descriptors_a740.cpp, ubwc_a740.cpp, ib_writer.cpp}`（核实保留 A740 12 槽 LRZ）
  - `rust/{metal-plan, native-metal-v2-ffi, backend-xnu-adreno}/src/*.rs`（保留无串行化 `prof.rs`）
  - `objc/NativeAdrenoMetalV2/NativeAdrenoMetalV2.mm`（保留 compute-only `MTLHeap` `TILED_6_3` 保护；Wave 4 修复 `MTLFX` 8×8 网格与高频游戏生态 API）

### 7.3 内核、GPU KMD 与板级调度（`UniXNU/`、`Adreno740/`、`UniXNU-sheng/`）
- #### [MODIFY] `UniXNU/drivers/Adreno740/NativeAdrenoVm.cpp`（合入 `Adreno740 PR #38`，Wave 3 审计 `publish()`）
- #### [MODIFY] [GpuDcvsPolicy.h](../../../UniXNU-sheng/package/GpuDcvsPolicy.h) & [GpuPowerProbe.cpp](../../../UniXNU-sheng/package/GpuPowerProbe.cpp)（`highRateAnim` + IFPC 暂停 + 50 µs 冷唤醒跳频 + Wave 3 联合热控）
- #### [MODIFY] [CpuFreqSnapshot.h](../../../UniXNU-sheng/package/CpuFreqSnapshot.h) & [CpuFreqProbe.cpp](../../../UniXNU-sheng/package/CpuFreqProbe.cpp)（`uiDeadlineBoost` 1st-tick P/Prime 升频 + 兄弟 P 核 ≥58% 温热 + Wave 3 `mem_bcm` 与温和抗 LMh）
- #### [MODIFY] `UniXNU-sheng/package/BootWatchdogPolicy.c`（阶段 A 定因后根治 `disabled.plist` 覆写）
- #### [MODIFY] `UniXNU/profiles/os/macos-27.3-26C5035r/patches/xnu/`（Wave 3 按实测评估 4K `pmap_remove` 批量刷新）

---

## 8. 验证计划与硬性验收门槛

### 8.1 本机与 `macmini` 自动化验证（重算力任务一律卸载至 `macmini`）
1. **工作区测试框架（本机）**：
   ```
   python3 -I -B -m unittest discover -s scripts/tests -p 'test_*.py'
   zsh -n scripts/nm-perf/cp2077_bench.sh scripts/nm-perf/cp2077_matrix.sh scripts/build-image-variants.sh
   ```
2. **`NativeMetal` 全量编译与单测（`ssh menghuan@macmini`）**：
   - `verify_schemas.py`、`schema_layout_test`
   - `test_air_v6_unit`（实 Mesa，ASan/UBSan `-Werror`）与 `test_corpus_parse`（含 VFX/Weather 与游戏生态语料）
   - `pm4_a740_test`（ASan/UBSan）
   - Cargo `metal-plan` 与 `native-metal-v2-ffi`（Rust 1.99.1）
   - `nmv2_objc_runtime_test`（`-O2 -fno-exceptions -fno-objc-exceptions -Werror`，零异常 stub）
3. **`UniXNU-sheng` 与 `Adreno740` 主机测试及段预算检查**：
   - `check-cpufreq-snapshot-host.py`（含新增 `uiDeadlineBoost` 用例，ASan/UBSan）
   - `gpu_dcvs_policy_host`（含新增 `highRateAnim`/冷唤醒/联合热控用例，ASan/UBSan）
   - `Adreno740` `test_vm` + `test_submit`（ASan/UBSan）
   - 真实 XNU `-Werror` 编译 + `python3 scripts/kernel-segment-slack.py`（强制 `__DATA` 余量 `≥ 64 B`）+ `check-kernel-archive-flags.py` + 离线镜像 trustcache/CDHash 审计

### 8.2 上机实测验收门槛（每次 `fastboot` / SSH 操作须获用户当次授权）
- **硬件安全与稳定性红线**：
  - 不切换槽位 `b`；`slot-retry-count:a <= 4` 时先 `fastboot set_active a`；不刷 `userdata`；
  - 全程 `gpu_fault_reset == 0`、`ContextFaultCount == 0`、零 SMMU fault、零系统 panic/静默复位；
  - `WindowServer` 零命令缓冲区完成失败日志；
  - 桌面、Mission Control、Finder 缩放、2077 室内/室外、3DMark、游戏生态及压测后桌面均通过 `screencapture` 视觉核验，零花屏与残留污染。
- **定量性能验收**：
  - **桌面高负载高频交互（S1）**：120 Hz 命中率 ≥80%、`>16.7 ms` 接近 0、`>33.3 ms == 0`，静态桌面待机功耗不回退；
  - **A/B 单步合入门槛（S4）**：同画质档、同环境标签（默认 `unplugged-ambient`）、起跑温差 `≤3°C` 交错 ≥3 轮，平均 FPS **≥+3%** 或 P99 **≤-5%** 且超过组内波动；
  - **2077 终极目标**：凉/温机短测均帧达成 **≥30.0 FPS**（档 A `1024×768` 与档 B `1024×724 / FSR2 Q3` 分别独立汇报，同时诚实汇报 18 分钟热态均帧、人群段切片与 1% Low）；
  - **生态验收（S5）**：3DMark SNL/WLE、Geekbench 6 Metal 8/8 & CPU 16/16、Minecraft、至少 1 款原生 Metal 3 大作、1 款 MoltenVK 应用/模拟器、1 款 PlayCover iOS ARM64 手游及手柄 + `MTL_HUD` 跑通并归档实测报告与截屏。

---

## 9. 下一步行动（审批后立即启动）

审批通过本 v2 方案后，将立即按「先 A 后 B」展开执行：
1. **持久化设计文档**至 `docs/superpowers/plans/2026-12-17-sheng-perf-suite-desktop-cp2077-30fps-ecosystem-plan.md` 并存档 commit；
2. **先执行阶段 A（Wave 0）**：在主机落地 `scripts/perf-suite/` 与升级后的双档/环境标签 `cp2077_bench.sh`/`cp2077_matrix.sh`/`cp2077_compare.py`（通过全部本地 `unittest`）；同时配合平板完成 `cd88cg18` 载荷同步与 `UEFI-sheng 819961e` 启动验证，做 `disabled.plist` 与已装游戏只读盘点，采集干净的 Wave 0 基线；
3. **转入阶段 B（Wave 1→4）**：按 Wave 0 真实数据驱动 `NativeMetal PR #74/#75` + `Adreno740 PR #38` + `UniXNU-sheng` 瞬时调度整合、上机 A/B 实测与逐波调优。
