# Xiaomi Pad 6S Pro (`sheng`) macOS 27.3 Native 16 KiB CPU Page Migration (`cd88cg23-16k`)

- **Date**: 2026-12-18
- **Target**: Xiaomi Pad 6S Pro (`sheng`, SM8550, 12 GiB RAM), macOS 27.3 (`macos-27.3-26C5035r`, `xnu-12377`)
- **Verification Status**: Host tests + full `arm64e` cross-build + deep offline binary audit PASS — **Not run on hardware**. All commits are local-only (unpushed).

## 1. Prior-Art & Upstream Check

Checked live upstream and community repositories prior to implementation:
- **Upstream `UniXNU/*`**: `UniXNU/UniXNU` (`main @ 036dcadd`), `UniXNU/UniXNU-sheng`, `UniXNU/UniXNU-sm8550-common`, `UniXNU/Adreno740`, `UniXNU/NativeMetal`, `UniXNU/DarwinBoot`, `UniXNU/ShengUfs`, `UniXNU/LLM-Docs` — **no native 16 KiB `sheng` / SM8550 macOS 27.3 profile, build switch, or 16 KiB `DarwinBoot` / `Adreno740` implementation exists upstream**. Upstream `native-4k-{user-abi,bootstrap-capacity,shared-region-slide}.patch` and `macos-droidvm-k27-parity.patch` already gate 4 KiB overrides on `!__ARM_16K_PG__`.
- **`CrossDarwin/*` and `rponeawa/*`**: checked, no native 16 KiB implementation.
- **Community references studied**:
  - `breezeczz/UniXNU-caihong` (`main @ d6e55af8`, SM8650 OPD2404 macOS 27.3 `26C5035r`): 16 KiB XNU granule (`__ARM_16K_PG__=1` on generic `BCM2837`), forwarding the 16K define into `SFLAGS_GEN`, 47-bit user VA / 39-bit kernel `pt_attr` (`HAS_ARM_INDEPENDENT_TNSZ`, `__ARM64_PMAP_KERN_SUBPAGE_L1__`, `ARM_PARAMETERIZED_PMAP`), `ROUND_TWIG` outside-RAM alignment, `CONFIG_XNU_NATIVE_CS_HASH_CACHE=n`, `SIZE_32MB` `DarwinBoot`, and 1/4-scaled `vm_compression_limit`.
  - `breezeczz/unixnu-xigua` (SM8550 iOS/macOS): dual-4K/16K `Adreno740` separation between CPU-granule backing (`NativeAdrenoCpuPageBytes()`, `backing_bytes_`, exclusive `PAGE_SIZE` CPU page per 4 KiB SMMU table page) and 4 KiB GPU SMMU mappings.
  - `shmilylee409-a11y/UniXNU-pclm10`: legacy `xnu-8796` / iOS 16 reference using `#define BLOCK_SIZE SIZE_32MB` in `DarwinBoot.c`.

## 2. Architecture Summary

