# Phase 0 Read-Only Baseline Freeze & Compatibility-Tuple Manifest

- **Generated (UTC)**: `2026-12-19T10:20:42Z`
- **Generated (Local)**: `2026-12-19 18:20:42 +0800`
- **Generator Script**: [`scripts/freeze-baseline-manifest.py`](../../../scripts/freeze-baseline-manifest.py) (pure Python 3 stdlib; `GIT_OPTIONAL_LOCKS=0`; `PYTHONDONTWRITEBYTECODE=1`)
- **Mutation Guarantee**: **ZERO** git write operations (`fetch`, `pull`, `merge`, `rebase`, `clean`, `reset`, `cherry-pick`, `worktree add`) executed on any nested repository or submodule; every nested checkout kept 100% untouched.
- **Hardware Verification Status**: Host-only read-only audit and dry-run (`Not run on hardware`).
- **Secrets Hygiene**: Private inputs (`UniXNU/unixnu.local.toml` chip ID/paths, tablet IP/SSID, SSH keys, fastboot serial, contents of the 9 local `UniXNU-sheng/scripts/policies/macos-27.3-26C5035r/*` files, and extracted vendor firmware bytes) are **never read into or written to** this manifest; only sanitized paths, redacted markers, and SHA-256 digests are recorded.

---

## 1. Root Workspace Snapshot (`.`)

| Field | Value |
|---|---|
| **Branch** | `main` (no tracking delta) |
| **HEAD SHA** | `a33514d1c7d8708ad5731a85083a1e58bed5fcf7` |
| **HEAD Commit** | `2026-12-19 13:14:24 +0800` — `docs(sync): record 2026-12-19 upstream PR batch and pin cd88dp6-16k across 22 forks` |
| **Sanitized Remotes** | `origin`: `https://github.com/zus12873/unixnu-huanmeng.git` |
| **Tracked Diff Status** | `clean` (diff SHA-256: `clean`, `0` B) |
| **Untracked Files** | `0` (aggregate SHA-256: `none`; output manifest excluded to avoid circular self-hash) |
| **Ignored Top-Level Directories** | `73` directories |

### 1.1 Root `git diff --stat`

```text
(clean — no tracked modifications)
```

### 1.2 Root Untracked Files

_None (excluding this manifest file)._

### 1.3 Ignored Top-Level Directories in `.`

- **6 Primary Nested Checkouts (6)**: `LLM-Docs/`, `NativeMetal/`, `uefi-sheng/`, `UniXNU/`, `UniXNU-sheng/`, `UniXNU-sm8550-common/`
- **Active Feature Worktree (1)**: `UniXNU-sheng-feat-usbc-dp/`
- **Other Ignored Feature / PR Worktrees (61)**: `AppleKeyStoreState-pr-macos-fixes/`, `ArmCpu-pr-ext-display-idle/`, `ArmCpu-pr-parked-debugger-wake/`, `ArmCpu-pr-parked-debugger-xcall/`, `ArmCpu-pr-psci-cpu-suspend/`, `ArmCpu-pr-psci-deep-sleep-wait/`, `ArmSmmu4K-feat-sync-w2b/`, `Ath12kWifi-feat-mhi-m3/`, `Ath12kWifi-feat-sync-w1c/`, `Ath12kWifi-pr-awdl-wifi-perf/`, `Ath12kWifi-pr-mhi-m3-sleep/`, `GopFramebuffer-feat-dpu-two-layer/`, `GopFramebuffer-pr-display-standby-and-fixes/`, `GopFramebuffer-pr-hw-vblank-and-retire/`, `GopFramebuffer-pr-protection-bits/`, `LLM-Docs-pr-sheng-a740-standby-ufs-sync/`, `LLM-Docs-pr-sheng-dp-nativemetal-16k-sync/`, `LLM-Docs-pr-sheng-power-vblank-m3-sync/`, `NativeMetal-feat-prof-frame-corr/`, `NativeMetal-feat-sync-w1b/`, `NativeMetal-feat-sync-w2a/`, `NativeMetal-pr-a740-hdr-vfx-fixes/`, `NativeMetal-pr-a740-perf-and-fixes/`, `QcaBluetooth-pr-wifi-coex/`, `QcomDwc3-pr-dp-altmode-hooks/`, `RamBlock-pr-4mib-pipelined-readv/`, `RamBlock-pr-direct-staging-perf/`, `ShengUfs-feat-cold-boot-fallback/`, `ShengUfs-feat-sync-w2b/`, `ShengUfs-pr-16k-vroot-align/`, `ShengUfs-pr-ah8-wbis-readv/`, `ShengUfs-pr-stage1-coherent-ufs/`, `ShengUfs-pr-wifi-cached-dma/`, `uefi-sheng-feat-sync-w2a/`, `UniXNU-feat-dpu-two-layer/`, `UniXNU-feat-sync-w1a/`, `UniXNU-feat-sync-w2a/`, `UniXNU-pr-16k-dyld-cs-reval/`, `UniXNU-pr-airdrop-airplay/`, `UniXNU-pr-macos-perf-vm-locationd/`, `UniXNU-pr-macos27-daily-fixes/`, `UniXNU-pr-native-multitouch-trackpad/`, `UniXNU-pr-owner-vg-vfs/`, `UniXNU-pr-session-restorer/`, `UniXNU-sheng-feat-cpufreq-burst-filter/`, `UniXNU-sheng-feat-dpu-two-layer/`, `UniXNU-sheng-feat-mem-bcm-diag/`, `UniXNU-sheng-feat-panel-bias-sleep/`, `UniXNU-sheng-feat-sleep-system/`, `UniXNU-sheng-feat-sync-w1c/`, `UniXNU-sheng-feat-wifi-sleep-l2/`, `UniXNU-sheng-pr-battery-bypass/`, `UniXNU-sheng-pr-clamshell-sel82/`, `UniXNU-sheng-pr-daily-fixes-gpu-guards/`, `UniXNU-sheng-pr-fingerprint-prefpane/`, `UniXNU-sheng-pr-native-multitouch-trackpad/`, `UniXNU-sheng-pr-power-display-gpu-tuning/`, `UniXNU-sheng-pr-usbc-dp/`, `UniXNU-sheng-pr-wifi-awdl-perf/`, `workspace-feat-perf-wave0/`, `XnuPrelink-pr-prune-unprelinked-personalities/`
- **Local / Tooling / Build-Cache Ignored Dirs (5)** _(names only; private dirs not inspected)_: `.agents/`, `.superpowers/`, `local/`, `out/`, `video/`

---

## 2. Nested Repositories & Submodules Inventory (Read-Only)

### 2.1 Top-Level Nested Repositories (6 Primary + `UniXNU-sheng-feat-usbc-dp`)

