# 小米平板 6S Pro（`sheng` / macOS 27.3）上游进度盘点与外设功能扩展实施计划

> 调研基线日期：**2026-12-11**（已 `git fetch upstream --prune` 并核查 `UniXNU/*`、`CrossDarwin/*`、`rponeawa/*`、`TongHuaQWQ/*`、`DinnerABC/*` 全部仓库与 PR；延续并更新早期路线图 [`2026-12-03-cd86-sleep-fingerprint-pen-camera-roadmap.md`](2026-12-03-cd86-sleep-fingerprint-pen-camera-roadmap.md)）。

---

## 1. 目标与背景（Goal Description）

结合上游最新进展与本机 `macos-27.3-26C5035r` 现有代码基线，分阶段在小米平板 6S Pro（SM8550，12 GiB）上补齐并验证四大系统级外设能力：

1. **指纹模块融入 macOS 系统功能层**：跟进上游 `UniXNU-sheng#168` 最新原生 **CryptoTokenKit (CTK)** 架构，打通原生壁纸锁屏解锁、登录、**密码本（`Passwords.app`）/ 系统授权弹窗（`LocalAuthentication`）**、`sudo` 及（可选）登录钥匙串 ECDH 自动解锁。
2. **麦克风验收与缺陷修复**：本机其实**已端到端实现并默认开启**内置麦克风（`WCD938x AMIC3 → SoundWire → ADSP → ShengAudio.driver`），需修复「纯播放时误开麦导致隐私绿灯常亮」的 `StartIO` 缺陷，并在 macOS 27.3（含 PR #182 `1 ms` 周期）上完成实机录音验收。
3. **USB-C OTG / Host 与拓展坞支持（含外接视频信号 DP Alt Mode）**：
   - **数据层**：对已编译但未实机验证外设枚举的 `QcomDwc3Xhci` 完成 OTG/Host 实机打通、内存映射泄漏与供电预算修复、PD 拓展坞角色切换、以及拓展坞常见外设（网卡/声卡/UVC 摄像头）支持；
   - **视频层**：从零构建 SM8550 **USB-C DisplayPort Alt Mode** 全栈（PMIC GLINK `32782` Altmode → `PS5169` Retimer → `QMP` Combo PHY DP → `MDSS DP0` AUX/EDID/Link Training → DPU 9.0 第二独立管线 `INTF_0` → `GopFramebuffer` 多屏热插拔）。
4. **摄像头功能**：分「近期立即可用的 **USB UVC 外接摄像头**」与「长期绿地开发的 **内置 MIPI 摄像头（前置 OV32D40 + 后置 S5KJN1）**」两条路线实施。

---

## 2. 上游最新进度全景盘点（2026-12-11 实查）

### 2.1 仓库与 PR 现状总表

