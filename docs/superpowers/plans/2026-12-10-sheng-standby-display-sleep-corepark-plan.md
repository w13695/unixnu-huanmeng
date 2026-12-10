# `sheng` Full-Stack Standby & Idle Energy Optimization Design Plan (Tracks 1 + 2 + 3)

Date: 2026-12-10  
Target: Xiaomi Pad 6S Pro (`sheng`, Qualcomm SM8550, 12 GiB, Adreno 740 `0x43050a01`, macOS 27.3 `26C5035r`)  
Status: Build 1 (`cd88cc`) hardware-verified on tablet (Stage 1A/1B + Track 3 PASS; `2.511 W` record, `0.055 Hz` P-core PSCI, live SM8550 display register dump captured); ready for Build 2 (`cd88cd`) Stage 1C/1D implementation

---

## 1. Goal Description

On Xiaomi Pad 6S Pro (`sheng`, Qualcomm SM8550, 12 GiB, macOS 27.3 `26C5035r`), `cd88ca`/`cd88cb` brought `panel_off=1` screen-off idle power down to **`2.521 W`** (`-639 mA @ 3945 mV`, `gx_off=100.0%`, `cpu3-6 38.0 °C`, `gpu 40.0 °C`) while achieving **`19.22 Avg FPS`** (`P50 48.77 ms` record, **`1.68 FPS/W`** record) in Cyberpunk 2077.

This plan targets the remaining **`~2.52 W`** screen-off debt, bright-screen desktop idle power (`~5.1 W`), and overnight standby drain through **three tightly integrated tracks**, ordered by risk/dependency so every stage is independently switchable, host-tested, and A/B-verifiable on hardware with **zero regression** to active 2077 performance (`19.22–19.44 FPS`) or display/touch stability:

1. **Track 3 (Wave E1-3b — Execute First, Build `cd88cc`)**: Eliminate the `+0.41 W` `PSCI 0x40000004` thrashing penalty discovered in `cd88cb` by pairing `panel_off=1` **scheduler core-parking** (`recommended_cores = 0x07` or `0x01`) with **GIC SPI-parking to CPU 0** (`armcpu_spi_park_to_boot`) and **parked-only `PSCI 0x40000004` (`mode=4`)**, plus fixing the single-window `cpu3=302 pm` SPI burst that kept bright-screen L3 pinned at `1804.8 MHz`.
2. **Track 1 (Wave E2 — Largest Wattage Target `~1.0–1.5 W`, Builds `cd88cc` + `cd88cd`)**: Progressively power down the display pipeline during `panel_off=1` and `platform-sleep`:
   - **Stage 1A (zero-risk, included in `cd88cc`)**: Disable **KTZ8866A/B `BL_EN` (`0x08` bit 6)** when brightness target is `0`, shutting down both 22 V WLED boost converters while keeping `±5.8 V` LCD bias (`0x09`) intact.
   - **Stage 1B (read-only audit, included in `cd88cc`)**: Add opt-in `disp-standby=1` read-only snapshot of live SM8550 `DISP_CC (0xaf00000)`, `MDSS/MDP INTF1/2 (0xae01000)`, and `DSI0/1 (0xae94000 / 0xae96000)` registers (confirming exact bootloader state before writing a single display control register).
   - **Stage 1C (reversible soft standby, `cd88cd`, opt-in `disp-standby=2`)**: Coordinate cleanly with `NativeLegacyDisplay` & `TouchProbe` to send Dual-DSI LP DCS **`0x28` (`DISPLAY_OFF`) → 50 ms → `0x10` (`SLEEP_IN`) → 120 ms**, stop DPU `INTF_1/2 TIMING_ENGINE_EN` & DSI video stream, and wake cleanly via **`0x11` (`SLEEP_OUT`) → 120 ms → `0x29` (`DISPLAY_ON`)** without resetting the Novatek NT36532E TDDI or cutting `MDSS_GDSC` / DSI PLL / panel rails.
   - **Stage 1D (`DISP_CC` clock gating + DSI D-PHY ULPS, `cd88cd`, opt-in `disp-standby=3`)**: Gate `DISP_CC` byte/pixel/esc/MDP branch clocks (retaining `AHB`/`RSCC`/`MDSS_GDSC`) and optionally place DSI lanes in ULPS while asleep; ungate in reverse order on wake.