| Repository | Exact HEAD SHA | Branch / State | Sanitized Remotes | Tracked Diff SHA-256 | Untracked (Count / Digest) | Direct Submodules |
|---|---|---|---|---|---|---:|
| `UniXNU` | `515bde0148763cef6fb0ed3fbbf468613202749d` | `main` | `origin`: `https://github.com/zus12873/UniXNU.git`; `upstream`: `https://github.com/UniXNU/UniXNU.git` | `clean` | `none` | 20 |
| `UniXNU-sheng` | `84eaf6633dad34b2bd323a31e48c16e6aa3e56e8` | `main` | `origin`: `https://github.com/zus12873/UniXNU-sheng.git`; `upstream`: `https://github.com/UniXNU/UniXNU-sheng.git` | `03477d1bf7973226…` (9 files, 10814 B) | `none` | 7 |
| `UniXNU-sheng-feat-usbc-dp` | `fb566fbbe13c883a67cbafcc6d6af2ec4c962499` | `feat/usbc-dp-external-display` | `origin`: `https://github.com/zus12873/UniXNU-sheng.git`; `upstream`: `https://github.com/UniXNU/UniXNU-sheng.git` | `clean` | `none` | 7 |
| `UniXNU-sm8550-common` | `2dc650ca76ae38715cd0712e60a44b14fe251745` | `main` | `origin`: `https://github.com/zus12873/UniXNU-sm8550-common.git`; `upstream`: `https://github.com/UniXNU/UniXNU-sm8550-common.git` | `clean` | `none` | 0 |
| `NativeMetal` | `075856095fb2deae8e5b3e92da80a7fcae8124ed` | `local/integration-20261202-2077` | `origin`: `https://github.com/zus12873/NativeMetal.git`; `upstream`: `https://github.com/UniXNU/NativeMetal.git` | `clean` | 1 (`077af5ebff96bc0b…`) | 0 |
| `uefi-sheng` | `ec496e3ff2d4edf7df3fb06800397f44d776820c` | `sheng` | `origin`: `https://github.com/zus12873/uefi-sheng.git`; `upstream`: `https://github.com/UniXNU/uefi-sheng.git` | `clean` | `none` | 6 |
| `LLM-Docs` | `90f1a318c1b2115baa73c440e25f8c87bf5b1868` | `main` | `origin`: `https://github.com/zus12873/LLM-Docs.git`; `upstream`: `https://github.com/UniXNU/LLM-Docs.git` | `clean` | `none` | 0 |

### 2.2 Submodules by Superproject

#### `UniXNU` Direct Submodules (20)

| Submodule Path | Exact HEAD SHA | Branch / State | Gitlink Flag | Sanitized Remotes | Tracked Diff SHA-256 | Untracked |
|---|---|---|---|---|---|---|
| `drivers/Adreno740` | `f98fc68f67ba49ccbe8d47200a35bdcb287aace9` | `local/owned-map-on-18384cb` | ` ` | `fork`: `https://github.com/zus12873/Adreno740.git`; `origin`: `https://github.com/UniXNU/Adreno740.git` | `clean` | `none` |
| `drivers/AdrenoMetal` | `aa461d29ba9a619cd7c58fca9f54c0e89569c6b8` | `local/hdr-argument-encoder-on-85832c3` | ` ` | `origin`: `https://github.com/UniXNU/AdrenoMetal.git` | `clean` | `none` |
| `drivers/AppleKeyStoreState` | `c4f2f650e5cb1e1952b995972f38623729d8e3fc` | `main` | ` ` | `origin`: `https://github.com/UniXNU/AppleKeyStoreState.git` | `clean` | `none` |
| `drivers/ArmCpu` | `f83b564e773ad6a85c90c3eccdfd5055bd94c29e` | `(detached @ f83b564e773a)` | ` ` | `origin`: `https://github.com/UniXNU/ArmCpu.git` | `clean` | `none` |
| `drivers/ArmDTPlatform` | `e8bd8d5de395c6cbc00d762c1bef57dbd15a448d` | `(detached @ e8bd8d5de395)` | ` ` | `origin`: `https://github.com/UniXNU/ArmDTPlatform.git` | `clean` | `none` |
| `drivers/ArmVirtPlatform` | `d1423a8bceac4be0478a93d9173587111c040084` | `(detached @ d1423a8bceac)` | ` ` | `origin`: `https://github.com/UniXNU/ArmVirtPlatform.git` | `clean` | `none` |
| `drivers/DarwinBoot` | `6c6709e4ec56a171f59ac8728e2ecb00806c0cc4` | `local/r16-floor-on-59fcf5d` | ` ` | `origin`: `https://github.com/UniXNU/DarwinBoot.git` | `clean` | `Test/__pycache__/packed_ramdisk.cpython-313.pyc` (`37fea2f3ed028366…`) |
| `drivers/GopFramebuffer` | `77306f6901543b70d951415105bbdee61dceb575` | `local/perf-on-96c1834` | ` ` | `origin`: `https://github.com/UniXNU/GopFramebuffer.git` | `clean` | `none` |
| `drivers/QcomBaseband` | `dd0199cf3300764ed52b23f4a47761f91fab21a2` | `(detached @ dd0199cf3300)` | ` ` | `origin`: `https://github.com/UniXNU/QcomBaseband.git` | `clean` | `none` |
| `drivers/QcomGeniSpi` | `eac47baefe6a5d2368a70351e6ad1b6361bedbe2` | `(detached @ eac47baefe6a)` | ` ` | `origin`: `https://github.com/UniXNU/QcomGeniSpi.git` | `clean` | `none` |
| `drivers/RamBlock` | `91c01ff49d4659878b57ef14bacb4d5e1fae0bca` | `local/pr28-flush-on-00a6e5d` | ` ` | `origin`: `https://github.com/UniXNU/RamBlock.git` | `clean` | `none` |
| `drivers/SoftwareAES` | `94767e2cc32b2f4eebae20c83e003b556bd04cf6` | `main` | ` ` | `origin`: `https://github.com/UniXNU/SoftwareAES.git` | `clean` | `none` |
| `drivers/VirtioMmioBlock` | `4e1013eb8c45077b57f8d38d61b389fe899ea1c3` | `(detached @ 4e1013eb8c45)` | ` ` | `origin`: `https://github.com/UniXNU/VirtioMmioBlock.git` | `clean` | `none` |
| `drivers/VirtioMmioConsole` | `70253216890b2afcaa6333948726f896f84fc757` | `(detached @ 70253216890b)` | ` ` | `origin`: `https://github.com/UniXNU/VirtioMmioConsole.git` | `clean` | `none` |
| `kits/AdrenoFirmware` | `20ad3d7aca14bd46aecab6335c780f5413fa054b` | `(detached @ 20ad3d7aca14)` | ` ` | `origin`: `https://github.com/UniXNU/AdrenoFirmware.git` | `clean` | `none` |
| `kits/AdrenoPM4` | `282606b528b2595bc4274ea7490b62b323f35a5f` | `(detached @ 282606b528b2)` | ` ` | `origin`: `https://github.com/UniXNU/AdrenoPM4.git` | `clean` | `none` |
| `kits/AirNir` | `b356371a74cd158c2902f4886f373ebb0f833a36` | `(detached @ b356371a74cd)` | ` ` | `origin`: `https://github.com/UniXNU/AirNir.git` | `clean` | `none` |
| `kits/ArmSmmu4K` | `16cdcab15f7c62ea8696357817366b474b7ba41a` | `local/pr5-ttbr0-observe-retry` | ` ` | `origin`: `https://github.com/UniXNU/ArmSmmu4K.git` | `clean` | `none` |
| `kits/VerifiedRoot` | `974f043d0c71ba2e60331483a41c6c6d35274ee3` | `(detached @ 974f043d0c71)` | ` ` | `origin`: `https://github.com/UniXNU/VerifiedRoot.git` | `clean` | `none` |
| `kits/XnuPrelink` | `cece654a0d2eb258acd6ec0d221ff0ccf7a47b64` | `main` | ` ` | `fork`: `https://github.com/zus12873/XnuPrelink.git`; `origin`: `https://github.com/UniXNU/XnuPrelink.git` | `clean` | `none` |

