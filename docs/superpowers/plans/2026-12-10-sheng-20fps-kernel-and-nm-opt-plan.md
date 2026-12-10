# sheng（macOS 27.3）冲刺 20+ Avg FPS 与低热高稳优化方案设计（内核层 + NativeMetal 协同）

日期：2026-12-10
状态：设计已落盘（`Not implemented / Not run on hardware`；前置基线 `cd88bu-emptyelide-fastsub-on` 已实机验证诊断、待补凉机无剖析器基准）
适用设备：小米平板 6S Pro（`sheng`，SM8550，12 GiB RAM，Adreno 740 `0x43050a01`，macOS 27.3 `26C5035r`）

---

## 1. 背景、当前基线与远端查重核对

### 1.1 当前实机基线（截至 `cd88bu-emptyelide-fastsub-on`，2026-12-10）
- **历史最高凉机成绩**：`cd88bq` 断电凉机 **`19.15 Avg FPS`**（`P50/P95/P99 50.28/76.15/90.39 ms`，`1% Low 9.11`，Slice 8 `20.3`）；`cd88bt` 断电凉机 **`19.06 Avg FPS`**（Max `28.92`、Slice 2 `17.0` / Slice 4 `25.6` 新高，`therm_cap=0`）。
- **`cd88bu`（`NativeMetal @ 8a563a88`，驱动 SHA-256 `dcdc3497…`）已实机验证结果（全程零 fault / 零复位，`UserSettings.json` 恢复 `cmp OK`）**：
  - 空 submit 省略已在实机生效（`submit #13` 等复用 fence 跳过内核提交）；
  - `FastSync`（Run 2 `NATIVE_METAL_LOG_FAST_SYNC=1`）：`250k` 屏障下 `cs_buf_only` 由 `cd88bt` 的 `56,642 (22.7%)` 提至 **`69,200 (+22.2%)`**、`zero` 由 `37,727` 降至 **`18,061 (-52.1%)`**、`uche_clean` 由 `15,963` 降至 **`9,131 (-42.8%)`**、`uche_clean(zero)` 由 `9,911` 暴降至 **`2,059 (-79.2%)`**；进入 3D 基准主段（`300k -> 850k`）后，Fast Path A 命中率达 **`58.4%`**、`ccu_saved` 达 **`83.5%`**；
  - `[NM-LRZ]` 实证 `ds=f252` `#06`（`va=0x16b3b4000`，`512×384`）为独立未清屏深度面（`NO_SLOT_EVER_CLEARED`，与主 G-buffer `0x168669000` 及 `0x15af5b000` 地址不同），每帧由 `sub #31243 #01` 全屏 `gl_FragDepth` 着色器投影写入，**彻底排除“盲拷 LRZ”路线**；
  - **两处瓶颈铁证**：
    1. **剩余全 L2 清空尾巴（GPU 侧）**：3D 主段（`350k -> 850k`）中 `zero` 仍以约 `~33 次/帧`、`uche_clean(zero)` 约 `~29 次/帧`（占全部剩余 `uche_clean` 的 **`55.7%`**）增长；而 `ObjC SyncDiag`（`event_waits` / `fence_syncs` / `render_mb` / `sync_res`）均 `< 5,000`，说明主要源头在 `emitter.cpp` 的 A2D `CopyBuf`/`FillBuf` 后置屏障与 `MTLEvent` 信号屏障，以及 `ib_writer.cpp` 在 A740 上对 flush-only 仍用 `CACHE_FLUSH7 (0x32)` 而非 `CACHE_CLEAN (0x31)`；
    2. **整机热余量与 `therm_cap` 降频（内核/系统侧）**：Run 1/Run 2 因开机余温叠加后台 `Activity Monitor`/`sysmond`（`~50%` CPU），起步 `gpu 70.1 °C`，后半段触发 `+412 / +730` 次 GPU 温控降频（`17.85 / 17.40 Avg FPS`）。在手机/平板被动散热下，**降低内核态 CPU/IOKit/Sanitizer 开销与后台空耗 = 直接为 2077 赢得更长的满频 GPU 热窗口**。

