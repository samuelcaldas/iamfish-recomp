# Spec: 30 Frames per Second on Switch, Handheld

- **Status**: `approved` (asked by the user on 2026-12-30)
- **Related**: [Switch port](../switch-port/spec.md), [memory budget](../switch-port/memory-budget.md), [occlusion](../occlusion/spec.md), [settings screen](../settings-screen/spec.md)

## Goal
Every level holds 30 frames per second on a console in handheld mode (1280x720 screen, stock clocks: processor 1020 MHz, graphics 307 or 384 MHz). Loading may use the faster processor mode that the system offers for that.

## How to measure
1. Compare runs only with: the same place in the level, handheld mode, no other emulator or build running, and both variants in one run when possible.
2. Judge speed with a package that is not a development build. The development build is for names of timers.
3. The emulator ranks changes. It cannot prove the goal: it translates the processor code, and a desktop card does the drawing. Only a console proves 30 frames per second.
4. Run the emulator with `--fast`. Its debugger, on by default for the thread list, makes every instruction about ten times slower: all frame rates in this project from before 2026-12-30 03:00 carry that error.
5. Find the owner of the time before changing it: Unity's main thread, the driver on the drawing thread, or the graphics chip.

## Tools
- `-iamfish-gl-probe` in the player arguments: every 5 s the Switch layer logs the frame time, the time inside OpenGL calls, the calls of each function and the time in the frame exchange.
- `-iamfish-gl-nodraw`: every 20 s the layer switches between normal drawing and ignoring all draw calls. The difference is the most that any other graphics driver can save.
- `-iamfish-gl-frames` with the probe: every 20 s, all calls of one frame go to `gl_frame_<n>.txt`, which the emulator script moves to its output folder.
- `-iamfish-gl-noerror`: asks Mesa to skip its checks of each call.
- `-iamfish-speed-probe`: Unity's own timers.
- `scripts/switch/run_emulator.py` runs in handheld mode; `--docked` for the other.

## Decision rule for the graphics driver
- Ignoring the draws barely helps: stay on Mesa and reduce Unity's work.
- It helps a lot and the time is inside OpenGL calls: replace the driver, with an ADR. Candidates: `deko3d` under a GLES3 layer (the Megabonk port did this), or Vulkan with NVK (the Sonic Dream Team port did this).
- The time is in the frame exchange or in fences: that is the emulator's graphics, and says little about a console.

## Measured on 2026-12-30: the driver is not the limit
Gold_1, first view in the glass bowl, handheld, development build, Switch emulator with `--fast`, other work running on the computer:

| | Draws as usual | Draws ignored |
|---|---|---|
| Frame | 96 to 150 ms | 83 to 137 ms |
| Inside OpenGL (drawing thread) | 50 to 78 ms | 19 to 30 ms |

Both threads work at the same time, and Unity's main thread is the longer one, so a driver that costs nothing would save less than a tenth. Decision: stay on Mesa and reduce the work of Unity first. The question returns when the main thread needs less than the drawing thread. The frame has 1840 draws, 624 shader changes and 34000 OpenGL calls; applying shaders alone costs the main thread 58 ms in this build.

## Done
| Change | First view of Gold_1, emulator, optimised package |
|---|---|
| Occlusion data ([spec](../occlusion/spec.md)) | 2160 to 1840 draws, about 12 % of the frame time |
| Second passes of the layered shader drawn together ([why](../hdrp-urp-visual-remediation/gles3-readiness.md#layered)), and opaque objects ordered by shader (`VariantOrder.cs`) | 612 to 230 shader changes, 34000 to 19700 OpenGL calls, about 93 to 64 ms |

Tried without a useful effect: fewer details (LOD bias), no shadows from objects with baked light, no particles, order by material alone, Mesa without checks.

## Acceptance
- The probe's draw count agrees with Unity's own count.
- Each change that stays has a before and after from one method above, and pictures of the same place without missing objects.
- A console run writes the same report to `iamfish.log`.

## Out of scope
Raising clocks beyond what the system gives to games.
