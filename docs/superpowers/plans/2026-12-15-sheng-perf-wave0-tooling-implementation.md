# sheng 性能 Wave 0 测量工具与诊断 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把两篇 2026-12-15 性能方案里不依赖实测数据就能做的部分落成代码：Wave 0 的同条件基线/A-B 测量工具、`mem_bcm` 档位诊断、剖析的帧关联字段。

**Architecture:** 工作区 `scripts/nm-perf/` 加三个只用标准库的 Python 解析器（逐帧指标、组间对比与门槛、P0-1 归因）和两份 zsh 驱动（单轮基准升级、A/B 矩阵）。`UniXNU-sheng` 在 `kern.unixnu_cpufreq` 的 `mem_bcm` 行末追加请求档/限制档/限档次数/失败次数。NativeMetal 在 P0-1 每个 submit 行末追加 present 数、CPU 提交/完成时刻和 GPU 原始时间戳。三处都只加观测，不改任何默认策略。

**Tech Stack:** Python 3 标准库 + `unittest`；zsh；C++（XNU 板级代码，主机测试 `scripts/check-cpufreq-snapshot-host.py`）；Rust（`metal-plan`、`native-metal-v2-ffi`）。

**Spec:** [持续性能方案](2026-12-15-sheng-cpu-gpu-sustained-performance-plan.md)、[2077 接近 30 FPS 方案](2026-12-15-sheng-a740-cp2077-30fps-plan.md)

## Global Constraints

- 不改电压、不超频、不关闭硬件温控；不切换任何默认值（HW‑VSC 维持关闭，1× SYSMEM 维持现状）。
- 正式计分不开剖析；剖析另跑，`--prof-at` 每次 100 submits。
- 原始日志只进 Git 忽略的 `UniXNU/out/bench/`；仓库只收去标识化汇总，不出现 IP、账号、芯片号。
- 候选门槛：热机平均 FPS 提升 **≥3% 且超过基线组内波动**，或 P99 帧时间下降 **≥5% 且超过基线组内波动**；另一项不得明显回退。
- 每组 **3 次短测 + 1 次 15–20 分钟连续负载**；短测交错 A/B，A/B 起跑温度须匹配；短测以 GPU <50 °C 为参考。
- 指标：平均 FPS、1% Low、P95/P99、后段帧率、>33.3 ms / >50 ms 帧占比、人群段切片。
- 持续采样复用一个 SSH 连接。
- 平板上的任何运行都要用户当次同意；本计划只做主机侧，硬件项写 "Not run on hardware"。
- 提交说明英文 `type(scope): subject`，不带 AI 署名；逐个 `git add` 文件。
- Python 只用标准库；测试用 `python3 -I -B -m unittest discover -s scripts/tests -v`。
- 重编译（Rust crate、内核）按全局规范放 Mac mini `~/remote-work/<项目>/`，每个 worktree 单独 `CARGO_TARGET_DIR`。

## Review Focus

1. 被中断或没出结果的轮（无 `frames.csv`）混进对比组 → 对比脚本应跳过并在报告里列出，不得当 0 FPS 计算。
2. 每组少于 3 轮 → 判定为 `insufficient`，不给通过结论。
3. A/B 起跑 GPU 温度中位数差 >3 °C → 判定为 `inconclusive (start temp)`，不给通过结论。
4. 旧格式 P0-1 转储（没有 `present=`/`cpu_submit_us=`）→ 归因照常出，帧关联项标 `missing`，不报错。
5. 多个 `--prof-at` 时第二次触发覆盖第一次的转储 → 每次触发前先把上一份改名收走。

---

### Task 1: 逐帧指标扩展

**Files:**
- Modify: `scripts/nm-perf/parse_cp2077_frames.py`
- Test: `scripts/tests/test_cp2077_perf_tools.py`

**Interfaces:**
- Produces: `summarise(directory, windows=()) -> dict`，在现有键之外新增 `over33_pct`、`over50_pct`（帧时间严格大于 33.3 / 50.0 ms 的帧占比，百分数两位小数）、`tail_fps`（按帧数最后 25% 的平均 FPS，一位小数）、`windows`（每个 `(start_s, end_s)` 一项：`{'start_s','end_s','frames','fps','p99_ms','over50_pct'}`，时间按帧时间累加从 0 开始）。CLI 新增可重复的 `--window A:B`。