### 1.2 远端仓库与社区 Fork 逐项按内容查重结果（2026-12-10）
查过 `UniXNU/*` 全部官方仓（`NativeMetal`、`Adreno740`、`UniXNU`、`UniXNU-sheng`、`UniXNU-sm8550-common`、`GopFramebuffer`、`ArmCpu`、`LLM-Docs`）、开放 PR 及活跃社区 fork（`RXieT/*`、`breezeczz/*`、`filipnavara/*`、`Allenwdk/*`、`CrossDarwin/*`、`rponeawa/*`、`steelbrain/metal2vulkan`）：

| 来源与提交 | 内容摘要 | 本地代码逐行核对结论 | 采纳决策 |
|---|---|---|---|
| `UniXNU/*` 官方 `main`（至 `2026-12-07`）+ `NativeMetal #71`（`breezeczz` `2026-12-08`） | PR `#70`/`#71`/`#37`/`#353`/`#177`/`#9` | **本机已全部合入**（含 `Adreno740` PR `#33/#34/#35/#37` + `preempt STOP` 修复、`ktrace-bg`、`dyld-16k`、`ShengUfs` PR `#15`、`GopFramebuffer` `legacy-hw-color=1`、`ArmCpu` P-core SPI 路由） | 无需重复合入 |
| `breezeczz/NativeMetal` `fca69623` + `RXieT/NativeMetal` `2dcc8497` | 小纹理/Event 256 KiB slab、颜色 UBWC `>= 16384 px`、大共享 RT IOSurface `kIOMapWriteCombineCache`；另有 8 GiB 机内存池缩容与无差别 `PREFER_SYSMEM_1X` | **前三项本机 `NativeAdrenoMetalV2.mm` 已全部具备**（`L8737`/`L9626`/`L31939`/`L32267`/`L32429`/`L36985`）；后两项针对 8 GiB 机，本机 12 GiB 且已有 `a740_3d_sysmem_1x` | **无需重复合入**（仅留作核对记录） |
| `RXieT/UniXNU-sheng` `91ece43c`（v5） | `platform-sleep` 休眠降频、`native_legacy_panel_off`、PR `#166` MiPPS、PR `#174` AC sync、`sdam48` | 本机 `UniXNU-sheng` 已具备全部对应逻辑（`TouchProbe`/`ThermalProbe`/`GpuPowerProbe`/`CpuFreqProbe`/`ShengBattery`/`BootReset`） | 无需重复合入 |
| **`RXieT/UniXNU` `fd81527a` + `9d97dce6` + `61f5828f`** | `macos-perf-strip-dev-overhead.patch` + `UBSAN_MINIMAL_RUNTIME=DEBUG`（剥离 XNU `DEVELOPMENT` 调试/Sanitizer 热路径） | **本机尚未采纳** | **强烈采纳（Wave 2 核心）** |
| **`RXieT/GopFramebuffer` `b326f9a3` + `8851b4c5` + `RXieT/ShengUfs` `a8b42a22`** | SM8550 硬件 DPU VBlank IRQ（MDSS/MDP GIC SPI 83，含息屏 mask）+ 8-slot DPU 直扫 SMMU 窗口（256 MiB） | **本机尚未采纳**（当前为软件定时器 VSync + 4-slot 128 MiB） | **推荐采纳（Wave 3 核心）** |
| **`RXieT/UniXNU-sheng` `d2f49500` + `404040c5`** | 精选 `BootWatchdogPolicy.c` `disable-jobs` 后台空耗进程裁剪；`gpu-dcvs-span=1` / 鼠标与 swap 唤醒提频；`edge-pe-spill=1` | **本机尚未采纳**（需精选进程列表，保留 iCloud/AirDrop/FindMy） | **按需精选采纳（Wave 3 辅助）** |
| **`UniXNU/UniXNU-sheng #182`**（`@witheredAd` `2026-12-09`） | macOS CoreAudio 延迟从 `>1.2 s` 降至 `~18 ms RT`（1 ms ADSP 周期 + 修复延迟双计） | **本机尚未采纳**（与 GPU 帧率正交，改善游戏/视频音画同步） | **独立可选（Wave 4）** |
| `UniXNU/UniXNU #361` / `filipnavara/NativeMetal` `1b40a62f` | 新版 clang `rust-pac-rewrite` 兼容 / 渲染通道内 4B 非对齐私有 UBO GPU 暂存 | 偏工具链与 Apple2 图标兼容性，非 2077 性能项 | 暂缓，遇触发再引 |

