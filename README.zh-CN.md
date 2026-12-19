<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/logo-light.svg">
    <img alt="unixnu-huanmeng" src="assets/logo-light.svg" width="340">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/UniXNU/UniXNU"><img alt="上游 UniXNU" src="https://img.shields.io/badge/upstream-UniXNU-111111?logo=github&logoColor=white"></a>
  <a href="https://unixnu.com/zh/"><img alt="文档" src="https://img.shields.io/badge/docs-unixnu.com-2A5BD7?logo=readthedocs&logoColor=white"></a>
  <a href="#适配状态"><img alt="目标设备" src="https://img.shields.io/badge/device-小米平板%206S%20Pro%20(sheng)-FF6900"></a>
  <a href="HANDOFF.md"><img alt="系统" src="https://img.shields.io/badge/OS-macOS%2027.3%20(26C5035r)-0A84FF"></a>
  <a href="#赞赏支持"><img alt="赞赏支持" src="https://img.shields.io/badge/赞赏-微信-07C160?logo=wechat&logoColor=white"></a>
</p>

**本项目始终免费、开源，且严格不分发 Apple 系统文件、任何厂商私有固件/密钥或预编译启动镜像。**

<p align="center">
  <a href="README.md">English</a> | 简体中文
</p>

# unixnu-huanmeng