3. **Track 2 (System Sleep — `platform-sleep` Profiling, Auto-Sleep Governance & Deepening)**:
   - Measure real `platform-sleep` battery drain **before** and **after** Track 1 display standby (since `platform-sleep` currently leaves the 3K 120 Hz DPU + dual-DSI + NT36532E panel scanning!).
   - Wire Track 1 `sheng_display_standby()` directly into `ShengSleep.cpp` (`kIOMessageSystemWillSleep` / `kIOMessageSystemHasPoweredOn`).
   - Reconcile why macOS currently never auto-enters `platform-sleep` (`pmset sleep = 0` on both Battery/AC, `UURemote` holding `PreventUserIdleSystemSleep`, `ttyskeepawake = 1`) and audit CPU 0 `PSCI` cluster collapse (`0x41000044`) + WCN7850 PCIe sleep savings.

---

## 2. Prior Art Check

Checked upstream `UniXNU/*`, `CrossDarwin/*`, `rponeawa/*`, and pinned Linux reference `ianchb/sm8550-mainline @ 42f3b40c` (2026-12-10):
- **UniXNU / CrossDarwin / rponeawa**: 查过，没有现成实现 SM8550 DPU/DSI display standby、KTZ8866 `BL_EN` gating、`panel_off` core-parking + SPI-parking 或 parked-only `PSCI 0x40000004` 的 PR/分支（`UniXNU/GopFramebuffer #11` 仅停内核进度条；`UniXNU-sheng #127/#166` 与 `UniXNU/ArmCpu #7` 为现有 `platform-sleep=1` WFI 路径）。
- **Pinned Linux / UEFI references reused for verified hardware register maps**:
  - `uefi-sheng/Binaries/sheng/RawFiles/Panel_N81A_36_02_0a_duldsi_dsc_vid.xml` (`N81A 36 02 0a` NT36532E Dual-DSI Video-Mode DSC 1.1 panel, `<DSITermSequence>`: `FD 03`, `05 28`, `FF 32`, `05 10`, `FF 46`).
  - `ianchb/sm8550-mainline @ 42f3b40c`: `arch/arm64/boot/dts/qcom/sm8550-xiaomi-sheng.dts`, `sm8550.dtsi`, `drivers/gpu/drm/panel/panel-novatek-nt36532e.c`, `drivers/video/backlight/ktz8866.c`, `drivers/clk/qcom/dispcc-sm8550.c`, `drivers/gpu/drm/msm/disp/dpu1/dpu_hw_intf.c`, `drivers/gpu/drm/msm/dsi/dsi_host.c`, `dsi_manager.c`, and `registers/display/dsi.xml`.

---

## 3. Overall System Architecture & Synergy

```mermaid
flowchart TD
    PO["NativeLegacyDisplay\nnative_legacy_panel_off (0/1)"] -->|"debounce 1 s -> park\nwake 0 ms -> restore"| T3["Track 3 (Wave E1-3b)\nCpuFreqProbe + ArmCpu"]
    PO -->|"display off / on"| T1["Track 1 (Wave E2)\nAppleARMBacklight + ShengDisplayStandby"]
    PS["ShengSleep (platform-sleep=1)\nWillSleep / HasPoweredOn"] -->|"quiesce / resume"| T1
    PS -->|"CPU 1-7 CPU_OFF\nCPU 0 sleepBootWait"| T2["Track 2 (System Sleep)\npmset policy + WDT/PSCI/Wi-Fi audit"]

    T3 --> T3A["recommended_cores\n0x07 (E0-2) or 0x01 (CPU0)"]
    T3 --> T3B["armcpu_spi_park_to_boot\n13 SPIs -> CPU 0"]
    T3 --> T3C["armcpu-psci-idle=4\nparked-only 0x40000004 (<1 Hz)"]
    T3 --> T3D["Bright-screen L3\n2-window SPI-burst filter"]

    T1 --> T1A["Stage 1A: KTZ8866A/B\nBL_EN (0x08) bit 6 off"]
    T1 --> T1B["Stage 1B: Read-only audit\nDISP_CC / MDP / DSI0+1"]
    T1 --> T1C["Stage 1C: Dual-DSI LP DCS\n0x28 -> 0x10 + INTF/DSI pause"]
    T1 --> T1D["Stage 1D: DISP_CC CBCR gate\n+ DSI PHY ULPS"]
```

