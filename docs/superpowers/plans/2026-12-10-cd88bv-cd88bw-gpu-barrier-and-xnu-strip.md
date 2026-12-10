# cd88bv / cd88bw：A740 屏障收敛 + XNU DEVELOPMENT 开销剥离 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 `cd88bu` 之上做两个可分别归因的镜像：`cd88bv`（只换 NativeMetal：少清 L2 UCHE、给零阶段屏障按来源计数）和 `cd88bw`（在 `cd88bv` 上重编 XNU，剥离 DEVELOPMENT 调试/UBSan 开销），各自上机对比。

**Architecture:** GPU 侧只改 `pm4-a740` 的屏障发包：A740 上"只回写不失效"的 UCHE 清洗改发 Mesa 用的 `CACHE_CLEAN (0x31)`；`encodeSignalEvent:` 前的屏障只回写不失效；再给每次屏障打来源标签，`NATIVE_METAL_LOG_FAST_SYNC=1` 时按来源统计零阶段屏障和 `CACHE_INVALIDATE7` 次数，供下一轮定位。CPU 侧采纳 `RXieT/UniXNU` 的 `macos-perf-strip-dev-overhead.patch`，并把 `UBSAN_MINIMAL_RUNTIME` 限定在 macOS profile；因为内核构建先用**上一次** XNU 编译记录打驱动静态库，配置一变就必须先刷新编译记录。

**Tech Stack:** C++20（`NativeMetal/cpp/pm4-a740`，clang ASan/UBSan `-Werror` 主机测试）、XNU 12377 config/makefile、`./unixnu build`、zsh/python3 标准库脚本。

**Spec:** [`2026-12-10-sheng-20fps-kernel-and-nm-opt-plan.md`](2026-12-10-sheng-20fps-kernel-and-nm-opt-plan.md)（Wave 0–2）。与设计的差异：
- **1B（A2D Fill/Copy 尾屏障改 `src=BLIT`）不做**：BLIT→着色器读本来就要 `CACHE_INVALIDATE7`，改完只省一个 UCHE 回写事件，却去掉了一个兜底回写；先用 Task 3 的来源计数看 A2D 尾屏障是否真的占大头再说。
- **1A 加一条守卫**：`NM_DIRTY_CP_MEM_WRITE` 脏时仍发 `CACHE_FLUSH7`（CP 绕过 UCHE 写过内存，读者迟早要一次失效，`FLUSH7` 正好一并完成），否则 Fast Path A 会被这个脏位一直挡住。
- **`UBSAN_MINIMAL_RUNTIME=DEBUG` 不写死进共用的 `build-xnu-4k-baseline.sh`**（RXieT 的写法会连 iPadOS 一起改），改由 macOS profile 的 `CONFIG_XNU_UBSAN_MINIMAL_RUNTIME` 传入。
- **新增构建守卫**：`kernel.py` 先跑 `build_archives()` 再跑 XNU，驱动参数抄自 `build/xnu/ios-obj/.../IOPlatformExpert.cpo.json`。`Adreno740` 的 `NativeAdrenoPoolView` 继承 `IOGeneralMemoryDescriptor`，其 `fTracking` 字段受 `IOTRACKING` 控制，旧记录打出的驱动会和新内核布局错位且不报错。

## Global Constraints

- 每个镜像只带一个主题：`cd88bv` 复用 `cd88bm` 内核（`7273fedd…`）；`cd88bw` = `cd88bv` 的同一份 NativeMetal + 新内核。
- 每个新行为都有 `NATIVE_METAL_DISABLE_*` 回退开关，开关为 `1` 时发包与改动前逐字节一致。
- A750 路径行为不变（`is_a750()` 分支不动）。
- 不改 `air-to-nir` 版本 `v35`，平板上的 `.nmir3` 缓存和 308 份种子照用。
- 提交：英文 `type(scope): subject`，逐个列文件，不写 AI 署名，不 `--amend`，不 push。采纳 RXieT 的提交在说明里写出处（`RXieT/UniXNU fd81527a, 9d97dce6, 61f5828f`）。
- 每次 `fastboot boot` 前取得用户当次同意；不动槽位 b；`slot-retry-count:a <= 4` 时 `fastboot set_active a`。往平板拷文件前也先问。
- 平板日志、IP、序列号不进任何仓库；仓库里只写统计数字。
- 构建在本机（用户 2026-12-10 确认）：先 `hdiutil attach /Volumes/12873/UniXNU-build.sparsebundle`（已挂则跳过），OS 镜像只读挂在 `/tmp/unixnu-os-26C5035r`，构建完卸载。