#### `UniXNU-sheng` Direct Submodules (7)

| Submodule Path | Exact HEAD SHA | Branch / State | Gitlink Flag | Sanitized Remotes | Tracked Diff SHA-256 | Untracked |
|---|---|---|---|---|---|---|
| `drivers/Ath12kWifi` | `70c9b342e2d2e0aa66dbbe8aacb5bbca9919ad98` | `main` | ` ` | `origin`: `https://github.com/UniXNU/Ath12kWifi.git` | `clean` | `tools/__pycache__/source_fragments.cpython-313.pyc` (`d174ab34a2bbeb78…`) |
| `drivers/QcaBluetooth` | `0c6cc4565b9d4a4167ea6586c16be071441b4beb` | `main` | ` ` | `origin`: `https://github.com/UniXNU/QcaBluetooth.git` | `clean` | `none` |
| `drivers/QcomDwc3` | `d4e96f322ed9cbf32845d08db6da24e09bb77ca8` | `(detached @ d4e96f322ed9)` | ` ` | `origin`: `https://github.com/UniXNU/QcomDwc3.git` | `clean` | `none` |
| `drivers/ShengHidInput` | `06d783cfaeb5a2020423fe55038ab51aec813229` | `main` | ` ` | `origin`: `https://github.com/UniXNU/ShengHidInput.git` | `clean` | `none` |
| `drivers/ShengNovatekTouch` | `c5987b839cee3317afe277fbbc72717b0d28bd93` | `main` | ` ` | `fork`: `https://github.com/zus12873/ShengNovatekTouch.git`; `origin`: `https://github.com/UniXNU/ShengNovatekTouch.git` | `clean` | `none` |
| `drivers/ShengPreflight` | `9cfc8d2c8d77f2008ba228fa6eff83d2c7ab7fd2` | `(detached @ 9cfc8d2c8d77)` | ` ` | `origin`: `https://github.com/UniXNU/ShengPreflight.git` | `clean` | `none` |
| `drivers/ShengUfs` | `1157f0892ef61a538e29155eedaca31ffe73c3f9` | `main` | ` ` | `origin`: `https://github.com/UniXNU/ShengUfs.git` | `clean` | `none` |

#### `UniXNU-sheng-feat-usbc-dp` Direct Submodules (7)

| Submodule Path | Exact HEAD SHA | Branch / State | Gitlink Flag | Sanitized Remotes | Tracked Diff SHA-256 | Untracked |
|---|---|---|---|---|---|---|
| `drivers/Ath12kWifi` | `70c9b342e2d2e0aa66dbbe8aacb5bbca9919ad98` | `(detached @ 70c9b342e2d2)` | ` ` | `origin`: `https://github.com/UniXNU/Ath12kWifi.git` | `clean` | `deps` (`f724f3d1950684d5…`); `tools/__pycache__/source_fragments.cpython-313.pyc` (`6de75bcc27d45117…`) |
| `drivers/QcaBluetooth` | `0c6cc4565b9d4a4167ea6586c16be071441b4beb` | `(detached @ 0c6cc4565b9d)` | ` ` | `origin`: `https://github.com/UniXNU/QcaBluetooth.git` | `clean` | `none` |
| `drivers/QcomDwc3` | `4d36e0dcb2b5734a902d34d5ecbb92a619c7e659` | `feat/dp-altmode-hooks` | ` ` | `origin`: `https://github.com/UniXNU/QcomDwc3.git` | `clean` | `none` |
| `drivers/ShengHidInput` | `06d783cfaeb5a2020423fe55038ab51aec813229` | `(detached @ 06d783cfaeb5)` | ` ` | `origin`: `https://github.com/UniXNU/ShengHidInput.git` | `clean` | `none` |
| `drivers/ShengNovatekTouch` | `c5987b839cee3317afe277fbbc72717b0d28bd93` | `(detached @ c5987b839cee)` | ` ` | `fork`: `https://github.com/zus12873/ShengNovatekTouch.git`; `origin`: `https://github.com/UniXNU/ShengNovatekTouch.git` | `clean` | `none` |
| `drivers/ShengPreflight` | `9cfc8d2c8d77f2008ba228fa6eff83d2c7ab7fd2` | `(detached @ 9cfc8d2c8d77)` | ` ` | `origin`: `https://github.com/UniXNU/ShengPreflight.git` | `clean` | `none` |
| `drivers/ShengUfs` | `05f05fde03e9f82c160ceceb044531f4a91bde0b` | `feat/dpu-8-slots` | ` ` | `origin`: `https://github.com/UniXNU/ShengUfs.git` | `clean` | `none` |

#### `uefi-sheng` Direct Submodules (6)

| Submodule Path | Exact HEAD SHA | Branch / State | Gitlink Flag | Sanitized Remotes | Tracked Diff SHA-256 | Untracked |
|---|---|---|---|---|---|---|
| `Binaries` | `a1501e0c2e642d6ac0d8f52c85af2a67b75a7799` | `(detached @ a1501e0c2e64)` | ` ` | `origin`: `https://github.com/Project-Silicium/Device-Binaries.git` | `clean` | `sheng/ (319 files)` (`4db7d4d5b7b3d859…`) |
| `Common/Mu` | `b8d46c71610318e36a661819e1e3c0b8bdda413a` | `(detached @ b8d46c716103)` | ` ` | `origin`: `https://github.com/microsoft/mu_plus.git` | `clean` | `none` |
| `Common/Mu_OEM_Sample` | `b70b4b7bb02c43bf9db2172dfb3ed0457e2361d6` | `(detached @ b70b4b7bb02c)` | ` ` | `origin`: `https://github.com/microsoft/mu_oem_sample.git` | `clean` | `none` |
| `Mu_Basecore` | `cfb93724a06ff86ff5ba971413368a7809ee42a5` | `(detached @ cfb93724a06f)` | ` ` | `origin`: `https://github.com/microsoft/mu_basecore.git` | `clean` | `none` |
| `Silicium-ACPI` | `2d465ad77c25de908f0ec7bdfcb57f865b61233c` | `(detached @ 2d465ad77c25)` | ` ` | `origin`: `https://github.com/Project-Silicium/Silicium-ACPI.git` | `clean` | `none` |
| `Silicon/Silicium/OpensslPkg/Library/OpensslLib/openssl` | `67b5686b4419b4cb8caa502711c41815f5279751` | `(detached @ 67b5686b4419)` | ` ` | `origin`: `https://github.com/openssl/openssl.git` | `clean` | `none` |

#### `uefi-sheng` Recursive Submodule Tree Summary (53 total; 47 nested EDK2/OpenSSL submodules)

- Full `git -C uefi-sheng submodule status --recursive` SHA-256: `4ef37ed4aa7f424a907831b993598ce06953c4882718b13d1af08df56def24bd`
- Dirty nested third-party submodules: `0` (verified via superproject `git status`; only direct submodule `uefi-sheng/Binaries` holds untracked extracted firmware under `sheng/`).