- [ ] **Step 1:** 写 `test_frame_budget_fractions`：10 帧 `[40]*6 + [20, 34, 51, 60]` → `over33_pct == 90.0`、`over50_pct == 20.0`、`tail_fps` 为最后 2 帧（`[51, 60]`，floor(10*0.25)=2）的 `round(2000/111, 1) == 18.0`。写 `test_time_window_slice`：`windows=[(0, 0.1)]` 只含累计时间落在 [0,0.1) s 的帧。写 `test_legacy_line_unchanged`：原有一行输出的前缀不变（旧日志解析依赖它）。
- [ ] **Step 2:** 运行，确认失败。
- [ ] **Step 3:** 实现；一行输出末尾追加 `, >33.3ms X%, >50ms Y%, tail Z FPS`，有窗口时每个窗口另起一行。
- [ ] **Step 4:** 运行通过；对 `UniXNU/out/bench/cd88bx-span1-sysmem1x` 跑一次，旧字段与 HANDOFF 记录（19.44 / P99 101.97）一致。
- [ ] **Step 5:** Commit `feat(nm-perf): add frame budget fractions, tail FPS and time windows to the CP2077 parser`

### Task 2: 组间对比与门槛

**Files:**
- Create: `scripts/nm-perf/cp2077_compare.py`
- Test: `scripts/tests/test_cp2077_perf_tools.py`

**Interfaces:**
- Consumes: `parse_cp2077_frames.summarise`。
- Produces: `read_start_temps(run_dir) -> dict`（从 `telemetry.txt` 的 `== PRE` 段 `[thermal]` 行取 `gpu`、`cpu7` 当前值，`battery:` 行 `temp=3850` 取 /100 °C，缺失为 `None`）；`group_stats(run_dirs) -> dict`（每个指标 `{'median','min','max','spread'}`，外加 `runs`、`skipped`）；`verdict(base, cand) -> dict`（`{'result': 'pass'|'fail'|'insufficient'|'inconclusive (start temp)', 'reasons': [...]}`）。CLI：`cp2077_compare.py --group NAME=DIR[,DIR...] ... [--json]`，第一个组是基线，输出 Markdown 表（只含指标与标签）。

- [ ] **Step 1:** 测试：`test_fps_gate_needs_3pct_and_noise`（基线 FPS [19.0,19.2,19.4]，候选 [19.9,20.0,20.1] → pass；候选 [19.5,19.6,19.7] → fail，+2.1% 不足 3%）；`test_p99_gate`（P99 下降 6% 且超过基线 spread → pass）；`test_other_metric_regression_blocks`（FPS 过门槛但 P99 变差超过基线 spread → fail）；`test_insufficient_runs`；`test_start_temp_mismatch`；`test_missing_frames_skipped`（无 `frames.csv` 的目录进 `skipped`）。
- [ ] **Step 2:** 运行，确认失败。
- [ ] **Step 3:** 实现。"明显回退"定义为变差幅度大于基线 spread 且大于 2%。
- [ ] **Step 4:** 运行通过。
- [ ] **Step 5:** Commit `feat(nm-perf): add CP2077 A/B comparison with the sustained-plan acceptance gates`

### Task 3: P0-1 归因表

**Files:**
- Create: `scripts/nm-perf/parse_nm_prof.py`
- Test: `scripts/tests/test_cp2077_perf_tools.py`

**Interfaces:**
- Produces: `parse_dump(text) -> dict`（`{'header': {...}|None, 'submits': [{'id','fence','total_us','gap_us','present','cpu_submit_us','gpu_start','gpu_end','entries':[{'kind','sig','us'}]}]}`，新字段缺失为 `None`）；`attribute(capture, frames=None, top=15) -> dict`（`kinds` 每类累计 µs、`top` 按累计 µs 排序的签名 `[{'sig','kind','count','us'}]`、`gap_us`、`frames`（有 present 标记时取 present 总数，否则用参数）、`per_frame_ms`、`latency`（有 CPU 提交时刻时：`queue_us` = `gpu_start - cpu_submit` 减去它在本次抓取里的最小值，`exec_us` = GPU 起止差，各给 P50/P95/max；否则 `'missing'`）、`frame_gpu_ms`（按 present 标记切帧））。签名 = 行内 `->` 之前的文本去掉 `#NN` 序号和多余空格。CLI：`parse_nm_prof.py DUMP [--frames N] [--top N] [--json]`。