## Review Focus

1. **`CP_MEM_WRITE` 脏时的 clean-only**：CP 写过的内存若只 `CACHE_CLEAN` 不失效，着色器会读到 UCHE 旧行 → Task 1 测试 `cd88bv_cp_mem_write_keeps_flush7` 钉住"脏位在时仍发 `CACHE_FLUSH7` 并清掉脏位"。
2. **flush-only 后紧跟着色器读同一 CCU 产物**：`COMPUTE→COLOR_OUTPUT` 只回写后，下一条 `COLOR_OUTPUT→FRAGMENT` 必须真的发 `CACHE_INVALIDATE7` → Task 1 测试 `cd88bv_clean_only_then_read_still_invalidates`。
3. **同一 submit 内 GPU 轮询等待事件**：信号侧不再失效后，等待侧（`CP_WAIT_REG_MEM` 之后）必须仍有 `CACHE_INVALIDATE7` → Task 2 测试 `cd88bv_event_wait_still_invalidates`。
4. **旧编译记录打出的驱动**：配置改后首次构建 → Task 5 的构建前删记录 + 构建后逐个检查 `compile-command.json` 不含 `IOTRACKING` / `-fsanitize`。
5. **剥离后链接残留 UBSan 引用**：任何一个静态库仍带 `-fsanitize-minimal-runtime` 会引用已不存在的 `___ubsan_handle_*_minimal` → Task 5 检查内核符号表与链接日志。

---

## 文件结构

| 文件 | 职责 | 任务 |
|---|---|---|
| `scripts/nm-perf/run_pm4_matrix.sh`（工作区，新建） | 一次编译 `pm4_a740_test`（ASan/UBSan `-Werror`），按开关矩阵逐个运行 | 1 |
| `NativeMetal/cpp/pm4-a740/include/pm4_a740/ib_writer.hpp` | `NmBarrierOrigin`、`BarrierOriginScope`、计数读取接口 | 3 |
| `NativeMetal/cpp/pm4-a740/src/ib_writer.cpp` | A740 clean-only 选择；来源计数；日志行 | 1, 3 |
| `NativeMetal/cpp/pm4-a740/src/emitter.cpp` | 事件信号 flush-only；各屏障调用点打来源标签 | 2, 3 |
| `NativeMetal/cpp/pm4-a740/src/gmem_a740.cpp`、`sysmem_3d.cpp` | 打来源标签 | 3 |
| `NativeMetal/cpp/pm4-a740/tests/pm4_a740_test.cpp` | Track H 测试；更新旧的 `CACHE_FLUSH7` 断言 | 1–3 |
| `UniXNU/profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-perf-strip-dev-overhead.patch`（新建） | 采纳的 XNU 剥离补丁 | 5 |
| `UniXNU/profiles/os/macos-27.3-26C5035r/patches/xnu/series` | 在 `macos-disable-ios-cs-enforcement.patch` 后插入一行 | 5 |
| `UniXNU/profiles/os/macos-27.3-26C5035r/configs/macos.config` | `CONFIG_XNU_UBSAN_MINIMAL_RUNTIME="DEBUG"` | 5 |
| `UniXNU/scripts/build-xnu-4k-baseline.sh` | 仅当 `XNU_UBSAN_MINIMAL_RUNTIME` 非空时传 `UBSAN_MINIMAL_RUNTIME=` | 5 |
| `scripts/check-kernel-archive-flags.py`（工作区，新建） | 检查编译记录与各静态库编译参数一致、无 `IOTRACKING`/`-fsanitize` | 5 |
| `HANDOFF.md`、本计划 | 进度落盘 | 每个任务 |