<details>
<summary>Click to expand all 47 nested third-party submodules under <code>uefi-sheng</code></summary>

| Nested Submodule Path | Exact SHA | Describe |
|---|---|---|
| `Mu_Basecore/BaseTools/Source/C/BrotliCompress/brotli` | `e230f474b87134e8c6c85b630084c612057f253e` | `(go/brotli/v1.1.1-rc0-108-ge230f47)` |
| `Mu_Basecore/MdeModulePkg/Library/BrotliCustomDecompressLib/brotli` | `e230f474b87134e8c6c85b630084c612057f253e` | `(go/brotli/v1.1.1-rc0-108-ge230f47)` |
| `Mu_Basecore/MdeModulePkg/Universal/RegularExpressionDxe/oniguruma` | `4ef89209a239c1aea328cf13c05a2807e5c146d1` | `(v6.9.4_mark1-687-g4ef8920)` |
| `Mu_Basecore/MdePkg/Library/BaseFdtLib/libfdt` | `cfff805481bdea27f900c32698171286542b8d3c` | `(v1.6.1-3-gcfff805)` |
| `Mu_Basecore/MdePkg/Library/MipiSysTLib/mipisyst` | `370b5944c046bab043dd8b133727b2135af7747a` | `(v1.1+edk2)` |
| `Mu_Basecore/MdePkg/Library/MipiSysTLib/mipisyst/external/googletest` | `a6f06bf2fd3b832822cd4e9e554b7d47f32ec084` | `(release-1.8.0-935-ga6f06bf2)` |
| `Mu_Basecore/MdePkg/Library/MipiSysTLib/mipisyst/external/pugixml` | `c53fdab93af76106b963216d85897614b996f8b6` | `(v1.9-9-gc53fdab)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm` | `f55cf6d48ec69b4ac60a63903e9c6a2cb0fd155d` | `(3.8.1-10-gf55cf6d4)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/mbedtlslib/mbedtls` | `107ea89daaefb9867ea9121002fbbdf926780e98` | `(v3.6.2)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/mbedtlslib/mbedtls/framework` | `94599c0e3b5036e086446a51a3f79640f70f22f6` | `(mbedtls-4.0.0_tf-psa-crypto-1.0.0~99)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/openssllib/openssl` | `aea7aaf2abb04789f5868cbabec406ea43aa84bf` | `(openssl-3.5.1)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/openssllib/openssl/cloudflare-quiche` | `7ab6a55cfe471267d61e4d28ba43d41defcd87e0` | `(0.18.0-4-g7ab6a55c)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/openssllib/openssl/cloudflare-quiche/quiche/deps/boringssl` | `f1c75347daa2ea81a941e953f2263e0a4d970c8d` | `(fips-20210429-2974-gf1c75347d)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/openssllib/openssl/fuzz/corpora` | `ce771805c094d098c25a218bc8e9f7344eccbc5a` | `(ce771805)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/openssllib/openssl/gost-engine` | `74b1f4fddbc2d6de969815b1992ddc1ae7c643fe` | `(v3.0.3-4-g74b1f4f)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/openssllib/openssl/gost-engine/libprov` | `0b445c73ae1e87577430c6884cdeeca1afa36dbd` | `(0b445c7)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/openssllib/openssl/krb5` | `784c38f50e70a739400cdd3f2620bac2e2788e6c` | `(krb5-1.22-beta1~83)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/openssllib/openssl/oqs-provider` | `7bc597c04b534ddea9b6654481deb31ded8e1bbc` | `(0.8.0-11-g7bc597c)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/openssllib/openssl/pkcs11-provider` | `898b1079d95453dc5d0f378dd15a75b99252caf3` | `(v1.0-6-g898b107)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/openssllib/openssl/pkcs11-provider/python-ecdsa` | `ea9666903c109a8e88a37eb1c60d4e98f01f0299` | `(python-ecdsa-0.5-713-gea96669)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/openssllib/openssl/pkcs11-provider/tlsfuzzer` | `32fcb0d8e78fd9ffc4568d11ba5916936a46af8c` | `(32fcb0d)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/openssllib/openssl/pkcs11-provider/tlslite-ng` | `4e16574d7c52f17c81c3f5e0aa547776a67fdf8e` | `(v0.3.9x-1638-g4e16574)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/openssllib/openssl/pyca-cryptography` | `7e33b0e7739d633c77b8c478620167f693ed13f4` | `(38.0.0-248-g7e33b0e77)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/openssllib/openssl/python-ecdsa` | `4096fa01715929e08b97e73f3173aee9d57f2a3f` | `(python-ecdsa-0.5-711-g4096fa0)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/openssllib/openssl/tlsfuzzer` | `61f45d9701294fd87ef92d2a7e3dfb076653a562` | `(61f45d9)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/openssllib/openssl/tlslite-ng` | `77ef321dde1a9e6bcf94d73c80f8789a770d8031` | `(v0.3.9x-1611-g77ef321)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/os_stub/openssllib/openssl/wycheproof` | `2196000605e45d91097147c9c71f26b72af58003` | `(google-wycheproof/v0.9~205)` |
| `Mu_Basecore/SecurityPkg/DeviceSecurity/SpdmLib/libspdm/unit_test/cmockalib/cmocka` | `a01cc69ee9536f90e57c61a198f2d1944d3d4313` | `(cmocka-1.1.7)` |
| `Mu_Basecore/UnitTestFrameworkPkg/Library/CmockaLib/cmocka` | `1cc9cde3448cdd2e000886a26acf1caac2db7cf1` | `(cmocka-1.1.5-23-g1cc9cde)` |
| `Mu_Basecore/UnitTestFrameworkPkg/Library/GoogleTestLib/googletest` | `86add13493e5c881d7e4ba77fb91c1f57752b3a4` | `(release-1.8.0-2983-g86add134)` |
| `Mu_Basecore/UnitTestFrameworkPkg/Library/SubhookLib/subhook` | `83d4e1ebef3588fae48b69a7352cc21801cb70bc` | `(heads/main)` |
| `Silicon/Silicium/OpensslPkg/Library/OpensslLib/openssl/cloudflare-quiche` | `7ab6a55cfe471267d61e4d28ba43d41defcd87e0` | `(0.18.0-4-g7ab6a55c)` |
| `Silicon/Silicium/OpensslPkg/Library/OpensslLib/openssl/cloudflare-quiche/quiche/deps/boringssl` | `f1c75347daa2ea81a941e953f2263e0a4d970c8d` | `(fips-20210429-2974-gf1c75347d)` |
| `Silicon/Silicium/OpensslPkg/Library/OpensslLib/openssl/fuzz/corpora` | `ce771805c094d098c25a218bc8e9f7344eccbc5a` | `(ce771805)` |
| `Silicon/Silicium/OpensslPkg/Library/OpensslLib/openssl/gost-engine` | `74b1f4fddbc2d6de969815b1992ddc1ae7c643fe` | `(v3.0.3-4-g74b1f4f)` |
| `Silicon/Silicium/OpensslPkg/Library/OpensslLib/openssl/gost-engine/libprov` | `0b445c73ae1e87577430c6884cdeeca1afa36dbd` | `(0b445c7)` |
| `Silicon/Silicium/OpensslPkg/Library/OpensslLib/openssl/krb5` | `784c38f50e70a739400cdd3f2620bac2e2788e6c` | `(krb5-1.22-beta1~83)` |
| `Silicon/Silicium/OpensslPkg/Library/OpensslLib/openssl/oqs-provider` | `7bc597c04b534ddea9b6654481deb31ded8e1bbc` | `(0.8.0-11-g7bc597c)` |
| `Silicon/Silicium/OpensslPkg/Library/OpensslLib/openssl/pkcs11-provider` | `663dea335c80bec7fd96d544ff875af08d6461a9` | `(v1.1.0-17-g663dea3)` |
| `Silicon/Silicium/OpensslPkg/Library/OpensslLib/openssl/pkcs11-provider/python-ecdsa` | `ea9666903c109a8e88a37eb1c60d4e98f01f0299` | `(python-ecdsa-0.5-713-gea96669)` |
| `Silicon/Silicium/OpensslPkg/Library/OpensslLib/openssl/pkcs11-provider/tlsfuzzer` | `32fcb0d8e78fd9ffc4568d11ba5916936a46af8c` | `(32fcb0d)` |
| `Silicon/Silicium/OpensslPkg/Library/OpensslLib/openssl/pkcs11-provider/tlslite-ng` | `4e16574d7c52f17c81c3f5e0aa547776a67fdf8e` | `(v0.3.9x-1638-g4e16574)` |
| `Silicon/Silicium/OpensslPkg/Library/OpensslLib/openssl/pyca-cryptography` | `7e33b0e7739d633c77b8c478620167f693ed13f4` | `(38.0.0-248-g7e33b0e77)` |
| `Silicon/Silicium/OpensslPkg/Library/OpensslLib/openssl/python-ecdsa` | `4096fa01715929e08b97e73f3173aee9d57f2a3f` | `(python-ecdsa-0.5-711-g4096fa0)` |
| `Silicon/Silicium/OpensslPkg/Library/OpensslLib/openssl/tlsfuzzer` | `61f45d9701294fd87ef92d2a7e3dfb076653a562` | `(61f45d9)` |
| `Silicon/Silicium/OpensslPkg/Library/OpensslLib/openssl/tlslite-ng` | `77ef321dde1a9e6bcf94d73c80f8789a770d8031` | `(v0.3.9x-1611-g77ef321)` |
| `Silicon/Silicium/OpensslPkg/Library/OpensslLib/openssl/wycheproof` | `2196000605e45d91097147c9c71f26b72af58003` | `(google-wycheproof/v0.9~205)` |