- [ ] **Step 1:** 测试用合成转储（格式照 `lib.rs` 的 `writeln!`）：`test_kind_totals_and_top_signature`、`test_frames_from_present_markers`（3 个 submit 中 2 个 `present=1` → `frames == 2`）、`test_legacy_dump_marks_missing`（无新字段 → `latency == 'missing'`，`frames is None`）、`test_queue_time`（提交 100/200/300 µs，GPU 起点 1000/13288/25960 tick → 排队 0/540/1100 µs）、`test_blocking_capture_is_called_out`（没有 `deferred=1` 的旧抓取要注明 gap 含剖析器自身的等待）。
- [ ] **Step 2:** 运行，确认失败。
- [ ] **Step 3:** 实现。
- [ ] **Step 4:** 运行通过；对 `UniXNU/out/bench/cd88bu-run4-p01/p01.txt` 跑一次，`kinds` 合计与文件头 `NM-PROF-MULTI`（sys 57.57 ms、cs 27.94 ms）一致。
- [ ] **Step 5:** Commit `feat(nm-perf): add a P0-1 per-pass attribution report`

### Task 4: 单轮基准脚本升级

**Files:**
- Modify: `scripts/nm-perf/cp2077_bench.sh`
- Create: `scripts/nm-perf/parse_cp2077_samples.py`
- Test: `scripts/tests/test_cp2077_perf_tools.py`

**Interfaces:**
- Produces（脚本参数）：`--prof-at` 可重复；`--sample <秒>`（游戏运行期间用一个 SSH 会话按间隔采 `kern.unixnu_cpufreq`、`[gpu dcvs]`、`[thermal]`、`[thermal lmh]`、电池行，写 `$OUT/samples.txt`）；`--ambient <°C>` 记入首行。工作区根目录取 `UNIXNU_WORKSPACE`，否则取 git 公共目录的上级（worktree 里也能找到 `UniXNU/out`）。所有 `t`/`scp` 走 `ControlMaster=auto`，结束时 `ssh -O exit`。`PRE` 段新增 `uname -v`、`kern.bootargs`、完整 `kern.unixnu_cpufreq`。结束写 `metrics.json`（`parse_cp2077_frames.py --json`）。
- Produces（解析）：`summarise_samples(text) -> dict`：`d1_mhz`/`d2_mhz` 的中位数与 P10（`state_khz`/1000）、`lmh_clipped_pct`（`[thermal lmh]` 中 d1 或 d2 的 `当前/请求` 前者小于后者的样本占比）、`gpu_level` 分布、`gpu_busy` 中位数、`therm_cap_delta`（末减首）、`mem_bcm_tier` 分布、`gpu_c_max`、`cpu7_c_max`、`battery_w` 中位数（`mv*ma/1e6`，`ma` 取绝对值）。

- [ ] **Step 1:** 测试 `test_samples_summary`：两段合成样本（格式照上面实录）。
- [ ] **Step 2:** 运行失败 → 实现 → 通过。
- [ ] **Step 3:** 修改 `cp2077_bench.sh`。多次 `--prof-at`：触发前在平板上删掉旧转储；之后每轮循环若 `/tmp/nm_prof_dump_<pid>.txt` 存在就改名为 `..._<秒>.txt`，收走后才允许下一次触发；结束时逐个 `scp` 成 `p01-<秒>s.txt`。
- [ ] **Step 4:** `zsh -n scripts/nm-perf/cp2077_bench.sh` 通过；用 `UNIXNU_WORKSPACE` 指向临时目录验证缺 SSH 目录时给出明确错误。
- [ ] **Step 5:** Commit `feat(nm-perf): reuse one SSH connection, sample telemetry and take several P0-1 captures per CP2077 run`

### Task 5: A/B 矩阵与持续负载

**Files:**
- Create: `scripts/nm-perf/cp2077_matrix.sh`
- Test: `scripts/tests/test_cp2077_perf_tools.py`

**Interfaces:**
- Consumes: Task 4 的 `cp2077_bench.sh` 参数；Task 2 的 `cp2077_compare.py`。
- Produces：`cp2077_matrix.sh <label> [--a 'VAR=V ...'] [--b 'VAR=V ...'] [--a-pre CMD] [--b-pre CMD] [--reps 3] [--cool 50] [--sustain-min 18] [--sustain-group a|b] [--sample 2] [--dry-run]`。短测顺序第 i 轮奇数 `A B`、偶数 `B A`，每轮 `--cool`；之后对指定组不冷却地连续跑到 `--sustain-min` 分钟，标签 `<label>-s-NN`。结束运行对比脚本，把报告写 `UniXNU/out/bench/<label>-matrix.md`。`--dry-run` 只打印要执行的命令。