---

### Task 0: Wave 0 —— `cd88bu` 凉机基线（上机，无代码）

**Files:** 只改 `HANDOFF.md`。

- [ ] **Step 1:** `python3 UniXNU/local-tools/tablet-ssh.py --find`；连上后读 `sysctl -n kern.bootsessionuuid`、驱动 SHA-256（应为 `dcdc3497…`，即仍在 `cd88bu`）。不在 `cd88bu` 就停下问用户是否重启到 `cd88bu`。
- [ ] **Step 2:** 确认凉机条件：`gpu < 46 °C`、`bat <= 30 °C`、`usb=0`、`Activity Monitor` 未运行、`caffeinate -d -i -u` 锁亮屏。
- [ ] **Step 3:** Run 3：无任何日志变量跑 2077 `-benchmark -skipStartScreen`，记 Avg/Min/Max、P50/P95/P99、1% Low、8 切片、`therm_cap` 增量；跑完恢复 `UserSettings.json` 并 `cmp` 通过。
- [ ] **Step 4:** Run 4：`NATIVE_METAL_LOG_FAST_SYNC=1`，`t=60 s` 时 `echo 100 > /tmp/nm_prof_trigger_<pid>`，取回 `/tmp/nm_prof_dump_<pid>.txt`，记 `elided_empty`、`gap_ms`、各类 ms/帧，以及 FastSync 行在 `300k→850k` 区间的 `zero`/`uche_clean` 增量。
- [ ] **Step 5:** 数字写进 `HANDOFF.md` `0-cd88bu` 条，提交 `docs(handoff): record cd88bu cool baseline and full P0-1`。

### Task 1: A740 只回写不失效改发 `CACHE_CLEAN (0x31)`（1A）

**Files:**
- Create: `scripts/nm-perf/run_pm4_matrix.sh`
- Modify: `NativeMetal/cpp/pm4-a740/src/ib_writer.cpp:1346-1354`（发 UCHE 清洗事件处）
- Test: `NativeMetal/cpp/pm4-a740/tests/pm4_a740_test.cpp`（新 Track H 块，放在 Track G 之后；更新 `7988`、`10980`、`14001` 附近的旧断言）

**Interfaces:**
- Produces: 环境开关 `NATIVE_METAL_DISABLE_A740_CACHE_CLEAN_ONLY`；矩阵脚本 `scripts/nm-perf/run_pm4_matrix.sh [extra-mode ...]`，退出码 0 = 全部模式通过。