| 领域 | 上游最新进度（`UniXNU/*` / 社区） | 本机当前状态 | 差距与复用结论 |
|---|---|---|---|
| **指纹与系统认证** | - **`UniXNU/UniXNU#364`**（**2026-12-10 已合入**）：收录 `TongHuaQWQ/MinimalAppleACM`（为未预链原厂 `AppleCredentialManager.kext` 的设备提供软件 ACM）。<br>- **`UniXNU/UniXNU#347`**（Open，12-05）：runtime 可选指纹打包框架。<br>- **`UniXNU/UniXNU-sheng#168`**（Open，**12-05 最新提交 `5dfe9e5d`**）：**重大架构升级！** 从旧版 `SecurityAgent` 插件迁移至原生 **macOS CryptoTokenKit (CTK) 智能卡驱动**（`TKSmartCardSlotEngine` + `TKSmartCardTokenDriver` + **OpenHanko** 读卡器端生物识别流 + QSEE `KeyMint` 硬件 EC P-256 签名 + P-256 ECDH `key-management` 雏形 + `ShengLockAgent`）。 | - 本机已预链苹果原厂 `AppleCredentialManager.kext`（`profile.toml` + `acm_fastsim=1` + `insecure_hpr=1`），**无需** `MinimalAppleACM`。<br>- 本机已含 `PR #168` 较早版本（`a0734e4`，`SecurityAgent` 模式）和本地已校验的两份原厂 TA（`fpcsheng.mbn` + `keymint.mbn`），以及本地新增的 `fp-idle-power=1`（`196d2b2`）。 | **可直接升级至上游 `5dfe9e5d` CTK 方案！** 彻底摆脱旧版黑色 `SecurityAgent` 弹窗，直通原生壁纸锁屏、登录、`Passwords.app` / `LocalAuthentication` 系统授权弹窗与 `sudo`。 |
| **麦克风与音频** | - **`UniXNU-sheng#162`**（Open，12-05）：原厂 DAP 扬声器 + 麦克风采集修复。<br>- **`UniXNU-sheng#182`**（Open，12-09）：`1 ms` ADSP 低延迟（~18 ms RT）与幽灵回声防护。 | - **端到端代码均已在本地且默认开启**（`adsp=2 audio=4`、`ShengAudio.driver` macOS 27.3 构建、`PR #182` 已合入 `3043035`）。<br>- iPadOS 27 实测通过；**macOS 27.3 实机录音未正式验收**。 | 发现 2 个核心问题需处理：① `ShengAudioPlugIn.c` `StartIO` 无条件同启输入/输出导致播放时误开麦并常亮绿灯；② `PR #182` 将采集包从 `960 B/10 ms` 改为 `96 B/1 ms`，需实机验证 `CODEC_DMA_TX_3` 是否稳定。 |
| **USB OTG / Host** | - **`UniXNU/QcomDwc3`**（最新 `f5edd26d`，11-16）：同时包含 `QcomDwc3Xdci`（Device）与 `QcomDwc3Xhci`（Host，`AppleUSBXHCI` 子类），通过 UCSI（GLINK `32779`）切换角色；ADSP 自主管理 5 V VBUS OTG 升压。<br>- **`UniXNU-sheng#166`**（Open，12-06）：MiPPS 握手前先请求 Host/DFP。 | - `QcomDwc3Xhci` 已随 `usb=1` 编译入 macOS 27.3 内核，预链了 `AppleUSBXHCI`/`Hub`/`HID`/`MassStorage`/`UVCService`。<br>- `porting.toml:955` 明确注明：**「xHCI 栈已能运行并完成命令，但尚未实机验证枚举任何外设/拓展坞」**。 | 离可用最近！但存在已知代码缺陷：`retimerInit`/`qmpInit` 泄漏 `IOMemoryMap`、反插 USB 3 未验证、缺少 DWC3 Host quirks（`GFLADJ`/`GUCTL`）、未设 Apple 端口电流属性（`kAppleCurrentAvailable`）、未预链 USB 网卡/声卡 kext。 |
| **USB-C DisplayPort 外接视频** | **上游全网为 0% 实现**（已查 `UniXNU/*`、`QcomDwc3`、`GopFramebuffer`、`uefi-sheng`、`LLM-Docs`、`CrossDarwin/*`、`rponeawa/*`，均无实现）。 | 硬件完全支持（SM8550 `mdss_dp0 @ 0x0ae90000` + `QMP Combo PHY` + `PS5169` Retimer + GLINK `32782`），但软件全链路空白：`QcomDwc3` 写死 USB-only，`GopFramebuffer` 为单内置屏单例架构。 | 属于**中大型 4 层自研工程**（Altmode/PHY → MDSS DP0 → DPU 第二管线 `INTF_0` → 多屏 `NativeLegacyDisplay`），完全可行但需按里程碑拆解。 |
| **摄像头（UVC + MIPI）** | **SM8550 内置摄像头上游全网为 0% 实现**（仅三星 S9 `starlte` iOS 16.5 有裸 MIPI 实验）；USB UVC 依赖的 `com.apple.UVCService` 已在 `profile.toml` 预链。 | - `BootWatchdogPolicy.c:81` 当前**硬禁用了 `com.apple.cameracaptured`**。<br>- 主线 Linux DTS 已完整给出本机三摄硬件拓扑：前置 **OV32D40**（32MP）、后置主摄 **S5KJN1**（50MP + GT9764 AF）、景深 **OV02B1B**（2MP）。 | **两条路径**：① **USB UVC 外接摄像头**在 USB Host 打通 + 解除 `cameracaptured` 禁用后即可快速验证；② **内置 MIPI 摄像头**为最大体量绿地工程（`camcc` + PM8010 + CCI I2C + `camss` RDI + Metal SoftISP + `CMIOExtension`）。 |

### 2.2 整体架构全景图

```mermaid
flowchart TB
    subgraph W1["Phase 1: 指纹 CTK 系统融合 + 麦克风修复（最快见效）"]
        FP_HW["FPC1020 + QSEE TrustZone<br/>fpcsheng.mbn + keymint.mbn"] --> FP_K["FingerprintProbe.cpp<br/>kern_ctl + 休眠/下电重同步"]
        FP_K --> FP_CTK["TKSmartCardSlotEngine + OpenHanko<br/>硬件 HAT 绑定 EC P-256 签名 / ECDH"]
        FP_CTK --> FP_OS["macOS 原生壁纸锁屏 / 登录 / Passwords.app<br/>LocalAuthentication / sudo / Keychain"]
        MIC_HW["WCD938x AMIC3 -> SWR2 -> ADSP"] --> MIC_HAL["ShengAudio.driver<br/>拆分独立输入/输出设备, 修绿灯误亮"]
    end

    subgraph W2["Phase 2: USB OTG / 拓展坞 / UVC 外接摄像头"]
        USB_PD["ADSP PMIC GLINK<br/>UCSI (32779) + 5V VBUS"] --> DWC3["QcomDwc3Xhci + AppleUSBXHCI<br/>修内存泄漏 / GFLADJ / 电流预算 / 反插"]
        DWC3 --> DOCK["USB-C 拓展坞外设<br/>HID / U盘 / USB网卡 / USB声卡 / UVC 摄像头"]
    end

    subgraph W3["Phase 3: USB-C DisplayPort Alt Mode 外接显示器"]
        ALT["GLINK 32782 Altmode<br/>Orientation + Pin C/D/E + HPD"] --> PHY["PS5169 Retimer + QMP Combo PHY<br/>2/4-lane DP + USB3 并发"]
        PHY --> DP0["SM8550 mdss_dp0 (0x0ae90000)<br/>AUX / EDID / Link Training / MSA"]
        DP0 --> DPU2["DPU 9.0 第二管线<br/>DMA_0/VIG_2 -> LM_2 -> CTL_1 -> INTF_0"]
        DPU2 --> GOP2["多屏 NativeLegacyDisplay<br/>isMainDisplay=false + hotPlug_notify + EDID"]
    end

    subgraph W4["Phase 4: 内置 MIPI 摄像头 (OV32D40 / S5KJN1)"]
        CSI["Sm8550CamCc + PM8010 + CCI I2C<br/>OV32D40 (前置) / S5KJN1 (后置)"] --> RDI["SM8550 CAMSS vfe_lite RDI DMA<br/>Apps SMMU 0x800 (零闭源 ISP 固件)"]
        RDI --> ISP["NativeMetal Compute SoftISP<br/>RAW10 -> NV12 (Demosaic / AE / AWB)"]
        ISP --> CMIO["macOS CMIOExtension<br/>Photo Booth / FaceTime / 浏览器"]
    end

    DWC3 -.共用 QMP PHY 与 PS5169.-> PHY
```

