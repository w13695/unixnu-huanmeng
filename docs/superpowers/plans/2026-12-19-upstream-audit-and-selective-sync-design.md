# 上游优化代码级审计、因果隔离与选择性合入设计方案

- **日期**：2026-12-19
- **目标平台**：小米平板 6S Pro（`sheng`，SM8550 8 核，Adreno 740，本机 12 GiB LPDDR5X），macOS 27.3（`macos-27.3-26C5035r`，`xnu-12377.121.6`，原生 16 KiB CPU 页 + 4 KiB GPU SMMU）
- **本机工具链**：Xcode 27.3（`Build 27C47`）/ Apple clang 21.0.0（`clang-2100.5.3.3`）/ `ld-27200`
- **状态**：设计方案已定稿（只读代码审计完成，尚未执行合入；Not run on hardware）
- **关联文档**：[`HANDOFF.md`](../../../HANDOFF.md)、[`docs/issues/2026-12-17-weather-vfx-freeze-reset.md`](../../issues/2026-12-17-weather-vfx-freeze-reset.md)、[`docs/superpowers/plans/2026-12-18-sheng-native-16k-page-tables.md`](2026-12-18-sheng-native-16k-page-tables.md)、[`docs/superpowers/plans/2026-12-17-sheng-usbc-dp-external-display.md`](2026-12-17-sheng-usbc-dp-external-display.md)

---

## 1. 背景与总体目标

上游 `UniXNU` 组织在 2026-12-17 至 2026-12-18 连续合入了两大波大改：
1. **v2 16K/NativeMetal 大重构**（`UniXNU #381` +44.9k 行、`UniXNU-sheng #201` +29.9k/-11.6k 行、`UniXNU-sm8550-common #4`、`NativeMetal #76` 及全部子模块同步，随后伴随 25+ 笔编译/链接/目标补丁直至 `UniXNU @ d85c45e8`、`UniXNU-sheng @ 6631a6b9`）；
2. **`feat/snapdragon-hackintosh-opts` 优化合集**（`UniXNU #385`、`NativeMetal #78` +7.6k 行、`Ath12kWifi #23`、`DarwinBoot #12`、`ArmCpu #13`、`uefi-sheng #12`）。

本方案综合了两方面实证输入：
- **本机实时代码级审计**（逐行对照当前本机实际工作树、`xnu-12377.121.6`、pinned Mesa `85fda3b36405` 与 Xcode 27.3 工具链）；
- **严格的实验因果隔离、全兼容元组封存（Tuple Freeze）、配对管线硬约束、上游 Issue #180/#181/#185 护栏，以及天气冻结问题（[`2026-12-17-weather-vfx-freeze-reset.md`](../../issues/2026-12-17-weather-vfx-freeze-reset.md) 仍为未解决）的 A/B 验收纪律**。

核心工程原则：
1. **先封存、不动树（Phase 0）**：在做任何 `pull` / `merge` / `rebase` / `clean` / `reset` / `cherry-pick` 之前，先只读封存本机工作树完整状态与全兼容性元组（含 dirty/untracked hash、两阶段上游对照、Xcode/ld、显式 `--os macos-27`、RAM 目标、UEFI pin、启动方式）。
2. **禁止跨因果域混测**：GPU/天气 A/B、内核/工具低风险补丁、显示/构建/Wi-Fi（`UniXNU-sheng` / `Ath12kWifi`）、UEFI 12 GiB 冷启动与 `29ae992`/`00fb7c3` 全管线大版本迁移必须彻底分轨隔离；任何无法解释的变量变化立即回退。
3. **拒绝盲目 rebase 或单拆强耦合管线**：绝不直接从严重分叉的公开 fork（`zus12873/UniXNU-sheng @ bc05635a`）或上游主线 pull/merge，也绝不将 `Adreno740 29ae992/00fb7c3`（及 `b3244e0`）单独合入旧 `NativeMetal` 宣称“安全更新”。

```mermaid
flowchart TD
    P0["Phase 0: 只读封存全元组 Manifest + 天气基线保存 (不清理/不动树)"] --> TA
    P0 --> TB
    subgraph TA["Track A: 天气冻结与 GPU 因果隔离轨 (暂停 C4 / --allow-fault)"]
        A1["保存当前天气基线 (确认 cbd0dca==6093143 与 recovery 6 笔已在本地)"] --> A2["基线 5冷+5热+10min 验收 (含 batch/recovery/SMMU 遥测)"]
        A2 --> A3["如有新 recovery/hangcheck 诊断改动: 逐提交/最小组合独立 A/B"]
    end
    subgraph TB["Track B: 独立分轨的选择性上游优化合入"]
        W1A["Wave 1A: 内核/主机工具低风险补丁 (零 GPU/显示/Wi-Fi 污染)"]
        W1B["Wave 1B: NativeMetal 零缓存失效安全优化 (独立 worktree A/B)"]
        W1C["Wave 1C: sheng 构建/显示/Wi-Fi 独立轨 (-Os / BootLog / Ath12k #21差集)"]
        W2A["Wave 2A: 修 Bug 后编译器/fast-chain + uefi-sheng 12G 安全裁切 (冷启+fastboot双验)"]
        W2B["Wave 2B: ArmSmmu4K 2M/64K + ShengUfs 修正版 WB (专项门控 A/B)"]
        W3["Wave 3: 根因收窄后才开全管线独立 worktree (Adreno740 29ae992+b3244e0 + NativeMetal v6/v12 + DPU + OS profile)"]
    end
    A3 -. "仅在天气根因收窄后解锁" .-> W3
```

---

## 2. 本机实况核对与外部对照纠偏（Live Mac Ground Truth，2026-12-19 10:22）

公开 fork（`zus12873/UniXNU-sheng @ bc05635a`，2026-11-16）与官方主线 `6631a6b9` 已严重分叉（official ahead 922 / fork behind 660，merge-base `7562a779`），且公开 `HANDOFF` 不能替代本机实际工作树状态。以下为本机只读实测核对结果：