---

## 4. Key Risks & Open Choices Pending User Confirmation

### Staging & Safety Constraints
- **Two-Build Staging (`cd88cc` → `cd88cd`)**:
  - **Build 1 (`cd88cc`)**: Track 3 (Wave E1-3b) + Track 1 Stage 1A (KTZ8866 `BL_EN` off) + Track 1 Stage 1B (read-only MDSS/DPU/DSI/DISP_CC register audit) + Track 2A `platform-sleep` drain probe script. Zero writes to DPU/DSI/`DISP_CC` registers → zero black-screen risk while capturing exact live bootloader register values.
  - **Build 2 (`cd88cd`)**: Finalize & ship Track 1 Stage 1C/1D (`disp-standby=2|3` Dual-DSI DCS `0x28`/`0x10` + DPU/DSI pause + `DISP_CC` clock gating + `ShengSleep` hook) and Track 2 `platform-sleep` deepening.
- **NT36532E TDDI Coupling**: `xiaomi,sheng-nt36532e` is a TDDI sharing silicon with `TouchProbe.cpp`. Stages 1A–1D deliberately **never assert `reset-gpio` (TLMM GPIO 133)**, **never disable `vddio` (`vreg_s3g`)**, and **never turn off KTZ8866 `LCD_BIAS_CFG1` (`±5.8 V` AVDD/AVEE)** so TDDI SRAM and panel MTP/CABC/DSC programming survive `0x10 → 0x11`. Stage 1C also provides a guarded `sheng_touch_post_display_wake()` recovery check.
- **Auto-Sleep Policy & SSH/Remote Desktop**: Live tablet `pmset -g custom` has `sleep 0` on both Battery and AC (`displaysleep 2` on Battery, `10` on AC); `UURemote` (`pid 768`) holds `PreventUserIdleSystemSleep`; `ttyskeepawake = 1`. Enabling `pmset -b sleep > 0` lets macOS enter `platform-sleep` on battery once `UURemote` and SSH disconnect (SSH pauses until lid/power wake).

### Open Decisions Before Implementation
1. **Build cadence**: Confirm 2-build rollout (`cd88cc` read-only Stage 1B audit first → `cd88cd` active `disp-standby=2|3`), or bundle opt-in `disp-standby=2` immediately in `cd88cc`. *(Recommended: 2-build rollout.)*
2. **Track 3 default `cpufreq-panel-off-park`**: Boot default `1` (`0x07` E0–2 active, 5 P-cores parked) or `2` (`0x01` CPU 0 only, 7 secondary cores parked), with runtime RW sysctl `kern.unixnu_panel_off_park=0|1|2` for same-session 4-way A/B.
3. **Track 2 `pmset -b sleep` & `UURemote`**: Target battery sleep timeout (e.g. `displaysleep 2` + `sleep 5`, AC `sleep 0`), and whether `UURemote` is only paused for measurements or adjusted for daily battery sleep.

---

## 5. Proposed Changes

---

### Track 3 (Wave E1-3b): `panel_off=1` Core-Parking + SPI-Parking + Parked-Only `PSCI 0x40000004` + Bright-Screen L3 Polish