- [ ] **Step 1: 写矩阵脚本。** clang++ `-std=c++20 -Wall -Wextra -Wno-missing-field-initializers -Werror -fsanitize=address,undefined -fno-omit-frame-pointer`，源文件和 include 与 `NativeMetal/tools/run_cpp_tests.py:84-105` 相同，输出到 `$TMPDIR/pm4-matrix-<rev>/`；测试二进制的 10 个 `.rd` 参数指向同目录。模式：默认、`NATIVE_METAL_DISABLE_{FAST_SYNC,B2T_UNALIGNED_A2D,SYSMEM_CLEAR_CLIP,SHADER_UCHE_FAST_SYNC,BLIT_COALESCE,A740_3D_SYSMEM_1X,UBWC_UCHE_COHERENT,INDIRECT_CLEAN_ONLY,HAZARD_SP_FAST_SYNC,FAST_SUBMIT_END,FAST_STATIC_INIT,SCOPED_FENCE_SYNC,A740_CACHE_CLEAN_ONLY,SCOPED_EVENT_SIGNAL}=1`、`NATIVE_METAL_LOG_FAST_SYNC=1`。每个模式打印 `PASS <mode>` / `FAIL <mode>`。
- [ ] **Step 2: 在当前 HEAD 跑一遍矩阵**，确认改动前全部 PASS（基线）。
- [ ] **Step 3: 写失败测试（Track H 第 1–4 项）**，A740 `IbWriter`，`emit_ib1_preamble=false`，每项先 `reset_to_clean_then_cs` 式地清状态（参照 `14001` 附近的 helper）：
  - `cd88bv_shader_to_ccu_clean_only`：`mark_dirty(NM_DIRTY_UCHE_WRITE)` 后 `emit_a740_barrier_ex(true,true,true, NM_STAGE_COMPUTE, NM_STAGE_COLOR_OUTPUT, 0)` → 尾部 `CACHE_CLEAN==1`、`CACHE_FLUSH7==0`、`CACHE_INVALIDATE7==0`。
  - `cd88bv_clean_only_then_read_still_invalidates`：接着 `emit_pkt7(CP_EXEC_CS…)`、`mark_dirty(NM_DIRTY_CCU_COLOR)`、`emit_a740_barrier_ex(true,true,true, NM_STAGE_COLOR_OUTPUT, NM_STAGE_FRAGMENT, 1)` → 这一段 `CACHE_INVALIDATE7==1`。
  - `cd88bv_cp_mem_write_keeps_flush7`：`mark_dirty(NM_DIRTY_UCHE_WRITE|NM_DIRTY_CP_MEM_WRITE)` 后同第一项 → `CACHE_FLUSH7==1`、`CACHE_CLEAN==0`，且之后 `(dirty_domains() & NM_DIRTY_CP_MEM_WRITE)==0`。
  - `cd88bv_zero_stage_flush_only`：`emit_a740_barrier(true,false,true)`（UCHE 脏、CP 干净）→ `CACHE_CLEAN==1`、`CACHE_FLUSH7==0`、`CACHE_INVALIDATE7==0`。
  - A750 同第一项 → 仍 `CACHE_CLEAN==1` 且有 `CACHE_INVALIDATE7`（现有行为）。
  - 开关 `DISABLE_A740_CACHE_CLEAN_ONLY=1` 或 `DISABLE_FAST_SYNC=1` 时，第 1、4 项改断言 `CACHE_FLUSH7==1`、`CACHE_CLEAN==0`。
- [ ] **Step 4: 跑矩阵**，默认模式在 Track H 断言处失败（`CACHE_CLEAN==1` 不成立）。
- [ ] **Step 5: 实现。** 在 `want_uche_clean` 发包处加 `static const bool sDisableA740CacheCleanOnly`（读开关，写法同文件内其他 `sDisable*`），条件 `a740_clean_only = fast_sync && !is_a750() && !sDisableA740CacheCleanOnly && (dirty_domains_ & NM_DIRTY_CP_MEM_WRITE) == 0u`，`is_a750() || indirect_read_only || a740_clean_only` 时发 `CACHE_CLEAN`，否则 `CACHE_FLUSH7`。`dirty_domains_` 必须在本函数改写它之前读取。更新 `7988`/`10980`/`14001` 附近把 A740 的 UCHE 清洗事件写死成 `CACHE_FLUSH7` 的断言：CP_MEM_WRITE 干净且开关未关时期望 `CACHE_CLEAN`。
- [ ] **Step 6: 跑矩阵**，全部模式 PASS。
- [ ] **Step 7: 提交**（两个仓库各一次）：
  - NativeMetal：`git add cpp/pm4-a740/src/ib_writer.cpp cpp/pm4-a740/tests/pm4_a740_test.cpp`，`perf(pm4-a740): use CACHE_CLEAN for A740 UCHE writeback that needs no invalidate`
  - 工作区：`git add scripts/nm-perf/run_pm4_matrix.sh`，`chore(scripts): add pm4_a740_test kill-switch matrix runner`

### Task 2: `encodeSignalEvent:` 前的屏障只回写不失效（1C-a）

**Files:**
- Modify: `NativeMetal/cpp/pm4-a740/src/emitter.cpp`（`case NM_CMD_SIGNAL_FENCE:` 中 `event_va != 0ULL` 时的 `emit_a740_barrier(true, true, true)`，约 `7831`）
- Test: `pm4_a740_test.cpp` Track H 第 5–6 项

**Interfaces:**
- Consumes: Task 1 的 `CACHE_CLEAN` 选择（信号屏障的 UCHE 回写因此不再失效 L2）。
- Produces: 开关 `NATIVE_METAL_DISABLE_SCOPED_EVENT_SIGNAL`。

