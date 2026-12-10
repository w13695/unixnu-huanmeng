# SM8550 (sheng) macOS 27.3 Full-Stack Energy Efficiency Plan

- **Date**: 2026-12-10
- **Target**: Xiaomi Pad 6S Pro (`sheng`, SM8550, 12 GiB, Adreno 740 `0x43050a01`, macOS 27.3 `26C5035r`, 9800 mAh / ~38 Wh battery)
- **Baseline (Measured on Hardware, `cd88bx-span1-12g`, 2026-12-10)**:
  - **Screen-off idle (`panel_off=1`, battery discharging, `51–52%`, `3.884–3.888 V`)**: **`-785` to `-904 mA`** (**`3.05–3.51 W`** continuous draw; ~10–12 h screen-off drain!)
  - **Active 3D gaming (Cyberpunk 2077 `1024×768`, battery)**: `18.28–18.95 Avg FPS`, rapid `CPU3-7 → 91–97 °C` & `GPU → 85–92 °C` thermal saturation, `~32–34%` inter-submit GPU idle bubbles (`gap = 51–81 ms`), `~170+` full 2 MiB L2 UCHE wipes/frame (`gmem`/`planner`/`a2d`).
- **Goals**:
  - **Screen-off idle (awake `panel_off=1`)**: `3.05–3.51 W` → **`< 1.2 W`** (Wave E0+E1), and **`< 0.35 W`** with automatic system sleep (`platform-sleep=1` + `pmset sleep`) / panel DSI sleep (Wave E2).
  - **Screen-on static desktop (50% brightness)**: minimize SoC power (`< 1.8 W` excluding backlight) and wakeup rate (`< 80 wakeups/s`).
  - **Active 3D gaming (2077 `1024×768`)**: improve **FPS/W** to keep thermal equilibrium below `therm_cap`/`LMh` knee and push sustained average past **`20.0+ FPS`**.

---

## 1. Verified Root-Cause Breakdown of the `3.05–3.51 W` Screen-Off Draw

All findings below are verified against live hardware telemetry (`kern.unixnu_charger_diag`, `kern.unixnu_cpufreq`, `kern.unixnu_disp_diag`, `pmset -g`) and local kernel sources:

1. **System Never Enters Sleep (`pmset sleep = 0`)**:
   - `platform-sleep=1` is already enabled in `BootWatchdogPolicy.c:84` and `[sleep] stage=2` (`ShengSleep.cpp` + `ArmCpu` registered with lid & power-key wake sources, `SleepDisabled=0`), yet `[sleep] sleeps=0` because `pmset -g` has `sleep = 0`, `powernap = 1`, `tcpkeepalive = 1`. After `displaysleep = 2`, macOS enters `panel_off=1` and stays 100% awake burning `3.05–3.51 W`.
   - Note: lockscreen power-button sleep behavior (`docs/issues/2026-12-10-lockscreen-power-button-no-sleep.md`) must be verified alongside `pmset` / `ButtonProbe.cpp` (`420 ms` tap stretch).
2. **`panel_off=1` CPU/L3/DDR Governor Leaves High Floors & Uncapped Spikes (`CpuFreqProbe.cpp` & `CpuFreqSnapshot.h`)**:
   - `d0` (A510/E) stays pinned at **`787.2 MHz`** (`gEFloorKHz`) even when `panel_off=1` and `busy_pm=0` (`lut_min_khz = 307.2 MHz`). The historical comment (`CpuFreqProbe.cpp:1169`, "CPU0 services default GIC SPIs") predates `ArmCpu` `f29192f` (which moved peripheral SPIs to P-cores).
   - `L3` stays at **`1056–1267 MHz`** (`lut_min_khz = 307.2 MHz`) because `panel_off` sets `p.l3_mode = SHENG_CPUFREQ_L3_ADAPTIVE` instead of `SHENG_CPUFREQ_L3_MIN`, and `p.max_khz[0..2] = 0` lets transient background work spike `d1` to **`2.80 GHz`**.
   - `mem_bcm_max_tier` stays **`1` (`34.4 GB/s`)** instead of `0` during `panel_off`, and `poll_idle_ms = 50 ms` wakes a core 20 times/sec indefinitely.