---

## 3. 需要用户审阅与决策的事项（User Review Required & Open Questions）

> [!IMPORTANT]
> **关于「密码本指纹授权」与苹果 Touch ID 的技术边界**
> - 在无 Apple SEP 硬件的 UniXNU 设备上，原厂 `BiometricKit` / `biometrickitd`（即 `.deviceOwnerAuthenticationWithBiometrics` 纯生物识别接口，如 Apple Pay、App 内独立 Touch ID 开关）无法在维持系统安全边界下运行。
> - 上游 `PR #168` 最新方案（`5dfe9e5d`）采用苹果官方原生 **CryptoTokenKit (CTK) 智能卡 + OpenHanko 读卡器端生物识别**，密钥永不离开高通 TrustZone (`KeyMint` + `fpcsheng`)：
>   - **可原生覆盖**：**原生壁纸锁屏解锁**、开机登录、**macOS 密码本（`Passwords.app`）**、Safari 自动填充、系统设置管理员弹窗（`LocalAuthentication` `.deviceOwnerAuthentication`）、`sudo`；若 `KeyMint` ECDH 自检通过，还可进一步打通**登录钥匙串（`login.keychain-db`）免密自动解锁**。
>   - **无法覆盖**：强制只认 Apple SEP Touch ID 的场景（Apple Pay、强制 `kSecAccessControlBiometryCurrentSet` 的第三方 App）。

> [!WARNING]
> **本机 `UniXNU-sheng` 存在 8 个未提交改动文件与未实机验证的 `cd88ce`**
> 当前 `UniXNU-sheng` 工作区除 9 份不可触碰的本机根卷策略文件外，还有 8 个未提交的修改文件（`BootDiagExport.c`、`ShengBattery.cpp`、`ShengDisplayStandby.cpp`、`ShengSleep.cpp`、`ThermalPolicy.h`、`TouchProbe.cpp`、`thermal_policy_host.c`、`drivers/ShengUfs`）。在进入实施前，建议先明确这些未提交改动是保留、单独 commit 存档还是与 `cd88ce` 一并整理，避免与新功能改动混杂。

> [!NOTE]
> **工程体量与推荐执行节奏**
> 本次提出的 4 项需求工作量差异极大：
> - **Phase 1（指纹 CTK 融合 + 麦克风修复与验收）** 与 **Phase 2（USB OTG/拓展坞 + UVC 摄像头）** 基于大量已有代码，**可最快落地见效（1–3 轮实机验证）**；
> - **Phase 3（USB-C DisplayPort Alt Mode 外接视频）** 与 **Phase 4（内置 MIPI 摄像头）** 属于**全网零先例的多层绿地驱动工程**，每项都需拆成独立子里程碑逐步上机验证。

### 待确认问题（Open Questions）
1. **推进顺序**：是否同意按 **Phase 1（指纹 CTK 系统集成 + 麦克风修复验收）→ Phase 2（USB OTG/拓展坞 + USB UVC 摄像头）→ Phase 3（USB-C DP Alt Mode 外接视频）→ Phase 4（内置 MIPI 摄像头，先攻前置 OV32D40）** 的顺序分批实施与上机验证？还是优先其中某一项？
2. **手头测试硬件**：验证 Phase 2/3 时，手边是否已有 **USB-C 拓展坞（带 USB-A / HDMI 或 DP 输出 / PD 供电）**、普通 USB 设备（U 盘/键鼠）以及（可选）**USB UVC 外接摄像头**？
3. **当前未提交改动**：`UniXNU-sheng` 中现有的 8 个未提交改动，实施前是先核对并按主题整理 commit，还是保持原状？

---

## 4. 分阶段详细实施方案（Proposed Changes）

---

### Phase 0：基线整理与环境准备

1. 核对 `UniXNU-sheng` 中 8 个未提交文件（绝不触碰 `scripts/policies/macos-27.3-26C5035r/` 下 9 份本机策略文件），按用户确认决定整理提交或保留基线。
2. 确认外置构建盘挂载（`/Volumes/UniXNUBuild`）及两份指纹原厂 TA（`fpcsheng.mbn`、`keymint.mbn`）校验和完好。
3. 所有新功能严格遵循：**零 AI 署名、每个功能独立 boot-arg 与回退开关、修改前先跑主机 ASan/UBSan 单测、`fastboot boot` 前必征得用户当次同意**。