</details>

_Note: `UniXNU-sm8550-common`, `NativeMetal`, and `LLM-Docs` have `0` git submodules._

### 2.3 Dirty / Untracked Worktree Preservation Ledger (Do NOT Clean in Phase 0)

| Repo / Submodule | Item Type | Sanitized Path | Size (B) | SHA-256 | Redaction / Notes |
|---|---|---|---:|---|---|
| `UniXNU-sheng` | `tracked-diff` | _(combined `git diff --binary HEAD`, 9 files)_ | 10814 | `03477d1bf797322622792fc6768d43c740ddecc4562b0e884e8a42a897a8201f` | Full diff hashed in memory; raw content withheld |
| `UniXNU-sheng` | `tracked-M` | `scripts/policies/macos-27.3-26C5035r/App/manifest.header.bin` | 544 | `0755f01f2447b8d01ce8fe0edfd395fcf79b48e364a80224ceae69b510fe83c8` | [REDACTED - local root-volume policy] |
| `UniXNU-sheng` | `tracked-M` | `scripts/policies/macos-27.3-26C5035r/App/trusted-key.bin` | 395 | `74eace58bb017d85d800bf7f700f3af180d65af6fe36c9e04b4c55810fa405b8` | [REDACTED - local root-volume policy] |
| `UniXNU-sheng` | `tracked-M` | `scripts/policies/macos-27.3-26C5035r/App/verification.json` | 508 | `7836d09c269e9955447ee1dc1dde1d18785e8b62025bfbf3f5df0e0e5f746f17` | [REDACTED - local root-volume policy] |
| `UniXNU-sheng` | `tracked-M` | `scripts/policies/macos-27.3-26C5035r/OS/manifest.header.bin` | 544 | `329e62f630abe5188d9d4b034681d21e374529d4e5030a5d1be0df0058463497` | [REDACTED - local root-volume policy] |
| `UniXNU-sheng` | `tracked-M` | `scripts/policies/macos-27.3-26C5035r/OS/trusted-key.bin` | 395 | `74eace58bb017d85d800bf7f700f3af180d65af6fe36c9e04b4c55810fa405b8` | [REDACTED - local root-volume policy] |
| `UniXNU-sheng` | `tracked-M` | `scripts/policies/macos-27.3-26C5035r/OS/verification.json` | 513 | `7b3c91043b649b0ac38c33d70256c1498ba24a8571d6ed221bdbb848e2432087` | [REDACTED - local root-volume policy] |
| `UniXNU-sheng` | `tracked-M` | `scripts/policies/macos-27.3-26C5035r/SystemOS/manifest.header.bin` | 544 | `f0173edc82d30c08f78c7f6637d013d12a884370d13de224ecf0ec9ffd6609b4` | [REDACTED - local root-volume policy] |
| `UniXNU-sheng` | `tracked-M` | `scripts/policies/macos-27.3-26C5035r/SystemOS/trusted-key.bin` | 395 | `74eace58bb017d85d800bf7f700f3af180d65af6fe36c9e04b4c55810fa405b8` | [REDACTED - local root-volume policy] |
| `UniXNU-sheng` | `tracked-M` | `scripts/policies/macos-27.3-26C5035r/SystemOS/verification.json` | 511 | `4768c38a16fb87dc7e4815425cd285de31ba7e7f12fd1962811ab8a04f688ecd` | [REDACTED - local root-volume policy] |
| `NativeMetal` | `untracked-file` | `tools/nm-a740-vsc-smoke/out/nm-a740-vsc-smoke` | 95344 | `b7ca83335f0b576a6618f989fa97576772918728f491bb105c2b8d6cf627a75c` |  |
| `UniXNU/drivers/DarwinBoot` | `untracked-file` | `Test/__pycache__/packed_ramdisk.cpython-313.pyc` | 9662 | `37fea2f3ed02836696826ce176ca0f1122441e3d7802155d98c50a15506f355f` |  |
| `UniXNU-sheng/drivers/Ath12kWifi` | `untracked-file` | `tools/__pycache__/source_fragments.cpython-313.pyc` | 2095 | `d174ab34a2bbeb787ce7fe56e15da6d88901b3a9559c7d6c1f7f9e81fb8c9d1a` |  |
| `UniXNU-sheng-feat-usbc-dp/drivers/Ath12kWifi` | `untracked-symlink` | `deps` | — | `f724f3d1950684d5dfd4bd5d01ff0be6d36a416047ff1e72089701bda42eec1c` | symlink -> `<WORKSPACE>/UniXNU-sheng/drivers/Ath12kWifi/deps` |
| `UniXNU-sheng-feat-usbc-dp/drivers/Ath12kWifi` | `untracked-file` | `tools/__pycache__/source_fragments.cpython-313.pyc` | 2108 | `6de75bcc27d45117344865ed0a653ad44acf8eadd286b9b5a55f4b7e4b1d6d73` |  |
| `uefi-sheng/Binaries` | `untracked-redacted-dir` | `sheng/ (319 files)` | 7090653 | `4db7d4d5b7b3d8594036fd4d6a1de21f9bf5436949981fa7fba5ef3058bccb9e` | [REDACTED - extracted vendor firmware; file paths and bytes withheld] |
| `UniXNU` | `gitignored-private` | `unixnu.local.toml` | — | `REDACTED` | `exists=True`; **[REDACTED - not read, contains `unique_chip_id` and local build paths]** |