**Root cause solved**:
- `cd88cb` proved `PSCI 0x40000004` works cleanly (`16,380` power-downs, `err=0`), but with `rec_mask=0xff` and `spi_mask=0x78` (13 peripheral SPIs routed to `cpu3..cpu6`), secondary cores woke **`117 times/sec`** (`cpu3/4` at `40–44 Hz`), causing `+0.41 W` overhead (`2.926 W` vs `2.521 W`).
- Verified in XNU 12377 (`osfmk/kern/sched_prim.c:8950–9060`): `sched_perfcontrol_update_recommended_cores(mask)` **natively supports `pset->recommended_bitmask == 0` on `PSET_AMP_P`**, clears `pset_recommended_map`, drains queued threads (`processor_queue_shutdown`), and marks idle unrecommended cores as `SMR_CPU_REASON_IGNORED` so kernel SMR stops waking them. All `sheng-edge-prime-cpu.patch` guards (`p_cpus <= 0`, `rec_cpus <= 0`) already handle zero recommended P-cores cleanly.
- Verified in `cd88ca` zero-fork `ctypes` probe: bright-screen L3 stayed at `1804.8 MHz` because `cpu3` (peripheral SPI target) hits a single 17 ms window `busy_pm = 302` (`>= 300`) every `~150 ms`, resetting `l3IdleQuietNs` before reaching `200 ms`.

#### `[MODIFY]` `UniXNU/drivers/ArmCpu/ArmCpuPsciIdle.h`
- Add **`ARMCPU_PSCI_MODE_PARKED = 4`** (`ARMCPU_PSCI_MODE_MAX = 4`): only enters `0x40000004` on secondary cores whose bit is set in `parked_mask` (supplied atomically by `CpuFreqProbe` when `panel_off=1` parking is active) AND `panel_off == 1`.
- Add `armcpu_psci_should_enter_ex(..., uint32_t parked_mask)` (keeping `armcpu_psci_should_enter()` inline wrapper backward-compatible).

```c
#define ARMCPU_PSCI_MODE_PARKED    4u
#define ARMCPU_PSCI_MODE_MAX       ARMCPU_PSCI_MODE_PARKED

static inline int armcpu_psci_should_enter_ex(
    const struct armcpu_psci_core *c,
    uint32_t mode,
    uint32_t cpu_id,
    int is_secondary,
    int ready,
    int sleeping,
    int panel_off,
    int active_gpu_render,
    uint32_t parked_mask)
{
    if (mode == ARMCPU_PSCI_MODE_OFF || !is_secondary || !ready || sleeping || c->disarmed) {
        return 0;
    }
    if (mode == ARMCPU_PSCI_MODE_PARKED) {
        if (!panel_off || ((parked_mask & (1u << (cpu_id & 7u))) == 0u)) {
            return 0;
        }
        return c->short_streak < ARMCPU_PSCI_PANEL_OFF_BACKOFF ? 1 : 0;
    }
    return armcpu_psci_should_enter(c, mode, cpu_id, is_secondary, ready, sleeping, panel_off, active_gpu_render);
}
```

#### `[MODIFY]` `UniXNU/drivers/ArmCpu/ArmCpu.cpp`
- Export two board-callable C helpers:
  1. `extern "C" void armcpu_psci_set_parked_mask(uint32_t mask)`: atomically updates `gPsciParkedMask` and exports `park=0x%x` in `[cpu psci]`.
  2. `extern "C" int armcpu_spi_park_to_boot(int park)`: acquires `spiRegistrationLock()`, writes `GICD_IROUTER` (`0x6000 + 8 * id`) for every unique registered SPI in `gSpi[0..gSpiUsed-1]` to `gBootAffinity` when `park != 0` (setting `gSpiParkedToBoot = 1` and updating `armcpu_spi_target_mask = 1U << gBootLogicalId`), and restores `gSpi[slot].targetAffinity` when `park == 0` (coordinating with `restoreSpisAfterSleep()` via `gSpiParkedToBoot` so `panel_off` SPI parking and `platform-sleep` never conflict).
- Update `spiAttachUnlocked()` so late SPIs registered while `gSpiParkedToBoot != 0` record their normal `targetAffinity` in `gSpi[used]` but route to `gBootAffinity` until unparked.
- All GIC MMIO stays strictly single-instruction `write64()` / `read32()` (`check-mmio-access.py` clean).