---

### Phase 1：指纹模块原生系统融合（CTK）+ 内置麦克风修复与验收

#### 1A. 指纹模块升级至上游 `PR #168` 最新 CTK 架构（锁屏 / 登录 / 密码本 / 钥匙串 / `sudo`）

##### [MODIFY] `UniXNU-sheng/package/FingerprintProbe.cpp` & `package/QcomTeeWire.h`
- 同步 `PR #168` 提交 `5dfe9e5d` 的传感器状态上报与 QTEE 协议扩展（`+89/-5` 行、`+16` 行）。
- **修复与本机节能提交 `196d2b2`（`fp-idle-power=1`）的潜在交互风险**：
  - 当前 `ensureFpPowerLocked(true)` 在 `ldob9` 断电恢复后只拉高供电和 GPIO 41 复位，未重新下发 `SHENG_FP_TA_SENSOR_INIT`；若上电后 FPC1020 内部寄存器已掉电丢失，首次指纹识别会失败。
  - 方案：在 `FingerprintProbe.cpp` 跟踪 `sensorNeedsReinit` 标志——每当 `ldob9` 经历下电或 `platform-sleep` 唤醒后，在下一次 `kern_ctl` 连接或上电时自动重新执行轻量 `SENSOR_INIT` 握手（保留 `fp-idle-power=0` 兜底开关）。

##### [MODIFY] / [NEW] `UniXNU-sheng/scripts/fp/*` & `scripts/build-fingerprint-app.py` & `scripts/sheng-fp-cli.c`
同步整合 `PR #168` (`5dfe9e5d`) 完整原生 CTK 套件并保留本机兼容：
- `[DELETE]` `scripts/fp/FingerprintAuthorization.c`（退役旧版破坏壁纸锁屏的 `SecurityAgent` 插件；`FingerprintLoginPolicy.swift` 启动时自动还原原厂 `system.login.screensaver` 权限）。
- `[NEW]` `scripts/fp/FingerprintReader.{h,m}`：基于 `TKSmartCardSlotEngine` / `TKSlotParameters` 的虚拟智能卡读卡器，通过 root manager 串行访问 QSEE。
- `[NEW]` `scripts/fp/FingerprintTokenDriver.m` & `OpenHankoAuthOperation.{h,m}` & `FingerprintToken.c` & `FingerprintTokenSession.h`：
  - 注册 `org.unixnu.sheng.fingerprint.token` CTK Token Extension，对外暴露由 `KeyMint` 硬件保护的 **EC P-256 认证证书/公钥**（对象 `authentication`）。
  - 采用 **OpenHanko** 生命周期：`SIGN` 返回 `0x6982`（需要认证）→ `beginAuth` 创建 `OpenHankoPinpadAuthOperation` → `finishWithError:` 走读卡器 `VERIFY`（触发 FPC1020 实时采图 + 匹配并签发绑定到本次 `KeyMint` operation handle 的硬件 HAT）→ 紧随其后的 `SIGN` 在 8 秒单次凭据窗口内完成硬件签名。**全程不弹窗要求输入 PIN，且明文私钥永不出 TrustZone。**
  - **密码本（`Passwords.app`）与登录钥匙串自动解锁（Keychain Unseal）**：
    - 验证 `sc_auth pair` 配对后，系统 `LocalAuthentication`（已由原厂预链 `AppleCredentialManager.kext` + `acm_fastsim=1` 驱动）在原生壁纸锁屏、登录界面、系统设置、**`Passwords.app` 密码本**与 Safari 自动填充中拉起 CTK 认证流并触发指纹刷卡。
    - 重点实测 `FingerprintTokenDriver.m` 内建的 **P-256 ECDH `key-management` 候选通道**（APDU `0xca p2=1` / `0x20 p2=0x81` + `agreementConstraint`）：若高通 `keymint.mbn` 的 P-256 ECDH 硬件协商自检通过，即可进一步启用登录钥匙串免密解封（Keychain Wrapping），否则安全降级为纯签名模式（首次开机输一次密码解封钥匙串，之后锁屏/密码本/sudo 全程刷指纹）。
- `[NEW]` `scripts/fp/ShengLockAgent.c` & `org.unixnu.sheng-fingerprint.lock-agent.plist` & `FingerprintIdentity.swift`：状态提示与身份初始化/诊断闭环。
- `[MODIFY]` `scripts/fp/pam_sheng_fp.c`：改为请求同一 root broker 对随机 challenge 做硬件签名并验签，失败安全返回 `PAM_IGNORE` 回退密码。
- `[MODIFY]` `UniXNU-sheng/scripts/build-fingerprint-app.py` & `UniXNU/scripts/build-boot-runtime.py`：确保新增 CTK AppEx、`ShengLockAgent` 及全部 Mach-O 的签名与 CDHash 全部打入 `owner-trust.bundle` 信任缓存。

---

#### 1B. 内置麦克风修复与 macOS 27.3 实机验收