---

## 3. Five-Column Baseline Comparison Matrix (`UniXNU-sheng`)

Distinguishes live local checkout state from the official registry pin (`1f843ea`), the upstream PR #183 merge point (`d2e65cc1`), the post-merge head (`6631a6b9`), and the severely diverged public fork (`bc05635a`). All SHAs present in the local git object store are live-verified read-only via `git rev-parse` / `git merge-base` / `git rev-list`.

| Dimension | Live Working Tree (active DP) | Official Registry Pin (audit) | Upstream PR #183 Merge Point | Upstream Post-Merge Head (audit) | Public Fork (zus12873/main) |
|---|---|---|---|---|---|
| **Full SHA** | `fb566fbbe13c883a67cbafcc6d6af2ec4c962499` | `1f843eaaf17aaefd75572ab4c0b7e2567e5919cf` | `d2e65cc112bf0b4d3e9637c8610b33b0e306f77d` | `6631a6b9ad063570ea3c3b8713d7563d2e016755` | `bc05635a483d69a6c51cafd44723372b66c941f3` |
| **Local Object Verified** | `yes (live git)` | `yes (live git)` | `yes (live git)` | `yes (live git)` | `yes (live git)` |
| **Commit Date** | `2026-12-19 03:11:00 +0800` | `2026-12-18 12:29:27 +0800` | `2026-12-16 23:50:32 +0800` | `2026-12-18 21:07:36 +0800` | `2026-11-16 10:11:37 +0800` |
| **Commit Subject** | `fix(display,power): return 0 from IOMFB protectionBits and keep compute active in clamshell DP mode` | `power: guard macOS-only sleepWake helpers in ShengSleep.cpp under XNU_TARGET_OS_OSX (#207)` | `Merge pull request #183 from zus12873/feat/sheng-standby-psci-ifpc-gpu-tuning` | `feat(boot): add 8/12/16 GiB UEFI RAM memory-map build targets (#214)` | `docs: retain full component coverage for runtime integration` |
| **Merge-Base vs Live (`fb566fb`)** | `fb566fbbe13c` | `993f6bdd2c0e` | `993f6bdd2c0e` | `993f6bdd2c0e` | `7562a779ebdb` |
| **Ahead / Behind vs Live (`fb566fb`)** | `0 / 0` (reference) | live `+343` / col `+96` | live `+343` / col `+84` | live `+343` / col `+103` | live `+1162` / col `+660` |
| **Role / Semantic Scope** | UniXNU-sheng-feat-usbc-dp HEAD (16K + USB-C DP + clamshell + sel 82) | Upstream PR #207 (UniXNU-sheng registry pin at 2026-12-19 audit) | Upstream merge of our PR #183 (2026-12-16) | Upstream PR #214 (+7 commits past 1f843ea; current upstream devices.toml pin) | origin/main (2026-11-16; severely diverged, NEVER pull/merge) |
| **16K / GPU / USB-C DP / Weather State** | Native 16K + USB-C DP + clamshell + selector `82` + Weather `vmm-hide` + `gGpuHfiReady` reverted in `gpuRestart` | Upstream v2 16K/4K hybrid (`#201..#207`); no local USB-C DP/clamshell/sel-82/Weather fixes | Pre-v2 upstream merge of our PR #183 (standby/PSCI/IFPC/GPU tuning); 4K era | `+7` past `1f843ea`: `-Os` (`#210/#211`), `BootLog` (`#208`), `Ath12kWifi` PR #23 bump (`#212`, UAF hazard), 8/12/16G UEFI pin (`#213/#214`) | Stale 2026-11-16 fork (`7562a779` merge-base); `922` behind `6631a6b9` and `1162` behind live |
| **Sync / Isolation Policy** | **Frozen Phase 0 reference** (Wave 1C branches off `fb566fb` in isolated worktree) | Audit reference only; do NOT pull/merge directly | Historical PR #183 attribution point (our contribution) | Selective Wave 1C cherry-pick ONLY (`#210 -Os`, `#208 BootLog`, safe `Ath12kWifi` `#21` subset); skip `#212`/`#23` | **FORBIDDEN** to pull/merge; fork diverged by `660` commits |

### 3.1 Additional Live-Verified Reference Points

- **`UniXNU-sheng` local `main`**: `84eaf6633dad34b2bd323a31e48c16e6aa3e56e8` (`2026-12-18 10:03:40 +0800`, `docs(porting): record gGpuHfiReady restart gate revert`); live `fb566fb` vs `main` = `9 / 0` (9 DP/clamshell/selector-82 commits ahead, 0 behind).
- **Official `1f843ea` vs `6631a6b9`**: `0 / 7` (exact `+7` commits from registry pin `1f843ea` to `6631a6b9`).
- **Official `6631a6b9` vs Public Fork `bc05635a`**: merge-base `7562a779ebdb`, ahead/behind `922 / 660` (matches design doc Section 2 `922 / 660`).
- **Current local `upstream/main` ref in `UniXNU-sheng`**: `969ce47b8defd26a34d783d0138475bfb14223c5` (`2026-12-19 11:20:08 +0800`, `Merge pull request #220 from UniXNU/fix/tmp-dyld-cs-workaround`); `6631a6b9` vs `upstream/main` = `0 / 16` (+16 commits past audit head `6631a6b9`, live `fb566fb` vs `upstream/main` = `343 / 119`).
- **`UniXNU/devices.toml` `sheng` pin**: local `UniXNU @ HEAD` pins `993f6bdd2c0eb01181f69a25a302eb6eed1e4059`; local `UniXNU @ upstream/main` pins `6631a6b9ad063570ea3c3b8713d7563d2e016755`.

### 3.2 Cross-Repository Local vs Remote Tracking Ref Summary

