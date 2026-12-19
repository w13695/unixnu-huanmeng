# Handoff：小米平板 6S Pro（sheng）上的 macOS 27.3

更新于：2026-12-20

### 0-disp-standby3-lid-reset-20261220. 实机根治 `disp-standby=3` 合盖进引导（`GopFramebuffer#20` 与 `LLM-Docs#13` 已补实机闭环数据；`ShengDp` 重试 PR 已就绪待推送；Music 视频根因已定位）

- **用户实机验证 + 只读 SSH 全量遥测核验（2026-12-20，`sleep-disp3-fix-12g-20261220`）**：
  - 用户确认“正常合盖睡眠，开盖唤醒，当前亮屏在桌面”。
  - 只读 SSH 复核（`up 21 mins`，`hw.pagesize=16384`，`vm.pagesize=16384`）：`kern.bootargs` 确认 `disp-standby=3`、`dp=3`、`vm_compression_limit=163840`、`armcpu-psci-idle=4`、`native-ufs-ah8=15`、`wifi-aspm=1`、`dpu-vblank=1`、`diag=1`（无 `data-reset=` / 无临时 `disp-standby=0/2` / 无 `sleep-psci=0`）；live `sysctl`：`kern.unixnu_disp_standby=3`、`kern.unixnu_panel_bias_sleep=1`、`kern.unixnu_panel_off_park=1`、`kern.unixnu_wifi_sleep_off=2`、`kern.unixnu_sleep_psci=1073741828`（`0x40000004`）、`kern.unixnu_sleep_system=0`。
  - `pmset -g log`：`Clamshell Sleep` 82 s → `DarkWake to FullWake`（`WakeTime: 0.355 sec`），`WindowServer` PID `175` 全程存活（`20:51`）。
  - `kern.unixnu_disp_diag`（2 轮睡醒，含 1 次合盖 + 1 次电源键）：`[sleep] stage=2 sleeps=2 lid=1 pwr=1 will=2 woke=2`、`[sleep psci] state=0x40000004 att=2 pd=2 inl=0 err=0 rc=0 tick_refused=0`、`[disp pm] fsm=0 gated=0 slp=3 wk=3 dcs=200/0 intf_f=0/0 clk=30/30/0 to=0 err=0 dcs_us=149 wk_ms=143`、`[panel power] en=1 cuts=2 cold_ups=2 inits=2 init_fail=0`、`[wifi sleep] en=2 off=2 on=2 m3=2 m3_last=0`、`[bluetooth sleep] q=2 r=2 fb=0 dw=2 cd=0 rec=0 st=2`、`[touch] st=4 fr=83212 err=0 wake=3/0/3/3 rc=0`。外接 DP 插拔/合盖主屏切换尚未在本构建复测。
  - **已同步上游留言**：`GopFramebuffer#20`（https://github.com/UniXNU/GopFramebuffer/pull/20#issuecomment-7873248342 ）与 `LLM-Docs#13`（https://github.com/UniXNU/LLM-Docs/pull/13#issuecomment-7873248690 ）。
- **`ShengDp.cpp` `dpWorker` `wait_awake` 重试 PR 工作树就绪（本地已过 `porting-record`，未推送 / 未开 PR）**：
  - 工作树 `UniXNU-sheng-pr-dpworker-wait-awake`，分支 `fix/dpworker-wait-awake-retry`（基线 `upstream/main 79050c5`，已包含 `#232`/`#233`/`#234`）。
  - 提交：`9879d02a45d9bd7fe4d5caadb501594417665911`（`package/ShengDp.cpp` +7/-1）+ `826b27f`（`docs(porting):` 更新 `porting.toml` `display` 区域证据）。
  - 验证：`check-sheng-dp-host.py`（208×2 + wiring）、`check-display-standby-host.py`（212×2）、`check-panel-power-host.py`（221×2）、`check-sheng-sleep-host.py`（467）、`check-log-formats.py`（154）、`porting-record.py check --device UniXNU-sheng-pr-dpworker-wait-awake --base upstream/main`（`sheng: 18 structured areas checked`，exit 0）。
- **Music 视频无法播放根因定位（`UniXNU#399` 旁注，与 `#399` 本身 3 项已验修复独立）**：
  - **现场日志证据**（2026-12-19 08:41:07..10 `Music[924]`）：`play> select> forcing SNPlayer for video` → `ExternalProtectionStatusChanged [Video = Protected]` → `08:41:10.831` `FairPlay backend failed for 1700421442 (fmp4_init_parse_failed); falling back to Widevine EME+MSE backend for this session`。
  - **源码级根因**：
    1. `UniXNU/scripts/music-bridge/MusicBridge.mm:802-830`（`resolveBridgedAdamID`）未区分视频与纯音频，把 Music Video 的 HLS 同样替换成静音音频 WAV；
    2. `UniXNU/scripts/music-bridge/MusicFairPlayController.mm:726` 在 `#EXT-X-MEDIA:TYPE=AUDIO` 设了 `v.isAudioMedia = true`，但 `selectBestM3u8Variant()`（`:817-856`）**完全未使用 `isAudioMedia`**，且 `:834` 把所有非 Atmos/非 ALAC 变体（含视频 `#EXT-X-STREAM-INF`）都标成 `isAac = true`，按带宽选中了视频轨；
    3. `parseFmp4InitSegment()`（`:858-952`）仅解析音频 box（`enca`/`mp4a`/`alac`/`ec-3`/`ac-3`），遇到视频 init segment 即报 `fmp4_init_parse_failed`，且 `:1219` 将其归为会话级致命错误，触发 `tryFallbackFairPlayToWidevine()`（`MusicBridge.mm:1571-1575`）污染整个 `Music.app` 会话；
    4. **视频画面本身尚未实现**：`MusicBridge` 仅含纯音频 `AVSampleBufferAudioRenderer` 与 `kKdFlagsAudioSampleAes = 1u`（尚未验证 `libCoreLSKD.so` 是否支持视频解密 flags）；若放行给原生 `AVPlayer` 则因缺 Apple SEP 命中 `-42966`（与 `TV.app` 同因）。
  - **查重**：查过 `UniXNU/LLM-Docs` `upstream/main`、`CrossDarwin` 及 `gh search prs/issues --owner UniXNU`（`protectionBits`、`ExternalProtection`、`music video`、`KDDecrypt`），没有现成视频修复。
  - **后续待选**：① 推送并开 `ShengDp` `dpWorker` 重试 PR（同步 `LLM-Docs`）；② 低风险修复 `MusicFairPlayController.mm`（`selectBestM3u8Variant` 优先/限定 `isAudioMedia` 且排除视频编解码，`fmp4_init_parse_failed` 不触发整会话回退 Widevine，保留音频轨播放与会话不被污染）；③ 如需真正显示 MV 画面，单独立项验证 `libCoreLSKD.so` 视频解密与 `AVSampleBufferDisplayLayer` 集成。

- **实机 A/B 根因闭环（`sleep-bt-dp-12g-20261220`，16 KiB CPU / 4 KiB GPU，3 份 `kern.unixnu_prev_log` 均为 `msg_mode=1` 无 panic 硬复位）**：
  - `untagged-13502005`（Boot 1）：Idle Sleep `ON_STATE->ON_STATE (f->9)` DarkWake 触发全套 quiesce（Wi-Fi 进 M3、`DISP_CC` 门控），随后 `ON_STATE->SLEEP_STATE (9->0)` 在 `1810.636` 截断复位。
  - `untagged-f4422a1`（Boot 2）：默认 `0x40000004` + `wifi_sleep_off=2` + `panel_bias_sleep=1` + `disp_standby=3` **通过 321.7 s Idle Sleep + 电源键唤醒**（`649.760 -> 970.182`，`intid 513`、`ticks 0`、`panel back`、`sheng touch: scan recovery reload=1 rc=0`）；随后 `sleep_psci=0` + 合盖在 `1183.819` 复位进引导。
  - `untagged-182993f8`（Boot 3）：`sudo sysctl -w kern.unixnu_sleep_psci=0` 成功执行（`sysctl[961]` / `sysctl[962]` 均退出 0），合盖开盖仍在 `329.043` 截断复位进引导（证明非 `#224` 默认 `0x40000004` 导致）。
  - **单变量矩阵（用户实机验证）**：
    - `sleep_psci=0 wifi_sleep_off=0 panel_bias_sleep=0 disp_standby=3` → **进引导**；
    - `sleep_psci=0 wifi_sleep_off=0 panel_bias_sleep=0 disp_standby=0` → **正常合盖唤醒**；
    - `sleep_psci=0x40000004 wifi_sleep_off=2 panel_bias_sleep=1 disp_standby=0` → **正常合盖唤醒**；
    - `sleep_psci=0x40000004 wifi_sleep_off=2 panel_bias_sleep=1 disp_standby=2`（不关 `DISP_CC` 时钟，仅 DCS 软待机）→ **正常开合盖看到登录界面**。
- **精确代码根因**：`UniXNU-sheng @ f10a096`（及已合入 `UniXNU-sheng#224`）将 `sheng_display_standby_wait_awake()` 改为 `bool` 并在 `inSystemSleep=1` / `DISP_CC` 关时钟期间返回 `false`，但 `UniXNU/GopFramebuffer` `origin/main`（`53f49cd`）与本地 `d8b10a2` 仍声明为 `void` 并忽略返回值，合盖瞬间 WindowServer 迟到帧向已关时钟的 `DISP_CC` 写 DPU MMIO，立即触发硬件复位直进引导（快于 `BootLog` 2 s 刷盘窗口）。另外 `BootLog.c:2945-2948` 在未开 `log-sys=1` 时会过滤掉 `SL` / `K` / `L` / `B` 行（三份 `log.bin` 均无 `SL st=`）。
- **DarkWake 审计**：已检查 `ShengSleep.cpp` 全部 11 个 quiesce 钩子（`keyboard`、`audio`、`bt`、`gpu`、`cpufreq`、`awdl`、`wifi`、`dp`、`display_standby`、`battery`、`sleep_system`），重复进入 `WillSleep` 均为幂等；`ON_STATE->ON_STATE (f->9)` 触发 `WillSleep` 为 macOS 标准 DarkWake 行为，未做推测性改动，待上机复测 Idle Sleep。
- **代码修复、PR 与主机测试（`Not run on hardware`）**：
  - **`UniXNU/GopFramebuffer#20`**（https://github.com/UniXNU/GopFramebuffer/pull/20 ，`OPEN`，`fix/wait-awake-sleep-mmio-guard` @ `cbc321775f68e392fa2cdb70bd9c7fcf2a9e085c`，基于 `origin/main 53f49cd`）；本地子模块 `UniXNU/drivers/GopFramebuffer`（`local/wait-awake-sleep-guard` @ `0bf473b`）与 `UniXNU` `main` @ `7ad33d48`（本地未推，钉住 `0bf473b`）。补回 `bool sheng_display_standby_wait_awake(void)` 与 `waitDisplayAwake()`，守卫 `flipStagedNow()`、`stop()`、空帧 `directToBoot()`、直接槽位 `flip()` 与 GPU 回退 `directToBoot()`；`Test/check-scaled-swap.py` 补齐 `#19` UBWC 桩并新增直接槽位/空帧休眠跳帧验证。两树 `check-scaled-swap.py` / `check-color-matrix.py` / `check-console-handoff.py` / `check-fence-wait.py` 全部 **PASS**。
  - **`UniXNU/LLM-Docs#13`**（https://github.com/UniXNU/LLM-Docs/pull/13 ，`OPEN`，已推 `docs/sheng-dp-nativemetal-16k-sync` @ `5cb34b62e2afd7579d07cb187d460f96bd3e4a90` 并留言 https://github.com/UniXNU/LLM-Docs/pull/13#issuecomment-7872064127 关联 `GopFramebuffer#20`）。
  - `UniXNU-sheng`（`main` @ `2fc5061`，本地未推，未开 PR）：`ShengDp.cpp` `dpWorker` 在 `sheng_display_standby_wait_awake()` 返回 `false` 时重挂 `wakePending` 并休眠重试；`check-sheng-dp-host.py`（220×2）、`check-display-standby-host.py`（212×2）、`check-panel-power-host.py`（221×2）、`check-sheng-sleep-host.py`（467）、`check-log-formats.py`（148）全部 **PASS**。
- **12 GiB RELEASE 构建与打包（v1 拦截 → v2 全部通过，`Not run on hardware`）**：
  - **v1 拦截**：首次构建（`boot.img` `32b87644...`、`kernel.macho` `287ddf8e...`）被反汇编审计拦下——`./unixnu release` 的 `== submodules` 把未钉进 `UniXNU` 的 `drivers/GopFramebuffer` 重置回了 `d8b10a2`（`NativeLegacyDisplay` 缺 `tbz/cbz w0`）。已在 `UniXNU` 提交 `7ad33d48` 钉住 `0bf473b` 后清中间产物重编 v2。
  - **v2 构建元组**：`UniXNU @ 7ad33d48521d`（`GopFramebuffer @ 0bf473b1`）、`UniXNU-sheng @ 2fc506120a0a`、`uefi-sheng @ a4486991a00e`（`SHENG_RAM_GB=12` → `RELEASE_CLANGPDB` `SHENG_12GB_MEMORY_MAP=1`: `208` 文件，`8GB`: `0`）；构建日志 `/Volumes/UniXNUBuild/sheng-macos27-sleep-disp3-fix-12g-20261220/release-build-v2.log`（exit `0`，`4m19s`）。
  - **反汇编审计（编译 `.o` 与封包 `kernel.macho` 双重确认）**：**10/10** 处 `BL _sheng_display_standby_wait_awake` 全部按 `w0` 分支守卫（`tbz/cbz w0` 或 `mov x8, x0; tbz w8`）：`NativeLegacyDisplay` **5/5**（`opaque411_228909` 3 处、`flipStagedNow` 1 处、`stop` lambda 1 处）、`ShengDp` `dpWorker` **1/1**、`ShengExternalDisplay` **4/4**（`setPowerState`、`opaque291_220910`、`opaque411_228909`、`dpHotplugCallback` lambda）。
  - **双系统更新包**：`/Volumes/12873/sharkywoa_work/macos-27-stage-sleep-disp3-fix-12g-20261220/`（已覆写 v1；`SHA256SUMS.txt` **17/17 OK**；`1-Update-MacOS-Payloads-sleep-disp3-fix-12g-20261220.bat` strict CRLF、`GPU_SIZE=15074000`、`FW_SIZE=82524`；保留 `unixnu.toml` 与 Windows 11）。未触碰 `macos-27-stage-sleep-bt-dp-12g-20261220`、`macos-27-stage-latest-upstream-dp-12g` 或平板。
  - **离线审计与关键 SHA-256**：
    - `fastboot/boot-12gb.img`（`70,270,976 B`，`ANDROID!` header v4）：`f897064c45acd0a2919d79f82efad95257014943e395b8df7292eb2c7231de6e`
    - `payload.img`（`268,435,456 B`）：`48075fd4ccc52f86f4d501133e67897fdf7f0b446e3f0107dc81f21bc2552fdc`
    - `kernel.macho`（unsealed，`146,833,408 B`）：`9cda0128c2d1e6a81c33cdc09ec7e68f2a6fc55bb62688cad172f90c38686d8a`
    - `EFI/UniXNU/Payloads/kernel.macho`（sealed，`146,833,408 B`，`0xfeedfacf`）：`f2ee04a307beb1d4eb78a854cbcfc07c311f26381f26f72e1598d125e138b7a8`
    - `EFI/UniXNU/Payloads/kernel.macho.gpuaddon`（`NGPUADD2`，`15,074,000 B`，`332` `.nmir3`）：`ea70c63ea8c17a6f81e0f9771dded93a73750d9a8765a1133076115312362a50`
    - `EFI/UniXNU/Payloads/kernel.macho.trustcache`（`451,772 B`）：`9de07c25779e3b4454d0a4c2702a81c1321793ed12e8b1e923eaa5bd71d251c0`
    - `EFI/UniXNU/Payloads/kernel.macho.crypto-hmac.json`（`344 B`）：`5e947f0f18efdefabd3381ddf6ca4849dde8af0f4d27892c6b7185d6b21da298`
    - `EFI/UniXNU/Payloads/kernel.macho.adt`（`19,272 B`，仅 `[520..775]` 256 B random-seed 差异、3/3 UUID 一致）：`910a9605a37cce4ba08afc2cc73332bbab36784e23334617c13d3adc54195823`
    - `vroot`（`1,712 B`）、`scratch-data.img`（`21,508,256 B`）、`wn8030_mcu.bin`（`82,524 B`）均与 `sleep-bt-dp-12g-20261220` 字节一致；`kernel_command_line` 含 `dp=3`、`dpu-ubwc=2`、`vm_compression_limit=163840` 且无 `data-reset=`。
    - 构建卷恢复并校验：`diskutil verifyVolume /Volumes/UniXNUBuild` `File system check exit code is 0`（已重新挂载可读写）。
- **上游 PR 实时状态（`gh` 核验于 2026-12-20）**：
  - **已全部合入（2026-12-19）**：`NativeMetal#81`（`db624fa1`）、`QcomDwc3#3`（`094920db`）、`GopFramebuffer#19`（`8bb92fc1`）、`GopFramebuffer#18`（`53f49cd5`）、`ArmCpu#14`（`13a27d44`）、`ShengUfs#21`（`d9cdb02c`）、`AppleKeyStoreState#4`（`22556aee`）、`UniXNU#398`（`0cae3a4b`）、`UniXNU-sheng#224`（`fae2ec7b`）、`UniXNU-sheng#222`（`9da7713b`）、`UniXNU-sheng#221`（`532d4a8c`）。
  - **已关闭**：`UniXNU#334`、`#354`、`#400`；`UniXNU-sheng#109`–`#112`、`#174`、`#179`、`#223`；`Adreno740#33`、`#34`。
  - **仍打开（4 个）**：`GopFramebuffer#20`（Ready，新开）、`LLM-Docs#13`（Ready，已更新并留言）、`UniXNU#399`（Ready，Music 音频重启后恢复，Music 视频待查 `ExternalProtectionStatusChanged [Video = Protected]`）、`NativeMetal#83`（Draft）。
- **查重**：查过 `UniXNU/GopFramebuffer` `origin/main`（`53f49cd`）与 PR 列表（`#1`–`#19`）及 `gh search prs --owner UniXNU "wait_awake"`，上游没有 `bool sheng_display_standby_wait_awake()` 守卫。
- **下一步**：① 等用户授权推送 `UniXNU-sheng-pr-dpworker-wait-awake`（`fix/dpworker-wait-awake-retry`，`9879d02` + `826b27f`）并开 PR（同步 `LLM-Docs`）；② 决定是否实施 `MusicFairPlayController.mm` 的 `isAudioMedia`/视频编解码过滤与防整会话回退低风险修复（MV 画面需单独立项验证 `libCoreLSKD.so` 视频解密 + `AVSampleBufferDisplayLayer`）；③ 按需补测本构建外接 DP 插拔/合盖主屏切换。

### 0-sleep-bt-wake-20261219. 深睡/蓝牙/暗屏防打断/唤醒与能耗优化合入 `UniXNU-sheng/main`（主机全绿，`Not run on hardware`）

- **依据**：用户批准方案 [plan_sleep_bt_wake_20261219.md](file:///Users/huanmeng/.gemini/antigravity/brain/6d93608b-1f71-4428-afe4-3579831a965e/plan_sleep_bt_wake_20261219.md) 及 4 项决策（默认 `platform-sleep-psci=0x40000004` / `wifi-sleep-off=2` / `panel-bias-sleep=1` 且 `kern.unixnu_sleep_system=0` 显式 opt-in；并入 `b00b4d3`+`b713d0b` GPU ACD AOSS QMP 通知与重试；并入 `bb053fc` 睡眠/息屏清理充电旁路；默认 `bright_save=3`）。
- **已提交至 `UniXNU-sheng/main`（基于 `7beb755`，7 个独立提交，零 AI 署名、未 push、保留 9 个本地策略文件与 `drivers/Ath12kWifi` 不动）**：
  1. `436fec7` `feat(wifi): port PCIe0 L2 sleep teardown and T_PVPERL wake wait`（保留 PR `#228` M3 唤醒等待及 `sheng_wifi_sleep_stats[4..5]`）。
  2. `f10a096` `fix(display): harden panel cold-init recovery and fix wait_awake bool ABI`（将 `sheng_display_standby_wait_awake()` 由 `void` 改为 `bool`，修复与 `ShengDp.cpp` / `ShengExternalDisplay.cpp` 的 ABI 不匹配；保留 DP 守卫）。
  3. `4efb6d4` `feat(cpufreq): port bright_save=3 burst filter default and disable telemetry daemons`（保留 `main` 的 `native_external_display_active` 合盖逻辑及 `uiDeadlineBoost`；`bright_save=3` 默认开启，新增 `desktop-compose-save` / `desktop-state` / `idle-burst` 测试）。
  4. `7de6f7f` `feat(power): port AOSS QMP GPU ACD notice with retry and battery sleep bypass clear`（`QcomQmpRequest` + 5× `-60` 重试；16 条 GLINK intent；`sheng_battery_thermal_bypass_update_ex`）。
  5. `32cdae2` `fix(bluetooth): recover from DarkWake sleep lock and add respawn grace window`（未改 `drivers/QcaBluetooth` 子模块；新增 `BluetoothSleepPolicy.h` 与 2000 ms 唤醒宽限窗口及 1 次有界重初始化恢复）。
  6. `d55d44a` `fix(input): allow dim/WillSleep cancel, release cover keys, and guard power-key hold`（`wn8030_allow_user_activity` / `wn8030_user_activity_interval_ms` 250 ms 暗屏/入睡取消间隔、皮套键盘按键释放、睡态电源键免 420 ms 长按延迟）。
  7. `4263a9c` `feat(sleep): port ShengSleepSystem, sleep defaults, and wire subsystem diagnostics`（`ShengSleepSystem.{h,cpp}`、`QcomRpmh` `set_request`/`invalidate`、`VideoProbe`/`CpuFreqProbe` 睡眠投票、`BootDiagExport.c` 诊断行与 `kern.unixnu_sleep_system`、`WillSleep`/`WillNotSleep`/`WillPowerOn`/`HasPoweredOn` 毫秒日志）。
- **主机测试（本回合全部实跑通过，ASan/UBSan）**：
  - `check-sleep-system-host.py`：`259 checks PASS` + `sleep system wiring: PASS`
  - `check-sheng-sleep-host.py`：`467 checks PASS`
  - `check-wifi-sleep-link-host.py`：`51 checks PASS` + `wifi sleep link wiring: PASS`
  - `check-display-standby-host.py`：`cc: 212 checks PASS`, `c++: 212 checks PASS`
  - `check-panel-power-host.py`：`cc: 221 checks PASS`, `c++: 221 checks PASS` + `panel power wiring: PASS`
  - `check-bluetooth-sleep-policy-host.py`：`cc: 29 checks PASS`, `c++: 29 checks PASS`
  - `check-cpufreq-snapshot-host.py`：28/28 场景 PASS（含 `bright-idle-l3` 固定 B1 `bright_save=1` 验证与默认 `bright_save=3` 全量验证）+ LUT decoder ABI v2 PASS
  - `check-adsp-host.py`：`4197 checks PASS`（含 `test_qmp_request`）
  - `check-thermal-policy-host.py`：PASS（含 `sheng_battery_thermal_bypass_update_ex`）
  - `check-wn8030-host.py`：`99 chunks, 49756 code bytes` + `2860 checks PASS`
  - `check-log-formats.py`：`148 IOLog calls pass a literal format`
  - `check-boot-watchdog-policy.py`：PASS
  - `check-battery-host.py`：`16073 checks (+ 25 ShengBattery.cpp contract checks)` PASS
  - `check-gpu-power-host.py`：PASS
  - `check-sheng-dp-host.py`：`cc/c++: 220 checks` PASS
  - `check-wifi-link-host.py`：PASS
  - 未运行：`check-bluetooth-board.py`（依赖外置盘构建树 `IOPlatformExpert.cpo.json`）；`check-touch-host.py`（脚本按相对路径查找 `UniXNU-sheng/drivers/QcomGeniSpi`，实际在 `UniXNU/drivers/QcomGeniSpi`）。
- **DP 实机只读排查已实锤根因（当前平板所跑旧镜像 `latest-upstream-dp-12g` @ `7beb755`）**：
  - 实机确认：`hw.pagesize: 16384`、`vm.pagesize: 16384`；`kern.bootargs` 含 `dp=3 gpu-acd=0 gpu-ifpc=0 disp-standby=3 dpu-scanout=2 dpu-vblank=1`（无 `dpu-ubwc=2`，`hw.unixnu_dpu_ubwc_scanout: 0`）。
  - `kern.unixnu_dp_status`：`dp en=1(lvl=3) stage=2 alt=1(62) active=0 lanes=0 rev=0 hpd=0 pin=0 mux=0 svid=0xff01`、`aux ok=3196 err=7`、`rate=270000 lanes=4 m/n=2417/27000 mvid=0x7295`、`ext conn=0 val=0/1(r1) flip=0/0 vsync=0 hp=88`。
  - `/usr/bin/log`（`07:45:19..07:46:25`）直接抓到完整死循环链：
    - `sheng dp: phase1 lanes=4 rev=1/0 dpcd=1(r12/540000/4ln) edid=1(F27G67Q Pro 3 modes)`
    - `sheng dp: trained 270000/4ln`（及 `540000/4ln`）`map=e4 mode=2560x1440@60 tpg=0 rdy=0(0)`
    - **`sheng ext: skip plug while display clocks sleeping`**
    - `sheng ext: unplug` → `WindowServer: Display 2 hot plug 0 ("out")`（约每 223 ms 重复一次，零 `"hot plug 1"`）。
  - 根因：旧镜像 `7beb755` 的 `sheng_display_standby_wait_awake()` 返回 `void`，被 `ShengExternalDisplay.cpp:837` `dispClockReady()` 按 `bool` 调用读取了错误的 `w0=0`，导致亮屏时也跳过 `sheng_dp_dpu_start()` 和 `native_legacy_hotplug_notify(this, 1)`，而 `ShengDp.cpp:1290` 已提前置位 `hotplugReported=true` 且 `dpuActive=false`，触发每 223 ms 拆链重训热插拔风暴。**`f10a096` 已在 `UniXNU-sheng/main` 将其改为返回 `bool`（`gStandbyWaitNeeded == 0` 时直接返回 `true`）**。
- **构建与链接修复（`e8e349c`）**：
  - 首次全量链接仅报 2 个静态 `weak_import` 符号缺失：在 `GpuPowerProbe.cpp` 导出 `sheng_gpu_work_mhz`（复用现有 `sumWork / sumNs` 并在 `sheng_gpu_sleep_quiesce()` 清零）；从 `CpuFreqProbe.cpp` 移除未合入 DFPS 的 `sheng_disp_dfps_desktop_changed` 调用。复跑 `check-cpufreq-snapshot-host.py`（28/28 场景）与 `check-gpu-power-host.py` PASS；因 sparsebundle 内 `hdiutil attach` 返回 `Permission denied`，将新构建 `runtime` 独立软链至 `/private/tmp/sheng-sleep-bt-dp-12g-runtime` 后完整通过。
- **12 GiB RELEASE 构建与打包产物（`Not run on hardware`）**：
  - 构建元组：`UniXNU @ c3a6cd472da6`（`NativeMetal @ caf82f5b`）、`UniXNU-sheng @ e8e349c`、`uefi-sheng @ a4486991a00e`（`SHENG_RAM_GB=12`）、`--os macos-27 --gpu-backend native --target RELEASE` + `-fmacro-prefix-map`。
  - 构建输出：`/Volumes/UniXNUBuild/sheng-macos27-sleep-bt-dp-12g-20261220/sheng/macos-27.3-26C5035r/sheng_macos/`
  - 双系统更新包：`/Volumes/12873/sharkywoa_work/macos-27-stage-sleep-bt-dp-12g-20261220/`（`SHA256SUMS.txt` **17/17 OK**；`1-Update-MacOS-Payloads-sleep-bt-dp-12g-20261220.bat` strict CRLF、`GPU_SIZE=15073752`、`FW_SIZE=82524`）。未触碰 `macos-27-stage-latest-upstream-dp-12g`、`cd88dp7-16k` 或平板。
  - 离线审计：`check-bluetooth-board.py` **PASS**；`SHENG_12GB_MEMORY_MAP=1` = **452** / `8GB` = **0**；`kernel_command_line` = `949 B`（含 `dp=3`、`dpu-ubwc=2`、`vm_compression_limit=163840`，无 `data-reset=`）；`kernel.macho` 含全部新增导出符号，`_sheng_display_standby_wait_awake`（`__TEXT_EXEC` `0x52c11f0`）反汇编确认 `ldar w8; cbnz w8, slow; mov w0, #1; ret`；`NGPUADD2` `393` 项 / `332` `.nmir3`；`vroot` 与 `scratch-data.img` 同 `latest-upstream-dp-12g` 字节一致；`ADT` 仅 `random-seed` 256 B 差异、UUID 一致；`boot-12gb.img` header v4；`diskutil verifyVolume /Volumes/UniXNUBuild` exit `0`。
  - 关键 SHA-256：`fastboot/boot-12gb.img`（`70,266,880 B`）`45402d8cc0cdf183...`、`payload.img`（`268,435,456 B`）`fa72d0d6fe0005f1...`、`EFI/UniXNU/Payloads/kernel.macho`（`146,817,024 B`）`e3c44976a0805411...`、`kernel.macho.gpuaddon`（`15,073,752 B`）`c4e462aee81dbe56...`、`kernel.macho.trustcache`（`451,772 B`）`56ded4712683fcaa...`、`kernel.macho.vroot` `6e8ac799a4197680...`。
- **上机验证注意**：硬件状态 **`Not run on hardware`**。可在 Windows 11 管理员运行 `1-Update-MacOS-Payloads-sleep-bt-dp-12g-20261220.bat`（保留现有 `unixnu.toml` 与 Windows 11，确保含 `dp=3`、`vm_compression_limit=163840` 且无 `data-reset=`），重点实机 A/B 验证：DP 插线是否消除 `skip plug while display clocks sleeping` 风暴并正常出画、暗屏/入睡打断、睡醒延迟、Bluetooth/AirDrop、充电旁路清理与 `bright_save=3` 功耗。如需测 `fastboot/boot-12gb.img`，按 Issue #185 需先查 `slot-retry-count:a > 4` 并获当次同意，冷启动与 `fastboot boot` 分别验证。

### 0-latest-upstream-dp-12g-20261219. `codex/latest-upstream-20261219` 追齐主线 + 5 项本地功能补回 + 12 GiB 构建与打包（`Not run on hardware`）

- **主线检出已切换（2026-12-19 22:53）**：已将根目录下 5 个开发主检出（及全部子模块）切换至下方最新构建提交，所有切换前 HEAD 均保留 `backup/pre-switch-20261219` 回滚分支（`NativeMetal` 新建 `local/latest-upstream-20261219`，原 `local/integration-20261202-2077 @ 0758560` 保持不动）：
  - `UniXNU` `main`：`515bde01` → **`c3a6cd472da6`**（23/23 子模块对齐，无 `-`/`+`/`U`；保留 `drivers/DarwinBoot/Test/__pycache__/`）
  - `UniXNU-sheng` `main`：`84eaf663` → **`7beb755a52fb`**（8/8 子模块对齐，无 `-`/`+`/`U`；`scripts/policies/macos-27.3-26C5035r/` 9 个本地策略文件 SHA-256 切换前后字节一致；`drivers/QcomIris/{deps,out}` 与 `drivers/Ath12kWifi/tools/__pycache__/` 保留）
  - `NativeMetal` `local/latest-upstream-20261219`：`07585609` → **`caf82f5bcbc3`**（保留 `tools/nm-a740-vsc-smoke/out/`）
  - `uefi-sheng` `sheng`：`ec496e3f` → **`a4486991a00e`**
  - `UniXNU-sm8550-common` `main`：`2dc650ca` → **`507be685956d`**（fast-forward）
  - `LLM-Docs` `main`：保持 `90f1a318`（零本地提交）；各 `*-latest-upstream-20261219` 工作树保持原样。
- **状态**：所有独立主机测试、12 GiB 构建、离线审计与双系统打包均由 `wave-verifier` 独立核验 PASS；**未触碰平板、`cd88dp6-16k`、`cd88dp7-16k` 或旧 8 GiB 构建目录；零 push / 零 PR / 零 AI 署名**。硬件状态：`Not run on hardware`。
- **最新工作树元组（均在 `codex/latest-upstream-20261219`）**：
  - `UniXNU-latest-upstream-20261219 @ c3a6cd472da6`（基线 `e7b934c3`；子模块：`AppleKeyStoreState @ 5b99277a`［保留 `4be1a2f7` freestanding 头文件 + 完整 `c4f2f65`/`#4` `-6`/selector 31/OOL `prepare`/`complete`］、`GopFramebuffer @ d8b10a27`［`protectionBits()->0` + UBWC 4.0］、`ArmCpu @ 42a98da3`［`native_external_display_active`］、`XnuPrelink @ 1e1e0f00`［PR #13］、`ArmSmmu4K @ 1ed0093b`［PR #5 + Wave 2B］、`NativeMetal @ caf82f5b`、`Adreno740 @ 0bd6c5e4`、`DarwinBoot @ d4caa2cf`、`SoftwareAES @ 6940b69c`）。
  - `UniXNU-sheng-latest-upstream-20261219 @ 7beb755a52fb`（追齐上游 `c47c499c` `#228` Wi-Fi M3 唤醒等待 + `#229` `kernel_stack_pages=2`；子模块：`ShengUfs @ 6b58f0bb`［补回误丢的 PR #22 `4d086a9f` 非递归 PRDT + `1157f08` + 8×32M DPU + `kUfsWbDefaultEnabled=false`］、`QcomDwc3 @ 3f90727d`［PR #3］、`Ath12kWifi @ ae131dd5`［避开 PR #23 `wmi.c:6349` UAF 并保留 AWDL MAC 轮换修复］、`QcaBluetooth @ 2e10ce0c`、`QcomIris @ 0fe88e30`）。
  - `NativeMetal-latest-upstream-20261219 @ caf82f5bcbc3`（基于 `82c2454f` ABI v6 / Cache v12；补齐 PR #81/#83/W1B/W2A 并修复 `sEnable8BitGlobalStore` 丢失 `ACCESS_COHERENT | ACCESS_VOLATILE`、`maybe_log_fc_harvest` 缺失、`ir3_pipeline.cpp` 重复定义/空块与 `MTLForwardProgressUsage` 返回类型）。
  - `uefi-sheng-latest-upstream-20261219 @ a4486991a00e`（基线 `39e7a6ea`；清掉旧 8 GiB 缓存后以 `SHENG_RAM_GB=12` 重编，确认 `-DSHENG_12GB_MEMORY_MAP=1` = 445、`8GB` = 0）。
  - `ArmSmmu4K-latest-upstream-20261219 @ 1ed0093b003d`、`ShengUfs-latest-upstream-20261219 @ 6b58f0bb7da0`、`UniXNU-sm8550-common-latest-upstream-20261219 @ 507be685956d`。
- **5 项本地功能补回与修复**：
  1. USB-C DP（`dp=3` + `ShengDp*` + `QcomDwc3#3` + 合盖 / WindowServer selector 82 保护）与上游 `dpu-ubwc=2` 共存（`ShengDpu9Backend.cpp` 零改动；`ShengDp.cpp:939` 清除全部 3 位 HBB；`ShengExternalDisplay.cpp` `7beb755a` 内联兼容背景色检查；`kernel_args` = `949 B < 1000 B`）。
  2. `AppleKeyStoreState` 合并 `4be1a2f7` + `5b99277a`（ASan/UBSan + `-nostdinc++` freestanding PASS）。
  3. `BootWatchdogPolicy.c` `vmm-hide` 补回 `Weather,WeatherWidget`（`184/255 B`）并保留 `kernel_stack_pages=2`。
  4. 查明 `e4397da` 撤回 P1 DCVS 是因上游缺 `bright_save`/`burst_filter` 前置符号导致冲突未编过；干净重实现于 `2615fb4`，`gpuRestart()` 零 `gGpuHfiReady` 引用。
  5. 从 `patches/xnu-12377/series` 移除重复临时绕过 `sheng-tmp-dyld-initial-page-workaround.patch`（`#220`），确认 `xnu-patches.list`（199 项）保留根因修复 `cshash-timebase-fixup-revalidation.patch` 且无 `#220`。
- **主机测试与离线审计**：`199/199` XNU 补丁 0-fuzz、`test_text_fixup` `11/11`、`XnuPrelink` `71/71`、`SoftwareAES` `2/2`、`DarwinBoot` `7/7`、`ShengUfs` `5/5`+`6/6`、`uefi-sheng` `8/12/16 GiB` ASan+UBSan、`UniXNU-sheng` `19/19` Python + `3/3` C++、`NativeMetal` `cargo test` `131/131` + `pm4_a740_test` + `test_air_v6_unit` `64/64`（ON/OFF 双模式）+ `run_objc_tests.py`（no-AIR & with-AIR 全过）。离线审计：`NGPUADD2` `393/393` zlib / `332/332` `.nmir3`（Cache v12 / ABI v6）、`20/20` Mach-O 16K 签名 + TrustCache 命中、`protectionBits`（slot 367）`mov x0, #0; ret`、`data_volume_uuid` / `vroot` / ADT 芯片号与 `cd88dp7-16k` 一致、`diskutil verifyVolume /Volumes/UniXNUBuild` exit `0`。
- **构建与打包产物（`Not run on hardware`）**：
  - 构建输出：`/Volumes/UniXNUBuild/latest-upstream-sheng-macos27-dp-12g-20261219/sheng/macos-27.3-26C5035r/sheng_macos/`
  - 双系统更新包：`/Volumes/12873/sharkywoa_work/macos-27-stage-latest-upstream-dp-12g/`（`SHA256SUMS.txt` **17/17 OK**；`cd88dp7-16k` **16/16 OK**；`cd88dp6-16k` **16/16 OK**）
  - 关键 SHA-256：`fastboot/boot-12gb.img`（`70,262,784 B`）`2f2cf131...`、`payload.img`（`268,435,456 B`）`5d8883dd...`、`kernel.macho`（`146,833,408 B`）`b5144dcb...`、`kernel.macho.gpuaddon`（`15,073,944 B`）`e75c0800...`、`kernel.macho.trustcache`（`451,772 B`）`4d876f59...`、`1-Update-MacOS-Payloads-latest-upstream-dp-12g.bat`（strict CRLF，`GPU_SIZE=15073944`，`FW_SIZE=82524`）。
- **上机前注意**：如用 `fastboot/boot-12gb.img` 测新 12 GiB UEFI，按 Issue #185 须分别验证 `fastboot boot` 与冷启动（先查 `slot-retry-count:a > 4`，获当次同意后执行）；或先通过 Windows 11 管理员运行 `1-Update-MacOS-Payloads-latest-upstream-dp-12g.bat` 走现有 12 GiB 双系统引导。

### 0-upstream-sync-worktree-20261219. 上游跟踪与本地特性保留同步树已建立

- 根同步 worktree：`../macos_on_mipad6spro-upstream-sync`，分支 `codex/upstream-sync-20261219`，验证记录提交 `803e831`。
- revision matrix：[`docs/superpowers/plans/2026-12-19-upstream-sync-revision-matrix.md`](docs/superpowers/plans/2026-12-19-upstream-sync-revision-matrix.md)；多仓快照：[`manifest/upstream-sync-20261219.json`](manifest/upstream-sync-20261219.json)；range-diff 汇总：`reports/upstream-sync-20261219/range-diff-summary.md`。
- 已用只读远端校验并更新 tracking refs：`UniXNU @ 0f59c670`、`UniXNU-sheng @ 969ce47b`、`NativeMetal @ bb5a94e`、`uefi-sheng @ 39e7a6e`。没有执行 `pull`、`merge`、`rebase`、`reset` 或 `clean`。
- Wave 1A/1B/1C 已按依赖链在四个组件同步 worktree 中复核。等价上游 patch 只保留一次，未重复 cherry-pick。原始工作树的 dirty policy、dirty 子模块和未跟踪生成物未改动。
- 新同步树主机验证：Wave 1A SoftwareAES `2/2`、XnuPrelink `71/71`；Wave 1B NativeMetal C++/Rust `23/23 + 51/51`；Wave 1C CPUFreq/DCVS/I2C/WN8030/背光通过，Ath12kWifi `70c9b342` 上的 AWDL host 检查 `1686` 项通过。DarwinBoot parser 因缺少 `make-sheng-adt.py` 输入而阻塞。
- 硬件状态：`Not run on hardware`。外置构建盘未挂载，本轮没有重打 payload，也没有操作平板。
- 下一步：保持天气/GPU、显示/Wi-Fi、UEFI、SMMU/UFS 分轨。AWDL 主机门禁已通过，仍保持硬件 A/B 单独门控。只有主机门禁通过且获得用户当次同意后，才准备 cold boot / `fastboot boot` A/B。

### 0-latest-upstream-candidates-20261219. 最新主线替换候选已建立

- 六个独立候选 worktree 使用分支 `codex/latest-upstream-20261219`。最新上游基线是 `UniXNU e7b934c3`、`UniXNU-sheng be435395`、`NativeMetal 82c2454f`、`uefi-sheng 39e7a6ea`、`ArmSmmu4K caa70b0`、`ShengUfs 7d6a27c`。候选 HEAD 依次为 `54c926f4`、`9e0b65a5`、`e4e63ae9`、`33a29896`、`1ed0093b`、`e21c2bed`。
- ArmSmmu4K 和 ShengUfs 以 Wave 2B 完整依赖链 merge。UniXNU、UniXNU-sheng、NativeMetal、uefi-sheng 采用最新上游 base 加本地独有提交 selective replay，等价上游提交跳过，避免把未验证的整仓冲突压成一个 merge。
- UEFI 8/12/16 GiB、NativeMetal schema/Mesa/C++/Rust、ArmSmmu4K 四组 ASan/UBSan、ShengUfs descriptor/root-path/VerifiedTableCache 主机测试通过。ArmSmmu4K `test_live`/`test_context` 仍缺 source-oracle。硬件、fastboot、cold boot、payload 打包和 push 均未执行。
- 详细 SHA、worktree 路径、replay 映射和验证结果见同步树 `../macos_on_mipad6spro-upstream-sync` 的 `reports/upstream-sync-20261219/latest-upstream-integration.md`、`manifest/upstream-sync-20261219.json`。原始 dirty 工作树保持原样。

### 0-upstream-pr-batch-and-personal-sync-20261219. 2026-12-19 上游 PR 批次（8 Ready + 6 Draft + `LLM-Docs#13`）与全 22 仓个人 Fork `cd88dp6-16k` 同步完成

- **上游 PR 批次（全部零 AI 署名、无本地镜像名、全在独立 `*-pr-*` worktree 验证提交，主工作树零修改）**：
  - **Ready for Review（8 代码 PR + 1 文档 PR，均完成主机测试 + 实机验证）**：
    - [UniXNU/UniXNU#398](https://github.com/UniXNU/UniXNU/pull/398)（`a722990f`）：16 KiB `dyld`/`fsck_apfs` CS 重验补回 `ml_timebase_user_fixup` 根因修复（替代临时绕过 `UniXNU-sheng#220`；171 补丁 0-fuzz + `test_text_fixup.py` 11/11 PASS）。
    - [UniXNU/UniXNU#399](https://github.com/UniXNU/UniXNU/pull/399)（`fd2836f0`）：`/Library/Apple` 内核期物化 + `session-restorer` 触控板手势自愈 + `MusicBridge` 逐 `trun` `data_offset`（171 补丁 0-fuzz + 3/3 + 184/184+145/145 + 9/9 PASS）。
    - [UniXNU/AppleKeyStoreState#4](https://github.com/UniXNU/AppleKeyStoreState/pull/4)（`5b99277`）：`-6` `systemKeychain` 豁免 + selector `31` `aks_get_configuration` + OOL `structureOutputDescriptor` `prepare()`/`complete()`（`test_closed_boundary.py` ASan/UBSan PASS）。
    - [UniXNU/NativeMetal#81](https://github.com/UniXNU/NativeMetal/pull/81)（`7079ab9`）：>255B `MTLB` 函数名（CoreImage HDR DAG）+ Metal 3 间参缓冲布局/编码器（VFX/Weather）+ `gen < 8` FP16 FTZ `frcp`/`fdiv` 展宽（`air-to-nir-v116`）+ `amplification_id`/SSBO 空指针比较/`cmpxchg.weak` + A740 `FLUSH_PER_OVERLAP`（含 `sysmem_fast_chain_`）/Tier-2 空描述符槽 0/分段恢复 + `gpuHandle` 槽位与越界钳位 + 仅计算 `MTLHeap` 默认 `TILED_6_3`（`verify_schemas`、`pm4_a740_test` ASan/UBSan、Rust 工作区、实 Mesa `test_air_v6_unit` 5 项新用例零回归、实 Mesa + `MTLCompiler` ObjC++ 4 项新用例全过）。
    - [UniXNU/QcomDwc3#3](https://github.com/UniXNU/QcomDwc3/pull/3)（`3f90727`）：`PS5169` 与 QMP COM DP Alt-Mode 钩子 + 幂等切换 + XDCI HS 保活（`ucsi_host` ASan/UBSan PASS）。
    - [UniXNU/UniXNU-sheng#222](https://github.com/UniXNU/UniXNU-sheng/pull/222)（`f697173`，`porting-record` CI PASS）：原生 USB-C DisplayPort Alt-Mode & SM8550 DPU 9.0 外接屏（`dp=1|2|3`；208×2 + 196×2 + 16073+25 + 467 + 144 IOLog 全部 PASS）。
    - [UniXNU/UniXNU-sheng#224](https://github.com/UniXNU/UniXNU-sheng/pull/224)（`e8d501d`，`porting-record` CI PASS）：`Weather,WeatherWidget` `vmm-hide` + `AppPredictionClient` + `KeyStoreProbe` `-6` + 面板冷启唤醒与防抖加固 + PSCI 默认 `0x40000004` + `mem_bcm` 诊断 + GPU IFPC/非 IFPC GX MMIO/IRQ 防护（保持 `gpu-ifpc=0 gpu-acd=0` 时 `RBBM_SW_RESET_CMD` 可用；注：`0081106` `bright_save=3` 与 `17479df` 因耦合已排除的 `bright_save=2` 桌面降频态，暂不并入 Ready PR #224，完整保留于 `huanmeng/main`）。
    - [UniXNU/ShengUfs#21](https://github.com/UniXNU/ShengUfs/pull/21)（`9e9e055`）：16K `configureVerification()` `PAGE_SIZE` 对齐（10 项 C++ ASan/UBSan + 14/14 描述符校验 PASS）。
    - [UniXNU/LLM-Docs#13](https://github.com/UniXNU/LLM-Docs/pull/13)（`754bc53`）：中英双语同步记录上述全部 GPU/显示/16K PR、更新 `Adreno740#33` 关闭状态与新增负结果，并已回链至 `NativeMetal#81`、`GopFramebuffer#18`、`UniXNU-sheng#221/#222/#224`。
  - **Draft PRs（6 个，主机测试全过，`Not run on hardware` / 未做独立实机因果 A/B）**：
    - 合盖外屏算力保持与 `protectionBits() -> 0` 三仓联动：[UniXNU/GopFramebuffer#18](https://github.com/UniXNU/GopFramebuffer/pull/18)（`da567c5`）、[UniXNU/ArmCpu#14](https://github.com/UniXNU/ArmCpu/pull/14)（`42a98da`）、[UniXNU/UniXNU-sheng#221](https://github.com/UniXNU/UniXNU-sheng/pull/221)（`b662df8`，`porting-record` CI PASS）。
    - [UniXNU/UniXNU#400](https://github.com/UniXNU/UniXNU/pull/400)（`4a19761c`，`owner-vg-vfs=1`）与 [UniXNU/UniXNU-sheng#223](https://github.com/UniXNU/UniXNU-sheng/pull/223)（`ee39939`，`porting-record` CI PASS，`ShengFingerprint.prefPane` + `SFAuthorizationPluginView`）。
    - [UniXNU/NativeMetal#83](https://github.com/UniXNU/NativeMetal/pull/83)（`215d188`，基于 `upstream/main @ 82c2454`）：Weather/VFX 审计两项防御性加固（`2df79b9` Tier-2 bindless heap 主动绑定 + `MTLResourceID{0}` 回退 + `load_global` preamble 提升改为 `NM_AIR_PREAMBLE_GLOBAL_OPT=1` 显式开启；`5c460ad` `<16×16` depth mip 禁 LRZ + 原子 load/store `ACCESS_COHERENT|ACCESS_VOLATILE` + commit-time argbuf/transient CPU 同步；`verify_schemas`、`pm4_a740_test` ASan/UBSan、实 Mesa `test_air_v6_unit` `v36` 含真实 `VFX.framework` 零回归、ObjC++ `test_tier2_bindless_always_bound_and_safe_fallback` PASS；独立分支未单独上机，且说明了 `NM_AIR_PREAMBLE_GLOBAL_OPT` 默认值权衡，待确认是否同步追加至 `LLM-Docs#13`）。
  - **已关闭被替代 PR**：[UniXNU/Adreno740#33](https://github.com/UniXNU/Adreno740/pull/33) 已关闭（Method 21 已由上游合入的 `UniXNU/Adreno740#39` `29ae992` 覆盖）。
- **个人 Fork 保守同步（全 22 仓 `zus12873/*` 分支 `huanmeng/main` 锁定至实机稳定基线 `cd88dp6-16k`）**：
  - 经用户确认，对 12-10 后执行过上游 rebase 的 5 仓（`UniXNU`、`NativeMetal`、`DarwinBoot`、`GopFramebuffer`、`ShengUfs`）先备份旧快照至 `archive/huanmeng-20261210`，再以 `--force-with-lease` 更新 `huanmeng/main`；其余 17 仓均无冲突 fast-forward / 新建或已是最新。
  - 更新 `manifest/repos-sync.json`（补齐 `RamBlock`、`ArmSmmu4K`、`QcomDwc3` 至全 22 仓）、`README.md`、`README.zh-CN.md` 并推送工作区主仓 `zus12873/unixnu-huanmeng` `main`（推送前全量 diff 脱敏扫描 0 敏感信息泄漏）。

### 0-clamshell-stutter-and-sel82-fixes-20261219. 合盖主屏切换卡顿与 `WindowServer` selector `82` 受保护表面防崩双修复完成（`GopFramebuffer @ 77306f6`、`ArmCpu @ f83b564`、`UniXNU @ 515bde01`、`UniXNU-sheng-feat-usbc-dp @ fb566fb`；主机全绿，Not run on hardware）

- **平板 `cd88dp6-16k` 实机采样结果（On hardware）**：
  - 确认平板已运行 `cd88dp6-16k`（`gpu-build.json` `driver_rev=075856095fb2`、`kern.unixnu_fairplay_diag` `vmm_hide=...,Weather,WeatherWidget`）；DP 拔线实机未再触发重启；带反向 PD 供电 C2DP 线稳定工作且合盖可切主屏到外接显示器。
  - **合盖切换卡顿与外屏大量 underrun 100% 实机实锤**：
    - 合盖瞬间内屏 `NativeLegacyDisplay` 置位 `native_legacy_panel_off = 1`；但 `CpuFreqProbe` / `GpuPowerProbe` / `ArmCpu` / `ThermalProbe` / `ShengBattery` 均未检查外接 DP 屏是否仍在工作；
    - 实机 `kern.unixnu_cpufreq` 抓到合盖外屏态：`panel_off=1 panel_park=1 rec_mask=0x7`——**4 颗中核（`cpus 3-6`）+ 1 颗超大核（`cpu 7`）全部停泊（`busy_pm=0`、`499/595 MHz`），整套 macOS 桌面和 1440p144 外屏合成全压在 3 颗小核 A510（`cpu_busy_pm=1000,1000,1000`、系统负载 `13.04 / 12.28 / 14.29`）**；同时 `L3` 被锁死最低 `307 MHz`，`mem_bcm` DDR 带宽被钳制在 `tier=0`（`clamps=19801`，导致外屏 `kern.unixnu_dp_status` 出现 `ur=2878/2879`），`GpuPowerProbe` 同步把 GPU DCVS 压进 `panel_off` 禁 boost 模式；
    - 实机 `WindowServer` 窗口日志（`10:41:30..31` 合盖、`10:41:52..56` 开盖）实锤：`timed out batch 751d3`/`6dd4b`、`com.apple.menubaragent` `250ms` 同步超时、以及开盖切换期间 **22+ 个进程同时触发 `0.250s` `kCGSDisplayDidReconfigure2` 超时**（把开盖切屏拉长到 `3.54 s`）。
  - **天气核查**：实机日志确认本次 `cd88dp6-16k` 开机（`10:35` 起）尚未启动过 `Weather.app`（仅桌面 `WeatherWidget` 因 CoreLocation 无定位报 `noLocationData`，待用户实测 `Weather.app` 并反馈具体现象）。
- **修复 1：`WindowServer` selector `82`（`IOMobileFramebufferGetProtectionOptions`）受保护 `IOSurface` 防崩（主机全绿，Not run on hardware）**：
  - **查重（查过，没有）**：检查 `UniXNU` / `NativeMetal` git 历史与 `gh search prs --owner UniXNU "protection OR GetProtectionOptions OR AppleTV OR DolbyVision"`，上游尚无此修复。
  - **指令级实锤（反汇编 `26C5035r` `IOMobileGraphicsFamily`）**：`IOMobileFramebufferUserClient::s_get_protection_options`（selector `82` / `0x52`）→ `IOMobileFramebufferLegacy::get_protection_options(uint64_t *)`（slot `301`，div `0xd85a`）→ `get_protection_options_gated` → 唯一调用 **`IOMobileFramebuffer::protection_bits()`（macOS `26C5035r` slot `367` / iPadOS `24A446` slot `263`，div `0x3ede`）**，其基类实现为硬编码 `mov w0, #0x7; ret`。
  - **改动**：
    - `UniXNU/drivers/GopFramebuffer @ 77306f6`（`NativeLegacyDisplay.cpp`）：在 `NATIVE_LEGACY_PROTECTION_BITS` 守卫下覆写 `uint64_t protectionBits() override { return 0; }`（不影响未更新 JSON 的其它板仓）；
    - `UniXNU-sheng-feat-usbc-dp @ fb566fb`：`legacy-display-26C5035r.json`（slot `367`）与 `legacy-display-24A446.json`（slot `263`）注册 `protectionBits`（保持精确 ptrauth 签名 `0x3ede`），`build-gop-legacy-display-27.py` 导出 `#define NATIVE_LEGACY_PROTECTION_BITS 1`，`gen-board-abi.py` 加入 `LEGACY_PROTOTYPES`，`ShengExternalDisplay.cpp` 同步覆写 `uint64_t protectionBits() override { return 0; }`。
- **修复 2：合盖外屏态算力/带宽/GPU 保持在线（消除合盖切屏卡顿与外屏 underrun；主机全绿，Not run on hardware）**：
  - `ShengDpCore.h` 新增纯逻辑可测函数 `sheng_ext_display_active_word(connected, powered_on, blanked)` 与 `sheng_all_displays_off(internal_panel_off, ext_display_active)`；
  - `ShengExternalDisplay.cpp` 导出原子符号 `native_external_display_active`（仅在 `connected && poweredOn && !blanked` 时为 `1`；插拔、`stop`/`free`、`setPowerState(0/1)` 及真正空白帧 `native_legacy_blank_state` 均实时维护，保证双屏空闲息屏时仍正常回落 `0` 省电）；
  - `CpuFreqProbe.cpp`、`GpuPowerProbe.cpp`、`ThermalProbe.cpp`、`ShengBattery.cpp`（`UniXNU-sheng-feat-usbc-dp @ fb566fb`）及 `ArmCpu.cpp`（`ArmCpu @ f83b564`、`UniXNU @ 515bde01`）在判定整机屏灭节能前检查 `!native_external_display_active`；仅内屏硬件（`TouchProbe`/`KeyboardProbe`/`AppleARMBacklight`/`ShengDisplayStandby`）保持只看 `native_legacy_panel_off`。
- **主机验证（ASan/UBSan `-Wall -Wextra -Werror` 全部 PASS，Not run on hardware）**：
  - `GopFramebuffer`：`check-color-matrix.py`、`check-console-handoff.py`、`check-dpu-layers.py`（121）、`check-scaled-swap.py` 全部 PASS（注：`check-fence-wait.py` 为既有上游 E1 结构滞后，与本次无关）；
  - `ArmCpu`：`check-mmio-access.py`、`check-psci-idle-host.py`（263×2）、`check-sleep-host.py`（1053）全部 PASS；
  - `UniXNU-sheng-feat-usbc-dp`：`check-sheng-dp-host.py`（`cc` 220 + `c++` 220 + `protectionBits` `0x3ede` + clamshell wiring）、`check-cpufreq-snapshot-host.py`（全 29 组含新增 clamshell `panel_off=0 / rec_mask=0xff` 55 项检查）、`check-gpu-power-host.py`（470）、`check-gpu-dcvs-policy-host.py`、`check-battery-host.py`（16,073+25）、`check-display-standby-host.py`（538×2）、`check-log-formats.py`（157）、`check-sheng-sleep-host.py`（467+6）、`check-thermal-level-host.py`、`check-thermal-policy-host.py`、`py_compile` 及双 JSON 全部 211 槽位 ptrauth `discriminator` 校验全部 PASS。
- **下一步**：① 确认用户反馈的天气渲染具体现象（`cd88dp6-16k` 上是否已打开 `Weather.app` 验证 3D 云层，或有其他渲染异常）；② 用户接回外置盘 `/Volumes/12873` 后，基于 `UniXNU @ 515bde01` + `UniXNU-sheng-feat-usbc-dp @ fb566fb` + `NativeMetal` 构建并打包 **`cd88dp7-16k`**（仅需重编内核，用户态 `gpuaddon` 如无新 `NativeMetal` 改动可直接复用）。

### 0-appletv-diag-and-clamshell-live-20261219. 带供电 C2DP 与合盖切主屏实机通过（On hardware）；Apple TV 双根因诊断闭环与后续 TODO 落盘

- **带供电 C2DP 线 & 合盖主屏切换实机结果（On hardware）**：
  - 用户实测确认：**带反向 PD 供电的 C2DP 线已可稳定插上使用**（同时充电 + 外接 DP 出图不再崩溃），且**合盖后可按 MacBook 逻辑触发主显示器切换到外接屏**；
  - 唯一待优化体验：**合盖切换主显示器的过渡过程略显卡顿**（记入下方 TODO）。
- **Apple TV 播放问题 100% 实锤双根因（平板实机日志 + `.ips` 崩溃报告 + 系统框架反汇编 + 本机 `IOSurface` 实验）**：
  1. **剧集黑屏无法播放 — Apple SEP / FairPlay Streaming `-42966`（TODO，后续研究）**：
     - 现场 `TV[1355]` 日志实锤 `AVContentKeySession` / `FigContentKeyBoss` 正常取得证书，但调用 Apple 进程内 FPS（`com.apple.han` `SU5w9IgPxSEXTjNDt9IiuqxEKWM`）生成 SPC 时返回 **`-42966`**（`AVFoundationErrorDomain Code=-11800`，`errorEvent: fpsKeyFetch`）；内核侧 `kern.unixnu_fp_calls` 14 次调用全部返回 `rc=0x0`。
     - 与此前 Apple Music 遇到的缺 Apple SEP 硬件 FairPlay 限制一致（`iokit-fairplay-uc-call-report.patch`）；Apple Music 依靠专用 `MusicBridge` + `unixnu-corefp-helper` 进程内音频软解绕过，而 **`TV.app` 尚无 FairPlay 视频流软解桥接**。
  2. **外接显示屏播放时触发 `WindowServer` 崩溃 — 受保护 `IOSurface` 无 CPU 基址（TODO，修法已明确）**：
     - 现场 `WindowServer-2026-12-18-083357.ips` 为 `ws_main_thread` `EXC_CRASH / SIGABRT`：`__assert_rtn` ← `SkyLight WSCompositeDestinationCreateWithMetalTexture` ← `SLCADisplay::render_update`。
     - 崩前 16 ms 日志 + `IOMobileFramebuffer`/`QuartzCore`/`SkyLight` 反汇编 + 本机 macOS `IOSurface` 实测闭环：播 `TVPVideoRangeDolbyVision` 且双屏触发 `ExternalProtectionStatusChanged` 时，`QuartzCore` 调用 `IOMobileFramebufferGetProtectionOptions`（selector `0x52` / `82`），内核基类对内屏返回 `1`（`Updating protection status to 1`）；`WindowServer` 据此为 `3048×2032` `BGRA8Unorm` 合成帧缓冲加上 `IOSurfaceProtectionOptions = 1`；XNU 禁止受保护 `IOSurface` 的用户态 CPU 映射（本机实测 `lockRc=0x0 base=0x0`），`NativeAdrenoMetalV2.mm:38734` 判 `!surfBase` 报 `iosurface_empty_geom` 返回 `nil`，导致 `SkyLight` 断言 `SIGABRT`。
     - **待实施修法**：先核查上游，再确认 `IOMobileFramebufferLegacy` selector `82`（`get_protection_options`）虚表位，在 `NativeLegacyDisplay` 与 `ShengExternalDisplay` 如实返回 `0`（无 Apple DCP 硬件内容保护）。
- **外部参考仓库调研备忘（`zus12873/nx789j-hakios-ios26`）**：
  - 其 `MiniIOMobileFramebuffer.cpp` 将 selector `82`（`kFBMethodGetProtectionOptions`）清零返回 `0`，侧面印证上述防崩方案；其 FairPlay 方案面向 App Store `.ipa` `apple_protect_pager` 而非 FPS 视频流。
  - 后续可借鉴项（已对照剔除 `UniXNU` 已有项）：① ARM64 `FEAT_SSBS2` / `Range TLBI`（`+tlb-rmi`）/ `16-bit ASID` 内核补丁；② `QcomIris` 硬件视频编码（当前 `VtHost.cpp` 中 `VtEncoder = false`）；③ 免 SEP 的 iCloud/AuthKit/独立 APNs 用户态隔离方法论；④ `redwood_metal_primer` 进程外隔离着色器预热与发布前 `--sweep` 回归门禁。
- **后续 TODO 队列**：
  - [ ] **WindowServer 受保护 `IOSurface` 防崩修复**：`NativeLegacyDisplay` / `ShengExternalDisplay` 覆写 `IOMobileFramebufferGetProtectionOptions`（selector `82`）返回 `0`。
  - [ ] **外接屏合盖主屏切换卡顿优化**：实机采样合盖切换窗口期的 `WindowServer` / `ShengDisplayStandby` / `ShengExternalDisplay` 耗时并平滑过渡。
  - [ ] **Apple TV+ Apple SEP / FairPlay Streaming（`-42966`）研究**：探索无 Apple SEP 硬件下的 FPS 视频流解密可行性。
  - [ ] **USB Host 外设枚举修复（`@`）**：`usb-host0` 供电属性、SM8550 DWC3 Host `GFLADJ`/`GUCTL` quirks 与 EP0 `0xe00002ed`。

### 0-cd88dp6-weather-vfx-and-dp-unplug-fixes-20261219. **`cd88dp6-16k`** 16K 镜像构建、全量离线二进制审计与外置盘打包完成（DP 拔线防重启 `UniXNU-sheng-feat-usbc-dp @ cb63ff8` + 天气 3D 背景云层 VFX 渲染 `NativeMetal @ 0758560` & `UniXNU-sheng-feat-usbc-dp @ 367aba2`；全部 PASS，Not run on hardware；`/Volumes/UniXNUBuild` 已 `diskutil verifyVolume` 退出码 `0` 并与 OS 映像全部干净卸载）

- **`cd88dp5-16k` 实机验收结果（On hardware）**：
  - 开机直达桌面、`2560×1440@60Hz` 与 `2560×1440@144Hz` 外接扩展屏均正常满屏显示；
  - 实测暴露两项遗留缺陷：① **拔掉 DP 线瞬间黑屏并硬重启回 UEFI 引导菜单**；② **天气 App 仍仅有平涂天空渐变，3D 动态云层/粒子背景完全缺失**。
- **修复 1：DP 拔线瞬间黑屏/硬重启（`UniXNU-sheng-feat-usbc-dp @ cb63ff8`，主机全绿，Not run on hardware）**：
  - **根因**：`ShengDp.cpp` 在拔线 / HPD 跌落（`dpStopHardwareLocked()`）及 `dpApplyClockStateLocked()` 切离时钟时，未在复位 QMP DP PHY PLL 前先关停 DISP_CC `DP_LINK_CLK` / `DP_PIXEL_CLK` 并静默停住 `INTF_0` 扫描，导致外设时钟依赖的 PHY PLL 被拉停瞬间互连总线挂死重启。
  - **修复与验证**：在 `UniXNU-sheng-feat-usbc-dp @ cb63ff8` 补齐拔线/HPD 跌落先静默 `dpDpuStopLocked()` + 关停 link/pixel 时钟后再复位 PHY PLL 的顺序，并通过 `check-sheng-dp-host.py`（`cc` 208 + `c++` 208 + wiring）、`check-display-standby-host.py`（538×2）、`check-log-formats.py`（157）及 `-Wall -Wextra -Werror` arm64e 语法检查（全部 PASS，Not run on hardware）。
- **修复 2：天气 App 3D 动态背景云层/粒子完全缺失（`NativeMetal @ 0758560` + `UniXNU-sheng-feat-usbc-dp @ 367aba2`；原型已在平板 Adreno 740 实证出云，最终合包镜像 Not run on hardware）**：
  - **实机隔离复现与排除**：搭建离线可复现探针加载真实 `VFX.framework` + `WeatherUI` `WeatherV136_Default_Background.vfx` + `Altostratus_SingleL_000..005_{POS,NEG}.ktx`：同场景 Apple M5 输出立体白云（`horizStdDev=35.13~36.91`），平板 Adreno 740 输出全平蓝天渐变（`horizStdDev=1.71`）；逐项实机实测排除 `MTLTextureType1DArray`、ASTC 4×4/6×6、全部 10 项运行时安全开关及 6 组编译器优化开关，并经片元替换二分实证 `particle_quad_vert` 覆盖 94.4% 画面、而真实 `particle_quad_frag` 对 100% 像素执行了 `discard_fragment()`。
  - **两层连锁根因 100% 实锤（平板 Adreno 740 与 Apple M5 双平台互证）**：
    1. **`kern.hv_vmm_present == 1` 令 `VFX.framework` 跳过参数缓冲编码**：反汇编 `VFX.framework` 初始化函数实证其读取 `sysctlbyname("kern.hv_vmm_present")`，当值为 `1` 时直接跳过 `[MTLDevice newArgumentEncoderWithBufferBinding:]`（`FB[0]`/`FB[2]` 云纹理句柄全为 `0`，采样返回全透明触发 `discard_fragment()`）；在**本机 Apple M5 原生 macOS 上将 `kern.hv_vmm_present` 强制置为 `1` 时，连 Apple M5 自身都退化出逐像素一致的平涂蓝天（`meanRGB=(51.9, 119.0, 185.5)`、`horizStdDev=1.71`）**！
    2. **`NativeAdrenoMetalV2` 缺失 Metal 3 间参缓冲布局/编码器 SPI**：在平板上仅将 `kern.hv_vmm_present` 改为 `0` 后，`VFX` 立刻调用 `[device newArgumentEncoderWithBufferBinding:]`，因 `NMV2MetalDevice` 将 `newIndirectArgumentBufferLayoutWithStructType:` 桩返回 `nil` 且完全未实现 `newIndirectArgumentEncoderWithLayout:`、`newArgumentEncoderWithLayout:`、`newArgumentEncoderWithBufferBinding:` 与 `NMV2StructType.isIndirectArgumentBuffer`，立即抛出 `NSInvalidArgumentException`（`unrecognized selector`）。
  - **平板 Adreno 740 实机原型实证（On hardware）**：同时注入 `kern.hv_vmm_present=0` 与间参编码器原型后，平板 Adreno 740 立即渲染出完整多层立体白云与卷云条纹（`encCreated=98`、`meanRGB=(118.2, 151.5, 198.3)`、**`horizStdDev` 由 `1.71` 跃升至 `32.91`**，画质与 Apple M5 `35.13` 一致），且全发射器压测（云/雨/雪/雷电/太阳/星空/丝带粒子同时开启 10 帧：`encCreated=243`、`constCalled=520`）零崩溃零挂死。
  - **查重（查过，没有）**：`git -C NativeMetal fetch --all --prune` 核查 `UniXNU/NativeMetal` `upstream/main @ 91d38c1`、`UniXNU/LLM-Docs` `upstream/main @ 90f1a31` 及 `gh search prs --owner UniXNU "Weather OR VFX OR particle"`，均无此修复。
  - **正式提交与主机验证（零 AI 署名、未 push，Not run on hardware）**：
    - **`NativeMetal @ 0758560`**（`objc/NativeAdrenoMetalV2/NativeAdrenoMetalV2.mm` + `tests/nmv2_objc_runtime_test.mm`）：实现 `NMV2IndirectArgumentBufferLayout`（含 `setStructType:withDevice:`、`bufferLayoutMatchesFrontEndLayout`、`constantOffsetAtIndex:`、`bufferLayoutForResourceAtIndex:` 及全部缓冲/资源读取 SPI）、`NMV2StructType` 的 `isIndirectArgumentBuffer`/`setIsIndirectArgumentBuffer:`、任意 `MTLStructType`（支持 `NMV2StructType` 与 Apple `MTLStructTypeInternal`、嵌套结构体/数组/嵌套间参指针/尾置 `packed_float3`）到 `NMV2ArgBufTable` 的展平构建器、`NMV2MetalDevice` 的 `newArgumentEncoderWithBufferBinding:` / `newIndirectArgumentBufferLayoutWithStructType:` / `newIndirectArgumentEncoderWithLayout:` / `newArgumentEncoderWithLayout:` 以及 `NMV2ArgumentEncoder` 的 `setDepthStencilState(s)`。
      - 主机验证：`CARGO_TARGET_DIR=$PWD/NativeMetal/target python3 NativeMetal/tools/run_objc_tests.py`（`-Wall -Wextra -Werror`，含新增 `test_argument_encoder_from_buffer_binding_and_layout`）：**`ALL NMV2 OBJC++ HOST RUNTIME TESTS PASSED`**。
    - **`UniXNU-sheng-feat-usbc-dp @ 367aba2`**（`package/BootWatchdogPolicy.c` + `scripts/check-vmm-hide-policy-host.py`）：将 `Weather,WeatherWidget` 加入 macOS `PE_builtin_boot_args` 的 `vmm-hide=` 白名单（总长 `184 / 255` 字节）。
      - 主机验证：`check-vmm-hide-policy-host.py`（16 名 `184/255 B` + UniXNU 内核匹配器 ASan/UBSan）、`check-fairplay-diag-export-host.py`、`check-gpu-power-host.py`（470）、`check-boot-watchdog-policy.py`、`check-sheng-dp-host.py`（208×2 + wiring）：**全部 PASS**。
- **`cd88dp6-16k` 全量离线二进制审计（全部 PASS，Not run on hardware）**：
  - **合并基线源码**：`UniXNU @ 716bf7aa`（含 `AppleKeyStoreState @ c4f2f65`）+ `UniXNU-sheng-feat-usbc-dp @ 367aba2`（含 `cb63ff8` DP 拔线修复 + `367aba2` Weather `vmm-hide` + `dce295b` + `QcomDwc3 @ 4d36e0d` + `ShengUfs @ 05f05fd`）+ **`NativeMetal @ 0758560`**。
  - **16K 内核 `kernel.macho`**：预链接 SHA-256 `9e7894180a63...`（已只读备份 `kernel.macho.cd88dp6-16k-9e789418`），payload 封装 SHA-256 `8fe16fce85f4...`；`check-kernel-archive-flags.py` OK、段余量 **`__TEXT +2,768 B` / `__DATA +18,088 B`**；实证 `vmm-hide=...ControlCenter,wifip2pd,Weather,WeatherWidget`、`tree/kits/sheng/{ShengDp.cpp,BootWatchdogPolicy.c}` 与源码逐字节一致、`NativeKeyStoreEvents.late.o` `writeOutput()` 含 `getLength(+0x1f0)`/`prepare(+0x218)`/`writeBytes(+0x210)`/`complete(+0x220)`、`GpuPowerProbe.o` `gpuRestart` 含 `0` 处 `gGpuHfiReady` 引用、`ExternalDisplay: 31 owned, __ZTV20ShengExternalDisplay matches all 483 original diversities`、含 `_pmap_pt_attr_16k_kern` / `page=%uK tcr=` / `ur=%u` / `sleep quiesced` / `idle sink dpcd=1` 且无 `cs-lazy=1`。
  - **用户态 `NGPUADD2` 与 TrustCache**：
    - `kernel.macho.gpuaddon`（**`38,502,880 B`**，449 项，SHA-256 `5cfbd4fe677f...`）+ `kernel.macho.trustcache`（`451,844 B`，4 模块 `18,819` 唯一哈希，SHA-256 `cf1660664798...`）：**23/23 Mach-O 全部 `codesign --verify --strict` 通过、23/23 `Page size=16384`、23/23 CDHash 命中 TrustCache（`missing_tc=0`）、6/6 CoreFP `.so` 完整打包**；
    - **`NativeAdrenoMetal`（`15,464,560 B`）**：`bundle-receipt.json` 实证 `driver_rev=075856095fb2`、新 **`CDHash=9402f1635d552ecac23ed07bf788b942357232c3`**（命中 TrustCache Module 4）、含 `NMV2IndirectArgumentBufferLayout` / `newArgumentEncoderWithBufferBinding:` / `newIndirectArgumentEncoderWithLayout:` / `newArgumentEncoderWithLayout:` / `isIndirectArgumentBuffer` / `setDepthStencilState:atIndex:` / `air-to-nir-v118-` / `-nof16div` / `t2clamp`、`objc_sync=0`、`msgsend_stubs=0`、`personality=0`、`air_cache_entries=332`。
  - **ADT 与 Data 种子**：`kernel.macho.adt`（`18,620 B`，SHA-256 `00cf5c5ad92c...`）12 GiB 内存区（`0x240000000`/`0x8c0000000`/`0xd0000000`）实证通过；`scratch-data.img`（`21,508,256 B`，SHA-256 `39f9ad3f8a35...`）保持 Data UUID `9862D68A-DD4D-4E4D-B046-8CDF1A344830` 不变。
- **外置盘双系统更新包与磁盘清理**：
  - `/Volumes/12873/sharkywoa_work/macos-27-stage-cd88dp6-16k/`（`SHA256SUMS.txt` **16/16 OK**，含更新好 `GPU_SIZE=38502880` 校验的 `1-Update-MacOS-Payloads-cd88dp6-16k.bat` 与 `2..6` 辅助脚本；原有 `cd88dp5-16k` 16/16 OK 完整保留未改）；
  - `state.json` 已恢复指向 `UniXNU-sheng`，`UniXNU-sheng-feat-usbc-dp` 9 份本地根卷策略已 `git checkout --` 恢复；OS 映像与 `UniXNU-build.sparsebundle` 均已干净卸载，`/Volumes/UniXNUBuild` `diskutil verifyVolume` 退出码 `0`。
- **下一步**：① 用户安全推出 `/Volumes/12873`，在 Windows 11 管理员运行 `1-Update-MacOS-Payloads-cd88dp6-16k.bat` 后重启进 macOS 27.3；② 上机验收 **DP 拔线不再黑屏重启** + **天气 App 及桌面天气小组件完整 3D 动态云层/粒子背景**；③ 若用户后续授权向 `UniXNU/NativeMetal` 提 PR，同步向 `UniXNU/LLM-Docs` 提文档 PR。

### 0-cd88dp5-16k-build-and-stage-20261218. **`cd88dp5-16k`** 16K 镜像构建、全量离线二进制审计与外置盘打包完成（全部 PASS，Not run on hardware；`/Volumes/UniXNUBuild` 已 `diskutil verifyVolume` 退出码 `0` 并与 OS 映像全部干净卸载）

- **合并基线源码**：
  - `UniXNU @ 716bf7aa`（原生 16K + `fsck` CS 重校验修复 + **`AppleKeyStoreState @ c4f2f65`** selector `31` OOL `IOMemoryDescriptor` `prepare()`/`complete()` 修复，彻底消除 `cd88dp4-16k` 开机黑屏 panic 与系统设置锁定屏幕空白页）；
  - `UniXNU-sheng-feat-usbc-dp @ dce295b`（`QcomDwc3 @ 4d36e0d` + `ShengUfs @ 05f05fd`：5 项 DP/睡眠/PD 实机修复，含精确 Linux Q32.32 TU 去竖带、双 LM 满屏 1440p120/144Hz、未通电 C2DP 线门控、PD 反向充电与 DP 共存、插屏深睡唤醒恢复）；
  - **`NativeMetal @ 7b9b83a`**（`air-to-nir-v118` 天气雨滴 FP16 FTZ 展宽 + **`NmAirFunctionDesc` 动态串池解除 255 字节函数名截断**，修复相册全屏查看实况/HDR 照片加载完毕变全黑）。
- **全量离线二进制审计（全部 PASS，Not run on hardware）**：
  - **16K 内核 `kernel.macho`**：预链接 SHA-256 `55fc913ba8b8...`（已只读备份 `kernel.macho.cd88dp5-16k-55fc913b`），payload 封装 SHA-256 `624ff6b325e9...`；`NativeKeyStoreEvents.late.o` 指令级反汇编实证 `writeOutput()` 顺序调用 `getLength()`（`+0x1f0`）→ `prepare(0)`（`+0x218`）→ `writeBytes(0, data, n)`（`+0x210`）→ `complete(0)`（`+0x220`）；符号与对象实证含 `_native_aks_encode_config`、`_pmap_pt_attr_16k_kern`、`_sheng_dp_is_active` / `_sheng_dp_sleep_quiesce` / `_sheng_dp_sleep_wake` / `_sheng_ext_underrun_count`、`ExternalDisplay: 31 owned, __ZTV20ShengExternalDisplay matches all 483 original diversities`、`ShengExternalDisplay.o` 引用 `native_legacy_ioav_color` / `sheng_display_standby_wait_awake` / `sheng_system_sleeping`、`GpuPowerProbe.o` `gpuRestart` 含 `0` 处 `gGpuHfiReady` 引用、`kernel.macho` 含 `page=%uK tcr=` / `ur=%u` / `sleep quiesced` / `idle sink dpcd=1` 且无 `cs-lazy=1`。
  - **用户态 `NGPUADD2` 与 TrustCache（含重新编译的 `NativeMetal @ 7b9b83a` 与 CoreFP）**：
    - `kernel.macho.gpuaddon`（`38,499,352 B`，**449 项**，SHA-256 `111fddbbb7ec...`）+ `kernel.macho.trustcache`（`451,844 B`，4 模块 `18,819` 唯一哈希，SHA-256 `571d1af1ca61...`）：**23/23 Mach-O 全部 `codesign --verify --strict` 通过、23/23 `Page size=16384`、23/23 CDHash 命中 TrustCache（`missing_tc=0`）、6/6 CoreFP `.so` 完整打包**（首次重编 payload 漏传 `UNIXNU_COREFP_LOCAL_DIR` 被离线审计拦截后立即补齐重编）；
    - **`NativeAdrenoMetal`（`15,447,008 B`）**：`bundle-receipt.json` 实证 `driver_rev=7b9b83a6d483`、新 **`CDHash=35ab319fa7d5be1b626ed48e40cde48c9cf959db`**（与 TrustCache 模块 4 精确匹配）、含 `air-to-nir-v118-` / `-nof16div` / `t2clamp`、`objc_sync_imports=0`、`objc_msgsend_stubs=0`、`cxx_objc_personality_imports=0`、`air_cache_entries=332`。
  - **ADT 与 Data 种子**：`kernel.macho.adt`（`18,620 B`，SHA-256 `253a475d802e...`）12 GiB 内存区实证通过；`scratch-data.img`（`21,508,256 B`，SHA-256 `39f9ad3f8a35...`）保持 Data UUID `9862D68A-DD4D-4E4D-B046-8CDF1A344830` 不变。
- **外置盘双系统更新包与磁盘清理**：
  - `/Volumes/12873/sharkywoa_work/macos-27-stage-cd88dp5-16k/`（`SHA256SUMS.txt` **16/16 OK**，含更新好 `GPU_SIZE=38499352` 校验的 `1-Update-MacOS-Payloads-cd88dp5-16k.bat` 与 `2..6` 辅助脚本；原有 `cd88dp3-16k` 16/16 OK 完整保留未改）；
  - `state.json` 已恢复指向 `UniXNU-sheng`，`UniXNU-sheng-feat-usbc-dp` 9 份本地根卷策略已 `git checkout --` 恢复；OS 映像与 `UniXNU-build.sparsebundle` 均已干净卸载，`/Volumes/UniXNUBuild` `diskutil verifyVolume` 退出码 `0`。
- **下一步**：① 用户安全推出 `/Volumes/12873`，在 Windows 11 管理员运行 `1-Update-MacOS-Payloads-cd88dp5-16k.bat` 后重启进 macOS 27.3；② 上机逐项验收：开机直达桌面（验证 `cd88dp4-16k` 黑屏回归彻底消除）、系统设置→锁定屏幕页、相册全屏查看实况/HDR 照片（加载完毕不再变黑）、DP 1440p60 去竖带 + 1440p120/144 满屏 + 未通电 C2DP 线不误触 + 反向 PD 充电共存 + 插屏深睡唤醒恢复、以及顺手拉 `sysctl -b kern.unixnu_prev_log` 查看上一轮冷/热重启 ADSP 无声原因。

### 0-photos-hdr-dag-long-name-fix-20261218. 相册全屏查看实况/HDR 照片加载完毕变全黑根因 100% 闭环修复（`NativeMetal @ 7b9b83a`；主机全绿含真实 Apple CoreImage HDR DAG -> A740 IR3，待合入 `cd88dp5-16k`，Not run on hardware）

- **实机日志定位与本机逐字节复现**：
  - 平板 `cd88dp3-16k`（`NativeMetal @ 01c7cea`）上 3 次独立启动 `Photos`（`PID 771`/`1013`/`1046`）均在全分辨率 HEIC + `HDRGainMap` 加载完毕（`NUHDRApplyGainMapFilter`、`HDRGainMapVersion = 65536`）的瞬间报出唯一一条图形错误，随后照片画布整块变黑（左上角 `LIVE` 徽标与光标仍清晰）：
    - `[com.apple.coreimage:compile] Metal function creation/specialization failed: (null)`
    - 紧随其后的 `DAGS { ... }` 融合内核名长达 **365 字节**（`ci_affine_clampRect_..._headroomToneMap_..._hdr_volume_clip`），且 `org.unixnu.nativemetal` 无任何 `MTLCompiler stitch (req 14) failed` 错误。
  - **100% 根因实锤**：`MTLCompiler` 请求 14 已成功产出含完整 365 字节 `NAME` 标签的拼接 `MTLB`，`NativeMetal/cpp/air-to-nir/src/mtlb_parser.cpp` 也完整解析到了 `std::string fn.name`；但 `air_to_nir_cabi.h:442` 的 `NmAirFunctionDesc` 使用定长 `char name[256]`，`air_to_nir_cabi.cpp:685` 的 `std::snprintf(arr[i].name, 256, ...)` 将函数名静默截断为 **255 字节**。`NMV2Library` 用截断后的 255 字节名建索引后，CoreImage 以完整 365 字节名调用无 `NSError**` 的 `-[NMV2Library newFunctionWithName:]` 返回 `nil`，导致 CoreImage 打印 `(null)` 错误并把全分辨率输出表面留成全黑。
  - 本机 macOS 27.2.1 用真实 `CoreImage` + `CIToneMapHeadroom` 实测模拟 `>255` 字节返回 `nil`：复现出**逐字节一致**的 `Metal function creation/specialization failed: (null)` 日志，且渲染像素由 `(255,255,255,255)` 直接变为 `(0,0,0,0)` 全黑。
  - **查重（查过，没有）**：`git -C NativeMetal fetch --all --prune` 核查 `UniXNU/NativeMetal` `upstream/main @ 91d38c1`（含 PR #78 `c4bb57a`/`0f69533` 仍为 `char name[256]`）、`gh search prs --owner UniXNU`（`"CoreImage"`/`"stitch"`/`"Photos"`）及 `UniXNU/LLM-Docs` `upstream/main @ 90f1a31`，均无此修复。
- **修复与主机验证（`NativeMetal @ 7b9b83a`，零 AI 署名、未 push，Not run on hardware）**：
  - `cpp/air-to-nir/include/air_to_nir/air_to_nir_cabi.h` 与 `cpp/air-to-nir/src/air_to_nir_cabi.cpp`：将 `NmAirFunctionDesc.name[256]` 改为 `const char *name`，在 `nm_air_metallib_list_functions()` 中按溢出安全校验一次性分配「结构体数组 + 尾部 UTF-8 串池」连续内存，`nm_air_metallib_free_functions()` 维持单次 `free()` 零泄漏，彻底消除 255 字节上限且不改动 `NM_AIR_CABI_VERSION`（不失效现有 `.nmir3` 缓存）。
  - `objc/NativeAdrenoMetalV2/NativeAdrenoMetalV2.mm` 与 `cpp/air-to-nir/tools/nm_air_precompile.cpp`：对 `funcs[i].name` 增加空指针/空串守卫，并将 `nm_v2_wrap_air_bitcode_as_mtlb()` 的函数名上限放宽至 `MTLB` `uint16_t` 标签上限（`65535` 字节）。
  - **新增回归测试与全套主机验证（全部 PASS，Not run on hardware）**：
    - `C11` 头文件检查（`air_to_nir_cabi.h` / `air_cache_cabi.h`）：**PASS**；
    - 零 Mesa `air_to_nir_cabi.cpp` + `nm_air_precompile.cpp`（`-Wall -Wextra -Werror`）：**PASS**；
    - ASan/UBSan `test_air_v6_unit`（含新增 `v119` 365B/1024B 长函数名 `nm_air_metallib_list_functions` + `nm_air_cache_compute_key` 验证）：**PASS (`failures=0`)**；
    - `run_objc_tests.py --mesa-src UniXNU/.cache/mesa-work --mesa-build UniXNU/build/mesa-compiler-host`（含新增 `test_stitched_long_function_name_and_coreimage_hdr_dag`：真实 `MTLCompiler` 请求 14 拼接 365 字节核 + **真实 Apple `CoreImage` `CIContext` 直接挂载 `NativeAdrenoMetalDevice` 拼接 324 字节 `CIToneMapHeadroom` HDR DAG 并编译至 A740 IR3 调度成功**）：**ALL NMV2 OBJC++ HOST RUNTIME TESTS PASSED**；
    - `run_objc_tests.py`（无 AIR 编译器 `-DNM_V2_NO_AIR_COMPILER=1`）：**ALL NMV2 OBJC++ HOST RUNTIME TESTS PASSED**。
- **下一步**：① 用户重新接回外置盘 `/Volumes/12873` 后，将本修复（`NativeMetal @ 7b9b83a`）与 `cd88dp4-16k` 黑屏修复（`UniXNU @ 716bf7aa` / `AppleKeyStoreState @ c4f2f65`）+ `UniXNU-sheng-feat-usbc-dp @ dce295b` 一并构建、离线审计并打包 **`cd88dp5-16k`**（本次需同步重编 `NativeMetal` `runtime` + `payload` / `trustcache`）；② 上机验收通过后，若用户授权向 `UniXNU/NativeMetal` 提 PR，务必同步向 `UniXNU/LLM-Docs` 提文档 PR。

### 0-cd88dp4-boot-blackscreen-and-adsp-diag-20261218. `cd88dp4-16k` 开机黑屏根因 100% 闭环修复（`AppleKeyStoreState c4f2f65`、`UniXNU 716bf7aa`；主机全绿，待插盘构建 `cd88dp5-16k`，Not run on hardware）与 `cd88dp3-16k` 无声诊断

- **`cd88dp4-16k` 开机苹果标后黑屏（背光亮、无按键响应、不回 UEFI 菜单）100% 根因闭环**：
  - **实机日志与构建比对**：回滚 `cd88dp3-16k` 后拉取 `cd88dp4-16k` 残存 BootLog（`untagged-10bee17e`：`slots_written=7`、`uptime_s=12`、`state=2`）与构建日志比对确认：① 全部用户态 payload（`gpuaddon`/`trustcache`/`vroot`/`scratch-data.img`/`hardware.dtb`）与正常启动的 `cd88dp3-16k` 逐字节一致，仅 `kernel.macho` 含 2 笔新增改动（`AppleKeyStoreState 546fabc` 与 `UniXNU-sheng-feat-usbc-dp dce295b` + `QcomDwc3 4d36e0d`）；② 空 USB-C 口启动路径中 7 个 DP/睡眠/USB 改动文件均不触发新硬件路径，唯独 `NativeKeyStoreEvents.cpp` selector `31`（`aks_get_configuration`）会在每次开机被调用 4 次（`cd88dp3-16k` 实测 `kern.unixnu_aks_diag`：`31:4:0xe00002c7`）；③ BootLog 在 `19.62s` `WindowServer[174]` 接管 DPU 切黑（`sfi=9`）、`26.4s` `GpuPowerProbe` 走到 `stage 97 rows 42` 后于 `#slot 6`（`26.7s`）骤停，`00000000000000c9..cb.tracev3` 3 次启动全为 0 B。
  - **指令级与 XNU 源码级实锤**：
    - 反汇编 Apple `AppleKeyStore.framework` 的 `aks_get_configuration`（`+0x58: mov w19, #0x8000`、`+0x88: mov w1, #0x1f`）：selector `31` 传入 **`0x8000`（32 KiB > 4096 B in-band 上限）** 输出缓冲；而此前已实现的 selector `17`/`35`（`aks_get_device_state` / `aks_get_extended_device_state`）均传 `0x1000`（4096 B）走 `args->structureOutput`，导致 `NativeKeyStoreEvents.cpp` 的 `args->structureOutputDescriptor` 分支此前从未在实机执行过。
    - 核查上游 XNU 源码 `iokit/Kernel/IOUserClient.cpp:5201`：`is_io_connect_method` 通过 `IOMemoryDescriptor::withAddressRange(ool_output, *ool_output_size, kIODirectionIn, current_task())` 创建 `outputMD` 后**不调用 `prepare()`**（`_wireCount == 0`）。
    - `NativeKeyStoreEvents.cpp:192` 的 `writeOutput()` 直接调用 `args->structureOutputDescriptor->writeBytes(0, data, n)` 而漏掉 `prepare()`/`complete()`（对比 `QcomBaseband/baseband/coachz_baseband.cpp:780` 与 `ShengEthernet.cpp:402` 均有 `prepare()`/`complete()`）；XNU `iokit/Kernel/IOMemoryDescriptor.cpp:2705 -> :3476 -> :3315` 在 `IOGeneralMemoryDescriptor::dmaCommandOperation` 立即触发 **`if (!_wireCount) panic("IOGMD: not wired for the IODMACommand");`**！
    - 因 `WindowServer` 已把 DPU 切离 GOP 帧缓冲且 `boot-args` 带 `uefi-watchdog=0`，`xnu-panic-screen.c` 写旧 GOP 后关中断 `wfe` 停核，表现即「苹果标后黑屏、背光亮着、不回引导菜单」。
    - 同时反汇编核对 `aks_get_configuration` 15 项 DER 键表（`gp`/`bd`/`mua`/`epp`/`etp`/`cf`/`uuuid`/`guuid` 等）及本机实机 `MKBGetDeviceConfigurations(NULL)` / `MKBDeviceGetGracePeriod(NULL)`，确认 `native_aks_encode_config()` 的 127 B DER SET 键名、标签类型与默认值 100% 对齐真机 macOS。
- **修复与主机验证（零 AI 署名、未 push，Not run on hardware）**：
  - **`UniXNU/drivers/AppleKeyStoreState @ c4f2f65`**（`UniXNU @ 716bf7aa` 同步子模块指针）：在 `writeOutput()` 对 `args->structureOutputDescriptor` 补齐 `prepare()` → 校验 `writeBytes(0, data, n) == n` → 无论成功/短写均 `complete()`，避免未 wire panic 与 wire 泄漏；升级 `test_closed_boundary.py` 宿主替身在 `writeBytes()` 中强制 `assert(wireCount > 0)`，并新增 `prepare()` 失败与短写回归测试。
  - **主机 ASan/UBSan `-Wall -Wextra -Werror` 全部 PASS**：`UniXNU/drivers/AppleKeyStoreState/test_closed_boundary.py` PASS；`UniXNU-sheng-feat-usbc-dp/scripts/check-sheng-dp-host.py`（`cc` 208 + `c++` 208 + wiring）PASS。
- **`cd88dp3-16k` 当前开机 Apple Music / 网页无声实机定位（On hardware 诊断完成，未改机）**：
  - 排除 FairPlay/DRM：`libunixnu_music_bridge.dylib` + `unixnu-corefp-helper` + 6 个 CoreFP `.so` 均正常，日志实证 `warmup corefp kd_fps_decrypt=ready` → `KSM CKC OK (len=1100)`；100 ms 后 `coreaudiod` 对 `ShengAudioDevice` `StartIO` 报 `0x77686174`（`2003329396` `'what'`）→ `MPCEnginePlayerError 17`。
  - 根因：本次从 Windows 11 回滚后热重启进入 macOS 时整个 ADSP 子系统（`adsp=2`）未拉起——实测 `IOServiceGetMatchingService("ShengAudio") == 0x0`、`kern.unixnu_mic_diag` `st=0`、`kern.unixnu_charger_diag` `battery: st=2 pct=0`、`kern.unixnu_dp_status` `alt=0(0)`（疑似热重启残留 `slave-kernel > 0` 触发 `AdspProbe.cpp:556` `fail(StFirmware, -114)`，待下一次冷启/重启后拉 `sysctl -b kern.unixnu_prev_log` 取确切 `[adsp]` 失败码）。
- **下一步**：① 用户重新接回外置盘 `/Volumes/12873` 后，挂载 `/Volumes/12873/UniXNU-build.sparsebundle`，基于 `UniXNU @ 716bf7aa`（`AppleKeyStoreState @ c4f2f65`）+ `UniXNU-sheng-feat-usbc-dp @ dce295b` + `NativeMetal @ 01c7cea` 构建、离线全检并打包 **`cd88dp5-16k`** 至外置盘；② 用户重启平板时顺带抓取 `kern.unixnu_prev_log` 核对本次 ADSP 失败码并验收 `cd88dp5-16k` 全部 5 项修复。

### 0-cd88dp3-live-5fixes-20261218. `cd88dp3-16k` 实机验收与 5 项缺陷根因闭环修复（`QcomDwc3 4d36e0d`、`UniXNU-sheng-feat-usbc-dp dce295b`、`AppleKeyStoreState 546fabc`、`UniXNU dcf039ef`；主机全绿，Not run on hardware）

- **`cd88dp3-16k`（16 KiB + `dp=3`）实机验证结果（Skyworth `F27G67Q Pro` 2560×1440@144Hz，On hardware）**：
  - **外接扩展屏出图首次成功**：`Colorimetry=1` 修复彻底消除 `'b3a8'`/`WindowServer` 崩溃；在系统设置降频至 `2560×1440@60Hz` 后外屏完整点亮 2560×1440 桌面壁纸与多屏扩展（`flips=221/221`、`m/n=2417/27000`）；天气 App 不再触发整机冻结。
  - **现场实测暴露 5 项待修缺陷**（已从平板现场日志、`LockScreen.appex` 崩溃报告、本地 macOS 反汇编及 Linux 主线源码全部完成 100% 根因闭环）：
    1. **系统设置 → 锁定屏幕空白页**：现场 3 份 `LockScreen-*.ips` 全为 `LockScreen + 0x9548` `EXC_BREAKPOINT`；反汇编实证 `LockScreenController.fetchDeviceGracePeriod()` 调用 `MKBDeviceGetGracePeriod(NULL)` → `aks_get_configuration`（selector `31`），实机 `kern.unixnu_aks_diag` 返回 `31:4:0xe00002c7`（`kAksUnsupported`）导致 Swift 对 `NULL` 强解包崩溃。
    2. **DP `2560×1440@144Hz` / `120Hz` 仅顶部约 28 px 菜单栏可见、下半屏黑屏**：实机 `kern.unixnu_dp_status` 证实 `dual=0`；单 LM 处理 `590.97 MHz` 像素时钟远超 SM8550 UEFI `MDP_CLK`（~345–460 MHz）导致扫描截断，且原双 LM 路径缺失 SM8550 `DPU_MIXER_SOURCESPLIT` 必需的 `DMA5 OUT_XY = slice_left` 与 `CTL_LAYER_EXT4(LM_4/LM_5) = 0x22`。
    3. **DP `2560×1440@60Hz` 画面左侧约 10% 处出现黑色/虚线竖带**（对比 144 Hz 菜单栏无竖带，已排除显示器硬件故障）：对照 Linux `torvalds/linux` `dp_ctrl.c` / `dpu_encoder_phys_vid.c` / `dpu_hw_intf.c` 查出三处偏差——① 旧简化 64 符号 TU 估算在 `1440p60/120/144` 上给出**负 TU 误差**（如 `-0.001686` / `-0.031389`），违反硬件非负误差约束导致 DP TX 视频 FIFO 行中溢出（`ready=0x8001`）；② `sheng_dp_dpu_plan_mode()` 遗漏 DP widebus 右下对齐 porch 平移；③ `ShengDp.cpp` 向 `INTF_CONFIG`（bit 23）和 `INTF_CONFIG2`（bit 24）写入了非 Linux 位。
    4. **显示器未通电插 C2DP 线误触发扩屏/隔空播放并崩溃，及带反向 PD 供电的 C2DP 线同时充电+DP 输出直接崩溃**：① 旧 `ShengDp.cpp` 在 `dpcd=1, edid=0, modes=0` 时仍强行训练并伪造 `1920×1080@60` 热插拔；② PD 反向供电介入或小米快充 `ChargeHostRole` 触发 `qcom_ucsi_request_data_host()`（`DR_Swap`）后，ADSP 下发新 `USBC_NOTIFY_IND`，旧 `ShengDp.cpp` 在 `dpuActive == true`（`INTF_0` 正在扫描）时直接复位 QMP DP PHY PLL 并关停 DISPCC 时钟导致总线挂死崩溃。
    5. **插着外接显示器进深睡再唤醒整机崩溃**：`ShengSleep.cpp` 未静默关闭 `ShengDp`，且 `ShengDisplayStandby.cpp` 在 `sheng_dp_dpu_is_active()` 为真时跳过 DISP_CC 门控（即使此前先进入显示待机、随后进入系统深睡也未补门控），同时 `ShengExternalDisplay.cpp` 缺少 `sheng_system_sleeping` / `sheng_display_standby_wait_awake()` 守卫。
- **5 项修复与提交（零 AI 署名、未 push；均在隔离工作树完成，未触碰 `UniXNU-sheng/` 主线）**：
  - **`UniXNU/drivers/AppleKeyStoreState @ 546fabc`**（`UniXNU @ dcf039ef` 同步子模块指针）：实现 selector `31`（`aks_get_configuration`）与 `native_aks_encode_config()`，输出与实机 Apple Silicon macOS 逐字节对齐的 127 B DER SET（`etp=172800`、`epp=604800`、`guuid`、`mua=10`、`cf=1`、`bd=5`、`uuuid`、`gp=0`、`cpg=0`；无平台标识时降级为 73 B 纯整数回退，保持每用户句柄 `< -3 && != -6` 返回 `kIOReturnNotFound`）。
  - **`UniXNU-sheng-feat-usbc-dp/drivers/QcomDwc3 @ 4d36e0d`**：`qcom_qmp_set_dp_mode()` 对不变的活跃 `(fourLane, reverse)` 幂等直返；4-lane DP 占满高速通道时 `XDCI_CONTROLLER_RESET()` 保持 High-Speed 模式。
  - **`UniXNU-sheng-feat-usbc-dp @ dce295b`**：
    - `package/ShengDpCore.h`：用纯整数 Q32.32 定点完整移植 Linux `_dp_ctrl_calc_tu()`（`clang -target arm64-apple-darwin` 实证零 `__divti3`/`__udivti3` 未定义符号），严格保证非负 TU 误差；`sheng_dp_dpu_plan_mode()` 在 `w > 2560 || pclk > 300 MHz` 时自动切双 LM 并补齐 DP widebus 右下 porch 平移；新增 `sheng_dp_sink_ready_for_display()`（`dp=3` 必须有有效 EDID+模式，且 branch 适配器要求 `sink_count > 0`）；`unixnu_dp_status` 导出 `ur=` underrun 计数。
    - `package/ShengDp.cpp` / `ShengDp.h`：修正 `DMA5 OUT_XY = slice_left`、`CTL_LAYER_EXT..EXT3` 清零、`CTL_LAYER_EXT4(LM_4/LM_5) = 0x22`、`MERGE_3D_MUX = 0`、`INTF_CONFIG = (1<<29)|(1<<30)`、`INTF_CONFIG2 = 0x11`；新增同态 AltMode 通知快路径（含 `hpd_irq` DPCD CR/EQ 复核）、硬件重配前强制 `notifyHotplugUnlocked(false)` + `dpDpuStopLocked()`、以及 `sheng_dp_is_active()` / `sheng_dp_sleep_quiesce()` / `sheng_dp_sleep_wake()`。
    - `package/ShengBattery.cpp`：DP AltMode 活跃期间跳过 `ChargeHostRole` 的 `qcom_ucsi_request_data_host()`（`DR_Swap`）。
    - `package/ShengSleep.cpp` / `ShengDisplayStandby.cpp` / `ShengExternalDisplay.cpp`：`WillSleep` 阶段先同步调用 `sheng_dp_sleep_quiesce()` 再调 `sheng_display_standby_sleep_quiesce()`（并在已处于 `ASLEEP` 但因 DP 延迟门控时补做 `gateDispCcClocks`）；`WillNotSleep`/`HasPoweredOn` 在 `sheng_display_standby_wake_async()` 后调用 `sheng_dp_sleep_wake()` 异步重探重训；`ShengExternalDisplay` 全路径增加 `dispClockReady()` 守卫。
- **主机验证（ASan/UBSan `-Wall -Wextra -Werror` 全部 PASS，Not run on hardware）**：
  - `check-sheng-dp-host.py`：`cc` 208 项 + `c++` 208 项 + wiring 门禁 PASS（覆盖 7 组 1080p/1440p60-120-144/4K60 精确 Linux TU 数值及非负误差数学不等式、未通电 sink 门控、1440p120/144 双 LM 与 `0x044b008c` widebus 时序）。
  - `check-display-standby-host.py`（538×2）、`check-log-formats.py`（157）、`check-battery-host.py`（16,073+25）、`check-sheng-sleep-host.py`（467+6）、`check-sleep-system-host.py`（259+wiring）、`check-charger-auth-host.py`、`check-aks-diag-export-host.py`、`QcomDwc3/tests/ucsi_host.cpp`、`py_compile build-gop-legacy-display-27.py` 全部 PASS。
  - `UniXNU/drivers/AppleKeyStoreState/test_closed_boundary.py`：PASS（覆盖 selector `31` 无标识 73 B / 有标识 127 B、`IOMemoryDescriptor` 大缓冲、`-501` NotFound、非法参数与小缓冲拒绝）。
- **`cd88dp4-16k` 16K 镜像构建、全量离线二进制审计与外置盘打包完成（全部 PASS，Not run on hardware；`/Volumes/UniXNUBuild` 已 `diskutil verifyVolume` 退出码 `0` 并与 OS 映像干净卸载）**：
  - **基线源码**：`UniXNU @ dcf039ef`（含 `AppleKeyStoreState @ 546fabc`）+ `UniXNU-sheng-feat-usbc-dp @ dce295b`（含 `QcomDwc3 @ 4d36e0d` + `ShengUfs @ 05f05fd`）+ `NativeMetal @ 01c7cea`（`air-to-nir-v118`）。
  - **16K 内核 `kernel.macho`**：预链接 SHA-256 `b8c470b52bb2...`（已只读备份 `kernel.macho.cd88dp4-16k-b8c470b5`），payload 封装 SHA-256 `4a3c55b5583a...`；`check-kernel-archive-flags.py` OK、段余量 **`__TEXT +2,768 B` / `__DATA +18,088 B`**、`ExternalDisplay: 31 owned, __ZTV20ShengExternalDisplay matches all 483 original diversities`；反汇编与符号实证含 `_native_aks_encode_config`、`_sheng_dp_sleep_quiesce`/`_sheng_dp_sleep_wake`/`_sheng_dp_is_active`/`_sheng_ext_underrun_count`、`ShengExternalDisplay.o` `mov w5, #0x1` 与 `sheng_display_standby_wait_awake`/`sheng_system_sleeping`、`ShengSleep.o` 调用 `sheng_dp_sleep_quiesce`/`wake`、`ShengBattery.o` 调用 `sheng_dp_is_active`、`QcomDwc3.o` 含 `gDpFourLane`/`gDpReverse`、`kernel.macho` 含 `page=%uK tcr=` / `ur=%u` / `sleep quiesced` / `idle sink dpcd=1` 且无 `cs-lazy=1`、`GpuPowerProbe.o` `gpuRestart` 含 `0` 处 `gGpuHfiReady` 引用。
  - **用户态 `NGPUADD2` 与 TrustCache**：`kernel.macho.gpuaddon`（`38,499,216 B`，449 项，SHA-256 `22f412ef...`）+ `kernel.macho.trustcache`（`2e5f8648...`）与 `cd88dp3-16k` 逐字节一致：**23/23 Mach-O `codesign --verify --strict` 通过、23/23 `Page size=16384`、23/23 CDHash 命中（`missing_tc=0`，含 `NativeAdrenoMetal` `air-to-nir-v118-`/`-nof16div`/`t2clamp`/`objc_sync=0`、`air_cache_entries=332`）、CoreFP 6/6 `.so`**；`kernel.macho.adt`（`9db0e7e4...`）实证 `0x240000000` / `0x8c0000000` / `0xd0000000+0x14000`；复用 Data UUID `9862D68A-DD4D-4E4D-B046-8CDF1A344830`（`scratch-data.img` `39f9ad3f...`）。
  - **外置盘更新包**：`/Volumes/12873/sharkywoa_work/macos-27-stage-cd88dp4-16k/`（`SHA256SUMS.txt` **16/16 OK**，含 `1-Update-MacOS-Payloads-cd88dp4-16k.bat` 与 `2..6` 辅助脚本；原有 `cd88dp3-16k` 16/16 OK 完整保留未改）；`state.json` 已恢复指向 `UniXNU-sheng`，`UniXNU-sheng-feat-usbc-dp` 工作树已清理至零修改/零未跟踪。
- **下一步**：① 用户安全推出 `/Volumes/12873`，在 Windows 11 管理员运行 `1-Update-MacOS-Payloads-cd88dp4-16k.bat` 后重启进 macOS 27.3，逐项上机验证这 5 项修复（锁定屏幕设置页、2560×1440@60Hz 去竖带、2560×1440@120/144Hz 双 LM 满屏、未通电 C2DP 线不误触 + PD 反向充电同开 DP 不崩、插屏深睡唤醒恢复）；② 延后专项（`@`）：USB Host 外设枚举修复（EP0 `GET_DESCRIPTOR` `0xe00002ed`）与天气 App 3D 背景云层 VFX 渲染差异。

### 0-usbc-dp-phase3-bgra-and-weather-combined-20261218. USB-C DP `cd88dp2-16k` 三阶段上机实测闭环、`WindowServer` `'b3a8'` 崩因修复（`438eafc`）与合并天气修复的 **`cd88dp3-16k`** 打包验签完成（主机与离线全绿，Not run on hardware）

- **`cd88dp2-16k`（16 KiB）三阶段实机结果（HP V24 显示器，On hardware）**：
  - **Phase 1（`dp=1`）PASS**：272/272 AUX 传输 0 错误，正确读出 HP `V24` EDID 与 4 组时序（`1920×1080@60/100/120/144Hz`）。
  - **Phase 2（`kern.unixnu_dp_ctrl=4` TPG）PASS**：HP V24 实时点亮硬件彩条（`trained 162000/4ln map=e4 mode=1920x1080@60 tpg=1 rdy=1(401)`），拔线干净回退、内屏 DSI 120 Hz 无影响。
  - **Phase 3（`dp=3`）硬件链路 PASS、`WindowServer` 崩因 100% 实锤**：
    - 硬件 DP + DPU 9.0 第二管线零 panic 跑通：自动重训 HBR `162000 -> 270000 / 4ln` 适配 `1920×1080@144Hz`，触发 **4,067 次硬件 INTF_0 VBlank IRQ**（`vblanks=4067`、`rate=270000 lanes=4`、`ext val=0/1(r1) flip=0/0`），拔线干净恢复到登录页。
    - 现场日志与反汇编闭环根因：`ShengExternalDisplay.cpp` 调用 `native_legacy_ioav_color(..., colorimetry=16)`（`NativeRGB`）；macOS 27.3 `QuartzCore` 对外屏（`isMainDisplay() == false`）在 `IOMFBDisplay::update_digital_modes()` 将 `Colorimetry=16` 映为 `RGBCalibrated_8bit`（enum `13`），继而在 `update_framebuffer_locked()` 置位 `supportsExtendedColors = 1`，导致 `framebuffer_pixel_format()` 申请 2-plane 10-bit **`'b3a8'`**（`MTLPixelFormatRGB10A8_2P_XR10 = 550`）；`NativeAdrenoMetalV2` 未映射 `550` 返回 `nil`，触发 `SkyLight` `WSCompositeDestinationCreateWithMetalTexture + 1036` 断言 `SIGABRT`。
- **修复与主机验证（`UniXNU-sheng-feat-usbc-dp @ 438eafc`，已反汇编核实 `IOAVVideoColorElement::withCapabilities`/`initWithData`/`score` 接受 `colorimetry=1`）**：
  - `package/ShengExternalDisplay.cpp`：将 `native_legacy_ioav_color` 第 6 参数由 `16` 改为 **`1`**（标准 8-bit sRGB，使外屏留在 `RGB_8bit` → 线性 32-bit **`'BGRA'`** `mtlFmt=80`，与 `NativeAdrenoMetalV2` 及 SM8550 DPU DMA4 零拷贝格式一致）；同时与 `NativeLegacyDisplay` 对齐 4 处边界行为（接受 `native_legacy_background_only_state` 空表面 swap 且不误黑屏、按 `bpp` 4/8 校验 `RGhA`/`BGRA` 边界、`SwapInfo` 满环推进读指针、首帧 `Presentation_delta` 归零）。
  - `scripts/check-sheng-dp-host.py`：新增 `Colorimetry=1` 与禁 `Colorimetry=16` 回归门禁。
  - **主机 ASan/UBSan `-Werror` 全绿**：`check-sheng-dp-host.py`（147×2 + wiring）、`check-display-standby-host.py`（538×2）、`check-log-formats.py`（154）、`check-gpu-power-host.py`（470）、`check-battery-host.py`（16,073+25）、`check-backlight-curve-host.py`（653,246）、`QcomDwc3/tests/ucsi_host.cpp`、`py_compile build-gop-legacy-display-27.py`。
- **合并打包 **`cd88dp3-16k`**（同时包含 DP 外屏 BGRA 修复 + 天气 `NativeMetal @ 01c7cea` `air-to-nir-v118` 雨滴修复，全量离线审计 PASS，Not run on hardware；`/Volumes/UniXNUBuild` 已 `diskutil verifyVolume` 退出码 `0` 并与 OS 映像干净卸载）**：
  - **基线源码**：`UniXNU @ 27810fc4`（原生 16K + `fsck` CS 重校验修复）+ `UniXNU-sheng-feat-usbc-dp @ 438eafc`（已含 `UniXNU-sheng @ 84eaf66` 全部提交与 `72d2118` `RBBM_SW_RESET_CMD` 恢复、`ShengUfs @ 05f05fd`、`QcomDwc3 @ 4d6bd77`）+ **`NativeMetal @ 01c7cea`**（`air-to-nir-v118` 天气雨滴 FP16 FTZ 展宽 + `5c460ad` + `b1ac346` + `d179ab2`）。
  - **16K 内核 `kernel.macho`**：预链接 SHA-256 `a446492af5c1...`（已只读备份 `kernel.macho.cd88dp3-16k-a446492a`），payload 封装 SHA-256 `76923da0923b...`；`check-kernel-archive-flags.py` OK、段余量 **`__TEXT +2,984 B` / `__DATA +18,088 B`**、`ExternalDisplay: 31 owned, __ZTV20ShengExternalDisplay matches all 483 original diversities`；反汇编实证 `ShengExternalDisplay.o` 以 `mov w5, #0x1` 调用 `_native_legacy_ioav_color`、`_cs_text_fixup_hash` 与 `_cs_text_fixup_signed_copy` 均调用 `_ml_timebase_user_scaled`、`GpuPowerProbe.o` `gpuRestart` 含 `0` 处 `gGpuHfiReady` 引用、含 `_pmap_pt_attr_16k_kern` 与 `page=%uK tcr=` 且无 `cs-lazy=1`。
  - **用户态 `NGPUADD2` 与 TrustCache**（与 `cd88cg26-16k` 逐字节一致）：`kernel.macho.gpuaddon`（`38,499,216 B`，449 项，SHA-256 `22f412ef...`）+ `kernel.macho.trustcache`（`451,844 B`，`2e5f8648...`）：**23/23 Mach-O 全部 `codesign --verify --strict` 通过、23/23 `Page size=16384`、23/23 CDHash 命中 trustcache Module 4（`missing_tc=0`，含 `NativeAdrenoMetal` `CDHash=f73998f1b4df9cdf0dad787acac71506da161d27`，实证含 `air-to-nir-v118-` / `-nof16div` / `t2clamp`、`objc_sync_imports=0`、`air_cache_entries=332`）、6/6 CoreFP `.so`**；`kernel.macho.adt`（`5569acb9...`）实证 `0x240000000` / `0x8c0000000` / `0xd0000000+0x14000`；复用 Data UUID `9862D68A-DD4D-4E4D-B046-8CDF1A344830`（`scratch-data.img` `39f9ad3f...`）。
  - **外置盘双系统更新包**：`/Volumes/12873/sharkywoa_work/macos-27-stage-cd88dp3-16k/`（`SHA256SUMS.txt` **16/16 OK**，含 `1-Update-MacOS-Payloads-cd88dp3-16k.bat` 与 `2..6` 辅助脚本；原有 `cd88dp2-16k` 16/16 OK 与 `cd88cg26-16k` 15/15 OK 完整保留未改）；`state.json` 已恢复指向 `UniXNU-sheng`，`UniXNU-sheng-feat-usbc-dp` 工作树已清理至零未跟踪/零修改。
- **下一步**：① 用户安全推出 `/Volumes/12873` 在 Windows 11 运行 `1-Update-MacOS-Payloads-cd88dp3-16k.bat`（若 `unixnu.toml` 已带 `dp=3` 无需重跑 `4-Set-DP-Mode-3-ExtDisplay.bat`），重启进 macOS 27.3 同机实测 **DP 外接扩展屏出图（`dp=3`）+ 天气雨滴渲染（`air-to-nir-v118`）**；② DP Phase 3 实机通过后，推进 USB Host 外设枚举修复（`usb-host0` 供电属性、SM8550 DWC3 Host `GFLADJ`/`GUCTL` quirks、PS5169 方向复位，解决实机 EP0 `GET_DESCRIPTOR` `0xe00002ed` 失败）。

### 0-weather-fp16-ftz-raindrop-fix-20261218. 天气卡片雨滴方格伪影根因闭环修复（`NativeMetal @ 01c7cea`，`air-to-nir-v118`）与 `cd88cg26-16k` 打包验签完成（主机与离线全绿，Not run on hardware）

- **16K 下天气初步复测（`cd88cg25-16k`，`gpu-acd=0 gpu-ifpc=0`，On hardware）**：
  - 正常未修改前景 `Weather.app` 连续完成 **3 次冷启动**（第 1 次连续前台停留 >4 分钟，GPU 累计提交 `+21,137` 次，完整渲染 `1572×960` VFX / 城市卡片 / `544×896` MRT / `NUNIAstronomyVistaView`，`tier2=1`），**0 次整机冻结、0 次自动重启、0 次进程崩溃、`[bo memory] refused=0`**（对比此前 `cd88cg18`/`cd88cg19` 5–12 秒 10/10 必冻）。因 5 冷 + 5 热 + 10 分钟驻留及 `gpu-acd=1 gpu-ifpc=1` 复测尚未跑完，`docs/issues/2026-12-17-weather-vfx-freeze-reset.md` 维持 **未解决**。
  - 实机观察到天气卡片毛玻璃上的雨滴出现“一格格硬边小方块（上暗下亮梯度）”。第 3 次冷启开启最大兼容开关（`NATIVE_METAL_DISABLE_ASTC=1` / `FORCE_SYSMEM=1` / `DISABLE_UBWC=1` / `DISABLE_SHARED_RT_UBWC=1` / `DISABLE_PASS_CACHE=1` / `DISABLE_BINDLESS_SKIP=1`）后方块仍在，一次性排除 ASTC、UBWC、GMEM、PassCache 与 BindlessSkip。
- **字节/指令级根因闭环与查重**：
  - 从平板实时着色器缓存抽取程序化雨滴片元着色器 `a72f727f...nmir3` 并反汇编（912 条 IR3 指令），对照 `WeatherUI` `ForegroundEffectShaders.metallib` 内 `droplets_fragment` → `RainDropsNotMoving(half2, float, half, float)` 的原始 Apple AIR 与 Mesa Turnip `tu_device.cc:1006-1012`：
  - `RainDropsNotMoving` 在雨滴生命周期前 10%（`age < 0.1h`）将缩放因子设为 `scale = 0.0001h`（`0x068e`，正常 FP16），随后在 `half`（FP16）中计算 `outer = (R + 0.08h) * scale ≈ 1.4e-5`、`inner = (R + 0.04h) * scale ≈ 1.0e-5`、`denom = inner - outer ≈ -4e-6`，再算反相 `smoothstep` `clamp((d - outer) / (inner - outer), 0.0h, 1.0h)`；
  - Apple Silicon GPU（AGX）硬件保留 FP16 次正规数（`denom = -4e-6` → `rcp = -inf` → `clamp(-inf, 0, 1) = 0.0h`，雨滴不可见），而 **Adreno A6xx/A7xx（`< A8xx`）硬件 FP16 ALU 强制 Flush-To-Zero（`shaderDenormFlushToZeroFloat16 = true`、`shaderDenormPreserveFloat16 = false`）**，导致 `1.4e-5` 与 `1.0e-5` 全部冲刷为 `+0.0h`，`denom` 丢失负号变为 `+0.0h`，`rcp(+0.0h) = +inf`，最终 `mul.f (sat)hr8.x, (+d), (+inf)` 在整格每个像素（`d > 0`）饱和为 `1.0h`，将 10% 生命周期的 `20×` / `24×` 网格单元直接渲染成带线性 `(dx, dy)` 折射/光照梯度的实心硬边方块。
  - **查重（查过，没有）**：fetch 并核查 `UniXNU/NativeMetal`（`upstream/main @ 677cdbb`）、`UniXNU/LLM-Docs`（`upstream/main @ 90f1a31`）、`UniXNU` 组织 PR（含 `NativeMetal#64` FP16 导数展宽），均尚无 FP16 FTZ 除法/倒数展宽修复。
- **修复与主机验证（`NativeMetal @ 01c7cea`）**：
  - 在 `NativeMetal/cpp/air-to-nir/src/ir3_pipeline.cpp` 新增 `widen_fp16_div_for_ftz()`，于 `compiler->gen < 8`（A6xx/A7xx FP16 FTZ）且 `ir3_finalize_nir` 之前，将运行时 16-bit `frcp`/`fdiv` 及其有界纯浮点算术上游链（`fadd`/`fsub`/`fmul`/`ffma`/`fsqrt`/`fdot`/`bcsel`/`f2f16` 等，含 `load_const` 精确转 FP32）与直接 `fmul`/`ffma`/`fsat` 下游消费者展宽到 FP32，同时保持已被 `nir_opt_algebraic` 折叠为乘法的常量除数（如 `x / 2.0h`）留在原生 FP16；新增诊断开关 `NM_AIR_NO_WIDEN_F16_DIV=1`（追加 `-nof16div` 缓存标签）并将 `air_to_nir_cabi.cpp` 缓存版本升至 **`air-to-nir-v118`** 自动失效旧 `.nmir3` 缓存。
  - **主机验证（全部 PASS）**：
    - `ForegroundEffectShaders.metallib` 实测 A/B（ASan/UBSan）：`droplets_fragment` 消除全部 `rcp hr` 与 `0x0000068e`，`outer`/`inner`/`denom`/`rcp`/`sqrt` 全走 FP32，**`max_f=7` / `constlen=40` / `pvt=0` 零寄存器增长、零溢出**（`7296 -> 7552 B`），`frost_fragment` 反缩 `13440 -> 13312 B`；
    - 实 Mesa `test_air_v6_unit`（含新增 `test_v118_fp16_ftz_div_widening`）在 `-Wall -Wextra -Werror -fsanitize=address,undefined` 下 **48/48 PASS (`failures=0`)**；零 Mesa stub 编译与独立子进程 `-nof16div` 标签校验通过。
- **`cd88cg26-16k` 打包与离线审计（全部 PASS，Not run on hardware；`/Volumes/UniXNUBuild` 已 `diskutil verifyVolume` 退出码 `0` 并与 OS 映像干净卸载）**：
  - 严格复用已上机验证的 `cd88cg25-16k` 16K 内核（`kernel.macho` SHA-256 `83675777ded5...` 与 `cd88cg25-16k` 逐字节一致），仅重编 `NativeMetal @ 01c7cea` `runtime` 与 `payload`；
  - `NGPUADD2` `kernel.macho.gpuaddon`（`38,499,216 B`，449 项，SHA-256 `22f412ef...`）与 `kernel.macho.trustcache`（`451,844 B`，`2e5f8648...`）：**23/23 Mach-O 全部 `codesign --verify --strict` 通过、100% `Page size=16384`、23/23 CDHash 命中 trustcache（`missing_tc=0`，含 `NativeAdrenoMetal` `CDHash=f73998f1b4df9cdf0dad787acac71506da161d27`，实证含 `air-to-nir-v118-` / `-nof16div` / `t2clamp`、`objc_sync_imports=0`、`air_cache_entries=332`）、CoreFP 6/6 `.so`**；
  - 外置盘双系统更新包：`/Volumes/12873/sharkywoa_work/macos-27-stage-cd88cg26-16k/`（`SHA256SUMS.txt` **15/15 OK**；无需重刷 `boot_a` 的 `UEFI-sheng.img @ 8bc44772`；原 `cd88cg25-16k` 15/15 OK 完整保留未改）。
- **下一步**：① 用户在 Windows 11 运行 `1-Update-MacOS-Payloads-cd88cg26-16k.bat` 后重启进 macOS 27.3，复测天气雨滴渲染（可同步用 `NM_AIR_NO_WIDEN_F16_DIV=1` 做同机单变量 A/B）；② 完成天气 5 冷 + 5 热 + 10 分钟驻留及 `gpu-acd=1 gpu-ifpc=1` 验收；③ 验收通过后征得用户同意再向 `UniXNU/NativeMetal` 与 `UniXNU/LLM-Docs` 提 PR。

### 0-16k-dyld-revalidation-fix-20261218. 16 KiB 启动 `fsck posix_spawn: 85` 根因闭环修复与 `cd88cg25-16k` + `UEFI-sheng 8bc44772` 实机直达桌面验收通过（On hardware PASS，天气冻结仍待专项实机复测）

- **实机验证通过（`cd88cg25-16k` + `boot_a` 已刷入日常版 `UEFI-sheng.img @ 8bc44772`，On hardware PASS）**：
  - 经用户授权刷入 `UEFI-sheng.img`（`8bc44772`，`1,085,440 B`，SHA-256 `acc9e894...`）至 `boot_a`（`current-slot: a`，刷写前后 `slot-retry-count:a = 7`），双系统菜单一次启动 **`cd88cg25-16k`** 顺利过掉 `fsck` 直达登录页并进入 macOS 27.3 桌面；
  - **16 KiB 原生页表与内存**：`hw.pagesize = vm.pagesize = 16384`，`hw.memsize = hw.memsize_usable = 11,259,756,544 B`（`687,241 × 16 KiB = 10.486 GiB`），`kern.boot_payload_memory` 释放 `7,261` 页（`dropped 0`），`vm_compression_limit=163840`；
  - **无陷入计时与 CS 重校验闭环**：`timebase-user=1` + `timebase-hz=24000000` 全程生效且 **`machdep.timebase_traps: 0`**，无任何代码签名重校验失败；
  - **GPU / NativeMetal（16K CPU + 4K SMMU 混合模式）**：`/Library/GPUBundles/NativeAdrenoMetal.bundle/Contents/MacOS/NativeAdrenoMetal` 实测 `Page size=16384`、`CDHash=9c18cccb2a014255f12b19959c4dd334e7bbdc29`；`NativeAdrenoGpuPublished` 活跃（`AGXDeviceUserClient=37`、`IOSurfaceClient=281`、`[adreno methods]` `7040` 次提交、`[bo memory] spans=135518 refused=0 live_mib=334 peak_mib=544`）；
  - **全栈外设与核心服务**：`NativeUfs`、`NativeLegacyDisplay`（DPU `layers=3`）、`Ath12kWifi`（`st=17 nw_st=4 scans=10 bss=13 err=0`）、`IOBluetoothHCIUserClient=1`、`AppleMultitouchDevice`（`fresh=1 frames=214`）、`ShengKeyboardCover=1`、Focus Pen、指纹 `fpc1020`（`stage=4 powered=1 qsee=7 err=0`）、音频/麦克风（`st=9 slaves=4`）、电池充电（`refuse=0`）、CPUFreq（`mode=4`）、FairPlay/AKS/`unixnu-corefp-helper`、`WindowServer`/`Dock`/`Finder`/`locationd` 全部就绪；
  - **状态边界**：当前 `unixnu.toml` 仍带诊断参数 `-v vc-text=1 exec-log=1 cs_debug=1 gpu-acd=0 gpu-ifpc=0 uefi-watchdog=0`（验收完毕后可用 `4-Restore-PreDiag-Args.bat` 恢复日常参数）；天气 App 整机冻结问题（`docs/issues/2026-12-17-weather-vfx-freeze-reset.md`）尚未在本镜像上实测，保持 **未解决**。

- **前期上机诊断实证（`cd88cg24-16k` + `UEFI-sheng-test.img @ 8bc44772`，On hardware）**：
  - 经用户授权单次 `fastboot boot UEFI-sheng-test.img`（未动 `boot_a`，`slot-retry-count:a = 7`）配 `-v vc-text=1 exec-log=1 cs_debug=1` 抓屏，`launchd[1]` 已在 16K 页表下完成 `dyld shared region` 映射并进入 `Darwin Bootstrapper`，但在启动第一个任务 `/sbin/fsck`（PID 2）时打印决定性错误：
    - `CODE SIGNING: cs_validate_page: mobj 0x0 off 0x120000 size 0x4000: actual [0x2a8deb57 0x97c438f3 0xb5d4b39b 0xf51cf299 0xfdf3f857] != expected [0x6c3fefd7 0xdce38fec 0xd4d6a59d 0x8e2928b4 0x875ae807]`
    - `dyld[2]: invalid initial page at offset 1179648 validated:1 tainted:1 csflags:0x24014011` → `fsck - posix_spawn(): 85: Bad executable (or shared library)`。
- **字节级根因闭环与查重**：
  - 挂载 `141-22233-021.dmg` 核算 `/usr/lib/dyld[0x120000:0x124000]`：原始 16 KiB SHA-256 前 5 个小端 32-bit 词严格等于屏幕 `expected`；该页 `+0x2574`（文件偏移 `0x122574`）处恰好命中 `timebase-user-scaled-read.patch` 的 `ml_timebase_user_fixup()` 10 词 ARM64 `mach_absolute_time` 序列（因 `PE_builtin_boot_args` 开 `timebase-user=1` 且 `unixnu.toml` 设 `timebase-hz=24000000` 为 5/4 缩放）；对其原地改写 3 词后的 SHA-256 前 5 词严格等于屏幕 `actual`。
  - 机制：PID 1 首次缺页执行 `/usr/lib/dyld` 后，`vm_fault.c` 原地改写驻留页 `0x120000`；PID 2 `load_dylinker("/usr/lib/dyld")` 从 UBC 读出该驻留 16 KiB 页并调用 `cs_validate_range(vp, NULL, 0x120000, ...)` 重算签名，而 `cshash-signed-text-revalidation.patch`（`cs_text_fixup_hash`）与 `cshash-compressed-text-revalidation.patch`（`cs_text_fixup_signed_copy`）未还原 `ml_timebase_user_fixup()` 改写，且 `cs_validate_hash` 在 `pager == NULL` 时传入空 `vnode`。4K 模式下初始加载页未覆盖 `+0x2574` 且有哈希缓存、`caihong` 用 1:1 `timebase-hz=19200000`，故均未踩中。
  - **查重（查过，没有）**：核查上游 `UniXNU/UniXNU`（含刚合入的 PR #381）、`UniXNU/UniXNU-sheng`（含 PR #201）、`CrossDarwin/*`、`rponeawa/*`，上游虽已将 `sheng` macOS 27.3 切至默认 16K 且保持 `timebase-user=1` + `timebase-hz=24000000`，但尚未修复该两处补丁。
- **修复与主机验证（`UniXNU @ 27810fc4`）**：
  - 新增 `UniXNU/profiles/os/macos-27.3-26C5035r/patches/xnu-12377/cshash-timebase-fixup-revalidation.patch`（接入 `series` 第 64 行）：在 `ml_timebase_user_scaled()` 启用时，于 `cs_text_fixup_hash()`（256 B 栈滑窗零堆分配、跨窗安全）和 `cs_text_fixup_signed_copy()`（`decmpfs` `VNOP_VERIFY`）中按页内 4 B 对齐精确还原 `ml_timebase_user_fixup()` 的 3 词改写而不改动驻留页；同时在 `cs_validate_hash()` 的 `pager == NULL` 分支回退至 `blob->csb_vnode` 并修补 `cs_text_fixup_hash()` 第二循环对空 `vp` 的防解引用保护。保留 `timebase-user=1` 用户态无陷入计时。
  - 扩展 `UniXNU/tests/codesign/{text_fixup_probe.h,test_text_fixup.py}`：覆盖 4K (`PAGE_SHIFT=12`) 与原生 16K (`PAGE_SHIFT=14, XNU_NATIVE_CS_HASH_CACHE=0`)、`pager == NULL`、256 B 滑窗边界跨缝、跨页拒绝、`timebase-user=0` 拒绝、单 bit 篡改拒绝与 `decmpfs` 压缩校验；在 `-Wall -Wextra -Werror -fsanitize=undefined` 下 **11/11 PASS**，且对真实 `/usr/lib/dyld[0x120000:0x124000]` 字节 A/B 实测未打补丁 `0` / 打补丁 `1`。
- **干净 16K 镜像 `cd88cg25-16k` 重编与离线审计（全部 PASS，Not run on hardware；`/Volumes/UniXNUBuild` 已 `diskutil verifyVolume` 退出码 `0` 并与 OS 映像干净卸载）**：
  - **16K 内核 `kernel.macho`**（预链接 `fcc9ce04...`，只读备份 `kernel.macho.cd88cg25-16k-fcc9ce04`；payload 封装 `83675777ded5...`）：188/188 补丁 0-fuzz；`check-kernel-archive-flags.py` OK；段余量 **`__TEXT +7,072 B` / `__DATA +18,216 B`**；反汇编确认 `_cs_text_fixup_hash` 与 `_cs_text_fixup_signed_copy` 均调用 `_ml_timebase_user_scaled`、`gpuRestart()` 含 `0` 处 `gGpuHfiReady` 引用、`has page=%uK tcr=True`、`has cs-lazy=1=False`。
  - **用户态 `NGPUADD2` 与 TrustCache**：`kernel.macho.gpuaddon`（`38,482,200 B`，449 项，SHA-256 `14185f10...`）内 **23/23 Mach-O 全部 `codesign --verify --strict` 通过、100% `Page size=16384`、23/23 CDHash 命中 `kernel.macho.trustcache`（`missing_tc=0`，含 `NativeAdrenoMetal` `9c18cccb2a014255f12b19959c4dd334e7bbdc29`）、CoreFP 6/6 `.so`**。
  - **RAM 启动镜像（备档，各 `210,919,424 B`，参数 `952 B <= 1000 B`）**：`boot-v4-payload.bigwin-cd88cg25-16k-diag-12g.img`（`aefcc08f...`）与 `boot-v4-payload.bigwin-cd88cg25-16k-acd-12g.img`（`d9334671...`）。
  - **外置盘双系统更新包**：`/Volumes/12873/sharkywoa_work/macos-27-stage-cd88cg25-16k/`（`SHA256SUMS.txt` **15/15 OK**；含 `1-Update-MacOS-Payloads-cd88cg25-16k.bat` 及既有 `2`–`5` 辅助脚本；`cd88cg24-16k` 15/15 OK 完整保留未改）。
- **下一步（待用户决定与授权）**：① 在当前 16K + `gpu-acd=0 gpu-ifpc=0`（含 `72d2118` 恢复 `RBBM_SW_RESET_CMD` 与 `NativeMetal 5c460ad`/`b1ac346`）环境下按既有控制矩阵进行天气 App 专项复测（实机操作前须获当次同意）；② 可选在 Windows 11 跑 `4-Restore-PreDiag-Args.bat` 去掉 `-v vc-text=1 exec-log=1 cs_debug=1`（并视情况决定是否将 `cshash-timebase-fixup-revalidation.patch` 整理为上游 `UniXNU/UniXNU` PR）。

### 0-audit-remediation-20261218. 审计核实、分层修复与干净 16K 镜像 `cd88cg24-16k` 重编完成（主机与离线二进制审计全过，Not run on hardware）

- **P0 — 回退 `UniXNU-sheng c5090d0` 的 `gGpuHfiReady` 永久阻断回归（已修复）**：
  - 核实 `package/GpuPowerProbe.cpp` 在 `gpuOn()` 首次上电后将 `gGpuHfiReady` 永久置 `1` 且全仓无清零路径，导致 `c5090d0` 把它纳入 `liveGmuBlocksSwReset` 后，即使 `gpu-ifpc=0 gpu-acd=0` 也会永久走 `SHENG_GPU_RESTART_FAIL_CLOSED_GMU`、彻底阻断原先 12-02 实证成功的 `RBBM_SW_RESET_CMD` 软复位恢复路径（且 `cd88cg23-16k` 构建时该未提交改动已在磁盘上，**因此 `cd88cg23-16k` 镜像含有该回归**；旧 4K `cd88cg22` 使用 `2a1751e` 内核，不受影响）。
  - 修复：`UniXNU-sheng @ 72d2118` 从 `liveGmuBlocksSwReset` 移除 `gGpuHfiReady`（仅保留 IFPC/ACD live state 阻断），在 `scripts/check-gpu-power-host.py` 新增回归门禁防止再次引入；追加 `porting.toml` 记录 `84eaf66`。主机实测 `check-gpu-power-host.py`（470 项 `gpu_ifpc_host` + 新门禁）、`check-log-formats.py`（139 项）与 `porting-record.py --base backup/pre-16k-4k-baseline`（18 项，exit `0`）全绿。
- **`Adreno740` 6 个上游 recovery 提交核验（误报，无需 cherry-pick）**：
  - 针对审计所称缺失的 `9578923`、`2a91aa1`、`172f53f`、`a8fa18f`、`031f35c`、`54b41b8`，逐一执行 `git patch-id --stable` 与 `git merge-base --is-ancestor` 核实：**6/6 已全部 rebase 合入当前 `Adreno740 HEAD (f98fc68)` 祖先链且 patch-id 逐位一致**（分别对应 `a7219e6`、`87371ec`、`4aeb7b9`、`4afa955`、`88241fa`、`7e8d248`），无需重复 cherry-pick。
- **P1 — `manifest/perf-component-manifest.json` 升级 Schema v3**：
  - 升级 [`scripts/perf-suite/generate_component_manifest.py`](scripts/perf-suite/generate_component_manifest.py) 至 Schema v3：新增根仓库非 manifest 受控输入哈希 `workspace.inputs_sha256`（彻底解决提交 manifest 自指悖论同时拦截任何已提交/未提交工作区变更）、`workspace.tracked_diff_sha256`、过滤 `__pycache__/*.pyc/.DS_Store` 后的 `untracked_files` + 内容摘要校验、可选 `--strict-root-commit`，并纳入 5 个嵌套子模块（`DarwinBoot`、`ShengUfs`、`QcaBluetooth`、`QcomDwc3`、`Ath12kWifi`）与各组件 `untracked_files`（记录而不 `clean`/`reset` 既有未跟踪生成物与 9 个本机策略文件）。
- **P2 — `scripts/nm-weather-probe/` 安全闸加固并入库（根仓 `2b816e4`）**：
  - 默认拒绝全部故障注入用例；触发 fault 必须同时满足 4 道硬闸：① 单一显式 fault `--case`（禁止省略 `--case` 批量触发）；② `--allow-fault` + 精确二次确认 `--confirm-fault I_ACCEPT_FREEZE_OR_REBOOT`；③ `kern.bootargs` 明确同时含 `gpu-ifpc=0` 和 `gpu-acd=0`；④ 目标 Metal 设备含 `Adreno`（或显式 `--allow-non-adreno-fault`）；同时拒绝未知 `--case`、将日志文件权限收紧至 `0600`（`O_CLOEXEC` + `fchmod`）、`build.sh` 支持 `UNIXNU_CODESIGN_PAGESIZE`（默认 `16384`），补齐 `README.md` 与 `scripts/tests/test_nm_weather_probe.py`（7/7 PASS，含 `arm64e Page size=16384` 签名验证）。
- **P3 — `NativeMetal` 证据边界校准与单测复验**：
  - 区分 **`b1ac346`**（对应实机探针 `t3_tier2_oob_slot` 100% 复现的 `NMV2Texture::gpuHandle` 返回 48-bit VA 误用修复 + `air-to-nir` v39 64-bit 槽位钳位，待实机复测）与 **`5c460ad`**（AIR `v117` 原子 `COHERENT|VOLATILE`、`<16×16` 禁 LRZ、ArgBuf CPU 同步等防御性加固，未经天气实机 A/B 证明因果，不标为已证明修复）；天气整机冻结问题保持 **未解决**。
  - 在可写临时目录复测全量 `scripts/tests/` 全部通过（0 error / 0 fail；此前审计中的 19 项 error 系受限环境 `/tmp` 不可写所致）。
- **干净 16K 镜像 `cd88cg24-16k` 重编与深度离线二进制审计（全部 PASS，Not run on hardware；`/Volumes/UniXNUBuild` 已 `diskutil verifyVolume` 退出码 `0` 并与 OS 映像干净卸载）**：
  - **基线源码**：`UniXNU @ 87b2f37f` + `UniXNU-sheng @ 84eaf66`（含 `72d2118` 回退 `gGpuHfiReady`）+ `NativeMetal @ 5c460ad`（含 `b1ac346` + `d179ab2` + `5c460ad`）+ `Adreno740 @ f98fc68` + 32 MiB 16K `boot-bigwin-cd88cg23-16k-uefi-12g.img`（内嵌 UEFI 内核 `32210812...`）。
  - **16K 内核 `kernel.macho`（`143,917,056 B`，预链接 `c7ec40ef...`，封装 `ccf58c61...`，已只读备份 `kernel.macho.cd88cg24-16k-c7ec40ef`）**：`check-kernel-archive-flags.py` OK、段余量 **`__TEXT +7,120 B` / `__DATA +18,216 B`**；反汇编 `GpuPowerProbe.o` 的 `gpuRestart()` 实证 **`0` 处 `gGpuHfiReady` 引用**；反汇编 `start.s` 实证 `TCR_EL1_BOOT = 0x000800326519a511`（`TG0=2`/`TG1=1`/`T0SZ=17`/`T1SZ=25`）、32 MiB `#0x2000000` 步进与 `TTBR1 + 0x4000`；`page=%uK tcr=` 存在，`cs-lazy=1` 及 4K CS 哈希缓存符号不存在。
  - **用户态 `NGPUADD2` 与 TrustCache**：`kernel.macho.gpuaddon`（`38,482,200 B`，449 项，SHA-256 `14185f10...`）内 **23/23 Mach-O 全部 `codesign --verify --strict` 通过、100% `Page size=16384`、23/23 CDHash 命中 `kernel.macho.trustcache`（`missing_tc=0`，含 `NativeAdrenoMetal` `9c18cccb2a014255f12b19959c4dd334e7bbdc29`）**；`NativeAdrenoMetal` 二进制实证同时包含 `air-to-nir-v117-` 与 `t2clamp`；打包 **6/6** CoreFP `.so`；`kernel.macho.adt` 实证 `0x240000000` / `0x8c0000000` / `0xd0000000+0x14000`。
  - **RAM 启动镜像（各 `210,919,424 B`，参数 `952 B <= 1000 B`，`vm_compression_limit=163840`，均嵌入 32 MiB 16K `uefi-sheng`）**：
    - `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg24-16k-diag-12g.img`（`gpu-acd=0 gpu-ifpc=0`，SHA-256 `6e7f94b31857060b120ca32b6ae02e855cacd5c1f4148227df39e58d99607d04`）
    - `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg24-16k-acd-12g.img`（`gpu-acd=1 gpu-ifpc=1`，SHA-256 `c05c446bba2521efe3a47bc05d2217e7e22fe760a3ba69801e9a472471c773b3`）
  - **16K 双系统 `UEFI-sheng`（`../sharkywoa-sheng-adaptive/UEFI-sheng` `feat/macos-win11-dualboot @ 8bc44772`，经用户授权推 fork，CI Run `50213937671` `4m3s` 绿灯，同时兼容 4K 与 16K 内核，Not run on hardware）**：
    - 静默日常版：`../sharkywoa-sheng-adaptive/builds/dualboot-macos-win11-8bc44772/uefi-sheng-artifacts/out_uefi/UEFI-sheng.img`（`1,085,440 B`，SHA-256 `acc9e8945ab9d453265902c3407f59de1cd2c324220e036aec6956bb33de39f1`，Android bootimg v4）；
    - 诊断日志版：`../sharkywoa-sheng-adaptive/builds/dualboot-macos-win11-8bc44772/uefi-sheng-artifacts/out_uefi/UEFI-sheng-test.img`（`1,093,632 B`，SHA-256 `070538e24c3ffe4c649432ac211e5b903e486e17cf1e22d6667ebf5e540650a2`，Android bootimg v4）；
    - 离线 gzip + LZMA FV 解包实证两份镜像均同时包含 `8bc44772`（`4 KiB %a, 16 KiB %a` 32 MiB/16K `DarwinBoot`）、`64e3bc7`（`outside-fdt-reclaim=0` / `darwinboot-memory-outside-kept`）与 `819961e`/`2ef552a`（`\EFI\SharkyWoA\wn8030_mcu.bin` / `NANO IC`）。
  - **外置盘双系统更新包**：`/Volumes/12873/sharkywoa_work/macos-27-stage-cd88cg24-16k/`（`SHA256SUMS.txt` **13/13 OK**；既有 `cd88cg22` 12/12 OK 与 `cd88cg23-16k` 13/13 OK 均完整保留未改）。
  - **标准上机验证流程（本机双系统规范，不再推荐 201 MiB `boot-v4-payload`）**：① 在 Windows 11 插外置盘运行 `/Volumes/12873/sharkywoa_work/macos-27-stage-cd88cg24-16k/1-Update-MacOS-Payloads-cd88cg24-16k.bat` 与 `2-Set-P0-Diag-Args.bat`（同步 `winesp:\EFI\UniXNU\Payloads\` 并将 `vm_compression_limit` 切为 `163840`）；② 进 fastboot 后经用户当次同意，先用 `fastboot boot` 临时单次测试 **~1 MiB `UEFI-sheng.img`（`8bc44772`）** 验证 Windows 11 + macOS 27.3 16K（`sysctl hw.pagesize == 16384`、`[mem] page=16K tcr=...`）及天气控制组，确认无误后再考虑刷入 `boot_a`。

### 0-perf-ab-harness-20261218. 真实设备 A/B 执行骨架已落地（主机验证通过，Not run on hardware）

- **组件 manifest**：新增 [`manifest/perf-component-manifest.json`](manifest/perf-component-manifest.json) 与 [`scripts/perf-suite/generate_component_manifest.py`](scripts/perf-suite/generate_component_manifest.py)。清单固定根工作区以及 `UniXNU`、`UniXNU-sheng`、`UniXNU-sm8550-common`、`Adreno740`、`AdrenoMetal`、`NativeMetal`、`uefi-sheng`、`LLM-Docs` 的 40 位 commit。矩阵正式运行前执行 `--check`，组件漂移即停止。根仓库 commit 不作为漂移条件，因为清单本身随根仓库提交更新。
- **前置门禁**：`cp2077_bench.sh` 对 GPU 冷却 20 分钟超时、agent 停止失败、主机临时目录不可写、可选 NativeMetal CDHash 不符直接拒绝。保留 UserSettings、解锁会话、SSH、预设和 stale game 检查。
- **显示与功耗证据**：每次运行采集 `p1disp01.bin`、`t0/t1_disp_diag.txt`、`t0/t1_ps.txt`、`ps_ws_threads.txt`，并支持 `--power-source input-meter|external-meter` 与 `--power-log`。`cp2077_compare.py --require-evidence` 对缺任一显示链路证据或输入功率日志返回 `inconclusive`，CLI 非零退出。
- **两阶段负载**：短测仍使用现有 3-run、交错 A/B 和 FPS/P99 门槛。组合持续阶段默认 A、B 各 3 次，每次至少 18 分钟，要求输入功率或外部功率计。新增 `--continuous-seconds` + `--continuous-command`，以非 benchmark 游戏进程执行调用方提供的固定路线命令，并从 `P1DISP01` 计算连续显示帧时间。没有路线命令不会把重复 benchmark 当作连续负载，矩阵在主机侧停止。
- **验证**：`zsh -n` 两个 CP2077 shell 脚本通过，Python 编译检查通过，完整 `TMPDIR=/private/tmp python3 -I -B -m unittest discover -s scripts/tests -v` 为 **72/72 OK**。未执行 fastboot、SSH 平板连接、镜像构建或真实设备测试，性能收益仍未证明。

目标：用 UniXNU 给小米平板 6S Pro（代号 `sheng`，SM8550，**本机 12 GiB 内存**）构建 macOS 27.3（profile `macos-27.3-26C5035r`），通过双系统 **~1 MiB `UEFI-sheng.img`（`boot_a` 或临时单次 `fastboot boot UEFI-sheng.img`）+ `winesp:\EFI\UniXNU\Payloads\`** 启动，逐项修到能日常用。（注：单系统阶段的 201 MiB `boot-v4-payload.bigwin-*` 不再作为本双系统平板的默认上机启动选项。）

> **并行设备 OPD2513 / iceland（2026-12-05）**：一加平板 3 Pro 的 Phase 0 只读复验已写入 [`docs/superpowers/plans/2026-12-05-opd2513-iceland-macos-prep-plan.md`](docs/superpowers/plans/2026-12-05-opd2513-iceland-macos-prep-plan.md) 第 6 节。版本仍是 `16.0.9.403`，自动 OTA 关着，Bootloader 仍锁，平板零写入。卡在系统里没有登录中的一加账号，官方深度测试资格还没拿到。不要把 `sheng` 的镜像或 `fastboot boot` 用到这台平板上。

> **SharkyWoA-sheng / Windows 11（2026-12-05 / 2026-12-07）**：只读核对，平板零写入（Not run on hardware）。`userdata` 尾部 210 GiB 的 `SHNGDATA` 和该仓库安装器从尾部切出的 Windows 分区重叠，分区冲突与备份步骤见 [`docs/superpowers/plans/2026-12-05-sharkywoa-sheng-coexist.md`](docs/superpowers/plans/2026-12-05-sharkywoa-sheng-coexist.md)。**统一启动菜单方案（单份 ~3 MiB UEFI 刷 `boot_a` + 1 GiB 共享 `winesp` ESP 同选 macOS 27.3 / Windows 11 ARM64）** 源码审计与 7 项集成冲突解法已落盘 [`docs/superpowers/plans/2026-12-07-macos-windows-unified-boot-menu-plan.md`](docs/superpowers/plans/2026-12-07-macos-windows-unified-boot-menu-plan.md)（上游 `UniXNU/*` / `CrossDarwin/*` / `rponeawa/*` 查过，没有现成实现；`SharkyWoA/UEFI-sheng` 为 AGPL-3.0，仅限本机个人构建、绝不提上游 PR）。在 Phase 0 只读查实机容量与 Phase 1 备份核对完成前，不要跑 `install.sh`，也不要 `fastboot flash partition:0` 或 `fastboot flash userdata`。

> **2026-12-03 13:3x 本地工作环境精简完成**：原 941 KB（3,386 行）完整历史记录已原文无损归档至 [`docs/archive/HANDOFF-2026-11-17-to-12-02.md`](docs/archive/HANDOFF-2026-11-17-to-12-02.md)。`NativeMetal-integration/` 已整合回单一目录 `NativeMetal/`（`local/integration-20261202-2077 @ 79eea6e`），85 个历史 worktree 与 89 个已失效本地分支已清理（零提交丢失），内置 SSD 与外置卷 `/Volumes/UniXNUBuild` 遗留 `m2v` 产物与旧镜像已释放，同时完整保留 `NativeMetal`/XNU 增量构建能力、所有本机固件/策略/密钥与最近里程碑启动镜像。

---

## 当前状态与最近里程碑

### 0-weather-code-audit-20261218. 天气冻结路径代码复审与防御性加固（离线主机验证通过，仍未上机；`c5090d0` 已于 `72d2118` 回退）

- **说明与证据校准（2026-12-18 复核）**：本节对应的 `NativeMetal @ 5c460ad`（`<16×16` 禁 LRZ、AIR `v117` 原子 `ACCESS_COHERENT | ACCESS_VOLATILE`、`_runCommitTimeUboCopies` ArgBuf/transient 同步）属于防御性加固，尚未在同一天气场景与真机上做 A/B，不能作为已证明的天气冻结修复；而 `UniXNU-sheng @ c5090d0` 引入的 `gGpuHfiReady` 门控因无清零路径会永久锁死 `gpu-ifpc=0 gpu-acd=0` 软复位路径，已于 `72d2118` 回退（详见上方 `0-audit-remediation-20261218`）。此外，`NativeMetal @ b1ac346` 针对实机独立探针 `t3_tier2_oob_slot` 100% 复现的 `NMV2Texture::gpuHandle` 返回 GPU VA 缺陷完成了根因修复与 `v39` 编译器槽位钳位，同样待真机实测验收。
- **验证**：AIR v6 `failures=0`；PM4 A740 单测 ASan/UBSan 全绿；`cargo test -p metal-plan` 51/51；TILED_6_3 mipmap FFI 测试通过；`check-gpu-power-host.py` 470 项通过。`run_cpp_tests.py` 的 cffdump 交叉核对因当前主机缺少外部 `/home/rinnrei/Project/23-Temp/sheng-gpu-golden-capture/tools/cffdump` 未执行；ObjC runtime 已编译并通过此前置测试，仍在既有无 IOSurface 环境断言处停止。
- **状态**：本轮没有执行 `fastboot` 或其他硬件操作。天气整机冻结是否消失必须由用户授权后用新镜像实机复测，当前仍不能宣称硬件根因闭环。

### 0-native-16k-pages-20261218. 小米平板 6S Pro（`sheng`）macOS 27.3 原生 16 KiB CPU 页表全栈迁移与 `cd88cg23-16k` 构建离线验签全过（Not run on hardware，全部本地提交未推送，2026-12-18）

- **查重（查过，没有现成 `sheng` / SM8550 macOS 27.3 实现）**：核对上游 `UniXNU/UniXNU`（`036dcadd`）、`UniXNU/UniXNU-sheng`、`UniXNU/UniXNU-sm8550-common`、`UniXNU/Adreno740`、`UniXNU/NativeMetal`、`UniXNU/DarwinBoot`、`UniXNU/LLM-Docs`、`CrossDarwin/*`、`rponeawa/*` 均无原生 16 KiB `sheng` 迁移或构建开关；参考社区 `breezeczz/UniXNU-caihong`（`d6e55af8`，SM8650 macOS 27.3）的 `BCM2837` `__ARM_16K_PG__` / `SFLAGS_GEN` / 47-bit 用户 VA + 39-bit 内核 `pt_attr` / `ROUND_TWIG` / 32 MiB `DarwinBoot` 与 `breezeczz/unixnu-xigua` 的双 4K/16K `Adreno740` CPU-SMMU 解耦设计，完整迁移记录见 [`docs/superpowers/plans/2026-12-18-sheng-native-16k-page-tables.md`](docs/superpowers/plans/2026-12-18-sheng-native-16k-page-tables.md)。
- **全仓本地提交（均保留 `backup/pre-16k-4k-baseline` 备份分支，零推送，原 4K `cd88cg22` 产物与并发未提交改动均完整保留未触碰）**：
  - `UniXNU @ 87b2f37f`：`CONFIG_XNU_NATIVE_16K`（`-DXNU_NATIVE_16K=1` 透传 `SFLAGS_GEN`、`patches/xnu-12377/native-16k-granule.patch`、`window-outside-memory-adoption.patch` `ROUND_TWIG`、`.native-16k-mode` 增量失效、`UNIXNU_CODESIGN_PAGESIZE=16384`、多行 `weak_import` 修复及子模块指针推进）；
  - `UniXNU/drivers/DarwinBoot @ 6c6709e4` 与本机双系统 `../sharkywoa-sheng-adaptive/UEFI-sheng @ 8bc44772`（AGPL-3.0 仅本机）：`BLOCK_SIZE = SIZE_32MB`、`PlaceImage`/`OutsideRanges` 16 KiB 对齐与 `ID_AA64MMFR0_EL1` 16 KiB 粒度检测（`uefi-sheng @ ec496e3f` 保持干净直接重编）；
  - `UniXNU/drivers/Adreno740 @ f98fc68f` + `NativeMetal @ d179ab2b`：CPU 分配/备份页/状态页/SMMU 页表独占承载按 `PAGE_SIZE`（16 KiB）对齐而 `ArmSmmu4K` 保持 4 KiB 硬件页；`NativeMetal` 按宿主页大小计算 `NoCopy` 对齐与 UBWC companion pin；
  - `UniXNU-sheng @ 31b4d795`（+ `porting.toml @ 4ed0262f`，`porting-record.py --base backup/pre-16k-4k-baseline` exit 0）、`ShengUfs @ 1157f089`、`QcaBluetooth @ 0c6cc456`：`[arch] page_size = 16384`、`CONFIG_XNU_NATIVE_16K=y`、`CONFIG_XNU_NATIVE_CS_HASH_CACHE=n`、`outside-kept` `0xd0000000:0x14000`、`vm_compression_limit=163840`（2.5 GiB）、移除 `cs-lazy=1`、`BootLog` 打印 `page=%uK tcr=`、全量外设驱动与 16 KiB 签名对齐。
- **`cd88cg23-16k` 端到端构建与深度离线二进制审计（全部 PASS，Not run on hardware；`/Volumes/UniXNUBuild` 已 `diskutil verifyVolume` 退出码 `0` 并干净卸载）**：
  - **16K `uefi-sheng`**：`SILICIUM_UEFI.fd`（`3,145,728 B`，SHA-256 `feac1b7f...`，LZMA FV `+0x7e030` 实证内含新版 32 MiB `DarwinBoot`）与 `UniXNU/out/flash/boot-bigwin-cd88cg23-16k-uefi-12g.img`（`1,204,224 B`，SHA-256 `0302262f...`）；
  - **16K 内核 `kernel.macho`（`143,917,056 B`，预链接 `4b5e7a64...`，封装 `807efd17...`）**：187/187 补丁 0-fuzz、20/20 驱动零未解析符号、`check-kernel-archive-flags.py` OK、段余量 **`__TEXT +7,120 B` / `__DATA +18,216 B`**；反汇编实证 `TCR_EL1_BOOT = 0x000800326519a511`（`TG0=2`/`TG1=1`/`T0SZ=17`/`T1SZ=25`）、`TTBR1 = _bootstrap_pagetables + 0x4000`、L1 `lsr #36` / L2 `lsr #25` / 32 MiB 步进、`_pmap_pt_attr_16k_kern` 存在、`_unixnu_kernel_stack_shift = 0`、`_cs_native4k_lazy = 0` 且无 `cs-lazy=1`；
  - **用户态插件与校验**：`NGPUADD2` `kernel.macho.gpuaddon`（`38,482,200 B`，449 项，SHA-256 `5ee60289...`）内 **23/23 Mach-O 全部 `codesign --verify --strict` 通过且 100% 为 `Page size=16384`**，**23/23 CDHash 全中 `kernel.macho.trustcache` Module 4（`missing=0`，含 `NativeAdrenoMetal` `c124f03e...`）**，含 6/6 CoreFP `.so`；`kernel.macho.adt` 实证 `0x240000000` / `0x8c0000000` / `0xd0000000+0x14000`；复用既有 Data UUID `9862D68A-DD4D-4E4D-B046-8CDF1A344830`（无需重做 Data / 清 `userdata`）；
  - **RAM 启动镜像（各 `210,919,424 B`，参数 `952 B <= 1000 B`，`vm_compression_limit=163840`，均嵌入新版 32 MiB `uefi-sheng`）**：
    - `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg23-16k-diag-12g.img`（SHA-256 `a5c2cdba...`）
    - `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg23-16k-acd-12g.img`（SHA-256 `69f348b0...`）
  - **外置盘更新包**：`/Volumes/12873/sharkywoa_work/macos-27-stage-cd88cg23-16k/`（`SHA256SUMS.txt` **13/13 OK**，含 `README-16K-DUALBOOT.txt` 与更新后的 `.bat` 脚本；原 `macos-27-stage-cd88cg22/` 复验 12/12 OK 未改动）。
- **⚠ `cd88cg23-16k` 回归警示（2026-12-18 复核）**：构建 `cd88cg23-16k` 时工作树存在未提交的 `gGpuHfiReady` 门控（后提交为 `c5090d0` 并已于 `72d2118` 回退），导致 `cd88cg23-16k` 镜像内的 `gpuRestart()` 永久走 fail-closed。验证 16K 下 GPU 软复位恢复前，须接回 `/Volumes/12873` 基于 `UniXNU-sheng @ 84eaf66` 重编 **`cd88cg24-16k`**；旧 4K `cd88cg22` 使用 `2a1751e` 内核，未受该回归影响。
- **下一步（待用户授权上机）**：以最新干净构建 `cd88cg24-16k` + 双系统 ~1 MiB `UEFI-sheng.img`（`8bc44772`，见最上方 `0-audit-remediation-20261218`）走 `winesp:\EFI\UniXNU\Payloads\` 标准双系统流程上机验证。

### 0-usbc-dp-external-display-20261217. 原生 USB-C DisplayPort 外接扩展屏 3 阶段全量实现并完成主机与 `arm64e` PAC vtable 验测（Not run on hardware，全部隔离 worktree 本地提交未推送，2026-12-17）

- **查重（查过，没有现成 `sheng` 实现）**：核对上游 `UniXNU/*`、`CrossDarwin/*`、`rponeawa/*` 无 SM8550/`sheng` 原生 DP 栈；架构借鉴 `breezeczz/UniXNU-caihong`（SM8650 `PadDp` / `PadExternalDisplay` / `PadPmicGlink`），全部 SM8550 寄存器基址/时钟/PHY 表/DPU 9.0 目录独立按主线 Linux（`sm8550.dtsi`、`sm8550-xiaomi-sheng.dts`、`dispcc-sm8550.c`、`dpu_9_0_sm8550.h`、`dpu_hw_{ctl,intf,sspp}.c`、`phy-qcom-qmp-combo.c`、`dp_reg.h`、`ps5169.c`、`fsa4480.c`、`pmic_glink_altmode.c`）逐项核对，设计方案见 [`docs/superpowers/plans/2026-12-17-sheng-usbc-dp-external-display.md`](docs/superpowers/plans/2026-12-17-sheng-usbc-dp-external-display.md)。
- **并行调试隔离**：全部改动位于独立 worktree，未触碰 `UniXNU-sheng/` 主检出与实机平板：
  - `UniXNU-sheng-feat-usbc-dp`（分支 `feat/usbc-dp-external-display`，基线 `3c100e7`）：
    - Phase 1 `a154310`：PMIC GLINK AltMode（owner `32780`）+ `FSA4480`（经 `AppleARMBacklight` `IOWorkLoop` 串行共享 `i2c_hub_2`、拦截 `0x11`）+ `PS5169` / QMP COM 协调 + DISPCC `AUX` + 轮询 DPTX0 AUX/DPCD/EDID + `kern.unixnu_dp_status` / `kern.unixnu_dp_ctrl`；
    - Phase 2 `f3d9303`：`ShengQmpDpTables.h`（67 条 SM8550 QMP v6 DP SERDES/TX 寄存器 + SM8550 `v5`/`v6` swing/pre-emphasis 表，存 `__DATA_CONST,__const`）+ DISPCC `DPTX0_LINK`/`PIXEL0` widebus `pclk/2` + DP 1.4 CR/EQ Link Training（速率/通道降级 + `0xe4`/`0x1b` lane-map 自动回退）+ MSA/TU/MVID/NVID + P0 硬件彩条 TPG；
    - Phase 3 `3c88df0`：`ShengDisplayStandby.{h,cpp}` 扩展 GIC SPI 83 派发 `INTF_0` VSync（bit 25）与 Underrun（bit 24，64 次风暴自屏蔽，并在外部 DP 活跃时保护共享 `MDP_CBCR` 不被 Stage 1D 门控）+ `ShengDp.cpp` SM8550 DPU 9.0 第二扫描管线（`CTL_1 + DMA4/5 + LM4/5 + PP4/5 + MERGE_3D_2 + INTF_0`，100% 避开内部 DSI `CTL_0/VIG0-1/DMA0-1/LM0-1/INTF1-2` 且不写 SM8650 才有的 `+0x700` UCSC）+ `ShengExternalDisplay.cpp`（`IOMobileFramebufferLegacy`，`isMainDisplay() == false`，`colorRemapMode = 0`，SMMU 槽位 `4..6` 零拷贝 + 槽位 `7` 缓冲/RGhA 转换、`dc cvac` PoC 清洗）+ `LegacyDisplayProbe.cpp` `/arm-io/dispext0` 挂载 + `build-gop-legacy-display-27.py` 483 槽 PAC vtable 校验与 late-init 链接。
  - `UniXNU-sheng-feat-usbc-dp/drivers/QcomDwc3`（分支 `feat/dp-altmode-hooks @ 4d6bd77`）：`gPhyMuxLock`、`gDpModeActive` 保护 `followOrientation()`、持久映射修复 `IOMemoryMap` 泄漏、导出 `qcom_ps5169_set_mode` / `qcom_qmp_set_dp_mode`（4-lane DP 切 UTMI 保持 USB 2.0 存活）。
  - `UniXNU-sheng-feat-usbc-dp/drivers/ShengUfs`（分支 `feat/dpu-8-slots @ 982cafd`）：`NativeUfs.cpp` `kDpuSlots` 由 `4` 扩至 `8`（`0..3` 内部 DSI 不动，`4..7` 外部 DP `0x18000000..0x1fffffff`，各 32 MiB 覆盖 4K60 BGRA）。
- **运行时严格门控**：全部路径受 `boot-args` **`dp=<1|2|3>`** 控制（默认未设或 `dp=0` 零映射、零线缆通信、零副作用）。
- **主机与 `arm64e` 编译验证（全部 PASS，Not run on hardware）**：
  - 主机 ASan/UBSan `-Werror`：`check-sheng-dp-host.py`（147×2）、`check-display-standby-host.py`（538×2）、`check-log-formats.py`（150）、`check-battery-host.py`（16,073+25）、`check-backlight-curve-host.py`（653,246）、`QcomDwc3/tests/ucsi_host.cpp`、`ShengUfs/tests/{check_root_path_host.py,SmmuTakeover.cpp}`、`py_compile build-gop-legacy-display-27.py`；
  - 真实 `arm64e-apple-macos27.0 -mkernel -Os -fno-c++-static-destructors -Wall -Wextra -Werror` 编译 `ShengDp.o`、`ShengDisplayStandby.o`、`ShengExternalDisplay.o`、`AppleARMBacklight.o`、`LegacyDisplayProbe.o` 全 0 告警；`llvm-objcopy` late-init 与 `legacy-display-26C5035r.json` **483/483 槽 PAC vtable 校验全过**（31 owned / 194 orig / 258 kernel）；新增 `__DATA` 合计 ~196 B（占 `+1,720 B` 余量约 11%），新增 `__TEXT` 非代码合计 ≤2.5 KiB（字符串合并后约 1.6 KiB，占 `+5,640 B` 余量约 28%）。
- **下一步**：待外置盘 `/Volumes/12873` 接回且天气排查告一段落后，合入或直接以 `UniXNU-sheng-feat-usbc-dp` 构建测试镜像，按 `dp=1`（AUX/EDID）→ `dp=2`（Link Training + TPG 彩条，直连线 4-lane 与扩展坞 2-lane+USB 双测）→ `dp=3`（macOS 原生扩展屏 `/arm-io/dispext0`）逐级实机验证。
- **`cd88dp1` 实机测试镜像与外置盘双系统更新包已完成构建与离线验签（Not run on hardware，`/Volumes/UniXNUBuild` 已验证并干净卸载，2026-12-17）**：
  - 预链接内核 `kernel.macho`（`143,949,824 B`，SHA-256 `31a7cbf3...`，已只读备份 `kernel.macho.cd88dp1-31a7cbf3`；原 `cd88cg20` 内核已只读备份 `kernel.macho.cd88cg20-6732cff1`）：真实 `build-gop-legacy-display-27.py` 确认 `ExternalDisplay: 31 owned, __ZTV20ShengExternalDisplay matches all 483 original diversities`、`USB: 299 original bindings`、`PASS: ShengUfs`，`XnuPrelink` 段布局一次通过，`NativeMetal`（`eaadda4`）CDHash `3b35e7dd...` 写入 trustcache（`True`），含 CoreFP `.so`；
  - RAM-boot 镜像（各 `210,919,424 B`，位于 `UniXNU/out/flash/`）：
    - `boot-v4-payload.bigwin-cd88dp1-acd-12g.img`（`dp=0` 基线，995 B 参数，SHA-256 `8590fab4...`）
    - `boot-v4-payload.bigwin-cd88dp1-dp1-12g.img`（`dp=1` Phase 1 AUX/EDID，1000 B 参数，SHA-256 `095f898b...`）
    - `boot-v4-payload.bigwin-cd88dp1-dp2-12g.img`（`dp=2` Phase 2 Link+TPG，1000 B 参数，SHA-256 `e890a6e4...`）
    - `boot-v4-payload.bigwin-cd88dp1-dp3-12g.img`（`dp=3` Phase 3 全量外接扩展屏，1000 B 参数，SHA-256 `7849dea5...`）
  - 双系统外置盘更新包：`/Volumes/12873/sharkywoa_work/macos-27-stage-cd88dp1/`（`SHA256SUMS.txt` 15/15 OK；含 `1-Update-MacOS-Payloads-cd88dp1.bat`、`2-Set-DP-Mode-1-EDID.bat`、`3-Set-DP-Mode-2-TPG.bat`、`4-Set-DP-Mode-3-ExtDisplay.bat`、`5-Set-DP-Mode-0-Off.bat`、`6-Fix-MacOS-Reboot-To-Menu.bat`）；`state.json` 已恢复指向 `UniXNU-sheng`，`UniXNU-sheng-feat-usbc-dp` 临时软链已清理干净。
- **`cd88dp2-16k`（原生 16 KiB 页表基线变基、适配、全量离线验签与双系统更新包完成，Not run on hardware，`/Volumes/UniXNUBuild` 已 `diskutil verifyVolume` 退出码 `0` 并与 OS 映像干净卸载，2026-12-18）**：
  - **变基与 16K 适配（全部隔离 worktree 本地提交未推送，旧 4K 基线保留于 `backup/usbc-dp-4k` / `backup/dpu-8-slots-4k`）**：
    - `UniXNU-sheng-feat-usbc-dp/drivers/ShengUfs`（`feat/dpu-8-slots @ 05f05fd`）：零冲突变基到 16K `ShengUfs @ 1157f08`（`round_page(bytes)` / `PAGE_SIZE` SMMU 表独占页对齐 + `kDpuSlots = 8`）；`drivers/QcomDwc3`（`feat/dp-altmode-hooks @ 4d6bd77`）对齐 `d4e96f3`；
    - `UniXNU-sheng-feat-usbc-dp`（`feat/usbc-dp-external-display @ 6ecd892`，`be86931`/`26fbde8`/`725e547`/`6ecd892`）：零冲突变基到最新 16K `UniXNU-sheng @ 84eaf66`（含 `31b4d79`、`72d2118`），并在 `ShengExternalDisplay.cpp` 显式引入 `<mach/vm_param.h>` 按 `max(PAGE_SIZE, 16384)` 做 64 位防溢出对齐并推进 `drivers/ShengUfs` 指针至 `05f05fd`；
    - 主机 ASan/UBSan `-Werror` 全绿：`check-sheng-dp-host.py`（147×2）、`check-display-standby-host.py`（538×2）、`check-log-formats.py`（154）、`check-gpu-power-host.py`（470+门禁）、`check-battery-host.py`（16,073+25）、`check-backlight-curve-host.py`（653,246）、`QcomDwc3/tests/ucsi_host.cpp`、`ShengUfs/tests/{check_root_path_host.py,SmmuTakeover,CompletionWait,RootCommands,RootDiagnostics,TransferPoll}`、`py_compile build-gop-legacy-display-27.py`。
  - **16K 内核与用户态离线深度审计（基线 `UniXNU @ 27810fc4` + `UniXNU-sheng-feat-usbc-dp @ 6ecd892` + `NativeMetal @ 5c460ad` + 16K `boot-bigwin-cd88cg23-16k-uefi-12g.img`）**：
    - 预链接内核 `kernel.macho`（`143,933,440 B`，预链接 SHA-256 `fccee854...`，已只读备份 `kernel.macho.cd88dp2-16k-fccee854`；payload 封装 SHA-256 `6d8308c5...`）：`check-kernel-archive-flags.py` OK、段余量 **`__TEXT +2,984 B` / `__DATA +18,088 B`**（相对 `cd88cg25-16k` `__DATA` 仅增 `128 B`）；`ExternalDisplay: 31 owned, __ZTV20ShengExternalDisplay matches all 483 original diversities`、`USB: 299 original bindings`、`PASS: ShengUfs`；反汇编实证 `_cs_text_fixup_hash` 调用 `_ml_timebase_user_scaled`、`GpuPowerProbe.o` `gpuRestart` 含 `0` 处 `gGpuHfiReady` 引用、含 `_pmap_pt_attr_16k_kern` 与 `page=%uK tcr=` 且无 `cs-lazy=1`；
    - `NGPUADD2` `kernel.macho.gpuaddon`（`38,482,200 B`，449 项，SHA-256 `14185f10...`）：**23/23 Mach-O `codesign --verify --strict` 通过、23/23 `Page size=16384`、23/23 CDHash 命中 `kernel.macho.trustcache`（`missing_tc=0`，含 `NativeAdrenoMetal` `9c18cccb2a014255f12b19959c4dd334e7bbdc29`）、6/6 CoreFP `.so`**；`kernel.macho.adt` 实证 `0x240000000` / `0x8c0000000` / `0xd0000000+0x14000`；
    - 备档 RAM 镜像（各 `210,919,424 B`，位于 `UniXNU/out/flash/`）：`boot-v4-payload.bigwin-cd88dp2-16k-{acd,diag,dp1,dp2,dp3}-12g.img`（`acd`/`diag` `995 B`，`dp1`/`dp2`/`dp3` `1000 B`）；
    - **外置盘双系统更新包**：`/Volumes/12873/sharkywoa_work/macos-27-stage-cd88dp2-16k/`（`SHA256SUMS.txt` **16/16 OK**；含 `1-Update-MacOS-Payloads-cd88dp2-16k.bat`、`2..5-Set-DP-Mode-{1,2,3,0}*.bat`、`6-Restore-PreDiag-Args.bat`、`README-DP-16K.txt`；既有 `macos-27-stage-cd88cg25-16k/` 复验 15/15 OK 未改）；`state.json` 已恢复指向 `UniXNU-sheng`，`UniXNU-sheng-feat-usbc-dp` 临时软链与策略副本已清理干净。
  - **下一步（待用户安全推出 `/Volumes/12873` 在 Windows 11 更新 `winesp`）**：在平板已刷 16K `UEFI-sheng @ 8bc44772` 的基础上，于 Windows 11 管理员运行 `1-Update-MacOS-Payloads-cd88dp2-16k.bat` + `2-Set-DP-Mode-1-EDID.bat`，重启进 macOS 27.3 实测 `dp=1`（`sysctl kern.unixnu_dp_status`）→ `dp=2`（`kern.unixnu_dp_ctrl=4` 彩条）→ `dp=3`（`/arm-io/dispext0` 原生扩展屏）。

### 0-weather-freeze-20261217. 天气 App 触发整机冻结后自动重启进引导菜单：**未解决**，cd88cg19 的两处修复实机无效（On hardware，2026-12-17）

- 详细记录、证据和对照测试矩阵：[`docs/issues/2026-12-17-weather-vfx-freeze-reset.md`](docs/issues/2026-12-17-weather-vfx-freeze-reset.md)。原始证据在 `UniXNU/out/boot-logs/weather-20261217/`（不入库）。
- **cd88cg19 已上机**：打开天气约 5–12 秒后整机冻结，当天至少 10 次。`NativeMetal 2df79b9` 与 `UniXNU-sheng b58c19e` 没有解决问题，下一节第 1 条原来的"根因闭环"作废。
- **目前能确定的**：
  - 必须真的执行着色器才会触发；冻结时没有计算任务，在途的是天气 VFX 场景的渲染批次（1572×960 主场景或 252×96 城市卡片，还分不清是哪个）。
  - 不是瞬时硬复位：整机在 2 秒内失去响应，约 40–50 秒后才自动重启。
  - 实机确认 `uefi-watchdog=0` 时，复位后进 UEFI 菜单，不再被拉进 fastboot。触发复位的机制未查明。
- **最新一组对照（17:44 / 17:50，同一次启动只差一个开关）**：跳过 3500 字以上的批次就正常，不跳过就冻结。这类批次绝大多数是 252×96 城市卡片加逐级缩小到 15×6 的模糊。两边各只有一次，且与更早在途的小批次对不上，还不能当作根因。
- **内核侧先查挂起检测线程**：`nativeAdrenoHangcheck()` 在 GPU 卡住约 1–2.5 秒后读 GX 寄存器、做 `snapshot()`、再 `gpuRestart()`，打印之前冻结就不会留下日志。Gemini 方案的 N1、N3、K4a 已被实机记录否定，K3 可能性低，**不要按 K4a 改**。
- **下一步**：Gemini 会话按文档的 C1a–C4 做不重编的对照测试（每次先得到用户同意），Claude 复核；之后再出只改内核的诊断镜像。`scripts/nm-hang-probe` 是 C3、C4 用的探针。

### 0-cd88cg19-unified-20261217. 整合版 `cd88cg19` + 硬化版 `UEFI-sheng 2ef552a` 全量落地并完成离线审计（构建时的离线记录；cd88cg19 已于 2026-12-17 上机，天气冻结未解决，见上一节；全部本地提交；仅 `UEFI-sheng 2ef552a` 经授权推 fork CI，2026-12-17）

- **本轮前已上机实测通过的 `cd88cg18` + `64e3bc7` / `819961e` 结论（On hardware PASS，7/8 项实测通过）**：
  - 物理内存 `hw.memsize = hw.memsize_usable = 11,259,899,904 B`（**`10.487 GiB`**，`+690.9 MiB`，`389,707` outside pages 0 refused，Windows 11 保持 `10.7 GiB`）；
  - Apple Music 歌词页彩色条纹彻底消失（`NativeMetal a883938`）；CoreFP 6/6 `.so` 自动打包加载（`unixnu-corefp-helper` 40 MB RSS，14/14 `rc=0x0`）；
  - `/Library/Apple` 内核期实目录化为 `restricted` 真目录，`Command Line Tools for Xcode 27.3` 端到端安装成功；
  - 相册 iCloud 同步恢复正常（`AKS in=-6 -> rc=0x0`，`dasd` `Class C unlocked`，`cloudphotod` 正常下载，`mediaanalysisd` 跑通初次图库分析）；
  - 触控板三指左右切屏恢复正常；小米磁吸键盘 UEFI 菜单首次上机通过且正常移交 macOS。
- **本轮新增合入并经独立验测通过的全部改动（整合打包进 `cd88cg19`，Not run on hardware）**：
  1. **天气 App 黑屏硬重启的两处加固（Stage-1 `NativeMetal` + Stage-2 `UniXNU-sheng`；原写"根因闭环"，上机后证实未解决，见 `0-weather-freeze-20261217`）**：
     - 实机复核 3/3 确定性瞬时非 panic 硬复位（`SHLOG001 state=2`）并解码平板 `Weather` 崩溃前编译的 45 个 `.nmir3`；
     - **Stage-1（`NativeMetal` `2df79b9` + `59830b0` + `8368110`）**：对 `load_global` 无条件去 `ACCESS_CAN_SPECULATE`、默认去 `ACCESS_CAN_REORDER`（4 个 metallib 586 个着色器 `preamble_ldg=0`），缓存版本升至 **`air-to-nir-v116`** 自动失效旧 `.nmir3`；Render/Compute 首次提交强制绑定 `SP_{GFX,CS}_BINDLESS_BASE[2]/[3]`（永久保留全零槽位 0）；`gpuResourceID` 失败统一回退 `MTLResourceID{0}`；
     - **Stage-2（`UniXNU-sheng @ b58c19e`）**：`GpuIfpc.h` + `GpuPowerProbe.cpp` 增加 32 位 IRQ 安全自旋引用计数 `KEEPALIVE`、`ringRead()`/非 WPTR `ringWrite()` IFPC 门控（无法唤醒则 fail-closed 零裸 GX 访问）、禁止活 GMU+IFPC/ACD 下触发非 GMU `A740_RBBM_SW_RESET_CMD`、移除 `restoreIfpc()`、全部 `IOLog` 改字面量过 `check-log-formats.py`（444 项 ASan/UBSan/TSan PASS，净 `-8 B __DATA`）。
  2. **Apple Music 多 `trun` fMP4 静音根治（`UniXNU @ e202f359`）**：
     - 定位第一首多 `trun` 曲目 `dataOffset` 被后 `trun` 覆盖致 AAC 帧截断报 `'bada'` 与 0.5 s 自动冲刷循环；重构 `parseFmp4MediaSegment` 为 `Moof -> Traf -> Trun` 独立偏移 + 单曲 4 槽 LRU 密钥缓存 + `AVSampleBufferAudioRendererFlushTimeKey` 与防死循环熔断器（`test_music_bridge.py` 9/9 ASan/UBSan + `arm64e` PASS）。
  3. **方案 B — 内核 VFS 虚拟卷组 `owner-vg-vfs=1`（默认 `0`，`UniXNU @ 0f479bc1` + 工作区 `d3af173`）**：
     - `macos-owner-volume-group-vfs.patch`（0-fuzz 叠入 186 补丁栈，真实 `arm64e` 编译 0 告警，仅 `+8 B __DATA,__bss`）：60-bit 幂等无碰撞 inode 命名空间（`sys_base` 原生 `0x0FFFFFFF` 原样保留、`sys_top` 非根 `0x0FFFFFFE|low`、Data 根 `0x0FFFFFFF00000002`）、统一 `data_fsid` 同时保留 `REALDEVID/REALFSID/FSOPT_RETURN_REALDEV`、零嵌套 `mnt_rwlock` 安全跨卷 `native_vg_vget()`（先 `vfs_unbusy(mp)` 再 `mount_list_lock`/`vfs_busy(target)`）、任意成员卸载即清零、合并单条 `vfs.owner_vg_vfs` `SYSCTL_PROC`；主机 ASan/UBSan 4/4 PASS + `scripts/verify-vg-vfs-live.py` 在真机 Mac `82/82` PASS。
  4. **v2 性能方案 Wave 1 全面合入**：
     - **`NativeMetal @ 8368110`**：以 `backup/pre-pr74-75-7a795cc` 备份后干净重放到 `upstream/main @ 9ab2d5a`（合入上游 **PR #74** `wave128`/LICM/`ARGBUF_TP_PTR`/`air_imageblock`/`_gpuUboStageBo`/无锁 `prepare_batch_impl`/`PRI 48R` + **PR #75** 桌面 120 Hz `finishExternalUpdate` `PRI 79R`/`<32K px` `TILE6_3`/`heap_root_idle`，确认保留 A740 12 槽 LRZ / `1x SYSMEM` / UCHE clean-only 与全部 4 项本地提交），补 4 处 `emitter.cpp` `-Wmissing-field-initializers` 修复；`macmini` 全套复审 PASS（`verify_schemas`、`test_air_v6_unit` 46/46、`pm4_a740_test`、`metal-plan` 51/51、`native-metal-v2-ffi` 43/43、`nmv2_objc_runtime_test` 52/53）。
     - **`Adreno740 PR #38`（`UniXNU/drivers/Adreno740 @ cbd0dca`，子模块指针 `UniXNU @ ddeb9ed3`）**：`observeStreamsChecked()` 瞬态 SMMU `StateMismatch` 重试（ASan/UBSan `test_vm`/`test_submit` PASS）。
     - **`UniXNU-sheng @ 17479df`（Wave 1B 桌面高频调度）**：时间分桶 64 ms `ShengGpuAnimWindow` + `highRateAnim`/`over8`/`fence_miss` GPU 升频（L6/L7）+ 活跃动画暂停 IFPC + `kDcvsColdWakeReadyBit` 门控 50 µs 冷唤醒跳频 + 250 ms `uiDeadlineBoost`（1st-tick 绕过 `bright_save=3`/EWMA + 兄弟 P 核 ≥58% 温热），并迁出 `ucStress` 静态数组净释放 **`-1,549 B __DATA`**（全部主机测试 + `check-log-formats.py` 133/133 PASS）。
     - **工作区测试编排套件（`.` `@ d103229`）**：落盘 `docs/superpowers/plans/2026-12-17-sheng-perf-suite-desktop-cp2077-30fps-ecosystem-plan.md`、新建 `scripts/perf-suite/{sheng_perf_suite.py,desktop_interaction_bench.js,analyze_run.py,eco_probe.py}`、升级双档/环境隔离 `cp2077_*` 与 `nm_gpubench.mm` 3 项微测（本机 M5 10/10 PASS），`scripts/tests/` 69/69 PASS。
  5. **硬化版小米磁吸键盘 UEFI 驱动（`../sharkywoa-sheng-adaptive/UEFI-sheng` `feat/macos-win11-dualboot @ 2ef552a`，已过 CI `49963267491` `5m8s`）**：
     - 永不置位且显式清零 `RSC_DRV_IRQ_ENABLE` bit 2（根除 macOS `AdspProbe` SPI 5 电平中断风暴）、TCS 2 空闲等待 + 19.2 MHz XO CDC 20 µs 稳定延时 + 菜单先渲染后探键盘 + GENI 先静默中止再配时钟；
     - 已下载并 FV 校验：`builds/dualboot-macos-win11-2ef552a/uefi-sheng-artifacts/out_uefi/UEFI-sheng.img`（`1,085,440 B`，SHA-256 `a86fbf5218bda8b50657709c1b0420c77154f1129735d11065f02f244287fffd`）与 `UEFI-sheng-test.img`（`1,093,632 B`，SHA-256 `f1ca2326aa671493c14a2d12861b3369de4cd9cb2bc39e7dacfc404e51e2ff4d`）。
- **`cd88cg19` 产物与离线审计（Not run on hardware；`/Volumes/UniXNUBuild` 已验证并干净卸载）**：
  - 内核 `kernel.macho`（`143,933,440 B`，原 SHA-256 `14fc9ebb...`，封装 SHA-256 `402ba03f...`，已只读备份 `kernel.macho.cd88cg18-83058390`）：**`__TEXT +5,792 B`、`__DATA +1,720 B`**，`check-kernel-archive-flags.py` OK；
  - `payload.cd88cg19-base.img`：精确 `200 MiB`（`209,715,200 B`，余 `4,323,328 B` 空闲）；`NGPUADD2` `kernel.macho.gpuaddon`（`38,626,416 B`，449 项，SHA-256 `e5826598...`，含 `NativeMetal 8368110` CDHash `90496f7d...`、`libunixnu_music_bridge.dylib` CDHash `1d6ac1e7...`、`sheng-session-restorer` `7174ac2a...`、6/6 CoreFP `.so`）；trustcache `23/23` 全中（`missing=0`）；
  - RAM 启动镜像（各 `210,919,424 B`）：
    - `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg19-safe-12g.img`（SHA-256 `4fe52fba...`，985 B 参数）；
    - `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg19-acd-12g.img`（SHA-256 `9a81ae17...`，995 B 参数）；
    - `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg19-safe-vg-12g.img`（SHA-256 `51e97d40...`，1000 B 参数，单变量 `owner-vg-vfs=1`）；
  - 双系统外置盘更新包：`/Volumes/12873/sharkywoa_work/macos-27-stage-cd88cg19/`（`SHA256SUMS.txt` 13/13 OK；3 份扁平 `goto` CRLF 脚本 `1-Update-MacOS-Payloads-cd88cg19.bat`、`2-Enable-OwnerVgVfs-1.bat`、`3-Disable-OwnerVgVfs-0.bat`）。

### 0-macos27-seven-fixes-20261216. 7 项 macOS 27.3 日用永久修复全部落地并独立主机验测通过（Not run on hardware，全部本地提交未推送，2026-12-16）

- **查重（查过，没有）**：`UniXNU/NativeMetal`（含 `upstream/main @ aaaa1f9`）、`UniXNU/UniXNU`、`UniXNU/UniXNU-sheng`、`UniXNU/AppleKeyStoreState`（含 PR #1/#2）与 `UniXNU/LLM-Docs` 均检索确认无现成修复。
- **7 项根因、改动与主机验证证据（均经独立复审与主机测试通过，全部 `Not run on hardware`）**：
  1. **三指左右切屏容错与自动复位（`UniXNU` `f168888d`）**：
     - **实机根因**：全新 `data-reset=2` 首次进桌面时 `Dock` 早于 `ByHost/.GlobalPreferences` 写入启动，导致 `SpaceSwapSystemGesture` 仅注册 `eventSource: touch`（缺 `trackpad`）；实机 `killall Dock` 后立即恢复为 `trackpadAndTouch`。
     - **改动**：`UniXNU/scripts/session-restorer/{SessionRestoreCore.h,sheng-session-restorer.m}` 新增纯 C 可测策略 `sr_trackpad_gesture_plan()` 与 `sr_run_trackpad_gesture_heal()`：仅在手势键缺失时补写默认值 `2`（绝不覆盖用户显式配置的 `0`/`1`）、发分布式通知、监听手势变更通知（零轮询、零 TCC、保持 `-Wl,-no_inits`），在 `Dock` 早于手势偏好启动时执行带防循环守卫（按 `sessionKey + dockPid`）的单次安全 `Dock` 复位，并新增 `--repair-trackpad-gestures` 手动复位入口与 `--status` 遥测。
     - **验证**：`python3 UniXNU/scripts/check-session-restorer-runtime-host.py` 退出码 `0`（`184/184` + `145/145` ASan/UBSan `-Werror`、`arm64e CDHash=d7dfc537c149356311f086b0cdcc3ca94874bbf2`）。
  2. **Apple Music 歌词页彩色条纹花屏（`NativeMetal` `a883938`）**：
     - **根因**：`bd92010` 对 `MTLHeap` 中仅计算（`!isRt && isStorage`）纹理启用 `NM_LAYOUT_UBWC_4`，叠加 `31a23c6` 重叠别名范围跳过 CPU `0xFF` flag 初始化且 `batch_builder.rs` GPU flag 清洗仅覆盖 `isRt` 渲染附件；`MediaCoreUI` 调用 `MPSImageGaussianBlur` 时 7 张 `RGBA16Float` 中间纹理在同 CB 内 `makeAliasable` 复用，使 `T4`（`0x05000`）/ `T7`（`0x0A000`）的 UBWC flag 平面落进 `T1` 原始 FP16 像素区，经 `stib`/`sam` 误解为压缩头并在 16× 放大与 3D LUT 扭曲后形成霓虹彩虹等值条纹。现网 `1c59d40` 可直接用 `NATIVE_METAL_DISABLE_HEAP_CS_ONLY_UBWC=1` 免重编复验。
     - **改动**：`NativeAdrenoMetalV2.mm` 新增 `nm_v2_heap_cs_only_ubwc_allowed()` 默认 `NO`，使计算专用 `MTLHeap` 纹理回退 `NM_LAYOUT_TILED_6_3`（保留 `isRt` 堆纹理 `UBWC_4` 及 `NATIVE_METAL_DISABLE_HEAP_CS_ONLY_UBWC=0` 显式开关）；`nmv2_objc_runtime_test.mm` 补 `test_heap_cs_only_tiled63_mps_aliasing_and_opt_in`。
     - **验证（`macmini`）**：`-O2 -fno-exceptions -fno-objc-exceptions -Werror` 编译通过且零异常 stub；`nmv2_objc_runtime_test` 新旧堆/UBWC/深度测试全绿。
  3. **CoreFP `.so` 本地构建默认打包（工作区 `scripts/build-image-variants.sh`）**：
     - **改动**：`scripts/build-image-variants.sh` 在存在 `UniXNU/.cache/corefp/libCoreFP.so` 时默认自动导出 `UNIXNU_COREFP_LOCAL_DIR`（支持 `UNIXNU_INCLUDE_COREFP=0` 退出、`=1` 缺失即报错、显式覆盖与 `:A` 路径解析；`scripts/build-nm-image.sh` 保留为纯 NativeMetal A/B 基线未改）；新增 `scripts/tests/test_build_image_variants_corefp.py`。
     - **验证**：`zsh -n scripts/build-image-variants.sh` OK；`unittest` `9/9` PASS。
  4. **Command Line Tools `/Library/Apple` 内核期永久实目录化（`UniXNU` `7640e07f`）**：
     - **根因**：`data.dbr` 将 `/Library/Apple` 设为指向只读根卷的符号链接，导致 PackageKit 建不出安装沙箱报 `PKInstallErrorDomain Code=100`；直接打进 `data.dbr` 会膨胀 ~53 MB 超出 200 MiB `payload.img` 上限。
     - **改动**：新增 `UniXNU/profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-materialize-library-apple.patch`（接入 `patches/xnu/series`，在 `native_owner_macos_data_prepare()` 经 `vfs_context_kernel()` 运行于 `launchd` 启动之前，绕开用户态 SIP 而不改 `SECURITY_READ_ONLY_LATE csr_config`）：若已是真目录则立即跳过；若是符号链接则无递归 `kalloc_data` BFS 将 `/System/Library/Templates/Data/Library/Apple` 完整复制到 `Apple.copy`（保留内部符号链接、`uid/gid/mode`、`com.apple.rootless` xattr、脱壳 `UF_COMPRESSED`、自底向上设 `SF_RESTRICTED`），`RENAME_SWAP` 原子切换，失败自动回滚保留原链接；支持 `materialize-library-apple=0` 关闭；**`__DATA = 0 B`**、**`__TEXT,__cstring = 0 B`**、`__TEXT,__text = 4,424 B`、`payload.img` `+0 B`。新增 `UniXNU/tests/macos/test_materialize_library_apple.py`。
     - **验证**：全量 185 个 XNU 补丁（含 35 个 `kern_exec.c`、10 个 `vfs_syscalls.c`）在原版 `xnu-12377.121.6` 零 fuzz 干净打上；`arm64e -O2 -Weverything -Werror` 0 告警；`test_materialize_library_apple.py` `3/3`（ASan/UBSan + 真 `renamex_np(RENAME_SWAP)` + 10 路故障注入回滚）与 `test_macos27_*.py` `14/14` PASS。
  5. **`Weather.app` / `VFX.framework` 缺失特性补齐（`NativeMetal` `2284059` + `a883938`）**：
     - **AIR-to-NIR（`2284059`）**：实现 `air.amplification_id`（`0`）与 `air.amplification_count`（`1`），并补齐扫描 599 个 `VFX.framework` 着色器发现的另两处真实阻塞（图形阶段 `DeviceBuffer == nullptr` via `nir_get_ssbo_size`/`resinfo.b`，以及指针期望值 `air.atomic.{global,local}.cmpxchg.weak.i32` + 写权限提升）；`VFX` 17/17 `amp_id`（含 `custom_mesh_vert`）、`WeatherUI` 26/26、`WeatherMaps` 11/11、`ForegroundEffectShaders` 5/5 全部编出合法 A740 IR3。
     - **多级 mip `NM_LAYOUT_TILED_6_3` 深度/模板（`a883938`）**：严格对齐 Mesa `85fda3b36405` `fd6_layout.c`/`fd6_view.cc`（`tile_all = true`、`A6XX_TEX_MEMOBJ_3_TILE_ALL`、`MIPLVLS`、`D32F_S8` 独立 S8 mip 金字塔、`mips == 1` 逐位一致；GMEM/SYSMEM 按 mip/slice 拆分 `D32F` + `X32_Stencil8` 附着；LRZ 槽位按 `stride_bytes` 隔离；覆盖 `MTLHeap`/视图/blit/`replaceRegion:`）。
     - **验证（`macmini`，Rust 1.99.1）**：`test_corpus_parse`（649 VFX + 42 Weather）、`test_air_v6_unit`（ASan/UBSan）、C11 头文件、`verify_schemas.py`、`pm4_a740_test`（ASan/UBSan）、`metal-plan` `50/50`、`native-metal-v2-ffi` `40/43`（0 新增回归，仅存量 3 项）、`nmv2_objc_runtime_test` 全绿。
  6. **双系统统一 `UEFI-sheng` 下 macOS 物理内存恢复（`../sharkywoa-sheng-adaptive/UEFI-sheng` `feat/macos-win11-dualboot @ 64e3bc7`，AGPL-3.0 仅限本机个人构建、绝不提上游 PR）**：
     - **实机根因（0 B 误差）**：实机 `hw.memsize = 10,569,191,424 B`（`9.843 GiB`）比旧单系统 reclaim UEFI（`11,232,112,640 B` = `10.461 GiB` / 十进制 `11.23 GB`）少 **`632.2 MiB`**，系 `SharkyWoA/UEFI-sheng/Library/MemoryMapLib/MemoryMapLib.c` 低端三处裁切（`0xE7CB0000..0x100000000`、256 MiB `Kernel`、PR #11 Demura/DBI/rmtfs），外加 `darwinboot-memory-outside` 16 槽被已排除的 `0x880000000` 占去 1 槽、以及无 ramdisk 独立启 `UEFI-sheng.img` 时 `DarwinBoot.c:1282` 误关 `OutsideBootServices`（`-134 MiB`）。
     - **改动（方案 A，Windows 11 零改动）**：`MemoryMapLib.c` 保持逐字节不变（Windows 11 `10.7 GiB` 与 8/12/16/24 GiB 动态适配不受任何影响）；仅在 `ThirdParty/DarwinBootPkg/Driver/{LoaderInputs.h,DarwinBoot.c}` 增加基于实时 ABL FDT 裁剪的 `DarwinReleaseOutsideShengFdtReclaim()`（开关 `outside-fdt-reclaim=0`）、`DarwinAdtFindOutsideKept()` 预过滤与 `DarwinAllowOutsideBootServices()` 修复；主机流水线仿真 `10.43–10.46 GiB`（`+656..688 MiB`）。
     - **验证**：`tests/test_darwinboot_reclaim_host.py`（ASan/UBSan 8 组全过）、`tests/test_memory_map_host.py`、`test_sharky_menu_host.c` 12/12 与 EDK2 AArch64 ELF / CLANGPDB COFF 编译（`-O2 -Wall -Wextra -Werror`）全绿。
  7. **相册一直卡在 “Syncing with iCloud” 永久修复（`AppleKeyStoreState` `d7e4541`、`UniXNU` `e6fb70c9`、`UniXNU-sheng` `74ab5d6`）**：
     - **实机根因**：`dasd` 启动查 `MKBGetDeviceLockStateInfo(@{"DeviceHandle": @(6)})`（`MobileKeyBag` 取反为 `AKSHandle.systemKeychain = -6`），但 `AppleKeyStoreState` `isPerUserBag()` 判 `bag < -3` 误将其当用户 keybag 返回 `kIOReturnNotFound`，导致 `dasd` 永久停在 `classCLocked == 1`，以 `Decision: AMNP` 拒绝全部 `cloudphotod` / `CloudKit.SyncEngine` / `photolibraryd` / `BiomeStorage` `ClassC` 后台任务。
     - **改动**：`NativeKeyStoreEvents.cpp` 放行 `kSystemKeychainHandle = -6`（继续保持 `-4/-5/-7/-501` 返回 `kIOReturnNotFound`，不破坏 `LocalAuthentication` 密码验证），`UniXNU-sheng/package/KeyStoreProbe.cpp` 对齐 `user_calls` 过滤（`__DATA +0 B`），补单测。
     - **验证**：`test_closed_boundary.py` 与 `check-aks-diag-export-host.py` ASan/UBSan `-Werror` 全绿；`__DATA +0 B`。
- **下一步（每步均须用户当次同意）**：
  1. **`cd88cg18` 构建与离线审计已完成（2026-12-16 21:50，Not run on hardware）**：
     - **内核**：原始 `kernel.macho` SHA-256 `830583902e6e70d2fa96291d57601de98b542fab438cb12c74ea0e99f705db12`，封装载荷内核 SHA-256 `26d2100d6780a95d9765f9484876240d8377c852357e5f778ccc6db480de98ca`（`143,917,056 B`）；`kernel-segment-slack.py` **`__TEXT` `+5,928 B`、`__DATA` `+120 B`（与 `cd88cg16` 逐字节持平）**；`check-kernel-archive-flags.py` OK；含 `materialize-library-apple` 字符串；旧 `cd88cg17` 内核已只读备份为 `kernel.macho.cd88cg17-5981ac66`。
     - **载荷与启动镜像**：`build-image-variants.sh` 自动打包 6/6 CoreFP `.so` 进 `NGPUADD2`（`38,166,280 B`，422 项，SHA-256 `1a9f0cdec47b48d670e51e1c34a61fe39f350a87dce5aa1ece8146ae72b62241`）；`payload.cd88cg18-base.img` 仍为 200 MiB（`209,715,200 B`，余 `4,800,512 B` 空闲）；trustcache `22/22` 全中（`missing=0`，含 `NativeAdrenoMetal` `ddae493f1f6626d0c5ad632d1f232a16cb040943` 与 `sheng-session-restorer` `d7dfc537c149356311f086b0cdcc3ca94874bbf2`）；RAM 启动镜像：
       - `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg18-safe-12g.img`（`210,919,424 B`，SHA-256 `f0f405541a87543e5ace50c6eb6fde693244a30a92c072f2b1dc1b298ac7de4e`，参数 `985` 字符）；
       - `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg18-acd-12g.img`（`210,919,424 B`，SHA-256 `d168f7579102ec36a788ff09e864f6d360c53133f9519cd9e456d12618791936`，参数 `995` 字符）。
     - **双系统免清盘更新包**：已导出至外置盘 `/Volumes/12873/sharkywoa_work/macos-27-stage-cd88cg18/`（9/9 `SHA256SUMS.txt` 校验 OK；`1-Update-MacOS-Payloads-cd88cg18.bat` 仅更新 `S:\EFI\UniXNU\Payloads\`，保留已去掉 `data-reset=2` 的持久化 `unixnu.toml` 与 Windows 11）。构建盘已通过 `diskutil verifyVolume` 并与 OS 映像一并干净卸载。
  2. **`UEFI-sheng` `64e3bc7` 云端 CI 已通过并下载审计（2026-12-16 23:21，经用户批准推送 `feat/macos-win11-dualboot`；Windows 11 已上机确认 `10.7 GiB`）**：
     - CI Run：`49830193293`（`success`，`3m52s`）；
     - 静默日常版：`../sharkywoa-sheng-adaptive/builds/dualboot-macos-win11-64e3bc7/uefi-sheng-artifacts/out_uefi/UEFI-sheng.img`（`1,081,344 B`，SHA-256 `4e41acb5d965841666550c16302d416bd63ef4ce817f2979a03764e562555d41`，Android bootimg v4）；
     - 诊断日志版：`../sharkywoa-sheng-adaptive/builds/dualboot-macos-win11-64e3bc7/uefi-sheng-artifacts/out_uefi/UEFI-sheng-test.img`（`1,085,440 B`，SHA-256 `cf2b43e083e7edfac4d697a64fbc1ca6d4353eafb0ff1a09d4f7f16425388754`）；
     - 离线解包 FV 已核实含 `outside-fdt-reclaim=0`、`darwinboot-memory-outside-kept` 与 `fdt-reclaim=` 字符串。
  3. **2026-12-17 00:44 实机只读核查结论**：
     - 00:34 单次 `fastboot boot UEFI-sheng.img (64e3bc7)` 先验证 Windows 11（实机任务管理器确认 `10.7 GiB` 正常）后重启进 macOS，已回落至 `boot_a` 旧版 `d834f74`（`/chosen/darwinboot-memory-outside` 第 16 项仍为 `0x0880000000+0x38700000`，`hw.memsize = 9.843 GiB`；且在主机用真实 `kernel.macho.adt` 实测 `64e3bc7` 的 `DarwinAdtFindOutsideKept()` 准确返回 `[0] 0xd0000000+0x11000` 与 `[1] 0x880000000+0x280000000`，排除代码失效）。
     - 同次 macOS 启动加载的 `winesp:\EFI\UniXNU\Payloads\kernel.macho.gpuaddon` 仍为旧版 `17,815,368 B`（415 项、`1c59d40`、`libCoreFP.so` 缺失致 `MusicBridge` 回退 8 kHz 静音占位流），证实旧载荷尚未覆盖成功。已加固外置盘 `1-Update-MacOS-Payloads-cd88cg18.bat`（清属性、显式校验 `kernel.macho.gpuaddon == 38166280` 字节与 `wn8030_mcu.bin == 82524` 字节后再提示 `[SUCCESS]`）。
  4. **Item 8 — 小米磁吸键盘（Nanosic WN8030，`QUP2 SE1 0x00884000`）UEFI 启动菜单驱动（`../sharkywoa-sheng-adaptive/UEFI-sheng` `feat/macos-win11-dualboot @ 819961e`，本地提交未推送，Not run on hardware）**：
     - **架构与硬件安全**：零 libc / 零堆裸机轮询驱动 `Include/ShengWn8030Kbd.h` + `Include/ShengAutoBoot.c` + `Include/SharkyBootMenu.h`，复核 `MemoryMapLib.c` 已映射全部 5 块 MMIO（未改 `MemoryMapLib.c`），使用 `cmd-db` 直接 4 字节对齐读 + RPMh active TCS 2（不与 `ShengPcie0Dxe` TCS 0 冲突）+ GCC `QUP2 SE1` 19.2 MHz DFS + TLMM（先读霍尔 `GPIO 171/172` 无键盘 0 ms 跳过、`GPIO 62` 仅 `RAW_STATUS_EN=1`/`INTR_ENABLE=0` 不触发 GIC SPI 208）+ 纯 FIFO GENI I2C 轮询（**0 次 `apps_smmu` 访问**）。运行时从 ESP `\EFI\SharkyWoA\wn8030_mcu.bin`（回退 `\EFI\UniXNU\wn8030_mcu.bin`）动态加载并校验 `NANO IC` 头与校验和，仓库零专有固件。进任何系统（Windows 11 / macOS / HyperOS / Fastboot / 关机）或任一步失败均无条件执行 `ShengWn8030Shutdown()` 冷复位还原；无菜单自动启动 0 ms 跳过；底部快捷键提示按 `KeyboardReady` 在键鼠/音量键两套提示间自适应切换。
     - **主机与交叉编译验证（经独立复审 `Not run on hardware`）**：与 `UniXNU-sheng/package/Wn8030.c` 在本地 `MCU_Upgrade.bin`（`82,524 B`）上做线协议差分比对逐字节一致（`DIFF_PARITY_OK`）；`tests/test_wn8030_uefi_host.py`（ASan/UBSan + `aarch64-unknown-none-elf` & `aarch64-unknown-windows-msvc` `-O2 -Wall -Wextra -Werror` 零意外未定义符号）、全量 `ShengAutoBoot.c` 对 `Mu_Basecore` 交叉编译（新函数栈帧 ≤ 1024 B 零 `__chkstk`）、`test_memory_map_host.py`、`test_darwinboot_reclaim_host.py` 与 `test_sharky_menu_host.c` 12/12 全绿。
     - **外置盘部署**：已将本地 `MCU_Upgrade.bin` 复制到外置盘 `/Volumes/12873/sharkywoa_work/macos-27-stage-cd88cg18/EFI/SharkyWoA/wn8030_mcu.bin`（`82,524 B`，不入任何 git 仓库），并集成进 `1-Update-MacOS-Payloads-cd88cg18.bat` 与独立脚本 `2-Install-WN8030-Keyboard-Firmware.bat`。
     - **云端 CI 已通过并下载审计（2026-12-17 08:13，经用户批准推送 `feat/macos-win11-dualboot`，Not run on hardware）**：
       - CI Run：`49938367158`（`success`，`4m12s`）；
       - 静默日常版：`../sharkywoa-sheng-adaptive/builds/dualboot-macos-win11-819961e/uefi-sheng-artifacts/out_uefi/UEFI-sheng.img`（`1,085,440 B`，SHA-256 `e5da529420a0f16fd5b10796fe5c5bc6d075c88e2daf01c6047cf2460c4d7d8b`，Android bootimg v4）；
       - 诊断日志版：`../sharkywoa-sheng-adaptive/builds/dualboot-macos-win11-819961e/uefi-sheng-artifacts/out_uefi/UEFI-sheng-test.img`（`1,093,632 B`，SHA-256 `de16232a80f153ba20e38d7917e569f88125ec95a2725af6dc43d2272d112f1c`）；
       - 两份 FV 解包核对均同时包含 `64e3bc7`（`outside-fdt-reclaim=0` / `darwinboot-memory-outside-kept` / `fdt-reclaim=`）与 `819961e` WN8030（`\EFI\SharkyWoA\wn8030_mcu.bin` / `NANO IC` / `[WN8030] init=` / `[WN8030] shutdown:` / 自适应中英文快捷键提示）。
  5. **待用户执行的下一步（每步 `fastboot` 须当次同意）**：① 在 Windows 11 插入外置盘 `12873` 以管理员运行 `1-Update-MacOS-Payloads-cd88cg18.bat` 同步 `cd88cg18` 载荷（`38166280 B`）与 `wn8030_mcu.bin`（`82524 B`）；② 进 fastboot 后经用户当次同意单次内存启动 `UEFI-sheng.img`（`819961e`，或带 `[WN8030]` 屏幕日志的 `UEFI-sheng-test.img`），现场验收磁吸键盘菜单 + macOS 27.3 全部 7 项修复 + Windows 11 交接，全部通过后再考虑刷入 `boot_a`。

### 0-todo-dualboot-power-and-autologon-20261216. 待办 TODO：macOS 关机/重启 `sdam48` fastboot 陷阱 & Windows 镜像双登录项（已定位，待修，2026-12-16）

- **TODO 1 — macOS 关机/重启后被拉进 fastboot（`UniXNU-sheng` `SDAM 0x7100:0x48` + 看门狗）**：
  - **现象（On hardware）**：macOS 关机后黑屏，再长按开机键直接进 fastboot，未进 `boot_a` 引导菜单。
  - **根因**：`UniXNU-sheng/package/BootLog.c` `boot_reset_arm()` 只要看到 `autoreset` 或 `uefi-watchdog=1`（`BootWatchdogPolicy.c` 内置与 `board.toml` / 双系统 ESP `unixnu.toml` 均默认开启），就会调用 `boot_reset_mark_bootloader()` 往电池供电的 PMK8550 `SDAM 0x7100:0x48`（bits 7:1）写入 `BR_REBOOT_BOOTLOADER=2`（`0x04`）。`BootReset.c` `platform_halt_restart()` 在 `kPEHaltCPU`/`kPEUPSDelayHaltCPU` 关机前既未清零 `SDAM 0x48`，也未先调用 `BR_WDT_DISABLE` 关闭 30 s Gunyah 看门狗；即使双系统 `UEFI-sheng`（`ShengPlatformSecLib.c`）本身已禁用 `SDAM 0x04` 锁存，进入一次 macOS 后仍会被内核写回 `0x04`，导致关机再开机、重启或 `switch-to-windows.sh` 均被 ABL 拦进 fastboot。
  - **查重与勘误**：上游 `UniXNU/*` PR/issue 查过，没有现成修复；社区 `RXieT/UniXNU-sheng@91ece43c` 存在 `sdam48 bootloader trap` 修复（`br_clear_bootloader()` + 关机前停看门狗）。此前 2026-12-10 查重记录（本文旧条目）误记本机已具备该 `sdam48` 修复，2026-12-16 逐行核对本地 `BootReset.c`/`BootResetCore.h`/`BootLog.c` 确认**尚未合入**。
  - **待改项**：
    1. 双系统共享 ESP（`winesp:\EFI\UniXNU\unixnu.toml`）免重编规避：将 `uefi-watchdog=1` 改为 `uefi-watchdog=0`（覆盖内置参数，避免 `boot_reset_arm()` 写 `SDAM 0x48`）；
    2. `UniXNU-sheng` 内核根治：在 `BootResetCore.h`/`BootReset.c`/`BootLog.c` 补 `br_clear_bootloader()`（在 `autoreset==0` 的 `EARLY_BOOT` 清零，或启动预映射 2 页 SPMI MMIO 后于 `platform_halt_restart()` 关机/非 `autoreset` 重启纯 MMIO 清零），并在 `kPEHaltCPU`/`kPEUPSDelayHaltCPU` 前先 `BR_WDT_PING` + `BR_WDT_DISABLE`；补主机测试并验证 `__DATA` 余量。
- **TODO 2 — Windows 11 安装镜像重复同名 `sheng` 登录项（`SharkyWoA-sheng` `AutoAdminLogon` 残留）**：
  - **现象（On hardware）**：Windows 11 登录页左下角出现两个同名 `sheng`，其中一个显示用户名+密码双输入框（实为同一账户 `C:\Users\sheng`，非第二份配置）。
  - **根因**：`../sharkywoa-sheng-adaptive/SharkyWoA-sheng/installer/generate_payload.py`（`unattend.xml`）配置了 `<AutoLogon><Enabled>true</Enabled>` 但未设 `<LogonCount>`，且 `scripts/WinShengInit.ps1` 收尾未清理 `Winlogon\AutoAdminLogon` / `DefaultPassword` / `DefaultUserName`；后续改密、设 PIN、开 Windows Hello 或绑定微软账号后，旧凭据自动登录失败即触发假登录卡片。
  - **待改项**（`../sharkywoa-sheng-adaptive/SharkyWoA-sheng`）：
    1. `installer/generate_payload.py` `<AutoLogon>` 补 `<LogonCount>1</LogonCount>`（或按首启重启次数设 `2`，仅 `--e2e-stress` 压测保留不限次）；
    2. `scripts/WinShengInit.ps1` 收尾（非压测模式）显式将 `Winlogon\AutoAdminLogon` 置 `0` 并删除 `DefaultPassword` / `DefaultUserName` / `AutoLogonCount`。
- **已执行（2026-12-16，经用户当次授权硬刷双系统引导 `boot_a`）**：核对 `product=sheng`、`current-slot=a`、`slot-retry-count:a=7`、`slot-unbootable:a=no` 与镜像 SHA-256 `274275c10d881b4f98bae2c2da74ed0b8fdb293af3bc66bc1691456c21d9e16e` 后，执行 `fastboot flash boot_a ../sharkywoa-sheng-adaptive/builds/dualboot-macos-win11-d834f74/uefi-sheng-artifacts/out_uefi/UEFI-sheng.img`（`1052 KB`，`Writing 'boot_a' OKAY`，未触碰槽位 `b`，刷后 `slot-retry-count:a=7`），随后执行 `fastboot reboot`（`OKAY`），待实机确认新双系统引导界面。

### 0-upstream-feedback-20261216. 上游对 PR 的反馈，以及 `ShengUfs` 冷启动 panic 的修复（主机验证完成，Not run on hardware，2026-12-16）

> **⚠ `cd88cg15`、`cd88cg16` 都不含这次修复，不要把它们刷进 `boot_a` 冷启动。** 用 `fastboot boot` 从内存启动时，一致性检测在这台平板上一直能通过，不受影响。

- **来源**：[`ShengUfs#18` 的评论](https://github.com/UniXNU/ShengUfs/pull/18#issuecomment-7756308601)（`mataht`，同型号 16 GiB）。从 `boot_a` 冷启动必定在挂根卷前 panic。三个缺陷都由 #18 引入，已合并的 #16 没有。没有找到别人的现成修复。
- **修复**（各两个提交；PR 分支已于 2026-12-16 推送到 fork，并[回复了 `mataht`](https://github.com/UniXNU/ShengUfs/pull/18#issuecomment-7757175664)、更新了 PR 说明）：
  - 本地 `ShengUfs` `main`：`8deee51`、`0917820`；`UniXNU-sheng` `main` 已更新子模块指针。
  - PR 的本地分支 `perf/ufs-ah8-wbis-readv`（`ShengUfs-pr-ah8-wbis-readv/`）：`2fe240c`、`e4bff38`。只带修复，没带本地的 RPMB 代码；`ShengUfs#18` 现在指向 `e4bff38`，能干净合入上游 `main`。
- **三个缺陷和改法**：
  1. **bank 冲突**（`SmmuTakeover.h`）：热重启后流 `0x60` 还留在最高的 bank（这台是 69 号），专用 bank 的搜索从 68 号往下，8 次全判冲突。现在按原规则都找不到时，把自己这条流挪到新 bank；自己的旧 bank 还开着地址转换时就重置它。别的流、带掩码或重复的映射、低位 bank 仍然拒绝。
  2. **检测自己失败**（`RootCommands.h`）：检测期间就当作已经一致，命令描述符留在 CPU 缓存里没写回，控制器取不到，检测超时并隔离主机。现在只有数据页不做缓存维护（`gUfsProbing`）。
  3. **回退没有真正切到非缓存**（`NativeUfs.cpp`）：XNU 的 `doMap` 对"内核映射自己的缓冲区"直接返回原地址，不看缓存属性（已在 xnu-12377 源码里核对）。现在停队列、SMMU 回到直通，再换一页从分配时就是写合并的请求列表；分配不到就用区域 A 的列表。
  - 另外修了两处：检测的几条提前退出路径也会走回退；检测命令超时后，不再释放控制器可能还会写的那页。
  - 回退后要先通过一次 NOP，再重读 LBA 1 且内容一致，才解除隔离继续启动。
- **验证**：
  - 主机测试（ASan/UBSan）：新增的 bank 用例和"控制器不监听缓存"的模型都先失败、修复后通过；其余 `ShengUfs` 主机测试不变。
  - 用构建记录里的真实命令编译 `NativeUfs.cpp` 通过，告警数与改动前相同，`__DATA` +0，代码 +536 B。
  - **没有覆盖到的**：换请求列表那段依赖 IOKit，主机测不到；冷启动和真正的"不监听缓存"要上机才能确认。跑不了的检查：`check_arm64_root_commands.py`、`check_qemu_root_commands.py`（缺 QEMU 等工具，改动前也跑不了）。
- **没有改的**：评论里说的 `SCTLR.TRE/AFE` 和 ATOS 寄存器写入顺序。这台平板上检测一直通过，SM8550 又不走 ATOS 那段，没有证据表明它们出错。
- **`UniXNU-sheng#183` 的反馈**（没动代码；2026-12-16 [已回复 `91zgaoge`](https://github.com/UniXNU/UniXNU-sheng/pull/183#issuecomment-7757535959)，文档补在 PR 分支 `07ea3ea`，`porting-record` CI 通过；本地 `main` 还没有这处文档）：
  - `nvt_touch_rebuild` 未定义：PR 里已修。
  - 没设 `platform-sleep=1` 时电源键不休眠：本地内置参数已默认开，PR 和上游没有；PR 里已写明这个前提。
  - `platform-sleep-wake-after` 没有解析代码：不成立，在 `ArmCpu.cpp:720`。
  - 进休眠 1 s 就被 HID 唤醒、`sleeps` 为 0：**未定位**。可疑点是 `ButtonProbe.cpp` 把短按的松开事件延到 420 ms 才报。判断休眠成功要看 `sleeps` 增加，不能只看息屏。已请对方说明那次休眠怎么触发的，并提供前后两次 `[sleep]` 行。
- **下一步**：等 `mataht` 用冷启动复测 `e4bff38` 的结果。`91zgaoge` 的 `[sleep]` 数据。重新构建带这次修复的镜像要用户同意。

### 0-cd88cg16. 镜像 `cd88cg16-safe` / `cd88cg16-acd`：`bright_save=3`、`gov10s`、`mem_bcm` 档位诊断、P0-1 帧关联、指纹系统设置面板（已构建并离线审计，Not run on hardware，2026-12-15）

- **源码**：`UniXNU-sheng` `0081106`、`UniXNU` `4849c62d`、`NativeMetal` `1c59d40`，其余组件与 `cd88cg15` 相同。全部是本地提交，未推送。
- **比 `cd88cg15` 多了什么**：
  - 内核：§0-cpufreq-burst 和 §0-perf-wave0 的改动。**新行为默认都关着**，只有 `kern.unixnu_cpufreq` 多出诊断字段。
  - 驱动：只改 P0-1 剖析抓取，不触发就不走新路径。
  - **指纹集成（`aad2911`，不是这一轮写的，主机检查通过，未上机）**：系统设置里多一个"侧边指纹"面板，去掉 sudo 的指纹 PAM。它的开机脚本会改平板上的持久 Data：装面板和授权插件、删掉 `/etc/pam.d/sudo_local` 里的指纹段。从内存启动也一样会改，换回旧镜像不会自动还原。管理员弹窗指纹默认关；没启用过时，脚本不动系统授权规则（看过代码）。
- **内核** `kernel.macho` SHA-256 `980c5daf5a748b41e21667553dede2748ef8c9b82a3891df7283110f8c4525e7`：
  - `__TEXT` 余 +6032 B；`__DATA` 余 **+120 B**（`cd88cg15` 是 +184 B）。一个新 sysctl 约占 96 B，再加就要先腾地方。
  - `check-kernel-archive-flags.py` OK；新字符串都在内核里。
  - `cd88cg15` 的内核已备份为构建盘 `kernel/kernel.macho.cd88cg15-aa7eeacb`。
- **镜像**（各 210,919,424 B，UEFI 与 `cd88cg15` 相同）：
  - `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg16-safe-12g.img`，SHA-256 `2305d790a66b256957478c12fa93f7e0f1f1715da1ce6f5c68cfaf58298291bd`，参数 985 字符，与 `cd88cg15-safe` 逐字相同；
  - `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg16-acd-12g.img`，SHA-256 `db1c6819fd1442ca29621c21d3c355226672fea2a729b0c18f4741e31c906e1a`，参数 995 字符，只比 safe 多 `gpu-acd=1`。
- **离线审计**（从成品镜像拆开，与 `cd88cg15` 逐个文件比对）：
  - 变化只有内核、内核校验值、信任缓存、附加包，以及 ADT 里一段 256 字节的数据；`/chosen` 的 `darwinboot-*` 属性没变。
  - 附加包只有 NativeMetal 驱动和指纹文件变了。
  - 22 个代码签名哈希全部在信任缓存里，含新驱动 CDHash `0aa02abae995cb79b86416ba12ebd62302a857d8`。
- **构建盘**：开工前有两个旧的可写附着留在同一个映像上（没有挂载卷），已卸掉；`diskutil verifyVolume` 正常。构建完已卸载构建盘和系统映像。
- **上机顺序**（每一步都要用户当次同意；建议用 `acd`，和平板上验证过的 `cd88cg15-acd` 对应）：
  1. 回归：进桌面、触控、Wi-Fi、合盖休眠唤醒一次；打开系统设置看"侧边指纹"面板。
  2. 静置亮屏读 `sysctl -n kern.unixnu_cpufreq | grep gov10s`，再按 §0-cpufreq-burst 交替测 `bright_save=2` 和 `3`。
  3. 2077 基线和剖析轮（§0-perf-wave0），基线直接在这个镜像上跑，不用先跑 `cd88cg15`。
  4. 顺便按[问题记录](docs/issues/2026-12-10-launchd-disabled-jobs-not-applied.md)读 `disabled.plist`。
  - 有问题就重新启动 `cd88cg15-acd`。

### 0-cpufreq-burst. 静置亮屏 `d1` 钉在 2707 MHz 的根因与可选修复 `bright_save=3`（主机验证完成，Not run on hardware，2026-12-15）

- **根因：不是读数误报，是调频策略放大了短突发。**
  - XNU 的空闲计时（`recount_processor_idle` / `_run` / `_usage`）进出对称，`sheng_cpu_idle_mach` 没有错。`cd88ca` 用零 fork 采样时 `d1` 就在 1401 MHz。
  - 调频器每 8–32 ms 看一次，取同一组核里最忙的那个。`cpu3–6` 各自约 94% 空闲，但任何一个核连续跑 10 ms，就会让整组跳到最高频并至少保持 64 ms，同时打断 L3 的 200 ms 静置计时。
  - 用真实的 `governorThread` 加突发负载模型在主机上复现。忙碌率按 `cd88cg15` 实测校准，突发长 5–25 ms 时，`d1` 有 46–57% 的时间在最高档，L3 有 94–100% 的时间在最高档。**突发长度是假设值，平板上还没测过。**
  - 读快照本身也会抬高读数：每次采样都要先启动 `sysctl` 等进程，它们就跑在这些核上。所以之前看到的 `busy_pm=53–100%` 偏高。
- **改动（`UniXNU-sheng` `0081106`，已合入本地 `main`，未推送）**：
  - `kern.unixnu_bright_save=3`，在 2 的基础上再加突发过滤，**默认仍是 1**，没有新启动参数：
    - 亮屏、没有输入、没有新画面、没有 GPU 渲染时，按每个核 128 ms 的平均值调频，结果不会高于原来的值；
    - 连续忙满 64 ms 就不再过滤。模型里持续负载升到最高档的时间从 37 ms 变成 77 ms；
    - 突发期间大核至少跑半速，E 核保持 768 MHz 底频；L3 取中间档。
  - 模型结果（5–16 ms 突发）：`d1` 均值从 1835–1991 MHz 降到 1119–1250 MHz，L3 从约 1800 MHz 降到 775–886 MHz。代价是单个突发更慢，例如 10 ms 的活从 15 ms 变成 24 ms。**省多少电要上机量。**
  - `kern.unixnu_cpufreq` 新增 `gov10s` 行：10 秒内各组平均频率、最高档时间占比、每个核的平均忙碌率，不受采样进程影响。`parse_cp2077_samples.py` 和 `sheng_power_probe.sh` 已能读取。
- **验证**：`check-cpufreq-snapshot-host.py` 27 个场景通过（新增 `idle-burst` 439 项，ASan/UBSan）；休眠、显示待机、GPU 调频和 GPU 供电的主机检查通过；真实 XNU 参数 `-Werror` 编译通过，`__DATA` +16 B（连同 `mem_bcm` 诊断的 +32 B，链接后实测还剩 120 B）。
- **上机顺序**（镜像 `cd88cg16` 已带上，每步都要用户当次同意）：
  1. 静置亮屏读 `gov10s`。`cpu_mean_pm` 第 4–7 个数约 50、而 `d1` 平均频率仍在 2000 MHz 以上，就证实了上面的根因；如果这几个数本身就有几百，说明真有负载，要先找是谁。
  2. 同一静置桌面交替测 `bright_save=2` 和 `3`，比较整机功耗。
  3. 在 `3` 下试打开应用、滚动、拖窗、锁屏解锁，看有没有变卡。有问题执行 `sudo sysctl -w kern.unixnu_bright_save=1`。
- **查过，没有**：`UniXNU/UniXNU-sheng` 和 `UniXNU/UniXNU` 的 PR（cpufreq、cpu frequency、governor、bright_save、idle power），以及 `UniXNU-sheng` 各远端分支上这两个文件的历史。提上游前还要补 `porting.toml` 证据。

### 0-perf-wave0. 2077 / 持续性能两份方案的 Wave 0：测量工具、`mem_bcm` 档位诊断、P0-1 帧关联（主机验证完成，Not run on hardware，2026-12-15）

- **来由**：[持续性能方案](docs/superpowers/plans/2026-12-15-sheng-cpu-gpu-sustained-performance-plan.md) 和 [2077 接近 30 FPS 方案](docs/superpowers/plans/2026-12-15-sheng-a740-cp2077-30fps-plan.md) 都规定先有同条件基线和归因表，再按数据选优化。本轮只做不依赖实测的部分，**没有改任何默认值，Wave 1–3 的优化一项都没写**。实施计划：[wave0-tooling-implementation](docs/superpowers/plans/2026-12-15-sheng-perf-wave0-tooling-implementation.md)。
- **查过**：UniXNU 组织的 PR（frame pacing、autotune、mem_bcm、benchmark、present timing、profil）和 NativeMetal `upstream/main` 新增的提交，没有同类工作。上游 `3298298` 的 FramePacing 只向 macOS 上报命令缓冲时刻，不含逐 pass 剖析。
- **已合入本地主线（2026-12-15，线性快进，未推送）**：工作区 `main`、`UniXNU-sheng` `main` @ `de1098d`、`NativeMetal` `local/integration-20261202-2077` @ `1c59d40`。合并后重跑：工作区 40 项测试通过，cpufreq 主机套件通过，NativeMetal 结果同下。`cd88cg15` 是合并前构建的，不含后两项。
- **工作区**，都在 `scripts/nm-perf/`：
  - `cp2077_matrix.sh`：交错 A/B 短测（默认每组 3 次，起跑前 GPU 降到 50 °C 以下），再连续跑 18 分钟，最后出报告。不给 `--b` 就是单组基线。`--dry-run` 只列出要跑什么。两轮之间有加载时间，平板会略微降温，所以连续段不是完全不间断的负载。
  - `cp2077_bench.sh`：全程只用一个 SSH 连接；`--sample` 边跑边采频率、LMh、`mem_bcm`、温度和电池，汇总时去掉加载段；`--prof-at` 可给多次（酒吧、人群各一次）；记录内核版本、boot args 和驱动 CDHash。中断或失败也会停游戏并恢复 `UserSettings.json`。
  - `cp2077_compare.py`：按方案门槛判定（FPS ≥3% 或 P99 ≥5%，且超过基线组内波动）。不足 3 轮、起跑温差超过 3 °C、渲染尺寸不同，都不给通过结论。
  - `parse_nm_prof.py`：P0-1 按 pass 汇总。`parse_cp2077_frames.py` 新增 >33.3 ms / >50 ms 占比、后段 FPS、时间窗。`parse_cp2077_samples.py`：采样汇总。
  - 主机测试：`python3 -I -B -m unittest discover -s scripts/tests -p 'test_cp2077*'`，29 项通过。其中 6 项用替身 ssh 和替身游戏跑脚本本身；SSH 连接复用另在 Mac mini 上用同样的选项试过。
- **UniXNU-sheng（`de1098d`）**：`kern.unixnu_cpufreq` 的 `mem_bcm` 行末加 `want=`（负载请求档）、`cap=`（当次上限）、`clamps=`（被限档的窗口数）、`fails=`（没按时完成或发不出去的次数）。`check-cpufreq-snapshot-host.py` 通过，真实 XNU 参数 `-Werror` 编译通过，`__DATA` +32 B。要重编内核才生效；提上游前还要补 `porting.toml` 证据。
- **NativeMetal（`1c59d40`）**：
  - **旧的多 submit 抓取会改变被测对象**：每个 submit 提交后都停下来等 GPU 做完，提交被串行化。所以以前报告里的 `gap`（例如 `cd88bu` Run 4 的 51.49 ms）含剖析器自己的等待，**不能当作 GPU 空闲时间引用**。各 pass 的执行时间不受影响。
  - 现在每个 submit 用自己的时间戳槽，全部提交后才一起等待并读回。每行加 `present=`、`cpu_submit_us=`、`gpu_ts=`，可以按帧切分，也能分开排队和执行时间。这里的 present 是游戏交出画面的时刻，不是面板显示的时刻。
  - Mac mini 上：`metal-plan` 49/49；`native-metal-v2-ffi` 39 项通过、3 项失败，这 3 项在改动前的代码上同样失败；macOS release 编译通过。抓取路径本身没有主机测试能覆盖，要上机确认。
- **用旧数据试跑得到的数**（旧镜像，只说明工具可用，不是新成绩）：`cd88bx-span1-sysmem1x` 有 96.75% 的帧超过 33.3 ms、47.8% 超过 50 ms，后段 16.2 FPS，48–58 s 的人群段 12.91 FPS。`cd88bu` Run 4 的 P0-1 里，`CS_IND local=64x1x1` 12 次共 10.52 ms，是仅次于 G-buffer 的单项，可作为 Wave 2 的第一候选。
- **Mac mini 上留了 Rust 1.99.1 工具链**：`~/remote-work/toolchains/rust-1.99.1`（约 560 MB，从本机复制，没装进系统），以后 NativeMetal 的 Rust 测试可以放那边跑。
- **下一步（每步都要用户当次同意）**：
  1. 在 `cd88cg16-acd` 上跑基线：`scripts/nm-perf/cp2077_matrix.sh cg16-base --ambient <室温>`。
  2. 另跑剖析轮：`scripts/nm-perf/cp2077_bench.sh cg16-prof --prof-at 63 --prof-at 98`。63 s 沿用 `cd88bu` Run 4；98 s 按旧样本的时间线推算落在人群段，先用基线的 `frames.csv` 核对。新驱动的 `gap` 才能用，旧镜像上抓的不行。
  3. 用 `want` / `cap` / `fails` 判断 Tier 2 卡住是否仍存在（镜像已构建，见 §0-cd88cg16）。

### 0-upstream-20261214. 最新实机验证成果全量推送至远端 GitHub 与最上游 PR（含 `#183` rebase/评审修复、`porting-record` CI 绿灯与 `LLM-Docs#11` 双语同步）（2026-12-14）

- **经用户批准，已将 2026-12-11~14 全部已实机验证通过的通用改进推送至 `zus12873/*` fork 并向上游 `UniXNU/*` 创建/更新 8 个 PR（全部 `MERGEABLE`、零 AI 署名、无本机 12 GiB 专有项与未实测项）**：
  1. **`UniXNU/ShengUfs#18`**（`perf/ufs-ah8-wbis-readv` @ `18eb148`）：UFS Auto-Hibern8 (`AHIT`) + Stage-1 WB-IS UTRL/独立 SMMU bank 修复 + 4 槽位流水读 `native_ufs_store_readv` 与运行时开关（ASan/UBSan 4/4 PASS、`NativeUfs.cpp` `-Werror` `rc=0`；实机 `ah8=1/15ms/0xc0f`、`1.23 GB/s`、2×512 MiB SHA-256 逐位一致）。
  2. **`UniXNU/RamBlock#7`**（`perf/storage-4mib-pipelined-readv` @ `e073e06`）：4 MiB / 1024 段传输上限 + 多暂存区流水读（ASan/UBSan 5/5 PASS、`NativeRamBlock.cpp` `-Werror` `rc=0`）。
  3. **`UniXNU/Ath12kWifi#20`**（`feat/mhi-m3-platform-sleep` @ `7a7ea62`）：平台休眠排队式 MHI M3 进出 `nw_wifi_m3_request` / `nw_wifi_m3_state`（免重载固件，`nw_wifi.c` `-Werror` `rc=0`；实机 `m3=1 m3_last=1` 自动恢复 `en0`）。
  4. **`UniXNU/ArmCpu#10`**（`fix/parked-debugger-xcall-wake` @ `a46eb5f`，剔除 `mode=5`）：熄屏驻留核在 `DebuggerXCallEnter` 调试器会合前并行预唤醒（50 ms 上限；C/C++ 234 checks + sleep 1038 + MMIO + `ArmCpu.cpp` `-Werror` PASS；实机熄屏 `spindump` 零 panic）。
  5. **`UniXNU/ArmCpu#11`**（`feat/psci-deep-sleep-wait` @ `6cbd162`，剔除 `mode=5`）：opt-in 主核 PSCI `CPU_SUSPEND` 深睡等待 + 按需堆分配上下文 + 运行时开关 + PoC 缓存刷写（sleep 1053 + psci 82×2 + MMIO + `ArmCpu.cpp` `-Werror` PASS；实机单核 `0x40000004` 与簇级 `0x41000044` 均干净唤醒）。
  6. **`UniXNU/GopFramebuffer#16`**（`feat/hw-dpu-vblank-and-retire-fix` @ `33e1ccb`，剔除 2 层 DPU）：可选硬件 DPU VBlank IRQ (`gop-hw-vblank=0|1`) + `retireSwap()` 失败路径防 `transferred` 队列卡死修复（`check-scaled-swap`/`check-color-matrix`/`check-console-handoff`/`request-state` 全过，`NativeLegacyDisplay.cpp` `-Werror` `rc=0`）。
  7. **`UniXNU/UniXNU-sheng#183`**（已 rebase 至最新 `upstream/main` 并更新至 `48e6ba4`，**`MERGEABLE` 且 `porting-record` CI 绿灯通过**）：已修复 `witheredAd` 留言指出的 `TouchProbe.cpp` 未定义符号（`nvt_touch_rebuild` → 上游 `nvt_touch_reset`）并在 PR 评论回复；合入 Wave B1 亮屏节能、WCN7850 ASPM L1、平台休眠关射频与 MHI M3（`0..2`，`NW_M3_BUSY` 缺省走 `weak_import` 回退）、硬件 DPU VBlank IRQ + 待机失败 `vblankResume` 修复、NT36532E 面板偏压冷断电与 DSC RC 寄存器（`0x91`/`0x92` + `0x0A` PPS）初始化、TDDI 唤醒固件重载、PSCI 深睡看门狗挂起与 PoC 刷写、UFS `ah8`/`readv` sysctl；全量 12 项主机套件、15 源文件真实 XNU `-Werror` 编译（含直接对照上游 `ShengNovatekTouch` 与新旧两版 `Ath12kWifi` 头文件）及 `porting-record.py check`（18 区域退出码 `0`）均通过。
  8. **`UniXNU/LLM-Docs#11`**（`docs/sheng-power-vblank-m3-sync` @ `9bb7f8c`）：同步更新中英双语 `TODO_TRACKER.md`，回填 2026-12-11 批次合入 SHA，并登记本批 7 个 PR 及负结果避坑记录。
- **个人工作区仓库（`zus12873/unixnu-huanmeng`）**：`main`（含 `HANDOFF.md`、`docs/`、`scripts/`，已扫描零密钥/本机地址/策略文件）同步推送至 `origin/main`。
- **明确未提上游（已实机验证待择机提单，或已证伪）**：
  - **已实机验通待提上游**：2 层 DPU Source Split 硬件光标合成完整链路（`GopFramebuffer @ 4a8607f` + `80235d7` + `0855bfc` + `a743855`，`UniXNU-sheng @ 23a738e` `Swap Queue` 非队头 `TAILQ_REMOVE`）、`ShengDisplayStandby` 去抖期 `gStandbyWaitNeeded` 修复（`UniXNU-sheng @ e3f6a2c`）、macOS 27.3 Apps 列表修补（`UniXNU-sheng @ e849098`），以及 `UniXNU/LLM-Docs` GPU/休眠进度同步；
  - **实验/已证伪/本机专有不提上游**：PSCI `mode=5`、NT36532E AVR DFPS、Wi-Fi 档位 3 PCIe L2/`PERST#`、`ShengSleepSystem`（含 `4907efb` / `c511c9d` `mxc`/`mmcx`/`MM1` 拆分，已证伪无 `mmcx.lvl` 进 `0x4100c344`）、`fp-idle-power`、`gpu-acd` AOSS QMP、`bright_save=2`、实时 `[swap rejected]`/`[backlight]` 导出（`452b58a`）、`bb053fc`（依赖旧 PR `#174`）及 12 GiB 专有配置；其余 4 个旧 PR（`UniXNU-sheng#174/#179`、`UniXNU#354`、`Adreno740#34`）按用户选择保持不动。

### 0-cd88cg. TODO-3.1 第二阶段、TODO-3.2 完整版、TODO-3.3、2 层 DPU 合成 & Apps 列表修复：日用候选 cd88cg15-acd 实机全默认合盖深睡 100% PASS（`sleeps=1 → slp=1/cuts=1/cold_ups=1/inits=1` 精准 1:1 收敛）（2026-12-15）

- **合入本地 `main` 并构建（2026-12-13）**：四项按线性提交合进各检出的本地 `main`，未推送。
  - UniXNU-sheng `main` 上的提交：
    - A：`9d72455`、`e0d422f`、`18f59a5`；
    - B：`c0de66a`、`184a79e`、`4520d1b`（Ath12kWifi 指针）；
    - C：`30f9b68`、`6910a3a`、`8993b33`；
    - D：`2c0d519`；
    - 修正：`118d8a3`、`f6f2fed`。
  - Ath12kWifi 本地 `main` 快进到 `70c9b34`；GopFramebuffer 的 `local/perf-on-96c1834` 快进到 `5e1e745`；UniXNU `main` 上是 `85fbfc52`（GopFramebuffer 指针）。
  - 集成时出了两个问题，已修：
    - `118d8a3`：合并 `BootDiagExport.c` 时，`[sleep sys]`、`[panel power]` 两行少了右括号；
    - `f6f2fed`（B 分支上是 `96c6864`）：`build-ath12k-wifi.py` 会给模块全局符号统一加 `nwk_` 前缀，新增的 `nw_wifi_m3_request/state` 没列进入口名单，导致链接失败。
  - `./unixnu build payload` 不会重编内核，要先单独 `./unixnu build kernel --os macos-27`。
  - 第一次构建时后台的 `hdiutil attach` 报 Permission denied。在前台先把 OS 映像只读挂到 `/tmp/unixnu-os-26C5035r` 后就过了，构建脚本会复用这个挂载。
  - **内核**：`kernel.macho` SHA-256 `10b104b4ee9ae7cff3bbe1602207bcbf378e2c0e351e26e2c15a5a7d4c512c93`。
    - `kernel-segment-slack.py`：`__TEXT` +6800 B，`__DATA` 仍 +248 B。四项同时编进来也放得下；下面按目标文件做的估计偏悲观，实际不占这一段。
    - `check-kernel-archive-flags.py` OK。新入口和 4 个 sysctl OID 都在内核里。
  - **镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg-safe-12g.img`，210,919,424 B，SHA-256 `c6caba2b47c267b9e4367c4320fe1fa29874dfc7e6f0a9a1e310e6cb4a38c5ee`。
    - 参数与 cd88cf5-safe 相同（985 字符），NativeMetal CDHash `41a0e34b…` 在信任缓存里。
    - 四项默认全关，只要不改它们的 sysctl，行为就和 cd88cf5 一样。
- **cd88cg-safe 上机（2026-12-13，用户同意后 `fastboot boot`；槽位 a，重试计数 a/b 都是 7，只从内存启动）**：
  - 用户进入桌面后，按用户给的局域网地址 SSH 连上，主机密钥按固定的旧值校验。注意 mDNS 上看不到平板；Wi-Fi 省电时 ping 延迟 69–694 ms，第一次 SSH 超时，把连接超时放长后连上。
  - 新 sysctl 默认值都对：`sleep_system=0`、`panel_bias_sleep=0`、`dpu_layers=1`、`wifi_sleep_off=0`、`sleep_psci=0`。
  - **回归检查全部正常**：
    - `[direct scanout]` `copied=0 latch>50ms=0`；
    - 显示待机 `rdy=1 mode=3`，VBlank `spur=0 fault=0`，DFPS 关；
    - UFS `poison=0/0/0`；
    - Wi-Fi ASPM `en=1`，en0 已连上；
    - 触控 `st=4 err=0`；
    - `hw.memsize` 11.23 GB；
    - 新诊断行在开关关闭时不出现。
  - **第一轮，用户执行 `kern.unixnu_sleep_system=2`、`kern.unixnu_dpu_layers=2` 后鼠标卡顿，根因已定位（A 的开盖 PDC 线引起中断风暴）**：
    - `[sleep sys] awake_irq` 在醒着的状态下涨到 2800 万，实测约 **18.4 万次/秒**，`lidPdcIrq` 一直在被调用。
    - 负载从开机后的约 28 升到 45–73，WindowServer 占 110%。CPU 被中断吃掉，所以鼠标卡顿。
    - D 不是原因：`[dpu layers] two_layer_swaps=0`，送显 `latch>50ms=0`、`copied=0`，都正常。
    - 处理函数醒着时会关掉 PDC pin 120 的使能位（PDC 版本 `0x30000` 走 bank 位），但中断还是不停。两种可能：
      - 这个 SPI 并不只受这个使能位控制；
      - 或者写进去没有生效。
      - 要读回 PDC 的 bank、cfg 寄存器和 GPIO 171 的电平才能区分。
    - `armcpu_spi_attach` 挂上就不能撤，所以把 sysctl 改回 0 也停不下来，只能重启。
    - **在修好之前不要再设 bit 2。**
    - 修法（待做）：
      1. 醒着时一旦触发，用 `armcpu_spi_mask` 屏蔽这条线并计数；
      2. 在 `[sleep sys]` 里记录 PDC bank/cfg 的读回值和开盖电平；
      3. 查清这条线为什么一直有电平，再决定 PDC 开盖唤醒怎么接。
  - **修复 `dd7981a`（功能分支上的提交见 `git -C UniXNU-sheng-feat-sleep-system log -1`），已构建 cd88cg2，Not run on hardware**：
    - 线挂上后立即用 `armcpu_spi_mask` 屏蔽；只在"即将休眠"通知时、bit 2 开着才打开，这样 ArmCpu 等待时会把它当唤醒源。
    - 醒着时一触发，处理函数立刻屏蔽并计数；醒来、或不休眠时也会再屏蔽。这样即使线一直有电平，也只多吃一次中断。
    - 新诊断行 `[sleep sys pdc]`：关脚之后的 bank/cfg 读回值、第一次醒着触发时的 bank/cfg 和开盖 IO、屏蔽次数。
    - 主机测试 215 项 + 接线检查通过，内核参数编译 OK。
    - 内核 SHA-256 `53da04df66a83d43ed49bf02f9da44384c4dc7101ec335e6c97bf39cf69a88e0`：`__TEXT` +6800 B，`__DATA` +248 B，编译参数检查 OK。
    - 镜像 `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg2-safe-12g.img`，SHA-256 `476c77d88f4cebc631934745531ab02f3c438a2573830596bc55848ba6d4676a`，参数 985 字符，CDHash 在信任缓存里。
  - **cd88cg2-safe 上机（用户同意，`fastboot boot`，槽位 a，重试计数 7）**：
    - 开机 32 s 后 SSH 就能连上。开关全关时回归检查正常：送显 `copied=0`、显示待机、VBlank、UFS、ASPM、触控都正常。
    - **A bit 2（开盖 PDC）**：
      - 修复有效：打开后醒着 10 s 里 `awake_irq` 一直是 0，负载正常。
      - 关脚后读回：bank `0x0`（pin 120 的使能位已清），cfg `0x4`（高电平触发）。
      - 合盖再开盖：`[sleep] sleeps=1 lid=1 woke=1`，靠 TLMM 开盖唤醒；`[sleep sys] lid_armed=1 lid_wakes=0 awake_irq=1`。
      - `[sleep sys pdc]`：在"即将休眠"打开这条线时，它立刻触发一次并被屏蔽；当时 bank 为 `0x0`、cfg 为 `0x4`，开盖 IO 为 0（盖子合着）。
      - 结论：**SPI 635 不跟 GPIO 171 走**。PDC 脚关着、盖子合着，它也一直有电平，按主线 dtsi/pinctrl 推出来的"GPIO 171 → PDC 120 → SPI 635"在本机固件、Gunyah 下不成立。bit 2 现在无害，但也没用。
      - 要真正接上 PDC 开盖唤醒，得先查清 SPI 635 在本机到底接的是什么，以及开盖 GPIO 实际映射到哪个 PDC 脚、哪个 SPI。
    - 唤醒后触控 `st=4 err=0`，负载 7。Wi-Fi 重连稍慢，第一次 SSH 超时。
    - **第二轮：`kern.unixnu_sleep_system=1`、`kern.unixnu_wifi_sleep_off=2`，合盖约 1 分钟后开盖（WFI 休眠）**：
      - A bit 1：`[sleep sys] sets=1 cleared=1 votes=6 err=0`。休眠前写入 6 个投票（SH0/MC0/ACV + MMCX/MXC/MM1），醒来后清空。醒来后显示、UFS、触控都正常，说明唤醒集没有把 DDR 或视频的投票留在 0。
        - WFI 下这两个集不会被 RSC 执行；要真正省电，需要系统级 PSCI。
      - **B 档位 2（MHI M3）通过**：
        - `[wifi sleep] off=1 on=1`，`[wifi sleep link] m3=1 m3_last=1`；
        - 日志：`MHI in M3` → `link for sleep: M3` → 醒来 `MHI M3 left, state 2, wakeup 0` → `radio on applied`；
        - 没有重载固件，Wi-Fi 自动重连，en0 `active`。
      - `[sleep] sleeps=2 woke=2`，都是开盖唤醒。
    - **第三轮：D 模式 2，`kern.unixnu_dpu_layers=2`**：
      - 退出再登录**不会重启 WindowServer**（进程已跑了 40 分钟，`ioreg` 里已经是 `MaxNumLayers=2`）。
      - `killall WindowServer` 和 `launchctl kickstart -k system/com.apple.WindowServer` 都没起作用，后者报"操作不允许"（SIP）。
      - `sudo kill -9 $(pgrep -x WindowServer)` 才把它杀掉，会话也随之注销；新的 WindowServer 起来 43 s 时，`two_layer_swaps` 还是 0。
      - 开关只在内存里，重启后会回到 1。所以模式 2/3 只能在开机后先设开关，再杀 WindowServer 才生效。
      - **约 3 分钟后平板掉线，ping 不通；12:03 之前平板自己复位进了 fastboot。**
        - 当时还开着 `sleep_system=1`、`wifi_sleep_off=2`。
        - 原因未查明，怀疑点：
          1. D 模式 2 的计数代码会解引用请求里第 1 层的 surface 指针，原来的代码从不碰第 1 层；
          2. WindowServer 重启后的休眠/唤醒。
        - **原因已查明（用户同意后再次从内存启动 cd88cg2，读 `sysctl -b kern.unixnu_prev_log`，用 `read-sheng-log.py --prev` 解码，符号用同一个 `kernel.macho` 解析，没有滑动）**：
          - panic 文本：`DebuggerXCallEnter>Debugger synch pending on cpu 3/4/5/6/7 @model_dep.c:1248`，此时内核已运行约 3281 s。
          - 调用栈：用户态系统调用 → `stack_snapshot_with_config` → `kern_stack_snapshot_internal` → `stackshot_trap` → `DebuggerTrapWithState` → `kdp_trap` → `handle_debugger_trap` → `DebuggerXCallEnter`。即某个用户进程（spindump、tailspin 一类）要抓 stackshot，CPU 3–7 没有响应调试器的跨核调用，于是 panic。
          - 在此之前：3269 s 出现 `PMRD: assertionsUser 0x40->0x0`（用户不再活动），3278–3280 s 连续出现 `PMRD: power event 14`（屏幕休眠）。屏幕一关，`armcpu-psci-idle=4` 就把 `parked_mask` 里的大核在空闲时送进 PSCI CPU_SUSPEND 断电，但 XNU 仍把它们当作在运行，stackshot 的跨核调用等不到它们。
          - **四项新功能都不在这条路径上**：调用栈全在 XNU 的 stackshot/调试器代码里，D 模式 2 的计数代码不在栈上。这是已有的 ArmCpu 模式 4 与 stackshot 之间的问题，cd88cf5-safe 用的是同样的参数。这次正好撞上，大概是 `kill -9 WindowServer` 之后有进程去抓 stackshot。
          - 规避：之后测试前先 `sysctl -w kern.unixnu_psci_idle=0`（运行时开关）关掉熄屏驻留，或者测试时保持亮屏。根治需要另外修 ArmCpu：要么驻留的核能响应调试器的跨核调用，要么在 stackshot 前把它们唤醒。
          - **ArmCpu 修复（2026-12-13，Not run on hardware）**：worktree `ArmCpu-pr-parked-debugger-xcall`，分支 `fix/parked-debugger-xcall`，提交 `d5a0c9d`，基于本地 `404cf28`。未推送，没有构建内核和镜像。
            - 已并入本地：`UniXNU/drivers/ArmCpu` 快进到 `d5a0c9d`，UniXNU `main` 上的指针提交是 `fd3beb44`。
            - 外置盘插回后补跑了 `check-board-compile.py`（内核记录的编译参数加 `-Werror`）：OK；`--data` 显示 `__DATA` 前后都是 10992 B，没有增长（新计数器在堆上的每核槽位里）。
            - `UniXNU/scripts/check-armcpu-diagnostic-paths.py` 失败，是原有问题：脚本还在找 `"msr icc_eoir1_el1, %0; isb"`，ArmCpu 从 `4168c17` 起改成了换行分隔，`404cf28` 上同样失败。
            - 原因（读 XNU 源码 `model_dep.c`、`cpu_common.c`、`arm64/cpu.c`）：
              - `DebuggerXCallEnter` 先给每个它认为在运行的核发 IPI，全部发完才开始等 `debug_ack_timeout`：240000 tick，按 19.2 MHz 是 12.5 ms。
              - 驻留在 PSCI 断电里的核，在 XNU 看来仍在运行（处理器状态是 IDLE，不算离线）。它要先由 hypervisor 和固件上电，再走内核的复位路径，才能接到 IPI。长时间驻留后，这一步超过了 12.5 ms，3–7 号核都没有应答。
              - IPI 本身没有丢：`cpu_signal` 返回成功；超时时，这些核的 `cpu_signal` 里 `SIGPdebug` 还挂着；亮屏解除驻留时，也是靠同样的 IPI（`SIGPnop`）把这些核叫醒的。
              - 唤醒到底要多久，没有实测过。
            - 改动：
              - `signalCPU` 读 `mp_kdp_trap`。调试器会合期间，先一次性唤醒所有处于断电的核，等它们都退出断电再发 IPI：最多等 20 ms，每 2 ms 重发一次唤醒。
              - `psciIdleEnter` 在会合期间不进断电。置 `in_flight` 之后再查一次，防止发送方看过之后又有核进了断电。
              - `[cpu psci]` 行末尾加 `| dbg wake= to= skip= most_us=`：唤醒的核数、20 ms 内没回来的核数、因会合没进断电的次数、最长等待（微秒）。`sheng_power_probe.sh` 的解析不受影响。
            - 验证：
              - `check-psci-idle-host.py`：C 和 C++ 各 256 项 PASS。其中的会合模型：不先唤醒时，3–7 号核超时；先唤醒后，全部应答；丢一次唤醒也能补上。
              - `check-sleep-host.py`（1053 项）、`check-mmio-access.py`：PASS。
              - `check-board-compile.py`：OK（见上）。`mp_kdp_trap` 是 `model_dep.c` 里的非 static 全局，arm64 头文件里没有与之冲突的声明；链接要到构建内核时才会检验。
            - 查重：`git fetch --all` 后，`git log --all -S mp_kdp_trap` 和 `-S DebuggerXCall` 只找到本提交；`gh search prs --owner UniXNU` 查 `stackshot`、`debugger synch`，`--repo UniXNU/ArmCpu` 查 `psci`。查过，没有。
            - 上机要看的：熄屏驻留后跑一次 `sudo spindump`，或等系统自己抓 stackshot。应当不复位，`[cpu psci]` 的 `dbg wake` 增加、`to=0`；`most_us` 就是实测的唤醒时间。
            - 提 PR 前要在 `origin/main`（已含 PR #9）上重做：本地 `404cf28` 还带着模式 5 和深睡等待，上游没有。
  - **第四轮（2026-12-13 18:35）：DFPS v3（`kern.unixnu_psci_idle=0 kern.unixnu_disp_dfps=1`）实机失败，⚠ 修复前不要再开 `kern.unixnu_disp_dfps`**：
    - 亮屏静止桌面执行 `disp_dfps=1` 后，初期无花屏，完成 7 轮 VSYNC 切换（`[disp dfps] enter=7 exit=7 irq=14`），随后出现 **`to=22`**（VSYNC 等待超时）且 `[direct scanout] latch>50ms` 从 `0` 涨至 **`30`**（`max=50173us`）；18:35:46 看门狗触发保护自动关闭 DFPS（`fault=1`，`mode=0`）。
    - DFPS 切换后把显示引擎留在异常状态：`[disp intf] i1/i2 st=0x3`（正常为 `0x1`）、`[disp dsi0/1] st0=0x200b`（`CMD_BUSY | DMA_BUSY | VID_BUSY`，正常为 `0x2000`）。
    - 随后 18:36:00 正常息屏/合盖进入 `executeEnterStandby()` 时，因 DSI0/1 卡在 `0x200b`，双路 **`DCS 0x28 (DISPLAY_OFF)` 连续 3 次全部超时**（每次 ~2.5 s，`[disp pm] dcs=20/3 to=3 err=-12584 dcs_us=2771234`），期间送显等唤醒 1.5 s 超时（`wait_awake timed out in state 1`）导致 `WindowServer` 重启（PID `176 → 2845`）。
    - 唤醒后背光恢复（`[backlight bl_en] mask=0x3`）、`INTF` 帧计数继续递增，但**面板目视全黑（背光亮但无画面）**，且 `[disp pm]` 永久落入 **`fsm=4 (SHENG_DISP_STATE_FAULTED)`**，无法再通过合开盖恢复。
    - 顺带暴露 `ShengDisplayStandby.cpp:642-647` 另一处 Bug：`executeEnterStandby()` 在发 `DCS 0x28` 前调用了 `vblankSuspend(st)`，但 `sendDualDsiDcsShort(0x28)` 失败提前 `return false` 时漏调 `vblankResume(st)`，导致 `[disp vblank]` 永久卡死在 `susp=1`（`irqs` 冻结）。
    - 待修：（1）排查 SM8550 视频模式下动态改写 `DSI VID_CFG0 BIT(29)` / `INTF AVR` 导致 `st0=0x200b` / `intf st=0x3` 的硬件序列问题；（2）`executeEnterStandby()` 所有失败退出路径补齐 `vblankResume(st)` 与 DSI 恢复。
  - **第五轮（2026-12-13 19:24）：C（TODO-3.3 面板偏压休眠 `kern.unixnu_psci_idle=0 kern.unixnu_panel_bias_sleep=2`）实机验证——通断电、CMD DMA 长包与触控恢复全部零错，但唤醒画面花屏**：
    - 干净重启 `cd88cg2-safe`（用户同意 `fastboot boot`，槽位 a，重试计数 7）后，设 `panel_bias_sleep=2` 并熄屏再唤醒：
      - `[panel power] en=2 cuts=1 cold_ups=1 inits=1 init_fail=0 fail_at=0 refused=0 up_ms=50 pps=0`；
      - `[disp pm] fsm=0 gated=0 slp=4 wk=4 dcs=108/0 intf_f=0/0 clk=40/40/0 to=0 err=0 wk_ms=194`；
      - `[direct scanout] latch>50ms=0`、`[disp vblank] susp=0 spur=0`、`[touch] st=4 err=0 wake=4/0/4/4 rc=0 fw=0x13`（触控 TDDI 固件重载正常）。
    - 说明偏压断电/上电序列（GPIO 30/31/133）、CMD DMA 长包发送、`DISP_CC` 门控恢复和触控重载全部跑通，**仅画面解码花屏**。
    - 核对本机 `uefi-sheng` 启动时使用的 N81A 双 DSI DSC 面板配置，定位到与 `ShengPanelPower.h`（取自主线 `panel-novatek-nt36532e.c`）的关键差异：UEFI 初始化在 `0x90 0x03` 之后通过面板 DSC 寄存器 `0x91`（16 B）与 `0x92`（2 B）直接下发压缩参数（而非只发标准 MIPI `0x0A` PPS，且 `first_line_bpg_offset` / `pic_width` 分片及页 `0x27` 寄存器 `0xd1` 亦存在差异）。待按实机面板 DSC 序列修正后复测。
  - **第六轮（2026-12-13 19:29）：Wave C C3 / TODO-3.1a 簇级 PSCI 深睡（`kern.unixnu_panel_bias_sleep=0 kern.unixnu_sleep_psci=1090519108`［`0x41000044`］）实机失败——合盖休眠后睡死唤不醒**：
    - `fastboot devices` 为空、ping 不通，开盖及短按电源键均无法唤醒（因深睡期间关闭了 Gunyah 看门狗，只能长按电源键强重启）。
    - 重启后解码 `kern.unixnu_prev_log`（`4,395,008 B`，`uptime=1433s`）：`msgbuf` 停在 `2629.704 s` `PMRD: tellChangeDown ON_STATE->SLEEP_STATE (Clamshell Sleep)` → `2631.606 s`，无 panic、无任何唤醒日志，证实卡死发生在 `ml_arm_sleep()` / `CPU_SUSPEND(0x41000044)` 内部或复位路径。
    - **⚠ 修复前不要再测 `0x41000044` 与系统级 `0x4100c344`**（未满足计划第 5.1 节前提门槛）。待排查 `ArmCpu` `sleepBootWait` 主核 `CPU_SUSPEND` 断电唤醒路径（TLMM 中断在簇断电后是否能经 PDC 路由到 GIC、或 `start_cpu → initCPU(!boot)` 复位恢复路径卡死）。
  - **第七轮（2026-12-13 19:36）：D（2 层 DPU 合成前提验证 `kern.unixnu_psci_idle=0 kern.unixnu_dpu_layers=2` + `kill -9 WindowServer`）实机失败——重登后画面永久卡死在壁纸**：
    - `IOMFBNumLayers = {MaxNumLayers=2}` 已生效，后台会话已正常登录（`WindowServer PID 873`、`Finder`、`Dock`、`Steam` 均在跑），无内核 panic。
    - SSH 读取 `[dpu layers]`、`[swap stats]` 与 `ioreg` 定位根因：
      - `[dpu layers] mode=2 two_layer_swaps=0`（未收到同时带 `surfaces[1]` 的双层请求）；
      - 但 `IOMFB Debug Info` 的 `Last Swap Layers Array` 显示，开启 `MaxNumLayers=2` 后 WindowServer 往 Layer 0 提交了 **`128×128` BGRA 非全屏小 surface**（`Surface ID=22, 65536 B`，`surfaces[1..3]=0`）；
      - `[swap stats]` 停在 `flips=5081`, `blank=1`, `copy=1`, `retires=5082`, `to_boot=2`，之后 30 s 内 `validated`（`5394 → 5419`）和 `in_flight`（`358 → 383`）持续递增，而 `flips`/`retires` 纹丝不动——`NativeLegacyDisplay.cpp` 走 `!nativeFull` 路径（`directToBoot()` + `copy=1`）后把 `transferred` 永久卡死在 `true`（`copy=1` 未完成 `retireSwap`，`finishTransfer()` 提前返回或 `gpuWrote` 未清标志），导致后续所有 swap 均被 `if (transferred) { stat(2); return; }` 拦截、画面永久停在壁纸。
    - **⚠ 修复前不要再设 `kern.unixnu_dpu_layers=2/3`**。需修 `NativeLegacyDisplay.cpp`：（1）`validateSwap()` 拒绝不支持的单层非全屏 `128×128` 小 surface 或正确按层合成；（2）`finishTransfer()` 在 `retireSwap()` 返回 `false` 时及 `!nativeFull` 失败路径不得遗留 `transferred = true`。
  - **第八轮（2026-12-13 20:50）：B 档位 3（`kern.unixnu_wifi_sleep_off=3`，MHI M3 + D3hot + `PME_Turn_Off` PCIe L2 + `PERST#`）实机失败——进入 L2 成功，但唤醒链路重训失败（Wi-Fi 睡死）**：
    - 先将 `dpu_layers` 还原为 `1` 并 `kill -9 WindowServer`，桌面画面恢复正常（`dpu_layers=1` 解卡有效）；随后在 WFI 休眠下测试 `wifi_sleep_off=3`，合盖休眠再开盖：
    - 平板实拍终端读数：
      - `[sleep] stage=2 sleeps=0 lid=0 pwr=0 will=1 woke=1`；
      - `[wifi sleep] en=3 off=1 on=0 already_off=0 now_off=0`；
      - **`[wifi sleep link] m3=1 m3_last=1 l2=1 l2_unseen=0 back=0 lost=1 park_to=0 ltssm=0x15`**；
      - `[wifi aspm] rdy=1 sup=1 en=1 rc_cap=0x536c23 ep_cap=0x424c23 ctl=0xa0002`。
    - 结论：进入侧全部成功（MHI M3 `m3=1`、线程停放 `park_to=0`、`PME_Turn_Off` 成功进入 `L2_IDLE (0x15)` 且 `l2_unseen=0`），但唤醒侧仅清 `PME_TURNOFF` + 释放 `PERST#` + 重开 `LTSSM_EN` 无法让 SM8550 DWC PCIe0/QMP PHY 退出 L2 重建链路（`back=0 lost=1`），随后安全机制按设计保持无线线程停放、无 panic、桌面正常可用。
    - 日常/省电先用已实机通过的 **档位 2（`kern.unixnu_wifi_sleep_off=2`，MHI M3）**；修复档位 3 需对照 `pcie-qcom.c` / `cnss2` 补齐 SM8550 PCIe0 退出 L2 的核心/PHY 复位或重初始化序列。
  - **新记录问题（2026-12-13，已定位为键盘壳侧，非驱动问题）**：用户报告键盘壳数字键 `5` 间歇性失灵、重吸后恢复。19:21 趁失灵现场实测连按 5 次 `5` 键前后 `ShengTouchpadTiming` 对比：`kbd_rep` 保持 `130 → 130 (+0)`、`other +28 == 2 × cmds(+14)`、`i2c_fail=0`、`inputEnabled=1`，确认键盘壳 MCU/硬件未向平板发任何 Report `0x05` 帧，**100% 排除 macOS 与驱动问题**。详见 [`docs/issues/2026-12-13-keyboard-cover-key5-intermittent.md`](docs/issues/2026-12-13-keyboard-cover-key5-intermittent.md)。
  - **集中修复并构建 `cd88cg3-safe`（2026-12-13，全部本地提交未推送，Not run on hardware）**：针对第四至第八轮实机暴露的 5 项问题逐一完成根因修复、TDD 主机测试与 `-Werror` 编译核验（并纳入前述 `ArmCpu @ d5a0c9d` 熄屏驻留调试器会合修复），5 项改动目标文件 `__DATA` 增量均为 `0 B`：
    1. **显示待机失败路径 `vblankResume` 泄漏与 DFPS 故障重试死循环**（`UniXNU-sheng @ 6267d4f`，`ShengDisplayStandby.cpp`）：在 `executeEnterStandby()` 发 `DCS 0x28` / `DCS 0x10` / `intfStopped` 三处失败退出路径补齐 `restoreDsiVideoRegs(st)` 与 `vblankResume(st)`，避免 `[disp vblank]` 永久卡死在 `susp=1`；在堆上状态新增 `dfpsDsiCleanupFailed`，DFPS 进入 `fault=1` 后阻断 `standbyWorkerThread()` 无限重试 `req=3`（100 ms VSYNC 超时）。主机测试 `check-display-standby-host.py` 520 项 + 契约检查 PASS，`-Werror` 编译 OK（`__DATA` 36 B，+0 B）。**注**：DFPS v3 双 DSI 视频模式未同步 `CTL_0` AVR 刷新的硬件序列本身暂未改动，实机仍须保持 `kern.unixnu_disp_dfps=0`。
    2. **TODO-3.3 面板偏压休眠唤醒花屏（NT36532E DSC 冷初始化）**（`UniXNU-sheng @ ed8c527`，`ShengDscPps.h` / `ShengPanelPower.{h,cpp}`）：参数化 `ShengDscInput.first_line_bpg_offset`（0 默认按 Linux `drm_dsc_helper.c` 取 12；`sheng` DPU 9.0 `DSIDSCProfileID=4` 取 13），抽象公共 `sheng_dsc_compute_rc()` 并纯算法实现 `sheng_dsc_nt36532e_regs()` 生成页 `0x10` 寄存器 `0x91`（17 B）与 `0x92`（3 B），在 `0x90 0x03` 与 `0x0A` PPS 之间下发，同时将页 `0x27` `0xD1` 由 `0x20` 修正为 `0x28`（无厂商 XML 拷贝）。主机测试 `check-panel-power-host.py` C/C++ 各 216 项 + 接线检查 PASS、`check-display-standby-host.py` PASS，`-Werror` 编译 OK（`__DATA` 12 B，+0 B）。
    3. **2 层 DPU 合成卡死在壁纸与 `transferred` 标志泄漏**（`GopFramebuffer @ c840874`、`UniXNU @ c1f0b797`，`NativeLegacyDisplay.cpp`）：`layersMode >= 2` 时 `validateSwap()` 要求 Layer 0 满足全屏 `native_legacy_is_full_rect`，拒绝 WindowServer 提交的 `128×128` BGRA 单层非全屏光标 surface 误走 `!nativeFull`（默认 `layersMode == 1` 仍保留 AirPlay 镜像 Mode 37）；抽离 `retirementEnabled()`，修复 `finishTransfer()` / `latchTick()` / `snapshotPin` 在退休已启用而 `retireSwap()` 返回 `false` 时清理请求并复位 `transferred = false`（仅保留显式关闭退休参数时的单帧锁存）。主机测试 `check-scaled-swap.py`（ASan/UBSan）、`check-dpu-layers.py`（71 项 + 接线）、`check-color-matrix.py`、`check-console-handoff.py` PASS，`-Werror` 编译 OK（`__DATA` 6844 B，+0 B）。
    4. **TODO-3.2 Wi-Fi 休眠档位 3 退出 PCIe L2 失败**（`UniXNU-sheng @ 153d6a5`，`ShengWifiSleepLink.h` / `WifiProbe.cpp`）：新增 `SHENG_PCIE_PARF_MAP_SIZE`（`0x3000`）、`sheng_pcie_sid_crc8()`、`sheng_pcie_mem_window_word()`，将 `bringUp()` 已验证的 SM8550 PCIe0 复位初始化（TCXO 停靠、BCR/PHY 复位、PARF 初始化、QMP PHY 锁相、BDF `0x100` SID CRC-8 哈希表、RC 与 iATU Region 0/1）抽为 `pcieHostReinit()` / `pcieSetupAtu()`，并在 `sheng_wifi_link_l2(0)` 退出 L2 时重跑主机/PHY 初始化、恢复 RC 内存窗口与 DesignWare iMSI 接收器、释放 `PERST#`、等待 CRS（`0x110717cb`）、恢复端点配置（D3→D0 过程屏蔽 ASPM 位）并在切回 D0 后按需重开 ASPM L1。主机测试 `check-wifi-sleep-link-host.py`（48 项 + 接线）与 `check-wifi-link-host.py` PASS，`-Werror` 编译 OK（`__DATA` 77580 B，+0 B）。
    5. **Wave C C3 / TODO-3.1a PSCI 深睡 PoC 缓存刷写缺失**（`ArmCpu @ 2ea455d`、`UniXNU @ e9671e97`、`UniXNU-sheng @ d0fa3db`，`ArmCpu.cpp` / `sheng-psci-idle.patch`）：定位到 `cpu_sleep()` 改写 `BootCpuData.cpu_reset_handler = start_cpu_paddr` 与 `ml_arm_sleep()` 更新 `wake_abstime` 后未按 VA 刷至 PoC DRAM，且 `sleepBootWait()` 未刷 `LowResetVectorBase` / `const_boot_args` / `gSleepDeep*`，导致 SM8550 主核非缓存冷复位（`M=0, C=0`）读回开机时的旧 `resume_idle_cpu_paddr` 而误入空闲路径挂死。在 `sheng-psci-idle.patch` 调用 `arm64_platform_sleep_hook(TRUE)` 前补刷 `cpu_data_ptr`、`CpuDataEntries`、`cpu_ttep`、`wake_abstime`，在 `ArmCpu.cpp` `sleepBootWait()` 补刷 `LowResetVectorBase (0x10000)`、`ResetHandlerData`、`const_boot_args`、`gSleepDeep`、`gSleepDeepPending`、`armcpu_sleep_deep`。主机测试 `check-sleep-host.py`（1053 项 + 接线）、`check-psci-idle-host.py`（256×2 项）、`check-mmio-access.py`、`check-sheng-sleep-host.py`（467+6 项 + patch 检验）PASS，干净补丁演练通过，`-Werror` 编译 OK（`__DATA` 10992 B，+0 B）。
    - **内核与镜像离线审计（ALL PASS，Not run on hardware）**：
      - 内核：`kernel.macho` SHA-256 `a92ec9ac08ee7089985bcc288fa8c9fd4853f5f2dc3b5cd4ee04f10f8dfeb472`；
      - `kernel-segment-slack.py`：`__TEXT` `1938984 / 1945600 (+6616 B)`，`__DATA` `2637640 / 2637824 (+184 B)`；
      - `check-kernel-archive-flags.py` OK；二进制与反汇编抽查确认 `_ml_arm_sleep` 4 处 `dc cvac`、`sheng_nt36532e_pre_pps` `0xd1 0x28`、`pcieHostReinit`/`pcieSetupAtu` 及 `[cpu psci] ... | dbg wake=` 均已编入内核；
      - 镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg3-safe-12g.img`（`210,919,424 B`，SHA-256 `b98c70f8865bb7b4ef463a438084b9b6cb9f89f04dfbdbbd1eabec24dbf56998`；payload SHA-256 `ed2af67e3c730d1300ab1e44b299a0a59603a6c961cfd7eabecff6ce4845224a`），启动参数 `985` 字符（≤ 1000 B，与 `cd88cg2-safe` 一致），NativeMetal CDHash `41a0e34bb05e8a0a2f6fe3b064c1d4c0d43d0fbb` 命中 `kernel.macho.trustcache`；溯源 `UniXNU/out/provenance/cd88cg3-safe-12g-images.json`；OS DMG `/tmp/unixnu-os-26C5035r` 已卸载。
      - **推荐上机验证顺序**（获用户当次同意后 `fastboot boot`）：(1) 默认回归 + 熄屏驻留下 `sudo spindump` 验 `ArmCpu d5a0c9d`（不 panic、`dbg wake > 0`、`to=0`）；(2) `kern.unixnu_panel_bias_sleep=2` 验熄屏冷启不再花屏；(3) `kern.unixnu_dpu_layers=2`（及 `3`）+ `kill -9 WindowServer` 验登录不再卡壁纸；(4) `kern.unixnu_wifi_sleep_off=3` 验退出 L2 后 `back=1 lost=0` 自动恢复联网；(5) PSCI 深睡先测单核 `kern.unixnu_sleep_psci=1073741828`（`0x40000004`）确认冷复位唤醒正常，再测簇级 `1090519108`（`0x41000044`）；**保持 `kern.unixnu_disp_dfps=0`**。
  - **`cd88cg3-safe` 实机验证结果（2026-12-13，用户同意后 `fastboot boot`，槽位 a，重试计数 7/7，仅内存启动）**：
    - **基线回归 PASS**：`hw.memsize=11232112640`（11.23 GB），全部新开关默认值正确；`[direct scanout] flips=27975 copied=0 latch>50ms=0`、`[disp pm] fsm=0 slp=1 wk=1 dcs=4/0 err=0 wk_ms=144`、`[disp vblank] susp=0 fault=0 spur=0`、`[wifi aspm] rdy=1 en=1`、`[ufs] poison=0/0/0`、`[touch] st=4 err=0 fw=0x13`。
    - **第 1 项（`ArmCpu d5a0c9d` 熄屏驻留 + `spindump`）PASS，零 panic**：在 `pmset displaysleepnow; sleep 6` 后执行 `spindump -noTarget 1` 成功生成 `4.5M` 采样报告（连续约 100 次 `DebuggerXCallEnter` 会合零崩溃），`[cpu psci]`：`att=130 pd=130 | pd_cpu=0/0/0/26/26/26/26/26 | dbg wake=108 to=289 skip=3016 most_us=19763`（大核唤醒尾部逼近 20 ms 上限，故在 `cd88cg4` 放宽至 50 ms）。
    - **第 2 项（TODO-3.3 面板偏压休眠 `kern.unixnu_panel_bias_sleep=2`）实机完全 PASS**：息屏 5 秒冷断电再唤醒，**目视画面完全正常、彻底无花屏**；`[panel power] en=2 cuts=1 cold_ups=1 inits=1 init_fail=0 up_ms=50`、`[disp pm] fsm=0 slp=6 wk=6 dcs=118/0 err=0 wk_ms=195`、`[touch] st=4 err=0 wake=6/0/6/6 fw=0x13`。
    - **第 3 项（2 层 DPU `kern.unixnu_dpu_layers=2` + `kill -9 WindowServer`）根因新发现**：
      - 登录后不再永久卡死在壁纸（`copy=0`、`flips` 正常递增），但普通鼠标光标不可见（大幅度抖动放大的软件光标可见）、`two_layer_swaps=0`，且**触屏后画面变纯黑有背光**（`blank` 从 `1` 涨至 `9`、`[backlight bl_en] off=18 on=18`、`"Current Display"={}`）。
      - 结合 `IOMobileFramebufferLegacy` 反汇编确认两处根因：(1) `MaxNumLayers=2` 下 WindowServer 提交仅更新 Layer 1 的光标 swap（`updated=0x2, disabled=0x0`），而 `native_legacy_two_layer_state()` 写死 `== 3` 将其拒掉且未计数；(2) 触屏隐藏光标时提交仅关闭 Layer 1 的 swap（`updated=0x2, disabled=0x2`），而 `native_legacy_blank_state()` 未要求关闭 Layer 0（bit 0），误判为全屏黑屏（`reason=5`、`directToBoot()` 刷纯黑）。
    - **第 4 项（TODO-3.2 Wi-Fi 休眠档位 3 `kern.unixnu_wifi_sleep_off=3`）部分推进**：`[wifi sleep link]` 从 `cd88cg2` 的 `ltssm=0x15` 推进为 **`ltssm=0x0`**（`wifi_log` 打印 `PCIe link did not come back from L2 (ltssm 00); Wi-Fi stays off`），证实 `pcieHostReinit()` 与 QMP PHY 锁相已成功退出 `L2_IDLE`，但链路停在 `DETECT_QUIET`（`back=0 lost=1`）。对照 Linux `pcie-qcom.c` / `pci-msm.c` / `cnss2`，发现进 L2 缺少关闭 ASPM/Bus Master 与 QMP PHY/`PARF_PHY_CTRL`/`TCSR_PCIE_0_CLKREF_EN` 掉电，退 L2 缺少在 `pcieHostReinit()` 完成后等待 `T_PVPERL (100 ms)` 再释放 `PERST#`，以及先切 D0 再恢复配置空间。
    - **第 5 项（PSCI 深睡 `kern.unixnu_sleep_psci=1073741828`［`0x40000004`］）尚未真正触发**：因 Wi-Fi 断联后残留僵尸 SSH 会话持有 `NetworkClientActive ("com.apple.powermanagement.ttyassertion")`，合盖与 `pmset sleepnow` 均停在 `will=4 woke=4`、`sleeps=0`、`att=0`，未进入 `ml_arm_sleep()`；延至 `cd88cg4-safe` 复测。
    - **附注**：用户反馈测试后期菜单栏电量图标消失（大概率由 `kill -9 WindowServer` 重启会话致 `ControlCenter` 异常引起，近期改动均未触碰电池/充电驱动；下一次重启后顺手查 `kern.unixnu_charger_diag` 与 `AppleSmartBattery`）。
  - **二轮集中修复并构建 `cd88cg4-safe`（2026-12-13，全部本地提交未推送，Not run on hardware）**：
    - 查重：`gh search prs --owner UniXNU` 查 `MaxNumLayers` / `PME_Turn_Off` / `pcie` / `ARMCPU_PSCI_DEBUG_WAKE`，查过，没有。
    1. **2 层 DPU 仅更新/仅禁用 Layer 1 光标与 `blank_state` 修复**（`GopFramebuffer @ fe0e092`、`UniXNU @ 9daefe97`，`NativeLegacyRequest.h` / `NativeLegacyDisplay.cpp`）：`native_legacy_blank_state()` 禁止在未关闭 Layer 0（bit 0）时误判全屏黑屏；新增 `native_legacy_layer1_only_state()` 与 `native_legacy_layer1_disable_only_state()`；`validateSwap()` 与 `kickOnce()` 支持仅更新 Layer 1（Mode 2 计数并拒绝、Mode 3 通过 `flipTopOnly()` + `pendingFlushMask` + `ScanReturn::kUnchanged` 在 DMA0/DMA1 独立刷出）与仅禁用 Layer 1（绝不 `directToBoot` / 刷黑 / 关背光，Mode 3 仅清 DMA 层）。`check-dpu-layers.py`（93 项 + 接线）、`check-scaled-swap.py`（含实提 `validateSwap`/`kickOnce` 场景 7）、`request-state.c`、`check-color-matrix.py`、`check-console-handoff.py` ALL PASS，`-Werror` 编译 OK（`__DATA` 6844 B，+0 B）。
    2. **TODO-3.2 Wi-Fi 休眠档位 3 完整 L2 掉电与 `T_PVPERL` 恢复序列**（`UniXNU-sheng @ e2cb7a0`，`ShengWifiSleepLink.h` / `WifiProbe.cpp`）：进 L2 时保存 `aspmWasOn`、关 ASPM L1、清端点 Command Bus Master/Memory Space、完成 `D3hot → PME_Turn_Off → L2_IDLE → LTSSM_EN=0 → PERST#=0` 后调用 `pcieHostTeardown()` 关停 QMP PHY、`PARF_PHY_CTRL` 与 `TCSR_PCIE_0_CLKREF_EN`；退 L2 时确保 GDSC/时钟/REFCLK 开启、完成 `pcieHostReinit()` 后等待 `SHENG_PCIE_T_PVPERL_MS (100 ms)` 再释放 `PERST#` 与开启 `LTSSM_EN`，先切 D0 再写回配置空间并按 `aspmWasOn` 恢复 ASPM L1；失败日志扩充打印 `lt/dbi/d0/d1/pl/ph/pr/p`。`check-wifi-sleep-link-host.py`（51 项 + 接线）与 `check-wifi-link-host.py` PASS，`-Werror` 编译 OK（`__DATA` 77580 B，+0 B）。
    3. **`ArmCpu` 熄屏驻留调试器会合预唤醒上限放宽至 50 ms**（`ArmCpu @ 3037d09`、`UniXNU @ eb644da3`，`ArmCpuPsciIdle.h`）：将 `ARMCPU_PSCI_DEBUG_WAKE_LIMIT_US` 从 `20000u` 调至 `50000u`，覆盖实测 >20 ms 大核唤醒尾部。`check-psci-idle-host.py`（263×2 项）、`check-sleep-host.py`（1053 项）、`check-mmio-access.py` PASS，`-Werror` 编译 OK（`__DATA` 10992 B，+0 B）。
    - **内核与镜像离线审计（ALL PASS，Not run on hardware）**：
      - 内核：`kernel.macho` SHA-256 `90eb3afccf92bfb17ee90993ca5a3aea2da3980a493bfcc38142c15cfa6bcae4`；
      - `kernel-segment-slack.py`：`__TEXT` `1939040 / 1945600 (+6560 B)`，`__DATA` `2637640 / 2637824 (+184 B)`；
      - `check-kernel-archive-flags.py` OK；符号与字串核验确认 `pcieHostTeardown`、`NativeLegacyDisplay::flipTopOnly` 及新 L2 诊断串均已编入内核；
      - 镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg4-safe-12g.img`（`210,919,424 B`，SHA-256 `3e42fda566b8aa64e954ddf9f7c54ebcdb76e930fd6f8bd9168d01cd6628971f`；payload SHA-256 `90b05dcb54d45274a4fd54bbf4681e147f6cef7305ab12c022922fda1f187146`），启动参数 `985` 字符（≤ 1000 B），NativeMetal CDHash `41a0e34bb05e8a0a2f6fe3b064c1d4c0d43d0fbb` 命中 `kernel.macho.trustcache`；溯源 `UniXNU/out/provenance/cd88cg4-safe-12g-images.json`；OS DMG `/tmp/unixnu-os-26C5035r` 已卸载。
      - **推荐上机验证顺序**（获用户当次同意后 `fastboot boot`）：(1) 基线回归（顺查电量图标与 `kern.unixnu_charger_diag`）+ 熄屏 `spindump` 验 `dbg to=0`；(2) `kern.unixnu_dpu_layers=3`（直接验证硬件 2 层 DMA0/DMA1 光标渲染 + 触屏隐藏光标不黑屏！也可先看 `=2` 计数）；(3) `kern.unixnu_wifi_sleep_off=3` 验退 L2 恢复联网（若失败直接看 `wifi_log` 里的完整 `lt/dbi/d0/d1/pl/ph/pr/p`）；(4) **先断开所有 SSH 会话（确保 `NetworkClientActive=0`）**，在平板本机终端测单核 PSCI 深睡 `kern.unixnu_sleep_psci=1073741828`（`0x40000004`）+ `sleep 2 && pmset sleepnow`，确认 `sleeps=1, pd=1` 后再测簇级 `1090519108`（`0x41000044`）；保持 `kern.unixnu_disp_dfps=0`。
  - **`cd88cg4-safe` 实机验证结果（2026-12-13 ~ 2026-12-14，用户同意后 `fastboot boot`，槽位 a，重试计数 7/7，仅内存启动）**：
    - **基线 + 33W PD 快充 + 菜单栏电量图标 PASS**：`hw.memsize=11232112640`，全部新开关默认值正确；菜单栏电量图标恢复正常（前次消失确认为 `kill -9 WindowServer` 引起 `ControlCenter` 异常）；`kern.unixnu_charger_diag` 实测 `battery st=4 pct=47`、`charger w=33`、`charger-pumps ok=1/1`。
    - **`ArmCpu @ 3037d09`（50 ms 预唤醒上限）熄屏 `spindump` PASS，零 panic**：`pmset displaysleepnow; sleep 6; spindump -noTarget 1` 正常返回 `SPINDUMP_RC=0`，`[cpu psci] mode=4 att=70 pd=70 | pd_cpu=0/0/0/14/14/14/14/14 | dbg wake=133 to=92 skip=4862 most_us=48811`（`to` 从 `289` 降至 `92`，偶尔尾部触及 ~48.8 ms，零崩溃）。
    - **2 层 DPU（`kern.unixnu_dpu_layers=3` + `killall -9 WindowServer`）触屏黑屏修复 PASS，普通小光标与偶发闪烁待定位**：
      - 触屏操作不再黑屏（`blank=6` 与 `slp=7 wk=7` 对齐，`"Current Display"` 保持在 `layer0`）；
      - 普通小光标仍未渲染（大幅度抖动放大后的软件光标可见）、屏幕偶发轻闪、`[dpu layers] mode=3 two_layer_swaps=0`；过滤 `WindowServer` 日志证实 120 Hz 报 `display 1 swap_end returned error e00002c2` 与 `Cursor disabled: failed set_cursor_surface`。反汇编 `IOMobileGraphicsFamily` 确认无独立 cursor selector，`set_cursor_surface` 仍走 `swap_submit → swap_queue → validateSwap()`，由 `cd88cg5` 实时导出 `[swap rejected]` 抓取精确字段。
    - **TODO-3.2 Wi-Fi 休眠（档位 2 PASS；档位 3 根因明确）**：
      - **档位 2（`kern.unixnu_wifi_sleep_off=2`，射频关 + WMI WoW + MHI M3 + ASPM L1，无 L2/`PERST#`）实机完全 PASS**：`[sleep] sleeps=1 lid=1 will=1 woke=1`、`[wifi sleep] en=2 off=1 on=1 already_off=0 now_off=0`、`[wifi sleep link] m3=1 m3_last=1 l2=0 lost=0`、`[wifi aspm] en=1`，唤醒后短暂重连即恢复 Wi-Fi 与 SSH；
      - **档位 3（`kern.unixnu_wifi_sleep_off=3`，+ PCIe L2 + `PERST#` + QMP PHY/REFCLK 掉电）仍退出 L2 失败（`back=0 lost=1`）**：新日志捕获完整主机侧状态 `wifi: PCIe L2 exit fail lt=00 dbi=11317cb d0=ed1700 d1=8200000 pl=100 ph=0 pr=3 p=2`（DBI 正常、QMP PHY 2 次轮询即锁相、PIPE 时钟已解挂、`PERST#` 已高、`LTSSM_EN` 已置位，停在 `DETECT_QUIET`）。对照主线 Linux `ath12k` 与 `pcie-qcom.c`：保持 `WLAN_EN` 拉高停在 MHI M3 时拉低 `PERST#` 会令 WCN7850 PCIe EP PHY 无法重训，主线仅采用 MHI M3 + ASPM L1（档位 2）或整芯片 D3cold（切 `WLAN_EN` 并重载固件）。
    - **TODO-3.1a / 3.1b PSCI 深睡 2×2 矩阵实机结果（已断开 SSH 确保 `NetworkClientActive=0`）**：
      - **单核 `0x40000004`（`1073741828`）实机完全 PASS**：`[sleep psci] state=0x40000004 att=1 pd=1 inl=0 err=0 rc=0 tick_refused=0 src=613 wdt_off=1 wdt_on=1 wdt_rc=0`；
      - **簇级 `0x41000044`（`1090519108`）实机完全 PASS**：`[sleep psci] state=0x41000044 att=2 pd=2 inl=0 err=0 rc=0 src=240 wdt_off=2 wdt_on=2 wdt_rc=0`（`lid=4`、`[disp pm] err=0 wk_ms=143`）；
      - **簇级 `0x41000044` + `kern.unixnu_sleep_system=3`（RPMh TCS 3..6 + PDC 120）实机完全 PASS**：`[sleep psci] att=3 pd=3 err=0 src=240`、`[sleep sys] en=3 sets=1 cleared=1 votes=6 pdc=0x30000 lid_armed=1 err=0 awake_irq=1`、`[sleep sys pdc] off_bank=0x0 off_cfg=0x4 masked=1`；
      - **系统级 `0x4100c344`（`1090569028`）+ `sleep_system=3`（含 `mmcx.lvl` 降票）**：实机唤醒后黑屏，但解码 `kern.unixnu_prev_log` 证实**并未睡死**——内核在 `IOCPUSleepKernel` 休眠 56.5 s 后由开盖干净唤醒（`woke by lid (intid 240) after 56495 ms; sleeps 7, cpu_off failures 0, phase 5`），全部 8 核、`QcomIris` 4K HEVC（860 帧）、蓝牙、键盘壳与触控全部存活 2 分钟以上，**唯独显示黑屏**——因 `ShengSleepSystem` 在 RPMh 休眠集里拉低了共享电源轨 `mmcx.lvl`，使 `disp-standby=3` 保持供电且不做冷重初始化的 `DISP_CC_MDSS_CORE_GDSC` / MDSS 掉电丢状态；
      - **系统级 `0x4100c344` + `sleep_system=2`（仅 PDC、无 RPMh 休眠集）**：进入 `CPU_SUSPEND(0x4100c344)` 后硬件自动复位进 fastboot（解码 `kern.unixnu_prev_log` 停在睡眠入口、无 panic 刷盘），证实 `0x4100c344` **必须携带 RPMh 休眠集（bit 0）**。
  - **三轮定向修复与实时诊断补强，构建 `cd88cg5-safe`（2026-12-14，全部本地提交未推送，Not run on hardware）**：
    - 查重：`gh search prs --owner UniXNU` 查 `mmcx` / `IOMFBNumLayers` / `ShengSleepSystem`，查过，没有。
    1. **TODO-3.1b `0x4100c344` 系统级深睡拆分 `MMCX` 降票为独立 opt-in 位**（`UniXNU-sheng @ 4907efb`，`ShengSleepSystem.{h,cpp}` / `tests/sheng_sleep_system_host.c` / `scripts/check-sleep-system-host.py`）：新增 `SHENG_SLEEP_SYS_MMCX = 8u`（`SHENG_SLEEP_SYS_ALL = 15u`，须与 bit 0 `SHENG_SLEEP_SYS_RPMH` 同开）与 `sheng_sleep_system_want_mmcx()`，将 `VideoProbe` 的 `mxc.lvl`/`mmcx.lvl`/`MM1` 降票移出 `SHENG_SLEEP_SYS_RPMH`，使 `kern.unixnu_sleep_system=3` 仅降 DDR/LLCC 内存 BCM 并武装 PDC 120、保持 `MMCX` 供电以供 `disp-standby=3` 下的 MDSS/DPU 亮屏恢复。主机测试 `check-sleep-system-host.py`（224 项 + 接线）PASS，`-Werror --data` 编译 OK（`ShengSleepSystem.cpp` `__DATA` `44 B`，`+0 B`）。
    2. **实时 `[swap rejected]`（支持 Layer 1..3 矩形/类名回退）与 `[backlight]` 导出至 `kern.unixnu_disp_diag`**（`UniXNU-sheng @ 452b58a`，`LegacyDisplayProbe.cpp` / `BootDiagExport.c`）：`recordRejectedSwap()` 在 `surfaces[0]` 为空时回退取首个非空层（1..3）的源/目标矩形（`+16 * layer`）与类名；`unixnu_disp_diag()` 以 `BL_DC_STR`（`__DATA_CONST`）实时输出 `[swap rejected]`、`[swap rejected 2]`（当 `rejected_count > 0`）与 `[backlight]`（`st/req/lvl/a/b/xerr/irq/last/mode/to/done`），同步更新 `unixnu_sleep_system` 描述字符串。回归测试 `check-wifi-sleep-link-host.py`（51 项）、`check-wifi-link-host.py`、`check-display-standby-host.py`（520×2 项）、`check-boot-log-host.py` PASS；`-Werror --data` 编译 OK（`LegacyDisplayProbe.cpp` `9888 B`、`BootDiagExport.c` `4308 B`，均为 `+0 B`）。
    - **内核与镜像离线审计（ALL PASS，Not run on hardware）**：
      - 内核：`kernel.macho` SHA-256 `e9c490a23aff6b982285aaff705a479decf26b95f6dc1f9cd86a898ebf02fd23`；
      - `kernel-segment-slack.py`：`__TEXT` `1939040 / 1945600 (+6560 B)`，`__DATA` `2637640 / 2637824 (+184 B)`（+0 B）；
      - `check-kernel-archive-flags.py` OK；`strings -` 确认 `[swap rejected]`、`[swap rejected 2]`、`[backlight] st=%d` 与 `8=also drop mmcx/mxc/MM1` 均已编入 `__DATA_CONST`；
      - 镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg5-safe-12g.img`（`210,919,424 B`，SHA-256 `bb6778091bfe632a80afe836cc3e725f6f0bb7e9b46bce51d3bc314674123d48`；payload SHA-256 `2df7dadc9739cdca943df15d37f7d72b488005deefea33af4af7d07dd4196207`），启动参数 `985` 字符（≤ 1000 B），NativeMetal CDHash `41a0e34bb05e8a0a2f6fe3b064c1d4c0d43d0fbb` 命中 `kernel.macho.trustcache`；溯源 `UniXNU/out/provenance/cd88cg5-safe-12g-images.json`；OS DMG `/tmp/unixnu-os-26C5035r` 已卸载。
      - **推荐上机验证顺序**（获用户当次同意后 `fastboot boot`）：(1) 先断开全部 SSH，在平板本机终端测 **`0x4100c344` 系统级深睡（`kern.unixnu_sleep_psci=1090569028`）+ `kern.unixnu_sleep_system=3`（不降 MMCX）+ `kern.unixnu_wifi_sleep_off=2`（MHI M3）**，合盖休眠 ≥10 s 后开盖，验证亮屏唤醒 + Wi-Fi 恢复，并读 `[sleep psci]`、`[sleep sys]`、`[disp pm]`、`[backlight]`；(2) 测 **`kern.unixnu_dpu_layers=3` + `sudo killall -9 WindowServer`**，立即读 `sysctl -n kern.unixnu_disp_diag | grep -E '^\[swap rejected|^\[dpu layers'` 抓下 `set_cursor_surface` 被拒请求的精确字段用于根治 2 层光标；**继续保持 `kern.unixnu_disp_dfps=0`**。
  - **新问题定位与修复：macOS 27.3 应用列表（`Apps.app`）不显示用户新安装的 App 图标、但打应用名可以检索到 → `UniXNU-sheng @ e849098` & 构建 `cd88cg6-safe`（2026-12-14，Not run on hardware）**：
    - **查重**：`gh search prs --owner UniXNU` 查 `AppDirectory` / `ATXApp` / `Apps.app` / `volume group` / `MNT_EXT_ROOT_DATA_VOL`，查过，没有。
    - **实机取证与根因（On hardware 对照主机 macOS 27.2.1）**：
      - macOS 27.3 下点击 `Apps.app` 经 `Dock` 触发 `com.apple.campo`（`/System/Applications/Siri AI.app`）渲染 `com.apple.spotlight.zkw.apps`（`SPUISAppBrowseSectionBuilder`），其应用目录由 **`duetexpertd` / `ATXAppDirectoryClient`** 提供；
      - 平板实测 `ATXAppDisplayIdentifiers.allIdentifiers` 仅返回 **61 个系统应用、`non-apple = 0`**，`~/Library/DuetExpertCenter/UICaches/AppDirectory` 仅含 44 个 `/System/Applications` 苹果自带应用（全部第三方应用及 Safari 均缺失），而主机 macOS 27.2.1 返回 `271` 个（`non-apple = 202`）；
      - 反汇编 `AppPredictionClient` 的 `+[ATXAppDisplayIdentifiers supportsAppWithRecord:]`（`block_invoke` + `block_invoke_2`）定位精确根因：白名单由 `NSSearchPathForDirectoriesInDomains(NSApplicationDirectory, NSAllDomainsMask, YES)` 加 `"/System/Volumes/Preboot/Cryptexes/App/System/Applications"` 构成；`block_invoke_2` 对每条 `LSApplicationRecord.URL` 仅调用 **`URLByStandardizingPath`** 后做 `hasPrefix:` 匹配；
      - 因 `macos-owner-volume-group.patch` 未开启 VFS 卷组（同 Issue #16 `appstoreagent` 根因），LaunchServices 将全部 `/Applications/` 与 `~/Applications/` 应用登记为 `/System/Volumes/Data/Applications/...` 与 `/System/Volumes/Data/Users/.../Applications/...`（且 Safari 因 `bindfs` 绑定 `/private/var/ngpu/preboot` 被登记为小写 `/System/Volumes/preboot/Cryptexes/App/...`）；`URLByStandardizingPath` 保留原样前缀导致 `supportsAppWithRecord:` 拒绝全部 14 个用户应用与 Safari（而按名字检索走 Spotlight 元数据索引 `mdfind`/`SPApplicationQuery`，本身支持 `/System/Volumes/Data/Applications/`，所以能搜到）；
      - 实测平板 `F_GETPATH` / `fsgetpath` 与 `-[NSURL URLByResolvingSymlinksInPath]` 均能准确将上述路径还原为 `/Applications/...`、`/Users/.../Applications/...` 及规范大写 `/System/Volumes/Preboot/Cryptexes/App/System/Applications/Safari.app`，在全部 305 条 `LSApplicationRecord` 上模拟验证精确找回全部 13 个用户第三方应用 + Safari、`lost = 0`；且 `ATXAppDirectoryOrderingProvider._initCategories` 启动时自动调用 `_ensureCategoryConsistency` 增量补齐分类缓存。
    - **修复（零内核重编、保留 APFS 封签/SIP/AMFI、`UniXNU-sheng @ e849098`，本地未推送）**：
      - 在 `UniXNU-sheng/board.toml` `os_overrides."macos-27.3-26C5035r".payload.text_fixups` 追加第 4 条 4 字节签名文本修补：`"dyld_shared_cache_arm64e.11,7389ac4,cbce2794,7bd32294"`，将 `AppPredictionClient` `__50+[ATXAppDisplayIdentifiers supportsAppWithRecord:]_block_invoke_2 + 0x38`（`vm 0x1af789ac4`，`dyld_shared_cache_arm64e.11` 文件偏移 `0x7389ac4`）对 `objc_msgSend$URLByStandardizingPath`（`0x1b017d5f0`）的 `bl` 重定向至同一子缓存内共享同一 `_objc_msgSend`（`0x1b0000800`）的 `objc_msgSend$URLByResolvingSymlinksInPath` stub（`0x1b003e8b0`）。
    - **主机验证与 `cd88cg6-safe` 离线审计（ALL PASS，Not run on hardware）**：
      - `clang -arch arm64e` + `objdump -d` 核验 `cbce2794`（`bl +0x9f3b2c -> 0x1b017d5f0`）与 `7bd32294`（`bl +0x8b4dec -> 0x1b003e8b0`）；
      - `UniXNU/tests/codesign/test_text_fixup.py --source ...ubc_subr.c`：**9/9 OK**；针对 `dyld_shared_cache_arm64e.11+0x7389ac4` 的真实 XNU `ubc_subr.c` 探针（4 KiB 驻留打补丁 + 4 KiB/16 KiB 懒/急重验 + 1 bit 篡改拒绝）：**ALL PASSED**；`UniXNU/scripts/check-unixnu.py`：**PASS**；
      - 复用 `cd88cg5` `kernel.macho`（`e9c490a2…`，`__TEXT +6560 B`、`__DATA +184 B`），仅更新 payload/ADT 构建 **`cd88cg6-safe`**（同时包含 `cd88cg5` 全部修复与本项 Apps 列表修复）：
        - 镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg6-safe-12g.img`（`210,919,424 B`，SHA-256 `af86be166ef67bec7e26f9800c322fab56a9ab40c5416e2728b3d81265ead739`；payload SHA-256 `40fa99a50ca3add22009f5f6edcf479efd5bbc3b3d9daf2577e1bbfa5e2ba2d6`）；
        - ADT 审计：`kernel.macho.adt`（`18564 -> 18620 B`，`+56 B`）中 `/chosen/text-fixups` 4 条目齐全并命中 `dyld_shared_cache_arm64e.11,7389ac4,cbce2794,7bd32294`；启动参数 `985` 字符（≤ 1000 B）；NativeMetal CDHash `41a0e34bb05e8a0a2f6fe3b064c1d4c0d43d0fbb` 命中 `kernel.macho.trustcache`；溯源 `UniXNU/out/provenance/cd88cg6-safe-12g-images.json`；OS DMG `/tmp/unixnu-os-26C5035r` 已卸载。
      - **推荐 `cd88cg6-safe` 上机验证顺序**（获用户当次同意后 `fastboot boot`，一次涵盖本项与 `cd88cg5` 全部待测项）：(1) 登录后检查 `Apps.app` 应用列表是否出现所有已安装的第三方 App 与 Safari（同时查 `ioreg` `/chosen/text-fixups` 4 条目、内核日志 `dyld_shared_cache_arm64e.11+0x7389ac4 (4 bytes) applied` 及 `ATXAppDisplayIdentifiers.allIdentifiers` 非苹果计数）；(2) 断开全部 SSH，在平板本机终端测 `0x4100c344` + `sleep_system=3`（不降 MMCX）+ `wifi_sleep_off=2`；(3) 测 `dpu_layers=3` + `killall -9 WindowServer` 抓实时 `[swap rejected]` 字段。
  - **`cd88cg6-safe` 实机验证结果（2026-12-14，用户同意后 `fastboot boot`，槽位 a，重试计数 7/7，仅内存启动）**：
    - **第 1 项（Apps 列表 `AppPredictionClient` 修补 `UniXNU-sheng @ e849098`）实机完全 PASS**：
      - 用户目视确认 Apps 列表图标已全部恢复正常；
      - 实机验证 `/chosen/text-fixups` 4 条目齐全，且 `ATXAppDisplayIdentifiers.allIdentifiers` 由修复前的 `total=61, non_apple=0, safari=False` 提升至 **`total=75, non_apple=13, safari=True`**（全部 13 个用户第三方应用与 Safari 完整找回）。
    - **第 2 项（2 层 DPU `kern.unixnu_dpu_layers=3` + `killall -9 WindowServer`）根因 100% 锁定**：
      - 首次抓到实时 `[swap rejected]`：`acc=21281 rej=384 r=3 st=1/0/0 op=0/0/0 wh=3048x2032 s=.../0/0/0 cls=IOSurface`、`rect0=0,0,128,128 rect1=770,0,128,128`、`[dpu layers] mode=3 two_layer_swaps=0`；
      - 同步反汇编主机 macOS 27.2.1 与平板实机 `26C5035r` 的 `QuartzCore`（`CA::WindowServer::IOMFBDisplay::IOMFBDisplay`）与 `IOMobileFramebuffer.framework` 确认：因 `WindowServer` 不在 `vmm_hide` 中，`MGGetBoolAnswer("IsVirtualDevice")` 返回 `TRUE`，代码跳入虚拟设备分支调用 `IOMobileFramebufferCopyProperty(fb, CFSTR("CursorPlane"))` 读取顶层 `CursorPlane` 属性；该属性缺失时直接跳过裸机默认 `cursor_layer` 赋值，使 `self->cursor_layer` 保持为 `0`，导致每次 `128×128` 光标更新都错发到 **Layer 0**（`st=1/0/0`），被 `validateSwap()` 以 `r=3` 拒绝；
      - 同时查验 `NativeUfs.cpp`（DPU SMMU 映射 `attrs = (1ULL<<10)|(1ULL<<6)` 非相干）与 XNU `osfmk/arm/caches.c`（`__ARM_COHERENT_IO__` 下 `clean_dcache64`/`flush_dcache64` 退化为纯 `dsb sy` 空操作），提前识别出 CPU 绘制的硬件光标表面必须通过显式 ARM64 `dc cvac` + `dsb sy` 刷至 PoC DRAM，否则 DMA0/DMA1 会读到脏缓存/零像素。
    - **第 3 项（系统级 PSCI 深睡 `0x4100c344` + `sleep_system=3` 单变量隔离收口）**：
      - 测试 A（`0x4100c344` + `sleep_system=3` + `wifi_sleep_off=2`）：开盖直接硬件复位进 fastboot；解码 `kern.unixnu_prev_log`（`uptime=530s`、`slots=264`、`msgbuf=131072 B`，`/Library/Logs/DiagnosticReports/` 零 kernel panic）证实日志停在 `ON_STATE->SLEEP_STATE`（与 `cd88cg4` `sleep_system=2` 一致），且 `kern.unixnu_cpufreq` 证实 `mem_bcm enabled=1 ready=1 sends=1186`（SH0/MC0/ACV 均已投票）；
      - 测试 B（单变量隔离：`0x4100c344` + `sleep_system=3` + `wifi_sleep_off=0`，拔掉 USB、无 SSH）：同样直接硬件复位进 fastboot；
      - 结合 `cd88cg4`（6 票 `SH0/MC0/ACV + mxc.lvl + mmcx.lvl + MM1` 干净休眠 56.5 s 唤醒，仅因降 `mmcx.lvl` 令显示黑屏）与 `cd88cg6`（仅降 3 票 `SH0/MC0/ACV` 硬件复位）构成完整 4 点证据矩阵：证明 `wifi_sleep_off=2` 无辜，而 `4907efb` 把 SoC 级耦合轨 `mxc.lvl` 与 `mmcx.lvl`/`MM1` 一起移出 `SHENG_SLEEP_SYS_RPMH` 导致 `0x4100c344` 复位。
  - **四轮根因修复并构建 `cd88cg7-safe`（2026-12-14，全部本地提交未推送，Not run on hardware）**：
    - 查重：`gh search prs --owner UniXNU` 查 `CursorPlane` 与 `mxc.lvl`，查过，没有。
    1. **2 层 DPU 硬件光标根因修复与非相干 PoC 缓存清理**（`GopFramebuffer @ 4a8607f`、`UniXNU @ 4435f1f7`，`NativeLegacyDisplay.cpp` / `Test/check-dpu-layers.py`）：
       - `publishLayers(unsigned n)` 在 `n >= 2` 时发布顶层 `CursorPlane = 1`（`n < 2` 时 `removeProperty("CursorPlane")`），令 QuartzCore `IsVirtualDevice` 分支将硬件光标正确绑定至 **Layer 1**；
       - `DirectSlot` 新增按需缓存的 `IOMemoryMap *topMap`（槽位驱逐时于 `memory->complete()` 前释放），`programTop()` 在写 DMA0/DMA1 寄存器前对 `<= 1 MiB` 顶层表面（覆盖 `128×128` 64 KiB / `256×256` 256 KiB 光标，跳过大尺寸 GPU 合成层）调用 `cleanTopCache()` 执行 `dsb ish` + 按 `CTR_EL0` 步长循环 `dc cvac` + `dsb sy`。
       - 主机验证：`check-dpu-layers.py`（93 项 + 接线含 `CursorPlane`/`dc cvac`/`topMap`）、`check-scaled-swap.py`、`check-color-matrix.py`、`check-console-handoff.py`、`request-state.c` ALL PASS；实录 `compile-command.json` + `-Wall -Wextra -Werror` 编译 OK（`NativeLegacyDisplay.cpp` `__DATA` `6844 B`，`+0 B`）。
    2. **TODO-3.1b `0x4100c344` 系统级深睡 RPMh 电源轨精细拆分**（`UniXNU-sheng @ c511c9d`，`ShengSleepSystem.{h,cpp}` / `BootDiagExport.c` / `tests/sheng_sleep_system_host.c` / `scripts/check-sleep-system-host.py`）：
       - 将 `VideoProbe` 的耦合轨 `mxc.lvl` 保留回 `SHENG_SLEEP_SYS_RPMH`（bit 0，令 `control=3` 下发 4 票 `SH0/MC0/ACV + mxc.lvl`，刚好装入单 TCS 3/5 且不截断 VCD）；
       - 保留 `mmcx.lvl` 由 `SHENG_SLEEP_SYS_MMCX`（bit 3 = `8`）单独门控；
       - 将 `MM1`（`bcm_mm1`）独立拆分至 `SHENG_SLEEP_SYS_MM1`（bit 4 = `16`，`SHENG_SLEEP_SYS_ALL = 31`，新增 `sheng_sleep_system_want_mm1()`，同步更新 `BootDiagExport.c` `BDE_DC` 描述），同一镜像免重编即可实测 `3`（保 `mmcx+MM1`）、`19`（仅保 `mmcx`）、`27`（`cd88cg4` 6 票基线）。
       - 主机验证：`check-sleep-system-host.py`（259 项含 4/5/6 票 TCS 规划 + 接线）、`check-boot-log-host.py`、`check-sheng-sleep-host.py`（467+6 项）、`check-display-standby-host.py`（520×2 项）ALL PASS；`check-board-compile.py --data` 编译 OK（`ShengSleepSystem.cpp` `44 B`、`BootDiagExport.c` `4308 B`，均为 `+0 B`）。
    - **内核与镜像离线审计（ALL PASS，Not run on hardware）**：
      - 内核：`kernel.macho` SHA-256 `ac4b39ed07a8d1fcfc06a6d20eb091e2af0d3b287252b1469a1ebd62c4a26ec2`（payload 封签拷贝 `00d96ebaeb323922a93eb4594bcb08e77e4dbaafd6a241660f37e6ac6ef41530`）；
      - `kernel-segment-slack.py`：`__TEXT` `1939056 / 1945600 (+6544 B)`，`__DATA` `2637640 / 2637824 (+184 B)`（`+0 B`）；
      - `check-kernel-archive-flags.py` OK；反汇编与 `strings -` 核验 payload 内 `kernel.macho` 包含 `CursorPlane`、`1=RPMh sets (+mxc) ... 8=also drop mmcx.lvl, 16=also drop MM1` 以及 `NativeLegacyDisplay::programTop` 内 `dc cvac` + `dsb sy`；
      - 镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg7-safe-12g.img`（`210,919,424 B`，SHA-256 `03edd04ce22783f2dbf0c2cd3731fbf6aa50b0a06ec9e872393bf69b0d8dd442`；payload SHA-256 `b6a870bcee7b7c6a72f71f78b6091b1734c784721dad313c410621c72121391f`）；
      - ADT 审计：`kernel.macho.adt`（`18,620 B`）`/chosen/text-fixups` 4 条目齐全（含 `dyld_shared_cache_arm64e.11,7389ac4,cbce2794,7bd32294`）；启动参数 `985` 字符（≤ 1000 B）；NativeMetal CDHash `41a0e34bb05e8a0a2f6fe3b064c1d4c0d43d0fbb` 命中 `kernel.macho.trustcache`；溯源 `UniXNU/out/provenance/cd88cg7-safe-12g-images.json`；OS DMG `/tmp/unixnu-os-26C5035r` 已卸载。
      - **推荐 `cd88cg7-safe` 上机验证顺序**（获用户当次同意后 `fastboot boot`）：
        1. **2 层 DPU 硬件光标**：执行 `sudo sysctl -w kern.unixnu_dpu_layers=3 && sudo killall -9 WindowServer`，重新登录后检查普通小鼠标是否清晰可见、移动流畅且触屏隐藏光标不黑屏，同时核对 `ioreg -lw0 -c NativeLegacyDisplay | grep CursorPlane` 与 `sysctl -n kern.unixnu_disp_diag | grep -E '^\[dpu layers|^\[swap rejected'`（预期 `two_layer_swaps > 0`、`composed > 0`、`rej` 不再随光标暴涨）；
        2. **系统级 PSCI 深睡 `0x4100c344`（断 SSH、拔 USB、先测 `wifi_sleep_off=0` 单变量）**：在平板本机终端执行 `sudo sysctl -w kern.unixnu_sleep_psci=1090569028 kern.unixnu_sleep_system=3 kern.unixnu_wifi_sleep_off=0`（4 票：`SH0/MC0/ACV + mxc.lvl`，保 `mmcx.lvl` 与 `MM1`），合盖 ≥10 s 再开盖看是否亮屏干净唤醒且 `[sleep psci] pd>=1`、`[sleep sys] votes=4`；若仍进 fastboot，再测 `kern.unixnu_sleep_system=19`（5 票：`+ MM1`，仅保 `mmcx.lvl`）；一旦亮屏唤醒成功，再叠加 `kern.unixnu_wifi_sleep_off=2`（MHI M3）做联合验证；**继续保持 `kern.unixnu_disp_dfps=0`**。
  - **`cd88cg7-safe` 实机验证结果（2026-12-14，用户同意后 `fastboot boot`，槽位 a，重试计数 7/7，仅内存启动）**：
    - **第 1 项（2 层 DPU `kern.unixnu_dpu_layers=3` + `killall -9 WindowServer`）— `CursorPlane=1` 实机生效，锁定 SM8550 DPU Source Split（`last=-2`）**：
      - `ioreg` 确认 `"IOMFBNumLayers" = {"MaxNumLayers"=2}` 与 `"CursorPlane" = 1`；
      - `[dpu layers]` 实时捕获 **`mode=3 two_layer_swaps=5573 src=128x128 dst=702,180 fmt=0x42475241 composed=0 without=5573 last=-2`**，证实 WindowServer 已正常提交双层 `st=3/0/0` 请求（Layer 0 = `3048×2032`、Layer 1 = `128×128` BGRA 光标，且坐标随触控板实时移动 `10,10 → 702,180`）；
      - `last = -2`（`NATIVE_DPU_NO_SPLIT`）证明 `sheng` UEFI 启用了 SM8550 DPU 9.0 **`DPU_MIXER_SOURCESPLIT`**（配对混合器 `LM0`/`LM1` 同挂 `VIG0`+`VIG1`，且 `VIG1 OUT_XY.x = width / 2`）；原 `native_dpu_discover()` 拒收该拓扑导致全部 5573 帧双层 swap 被 `validateSwap()` 拒绝（背光亮但画面黑屏，动触控板后左上角光标消失，`WindowServer` 占 70% CPU / 99% GPU；切回 `kern.unixnu_dpu_layers=1 && killall -9 WindowServer` 立即恢复桌面）。
    - **第 2 项（系统级 PSCI 深睡 `0x4100c344` + `sleep_system=3` + `wifi_sleep_off=0`，拔 USB、无 SSH）**：
      - 下发 4 票（`SH0/MC0/ACV + mxc.lvl`，保 `mmcx.lvl` 与 `MM1`）后合盖直接黑屏复位进 fastboot；
      - 与 `cd88cg4`（6 票成功休眠 56.5 s 唤醒）的差异现已收窄到最后 2 票（`MM1` 与 `mmcx.lvl`），下一轮直接测已内置的 **`kern.unixnu_sleep_system=19`**（5 票：`+ MM1`，仅保 `mmcx.lvl`）即可最终定性 `MM1` vs `mmcx.lvl`。
    - **附：亮屏功耗只读采样（`sheng_power_probe.sh`，30 s，重登后启动突刺阶段）**：`killall -9 WindowServer` 重登后 2 分钟内全量自启（Steam `114.5%` + WindowServer `106.4%` + QQ `51.9%` + `duetexpertd 46%`，Load Avg `65`、`cpu7 93.9 °C`）实测均值 `10.73 W`（`7.96~11.81 W`，`L3=1805 MHz`、`mem_tier=2`、`bright_save=1`，电池 `pmset` 仍为默认 `sleep 0`）；待稳态桌面再采一次干净基准与 `bright_save=2` 对比。
  - **五轮根因修复并构建 `cd88cg8-safe`（2026-12-14，全部本地提交未推送，Not run on hardware）**：
    - **2 层 DPU SM8550 Source Split 混合器对支持**（`GopFramebuffer @ 80235d7`、`UniXNU @ 283ee56c`，`NativeDpuLayers.h` / `NativeLegacyDisplay.cpp` / `Test/test_dpu_layers.cpp`；对照 `ianchb/sm8550-mainline` `dpu_hw_ctl.c` / `dpu_hw_lm.c` / `dpu_9_0_sm8550.h` 与 `caihong` `PadDpuScanout.inc`）：
      - `native_dpu_discover()` 识别配对 Source Split 混合器（两个 LM 同时携带 `VIG0`+`VIG1` 且 stage 一致），并检查 `VIG1 OUT_XY.x`（`0x6010`：`width / 2` 为共享配对坐标、`0` 为独立混合器坐标）；
      - `native_dpu_top_plan()` 按 `pairCoords` 输出 `DMA1` 的 `out.x`（`[half, width)` 而非 `[0, half)`）；
      - `native_dpu_top_writes()` 在 Source Split 模式下将活跃 `DMA0`/`DMA1` 的 stage 字段同步写入配对的两个 `CTL_LAYER` 寄存器；
      - `dpuSetupLoad()` 传入 `VIG1 OUT_XY.x` 并一次性 `IOLog` 打印 `rc/split/pair/lm/st/ctl/fetch/vig1xy`。
      - 主机验证：`check-dpu-layers.py`（117 checks 含 Source Split 跨中缝/右半屏/clear + 接线）、`check-scaled-swap.py`、`check-color-matrix.py`、`check-console-handoff.py`、`request-state.c` ALL PASS；`NativeLegacyDisplay.cpp` `-Wall -Wextra -Werror --data` 编译 OK（`__DATA` `6844 B`，`+0 B`）。
    - **内核与镜像离线审计（ALL PASS，Not run on hardware）**：
      - 内核：`kernel.macho` SHA-256 `a41dfcd00ddef1e666827162d43d3149033e251c20ce0f22ae54ffa718ca5535`（payload 封签拷贝 `795b3a40d81fc543b8dcaaf4ad486d385cb0b12119f5e395cabe1c4326c4133d`）；
      - `kernel-segment-slack.py`：`__TEXT` `1939144 / 1945600 (+6456 B)`，`__DATA` `2637640 / 2637824 (+184 B)`（`+0 B`）；
      - `check-kernel-archive-flags.py` OK；payload 内 `kernel.macho` 字符串核验命中 `CursorPlane`、`NativeLegacyDisplay: dpu setup rc=` 与 `16=also drop MM1`；
      - 镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg8-safe-12g.img`（`210,919,424 B`，SHA-256 `06d8f8f91141272d3394dd8e46e5112257d4044d1b5c84af90f2c2ce93a34308`；payload SHA-256 `5ea59af782ac676ad16de3b38a4ed80d4d9f528d8ed53aa24fc00e261dd1d3d5`）；
      - ADT 审计：`kernel.macho.adt`（`18,620 B`）`/chosen/text-fixups` 4 条目齐全；启动参数 `985` 字符（≤ 1000 B）；NativeMetal CDHash `41a0e34bb05e8a0a2f6fe3b064c1d4c0d43d0fbb` 命中 `kernel.macho.trustcache`；溯源 `UniXNU/out/provenance/cd88cg8-safe-12g-images.json`；OS DMG `/tmp/unixnu-os-26C5035r` 已卸载。
      - **推荐 `cd88cg8-safe` 上机验证顺序**（获用户当次同意后 `fastboot boot`）：
        1. **2 层 DPU Source Split 硬件光标**：执行 `sudo sysctl -w kern.unixnu_dpu_layers=3 && sudo killall -9 WindowServer`，重登录后确认桌面正常显示、小光标在左半屏/跨中缝 `x=1524`/右半屏均清晰可见流畅、触屏隐藏光标不黑屏，并核对 `[dpu layers]`（预期 `composed > 0, last=0`）与内核 `dpu setup` 日志；
        2. **系统级 PSCI 深睡 `0x4100c344` + `sleep_system=19`**（断 SSH、拔 USB）：平板本机终端执行 `sudo sysctl -w kern.unixnu_sleep_psci=1090569028 kern.unixnu_sleep_system=19 kern.unixnu_wifi_sleep_off=0`（5 票：`SH0/MC0/ACV + mxc.lvl + MM1`，仅保 `mmcx.lvl`），合盖 ≥10 s 再开盖最终定性 `MM1` vs `mmcx.lvl`；若亮屏唤醒则再叠加 `wifi_sleep_off=2` 联合验证；**继续保持 `kern.unixnu_disp_dfps=0`**。
  - **`cd88cg8-safe` 实机验证结果（2026-12-14，用户同意后 `fastboot boot`，槽位 a，重试计数 7/7，仅内存启动）**：
    - **第 1 项（2 层 DPU Source Split 硬件光标 `kern.unixnu_dpu_layers=3` + `killall -9 WindowServer`）— Source Split 硬件发现与 2 层合成实机跑通，并定位触控板黑屏的两处根因**：
      - 内核日志实测 Source Split 发现成功：`NativeLegacyDisplay: dpu setup rc=0 split=1 pair=1 lm=0,1 st=5,5 ctl=0x100002d/0x100002d fetch=0x30000 vig1xy=0x5f4`；
      - `[dpu layers]` 实测 `composed=2 last=0`，`[direct scanout]` `latch>50ms=0`（max `8.47 ms`），`ioreg` `"Current Display"` 确认同时挂载 `layer0`（`3048×2032`）和 `layer1`（`128×128` 光标）；
      - 触摸触控板后 39 ms（`Pointer movement started` 后）画面黑屏但背光仍亮（`[disp pm] fsm=2 gated=1 slp=2`）；实机日志 + `ioreg` `"Current Display"` 双重对比锁定根因：
        1. **背景伪层 swap 被误判成全屏黑屏（`NativeLegacyRequest.h`）**：触发 `frame 1 kind 1`（`directToBoot()` + 填黑 + standby）后，`"Current Display"` 中 `layer0` 与 `layer1` 均仍在位（对比 10 分钟后真熄屏 `frame 2 kind 1` 后 `layer0` 才被移除），证明该 swap 并未禁用 bit 0（仅置背景伪层 `0x80000000 / 0x80000000 / 0xff000000`），却绕过了 `(updated & 0xfU) && !(updated & 1U)` 守卫；随后 `directBoot=true / shownSlot=-1` 又令后续 160 次光标 `layer1Only` swap 全被拒（`r=2`）；
        2. **blank → standby 时序竞态（`NativeLegacyDisplay.cpp:1873` + `ShengDisplayStandby.cpp:1128`）**：紧随其后的正常帧（`swapId=14535`）在 `validateSwap()` 提前清了 `gPanelBlanked`，而排在前面的 blank 在 `kickOnce()` 末尾仍无条件调用 `sheng_display_standby_notify(true)`；且 500 ms 去抖窗口内 `gStandbyWaitNeeded` 仍为 `0`，`sheng_display_standby_wait_awake()` 不会取消 `wantOff`，500 ms 后将面板切入 standby；同步发现 `hwVblankTick()`/`vsyncTick()` 在 `!vsyncWanted()` 时未排空 `timedKickDeferred`，以及 `layer1_disable_only` 漏计 `native_legacy_direct[0]`。
      - 切回 `kern.unixnu_dpu_layers=1 && sudo killall -9 WindowServer` 立即恢复桌面（免重启）。
    - **第 2 项（Track B 系统级 PSCI 深睡 `0x4100c344` + `sleep_system=19` + `wifi_sleep_off=0`，断 SSH、拔 USB）— 6 点二分隔离最终定性**：
      - 5 票（`SH0/MC0/ACV + mxc.lvl + MM1`，仅保留 `mmcx.lvl`）合盖后**仍直接黑屏无法唤醒并复位进 fastboot**；
      - **完整 6 点实机证据矩阵收口**：`cd88cg4` 6 票（含 `mmcx.lvl`）成功深睡 56.5 s 并干净唤醒（仅因 `mmcx.lvl` 掉电令 `DISP_CC_MDSS_CORE_GDSC` 失电黑屏）；而 0 票（`sleep_system=2`）、3 票（`SH0/MC0/ACV`，有/无 Wi-Fi M3）、4 票（`+ mxc.lvl`）、5 票（`+ MM1`，仅差 `mmcx.lvl`）全部硬件复位进 fastboot；
      - **结论**：**`mmcx.lvl` 自身是 SM8550 AOP/RSC 进入系统级深睡 `0x4100c344` 的硬性前提**；在不实现完整 MDSS/DPU 9.0 + Dual-DSI PHY/PLL + 面板冷重初始化之前，生产安全休眠上限为已实机验通的簇级 PSCI **`0x41000044`**（`pd=3 rc=0`，144 ms 亮屏恢复 + `wifi_sleep_off=2` MHI M3 自动重连）。
  - **六轮根因修复并构建 `cd88cg9-safe`（2026-12-14，全部本地提交未推送，Not run on hardware）**：
    1. **背景伪层非黑屏化 + blank/standby 竞态与 `timedKickDeferred` 修复**（`GopFramebuffer @ 0855bfc`、`UniXNU @ 4f663308`，`NativeLegacyRequest.h` / `NativeLegacyDisplay.cpp` / `Test/{request-state.c,test_dpu_layers.cpp,check-dpu-layers.py,check-scaled-swap.py}`）：
       - `native_legacy_blank_state()` 强制要求 bit 0（`updated & 1U`，Layer 0 显式禁用）；新增 `native_legacy_background_only_state()`（`0x80000000 / 0x80000000 / 0xff000000`），作为不触碰 Layer 0/1 与 `gPanelBlanked` 的零开销 no-op 退队；
       - `validateSwap()` 仅对携带 Layer 0 表面的 swap 清除 `gPanelBlanked` 并唤醒 standby；`kickOnce()` blank 路径仅在 `gPanelBlanked && !pendingSwapRequest()` 时调用 `sheng_display_standby_notify(true)`；
       - `hwVblankTick()` / `vsyncTick()` 在 `!vsyncWanted()` 时同步排空 `timedKickDeferred`；`layer1_disable_only` `flipTopOnly(topOff)` 同步递增 `native_legacy_direct[0]`。
    2. **去抖窗口内 `gStandbyWaitNeeded` 提前武装**（`UniXNU-sheng @ e3f6a2c`，`ShengDisplayStandby.cpp` / `scripts/check-display-standby-host.py`）：
       - `sheng_display_standby_notify(true)` 在 `mode >= SOFT` 且未故障时立即置 `gStandbyWaitNeeded = 1`（`notify(false)` / `control(<SOFT)` 且 `AWAKE` 时清零），`standbyWaitAwakeSlow()` 在已处于 `AWAKE` 时清 `wantOff`/`offRequestedAt`/`gStandbyWaitNeeded` 后直接快返回，杜绝 500 ms 去抖期间活跃翻页无法取消 `wantOff` 的竞态。
    - **主机验证（ALL PASS）**：`check-dpu-layers.py`（121 checks + 接线）、`check-scaled-swap.py`（含 Test 8 背景伪层与 blank/standby 竞态回归）、`request-state.c`（ASan/UBSan）、`check-color-matrix.py`、`check-console-handoff.py`、`check-display-standby-host.py`（C/C++ 520×2 checks + 接线）、`check-sleep-system-host.py`（259 checks + 接线）；`check-board-compile.py --data`（`-Wall -Wextra -Werror`）：`NativeLegacyDisplay.cpp` `__DATA 6844 B (+0 B)`、`ShengDisplayStandby.cpp` `__DATA 36 B (+0 B)`。
    - **内核与镜像离线审计（ALL PASS，Not run on hardware）**：
      - 内核：`kernel.macho` SHA-256 `dceb443cd3233a934ff04602f2d311e72bd145b587e1edf7ba2ebffe0fd6455c`（payload 封签拷贝 `a6722f178f93efc35985b516ff57f0c785b15f135fa1280119f7a4d061aff8c2`）；
      - `kernel-segment-slack.py`：`__TEXT` `1939144 / 1945600 (+6456 B)`，`__DATA` `2637640 / 2637824 (+184 B)`（`+0 B`）；
      - `check-kernel-archive-flags.py` OK；payload 内 `kernel.macho` 字符串核验命中 `CursorPlane`、`NativeLegacyDisplay: dpu setup rc=` 与 `16=also drop MM1`；
      - 镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg9-safe-12g.img`（`210,919,424 B`，SHA-256 `480d3d41a8e6147a518737952d776586a0ebf4ed7a6af4b03b4b24067840cb86`；payload SHA-256 `e5132e878bb08e4b1b84e762bdaab803793573e87aeea1b20c6eb19aab74b0f5`）；
      - ADT 审计：`kernel.macho.adt`（`18,620 B`）`/chosen/text-fixups` 4 条目齐全（含 `dyld_shared_cache_arm64e.11,7389ac4,cbce2794,7bd32294`）；启动参数 `985` 字符（≤ 1000 B，经 `build-image-variants.sh` 补齐 `safe` 全套参数，`unixnu.toml` 与 `cd88cg8-safe-12g` 逐字一致）；NativeMetal CDHash `41a0e34bb05e8a0a2f6fe3b064c1d4c0d43d0fbb` 命中 `kernel.macho.trustcache`；溯源 `UniXNU/out/provenance/cd88cg9-safe-12g-images.json`；OS DMG `/tmp/unixnu-os-26C5035r` 已卸载。
      - **推荐 `cd88cg9-safe` 上机验证顺序**（获用户当次同意后 `fastboot boot`）：
        1. **2 层 DPU 硬件光标全链路回归**：执行 `sudo sysctl -w kern.unixnu_dpu_layers=3 && sudo killall -9 WindowServer`，登录后移动触控板（左半屏、跨中缝 `x=1524`、右半屏）、点击触屏隐藏光标再动触控板恢复光标，确认小光标清晰可见不黑屏、不误入 standby，并核对 `[dpu layers]`（预期 `composed` 持续增长、`without=0`、`last=0`）与 `[disp pm]`（`slp` 不再在活跃桌面递增）；
        2. **稳态亮屏续航基线 + `bright_save=2` 对比**（桌面静置后远程采 30 s `sheng_power_probe.sh`），以及按需应用 `scripts/tablet-power-policy.sh` 与日常稳定休眠组合（`kern.unixnu_sleep_psci=1090519108` `0x41000044` + `kern.unixnu_wifi_sleep_off=2`）。
  - **`cd88cg9-safe` 实机验证结果（2026-12-14，用户同意后 `fastboot boot`，槽位 a，重试计数 7/7，仅内存启动）**：
    - **待机误触发修复实机验证通过**：整个 2 层光标测试及黑屏期间 `[disp pm] fsm=0 gated=0 slp=0 wk=0`、`[backlight bl_en] off=0 on=0`、`[disp intf]` `fc` 持续 120 Hz 正常计数，**彻底消除活跃桌面误入面板 standby**；2 层 DPU 合成亦成功 latch 3 次（`composed=3`, `latch>50ms=0`, `max=8790us`，`ioreg` `"Current Display"` 命中 `layer1 dst_x=1970` 右半屏）。
    - **触控板闪屏并黑屏的精确根因实证**（硬件计数 + `kernelcache.decompressed` 反汇编 `IOMobileFramebufferLegacy::swap_apply_fences_gated` / `swap_signal_gated`）：
      - 实测计数精确满足不变量：`two_layer_swaps(172) - without(155) - composed(3) = 14 == blank(14) == to_boot(14)`（与 `cd88cg8-safe` 的 `164 - 160 - 2 = 2 == blank(2) == to_boot(2)` 同构），随后 155 次 `layer1Only` 光标移动全部因 `directBoot=true` 被 `r=2` 拒收。
      - 反汇编 `IOMobileFramebufferLegacy::swap_apply_fences_gated`（`0xfffffe000ac2b634..0x640`）与 `swap_signal_gated`（`0xfffffe000ac24838` / `0x48c0`）证实：`request + 0x47c`（`masks[1]`）并非静态 `disabled` 掩码，而是 **fence 完成掩码 `completed_mask`**。当 `validateSwap()` 放行 `layer1Only` 光标 swap（`surfaces[0]=NULL, surfaces[1]!=NULL`, `masks=2/0/0`）后，`swap_queue_finalize_gated()` 立即调用 `swap_apply_fences_gated()`；由于 CPU 绘制的光标 IOSurface 没有挂起 IOSurface fence，框架将 `masks[1]` bit 1 置 1（`2/0/0` → `2/2/0`）。随后 `NativeLegacyDisplay::kickOnce()` 仍调用 `native_legacy_layer1_only_state(masks[0], masks[1], masks[2])`，将 `2/2/0` 误判为不匹配，且下方 `blank` 路径缺乏 `native_legacy_blank_state` 守卫，直接掉进 `directToBoot()` + 全屏填黑（Layer 0 活跃时反复黑闪 14 次，静止后停在黑屏）。
  - **七轮根因修复并构建 `cd88cg10-safe`（2026-12-14，全部本地提交未推送，Not run on hardware）**：
    - **`kickOnce()` `layer1Only` / `layer1_disable_only` 按 `surfaces[1]` + `masks[0]` 分发 + `blank` 显式守卫**（`GopFramebuffer @ a743855`、`UniXNU @ 2308621b`，`NativeLegacyDisplay.cpp` / `Test/{check-scaled-swap.py,check-dpu-layers.py}`）：
      - `kickOnce()` 中 `!surface` 路径改用 `surfaces[1] && !(masks[0]&1U) && (masks[0]&2U)` 分发 `layer1Only`，免疫 `swap_apply_fences_gated` / `swap_signal_gated` 对 `masks[1]` 置位；
      - `!surfaces[1] && !(masks[0]&1U) && (masks[0]&2U)` 仅在 Layer 1 显式禁用时清 DMA 顶层（Layer 2/3 disable 保留 Layer 1）；
      - 全屏 `blank` 路径前置显式守卫 `if(surfaces[1] || !native_legacy_blank_state(masks[0],masks[1],masks[2]))` 安全 `finishTransfer()`，杜绝任何非 Layer-0 disable 请求落入 `directToBoot()` / 全屏填黑。
    - **主机验证（ALL PASS）**：`check-dpu-layers.py`（121 checks + 接线，校验 `kickOnce` 不再调用 `native_legacy_layer1_only_state` 且显式守卫 `blank`）、`check-scaled-swap.py`（新增 `2/0/0 → 2/2/0`、`0x80000002/0x80000000 → 0x80000002/0x80000002` 与 Layer 2/3 disable 回归，ASan/UBSan PASS）、`request-state.c`（ASan/UBSan PASS）、`check-color-matrix.py` PASS、`check-console-handoff.py` PASS；`check-board-compile.py --data`（`-Wall -Wextra -Werror`）：`NativeLegacyDisplay.cpp` `__DATA 6844 B (+0 B)`。
    - **内核与镜像离线审计（ALL PASS，Not run on hardware）**：
      - 内核：`kernel.macho` SHA-256 `1f934bc9835e0a91494dba3b2fb917d39382e15c3589806644b87cbd3b4d6234`（payload 封签拷贝 `fac67f8b2ba76134fecf4dfa3562bf4008120467f46cd6c0e283b91825bfa675`）；
      - `kernel-segment-slack.py`：`__TEXT` `1939144 / 1945600 (+6456 B)`，`__DATA` `2637640 / 2637824 (+184 B)`（`__TEXT`/`__DATA` 均为 `+0 B`）；`check-kernel-archive-flags.py` OK；
      - 镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg10-safe-12g.img`（`210,919,424 B`，SHA-256 `260158a23214dfdc5ade7ea4e975d5e5b5a02e77fbb0f56883d18a5a92b29782`；payload SHA-256 `8efcfdb7edcca0cdec703b1a09a5fe6700a422dfcc56ac358668031d831ee6bd`）；
      - ADT 审计：`kernel.macho.adt`（`18,620 B`）`/chosen/text-fixups` 4 条目齐全（含 `dyld_shared_cache_arm64e.11,7389ac4,cbce2794,7bd32294`）；启动参数 `985` 字符（≤ 1000 B，`unixnu.toml` 与 `cd88cg9-safe-12g` 逐字一致）；NativeMetal CDHash `41a0e34bb05e8a0a2f6fe3b064c1d4c0d43d0fbb` 命中 `kernel.macho.trustcache`；溯源 `UniXNU/out/provenance/cd88cg10-safe-12g-images.json`；OS DMG `/tmp/unixnu-os-26C5035r` 已卸载。
      - **推荐 `cd88cg10-safe` 上机验证顺序**（获用户当次同意后 `fastboot boot`）：
        1. **2 层 DPU 硬件光标全链路验收**：执行 `sudo sysctl -w kern.unixnu_dpu_layers=3 && sudo killall -9 WindowServer`，重登录后在左半屏、跨中缝 `x=1524`、右半屏移动触控板，并点击触屏隐藏光标再动触控板恢复光标，核对 `[dpu layers]`（预期 `composed` 随移动持续增长、`without=0`、`last=0`）、`[swap stats]`（活跃桌面 `blank=0`、`to_boot=0`）与 `[disp pm]`（`slp=0`）；
        2. **稳态亮屏续航基线 + `bright_save=2` 对比**（桌面静置后远程采 30 s `sheng_power_probe.sh`），以及按需应用 `scripts/tablet-power-policy.sh` 与日常稳定休眠组合（`kern.unixnu_sleep_psci=1090519108` `0x41000044` + `kern.unixnu_wifi_sleep_off=2`）。
  - **`cd88cg10-safe` 实机验证结果（2026-12-14，用户同意后 `fastboot boot`，槽位 a，重试计数 7/7，仅内存启动）**：
    - **2 层 DPU 硬件光标实机点亮通过**：用户执行 `sudo sysctl -w kern.unixnu_dpu_layers=3 && sudo killall -9 WindowServer` 后确认**小光标已正常清晰显示、画面正常、无闪屏无黑屏**；遥测实证 **`[dpu layers] mode=3 two_layer_swaps=439 src=128x128 dst=2194,858 composed=439 without=0 last=0`**（439/439 100% 硬件合成）、`[direct scanout] latch>50ms=0 max=8405us to_boot=0`、`[swap stats] blank=0 copy=0`、`[disp pm] fsm=0 gated=0 slp=0 wk=0`。
    - **快速拖动鼠标冻结画面的精确根因实证**（`ioreg` + `kernelcache.decompressed` 反汇编 `IOMobileFramebufferLegacy::queue_move_entry_gated`）：
      - 实测 `[swap stats]`：`flips=9235, latches=9235, retires=9231`（恰好 4 次未退队），而 `ioreg` `"Swap Queue"` 中 `swapId` 顺序倒序：`8808 (layer1) → 8807 (layer1) → 8806 (layer1) → 8805 (layer0) → 8816 (layer0)`；
      - 反汇编 `IOMobileFramebufferLegacy::queue_move_entry_gated`（`0xfffffe000ac30f10..0x30f78`）证实：macOS 紧急光标 swap 带 `req+0x6d4 == 1` 标志，入队走 `TAILQ_INSERT_HEAD` 直接插到 `Swap Queue` 队头，将正在等待 VBlank latch 的前一帧（`8805`）挤到队中/队尾；而 `build-gop-legacy-display-27.py` 生成的 `activateOnlyPendingSwap()` 硬编码了 `if (head != request) return false;`，令 `8805..8808` 连续 4 次退队失败并被 `removeValidated()` 剔出校验表却仍留在 `Swap Queue` 中，直至未校验的 `8808` 落到队头导致 `kickOnce()` 永久命中 `!isValidated(head)`（`no_head` 死锁）冻结画面。
  - **八轮根因修复并构建 `cd88cg11-safe`（2026-12-14，全部本地提交未推送，Not run on hardware）**：
    - **`Swap Queue` 非队头 `TAILQ_REMOVE` 摘链修复**（`UniXNU-sheng @ 23a738e`，`scripts/build-gop-legacy-display-27.py` / `scripts/check-legacy-tailq-host.py`）：
      - 升级生成的 `activateOnlyPendingSwap(request)`：从 `Swap Queue` 队头遍历校验节点仍在队内（上限 64 步，不碰已 abort 节点），逐项验证 BSD `TAILQ` 指针不变量（`*tqe_prev == request`、`next->tqe_prev == &request->tqe_next` 或 `tqh_last == &request->tqe_next`）后将任意位置的 `request` 摘链并移入 `current_swap`（`+8192`）交 `completeCurrentSwap()` 正常退队。
    - **主机验证（ALL PASS）**：`check-legacy-tailq-host.py`（29 checks，ASan/UBSan，完整覆盖队头/队中/队尾/实机 `8808→8807→8806→8805→8816` 连续插队交错摘链及损坏指针负例）、`check-dpu-layers.py`（121 checks + 接线）、`check-scaled-swap.py`（ASan/UBSan）、`check-display-standby-host.py`（C/C++ 520×2 checks）；`check-board-compile.py --data`（`-Wall -Wextra -Werror`）：`NativeLegacyDisplay.cpp` `__DATA 6844 B (+0 B)`。
    - **内核与镜像离线审计（ALL PASS，Not run on hardware）**：
      - 内核：`kernel.macho` SHA-256 `1e7cce1a4a0df51461d4167171c5a1b18c14dea5b84fa6859c3b1f8932704c54`（payload 封签拷贝 `0ecad2dda5cc802794f8752b1af5ed3ef5a7802567a76436f9262688cd203f67`）；
      - `kernel-segment-slack.py`：`__TEXT` `1939144 / 1945600 (+6456 B)`，`__DATA` `2637640 / 2637824 (+184 B)`（`__TEXT`/`__DATA` 均为 `+0 B`）；`check-kernel-archive-flags.py` OK；
      - 镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg11-safe-12g.img`（`210,919,424 B`，SHA-256 `48feb14c6d85465bc1b221161dda6bba24cd6d2c86fd84d3c2edb6ae6740f83d`；payload SHA-256 `dc8010e60ebd3cca287f85e7f103e940080529d0eceeae35bfaec44e5f4932a9`）；
      - ADT 审计：`kernel.macho.adt`（`18,620 B`）`/chosen/text-fixups` 4 条目齐全（含 `dyld_shared_cache_arm64e.11,7389ac4,cbce2794,7bd32294`）；启动参数 `985` 字符（≤ 1000 B，`unixnu.toml` 与 `cd88cg10-safe-12g` 逐字一致）；NativeMetal CDHash `41a0e34bb05e8a0a2f6fe3b064c1d4c0d43d0fbb` 命中 `kernel.macho.trustcache`；溯源 `UniXNU/out/provenance/cd88cg11-safe-12g-images.json`；OS DMG `/tmp/unixnu-os-26C5035r` 已卸载。
      - **推荐 `cd88cg11-safe` 上机验证顺序**（获用户当次同意后 `fastboot boot`）：
        1. **2 层 DPU 硬件光标全链路压力验收**：执行 `sudo sysctl -w kern.unixnu_dpu_layers=3 && sudo killall -9 WindowServer`，在登录界面与桌面内**快速大范围来回拖动触控板**（左半屏、跨中缝 `x=1524`、右半屏）、点击触屏隐藏光标再动触控板恢复，确认小光标清晰流畅、**不冻结不黑屏不闪屏**，并核对 `[swap stats]`（`flips == latches == retires`、`blank=0`、`to_boot=0`）、`[dpu layers]`（`composed == two_layer_swaps`、`without=0`、`last=0`）与 `[disp pm]`（`slp=0`）；
        2. **稳态亮屏续航基线 + `bright_save=2` 对比**（桌面静置后远程采 30 s `sheng_power_probe.sh`），以及按需应用 `scripts/tablet-power-policy.sh` 与日常稳定休眠组合（`kern.unixnu_sleep_psci=1090519108` `0x41000044` + `kern.unixnu_wifi_sleep_off=2`）。
  - **`cd88cg11-safe` 实机验收通过（2026-12-14，用户同意后 `fastboot boot`，槽位 a，重试计数 7/7，仅内存启动）**：
    - **2 层 DPU 9.0 Source Split 硬件光标全链路实机 PASS（Track C 正式收口）**：
      - 用户在登录界面与桌面内执行 `sudo sysctl -w kern.unixnu_dpu_layers=3 && sudo killall -9 WindowServer` 并连续使用 ~17.9 分钟（快速拖动光标、跨中缝、触屏隐藏与恢复等），反馈“目前一切正常”，小光标清晰流畅、零冻结、零闪屏、零黑屏。
      - 实机 SSH 遥测全项绿灯：
        - `[dpu layers]`：`mode=3 two_layer_swaps=1350 src=128x128 dst=986,336 fmt=0x42475241 composed=1350 without=0 last=0`（**1,350 / 1,350 = 100.0% 硬件合成**）；
        - `[direct scanout]`：`flips=35208 mapped=97 mapfail=0 latch>50ms=0 max=31118us mean=4922us released=93 copied=0 to_boot=0`；
        - `[swap stats]`：`validated=35209 copy=0 blank=0 flips=35208 latches=35208 retires=35207 max_depth=6`（经受 6 深突发队列无卡死，仅 1 个在途 `swapId=35224`）；
        - `[mfb scan]`：`chk=33768 hand=33768 ovl=0`（零撕裂回归）；
        - `[disp pm]`：`fsm=0 gated=0 slp=0 wk=0 err=0`、`[backlight bl_en]` `off=0 on=0`、`[disp vblank]` `irqs=35208 fault=0 spur=0`、`[ufs]` `poison=0/0/0`、`[touch]` `st=4 err=0`；
        - `ioreg` `"Current Display"` 确认 `layer0`（`3048×2032`）与 `layer1`（`128×128` 光标）稳定并发扫描。
    - **附：拔电亮屏功耗只读采样（`cd88cg11-static-unplugged-bs1`，30 s，`UniXNU/out/bench/power-cd88cg11-static-unplugged-bs1/samples.txt`）**：
      - 拔电（`ac=0, usb=0`，电池 `36.6 °C`，`backlight lvl=1562`，`dpu_layers=3` 且累计 `1,698/1,698` 硬件合成，`bright_save=1`）实测均值 **`6.510 W`**（`-1698 mA @ 3834 mV`）；
      - 采样期间后台开启的 Music / Steam Helper / WebKit / Activity Monitor / clash-verge 仍驱动 `WindowServer` 占 `53.1% CPU`、`disp_hint +1575 / 30 s`（`52.5 FPS`）、`GPU level=5..8 busy=15%`、`IFPC gx_off=0.0%`（`pauses=32 resumes=31`），并非纯静止桌面，后续需先关闭常驻动画应用再做静置桌面与 `bright_save=2` / 2 层光标 A/B 对比。
  - **九轮默认合包并构建 `cd88cg12-safe` + `cd88cg12-acd`（2026-12-14，全部本地提交未推送，Not run on hardware）**：
    - **四项已实机验通功能改为开机默认启用（零占 `unixnu.toml` 1000 B 启动参数预算，均保留启动参数与运行时 `sysctl` 覆写）**：
      - `GopFramebuffer @ be7f369`（`local/perf-on-96c1834`）& `UniXNU @ 34f74b64`（`main`）：`NativeLegacyDisplay.cpp` 保持通用默认 `layersMode = 1`，在 `start()` 经弱符号 `sheng_default_dpu_layers()` + `PE_parse_boot_argn("dpu-layers", ...)` 解析默认层数并提前 `publishLayers()`，使 `MaxNumLayers=2` 与 `CursorPlane=1` 在 `WindowServer` 启动前生效（免开机后 `killall -9 WindowServer`）；
      - `UniXNU-sheng @ 3fdf396`（`main`）：`package/ShengSleep.cpp` 导出强符号 `sheng_default_dpu_layers() -> 3`，并在 `sleepThread()` 注册深睡后按需默认启用：
        1. `kern.unixnu_dpu_layers = 3`（2 层 DPU 9.0 Source Split 硬件光标，`dpu-layers=` 可覆写）；
        2. `kern.unixnu_sleep_psci = 0x41000044`（簇级 PSCI 深睡，`platform-sleep-psci=` 可覆写）；
        3. `kern.unixnu_wifi_sleep_off = 2`（WCN7850 休眠进 MHI M3，`wifi-sleep-off=` 可覆写）；
        4. `kern.unixnu_panel_bias_sleep = 1`（仅平台休眠切 NT36532E AVDD/AVEE 偏压，`panel-bias-sleep=` 可覆写）。
    - **主机验证（ALL PASS）**：`check-dpu-layers.py`（121 checks + 接线）、`check-scaled-swap.py`（ASan/UBSan）、`check-legacy-tailq-host.py`（29 checks，ASan/UBSan）、`check-sheng-sleep-host.py`（467+6 checks）、`check-sleep-system-host.py`（259 checks + 接线）、`check-panel-power-host.py`（216×2 checks + 接线）、`check-wifi-sleep-link-host.py`（51 checks + 接线）、`check-display-standby-host.py`（520×2 checks）；`check-board-compile.py --data`（`-Wall -Wextra -Werror`）：`NativeLegacyDisplay.cpp` `__DATA 6852 B (+8 B)`、`ShengSleep.cpp` `__DATA 1940 B`。
    - **内核与双变体镜像离线审计（ALL PASS，Not run on hardware）**：
      - 内核：`kernel.macho` SHA-256 `d456b7e2371d28d5fb2dd1e291003fd0329b2b095908cf9cd3e9eb3fb2fba130`（payload 封签拷贝 `ca02624de9cab3dde32bafebe0ae86004cc1ad2df5155ac8c9e907b8b356d2d3`，`safe` 与 `acd` 逐字节一致）；
      - `kernel-segment-slack.py`：`__TEXT` `1939192 / 1945600 (+6408 B)`，`__DATA` `2637640 / 2637824 (+184 B)`（净增 `+0 B`）；`check-kernel-archive-flags.py` OK；
      - 反汇编与符号实证：`mach.development.bcm2837.unstripped.noctf` 确认 `_sheng_default_dpu_layers` 为 `mov w0, #0x3; ret` 且被 `NativeLegacyDisplay::start(IOService*)` 调用后执行 `publishLayers()`；封签 `kernel.macho` 字符串命中 `CursorPlane`、`dpu-layers`、`gpu-acd`、`panel-bias-sleep`、`platform-sleep-psci`、`wifi-sleep-off`；
      - **镜像 1（日常默认基线 `safe`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg12-safe-12g.img`（`210,919,424 B`，SHA-256 `3ba47afa6271c35f43ae7b1d509d66d9ecd81eabfd220038de0d655457558700`；payload SHA-256 `92ca196af47c63a92d00fd32f695786bac2db8b98b88808f7c52fb3d44dd1f5a`；启动参数 `985` 字符，与 `cd88cg11-safe-12g` 逐字节一致；溯源 `UniXNU/out/provenance/cd88cg12-safe-12g-images.json`）；
      - **镜像 2（含 Wave C C4 `gpu-acd=1` 试验变体 `acd`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg12-acd-12g.img`（`210,919,424 B`，SHA-256 `594aa4ed76794a89e981b732ec5ea50ce7f0f3634769a033bfbd6694c157a0e5`；payload SHA-256 `736a16911ad9875d4d24091994cb2980cfd3cc9ce7997c57b5f4f2b17068423d`；启动参数 `995` 字符，相对 `safe` 仅前缀新增 `gpu-acd=1`；溯源 `UniXNU/out/provenance/cd88cg12-acd-12g-images.json`）；
      - 公共离线审计：两变体 `kernel.macho.adt`（`18,620 B`）`/chosen/text-fixups` 4 条目齐全（含 `dyld_shared_cache_arm64e.11,7389ac4,cbce2794,7bd32294`），NativeMetal CDHash `41a0e34bb05e8a0a2f6fe3b064c1d4c0d43d0fbb` 命中 `kernel.macho.trustcache`，OS DMG `/tmp/unixnu-os-26C5035r` 已卸载。
    - **`cd88cg12-acd` 实机验证结果（2026-12-14，用户同意后 `fastboot boot`，槽位 a，重试计数 7/7，仅内存启动）**：
      - **冷启动四项默认值 + Wave C C4 `gpu-acd=1` 均实机通过**：
        - 免杀 `WindowServer` 冷启动自动生效：`kern.unixnu_dpu_layers=3`（`ioreg` `"MaxNumLayers"=2`、`"CursorPlane"=1`，冻结前完成 `1,269/1,269` 2 层硬件合成、`without=0`、`last=0`、`blank=0`、`to_boot=0`、`ovl=0`、`latch>50ms=0` 均值 `4.99 ms`）、`kern.unixnu_sleep_psci=1090519108`（`0x41000044`）、`kern.unixnu_wifi_sleep_off=2`、`kern.unixnu_panel_bias_sleep=1`；
        - **`gpu-acd=1` 实机 PASS**：`[gpu acd] en=1 aoss=0 tries=1 ok=1`，23,334 次 GPU 提交全部正常退队（`[obs3 all]` `23113/23112 → 23335/23334`，`[gpu dcvs]` `changes=773 failed=0`，`[gpu ifpc]` `off=5997 ffail=0 irqto=0`），冻结与 GPU/ACD 无关。
      - **应用启动高负载画面冻结的双根因实证（SSH 现场对比 + `kernelcache.decompressed` ARM64e 反汇编）**：
        1. **`validated[8]` 8 槽溢出静默驱逐 `validated[0]`**：开机加载软件期间单帧 GPU 栅栏慢等 `790 ms`（`longest=790094us`）且并发排队深度触顶 `[swap stats] max_depth=8`；`addValidated()` 满 8 槽后执行 `validated[0]=request`，将已入队的 `layer1` 光标 `swapId=11175` 静默踢出校验表；随后插队至队头的紧急光标 `11176..11184`、`11186..11189` 正常退队，一旦 `11175` 浮到 `"Swap Queue"` 队头（`Swap Queue = (11175, 11185, 11190)`），`kickOnce()` 命中 `!isValidated(11175)` 计入 `no_head` 永久死锁（实测精确满足 `validated(11580) - flips(11577) = 3 == len(Swap Queue)`、`two_layer_swaps(1270) - composed(1269) = 1 == 11175`；5 分钟后二次轮询目击 1 次新紧急光标插队到 `11175` 之前并独立完成 `+1 flip/+1 retire`，退队再踢又撞上 `11175` 令 `no_head` `8931 → 8932`，直接实证队头死锁）；
        2. **`validateSwap()` 在 `IOCommandGate` 外的并发无锁 TOCTOU 竞争**：反汇编 `IOMobileFramebufferLegacy::swap_queue`（`0xfffffe000ac2aa84..0xade0`）证实框架先在调用线程上执行 `validateSwap()`（vtable 槽 `417`、`0xd08`），之后才经 `IOCommandGate::runAction()` 进入 `swap_queue_finalize_gated`；WindowServer 渲染线程与光标线程并发提交时，原无锁 `for (i=0..7) if (!validated[i]) validated[i] = request` 会相互覆写槽位，且 `stat()`、`gPanelBlanked`、`dpuSetupLoad()` 均存在并发读写竞争。
  - **十轮根因修复并构建 `cd88cg13-safe` + `cd88cg13-acd`（2026-12-14，全部本地提交未推送，Not run on hardware）**：
    - **`validated[]` 扩至 64 槽位 + 无锁原子 CAS + 绝不驱逐活跃排队项**（`GopFramebuffer @ 2436f5d`、`UniXNU @ 0e796454`，`NativeLegacyDisplay.cpp` / `Test/{check-scaled-swap.py,check-dpu-layers.py}`）：
      - 扩容 `kValidatedCap = 64`（移除成员初始化器以维持 IOKit 零分配与紧致构造器），以 `kValidatedBusy` 哨兵 + `__atomic_compare_exchange_n`（`ACQ_REL` / `RELEASE` / `ACQUIRE`）保护每槽指针与时间戳/traceId 元数据；
      - `addValidated()` 满 64 槽时仅 CAS 回收超过 `10 s` 的陈旧僵尸项（两倍于 `swap_wait_gated` 5 s 取消超时），若 64 槽均为活跃 `<10 s` 项则返回 `false` 并由 `validateSwap()` 以 `reason=6` 拒收新帧，**彻底消除覆写 `validated[0]` 引发的 `no_head` 死锁**；
      - 同步为 `stat()`（`__atomic_fetch_add`）、`gPanelBlanked`（原子 load/store/exchange）与 `dpuSetupLoad()`（原子状态机 `0→1→2` 并在 `startDirect()` 预热）补齐并发保护。
    - **主机验证（ALL PASS）**：
      - ASan/UBSan：`check-dpu-layers.py`（121 checks + 接线）、`check-scaled-swap.py`（直接提取生产 `validated` 方法，新增 Test 9 完整复现 16 深突发插队退队、64 槽满载 `reason=6` 不驱逐 + `>10 s` 僵尸回收与 4 线程 × 500 轮并发 CAS 压测）、`check-color-matrix.py`、`check-console-handoff.py`、`request-state.c`、`check-legacy-tailq-host.py`（29 checks）；
      - **ThreadSanitizer（`-fsanitize=thread`）**：`check-scaled-swap.py` 4 线程并发 CAS 压测零数据竞争 PASS；
      - XNU 实录编译参数 + `-Wall -Wextra -Werror`：`NativeLegacyDisplay.cpp` `__DATA 6852 B (+0 B)`。
    - **内核与双变体镜像离线审计（ALL PASS，Not run on hardware）**：
      - 内核：`kernel.macho` SHA-256 `d7211506ab3b26490722851b349cdfcaac493465bf0ca22603c91a70cdbb1766`（payload 封签拷贝 `a9e3427704742c48b0d787678ce360dc0d8d3d841d72e7335d1163cbe97b1e55`，`safe` 与 `acd` 逐字节一致）；
      - `kernel-segment-slack.py`：`__TEXT` `1939400 / 1945600 (+6200 B)`，`__DATA` `2637640 / 2637824 (+184 B)`（净增 `+0 B`）；`check-kernel-archive-flags.py` OK；
      - 反汇编实证：`_native_legacy_display_allocate` 仅 `0x34 B`（`< 0x60 B` 绑定检查窗口，正常分配 `12608 B` 后尾调 `NativeLegacyDisplayC2Ev`），`_sheng_default_dpu_layers` 为 `mov w0, #0x3; ret`；
      - **镜像 1（日常默认基线 `safe`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg13-safe-12g.img`（`210,919,424 B`，SHA-256 `2e0a4daf2215f8875f963f3583912f9ee05999b08d4a6a600e4d93330c2b7a0b`；payload SHA-256 `3463c54d1a1739e3eb3dcdf24f732120dddaeb67af7ced14f2f9a9de5b5ce0ef`；启动参数 `985` 字符，与 `cd88cg12-safe` 逐字节一致；溯源 `UniXNU/out/provenance/cd88cg13-safe-12g-images.json`）；
      - **镜像 2（含 `gpu-acd=1` 变体 `acd`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg13-acd-12g.img`（`210,919,424 B`，SHA-256 `f080c431a2605746ec02f72a792b3f85e1e2e5ab0919e1227979e178d8eebea7`；payload SHA-256 `f7d2dcf17b3d62741bd8b905abcd40fba80f9267646bad7286dc441b19949c16`；启动参数 `995` 字符，与 `cd88cg12-acd` 逐字节一致；溯源 `UniXNU/out/provenance/cd88cg13-acd-12g-images.json`）；
      - 公共离线审计：两变体 `kernel.macho.adt`（`18,620 B`）`/chosen/text-fixups` 4/4 条目齐全，NativeMetal CDHash `41a0e34bb05e8a0a2f6fe3b064c1d4c0d43d0fbb` 命中 `kernel.macho.trustcache`，OS DMG `/tmp/unixnu-os-26C5035r` 已卸载。
    - **`cd88cg13` 实机验证与合盖睡死 / 自动进 fastboot 单变量二分闭环（2026-12-14 ~ 2026-12-15，用户同意后 `fastboot boot`，槽位 a，重试计数 7/7，仅内存启动）**：
      - **64 槽无锁 CAS 显示修复实机 PASS**：`cd88cg13-acd-12g` 连续运行 31+ 分钟零冻结，`[dpu layers]` `3,081 / 3,081`（100%）2 层硬件光标合成、`without=0`、`validated == retires == 25,853`、`latch>50ms=0`（均值 `5.48 ms`）、`max_depth=6`、2 次显示待机唤醒（`171–175 ms`）；随后 `cd88cg13-safe-12g` 跨 5 次完整平台休眠持续零冻结（`4,265 / 4,265` 合成）。
      - **合盖睡死 / 自动进 fastboot 根因 100% 实锤为簇级 PSCI 深睡 `0x41000044`（4/4 次失败复现）**：
        1. `cd88cg13-acd-12g` 夜间插电合盖睡死（解码 `kern.unixnu_prev_log` 停在 `224.267 s` `ON_STATE->SLEEP_STATE`，无内核 panic）；
        2. `cd88cg13-acd-12g` 拔电短合盖在 `ON_STATE->SLEEP_STATE` 后直接硬件复位进 fastboot（同期观察到强重启后二次开机 `[gpu acd] en=1 aoss=-60 tries=1 ok=0`：`aossAcdThread()` 遇 `ETIMEDOUT (-60)` 首次即退出）；
        3. `cd88cg13-safe-12g`（`gpu-acd=0`）Step 1 关 `wifi_sleep_off=0 panel_bias_sleep=0`、仅留 `sleep_psci=0x41000044 + dpu_layers=3` → 进入 `ON_STATE->SLEEP_STATE` 后直接进 fastboot（彻底排除 `gpu-acd`、`wifi_sleep_off=2`、`panel_bias_sleep=1`）；
        4. `cd88cg13-safe-12g` Step A（`sleep_psci=0` 纯 WFI + `dpu_layers=3`）→ 拔电休眠 `118 s` 干净唤醒（`sleeps=1 lid=1`、`[dpu layers] 2,705/2,705`，彻底排除 `dpu_layers=3` 与显示栈）；
        5. `cd88cg13-safe-12g` Step B + C1 + C1b（**单核 PSCI `0x40000004`** + `dpu_layers=3`，含联用 `wifi_sleep_off=2` MHI M3）→ **连续 3/3 次拔电合盖深睡全部通过**（`416 s + 454 s + 257 s` = **18.8 分钟**，`[sleep psci] state=0x40000004 att=4 pd=3 src=240 wdt_off=4 wdt_on=4 wdt_rc=0`、`[wifi sleep link] m3=1 lost=0`、`[touch] st=4 err=0 fw=0x13`，电量仅变 `26%→25%` / `26%→26%` / `28%→28%`）；同时发现 Step C1 中 `[panel power] en=1 cuts=0`（`standbyWaitAwakeSlow()` 在 `WillSleep` 期间的锁屏帧清空 `st->inSystemSleep`，导致 `executeEnterStandby()` 无锁读到 `false` 跳过偏压断电）；
        6. `cd88cg13-safe-12g` Step C2（在单核 `0x40000004` 连过 3 次且 `[cpu psci] pd=60` 的同一轮开机内，切回 `0x41000044` 且 `wifi_sleep_off=0 panel_bias_sleep=0`）→ **开盖瞬间直接进 fastboot**，彻底锁定问题位于 SM8550/Gunyah 簇级（DSU/L3）断电冷复位唤醒路径，而单核 `0x40000004` 在同机 100% 稳定。
  - **十一轮休眠默认态收敛与两项附属修复，构建 `cd88cg14-safe` + `cd88cg14-acd`（2026-12-15，全部本地提交未推送，Not run on hardware）**：
    - `UniXNU-sheng @ bc14843`（`ShengSleep.cpp` / `BootDiagExport.c` / `check-sheng-sleep-host.py`）：将开机默认 PSCI 深睡由 `0x41000044` 切换为已实机 3/3（18.8 分钟）验证通过的 **单核 `0x40000004`**（簇级 `0x41000044` 保留为 opt-in），更新 sysctl 说明与主机回归检查；
    - `UniXNU-sheng @ 49f27a8`（`ShengDisplayStandby.cpp` / `check-display-standby-host.py`）：引入同仓非弱符号 `sheng_system_sleeping`（零 GOT / `+0 B __DATA`），在持 `st->lock` 下捕获 `forSystemSleep = st->inSystemSleep || sheng_system_sleeping` 按值传入 `executeEnterStandby()` 并在系统休眠态跳过 500 ms 去抖，根治 `standbyWaitAwakeSlow()` 并发清标志导致 `panel_bias_sleep=1` 漏断偏压（`cuts=0`）的竞态；
    - `UniXNU-sheng @ b713d0b`（`GpuPowerProbe.cpp` / `check-gpu-power-host.py`）：`aossAcdThread()` 遇 AOSS QMP `-60`（`ETIMEDOUT`）不再一次放弃，改为有界重试最多 5 次。
    - **主机验证与编译审计（ALL PASS）**：
      - 主机套件：`check-sheng-sleep-host.py`（467+6 checks）、`check-display-standby-host.py`（520×2 + wiring）、`check-panel-power-host.py`（216×2 + wiring）、`check-gpu-power-host.py`（5+16+LLCC+wiring）、`check-sleep-system-host.py`（259 checks）、`check-boot-log-host.py` 全部 PASS；
      - `check-board-compile.py --data`（`-Wall -Wextra -Werror`）：`ShengSleep.cpp` `1940 B`、`BootDiagExport.c` `4308 B`、`ShengDisplayStandby.cpp` `36 B`、`GpuPowerProbe.cpp` `21813 B`（均 `+0 B`）。
    - **内核与双变体镜像离线审计（ALL PASS，Not run on hardware）**：
      - 内核：`kernel.macho` SHA-256 `d5fa4eb5dc23aad2bbcda8d3fa65c97d5d47f03c668f6b4b2f869b5f89a2cf8e`；
      - `kernel-segment-slack.py`：`__TEXT` `1939400 / 1945600 (+6200 B)`，`__DATA` `2637640 / 2637824 (+184 B，净增 +0 B)`；`check-kernel-archive-flags.py` OK；
      - 反汇编与符号实证：`ShengSleep.o` 默认传入 `0x40000004`、`ShengDisplayStandby.o` 直接链接 `_sheng_system_sleeping`、`GpuPowerProbe.o` `aossAcdThread` 含 `cmn w0, #0x3c` 5 次重试分支、`kernel.macho` 字符串含 `0x40000004=core power-down`；
      - **镜像 1（日常默认基线 `safe`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg14-safe-12g.img`（`210,919,424 B`，SHA-256 `4bd4c05e36fde78a86d1cadf4b12343b58cdad4c3e07d7cb84a92ef3e5f8ac61`；payload SHA-256 `26ea23a2e4ada027f3bbecc5c6803d3d0dd5ed3032abbf6655d3ecaffd393cc3`；启动参数 `985` 字符；溯源 `UniXNU/out/provenance/cd88cg14-safe-12g-images.json`）；
      - **镜像 2（含 `gpu-acd=1` 变体 `acd`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg14-acd-12g.img`（`210,919,424 B`，SHA-256 `d49497a8fa9e9506a6166f770e1995e4b2f66df99d4f15caa0ca955234ac643a`；payload SHA-256 `d8a910ceec6f74fcdb3c827b817c9e4488120843d2d3371fbf7d47bd983e1d1d`；启动参数 `995` 字符；溯源 `UniXNU/out/provenance/cd88cg14-acd-12g-images.json`）；
      - 公共离线审计：两变体 `kernel.macho.adt`（`18,620 B`）`/chosen/text-fixups` 齐全（含 `dyld_shared_cache_arm64e.11,7389ac4,cbce2794,7bd32294`），NativeMetal CDHash `41a0e34bb05e8a0a2f6fe3b064c1d4c0d43d0fbb` 命中 `kernel.macho.trustcache`，OS DMG `/tmp/unixnu-os-26C5035r` 已卸载。
    - **`cd88cg14-acd-12g` 实机验证结果（2026-12-15，用户同意后 `fastboot boot`，槽位 a，重试计数 7/7，仅内存启动）**：
      - **冷启动全默认组合拔电深睡 18 分 2 秒实机 100% PASS**（零修改任何 `sysctl`）：
        - `pmset` 拔电合盖深睡 `1,082 s`（`00:30:49 → 00:48:51`），电量 `31% → 31%`，电池温度 `33.5 °C → 26.5 °C`（-7.0 °C），双电芯总计仅耗 `68 mAh`（含合盖前与醒后 47 s 亮屏；扣掉醒后亮屏估算休眠功耗约 `0.3~0.5 W`，低于 `0.73 W` WFI 基线）；
        - `[sleep] sleeps=1 lid=1 will=1 woke=1`、`[sleep psci] state=0x40000004 att=1 pd=1 err=0 src=240 wdt_off=1 wdt_on=1 wdt_rc=0`；
        - `[wifi sleep] en=2 off=1 on=1`、`[wifi sleep link] m3=1 m3_last=1 lost=0`（唤醒自动联网）；
        - `[panel power] en=1 cuts=2 cold_ups=2 inits=2 init_fail=0 up_ms=56`（`49f27a8` 生效，冷初始化无花屏）、`[touch] st=4 err=0 wake=2/0/2/2 fw=0x13`、`[dpu layers] mode=3 composed=883/883 without=0`、`[gpu acd] en=1 aoss=0 tries=1 ok=1`、`[disp pm] err=0 wk_ms=200`。
      - **现场数据同时实证 1 项次生竞态**：仅 `1` 次休眠出现 `slp=2 / cuts=2 / cold_ups=2`，系合盖 `WillSleep` 期间迟到锁屏帧调用 `standbyWaitAwakeSlow()` 清空 `st->inSystemSleep` 导致面板刚睡下又被冷唤醒一次，已在 `cd88cg15` 彻底闭环。
  - **十二轮代码审查 3 项加固修复并构建日用候选 `cd88cg15-safe` + `cd88cg15-acd`（2026-12-15，全部本地提交未推送，Not run on hardware）**：
    - `UniXNU-sheng @ 1fce2c7`（`ShengPanelPower.{h,cpp}` / `ShengDisplayStandby.{h,cpp}` / `tests/{panel_power_host.c,display_standby_host.c}` / `scripts/check-{panel-power,display-standby}-host.py`）：
      1. **P1 面板供电与初始化完成态分离 + 唤醒失败有界恢复**：`PanelPower` 堆状态拆分为 `ShengPanelStateReady / Off / Uninited`（`+0 B __DATA`），仅全量初始化包成功才置 `Ready`；`executeExitStandby()` 遇 `sheng_panel_power_on()` 失败先 DSI 软复位原地重试 1 次，仍失败则跳过 `0x11 SLEEP_OUT`/`0x29 DISPLAY_ON`（防花屏），由 `sheng_disp_standby_after_exit()` 留在 `ASLEEP`（不误标 `AWAKE`）执行最多 3 轮有界恢复，耗尽才恢复 INTF/`vblankResume` 转 `FAULTED` 并保留 `Uninited` 供后续恢复；
      2. **P1/P2 系统休眠期屏蔽迟到锁屏帧**：`sheng_display_standby_sleep_quiesce()` 立即武装 `gStandbyWaitNeeded=1` 并唤醒阻塞等待者；`standbyWaitAwakeSlow()` 绝不清 `st->inSystemSleep`，经 `sheng_disp_wait_awake_plan()` 在 `inSystemSleep=1` 时立即返回 `false`（直到 `wake_async()` 显式清除）。
    - `GopFramebuffer @ 572de0f` & `UniXNU @ ea855663`（`NativeLegacyDisplay.cpp` / `Test/{check-scaled-swap.py,check-dpu-layers.py}`）：
      1. **联动 MMIO 安全保护**：`NativeLegacyDisplay` 适配 `bool sheng_display_standby_wait_awake(void)`，在全部 6 处 DPU MMIO 路径（Layer 1 更新/关闭、空帧 `directToBoot`、直接 `flip`、`flipStagedNow`、复制回退 `directToBoot`）返回 `false` 时不碰门控 DPU 寄存器、直接干净退队迟到帧；
      2. **P2 双层默认能力单层回退**：`startDisplay()` 先跑 `startVsync(); startDirect();` 再执行 `layersControl(1, initLayers)`；`layersControl(1, 3)` 严格校验 `directOn && dpuSetupLoad()`，任一失败自动回退 `layersMode=1` 并发布单层（移除 `CursorPlane`）。
    - **主机验证与编译审计（ALL PASS）**：
      - `git diff --check` 零告警；ASan/UBSan：`check-panel-power-host.py`（221×2 + wiring）、`check-display-standby-host.py`（536×2 + wiring，含两种交错时序与面板初始化失败恢复）、`check-sheng-sleep-host.py`（467+6）、`check-sleep-system-host.py`（259）、`check-gpu-power-host.py`、`check-legacy-tailq-host.py`（29）、`check-dpu-layers.py`（121 + wiring）、`check-scaled-swap.py`（含 Test 10 系统休眠跳帧与 `layersControl` 单层回退）、`check-color-matrix.py`、`check-console-handoff.py`、`request-state.c`；
      - **ThreadSanitizer（`-fsanitize=thread`）**：`check-scaled-swap.py` 零数据竞争 PASS；
      - `check-board-compile.py --data`（`-Wall -Wextra -Werror`）：`ShengPanelPower.cpp` `12 B`、`ShengDisplayStandby.cpp` `36 B`、`NativeLegacyDisplay.cpp` `6852 B`（均 `+0 B`）。
    - **内核与双变体镜像离线审计（ALL PASS，Not run on hardware）**：
      - 内核：`kernel.macho` SHA-256 `aa7eeacb4aeb33a6906c7c42fa073d2ec8bb62d8dbb37e35a7d20938b671966b`；
      - `kernel-segment-slack.py`：`__TEXT` `1939568 / 1945600 (+6032 B)`，`__DATA` `2637640 / 2637824 (+184 B，净增 +0 B)`；`check-kernel-archive-flags.py` OK；
      - 反汇编与符号实证：`_native_legacy_display_allocate` `0x34 B`（`< 0x60 B` 窗口）、`_sheng_panel_power_needs_init` 与 `_sheng_display_standby_wait_awake` 及冷启失败跳过 `SLEEP_OUT/DISPLAY_ON` 字串均已编入；
      - **镜像 1（日常默认基线 `safe`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg15-safe-12g.img`（`210,919,424 B`，SHA-256 `7d986822aee7a2754d2d90e6cd44e05004ef25cd476adb942bb1bb9c4b69bc6c`；payload SHA-256 `9410e79d1e35c2d04797ffe280f6524fba5562805887b50dfbb285b319b74e82`；启动参数 `985` 字符；溯源 `UniXNU/out/provenance/cd88cg15-safe-12g-images.json`）；
      - **镜像 2（含 `gpu-acd=1` 变体 `acd`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cg15-acd-12g.img`（`210,919,424 B`，SHA-256 `4a8aa561de9eb20c0700f6b153646c5d59e4740a8c936c16cb270bc596e7c4f1`；payload SHA-256 `536884e6d17f52bac0756b32e288e5a38c96c6ddf6fad51744a407f5fce6cbd9`；启动参数 `995` 字符；溯源 `UniXNU/out/provenance/cd88cg15-acd-12g-images.json`）；
      - 公共离线审计：`kernel.macho.adt`（`18,620 B`）`/chosen/text-fixups` 4/4 条目齐全，NativeMetal CDHash `41a0e34bb05e8a0a2f6fe3b064c1d4c0d43d0fbb` 命中 `kernel.macho.trustcache`，OS DMG `/tmp/unixnu-os-26C5035r` 已卸载。
    - **`cd88cg15-acd-12g` 实机验证结果（2026-12-15，用户同意后 `fastboot boot`，槽位 a，重试计数 7/7，仅内存启动）**：
      - **冷启动全默认态 + 3 项审查加固修复全部实机 PASS**（一次启动即进桌面，零修改 `sysctl`）：
        - 开机即验证 `IOMFBNumLayers = {MaxNumLayers=2}`、`CursorPlane = 1`（`startDirect()` + `dpuSetupLoad()` 成功后正常发布）；
        - 拔电合盖深睡 `447 s`（7 分 27 秒，`01:23:46 → 01:31:13`，电量 `45% → 44%`，温度 `32.4 °C → 26.9 °C`）开盖干净唤醒并自动恢复 Wi-Fi；
        - **关键 1:1 收敛实证（彻底消除 `cd88cg14` 迟到帧重唤）**：`[sleep] sleeps=1 lid=1 will=1 woke=1` 精准对应 **`[disp pm] slp=1 wk=1 dcs=98/0 clk=10/10/0 err=0 wk_ms=198`**、**`[panel power] en=1 cuts=1 cold_ups=1 inits=1 init_fail=0 up_ms=56`**、**`[touch] st=4 err=0 wake=1/0/1/1 rc=0 fw=0x13`**；
        - `[sleep psci] state=0x40000004 att=1 pd=1 inl=0 err=0 src=240 wdt_off=1 wdt_on=1 wdt_rc=0`；
        - `[wifi sleep] en=2 off=1 on=1`、`[wifi sleep link] m3=1 m3_last=1 lost=0`；
        - `[dpu layers] mode=3 two_layer_swaps=1226 composed=1226 without=0 last=0`、`[swap stats] validated=13593 flips=13592 latches=13592 retires=13593 blank=1 copy=0`、`[direct scanout] latch>50ms=0 mean=4960us copied=0`；
        - `[gpu acd] en=1 aoss=0 tries=1 ok=1`、`[gpu ifpc] active=1 gx=0x3 off=3251 ffail=0 irqto=0`、`[gpu dcvs] level=1 failed=0`、`[cpu psci] att=5 pd=5 err=0`。
      - **同机 3 项逐一实测收口（2026-12-15，均在当前 `cd88cg15-acd-12g` 实机完成）**：
        1. **指纹按需断电 `kern.unixnu_fp_power=1`（实机 PASS）**：开启后空载即断 `ldob9`（`powered=0`），调用 `sheng-fp-cli wait-finger 10000` 自动冷通电复位（`resets=1→4`）、稳定按压触发中断并 `capture_image ok!`（无需额外 `sensor-init`）、退出即自动回落 `powered=0`（`edges=2 err=0`）。*（待补充 1 次深睡唤醒后的 `wait-finger` 复验；另已按用户需求落盘指纹系统深度集成初版设计 [`docs/superpowers/plans/2026-12-15-sheng-fingerprint-system-integration-design.md`](docs/superpowers/plans/2026-12-15-sheng-fingerprint-system-integration-design.md) @ `7a7695e`：移除终端 sudo PAM、迁入系统设置 `.prefPane`［侧边栏名称 TBD］、`SFAuthorizationPluginView` 美化锁屏及 `system.privilege.admin` 管理员弹窗。）*
        2. **干净静置桌面拔电功耗 A/B（`bright_save=1 vs 2`，`dpu_layers=3` + `fp_power=1`，恒定背光 `bl=1562`，`flips=0.02/s`）**：
           - **A 组（`bright_save=1`，46.4 s）**：稳态两轮电池刷新 `4.134 W` / `4.180 W`，均值 **`4.157 W`**（`-1092 mA`）；
           - **B 组（`bright_save=2`，96.8 s）**：稳态两轮新鲜刷新 `4.084 W` / `4.045 W`，均值 **`4.065 W`**（`-1076 mA`；首点亮屏前息屏残留 `0.884 W`），与 `bright_save=1` 基本无差（`bright_save=2` 仅在 `framing=1` 动态合成期介入）；
           - **抓到重大亮屏省电根因线索**：`top`（95.5% idle）与 `ArmCpu` 底层 5 s 差分（`cpu0–2` 空闲 `98.1–98.6%`、`cpu3–6` 空闲 `93.3–95.5%`、`cpu7` 空闲 `96.6%`）均证实整机高度空闲，但 `CpuFreqProbe` 读 `sheng_cpu_idle_mach`（`recount_processor_usage`）持续把 `d1`（`cpu3–6`）误判为 **`53–100%` 忙**，导致 `d1` 被死钉在 **`2707 MHz`**（偶发降到 `1401–1536 MHz` 立刻报 `busy=983–1000` 弹回）、`l3=1804 MHz`、`mem_bcm tier=1–2`、`brightQuiet` 永不进入。修复该 `busy_pm` 误报预计可显著拉低静置亮屏功耗。
        3. **用户态电池休眠策略 + 自动空闲深睡（实机 100% PASS）**：用户授权应用 `pmset -b sleep 5 displaysleep 2 powernap 0 tcpkeepalive 0`（恢复 `bright_save=1`），`scripts/tablet-power-policy.sh --check` 4/4 `ok`（退出码 `0`）；随后完整拔电静置，实测自动从 2 分钟息屏进入 **5 分钟自动空闲深睡（`'Idle Sleep':TCPKeepAlive=disabled`）持续 `1,091 s`（18 分 11 秒，`03:33:08 → 03:51:19`）**，电量 **`30% → 30%`**（零掉百分比），温度 `24.4 °C`，电源键干净唤醒（`[sleep] sleeps=2 lid=1 pwr=1 will=3 woke=3`、`[sleep psci] state=0x40000004 att=2 pd=2 err=0 src=513 wdt_off=2 wdt_on=2`、`[panel power] cuts=3 cold_ups=3 inits=3 init_fail=0 up_ms=54`、`[wifi sleep link] m3=3 m3_last=1 lost=0`、`[cpu psci] att=285 pd=285 err=0`、`[dpu layers] 4096/4097`、`[touch] wake=10/0/10/10 err=0`、`[gpu ifpc] off=43687 ffail=0`）。
    - **下一步高价值候选**：
      1. ~~修复 `CpuFreqProbe` 误报 `d1 busy_pm`~~：**不是误报**，代码已完成、待上机，见 §0-cpufreq-burst；
      2. **整理并推送新一轮上游 PR 批次**（2 层 DPU 硬件光标 + 64 槽位 CAS、`ShengDisplayStandby`/`ShengPanelPower` 加固、macOS 27.3 Apps 列表修复 + `porting-record.py check` + `UniXNU/LLM-Docs` 同步，待用户同意）；
      3. **立项实施指纹系统深度集成**（按 `docs/superpowers/plans/2026-12-15-sheng-fingerprint-system-integration-design.md` 先定侧边栏名称再按 T2 分阶段推进）；
      4. **保持 `kern.unixnu_disp_dfps=0`** 与 **不默认启用 `0x41000044`**；顺手补 1 次深睡唤醒后 `wait-finger` 复验即可评估 `fp-idle-power=1` 默认化。

计划见 [`docs/superpowers/plans/2026-12-13-sheng-todo3-and-dpu-layers.md`](docs/superpowers/plans/2026-12-13-sheng-todo3-and-dpu-layers.md)，设计出自 Wave C 计划第 5 节。

- **查重**：`git fetch --all` 后 `git log --remotes --not HEAD -S`（`rpmh_write_sleep`、`0x4100c344`、`PDC`、`MHI_STATE_M3`、`PME_Turn_Off`、`MaxNumLayers`、`LCD_BIAS`），`gh search prs` 查 `UniXNU`、`CrossDarwin`、`rponeawa`（rpmh sleep、PDC wake、system suspend、MHI M3、ath12k suspend、PCIe L2、GDSC、panel bias、DPU layer、MaxNumLayers）。查过，没有。2 层合成参考 caihong `package/PadDpuScanout.inc`（BSD-2-Clause-Patent），寄存器值对照 `ianchb/sm8550-mainline @ 42f3b40c`。
- **全部默认关**，打开方式都是 root 可写的运行时 sysctl，没有新启动参数。
- **工作区里的位置**：四个功能各有自己的 worktree 和分支，都基于各仓库本地 `main`，未推送。`/*-feat-*/` 已加入工作区 `.gitignore`。
- **A. TODO-3.1 第二阶段：RPMh 休眠/唤醒集 + PDC 唤醒**
  - worktree `UniXNU-sheng-feat-sleep-system`，分支 `feat/sleep-system-rpmh-pdc`：`9277577`、`9b75e80`、`2f1dea8`。
  - `kern.unixnu_sleep_system` 各位的含义：
    - 1：把 apps 内存投票与耦合轨 `mxc.lvl` 写进 RSC DRV2 的休眠集（TCS 3–4）和唤醒集（TCS 5–6）。休眠集把 CpuFreqProbe 的 SH0/MC0/ACV（它投过票之后）与 VideoProbe 的 `mxc.lvl` 降到 0；唤醒集放回睡前的值；醒后两个集都清空（`cd88cg7` 起 `mmcx.lvl` 与 `MM1` 分别由 bit 8、bit 16 独立控制）。
    - 2：开盖经 PDC 唤醒。GPIO 171 → PDC pin 120 → SPI 635，高电平有效（开盖为高）。只在合盖入睡、而且 WakeOnClamshell 开着时才配置。SPI 635 在运行时用 `armcpu_spi_attach` 挂上，所以 ArmCpu 睡眠时会保留它，ArmCpu 那边不用改。
    - 4：休眠集再加 `xo.lvl=0`，唤醒值 3（QcomDwc3 的投票；须与 1 同开）。
    - 8：休眠集再加 VideoProbe 的 `mmcx.lvl` 降票（须与 1 同开；与 `mxc.lvl` 拆分以免在 `disp-standby=3` 下拉塌 `MDSS_CORE_GDSC` 电源轨）。
    - 16：休眠集再加 VideoProbe 的 `MM1`（`bcm_mm1`）降票（须与 1 同开；`cd88cg7` 独立拆分）。
  - 诊断行 `[sleep sys]`。新文件 `ShengSleepSystem.{h,cpp}`；`QcomRpmh.c` 新增 `qcom_rpmh_set_request`、`qcom_rpmh_invalidate`。
  - 这些投票只在系统级 PSCI（`kern.unixnu_sleep_psci=0x4100c344`）断电时才由 RSC 执行；只用 WFI 或簇级 `0x41000044` 时写进去没有影响。
  - SM8550 的 RSC 没有 CONTROL TCS，所以没写"下次唤醒时间"：系统级断电后，"定时唤醒"不保证会触发。
- **B. TODO-3.2 完整版：MHI M3 + PCIe L2**
  - UniXNU-sheng worktree `UniXNU-sheng-feat-wifi-sleep-l2`，分支 `feat/wifi-sleep-m3-l2`：`d4afe32`、`d3a71c5`、`ad391f6`（子模块指针）。
  - Ath12kWifi worktree `Ath12kWifi-feat-mhi-m3`，分支 `feat/mhi-m3-suspend`：`70c9b34`。
  - `kern.unixnu_wifi_sleep_off` 扩到 0–3：
    - 2：关射频，然后在无线工作线程上做 WoW 握手（`ath12k_wmi_wow_enable` 等到 HTC suspend 完成），再 `ath12k_hif_suspend` 进 M3；醒来先回 M0，再发 WoW 唤醒，不重载固件。
    - 3：在 2 之后先让工作线程停在循环开头，保存端点配置空间，进 D3hot，发 PME_Turn_Off（ELBI `SYS_CTRL` bit 4），最多等 10 ms 进 L2，关 LTSSM，拉低 PERST#。醒来 PERST# 至少低 100 ms，然后开 LTSSM、等链路起来、按 `pci_restore_state` 的顺序写回配置空间，再切 D0。链路回不来时工作线程一直停着，避免碰已断开的链路。
  - 诊断行 `[wifi sleep link]`。
  - shim 里的等待函数会处理工作队列，所以 M3 请求只能排队，由工作线程在 `nw_wifi_step` 开头执行。
  - 风险：WCN7850 在 PERST# 之后 MHI 上下文是否还在，要上机看。cnss2 是这样做的，但主线 ath12k 挂起时是整机断电。
- **C. TODO-3.3：休眠时切面板偏压**（用户 2026-12-13 同意）
  - worktree `UniXNU-sheng-feat-panel-bias-sleep`，分支 `feat/panel-bias-sleep`：`8c53cac`、`62074da`、`4c105f3`。
  - `kern.unixnu_panel_bias_sleep`：1 只在平台休眠时关，2 每次熄屏都关。
  - 关：SLPIN、停时序引擎之后，按 Linux `nt36532e_unprepare` 的顺序：复位拉低 → AVEE（GPIO 31）→ AVDD（GPIO 30）。这两个是设备树里的固定稳压器使能。KTZ8866 的寄存器一律不碰。
  - 开：唤醒在 SLPOUT 之前做冷启动：先上电、做 `nt36532e_reset` 的复位脉冲，再经 CMD DMA 发 88 条初始化命令、DSC PPS 和 3 条帧率命令。CMD DMA 现在支持长包。
  - PPS 移植自 `drm_dsc_helper.c`（MIT，保留了 Intel 的声明，单独放在 `ShengDscPps.h`），结果与独立算出的值逐项一致。
  - 只有 `ShengPanelPower.cpp` 会动 GPIO 30/31/133；`ShengDisplayStandby.cpp`、`AppleARMBacklight.cpp` 仍受原来的 `LCD_BIAS` / `0x09` / `TLMM_BASE` 禁令约束，原检查照常通过。
  - 诊断行 `[panel power]`。触控固件靠 TouchProbe 已有的唤醒后 TDDI 重载恢复。MDSS GDSC 断电这一轮没做。
  - 风险：PPS 的 `pic_width` 按 msm `dsi_timing_setup` 取整屏 3048。如果唤醒后花屏，先查这一项。
- **D. 2 层 DPU 合成**
  - GopFramebuffer worktree `GopFramebuffer-feat-dpu-two-layer`，分支 `feat/dpu-two-layer`：`ef3b14c`、`5e1e745`。
  - UniXNU-sheng worktree `UniXNU-sheng-feat-dpu-two-layer`：`0a3dace`（sysctl）。
  - UniXNU worktree `UniXNU-feat-dpu-two-layer`：`94df2e2a`（子模块指针）。
  - `kern.unixnu_dpu_layers`：
    - 1：和以前一样。
    - 2：发布 `MaxNumLayers=2`，只统计 WindowServer 送来的第二层（尺寸、位置、格式）；这些交换照旧拒绝，由 WindowServer 自己合成。**这就是计划里的前提验证**，`[dpu layers]` 里 `two_layer_swaps` 一直为 0，就到此为止。
    - 3：把不缩放的 8-bit BGRA 第二层放到 DMA0/DMA1 上，比 VIG0/VIG1 高一级，按预乘 alpha 叠加，和底层共用一次 CTL flush。用到哪个混合器、在哪一级，都是运行时从 CTL0 读出来的；DMA 管线的取数、QoS、CDP 设置抄 VIG0 的。只给第二层改了的那一帧保留它；模式 3 下不排队（ShengUfs 只有 4 个 DPU 槽位）。
  - WindowServer 只在启动时读 `MaxNumLayers`，所以改完 sysctl 要注销再登录。
- **主机测试**（最后一次改动后跑过）：
  - A：`check-sleep-system-host.py`（210 项）、`check-sheng-sleep-host.py`、`check-adsp-host.py`、`check-cpufreq-snapshot-host.py`、`check-display-standby-host.py`，全部 PASS。
  - B：`check-wifi-sleep-link-host.py`（43 项）PASS。另外把 worktree 的 `drivers/Ath12kWifi` 临时指向"主检出模块 + 新 `include`/`src`"后，association、awdl、link、control、rx 都 PASS。`check-wifi-dma.py` 缺 ShengUfs 子模块跑不了；`check-wifi-event.py`、`check-wifi-firmware.py` 在主检出上也失败，是原有问题。
  - C：`check-panel-power-host.py`（C、C++ 各 209 项）、`check-display-standby-host.py`（520 项），PASS。
  - D：`Test/check-dpu-layers.py`（71 项）、`check-scaled-swap.py`（测试桩已补新成员）、`check-color-matrix.py`、`check-console-handoff.py`，全部 PASS。`check-fence-wait.py` 在未改的检出上同样失败，是原有问题。
- **编译检查**：新脚本 `scripts/check-board-compile.py`，用 XNU 构建记录的编译参数，加 `-Wall -Wextra -Werror -fsyntax-only`，前提是挂上外置盘的构建树。
  - A、B、C、D 改过的板级文件都 OK。
  - `nw_wifi.c` 用 Ath12kWifi 自己的参数编译 OK。
  - `NativeLegacyDisplay.cpp` 用构建记录的 `compile-command.json` 编译 OK。
- **`__DATA` 余量**（`check-board-compile.py --data`，按目标文件各节相对 main 的增量估算，未计对齐）：
  - 各功能的增量：
    - A 约 +128 B：`BootDiagExport` 的 sysctl OID +96、`ShengSleepSystem` +36；
    - B 约 +0；
    - C 约 +108；
    - D 约 +96：sysctl OID；GopFramebuffer 的新状态在实例里。
  - 内核目前只剩 248 B：每个功能单独编都放得下；A+B+C 约 236 B，很紧；四个一起约 332 B，预链接会失败。
  - 合到一张镜像之前，先用 `kernel-segment-slack.py` 实测；超了就把几个新开关并成一个 sysctl（每个 OID 约 96 B）。
- **还没做**：
  - 内核与镜像构建；
  - 上机；
  - MDSS GDSC 断电（这一轮不做）；
  - 系统级断电下的 PDC 定时唤醒。
- **上机顺序建议**（每一步都要用户当次同意）：
  1. **A**：先在 WFI 模式试 `kern.unixnu_sleep_system=2`，看 `[sleep sys] lid_wakes` 是否随开盖增长。再加 1，配合 `kern.unixnu_sleep_psci=0x41000044`。最后才试 `0x4100c344`。唤不醒时只能长按电源键。
  2. **B**：先用 1 测出关射频能省多少（原来的门槛是 30 mW），再依次试 2、3。看 `[wifi sleep link] back/lost`。
  3. **C**：先在亮屏状态下试 2，熄屏再亮屏，看画面和触控能不能恢复。出问题时 `sysctl -w kern.unixnu_panel_bias_sleep=0`，再熄屏、亮屏。
  4. **D**：先设 2，注销再登录，看 `[dpu layers] two_layer_swaps`。只有大于 0 才试 3。

### 0-cd88cf. Wave C：息屏/亮屏能耗再优化、深睡第一阶段、游戏（ACD 通知 AOSS、4 MiB 传输上限）——代码与主机测试完成，镜像待构建（Not run on hardware，2026-12-12）

计划见 [`docs/superpowers/plans/2026-12-12-sheng-power-game-wave-c.md`](docs/superpowers/plans/2026-12-12-sheng-power-game-wave-c.md)。

- **`cd88ce5-psci4-t2t3-reclaim-12g` 实机记录**：开机 2026-12-11 00:55 PST，分析到 07:25，共 6.5 h。数据来自平板的 PowerLog 拷贝、`pmset -g log` 和内核计数，均为只读获取。
  - **合盖真休眠** 5 h 56 min：
    - 电量 81.7% → 70.3%，约 1050 mAh，均耗约 **0.73 W**（0.70–0.76 W），每小时约 1.9%，计数 `[sleep] sleeps=1`。
    - 比 `cd88cd5` 用 60 s 测的 1.137 W 低。两者测法不同（6 h 电量差 vs 60 s 瞬时）；电量计只精确到 1%（约 ±0.03 W），且休眠中电池从 32.7 °C 降到 19.6 °C。
  - **息屏未休眠**：稳态 **1.33–1.38 W**（每小时 3.4–3.5%），比 `cd88cd5` Stage 1D 的 1.748 W 低约 0.4 W。这期间后台的 Gemini 桌面应用约占 65% 单核。
  - **亮屏**：约 4.8 W（Steam、活动监视器开着）。登录后开机自启的应用一起启动，4 min 内均耗 10 W，`cpu3-6` 最高 96.3 °C，`d1`/`d2` LMh 各降频 4 次。
  - **已上机证明的 T2/T3 部分**：
    - UFS AH8：`ah8=1/15ms/0xc0f`，`coh=1/1 poison=0/0/0`；
    - Wi-Fi ASPM：`en=1`；
    - DPU VBlank：`irqs=26032 spur=0 fault=0`；
    - 显示待机：`slp=3 wk=3 err=0 to=0`；
    - 连续运行 6.5 h 以上无异常。
  - **未上机**：
    - DFPS：本镜像没开；
    - 指纹按需供电；
    - 混合 PSCI mode 5：`cd88ce5-bright-idle` 里只有 `pd=135`，`sks` 却每秒涨十万级，所以没进本镜像。
  - **亮屏空闲功耗的根因**：任意两次 GPU 提交间隔不到 64 ms 就会置 `framing`，WindowServer 合成也算，结果 DDR 被拉到 tier 2（68.8 GB/s + ACV perfmode），L3 被拉到顶档 1804.8 MHz。见 C1。
  - **电池档设置**：`pmset -b sleep 0`、`powernap 1`、`tcpkeepalive 1`，息屏从不自动休眠。见 C2。
- **基线存档**：平板现跑的 `cd88ce5` 源码之前没有提交，这次补成提交：
  - `ShengUfs 65640b4`：Stage-1 一致性下请求列表保持 WB-IS，并预留专用 SMMU bank；
  - `UniXNU-sheng 9bd5d89`：DFPS AVR 按行数编程；
  - `UniXNU-sheng bb053fc`：息屏和休眠时清除自动充电旁路；
  - `UniXNU-sheng dbaf173`：显示唤醒后重载 TDDI 固件；
  - `UniXNU-sheng 334fcb0`：ShengUfs 指针更新。
- **Wave C 提交**（零 AI 署名，未碰 9 份策略文件，均未推送）：
  - **C1 亮屏，`UniXNU-sheng 9abafe9`**：新增 `bright_save=2`。
    - 判定为桌面合成：`framing` 成立，且没有持续渲染负载、没有 HID boost、GPU 低于 40%、没有核 ≥ 70%。
    - 桌面合成时 DDR 用 tier 1（34.4 GB/s，去抖保持 240 ms），L3 用一半（有核 ≥ 35% 时用三分之二）；游戏和交互不变。
    - 默认值仍为 1。用 `cpufreq-bright-save=2` 或 `sudo sysctl -w kern.unixnu_bright_save=2` 开启，`kern.unixnu_cpufreq` 里的 `desk=` 记录命中的窗口数。
  - **C2 息屏，工作区 `eb45326`**：`scripts/tablet-power-policy.sh --check|--apply|--revert`。
    - 电池档策略：`sleep 5`、`powernap 0`、`tcpkeepalive 0`；
    - `--apply` 由用户在平板上输 sudo 密码；
    - 测功耗脚本支持 `TABLET_ADDR`。本地存的平板地址已过期，脚本会固定校验原主机密钥。
  - **C3 深睡第一阶段**：`ArmCpu dceb852`、`UniXNU 10074d62`、`UniXNU-sheng 2693c1c`。
    - 新增 `platform-sleep-psci=<power_state>`，默认关。例如 `0x41000044`，即 SM8550 簇断电。
    - 休眠时主核用 `CPU_SUSPEND(state, 复位向量)` 代替 WFI。提前返回就照常检查中断；出错就在本次休眠里退回 WFI。
    - 真断电后经 `start_cpu → arm_init_cpu` 唤醒（`cpu_sleep()` 已把主核复位处理程序设成 `start_cpu`）。`initCPU` 在唤醒分支里补做原循环后的清理：GPIO 中断使能、GIC 使能、从 ISPENDR 读出唤醒源、重分配器和 CPU 接口。
    - 深睡期间关闭 Gunyah 看门狗（`boot_reset_watchdog_sleep_suspend/resume`），醒后重开并喂狗；关不掉就留在 WFI。
    - 计数在 `[sleep psci]`。
  - **C4 游戏，`UniXNU-sheng b00b4d3`**：`gpu-acd=1` 时，GMU 冷启动确认 ACD 阶段之后，经 AOSS QMP 发 `{class: gpu, res: acd, val: 1}`，让 AOP 降低 GX 电压裕量（Linux `a6xx_gmu.c` 也这样做；caihong 有同样代码）。
    - QMP 邮箱归 ADSP 线程所有，新增 `qcom_qmp_request_step` 和 `sheng_aoss_qmp_send`；
    - 计数在 `[gpu acd]`。
  - **C5 游戏，`RamBlock 213225e` + `UniXNU 9a6471de`**：块设备声明 4 MiB 读写上限、1024 段。原来 IOBlockStorageDriver 默认把请求拆成 128 KiB。
- **主机测试**（最后一次改动后跑过）：
  - ArmCpu：`check-sleep-host.py`（1053 checks）、`check-psci-idle-host.py`、`check-mmio-access.py` 全 PASS；
  - UniXNU-sheng 以下都 PASS：
    - `check-cpufreq-snapshot-host.py`（含新场景 `desktop-compose-save` 22 checks）；
    - `check-adsp-host.py`（4197 checks，含 QMP 请求）；
    - `check-sheng-sleep-host.py`、`check-gpu-power-host.py`、`check-gpu-dcvs-policy-host.py`；
    - `check-display-standby-host.py`、`check-thermal-policy-host.py`、`check-battery-host.py`、`check-touch-diag-export-host.py`；
  - ShengUfs 4/4 ASan/UBSan PASS；RamBlock `direct`/`persist`/`writeback`/`concurrent` PASS。
  - 跑不起来的，原因都是缺子模块或数据文件，与本轮改动无关：
    - `check-touch-host.py`：缺 `drivers/QcomGeniSpi`；
    - `check-boot-diag-resume.py`：缺 `kits/sheng/BootProgress.c`；
    - `check-sheng-gmu-startup.py`：缺 `scripts/data/adreno-inputs.json`。
  - ArmCpu.cpp 和 RamBlock 改动用 SDK 头加 XNU 私有头只做了语法级检查，改动前后诊断数相同；RamBlock 的属性段单独编过无告警。**真正编译要等内核构建。**
- **构建（2026-12-12，Not run on hardware）**：
  - **构建盘**：盘接回后 `12873` 分区没自动挂载，先 `diskutil mount disk4s3`；再卸掉失效的旧附着（disk6），重新 attach。
  - **内核** `kernel.macho` SHA-256 `6fd5d5eb5cf460627d7ef9eec72b39b991cc3a511d243cdd45fb33aa6cf1de2e`：
    - `check-kernel-archive-flags.py` OK；本机 Data UUID `9862D68A…` 保留；新符号都在。
    - 新脚本 `scripts/kernel-segment-slack.py` 算出余量：`__TEXT` +8496 B，`__DATA` 只剩 **+248 B**。
  - **之前的余量估计有误**：旧 `cd88ce5` 内核的 `__DATA` 本来只剩 320 B。HANDOFF 之前写的"`__TEXT` 余量 +15 KB"来自 `kernel-text-budget.py`，它只数非代码节，没算 Mach-O 头。
  - **第一次预链接失败**（"Native __DATA overlaps a retained segment"）：ArmCpu 深睡上下文的 280 B 静态数组把 `__DATA` 顶过了边界。修法是只在配置深睡时从堆上分配（`ArmCpu f245418`）。以后加全局变量前先跑 `kernel-segment-slack.py`。
  - **启动参数长度**：`make-payload-variant.py` 限制参数行不超过 1000 字节，cd88ce5 的参数已用 985。所以新功能都走运行时 sysctl，深睡新增 `kern.unixnu_sleep_psci`（`ArmCpu 404cf28`、`UniXNU-sheng 049f51a`）。
  - **镜像**（`scripts/build-image-variants.sh`，reclaim UEFI，NativeMetal `7c88cac` CDHash `41a0e34b…` 在信任缓存里）：
    1. `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cf-safe-12g.img`（210,919,424 B，SHA-256 `f8aec53ef8d500a2ed924a605958de86e737317a5db9830df4158b4e12b8445a`）：参数与 `cd88ce5-psci4-t2t3` 逐字相同（985 字符）。新功能默认全关，靠 sysctl 打开；只有 C5 的传输上限是常开的。
    2. `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cf-acd-12g.img`（SHA-256 `3b14045c35de2eb3e2d9fd145abe9a43eca20eb1458e4b13548124d7c7431362`）：在 safe 上加 `gpu-acd=1`（995 字符）。
  - **第二轮（cd88cf2，最新，上机用这一版）**：在 cd88cf 基础上新增：
    - TODO-3.2 第一步：`kern.unixnu_wifi_sleep_off`，休眠时关射频，`UniXNU-sheng dc47b06`；
    - caihong 风格的 UFS 流水读：ShengUfs `85c782b`、RamBlock `91c01ff`，总开关 `kern.unixnu_ufs_readv`，默认开。
    - 内核 SHA-256 `481ec6586fe16ad0d09361bf250286e0fe40c28d0c7ba7a34563737f8eb9ccc4`，`__TEXT` 余量 +8400 B，`__DATA` 余量 +248 B，编译参数检查 OK。
    - 镜像：
      - `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cf2-safe-12g.img`：SHA-256 `08416a8ec8abe519bb3ead9beeac498772324eb76219233d120ec492467c1487`，参数 985 字符，与 cd88ce5-psci4-t2t3 相同；
      - `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cf2-acd-12g.img`：SHA-256 `c67afd401c7864f8c2125ce0a4a745ca42c51d2afff2295356ad221990034478`。
    - 主机测试全过：ShengUfs 4/4、RamBlock `direct`（含多暂存缓冲读）/`persist`/`writeback`/`concurrent`/`seeddisk`、Wi-Fi 9 项、休眠、调频。
    - 已有失败：`check-wifi-event.py`、`check-wifi-firmware.py`、RamBlock `Test/sparse.cpp`，在不含改动的代码上同样失败。
    - TODO-3.1 第二阶段、TODO-3.2 完整版、TODO-3.3、caihong 2 层 DPU 合成只有设计，带测量门槛，见计划第 5 节。
  - **safe 镜像上的运行时 A/B**（root，用户在平板终端执行 `sudo sysctl -w`）：
    - `kern.unixnu_bright_save=2`：桌面合成降 DDR/L3；
    - `kern.unixnu_disp_dfps=1`：120↔60 Hz；
    - `kern.unixnu_fp_power=1`：指纹按需供电；
    - `kern.unixnu_sleep_psci=0x41000044`（十进制 1090519108）：深睡。
    - `kern.unixnu_wifi_sleep_off=1`：休眠时关射频，用来量 Wi-Fi 在休眠里的功耗；
    - `kern.unixnu_ufs_readv=0/1`：UFS 流水读开关，用来对比读吞吐，出问题时立刻退回串行读。
- **`cd88cf2-safe` 上机（2026-12-12 04:56 PST，用户进 fastboot 后 `fastboot boot`，槽位 a，重试计数 7）**：
  - **启动**：约 60 s 后 SSH 恢复。
  - **新 sysctl 默认值**：`bright_save=1`、`sleep_psci=0`、`wifi_sleep_off=0`、`ufs_readv=1`、`disp_dfps=0`、`fp_power=0`，都对。
  - **回归检查全部正常**：
    - UFS `coh=1/1`、`ah8=1/15ms/0xc0f`、`poison=0/0/0`；
    - 显示待机就绪，VBlank `irqs=740 spur=0`；
    - Wi-Fi ASPM `en=1`，en0 已连上；
    - 触控 `st=4 err=0`。
  - **C5 已上机确认**：`ioreg` 里 NativeRamBlock 发布了 `IOMaximumBlockCountRead/Write=8192`、`IOMaximumByteCountRead/Write=4194304`、`IOMaximumSegmentCountRead/Write=1024`。
  - **顺序读**：用 `dd bs=4m count=256` 读开机后未进缓存的 2077 资源包，得到 **1.23 GB/s** 和 **1.16 GB/s**；`bs=64k` 读 256 MiB 是 1.0 GB/s；读完 `poison=0/0/0`，`timeouts` 没有增加。
    - `cd88cd5` 记录的是 318.5 MB/s（64 MiB），但测法不完全相同。
  - **UFS 流水读 A/B**（用户执行 `sudo sysctl`，每个文件都是首次读）：
    - `ufs_readv=0`（只有 4 MiB 上限）：525 MB/s 和 465 MB/s，等待超时计数 7 → 71；
    - `ufs_readv=1`：1.23 GB/s 和 1.16 GB/s。
    - 结论：流水读约 **2.4 倍**；单靠 4 MiB 上限比旧的 318.5 MB/s 高约 50%（测法不完全相同）。
  - **数据正确性**：对两个资源包从 1 GiB 偏移起各 512 MiB，先在 `ufs_readv=0` 下算 SHA-256；然后 `ufs_readv=1` 加 `sudo purge` 清缓存，从闪存重读一遍。两次哈希完全一致，`poison=0/0/0`。
  - **亮屏 A/B**（纯电池，`usb=0`；用户执行 `sudo sysctl`。sudo 的指纹 PAM 已按用户要求在 `/etc/pam.d/sudo_local` 注释掉，备份为 `.bak`）：
    - **第 1 轮作废**：前台"音乐"窗口里一直在跑的 Core Animation 动画，让 WindowServer 占 72% CPU、GPU 处于 L8 忙 35%，整机 7.7 W。
      - 冻结"音乐"进程不起作用，因为这类动画由渲染服务器自己执行；关掉窗口后 WindowServer 降到 3.2%，整机 5.2 W。
      - 这一个前台动画就多耗约 **2.5 W**。
      - 这种持续高负载下，`bright_save=2` 的判定时断时续（每秒约 85 次判成桌面合成），而升档立即生效、降档要连续满足，所以 L3 和 DDR 始终降不下来。
    - **第 2 轮（静止桌面，活动监视器开着）**：
      - 原状约 4.58 W；
      - `bright_save=2` 约 4.52 W；
      - 再加 DFPS 约 4.36 W；
      - 差值接近电量计分辨率。
      - DFPS 的进出机制正常：2 min 内进 60 Hz 45 次、退 45 次，`vtot=2198`，但每次停留很短。
  - **送显已全部零拷贝**：`[direct scanout] flips=86481 copied=0`，`[swap stats] copy=0`，所以 Wave C 计划里的"零拷贝送显"不用做。
    - 另一个现象：82,900 帧在送显前要等 GPU 画完，累计 213 s，其中 `waits>=8ms=5384`。WindowServer 合成本身很重，可能是某些图层效果在本机走了较慢的路径，待用 root 对 WindowServer 采样确认。
- **cd88cf3（2026-12-12，Not run on hardware）**：桌面合成状态加滞回，由它驱动 L3、DDR、GPU 频率和 60 Hz DFPS（`UniXNU-sheng a538cce`）。
  - **状态机**：CPU 调频线程里用平滑后的负载维护状态：最忙核，以及按 100% 忙折算成频率的 GPU 工作量（与 GPU 当前频率无关）。
    - 连续 4 个窗口负载都轻才进入；平均负载到 900‰（CPU）或 380 MHz（GPU）就退出；
    - HID 输入、游戏渲染、画面不再合成、熄屏时立即退出；
    - `kern.unixnu_cpufreq` 里新增 `desk_state` 和 `desk_flips`。
  - **`bright_save=2`**：桌面合成状态下降 L3 和 DDR；GPU 调频按约 70% 忙选频（reason 9），不再每次等显示就拉满。
  - **`disp-dfps=3`**：桌面合成状态下、500 ms 内没有 HID 输入，即使有帧在刷新也保持 60 Hz；状态一翻转就唤醒显示线程。
  - **主机测试**：`desktop-state` 56 项、GPU 桌面选频、DFPS 模式 3 都通过。
  - **内核**：`a72abee6836c4f467c2a59edf5f7e3a5d9f7ea300f5249b3fc01c2cd5e72bd78`，`__DATA` 余量 +248 B。
  - **镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cf3-safe-12g.img`，SHA-256 `f195b0e352d96b6bb8506e5a381c59040d602f43f27cb7c7d861e29a9c26d0f4`。
  - **构建时外接盘掉线两次**：重新挂载步骤是 `diskutil mount disk4s3` → 卸掉失效的旧附着 → `hdiutil attach`。
- **cd88cf3 上机（2026-12-12/13）**：
  - **启动**：第一次 `fastboot boot` 后回到了 fastboot，原因未查明；`kern.unixnu_prev_log` 读出来是空的，槽位重试计数仍为 7。第二次启动成功，开机约 60 s 后 SSH 恢复。
  - **回归检查**：UFS `coh=1/1 poison=0/0/0`，显示待机就绪，VBlank 无伪中断，触控 `err=0`。
  - **"音乐"转圈页面下的 A/B**（纯电池，电量 41%，`power-cd88cf3-music-ab`）：
    - 原状：~5.84 W，L3 1805 MHz，GPU 多在 L8 且只忙 8%，WindowServer ~49%。
    - `bright_save=2`：5.6–6.0 W，L3 1267 MHz，GPU 降到 L1–L3（忙 16%），DDR 部分时间在 tier 1。
    - 再加 `disp_dfps=1`：~5.7 W，期间进入 60 Hz 的次数为 0，因为持续动画时 AUTO 不会降频。
    - 功耗差在电量计误差内（≤0.2 W）。这个场景里 GPU 不是耗电大头，主要是 WindowServer 的 CPU 和 120 Hz 刷新。
  - **状态翻转**：v2 的状态机在原状时约每 5 s 翻 2 次，开 `bright_save=2` 后每 5 s 翻 8–12 次，GPU 档位跟着在 1/3/4/5 之间跳。
    - 原因：平滑按调频窗口计算，窗口只有 8–16 ms，时间常数约 64 ms。
    - 修正 `UniXNU-sheng 0ea30e5`：改成按真实时间平滑（400 ms），进入要 200 ms，进入后至少停留 1 s，加退出原因计数 `desk_exit`。
    - 同一提交里，DFPS 模式 3 改为只看 calm（没有 HID、没有游戏、亮屏），不再看负载；`bright_save=2` 的 L3/DDR 接管只在有帧合成时生效。
    - 待编进 cd88cf4 后上机验证。
- **cd88cf4 上机（2026-12-13 09:40）**：一次启动成功，约 50 s 后 SSH 恢复。镜像 `boot-v4-payload.bigwin-cd88cf4-safe-12g.img`，SHA-256 `d1821d29c87873ce765063e2a6ee3d9ae159c83358a20ce9d5f946ac27e4c396`，内核 `663256f3…`。回归检查正常。
  - **⚠ 在修好之前不要再开 `kern.unixnu_disp_dfps=3`**：A/B 时切到模式 3 后，画面闪了一下，然后开始花屏。脚本在 09:48 恢复 `disp_dfps=0` 后画面恢复正常。
  - **原因 1（策略反馈环）**："音乐"的动画持有 GPU 渲染租约，GPU 忙 25% 上下时被判成"游戏渲染"，calm 随之翻转，`desk_exit` 里 render 一项达到 161 次。
    - 降到 60 Hz 后 GPU 负载下降、判定解除，回到 calm；偶尔越过阈值又被判成游戏，切回 120 Hz 后负载上来，判定继续保持。
    - 结果 DFPS 在 1.5 min 里进出了约 143 次，大约每秒一次。
  - **原因 2（硬件切换不安全）**：`applyDfpsHw` 运行中改写两路 DSI 的 `VID_CFG0`，两路 INTF 的 AVR 寄存器也是先后分开写的，没有在 VBlank 里统一生效。
    - 画面静止时这样切（模式 1）没有问题；画面在动、而且频繁切换时就花屏。
    - 花屏期间 `[direct scanout] latch>50ms` 从 0 涨到 2227，平均锁存时间从 3.3 ms 涨到 10.4 ms。
  - **省电潜力**：在 60 Hz 的那段时间，WindowServer 从 61–78% 降到 31–34%。整机从约 7.5 W 降到约 5.0 W，但那段时间屏幕在花、送显卡顿，帧本身就少了，这个数字偏乐观。
  - **修法（待做）**：
    1. 每档至少停留 3 s，只有 HID 输入时立即切回 120 Hz；"游戏渲染"判定加时间滞回；
    2. 只在 VBlank 中断之后的空档里同时改两路 INTF；`VID_CFG0` 只在打开 DFPS 模式时写一次。
- **DFPS v3 修复（`UniXNU-sheng 1a151a5`，2026-12-13 在 `cd88cg2-safe` 实机验证失败，见 §0-cd88cg 第四轮；⚠ 修复前不要再开 `kern.unixnu_disp_dfps`）**：
  - **策略**（`sheng_disp_dfps_decide`）：
    - 退回 120 Hz 立即生效：HID 输入、熄屏、休眠、识别为游戏、AUTO 模式下出现新帧；
    - 进入 60 Hz 要求距上次切换至少 3 s；
    - DESKTOP 模式在 2 s 没有 HID 输入后，即使有帧在刷新也进入 60 Hz；
    - 游戏判定：GPU 工作量（折算到 100% 忙的 MHz）约 1 s 平均值 ≥ 400 MHz，判定后保持 10 s。这个量不随刷新率变化，所以不会形成反馈环。
  - **时序**：工作线程只负责发起切换请求，由 INTF_1 VSYNC 中断在同一个垂直消隐期里写两路 INTF；没有可用的 VSYNC 中断就不切换。DSI 的 AVR 开关只在第一次进入时写一次，DFPS 关闭或面板进入待机时才清掉。
  - **看门狗**：切换后 3 s 内，送显锁存超过 50 ms 的次数涨了 ≥ 3，就自动关掉 DFPS 并记一次故障。
  - **诊断**：`[disp dfps]` 新增 `irq`（在中断里完成的切换数）、`to`（等 VSYNC 超时、未切换的次数）、`fault`、`dsi_avr`。
  - **主机测试**：`check-display-standby-host.py` C/C++ 各 520 项通过；驱动文件用 `-Wall -Wextra` 做语法检查，零告警。
  - **上机顺序**：
    1. 先在静止桌面试模式 1；
    2. 再在"音乐"转圈页面试模式 3，用户看着屏幕。
    - 出问题时执行 `sudo sysctl -w kern.unixnu_disp_dfps=0`，或熄屏再亮屏。
- **上机测试矩阵**（每一步都须用户当次同意）：
  1. **启动 `cd88cf2-safe`**：先确认没有回归（UFS、显示待机、触控、休眠唤醒），再在这张镜像上用 sysctl 逐项打开新功能。
  2. **亮屏 A/B**：`kern.unixnu_bright_save=1/2`，看功耗和 `desk=`；拖窗 `window_drag_bench.js` 不掉帧；2077 不回退。
  3. **深睡**：`sudo sysctl -w kern.unixnu_sleep_psci=1090519108`。
     - 合盖 10 min，要看到 `[sleep psci] pd>0 err=0`、`wdt_off == wdt_on`、唤醒正常，再和 0.73 W 对比。
     - 唤不醒时只能长按电源键，因为看门狗那段时间是关的。
  4. **ACD**：启动 `cd88cf2-acd`，要看到 `[gpu acd] ok=1`，再比较 2077 同频下的 GPU 功耗和温度。
  5. **UFS**：测 64 MiB 顺序读和 2077 读档时间。若有提升，再做 C5 第二步：RamBlock 加多槽流水读接口，ShengUfs 用多条命令并发。
  6. **休眠中 Wi-Fi 开/关各测一次**，量化 TODO-3.2 的上限，再决定是否做 MHI M3/L2。
  7. **用户运行 `scripts/tablet-power-policy.sh --apply`**。
- **更正**：§0-cd88cd 移植清单第 1 项写的"`UniXNU PR #377` / caihong v110"不对。UniXNU 没有 #377，caihong v110 是 `breezeczz/UniXNU-caihong` 的 commit `de73d3f27a`。

### 0-cd88ce. 亮屏全栈节能优化 T1（Wave B1）+ T2（外设总线）+ T3（硬件 DPU VBlank IRQ + NT36532E AVR 120↔60 Hz DFPS）代码、单测与 `cd88ce` 三档镜像构建离线审计全绿，待用户同意后上机验证（Not run on hardware，2026-12-11）

- **上游查重**：`git fetch --all` + `gh search prs` 查过 `UniXNU/*`、`CrossDarwin/*`、`rponeawa/*`（VBlank IRQ / AVR DFPS / UFS Auto-Hibern8 / WCN7850 ASPM L1 / 亮屏混合 PSCI / focus-pen 忙等修复），没有现成实现；所有硬件寄存器严格对照固定基线 `ianchb/sm8550-mainline @ 42f3b40c`（`sm8550.dtsi`、`dpu_9_0_sm8550.h`、`dpu_hwio.h`、`dpu_hw_intf.c`、`mdss.xml`、`dsi.xml`、`panel-novatek-nt36532e.c`、`include/ufs/ufshci.h`、`ath12k/pci.c`）与 Qualcomm `sde_hw_intf.c` / `sde_encoder_phys_vid.c` / `dsi_ctrl_hw_cmn.c` 核验。
- **已落地提交（全部零 AI 署名、未触碰 9 份策略文件、每项独立 boot-arg + root-only RW sysctl）**：
  1. **T1（Wave B1 亮屏 SoC 调频 / DDR / GPU / 混合 PSCI / focus-pen 忙等修复）**：
     - `ArmCpu @ 22614b4262`：新增 `ARMCPU_PSCI_MODE_HYBRID (mode=5)`——息屏复用 `mode=4` `parked_mask`，亮屏无活跃 GPU 渲染时允许零外设 SPI 核（X3 `CPU 7`、A510 `CPU 1..2`）在连续 `≥2` 次 `≥8 ms` 空闲后进入 `0x40000004` 断电。
     - `UniXNU-sheng @ 75804aeadb`：`CpuFreqSnapshot.h` / `CpuFreqProbe.cpp` 新增 `cpufreq-bright-save=0|1`（`kern.unixnu_bright_save`）消除静态亮屏 `d1=1401 / d2=1708 MHz` 假锁、200 ms 静默后释放 `d0 768 MHz` 底频（HID 0 ms 瞬回）、DDR `mem_bcm` 非帧期 2 窗防抖 + `240 ms` hold；`GpuDcvsPolicy.h` / `GpuPowerProbe.cpp` 亮屏桌面 GPU 空闲底频 `L3 (348) → L1 (220 MHz)`（游戏期间保持 `L3`）；`scripts/focus-pen.c` 用 `nanosleep` 替换空 `CFRunLoopRunInMode` 忙等循环（修复实机空闲 `1.7% CPU` 消耗）。
  2. **T2（外设总线节能：UFS AH8 + Wi-Fi PCIe ASPM L1 + 指纹按需供电）**：
     - `ShengUfs @ 491b27675b`：新增 UFSHCI `CAP bit 23` 门控 + `AHIT (0x18)` 自动 Hibern8（`native-ufs-ah8=<ms>`、`kern.unixnu_ufs_ah8`、`[ufs] ah8=cap/ms/reg` 遥测）。
     - `UniXNU-sheng @ 196d2b216c`：新增纯 C `ShengPowerBus.h` + `power_bus_host.cpp`；`WifiProbe.cpp` 固件加载并挂上多向量 MSI 后按 PCIe 规范（先 RC 后 EP 开启，先 EP 后 RC 关闭）支持 ASPM L1（`wifi-aspm=0|1`、`kern.unixnu_wifi_aspm`、`[wifi aspm]`）；`FingerprintProbe.cpp` 支持按需通断 `ldob9 (3.3 V)`（`fp-idle-power=0|1`、`kern.unixnu_fp_power`）并将空载 20 Hz (`50 ms`) 轮询降至 `200–500 ms`。
  3. **T3（显示子系统：硬件 DPU VBlank IRQ + `NT36532E` 硬件 AVR 120↔60 Hz DFPS）**：
     - `GopFramebuffer @ 1f19ba4fda` & `UniXNU @ 1ca0e6537d`：`NativeLegacyDisplay.cpp` 接入可选 `sheng_dpu_vblank_*` 硬件 VBlank 回调（`gop-hw-vblank=0|1`，零客户/零 pending latch 自动 disarm，0 空闲 IRQ）与 `sheng_disp_dfps_note_activity()` 翻转瞬时恢复 120 Hz。
     - `UniXNU-sheng @ bfddb1e1e3`：`ShengDisplayStandby.{h,cpp}` 接入 MDSS `GIC_SPI 83`（INTID `115`）→ `MDP INTR_EN/STATUS/CLEAR` `BIT(27)`（`dpu-vblank=0|1`，带风暴保护与 Stage 1C/1D 时钟门控前后严格挂起/恢复），以及 `NT36532E` 硬件 AVR `120.6 ↔ 60.3 Hz`（`DSI0/1 VID_CFG0 BIT(29)` + `INTF_1/2 AVR_VTOTAL=2×1,652,896=3,305,792` 连续模式，零 PLL/PHY 重训、`disp-dfps=0|1|2`、`kern.unixnu_disp_dfps`、`[disp dfps]`/`[disp vblank]` 遥测）；`BootDiagExport.c` 暴露全部 5 个 root-only RW sysctl。
- **全量主机 ASan/UBSan 单测（8/8 全部 PASS）**：
  - `armcpu_psci_idle_host`（97 checks PASS）、`ShengUfs` 4/4（含 UFS AHIT）、`check-cpufreq-snapshot-host.py`（全部 24 场景含 `bright-save-policy` PASS）、`gpu_dcvs_policy_host`（含 `testBrightSaveDesktopFloor` PASS）、`power_bus_host`（22 checks PASS）、`check-display-standby-host.py`（C/C++ 各 210 checks PASS）、`GopFramebuffer` 3/3、`check-focus-pen-host.py` + `focus-pen.c` `-Werror` 零警告编过。
- **内核与镜像离线构建与审计（全部 PASS）**：
  - `kernel.macho` SHA-256 **`b2200328fb8338b998ea094cfd1d046204bd22211f2460068daf97b73bc43624`**：`check-kernel-archive-flags.py` PASS；`__TEXT` **`1,930,151 B`（余量 `+15,449 B`）**；仅含本机 Data 种子 UUID `9862D68A-DD4D-4E4D-B046-8CDF1A344830`；`NativeMetal @ 7c88cac` CDHash `41a0e34b...` 在 trustcache 内（`True`）。
  - **安全兜底（`awdl-on.args`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88ce-safe-12g.img`（`210,915,328 B`，SHA-256 `5c92381bc7360d1a...`）
  - **分阶段 B1（10.46 GiB UEFI + T1 Wave B1 + Stage 1D + 可热切 T2/T3）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88ce-b1-reclaim-12g.img`（`210,919,424 B`，SHA-256 `6c84e21c453052b7...`，`disp-standby=3 armcpu-psci-idle=5 cpufreq-bright-save=1`）
  - **全量 T1+T2+T3（10.46 GiB UEFI）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88ce-full-reclaim-12g.img`（`210,919,424 B`，SHA-256 `c6d1da95b094875b...`，`disp-standby=3 armcpu-psci-idle=5 native-ufs-ah8=15 wifi-aspm=1 fp-idle-power=1 dpu-vblank=1 disp-dfps=1`，且 `cpufreq-bright-save=1` 默认开启）
- **实机 2 小时待机差距审计（`cd88cd5` 拔线实测，2026-12-11）**：
  - 真实 2.04 h 拔线息屏（`19:17:07 → 21:19:16`，`g1+g2: 2789 → 1715 mAh`，`30% → 19%`）均耗 **`1.955 W`（`5.4%/h`，折合 `~18 h`）**，高于 60 s 实验室息屏（`1.748 W`）`+0.21 W`、高于真休眠（`1.137 W`）`+0.82 W`；根因是电池档 `pmset -b sleep = 0` / `powernap = 1` / `tcpkeepalive = 1` 导致 2 小时内 **`[sleep] sleeps=0`** 从未进真休眠，且后台任务（`IntelligencePlatformCompute`/`BiomeAgent`/`Steam`/`unixnu-focus-pen`）持续唤醒 E 核。
  - 真休眠实测 `1.137 W` vs `< 0.8 W`（差距 `+0.34 W`）及 Android 级 `< 0.35 W` 的剩余大头：`ArmCpu` `sleepBootWait` 仅浅 `WFI`（未发 SM8550 Cluster/System `PSCI 0x41000044` + RPMh Sleep Set，CX/MX 未塌缩，约 `0.4–0.5 W`）、WCN7850 休眠期未进 MHI M3 / PCIe L2（约 `0.15–0.20 W`）、`MDSS_GDSC` 与 TDDI `±5.8 V` 未断（约 `0.15 W`）。
- **待办 TODO（按优先级推进）**：
  - [ ] **TODO-1（部分完成，见 §0-cd88cf）**：T2 的 UFS AH8、Wi-Fi ASPM，以及 T3 的 VBlank，已在 `cd88ce5-psci4-t2t3` 上机证明；DFPS、指纹按需供电和 mode 5 还没上机。原计划：上机 RAM-boot **`cd88ce`**（`cd88ce-b1-reclaim-12g` 或 `cd88ce-full-reclaim-12g`），逐项验证 T1（Wave B1 + 混合 PSCI `mode=5` + `focus-pen` 降回 `0%` CPU）、T2（UFS AH8 + Wi-Fi ASPM L1 + 指纹按需供电）、T3（硬件 DPU VBlank IRQ + `NT36532E` AVR `120↔60 Hz` DFPS），并实测亮屏静态、息屏及 `platform-sleep` 功耗。
  - [x] **TODO-2（工具已完成：`scripts/tablet-power-policy.sh`，等用户 `--apply`）（Track 2B/2C 自动休眠策略，零代码降 `1.96 W → ≤ 1.14 W`）**：确认 `cd88ce` 休眠唤醒稳定后，配置电池自动休眠（如 `sudo pmset -b sleep 5 powernap 0 tcpkeepalive 0`）并验证长时无人值守自动进 `platform-sleep` 与干净唤醒。
  - [ ] **TODO-3（深睡下探 `< 0.35 W` 过夜待机阶段；2026-12-13：3.1 第二阶段、3.2 完整版、3.3 的代码已在各自 worktree 完成，待构建、上机，见 §0-cd88cg）**：
    1. （第一阶段的代码已完成，见 §0-cd88cf C3，待上机；系统级 `0x4100c344` 加 RPMh 休眠集和 PDC 是下一阶段）`ArmCpu` `sleepBootWait` 接入 SM8550 Cluster/System `PSCI 0x41000044` + RPMh Sleep Set，实现休眠期 CX/MX/AOSS 真塌缩（预计再降 `~0.4–0.5 W`）；
    2. `WifiProbe` / `Ath12kWifi` 接入休眠期 WCN7850 MHI M3 / PCIe L2（预计再降 `~0.15–0.20 W`）；
    3. 评估休眠期 `MDSS_GDSC` 断电 + 醒后冷重初始化（预计再降 `~0.15 W`，高风险单独验证）。
  - [x] **TODO-4（已于 2026-12-11 完成首批稳定特性大合并 PR 上游提交 + `LLM-Docs` 同步）**：已将全部已实机验证稳定的通用改进按仓库合并提交至 `UniXNU/*` 主线（均已全量主机 ASan/UBSan 单测 + `porting-record` CI 绿灯，不含未上机的 `cd88ce` 与本机 12 GiB 专有项）：`UniXNU/NativeMetal#73`（stacked on `#71`）、`UniXNU/GopFramebuffer#15`、`UniXNU/UniXNU-sheng#183`、`UniXNU/ArmCpu#9`、`UniXNU/ShengUfs#16`、`UniXNU/RamBlock#6`、`UniXNU/UniXNU#366` 及配套双语进度 `UniXNU/LLM-Docs#10`。后续按需复跑 `cd88cd5-disp3-reclaim-12g` Cyberpunk 2077 零回归核验。

### 0-cd88cd. Build 2（`cd88cd`→`cd88cd5`）全栈实机通关——息屏 `1.748 W` / 真休眠 `1.137 W`（`-54.7%`）+ 新 UEFI 再增 `+149.11 MiB`（`10.46 GiB`）+ SM8550 Stage-1 WB-IS 真相干 UFS `coh=1/1`（读 `318.5 MB/s` `+93.5%` / 写 `765.6 MB/s` `+86.4%`）+ PR #182 `17.67 ms` 低延迟音频（2026-12-11）

- **上游与外部仓查重范围与结论（全部 `git fetch --all` + `gh search prs` 核对）**：
  - 已查 `UniXNU/UniXNU`、`UniXNU/UniXNU-sheng`、`UniXNU/UniXNU-sm8550-common`、`UniXNU/NativeMetal`（含 `main`、`pr-71`、`pr/sheng-mc120-nmv2-coherent-perf`、`pr/a750-opts-and-fixes`）、`UniXNU/LLM-Docs`、`UniXNU/uefi-sheng`、`UniXNU/DarwinBoot`、`UniXNU/GopFramebuffer`、`UniXNU/RamBlock`、`UniXNU/ShengUfs`、`UniXNU/ArmCpu`、`CrossDarwin/*`、`rponeawa/*`、`steelbrain/metal2vulkan`：
    - **GPU/NativeMetal**：上游 `NativeMetal` PR #69 / #70 / #71（FramePacing HUD、ETC2/ASTC/PVRTC1、GMEM+VSC HW LRZ、Turnip SYSMEM FastSync/CCU、NIR undef-phi 修复、Coherent/WC IOSurface、HazardTracker/ObjC CPU 优化）**均已在本机 `NativeMetal @ 7c88cac` 内**，叠加本机 `cd88bs..cd88ca` A740 1x SYSMEM / 1-tile demote / clean-only 屏障等 22 项提交；`steelbrain/metal2vulkan` 与 `rponeawa/*` 针对 A740 NativeMetal / 显示休眠 / XNU PSCI 均查过，没有新增可迁方案。
    - **已移植合入本机的上游新增功能与性能/内存/音频/存储优化**：
      1. **`ShengUfs`（`UniXNU PR #377` / caihong v110）**：UFS 相干 DMA 快速路径（相干模式下跳过 UCD 与数据区 `cacheCivac`/`cacheInvalidate`，仅对非相干缓存 UTRD 执行维护）+ 自适应先自旋后休眠完成等待（降低游戏资产加载与后台 UFS I/O 的 CPU/功耗开销）。
      2. **`RamBlock`（上游 `NativeRamBlock` 吞吐调优）**：直通模式 `kStagePages` `32→64`、`kStagePool` `8→16`、`kRanges` `16→32`，翻倍并发与单次暂存跨度，降低游戏数据卷与 swap/压缩回写争用。
      3. **`UniXNU-sheng` PR #182（低延迟 CoreAudio + ADSP 幽灵回声防护）**：macOS 默认 `audio-period-ms=1`、`ShengAudio.driver` HAL `48/240/8192` 帧几何（~18 ms RT 音频延迟）、音频内核线程提至 `BASEPRI_PREEMPT_HIGH (93)` 避免 VM 压缩饿死，并加 `out_consumed` 幽灵回声防护（保留本机 Halo/Mic/音量增强）。
      4. **`UniXNU-sheng` PR #183**：`TouchProbe.cpp` 支持 `touch-raw-max-x` / `touch-raw-max-y` 启动参数校准覆盖。
      5. **`uefi-sheng` PR #11 + `DarwinBoot` PR #9（内存再回收）**：`uefi-sheng` 与活体 ABL `Free[]` 求交回收 `Display Demura gap0`（`0xa3080000`）、`DBI Dump`（`0xa6100000`，15 MiB）及 MPSS 关闭时的 `rmtfs-region@ccd00000`；`DarwinBoot` 动态高地址窗口纳入 `EfiBootServicesData` 并将窗口上限扩至 16 GiB，同时完整保留本机 12 GiB `owned_memory_floor = 0x8C0000000` 约束（并修复 EDK II CLANGPDB `-Werror -Wunused-function`）。
      6. **`UniXNU` 工具链与启动稳定性（上游 PR #373 等）**：`rust-pac-rewrite.py` 支持 `x0..x28` outlined tail call（`br x23`）、`devicetree.py` 窗口上限同步至 16 GiB、`xnu-panic-screen.c` 精简字库至 91 字形（32..122）保留探测空洞余量。
    - **Build 2（`cd88cd`）显示深度待机 Stages 1C/1D（上游 `UniXNU/*`/`CrossDarwin/*`/`rponeawa/*` 查过，没有现成实现）**：
      - 基于 `cd88cc` Step 1 实机寄存器快照（`DSI_6G_REG_SHIFT = +4`、`ctrl = 0x1f7`、`mdp_lut = 0x0`、`INTF_TIMING_ENGINE_EN = +0x000`）完整实现：
        - **Stage 1C（`disp-standby=2`）**：息屏后关停 `INTF_1/2` 定时引擎、经双 DSI LP11 CMD 模式发送 NT36532E `0x28`（DISPOFF）→ `0x10`（SLPIN）并切入低功耗待机；亮屏前反向 `0x11`（SLPOUT）→ `120 ms` → `0x29`（DISPON）恢复视频模式与 `INTF_1/2`。
        - **Stage 1D（`disp-standby=3`）**：在 Stage 1C 基础上门控 `DISP_CC` 活跃分支 CBCR（跳过未启用的 `mdp_lut`，绝不碰 `AHB` / `MDSS_GDSC` / TDDI `reset-gpio` / `vddio` / KTZ8866 `AVDD/AVEE`），并通过 `GopFramebuffer` `NativeLegacyDisplay` 弱符号栅栏 `sheng_display_standby_notify` / `sheng_display_standby_wait_awake` 确保唤醒期间零 MDP 寄存器竞态；支持 `ShengSleep.cpp` 联动与运行期 `sudo sysctl -w kern.unixnu_disp_standby=0|1|2|3` 无重启热切换；`[disp pm]` 同步接入 `BootDiagExport.c` 与 `scripts/nm-perf/sheng_power_probe.sh`。
- **本轮干净提交（均未 push，零 AI 署名，未触碰 9 份本机根卷策略文件）**：
  1. `uefi-sheng @ ec496e3ff2`：`feat(sheng): reclaim ABL-free Demura, DBI Dump, and rmtfs carveouts`
  2. `UniXNU/drivers/DarwinBoot @ 757f73ab02`：`feat(memory): include EfiBootServicesData in dynamic high-bank sizing with 12 GiB floor`
  3. `UniXNU/drivers/GopFramebuffer @ 10753dfb91`：`feat(display): add weak display-standby wake fence hooks in NativeLegacyDisplay`
  4. `UniXNU/drivers/RamBlock @ 9e1426c404`：`perf(storage): double direct-mode staging size, pool, and concurrent ranges`
  5. `UniXNU @ 54f2721d11` + `b546fe02e8`：`fix(tools)`（PAC/ADT/panic font）+ `chore(submodules)`（DarwinBoot/GopFramebuffer/RamBlock）
  6. `UniXNU-sheng/drivers/ShengUfs @ b199ac0e44` + `7d232fc1b2` + `263b84afda` + `ce40aa2a5c`：移植上游自适应完成等待与数据路径相干快速路径；经实机定位并实现 SM8550 Stage-1 36-bit 1 GiB WB-IS 恒等映射（采用 `dpuEnable` 同款 `i564` 自指 `l1[0]=tblPa|3` + `l1[2..63]` `MAIR0=0xff / SH=IS`，保持 `CBAR=0x10000` 不变，支持 ATOS/FSR 自动回退）
  7. `UniXNU-sheng @ cd52c827fc` + `3043035917` + `9794b5022f` + `cb37f7233a` + `d33ae020c0` + `79950efb85` + `037cbb3f85` + `06275d0bde` + `39da6c340b` + `35dce00aa5`：Build 2 显示待机 Stages 1C/1D（`0xd0010000:0x1000` 低端 WC CMD DMA 页）+ PR #182 低延迟音频 + PR #183 触控校准 + `[ufs]` 诊断导出 + `ShengUfs` Stage-1 WB-IS 指针更新
  8. 本仓库：`scripts/nm-perf/sheng_power_probe.sh`（`17a68a6cf5`）+ `scripts/nm-perf/sheng_sleep_power_test.sh`（`f0457bb07b`，增采 `[disp pm]`）+ `HANDOFF.md`
- **主机测试全绿（全部在最后一次代码改动后 ASan/UBSan `-Werror` 重跑通过）**：
  - `uefi-sheng`：`test_memory_map.py` PASS（12 GiB `count=89/128`, `reclaimed=181.00 MiB Conv`, `bank1_high=9.000 GiB`）
  - `DarwinBoot`：4/4 套件 PASS（`test-memory-window` 400 随机图、`test-memory-outside` 600 随机图、`test-loader-inputs` 1200 随机图、`test-adt-window` 19 拒收用例）
  - `UniXNU`：`rust-pac-rewrite.py` 全单元 PASS
  - `GopFramebuffer`：`check-scaled-swap.py` + `test_direct_pipeline_fsm` + `test_frame_lag_and_timed_present` + `test_latch_2stage` + `test_scan_return` + `test_snapshot_pin` 全 PASS
  - `RamBlock`：`DirectDisk` + `Persist` + `Writeback` + `Concurrent` 全 PASS
  - `ShengUfs`：`CompletionWait` + `RootCommands`（含新相干模式跳过 UCD/data 维护单测）+ `SmmuTakeover` + `TransferPoll` 全 PASS
  - `UniXNU-sheng`：`check-display-standby-host.py`（C11/C++17 各 **190 checks PASS** + 源码不碰 `LCD_BIAS` 契约 PASS）、`check-sheng-sleep-host.py`（`467 + 6` PASS）、`check-cpufreq-snapshot-host.py`（24/24 套件 PASS）、6 项 `check-audio-*.py`（`audio_lifecycle`: **26,635 checks**、`audio_mic`: **59,547 checks**、`audio_hal`/`audio_enhancement`/`audio_command`/`audio_client`/`audio_stream` 全 PASS）、`check-gpu-dcvs-policy-host.py`、`check-thermal-policy-host.py`、`check-touch-diag-export-host.py` 全 PASS。
- **实机调试与三轮快速定位闭环（经用户同意每次 `fastboot boot`，`product=sheng`、`current-slot=a`、`slot-retry-count:a=6`）**：
  1. **`cd88cd` 首启回 fastboot 根因与 `cd88cd2` 修复（`ShengUfs @ 7d232fc1b2`）**：`SmmuTakeover.h` 将 UFS 流 `0x60` 置于 SMMU bypass（`CB_SCTLR=0`），`probeUfsCoherence()` 在未证明相干前直接跳过 `slot.ucd` 维护导致非相干 bypass 超时中毒（`gHost.poisoned=true`）。改为始终维护 `<=192 B` `slot.ucd`、仅门控 `dataBytes` 后，`cd88cd2` **38 s 一次启动成功**，实证裸 bypass 下 `coh=0/-1` 且 `poison=0/0/0`。
  2. **`cd88cd2` 定位 `disp-standby=2` 回落 `mode=1` 与 `cd88cd3` 修复（`UniXNU-sheng @ 037cbb3f85` + `06275d0bde`）**：12 GiB 机型连续托管窗口始于 `0x8c0000000`（>4 GiB），`inTaskWithPhysicalMask(..., 0xfffff000)` 返回 `err=-5 dma=0x0`。在 `board.toml` 紧邻音频低端页预留 **`0xd0010000:0x1000`**（已被 `dpuEnable()` `l1[3]=0xc0000000` 恒等映射进 MDSS SMMU，bypass 亦直接可达）并 WC 映射，`cd88cd3`（`kernel.macho` `73e84730…`）一次打通 Stages 1C/1D。
  3. **`cd88cd4`→`cd88cd5` SM8550 Stage-1 WB-IS 真相干 UFS 闭环（`ShengUfs @ 263b84afda` + `ce40aa2a5c`）**：参考 Linux `arm-smmu` 与本机 `dpuEnable()`（`i564`：`apps_smmu` 在 `T0SZ=28/32` 下仍可从 Level 0 起步，`cd88cd4` 将 `l1[0]` 写成 1 GiB Block 触发 L0 fault 致 `t=33s` 回 fastboot），`cd88cd5` 改用自指 **`l1[0] = tblPa | 3`**（L0/L1 双兼容）+ `l1[2..63]`（`2..64 GiB` 1 GiB WB-IS 超级页，`MAIR0=0xff / SH=IS`）并保持 `CBAR=0x10000` 不变（同 Wi-Fi WB-IS），`ShengUfs` 4/4 ASan/UBSan 主机测试全过，`kernel.macho` SHA-256 **`a8e4d7d97349463dbf16834ac5aa6e234c809036c681c890c4c9e7143f93833f`**（`__TEXT` 余量 **`+15,873 B`**、`check-kernel-archive-flags.py` OK、个人 Data UUID `9862D68A…` 保留）。
- **最新旗舰镜像清单（均通过 `bootimg-contents.py` 与 trustcache 核验：`NativeAdrenoMetal @ 7c88cac` `41a0e34b…` + PR #182 `ShengAudio.driver` `9781e37c…`）**：
  1. **全栈满血已验证镜像（新 UEFI `10.46 GiB` `b5c0af3e…` + 默认 `disp-standby=3` + Stage-1 WB-IS 真相干 UFS `coh=1/1`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cd5-disp3-reclaim-12g.img`（`210,919,424` B，SHA-256 **`9bf6c7a7a2eca9098e2322db824b6a9581a7bb072cdbb22c785a6b699c4e5797`**；**已实机验证**）。
  2. **保守 UEFI 对照镜像（旧 `10.32 GiB` UEFI `472370e2…` + `disp-standby=3` + Stage-1 WB-IS UFS）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cd5-disp3-12g.img`（`210,915,328` B，SHA-256 `123812af08ac465ab3e4a3acd6471dcc30b0d8b3c33bcc2232a78b53ee013506`；Not run on hardware）。
  3. **安全兜底基线（标准 `awdl-on.args`，`disp-standby=0`，`10.32 GiB` UEFI `472370e2…`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cd5-12g.img`（`210,915,328` B，SHA-256 `a52162ef2fb6235df18e90572eb10af2fd47d1d8592cce1c212371168d165462`；Not run on hardware）。
  4. **此前单独验证的 `cd88cd3` 镜像**：`boot-v4-payload.bigwin-cd88cd3-disp2-12g.img`（`5cba32b4…`，实测 Stage 1C/1D、`platform-sleep`、2077）与 `boot-v4-payload.bigwin-cd88cd3-disp2-reclaim-12g.img`（`c8bd01b6…`，单变量实测 UEFI `+149.11 MiB`）。
- **全部实机验证结果汇总（`cd88cd2` / `cd88cd3` / `cd88cd5`，拔线纯电池零 fork 实测）**：
  1. **Build 2 Stage 1C（`disp-standby=2`）**：60 s 零 fork 纯电池息屏 **`1.769 W`（`-457 mA @ 3871 mV`）**，较 `cd88cc`（`2.511 W`）降 **`-0.742 W (-29.6%)`**；5 颗 P 核 60 s **`+0` 唤醒（`0.000 Hz`）**、GPU GX `100.0%` 断电、`INTF_1/2 en=0`、`DSI0 ctrl=0x1f0`。
  2. **Build 2 Stage 1D（`disp-standby=3`，10/10 活跃 `DISP_CC` CBCR 全门控 `CLK_OFF=1`）**：120 s 零 fork 双新鲜电量计周期实测 **`1.748 W` min / `1.754 W` avg（`-452 / -455 mA @ 3867–3868 mV`）**，较 `cd88cc` 降 **`-0.763 W (-30.4%)`**；SoC 降温至 **`cpuss 36.0 °C` / `cpu3-6 36.4 °C` / `gpu 38.4 °C`**；累计 6 轮息屏/亮屏 **`[disp pm] slp=6 wk=6 dcs=24/0 intf_f=0/0 clk=30/30/0 to=0 err=0 wk_ms=144`**、`34,473` 翻页 `latch>50ms=0`、TDDI 触控底噪 `min=-8 / max=8` `fresh=1`，目视零异常。
  3. **Track 2A 真系统休眠（`platform-sleep` + Stage 1D 联合待机，`sheng_sleep_power_test.sh`）**：**10.57 分钟（`634 s`）**纯电池深度休眠实测 **`P_sleep = 1.137 W`**（双电量计 `4195.0 → 4143.0 mAh`，`Δ=52.0 mAh @ 3851 mV`，较 `cd88cc` `2.511 W` 直降 **`-54.7%`**，折合 35.6 Wh 电池待机 **`~31 小时`**）；唤醒 `+sleeps=1 (+pwr=1 +woke=1)`、`WindowServer PID 177 → 177` 存活、`clk=30/30/0`、`touch fresh=1`、Wi-Fi/SSH 第 1 次重连。
  4. **新 UEFI PR #11 + DarwinBoot PR #9 内存再回收**：单变量验证（`cd88cd3-disp2-reclaim-12g`）与合测（`cd88cd5-disp3-reclaim-12g`）均一次启动成功，**`hw.memsize = 11,232,112,640 B`（`10.4607 GiB`）**，较原 `10.32 GiB` UEFI（`11,075,760,128 B`）净增 **`+149.11 MiB`（`+156,352,512 B`）**可用物理内存，`swap = 0.00M`。
  5. **SM8550 Stage-1 36-bit 1 GiB WB-IS 真相干 UFS（`cd88cd5-disp3-reclaim-12g`）**：43 s 启动即达 **`[ufs] coh=1/1`**（`poison=0/0/0`，`76,361` direct 命令、`624 MiB` 校验 I/O、`vb=160,004` 块零校验错误）；64 MiB UFS 读从 `164.6 MB/s` 暴涨至 **`318.5 MB/s`（`+93.5%`）**，64 MiB RamBlock Data 卷写从 `410.7 MB/s` 暴涨至 **`765.6 MB/s`（`+86.4%`）**；128 MiB 重复读 SHA-256 逐字节一致（`PASS`）+ 32 MiB 随机写→`sync`→复制 SHA-256 逐字节一致（`301.9 MB/s`，`PASS`）。
  6. **PR #182 低延迟音频 + Cyberpunk 2077 基准**：CoreAudio 总 RT 延迟 **`17.67 ms`**（`out_lat 1.00 ms + safety 6.00 ms + buf 10.67 ms`，`afplay` 正常，空闲 `coreaudiod = 0.0% CPU`，2077 满载 `1.8% CPU`）；Cyberpunk 2077（`cd88cd3-disp3-cp2077-1`，纯电池 `48%`、`1024×768`）实测 **`18.94 Avg FPS`**（Max `28.94`，P50 `50.48 ms`，`1,270` 帧 / `67.06 s`，`11.61 W` → `1.63 FPS/W`，`gpu 88.0 °C`，`therm_cap=0`，`peak_mib=3192`，零 GPU fault）。
- **下一步（按需）**：可在当前满血 **`cd88cd5-disp3-reclaim-12g`** 上按需复跑一次 Cyberpunk 2077（叠加 `+149 MiB` 内存 + `318.5 MB/s` 相干 UFS 资产流式加载），以及视用户意愿配置 `pmset -b sleep <N>`（Track 2B/2C 自动休眠策略）与将通用改进拆分提上游 PR（同步 `LLM-Docs`）。

### 0-cd88cc. Build 1 (`cd88cc`) 实机验证通关——Stage 1B 实机寄存器快照完整落袋 + Stage 1A `BL_EN` 零错门控 + Track 3 `PSCI mode=4` 唤醒率直降 2,100×（`116.7 → 0.055 Hz`）与 `2.511 W` 息屏新纪录 + 亮屏 L3 首次实机降至 `307 MHz`（2026-12-11）

- **设计方案**：[`docs/superpowers/plans/2026-12-10-sheng-standby-display-sleep-corepark-plan.md`](docs/superpowers/plans/2026-12-10-sheng-standby-display-sleep-corepark-plan.md)（按推荐两阶段发版推进：本轮落地 **Build 1 `cd88cc`**，实机采集 Stage 1B 寄存器快照与 Track 3 / Track 2A 数据后再推进 **Build 2 `cd88cd`** 主动 `disp-standby=2|3` 与 `ShengSleep` 接入；默认 `cpufreq-panel-off-park=1` [`0x07`]，保留运行期 RW sysctl `kern.unixnu_panel_off_park=0|1|2` 供同会话四路 A/B）。
- **查重与硬件核验关键修正**：
  - 沿用设计阶段查重结论（`UniXNU/*`、`CrossDarwin/*`、`rponeawa/*` 查过，没有现成实现）。
  - 对照固定基线 `ianchb/sm8550-mainline @ 42f3b40c` 核实 `sm8550_dsi_cfg.io_offset = DSI_6G_REG_SHIFT = 4`（`dsi_cfg.c` / `dsi_host.c:2058`）：物理 `DSI0/1 + 0x000` 为 `6G_HW_VERSION`，`dsi.xml` 中其余控制寄存器均在物理偏移 `+4` 处；同时核实 `dsi_cmd_dma_add()` 4 字节 LE 短包格式与 `dispcc-sm8550.c` 全部 14 项 CBCR/`MDSS_GDSC` 偏移，及 `ShengDpuObservation.c` `INTF_TIMING_ENGINE_EN = +0x000`。
- **本轮干净提交（均未 push，零 AI 署名，未触碰 9 份本机根卷策略文件）**：
  1. **`ArmCpu @ f540120` / `UniXNU @ b5c1e25e`**（Track 3）：
     - `ArmCpuPsciIdle.h` 新增 `ARMCPU_PSCI_MODE_PARKED = 4` 与 `armcpu_psci_should_enter_ex(..., parked_mask)`（仅允许 `panel_off=1` 且在 `parked_mask` 内的从核进入 `0x40000004`；旧 8 参封装默认 `parked_mask=0` 绝不误入）。
     - `ArmCpu.cpp` 导出 `armcpu_psci_set_parked_mask()` 与 `armcpu_spi_park_to_boot(int park)`（持 `spiRegistrationLock()` 将已注册外设 SPI 迁至 `gBootAffinity` 并同步更新 `armcpu_spi_target_mask`，与 `restoreSpisAfterSleep()` 及延迟注册 `spiAttachUnlocked()` 经 `gSpiParkedToBoot` 协调；全 GIC MMIO 走单指令 `write64()`/`read32()`）；`[cpu psci]` 增导出 `park=0x%x`。
  2. **`UniXNU-sheng @ a1d8bde`**（Track 3）：
     - `CpuFreqSnapshot.h` / `CpuFreqProbe.cpp` 新增 `sheng_cpufreq_panel_off_rec_mask()`（`1.0 s` 防抖、亮屏 `0 ms` 瞬时恢复；默认 `cpufreq-panel-off-park=1` 停放 P 核 `0x07`，支持 `2` 仅留 CPU 0 `0x01` 与 `0` 回退）及运行期控制 `sheng_cpufreq_panel_off_park_control()`；严格执行停放顺序 `armcpu_spi_park_to_boot(1) → recommended_cores → armcpu_psci_set_parked_mask`、宽化/恢复顺序 `armcpu_psci_set_parked_mask → recommended_cores → armcpu_spi_park_to_boot(0)`（`quiesceForSleep()` 跳过 SPI 解停，并原子跟踪 `gAppliedPsciParkedMask` 保持幂等）；`kern.unixnu_cpufreq` 增导出 `panel_park=%u`。
     - 新增 2 窗口 SPI 毛刺过滤 `sheng_cpufreq_l3_idle_step()`（容忍单窗口 `300 <= maxBusyPm < 500 && sumBusyPm < 600` 而不清零 `quiet_ns` 或顶满 `1804.8 MHz`，连续 2 窗口、`max >= 500` 或 `sum >= 600` 立刻跳回顶频）。
  3. **`UniXNU-sheng @ 9bd6599`**（Track 1 Stage 1A + Stage 1B + 诊断导出）：
     - Stage 1A（`AppleARMBacklight.cpp`）：启动读取 KTZ8866A/B 初始 `BL_EN (0x08)`（`StepReadBlEn`），亮度归零后清除 bit 6、亮起前先置位 bit 6（`backlight-bl-en=1` 默认，可 `=0` 回退），严格保留 bits 4:0 LED 通道掩码且**绝不碰 `0x09` `LCD_BIAS_CFG1`**；导出 `native_backlight_bl_en[6]`（`[backlight bl_en]`）。
     - Stage 1B（`ShengDisplayStandby.h/.cpp` + `LegacyDisplayProbe.cpp` + `build-gop-legacy-display-27.py`）：纯 C 封包/CBCR 顺序/FSM/审计格式化器，运行期仅在 `disp-standby >= 1` 时堆分配 `StandbyState`（省 `492 B` `__DATA.__bss`，`disp-standby=0` 零映射零开销），先校 `MDSS_GDSC` 与 `AHB` 就绪后再只读采样 `DISP_CC`/`MDP INTF_1+2`/`DSI0+1`（零硬件写入）；`BootDiagExport.c` 暴露 root-only RW `kern.unixnu_panel_off_park` 并在 `kern.unixnu_disp_diag` 增导出 `[backlight bl_en]` 与 `[disp standby]`/`[disp intf]`/`[disp dsi0]`/`[disp dsi1]`。
  4. **工作区工具（`937ee34`）**：新增 Track 2A `scripts/nm-perf/sheng_sleep_power_test.sh`（`start`/`finish`/`watch`/`parse`，双电量计真平均休眠瓦数 `P_sleep` + `[sleep]` 增量 + `WindowServer` PID 连续性检查）并更新 `scripts/nm-perf/sheng_power_probe.sh`（兼容解析 `park=`/`rec=`/`spi=`/`[backlight bl_en]`/`[disp standby]`）。
- **主机测试全绿（最后一次代码修改后完整重跑）**：
  - `ArmCpu`：`check-psci-idle-host.py`（C11/C++17 各 **82 checks PASS**）、`check-sleep-host.py`（**1038 checks PASS**）、`check-mmio-access.py` **PASS**。
  - `UniXNU-sheng`：`check-cpufreq-snapshot-host.py`（**23/23 套件 PASS**，含 `bright-idle-l3: 94 checks` 与新 `panel-off-park: 42 checks`）、`check-backlight-curve-host.py`（`393,628 / 129,809 / 129,809` PASS）、`check-display-standby-host.py`（C11/C++17 各 **169 checks PASS** + 源码契约 PASS）、`check-power-policy-host.py`（`8440 + 44` PASS）、`check-sheng-sleep-host.py`（`467 + 6` PASS）。
  - 工作区脚本：`zsh -n` 及离线解析回归（`P_sleep = 1.280 W` 与 `sheng_power_probe.sh` 模拟样本）全 PASS。
- **内核与镜像离线核验**：
  - `kernel.macho`（`143,900,672` B，SHA-256 `272e1544c3c2c57013db0b03b0ce8da54c728ae8640c2bbc7f7a874c70ab0edb`）：`check-kernel-archive-flags.py` OK，`__TEXT 0x1dc000` / `__DATA_CONST 0x18c000` / `__DATA 0x284000`（`__bss` 余量 `344 B`），7 个新符号与 `unixnu_panel_off_park` 全部入核，个人 Data UUID `9862D68A-DD4D-4E4D-B046-8CDF1A344830` 完整保留；基于 `10.32 GiB` UEFI `472370e2…`、`NativeAdrenoMetal @ 7c88cac`（`cdhash=41a0e34b…` trustcache OK）。
  - 1. **安全基线（标准 `awdl-on.args`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cc-12g.img`（`210,915,328` B，SHA-256 `840af1a4626cbefb2849a999659e6f691b551302715629e0adf143f820040b5d`；Not run on hardware）。
  - 2. **Build 1 实验镜像（`awdl=1 gpu-dcvs-span=1 gpu-ifpc=1 armcpu-psci-idle=4 disp-standby=1 diag=1`，args `958 B < 1000 B`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cc-park-disp1-12g.img`（`210,915,328` B，SHA-256 `7d1198362fbf3edfe5ac8439f6bc2ca9bab5efed8b3435c93c7735afcd1dbce8`；**已实机验证**）。
- **实机验证结果（2026-12-11，经用户同意 `fastboot boot`，`product=sheng`、`current-slot=a`、`slot-retry-count:a=6`，26 s SSH 就绪；解锁后拔线纯电池实测）**：
  1. **Step 1 — Track 1 Stage 1A（KTZ8866A/B `BL_EN` bit 6）与 Stage 1B（实机显示寄存器只读快照，存档 `UniXNU/out/bench/cd88cc-step1-audit.txt`）**：
     - `[backlight bl_en] gate=1 a=0x7f b=0x7f`（两颗芯片实读 `0x7f` = `0x40 BL_EN | 0x3f` 6 路 LED 通道，只切 bit 6 的掩码保护验证正确）；3 轮息屏/亮屏循环 `off=7 on=7 mask=0x0 ↔ 0x3` 全程零错无闪烁。
     - `DISP_CC (0xaf00000)`：`gdsc=0xf822f800`（`PWR_ON=1`）、`ahb=0x1`、`rscc=0x1`、`mdp=0x1`、**`lut=0x0`（未启用，Build 2 无需门控 `mdp_lut`）**、`vs=0x1`、`pclk=1/1`、`byte=1/1`、`bintf=1/1`、`esc=1/1`。
     - `MDP (0xae01000)`：`mdp_ver=0x90000000`，`INTF_1/2` `en=0x1`（`+0x000` 实锤）、`st=0x1`、`fc` 双接口精确帧同步 120 Hz、`hs=0x2f00002`、`vp=1652896`。
     - `DSI0/1 (0xae94000 / 0xae96000)`：**`ver=0x20070000`（实锤 `+4` `DSI_6G_REG_SHIFT`！）**、**`ctrl=0x1f7`（`CMD_MODE_EN` bit 2 与 `VID_MODE_EN` 已并启）**、`vid0=0x2009130`（`BLLP_POWER_STOP | EOF_BLLP_POWER_STOP | DATABUS_WIDEN`）、`dma=0x14000000`（`FROM_FRAME_BUFFER | LOW_POWER`）、BLLP 间隙实测 `lane_st=0x1f1f`（全部数据+时钟通道进入 LP-11 STOPSTATE）、`lane_ctl=0x1000000`（非连续时钟）、`clk_ctl=0x23f`、`clk_st=0x8067c3`（PLL 锁定）。
  2. **Step 2 — Track 3 `panel_off=1` 核/SPI 停放 + parked-only `PSCI 0x40000004 (mode=4)` 与同会话 A/B**：
     - 息屏 `1.0 s` 后准确切入 `rec_mask=0x7`、`spi_mask=0x1`（13 条外设 SPI 全迁 CPU 0）、`park=0xf8`（CPU 3–7 全停放进 `0x40000004`）、`gx_off=100.0%`（`261/261` tick）、`BL_EN mask=0x0`。
     - **唤醒率直降 2,100×，彻底消除 `cd88cb` `+0.41 W` 抖动惩罚**：60 s `sheng_power_probe` Arm A（`park=1, psci=4`）期间 **`+att=0 +pd=0`（0.00 Hz！）**，90 s 零 fork 采样期间 5 颗 P 核合计仅 **`+5` 次唤醒（`0.055 Hz`，对比 `cd88cb` `mode=1` 的 `116.7 Hz` 降 2,100 倍！）**，`err=0`、`gicr=0`。
     - **零 fork 90 s 息屏实测再创全历史最低纪录**：**`2.511 W`（`-624 mA @ 4024 mV`，`bat 32.0 °C`，`d0=307 MHz`、`L3=307 MHz`、`mem_tier=0`、`gpu 41.6 °C`、`cpu3-6 39.6 °C`）**——较 `cd88cb` `mode=1`（`2.926 W / -742 mA`）直降 **`-118 mA / -0.42 W`**，并超越 `cd88cb` `mode=0` 旧纪录（`2.521 W / -639 mA @ 3945 mV`，低 `-15 mA`）；同会话 `park=1, psci=0` 对照为 `-647 mA @ 4030 mV`（`2.607 W`）。
     - **3 轮亮屏唤醒零延迟恢复**：`rec_mask=0xff`、`spi_mask=0x78`、`park=0x0`、`BL_EN mask=0x3`、`latch>50ms=0`、`att=25 pd=25 err=0 gicr=0`。
     - **决定性物理结论**：在 GPU GX 100% 断电 + 5 颗 P 核 `0.055 Hz` 深度断电 + KTZ8866 `BL_EN=0` + AWDL 暂停 + L3/DDR/E 核全归底后，剩余 `2.511 W` 的绝对大头就是 `[disp intf]`/`[disp dsi0/1]` 仍在 120 Hz 全速扫屏的 3K 显示管线（预计占 `~1.0–1.5 W`）。
  3. **Step 3 — 亮屏桌面零 fork L3 SPI 毛刺过滤验证**：
     - 解锁桌面 30 s 零 fork `ctypes` 采样首次打破 `1804.8 MHz` 钉死状态：**`L3 hist: [(307 MHz, 11), (729 MHz, 4), (1804 MHz, 15)]`**（50% 采样回落 `307 / 729 MHz`，其中 `729 MHz` 正是单窗口 SPI 毛刺防抖档位），亮屏底噪 `min 5.066 W`、`gx=0x3`。
- **下一步**：可选先跑 Step 4（Track 2A `sheng_sleep_power_test.sh` 测当前 `platform-sleep` 含 120 Hz 扫屏基线耗电），并基于 Step 1 实机寄存器快照正式实施 **Build 2（`cd88cd`）**：Track 1 Stage 1C/1D（`disp-standby=2|3` Dual-DSI LP DCS `0x28`→`0x10` + `INTF_1/2` & `DSI0/1` 暂停 + `DISP_CC` CBCR 门控，跳过未启用的 `mdp_lut`）并接入 `ShengSleep.cpp`。

### 0-cd88cb. Wave E1-3 SM8550 `PSCI CPU_SUSPEND (0x40000004)` 首次全 7 从核实机打通（`16,380` 次核断电零报错！）+ 同会话同压 A/B 实测揭晓真相与 `2.521 W` 息屏新纪录（2026-12-10 20:47）

- **问题根因（`cd88ca` 镜像 3 首启实机定位）**：经用户同意 RAM 启动 `cd88ca-ifpc-l3-psci-12g.img`（`product=sheng`、`current-slot=a`、`slot-retry-count:a=6`）后，SSH 读出 `[cpu psci] mode=1 ready=1 probe_rc=2147483647 att=0 pd=0` 且 `[cpu3]` 计数完全冻结——确认 `cd88ca` 在 `psciIdleEnter` 里附带的一次性 `PSCI_CPU_SUSPEND(0x00000001, entry=0, 0)` retention 探测在 SM8550 EL3 上从未返回（SM8550 DT 无 retention 态，`entry=0` 将被调核卡死），而 `spi_mask=0x78` 将键盘/外设中断路由到 `cpu3`，引发键盘失效与桌面卡死；真正的 `0x40000004` 核断电（`att=0`）尚未执行。
- **修复与主机测试（均已干净提交，零 AI 署名）**：
  - `ArmCpu @ 29ea0ba` / `UniXNU @ b06b7368`：彻底删除 `0x00000001` 探测、仅对 SM8550 DT 实有态 `0x40000004` 且 `gPsciResetEntry != 0` 发起调用；新增 **`mode=3`（单核金丝雀）**——仅在 `panel_off=1` 时允许无任何外设 SPI 路由的 `cpu2`（A510，`d=0`）进入 `0x40000004`，确认 `pd_cpu=0/0/N/...` 正常暖复位后再经 `sysctl -w kern.unixnu_psci_idle=1` 放开 CPU 1–7；`[cpu psci]` 导出真实物理入口 `entry=0x…`；工作区 `sheng_power_probe.sh`（`6114a93`）同步兼容解析。
  - **主机测试**：`check-psci-idle-host.py`（C11/C++17 各 **50 checks PASS**）、`check-sleep-host.py`（**1038 checks PASS**）、`check-mmio-access.py` PASS。
- **内核与镜像**：
  - `kernel.macho` SHA-256 `eefb8b4fb0ae727a79ae83f13c38ef66f7427b2d2efaa1fd7e82568c4d87434b`（`check-kernel-archive-flags.py` OK）；
  - 安全基线 `UniXNU/out/flash/boot-v4-payload.bigwin-cd88cb-12g.img`（`210,915,328` B，SHA-256 `84a695589363c90f9a88b3341d396b618ab2f2aa58b0acae3d32ad873da66d05`；Not run on hardware）；
  - **单核金丝雀实验镜像（`awdl=1 gpu-dcvs-span=1 gpu-ifpc=1 armcpu-psci-idle=3 diag=1`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88cb-ifpc-l3-psci-canary-12g.img`（`210,915,328` B，SHA-256 `bfc7f35dcc4f51fe98315d686357cb8a1b207087ba693350d592d64c2100c53e`；**已实机验证**）。
- **实机验证结果（2026-12-10，经用户同意 `fastboot boot`，`product=sheng`、`current-slot=a`、`slot-retry-count:a=6`；8 核与键鼠全正常）**：
  1. **首次打通 SM8550 XNU `PSCI CPU_SUSPEND (0x40000004)` 核级断电与暖复位全链路**：
     - 首启验证：`[cpu psci] mode=3 ready=1 entry=0x8c4b94000 att=0 pd=0 err=0`；期间按电源键确认整机 **`platform-sleep` 正常进睡并秒醒**（`[sleep] sleeps=1 pwr=1 will=1 woke=1`）。
     - `pmset displaysleepnow` 进入 `panel_off=1` 后，**`cpu2` 单核金丝雀 12 s 零故障通关**：`att=153 pd=152 inl=0 err=0 mig=3 gicr=0 | pd_cpu=0/0/152/0/0/0/0/0`，`cpu2` 深睡驻留达 `11,213 / 12,000 ms`（`93.4%`，平均 `73.8 ms/次`），零定时器丢失。
     - 热切 **`sysctl -w kern.unixnu_psci_idle=1` 放开全部 7 颗从核（2× A510 + 4× A715/A710 + 1× Cortex-X3）**：累计 **`16,380` 次真实核级断电与暖复位**（`pd_cpu=0/1384/1394/4529/4053/1577/1583/1860`，含承载外设 SPI 的 `cpu3..cpu6` 与超大核 `cpu7`），`mig=7290`、`err=0`、`last=0`、`gicr=0`、0 fault / 0 hang！
  2. **同会话同电压（`3943–3945 mV`，无 Steam，`panel_off=1`，`gx_off=100.0%`）严格 A/B 实测揭晓关键硬件物理真相**：
     - **A 组 `mode=1`（无节流 7 核 `0x40000004`，`power-cd88cb-psci-off`，90 s）**：`+pd=10,503`（`116.7 次/秒`，`cpu3/4` 达 `40–44 Hz`），稳态 **`2.926–2.973 W`（`-742 ~ -754 mA`）**，`cpu3-6 40.8–42.0 °C`，`cpu3` 忙度被拉高至 `316–725 pm`（`d1` 偶发抬到 `1286 MHz`）。
     - **B 组 `mode=0`（同一会话热切普通 WFI，`power-cd88cb-psci-off-ctl0`，90 s）**：切换后 15 s 电流直接骤降 **`-103 mA (-0.41 W)`**，稳态 **`2.521 W`（`-639 mA @ 3945 mV`，再创 `panel_off=1` 全历史最低功耗纪录！均耗 `2.587 W`）**，`cpu3-6` 降至 **`38.0 °C`（`-2.8 °C`）**、`cpuss 37.6 °C`、`gpu 40.0 °C`、`cpu_busy_pm` 回落至 `2–4%`。
     - **定量根因**：当 8 核都在调度器活跃掩码内（`rec_mask=0xff`）时，XNU 跨核调度与 `SIGPxcall` 同步每 ~20 ms 唤醒从核（`117 次/秒` 核断电），TSMC N4 上 7 核低温低压 WFI 静态漏电仅 `~50–120 mW`，但高频 `0x40000004` 的 L1/L2 全清重填 + EL3 暖复位 + 发起核 `SIGPxcall` 自旋等待消耗了 `~+410 mW`，反而倒挂 `+0.41 W`。
- **下一步节能方向（按实际瓦数贡献排序）**：
  1. **若要真正榨干 `PSCI 0x40000004` 省电红利**：在 `panel_off=1` 时配合 `sched_perfcontrol_update_recommended_cores(0x01)`（仅留 CPU0 在调度器活跃集合，把 CPU 1–7 长期停放进 `0x40000004`、唤醒频次从 `117 Hz` 压到 `< 1 Hz`），消除 `SIGPxcall` 自旋与 L2 抖动；
  2. **砍掉剩余 `2.52 W` 里真正的大头（预计 `~1.0–1.8 W`）**：① **Wave E2 显示管线真正下电/低刷**（当前 `panel_off=1` 只关背光，3K 120 Hz DPU + 8-lane DSI PHY + 面板 TCON 仍在全速扫屏，约占 `1.0–1.5 W`）；② **整机自动进入已验证可用的 `platform-sleep`（`sleeps=1 pwr=1 woke=1`）**（治理 `pmset sleep=0` 与 `UURemote` 禁睡锁，并实测 `platform-sleep` 待机小时掉电率）；③ 顺手放宽亮屏 L3 静置防抖门槛（避开 `cpu3` 单窗口 `302 pm` 中断毛刺）。

### 0-cd88ca. 负载自适应 GPU IFPC Keepalive + 亮屏静置 L3 降频 + Wave E1-3 `ArmCpu` Opt-In `PSCI CPU_SUSPEND`——镜像 2 实机验证通关（`19.22 Avg FPS`、`P50 48.77 ms` 全历史最低、`1.68 FPS/W` 全历史最高、亮屏静置 GX 100% 断电！）（2026-12-10 20:33）

- **查重与 XNU 源码审计（开始编码前）**：
  - 逐行核对 `UniXNU-sheng`、`UniXNU/drivers/ArmCpu` 及 `xnu-work/osfmk/arm64/{start.s,cpu.c,cswitch.s}`、`osfmk/arm/{arm_init.c,rtclock.c,arm_timer.c,caches.c}`、`osfmk/kern/timer_call.c`、`sheng.preprocessed.dts`（`idle-states` 仅定义 `0x40000004` 核级断电 `min-residency-us = 6700..8136 µs` + `local-timer-stop`，无 retention 态；`cd88bz` 实机已实锤 `psci version=10001 suspend=3 mode=0`）。
  - 源码审计定位并规避了 `PSCI CPU_SUSPEND (0x40000004)` 暖复位路径的 3 个关键坑：① `__ARM_COHERENT_IO__` 下 `clean_dcache()` 为空操作，必须在 `cpu_machine_idle_init()` 显式对 `cpu_data_ptr`、`CpuDataEntries`、`cpu_ttep` 执行 `dc cvac` 刷到 PoC DRAM，避免 MMU 关闭态读到过期 `cpu_reset_handler`；② `arm_init_idle_cpu()` 打开 `CNTV_CTL_EL0=1` 前后需在 `cpu_idle_exit(TRUE)` 调用 `ClearIdlePop(FALSE)` 清除断电复位后的 `CNTV_CVAL=0` 假触发；③ 暖复位后 GICv3 `ICC_*` 寄存器清零，需在 `arm64_platform_idle_resume_hook` 恢复 5 个 `ICC_*` 系统寄存器并按需重醒 `GICR_WAKER`/`ISENABLER0`。
- **本轮提交与主机测试（均已干净提交，零 AI 署名；Not run on hardware）**：
  1. **负载自适应 GPU IFPC Keepalive（`UniXNU-sheng @ 30e2ec4` + `acd2575`）**：
     - `GpuIfpc.h` 新增纯策略 `sheng_gpu_ifpc_should_pause()`；`GpuPowerProbe.cpp` 在 `gpuDcvsThread` 按负载动态控 `GMU_OOB_GPU_SET`（由 `gIfpcLock` + `gIfpcRecovering` 保护，受 `gpu-ifpc-load-keepalive=1` 控制，可 `=0` 回退）：活跃 3D（`activeGpuRender || cur >= 5 || busy >= 25%`）立刻持 OOB 并清 `gIfpcActive=0`（零 300 µs IFPC 抖动、零 fenced write 开销），回到桌面底频静置 `>= 200 ms` 或 `panel_off=1` 立即清 `KEEPALIVE`/fence、置 `gIfpcActive=1` 经 20 µs 宽限窗口后释放 OOB 恢复 100% GX 断电；`BootDiagExport.c` 扩展 `native_gpu_ifpc[12]` 导出 `pauses=`/`resumes=`。
     - **主机测试**：`gpu_ifpc_host`（ASan/UBSan `-Werror`）**`216 checks PASS`**、`check-gpu-power-host.py` PASS、`check-gpu-dcvs-policy-host.py` PASS。
  2. **亮屏静置 L3 降频（`UniXNU-sheng @ afc717e`）**：
     - `CpuFreqSnapshot.h` 新增 `sheng_cpufreq_l3_target_index_ex()`，`CpuFreqProbe.cpp` 在 `PM_AUTO` 且亮屏连续静置 `>= 200 ms`（`!boost && !framing && !hasGpuRender && gpuBusyPm < 50 && maxBusyPm < 300`）时将 L3 从 `1804.8 MHz` 降到 `307.2 MHz`（`15–29%` 轻载取中间档），任何 HID 触摸/键盘、帧渲染或游戏负载在首个窗口瞬间恢复 `1804.8 MHz`（受 `cpufreq-idle-l3-save=1` 控制，可 `=0` 回退，`PM_HIGH_POWER` 保持满频）。
     - **主机测试**：`check-cpufreq-snapshot-host.py` **22 套件全 PASS**（含新增 `bright-idle-l3: 51 checks`）。
  3. **Wave E1-3 Opt-In `ArmCpu` `PSCI CPU_SUSPEND`（`ArmCpu @ aeec37d..b582ffb` / `UniXNU @ 1cb5ca0e` / `UniXNU-sheng @ e8c2f2a`）**：
     - XNU 补丁 `UniXNU-sheng/patches/xnu-12377/sheng-psci-idle.patch` 在 `osfmk/arm64/cpu.c` 暴露 `arm64_platform_idle_enter_hook` / `arm64_platform_idle_resume_hook`，通过 XNU 已有 `timer_queue_migrate()` 按需将从核可迁移定时器迁往 CPU0（确保仅在零本地定时器时才进入 `0x40000004`，绝不丢定时器），在 `cpu_idle_exit(TRUE)` 调 `ClearIdlePop(FALSE)` + resume hook，并在 `cpu_machine_idle_init()` 做 PoC `dc cvac`。
     - `ArmCpuPsciIdle.h` + `ArmCpu.cpp` 实现 opt-in `armcpu-psci-idle=0|1|2`（默认 `0` 零改动；`1`=仅 `panel_off=1` 从核 CPU 1–7 进 `0x40000004`；`2`=追加亮屏自适应 `>= 8 ms` 连续 2 次静置且非游戏时进 `0x40000004`；连续 16 次固件报错自动 disarm；首次从核空载一次性探测 `0x00000001` retention 返回码）；`gPsciCore[8]` 仅在启用时 `IOMallocData` 128 B 对齐堆分配（零 `__DATA.__bss` 占用）；导出 `[cpu psci]` 行与实时切换 sysctl `kern.unixnu_psci_idle`（仅启动时开启 `armcpu-psci-idle` 才放行，否则 `ENOTSUP`）。
     - **主机测试**：`check-psci-idle-host.py`（C11 & C++17 ASan/UBSan `-Werror` 各 **`45 checks PASS`**）、`check-sleep-host.py`（**`1038 checks PASS`**）、`check-mmio-access.py` PASS。
  4. **工作区工具（`306a516`）**：`scripts/nm-perf/sheng_power_probe.sh` 改为单持久 SSH 会话采样（消除每次新建 SSH 握手在 9 ms 窗口把 `d1` 顶到 `2707 MHz` 的观测失真）并汇总 `[cpu psci]` 与 `pauses`/`resumes`。
- **内核编译与离线核验**：
  - `kernel.macho` SHA-256 `edfabef0f61557f12ac115c37d7a46ab0faa6c21b358067fc3418daf17f2f8c9`（`__TEXT 0x1dc000`、`__DATA 0x284000`，`check-kernel-archive-flags.py` OK，5 个新符号全部入核，个人 Data UUID `9862D68A…` 完整保留）。
  - 3 份 RAM 启动镜像（均基于 `10.32 GiB` UEFI `boot-bigwin-m60-12g-v2.img` `472370e2…`、`NativeAdrenoMetal @ 7c88cac` `cdhash=41a0e34b…` trustcache OK；**均 Not run on hardware**）：
    1. **主安全基线（标准 `awdl-on.args`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88ca-12g.img`（`210,915,328` B，SHA-256 `380aa62fefa8891b527b0648f45f47fcfb62b09ee651fef2bd144e3bb4092c86`）。
    2. **零损帧 IFPC + 亮屏 L3 降频日常候选（`awdl=1 gpu-dcvs-span=1 gpu-ifpc=1 diag=1`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88ca-ifpc-l3-12g.img`（`210,915,328` B，SHA-256 `a85726ddf2f836a42e6b23455bef95332b58d9f96dae8150210fc5ef20e1dc6e`）。
    3. **Wave E1-3 全量实验（`awdl=1 gpu-dcvs-span=1 gpu-ifpc=1 armcpu-psci-idle=1 diag=1`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88ca-ifpc-l3-psci-12g.img`（`210,915,328` B，SHA-256 `c3230f91d92d7ca7c0a89b3b8f1c88900017125ecda20b4d92d21ad94f807171`；开机安全运行在 `mode=1` 仅息屏下电，息屏验证无挂死后可经 `sysctl -w kern.unixnu_psci_idle=2` 热开亮屏自适应从核下电）。
- **镜像 2（`cd88ca-ifpc-l3-12g`）实机验证结果（2026-12-10，经用户同意 `fastboot boot`，`product=sheng`、`current-slot=a`、`slot-retry-count:a=6`；8 核与键鼠完全正常）**：
  1. **凉机 2077 跑分（`cd88ca-ifpc-l3-cool`，`benchmark_2026-12-10_04-26-18`，断电电池 `63%`，`PRE gpu 46.7 °C / bat 33.2 °C`，`therm_cap +0`，`settings-cmp-OK`）**：
     - **`19.22 Avg FPS`（较 `cd88bz` `18.44` 回升 `+0.78 FPS`！）**，**`P50 48.77 ms`（刷新全历史最低 P50，超越 `cd88bx` `49.17 ms`！）** / `P95 80.61 ms` / `P99 106.04 ms`，`Min/Max 12.35/29.21`，`1% Low 6.77`，`1,287` 帧 / `66.97 s`，8 切片 **`[16.7, 17.1, 23.8, 25.8, 25.1, 19.9, 12.9, 20.3]`**（`MID` 期间还有 `amsaccountsd 39% + analyticsd 20%` 后台并跑，且 `d1 1920/1920 MHz` 零 LMh 压频）。
     - **全历史最高满载能效比**：`MID` 满载 **`11.42 W`**（`-2915 mA @ 3917 mV`）→ **`1.68 FPS/W`**（较 `cd88bz` `1.50` 与 `cd88by` `1.56` 大幅提升）。
     - **负载自适应 IFPC Keepalive 实锤零开销**：全程 `160,990` 次提交 **`[submit us] ring = 11.3 µs`**（由 `cd88bz` 的 `49.0 µs` 直降 **4.3×**！），整轮 2077 期间 `fw` 仅 `+154`（对比 `cd88bz` `+90,702` 降 **589×**）、`fr` 仅 `+399`（对比 `+69,918` 降 **175×**），`pauses=167 resumes=166`、`ffail=0`、`irqto=0`、`gpu dcvs failed=0`，全程零故障零复位。
  2. **亮屏纯净桌面 60 s 采样（`power-cd88ca-ifpc-l3-on-clean`，已退 `Steam`，单持久 SSH）+ 零 fork 观测定位**：
     - 45 s 连续无人触碰静置窗口（Sample 1–3）：**`gx_off = 100.0%`（`+447 / +0` tick）**、`fw=+0 fr=+0`、`pen_other = 0.67/s`、`gpu 42.4 °C`、`cpu3-6 42.0 °C`；整段 60 s（含末段 1 次触控 `touch 20→21`）均耗 `5.198 W`（`-1316 mA @ 3951 mV`，`bat 29.8 °C`）。
     - **零 fork `ctypes.sysctlbyname` 实测发现**：`d0=787`、`d1=1401`、`d2=595 MHz`、`mem_bcm tier=0` 均已回底，但 `l3` 仍维持 `1804.8 MHz`——因为路由了外设中断的 `cpu3` 每 ~150 ms 会出现单个 17 ms 窗口 `busy_pm=302`（略超 `300` 阈值），反复清零 `l3IdleQuietNs` 200 ms 计时（下一轮可将亮屏 L3 静置阈值放宽至 `maxBusyPm < 450` 或基于平滑/非单窗口归零）。
- **下一步**：① 经用户同意后用 **`cd88cb-ifpc-l3-psci-canary-12g.img`（`armcpu-psci-idle=3`）** 安全验证 `cpu2` 单核 `PSCI CPU_SUSPEND (0x40000004)` 息屏断电与暖复位唤醒；确认 `pd_cpu=0/0/N` 零异常后热切 `sysctl -w kern.unixnu_psci_idle=1` 测全 7 颗从核息屏功耗（冲击 `< 2.0 W`！）；② 后续微调亮屏 L3 静置防抖阈值，避免 `cpu3` 单窗口 `302 pm` 中断毛刺清零计时。

### 0-cd88bz. `TouchDoze` 123 Hz 失控修复 + Wave E1-2 Adreno 740 `gpu-ifpc=1` 硬件断电 + `armcpu_psci` 实时导出——镜像 3 实机验证首启通关（GX 100% 下电、触控 123→0.7 Hz、PSCI 1.1 `suspend=3` 实锤！）（2026-12-10 19:10）

- **查重与上游对标（开始开发前）**：
  - `TouchDoze`：已查 `UniXNU/UniXNU-sheng#164` 与 `UniXNU/ShengNovatekTouch#5/#6`（`#164` 仅处理 SPI 返回非零错误，未处理 `TouchLidRebuild` 唤醒或 doze 期间 1.4 s `< 3 s` 帧间隔下 `asked=true` 永久锁死在 `type=4` 123 Hz 主动扫描的问题）。
  - Adreno 740 `IFPC`：已查 `UniXNU/Adreno740#5`（明确指出先前停用 IFPC 是因缺 IFPC restore register list 与 fenced `CP_RB_WPTR` 写）并逐行对照仓库锁定的 `ianchb/sm8550-mainline @ 42f3b40c`（`a6xx_catalog.c` `0x43050a01` 对应的 `a750_ifpc_reglist` 58 项 + `a7xx_pwrup_reglist` 16 项 + `a7xx_dyn_pwrup_reglist` 2 项、`a6xx_gpu.c` `fenced_write()`/`irq_poll_fence()`/`a6xx_irq()`/`a7xx_patch_pwrup_reglist()`、`a6xx_gmu.c` `GMU_OOB_GPU_SET` clear bit 31、`ShengGmu.c` 已编程 `GMU_AHB_FENCE_RANGE_0`、`AdrenoHfiStartup.c` 已实现 `AdrenoHfiStageIfpc`）。
- **本轮提交与主机测试（均已干净提交，零 AI 署名，不改动 `UniXNU/drivers/Adreno740` 子模块）**：
  - **`UniXNU-sheng @ 57d2cc4`**：修复 `TouchDoze.h` + `TouchProbe.cpp`（新增 `touch_doze_wake_scan()`，在 `TouchLidRebuild` 唤醒重置 `doze.asked`，且零触点持续 `type=4` 主动扫描满 `3 s` 宽限期后按 `3 s` 节流重发 doze 直到切回 `type=2`；`touch_doze_host.c` 在 C11 与 C++17 `-Wall -Wextra -Werror -fsanitize=address,undefined` 下均 **`1327 checks PASS`**）。
  - **`UniXNU-sheng @ 141f1a9`**：`BootDiagExport.c` 将 `DispDiagCap` 扩至 `12288`，向 `kern.unixnu_disp_diag` 导出 `armcpu_stats_row(0..16)`（含 `armcpu_psci[0..3]` 与各核 idle 驻留）及 `[gpu ifpc]` 实机硬件计数。
  - **`UniXNU-sheng @ 928bb8c`（Wave E1-2）**：新增 `package/GpuIfpc.h` 与 `package/tests/gpu_ifpc_host.cpp` 并接入 `GpuPowerProbe.cpp`（全链路受 opt-in `gpu-ifpc=1` 门控，默认 `0` 零行为变化）：`gVoteInputs.enable_ifpc=1`、打包完整 632 B A740 power-up 列表（58 IFPC + 16 preemption + 2 dynamic `PIPE_BR`/`PIPE_BV` `GRAS_NC_MODE_CNTL`，打包前对 `gPreemptWanted` 预置 `0x8e50=1`）、`gTimer` 改读 GMU AO counter（`NativeAdrenoTimeGmu`）、`publishMetal()` 完成后清 `KEEPALIVE`/fence 并释放 `GMU_OOB_GPU_SET`（`kH2gSet = 1<<31`）、`ringWrite(CP_RB_WPTR)` 走 2×1 ms AHB fenced write、`gpuIrq()`/`logFaultIrq()` 持 `GMU_GMU_PWR_COL_KEEPALIVE=1` + 轮询 `GMU_AO_AHB_FENCE_CTRL==0`、`heartbeat()` 与 DCVS 全程零 GX MMIO 访问并按 tick 统计 `kGxStatus` GX 下电占比、`gpuRestart()` 前后对称重获/释放 OOB。
  - **主机测试全绿**：`gpu_ifpc_host`（**202 checks PASS**，校验 16 项 preemption 寄存器与 `NativeAdrenoPwrupRegs.h` 逐项一致）、`check-gpu-power-host.py`、`check-gpu-dcvs-policy-host.py`、`check-cpufreq-snapshot-host.py`（21 套件）、`check-wifi-awdl-host.py`（1665 项）全 PASS。
  - **工作区工具（`94c7658`）**：`scripts/nm-perf/sheng_power_probe.sh` 增采 `[gpu ifpc]` 并自动汇总 `gx_off%` 与 fenced write 计数。
- **已构建并离线核验的 RAM 启动镜像（`10.32 GiB` UEFI `boot-bigwin-m60-12g-v2.img`，驱动 `NativeAdrenoMetal @ 7c88cac` `cdhash=41a0e34b…` trustcache OK）**：
  - 内核 `kernel.macho` SHA-256 `0dd50cbfe8c93593fb1e71607f702b1ed704ae8ae39d94e064fc7cdf2ccd77a5`（`__TEXT` 余量 **`+14,720 B`**，`check-kernel-archive-flags.py` OK，个人 Data UUID `9862D68A…` 完整保留）。
  - 1. **主安全基线（标准 `awdl-on.args`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bz-touchfix-12g.img`（`210,915,328` B，SHA-256 `dfc51958ad2a3502734e4e03a57517082893a7bac28762dd03583fe5c6b53a99`；Not run on hardware）。
  - 2. **纯净 `TouchDoze` 性能对照（`awdl=1 gpu-dcvs-span=1 diag=1`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bz-touchfix-span1-diag-12g.img`（`210,915,328` B，SHA-256 `4604526ca76a27990b14138d39596c6e5bc88411356440ec6fadd143e27dc821`；Not run on hardware）。
  - 3. **全量节能实验（`awdl=1 gpu-dcvs-span=1 gpu-acd=1 gpu-ifpc=1 diag=1`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bz-touchfix-acd-ifpc-12g.img`（`210,915,328` B，SHA-256 `d8e7ac2197311ccbfb8d1e5746cc566af836b5a05a9ac650c12ed4307515795b`；**已实机验证**）。
- **镜像 3（`cd88bz-touchfix-acd-ifpc-12g`）实机验证结果（2026-12-10，经用户同意 `fastboot boot`，`product=sheng`、`current-slot=a`、`slot-retry-count:a=6`）**：
  1. **Adreno 740 硬件 `gpu-ifpc=1` 首次上机即全程零故障通关**：
     - 全程（含冷启桌面 + 息屏 + 亮屏 + 完整 2077 满载）累计 **`110,772` 次 GPU 提交、`110,769` 次 fenced `CP_RB_WPTR` 写入、`139,960` 次唤醒重试、`ffail=0`、`irqto=0`、`gpu dcvs failed=0`、0 fault / 0 reset**；`gx=0x3`（`GX_HM_GDSC_POWER_OFF | GX_HM_CLK_OFF`）实锤 GX 电源域彻底断电。
     - **息屏 `panel_off=1` 90 s 实测（`power-cd88bz-ifpc-off`，无 Steam，`78%`，`bat 33.9 °C`）**：**`gx_off = 100.0%` (`401/401` tick)**，90 s 均耗 **`2.724 W` (`-651 mA @ 4186 mV`)**，尾段稳态 **`2.613 W` (`-624 mA @ 4188 mV`)**——较 `cd88by`（`-684 ~ -720 mA` / `2.806 ~ 2.955 W`）直接再降 **`60–96 mA` (`0.20–0.34 W`)**，较 `cd88bx`（`-726 mA`）直降 **`-102 mA`**，创当前最低息屏功耗！
  2. **`TouchDoze` 123 Hz 修复实机彻底验证**：
     - 息屏唤醒（`lid=1`）+ 触屏解锁后自动在 3 s 内切回 `type=2` doze，亮屏静置 **`pen_other = 0.68/s`**（原 `cd88by` 为 **`123.38/s`**，直降 **181 倍**！`kernel_task` 占用 `7.9% → 3.9%`），整个 150 s 2077 跑分期间 **`type4` 增量为 `0`**（原 `cd88by` 狂增 `+22,270` 帧）。
     - **亮屏纯净桌面 60 s（`power-cd88bz-ifpc-on-clean`，无 Steam）**：**`gx_off = 99.8%` (`654/655` tick)**，`gpu 44.9 °C`，亮屏稳态由 `5.261 W` (`-1293 mA`) 降至 **`4.978 W` (`-1196 mA`，`-97 mA / -0.28 W`)**；另经单会话 SSH 验证 `d1` 亮屏可回落 `1401 MHz`、`mem_bcm tier=0`（原 `sheng_power_probe.sh` 每次新建 SSH 握手会在 9 ms 窗口把 `d1` 顶到 `2707 MHz`），但亮屏 `L3` 仍锁 `1805 MHz`、`d0` 仍锁 `787 MHz`（后续节能空间）。
  3. **SM8550 `PSCI` 硬件能力首次实时读出（Wave E1-3 绿灯！）**：
     - `kern.unixnu_disp_diag` 实读 **`psci version=10001 suspend=3 mode=0`** —— **PSCI 1.1**、`CPU_SUSPEND` 支持 **Extended StateID (`bit 1`) + OS-Initiated Mode (`bit 0`)**、`PSCI_SET_SUSPEND_MODE` 支持！8 核 CPU 浅 `WFI` → 真正 `PSCI CPU_SUSPEND` 核级断电已确认硬件原生支持。
  4. **凉机 2077 跑分 + IFPC 满载开销定量定位（`cd88bz-ifpc-acd-cool`，`benchmark_2026-12-10_03-05-37`，断电电池 `78% → 76%`，`PRE GPU 47.5 °C`，`therm_cap +0`，`settings-cmp-OK`）**：
     - **`18.44 Avg FPS`**（Min/Max `12.58/27.54`，P50/P95/P99 `52.16/79.44/110.72 ms`，1% Low `7.26`，`1,237` 帧 / `67.07 s`，8 切片 `[16.1, 16.6, 22.6, 24.2, 24.0, 18.5, 12.6, 19.5]`），满载 `12.31 W`（`-3005 mA @ 4098 mV`），`MID` CPU 频率因 `TouchDoze` 修复反升 `+135 MHz`（`d1 1536/1920`、`d2 1977/2092`）。
     - **帧率折损精确定量**：2077 期间 `fw +90,702` 次提交触发 **`fr +69,918` 次 IFPC 唤醒重试**，`[submit us] ring` 均值从 `13 µs` 涨到 **`49 µs`**（`+36 µs × 90,702 ≈ 3.26 s` 额外开销！）——因为 `AdrenoHfiStartup` 的 IFPC 迟滞仅 `0x1680`（`300 µs`），而 2077 CPU-GPU 提交间隙平均 `~510 µs`，导致游戏帧内高频反复 GX 断电/恢复 76 个寄存器！**零妥协解法**：在 `gpuDcvsThread` 按负载动态控 `GMU_GMU_PWR_COL_KEEPALIVE`（活跃 3D / `cur >= 5` / `busy >= 25%` 时持 keepalive 禁 IFPC、闲置 >200 ms 或桌面/`panel_off` 立刻释放 keepalive 让 GX 100% 断电）——游戏零抖动零损帧 + 桌面/息屏 100% 省电！
- **下一步**：① 先可选用已打包好的 **镜像 2（`cd88bz-touchfix-span1-diag-12g`）** 验证纯 `TouchDoze` 修复（`gpu-acd=0 gpu-ifpc=0`）能否冲破 `19.44+ Avg FPS` 并隔离 `gpu-acd` 影响；② 立刻推进 **`cd88ca`（Wave E1-3 + IFPC 负载自适应门控 + 亮屏 L3/d0 轻载降频）**：给 `gpu-ifpc=1` 加上活跃 3D 自动 keepalive（消除 `+3.26 s` 帧内抖动）、并在 `ArmCpu` 实现 **Wave E1-3 `PSCI CPU_SUSPEND`（opt-in `armcpu-psci-idle=1`）** 砍下下一块最大息屏大户（8 核 CPU 浅 `WFI` 漏电）！

### 0-cd88by. 上游筛选合入（`PREFER_SYSMEM_1X=1` 实测 `19.44 Avg FPS` 刷全历史纪录！）+ 全栈能耗优化 Wave E0 & `gpu-acd=1` 实机验证完成，定位两大硬件功耗根因 + 发现 `TouchDoze` 123 Hz 失控 Bug（2026-12-10 18:28）

计划：[`docs/superpowers/plans/2026-12-10-sheng-energy-efficiency-plan.md`](docs/superpowers/plans/2026-12-10-sheng-energy-efficiency-plan.md)（工作区 `01bdfe4`）。

- **上游 6 仓 + 活跃社区 fork 全量按内容查重（2026-12-10）**：已逐内容核对 `UniXNU/*`、`UniXNU-sheng`、`UniXNU-sm8550-common`、`uefi-sheng`、`NativeMetal`（含 PR #71）、`LLM-Docs`、`Adreno740`/`GopFramebuffer`/`ArmCpu` 及 `RXieT/*`、`breezeczz/*`（`caihong`）、`Jelly10086`、`Allenwdk`、`DinnerABC`、`witheredAd`、`CrossDarwin`；绝大部分上游主线性能优化已在本地（`UniXNU #348/#351`、`UniXNU-sheng #171/#177` R9–R12 + `TouchProbe 0b165bd` + `GpuPowerProbe 4defb4d`、`Adreno740 #37`、`GopFramebuffer #14 + 5fbe9d1`、`ArmCpu #7/#8`、`NativeMetal #69/#70` 与 `#71` 核心性能项）。明确跳过了与能耗目标相悖的 `UniXNU-sheng#182`（ADSP `10 ms → 1 ms` 周期会把音频中断提 10×）。筛选采纳两项：
  1. **`UniXNU-sheng` `cf36bb5`**：`board.toml` `kern.maxvnodes` `78848 → 32768`（省 `~110–180 MiB` wired 内存；本地提交 `f86fbf6`）。
  2. **`RXieT/NativeMetal 2dcc8497` / `breezeczz/NativeMetal fca69623`**：A740 `NATIVE_METAL_PREFER_SYSMEM_1X` 默认开启 + post-scan `a740_high_tile_color_demote` 阈值 `>4 → >1` tile。
- **在现有 `cd88bx-trim-span1-12g` 镜像上的实机对照（1024×768 FSR2 性能档，断电电池态，无日志；`UserSettings.json` 均 `settings-cmp-OK`）**：
  - **`cd88bx-span1-cool`**（`benchmark_2026-12-10_00-01-39`，起跑前触碰唤醒导致 `PRE GPU 61.4 °C / CPU3-6 76.9 °C`，`therm_cap +54`）：**`18.28 Avg FPS`**（Min/Max `11.75/28.58`，P50/P95/P99 `52.75/84.92/107.15 ms`，`1,236` 帧 / `67.61 s`，8 切片 `[16.4, 17.1, 22.8, 25.6, 24.4, 17.0, 12.3, 18.6]`）——热起点仍全切片反超 `cd88bw12g-run3b`（`17.91`）与 `cd88bx-run3`（`17.72`）。
  - **`cd88bx-span1-sysmem1x`**（`NATIVE_METAL_PREFER_SYSMEM_1X=1`，`benchmark_2026-12-10_01-18-48`，凉机 `PRE GPU 44.8 °C / CPU3-6 47.5 °C / 电池 28.6 °C`，**`therm_cap +0` 零降频**）：**`19.44 Avg FPS`（刷新全历史纪录，超 `cd88bq` `19.15` `+0.29 FPS`、超 `cd88bu` `18.95` `+0.49 FPS`！）**，`Min/Max 12.80/29.36`，**`P50 49.17 ms`（首次跌破 50 ms！）** / `P95 77.37 ms` / `P99 101.97 ms`，`1% Low 7.33`，`1,293` 帧 / `66.52 s`，8 切片 **`[16.4, 17.4, 24.3, 25.7, 25.6, 19.8, 13.4, 20.6]`**，且 `POST` 温度比 `cd88bu` 低 `6 °C`（`GPU 71.7 °C / CPU3-6 82.8 °C`）。
- **实机能耗基线摸底（`cd88bx-trim-span1-12g`，断电电池态）**：
  - 息屏 `panel_off=1` 约 1 小时掉电 `51% → 42%`（`-817 mAh`，均耗 `~3.1 W`）；新脚本 `scripts/nm-perf/sheng_power_probe.sh baseline-cd88bx-on` 20 s 采样测得 `panel_off=1` 均耗 **`2.763 W`**（峰值 `3.045 W`，`-726 mA @ 3804 mV`），息屏期间 `d0=787 / d1=2150 / d2=2419 / L3=1056 MHz`、轮询 `21.8 Hz`；亮屏静置瞬时 `5.34 W`（`-1403 mA @ 3808 mV`）；同时 `[sleep]` 证实合盖睡眠正常工作（`sleeps=1 lid=1 woke=2`），未合盖不睡主因为 `pmset` 设了 `sleep = 0`。
- **本轮落地代码与主机测试（均已干净提交，零 AI 署名）**：
  - **`NativeMetal @ 7c88cac`**（`local/integration-20261202-2077`）：采纳 `RXieT 2dcc8497` / `breezeczz fca69623`，对生产运行时客户端（`limits.lrz_tracker != nullptr`）默认启用 `NATIVE_METAL_PREFER_SYSMEM_1X` 并将 post-scan 阈值降至 `>1` tile（保留 `NATIVE_METAL_PREFER_SYSMEM_1X=0` 一键回退及无 `lrz_tracker` 传统 GMEM 单测）。主机验证：`scripts/nm-perf/run_pm4_matrix.sh` **17/17 模式全绿**（含新增 `NATIVE_METAL_PREFER_SYSMEM_1X=0`）、`verify_schemas.py` PASS、`verify_mesa_pin.py` PASS。
  - **`UniXNU-sheng @ f86fbf6..f375399`（4 个独立提交）**：
    1. `f86fbf6`：`board.toml` `kern.maxvnodes` `78848 → 32768`（`tomllib` 校验 PASS）；
    2. `947f9f9`（Wave E0-2）：`panel_off=1` 且 `cpufreq-panel-off-save=1`（默认，可 `=0` 回退）时释放 `d0` 地板至 `307.2 MHz`、`L3` 锁 `MIN`（`307.2 MHz`）、`MemBCM` 降 Tier 0、`d1/d2` 封顶 `1400/1500 MHz`、轮询放宽至 `64/200 ms`（5 Hz）；
    3. `0ca445f`（Wave E0-3）：`WifiAwdlCore.h`/`WifiAwdl.cpp` 增加 `panel_paused` 与 `sheng_awdl_handle_panel_power()`，在 `panel_off=1` 时由 `CpuFreqProbe` 边缘通知暂停 AWDL 硬件 ROC/同步而不清用户态服务（`awdl-panel-off-pause=1`，可 `=0` 回退）；
    4. `f375399`（Wave E1-1）：`GpuPowerProbe.cpp` 接入 `gpu-acd` 启动开关（默认 `0`，可 `gpu-acd=1` 启用 SM8550 A740 ACD 表）。
    - 主机测试全绿：`check-wifi-awdl-host.py`（1665 项）、`check-cpufreq-snapshot-host.py`（21 套件）、`check-thermal-policy-host.py`、`check-gpu-dcvs-policy-host.py`、`check-gpu-power-host.py`。
  - **工作区工具（`2890617`）**：新增 `scripts/nm-perf/sheng_power_probe.sh`、升级 `scripts/nm-perf/cp2077_bench.sh`（`MID` 移至 `t=85s` 真正中段并采集 `[thermal lmh]` + 电池 `mV/mA/mAh/temp`）、修复 `scripts/nm-perf/run_pm4_matrix.sh` 的 macOS bash 3.2 路径并加入 `PREFER_SYSMEM_1X=0`。
- **实机验证结果（2026-12-10，经用户同意 `fastboot boot` RAM 启动 `cd88by-e0-span1-acd-diag-12g.img`，`product=sheng`、`current-slot=a`、`slot-retry-count:a=6`）**：
  - **首启与稳定度核验**：`hw.memsize = 11,075,764,224`（`10.32 GiB`），`kern.maxvnodes = 32768`，`NativeAdrenoMetal` SHA-256 `5ee1a194…` 逐字节一致；**`gpu-acd=1` 首次上机即全程稳态运行**（桌面 + 2077 满载 88.4 °C 下 `0` fault / `0` reset / `gpu dcvs failed=0`）。设备树 `psci` 确认为 `arm,psci-1.0` (`smc`)，`diag=1` 已将 `[cpu wake]` 与 `armcpu_psci[0..3]` 写入本轮 UFS BootLog（下次重启后可通过 `sysctl -b kern.unixnu_prev_log` 解出）。
  - **Wave E0 息屏稳态功耗（`power-cd88by-e0-off`，无 Steam，90 s，`panel_off=1`，`cyc=1362..1364`）**：
    - 全部机制 100% 生效：`d0=307 / d1=499 / d2=595 / L3=307 MHz`，`mem_bcm tier=0`（`mc0/sh0/acv=0`），`cpufreq` 轮询 `5.3 Hz`（原 `21.8 Hz`），`awdl: runtime stopped`（90 s 零包，亮屏已验证自动 `awdl: runtime enabled mode=1`、`rc 0` 恢复），GPU `level=1 busy=0.0%`，触控 `type=2` doze `0.71/s`。
    - 90 s 均耗 `2.955 W`（`-720 mA @ 4104 mV`），尾段稳态 **`2.806 W`**（`-684 mA @ 4103 mV`，`70%` 电量、`bat 33.5 °C`，对比 `cd88bx` 基线 `-726 mA @ 3804 mV = 2.763 W` 同电流口径 `-42 mA`）。
    - **核心硬件定论**：CPU/L3/DDR/轮询/AWDL 全部归底后息屏仍耗 **`~2.8 W` (`~684 mA`)**，且 `busy=0%` 的 **`gpu`（`44.4 °C`）仍是全片最热传感器**——证实息屏底噪来自 **4 块未断电硬件域**：① Adreno 740 GX 常开（`enable_ifpc=0` 且 `GMU_OOB_GPU_SET` 启动后未释放）；② 8 核 CPU 仅浅 `WFI`（无 `PSCI CPU_SUSPEND` 核下电）；③ 息屏只关背光、3K 120 Hz DPU + 8-lane DSI PHY 全速扫屏；④ `pmset sleep = 0` + `UURemote` 禁睡锁阻止系统进入已有 `platform-sleep=1`。
  - **亮屏静置功耗（`power-cd88by-e0-on-clean`，无 Steam，60 s，`panel_off=0`）+ 重大 Bug 发现**：
    - 稳态 **`5.261 W`**（`-1293 mA @ 4069 mV`，`bat 30.5 °C`，用户态 CPU 仅 `3.54%`、GPU `busy=0%`），但 `d1` 钉死 **`2707 MHz` (`62–76%` busy)**、`d2 = 2957 MHz`、`L3 = 1805 MHz`、`mem_bcm tier = 2`。
    - **实机铁证（`kern.unixnu_touch_diag`）**：`touch frame type=4 contacts=0 ... type4=39965` / **`touch doze requests=263 refused=0 wakes=37954 announced=4`**、`[pen] other` 持续 **`123.4 Hz`** 飙升！根因在 `TouchProbe.cpp` + `TouchDoze.h`：`TouchLidRebuild`（息屏唤醒）未重置 `doze.asked`，且 `TouchDoze.h` 一旦 `asked == true` 只要帧间隔 `< 3 s`（doze 本身 1.4 s 也 `< 3 s`）就永远返回 `TouchDozeWake` 不再重发 doze 命令，导致触控芯片卡死在 123 Hz 主动扫描，长期白吃一颗 A715 大核 `65–75%` 算力并拉满全片 CPU/L3/DDR（已查上游 `UniXNU/*` PR，`#164` 仅处理 SPI 报错未覆盖此场景）。
  - **凉机 2077 跑分 + 满载能效比（`cd88by-e0-acd-cool`，`benchmark_2026-12-10_02-23-30`，断电电池 `69%`，`PRE GPU 45.5 °C / bat 30.5 °C`，`therm_cap +0`，`settings-cmp-OK`）**：
    - **`18.70 Avg FPS`**（Min/Max `12.42/28.47`，P50/P95/P99 `51.64/80.45/104.48 ms`，1% Low `7.03`，`1,252` 帧 / `66.94 s`，8 切片 `[16.1, 16.8, 23.4, 25.2, 24.5, 18.3, 12.8, 20.0]`）；
    - **首次测得满载整机功耗**：`MID t=87s` **`11.969 W`**（`-2978 mA @ 4019 mV`）、`POST` **`11.987 W`**（`-2990 mA @ 4009 mV`），整机能效 **`1.56 FPS/W`**；
    - **帧率较 `19.44` 回落 `-0.74 FPS` 的直接原因**：整个跑分 150 s 期间 `[pen] other` 狂增 `+22,270`（`123.7 Hz` 触控失控全程偷走一颗 A715 大核！），把 `MID` CPU 顶到 `cpu3-6 90.0 °C / cpu7 94.3 °C`，触发高通硬件 **LMh 强压 `d1` 到 `1401/1920 MHz`、`d2` 到 `1843/2092 MHz`**（需在修复 `TouchDoze` 后重测纯净 `gpu-acd=1` vs `gpu-acd=0` 对比）。
- **下一步（`cd88bz` 批次）**：① 优先修复 `TouchDoze.h` / `TouchProbe.cpp` 123 Hz 失控 Bug（单测 + 实机预期亮屏静置直降 `~1.5 W` 且 2077 释放整颗 A715 核心 + 回血 LMh 散热空间）；② 将 `armcpu_stats_row`（含 `armcpu_psci[0..3]`）直接导出到 `kern.unixnu_disp_diag` 便于 SSH 实时读出；③ 推进 **Wave E1-2（Adreno 740 `gpu-ifpc=1`）**（补齐 A740 IFPC restore register list、fenced `CP_RB_WPTR` 写、释放启动期 `GMU_OOB_GPU_SET`、`gTimer` 改读 GMU AO counter）。

### 0-cd88bx. GPU 发热与 Wave 3B 调参：后台精简未生效，`gpu-dcvs-span` 与 10.32 GiB 固件已上机；至今没有在公平条件下超过 `cd88bu` 的 18.95（2026-12-10 15:50）

计划：[`docs/superpowers/plans/2026-12-10-cd88bx-heat-and-wave3b-tuning.md`](docs/superpowers/plans/2026-12-10-cd88bx-heat-and-wave3b-tuning.md)。

- **内存少 ~0.87 GiB 的原因（用户 2026-12-10 提问）**：`scripts/build-nm-image.sh` 从 `cd88az` 起写死旧 UEFI `boot-bigwin.img`（`e8c690a1`，9.45 GiB），没用 12-02 的 `boot-bigwin-m60-12g-v2.img`（`472370e2`，Tier 2 内存解锁，10.32 GiB）。已改为默认用后者（工作区 `c7d3d1b`）；`cd88bw-12g`/`cd88bx` 上机核实 `hw.memsize = 11,075,764,224`。
- **代码与镜像**：`UniXNU-sheng` `22423eb`（开机禁用 9 个系统守护进程，主机测试 PASS，审查通过）；内核 `b681745f…`。`cd88bx-trim-12g`（`0aa98c67…`）、`cd88bx-trim-span1-12g`（`9e0e98b6…`，多 `gpu-dcvs-span=1`），另有 `cd88bv-cleanonly-evsig-12g`（`18f8b305…`）、`cd88bw-xnustrip-12g`（`a9e711fb…`）。工作区脚本：`scripts/nm-perf/cp2077_bench.sh`（锁屏时拒跑、降温时保持亮屏、MID/POST 记进程表、SIGINT 退出游戏）、`scripts/nm-perf/tablet-bench-agents.sh stop|restore|status`（用户级 11 个后台代理，用户同意"测试时停用、正常使用时恢复"）。
- **后台精简没有生效**（未定位）：开机写的 `disabled.plist` 里一项默认禁用都没有，连原有的 `ReportMemoryException` 也在跑（开机后占 95% CPU）；用户域 `launchctl disable` 也没撑过重启。见 [`docs/issues/2026-12-10-launchd-disabled-jobs-not-applied.md`](docs/issues/2026-12-10-launchd-disabled-jobs-not-applied.md)。不过 MID 进程表显示**游戏运行期间后台几乎不抢 CPU**（游戏 320%、`WindowServer` 11%、其余 < 4%），所以这一项对跑分帧率帮助有限，主要影响开机后和空闲时的发热。
- **GMEM 每 tile 清 L2**（只读分析，`.superpowers/sdd/2026-12-10-cd88bx-heat-and-wave3b-tuning/task-5-report.md`）：两处都与 Mesa Turnip 一致、为正确性所必需；唯一安全的小改是同一 tile 多次 CP_BLIT 只同步一次。2077 里 GMEM 占 GPU 时间 < 1%，不做。
- **基准结果（1024×768 FSR2 性能档，无日志）**——起跑温度与降频几乎决定成绩：

| 镜像 | 起跑条件 | 新增降频 | Avg FPS |
|---|---|---|---|
| `cd88bu`（基线） | 桌面、GPU 49.1 °C、busy 0% | +0 | **18.95** |
| `cd88bv`（9.45 GiB） | 刚开机、69 °C、busy 30% | +898 | 16.56 |
| `cd88bw-12g` | 锁屏唤醒、65.8 °C、busy 38% | +420 | 17.26 |
| `cd88bw-12g` | 桌面、53.9 °C、busy 0% | +524 | 17.91 |
| `cd88bx-trim-12g` | 桌面、56.3 °C、busy 11% | +327 | 17.72 |
| `cd88bx-trim-span1-12g` | 开机 1.5 分钟、CPU 91–95 °C、GPU 81 °C | +1118 | 16.52 |

  - `cd88bw-12g` 与 `cd88bu` 前两段切片几乎相同（16.3/16.6、17.0/17.0），差距都出在开始降频之后：本轮各项改动的收益小于温度噪声，单轮看不出来。
  - 新发现的测试干扰：锁屏的动态航拍壁纸（`WallpaperAerialsExtension` 34% CPU、`WindowServer` 100%+）让起跑时 GPU 已忙 30–38%；开机后几分钟内有大量后台任务（`ReportMemoryException`、`siriactionsd`、`syspolicyd`、`GamePolicyAgent`、`trustd`、Spotlight、Steam）。
- **下一步**：① 定一个能复现的测试流程：开机后等 ≥ 10 分钟、解锁桌面、GPU < 50 °C 起跑，每个镜像跑 2–3 轮取平均，`cd88bu` 也按同流程重测；② 查后台禁用为什么失效（先在旧镜像上读同样两个文件）；③ 发热主要在 CPU（MID 中核/大核 89–94 °C，高于 GPU），下一轮调参应看 CPU 侧（游戏线程的 X3/A715 频率上限）而不是后台进程；④ 锁屏按电源键不睡眠（见上一条问题记录）。

### 0-cd88bv / 0-cd88bw. A740 屏障收敛（`cd88bv`，只换 payload）与 XNU DEVELOPMENT 开销剥离（`cd88bw`，新内核）——两个镜像都已构建并离线审计；`cd88bv` 已 RAM 启动、正在跑基准（2026-12-10 14:35）

计划：[`docs/superpowers/plans/2026-12-10-cd88bv-cd88bw-gpu-barrier-and-xnu-strip.md`](docs/superpowers/plans/2026-12-10-cd88bv-cd88bw-gpu-barrier-and-xnu-strip.md)（设计见 12-10 四波方案的 Wave 0–2；与设计的差异写在计划开头：1B 不做，1A 在 `NM_DIRTY_CP_MEM_WRITE` 脏时仍发 `CACHE_FLUSH7`，UBSan 变量只经 macOS profile 传入）。

- **查重**：12-10 方案已查过 `UniXNU/*`、`NativeMetal #71`、`RXieT/*`、`breezeczz/*` 等；本次复核 `RXieT/UniXNU` `fd81527a`/`9d97dce6`/`61f5828f` 确实存在（`gh api`），补丁原样采纳。A740 屏障三项上游 `NativeMetal` 没有。Mesa Turnip 在 A7XX 上做 UCHE 回写只用 `CACHE_CLEAN (0x31)`，从不用 `CACHE_FLUSH7`（`freedreno_gpu_event.h:113`），所以 1A 对齐 Mesa。
- **Wave 0：`cd88bu` 基线（本次补测；从这次起基准一律用 `scripts/nm-perf/cp2077_bench.sh`）**：
  - 以往基准都是把游戏分辨率临时改成 `1024×768` 跑、跑完恢复 `1524×1016`。平板上新建了只改分辨率的 `UserSettings.json.bench-1024`，脚本跑前换入、跑后从 `.bak-cd88bm` 恢复并 `cmp`。直接用 `1524×1016` 跑出来的两轮（`14.78` / `14.21 FPS`）不可比，已作废。
  - **Run 3（无日志，起跑 GPU `49.1 °C`，电池 `34%` 未充电，全程 `therm_cap` `+0`）**：**`18.95 Avg FPS`**（Min/Max `12.57/29.35`，P50/P95/P99 `50.77/79.54/103.41 ms`，1% Low `8.18`，`1,267` 帧 / `66.85 s`，8 切片 `[16.6, 17.0, 23.7, 25.9, 25.4, 18.2, 13.0, 19.6]`）。与 `cd88bt` `19.06`、`cd88bq` `19.15` 同一水平。
  - **Run 4（`NATIVE_METAL_LOG_FAST_SYNC=1`，`t=63 s` 抓 100-submit P0-1，`therm_cap` `+383`）**：`17.94 Avg FPS`；P0-1 `total=108.41 ms`、`gap=51.49 ms`、**`elided_empty=10`**（sys `57.57 ms/145`、cs `27.94/382`、csind `18.10/84`、blit `0.64/285`、gmem `0.76/48`、other `3.41`）；3D 主段（`350k→850k` 屏障）`zero +39,635`、`uche_clean +53,820`（其中零阶段 `+34,365`）、Fast Path A `cs_buf_only +290,708`（`58.1%`）。
  - 降温：息屏几分钟后 GPU 停在 `47–48 °C`，后台 `cloudd`（~96%）/`linkd`（~52%）常驻，46 °C 达不到。A/B 统一为"GPU < 50 °C 起跑"，或注明起跑温度。
- **`cd88bv` 代码（`NativeMetal` `local/integration-20261202-2077`，`8a563a8` 之上 7 个提交，未 push；主机测试全部通过）**：
  - `0eab03f` + `4f1f4e5`：A740 上只需回写、不需失效的 UCHE 清洗改发 `CACHE_CLEAN (0x31)`（`NM_DIRTY_CP_MEM_WRITE` 脏时仍发 `CACHE_FLUSH7`，因为后面会按"已失效"清掉这个脏位）。开关 `NATIVE_METAL_DISABLE_A740_CACHE_CLEAN_ONLY=1`。
  - `d352ae3` + `2f5c627` + `b33905c`：带 `event_va` 的 `encodeSignalEvent:` 前的屏障只回写不失效（等待侧 `CP_WAIT_REG_MEM` 之后仍是完整屏障）。只在 FastSync 开、A740 上生效；A750 和 `NATIVE_METAL_DISABLE_FAST_SYNC=1` 时发包与改动前相同。开关 `NATIVE_METAL_DISABLE_SCOPED_EVENT_SIGNAL=1`。
  - `73c17ec` + `e039b29`：屏障来源标签。`NATIVE_METAL_LOG_FAST_SYNC=1` 时 FastSync 日志行末尾多出 `| zsrc … | inv7src …`，按来源（`other planner seg_split seg_cont seg_init gmem sysmem a2d fb_fetch mipgen ev_sig ev_wait fence`）统计零阶段屏障与 `CACHE_INVALIDATE7`/`CACHE_FLUSH7`（L2 清空）次数。计数按"写进 IbWriter 的次数"，不是 GPU 实际执行次数：GMEM 体内的屏障录一次、按 tile 重放；被拒的融合候选也会计入。不开日志时发包不变。
  - 主机测试：新增 `scripts/nm-perf/run_pm4_matrix.sh`（clang++ ASan/UBSan `-Werror`，16 种开关组合），每个提交后 **16/16 PASS**；Track H 覆盖 clean-only、CP_MEM_WRITE 守卫、背靠背屏障、事件信号/等待、A750 隔离、来源计数。每个任务都经过独立审查，审查提出的 Important 问题（A750 未限定、MTLFence 被记成事件）已修复并复审通过。
- **`cd88bv` 镜像（复用 `cd88bm` 内核 `7273fedd…`，`__TEXT` 余量 `+14,962 B` 不变，AIR 种子 `45b05480…` 不变）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bv-cleanonly-evsig-on.img`（`210,907,136` B，SHA-256 **`77f5a5d3bbbab35be55f3724d0dfdf0c97952d17cead2be6203da548d72b532d`**）；驱动 `driver_rev=e039b296…`、`cdhash=8aea2e51…`、`signed_executable_sha256=e02c1754…`，`objc_sync_imports=0`，`codesign --verify --deep --strict` PASS，CDHash 在 trustcache 中，启动参数与 `scripts/baselines/awdl-on.args` 一致。
- **`cd88bw` 代码**：`UniXNU` `640906f3`（未 push）采纳 `RXieT/UniXNU` 的 `macos-perf-strip-dev-overhead.patch`（DEVELOPMENT 去掉 `iokitstats`/`iotracking`/`lock_stats`/`config_iotrace`/`config_memory_microstackshot`/`importance_trace`/`ubsan_minimal`，加 `config_skip_precise_user_kernel_time`），`UBSAN_MINIMAL_RUNTIME=DEBUG` 只经 `profiles/os/macos-27.3-26C5035r/configs/macos.config` 的 `CONFIG_XNU_UBSAN_MINIMAL_RUNTIME` 传入（iPadOS 不变）。工作区 `scripts/check-kernel-archive-flags.py` 检查驱动静态库是否用当前 XNU 编译记录编出。
  - **两个构建陷阱（以后改内核配置都要注意）**：
    1. `kernel.py` 先用**上一次** XNU 编译记录打驱动静态库、再编 XNU。`Adreno740` 的 `NativeAdrenoPoolView` 继承 `IOGeneralMemoryDescriptor`，其 `fTracking` 字段只在 `IOTRACKING` 时存在——旧记录打的驱动会和新内核布局错位且不报错。本次先把 `osfmk/DEVELOPMENT/startup.o.json` 移走，迫使编译记录先重新生成（记录 14:23:02/14:23:11，`adreno740` 静态库 14:23:50），检查脚本 PASS。
    2. 重新 `./unixnu defconfig sheng_macos_defconfig --os macos-27` 会把 `CONFIG_XNU_OWNER_DATA_VOLUME_UUID` 改回仓库默认 `79157BD4…`，而这台平板的 Data 种子是 **`9862D68A-DD4D-4E4D-B046-8CDF1A344830`**（本机专属，一直是手改在 `<output>/.config` 里）。本次已恢复旧 `.config`、只多加一行 UBSan；新内核里核实只含 `9862D68A…`。
  - 新内核 `kernel.macho` SHA-256 **`0413dc0d708a50f29c8aa4ee4450728f1f0922e59f52f9d2b4acd2f9007c4711`**：内核代码里 `bl ___ubsan_handle` 调用点为 `0`（处理函数仍有本地定义，未被调用）；`CONFIG_SKIP_PRECISE_USER_KERNEL_TIME` 生效；**`__TEXT` 余量 `+14,962 B → +17,960 B`（`+2,998 B`）**；打包后内核 `143,949,824 → 143,884,288 B`。旧内核另存只读 `kernel/kernel.macho.cd88bm-7273fedd`。
- **`cd88bw` 镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bw-xnustrip-on.img`（`210,907,136` B，SHA-256 **`09771c321ed2c130740d0788d901a2a5e153ac1b98056636421499cd28706595`**），驱动与 `cd88bv` 相同（`8aea2e51…`），Data 种子 `39f9ad3f…` 不变，启动参数与 `awdl-on.args` 一致，`codesign` PASS。OS DMG 已卸载。Not run on hardware。
- **上机**：14:2x 经用户同意，从 macOS 重启（`uefi-watchdog=1` 开机时已把重启原因写成 bootloader，25 s 落进 fastboot，不必按键），`product=sheng`、`current-slot=a`、`slot-retry-count:a=6`、`3783 mV`，`fastboot boot` `cd88bv`；进桌面后驱动 SHA-256 `e02c1754…` 与收据一致、`WindowServer` 正常。基准进行中。
- **新问题（2026-12-10，未定位）**：开机禁用后台任务没有生效（连原有的 `ReportMemoryException` 都在跑，占 95% CPU），用户域 `launchctl disable` 也没撑过重启，见 [`docs/issues/2026-12-10-launchd-disabled-jobs-not-applied.md`](docs/issues/2026-12-10-launchd-disabled-jobs-not-applied.md)。
- **新问题（用户 2026-12-10 15:0x 报告，未定位）**：锁屏登录页按电源键不进入睡眠（`cd88bw-12g` 上）。只读取证与下一步见 [`docs/issues/2026-12-10-lockscreen-power-button-no-sleep.md`](docs/issues/2026-12-10-lockscreen-power-button-no-sleep.md)。
- **下一步**：① `cd88bv` Run 3（无日志）+ 带 `NATIVE_METAL_LOG_FAST_SYNC=1` 一轮，看 `zsrc`/`inv7src` 在 3D 主段的分布；② 经用户同意启动 `cd88bw`，先跑回归清单（桌面、SSH、Wi-Fi、音频、触控/笔、睡眠唤醒），再跑同条件 Run 3 和空载 60 s 温度/电流；③ 按 `inv7src` 最大的来源立下一轮。

### 0-cd88bu. 冲刺 `20.0+ Avg FPS` 仅 payload 镜像 `cd88bu-emptyelide-fastsub-on`（空 `CP_NOP` submit 省略 + A740 submit 边界/静态初始化冗余清刷收敛 + `MTLFence`/Render `memoryBarrier`/`synchronizeResource` 阶段化）实机诊断完成，并落盘下一阶段《内核 + NativeMetal 协同优化设计方案》（2026-12-10 13:38；已 RAM 启动稳态 `cd88bu`，待补凉机无剖析器基准）

- **查重与实机前探结论（开始开发前）**：
  - 查过 `UniXNU/NativeMetal`（`main` 及 PR `#71`）、`UniXNU/LLM-Docs`（`main`）及本地固定 `UniXNU/drivers/Adreno740/NativeAdrenoRing.cpp` 与 Mesa `freedreno_lrz.h`：上游 `NativeMetal` 尚未实现零命令/零段空 submit 省略、A740 末段/首段与内核环 prologue/epilogue 去重同步，或 `MTLFence`/Render `memoryBarrier`/`synchronizeResource` 阶段化。
  - **在驻留 `cd88bt` 上先完成零重编摸底（`UserSettings.json` 已恢复 `1524×1016` `cmp OK`）**：实测 `NATIVE_METAL_SCHEDULED_PRESENT=1` 仅 **`12.59 Avg FPS`**（`Min/Max 7.83/24.16`、`P50/P95/P99 77.07/127.48/157.38 ms`、`1% Low 5.14`、8 切片 `[10.6, 11.2, 14.9, 19.4, 18.3, 11.5, 8.9, 12.6]`、`therm_cap=0`、`panel_off=0`），较默认 `19.06 Avg FPS` 退步 `-34%`（未完成 drawable 过早提交触发 Ring 0 / `WindowServer` 抢占抖动），明确在 A740 上永久保持关闭。
  - **深度审计 `cd88bt` `P0-1` 与实机 `10,291` 份 Cyberpunk `.nmir3` 缓存**：
    1. 完整帧节奏为 `43` Cyberpunk submits + `1` WindowServer submit = `44 submits/帧`，其中 **`8/43`（`18.6%`）** 为 `entries=0, draws=0, bar=0, total=0.00ms` 空 `CP_NOP` submit（每帧白烧 8 次内核 prologue 全 L2 清空 + epilogue IRQ）；且其余 35 次有效 submit 每次边界都经历 `close_current_segment()` → 内核 epilogue → 内核 prologue → `ensure_a740_3d_static_init()` **四重冗余缓存清刷**（`zero` 屏障中约 `20k/37.7k` 与 `81%` 剩余 `uche_clean(zero)` 来自此处）；
    2. 审计全部 `157/157` 份重型 `HAS_KILL` `fs=32/48` `instrlen>=250` 着色器均为 `writes_depth=0, no_earlyz=0`（100% 满足 LRZ 条件），但 `sub #31243 #01`（`064a581dac913d37.nmir3`）存在条件投影 + `rcp` 改写深度分支，且 Mesa `fd_lrzfc_layout<A7XX>::metadata[512]` 为硬件不透明格式，因此放弃不安全的 `ds=f260 -> ds=f252` 盲拷 LRZ，改为内置零开销开关 `NATIVE_METAL_LOG_LRZ_MISS=1` 上机查明 `sub #31257 #03/#06` 与 `sub #31255 #01` 的精确 VA/失效原因。
- **已合入本地的提交（零 AI 署名；未 push；未开 PR）**：
  - **`NativeMetal`（`local/integration-20261202-2077 @ 8a563a882c5ce6e5c9dd337d7d55296d0350c248`，叠加在 `0c9f0bf` 之上）**：
    - **空 submit 省略（`batch_builder.rs`、`lib.rs`）**：`CommandPlan::is_empty()` 与 `PreparedSubmit::into_leases()` 配合 `batch_commit_impl` Phase 1/Phase 3 快路径，当零命令或零段且 `last_submitted_fence > 0 && poll_status().is_ok()` 时直接复用上次 fence、归还 lease 并解除 pin，避免向内核提交空 `CP_NOP`（开关 `NATIVE_METAL_DISABLE_EMPTY_BATCH_ELIDE=1`），并在 `command_count == 0` 时跳过 `P0-1` 剖析器强开空段；
    - **A740 submit 边界与静态初始化去重（`ib_writer.hpp`、`ib_writer.cpp`、`sysmem_3d.cpp`）**：`IbWriter::finish()` 末段调用 `emit_a740_submit_end_sync()`（仅 A740 末段；段间切分与 A750 保持全屏障；开关 `NATIVE_METAL_DISABLE_FAST_SUBMIT_END=1`），仅在内核 epilogue `CCU_INVALIDATE_*` 前清洗脏 CCU/Blit 并排空挂起 `CP_REG_TO_MEM`/`CP_COND_WRITE5`/`LRZ_FLUSH_INVALIDATE`/`ZPASS_DONE`，纯计算 submit 发 `0` 包（交由内核 epilogue `CACHE_CLEAN (0x31)+IRQ` 顺序刷出 UCHE）；A740 0 号非续段 `ensure_a740_3d_static_init()` 跳过已被内核 prologue/epilogue 执行的 `CCU_INVALIDATE_*`/`CACHE_INVALIDATE7`/首个 `WFI`（开关 `NATIVE_METAL_DISABLE_FAST_STATIC_INIT=1`），并新增精确 `last_pkt_was_wfi_` 追踪确保 `sysmem_3d.cpp` 写 `RB_CCU_CNTL` 严格紧跟 `CP_WAIT_FOR_IDLE`；
    - **阶段化 `MTLFence` / Render `memoryBarrier` / `synchronizeResource`（`NativeMetalV2FFI.h`、`NativeAdrenoMetalV2.mm`、`batch_builder.rs`、`lib.rs`、`emitter.cpp`）**：新增 `nm_v2_batch_fence_sync_scoped` 与 `nm_v2_batch_barrier_scoped`（并修复 `emitter.cpp` 渲染通道内 `fb_fetch_only` 与 `NM_STAGE_TOP_OF_PIPE == 1` 的编码冲突），使 Compute/Blit/Render `updateFence:`/`waitForFence:` 与非 `RenderTargets` 的 Render `memoryBarrierWithScope` 按实际阶段传播（Compute/Vertex `SP->SP` 命中 Fast Path A 零清 L2；开关 `NATIVE_METAL_DISABLE_SCOPED_FENCE_SYNC=1`）；`NMV2BlitCommandEncoder::synchronizeResource:` 改为仅 GPU→CPU 刷写（`invalidate=0`，不清空 L2 UCHE；开关 `NATIVE_METAL_DISABLE_SYNC_RES_NO_INV=1`）；
    - **诊断增强**：`P0-1` 输出跨 submit GPU 间隙 `gap_us`/`gap_ms` 与 `elided_empty`，`NATIVE_METAL_LOG_FAST_SYNC=1` 增加 ObjC `SyncDiag`（`event_waits`/`fence_syncs`/`render_mb`/`sync_res`），新增零开销 `NATIVE_METAL_LOG_LRZ_MISS=1` 记录 `512×384` 深度面 `CLEAR`/`MISS_LOAD`/`INVAL_CMD`。
    - **主机测试 ALL PASS（Not run on hardware）**：`verify_mesa_pin.py`（11/11）、`verify_schemas.py`（4/34，C++ ASan/UBSan + 4 Rust tests）、`cargo test -p metal-plan --lib`（**49/49**，含 `cd88bu_empty_plan_scoped_fence_and_render_barrier`）、`cargo test -p backend-xnu-adreno --lib`（21/21）、`cargo test -p native-metal-v2-ffi --features host-mock --lib`（`test_cd88bu_empty_batch_elision_and_scoped_sync_ffi`、`test_cd88bp_lock_split_batch_pools_pending_destroys_and_pin_disarm`、`phase5_arena_ffi_bindless_vbo_and_ro_compute_access` 3/3 PASS）、`cargo check -p native-metal-v2-ffi --release` 零新增警告、`pm4_a740_test` ASan/UBSan `-Werror` **全 11 模式 PASS**（含新增 `Track G cd88bu` 6 项子测与 `RB_CCU_CNTL` WFI 不变量校验）。
- **仅 payload 启动镜像 `cd88bu-emptyelide-fastsub-on` 构建与离线审计 ALL PASS（复用 `cd88bm` 内核 `7273fedd…`，`kernel-text-budget.py` `0x1d758e` 余量 `+14,962 B`、`__TEXT` 增量 `0 B`，308 份 `v35` AIR 种子 `45b05480…` 零重编，Data 种子 `39f9ad3f…` 保留；Not run on hardware）**：
  - **启动镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bu-emptyelide-fastsub-on.img`（`210,907,136` B，SHA-256 **`524b6317f1dccd2f7c611c584ba381471b8ee4a0488b8524ac457a0a2743cd4a`**，`bootimg-contents.py` PASS）；
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88bu-emptyelide-fastsub-on.img`（`209,715,200` B，SHA-256 **`a511573a7036608ac03a2e536ea97154ecc7537f3b5d219b9bcc510bd440fb25`**，`unixnu.toml` 与 `cd88bt` 逐字节一致，`args: awdl=1`）；
  - **驱动与溯源**：`driver_rev=8a563a882c5ce6e5c9dd337d7d55296d0350c248`、`signed_executable_sha256=dcdc34972e01a303a344f27743d2633fbc64c9eeab10eebca12192d99c03e78d`、`cdhash=339a55563592c6a79a26241b903d8c94201a5b49`（`objc_sync_imports=0` / `objc_msgsend_stubs=0` / `cxx_objc_personality_imports=0`；`codesign --verify --deep --strict` PASS，已写入 `kernel.macho.trustcache` `451,820` B）；溯源 `UniXNU/out/provenance/cd88bu-emptyelide-fastsub-on{,-images}.json`；OS DMG `/private/tmp/unixnu-os-26C5035r` 已干净卸载。
- **实机验证与诊断结果（2026-12-10，`fastboot boot` RAM 启动 `cd88bu-emptyelide-fastsub-on`，`product=sheng`、`current-slot=a`、`slot-retry-count:a=6`；实机核实驱动 SHA-256 `dcdc3497…` 一致、`WindowServer` 正常、`PasswordBreachAgent` 未运行、全程零 fault / 零复位；每轮均恢复 `UserSettings.json` `1524×1016` `cmp OK`）**：
  1. **Run 1（开机余温 + 后台 `Activity Monitor`/`sysmond` ~50% CPU 干扰，`benchmark_2026-12-09_21-07-38`，`usb=0 / 55% / bat 28.8 °C`，`PRE gpu 70.1 °C / therm_cap=66` -> `MID gpu 89.2 °C / thermal_level=2` -> `POST therm_cap=478` [`+412` 次 GPU 温控降频]）**：`17.85 Avg FPS`（`Min/Max 11.24/27.42`，`P50/P95/P99 53.23/88.12/118.99 ms`，`1% Low 6.82`，`1,217` 帧 / `68.16 s`，8 切片 `[16.5, 16.7, 22.4, 24.2, 23.4, 16.9, 11.9, 17.9]`）；`FastSync` 在 `200k` 屏障即达 `cs_buf_only=55,622 (27.8%)`、`ccu_saved=159,913 (80.0%)`。
  2. **Run 2（热态 `NATIVE_METAL_LOG_FAST_SYNC=1 + NATIVE_METAL_LOG_LRZ_MISS=1`，`benchmark_2026-12-09_21-10-21`，`PRE gpu 71.3 °C / therm_cap 478->1214 [+736]`，`17.40 Avg FPS`）**：
     - **空 submit 省略实证**：`submit #13` 等空批次已触发复用前序 `fence=143580` 跳过内核提交；
     - **`FastSync` 大幅提效（对比 `cd88bt` @ `250k` 屏障）**：`cs_buf_only` 由 `56,642 (22.7%)` 升至 **`69,200 (+22.2%)`**、`zero` 由 `37,727` 腰斩至 **`18,061 (-52.1%)`**、`uche_clean` 由 `15,963` 降至 **`9,131 (-42.8%)`**，其中 **`uche_clean(zero)` 由 `9,911` 暴降 `-79.2%` 至 `2,059`**；进入 3D 基准主段（`300k -> 850k`）后 Fast Path A 命中率达 **`58.4%`**（`321,143 / 550,000`）、`ccu_saved` 达 **`83.5%`**；
     - **抓出剩余全 L2 清空最大尾巴**：3D 主段（`350k -> 850k`）`zero` 仍以 `~33 次/帧`、`uche_clean(zero)` `~29 次/帧`（占全部剩余 `uche_clean` 的 **`55.7%`**）增长，而 `ObjC SyncDiag` 四项均 `< 5,000`，源头锁定在 `emitter.cpp` 的 A2D `CopyBuf`/`FillBuf` 后置屏障、`MTLEvent` 信号屏障及 A740 flush-only 仍用 `CACHE_FLUSH7 (0x32)`；
     - **`ds=f252` `#06`（`2.71–3.55 ms/帧`）LRZ 未命中根因彻底实证**：`[NM-LRZ]` 确认 `va=0x16b3b4000 (fmt=252, 512×384)` 为独立深度缓冲（`NO_SLOT_EVER_CLEARED`，不同于主 G-buffer `0x168669000` 与另一 `0x15af5b000`），每帧由 `sub #31243 #01` 全屏 `gl_FragDepth` 着色器直接投影写入后再供 `mrt=3` 光照 pass 加载，印证放弃盲拷 LRZ 正确；
     - *(注：Run 2 触发文件误填路径而非整数 `100` 仅抓了 1 个 submit `/tmp/nm_prof_dump_1225.txt`，待 Run 4 补采 100-submit `P0-1`。)*
- **远端最新提交全量核对与下阶段优化设计方案已落盘**（[`docs/superpowers/plans/2026-12-10-sheng-20fps-kernel-and-nm-opt-plan.md`](docs/superpowers/plans/2026-12-10-sheng-20fps-kernel-and-nm-opt-plan.md)，`Not implemented / Not run on hardware`）：
  - **查重结论（2026-12-10）**：官方 `UniXNU/*` 主线与 `NativeMetal #71` 均已合入本机；`breezeczz/NativeMetal fca69623` 与 `RXieT/NativeMetal 2dcc8497` 的小纹理/Event 256 KiB slab、颜色 UBWC `>= 16384 px`、大共享 RT IOSurface WC 映射经逐行核对（`NativeAdrenoMetalV2.mm` `L8737/L9626/L31939/L32267/L32429/L36985`）**本机均已具备**；`RXieT/UniXNU-sheng 91ece43c`（v5 休眠/`panel_off`/MiPPS/AC sync/`sdam48`）**本机亦已具备**；
  - **四波推进计划（详见设计文档）**：
    - **Wave 0（当前 `cd88bu` 补测）**：点亮屏幕并关闭 `Activity Monitor` 后，在凉机断电态跑 Run 3 无剖析器基准 + Run 4 完整 `100`-submit `P0-1`（`echo 100 > /tmp/nm_prof_trigger_<pid>`）；
    - **Wave 1（仅 payload `cd88bv`）**：A740 flush-only 改用 `CACHE_CLEAN (0x31)` 替代 `CACHE_FLUSH7 (0x32)` + A2D `CopyBuf`/`FillBuf` 与 `MTLEvent` 信号后置屏障收敛 + `zero` 100% 细分日志；
    - **Wave 2（内核 `cd88bw`）**：采纳 `RXieT/UniXNU` `fd81527a`/`9d97dce6`/`61f5828f` 的 `macos-perf-strip-dev-overhead.patch` + `UBSAN_MINIMAL_RUNTIME=DEBUG`，剥离 `DEVELOPMENT` 的 `iokitstats`/`iotracking`/`lock_stats`/`config_iotrace`/`config_memory_microstackshot`/`importance_trace`/`ubsan_minimal` 并开启 `config_skip_precise_user_kernel_time`，降 CPU 发热、延缓 `therm_cap` 并扩容 `__TEXT` 余量；
    - **Wave 3（显示/电源驱动 `cd88bx`）**：采纳 `RXieT/GopFramebuffer` `b326f9a3`/`8851b4c5`（SM8550 MDSS/MDP SPI 83 硬件 DPU VBlank IRQ + 息屏 mask，注意先防 `native_legacy_panel_off` 重复定义）+ `RXieT/ShengUfs` `a8b42a22`（8-slot 256 MiB DPU 直扫 SMMU）+ 精选 `BootWatchdogPolicy.c` 后台空耗裁剪 + `gpu-dcvs-span=1` A/B；
    - **Wave 4（独立可选）**：评估并单测 `UniXNU/UniXNU-sheng #182`（`@witheredAd`，CoreAudio `>1.2 s -> ~18 ms RT` 低延迟）。
- **下一步**：① 待用户点亮平板后先跑 **Wave 0（`cd88bu` 凉机无剖析器基准 + 100-submit `P0-1`）**；② 按用户选择依次实施 **Wave 1（仅 payload `cd88bv`）→ Wave 2（XNU strip DEV `cd88bw`）→ Wave 3（DPU VBlank IRQ + 8-slot `cd88bx`）**。当前所有本地提交均未 push。

### 0-cd88bt. 冲刺 `20+ Avg FPS` 仅 payload 镜像 `cd88bt-hazardsp-uche-on`（修复 `cd88bs` 混合 submit 中 `dirty_ccu_or_blit` 死锁）实机验证完成：`FastSync` `uche_clean(cs_tex)` `39,300 -> 0`、`cs_buf_only +41.1%`、全 L2 清空 `-34.3%`、断电凉机 **`19.06 Avg FPS`**（Max FPS `28.92` / Slice 4 `25.6` 新高），且 `PasswordBreachAgent` 跨重启 50 分钟零拉起（2026-12-10 09:58；已 RAM 启动稳态 `cd88bt`）

- **已合入本地的提交（零 AI 署名；未 push；未开 PR）**：
  - **`NativeMetal`（`local/integration-20261202-2077 @ 0c9f0bfae09405b9c5d390109c721fffccac6616`，叠加在 `06331be3` 之上）**：
    - `rust/metal-plan/src/batch_builder.rs`：将未追踪显式计算纹理/堆屏障 `cs_tex_scope` 额外打标 bit 5（`32u`，`[COMPUTE, COMPUTE, 1|2|32]`）；
    - `cpp/pm4-a740/src/ib_writer.cpp`：对 `HazardTracker` 已证明 `src_stages` 与 `dst_stages` 均不含 `COLOR_OUTPUT`/`DEPTH_STENCIL`/`BLIT` 的 `SP -> SP` 屏障（`(resource_hints & 32u) == 0`），不再被无关 render target 的 `NM_DIRTY_CCU_*` 阻断 Fast Path A（同时保留 `NM_DIRTY_CCU_*` 留待该 RT 自己的 `COLOR_OUTPUT/DEPTH_STENCIL` 屏障清洗；开关 `NATIVE_METAL_DISABLE_HAZARD_SP_FAST_SYNC=1`）；对未追踪显式屏障（`bit 5`），若因脏 CCU 跌出 Fast Path A 则不再被 `stages_exclude_ccu` 拦住 CCU 清洗，根治死锁；
    - **主机测试 ALL PASS**：`cargo test -p metal-plan --lib`（48/48）、`cargo check --release` 零新增警告、`pm4_a740_test` ASan/UBSan `-Werror` **全 10 模式 PASS**（含新增 `2a/2b` 脏 CCU 清洗防死锁与无关 RT 保留 `NM_DIRTY_CCU_COLOR` 单测）。
- **仅 payload 启动镜像 `cd88bt-hazardsp-uche-on` 构建与离线审计 ALL PASS（复用 `cd88bm` 内核 `7273fedd…` / 封装内核 `b8cc5eb5…`，`kernel-text-budget.py` `0x1d758e` 余量 `+14,962 B`、`__TEXT` 增量 `0 B`，308 份 `v35` AIR 种子 `45b05480…` 零重编，Data 种子 `39f9ad3f…` 保留；已 RAM 启动并留在平板）**：
  - **启动镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bt-hazardsp-uche-on.img`（`210,907,136` B，SHA-256 **`0be45dfc014a0613320e20fb6c6785292b9188b7721ba7e39bb8dc825154b6f8`**，`bootimg-contents.py` PASS）；
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88bt-hazardsp-uche-on.img`（`209,715,200` B，SHA-256 **`4e265752779371ff8e85f33ed6a7c7b6def24ed852d5323383bf94963cf366b7`**，`unixnu.toml` 与 `cd88br`/`cd88bq` 逐字节一致，`args: awdl=1`）；
  - **驱动与溯源**：`driver_rev=0c9f0bfae09405b9c5d390109c721fffccac6616`、`signed_executable_sha256=40ac55d8443bd180ce7ac3ce8dfd3be2ede11024ac386c9ee06625cf879cc707`、`cdhash=ba2a656cbd6147588561756a5de0448279512832`（`objc_sync_imports=0` / `objc_msgsend_stubs=0` / `cxx_objc_personality_imports=0`；`codesign --verify --deep --strict` PASS，已写入 `kernel.macho.trustcache` `451,820` B）；溯源 `UniXNU/out/provenance/cd88bt-hazardsp-uche-on{,-images}.json`；OS DMG `/private/tmp/unixnu-os-26C5035r` 已干净卸载。
- **`PasswordBreachAgent` 空载高 CPU 根因定位与实机持久化修复完成（2026-12-10；已跨重启 50 分钟实机复验通过）**：
  - **上游查重**：查过 `UniXNU/AppleKeyStoreState` 与 `UniXNU/*` PR/Issue（关键词 `AppleKeyStore` / `aks_ref_key` / `PasswordBreach` / `25291`），无对应上游修复或 Issue；`UniXNU/drivers/AppleKeyStoreState/NativeKeyStoreEvents.cpp` 明确设计为不模拟 SEP `aks_ref_key`（共 41 个 `aks_ref_key_*` 符号），仅提供软件 `aks_wrap_key`/`aks_unwrap_key`。
  - **完整实机根因链（统一日志 + `SafariCore`/`SafariShared` 反汇编 + `secd` 统计 100% 实证）**：
    1. 每次开机后 5 分钟（`PeriodicLookupActivity`，`Delay=300 s` / `Interval=604800 s` / `AllowBattery=true`），`dasd`/`UserEventAgent` 拉起 `com.apple.Safari.PasswordBreachAgent`（前一次 `cd88br` 启动 `PID 1101` 与本次 `cd88bs` 启动 `PID 1419` 均复现）；`WBSPasswordBreachSettings.isPasswordBreachDetectionEnabled` 缺省返回 `YES`。
    2. `+[WBSPasswordBreachStore _createPersistentIdentifierCanary]` 调用 `SecItemAdd` 创建带 `<SecAccessControlRef: cku;dacl(true)>`（`class 10`, `bag: -3`）的 canary 钥匙串项；因含 `dacl` 访问控制，`secd` 走 `aks_ref_key` 路径，被 `AppleKeyStoreState` 按设计返回 `kAksUnsupported (0xe00002c7)`，导致 `secd` 报 `OSStatus -25291`（`"aks_ref_key: e00002c7 failed to 'encrypt' item (class 10, bag: -3)"`，单次启动失败 **`26` 次**；最近 9 小时全系统 `secd` `aks_ref_key` 失败 **`52/52`（100%）** 全部来自 `PasswordBreachAgent` 的 `PID 1101` 与 `PID 1419`）。
    3. `_createPersistentIdentifierCanary` 失败返回 `nil` → `WBSPasswordBreachStore` 的 `createEmptyStore` 闭包（`__61-[WBSPasswordBreachStore initWithBackingStoreURL:accessMode:]_block_invoke`）直接返回 `nil` → 触发 `NSCocoaErrorDomain Code=3851 ("Failed to encode backing store")`（单次启动 `8` 次），**`~/Library/Safari/PasswordBreachStore.plist` 永远无法落盘**（`lastSessionCompletionDate == nil`、`resultRecords` 恒为空）。
    4. 因此**每次开机**都误以为零密码检查过：对全部钥匙串密码重跑 CPU 密集型 scrypt（首条 HTTPS 请求前纯吃 CPU `~42 s`，`09:00:16–09:06:36` 累计 **`53.20` CPU 秒**，把空载 SoC 顶到 `76.5 °C / -2,005 mA`），下载 `65 × 566,605 B ≈ 36.8 MB` 泄露前缀桶，写盘全部失败丢弃结果，下次重启继续从头白跑。
  - **实机持久化修复与跨重启复验（零内核改动、零 `__TEXT` 占用、完全可逆）**：
    1. 调用 `+[WBSPasswordBreachSettings setPasswordBreachDetectionEnabled:NO]` 写入 `PasswordBreachDetectionOn = 0`，并执行 `launchctl disable` + `launchctl bootout gui/501/com.apple.Safari.PasswordBreachAgent`（持久化在 `/var/db/com.apple.xpc.launchd/disabled.501.plist`，不被 `BootWatchdogPolicy.c` 覆写）；
    2. **重启至 `cd88bt` 后 `uptime 50 mins` 复验 PASS**：`PasswordBreachAgent` 未运行、`launchctl print-disabled` 为 `disabled`、`PasswordBreachDetectionOn = 0`、统一日志零 `PasswordBreachAgent`/`secd aks_ref_key` 记录、空载电池电流 `-719 mA`（`bat 27.4 °C`）。
- **实机验证结果（2026-12-10，`fastboot boot` RAM 启动 `cd88bt-hazardsp-uche-on`，`product=sheng`、`current-slot=a`、`slot-retry-count:a=6`；实机核实驱动 SHA-256 `40ac55d8…`、`WindowServer` 正常、全程零 fault / 零复位；每轮均恢复 `UserSettings.json` `1524×1016` `cmp OK`）**：
  1. **Run 1 断电凉机无剖析器基准（`benchmark_2026-12-09_17-53-42`，`usb=0`、`73%`、`bat 27.9 °C`、`caffeinate -d -i -u` `panel_off=0`、`therm_cap=0` 零新增、MID `gpu 74.9->82.4 °C` / `cpu7 90.7->89.2 °C`、`thermal_level=1`、`t=45s` `gold_shed=1`、`mem_bcm tier=1`）**：
     - **`19.06 Avg FPS`**（`Min/Max 12.90/28.92`［Max FPS 新高］，`P50/P95/P99 50.38/77.00/100.41 ms`，`1% Low 8.92`，`Max Spike 144.04 ms`，`1,265` 帧 / `66.35 s`，8 切片 **`[16.5, 17.0, 23.5, 25.6, 24.6, 18.2, 13.9, 19.7]`**［Slice 2 `17.0`、Slice 4 `25.6` 创新高］）。
  2. **Run 2 满频 `P0-1 + NATIVE_METAL_LOG_FAST_SYNC=1`（`/tmp/nm_prof_cd88bt_p01.txt`，`total=110.40 ms / 100 submits`，`draws=6,728`，`bar=799`，`gpu level=8 failed=0 therm_cap=0`）**：
     - **`FastSync` 死锁彻底根治**：`barriers=250,000` 实得 `cs_buf_only=56,642`（较 `cd88br` `40,139` **`+41.1%`**；`300k` 时达 **`86,777` = 28.9%**）、`cs_tex=45,140` + `cs_ubwc=7,576` 全量放行、**`uche_clean=15,963`（较 `cd88br` `24,282` 降 `-34.3%`、较 `cd88bs` `51,879` 降 `-69.2%`）**、**`uche_clean(cs_tex)=0`**（从 `cd88bs` `39,300` 归零！）、`ind=3,768` 次 `INDIRECT_READ` 走 `CACHE_CLEAN`-only；
     - **完整单帧 `P0-1` 剖析（`43 submits/帧`，`#31239..#31281` = `45.26 ms` / `22.10 FPS`，`#31282..#31324` = `46.59 ms` / `21.46 FPS`）**：`SYS+LRZ 18.42–18.50 ms`（`#01 mrt=4` `6.15 ms` + `#00 mrt=3` `3.67 ms`）、`COMPUTE 14.10–15.23 ms`（`5426×1` `1.69 ms`、`128×96` `1.44 ms`）、`CS_IND 5.83–6.07 ms`（较 `cd88br` `6.77 ms` 降 `~0.8 ms/帧`）、`SYSMEM 4.61–4.68 ms`（其中 **`#06 512×384 mrt=3 draws=99 ds=f252/TL fs=32/0i255 W64 LZ KL` 单 pass 占 `2.71–2.74 ms/帧`**，因前置 `#01 512×384 ds=f252/TLS` `35.9 us` 1-draw `gl_FragDepth` 拷贝无 LRZ）、`BLIT 0.52–0.58 ms`（`BLIT_CBUF 0.18–0.19 ms` 较 `cd88br` `0.37 ms` 减半）、`other 1.54–1.56 ms`（较 `cd88br` `2.19 ms` 降 `~0.65 ms/帧`）。
- **下一步**：① 如有需要可在当前驻留 `cd88bt` 上补一轮同温 A/B（验证 `cd88bt` 相对 `cd88br` 的纯净 FPS 增益）；② 冲破 **`20.0+ Avg FPS`**（距目标仅差 `0.85–0.94 FPS` ≈ **`-2.3 ms/帧`**）的头号目标已锁定：① 攻克 `ds=f252` `#06 SYSMEM 512×384 mrt=3 fs=32/0i255 W64 LZ KL`（`2.71–3.55 ms/帧` 无 LRZ）；② 清理 `FastSync` 剩余 **`zero=37,727`（贡献 `9,911` 次 = `62%` 剩余全 L2 UCHE 清空）**（源自 `synchronizeResource` 与 `render memoryBarrier` 发 `flushMode=1u -> [0,0,0]`）与 `noncs=149,572`。当前所有本地提交均未 push。

### 0-cd88bs. 仅 payload 镜像 `cd88bs-uche-indclean-on`（`UseResource` 去 `ALL_COMMANDS` + 计算纹理 `memoryBarrier` 打标 + A740 纯 UCHE UBWC4 一致性 + Mesa `INDIRECT_READ` `CACHE_CLEAN` 零清 L2）实机诊断完成——抓出 `dirty_ccu_or_blit` 死锁（`39,300` 次冗余 `CACHE_FLUSH7`）并已由 `cd88bt` 修复（2026-12-10 01:05；已 RAM 启动，实机诊断完毕）

- **查重结论（开始开发前）**：`git fetch upstream` 核对 `UniXNU/NativeMetal`（仅开放 PR `#71`）、`UniXNU/LLM-Docs`（`cc80d23`）及本地固定 Mesa Turnip（`freedreno_devices.py:788` `has_coherent_ubwc_flag_caches = True`、`freedreno_gpu_event.h:113` `FD_CACHE_CLEAN -> CACHE_CLEAN (0x31)`、`tu_cmd_buffer.cc:6097,6225,6315-6325`）。上游 `NativeMetal` 尚未收敛 `PlannedOp::UseResource` 阶段掩码、计算编码器含纹理/堆 `memoryBarrierWithScope` 零阶段退化、A740 纯 UCHE UBWC4 一致性或 `DispatchComputeIndirect` `INDIRECT_READ` 仅 clean 路径。
- **问题定位铁证（`cd88br` 满频 `P0-1` + `FastSync` 日志）**：
  - `COMPUTE 42.22 ms/515` + `CS_IND 20.48 ms/126` 占满频 GPU 时间 **`44.3%`**，其中 `bar=914`（`sub=#29742` 117 屏障、`sub=#29743` 70 屏障含 18 个连续 `CS_IND`、`sub=#29753` 58 屏障、`sub=#29750` 20 屏障）；
  - `FastSync` 日志显示 `250,000` 屏障中仅 `40,139`（`16.1%`）命中 Fast Path A，**`noncs = 173,476`（`69.4%`）** 源于 `batch_builder.rs:6862` `PlannedOp::UseResource` 硬塞 `stage_mask::ALL_COMMANDS` 污染 `hazards`，**`zero = 36,292`（`14.5%`，贡献 `10,169` 次 `uche_clean`）** 源于 `NMV2ComputeCommandEncoder` 含纹理/堆的 `memoryBarrierWithScope/Resources` 走 `flushMode=1u -> [0,0,0]`；同时 `ib_writer.cpp` & `emitter.cpp` 在 A740 上一刀切拒绝 `UBWC4` 纯 UCHE 一致性，且 `DispatchComputeIndirect` 每帧 `52` 次 `indirect_buffer` 屏障均打 `ALL_COMMANDS` 触发 `CACHE_INVALIDATE7` 清空整块 2 MiB L2 UCHE。
- **已合入本地的提交（零 AI 署名；未 push；未开 PR）**：
  - **`NativeMetal`（`local/integration-20261202-2077 @ 06331be365de5ff648a61a78b29ed19db08e0a28`，叠加在 `972bed4` 之上）**：
    - `rust/metal-plan/src/batch_builder.rs`：`PlannedOp::UseResource` 由 `COMPUTE | ALL_COMMANDS` 收窄为 `COMPUTE | VERTEX | FRAGMENT`（`OnceLock<bool>` 缓存开关 `NATIVE_METAL_DISABLE_USERESOURCE_SP_STAGES=1`）；新增 `explicit_barrier_scoped_ex(..., cs_tex_scope)` 发 `[COMPUTE, COMPUTE, 1|2]`（开关 `NATIVE_METAL_DISABLE_CS_TEX_MEMBARRIER=1`）；`DispatchComputeIndirect` `indirect_buffer` 屏障改用 `stage_mask::TOP_OF_PIPE` + `res_hints |= 16u`（开关 `NATIVE_METAL_DISABLE_INDIRECT_CLEAN_ONLY=1`）；
    - `objc/NativeAdrenoMetalV2/NativeAdrenoMetalV2.mm` + `rust/native-metal-v2-ffi/src/lib.rs`：`NMV2ComputeCommandEncoder` 含纹理/堆的 `memoryBarrierWithScope/Resources` 传 `flushMode=4u`（`cs_tex_scope`）；
    - `cpp/pm4-a740/include/pm4_a740/ib_writer.hpp` + `src/ib_writer.cpp` + `src/emitter.cpp`：仅在 **A740 (`!is_a750()`)** 且 `!dirty_ccu_or_blit && !(dirty_domains_ & NM_DIRTY_CP_MEM_WRITE)` 时允许 `UBWC4` 走 Fast Path A 与 `CsUcheLookahead`（严格保留 A750 `ubwc_coherency_quirk` 与脏 CCU 刷洗；开关 `NATIVE_METAL_DISABLE_UBWC_UCHE_COHERENT=1`）；对 `indirect_read_only`（`res_hints & 16u`）发 Mesa 精确 `CACHE_CLEAN (0x31) + WFI`、跳过 `CACHE_INVALIDATE7` 与 `CP_CCHE_INVALIDATE` 且保留 `NM_DIRTY_CP_MEM_WRITE`（另于 `FastSync` 日志增补 `ind=%llu` 统计）；
    - **主机测试 ALL PASS（Not run on hardware）**：`verify_mesa_pin.py`（11/11）、`verify_schemas.py`（4/34）、`cargo test -p metal-plan --lib`（**48/48**，含新增 `cd88bs_use_resource_sp_stages_cs_tex_barrier_and_indirect_clean_only`）、`cargo test -p backend-xnu-adreno --lib`（21/21）、`cargo check --release` 零新增警告、`pm4_a740_test` ASan/UBSan `-Werror` **全 9 模式 PASS**（含新增 `Track E cd88bs` A740 UBWC4 UCHE、脏 CCU 安全不变量、A750 隔离与 `INDIRECT_READ` `CACHE_CLEAN`-only 单测）。
- **仅 payload 启动镜像 `cd88bs-uche-indclean-on` 构建与离线审计 ALL PASS（复用 `cd88bm` 内核 `7273fedd…` / 封装内核 `b8cc5eb5…`，`kernel-text-budget.py` `0x1d758e` 余量 `+14,962 B`、`__TEXT` 增量 `0 B`，308 份 `v35` AIR 种子 `45b05480…` 零重编，Data 种子 `39f9ad3f…` 保留；Not run on hardware）**：
  - **启动镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bs-uche-indclean-on.img`（`210,907,136` B，SHA-256 **`31bf9dfd3bf3af7ace4ccb7193a5b8d96519cf874fea3d63e3e0fe5d22136a8d`**，`bootimg-contents.py` PASS）；
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88bs-uche-indclean-on.img`（`209,715,200` B，SHA-256 **`6254e1e0b3077d70a71eef1cd17e69cf583e2c1c22450586c10aadb27fd4f880`**，`unixnu.toml` 与 `cd88br`/`cd88bq` 逐字节一致，`args: awdl=1`）；
  - **驱动与溯源**：`driver_rev=06331be365de5ff648a61a78b29ed19db08e0a28`、`signed_executable_sha256=60adf9c6b7d5547bcf36c8f33923274a0cb7cb9f46beecbde49b4f967b76a0ef`、`cdhash=a73f0a7e95548db519f5caf78e4719b90953d1d2`（`objc_sync_imports=0` / `objc_msgsend_stubs=0` / `cxx_objc_personality_imports=0`；`codesign --verify --deep --strict` PASS，已写入 `kernel.macho.trustcache` `451,820` B）；溯源 `UniXNU/out/provenance/cd88bs-uche-indclean-on{,-images}.json`；OS DMG `/private/tmp/unixnu-os-26C5035r` 已干净卸载。
- **实机诊断结果（2026-12-10，`fastboot boot` RAM 启动 `cd88bs-uche-indclean-on`，`product=sheng`、`current-slot=a`、`slot-retry-count:a=6`；驱动 SHA-256 `60adf9c6…` 核实一致，全程零 fault / 零复位，`UserSettings.json` 恢复 `1524×1016` `cmp OK`）**：
  1. **Run 1（`benchmark_2026-12-09_08-58-20`，`usb=0 / 82% / bat 27.2 °C`，受开机后 `PasswordBreachAgent` 100% CPU 与下方死锁双重拖累）**：`18.03 Avg FPS`（`P50/P95/P99 52.68/87.76/113.19 ms`，`1% Low 7.10`，8 切片 `[15.9, 16.1, 21.6, 24.3, 22.4, 13.6, 12.1, 18.2]`）；
  2. **满频 `P0-1 + NATIVE_METAL_LOG_FAST_SYNC=1`（`/tmp/nm_prof_cd88bs_p01.txt`，`total=106.40 ms / 100 submits`，`9,746` draws）**：
     - 发现精确死锁：`UseResource` 去 `ALL_COMMANDS` 后暴露出 `cs_tex=47,169` + `cs_ubwc=7,917`，但在混合渲染+计算 submit 中被 `ib_writer.cpp` 的 `!dirty_ccu_or_blit` 拒出 Fast Path A，又被 `stages_exclude_ccu` 拒清 `NM_DIRTY_CCU_COLOR`，引发 **`39,300` 次死锁 `CACHE_FLUSH7 + CACHE_INVALIDATE7`**（`uche_clean` 从 `24,282` 飙升至 `51,879`，`cs_buf_only` 从 `40,139` 跌至 `8,091`）；
     - 即使带着该死锁，`P0-1` 中 `COMPUTE` 仍由 `cd88bq` 的 `33.17 ms -> 29.02 ms`（`-4.15 ms`），`BLIT` 保持 `1.31 ms`（`-12.30 ms`）；
  3. **对照实证（`NATIVE_METAL_DISABLE_USERESOURCE_SP_STAGES=1`，`benchmark_2026-12-09_09-03-50`，余温 `bat 33.6 °C`，`therm_cap +41`）**：`cs_buf_only` 立即从 `7,079` 恢复至 `36,454`（100% 证实死锁根因），余温下 `18.11 Avg FPS`。该死锁已由上方 `0-cd88bt` 修复。

### 0-cd88br. 冲刺 `20+ Avg FPS` 仅 payload 镜像 `cd88br-b2ta2d-clipclear-shaderuche-on`（A7XX 非对齐/宽带化 `BLIT_B2T` 硬件 A2D + SYSMEM 清屏裁切 + `FastSync` 全着色器阶段 L2 UCHE）实机验证完成——`BLIT_B2T` `25.8×` 暴降（`4.27 -> 0.17 ms/帧`）、阴影清屏 `-28%`、同温 A/B 净胜 **`+0.54 FPS`（`+3.0%`）且 GPU `therm_cap` `135 -> 0`**、凉机补跑 **`18.98 Avg FPS`**（2026-12-10 00:18；已 RAM 启动稳态 `cd88br`，目测酒吧电视与阴影画质正常）

- **查重结论（开始开发前）**：核对 `UniXNU/NativeMetal`（含 PR `#71` / `#69` / `#62` / `#35` / `#13`）、`UniXNU/LLM-Docs`（`cc80d23`）及本地 `UniXNU/.cache/mesa-work/src/freedreno/vulkan/tu_clear_blit.cc`（`r2d_src_buffer_unaligned` L578-617 / `tu_copy_buffer_to_image` L2941-3051）与 `tu_cmd_buffer.cc`（L6050-6165）。上游 `NativeMetal` 尚未实现 A7XX `A6XX_TEX_IMG_BUFFER` 非对齐 `BLIT_B2T` 硬件 A2D / 线性 `16B/4B` 宽带化、SYSMEM A2D 清屏裁切至 `render_width×render_height` 或 `FastSync` 全着色器阶段（`VS/FS/CS`）L2 UCHE 一致性扩展；上述三项均严格参照已固定 Mesa Turnip A7XX 寄存器与刷新语义落地。
- **`cd88bq` 实机深挖铁证（当前平板仍运行稳态 `cd88bq`，`UserSettings.json` 已恢复 `1524×1016` `cmp OK`）**：
  1. **头号 GPU 热点：`BLIT_B2T 1920×1088 + 2× 960×544 fmt=f10 (R8Unorm) d/m=0` = `4.27 ms/帧`（占总 GPU 时间 `11.8%`，占全 `BLIT` 时间 `94%`！）**：实机 `P0-1`（`/tmp/nm_prof_cd88bq_p01.txt`）显示每帧游戏内 1080p YUV420p 视频上传（`3.13 MB/帧`）耗 `2,782 + 743 + 743 = 4,268 us`（仅 **`0.73 GB/s`**，比 A2D 慢 `50×+`）；实机补跑 `NATIVE_METAL_LOG_BLIT_STATS=1` 抓获确凿铁证：`B2T/T2B CP` 在基准切入 3D 场景时精确按 `+3 calls = +3.0 MiB/帧` 暴涨（15 s 内累计 `+247 MiB`、满跑 `303–447 MiB`），100% 证实其因 `buf_va` 未 64B 对齐落入单线程 SQE `CP_MEMCPY` + 全 L2 UCHE 清空！
  2. **次号 GPU 热点：3 张阴影贴图每帧固定 `other = 0.26 ms × 3 = 0.78 ms/帧`**：`sub=#16671/#16672/#16673`（及下一帧 `#16709..#16711`）动态渲染尺寸各不相同（`1672×1810` / `1667×1812` / `1652×1794`），但位于 `prof_sys_start` 之前的 `emit_sysmem_render_pass_begin_mrt`（`sysmem_3d.cpp:992/1035/1114`）无视 `pl.render_width × pl.render_height`，固定按完整 `ds.width × ds.height` 清屏，导致全部 6 次 `other` 恒定 `0.26 ms`。
  3. **屏障热点：`FastSync` 命中率仅 `19.1%`**：实机 `NATIVE_METAL_LOG_FAST_SYNC=1`（`barriers=300,000`）测得 `cs_buf_only=57,448`、`zero=41,883`、`noncs=200,126`；`ib_writer.cpp:1015` 仅匹配 `src_stages == NM_STAGE_COMPUTE`，导致 `VS/FS/CS` 混合或 `FRAGMENT -> COMPUTE` 的非 UBWC 纯着色器屏障在 CCU 干净时仍落入 `CACHE_FLUSH7 + CACHE_INVALIDATE7`（清空 2 MiB L2 UCHE）。
  4. **CPU 复检确认已转 GPU 瓶颈**：实机 `sample`（`/tmp/cp2077_cd88bq_sample.txt`）显示 `NativeAdrenoMetalV2.submit` 仅 `18/90`（`20%` 忙碌），全进程 `NativeAdrenoMetal` 互斥等待仅 `21` 样本（CPU 已基本解除瓶颈，GPU 侧每省 `1 ms/帧` 直接兑现为帧率）。
- **已合入本地的提交（零 AI 署名；未 push；未开 PR）**：
  - **`NativeMetal`（`local/integration-20261202-2077 @ 972bed43b35dceb7d0c07235a7d973a36b4ef924`，叠加在 `2d9130b` 之上）**：
    - **A7XX 非对齐/宽带化 `BLIT_B2T` 硬件 A2D（`emitter.cpp`）**：新增统一决策函数 `plan_b2t_t2b_a2d()`（`is_b2t_a2d_rec`、`is_cp_memcpy_blit_rec` 与发射分支共享，零分裂风险；开关 `NATIVE_METAL_DISABLE_B2T_UNALIGNED_A2D=1`，阈值 `NATIVE_METAL_B2T_UNALIGNED_A2D_MIN_BYTES` 默认 `4096`）。参照 Mesa Turnip `r2d_src_buffer_unaligned<A7XX>`，对 `>= 4 KiB` 线性 `B2T` 自动宽带化为 `16B`（`FMT6_32_32_32_32_UINT`）或 `4B`（`FMT6_32_UINT`）并启用 `TPL1_A2D_BLT_CNTL(.type = A6XX_TEX_IMG_BUFFER, .start_offset_texels = (buf_va & 63) / eff_bpp)` + `buf_va & ~63`；对非 4B 对齐线性及 `TILED_6_3`/`UBWC_4` 原生格式同样启用 `A6XX_TEX_IMG_BUFFER`；`< 4 KiB` 小拷贝继续走已合并的 `CP_MEMCPY`/`M2M` 零回退。更新 `[NM-BLIT]` 统计输出 `unaligned/wide` 计数与 MB。
    - **SYSMEM A2D 清屏裁切（`sysmem_3d.cpp`）**：color / depth / stencil 清屏矩形与 scissor 裁切至 `min(att.w, pl.render_width) × min(att.h, pl.render_height)`（与 Metal `renderTargetWidth/Height`、GMEM tile 与 SYSMEM LRZ 一致；开关 `NATIVE_METAL_DISABLE_SYSMEM_CLEAR_CLIP=1`）。
    - **`FastSync` 全着色器阶段 L2 UCHE 一致性（`ib_writer.cpp`）**：Fast Path A 由 `src_stages == NM_STAGE_COMPUTE` 放宽至 `src_stages != 0 && (src_stages & ~(COMPUTE|VERTEX|FRAGMENT)) == 0`（严格保留 `!dirty_ccu_or_blit`、`CP_MEM_WRITE == 0` 与非 UBWC 守卫，对应 Mesa `tu_cmd_buffer.cc:6074-6135`；开关 `NATIVE_METAL_DISABLE_SHADER_UCHE_FAST_SYNC=1`），并补齐 A740 `CACHE_FLUSH7` 的 `g_fs_d_uche_clean` 统计。
    - **主机测试 ALL PASS（Not run on hardware）**：`verify_mesa_pin.py`（11/11）、`verify_schemas.py`（4/34）、`pm4_a740_test` ASan/UBSan `-Werror` **全 7 模式**（默认 / `DISABLE_B2T_UNALIGNED_A2D=1` / `DISABLE_SYSMEM_CLEAR_CLIP=1` / `DISABLE_SHADER_UCHE_FAST_SYNC=1` / `DISABLE_FAST_SYNC=1` / `DISABLE_BLIT_COALESCE=1` / `DISABLE_A740_3D_SYSMEM_1X=1`，含新增 `Track D cd88br` 1920×1088 16B / 960×544 4B / 1B 原生 / `TILED_6_3` B2T、2048→1672×1810 清屏裁切及 `FRAGMENT|COMPUTE -> COMPUTE` FastSync 含脏 CCU 安全不变量单测）、`cargo test -p backend-xnu-adreno`（21/21）、`cargo test -p metal-plan`（47/47）、`cargo check --release` 零新增警告。
- **仅 payload 启动镜像 `cd88br-b2ta2d-clipclear-shaderuche-on` 构建与离线审计 ALL PASS（复用 `cd88bm` 内核 `7273fedd…` / 封装内核 `b8cc5eb5…`，`kernel-text-budget.py` `0x1d758e` 余量 `+14,962 B`、`__TEXT` 增量 `0 B`，308 份 `v35` AIR 种子 `45b05480…` 零重编，Data 种子 `39f9ad3f…` 保留；已 RAM 启动并留在平板）**：
  - **启动镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88br-b2ta2d-clipclear-shaderuche-on.img`（`210,907,136` B，SHA-256 **`2005fac5dba7b3688e3dc42e4593cc1716f446cda4aab60f658c77000b2f2238`**，`bootimg-contents.py` PASS）；
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88br-b2ta2d-clipclear-shaderuche-on.img`（`209,715,200` B，SHA-256 **`ec8fb0df0770a52e6349e0c673000b47647610b9a42701ff0930f82cc8d466a3`**，`unixnu.toml` 与 `cd88bq` 逐字节一致，`args: awdl=1`）；
  - **驱动与溯源**：`driver_rev=972bed43b35dceb7d0c07235a7d973a36b4ef924`、`signed_executable_sha256=21c00b6019881e20a59b5df96a19a60d8c0694e131a02f633ac559d3e73687c0`、`cdhash=e06ed33930b21fd356389f69d5f210e7eeba7dc8`（`objc_sync_imports=0` / `objc_msgsend_stubs=0` / `cxx_objc_personality_imports=0`；`codesign --verify --deep --strict` PASS，已写入 `kernel.macho.trustcache` `451,820` B）；溯源 `UniXNU/out/provenance/cd88br-b2ta2d-clipclear-shaderuche-on{,-images}.json`；OS DMG `/private/tmp/unixnu-os-26C5035r` 已干净卸载。
- **实机验证结果（2026-12-09/10，`fastboot boot` RAM 启动 `cd88br-b2ta2d-clipclear-shaderuche-on`，`product=sheng`、`current-slot=a`、`slot-retry-count:a=6`；实机核实驱动 SHA-256 `21c00b60…`、`WindowServer` 正常、全程零 fault / 零复位；每轮跑完 `UserSettings.json` 均恢复 `1524×1016` `cmp OK`）**：
  1. **同温严格 A/B 对照（`usb=0`、`94%`、初始温态完全一致 `bat 31.7 °C` / `cpu3-6 63.0–63.4 °C`、`caffeinate -d -i -u` 全程锁亮屏 `panel_off=0`）**：
     - **Test A（`cd88br` 默认全开，`benchmark_2026-12-09_07-56-07`，`therm_cap 22->22` 零新增，`gpu` 峰值 `89.6 °C`）**：**`18.70 Avg FPS`**（`Min/Max 12.43/28.52`，`P50/P95/P99 51.45/80.46/107.61 ms`，`1% Low 8.48`，`Max Spike 129.06 ms`，`1,248` 帧 / `66.74 s`，8 切片 **`[16.2, 16.2, 21.7, 24.9, 23.7, 14.1, 13.4, 19.4]`**）；
     - **Test B（同时关闭 `cd88br` 全部 3 项优化 = 等价 `cd88bq` 基线，`benchmark_2026-12-09_07-58-51`，`therm_cap 22->157` 新增 `+135` 次 GPU 温控降频，`gpu` 峰值 `90.0 °C`）**：`18.16 Avg FPS`（`Min/Max 12.01/27.72`，`P50/P95/P99 52.52/83.28/110.64 ms`，`1% Low 7.89`，`Max Spike 182.32 ms`，`1,223` 帧 / `67.35 s`，8 切片 `[16.3, 16.1, 21.7, 23.9, 22.6, 13.4, 12.9, 18.4]`）；
     - **净收益**：同温下 **`+0.54 Avg FPS`（`+3.0%`）**、`P50 -1.07 ms`、`P95 -2.82 ms`、`P99 -3.03 ms`、`1% Low +7.5%`、`Max Spike -53.26 ms`、**GPU `therm_cap` `+135 -> 0`**，视频广告流密集的 Slices 4–8 全线净涨 **`+0.5 ~ +1.1 FPS`**（另开机热态 Run 1 `benchmark_2026-12-09_07-47-48` `bat 31.0 °C` 得 `18.73 Avg FPS`、`P99 99.51 ms`、`1% Low 8.51`；静置 8 分钟后补跑 `benchmark_2026-12-09_08-16-05` `usb=0 / 89% / bat 31.2 °C / gpu PRE 45.5->MID 83.6 °C / therm_cap +0` 得 **`18.98 Avg FPS`**，`Min/Max 12.47/28.41`，`P50/P95/P99 50.52/80.22/102.58 ms`，`1% Low 8.26`，`1,264` 帧 / `66.61 s`，8 切片 `[16.5, 16.4, 21.9, 24.8, 24.0, 15.3, 13.0, 19.9]`；用户目测酒吧电视与阴影画面均正常）。
  2. **微秒级硬件剖析验证（`P0-1` + `[NM-BLIT]` + `FastSync`）**：
     - **`BLIT_B2T` 宽带 A2D 实现 `25.8×` 提速**（Run 2 `/tmp/nm_prof_cd88br_p01.txt` + `/tmp/cp2077_cd88br_run2_prof.log`）：`1920×1088 fmt=f10` 由 `2,782 us -> 108.1–111.4 us`，两路 `960×544` 各由 `743 us -> 28.3–31.0 us`（单帧 `4.27 ms -> 0.17 ms`）；`[NM-BLIT]` 实证 **`unaligned/wide: n=2,090 mb=1,651.1`** 吸收 `99.8%` 字节，`CP` 仅剩 `3.6 MB`（`cd88bq` 曾高达 `303–447 MB`）；满频 `level=8` `P0-1`（`/tmp/nm_prof_cd88br_p01_fullclk.txt`，`total=141.40 ms / 100 submits`）整帧 `BLIT` 仅 **`0.89 ms / 286`（`0.63%`）**（`cd88bq` 为 `13.61 ms / 395` = `12.5%`）！
     - **SYSMEM 阴影清屏裁切 `-28%`**：满频 `P0-1` 中 3 张动态阴影（`1684×1681..1754×1752`）`other` 由 `cd88bq` 的恒定 `0.26 ms × 3 = 0.78 ms/帧` 降至 **`0.18–0.19 ms × 3 = 0.56 ms/帧`**（吻合面积比 `1740²/2048² = 0.72`）。
     - **`FastSync` 核查**：`barriers=250,000` 实得 `cs_buf_only=40,139`（`16.1%`）、`noncs=173,476`（`69.4%`），`noncs` 主要来自含 `COLOR_OUTPUT`/`DEPTH_STENCIL`/`BLIT`/`ALL_COMMANDS` 的屏障而非纯 `VS/FS/CS`（A740 `uche_clean=24,282` 统计已生效）。
  3. **下一轮冲击 `20.5+ Avg FPS`（`cd88bs`）满频 `P0-1` 热点排序**：
     - **Top 1（`17.80 ms/帧`）**：`512×384` 主 G-buffer（`sub=#29772 #01 mrt=4 draws=472 fs=32/0i141` `10.94 ms` + `sub=#29770 #00 mrt=3 draws=670 fs=24/0i94` `3.99 ms` + `304` draws `1.55 ms` + `98` draws `1.32 ms`）；
     - **Top 2（`3.55 ms/帧` 无 LRZ！）**：`sub=#29790 #05 (1.66 ms, 112 draws) + #06 (1.96 ms, 38 draws)` `SYSMEM 512×384 mrt=3 c0=f92/UBWCLS ds=f252/TL fs=32/0i254 W64 LZ KL` — 整帧最重 `254` 指令片元着色器因 `ds=f252` 由 `sub=#29709 #01` 全屏 `gl_FragDepth` 深度拷贝写入而完全脱离 `SYS+LRZ`；
     - **Top 3（`62.71 ms / 100 submits`）**：`COMPUTE 42.22 ms/515` + `CS_IND 20.49 ms/126`（如 `4826×1`/`5426×1` `1.65–1.69 ms`、`128×96` `1.44 ms`、`CS_IND 8×8×1` `1.23 ms`）。
- **下一步**：① 机身彻底凉至 `bat ~29.5 °C` 后可直接用当前驻留的 `cd88br` 补跑一轮凉机无剖析器基准刷新历史纪录（预期 `~19.7 Avg FPS`）；② 围绕 `ds=f252` `3.55 ms/帧` 脱离 LRZ、`10.94 ms` `mrt=4` G-buffer 与 `COMPUTE+CS_IND` 规划 `cd88bs` 正式冲破 `20+ Avg FPS`。当前所有本地提交均未 push。

### 0-cd88bq. 冲刺 `20+ Avg FPS` 镜像 `cd88bq-lrz12-fastfence-on`（12 槽 LRZ 防 5 张阴影贴图驱逐 + `D32F/D32S8` 同 VA 深度视图 LRZ 别名 + `stat()` 移出 `d.inner` + `retired_fence` 零锁快路径）实机验证完成——Cyberpunk 2077 `1024×768` 再刷全历史纪录 **`19.15 Avg FPS`（`P99 90.39 ms` / `1% Low 9.11` / Slice 8 首破 `20.3`）**（2026-12-09 22:51；已 RAM 启动稳态 `cd88bq`）

- **已合入本地的提交（零 AI 署名；未 push；未开 PR）**：
  - **`NativeMetal`（`local/integration-20261202-2077 @ 2d9130b7cea8f04cccf8d111ae7c560c473ff8d1`，叠加在 `e62c4b4` 之上）**：
    - `NM_PM4_LRZ_MAX_SLOTS` 由 `4 -> 12`（`LRZ_SCRATCH_BYTES` `2 -> 6 MiB`，按需仅对 3D 深度应用分配，桌面 2D 零字节），彻底防止每帧 5 张阴影贴图（`sub=#37597..#37601`）LRU 驱逐主 `512×384` G-buffer 深度 LRZ 槽位；
    - 新增 `lrz_depth_formats_compatible()`（`NATIVE_METAL_DISABLE_LRZ_FMT_ALIAS=1` 可回退），允许同 VA / 同尺寸的 `NM_FMT_DEPTH32_FLOAT`（`f252`）与 `NM_FMT_DEPTH32_FLOAT_STENCIL8`（`f260`）共享跨通道 `DEPTH6_32` LRZ（覆盖 `sub=#37608 #05/#06` 等光照 pass）；
    - 将 `/tmp/nm_prof_trigger_*` 存在性检查（`stat()` 系统调用，此前占 `batch_commit_impl` `5.6%` 且在 `d.inner` 锁内每 10 submit 执行）移出 `d.inner` 并降频至每 256 submit；
    - `DeviceInner` 共享 `retired_fence: Arc<AtomicU64>`，每次 `retire_completed_fences_up_to` 原子回写并在 `nm_v2_wait_fence` 唤醒前后短路返回（消除 `completion` 线程冗余锁争用）。
    - **主机测试 ALL PASS**：`verify_mesa_pin.py`（11/11）、`verify_schemas.py`（4/34）、`pm4_a740_test` ASan/UBSan `-Werror` 全 4 模式（默认 / `DISABLE_FAST_SYNC=1` / `DISABLE_A740_3D_SYSMEM_1X=1` / `DISABLE_LRZ_FMT_ALIAS=1`，含 12 槽防 6 阴影贴图驱逐与 `D32F/D32S8` 视图兼容单测）、`cargo test -p backend-xnu-adreno`（21/21）、`cargo test -p metal-plan`（47/47）、`cargo test -p native-metal-v2-ffi --features host-mock --lib`（含持锁并发 `nm_v2_wait_fence` 零锁快路径单测）、`cargo check -p native-metal-v2-ffi --release` 零新增警告。
- **仅 payload 启动镜像 `cd88bq-lrz12-fastfence-on` 构建与离线审计 ALL PASS（复用 `cd88bm` 内核 `7273fedd…`，`__TEXT` 增量 `0 B`，308 份 `v35` AIR 种子 `45b05480…` 零重编；已 RAM 启动并留在平板）**：
  - **启动镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bq-lrz12-fastfence-on.img`（`210,907,136` B，SHA-256 **`60f5c97529538ad369abc7357b15fbd83bf5df98b5ca7f4897fc4c99ba9d0c54`**，`bootimg-contents.py` PASS）；
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88bq-lrz12-fastfence-on.img`（`209,715,200` B，SHA-256 **`052f69fb740d79b773286db2f36e38dde3da2491d9b0d0a0e91a4b37b10e5b62`**，`args: awdl=1`）；
  - **驱动与溯源**：`driver_rev=2d9130b7cea8f04cccf8d111ae7c560c473ff8d1`、`signed_executable_sha256=601b01b84e3b50bc4632aad924b76a5af8e47852982d86f080590cc59df45b76`、`cdhash=1d0adab1da8528a962ec90f3f55b046e241e59d2`（`codesign --verify --deep --strict` PASS，已写入 `kernel.macho.trustcache` `451,820` B）；溯源 `UniXNU/out/provenance/cd88bq-lrz12-fastfence-on{,-images}.json`；OS DMG 已干净卸载。
- **实机验证结果（2026-12-09，`fastboot boot` RAM 启动 `cd88bq-lrz12-fastfence-on`，`product=sheng`、`current-slot=a`、`slot-retry-count:a=6`；实机核实驱动 SHA-256 `601b01b8…`、`WindowServer` 正常、全程零复位；`UserSettings.json` 均恢复 `1524×1016` `cmp OK`）**：
  1. **热态 USB-A 慢充首跑（`benchmark_2026-12-09_06-23-10`，`48%->47%`，`bat 33.3->35.2 °C`，`therm_cap 0->30`，MID `d1=1920/2054 MHz`、`d2=2342/2227 MHz`）**：`17.77 Avg FPS`（`Min/Max 11.71/27.67`，`P50/P95/P99 53.99/85.39/106.92 ms`，`1% Low 7.42`，`Max Spike 203.94 ms`，`1,207` 帧 / `67.93 s`，8 切片 `[16.2, 16.1, 22.0, 24.3, 23.6, 17.0, 12.4, 17.3]`）。
  2. **断电凉机无剖析器实测（`benchmark_2026-12-09_06-40-23`，`usb=0`、`43%`、`bat 30.0->29.7 °C`，`therm_cap 30` 零新增，MID `gpu 79.2 °C / cpu7 91.5 °C`、`mem_bcm tier=1`、`d1=2188 MHz`、`d2=2476 MHz`）**：**`19.15 Avg FPS`（刷新全历史纪录！**`Min/Max 13.13/28.88`，`P50/P95/P99 50.28/76.15/90.39 ms`［`P99` 较 `cd88bp` 再降 `13.81 ms`］，`1% Low 9.11`［`+19.1%`］，`Max Spike 143.55 ms`，`1,266` 帧 / `66.10 s`，8 切片 `[16.5, 16.7, 23.6, 25.3, 25.1, 18.5, 13.9, 20.3]`，Slice 8 首破 20）。
  3. **断电凉机 + `P0-1` 100-submit 剖析（`benchmark_2026-12-09_06-47-35`，`usb=0`、`42%`、`bat 28.4 °C`，`therm_cap 30` 零新增，`d1=2188 / d2=2476 MHz`）**：`19.11 Avg FPS`（`Min/Max 13.05/28.83`，`P50/P95/P99 50.61/76.60/93.57 ms`，`1% Low 9.06`，`1,265` 帧 / `66.19 s`，8 切片 `[16.1, 16.9, 23.5, 25.1, 25.3, 18.4, 14.0, 20.3]`）。
     - **`P0-1`（`/tmp/nm_prof_cd88bq_p01.txt`，`total=108.59 ms`，`6,230` draws，`794` barriers）**：`SYSMEM+SYS+LRZ 46.63 ms/142`、`COMPUTE 33.17 ms/340`、`BLIT 13.61 ms/395`、`CS_IND 10.54 ms/97`、`OTHER 3.90 ms`、`GMEM 0.74 ms/5`；
     - **`512×384` `SYS+LRZ` 复查**：`ds=f260` `SYS+LRZ` 达 `41` pass / `35.42 ms`（后半帧 `#12/#31/#32/#39/#40` 等全部保住 `SYS+LRZ`，未被 5 张阴影贴图驱逐）；`ds=f252` 仅 `3` pass（`draws=0`, `1.5 us`）命中 `SYS+LRZ`，仍有 `8` pass（`1.49 ms`，如 `#06 512x384 mrt=3 draws=56 c0=f92/UBWCLS ds=f252/TL` `458.7–461.5 us`）留在 `SYSMEM`。
- **下一步**：剖析 `/tmp/nm_prof_cd88bq_p01.txt` 中 `BLIT 13.61 ms/395` 突增来源、`ds=f252` 残留 8 pass 脱离 `SYS+LRZ` 的具体原因以及 `COMPUTE 33.17 ms + CS_IND 10.54 ms` 热点，制定突破 `20+ Avg FPS`（仅差 `0.85 FPS`）的下一轮优化方案。当前本地提交均未 push。

### 0-cd88bp. GPU + CPU 双线合击镜像 `cd88bp-sys1x-lockfree-on` 实机验证大捷——Cyberpunk 2077 `1024×768` 刷新全历史纪录 **`19.04 Avg FPS`（`P50 50.12 ms` / `P95 77.84 ms` / Slice 6 `+38.2%`）**，`d.inner` 锁竞争狂降 **80%**（2026-12-09 21:05；已 RAM 启动稳态 `cd88bp`）

- **已合入本地的提交（零 AI 署名；未 push；未开 PR）**：
  - **`NativeMetal`（`local/integration-20261202-2077 @ e62c4b4fa4b9d6c27f8bf7def3ba8f27b8cad5de`，叠加在 `6f42f77` 之上）**：
    - **GPU 侧（`pm4-a740` `emitter.cpp` / `ib_writer.hpp` / `pm4_a740_cabi.h`）**：
      - 新增 **`a740_3d_sysmem_1x`**（`NATIVE_METAL_DISABLE_A740_3D_SYSMEM_1X=1` 一键回退，`nm_pm4_a740_set_a740_3d_sysmem_1x_override` 主机单测开关）：在 3D 客户端（`limits.lrz_tracker != nullptr`）上，将 A740 1–4 tile 持久深度 / HDR 浮点（`RG11B10F`/`RGBA16F`/`R16F` 等）/ `mrt >= 2` TILED/UBWC / 纯 0-draw 清屏（含 `512×384 mrt=3 f53/LINS`）直接路由至 `SYSMEM`（激活 `SYS+LRZ`、消除 GMEM↔DDR UBWC 往返与 CCU 切换）；严格保留桌面 2D 单 RT `BGRA8`/`RGBA8`（`mrt==1, 无深度, 非 HDR, draws>=1`）与 transient depth / memoryless / MSAA / FB-fetch 在 GMEM；
      - 新增只读深度 `LOAD+DONT_CARE` 跨通道 LRZ 保持：在 4 类绘制 opcode 上追踪 `pstate.lrz.depth_written_in_pass`；当 `SYSMEM` 复用槽位 pass 为 `LOAD+DONT_CARE` 且全 pass 零 `depth_write_enable` 时在 `END_PASS` 保持 `lrz_tracker` 有效（写深度时立即失效保证声音性）；
    - **CPU 侧（`metal-plan/src/batch_builder.rs` / `native-metal-v2-ffi/src/lib.rs`）**：
      - 将 `plan_pool` / `wire_buf_pool` / `prepared_vecs_pool` / `lease_set_pool` 拆出 `DeviceInner` 放入独立叶锁 `BatchPools`（`Arc<Mutex<BatchPools>>`，锁序严格 `inner -> batch_pools` 绝不反转），`nm_v2_batch_create` 零碰 `d.inner`，`plan.reset_for_reuse()` 与 wire/prepared_vecs 归还均移出 `d.inner` 持锁区间；
      - 新增 `CommandPlan::new_empty_shell()`（`ops: Vec::new()` 零堆分配）用于 `batch_commit_impl` 占位替换，消除每 submit 一次 `Vec::with_capacity(64)` 分配及 `nm_v2_batch_destroy` 释放；
      - 新增叶锁 `pending_destroys`（`AtomicBool` 1 ns 无锁快路径 + 256 高水位上限）：`nm_v2_resource_destroy` 无竞争时保持同步返回码，遇 `d.inner` 忙碌（`WouldBlock`）即刻入队并返回 `NM_V2_OK`，在 Phase 1/3、`destroy_ex`、`try_retire_for_reuse`、`memory_stats`/`get_telemetry`、`purge_pools`/`sweep_idle_pools`、alloc OOM/Quota 重试及 `device_destroy` 持锁内一次批量消化；
      - 新增 `LrzCommitPin::disarm_locked(&mut g)` / `VscCommitPin::disarm_locked(&mut g)` 在 Phase 3 写入 `submitted_fences` 后锁内直接解除（每 submit `d.inner` 加解锁 `4 -> 2` 次，`Drop` 仅留作异常早退兜底）。
    - **主机测试 ALL PASS**：
      - `verify_mesa_pin.py`（11/11）；`verify_schemas.py`（4 schemas / 34 structs / C++ ASan / 4 Rust tests）；
      - `pm4_a740_test` ASan/UBSan `-Werror` 全 3 模式（默认 / `NATIVE_METAL_DISABLE_FAST_SYNC=1` / `NATIVE_METAL_DISABLE_A740_3D_SYSMEM_1X=1`，含新增 `Track B a740_3d_sysmem_1x, desktop 2D GMEM preservation, and read-only depth LRZ`）；
      - `cargo test -p backend-xnu-adreno`（21/21）、`cargo test -p metal-plan`（47/47）、`cargo test -p native-metal-v2-ffi --features host-mock --lib` 新增并发与池单测 PASS、`cargo check -p native-metal-v2-ffi --release` 零新增警告。
- **仅 payload 启动镜像 `cd88bp-sys1x-lockfree-on` 构建与离线审计 ALL PASS（复用 `cd88bm` 内核 `7273fedd…`，`__TEXT` 增量 `0 B`，308 份 `v35` AIR 种子 `45b05480…` 零重编；已 RAM 启动并留在平板）**：
  - **启动镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bp-sys1x-lockfree-on.img`（`210,907,136` B，SHA-256 **`1838bef57d847d2294ac8f46277d632374da5dae83a975edca490f6cb318c913`**，`bootimg-contents.py` PASS）；
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88bp-sys1x-lockfree-on.img`（`209,715,200` B，SHA-256 **`378d585b14b5debc51e9bc420d8076ed9e6cdb098979d175fc360f00348ae035`**，`args: awdl=1`，保留 Data 种子 `39f9ad3f…`）；
  - **驱动与溯源**：`driver_rev=e62c4b4fa4b9d6c27f8bf7def3ba8f27b8cad5de`、`signed_executable_sha256=25d0a69d1a5118eec3892da6af0af5c37aeecbd1118ef5c6903a0193a586756b`、`cdhash=77be64e7b6ed151b8f735bb365b43f9c346c53b4`（`codesign --verify --deep --strict` PASS，已写入 `kernel.macho.trustcache` `451,820` B）；溯源 `UniXNU/out/provenance/cd88bp-sys1x-lockfree-on{,-images}.json`；OS DMG 已干净卸载。
- **实机验证结果（2026-12-09，`fastboot boot` RAM 启动 `cd88bp-sys1x-lockfree-on`，`product=sheng`、`current-slot=a`、`slot-retry-count:a=6`；实机核实驱动 SHA-256 `25d0a69d…`、`WindowServer` 正常、`0` fault / `0` recovery / `0` 复位；USB-A 供电 `49%->45%`、`bat 28.4->34.0 °C`；`UserSettings.json` 恢复 `1524×1016` `cmp OK`）**：
  1. **三轮 2077 `1024×768` A/B（两条路径各自独立成立、完美叠加！）**：
     - **`cd88bp_all_on`**（默认全开，零剖析开销，`bat 28.4->31.1 °C`, `benchmark_2026-12-09_04-52-52`）：**`19.04 Avg FPS`（全历史新纪录！超此前未插电凉机纪录 `18.38` `+0.66 FPS`，超 `cd88bo` 默认 `17.50` `+1.54 FPS / +8.8%`！）**，`Min/Max 12.83/28.86`，**`P50 50.12 ms`（`-4.36 ms`，中位帧率达 `19.95 FPS`）**，**`P95 77.84 ms`（`-10.31 ms`）**，**`P99 104.20 ms`（`-15.24 ms`）**，`1%Low 7.65`，`1,270` 帧 / `66.69 s`，8 切片 **`[16.1, 16.9, 24.0, 25.3, 25.5, 18.8, 13.4, 19.9]`**（重广场 Slice 5 `+21.4%`、Slice 6 `13.6->18.8` **`+38.2%`**、Slice 7 `11.8->13.4` `+13.6%`）；
     - **`cd88bp_sys1x_off`**（`NATIVE_METAL_DISABLE_A740_3D_SYSMEM_1X=1`，纯 CPU 拆锁对照，`bat 31.2->33.0 °C`, `benchmark_2026-12-09_04-56-04`）：**`18.31 Avg FPS`**（同温段纯 CPU 拆锁独立净涨 **`+0.81 FPS / +4.6%`** vs `cd88bo` `17.50`；`a740_3d_sysmem_1x` + 只读 LRZ 再独立净涨 **`+0.73 FPS`** 至 `19.04`！），`Min/Max 11.94/27.89`，`P50/P95/P99 51.80/83.74/113.24 ms`，`1%Low 7.64`，8 切片 `[16.1, 16.5, 22.8, 24.2, 24.5, 17.5, 12.7, 19.3]`；
     - **`cd88bp_prof_sample`**（默认全开 + 6 s `sample` + 100-submit `P0-1`，`bat 32.5->34.0 °C`, `benchmark_2026-12-09_04-59-50`）：**`18.71 Avg FPS`**（即使带剖析器 + 热态 `34 °C` 仍领先 `cd88bo` `+1.21 FPS`！）。
  2. **实机 `sample` 火焰图复查（`/tmp/cp2077_cd88bp_sample.txt` vs `cd88bo` `/tmp/cp2077_sample.txt`）**：
     - 全进程 `NativeAdrenoMetal __psynch_mutexwait` 由 **`250+` 骤降至 `51`（`-80%`）**、`__psynch_mutexdrop` 仅 `7` 样本；
     - `NativeAdrenoMetalV2.submit` 由 **`122/122`（100% 满载）降至 `83/114`（`73%`，释放 27% 余量！）**，锁等待 `18->1`、唤醒风暴 `13->1`（`-94%`）；
     - `NativeAdrenoMetalV2.completion`：`nm_v2_resource_destroy` 等锁 `49->1`（`-98%`）、`[__NSFrozenArrayM dealloc]` `52->2`（`-96%`）、`nm_v2_batch_destroy` `13->0`（`-100%`）；
     - `redDispatcher1..7`：`nm_v2_batch_create` 等锁 `98->0`（`-100%`）；剩余 51 锁等样本主要为 `create_view`/`alloc` 与 `nm_v2_wait_fence`（`8` 样本）回锁 `d.inner`。
  3. **实机 `P0-1` 100-submit 剖析（`/tmp/nm_prof_cd88bp_p01.txt`, `total=99.94 ms` vs `cd88bo` `132.33 ms`）**：
     - **`GMEM` 仅 `0.85 ms`（`0.85%`）**：仅剩 54× `16×30`/`16×16` UI 字形（`f71/LINS`, `0.57 ms`）、2× `1024×768` 2D UI 合成（`0.26 ms`）与 1× `128×96`（`0.02 ms`），全部 3D pass 100% 进入 `SYSMEM`/`SYS+LRZ` 且桌面 2D 单 RT 保持 GMEM；
     - **`SYS+LRZ`（`46.84 ms / 28 pass`）**：实证 `512×384 mrt=3 ds=f260/TL`（`LOAD+DONT_CARE`）成功命中并保持跨通道 `SYS+LRZ`；
     - **锁定冲击 `20+ Avg FPS`（仅差 `0.96 FPS`！）的下一波高确定性目标**：
       1. **`f260 -> f252` 深度视图跨通道 LRZ 格式别名**：`512×384 mrt=3 c0=f92/UBWCLS ds=f252/TL`（3 个 pass 共 **`6.50 ms` = `6.5%` 整帧！**）是 `Depth32Float` 视图查看 `Depth32Float_Stencil8`（`f260`）同一深度平面 VA，因 `lrz_tracker` 严判 `s.pixel_format == ds.pixel_format` 而错失 `SYS+LRZ`（需核实 `f252`/`f260` 同 VA 深度平面布局及 `LZ KL` 是否可走 `EARLY_Z_LATE_Z` LRZ）；
       2. **继续消除剩余 51 样本 CPU 锁竞争 + 未插电凉机实测**：`nm_v2_wait_fence` 仅在有真实需回收 fence 时再锁 `d.inner`（`status_page` 原子快路径），同时排查 `CS_IND 8×8×1` 残留 `pvt=512 B` 溢出。当前本地提交均未 push。

### 0-cd88bo. 主线 A 二期（空多 tile GMEM 消除 + 0-draw LINEAR 早降级 + 跨 opcode `CP_MEMCPY` 合并与状态感知 L2 失效去重 + `P0-1` `BLIT`/`CS_IND` 全量分桶）实机验证完成，破译整帧 100% 耗时分布并锁定 **`512×384` G-buffer 跨通道 `SYS+LRZ` 断链（`11.60 ms/帧` = `17.5%`）**（2026-12-09 18:38；已 RAM 启动稳态 `cd88bo`）

- **已合入本地的提交（零 AI 署名；未 push；未开 PR）**：
  - **`NativeMetal`（`local/integration-20261202-2077 @ 6f42f77bf8bbd5e8e21dc0e831fdf86112f1acf3`，叠加在 `db99585` 之上）**：
    - `db99585`：多 tile 空 GMEM `LOAD+STORE`/`DONT_CARE` pass 消除（`NATIVE_METAL_DISABLE_EMPTY_PASS_ELIDE=1` 可回退）；A740 0-draw 多 tile LINEAR clear-only 早降级 SYSMEM A2D 清屏（`NATIVE_METAL_DISABLE_ZERO_DRAW_SYSMEM=1` 可回退）；`P0-1` 剖析器补齐 `BLIT`（`kind=4`，全部 7 类 opcode + 尺寸/`UNALIGN64`）与 `CS_IND`（`kind=5`，`SCRATCH_M2M`）；
    - `6f42f77`：跨 opcode `CP_MEMCPY` 合并（`CopyBuf CP` + `B2T/T2B CP`，`NATIVE_METAL_DISABLE_BLIT_COALESCE=1` 可回退）；新增状态感知 `IbWriter::emit_a740_cp_blit_pre_sync()`/`emit_a740_cp_blit_post_sync()` 消除连续 CP blit 间的冗余 `WFI` 与全 L2 UCHE 清空，并同步修补 `CP_MEM_WRITE -> Compute Fast Path A (resource_hints == 4)` 遗漏 `CACHE_INVALIDATE7` 的一致性边界；收紧 `BLIT_COPY_BUFFER` A2D 尾部屏障（`NM_STAGE_BLIT` + 跨 A2D 合并）；
    - **主机测试 ALL PASS**：`verify_mesa_pin.py`（11/11）、`verify_schemas.py`（4/34）、`pm4_a740_test` ASan/UBSan `-Werror` 全 3 模式（FastSync ON / FastSync OFF / `DISABLE_BLIT_COALESCE=1`，含新增 6 项单测）、`cargo test -p backend-xnu-adreno -p metal-plan --lib`（68/68）、`cargo check -p native-metal-v2-ffi --features host-mock`。
- **仅 payload 启动镜像 `cd88bo-emptyelide-blitcoal-on` 构建与离线审计 ALL PASS（复用 `cd88bm` 内核 `7273fedd…`，`__TEXT` 增量 `0 B`，308 份 `v35` AIR 种子 `45b05480…` 零重编；已 RAM 启动并留在平板）**：
  - **启动镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bo-emptyelide-blitcoal-on.img`（`210,907,136` B，SHA-256 **`7ac7f88b6c17f1919aa2b1ba157aa64e6423cc631b9e96fd828adcaa3544840f`**，`bootimg-contents.py` PASS）；
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88bo-emptyelide-blitcoal-on.img`（`209,715,200` B，SHA-256 **`cf28f9c3dd958578c637f68d0881d982d90720ff339f5fabe079d51753101c2e`**，`awdl=1`）；
  - **驱动与溯源**：`driver_rev=6f42f77bf8bb`、`signed_executable_sha256=53b97338e9123f89d95b92e8439c1302b4839df4d502e117e228cf82cedef7e4`、`cdhash=c335110f60ebab4057cac5d39829a21f97b315e8` 已写入 `kernel.macho.trustcache`（`451,820` B）；溯源 `UniXNU/out/provenance/cd88bo-emptyelide-blitcoal-on{,-images}.json`；OS DMG 已干净卸载。
- **实机验证结果（2026-12-09，`fastboot boot` RAM 启动 `cd88bo-emptyelide-blitcoal-on`，`product=sheng`、`current-slot=a`、`slot-retry-count:a=6`；实机核实驱动 SHA-256 `53b97338…`、`[gpu llcc] fail=0:0x0:0x0`；USB-A 供电 `5V 447 mA`、`bat 32.4->35.4 °C`、`79%->75%`；90 s 冷却；`UserSettings.json` 恢复 `1524×1016` `cmp OK`）**：
  1. **三轮 A/B（`0` fault-irq / `0` recovery / `0` 复位）**：
     - **`cd88bo_all_on`**（默认全部开启，`bat 32.4->33.8 °C`, `d1=2054/d2=2476`, `therm_cap +11`, `benchmark_2026-12-09_02-23-55`）：**`17.50 Avg FPS`**（`Min/Max 11.34/27.04`, `P50/P95/P99 54.48/88.15/119.44 ms`, `1%Low 6.79`, `1,196` 帧 / `68.33 s`, 8 切片 `[15.8, 15.7, 21.0, 23.0, 21.0, 13.6, 11.8, 18.0]`）；
     - **`cd88bo_all_off_ctrl`**（`DISABLE_EMPTY_PASS_ELIDE=1 DISABLE_ZERO_DRAW_SYSMEM=1 DISABLE_BLIT_COALESCE=1`, `bat 33.7->34.7 °C`, `d1=1920/d2=2342`, `therm_cap +52`, `benchmark_2026-12-09_02-27-40`）：**`17.46 Avg FPS`**（`Min/Max 11.38/27.17`, `P50/P95/P99 55.09/87.86/109.11 ms`, `1%Low 7.52`, `1,190` 帧 / `68.16 s`, 8 切片 `[16.0, 15.6, 21.2, 22.8, 20.7, 13.3, 12.3, 17.9]`）；
     - **`cd88bo_a2d4k_prof`**（`A2D_COPY_MIN_BYTES=4096` + `LOG_BLIT_STATS=1` + 100-submit `P0-1`, `bat 34.5->35.4 °C`, `therm_cap +95`, `benchmark_2026-12-09_02-31-24`）：`17.24 Avg FPS`（`P50 55.12 ms`）；`[NM-BLIT]` 验证 `CopyBuf A2D` 由 `4,000 -> 13,083` 次（`1,256 -> 1,441 MB`）、`CopyBuf CP` 由 `423 -> 239 MB`，无额外增益（默认阈值保持不变）。
  2. **100% 账目清晰的全帧 `P0-1` 剖析（100 submits ≈ `2.0` 重广场帧，`total=132.33 ms` = `66.17 ms/帧`, `7,895` draws, `1,073` barriers；`OTHER` 由 `17.8%` 骤降至 `3.0%`！）**：
     - **`COMPUTE`（直接计算）**：**`43.69 ms`**（`21.85 ms/帧`, **`33.0%`**, 541 次；Top：`4828×1` `1.82 ms`、`4676×1` `1.54 ms`、`128×96 bar=5` `1.43 ms`、`4920×1` `1.13 ms`、`4870×1` `1.10 ms`）；
     - **`CS_IND`（间接计算）**：**`17.84 ms`**（`8.92 ms/帧`, **`13.5%`**, 113 次——**揭晓此前 `17.8%` `other` 的真实本体！** 仅 6/113 命中 `SCRATCH_M2M`，主耗时在 `#11/#22/#10/#09` `local=64×1×1` 与 `8×8×1` `direct16B`，单次 `450–1,269 us`；`CS-TPG-SPEC` 已将 `8×8×1` 溢出由 `4096->512 B`，但仍残留 `512 B` 私有内存溢出）；
     - **`SYSMEM`（无 LRZ）**：**`28.52 ms`**（`14.26 ms/帧`, **`21.6%`**, 61 pass）；
     - **`GMEM`**：**`19.91 ms`**（`9.96 ms/帧`, **`15.0%`**, 85 pass；`1024×1024 mrt=3 tiles=4 draws=0` 已彻底消失，主耗时为 1-tile `512×384` 光照 `#06` `2.87 ms` 与 `#40` `1.09 ms`）；
     - **`SYS+LRZ`（阴影贴图）**：**`15.62 ms`**（`7.81 ms/帧`, **`11.8%`**, 9 pass：`1741×1836` `3.42 ms`、`1734×1805` `2.21 ms`、`1715×1815` `1.61 ms`；每 submit 另有 `0.26 ms` 位于 `prof_sys_start` 之前的 A2D 深度清屏计入 `OTHER`）；
     - **`BLIT`**：**`2.73 ms`**（`1.37 ms/帧`, **`2.1%`**, 320 次——`BLIT_B2T 1.98 ms/30`, `BLIT_CBUF 0.49 ms/272` 均耗仅 `1.8 us`, `BLIT_CTEX 0.19 ms/8`, `BLIT_FILL 0.05 ms/8`, `BLIT_T2B 0.02 ms/2`，证明 BLIT 已彻底压干，无需再追）；
     - **`OTHER`**：**`4.02 ms`**（`2.01 ms/帧`, **`3.0%`**）。
  3. **重大非 VSC 新突破（源码实核 + `cd88bo` 零重编实机验证 PASS！）——`512×384` 1-tile 3D SYSMEM 路由与跨通道 `SYS+LRZ`（USB-A 实测 `+0.45 FPS`、`P50 -1.67 ms`、`P95 -3.23 ms`、Slice 8 创 `19.0` 历史新高！）**：
     - **零重编实机 A/B（`cd88bo-emptyelide-blitcoal-on`，USB-A `5V 447 mA`，90 s 冷却，`0` fault / `0` recovery / `0` 复位，`UserSettings.json` 恢复 `1524×1016` `cmp OK`）**：
       - **`cd88bo_all_on`**（默认 1-tile GMEM，`bat 32.4->33.8 °C`, `d1=2054/d2=2476`, `benchmark_2026-12-09_02-23-55`）：`17.50 Avg FPS`（`Min/Max 11.34/27.04`, `P50/P95/P99 54.48/88.15/119.44 ms`, Slice 8 `18.0`）；
       - **`sys1x_lrz_off_ctrl`**（`NATIVE_METAL_PREFER_SYSMEM_1X=1 NATIVE_METAL_DISABLE_CROSS_PASS_LRZ=1`, `bat 33.7->35.0 °C`, `d1=1785/d2=2227`, `benchmark_2026-12-09_02-48-26`）：**`17.83 Avg FPS`**（`+0.33 FPS` 即使电池更热 `+1.3 °C`, `Min/Max 11.72/27.61`, `P50/P95/P99 53.95/85.29/118.50 ms`, `1%Low 7.38`, 8 切片 `[16.0, 15.9, 21.1, 23.5, 21.9, 14.1, 11.8, 18.2]`）；
       - **`sys1x_lrz_on`**（`NATIVE_METAL_PREFER_SYSMEM_1X=1`, `bat 31.6->33.5 °C`, `d1=2054/d2=2476`, `benchmark_2026-12-09_02-44-48`）：**`17.95 Avg FPS`**（**`+0.45 FPS / +2.6%` vs `cd88bo_all_on`**，`Min/Max 11.78/27.81`, **`P50 52.81 ms`** **`-1.67 ms`**［已快于未插电 `28.9 °C` 纪录 `52.83 ms`！］、**`P95 84.92 ms`** **`-3.23 ms`**、`P99 119.73 ms`, 8 切片 `[16.1, 16.0, 21.8, 23.4, 21.6, 14.2, 11.6, 19.0]`，**Slice 8 `19.0` 历史新高！**）。
     - **补抓 `sys1x_lrz_on` 100-submit `P0-1`（`/tmp/nm_prof_sys1x_p01.txt`, `total=129.89 ms`, `GMEM 85->5 pass [19.91->0.21 ms]`, `SYS+LRZ 9->41 pass [15.62->56.55 ms]`）逐 pass 铁证**：
       1. **全部 5 个 `512×384` `f260` G-buffer pass 100% 转成 `SYS+LRZ`**（`#20703` 深度预通道 + `#20705/#20706/#20707/#20708/#20709` 全部命中 `lrz_tracker`，对应 `sys1x_lrz_on` vs `sys1x_lrz_off_ctrl` 净降 `P50 -1.14 ms`；核对 Mesa `tu_lrz.cc:1205-1214` 确认 `OP_EQUAL` 按硬件要求必须保持 `temporary_disable_lrz=true`）；
       2. **`#05/#06` `512×384 mrt=3` 光照 pass（`c0=f92/UBWCLS ds=f252/TL`）由 GMEM `2.87–2.92 ms`（92 draws）骤降至 SYSMEM `1.99–2.03 ms`（128 draws）——单 pass 净省 `~0.90 ms/帧`！** 根因是 1-tile GMEM 强制 DDR↔GMEM UBWC 解压/重压缩 + `emit_gmem_pass_epilogue` CCU 切换刷清，而 SYSMEM 下 `512×384` 全驻 3 MiB CCU 零切换；
       3. **小 1-tile 0-draw/1-draw pass 全部省掉 CCU 切换**（`f94/UBWCS 21.6->0.5 us`、`f65/UBWCS 8.7->0.5 us`、`f65/UBWCLS 35.6->13.1 us`）；仅剩 `sub=#20710 #00 GMEM 512×384 mrt=3 draws=0 c0=f53/LINS -> 67.6 us`（5 次/100 submit）因 `emitter.cpp:2842` 要求 `has_tiled_or_ubwc || total_tiles > 1` 留在 GMEM 造成无谓 CCU 切换；
       4. **桌面 2D 安全隔离设计**：对照 `795f122` 确认 A740 唯一需要留在 1-tile GMEM 的是**单 RT、无深度、非 HDR 浮点、有绘制的 2D 桌面 `BGRA8`/`RGBA8` pass**（WindowServer / 系统设置），而 A740 **3D/HDR/深度/MRT/0-draw 1-tile pass**（`rp.has_depth_stencil || has_hdr_float_color || rp.color_count >= 2u || early_draw_count == 0u`，且排除 MSAA / FB-fetch / memoryless / transient）应默认路由至 SYSMEM（附 `NATIVE_METAL_DISABLE_A740_3D_SYSMEM_1X=1` 一键回退开关）！
     - **补充摸底（`LOG_FAST_SYNC=1` + `v35` 缓存普查 + `CS-UBWC` / `thread64` 零重编实测，均恢复 `UserSettings.json` `cmp OK` 并清理 `/tmp/nm_t64_cache`）**：
       - **`LOG_FAST_SYNC=1`（250,000 屏障）**：`cs_buf_only=41,930`、`wfi_saved=111,095`、`ccu_saved=203,036`、`zero=26,687`、`cs_tex=8`、`cs_ubwc=0`、`cs_nonsp=588`、`noncs=180,794`（A740 的 `CACHE_FLUSH7` 路径位于 `else` 分支未计入 `uche_clean`）；
       - **`v35` 实机缓存普查（`DARWIN_USER_CACHE_DIR` 共 10,248 份 `.nmir3`，~760 去重 CS）**：`71.5%` CS 为 `W128`（~303 份 `pvt==0` 未走 `CS-TPG-SPEC`），10+ 份 `tpg=(8,8,1)` `CS-TPG-SPEC` 仍残留 `pvt=512 B`；
       - **`probe_no_csubwc`（`PREFER_SYSMEM_1X=1 NATIVE_METAL_DISABLE_HEAP_CS_ONLY_UBWC=1`, `bat 32.9->34.8 °C`, `benchmark_2026-12-09_03-07-30`）**：`17.88 Avg FPS`（`P50 53.94 ms`, `P99 107.77 ms`, `1%Low 7.77`, Slice 8 `18.8`），`128×128 +8.3%`、`BLIT_CTEX +38%` 变慢 → **保留纯 Compute 纹理 UBWC 默认开启**（同时也第三次印证 `PREFER_SYSMEM_1X=1` 稳胜默认 `cd88bo` `17.50`！）；
       - **`probe_thread64_cold`（`PREFER_SYSMEM_1X=1 IR3_SHADER_DEBUG=thread64` + 隔离缓存, `bat 35.2->36.6 °C`, `benchmark_2026-12-09_03-11-27`）**：冷编 `16.24 Avg FPS`；同分辨率 `P0-1` 对比显示 `128×96`（`1429 vs 1425 us`）与 `64×48`（`134 vs 133 us`）几乎无变化（`<1%`），而 `1×512`（`+25.6%`）与 `16×16×1` 明显退化 → **放弃全局 `thread64`，保留 IR3 默认波宽策略**；
       - **1 分钟 `sample`（6 s @ 1 ms，PID=3668，`/tmp/cp2077_sample.txt`）抓获重大 CPU 锁护航瓶颈（`NativeAdrenoMetal` 全局 `d.inner` 互斥锁！）**：
         - `NativeAdrenoMetalV2.submit` 串行提交线程 **`122/122`（100% 满载无空闲！）**，其中仅 `7%` 等 GPU fence、`4%` 在 IOKit ioctl，而高达 **`25.4%`（`18` 等锁 + `13` 唤醒风暴）** 浪费在 `d.inner` 锁竞争、另有 `24%` 持锁跑 Phase 1 `prepare_inprocess`、`18%` 跑 C++ PM4 发射；
         - `NativeAdrenoMetalV2.completion` 完成线程 **`122/122` 满载**，`43%`（`52/122`）在 `[__NSFrozenArrayM dealloc]` 里逐对象调 `nm_v2_resource_destroy`，其中 **`49/52`（94%）卡在 `d.inner` `Mutex::lock`**，另有 `11%`（`13/122`）在 `nm_v2_batch_destroy` 释放 `batch_commit_impl` 新建的空 `CommandPlan`；
         - 全部 7 条游戏工作线程 `redDispatcher1..7` 均被 `d.inner` 护航卡死：`nm_v2_batch_create` 仅为了从 `plan_pool` 取空 plan 却锁全局 `d.inner`（**`98` 样本阻塞！**），加上 `nm_v2_resource_destroy`（`68` 样本）、`create_view`/`alloc`（`39` 样本）及 `LrzCommitPin`/`VscCommitPin` 每 submit 额外 2 次锁解锁（每 submit 共 4 次 `d.inner` 锁！），全进程累计 **`250+` 线程样本纯锁竞争**！
- **下一步（直冲 `20+ Avg FPS`：`cd88bp` 双线合击 GPU + CPU 锁护航，纯 payload 构建、零 HW-VSC 风险！）**：
  1. **GPU 侧（已三连实机验证 `+0.45 FPS` / `P50 -1.67 ms`）**：落地 **`a740_3d_sysmem_1x`** 默认路由（A740 1-tile 3D 深度 / HDR 浮点 / `mrt>=2` / `0-draw` 含 `f53/LINS` 走 SYSMEM + 跨通道 `SYS+LRZ`，保留 2D 桌面单 RT `BGRA8`/`RGBA8` 在 GMEM，带 `NATIVE_METAL_DISABLE_A740_3D_SYSMEM_1X=1` 回退）+ 只读深度 `LOAD+DONT_CARE`（零 `z_write`）保留 `lrz_tracker`；
  2. **CPU 侧（实机 `sample` 铁证，预计直接消除 `submit` 线程 `~25%` 锁气泡与 `completion`/`redDispatcher` 护航！）**：① 将 `plan_pool` / `wire_buf_pool` / `prepared_vecs_pool` 拆出 `DeviceInner` 独立极短锁（`nm_v2_batch_create` 零碰 `d.inner`，`98->0`），并将 `NmV2CommandBatch.plan` 改为 `Option<CommandPlan>` 消除 `batch_commit_impl` 冗余分配与 `batch_destroy` 释放；② 为 fire-and-forget `nm_v2_resource_destroy` 新增独立 `pending_destroys` 批量回收队列，在 Phase 3 / `destroy_ex` / `try_retire` / `sweep` / `purge` / `drop` 一次锁内批量消化（`completion` 锁等 `49->0`、消除 `submit` `13` 样本唤醒风暴）；③ 在 Phase 3 持锁末尾直接 disarm `LrzCommitPin` / `VscCommitPin`（每 submit `d.inner` 加解锁 `4->2` 次）；
  3. **后续可选（需重编内核）**：为 `UniXNU-sheng` `ThermalPolicy.h` 自动旁路补 `bat_temp` 冷却期滞回保护（`>=38->36 °C`）。当前本地提交均未 push。

### 0-cd88bm. Wave A–D（零 GX MMIO DCVS + RBBM Fault IRQ BootLog + `P3-3 mem_bcm` 热态降档 + A740 `v35` 禁用 `early_preamble` + 独立 Binning SDS / VSC Overflow Test + `P0-1` 100-Submit 全帧剖析 + `nm-a740-vsc-smoke` T1–T15）实机验证完成（2026-12-09 16:00；已 RAM 启动稳态 `cd88bm`，`T1..T15` HW-VSC 100% 逐像素 PASS 提速 `1.41×..3.33×`，2077 Run A 仍于 ~20 s 复位、A740 HW-VSC 继续严格锁定默认 OFF）

- **已合入本地的提交（零 AI 署名；未 push；未开 PR）**：
  - **`UniXNU-sheng`（`main @ 25d8b33d33b6cc6dc2d2e89f2f6f9289558c9116`）**：
    - `70171cc`：移除 16 ms GPU DCVS 周期的 GX MMIO 轮询（改零 MMIO `ringPendingNoMmio()`），为 `gpuIrq()` 增加 `[adreno fault-irq]` / `[gpu fault-irq]` `BootLog` 与 `native_gpu_trace_record(65)` 快照，为 `heartbeat()` 增加 GMU AHB 洁净守卫；
    - `25d8b33`：`P3-3` `sheng_mem_bcm_effective_max_tier()`——在热态重 3D（`>= 88 °C / < 84 °C` 滞回或 `tl >= 2`）将 CPU `mem_bcm` 钳至 `tier 1`（`34.4 GB/s, acv_vote=0`），避免与 GPU GMU HFI 带宽投票叠加耗电；`thermal_policy_host` ASan/UBSan PASS；
  - **`UniXNU`（`main @ 77b6ba9f91412f4956ebbbb089c567cbd88dbff8`）**：修复 `local-tools/record-build-provenance.py` 顶层 `components` 记录实检出子模块 revision（实证 `Adreno740` 现已准确记录 `checked_out = 2e7fcc383656049f3fba99371206393086a88730`）；
  - **`NativeMetal`（`local/integration-20261202-2077 @ cde39f6`，基于 `199675a`）**：
    - `199675a`（已编入 `cd88bm`）：A740 编译期禁用 `has_early_preamble`（`air-to-nir-v35-a740noep-a750r3-up67`，支持 `NM_AIR_A740_EARLY_PREAMBLE=1` 回退）；新增可选 `P2-2` 开关 `NM_AIR_ENABLE_A740_PREAMBLE_CONSTS=1`（默认 OFF）；移除 `clear_ps_cntl0_before_sds` 内联 `SP_PS_CNTL_0=0`；新增独立 `binning_sds_va` + `SP_REG_PROG_ID_0..3=0xFC`、单段 `bin_scratch`、Mesa `CP_COND_WRITE5` VSC overflow test、`NATIVE_METAL_VSC_MAX_DRAWS`、`NATIVE_METAL_A740_VSC_PROMOTE=1`、`NATIVE_METAL_A740_DEMOTE_LINEAR_MRT_LS=1`；新增 `P0-1` 全帧连续 N-submit 剖析（`echo N > /tmp/nm_prof_trigger_<pid>` -> `/tmp/nm_prof_dump_<pid>.txt`）；新增 `tools/nm-a740-vsc-smoke`（`T1..T7`）；**`hw_vsc_disabled(A740)` 默认严格保持 `true`**；
    - `cde39f6`（实机已独立编测验证 PASS，未触发重编镜像）：将 `tools/nm-a740-vsc-smoke/nm_a740_vsc_smoke.mm` 默认分辨率扩至 `2048×1536`（`10–22` tiles）并补齐 `T8..T15` 压力套件。
- **测试启动镜像 `cd88bm-vscobs-membcm-on` 构建与离线审计 ALL PASS（2026-12-09 14:35；已 RAM 启动并作为当前稳态镜像留在平板）**：
  - **启动镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bm-vscobs-membcm-on.img`（`210,907,136` B，SHA-256 **`c7241ee779b2e950a705dd8cdd67e67194208b49dd68b181d52061a37ad71f25`**，`v4`，UEFI kernel `1,185,465` B SHA-256 `e8c690a19beefe64a09f11e636be65fcdf4b59122b2f8472f5c70c00cdf1a1dc`，`signature 0`）；
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88bm-vscobs-membcm-on.img`（`209,715,200` B，SHA-256 **`da1a6e78babb51404bf348b95ed13a31baa49a473bfc2724d5eca427dbe85594`**，`--arg awdl=1` 与 `cd88bk` 逐字节一致）；
  - **XNU 内核（完整重编）**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/kernel/kernel.macho`（`143,949,824` B，SHA-256 **`7273fedd875929e47458150da12ded70b70e106674ac95a44cf657867a688a00`**）；`com.apple.kernel` 非代码 `__TEXT` = `1,930,638` B（余量 **`+14,962 B`**，较 `cd88bk` **`0 B` 增量**）；
  - **NativeMetal 驱动与离线校验**：`driver_rev=199675ad6eebe64789f78e1aa2b1e3b79859b795`、`signed_executable_sha256=a96268bb88a519ce083ea1baa7e8ece655e8a8b803e9064780e450f7a2f49345`、`cdhash=d3d1683a0a0061b584114225e609ab0d271765e5` 已确认写入 `kernel.macho.trustcache`（`451,820` B）；`bootimg-contents.py` PASS；构建日志 `UniXNU/out/build-logs/cd88bm-vscobs-membcm-on-{kernel,payload}-build.log`（均 `exit=0`）；溯源 `UniXNU/out/provenance/cd88bm-vscobs-membcm-on{,-images}.json`；OS DMG 已卸载。
- **实机验证结果（2026-12-09，`fastboot boot` RAM 启动 `cd88bm-vscobs-membcm-on`，`current-slot=a`，`slot-retry-count:a=6`；实机核实驱动 SHA-256 `a96268bb…`、`[gpu llcc] fail=0:0x0:0x0`）**：
  1. **`nm-a740-vsc-smoke`（`2048×1536`, `T1..T15` 全 15 项压力套件）实机 100% 逐像素 BIT-EXACT PASS（`0` fault-irq / `0` recovery / `0` 复位）**：
     - **`T1..T7`**（10-tile 散射、16-PSO 切换、100% 剔除 tile、768 draw、Early-Z/Discard Late-Z LRZ、5-tile 深度预通道 + 22-tile MRT3 跨通道 LRZ、120 帧流水线浸泡 `1,200+` tiles）在 **纯 HW-VSC / 单通道 GMEM LRZ / 跨通道 GMEM LRZ / `P2-2` Preamble Consts** 四档下均与 `DISABLE_HW_VSC=1` **逐像素 FNV-1a 哈希 100% 一致**，总 GPU 耗时提速 **`2.90×`**（`100.31 -> 34.54 ms`；`T4` 768 draw **`3.33×`** `88.88 -> 26.70 ms`；`T6` 22-tile MRT3 **`1.65×`** `3.04 -> 1.85 ms`）；
     - **`T8..T15`** 全部 **BIT-EXACT PASS**：`T8`（VFD 属性 + `UINT32` 索引 + 32 实例化 + `TriangleStrip` + prim restart，`0x41b032b7249ae1e0`）、`T9`（子矩形 scissor + transient depth，`0xbbb3f6f48fa4b415`）、`T10`（VS bindless 槽 0 + 32 KiB VS UBO，`0x51cecfe959ba52d1`）、`T11`（融合多 pass + `MTLFence`，`0x0316819ed909fde5`）、`T12`（`4096×2048` MRT3 -> **`60 tiles`** 多槽 `CP_SET_BIN_DATA5_OFFSET`，`0x7a6ca5876a1a8305`）、`T13`（Occlusion Query `Boolean`，`0xaed568d916a642c0`）、`T14`（`819,200` 三角形 / 400 draw，`0x991910a72f5c00cf`，提速 **`2.03×`** `152.40 -> 75.01 ms`）、`T15`（双队列 60 帧 `Compute ↔ HW-VSC(VFD+U32+instancing) ↔ Compute ↔ 22-tile MRT3 HW-VSC ↔ Compute` 交错，LRZ OFF/跨通道 ON 均 `0xe14917ef2080ed97`，提速 **`1.41×`** `219.03 -> 154.96 ms`）；
     - 同时定位一处前置门控小缺陷：`NativeMetal/cpp/pm4-a740/src/emitter.cpp:2601` 的 `keep_a750_vsc_transient` 仍硬编码 `is_a750_chip`，导致多 tile 持久深度 pass 在到达 `:4023` `a740_vsc_promote_ok` 之前已被提前降回 `SYS+LRZ`（后续若解锁 A740 HW-VSC 须同步放行）。
  2. **Cyberpunk 2077 `1024×768` Run 0（非 VSC 基线 + 首次 `v35` 冷缓存预热 + `P0-1` 100-Submit 全帧剖析，`benchmark_2026-12-08_23-01-32`）**：
     - **`17.01 Avg FPS`**（`Min 10.94 / Max 26.86`, `1,172` 帧 / `68.91 s`, `therm_cap +42`, `L8` 100%, `0` fault-irq / `0` recovery）；
     - **`P3-3 mem_bcm` 实机端到端 PASS**：重 3D 期间（`gpu_busy=83–84%`）自动稳定降档至 **`tier=1 mc0_vote=8191 sh0_vote=8191 acv_vote=0`**，退游自动恢复 `tier=2`；
     - **首次完整 100-submit 全帧 `P0-1` 拆解（~2 帧，`total=98.88 ms`, `5,288` draws, `768` barriers）**：
       - `COMPUTE`: **`33.44 ms`（`33.8%`, 408 dispatches）**；
       - `SYSMEM`: **`28.05 ms`（`28.4%`, 69 passes）**——最大单项为 `512×384 mrt=3/4` G-buffer（`f94/UBWCLS + f260/TLS`，每帧 `4.66 + 3.80 + 1.25 + 0.28 = 9.99 ms`，占整帧 ~20%）及 `1700²..2048²` shadow maps（`2.05 ms/帧`）；
       - `GMEM`: **`19.78 ms`（`20.0%`, 75 passes）**——检出 `1024×1024 mrt=3 tiles=4 draws=0` 纯 `LINLS`/`LINS` 空 4-tile pass（每帧 **`~1.05 ms`** 无效 Load+Store 开销：`785.5 + 768.2 + 561.5 us / 2 帧`！）；
       - `OTHER`: **`17.61 ms`（`17.8%`）**——高度集中于每帧 2 次 submit（`sub=#14347` `3.16 ms` + `sub=#14348` `3.48 ms` = **`6.65 ms/帧`** = 整帧 `13.5%`！）。
  3. **Cyberpunk 2077 Run A（`NATIVE_METAL_DISABLE_HW_VSC=0 NATIVE_METAL_DISABLE_GMEM_LRZ=1 VSC_PROMOTE=0`, 热 `v35`, `benchmark_2026-12-08_23-05-05`）**：
     - 进入 3D 约 ~20 s 后（`[1466.361088]` 后）仍触发瞬间 SoC 硬复位回到 fastboot；经用户同意重新 RAM 启动 `cd88bm` 并解码 `kern.unixnu_prev_log`（`4,395,008` B `SHPREV01`），`msgbuf` 截至 `[1466.361088]` 为止 **`0` `[adreno fault-irq]` / `0` SMMU 错 / `0` recovery / `0` panic**（在下一轮 2 s `BootLog` UFS 刷盘前即整机复位）。**A740 HW-VSC 继续严格锁定默认 OFF**。
  4. **非 VSC 安全 A/B 与供电/热浸复盘（`UserSettings.json` 已恢复为 `1524×1016` 且 `cmp OK`）**：
     - **供电条件勘误与说明**：`Run 0` 至 `Exp 2` 全程平板接在**笔记本 USB-A 口慢充**（`5V` 输入低于 2077 ~15W 负载，系统实测显示 `46% -> 45% -> 44%; AC attached; not charging`，并非 90W 快充）；`Run 1`（`15.97 FPS`）/ `Run 1B`（`15.06 FPS`, `benchmark_2026-12-08_23-47-40`, `therm_cap +1,509`）/ `Exp 1` / `Exp 2` 的 `therm_cap` 爬升源于**连续零冷却 3D 热浸 + 低电压电池放电内阻发热 + `Run 1/1B` 期间后台 `DeveloperStorageExtension`（91.8% CPU）与 `ApplicationsStorageExtension`（70.5% CPU）抢占**。随后已切接 **65W 小米 MiPPS 快充**（`svid=2717, watts=65, ma=11091 mA, temp=40.2 °C`，`45%` 充电中）。
     - **`Exp 1`（`prefer_gmem_novsc`: `PREFER_GMEM_1X=1 DISABLE_HW_VSC=1`, `benchmark_2026-12-08_23-50-46`）**：`13.84 Avg FPS`（`P50=68.09 ms`）；`P0-1`（`total=143.55 ms`, `gmem=86.58 ms`）**决定性证实**：A740 GMEM 仅 `3 MiB`，在**无 HW-VSC** 时将 `512×384 mrt=3/4`（`2 tiles`）强塞 GMEM 反而比 `SYSMEM` **慢 `1.59×..2.37×`**（`4.66 -> 11.05 ms`, `3.80 -> 6.05 ms`, `1.25 -> 1.99 ms`），无 VSC 时必须留在 SYSMEM；
     - **`Exp 2`（`p22_preamble_consts`: `NM_AIR_ENABLE_A740_PREAMBLE_CONSTS=1 DISABLE_HW_VSC=1`, `benchmark_2026-12-08_23-54-10`）**：**首次 `v35-a740pre` 冷编译**叠加最严重热浸（`therm_cap +2,108`）仍跑出 `14.06 Avg FPS`（胜热缓存 `Exp 1` `13.84`），全程 **`0` fault / `0` recovery / `0` 复位**；`P0-1`（`total=63.73 ms`, `gmem=6.38 ms`, `sys=14.66 ms`, `cs=31.40 ms`, `other=11.29 ms`）显示 `512×384 mrt=3` 单 draw 耗时降 **`-19.1%`**（`4.98 -> 4.03 us/draw`）、`#15` 光照 pass 由 `1,083.6 -> 138.4 us`，且 **`v35-a740pre` 着色器缓存已在平板落盘预热**。
  5. **主线 A 一期热态四连测（2026-12-09 16:31–16:44，65W 充至 `90–91%`、`smart_chg` 全程自动旁路 `fcc=0, bus_current=0/0`、`P3-3 mem_bcm tier=1` 全程生效、零 `P0-1` fence 停顿、`UserSettings.json` 退出恢复 `1524×1016` `cmp OK`）**：
     - **`A1_v35_base`**（`early_preamble=0, P2-2=0`, 热缓存, `bat 37.8->38.1->39.2 °C`, `d1=1920 / d2=2342`, `benchmark_2026-12-09_00-31-26`）：**`15.96 Avg FPS`**（`Min/Max 9.90/24.76`, `P50/P95/P99 59.49/100.99/127.70 ms`, `1%Low 6.91`, 8 切片 `[15.0, 15.2, 19.8, 21.0, 18.0, 11.6, 11.4, 15.7]`）；
     - **`A2_p22_preconst`**（`early_preamble=0, P2-2=1`, 热缓存, `bat 39.3->39.4->40.2 °C`, **`d1=1286 / d2=1708`**, `gold_shed=0`, `benchmark_2026-12-09_00-34-41`）：**`15.17 Avg FPS`**（`Min/Max 9.83/23.92`, `P50/P95/P99 63.30/101.75/135.52 ms`, `1%Low 6.34`, 8 切片 `[14.1, 14.6, 18.8, 20.2, 17.0, 11.3, 10.4, 14.9]`）；
     - **`A3_ep1_pass1`**（`early_preamble=1, P2-2=0`, 首次 `-a740ep` 冷编译, `bat 39.9->40.0->40.6 °C`, `d1=1171 / d2=1593`, `benchmark_2026-12-09_00-38-54`）：`13.94 Avg FPS`（`P50 65.80 ms`）；
     - **`A3_ep1_warm`**（`early_preamble=1, P2-2=0`, 热缓存, `bat 40.5->40.4->40.9 °C`, **`d1=1286 / d2=1708`**, `gold_shed=1` post, `benchmark_2026-12-09_00-42-21`）：**`14.84 Avg FPS`**（`Min/Max 9.34/23.29`, `P50/P95/P99 64.22/107.04/130.63 ms`, `1%Low 6.88`, 8 切片 `[14.1, 14.2, 18.4, 19.9, 16.2, 10.9, 10.3, 14.8]`）；
     - **结论（如实，单次样本）**：① 同热态/同 LMh 频点（MID 采样 `d1=1286 / d2=1708`）下，`A2_p22_preconst`（`15.17`）8 切片全部高于 `A3_ep1_warm`（`14.84`），`+0.33 FPS（+2.2%）`——说明 `v35` 关闭 `early_preamble` 相对 `ep=1` 没有回退；**但 `P2-2` 相对 `A1` 基线的净收益未证实**（`A1` `15.96` > `A2` `15.17`，而 `A1` 跑在更凉的电池与更高的 `d1/d2=1920/2342` 上，两者不可比；`P2-2` 继续默认 OFF，待冷机锁旁路复测）；② 四轮均在 benchmark 结束写完 `summary.json` 后退出时 `SIGSEGV`/`SIGABRT`（与历次一致的退出期崩溃，不影响成绩）；③ 暴露 `smart_chg` 冷却期回充混杂——60 s 冷却期 GPU 降到 `<70 °C` 后 `smart_chg` 自动恢复了 `3.4–3.5 A` 充电，把刚 65W 快充完的 `37.8 °C` 电池逐轮加热至 `40.9 °C`，触发硬件 LMh 将 `d1/d2` 由 `1920/2342` 压至 `1286/1708`（单热浸即吃掉 ~1.5–2.5 FPS）；后续应在 `ThermalPolicy.h` 为自动旁路补 `bat_temp` 滞回保护（如电池 `>= 38 °C` 维持旁路直至 `< 36 °C`），且同温冷机对比 `A1` vs `A2` 时须先用 `kern.unixnu_charge_limit` 锁住冷却期不回充。
  6. **主线 A 凉机零温控 A-B-A 三连测（2026-12-09 17:53–18:02，未插电 `87%->84%`、`bat 28.9->32.8 °C`、三轮全程 `therm_cap Δ=+0`、`gpu_busy=92%`、`L8 680 MHz` 100%、`mem_bcm tier=1`、90 s 冷却、全程开 `NATIVE_METAL_LOG_BLIT_STATS=1`、`UserSettings.json` 恢复 `1524×1016` `cmp OK`）——`cd88bm` 创 `sheng` 历史新高 `18.38 Avg FPS`！**：
     - **`A1_v35_cool1`**（默认 `v35, P2-2=0`, `bat 28.9 °C`, MID `gpu 81.6 / cpu7 88.4 °C`, `d1=2188 / d2=2592`, `benchmark_2026-12-09_01-53-24`）：**`18.38 Avg FPS`**（**历史新高！**`+0.67 FPS / +3.8%` vs `cd88bk` `17.71`）、**`Min/Max 12.39/28.72`**、**`P50/P95/P99 52.83/80.74/99.80 ms`**（首次 `P99 < 100 ms`！）、**`1% Low 8.49`**（`+24.7%` vs `cd88bk` `6.81`）、`Max Spike 159.57 ms`、`1,228` 帧 / `66.83 s`，8 切片 `[15.9, 15.7, 21.0, 24.2, 23.3, 15.1, 12.9, 18.9]`；
     - **`A2_p22_cool`**（`P2-2=1`, `bat 28.9 °C`, MID `gpu 83.2 / cpu7 92.7 °C`, `d1=2054 / d2=2476`, `benchmark_2026-12-09_01-57-02`）：**`18.03 Avg FPS`**（`Min/Max 11.71/27.83`, `P50/P95/P99 53.48/85.39/109.85 ms`, `1% Low 8.23`, `1,217` 帧 / `67.51 s`, 8 切片 `[15.6, 15.6, 21.1, 23.6, 22.6, 14.4, 12.4, 18.9]`）；
     - **`A1_v35_cool2`**（重复 `A1`, `bat 32.8 °C`, MID `gpu 85.2 / cpu7 94.3 °C`, `d1=1920 / d2=2342`, `benchmark_2026-12-09_02-00-42`）：**`18.02 Avg FPS`**（`Min/Max 11.69/28.16`, `P50/P95/P99 53.08/85.56/119.38 ms`, `1% Low 7.39`, `1,221` 帧 / `67.76 s`, 8 切片 `[16.5, 16.2, 21.7, 23.7, 22.1, 13.6, 12.3, 18.3]`）；
     - **A-B-A 决定性判定**：`A1` 夹逼均值 `18.20 FPS`（P50 `52.96 ms`）略高于 `A2_p22_cool` `18.03 FPS`（`-0.17 FPS / -0.9%`，P50 `53.48 ms`）→ **`P2-2`（`NM_AIR_ENABLE_A740_PREAMBLE_CONSTS`）正式定论在 A740 上保持默认 OFF**；同时证实 `cd88bm`（`P3-3 mem_bcm tier=1` + `v35` `early_preamble=0`）相对 `cd88bk` 实现 **`+0.67 FPS` 净提速与 `+24.7%` 1% Low 提升**！
     - **`[NM-BLIT]` 抓获 `6.65 ms/帧` `other` 热点铁证**：单次 67 s benchmark 内触发 **`CopyBuf CP: 251,500 次 / 423.0 MB（unaligned=120.9 MB，302 MB 为 <64 KiB 对齐拷贝）| A2D: 4,000 次 / 1,255.7 MB`** 以及 **`B2T/T2B CP: 100,869–102,000 次 / 302.9–447.4 MB | A2D: 37,600–37,897 次 / 2,871.8–3,071.9 MB`**——折合**每帧 ~205 次 `CopyBuf CP` + ~83 次 `B2T/T2B CP` = ~288 次慢速 `CP_MEMCPY`/`CP_MEM_TO_MEM` + 双 `WFI` + 全 L2 UCHE 清空（`CACHE_INVALIDATE7`）**！源码实核 `emitter.cpp:6541-6615` 的 `B2T/T2B CP` 路径**完全没有 `prev/next` 合并**，每次调用均独立发 `WFI -> WAIT_MEM_WRITES -> CP_MEMCPY -> WAIT_MEM_WRITES -> CACHE_INVALIDATE7 -> WFI`。
- **主线 A 二期首版已合入 `NativeMetal` 并构建离线审计 PASS（`cd88bn-emptyelide-prof-on`，2026-12-09 17:48；Not run on hardware yet）**：
  - **`NativeMetal`（`local/integration-20261202-2077 @ db99585d36dabe6cff95f9ba24500181822b8048`，零 AI 署名；未 push）**：4 文件 `+425/-6`（`cpp/pm4-a740/{include/pm4_a740/pm4_a740_cabi.h,src/emitter.cpp,tests/pm4_a740_test.cpp}`、`rust/native-metal-v2-ffi/src/lib.rs`）——① 多 tile 空 GMEM `LOAD+STORE`/`DONT_CARE` pass 消除（`NATIVE_METAL_DISABLE_EMPTY_PASS_ELIDE=1` 可回退）；② A740 0-draw 多 tile 含 LINEAR 存储目标的 clear-only pass 早降级 SYSMEM A2D 清屏（`NATIVE_METAL_DISABLE_ZERO_DRAW_SYSMEM=1` 可回退）；③ `P0-1` 剖析器新增 `BLIT`（`kind=4`，7 类 blit opcode + 大小/`UNALIGN64`）与 `CS_IND`（`kind=5`，`SCRATCH_M2M`）独立分桶；主机全量测试 PASS（`verify_mesa_pin` 11/11、`verify_schemas` 4/34、`backend-xnu-adreno + metal-plan` 68/68、`cargo check --features host-mock`、`pm4_a740_test` FastSync ON/OFF ASan/UBSan `-Werror` 含新增 4 项单测）。
  - **仅 payload 测试镜像 `cd88bn-emptyelide-prof-on`（复用 `cd88bm` 内核 `7273fedd…`，`__TEXT` 增量 `0 B`，离线审计 ALL PASS）**：启动镜像 `UniXNU/out/flash/boot-v4-payload.bigwin-cd88bn-emptyelide-prof-on.img`（`210,907,136` B，SHA-256 **`2d12de3dd39e2767111c25130499d1fb84f5103031999ed111e0ce9b73bfc414`**，`bootimg-contents.py` PASS）；载荷 `payload.cd88bn-emptyelide-prof-on.img`（`209,715,200` B，SHA-256 `c3a2a272c9ceab6ec508b2b2bb434ddab5de843aa8761a8a8ef0f962259fe750`，`awdl=1`）；驱动 `driver_rev=db99585d36da`、`signed_executable_sha256=7499ce180a18258aae8cdf414de27a4dfe967ac80d51d311625d686ee077187d`、`cdhash=e7515f74180d5657aa557643068b034a4560c899` 已核验写入 `kernel.macho.trustcache`（`451,820` B），沿用 308 份 `v35` AIR 种子（零重编缓存）；溯源 `UniXNU/out/provenance/cd88bn-emptyelide-prof-on{,-images}.json`；OS DMG 已卸载。
- **下一步（直冲 20+ FPS 的高确定性非 VSC 路径）**：
  1. **待用户同意后仅内存启动 `cd88bn-emptyelide-prof-on`**（或在本地先叠加 BLIT 优化再一并打包）：用 `cd88bn` 新版 `P0-1`（`BLIT`/`CS_IND` 分桶）直接量化空 pass 消除收益并精确拆出 `205/帧 CopyBuf CP` + `83/帧 B2T/T2B CP` 的微秒占比；
  2. **BLIT 暴击优化（目标再抢 `2–4 ms/帧`，推过 `20+ FPS`！）**：合并 `B2T/T2B CP` 与 `CopyBuf CP` / `FillBuf` 连续 `CP_MEMCPY` 批次（去掉每次调用的冗余 `WFI` + 全 L2 UCHE `CACHE_INVALIDATE7`！），并将对齐 `<64 KiB` 的 `CopyBuf` 视实测下调 `A2D` 阈值或推迟 UCHE 失效至下一次着色器读屏障；并顺手给 `UniXNU-sheng` `smart_chg` 补 `bat_temp` 冷却期滞回保护。当前本地提交均未 push。

### 0-cd88bl. A740 HW-VSC 静默硬复位三项 PM4-Only 根因修复 + 测试镜像 `cd88bl-a740-vscfix-on` / `preempt0` 实机排查（2026-12-09 13:42；`preempt0` Test 1 仍于 ~6 s 3D 静默复位，已排清 6 项假设并切回稳态 `cd88bk`）

- **A740 (`0x43050a01`, `a7xx_gen2`) HW-VSC 静默硬复位深度审计结论（对照 Mesa `85fda3b36405` 与 `Adreno740`/`GpuPowerProbe`）**：
  1. **头号根因（`SP_PS_CNTL_0.EARLYPREAMBLE=1` + `BINNING_PASS` 绑定 FS SDS + 剔除绘制 A7xx 硬件缺陷）**：`air_to_nir_cabi.cpp` 仅对 A750 关闭 `has_early_preamble`，A740 编译出的 FS 携带 `EARLYPREAMBLE=1`；`emitter.cpp` 在 `BINNING_PASS`（`CP_SET_MODE=1`）仍绑定 VS+FS 合并 SDS 并开启 `SP_PS_CONFIG.enabled=true`（而 FS bindless slot 1/常量均跳过），且在 `USE_VISIBILITY` 剔除绘制时撞上 Mesa `tu_cmd_buffer.cc:2307-2324` 记录的 A7xx 硬件 bug（跳过的绘制仍可能执行上一绘制的 FS early preamble）；
  2. **并列根因（`emit_gmem_pass_epilogue` 状态残留 + L1 `SKIP_SAVE_RESTORE` 缺 `BIN_PREAMBLE`）**：`emit_gmem_pass_epilogue` 退出时留下 `CP_SET_VISIBILITY_OVERRIDE=0` 与 `RM6_BIN_RENDER_END`（未恢复 `1` 与 `RM6_DIRECT_RENDER`），且双环 `gpu-preempt=1` 下 `priority=2/3` 仍可触发缺 `BIN_PREAMBLE` 的 L1 抢占；
  3. **可证 bug（`BINNING_PASS` 内部 `WAIT_FENCE` 发 `CACHE_INVALIDATE7`）**：`emitter.cpp:1921` 在 `VSC_BINNING_START..END` 内无 `CACHE_CLEAN` 直接 `CACHE_INVALIDATE7`，丢弃 UCHE 中尚未落盘的 VSC 可见性流数据；同时查明 `gpuIrq()`/`hangCheck()` 同步 `gpuRd()` 在 GX AHB/NOC 锁死时挂起 CPU 致 ~4.6 s 后硬件看门狗静默复位。
- **已合入本地的修复提交（零 AI 署名；未 push；未开 PR；`@verifier` 复核全通过）**：
  - **`NativeMetal`（`local/integration-20261202-2077 @ 71328d6bc241b665f652c18cce768cdb1d10ef47`）**：5 文件 `+966/-13`（`cpp/pm4-a740/{include/pm4_a740/ib_writer.hpp,src/{gmem_a740,sysmem_3d,emitter}.cpp,tests/pm4_a740_test.cpp}`，`cpp/air-to-nir/` 零改动，完整保留 308/308 `v34` `.nmir3` 种子；**`hw_vsc_disabled(A740)` 继续保持默认 `true` 直至实机验证通过**）——
    1. **Fix #1（VS-Only `BINNING_PASS` + Culled-Draw Early-Preamble 防护）**：`emit_gmem_binning_pass_begin` 清零 `SP_PS_CNTL_0`/`SP_PS_CONFIG`/`SP_PS_CONST_CONFIG`；新增 `emit_render_pipeline_state_binning_vs_only()` 仅发 VS/VPC/PC/VFD/GRAS/LRZ 状态（零 FS/SDS）；`emit_gmem_binning_pass_end`、`emit_gmem_tile_begin` 及 VSC GMEM tile 回放每次 `CP_SET_DRAW_STATE(group=0)` 前均内联写 `SP_PS_CNTL_0=0`（剔除绘制安全关闭 early preamble，可见绘制照常从延迟 SDS 加载真实 `SP_PS_CNTL_0`）；
    2. **Fix #2（`emit_gmem_pass_epilogue`）**：末尾恢复 `CP_SET_VISIBILITY_OVERRIDE(1)` 与 `CP_SET_MARKER(RM6_DIRECT_RENDER, USES_GMEM=0)`；
    3. **Fix #3（`BINNING_PASS` 栅栏跳过）**：`pstate.binning_only` 时跳过 `NM_CMD_WAIT_FENCE`/`SIGNAL_FENCE`（杜绝 `VSC_BINNING_START..END` 内 `CACHE_INVALIDATE7`）。
  - **`UniXNU`（`main @ a5b2db21cd543b899e81880e5a39d323a4bf37f1`）** 与 **`UniXNU-sheng`（`main @ 04650b479a8715a277a13fd6b48efd5400a572f6`）**：零变动，直接复用 `cd88bk` 已验证 XNU 内核。
- **主机验证结果（`@verifier` 独立复核全通过）**：`verify_mesa_pin.py`（11/11）、`verify_schemas.py`（4/34）、`cargo test -p backend-xnu-adreno -p metal-plan --lib`（21+47=68/68）、`pm4_a740_test`（ASan/UBSan `-Werror`，FastSync ON/OFF，含新增 `test_vsc_binning_vs_only_earlypreamble_epilogue_and_fence`）、`arm64e -fno-exceptions -fno-rtti -Werror` 0 禁用 stub 全部 **PASS**。
- **仅更新 payload 的测试启动镜像 `cd88bl-a740-vscfix-on`（及伴随单环测试镜像）离线审计 ALL PASS（2026-12-09 13:26；单环伴随镜像已完成实机 Test 1）**：
  - **主启动镜像（默认 `gpu-preempt=1`，`awdl-on.args`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bl-a740-vscfix-on.img`（`210,907,136` B，SHA-256 **`f25258cc22226d2c4688ee06af3980cb9956b5ae13f7e1d7654356664114f9db`**，`v4`，UEFI kernel `1,185,465` B SHA-256 `e8c690a19beefe64a09f11e636be65fcdf4b59122b2f8472f5c70c00cdf1a1dc`，`signature 0`）；载荷 `payload.cd88bl-a740-vscfix-on.img`（`209,715,200` B，SHA-256 **`d3f465a14b402fa8f0035adc3e464e0a0982067b3c76de7bcc061feb4289f35a`**；只读基线 `payload.cd88bl-a740-vscfix-on-base.img` SHA-256 `80a4a93a766c2018bdfdacab02b18202c54f1be53a92a0556e8d15f7003eb7e5`）；
  - **单环伴随测试镜像（仅 ramdisk `unixnu.toml` 追加 `+gpu-preempt=0`，行长 `913 B <= 994 B`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bl-a740-vscfix-preempt0.img`（`210,907,136` B，SHA-256 **`7c0288c9e62f7b7318f3774624ddd3eec0b661b150e7354abbb8234f1c334306`**；载荷 `payload.cd88bl-a740-vscfix-preempt0.img` SHA-256 `c673eebb550f305da28c5db7b0853b55f16420f5b75ddb0a955451a92e9d33b0`；`bootimg-contents.py` PASS）；
  - **XNU 内核（直接复用 `cd88bk`，未重编）**：`143,949,824` B，未封签 SHA-256 `ac41705fa61d73d3b7b72e540055b99dbf4cc187844804128d3b94d08d9312fd`，载荷内封签后 SHA-256 `79731b32040398a1a5a6beff105a00e2867f0f8274b7c2ab112f7f9ddce63ee6`（与 `cd88bk` 逐字节一致）；`com.apple.kernel` 非代码 `__TEXT` = `1,930,638` B（`0x1d758e`），余量 **`+14,962 B`**；
  - **构建日志与溯源**：`UniXNU/out/build-logs/cd88bl-a740-vscfix-on-payload-build.log`（`exit=0`）；`UniXNU/out/provenance/cd88bl-a740-vscfix-on{,-images}.json`；
  - **离线审计 ALL PASS**：`bootimg-contents.py` PASS；主镜像 `unixnu.toml`（`theme="oc-like"`，`890 B / 899 B <= 994 B`）与 `scripts/baselines/awdl-on.args` 逐字节一致；`kernel.macho.trustcache` `valid_like_the_loader` PASS（`451,820` B，SHA-256 `faa8dc352e0c3a20f009c97b4c25833f9cff5f764c18d01437b1a36c9c28b0ab`，`[18568, 144, 87, 22]`，18,818 唯一升序 hash）；`NGPUADD2`（`412` 项，`17,709,304` B，SHA-256 `fab5459fd8fc78ed97afd89c44b7b2f55bd1219c431c515f029bc1348a844ae9`）与 `cd88bk` 逐项对比 **`409` 项逐字节未变（含 308/308 `v34` `.nmir3` 种子与 `libunixnu_music_bridge.dylib` `b65faf62…`）**，仅变更 `NativeAdrenoMetal.bundle` 3 文件；**22/22 Mach-O** `codesign --verify --strict` PASS 且命中 `trustcache`（`missing=0`）；新 `NativeAdrenoMetal` `driver_rev=71328d6bc241`、`cdhash=253ec74df41c74418dc01f93a87d04c245bc8043`、`signed_executable_sha256=31464eef53b464af91ad9b156194390daeb81cfd06c226c71162766257ed0cd0`（与 `bundle-receipt.json` 一致，0 禁用 stub）；OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载。
- **实机验证结果（2026-12-09，RAM 启动 `cd88bl-a740-vscfix-preempt0`）**：
  - **Test 1（单进程零混杂：`driver_rev=71328d6bc241`, `gpu-preempt=0`, `pkill -9` 核实 `0` 旧 2077 进程, `NATIVE_METAL_DISABLE_HW_VSC=0 NATIVE_METAL_DISABLE_GMEM_LRZ=1`, `gpu=85.6 °C`, `therm_cap=0`, `[gpu llcc] fail=0`, `4014 mV`）**：加载阶段（`t=0..30s`）正常，进入 3D 约 ~6 s（`t=35s`, `gmem 52 -> 726`, `obs+28,482`, `r0=+2,414/r1=0`, `bo 2,957 MiB`）后于 `t=35–40s` 再次触发同类零 panic 静默 SoC 硬复位（Tests 2/3 按守卫跳过）。
  - **决定性二分排除结论**：4/4 次 A740 HW-VSC 实测（`cd88bf`、`cd88bk` 8 MiB、`cd88bk` 32 MiB、`cd88bl` `preempt0` + 3 项 PM4 修复）全部静默硬复位，而 0/8+ 次非 HW-VSC 2077 运行曾复位——**已确凿排除** `gpu-preempt=1/2` L1 抢占、`GMEM+VSC HW LRZ`、双进程争抢、`vsc_bo` 尺寸与提前释放、PM4 VS-only binning / epilogue / mid-pass fence 以及温控/供电压力作为充分根因。**A740 HW-VSC 继续严格锁定默认关闭**；平板已批准 RAM 启动切回稳态 **`cd88bk-antilmh-vscprep-on`**（`17.71 FPS` 纪录），进桌面后恢复 `UserSettings.json.bak-bl`（`1524×1016`）。
- **下一步**：① 若继续深挖 A740 HW-VSC：先补非阻塞 `gpuRd`/GPU-IRQ 可观测性与最小 1-tri/2-tile VSC 冒烟（Exp 2A），测试编译期 `has_early_preamble=false`（`v35` 重编）并复核 `71328d6b` VS-only binning 提前触发退化；② 或保持 A740 HW-VSC 锁定关闭，直接转入 Wave 3 稳态收益项（修复 `mem_bcm` 热态仍留 `tier=2`、`P2-2` 独立开关 + A740 `has_early_preamble=false`、修补 `record-build-provenance.py:159` 读取实检出 `Adreno740` SHA、以及纯 FairPlay 稳态收口后归档/移除 Widevine EME）。当前本地提交均未 push。

### 0-cd88bk. Wave 1 `P3-2` 防 LMh 软顶 + `946d6db` `>=60% / 80→70 °C` 旁路 + Wave 2 `H2` VSC BO 加固 + `P2-1` 可选 `a740_gmem_clear_ubwc` + 测试镜像 `cd88bk-antilmh-vscprep-on` 实机验证 PASS（2026-12-09 12:58；已 RAM 启动，2077 创 `17.71 FPS` 新纪录、A740 HW-VSC 锁定默认关闭）

- **上游与架构只读审计结论（2026-12-09，对接 [`2026-12-09-sheng-a740-aaa-20fps-perf-design.md`](docs/superpowers/specs/2026-12-09-sheng-a740-aaa-20fps-perf-design.md)）**：
  1. **`UniXNU` PR `#348`（`MERGED @ 5ab47f07b714`）核对**：13/13 份 XNU 补丁已全部存在并编入本机 `xnu-patches.list`（0 缺失；本机 `xnuconfig-macos-idle-compressor.patch` 更优，保留 12 GiB 50% 零 swap 上限）。
  2. **Provenance `Adreno740` SHA 偏差根因（`3f458383` vs `2e7fcc3`）**：`UniXNU/local-tools/record-build-provenance.py:159` 顶层 `components` 静态读取 `components.toml` 固定 revision，而 `repositories.core.submodules` 已正确记录实际子模块 `2e7fcc3`。
  3. **Mesa `85fda3b36405` A740 (`a7xx_gen2`) 可行性核实**：① 5 项 HW-VSC 核查确认 4-dw `CP_SET_BIN_DATA5_OFFSET`、`CP_SET_PSEUDO_REG`、`REG_A7XX_VSC_UNKNOWN_0D08`、`binning_only` FS 状态与 `0x26` LRZ flush 均洁净，同时修补 2 处真实 `vsc_bo` 缺陷（见下）；② `P2-2` (`load_shader_consts_via_preamble`) 在 A740 仅可作为后续独立开关实验且须同步关闭 `has_early_preamble`；③ `P2-4` (`has_alias_rt`) 为 `a7xx_gen3` (A750) 专属指令，A740 不可用。
  4. **Wave 3 `P3-3`（`mem_bcm` 中间档）评估延后**：`thermal_level >= 1` 与 `gameKneeActive` 已将 CPU `mem_bcm` 钳在 Tier 1（`34.4 GB/s`），待 Wave 0 实机复核 `kern.unixnu_cpufreq` `mem_bcm` 实时投票后再定。
- **已合入本地的修复提交（零 AI 署名；未 push；未开 PR；`@verifier` 复核全通过）**：
  - **`UniXNU-sheng`（`main @ 04650b479a8715a277a13fd6b48efd5400a572f6`）**：含 `946d6db`（PMIC 自动高温充电旁路门槛优化为 `SoC >= 60%` / `80→70 °C` 滞回）与新增 Wave 1 `P3-2`（4 文件 `+156/-14`，`package/{ThermalPolicy.h,CpuFreqProbe.cpp}` + 主机测试，非代码 `__TEXT` 增量 **`0 B`**）——新增与 `gameKneeActive` 解耦的 `sheng_anti_lmh_cap_khz()`，在 `renderFraming && gpu_busy_pm >= 500 && pHotMc >= 86 °C` 时启用 3 阶平滑 `VDD_APC1` 软顶（`d2`: `2515.2 / 2323.2 / 2092.8 MHz`，`d1`: `2188.8 / 2054.4 / 1920.0 MHz` 对应 `86 / 90 / 94 °C`，同步阻断 `d>0` turbo 并设 `thermalUrgent`），不触碰纯 CPU、1T Minecraft、桌面突发、`HID_FULL`、LPM、熄屏与 `d0`，支持 `cpufreq-anti-lmh=0` 回退（`CF_RO_CONST`）。
  - **`NativeMetal`（`local/integration-20261202-2077 @ 5dc45a85a3cd452a417172aef4f7eda2b8874626`）**：7 文件 `+629/-37`（`cpp/pm4-a740/` + `rust/native-metal-v2-ffi/src/lib.rs`，`cpp/air-to-nir/` 零改动，复用 `v34` 308 种子）——
    - **Wave 2 `H2` VSC BO 加固**：新增 `VscCommitPin` RAII 守卫与 `pending_vsc_bo_frees` 延迟释放队列（根治 `as_gen` 切换时提前 `free_bo` 风险），并新增可选 `NATIVE_METAL_VSC_BO_MB`（`8..64 MiB`，默认 `8 MiB` 逐位一致，按比例缩放 prim/draw pitch）供零重编 Wave 2 Exp 2B 排查；**A740 HW-VSC 与 GMEM+VSC HW LRZ 继续默认严格关闭**；
    - **Wave 1 `P2-1` 可选 `a740_gmem_clear_ubwc`**：新增 `NATIVE_METAL_ENABLE_A740_GMEM_CLEAR_UBWC=1`（默认 `0` 关闭，Wave 0 默认路由逐位一致），覆盖 A740 Clear+Store UBWC4/TILED6_3 且无存储 LINEAR 颜色目标的 `(tiles <= 4 || draws <= 8)` pass 供零重编 Wave 1 A/B。
  - **`UniXNU`（`main @ a5b2db21cd543b899e81880e5a39d323a4bf37f1`）**：零变动（完整保留 `cd88bi` Phase B FairPlay + Widevine EME 回退）。
- **主机验证结果（`@verifier` 独立复核全通过）**：
  - `UniXNU-sheng`：全部 7 套主机 ASan/UBSan 套件 PASS（`check-gpu-dcvs-policy-host.py`、`check-thermal-policy-host.py`、`check-cpufreq-snapshot-host.py` 21/21 含 `game-knee-policy: 230`、`check-battery-host.py` 16,073+25、`check-gpu-power-host.py`、`check-power-policy-host.py` 8,440+44、`check-log-formats.py` 119/119）；
  - `NativeMetal`：`verify_mesa_pin.py`（11/11）、`verify_schemas.py`（4/34）、`backend-xnu-adreno + metal-plan`（21+47=68/68）、`native-metal-v2-ffi --features host-mock`（34 PASS 含新 `test_vsc_bo_commit_pin_deferred_free_and_size_override`，3 项为既有 PR #69/#70 漂移）、`pm4_a740_test`（ASan/UBSan `-Werror`，FastSync ON/OFF 含新增 `2b`/`2c`）、`run_objc_tests.py` 5/5 定向套件及 arm64e `-fno-exceptions` 0 禁用 stub 全部 **PASS**。
- **测试启动镜像 `cd88bk-antilmh-vscprep-on` 已完整重编内核与载荷并通过全量离线审计（2026-12-09 10:36；已 RAM 启动并完成 Wave 0/1/2 实机实测）**：
  - **启动镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bk-antilmh-vscprep-on.img`（`210,907,136` B，SHA-256 **`a3f374305236aee19f6a28743d56c60cec014e567f15e47f3dcc0e9504698ef5`**，`v4`，UEFI kernel `1,185,465` B SHA-256 `e8c690a19beefe64a09f11e636be65fcdf4b59122b2f8472f5c70c00cdf1a1dc`，`signature 0`）；
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88bk-antilmh-vscprep-on.img`（`209,715,200` B，SHA-256 **`65a004fd11ce56726de566584103c401099d6e0e82631e109b9c00323634dc38`**；只读基线 `payload.cd88bk-antilmh-vscprep-on-base.img` SHA-256 `ec7cbb23423e068322bc0b04357c7746ccde9c158e7ed775a59fb084527381f7`）；
  - **XNU 内核（完整重编）**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/kernel/kernel.macho`（`143,949,824` B，未封签 SHA-256 `ac41705fa61d73d3b7b72e540055b99dbf4cc187844804128d3b94d08d9312fd`，载荷内封签后 SHA-256 `79731b32040398a1a5a6beff105a00e2867f0f8274b7c2ab112f7f9ddce63ee6`）；`com.apple.kernel` 非代码 `__TEXT` = `1,930,638` B（`0x1d758e`），余量 **`+14,962 B`**（较 `cd88bj` **0 B 增量**）；已核验新编 `CpuFreqProbe.o`（`349,968` B）/`GpuPowerProbe.o`（`717,536` B）/`ShengBattery.o`（`401,456` B）/`BootWatchdogPolicy.o`（`82,000` B）及封签内外 12 项关键二进制字符串（`cpufreq-anti-lmh`、`battery-thermal-bypass`、`gop-timed-present=1`、`gpu-llcc`、`gpu-dcvs-cpuss-cap`、`cpufreq-game-knee`、`[gpu llcc]`、`gpu-dcvs-hid-boost`、`cpufreq-d0-hid-boost`、`locationd-state-fix`、`OS_ACTIVITY_MODE=off`、`/usr/libexec/locationd`）全部就位；
  - **构建日志与溯源**：`UniXNU/out/build-logs/cd88bk-antilmh-vscprep-on-{kernel,payload}-build.log`（均 `exit=0`）；`UniXNU/out/provenance/cd88bk-antilmh-vscprep-on{,-images}.json`；
  - **离线审计 ALL PASS**：
    - `bootimg-contents.py` PASS（ramdisk 与 `payload.cd88bk-antilmh-vscprep-on.img` 逐字节一致）；
    - `unixnu.toml`：`theme="oc-like"`，`args`（`890 B` / 配置行 `899 B <= 994 B`，`audio=4`、`awdl=1`，无 `data-reset`/`audio=12`）与 `scripts/baselines/awdl-on.args` 逐字节一致；
    - `kernel.macho.trustcache`：`valid_like_the_loader` PASS（`451,820` B，SHA-256 `7081b03ec8a624cdb04f3fc189f7a7a95c5817fd125c2e6fe225b218145fb074`，4 个 v2 模块 `[18568, 144, 87, 22]`，18,818 条唯一严格升序 hash）；
    - `NGPUADD2`（`kernel.macho.gpuaddon`，`412` 项，`17,707,664` B，SHA-256 `6d1d564c2e46de0baee5c31184245b908681bd2f0a05e17e29ed8c8e7e543ab4`）：与 `cd88bj` 逐项对比共 **`409` 项逐字节未变（含 308/308 `v34` `.nmir3` 种子与 `libunixnu_music_bridge.dylib` 完整复用）**，**仅变更 `NativeAdrenoMetal.bundle` 内 3 个文件**（`NativeAdrenoMetal` `90d358df1b1a -> 793052fb13ec`、`gpu-build.json` `4089c52e7614 -> 874a31204c61`、`CodeResources` `ddfb447ff2e9 -> 1bc8f98ef380`）；**22/22 Mach-O** `codesign --verify --strict` PASS 且 **22/22** 命中 `trustcache`（`missing=0`）：
      - `NativeAdrenoMetal`：`driver_rev=5dc45a85a3cd`、`cdhash=91dcaa3114bfe2acfc5aaf2bf9a09d21c23eec13`、`signed_executable_sha256=793052fb13ec310ab1bf5d63e20af79d97c136a34283abefe1a0340c26dedc24`（与 `bundle-receipt.json` 严格一致，`objc_sync_imports=0`、`objc_msgsend_stubs=0`、`cxx_objc_personality_imports=0`）；
      - `308/308` `v34` `.nmir3` 种子（`air_cache_tar_sha256=771cd7c743fc969756cc9919236ccf8a02d6018b49b34aaa64ab7b07a801ff10`，头校验 `magic=0x43414d4e`、`fmt=11`、`cabi=5`、`chip=0x43050a01`）、`libunixnu_music_bridge.dylib`（`b65faf62…`）、`ShengAudio.driver`（`e1aadd7a…`）、`unixnu-corefp-helper`（`7efdb999…`）、`sheng-session-restorer`（`203d1df3…`）、`org.unixnu.icon-cache.generation.plist` 均与 `cd88bj` 逐字节一致；
    - OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载（`mount | grep -i unixnu-os` 为空）。
- **实机验证结果（2026-12-09，`fastboot boot` RAM 启动 `cd88bk-antilmh-vscprep-on`，`product=sheng`、`current-slot=a`、`slot-retry-count:a=6`；零刷写）**：
  1. **Run 1 净基线创 `sheng` 历史新高 `17.71 Avg FPS`（Cyberpunk 2077 `1024×768`, `Custom/Low`, `FSR2 Performance`, `Fullscreen`, 热 `v34`, `benchmark_2026-12-08_18-53-21`）**：
     - **`Avg 17.71 FPS`**（`+67.5%` vs `cd85` `10.57`、`+0.9%` vs `cd88bh` `17.55`、`+6.5%` vs `cd88bi` `16.63`）、**`Min/Max 11.33 / 28.38`**、**`P50/P95/P99 53.80 / 88.27 / 118.06 ms`**、`1% Low 6.81`（P99 瞬时 `8.47`）/ `Max Spike 249.72 ms`、`1,212` 帧 / `68.43 s`，8 切片等时 `[15.8, 15.8, 21.5, 23.8, 21.7, 13.4, 11.7, 18.1]`（Slice 8 新高 `18.1`）；
     - **`gpu_busy 82.6%` 均值 / `87%` 中位 / `93%` 峰值**，GPU `L8 (680 MHz)` **`14/15`**（`tcap +30`, `cool=0`），`gold_shed=0 (0xff)` `15/15`，`[mfb e1] r0/r1 = +3,995/0`（**100% Ring 0**，零全屏抖动），`[gpu llcc] fail=0:0x0:0x0`，全程 **`0` GPU 挂起、`0` SMMU 错、`0` `nmv2-err`**。
  2. **`946d6db` `>=60% / 80→70 °C` PMIC 自动高温充电旁路端到端实机 PASS**：全部测试均按预期触发 `sheng battery: smart_chg nav 60% rb=0x2`（`fcc=0`, `auth=253c1f10`），并在 3 次退游降温至 `<70 °C` 时干净关闭 `sheng battery: smart_chg off 0% rb=0x0`（`fcc=2000`, `auth=1f00`），**70–75 °C 桌面零短弹**。
  3. **`P3-2` 平滑防 LMh 软顶实机判定**：在 Run 1（机身 `bat 34.1 °C`）显著生效——将投票稳定在 `d1=1920/2054`、`d2=2092/2227 MHz`，`d2` **0 次跌破 `1500 MHz`**（min `1593` / med `2092`），`d1` **0 次 `940 MHz` 悬崖**；但在连续热浸后的 Run 3–4（机身 `bat 36.7–37.7 °C`）硬件 LMh 仍会压低至 `1920/2092` 以下（`d1` 8–9/17 拍落至 `940–1171`、`d2` 2/17 拍落至 `1248–1363`）。
  4. **Wave 1 `P2-1` 与 `P2-3` 零重编 A/B 结论（均未达 `>=3%` 保留线）**：
     - Run 3（`P2-1`: `NATIVE_METAL_ENABLE_A740_GMEM_CLEAR_UBWC=1`，热机 `bat 36.7 °C`）：`16.07 FPS`（`10.21/25.39`, `P99 127.22 ms`），GMEM 占比仅 `+0.20 pp`（`57.85% -> 58.05%`），连前期 Slice 1–2 亦弱于 Run 1（`15.4–15.5` vs `15.8`）→ **保持默认 OFF**；
     - Run 4（`P2-3`: `NATIVE_METAL_DISABLE_SHARED_RT_UBWC=0`，热机匹配 `bat 37.7 °C` / `t_gpu=89.6 °C`）：`16.11 FPS`（较热机匹配 Run 3 仅 `+0.04 FPS / +0.25%`），且 P99（`131.41` vs `127.22 ms`）、1% Low（`6.69` vs `7.10`）与 GMEM 占比（`-1.72 pp`）均变差 → **按 `<3%` 门槛放弃**。
  5. **Wave 0 `P0-1` 逐 Pass 剖析与 `P3-3` `mem_bcm` 实时发现**：
     - Run 2 采得 3 次辅助 submit（`0.07–1.78 ms`，GMEM 65.7% / Compute 21.6% / Other 12.7%），检出 `GMEM 1024×1024 mrt=3 tiles=4 draws=1 c0=f30/LINLS ds=f250/TLS fs=24/0i84 W64`（`1.14 ms`）LINEAR Load+Store 热点；因 2077 每帧 ~80 submit，单次 `nm_prof_trigger_<pid>` 未采到重型 SYSMEM/G-buffer 主 submit（若需全帧剖析需扩展连续 N submit 采样）；
     - **`P3-3` 关键实证**：`mem_bcm` 在全部 **49/49** 活跃 3D 采样拍（以及 Exp 1A/2B 中 `thermal_level=2` 时）始终停留在 **`tier=2`（`mc0=16381 sh0=16381 acv=8`, `68.8 GB/s + ACV=8`）**，并未如预期在 `thermal_level >= 1` 时回落 Tier 1。
  6. **Wave 2 A740 HW-VSC 二分实测均触发零 panic 静默硬复位（A740 默认保持严格锁定 OFF）**：
     - **Exp 1A**（`NATIVE_METAL_DISABLE_HW_VSC=0 NATIVE_METAL_DISABLE_GMEM_LRZ=1`, 8 MiB `vsc_bo`, 100% Ring 0 + `H2` `VscCommitPin`）：持续跑完 `+75,085` 次 GPU submit（~35–40 s 3D / `+745` 帧）后于进入高几何人群广场切片（`t=75–80 s`）静默硬复位；解码 `kern.unixnu_prev_log`（`4,395,008` B `SHPREV01`）确认 **0 panic / 0 watchdog / 0 GPU hang / 0 SMMU fault / 0 overtemp**（最后日志 `[1884.555079]`）；
     - **Exp 2B**（`NATIVE_METAL_VSC_BO_MB=32` 32 MiB `vsc_bo`）：进入 3D 约 ~15 s（`t=145–150 s`）再次发生同类静默硬复位（存在 session-restorer 自动重开原 `PID=886` 伴随运行的混杂因素，双进程 `bo` 达 `4,874 MiB` / `swap 1,925 MiB`、`refused=0`）；综合 3 次 A740 HW-VSC 复位 vs 8+ 次非 VSC 零复位，指向 A740 (`a7xx_gen2`) 硬件级 VSC binning 缺陷，**A740 HW-VSC 维持默认严格关闭**；随后已干净 RAM 重启回稳态 `cd88bk-antilmh-vscprep-on`（`slot a`, `retry-count=6`）并安排恢复 `UserSettings.json.bak-w2`。
- **下一步**：① 可选低风险单进程 `Exp 1B`（`gpu-preempt=0` 隔离多环抢占）或直接转入 Wave 3 高收益稳态项：修复 `mem_bcm` 在 `thermal_level >= 1` 仍停 `tier=2` 的热预算漏洞、评估 `P2-2`（`load_shader_consts_via_preamble` 独立开关 + 强制 A740 `has_early_preamble=false`）、修补 `UniXNU/local-tools/record-build-provenance.py:159` 读取实检出 `Adreno740` 子模块 SHA；② 待纯 Phase B FairPlay 稳态进一步收口后按计划归档/移除 Widevine EME 回退。当前本地提交均未 push。

### 0-cd88bj. `caihong` v206/v208 性能审计与 3 项可移植内核优化合入 `UniXNU-sheng` + 测试镜像 `cd88bj-caihong-perf-on` 实机旁路 A/B PASS（`+14.0%` FPS）+ 自动旁路门槛优化至 `>=60% / 80→70 °C`（2026-12-09 09:44）

- **上游审计（`breezeczz/UniXNU-caihong @ defb82b0` v206 / `cc0a82ec` v208 & `NativeMetal` PR #70/#71）**：
  - **已具备（无需重复合入）**：`NativeMetal` PR #70/#71 + `fca69623` BO-slab、2 MiB arena、4/8 MiB IB 池、`v34` `opt_undef_phi_cycles`、SYSMEM FastSync/CCU 屏障、`FramePacing` HUD；`UniXNU`/`UniXNU-sheng` 的 `arm64-ccidx-cache-info`、`arm64-pmap-remove-batch`、`arm64e-workloop-active-eventsource`、`native-ktrace-bg-policy`、SM8550 GPU LLCC v4.1、`gpu-dcvs` CPUSS 解耦、`cpufreq-game-knee`、`gold_shed` MT 自动释放、`gpu-preempt=1`、`gop-timed-present=1`。
  - **硬件差异跳过（仅 A750 / SM8650）**：A750 HW-VSC & GMEM+VSC HW LRZ（A740 已实测 `UNSAFE`）、A750 Gen7.9.0 GMU IFPC/ACD/BCL/`HFI_VALUE_GMU_AB_VOTE`、SM8650 4 域 EPSS 与原生 16 KiB 页。
- **已合入本地提交（零 AI 署名；未 push；未开 PR）**：
  - **`UniXNU-sheng`（`main @ 1e332aa2e95d92f07cabab8a560194a9a8763246`，已打包进 `cd88bj-caihong-perf-on` 并实机验证）**：6 文件 `+142/-14`（`package/{GpuDcvsPolicy.h,ThermalPolicy.h,CpuFreqProbe.cpp,ShengBattery.cpp}` + `package/tests/{gpu_dcvs_policy_host.cpp,thermal_policy_host.c}`）——
    1. **GPU DCVS 温区下限上调**：`90..95 °C` 温区底限由 `L1 (220 MHz)` 放宽至 `L4 (401 MHz)`（`90.6 °C` 内维持 `L8 680 MHz`），`>= 95 °C` 硬温控仍降至 `L1`；
    2. **游戏态 CPU `mem_bcm` 限档**：`gameKneeActive` 期间将 CPU `mem_bcm` 限制在 tier 1（`34.4 GB/s`），避免与 GPU GMU HFI 带宽投票叠加触发冗余 ACV perfmode；纯 CPU / CPU 饱和场景维持 tier 2（`68.8 GB/s`）；
    3. **PMIC 自动高温充电旁路**：基于小米 `XM_PROP_SMART_CHG (0x70)`，AC 供电且 `SoC >= 85%` 且 `max(cpu, gpu) >= 75 °C` 时自动置 `80%` 恒定旁路（滞回退出 `<80%` 或 `<68 °C`），手动 `kern.unixnu_charge_limit` 始终优先，`battery-thermal-bypass=0` 可一键关闭（字符串放入 `SHENG_BAT_DC`）。
  - **`UniXNU-sheng`（`main @ 946d6db01f791461db8608ef5145e06ae8e18e73`，7/7 主机测试全通过，待重编镜像 / Not run on hardware yet）**：2 文件 `+23/-21`（`package/ThermalPolicy.h`、`package/tests/thermal_policy_host.c`）——基于 `cd88bj` 实机 A/B 观察，将自动高温充电旁路门槛由 `>= 85% / 75→68 °C`（返回 `80%`）优化为 **`SoC >= 60%`（返回 `60%`、退出 `<58%`）且 `>= 80 °C` 触发 / `< 70 °C` 退出（`10 °C` 滞回）**，覆盖 `60%..100%` 整个 90W MiPPS 高热快充区并消除桌面/退游 `~75 °C` 瞬态短弹。
- **主机验证结果（7/7 全通过）**：`check-gpu-dcvs-policy-host.py`、`check-thermal-policy-host.py`、`check-cpufreq-snapshot-host.py`（21/21）、`check-battery-host.py`（16,073 + 25）、`check-gpu-power-host.py`、`check-power-policy-host.py`（8,440 + 44）、`check-log-formats.py`（119/119）全部 PASS。
- **测试启动镜像 `cd88bj-caihong-perf-on` 构建与全量离线审计 ALL PASS（2026-12-09 09:04；已 RAM 启动并完成实机旁路 A/B）**：
  - **启动镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bj-caihong-perf-on.img`（`210,907,136` B，SHA-256 **`0813f0175703fcc29fdcd4af9b59057e2bffd96116a5b7d8c0901d41dbaa4220`**，`v4`，UEFI kernel `1,185,465` B SHA-256 `e8c690a19beefe64a09f11e636be65fcdf4b59122b2f8472f5c70c00cdf1a1dc`，`signature 0`）；
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88bj-caihong-perf-on.img`（`209,715,200` B，SHA-256 **`3d425d4378ff7230ba3b53b75bb999da19d039447d9de779cc9cb0979557b7e6`**；只读基线 `payload.cd88bj-caihong-perf-on-base.img` SHA-256 `b56d8d2f6ffafb3e96887c7157e0d59b66a05bba1a19b0dec62251ee35f1bc42`）；
  - **XNU 内核（完整重编）**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/kernel/kernel.macho`（`143,949,824` B，未封签 SHA-256 `bb78f45b7e95ee232c59254eae79aa48e50f04bf5ff8d84e2af587909f05653d`，载荷内封签后 SHA-256 `d9e0dc6fa0aad575d12ff17abe788dbb41d1a5d8b53d8eba792ff876e50396cd`）；`com.apple.kernel` 非代码 `__TEXT` = `1,930,638` B（`0x1d758e`），余量 **`+14,962 B`**（较 `cd88bh`/`cd88bi` **0 B 增量**）；已核验新编 `CpuFreqProbe.o`（`347,632` B）/`GpuPowerProbe.o`（`717,536` B）/`ShengBattery.o`（`401,456` B）及封签内外二进制字符串 `battery-thermal-bypass`、`gop-timed-present=1`、`gpu-llcc`、`gpu-dcvs-cpuss-cap`、`cpufreq-game-knee`、`[gpu llcc]`、`gpu-dcvs-hid-boost`、`cpufreq-d0-hid-boost`、`locationd-state-fix`、`OS_ACTIVITY_MODE=off`、`/usr/libexec/locationd` 全部就位；
  - **构建日志与溯源**：`UniXNU/out/build-logs/cd88bj-caihong-perf-on-{kernel,payload}-build.log`（均 `exit=0`）；`UniXNU/out/provenance/cd88bj-caihong-perf-on{,-images}.json`；
  - **离线审计 ALL PASS**：`bootimg-contents.py` PASS；`unixnu.toml`（`theme = "oc-like"`，`args` `890 B` / 行 `899 B <= 994 B`）与 `scripts/baselines/awdl-on.args` 逐字节一致；`kernel.macho.trustcache` `valid_like_the_loader` PASS（`451,820` B，`[18568, 144, 87, 22]`，18,818 唯一升序 hash）；`NGPUADD2` 与 `cd88bi` 412/412 项逐字节一致，22/22 Mach-O `codesign --verify --strict` PASS 且命中 `trustcache`（`missing=0`）；OS DMG `/private/tmp/unixnu-os-26C5035r` 已卸载。
- **实机验证结果（2026-12-09，`fastboot boot` RAM 启动 `cd88bj-caihong-perf-on`，`product=sheng`、`current-slot=a`、`slot-retry-count:a=6`）**：
  - **Cyberpunk 2077 `1024×768`（`Custom/Low`, `FSR2 Performance`, `Fullscreen`, 热 `v34`，测试后 `UserSettings.json` 均已恢复 `1524×1016`）同机 90W MiPPS 快充 vs PMIC 自动旁路 A/B**：
    - **A（90W MiPPS 快充中、`SoC 74%→77% < 85%`、旁路未介入，`benchmark_2026-12-08_17-31-58`）**：双电荷泵全速充电（`ma=7.6–8.8 A` ≈ 35–40 W，电池 `39.4 °C`）挤压整机热预算，LMh 将 CPU 压至 `d1=844–1286` / `d2=1132–1708 MHz`、GPU 达 `92.3 °C`（`tcap_delta=+2,521`，`L8` 仅 `8/17 = 47.1%`，`cool=0` 验证 `warm_floor=L4` 生效）；`Avg 14.39 FPS`、`Min/Max 8.68/23.08`、`P50/P95/P99 64.28/115.15/150.57 ms`、`1% Low 5.94` / `Max Spike 186.50 ms`、`1,075` 帧 / `74.72 s`，8 切片 `[14.3, 14.4, 17.6, 19.8, 18.9, 12.3, 9.5, 14.2]`；`0` GPU 挂起、`0` SMMU 错、`0` `nmv2-err`。
    - **B（`SoC = 85%` 自动触发 PMIC 高温充电旁路，`benchmark_2026-12-08_17-40-10`）**：开跑 5 秒内核即自动打印 `sheng battery: smart_chg nav 80% rb=0x2`，`fcc` 由 `12650 → 0 mA`、双电荷泵 `bus_current = 0/0 mA`、电池净电流 `0 mA`（`auth=25501f17`，适配器 `8.69 V / 1.13 A` 直供 VSYS，电池温降至 `36.8–37.7 °C`）；**`Avg 16.40 FPS`（`+14.0%` / `+2.01 FPS`）**、`Min/Max 10.29/25.65`（`+18.5%`）、`P50/P95/P99 57.36/97.14/126.34 ms`（`-10.8%..-16.1%`）、`1% Low 7.02`（`+18.2%`）/ `Max Spike 171.41 ms`、`1,150` 帧 / `70.11 s`，8 切片 `[16.0, 15.8, 19.9, 22.1, 21.7, 15.1, 11.0, 15.9]`；GPU `L8` 跃升至 **`15/19 (78.9%)`**（3D 稳态 `15/17 = 88.2%`），`therm_cap` 降 **`-71.6%`**（`+717`，GPU 中位 `89.2 °C`），CPU 实频回升至 `d1=1056–2188` / `d2=1478–2476 MHz`；`0` GPU 挂起、`0` SMMU 错、`0` `nmv2-err`。
    - **退游降温自动退出实机复核 PASS**：退游降温后内核自动执行两段关闭 `sheng battery: smart_chg off 0% rb=0x0`，`fcc` 恢复 `13350 mA`、`mv=17490` 自动恢复 90W 快充；同时观察到原 `75 °C` 进入门槛在退游桌面瞬态峰值曾引起一次 6.5 s 短弹（已由 `946d6db` 上调至 `80 °C` 进入 / `70 °C` 退出 + `SoC >= 60%` 根治）。
- **下一步**：后续冲刺 20+ FPS 的分阶段优化方案（Wave 0 `PROFILE_PASSES` + 19 路计数器 + `946d6db` 净基线 → Wave 1 防 LMh 软顶 / `a740_gmem_clear_ubwc` / Shared-RT UBWC A/B → Wave 2 A740 HW-VSC + GMEM+VSC HW LRZ 冻结二分与解锁 → Wave 3 `preamble_consts` / IR3 spill / `mem_bcm` 中间档）已落盘 [`docs/superpowers/specs/2026-12-09-sheng-a740-aaa-20fps-perf-design.md`](docs/superpowers/specs/2026-12-09-sheng-a740-aaa-20fps-perf-design.md)；可先从 Wave 0（`946d6db` 重编 + `NATIVE_METAL_PROFILE_PASSES=1` 逐 pass 剖析）启动。当前本地提交均未 push。

### 0-cd88bi. `NativeMetal` 前台优先级 `2->1` + A740 `scheduledPresent=NO` 根治全屏抖动 + Phase B FairPlay 非阻塞队列与 GUID/`-1003` 修复 + 测试镜像 `cd88bi-fairplay-prio1-on` 实机验证 PASS（2026-12-09 01:18；已 RAM 启动，Music 正常、2077 零抖动）

- **`cd88bh-preempt1-music-on` 实机评测与三项关键根因（2026-12-08 实机）**：
  1. **Cyberpunk 2077 `1024×768`（`Custom/Low`, `FSR2 Performance`, `Fullscreen`, 热 `v34`）再创新高 `17.55 FPS`（`+5.2%` vs `cd88bg` `16.68`、`+66.0%` vs `cd85` `10.57`）**：`Min/Max 11.06/30.14`、`P50/P95/P99 53.99/90.39/118.17 ms`、`1% Low 7.10` / `Max Spike 182.10 ms`、`1,208` 帧 / `68.83 s`；`gpu_busy` 由 `66.2%` 跃升至 **`82.6%` 均值 / `85.5%` 中位（峰 `93%`）**；`gold_shed=0 / rec_mask=0xff` 全 8 核 **100%**（14/14 拍，`[edge] idle_beside_excess E` 降 `-68%`）；GPU `L8 (680 MHz)` **100%**（14/14 拍，`therm_cap=0`）；`[gpu llcc]` 全程 `fail=0`；全程 **`0` GPU 挂起、`0` SMMU 错、`0` `nmv2-err`**；人群重负载切片 7–8 提升 `+13%..+21%`（`10.6->12.0–12.1`、`14.6->17.6`）。
  2. **2077 全屏抖动根因**：`NativeAdrenoMetalV2.mm` 将非合成器客户端默认优先级误设为 `2`（`Low`，在 `Adreno740` `NativeAdrenoSubmit.cpp:570` 永远映射 **Ring 1**，使 `gpu-preempt=1` 未能把 2077 放入 Ring 0 FIFO），叠加 `scheduledPresent=YES` 令 WindowServer 在 Ring 0 抢占仍在 Ring 1 渲染的 `1024×768` 交换链帧并直接翻屏（`gop-timed-present=1` 审计无责）。
  3. **Apple Music Phase B FairPlay 实机首次原生出声 + 两项收尾问题**：`MZPlay.woa/music/fps` 在 `cd88bh` 上首次跑通纯原生 Phase B FairPlay 解密与音频输出，同时暴露：① `enqueueClearSamples()` 在暂停/满缓冲 `AVSampleBufferAudioRenderer` 下阻塞 `while (!rendererReadyForMore())` 导致死锁；② 单曲密钥 `skd://.../p<id>/c6` 缺少 `[kdReq setShouldIncludeDeviceGUID:YES]` 及 `adamID` 不一致触发 `ICKeyServerError -1003`，叠加 `runLoop()` 后台泵错未及时停泵引起重复 SKD 请求（Widevine EME 回退暂完整保留，待纯 Phase B 实机稳态验证通过后再行处置）。
- **已合入本地的修复提交（零 AI 署名；未 push；未开 PR；Not run on hardware yet）**：
  - **`UniXNU`（`main @ a5b2db21cd543b899e81880e5a39d323a4bf37f1`）**：4 文件 `+618/-49`（`scripts/music-bridge/{MusicBridge.mm,MusicFairPlayController.{hpp,mm}}` + `tests/macos/test_music_bridge.py`）——
    - 以工作线程自管 `pendingClearSamples` 队列取代 `enqueueClearSamples()` 阻塞循环（`!rendererReadyForMore()` 立即让出、`runLoop()` 40 ms 续排，彻底消除暂停/seek 死锁）；
    - `exchangeSpcForCkc()` 补调用 `[kdReq setShouldIncludeDeviceGUID:YES]`，采集 `keyServerAdamID`/`storeItemInt64ID` 并新增 `extractSkdAssetAdamId()` 对 `/music/fps` (`proto=1`) `-1003` 的单曲 `p<digits>` 执行一次快速重试；
    - 后台 `pumpOneSegment()`/`drainPendingSamples()` 出错即置 `trackLoaded=false` 并清待排帧，消除重复 SKD 刷屏；完整保留 Widevine EME 回退。
  - **`NativeMetal`（`local/integration-20261202-2077 @ d000dc9c264a0d23f94cd392d7f44779ea13238c`）**：2 文件 `+88/-45`（`objc/NativeAdrenoMetalV2/NativeAdrenoMetalV2.mm` + `tests/nmv2_objc_runtime_test.mm`，`cpp/air-to-nir/` 零改动，复用 308 份 `v34` 种子）——
    - 提取 `nm_v2_default_gpu_priorities()` 统一修复全部 3 处 ObjC 默认优先级 `2u -> 1u`（合成器 `(0, 0)`、非合成器客户端 `(1, 3)`：`1 = MTLGPUPriorityNormal` 在 `gpu-preempt=1` 下真正共享 Ring 0 FIFO，同时保留 `gpu-preempt=2` 回退与后台 `bg=3` Ring 1 隔离）；
    - `nm_v2_scheduled_present_enabled(chipId)` 在双环 Adreno 740 默认恢复 `NO`（单环 A750 保持 `YES`，保留 `NATIVE_METAL_SCHEDULED_PRESENT=1` 零重编 A/B 开关），彻底消除跨环抢占全屏抖动；A740 HW-VSC 与 GMEM+VSC HW LRZ 继续默认严格关闭。
  - **`UniXNU-sheng`（`main @ 65124059257cb9a7f3f041fdabace8390ef76267`）**：零变动，直接复用已验证 `cd88bh` XNU 内核。
- **主机验证结果（`@verifier` 独立复核全通过）**：
  - `UniXNU`：`test_music_bridge.py` + `test_corefp_helper.py` + `test_ids_compat.py` + `test_macos27_fairplay.py` **17/17 OK**（ASan/UBSan + arm64e 4K 打包，含新增 `paused_renderer_no_deadlock` / `per_track_1003_retry_with_guid` / `bg_pump_error_no_spam`），`test-runtime-inputs.py` **7/7 OK**；
  - `NativeMetal`：`verify_mesa_pin.py`（11/11）、`verify_schemas.py`（4/34）、`pm4_a740_test`（ASan/UBSan `-Werror`，FastSync ON/OFF）、`run_objc_tests.py` 8/8 定向套件（含更新后的 `test_a740_scheduled_present_and_ios_feature_sets`）及 arm64e `-fno-exceptions -fno-objc-exceptions` 0 禁用 stub 全部 **PASS**。
- **仅更新 payload 的测试启动镜像 `cd88bi-fairplay-prio1-on` 构建与全量离线审计 ALL PASS（2026-12-08 23:44；Not run on hardware yet）**：
  - **启动镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bi-fairplay-prio1-on.img`（`210,907,136` B，SHA-256 **`ee84665ac0dd6d28bb30d5fbff5ccc32ee7bd745749d81ad863d0a62dfc3cde5`**，`v4`，UEFI kernel `1,185,465` B SHA-256 `e8c690a19beefe64a09f11e636be65fcdf4b59122b2f8472f5c70c00cdf1a1dc`，`signature 0`）；
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88bi-fairplay-prio1-on.img`（`209,715,200` B，SHA-256 **`b31a9c259f7be52f77c3625cfd2d913a2e04f726b4febc0b073e32127762c829`**；只读基线 `payload.cd88bi-fairplay-prio1-on-base.img` SHA-256 `dcca6da18ab3a6bed1d3c925d3f163bbdd030d0dca8268f0c94398e8daeb2d57`）；
  - **XNU 内核（直接复用 `cd88bh`，未重编）**：`143,949,824` B，未封签 SHA-256 `e9ad0df5eda8c111007abef09df617e0444c8fbc40063924911c91c17d9012ff`，载荷内封签后 SHA-256 `32080f2dde3f6e0034b1884d06069ff02b0f3d44fa60a43501a914c4697b51bb`（与 `cd88bh` 逐字节一致）；`com.apple.kernel` 非代码 `__TEXT` = `1,930,638` B（`0x1d758e`），余量 **`+14,962 B`**；
  - **构建日志与溯源**：`UniXNU/out/build-logs/cd88bi-fairplay-prio1-on-payload-build.log`（`exit=0`）；`UniXNU/out/provenance/cd88bi-fairplay-prio1-on{,-images}.json`；
  - **离线审计 ALL PASS**：
    - `bootimg-contents.py` PASS（ramdisk 与 `payload.cd88bi-fairplay-prio1-on.img` 逐字节一致）；
    - `unixnu.toml`：`theme="oc-like"`，`args`（`890 B` / 配置行 `899 B <= 994 B`，`audio=4`、`awdl=1`，无 `data-reset`/`audio=12`）与 `scripts/baselines/awdl-on.args` 逐字节一致；
    - `kernel.macho.trustcache`：`valid_like_the_loader` PASS（`451,820` B，SHA-256 `5cf3c805a3a3827d1c4a0f25c6b4242c69d7a1e280f1b82574d79fb93851491c`，4 个 v2 模块 `[18568, 144, 87, 22]`，18,818 条唯一严格升序 hash）；
    - `NGPUADD2`（`kernel.macho.gpuaddon`，`412` 项，`17,706,856` B，SHA-256 `33d9f82acfc6c6add178c91e39af2fa914c24b11b7250f197366a3d1a543d84e`）：与 `cd88bh` 逐项对比共 **`408` 项逐字节未变（含 308/308 `v34` `.nmir3` 种子完整复用）**，**仅变更 `4` 个文件**（`NativeAdrenoMetal` `ac56e89611f2 -> 90d358df1b1a`、`gpu-build.json` `21caf69ae469 -> 4089c52e7614`、`CodeResources` `59ee268efb0a -> ddfb447ff2e9`、`lib/libunixnu_music_bridge.dylib` `3c7849ba057a -> a97bf4023e64`）；**22/22 Mach-O** `codesign --verify --strict` PASS 且 **22/22** 命中 `trustcache`（`missing=0`）：
      - `NativeAdrenoMetal`：`driver_rev=d000dc9c264a`、`cdhash=8c51f74f7d7be4c9a12e64468250f09d49c5df6d`、`signed_executable_sha256=90d358df1b1afcde7f00eb1daf252bff341edf7c8b21abeb86b86ce104fc09f4`（与 `bundle-receipt.json` 严格一致，`objc_sync_imports=0`、`objc_msgsend_stubs=0`、`cxx_objc_personality_imports=0`）；
      - `lib/libunixnu_music_bridge.dylib`：全新重编，`484,784` B，`arm64e`，`cdhash=b65faf627f4329ccd3bf9e4ce2fe95e4e84d8e42`，`sha256=a97bf4023e64e74453069f1cde9bb32bef69fd63729eca176393a36d4851782a`，0 `__mod_init_func`（`-Wl,-no_inits` 洁净），二进制已确认含 `setShouldIncludeDeviceGUID:`、`enhanced-audio`、`MZPlay.woa/music/fps`；
      - `308/308` `v34` `.nmir3` 种子（`air_cache_tar_sha256=771cd7c743fc969756cc9919236ccf8a02d6018b49b34aaa64ab7b07a801ff10`，头校验 `magic=0x43414d4e`、`fmt=11`、`cabi=5`、`chip=0x43050a01`）、`ShengAudio.driver`（`e1aadd7a…`）、`unixnu-corefp-helper`（`7efdb999…`）、`sheng-session-restorer`（`203d1df3…`）、`org.unixnu.icon-cache.generation.plist`（`a7223b3d8404`）均与 `cd88bh` 逐字节一致；
    - OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载（`mount | grep -i unixnu-os` 为空）。
- **实机验证结果（2026-12-09，`fastboot boot` RAM 启动 `cd88bi-fairplay-prio1-on`）**：
  - **启动与驱动**：`product=sheng`、`current-slot=a`、`slot-retry-count:a=6`（未改槽位），RAM 启动 `boot-v4-payload.bigwin-cd88bi-fairplay-prio1-on.img`（`driver_rev=d000dc9c264a0d23f94cd392d7f44779ea13238c`）。
  - **Apple Music Phase B FairPlay**：用户实机确认播放正常。
  - **Cyberpunk 2077 `1024×768`（`Custom/Low`, `FSR2 Performance`, `Fullscreen`, 热 `v34`，测试后 `UserSettings.json` 已恢复 `1524×1016`）**：
    - **默认（`priority=1` + `scheduledPresent=NO`，`benchmark_2026-12-08_09-10-22`）**：**画面流畅、全屏零抖动**；`Avg 16.63 FPS`、`Min/Max 10.67/26.02`、`P50/P95/P99 56.69/93.74/126.12 ms`、`1% Low 6.99` / `Max Spike 204.37 ms`、`1,156` 帧 / `69.49 s`，8 切片 `[15.4, 15.5, 20.7, 22.3, 21.6, 15.4, 11.3, 17.1]`；3D `gpu_busy` 均 `74.1%` / 中 `80%` / 峰 `90%`、GPU `L8 (680 MHz)` `12/16 (75.0%)`（`therm_cap +813`，`gpu` 峰 `90.7 °C`）、`gold_shed=0 (0xff)` `16/16`；`[mfb e1] r0=+2,818 / r1=0`（全部落入 Ring 0）、`0` GPU 挂起（`+88,029` 提交全完成）、`0` SMMU 错、`0` `nmv2-err`、`[gpu llcc] fail=0`。
    - **零重编 A/B（`NATIVE_METAL_SCHEDULED_PRESENT=1`，`priority=1` + `scheduledPresent=YES`，`benchmark_2026-12-08_09-14-59`）**：**同样全屏零抖动**；`Avg 16.69 FPS`、`Min/Max 10.71/29.58`、`P50/P95/P99 56.59/93.35/131.20 ms`、`1% Low 6.84` / `Max Spike 193.97 ms`、`1,175` 帧 / `70.39 s`，8 切片 `[15.1, 15.2, 20.2, 22.1, 21.9, 15.5, 11.5, 17.9]`；稳态 3D `gpu_busy` 均 `79.7%` / 中 `83%` / 峰 `87%`、GPU `L8` `17/18 (94.4%)`（`therm_cap +95`，`gpu` 峰 `90.0 °C`）、`[mfb e1] r0=+2,812 / r1=0`、`0` GPU 挂起（`+89,055` 提交全完成）、`0` SMMU 错、`0` `nmv2-err`、`[gpu llcc] fail=0`。
    - **结论**：`priority=1` 确认令 2077 共享 Ring 0 FIFO 并彻底消除全屏抖动；同 Ring 0 下 `scheduledPresent=NO` 与 `YES` 均无抖动且平均帧率基本持平（`16.63` vs `16.69`），`NO` 的 P99/1% Low 略优，维持 A740 默认 `scheduledPresent=NO` + `priority=1`；两轮较 `cd88bh`（`17.55`）低 ~0.9 FPS 主因热态 LMh CPU 压频与后台应用常驻。
- **下一步**：`cd88bi` 已实机验证通过（Music 正常、2077 全屏零抖动）；后续可按需决定是否将本地已验证提交拆分整理上游 PR（含同步 `UniXNU/LLM-Docs`），或继续推进下一项体验/性能优化。

### 0-cd88bh. 解除 AAA CPU/L3 饥饿 + `gpu-preempt=1` / `scheduledPresent=YES` / `gop-timed-present=1` + `music-bridge` `MZPlay.woa/music/fps` 与自动 Widevine 回退 + 测试镜像 `cd88bh-preempt1-music-on` 离线审计 PASS（2026-12-08 22:34；已 RAM 启动，实测 2077 `17.55 FPS`、Phase B 首次原生出声与 `prio=2` 抖动根因见 `0-cd88bi`）

- **`cd88bg-llcc-flicker-on` 实机评测与深度诊断结论（2026-12-08 实机）**：
  1. **Cyberpunk 2077 `1024×768`（`Custom/Low`, `FSR2 Performance`, `Fullscreen`, 热 `v34`）跃升至 `16.68 FPS`（`+27.8%` vs `cd88bf` `13.05`、`+57.8%` vs `cd85` `10.57`）**：`Min/Max 9.95/27.53`、`P50/P95/P99 57.30/100.45/125.44 ms`、`1% Low 7.97/6.73`、`1,171` 帧 / `70.22 s`，8 切片 `[16.0, 16.0, 21.6, 25.0, 22.4, 16.2, 10.6, 14.6]`（峰值 `25.0 FPS` 切片 / `27.53 FPS` 瞬时）；全程 **`0` GPU 挂起、`0` SMMU 错、`0` `nmv2-err`**；SM8550 GPU LLCC v4.1（`en=1 ver=0x4010000 banks=4 r0=0x2500 r1=0x1294a529 fail=0`）开机即生效；GPU DCVS 解耦使 `L8 (680 MHz)` 保持 **94.7%** 活跃时长（18/19 拍，`L7` 1/19，`L4/L6` 0 拍，GPU 中位 `86.4 °C`，`cool=0`）；FastSync 保持 53.5% WFI 与 81.0% CCU 刷写节省。同时前次 HW-VSC 探针清理已完成（`UserSettings.json` 恢复 `1524×1016`，`kern.unixnu_prev_log` `4,395,008` B 确认 `t=7125.989s` 为零 panic/watchdog/overtemp/adreno-recovery 日志的静默硬复位）。
  2. **`caihong` / `xigua` 二阶段性能审计（为何 `cd88bg` `gpu_busy=66.2%`、人群切片 6–7 降至 `16.2/10.6 FPS`）**：GPU 已稳守 L8 + LLCC，瓶颈转为 CPU/L3 供给不足与帧间上屏气泡——① `cpufreq-game-knee` 在 `gpu_busy>=55%` 即持续锁死（把 `d2` 压至 `1843 MHz`、`d1` 至 `1785 MHz`、`L3` 至 `1152 MHz`）；② 1T 导向的 `edge-gold-lmh-shed=1`（`0xBF` 停靠 `cpu6`）在多线程 AAA 中减少 25% Gold 核；③ `sheng_d0_framing_cap_khz` 把 `d0` 压至 `902–1017 MHz`；④ `gpu-preempt=2` + `scheduledPresent=NO` 引入逐帧 GPU 完成等待与 Ring 1 抢占切换（对比 SM8550/A740 `breezeczz/unixnu-xigua @ 0304bbc0` 采用 `gpu-preempt=1` 前台共享 Ring 0 FIFO），且 `gop-timed-present` 默认关闭。同时逐行确认 3 项 `caihong` XNU 开销补丁（`native-ktrace-bg-policy`、`arm64-pmap-remove-batch`、`arm64-ui-critical-tg-ageout` + `arm64-connectivity-tg-isolation`）均已在 `sheng` 生效。
  3. **Apple Music 无声实机诊断**：`ShengAudio`/`coreaudiod`/ADSP 与 CP2077 退场 100% 正常；根因仅为 `MusicFairPlayController.mm`（`4f87c529`）未解析 URLBag 中的 `enhanced-audio.hls-key-server-url`（`https://play.itunes.apple.com/WebObjects/MZPlay.woa/music/fps`）与原生 `(proto=1, leaseActionType=2)`，错打旧 `fps-request`（`MZPlayLocal`）导致每次请求报 `ICKeyServerError -1002` / HTTP `400`（`ICError -7101/-7102`）且未自动回退 Widevine EME。
  4. **Steam 悬停弹窗录屏 `IMG_7030.MOV` 逐帧审计**：Steam 主窗口、字体、动画与已打开菜单 100% 干净（`cd88bf` 下载闪烁已根除）；仅新开 CEF 悬停弹窗 `NSWindow` 存在 2–3 帧（33–50 ms）纯黑首帧（含完整阴影），主因为 `scheduledPresent=NO` 拉大 CEF 首帧上屏延迟，辅以 Mesa Turnip 核查发现的 2 处 SYSMEM CCU 边界及 macOS 返回 iOS `supportsFeatureSet:` 1..3 的行为背离。
- **已合入本地的修复提交（零 AI 署名；未 push；未开 PR；Not run on hardware yet）**：
  - **`UniXNU`（`main @ b8477418e0836d16ed8c51d91ef7ea550b51bf82`）**：4 文件 `+1035/-109`（`scripts/music-bridge/{MusicBridge.mm,MusicFairPlayController.{hpp,mm}}` + `tests/macos/test_music_bridge.py`）——
    - `populateFpsBagUrlsIfNeeded()` 优先解析 `enhancedAudioConfiguration`、嵌套 `enhanced-audio` 字典与扁平 `enhanced-audio.hls-key-server-url`，默认 KSM 升至 `https://play.itunes.apple.com/WebObjects/MZPlay.woa/music/fps`；`planFpsKsmAttempts()` 按原生 `Music.app` 顺序尝试 `MZPlay.woa/music/fps` `(proto=1, lease=2)` → `(proto=0, lease=2)` → 备用 `fps-request`；
    - `MusicBridge.mm` 在默认 `auto` 模式下遇非瞬态 KSM/CoreFP/DRM 拒收（`-1002`/`-7101`/`-7102`/HTTP 400 等；不含纯超时/断网）通过 `tryFallbackFairPlayToWidevine()` 无锁关闭 Phase B（`shutdownMu` 序列化、零 KD 会话泄漏）并自动切至 Widevine EME 保留音量/静音/进度（保留 `UNIXNU_MUSIC_BACKEND=fairplay|widevine` 显式开关）。
  - **`UniXNU-sheng`（`main @ 65124059257cb9a7f3f041fdabace8390ef76267`）**：7 文件 `+329/-137`，非代码 `__TEXT` 增量 **`0 B`**——
    - **解除 AAA CPU/L3 饥饿**（`package/{ThermalPolicy.h,CpuFreqProbe.cpp}`）：`cpufreq-game-knee` 仅在真正 GPU 受限且 P 核未饱和（`gpu_busy>=800/720 && d1<750 && d2<780`，`d1>=880 || d2>=900` 1 拍释放）时介入并抬高下限（`d2>=2323.2`、`d1>=1920.0`、`L3>=1536.0 MHz`）；`sheng_gold_shed_update_ex()` 在多线程 AAA 持续满载（`gpu_busy>=500 && (d1_hot>=3 || d1_sum>=2400)` 40 ms）自动释放 `0xBF -> 0xFF`（全 8 核，保持 1.5 s 防抖，保留 1T Minecraft `0xBF`）；`sheng_d0_framing_cap_khz()` 抬至 `1536.0/1344.0 MHz`；
    - **默认 `gpu-preempt=1` + macOS `gop-timed-present=1`**（`package/{GpuPowerProbe.cpp,BootWatchdogPolicy.c}`）：`gpu-preempt` 默认由 `2` 改为 `1`（对齐 `xigua @ 0304bbc0`，前台交互共享 Ring 0 FIFO、后台 `p=2/3` 走 Ring 1，保留 `=2`/`=0` 覆盖）；macOS `PE_builtin_boot_args` 默认启用 `gop-timed-present=1`（`__DATA,__data`，命令行 `gop-timed-present=0` 可回退）。
  - **`NativeMetal`（`local/integration-20261202-2077 @ 1e8cbfe76832a6c33fdace262de2a9cf017ba115`）**：6 文件 `+537/-46`，`cpp/air-to-nir/` 零改动（复用 `v34` 308 种子）——
    - **A740 默认启用 `scheduledPresent = YES`**（`NativeAdrenoMetalV2.mm`）：配合 `gpu-preempt=1` 消除帧间 present 气泡与 CEF 弹窗首帧延迟，保留 `NATIVE_METAL_SCHEDULED_PRESENT=0` / `POST_COMPLETE_PRESENT=1` / `PRESENT_CPU_SYNC=1` 三重回退及延迟 present 严格 FIFO；
    - **Mesa `85fda3b36405` Turnip SYSMEM CCU 边界修复**（`cpp/pm4-a740/{include/pm4_a740/ib_writer.hpp,src/{ib_writer,sysmem_3d}.cpp}`）：新增 A2D 清色前 `emit_a740_sysmem_pre_color_clear_sync()`（干净时 0 事件）及多 MRT/分层 SYSMEM 后的 Fast Path B 保护（单 MRT layer-0 仍保持 WFI-only）；
    - **macOS `supportsFeatureSet:` iOS 门控**（`NativeAdrenoMetalV2.mm`）：macOS 默认返回 `NO`（`NATIVE_METAL_DISABLE_IOS_FEATURE_SETS=0` 可 opt-in，`supportsASTCTextureCompression` 保持独立）；A740 HW-VSC 与 GMEM+VSC HW LRZ 继续严格默认关闭。
- **主机验证结果（`@verifier` 独立复核全通过）**：
  - `UniXNU`：`test_music_bridge.py` + `test_corefp_helper.py` + `test_ids_compat.py` + `test_macos27_fairplay.py` **17/17 OK**（ASan/UBSan + arm64e 打包），`test_music_sidecar.py` **6/6 OK**，`test-runtime-inputs.py` **7/7 OK**；
  - `UniXNU-sheng`：全部 12 套主机 ASan/UBSan 套件 PASS（含 `check-cpufreq-snapshot-host.py` 21/21、`check-gpu-power-host.py` 含 `gpu-preempt=1`/`gop-timed-present=1`/`gpu_llcc_host`、`check-thermal-policy-host.py`、`check-gpu-dcvs-policy-host.py`、`check-log-formats.py` 119/119）；
  - `NativeMetal`：`verify_mesa_pin.py`（11/11）、`verify_schemas.py`（4/34）、`backend-xnu-adreno + metal-plan`（21+47=68/68）、`pm4_a740_test`（ASan/UBSan `-Werror`，FastSync ON/OFF 含新增 `1o`–`1r`）、`run_objc_tests.py`（8/8 含 `test_a740_scheduled_present_and_ios_feature_sets`）及 arm64e `-fno-exceptions` 0 禁用 stub 全部 **PASS**。
- **测试启动镜像 `cd88bh-preempt1-music-on` 已完整重编内核与载荷并通过全量离线审计（2026-12-08 22:33；Not run on hardware yet）**：
  - **启动镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bh-preempt1-music-on.img`（`210,907,136` B，SHA-256 **`0a336334fd6137773e50fd31d52c7e526abc2d432d0f88856fbca2fa2e2ec271`**，`v4`，UEFI kernel `1,185,465` B SHA-256 `e8c690a19beefe64a09f11e636be65fcdf4b59122b2f8472f5c70c00cdf1a1dc`，`signature 0`）；
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88bh-preempt1-music-on.img`（`209,715,200` B，SHA-256 **`4b8d0302c84064403ddf06249d85af44312ac4711ff69e7dc53b6040a6c5688f`**；只读基线 `payload.cd88bh-preempt1-music-on-base.img` SHA-256 `240158280e01b4cd041a9b3ecf8135657719ddda22b9fb5417b3fe031ce4cfbd`）；
  - **XNU 内核（完整重编）**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/kernel/kernel.macho`（`143,949,824` B，未封签 SHA-256 `e9ad0df5eda8c111007abef09df617e0444c8fbc40063924911c91c17d9012ff`，载荷内封签后 SHA-256 `32080f2dde3f6e0034b1884d06069ff02b0f3d44fa60a43501a914c4697b51bb`）；`com.apple.kernel` 非代码 `__TEXT` = `1,930,638` B（`0x1d758e`），余量 **`+14,962 B`**（较 `cd88bg` **0 B 增量**）；已核验新编 `CpuFreqProbe.o`（`347,144` B）/`GpuPowerProbe.o`（`717,352` B）/`BootWatchdogPolicy.o`（`82,000` B）及封签内外二进制字符串 `gop-timed-present=1`、`gpu-llcc`、`gpu-dcvs-cpuss-cap`、`cpufreq-game-knee`、`[gpu llcc]`、`gpu-dcvs-hid-boost`、`cpufreq-d0-hid-boost`、`locationd-state-fix`、`OS_ACTIVITY_MODE=off`、`/usr/libexec/locationd` 全部就位；
  - **构建日志与溯源**：`UniXNU/out/build-logs/cd88bh-preempt1-music-on-{kernel,payload}-build.log`（均 `exit=0`）；`UniXNU/out/provenance/cd88bh-preempt1-music-on{,-images}.json`；
  - **离线审计 ALL PASS**：
    - `bootimg-contents.py` PASS（ramdisk 与 `payload.cd88bh-preempt1-music-on.img` 逐字节一致）；
    - `unixnu.toml`：`theme="oc-like"`，`args`（`890 B` / 配置行 `899 B <= 994 B`，`audio=4`、`awdl=1`，无 `data-reset`/`audio=12`）与 `scripts/baselines/awdl-on.args` 逐字节一致；
    - `kernel.macho.trustcache`：`valid_like_the_loader` PASS（`451,820` B，SHA-256 `3830f610ce864d41fc0f10102217c09383fe2f0347b3d002ffaf24ab0f5237f8`，4 个 v2 模块 `[18568, 144, 87, 22]`，18,818 条唯一严格升序 hash）；
    - `NGPUADD2`（`kernel.macho.gpuaddon`，`412` 项，`17,700,744` B，SHA-256 `4b0afa624c39b97339ab171ca6377628317bbe98f30f5abbc2c28fd6bf25a369`）：与 `cd88bg` 逐项对比共 **`408` 项逐字节未变（含 308/308 `v34` `.nmir3` 种子完整复用）**，**仅变更 `4` 个文件**（`NativeAdrenoMetal` `49b85cb70690 -> ac56e89611f2`、`gpu-build.json` `794247ee7dae -> 21caf69ae469`、`CodeResources` `88c2bd992d9a -> 59ee268efb0a`、`lib/libunixnu_music_bridge.dylib` `08f4f352d56e -> 3c7849ba057a`）；**22/22 Mach-O** `codesign --verify --strict` PASS 且 **22/22** 命中 `trustcache`（`missing=0`）：
      - `NativeAdrenoMetal`：`driver_rev=1e8cbfe76832`、`cdhash=a129b82aedbc4f871747467d0f6c9f06c14150f6`、`signed_executable_sha256=ac56e89611f273e04f9da0b4ed0a0200410772ff2630a9163ddc25f7869948fe`（与 `bundle-receipt.json` 严格一致，`objc_sync_imports=0`、`objc_msgsend_stubs=0`、`cxx_objc_personality_imports=0`）；
      - `lib/libunixnu_music_bridge.dylib`：全新重编，`480,672` B，`arm64e`，`cdhash=ed1f8ccb5fca5d8fd519fb4e1e70e33683460726`，`sha256=3c7849ba057a97fb1c6f5cd52e61c2479bb7548eeb83321a905b83b326020e50`，0 `__mod_init_func`（`-Wl,-no_inits` 洁净），二进制已确认含 `enhanced-audio`、`hls-key-server-url`、`https://play.itunes.apple.com/WebObjects/MZPlay.woa/music/fps`；
      - `308/308` `v34` `.nmir3` 种子（`air_cache_tar_sha256=771cd7c743fc969756cc9919236ccf8a02d6018b49b34aaa64ab7b07a801ff10`，头校验 `magic=0x43414d4e`、`fmt=11`、`cabi=5`、`chip=0x43050a01`）、`ShengAudio.driver`（`e1aadd7a…`）、`unixnu-corefp-helper`（`7efdb999…`）、`sheng-session-restorer`（`203d1df3…`）、`org.unixnu.icon-cache.generation.plist`（`a7223b3d8404`）均与 `cd88bg` 逐字节一致；
    - OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载（`mount | grep -i unixnu-os` 为空）。
- **下一步**：待用户确认平板处于 fastboot 并明确同意后，先查 `slot-retry-count:a`（若 `<= 4` 补 `fastboot set_active a`，绝不触碰槽位 b），再执行 `fastboot boot UniXNU/out/flash/boot-v4-payload.bigwin-cd88bh-preempt1-music-on.img` 上机验证：① Apple Music Phase B 走 `MZPlay.woa/music/fps` 直接出声（以及若 KSM 拒收时无缝回退 Widevine EME）；② Cyberpunk 2077 `1024×768` 在解除 CPU/L3 饥饿 + `gpu-preempt=1` + `scheduledPresent=YES` + `gop-timed-present=1` 下的帧率跃升（目标 19–21 FPS）与人群切片 6–7 恢复；③ Steam 悬停弹窗首帧黑闪改善与桌面流畅度。

### 0-cd88bg. Steam/UI 闪烁三项正确性修复 + `fca69623` BO-Slab + SM8550 GPU LLCC v4.1 + GPU DCVS 解耦 + 游戏 CPU/L3 效率拐点 + 测试镜像 `cd88bg-llcc-flicker-on` 离线审计 PASS（2026-12-08 21:33；已 RAM 启动，实测 2077 `16.68 FPS` / `LLCC v4.1` / `0` 挂起与 Music/弹窗诊断见 `0-cd88bh`）

- **`cd88bf-desktop-pr71-on` 实机评测、闪烁审计与 A740 HW-VSC 探针结论（2026-12-08 实机）**：
  1. **Cyberpunk 2077 `1024×768`（`Custom/Low`, `FSR2 Performance`, `Fullscreen`, 冷 `v34` 1,308 着色器）实测 `13.05 FPS`（`+23.5%` vs `cd85` `10.57 FPS`）**：`Min/Max 8.52/20.50`、`P50/P95/P99 72.04/117.35/151.64 ms`、`Max Spike 199.50 ms`（`-53.7%` vs `430.93 ms`）、`1,030` 帧 / `78.91 s`；PR #71 FastSync 消除 50.4% WFI（`100,736/200,000`）与 80.4% CCU 刷写（`160,898/200,000`），核内提交降至 `11.14 us/sub`，全程 0 `nmv2-err` 且仅 1 次已知初始化瞬态挂起（1 ms 恢复，无后续挂起）；退出时 `rc=134` (`SIGABRT`) 经 `Cyberpunk2077-2026-12-08-044230.ips` 确诊为全部 1,030 帧与 `summary.json`/`frames.csv` 落盘后的游戏内置 `GameModWorker` 退出堆释放 bug（`___BUG_IN_CLIENT_OF_LIBMALLOC_POINTER_BEING_FREED_WAS_NOT_ALLOCATED`，零 NativeMetal/Adreno/Jetsam 栈帧）。
  2. **与 `caihong`（SM8650 / A750 `29.61 FPS`）深度差距拆解**：22 拍活采显示 GPU `busy=88–93%`、GPU 芯片仅 `80.4–88.8 °C`（`therm_cap=0, cool=0`），却因 CPUSS `thermal_level=2`（CPU `89.6–95.9 °C`）被 `GpuDcvsPolicy.h` 硬锁在 `L4 (414 MHz)` 达 68% 时长（`-39%` 时钟，切片 4–5 达 `17.3 FPS` 而切片 6–7 被压至 `12.2/8.9 FPS`），同时缺少 SM8550 GPU LLCC（3.5 MiB SCID 9/11）与持续 GPU 渲染时的 CPU/L3 效率拐点共享热预算。
  3. **Steam/WindowServer UI 闪烁静态根因审计**：PR #71 引入三项 A740 正确性缺陷——① `emit_a740_barrier_ex` (`fast_ccu`) 在纯 CCU 目标阶段（`WAR FRAG->COLOR`、`RAW/WAW BLIT/COMPUTE->COLOR/DEPTH`）发 `CCU_INVALIDATE` 却跳过 `CCU_CLEAN`，叠加 `emit_sysmem_render_pass_end` 跳过刷写与跨色/深域 CCU 别名导致 CCU 脏行丢失；② SYSMEM Draw #0 跳过 `FB_FETCH_BARRIER` 破坏 `[[color(0..7)]]` 可编程混合；③ A740 Shared-RT UBWC 4.0 存在独立 `_internalUploadQueue` 无序 A2D blit 与 `MTLHeap` 未初始化 UBWC `0xFF` 标志面隐患。
  4. **A740 HW-VSC 实机 A/B 探针定性 `UNSAFE`**：在 `cd88bf`（`1024×768` 热 `v34`）强开 `NATIVE_METAL_DISABLE_HW_VSC=0` 进入 3D GMEM 渲染仅 ~11 s（`t=64s`, `gmem=8,434`, `gpu=86.0 °C`, `bo=3,025 MiB`, `hangs=0`）即发生硬冻结/重启，远低于温控/内存上限；确认 **A740 (`0x43050a01`) 默认必须严格保持 HW-VSC 与 GMEM+VSC HW LRZ 关闭**（仅保留显式 `NATIVE_METAL_DISABLE_HW_VSC=0` 调试开关）。**下次启动 macOS 清理待办**：从 APFS Data 保留的 `UserSettings.json.bak-vsc` 恢复原 `1524×1016` 设置、删除 `~/bench2077_vsc_*.{log,txt}`，并导出 `sysctl -b kern.unixnu_prev_log` 检查本次 A740 HW-VSC 崩溃尾部日志。
- **已合入本地的修复提交（零 AI 署名；未 push；未开 PR；Not run on hardware yet）**：
  - **`NativeMetal`（`local/integration-20261202-2077 @ 31a23c65d7d5290d65bae2f3393b8ab51623f620`）**：8 文件 `+1116/-46`，`cpp/air-to-nir/` 零改动（复用 `v34` `.nmir3` 种子）——
    - 修复 #1（`cpp/pm4-a740/src/ib_writer.cpp`）：强制 Turnip CCU clean-before-invalidate 不变量（含 `BLIT->DEPTH` 同步清 Color+Blit）；Fast Path B 收紧为同域 CCU 精确相等并分离跨色/深域刷新；`clean_ccu=false` 保护 GMEM mid-tile 屏障；
    - 修复 #2（`cpp/pm4-a740/src/{emitter,ib_writer}.cpp`）：SYSMEM pass 入口在 `sys_fb_tex_count > 0 || sys_fb_raster_order` 时发 `emit_a740_fb_fetch_barrier()`（+16 dw 预算）并清理脏色/Blit 状态；
    - 修复 #3（`NativeAdrenoMetalV2.mm`、`rust/{metal-plan,backend-xnu-adreno,native-metal-v2-ffi}`）：`nm_v2_resource_alloc_in_heap` 为无重叠堆范围初始化 UBWC 4.0 `0xFF` 标志面（跳过活跃/待销毁重叠别名）；`nm_v2_shared_rt_ubwc_allowed(chipId)` 在 A740 默认关 Shared-RT UBWC 4.0（保留 Private/Memoryless RT UBWC 4.0、A750 默认开及 `NATIVE_METAL_DISABLE_SHARED_RT_UBWC=0` opt-in）；
    - 移植 `breezeczz/NativeMetal @ fca69623` A740 BO-slab 增量（`>=16384 px` color UBWC 门槛、`!_smallSlab` purge 保护、`nm_v2_texture_root_token` slab 查找、`skipSlabZero` + `NM_LAYOUT_LINEAR`、`>=262144 px` RT 共享 IOSurface `kIOMapWriteCombineCache`；保留 `_hwSampleCount` 与桌面 GMEM 默认）；
    - 按实机探针结论保持 A740 HW-VSC 与 GMEM+VSC HW LRZ 默认严格关闭。
  - **`UniXNU-sheng`（`main @ 1fb8dc8381ef4c0e07c0afc00b2817799ade1bc7`）**：13 文件 `+1299/-30`，新增字符串/表全放 `__DATA_CONST,__const`（非代码 `__TEXT` 增量 `0 B`）——
    - **GPU DCVS 与 CPUSS `thermal_level <= 2` 解耦**（`package/{GpuDcvsPolicy.h,GpuPowerProbe.cpp}`）：解除 CPUSS 温控对 Adreno 740 `max_level` 与耦合 GMU HFI DDR IB 投票的限制，改由 GPU 自身 `90.5..95 °C` 曲线保护，保留 `thermal_level >= 3`（`TRAPPING->L2`/`SLEEPING->L1`）安全钳制与 `gpu-dcvs-cpuss-cap=1` 回退；
    - **SM8550 GPU LLCC v4.1 系统缓存**（`package/{GpuLlcc.h,GpuPowerProbe.cpp,BootDiagExport.c}`、`scripts/build-gop-legacy-display-27.py`）：按 mainline Linux v7.0.14 核验 4 banks `0x25000000` / 广播 `0x25800000` 与 `0x0401xxxx` 版本校验，激活 `SCID 9`（`LLCC_GPU`, 3,096 KiB）与 `SCID 11`（`LLCC_GPUHTW`, 512 KiB）并写 `GBIF_SCACHE_CNTL0/1`（`0x3c01=0x2500`/`0x3c02=0x1294a529`），含 4-bank 回读校验与失败回滚、`gpuRestart()` 重写、默认 `gpu-llcc=1`（`gpu-llcc=0` 回退）及 `[gpu llcc]` 诊断输出；
    - **持续 GPU 渲染 CPU/L3 效率拐点共享热预算**（`package/{ThermalPolicy.h,CpuFreqProbe.cpp}`）：仅在 `renderFraming && gpu_busy_pm >= 650`（滞回 `>= 550`）激活，对 `d2`（`2515.2..1920.0 MHz`）、`d1`（`2054.4..1651.2 MHz`）与 `L3`（`1344/1152 MHz`）做温控阶梯限频，不影响桌面突发、`HID_FULL` 与 CPU 敏感游戏，支持 `cpufreq-game-knee=0` 回退。（`gpu-owned-coherent=1` 已在 `BootWatchdogPolicy.c:84` 对 macOS 默认开启；`ShengBattmgr` 充电温控暂停延后独立验证。）
- **主机验证结果（`@verifier` 独立复核全通过）**：
  - `NativeMetal`：`verify_mesa_pin.py`（11/11）PASS、`verify_schemas.py`（4 schemas / 34 structs）PASS、`cargo test -p backend-xnu-adreno -p metal-plan --lib`（21+47=68/68）PASS、`cargo test -p native-metal-v2-ffi --features host-mock --lib` 33 PASS（含新增 `heap_ubwc_alloc_inits_flags_when_unaliased_and_preserves_live_overlap`；3 项为既有 PR #69/#70 基线漂移）、`pm4_a740_test`（ASan/UBSan `-Werror`，FastSync ON/OFF 双模式，含新增 `1f`–`1n` 用例）PASS、`run_objc_tests.py` 9/9 定向套件（含 `test_a740_shared_rt_ubwc_gate_small_slab_and_wc_iosurface`）PASS、`arm64e -fno-exceptions` 编译 0 禁用 stub；
  - `UniXNU-sheng`：全部 7 套核心主机 ASan/UBSan 套件 PASS（`check-gpu-dcvs-policy-host.py`、`check-gpu-power-host.py` 含 `gpu_llcc_host`、`check-thermal-policy-host.py`、`check-cpufreq-snapshot-host.py` 21/21 含 `game-knee-policy` 105 checks、`check-thermal-level-host.py`、`check-power-policy-host.py` 8440+44 checks、`check-log-formats.py` 119/119）；全量独立可运行 `check-*-host.py` 58/58 PASS。
- **测试启动镜像 `cd88bg-llcc-flicker-on` 已完整重编内核与载荷并通过全量离线审计（2026-12-08 21:32；Not run on hardware yet）**：
  - **启动镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bg-llcc-flicker-on.img`（`210,907,136` B，SHA-256 **`997be0bb5fd4c04867b92bc39b1dd8056ba35d1233f247462de6f71862e4434a`**，`v4`，UEFI kernel `1,185,465` B SHA-256 `e8c690a19beefe64a09f11e636be65fcdf4b59122b2f8472f5c70c00cdf1a1dc`，`signature 0`）；
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88bg-llcc-flicker-on.img`（`209,715,200` B，SHA-256 **`37e7f0f38b18c3550fc43ce06e48c58a53c2eec6f70511d1f6d2fced5334f8e6`**；只读基线 `payload.cd88bg-llcc-flicker-on-base.img` SHA-256 `427b58de0acc04f04cf08ea424e3f9fc236c3295b4ecb0500f63c57e08fb53ee`）；
  - **XNU 内核（完整重编）**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/kernel/kernel.macho`（`143,949,824` B，未封签 SHA-256 `cb6dd08b1df358226e5cf12603692a2e3da0da55f8c9868fe1bd8922a41a77d2`，载荷内封签后 SHA-256 `bbd70b0b8103fe134e7aacebfc59257e6ed727895d46a69245766fa52fa6c015`）；`com.apple.kernel` 非代码 `__TEXT` = `1,930,638` B（`0x1d758e`），余量 **`+14,962 B`**（较 `cd88bf` **0 B 增量**）；已核验新编 `GpuPowerProbe.o`（`717,352` B）/`CpuFreqProbe.o`（`346,560` B）/`BootDiagExport.o`（`360,448` B）及封签内外二进制字符串 `gpu-dcvs-cpuss-cap`、`gpu-llcc`、`cpufreq-game-knee`、`[gpu llcc]`、`gpu-dcvs-hid-boost`、`cpufreq-d0-hid-boost`、`locationd-state-fix`、`OS_ACTIVITY_MODE=off`、`/usr/libexec/locationd` 全部就位；
  - **构建日志与溯源**：`UniXNU/out/build-logs/cd88bg-llcc-flicker-on-{kernel,payload}-build.log`（均 `exit=0`）；`UniXNU/out/provenance/cd88bg-llcc-flicker-on{,-images}.json`；
  - **离线审计 ALL PASS**：
    - `bootimg-contents.py` PASS（ramdisk 与 `payload.cd88bg-llcc-flicker-on.img` 逐字节一致）；
    - `unixnu.toml`：`theme="oc-like"`，`args`（`890 B` / 配置行 `899 B <= 994 B`，`audio=4`、`awdl=1`，无 `data-reset`/`audio=12`）与 `scripts/baselines/awdl-on.args` 逐字节一致；
    - `kernel.macho.trustcache`：`valid_like_the_loader` PASS（`451,820` B，SHA-256 `e0635a9b4445378fdd2e26d0dac1f14f52cf1ae3314261fea7eb3379b7bd9b44`，4 个 v2 模块 `[18568, 144, 87, 22]`，18,818 条唯一严格升序 hash）；
    - `NGPUADD2`（`kernel.macho.gpuaddon`，`412` 项，`17,694,640` B，SHA-256 `1343391d2b7c3f28b15789c8b32248562033c2ba9ec481aae1d0cde876b102c4`）：与 `cd88bf` 逐项对比共 **`409` 项逐字节未变（含 308/308 `v34` `.nmir3` 种子完整复用）**，**仅变更 `NativeAdrenoMetal.bundle` 内 3 个文件**（`NativeAdrenoMetal` `361df83ab927 -> 49b85cb70690`、`gpu-build.json` `36753d8fc51d -> 794247ee7dae`、`CodeResources` `9dd3451bde58 -> 88c2bd992d9a`）；**22/22 Mach-O** `codesign --verify --strict` PASS 且 **22/22** 命中 `trustcache`（`missing=0`）；新 `NativeAdrenoMetal` `driver_rev=31a23c65d7d5`、`cdhash=03469b3892e5b5f709734346ad28102f3885e2c0`、`signed_executable_sha256=49b85cb70690794bbef2ee345170069c7eef716cb4437be852d03cbe6493402d`（与 `bundle-receipt.json` 严格一致，`objc_sync_imports=0`、`objc_msgsend_stubs=0`、`cxx_objc_personality_imports=0`）；`308/308` `.nmir3` 种子（`air_cache_tar_sha256=771cd7c743fc969756cc9919236ccf8a02d6018b49b34aaa64ab7b07a801ff10`，头校验 `magic=0x43414d4e`、`fmt=11`、`cabi=5`、`chip=0x43050a01`）；`ShengAudio.driver`（`e1aadd7a…`）、`libunixnu_music_bridge.dylib`（`29e782c9…`）、`unixnu-corefp-helper`（`7efdb999…`）、`sheng-session-restorer`（`203d1df3…`）、`org.unixnu.icon-cache.generation.plist`（`a7223b3d8404`）均与 `cd88bf` 逐字节一致；
    - OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载（`mount | grep -i unixnu-os` 为空）。
- **下一步**：待用户确认平板处于 fastboot 并明确同意后，先查 `slot-retry-count:a`（若 `<= 4` 补 `fastboot set_active a`，绝不触碰槽位 b），再执行 `fastboot boot UniXNU/out/flash/boot-v4-payload.bigwin-cd88bg-llcc-flicker-on.img` 上机验证：① 进系统先恢复 `UserSettings.json.bak-vsc`、清理 `~/bench2077_vsc_*.{log,txt}` 并导出 `sysctl -b kern.unixnu_prev_log` 检查前次 HW-VSC 探针崩溃日志；② 验证 Steam/WindowServer UI 闪烁消除与 `[gpu llcc]` 激活状态；③ 重跑 Cyberpunk 2077 `1024×768` 基准测试验证 GPU DCVS 解耦 + SM8550 GPU LLCC + CPU/L3 游戏拐点叠加后的持续帧率提升（目标较 `13.05 FPS` 进一步跃升）。

### 0-cd88bf. 桌面 GPU DCVS HID/三态 `display-wake` + `d0` HID 提频 + `NativeMetal` PR #71 整合（A740 HW-VSC 门控与 `v34` AIR 种子）+ 测试镜像 `cd88bf-desktop-pr71-on` 离线审计 PASS（2026-12-08 19:39；已 RAM 启动，2077 `13.05 FPS` 实测、Steam 闪烁审计与 HW-VSC 探针结论见 `0-cd88bg`）

- **实机故障根因定位与事件记录（`cd88be-steam-wifi-on` 上机实测）**：
  1. **系统设置左侧边栏切换明显卡顿**：实机采得 89/89 帧 GPU fence 等待 `>= 8 ms`（均 `16.92 ms`/帧，100% `+3`/`4+` vsync 滞后），`.appex` 切换耗时 `568–1734 ms`，`[gpu dcvs]` 显示 `level=3 touch=0 disp_wake=0 disp_boost=0`。定位 3 处根因：
     - `UniXNU-sheng/package/GpuPowerProbe.cpp` 仅监听触屏 `native_hid_input_events[6]`，完全忽略键盘盖触控板/键盘（`native_keyboard_hid_stats[1]`）与 HID 按键（`[4]+[5]`），导致触控板操作全程 `touch=0`；
     - PR #177 MC120 默认 `gpu-dcvs-display-wake=0` + `active-min=3`（`348 MHz`）使桌面停顿 400 ms 即掉至 L3 并休眠 100 ms、忽略 `sheng_gpu_note_display_wait()`（`disp_hint=17353`），WindowServer 133-pass Liquid Glass 帧被迫在半频运行；
     - `UniXNU-sheng/package/CpuFreqProbe.cpp` 在 `HID_FULL` 跳过 `d0`（独立 `VDD_APC0` 电源轨的 3× A510 E 核停在 `787 MHz`），拖慢 ExtensionKit `.appex` 对 E 核系统守护进程（`cfprefsd`/`lsd`/`tccd`/`runningboardd`/`opendirectoryd`）的 ~14 次同步 XPC 往返；同时 `NativeMetal` 尚未整合上游 PR #71 的 WindowServer SYSMEM FastSync 与 Multi-tile Linear UI 路由优化。
  2. **附记（`cd88be` Cyberpunk 2077 `1280x720` 基准测试黑屏重启回 fastboot）**：在 `cd88be-steam-wifi-on` 启动前基线正常（`gpu=49.9 °C`、`cpu3-6=63.4 °C`、`vm.swapusage=0.00M`、`ktrace.state=0`、外接充电 45%，`UserSettings.json` 已备份至 `UserSettings.json.bak-bench2077`），首次拉起 `./Cyberpunk2077 -benchmark -skipStartScreen`（面对冷 v33 AIR 编译）后 `+0..226 s` 内黑屏并直接重启进 fastboot（待下次启动 macOS 后检查 `/Library/Logs/DiagnosticReports/*panic*` / `Jetsam*` 与 `/tmp/bench2077_*` 落盘日志，并从 `UserSettings.json.bak-bench2077` 恢复原设置）。
- **已合入本地的修复提交（零 AI 署名；未 push；未开 PR；Not run on hardware）**：
  - **`UniXNU-sheng`（`main @ b3ec30df048d052315400fea8abafd06942b9c0c`）**：`perf(gpu,cpufreq): add desktop HID boost, tri-state display-wake, and d0 HID floor`（7 文件 `+292/-19`，新增 boot-arg 字符串置于 `__DATA_CONST,__const`，零非代码 `__TEXT` 增量）：
    - `package/GpuPowerProbe.cpp` + `package/GpuDcvsPolicy.h`：弱引用 `native_keyboard_hid_stats[6]` 与 `sheng_sched_has_active_gpu_render()`，默认 `gpu-dcvs-hid-boost=1` 同步监听触屏/触控板/键盘/按键；将 `gpu-dcvs-display-wake` 升级为三态默认 `1`（`SHENG_GPU_DISPLAY_WAKE_DESKTOP`：仅 `!active_gpu_render && thermal_level == 0 && power_mode == AUTO && !panel_off` 时唤醒 `waitForGpuDemand()` 并提至 L8 680 MHz，400 ms 空闲回落 L3；`0` 全关、`2` 含游戏全开），完整保留 MC120/3D 游戏、LPM、热压与熄屏策略；
    - `package/CpuFreqProbe.cpp`：新增 `cpufreq-d0-hid-boost=1`（支持 `=0` 回退），在桌面 `HID_FULL`（`!hasGpuRender && !panelOff && effPressure == 0 && powerMode == AUTO`）期间将独立电源轨 `d0` 抬至 `>= 75% effMax`（2016 MHz LUT 下 `1536 MHz`，严格受 `effMax` 与热限频钳制），游戏/LPM/熄屏/热压下自动抑制。
  - **`NativeMetal`（`local/integration-20261202-2077 @ 19cc7a1b3abeee56207c0b58a8560ac6528fdfad`）**：`feat(nmv2): integrate upstream PR #71 with A740 HW-VSC gating and compressed view/copy fixes`（21 文件 `+3889/-670`，整合上游 `UniXNU/NativeMetal` PR #71 `119cfa7`/`ff59e20`/`afb24c3`/`3298298`）：
    - 启用 A740 安全优化：Turnip SYSMEM FastSync 与 CCU 屏障（A740 用 `CACHE_FLUSH7`）、Multi-tile Linear 1..16-draw UI SYSMEM 路由、栈上 `bunch[100]`、两遍去重 pre-pass 冒险提升、独立 D/S RO、`PASS_FLAG_COLOR_FEEDBACK`、`RealtimeExecutor::enqueue` TLS RT 策略缓存、反射纹理槽掩码 `_usedTexSlotMaskLo/Hi`、首绘 `FB_FETCH_BARRIER` 跳过、`opt_undef_phi_cycles`（`air-to-nir-v34-*`）、ETC2/EAC/ASTC/PVRTC1、FramePacing HUD、Shared-RT UBWC 4.0（含 `NATIVE_METAL_DISABLE_SHARED_RT_UBWC=1` 开关）；
    - 严守 A740 安全不变量并修补 PR #69/#71 漏口与回归：保留 `185f18d` 芯片感知单采样（A740 `YES` / A750 `NO`）与 `nm_air_precompile.cpp` 对齐、`7fe4330` Steam AIR/MTLB、`4298c47` `_hwSampleCount`、IOSurface active-RO/RW 回退、`adcce30` `-fno-exceptions`（0 personality/throw/sync/msgsend stub）、`scheduledPresent=NO` 默认；将 PR #71 未门控的 HW-VSC 与 GMEM+VSC HW LRZ（含 8 MiB `vsc_bo`）在 A740 上默认关闭（`NATIVE_METAL_DISABLE_HW_VSC=0` 可 opt-in，A750 默认保持开启）；修复 `resource_create_view_impl` 线性压缩视图校验、`NM_CMD_BLIT_COPY_TEXTURE` raw-block 压缩纹理拷贝别名与 `fail_site.hpp`。
- **主机验证结果（`@verifier` 独立复核全部 PASS；Not run on hardware）**：
  - `UniXNU-sheng`：6 套 ASan/UBSan 主机测试全部 **PASS**（`check-gpu-dcvs-policy-host.py` 含三态 `DisplayWake`、`check-gpu-power-host.py`、`check-cpufreq-snapshot-host.py` 20/20 场景含 `desktop-framing-no-choke` 109 checks 与 `d0-hid-boost` 49 checks、`check-thermal-policy-host.py`、`check-thermal-level-host.py`、`check-power-policy-host.py` 8440+44 checks）；
  - `NativeMetal`：`verify_mesa_pin.py`（11/11）PASS、`verify_schemas.py`（4 schemas / 34 structs）PASS、`arm64e -fno-exceptions -Werror` 编译 0 禁用导入 PASS、`cargo test -p backend-xnu-adreno -p metal-plan --lib`（20+47=67/67）PASS、`cargo test -p native-metal-v2-ffi --lib` 32 PASS（`bc1_to_bc7` 与 `DrawBundle` PASS，3 项为 PR #69/#70 既有主机 mock 基线漂移）、`pm4_a740_test.cpp`（ASan/UBSan，默认 FastSync 与 `NATIVE_METAL_DISABLE_FAST_SYNC=1` 双模式）PASS、`test_air_v6_unit.cpp` 40+ PASS（含全部 3 项 v24 Steam 与 `v34 + opt_undef_phi_cycles` 测试；3 项为既有 `upstream/2077` 基线漂移）、`run_objc_tests.py` 6/6 定向套件 PASS。
- **测试启动镜像 `cd88bf-desktop-pr71-on` 已完整重编内核与载荷并通过全量离线审计（2026-12-08 19:38；Not run on hardware）**：
  - **启动镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bf-desktop-pr71-on.img`（`210,907,136` B，SHA-256 **`1f896cadaeb3735ec912a26e43af036a89ca654af74ebb91fc7319582f27d465`**，`v4`，UEFI kernel `1,185,465` B SHA-256 `e8c690a19beefe64a09f11e636be65fcdf4b59122b2f8472f5c70c00cdf1a1dc`，`signature 0`）；
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88bf-desktop-pr71-on.img`（`209,715,200` B，SHA-256 **`456642356ee0031970eb53f221b3df45b226cc5a5c9520d1fd0a3997146b838e`**；只读基线 `payload.cd88bf-desktop-pr71-on-base.img` SHA-256 `4ae78be3b46b338f986bb6d85bf2c2c230f7e403b23bd08a3f9d14e3fb09a485`）；
  - **XNU 内核（完整重编）**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/kernel/kernel.macho`（`143,933,440` B，未封签 SHA-256 `c6511882af23e837a3ef7fd176d83cc4b8d1978ee006f10fc163d16e7ed8d2fc`，载荷内封签后 SHA-256 `83a175ca09a9a3d06892a74f331f38f34d4cf421587e3889c81a43de1af8eb4a`）；`com.apple.kernel` 非代码 `__TEXT` = `1,930,638` B（`0x1d758e`），余量 **`+14,962 B`**（0 B 增量）；已核验新编 `GpuPowerProbe.o`（`694,768` B）/`CpuFreqProbe.o`（`341,608` B）及封签内外二进制字符串 `gpu-dcvs-hid-boost`、`cpufreq-d0-hid-boost`、`locationd-state-fix`、`OS_ACTIVITY_MODE=off`、`/usr/libexec/locationd` 全部就位；
  - **构建日志与溯源**：`UniXNU/out/build-logs/cd88bf-desktop-pr71-on-{kernel,payload}-build.log`（均 `exit=0`）；`UniXNU/out/provenance/cd88bf-desktop-pr71-on{,-images}.json`；
  - **离线审计 ALL PASS**：
    - `bootimg-contents.py` PASS（ramdisk 与 `payload.cd88bf-desktop-pr71-on.img` 逐字节一致）；
    - `unixnu.toml`：`theme="oc-like"`，`args`（`890 B` / 配置行 `899 B <= 994 B`，`audio=4`、`awdl=1`，无 `data-reset`/`audio=12`）与 `scripts/baselines/awdl-on.args` 逐字节一致；
    - `kernel.macho.trustcache`：`valid_like_the_loader` PASS（`451,820` B，SHA-256 `7da7059433665e0e0e12ce69ce876d9ce23661ee65a6cf13a7514bbc83a3d592`，4 个 v2 模块 `[18568, 144, 87, 22]`，18,818 条唯一严格升序 hash）；
    - `NGPUADD2`（`kernel.macho.gpuaddon`，`412` 项，`17,693,400` B，SHA-256 `350103f2beda16e9cac20008f7093d1a05015a9c8af26b5a20dda3a0e14cf9dc`）：与 `cd88be` 逐项对比共 `101` 项逐字节未变，仅变更 `NativeAdrenoMetal.bundle` 内 3 个文件（`NativeAdrenoMetal`、`gpu-build.json` SHA-256 `36753d8fc51d`、`CodeResources` SHA-256 `9dd3451bde58`）与全新重编的 `308/308` 个 `v34` `.nmir3` 种子（与 `cd88be` `v33` 键重叠 `0/308`）；**22/22 Mach-O** `codesign --verify --strict` PASS 且 **22/22** 命中 `trustcache`（`missing=0`）；新 `NativeAdrenoMetal` `driver_rev=19cc7a1b3abe`、`cdhash=a3c347cae97e284eb8e73a3aa22e342b5929cae8`、`signed_executable_sha256=361df83ab92792a26601bf53845fb1adab4097cfa3b9e3c7c9df0c768fb7d5ff`（与 `bundle-receipt.json` 严格一致，`objc_sync_imports=0`、`objc_msgsend_stubs=0`、`cxx_objc_personality_imports=0`）；`308/308` `.nmir3` 种子（`air_cache_tar_sha256=771cd7c743fc969756cc9919236ccf8a02d6018b49b34aaa64ab7b07a801ff10`，较 `cd88be` `e7689d28…` 已更新，头校验 `magic=0x43414d4e`、`fmt=11`、`cabi=5`、`chip=0x43050a01`）；`ShengAudio.driver`（`e1aadd7a…`）、`libunixnu_music_bridge.dylib`（`29e782c9…`）、`unixnu-corefp-helper`（`7efdb999…`）、`sheng-session-restorer`（`203d1df3…`）、`org.unixnu.icon-cache.generation.plist`（`a7223b3d8404`，PR #332 桶循环）均与 `cd88be` 逐字节一致；
    - OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载（`mount | grep -i unixnu-os` 为空）。
- **下一步**：待用户确认平板处于 fastboot 并明确同意后，先查 `slot-retry-count:a`（若 `<= 4` 补 `fastboot set_active a`，绝不触碰槽位 b），再执行 `fastboot boot UniXNU/out/flash/boot-v4-payload.bigwin-cd88bf-desktop-pr71-on.img` 上机验证：① 系统设置左侧边栏切换流畅度以及 `[gpu dcvs]`（`touch>0`、`disp_wake>0`、`disp_boost>0`）、`[mfb lag]` 与 `d0` HID 提频改善；② `NativeMetal` PR #71 SYSMEM FastSync / Multi-tile Linear UI 路由 / `v34` AIR 种子命中无渲染回归；③ 检查前次 `cd88be` 2077 720p 黑屏重启是否留有 `/Library/Logs/DiagnosticReports/*panic*` / `Jetsam*` 并从 `UserSettings.json.bak-bench2077` 恢复原 2077 设置。

### 0-cd88be. Steam 小纹理 MSAA `_hwSampleCount` 修复 + `locationd` `os_state` 死锁根除 + Wi-Fi Apple80211 三项协议修复 + 测试镜像 `cd88be-steam-wifi-on` 离线审计 PASS（2026-12-08 18:27；已 RAM 启动，桌面边栏卡顿画像与 2077 720p 黑屏事件见 `0-cd88bf`）

- **实机故障根因定位（`cd88bd-steam-air-on` 实机排查）**：
  1. **Steam 顶部 ~100px 与底部 ~50px 栏位纯黑**：`cd88bd` 已使 Steam `CreateMslShader` 错误由 4,059 降至 0，但剩余 **179/179** 次 NativeMetal CB 失败全为 `stencil attachment hardware sampleCount must match render pass sampleCount`。根因：`NativeAdrenoMetalV2.mm` 的 `newLinearTextureWithDescriptor:` 在 A740 单采样降级下将 `reqSampleCount=4` 降为 `sampleCount=1`，但 `<= 64 KiB` 小纹理（如 Steam ~1280×50 / ~1280×100 `Stencil8` 顶/底栏）走 small-slab 快速路径时漏设 `tex->_hwSampleCount = (uint32_t)sampleCount;`；`nm_v2_tex_hw_sample_count()` 见 `_hwSampleCount == 0` 回退为 `desc.sampleCount = 4`，与 `> 64 KiB` 颜色附件（`_hwSampleCount = 1`）冲突，整条 CB 被渲染通道校验拒收。同步审计发现其余 6 处 buffer-backed 与 IOSurface `[[NMV2Texture alloc] init]` 路径亦未显式设置 `_hwSampleCount = 1u`。
  2. **切换物理 Wi-Fi 网络环境后状态栏图标不热更新、SSID 不同步、系统设置 Wi-Fi 不同步**：
     - **主根因（`locationd` AB-BA 死锁级联）**：实机 `Wi-Fi_*.spin` 内核栈快照与 `sample WiFiAgent` 证实 `locationd [153]` 在开机 48 秒后发生永久 AB-BA 死锁——主线程 `Thread 0x387` 在 `CFRunLoop` 的 `SCNetworkReachability` 回调（`reachPerformAndUnlock`）中经 `[CLDispatchSilo sync:]` 对 `CLDispatchSilo` 队列做 `dispatch_sync`（`kevent_id` 等待 `0xe09`），同时 `Thread 0xe09`（`com.apple.libtrace.state.block-list`）因 `os_log_fault`（`routined`/`nearbyd` 请求 macOS 缺失的 `SafetyMonitorLocationBundle.bundle`/`UWBRegulatory.bundle`）触发 `___os_state_request_for_self_block_invoke` 调用 `dispatch_sync` 指向主队列（`__ulock_wait` 等待 `0x387`）。死锁卡死 `com.apple.locationd.desktop.synchronous`，导致 `WiFiAgent` 串行队列 `com.apple.wifi-agent` 永久挂起（`ControlCenter` 80 s 超时→状态栏图标/SSID 冻结为空）且 `airportd` 15 条线程（含 `com.apple.wifi.preferences`）永久挂起（系统设置 `Wi-Fi` 4 s 超时与百余次 `[BUG] ORPHANED REQUEST`→设置状态不同步）。
     - **驱动 / 用户态客户端三项协议缺陷（实机日志 + `IO80211`/`CoreWiFi`/`airportd` 反汇编核实）**：
       - `ShengEthernet.cpp` (`ShengWifiUserClient::request`)：`Apple80211IOCTLGetWrapper` 对带缓冲区 GET（`1..0x3c00 B`）填 `sent = req_len`、`room = req_len`，而标量 `req_val` GET 留 `sent = 0`、`room = 4`。原 `room > 4` 判断将 `<= 4 B` 缓冲区 GET 的 `length` 归零，导致 3 字节 `APPLE80211_IOC_COUNTRY_CODE`（51）每次均因 `rq.req_data == 0` 报 `EINVAL`（`-3900`）。
       - `WifiNet.cpp` (`post_link_down` / `on_connect_done`)：`APPLE80211_M_BSSID_CHANGED` 发送 0 字节而非 28 字节结构体（`CWFXPCRequestProxy.m:3329` 报 `expected=28, actual=0`；经宿主 `CoreWiFi` `CWFDescriptionForApple80211BSSIDChangeReason` 验证偏移 `0x18` 为 `uint32_t reason`：`2 = LINK_DOWN`、`3 = LINK_UP_JOIN`）。
       - `WifiNet.cpp` (`kPowerSave`)：`airportd` `psCallback` 在电池供电下发 `mode = 7`（`APPLE80211_POWERSAVE_MODE_MAX_THROUGHPUT`），原 `mode > 2u` 校验拒绝并返回 `-3900`。
- **上游查重（查过，没有）**：`git fetch --all --prune` 同步并检索 `UniXNU/*`、`UniXNU/NativeMetal`（`main`/`2077`/`feat/a740-bringup`）、`UniXNU/LLM-Docs`、`UniXNU/Ath12kWifi`、`UniXNU-sheng`、`UniXNU-sm8550-common` 以及 `gh search prs` 覆盖 `UniXNU` / `CrossDarwin` / `rponeawa` / `steelbrain/metal2vulkan`——上述 4 项问题均无现成上游修复。
- **已合入本地的修复提交（零 AI 署名；未 push；未开 PR）**：
  - **`NativeMetal`（`local/integration-20261202-2077 @ 4298c47aa93b689850aaeeb69f1c5bcfb63844ac`）**：`fix(objc): set _hwSampleCount on small-slab, buffer, and IOSurface textures`
    - `objc/NativeAdrenoMetalV2/NativeAdrenoMetalV2.mm`：small-slab 路径补写 `tex->_hwSampleCount = (uint32_t)sampleCount;`，其余 6 处 buffer-backed / IOSurface 路径补写 `tex->_hwSampleCount = 1u;`；
    - `objc/NativeAdrenoMetalV2/tests/nmv2_objc_runtime_test.mm`：`test_r7_single_sample_and_staging_pool` 新增 Guardrail 2b 回归测试（1280×48 4x MSAA BGRA8 + 1280×48 4x MSAA `Stencil8` small-slab 渲染通道）。
  - **`UniXNU-sheng`（`main @ 27797d7a5a06b46bece8f4b8dadd9269652f4e06`）**：`fix(wifi): fix <=4B IOUC GET length, 28B BSSID_CHANGED payload, and powersave mode 7`
    - `package/ShengEthernet.cpp`：`else if (sent) length = sent < room ? sent : room;` 保留 `<= 4 B` 缓冲区 GET 长度；
    - `package/WifiNet.cpp`：发送 28 字节 `bssid_changed_event`（`LINK_DOWN=2` / `LINK_UP_JOIN=3`），断链与 `kScanCacheClear` 清空 `gAir`/`gLastPsScanMs`，`kPowerSave` 接受 `0..7` 且仅在省电模式 `1`/`2` 或 `SHENG_PM_LOW_POWER` 下做 60 s 已连接扫描限流；
    - `scripts/check-wifi-association.py` 与 `scripts/check-wifi-awdl-host.py`：补充上述协议与不变量主机单测。
  - **`UniXNU`（`main @ 1fce41a24de108d6e9e6b8338619a92be60e1d14`）**：`fix(macos,xnu): prevent locationd AB-BA deadlock between reachability and os_state dumps`
    - `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-locationd-state-deadlock.patch` + `profiles/os/macos-27.3-26C5035r/patches/xnu/series`：在 `exec_extract_strings` 中对 `/usr/libexec/locationd` 注入 `OS_ACTIVITY_MODE=off`（默认开启，boot-arg `locationd-state-fix=0` 可关闭；宿主 `libsystem_trace.dylib` 实测确认 `OS_ACTIVITY_MODE=off` 保留 `os_state_add_handler` 非零句柄同时使 `_os_state_request_for_self` 在 `mode & 0x500` 处直接返回，零 AMFI/ABI/trustcache 改动）。
- **主机验证结果（全部 PASS；Not run on hardware）**：
  - `NativeMetal`：`tools/verify_schemas.py` **PASS**；`cargo test -p backend-xnu-adreno -p metal-plan --lib` **20+46 PASS**；`tools/run_objc_tests.py` 6 组定向套件（含新增 1280×48 4x MSAA `Stencil8` small-slab 测试 `test_r7_single_sample_and_staging_pool`、`test_chip_aware_single_sample_and_air_flags`、`test_windowserver_linear_textures_all_geometries`、`test_iosurface_active_ro_then_rw_shadow_fallback`、`test_buffer_tracking_root_token_nocopy_and_small_slab`、`test_depth_stencil_buffer_texture_copies`）全部 **PASS**。
  - `UniXNU-sheng`：`check-wifi-association.py`（ASan/UBSan）、`check-wifi-awdl-host.py`（1,657 checks + static invariants）、`check-wifi-link-host.py`、`check-wifi-scan-host.py`、`check-wifi-scan-policy-host.py`、`check-wifi-scan-result-host.py`、`check-wifi-rx.py`、`check-wifi-control.py`、`check-wifi-dma.py`、`check-wifi-log-export-host.py` 全部 **PASS**。
  - `UniXNU`：`macos-locationd-state-deadlock.patch` 对接 `macos-music-bridge-inject.patch` 后 `patch --batch --fuzz=0 --dry-run` **PASS**；`test-runtime-inputs.py` **7/7 OK**；宿主 `libsystem_trace.dylib` 实测 `OS_ACTIVITY_ENABLE_DYNAMIC=1 OS_ACTIVITY_MODE=off` 返回 `handle=1`、`enabled=0` 且 `_os_state_request_for_self` 短路。
- **测试启动镜像 `cd88be-steam-wifi-on` 已完整重编内核与载荷并通过全量离线审计（2026-12-08 18:26；Not run on hardware）**：
  - **启动镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88be-steam-wifi-on.img`（`210,907,136` B，SHA-256 **`f199562cff676d70ede55e711341fe6d8677cbeecab3e55b9a186a41167f178a`**，`v4`，UEFI kernel `1,185,465` B SHA-256 `e8c690a19beefe64a09f11e636be65fcdf4b59122b2f8472f5c70c00cdf1a1dc`，`signature 0`）；
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88be-steam-wifi-on.img`（`209,715,200` B，SHA-256 **`965b43f37a8ad85cb79fde640043f8873365b39ccb68b3ae8fba4fb8a4f709a8`**；只读基线 `payload.cd88be-steam-wifi-on-base.img` SHA-256 `8ce2618de3d8bde70faa9bbbd052f2a2c37c1a28ee454f3f6d1f6e0e22718968`）；
  - **XNU 内核（完整重编）**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/kernel/kernel.macho`（`143,933,440` B，未封签 SHA-256 `8003b9ce6f8f4f6c90e57c1f4cb55d308007d8d76a5acb814bbf42024bb98dc1`，载荷内封签后 SHA-256 `27fe51e7b7de19863dc879eb711d4eea4a33ebc69d19a9e54683759c27fbeae3`）；`com.apple.kernel` 非代码 `__TEXT` = `1,930,638` B（`0x1d758e`），余量 **`+14,962 B`**；`nm`/二进制核验 `_exec_extract_strings.{kLocdArg,kLocdPath,kLocdEnv,locd_fix_enabled}`（`locationd-state-fix` / `OS_ACTIVITY_MODE=off` / `/usr/libexec/locationd`）及新编 `WifiNet.o`（`post_link_down` 清 `gAir`/`gLastPsScanMs` + 28 B `BSSID_CHANGED`）/`ShengEthernet.o`（`ShengWifiUserClient`）全部编入；
  - **构建日志与溯源**：`UniXNU/out/build-logs/cd88be-steam-wifi-on-{kernel,payload}-build.log`（均 `exit=0`）；`UniXNU/out/provenance/cd88be-steam-wifi-on{,-images}.json`；
  - **离线审计 ALL PASS**：
    - `bootimg-contents.py` PASS（ramdisk 与 `payload.cd88be-steam-wifi-on.img` 逐字节一致）；
    - `unixnu.toml`：`theme="oc-like"`，`args`（配置行 `899 B <= 994 B`，`audio=4`、`awdl=1`，无 `data-reset`/`audio=12`）与 `scripts/baselines/awdl-on.args` 逐字节一致；
    - `kernel.macho.trustcache`：`valid_like_the_loader` PASS（`451,820` B，SHA-256 `43baacde350a83a9d42226410c2b82e2134926d022e8966854ae414c5e832d72`，4 个 v2 模块 `[18568, 144, 87, 22]`，18,818 条唯一 hash）；
    - `NGPUADD2`（`kernel.macho.gpuaddon`，`412` 项，`17,668,712` B，SHA-256 `7da4049d8d63b5a2a81e9d7e81bd4d7e0e8305a70cbedcbb8457bfc7a8b67ec1`）：与 `cd88bd` 逐项对比**仅有 `NativeAdrenoMetal.bundle` 内 3 个文件变更**（`NativeAdrenoMetal`、`gpu-build.json` SHA-256 `fd707295…`、`CodeResources`）；22/22 Mach-O `codesign --verify --strict` & `trustcache` 全命中（`missing=0`）；新 `NativeAdrenoMetal` `driver_rev=4298c47aa93b`、`cdhash=b649b33bbcdd35632db6f561e521ec13396420d2`、`signed_executable_sha256=b3e46528ae2242e729817609c208534e3a7461886aa363d0e56a3c1ab3779fe8`（与 `bundle-receipt.json` 严格一致，0 禁用 stub）；`308/308` `.nmir3` 种子（`magic=0x43414d4e`、`fmt=11`、`cabi=5`、`chip=0x43050a01`）、`ShengAudio.driver`（`e1aadd7a…`）、`libunixnu_music_bridge.dylib`（`29e782c9…`）、`unixnu-corefp-helper`（`7efdb999…`）、`sheng-session-restorer`（`203d1df3…`）、`org.unixnu.icon-cache.generation.plist`（上游 PR #332 桶循环）全部完整保留；
    - OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载（`mount | grep -i unixnu-os` 为空）。
- **下一步**：待用户让平板进入 fastboot 并明确同意后，先查 `slot-retry-count:a`（若 `<= 4` 补 `fastboot set_active a`，绝不触碰槽位 b），再执行 `fastboot boot UniXNU/out/flash/boot-v4-payload.bigwin-cd88be-steam-wifi-on.img` 上机验证：① Steam 顶/底栏渲染恢复正常且无 `stencil attachment hardware sampleCount` 失败；② 物理切换 Wi-Fi 网络环境后状态栏图标、SSID 与系统设置 Wi-Fi 同步热更新（`locationd` 无死锁，`WiFiAgent`/`airportd` 不挂起，无 `expected=28, actual=0` / `COUNTRY_CODE -3900` / `kPowerSave mode=7 -3900`）。待上机实测通过并经用户确认后再决定是否向 `UniXNU` / `UniXNU-sheng` / `UniXNU/NativeMetal`（及同步文档 `UniXNU/LLM-Docs`）推送并开 PR。

### 0-cd88bd. Steam Chromium/ANGLE 内联汇编 (`__asm__("")`) + SDL3 MTLB v2.2 无 `MDSZ` + AIR 1.8 `METADATA_OLD_NODE` 三项修复 + 仅更新 payload 镜像 `cd88bd-steam-air-on` 离线审计 PASS（2026-12-08 16:30；Not run on hardware）

- **问题根因与上游核查**：
  - 用户在 `cd88bc-iconcache-on` 桌面运行 Steam（`steam_osx` + `Steam Helper` Chromium 126 / CEF ANGLE Metal + `libSDL3.dylib` 3.4.0）时出现库封面大面积空白、侧边栏文字残缺、底栏黑块等异常渲染。
  - 通过实机截屏、CEF/NativeMetal 统一日志以及提取 25 份 Steam ANGLE 真实片段着色器与 `libSDL3.dylib` 内嵌 MTLB 切片，定位出 `NativeMetal/cpp/air-to-nir` 的三项独立缺陷（上游 `UniXNU/NativeMetal` `main` / PR `#71` 及 `UniXNU/LLM-Docs` 查过，没有对应修复）：
    1. **Chromium/ANGLE Metal `__asm__("")`（`CST_CODE_INLINEASM = 30`）导致 4,059 次着色器编译失败**：ANGLE Metal 在 GLSL→MSL 循环体内注入空内联汇编 `__asm__("")` 保证前向进展；`bitcode_reader.cpp` 未处理 `CST_INLINEASM*`（18/23/28/30），回落为 `ValueKind::Invalid`，`air_to_nir.cpp` 的 `InstKind::Call` 报 `NM_AIR_ERR_UNSUPPORTED_OPCODE` (`"indirect/unknown function call"`)，导致 12/25 份含循环的 Steam UI/文本/模糊/渐变着色器全部失败、Skia 丢弃对应绘制。
    2. **`libSDL3.dylib` 内嵌 MTLB v2.2 缺失 `MDSZ` 标签**：`Steam Helper` 加载 `SDL_Solid_vertex` 等 7 个 SDL 渲染器着色器与 6 个 SDL_GPU Blit 着色器时，`mtlb_parser.cpp` 强依赖 `MDSZ` 标签，导致 `has_bitcode=false` 并报 `"metallib function has no AIR bitcode payload"`。实测验证 7/7 函数的 `HASH` 均精确匹配相邻唯一 `OFFT` 之间的 16 字节对齐跨度（含尾部零填充）。
    3. **`libSDL3.dylib` 渲染器切片采用 AIR 1.8（`air64-apple-macosx10.11.0`）旧版 `METADATA_OLD_NODE`（code 8）**：修复 `MDSZ` 后，端到端编译真实 `libSDL3.dylib` 时捕获到 `SDL_Solid_*`/`SDL_Copy_*`/`SDL_Palette_*`/`SDL_YUV_*`/`SDL_NV12_*` 全部使用 LLVM 3.x `METADATA_OLD_NODE`（`[n x (type_id, val_id)]`），原 `parse_metadata_block` 回落 `default:` 造成 `!air.vertex`/`!air.fragment` 元数据节点为空。
- **已合入本地的修复提交（零 AI 署名；未 push）**：
  - **`NativeMetal`（`local/integration-20261202-2077 @ 7fe43308ec5379d2fdcc1a3bcb2962a1f4c86f66`）**：`fix(air-to-nir): support empty inline asm, MTLB v2.2 without MDSZ, and AIR 1.x OLD_NODE metadata`
    - `cpp/air-to-nir/include/air_to_nir/air_module.hpp`：新增 `ValueKind::ConstInlineAsm` 与 `AirConstant::{inline_asm, inline_asm_constraints}`；
    - `cpp/air-to-nir/src/bitcode_reader.cpp`：解析 `CST_INLINEASM_OLD/OLD2/OLD3/CST_INLINEASM`（18/23/28/30，带防溢出边界校验）并纳入 `AirModule::lookup_constant`；解析 `METADATA_OLD_NODE`（8）并在全部 `METADATA_BLOCK` 完成后延迟物化 `MdKind::Value` 节点以避免偏移 1-based 元数据编号；
    - `cpp/air-to-nir/src/air_to_nir.cpp`：在 `InstKind::Call` 将精确空模板/空约束/void/0 参内联汇编降级为 no-op，任何非空模板、约束、参数或返回值继续按 Contract 7 严格拒绝（`NM_AIR_ERR_UNSUPPORTED_OPCODE`）；
    - `cpp/air-to-nir/src/mtlb_parser.cpp`：两遍解析支持无 `MDSZ` 的旧版 MTLB，按去重排序 `OFFT` 推断模块跨度（保留显式 `MDSZ=0` 仅符号函数为空，保持严格 SHA-256 与 `unwrap_bitcode` 校验）；
    - `cpp/air-to-nir/tests/test_air_v6_unit.cpp`：新增 3 组 ASan/UBSan 单元测试（`test_v24_inline_asm_noop_and_contract7_guard`、`test_v24_bitcode_inlineasm_and_old_mdnode`、`test_v24_mtlb_v22_without_mdsz`）。
- **主机验证结果（Not run on hardware）**：
  - **25 份真实 Steam Chromium/ANGLE MSL 片段着色器**（Apple `MTLCompiler` req 13 → `nm_air_compile` A740 IR3）：**25/25 PASS（`failed=0`）**（修复前 12/25 失败）；
  - **真实 `libSDL3.dylib` 全部 14 份内嵌 MTLB v2.2 切片（含 arm64/x86_64 共 26 个函数：6 个 SDL_GPU Blit + 7 个 SDL_Renderer `SDL_*`）**：`parse_mtlb(verify_sha256=true)` + `nm_air_compile(NM_AIR_FLAG_VERIFY_MTLB_SHA)` **26/26 PASS（`failed=0`）**；
  - **ASan/UBSan 单元测试**：Zero-Mesa C ABI/Cache `-Wall -Wextra -Werror -fno-exceptions` **PASS**；`test_air_v6_unit` 新增 3 组 v24 测试全部 **PASS**（其余 3 处失败为 `upstream/2077` 原有基线漂移：`v10` 期待旧版 `v25` revision 而当前为 `v33`、`fc-harvest`、以及 `r8b` 预算常量漂移）；`verify_schemas.py` **PASS**；`cargo test -p backend-xnu-adreno -p metal-plan --lib` **20+46 PASS**（`run_objc_tests.py` 存在 1 处与本次无关的既有失败 `nmv2_objc_runtime_test.mm:2413 test_r4_purgeable_memory_chrome_and_gl_apis`）。
- **仅更新 payload 的测试启动镜像 `cd88bd-steam-air-on` 已构建并通过全量离线审计（2026-12-08 16:30；Not run on hardware）**：
  - **启动镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bd-steam-air-on.img`（`210,907,136` B，SHA-256 **`973e8bd797f7156124ef641cbcce47fdce7c9caa2ef51777a32ff82f2dc49323`**，`v4`，UEFI kernel `1,185,465` B SHA-256 `e8c690a19beefe64a09f11e636be65fcdf4b59122b2f8472f5c70c00cdf1a1dc`，`signature 0`）；
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88bd-steam-air-on.img`（`209,715,200` B，SHA-256 **`45886c4938d925844f09055c2f3a1cfb1baf3a0d50f834ccd0bbd0f78a61e0e8`**；只读基线 `payload.cd88bd-steam-air-on-base.img` SHA-256 `6eea8131373166f8160f7f90d4cfbb36618805a8793f75af22e8485d0f48d00e`）；
  - **XNU 内核（直接复用 `cd88bb`，未重编）**：未封签 SHA-256 `e97935fd2ace773024f6ef129bf6d21a34031ac52267cdd6aaae37143543c0b5`，载荷内封签后 SHA-256 `8d4c9f60e4bad0c51bbddc62377b452272f217734fa151e9ab3f6d26e1fd4729`（与 `cd88bb`/`cd88bc` 逐字节一致）；
  - **构建日志与溯源**：`UniXNU/out/build-logs/cd88bd-steam-air-on-payload-build.log`（`exit=0`）；`UniXNU/out/provenance/cd88bd-steam-air-on{,-images}.json`；
  - **离线审计 ALL PASS**：
    - `bootimg-contents.py` PASS（ramdisk 与 `payload.cd88bd-steam-air-on.img` 逐字节一致）；
    - `unixnu.toml`：`theme="oc-like"`，`args`（配置行 899 B `<= 994 B`，`audio=4`、`awdl=1`）与 `scripts/baselines/awdl-on.args` 逐字节一致；
    - `kernel.macho.trustcache`：`valid_like_the_loader` PASS（`451,820` B，SHA-256 `d2a425b607e50c60c359519f1487058a76c8e432c7f043b782a1e5afb694b366`，4 个 v2 模块 `[18568, 144, 87, 22]`，18,818 条唯一 hash）；
    - `NGPUADD2`（`kernel.macho.gpuaddon`，`412` 项，`17,668,712` B，SHA-256 `9fbb653f3df64a0a8335ade4d6a06b77b58389fd574d399ea274afe18c321f34`）：与 `cd88bc` 逐项对比**仅有 `NativeAdrenoMetal.bundle` 内 3 个文件变更**（`NativeAdrenoMetal`、`gpu-build.json` SHA-256 `a8aa5f94…`、`CodeResources`）；22/22 Mach-O `codesign --verify --strict` & `trustcache` 全命中（`missing=0`）；新 `NativeAdrenoMetal` `driver_rev=7fe43308ec53`、`cdhash=b9bf45635974ac920a3076d20747ae1b09561a38`、`signed_executable_sha256=6aa4abc3fb719af6e699a4dbbb320b4ae6057cddee496f4b7db3ebf614aa1409`（0 禁用 stub，内置新修复字符串已确认）；`308/308` `.nmir3` 种子、`ShengAudio.driver`（`e1aadd7a…`）、`libunixnu_music_bridge.dylib`、`unixnu-corefp-helper`、`sheng-session-restorer`、`org.unixnu.icon-cache.generation.plist` 全部完整保留；
    - OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载（`mount | grep -i unixnu-os` 为空）。
- **下一步**：待用户让平板进入 fastboot 并明确同意后，执行 `fastboot boot UniXNU/out/flash/boot-v4-payload.bigwin-cd88bd-steam-air-on.img` 上机验证 Steam 渲染是否完全恢复（注：因 `NativeAdrenoMetal` 的 `gpu-build.json` 哈希已更新，首次启动 `cd88bd` 会按预期正常刷新一次图标缓存并写盘 `exit=0`，第二次起保持冷缓存秒出）。同时待用户确认是否向 `UniXNU/NativeMetal`（及同步文档 `UniXNU/LLM-Docs`）推送并开 PR。

### 0-cd88bc. 同步上游 PR #332 (`dee11203`) 图标缓存清理修复 + 仅更新 payload 镜像 `cd88bc-iconcache-on` 离线审计 PASS（2026-12-08 15:22；15:29 已 RAM 启动，实机验证 `icon-cache.generation` `runs=1 exit=0`、`ktrace.state=0`、`vm.swapusage=0.00M`）

- **问题根因与上游核实**：
  - 用户在 `cd88bb-caihong-sched-vol-on`（2026-12-08 11:30 RAM 启动）桌面实测观察到各类图标在每次开机后仍逐个热重绘。
  - 排查确认根因并非 macOS 无法持久化 `com.apple.iconservices.store`，而是本地 `UniXNU` `main` 上的 `org.unixnu.icon-cache.generation`（`scripts/build-boot-runtime.py`）仍沿用 `find -P /private/var/folders -mindepth 4 -maxdepth 4 ... || exit 1`：开机先删除 `/Library/Caches/com.apple.iconservices.store`，随后 `find` 撞上 SIP/DataVault 保护的 `/private/var/folders/zz` 报 `EPERM` 退出 1，导致 `restart_icon_services` 与 `mv -f "$stamp" "$marker"`（写 `/private/var/db/unixnu/icon-cache-build`）永远无法执行，**每次重启都重复清空全系统与用户图标缓存**。
  - 拉取 `upstream/main` 核实：**上游已在 PR `#332`（`0251c95b` / commit `dee11203`，作者 `Jelly10086`）合并完整修复**（改用显式 shell 桶循环跳过 `zz` 且不递归用户 `0/` 与 `C/` 下其他 DataVault 兄弟目录，并兼容 `/System/Library/Extensions/.../gpu-build.json` 回退 `/Library/GPUBundles/.../gpu-build.json`；旧 PR `#325` 已被 `#332` 覆盖并冲突），因此**无需再提重复上游 PR**，仅同步回本地 `UniXNU` `main` 即可。
- **已合入本地的修复提交（零 AI 署名；仅本地同步上游 `dee11203`，未 push）**：
  - **`UniXNU`（`main @ b608f4d404cabaa3caa73b6797975b32a92da785`）**：`fix(runtime): sync upstream icon cache refresh job skipping zz and DataVault siblings`（同步 `scripts/build-boot-runtime.py` 与 `tests/build/test_icon_cache_job.py`，其中 `test_icon_cache_job.py` 与 `upstream/main` 零差异）。
  - **主机单测（全部 PASS；Not run on hardware）**：`python3 -m unittest discover -s UniXNU/tests/build -p 'test_icon_cache_job.py' -v` **7/7 OK**；`python3 UniXNU/scripts/test-runtime-inputs.py -v` **7/7 OK**。
- **仅更新 payload 的测试启动镜像 `cd88bc-iconcache-on` 已构建并通过全量离线审计（2026-12-08 15:22；Not run on hardware）**：
  - **启动镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bc-iconcache-on.img`（`210,907,136` B，SHA-256 **`811910542ec87498fecfc67c038bdbcd7d798670c7e60c1df6098d8db7f78e28`**，`v4`，UEFI kernel `1,185,465` B SHA-256 `e8c690a19beefe64a09f11e636be65fcdf4b59122b2f8472f5c70c00cdf1a1dc`，`signature 0`）；
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88bc-iconcache-on.img`（`209,715,200` B，SHA-256 **`0470e556d8933452ba62893a3b5439f1f7605893727f1a5115340a7adfc53e6f`**；只读基线 `payload.cd88bc-iconcache-on-base.img` SHA-256 `bee2f607f99d1a31d3ab13cc064b7d8c0172977f91feeaec427ac12ba85fe4ee`）；
  - **XNU 内核（直接复用 `cd88bb`，未重编）**：未封签 SHA-256 `e97935fd2ace773024f6ef129bf6d21a34031ac52267cdd6aaae37143543c0b5`，载荷内封签后 SHA-256 `8d4c9f60e4bad0c51bbddc62377b452272f217734fa151e9ab3f6d26e1fd4729`（与 `cd88bb` 逐字节一致）；
  - **构建日志与溯源**：`UniXNU/out/build-logs/cd88bc-iconcache-on-payload-build.log`（`exit=0`）；`UniXNU/out/provenance/cd88bc-iconcache-on{,-images}.json`；
  - **离线审计 ALL PASS**：
    - `bootimg-contents.py` PASS（ramdisk 与 `payload.cd88bc-iconcache-on.img` 逐字节一致）；
    - `unixnu.toml`：`theme="oc-like"`，`args`（890 B / 配置行 899 B `<= 994 B`，`audio=4`、`awdl=1`）与 `scripts/baselines/awdl-on.args` 逐字节一致；
    - `kernel.macho.trustcache`：`valid_like_the_loader` PASS（`451,820` B，SHA-256 `0891ae402f2c4d8cd37c19e3ff18d44e87008f2f29c5a47d8d2bbc99e72b4e77`，与 `cd88bb` 逐字节一致）；
    - `NGPUADD2`（`kernel.macho.gpuaddon`，`412` 项，`17,663,672` B，SHA-256 `79af5ee9392f636f879b89a7fdfbedfdc353af209e817230cbfeeab660a3239f`）：与 `cd88bb` 逐项对比**仅有 `Library/LaunchDaemons/org.unixnu.icon-cache.generation.plist` 1 个文件变更**（已验证 plist 含 `for bucket in "$folders"/*;`、跳过 `zz` 与 `/System/Library/Extensions` 回退，无 `find -P`）；22/22 Mach-O `codesign --verify --strict` & `trustcache` 全命中（`missing=0`），`ShengAudio.driver`（`e1aadd7a…`）、`NativeAdrenoMetal`（`86ffc305…`、`driver_rev=185f18d4df4d`、`gpu-build.json` SHA-256 `f7262004…` 与 `cd88bb` 逐字节一致）、`308/308` `.nmir3` 种子、`libunixnu_music_bridge.dylib`、`unixnu-corefp-helper`、`sheng-session-restorer` 全部精确匹配；
    - OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载（`mount | grep -i unixnu-os` 为空）。
- **下一步**：待用户让平板进入 fastboot 并明确同意后，执行 `fastboot boot UniXNU/out/flash/boot-v4-payload.bigwin-cd88bc-iconcache-on.img` 上机验证：① 首次启动后 `/private/var/db/unixnu/icon-cache-build` 落盘且等于 `gpu-build.json` 的 SHA-256（`f7262004…`）；② 第二次重启相同镜像后不再删除 `/Library/Caches/com.apple.iconservices.store` 与用户图标缓存，桌面图标直接冷读秒出。

### 0-cd88bb. `caihong` ktrace/TG 隔离移植 + 12 GiB VM 压缩/Swap 调优 + 桌面 E 核拥堵解封 + `ShengAudio` 下凸音量曲线 + 测试镜像 `cd88bb-caihong-sched-vol-on` 离线审计 PASS（2026-12-08 11:12；11:30 已 RAM 启动）

- **`cd88ba-music-seed-on` 实机反馈与性能画像（2026-12-08 上机实测）**：
  1. **`Music.app` Phase B FairPlay 原生出声已通，但 70% 音量偏轻**：用户实机确认 `Music.app` 已能正常播放 Apple Music 音乐；但系统音量调至 70% 时响度仍偏小。根因定位在 `UniXNU-sheng/hal/ShengAudioVolume.h`（`bd3fa3c` 关闭 Dolby DAP Volume Leveler 后改用的上凸曲线 `70% = -19.2 dB` / 线性增益 `0.1096`，而 `MusicBridge.mm` / `MusicFairPlayController.mm` 无多余衰减）。
  2. **AIR 预编译种子缓存与 A740 单采样默认修复生效**：所有客户端 `msaa_gmem=0`；系统客户端种子命中率大幅恢复（`iconservicesagent` 90.1% `seed=926`、`ControlCenter` 91.7% `seed=85`、`loginwindow` 84.4% `seed=54`、`NotificationCenter` 71.1% `seed=91`、`SecurityAgent` 68.8% `seed=22`、`Music` 100% `seed=1`）。首启 `WindowServer` 因运行时 shader 超出 308 种子包仍冷编 406 个并已持久化至 `/private/var/tmp/NativeAdrenoMetal.cache/air-v3`（385 个新 `.nmir3`）；GPU KEXT/DCVS 全程健康（0 faults/hangs、`therm_cap=0`、`cool=0`、稳态 `busy=0%`）。
  3. **登录后 6m07s 持续 50–90% CPU 突发根因（`16:10:19..16:16:26`，峰值 `cpu7=98.3 °C`、`cpu3-6=96.7 °C`、`cpu0-2=92.3 °C`）**：多因素叠加——
     - `tailspind` 后台 ktrace 持续开启（`ktrace.state=2`，`buffer size = 100 MB`，`full-system sampling period = 10.00 ms` 100 Hz kperf PET）；
     - 12 GiB（9.45 GiB 可用）沿用 8 GiB 激进 `vm-idle-compress`（`target=3200 MiB`、`delay=30s`、`interval=3s`、`batch=32768`、`max_comp=1024 MiB`）与 60% 主动 swap 水位叠加形成压缩→换出死循环（~30 分钟活跃内 9.84 GB 压缩、118,682 次 major compaction、1.79 GB swapout、压缩页达 `vm_compression_limit=655360` 的 159%，触发 5/5 并发 corpse，尽管稳态剩余 70% 内存）；
     - 桌面 120 Hz 合成触发 MC120 `framing` + `d0` 限频 + `edge-ep-bg-keep=1` + `0xBFu` 停靠 `cpu6`，叠加本地分叉的 `P→E weighted_spill` 将 P 核溢出线程继续压向已限频的 A510 E 核。
- **已合入本地的修复提交（零 AI 署名；保留 Widevine 回退；主机验证 PASS；Not run on hardware）**：
  - **`UniXNU`（`main @ 23873a73e7b59b9b40f84f3bb7f1a5c056c335a7`）**：
    - `c5b0d3ddff71b1836b4a9bc8d633eb8cfa57bf54`（`feat(xnu): disable default bg tailspind ktrace and isolate connectivity daemon TGs`，移植自 `breezeczz/UniXNU-caihong` `defb82b0e9` / `ff3f7ef911` 及 `brunostjohn/ios-on-switch-lmao` `3a69a954d8`）：
      - `patches/xnu-12377/native-ktrace-bg-policy.patch`：默认抑制 `DEVELOPMENT` 内核上的后台 `tailspind` ktrace（100 MiB kdebug + 10 ms kperf PET），保留 `ktrace-bg=1` opt-in，前台 `ktrace`/Instruments/`sample`/`spindump` 不受影响；
      - `patches/xnu-12377/arm64-connectivity-tg-isolation.patch`：经 `thread_group.c` 32 槽表外映射隔离 8 个连接/音频守护进程（`airportd`/`wifid`/`bluetoothd`/`sharingd`/`wifip2pd`/`mDNSResponder`/`configd`/`coreaudiod`），零 `struct task`/`struct image_params` ABI 变更、不置 `CRITICAL`（与 `arm64-ui-critical-tg-ageout.patch` 及 `sheng-edge-prime-cpu.patch` 无冲突）。
    - `23873a73e7b59b9b40f84f3bb7f1a5c056c335a7`（`fix(macos,vm): scale idle compressor and proactive swap watermark for >8 GiB RAM`）：
      - `xnuconfig-macos-idle-compressor.patch`：增加 50% 压缩上限（`c_segment_pages_compressed_limit` / `c_segments_nearing_limit`）零 swap 护栏；`max_mem > 8 GiB` 时默认 `target=70%`（~6773 MiB）、`delay=180s`、`interval=10s`、`batch=8192`（保留 `<= 8 GiB` 默认及 5 项 boot-arg）；
      - `macos-jetsam-swap-policy.patch`：`max_mem > 8 GiB` 时 `vm_swap_high_pct` 默认 `75%`（在空闲压缩 50% 上限之上留出 25% 零换出空间，保留 `<= 8 GiB` 60% 与 boot-arg 覆盖）。
  - **`UniXNU-sheng`（`main @ ec6a8bd42f2cb1ad66b47096caaacc90eb8f0da9`）**：
    - `c9f41282f68a2af96c6535b606f47202f5877a73`（`fix(sched,cpufreq): unblock desktop E-core choke while keeping MC120 gaming policy`）：
      - `patches/xnu-12377/zzzzzzzzzzz-sheng-edge-matrix.patch` 与 `upstream/main`（PR #172 `875bfbd`）逐字对齐（默认 `P→E = no_spill`，opt-in `edge-pe-spill=1`）；
      - `patches/xnu-12377/sheng-edge-prime-cpu.patch` 新增 `sheng_edge_ep_bg_keep_active()`，仅在非 WindowServer GPU 渲染租约活跃且 Prime X3 运行 `role>=3` 或 Gold 停靠（`0xBF`/`0x9F`）开启时限制 E→P UT/BG 窃取；
      - `package/{ThermalPolicy.h,GpuPowerProbe.cpp,CpuFreqProbe.cpp}` 导出实时 `sheng_gpu_busy_pm` 并将 MC120 Gold 停靠（`0xBFu`）与 `d0`/`d1` 限频门控至持续 GPU 渲染负载（`gpu_busy_pm >= 250` 或 Prime `role>=3` 占空比 `>= 10/16`），避免普通桌面应用恢复触发 E 核节流。
    - `ec6a8bd42f2cb1ad66b47096caaacc90eb8f0da9`（`fix(audio): switch ShengAudio speaker volume curve to concave-down perceptual taper`）：
      - 将 `hal/ShengAudioVolume.h` 17 点扬声器曲线改为下凸感知衰减（`0% = -72.0 dB` 静音 `gain=0.0`、`6.25% = -40.0 dB / 0.0100`、`25% = -26.5 dB / 0.0473`、`50% = -13.0 dB / 0.2239`、**`70% = -6.2 dB / 0.4898`**［较 `-19.2 dB / 0.1096` 提升 **`+13.0 dB` / `4.47x`** 振幅］、`75% = -5.0 dB / 0.5623`、`100% = 0.0 dB / 1.0000` 无削波，步进单调递减 `5.0..1.0 dB`，`scalar↔dB` 往返误差 `< 2e-6`）；同步更新主机测试。
- **主机单测结果（全部 PASS；Not run on hardware）**：
  - `UniXNU`：`test-runtime-inputs.py` **7/7 OK**；`test_music_bridge.py` **7/7 OK**（FairPlay + Widevine 回退无回归）；XNU 12377 (`ac9718fb1af6`) 全 4 系列 51 份目标补丁 `git apply` 与 `patch --batch --fuzz=0` **零冲突零 fuzz**；
  - `UniXNU-sheng`：6 套调度/热/电源 ASan/UBSan 主机测试（`check-cpufreq-snapshot-host.py` 19/19 含 `desktop-framing-no-choke`、`check-thermal-policy-host.py`、`check-thermal-level-host.py`、`check-gpu-dcvs-policy-host.py`、`check-power-policy-host.py`、`check-gpu-power-host.py`）与 4 套音频主机测试（`check-audio-enhancement-host.py`、`check-audio-mic-host.py`、`check-audio-client-host.py`、`check-audio-stream-host.py`）全部 **PASS**。
- **测试启动镜像 `cd88bb-caihong-sched-vol-on` 已构建并通过全量离线审计（2026-12-08 11:12；Not run on hardware）**：
  - **启动镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88bb-caihong-sched-vol-on.img`（`210,907,136` B，SHA-256 **`7763bcd643ae5719d5861bb01667de493ed331d62edecd85d8055047b78a6b46`**，`v4`，UEFI kernel `1,185,465` B SHA-256 `e8c690a19beefe64a09f11e636be65fcdf4b59122b2f8472f5c70c00cdf1a1dc`，`signature 0`）；
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88bb-caihong-sched-vol-on.img`（`209,715,200` B，SHA-256 **`f2c534da8750bf1b6e2b051f3b7fb82d5fa8a7860b2e6056370363796f5d33aa`**；只读基线 `payload.cd88bb-caihong-sched-vol-on-base.img` SHA-256 `2d44306f9279c572a911546499be5231b5befdae504bbf9d75e1256359779ccc`）；
  - **XNU 内核（完整重编）**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/kernel/kernel.macho`（`143,933,440` B，未封签 SHA-256 `e97935fd2ace773024f6ef129bf6d21a34031ac52267cdd6aaae37143543c0b5`，载荷内封签后 SHA-256 `8d4c9f60e4bad0c51bbddc62377b452272f217734fa151e9ab3f6d26e1fd4729`）；`com.apple.kernel` 非代码 `__TEXT` = `1,930,638` B（`0x1d758e`），余量 **`+14,962 B`**；`nm`/字符串核验 `_native_task_isolate_thread_group`、`_native_conn_tg_count`、`_sheng_gpu_busy_pm`、`_sysctl__ktrace_init_background`、`_native_ktrace_bg_allowed.cached`、`_sheng_edge_ep_bg_keep`、`_sheng_edge_prime_cpu`、`_sheng_cpufreq_snapshot_text`、`_vm_idle_compress_*`、`_vm_swap_high_pct` 及 boot-arg 字符串 `ktrace-bg` / `edge-pe-spill` / `edge-ep-bg-keep` 全部就位；
  - **构建日志与溯源**：`UniXNU/out/build-logs/cd88bb-caihong-sched-vol-on-{kernel,payload}-build.log`（均 `exit=0`）；`UniXNU/out/provenance/cd88bb-caihong-sched-vol-on{,-images}.json`；
  - **离线审计 ALL PASS**：
    - `bootimg-contents.py` PASS（ramdisk 与 `payload.cd88bb-caihong-sched-vol-on.img` 逐字节一致）；
    - `unixnu.toml`：`[ui].theme="oc-like"`，`args`（`890 B`，配置行 `899 B <= 994 B`，含 `audio=4` 与 `awdl=1`，无 `audio=12`）与 `scripts/baselines/awdl-on.args` **逐字节一致**；
    - `kernel.macho.trustcache` 通过 `valid_like_the_loader` 结构校验（`451,820` B，SHA-256 `0891ae402f2c4d8cd37c19e3ff18d44e87008f2f29c5a47d8d2bbc99e72b4e77`，4 个 v2 模块 `[18568, 144, 87, 22]`，18,818 条唯一 hash，严格升序）；
    - `NGPUADD2`（`412` 项，`17,663,552` B，SHA-256 `bc72220ae9468e059468bc26ebcad8d197233bb63f911109501177dcc8a041d9`）全部 **22/22 Mach-O `codesign --verify --strict` PASS 且 22/22 命中 `trustcache`（`missing=0`）**：
      - `Library/Audio/Plug-Ins/HAL/ShengAudio.driver/Contents/MacOS/ShengAudio`：新版音量曲线 **`cdhash=e1aadd7acb7585d8e03e382a9edcf2ffc4562665`**，`sha256=2db895b8b19bb53085afe7933705344111a9405062b954c3302c616fbe5455ff`；
      - `NativeAdrenoMetal`：`driver_rev=185f18d4df4d`，`cdhash=86ffc3059795c361a3836ad39863b8ae9b459cd5`，`signed_executable_sha256=39897ec5fa2e3a640048d8c3b1545f7b2dc65af6305fa64b89506ab030ed6969`（与 `bundle-receipt.json` 严格一致，0 personality/sync/msgsend stubs），`air-cache` **308/308** `.nmir3`（`magic=0x43414d4e`、`fmt=11`、`cabi=5`、`chip=0x43050a01`）校验通过；
      - `lib/libunixnu_music_bridge.dylib`：`cdhash=29e782c9c2c7f76f24f680b2f0f94f2469dd4243`；
      - `bin/unixnu-corefp-helper`：`cdhash=7efdb99905143ccf75bd8fef31dead198ffcfe87`；
      - `bin/sheng-session-restorer`：`cdhash=203d1df3e321e0212fee0a8dbde67fa068c07247`；
    - OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载（`mount | grep -i unixnu-os` 为空）。
- **下一步**：待用户让平板进入 fastboot 并明确同意后，执行 `fastboot boot UniXNU/out/flash/boot-v4-payload.bigwin-cd88bb-caihong-sched-vol-on.img` 上机验证：① `ktrace.state=0` 且 `tailspind` 不再后台启用 100 MiB / 10 ms PET；② 登录后 CPU 突发显著缩短、12 GiB 内存零无谓压缩/swap 风暴；③ `Music.app` 在 70% 音量下响度明显提升且 0% 静音 / 100% 无削波；④ MC120 游戏性能与 AIR 预编译种子缓存无回归。

### 0-cd88ba. `Music.app` FairPlay `-7101` 修复 + Adreno 740 `SINGLE_SAMPLE` 芯片感知默认 + AIR 预编译种子缓存对齐 + 测试镜像 `cd88ba-music-seed-on` 离线审计 PASS（2026-12-08 01:24；已上机验证 Music 播放与 AIR 种子命中生效，实机画像见 `0-cd88bb`）

- **实机故障根因定位（`cd88az-mc120-music-on` 上机现象）**：
  1. **`Music.app` Phase B FairPlay KSM 失败（`ICError Code=-7101`: `"Missing certificate URL or key server URL"`）及失败后 20 s 进度条/歌词弹跳**：
     - `MusicFairPlayController.mm` 中 `resolveFpsCertUrl()` 在 `req.certUrl` 非空时提前返回（导致 `cachedBagKsmUrl` 保持空），且在 `req.storeRequestContext == nil` 时跳过 `ICURLBagProvider` 查询；而在 macOS 27.3 实机上 `ICURLBag` 同时提供 `fps-cert` 与 `fps-request`（`https://play-edge.itunes.apple.com/WebObjects/MZPlayLocal.woa/wa/fpsRequest`）。
     - 当 FairPlay 处于 `state=error` 时，`MusicBridge.mm` 的 `bufferHoldStep()` 未立即释放 `bufferHold`，继续长达 20 s 将静默 WAV 回拉至 `targetStart` 造成歌词反复弹跳，并错误打印 `"EME engine reports another track"`。
  2. **0% AIR 预编译种子缓存命中（`seed=0`）引起登录黑屏（~20 s `WindowServer` 卡顿）与会话恢复缓慢**：
     - 上游 `NativeMetal` PR #69 在 `NativeAdrenoMetalV2.mm` 中默认返回 `MTLArgumentBuffersTier2`（恒置 `NM_AIR_FLAG_TIER2_ARGBUF`）并将 `nm_v2_single_sample_enabled()` 全局翻转为 `NO`，但未同步更新离线预编译器 `cpp/air-to-nir/tools/nm_air_precompile.cpp`（仍默认 `TIER2_ARGBUF=false`、`SINGLE_SAMPLE=true`）。
     - 导致打包进 `Contents/Resources/air-cache` 的 308 个 `.nmir3` 缓存键与运行时请求全数失配（`seed=0`），各进程被迫现场冷编 shader（`WindowServer` 280 个、`iconservicesagent` 255 个、`Notes` 75 个）。
  3. **Adreno 740 恢复 `Notes` 瞬态异常渲染**：
     - PR #69 为 OPD2404 / Adreno 750 将 `nm_v2_single_sample_enabled()` 全局改为 `NO`，使 Adreno 740（`0x43050a01`）桌面与 WebKit.GPU（`Notes`）走入未充分验证的原生 2x/4x MSAA GMEM（`msaa_gmem=13`），偏离 A740 已验证稳定的单采样默认路径。
- **已合入本地的修复提交（零 AI 署名；保留 Widevine 回退）**：
  - **`UniXNU`（`main @ 4f87c5293580ca262f0b1517100967b7e8983b3d`）**：`fix(music-bridge): resolve FairPlay KSM URL from ICURLBag and release buffer hold on error`（改动 `scripts/music-bridge/{MusicFairPlayController.mm,MusicBridge.mm}` 与 `tests/macos/test_music_bridge.py`；保留 `MusicEmeController` / Widevine 回退）：
    - 新增共享 `resolveStoreRequestContext(req)`（优先 `req.storeRequestContext`，为空时回退 `[[ICStoreRequestContext alloc] initWithIdentity:[ICUserIdentity activeAccount]]`，全链路 selector + `@try/@catch` 保护）与 `populateFpsBagUrlsIfNeeded(req, myGen)`，只要 `certUrl` 或 `ksmUrl` 任一缺失即查 `ICURLBagProvider`（`fps-cert` / `fps-request`）；
    - 新增最终兜底 `kDefaultAppleFpsKsmUrl = "https://play-edge.itunes.apple.com/WebObjects/MZPlayLocal.woa/wa/fpsRequest"`，保证 Path 2 `[kdReq setCertificateURL:]` 与 `[kdReq setKeyServerURL:]` 恒为非空 `NSURL`；补齐 KSM 失败 `domain`/`code`/`NSDebugDescription`/`NSUnderlyingError` 及 URL host/存在性日志；
    - `MusicBridge.mm` 在后端报 `state == "error"` 时立即释放 `bufferHold`，并将重发日志修正为动态区分 `FairPlay` / `EME`。
  - **`NativeMetal`（`local/integration-20261202-2077 @ 185f18d4df4d9c11e138055fb1b59cc089aedf0b`）**：`fix(objc,air-to-nir): make single-sample default chip-aware and align precompile AIR flags`（改动 `objc/NativeAdrenoMetalV2/NativeAdrenoMetalV2.mm`、`cpp/air-to-nir/tools/nm_air_precompile.cpp`、`objc/NativeAdrenoMetalV2/tests/nmv2_objc_runtime_test.mm`）：
    - `nm_v2_single_sample_enabled(uint32_t chipId)` 与 `nm_v2_effective_sample_count()` 改为芯片感知：显式非空 `NATIVE_METAL_SINGLE_SAMPLE` 优先（`"0"` → `NO`，否则 `YES`），未设置时 A740（`0x43050a01`）/未知芯片默认 `YES`，A750（`0x43051401`）默认 `NO`，并同步全部 8 处调用点；
    - 运行时 `nm_v2_air_compile_flags()` 与 `nm_air_precompile.cpp` `precompile_default_flags()` 均默认启用 `TIER2_ARGBUF`（支持 `NATIVE_METAL_TIER2_ARGBUF=0/1` 覆盖）与相同芯片感知 `SINGLE_SAMPLE`，确保 A740 默认 `NmAirCompileRequest.flags` 逐位一致（`0x303` VS/CS、`0x323` FS：`ALLOW_FP16 | BINDLESS | SINGLE_SAMPLE | TIER2_ARGBUF | FS_DESC_SET_1`），A750 默认 `0x203` / `0x223`；零 C++ `try`/`catch`/`throw`、零 `@synchronized`。
  - **`UniXNU/scripts/build-native-metal-plugin.py` 缓存失效核验**：第 460/467–471 行 `compiler_hash` 已包含 `cpp/air-to-nir/tools/nm_air_precompile.cpp`，载荷构建自动淘汰旧包 `d0050b26…` 并重新预编译新种子包 `air-cache-969b0e50927e6d63.tar.gz`（零需额外改动）。
- **主机单测结果（全部 PASS；Not run on hardware）**：
  - `UniXNU`：`python3 -m unittest UniXNU/tests/macos/test_music_bridge.py UniXNU/tests/macos/test_corefp_helper.py UniXNU/tests/macos/test_ids_compat.py -v` **15/15 OK**（含 ASan/UBSan `ICURLBagProvider` / `-7101` / `bufferHoldStep` 回归及 `arm64e` 4K 签名打包校验）；`python3 UniXNU/scripts/test-runtime-inputs.py` **7/7 OK**；
  - `NativeMetal`：`python3 NativeMetal/tools/verify_schemas.py` **PASS**；`cargo test --manifest-path NativeMetal/Cargo.toml -p backend-xnu-adreno -p metal-plan --lib` **PASS**（20 + 46）；`tools/run_objc_tests.py` 定向用例（含 `test_chip_aware_single_sample_and_air_flags`、`test_r7_single_sample_and_staging_pool`、`test_argument_encoder`、`test_r5`、`test_iosurface` 等）全部 **PASS**；真 macOS metallib 端到端 `nm_air_precompile` ↔ `nm_air_cache_load` 8 组标志位组合验证全部 HIT/MISS 准确。
- **测试启动镜像 `cd88ba-music-seed-on` 已构建并通过全量离线审计（2026-12-08 01:24；Not run on hardware）**：
  - **启动镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88ba-music-seed-on.img`（`210,907,136` B，SHA-256 **`500a337b23a8a2f1556963182c548c4bf5e3066771b023827cc04e5490b482e4`**，`v4`，UEFI kernel `1,185,465` B SHA-256 `e8c690a19beefe64a09f11e636be65fcdf4b59122b2f8472f5c70c00cdf1a1dc`，`signature 0`）；
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88ba-music-seed-on.img`（`209,715,200` B，SHA-256 **`7c4b888303125153d2c9af03ec272dbe2869d693844dbf2209b72ad0a7ad6a60`**；只读基线 `payload.cd88ba-music-seed-on-base.img` SHA-256 `0fdf2a28173deed096d27a75a1e6e49b4ae3fbde2257c299d28b79a0ab47b2d5`）；
  - **XNU 内核（直接复用 `cd88az` 未重编）**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/kernel/kernel.macho`（`143,933,440` B，未封签 SHA-256 `42b84b36f2063deb7d55426f0c485f991cc04c32f24c28621aadc4784348eaa4`，载荷内封签后 SHA-256 `4d49697f55ab3a740e1ad202a92888b6e2029321e0e00d7d2e8bace46e912d3b`）；
  - **构建日志与溯源**：`UniXNU/out/build-logs/cd88ba-music-seed-on-payload-build.log`（`exit=0`）；`UniXNU/out/provenance/cd88ba-music-seed-on{,-images}.json`；
  - **离线审计 ALL PASS**：
    - `bootimg-contents.py` PASS（ramdisk 与 `payload.cd88ba-music-seed-on.img` 逐字节一致）；
    - `unixnu.toml`：`[ui].theme="oc-like"`，`args`（`890 B`，配置行 `899 B <= 994 B`，含 `audio=4` 与 `awdl=1`，无 `audio=12`）与 `scripts/baselines/awdl-on.args` **逐字节一致**；
    - `kernel.macho.trustcache` 通过 `valid_like_the_loader` 结构校验（`451,820` B，SHA-256 `ece88af249f807e7ee772025dddfc3cd051cdd33743b8dde66889aaf3dacc74e`，4 个 v2 模块 `[18568, 144, 87, 22]`，18,818 条唯一 hash，严格升序）；
    - `NGPUADD2`（`412` 项，`17,663,536` B，SHA-256 `414f4f97c4537ad5b515c1463ddd53ffbc1cdf3100ced23d37b934401579aa6a`）全部 **22/22 Mach-O `codesign --verify --strict` PASS 且 22/22 命中 `trustcache`（`missing=0`）**：
      - `NativeAdrenoMetal`：`driver_rev=185f18d4df4d`，`cdhash=86ffc3059795c361a3836ad39863b8ae9b459cd5`，`signed_executable_sha256=39897ec5fa2e3a640048d8c3b1545f7b2dc65af6305fa64b89506ab030ed6969`（与 `bundle-receipt.json` 严格一致，`cxx_objc_personality_imports=0`、`objc_sync_imports=0`、`objc_msgsend_stubs=0`）；
      - `air-cache` 预编译种子：`308/308` 个 `.nmir3`（`magic=0x43414d4e`、`fmt=11`、`cabi=5`、`chip=0x43050a01`，全部头+载荷 SHA-256 校验通过），与新包 `air-cache-969b0e50927e6d63.tar.gz`（`air_cache_tar_sha256=e7689d28f570cb9d94b7cb5b2fd12b6d9c78946074376aa3dfc6b9cafa316823`，较旧 `d0050b26…` 已更新且 `key_overlap=0`）逐字节一致；
      - `lib/libunixnu_music_bridge.dylib`：`cdhash=29e782c9c2c7f76f24f680b2f0f94f2469dd4243`（二进制核验含 `setITunesStoreRequest:`、`play-edge.itunes.apple.com`、`fps-request`、`fps-cert`，零 `setIsITunesStoreRequest:`）；
      - `bin/unixnu-corefp-helper`：`cdhash=7efdb99905143ccf75bd8fef31dead198ffcfe87`；
      - `bin/sheng-session-restorer`：`cdhash=203d1df3e321e0212fee0a8dbde67fa068c07247`；
    - OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载（`mount | grep -i unixnu-os` 为空）。
- **下一步**：待用户让平板进入 fastboot 并明确同意后，执行 `fastboot boot UniXNU/out/flash/boot-v4-payload.bigwin-cd88ba-music-seed-on.img` 上机验证：① `Music.app` Phase B FairPlay 成功解析 `fps-request` 并完成 CKC 换取与原生出声（不再触发 `-7101` 或 20 s 歌词弹跳）；② 登录后 AIR 预编译种子缓存命中（`seed > 0`），消除 ~20 s `WindowServer` 黑屏冷编停顿；③ Adreno 740 恢复默认单采样后 `Notes` 恢复渲染正常。

### 0-mc120. 上游 CPU/GPU MC120（R1–R12）PR 合入 + `Music.app` Phase B 闪退修复 + `audio=4` 基线更新 + 测试镜像 `cd88az-mc120-music-on` 离线审计 PASS（2026-12-08 00:04；Not run on hardware）

- **实机故障根因定位（`cd88ay-music-fairplay-on` 上机现象）**：
  1. **`Music.app` 闪退**：`MusicFairPlayController.mm` Path 2 调用 `[ICSecureKeyDeliveryRequest setIsITunesStoreRequest:]` 触发 `NSInvalidArgumentException: unrecognized selector`。实机与主机 `iTunesCloud.framework` 运行时实证：属性 `ITunesStoreRequest` 的 getter 为 `isITunesStoreRequest`，setter 为 **`setITunesStoreRequest:`**（其余 18 个 selector 与签名 100% 匹配）。
  2. **进桌面后约 150 s 黑屏→回锁屏→壁纸短暂全黑**：`scripts/baselines/awdl-on.args` 与 `UniXNU-sheng/board.toml` 中 `audio=12`（`AudioProbe` bit 3 = 8 带 150 s 延迟合成电源键测试）于 ~150 s 注入一次合成电源键触发锁屏与壁纸重绘；已按用户确认改为 **`audio=4`**（`UniXNU-sheng @ 4520a2a` + `scripts/baselines/awdl-on.args @ 7c82e2b`），保留扬声器 + `micBringUp()` + `serve(0)` 并禁用合成电源键。
  3. **渲染延迟 / CPU-GPU 吞吐**：上游已于 2026-12-07 合入 MC120 R1–R12 系列 PR，覆盖 Prime X3 独占调度、ACK 热策略与 `0xBFu` 固定停靠 `cpu6`、Adreno740 WB-IS 一致导入与双阶段无锁 retire、NativeMetal R5–R7 coherent/WC 快速路径与 Metal3/ArgumentBuffers Tier 2。
- **已合入本地的上游 CPU/GPU PR 与修复（各仓均已保留备份分支 `backup/pre-mc120-20261207`）**：
  - **`LLM-Docs`（`main @ cc80d23`）**：快进对齐 `upstream/main`（PR #9：`reports/SHENG_MC120_OPTIMIZATION_REPORT.md`、`m2v/GPU_BOOT_ARGS_REFERENCE.md`、`native-metal/SHENG_120FPS_ROADMAP.md`；零本地提交）。
  - **`UniXNU/drivers/Adreno740`（`local/owned-map-on-18384cb @ 2e7fcc3`）**：完整 rebase 到 `origin/main`（`fabdf17`，PR #36/#37：`native_adreno_submit_count()`、GPU 调度挂钩 `sheng_sched_note_gpu_client_thread()`、`gpu-impw-seed-skip=2`、Ring 1 1.2 ms 最小时间片、WB-IS RW 导入 bit 128、`RequireUncached` WC 探针 bit 256、双阶段无锁 retire `dc civac` + `retire_in_flight`、R9 `phys_index_.findPage()`），同时完整保留 9 个本地提交（12 GiB 低窗口 `owned-map`、160-BO scoped submit + 无锁 retire 整合、Method 21 `NativeAdrenoAbiSubmitManifestFlex` 纳入 `native_adreno_submit_count()` 与调度挂钩、off-`g.lock` import/free、`native_adreno_ring_done_lockfree`、PR #34/#35、preempt rearm）；修复 `obs3AuditComplete` 门控位置与 `test_userclient.cpp` `[22][4]` 声明。
  - **`NativeMetal`（`local/integration-20261202-2077 @ adcce30`）**：完整 rebase 到 `upstream/main`（`e6fc480`，PR #69 A750/AIR-to-NIR/ArgumentBuffers Tier 2/Metal3 + PR #70 R5–R7 coherent/WC IOSurface 快速路径、inline GL commit、64 槽 `ro_cache`、16 槽 `domain_cache`），丢弃已进上游的 5 个旧提交，保留 5 个本地提交（`air.abs_diff` + `quadgroup` + active-RO vs RW IOSurface aliasClass 回退），并新增 `3050ac0`（恢复 PR #69 误删的 host test 辅助符号与 BC1–BC7/UBWC4 校验，修复 `_releaseIoSurfaceRoot:` 未清理 `_rwSeenIoSurfaces`）与 `adcce30`（恢复 PR #69 `bd92010` 误删的 `cpp/pm4-a740/src/emitter.cpp` `#if defined(__EXCEPTIONS) && __EXCEPTIONS` 编译保护，确保 release `-fno-exceptions` 零 personality 符号构建通过）。
  - **`UniXNU-sheng`（`main @ 4520a2a`）**：`4c40765` 合入上游 PR #177（`632d260`，R1–R12：`ThermalPolicy.h`、`ShengThermalBoostSnapshot` 扩展 `gpu_mc`/`mem_mc`/`pressure_level`、`CpuFreqProbe.cpp` ACK 域热曲线 + DDR mem-thermal 滞回 + R6/R11 d0/d1 LMh 保护 + R12 默认固定 Stage-1 `0xBFu` 停靠 `cpu6` + 100% d2 framing floor + `native_adreno_submit_count()`、`GpuPowerProbe.cpp` 平滑 DCVS 默认值 `active-min=3`/`span=3`/`display-wake=0` + `native_adreno_submit_count()`、`patches/xnu-12377/sheng-edge-prime-cpu.patch`），完整保留本地 Balanced LPM、熄屏策略、休眠静默、`ThermalLevel` 多源融合、per-VCD BCM 及 `sheng-cpu-sched-ccidx.patch`；`4520a2a` 将 `board.toml` macOS 27.3 `kernel_args` 的 `audio=12` 改为 `audio=4`。
  - **`UniXNU`（`main @ f9319898`）**：
    - `a63f9be`：cherry-pick 上游 PR #353（`0652072c`，Adreno740 / SM8550 调度与热策略 boot-args 及 NativeMetal 环境变量文档）；
    - `2e00201a`：更新 `drivers/Adreno740` 子模块指针至 `2e7fcc3`；
    - `f9319898`：修复 `UniXNU/scripts/music-bridge/MusicFairPlayController.mm` 中 `setIsITunesStoreRequest:` → `setITunesStoreRequest:`，为 `resolveFpsCertUrl()` 与 `exchangeSpcForCkc()` 全部动态 `iTunesCloud` `objc_msgSend` 补齐 `respondsToSelector:`/`instancesRespondToSelector:` 检查及 `@try/@catch (NSException *)` 防闪退兜底，并在 `UniXNU/tests/macos/test_music_bridge.py` 新增 `test_fairplay_itunescloud_selector_and_exception_safety_asan` 回归测试。
- **主机单测结果（全部 PASS；Not run on hardware）**：
  - `Adreno740`：**14/14** 主机 ASan/UBSan 测试 PASS；
  - `NativeMetal`：`tools/verify_schemas.py` **PASS**（4 schemas / 34 structs）；`cargo test -p backend-xnu-adreno -p metal-plan --lib` **PASS**（20/20 + 46/46）；`tools/run_objc_tests.py` 核心及定向用例 **PASS**；
  - `UniXNU-sheng`：5 套 ASan/UBSan 主机测试全部 **PASS**（含 `check-cpufreq-snapshot-host.py` **18/18** 与 20k seqlock 压测）；两份 XNU 补丁 `patch --batch --fuzz=0` **零 fuzz 干净应用**；
  - `UniXNU`：`test_music_bridge.py` + `test_corefp_helper.py` + `test_ids_compat.py` **15/15 OK**；`test-runtime-inputs.py` **7/7 OK**。
- **测试启动镜像 `cd88az-mc120-music-on` 已构建并通过全量离线审计（2026-12-08 00:02；Not run on hardware）**：
  - **启动镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88az-mc120-music-on.img`（`210,907,136` B，SHA-256 **`96a6a2baee9344b01a37d9495bafe713b21ce6e46c379ca2c2c093f23e827c09`**，`v4`，UEFI kernel `1,185,465` B SHA-256 `e8c690a1…`，`signature 0`）；
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88az-mc120-music-on.img`（`209,715,200` B，SHA-256 **`80301131acd8953f069746810ad20c5789c95c100f4e8c20c1be4706a8e6ba7f`**；只读基线 `payload.cd88az-mc120-music-on-base.img` SHA-256 `67da8ef578a8840fafd66e0f96275f6e88d51337ed16d928ccd49b14b2f58de6`）；
  - **XNU 内核**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/kernel/kernel.macho`（`143,933,440` B，未封签 SHA-256 `42b84b36f2063deb7d55426f0c485f991cc04c32f24c28621aadc4784348eaa4`，载荷内封签后 SHA-256 `4d49697f55ab3a740e1ad202a92888b6e2029321e0e00d7d2e8bace46e912d3b`）；`com.apple.kernel` 非代码 `__TEXT` = `1,930,548` B，余量 **`+15,052 B`**；`nm` 核验 `_native_adreno_submit_count` / `_sheng_cpufreq_snapshot_text` / `_sheng_edge_prime_cpu` / `_sheng_sched_low_power` / `_sheng_sched_note_gpu_client_thread` 全部就位；
  - **构建日志与溯源**：`UniXNU/out/build-logs/cd88az-mc120-music-on-{kernel,payload}-build.log`（均 `exit=0`）；`UniXNU/out/provenance/cd88az-mc120-music-on{,-images}.json`；
  - **离线审计 ALL PASS**：
    - `bootimg-contents.py` PASS；
    - `unixnu.toml` `theme="oc-like"` 且 `args`（`890 B`，配置行 `899 B`，含 `audio=4` 与 `awdl=1`，无 `audio=12`）与 `scripts/baselines/awdl-on.args` **逐字节一致**；
    - `kernel.macho.trustcache` 通过 `valid_like_the_loader` 结构校验（4 modules `[18568, 144, 87, 22]`，18,818 条唯一 hash，SHA-256 `355a736c…`）；
    - `NGPUADD2`（`412` 项，`17,657,856` B，SHA-256 `afea1134…`）全部 **22/22 Mach-O `codesign --verify --strict` PASS 且 22/22 命中 `trustcache`（`missing=0`）**：
      - `NativeAdrenoMetal`：`driver_rev=adcce30c6cad`，`cdhash=3e1d64100845a339dd689ba359f2afcba8a4fe58`（与 `bundle-receipt.json` 严格一致，`cxx_objc_personality_imports=0`，`objc_sync_imports=0`，`objc_msgsend_stubs=0`，`air_cache_entries=308`）；
      - `lib/libunixnu_music_bridge.dylib`：`cdhash=ebdcc6d421999eee78ff6d7274a846c4b8811f0e`（二进制字节核验含 `setITunesStoreRequest:`、零 `setIsITunesStoreRequest:`）；
      - `bin/unixnu-corefp-helper`：`cdhash=7efdb99905143ccf75bd8fef31dead198ffcfe87`；
      - `bin/sheng-session-restorer`：`cdhash=203d1df3e321e0212fee0a8dbde67fa068c07247`；
    - OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载。
- **下一步**：待用户让平板进入 fastboot 并明确同意后，执行 `fastboot boot UniXNU/out/flash/boot-v4-payload.bigwin-cd88az-mc120-music-on.img` 上机验证：① `Music.app` 原生 FairPlay 播放不再闪退；② 进桌面后 150 s 不再触发黑屏/锁屏；③ MC120 R1–R12 CPU/GPU 调度与 `NativeMetal` 渲染延迟改善。

### 0-new. Apple Music Phase B 原生 FairPlay 流媒体（`libCoreLSKD.so` + `AVSampleBufferAudioRenderer`）：Gate 0 真 KSM 端到端解码 PASS + Phase 2 已合入 `UniXNU` + 测试镜像 `cd88ay-music-fairplay-on` 离线审计 PASS（2026-12-07 21:33；已上机暴露 `setIsITunesStoreRequest:` 闪退并见 `0-mc120` 修复）

- **查重记录（2026-12-07）**：`UniXNU/*`、`CrossDarwin/*`、`rponeawa/*`、`LLM-Docs` 均无 Phase B / `libCoreLSKD.so` Apple Music FairPlay Streaming 实现——**查过，没有**。
- **架构与设计计划**：[`docs/superpowers/plans/2026-12-07-apple-music-phase-b-fairplay-streaming.md`](docs/superpowers/plans/2026-12-07-apple-music-phase-b-fairplay-streaming.md)。
- **Gate 0 主机真 KSM 端到端实测 PASS**（`scripts/gate0-music-fairplay-smoke.py`）：
  - 逆向确认 `libstoreapi.so` / `libCoreLSKD.so` `KD*` 精确 C ABI，并查明 `libCoreLSKD.so` 初始化需 >1024 个 `pthread_rwlock_t`（修复 `bionic_shim.c` 1024 槽线性数组为 16384 槽开放寻址哈希表，同时消除 `libFPDIFor3P.so` `-44652`）。
  - 实测 `KDDecryptOneSampleiTunes` 5 参签名为 `(decrypt_ctx, flags, const uint8_t *src, uint8_t *dst, uint32_t len)`（无 IV 参数，IV 在 CKC 内部；`flags=1` 跳过前 16B 明文头，因此对从字节 0 加密的 `cbc2`/`cbcs` 音频帧前补 16 个 `0x00` 字节再截去返回前 16B 即可完整解密）。
  - 真轨 `1440857786`（`30:cbcp256`，`scheme=cbc2`，430 帧 AAC-LC）：`KD_GEN_MOVIE_ID` → `KD_GEN_SPC`（FPS v2, 5344 B）→ Apple 生产 KSM（`status=0`）→ `KD_PROCESS_CKC`（924 B CKC, `rc=0`）→ `KD_DECRYPT_BATCH`（ASan/UBSan 下 **22.8 ms / 14.4 MiB/s**）→ `afconvert` 检出 **438,208 帧立体声 44.1 kHz PCM（9.937 s，peak=17073，rms=2943.5）**。
- **Phase 1 & Phase 2 实现（`UniXNU` commits `7261988d`、`0f31cefc`、`4655b88d`）**：
  - `UniXNU/scripts/corefp-helper/{bionic_shim.c,corefp_ipc.h,corefp_ipc.c}`：16384 槽同步对象哈希表 + KD/FPS 会话与 opcodes `29..37`（含批量 `src -> dst` 解密 `KD_DECRYPT_BATCH`）。
  - `UniXNU/scripts/music-bridge/{MusicFairPlayController.hpp,MusicFairPlayController.mm,MusicBridge.mm,build.py}`：
    - 复用 `Music.app` 原生 `ITAVAsset.assetURL`、`hlsMetadataDict` 与 `ITMPAVItem._storeRequestContext`，零 Chrome / 零二次网页登录；
    - 通过 `iTunesCloud` `ICSecureKeyDeliveryRequest` + `ICURLBagProvider` 换取 CKC，经 `unixnu-corefp-helper` 分块（≤2 MiB）批量解密，经 `CMAudioSampleBufferCreateReadyWithPacketDescriptions` + `AVSampleBufferAudioRenderer` / `AVSampleBufferRenderSynchronizer` 原生 CoreAudio 输出（支持 AAC 与 Lossless ALAC、`UNIXNU_MUSIC_QUALITY=auto|aac|lossless`、seek/暂停/音量/路由切换自动重排）；
    - 双后端可切换：`UNIXNU_MUSIC_BACKEND=fairplay|widevine`（当 `unixnu-corefp-helper` 报告 `kd_fps_decrypt=true` 时默认走 `fairplay`，未配置 `.so` 时自动回退 `widevine`）。
- **本回合主机验证（全部 PASS；Not run on hardware）**：
  - `python3 -m unittest UniXNU/tests/macos/test_music_bridge.py UniXNU/tests/macos/test_corefp_helper.py UniXNU/tests/macos/test_ids_compat.py -v`：**14/14 OK**（含 ASan/UBSan 下的 M3U8/fMP4 AAC+ALAC 解析、双后端切换、Mock KSM+CoreFP 端到端与零会话泄漏验证、`arm64e` + pure-`arm64` 打包、真 `.so` 测试）；
  - `python3 UniXNU/scripts/test-runtime-inputs.py`：**7/7 OK**；
  - 二进制合规：`libunixnu_music_bridge.dylib`（`arm64e`，0 `__mod_init_func`，4K 签名 CDHash `8c0b4c40965b4e7bd7b67d069d267f9c2ade4ecb`）；`unixnu-corefp-helper`（pure `arm64` 0 PAC，`allow-jit`，4K 签名 CDHash `7efdb99905143ccf75bd8fef31dead198ffcfe87`）。
- **测试启动镜像 `cd88ay-music-fairplay-on` 已构建并通过完整离线审计（2026-12-07 21:32，Not run on hardware）**：
  - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88ay-music-fairplay-on.img`（`210,915,328` B，SHA-256 **`0c81f1a6a9234ed8653189fd5b17056e09e06fcb53992aec26eea0c8d6520a85`**）；
  - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88ay-music-fairplay-on.img`（`209,715,200` B，SHA-256 **`4ae5257bad34cf365355110637afbf3b719e52fe32dff5949d69e95621fe22f9`**；基线 `payload.cd88ay-music-fairplay-base.img` SHA-256 `47cff6ca…`）；复用已验证 `cd88ax` 内核（`143,933,440` B，`com.apple.kernel` 非代码 `__TEXT` 余量 `15,198 B`）与 12 GiB M6.0 UEFI 内核（SHA-256 `472370e2d8d473f41b0670ddb5b6129ff84afd53b4aca9a3571abc12f515946f`，`signature 0`）；构建日志 `UniXNU/out/build-logs/cd88ay-music-fairplay-on-payload-build.log` 退出码 `0`；溯源 `UniXNU/out/provenance/cd88ay-music-fairplay-on{,-images}.json`；
  - 离线审计 ALL PASS：`bootimg-contents.py` PASS；`unixnu.toml` `theme="oc-like"` 且 `args`（`900 B`）与 `scripts/baselines/awdl-on.args` 逐字一致；`NGPUADD2`（`412` 项，`17,603,928 B`，含 `7` 份固件 ELF）全部 **22/22 Mach-O `codesign --verify --strict` PASS 且 `kernel.macho.trustcache` 22/22 全命中（`missing=0`）**，明确包含新版 `libunixnu_music_bridge.dylib`（`arm64e`, `8c0b4c40…`）、`unixnu-corefp-helper`（`arm64`, `7efdb999…`）、`sheng-session-restorer`（`arm64e`, `203d1df3…`）与 `NativeAdrenoMetal`（`arm64e`, `37ad140d…`）；OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载。
- **下一步**：等待用户明确同意后用 `fastboot boot` 从内存启动 `boot-v4-payload.bigwin-cd88ay-music-fairplay-on.img` 上机实测 `Music.app` 原生 FairPlay 播放（以及确认 `~/Library/Logs/UniXNU/music-fairplay.log` 日志、Lossless ALAC 与 Phase 2 系统级有序会话恢复）。

### 0. 开机有序会话恢复（壁纸优先 + 轻量优先 1→2→3 串行前台恢复）：Phase 1 实机两轮 PASS + Phase 2 已合入 `UniXNU` `NGPUADD2` 镜像构建（2026-12-07 18:12）

- **查重记录（2026-12-07）**：`gh search prs --owner UniXNU "loginwindow OR wallpaper OR TAL OR relaunch"` 与本地子仓检查均无现成实现——**查过，没有**。
- **根因（反汇编本机 macOS `loginwindow` 实证）**：原生 TAL 默认 `TALAppStartCount = 2` 并发拉起、`TALAppReadyTimeout = 10.0 s`，且存在硬编码 60 s 全局签到定时器（`registerForPersistenceAllAppsNotificationAndSetTimer`）；在 SM8550 + 10.32 GiB RAM 冷启动时早期应用超时触发 `checkAllPersistenceAppsCheckedIn:` → `unstopApps(-1)`，一次性放行全部挂起应用，叠加 Electron/浏览器子进程提前上报 `NSApplicationDidFinishLaunching`，导致开机前 3–4 分钟桌面卡死。
- **已确认设计方案与 Phase 1 产物**（计划见 [`docs/superpowers/plans/2026-12-07-macos-ordered-session-restore.md`](docs/superpowers/plans/2026-12-07-macos-ordered-session-restore.md)）：
  - `scripts/session-restorer/SessionRestoreCore.h`：独立 C11 状态机与策略核心（Gate 0 基于 `kCGWindowOwnerPID → proc_pidpath` 语言无关路径判定并兼容中英文 `owner_name`、单应用串行就绪判据 `isFinishedLaunching` + 可见 `layer==0 >= 100x100` 窗口 + 进程树 CPU `<= 35%` 持续 `1.5 s`、单应用超时仅跳过单个应用不群放、`kern.memorystatus_vm_pressure_level` 位掩码 `1=NORMAL / 2=WARN / 4=CRITICAL` 熔断、MRU 队列去重并上限 `6` 个、关机/重启批量退出保护避免清空工作区）。
  - `scripts/session-restorer/sheng-session-restorer.m`：`arm64e` Aqua LaunchAgent（零 `/System` 修改、零屏幕录制 TCC 弹窗、`-Wl,-no_inits` 洁净、空载零轮询事件驱动 MRU 观测、单次启动 `kern.bootsessionuuid` 防重入，支持 `--status` / `--dry-run` / `--capture-now` / `--dump-windows` / `--force-restore`；方案 B 默认 `ActivateEach = true` 逐个前台跳出）。
  - `scripts/session-restorer/org.unixnu.sheng-session-restorer.plist`、`scripts/session-restorer/tests/session_restore_core_host.c`、`scripts/session-restorer/check-session-restorer-host.py`、`scripts/session-restorer/deploy-to-tablet.sh`（支持 `-i` / `--known-hosts` 与 SSH 流式上传，可逆安装与 `--uninstall` 一键回滚原生 TAL）。
- **主机验证结果（全部 PASS）**：
  - `python3 scripts/session-restorer/check-session-restorer-host.py`：
    1. `session_restore_core_host`（`-std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined`）：**PASS (147/147 checks)**（含 `zh-Hans` 本地化窗口名及 `proc_pidpath` 语言无关判定）；
    2. `plutil -lint org.unixnu.sheng-session-restorer.plist`：**OK**；`sh -n deploy-to-tablet.sh`：**OK**；
    3. 平板目标 `arm64e-apple-macos27.0` 编译（`-O2 -fobjc-arc -fstack-protector-strong -Wall -Wextra -Werror -Wl,-fatal_warnings -Wl,-no_inits`）：**0 警告 0 错误、0 `__mod_init_func`、`lipo=arm64e`、`--pagesize 4096` 签名校验通过**；
    4. 主机 `arm64` 非破坏性实跑 `--capture-now`、`--status`、`--dry-run`（同时实测触发主机 `WARN (raw=2)` 内存熔断 `RESTORE_STOP_MEM`）、守护进程 `SIGTERM` 优雅退出全部 PASS。
- **平板实机部署与运行态实测（2026-12-07 15:29–15:32，用户确认平板在线后部署，`bootsessionuuid=3A68A4DC-E3B8-459F-839B-C926F23642DB`）**：
  - 首轮部署立刻发现 2 项真实环境差异并就地修复：① 平板简体中文（`zh-Hans-001`）下 `kCGWindowOwnerName` 为 `墙纸` / `程序坞`，已改为 `kCGWindowOwnerPID → proc_pidpath` 语言无关路径判定；② `WallpaperAgent.app` 真实 Bundle ID 为 `com.apple.wallpaper.agent`（而非 `com.apple.WallpaperAgent`），已同步修正。
  - 修复重部署后实机核验全部 PASS：
    - `gate0_live_probe`: `wallpaper=1(WallpaperAgent(pid=507,layer=-2147483625,1524x1016)) dock=1 finder=1 login_overlay=0`；
    - `memory_pressure`: `NORMAL (raw_sysctl=1, stop_on_warn=1)`；
    - `TALBlockSavingAndLaunch = true`、`TALLogoutSavesState = false` 已写入用户域（原值已备份至 `~/Library/Application Support/UniXNU/tal-defaults-backup.txt`）；
    - LaunchAgent（`pid=1257`）实机验证：`SIGTERM` 触发 `SHUTDOWN_FLUSH preserved_apps=11`，重加载命中 `SKIP_RESTORE reason=already_restored_this_boot` 并于 `0.371 s` 进入 `OBSERVER_ACTIVE mode=event_driven_zero_poll`，实时捕获切换顺序（当前前 6 序：`Safari → Terminal → Steam → ActivityMonitor → AppStore → Maps`）。
- **平板实机方式 A（退出登录 → 重新登录）全链路实测 PASS（2026-12-07 16:52–16:54，`session=3A68A4DC-E3B8-459F-839B-C926F23642DB:lw=3096:1796633564`）**：
  - **退出登录防清空保护实机命中**：退出时 `loginwindow` 在发送 `SIGTERM` 前先关闭了 10 个 GUI 应用，代理精准捕获并记录 `SHUTDOWN_FLUSH reason=SIGTERM preserved_apps=11 discarded_pending_removals=10`，工作区 11 个应用完整保留零丢失。
  - **Gate 0 壁纸最先上屏**：重登后 `loginwindow` 切至 `pid=3096`（新会话键命中），`GATE0_READY elapsed_ms=7040 wallpaper=1(WallpaperAgent(pid=3186,layer=-2147483625,1524x1016)) dock=1 finder=1 login_overlay=0`；壁纸、Dock、Finder 全部就绪前未拉起任何用户应用。
  - **严格 1→2→3→4→5→6 前台串行恢复实测时间线**（原生并发 TAL 全程被 `TALBlockSavingAndLaunch=1` 静默；Steam 由自身登录项先启动后被自动去重跳过，队列顺延补齐 6 个）：
    1. `Maps`：出窗 `7.304 s`，CPU 降至 `0%` → `DONE_READY`（总 `13.015 s`）
    2. `Safari`：出窗 `4.009 s`，CPU 降至 `4%` → `DONE_READY`（总 `11.818 s`）
    3. `WPS Office`（`tree_pids=2`）：出窗 `7.926 s`，等待多进程初始化完成 CPU 降至 `29%` → `DONE_READY`（总 `26.815 s`）
    4. `System Settings`（`tree_pids=2`）：出窗 `6.912 s`，CPU 降至 `1%` → `DONE_READY`（总 `12.613 s`）
    5. `Terminal`：出窗 `4.564 s`，CPU 降至 `1%` → `DONE_READY`（总 `8.606 s`）
    6. `Activity Monitor`：出窗 `3.079 s`，CPU 降至 `28%` → `DONE_READY`（总 `8.126 s`）
  - **最终汇总**：`RESTORE_COMPLETE gate0=READY queued=6 restored=6 timed_out=0 skipped=0 mem_stop=0`，全程内存压力维持 `NORMAL (raw=1)`，随后 `+96.683s` 进入 `OBSERVER_ACTIVE mode=event_driven_zero_poll`；用户肉眼确认逐一恢复启动。
- **轻量应用优先动态路由升级与实机复验 PASS（2026-12-07 17:55 部署，18:00–18:02 退出登录→重登全链路实测 PASS，`session=3A68A4DC-E3B8-459F-839B-C926F23642DB:lw=4443:1796637644`）**：
  - 在 `SessionRestoreCore.h` + `sheng-session-restorer.m` 新增两阶段动态路由引擎（默认 `RoutingMode = lightweight-first`，支持配置 `PinnedApps` / `LightApps` / `HeavyApps` / `RoutingMode = mru`）：
    1. **选优阶段**：先保留 `PinnedApps` 及前 `6` 个最活跃 MRU 应用（避免低 MRU 轻应用挤掉刚用过的重应用）；
    2. **动态重排阶段**：综合实时进程树物理内存 `ri_phys_footprint`（`<= 140 MiB` 轻 / `>= 350 MiB` 重）、子进程数（`>= 4` 重）、历史启动耗时 EMA（`<= 10.5 s` 轻 / `>= 18 s` 重）与 `.app/Contents/Frameworks` 框架检测（Electron/CEF/Chromium/Qt），按 **`PINNED → LIGHT → MEDIUM → HEAVY`** 稳定排序（同类内保持 MRU 顺序），重应用天然排到末尾与内存熔断协同。
  - 同步收口 2 项微调：`wallpaper_timeout_ms` 放宽至 `15000 ms`；`startObserving` 初始同步改为 `touchFront:NO` 消除 MRU 轮转；`--status` 新增 `projected_next_login_route`；`deploy-to-tablet.sh` 先 `bootout` 再 `--capture-now`。
  - **主机验证**：`python3 scripts/session-restorer/check-session-restorer-host.py` 全部 PASS（ASan/UBSan **`184/184`**、`arm64e` 零 `__mod_init_func` + 4 KiB 签名、`projected_next_login_route` / `--dry-run` / `SIGTERM`）。
  - **平板实机复验数据（退出登录 → 重登，`pid=4566`）**：
    - 退出防清空保护命中：`SHUTDOWN_FLUSH reason=SIGTERM preserved_apps=11 discarded_pending_removals=6`；
    - Gate 0 独占 15 s 窗口让壁纸先初始化（`GATE0_TIMEOUT elapsed_ms=15031`，登录完成后 `WallpaperAgent pid=4527` 确认 `1524x1016` 在屏）；
    - **原 MRU #1 为重型 `WPS Office`，动态路由成功把前 5 个轻中量原生应用前置、把 `WPS Office` 推到最后 #6**：
      1. `Activity Monitor [LIGHT]`（原 MRU #3）：出窗 `3.054 s` → `DONE_READY` **`5.007 s`**（CPU `0%`，`78 MB`）
      2. `System Settings [MEDIUM→学习升为 LIGHT]`（原 MRU #2）：出窗 `4.830 s` → `DONE_READY` **`9.349 s`**（CPU `1%`，`102 MB`）
      3. `Maps [MEDIUM]`（原 MRU #4）：出窗 `2.501 s` → `DONE_READY` **`7.759 s`**（CPU `1%`，`307 MB`）
      4. `Safari [MEDIUM]`（原 MRU #6）：出窗 `5.538 s` → `DONE_READY` **`10.853 s`**（CPU `0%`，`52 MB`）
      5. `Terminal [MEDIUM]`（原 MRU #7）：出窗 `3.918 s` → `DONE_READY` **`7.871 s`**（CPU `1%`，`270 MB`）
      6. `WPS Office [HEAVY]`（原 MRU #1）：出窗 `8.633 s` → `DONE_READY` **`23.513 s`**（CPU `3%`，`309 MB`，`tree_pids=2`）
    - **最终汇总**：`RESTORE_COMPLETE mode=lightweight-first queued=6 restored=6 timed_out=0 skipped=0 mem_stop=0`，全程内存压力 `NORMAL (raw=1)`；前 5 个常用轻量/原生应用在 45 s 内全部就绪，且恢复完成后 `WPS Office` 仍保持 MRU #1（零轮转漂移），全部 6 个应用的真实 `avg_settle_ms` EMA 与 `rss` 已落盘。
- **Phase 2 镜像集成完成（`UniXNU @ bf4b7019`，主机全量验证 PASS；完整镜像尚未重打 / Phase 2 镜像本身 Not run on hardware）**：
  - **上游再次查重（2026-12-07 18:05）**：`git -C UniXNU fetch upstream`、`git -C UniXNU-sheng fetch upstream`、`gh search prs/issues --owner UniXNU / CrossDarwin / rponeawa` 均确认无 macOS TAL / `TALBlockSavingAndLaunch` / 有序会话恢复相关提交或 PR——**查过，没有**。
  - **新增组件与构建接入**：
    - `UniXNU/scripts/session-restorer/{SessionRestoreCore.h,sheng-session-restorer.m,org.unixnu.sheng-session-restorer.plist,build.py,tests/session_restore_core_host.c}`：编译 `arm64e-apple-macos27.0`（`-Wl,-no_inits`，零 `__mod_init_func`，4 KiB 页签名，CDHash `203d1df3e321e0212fee0a8dbde67fa068c07247`），系统级 `/Library/LaunchAgents/org.unixnu.sheng-session-restorer.plist` 指向 `/private/var/ngpu/bin/sheng-session-restorer --manage-tal`；
    - 新增两项镜像级安全防线：① `--manage-tal` 仅在用户域 `com.apple.loginwindow` 管理 `TALBlockSavingAndLaunch`（绝不触碰 `/Library/Preferences/com.apple.loginwindow.plist` 避免覆盖 `autoLoginUser`，且在 `Enabled=false` 时自动删键还原原生 TAL）；② `flock()` 按用户单实例锁，从 Phase 1 过渡到 Phase 2 镜像时不会双实例并发；
    - 接入 `UniXNU/scripts/build-boot-runtime.py`（`build_session_restorer_runtime`，`macos27` 默认开启、支持 `session_restorer=false` 关闭；自动打包进 `NGPUADD2` 并经 `addon_hashes` 写入 `owner-trust.bundle` / `kernel.macho.trustcache`，**零占用内核 `__TEXT`**）。
  - **本回合主机验证（全部 PASS）**：
    - `python3 UniXNU/scripts/check-session-restorer-runtime-host.py`：**PASS**（ASan/UBSan `184/184` checks、`NGPUADD2` 解包与 plist 校验、`addon_hashes` 精确命中 `arm64e CDHash=203d1df3e321e0212fee0a8dbde67fa068c07247`、`flock()` 单实例锁验证、`SIGTERM` 优雅退出、`ios27`/`other` 目标拒绝）；
    - `python3 scripts/session-restorer/check-session-restorer-host.py`：**PASS**（`184/184` + host `--capture-now` / `--status` / `projected_next_login_route` / `--dry-run` / `SIGTERM`）；
    - `python3 UniXNU/scripts/test-runtime-inputs.py`：**OK (7/7 tests)**。
- **上游 PR 已提交（2026-12-07 18:19，用户明确同意）**：
  - **[`UniXNU/UniXNU#352`](https://github.com/UniXNU/UniXNU/pull/352)**（分支 `zus12873:feat/macos-ordered-session-restore`、`cfbdf7a1`，基于 `upstream/main @ f383c9fa`，独立工作树 `UniXNU-pr-session-restorer`）；
  - 去板卡化为通用 macOS 服务 `unixnu-session-restorer` / `org.unixnu.session-restorer`（零 `sheng` 硬编码、零私密信息、零 AI 署名），在 PR worktree 内全量通过 `check-session-restorer-runtime-host.py`（ASan/UBSan `184/184`、`arm64e CDHash=d9603780bc5a22ecba3fa40f87fb66bdcc03357d`、`flock()` 单实例 + `SIGTERM`）与 `test_boot_template.py`（`13/13`）。
- **下一步**：等下次合包用 `./unixnu --os macos-27 build payload` 构建完整启动镜像时自动打入 `NGPUADD2` + `trustcache` 并做冷启复验；切到含 Phase 2 的新镜像后可用 `scripts/session-restorer/deploy-to-tablet.sh --uninstall`（保留 MRU 历史）清理旧 Phase 1 用户副本，由系统级 `/Library/LaunchAgents` 接管。

### 0.0 AirDrop 双向发现不了：根因与 `cd88r-awdl-mon-diag-on`（2026-12-05 04:2x，Claude；镜像 Not run on hardware）

- **在板实测（`cd88q-on`，`bootsessionuuid=714F013A-…`，`awdl=1`）**：
  - `awdl0` 为 `active`，有 `fe80::` 地址；`link id 15` 丢包为 0。
  - 30 s 一条的 `awdl: st`：平板持续发 PSF/MIF（固件完成 2346 成功 / 286 失败），但收到的 PSF、MIF、AWDL 数据帧都是 0，对端数 0。
  - WMI 管理帧收了 4412 个，其中动作帧 2 个、苹果厂商帧 0 个。监控状态环有 PPDU（`mo=6085/…`），交到 `rx_deliver` 的 MPDU 是 0。Wi-Fi 重连后计到 `mo=566/1`，偶尔交出 1 个。
- **本机 MacBook（Mac17,3，基础网络在 2.4 GHz 4 信道）同时段的日志**：
  - Mac 的 `awdl0` 活跃，信道序列 `[4 0 149 0 0 149 4 4 6 0 149 0 0 149 4 4]`，能看到另外两台苹果设备并缓存它们的 `_airdrop._tcp` 记录。
  - 平板 `72:5F:11:E1:57:65` 只出现在内核里：`actionFrameReport SUI … changed from 0 to N`，之后过段时间 `removePeer` / `Posted Peer Absence`。
  - 没有一次 `Peer Presence`，`wifip2pd` 里也没有平板的任何服务记录。
- **对 carbon 结论的核实**：
  - "平板发出的帧 Mac 收得到"成立。
  - "Mac 的 wifip2pd/sharingd 已解析出平板的 `_airdrop._tcp` PTR"不成立：那些记录来自对端 `3a:0a:b5:…`。
  - `Waiting set routable for Peer … to see this DUT` 说的是对端 `FA:F6:04:2D:39:67`，不是平板。但它说明了 Mac 的放行条件：对端要表现出看得见本机。
- **根因（已确认到这一层）**：平板收不到对端的 AWDL 帧。
  - 平板同步不到 Mac，发出的帧里也就体现不出看见了 Mac，Mac 因此只建对端、从不放行。这是"平板 → Mac"方向发现不了的原因。
  - 平板自己的对端表一直为空，这是"Mac → 平板"方向发现不了的原因。
  - 两个方向是同一个原因。
- **为什么收不到（未定位，`cd88r` 要回答）**：
  - WCN7850 没有独立的 monitor DMA，"非本机"（MO）帧的载荷只能经监控目的环（`rxdma_err_dst_ring`）拿到。
  - `cd88o` 和 `cd88q` 的 RX 过滤配置逐字相同，两版只有 `wifi7/dp_mon.c` 的取帧代码不同。o 前 4.4 s 交出过 160 个 MPDU（含 3 帧苹果 PSF，对端数到 2），q 基本为 0。
  - 当前配置给 RXDMA 缓冲环用的是普通 RX 的 TLV（`MPDU_START|RX_PACKET|MSDU_END`，`offset_valid=true`），也没有 monitor vdev。上游给 WCN7850 的 monitor 模式（`ath12k_dp_tx_htt_rx_monitor_mode_ring_config`）是 `MON_DEST_RING` TLV、`offset_valid=false`、FP+MO 全类型。
  - 光看代码分不清是"硬件没往目的环写"还是"写了但驱动没取出来"。
- **`cd88r` 诊断改动**：
  - `Ath12kWifi @ 6f81305`：新增 `tools/patches/ath12k-awdl-mon-diag.patch`。
    - 给监控目的环加计数。在 `awdl: st` 之后多打三行 `awdl: md1/md2/md3`：
      - 窥到的条目数 `pk`、取空 `z`；
      - 取空的原因：重复链路描述符 `du`、无 MSDU `nm`、无 skb `ns`、MPDU 无效 `bm`、PPDU 号等待 `ho`、推送原因丢弃 `dr`、地址不符 `pa`；
      - 卡住跳过 `sk`、PPDU 号不符退出 `br`；
      - 交付 `dv`，其中 AWDL 动作 `a`、AWDL 数据 `d`、其他 `o`、被拒 `rj`；
      - 状态缓冲 `ss`、目的环头尾 `hp/tp`，以及最近的 PPDU 号、错误码、解封装类型。
    - 新增运行时可选的 RX 配置变体：
      - 1：缓冲环用 `MON_DEST_RING` TLV，保留 REO 偏移；
      - 2：上游 monitor 模式的原样配置；
      - 3：只把状态环换成上游全类型过滤。
    - 非 0 变体 60 s 后自动回到 0。默认行为不变。
  - `UniXNU-sheng @ 79707fc`：`kern.unixnu_awdl_rxcfg`（仅 `awdl=1`，普通用户可写），用来选变体。
  - 主机测试（当回合）：`test-awdl-proto`、`test-p2p-awdl`（742 项）、`test-mainline-runtime`、`test-buffers`、`test-cfg80211-control`、`check-ath12k-exports`（35/35）、`check-log-formats`（119）、`check-wifi-awdl-host` 全部 PASS。
- **镜像 `cd88r-awdl-mon-diag-on`（Not run on hardware）**：
  - `UniXNU/out/flash/boot-v4-payload.bigwin-cd88r-awdl-mon-diag-on.img`，SHA-256 `cd7fb61e3aaf6964e3b8604a8e70fc68d11f6ca245a2636a3ed3fe0b00bf390c`。
  - 载荷 `payload.cd88r-awdl-mon-diag-on.img`，SHA-256 `0499d6ce51401f5e62c5ed9d8b983d2ebdfd433600b9878f40dfb539c3681b02`。
  - 启动参数与 `cd88q-on` 集合相同（只是 `awdl=1` 的位置不同）；UEFI 内核 `472370e2…` 不变；NativeMetal CDHash 在 trustcache 内。
  - 构建日志 0 警告 0 错误；`com.apple.kernel` 非代码 `__TEXT` 为 1,934,391 B，余量 11,209 B（同法量 cd88q 得 1,934,721 B，与原记录一致）。
  - 溯源 `UniXNU/out/provenance/cd88r-awdl-mon-diag-on.json`。
- **上机步骤**（须用户当次同意 `fastboot boot`）：
  1. 本机打开"隔空投送"窗口，让 Mac 的 AWDL 处于活跃发现状态。
  2. 把 `scripts/tablet-awdl-rxcfg-ab.sh` 传上平板，脱离 SSH 运行，依次试变体 `0 1 3 2`，每个 60 s，记录 `awdl:` 行和 en0 网关连通性，最后取回结果文件。
  3. 按计数定位：
     - `pk=0` 说明硬件没写目的环，看哪个变体能让 `pk`/`a` 增长；
     - `pk>0` 但 `z` 大，按取空原因修取帧逻辑。
     - 再把能用的配置固化为默认，确保不影响 en0。
- **`cd88r-awdl-mon-diag-on` 上机（2026-12-05 09:26，用户当次同意；启动前槽位 a、`slot-retry-count:a = 5`、4410 mV）**：
  - 平板约 4.5 min 后桌面登录，`awdl0` 变为 `active`。用户在本机打开了"隔空投送"窗口。
  - `scripts/tablet-awdl-rxcfg-ab.sh "0 1 3 2"` 在平板上脱离 SSH 跑完，每个变体 60 s。四种配置都一样：
    - 状态环持续报 PPDU，`ss` 从 634 涨到 6613，约每秒 20 个，过滤条件是"动作帧，含 MO"。
    - 硬件只往监控目的环写了 5 个条目（`hp=tp=40`），交付 5 个 MPDU，其中 1 个是苹果 AWDL 动作帧。
    - 那 1 帧到达时平板同步到了 1 个对端（`is_master=0 peers=1`，`rx_psf=1`），说明收帧之后的协议处理是通的。
    - 变体 2（上游 monitor 模式的原样环配置）也没有新条目，en0 全程可达。
    - 变体 1 那段末尾网关 ping 失败一次，回退后恢复。
  - **结论**：卡点不在 HTT 环过滤，也不在取帧代码。硬件看得见周围的 AWDL 帧（有状态），但不把 MO 载荷搬进目的环。
    - 上游 monitor 模式比这里多做的只有固件层的一步：建 `WMI_VDEV_TYPE_MONITOR` vdev 并在当前信道上 `vdev_start`/`vdev_up`。P2P 扫描的 promisc 标志替代不了它。
- **`cd88s` 修复（构建中）**：
  - `Ath12kWifi @ d167131`：新增 `tools/patches/ath12k-awdl-monitor-vdev.patch`。
    - AWDL 激活时由 worker 经 RX 过滤回调（模式 16/17）建一个独立的 monitor vdev，按上游 `ath12k_mac_monitor_vdev_start` 在当前信道上下文上 start + up。
    - 不置 `ar->monitor_started`，所以 AWDL 环配置和 `dp_mon.c` 里的 AWDL 截取保持不变，mac80211 也看不到 monitor 接口。
    - 每 5 s 复查一次，跟随家信道；随 P2P_DEVICE 一起拆除。
  - 这一版先默认关闭，用 `kern.unixnu_awdl_rxcfg` 的位 2 打开（位 3 表示不在 60 s 后回退）。
  - `UniXNU-sheng @ ca8569c`：子模块指针。
  - 主机测试（当回合）：Ath12kWifi 五套 PASS。`mac.c` 只在内核构建里编译。
- **`cd88s-awdl-monvdev-on` 上机（2026-12-05 09:50，用户当次同意；启动前槽位 a、`slot-retry-count:a = 5`、4317 mV）**：
  - 镜像 `boot-v4-payload.bigwin-cd88s-awdl-monvdev-on.img`，SHA-256 `c637c4991c31482dbc01b3832301c55f05bd5f886720f26e87fde547c73a78f6`。`ath12k_mac.o` 内有 `ath12k_awdl_mon_vdev_down` 等符号；非代码 `__TEXT` 余量 11,186 B。
  - A/B `0 4 6`：
    - 0（无 vdev）：目的环 60 s 写 0–2 个条目。
    - 4（monitor vdev + 默认环配置）：`monvdev 1 rc 0`。60 s 内目的环写了约 720 个条目，交付 725 个 MPDU，其中 AWDL 动作帧 24 个；平板收到的 PSF 从 1 到 19，MIF 从 0 到 7，多次 `is_master=0 peers=1`。只在 vdev 刚起来时网关 ping 失败一次。
    - 6（monitor vdev + 上游环配置）：与 4 相当。
    - vdev 起来后，固件也开始经 WMI 转交苹果厂商帧（`mg=…/41/40`）。
  - **收帧问题解决了，同步还不稳**：每分钟只有 13–24 帧 AWDL，对端 3 s 就过期，平板在 `peers=1` 和 0 之间来回跳。
  - 本机 Mac 内核 09:51:29 为平板建了对端，之后一直保留，说明平板发的帧 Mac 持续收得到。但 Mac 从没对平板跑 `isPeerRoutable`，也没有 `Peer Presence`。
  - Mac 对其他设备的判定日志是 `isPeerRoutable … Not Routable. Peer discovered(on 2.4GHz only) and is outside bubble`：先要过同步这一关，再按 RSSI 和频段判定。
  - 常开 vdev（`rxcfg=12`）约 6 分钟后平板失联，原因是息屏休眠（用户确认）。休眠会拆掉 AWDL，醒来后重建，开关回到 0。
- **时序模型错误（从代码和 Mac 日志确认，cd88t 修）**：
  - Apple 信道序列的每个槽是 4 个 AW = 64 TU，16 槽一周期 1024 TU。
    - 平板自己的信道序列 TLV 写的就是 `step count = 3`。
    - Mac 日志 `Inserting Awdl availability in RRM table` 里，每个序列槽占位图 4 个单位：4 信道 `bmap 0f 00…`，149 信道在第 1、5 字节，6 信道在第 4 字节。
  - 引擎却按 16 TU 一槽轮换，比 Apple 快 4 倍。
  - 同步时没用同步参数里的 TX down counter 和 AW 序号，相位对不齐 master 的槽。
  - 自己帧里 TX down counter 恒为 0，AW 序号每发一帧加 1。
  - Mac 在低功耗调度 `[4 0 149 0 0 0 0 0 6 0 149 0 0 0 0 0]` 下只在 149 开 2 个槽、6 开 1 个槽，平板的槽位和相位都不对，很难稳定收到。
- **`cd88t` 修复（构建中）**：
  - `Ath12kWifi @ 05133c0`：
    - 槽长 64 TU，`slot = (AW / 4) % 16`。
    - 按同步父节点的 TX down counter + AW 序号对齐 AW 时钟（偏差 > 1536 µs 才重同步）。
    - 自己帧按时间填 AW 序号、TX down counter、下个 AW 信道。
    - 驻留 = 本槽剩余 + 后续同信道槽（20–256 ms）。
    - 对端 5 s 过期。
    - 新增 `awdl: sp` 诊断行：最近一次对端同步参数，以及按 4-AW 槽和 1-AW 槽分别推算的下个 AW 信道（`c4`/`c1`），用实机验证槽长。
  - `Ath12kWifi @ e73d307`：monitor vdev 改为 AWDL 激活时默认开启，`kern.unixnu_awdl_rxcfg` 位 2 关闭它。
  - `UniXNU-sheng @ cfbdcec`：子模块指针，以及 sysctl 注释。
  - 主机测试（当回合）：`awdl_proto_test` 438 项（含新用例 `test_aw_clock_follows_parent`）、`test-p2p-awdl` 742 项、`test-mainline-runtime`、`test-buffers`、`test-cfg80211-control` 全部 PASS。
  - 已知瑕疵：`05133c0` 单独拿出来时，运行时测试的等待时间还是 3.5 s，要到 `e73d307` 才改成 5.5 s。
  - 上机时请保持平板亮屏，休眠会拆掉 AWDL。
- **`cd88t-awdl-aw-clock-on` 上机（2026-12-05 10:38，用户当次同意；槽位 a、`slot-retry-count:a = 5`、4204 mV）**：
  - 镜像 SHA-256 `8cdcbfd7ac6bdd6411c5cbd6a1415193c41e197d0e6267919527c5f2f8b07299`。
  - 10:42 AWDL 激活，monitor vdev 自动起来（`monvdev 1 rc 0`）。之后几分钟内 en0 断了：平板亮屏，Wi-Fi 不通（用户确认），没拿到同步日志。
  - **推断原因（未证实）**：驻留可达 256 ms；同步后照搬 Mac 的序列，包括 Mac 的 2.4 GHz 基础网络信道 4，加速序列里还有连续 3 槽在 4 信道。mDNS 一触发加速就长时间离开 36 信道，STA 被饿死。
  - 下次开机读 `kern.unixnu_prev_log` 核实。
- **`cd88u` 修复（构建中）**：
  - `Ath12kWifi @ 3b9066b`：ROC 只到当前槽结束（≤ 66 ms），后面同信道的槽在 STA 间隔后另起 ROC；照搬序列时只保留社交信道 6/44/149。
  - `UniXNU-sheng @ 64a0ead`：子模块指针。
  - 主机测试（当回合）：五套 PASS（`awdl_proto_test` 438 项）。
- **`cd88u-awdl-slot-roc-on` 上机（2026-12-05 10:58，用户当次同意；槽位 a、`slot-retry-count:a = 5`、4126 mV）**：
  - 镜像 SHA-256 `bf2e548a322369a26a70667a9717eed335630f061232b2fd7b821b10a62925f7`。
  - `kern.unixnu_prev_log` 为空：长按强制重启后不保留，cd88t 的现场没拿到。
  - AWDL 激活后很快又失联，连第一条状态都没取到。
  - 三次失联（cd88s 常开 vdev、cd88t、cd88u）的共同点是 monitor vdev 长时间开着，cd88s 的 60 s 窗口则正常。
  - **推断（未证实）**：同步到对端后过滤器切到模式 2（抓 MD/MO 数据），vdev 又停在 en0 的 36 信道上，同一 BSS 里其他设备的全部数据帧都进了监控目的环，挤占了与 en0 共用的接收缓冲。
- **用户报告 Mac 也找不到 iPhone（对照实验）**：
  - 平板停在 fastboot（AWDL 完全关闭）时，Mac 仍然找不到手机，与平板无关。
  - Mac 日志：平板从未成为 master，Mac 的 master 是 iPhone `3A:0A:…`（度量 521）。11:06 Mac 与 iPhone 的 AWDL 还在收发数据（RxPkts 717，RSSI −29）。
  - Mac 的 sharingd 反复报 `dropping endpoint - isAirDropable=false`，问题在隔空投送这一层（接收设置或锁屏状态）。
- **`cd88v` 修复（构建中）**：
  - `Ath12kWifi @ a8203f0`：模式 2 只在"有对端，且 ROC 已停在非 en0 的 AWDL 信道"时打开，家信道上只抓动作帧。运行时测试在断言模式 2 前多走一步，等 ROC 起来。
  - `UniXNU-sheng @ cda1948`：子模块指针。
  - 新增 `scripts/tablet-awdl-watchdog.sh`，在平板上脱离 SSH 运行：
    - 每 10 s ping 网关，每 30 s 把 `awdl:`/`wifi: rx` 行写进 `/private/var/tmp/awdl-wd.log`；
    - 连续两次失败时保存整份 wifi 日志到 `awdl-wd-fail-<n>.txt`，并把 monitor vdev 关掉（`rxcfg=12`），记录 en0 能否恢复；
    - 文件在持久 Data 卷上。
- **`cd88v-awdl-roc-data-on` 上机（2026-12-05 11:24，用户当次同意；槽位 a、`slot-retry-count:a = 5`、4079 mV）**：
  - 镜像 SHA-256 `35be34753088b958c6874250308871d5643631748cfa0a835b9297ca0a8010d9`。
  - 用户报告：Wi-Fi 没连上，之后连扫描都扫不到网络。
  - 随后经用户同意启动 `cd88s` 恢复，读出看门狗留在 Data 卷上的记录：
    - 开机 86 s 时 en0 正常：已关联 5180 MHz，RSSI −18，收发计数在涨，有 IP。看门狗从 60 s 起报网关 ping 失败，所以单靠 ping 不能判断 en0 断了，看门狗已改为只记录。
    - AWDL 约 99 s 激活。129 s 时 `monvdev 1 rc -67`（没有信道上下文），说明 STA 已掉线，vdev 根本没起来。monitor vdev 不是这次的元凶，cd88v 对模式 2 的推断也不成立。
    - STA 掉线后 AWDL 照常运行，30 s 内收到 38 个 PSF、31 个 MIF，同步到 2 个对端（`p=2`）。
    - **槽长被实机证实**：收到的真实同步参数是 `aw=52426 td=23 nc=149 c4=149 c1=0`。对端宣告的下个 AW 信道等于按每槽 4 AW 推出的 149，按每槽 1 AW 推出的是 0。
- **en0 掉线后重连不上的根因（由代码 + 现象推断，cd88w 修）**：
  - 保护逻辑只在"STA 扫描进行中"时让路。
  - AWDL 的 ROC 本身占着固件扫描引擎，airportd 的重连扫描一来就被 EBUSY 拒掉，保护逻辑看不到"正在扫描"。时序修好后 ROC 又准又密，STA 掉线后就再也扫不上，与用户看到的"扫不到网络"一致。
  - 最初那一下为什么掉线还没有直接证据；可能是 ROC 占空比过高。
- **`cd88w` 修复（构建中）**：
  - `Ath12kWifi @ 5bd8943`：
    - en0 未关联时 AWDL 不起任何 ROC，日志记 `awdl: roc held` / `roc resumed`。代价：平板没连 Wi-Fi 网络时暂不做 AWDL 跳频。
    - 已关联时两次 ROC 之间的家信道间隔：有对端或有待发数据时 128 ms，空闲发现时 192 ms（原为 64/128 ms）。
    - monitor vdev 改回默认关闭，用 `kern.unixnu_awdl_rxcfg` 位 2 打开，并且只在 en0 已关联时才起。
  - `UniXNU-sheng @ 1e7f911` + `5eaeba0`。
  - 主机测试（当回合）：五套 PASS。
  - 运行时测试跟着更新：断电重开后 AWDL 等 STA；间隔检查用新值。
- **`cd88w-awdl-sta-hold-on` 上机（2026-12-05 11:48，用户当次同意；槽位 a、`slot-retry-count:a = 5`、4008 mV）**：
  - 镜像 SHA-256 `6c0512d7b42a24d1760509c04ac1243528afb8f198abd9096a53f5412056ac62`。
  - monitor vdev 关闭时：AWDL 激活后 Wi-Fi 稳定 3.5 min，网关可达，链路 5180 MHz。
  - 打开 vdev 60 s：Wi-Fi 正常。AWDL 收到 102 帧动作帧，一度同步到 3 个对端（`is_master=0 peers=3`）。
  - **TX down counter 的语义被实机证实**：样本 `aw=52426 td=23`、`aw=28005 td=47`、`aw=43432 td=56`、`aw=43686 td=18` 都满足 `aw % 4` 加 `td/16` 等于 4，即距下一个 64 TU 槽边界的 TU 数。
  - 常开 vdev（`rxcfg=12`）：AWDL 明显更好，同步 2 个对端，收到 PSF 194、MIF 94、AWDL 数据帧 20（`da=…/20`）。但约 45 s 后 en0 收包停住（`packets in` 冻在 2309，worker `frames 0`，链路仍在），约 2 min 后 STA 重新关联。这次能自己恢复，说明 STA 让路逻辑起作用了。
  - **推断（未证实）**：模式 2 的 MD 数据把发给本机的单播也分流进了监控环。
  - **Mac 端新线索**：平板同步期间，Mac 内核反复报 `AWDL AF parse error for peer 72:5F:11:E1:57:65 reason=1`，每段连续几十帧，偶尔恢复一次。
    - 凌晨 0–1 点（cd88m 时期）就有，不是新改动引入的；附近其他设备全天只有 1 次。
    - 推断：这是 Mac 始终不放行平板的直接原因。
- **`cd88x` 修复（已构建，被 cd88y 取代，未上机）**：
  - `Ath12kWifi @ 79dd08d`：TX down counter 改为相对 64 TU 槽（收：槽起点加 `aw % 4` 个 AW；发：到下一槽的 TU 和下一槽信道）。
  - `Ath12kWifi @ 3e000a2`：模式 2 只加 MO 数据；`rxcfg` 位 4 可加回 MD，用来 A/B。
- **`cd88y` 修复（构建中）**：
  - `Ath12kWifi @ 23f585d`：MIF 的 ARPA TLV 在主机名后补 DNS 压缩指针 `0xC00C`（按开源 AWDL 实现的格式，凭记忆，待实机验证）。`rxcfg` 位 5 可以去掉 ARPA，用来 A/B。
  - `awdl_proto_test` 450 项（含新用例 `test_mif_arpa_tlv`），其余四套 PASS。
  - `UniXNU-sheng @ 9e6f837`。
- **cd88y 上机计划**：
  1. monitor vdev 默认关，先确认 Wi-Fi 稳定。
  2. `rxcfg=12` 常开 vdev（模式 2 只抓 MO），看 en0 是否还会卡。
  3. 看 Mac 的 `AF parse error` 是否消失；不消失就试 `rxcfg=44`（去掉 ARPA）。
  4. 看 Mac 是否出现 `isPeerRoutable`、`Peer Presence` 以及隔空投送列表。
- **`cd88y-awdl-arpa-on` 上机（2026-12-05 12:20，用户当次同意）**：
  - 启动前 `slot-retry-count:a = 4`，已按规则 `fastboot set_active a` 补回到 7；3942 mV。
  - 镜像 SHA-256 `4ac18e64067e81e245374031015a55d7d29726688f5c9d36519c8f77abfef363`。
  - monitor vdev 关闭时 Wi-Fi 正常（RSSI −78）。`rxcfg=12` 常开 vdev 后不到 1 min 平板失联：模式 2 只抓 MO 没有解决问题，看来是 monitor vdev 本身拖垮 en0，4 min 内也没自己恢复。
  - **ARPA 补指针后，Mac 仍报 `AF parse error ... reason=1`**（每段连续 5–66 帧），所以 ARPA 不是原因，或不是唯一原因。
- **`cd88z`（构建中，用于找出 Mac 解析失败的 TLV）**：
  - `Ath12kWifi @ 9c311f4`：`rxcfg` 位 6–12 各关闭一个可选 TLV：
    - 位 6：信道序列 0x12；
    - 位 7：选举 v1 0x05；
    - 位 8：选举 v2 0x18；
    - 位 9：数据路径状态 0x0C；
    - 位 10：服务参数 0x06；
    - 位 11：版本 0x15；
    - 位 12：服务请求/应答 0x01/0x02。
  - 同时记录收到的苹果 AWDL 帧的 TLV 清单（前 8 帧，之后每 30 s 一帧）和自己 PSF/MIF 的清单（每 30 s）。
  - `UniXNU-sheng @ 617dbd6`。
  - 上机步骤：monitor vdev 保持关闭（Wi-Fi 稳定），依次设 `rxcfg = 8 + 位`，每个 45 s，按时间窗数 Mac 内核里平板帧的解析错误；再对照 `awdl: rx`/`awdl: tx` 的 TLV 清单。
- **`cd88z-awdl-tlv-diag-on` 上机（2026-12-05 12:40，用户当次同意；槽位 a、`slot-retry-count:a = 7`、3862 mV）**：
  - 镜像 SHA-256 `675f0f838f093bb22dc7d5bfce275b8500da45b164dcd8304c74cd05e63769ba`。
  - 平板自己的帧：PSF 382 B `04:71 12:38 05:23 18:40 0c:13 06:9 15:2 02:122`；MIF 400 B，多一个 `10:15`。
  - `scripts/awdl-tlv-bisect.sh` 每 45 s 关掉一个 TLV，monitor vdev 全程关闭，Wi-Fi 一直稳定。
  - 按 Mac 内核原始日志逐窗还原：**只有关掉选举参数 v2（0x18）那一窗零解析错误**。上一段错误在切换前恢复，v2 一加回来 4 s 内又报错；其余 TLV 关掉都照样报错。
  - 随后单独长时间关掉 v2（`rxcfg=264`），Mac 2.5 min 内零解析错误。**确认 v2 TLV 格式错误是解析失败的原因。**
  - 关掉 v2 后 Mac 仍没发布平板在场：没有 monitor vdev，平板收不到帧，同步不进 Mac 所在的群组（master 是 iPhone）。
- **`cd88aa` 修复（已构建，Not run on hardware）**：
  - 镜像 SHA-256 `59d8b8680fbb29e73502535a0524da39970786c7661d1101d83bda43f9b010a7`，构建 0 警告 0 错误。
  - `Ath12kWifi @ 55a3dc8`：选举 v2 改为 Wireshark 的 AWDL 字段布局，self counter 放在偏移 36，偏移 28–35 置 0（布局凭记忆，待实机核对）。
  - `Ath12kWifi @ 81f49d1`：
    - monitor vdev 占空比模式（`rxcfg` 位 13）：AWDL 激活后先创建；ROC 停在非 en0 的 AWDL 信道时启动，离开时停止。这段时间 en0 本来就收不到包。md3 计启动/失败/停止次数。
    - 记录收到的苹果 0x18 TLV 原始字节，用来核对布局。
    - 运行时测试新增占空比用例。
  - `UniXNU-sheng @ f2e5f4e`、`6b7f993`。
  - 主机测试（当回合）：五套 PASS。
  - 上机计划：
    1. 默认设置下看 Mac 的解析错误是否消失（v2 带新布局）。
    2. `rxcfg=8200`（占空比 + 常驻）看 en0 是否稳定、AWDL 能否持续收帧和同步。
    3. 看 Mac 是否发布平板在场、隔空投送列表里是否出现。
- **`cd88aa-awdl-el2-duty-on` 上机（2026-12-05 17:47，用户当次同意；槽位 a、`slot-retry-count:a = 7`、4394 mV）**：
  - **选举 v2 修好了**：Mac 17:49:07 为平板新建对端，之后 2.5 min 零解析错误（旧布局几秒内就报错）。Mac 现在能完整解析平板的 PSF/MIF。
  - 平板的帧变大到 1116–1134 B：wifip2pd 塞了很多 0x02 服务应答 TLV。
  - 占空比 monitor vdev（`rxcfg=8200`）：
    - vdev 启动 643 次、失败 0、停止 643 次。
    - 30 s 只交出 3 帧 AWDL 动作帧，"其他"帧 1698 个。
    - en0 收包同样冻住（`packets in` 停在 1535，worker `frames 0`），丢包 66%、延迟约 100 ms。
    - 直到系统停掉 AWDL（`awdl: runtime stopped`），STA 重新关联后才恢复。
  - **结论（推断，证据较强）**：WCN7850 上只要有 monitor vdev，哪怕只在 ROC 期间启动，硬件就把发给本机的普通数据帧也送进监控目的环。驱动只截 AWDL 帧、其余丢掉，于是 en0 收不到包。
    - 上游 `ath12k_wifi7_dp_mon_rx_deliver` 把监控环里的帧一律标 `RX_FLAG_ONLY_MONITOR`，默认 STA 帧仍走 REO，在 WCN7850 上不成立。
  - 现在的局面：发送方向已对（Mac 能解析）；接收方向要么没有 monitor vdev（收不到苹果帧、同步不上，Mac 不放行），要么有 vdev（STA 收不到包）。
- **剩下的路**（当时列出）：
  - A. 把监控环里发给本机的普通帧转交到正常接收路径（要处理解密状态、A-MSDU、重排序），工作量大，测试期间 Wi-Fi 会反复不稳。
  - B. 先在 en0 不连网络时验证完整 AirDrop 链路（不受 STA 限制，可以常开 monitor vdev），确认同步、放行、mDNS、隔空投送是否通。代价是测试时平板不能用 Wi-Fi 网络，需要另找观测手段。
  - C. 暂停，回到日常镜像。
- **先做 A 的最小版本（`cd88ab`，已构建，Not run on hardware）**：
  - 镜像 `cd88ab-awdl-reinject-on`，SHA-256 `100168c451d17ac5953b108a5309ca0fdbc17ec8946543dabefdd55885f94bce`；构建 0 警告 0 错误，`__TEXT` 余量 10,861 B，NativeMetal cdhash 在 trustcache 里，启动参数与 cd88r 相同。
  - 依据：cd88aa 的 md3 显示监控环里最后一帧 `dc=1`（native wifi 解封装）、`pr=1`（按路由指令推送、不是错误）。陌生发送方的 AWDL 帧是 raw，解封装过的帧只可能来自有 peer 条目的 AP，即 en0 自己的帧。
  - `Ath12kWifi @ 8bddd49`：
    - 监控环里不是 AWDL、且已解封装的 MSDU，不再丢掉，交给与 REO 相同的逐 MSDU 处理和投递（`ath12k_wifi7_dp_rx_awdl_reinject`）。peer id、TID、首/末 MSDU 标志取自各自的 rx 描述符。
    - 这些帧不经过 REO：没有重排序，没有 PN 重放检查（只在 monitor vdev 开着时）。
    - `rxcfg` 位 14 恢复丢弃，用于 A/B。
    - md4 计数：转交成功/失败、raw 帧、解封装帧，以及最后一个"其他"帧的 FC。
  - `UniXNU-sheng @ d202abb`。主机测试（当回合）：五套 PASS；`check-ath12k-exports` / `check-log-formats` / `check-wifi-awdl-host` PASS。ath12k 源码只在内核构建里编译。
  - 上机计划：
    1. `rxcfg=4`（常驻 monitor vdev，60 s 自动回退）：看 en0 `packets in` 是否继续涨、md4 `ri` 是否增长、网关 ping。
    2. 稳定就设 `rxcfg=12`（粘性）：看平板能否持续收 PSF/MIF、同步，以及 Mac 是否对平板 `isPeerRoutable`、`Posted Peer Presence`，隔空投送列表是否出现。
- **`cd88ab-awdl-reinject-on` 上机（2026-12-05 18:14，用户当次同意；槽位 a、`slot-retry-count:a = 7`、4322 mV）**：
  - 开机后 AWDL 正常激活，en0 正常（`packets in 406`）。
  - 18:15:52 设 `rxcfg=4`（常驻 monitor vdev，60 s 回退）：15 s 内 SSH 就连不上，回退后也没恢复。用户开关 Wi-Fi 后**扫不到任何 SSID**，与 cd88v 一样，只能重启。
  - 用户在平板终端把内核 Wi-Fi 日志存到 `/private/var/tmp/c88ab-wifi.log`（只留在平板上，不进仓库）。重启进 fastboot，再次启动 cd88ab（用户当次同意，18:49），读到了文件：
    - **关键窗口丢了**：512 行日志被 airportd 约 40 次/s 的 `uc type 21`（关联结果）轮询刷满，最早一行在开机 186 s，开 monitor vdev 在约 95 s。md4 只剩 AWDL 重启后全 0 的值，**转交到底有没有起作用，无法判断**。
    - 之后 STA 离开（`leave`/`explicit link down`），AWDL 两次停启。设备中断完全停住（`interrupts 0`，MSI 计数停在 10690），开 Wi-Fi 后只多了几十个，扫描没有结果。**固件卡死**。
  - 修复日志刷屏：`UniXNU-sheng @ 49bb07d`。完全相同的关联状态轮询每 2 s 最多记一次，并带上省略的条数。只做过本地检查，还没进镜像。
- **三种 monitor vdev 方案都弄断了 en0**：常驻（cd88s–y）、占空比（cd88aa）、常驻加转交（cd88ab，这次还卡死了固件）。
  - 上游 Linux 的 WCN7850 monitor 模式（2025 年 13 个补丁，`6c262794` 打开 `supports_monitor`）：开 monitor 时把主接收缓冲环 `rx_mac_buf_ring` 整个改成 monitor 过滤（FP/MO 数据等），见 `deps/.../dp_htt.c:1210` 一带；监控环里的帧一律按 `RX_FLAG_ONLY_MONITOR` 交出。
  - 推断：上游没打算让这颗芯片同时跑 STA 和 monitor。补丁说明里也没提并存。
- **用户选定路线：只用 AirDrop、不连网（2026-12-05）**。en0 不连网络时跑 AWDL 并常开 monitor vdev，先验证 AirDrop 其余环节；STA 并存问题留到以后。
- **`cd88ac` AWDL-only 模式（已构建，Not run on hardware）**：
  - 镜像 `cd88ac-awdl-only-on`，SHA-256 `02047db19ad3f7e22e1444be04442993019b32c4dec762b66105a5e97ba73abb`；构建 0 警告 0 错误，`__TEXT` 余量 10,764 B，NativeMetal cdhash 在 trustcache 里，启动参数与 cd88r 相同。
  - `Ath12kWifi @ 68f6718`：`rxcfg` 位 15（32768）：
    - 生效条件：射频开着，en0 既没关联也没在加入网络。这时 AWDL 照常跳信道（不再为 STA 让路），monitor vdev 常开：有 en0 的信道上下文就落在那里，否则落在 149（回调模式 `0x10000 | 频率`，20 MHz）。有对端时 RX 过滤直接用模式 2。
    - awdl0 睡眠后再起来，新的 runtime 会继承这个设置。关 Wi-Fi 清除它，这也是退出这个模式的办法。
    - 运行时测试新增：设置后 en0 不连网也建 p2p 接口、发出 `0x10000|5745`；关掉再开 AWDL 后设置仍在；关 Wi-Fi 后清零，恢复让路。
  - `UniXNU-sheng @ d0e1d95`（另含 `49bb07d` 日志防刷屏）。主机测试（当回合）：五套 PASS，三项检查 PASS。
  - 平板端抓取脚本 `scripts/tablet-awdl-only-capture.sh`：脱离 SSH 运行，每 5 s 记 en0/awdl0 状态和最新 awdl 行，每 30 s 存一份完整日志（20 min 环）。
  - 上机步骤：
    1. 启动后 SSH 放脚本，带 `32776`（AWDL-only + 保持）运行。en0 连着时不会有任何变化。
    2. 用户断开 Wi-Fi 网络但不关 Wi-Fi，平板和 Mac 都打开隔空投送窗口，等 2–3 min，看双方是否出现对方。
    3. 关 Wi-Fi 再开，重新加入网络；扫不到 SSID 就重启。
    4. 读平板上的抓取文件、平板 sharingd 日志、Mac 内核和 sharingd 日志。
- **`cd88ac-awdl-only-on` 上机（2026-12-05 19:21，用户当次同意；槽位 a、`slot-retry-count:a = 7`、4227 mV）**：
  - awdl0 没激活时 `sysctl -w kern.unixnu_awdl_rxcfg` 返回 ENOENT：handler 先读，没有 runtime 就读到 -ENOENT。19:24 awdl0 激活后设成 32776。en0 连着时照常收包。
  - 用户断开网络（不关 Wi-Fi），平板和 Mac 打开隔空投送，**双方都没看到对方**。抓取记录里断网只有约 1 min（平板时钟 03:24:48–03:25:47），随后用户关开 Wi-Fi，**重新连网正常、固件没卡死**。
  - **AWDL-only 生效那段，平板第一次真正收到了苹果的帧**：
    - `monvdev awdl-only rc 0`；45 s 内 MIF 收包 45 → 268，PSF 28 → 54，monitor 路径 926 帧，AWDL 数据收 20 / 发 39。
    - 对端 2–3 个，`is_master=0`（跟随苹果的 master）。
  - 连着网时也收到了少量 PSF/MIF（`rx_psf=21`），md4 显示转交了 157 帧、失败 0。推断是苹果设备能解析平板的帧后，发来了单播帧。
  - **Mac 又报解析错误**（19:24:03–19:26:04，一阵 2–57 帧，中间能恢复），没有 `isPeerRoutable` 或 `Posted Peer Presence`。错误集中在平板跟随别人、`is_master` 来回切的时段。
  - 平板记录到了苹果真实的 0x18 字节，例如 `4634ad6e0c80 4634ad6e0c80 d98b0000 00000000 fe010000 fe010000 00000000 00000000 d98b0000`，与 cd88aa 修好的 v2 布局一致（偏移 36 是 self counter，metric 为 510）。
  - 苹果的 TLV 长度：`04:73 12:41 05:21 06:10..14 18:40 0c:47 07:20 11:14 15:2 21:14`，MIF 里还有 `10:40`。我们的是 `04:71 12:38 05:23 18:40 0c:13 06:9 15:2 02:…`。
- **找到选举 v1（0x05）的布局错误（`Ath12kWifi @ b52ca28`）**：
  - 苹果的 0x05 是 21 字节：flags、id、distance、unknown、master(6)、偏移 11 master metric、偏移 15 self metric、2 字节 unknown（OWL / Wireshark 布局）。
  - 我们发 23 字节，偏移 11 放的是 master counter，于是对方把 counter 读成 master metric。自己当 master 时那里是很小的数；跟随苹果 master 后变成对方的计数（数万），与"只在跟随时报错"吻合（推断，待上机核对）。
  - 已改成 21 字节，解析同步修改；proto 测试新增 v1/v2 逐字段断言（460 项 PASS）。
  - `598ebed`：没有 runtime 时 rxcfg 也能写。`5151544`：接收日志也打出 0x05 原始字节，上机核对用。`UniXNU-sheng @ bf12f6c`。主机测试（当回合）：五套 PASS，三项检查 PASS。
- **cd88ac 断网那一分钟的系统日志**（平板 03:24:45–03:25:47，Mac 19:24–19:27；读平板和 Mac 的统一日志）：
  - **平板发现了对方的隔空投送服务**：平板 wifip2pd 记录 `Received a new discovery result`：iPhone `3a:0a:…` 的 `_airdrop._tcp`（-24 dBm），Mac `46:34:…` 的 `_airdrop._tcp` 和 `_applicationservicepairing` / `_appsvcprepair`。也就是说，平板已经能经 AWDL 收到并解析苹果设备的服务应答。
  - **平板自己也在广播**：sharingd 通过蓝牙收到 iPhone 的 Type 5（`Device in everyone mode`），随即在 awdl0:8770 起了 AirDrop Bonjour 服务；wifip2pd 广播 `a88758be84ac._airdrop._tcp`（SRV 8770）和 AAAA/ARPA。平板的蓝牙收发都正常。
  - **Mac 始终没发现平板**：Mac 的 wifip2pd 只记录了 iPhone 的发现结果，没有一条来自 `72:5f:11`；内核没有 `Posted Peer Presence`，也没有 `isPeerRoutable`。
  - **经 awdl0 的 TCP 不通**：平板 rapportd 03:25:06 经 awdl0 连 Mac 的 IPv6 地址（`_appsvcprepair` 端口），wifip2pd 显示 `datapath established`，但 26 s 后 `Operation timed out`（60）。平板 sharingd 发现了两个 `_airdrop` 端点，只查了 TXT 记录，之后没有发起连接，37 s 后用户关掉了隔空投送窗口。
  - **推断的因果链**：Mac 不把平板当成 AWDL 对端（解析错误是首要嫌疑，v1 布局错误见上一条），于是既收不到平板的服务广播（Mac 看不到平板），也不接平板的数据帧（TCP 超时，平板连不上 Mac）。待 cd88ad 上机核对。
  - 平板 sharingd 还报 `Failed to provision pseudonym … IDSPseudonymErrorDomain Code=400` 和 `Pseudonym is not set`；Mac 同样报 `Pseudonym service does not have an active IDS account`，而 Mac 照样能和 iPhone 走 AWDL 建连。所以 pseudonym 暂不当作阻塞项。
- **`cd88ad-awdl-el1-on` 已打包**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88ad-awdl-el1-on.img`，sha256 `2e96471e0ed14b7c643ec54d00b62bb9e168a6e16cdd00200789d20db5032387`。
  - 构建 0 warning/error；__TEXT 非代码余量 10,762 B；启动参数与 cd88r 的 `-on` 完全一致；NativeMetal CDHash 在 trustcache 里；`bootimg-contents.py` 逐字节核对通过；provenance 记在 `out/provenance/cd88ad-awdl-el1-on.json`。Not run on hardware。
  - 上机计划：
    1. 开机后立即 `sysctl -w kern.unixnu_awdl_rxcfg=32776`。awdl0 没激活时也能写了。
    2. 用户断开网络（不关 Wi-Fi），平板、Mac、iPhone 都打开隔空投送（iPhone 设"所有人 10 分钟"），保持 4–5 min。
    3. 事后读平板 `awdl: rx 05` 的字节，核对苹果 v1 布局：偏移 11 应等于 0x18 里偏移 20 的 master metric。
    4. 同时看 Mac 是否不再报解析错误、是否 `Posted Peer Presence`、是否发现 `72:5f:11` 的 `_airdrop`，以及平板经 awdl0 的 TCP 是否建立。
- **`cd88ad-awdl-el1-on` 上机（2026-12-05 19:36 启动，用户当次同意）**：
  - 用户断网后平板、Mac、iPhone 打开隔空投送，**双方仍然都没看到对方**。
  - **v1 布局核对通过**：平板记到苹果的 0x05 字节 `00 0000 00 00 4634ad6e0c80 fe010000 fe010000 0000`，偏移 11 的 master metric 是 510，等于 0x18 偏移 20 的值。
  - **Mac 照旧报 `AWDL AF parse error … reason=1`**，所以 v1 不是这次的根因。Mac 对平板只有 `Posted Peer Absence` / `removePeer`，没有 `Posted Peer Presence`。
- **找到 reason=1 的根因：同步后我们发出的信道序列 slot 0 是 0**（逆向 26C5035r 的 IO80211Family 加 Mac 日志）：
  - `IO80211AWDLPeer::updateAwdlChanSeq`：对端序列第一项的信道号为 0 时返回 -3。`doMinimalAFProcessing` 收到非零返回值后返回 2（0x12 TLV 和 sync params 里内嵌的序列各有一条路径），`actionFrameReport` 把这一帧记成 reason=1。其它 slot 是 0 没关系，Mac 自己的序列里也有 0。
  - Mac 连着 Wi-Fi 时，低功耗序列的 slot 0 放的是它的 2.4 GHz 基础设施信道：Mac wifip2pd 记录 `Updated AWDL channel sequence to [4 0 149 0 0 0 0 0 6 0 149 0 0 0 0 0]`，有时是 `[4 0 149 0 0 149 4 4 6 0 149 0 0 149 4 4]`。我们采用 master 的序列时只保留社交信道，信道 4 被丢掉，slot 0 就成了 0。
  - Mac 日志时间线（cd88ad）：
    - 19:34:36 起 Mac 处在 `[4 0 149 …]`，19:41:20 开始对平板连续报 reason=1。
    - 19:42:20.074 Mac 打开隔空投送，切到全 149 的序列；160 ms 后 `AF parse RECOVERED for peer 72:5F:11… after 134 consecutive errors`。
    - 19:42:23 Mac 回到 `[4 0 149 …]`，19:42:28 错误又开始。
  - 这也解释了以前的现象："只在跟随苹果 master 时报错"，以及"Mac 先建 peer、随后又判定它消失"。平板自己当 master 时，slot 0 是 149，不出错。
  - 修复 `Ath12kWifi @ bd54d81`：采用 master 的序列时，slot 0 如果不是社交信道，就换成我们实际使用的社交信道（master 序列里第一个 5 GHz 社交信道，没有就取第一个社交信道）；active 和 idle 两套序列都这样处理。新测试把 0x12 TLV 和 sync params 的 slot 0 改成 161 后让平板跟随，断言发出去的两处 slot 0 都是 149（先确认测试失败，修完后通过）。主机测试（当回合）：`test-awdl-proto` 482 项 PASS，`test-p2p-awdl` 742 项 PASS，`test-mainline-runtime` PASS，`check-wifi-awdl-host` 1572 项 PASS。
  - 之前怀疑的 0x0C Data Path TLV（13 B，flags 0x0b22）：`parseAwdlDataPathTLVAndTakeAction` 按 flags 逐个读字段，长度不够就报 `DataPathTlv cannot be parsed` 并停止处理（也会记成 reason=1）。这条和 `updating ch sequence` 一样是 debug 级日志，Mac 默认不记，没法从日志排除。
    - 已追到的长度检查：bit 0、1、2、12、15 带字段；我们只置了 bit 1（6 B），7+6=13 刚好够。bit 7 和 bit 14 的分支没读完。
    - 所以暂不改 0x0C。上机后如果还有 reason=1，先读完 bit 7/14。
  - 逆向的全部结论记在 [`docs/issues/2026-12-05-awdl-af-parse-error-reason1.md`](docs/issues/2026-12-05-awdl-af-parse-error-reason1.md)：reason=1 的各种来源、`tlvCheckBounds` 的长度表、0x0C 字段表、核对用的 Mac 日志命令。苹果的二进制和反汇编只在会话临时目录里，没有入库。
- **`cd88ae-awdl-slot0-on` 已打包（含 `bd54d81`；Not run on hardware）**：
  - `UniXNU/out/flash/boot-v4-payload.bigwin-cd88ae-awdl-slot0-on.img`，SHA-256 `9a07f3872248499c2681fadc15dd420a814bbec71e53cc366d320b5b44d650cd`。
  - 构建 exit 0，0 个 warning/error（`UniXNU/out/build-logs/cd88ae-awdl-slot0.log`）；`nw_awdl_proto.o` 是 20:15 新编的。`__TEXT` 非代码余量 10,762 B。
  - 启动参数与基线 `scripts/baselines/awdl-on.args`（cd88r 的 `-on`）完全一致。NativeMetal CDHash 在 trustcache 里。`bootimg-contents.py` 核对通过。
  - provenance 在 `out/provenance/cd88ae-awdl-slot0-on.json`，记录 `UniXNU-sheng @ 0ed5bb1`、`Ath12kWifi @ bd54d81`、没有未提交改动。
  - 余量检查脚本和启动参数基线原来放在 `$TMPDIR`，现在挪进本仓库：`scripts/kernel-text-budget.py`、`scripts/baselines/awdl-on.args`。打包命令和 cd88ad 相同，只把 `N` 换成 `cd88ae-awdl-slot0`，并用这两个文件。
  - 上机计划（启动前先征得用户当次同意；先查 `current-slot`、`slot-retry-count:a`、`slot-unbootable:a`、`battery-voltage`，retry ≤ 4 时 `fastboot set_active a`）：
    1. 在 `UniXNU/` 下运行 `python3 -I local-tools/boot-sheng.py <镜像> --wait 60`。开机后 `sysctl -w kern.unixnu_awdl_rxcfg=32776`，再用 nohup 启动 `scripts/tablet-awdl-only-capture.sh`。
    2. 用户断开网络（不关 Wi-Fi），平板、Mac、iPhone 都打开隔空投送，保持 4–5 min。
    3. Mac：即使 Mac 处在 `[4 0 149 …]`，平板（`72:5F:11…`）的 reason=1 也应该消失，并出现 `Posted Peer Presence`，Mac wifip2pd 应发现平板的 `_airdrop._tcp`。日志命令见上面的文档。
    4. 平板：抓取记录里 `is_master=0` 那段的 `tx st` 照常；rapportd/sharingd 经 awdl0 的 TCP 应能建立。
    5. 结束后关 Wi-Fi 再开，重新连网。
- **`cd88ae-awdl-slot0-on` 上机（2026-12-05 20:2x，用户当次同意）**：
  - slot 0 修复生效：Mac 对平板的 reason=1 从 100 多次连续报错降到 1 次，Mac 也解析了平板的 SUI 变化。
  - 双方仍然看不到对方。Mac 从未上报平板：没有 `Posted Peer Presence`，没有 `Waiting set routable`，也没有 `no overlap slots`。平板经 awdl0 的 TCP 照旧超时。AWDL-only 窗口只有 88 s。
  - Mac 连着 Wi-Fi 时处在低功耗序列，只在 slot 2/10 听 AWDL 149、slot 8 听信道 6，其余时间在基础网络信道 4 上。
- **找到"Mac 从不上报平板"的根因：版本 TLV 0x10 让平板成了"老版本对端"**（逆向 26C5035r IO80211Family；记录在 [`docs/issues/2026-12-05-awdl-peer-never-posted-legacy-version.md`](docs/issues/2026-12-05-awdl-peer-never-posted-legacy-version.md)）：
  - Mac 只在 `shouldStopAFProcessing → isPeerRoutable → setPeerRoutable → postPeerPresence` 这一条路径上上报对端。
  - `isLegacyPeerNotRoutable` 把 0x15 版本 ≤ 0x1f 的对端当老版本，要求 `issynced`（Mac 推算的对端 AW 时间轴与自己相差 < 约 6.5 ms）。平板帧头的 `phy_tx = target_tx = 组帧时间`、接收时间戳取自监听环轮询时的 `ktime`，达不到要求，相关日志又都是 debug 级。
  - Mac 自己发的版本是 0xa2。修复 `Ath12kWifi @ bcb2c84`（版本 TLV 改为 0xa2，帧头的 0x10 不变）、`UniXNU-sheng @ 9532878`（子模块指针）。主机测试（当回合）：`test-awdl-proto` 485 项 PASS，`test-p2p-awdl` 742 项 PASS。
  - **更正下文 cd88q 一节的旧说法**："Mac 侧 `no overlap slots` 已 100% 消除""Mac 对平板打印 `Waiting set routable`"与日志不符，这两条只出现在 iPhone `FA:F6…` 身上，从没出现在平板身上。
- **`cd88af-awdl-ver-on` 已打包并上机（2026-12-05 22:2x 启动，用户当次同意；槽位 a、`slot-retry-count:a = 7`、3937 mV）**：
  - 镜像 `UniXNU/out/flash/boot-v4-payload.bigwin-cd88af-awdl-ver-on.img`，SHA-256 `d2b1350882d9fbc6b6519da04b58313fa4ce5e72f6342993263e3d6a7aaa438a`。
  - 构建 exit 0，0 个 warning/error（`UniXNU/out/build-logs/cd88af-awdl-ver.log`；日志里一条 ipsw 下载超时，重试后成功）。启动参数与 `scripts/baselines/awdl-on.args` 一致，NativeMetal CDHash 在 trustcache 里，`__TEXT` 余量 10,762 B。provenance `out/provenance/cd88af-awdl-ver-on.json` 记录 `UniXNU-sheng @ 9532878`、`Ath12kWifi @ bcb2c84`。
  - 平板地址变了，`local-tools/tablet-ssh.py` 报 `known_hosts names 3 hosts`：`out/ssh/known_hosts` 里同一把平板主机公钥登记在 3 个名字下。这次没改那个文件，直接用同一把密钥加 `HostKeyAlias` 连接。
  - 测试：22:33 设 rxcfg=32776 并启动抓取，AWDL-only 约 3 分钟（平板时间 06:34:14–06:37:07）。
  - **用户看到**：平板的隔空投送里能看到它自己、能给自己投送；Mac 和 iPhone 仍然看不到平板。
  - **Mac 内核**：照旧收到平板的帧，reason=1 只有 5 次就恢复；仍然没有 `Posted Peer Presence`，平板反复被 `Posted Peer Absence`。
  - **新现象**：wifip2pd 对平板连续报 `Failed to parse event[48]`（约 1000 次，载荷 994–1267 B，全部失败）。
    - 这条从 cd88af 开机后才出现，之前的窗口里一次都没有，也没有针对其它对端的。
    - 事件 48 是内核的 `apple80211_act_frm_hdr`（0x48 B）加上平板发出的整帧动作帧。说明改版本后 Mac 内核把平板当新版本对端，开始把整帧交给 wifip2pd 自己解码，而 wifip2pd 解码失败。具体失败的规则正在逆向 `/usr/libexec/wifip2pd`。
  - **平板侧**：跟随 Apple master（`is_master=0`），2 个对端，数据帧计数第一次不为 0（发 58 / 收 37）。wifip2pd 发了两次 IOCTL 120（单播服务请求，agy 说的 2a 这条路径确实会走到）。
  - 平板收到的 Apple 帧与我们的帧，TLV 长度不同：0x04 是 73/71，0x12 是 41/38，0x06 是 13/9，0x0c 是 47/13；Apple 还发 0x07/0x11/0x21，我们发的 0x01 在 Apple 帧里没见过。详见上面的文档。
  - **Mac → 平板方向在 wifip2pd 这一层已经通了**：平板的 wifip2pd 经 AWDL 发现了 iPhone 和这台 Mac 的 `_airdrop._tcp`（`Received a new discovery result … SRV cached in peer, resolve ready`），还对 iPhone 记了 `Posted peer presence … on awdl0`。平板的隔空投送里仍看不到它们，卡在 sharingd 经 awdl0 建 TCP。
  - **平板侧的缺口**：wifip2pd 发 presence 后会用 IOCTL 415（`APPLE80211_IOC_POST_PRESENCE_DONE`）回告驱动，我们把 415 当空操作，从不把对端登记进 IPv6 栈。awdl0 是 ND6ALT 接口，邻居项只能靠驱动登记。
    - 26C5035r 的 `setPOST_PRESENCE_DONE` 要求载荷正好 12 B，对端 MAC 在偏移 4，再交给 `IO80211AWDLPeer::pppDone`。
    - Mac 的 `pppDone` 把扣着的、来自该对端的包交给网络栈（`uploading %d packets to stack`）。所以 Mac 这边，wifip2pd 解析事件 48 失败 → 不发 presence → 平板的包一直被扣 → 平板的 TCP 超时。
- **Phase A 已实现（主机测试通过；内核构建中；Not run on hardware）**：
  - `Ath12kWifi @ 5403838`：wifip2pd/国家码设下来的信道序列 slot 0 为空时，用序列里的 5 GHz 社交信道（没有就用第一个信道）填上。新测试先失败后通过，`test-awdl-proto` 504 项 PASS，`test-p2p-awdl` 742 项 PASS。
  - `Ath12kWifi @ db3ba4b`：一个对端被另一个替换（数量不变）时也触发 `state_changed`。bridge 没有主机编译测试，靠内核构建验证。
  - `UniXNU-sheng @ 32c9d87`：IOCTL 415 按 Apple 的规则解析，对端交给新的邻居跟踪器 `struct sheng_awdl_nodes`。`WifiAwdl.cpp` 在锁外调用 `ifnet_notice_node_presence/absence`（AF_LINK 地址，XNU 由 MAC 推出 `fe80::` EUI-64）。对端离开驱动的对端表时撤销，回来时重新登记，AWDL 关闭或睡眠时全部撤销。日志 `wifi-awdl: node presence|absence … rc …`。`check-wifi-awdl-host` 1596 项 PASS。
  - `UniXNU-sheng @ 93dd877`：子模块指针。本仓库 `2024248`：抓取脚本每 30 s 把 awdl0 的 `ndp` 记到 `ndp.log`，并收 `wifi-awdl: node` 日志。
  - 查重：`gh search prs` 在 UniXNU / CrossDarwin / rponeawa 下搜 `awdl`、`node_presence`、`ND6ALT`、`airdrop`，只有上游已合并的 UniXNU#328（默认禁止运行 wifip2pd，修 30 s 睡眠超时），与这里不重复；本地各仓库 `git log --all -S ifnet_notice_node_presence` 无结果。查过，没有。
- **agy 方案审查**（逐条对照代码、XNU 源码和逆向；计划见 [`docs/superpowers/plans/2026-12-05-airdrop-awdl-presence-plan.md`](docs/superpowers/plans/2026-12-05-airdrop-awdl-presence-plan.md)）：
  - 成立：awdl0 置了 `IFEF_IPV6_ND6ALT`，驱动从不调用 `ifnet_notice_node_presence`，平板发往对端的单播 IPv6 会卡在邻居发现上（XNU `nd6_nbr.c` 在 ND6ALT 接口上不发 NS、丢弃 NA）。列为 Phase A。
  - 代码属实、影响待测：IOCTL 120 发裸帧、COUNTRY_CODE 写旧序列、`set_chanseq_mhz` 不保护 slot 0、唤醒后 `power_on` 不恢复、数据帧走 mgmt TX 且不等 ACK。
  - 不成立：要补 0x16/0x14 才能让 Mac 判可路由。`isPeerRoutable` 不读这两个 TLV。
- **Mac 的 wifip2pd 解码失败的根因：服务记录没有编成空口格式**（逆向 Mac 26B131 的 wifip2pd 和 26C5035r IO80211Family；规则写在上面那份文档的后两节）：
  - wifip2pd 逐个解 TLV，越界读就丢整帧。每个样本都死在 0x02：我们发的是平板 wifip2pd 经 IOCTL 120 交来的原样（`keyLen | 名字 00 rrtype 01 | valLen | 00 00 | 值`，名字用 D2D 代码），Apple 内核发出前会重新编码（`putAsNameD2Dv1` → `compressAwdl` → `copyData`），我们的板级层少了这一步。其它 TLV（0x04 71 B、0x12 38 B 等）都能解。
  - Apple 的做法：名字按 14 项 AWDL 字典重新压缩；只发含 airplay/raop/airdrop 的记录，PTR → SRV → TXT；ip6.arpa 的 PTR 改作 0x10（主机名就是 SRV 指向的那个 UUID 主机）；0x01 不上空口；0x06 带 SUI（IOCTL 119 设、每次 0x02 增删加一）和由记录名 CRC-8 算出的 SSTH。字典、CRC、SUI/SSTH 写入点都对照反汇编核过。
  - 修复（主机测试通过；Not run on hardware）：
    - `UniXNU-sheng @ d25457d`：板级推给驱动时按上面的规则编码，存储的 IOCTL 状态不变。`check-wifi-awdl-host` 1617 项 PASS（新用例先失败后通过）。
    - `Ath12kWifi @ 98aabf8`：驱动从板级的 0x10 取主机名，替换写死的 `sheng-macos`。`test-awdl-proto` 517 项、`test-p2p-awdl` 742 项、`test-mainline-runtime` PASS。`UniXNU-sheng @ 94344f2`：子模块指针。
    - 会话临时目录里的交叉核对（样本来自平板日志，不入库）：板级 C 实现与逆向代理独立写的 Python 模型对 9 个样本逐字节一致；板级输出经真实驱动组帧后的 9 个 MIF、9 个 PSF 在 wifip2pd 解码模型里全部能解（原来 9/9 失败）。解码模型是对反汇编的重写，不是真的 wifip2pd。
    - 与 Apple 仍有的差别：0x02 在 PSF 里也带，放不下时驱动按游标轮换；IOCTL 120 单播请求仍发裸帧（Phase B）。
  - 查重（2026-12-06 00:0x）：`gh search prs` 在 UniXNU、CrossDarwin、rponeawa 下搜 `awdl service`、`service response`、`compressAwdl`、`airdrop awdl` 都没有结果（同法搜 `awdl` 能搜到 UniXNU#328，与此无关）；`UniXNU`、`UniXNU-sheng`、`UniXNU-sm8550-common`、`NativeMetal`、`LLM-Docs` 里 `git log --all -S` 搜 `compressAwdl`、`_awdl_labels`、`putAsNameD2D`、`bonjour_offload`，只命中这次的 `d25457d`。查过，没有。
- **镜像 `cd88ag-awdl-svc-on`（含 Phase A 与上面的修复；Not run on hardware）**：
  - `UniXNU/out/flash/boot-v4-payload.bigwin-cd88ag-awdl-svc-on.img`，SHA-256 `e283fb48f900cfcf13336da1e54b6066103a804357b3ad6a1b7da078cd10268d`；载荷 SHA-256 `4be48bcb8e6383548ba99876e808942abc3186b5b7ea8375d7c8d9d6b19b68f0`。
  - 构建 exit 0、0 warning（`UniXNU/out/build-logs/cd88ag-awdl-svc.log`）。启动参数与 `scripts/baselines/awdl-on.args` 一致，NativeMetal CDHash 在 trustcache 里，UEFI 内核 `472370e2…` 不变，`__TEXT` 余量 10,602 B。内核里有新的字典表和 `wifi-awdl: node` 日志串，`_ifnet_notice_node_presence/absence` 已定义。provenance `out/provenance/cd88ag-awdl-svc-on.json` 记录 `UniXNU-sheng @ d25457d`、`Ath12kWifi @ 98aabf8`。系统镜像已卸载。
  - 早先只含 Phase A 的那次 cd88ag 构建（`cd88ag-awdl-nodes.log`）没有打包，已被这次取代。
  - 上机要看：Mac 不再报 `Failed to parse event[48]`；wifip2pd `Posted peer presence for 72:5f:11… on awdl0`、内核 `Posted Peer Presence`；访达隔空投送里出现平板。平板 `wifi-awdl: node presence`、`ndp.log` 里出现对端、隔空投送里出现 Mac/iPhone。然后双向各发 1 MB 文件核对 sha256。
- **cd88ag 上机结果（2026-12-06 00:09，AWDL-only，rxcfg=32776；详见 [`docs/issues/2026-12-05-awdl-peer-never-posted-legacy-version.md`](docs/issues/2026-12-05-awdl-peer-never-posted-legacy-version.md) 的"cd88ag 上机结果"一节）**：
  - 用户看到的：Mac、iPhone 与平板仍然互相看不到。
  - 发现层两个方向都通了：
    - Mac：`Failed to parse event[48]` 为 0；内核第一次 `Posted Peer Presence for 72:5F:11…`；wifip2pd 发现平板的 `_airdrop._tcp`；rapportd 解析出平板 `_appsvcprepair` 的 SRV。
    - 平板：wifip2pd 60 s 收 259 个动作帧、0 丢弃，给 Mac 报 peer presence，浏览了 Mac 和 iPhone 的 `_airdrop._tcp` 实例，`datapath established`。Phase A 生效，`ndp` 里有两台的 `fe80::…%awdl0`。
  - 卡在单播：Mac 发往平板的 SYN 重传 7 次以上没有回应；平板发往 Mac 和 iPhone 的 TCP 约 26 s 后失败；平板驱动整个窗口只收到 5 个数据帧（`da=55/5`）。
- **根因二：平板不带 HT/VHT 能力 TLV，Mac 不肯缓存它**（26C5035r IO80211Family）：
  - Mac 内核 `Ignoring cache request for 72:5F:11… have HTorVHT:0`，接着 `cachePeer: Peer could not be cached`。`addPeerToFWCache` 要求对端的 `htCapable` 或 `vhtCapable`。这两个标志只来自对端帧里的 0x07（`00 00` + HT Capabilities 正文，≤26 B）或 0x11（容器里的 VHT Capabilities 元素）。
  - Mac 和 iPhone 的每个 PSF、MIF 都带 `07:20` 和 `11:14`，平板一个都没发。
  - 修复（主机测试通过；Not run on hardware）：`Ath12kWifi @ ad5d6c1` 在 PSF、MIF 里发 0x07，20 B，与 Apple 同长同结构（20 MHz、SM 省电关、20 MHz 短 GI、RX MCS 0–7）。`test-awdl-proto` 537 项（新用例先失败后通过）、`test-p2p-awdl` 742 项、`test-mainline-runtime` PASS。`UniXNU-sheng @ fa82546`：子模块指针。会话临时目录里的端到端核对，18 个帧在 wifip2pd 解码模型里全部能解开。
  - 查重（00:3x）：`gh search prs` 在 UniXNU、CrossDarwin、rponeawa 下搜 `awdl HT capabilities`、`HTorVHT`、`enhanced data rate awdl` 都没有结果；本地 `git log --all -S ENH_DATA_RATE` 只命中 `2c3ca00`（只定义了标签）。查过，没有。
  - 还没解释：Mac 每隔二三十秒给平板报一次 `Posted Peer Absence`，下一帧到了又报出现。HT 修好后再看。
- **镜像 `cd88ah-awdl-ht-on`（cd88ag + 0x07；Not run on hardware）**：
  - `UniXNU/out/flash/boot-v4-payload.bigwin-cd88ah-awdl-ht-on.img`，SHA-256 `795913cf42396f4aa4a9fcd27041ee434c7b5d02b4bd38fc3753f5e59d3ba3a6`；载荷 SHA-256 `447d680922bcafd71f195db9841a94fd4a634bec10fe2d5a11d37c2d4175fcdd`。
  - 构建 exit 0，没有编译警告（`UniXNU/out/build-logs/cd88ah-awdl-ht.log`；日志里唯一的 warning 是一次 IPSW 分段下载重试，重试成功）。启动参数与 `scripts/baselines/awdl-on.args` 一致，NativeMetal CDHash 在 trustcache 里，UEFI 内核 `472370e2…` 不变，`__TEXT` 余量 10,602 B。provenance `out/provenance/cd88ah-awdl-ht-on.json` 记录 `UniXNU-sheng @ fa82546`、`Ath12kWifi @ ad5d6c1`。重新编译的 `nw_awdl_proto.o` 反汇编里能看到 0x07 的组帧代码。系统镜像已卸载。
  - 上机要看：Mac 内核不再打 `have HTorVHT:0`，`Cached peer count` 变成 1；Mac 发给平板的 SYN 有回应，平板驱动的 `da=` 接收数明显增长；平板发往 Mac 的 TCP 能建立。然后看两边的隔空投送，双向各发 1 MB 文件核对 sha256。
- **Mac 的隔空投送卡住一次（2026-12-06 00:3x）**：用户反映 Mac 找不到自己的 iPhone。旧的 sharingd（测试前就在运行）从 00:12 到 00:31 一直在 `dropping endpoint - isAirDropable=false`，端点名被日志隐去，分不清是平板留下的端点还是 iPhone。00:31:37 Mac 上运行了一次 `sudo`，sharingd 和 wifip2pd 随即被重新拉起。之后 Mac 重新发现了 iPhone，00:32:36 一次 4 MB 的发送 `result 0`。和平板测试有没有因果关系没有证实；平板的帧在 Mac 上最后一次出现是 00:25:53。
- **cd88ah 上机结果（2026-12-06 00:44，启动会话 `6799DE02…`；详见 issue 文档"cd88ah 上机结果"一节）**：
  - 用户结果：仍然互相看不到。
  - 根因二修好了（实机确认）：Mac 不再打 `have HTorVHT:0`，改为 `addPeerToFWCache: Adding peer=72:5F:11…`、`Caching peer … (V:a2)`、`Add cache indication … peer VALID`。
  - 新卡点：单播一帧都没成功。Mac 每次缓存平板后排队 21–40 帧，`txOk` 全 0、失败 100%（`txFailOther`，按 slot 计在 2/8/10），`RxPkts` 全 0；约 4–10 s 后 `Due to Inactivity` 撤销缓存。同一窗口里 Mac 和 iPhone 收发 270 多个包，失败 4%。
  - 这次 AWDL-only 只有约 100 s（08:47:08–08:48:49）。Mac 的缓存都发生在平板 en0 还连着的时候，失败在预期之内。AWDL-only 期间 Mac 没有再缓存平板，平板发的 20 个数据帧（含连 Mac 的 SYN）没让 Mac 起任何反应。
  - Mac 处于 AWDL Low Power（`DutyCycle 10`，`AWDL Active Time 9%`），en0 在 2.4 GHz，master 是 iPhone。单播要正好落进双方共同的 64 TU slot。
  - 待查：平板的 slot 时钟与实际 ROC 在信道上的时间对得多准（时钟由监控环处理时刻的主机时间推出，`rs=123/109`）；平板的数据帧只按自己的序列放行、不看目的对端的序列；IOCTL 120 单播服务请求是裸帧；数据帧不等 ACK。下一版先加计数，再定改法。
  - 下次测试 AWDL-only 至少保持 4–5 min，期间不要重连 Wi-Fi。
- **cd88ai：单播路径计数（Not run on hardware）**。只加计数，不改行为，一次 AWDL-only 测试就能分清卡在哪一层：
  - `Ath12kWifi @ e87d628`：每个收到的 PSF/MIF，按我们的 slot 时钟（resync 之前）看对端**自己的**序列在我们当前 slot ±2 里哪一格是这个信道（`al k=`，k=0 表示对齐），以及落在 slot 的第几个 AW（`q=`）。同一父节点的每个新帧，记我们和它的 AW 位置差（带符号，正数表示我们的时钟偏快或接收时间戳偏晚）、最大值和超过 8 ms 的次数（`dr=last/max/>8ms`）。
  - `Ath12kWifi @ 7b2cc98`：
    - 收到的 AWDL 数据帧按目的地址分：发给我们 / 组播 / 别人（`ua rxd=`）。
    - 发出的数据帧分单播 / 组播，单播里有多少帧发出时目的端按它自己的序列正在这个信道上（`txd=uc/grp/on`）。
    - WMI 发送完成按类别（单播数据 `ud`、单播管理帧 `um`、组播 `g`）和固件状态（0 / 1 / 3 / 其它）计数。ath12k 的 `wmi_process_mgmt_tx_comp` 只在状态 0 时给单播置 ACK，所以 `ud` 的 0 和 3 就是对端 ACK 与没 ACK。为此 `ath12k-awdl-live-bridge.patch` 把发出的帧也传给 hook。
    - ROC 从请求到固件就绪的延迟（`roc=max/avg` ms），以及帧从提交到发送完成的延迟（`tl=max/avg` µs）。
  - cd88ah 的抓取里 `st tx=` 的失败数约占 5%（2773/156），以前分不清是哪类帧、什么状态，这一版能分清。
  - 抓取脚本 `scripts/tablet-awdl-only-capture.sh` 已加上 `ua`、`al` 两行（`90e9191`）。每 30 s 还会在后台 ping `ff02::1%awdl0` 和每个 awdl0 邻居各两次，结果写进 `ping.log`（`c434581`），不靠 AirDrop 自己发起连接也有单播可看。测试时 Mac 这边也可以持续 `ping6 fe80::<平板 EUI-64>%awdl0`（要关沙箱跑）。
  - 主机测试：`test-awdl-proto` 569 项 PASS（新增 `test_slot_alignment_diagnostics`），`test-p2p-awdl` 742 项 PASS，`test-mainline-runtime` PASS（新增按类别和状态计数、按目的地址计数、ROC 和发送延迟的断言），`check-wifi-awdl-host` 1617 项 PASS。
  - 子模块：`UniXNU-sheng @ 2062854`。
  - 镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88ai-awdl-ua-on.img`，SHA-256 `f0f6b03d386b03e90436fd902d30423f62ed07524909cb9b67de79c98f0be0e8`；payload SHA-256 `1b736b4e0bdf72cf8c7908896149bd42ad853d63bcce9ca425ad8193b7560baa`。构建日志 `out/build-logs/cd88ai-awdl-ua.log`，exit 0，没有编译警告。启动参数与 `scripts/baselines/awdl-on.args` 一致，NativeMetal CDHash `ab6399…` 在 trustcache 里，内核文本余量 10,447 B。来源记录 `out/provenance/cd88ai-awdl-ua-on.json`。内核里能找到 `awdl: ua rxd=…` 和 `awdl: al n=…` 两个格式串，编译用的 `wmi.c` 已把发出的帧传给 hook。
  - 查重（2026-12-06）：`Ath12kWifi` `git fetch --all` 后 `git log --all -S` 搜 `tx_compl_hook(status, `、`rx_align`、`peer_chan_at`、`txd_uc`；`gh search prs` 在 UniXNU、CrossDarwin、rponeawa 下搜 `awdl unicast`、`awdl tx completion`、`awdl slot alignment`、`awdl`。查过，没有。
  - 读结果的办法：
    - `rxd` 发给我们的数在 Mac 缓存平板的窗口里不涨，说明 Mac 的单播没到平板的射频。
    - `ud` 的状态 3 多，说明平板发单播的时候 Mac 不在信道上。`txd` 的 `on` 远小于 `uc`，说明平板按自己的序列发、没对上 Mac 的序列。
    - `al` 的 k=0 不占多数，或者 `dr` 经常超过几 ms，说明平板的 slot 时钟本身就不准。这时改用最小延迟滤波（接收时间戳只会偏晚，取一段时间里最早的估计），或者改用硬件时间戳。
- **cd88ai 上机结果（2026-12-06 01:24，AWDL-only 满 4 min；详见 issue 文档"cd88ai 上机结果"一节）**：
  - 用户结果：仍然互相看不到；Mac 能看到 iPhone，看不到平板。
  - 根因三：平板的 AW 时钟跟着晚到的接收时间戳跳（同父节点漂移 −74 ms 到 +435 ms，每 30 s 最大 440–590 ms）。Mac 对平板打 `SYNC_INFO … sequence number:(50216), current window:(50240) … timeSync(Dut:false Peer:false), SyncErrors(8→16)`。
  - Mac 整个窗口一直缓存平板、每秒想发 ping，`txOk` 0、全是 `txFailOther`、`txNoAck` 0、`RxPkts` 0：Mac 根本不往空口发。
  - 平板 134 个单播数据帧没有任何 WMI 完成（`ud=0/0/0/0`），完成全是组播类，数目正好等于 PSF+MIF+组播数据。ath12k 静默丢弃 `WMI_OFFCHAN_DATA_TX_COMPLETION_EVENTID`。
- **cd88aj：时钟最小延迟滤波 + offchan 数据完成事件（2026-12-06 01:47 已上机，结果见下一条）**：
  - `Ath12kWifi @ e7a295f`：偏差 < −1536 µs 立即采用；偏差 > +1536 µs 不动，只有连续 3 s / 8 帧都超前才按最小偏差拨回。
  - `Ath12kWifi @ b829d9a`：`ath12k-awdl-offchan-data-compl.patch` 处理 offchan 数据完成事件，走 `wmi_process_mgmt_tx_comp`；`ua` 行加 `oc=`。
  - 主机测试：`test-awdl-proto` 773、`test-p2p-awdl` 742、`test-mainline-runtime`、`check-wifi-awdl-host` 1617，全部 PASS。
  - 子模块：`UniXNU-sheng @ 69900bc`。查重写在 issue 文档里：查过，没有。
  - 镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88aj-awdl-clock-on.img`，SHA-256 `44d70bd4526d4bf396b8f7d812826040024d3381991791832ab2158dd6b6a50e`；payload SHA-256 `f21698a8f8ba73994e19def9c88d29b4a9d814d99ecb1ca73c6250621f723705`。构建日志 `out/build-logs/cd88aj-awdl-clock.log`，exit 0，没有编译警告。启动参数与基线一致，NativeMetal CDHash `ab6399…` 在 trustcache 里，内核文本余量 10,348 B。来源记录 `out/provenance/cd88aj-awdl-clock-on.json`。
  - 上机看：Mac 的 `SYNC_INFO` 里平板的序号是否等于当前窗口、`SyncErrors` 是否不再增长；`Cached:<72:5F:11…>` 的 `txOk`/`RxPkts` 是否出现非 0；平板 `al` 的 `dr` 是否收在几 ms 内、`ud`/`oc` 是否有数。
  - Mac 侧 ping 改用 `ping6 -c <次数>`，否则被 kill 时输出丢在缓冲区里。
- **cd88aj 上机结果（详见 issue 文档"cd88aj 上机结果"一节）**：
  - 时钟修复生效：Mac 对平板不再有 `SYNC_INFO`/`SyncErrors`。
  - Mac → 平板：Mac 每 16 s 把平板加进固件缓存（与 iPhone 同为 `role 6`），帧几乎立刻全部 `txFailOther`（`txNoAck` 0），7 s 后 `Due to Inactivity` 删掉。平板这次收到 76 个发给自己的数据帧，还不知道发送方和有没有回 ACK。
  - 平板 → Mac：单播数据 90 帧，`ud` 和 `oc` 都是 0；固件既不走 mgmt 完成事件，也不走 offchan 完成事件，收下后不再回应。
  - 平板 09:57:32 自动睡眠，有效窗口约 7 min；下次让屏幕常亮。
- **cd88ak：单播数据改走 offchan 数据命令 + 自收帧重传统计（2026-12-06 02:22 已上机，结果见下一条）**：
  - `Ath12kWifi @ fb27d83`：P2P 设备上的单播数据帧改用 `WMI_OFFCHAN_DATA_TX_SEND_CMDID`，只在固件声明 offchan 服务位（123 或 144）时这样发；服务位记日志并写进 `ub` 行。
  - `Ath12kWifi @ d847e55`：发给自己的数据帧统计 Retry 位、SA+序号重复和发送方前缀（`ub sf=`），用来判断平板有没有回 ACK。
  - 主机测试：`test-awdl-proto` 773、`test-p2p-awdl` 742、`test-mainline-runtime`、`check-wifi-awdl-host` 1617，全部 PASS；`wmi.c` 的改动只有源码不变式覆盖。
  - 子模块：`UniXNU-sheng @ 29c8e0f`；抓取脚本 `8de0302` 加了 `ub` 行。查重写在 issue 文档里：查过，没有。
  - 镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88ak-awdl-ocdata-on.img`，SHA-256 `a72ab828ca22f737b0eb34785b2a3a3752bbb261b259aefc5cad0adc785e9f12`；payload SHA-256 `4074a0ddab791307af5a5feecfa6d02cc34297158bcafcc22064a933ce5b6a00`。构建日志 `out/build-logs/cd88ak-awdl-ocdata.log`，exit 0，没有编译警告。启动参数与基线一致，NativeMetal CDHash `ab6399…` 在 trustcache 里，内核文本余量 10,207 B。来源记录 `out/provenance/cd88ak-awdl-ocdata-on.json`。
  - 上机看：开机后 `awdl: wmi svc` 那一行；`ub` 的 `oc` 第三个数是否增长、`ud` 是否出现成功；`sf` 的重传比例和发送方；Mac 的 `RxPkts`/`txOk` 是否出现非 0。
- **cd88ak 上机结果（详见 issue 文档"cd88ak 上机结果"一节）**：用户结果仍然互相看不到。
  - 根因四（平板 → 对端）：单播数据帧在 mac80211 的 `ieee80211_tx_h_check_assoc` 里被丢（目的站点未关联），从没到过驱动：`txd` 单播 213，`sv=0`、`oc=0/0/0/0`。主机测试复现。
  - 根因五（对端 → 平板）：平板不回 ACK：发给平板的 116 帧里 107 帧带 Retry、99 帧重复（`sf=107/99`），发送方是 iPhone 和 Mac。
- **cd88al：mac80211 放行 P2P 设备单播数据 + ROC 扫描方式 A/B（2026-12-06 10:13 已上机，结果见下一条）**：
  - `Ath12kWifi @ 826a5bb`：`tx.c` 生成为打过补丁的副本，`check_assoc` 像放行 OCB 一样放行 P2P 设备；先写的失败测试改后通过。
  - `Ath12kWifi @ 944145a`：rxcfg bit 16 去掉 ROC 的混杂过滤、bit 17 改成主动扫描，`ub` 行 `rc=` 记当前方式。
  - 抓取脚本 `aea8b9e`：按 AWDL-only 窗口里的秒数依次写 rxcfg。上机用 `nohup sh /private/var/tmp/awdl-only.sh 20 32776 100:98312,200:229384`。
  - 主机测试：`test-awdl-proto` 773、`test-p2p-awdl` 742、`test-mainline-runtime`、`check-wifi-awdl-host` 1617，全部 PASS。
  - 子模块：`UniXNU-sheng @ f467e6f`。查重写在 issue 文档里：查过，没有。
  - 镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88al-awdl-uctx-on.img`，SHA-256 `46faba06b47244334054a4d76a61368cfb2e41a1e3db1ec7d3ccaedf644bb50d`；payload SHA-256 `fb72dac73e791674dfd61dba44c95a7a77f39038e155c0df3f15ea3c815a7b1f`。构建日志 `out/build-logs/cd88al-awdl-uctx.log`，exit 0，没有编译警告；内核里的 `mac80211_tx.o` 由打过补丁的 `tx.c` 编出（输入哈希 `8c7a618a…` 与 `source.json` 记录一致）。启动参数与基线一致，NativeMetal CDHash `ab6399…` 在 trustcache 里，内核文本余量 10,201 B。来源记录 `out/provenance/cd88al-awdl-uctx-on.json`。
- **cd88al 上机结果（2026-12-06 10:13–10:27，用户当次同意；槽位 a、`slot-retry-count:a = 7`、`3731 mV`，`bootsessionuuid = DAE7DCA5…`；详见 issue 文档"cd88al 上机结果"一节）**：
  - **平板 → 对端单播数据 TX 首次端到端跑通**：`ub sv=103`（123/144 服务位均支持），237 帧经 `WMI_OFFCHAN_DATA_TX_SEND_CMDID` 下发（`oc=0/0/237/0`）并正常收到完成事件（`ua ud=177/14/46/0`），对端在信道上的 181 帧中 **177 帧获硬件 ACK（97.8%）**；Mac 内核首次录得 **`RxPkts = 123`**；平板 `ping.log` 首次经 `awdl0` 收到 Mac 与 iPhone 的单播 IPv6 Echo Reply。
  - **对端 → 平板不回 SIFS ACK 锁定真正根因**：`rc=10`/`rc=11`/`rc=13` 三段均无 ACK（Mac `txQ=626, txOk=0, txFailOther=626`，平板 `sf=81/77`）。源码审计定位 `deps/linux/net/mac80211/iface.c:2214–2228` 创建 `NL80211_IFTYPE_P2P_DEVICE` 时**忽略 `params->macaddr`**，直接写入 `en0` 出厂 MAC（`wiphy->perm_addr`），导致 WCN7850 `P2P_DEVICE` 固件 VDEV 地址与 `awdl0` LAA MAC 不一致，RXPCU 拒绝发 16 µs SIFS ACK。
  - 另观察到：① iPhone SDB（slot 8 = ch 40）当选 Master 后滤掉 slot 8 导致 ch 6 ROC 冻结 4.5 min；② `en0` 在线且 `monvdev=OFF` 时仍收 372 帧动作帧 + 12 帧单播数据并成功发出 45/51 获 ACK 单播帧，为后续无 monitor vdev 共存提供线索。
- **cd88am：修复 `P2P_DEVICE` MAC 错配 + 单播槽位门控/Retry 去重/ch 6 保留/槽首 MIF（2026-12-06 12:09 已上机，结果见下一条）**：
  - 完整五阶段设计方案已归档至 [`docs/superpowers/plans/2026-12-06-airdrop-unicast-and-coex-plan.md`](docs/superpowers/plans/2026-12-06-airdrop-unicast-and-coex-plan.md)（`d1f44fb`）。
  - `Ath12kWifi @ 49fc32d`：新增 `tools/patches/mac80211-awdl-p2p-device-macaddr.patch` 修补 `mac80211/iface.c` 采纳 `params->macaddr`（登记在 `tools/prepare-mac80211.py` 与 `out/mac80211/source.json`），`nw_awdl_bridge.c` 打印 `p2p up` 实际 MAC；先红后绿通过主机测试。
  - `Ath12kWifi @ 820e65a`：新增 `nw_awdl_proto_peer_ready_on_chan()`（6 ms 槽尾保护）与 `tx_slots` 就绪扫描（组播/对端在槽/320 ms 兜底，保同对端 FIFO，无忙等）；`nw_awdl_data_rx_hook()` 按 `(SA, TID, sc)` 对带 Retry 位的自收重复帧在解封前去重；Master 缺 ch 6 时保留 `slot 8 = ch 6`；有对端时槽首补发 MIF；零新增日志格式串。
  - `UniXNU-sheng @ c0759a4`：子模块指针。查重记在 issue 文档里：查过，没有。
  - 宿主机验证（当回合）：`test-awdl-proto` 795、`test-p2p-awdl` 742、`test-mainline-runtime`（`allocations=1686 frees=1686`）、`test-buffers`、`test-cfg80211-control`、`check-wifi-awdl-host` 1617、`check-ath12k-exports` 35/35、`check-log-formats` 119/119 全部 PASS。
  - 镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88am-awdl-p2pmac-on.img`（`210,915,328` B，SHA-256 `43e47c5b5b90b3e1a08a45028c476c3a0264922cff10d9ff5e38ac336cc870e4`）；payload `payload.cd88am-awdl-p2pmac-on.img`（SHA-256 `289273e355bc72cb498f53115ad1df86219527248f7eb59eeb716b54a968896b`）；内核 `kernel.macho`（SHA-256 `fb9855709a28943f0876fc8dc397b1dcd8a032c68540c3d2b8887e7a984f8d5c`）。构建日志 `out/build-logs/cd88am-awdl-p2pmac.log`，exit 0，0 警告 0 错误；`com.apple.kernel` 非代码 `__TEXT` 余量 `9,642 B`；来源记录 `out/provenance/cd88am-awdl-p2pmac-on.json`。
- **cd88am 上机结果（2026-12-06 12:09，用户当次同意；槽位 a、`slot-retry-count:a = 7`、`3984 mV`，`bootsessionuuid = 17CE52F1…`；详见 issue 文档"cd88am 上机结果"一节）**：
  - **重大突破：硬件 16 µs SIFS ACK、全 MTU TCP 传输与不断网 `en0 + awdl0` 共存一次全通**：
    - `awdl: p2p up slot=1 mac=72:5f:11:e1:57:65` 生效（已与 `en0` MAC 分离）；
    - 在 **`en0` 正常连着 Wi-Fi、`rxcfg=0`（未开 monitor vdev、未断网）** 状态下：
      - 入站单播重传从 `cd88al` 的 95% 骤降至 0%–7.7%（`sf=0/0` → `1/0` → 128 KB TCP 压测后 `21/8` / 271 帧，且 8 帧重复被去重逻辑挡下）；
      - Mac 内核 `Cached:<72:5F:11…>` 首次出现 **`txOk = 49 / 57`（单窗最高 `6/6 = 100%`）**、**`RxPkts = 35`**；
      - 平板出站单播 100% 命中对端在槽（`txd=260/8/260`），`ud=206/38/9/0`（仅 3.5% NoACK；38 帧槽尾 discard 由突发灌满固件队列引起）；
      - Mac ↔ 平板经 `awdl0` 双向 `ping6` 最低延迟 **`13.744 ms`**；带 `SO_RECV_ANYIF` 的双向 IPv6 TCP 满载 1500 B MTU **128 KB 随机二进制往返（256 KB）仅用 `2.0 s`，SHA-256 逐字节一致**；`en0` Wi-Fi 全程无断流（`md4 ri=1948/0`、0 stalls）。
  - **随后暴露的休眠唤醒缺陷（根因六）**：平板休眠约 51 min 唤醒后，`awdl0` 永久停在 `status: inactive`，导致隔空投送只能看到平板自己；实测即使手动开关 Wi-Fi（`wifi: radio off/on applied`）也无法恢复。根因：`sheng_awdl_handle_sleep()` 清零 `st->power_on = 0u`，`sheng_awdl_handle_wake()` 未恢复 `power_on`，且 macOS `airportd` 的 `kPower(1)` 只发给 `en0` 不发给 `awdl0`。
- **cd88an：修复休眠唤醒自愈 + `en0` 电源联动 + 6 帧 WMI TX 流控 + Apple `COUNTRY_CODE` 槽位（2026-12-06 16:08 已上机，结果见下一条）**：
  - `Ath12kWifi @ caf0bfa`：`nw_awdl_bridge.c` 在硬件完成回调激活后将 WMI 离信道数据 TX 在途上限钳在 6 帧（含 80 ms 陈旧保护，完成回调释放槽位后立即重arm `tx_kick`），消除 TCP 突发导致的槽尾 `DISCARD`；先红后绿通过主机测试。
  - `UniXNU-sheng @ be70ffe`：`WifiAwdlCore.h` 增加 `power_before_sleep`（防双次休眠回调覆盖），系统唤醒自动恢复 `power_on` 并同步硬件，显式关 Wi-Fi 保持关闭；`WifiNet.cpp` `kPower(0/1)` 经弱符号 `sheng_wifi_awdl_radio_power()` 联动 `WifiAwdl.cpp`；`sheng_awdl_country_defaults()` 对齐 Apple 槽位（`0/2/10 = 5 GHz`、`8 = ch 6`）；更新 `Ath12kWifi` 子模块至 `caf0bfa`。查重记在 issue 文档里：查过，没有。
  - 宿主机验证（当回合）：`check-wifi-awdl-host` 1625 项（含双次休眠→唤醒自愈与显式关电源断言，`sleep-ack=0 ms`）、`check-ath12k-exports` 35/35、`check-log-formats` 119/119、`test-awdl-proto` 795、`test-p2p-awdl` 742、`test-mainline-runtime`（含 6 帧在途流控断言，`allocations=1767 frees=1767`）、`test-buffers`、`test-cfg80211-control` 全部 PASS。
  - 镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88an-awdl-wake-on.img`（`210,915,328` B，SHA-256 `cc12838c81ab15d426226034666f04c2a374b6c7f8a48e3a6e810cc455381591`）；payload `payload.cd88an-awdl-wake-on.img`（SHA-256 `8e678fa7cfcb51cc8ff8c49f8d81d9b00703c7ccde6ecf21eaddf7227bf7a3e3`）；内核 `kernel.macho`（SHA-256 `df767d32d8cd07999d8472ea67695f71d2a8628af5d91598ddb30104d70815a0`）。构建日志 `out/build-logs/cd88an-awdl-wake.log`，exit 0，0 警告 0 错误；内核含 `_sheng_wifi_awdl_radio_power`；UEFI 内核 `472370e2…` 不变，启动参数与 `scripts/baselines/awdl-on.args` 逐字一致，NativeMetal CDHash `ab6399…` 在 trustcache 内，`com.apple.kernel` 非代码 `__TEXT` 为 `1,935,974 B`（余量 **`9,626 B`**）；来源记录 `out/provenance/cd88an-awdl-wake-on.json`；系统 DMG 已卸载。
- **cd88an 上机结果（2026-12-06 16:08–16:47，用户当次同意；槽位 a、`slot-retry-count:a = 7`、`4160 mV`，`bootsessionuuid = 3EE24897…`；详见 issue 文档"cd88an 上机结果"一节）**：
  - **重大里程碑——真机访达隔空投送首次双向交互（`en0` 全程在线、`rxcfg=0` 无 monitor vdev）**：
    - 平板访达隔空投送弹出本机 MacBook Air，点击发送后本机 MacBook Air 实机收到请求并弹出 macOS 27 的「Use AirDrop Code」（`User accepted AirDrop notification`、`txQ=12 / txOk=11 / RxPkts=10 / txNoAck=0`），平板随后弹出 6 位验证码输入框；应用层 `sharingd` / TLS / AirDrop Code 链路本身无阻塞。
    - 配合临时 `rxcfg=0` 刷新完成双向 256 KB 随机二进制 TCP（共 512 KB）：连接 `732 ms`、Mac → 平板 `2.08 s`（`126 KB/s`）、双向 SHA-256 逐字节一致；Mac 内核 `Cached:<72:5F:11…>` 累计 **`txQ=2578, txOk=2449 (95.0%), txFail=5%, txNoAck=0, RxPkts=2196`**，`wifip2pd` 零解析报错。
  - **锁定根因七（解释了 10 分钟 `dv` 冻结、AirDrop Code 转圈卡在 `No PIN info found in TXT record`，以及过去所有 `p=0` 后收不到帧的现象）**：
    - WCN7850 在每次 ROC 扫频切换后会清掉 `HAL_RXDMA_BUF` 的 MO 过滤；`awdl_hw_set_rx_filter()` 缓存 `rx_filter_mode == mode`，一旦 `p=0` 或连续留在家信道（ch 44）使 `want_rx_mode` 停在 `1`，不再重发 `HTT_RX_RING_SELECTION_CFG`，`rxdma_err_dst_ring` 永久停止写入（`dv` 冻在 `660` 长达 10 分钟，而状态环 `ss` 涨到 `14,083`）。在 `cd88an` 实机上反复写 `rxcfg=0`（零 monitor vdev）1 秒内即解冻 `dv` 并拉回 4 个苹果对端（`p=4, is_master=0`，Mac 立即 `Posted peer presence`、`en0` 零卡顿 `md4 ri=404/0`）。
  - **连带定位两项优化（7b/7c）**：(7b) 关联 ch 44 的苹果设备当 Master 时 `adopted_idle` 四槽全填 ch 44，丢掉中国区主信道 149 和 ch 6（Mac 出现 `no overlap slots`）；(7c) 6 帧 1500 B 在 6 Mbps 空口约 `13 ms` > `6 ms` 槽尾保护，256 KB 返程仍产生 `+38` 次槽尾 `DISCARD`。
- **cd88ao：根治根因七（ROC 自动重下 HTT RX 过滤）+ 社交信道保底 + 3 帧/8 ms WMI TX 流控（2026-12-06 17:04 已上机，结果见下一条）**：
  - `Ath12kWifi @ 944ace2`：`nw_awdl_bridge.c` 在 `nw_awdl_bridge_drain_scan_events()` 每次 `ev_foreign` 时失效 `rt->rx_filter_mode = -1`（同步 drain 后当拍重下），确保每次 ROC 就绪自动重发 `HTT_RX_RING_SELECTION_CFG`；`nw_awdl_proto.c` 在采纳 Master 信道序列时于 `adopted_active` / `adopted_idle` 始终保底法规 5 GHz 主信道（如 `CN`/`US` 的 ch 149）与 ch 6；收紧 `NW_AWDL_TX_INFLIGHT_CAP` 至 `3` 帧、`nw_awdl_proto_peer_ready_on_chan()` 槽尾保护至 `8 ms`；零新增日志串。查重记在 issue 文档里：查过，没有。
  - `UniXNU-sheng @ ae5c87a`：更新 `Ath12kWifi` 子模块至 `944ace2`。
  - 宿主机验证（当回合）：8 套测试全量 PASS（`test-awdl-proto` 805 项 + cd88q 不变式、`test-p2p-awdl` 742 项、`test-mainline-runtime` 含 `p=0` ROC 过滤重下与 3 帧流控断言 `allocations=1788 frees=1788`、`test-buffers`、`test-cfg80211-control`、`check-wifi-awdl-host` 1625 项 `sleep-ack=0 ms`、`check-ath12k-exports` 35/35、`check-log-formats` 119/119）。
  - 镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88ao-awdl-rxfresh-on.img`（`210,915,328` B，SHA-256 `98294c4261a1f32be5f6539de4e1027bc6f696f744bd28aeeced19d9aef486da`）；payload `payload.cd88ao-awdl-rxfresh-on.img`（SHA-256 `cde4464122f325da14e124f016745009b792e2353f56e5c8768048fa17e78a40`）；内核 `kernel.macho`（SHA-256 `76cf14ba63bf3581c12639d3567bbff1b95d2c49b75da272cd40536c665de309`）。构建日志 `out/build-logs/cd88ao-awdl-rxfresh-on-{kernel,payload}-build.log`，0 警告 0 错误；UEFI 内核 `472370e2…` 不变，启动参数（891 B）与 `scripts/baselines/awdl-on.args` 逐字一致，NativeMetal CDHash `ab6399…` 在 trustcache 内，`com.apple.kernel` 非代码 `__TEXT` 为 `1,935,974 B`（余量 **`9,626 B`**，0 B 增量）；来源记录 `out/provenance/cd88ao-awdl-rxfresh-on.json`；系统 DMG 已卸载。
- **cd88ao 上机结果（2026-12-06 17:04–17:41，用户当次同意，`bootsessionuuid = ACA0F856…`；详见 issue 文档"cd88ao 上机结果"一节）**：
  - **根因七 100% 实机根治 + 重大里程碑——MacBook 访达首次发现平板并弹出 AirDrop 验证码框（`en0` 866.7 Mbps 全程在线、`rxcfg=0` 零 monitor vdev）**：
    - 连续运行 37 分钟，`md2 dv` 持续涨至 `2,181+`（全程零冻结），苹果动作帧 `a = 1,202+`，对端长期维持 `p = 3..4`，平板 `wifip2pd` 累计 `received=4615 dropped=0`，`en0` 零卡顿（`md4 ri=642/0`），`ub sf=4/0`（0 重复帧）；
    - 本机 MacBook 访达隔空投送首次稳定发现平板（`"MacBook Pro"`），双端 `wifip2pd` 均完成 `_airdrop._tcp.local` PTR+SRV+TXT `resolve ready`；在 MacBook 点击平板图标后成功弹出「AirDrop Code Required」。
  - **锁定根因八（CN 社交信道误把 AP 家信道 ch 44 当作 AWDL 社交信道，导致 Mac `no overlap slots` / 每 1 秒 `Posted Peer Absence` 抖动、平板看不到 MacBook、AirDrop 验证码推送发不到平板）**：
    - 在 `CN` 地区，Apple AWDL 社交信道只有 **ch 6 与 ch 149**（`(6/149/149)`），不含 ch 44；但当前 Wi-Fi AP 在 ch 44，附近当选 Master 的苹果设备在其 `infra(44)` 槽位里通告了 ch 44。
    - `nw_awdl_proto.c` 此前把 ch 44 判定为全局社交信道，导致：① 第 1 帧把 `preferred_5g_freq_mhz` 覆写为 `5220`（`ch 44`），第 2 帧起 `nw_awdl_proto_master_channel()` 返回 `44`（Mac 日志报 `CC:44`），令 ch 149 保底失效；② `idle_chanseq` 沿用 `{0, 4, 8, 12}` 仅在槽 12 放 `149`，与 Mac 的 `[44 0 149 ... 6 0 149 ...]` 在槽 `2/10` 零交汇；③ 因家信道即 ch 44（ROC 间隔 0 ms），**90% 的 ROC 浪费在 ch 44（`c=18/773/68`）**。
    - 后果：Mac 每帧报 `no overlap slots`、每 `1.000 s` 触发 `Posted Peer Absence` 清掉 `awdl0` QUIC 路径，且在槽 `2, 8, 10` 上 `txFailOther` 丢弃了全部 AirDrop Code 推送包。
    - 注：本次 37 分钟期间 `UURemote` 持有 `PreventUserIdleSystemSleep`，**T4（休眠唤醒自愈 + Wi-Fi 开关）尚未实测**，留待 `cd88ap` 一并验证。
- **cd88ap：根治根因八（国家感知 AWDL 社交信道过滤 + Apple 规范发现槽位 `0/2/8/10` 对齐）（已构建打包，Not run on hardware）**：
  - `Ath12kWifi @ 6a51d36`：`nw_awdl_proto.c` 新增 `country_primary_5g_channel()`（不受 `preferred_5g_freq_mhz` 污染）与 `is_country_social_channel()`（`CN` 仅 `6/149`、`EU/JP` 仅 `6/44`、`US/CA/XX` `6/44/149`）；`nw_awdl_proto_recompute_election()` 严格按国家社交信道过滤 Master `chanseq`（彻底丢弃 CN 下的 `infra(44)`），`idle_chanseq` 优先按 Apple 规范发现槽位 `{0, 2, 8, 10}` 构造并保底 `slot 8 = ch 6`（必要时替换非规范槽位）与 `slots 0/2/10 = 149`；`tests/awdl_proto_test.c` 新增多帧 `mix44`（`infra(44)` 混 `2/4/10/12=149` 无 ch 6）与 `all44` CN 回归测试（先红后绿）。查重记在 issue 文档里：查过，没有。
  - `UniXNU-sheng @ d384088`：更新 `Ath12kWifi` 子模块至 `6a51d36`。
  - 宿主机验证（当回合）：8 套测试全量 PASS（`test-awdl-proto` 882 项 + cd88q 不变式、`test-p2p-awdl` 742 项、`test-mainline-runtime` `allocations=1788 frees=1788`、`test-buffers`、`test-cfg80211-control`、`check-wifi-awdl-host` 1625 项 `sleep-ack=0 ms`、`check-ath12k-exports` 35/35、`check-log-formats` 119/119）。
  - 镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88ap-awdl-cnsocial-on.img`（`210,915,328` B，SHA-256 `a0fbf9363b93b9f2e9fd547dbfe2f3aed2160d52c0fa3e98a7a62ccaae5ba019`）；payload `payload.cd88ap-awdl-cnsocial-on.img`（SHA-256 `82c964758104b436ef4bbf843c109952751664add85e98fa4fd4804338a67d32`）；内核 `kernel.macho`（SHA-256 `b51b89572c8a735e69c2f63da3732b822ea3a42c28ac62c3f15221ec09c66e65`）。构建日志 `out/build-logs/cd88ap-awdl-cnsocial-on-{kernel,payload}-build.log`，0 警告 0 错误；UEFI 内核 `472370e2…` 不变，启动参数与 `scripts/baselines/awdl-on.args` 逐字一致，NativeMetal CDHash `ab6399…` 在 trustcache 内，`com.apple.kernel` 非代码 `__TEXT` 为 `1,935,990 B`（余量 **`9,610 B`**）；来源记录 `out/provenance/cd88ap-awdl-cnsocial-on.json`；系统 DMG 已卸载。
  - 上机要看（须用户当次同意 `fastboot boot`）：Mac 日志 `CC:149`（零 `CC:44`）、零 `no overlap slots`、零 1 秒 `Posted Peer Absence` 抖动、平板 `c44 == 0`（全部 ROC 落在 ch 149 与 ch 6）、`dv` 持续增长、`en0` 零卡顿；双向访达隔空投送互相可见并完整完成收发文件（AirDrop Code 弹窗拉起并验证通过 + 所有人模式，SHA-256 校验）；以及 T4（息屏休眠 ~20 s 唤醒自动恢复 + Wi-Fi 开关联动）。
- **cd88ap 上机结果（2026-12-06 17:59–18:25，用户当次同意；槽位 a、`slot-retry-count:a = 7`、4384 mV，启动会话 `CF82E82B…`）**：
  - **根因八 100% 实机根治**：`c=515/0/722`（**`c44 == 0`**，零浪费 ch 44 ROC）、Mac 内核报 **38 次 `CC:149`**（0 次 `CC:44`、0 次 `no overlap slots`）、`md2 dv` 持续涨至 `17,725+`（`a=2,964+`）、`en0` 全程零卡顿（`md4 ri=2266/0`）、平板 `wifip2pd` `dropped=0`、Mac `txQ=813, txOk=711 (87.5%), txNoAck=0, RxPkts=483`、平板 `ud=385/11/33/0`（~90% ACK）。
  - **锁定并实机二分坐实根因九（`WifiAwdl.cpp:255-263` `onAwdlRx()` 292–576 B 以太网帧 100% 静默丢包黑洞）**：
    - 实机三现象（输完 AirDrop 代码后一直转圈、Mac 访达看不到平板、平板等 ~20 s 才刷出 Mac）全部由同一根因引起：`onAwdlRx()` 调用 `mbuf_allocpacket(MBUF_DONTWAIT, len + kAlign, nullptr, &m)` 未传 `maxchunks=1`，XNU 对中等以太网帧（`~292–576 B`）返回两段小 mbuf 链（`mbuf_next(m) != nullptr`），随后第 259 行直接 `mbuf_freem(m)` 静默丢弃；发送侧 `awdlOutput()` 走 `mbuf_copydata()` 不受影响。
    - 实机跨 `awdl0` UDP/TCP 二分铁证：Mac → 平板 `<= 224 B`（帧 `<= 286 B`）**5/5 通过**、**`230–512 B`（帧 `292–574 B`）0/5（100% 黑洞）**、`>= 540 B`（帧 `>= 602 B`）**5/5 通过**；`20 × 391 B + 20 × 128 B` 分层对账显示 WCN7850 全部硬件 ACK 且 `Ath12kWifi` 全部解封装上送（`rxd_self +34`、`rx_data +34`），但 `awdl0 Ipkts` 仅涨 `+17`（全为 `128 B`、`391 B` 为 `0`）；TCP `64 B` `407 ms` 正常回显、`391 B` `0/391 B` 超时。
    - 协议栈对账：① 输码后平板 `rapportd` 271 ms 建连并发送 391 B SPAKE2+ ClientHello，Mac 68 ms 收到并重传 12 次 ServerHello（落黑洞）→ 平板 `rxbytes=0` 死等转圈；② Mac `rapportd` 连上平板 `_appsvcprepair._tcp` 完成 4 条 TLS 1.3 握手后，加密 protobuf RPC（~300–550 B）各重传 7–8 次被吞 → `sharingd` 报 `dropping endpoint - isAirDropable=false`；③ 平板 0.1 s 解析出 Mac `_appsvcprepair._tcp` 后同样卡死在 TLS 后 RPC，等 20.2 s 超时降级才刷出 Mac。
  - **同步定位次要卡点**：① `NW_AWDL_STA_ROC_MIN_GAP_MS = 128 ms` 大于 `slot 0→2` 与 `slot 8→10` 的 1 槽间隔（`65.5 ms`），导致非升级态下每超帧的 `slot 2` 与 `slot 10` 全被卡死（每秒仅上 1 次 ch 149，实测 `c149/c6` 仅 `1.4×`），诱发 Mac 7 min 内 8 次 `shouldRemovePeerFromNDP: No Action frames for(2533mSec)`；② 平板系统设置残留未启动的本地代理（`127.0.0.1:7897` + WPAD），致 `AirDropNW.IDS` 连续 `Connection refused`（建议测「仅限联系人」前在系统设置关闭）。
- **cd88aq：根治根因九（`awdl0` RX 单段 cluster 分配 + 链式 mbuf 兜底）+ 解锁 `slot 2/10` 发现节奏（已上机，结果见下一条）**：
  - `Ath12kWifi @ f86f525`：`nw_awdl_bridge.c` 将 `NW_AWDL_STA_ROC_MIN_GAP_MS` 从 `128 ms` 调优至 `56 ms`（`< 65.5 ms` 单槽间隔），解锁 CN/全局规范槽位 `0/2/8/10` 在有对端时全部触发（4 槽闲时序列仍保留 ~75% `en0` 主信道时间；0 对端闲时 `192 ms` 与高吞吐流媒体 `250 ms` 间隔不变）；`tests/mainline_runtime_test.c` 新增 CN 1 超帧 3× ch 149 + 1× ch 6 与 `< 56 ms` 门控回归测试（先红后绿）。
  - `UniXNU-sheng @ 2a9cc26`：`package/WifiAwdl.cpp` `onAwdlRx()` 显式传入 `unsigned int maxchunks = 1` 分配单段连续 cluster，并保留 `nullptr` 回退与逐段 `mbuf_next()` 安全拷贝循环（与 `WifiNet.cpp` 同构）；`scripts/check-wifi-awdl-host.py` 新增 `onAwdlRx` 静态回归守卫（先红后绿）；更新 `Ath12kWifi` 子模块至 `f86f525`。
  - 查重（2026-12-06）：`git log --all -S` 查 `onAwdlRx`、`mbuf_allocpacket`、`NW_AWDL_STA_ROC_MIN_GAP_MS`，`gh search prs` 查 `UniXNU` / `CrossDarwin` / `rponeawa` 的 `awdl`、`mbuf_allocpacket`，无重复（仅无关 PR `UniXNU#328`）。查过，没有。
  - 宿主机验证（当回合）：8 套测试全量 PASS（`test-awdl-proto` 882 项 + cd88q 不变式、`test-p2p-awdl` 742 项、`test-mainline-runtime` `allocations=1893 frees=1893`、`test-buffers` `live DMA: 0`、`test-cfg80211-control`、`check-wifi-awdl-host` 1625 项 `sleep-ack=0 ms` + 静态不变式、`check-ath12k-exports` 35/35、`check-log-formats` 119/119）。
  - 镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88aq-awdl-rxmbuf-on.img`（`210,915,328` B，SHA-256 `52740fa7bddd12c76682fba6a78cb6c3b9182249097828e4a96c9a7dfdac1a9c`）；payload `payload.cd88aq-awdl-rxmbuf-on.img`（SHA-256 `0ecfc45c27b2bac2dd76fea888216400ae80bb02ba418be38901467a33da3d0d`）；内核 `kernel.macho`（SHA-256 `929f313fb6956ef2df658717e88f3133f55ff12dd25e43015ac99f0734fe7f39`）。构建日志 `out/build-logs/cd88aq-awdl-rxmbuf-on-{kernel,payload}-build.log`，0 警告 0 错误；已核验 `WifiAwdl.o` 导入 `_mbuf_allocpacket/_mbuf_leadingspace/_mbuf_next/_mbuf_setlen` 且 `nw_awdl_bridge.o` 已重编；UEFI 内核 `472370e2…`（12 GiB `boot-bigwin-m60-12g-v2.img`）逐字节不变，启动参数（900 B）与 `scripts/baselines/awdl-on.args` 逐字一致，NativeMetal CDHash `ab6399…` 在 trustcache 内，`com.apple.kernel` 非代码 `__TEXT` 为 `1,935,990 B`（余量 **`9,610 B`**，0 B 增量）；来源记录 `out/provenance/cd88aq-awdl-rxmbuf-on.json`；系统 DMG 已卸载。
  - 上机要看（须用户当次同意 `fastboot boot`）：① 复跑 `64..1400 B` UDP 二分探针确认 `230–512 B` 从 `0/5` 变 **`5/5`**；② 双向访达隔空投送（<2 s 互见、隔空投送代码秒过不转圈、双向实传文件并校验 SHA-256、0 次 `shouldRemovePeerFromNDP`、`en0` 零卡顿）；③ T4（息屏休眠 ~20 s 唤醒自动恢复 + Wi-Fi 开关联动）。
- **cd88aq 上机结果（2026-12-06，用户当次同意，`bootsessionuuid = 01AA9CC5…`；详见 issue 文档"cd88aq 上机结果"一节）**：
  - **根因九（`292–576 B` 入站黑洞）与 `56 ms` 槽位节奏 100% 实机根治**：
    - MacBook → 平板 11 档 UDP 二分（`64..1400 B`）全量通过，**`bad = 0`**（`230–512 B` 黑洞彻底消除）；
    - `c = 883 / 0 / 2629`（`c44 == 0`，ch 149 / ch 6 比例精确 `2.98×`，`slot 0/2/8/10` 全部触发），MacBook `shouldRemovePeerFromNDP = 0`，发包成功率 **`95.7%`**（`txNoAck = 0`），`en0` 零卡顿；
    - 双向 `awdl0` TLS 1.3 + `PairVerify` M1–M4 全部跑通（平板 → Mac `2.72 s`、Mac → 平板 `1.047 s`），息屏唤醒后 `awdl0` 自动恢复 `active`。
  - **关闭代理后仍显示“未找到用户”的完整根因闭环（苹果 IDS 服务端拒注 + 同账号三路死锁 + 根因十）**：
    - **原因 A（非驱动缺陷 — 苹果服务端拒绝 UniXNU IDS 设备注册导致的同账号三路死锁）**：关闭平板本地代理（`127.0.0.1:7897`）后 `https://profile.ess.apple.com/.../authenticateDS` 可直连（HTTP `200`，拿到 `Auth Cert`），但苹果 IDS 服务器因缺少硬件 BAA 证明（`AuthKit BAA Headers? => NO`）拒绝设备注册（`genericError: 6001` / `registrationError: 33` / `ServerRegistrationUnsupported`、`[Reg Cert: 0x0]`），`sharingd` `SDAppleIDAgent` 报 `SFAppleIDErrorDomain Code=-6712 / responseCode=-22421`（无 Apple ID 证书）。在 macOS 27 下当平板与 Mac 登录**同一 Apple ID** 时形成三路死锁：① 传统 Bonjour `_airdrop._tcp` 虽已收到对端但被 `AirDropNW.Discovery.Bonjour` 主动丢弃（`Dropping legacy endpoint since the device supports PIN pair, so it should be discovered over Rapport`）；② `cd88aq` 修好 `292–576 B` 收包后，平板 `PairVerify` 反而能在 `2.72 s` 内通过 iCloud 钥匙串同步的 35 条 `SameAccountDevice` `RPIdentity` 认出 Mac 是同账号，从而主动抑制面向陌生人的 6 位 AirDrop Code（`DiscoveredPairable`）界面；③ 同账号 `RPNWDiscoverySession[com.apple.sharingd.AirDrop]` 与 BLE Type 16 `NearbyInfo` 强依赖 IDS 设备列表与自注册状态（`Registered: NO`、`devices: ()`、`IDSIDQueryControllerErrorDomain Code=-3000`），返回 0 端点且关闭 BLE Type 16 广播（Mac `CBDiscovery` 实测仅见 `0x09` / `0x16` / `0x05`，无 `0x10`）。此外平板 Wi-Fi 仍残留 `Auto Proxy Discovery`（WPAD `http://wpad/wpad.dat`）开启，建议在系统设置中一并关闭。
    - **原因 B（根因十，驱动侧缺陷 — `WifiAwdlCore.h:1065-1067` `0x02` `ServiceResponse` 白名单遗漏 macOS 27 Rapport 配对服务）**：实机 `wifip2pd` 日志证实平板持续发布 `_appsvcprepair._tcp.local`（TXT 103 B，约 265 B `0x02`）与 `_applicationservicepairing._tcp.local`（TXT 87 B，约 285 B `0x02`），但 `WifiAwdlCore.h` 此前仅放行 `airplay` / `raop` / `airdrop`，把两项 Rapport 配对服务过滤在 `0x02` 之外（仅剩 `0x06` SSTH 哈希），拖慢 Mac 侧在非同账号/陌生人路径下的即时解析（合并 `_airdrop._tcp` 与基础 MIF TLV 总长 ~985 B < 1500 B，单帧 MIF 可完整装下）。
- **cd88ar：根治根因十（`0x02` `ServiceResponse` 白名单放行 macOS 27 Rapport 配对服务 `_appsvcprepair` 与 `_applicationservicepairing`）（已上机，结果见下一条）**：
  - `UniXNU-sheng @ cdc323d`：`package/WifiAwdlCore.h` 新增 `sheng_awdl_svc_allowed()`，以 `__DATA_CONST` 常量表（`SHENG_AWDL_DC`）配合大小写无关 `sheng_awdl_contains_ci()` 匹配 `"airplay"`、`"raop"`、`"airdrop"`、`"appsvcprepair"`、`"applicationservicepairing"`（同时把 3 个旧字面量移出 `__TEXT,__cstring`，反而**节省 21 B `__TEXT`**）；`scripts/check-wifi-awdl-host.py` 更新 `d2` 测试并新增 `cd88ar` 回归用例（覆盖大小写混合 `_applicationServicePairing` 与小写 `_appsvcprepair` 完整 PTR+SRV+TXT 组、严格 `PTR,PTR,SRV,SRV,TXT,TXT` 顺序、`0xc00a` 压缩，并验证无关 `_other._tcp` 仍仅走 `0x06` SSTH、不进 `0x02`；TDD 先红后绿）。`Ath12kWifi` 保持 `f86f525` 不变。
  - 查重（2026-12-06）：`UniXNU-sheng` 与 `Ath12kWifi` `git log --all -S` 查 `appsvcprepair`、`applicationservicepairing`（仅有本仓库旧提交 `d25457d`）；`gh search prs` 查 `UniXNU`（`appsvcprepair`、`service_tlvs`）、`CrossDarwin`（`awdl`）、`rponeawa`（`awdl`），无重复。查过，没有。
  - 宿主机验证（当回合）：8 套测试全量 PASS（`check-wifi-awdl-host` 1657 项 `sleep-ack=0 ms` + 静态不变式、`test-awdl-proto` 882 项 + cd88q 不变式、`test-p2p-awdl` 742 项、`test-mainline-runtime` `allocations=1893 frees=1893`、`test-buffers` `live DMA: 0`、`test-cfg80211-control`、`check-ath12k-exports` 35/35、`check-log-formats` 119/119）。
  - 镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88ar-awdl-svc-on.img`（`210,915,328` B，SHA-256 `059163afead8b9edf7941f862e8831c808f2924954892b8ab490cc39760a0904`）；payload `payload.cd88ar-awdl-svc-on.img`（`209,715,200` B，SHA-256 `a8512244c3c12293c8f317a0115bd02a1175cb6732d3ebf66cbd01e9947151e0`）；内核 `kernel.macho`（`143,917,056` B，SHA-256 `08fa541d4631254922416f727a6fe7c24b9799501c8a1e5d446b8b99335c93b9`）。
- **cd88ar 上机结果（2026-12-06，用户当次同意，`bootsessionuuid = A9F3BA49…`；详见 issue 文档"cd88ar 上机结果"一节）**：
  - **根因十 100% 实机根治**：MacBook `dns-sd -i awdl0 -L` 直接经 `0x02` 解析出平板 `_applicationservicepairing._tcp` 与 `_appsvcprepair._tcp` 精确端口（`54140`/`54141`）及完整 TXT；息屏唤醒后 `awdl0` 自动恢复，非同 Apple ID 手机可见平板，**平板首次弹出真正的 macOS 27 AirDrop 6 位验证码通知**。
  - **锁定 4 处底层 `awdl0` 驱动缺陷（解释为何两次输码失败且再次请求无响应）**：
    1. **`ShengEthernet::outputPacket()` 将丢包返回 `kIOReturnOutputDropped (= 1 = Darwin EPERM)` 直接透传给 BSD `if_output`**：`ShengEthernet` 未覆写 `createOutputQueue()`，`IONetworkInterface::if_output` 直接返回 `outputPacket()` 给 socket；`awdl0` 队列满返回 `ENOBUFS (55)` 被抹成 `1 (EPERM)`，导致 `rapportd` 10 次 `sendmsg(fd, 1749 bytes) [1: Operation not permitted]` → TLS 握手中断与 6 次 `SSLV3_ALERT_BAD_RECORD_MAC`；
    2. **`NW_AWDL_TX_RING_SLOTS = 32` 在 16 并发配对连接下打满**：实机 `awdl0 Oerrs = 117 / 1004`；
    3. **`nw_awdl_proto.c` AW 时钟同步 1 槽位偏移（`k[-1]=731 > k[0]=430`）与重同步风暴（`rs=594/85`、`dr=-70610/-99920/+181824`）**：三因素叠加——非 `0x04` 辅助帧覆盖 `last_rx_ts_us`；同 Master 多节点每 ~3 s `master_counter + 1` 切 `sync_addr` 触发 `parent_changed` 绕过最小延迟滤波；`delay_us = phy_tx - target_tx` 允许高达 `100 ms` 且单帧负跳直接将 `aw_epoch_us` 拽早 70–100 ms（提前整整 1 个 64 TU 槽）；
    4. **活跃传输中途退阶 & STA 共存过敏感**：`nw_awdl_proto_note_tx_eth()` 未对持续 TCP 负载（TLS AppData / 动态端口 PAKE）和单播 UDP 负载（QUIC 短头）续期 `escalated`；`NW_STA_ACTIVITY_THRESHOLD = 25`（100 pps）把轻载背景流量/SSH 误判为 `high_throughput`。
- **cd88as（Step 1，用户确认“先 1 后 2”）：修复上述 4 处 `awdl0` 底层驱动缺陷（已构建打包，Not run on hardware）**：
  - `Ath12kWifi @ e701754`：
    - `nw_awdl_proto.{h,c}`：仅 TLV `0x04` 推进单调 `sync_rx_seq` 与 `last_sync_*` 时间戳；区分 `master_changed` 与 `sync_addr` 切换（同 Master 走最小延迟滤波）；`phy_tx - target_tx > 8192 us` 钳位为 `0` 并记录 `last_sync_delay_us`/`max_sync_delay_us`/`sync_delay_clamped`；`diff < -1 AW` 需连续 2 个新同步帧确认；`nw_awdl_proto_note_tx_eth()` 对非空 IPv6 TCP 负载和单播 IPv6 UDP 负载续期 `escalate_until_ms`（纯 0 负载 ACK 与非 mDNS 组播 UDP 不触发）；
    - `nw_awdl_bridge.c`：`NW_AWDL_TX_RING_SLOTS` `32 → 128`、`NW_AWDL_DATA_RING_SLOTS` `32 → 64`、RX 每步排空 `16 → 32`、`awdl: al` 新增 `dl=%u/%u/%u`；
    - `nw_mainline.c`：`NW_STA_ACTIVITY_THRESHOLD` `25 → 100`；
    - `tests/{awdl_proto_test.c,mainline_runtime_test.c}`：补全 5 项时钟/升级回归、40 vs 120 帧阈值回归与 64 帧突发入队回归（TDD 先红后绿）。
  - `UniXNU-sheng @ 6b07125`：`package/ShengEthernet.cpp` `outputPacket()` 直接返回 `WifiNet`/`WifiAwdl` 的 Darwin errno（未挂接返回 `ENOBUFS`），绝不返回 `kIOReturnOutputDropped (1 == EPERM)`；`package/tests/wifi_tx_host.cpp` 断言全路径透传 Darwin errno（TDD 先红后绿）；更新 `Ath12kWifi` 至 `e701754`。
  - 查重（2026-12-06）：`UniXNU/*`、`CrossDarwin/*`、`rponeawa/*` 检索 `awdl` 与 `rapportd`，无重复（仅无关 PR `UniXNU#328`）。查过，没有。
  - 宿主机验证（当回合，9 套全 PASS）：`wifi_tx_host`（`SHENG_WIFI_ETHERNET=1` & `0`，ASan/UBSan）、`test-awdl-proto.py`（**953 项** + freestanding 编译 + cd88q 不变式）、`test-mainline-runtime.py`（`interfaces=0 stops=13 allocations=1893 frees=1893` 零泄漏）、`test-p2p-awdl.py`（742 项）、`check-wifi-awdl-host.py`（1657 项 `sleep-ack=0 ms` + 静态不变式）、`check-wifi-rx.py`（`eth=1/0`）、`check-ath12k-exports.py`（35/35）、`check-log-formats.py`（119/119）。
  - 镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88as-awdl-txsync-on.img`（`210,915,328` B，SHA-256 `ad2be8508957d9e5766065cf4ca7b123104a7b630c3321e21d81cdacbb1202d6`）；payload `payload.cd88as-awdl-txsync-on.img`（`209,715,200` B，SHA-256 `e75d5d18c85d947549cd26d8ec9d1bacf3ed36f8e3ed2faee3d6618f20fbe8da`）；内核 `kernel.macho`（`143,982,592` B，SHA-256 `aa56bca470aa9eab09c4f42358090e94c24cb7eae98c155e07315dfbc81834ae`，已验证含 `dl=%u/%u/%u` 诊断串）。构建日志 `out/build-logs/cd88as-awdl-txsync-on-{kernel,payload}-build.log`，0 警告 0 错误；UEFI 内核 `472370e2…`（12 GiB `boot-bigwin-m60-12g-v2.img`）逐字节不变，启动参数与 `scripts/baselines/awdl-on.args` 逐字一致，NativeMetal CDHash `ab6399124fcfa57a8cebd5c60967ceee3f78eea0` 在 trustcache 内，`com.apple.kernel` 非代码 `__TEXT` 为 `1,935,437 B`（余量 **`10,163 B`**）；来源记录 `out/provenance/cd88as-awdl-txsync-on.json`；系统 DMG 已卸载。
- **cd88as（Step 1）上机实测结论（2026-12-06 晚间，用户当次同意，平板 live 排查）**：
  - **Step 1 实机收益**：`awdl0 Oerrs` / `sendmsg [1: Operation not permitted]` / `SSLV3_ALERT_BAD_RECORD_MAC` 均已清零，双向 `awdl0` 6 位码通道可建立 SPAKE2+ TLS 会话。
  - **现场定位出的 3 项剩余根因（全部已于 `cd88at` 修复或定案）**：
    1. **Bug 2 & 3（`awdl0` 40%–73% TCP 重传 / 15–124 s 停顿、`en0` 网关高延迟 & MCS 0 速率塌缩 `14.6–17.2 Mbps`）**：`ath12k_mac_op_remain_on_channel()`（`mac.c:13784`）在单 Wi-Fi worker 线程内同步 `wait_for_completion_timeout(&ar->scan.on_channel, 3 * HZ)`（均值 `43–60 ms`、尖峰 `114–179 ms`、超时冻结 `3,010 ms`），并在 `on_channel` 之后才排满整 `66 ms` 驻留，直接将每次 ROC 推迟 ~1 槽（`k[-1] > k[0]`、`our=0`）并卡死 `en0` 收发；同时 `cd88as` 把 `NW_STA_ACTIVITY_THRESHOLD` 调高至 `100`（400 pps）、让 `escalated` 把 `high_throughput` 间隔压到 `32 ms` 并由任意小包续期，导致 `3.87 ROCs/s`（67% 离信道）、`7.9%` `en0` TQM 刷新（`CMD_REMOVE_TX`），在 `-35 dBm` 信号下把 `en0` 压塌至 `MCS 0 / 20 MHz`；此外 `NW_AWDL_UC_HOLD_MAX_MS = 320 ms` 短于 Apple 闲时间隙（`393/524 ms`）诱发 76% 单播 NOACK，XNU 100 ms AWDL RTO 往 128 槽环形队列塞入 4–6 份重复段，`parse_peer_tlvs()` 在仅含 `0x04` 帧时未刷新 `peer->chanseq`，跨树从节点注入 `289.2 s` 时钟异常值。
    2. **Bug 1（平板 → iPhone 输 6 位码后卡转圈，`C24` & `C31` 均停在 `rxbytes=596, txbytes=750`）**：排除了 PAKE 竞态与 `>1400 B` 硬丢包（`C30` 在 `73 ms` 内完整收到 `>2.5 KB` ServerHello+Cert）；本地 `securityd`/`secd`/`RPIdentityDaemon` 零报错，两端已完成 SPAKE2+ TLS（`pake(0x7d96)`）且 iPhone 已 TCP-ACK `pairAndReceiveTemporaryIdentities(pairingData:)`（`Send-Q=0`），但在 `sharingd` ~10 s resolve 窗口内未收到回包（主因高度怀疑为 Bug 2 `awdl0` 停顿超 10 s 窗口或 `pairingData` 缺自机 IDS Correlation ID）。本轮不做盲猜 hook，待 `cd88at` 上板叠加非阻塞 ROC 与 Step 2 A2-1 后直接对**本机 MacBook** 测平板 → MacBook 6 位码（可直接读取 MacBook `rapportd` 明文日志闭环定性）。
- **cd88at-awdl-a21-r16-on（Step 2 路径 A2-1 同账号 AirDrop 发现 + Wi-Fi/AWDL 稳定性根治 + 远端 R16/caihong CPU/GPU/NativeMetal 全栈优化）（2026-12-07 01:13 离线全量审计 PASS，Not run on hardware）**：
  - **上游与 `caihong` / `xigua` 查重记录（2026-12-07）**：完整拉取并审计全部 9 个本地子仓、`UniXNU/*`（`UniXNU`、`UniXNU-sheng`、`NativeMetal` PRs `#65`–`#69`、`Adreno740` PR `#35`/`#36`、`GopFramebuffer` PR `#14`、`ArmCpu` PR `#8`、`ShengUfs` PR `#14`、`LLM-Docs`）、`breezeczz/UniXNU-caihong`（`4cf3230..53670d21`）、`breezeczz/unixnu-xigua`（SM8550+A740）、`breezeczz/NativeMetal`、`RXieT/Adreno740` 及 `CrossDarwin/*` / `rponeawa/*`；确认 Step 2 `rapportd` A2-1 与 `ath12k` 非阻塞 AWDL ROC / STA 共存均无上游现成实现（查过，没有），CPU/GPU/显示/UFS/NativeMetal 优化全部按 SM8550 红线选择性合入并注明出处。
  - **1. Step 2 路径 A2-1 — `/usr/libexec/rapportd` 同账号 AirDrop 6 位码发现兼容层（`docs/superpowers/plans/2026-12-06-airdrop-a2-1-rapport-compat.md` @ `8624dc6`、`UniXNU @ f2a9de9`）**：
    - 保持主 iCloud 登录与 AirPlay / CompanionLink（`CLinkCnx-*`）100% 不受影响：仅在 IDS 未注册且 `RPPairing*` / `sessionType in {3,4}` 路径生效，对 `SameAccountDevice (2)` 返回 `-6727` 触发标准 6 位 AirDrop Code，严格分离 `Self (1)` 与 `TemporarySelf (14)`，本地 Ed25519 密钥落盘 `~/Library/Caches/org.unixnu.airdrop-compat/ed25519-key.bin`（`0600`），偏好开关改走沙盒可写的 `com.apple.rapport` / `UnixnuAirdropCompatDisabled`（默认开，`airdrop-compat=0` 启动参数可一键关闭），`+load` 零同步 XPC，`arm64e` `-Wl,-no_inits` `--pagesize 4096`（`CDHash=d1dd7bfd778c929cf7dd39e3f1ebdf1dc6f2e2b9`），`macos-music-bridge-inject.patch` 全部字符串置入 `__DATA_CONST,__const`（`__TEXT` 非代码 0 B 增量）。
  - **2. Wi-Fi 稳定性与 AWDL 网络链路根治（`Ath12kWifi @ 4c9e7c4`，`UniXNU-sheng @ b586985`）**：
    - `tools/patches/ath12k-awdl-roc-nonblocking.patch`：将 AWDL `P2P_DEVICE` ROC 改为非阻塞（等 `WMI_SCAN_EVENT_STARTED` ~1 ms 即返回 `0`，彻底消除 43–179 ms 常规阻塞与 `3,010 ms` worker 冻结），收敛扫描等待至 `150 ms`，将 `fw_dwell`/`max_scan_time` 严格截断至当前 64 TU 槽剩余时间，普通 STA 扫描路径 100% 不变；
    - `nw_awdl_bridge.c` + `nw_p2p_awdl.{h,c}`：`rdev_remain_on_channel()` 前即打 `hw_roc_start_ms`（修 `roc=0/0`），按剩余槽宽截断驻留（`<16 ms` 或 `slot_freq->0` 立即取消），在有效 `FOREIGN_CHAN` 保留根因七 HTT mode 2 重设，`NW_AWDL_UC_HOLD_MAX_MS` 从 `320 -> 700 ms` 并以过期丢弃替代盲目离信道硬发，对环形队列内未发出的相同单播 IPv6 TCP 重传段原地去重；
    - `nw_mainline.c` + `nw_awdl_proto.c`：`NW_STA_ACTIVITY_THRESHOLD` 从 `100 -> 16` + 新增交互阈值 `NW_STA_INTERACTIVE_THRESHOLD = 2`（`coex.sta_active`），反转 `awdl_offchan_roc_gap_ms()` 优先级禁止 `escalated` 把 `high_throughput` 压回 `32 ms`（空闲 `250 ms` / 活跃传输 `96 ms`），空闲 ch 6 限频（`<= 1/2000 ms`、`<= 36 ms`）同时 100% 保留 CN/全局 ch 149 槽 `2/10`，收紧 `escalated`（`1200 ms` + 大包/突发门控 + `nw_awdl_proto_note_rx_eth()` 忽略保活小包），修复 `parse_peer_tlvs()` 逐帧 `got_chanseq_tlv`，拒绝同 Master `|diff| > 500 ms` 时钟异常值；
    - `tools/patches/ath12k-dp-peer-id-zero.patch`（源自 `breezeczz/UniXNU-caihong` B7）：修复 `dp_peer.c` `peer_id == 0` 边界判断；刻意跳过 `ath12k-fast-scan-no-11d.patch` 以保留 `WMI_11D_NEW_COUNTRY_EVENTID` 国家码同步。
  - **3. 远端上游 & `caihong`/`xigua`/`RXieT` CPU/GPU/NativeMetal 全栈优化**：
    - `NativeMetal @ 8760fe9`（`local/integration-20261202-2077`，备份 `backup/pre-r16-20261206 @ 79eea6e`）：rebase 至 `upstream/main @ f884d7e`（PRs `#65`–`#68` R1–R16 A740 性能 + OpenGL-over-Metal + `v25`），叠加全部 4 项本地 AirPlay/IOSurface 修复 + 选择性合入 PR `#69`（`078fad7` 4-worker 并行沙盒 `MTLCompiler` 池、`728595e`、`f0899a29` `sincos*/sinpi/cospi/tanpi/modf`、`PtrKind::Selected`/64M/`PassCache`）并修复上游 `desc` 编译错（`a246199`）与 R5 LRU/AirPlay RO-vs-RW 交互（`8760fe9`）；严守 SM8550 红线（`NM_AIR_CACHE_FORMAT_VERSION == 5` / `v25`、零 HW-VSC、零 `sPreferSysmem1xA740` 默认开启）；
    - `Adreno740 @ c9fe02c`（PR `#36` 批量物理页缓存 + `IOAccelSurface` GL broker + PR `#35` `dropViews` 泄漏修复 + `RXieT @ 52fd3806` `-4 KiB __DATA` + `breezeczz/unixnu-xigua @ 0304bbc0` `NativeAdrenoPreempt::rearm()`；严守零改动 `AdrenoHfi.c`）；
    - `GopFramebuffer @ 530edd8`（PR `#14` 120 Hz 2 帧防锁死、64 帧估计器、`native_legacy_relbufinfo_notify_dispatch`；保留 AirPlay 缩放 swap + `legacy-hw-color=1` + `sheng_gpu_note_display_wait`）；
    - `ArmCpu @ d5d84eb`（PR `#8` 串行启动 SPI IPI + timer PPI 优先级 `0x60`；保留 P 核 SPI 路由）；
    - `ShengUfs @ 8ea72df`（PR `#14` `96 MiB` Wi-Fi SMMU DMA 池 + multi-UPL 连续性；保留 RPMB）；
    - `UniXNU-sheng @ b586985`（备份 `6b07125`：`-fmacro-prefix-map` 释放 `__PRELINK_TEXT`、Pair A `native_legacy_relbufinfo_notify_dispatch` 绑定 `0xfffffe000ac2e780`、TouchProbe GPIO 25 IRQ 风暴修复、`IOGLBundleName=AppleMetalOpenGLRenderer`、`ShengUfs -> 8ea72df`、`Ath12kWifi -> 4c9e7c4`、去重 `sheng-pmap-remove-batch.patch`、裁剪 `sheng-cpu-sched-ccidx.patch` 保留 3 级 `sheng_pick_p_cpu()`、`CpuFreqProbe.cpp` per-VCD BCM bit 30 与单调 90–95 °C 温控同时严守 SM8550 `ACV = BIT(3) = 8`；保留 12 GiB `board.toml` 与全部 9 份本地策略文件）；
    - `UniXNU @ e9f787cf`（备份 `f2a9de9`：`feeds.py` 防污染主 `.git/modules`、fail-closed `scripts/rust-pac-rewrite.py`、`host-vm-stats-count-ratelimit.patch`、合并 `window-outside-memory-adoption.patch` 同时保留 `memory-outside-report=`、全部 11 项 R16 arm64e CPU/cache/memorystatus/thread-group/pageout/lazy-COW/clean-warn/idle-compressor XNU 补丁、`macos-apfs-boot-shim.patch` 防重装、子模块同步至 `Adreno740 @ c9fe02c` / `GopFramebuffer @ 530edd8` / `ArmCpu @ d5d84eb`；`DarwinBoot @ 2f804f7` 不变）；
    - `LLM-Docs @ 3eed95f`（无本地提交快进同步）。
  - **宿主机验证（全部经独立 `verifier` 复跑 PASS，Not run on hardware）**：
    - `NativeMetal`：`verify_schemas.py`、Rust `107/107`（`-D warnings` 0 警告）、`pm4_a740_test`、`compiler_shim_test`、真 Mesa `test_air_v6_unit`（`failures=0`）、`run_objc_tests.py`（mock + 真 Mesa）及 4 路并发 MSL 冒烟测试（`workers=4, peak=4, contended=0`）；
    - `Adreno740` 26/26 + arm64 交叉编译、`GopFramebuffer` 9/9、`ArmCpu` 2/2（1038 项）、`ShengUfs` 全套、`Ath12kWifi` 14 套（`awdl_proto_test` 1000 项、`test-p2p-awdl` 744、`test-mainline-runtime` `allocations=2131 frees=2131` 零泄漏、`STRICT_WERROR_OK`）、`UniXNU-sheng` 6/6（`check-ath12k-exports` 35/35、`check-log-formats` 119/119、`check-wifi-awdl-host` 1657、`check-wifi-rx` `eth=1/0`、`check-wifi-dma` `96 MiB`、`wifi_tx_host` ASan/UBSan）；
    - `UniXNU`：全量 4 层 **178 项** XNU 补丁联合 dry-run（`git apply --fuzz=0`）PASS、`test-rust-pac-rewrite.py` PASS、`tests/build` + `tests/macos`（含 `test_airdrop_compat.py`、`test_ids_compat.py`、`test_macos27_system_integration.py` ASan/UBSan `-Werror`）**36/36 OK**。
  - **构建产物与独立离线全量审计（ALL PASS，Not run on hardware）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88at-awdl-a21-r16-on.img`（`210,915,328` B，SHA-256 **`2c9043518df4e7447b7a9082b878825324a62d5a5a0601a7a293783767bd2115`**）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88at-awdl-a21-r16-on.img`（`209,715,200` B，SHA-256 **`c19f67da767a90a9bfb0489a2243a30c996f813895227891e1de32fb1513fcbc`**；基线存档 `payload.cd88at-awdl-a21-r16-base.img` SHA-256 `adb1b625…`）
    - 内核：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/kernel/kernel.macho`（`143,982,592` B，SHA-256 **`c6bd88b3bdc5a469c95aff159c5254fa4bb31cf591ebb8a6ee24c581d231843e`**）；`com.apple.kernel` 非代码 `__TEXT = 1,929,821 B`（`0x1d725d`，余量 **`15,779 B`**，反超 `cd88as` **`+5.6 KiB`**）；构建日志 `UniXNU/out/build-logs/cd88at-awdl-a21-r16-on-{kernel,payload}-build.log` 均 **0 警告 0 错误**；含 Mode B 原厂 Dolby DAP 音频（`_native_stock_audio` + `_stock_firmware`）。
    - 溯源：`UniXNU/out/provenance/cd88at-awdl-a21-r16-on.json`（SHA-256 `4123e662…`）。
    - 独立离线审计（`verifier` 直接解包 `boot-v4-payload.bigwin-cd88at-awdl-a21-r16-on.img` 与 FAT32 载荷核验）：12 GiB UEFI 内核 `472370e2…` 逐字节一致、`signature_size=0`、`unixnu.toml` `theme="oc-like"` 且 `args`（`891 / 1000 B`）与 `scripts/baselines/awdl-on.args` 逐字一致；packed `kernel.macho` 含全部 4 条主线关键符号/串（`airdrop-compat`、`_nw_awdl_proto_slot_remaining_ms`、`_nw_awdl_proto_note_rx_eth`、`_nw_roc_clamp_dwell`、`_ath12k_dp_peer_find_by_peerid`、`_native_legacy_relbufinfo_notify_dispatch`、`_ml_memory_probe_insn`、`_arm64_icache_pipt_state`、`_vm_idle_compress_runs`、`_ZN19NativeAdrenoPreempt5rearmEj`、15 项 `IOAccelSurface`、`AppleMetalOpenGLRenderer`）；`NGPUADD2`（`410` 项，`17,486,648` B）全部 **21/21 Mach-O CDHash 全量命中 `kernel.macho.trustcache`（`missing=0`）**，含 `NativeAdrenoMetal`（`driver_rev=8760fe9…`、`CDHash=37ad140db03f85c312793eff7076b334edadf732`、fail-closed PAC `593 blr / 55 br / 50 jt`、`m2v=false`、`turnip=false`、`objc_sync/msgsend/cxx_objc_pers=0`）、`lib/libunixnu_airdrop_compat.dylib`（`arm64e`、`mod_init=False`、`pagesize=4096`、`CDHash=d1dd7bfd778c929cf7dd39e3f1ebdf1dc6f2e2b9`）、`lib/libunixnu_ids_compat.dylib`（`fca88e52…`）、`bin/unixnu-corefp-helper`（纯 `arm64` + JIT entitlements、`06698165…`）及 AirPlay/CoreMedia plist（`0644`），**0** 意外非固件 ELF；OS DMG `/private/tmp/unixnu-os-26C5035r` 已干净卸载；全部 12 仓库零 AI 署名、9 份本地策略文件与 12 GiB `board.toml` 完好无损。
  - **上机验收清单（须先获用户当次同意后 `fastboot boot UniXNU/out/flash/boot-v4-payload.bigwin-cd88at-awdl-a21-r16-on.img`）**：
    1. **Wi-Fi 稳定性与网关延迟**：在 `awdl=1` 下 `ping -c 30 <gateway>` 确认低延迟/零丢包、`en0` 保持高速率（无 MCS 0 塌缩、无 `3,010 ms` worker 冻结）、`awdl: al` `roc` 计数非零且 `k[0] >> k[-1]`、`dr_max` 无秒级异常值；
    2. **同 Apple ID & 非同 Apple ID 双向 AirDrop（Step 2 A2-1）**：确认主 iCloud 保持登录、`rapportd` 加载 `libunixnu_airdrop_compat.dylib`；验证**同 Apple ID**（平板 ↔ 本机 MacBook）与**非同 Apple ID**（平板 ↔ iPhone）双向访达互相发现、6 位 AirDrop Code 瞬时弹出不转圈并完成真实文件传输（SHA-256 逐字节校验）；如平板 → MacBook 仍在 `pairAndReceiveTemporaryIdentities` 处停顿，直接采集本机 MacBook `rapportd` 明文统一日志即可一锤定音；
    3. **AirPlay & CPU/GPU 性能与休眠回归**：验证主动/被动 AirPlay 与 CompanionLink 无回归（`CLinkCnx-*` 未受 `airdrop-compat` 影响）、桌面 120 Hz 流畅度与 GPU/OpenGL 渲染（R16 + `NativeMetal @ 8760fe9`）、以及 T4 息屏休眠 ~20 s 唤醒自动恢复；
    4. **后续 PR 同步提示**：GPU 相关提交（`NativeMetal` / `Adreno740` / `GopFramebuffer`）将来征得用户同意向上游提 PR 时，须按项目规范同步向 `UniXNU/LLM-Docs` 提文档 PR。
- **cd88at-awdl-a21-r16-on 上机实测结论（2026-12-07 08:52–09:16，用户当次同意，槽位 `a`、`slot-retry-count:a = 7`、`4383 mV`，启动会话 `F58CF907…`）**：
  - **首次打通同 Apple ID 双向隔空投送真机文件传输 + Wi-Fi 链路大幅修复 PASS**：
    - **Wi-Fi / AWDL 稳定性 PASS**：`en0` TQM 刷新由 `cd88as` 的 `7.9%` 降至 **`0.0045%`（`1 / 22,112`）**，无线速率恢复至 **`172.0–286.7 Mbps`（2.4 GHz 20 MHz HE MCS 7–11 / NSS 2 满速，彻底消除 MCS 0 塌缩）**；同网络下网关 ping（`min 13.1 / avg 33.6–46.6 ms`，0% 丢包）与本机 Apple Silicon MacBook Air（`min 8.0 / avg 40.2 / max 163.1 ms`）持平；`awdl0` 非阻塞 ROC 正对齐 `k[0]/k[-1] = 416/150`（`2.8×`）、单播 L2 ACK `89%–91%`（`ud=91/9/2/0`）、`dr_max` 降至 `0.47 s`、`WindowServer` 仅 `1.7% CPU`、`CLinkCnx-*`（CompanionLink / AirPlay）双向配对验证全通零干扰。
    - **同 Apple ID 双向 AirDrop 实测 PASS**：MacBook Air 首次发现平板 → 输 6 位 AirDrop Code 成功 → 首份文件经 `awdl0` HTTP/3 在 **`0.23 s`** 内传输并保存（`SDAirDropFileZipper: files saved`）；随后**平板 → MacBook Air 无需输入验证码直接 drop 文件一次成功**（`AirdropCompat` 精准跳过 `SameAccountDevice` 并放行已存 `AdHocPairedDevice`）。
  - **现场定位唯一剩余缺陷（MacBook → 平板第 2 次发送卡 “Waiting...”，已于 `cd88au` 修复）**：
    - 双端日志证实 `RPPairing` 在启动建服务与 `PairVerify` 时均通过 `RPClient` 环回 XPC（`getIdentitiesWithFlags:completion:`）取 `Self (type 1)` 公私钥，而 `CLinkD`（AirPlay / CompanionLink）直接进程内读 `RPIdentityDaemon` 不经 `RPClient`；`cd88at` 的 `AirdropCompat` 只替换了 `PairVerifyServer` M2 签名，未把本地 `ed25519-key.bin` 公钥同步注入 `RPClient`，导致首次 6 位码时发给 MacBook 的仍是旧 iCloud `Self` 公钥，第二次 MacBook 用该 `AdHocPairedDevice` 公钥验 M2 失败报 `-6727 kNotFoundErr`。
- **cd88au-awdl-a21-r16-on（修复 `AirdropCompat` `RPClient` 公钥一致性与 `PairVerifyClient` M3 对称签名，复用 `cd88at` 内核与 `NativeMetal @ 8760fe9`）（2026-12-07 09:27 离线全量审计 PASS，Not run on hardware）**：
  - `UniXNU @ f4a3f61f`（更新 `scripts/airdrop-compat/AirdropCompat.mm` 与 `tests/macos/test_airdrop_compat.py`；同步更新 [`docs/superpowers/plans/2026-12-06-airdrop-a2-1-rapport-compat.md`](docs/superpowers/plans/2026-12-06-airdrop-a2-1-rapport-compat.md)）：
    - 新增 `-[RPClient getIdentitiesWithFlags:completion:]` 与 `-[RPClient getIdentitiesWithCompletion:]` swizzle（带 `ScopedRpClientGetDepth` 防重入）：仅在 `isAirdropCompatActive()` 时，对新解码的 XPC 副本中 `type == 1 (Self)` 替换 `edPKData`（并仅在原 `edSKData` 非空时替换 `edSKData`，绝不向纯公钥查询泄漏私钥），被动登记 `TemporarySelf (14)` 公钥且保持其原样不变；
    - 将 `CUPairingSession` `signDataHandler` 对称扩展至 `PairVerifyServer (4)` 与 `PairVerifyClient (3)`，保证预配对 M2、6 位码返回的 `temporary self identities` 与配对后双向复连 M2/M3 100% 共用同一把持久化 `ed25519-key.bin`，同时 `CLinkCnx-*` / AirPlay / `RPIdentityDaemon` 零改动；并将 5 条首触发里程碑日志升级至默认 `os_log` 级别以便实机取证。
  - **宿主机验证（当回合 PASS，Not run on hardware）**：`tests/macos/test_airdrop_compat.py`（新增 `RPClient` 改写、纯公钥不漏 SK、双轮配对前 `-6727` → 6 位码交换 → 配对后双向复连 M2/M3 均通过、IDS 恢复退让回归）+ `test_ids_compat.py` + `test_macos27_system_integration.py` **18/18 OK**（ASan/UBSan `-Werror`）。
  - **构建产物与离线全量审计（ALL PASS，Not run on hardware）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88au-awdl-a21-r16-on.img`（`210,915,328` B，SHA-256 **`6140c92dbf0eef8fcd6b0eb18cc319bcea40d93b66c4817f16d176a340284cd1`**）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88au-awdl-a21-r16-on.img`（`209,715,200` B，SHA-256 **`3406ec02fff24448414bbf4670e4af2dc5b266fd3d41656634a73a6d75167f86`**）；溯源 `UniXNU/out/provenance/cd88au-awdl-a21-r16-on.json`（SHA-256 `43dd77cc…`）；复用已验证 `cd88at` 内核 `c6bd88b3…`（`__TEXT` 余量 `15,779 B`）与 12 GiB M6.0 UEFI 内核 `472370e2…`（`signature 0`）。
    - 解包离线审计：`unixnu.toml` `theme="oc-like"` 且 `args`（`891 B`）与 `scripts/baselines/awdl-on.args` 逐字一致；`NGPUADD2`（`410` 项，`17,489,448 B`）全部 **21/21 Mach-O `codesign --verify --strict` 与 `kernel.macho.trustcache` 全命中（`missing=0`）**，含新版 `lib/libunixnu_airdrop_compat.dylib`（`142,656 B`、`arm64e`、`mod_init=False`、`pagesize=4096`、`CDHash=7b2f87cae66b0d436ef3a5b64ba7b3a199717e0a`，已核实含 `getIdentitiesWithFlags:completion:`）、`NativeAdrenoMetal`（`37ad140d…`）、`libunixnu_ids_compat.dylib`（`fca88e52…`）、`unixnu-corefp-helper`（`06698165…`）、`7` 份固件 ELF（**0** 意外 ELF）与 AirPlay/CoreMedia plist（`0o644`）；OS DMG `/private/tmp/unixnu-os-26C5035r` 已干净卸载。
- **cd88au-awdl-a21-r16-on 上机实测结论（2026-12-07 09:37，用户当次同意；同 Apple ID 双向 AirDrop 100% PASS，同时锁定 AirPlay / `en0` 限速与 6× 重包根因）**：
  - **同 Apple ID 双向 AirDrop 复连 100% PASS**：MacBook → 平板第 1 次输入 6 位码成功，第 2 次 **免码直接传输成功**（`-6727` / “Waiting...” 彻底根治）；平板 → MacBook **免码直传成功**；AirPlay `Account owner pair verify` 与 `QcomIris` 1080p H.264 硬解（前 97 帧 `3.5–16.8 ms/帧`）正常。
  - **现场定位 MacBook → 平板 AirPlay 断流/消失根因（已于 `cd88av` 修复）**：
    1. **4 条硬件 REO 环永久冻结 + `en0` 被限死在 `5.20 Mbps`**：`nw_awdl_bridge.c` 在离信道 ROC 结束后只把 `want_rx_mode` 从 `2` 降到 `1`、**从未恢复回 `0`（`rxmon_disable = true` + 原厂 4 环 REO）**；在 `mode 1` 下，WCN7850 把 100% 的 `en0` STA 收包绕过 REO 塞入 `rxdma_err_dst_ring`（`wifi: rx reo` 10 分钟增量为 `+0`，`awdl: md4 ri` 在 1 MB TCP 测速期间增长 `+1,108`），而 `HAL_RXDMA_MONITOR_STATUS` 未订阅 `FP_DATA`，导致 `dp_mon.c` 等 `PPDU_DONE` 并在 `msdu_ppdu_id != status ppdu_id` 时拒绝出队直至触发 16-PPDU `MON_DEST_RING_STUCK_MAX_CNT`（`ho=16,767`、`br=16,742`、`sk=25`、worker `max-step-us=135,123`）。实测 155–206 Mbps MCS 6–8 2×2 链路下 `en0` SSH TCP 仅 **`5.20 Mbps`**，AirPlay 1080p 停摆 40+ s（51 s 仅收 541 KB，`BrokenBackhaulMonitor` 网关丢包 66.7%，Mac 侧 `sink overflow` 丢 30–60 fps），关闭投屏后 MacBook Bonjour 重验 `:7000` 超时并将平板从 AirPlay 列表移除。
    2. **6× 重复包风暴（绕过 REO 且 802.3 快路径/标志双重跳过 802.11 去重）**：`ath12k_wifi7_dp_rx_awdl_reinject()` 复用 `ath12k_wifi7_dp_rx_process_msdu()`，既无条件置 `RX_FLAG_DUP_VALIDATED`，且 Ethernet II 解封装（`dc=2`）走 `mac80211` `__ieee80211_rx_handle_8023()` 根本不进 `ieee80211_rx_h_check_dup()`。实机单次 `ping` 出现 **`+6 DUP!`**，AirPlay 1 ms 内连收 6 份相同 TCP SYN、2 ms 收 5 份 SYN-ACK，`:7000` 重传 `17/39`（RTT `1069 ms`）。
    3. **持续流媒体期间离信道跳频偏密**：`NW_AWDL_STA_STREAM_ROC_GAP_MS = 250 ms` 在 AirPlay 持续推流时仍每 ~250 ms 离信道切一次；另记 MacBook 外接双屏下弹窗 “Choose Display” 不可点属 macOS 自身 `WindowServer`/`ControlCenterHelper`（`_CGXPackagesSetWindowConstraints: Invalid window`）问题，选 “Extended Display” 可直接绕过。
- **cd88av-awdl-reo-fix-on（`Ath12kWifi` 3 项防线根治 `en0` REO 冻结 / 6× 重包 / AirPlay 流媒体共存）（2026-12-07 12:27 离线全量审计 PASS，Not run on hardware）**：
  - **查重记录（2026-12-07）**：`git fetch --all` + `git log --all -S` + `gh search prs` 查过 `UniXNU/*`、`CrossDarwin/*`、`rponeawa/*`——**查过，没有**（仅本地提交 `8bddd49` 存在）。
  - **`Ath12kWifi @ 39ef4e0` + `UniXNU-sheng @ c38992c`**：
    1. **ROC 间隙立即恢复模式 0（原厂 4 环 REO）**：`src/nw_awdl_bridge.c` 在 `en0` 已关联且 `!roc_ready`（且非 `awdl_only`/`monvdev_cont`）时将 `want_rx_mode` 恢复为 `0`（`rxmon_disable = true` + 原厂 `ath12k_dp_rxdma_ring_sel_config_wcn7850`），并在 `awdl_hw_on_roc_ended()`（含正常过期、孤立槽结束取消与 STA 抢占）同步立切 `mode 0`。
    2. **纵深防线独立补丁 `tools/patches/ath12k-awdl-reinject-dedup-and-mon-drain.patch`（`--fuzz=0`）**：
       - `wifi7/dp_rx.c`：`ath12k_wifi7_dp_rx_awdl_reinject()` 交付前清掉 `RX_FLAG_DUP_VALIDATED`，恢复 `mac80211` 对非 802.3 帧的去重；
       - `wifi7/dp_mon.c`：在 `ath12k_wifi7_dp_mon_rx_deliver()` 重注入循环前新增按 MPDU 的 64 槽 / `250 ms` `(peer_id, tid, seq_ctrl)` 单播去重（覆盖绕过 `ieee80211_rx_h_check_dup()` 的 802.3 快路径同时保持多 MSDU A-MSDU 完整）；在 `!ar->monitor_started`（AWDL 模式）下跳过 `ath12k_dp_mon_comp_ppduid()` 16-PPDU 阻塞并采纳 `msdu_ppdu_id`、按 NAPI `quota` 限流出队，并在状态环 `num_buffs_reaped == 0`（或无 `PPDU_DONE`）时清空 `ppdu_info->freq`/`rssi_comb` 直接排空 `rxdma_err_dst_ring` 并向 NAPI 返回实际处理量。
    3. **流媒体共存放宽至 >93% 家信道占空比**：将 `NW_AWDL_STA_STREAM_ROC_GAP_MS` 从 `250 ms` 放宽至 `640 ms`（保持活跃 AWDL 传输的 `NW_AWDL_STA_STREAM_XFER_GAP_MS = 96 ms` 不变）。
  - **宿主机验证（当回合 PASS，Not run on hardware）**：TDD 先红后绿；`test-awdl-proto.py`（`prepare.sh` 全补丁 `--fuzz=0` + 7 份 patched ath12k 语法检查 + 1,000 项 ASan/UBSan + freestanding 编译 + `cd88av` 不变式）、`test-p2p-awdl.py`（744 断言）、`test-mainline-runtime.py`（含新用例 `awdl_cd88av_reo_restore_and_stream_coex_regression`，`interfaces=0 stops=15 allocations=2238 frees=2238` 零泄漏）及 `Ath12kWifi` 其余 15 套 C/加密/控制/MHI/mac80211 单测 + `UniXNU-sheng/scripts/check-wifi-awdl-host.py`（1,657 项，`sleep-ack=0 ms`）+ `check-mainline-link.py`（`128 objects; 13 XNU imports; 0 missing imports; 0 duplicate definitions`）全部 PASS。
  - **构建产物与离线全量审计（ALL PASS，Not run on hardware）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88av-awdl-reo-fix-on.img`（`210,915,328` B，SHA-256 **`b09365cec60b16cf74ced9ae5649558068d6c176244c6a39946cf8e71f2e1aba`**）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88av-awdl-reo-fix-on.img`（`209,715,200` B，SHA-256 **`626a40b914e43f61d8b4c3cb091fd584eec0d8ce0585ddabead264a34a794a2b`**）；内核 `kernel.macho`（SHA-256 `208fdce0be5a09fd37e88340221a6ee042cf0ad3dfcc6e1b8435cfde23ca6166`，`com.apple.kernel` 非代码 `__TEXT` `1,929,821 B`，余量 **`15,779 B`**，已验证链入 `_ath12k_wifi7_awdl_reinject_is_dup` / `_nwk_ath12k_wifi7_dp_rx_awdl_reinject` / `_awdl_hw_on_roc_ended` 与新编 `nw_awdl_bridge.o` / `w7_dp_mon.o` / `w7_dp_rx.o`）；构建日志 `cd88av-awdl-reo-fix-on-{kernel,payload}-build.log` 均为 **0 警告 0 错误**；溯源 `UniXNU/out/provenance/cd88av-awdl-reo-fix-on.json`（SHA-256 `77f40a2a…`）。
    - 解包离线审计：12 GiB M6.0 UEFI 内核 SHA-256 **`472370e2d8d473f41b0670ddb5b6129ff84afd53b4aca9a3571abc12f515946f`**（`signature 0`，逐字节匹配 `boot-bigwin-m60-12g-v2.img`）；`unixnu.toml` `args`（`900 B`）与 `scripts/baselines/awdl-on.args` 逐字一致；`NGPUADD2`（`410` 项，`17,489,448 B`）全部 **21/21 Mach-O `codesign --verify --strict` 与 `kernel.macho.trustcache` 全命中（`missing=0`）**，保留已验证的 `libunixnu_airdrop_compat.dylib`（`a6b122a8…`，CDHash `7b2f87cae66b…`）与 `NativeAdrenoMetal`（`57f9f3ba…`，CDHash `37ad140db03f…`）；OS DMG `/private/tmp/unixnu-os-26C5035r` 已干净卸载。
  - **上机实测结论（2026-12-07 14:25，用户当次同意上机启动 `cd88av`，并隔空投送完整 `kern.unixnu_wifi_log` 实机日志）**：
    1. **`mode 0` 原厂 4 环 REO 恢复 100% 实机验证有效**：`wifi: rx reo` 4 条硬件环持续递增（`21545/19521/17185/20015` → `22486/21021/18146/21156`，包含 AWDL 66 次 ROC 与 AirDrop 传文件期间），`awdl: md1 pk=478 ho=0 sk=0 br=0`、`awdl: md4 ri=11/0`（vs `cd88au` `+1,108`）、`0 DUP!`。
    2. **锁定 Wi-Fi 高丢包（60%–93%）/ SSH KEX 卡死 / 下载不足 100 Mbps 的第一元凶**：近距强信号（`-32 dBm`）下路由器下发 **11ax 厂商 4096-QAM MCS 12/13** 帧；`ath12k` `dp_rx.c:1231-1238` 遇到 `rate_mcs > ATH12K_HE_MCS_MAX (11)` 时只打 `Received with invalid mcs in HE mode 12/13` 并直接 `break`，留下 `rx_status->encoding = RX_ENC_LEGACY (0)`，触发 `mac80211/rx.c:5563` `WARN_ON(status->rate_idx >= sband->n_bitrates)` 将 **100% 的 MCS 12/13 收包静默丢弃**！
    3. **频段与底盘实测数据**：实机当前连在 **2.4 GHz 20 MHz**（`freq 2462`、`bw-code 0`、最高 PHY `286.7 Mbps`），即便零丢包 TCP 也受限于 2.4 GHz 20 MHz（测硬件上限须切至 **5 GHz 80/160 MHz**）；同时实测暴露 `DMA used 47.4 / 96.0 MiB`（尚余 `48.6 MiB`）、`refill free 286/512`、`dma pool hits 665,643`（每包两次 RB-tree 锁与 `sk_buff` 堆分配）、`tx refused 28`、`rx batches largest 64` 触顶以及 uncached Write-Combine DMA 窗口瓶颈。
- **cd88aw-wifi-perf-on（HE 4096-QAM MCS 12/13 丢包根因修复 + WCN7850 全链路硬件吞吐极限优化）（2026-12-07 16:27 已上机 `fastboot boot` 并完成拓扑 B 全套 `iperf3` 实测，PASS）**：
  - **查重记录（2026-12-07）**：`git fetch --all` + `git log --all -S` + `gh search prs` 查过 `UniXNU/*`、`CrossDarwin/*`、`rponeawa/*`、`breezeczz/*`——**查过，没有** Wi-Fi cached coherent DMA、HE MCS 12/13 限幅、4096/2048 RXDMA 恢复、2560 B 缓冲池档位、硬件 RX/TX 校验和卸载或 PCIe MRRS 512 B 优化 PR（`ShengUfs #14` 96 MiB SMMU 窗口已在本地基线 `8ea72df` 合入）。
  - **代码提交（`ShengUfs @ da1a072`、`Ath12kWifi @ 099f840`、`UniXNU-sheng @ f1ef896`）**：
    1. **Cached Coherent DMA（`ShengUfs @ da1a072`）**：SM8550 `pcie@1c00000` 为硬件 `dma-coherent` 且 Stage 1 L2 已映射 `MAIR=0xff` / `SH=3`（WB-WA Inner Shareable），默认直接复用内核 cached 映射 `bva` 消除逐包 uncached DRAM 读；保留 `wifi-dma-wc=1`（或 `wifi-attr=1`）回退 Write-Combine。
    2. **根治 4096-QAM MCS 12/13 100% 丢包与移除 `PPDU_DONE` 外抽空（`Ath12kWifi @ 099f840`）**：新增独立补丁 `tools/patches/ath12k-he-rx-tx-mcs-clamp.patch`（`--fuzz=0`），在 `dp_rx.c` 将厂商 HE MCS 12/13 静默限幅至 `11` 并保持 `RX_ENC_HE`/有效 `NSS`/`BW`/`GI`（同步加固 HT/VHT/HE/EHT 越界限幅与 `dp_htt.c`/`wifi7/dp_tx.c` 统计限幅）；并从 `ath12k-awdl-reinject-dedup-and-mon-drain.patch` 移除两条 `PPDU_DONE` 之外的 `rxdma_err_dst_ring` 抽空分支，保留 `mode 0` 原厂 4 环 REO 恢复、去重与 `PPDU_DONE` 内限流。
    3. **全链路收发吞吐与共存优化（`Ath12kWifi @ 099f840` + `UniXNU-sheng @ f1ef896`）**：
       - 恢复上游 WCN7850 `DP_RXDMA_BUF_RING_SIZE=4096` / `DP_RX_MAC_BUF_RING_SIZE=2048`，新增 `2560 B` 复用池档位（4096 RX 缓冲仅占 `10 MiB`，省 37.5% DMA），复用池上限升至 `12 MiB`，`kArenaBlocks` 升至 `32768`；
       - 池中页保留在 RB-tree 内（O(1) 命中零 `pages_lock`/RB-tree 抖动，`virt_to_head_page` 校验 `references > 0` 语义不变）+ 有界 `struct sk_buff` 对象缓存（2048 项）；
       - TX 队列升级为 1024 槽 / `2 MiB` 固定环形队列（入队零堆分配）+ `nw_wifi_tx_packet_ex` 边沿唤醒（仅空→非空时 `sheng_wifi_wake()`），并导出 `_nw_wifi_tx_packet_ex`；
       - **RX/TX 硬件校验和卸载**：`ShengEthernet::getChecksumSupport()` 覆写（仅 `en0`、零新增 vtable 槽、支持 `wifi-hw-csum=0` 开关）+ `WifiNet` `on_rx_packet_ex`/`if_output` 与 `nw_mainline.c` `CHECKSUM_UNNECESSARY`/`CHECKSUM_PARTIAL`（含 IPv6 扩展头软件兜底）全链路打通；
       - **PCIe MRRS 512 B**（`nw_board.pci_mrrs`，支持 `wifi-mrrs=128` 回退）、动态协商速率上报（`sheng_ethernet_wifi_speed`，解锁 >1 Gbps 链路速率显示）、NAPI（`1024`/多轮 4 ms ns）/ `lx_pump`（4 ms ns）/ TX（`256`/4 ms ns）/ worker 切片（4 ms）/ `mbuf_allocpacket_list(64)` / RX 批提交阈值 `128`；
       - 大流量下载 AWDL 退避：STA 持续 `>= 500 帧 / 250 ms` 置 `bulk_throughput`，空闲 AWDL 离信道间隔放宽至 `2000 ms`（>97.5% 家信道占空比），活跃 AWDL 传输立即恢复 `96 ms`。
  - **宿主机验证（当回合 PASS，Not run on hardware）**：TDD 先红后绿（`test-rx-rate.py` 复现 HE MCS 12/13 丢包后转绿）；`ShengUfs`（`check_root_path_host` + `check_legacy_descriptors` 14 项）、`Ath12kWifi` 12 套全量单测（`test-buffers`、`test-runtime`、`test-locks`、`test-rx-rate`、`test-mainline-runtime`［含 `wifi_perf_cd88aw_regression`，`allocations=2014 frees=2014` 零泄漏］、`test-awdl-proto`［1,000 项 + `cd88aw` 不变式］、`test-p2p-awdl`、`test-cfg80211-control`、`test-crypto --kernel`、`test-wireless-events`、`test-eapol`、`test-reg-range`）、`UniXNU-sheng` 6 套全量校验（`check-ath12k-exports` 36/36、`check-log-formats` 119 项、`check-wifi-awdl-host` 1,657 项 + `ShengEthernet` vtable 锁定、`check-wifi-rx` 双模式 128 批 + HW RX 校验和、`check-wifi-dma` 96 MiB、`wifi_tx_host` 双模式 ASan/UBSan）与 `check-mainline-link`（`128 objects; 13 XNU imports; 0 missing; 0 duplicate`）全部 PASS。
  - **构建产物与离线全量审计（ALL PASS，Not run on hardware）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88aw-wifi-perf-on.img`（`210,915,328` B，SHA-256 **`daab03d23cf89a75acf5a552c6772480ee0a3e99e2e6de1b1fccdea3a02bf20d`**）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88aw-wifi-perf-on.img`（`209,715,200` B，SHA-256 **`69171b04a5e733c1f2501c6b749ac34c8c85eebf0eb4a89384edab883a9bb5e3`**）；内核 `kernel.macho`（`143,933,440` B，未封口 SHA-256 `4fc6cb44d915ffcdc811d841c568148f796e5b11ac4f575815c8de1ec31aa5b1`，封口 SHA-256 `2a53c6beba35595a…`，`com.apple.kernel` 非代码 `__TEXT` `1,930,402 B`，余量 **`15,198 B`**，已验证链入 `_nw_wifi_tx_packet_ex` / `_sheng_ethernet_wifi_speed` / `__ZN13ShengEthernet18getChecksumSupportEPjjb` / `_ath12k_wifi7_awdl_reinject_is_dup` 及 `wifi-dma-wc` / `wifi-hw-csum` / `wifi-mrrs` 3 项安全开关）；内核构建日志 `cd88aw-wifi-perf-on-kernel-build.log` **0 警告 0 错误**；溯源 `UniXNU/out/provenance/cd88aw-wifi-perf-on.json`（SHA-256 `5e33cc43…`）。
    - 解包离线审计：12 GiB M6.0 UEFI 内核 SHA-256 **`472370e2d8d473f41b0670ddb5b6129ff84afd53b4aca9a3571abc12f515946f`**（`signature 0`，逐字节匹配 `boot-bigwin-m60-12g-v2.img`）；`unixnu.toml` `theme="oc-like"` 且 `args`（`900 B`）与 `scripts/baselines/awdl-on.args` 逐字一致；`NGPUADD2`（`410` 项，`17,489,448 B`）全部 **21/21 Mach-O `codesign --verify --strict` 与 `kernel.macho.trustcache` 全命中（`missing=0`）**、`7` 份固件 ELF；OS DMG `/private/tmp/unixnu-os-26C5035r` 已干净卸载。
  - **上机实测结果（2026-12-07 15:25 `fastboot boot` 启动，16:14–16:27 拓扑 B 全套 `iperf3 3.21` 实测 PASS）**：
    - **测试条件（拓扑 B，双跳共享空口）**：MacBook Air（`en0`, 5 GHz Ch 36 160 MHz, `802.11ax`, MCS 10, PHY `1729 Mbps`, `-46 dBm`）↔ 路由器 ↔ 平板（`en0`, 5 GHz Ch 36 160 MHz, `802.11ax`, MCS 10, PHY `2161 Mbps`, `-34 dBm`）；平板 `en0` 已启用 `options=403<RXCSUM,TXCSUM,CHANNEL_IO>`；测试用临时 `/tmp/iperf3-bench` 测后已清理。
    - **E1（TCP 吞吐基线，`-t 20 -O 5`）**：
      - 下行单流 (`-R -P 1`)：**`328.9 / 348.8 Mbps`**（1s 峰值 `437.0 Mbps`）；下行 4 流 (`-R -P 4`)：**`395.9 / 450.9 Mbps`**（峰值 `554.3 Mbps`）；下行 8 流 (`-R -P 8`)：**`491.6 Mbps`**（峰值 **`585.6 Mbps`**）；
      - 上行单流 (`-P 1`)：**`248.8 Mbps`**（仅 `144` 重传）；上行 4 流 (`-P 4`)：**`346.8 Mbps`**（峰值 `426.7 Mbps`）；
      - 双向并发 (`--bidir -P 2`)：RX **`393.0 Mbps`**（`retr=0`）+ TX **`105.1 Mbps`** = 总计 **`498.1 Mbps`**；
      - 平板总体 CPU 始终保持 **`71%–80% idle`**（`kernel_task` 仅 28%–48%，`worker` 单核仅 15%），彻底告别 CPU 瓶颈。
    - **E2（UDP 阶梯扫频，`-l 1400 -t 10`）**：
      - 下行：`100M` `0.00%` 丢包、`200M` `0.85%`、`300M` `0.76%`、`400M` **`394.6 Mbps` (`0.95%`, jitter `0.026 ms`)**、`500M` `454.6 Mbps` (`7.96%` 拐点)、`800M` 硬顶 **`484.3 Mbps`**；
      - 上行：`200M` **`0.00%`** 丢包、`400M` **`398.8 Mbps` (`0.04%`, jitter `0.047 ms`)**、`500M` `437.8 Mbps` (`9.43%` 拐点)。
    - **E3（延迟与缓冲膨胀，`ping -i 0.2`）**：
      - 空载：`6.0%` 丢包、`min/avg/max = 6.26/24.82/100.05 ms`（每隔 ~1–2 s 出现 60–100 ms 尖峰/丢包）；
      - 满载下行（`417 Mbps`）：**`0.0%` 丢包（`75/75`）**、`avg 118.3 ms`（`cd88aw` 2000 ms 大流量 ROC 退避直接把空载 6% 丢包降为 0%）；满载上行（`339.5 Mbps`）：`1.3%` 丢包、`avg 62.7 ms`。
    - **E4（120 秒长稳压测，`-R -P 4 -t 120 -O 5 -i 5`）与全量驱动体检**：
      - 均速 **`381.8 Mbps`**，24 个 5 秒窗口无任何掉线或衰减（`min 286.0 / max 480.9`，前半段均速 `372.5` → 后半段均速 `391.1 Mbps`）；
      - 全程累计收包 **`12,828,525`（`19.0 GB`）**、发包 **`5,916,597`（`12.7 GB`）**：**`0` 条 `invalid mcs in HE mode` / `DUP!`**、**`0` `Ierrs`**、**`0` `discarded for bad checksum`**、**`0` `input stalls`**、**`0` `rx no buffer`**、**`0` `DMA failures`**；4 条 REO 环均匀递增（`2.81M / 3.60M / 4.90M / 1.50M`, `err 1` 全程 `+0`）；DMA 池命中 **`19,251,210` 次（`99.46%` 命中率）**，缓存稳锁 `12.0 MiB` 无泄漏。
    - **剩余瓶颈与下一步**：
      1. 拓扑 B 的 `~490 Mbps` 上限已贴近双跳 160 MHz 共享空口物理天花板，**下一步用拓扑 A（Mac 接 USB 2.5G 网卡 `en6` 有线连路由器）测单跳极限**（预计直冲 800–1300+ Mbps）；
      2. 空闲态 AWDL 离信道 ROC 仍造成 `worker max-step-us = 100–106 ms` 及空载 ping `6%` 丢包，满载时 2000 ms 退避仍留有每 ~2 s 一次 `41–48 ms` 暂停（对应 UDP 下行 `0.8%` 丢包与 TCP 重传），后续可进一步收紧无发现需求时的离信道频率；
      3. 上行超空口上限时软件 1024 槽环直接 `tx refused`（下行全程 `0`，仅超载上行触发），后续如需极限千兆上行可加深 TX 环或接入队列流控。
- **cd88ax-awdl-roc-coex-on（AWDL 离信道 ROC 精细退避 + WMI MSI 唤醒 + 2048 槽 TX 环）（2026-12-07 18:36 已上机 `fastboot boot` 并完成拓扑 A 全套 `iperf3` 实测，PASS）**：
  - **查重记录（2026-12-07）**：`gh search prs --owner UniXNU "awdl roc OR offchan OR remain_on_channel OR tx_ring"` 与本地子仓检索——**查过，没有**。
  - **代码提交（`Ath12kWifi @ 9f32a5e`、`UniXNU-sheng @ c59b0a2`）**：
    1. **AWDL 发现加速窗与分层离信道退避（`Ath12kWifi @ 9f32a5e`，`src/nw_awdl_bridge.c`）**：
       - 新增 `NW_AWDL_DISCOVERY_BOOST_MS = 3000 ms`（`discovery_boost_until_ms`），在创建 runtime、`nw_wifi_awdl_tx_action()` 与 **内容发生变更** 的非空 `nw_wifi_awdl_set_service_tlvs()` 时武装（内容相同的重复下发不重武装）；纯空载 `!sta_active` 保持原厂 AirDrop 安全节奏 `56 ms`（`peer>0`）/ `192 ms`（`peer==0`），避免回归 `cd88aq` `2.5 s` NDP 超时；
       - 稳态交互 `sta_active`（ping / SSH / 网页）离信道间隔放宽至 **`NW_AWDL_STA_QUIET_ROC_GAP_MS = 960 ms`**；流媒体 `high_throughput` 放宽至 **`1000 ms`**（活跃 AWDL 传输仍为 `96 ms`）；大流量 `bulk_throughput` 放宽至 **`8000 ms`**（>99.1% 家信道占空比，新触发发现加速时立降 `1000 ms`，活跃 AWDL 传输立降 `96 ms`）；`escalated` 维持 `32 ms`、`has_pending_tx` 维持 `56 ms`；
       - 5 GHz `en0` 跨频 2.4 GHz `ch 6` 限流升至 **`4000 ms`**（覆盖 `peer_count == 0`），并在 `ch 6` 被限流时标记 `idle_sweep_note` 避免阻塞 5 GHz `idle_sweep`；稳态离信道空闲驻留（单槽或连续槽）统一封顶 **`36 ms`**。
    2. **上行 TX 环扩容（`Ath12kWifi @ 9f32a5e`，`src/nw_mainline.c`）**：软件 TX 环从 `1024 槽 / 2 MiB` 翻倍至 **`2048 槽 / 4 MiB`**，`transmit()` 单轮排空预算从 `256` 提至 **`512`**（仍受 `4 ms` ns 上限约束），吸收上行突发并消除过早 `tx refused`。
    3. **WMI 同步等待改由 MSI 即时唤醒（`UniXNU-sheng @ c59b0a2`，`package/WifiProbe.cpp`）**：`pSleep(ms)` 在 `gMsiAttached && ms > 0` 时改走 `msiWait(ms)`（反汇编已确认编译器内联原子检查 `gMsiPending`），避免 `wait_for_completion_timeout()` / `lx_idle(1)` 在 `ath12k_start_scan` / `ath12k_scan_stop` 期间盲睡导致 `worker max-step-us` 飙升。
  - **宿主机验证（当回合 14 套全量 PASS，Not run on hardware）**：TDD 先红后绿（在 `tests/mainline_runtime_test.c` 与 `tools/test-awdl-proto.py` 补齐 `cd88ax` 全套回归）；`test-awdl-proto`（1,000 项 + 不变式）、`test-mainline-runtime`（`interfaces=0 stops=16 allocations=3692 frees=3692` 零泄漏）、`test-p2p-awdl`（744 项）、`test-buffers`、`test-runtime`、`test-locks`、`test-rx-rate`、`test-cfg80211-control`、`check-ath12k-exports`（36/36）、`check-log-formats`（119 项）、`check-wifi-awdl-host`（1,657 项）、`check-wifi-rx`（`eth=1/0`）、`check-wifi-dma`、`wifi_tx_host`（`eth=1/0` ASan/UBSan）与 `check-mainline-link`（`128 objects; 13 XNU imports; 0 missing; 0 duplicate`）全部 PASS。
  - **构建产物与离线全量审计（ALL PASS，Not run on hardware）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88ax-awdl-roc-coex-on.img`（`210,915,328` B，SHA-256 **`2de604839c45c11be97025fe7d68e547b47a76c161b958e81eb0fe6d9397d77f`**）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88ax-awdl-roc-coex-on.img`（`209,715,200` B，SHA-256 **`01026b0c956d335eace3a5c8603a910c73bd1ad16018d1038ec755b51c612a9c`**）；内核 `kernel.macho`（`143,933,440` B，未封口 SHA-256 `2811764644a73c5091f4a8044f6c5a2e0389c422c4694b6660dc77a78add7327`，封口 SHA-256 `bf56dee1dd14abab…`，`com.apple.kernel` 非代码 `__TEXT` `1,930,402 B`，余量 **`15,198 B`**，零字节增长）；构建日志 `cd88ax-awdl-roc-coex-on-kernel-build.log` **0 警告 0 错误**；溯源 `UniXNU/out/provenance/cd88ax-awdl-roc-coex-on.json`（SHA-256 `9b6f80f1…`）。
    - 解包离线审计：`bootimg-contents.py` PASS；12 GiB M6.0 UEFI 内核 SHA-256 **`472370e2d8d473f41b0670ddb5b6129ff84afd53b4aca9a3571abc12f515946f`**（`signature 0`，逐字节匹配 `boot-bigwin-m60-12g-v2.img`）；`unixnu.toml` `theme="oc-like"` 且 `args`（`900 B`）与 `scripts/baselines/awdl-on.args` 逐字一致；`NGPUADD2`（`410` 项，`17,489,448 B`）全部 **21/21 Mach-O `codesign --verify --strict` PASS 且 `kernel.macho.trustcache` 21/21 全命中（`missing=0`）**；OS DMG `/private/tmp/unixnu-os-26C5035r` 已干净卸载。
  - **上机实测结果（2026-12-07 18:36 `fastboot boot` 启动，槽位 `a` / `retry=6` / `4377 mV`，`bootsessionuuid=075AA30C…`；18:57–19:10 拓扑 A 有线 `en6` 全套 `iperf3 3.21` 实测 PASS）**：
    - **测试条件（拓扑 A，单跳有线对端）**：MacBook Air `USB 10/100/1G/2.5G LAN`（`en6`, `1000baseT <full-duplex>`，DHCP 同网段，`netstat` 核验 `en6` 承担 >99.5% 流量）↔ 路由器 ↔ 平板（`en0`, **5 GHz Ch 44 / 80 MHz / `802.11ac` VHT MCS 9, PHY `866.7 Mbps`**, `-28 dBm`, `options=403<RXCSUM,TXCSUM,CHANNEL_IO>`；测试用 `/tmp/iperf3-bench` 测后已删除 `REMOVED_OK`）。
    - **3 秒冒烟 (`-R -P 4`)**：**`528.3 Mbps`**（达到 `866.7 Mbps` 80 MHz 11ac 理论 MAC 上限 ~61%）。
    - **E1（TCP 吞吐，`-t 20 -O 5`）**：
      - 下行单流 (`-R -P 1`)：**`443.0 Mbps`**（1s 峰值 **`525.3 Mbps`**；第 2 轮 **`406.9 Mbps`, `retr=0`**）；4 流 `409.2 / 380.6 Mbps`；8 流 `390.8 Mbps`；CPU **`84%–89% idle`**；
      - 上行单流 (`-P 1`)：**`288.8 Mbps`**（**`retr=0`、`tx refused +0`**）；4 流 `294.8 Mbps`；8 流 **`300.5 Mbps`**；双向 `--bidir -P 4` **`346.9 Mbps`**（TX `252.1` + RX `94.8`）。
    - **E2（UDP 阶梯扫频，`-l 1400 -t 10`）**：
      - 上行：`100M` `0.00%`（`1/89,288`）、`200M` **`0.00%`（`0/178,583`, jitter `0.063 ms`）**、`300M–950M` 稳在 `283–294 Mbps`（80 MHz 11ac 上行上限），**全程 `100M → 950M` 上行压测 `tx refused +0`**（2048 槽 / 4 MiB TX 环实机见效）；
      - 下行：`100M` `0.16%`（前 5s `0/44,672`）、`300M` `1.01%`、`400M` `388.0 Mbps`（`2.97%`）、`500M` 触达 80 MHz 11ac 物理拐点 `394.8 Mbps`。
    - **E3（延迟与缓冲膨胀，`ping -i 0.2 -> en6`）**：
      - 满载下行：**`0.0%` 丢包（`75/75`）**，`min/avg/max = 12.3 / 78.6 / 166.6 ms`；
      - 满载上行：**`0.0%` 丢包（`75/75`）**（较 `cd88aw` 的 `1.3%` 降至 `0%`）；
      - 空载：`4.0%` 丢包（`48/50`），`min/avg/max = 2.83 / 9.40 / 90.10 ms`（核对 `nw_mainline.c:70-74` 实为 `NW_STA_INTERACTIVE_THRESHOLD = 2`［2 帧/250 ms → `sta_active`］、`NW_STA_ACTIVITY_THRESHOLD = 16`［→ `high_throughput`］、`NW_STA_BULK_THRESHOLD = 500`［→ `bulk_throughput`］；空载 `4.0%` 丢包与 `~40 ms 离信道 / 960 ms 间隔 = 4.17%` 及未发 `Null-Data (PM=1)` 通知 AP 缓存精准吻合，且空闲无流期间 `!sta_active` 仍跑 `56 ms` 间隔 + 偶发 `101–107 ms` 驻留/等待，详见下方 TODO）。
    - **E4（120 秒长稳压测 `-R -P 4`）与全量驱动体检（累计 `16.7 GB` RX / `23.0 GB` TX = `39.7 GB`）**：
      - 前 25 s 跑在 `366–436.7 Mbps`，`t=30..120 s` 4 条流同步平稳回落至 `211–248 Mbps`（120 s 均速 `271.5 Mbps`，单流均衡 `62.7–78.4 Mbps`，系 AP / Ch 44 同频邻区空口协商而非平板驱动瓶颈；平板 CPU 全程 `83%–87% idle`）；
      - 全程累计 **`12,184,969` RX / `9,963,813` TX**：**`0` `Ierrs` / `0` `discarded for bad checksum` / `0` `out-of-order` / `0` `dropped due to low memory` / `0` `input stalls` / `0` `rx no buffer` / `0` `DMA failures` / `0` `invalid mcs` / `0` `DUP!`**；`rx rings refill free 4095/4096`；DMA 池命中 **`22,154,919` 次（`99.12%`）**稳锁 `12.0 MiB`；
      - **`cd88ax` 核心优化实机闭环**：大流量期间 AWDL ROC 降至 **`2–5 次 / 30 s`**（较空载 `61 次 / 30 s` 下降 **15×–30×**），`worker max-step-us` 从 `101–116 ms` 降至 **`38–46 ms`**（下行 `yields 3–5`），E4 停流后 10 s 内 `awdl: st` 立即重同步 **`p=4`** 个 Apple 对端（AirDrop 发现零回归）。
    - **TODO：空载 `4%` ping 丢包与 `90–107 ms` 延迟尖峰根治方案（待后续 `cd88ay` 实施）**：
      - **问题定位（源码 + 实机双向核实）**：
        1. 满载下行/上行 ping 均为 **`0.0%` 丢包（75/75）**（`bulk_throughput` `8000 ms` 间隔，离信道占空比 `< 0.5%`），而空载 `ping -i 0.2` 连续两轮均为 **`4.0%` 丢包（48/50）** + `90–107 ms` 尖峰；
        2. 数学吻合：`sta_active` 下 `NW_AWDL_STA_QUIET_ROC_GAP_MS = 960 ms`，单次离信道切换 + `36 ms` 驻留约 `40 ms`（`40 / 960 = 4.17% ≈ 4.0%`）；且 `ath12k` P2P_DEVICE ROC 切离主信道期间，AP 未持续缓存 STA 下行帧（或未置位固件 STA Power-Save / `Null-Data PM=1` 暂停下行）；
        3. 稀疏交互前/间隙（`delta < 2 帧 / 250 ms` 超过 `NW_STA_ACTIVITY_HOLD_MS = 1000 ms`）会回落 `!sta_active`（`56 ms` 间隔、`61 次 ROC / 30 s`、`max-step-us = 101–107 ms`），导致首包/稀疏包直接撞上未封顶离信道窗口。
      - **分步修复计划（按收益从高到低，保持 AirDrop `cd88aq` `2.5 s` NDP 零回归）**：
        1. **根治丢包（优先查固件/驱动 STA PS 缓存）**：核查 `ath12k` `ath12k_mac_op_remain_on_channel()` / `WMI_START_SCAN_CMDID`（`tools/patches/ath12k-awdl-roc-nonblocking.patch`）的 `scan_ctrl_flags` 与 `WMI_SCAN_FLAG_PAUSE_DATA` / `scan_f_pause_data` 或 STA vdev `Null-Data (PM=1)` 机制，确保切离主信道前通知 AP 缓存下行帧、返回主信道立发 `PM=0` 取回——把“离信道丢包”降级为“短时延零丢包”（同时确认不影响 `en0` 满载吞吐与 `rxcfg=0` 共存）。
        2. **消除 `101–107 ms` 空载 `max-step-us` 与高频空转**：① 先在 `awdl: ua` 补轻量化计数（`sta_active` 命中/回落、`discovery_boost` 重触发次数、单次 ROC 实际耗时峰值），定位 `101–107 ms` 来自哪条路径（`ath12k_start_scan` / `ath12k_scan_stop` 还是 `!sta_active` 连续槽驻留）；② `nw_mainline.c` 将 `NW_STA_INTERACTIVE_THRESHOLD` 调至 `1u`、`NW_STA_ACTIVITY_HOLD_MS` 扩至 `3000 ms`（避免 `ping`/SSH/网页间隙回落 `56 ms`）；③ `nw_awdl_bridge.c` 评估将 `en0` 已关联且 `discovery_boost` 已过期的稳态 `!escalated && !has_pending_tx` 离信道间隔收紧至 `1500–2000 ms`（驻留统一封顶 `<= 36 ms`，确保仍留足 `2.5 s` Apple NDP 裕量），并在 `discovery_boost`（3000 ms）/ `has_pending_tx` / `escalated` 时立切回 `56 ms` / `32 ms`。
        3. **验收标准**：宿主机 TDD 回归（含纯空载 AirDrop 发现 + `2.5 s` NDP 不变式）全绿；上机实测 `ping -i 0.2 -c 100` 空载丢包 **`0.0%`（或 `<= 1%`）**、`max RTT <= 50 ms`、`worker max-step-us <= 45 ms`，且同 Apple ID 双向 AirDrop（MacBook ↔ 平板）发现与传文件零回归。
    - **另一项独立待测**：测破千兆单跳硬件天花板需将平板切至 **5 GHz 160 MHz Wi-Fi 6（`802.11ax`, `2161–2402 Mbps` PHY）**热点，并将 Mac `en6` 接入路由器 **2.5G LAN 口**。
  - **上游合并 PR 收口（2026-12-07 20:06–20:59，用户逐项确认后推送并建 PR；均基于各仓最新 `upstream/main`，彻底剥离他人待审 PR `#16`/`#169` 与本机 12 GiB / 策略文件，零 AI 署名）**：
    1. **`UniXNU/UniXNU#354`**（`zus12873:feat/macos-airdrop-airplay` → `main`，[PR #354](https://github.com/UniXNU/UniXNU/pull/354)）：`awdl=1` 豁免 `wifip2pd`、AirPlay 4:2:0/SW H.264 默认配置、独立 `macos-airdrop-compat-inject.patch` + `libunixnu_airdrop_compat.dylib` 及双语 `boot-arguments.md`（宿主机 5/5 + `--fuzz=0` 全绿）；
    2. **`UniXNU/ShengUfs#15`**（`zus12873:perf/wifi-cached-coherent-dma` → `main`，[PR #15](https://github.com/UniXNU/ShengUfs/pull/15)）：WCN7850 96 MiB DMA 窗口 cached coherent CPU 映射（`check_root_path_host` 5/5 + `check-wifi-dma` PASS）；
    3. **`UniXNU/Ath12kWifi#18`**（`zus12873:feat/awdl-airdrop-wifi-perf` → `main`，[PR #18](https://github.com/UniXNU/Ath12kWifi/pull/18)）：整合本地 57 个自有小提交（AWDL/AirDrop 引擎 + WMI/ROC/REO 桥 + HE MCS 12/13 限幅 + WCN7850 全链路性能，13 份补丁与 11/11 宿主机单测全绿）；
    4. **`UniXNU/QcaBluetooth#7`**（`zus12873:feat/wifi-awdl-le-scan-coex` → `main`，[PR #7](https://github.com/UniXNU/QcaBluetooth/pull/7)）：2.4 GHz Wi-Fi/AWDL 共存期 LE 扫描限流（3/3 宿主机单测全绿）；
    5. **`UniXNU/UniXNU-sheng#178`**（`zus12873:feat/wifi-awdl-perf` → `main`，[PR #178](https://github.com/UniXNU/UniXNU-sheng/pull/178)）：整合 `awdl0`/AirDrop 栈、HW 校验和卸载、512 B MRRS、MSI 唤醒 `pSleep`、BPF tap、Darwin errno 与 `kern.unixnu_wifi_log`（8/8 宿主机单测全绿），并已同步关闭被完全覆盖的旧 **`UniXNU/UniXNU-sheng#130`**。
  - **补提原生多指触控板 3 仓联动上游 PR（2026-12-07 21:42–21:44，用户确认后按依赖顺序推送并建 PR；均基于各仓最新 `upstream/main`，保留上游 `QcomDevAuth` 代码、零硬编码本地路径、零 AI 署名；独立 PR 分支为宿主机验证 `Not run on hardware`，对应集成栈已自 2026-11-25 在 `sheng` macOS 27.3 实机运行）**：
    1. **`UniXNU/XnuPrelink#10`**（`zus12873:feat/prune-unprelinked-personalities` → `main`，[PR #10](https://github.com/UniXNU/XnuPrelink/pull/10)，`cece654`）：`fileset_emit.py` 裁剪指向 prelink closure 之外 bundle 的 `IOKitPersonalities`（`unittest discover` 67/67 PASS）；
    2. **`UniXNU/UniXNU#355`**（`zus12873:feat/macos-native-multitouch-trackpad` → `main`，[PR #355](https://github.com/UniXNU/UniXNU/pull/355)，`38027c3f` + `f9dd2ea2`）：更新 `kits/XnuPrelink` 指针、`profile.toml` 增列 `com.apple.driver.AppleTopCaseDriverV2` 与 `tests/macos/test_macos27_trackpad.py`（实测真实 `26C5035r` kernelcache 裁剪 `185 -> 128`、精确丢弃 57 条悬空目标）；
    3. **`UniXNU/UniXNU-sheng#179`**（`zus12873:feat/macos-native-multitouch-trackpad` → `main`，[PR #179](https://github.com/UniXNU/UniXNU-sheng/pull/179)，`f8e027f`）：`MTCompactV7`（`0x31`）打包、`ShengTrackpadCover` 原生内置 Apple 触控板 + 6 项 Feature Reports + 抬手 slot 留一帧/无偏角/键盘独立兜底与 `porting.toml`（7 套键盘/触控板/I2C/TEE/合盖 ASan/UBSan 宿主机单测全绿：`check-wn8030-host` 2655、`check-keyboard-cover-host` iPadOS 5200 / macOS 8187 等）。
- 平板当前：`cd88ax-awdl-roc-coex-on`（2026-12-07 18:36 从内存启动；有线 `en6` `1000baseT` + 5 GHz 80 MHz 11ac `866.7 Mbps` 热点实测单跳冒烟 `528.3 Mbps`、单流 `443.0 Mbps`、`39.7 GB` 零错误/零内存泄漏，大流量 AWDL ROC 降 15×–30× 且 10 s 内自恢复 `p=4` 对端；待测 160 MHz Wi-Fi 6 + 2.5G 口单跳破千兆上限，或先下调 `sta_active` 门槛消除空载 `4%` ping 丢包）。

### 0. 当前在板基线与 AWDL/AirDrop 实机闭环诊断：`cd88q-awdl-mon-safe-deliver`（2026-12-05 03:40 构建，`cd88q-on` 已上板实测）
- **一句话现状**：
  1. **`en0` STA Wi-Fi + 主动/被动 AirPlay + BLE AirDrop 近场 + `cd89c` 电源/充电 + Mode B Dolby DAP 音频 + 6 份本地 CoreFP `.so` 全部稳定保留**：在 `cd88q-on`（`awdl=1`，实机 `bootsessionuuid=714F013A-7D0F-429D-AB97-49BCB37EFD3B`）与 `cd88o-on`（`623F5B20-92EF-4E2B-8209-A6EDDF9E00C8`，连续运行 >8 分钟）上，`en0` 全程 **`0` 次 `input stalls`**、Wi-Fi worker 占用仅 **`~1.5%–2.0%`**、`0` 次 `arvif link id 15` 丢包、`rx rings refill free 286` 恒定无泄漏。
  2. **平板 → 真机 MacBook AWDL 发包与 Bonjour 服务通告链路已 100% 实机跑通**：真机 MacBook `IO80211AWDLPeer::actionFrameReport` 已稳定接收并解析平板发出的 PSF/MIF 帧（13 B `0x0C` `DataPathState`、必带 `0x06` `ServiceParams`、2048 B 轮转 `0x02` `ServiceResponse`、对齐 Apple 槽位的 `0x12` `ChanSeq`），**本机 Mac 侧 `no overlap slots` 报错已 100% 消除**，SUI 正常递增，且真机 `wifip2pd` / `sharingd` 已解析出平板 `_airdrop._tcp.local` PTR 并发起 TXT/SRV browse（`Starting browse for ... ._airdrop._tcp.local`）。
  3. **平板接收方向曾在 `cd88o-on` 首次打通真机 Apple AWDL 收包（`rx_psf=3`、`peers=2`、`is_master=0`），并已精确定位双向不可见的唯一剩余根因**：
     - 真机 MacBook 日志打印 `actionFrameReport: Waiting set routable for Peer : [ <MAC> ] to see this DUT`——Apple `IO80211AWDLPeer` 要求对端（平板）持续收到本机帧并在 Election/SyncParams 中体现同步关系后才置 `routable` 并放行 SRV/TXT/IPv6 连接（否则 `sharingd` 因超时未完成解析而打 `dropping endpoint - isAirDropable=false`）；
     - WCN7850（`rxdma1_enable=false`、`rx_mac_buf_ring=true`、`num_rxdma_dst_ring=1`）对外部 BSSID `00:25:00:FF:94:73` 的广播 AWDL Action/Data 帧归类为 **`MO`（Monitor Other）**：`WMI_MGMT_RX` 不上报此类帧，必须走监控环路径（`HAL_RXDMA_MONITOR_STATUS` + `rxdma_err_dst_ring[0]`）；
     - 对比 `cd88o-on`（开机前 4.4 s `mo=2672/160` 收到 3 帧 Apple PSF、同步 2 台 Apple 设备，随后停在 `160`）与 `cd88q-on`（修复 `decap_format` 污染后 `mo=1704/0`，仅状态环 `PPDU_DONE` 递增而 `rxdma_err_dst_ring[0]` 为 `0`）证实：**仅靠 `P2P_DEVICE` `scan_f_promisc_mode=1` + `HTT_RX_TLV_FLAGS_RXDMA_RING` 无法让 WCN7850 RXPCU/RXDMA 持续把 `MO` 载荷 DMA 到 `rxdma_err_dst_ring[0]`**；上游 Linux `ath12k` 在 WCN7850 上需配置 `HTT_RX_MON_FILTER_TLV_FLAGS_MON_DEST_RING`（含 `PACKET | MSDU_START | MPDU_END`）或启用独立 `WMI_VDEV_TYPE_MONITOR` vdev（`ath12k_mac_monitor_vdev_create/start`）才能持续吐出 `MO` MPDU 载荷。

- **本轮迭代演进与实机证据链（`cd88m` → `cd88n` → `cd88o` → `cd88p` → `cd88q`）**：
  - **上游查重记录**：开发前已查过 `UniXNU/*`（含 `Ath12kWifi`、`UniXNU-sheng`、`LLM-Docs`）、`CrossDarwin/*`、`rponeawa/*`——查过，没有 WCN7850 AWDL `MO` 监控环收包与 `26C5035r` `0x0C`/`0x06`/Apple `ChanSeq` 重叠槽位修复。
  1. **`cd88m-on` 上板实测**（已跑实机）：彻底根治了 `cd88l-on` 的 100% CPU 空转与 `link id 15` 丢包，但发现两处阻塞：① `en0` 在 ch 44 时 `idle_sweep` 卡死在主信道不切 ch 6/149；② 协议层 `0x0C` `DataPathState` 长度/偏移不符 `26C5035r`（应为 13 B）、服务 TLV 上限 512 B 截断（实测需 >900 B）、漏转发 `IOCTL 119` → `0x06` `ServiceParams` TLV。
  2. **`cd88n`（`Ath12kWifi @ 602dd0c`、`UniXNU-sheng @ 5372fd8` + `7345212`，`cd88n-on` 已上板实测）**：
     - 修复 `idle_sweep` 主信道卡死、13 B `0x0C` `DataPathState`、2048 B 分片轮转服务 TLV + 每帧必带 `0x06`、`IOCTL 119` 转发、Slave 48 ms MIF、`0x00e0` `ACTION_NO_ACK` + 50 ms 去重、3 档 RXDMA 过滤与 `WifiAwdl.cpp` `gAwdlState` 堆分配（恢复原生 `__DATA = 0x284000`）。
     - **实机里程碑**：`c=650/679/716` 三社交信道均衡轮询、`tx=4060/4002`；**本机 Mac 内核与 `sharingd`/`wifip2pd` 首次完整收到平板 PSF/MIF 与 `_airdrop._tcp` Bonjour 通告**！同时精准暴露最后两道关卡：① 本机 Mac 报 `actionFrameReport:3361: no overlap slots`（反汇编 `26C5035r` `updateNumOfOverlapSlots` 证实 Apple 固定 `slot 8 = ch 6`、`slots 0/2/10 = 5 GHz`，而旧默认表把 ch 6 放在 slot 0）；② 平板 `mg=8765/2/0`（0 帧对端 AWDL 收包）。
  3. **`cd88o`（`Ath12kWifi @ 9ec22f9`、`UniXNU-sheng @ 37b91e2`，`cd88o-on` 已上板实测）**：
     - 对齐 Apple 默认 `ChanSeq` 槽位（`slot 8 = ch 6`，`slots 0/2/10 = 5 GHz`，`XX` 未设国家码时亦与 CN/US/EU 重叠，且同步后自动继承对端国家码）；开启 WCN7850 `HAL_RXDMA_MONITOR_STATUS` 并在 `wifi7/dp_mon.c` 收割 `rx_mon_status_refill_ring` + `rxdma_err_dst_ring[0]`（钳位 `num_rxdma_dst_ring`），新增 `mo=<ppdu>/<mpdu>` 遥测。
     - **实机里程碑**：① 本机 Mac `no overlap slots` **彻底清零**（`SUI 0 -> 7`）；② **平板开机 0.7 s 即通过监控环收到 3 帧真机 Apple PSF 并同步至 2 个对端（`rx_psf=3`、`peers=2`、`is_master=0`），`wifip2pd` 10 ms 内立即响应下发 `IOCTL 415/120`**；③ 第 4.4 s 切入 `mode=2` 后 `mo_mpdu` 停在 `160`（后续 6.5 分钟 `mo=32068/160`），查明 `wifi7/dp_mon.c` 中 `pmon->decap_format` 被数据帧置为 `ETHERNET2_DIX (2)` 后未逐 PPDU 重置，导致 `ath12k_dp_mon_rx_merg_msdus()` 恒返回 `NULL`。
  4. **`cd88p`（`Ath12kWifi @ ed04cde`、`UniXNU-sheng @ 1aee846`，`cd88p-on` 已上板实测）**：
     - 尝试在 `PPDU_DONE` 之外直接无条件拉取 `rxdma_err_dst_ring[0]`；实机证实提前消费在途 RXDMA 描述符会污染 `wbm_idle_ring` 导致 `en0` 断流（反证必须严格保持原厂 `PPDU_DONE + mpdu_pop` 同步时序）。
  5. **`cd88q`（`Ath12kWifi @ 8ac406c`、`UniXNU-sheng @ c8c5de3`，当前最新代码与在板镜像 `cd88q-on`）**：
     - 恢复 `cd88o` 验证过 8 分钟零卡顿的原厂 `PPDU_DONE + mpdu_pop` 时序，在 `ath12k_wifi7_dp_mon_rx_deliver()` 进入 `merg_msdus()` **之前**直接按每个 MPDU 自身的 `hal_rx_desc` 提取 `decap_type`/`err_bitmap`/`l3_pad`（支持单 MSDU 零拷贝与多片段重组，逐 PPDU 重置 `pmon->decap_format`，消费环槽后清零 `mon_last_linkdesc_paddr`）。
     - **实机结果（`bootsessionuuid=714F013A-7D0F-429D-AB97-49BCB37EFD3B`）**：`en0` 恢复 100% 稳定（`0` stalls，worker `~1.5%` CPU），本机 Mac 继续稳定收到平板 `_airdrop._tcp.local` PTR 并触发 TXT browse；平板 `mo=544/0 -> 1083/0 -> 1704/0`（`err=2`），锁定下一步只需补齐 WCN7850 `MO` 载荷吐包配置（见下节“下一步行动计划”）。

- **`cd88q` 构建产物与离线审计（双变体全量 PASS，`cd88q-on` 已上板实测，`cd88q` 默认 `awdl=0` 为 Not run on hardware）**：
  - **整合基线提交**：`Ath12kWifi @ 8ac406c`、`UniXNU-sheng @ c8c5de3`、`UniXNU @ 4a107e0`（`GopFramebuffer @ 1384191`、`AppleKeyStoreState @ 9de5dbd`、`Adreno740 @ 95f6fa7`、`DarwinBoot @ 2f804f7`、`QcaBluetooth @ 34db3ae`、`ShengHidInput @ 06d783c`、`NativeMetal @ 79eea6e`、`uefi-sheng @ 1f116c58`；9 份本地策略文件未改动）。
  - **共享内核**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/kernel/kernel.macho`（`143,917,056` B，SHA-256 `ff07ca020581bd304bcff661aeec12928276a49db2d41c71d4b8e2e85d17c51f`；`com.apple.kernel` 非代码 `__TEXT = 1,934,721 / 1,945,600 B`，余量 **`10,879 B`**；原生 `__DATA = 0x284000`；`check-mainline-link.py` `128 objects; 13 XNU imports; 0 missing; 0 duplicate`）。
  - **`awdl=1` 主测镜像（已上板实测，`boot-args` `891 / 1000 B`）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88q-awdl-mon-safe-deliver-on.img`（`210,915,328` B，SHA-256 `23bd2f3c2ed7d4b479ee23a8ccf2aed288b79da98ac2e9029e8f0c624776d402`）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88q-awdl-mon-safe-deliver-on.img`（`209,715,200` B，SHA-256 `f76b3a793bfb8a1737a7ed9e465149f5826264ad7810ffb14a8f6fdb356b1fea`，封口内核 `5466b70587040353…`）
    - 溯源：`UniXNU/out/provenance/cd88q-awdl-mon-safe-deliver-on.json`
  - **`awdl=0` 回退基线镜像（Not run on hardware，`boot-args` `884 / 1000 B`）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88q-awdl-mon-safe-deliver.img`（`210,915,328` B，SHA-256 `e943238d0cee980073009e3a3fd40140521c034404c16209c0f025654d4190ce`）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88q-awdl-mon-safe-deliver.img`（`209,715,200` B，SHA-256 `fee915446c27815a0f49c7b36b1e33960b9c97f1b28421132ea57b537ff479c5`）
    - 溯源：`UniXNU/out/provenance/cd88q-awdl-mon-safe-deliver.json`

- **下一步行动计划（`cd88r`：打通 WCN7850 持续 `MO` MPDU 载荷 DMA，完成双向 AirDrop 闭环）**：
  1. **对齐上游 Linux `dp_htt.c:1153–1223` 的 WCN7850 监控载荷环配置 + 按需启用 `MONITOR` vdev / RX filter**：
     - 检查 `ath12k_dp_tx_htt_rx_monitor_mode_ring_config()`（`dp_htt.c:1143`）：在 WCN7850（`!rxdma1_enable && rx_mac_buf_ring`）上，`dp->rx_mac_buf_ring[i]`（`HAL_RXDMA_BUF`）要将 `MO` 帧写入 `rxdma_err_dst_ring[0]`，其 `rx_filter` 需包含 `HTT_RX_MON_FILTER_TLV_FLAGS_MON_DEST_RING`（尤其 `HTT_RX_FILTER_TLV_FLAGS_MSDU_START | HTT_RX_FILTER_TLV_FLAGS_PPDU_START | HTT_RX_FILTER_TLV_FLAGS_PACKET | HTT_RX_FILTER_TLV_FLAGS_MPDU_END`）并置 `drop_threshold_valid=true`、`enable_rx_tlv_offset=true`（注意同时验证不破坏 `en0` REO `offset_valid` 路径；若 `rx_mac_buf_ring` 与 `en0` REO 的 `offset_valid` 互斥，则采用伴随 `P2P_DEVICE` 的轻量 `WMI_VDEV_TYPE_MONITOR` vdev 或通过 `WMI_PDEV_PARAM_RX_FILTER` / 自有 BSSID `00:25:00:FF:94:73` 关联过滤让固件将 AWDL Action/Data 帧按 `MD`/`FP` 送入 `WMI_MGMT_RX` / `reo_except_ring`！）。
     - **关键捷径提示**：除了监控环外，WCN7850 之所以把对端 AWDL 帧判为 `MO`（Monitor Other），是因为 `P2P_DEVICE` 扫描 vdev 未设置 `BSSID = 00:25:00:FF:94:73`！若在 AWDL ROC/vdev 上通过 `wmi_vdev_install_key` / `WMI_VDEV_PARAM` 或 IBSS/OCB/AP-monitor BSSID 过滤器登记 `00:25:00:FF:94:73`（或对 `HAL_RXDMA_BUF` 补齐 `MON_DEST_RING` 所需 `MSDU_START | PACKET` 标志且保留 `offset_valid=true`），对端 AWDL Action/Data 帧即可持续进入主机而零影响 `en0`！
  2. **同步排查 `comp_ppduid` 双 MAC 卡头**：在 `ath12k_wifi7_dp_rx_mon_dest_process()` 中导出 `dest_mon_not_reaped` / `dest_mon_stuck` 计数到 `awdl: st`，确认 `mo_mpdu=0` 是 `rxdma_err_dst_ring[0]` 为空还是被跨 MAC `ppdu_id` 挡在环头（若是后者，在 `PPDU_DONE` 内对 `!ar->monitor_started` 放宽 `comp_ppduid` 窗口即可在不碰在途 DMA 的前提下解阻）。
  3. **验收标准**：上板后 `awdl: st` 中 `mo=<ppdu>/<mpdu>` 的 `<mpdu>` 与 `rx_psf`/`rx_mif` 持续增长、`p >= 1` 稳定保持不掉线，本机 Mac 侧 `<TABLET_AWDL_MAC>` 通过 `Waiting set routable` 进入 routable，Finder 双向显示隔空投送头像并完成文件互传，同时复核主动 AirPlay 投屏零回归。

### 0.0 历史中间构建记录：`cd88m-awdl-tx-spin-fix`（2026-12-05 00:23 构建，已被 `cd88n`–`cd88q` 迭代取代）
- **定位**：在完整继承 `cd88l`（**主动 AirPlay 投屏平板 → MacBook Air 已在 `cd88l` `awdl=0` 上板实测 PASS**，连续 53.4 s 画面自动同步、`0` 次 `swap_end e00002c2`）与 `cd89c` 电源/充电修复及本地 6 份 CoreFP `.so` 基础上，一次性修复 `cd88l-on`（`awdl=1`）上板实测暴露的全部 3 项 WCN7850 AWDL/Wi-Fi 缺陷：
  1. **P0 — `failed to find arvif link id 15 for frame transmission`（AirDrop 100% 丢包）**：`ath12k_mac_find_link_id_by_ar()` 在 `!ahvif->links_map` 时将 `P2P_DEVICE` ROC 扫描 vdev 分配在 `link[0]`，而 `ath12k_wifi7_mac_op_tx()` 硬编码查 `ATH12K_FIRST_SCAN_LINK (15)` 导致全部 PSF/MIF/Action/mDNS 发包被丢弃；现改为 `P2P_DEVICE` 分配至 `link[15]` 并在 `wifi7/hw.c` 增加兜底。
  2. **P0 — `worker active-permille 988` / `1656632 rounds` / `yields 14895`（100% CPU 永久空转）**：`awdl_apply_config_if_needed()` 在 `!cfg.enable` 时未清除 `g_awdl_cfg.sleep_quiesced`，叠加 `nw_mainline_poll()` 用包含 AWDL pending 的 `nw_mainline_pending()` 触发 `transmit_work`，导致休眠/`POWER=0` 后 Wi-Fi worker 线程永久空转；现无条件清除 `sleep_quiesced` 并将 `nw_mainline_poll()`/`nw_mainline_shutdown()` 收敛到仅判断 STA `tx_count != 0` 的 `nw_mainline_tx_pending()`。
  3. **P0 — 30% worker 阻塞、`rx reo err 0→313` 与信道饥饿**：`ath12k_scan_vdev_clean_work()` 在 AWDL 活跃期间保留热态 `P2P_DEVICE` 扫描 vdev（停止/休眠时由 `remove_interface` 回收），消除每次 ROC ~15 条同步 WMI/HTT 建删抖动；WCN7850 混杂 `MD/MO` 数据 RXDMA 过滤改为仅在 `peer_count > 0` 时开启；`rdev_mgmt_tx()` 后立即 `wiphy_work_flush()` 推送发包；空闲发现采用 56 ms 驻留 + 128 ms 间隔 + 跨信道公平轮询（STA 连接下 escalated 保留 32 ms 最小返回间隙）；新增 `nw_awdl_mgmt_tx_compl_hook()` 与每 30 s 一条 `awdl: stat ...` 诊断行（覆盖 ROC、WMI 发包完成状态、PSF/MIF/Data 收发及管理帧/Action/Apple 厂商帧计数）。
- **共享产物**（复用 `10.32 GiB` UEFI `boot-bigwin-m60-12g-v2.img` `ede749b45b7556d0…` / 嵌入式 v4 kernel `472370e2…`）：
  - 内核：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/kernel/kernel.macho`（`143,966,208` B，SHA-256 `b5adf651c5440124354c7a41149e9cede2fdc7f17c91e49452dd10d96a8a905c`；双载荷内封签一致 `abdff84075fa7dcb0286a4969fe2252730783870be4eadac7da44ff0d0fc2f1d`）
- **`awdl=1` 变体（优先上机验证双向 AirDrop + Wi-Fi 稳定，`boot-args` `891 / 1000 B`）**：
  - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88m-awdl-tx-spin-fix-on.img`（`210,915,328` B，SHA-256 `7955a823cd2ad7e5a6ea963ddfa17cf980c297d0bb1840f02a8cdebc7f6ad52f`）
  - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88m-awdl-tx-spin-fix-on.img`（`209,715,200` B，SHA-256 `b7a3af91518d9f608fe89b18c2fcc42e97bddaaa30a98c7b0f13dc7de67bf29f`）
  - 溯源：`UniXNU/out/provenance/cd88m-awdl-tx-spin-fix-on.json`；构建日志：`UniXNU/out/build-logs/cd88m-awdl-tx-spin-fix-on.log`
- **默认基线变体（`awdl=0`，`boot-args` `884 / 1000 B`）**：
  - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88m-awdl-tx-spin-fix.img`（`210,915,328` B，SHA-256 `e6bc7b7a1d23f769b9adda582b248879401f4c84c920ce2140259cf73ecd353f`）
  - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88m-awdl-tx-spin-fix.img`（`209,715,200` B，SHA-256 `bb8c8e0e365de880355928168a7d310963b13f718a1e54120290ecac8783a5cb`）
  - 溯源：`UniXNU/out/provenance/cd88m-awdl-tx-spin-fix.json`；构建日志：`UniXNU/out/build-logs/cd88m-awdl-tx-spin-fix.log`
- **整合基线提交**：`Ath12kWifi @ fd66e94`、`UniXNU-sheng @ 930f76a`、`UniXNU @ 4a107e0`（`GopFramebuffer @ 1384191`）；其余子模块同 `cd88l`。
- **主机验证与离线全量审计（ALL PASS，Not run on hardware）**：
  - `Ath12kWifi` 5/5 ASan/UBSan（`test-awdl-proto.py` 280 项 + `patch --fuzz=0` + 5 文件语法检查、`test-p2p-awdl.py` 731 断言、`test-mainline-runtime.py` 含 Bug 2A/2B/3B/3D 回归零泄漏、`test-cfg80211-control.py`、`test-buffers.py`）、`UniXNU-sheng`（`check-wifi-awdl-host.py` 1,555 项、`check-ath12k-exports.py` 35/35、`check-log-formats.py` 119/119）、`check-mainline-link.py`（`128 objects; 13 XNU imports; 0 missing; 0 duplicate`）全部通过。
  - `com.apple.kernel` 非代码 `__TEXT` 共 **`1,934,153 B`**（`0x1d8349`，上限 `0x1db000`，余量 **`11,447 B`**）；双变体 `bootimg-contents.py --payload` 逐字节校验通过，`boot-args` 精确仅差 `['awdl=1']`（`884` vs `891 / 1000 B`，`theme="oc-like"`），`NGPUADD2`（`37,659,080` B，6/6 本地 CoreFP `.so`）与 `kernel.macho.trustcache`（`451,772` B，等于 `owner-trust.bundle`）双变体逐字节一致，`_nwk_nw_awdl_mgmt_tx_compl_hook` / `awdl: stat` / `_native_stock_audio` / `cd89c` 符号与字符串均已核验；OS DMG 已干净卸载。
- **下一步上板实机验收（须先获用户当次明确同意后执行 `fastboot boot`）**：
  - 优先上板验证 `awdl=1`：`fastboot boot UniXNU/out/flash/boot-v4-payload.bigwin-cd88m-awdl-tx-spin-fix-on.img`。
  - 重点检查：① `sysctl -n kern.unixnu_wifi_log` 中零 `failed to find arvif link id 15`，`awdl: stat` 显示 `tx` 固件完成成功（`st=0`）及收到周围 Apple 管理帧；② 息屏/休眠唤醒或 `awdl0` 启停后 `worker active-permille` 恢复低占用且 `en0` 不断流、`rx reo err` 在零 peer 期间保持 `0`；③ 平板 ↔ MacBook Air 双向 AirDrop 互相发现并可发起传输。

### 0.0 前序实机阶段性验证：`cd88l-airplay-awdl-airdrop` 与 `cd88l-airplay-awdl-airdrop-on`（2026-12-04 19:49 构建，**主动 AirPlay 投屏实机 PASS**，`awdl=1` 定位 3 项根因并由 `cd88m` 取代）
- **实机验证结论**：
  - **`cd88l`（`awdl=0`）主动 AirPlay 投屏（平板 → MacBook Air）— 实机 PASS**：用户确认主屏不再卡死且画面自动同步；SSH 实测抓到两段干净 `APEndpointStreamScreen` 会话（含 53.4 s 连续 `Display 2 add clone 1`），**`0`** 次 `swap_end` / `e00002c2` / `verify_swap` 报错，`en0` 5 GHz 正常连接且零卡顿。
  - **`cd88l-on`（`awdl=1`）控制面验证 PASS + 定位 3 项底层的根因**：`awdl0: status: active`、`wifip2pd` 0 重试启用 AWDL、零 60 Hz 事件风暴、`mDNSResponder` 正常经 `awdl0` 发包；同时通过 live 日志与控制台截图抓到 `link id 15` 丢包、`sleep_quiesced` + `transmit_work` 98.8% CPU 空转及 vdev 建删/`rx reo err` 抖动，已在 `cd88m` 全部修复。
- **定位**：在完整继承 `cd89c-power-charge-fix`（`cb7cb1b` 电源键短按休眠 + `2ac1a6b` SM8550 `XM_PROP_SMART_CHG (0x70)` 硬件旁路充停与 `ChargerData` + Mode B 原厂 Dolby DAP 音频 + `legacy-hw-color=1` + 17 阶背光）与本地 6 份 CoreFP `.so` 基础上，针对 `cd88k-on` 上板实测暴露的 2 项核心阻塞（① 主动 AirPlay 投屏镜像时平板主机画面完全卡死且从机 Mac 播 4 帧后停更/Wi-Fi 失速，② 双向 AirDrop 仍无法发现）一次性闭环修复；详见实施计划 [`docs/superpowers/plans/2026-12-04-cd88l-airplay-mirror-awdl-airdrop-plan.md`](docs/superpowers/plans/2026-12-04-cd88l-airplay-mirror-awdl-airdrop-plan.md)。
  - **上游查重记录**：开发前已查过 `UniXNU/*`（含 `GopFramebuffer`、`UniXNU-sheng`、`Ath12kWifi`、`NativeMetal`、`LLM-Docs`）、`CrossDarwin/*`、`rponeawa/*`——查过，没有针对缩放镜像 `swap_end`、`slot_freq` 60 Hz 风暴、`PEER_TRAFFIC +0xa8` 与 `26C5035r` AWDL `0x12`/`0x30` 桥接的现成修复。
  - **共享产物**（复用 `10.32 GiB` UEFI `boot-bigwin-m60-12g-v2.img` `ede749b45b7556d0…` / 嵌入式 v4 kernel `472370e2…`）：
    - 内核：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/kernel/kernel.macho`（`143,966,208` B，SHA-256 `c7ae93174d0da553b679578f1e9d912195d83d2dc884bb4800e799ce5cd63d53`；双载荷内封签一致 `f8c7bbc8a7d2668161f42a68ae2c0955631ff41bffd0d5b5ce73d5a9bc0d5abc`）
  - **`awdl=1` 变体（优先实测 AirDrop + AirPlay 双向，`boot-args` `891 / 1000 B`）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88l-airplay-awdl-airdrop-on.img`（`210,915,328` B，SHA-256 `778188297d6e1f38c78f5518286bd2ccf86ebc4bc029878da922ef3ac4eae28c`）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88l-airplay-awdl-airdrop-on.img`（`209,715,200` B，SHA-256 `bd3a7e8f5dc28c519d2be6fc91334d2bee799d810b940619722e43bcb8f3dc12`）
    - 溯源：`UniXNU/out/provenance/cd88l-airplay-awdl-airdrop-on.json`；构建日志：`UniXNU/out/build-logs/cd88l-airplay-awdl-airdrop-on.log`
  - **默认基线变体（`awdl=0`，隔离验证 AirPlay 镜像不卡死，`boot-args` `884 / 1000 B`）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88l-airplay-awdl-airdrop.img`（`210,915,328` B，SHA-256 `fe82d9f9f9749bdb8c70ff30a32b9a117e60b51964e62752c696a2722c48ddb5`）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88l-airplay-awdl-airdrop.img`（`209,715,200` B，SHA-256 `147c3c8ceceeba1ccb1d70096a85b16a41a79c0141be6f0f5b888edba0595354`）
    - 溯源：`UniXNU/out/provenance/cd88l-airplay-awdl-airdrop.json`；构建日志：`UniXNU/out/build-logs/cd88l-airplay-awdl-airdrop.log`
  - **整合基线提交**：
    - `UniXNU @ 4a107e0`（升级 `drivers/GopFramebuffer` 指针至 `1384191`）
    - `GopFramebuffer @ 1384191`（`NativeLegacyDisplay` 支持已校验的单层缩放/黑边镜像 swap，彻底消除 AirPlay 镜像时 Display 1 `swap_end 0xe00002c2` 卡死）
    - `UniXNU-sheng @ 32c3df2`（在 `cd89c` `2ac1a6b` 之上新增 `128002b`、`9ae1902` 及子模块升级 `32c3df2 -> Ath12kWifi @ 3548fa1`）
    - `Ath12kWifi @ 3548fa1`（在 `17e0ae8` 之上新增 `2c3ca00` + `3548fa1`）
    - 其余子模块与仓库：`AppleKeyStoreState @ 9de5dbd`、`Adreno740 @ 95f6fa7`、`DarwinBoot @ 2f804f7`、`QcaBluetooth @ 34db3ae`、`ShengHidInput @ 06d783c`、`NativeMetal @ 79eea6e`、`uefi-sheng @ 1f116c58`。
- **`cd88k-on` 实机观测与根因修复（3 条并行轨道，全部经独立审计 PASS）**：
  1. **Track 1（主动 AirPlay 投屏平板主机卡死 — `GopFramebuffer @ 1384191` / `UniXNU @ 4a107e0`）**：
     - 实机诊断：AirPlay 镜像开启后，虚拟显示 `Display 2` 克隆至主屏 `Display 1`（`3048×2032`）并切换至 `Mode 37 [1920×1080]`，导致 `NativeLegacyDisplay::validateSwap()` 拒绝非全屏尺寸的缩放/黑边请求（`srcRect 1920×1080 -> dstRect (0,159,3048,1714)`），连续返回 **`949× display 1 swap_end returned error e00002c2`**，平板主屏彻底卡死。
     - 修复：反汇编 `26C5035r` `IOMobileFramebufferLegacy::swap_submit` 确认请求结构布局；完整保留原生 1:1 全屏 DPU 直扫快路径与 3 级管线不动，在 `NativeLegacyRequest.h` / `NativeLegacyDisplay.cpp` 补充单层缩放/黑边 swap 验证（4 B/px BGRA/`&BGA` 与 8 B/px `RGhA` 边界防溢出检查）、`tryStageNext()` 跳过 `!nativeFull`、`kickOnce()` 等待 GPU fence 后退回 `directToBoot()` 并使用 32.32 DDA + 严格 32 位对齐 `volatile uint32_t *`（`str w`）清黑边与缩放绘制再安全 retire；保留 `colorRemapMode=0` 与 `legacy-hw-color=1`。
  2. **Track 2（AirPlay 投屏从机卡帧/Wi-Fi 失速 & AirDrop 底层帧/ROC 协议 — `Ath12kWifi @ 2c3ca00` + `3548fa1` / `UniXNU-sheng @ 32c3df2`）**：
     - 消除 `nw_awdl_bridge.c` 中 60 Hz `slot_freq` 触发的 `AWDL_SYNC_STATE` 事件风暴（静默更新 `last_slot_freq`，仅在 `enabled`/`is_master`/`peer_count` 变更时上报）；修复 `hw_roc_start_ms` 计时起点（在 `rdev_remain_on_channel()` 返回后及 `awdl_hw_on_roc_ready()` 刷新）与单射频 STA 高吞吐 ROC 公平性。
     - 对齐 `26C5035r` `IO80211AWDLPeer` 协议：`NW_AWDL_TLV_CHANSEQ` 由错误值 `0x02u` 改为 **`0x12u`**（`enc=3`），支持 `0x01`/`0x02` ServiceRequest/Response、`0x04` SyncParams、`0x05` Election v1、`0x18` Election v2、`0x06` ServiceParams；扩展 `nw_abi.h`（`action_rx` 锁外回调且过滤自回环、`nw_wifi_awdl_tx_action` 8 槽堆队列 + `rt->tx_kick` 一次性唤醒防空转、`nw_wifi_awdl_set_service_tlvs` ≤512 B 堆镜像，零静态 `.bss` 增长且 init 释放旧缓存）。
  3. **Track 3（`PEER_TRAFFIC` 偏移、基础设施 AirPlay 抑制与 `wifip2pd` 双向 AirDrop 桥接 — `UniXNU-sheng @ 128002b` + `9ae1902`）**：
     - 反汇编 `26C5035r` `IO80211Family` 证实 `PEER_TRAFFIC_REGISTRATION (164)` 的 `active` 字段在 **`+0xa8`**（原读 `+0x90` 实为 `desired_latency`）；改用 16 槽去重表分类 `INFRA_SUPPRESS`（`Active AirPlay over Infrastructure`、`AirPlay Sink Mode`、`Media Playing` 等）、`EXPLICIT_AWDL`（`airdrop`/`sidecar`/`rapport`）与 `OPPORTUNISTIC`，基础设施 AirPlay 期间压制机会性 AWDL 并在 `SYNC_ENABLED(0)` 时通过 `preserve_infra = 1` 保留抑制态（休眠仍全清）。
     - 修正 `26C5035r` Apple80211 AWDL IOCTL 号（`119`/`120`/`149`/`151`/`225`/`229`/`342`/`389`/`395`/`416`/`432`/`495`/`496`/`503`，解除 `389`/`395` NAN 误拒）；实现 `sheng_awdl_build_af_rx_event()`（精确 `0x48` 字节 `apple80211_act_frm_hdr` + `0x7f 00 17 f2 08` 载荷）经 `onAwdlActionRx` → `0x30 (48)` 推送 `awdl0` IOUC 环直达 `wifip2pd`，并对接 `nw_wifi_awdl_tx_action` / `nw_wifi_awdl_set_service_tlvs`；`WifiNet.cpp` 补齐 `en0` `503` 与 `548 B` `event[9]`（`join_addr[6]`）。
- **主机验证与离线全量审计（ALL PASS，**Not run on hardware**）**：
  - 主机套件与交叉编译：`GopFramebuffer/Test` **9/9** ASan/UBSan `-Werror`（含新增 `check-scaled-swap.py` `Mode 37 1920×1080 -> (0,159,3048,1714)` 像素校验）、`Ath12kWifi` **5/5**（`test-awdl-proto.py` 280 项、`test-p2p-awdl.py` 731 断言、`test-cfg80211-control.py`、`test-mainline-runtime.py` `allocations=977 frees=977`、`test-buffers.py` `live DMA: 0`）、`UniXNU-sheng` **7/7**（`check-wifi-awdl-host.py` 1,555 项、`check-ath12k-exports.py` 35/35、`check-wifi-rx.py`、`check-wifi-association.py`、`check-power-policy-host.py`、`check-battery-host.py`、`check-log-formats.py` 119/119）、`UniXNU/tests/build` **59/59**、`UniXNU/tests/macos` **80/80**、`check-mainline-link.py`（`128 objects; 13 XNU imports; 0 missing; 0 duplicate`）全绿。
  - 硬核离线双镜像审计（基于实打包双 payload 与双 v4 启动镜像，双变体 100% PASS）：
    - `bootimg-contents.py --payload` 逐字节校验 UEFI（`472370e2…`）与双 payload（`147c3c8c…` / `bd3a7e8f…`）；`EFI/UniXNU/unixnu.toml`（`theme="oc-like"`）精确差分仅 `['awdl=1']`（`884` vs `891 / 1000 B`）。
    - `com.apple.kernel` 非代码 `__TEXT` 节区总计 **`1,934,060 B`**（`0x1d82ec`，上限 `0x1db000 = 1,945,600 B`，余量 **`11,540 B`**，较 `cd89c` 净省 **`+158 B`**）；`kernel.json` `missing=0 / stubbed=0 / mapping_complete=True`；关键内核符号与 Mode B `_native_stock_audio`（`ShengStockAudioData.o` `__TEXT=0 B` / `__DATA_CONST,__const=115,392 B`）及 `cd89c` 电源/充电修复完整保留。
    - 双变体 `NGPUADD2` 逐字节一致（**416** 项，`37,659,080` B，SHA-256 `a654957f…`），`kernel.macho.trustcache`（`451,772` B，4 表 `18,819` 项 / `18,816` 唯一 CDHash）与 `owner-trust.bundle` 逐字节一致：**20/20** addon Mach-O CDHash 全中（**`missing=0`**），6/6 本地 CoreFP `.so` + 7 固件 ELF（**0** 意外非固件 ELF），`unixnu-corefp-helper` 纯 `arm64`（0 PAC + 双 JIT entitlements，`06698165…`），`sheng-power-bridge` `arm64e` 无 `__mod_init_func`（`ea232f28…`），`com.apple.airplay.plist`（3 键，`0o644`）与 `com.apple.coremedia.plist`（6 键，`0o644`）完整；OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载，9 份本地根策略文件未变动。
- **下一步上板实机验收（须先获用户当次明确同意后执行 `fastboot boot`）**：
  - 优先上板验证 `awdl=1`：`fastboot boot UniXNU/out/flash/boot-v4-payload.bigwin-cd88l-airplay-awdl-airdrop-on.img`（如需隔离 AWDL 单独验证主动投屏主机显示，可用 `awdl=0` 回退镜像：`fastboot boot UniXNU/out/flash/boot-v4-payload.bigwin-cd88l-airplay-awdl-airdrop.img`）。
  - 验收项：① **主动 AirPlay 投屏（平板 → MacBook Air）**：主屏平滑显示无卡死（零 `swap_end e00002c2`），从机画面持续刷新不停帧且 Wi-Fi 不断流；② **被动 AirPlay 投屏（MacBook Air → 平板）**：保持 `cd88k-on` 既有正常 4:2:0 出画；③ **双向 AirDrop**：平板 ↔ iPhone/Mac 互相发现且可发起传输（`awdl0` `active`、零 60 Hz 事件风暴、Action Frame `0x30` 收发正常）；④ **复核 `cd89c` 回归**：短按电源键休眠唤醒与 80% `XM_PROP_SMART_CHG` 硬件旁路充停持续正常。

### 0.1 最新实机验证通过构建：`cd89c-power-charge-fix`（2026-12-04 14:36 构建，**已上板实测通过**）
- **实机验证结论（`fastboot boot UniXNU/out/flash/boot-v4-payload.bigwin-cd89c-power-charge-fix.img`，`current-slot=a` / `slot-retry-count:a=5`，实机 `bootsessionuuid=14302751-6294-4D74-BAD6-948923F7A65E`、`hw.memsize=11075764224`）**：
  - **电源键短按休眠恢复 — 实机 PASS**：`kern.unixnu_pm_settings` 确认 `mask=0x1000b`（bit 0 = 1，`cb=8`）；用户实机轻按电源键即刻进入深度睡眠（SSH 随之超时断开）并正常唤醒恢复。
  - **小米 90 W MiPPS 快充头 + `XM_PROP_SMART_CHG (0x70)` 80% 真硬件旁路 — 实机 PASS**：执行 `sudo sysctl -w kern.unixnu_charge_limit=80` 后，内核仅 1 条干净日志 `sheng battery: smart_chg nav 80% rb=0x2`（零重试、零故障、零 4 Hz 震荡）；插入 90 W 小米 MiPPS 快充头（`w=90`, `svid=2717`, `apdo=90`, `attach=1`, `state=16`, `errors=0`）后，`charger: on=1` 保持在线（`ExternalConnected=Yes`、自动切 `AC Power` 并退出低电量模式 `mode=0`），适配器直供整机 `4.49 V / 2.79 A`（~12.5 W），充电芯片 **`fcc = 0 mA`**、双电荷泵 **`bus_current = 0 / 0 mA`**、电池净电流仅 **`-73 mA`**，`auth = 25501f14`（`BmSmartChg` 硬件回读 `0x2`、`nav` 模式、`fault=0`、`BmInputSuspend=0`）。
  - **macOS `ChargerData` / `powerd` 零报错 — 实机 PASS**：`pmset -g batt` 为 `97%; AC attached; not charging`，`ioreg ShengBattery` 显示 `IsCharging = No`、`ExternalChargeCapable = No`、`ExternalConnected = Yes`、`ChargerData = {"NotChargingReason"=4194304,"SlowChargingReason"=0,"IsCharging"=0}`；`powerd` 的 `Invalid notChargingReason` 刷屏报错完全清零（`0` 条）。
  - **待择机补测（非阻塞）**：`sudo sysctl -w kern.unixnu_charge_limit=0` 两段关闭恢复快充实机复核、Mode B 原厂 Dolby DAP 扬声器听感实测，以及 `cd88k`（`awdl=1`）的 AirPlay 4:2:0 / AirDrop 验收。
- **定位**：针对 `cd89b-hw-interaction-hotfix` 上板实测暴露的 2 项问题——① 电源键短按（`<350 ms`）未触发休眠（`ShengPowerPolicy` 注册 `Sleep On Power Button` 被便携 Mac `powerd` 清零导致 `ButtonProbe` 停用 420 ms 拉伸）与 ② 可选充停写 `BmInputSuspend (0x2a)` 触发 4 Hz 断电震荡 + `powerd` 缺 `ChargerData` / `ExternalChargeCapable`——做彻底修复，并完整继承 `cd89b`（`legacy-hw-color=1`、温控仅 `TRAPPING/SLEEPING` + 10 s 保持、17 阶 MacBook 背光、`sheng-power-bridge`、Mode B 原厂 Dolby DAP + 6 功放 HALO DSP 音频）与 `cd88k` 内核/Wi-Fi/AWDL 修复（`UniXNU-sheng @ 55912a3`、`Ath12kWifi @ 17e0ae8`，默认 `awdl=0`，零第三方 CoreFP ELF；复用 `10.32 GiB` UEFI `boot-bigwin-m60-12g-v2.img` `ede749b45b7556d0…` / 嵌入式 v4 kernel `472370e2…`）：
  - **启动镜像（默认 `awdl=0`，`boot-args` `884 / 1000 B`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd89c-power-charge-fix.img`（`210,915,328` B，SHA-256 `b28e948e2c43b653bfc4a9c5372665a0bbe4ab902085f98d71499aee6b45d2d8`）
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd89c-power-charge-fix.img`（`209,715,200` B，SHA-256 `78b2916fbc8387e18b270c0e47a2ba028eb9209424f68c288cbcdea3327b62ad`）
  - **内核**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/kernel/kernel.macho`（`143,949,824` B，SHA-256 `f1cf968f202da27b68e78671c24e15f5ce21311b43f5616995d6f2d7470b6432`；payload 封签后 `bd2251aaf1fe5b4df052654fa8047540acf5a83b21985de164293b505a2bbc22`）
  - **溯源**：`UniXNU/out/provenance/cd89c-power-charge-fix.json`（同步镜像至 `/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/provenance/cd89c-power-charge-fix.json`）；**构建日志**：`UniXNU/out/build-logs/cd89c-power-charge-fix.log`
  - **整合基线提交**：
    - `UniXNU-sheng @ 2ac1a6b`（在 `55912a3` 之上新增 2 个原子提交：`cb7cb1b` 移除 `Sleep On Power Button` 注册并恢复 `ButtonProbe` 无条件 420 ms 短按拉伸、`2ac1a6b` 可选充停切换至 SM8550 硬件旁路 `XM_PROP_SMART_CHG (0x70)` 并发布 `ChargerData` / 门控 `ExternalChargeCapable`）
    - `UniXNU @ ada8cd4`、`GopFramebuffer @ 5fbe9d1`、`Ath12kWifi @ 17e0ae8`、`AppleKeyStoreState @ 9de5dbd`、`Adreno740 @ 95f6fa7`、`DarwinBoot @ 2f804f7`、`QcaBluetooth @ 34db3ae`、`ShengHidInput @ 06d783c`、`NativeMetal @ 79eea6e`、`uefi-sheng @ 1f116c58`。
- **相对 `cd89b` 新增 2 项精准修复**：
  1. **电源键短按休眠恢复（`UniXNU-sheng @ cb7cb1b`）**：
     - `package/ShengPowerPolicy.cpp` 从 `kEntries[]` 移除 `{kIOPMSettingSleepOnPowerButtonKey, SHENG_PM_BIT_SLEEP_ON_PWR_BTN}`（保留其余 5 项设置；`__DATA_CONST,__const` 精确 `140 B = 5 × 28 B`），避免便携 Mac（`Mac17,11`）上 `powerd` 向 `IOPMrootDomain` 下发 `0` 清掉 bit 0（便携 macOS 由 `loginwindow` 直接管理 `PBSleepsMachine`）；`ShengPowerPolicy.h` 默认掩码保留 bit 0 不变。
     - `package/ButtonProbe.cpp` 恢复上游 `285ddf9` 行为：macOS 下无条件将短按电源键拉伸至 420 ms（移除 `sheng_power_should_hold_power_btn` 门控与 `#include "ShengPowerPolicy.h"`），消除 `<350 ms` 被 `loginwindow` 丢弃的回归。
  2. **SM8550 硬件旁路充停 `XM_PROP_SMART_CHG (0x70)` + macOS `ChargerData`（`UniXNU-sheng @ 2ac1a6b`）**：
     - `package/ShengBattmgr.{h,c}` 保持 `BmInputSuspend (0x2a)` 严格只读（绝不写入，彻底杜绝 VBUS 断电与 4 Hz 插拔震荡），改用小米 SM8550 ADSP 硬件旁路属性 `SHENG_BATTMGR_SMART_CHG (0x70)`：新增快速轮询字段 `BmSmartChg`（`BmFields == 35 <= 64`）；默认 `0` 零写入；`60..95%` 先写 NAV `(limit << 16) | 0x03`，按归一化非零回读校验（`rb != 0`，如 `2`），若 NAV 回读 `0` 自动回退一次至 GLOBAL `(limit << 16) | 0x11`；关闭采用两阶段清理（先写 `0x02`/`0x10`，若回读仍非零自动补写 `0x00` 校验归零）；拔插线**不清 `0x70`** 避免震荡（仅当带电期间 ADSP 复位 `BmSmartChg == 0` 时有界重放一次）；支持在途阈值更新（`suspend_in_flight_val`）、有界重试与失败安全清理；`sheng_battmgr_snapshot()` 计算 `bypass_holding`（`s->charge_inhibited`，若实测充电电流 `> 150 mA` 则诚实报告 `charging = 1`）。
     - `package/ShengBattery.cpp` 保持 `native_charger_stats[16]` ABI 尺寸不变，将 `BmSmartChg` 状态/有效位、`charge_limit_pct`、激活/故障位、`smart_chg_mode` 及回读低 4 位无符号打包进 `native_charger_stats[13]`；在 `publish()` 中门控 `setExternalChargeCapable(s.external && !s.charge_inhibited)` 并发布 `"ChargerData"`（`IsCharging`、`NotChargingReason`：`0x400000u` 充停旁路 / `0x1u` 其余未充 / `0u` 充电或拔线、`SlowChargingReason = 0u`）；`syncChargeLimit()` 精简字面量 `IOLog`（`nav`/`global`/`off`、`%u%%`、`rb=0x%x`），静态串入 `__DATA_CONST,__const`。
- **主机验证与离线全量审计（ALL PASS）**：
  - 主机套件：`check-power-policy-host.py`（`8,440` pure-C + `44` C++）、`check-battery-host.py`（`16,073` 项 + `25` 条 `ShengBattery.cpp` 契约检查 + 禁止写 `0x2a` 检查）、`check-sheng-sleep-host.py`（`467 + 6` 项）、`check-log-formats.py`（`119` 条 `IOLog` 全字面量）、`check-stock-build-host.py`、`check-led-host.py`（`86` 项）、`check-lid-clamshell-host.py`（`71` 项）、`check-backlight-curve-host.py`（macOS `393,628` 项 + iPadOS/unset 各 `129,809` 项）、`check-thermal-level-host.py`（C11 + 生产 C++ 10 s hold）、`check-charger-auth-host.py`、`check-audio-stock-host.py`（`321 + 59,547` 项）、`check-pen-port-host.py` 全绿。
  - 硬核离线镜像审计（基于实打包 `payload.cd89c-power-charge-fix.img` 与 `boot-v4-payload.bigwin-cd89c-power-charge-fix.img`）：
    - `bootimg-contents.py` 逐字节校验 UEFI（`472370e2…`）与 payload（`78b2916f…`，`signature=0`）；`EFI/UniXNU/unixnu.toml` `boot-args` **`884 / 1000 B`**（`awdl=0`）。
    - XNU `__PRELINK_TEXT` 非代码 `__TEXT` 节区总计 **`1,934,218 B`**（`0x1d838a`，上限 `0x1db000 = 1,945,600 B`，余量 **`11,382 B`**，较 `cd89b` 净省 `+49 B`）。
    - 新编对象与双 `kernel.macho` 二进制实证：`ShengPowerPolicy.o`（`14:35:24`）确认无 `"Sleep On Power Button"` 且 5 项 PMSetting 键位于 `__DATA_CONST`（`140 B`）；`ButtonProbe.o`（`14:35:17`）零引用 `sheng_power_should_hold_power_btn` / `sheng_pm_settings_mask`；`ShengBattmgr.o`（`14:35:29`）反汇编含 `#0x70`；`ShengBattery.late.o`（`14:35:28`）与未封签/封签 `kernel.macho` 均含 `sheng battery: smart_chg %s %u%% rb=0x%x`、`sheng battery: smart_chg %u%% fault res=%d rb=0x%x`、`ChargerData`、`NotChargingReason`、`SlowChargingReason`，旧串 `charge limit %u%% %s charging` 已移除；18 项关键内核符号全量核验。
    - Mode B `_native_stock_audio`（VA `0xfffffff007ed94d0`，偏移 `0xed54d0`）+ `LC_DYLD_CHAINED_FIXUPS`（`ptr_fmt=8`，`479,538` 项）：`available=1`、`dap_iid=0x4615`、4 子图 `[0xb0000002, 0xb0000008, 0xb000001c, 0xb0000001]`、`graph=2744 B`、`calibration=7224 B`、`enable=24 B`、55 固件段、182 控件（`ctrl[0]='HALO_STATE'`）、6 功放系数 `[326, 313, 327, 313, 326, 326]`、`manifest_sha256=21bd3e10…`；`ShengStockAudioData.o` 占 `__TEXT=0 B` / 可写 `__DATA=0 B` / `__DATA_CONST,__const=115,392 B`。
    - `NGPUADD2`（**409** 项，`17,321,272` B）与 `kernel.macho.trustcache`（`451,772` B，4 表 `18,819` 项 / `18,816` 唯一 CDHash，与 `owner-trust.bundle` 逐字节一致且通过 `ValidTrustCaches` 校验）：**20/20** addon Mach-O CDHash 全中（**`missing=0`**），**0** 非固件 ELF（仅 7 份固件 ELF）；`bin/sheng-power-bridge`（`arm64e`，`mod_init=False`，`ea232f28…`）、`ShengAudio.driver`（`arm64e`，`mod_init=False`，`61f3bb69…`）、`NativeAdrenoMetal`（`ab639912…`）、`bin/unixnu-corefp-helper`（纯 `arm64` + 双 JIT entitlements，`06698165…`）、`lib/libunixnu_ids_compat.dylib`（`fca88e52…`）及 `com.apple.airplay.plist` / `com.apple.coremedia.plist` / `org.unixnu.sheng-power-bridge.plist`（全 `0o644`）均完整；OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载（`hdiutil info` 确认零残留）；`UniXNU-sheng` 工作区仅余 9 份本地根策略文件与 `? drivers/Ath12kWifi`。

### 0.2 前序实机诊断构建：`cd88k-airplay-ids-awdl-corefp` 与 `cd88k-airplay-ids-awdl-corefp-on`（2026-12-04 13:57 构建，`-on` 已上板实测，由 `cd88l` 取代）
- **实机验证结论（`cd88k-on`）**：被动 AirPlay 投屏（Mac → 平板）已恢复正常出画；实测定位主动投屏主屏卡死（`949× display 1 swap_end e00002c2`）+ 从机 4 帧后停更与双向 AirDrop 无法发现，均已在 `cd88l` 闭环修复。
- **定位**：在完整继承 `cd89b-hw-interaction-hotfix`（`GopFramebuffer @ 5fbe9d1` `legacy-hw-color=1` 显示热修、`sheng-power-bridge`、温控仅 `TRAPPING/SLEEPING` + 10 s 保持、macOS 17 阶背光曲线与 Mode B 原厂 Dolby DAP 音频）基础上，一次性闭环修复 `cd88j`（`awdl=1`）上板实测暴露的全部 3 项关键问题——AirPlay 接收端 4:4:4 `-12910`、AirDrop 缺失 `IFEF_AWDL` 与 `awdl=1` 下 Wi-Fi 断流/无法回连（Bugs A/B/C/D），并打包本地 6 份 CoreFP `.so`（复用 `10.32 GiB` UEFI `boot-bigwin-m60-12g-v2.img` `ede749b45b7556d0…` / 嵌入式 v4 kernel `472370e2…`；共享内核 `kernel.macho` `143,949,824` B，SHA-256 `14c3ca3eb864802a23f68325a5d4ca873cc19ec45f8bd3159334ddcc6482e776`）：
  - **`awdl=1` 变体（优先实测，`boot-args` `891 / 1000 B`）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88k-airplay-ids-awdl-corefp-on.img`（`210,915,328` B，SHA-256 `65783cabf1fb29051f419aa7cea444da94c6c81fecd7eca6aeed8ad112e58bca`）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88k-airplay-ids-awdl-corefp-on.img`（`209,715,200` B，SHA-256 `b6c130963c9ede72165546923bcd0bb196fd6d99a2a3c925da5f8e0105dfe419`）
    - 溯源：`UniXNU/out/provenance/cd88k-airplay-ids-awdl-corefp-on.json`；构建日志：`UniXNU/out/build-logs/cd88k-airplay-ids-awdl-corefp-on.log`
  - **默认回退基线（`awdl=0`，`boot-args` `884 / 1000 B`）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88k-airplay-ids-awdl-corefp.img`（`210,915,328` B，SHA-256 `6465ebe24a6d65af077aa1551fe88b154b42451d2fbf8eb74208b87fa0ab3243`）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88k-airplay-ids-awdl-corefp.img`（`209,715,200` B，SHA-256 `03539fe002c71346d4e1e2e48706388cabf924d7d1751325efee80f40bf788ec`）
    - 溯源：`UniXNU/out/provenance/cd88k-airplay-ids-awdl-corefp.json`；构建日志：`UniXNU/out/build-logs/cd88k-airplay-ids-awdl-corefp.log`
  - **整合基线提交**：
    - `UniXNU @ ada8cd4`（含 `af9ad55` `AVConfBasedMirroringReceiverAllowAllDevices=false` + `ada8cd4` 同步 `GopFramebuffer @ 5fbe9d1` + `1c501c3` `sheng-power-bridge`）
    - `UniXNU-sheng @ 55912a3`（在 `cd89b` `14c7a3f` 与 `3406d79` `awdl0` `IFEF_AWDL` 之上新增 `584865d` macOS `AWDL_OPER_MODE` / 12 B `SYNC_ENABLED` 修复与 `55912a3` 升级 `drivers/Ath12kWifi` 指针）
    - `Ath12kWifi @ 17e0ae8`（ROC cancel UAF/leak 修复 + `P2P_DEVICE` STA/关机静默共存）
    - 其余子模块与仓库：`GopFramebuffer @ 5fbe9d1`、`AppleKeyStoreState @ 9de5dbd`、`Adreno740 @ 95f6fa7`、`DarwinBoot @ 2f804f7`、`QcaBluetooth @ 34db3ae`、`ShengHidInput @ 06d783c`、`NativeMetal @ 79eea6e`、`uefi-sheng @ 1f116c58`。
- **`cd88j`（`awdl=1`）实机观测与根因诊断（对应全部 5 个新增提交）**：
  1. **Track 2（`unixnu-corefp-helper`）— 实机 PASS**：在 `awdl=1` 下同样常驻稳定就绪、零新增崩溃。
  2. **Track 1（AirPlay 投屏接收端 4:4:4 `-12910`）— `UniXNU @ af9ad55`（已合入 `ada8cd4`）**：
     - 宿主机 MacBook Air `AirPlayXPCHelper` 与平板 `avconferenced` 持久化统一日志共同证实：发送端仍走 `AVConference` UDP 路径（`APEndpointStreamScreenUDP`），`VCHardwareSettingsMac` 在 macOS 上无条件通告 4 瓦片 `2204×368` `hvc1` 8-bit 4:4:4（`'444f'`，`SW:0` 强制硬解），而 `receiverSupports444=false` 仅作用于经典 TCP 路径，导致 `QcomIris` `VtHost` 返回 `-12910`（`8,571× VideoPlayer_DecodeFrame failed 80040011`，0 帧出画）。
     - 修复：反汇编 `AirPlaySupport` 实锤在 `UniXNU/scripts/build-boot-runtime.py` 的 `com.apple.airplay.plist` 中新增 `AVConfBasedMirroringReceiverAllowAllDevices=False`（与既有 `AVConfBasedMirroringSenderAllowAllDevices=False`、`receiverSupports444=False` 并列），禁用 UDP 接收端使 Mac 发送端干净回退经典 TCP `APEndpointStreamScreen` 4:2:0 单流供 `QcomIris` 硬解。
  3. **Track 3A（AirDrop 双向无设备发现）— `UniXNU-sheng @ 3406d79`**：
     - 实机 `ifconfig awdl0` 显示 `eflags=40000000<FASTLN_ON>`（缺 `IFEF_AWDL`）；反汇编 `/usr/sbin/mDNSResponder`（`UpdateInterfaceList`）证实其先检查 `IFEF_AWDL (0x00100000)` 再匹配 IORegistry `AirLink`，缺失导致 `AWDLInterfaceID=0`、`mDNSResponder` 永不唤醒 `wifip2pd`。
     - 修复：`package/ShengEthernet.cpp` 在 `ShengWifiInterface::attachToDataLinkLayer()` 中为 `awdl0` 调用 `ifnet_set_eflags()` 设置 `0x003e0000u`（`IFEF_LOCALNET_PRIVATE | IFEF_IPV6_ND6ALT | IFEF_RESTRICTED_RECV | IFEF_AWDL | IFEF_NOACKPRI`，严禁设置 `IFEF_SKYWALK_NATIVE`/`IFEF_TXSTART`）；`package/WifiAwdl.cpp` 补齐限频 AWDL 控制 SET 与状态变更诊断日志（零 MAC/IP/PII）。
  4. **Track 3B（`awdl=1` 下 AirPlay 结束后 Wi-Fi 断流且 4 分钟无法回连，Bugs A/B/C/D）— `UniXNU-sheng @ 584865d` + `Ath12kWifi @ 17e0ae8`（`UniXNU-sheng @ 55912a3`）**：
     - 经 `kern.unixnu_prev_log`（干净关机、零 MHI/RDDM 固件 assert）与平板持久化统一日志实证：断流期间 `en0` 扫描仍能完成（MHI/WMI/RX 环存活），根因为 4 项软件共存缺陷：
       - **Bug A（`UniXNU-sheng @ 584865d`，`package/WifiAwdlCore.h`）**：`airportd` 关联前 `SUSPEND AWDL` 下发 `AWDL_OPER_MODE=2`，旧逻辑将任意 `mode != 0` 视为开启，反而把 `SUSPEND` 倒置触发 `awdl0 link_on` 冲撞 `en0` 关联。反汇编 `26C5035r/kernelcache.decompressed` 实锤 `awdlOperModeDesc[0..2]` 为 `0=AUTO / 1=MANUAL / 2=SUSPENDED`，12 字节 `AWDL_SYNC_ENABLED (117)` 启用位在偏移 `+8`。修复状态机严格按 `power_on && !sleeping && oper_mode != SUSPENDED && (sync_requested || peer_traffic_active > 0)` 激活，`SUSPENDED` 期间暂挂需求并于恢复时重建。
       - **Bug B（`Ath12kWifi @ 17e0ae8`，`tools/patches/ath12k-awdl-live-bridge.patch` + `src/nw_mainline.c` + `src/nw_awdl_bridge.c`）**：`__ath12k_mac_scan_finish()` 改为先排 `ar->scan.vdev_clean_wk` 再调 `ieee80211_remain_on_channel_expired()`，`ath12k_scan_timeout_work()` 补充 `wiphy_work_flush(&ar->scan.vdev_clean_wk)`，防止 `cancel_remain_on_channel()` 内 FIFO `wiphy_work_flush()` 提前执行 `hw_roc_done` 释放 `found`（UAF / `offchannel.c:790 WARN_ON(found)` / 卡死 `scan state 3` 致 `-EBUSY`）；`nw_mainline_run()` 先调用 `nw_awdl_bridge_drain_scan_events()` 排空 WMI 扫描事件再执行 ROC preempt/tick，并加 150 ms 软件 ROC 宽限避免与硬件到期竞争。
       - **Bug C（`Ath12kWifi @ 17e0ae8`，`src/nw_awdl_bridge.c` + `src/nw_p2p_awdl.c`）**：`rdev_remain_on_channel()` 后立即 flush `hw_roc_start`，`awdl_hw_tx_raw_dot11()` 严格门控 `hw_roc_ready`、`!scan_ev_complete` 与 `nw_roc_remaining_dwell_ms() >= 20 ms`（最小 ROC 停留 36 ms），避免 `mac80211` 泄漏未追踪 10 ms 二级 ROC 阻塞 STA 扫描。
       - **Bug D（`Ath12kWifi @ 17e0ae8`，`src/nw_cfg80211_control.c` + `src/nw_p2p_awdl.c` + `src/nw_awdl_bridge.c`）**：`nw_p2p_sta_coex_allows_create()` 门控 `!scanning && !authenticating`；在 `nw_cfg80211_set_power(0)`、控制关闭、STA `begin_attempt` 与扫描前通过 `nw_awdl_bridge_quiesce_p2p_device()` 静默/拆毁 `p2p_wdev` 并重置 AWDL RXDMA 滤器，使 `local->open_count` 归零让 `ath12k_mac_op_stop()` 正常执行，待恢复后自动重建 `p2p_wdev`。
- **主机验证与离线全量审计（ALL PASS，**Not run on hardware**）**：
  - 主机套件与交叉编译：`UniXNU/tests/build` **59/59**、`UniXNU/tests/macos` **80/80**、`UniXNU-sheng/scripts/check-wifi-awdl-host.py`（**1,444 项** + 静态不变量）、`check-vt-surface-cache-host.py`、`check-vmm-hide-policy-host.py`（`14 names in 162 of 255 B`）、`Ath12kWifi` `test-awdl-proto.py`（**213 项** + bridge/`mac.c` 不变量）、`test-p2p-awdl.py`（**712 断言**，ASan/UBSan + freestanding）、`test-cfg80211-control.py`（ASan/UBSan）、`test-mainline-runtime.py`（`interfaces=0 stops=8 allocations=671 frees=671 warn_count=0`，ASan/UBSan），以及所有修改源文件的 `arm64e` `-Wall -Wextra -Werror` 交叉编译全绿。
  - 独立离线全量镜像审计（双镜像均 100% PASS）：
    - `bootimg-contents.py` 逐字节校验 UEFI（`472370e2…`）与双 payload（`signature=0`）；`EFI/UniXNU/unixnu.toml`（`theme = "oc-like"`）精确差分仅 `['awdl=1']`（`884` vs `891 / 1000 B`）。
    - 重编对象与打包 `kernel.macho`（`143,949,824` B，`14c3ca3e…`；payload 封签后双镜像一致 `aa758e12…`）确认含 `_ifnet_set_eflags`、`_nwk_nw_awdl_bridge_quiesce_p2p_device`、`_nwk_nw_awdl_bridge_drain_scan_events`、`_nwk_nw_roc_remaining_dwell_ms`、`_nwk_nw_roc_set_sw_timeout_grace`、`_native_stock_audio`、`_sheng_power_policy_probe`、`_sheng_thermal_level_probe` 及新增诊断串；`ath12k_mac.o` 反汇编实证 `_nwk_wiphy_work_queue` 先于 `_nwk_ieee80211_remain_on_channel_expired` 且 `_ath12k_scan_timeout_work` 含 `_nwk_wiphy_work_flush`；Mode B 原厂 Dolby DAP 音频就位（`dap_iid=0x4615`、`manifest_sha256=21bd3e10…`）。
    - `NGPUADD2`（**416** 项，`37,659,080` B）与 `kernel.macho.trustcache`（`451,772` B，与 `owner-trust.bundle` 逐字节一致）：`Library/Preferences/com.apple.airplay.plist`（`0o644`，`AVConfBasedMirroringSenderAllowAllDevices=False` + `AVConfBasedMirroringReceiverAllowAllDevices=False` + `receiverSupports444=False`）、`com.apple.coremedia.plist`（`0o644`）、纯 `arm64`（0 PAC）+ 双 JIT entitlements `bin/unixnu-corefp-helper`（`06698165…`）、`bin/sheng-power-bridge`（`arm64e`，无 `__mod_init_func`，`ea232f28…`）、`lib/libunixnu_ids_compat.dylib`（`fca88e52…`）、6/6 CoreFP `.so` + 7 固件 ELF（**0** 意外非固件 ELF）、**20/20** Mach-O CDHash 全中 trustcache（**`missing=0`**）；OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载并删除挂载目录。
- **下一步上板实机验收（须先获用户当次明确同意后执行 `fastboot boot`）**：
  - 优先上板验证 `awdl=1`：`fastboot boot UniXNU/out/flash/boot-v4-payload.bigwin-cd88k-airplay-ids-awdl-corefp-on.img`（如需隔离 AWDL 可回退 `awdl=0`：`fastboot boot UniXNU/out/flash/boot-v4-payload.bigwin-cd88k-airplay-ids-awdl-corefp.img`）。
  - 验收项：① **AirPlay 4:2:0 接收出画**：MacBook → 平板投屏走经典 TCP 4:2:0 由 `QcomIris` 硬解正常出画（零 `-12910`）；② **AWDL / AirDrop**：`ifconfig awdl0` 带 `IFEF_AWDL`、`mDNSResponder` 绑定 `awdl0`、双向 AirDrop 发现与传文件；③ **`awdl=1` Wi-Fi 稳定性**：AirPlay 结束后与 Wi-Fi OFF→ON 切换期间 `en0` 不再断流或卡死回连（零 `SUSPEND` 倒置、零 `scan state 3 -EBUSY`）；④ **同步复核 `cd89b` 交互热修**：`WindowServer` 空闲低载与温度正常、无 `ThermalTrap.app` 抖动弹窗、17 阶背光 `0=全黑 / 1=2 nits 可见` 及 Mode B 音频正常。

### 0.0 上一实机验证构建：`cd89b-hw-interaction-hotfix`（2026-12-04 13:05 构建，已上板实测，由 `cd89c-power-charge-fix` 取代）
- **实机验证结论（`boot-v4-payload.bigwin-cd89b-hw-interaction-hotfix.img`）**：
  - **实机验证通过（OK）**：前置绿色隐私指示灯（`ShengLed` / `kern.unixnu_led_mode`）**OK**；键盘背光（`kern.unixnu_kb_backlight`）**OK**；`pmset sleepnow` 软件休眠与唤醒 **OK**；`cd89` 暴露的 `WindowServer` 颜色矩阵空转、`ThermalTrap.app` 抖动刷屏与 1 格背光黑屏均已消除。
  - **实机暴露并已于 `cd89c-power-charge-fix` 闭环修复的 2 项问题**：
    1. **电源键短按（`<350 ms`）未休眠**：`ShengPowerPolicy.cpp` 注册了 `kIOPMSettingSleepOnPowerButtonKey`（`"Sleep On Power Button"`），在便携 Mac（`Mac17,11`）上 `powerd` 向 `IOPMrootDomain` 下发 `0` 清除 `sheng_pm_settings_mask` bit 0（实测 `mask=0xa`），致 `ButtonProbe.cpp` 跳过了 420 ms 短按拉伸，`loginwindow` 按 `<0.350000 s` 丢弃按键（`cd89c` `cb7cb1b` 已移出注册并恢复无条件 420 ms 拉伸）。
    2. **可选 80% 充停写 `BmInputSuspend (0x2a)` 致 4 Hz 充断震荡 & `ChargerData` 缺失**：小米 33W MiPPS 快充实测写 `0x2a=1` 直接切断 SM8550 PMIC 输入电源使 `BmUsbOnline` 跌为 `0`，触发 `!s.external` 清 `0` 陷入 ~260 ms（4 Hz）充断震荡（数秒 153 次插拔事件、净放电、状态闪烁）；同时 `powerd` 因缺 `ChargerData` 报 `Invalid notChargingReason`，`ExternalChargeCapable` 仍为 `Yes` 致控制中心显示充电图标（`cd89c` `2ac1a6b` 已切换为小米 ADSP 硬件旁路 `XM_PROP_SMART_CHG (0x70)` 并补齐 `ChargerData` 与 `ExternalChargeCapable` 门控）。
- **定位**：针对 `cd89-hw-interaction` 首次上板实测暴露的 3 项交互/温控/显示热修（`WindowServer` 颜色矩阵空转致 97.5 °C、`ThermalTrap.app` 95 °C 抖动刷屏弹窗、亮度 1 格全黑）做精准修复，并同步带入 `main` 上已就绪的 AirPlay TCP 4:2:0 强制回退与 `awdl0` `IFEF_AWDL` 标志（复用 `10.32 GiB` UEFI `boot-bigwin-m60-12g-v2.img` `ede749b45b7556d0…` / 嵌入式 v4 kernel `472370e2…`；新内核 `kernel.macho` `143,949,824` B，SHA-256 `d62a217854f406b2090f1c65181698709d039b454c167a64fcb46614a664f260`；构建日志 `UniXNU/out/build-logs/cd89b-hw-interaction-hotfix.log`）：
  - **启动镜像（默认 `awdl=0`，`boot-args` `884 / 1000 B`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd89b-hw-interaction-hotfix.img`（`210,915,328` B，SHA-256 `0a75270a2fcee32a5e7c18a8b493a0237349cb017618ae1175da28e1c876cf6a`）
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd89b-hw-interaction-hotfix.img`（`209,715,200` B，SHA-256 `49fbc35059a1b4b831ce419ec0504cd8a5467571e32531ccbb3031aa808c9ba8`）
  - **溯源**：`UniXNU/out/provenance/cd89b-hw-interaction-hotfix.json`（同步镜像至 `/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/provenance/cd89b-hw-interaction-hotfix.json`）
  - **整合基线提交**：
    - `UniXNU/drivers/GopFramebuffer @ 5fbe9d1`（`fix(display): default legacy-hw-color=1 to stop WindowServer matrix spin-loop`）
    - `UniXNU @ ada8cd4`（含 `af9ad55` `AVConfBasedMirroringReceiverAllowAllDevices=false` 禁用 AVConference UDP 4:4:4 接收端 + `ada8cd4` 同步 `GopFramebuffer @ 5fbe9d1`）
    - `UniXNU-sheng @ 14c7a3f`（在 `fb87d4a` 之上新增 3 个原子提交：`3406d79` `awdl0` `IFEF_AWDL` 标志与控制诊断、`eddf1d9` `IOPM` 温控告警仅限 `TRAPPING`/`SLEEPING` 并带 10 s 清除保持、`14c7a3f` macOS 17 阶 MacBook 背光曲线 `0=off` / `1-bar=2 nits`）
    - 其余子模块与仓库：`Ath12kWifi @ 57f4d56`、`AppleKeyStoreState @ 9de5dbd`、`Adreno740 @ 95f6fa7`、`DarwinBoot @ 2f804f7`、`QcaBluetooth @ 34db3ae`、`ShengHidInput @ 06d783c`、`NativeMetal @ 79eea6e`、`uefi-sheng @ 1f116c58`。
- **相对 `cd89-hw-interaction` 新增修复**：
  1. **显示颜色矩阵默认恢复 `legacy-hw-color=1`（`GopFramebuffer @ 5fbe9d1` + `UniXNU @ ada8cd4`）**：
     - `NativeLegacyDisplay.cpp` 将 `legacy-hw-color` 默认值由 `0` 切回 `1`（返回 `kIOReturnSuccess`），彻底消除 `cd89` 上 `WindowServer` 每 ~18 ms 报 `IOMFB was not able to set accessibility matrix.` 并持续 53–86 FPS / 83% CPU / 94% GPU 空转导致 SoC 飙至 97.5 °C 的问题；保留 `legacy-hw-color=0` 为显式实验开关与 `colorRemapMode=0`，`kArg` 位于 `__DATA_CONST,__const`。
  2. **温控 `IOPM` 告警去噪与 10 s 清除保持（`UniXNU-sheng @ eddf1d9`）**：
     - `ThermalLevel.h` 将 `thermal_level_iopm_warning()` 调整为 `NOMINAL(0)/MODERATE(1)/HEAVY(2) -> 0 (kIOPMThermalLevelNormal)`、`TRAPPING(3) -> 100 (kIOPMThermalLevelWarning)`、`SLEEPING(4) -> 110 (kIOPMThermalLevelTrap)`（同时保留 `kIOPMOverTemp`），90–95 °C 常规高载仅走静默 `mTPL` + CPU/GPU 软降频而不触发 `ThermalTrap.app` 弹窗与音频压低。
     - `ThermalLevel.cpp` `notifyThermalRootDomain()` 在锁保护下追踪有效 `gIopmNotifiedVal`，仅当有效 `iopmVal` 变化时才调用 `systemPowerEventOccurred()` 与 `IOLog()`（消除 `0 <-> 1 <-> 2` 刷屏），并对任何非零告警回落至 `0` 施加 10 s 清除保持（`kIopmClearHoldNs`，期间若反弹回非零自动重置计时）。
  3. **macOS 17 阶 MacBook 背光曲线（`UniXNU-sheng @ 14c7a3f`，iPadOS 零改动）**：
     - `AppleARMBacklight.cpp` 将 macOS `kMinNits = 2`、`kMinLevel = 228`（`1.003040572^228 = 2.00 nits`），新增源自实测 Apple Silicon MacBook Pro `ioreg` 的 17 项 `kMacMarketingTable[17]`（位于 `__DATA_CONST,__const`，`0 格 = 0.00 nits -> 0` 全黑熄灭、`1 格 = 2.00 nits -> 228` 隐约可见、`12 格 = 140.00 nits -> 1627`、`16 格 = 500.00 nits -> 2047`），发布非零 `LminProduct = 2` / `LmidProduct = 140` / `LmaxProduct = 500` 及 `BrightnessMilliNits.min = 2000`，同时将 `kExpBitQ24` 迁入 `__DATA_CONST,__const`。经核对 KTZ8866 数据手册与 `UniXNU-sheng` 历史（`bbd54f7`/`PR #153`），写 11 位码 `0`（`0x04=0x00, 0x05=0x00`）已内部关断升压与全部 6 路 LED 电流源，保持 `0x08`（`BL_EN`）不动以避免未经采样的双芯片 I2C 风险。
     - `ShengPowerPolicy.h` 将 `SHENG_BL_MACOS_MIN_LEVEL` 更新为 `228u`，使 `sheng_backlight_lpm_scale()` 在 `0..2047` 全区间连续单调（`227->173`、`228->174`、`892->838`、`2047->1993`）。
  4. **同步合入 `main` 上两项前序提交**：`UniXNU @ af9ad55`（`com.apple.airplay.plist` 增写 `AVConfBasedMirroringReceiverAllowAllDevices=false` 强制经典 TCP 4:2:0 路径）与 `UniXNU-sheng @ 3406d79`（`awdl0` 设置 `IFEF_AWDL` 扩展标志与限频控制诊断）。
- **主机验证与离线全量审计（ALL PASS）**：
  - 主机套件：`check-color-matrix.py`、`check-console-handoff.py`、`check-thermal-level-host.py`（C11 + 生产 C++ 10 s hold 全路径）、`check-backlight-curve-host.py`（macOS `393,628` 项 + iPadOS/unset 各 `129,809` 项）、`check-power-policy-host.py`（`8,440` pure-C + `43` C++）、`check-lid-clamshell-host.py`（`71` 项）、`check-log-formats.py`（`119` 条 `IOLog` 全字面量）、`check-wifi-awdl-host.py`（`1,400` 项 + 静态不变量）、`test_airplay_sw_encoder_prefs.py`（2/2）全部 PASS。
  - 硬核离线镜像审计（基于实打包 `payload.cd89b-hw-interaction-hotfix.img` 与 `boot-v4-payload.bigwin-cd89b-hw-interaction-hotfix.img`）：
    - `bootimg-contents.py` 逐字节校验 UEFI（`472370e2…`）与 payload（`49fbc350…`，`signature=0`）；`EFI/UniXNU/unixnu.toml` `boot-args` **`884 / 1000 B`**（`awdl=0`）。
    - XNU `__PRELINK_TEXT` 非代码 `__TEXT` 节区总计 **`1,934,267 B`**（上限 `0x1db000 = 1,945,600 B`，余量 **`11,333 B`**）；12 项关键符号全量核验；实测 `kernel.macho` 二进制直接检出 68 B `kMacMarketingTable[17]`（偏移 `0xece2c0`）与 `legacy-hw-color`（偏移 `0xec7938`），且 `NativeLegacyDisplay.late.o`（`unsigned v=1`）、`ThermalLevel.late.o`（`gIopmClearPending`/`gIopmClearSinceNs`）、`AppleARMBacklight.late.o` 均于本次增量重编。
    - Mode B `_native_stock_audio`（prelinked VA `0xfffffff007ed9498`，文件偏移 `0xed5498`）+ `LC_DYLD_CHAINED_FIXUPS`（`ptr_fmt=8`，`479,535` 项）：`available=1`、`dap_iid=0x4615`、4 子图 `[0xb0000002, 0xb0000008, 0xb000001c, 0xb0000001]`、`graph=2744 B`、`calibration=7224 B`、`enable=24 B`、55 固件段、182 控件（`ctrl[0]='HALO_STATE'`）、6 功放系数 `[326, 313, 327, 313, 326, 326]`；`ShengStockAudioData.o` 占 `__TEXT=0 B` / 可写 `__DATA=0 B` / `__DATA_CONST,__const=115,392 B`。
    - `NGPUADD2`（**409** 项，`17,321,272` B）与 `kernel.macho.trustcache`（`451,772` B，4 表 `18,819` 条 CDHash，与 `owner-trust.bundle` 逐字节一致）：**20/20** addon Mach-O CDHash 全中（**`missing=0`**），**0** 非固件 ELF（仅 7 份固件 ELF）；`bin/sheng-power-bridge`（`57,488 B`，`arm64e`，`mod_init=False`，`ea232f28…`）+ `org.unixnu.sheng-power-bridge.plist`（`0o644`）、`ShengAudio.driver`（`70,608 B`，`arm64e`，`mod_init=False`，`61f3bb69…`）、`NativeAdrenoMetal`（`arm64e`，`ab639912…`）、`bin/unixnu-corefp-helper`（纯 `arm64` + 双 JIT entitlements，`06698165…`）、`lib/libunixnu_ids_compat.dylib`（`arm64e`，`mod_init=False`，`fca88e52…`）、`com.apple.airplay.plist`（`0o644`，`receiverSupports444=False` + `AVConfBasedMirroringSenderAllowAllDevices=False` + `AVConfBasedMirroringReceiverAllowAllDevices=False`）与 `com.apple.coremedia.plist` 完整；OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载。
- **待上板实机验收清单（须先获用户当次同意后 `fastboot boot UniXNU/out/flash/boot-v4-payload.bigwin-cd89b-hw-interaction-hotfix.img`）**：
  1. **显示与温度**：桌面空闲时确认零 `IOMFB was not able to set accessibility matrix.` 日志，`WindowServer` CPU/GPU 恢复正常低载，SoC 温度回归正常；高载 90–95 °C 不再弹 `ThermalTrap.app` 且无音频压低。
  2. **17 阶背光体验**：0 格（F1 到底）完全黑屏熄灭；1 格（倒数第一格）呈现约 `2 nits` 隐约可见画面而非黑屏；向上逐格平滑递增，LPM 切换时低亮度平滑微暗不回跳。
  3. **电源桥接、电池、休眠与外设**：继续验收 `sheng-power-bridge`、AC/500 mA 充放电、健康度、可选 80% 充停、休眠/唤醒静默、HAL 静音 + Mode B Dolby DAP、键盘背光/Mic LED、前置绿色隐私灯与 AirPlay 4:2:0 投屏。

### 0.0 上一实机验证构建：`cd89-hw-interaction`（2026-12-04 12:22 构建，已上板实测，由 `cd89b-hw-interaction-hotfix` 取代）
- **实机验证结论（`boot-v4-payload.bigwin-cd89-hw-interaction.img`）**：
  - 成功上板并暴露 3 项精准可修问题（均已于 `cd89b-hw-interaction-hotfix` 闭环修复）：
    1. **`WindowServer` 空转 83% CPU / 94% GPU -> SoC 97.5 °C**：`legacy-hw-color=0` 默认返回 `kIOReturnUnsupported` 触发 `WindowServer` 每 ~18 ms 反复输出 `IOMFB was not able to set accessibility matrix.` 并以 53–86 FPS 持续重绘空转（`cd89b` 已将默认切回 `legacy-hw-color=1`）。
    2. **`ThermalTrap.app` 每 0.5–1.5 s 弹窗刷屏与音频压低**：`ThermalLevel.h` 将 `THERMAL_LEVEL_HEAVY (2, 95 °C)` 映射为 `kIOPMThermalLevelWarning (100)`，受 `WindowServer` 高热叠加 `cpu7` 在 95 °C 附近 `level 1 <-> 2` 震荡影响导致持续触发告警（`cd89b` 已收紧至仅 `TRAPPING/SLEEPING` 上报并加 10 s 清除保持）。
    3. **背光倒数第一格（1 格）全黑无画面**：原 3 项 `{15, 140, 500}` 营销表缺少 0 格 `0 nits` 且 `<= 15 nits` 截断为 `0`，把 1 格一并拉黑（`cd89b` 已换用实测 MacBook Pro 17 阶表：`0 格 = 0` 全灭、`1 格 = 2 nits / code 228` 隐约可见）。
- **定位**：在 `cd88j`（含 AirPlay 4:2:0/软编/镜像修复、CoreFP `MAP_JIT` helper + IDS BAA 降级、`awdl0` IOUC Event Pipe + `P2P_DEVICE` 修复）与 Mode B 原厂 Dolby DAP + 6 功放 HALO DSP 基础上，一次性整合全部 5 条软硬件交互与电源/温控/外设主线（复用 `10.32 GiB` UEFI `boot-bigwin-m60-12g-v2.img` `ede749b45b7556d0…` / 嵌入式 v4 kernel `472370e2…`；新内核 `kernel.macho` `143,949,824` B，SHA-256 `473d5306e6d9da71c7b97946bc1b78f9d9d2976f17bea44b66c22814f0b6e229`；构建日志 `UniXNU/out/build-logs/cd89-hw-interaction.log`）：
  - **启动镜像（默认 `awdl=0`，`boot-args` `884 / 1000 B`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd89-hw-interaction.img`（`210,915,328` B，SHA-256 `a6cbed645259fb07e5075f7eff60e7d7741e0f47f7db0d1c152274c18693a618`）
  - **载荷**：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd89-hw-interaction.img`（`209,715,200` B，SHA-256 `e07c1ac558c4e76635a42468efd750715978294fb14141473162d114087af816`）
  - **溯源**：`UniXNU/out/provenance/cd89-hw-interaction.json`
  - **整合基线提交**：
    - `UniXNU/drivers/GopFramebuffer @ 83665e3`（`fix(display): gate hardware color matrix and gamma stubs for Night Shift`）
    - `UniXNU @ 1c501c3`（`feat(macos): add sheng-power-bridge daemon and bump GopFramebuffer for Night Shift`）
    - `UniXNU-sheng @ fb87d4a`（7 个原子提交：`d875213` 电源策略/0%黑屏背光/WillNotSleep/休眠钩子/sysctl、`e81e944` 电池AC防抖/健康度/可选80%充停、`5700221` 均衡LPM CPU/GPU/调度与多源温控闭环、`ec67817` 音频静音/HAL静音/键盘背光与Mic灯/前置绿灯/BT休眠/Wi-Fi省电/输入防息屏、`0dedefd` `sheng_screen_blanked` 静态链接定义、`fb87d4a` `BootDiagExport` 格式串与 DVFS/GPU/温控只读表迁入 `__DATA_CONST,__const` 释放 `+6,184 B` `__PRELINK_TEXT` 余量）
    - 其余子模块与仓库：`Ath12kWifi @ 57f4d56`、`AppleKeyStoreState @ 9de5dbd`、`Adreno740 @ 95f6fa7`、`DarwinBoot @ 2f804f7`、`QcaBluetooth @ 34db3ae`、`ShengHidInput @ 06d783c`、`NativeMetal @ 79eea6e`、`uefi-sheng @ 1f116c58`。
- **上游核查**：查过 `UniXNU/UniXNU-sheng` PR `#152`、`#164`、`#166`、`#167` 与 `UniXNU/*`、`CrossDarwin/*`、`rponeawa/*`——`#164`（TouchDoze）、`#166`（充电认证）、`#167`（CpuFreq/LMh/AppsSmmuLock）均已 100% 存在于本地并补齐回归测试；`#152`（键盘盖防抖/认证断电重启/跨拔插持久 HID）已无损整合同时保留本地 MiAuth、`ShengTrackpadCover` 双设备与 `37189d5` 热启 GENI 恢复；其余 5 条主线无现成上游实现。
- **相对 `cd88j` 新增内容（5 条主线 + Mode B 原厂音频 + `__PRELINK_TEXT` 余量加固）**：
  1. **用户态电源桥接 & Night Shift 软着陆（`GopFramebuffer @ 83665e3` + `UniXNU @ 1c501c3`）**：
     - 新增零轮询事件驱动 `sheng-power-bridge` LaunchDaemon（`arm64e`、`-Wl,-no_inits`，订阅 Darwin notify + `IOPS` + `SCPreferences` + `DISPATCH_SOURCE_TYPE_VNODE` 含原子重命名重挂，按当前 AC/Battery 电源解析 `LowPowerMode`/`HighPowerMode`/`PowerMode` 并写入 root-only `kern.unixnu_power_mode`），已打入 `NGPUADD2` 与 trustcache。
     - `GopFramebuffer` 新增 boot-arg `legacy-hw-color`（默认 `0` 使 macOS `setGammaTable`/`swapSetColorMatrix` 返回 `kIOReturnUnsupported` 放行 GPU 着色器 Night Shift / ColorSync，`legacy-hw-color=1` 一键回退；保持 `colorRemapMode=0`）。
  2. **内核电源策略控制器、0% 全黑背光、`WillNotSleep` 恢复与休眠静默框架（`UniXNU-sheng @ d875213`）**：
     - `ShengPowerPolicy.{h,cpp}` 注册 `IOPMrootDomain` 6 项 `PMSetting`（`Sleep On Power Button` / `Wake On Clamshell Open` / `Wake On AC Change` / `Display Sleep Uses Dim` / `SilentRunning` / `ProModeControl`）；`BootDiagExport.c` 暴露 4 项 root-only RW sysctl（`kern.unixnu_power_mode` / `kern.unixnu_charge_limit` / `kern.unixnu_kb_backlight` / `kern.unixnu_led_mode`）与只读 `kern.unixnu_pm_settings`。
     - `AppleARMBacklight.cpp` 将 macOS 最低亮度（`<= 15 nits` / F1）映射至硬件电平 `0`（完全黑屏，保持 `LminProduct = 15` 避免 CoreBrightness 除零），修复 `kIOMessageSystemWillNotSleep` 状态残留并叠加 LPM `-54` 档平滑降亮（不改动 `self->level`）。
     - `ButtonProbe.cpp` 与 `ShengSleep.cpp` 分别遵循 `Sleep On Power Button` / `Wake On Clamshell Open`，睡眠时按序执行 `audio -> bt -> gpu -> cpufreq -> wifi_awdl` 静默钩子；`AppleKeyStoreState` 经审计确认保留 `9de5dbd` 不动。
  3. **电池 AC 同步/防抖、健康度元数据与可选 80% 充停（`UniXNU-sheng @ e81e944`）**：
     - `ShengBattmgr.{h,c}` 扩宽 `uint64_t` 有效掩码，新增慢速轮询 `BmHealth`/`BmSoh`、2×500 ms PD 瞬断防抖（UCSI 显式拔线立即生效）、500 mA SDP 净放电（`current_ma < -50`）置 `IsCharging=0`、以及默认关闭的可选 `BmInputSuspend (0x2a)` 滞回充停（`60..95%`，带回读校验与失败自动回退 `0`）。
     - `ShengBattery.cpp` 开机首样本同步 `IOPMrootDomain` AC 状态，遵循 `Wake On AC Change`，发布 `AtWarnLevel`/`AdapterInfo`/`Serial("SHENG-BAT-0001")`/`BatteryHealth`/`MaximumCapacityPercent`/`BatteryData`，导出 `sheng_battery_charge_limit_refresh()`。
  4. **均衡 LPM CPU/GPU/调度偏向、休眠静默与多源温控闭环（`UniXNU-sheng @ 5700221`）**：
     - `CpuFreqProbe.cpp` + `patches/xnu-12377/sheng-cpu-sched-ccidx.patch`：LPM 下关 turbo、柔和 200 ms 60% HID boost、限频 Gold `<=1600 MHz` / X3 `<=1800 MHz`（保 E 核 `768 MHz`）、L3 自适应降档、MemBCM `<= Tier 1` 关 ACV，并置 `sheng_sched_low_power = 1` 让普通/后台线程优先走 A710/A715 而交互线程保留 X3；息屏与睡眠静默 `sheng_cpufreq_sleep_quiesce()` 降全核/L3 至最低安全档并释放 `AppsSmmuLock`。
     - `GpuPowerProbe.cpp` + `GpuDcvsPolicy.h`：LPM 限 `L1..L5`（475 MHz）、息屏限 `L1..L3`、温控压至 `L1`（220 MHz），新增 `sheng_gpu_sleep_quiesce()` 与睡眠期 `heartbeat()` MMIO 门禁。
     - `ThermalProbe.{h,cpp}` + `ThermalLevel.{h,cpp}`：融合 SoC TSENS、电池温度（`42/45/48/52 °C`）与充电器 `BmThermalLevel`（`8/12/15`），向 `IOPMrootDomain` 上报 `kIOPMThermalLevelWarningKey` 及持续过温 `kIOPMOverTemp`，导出 `sheng_thermal_pressure_level` 驱动 CPU/GPU 软降频。
  5. **外设全栈补齐 + Mode B 原厂音频整合（`UniXNU-sheng @ ec67817` + `0dedefd` + `fb87d4a`）**：
     - 音频：`ShengAudioPlugIn.c` 新增原生 `kAudioMuteControlClassID`（`kMute=7`，480 帧无爆音淡入淡出，共享位 `1u<<4`），`AudioProbe.cpp` 新增 `sheng_audio_sleep_quiesce()` 与 6 功放硬件静音/暂停，且经外部 `SHENG_STOCK_AUDIO_MANIFEST` 完整合入 Mode B Dolby DAP（`iid=0x4615`）+ 6 颗 CS35L43 HALO 固件与系数。
     - 键盘与指示灯：`KeyboardProbe.cpp`/`KeyboardCover.cpp`/`Wn8030.h` 支持运行期键盘背光（`kern.unixnu_kb_backlight`）、30 s 无操作自动灭灯、麦克风联动键盘 Mic LED、250 ms 打字防误触与 PR `#152` 增强；新增 fail-closed 的 PM8550 SPMI v7 LPG+TRILED 前置绿色隐私指示灯驱动 `ShengLed.{h,cpp}`（`kern.unixnu_led_mode` `0=auto/1=off/2=on`）。
     - 蓝牙 / Wi-Fi / 输入：`BluetoothProbe.cpp` 新增 `sheng_bt_sleep_quiesce()` 与休眠恢复；`WifiNet.cpp` 实现 `kPowerSave`（`0..2`、空闲 DMA 池裁剪、60 s 后台扫描节流，不断电 PCIe0/WCN）；键盘/触屏/HID 统一接入 3 s 限频 macOS `requestUserActive` 防息屏。
- **主机验证与离线全量审计（ALL PASS）**：
  - 主机全套单测与 XNU 12377 `arm64e` 交叉编译：`UniXNU/tests/macos` **80/80**、`UniXNU/tests/build` **59/59**、`GopFramebuffer/Test`（`check-color-matrix.py` + `check-console-handoff.py` + 6 项 C/C++ ASan/UBSan）、`UniXNU-sheng` 全部电源/背光/睡眠/电池/充电/CPUFreq/GPU/温控/LED/音频/键盘/触控/蓝牙/Wi-Fi 主机套件及 `check-log-formats.py`（117 条）全绿。
  - 硬核离线镜像审计（基于实打包 `payload.cd89-hw-interaction.img` 与 `boot-v4-payload.bigwin-cd89-hw-interaction.img`）：
    - `bootimg-contents.py` 逐字节校验 UEFI（`472370e2…`）与 payload（`e07c1ac5…`，`signature=0`）；`EFI/UniXNU/unixnu.toml` `boot-args` **`884 / 1000 B`**（`awdl=0`）。
    - XNU `__TEXT` 节区总计 `1,933,971 B`（上限 `0x1db000 = 1,945,600 B`，余量充足）；9 项新增/关键符号（`_sheng_power_policy_probe`、`_sheng_led_probe`、`_sheng_cpufreq_sleep_quiesce`、`_sheng_gpu_sleep_quiesce`、`_sheng_audio_sleep_quiesce`、`_sheng_bt_sleep_quiesce`、`_sheng_sched_low_power`、`_sheng_battery_charge_limit_refresh`、`_native_stock_audio`）全量核验。
    - Mode B `_native_stock_audio` 实测二进制 + `LC_DYLD_CHAINED_FIXUPS`（`DYLD_CHAINED_PTR_64_KERNEL_CACHE=8`，`479,535` 项）：`available=1`、`dap_iid=0x4615`、4 子图、`graph=2744 B`、`calibration=7224 B`、55 固件段、182 控件（`ctrl[0]='HALO_STATE'`）、6 功放系数 `[326, 313, 327, 313, 326, 326]`、`ShengStockAudioData.o` 占 `__TEXT=0 B` / 可写 `__DATA=0 B` / `__DATA_CONST,__const=115,392 B`。
    - `NGPUADD2`（**409** 项，`17,321,272` B）与 `kernel.macho.trustcache`（`451,772` B，4 表 `18,816` 条 CDHash，与 `owner-trust.bundle` 逐字节一致）：**20/20** addon Mach-O CDHash 全中（**`missing=0`**），**0** 非固件 ELF（仅 7 份固件 ELF）；确认 `bin/sheng-power-bridge`（`57,488 B`，`arm64e`，`-Wl,-no_inits`，CDHash `ea232f28…`）+ `Library/LaunchDaemons/org.unixnu.sheng-power-bridge.plist`（`0o644`）、新版 `ShengAudio.driver`（`70,608 B`，CDHash `61f3bb69…`）、`NativeAdrenoMetal`（`ab639912…`）、`bin/unixnu-corefp-helper`（纯 `arm64` + 双 JIT entitlements，`06698165…`）、`lib/libunixnu_ids_compat.dylib`（`arm64e` `-Wl,-no_inits`，`fca88e52…`）、`com.apple.airplay.plist`（`receiverSupports444=False`）与 `com.apple.coremedia.plist` 完整；OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载。
- **待上板实机验收清单（须先获用户当次同意后 `fastboot boot UniXNU/out/flash/boot-v4-payload.bigwin-cd89-hw-interaction.img`）**：
  1. **电源模式与 `sheng-power-bridge`**：确认 `launchctl list org.unixnu.sheng-power-bridge` 常驻且空闲 CPU ~0%；系统设置切换低电量模式时 `sysctl kern.unixnu_power_mode kern.unixnu_pm_settings` 实时同步 `0 <-> 1`。
  2. **背光与夜览**：F1 / 亮度滑块拉到最低时屏幕完全熄灭（黑屏）；拉高一格即恢复可见；开启 Night Shift 色温正常变暖（如需回退支持 `legacy-hw-color=1`）。
  3. **电池与充电**：开机拔插充电器无假闪烁，拔插 500 mA USB-A 净放电时不误报充电；系统信息显示电池健康度与最大容量；可选测试 `sudo sysctl -w kern.unixnu_charge_limit=80` 充停及拔线清零恢复（默认 `0` 关闭）。
  4. **休眠/唤醒与外设静默**：验证电源键单击与合盖唤醒遵循 `pmset`；进软件睡眠时无功放爆音、唤醒后音频/BT/Wi-Fi/背光/键盘全部正常恢复。
  5. **音频静音、键盘背光、前置隐私灯与温控**：测试系统静音键（原生 HAL mute）与 Mode B Dolby DAP 听感；测试 `sudo sysctl -w kern.unixnu_kb_backlight=50` 及 30 s 自动灭灯、开麦联动键盘 Mic LED 与前置绿色隐私灯（`kern.unixnu_led_mode`）；验证 LPM 下高负载 CPU/GPU 频点与温度表现。

### 0.0 上一实机验证构建：`cd88j-airplay-ids-awdl-corefp` 与 `cd88j-airplay-ids-awdl-corefp-on`（2026-12-04 11:50 构建，`-on` 变体已上板实测并完成 AirPlay `-12910` / `IFEF_AWDL` / AWDL-Wi-Fi Bugs A–D 取证，由 `cd88k` 取代）
- **在 `cd88i` 实机验证基础上补齐 `P2P_DEVICE` `cfg80211` 注册修复（独立干净只读克隆构建，零干扰主工作区并发修改；复用 `10.32 GiB` UEFI `boot-bigwin-m60-12g-v2.img` `ede749b45b7556d0…` / 嵌入式 v4 kernel `472370e2…`；新内核 `kernel.macho` `143,884,288` B，SHA-256 `bdf62a0130d9c7fb8039745f7cb5ca38c24c1680aba6957c380c3e579a3383b8`）**：
  - **`awdl=1` 变体（优先实测，`boot-args` `891 / 1000 B`）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88j-airplay-ids-awdl-corefp-on.img`（`210,915,328` B，SHA-256 `6997ddcb649985f384d210c6b9b5772ed6d5d7e0e336eff7ef70a340e98bccf5`）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88j-airplay-ids-awdl-corefp-on.img`（`209,715,200` B，SHA-256 `498d6597ec3a0c4a9a7bdfd43ec00f629448899e5b581dbd2efbce36c2245981`）
    - 溯源：`UniXNU/out/provenance/cd88j-airplay-ids-awdl-corefp-on.json`
  - **默认基线（`awdl=0`，`boot-args` `884 / 1000 B`）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88j-airplay-ids-awdl-corefp.img`（`210,915,328` B，SHA-256 `4049e6e8eca6744ce324c5291c910d06efc81f3eae490643d9d717c17cbf89bc`）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88j-airplay-ids-awdl-corefp.img`（`209,715,200` B，SHA-256 `e186897902a1a48156b36833e9a551f65ce6e2c72c80d4a21b8ed5b4a03c3add`）
    - 溯源：`UniXNU/out/provenance/cd88j-airplay-ids-awdl-corefp.json`
  - **整合基线提交**：`UniXNU @ 36228d8`、`UniXNU-sheng @ 416baf2`、`Ath12kWifi @ 57f4d56`、`GopFramebuffer @ 3214cb4`、`NativeMetal @ 79eea6e`、`uefi-sheng @ 1f116c58`。
- **相对 `cd88i` 新增 1 项精准修复**：
  - **`Ath12kWifi @ 57f4d56`（`UniXNU-sheng @ 416baf2`）**：`cd88i-on` 实机 `kern.unixnu_prev_log` 符号化精确命中 `_nwk_cfg80211_rx_mgmt_ext+0xd0`（`far=0x20`，`wdev->mgmt_registrations.next == NULL`）：`awdl0` IOUC Event Pipe 使 `wifip2pd` 首次成功激活 WCN7850 AWDL ROC 并收到周边 Apple 设备空中管理帧，但 `src/nw_awdl_bridge.c` 创建无 `net_device` 的 `NL80211_IFTYPE_P2P_DEVICE` 后未按 Linux 主线 `nl80211_new_interface()` 调 `cfg80211_init_wdev(wdev)` 与 `cfg80211_register_wdev(rdev, wdev)`。补齐初始化/注册、`wdev->is_running = true` + `rdev->opencount++` 与 `cfg80211_stop_p2p_device(rdev, rt->p2p_wdev)` 清理，并在 `tools/test-awdl-proto.py` 增补静态不变量守护。
- **主机验证与离线全量审计（ALL PASS，Not run on hardware）**：
  - 主机测试：`Ath12kWifi` `test-awdl-proto.py`（213 项 + P2P_DEVICE 不变量）、`test-p2p-awdl.py`（683 断言）、`test-mainline-runtime.py`（`allocations=582 frees=582`）全绿。
  - 离线镜像审计（双镜像均通过）：`bootimg-contents.py` 逐字节校验 UEFI 与 payload；确认 `nw_awdl_bridge.o` 导入 `_nwk_cfg80211_init_wdev`/`_nwk_cfg80211_register_wdev`/`_nwk_cfg80211_stop_p2p_device`；`NGPUADD2`（**414** 项，`37,648,112` B）含 `com.apple.airplay.plist`（`receiverSupports444=False`）、`bin/unixnu-corefp-helper`（纯 `arm64` 0 PAC + 双 JIT entitlements）、6/6 `.so` 校验通过、**19/19** CDHash 全中 trustcache（`missing=0`）、OS DMG 已卸载。待用户同意后 `fastboot boot` 上板实测。

### 0.0 上一实机验证构建：`cd88i-airplay-ids-awdl-corefp` 与 `cd88i-airplay-ids-awdl-corefp-on`（2026-12-04 10:50 构建，双变体已上板实测，由 `cd88j` 取代）
- **实机验证结论**：
  - **主线 2（`unixnu-corefp-helper` `MAP_JIT` + entitlements）— 实机 PASS（彻底闭环）**：`cd88i`（`awdl=0`）上板实测 `unixnu-corefp-helper` 常驻存活、零新增 `CODESIGNING / Invalid Page` 崩溃报告，`/private/var/run/unixnu-corefp-helper.sock`（`0666`）`STATUS` IPC 返回 `status=0`、`"state":"ready"`、`"arch":"arm64"`、`"lib_loaded":true`、`"device_id_source":"iokit"`，全部 9 项 Apple 模块（`corefp_core`/`sap`/`sap_prime`/`adi`/`adi_prov`/`adi_otp`/`fpdi`/`fpdi_lifecycle`/`kd_fps`）全为 `true`。
  - **主线 1（AirPlay `receiverSupports444=0`）— 配置实机就位**：`/Library/Preferences/com.apple.airplay` 实机生效 `receiverSupports444 = 0`，`ControlCenter` 正常监听 `TCP *:7000`；待投屏画面端到端实测。
  - **主线 3（`awdl0` IOUC Event Pipe）— 事件通道实机通过、定位 `P2P_DEVICE` `cfg80211_init_wdev` 缺失（已于 `cd88j` 修复）**：`cd88i-on` 上 `wifip2pd` 成功通过 `AWDLInterface` 初始化并拉起 `awdl0` DAD 与 WCN7850 AWDL ROC，收到首帧空中管理帧时在 `_nwk_cfg80211_rx_mgmt_ext+0xd0` 命中 `wdev->mgmt_registrations.next == NULL`（经 `kern.unixnu_prev_log` 符号化精确锁定并已于 `cd88j` 修复）。
- **基于 `cd88h-airplay-ids-awdl-corefp-on` 实机排查一次性收口全部 3 条主线（复用 `10.32 GiB` UEFI `boot-bigwin-m60-12g-v2.img` `ede749b45b7556d0…` / 嵌入式 v4 kernel `472370e2…`；新内核 `kernel.macho` `143,884,288` B，SHA-256 `c6fb32133eb5932f2a27fdb8415c3ed80b38cf315d4f673f1fdc78407bf9ca76`）**：
  - **`awdl=1` 变体（优先实测，`boot-args` `891 / 1000 B`）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88i-airplay-ids-awdl-corefp-on.img`（`210,915,328` B，SHA-256 `d518bfec36a769f7c0e7a1a1d5ef279ffa2f4189b016754e87b8966a01ae2ee3`）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88i-airplay-ids-awdl-corefp-on.img`（`209,715,200` B，SHA-256 `ac605db7f7cea65b5a431dc724ec8e1547cc1c59c07a441a9cc09989f2189a42`）
    - 溯源：`UniXNU/out/provenance/cd88i-airplay-ids-awdl-corefp-on.json`
  - **默认基线（`awdl=0`，`boot-args` `884 / 1000 B`）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88i-airplay-ids-awdl-corefp.img`（`210,915,328` B，SHA-256 `5e8357ce444a7a33be78891eccd737af1dc6ef57d9237fe1edeaf1e50b8ae2e1`）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88i-airplay-ids-awdl-corefp.img`（`209,715,200` B，SHA-256 `7df36c1f9e84c21fa980a81346d49b36953a3eb0a73b3828b7bb9cd0811a82dd`）
    - 溯源：`UniXNU/out/provenance/cd88i-airplay-ids-awdl-corefp.json`
  - **整合基线提交**：`UniXNU @ 36228d8`（含 `22efaab` + `36228d8`）、`UniXNU-sheng @ 6e853e5`（含 `9e429a6` + `a1aadda` + `6e853e5`）、`Ath12kWifi @ 525840e`、`GopFramebuffer @ 3214cb4`、`NativeMetal @ 79eea6e`、`uefi-sheng @ 1f116c58`。
- **上游核查**：查过 `gh search prs --owner UniXNU`（关键词 `receiverSupports444`、`AirPlay`、`useIOUCEventPipe`）与本地仓库，均无现成修复。
- **相对 `cd88h` 新增 3 项精准修复（覆盖全部 3 条主线）**：
  1. **主线 1 — AirPlay 投屏接收端 4:4:4 → 4:2:0 协商 + `QcomIris` 4 瓦片轻量并发会话（`UniXNU @ 36228d8` + `UniXNU-sheng @ 9e429a6`）**：
     - 实机根因（`cd88h` 平板 `avconferenced` + 宿主机 `AirPlayXPCHelper` + `VtHost.cpp:2397`）：`AirPlayReceiver` 的 `APReceiverSystemInfoCopyDisplaysInfoForUserVersion` 调用 `APSSettingsGetIntWithDefault("receiverSupports444", 1)` 默认返回 `true`，导致宿主机 MacBook Air 协商 `HEVC_Main444_AutoLevel`（`'444f'` 4:4:4、4 路 `2204x368` 瓦片）；高通 SM8550 Iris VPU 仅支持 4:2:0（`VtHost.cpp:2397` 返回 `-12910` `kVTVideoDecoderUnsupportedDataFormatErr`），而 `VCPDec` 强制 `HW decoder only (SW:0)` 不回退软解，导致逐帧失败（`VideoPlayer_DecodeFrame failed 80040011`）。同时 `VtHost.cpp:151` 原 `HardDeviceSessions=3` 会在 4 瓦片并行投屏时每帧互逐。
     - 修复：`UniXNU/scripts/build-boot-runtime.py` 在 `/Library/Preferences/com.apple.airplay.plist` 写入 `receiverSupports444=False`（`NGPUADD2` 开机自动覆写于 `launchd`/`cfprefsd` 启动前），使 Mac 发送端协商高通 Iris 原生硬解的 4:2:0 HEVC；`UniXNU-sheng/drivers/QcomIris/kernel/VtHost.cpp` 为 8-bit 轻量会话新增 12 Mpx 总像素预算下的 5 soft / 6 hard 并发上限（低于 `IrisMedia` `MaxSessions=8`，保留 10-bit / 多路 4K 原 2/3 上限不变）。
  2. **主线 2 — `unixnu-corefp-helper` `MAP_JIT` + `allow-jit` entitlements 修复 `CODESIGNING / Invalid Page`（`UniXNU @ 22efaab`）**：
     - 实机根因（`cd88h` 平板崩溃报告与内核日志）：trustcache 平台进程运行在 `CS_ENFORCEMENT` 下，匿名 `MAP_ANON` 页执行加载的 ELF `.init_array` 触发 `CODESIGNING / Invalid Page`（`SIGKILL`，`reason=3/0x2`）。
     - 修复：`UniXNU/scripts/corefp-helper/elf_loader.c` 改用 `MAP_PRIVATE|MAP_ANON|MAP_JIT` 分配 ELF 映射（并在 `mprotect` 前显式保留 W^X 拒绝检查），`build.py` 为 `unixnu-corefp-helper` 签入 `com.apple.security.cs.allow-jit` 与 `com.apple.security.cs.allow-unsigned-executable-memory` entitlements 并自检。
  3. **主线 3 — `awdl0` `IO80211` IOUC 共享内存事件通道 + `GATEWAY_ADDRESS (450)` SET（`UniXNU-sheng @ a1aadda` + `6e853e5`）**：
     - 实机根因（`cd88h` 平板 `wifip2pd` 日志 + `IO80211.framework` 反汇编）：`wifip2pd` 的 `Apple80211RawP2PEventMonitoringInit` → `Apple80211EventMonitoringInitIOUC` 强制要求 selector `5`（`useIOUCEventPipe`）返回 `1`，无 `PF_SYSTEM` KEV 回退，导致 `AWDLInterface` 初始化报 `-3903`（`Operation Not Supported`）。
     - 修复：新增独立头文件 `package/WifiAwdlIoucRing.h` 实现精确 48 B `IO80211` 环形事件头（`0x57` 有效 / `0x50` 尾部填充回绕 / 边界与未对齐 `read_offset` 防护）；在 `package/ShengEthernet.cpp` 对 `awdl0` 实现 selector `5` 返回 `1`（`en0` 保持 `0`）、selector `3` 分配 64 KiB `ringBuffer` + 1 页 `ringState` 并经 `clientMemoryForType(1/2)` 映射、selector `2` 保存 `OSAsyncReference64` 并以 `sendAsyncResult64WithOptions(..., kIOUserNotifyOptionCanDrop)` 唤醒、selector `4`/`clientClose`/`free` 清理退订与端口引用；`package/WifiAwdl.cpp` 的 `postAwdlEvent` 同步推送至 KEV 与 IOUC 通道；并在 `awdl=1` 时于 `en0` 接受 `APPLE80211_IOC_GATEWAY_ADDRESS (450)` SET 返回 `0`。
- **主机验证与离线全量审计（ALL PASS，Not run on hardware）**：
  - 主机测试：`UniXNU/tests/macos` **74/74 PASS**（含 `test_corefp_helper.py` 5/5 ASan/UBSan）、`UniXNU/tests/build` **59/59 PASS**（含 `test_airplay_sw_encoder_prefs.py` `receiverSupports444=False`）、`UniXNU-sheng` `check-wifi-awdl-host.py`（**1400 项检查** + 静态不变量）、`check-vmm-hide-policy-host.py`（`162/255 B`）、`check-vt-surface-cache-host.py`（含 4 瓦片 vs 4K/10-bit 会话预算 ASan/UBSan）全绿。
  - 离线镜像审计（双镜像均通过）：`bootimg-contents.py` 逐字节校验 UEFI (`472370e2…`) 与 payload (`signature=0`)；`EFI/UniXNU/unixnu.toml` 核验 `awdl=0`/`awdl=1` 启动参数；`kernel.macho` 导出 `_sheng_ethernet_awdl_post_event`；`NGPUADD2`（**414** 项，`37,648,320` B）含 `com.apple.airplay.plist`（`0644`，`AVConfBasedMirroringSenderAllowAllDevices=False` + `receiverSupports444=False`）、纯 `arm64` 0 PAC 且带 `allow-jit` + `allow-unsigned-executable-memory` entitlements 的 `bin/unixnu-corefp-helper`（CDHash `066981656a44d9938bbc77fef727daa4e30d9ae1`）、6/6 逐字节吻合本地 `.cache/corefp/` 的 `.so`（含 `libc++_shared.so`）、**0** 意外非固件 ELF、**19/19** Mach-O CDHash 全量命中 `kernel.macho.trustcache`（`missing=0`，与 `owner-trust.bundle` `451,748` B 一致）；OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载。待用户同意后 `fastboot boot` 上板实测。

### 0.0 上一实机验证构建：`cd88h-airplay-ids-awdl-corefp` 与 `cd88h-airplay-ids-awdl-corefp-on`（2026-12-04 09:40 构建，`-on` 变体已上板实测，由 `cd88i` 取代）
- **实机验证结论（`boot-v4-payload.bigwin-cd88h-airplay-ids-awdl-corefp-on.img`，槽位 `a`）**：
  - **主线 1（AirPlay 投屏接收）**：宿主机 MacBook Air 成功发现、配对、建链并推流音视频，但平板 `avconferenced` 因 `receiverSupports444` 默认 `true` 协商了 4:4:4 HEVC 触发 `VtHost` `-12910` 无法解码画面（已于 `cd88i` 修复）。
  - **主线 2（CoreFP `.so` 落盘与 helper）**：本地 `.so` 已随 `NGPUADD2` 永久解压至平板 Data 卷 `/private/var/ngpu/lib/corefp/`（`0644`），定位 `unixnu-corefp-helper` 首次加载 ELF `.init_array` 触发 `CODESIGNING / Invalid Page`（已于 `cd88i` 以 `MAP_JIT` + entitlements 修复）。
  - **主线 3（`wifip2pd` / `awdl0`）**：`setSelectedMedium(medium)` 生效，`wifip2pd` 识别 `en0`/`awdl0` 并实例化 `IO80211Driver[AWDL: awdl0]` / `AWDLInterface[awdl0]`，定位仅缺 `awdl0` IOUC Event Pipe 致 `-3903`（已于 `cd88i` 实现）。
- **基于 `cd88g-airplay-ids-awdl-on` 实机排查定位的 `wifip2pd` 接口发现修复 + 按用户要求经 `UNIXNU_COREFP_LOCAL_DIR` 打包本地 5 份 CoreFP `.so`（仅本机测试镜像、绝不入 git/PR；复用 `10.32 GiB` UEFI `boot-bigwin-m60-12g-v2.img` `ede749b45b7556d0…` / 嵌入式 v4 kernel `472370e2…`；新内核 `kernel.macho` `143,884,288` B，SHA-256 `d4821ed0c6eb2a152652b74630bfd0d72199daf8a383b0d8f4ebe17eb0dfad9b`；构建日志 `UniXNU/out/build-logs/cd88h-airplay-ids-awdl.log`）**：
  - **`awdl=1` 变体（优先实测，`boot-args` `891 / 1000 B`）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88h-airplay-ids-awdl-corefp-on.img`（`210,915,328` B，SHA-256 `0676c04ec8d41d1339de8833b5dd638c469239486fb98b0720cb5de1767df995`）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88h-airplay-ids-awdl-corefp-on.img`（`209,715,200` B，SHA-256 `fb4edfe2f55fae312ae648c6f651ac2b806d41f8d6af25aec1c698acd71af9b8`）
    - 溯源：`UniXNU/out/provenance/cd88h-airplay-ids-awdl-corefp-on.json`
  - **默认基线（`awdl=0`，`boot-args` `884 / 1000 B`）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88h-airplay-ids-awdl-corefp.img`（`210,915,328` B，SHA-256 `ef5fbe4e4794aa6f4c984b7dcf0bdc9b6669cd5a9dbe807de08171f03e043594`）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88h-airplay-ids-awdl-corefp.img`（`209,715,200` B，SHA-256 `f1c1b57077058b405d6d0e6c623d48d280b63ca2a8c312927b1a885bf94d24bd`）
    - 溯源：`UniXNU/out/provenance/cd88h-airplay-ids-awdl-corefp.json`
  - **整合基线提交**：`UniXNU @ 05ccfed`、`UniXNU-sheng @ a361ca5`、`Ath12kWifi @ 525840e`、`GopFramebuffer @ 3214cb4`、`NativeMetal @ 79eea6e`、`uefi-sheng @ 1f116c58`。
- **相对 `cd88g` 新增内容**：
  1. **`ShengEthernet::start()` 补齐 `setSelectedMedium(medium)`（`UniXNU-sheng @ a361ca5`）**：`cd88g` 实机证实 `vmm-hide=...,wifip2pd` 已彻底消除 `because virtual machine does not support Wi-Fi`，但 `wifip2pd` 随即报 `because there is no Wi-Fi`。反汇编 macOS 27 `/usr/libexec/wifip2pd` 实锤：`IOServiceMatched` 回调对每个带 `IOInterfaceName` 的接口调 `SIOCGIFMEDIA`（`0xc02c6938`）并校验 `(ifm_current & 0xe0) == 0x80`（`IFM_IEEE80211`），而 `ShengEthernet::start()` 虽发布了 `kIOMediumIEEE80211Auto`（`0x80`）并传给 `setLinkStatus()`，却漏调 `setSelectedMedium(medium)`，导致 `IOSelectedMedium=""`、`ifm_current=0`（`ifconfig` 显示 `media: <unknown type>`），`en0` 与 `awdl0` 均被 `wifip2pd` 忽略。补齐 `setSelectedMedium(medium)`（零新增虚函数/零 vtable 变更）并在 `scripts/check-wifi-awdl-host.py` 加入静态回归守护。
  2. **构建期本地打入 5 份 CoreFP `.so`（免平板 `sudo`）**：按用户要求启用 `build-boot-runtime.py` 原生环境变量 `UNIXNU_COREFP_LOCAL_DIR` 打包本地 `UniXNU/.cache/corefp/` 的 5 份已校验 ELF64 AArch64 库（`libCoreFP.so`、`libCoreADI.so`、`libFPDIFor3P.so`、`libCoreLSKD.so`、`libstoreapi.so`）至 `NGPUADD2` `lib/corefp/`；开机由 XNU `native_gpu_addon_install` 自动解压至持久 Data 卷 `/private/var/ngpu/lib/corefp/`，`unixnu-corefp-helper` 开机自动回退加载达成 `lib_loaded=true`（一次启动落盘后后续无 `.so` 镜像也可持续复用）。
- **主机验证与离线全量审计（ALL PASS，Not run on hardware）**：
  - 主机测试：`check-wifi-awdl-host.py`（69 项 + 静态不变量）、`check-vmm-hide-policy-host.py`（`162/255 B`）、`check-log-formats.py`（98 条）、`check-wifi-rx.py`、`check-wifi-association.py` 全绿。
  - 离线镜像审计（双镜像均通过）：`bootimg-contents.py` 逐字节校验 UEFI (`472370e2…`) 与 payload (`signature=0`)；`kernel.macho.gpuaddon`（`NGPUADD2`，**412** 项，`37,253,088` B）含 **5/5** SHA-256 逐字节吻合 `manifest.json` 的 `lib/corefp/*.so`、**0** 意外非固件 ELF、**19/19** Mach-O CDHash 全量命中 `kernel.macho.trustcache`（`missing=0`）、`com.apple.airplay.plist`/`com.apple.coremedia.plist`（`0644`）完整；OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载。待用户同意后 `fastboot boot` 上板实测。

### 0.0 上一实机验证构建：`cd88g-airplay-ids-awdl` 与 `cd88g-airplay-ids-awdl-on`（2026-12-04 09:00 构建，`-on` 变体已上板实测，由 `cd88h` 取代）
- **实机验证结论（`boot-v4-payload.bigwin-cd88g-airplay-ids-awdl-on.img`，槽位 `a`）**：
  - **主线 1（AirPlay 接收端）— 实机 PASS**：`ControlCenter` 监听 IPv4+IPv6 `TCP *:7000`，宿主机 MacBook Air 即时发现 `MacBook Pro` `_airplay._tcp` / `_raop._tcp`。
  - **主线 2（`FTAuthKitManager` BAA 过滤 + `TDIdentityService/register`）— 客户端实机 PASS、服务端边界确证**：`libunixnu_ids_compat.dylib`（`fca88e52…`）实机成功剥离 `akd` 返回的 3 个 `x-apple-baa-*` 头（`Final anisette headers` 从 11 降至 8，请求线上彻底零 `x-apple-baa-error`），`initializeValidation` 返回 `status=0`；在此状态下 `TDIdentityService/register` 仍返回 `status=6001`（`ServerRegistrationUnsupported`），正式确证客户端全部可修链路已打通、剩余 `6001` 属 Apple 服务端对 `Mac17,11` 的 GSX/Serial/UCRT 硬件准入边界。
  - **主线 3（`wifip2pd` / AWDL）— 通过 VM 门禁、定位 `SIOCGIFMEDIA` 缺 `setSelectedMedium`（已于 `cd88h` 修复）**：`vmm-hide=...,wifip2pd` 生效后零 `because virtual machine does not support Wi-Fi`，进入下一门禁 `because there is no Wi-Fi` 并经反汇编实锤为 `ShengEthernet::start()` 漏调 `setSelectedMedium(medium)`。
- **基于 `cd88e-airplay-ids-awdl-on` 实机测试定位出的 2 项精准修复（复用 `10.32 GiB` UEFI `boot-bigwin-m60-12g-v2.img` `ede749b45b7556d0…` / 嵌入式 v4 kernel `472370e2…`；内核 `kernel.macho` `143,884,288` B，SHA-256 `ee2a670b3581e87d2f682cc2c49d5fa5e0058c5afc6a92041dff556706042832`；构建日志 `UniXNU/out/build-logs/cd88g-airplay-ids-awdl.log`）**：
  - **默认基线（`awdl=0`，`boot-args` `884 / 1000 B`）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88g-airplay-ids-awdl.img`（`210,915,328` B，SHA-256 `0b2fbc8f35de6ad42440a7f9559c2a5372c95188010fc4e7122a5de1a343b322`）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88g-airplay-ids-awdl.img`（`209,715,200` B，SHA-256 `724a641a6b3f4e7a40614d121bd9cad4ae9d072c24678a217a07b326b61a315e`）
    - 溯源：`UniXNU/out/provenance/cd88g-airplay-ids-awdl.json`
  - **`awdl=1` 变体（`boot-args` `891 / 1000 B`）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88g-airplay-ids-awdl-on.img`（`210,915,328` B，SHA-256 `19f9aac0fe845dbff0edb52057462557877fb6ab576cdce7afa404cfa823d985`）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88g-airplay-ids-awdl-on.img`（`209,715,200` B，SHA-256 `59c4aaa15f02dfda99701321d154e02c1ab5272ec2ce2f7483ad0208a9795a06`）
    - 溯源：`UniXNU/out/provenance/cd88g-airplay-ids-awdl-on.json`
  - **整合基线提交**：`UniXNU @ 05ccfed`、`UniXNU-sheng @ c4d392b`（含 `298783a` 音频节区修复，本镜像未启用 `SHENG_STOCK_AUDIO_MANIFEST` 保持单变量验证）、`Ath12kWifi @ 525840e`、`GopFramebuffer @ 3214cb4`、`NativeMetal @ 79eea6e`、`uefi-sheng @ 1f116c58`。
- **相对 `cd88e` 新增的 2 项精准修复**：
  1. **`wifip2pd` 加入 `vmm-hide=`（`UniXNU-sheng @ c4d392b`，打通 AWDL / AirDrop XPC）**：`cd88e-airplay-ids-awdl-on` 实机排查证实 `/usr/libexec/wifip2pd` 是全系统唯一因 `kern.hv_vmm_present == 1` 拒绝 XPC 的进程（每 5 秒以 `Rejecting XPC connection ... because virtual machine does not support Wi-Fi` 拒绝 `airportd` / `sharingd` / `rapportd` / `ControlCenter`）。在 `package/BootWatchdogPolicy.c` 的 macOS `PE_builtin_boot_args` `vmm-hide=` 追加 `,wifip2pd`（14 进程，`162 / 255 B`，iPadOS 不变），并同步更新 `scripts/check-vmm-hide-policy-host.py`（ASan/UBSan + 内核匹配函数实测 PASS）。
  2. **`FTAuthKitManager` 回调层剥离 `akd` BAA 错误头（`UniXNU @ 05ccfed`）**：`cd88e` 实机 `identityservicesd` 细粒度日志显示 `IdsCompat` 已消除 `IDSBAASignerErrorDomain Code=4`（`sepk`）并让 Swift 签名层过滤掉 `x-apple-baa-*`，但 `FTMessageDelivery_HTTP` 在签名**前**还会额外调用一次 `FTAuthKitManager -anisetteHeadersForRequest:completionBlock:`，仍从 `akd` 收到 `x-apple-baa-error` / `x-apple-baa-time` / `x-apple-baa-version`。在 `UniXNU/scripts/ids-compat/IdsCompat.mm` 补齐 `FTAuthKitManager -anisetteHeadersForRequest:completionBlock:` 与 `-anisetteHeadersWithSigningData:completion:`（均为单参数 `void (^)(NSDictionary *)`）的回调过滤，在 SEP 不可用时剥离 `x-apple-baa-*` / `x-apple-host-baa-*` 同时保留全部 `X-Apple-I-MD*` / `X-Apple-I-SDID` Anisette 头，并遵守 `UNIXNU_IDS_COMPAT_BAA_COMPAT=0` 逃生开关。
- **主机验证与离线全量审计（ALL PASS，Not run on hardware）**：
  - 主机测试：`UniXNU/tests/macos` **74/74 PASS**（含新增 `FTAuthKitManager` BAA 头过滤与 kill-switch ASan/UBSan 测试）、`UniXNU/tests/build` **59/59 PASS**、`check-vmm-hide-policy-host.py`（`162 / 255 B`，14 进程）、`check-boot-watchdog-policy.py`、`check-fairplay-diag-export-host.py`、`check-log-formats.py`（98 条）全绿。
  - 离线镜像审计（双镜像均通过）：`bootimg-contents.py` 逐字节校验 UEFI (`472370e2…`) 与 payload (`signature=0`)；`kernel.macho` 含 `rapportd,ControlCenter,wifip2pd` 与 AWDL `AirLink` / `IO80211VirtualInterfaceRole` / 国家码同步字符串；`kernel.macho.gpuaddon`（`NGPUADD2`，**407** 项，`17,310,088` B）含 **0** 非固件 ELF、**19/19** Mach-O CDHash 全量命中 `kernel.macho.trustcache`（`missing=0`，与 `owner-trust.bundle` `451,748` B 逐字节一致），含新版 `lib/libunixnu_ids_compat.dylib`（`105,248` B，`arm64e`，0 `__mod_init_func`，CDHash `fca88e5218cb9b26c41728c6cce579132312d1d2`）、`bin/unixnu-corefp-helper`（`129,808` B，纯 `arm64` 0 PAC，CDHash `f357d576…`）及 `com.apple.airplay.plist`/`com.apple.coremedia.plist`（`0644`）；OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载。待用户同意后 `fastboot boot` 上板实测。

### 0.0 上一实机验证构建：`cd88e-airplay-ids-awdl` 与 `cd88e-airplay-ids-awdl-on`（2026-12-04 构建，`-on` 变体已上板实测，由 `cd88g` 取代）
- **实机验证结论（`boot-v4-payload.bigwin-cd88e-airplay-ids-awdl-on.img`，槽位 `a`）**：
  - **主线 1（AirPlay 接收端）— 实机 PASS**：`ControlCenter` 监听 `TCP *:7000 (LISTEN)`（IPv4 + IPv6）并输出 `[AirPlayReceiverKit] Receiver server started successfully.`；局域网宿主机 MacBook Air 即时发现 `_airplay._tcp` / `_raop._tcp` 并与 `:7000` 完成 HTTP `200` 通信。同期 `IPConfiguration` 全程零 `RouterARPTimedOut`（确认 `cd88d` BPF ARP 修复实机干净）。
  - **主线 3（AWDL / AirDrop）— `awdl0` 拉起且 `en0` 零回退，定位唯一阻断（已于 `cd88g` 修复）**：`awdl0` 正常创建且 `UP/RUNNING`，`en0` 流量稳定，`rapportd` BLE 扫描已持续发现周边 Apple AirDrop 设备；唯一阻断是 `/usr/libexec/wifip2pd` 未列入 `vmm-hide=`，持续拒绝 `airportd`/`sharingd`/`rapportd`/`ControlCenter` 的 XPC 连接。
  - **主线 2（Phase B CoreFP + IDS BAA）— 部分 PASS + 新发现（已于 `cd88g` 加固）**：`unixnu-corefp-helper` 以 `0666` socket + 自动建 `/private/var/db/unixnu-corefp` + `iokit` 设备 ID 正常运行（UID 501 IPC 通；`.so` 投放因平板 `sudo` 需密码且传到第 4 个 `.so` 时平板断网/休眠中断，待唤醒后补传并由用户在平板终端执行一条 `sudo install` 落盘到持久卷）。`identityservicesd` 内 `IDSBAASigner` 已切换至 `Code=8`（不再调 `sepk`），`initializeValidation` 返回 HTTP 200，Swift 签名层已过滤 `x-apple-baa-*`，但 `FTMessageDelivery_HTTP` 预签名 `FTAuthKitManager` 调用仍从 `akd` 收到 `x-apple-baa-error`（已在 `cd88g` 补齐回调剥离）；`TDIdentityService/register` 本次仍返回 `status=6001`（`ServerRegistrationUnsupported`），待 `cd88g` 复测确认是否受服务端 GSX/UCRT 策略边界约束。
- **双镜像产物（复用 `10.32 GiB` UEFI `boot-bigwin-m60-12g-v2.img` `ede749b45b7556d0…` / 嵌入式 v4 kernel `472370e2…`；内核 `kernel.macho` `143,884,288` B，SHA-256 `469a0f384c9b858058b21221e45093a29123a57cfd32b51ede97e2081bd3c7f0`；构建日志 `UniXNU/out/build-logs/cd88e-airplay-ids-awdl.log`）**：
  - **默认基线（`awdl=0`，`boot-args` `884 / 1000 B`）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88e-airplay-ids-awdl.img`（`210,915,328` B，SHA-256 `929099718e197bc9b4ea6a0837ecf387134bfe15772dff70213c4be8f9016da4`）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88e-airplay-ids-awdl.img`（`209,715,200` B，SHA-256 `6e83bcacd8787cbc7d5956b2c9c7508f6f1e586dd21aac26d7c918bc25562391`）
    - 溯源：`UniXNU/out/provenance/cd88e-airplay-ids-awdl.json`
  - **`awdl=1` 变体（`boot-args` `891 / 1000 B`）**：
    - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88e-airplay-ids-awdl-on.img`（`210,915,328` B，SHA-256 `5e8ad54fa2f2ea761199b35163567dd4f9ee9629faf8fd43cb6cd4a633990288`）
    - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88e-airplay-ids-awdl-on.img`（`209,715,200` B，SHA-256 `52d808130b20c66ff54d147482c05f73e1c292f0bf3bb820765e73e91be336e0`）
    - 溯源：`UniXNU/out/provenance/cd88e-airplay-ids-awdl-on.json`
  - **整合基线提交**：`UniXNU @ 76e7f3e`（含 `2e0a551` 与 `GopFramebuffer @ 3214cb4`）、`UniXNU-sheng @ 05dd220`（含 `c166dd6` 与 `abdad6d`）、`Ath12kWifi @ 525840e`、`NativeMetal @ 79eea6e`、`uefi-sheng @ 1f116c58`（完整继承 `cd88e-airplay-clone-fix` 的 AirPlay 30 fps 软编 6 项配置与平板镜像从屏不冻结修复）。
- **本轮并行推进的 3 条主线（均已独立上游核查、无现成修复、BSD-2-Clause-Patent 清洁室实现）**：
  - **主线 1 — AirPlay 接收端启用（`UniXNU-sheng @ abdad6d`）**：
    - 上游核查：查过本地与 GitHub `UniXNU/*`（`vmm-hide` 仅 `#150`/`#324`/`SoftwareAES#3`，无 `ControlCenter`/`AirPlayReceiver`）、`CrossDarwin/*`、`rponeawa/*`，均无现成修复。
    - 根因与修复：核实 macOS 27.3 下唯一拦截 AirPlay 接收端并监听 `*:7000` 的进程是 `ControlCenter`（`AirPlay Receiver.app` 不读 `hv_vmm_present` 且不启动服务；`AirPlayReceiver.framework` 内其余 VM 检查同在 `ControlCenter` 进程内，无前置 MobileGestalt/FairPlay/`awdl0` 阻断；`cd88d` 软编 prefs 仅作用于发送端）。在 `package/BootWatchdogPolicy.c` macOS `PE_builtin_boot_args` 的 `vmm-hide=` 追加 `,ControlCenter`（`153 / 255 B`，13 进程，iPadOS 不变），新增 `scripts/check-vmm-hide-policy-host.py` 提取并测试内核匹配函数。
    - **验证（PASS，Not run on hardware）**：`check-vmm-hide-policy-host.py`（ASan/UBSan `OSX=1/0`）、`check-boot-watchdog-policy.py`、`check-fairplay-diag-export-host.py`、`check-log-formats.py`（98 条）及 `BootWatchdogPolicy.c` `arm64e` 目标编译（78/78 符号一致、`__text` 4104 B 不变）全绿。
  - **主线 2 — Phase B CoreFP/ADI/FPDI 完整 IPC + IDS BAA 优雅降级 + `stage-corefp.py --deploy-ssh`（`UniXNU @ 76e7f3e` + 本仓 [`scripts/stage-corefp.py`](scripts/stage-corefp.py)）**：
    - 上游核查：查过 `UniXNU/UniXNU`（仅 `#324` FairPlayIOKit/vmm-hide，无 corefp-helper/ids-compat/NAC/BAA PR）、`CrossDarwin/UniXNU_macOS`（`4a671773`）、`CrossDarwin/macOS-ForSheng`（`ca57db73`）、`rponeawa/UniXNU`（`0c1bac3d`），无现成实现。
    - `TDIdentityService.woa/wa/register status=6001` 端到端取证结论：对比平板 `cd88c` 与真机 Apple Silicon MacBook Air（`status=0`）并反汇编 `identityservicesd`/`IDS`/`IDSFoundation`/`FTServices`/`fairplaydeviceidentityd` 证实——`identityservicesd` 静态链接的 `libNAC.a` **在平板上已经全通**（2385 B 证书 → `NACInit` → `initializeValidation status=0` → `NACKeyEstablishment` → `NACSign` 产出 389 B `validation-data`；若 NAC 签名无效服务端会返回 `6004` `"*** Absinthe Error from Server ***"`，而非 `6001`）。客户端层面关键差异在于无 SEP 硬件时 `DeviceIdentityIsSupported()` 仍返回 `YES`，导致 `akd` 附带 `x-apple-baa-error`、`IDSBAASigner` 宣称 `isBAASupportedHeaderValue="1"` 并触发 `sepk: unable to generate key`（`IDSBAASignerErrorDomain Code=4`）。同时查实 `libCoreFP.so` 不导出 `NACInit`/`NACSign`，而是与 `libstoreapi.so`/`libCoreADI.so`/`libFPDIFor3P.so`/`libCoreLSKD.so` 提供真实 Apple FairPlay SAP v200、CoreADI、FPDI 与 KD/FPS；且原 `unixnu-corefp-helper` 存在 root 下 `chmod 0600` 阻塞 UID 501 / `_fpsd` 访问（`EACCES`）、未自动建 `--adi-root`、硬编码 ID 及缺 ADI/FPDI 生命周期 IPC 等问题。*（边界说明：客户端关闭无效 SEP BAA / `x-apple-baa-error` 可将 `identityservicesd` 切回无 T2 Mac 路径；但若 Apple 服务端仍对 `Mac17,11` 强制校验证书链 UCRT 或 GSX 原厂 Serial/MLB，则非任何第三方 `.so` 可在软件层伪造。）*
    - 实现：`UniXNU/scripts/corefp-helper/{corefp_ipc.h,corefp_ipc.c,main.c,x18_trampoline.h}` 默认 socket 权限改 `0666`（支持 `--socket-mode`）、`mkdir_p` 自动创建 `--adi-root`、由 `IODeviceTree:/chosen`（`unique-chip-id`/`mac-address-wifi0`）→ `gethostuuid()` → fallback 经 `CC_SHA256` 派生确定性 `android_id` 与 `FairPlayHWInfo_`（支持 `--device-id`）、新增严格走 `corefp_x18_call*` 的操作码 `15–28`（`SAP_PRIME`/`SAP_PROCESS_RESPONSE`、全套 `ADI_PROV`/`OTP`/`SYNC`/`ERASE`/`ROUTING`、全套 `FPDI_CREATE`/`INIT`/`SETUP`/`SIGN`/`DESTROY`）；`UniXNU/scripts/ids-compat/IdsCompat.mm` 在 `isSepUnavailable()` 时优雅降级 `IDSBAASigner -isDeviceIdentitySupported` → `NO`（`isBAASupportedHeaderValue="0"`）与 `FTIDSMessage`/`IDSBaseMessage`/`IDSInitializeValidationMessage -wantsBAASigning` → `NO`（可控开关 `UNIXNU_IDS_COMPAT_BAA_COMPAT=0`，使 `FTMessageDeliveryAnisetteSigner` 自动过滤 `x-apple-baa-*` 错误头并保留全部 `X-Apple-I-MD*`），新增 500 ms 非阻塞后台 `unixnu-corefp-helper` 状态探针，保持 `arm64e` `-Wl,-no_inits` 与软 P-256/Kyber1024；[`scripts/stage-corefp.py`](scripts/stage-corefp.py) 新增默认 dry-run、需显式 `--execute --ssh-target` 才执行的 `--deploy-ssh` 原子投放与远端 SHA-256/状态核验流程。
    - **验证（PASS，Not run on hardware）**：`UniXNU/tests/macos` **74/74 PASS**（含 `test_corefp_helper.py` 5/5 与 `test_ids_compat.py` 3/3：ASan/UBSan、跨进程 `arm64e` dylib ↔ 纯 `arm64` helper IPC、0 条 PAC 指令、`-Wl,-no_inits` 4K 签名）、`UniXNU/tests/build` **59/59 PASS**；宿主机直连真实本地 `UniXNU/.cache/corefp/*.so` 实测 `stage-corefp.py --verify --deploy-ssh --restart-ids` PASS（`socket_mode=0666`、`device_id_source=iokit`、`FPDI_CREATE=464 B`、`ADI_STATUS=-45061`）、实时 Apple FairPlay SAP v200 握手与 501 B 签名 PASS（`cert=2385 B, ex1=354 B, srv=1428 B, ex2_rv=0, sig=501 B`）及 4/4 安全拒绝测试 PASS。
  - **主线 3 — Phase C M-C3 软件 `awdl0` + WCN7850 实时 AWDL 收发 + CN 社交信道 + macOS 27 `wifip2pd`/`CoreWiFi` 对齐（`Ath12kWifi @ 525840e` + `UniXNU-sheng @ 05dd220`）**：
    - 上游核查：查过 `UniXNU/*`（仅 `#328`/`#343`）、`UniXNU-sheng`、`Ath12kWifi`（`#1`–`#16`）、`CrossDarwin/*`、`rponeawa/*`，均无 M-C3 实现。
    - 实现：`Ath12kWifi @ 525840e`（9 文件）补齐 P2P_DEVICE 同频/异频 `params.offchan=true` ROC 调度、严格受 `nw_awdl_bridge_is_active()`（`awdl=0` 默认关闭、0 静态 `.bss` 增长）门控的 `ath12k` ROC 混杂/离信道数据帧 TX 与 WCN7850 RXDMA 未关联 AWDL 数据帧投递、32 槽动态环形缓冲、国家码感知社交信道表（`CN`: ch 6+149 master=149、`XX`: 6+149+44、`US/CA`: 6+44+149、`EU/JP`: 6+44）与 IPv6 mDNS/ICMPv6/AirDrop TCP 8770 调度提权；`UniXNU-sheng @ 05dd220`（4 文件 + 子模块指针）修正 `awdl0` 的 `IO80211VirtualInterfaceRole="AirLink"`（移除错误 `"AWDL"` 与 `IO80211InterfaceRole`），在 `awdl=1` 下于 `en0` 暴露 `CAP_AWDL`（bit 32，bit 72 NAN 清零）与 `VIRTUAL_IF_CREATE(94 role=6)`/`DELETE(95)`，对齐全部 macOS 27 AWDL IOCTL/事件 ID（`AWDL_SYNC_STATE=46`、`DRIVER_AVAILABLE=55`、`SYNC_CHANSEQ=129` 400 B、`PEER_TRAFFIC_REG=164` 184 B、放行 `239`/`244` 仅拦截真 NAN 范围），补齐 802.11d 国家码同步与 RX 计数/`bpf_tap_in`（零重复 macOS `bpf_tap_out`、零新增 vtable 槽位）。
    - **验证（PASS，Not run on hardware）**：`Ath12kWifi` `test-awdl-proto.py`（213 项，15 补丁 `--fuzz=0`）、`test-p2p-awdl.py`（683 断言）、`test-mainline-runtime.py`、`test-cfg80211-control.py`、`test-buffers.py`（`live DMA: 0`）；`UniXNU-sheng` `check-ath12k-exports.py`（33/33）、`check-wifi-awdl-host.py`（69 项，`sleep-ack=0 ms`）、`check-wifi-rx.py`（`eth=1/0`）、`check-wifi-association.py`、`wifi_tx_host.cpp`（ASan/UBSan `-Werror`）、`check-log-formats.py`（98 条）；macOS 27.3 `arm64e` 编译 + `ShengEthernet.o` PAC vtable 核验（`__DATA,__const` 9328 B 不变）+ `check-mainline-link.py`（`128 objects; 13 XNU imports; 0 missing imports; 0 duplicate definitions`）全绿。
- **离线全量审计（双镜像 ALL PASS）**：
  - `bootimg-contents.py` 核验双 v4 镜像（`signature=0`，UEFI 与 payload SHA-256 逐字节匹配）；`boot-args` 默认 **`884 / 1000 B`**（无 `awdl=1`）、`-on` 变体 **`891 / 1000 B`**（含 `awdl=1`）。
  - `check-mainline-link.py`：`128 objects; 13 XNU imports; 0 missing imports; 0 duplicate definitions`；`WifiNet.o` 与 `WifiAwdl.o` 均仅引 `_bpf_tap_in`；`kernel.macho` 含全部 11 项关键导出符号与全部 12 项特性串（含 `rapportd,ControlCenter`、`AirLink`、`IO80211VirtualInterfaceRole`、`awdl: country synced to %c%c (master_ch=%u)` 等）。
  - 双载荷 `NGPUADD2`（**407** 项，`17,307,640` B）与 `owner-trust.bundle`（`451,748` B，与 `kernel.macho.trustcache` 逐字节一致）：**0** 个非固件 ELF（零专有 `.so` 入镜像）；全部 **19/19** addon Mach-O CDHash 在 trustcache 内（**`missing=0`**），含新版 `bin/unixnu-corefp-helper`（`129,808` B，纯 `arm64` 0 PAC，`f357d576…`）、新版 `lib/libunixnu_ids_compat.dylib`（`102,256` B，`arm64e` `-Wl,-no_inits`，`80240196…`）、`NativeAdrenoMetal`（`ab639912…`）、`libunixnu_music_bridge.dylib`（`32f02dc0…`）、`sheng-fp-login-policy`（`554a4579…`）、`xiaomi-pen-status`（`9c061e59…`）；`com.apple.airplay.plist`/`com.apple.coremedia.plist`（`0644`）与 `fingerprint/bootstrap.sh`（`4,399` B）完整；OS DMG `/tmp/unixnu-os-26C5035r` 已干净卸载。待用户同意后上板实测。

### 0.1 原厂 Dolby DAP + 6 功放 HALO DSP（Mode B）：`cd88f-dolby-audio` 独立构建与 `UniXNU-sheng @ 298783a` 修复（2026-12-04，**Not run on hardware**，离线全量审计通过）
- **镜像产物（复用 `10.32 GiB` UEFI `boot-bigwin-m60-12g-v2.img` `ede749b45b7556d0…`；构建基于 `UniXNU @ 2e0a551` + `UniXNU-sheng @ c166dd6` 叠加 `298783a` 修复 + `NativeMetal @ 79eea6e` + `uefi-sheng @ 1f116c58`，不含更晚合入的 `76e7f3e`/`05dd220`）**：
  - 启动镜像：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88f-dolby-audio.img`（`210,915,328` B，SHA-256 `3964304dd321b680cabf729d64c724a4494d7166b62800b570b440d70cb338b1`）
  - 载荷：`/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/payload/payload.cd88f-dolby-audio.img`（`209,715,200` B，SHA-256 `5081e6d3b136c60c53550dc168a43d01f571c6fd3935b813ec7df8cdeb32dad7`）
  - 构建期内核：`kernel.macho`（`143,917,056` B，SHA-256 `eef55701f1ab5909f371e1a30feb84bb24670298a3bb3e33dff4260b6c10e242`，已完整打入上述独立载荷与 v4 镜像）
  - 溯源：`UniXNU/out/provenance/cd88f-dolby-audio.json`
- **原厂音频资产提取（严格位于仓库外，零专有文件入 git）**：
  - 从本地官方线刷包 `OS3.0.305.0.WNXMIXM` 的 `super.img`（`odm_a.img` EROFS）提取并逐字节校验全部 10 个文件至 `/Volumes/UniXNUBuild/stock-audio-sheng/` 并生成清单 `manifest.json`（SHA-256 `21bd3e10d0247534…`）：`Forte_acdb_cal.acdb`（`2,804,834` B）、`resourcemanager_kalama_mtp.xml`（`114,803` B）、`mixer_paths_overlay_static.xml`（`30,823` B，小米真实 6× CS35L43 混音表，非高通公版 `mixer_paths_kalama_mtp.xml`）、`cs35l43-dsp1-spk-prot.wmfw`（`38,564` B）与 6 份 per-amp WMDR 系数（`TRL/TLH/TLL/BLH/BLL/BRL`）。
- **核心修复已合入 `UniXNU-sheng @ 298783a`（临时工作树 `UniXNU-sheng-build-dolby/` 已清理）**：
  - 上游核查：查过 `UniXNU/UniXNU-sheng` `main`（`bd3fa3c`）及 `gh search prs --owner UniXNU`（`prepare-sheng-stock-audio`、`DATA_CONST`），无现成修复。
  - 根因与修复：原 `scripts/prepare-sheng-stock-audio.py` 仅将 `stock_bytes_*` 标入 `__DATA_CONST,__const`，导致 182 条控制名字符串落入 `__TEXT,__cstring`（`2,320` B）并触发 macOS 27 `XnuPrelink` `__PRELINK_TEXT` 溢出 `224` B，同时 67.6 KiB 含指针只读元数据表落入可写 `__DATA,__const`。`298783a` 将去重后的 `stock_str_*` 及 `stock_firmware` / `stock_{TRL..BRL}` / `stock_controls` / `stock_subgraphs` / `native_stock_audio` 全部放入 `__DATA_CONST,__const`，使 `ShengStockAudioData.o` 对 `__TEXT` 与可写 `__DATA` 的增量均降为 **`0 B`**（`__DATA_CONST,__const = 115,392 B`），并在 `scripts/check-stock-build-host.py` 补充生成源码注解与 Darwin `size -m` 节区回归守护。
  - **主机验证（ALL PASS，Not run on hardware）**：`check-stock-import-host.py`（16/16）、`check-stock-build-host.py`（空描述符 + 锁定 manifest + 节区守护双 PASS）、`check-audio-stock-host.py`（321 + 59,547）、`check-audio-lifecycle-host.py`（25,264）、`check-audio-enhancement-host.py` 全绿。
- **离线全量审计（PASS）**：
  - 直接解析 `cd88f-dolby-audio` 内核 `_native_stock_audio`（`__DATA_CONST`）与 chained fixups：`available=1`、4 子图 `[0xb0000002, 0xb0000008, 0xb000001c, 0xb0000001]`、29 模块（`graph_bytes=2744`）、162 校准块（`calibration_bytes=7224`）、Dolby DAP `iid=0x4615`（7 个防抽吸动态 PID `0x10738/0x1073c/0x1073d/0x108e5..0x108e8` 全部 `1 -> 0`，保留原厂静态调音与 Virtual Bass `vbon`）、`48 kHz / 24-bit / 4-ch TDM`（`6.144 MHz BCLK`）、55 固件段 / 182 控件 / 6 功放系数 `326/313/327/313/326/326`、全部指针 rebase 校验通过；`boot-args` `884 / 1000 B`、`NGPUADD2` 407 项、**19/19** addon Mach-O CDHash 命中 trustcache（`missing=0`）、0 非固件 ELF、OS DMG 已卸载。后续在 `UniXNU-sheng @ 298783a+` 直接带 `SHENG_STOCK_AUDIO_MANIFEST=/Volumes/UniXNUBuild/stock-audio-sheng/manifest.json` 构建即可将 Mode B 与 `cd88e-airplay-ids-awdl` 合并打包。

### 0a. 上一未上板构建：`cd88e-airplay-clone-fix`（2026-12-04 00:22 构建，已被 `cd88e-airplay-ids-awdl` 超集取代）
- **镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88e-airplay-clone-fix.img`（`210,915,328` B，SHA-256 `9015ab55b0119d1e110ab7eb98020a785a95542f59b4f909bf0d32162abf4541`；复用 `10.32 GiB` UEFI `boot-bigwin-m60-12g-v2.img` `ede749b4…`；新内核 `kernel.macho` `143,884,288` B，SHA-256 `6f157b04a98443216250697f6fd52b33c402d12e9a1e1effbdb3b59eb21d1513`；载荷 `payload.cd88e-airplay-clone-fix.img` `209,715,200` B，SHA-256 `d65f993c349db659de91a7773e2196ff177325c061b8315c15833440c6bbaaa2`；溯源 `UniXNU/out/provenance/cd88e-airplay-clone-fix.json`；默认 `awdl=0`）。
- **在 `cd88d` 基础上整合的 3 项 AirPlay 实机修复（查过上游 `UniXNU/*`、`UniXNU/GopFramebuffer` PR `#1`–`#13`、`CrossDarwin/*`、`rponeawa/*`，均无现成修复）**：
  - **AirPlay 软编零前瞻 30 fps 全量配置固盘（`UniXNU @ 2e0a551`）**：
    - 根因与实机验证：`cd88d` 实机排查发现 `AppleH264SW` 在默认 `EncoderUsage = 20`（`'airplay'`）下需缓冲 13 帧前瞻才吐出首帧，与 `FigVirtualDisplayProcessor` 默认 `wirelessdisplay_encodermaxframes = 3` 形成死锁（`fvdp_shouldDropFrame: pending (3) == limit (3)` → `Bytes 0`）。反汇编 `MediaToolbox::prefsGetH264EncoderUsageIfValid`（`0x19f7a5c6c`）并在平板实测 `VideoToolbox` 验证 `'facetime'`（`EncoderUsage = 1`）开启零前瞻实时模式（1080p 软编 `37.4 fps`），实机热写全部 6 项 `com.apple.coremedia.plist` 后 `AirPlayXPCHelper` 稳定输出 **`Submits 30 | Encodes 30 | EncDrops 0 | Bytes 83K–264K/s`**，接收端 Mac 画面与光标流畅显示。
    - 实现：更新 `UniXNU/scripts/build-boot-runtime.py` 的 `airplay_sw_encoder_prefs()` 与 `UniXNU/tests/build/test_airplay_sw_encoder_prefs.py`，在 `NGPUADD2` 中完整打包 6 项已实机验证键值（`wirelessdisplay_enable_hw_acc=False`、`wirelessdisplay_encoder_codec_type='avc1'`、`wirelessdisplay_encoder_input_pixel_format='420f'`、`wirelessdisplay_writeback_pixel_format='420f'`、`wirelessdisplay_encoderusage='facetime'`、`wirelessdisplay_encodermaxframes=8`），并同步更新 `drivers/GopFramebuffer` 子模块指针至 `3214cb4`。
  - **平板镜像从屏冻结与本机光标不刷新修复 — `GopFramebuffer`（`UniXNU/drivers/GopFramebuffer @ 3214cb4`）+ `QuartzCore` `text_fixups`（`UniXNU-sheng @ c166dd6`）**：
    - 根因与反汇编实证：`cd88d` 两次投屏期间（`Display 5`/`Display 6` 为主、`Display 1` 为镜像克隆）`WindowServer` 每帧均报 `failed to copy main layer`（`7,575` 次 / `3,831` 次，100% 丢帧），导致平板内屏画面完全静止、无光标更新且与接收端不同步。反汇编平板 `QuartzCore` 证实 `IOMFBDisplay::clone_update()`（`0x18e1fde04..0x18e1fde50`）在无 `AppleM2ScalerCSC` 硬件（`CA::ScalerUtil::get_io_service() == 0`）时本已自动置 `flags |= 0x800` 走 `MetalContext::copy_surface()` GPU 拷贝，但同时被两处拦死：`IOMFBDisplay::copy_surface()`（`0x18e1e2bc4..0x18e1e2bd8`）只要 `(flags & 0xb000) | colorRemapMode != 0` 即清零 `can_use_gpu`：① `NativeLegacyDisplay.cpp:2283` 默认 `colorRemapMode = 6`（真实 Apple Silicon Mac 返回 `0`）；② `0x18e1fde50` 执行 `orr w3, w22, w8, lsl #12`（`w8 = CADeviceIsVirtualized() == 1`）置位 `0x1000`（与 `board.toml:280` `0x5de1134` 同属 `CADeviceIsVirtualized()` 误判）。
    - 实现：`GopFramebuffer @ 3214cb4` 将 `NativeLegacyDisplay::colorRemapMode` 默认值改为 `0`；`UniXNU-sheng @ c166dd6` 在 `board.toml` 的 `text_fixups`（走 ADT `/chosen/text-fixups`，不占 `boot-args` 字节）新增 `"dyld_shared_cache_arm64e.03,5dfde50,c332082a,e303162a"`（`orr w3, w22, w8, lsl #12` → `mov w3, w22`）。
    - 关于“主/从颠倒与 HiDPI”：实机 `ControlCenter` / `WindowServer` 日志证实 macOS 原生屏幕镜像首次连接 1080p AirPlay 接收端默认选「优化为：接收端」（接收端为主 `1920x1080 1x`、内置屏为从）并持久化在 `/Library/Preferences/com.apple.windowserver.displays`；在系统设置→显示器或菜单栏屏幕镜像下拉中切换「优化为：UniXNU Display」即可让平板保持 HiDPI（`1524x1016 @2x`）主显示，`SkyLight` 的 `WSDisplayStreamGetDisplayForUnit` → `displaystream_get_airplay_mirror_master` 会直接从 `Display 1` 经 Metal `SLContentStream` 采集推流。
- **主机验证（ALL PASS，Not run on hardware）**：`UniXNU/tests/build` **59/59 PASS**、`UniXNU/tests/macos` **72/72 PASS**、`GopFramebuffer/Test/check-console-handoff.py` PASS、`check-system-framebuffer-client.py` PASS、`board.toml` 3 项 `text_fixups` 格式校验 PASS。
- **离线全量审计（PASS）**：
  - `bootimg-contents.py` 校验 v4 镜像与 `10.32 GiB` UEFI（`472370e2…`）+ `payload.cd88e-airplay-clone-fix.img`（`d65f993c…`）一致；`boot-args` 长度 **`884 / 1000 B`**（默认 `awdl=0`）。
  - `kernel.macho.adt`（`18,564` B，SHA-256 `675aa7b1…`）逐字节核实 `/chosen/text-fixups` 含全部 3 条精确补丁（`5de1134`、`5dfde50`、`appstoreagent:6d3388`）。
  - `NativeLegacyDisplay.o` 反汇编核实 `__ZN19NativeLegacyDisplayC2EPK11OSMetaClass` 以 `str wzr, [x0, #0x295c]` 初始化 `colorRemapMode = 0`。
  - 编译产物 `ath12k-wifi` 链接核验：**`128 objects; 13 XNU imports; 0 missing imports; 0 duplicate definitions`**；`kernel.macho` 确认含 `_bpf_tap_in`、`_bpf_tap_out`、`_nw_wifi_teardown_pending`、6 个 `_nw_wifi_awdl_*`、`_qbt_set_wifi_coex`、`_native_aks_soft_screen_lock`、`_native_legacy_display_allocate`。
  - `NGPUADD2`（**407** 项，`17,300,720` B，SHA-256 `fd9dbe85…`）确认含 `Library/Preferences/com.apple.airplay.plist`（`0644`）与完整 6 键 `Library/Preferences/com.apple.coremedia.plist`（`0644`）、**0** 个非固件 ELF、纯 `arm64`（0 PAC）`unixnu-corefp-helper`、全部 **19/19** addon Mach-O CDHash 在 `kernel.macho.trustcache` 内（**`missing=0`**）；OS DMG 已干净卸载。待用户同意后上板实测。

### 0b. 上一实机测试构建：`cd88d-wifi-bpf-airplay-sw`（2026-12-03 22:05 构建，**已上板实测，验证 AirPlay 30 fps 软编突破并定位平板克隆冻结根因**，已被 `cd88e` 取代）
- **镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88d-wifi-bpf-airplay-sw.img`（`210,915,328` B，SHA-256 `cc31d488387354eb38dea635e6476f7348d5d64d62cd05035bdf5cbe84d35f30`；复用 `10.32 GiB` UEFI `boot-bigwin-m60-12g-v2.img` `ede749b4…`；溯源 `UniXNU/out/provenance/cd88d-wifi-bpf-airplay-sw.json`；默认 `awdl=0`）。
- **实机验证结果（On hardware）**：
  - **开机 Wi-Fi BPF/ARP**：启动阶段 `RouterARPTimedOut` 降为 0（手动 2.4G→5G 切频体感确认待在 `cd88e` 一并验收）。
  - **AirPlay TCP + `AppleH264SW` 软编 30 fps 突破 PASS**：热写 6 项 `com.apple.coremedia.plist` 后接收端 Mac 稳定 `30 fps / 0 drops / 83K–264K/s` 显示实时桌面与光标。
  - **现场定位并转入 `cd88e` 修复的问题**：`WindowServer` `IOMFBDisplay::clone_update` 因 `colorRemapMode=6` 与 `0x18e1fde50` `CADeviceIsVirtualized()<<12` 导致 `failed to copy main layer`（`7,575` / `3,831` 次），使平板作为镜像从屏时画面静止且无光标更新。
- **在 `cd88c` 基础上整合的 3 项改动（均已做上游核查）**：
  - **项 1 — Wi-Fi 2.4G→5G 切频 60 s 状态栏/设置同步延迟修复（`UniXNU-sheng @ fff060f`）**：
    - 上游核查：查过 `UniXNU/*`（`gh search prs --owner UniXNU 'bpf'` 仅无关 PR `#151`）、`CrossDarwin/*`、`rponeawa/*`，无现成补丁；`UniXNU/docs/devices/evb10.md` 曾记录同类 `64 s` ARP/BPF 根因。
    - 根因与修复：`WifiNet::on_rx_packet()` 与 `WifiAwdl::onAwdlRx()` 绕过 `IONetworkInterface::inputPacket()` 直接调 `ifnet_input()`，从未触发 `bpf_tap_in()`，导致 `IPConfiguration` 的 `arp_client_detect()` 无法通过 `/dev/bpf` 收到路由器 ARP 应答，触发 `RouterARPTimedOut : TRUE` 并卡住 IPv4 发布与状态栏/系统设置同步整整 60 s。在两处 `mbuf_adj(m, 14)` 剥离以太网头之前补调 `bpf_tap_in(ifp, DLT_EN10MB, m, nullptr, 0)`（空闲时 XNU `ifp->if_bpf == NULL` 无锁秒返）；实测反汇编核实 macOS 27.3 `IONetworkInterface::dequeueOutputPackets`（`0xfffffe000acaa4f0..514`）已在 TX 路径调用 `feedPacketOutputTap`，因此 `WifiNet::if_output()` 中 `bpf_tap_out()` 仅在 `#if !(defined(SHENG_WIFI_ETHERNET) && SHENG_WIFI_ETHERNET)`（原始 ifnet / iPadOS）下生效，避免 macOS 重复 TX tap。
    - **主机验证（PASS，Not run on hardware）**：`check-wifi-rx.py`（`[eth=1]` 与 `[eth=0]` 均 PASS，覆盖单帧、42 B `0x0806` ARP 应答帧、4096 B 分片链与丢包排除）、`wifi_tx_host.cpp`（ASan/UBSan `-Werror` 下 `SHENG_WIFI_ETHERNET=0` `bpf_tap_out=6`、`SHENG_WIFI_ETHERNET=1` 零重复 tap）、`check-wifi-awdl-host.py`（36 项 + `WifiAwdl.cpp` RX BPF 顺序断言）、`check-wifi-association.py` 与 `check-log-formats.py`（98 条）全绿。
  - **项 2A — AirPlay 屏幕镜像 / 拓展屏幕黑屏修复：TCP + `AppleH264SW` 软编码（`UniXNU @ 0085c7a`）**：
    - 根因与反汇编实证：`cd88c` 实机日志确认 `WindowServer` / `NativeMetal` 零崩溃且握手成功，但 `AVConference` UDP 镜像路径（`APEndpointStreamScreenUDP` → `VCPRealtimeEncoder` `'ftvh'`）硬编码依赖 SM8550 缺失的 Apple AVE 硬件编码器，导致 `Enc_fps=0.00, Tx_fps=0.00` 黑屏。反汇编 `AirPlaySupport` / `AirPlaySender` / `MediaToolbox` 并在宿主机 macOS 实测 `VideoToolbox` 验证：置 `/Library/Preferences/com.apple.airplay.plist` `AVConfBasedMirroringSenderAllowAllDevices = false` 使 `APSHasUDPMirroringSenderSupport()` 返回 `false`，切换至经典 TCP `APEndpointStreamScreen`（`FigVirtualDisplayProcessor` `'avc1'`）；置 `/Library/Preferences/com.apple.coremedia.plist` `wirelessdisplay_enable_hw_acc = false` 使 `fvdp_ensureEncoderAndPools` 向 `VTCompressionSessionCreate` 传 `EnableHardwareAcceleratedVideoEncoder = false`，由系统内置 `AppleH264SW.bundle` 完成软编码（主机全 4 种像素格式 `420f`/`420v`/`444f`/`BGRA` 编码返回 `0` 且成功出帧；不影响 `QcomIris` 硬件视频解码、AirPlay 音频与 AirPlay 接收端）。
    - 实现：`UniXNU/scripts/build-boot-runtime.py` 新增 `airplay_sw_encoder_prefs()`，在 `macos27` 的 `NGPUADD2` 中打包 `Library/Preferences/com.apple.airplay.plist` 与 `Library/Preferences/com.apple.coremedia.plist`（默认开启，未来启用硬编时可通过 `runtime.airplay_sw_encoder=false` 关闭），由内核在 `launchd`/`cfprefsd`/`AirPlayXPCHelper` 启动前以 `0644` 写入 `/Library/Preferences/`，规避 `APSHasUDPMirroringSenderSupport` 的 `dispatch_once` 竞态。
    - **主机验证（PASS，Not run on hardware）**：`UniXNU/tests/build` 全量 **59/59 PASS**（含新增 `test_airplay_sw_encoder_prefs.py` 校验载荷内容与 `addon-add-dir.py` `0644` 打包往返）。
  - **Focus Pen 交互优化整合入镜像（`UniXNU-sheng @ 9810860` + `ShengHidInput @ 06d783c`）**：
    - 上游核查：查过 `UniXNU/*`、`CrossDarwin/*`、`rponeawa/*`，无现成 BLE 低延迟协商/笔画状态机/统一电量实现；方案落盘 [`docs/superpowers/plans/2026-12-03-focus-pen-interaction-optimization.md`](docs/superpowers/plans/2026-12-03-focus-pen-interaction-optimization.md)，清洁室 `BSD-2-Clause-Patent` 适配自 [`Allenwdk/NativeFocusPenPro`](https://github.com/Allenwdk/NativeFocusPenPro)（`30cd94f`）。
    - 核心改动：`ShengHidInput @ 06d783c`（抬笔点坐标冻结、在屏 120 Hz 按键即时派发、15 ms 轮询、Focus Pen Pro `0x0022:0x5081` 14 B Report 5 压感线性缩放与 One Euro 150 ms 断帧复位）+ `UniXNU-sheng @ 9810860`（`TouchPenStroke.h` 悬停/按压分离超时、32 槽 `PressureHistory`、自适应 `BleCadence`、`xiaomi-pen-status.m` `setDesiredConnectionLatency:-8` 低延迟协商与 BLE `180F`/`2A19` + `ShengBattery` PMIC 统一电量及 `IOPowerSources` 弱链接发布）。前序主机 13 套 ASan/UBSan + `arm64e` 目标编译全绿，本次正式打入 `cd88d`。
- **离线全量审计（PASS）**：
  - `bootimg-contents.py` 校验 v4 镜像与 `10.32 GiB` UEFI（`472370e2…`）+ `payload.cd88d-wifi-bpf-airplay-sw.img`（`dfad3573…`）一致；`boot-args` 长度 **`884 / 1000 B`**（默认 `awdl=0`）。
  - `check-mainline-link.py`：**`128 objects; 13 XNU imports; 0 missing imports; 0 duplicate definitions`**。
  - `WifiNet.o` 与 `WifiAwdl.o` 均仅引用 `_bpf_tap_in`（确认 macOS 下未编译 `_bpf_tap_out` 零重复 tap）；`kernel.macho` 确认含 `_bpf_tap_in`、`_bpf_tap_out`、`_nw_wifi_teardown_pending`、全部 6 个 `_nw_wifi_awdl_*`、`_qbt_set_wifi_coex`、`_native_aks_soft_screen_lock` 及全部 8 项诊断/特性串。
  - `NGPUADD2`（**407** 项，`17,300,624` B，与 `owner-trust.bundle` 均逐字节核实位于 `payload.cd88d-wifi-bpf-airplay-sw.img` 内）：确认含 `Library/Preferences/com.apple.airplay.plist`（`0644`，`AVConfBasedMirroringSenderAllowAllDevices=False`）与 `Library/Preferences/com.apple.coremedia.plist`（`0644`，`wirelessdisplay_enable_hw_acc=False`）；**0** 个非固件 ELF；`bin/unixnu-corefp-helper`（`128,944` B，`6cc7fa5f…`）为纯 `arm64`（`cpusubtype=0x0`、**0 条 PAC 指令**）；`Applications/Xiaomi Pen.app/Contents/MacOS/xiaomi-pen-status`（`170,672` B，`9c061e59…`）含 `setDesiredConnectionLatency:`；`fingerprint/bootstrap.sh` 与 `UniXNU-sheng` 逐字节一致；全部 **19/19** addon Mach-O CDHash 均在 `owner-trust.bundle` 内（**`missing=0`**）；OS DMG 已干净卸载。待用户同意后上板实测。

### 0c. 上一实机测试构建：`cd88c-wifi-corefp-awdl`（2026-12-03 20:49 构建，**已上板实测并通过键盘/锁屏/Metal/Wi-Fi 基础回归，并完成剩余 2 项精确定位**，已被 `cd88d` 取代）
- **镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88c-wifi-corefp-awdl.img`（`210,915,328` B，SHA-256 `c1e4229f4d892bfa441302e6466bb296448e633416cbf0106269aaccdcc05e33`；溯源 `UniXNU/out/provenance/cd88c-wifi-corefp-awdl.json`）
- **实机验证结果（On hardware）**：
  - **键盘热重启恢复 PASS**：热重启后外接键盘套正常恢复输入，无须冷启。
  - **原厂壁纸+大时钟锁屏 PASS**：锁屏/解锁正常无回归。
  - **`WindowServer` / `NativeMetal` 屏幕镜像稳定性 PASS**：发起屏幕镜像与拓展屏幕投屏全程 **0 次 `WindowServer` 崩溃、0 次 `VideoProcessing Code=-5`**，握手成功。
  - **5 GHz Wi-Fi / DHCP / `unixnu-corefp-helper` 在线 PASS**：5 GHz Wi-Fi 2.7 s 完成关联与 DHCP，无 `cd88b` 切频黑洞与 `disassoc(4)`；`unixnu-corefp-helper` 在线就绪。
  - **实机定位出的 2 项残余问题（已全部在 `cd88d` 中修复）**：① 2.4G→5G 切换后状态栏与系统设置仍延迟 60 s 同步（日志证实 `RouterARPTimedOut : TRUE`，因 RX 缺 `bpf_tap_in()`）；② 屏幕镜像/拓展屏幕投送到 Mac 显示黑屏（日志证实 `APEndpointStreamScreenUDP` / `VCPRealtimeEncoder` `Enc_fps=0.00, Tx_fps=0.00`，因 SM8550 无 Apple AVE 硬件编码器）。
- **在 `cd88b` 基础上整合的全部修复与新能力（均查过上游 `UniXNU/*`、`CrossDarwin/*`、`rponeawa/*`，无现成修复）**：
  - **Wi-Fi 唤醒/切频黑洞与状态栏同步修复（`Ath12kWifi @ c88ff9b` + `UniXNU-sheng @ ff5a226`）**：
    - `Ath12kWifi @ c88ff9b`：暴露 `nw_wifi_teardown_pending()`，跟踪 `teardown_active` 并在 `-ENOTCONN`/`-ERFKILL` 时清空单槽 `ui`；`nw_cfg80211_begin_attempt()` 在 `dev_close` 与 `dev_open` 之间执行 `netif_carrier_off()`、释放 `rtnl_lock` 并 `lx_pump()` + `rcu_barrier()` 排空延迟卸载与 RCU 回调；`dev_open()`/`dev_close()` 清零 `stopped_queues` 并补充限流丢包日志。
    - `UniXNU-sheng @ ff5a226`：`build-ath12k-wifi.py` 导出 `_nw_wifi_teardown_pending`；`WifiNet.cpp` 幂等处理 `kPower` SET（防止唤醒后静默清空连接态为 `NW_STA_IDLE`）、在 `wait_teardown()`/`kAssociate` 中真正等待 `nw_wifi_teardown_pending()` 归零（上限 2000 ms）、补齐反汇编核实的 4 个 Apple80211 状态 IOCTL（`kChannelsInfo=207`、`kDeviceTypeInDhcpAllow=552`、`kProtocolCleanupComplete=560`、`kConnectionId=563`）以消除状态栏 52 s 不同步。
    - **主机验证（PASS，Not run on hardware）**：`Ath12kWifi` 全部 8 套主机测试（含 `test-mainline-runtime.py` `allocations=582 frees=582`、`test-cfg80211-control.py`、`test-buffers.py` `live DMA: 0`）、`UniXNU-sheng` Wi-Fi 全部主机测试（`check-wifi-association.py` 等）与 `wifi_tx_host.cpp`（ASan/UBSan `-Werror`）全绿。
  - **键盘热重启恢复加固（`UniXNU-sheng @ 37189d5`）**：
    - `KeyboardProbe.cpp`：`setupBus()` 先关闭 GENI IRQ/watermark 并中止热重启残留的 master 传输；复用 `resetBusEngine()` 对 WN8030 `powerOn` + `loadImage` 做最多 4 次带退避与 `50 ms` 复位脉冲的重试，并补齐字面量 `IOLog` 诊断。
    - **主机验证（PASS，Not run on hardware）**：`check-keyboard-{cover,link,service,trace}-host.py`（5200 iPadOS + 8189 macOS + 25 + 123 + 10）与 `check-log-formats.py` 全绿。
  - **Phase B：Android Apple Music 7.0.3 真实 `libCoreFP.so` 联调 + `unixnu-corefp-helper` 完整打包（`UniXNU @ 385c713` + 本仓 `scripts/stage-corefp.py`）**：
    - 从用户直连安卓设备提取 Apple Music v7.0.3（`versionCode=1626`，`targetSdk=36`）的 5 个 16 KiB 对齐 AArch64 ELF（`libCoreFP.so`、`libCoreADI.so`、`libFPDIFor3P.so`、`libCoreLSKD.so`、`libstoreapi.so`）至严格 gitignored 的 `UniXNU/.cache/corefp/`（**零专有 `.so` 入库，也不打进默认镜像**），并提供可复用提取/校验脚本 [`scripts/stage-corefp.py`](scripts/stage-corefp.py)（`--from-adb` / `--from-apk` / `--verify`）。核实 `libCoreFP.so` 导出与 macOS `CoreFP.framework` 完全一致的 6 个调度符号，`libstoreapi.so` 静态封装 FootHill SAP/ADI/FPDI/KD C 接口且不依赖 `libc++_shared.so`。
    - 补全 `UniXNU/scripts/corefp-helper/` 全部 44 个缺失 Bionic 垫片（`dlopen`/`dlsym`/`dlclose`/`dlerror` 多模块注册、`__system_property_get`、`socket`/`ioctl` Linux `ifreq`/`ifconf`、`flock`/`umask`/`chmod`/`sleep`/`pread`/`mktime`/`fopen`/`fwrite`/`fprintf`/`__sF`/`sysinfo`/`syscall` 等，同步表扩至 1024 槽），新增同级库自动加载与 FairPlay SAP v200（`SAP_INIT=9` / `SAP_EXCHANGE=10` / `SAP_SIGN=11` / `SAP_TEARDOWN=12`）、`FPDI_VERSION=13`、`ADI_STATUS=14` IPC；无 `--lib` 时自动探测持久 Data 路径 `/private/var/db/unixnu-corefp/lib/libCoreFP.so`（缺失时优雅保持 `not_configured`）；将 `unixnu-corefp-helper`（纯 `arm64` 0 PAC）与 `org.unixnu.corefp-helper.plist` 接入 `UniXNU/scripts/build-boot-runtime.py` 及 trustcache（默认不打包专有 `.so`）。
    - **主机验证（PASS，Not run on hardware）**：`test_corefp_helper.py` 3/3、`UniXNU/tests/macos` 72/72、`UniXNU/tests/build` 57/57 全绿；ASan/UBSan 主机直连 Apple 生产 `init.itunes.apple.com` / `play.itunes.apple.com` 实测 `SAP_INIT`→`SAP_EXCHANGE`→`SAP_SIGN`（501 B 签名）→`SAP_TEARDOWN` 与 `ADI_STATUS=-45061` 全通；`stage-corefp.py --from-adb --verify` PASS。
  - **Phase C M-C2：清洁室软件 `awdl0` + WCN7850 实时 WMI 桥 + 2.4 GHz BT 共存限幅 + `wifip2pd` 按需解禁（`Ath12kWifi @ 3c2e5e8` + `QcaBluetooth @ 34db3ae` + `UniXNU-sheng @ ce9a5cc` + `UniXNU @ 00a833d`）**：
    - `Ath12kWifi @ 3c2e5e8`：新增 `BSD-2-Clause-Patent` 协议引擎 `nw_awdl_proto.{h,c}` 与实时 WMI/cfg80211/mac80211 桥 `nw_awdl_bridge.{h,c}`（默认关闭、`kzalloc` 按需分配），挂接 `wmi.c` ROC 扫描事件与 `dp_rx.c` `NATIVE_WIFI` RX，导出 6 个 `nw_wifi_awdl_*` ABI。
    - `QcaBluetooth @ 34db3ae`：新增 `qbt_set_wifi_coex()` 与 `qbt_coex_clamp_le_scan_cmd()`，覆盖 `0x200B` 与 `0x2041` 扫描参数限幅与恢复。
    - `UniXNU-sheng @ ce9a5cc`：零新增 vtable 槽位复用 `ShengEthernet`/`ShengWifiInterface` 在 `awdl=1` 下创建 `awdl0`（`IO80211P2PInterface`），实现核心 Apple80211 AWDL IOCTL、`< 50 ms` 同步休眠确认与 `sheng_bt_set_awdl_coex` 联动（33/33 导出）。
    - `UniXNU @ 00a833d`：更新 `macos-droidvm-k27-parity.patch`，默认 `awdl=0` 保持禁止 `/usr/libexec/wifip2pd`，传 `awdl=1` 且未显式覆写 `deny-exec` 时自动放行。
    - **主机与目标编译验证（ALL PASS，Not run on hardware）**：`test-awdl-proto.py`（173）、`test-p2p-awdl.py`（683）、`check-ath12k-exports.py`（33/33）、`QcaBluetooth` `test-coex.py`（39）/ `test-runtime.py` / `test-geni.py`、`check-wifi-awdl-host.py`（36，sleep-ack `0 ms`）、`ShengEthernet`/`ShengWifiInterface` 逐槽 PAC 核验（220 绑定，0 未解析）全绿。
- **离线全量审计（PASS）**：
  - `bootimg-contents.py` 校验 v4 镜像与 `10.32 GiB` UEFI（`472370e2…`）+ `payload.cd88c-wifi-corefp-awdl.img`（`1646ddd3…`）一致；`boot-args` 长度 **`884 / 1000 B`**（默认 `awdl=0`）。
  - `check-mainline-link.py`：**`128 objects; 13 XNU imports; 0 missing imports; 0 duplicate definitions`**。
  - `kernel.macho` 核验全部 9 项关键导出符号（`_nw_wifi_teardown_pending`、6 个 `_nw_wifi_awdl_*`、`_qbt_set_wifi_coex`、`_native_aks_soft_screen_lock`）及全部 8 项诊断/特性串（`sheng keyboard: boot attempt`、`wifi-net: waiting for pending teardown before join`、`wifi-net: power set %u (unchanged, state %u)`、`mlb-serial-number`、`serial-number`、`mac-address-wifi0`、`IO80211P2PInterface`、`wifip2pd`）均存在。
  - `NGPUADD2`（**403** 项，`17,287,728` B）：含 **0** 个非固件 ELF（确认未打入任何专有 `.so`）；`bin/unixnu-corefp-helper`（`128,944` B，`6cc7fa5f…`）确认为纯 `arm64`（`cpusubtype=0x0`、**0 条 PAC 指令**）且附带 `Library/LaunchDaemons/org.unixnu.corefp-helper.plist`；`fingerprint/bootstrap.sh` 与 `UniXNU-sheng` 逐字节一致；全部 **19/19** addon Mach-O CDHash（含 `NativeAdrenoMetal` `ab639912…`、`libunixnu_ids_compat.dylib` `2535cef4…`、`libunixnu_music_bridge.dylib` `32f02dc0…`、`sheng-fp-login-policy` `554a4579…`、`unixnu-corefp-helper` `6cc7fa5f…`）均在 `kernel.macho.trustcache` 内（**`missing=0`**）；OS DMG 已干净卸载。待用户同意后上板实测。

### 1. 上一实机测试构建：`cd88b-airplay-lockscreen`（2026-12-03 18:08 构建，**已上板验证锁屏 PASS 并完成 Wi-Fi/键盘/iMessage 现场取证**，已被 `cd88c` 取代）
- **镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88b-airplay-lockscreen.img`（`210,915,328` B，SHA-256 `85bd3d01a4dc043975048a8b7728a8b3909852f02748cc4749bed0b9e9d7b73b`；溯源 `UniXNU/out/provenance/cd88b-airplay-lockscreen.json`）
- **实机验证结果**：
  - **原厂壁纸+大时钟锁屏 PASS**：`eef7a5a` 生效，锁屏表现正常；`serial-number`、`mlb-serial-number` 与 `/chosen/mac-address-wifi0` 均已发布；无 `WindowServer` 崩溃（AirPlay 屏幕镜像待在 `cd88c` 上补测）。
  - **现场日志定位出的 3 个问题（1+2 已在 `cd88c` 中修复，3 为 Phase B）**：① 唤醒 `kPower` 清状态 + 2.4G→5G 切频 teardown 竞态导致 DHCP 黑洞与 `disassoc(4)`；② 状态栏与系统设置 52 s 脱节（缺失 Apple80211 IOCTL 207/552/560/563）+ 键盘热重启 GENI 未中止无重试；③ iMessage 空白窗口/MiC 暂停与断网恢复后退登（`TDIdentityService/register` `status=6001`）。
- **在 `cd88` 基础上合入并独立主机验收通过的 4 条主线修复/地基（均查过上游 `UniXNU/*`、`CrossDarwin/*`、`rponeawa/*` 与 `NativeMetal`，无现成修复）**：
  - **AirPlay 屏幕镜像 `WindowServer` `SIGABRT` & `VideoProcessing` 着色器加固（`NativeMetal @ 79eea6e`，含 `ba4688d` / `41c99ed` / `1b5be45`）**：
    - `air-to-nir` 降低 `air.abs_diff.{s,u}.*` 与 `quadgroup` 入口系统值并加固阶段/分派标志，主机 ASan/UBSan 实测 `VideoProcessing` `default.metallib` **11/11 PASS**、`ProcessAccelerate.metallib` **24/24 PASS**、`test_air_v6_unit` **31/31 PASS**、`cargo test` **81/81 PASS**。
    - `NativeAdrenoMetalV2` 在 `#510` Active RO↔RW 别名冲突 shadow 回退之上进一步防止回收 `IOSurfaceID` 污染与 Active-RO 自冲突，并补强 host-mock `aliasClass` 校验（`run_objc_tests.py` Mesa / no-Mesa 全绿）；另核实 `AVConference -12915` 源于 `WindowServer` 崩溃级联使 `VCPCompressionSession` 失效。
  - **原厂壁纸+大时钟锁屏恢复与策略加固（`UniXNU-sheng @ eef7a5a`，接续 `1a084d0`）**：
    - `scripts/fp/bootstrap.sh` 默认开机调用 `sheng-fp-login-policy --disable` 保持/恢复原厂 `system.login.screensaver`（`["use-login-window-ui"]`），通过 `sheng_fp_screensaver_action` 严格校验 `/var/db/sheng-fp/screensaver_enabled`（常规非符号链接、root 属主、非组/全局可写且无 `lockscreen_disabled` 文件/符号链接）才启用 `SecurityAgent` 指纹规则（`sudo` PAM 与 `Xiaomi Fingerprint.app` 完全不变）。
    - `scripts/fp/FingerprintLoginPolicy.swift` 加固 `--disable`：当本机 `k-of-n=1` 规则生效时，优先从安全 `0600` 备份恢复（`O_NOFOLLOW`+`fstat`，消除 `as!` 崩溃），若备份缺失/损坏/不安全则依次回退至 `org.unixnu.sheng-fingerprint.password-fallback` 与原厂 `["use-login-window-ui"]`，清理损坏/陈旧常规备份且绝不覆盖第三方自定义规则；`--enable` 改为 `lstat` 检测 + 原子 `O_CREAT|O_EXCL|O_NOFOLLOW` `0600` 写入 + 失败回滚。同步更新 `scripts/fp/README.md`，新增 10 项 Swift 登录策略单测与 11 项 `bootstrap.sh` 主机测试（`check-fingerprint-{app,db,host}.py`、`check-log-formats.py`、`check-fingerprint-runtime-host.py` 全绿）。
  - **IDS NAC 设备标识与 Phase B 纯 `arm64` FairPlay Helper 地基（`UniXNU-sheng @ d5859c3` + `UniXNU @ e0db211`）**：
    - `UniXNU-sheng @ d5859c3` 发布确定性根 `mlb-serial-number` 与 `serial-number`（核实 `WifiProbe.cpp:979-990` 已发布 6 字节 `/chosen/mac-address-wifi0` 且与 `en0` MAC 一致，`FairPlayIOKit` 对 `unique-device-id`/`product-id` 隔离不变）。
    - `UniXNU @ e0db211` 新增独立纯 `arm64`（非 `arm64e`，0 条 PAC 指令）ELF64 加载器、`x18` 双向跳板、Bionic→Darwin ABI 垫片与 `unixnu-corefp-helper` 守护进程（`scripts/corefp-helper/` + `tests/macos/test_corefp_helper.py` ASan/UBSan 3/3、`tests/macos` 72/72、`tests/build` 57/57 全绿；缺 `libCoreFP.so` 时优雅返回 `not_configured`）。
  - **Phase C（`awdl0`/AirDrop）WCN7850 M-C1 地基与设计计划（`UniXNU-sheng @ 2672be7` → `Ath12kWifi @ bbe6733`）**：
    - 新增清洁室 `BSD-2-Clause-Patent` 多 VDEV 表（4 槽 + LAA MAC 派生）、离信道 ROC 状态机（ch 6/44/149 + STA 扫描/休眠抢占）与 Apple AWDL Action 帧 TX/RX 分类器与 32 槽零堆环形缓冲（空闲默认关闭，零 `en0` 回归）；主机 ASan/UBSan 683 断言 + 5/5 `check-wifi-*-host.py` + freestanding 126 目标文件全绿。完整 M-C1–M-C4 设计计划落盘 [`docs/superpowers/plans/2026-12-03-ath12k-awdl0-airdrop-plan.md`](docs/superpowers/plans/2026-12-03-ath12k-awdl0-airdrop-plan.md)。
- **离线审计（PASS）**：复用 `10.32 GiB` UEFI `boot-bigwin-m60-12g-v2.img`（`ede749b4…`）；`boot-args` 长度 **`884 / 1000 B`**；`NGPUADD2`（401 项，`17,250,000 B`）确认含与 `eef7a5a` 逐字节一致的 `fingerprint/bootstrap.sh`、含回退逻辑的 `sheng-fp-login-policy`（`554a4579…`）、新版 `NativeAdrenoMetal`（`ab639912…`，自 `cd88` `e41f92ad…` 更新）、`libunixnu_ids_compat.dylib`（`2535cef4…`）与 `libunixnu_music_bridge.dylib`（`32f02dc0…`），全部 **18/18** addon Mach-O CDHash 均在 `kernel.macho.trustcache` 内（**`missing=0`**）；`kernel.macho` 确认含 `_native_aks_soft_screen_lock`、`Ath12kWifi` M-C1（`_nwk_nw_mainline_p2p_*` / `_nwk_nw_awdl_*`）、`FairPlayIdentity`（`mlb-serial-number` / `serial-number`）与 `mac-address-wifi0`；OS DMG 已干净卸载。待用户同意后上板验证。

### 1b. 上一未上板构建：`cd88-airplay-lockscreen`（2026-12-03 16:40 构建，已被 `cd88b` 取代）
- **镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88-airplay-lockscreen.img`（`210,915,328` B，SHA-256 `57ee69c0b218f73f2fbc2132370896e43e52f8823bd23c44884eab664244a65c`；溯源 `UniXNU/out/provenance/cd88-airplay-lockscreen.json`，包含初版 `1a084d0` + `ba4688d` + `41c99ed`）。

### 2. 上一实机验证里程碑：`cd87b-ids-airplay`（2026-12-03 15:39 构建，**On hardware 实机验收完成**，`bootsessionuuid=D99B8920-1246-4518-B7CE-89FA5BB9C538`）
- **镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd87b-ids-airplay.img`（`210,915,328` B，SHA-256 `53ff7b8c5e6a84fbc820e99525e4eedca88567b06853878ec3b897b79a84b474`；溯源 `UniXNU/out/provenance/cd87b-ids-airplay.json`）
- **实机验证成果（`hw.memsize=10.32 GiB`，零 `identityservicesd` 崩溃）**：
  - **`IOPlatformSerialNumber` PASS**：`UniXNU-sheng @ 3c0457b` 将 `sheng_fp_public_serial` 移至 `preemption_enabled()` 前，实机 `ioreg` 成功发布 10 位 Apple 随机格式序列号，且 `product-id` 保持严格隔离。
  - **APNS 推送证书与 32 B Token PASS**：`apsd` 通过 `albert.apple.com` 签发新推送证书（`successfully provisioned new cert`）并拿到有效 32 B Push Token，彻底消除 `"unknown"` 拒签。
  - **`identityservicesd` 软 P-256 + PQ3 Kyber-1024 + AuthKit 认证 PASS**：`UniXNU @ e4f613e` 加载 `/usr/lib/libunixnu_ids_compat.dylib`（`2535cef4…`）零崩溃，完成 `ngm_public_identity` 生成与 `Successfully synced KVS with trusted devices`；`VCProfileService` `authenticateDS`（签发真实 `Auth Cert` + `Account Key`）与 `idsGetHandles`（HTTP 200 `status=0`）全过。
  - **AirPlay 发现与会话建立 PASS**：`vmm_hide_hits=171`，`AirPlayXPCHelper` 通过 BLE + Bonjour 发现局域网 Mac，`rapportd` 建立同账号 Companion Link，且发起屏幕镜像时已建立 `APSenderSessionAirPlay` + `APEndpointStreamScreenUDP` 并以 ~58 FPS 编码。
- **实机定位到的 3 项下一阶段精确卡点**：
  1. **iMessage 最后一关 `TDIdentityService.woa/wa/register` 返回 `status = 6001`（`ServerRegistrationUnsupported`，`SED:...:VEN-PROD:...:EM`）**：客户端认证/Push/NGM/Kyber 均已通过，服务端在 `register` 阶段拒签（需核实 `validation-data` / `NAC` / `Absinthe` 与 `MLB`/`ROM` 硬件标识，对应 Phase B `libCoreFP.so` 纯 `arm64` Helper）。
  2. **屏幕镜像投屏瞬间 `WindowServer` 崩溃**：
     - 崩溃栈：`SkyLight PresentationDisplay::SetDisplay` → `UtilityDisplayController::clear_to_black()` → `WS::Displays::SLCADisplay::present_iosurface(__IOSurface*, bool)` → `__assert_rtn`（`SIGABRT`）；
     - 伴随 `AirPlayXPCHelper` 报错：`VideoProcessing` 在 `NativeAdrenoMetalV2` 编译 `TransitionDetectionSIMD`/`TransitionDetectionUnorm` 返回 `Code=-5`、以及 `AVConference` `encoder callback error -12915`（`kVTVideoEncoderMalfunctionErr`）。
  3. **锁屏显示为黑底 `SecurityAgent` 弹窗而非壁纸锁屏**：已定位为 [FingerprintLoginPolicy.swift](UniXNU-sheng/scripts/fp/FingerprintLoginPolicy.swift) 将 `authorizationdb` `system.login.screensaver` 从原厂 `["use-login-window-ui"]` 改写为自定义 `k-of-n` 规则所致（运行 `sudo /Library/PrivilegedHelperTools/org.unixnu.sheng-fingerprint/runtime/sheng-fp-login-policy --disable` 可立即恢复原厂壁纸锁屏；建议后续仅在用户明确启用锁屏指纹时再改写，或保留 `use-login-window-ui`）。
  4. **其他观察**：AirDrop 双向搜不到设备符合 Phase C（无 `awdl0` 且 `wifip2pd` 禁用）预期；另记唤醒/解锁后 5 GHz Wi-Fi 曾出现回连失败需手动重连。
- **设计计划与主机/离线审计**：[`docs/superpowers/plans/2026-12-03-imessage-fairplay-continuity-plan.md`](docs/superpowers/plans/2026-12-03-imessage-fairplay-continuity-plan.md)；主机 ASan/UBSan 全部通过，离线审计 18/18 addon CDHash 均在 trustcache（`missing=0`）。

### 2. `cd86b-lockscreen`（2026-12-03 13:26 构建，13:33 已上板运行）
- **镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd86b-lockscreen.img`（`210,915,328` B，SHA-256 `6fca0740e8f61256761811bbf6dfe44f4f2f7498f5b0b13230bae5fc4fdec9d3`；溯源 `UniXNU/out/provenance/cd86b-lockscreen.json`）
- **修复内容（针对 `cd86-features` 实机“电源键单击黑屏唤醒后未进锁屏登录页”）**：
  - `UniXNU/drivers/AppleKeyStoreState` `9de5dbd`（`main`）：macOS 下为 `selector 8/32` 增加轻量软件锁屏锁存位 `gSoftDeviceLocked`（`aks-screen-lock=0|1` 可控，iPadOS 零变更），锁存期间空密码 `selector 9` 返回 `kIOReturnNotPermitted`（`0xe00002e2` → `MKB -2`），使 `loginwindow` 进入锁屏密码页，非空密码解锁清零。
  - `UniXNU-sheng` `142e9b3`（`KeyStoreProbe.cpp` 暴露 `aks-screen-lock` 覆盖）+ `f2846df`（`FingerprintAuthorization.c` / `sheng-fp-cli.c` 在 0 指纹录入时 `< 1 ms` 立即回退密码登录页，已录入时等待收紧至 `8000 ms` / 子进程上限 `12 s`）。
- **离线验证（PASS）**：全部主机 ASan/UBSan `-Werror` 测试全过；复用 `10.32 GiB` UEFI `boot-bigwin-m60-12g-v2.img`（`472370e2…`），新 `kernel.macho`（`87afa8f1…`）、`payload.img`（`ee5d0f50…`），`args=884 B / 1000 B`，17/17 addon Mach-O CDHash（含 `NativeAdrenoMetal` `169078a9…`、`ShengFingerprint.bundle`、`sheng-fp-cli`）全在 `kernel.macho.trustcache` 内。

### 3. `cd86-features`（2026-12-03，On hardware）
- **镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd86-features.img`（SHA-256 `294a36e124e065cea4135802aa4820d533b0aa8d2f53b921e1577cd950b0646d`）
- **实机验收结果（`bootsessionuuid=0208846D-834A-49C5-B68F-B879C5269016`，`hw.memsize=10.32 GiB`，0 新崩溃）**：
  - **睡眠/唤醒 PASS**：`[sleep] stage=2 sleeps=1 pwr=1 will=2 woke=2 btn_stage=3`，`Software Sleep` 6 s 后电源键干净唤醒，Wi-Fi/SSH/BT 存活；`gpu-dcvs-max-c` 默认抬至 `95 °C`（`90–95 °C` 平滑带）。
  - **指纹硬件 & QSEE TA PASS**：`kern.unixnu_fingerprint` `stage=4 powered=1 qsee=7 ta=0x4 fw=2232408 qerr=0 err=0`（已从官方 `OS3.0.305.0.WNXMIXM` 提取并校验 `fpcsheng.mbn` + `keymint.mbn` 至 `.cache/firmware/qcom/sm8550/sheng/`，共享 QTEE RPMB listener `0x2000`），`sheng-fp-manager --daemon` 在线，`/Applications/Xiaomi Fingerprint.app` 已发布，待实测录入与解锁。
  - **触控笔 PASS**：`ShengBattery` 磁吸检测并充电，`Xiaomi Focus Pen`（`0x22:0x4d80`）蓝牙直连，`[pen] 0x1d=3362 dec=509` + `kern.unixnu_pen_ble_state` 实收 765 帧压感。

### 4. `cd85-sched-perf`（2026-12-03，On hardware 验收全绿）
- **镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd85-sched-perf.img`（SHA-256 `5a6e833c76ba9f687b21431015932a6a8ddb9d2e672f76f29a652b75926b8d8c`）
- **实机收益**：参考 `breezeczz/UniXNU-caihong` 合入 SM8550 CPU/GPU 调度与 DVFS 优化（`ACV BIT(3)`、E 核跨簇分担、显示等待唤醒 GPU DCVS）；`8T` 多核扩展 **`+17.1%`**（`10,846 → 12,699 Mops`）；Cyberpunk 2077 `1524×1016 FSR2 Performance` 均帧 `8.56 FPS`（P99 `211.8 → 197.1 ms`，最大单帧卡顿缩短 `6.9×`）、`1280×854` 1% Low `+16.0%`、720p（`1024×768`）均帧 **`10.57 FPS`**。

### 5. `cd84-2077`（2026-12-03，On hardware 兜底稳定基线）
- **镜像**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd84-2077.img`（SHA-256 `8ba05f97cf9e94a46993e12871f7b72049374f41eee91f6422989ce734eaf7f1`）
- **核心里程碑**：`hw.memsize=10.32 GiB`（继承 `cd83c-m60-12g` Tier 2 内存解锁：`DarwinBoot` `2f804f7` + `uefi-sheng` `1f116c58`）；`NativeMetal` `20258a0`（基于 `upstream/2077` + 5 项 A740/CP2077 修复，对应 `NativeMetal#64`）与 `Adreno740` `95f6fa7`（`snapshot()` 限幅 16K dwords / 50 ms，对应 `Adreno740#34`）彻底根治切分辨率 221 s 卡死（第 17 条关闭）与 2077 纯白过曝（第 18 条主问题关闭，`FSR2 Performance` 100% 干净且较原生提速 +66%）。

---

## 本地保留的启动镜像与构建产物

| 类别 | 路径 | 保留内容 |
|---|---|---|
| v4 启动镜像（内置 SSD） | `UniXNU/out/flash/` | `cd88k-airplay-ids-awdl-corefp{,-on}`（最新整合未上板，含 AirPlay 4:2:0 TCP 接收修复 + `IFEF_AWDL` + AWDL Bugs A–D 共存修复 + `cd89b` 显示/温控/背光热修 + Mode B 原厂音频 + 本地 6 `.so`）、`cd89b-hw-interaction-hotfix`、`cd89-hw-interaction`、`cd88j-airplay-ids-awdl-corefp{,-on}`、`cd88i-airplay-ids-awdl-corefp{,-on}`、`cd88h-airplay-ids-awdl-corefp{,-on}`、`cd88g-airplay-ids-awdl{,-on}`、`cd88f-dolby-audio`、`cd88e-airplay-ids-awdl{,-on}`、`cd88e-airplay-clone-fix`、`cd88d-wifi-bpf-airplay-sw`、`cd88c-wifi-corefp-awdl`、`cd88b-airplay-lockscreen`、`cd88-airplay-lockscreen`、`cd87b-ids-airplay`、`cd87-ids-airplay`、`cd86b-lockscreen`、`cd86-features`、`cd85-sched-perf`、`cd84-2077` |
| 实机取证日志（内置 SSD） | `UniXNU/out/boot-logs/` | `cd83b-*`、`cd83c-*`、`cd84-*`（近期 2077 与内存取证） |
| 溯源与构建日志（内置 SSD） | `UniXNU/out/{provenance,build-logs,nm-perf,ssh}/` | 全量 JSON 溯源、构建日志、性能报告、平板 SSH 密钥（`0700`/`0600`） |
| 外置载荷（`/Volumes/UniXNUBuild`） | `.../sheng_macos/payload/` | `payload.img`、`payload.json`、`payload.cd88k-airplay-ids-awdl-corefp{,-on}.{img,json}`、`payload.cd89b-hw-interaction-hotfix.{img,json}`、`payload.cd89-hw-interaction.{img,json}`、`payload.cd88j-airplay-ids-awdl-corefp{,-on}.img`、`payload.cd88i-airplay-ids-awdl-corefp{,-on}.img`、`payload.cd88h-airplay-ids-awdl-corefp{,-on}.img`、`payload.cd88g-airplay-ids-awdl{,-on}.img`、`payload.cd88f-dolby-audio.img`、`payload.cd88e-airplay-ids-awdl{,-on}.{img,json}`、`payload.cd88e-airplay-clone-fix.{img,json}`、`payload.cd88d-wifi-bpf-airplay-sw.{img,json}`、`payload.cd88c-wifi-corefp-awdl.{img,json}`、`payload.cd88b-airplay-lockscreen.img`、`payload.cd85-sched-perf.{img,json}`、`payload.cd84-2077.img` |
| 外置内核（`/Volumes/UniXNUBuild`） | `.../sheng_macos/kernel/` | `kernel.{macho,json,map.json}`、`kernel.macho.cd83-ba8220ff` |
| 外置 UEFI 固件（`/Volumes/UniXNUBuild`） | `.../sheng_macos/boot/` | `10.32 GiB` 验证版 `SILICIUM_UEFI.m60-12g-v2.fd` + `boot-bigwin-m60-12g-v2.img` + `boot.json`；兜底基线 `SILICIUM_UEFI.f7dff3b5.fd` + `boot-bigwin.img` |
| 增量构建缓存 | 内置 `UniXNU/{build,.cache}` + 外置 `.../sheng_macos/tree/` | `NativeMetal` 必需的 `mesa-work` / `mesa-tu-macos27` / `mesa-compiler-host` / `native-metal-air-seed-macos27` / `native-metal-v2-work` 与 `tree/build/xnu`（所有 `m2v` 遗留产物已移除） |
| 大体积基础输入与仓库外专有资产（外置） | `/Volumes/UniXNUBuild/unixnu-out/{ipsw,feeds}`、`/Volumes/UniXNUBuild/rom/`、`/Volumes/UniXNUBuild/stock-audio-sheng/` | macOS 27.3 IPSW（29 GB）、源码 feeds（727 MB）、官方 `OS3.0.305.0.WNXMIXM` 线刷包（7.1 GB）、Mode B 原厂 10 份音频资产与 `manifest.json`（~3 MB，严格不入 git） |

---

## 仓库、分支与 Open PR 现状

### 6 个独立仓库（工作区根 `.` 位于 `main`）

| 目录 | 活跃分支 | 当前提交 | 说明 |
|---|---|---|---|
| `UniXNU/` | `main` | `ada8cd4` | 含 `ada8cd4`（同步 `GopFramebuffer @ 5fbe9d1` `legacy-hw-color=1` 显示颜色矩阵热修）、`af9ad55`（`com.apple.airplay.plist` 设 `AVConfBasedMirroringReceiverAllowAllDevices=False` 强制经典 TCP 4:2:0 接收）、`1c501c3`（事件驱动 `sheng-power-bridge` LaunchDaemon 与 `NGPUADD2`/trustcache 集成）、`36228d8`（AirPlay `receiverSupports444=False`）、`22efaab`（`unixnu-corefp-helper` `MAP_JIT` + entitlements）、`05ccfed`（`FTAuthKitManager` 剥离 `akd` BAA 头）、`76e7f3e`、`2e0a551`、`Adreno740` `95f6fa7`、`DarwinBoot` `2f804f7`、`AppleKeyStoreState` `9de5dbd` 等子模块 |
| `UniXNU-sheng/` | `main` | `55912a3` | 含 `55912a3`（升级 `Ath12kWifi @ 17e0ae8` ROC cancel UAF/leak 与 `P2P_DEVICE` STA/关机共存修复）、`584865d`（macOS `AWDL_OPER_MODE` `0=AUTO/1=MANUAL/2=SUSPENDED` 与 12 B `SYNC_ENABLED` 偏移 `+8`）、`14c7a3f`（macOS 17 阶背光曲线）、`eddf1d9`（IOPM 温控仅 `TRAPPING/SLEEPING` + 10 s 保持）、`3406d79`（`awdl0` `IFEF_AWDL` `0x003e0000` 与诊断）、`fb87d4a`（`__DATA_CONST,__const` 余量加固）、`0dedefd`、`ec67817`、`5700221`、`e81e944`、`d875213`、`416baf2`、`6e853e5`/`a1aadda`（`awdl0` IOUC Event Pipe）、`9e429a6`（`QcomIris` 4 瓦片预算）、`298783a`（Mode B 原厂音频 `__DATA_CONST` 修复）、`QcaBluetooth` `34db3ae`、`ShengHidInput` `06d783c`；**工作区有 9 个未提交的本机根卷策略文件（绝不提交）** |
| `UniXNU-sm8550-common/` | `main` | `2dc650c` | 与上游一致（0/0） |
| `uefi-sheng/` | `sheng` | `1f116c58` | 含 12 GiB ABL 动态内存图与 9 GiB 窗口上限，53 个子模块对齐 |
| `NativeMetal/` | `local/integration-20261202-2077` | `79eea6e` | 基于 `upstream/2077` 叠 A740/CP2077 + AirPlay `air.abs_diff`/quadgroup/RO↔RW shadow fallback + 回收 `IOSurfaceID`/自冲突加固；`./unixnu` 默认直接读取 `../NativeMetal` |
| `LLM-Docs/` | `main` | `7c08b71` | 保持零本地提交；提文档 PR 在临时工作树 `LLM-Docs-pr-<主题>` 做 |

### 仍处于 Open 状态的上游 PR（共 10 个，改/推/留言前先问用户）

| 仓库 | PR | 分支 | 主题 |
|---|---|---|---|
| `UniXNU/NativeMetal` | `#64` | `pr/2077-a740-cp2077-stability-perf` | A740 & CP2077 fixes on `2077`（`20258a0`） |
| `UniXNU/Adreno740` | `#34` | `fix/bounded-snapshot-scan` | 限幅 `snapshot()` IB 扫描 16K dwords / 50 ms + $O(S+N)$ `peekWords` |
| `UniXNU/Adreno740` | `#33` | `feat/submit-manifest-flex` | Method 21 变长提交清单 |
| `UniXNU/LLM-Docs` | `#8` | `docs/native-metal-desktop-fixes-2026-12-01` | NativeMetal `#61–#64`、`Adreno740#33–#34` 与 macOS 27.3 实机验证记录 |
| `UniXNU/UniXNU` | `#334` | `feat/macos-music-bridge` | Music.app 进程内 Widevine EME+MSE 播放桥接 |
| `UniXNU/UniXNU-sheng` | `#130` | `feat/wifi-log-export` | `kern.unixnu_wifi_log` 导出 Wi-Fi 最近 512 行日志 |
| `UniXNU/UniXNU-sheng` | `#109`–`#112` | 旧历史分支 | 早期历史改写前所开旧 PR（待核对：已入上游的关掉，未入的重开） |

---

## 接手时先做 & 日常运行速查

1. 读本文件与 [`CLAUDE.md`](CLAUDE.md)。
2. 如需构建，确认外置稀疏盘已挂在 `/Volumes/UniXNUBuild`（否则关沙箱执行 `hdiutil attach /Volumes/12873/UniXNU-build.sparsebundle`）；构建 `payload` 前需将 OS 镜像只读挂到**系统盘上的空目录**（不要挂在外置盘里，会 `Permission denied`）：
   ```bash
   hdiutil attach -readonly -nobrowse -mountpoint /tmp/unixnu-os-26C5035r /Volumes/UniXNUBuild/unixnu-out/ipsw/26C5035r/141-22233-021.dmg
   ```
   构建完毕后务必 `hdiutil detach`。
3. 环境自检：`./scripts/check-env.sh` 应全绿并输出 `Environment is complete.`；`NativeMetal` 自检：`python3 UniXNU/scripts/build-native-metal-plugin.py --check-env`。
4. **无 `sudo` 完整构建**（在 `UniXNU/` 下运行，指定 `NATIVE_METAL_DIR` 指向工作区根 `NativeMetal`，避免在 `tree/` 内查找父目录失败；如需启用原厂 Dolby DAP + 6 功放 HALO Mode B，附加 `SHENG_STOCK_AUDIO_MANIFEST=/Volumes/UniXNUBuild/stock-audio-sheng/manifest.json`）：
   ```bash
   NATIVE_METAL_DIR="$PWD/../NativeMetal" ./unixnu build kernel payload --os macos-27 --data-ramdisk /Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/runtime/data.dbr
   ```
   - **⚠ Apple Music 服务必做步骤（CoreFP `.so`）**：默认构建**不会**把本机私有的 6 份 CoreFP `.so`（位于 gitignored 目录 `UniXNU/.cache/corefp/`，约 26 MB）打进 `kernel.macho.gpuaddon`，全新初始化 `SHNGDATA`（`data-reset=2`）后 `/private/var/db/unixnu-corefp/lib/` 与 `/private/var/ngpu/lib/corefp/` 均为空，会导致 `Music.app` 回退静音 WAV（`/private/tmp/unixnu-music-silence-*/silence_*.wav`）无声。**凡需要在 macOS 中使用 Apple Music 服务，下次构建或重建持久 Data 卷时默认须执行二选一**：
     1. **编译时直接打包（推荐，免开机后再推；仅限本机自用，绝不入库/不提 PR）**：构建命令前追加 `UNIXNU_COREFP_LOCAL_DIR="$PWD/.cache/corefp"`（`build-boot-runtime.py` 会自动打入 addon 的 `lib/corefp/`，镜像体积约增 26 MB，须同时确认不超过 200 MiB `bootimg.max_image_bytes` 上限）：
        ```bash
        NATIVE_METAL_DIR="$PWD/../NativeMetal" UNIXNU_COREFP_LOCAL_DIR="$PWD/.cache/corefp" ./unixnu build kernel payload --os macos-27 --data-ramdisk /Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/runtime/data.dbr
        ```
     2. **开机后一次写入持久 `SHNGDATA`（不占载荷体积，后续正常重启持续保留）**：配通平板 SSH 并经用户确认后执行 `python3 scripts/stage-corefp.py --deploy-ssh --execute --ssh-target <user>@<tablet> --ssh-key UniXNU/out/ssh/tablet_ed25519`（推送至 `/private/var/db/unixnu-corefp/lib/` 并重载 `org.unixnu.corefp-helper`）。
   - **⚠ 全新 `SHNGDATA` 后的 Command Line Tools**：因 200 MiB 载荷限制，`make-macos-data-seed.py` 仍将 `/Library/Apple` 保持为指向只读模板的符号链接；若全新 `data-reset=2` 后需要安装 Xcode Command Line Tools，须按 [`docs/superpowers/plans/2026-11-26-command-line-tools-install.md`](docs/superpowers/plans/2026-11-26-command-line-tools-install.md) 在一次性 `lp-sip0=2` 维护启动下执行 `scripts/tablet-fix-library-apple.sh`。
5. **平板安全红线**：往平板发任何东西（含 `fastboot boot`）前必须获用户当次同意；仅用槽位 `a`，`slot-retry-count:a <= 4` 时用 `fastboot set_active a` 补回；绝不擅自 `fastboot flash userdata`。

---

## 本机专属层（绝不提 PR、绝不入公开仓库）

- **12 GiB 配置与 9 GiB 窗口**：`UniXNU-sheng/board.toml` 12 GiB 设置、`uefi-sheng` 9 GiB 窗口上限、`UniXNU/local-tools/` 本机打包/审计工具。
- **本机未跟踪输入**：`UniXNU/unixnu.local.toml`（含芯片号）、`UniXNU/.cache/corefp/`（从用户安卓设备本地提取的 5 个 Apple Music 7.0.3 FairPlay `.so` 与 `manifest.json`，**严格 gitignored、绝不入库**）、`/Volumes/UniXNUBuild/stock-audio-sheng/`（从官方 `OS3.0.305.0.WNXMIXM` 提取的 10 份小米原厂音频文件与 `manifest.json`，**严格在 git 仓库外、绝不入库**）、`UniXNU/out/ssh/`、`UniXNU-sheng/scripts/policies/macos-27.3-26C5035r/` 下 9 个改过的本机根卷策略文件（与平板系统盘匹配，**绝不提交**）、`UniXNU-sheng/firmware/wcn7850/`、`UniXNU-sheng/.cache/firmware/`（2,010 个文件，含 `devauth.mbn`/`fpcsheng.mbn`/`keymint.mbn`）、`uefi-sheng/Binaries/sheng/`。

---

## 仍未关闭的事项与后续路线图

1. **`cd88k-airplay-ids-awdl-corefp-on`（`awdl=1` 优先实测）与 `cd88k-airplay-ids-awdl-corefp`（`awdl=0` 回退基线）实机验收（仅在获用户当次明确同意后执行 `fastboot boot`）**：
   - **优先上板验收 `awdl=1` 变体（`fastboot boot UniXNU/out/flash/boot-v4-payload.bigwin-cd88k-airplay-ids-awdl-corefp-on.img`）**：
     - **Track 1（AirPlay 4:2:0 TCP 接收端 + 发送端）**：确认 MacBook → 平板屏幕镜像回退经典 TCP 4:2:0 由 `QcomIris` 正常硬解出画（零 `-12910`），平板 → MacBook 镜像保持 30 fps 软编且从屏不冻结。
     - **Track 3（AWDL / 隔空投送与 Wi-Fi 共存稳定性）**：确认 `ifconfig awdl0` 携带 `IFEF_AWDL`（`0x003e0000`）、`mDNSResponder` 绑定 `awdl0`、平板与 MacBook Air 双向 AirDrop 发现与传文件；确认 AirPlay 结束后及 Wi-Fi 开关切换期间 `en0` 不再断流或卡死回连（零 `SUSPEND` 倒置、零 `scan state 3 -EBUSY`）。
     - **Track 2 & `cd89b` 交互热修复核**：确认 `unixnu-corefp-helper` 在线就绪、`WindowServer` 空闲低载与温度正常、无 `ThermalTrap.app` 抖动弹窗、17 阶背光（`0=全黑`、`1=2 nits 可见`）与 Mode B 原厂 Dolby DAP 音频正常。
   - **回退基线（`awdl=0`）**：`UniXNU/out/flash/boot-v4-payload.bigwin-cd88k-airplay-ids-awdl-corefp.img`（同含 AirPlay 4:2:0、`cd89b` 全部热修与 Mode B 音频，默认关闭 `awdl0`）。
2. **AirPlay / VideoToolbox 硬件编码备选路线（项 2B — 备选落盘，当前暂不实施）**：
   - **背景与上游核查**：查过 `UniXNU/*`（`gh search prs --owner UniXNU 'iris'` 仅有解码 PR `#87`/`#90`，无编码 PR）。`cd88d` 项 2A 使用 CPU `AppleH264SW.bundle` 解决黑屏；如后续需要更低 CPU 占用、更高帧率/分辨率（4K/60 FPS）的 AirPlay 屏幕镜像或通用硬编能力，可启用本备选方案。
   - **代码现状**：`UniXNU-sheng/drivers/QcomIris/kernel/VtHost.cpp`（`VTHostBuildVersion = UniXNU iris`）已为 H.264/HEVC 解码提供 `AppleVideoToolboxParavirtualizationDriver`（`IrisMediaDecoder`），且已包含约 600 行 `ParavirtualizedVideoEncoder` 框架脚手架，当前由 `VtHost.cpp:98` 的 `constexpr bool VtEncoder = false;` 禁用（`IrisMedia.h`/`.cpp` 尚未实现 `IrisMediaEncoder`）。
   - **实施要点**：① 在 `UniXNU-sheng/drivers/QcomIris` 的 `IrisMedia.{h,cpp}` 基于 SM8550 Iris HFI 固件实现 `IrisMediaEncoder`（H.264/HEVC 编码会话、输入 NV12/420v `IOSurface` 映射、比特率/GOP/低延迟配置、Annex-B→AVCC/HVCC 封装与码流回调）；② 打开 `VtHost.cpp` 中 `VtEncoder = true` 并核验 `VideoToolbox` paravirtualized encoder ID 注册与 4:2:0/低延迟参数透传；③ 硬件编码稳定后，在 `board.toml` 设 `runtime.airplay_sw_encoder = false`（或在 `com.apple.coremedia.plist` 仅关闭 `AVConference` `'ftvh'` 或让 `FigVirtualDisplayProcessor` 走 `QcomIris` 硬编）即可零侵入切回硬编。
3. **Phase B & Phase C 设计与路线图参考**：
   - 完整架构见 [`docs/superpowers/plans/2026-12-03-imessage-fairplay-continuity-plan.md`](docs/superpowers/plans/2026-12-03-imessage-fairplay-continuity-plan.md) 与 [`docs/superpowers/plans/2026-12-03-ath12k-awdl0-airdrop-plan.md`](docs/superpowers/plans/2026-12-03-ath12k-awdl0-airdrop-plan.md)；Phase B 主机真实 `libCoreFP.so` 与 Phase C M-C2 已全部完成代码与主机/目标编译验收（详见 §0b），下一里程碑即上板实测与 M-C3 AirDrop 互操作调优。
4. **Phase 4（前后置摄像头）**：已查上游 `UniXNU/*`、`CrossDarwin/*`、`rponeawa/*` 均无 SM8550 CSI/Spectra 驱动，路线图见 [`docs/superpowers/plans/2026-12-03-cd86-sleep-fingerprint-pen-camera-roadmap.md`](docs/superpowers/plans/2026-12-03-cd86-sleep-fingerprint-pen-camera-roadmap.md)（`M4.1 → M4.5`）。
5. **第 18 条低优先级遗留**：Cyberpunk 2077 开启 `MTLFXTemporalScaler` 时存在细密 `8×8` 砖纹（推荐使用 `FSR2 Performance`，已 100% 干净且更快）；详报见 [`docs/issues/2026-12-02-cp2077-overexposed-rendering-and-upstream-diff.md`](docs/issues/2026-12-02-cp2077-overexposed-rendering-and-upstream-diff.md)。
6. **第 16 条方向 B（长期架构备选）**：App Store 已装软件状态识别已通过方向 A（`appstoreagent` 8B fixup，`cd81r+` 实机关闭）解决；方向 B（VFS 虚拟卷组 60-bit inode 前缀根治）架构设计已落盘 [`docs/superpowers/specs/2026-12-02-vfs-volume-group-root-data-design.md`](docs/superpowers/specs/2026-12-02-vfs-volume-group-root-data-design.md)，暂不实施。
7. **早期未关问题与硬件边界**：
   - **终端安装 Command Line Tools**：`/Library/Apple` 只读链接问题，平板修复脚本 [`scripts/tablet-fix-library-apple.sh`](scripts/tablet-fix-library-apple.sh) 与计划 [`docs/superpowers/plans/2026-11-26-command-line-tools-install.md`](docs/superpowers/plans/2026-11-26-command-line-tools-install.md)（待实机在放开 SIP 维护镜像下执行）。
   - **iCloud 钥匙串 & 原生 FairPlay**：用户已验证主账户 iCloud 钥匙串密码本可正常同步（`imagent` `IMCloudKitAccountStatusKey=4`、`CloudKitEligibleToToggleMiCSwitch=1`）；原生 FairPlay Streaming 暂由 `Music.app` 进程内 Widevine EME+MSE 桥接（`UniXNU#334`）覆盖，后续由 Phase B `libCoreFP.so` 方案演进替换。
   - 其余早期问题与实测记录见 [`docs/issues/2026-11-27-issue-tracker.md`](docs/issues/2026-11-27-issue-tracker.md) 与历史归档。

---

## 历史归档在哪

| 内容 | 位置 |
|---|---|
| 本工作区 `2026-11-17` 至 `2026-12-03 13:3x`（`cd17`–`cd86b`）完整现场记录（3,386 行） | [`docs/archive/HANDOFF-2026-11-17-to-12-02.md`](docs/archive/HANDOFF-2026-11-17-to-12-02.md) |
| 各阶段设计文档与实施计划 | `docs/superpowers/specs/`、`docs/superpowers/plans/`、`docs/issues/` |
| 构建溯源 JSON（`cd17`–`cd86b`） | `UniXNU/out/provenance/` |
| 更早期的旧工作区现场记录（11-13 至 11-17，3,140 行） | `git -C UniXNU show origin/local/on-main-20261117:HANDOFF.md` |
| 不进仓库的离线归档与平板救砖镜像（`boot-v4-flash.prev.img`、`userdata-root.sparse.img` 等） | `/Volumes/12873/UniXNU-archive-20261117/`（内含 `README.md` 清单） |
