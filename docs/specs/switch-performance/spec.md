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
- `-iamfish-speed-probe`: Unity's own timers; `[iamfish-clock]` times each step of the main thread and counts the physics steps of a frame (an optimised package has no markers for them). Check `time x1.0` and the pictures: a dead fish or an open menu stops the game and looks faster.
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
| Second passes of the layered shader drawn together ([why](../hdrp-urp-visual-remediation/gles3-readiness.md#layered)), and opaque objects ordered by shader (`VariantOrder.cs`) | 612 to 230 shader changes, 34000 to 19700 OpenGL calls, about 93 to 64 ms (with `-iamfish-gl-probe` on in the second) |
| Still objects joined ([rules](#joining-still-objects)) | same run, both variants: 1820 to 1228 draws, 733 to 306 shadows, drawing step of the main thread 48 to 37 ms; triangles 2.84 to 3.29 million, 78 MiB of new meshes in the level |
| Car dust far from the camera rests (`FarParticles.cs`) | same run: start of the particle step 14.7 to 4.2 ms on a busy computer |

The times come from an emulator on a computer that did other work, so only comparisons within one run count. The frame rate itself moved between 12 and 18 with that work.

What the main thread does in this view, measured with `[iamfish-clock]` at 17 frames per second: three physics steps 13 ms, particles and late scripts 5.5 ms, scripts 2 ms, drawing 30 ms with 8 ms of waiting for the drawing thread. At 30 frames per second there are two physics steps.

Not judged yet, because a desktop card hides it: triangles. 3.3 million in a frame are a lot for the console's graphics chip, so a change that lowers them (`lod`) may help there although the emulator shows nothing.

Tried without a useful effect in the emulator: fewer details (LOD bias), no shadows from objects with baked light, no particles, order by material alone, Mesa without checks.

## Joining still objects
Why: in the first view of Gold_1, 854 of 939 visible objects never move, and each costs time on both threads.

- The Android build joins them while it writes a level (`scripts/merging/`, `IProcessSceneWithReport`). The project's scenes do not change, and Linux builds keep the single objects. The argument `-iamfishNoJoin` of the editor leaves them single.
- Joined: active objects without a body, animation, level of detail or script above them, that no script or timeline refers to, with opaque materials of the families Layered, Standard and URP Lit. Those with a lightmap join only their shadows.
- One joined object holds one material, one layer, one shadow setting, one reflection probe, one light, one set of hiding areas and one vertex layout within a cube of 20 m. An object larger than 20 m stays single, so that parts out of view are still skipped.
- Light probes light an object from one place. Objects are joined when that light differs by at most 20 % from the one the joined object gets (`JoinLight.cs`).
- Shadows: the still objects of a cube throw one shadow together, from a mesh with places and directions only. Objects with cut-out materials keep their own.
- The game hides some areas while the camera is elsewhere (`VisualsAreaTrigger`). Only objects of the same areas are joined, and the joined object goes into the list of the same triggers.
- Layered and Standard can shift textures by the place of the object. The joined mesh keeps the shift of each part in `TEXCOORD7`, which these shaders add.
- Colliders, names and the object tree stay. Only the drawn parts are replaced.
- Limits: the picture stays the same (compare the same place), the level's memory grows by less than 100 MiB, and the count of draws in the first view of Gold_1 falls by a third or more.
- Out of scope for now: objects with levels of detail, plants (they move by their own place).

## Acceptance
- The probe's draw count agrees with Unity's own count.
- Each change that stays has a before and after from one method above, and pictures of the same place without missing objects.
- A console run writes the same report to `iamfish.log`.

## Out of scope
Raising clocks beyond what the system gives to games.