| Repository | Live HEAD | Local Fork (`origin`/`fork`) | Local Upstream (`upstream`/`origin`) | Merge-Base (HEAD vs Upstream) | Ahead / Behind vs Upstream |
|---|---|---|---|---|---|
| `UniXNU` | `515bde014876` | `dff276535db3` | `5a73cbf6ca81` | `fdf81eaa832c` | `+159 / -125` |
| `UniXNU/drivers/Adreno740` | `f98fc68f67ba` | `54b41b8f59e9` | `0bd6c5e45288` | `fabdf173f4de` | `+13 / -6` |
| `UniXNU-sheng` | `84eaf6633dad` | `bc05635a483d` | `969ce47b8def` | `993f6bdd2c0e` | `+334 / -119` |
| `UniXNU-sheng-feat-usbc-dp` | `fb566fbbe13c` | `bc05635a483d` | `969ce47b8def` | `993f6bdd2c0e` | `+343 / -119` |
| `UniXNU-sm8550-common` | `2dc650ca76ae` | `2dc650ca76ae` | `507be685956d` | `2dc650ca76ae` | `+0 / -2` |
| `NativeMetal` | `075856095fb2` | `e6fc48081f8c` | `bb5a94e94368` | `9ab2d5afa41a` | `+13 / -19` |
| `uefi-sheng` | `ec496e3ff2d4` | `66421cb7bb56` | `39e7a6ea91b8` | `4e782bdcb040` | `+5 / -7` |
| `LLM-Docs` | `90f1a318c1b2` | `cc80d23f6779` | `90f1a318c1b2` | `90f1a318c1b2` | `+0 / -0` |

---

## 4. Full Compatibility Tuple (Issue #180 / #181 / #185 Guardrail Lock)