---

## 2. 分阶段总体架构与里程碑

为严格控制回归风险、保证每步收益可归因（A/B 可复现），拆分为 **4 个独立 Wave**：

```
Wave 0 (基线闭环，当前驻留 cd88bu，零代码改动)
  └─ 点亮屏幕后补测 cd88bu 断电凉机无剖析器基准 + 100-submit P0-1（核实 elided_empty 与 gap_ms）

Wave 1 (仅 payload：`cd88bv`，NativeMetal，复用 cd88bm 内核 0 B __TEXT 增量)
  └─ 歼灭剩余 ~29 次/帧 uche_clean(zero) 全 L2 清空：
     1A. A740 flush-only 屏障改用 CACHE_CLEAN (0x31) 替代 CACHE_FLUSH7 (0x32)
     1B. A2D CopyBuf / FillBuf 后置屏障去除冗余 UCHE 刷写与过度 CCU/UCHE 失效
     1C. MTLEvent Signal/Wait 与 updateFence 细化阶段及 100% zero 归因统计

Wave 2 (内核升级：`cd88bw`，UniXNU + 可选重新打包 payload)
  └─ 采纳 RXieT/UniXNU `macos-perf-strip-dev-overhead.patch` + `UBSAN_MINIMAL_RUNTIME=DEBUG`
     • 降低全系统 syscall/锁/IOKit CPU 发热，延缓 2077 后半段 therm_cap 降频
     • 预期显著释放 kernel.macho __TEXT 空间预算（从当前 +14,962 B 余量大幅扩容）

Wave 3 (内核驱动升级：`cd88bx`，GopFramebuffer + ShengUfs + UniXNU-sheng)
  └─ 3A. SM8550 硬件 DPU VBlank IRQ（SPI 83）+ 8-slot (256 MiB) DPU SMMU 直扫窗
  └─ 3B. 精选 BootWatchdogPolicy.c 后台空耗裁剪 + 评估 gpu-dcvs-span / swap 唤醒提频

Wave 4 (独立体验项，可与 Wave 3 并行或后置)
  └─ UniXNU-sheng #182 CoreAudio ~18 ms RT 低延迟（需独立回归 Music.app 播放/FairPlay 稳态）
```

> **缓存不变量**：Wave 1–4 均**不改动 `air-to-nir` 编译器版本号 `v35`**，完整保留 308 份预编译系统种子（`45b05480…`）与平板上已预热的 `10,291` 份 Cyberpunk 2077 `.nmir3` 着色器缓存。

---

## 3. 各 Wave 详细技术设计

### Wave 0：`cd88bu` 凉机真实基线与 100-submit `P0-1` 补采（前置必做）
- **前提**：平板息屏降温至 `gpu < 46 °C`、`bat <= 30 °C`、断电（`usb=0`）、关闭 `Activity Monitor` 避免 `sysmond` 50% CPU 干扰。
- **执行**：
  1. **Run 3（洁净凉机基准）**：`caffeinate -d -i -u`，无任何日志/剖析环境变量，对比 `cd88bq`（`19.15`）与 `cd88bt`（`19.06`），确认 `cd88bu` 真实净增益；
  2. **Run 4（100-submit `P0-1`）**：`t=60s` 写入 `echo 100 > /tmp/nm_prof_trigger_${PID}`（注意写入整数 `100` 而非路径，输出落在 `/tmp/nm_prof_dump_${PID}.txt`），拉回核实：
     - `elided_empty` 实际省略次数（预期 ~18–20 次 / 100 submits）；
     - 跨 submit GPU 间隙 `gap_us` / `gap_ms` 总量（定量评估 `emit_a740_submit_end_sync` + `fast_static_init` 节省）；
     - 3D 主段 `BLIT` / `COMPUTE` / `CS_IND` / `other` 与 `cd88bt` 逐项对比。