3. **GPU GX Domain Always Powered On (`ACD` & `IFPC` Disabled in `GpuPowerProbe.cpp`)**:
   - `GpuPowerProbe.cpp:22,1993,2702` leaves both **`enable_acd = 0`** (despite `NativeAdrenoService.cpp:403` setting `enable_acd = 1`) and **`enable_ifpc = 0`** (and holds GMU OOB `GPU_SET` continuously).
   - Plumbing is already 80% in place: `ShengGmuVotes.c` already implements `enable_acd` & `enable_ifpc` HFI startup tables; `NativeAdrenoRing.cpp:202,274` already brackets every submit with `CP_SET_MARKER (0x101 IFPC off ... 0x100 IFPC on)`; `NativeAdrenoPwrupList::pack()` already packs A7xx `ifpc_regs`/`ifpc_values`/`dynamic_triplets`.
   - Remaining gaps (explicitly documented in `NativeAdrenoService.cpp:404-405`): (a) populate the A740 IFPC restore register list (`a740_ifpc_pwrup_reglist`), and (b) guard `CP_RB_WPTR` / GX MMIO accesses (e.g. `heartbeat()`) with GMU OOB `GPU_SET` handshake when IFPC is on.
4. **CPU Cores Only Use Shallow `WFI` (No `PSCI CPU_SUSPEND` Core Power-Down)**:
   - `ArmCpu.cpp:74,1413` only executes `WFI` (clock-gating, zero rail power-gating) for all 8 cores. `ArmCpu` already contains a read-only `PSCI_FEATURES(CPU_SUSPEND)` probe gated by `diag=1` (`armcpu_psci[0..3]`), which has not yet been leveraged to enable `PSCI CPU_SUSPEND` power-down states on long idle spans.
5. **Display (`panel_off=1`) Only Zeroes Backlight (`AppleARMBacklight.cpp`), Keeping 3K 120 Hz DPU + DSI PHY Active**:
   - `AppleARMBacklight.cpp` zeroes the dual KTZ8866 LED drivers on blank frames, while DPU MDP pipes + DSI PHY + DDR display fetch continue running at 120 Hz.
   - During screen-on desktop, `GopFramebuffer` uses software timer polling instead of hardware DPU VBlank IRQ (`caihong` `PadDpuVblank.inc` model) and fixed 120 Hz refresh with no idle VFP drop.
6. **Peripheral & Radio Wakeups (`awdl0`, `WCN7850`, `Touch`/`Pen`)**:
   - `awdl0` stays `UP, RUNNING` while `panel_off=1`, preventing deep WCN7850 DTIM sleep (`sheng_wifi_awdl_sleep_quiesce` is currently only wired to `kIOMessageSystemWillSleep`, not `panel_off`).
   - `[pen]` shows continuous background packets (`other` incrementing during `panel_off=1`).

---

## 2. Measurement Harness (Mandatory Before/After Every Wave)

Create a lightweight read-only host script `scripts/nm-perf/sheng_power_probe.sh` that records over a 30 s window (with zero screen touches, battery discharging, fixed brightness for screen-on tests):
- Battery average current (`mA`), voltage (`mV`), **average power (`mW`)**, and battery temp (`°C`) from `kern.unixnu_charger_diag` (`battery-raw` + `AppleSmartBattery` `InstantAmperage`/`Voltage`).
- `kern.unixnu_cpufreq` (`d0/d1/d2/L3` frequencies, `mem_bcm` tier, `panel_off`, `sequence/s`).
- `kern.unixnu_disp_diag` (`[gpu dcvs]`, `[thermal]`, `[thermal lmh]`, `[sleep]`, `[pen]`, `[cpu wake]`).
- `top -l 2 -s 10 -o idlew` wakeup rates.

**Four Standard Operating Points**:
1. **OP-1 (`panel_off=1` awake idle)**: screen blanked, unlocked/locked steady state, Wi-Fi connected, battery.
2. **OP-2 (true system sleep)**: `pmset sleepnow` / power-button / idle sleep with `platform-sleep=1` — measure battery mAh drop over 10–30 min + wake reliability (lid & power button).
3. **OP-3 (screen-on static desktop)**: unlocked desktop, 50% brightness, idle 30 s.
4. **OP-4 (2077 `1024×768` benchmark)**: cool baseline (`PRE GPU < 48 °C`), report both **Avg FPS**, **`therm_cap` delta**, **average battery `W`**, and **`FPS / W`**.