- [ ] **Step 1: 写失败测试。** 参照 `4496` 附近带 `event_va` 的 `NM_CMD_SIGNAL_FENCE` 测试搭 batch：`[bind, dispatch, signal(event_va=E, val=1), dispatch]`，A740，经 `nm_pm4_a740_emit_batch`：
  - `cd88bv_event_signal_flush_only`：`CP_MEM_WRITE` 之前、上一个 `CP_EXEC_CS` 之后的区间里 `CACHE_INVALIDATE7==0`、`CCU_INVALIDATE_COLOR==0`、`CCU_INVALIDATE_DEPTH==0`，且有 `CP_WAIT_FOR_IDLE`；`CP_MEM_WRITE` 后紧跟 `CP_WAIT_MEM_WRITES`。
  - `cd88bv_event_wait_still_invalidates`：`[bind, dispatch, wait(event_va=E, val=1, gpu_poll=1), dispatch]` → `CP_WAIT_REG_MEM` 之后有 `CACHE_INVALIDATE7`。
  - 开关 `DISABLE_SCOPED_EVENT_SIGNAL=1` 或 `DISABLE_FAST_SYNC=1` 时第一项改断言区间内 `CACHE_INVALIDATE7==1`。
- [ ] **Step 2: 跑矩阵**，默认模式失败于 `CACHE_INVALIDATE7==0`。
- [ ] **Step 3: 实现。** `event_va != 0ULL && !sDisableScopedEventSignal` 时改调 `writer.emit_a740_barrier_ex(true, false, true, 0u, 0u, 0u)`；`event_va == 0ULL` 的未分阶段 MTLFence 路径不动。开关的 `static const bool` 与同文件 `sDisableScopedFenceSync` 同写法、同位置。
- [ ] **Step 4: 跑矩阵**，全部 PASS。
- [ ] **Step 5: 提交** `perf(pm4-a740): publish MTLEvent signals with writeback-only barriers`（`emitter.cpp`、`pm4_a740_test.cpp`）。

### Task 3: 屏障来源标签与按来源计数（1C-b）

**Files:**
- Modify: `ib_writer.hpp`（声明）、`ib_writer.cpp`（计数 + 日志 + `close_current_segment`/续段前屏障打标签）、`emitter.cpp`、`gmem_a740.cpp`、`sysmem_3d.cpp`（调用点打标签）
- Test: `pm4_a740_test.cpp` Track H 第 7 项

**Interfaces:**
- Produces（`namespace nm::pm4`，`ib_writer.hpp`）：
  - `enum class NmBarrierOrigin : uint8_t { Other, Planner, SegSplit, SegCont, GmemPass, SysmemPass, A2dBlit, MipGen, EventSignal, EventWait, Fence, Count };`
  - `class BarrierOriginScope { public: BarrierOriginScope(IbWriter &w, NmBarrierOrigin o); ~BarrierOriginScope(); };`（构造时记下旧值并设新值，析构时恢复）
  - `IbWriter::set_barrier_origin(NmBarrierOrigin)` / `IbWriter::barrier_origin() const`
  - `void fast_sync_origin_counts(uint64_t zero_out[(size_t)NmBarrierOrigin::Count], uint64_t inv7_out[(size_t)NmBarrierOrigin::Count]);`
- 计数只在 `log_fast_sync_enabled()` 为真时累加：`src_stages==0 || dst_stages==0` 计入 `zero[origin]`；实际发出 `CACHE_INVALIDATE7`（快路径 `want_uche_inv` 或 `CACHE_FLUSH7`）计入 `inv7[origin]`。日志行末追加 `| zsrc <name>=<n> …| inv7src <name>=<n> …`，名字用小写：`other planner seg_split seg_cont gmem sysmem a2d mipgen ev_sig ev_wait fence`。

