# nm-hang-probe

Keeps the GPU busy with one draw for a chosen time, to see how the kernel copes when the GPU makes no visible progress. It is the tool for steps C3 and C4 of [`docs/issues/2026-12-17-weather-vfx-freeze-reset.md`](../../docs/issues/2026-12-17-weather-vfx-freeze-reset.md).

The fragment shader runs a bounded loop, so the GPU is healthy and the draw always ends by itself. Nothing here comes from Weather: a freeze with this tool means that the kernel's hang handling is at fault, not the app.

**Draws above 400 ms can freeze or restart the tablet. Get the user's consent before every such run, and save open work first.**

## Build and run

```sh
scripts/nm-hang-probe/build.sh                  # arm64e (tablet), ad-hoc signed, 4 KiB pages
ARCH=arm64 scripts/nm-hang-probe/build.sh       # plain arm64 (an ordinary Mac)

nm-hang-probe --ms 20,300 --repeat 3            # C3: the control, below the hang check's limit
nm-hang-probe --ms 4000 --allow-hang            # C4: the whole hang path
```

On a Mac, run it outside the Claude Code sandbox: inside it there is no Metal device.

Quit Weather first, and keep the log on a path that survives a restart (`--log`, default `./nm-hang-probe.log`). Every line is flushed to the medium before the next GPU work is committed, so after a freeze the last line names the step that was running.

With `gpu-ifpc=1` or `gpu-acd=1` the driver refuses to reset the GPU (`UniXNU-sheng` `b58c19e`), and it stays dead until a reboot. The tool therefore refuses draws above 400 ms there unless `--force-live-gmu` is given.

## Reading the result

| last line | meaning |
|---|---|
| `BEGIN target=4000ms` and the tablet froze | any GPU hang takes the system down; fix the kernel's hang path first |
| `END … result=gpu-error` or `pixels=bad`, then `AFTER … ok` | the driver reset the GPU and recovered; look for `[adreno recovery] … end st=0 restart=0` in the kernel log |
| `END … result=done pixels=ok` | the hang check did not fire; compare `measured` with the target |
| `result=no-answer` or `AFTER … FAILED` | the system lives, but the GPU did not come back |

Exit status: 0 all draws correct, 1 a draw failed or the GPU did not come back, 2 usage error or refused, 3 no Metal device or setup failed.