##### [MODIFY] `UniXNU-sheng/hal/ShengAudioPlugIn.c`
- **修复 `StartIO` 播放时误开麦导致隐私绿灯常亮与额外耗电的缺陷**（当前 L716–718 无条件同启 `ShengAudioStartOutput` + `ShengAudioStartInput`）：
  - **推荐方案（最符合 macOS 习惯）**：在 `ShengAudio.driver` 中将单一双工设备拆分为两个独立 CoreAudio `AudioDevice`：
    1. `kOutDevice`（`"Xiaomi Pad Speakers"` / 仅输出流 `kOutStream`，`StartIO` 仅调 `ShengAudioStartOutput`）；
    2. `kInDevice`（`"Xiaomi Pad Microphone"` / 仅输入流 `kInStream`，`StartIO` 仅调 `ShengAudioStartInput`，只有真正在录音/通话时才启动 ADSP 采集与点亮前置绿色隐私指示灯 + 键盘麦克风灯）。
  - 同步更新 `scripts/check-audio-hal-host.py` / `check-audio-mic-host.py` 单元测试覆盖独立设备枚举、音量/静音与独立 `StartIO`/`StopIO`。

##### [MODIFY] `UniXNU-sheng/package/AudioProbe.cpp`（视实机结果按需）
- 在 macOS 27.3（默认 `audio-period-ms=1`）上实测 200 周期采集自检与 QuickTime / 语音备忘录实际录音：
  - 若 `CODEC_DMA_TX_3` 在 `96 B / 1 ms` 周期下出现短读或超时，将采集周期与播放周期解耦（播放维持 `1 ms / 192 B` 低延迟，采集保持稳态 `5 ms` 或 `10 ms` 周期），确保 `micReady=1` 零丢帧。
- *(可选增强)* 后续如需立体声/降噪阵列，可在 WCD938x + TX Macro 路由中由单麦 `AMIC3` 扩展为双麦（如 `AMIC3 + AMIC1/AMIC4`），并在 `sheng_audio_sleep_quiesce()` 评估空闲关断 `micbias3`。

---

### Phase 2：USB-C OTG / Host 模式、拓展坞与 USB UVC 外接摄像头

#### 2A. `QcomDwc3` USB Host / OTG 修复与实机打通

##### [MODIFY] `UniXNU-sheng/drivers/QcomDwc3/QcomDwc3.cpp` & `QcomUcsi.h`
1. **修复 `IOMemoryMap` 内存泄漏**：`retimerInit()`（L253–305）与 `qmpInit()`（L307–334）在退出前补齐 `tlmm.map->release()`、`engine.map->release()`、`phy.map->release()`。
2. **补齐 SM8550 DWC3 Host 模式硬件初始化**：
   - 在 `setCoreRole()`（L666–684）切入 Host（`PRTCAPDIR=1`）后，对照 `ianchb/sm8550-mainline @ 42f3b40c` `dwc3/core.c` 校准 `GFLADJ`（19.2 MHz refclk `GFLADJ_30MHZ = 0x20` + `REFCLK_FLADJ`）、`GUCTL`、`GSBUSCFG0/1` 及 `GCTL_SOFITPSYNC`，防止高速/超高速枚举超时或同步传输抖动。
   - 优化 `followOrientation()`（L686–695）：每次从断开切到 Host/Device 时主动重同步 `PS5169` 与 `QMP`（不仅在 GPIO 11 翻转时），确保正反插 USB 3 拓展坞都能稳定建链。
3. **完善 UCSI 拓展坞角色判定（含 PD 边充边用拓展坞）**：
   - 审查 `cableChanged()`（L627–637）：当接入带 PD 供电的 USB-C 拓展坞时，平板为 **Power Sink（受电）+ Data Host / DFP（主机）**，需确认 `QcomUcsi` 在 Data Role Swap / AltMode 标志置位时也能正确进入 `kRoleHost`；同时核对上游 `UniXNU-sheng#166` 的 Host 请求时序避免与 MiPPS 充电认证冲突。
4. **发布 macOS USB 端口供电预算属性**：
   - 在 `QcomDwc3Nub`（L697–708）补充 `kAppleCurrentAvailable` / `kAppleCurrentExtra` / `kAppleMaxPortCurrentInSleep` 等属性（与 ADSP 5 V OTG 实际供电能力对齐，例如标准 900 mA / 1500 mA），避免 `AppleUSBHostPort` 误报「USB 配件需要电源」而拒绝供电型 U 盘或无源拓展坞。

#### 2B. 拓展坞常用外设驱动与 USB UVC 摄像头打通

##### [MODIFY] `UniXNU/profiles/os/macos-27.3-26C5035r/profile.toml`（按需）
- 当前已预链 `IOUSBHostFamily`、`AppleUSBXHCI`、`AppleUSBHub`、`AppleUSBHostCompositeDevice`、`IOUSBHostHIDDevice`、`IOUSBMassStorageDriver`、`driverkit.serial`、`com.apple.UVCService`。
- 实机接拓展坞测试后，如拓展坞内置 **USB 有线网卡** 或 **USB 声卡** 未由 DriverKit 自动拉起，补充预链对应原生 kext（如 `AppleUSBCDC*` / `AppleUSBNCM` / `AppleUSBECM` / `AppleUSBAudio`，严格检查 prelink 闭包不引入 `RTBuddy`/`AppleA7IOP` 依赖）。