---

### Wave 1（仅 payload `cd88bv`）：歼灭剩余 `~29 次/帧` `uche_clean(zero)` 全 L2 UCHE 清空

#### 1A. A740 Flush-Only 屏障改用 `CACHE_CLEAN (0x31)` 替代 `CACHE_FLUSH7 (0x32)`
- **问题定位**：`NativeMetal/cpp/pm4-a740/src/ib_writer.cpp:1346-1354` 当前仅对 `is_a750() || indirect_read_only` 发 `CACHE_CLEAN (0x31)`（仅写回 DDR、不废除 L2 UCHE），而对 A740 其他所有 `want_uche_clean` 一律发 **`CACHE_FLUSH7 (0x32)`**（写回并**整块废除 2 MiB L2 UCHE**），哪怕调用方显式要求 `invalidate_reads == false`（如 `synchronizeResource:`、`present_scanout`、`COLOR_OUTPUT/DEPTH_STENCIL`-only 目标阶段）！
- **硬件实证基础**：`CACHE_CLEAN (0x31)` 已在 A740 实机上经由 `NativeAdrenoRing::emitFramedFence`（每次 submit epilogue）与 `cd88bs/cd88bt/cd88bu` `INDIRECT_READ`（单次 2077 基准执行 `12,053` 次）100% 稳定验证，零 fault。
- **方案设计**：
  - 在 `ib_writer.cpp` 中，当 `!is_a750() && !sDisableA740CacheCleanOnly && !want_uche_inv` 时，`want_uche_clean` 改发 **`CACHE_CLEAN (0x31)`**（仅在确实需要 `want_uche_inv` 时才继续发 `CACHE_FLUSH7` 或 `CACHE_CLEAN + CACHE_INVALIDATE7`；若要更对齐 Mesa Turnip `tu_cmd_buffer.cc:374-416`，保留 `want_uche_inv == true` 时原有行为、`want_uche_inv == false` 时发 `CACHE_CLEAN (0x31)`，确保零行为意外）。
  - **安全不变量**：`want_uche_inv == false` 分支严格保证 `barrier_uche_invalidated_` 与 `barrier_cche_invalidated_` **绝不被置 `true`**，且保留 `NM_DIRTY_CP_MEM_WRITE` 不被提前清除（与 `indirect_read_only` 一致），确保后续真正需要失效 L2 的读屏障不会被误合并跳过。
  - **回退开关**：`NATIVE_METAL_DISABLE_A740_CACHE_CLEAN_ONLY=1`。

#### 1B. 收敛 A2D `CopyBuf` / `FillBuf` 后置 `zero` 屏障
- **问题定位**：
  - `emitter.cpp:6596`（`NM_CMD_BLIT_COPY_BUFFER` A2D 尾部）调用 `writer.emit_a740_barrier_ex(true, true, true, NM_STAGE_BLIT, 0u, 0u)` —— `dst_stages == 0u` 被统计为 `zero`，且无条件触发 `CCU_INVALIDATE_COLOR + CCU_INVALIDATE_DEPTH + CACHE_INVALIDATE7`！
  - `emitter.cpp:6330`（`NM_CMD_BLIT_FILL_BUFFER` A2D 尾部）调用 `writer.emit_a740_barrier(true, true, true)` —— `src_stages == 0u && dst_stages == 0u`，不仅触发 `CCU_INVALIDATE_* + CACHE_INVALIDATE7`，还因 `src_stages == 0u` 令 `src_has_shader == true` 而**误触发 `want_uche_clean`（`CACHE_FLUSH7`）**，即使此前只有 A2D 写入 CCU、UCHE 根本未被该 blit 写脏！