#### `[MODIFY]` `UniXNU-sheng/package/CpuFreqSnapshot.h`
- Add pure-C **`sheng_cpufreq_panel_off_rec_mask(uint32_t park_mode, uint32_t panel_off, uint64_t panel_off_quiet_ns, int sleeping, int sched_ready)`**:
  - `park_mode == 0` or `!panel_off` or `sleeping` or `!sched_ready` → returns `0xFFu` (**instant 0 ms restore on wake**).
  - Requires `panel_off_quiet_ns >= 1000000000ull` (`1.0 s` debounce) before parking.
  - `park_mode == 1` → `0x07u` (CPU 0–2 A510 active; parks all 5 `VDD_APC1` P-cores CPU 3–7).
  - `park_mode == 2` → `0x01u` (CPU 0 only; parks all 7 secondary cores CPU 1–7).
- Add pure-C bright-screen L3 quiet-window filter **`sheng_cpufreq_l3_idle_step(...)`**:
  - Immediate breakout (`quiet_ns = 0`) on `panel_off || power_mode != AUTO || boost || framing || has_gpu_render || gpu_busy_pm >= 50u || max_busy_pm >= 500u || sum_busy_pm >= 600u`.
  - Tolerates single-window SPI bursts (`300u <= max_busy_pm < 500u && sum_busy_pm < 600u`) for 1 window (`burst_count == 1`), resetting only on 2 consecutive busy windows.

#### `[MODIFY]` `UniXNU-sheng/package/CpuFreqProbe.cpp` & `UniXNU-sheng/package/BootDiagExport.c`
- Parse `cpufreq-panel-off-park=<0|1|2>` and expose root-only RW sysctl `kern.unixnu_panel_off_park`.
- Strict ordering:
  - **Park (`0xFF -> 0x07 / 0x01`)**: `armcpu_spi_park_to_boot(1)` → `sched_perfcontrol_update_recommended_cores(panelParkMask)` → `armcpu_psci_set_parked_mask(0xFFu & ~panelParkMask)`.
  - **Unpark (`-> 0xFF`)**: `armcpu_psci_set_parked_mask(0)` → `sched_perfcontrol_update_recommended_cores(0xFFu)` → `armcpu_spi_park_to_boot(0)` (skipped inside `quiesceForSleep()`).
- Wire `sheng_cpufreq_l3_idle_step(...)` in place of the single-window `l3IdleCandidate` reset.

---

### Track 1 (Wave E2): Staged Display Pipeline Standby (`panel_off=1` & `platform-sleep`)

**Verified SM8550 / `sheng` Hardware Register Map**:

| Block | Physical Base | Verified Register Offsets | Source |
|---|---|---|---|
| **KTZ8866A / B** | I2C1 `0xa84000` / I2C Hub2 `0x988000` (addr `0x11`) | `BL_BRT_LSB = 0x04`, `BL_BRT_MSB = 0x05`, **`BL_EN = 0x08` (bit 6 = `BL_EN_BIT`, bits 4:0 = 5 sinks)**, `LCD_BIAS_CFG1 = 0x09` (**DO NOT TOUCH** in 1A–1D) | `ktz8866.c`, `AppleARMBacklight.cpp` |
| **MDSS / DPU 9.2 MDP** | `0xae00000` / `0xae01000` (`0x8f000`) | `INTF_1 = 0x35000`, `INTF_2 = 0x36000`; **`INTF_TIMING_ENGINE_EN = +0x000`**, `INTF_FRAME_COUNT = +0x0ac`, `INTF_LINE_COUNT = +0x0b0`, `INTF_STATUS = +0x26c` (bit 0 = active) | `dpu_hw_intf.c`, `ShengDpuObservation.c` |
| **Dual DSI 6G** | `DSI0 = 0xae94000` (master), `DSI1 = 0xae96000` (slave), `0x400` each | `CTRL = 0x000` (b0 `ENABLE`, b1 `VID_MODE_EN`, b2 `CMD_MODE_EN`, b4..7 `LANE0..3`, b8 `CLK_EN`), `STATUS0 = 0x004` (b0..4 busy), `VID_CFG0 = 0x00c`, **`CMD_DMA_CTRL = 0x038`** (b31 `BROADCAST_EN`, b28 `FROM_FRAME_BUFFER`, b26 `LOW_POWER`), `DMA_BASE = 0x044`, `DMA_LEN = 0x048`, `TRIG_DMA = 0x08c`, `LANE_STATUS = 0x0a4` (b0..4 STOPSTATE, b8..12 ULPS_ACTIVE_NOT), `LANE_CTRL = 0x0a8`, `INTR_CTRL = 0x10c` (b0 `CMD_DMA_DONE`, b16 `VIDEO_DONE`), `RESET = 0x114`, `CLK_CTRL = 0x118` | `dsi.xml`, `dsi_host.c`, `sm8550.dtsi` |
| **DISP_CC** | `0xaf00000` (`0x10000`) | Branch CBCRs (b0 `ENABLE`, b31 `CLK_OFF`): `pclk0 = 0x8004`, `pclk1 = 0x8008`, `mdp = 0x800c`, `mdp_lut = 0x8018`, `vsync = 0x8024`, `byte0 = 0x8028`, `byte0_intf = 0x802c`, `byte1 = 0x8030`, `byte1_intf = 0x8034`, `esc0 = 0x8038`, `esc1 = 0x803c`, `ahb = 0x80a4` (keep ON); `MDSS_GDSC = 0x9000` (keep ON) | `dispcc-sm8550.c` |
| **MDSS SMMU DMA** | Identity map `0x80000000..0xffffffff` | `IOBufferMemoryDescriptor::inTaskWithPhysicalMask(..., 4096, 0xffffffffULL)` + `flush_dcache64()` -> zero SMMU edits, 32-bit IOVA = PA | `NativeUfs.cpp:1440` |