| Tuple Component | Frozen Value |
|---|---|
| **Root Workspace SHA / Branch** | `a33514d1c7d8708ad5731a85083a1e58bed5fcf7` (`main`) |
| **Active Device SHA (`UniXNU-sheng-feat-usbc-dp`)** | `fb566fbbe13c883a67cbafcc6d6af2ec4c962499` (`feat/usbc-dp-external-display`) |
| **Main Device SHA (`UniXNU-sheng`)** | `84eaf6633dad34b2bd323a31e48c16e6aa3e56e8` (`main`) |
| **`UniXNU` Core SHA** | `515bde0148763cef6fb0ed3fbbf468613202749d` (`main`) |
| **`UniXNU-sm8550-common` SHA** | `2dc650ca76ae38715cd0712e60a44b14fe251745` (`main`) |
| **`Adreno740` SHA** | `f98fc68f67ba49ccbe8d47200a35bdcb287aace9` (`local/owned-map-on-18384cb`) |
| **`ArmSmmu4K` SHA (paired with `Adreno740`)** | `16cdcab15f7c62ea8696357817366b474b7ba41a` (`local/pr5-ttbr0-observe-retry`) |
| **`GopFramebuffer` / `ArmCpu` / `AppleKeyStoreState`** | `77306f690154` / `f83b564e773a` / `c4f2f650e5cb` |
| **`DarwinBoot` / `XnuPrelink` / `SoftwareAES`** | `6c6709e4ec56` / `cece654a0d2e` / `94767e2cc32b` |
| **Device Drivers (`Ath12kWifi` / `QcomDwc3` / `ShengUfs`)** | `70c9b342e2d2` / `4d36e0dcb2b5` / `05f05fde03e9` |
| **`NativeMetal` SHA** | `075856095fb2deae8e5b3e92da80a7fcae8124ed` (`local/integration-20261202-2077`) |
| **`uefi-sheng` SHA** | `ec496e3ff2d4edf7df3fb06800397f44d776820c` (`sheng`) |
| **`LLM-Docs` SHA** | `90f1a318c1b2115baa73c440e25f8c87bf5b1868` (`main`) |
| **Host OS & Python** | `macOS 27.2.1 26B131` / Python `3.14.3` |
| **Xcode Version (Issue #181)** | `Xcode 27.3 / Build version 27C47` |
| **Apple Clang Version** | `Apple clang version 21.0.0 (clang-2100.5.3.3)` |
| **Linker (`ld`) Version (Issue #181)** | `@(#)PROGRAM:ld PROJECT:ld-27200` |
| **Explicit OS Flag (Issue #180)** | `--os macos-27` -> `macos-27.3-26C5035r` (`xnu-12377.121.6`, `arm64e`, `page_size=16384`) |
| **Defconfig & 16K Switches** | `sheng_macos_defconfig` (`CONFIG_XNU_NATIVE_16K=y`, `CONFIG_XNU_NATIVE_CS_HASH_CACHE=n`) |
| **RAM Target & Window (Issue #185)** | `12 GiB LPDDR5X` (`owned_memory_size=0x240000000`, `owned_memory_floor=0x8C0000000`, `outside_reserved=['0xd0000000:0x14000', '0x880000000:0x280000000']`) |
| **Boot Mode Discipline (Issue #185)** | Both `fastboot boot` and `cold boot` must be verified and recorded independently (Phase 0: `Not run on hardware`) |
| **GPU Backend & Track A Guardrails** | `gpu_backend=native` (NativeMetal); Weather freeze issue OPEN — `C4` paused, `--allow-fault` paused; 5 cold + 5 warm + 10 min gate required before Wave 3 |
| **External Build Storage Status** | `/Volumes/12873`: `detached`; `UniXNU-build.sparsebundle`: `absent`; `/Volumes/UniXNUBuild`: `detached (not attached in read-only Phase 0)` |

### 4.1 Frozen Boot Arguments Snapshot (`macos-27.3-26C5035r`)

- **`board.toml` `payload.kernel_args`**:
  ```text
  debug=0x14e kt_fixed_zones=120 -no_slto_panic use_contiguous_hint=0 native-source-storage=1 native-ufs-root=1 offline-mobile-graphics-load=1 offline-mobile-graphics-client=1 offline-legacy-register=1 offline-legacy-gop=1 offline-legacy-unit-scale=2 offline-legacy-pm=1 offline-legacy-validate=1 offline-legacy-transfer=1 offline-legacy-phase=4 offline-key-events=1 aks=1 aks-sls=3 offline-hid-input=1 offline-hid-home=1 touch=4 touch-hid=1 touch-pen=1 buttons=1 keyboard=1 log=1 smp=1 armcpu-spi-ipi=1 armcpu-self-ipi=1 data-persist=2 backlight=1 cpufreq=4 dpu-scanout=2 no-lc=1 vsync=120 usb=1 adsp=2 audio=4 wifi=5 apfs-boot-shim=1 ethernet=1 bluetooth=1 fb-half=2 gpu-power=9 gpu-metal=1 fb-gpu=1 fb-bgra=1 gpu-dcvs=1 gpu-addon=1 timebase-hz=24000000 ca-triple-buffer=1 uefi-watchdog=1 vm_compression_limit=163840 ci-mps=0 fingerprint=1
  ```
- **`BootWatchdogPolicy.c` `PE_builtin_boot_args` (16K macOS build)**:
  ```text
  owner-staged-apps=1 owner-dataprotect=1 uefi-watchdog=1 disable-jobs=com.apple.cameracaptured,com.apple.ReportMemoryException sched_preemption_disable_debug_mode=0 interrupt-masked-debug-mode=0 validation_disables=0x11040 timebase-user=1 keyboard-lone=1 armcpu-edge=1 boot-payload-release=1 thermal=1 thermal-ms=100 thermal-level=1 cpufreq-boost=1 board-clock=7 gpu-pool=0 exec-env=iconservicesagent:CI_ENABLE_MPS=0 vmm-hide=adid,fairplayd,fairplaydeviceidentityd,akd,corebrightnessd,apsd,identityservicesd,imagent,AirPlayXPCHelper,AirPlayUIAgent,sharingd,rapportd,ControlCenter,wifip2pd,Weather,WeatherWidget gpu-owned-coherent=1 disable-watchdogd=1 offline-legacy-cpu-present=1 platform-sleep=1 gop-timed-present=1
  ```

---

## 5. Automated Static Checks & Explicit `--os macos-27` Dry-Run Results

### 5.1 Check (a): `Adreno740` Local `cbd0dca` vs Upstream `6093143` / `PR #38` — **PASS**

- **Ancestor of `Adreno740` HEAD (`f98fc68`)**: `True` (`cbd0dca836ca29acc5354b9ab902cc9e1c2d7bb7`)
- **Upstream commit**: `609314389897eb0cf76810a486e20c6ad8a1d7ba` (`5c79c4f^2 == 6093143`: `True`)
- **`git patch-id --stable` match**: local `d464d5a7635d914d02ccc282df77bc265e7876bf` == upstream `d464d5a7635d914d02ccc282df77bc265e7876bf` (`IDENTICAL`)
- **Normalized patch body diff (excluding `index` blob header)**: `0` bytes difference
- **`NativeAdrenoVm.cpp` `observeStreamsChecked()` span**: lines `120..156`
  - Covers BOTH `ArmSmmu4KObserveStreams` and `ArmSmmu4KObserveOwnedStreams` inside wrapper (lines `[124]`)
  - Direct raw `ArmSmmu4KObserve*Streams` calls bypassing wrapper: `0` (`[]`)
  - All call sites routed through `observeStreamsChecked`: `4` sites (lines `[160, 164, 172, 183]`)
  - `native_adreno_smmu_observe_diag[12]` declared: `True`; slots written: `[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]` (all 12 words `0..11`)
  - Bounded `ttbr0_switched` retry (`IODelay(3)`): `True`
- **Recovery / Hangcheck 6-commit ancestry check on `Adreno740 @ f98fc68`**:
  - `a7219e6` (upstream `9578923`): ancestor=`True` — leave a working GPU alone in the stall handler
  - `87371ec` (upstream `2a91aa1`): ancestor=`True` — count the BV thread's progress as GPU progress
  - `4aeb7b9` (upstream `172f53f`): ancestor=`True` — blame no job for a ring switch the CP never finished
  - `4afa955` (upstream `a8fa18f`): ancestor=`True` — keep the GPU usable after one process's address space fails
  - `88241fa` (upstream `031f35c`): ancestor=`True` — a GPU access fault no longer fails other address spaces
  - `7e8d248` (upstream `54b41b8`): ancestor=`True` — retain the hung CP snapshot and locate fault address candidates

### 5.2 Check (b): `GpuPowerProbe.cpp` `gpuRestart()` 0 References to `gGpuHfiReady` — **PASS**

- **`UniXNU-sheng-feat-usbc-dp/package/GpuPowerProbe.cpp`**: **PASS**
  - `gpuRestart()` span: lines `2186..2335`
  - References to `gGpuHfiReady` inside `gpuRestart()`: **`0`**
  - All file-wide occurrences of `gGpuHfiReady` (strictly outside `gpuRestart()`):
    - Line `2554` (`namespace-scope declaration`): `volatile uint32_t gGpuHfiReady = 0;`
    - Line `2641` (`extern "C" void sheng_gpu_sleep_quiesce(void)`): `if (!__atomic_load_n(&gGpuHfiReady, __ATOMIC_ACQUIRE)) return;`
    - Line `3115` (`void gpuOn()`): `__atomic_store_n(&gGpuHfiReady, 1u, __ATOMIC_RELEASE);`
- **`UniXNU-sheng/package/GpuPowerProbe.cpp`**: **PASS**
  - `gpuRestart()` span: lines `2186..2335`
  - References to `gGpuHfiReady` inside `gpuRestart()`: **`0`**
  - All file-wide occurrences of `gGpuHfiReady` (strictly outside `gpuRestart()`):
    - Line `2553` (`namespace-scope declaration`): `volatile uint32_t gGpuHfiReady = 0;`
    - Line `2640` (`extern "C" void sheng_gpu_sleep_quiesce(void)`): `if (!__atomic_load_n(&gGpuHfiReady, __ATOMIC_ACQUIRE)) return;`
    - Line `3112` (`void gpuOn()`): `__atomic_store_n(&gGpuHfiReady, 1u, __ATOMIC_RELEASE);`

### 5.3 Check (c): Explicit `--os macos-27` Dry-Run, Issue #180 Contrast & Read-Only Host Checks — **PASS**

| Check | Target | Exit Code | Resolved OS Profile | Defconfig | GPU Backend | Page Size | Patches (Missing) | Modules | Temp Out Written |
|---|---|---:|---|---|---|---:|---|---:|---|
| `unixnu status --os macos-27 --json` | `UniXNU-sheng-feat-usbc-dp` | `0` | `macos-27.3-26C5035r` | `sheng_macos_defconfig` | `native` | `16384` | `188 (0)` | `36` | `False` |
| `unixnu status --os macos-27 --json` | `UniXNU-sheng` | `0` | `macos-27.3-26C5035r` | `sheng_macos_defconfig` | `native` | `16384` | `188 (0)` | `36` | `False` |
| `unixnu status --os 27 --json` _(Issue #180 contrast)_ | `UniXNU-sheng-feat-usbc-dp` | `0` | `ipados-27.0.1-24A446` _(iPadOS!)_ | `sheng_ipados27_defconfig` | `None` | `—` | `112 (—)` | `33` | `False` |

- **Ordered 188-patch series SHA-256 (`UniXNU-sheng-feat-usbc-dp`, `--os macos-27`)**: `9b80345c2869cd1f2363c133c94e99889765294b4f8290a4c1e650eda4e25e7b`
- **Ordered 188-patch series SHA-256 (`UniXNU-sheng`, `--os macos-27`)**: `b219bc163db0bc219e70b29ce9174ce618d72b897a2d140e35d85668c05ad780`
- **Read-Only Host Static Scripts (`PYTHONDONTWRITEBYTECODE=1`)**:
  - `UniXNU-sheng-feat-usbc-dp/scripts/check-log-formats.py`: exit `0` — `PASS log formats: 157 IOLog calls pass a literal format`
  - `UniXNU-sheng/scripts/check-log-formats.py`: exit `0` — `PASS log formats: 139 IOLog calls pass a literal format`
- **External Build Volume Note**: `/Volumes/12873` is **detached**; full build/payload steps remain blocked until external disk is attached and `hdiutil attach /Volumes/12873/UniXNU-build.sparsebundle` is run.

---

## 6. Phase 0 Gate Summary

- **Overall Phase 0 Freeze Verdict**: **PASS** (`Not run on hardware`)
- **Check (a) `Adreno740` PR #38 equivalence**: **PASS**
- **Check (b) `GpuPowerProbe.cpp` `gpuRestart()` 0 `gGpuHfiReady` refs**: **PASS**
- **Check (c) Explicit `--os macos-27` dry-run + Issue #180 guard + host checks**: **PASS**
- **Secrets Hygiene Self-Audit**: **PASS** (0 leaked chip IDs, private IPs, SSH keys, home paths, policy contents, firmware contents, or AI signatures)
- **Wave 1 Worktree Readiness**: Baseline frozen read-only; Wave 1A/1B/1C workers may proceed to create isolated `/*-feat-*/` worktrees without mutating baseline checkouts.