##### [MODIFY] `UniXNU-sheng/package/BootWatchdogPolicy.c`（先通过 boot-arg 验证）
- 先不改默认策略，直接用 boot-arg `enable-jobs=com.apple.cameracaptured` 上机插接 **USB UVC 摄像头**，验证 `com.apple.UVCService` + `UVCAssistant.systemextension` 能否直接在 Photo Booth / FaceTime / 浏览器输出画面，同时观测 `cameracaptured` 是否仍产生被拒日志风暴；验证无副作用后再决定是否在默认配置中放开。

---

### Phase 3：USB-C DisplayPort Alt Mode 外接显示器（视频信号传输）

本阶段为全栈自研，严格以固定基线 `ianchb/sm8550-mainline @ 42f3b40c` 为唯一寄存器参考源，拆为 **3 个可独立验证的子里程碑**：

#### 3A. 里程碑 D1：PMIC GLINK Altmode (`32782`) + `PS5169` + `QMP Combo PHY` DP 侧

##### [MODIFY] `UniXNU-sheng/package/ShengBattery.cpp` & [NEW] `package/QcomAltmode.h`
- 在 `PMIC_RTR_ADSP_APPS` GLINK 分发器（`ShengBattery.cpp:662`，当前仅分发 `32778`/`32779`）中新增 **`PMIC_GLINK_OWNER_USBC (32782)`** 客户端：
  - 处理 `USBC_NOTIFY_IND`（解析方向 `normal/reverse`、Pin Assignment `C`/`D`/`E`、HPD 状态与 HPD IRQ）并回复 `USBC_PAN_ACK`。
  - 暴露状态与回调给 USB/DP 协同层（并通过 `BootDiagExport.c` 导出 `[usb dp]` 诊断行）。

##### [MODIFY] `UniXNU-sheng/drivers/QcomDwc3/QcomDwc3.cpp` & `QcomQmpUsb3.h` & [NEW] `QcomQmpDp.h`
- **`PS5169` Retimer 完整模式机**（对照 Linux `drivers/usb/typec/mux/ps5169.c`）：支持 `USB-only`、`4-lane DP`（Pin C/E）、`2-lane DP + USB3`（Pin D，拓展坞同时外接显示器 + USB 3.0 的核心模式！）与断开省电。
- **`QMP Combo PHY` (`0x088e8000`) DP 侧实现**（对照 Linux `phy-qcom-qmp-combo.c` `sm8550_usb3dpphy_cfg`）：
  - 支持 `kQmpComMode` = `USB3 (1)`、`DP (2)`、`USB3|DP (3)`，与 `QcomDwc3` 共用锁协调共享复位与电源轨；
  - 实现 RBR (1.62) / HBR (2.7) / HBR2 (5.4) / HBR3 (8.1 Gbps) PLL 配置及链路训练期电压摆幅（voltage swing）/ 预加重（pre-emphasis）表。

#### 3B. 里程碑 D2：SM8550 MDSS DisplayPort 控制器 (`0x0ae90000`)

##### [NEW] `UniXNU-sheng/package/ShengDisplayPort.{h,cpp}` & `package/tests/display_port_host.c`
对照 Linux `drivers/gpu/drm/msm/dp/` 实现纯 C 状态机 + IOKit 驱动（由独立 boot-arg `dp-out=0|1` 门控，默认 `0` 直到实机验证通过）：
- **`DISP_CC` (`0x0af00000`) DP 时钟**：使能 `DPTX0_AUX`、`DPTX0_LINK`、`DPTX0_LINK_INTF`、`DPTX0_PIXEL0` 分支与 RCG 源选择。
- **AUX 通道与 EDID 读取**：实现 DP AUX 事务、读取 Sink DPCD (`0x0000..0x000f`)、通过 I2C-over-AUX 读取外接显示器完整 **EDID**（含 CEA 扩展块）并解析可用分辨率/刷新率。
- **链路训练与视频流**：执行 Clock Recovery (TPS1) + Channel Equalization (TPS2/3/4)、计算 TU（Transfer Unit）与 MSA（Main Stream Attributes）、接入 MDSS 顶层中断（`GIC_SPI 83` = INTID 115，与 `ShengDisplayStandby.cpp` 共享中断分发器区分 MDP 与 DP0 中断）。
- **里程碑验收点**：在接入显示器/拓展坞后，即使未接 WindowServer，先通过 DP 控制器内置 TPG（Test Pattern Generator）在外部显示器成功点亮彩条并读取准确 EDID！

#### 3C. 里程碑 D3：DPU 9.0 第二显示管线 + 多屏 `GopFramebuffer`

##### [MODIFY] `UniXNU-sheng/drivers/ShengUfs/NativeUfs.cpp` & `UniXNU-sheng/package/ShengDisplayStandby.cpp`
- **MDSS SMMU 扩容**：将 `NativeUfs.cpp:316-384` 单屏 4 槽（128 MiB）扩展为双屏独立 IOVA 槽池（例如内屏 4 槽 + 外屏 4 槽，支持最高 4K60 帧缓冲三缓冲扫描）。
- **DPU 9.0 第二管线分配**：内屏保留 `VIG_0/1 → LM_0/1 → CTL_0 → INTF_1/2`；外屏动态分配 `DMA_0`（≤2560 宽）或 `DMA_0 + DMA_1` / `VIG_2 + VIG_3`（4K 双管拼接）→ `LM_2/3` → `CTL_1 (0x16000)` → **`INTF_0 (0x34000, DP0)`**。
- **合盖/息屏协同**：修改 `ShengDisplayStandby.cpp`，当外接 DP 处于活跃态时，内屏休眠（`disp-standby=3`）仅关闭内屏 DSI/INTF_1/2 与 DSI 时钟，**保持 `DISP_CC_MDP_CBCR` 开启**（天然支持合盖外接显示器模式），并把 `INTF_0` VBlank 中断分发给外屏实例。