#### Stage 1A (Build `cd88cc` — Zero Risk): `[MODIFY]` `UniXNU-sheng/package/AppleARMBacklight.cpp`
- Add `kBlEn = 0x08`, `kBlEnBit = 0x40` (`BIT(6)`), read back initial `BL_EN` at startup (`StepReadBlEn`, preserving bits 4:0 sink mask `0x1F`).
- Extend `Engine::Step` with `StepWriteBlEn` (`backlight-bl-en=1` default, rollback `0`): clear bit 6 when `target == 0` (after writing `BL_BRT=0`), set bit 6 before writing `BL_BRT > 0`.

#### Stage 1B (Build `cd88cc` — Zero Risk Read-Only Audit): `[NEW]` `UniXNU-sheng/package/ShengDisplayStandby.h` & `.cpp`
- Pure-C packet builder & FSM in `ShengDisplayStandby.h` (`sheng_dsi_pack_dcs_short`, `sheng_disp_standby_plan`).
- With `disp-standby=1`, maps `DISP_CC`, `MDP`, `DSI0`, `DSI1` **read-only** and exports live register snapshot in `kern.unixnu_disp_diag` `[disp standby]` row (`DSI0/1 CTRL`, `VID_CFG0`, `CMD_DMA_CTRL`, `LANE_STATUS`, `LANE_CTRL`, `CLK_STATUS`, `DISP_CC` CBCRs & `MDSS_GDSC`).

#### Stage 1C & 1D (Build `cd88cd` after Stage 1B Audit): Active Display Standby & Wake