| 检查项 | 本机实时实测状态（2026-12-19 10:22） | 对计划的影响 |
|---|---|---|
| **本机最新基线 HEAD** | Root `. @ aeaf8d0`；`UniXNU @ 515bde01`（含 `GopFramebuffer @ 77306f6` selector 82 + `ArmCpu @ f83b564` 合盖外屏算力）；`UniXNU-sheng @ 84eaf66`；`UniXNU-sheng-feat-usbc-dp @ fb566fb`；`NativeMetal @ 0758560`；`uefi-sheng @ ec496e3f` | 所有合入均须基于最新 `515bde01` / `fb566fb`（已含合盖防卡顿与 selector 82 修复），而非旧基线。 |
| **本机工具链（Issue #181 相关）** | **Xcode 27.3 (`Build 27C47`) / Apple clang 21.0.0 (`clang-2100.5.3.3`) / `ld-27200`** | 与 CI 的 Xcode 26.6 不同，本机 Xcode 27.3 对 `__auth_ptr` 弱符号隐式耦合极严格（见第 3.2 节 Issue #181 护栏），必须固化全元组。 |
| **`Adreno740 6093143 / 5c79c4f`（PR #38 SMMU retry）** | **已逐行存在于本机 `Adreno740 @ f98fc68`（对应本地 cherry-pick `cbd0dca`）**；`diff -u` 核对补丁正文 **0 字节差异**（两处 `observe*` 均已覆盖，含 `native_adreno_smmu_observe_diag[12]`，`ArmSmmu4K @ 16cdcab1` 已配对） | **无需重复 cherry-pick**；在 Phase 0 静态复核并保留其 12 字诊断遥测进天气基线采集，同时监控 observe 竞争与延迟。 |
| **`Adreno740` Recovery/Hangcheck 6 笔（`9578923`、`2a91aa1`、`172f53f`、`a8fa18f`、`031f35c`、`54b41b8`）** | **已按内容存在于本机 `Adreno740 @ f98fc68`**（本地变基 SHA 为 `a7219e6`、`87371ec`、`4aeb7b9`、`4afa955`、`88241fa`、`7e8d248`，已核对 `bvProgressState`、`findFault`、ring-switch 归责与跨 AS 隔离代码） | 后续若调整任何 recovery/hangcheck 逻辑（如相对 `8ca013b`/`6234264` 或新上游诊断），仍严守**逐提交/最小组合 A/B**，绝不整批混入；且不得与 `gGpuHfiReady` 门控叠出恢复死锁。 |
| **`GpuPowerProbe.cpp` `gGpuHfiReady` 门控** | `gpuRestart()` 内的门控已在 `72d2118` / `84eaf66` 回退（`gpuRestart` 中 `0` 处引用）；仅 `sheng_gpu_sleep_quiesce()`（`GpuPowerProbe.cpp:2641`）保留检查 | 离线审计继续强制校验 `GpuPowerProbe.o` `gpuRestart` 对 `gGpuHfiReady` 引用为 `0`。 |
| **`NativeMetal 5c460ad`** | 已在本机 `0758560` 中；如 [`2026-12-17-weather-vfx-freeze-reset.md`](../../issues/2026-12-17-weather-vfx-freeze-reset.md) 实证，关闭 LRZ 与 Tier-2 仍曾冻结 | **不将其当作已证实的天气冻结根因修复**；天气问题仍保持未解决状态，须走完整 5 冷 + 5 热 + 10 分钟验收门禁。 |
| **本机工作树未跟踪/脏状态** | `UniXNU-sheng-feat-usbc-dp/drivers/Ath12kWifi` 存在未跟踪 `deps` 与 `tools/__pycache__`；`UniXNU-sheng` 有 9 份本地根卷策略修改；`UniXNU/drivers/DarwinBoot` 有 `Test/__pycache__`；`NativeMetal` 有 `tools/nm-a740-vsc-smoke/out/` | Phase 0 原样封存 exact SHA + dirty/untracked hash，绝不顺手 `git clean` 或更新 `Ath12kWifi`。 |
| **上游两阶段演化语义** | `UniXNU/UniXNU-sheng` 先在 2026-12-16 合入我们来源的 **PR #183（`d2e65cc1`）**，随后经 PR #201（`a5feb233`）推进到 registry pin `1f843ea` 及当前 post-merge head **`6631a6b9`**（比 `1f843ea` 多 7 笔） | Manifest 拆分为「PR #183 合入点 `d2e65cc1`」「registry pin `1f843ea`」「post-merge head `6631a6b9`」「本机工作树 `fb566fb`」「公开 fork `bc05635a`」五栏对照，不再将 PR #183 误判为未知第三方改动。 |

---

## 3. 风险分类与强制工程护栏

### 3.1 上游风险六级分类

1. **优先可控项（静态核对 + 遥测留存）— `Adreno740 6093143 / 5c79c4f`（SMMU retry）**：
   - 仅在 `StateMismatch + ttbr0_switched` 时最多重试约 200 µs 并记 12 诊断字，可避免 `VmFailStatus=7 / VmFailDetached=1 / ContextFaultCount=0` 毒化 GPU VM。
   - 本机已确认以 `cbd0dca` 等价合入；Phase 0 静态核对两处 `observe` 调用并确认无本地覆盖风险，在天气 A/B 期间持续采集 `native_adreno_smmu_observe_diag[12]` 观测是否有 observe 竞争或延迟放大。