---

## 3. Phased Execution Waves

### Wave E0 — Low-Risk `panel_off` & Idle Governor Tightening + Measurement Harness (Target: `-0.5 to -1.0 W` in OP-1, 0 hardware risk)
- **E0-1 (Measurement + `cp2077_bench.sh` upgrade)**:
  - Add `scripts/nm-perf/sheng_power_probe.sh` (OP-1 / OP-3 30 s wattage & wakeup sampler).
  - Fix `scripts/nm-perf/cp2077_bench.sh`: move `MID` sample to `t=85s` (actual mid-benchmark instead of loading screen) and capture `[thermal lmh]` + `kern.unixnu_charger_diag` (`mV`/`mA`/`W`).
- **E0-2 (`UniXNU-sheng` `CpuFreqSnapshot.h` + `CpuFreqProbe.cpp` — `panel_off` & idle efficiency)**:
  - When `panel_off == 1`:
    - Allow `d0` to drop to `lut_min_khz` (`307.2 MHz`) instead of holding `787.2 MHz` (keep `cpufreq-e-floor` boot-arg override; keep `787.2 MHz` when `panel_off == 0` unless explicitly lowered after verifying zero spinlock timeouts).
    - Force `p.l3_mode = SHENG_CPUFREQ_L3_MIN` (`307.2 MHz` instead of `1.06–1.27 GHz`).
    - Force `p.mem_bcm_max_tier = 0` (release DDR `34.4 GB/s` floor when panel is off).
    - Cap `p.max_khz[1] = 1400000`, `p.max_khz[2] = 1500000` (prevent 2.80 GHz background spikes while screen is off).
    - Raise `p.poll_idle_ms = 200` (5 Hz instead of 20 Hz while `panel_off=1`).
  - Add host unit tests in `package/tests/cpufreq_snapshot_host.cpp`.
- **E0-3 (`UniXNU-sheng` `WifiAwdl` + `Pen` idle quiesce on `panel_off`)**:
  - Pause `awdl0` off-channel active scanning when `native_legacy_panel_off == 1` (resume immediately on panel-on), gated by kill-switch boot-arg.
  - Inspect `[pen] other` traffic source during `panel_off=1` and gate non-wake pen polling when panel is off.
- **E0-4 (`pmset` & `platform-sleep` verification)**:
  - Verify `pmset` sleep settings (`sleep` vs `displaysleep`, `powernap`, `tcpkeepalive`) and diagnose lockscreen power-button sleep (`docs/issues/2026-12-10-lockscreen-power-button-no-sleep.md`) so the tablet reliably enters real `ShengSleep` (`[sleep] sleeps > 0`).

### Wave E1 — Hardware Silicon Power-Gating: GPU `ACD` + `IFPC` & CPU `PSCI CPU_SUSPEND` (Target: `-0.8 to -1.5 W` in OP-1 & OP-3, plus cooler OP-4)
- **E1-1 (GPU `ACD`, opt-in `gpu-acd=1` → default after validation)**:
  - Wire `gVoteInputs.enable_acd` in `UniXNU-sheng/package/GpuPowerProbe.cpp:2702` (matching `NativeAdrenoService.cpp:403`) behind `gpu-acd` boot-arg; verify GMU HFI startup, zero faults, and compare OP-4 wattage/thermals/FPS.
- **E1-2 (GPU `IFPC` GX Inter-Frame Power Collapse, opt-in `gpu-ifpc=1`)**:
  - Port the verified mainline Linux `a740` IFPC power-up register list (`a740_ifpc_pwrup_reglist` + dynamic triplets) into `UniXNU/drivers/Adreno740/NativeAdrenoPwrup.{h,cpp}` with full host unit tests.
  - Implement GMU `OOB_GPU_SET` / `OOB_GPU_CLEAR` guarding around `CP_RB_WPTR` updates (`NativeAdrenoRing.cpp`) and GX MMIO reads (`GpuPowerProbe.cpp` `heartbeat()` / `gpuRd()`), ensuring zero GX AHB stalls when GX is collapsed.
  - Gate behind `gpu-ifpc=1`, validate via RAM `fastboot boot` on OP-1, OP-3, and OP-4 (verifying `gx-off` transitions & zero GPU faults/hangs).