```mermaid
sequenceDiagram
    participant WS as WindowServer / ShengSleep
    participant NLD as NativeLegacyDisplay
    participant BL as AppleARMBacklight
    participant DS as ShengDisplayStandby
    participant HW as NT36532E + DSI0/1 + DPU + DISP_CC
    participant TP as TouchProbe (TDDI)

    Note over WS,TP: Screen-Off / Sleep Entry (disp-standby=2 or 3)
    WS->>NLD: blank swap (panel_off=1) or WillSleep
    NLD->>NLD: directToBoot() & cancel/drain latchTimer
    WS->>BL: setLevel(0) -> BL_BRT=0, BL_EN bit6=0
    NLD->>DS: sheng_display_standby_request(off=1)
    DS->>HW: 1. Dual-DSI LP DMA write DCS 0x28 (DISPLAY_OFF) in BLLP
    DS->>DS: IOSleep(50 ms)
    DS->>HW: 2. Dual-DSI LP DMA write DCS 0x10 (SLEEP_IN) in BLLP
    DS->>DS: IOSleep(120 ms)
    DS->>HW: 3. DPU INTF_1/2 TIMING_ENGINE_EN = 0; wait INTF_STATUS bit0==0 (<=25 ms)
    DS->>HW: 4. DSI0/1 CTRL clear VID_MODE_EN & ENABLE; dsi_sw_reset() (save/restore regs)
    opt Stage 1D (disp-standby=3)
        DS->>HW: 5. DSI0/1 LANE_CTRL ULPS request (verify LANE_STATUS) + gate DISP_CC byte/pclk/esc/mdp CBCRs
    end

    Note over WS,TP: Screen-On / Wake Exit
    WS->>NLD: first non-blank swap (panel_off=0) or HasPoweredOn
    NLD->>DS: sheng_display_standby_ensure_awake() (serialized before flip!)
    opt Stage 1D (disp-standby=3)
        DS->>HW: 1. Ungate DISP_CC mdp/byte/pclk/esc CBCRs (wait CLK_OFF==0) + DSI ULPS exit
    end
    DS->>HW: 2. DSI0/1 CTRL = ENABLE | CMD_MODE_EN | LANE0..3 | CLK_EN (LP mode)
    DS->>HW: 3. Dual-DSI LP DMA write DCS 0x11 (SLEEP_OUT) -> IOSleep(120 ms)
    DS->>HW: 4. Dual-DSI LP DMA write DCS 0x29 (DISPLAY_ON)
    DS->>HW: 5. Restore DSI0/1 CTRL (VID_MODE_EN=1) + DPU INTF_1/2 TIMING_ENGINE_EN=1
    DS->>TP: sheng_touch_post_display_wake() (verify THP counter advancing)
    NLD->>NLD: resume direct scanout & flip frame
    BL->>HW: BL_EN bit6=1 + restore brightness after 2 shown frames
```

- `[MODIFY]` `UniXNU/drivers/GopFramebuffer/NativeLegacyDisplay.cpp`: weak-import `sheng_display_standby_notify(bool off)` (triggered on `reason == 5` after `directToBoot()` + `500 ms` debounce) and `sheng_display_standby_wait_awake(void)` (serialized before `flip()` on `reason == 0`).
- `[MODIFY]` `UniXNU-sheng/package/TouchProbe.cpp`: export `sheng_touch_post_display_wake(void)` to verify THP counter resumes after `0x10 → 0x11` and re-kick scanning/FW if needed.
- `[MODIFY]` `UniXNU-sheng/package/ShengSleep.cpp`: call `sheng_display_standby_sleep_quiesce()` in `kIOMessageSystemWillSleep` and `sheng_display_standby_wake_async()` in `kIOMessageSystemHasPoweredOn` / `WillNotSleep`.

---

### Track 2 (System Sleep): `platform-sleep` Profiling, Auto-Sleep Governance & Deepening

- **2A (`[NEW]` `scripts/nm-perf/sheng_sleep_power_test.sh`, Build `cd88cc`)**: Detached on-tablet sleep-drain harness recording pre/post `kern.unixnu_charger_diag` (`mAh`, `soc%`, `mV`, `mA`, `bat_temp`), `kern.unixnu_disp_diag`, `pmset -g stats`, Wi-Fi reconnect latency, WindowServer PID continuity, and computing true average sleep wattage `P_sleep = (delta_mAh * avg_mV) / (1000 * (delta_s / 3600))`.
- **2B (Auto-Sleep Policy Governance)**: After 3× clean sleep/wake cycles, configure user-approved `pmset -b displaysleep 2 sleep <N>` (AC `sleep 0`), document `UURemote`'s `PreventUserIdleSystemSleep` assertion, and keep upstream `UniXNU/scripts/make-macos-autologin-addon.py` untouched.
- **2C (Deepening `platform-sleep`, Build `cd88cd`)**:
  1. Display standby integration via `ShengSleep.cpp` (`~1.0–1.5 W` savings).
  2. Audit `boot_reset_wdt_stats` (`wdt_pinging` vs `wdt_stopped`): if watchdog tick is inactive and `gSleepWakeAfterS == 0`, evaluate opt-in `platform-sleep-psci=1` (`0x41000044` cluster sleep on CPU 0 in `sleepBootWait`, after verifying PDC wake-SPI routing for Lid GPIO 171 / Power SPMI).
  3. If post-E2 `platform-sleep` still exceeds `0.6 W`, evaluate opt-in `wifi-sleep-l1=1` / `SN7` NoC unvote on `WillSleep` (preserving instant Wi-Fi recovery without PCIe teardown).