2. **高风险、绝对不可混入天气 A/B 且不可单拆 — `Adreno740 29ae992 / 00fb7c3`**：
   - 44 文件、约 `+2678/-336`，横跨 16K/4K hybrid、Method 21/5、preempt、ring/VM、GPU-DPU scanout sync；且本机逐行审计已额外抓出 3 处实锤阻断缺陷：**16K 下禁用 `NativeAdrenoPoolMapRange()`**、**`NativeAdrenoScanoutSync.h` 静态 `gScanoutWriterPages` 吃掉 +128 KiB `__DATA`**（超当前 `+18 KiB` 余量 7 倍）、**未验证的 XNU 私有 ABI `pmap_batch_set_cache_attributes`**。
   - **配对管线硬约束**：官方 `Adreno740` README 明确要求与 `UniXNU/NativeMetal` 配对；`NativeMetal` README 亦定义完整管线为 `NativeAdrenoMetalV2 → AIR→NIR→IR3 → metal-plan → PM4 → backend-xnu-adreno → Adreno740` 并同步支持 hybrid 16K/4K、Method 21、UBWC/DPU scanout、120Hz pacing。**绝不能**把 `29ae992/00fb7c3` 单独合入 `Adreno740` 继续搭配旧 `NativeMetal`，必须作为整套 profile 大版本迁移，**仅在天气根因收窄后**于独立 worktree 中配套 `Adreno740 + NativeMetal + GopFramebuffer + UniXNU-sheng + OS profile` 成套验证。
3. **中高风险 — `Adreno740 b3244e0`（双 ring fences）**：
   - 旧 `NativeMetal`/ABI 下可能产生未初始化或错误 fence；不能单独宣称修复 hang，只能随 `scanout-sync` 在 Wave 3 全管线 worktree 中成套验证。
4. **Recovery / Hangcheck 诊断系列（`9578923`..`54b41b8` 及后续任意 recovery 改动）**：
   - 改变进度判断、ring-switch 归责、fault 隔离、hung CP snapshot 与恢复时序。整批合入可能把可观测冻结变成 silent retry，或与任何 `gGpuHfiReady` fail-closed 门控叠加造成恢复死锁。本机已含 `a7219e6..7e8d248` 且已回退 `gpuRestart` 中的 `gGpuHfiReady`；后续任何新增 recovery/hangcheck 改动必须**逐提交或最小组合在独立 worktree 中 A/B 验证**，并明确标注其来源（fork/main 证据不等同官方 registry 基线）。
5. **`UniXNU-sheng` 主线相对 registry pin `1f843ea` 的变化（`6631a6b9`、`a803e96` 等）**：
   - 包含 RAM-map/UEFI pin、16K prelink/headroom（`-Os`）、`Ath12kWifi`（含 PR #23 `wmi.c:6349` UAF 缺陷与爆 `__TEXT` 风险）、`BootDiag`/`BootLog`、`LegacyDisplay`/`WifiAwdl`、`ShengDpu9Backend` 未接通原型及打包脚本改写——**均不是天气 hang 修复**。
   - 严禁混入天气/GPU A/B（否则污染 Wi-Fi/内核输入、显示/链接/prelink、内存布局与诊断路径）；`Ath12kWifi` 必须精确记录 SHA + dirty/untracked hash，不顺手更新；全部归入独立 `Wave 1C`（显示/构建/Wi-Fi 另测）。
6. **`NativeMetal 5c460ad` 与 `NativeMetal` PR #78（`0f69533`/`4e2c112`/`c4bb57a`）实锤缺陷**：
   - `5c460ad` 仅涉 AIR→NIR `coherent/volatile` 与 `<16×16` LRZ，已有日志证关闭 LRZ/Tier-2 仍可冻结，**不视为已证实天气修复**。
   - 本机逐行审计在 `NativeMetal #78` 额外实锤 **8 处必须跳过或先修 Bug 的缺陷**：
     1. `sysmem_fast_chain_`（`sysmem_3d.cpp:1407`）硬编码 `FLUSH_PER_OVERLAP_AND_OVERWRITE (0x1)`，直接回归本地 `eaadda4` A740 `FLUSH_PER_OVERLAP (0x3)`；
     2. `0f69533` 恢复 `load_global` `ACCESS_CAN_REORDER` 且默认开 `NM_AIR_PREAMBLE_GLOBAL_OPT=1`（回归 `2df79b9` 天气 SMMU fault），且 `NmAirFunctionDesc` 仍截断 `char name[256]`（回归 `7b9b83a` 相册 HDR 黑屏）；
     3. `rewrite_disjoint_ior_to_iadd` 与 `opt_lower_addr_imul_to_24bit` 漏查 `swizzle[0] == 0` / `num_components == 1`（静默误编译向量常量）；
     4. `opt_loop_strength_reduction` 与 `opt_partial_unroll_4x` 漏查 `num_components == 1`（`nir_validate_shader` 崩溃）+ 32 位 `trips` 回绕 0 + 漏补 `widen_fp16_div_for_ftz` 回滚路径；
     5. `_fastSpecLut` `__unsafe_unretained` 并发覆写 UAF + 漏 key `wantWgsSpecDisp`；
     6. `NM_V2_DIRECT_WAIT`（默认开）破坏 Metal 同队列 `completedHandler` 严格保序语义；
     7. `NM_V2_FAST_RO_DEALLOC`（默认开）漏统计非 physRange 渲染写与 `useHeap:` 间参缓冲写；
     8. 懒 `vmObjectId` 存在非原子数据竞态与解锁后 VA 复用误判；`sEnable8BitGlobalStore`（默认开）移除 A740 SSBO 硬件越界保护。

### 3.2 上游未关闭 Issue #180 / #181 / #185 硬护栏

- **Issue #180（OPEN）**：裸用 `--os 27` 会静默选中 iPadOS 而非 macOS。所有构建、dry-run 与 manifest **必须显式指定 `--os macos-27`**，杜绝把错误 OS profile 误判为 GPU 回归。
- **Issue #181（OPEN，已厘清根因）**：`CpuFreqProbe` 在 Xcode 27.2+ 下链接 `native_adreno_submit_count` 报 `__auth_ptr` 失败，**根因不是 Xcode Bug，而是 device 与 core 的隐式版本耦合**（`UniXNU-sheng >= PR #177` 要求 `UniXNU core >= 0ae5817` 携带 `Adreno740 PR #37` 导出符号，Xcode 26.6 较宽容而 Xcode 27.2/27.3 暴露问题）。因此兼容性**绝不能只记 root SHA**，必须锁定完整兼容元组：
  `device SHA + UniXNU core SHA + Adreno740 SHA + NativeMetal SHA + UEFI SHA + Xcode/ld + --os macos-27 + RAM target + boot mode`。
