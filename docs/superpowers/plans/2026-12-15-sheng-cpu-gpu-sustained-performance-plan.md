# sheng CPU / GPU 持续性能优化方案

日期：2026-12-15  
状态：待执行（本文只记录设计与验收条件，未改代码；Not run on hardware）

## 0. 基线与目标

- 设备：小米平板 6S Pro（sheng / SM8550 / Adreno 740），macOS 27.3。面向游戏热机帧率和长尾帧时间，兼顾原生 CPU 任务及桌面交互。不改电压、不超频、不关闭硬件温控。
- 本地计划基线：工作区 `b9af0fa`、`UniXNU-sheng b713d0b`、`UniXNU 0e796454`、`GopFramebuffer 2436f5d`。开跑前再记录实际镜像、驱动 SHA、boot args 和策略开关，不用本地 HEAD 代替镜像版本。
- [交接记录](../../../HANDOFF.md) 中，旧版《赛博朋克 2077》凉机样本为 **19.44 FPS**，部分热机样本为 **16–18 FPS**。版本、起跑温度及开关并不完全一致，不能据此计算某项优化的收益，也不能把 19.44 当作 `cd88cg14` 成绩。旧日志确实记录了 LMh 压频以及 GPU 到 680 MHz 仍未吃满的情况。
- `cd88cg14-safe` 先做显示与合盖唤醒回归；若未通过，保持已实机验证的镜像作为对照。基准和真机操作都须获得用户当次同意，不刷写、不更改活动槽位。

## 1. Wave 0：复现热机基线

- 使用 [cp2077_bench.sh](../../../scripts/nm-perf/cp2077_bench.sh)，固定 `1024×768 / Low / FSR2 Performance`、全屏、亮度、刷新率及电池档。关闭动态壁纸和活动监视器，开机后台任务结束后再开始。每轮记录室温、电量、充电状态及起跑 CPU/GPU/电池温度；短测以 GPU <50 °C 为参考条件，A/B 必须匹配起跑温度。
- 每组 **3 次短测 + 1 次 15–20 分钟连续负载**；短测交错跑 A/B，以中位数和组内波动衡量。连续负载可用相同的 benchmark 路线循环，保存最后几分钟的结果。不要用刚开机、锁屏动画活跃或快充后热浸的结果与凉机比较。
- 正式计分不开剖析日志；另跑诊断轮对齐 CPU 提交、GPU 执行、fence 与 present。用现有 `kern.unixnu_cpufreq`、`kern.unixnu_disp_diag` 与电池诊断采集数据；持续采样复用一个连接，避免反复 SSH 握手干扰频率。
- 每轮保留：平均 FPS、1% Low、P95/P99 帧时间、后段帧率，CPU d1/d2 实际频率和 LMh 状态、GPU 利用率与频点、`therm_cap` 增量、`mem_bcm`、温度和整机功耗。原始日志留本机，不入 Git。

## 2. Wave 1：按证据选择 CPU 或 GPU 路线

| 现象 | 优先排查 | 实验做法 |
|---|---|---|
| 热机大核先掉频，随后 GPU 出现空档 | CPU 与 GPU 的共享热预算 | 查 `UniXNU-sheng/package/CpuFreqProbe.cpp` 的内存投票路径，分别记录请求档、限制档、实际生效档及失败计数。先确认历史 Tier 2 卡住问题是否仍存在；若复现，只改内存档位策略做 A/B，再独立评估 `cpufreq-anti-lmh`，不同时改。 |
| 降分辨率收益很小，且 GPU 队列有空档 | CPU 提交、fence 等待、present 或其他非渲染开销 | 用 NativeMetal 现有诊断对齐时间线，找最常见的空档来源。先减少已证实的冗余提交/等待，不改全局调度。 |
| 降分辨率显著提帧，且 GPU 持续忙 | GPU 执行或内存带宽 | 找最贵的几个 pass，记录 GPU 时间、读写带宽（有计数器时）及同步次数。一次只对一类 pass 做 SYSMEM/GMEM 对照，保留视觉正确性检查。A740 的 1× SYSMEM 已有默认路径，不当作尚未实施的新优化。 |

同时补跑同一份原生 arm64 工作负载的 1 线程和 8 线程版本，并做桌面滚动/拖窗与触控对照。A740 HW‑VSC 维持关闭；此前已有静默硬复位记录，不纳入常规性能矩阵。参考：[Apple Metal 工作负载分析](https://developer.apple.com/documentation/Xcode/Analyzing-your-Metal-workload)、[Mesa Freedreno / Turnip](https://docs.mesa3d.org/drivers/freedreno.html)。

## 3. 验收与回退

- **第一轮交付：一份同条件基线 + 一个由数据指向的改动。** 如没找到可复现瓶颈，只交付基线、证据和下一轮实验，不凭单次成绩改默认值。
- 候选收益门槛：热机平均 FPS 提升 **≥3% 且超过基线组内波动**，或 P99 帧时间下降 **≥5% 且超过基线组内波动**。另一项指标不得明显回退；同时报告功耗与温度，不用凉机高分掩盖后段掉帧。
- 功能门槛：无新增黑屏、闪烁、GPU hang、SMMU fault 或复位，原生 CPU 和桌面交互不出现可复现回退。任何一次异常立即停止该候选，回退到已验证镜像或关闭单项开关。
- 本轮完成后再记录镜像、源码版本、每轮结果和保留/回退理由。先稳住热机表现，再冲击 20 FPS。

前序：[20 FPS 联合优化](2026-12-10-sheng-20fps-kernel-and-nm-opt-plan.md) · [热量与调参](2026-12-10-cd88bx-heat-and-wave3b-tuning.md) · [Wave C](2026-12-12-sheng-power-game-wave-c.md)。