| Layer | 4 KiB Baseline (`cd88cg22`) | Native 16 KiB Migration (`cd88cg23-16k`) |
| --- | --- | --- |
| **XNU CPU granule** | `PAGE_SIZE=4096`, `TG0=0`/`TG1=2` | `CONFIG_XNU_NATIVE_16K=y` (`-DXNU_NATIVE_16K=1` in C + `SFLAGS_GEN`), `__ARM_16K_PG__=1`, `TCR_EL1_BOOT = 0x000800326519a511` (`TG0=2`, `TG1=1`, `T0SZ=17`, `T1SZ=25`), `TTBR1 = bootstrap_pagetables + 0x4000`, `pmap_pt_attr_16k_kern`, `_unixnu_kernel_stack_shift = 0`. |
| **Code signing & hash cache** | `CONFIG_XNU_NATIVE_CS_HASH_CACHE=y`, `cs-lazy=1`, addons signed `--pagesize 4096` | `CONFIG_XNU_NATIVE_CS_HASH_CACHE=n` (Apple OS/SystemOS binaries are already native 16 KiB signed); `cs-lazy=1` removed; `UNIXNU_CODESIGN_PAGESIZE=16384` propagated from `board.toml [arch] page_size = 16384` to all 23 Mach-O addons. |
| **RAM apertures & boot-args** | `outside-kept = 0xd0000000:0x11000`, `vm_compression_limit=655360` | `ROUND_TWIG` (32 MiB) in `window-outside-memory-adoption.patch`; `outside-kept = 0xd0000000:0x14000` (16 KiB aligned); `vm_compression_limit=163840` (`163840 * 16 KiB = 2.5 GiB`, matching old `655360 * 4 KiB`). |
| **Bootloader (`DarwinBoot`)** | `BLOCK_SIZE = SIZE_2MB`; `OutsideBootServices` 4 KiB | `BLOCK_SIZE = SIZE_32MB` (required for 16 KiB L2 32 MiB blocks); `PlaceImage` / `OutsideRanges` 16 KiB alignment; `ID_AA64MMFR0_EL1` 16 KiB granule check logged. Applied to both `UniXNU/drivers/DarwinBoot` (`uefi-sheng`) and local dualboot `../sharkywoa-sheng-adaptive/UEFI-sheng`. |
| **GPU (`Adreno740` + `NativeMetal`)** | Hardcoded 4 KiB CPU/SMMU coupling (`NativeAdrenoQueryCpu4K`) | CPU allocations (`backing_bytes_`, exclusive SMMU table page backing, status page, userclient accounting) use `PAGE_SIZE` (16 KiB) while `ArmSmmu4K` hardware page tables remain 4 KiB (`4096`). `NativeMetal` derives `NoCopy` alignment and UBWC companion pin sizes from `vm_page_size` / host page size. |
| **Peripherals & Storage** | Mixed 4 KiB DMA/CPU assumptions | `ShengUfs` / `AudioProbe` / `GpuPowerProbe` / `BootReset` / `ShengDisplayStandby` align CPU/DMA buffers to `PAGE_SIZE` while keeping hardware 4 KiB SMMU, PRDT, VRoot, and APFS blocks unchanged. `BootLog` prints `page=%uK tcr=%llx(tg0=%u tg1=%u)`. Preserved APFS Data seed UUID `9862D68A-DD4D-4E4D-B046-8CDF1A344830` requires **no userdata wipe or APFS Data rebuild**. |

## 3. Local Commit Inventory (All Unpushed; Backup Branch `backup/pre-16k-4k-baseline` Intact)

| Repository | Branch | Commit SHA | Subject |
| --- | --- | --- | --- |
| `UniXNU/drivers/DarwinBoot` | `local/r16-floor-on-59fcf5d` | `6c6709e4ec56a171f59ac8728e2ecb00806c0cc4` | `feat(darwinboot): align 32 MiB kernel window and 16 KiB boot layout` |
| `../sharkywoa-sheng-adaptive/UEFI-sheng` | `feat/macos-win11-dualboot` | `8bc44772861b96ad8ace6db15231bd101fd9b05b` | `feat(darwinboot): align 32 MiB kernel window and 16 KiB boot layout` *(AGPL-3.0 local-only, never upstream PR)* |
| `UniXNU/drivers/Adreno740` | `local/owned-map-on-18384cb` | `f98fc68f67ba49ccbe8d47200a35bdcb287aace9` | `feat(memory,cpu): support native 16 KiB CPU pages with 4 KiB SMMU` |
| `NativeMetal` | `local/integration-20261202-2077` | `d179ab2b85e08a5e881e99c9a0aaebe065027f64` | `fix(metal,xnu): derive NoCopy alignment and UBWC companion pin size from host page size` |
| `UniXNU-sheng/drivers/ShengUfs` | `main` | `1157f0892ef61a538e29155eedaca31ffe73c3f9` | `fix(ufs): align verification storage and DMA allocations to CPU page size` |
| `UniXNU-sheng/drivers/QcaBluetooth` | `main` | `0c6cc4565b9d4a4167ea6586c16be071441b4beb` | `build(signing): support configurable codesign page size defaulting to 16 KiB` |
| `UniXNU-sheng` (code) | `main` | `31b4d795c9fdcbb125d7a24f554300462d72a42e` | `feat(sheng): enable native 16 KiB CPU pages for macOS 27.3` |
| `UniXNU-sheng` (porting) | `main` | `4ed0262ffa2f8c5aadc1845c35115d8219f2e86b` | `docs(porting): record native 16 KiB CPU page migration` |
| `UniXNU` | `main` | `87b2f37f56cfc90180720b190779356b7b597926` | `feat(arm64,macos): add native 16 KiB CPU page table support` |
| `uefi-sheng` | `sheng` | `ec496e3f` *(clean, unchanged)* | Rebuilt cleanly with updated `UniXNU/drivers/DarwinBoot` |

