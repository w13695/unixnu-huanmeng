# nm-weather-probe

Standalone Metal micro-probe used to isolate the Adreno 740 / NativeMetal primitive behind the Weather.app VFX `<500 ms` freeze without launching `Weather.app` or triggering TAL auto-restore.

## Build

```sh
# Tablet (arm64e, 16 KiB code pages by default; set UNIXNU_CODESIGN_PAGESIZE=4096 for 4K images)
scripts/nm-weather-probe/build.sh

# Local Apple Silicon Mac host check
ARCH=arm64 scripts/nm-weather-probe/build.sh
```

## Safe Cases (Default)

Running without `--allow-fault` executes only legal Metal API cases and never injects faults:

- `t1_tier2_valid`: Tier-2 argument-buffer dynamic texture + sampler (`sam.s2en.uniform.base2 ... a1.x`)
- `t2_tier2_null_tex`: Tier-2 `nil` texture slot 0 null descriptor read
- `t4_ldg_valid`: Tier-2 64-bit device pointer `ldg` + bounded loop + `discard_fragment()`
- `t7_tiled_d32s8_kill`: `252x96` SYSMEM + `TILE6_3` `Depth32Float_Stencil8` + Late-Z `kill` (8 frames × 16 draws)
- `t8_vs_resinfo_isam`: Vertex shader dynamic buffer indexing (`particle_quad_vert` pattern)

## Fault-Injection Cases (Strictly Gated)

The following cases intentionally submit invalid GPU handles/addresses and **can freeze or hard-reboot unpatched hardware**:

- `t3_tier2_oob_slot`: Out-of-bounds Tier-2 bindless texture slot (`0x1000000`)
- `t5_ldg_null`: Raw 64-bit `ldg` from `0x0`
- `t6_ldg_unmapped`: Raw 64-bit `ldg` from `0x0000ffffdead0000`

Fault injection is refused by default unless **all four safety gates** are satisfied simultaneously:

1. **Single explicit fault `--case`**: Omitting `--case` or specifying a non-fault case with `--allow-fault` is rejected (no batch fault runs).
2. **Explicit secondary confirmation**: Both `--allow-fault` and `--confirm-fault I_ACCEPT_FREEZE_OR_REBOOT` must be passed.
3. **Boot-arg preflight**: `kern.bootargs` must explicitly include both `gpu-ifpc=0` and `gpu-acd=0`.
4. **Device preflight**: The default Metal device name must contain `Adreno` (unless `--allow-non-adreno-fault` is explicitly supplied).

Step logs are opened with `O_CLOEXEC` and mode `0600` (`fchmod` enforced) and flushed with `F_FULLFSYNC` before each GPU commit. Obtain explicit per-run user approval before executing any fault case on hardware.