- **E1-3 (CPU `PSCI CPU_SUSPEND` Core Power-Down, opt-in `armcpu-psci-idle=1`)**:
  - First boot once with `diag=1` to read live SM8550 `armcpu_psci[0..3]` (`PSCI_VERSION`, `CPU_SUSPEND` features, OS-initiated vs Platform-coordinated mode) and idle residency histogram (`idlePeriods[0..3]`).
  - Based on real firmware capabilities + SM8550 DT idle states (`qcom,cpu-power-collapse` state IDs & residency thresholds), implement safe `PSCI CPU_SUSPEND` retention/power-down in `UniXNU/drivers/ArmCpu/ArmCpu.cpp` behind `armcpu-psci-idle=1`.

### Wave E2 — Display Subsystem Power: Hardware DPU VBlank IRQ, `panel_off` DSI Sleep, Idle Refresh Drop (Target: `-0.8 to -1.3 W` in OP-1, `-0.3 to -0.5 W` in OP-3)
- **E2-1 (Hardware DPU VBlank IRQ + 8-slot DPU SMMU, adapted from `caihong` `PadDpuVblank.inc`)**:
  - Replace `GopFramebuffer` software VSync polling with hardware DPU VBlank IRQ (eliminating continuous timer wakeups on desktop AND improving frame pacing in OP-4).
- **E2-2 (`panel_off` DSI/DPU Low-Power / Clock-Gate)**:
  - Investigate safe MIPI DSI `DISPOFF`/`SLPIN` or DPU fetch pause + MDP clock gate when `panel_off=1` (with clean instant resume before backlight ramp in `AppleARMBacklight.cpp`). Strictly RAM-boot tested with fallback kill-switch.
- **E2-3 (Static Desktop Refresh Drop `120 Hz → 60 Hz`)**:
  - After E2-1 VBlank IRQ is stable, support idle VFP switching when `WindowServer` has no swaps for `> 1 s`, stepping immediately back to `120 Hz` on HID/touch/swap.

### Wave E3 — Active Gaming Energy Efficiency (`FPS / W` & `20.0+ FPS` Sustained in 2077)
- **E3-1 (Eliminate Remaining ~98% L2 UCHE Wipes & `32%` Inter-Submit GPU Idle Bubbles)**:
  - Profile & eliminate the `gap = 51–81 ms` inter-submit GPU idle bubbles (`#37369/#37371/#37421`) so CPU+GPU run overlapped instead of burning CPU spin/wait power while GPU idles.
  - Cut the `~170` L2 wipes/frame (`gmem` `+76.8k` tiny linear passes + `emit_gmem_pass_epilogue`, `planner` `+55.0k`, `a2d` `+28.5k` `CP_MEMCPY` post-sync) — directly reduces DDR bandwidth wattage AND raises FPS.
- **E3-2 (Frame-Deadline GPU DCVS + Unified SoC Power Budget, per `LLM-Docs` `SHENG_120FPS_ROADMAP.md`)**:
  - Add `gpu-frame-dcvs=1` (drop OPP when frame headroom allows instead of pegging max OPP during light scenes) and `lmh-feedback=1` (soft-landing `d1/d2` voltage/clock cap before hitting hardware LMh cliff), maximizing sustained `FPS / W`.

---

## 4. Safety & Verification Rules
- Every kernel/driver power-gating feature (`gpu-acd`, `gpu-ifpc`, `armcpu-psci-idle`, DSI sleep, `panel_off` AWDL pause) MUST ship with an explicit kill-switch boot-arg and unit tests before first hardware boot.
- All hardware validation uses RAM-only `fastboot boot` with explicit user consent per boot; slot `a` stays active (`slot-retry-count:a > 4`).
- Never commit secrets, tablet IPs, SSH keys, serial numbers, chip IDs, or local policy files.