## 4. Build & Verification Evidence (`cd88cg23-16k`, Not Run on Hardware)

### 4.1 Host & Unit Tests
- `UniXNU` granule/policy checks (`check-xnu-granules.py`, `check-native-4k-policy.py`, `check-code-signing-granules.py`, `tests/macos/` 94/94 16K-relevant tests) PASS.
- `UniXNU/drivers/DarwinBoot/Test/test-16k-layout.py` and `../sharkywoa-sheng-adaptive/UEFI-sheng/tests/test_darwinboot_reclaim_host.py` PASS.
- `UniXNU/drivers/Adreno740` host tests (`test_page_granule`, `test_vm`, `test_submit`) and `NativeMetal` (`nmv2_objc_runtime_test` + Rust checks) PASS.
- `UniXNU-sheng` host checks (`check-log-formats.py`, `ShengUfs` host tests, `porting-record.py check --device UniXNU-sheng --base backup/pre-16k-4k-baseline` exit `0`, 18 structured areas checked).

### 4.2 Full `arm64e` Cross-Build & Offline Binary Audit
- **16K `uefi-sheng` Firmware**:
  - `uefi-sheng/Build/shengPkg/DEBUG_CLANGPDB/FV/SILICIUM_UEFI.fd`: `3,145,728 B`, SHA-256 `feac1b7f16ec79be9d1b56415e276554c71ea8188b1a278233cdb5cc45d9c8a5` (LZMA FV at `+0x7e030` verified to contain 32 MiB `DarwinBoot` with `ID_AA64MMFR0_EL1 0x%lx  (PARange %lu, 4 KiB %a, 16 KiB %a)`).
  - `UniXNU/out/flash/boot-bigwin-cd88cg23-16k-uefi-12g.img`: `1,204,224 B`, SHA-256 `0302262f136bc4cd89fcac6f6de6b37c6285c510d82d04c5c455ebb351c7b0e2`.
- **Native 16K XNU Kernel + 20 `arm64e` Archives + Prelink**:
  - `187/187` patches applied cleanly (0 fuzz); `20/20` archives compiled cleanly; prelink `3430 fn / 287 data of 3856`, `0 conflicts`, `0 unresolved`, `0 stubbed`.
  - `check-kernel-archive-flags.py`: `OK: no debug tracking or sanitizer flags; -D sets match the XNU record`.
  - `kernel-segment-slack.py` (prelinked `4b5e7a64...` & sealed `807efd17...`, `143,917,056 B`): **`__TEXT +7120 B`** (`1938480/1945600`), **`__DATA +18216 B`** (`2619608/2637824`).
  - Direct disassembly: `TCR_EL1_BOOT = 0x000800326519a511` (`TG0=2`, `TG1=1`, `T0SZ=17`, `T1SZ=25`), `TTBR1_EL1 = _bootstrap_pagetables + 0x4000`, L1 `lsr #36`, L2 `lsr #25`, `2048` entries/table, `0x2000000` (32 MiB) L2 step; zero stale 4K `#0xa51a` sites; `_pmap_pt_attr_16k_kern` present; `_unixnu_kernel_stack_shift = 0`; `page=%uK tcr=` present; `_cs_native4k_lazy = 0` & stubbed; `cs-lazy=1` / `cs_native4k_hash_cache_version` / `cs_native4k_prepare` absent.
- **`NGPUADD2` (`kernel.macho.gpuaddon`, `38,482,200 B`, 449 entries, SHA-256 `5ee60289...`) & `kernel.macho.trustcache` (`451,844 B`, 4 modules, `18,819` CDHashes, SHA-256 `4b74d72a...`)**:
  - **23/23** userland Mach-O binaries pass `codesign --verify --strict`, **23/23** have `Page size=16384`, **23/23** CDHashes exist in Module 4 of `kernel.macho.trustcache` (`missing=0`, including `NativeAdrenoMetal` `c124f03eee8ec60f2b2be9e1ca09df0cc9e8471d`), and **6/6** CoreFP `.so` libraries are bundled under `lib/corefp/`.