- [ ] **Step 1: 写失败测试** `cd88bv_barrier_origin_counts`：仅在 `NATIVE_METAL_LOG_FAST_SYNC=1` 模式断言。取计数快照；在 `BarrierOriginScope(w, NmBarrierOrigin::A2dBlit)` 内发一次 `emit_a740_barrier(true,true,true)`；再无标签发一次 → 差值 `zero[A2dBlit]==1`、`inv7[A2dBlit]==1`、`zero[Other]==1`；作用域结束后 `w.barrier_origin()==Other`。再发 `nm_pm4_a740_emit_batch` 一个含 `event_va` 信号的 batch → `zero[EventSignal]>=1` 且 `inv7[EventSignal]==0`。
- [ ] **Step 2: 跑矩阵**，`LOG_FAST_SYNC=1` 模式编译失败或断言失败。
- [ ] **Step 3: 实现**接口与计数，并在以下调用点包 `BarrierOriginScope`：`NM_CMD_BARRIER`→`Planner`；`close_current_segment` 中段间全屏障→`SegSplit`；续段入口 `emit_a740_barrier(false,true,false)`→`SegCont`；`emit_gmem_inter_pass_sync`、`emit_gmem_pass_epilogue`、`emitter.cpp:5207` 清屏预通道→`GmemPass`；`sysmem_3d.cpp:1576/1802`→`SysmemPass`；`emitter.cpp:6208/6330/6595` 及其他 A2D 拷贝/填充/清屏尾屏障→`A2dBlit`；`7742`→`MipGen`；`NM_CMD_SIGNAL_FENCE` 带 `event_va`→`EventSignal`；`NM_CMD_WAIT_FENCE` 带 `event_va`→`EventWait`；两者 `event_va==0` 的路径→`Fence`。
- [ ] **Step 4: 跑矩阵**，全部 PASS；再在 NativeMetal 仓库 `git grep -n "emit_a740_barrier" cpp/pm4-a740/src` 逐条确认每个调用点要么在作用域内、要么有意留作 `Other`（在提交说明里列出留作 `Other` 的）。
- [ ] **Step 5: 提交** `feat(pm4-a740): attribute zero-stage barriers and UCHE invalidates to their emit site`。

### Task 4: 构建 `cd88bv-cleanonly-evsig-on` 并离线审计

**Files:** `HANDOFF.md`（新条目 `0-cd88bv`）。

- [ ] **Step 1:** 构建盘与 OS 镜像就位；`scripts/build-nm-image.sh cd88bv-cleanonly-evsig-on <NativeMetal 绝对路径>`。期望：`payload build` 退出 0，`driver cdhash in trustcache: True`，`bootimg-contents.py` PASS，打印镜像 SHA-256 与大小 `210,907,136`。
- [ ] **Step 2:** `python3 scripts/kernel-text-budget.py <kernel.macho>` 余量仍为 `+14,962 B`；`codesign --verify --deep --strict` 对 bundle 通过；`objc_sync_imports=0` 等收据字段与 `cd88bu` 一致；卸载 OS 镜像。
- [ ] **Step 3:** 写 `HANDOFF.md` `0-cd88bv`（提交、主机测试矩阵结果、镜像与溯源路径、`Not run on hardware`），提交 `docs(handoff): record cd88bv payload build and offline audit`。

### Task 5: XNU 剥离补丁（Wave 2 代码）

**Files:** 见文件结构表中 `UniXNU/*` 四项与 `scripts/check-kernel-archive-flags.py`。

**Interfaces:**
- Produces: `scripts/check-kernel-archive-flags.py <tree>`：读 `<tree>/build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT/IOPlatformExpert.cpo.json` 和 `<tree>/build/**/compile-command.json`，任一含 `IOTRACKING`、`IOKITSTATS`、`LOCK_STATS`、`CONFIG_IOTRACE` 或以 `-fsanitize` 开头的参数则打印文件名并退出 1；还比较各 `compile-command.json` 与记录的 `-D` 集合，不一致退出 1。