- **Issue #185（OPEN）**：`12 GiB` 目标可能出现 `fastboot boot` 成功但**冷启动回退 Fastboot**。因此 `12 GiB` 必须作为独立 RAM/UEFI 目标验证，且每次涉及 UEFI/memory-map/boot 的改动都必须**分别验证并记录 `fastboot boot` 与冷启动（cold boot）结果**，不得用 8/16 GiB 或 `fastboot boot` 结论外推。

### 3.3 其余坚决跳过的上游实锤坑点

- **`AppleKeyStoreState` 上游主线**：缺失本地 `c4f2f650` OOL `prepare()`/`complete()`（开机直接 `IOGMD: not wired` panic）、缺失 `-6` `systemKeychain` 豁免与 selector 31（锁屏设置崩溃），且 selector 43 消耗 **>8.5 KiB 内核栈**。
- **`ShengUfs` 上游直合**：缺失本地 `1157f08` 16K `configureVerification()` 修复（`+ 4096` vs `+ PAGE_SIZE`）；`WriteBooster.h` 永久开启 JEDEC `0x0f` 显式刷新且 slot-0 超时遗留 `gOutstanding` 毒化风险。
- **`DarwinBoot` 上游直合**：仍用 `BLOCK_SIZE = SIZE_2MB`（破坏本地 16K 32 MiB 启动布局与 `HeadPrefix`）。
- **`UniXNU` PR #381 16K 直合**：缺失本地 `27810fc4` `cshash-timebase-fixup-revalidation.patch`（无此补丁 16K `/sbin/fsck` 报 `EBADEXEC (85)`）。
- **`UniXNU` `arm64-aff2-mpidr-and-16cpus` & `ArmCpu` 16 核**：SM8550 8 核 `Aff2=0`，零收益且白耗 `~3.4 KiB` `__DATA`。
- **`GopFramebuffer` 上游直合**：本地 `77306f6` 有 22 笔上游缺失的实机修复（2 层 DPU 合成、睡眠 MMIO 保护、64 槽无锁表、selector 82 `protectionBits() -> 0`、AirPlay 缩放、Night Shift、硬件 VBlank）。

---

## 4. 全仓上游代码审计总表（6 主仓 + 18 子模块 + QcomIris）