- **`kernel.macho.adt` (`18,620 B`, SHA-256 `13210f54...`)**: `darwinboot-memory-size = 0x240000000`, `darwinboot-memory-floor = 0x8c0000000`, `darwinboot-memory-outside-kept = 0xd0000000+0x14000, 0x880000000+0x280000000`.
- **RAM-Boot v4 Images** (each `210,919,424 B`, payload `209,715,200 B <= 200 MiB`, `args = 952 B <= 1000 B`, `vm_compression_limit=163840`, zero `655360`/`cs-lazy`/`data-reset`, both embedding exact 16K `uefi-sheng` kernel `32210812...`):
  - `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg23-16k-diag-12g.img`: SHA-256 `a5c2cdbaf25af0789a41b60ca2321670d87e9985bdf25d86730e6b44c1fc1f99` (`gpu-acd=0 gpu-ifpc=0 log-gpu=1 log-wifi=1 diag=1 awdl=1 dpu-vblank=1`)
  - `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg23-16k-acd-12g.img`: SHA-256 `69f348b0be5a3b140ade12c9153e27f045e6183d1b3e9bdd6765991558390c86` (`gpu-acd=1 gpu-ifpc=1 log-gpu=1 log-wifi=1 diag=1 awdl=1 dpu-vblank=1`)
- **External-Drive Staging Pack**: `/Volumes/12873/sharkywoa_work/macos-27-stage-cd88cg23-16k/` (`SHA256SUMS.txt` **13/13 OK**, includes `README-16K-DUALBOOT.txt`, `unixnu.toml.diag.reference`, and CRLF `.bat` scripts).
- **4K Preservation & Clean Unmount**: `cd88cg22` RAM-boot images, `macos-27-stage-cd88cg22/` (re-verified 12/12 OK), and `*.cd88cg22-4k-backup` on `/Volumes/UniXNUBuild` remain untouched. `diskutil verifyVolume /Volumes/UniXNUBuild` exited `0`; `/Volumes/UniXNUBuild` and `/tmp/unixnu-os-26C5035r` cleanly detached.

## 5. Next Steps for Hardware Bring-Up (Requires User Approval Before Touching Tablet)

1. **RAM-Only First Boot (Zero Flash Risk)**:
   - After obtaining user consent, boot `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg23-16k-diag-12g.img` via `fastboot boot` (it already embeds the rebuilt 32 MiB 16K-ready `uefi-sheng` firmware).
   - Verify in `BootLog` / SSH: `page=16K tcr=... (tg0=2 tg1=1)`, `sysctl hw.pagesize == 16384`, `hw.memsize`, Data volume mount (`9862D68A-DD4D-4E4D-B046-8CDF1A344830`), WindowServer / `NativeMetal` rendering, Wi-Fi / Bluetooth, Audio, Touch / Focus Pen, and Apple Music / CoreFP.
   - Once `-diag-12g.img` is verified, test `-acd-12g.img` (`gpu-acd=1 gpu-ifpc=1`).
2. **Dualboot `boot_a` + ESP Installation (Only After RAM-Boot Passes)**:
   - **CRITICAL**: Rebuild and flash dualboot `UEFI-sheng.img` from `../sharkywoa-sheng-adaptive/UEFI-sheng` (`8bc44772861b96ad8ace6db15231bd101fd9b05b`) to `boot_a` BEFORE booting `cd88cg23-16k` from the SharkyWoA dualboot menu — the existing 4 KiB dualboot `UEFI-sheng.img` cannot boot a 16 KiB kernel.
   - Run `1-Update-MacOS-Payloads-cd88cg23-16k.bat` and update `S:\EFI\UniXNU\unixnu.toml` via `2-Set-P0-Diag-Args.bat` or `5-Restore-AcdIfpc.bat` so `vm_compression_limit=163840` replaces `655360`.
3. **Rollback Path**:
   - RAM-boot `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg22-{diag,acd}-12g.img` or restore `macos-27-stage-cd88cg22/` and `backup/pre-16k-4k-baseline` git branches.