- **方案设计**：
  - `emitter.cpp:6330`（`BLIT_FILL_BUFFER` A2D 尾部）：将 `emit_a740_barrier(true, true, true)` 改为 `emit_a740_barrier_ex(true, true, true, NM_STAGE_BLIT, NM_STAGE_ALL_COMMANDS, 0u)`（精确标明生产者是 `NM_STAGE_BLIT` 而非 shader，避免误把无关的 `NM_DIRTY_UCHE_WRITE` 拖下水做全 L2 `CACHE_FLUSH7`！）。
  - `emitter.cpp:6596`（`BLIT_COPY_BUFFER` A2D 尾部）：同样把 `dst_stages = 0u` 改为显式 `NM_STAGE_ALL_COMMANDS`（或当后继命令本身就是由 `HazardTracker` 发出的 `NM_CMD_BARRIER(src=BLIT, dst=actual_dst)` 时，跳过重复的内联后置全清——注意只在 `ci + 1 < hdr.command_count` 且 `commands[ci + 1].opcode == NM_CMD_BARRIER` 且 `(commands[ci + 1].inline_args[0] & NM_STAGE_BLIT) != 0` 且 `rem == 0` 时才安全省略，保证独立单发 CopyBuf 绝对不丢同步！）。
  - **安全不变量**：当 `rem > 0`（紧接尾部 `CP_MEM_WRITE` / `CP_MEM_TO_MEM`）或后面没有 `BLIT` 屏障时，仍 100% 发出 CCU 清洗与 UCHE 失效，防止 256B CCU 回写踩踏尾部字节。
  - **回退开关**：`NATIVE_METAL_DISABLE_A2D_BLIT_SCOPED_POST=1`。

#### 1C. `MTLEvent` 信号屏障 + `updateFence:` 阶段闭环 + `zero` 100% 归因日志
- **问题定位**：
  - `emitter.cpp:7831`（`NM_CMD_SIGNAL_FENCE` 且 `event_va != 0ULL`，即 `encodeSignalEvent:`）在写 `CP_MEM_WRITE(event_va, val)` 之前调用 `emit_a740_barrier(true, true, true)` —— 既清空 CCU 又清空整块 L2 UCHE（`invalidate=true`），而实际上 `encodeSignalEvent:` 是“发布之前所有 GPU 写至 DRAM”，只需 **`flush=true, invalidate=false, clean_ccu=true`**（配合 1A 发 `CACHE_CLEAN (0x31)` 写回 UCHE 到 DRAM 而不废除 L2！）；消费侧 `encodeWaitForEvent:`（或跨 submit 内核 prologue）才需要 `invalidate`。
  - `NativeAdrenoMetalV2.mm` 的 `updateFence:` 传入 `dst = 0u`，落入 `zero` 统计；Compute `updateFence:` 可传 `dst = NM_V2_STAGE_COMPUTE`（或配合 `emit_a740_barrier_ex` 仅 flush 不提前 `invalidate`），Blit/Render `updateFence:` 保持保守清洗。
  - 在 `ib_writer.cpp` + `emitter.cpp` 的 `NATIVE_METAL_LOG_FAST_SYNC=1` 中增加按来源细分的 `zero` 计数器（`z_event_sig`、`z_event_wait`、`z_fence`、`z_a2d`、`z_gmem_epi`、`z_other`），上机一次即可把剩余 `uche_clean(zero)` 归因到 100%。
  - **回退开关**：`NATIVE_METAL_DISABLE_SCOPED_EVENT_SIGNAL=1`。

#### Wave 1 涉及文件与主机验证
- 修改仓库：`NativeMetal`（`local/integration-20261202-2077`）
- 修改文件：`cpp/pm4-a740/src/ib_writer.cpp`、`cpp/pm4-a740/src/emitter.cpp`、`objc/NativeAdrenoMetalV2/NativeAdrenoMetalV2.mm`、`cpp/pm4-a740/tests/pm4_a740_test.cpp`
- 主机测试：
  1. `pm4_a740_test` ASan/UBSan `-Werror` 新增 Track H 单测（验证 A740 flush-only 发 `CACHE_CLEAN (0x31)` 零 `CACHE_FLUSH7`/`CACHE_INVALIDATE7` 且不污染 `barrier_uche_invalidated_`；验证 `FillBuf`/`CopyBuf` A2D 不误清无关 UCHE 且 `rem > 0` 必清洗 CCU；验证 `encodeSignalEvent` 发 `CACHE_CLEAN`+`CP_MEM_WRITE` 且 A750 隔离），全 env 开关矩阵 PASS；
  2. `cargo test -p metal-plan --lib`、`cargo test -p backend-xnu-adreno --lib`、`cargo check -p native-metal-v2-ffi --release` 零新增警告；
  3. 仅 payload 构建 `cd88bv` + `codesign --verify --deep --strict` + `bootimg-contents.py` + `kernel-text-budget.py`（`0 B` `__TEXT` 增量）+ 溯源落盘 + 卸载 OS DMG。