> **工作区说明：** 本仓库为工作区总控层（实机交接记录 [`HANDOFF.md`](HANDOFF.md)、协作与 PR 规范 [`CLAUDE.md`](CLAUDE.md)、架构设计 `docs/`、脚本 `scripts/` 与多仓锁版本清单 [`manifest/repos-sync.json`](manifest/repos-sync.json)）。所有内核、固件、驱动与 GPU 仓库均保持独立 Git 历史，通用改进均以干净的主题分支回馈上游 [UniXNU](https://github.com/UniXNU)。

在**小米平板 6S Pro**（代号 `sheng`，Qualcomm Snapdragon 8 Gen 2 / **SM8550**，**12 GiB DRAM**）上，基于 [UniXNU](https://github.com/UniXNU/UniXNU) 与 [NativeMetal](https://github.com/UniXNU/NativeMetal) 构建、启动并持续推进 **macOS 27.3（`26C5035r`）日常可用化** 的个人开发工作区。

工作区将本机 12 GiB 整合与上游贡献严格分层：通用驱动与系统修复拆分为自包含 PR 提交至上游，完整实机验证数据持续落盘在 [`HANDOFF.md`](HANDOFF.md)，各 fork 同步快照锁定在 [`manifest/repos-sync.json`](manifest/repos-sync.json)。

**🎉 最新进展（2026-12-19，`cd88dp6-16k`）：** 原生 **16 KiB CPU / 4 KiB GPU 混合页表**、**原生 USB-C DisplayPort Alt-Mode 外接显示器**（`dp=1|2|3`，1080p60/1440p144/4K、带供电 C2DP、热插拔与合盖切主屏）、**天气 App 3D 动态云层 VFX**（`NativeMetal` Metal 3 间参缓冲编码器 + FP16 FTZ 展宽 + `vmm-hide`）、**CoreImage >255 字节 HDR 拼接 DAG**、**1.16–1.23 GB/s UFS 流水读**以及《赛博朋克 2077》**`19.22 Avg FPS`**（`1024×768` FSR2 性能模式）均已实机验证。所有通用改进已拆分为 2026-12-19 上游 PR 批次（8 Ready + 5 Draft + [LLM-Docs#13](https://github.com/UniXNU/LLM-Docs/pull/13)），全 22 个 `zus12873/*` 个人 fork 均已同步至 `huanmeng/main`。

上游文档：[unixnu.com/zh/](https://unixnu.com/zh/)。最新实机里程碑与待办清单：[`HANDOFF.md`](HANDOFF.md)。

## 适配状态

严格区分**实机已验证**与**仅完成主机测试（尚未上机）**：

| 子系统 | 状态 | 核心进展与实测数据 |
| --- | --- | --- |
| **引导与大内存** | 实机已验证 | 原生 16 KiB CPU / 4 KiB GPU 混合页表（[UniXNU#398](https://github.com/UniXNU/UniXNU/pull/398)、[ShengUfs#21](https://github.com/UniXNU/ShengUfs/pull/21)），`uefi-sheng` 12 GiB 动态 ABL 内存图 + `DarwinBoot` 9 GiB 回收，可用内存 **10.32 GiB** |
| **GPU（`NativeMetal` / A740）** | 实机已验证 | 默认 `gpu_backend = "native"` + SM8550 GPU LLCC；>255B CoreImage HDR DAG、Metal 3 VFX 间参编码器、FP16 FTZ 展宽、Tier-2 空描述符与越界钳位、仅计算 `MTLHeap` `TILED_6_3`（[NativeMetal#81](https://github.com/UniXNU/NativeMetal/pull/81)）；《赛博朋克 2077》**`19.22 Avg FPS`** |
| **显示与 USB-C DP** | 实机已验证 | 原生 USB-C DisplayPort Alt-Mode + SM8550 DPU 9.0 `CTL_1`/`INTF_0` 外接屏（`dp=1|2|3`，[QcomDwc3#3](https://github.com/UniXNU/QcomDwc3/pull/3)、[UniXNU-sheng#222](https://github.com/UniXNU/UniXNU-sheng/pull/222)）；硬件 DPU VBlank IRQ 与 NT36532E 面板偏压待机 |
| **CPU 调度与热控** | 实机已验证 | SM8550 ACV BCM + LMh CPUFreq + `VDD_APC1` 防 LMh 软限频 + 自动热控充电旁路、P 核 SPI 亲和路由、显示等待唤醒 GPU DCVS、多源 `ThermalLevel` 融合（[#171](https://github.com/UniXNU/UniXNU-sheng/pull/171) 已合入） |
| **Wi-Fi / AirDrop / AirPlay** | 实机已验证 | WCN7850 单跳冒烟 `528.3 Mbps` / 单流 `443.0 Mbps`（`39.7 GB` 零错零泄漏），MHI M3 休眠唤醒，`awdl0` + `en0` 共存双向 AirDrop，AirPlay 4:2:0 / 软解默认配置 |
| **输入与音频外设** | 实机已验证 | 原生内置 Apple `MTCompactV7` 多指触控板、Novatek 触控、小米焦点笔 / 2 代笔（磁吸充电 + BLE 压感）、ADSP/CS35L43 扬声器与麦克风、蓝牙 |
| **休眠与电源管理** | 实机已验证 | `platform-sleep=1` 默认核级 PSCI `0x40000004`、GPU GX MMIO/IRQ 防挂起（[UniXNU-sheng#224](https://github.com/UniXNU/UniXNU-sheng/pull/224)），AC 同步与 `smart_chg` 旁路（[#174](https://github.com/UniXNU/UniXNU-sheng/pull/174)） |
| **macOS 生态与体验** | 实机已验证 | Apple ID 登录（[#324](https://github.com/UniXNU/UniXNU/pull/324) 已合入）、App Store、`/Library/Apple` CLT 物化 + 触控板手势自愈 + `MusicBridge` `trun` 修复（[UniXNU#399](https://github.com/UniXNU/UniXNU/pull/399)）、`AppleKeyStoreState` `-6`/sel 31/OOL 修复（[AppleKeyStoreState#4](https://github.com/UniXNU/AppleKeyStoreState/pull/4)）、天气 VFX 与 Apps 列表修复 |
| **指纹与合盖外屏** | 仅主机验证（Draft） | FPC1020 + QSEE TA 硬件就绪；系统设置指纹 prefPane + `SFAuthorizationPluginView`（[UniXNU-sheng#223](https://github.com/UniXNU/UniXNU-sheng/pull/223)）、合盖外屏算力保持与 `protectionBits() -> 0`（[GopFramebuffer#18](https://github.com/UniXNU/GopFramebuffer/pull/18)、[ArmCpu#14](https://github.com/UniXNU/ArmCpu/pull/14)、[UniXNU-sheng#221](https://github.com/UniXNU/UniXNU-sheng/pull/221)）及 `owner-vg-vfs=1`（[UniXNU#400](https://github.com/UniXNU/UniXNU/pull/400)）均以 Draft 提交（`Not run on hardware`） |

## 仓库

本工作区协同维护的 6 个顶层仓库（全部 22 个仓库均已按实机基线 `cd88dp6-16k` 同步至 `huanmeng/main` 分支并锁定在 [`manifest/repos-sync.json`](manifest/repos-sync.json)）：

| 仓库 | 上游 | 个人 Fork（`zus12873`） | 内容 |
| --- | --- | --- | --- |
| `UniXNU` | [UniXNU/UniXNU](https://github.com/UniXNU/UniXNU) | [zus12873/UniXNU](https://github.com/zus12873/UniXNU) | 核心构建系统、macOS 27.3 profile、prelink 闭包、有序会话恢复、AirDrop/Music 兼容库 |
| `UniXNU-sheng` | [UniXNU/UniXNU-sheng](https://github.com/UniXNU/UniXNU-sheng) | [zus12873/UniXNU-sheng](https://github.com/zus12873/UniXNU-sheng) | 小米平板 6S Pro 板级驱动：Wi-Fi/`awdl0`、`MTCompactV7` 触控板、触控笔、指纹、音频、热控与休眠 |
| `UniXNU-sm8550-common` | [UniXNU/UniXNU-sm8550-common](https://github.com/UniXNU/UniXNU-sm8550-common) | [zus12873/UniXNU-sm8550-common](https://github.com/zus12873/UniXNU-sm8550-common) | SM8550 通用 SoC 定义（紧跟 `upstream/main`） |
| `uefi-sheng` | [UniXNU/uefi-sheng](https://github.com/UniXNU/uefi-sheng) | [zus12873/uefi-sheng](https://github.com/zus12873/uefi-sheng) | Mu-Silicium UEFI 固件（12 GiB 动态 ABL 内存图与 9 GiB 窗口回收） |
| `NativeMetal` | [UniXNU/NativeMetal](https://github.com/UniXNU/NativeMetal) | [zus12873/NativeMetal](https://github.com/zus12873/NativeMetal) | Adreno 740 原生 Metal 图形驱动栈（基于 `upstream/2077`） |
| `LLM-Docs` | [UniXNU/LLM-Docs](https://github.com/UniXNU/LLM-Docs) | [zus12873/LLM-Docs](https://github.com/zus12873/LLM-Docs) | UniXNU 跨会话技术文档镜像 |

<details>
<summary>驱动与工具子模块清单（<code>manifest/repos-sync.json</code> 锁定 16 仓，分支 <code>huanmeng/main</code>）</summary>

| 子模块路径 | 个人 Fork（`zus12873`） | 说明 |
| --- | --- | --- |
| `UniXNU/drivers/Adreno740` | [zus12873/Adreno740](https://github.com/zus12873/Adreno740) | 16K/4K 混合页表、Method 21、限幅 `snapshot()` IB 扫描（[PR #34](https://github.com/UniXNU/Adreno740/pull/34)） |
| `UniXNU/drivers/AdrenoMetal` | [zus12873/AdrenoMetal](https://github.com/zus12873/AdrenoMetal) | `m2v` 回退后端优化与 HDR argument encoder |
| `UniXNU/drivers/AppleKeyStoreState` | [zus12873/AppleKeyStoreState](https://github.com/zus12873/AppleKeyStoreState) | `systemKeychain (-6)`、selector 31 与 OOL `prepare()`/`complete()`（[PR #4](https://github.com/UniXNU/AppleKeyStoreState/pull/4)） |
| `UniXNU/drivers/ArmCpu` | [zus12873/ArmCpu](https://github.com/zus12873/ArmCpu) | P 核 SPI 亲和路由、PSCI 休眠/深睡与调试器唤醒 |
| `UniXNU/drivers/DarwinBoot` | [zus12873/DarwinBoot](https://github.com/zus12873/DarwinBoot) | 9 GiB 内存窗口、`/chosen/darwinboot-memory-floor` 与 HOB 恢复 |
| `UniXNU/drivers/GopFramebuffer` | [zus12873/GopFramebuffer](https://github.com/zus12873/GopFramebuffer) | 硬件 DPU VBlank IRQ、显示等待唤醒 GPU DCVS 与无锁 ring fence 回退 |
| `UniXNU/drivers/RamBlock` | [zus12873/RamBlock](https://github.com/zus12873/RamBlock) | 4 MiB / 1024 段传输上限与多缓冲 `readv` 流水读 |
| `UniXNU/drivers/SoftwareAES` | [zus12873/SoftwareAES](https://github.com/zus12873/SoftwareAES) | 按设备派生 FairPlay 密钥与拒绝遥测 |
| `UniXNU/kits/ArmSmmu4K` | [zus12873/ArmSmmu4K](https://github.com/zus12873/ArmSmmu4K) | 16 KiB CPU / 4 KiB GPU 混合页表 SMMU 引擎 |
| `UniXNU/kits/XnuPrelink` | [zus12873/XnuPrelink](https://github.com/zus12873/XnuPrelink) | XNU prelink 工具（紧跟 `upstream/main`） |
| `UniXNU-sheng/drivers/Ath12kWifi` | [zus12873/Ath12kWifi](https://github.com/zus12873/Ath12kWifi) | WCN7850 AWDL/AirDrop 引擎、MHI M3 休眠唤醒与高吞吐数据面 |
| `UniXNU-sheng/drivers/QcaBluetooth` | [zus12873/QcaBluetooth](https://github.com/zus12873/QcaBluetooth) | 2.4 GHz Wi-Fi/AWDL 共存期 LE 扫描限流 |
| `UniXNU-sheng/drivers/QcomDwc3` | [zus12873/QcomDwc3](https://github.com/zus12873/QcomDwc3) | PS5169 / QMP COM DP Alt-Mode 钩子与 XDCI HS 保活（[PR #3](https://github.com/UniXNU/QcomDwc3/pull/3)） |
| `UniXNU-sheng/drivers/ShengHidInput` | [zus12873/ShengHidInput](https://github.com/zus12873/ShengHidInput) | 小米焦点笔与触控笔 2 代 BLE / 压感接入 |
| `UniXNU-sheng/drivers/ShengNovatekTouch` | [zus12873/ShengNovatekTouch](https://github.com/zus12873/ShengNovatekTouch) | 共模干扰隔离与开盖/远离基线重建 |
| `UniXNU-sheng/drivers/ShengUfs` | [zus12873/ShengUfs](https://github.com/zus12873/ShengUfs) | 16K `PAGE_SIZE` vroot 对齐（[PR #21](https://github.com/UniXNU/ShengUfs/pull/21)）、AH8 + 4 槽 `readv` 与 DPU SMMU 窗口 |

</details>

## 上游 PR 进展

### 待合入（Ready for Review）

- **2026-12-19 GPU、USB-C 外接屏、16K 与平台稳定性批次**：
  [NativeMetal#81](https://github.com/UniXNU/NativeMetal/pull/81) ·
  [QcomDwc3#3](https://github.com/UniXNU/QcomDwc3/pull/3) ·
  [UniXNU-sheng#222](https://github.com/UniXNU/UniXNU-sheng/pull/222)（USB-C DP 外接屏） ·
  [UniXNU-sheng#224](https://github.com/UniXNU/UniXNU-sheng/pull/224)（天气 `vmm-hide`、`AppPredictionClient`、面板唤醒、PSCI 默认、GPU GX 防护） ·
  [UniXNU#398](https://github.com/UniXNU/UniXNU/pull/398)（16K `dyld`/`fsck` CS 根治） ·
  [ShengUfs#21](https://github.com/UniXNU/ShengUfs/pull/21)（16K vroot 对齐） ·
  [UniXNU#399](https://github.com/UniXNU/UniXNU/pull/399)（`/Library/Apple`、手势、`MusicBridge`） ·
  [AppleKeyStoreState#4](https://github.com/UniXNU/AppleKeyStoreState/pull/4)（`-6`、sel 31、OOL prepare） ·
  [LLM-Docs#13](https://github.com/UniXNU/LLM-Docs/pull/13)
- **既有待合入系列**：
  [UniXNU#354](https://github.com/UniXNU/UniXNU/pull/354)（AirDrop/AirPlay） ·
  [UniXNU-sheng#179](https://github.com/UniXNU/UniXNU-sheng/pull/179)（`MTCompactV7` 触控板） ·
  [UniXNU-sheng#174](https://github.com/UniXNU/UniXNU-sheng/pull/174)（电池同步与 `smart_chg`） ·
  [UniXNU#334](https://github.com/UniXNU/UniXNU/pull/334)（Music.app Widevine 桥接） ·
  [Adreno740#34](https://github.com/UniXNU/Adreno740/pull/34)（限幅 `snapshot()` IB 扫描）

### 草稿（Draft — 仅主机验证，未上机）

- **合盖外屏算力保持与 `protectionBits() -> 0`（3 仓联动）**：
  [GopFramebuffer#18](https://github.com/UniXNU/GopFramebuffer/pull/18) ·
  [ArmCpu#14](https://github.com/UniXNU/ArmCpu/pull/14) ·
  [UniXNU-sheng#221](https://github.com/UniXNU/UniXNU-sheng/pull/221)
- **可选 VFS 卷组与系统设置指纹 UI**：
  [UniXNU#400](https://github.com/UniXNU/UniXNU/pull/400)（`owner-vg-vfs=1`） ·
  [UniXNU-sheng#223](https://github.com/UniXNU/UniXNU-sheng/pull/223)（`ShengFingerprint.prefPane` + `SFAuthorizationPluginView`）

<details>
<summary>部分已合入上游 PR</summary>

- **NativeMetal 与 GPU 文档**：[NativeMetal#61](https://github.com/UniXNU/NativeMetal/pull/61)–[#64](https://github.com/UniXNU/NativeMetal/pull/64)、[#1](https://github.com/UniXNU/NativeMetal/pull/1)–[#9](https://github.com/UniXNU/NativeMetal/pull/9)、[#12](https://github.com/UniXNU/NativeMetal/pull/12)–[#18](https://github.com/UniXNU/NativeMetal/pull/18)、[LLM-Docs#2](https://github.com/UniXNU/LLM-Docs/pull/2)、[#8](https://github.com/UniXNU/LLM-Docs/pull/8)
- **Apple ID 与 FairPlay**：[XnuPrelink#8](https://github.com/UniXNU/XnuPrelink/pull/8)、[SoftwareAES#3](https://github.com/UniXNU/SoftwareAES/pull/3)、[UniXNU#324](https://github.com/UniXNU/UniXNU/pull/324)、[UniXNU-sheng#150](https://github.com/UniXNU/UniXNU-sheng/pull/150)
- **板级、热控、Wi-Fi 与显示**：[UniXNU-sheng#171](https://github.com/UniXNU/UniXNU-sheng/pull/171)、[#149](https://github.com/UniXNU/UniXNU-sheng/pull/149)、[Ath12kWifi#13](https://github.com/UniXNU/Ath12kWifi/pull/13)、[GopFramebuffer#11](https://github.com/UniXNU/GopFramebuffer/pull/11)、[UniXNU#307](https://github.com/UniXNU/UniXNU/pull/307)

</details>

## 快速开始

```sh
git clone https://github.com/zus12873/unixnu-huanmeng.git
cd unixnu-huanmeng

# 按 manifest/repos-sync.json 还原锁定的多仓快照（不编 UEFI 可加 --skip-edk2-submodules）
python3 scripts/sync-workspace.py --restore
python3 scripts/sync-workspace.py --verify --check-remote

# 检查工具链并构建 macOS 27.3 内核与载荷（所有命令均须带 --os macos-27）
./scripts/check-env.sh
cd UniXNU
NATIVE_METAL_DIR="$PWD/../NativeMetal" ./unixnu build kernel payload \
  --os macos-27 \
  --data-ramdisk <output>/runtime/data.dbr
```

拉取干净的上游 6 仓可使用 [`scripts/bootstrap.sh`](scripts/bootstrap.sh)，完整构建说明见 [unixnu.com/zh/building](https://unixnu.com/zh/building)。

## 文档导航与合规边界

| 路径 | 内容 |
| --- | --- |
| [`HANDOFF.md`](HANDOFF.md) | 最新实机进度、测试数据、保留镜像与下一步待办 |
| [`CLAUDE.md`](CLAUDE.md) | 仓库布局、分支与上游 PR 检查规范（含 `porting-record` 与 `LLM-Docs`）、隐私红线 |
| [`manifest/repos-sync.json`](manifest/repos-sync.json) | 工作区与子模块 Commit 锁版本清单 |
| [`docs/`](docs/) | 专项架构设计、实施计划（`docs/superpowers/`）、故障分析、基准报告与历史归档 |

**合规与隐私排除：** 本仓库与所有同步分支均严格排除 Apple 系统文件（IPSW/DMG）、高通/小米闭源固件（`WCN7850`、`devauth.mbn`、`fpcsheng.mbn`、UEFI 闭源二进制等）、编译生成的启动镜像（`*.img` / `*.dbr`）、本机根卷策略、`unique_chip_id`、SSH 私钥以及局域网/设备标识信息。

## 致谢

本项目深度基于并受益于以下开源项目与社区探索：

- [UniXNU](https://github.com/UniXNU/UniXNU) 及 [UniXNU/NativeMetal](https://github.com/UniXNU/NativeMetal) 核心团队
- [macOS-DroidVM](https://github.com/Droid-VM/macOS-DroidVM) 提供的 macOS 27 内核补丁与 Data 种子基础方案
- [CrossDarwin](https://github.com/CrossDarwin) 与社区贡献者在 SM8550 / Adreno 740 图形与调度上的探索

## 赞赏支持

如果本项目或回馈上游的 PR 对你有所帮助，欢迎扫码请我喝杯咖啡。

<img src="assets/sponsor-wechat.jpg" alt="微信赞赏码 — huanmeng" width="260">