- [ ] **Step 1: 写检查脚本并对当前构建树运行**，期望退出 1（现状带 `IOTRACKING` 与 `-fsanitize`），证明脚本能抓到。
- [ ] **Step 2:** 下载 `RXieT/UniXNU@61f5828f` 的补丁原文到 `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-perf-strip-dev-overhead.patch`；`git -C <tree>/.cache/xnu-work apply --check <patch>` 通过（当前工作树已是打完补丁前序的状态）。`series` 在 `../xnu-12377/macos-disable-ios-cs-enforcement.patch` 之后插入 `../xnu-12377/macos-perf-strip-dev-overhead.patch`。
- [ ] **Step 3:** `macos.config` 加 `CONFIG_XNU_UBSAN_MINIMAL_RUNTIME="DEBUG"`；`build-xnu-4k-baseline.sh` 的 `make` 调用在 `BOUND_CHECKS=0` 之后追加 `${XNU_UBSAN_MINIMAL_RUNTIME:+UBSAN_MINIMAL_RUNTIME="$XNU_UBSAN_MINIMAL_RUNTIME"}`（变量未设时 iPadOS 构建不变）。用 `bash -n` 检查语法。
- [ ] **Step 4: 提交**
  - UniXNU：四个文件，`perf(macos): strip DEVELOPMENT debug tracking and UBSan from the macOS 27.3 kernel`，说明写 `Adopted from RXieT/UniXNU fd81527a, 9d97dce6, 61f5828f; UBSAN_MINIMAL_RUNTIME scoped to the macOS profile.`
  - 工作区：`scripts/check-kernel-archive-flags.py`，`chore(scripts): check kernel archives were built from current XNU compile records`

### Task 6: 构建 `cd88bw-xnustrip-on`

**Files:** `HANDOFF.md`。

- [ ] **Step 1:** 删 `<tree>/build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/osfmk/DEVELOPMENT/startup.o.json`，迫使 `kernel.py` 先跑 bootstrap 一遍刷新编译记录，再打静态库、再正式链接。
- [ ] **Step 2:** `cd UniXNU && ./unixnu build kernel --os macos-27 > out/build-logs/cd88bw-xnustrip-on-kernel-build.log 2>&1`，期望退出 0，日志里有 `kernel: bootstrap pass`。
- [ ] **Step 3:** 验证：`python3 ../scripts/check-kernel-archive-flags.py <tree>` 退出 0；`nm <tree>/build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837.unstripped | grep -c ubsan_handle` 为 0；`python3 ../scripts/kernel-text-budget.py <kernel.macho>` 余量为正并记录变化；`cpo.json` 里有 `CONFIG_SKIP_PRECISE_USER_KERNEL_TIME`。
- [ ] **Step 4:** `scripts/build-nm-image.sh cd88bw-xnustrip-on <同一 NativeMetal 路径>`（复用刚编好的内核），期望同 Task 4 Step 1；卸载 OS 镜像。
- [ ] **Step 5:** 写 `HANDOFF.md` `0-cd88bw`，提交 `docs(handoff): record cd88bw kernel and payload build`。

### Task 7: 上机 A/B（每次启动前问用户）

- [ ] **Step 1:** 问用户后 `fastboot boot UniXNU/out/flash/boot-v4-payload.bigwin-cd88bv-cleanonly-evsig-on.img`；核对 `product=sheng`、`current-slot=a`、`slot-retry-count:a`、驱动 SHA-256、`WindowServer` 正常。
- [ ] **Step 2:** 按 Task 0 的条件跑 Run 3（凉机无日志）与带 `NATIVE_METAL_LOG_FAST_SYNC=1` 的一轮；记 FPS 各项、`therm_cap`，以及 `zsrc`/`inv7src` 在 3D 主段的增量（每帧次数）。肉眼检查画面无新伪影。
- [ ] **Step 3:** 问用户后启动 `cd88bw-xnustrip-on`；先跑回归清单：桌面、SSH、Wi-Fi、音频、触控/笔、睡眠唤醒各一次；再跑与 Step 2 同条件的 Run 3，另记空载 60 s 的 `cpu` 温度与电池电流。
- [ ] **Step 4:** 结果写进 `HANDOFF.md` 两个条目，并勾选设计文档第 5 节对应项；下一轮按 `inv7src` 最大的来源立项。提交 `docs(handoff): record cd88bv/cd88bw hardware A/B`。