---

### Wave 2（内核升级 `cd88bw`）：XNU `DEVELOPMENT` 剥离调试与 Sanitizer 热路径开销

- **来源与出处**：`RXieT/UniXNU`（`clean-sheng-macos27-nativemetal`：`fd81527a` + `9d97dce6` + `61f5828f`）
- **改动清单（`UniXNU` 仓库）**：
  1. 新增 `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-perf-strip-dev-overhead.patch` 并加入 `profiles/os/macos-27.3-26C5035r/patches/xnu/series`：
     - `config/MASTER.arm64.bcm2837`：
       - `IOKIT_DEV`：`[ IOKIT_BASE iokitstats iotracking ]` → `[ IOKIT_BASE ]`
       - `LIBKERN_DEV`：`[ LIBKERN_BASE iotracking ]` → `[ LIBKERN_BASE ]`
       - `PERF_DBG_DEV`：去掉 `lock_stats`、`config_iotrace`、`config_memory_microstackshot`（**保留 `zleaks`** 以维持 `DEVELOPMENT` `z_btlog` ABI 兼容，默认不传 `-zl` 时零开销）
       - `MACH_DEV`：加入 `config_skip_precise_user_kernel_time`，去掉 `importance_trace`
       - `VM_DEV`：去掉 `ubsan_minimal`
     - `osfmk/kern/zalloc.c`：`zone_leaks()` 内用 `#if IOTRACKING ... #else found = 0; #endif` 守卫 `zone_leaks_scan()`，防止无 `iotracking` 时编译/链接失败。
  2. `scripts/build-xnu-4k-baseline.sh`：
     - XNU `make` 参数中显式传入 `UBSAN_MINIMAL_RUNTIME=DEBUG`（避免 `DEVELOPMENT` 配置继续链接最小 UBSan 运行时插桩）。
- **收益与风险评估**：
  - **收益**：
    - 消除全内核锁统计、IOKit 对象分配/释放追踪、每次 syscall 的 user/kernel 精确时间拆账以及内核 UBSan 运行时插桩；
    - 降低游戏与系统服务高频率 ioctl（如 `SUBMIT_MANIFEST_FLEX`、`BoAlloc`/`BoMap`/`BoFree`、音频/触控/Wi-Fi）的 CPU 占用与热量，**直接推迟 2077 基准 60–90 秒区间的 `therm_cap` 触发**；
    - 预期显著缩减 `kernel.macho` `__TEXT` 体积（实测记录 `kernel-text-budget.py` 前后对比，预计余量从 `+14,962 B` 明显扩大）。
  - **风险与防线**：
    - 改动仅限 `macos-27.3-26C5035r` profile 补丁与构建脚本，不影响 iPadOS；
    - 保留 `DEVELOPMENT` 身份、`PE_parse_boot_argn`、`debug=0x14e`、panic screen、`zleaks` ABI 与 prelink 符号；
    - 需完整执行一次 `./unixnu build kernel --os macos-27` + `./unixnu build payload --os macos-27` 并检查 `kernel-text-budget.py`、所有 prelink 驱动符号链接（`Adreno740` / `GopFramebuffer` / `ShengUfs` / `Ath12kWifi` / `AppleKeyStoreState`）零缺失；
    - 实机回归清单：正常进桌面、SSH、Wi-Fi、音频/Music.app、触控/手写笔、睡眠唤醒、`WindowServer` 无异常、2077 断电凉机对比 `cd88bu`/`cd88bv`（重点对比 `therm_cap`、CPU 温度与 8 切片后半程帧率）。

---

### Wave 3（内核驱动升级 `cd88bx`）：硬件 DPU VBlank IRQ + 8-slot 直扫 SMMU + 后台空耗裁剪