##### [MODIFY] `UniXNU/drivers/GopFramebuffer/NativeLegacyDisplay.{h,cpp}` & `NativeGOPPresenter.cpp` & `UniXNU-sheng/package/LegacyDisplayProbe.cpp`
- **解除全局单例**：将 `gDirectDisplay`、`gHandoff`、`static inline scanReturn`/`snapshotPin` 改为实例成员；允许 `LegacyDisplayProbe.cpp` 发布第二个设备 nub（`/arm-io/dp-display`），实例化第二个 `NativeLegacyDisplay`（`isMainDisplay() == false`、`Transport = "DisplayPort"`）。
- **解耦 UEFI GOP**：允许 `primary == false` 实例脱离 `PE_current_console` 与 `0xb8000000` 启动，由 DP HPD 动态触发 `hotPlug_notify(this, 1/0)`。
- **动态 EDID 与分辨率切换**：根据 DP AUX 实读 EDID 生成多组 `TimingElements` 与 `IODisplayEDID`，开放 `setDigitalOutMode(colorID, timingID)` 动态重配 DP 与 DPU 管线。
- **Adreno GPU 多屏 Fence 回调**：将 `native_adreno_register_display_wake` 扩展为支持最多 2 个显示监听者，确保内外屏同显（镜像或扩展桌面）零撕裂/零卡死。

---

### Phase 4：内置 MIPI 摄像头（前置 OV32D40 优先，后置 S5KJN1 次之）

> [!NOTE]
> Phase 2B 的 **USB UVC 外接摄像头** 可以先解决视频会议刚需；Phase 4 的内置 MIPI 摄像头是高复杂度硬件驱动 + ISP + `CMIOExtension` 工程，建议拆为 4 个递进子里程碑实施，且全程使用主线 **RDI（Raw Dump Interface）+ Metal SoftISP** 路线，不依赖高通闭源 ICP/Spectra 固件。

#### 4A. 里程碑 E1：相机供电、时钟 (`camcc`) 与 CCI I2C 探测
- **[NEW]** `UniXNU-sheng/package/Sm8550CamCc.{h,cpp}`：实现 `camcc` (`0x0ade0000`) 关键 GDSC（`TITAN_TOP_GDSC`、`IFE_0/1/2_GDSC`）与时钟（`MCLK4`/`MCLK2`、`CSIPHY`、`CSID`、`IFE_LITE`），并经 RPMh 投票 PM8010（`l1m..l7m`）、PM8550（`l4b`/`l10b`）与 PM8550VS（`l1e`/`l3e`）电源轨 + `MMCX`/`MXC`。
- **[NEW]** `UniXNU-sheng/package/QcomCciI2c.{h,cpp}`：移植主线 `i2c-qcom-cci.c`（`cci0 @ 0x0ac15000`、`cci1 @ 0x0ac16000`）。
- **里程碑验收点**：在内核探针中成功上电复位并经 CCI 读出 **前置 OV32D40（`cci1_i2c1 @ 0x10`）** 与 **后置 S5KJN1（`cci0_i2c1 @ 0x10`）** 芯片 ID，不报错且关闭后完全断电零漏电。

#### 4B. 里程碑 E2：SM8550 CAMSS `vfe_lite` RDI 原始帧抓取（先攻前置 OV32D40）
- **[NEW]** `UniXNU-sheng/package/ShengCamera.{h,cpp}` & `ShengCameraOv32d40.h`：
  - 移植主线 `ov32d40.c` 2×2 binned RAW10 模式（如 `1632×1224 @ 30 fps` 或 `1080p`）；
  - 配置 `csiphy4`（`0x0acec000`，4-lane D-PHY）→ `csid_lite`（`0x0acca000`）→ `vfe_lite`（`0x0accb000`）RDI DMA，经 Apps SMMU 流 `0x800`（复用 `ShengUfs`/`QcomDwc3` 同款 Stage-1 1 GiB WB-IS 恒等映射 + `AppsSmmuLock`）直接写入环形 `IOMemoryDescriptor` / `IOSurface` 缓冲区；
  - 暴露 IOKit `ShengCamera` / `ShengCameraUserClient`（参照 `ShengAudioService.cpp` 加 `NativeSandboxGrantProcess`），并联动 `ShengLed.cpp` 在打开摄像头时点亮前置绿色隐私 LED。
- **里程碑验收点**：用户态测试工具经 `ShengCameraUserClient` 连续抓取 30 fps RAW10 帧并在本机离线转成可读 PNG 确认画面清晰无花屏。