- [ ] **Step 1:** 测试 `test_matrix_dry_run_order`：`--reps 3 --dry-run` 输出的 bench 标签顺序为 `a1 b1 b2 a2 a3 b3`，每条带 `--cool 50`。
- [ ] **Step 2:** 运行失败 → 实现 → 通过。
- [ ] **Step 3:** Commit `feat(nm-perf): add an interleaved CP2077 A/B matrix with a sustained-load phase`

### Task 6: `mem_bcm` 档位诊断（UniXNU-sheng）

**Files:**
- Modify: `package/CpuFreqProbe.cpp`（`MemBcmState`、`MemBcmSnapshot`、`snapshotMemBcm`、governor 的 `mem_bcm` 段、`kFmtMem`）
- Test: `package/tests/cpufreq_snapshot_host.cpp`（经 `scripts/check-cpufreq-snapshot-host.py`）

**Interfaces:**
- Produces：`mem_bcm` 行末追加 ` want=%u cap=%u clamps=%u fails=%u`：`want` 为套上限前的请求档，`cap` 为当次 `maxMemTier`，`clamps` 为请求高于上限的累计次数，`fails` 为 `applyMemBcmTier` 返回 false 的累计次数（governor 两处调用与 panel-off 降档处都计）。旧字段位置不变。

- [ ] **Step 1:** 在现有 `mem_bcm` 测试段（`acv_vote` 检查附近）加断言：行内有 `want=`、`cap=`、`clamps=`、`fails=`；驱动一次 RSC 未完成的发送使 `fails` 增加。
- [ ] **Step 2:** `python3 scripts/check-cpufreq-snapshot-host.py` 失败 → 实现 → 通过。
- [ ] **Step 3:** `python3 <workspace>/scripts/check-board-compile.py package/CpuFreqProbe.cpp` 通过（真实 XNU 参数，`-Werror`）。
- [ ] **Step 4:** Commit `feat(cpufreq): report requested, capped and failed mem_bcm tier votes`

### Task 7: 剖析帧关联（NativeMetal）

**Files:**
- Modify: `rust/metal-plan/src/batch_builder.rs`（`BatchTelemetryStats` 加 `present_count: u64`；冻结时 `PresentDrawable`/`PresentScanout` 各加一）
- Modify: `rust/native-metal-v2-ffi/src/lib.rs`（P0-1 行末追加 ` present={} cpu_submit_us={} gpu_ts={}..{}`；多 submit 头追加 ` deferred=1 presents={}`；多 submit 抓取改为最后一个 submit 完成后一次读回，不再逐个等 fence）
- Test: `metal-plan` 单测

**Interfaces:**
- Produces：`cpu_submit_us` 取交给后端之前的 `start_time.elapsed()`；`gpu_ts` 为 19.2 MHz 原始 tick。现有逐个等 fence 的抓取会把提交串行化，`gap` 含剖析器自己的等待，也看不到排队，所以多 submit 抓取要延后读回。Task 3 的解析器按这些名字读。

- [ ] **Step 1:** 写 `present_drawable_counts_in_telemetry`：一个含 `present_drawable` 的计划冻结后 `telemetry.present_count == 1`，不含的为 0。
- [ ] **Step 2:** 在 Mac mini 上 `cargo test -p metal-plan present_` 失败 → 实现 → 通过。
- [ ] **Step 3:** Mac mini 上 `cargo build -p native-metal-v2-ffi`（macOS 路径参与编译）和 `cargo test -p metal-plan` 全部通过。
- [ ] **Step 4:** Commit `feat(ffi): tag P0-1 submits with present count, CPU submit/done time and raw GPU timestamps`

### Task 8: 记录与合并

- [ ] `HANDOFF.md` 新增一条：做了什么、主机验证结果、Not run on hardware、下一步上机清单（第一轮：`cd88cg15` 三次无剖析短测 + 一轮热态 + 酒吧/人群段两次 `--prof-at`）。
- [ ] Commit `docs(handoff): record the Wave 0 measurement tooling`。