---

## 6. Verification Plan

### Automated Host Tests (Mandatory Before Every Kernel Build)
1. `UniXNU/drivers/ArmCpu`: `python3 tools/check-psci-idle-host.py`, `python3 tools/check-sleep-host.py`, `python3 tools/check-mmio-access.py` (extended with `ARMCPU_PSCI_MODE_PARKED = 4`).
2. `UniXNU-sheng`: `python3 scripts/check-cpufreq-snapshot-host.py`, `python3 scripts/check-power-policy-host.py`, `python3 scripts/check-sheng-sleep-host.py` (extended with `panel_off` core-parking debounce + bright-screen L3 2-window SPI-burst filter).
3. `UniXNU-sheng`: `python3 scripts/check-display-standby-host.py` (new C11/C++17 ASan/UBSan suite covering MSM DSI DCS short-write packing, KTZ8866 `BL_EN` bit-6 mask preservation, `DISP_CC` CBCR ordering, and timeout fallback FSM).
4. `UniXNU`: `python3 scripts/check-kernel-archive-flags.py` + offline `__DATA` prelink verification; always build both a safe baseline image and the feature test image.

### Staged Hardware A/B Matrix (Explicit Per-Action User Consent Required Before `fastboot boot`)

| Phase / Build | Boot-Args / Runtime Knobs | Pass Criteria & Measurements |
|---|---|---|
| **Build 1 (`cd88cc`) — Step 1**: Boot & Stage 1B Read-Only Audit | `awdl=1 gpu-dcvs-span=1 gpu-ifpc=1 armcpu-psci-idle=4 disp-standby=1 diag=1` | Clean boot; capture `[disp standby]` live `DISP_CC`/`MDP`/`DSI0+1` dump; verify KTZ8866 `BL_EN` bit-6 readback. |
| **Build 1 (`cd88cc`) — Step 2**: Track 3 Same-Session `panel_off=1` 4-Way A/B (`30–60 s` each, unplugged, Steam off) | `park=0,psci=0` vs `park=1(0x07),psci=4` vs `park=2(0x01),psci=4` vs `park=2(0x01),psci=0` | `pd_cpu` wake rate drops `117 Hz -> < 2 Hz`, `err=0`, `gicr=0`; compare W vs `2.521 W` record; verify instant wake + `spi_mask` restored to `0x78`. |
| **Build 1 (`cd88cc`) — Step 3**: Track 3B Bright Desktop L3 + 2077 Guard | Zero-fork `ctypes` `kern.unixnu_cpufreq` (60 s) + cool 2077 run | Bright desktop settles to `l3=691/1056 MHz` (`gx_off=100%`); 2077 `>= 19.1–19.4 Avg FPS`, `P50 <= 50 ms`, `0` faults. |
| **Build 1 (`cd88cc`) — Step 4**: Track 2A Baseline `platform-sleep` Drain | `sheng_sleep_power_test.sh` (15–30 min unplugged sleep, `UURemote` paused) | Baseline `platform-sleep` W (pre-display-standby) + 3× clean sleep/wake cycles. |
| **Build 2 (`cd88cd`) — Step 5**: Track 1 Stage 1C (`disp-standby=2`) & 1D (`disp-standby=3`) | `disp-standby=2`, then `disp-standby=3` (`panel_off=1` + `platform-sleep`) | Artifact-free wake, touch/stylus intact, `latch>50ms == 0`; target `panel_off=1` **`< 1.5 W`** and `platform-sleep` **`< 0.8 W`**. |
| **Build 2 (`cd88cd`) — Step 6**: Track 2B/2C Auto-Sleep Policy & Wrap-Up | User-approved `pmset -b sleep <N>`, verify auto-sleep & clean wake | Update `HANDOFF.md`, clean per-repo commits (zero AI attribution). |