| 仓库 / 模块 | 本机实时基线 | 上游最新 | 归属轨道 / 判定 | 核心理由与风险提示 |
|---|---|---|---|---|
| **Phase 0 封存** | 全仓实时快照 | — | **Phase 0 必做（零写树）** | 固化全兼容元组（含 Xcode 27.3 / `ld-27200`、`--os macos-27`、12G RAM/UEFI、cold vs fastboot、dirty/untracked hash、PR #183 vs `6631a6b9` 两阶段对照）与天气基线 |
| `Adreno740` (`6093143` SMMU retry + `9578923..54b41b8` recovery 6 笔) | `f98fc68`（已含 `cbd0dca` 及 `a7219e6..7e8d248`） | `0bd6c5e4` | **Track A 核对/遥测** | 本机已逐字节包含，无需重打；继续在天气 A/B 中记录 `native_adreno_smmu_observe_diag[12]`；禁止回退 `gGpuHfiReady` 修复 |
| `Adreno740` (`zero_page_`) | `f98fc68` | `29ae9924` | **Wave 1B 可选 cherry-pick** | 仅 20 行 IOVA `0x0` 64 KiB 只读零页防 null-CBV fault；独立 A/B |
| `Adreno740` (`29ae992`/`00fb7c3` + `b3244e0`) | `f98fc68` | `0bd6c5e4` | **Wave 3 延后（全管线隔离）** | 44 文件大版本迁移；严禁单拆配旧 `NativeMetal`，须修 16K 池退化 / +128 KiB `__DATA` / `pmap_batch` 并配套 `NativeMetal`+DPU+OS profile |
| `UniXNU` (PR #385 6+1 补丁 + PR #381 `bindfs` / `non-cprotect` / `6c6f8367`) | `515bde01` | `d85c45e8` | **Wave 1A 必合** | `user-ssbs` + `commpage-crypto`（修 EL0 缺硬件加解密与 SSBS）+ `necp` + `shutdown` + 2 panic 守卫 + 加固版 `bt-h4-pacfix`（改 `set_user_saved_state_pc`+校验 `lr`）+ `bindfs` 持久缓存 + `non-cprotect` + panic screen 缩体积；零 GPU 因果污染 |
| `UniXNU` (`XnuPrelink` + `SoftwareAES` + `DarwinBoot` 精选) | `cece654a` / `94767e2c` / `6c6709e4` | `6f4a567b` / `6940b69c` / `f4fda813` | **Wave 1A 必合** | `XnuPrelink`（0 B 内核成本，注意 `__NATIVE_DATA` 若触发须实机验证）；`SoftwareAES`（全保遥测+ECB/CTR）；`DarwinBoot` 保留 32M/16K 只合入绿块刷缓存+16 次 GetMap+TGran16 |
| `UniXNU` (PR #385 Mesa 3 个 `ir3` 补丁) | `515bde01` | `6c8423f5` | **Wave 2A 适配合入** | 先修共享半精度 `num-192`、非原子 `s_en`、排除 `OPC_WMM`、`do_simp=0` 膨胀与支配树边角；须重编 `libfreedreno_ir3.a` |
| `UniXNU` (`launch-constraint-kpi`, `16cpus`, `apple-auth-compat`, 上游 16K) | `515bde01` | `d85c45e8` | **跳过** | `26C5035r` AMFI 未用且 `no-lc=1`；8 核 `Aff2=0`；iOS27 套件；上游缺 `27810fc4` `fsck` 修复 |
| `NativeMetal` (PR #78 零缓存失效安全包) | `0758560` | `91d38c1e` | **Wave 1B 独立 A/B** | 不改 ABI v5/Cache v11：in-pass SYSMEM barrier+1-WFI FB-fetch、`mrt_dirty_mask`、`IovaAllocator` fallback、`WAIT_SPIN_US`、`apply_gfx_const_partition(128/384)`、`CC_SHA256`、`FcListCache`、`SMALL_TPG_SINGLE`、`CS_SINGLE_LOW_OCC`、`sink_loop_sfu`、`narrow_rw`、Transient BO 高水位清零、`NMV2VideoLease`、`&BGA` 16-line、inline satisfied wait、pure-compute cap=128、RT purge-zero skip、FPConfig |
| `NativeMetal` (`sysmem_fast_chain_` + 4 个修 Bug 后 NIR pass) | `0758560` | `91d38c1e` | **Wave 2A 独立 A/B** | 修 `sysmem_3d.cpp:1407` A740 `FLUSH_PER_OVERLAP`；修 `ior_to_iadd`/`imul24`/`LSR`/`unroll4` 向量分量/swizzle/溢出 Bug 与 `widen_fp16_div_for_ftz` 回滚 |
| `NativeMetal` (ABI v6 / Cache v12 / BF16 / SGM / OpenCL / UBO-WGS) | `0758560` | `91d38c1e` | **Wave 3 延后（全管线）** | 失效全量 `.nmir3` 缓存；合入须保 `const char *name`、`load_global` 默认关、`atomic_access`，修 `_fastSpecLut` UAF/漏 key 与 `__entry_` 误判 |
| `NativeMetal` (`DIRECT_WAIT` / `FAST_RO_DEALLOC` / 懒 `vmObjectId` / `8bitGlobalStore` / `SCISSOR_FBF_ELISION` / iOS27) | `0758560` | `91d38c1e` | **跳过** | 均存在实锤并发/保序/UAF/SMMU fault 缺陷或 iOS/16G+ 无效项 |
| `UniXNU-sheng` (#210 `-Os` + #208 `BootLog` 16K 守卫) | `fb566fb` | `6631a6b9` | **Wave 1C（与 GPU A/B 隔离另测）** | 释放约 200–400 KiB `__PRELINK_TEXT` 余量；消除 16K 死弱符号；严禁混入天气 A/B |
| `Ath12kWifi` (PR #21 差集 + `mon-dot11-offset`) | `70c9b342` | `b5c542ab` | **Wave 1C（与 GPU A/B 隔离另测）** | `lx.h` `#ifndef PAGE_SIZE` + `fast-scan-no-11d`（省 4.88s 卡顿）+ 跳 6G + `mon-dot11-offset`；**跳过 PR #23（`wmi.c:6349` UAF + 爆 `__TEXT`）**；严禁顺手改 dirty 状态 |
| `uefi-sheng` (PR #12 安全裁切 + `SHENG_RAM_GB`) | `ec496e3f` | `5ab39e04` | **Wave 2A（12G 冷启+fastboot 双验）** | 保留本地 `1f116c58` 5 项加固，补 `0xD4D00000` / `0xF3800000`（HyperOS 3 VM）/ `0xE7CB0000` 12G 保留 / `0x8B9D00000` 上限；按 Issue #185 分别验冷启与 `fastboot boot` |
| `ArmSmmu4K` (2M L2 块 + 64K `CONTIG`) & `ShengUfs` (`dpuTlbFlushRange` + 修正版 WB) | `16cdcab1` / `05f05fde` | `caa70b01` / `31f953f4` | **Wave 2B（独立门控专项验证）** | `ArmSmmu4K` 须保 PR #5 并防局部拆分 OOM 毒化；`ShengUfs` 须保 `1157f08` 16K 修复、去永久 `0x0f` 刷新、修 slot-0 超时毒化并默认 `native-ufs-wb=0` |
| `UniXNU-sheng` (`ShengDpu9Backend`, `package.sh`, #202–#209) / `UniXNU-sm8550-common` / `GopFramebuffer` / `AppleKeyStoreState` / `ArmCpu` / `ShengNovatekTouch` / `ShengHidInput` / `QcomIris` / `QcomBaseband` / `RamBlock` / `QcaBluetooth` / `AdrenoMetal` | 各自实时 HEAD | 各自上游 | **跳过** | 本地已更强（`GopFramebuffer @ 77306f6` 22 笔、`AppleKeyStoreState @ c4f2f650` 3 项防崩修复、`ArmCpu @ f83b564`）、或逐字节一致、或为未接通原型/非 macOS/已废弃 |
| `LLM-Docs` | `cc80d23` | `90f1a318` | **Wave 1A 同步** | 零本地提交，仅文档 fast-forward |

---

## 5. 分阶段实施方案

### Phase 0：只读基线封存与全元组 Manifest（前置硬门禁，零工作树修改）

在触碰任何代码或执行任何 git 写操作前，先通过**只读脚本**生成并落盘基线封存清单（严禁写入芯片号、平板 IP/SSID/私钥/序列号、本地 9 份根卷策略内容或厂商固件）：

- **新建脚本**：`scripts/freeze-baseline-manifest.py`（纯标准库 Python），输出脱敏快照至 `docs/superpowers/plans/2026-12-19-upstream-sync-baseline-manifest.md`（或外置构建快照目录）：
  1. **Root 仓**：SHA、分支、diff stat、untracked 列表、ignored 顶层目录清单；
  2. **全部嵌套仓与子模块**：每个仓的 exact SHA、remote URL、branch/detached 状态、**dirty diff SHA-256 与 untracked 文件列表/SHA-256**（含 `Ath12kWifi` 的 `deps`/`__pycache__`、`UniXNU-sheng` 9 份策略路径标记、`DarwinBoot` `__pycache__`、`NativeMetal` 输出目录）；
  3. **五栏基线对照矩阵**：本机实际工作树 vs 官方 registry pin（`1f843ea`）vs 官方两阶段（`PR #183 @ d2e65cc1` 与 `post-merge head @ 6631a6b9`）vs 公开 fork（`bc05635a`）vs 公开已验证 PR 批次；
  4. **完整构建与运行兼容元组**：`device SHA + UniXNU core SHA + Adreno740 SHA + NativeMetal SHA + UEFI SHA + Xcode 27.3 (27C47) / clang 21.0.0 / ld-27200 + --os macos-27 + RAM target (12 GiB) + UEFI pin + boot mode (fastboot boot / cold boot) + boot-args + GPU flags + 制品哈希`；
  5. **静态验证与 Dry-Run**：复核 `Adreno740` 本地 `cbd0dca` vs 上游 `6093143` 两处 `observe*` 等价、复核 `GpuPowerProbe.cpp` `gpuRestart` 0 处 `gGpuHfiReady`，并显式传 `--os macos-27` 执行打包 dry-run 与主机基线检查。

---

### Track A：天气冻结基线保护与 GPU 因果隔离轨

在 [`2026-12-17-weather-vfx-freeze-reset.md`](../../issues/2026-12-17-weather-vfx-freeze-reset.md) 正式关闭前，严守以下边界：
- 保存当前天气基线记录，继续**暂停 `C4` 与 `--allow-fault`**；
- 不将 `NativeMetal @ 5c460ad` 视为已证实天气修复；
- GPU A/B 测试期间冻结 UEFI、display、Wi-Fi 与 `Adreno740` 其余输入不变，每次只改动一个聚焦提交或完整依赖链；
- 仅当天气基线通过 **5 次冷启动 + 5 次热启动 + 持续 10 分钟无 freeze/reboot** 且完整保存 `batch`、`recovery`、`SMMU`（含 `native_adreno_smmu_observe_diag[12]`）遥测后，才解锁 Wave 3 全管线迁移。

---

### Track B：分波次、独立 worktree 隔离合入上游精选优化

> 所有修改先在独立隔离 worktree 中实施与主机验证，不污染现有基线工作树；提交严守零 AI 署名、逐文件 stage、不 `--amend`、不自动 push。

#### Wave 1A：`UniXNU` 内核补丁 + 主机工具安全更新（零 GPU/显示/Wi-Fi 因果污染）

- **`UniXNU/patches/xnu-12377/` 与 `profiles/`**：
  - `[NEW]` `arm64-user-ssbs-default.patch`（源自 `6c8423f5`：EL0 动态 `PSR64_SSBS_64`，`user-ssbs=0` 可退回，EL1 保持 `0`）；
  - `[NEW]` `arm64-commpage-crypto-from-isar0.patch`（源自 `6c8423f5`：动态探测 `ID_AA64ISAR0_EL1` 向 EL0 通告 AES/PMULL/SHA1/SHA256 与 `kHasARMv8Crypto`）；
  - `[NEW]` `necp-signing-id-without-appid.patch`、`shutdown-initproc-fault-and-proc-rele-guard.patch`、`arm-save-panic-info-null-guard.patch`、`pe-nested-panic-null-info.patch`（源自 `6c8423f5`）；
  - `[NEW]` `bindfs-stable-fsid-uuid-and-ls-store-persist.patch`（源自 `6bd44c8b` + `4a8355fa`：跨重启保留 LaunchServices/IconServices 缓存）与 `native-non-cprotect-compat.patch`（源自 `6bd44c8b` + `1243b883`：修 `open_dprotected_np` 创建 `EINVAL`）；
  - `[NEW]` `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-bt-h4-prestop-pac-guard.patch`（源自 `6c8423f5`，**加固**：`set_saved_state_pc` → `set_user_saved_state_pc` 兼容 RELEASE，并校验 `lr < MACH_VM_MAX_ADDRESS`）；
  - `[MODIFY]` `profiles/arch/arm64e/patches/xnu/series`（确保 `arm64-user-ssbs-default` 排在 `arm64-commpage-crypto-from-isar0` 之前）与 `profiles/os/macos-27.3-26C5035r/patches/xnu/series`；
  - `[MODIFY]` `UniXNU/scripts/xnu-panic-screen.c` 与 `UniXNU/scripts/patch-xnu-entry-probe.py`（源自 `6c6f8367`：缩减 panic screen 体积并支持扫描 16K 入口零填充）。
- **`UniXNU` 低风险子模块 + `LLM-Docs`**：
  - `UniXNU/kits/XnuPrelink`：`cece654a` → `6f4a567b`（纯主机工具 0 B 内核成本；保留 `cece654a` 裁剪；注：Tier-2 `__NATIVE_DATA` 溢出段若未来触发需实机验证 `arm_vm_init`）；
  - `UniXNU/drivers/SoftwareAES`：`94767e2c` → `6940b69c`（100% 保留 `kern.unixnu_fairplay_diag` 遥测与密钥派生，增 ECB/CTR/空 IV + 563 行 ASan/UBSan 测试）；
  - `UniXNU/drivers/DarwinBoot`：在本地 `6c6709e4` 上 cherry-pick `Entry.S` 绿块清缓存、`GetMap` 16 次重试/256 槽、EBS 失败日志、`TGran16` 日志（**保留本地 `SIZE_32MB` 16K 与 12G 窗口布局**）；
  - `LLM-Docs`：fast-forward 至 `upstream/main` (`90f1a318`)。

#### Wave 1B：`NativeMetal` 零 `.nmir3` 缓存失效安全包（独立 GPU A/B 轨，不与 Wave 1C 混测）

在 `NativeMetal @ 0758560` 独立 worktree 中合入（完整保留 ABI v5、Cache v11、`const char *name`、`widen_fp16_div_for_ftz`、`ACCESS_CAN_REORDER` 默认关、`eaadda4` A740 `FLUSH_PER_OVERLAP`、`0758560` 间参编码器）：

- **PM4 与 Rust**（`cpp/pm4-a740/`、`rust/backend-xnu-adreno/`、`rust/native-metal-v2-ffi/`）：
  - In-pass SYSMEM `NM_CMD_BARRIER` 修复 + 统一精简 1-WFI `emit_a740_fb_fetch_barrier()`；
  - `sysmem_mrt_dirty_mask_`；
  - `IovaAllocator` 对齐降级回退（`2M → 64K → min_align`，严守 `min_align >= 4K`）；
  - `NM_V2_WAIT_SPIN_US` 有界 fence 自旋（默认 45 µs，`0` 关闭）。
- **AIR-to-NIR 零缓存失效子集**（`cpp/air-to-nir/src/`）：
  - `apply_gfx_const_partition`（`128/384`）；`CC_SHA256` 硬件 SHA256；512 项 `FcListCache`；`SMALL_TPG_SINGLE` + `CS_SINGLE_LOW_OCC`（含 `91d38c1` 无符号修复）+ `opt_sink_loop_sfu_into_if` + `narrow_readonly_buffer_bindings`。
- **ObjC 前端安全子集**（`objc/NativeAdrenoMetalV2/NativeAdrenoMetalV2.mm`）：
  - Transient BO 高水位尾部清零（`_highWaterBytes`）；`NMV2VideoLease` 多平面 YUV 租约（并顺手覆盖 blit 纹理 retain）；`'&BGA'` 16-line tiled `IOSurface`；`encodeWaitForEvent` 已满足内联提交；纯计算内联上限 `128`；RT `Empty -> NonVolatile` 跳过 CPU `memset(0)`；`singleFPConfig` / `halfFPConfig`；链接失败 `constlen` 诊断日志。
  - **严格跳过**：`NM_V2_DIRECT_WAIT`、`NM_V2_FAST_RO_DEALLOC`、懒 `vmObjectId`、`NM_V2_WS_SCISSOR_FBF_ELISION`、16–24 GiB UMA 缩放。
- **可选 `Adreno740` 仅 `zero_page_`**（独立小提交，不在天气 A/B 混入）：仅在 `NativeAdrenoGpuContext.{h,cpp}` 移植 IOVA `0x0` 64 KiB 只读零页。

#### Wave 1C：`UniXNU-sheng` 构建/显示/Wi-Fi 独立优化轨（严禁混入 GPU/天气 A/B）

在基于 `UniXNU-sheng-feat-usbc-dp @ fb566fb` 的独立 worktree 中实施并单独验证：

- `scripts/build-ath12k-wifi.py` 与 `scripts/build-gop-legacy-display-27.py`（源自 `#210`）：`-O2 → -Os`，为 16K + USB-C DP 内核释放约 **200–400 KiB `__PRELINK_TEXT` / `__TEXT_EXEC` 余量**；
- `package/BootLog.c`（源自 `#208`）：16K 编译下 `#if` 剔除死 4K `cs_native4k_*` 弱符号与格式化代码；
- `drivers/Ath12kWifi`（基于 `70c9b342` 独立 worktree 仅 cherry-pick 4 项）：`shim/include/lx.h` `#ifndef PAGE_SIZE` 守卫 + `ath12k-fast-scan-no-11d.patch`（消除 4.88s 11D 扫描阻塞）+ `nw_cfg80211_control.c` 跳 6G + `ath12k-awdl-mon-dot11-offset.patch`；**严格跳过 PR #23 AWDL HW-DP**。

#### Wave 2A：带上游 Bug 修复的进阶优化 + `uefi-sheng` 12 GiB 安全裁切

1. **`NativeMetal` `sysmem_fast_chain_`（修 A740 反馈位回归）**：在 `sysmem_3d.cpp:1407` 强制修复为 `writer.is_a750() ? FLUSH_PER_OVERLAP_AND_OVERWRITE : FLUSH_PER_OVERLAP`。
2. **`NativeMetal` 4 个 NIR 优化 pass（先修 4 处实锤 Bug）**：`ior_to_iadd` 与 `addr_imul24` 补全 `num_components == 1 && swizzle[0] == 0`；`LSR` 与 `unroll4` 补全 `num_components == 1`；`unroll4` 补 `trips` 32 位回绕守卫；`pre_lsr_unroll_nir` 克隆前执行本地 `01c7cea` `widen_fp16_div_for_ftz()`。
3. **`UniXNU` 3 个 Mesa `ir3` 补丁（先修 3 处实锤 Bug）**：`ir3-dedup-preamble-slots` + 修正版 `ir3-fuse-subgroup-reduce-clusters`（共享寄存器 `num - 192`、原子 `s_en`、排除 `OPC_WMM`/`OPC_WMM_ACCU`）+ 修正版 `ir3-opt-hoist-simplify-imul`（`nir_instr_free`、非 2 次幂 `k` 守卫 `do_simp`、修正 `insert_after_phis` 支配检查）。
4. **`uefi-sheng` PR #12 安全裁切与 `SHENG_RAM_GB`**：在保留本地 `1f116c58` 5 项加固（多 memory 节点、排序合并、`SHENG_WORK_LIMIT=256`、`FdtTotalSize`、`HasDxeHeap`）基础上，补齐 `0xD4D00000..0xD8000000`、`0xF3800000..0xFF800000`（HyperOS 3 VM）、12/16G `0xE7CB0000..0xF3800000` `Reserv` 与 `0x8B9D00000` 上限，并在 `build-uefi-sheng.sh` 补 `MemoryMapLib` 缓存清理。**须按 Issue #185 独立验证 12 GiB 冷启动与 `fastboot boot`**。

#### Wave 2B：SMMU / UFS 硬件页表与闪存语义变更（专项独立门控 A/B）

1. **`ArmSmmu4K`**：在 `16cdcab1`（保留 PR #5 `ArmSmmu4KProgram.c`）上合入 2 MiB L2 块 + 64 KiB `CONTIG`，预分配局部拆分 L3 页避免 OOM 毒化 GPU VM。
2. **`ShengUfs`**：在 `05f05fde`（保留 `1157f08` 16K 修复与 i564 8×32M DPU 拓扑）上合入 `dpuTlbFlushRange` 与修正版 `WriteBooster.h`（**去除永久 `0x0f` 显式刷新**、修复 slot-0 超时毒化、默认 **`native-ufs-wb=0`** 门控上机验收）。

#### Wave 3：全管线大版本迁移（严格延后至天气根因收窄后，独立全套 worktree）

- 仅在 Track A 天气冻结根因明确并完成 5冷+5热+10min 门禁后启动；
- 在独立全套 worktree 中**原子配对** `Adreno740`（`29ae992`/`00fb7c3` + `b3244e0`，先修 16K 池退化、堆分配 `gScanoutWriterPages`、验证 `pmap_batch` ABI）+ `NativeMetal`（ABI v6 / Cache v12 / BF16 / `simdgroup_matrix` / OpenCL / UBO-WGS，保留 `const char *name`、`load_global` 默认关、`atomic_access`，修 `_fastSpecLut` UAF/漏 key 与 `__entry_` 误判）+ `GopFramebuffer` + `UniXNU-sheng` + `--os macos-27` OS profile，严禁部分单拆。

---

## 6. 验证与验收计划

### 6.1 主机自动化验证与离线审计

1. **Phase 0**：运行只读封存脚本固化完整元组 Manifest；确认 `Adreno740` `cbd0dca == 6093143`、`GpuPowerProbe.cpp` `gpuRestart` 无 `gGpuHfiReady`；显式 `--os macos-27` 跑构建/打包 dry-run 与主机测试基线。
2. **Wave 1A**：XNU 补丁 0 冲突应用到 `UniXNU/.cache/xnu-work`；跑 `tests/codesign/test_text_fixup.py`、`XnuPrelink` 全套、`SoftwareAES/test_software_aes.py`（ASan/UBSan）、`DarwinBoot/Test/*`、`AppleKeyStoreState/test_closed_boundary.py`；在 Xcode 27.3 (`ld-27200`) 下完成 16K 链接检查（确认无 Issue #181 弱符号失败）。
3. **Wave 1B / Wave 2A (`NativeMetal` + Mesa)**：`pm4-a740` C++ 测试（断言 A740 `FLUSH_PER_OVERLAP`）、Rust `cargo test`、`air-to-nir` ASan/UBSan `test_air_v6_unit` + `test_air_cache`（含新增 swizzle/vec4 回归用例）、`run_objc_tests.py`（带 Mesa 与 `-DNM_V2_NO_AIR_COMPILER=1` 双模式）；Wave 2A 3 个 Mesa `ir3` 补丁 0 冲突应用并编译 `mesa-compiler-host`。
4. **Wave 1C / Wave 2A (`UniXNU-sheng` / `Ath12kWifi` / `uefi-sheng`) / Wave 2B**：`UniXNU-sheng` 全部主机脚本、`Ath12kWifi` `tools/prepare.sh` + 主机测试、`uefi-sheng` `test_memory_map.py`（UBSan 全覆盖 8/12/16 GiB 与 5 项本地加固）、`ArmSmmu4K/test_live.c`（含 OOM 局部拆分测试）、`ShengUfs` 主机测试（含不写 `0x0f` 与 slot-0 超时清理）；离线二进制审计核验 16K `kernel.macho` `__TEXT`/`__DATA` 余量、`GpuPowerProbe.o` 0 处 `gGpuHfiReady`、23/23 Mach-O 16K 验签与 TrustCache 命中。

### 6.2 上机实测验收门禁（严格待用户当次同意后再操作平板）

1. **实验纪律**：每轮记录完整兼容元组（`device SHA + UniXNU core SHA + Adreno740 SHA + NativeMetal SHA + UEFI SHA + Xcode/ld + --os macos-27 + 12 GiB RAM target + boot mode (fastboot boot / cold boot) + sysctl -n kern.bootargs + GPU flags`）；暂停 `C4` 与 `--allow-fault`；单轨单变量；**任何变量无法解释即立即回退**。
2. **天气 / GPU 验收硬门禁**：**冷启动 5 次 + 热启动 5 次 + 持续运行 10 分钟**（含 `gpu-acd=1 gpu-ifpc=1`），0 次 freeze / reboot，完整保存 `batch`、`recovery` 与 `SMMU`（`native_adreno_smmu_observe_diag[12]`、`kern.unixnu_prev_log`、`NATIVE_METAL_LOG_ALL_SUBMITS`）遥测。
3. **12 GiB UEFI / 启动验收（Issue #185 专项）**：在 12 GiB `sheng` 上**分别验证 `fastboot boot` 与连续冷启动（cold boot）**均正常进入 macOS 27.3，不回退 Fastboot。
4. **各分轨专项检查**：
   - **Wave 1A**：`sysctl hw.optional.arm.FEAT_{AES,PMULL,SHA1,SHA256,SSBS}` 全为 `1`、`arm64: user SSBS default=1`；重启两次验证 LaunchServices/IconServices 缓存持久；蓝牙开关无 `bluetoothd` FPAC 崩溃；锁屏设置与 Apple Music 正常。
   - **Wave 1B**：天气 3D 云层 + 雨滴无方格、相册 HDR/Live 照片不变黑、视频播放（`NMV2VideoLease` & `'&BGA'`）无花屏、DP 外屏 1440p144 + 合盖主屏切换流畅无卡顿/underrun。
   - **Wave 1C**：Wi-Fi 列表扫描消除 ~5 秒 11D 停顿、AWDL/AirDrop 与 MHI M3 休眠唤醒正常、内核 `__TEXT` 余量显著提升。
   - **Wave 2B**：`ArmSmmu4K` 重度 3D 零 SMMU fault；`ShengUfs` 先 `native-ufs-wb=0` 验收正常启动，再单次 `native-ufs-wb=1` 验收大文件写入吞吐与深睡唤醒稳定。