#### 3A. SM8550 硬件 DPU VBlank IRQ + 8-slot DPU SMMU 直扫窗口（256 MiB）
- **来源与出处**：`RXieT/GopFramebuffer`（`b326f9a3` + `8851b4c5`）+ `RXieT/ShengUfs`（`a8b42a22`）
- **改动清单**：
  1. `UniXNU-sheng/drivers/ShengUfs/NativeUfs.cpp`：`kDpuSlots` 从 `4` 扩至 `8`（`kDpuSlotBytes = 32 MiB`，直扫窗口 `128 MiB -> 256 MiB`，1 行改动）。
  2. `UniXNU/drivers/GopFramebuffer/NativeLegacyDisplay.cpp` & `NativeLegacyRequest.h`：
     - 接入 SM8550 MDSS (`0xae00000`) / MDP (`0xae01000`) 硬件 `INTF_1` VSync 中断（GIC SPI 83，bit 27），附带 IRQ 风暴自动降级回退至软件 VSync 保护及 `native_legacy_hw_vblank_stats[6]` 观测计数；
     - 扩展扫描槽位匹配 8-slot SMMU、收紧 fence 轮询至 `100 us` 并补强缩放/HiDPI 防崩回退；
     - `setPowerState(0)` 息屏时自动 mask 硬件 VBlank IRQ；
     - **集成冲突预检（关键！）**：先核对本机 `UniXNU/drivers/GopFramebuffer` 与 `UniXNU-sheng/package/LegacyDisplayProbe.cpp` 谁已定义 `native_legacy_panel_off`（本机 `UniXNU-sheng` 多处已 `weak_import` 该符号），避免静态内核链接出现重复定义（duplicate symbol）或覆盖！
- **验证**：
  - 跑通 `GopFramebuffer/Test/check-fence-wait.py`、`check-color-matrix.py` 与 `kernel-text-budget.py`；
  - 上机核实 `native_legacy_hw_vblank_stats` 硬中断计数正常递增且风暴计数为 `0`、120 Hz 桌面滑动与 2077 全屏切换无黑屏/闪烁/掉帧、息屏电流下降且亮屏正常恢复。

#### 3B. 精选后台空耗守护进程裁剪 + 调度参数评估（`UniXNU-sheng`）
- **来源与出处**：`RXieT/UniXNU-sheng`（`d2f49500` + `404040c5`）
- **方案设计**：
  1. **`BootWatchdogPolicy.c` `disable-jobs` 精选裁剪**：
     - 仅屏蔽明确无需且已知空耗 CPU/热量的后台服务（如 `com.apple.PerfPowerServices*`、`com.apple.perfpowermetricd`、`com.apple.tailspind`、`com.apple.spindump`、`com.apple.analyticsd`、`com.apple.osanalytics.osanalyticshelper`、`com.apple.softwareupdateservicesd`、`com.apple.photoanalysisd`、`com.apple.mediaanalysisd`、`com.apple.siriinferenced`、`com.apple.siriknowledged`、`com.apple.siriactionsd`、`com.apple.modelcatalogd`、`com.apple.triald`、`com.apple.triald.system`、`com.apple.eyereliefd`、`com.apple.ndoagent`、`com.apple.amsengagementd`、`com.apple.financed`）；
     - **明确保留** 用户可能依赖的日常服务：`com.apple.findmy.*`、`com.apple.icloud.*`、`com.apple.coreduetd`（与部分系统上下文/接力相关，如观察无用再单独评估）、以及 `com.apple.Safari.PasswordBreachAgent`（已在 `/var/db/com.apple.xpc.launchd/disabled.501.plist` 持久化禁用，若希望清盘重装也免疫则可一并加入）；
     - 同步扩大 `policy[4096]` / `jobs[1024]` 静态缓冲区避免截断（不超 `__DATA` 预算）。
  2. **`gpu-dcvs-span` 与鼠标/swap 唤醒提频**：
     - `gpu-dcvs-span=1` 可先在 `unixnu.toml` boot-args 中做**零重编内核 A/B 测试**（对比当前默认 `3` 在 2077 与桌面轻负载下的 `therm_cap` 与 FPS 表现，实测占优再固化）；
     - 评估 `CpuFreqProbe.cpp` / `GpuPowerProbe.cpp` 监听 `native_legacy_swap_accepted_count` 与鼠标 HID 事件做短暂唤醒提频（仅用于桌面响应加速，对持续满载的 2077 零副作用）。