#### 4C. 里程碑 E3：NativeMetal SoftISP + macOS 27.3 `CMIOExtension`
- **[NEW]** `UniXNU-sheng/scripts/cam/`（`ShengCameraExtension.systemextension` + Metal shader）：
  - 利用本机已非常成熟的 **`NativeMetal` (Adreno 740)** 跑轻量 Metal Compute Shader 完成 `RAW10 → NV12`（黑电平扣除、Malvar-He-Cutler 去马赛克、白平衡/色彩矩阵、Gamma、简单 2A 曝光/增益反馈闭环回写传感器寄存器）；
  - 使用现代 macOS **`CMIOExtension`**（`CoreMediaIO.framework`，不碰已废弃的旧版 DAL 插件）将画面以 `CVPixelBuffer` (`IOSurface` NV12) 发布给 `cmio.registerassistantservice`，并随 runtime addon 打入 `owner-trust.bundle`。
- 同步评估与 `BootWatchdogPolicy.c` 中 `com.apple.cameracaptured` 的启停协作。

#### 4D. 里程碑 E4（后续扩展）：后置主摄 S5KJN1 + GT9764 对焦马达
- 在前置链路完全稳定后，扩展 `cci0_i2c1 @ 0x10` + `csiphy3`（4-lane）+ `gt9764 @ 0x0c` VCM 自动对焦，在同一个 `CMIOExtension` 中注册第二个摄像头设备。

---

## 5. 验证计划（Verification Plan）

### 5.1 主机端自动化测试与离线审计（每个子阶段编码后必跑）

```bash
# Phase 1 — 指纹 CTK 与麦克风/音频主机 ASan/UBSan 单元测试
python3 UniXNU-sheng/scripts/check-fingerprint-host.py
python3 UniXNU-sheng/scripts/check-fingerprint-db-host.py
python3 UniXNU-sheng/scripts/check-fingerprint-app-host.py
python3 UniXNU/scripts/check-fingerprint-runtime-host.py
python3 UniXNU-sheng/scripts/check-audio-hal-host.py
python3 UniXNU-sheng/scripts/check-audio-mic-host.py
python3 UniXNU-sheng/scripts/check-audio-lifecycle-host.py

# Phase 2 & 3 — USB / Altmode / DP / 多屏主机单元测试（随开发新增）
python3 UniXNU-sheng/scripts/check-display-standby-host.py
python3 UniXNU/drivers/GopFramebuffer/scripts/check-scaled-swap.py  # 及新增多屏 FSM 单测
# 新增: check-usb-altmode-host.py / check-display-port-host.py / check-camera-host.py

# 全阶段内核构建与离线打包审计（必须全部 PASS 后才允许请求上机）
cd UniXNU && ./unixnu build --os macos-27 ...
python3 UniXNU/scripts/check-kernel-archive-flags.py ...
# 确认 __TEXT 余量 > 0、owner-trust.bundle 包含全部新增 Mach-O CDHash、仅含本机 Data UUID、零策略文件改动
# 提 PR 前必跑:
python3 UniXNU/scripts/porting-record.py check --device <PR工作树> --base upstream/main
```

### 5.2 实机人工验收清单（每次 `fastboot boot` 前均须征得用户当次同意）

| 阶段 | 实机验收项与成功标准 |
|---|---|
| **Phase 1A（指纹 CTK）** | 1) `kern.unixnu_fingerprint` 正常且经历息屏/`platform-sleep` 唤醒后无需重启仍可识别；<br>2) `Xiaomi Fingerprint.app` 完成录入与智能卡配对（`sc_auth list` 显示已配对）；<br>3) **原生壁纸锁屏**按侧边指纹直接解锁；<br>4) 打开 **密码本（`Passwords.app`）** 与系统设置管理员锁，按指纹授权通过；<br>5) 终端 `sudo -v` 按指纹通过，未按时安全回退密码；<br>6) 记录 ECDH `key-management` 钥匙串自动解封实测结果。 |
| **Phase 1B（麦克风）** | 1) `system_profiler SPAudioDataType` 与系统设置声音页面分别显示独立扬声器与麦克风；<br>2) 播放音乐时前置绿灯与键盘麦灯**保持熄灭**；<br>3) QuickTime / 语音备忘录录制语音波形清晰、无爆音无漂移，且录音期间绿灯准确亮起、停止后熄灭。 |
| **Phase 2（USB OTG / 拓展坞 / UVC）** | 1) `[usb host]` 日志记录 U 盘、键鼠、有源/无源拓展坞正反插均正常枚举（`system_profiler SPUSBDataType` 可见）；<br>2) 接 PD 拓展坞可同时边充电边读写外接存储；<br>3) 拓展坞有线网口/声卡（如有）及外接 USB UVC 摄像头在 Photo Booth 中正常出图。 |
| **Phase 3（DP Alt Mode 外接视频）** | 1) 接 USB-C 拓展坞 HDMI/DP 或直连 C-to-DP 线，日志读出显示器真实 EDID；<br>2) D1/D2 阶段外屏点亮 TPG 彩条；<br>3) D3 阶段 macOS「系统设置 → 显示器」出现第二块屏幕，支持镜像与扩展桌面、分辨率切换、热插拔无 panic、合盖/内屏息屏外屏不黑。 |
| **Phase 4（内置 MIPI 摄像头）** | 1) E1 读出 OV32D40 / S5KJN1 芯片 ID；<br>2) E2 抓出 30 fps RAW10 帧并离线还原清晰图像；<br>3) E3 Photo Booth / FaceTime / 浏览器实时预览流畅、色彩曝光正常、开摄像头亮绿灯、关摄像头断电零漏电。 |