---

### Wave 4（独立可选）：CoreAudio ~18 ms RT 低延迟（`UniXNU-sheng #182`）
- **来源**：`UniXNU/UniXNU-sheng` PR `#182`（`@witheredAd`，`2026-12-09`）
- **说明**：修复 `AudioProbe.cpp` 300 ms 固定 `kLeadFrames` 与 `ShengAudioPlugIn.c` 延迟双计问题，把 macOS CoreAudio 往返延迟从 `>1.2 s` 降至 `~18 ms RT`。
- **注意**：与 GPU 帧率正交，合入前须单独立项验证 Music.app 播放/FairPlay 与 2077 游戏音频无爆音/断流，不与 Wave 2/3 混在同一镜像里以免干扰排障。

---

## 4. 关键风险、防线与提交流程规范

1. **严格分波验证（一镜像一主题）**：
   - Wave 1（仅 payload `cd88bv`）→ Wave 2（XNU strip DEV `cd88bw`）→ Wave 3（DPU VBlank IRQ + 8-slot + 精选 daemon `cd88bx`），每波均保留上一稳态镜像作为回退基线，且全部走 `fastboot boot` 仅 RAM 启动（每次启动前获取用户当次同意，不刷分区、不动槽位 `b`）。
2. **`kernel-text-budget.py` 与 `porting-record.py` 门禁**：
   - Wave 2/3 重编内核后必跑 `python3 scripts/kernel-text-budget.py` 核对 `__TEXT` 余量；
   - 后续若向 `UniXNU-sheng` 提 PR，推送前必跑 `python3 UniXNU/scripts/porting-record.py check --device <worktree> --base upstream/main`；
   - 若向 `NativeMetal` / `UniXNU` 提 GPU 相关 PR，须同步向 `UniXNU/LLM-Docs` 补充进展文档（所有 push/PR 均先征求用户同意）。
3. **提交与隐私红线**：
   - 严禁任何 AI 署名；显式列举提交文件；不 `--amend`、不 force push、不自动 push；
   - 不写入芯片号、SSH 私钥/地址、局域网 IP、SSID、fastboot 序列号、9 份本地策略文件或原始平板日志。

---

## 5. 推进清单（供跨会话接力）

- [ ] **Wave 0**：点亮平板并关掉 `Activity Monitor` 后，在当前驻留 `cd88bu` 上跑 **Run 3（断电凉机无剖析器基准）** + **Run 4（`echo 100 > /tmp/nm_prof_trigger_${PID}` 完整 100-submit `P0-1`）**，补全 `HANDOFF.md` `0-cd88bu` 凉机实测数据。
- [ ] **Wave 1（`cd88bv`，仅 payload）**：落地 1A（A740 flush-only `CACHE_CLEAN 0x31`）+ 1B（A2D `CopyBuf`/`FillBuf` 阶段化后置屏障）+ 1C（`MTLEvent` `encodeSignalEvent` flush-only + `zero` 全归因日志），跑通 Track H 全模式 ASan/UBSan + Rust 测试并实机 A/B 验证。
- [ ] **Wave 2（`cd88bw`，XNU 内核）**：移植 `macos-perf-strip-dev-overhead.patch` + `UBSAN_MINIMAL_RUNTIME=DEBUG`，验证 `kernel-text-budget.py` `__TEXT` 释放幅度，实机对比温控与 2077 帧率。
- [ ] **Wave 3（`cd88bx`，显示/电源内核驱动）**：移植 `GopFramebuffer` 硬件 DPU VBlank IRQ（SPI 83）+ `ShengUfs` 8-slot SMMU + 精选 `BootWatchdogPolicy.c` 后台裁剪 + `gpu-dcvs-span=1` A/B。
- [ ] **Wave 4（独立可选）**：评估并单独验证 `UniXNU-sheng #182`（CoreAudio ~18 ms RT 延迟）。
