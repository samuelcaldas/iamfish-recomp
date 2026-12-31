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

- Frame counter, in debug builds only and on by itself: frames per second, the average since the level loaded, the slowest frame, memory, and graphics time when the system gives it. It is in the upper left corner and, every 5 s, in the log after `[iamfish-frames]`. `-iamfish-no-frame-counter` turns it off. A release package has none, so speed is still judged by the probes. Unity gives no graphics time while the player setting for frame timing is off, as it is now.
- `-iamfish-console-report`: every 5 s the Switch layer logs frame times, how busy each core, each thread and the graphics chip are, the clocks and the temperature. It also keeps the console from sleeping while it measures (a console slept after ten minutes without a button and cut a run short). Each start also logs, without any argument, the system version, the memory, the cores allowed and the clocks.
- `scripts/switch/console_card.py`: puts a package on a console over USB and brings back `iamfish.log` and the new crash reports.

## Measuring on a console
1. Make a package folder with `assemble_sd.py --sd DIR`, run it once in the emulator with the same arguments, then `console_card.py --install DIR --arguments "..."`.
2. Close the USB program on the console. Hold R while starting an installed game, and open I Am Fish from the homebrew menu. Opened from the album, that menu has too little memory, and the game says so and stops.
3. When the game has ended, open the USB program again and run `console_card.py --collect`.

Arguments of the first run: `-iamfish-console-report -iamfish-speed-probe -iamfish-cycle=shortshadow,half,lod`. Start the first level from the menu, skip the opening, and leave the fish still in the bowl for three minutes. Reading it: `shortshadow` shows what half the shadow distance saves, `half` helps when pixels are the limit, `lod` when triangles or the count of objects are. A graphics chip near 100 % is the limit; a main thread near 100 % with an idle graphics chip means the processor is.

### Without touching the console
While the homebrew menu sphaira is on the screen, its FTP server carries files. The common guide and tool are in the sibling repository `nx-devlink`: `docs/sphaira-ftp.md` and `scripts/sphaira_ftp.py ls|get|put`; that repository also holds the turn queue of the shared console and the remote buttons and screenshots.
- Folder on the card: `/switch/iamfish`; program: `iamfish.nro` (built at `build/switch/iamfish.nro`).
- Read after a run: `/switch/iamfish/iamfish.log`, and after a crash the newest file of `/atmosphere/crash_reports`. `scripts/switch/symbolize.py` names its addresses.
- A change of the player arguments needs no build: send a new `/switch/iamfish/arguments.txt`. The tool sends only `.nro` files, so use `curl -T` for this one.
- `iamfish.log` keeps earlier runs: read from the last `new session` line.
- `scripts/switch/console_remote.sh` does all of this for this game: `send-package NEW OLD` (only the files that differ; sizes are compared), `send-program`, `send-arguments`, `get-log`, `press`, `watch`, and `idle SECONDS`, which waits and presses a harmless button every 4 minutes so that the console does not sleep.
- `python3 scripts/switch/read_speed_log.py LOG` turns the log of a run with `-iamfish-cycle` into a table of what each variant saves.
- Never commit the console's address.

- **Tests skip the cutscene**, on every device: PLUS or START once the level is loaded, then A. `console_remote.sh skip-cutscene` does it on the console, `scripts/measure_phone_heat.py` on a phone.

## First run on a console, 2026-12-30
Handheld, stock clocks (processor 1020, graphics 307, memory 1331 MHz), system 20.5.0, first level, fish still in the bowl, shadows to 50 m, 1625 draws, 4.8 million triangles. A remote-control agent was active on USB; its effect on speed is not measured. Medians:

| Variant | Frames per second | Frame time |
|---|---|---|
| usual | 4.9 | 207 ms |
| `half` (render scale 0.5) | 7.8 | 128 ms |
| `lod` | 5.0 | 203 ms |
| `shortshadow` (25 m) | 4.7 | 213 ms |

- **The graphics chip is the limit**: 93 to 99 % busy. Cores 0, 1 and 2 are 17, 42 and 12 % busy. The menu runs at 12 to 17 frames per second, also with the chip at 97 %.
- A quarter of the pixels saves 79 ms, so work per pixel costs about 105 ms and the rest about 100 ms (estimate: triangles, shadow map, passes at full size). The goal is 33 ms: both halves must shrink, neither alone is enough.
- The emulator drew with a desktop card and pointed at the processor. **Its frame rates say nothing about the graphics cost.** Work on the processor, threads and draw calls has no visible effect until the graphics chip is relieved.
- Loading level 1 from the map takes about a minute and a half (17 to 20 reports of 5 s); the four minutes of a test also hold the cutscene. No thread is busy meanwhile: the loading threads use less than a third of a core, and for much of the time the main thread waits. So they probably wait for the card; not proven, and the faster processor mode may then help little.
- Loading the opening took about two minutes. The temperature could not be read.

### What each part costs
Second and third run on the same day: level 1, the round bowl on the shelf, fish still, 720p. Medians of the still part.

| Graphics chip | Variant | Frame time | Saves |
|---|---|---|---|
| 307 MHz | usual, 870 draws, 2.8 million triangles | 135 ms (7.4 frames/s) | |
| 307 MHz | `noshadow` | 115 ms | 20 ms |
| 307 MHz | `nolights` | 125 ms | 11 ms |
| 307 MHz | `nopost`, `near`, `noopaque`, `nodepth`, `noparticles` | 133 to 137 ms | nothing measurable |
| 307 MHz | `norender` | 25 ms | 111 ms |
| 460 MHz | `noshadow`+`nolights`, 2.2 million triangles | 78 ms (12.9 frames/s) | |
| 460 MHz | the same and `half` | 60 ms (16.8 frames/s) | 18 ms |
| 460 MHz | the same and `lod` | 78 ms | nothing |

- Drawing the objects is the cost. Screen effects, copies of the picture and particles are not worth work now.
- With shadows and extra lights off, a quarter of the pixels saves only 18 of 78 ms, so pixels cost about 24 ms (estimate). Most of the rest does not depend on the resolution, which points at vertices and triangles.
- That picture has 3.4 million vertices for 2.2 million triangles. Counted in the package (`scripts/switch/census_vertices.py`): the meshes of the level hold no equal vertices to join (8 451 201 of 8 463 184 differ), and their order already suits the chip's cache (3 % worked out twice). Neither is worth work. What is left: fewer triangles and smaller vertices (44 to 52 bytes now).
- The first target is the distant houses, `vista_island_houses_01` and `_2`: 1.48 million vertices in two meshes, their centres more than 1 km from the shop. One of them seems to be in the picture of the bowl (the probe counts 387 thousand triangles in 5 objects between 320 and 640 m), about a fifth of its vertices. Joining the vertices within 1 m, a pixel wide at 624 m, leaves 48 % of the vertices; within 2 m, a pixel at 1247 m, 29 % (`scripts/switch/try_far_meshes.py`, an estimate that ignores colours and textures). Not built yet.
- The two chip speeds were measured in separate runs.

### How a frame divides
Same runs, bowl in level 1. Processor time is the share of a core that a thread used, times the frame time; it holds any time the thread spends waiting in a loop.

| Run | Frame | Main thread | Drawing thread |
|---|---|---|---|
| 307 MHz, usual | 137 ms | 37 ms | 37 ms |
| 460 MHz, `noshadow`+`nolights` | 78 ms | 43 ms | 43 ms |
| the same and `half` | 59 ms | 38 ms | 41 ms |
| `norender`, either clock | 25 ms | 20 ms | 5 ms |

- At 460 MHz without shadows and extra lights: about 24 of 78 ms follow the number of pixels, the other 54 ms do not (vertices, triangles and fixed work of the graphics chip, not separated yet).
- **The processor is the second limit.** The two threads work side by side, each about 40 ms per frame. With a free graphics chip that would still mean about 25 frames per second, so 30 needs less processor work too: fewer draws and fewer visible objects. 20 ms of the main thread remain with nothing drawn.

What fills the main thread in the usual run (`[iamfish-clock]`, milliseconds per frame):

| Work | Time |
|---|---|
| physics steps: 3 per frame, engine 7 and the game's scripts 5.6 to 6.5 | 14 |
| scripts of the frame (`Update`, `LateUpdate`, animation) | 8 |
| preparing the draws | about 15 (the rest of the 37 ms that the thread is busy) |
| waiting for the drawing thread and the graphics chip, inside `FinishFrameRendering` | about 95 to 115, not part of the 37 |

- The game takes 3 physics steps per frame because the frames are slow, about 4.7 ms each. A step covers a sixtieth of a second, so at 30 frames per second it would take 2, and this part shrinks to about 9 ms by itself. By that count the main thread would need about 32 of the 33 ms: no reserve. Three steps cover only 50 ms of a frame of 137 ms, so at this speed the game also runs slower than real time.
- How much of the drawing thread's 37 ms is a loop inside the driver is not known. `-iamfish-gl-probe` times each OpenGL call and answers it, in a short run of its own, because it changes the speed.

### Before the simpler meshes, at 384 MHz
Level 1, full picture, right after the skipped cutscene, two runs: **7.9 frames per second**, about 1315 draws, 3.45 million triangles, 395 objects that throw shadows. Compare only the first 25 seconds: afterwards the bowl drifts by itself, the camera follows, and draws fall to about 1000.

The drawing thread by `-iamfish-gl-probe` (frame of 113 ms late in the run, 98 ms inside OpenGL; the probe did not lower the frame rate visibly):

| Work | Time per frame |
|---|---|
| waiting for the graphics chip, in one `glClear` | 42 ms |
| 18 uploads of small textures, 1.3 ms each | 23 ms |
| about 1000 draws | 22 ms |
| the other small calls | about 11 ms |

- The uploads came from this port's own bowl water (`scripts/urp_vehicle_water.py`): two textures for each bowl at each physics step. Now they are sent once per frame and only for water in view. Not yet measured; part of the 23 ms may turn into waiting.
- Loading level 1 took about 100 s. While it reads, requests are about 16 KiB each, 10 MB/s in all, and threads wait for them about 60 % of the time. The file layer now reads ahead ([android-layer](../switch-port/android-layer.md#waiting-and-system-files)). The first try on the console changed nothing (still about 100 s), because it covered `open` and the engine opens its archive with `fopen`; now both are covered.
- The console report counts requests of the game and reads that reach the card. In the emulator, from the start to level 1: 56 851 requests, 12 107 reads of the card, but 1491 MiB read for 589 MiB asked. Where the game read a few bytes at scattered places, almost every request still reached the card and brought 64 KiB, and every open file had its own buffer, with hundreds of opened files.
- So the block sizes come from a record of one run (`-iamfish-read-trace`, `scripts/switch/replay_reads.py`): 51 114 reads for 588 MiB. The replay gives 11 984 reads and 762 MiB with 8 blocks for all files that start at 16 KiB and double while reads follow; the first version gives 11 666 and 1418 MiB. Waiting for several reads in sequence before the block grows gave more reads and saved nothing. The emulator agrees with the replay: 56 009 requests for 589 MiB, 11 971 reads of the card, 765 MiB, and level 1 looks right.
- On the console (2026-12-31) that saved little: 95 s with the read-ahead, 87 to 89 s with package G. For about half of the time the three cores were nearly idle: about 680 reads of 30 bytes in 5 s, 1.2 s inside the reads, and the rest not counted anywhere.
- Cause, by the record: the engine opens the archive again for almost every asset and reads the 30 bytes before the file in it. Each open asked the card several times (`stat`, pieces, `open`), and the meter did not count opens. 12 632 of the 51 114 reads are such headers, at only 4697 places.
- So an archive is now opened once and stays open (`android_archive.c`), and the headers are remembered (`android_read_heads.c`, 768 KiB). The report has a new line, `opened N files in M ms`: in the emulator about 8100 opens up to level 1, 0.2 s in all. The time on a console is not yet measured.

### Package G on the console
2026-12-31, handheld, 384 MHz, level 1, no crash. 8.8 to 9.6 frames per second at the start of the level (7.9 before). The graphics chip is 96.6 % busy, no core is full.

The variants in one still view, the screen after the fish died: the camera stands still there. In the bowl it does not: the bowl rolls away without any input and the fish dies within three minutes, so a comparison there is not valid.

| Variant | Frame | Saves |
|---|---|---|
| usual, 699 draws, 1.59 million triangles | 84 ms | |
| without shadows, 395 draws, 1.05 million triangles | 68 ms | 16 ms |
| half resolution (640x360) | 50 ms | 34 ms |
| layered surfaces in two passes | 92 ms | costs 8 ms more, so the single pass is worth it |

Not measured: temperature (the report cannot read it), the roof, a whole level.

### Who holds the memory
The heap holds everything, so its total alone does not say what to make smaller. At each new peak the log now has a line with the requests of the game by size, the pages of Unity, and the rest (`android_memory_meter.c`), and lines with the pictures and buffers that the game created through OpenGL (`game_gl_formats.c`). In the Switch emulator, level 1 of package G: 2407 MiB, of which 71 MiB are requests of the game, 829 MiB pages of Unity, and 1505 MiB the graphics driver, the libraries and this layer.

The joined meshes of a level (109 MiB in level 1) were marked as readable by scripts, so Unity kept them twice. They no longer are; `scripts/switch/census_textures.py` prints the readable part of each file. Not yet measured in a package.


### The simpler meshes, in the emulator
Same buttons and same view in level 1, old package against the package of 2026-12-30 23:41, average of the first 25 seconds after the skipped cutscene. Counts only; the emulator's speed says nothing about the console.

| | Before | After |
|---|---|---|
| draws | 1000 | 1014 |
| triangles | 2.95 million | 2.26 million (23 % fewer) |
| vertices | 4.01 million | 3.31 million (17 % fewer) |

- The houses look the same in the cutscene, where they fill the picture. The water surface shows and tilts with the bowl. Not looked at: the houses from outdoors, and a bowl that comes into view later.
- The start test reports PASSED for the first time on this edition.

### Layered family drawn once
Package of 2026-12-31 00:51, bowl in level 1, both forms in one run (`-iamfish-cycle=twopass`), emulator, counts only:

| | Two passes | One pass |
|---|---|---|
| draws | 1219 | 1088 (11 % fewer) |
| triangles | 2.56 million | 2.09 million (18 % fewer) |
| vertices | 3.66 million | 2.71 million (26 % fewer) |

- Pictures 20 seconds apart, so in different forms, look the same. With the camera at nearly the same place the mean difference is 0.6 of 255; other pairs differ more because the camera sways.
- The Android emulator reports `[iamfish-layers] two passes`, the Switch emulator `one pass`.
- Outdoors on the roof (second checkpoint), three views: 9 to 15 % fewer draws, 22 to 29 % fewer vertices. Surfaces look the same in both forms, and the distant simplified houses look right.
- Not yet on a console.

### The same build on a phone
Galaxy S23, Android 17, 2340x1080, 2026-12-30, about 4 minutes: menu 60 frames per second, level 1 from 54 down to 37, no crash. A second run (`scripts/measure_phone_heat.py`, same still place for 6 minutes) shows that **heat causes the fall**: 46 to 50 frames per second for almost three minutes, then 29 to 40 once Android reports thermal status 2 and the skin passes 42 degrees. Memory stays at 2.8 GiB.

### Speed of the graphics chip
The game asks for 384 MHz in handheld mode, a setting that the system offers to games ([table](https://switchbrew.org/wiki/PTM_services)). `-iamfish-graphics-mhz=307|384|460` chooses another; both 384 and 460 were accepted on the console. The menu ran at 33.8 frames per second with 384 MHz and at about 27 with 307, the same ratio as the clocks; level 1 has not been measured at 384. Higher settings use more battery; how much was not measured.

## Threads
| Core | Who |
|---|---|
| 0 | Unity's main thread; job threads when it waits |
| 1 | Unity's drawing thread, alone |
| 2 | Job threads, sound, loading, garbage collection; those without a fixed core may move to 0 or 1 |
| 3 | the system; the start of the log tells whether the game may use it |

All run at priority `0x3B`, the one at which Horizon shares a core between equal threads ([why](../../../switch/source/android/android_pthread.h)). Unity records the draws on the main thread and the drawing thread sends them. Graphics jobs, which would spread the recording over more cores, [need Vulkan](https://docs.unity3d.com/2020.3/Documentation/Manual/class-PlayerSettingsAndroid.html) and do nothing with OpenGL ES.

Known gap: Unity does not find its `boot.config` on Switch (`no boot config - using default values` in the log), so settings such as the number of job threads cannot be given that way yet.

## Processor boost while loading
The system offers games a mode with the processor at 1785 instead of 1020 MHz and the graphics chip at 76.8 MHz ([table](https://switchbrew.org/wiki/PTM_services)). It suits loading only. Planned after the first console run, so that the run shows how long loading takes without it.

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

These numbers were taken with shadows up to 30 m, a choice left in the settings of the test card. A new player gets 50 m: 1617 draws and 4.8 million triangles in the same view, 11 to 12 frames per second on a busy computer (measured 2026-12-30 with an empty card). Measure with an empty card. Whether 30 m becomes the first setting on Switch is decided with the console run.

Not judged yet, because a desktop card hides it: triangles. 3.3 million in a frame are a lot for the console's graphics chip, so a change that lowers them (`lod`) may help there although the emulator shows nothing.

Tried without a useful effect in the emulator: fewer details (LOD bias), no shadows from objects with baked light, no particles, order by material alone, Mesa without checks.

## Joining still objects
Why: in the first view of Gold_1, 854 of 939 visible objects never move, and each costs time on both threads.

- The Android build joins them while it writes a level (`scripts/merging/`, `IProcessSceneWithReport`). The project's scenes do not change, and Linux builds keep the single objects. The argument `-iamfishNoJoin` of the editor leaves them single.
- Joined: active objects without a body, animation, level of detail or script above them, that no script or timeline refers to, with opaque materials of the families Layered, Standard and URP Lit. Those with a lightmap join only their shadows.
- One joined object holds one material, one layer, one shadow setting, one reflection probe, one light, one set of hiding areas and one vertex layout within a cube of 20 m. An object larger than 20 m stays single, so that parts out of view are still skipped.
- Light probes light an object from one place. Objects are joined when that light differs by at most 20 % from the one the joined object gets (`JoinLight.cs`).
- Shadows: the still objects of a cube throw one shadow together, from a mesh with places and directions only. Objects with cut-out materials keep their own. The joined shadow mesh is made simpler with cells of 5 cm, one point of the shadow map (50 m to each side in 2048 points); in level 1 that takes 69 % of 1.34 million triangles.
- The game hides some areas while the camera is elsewhere (`VisualsAreaTrigger`). Only objects of the same areas are joined, and the joined object goes into the list of the same triggers.
- Layered and Standard can shift textures by the place of the object. The joined mesh keeps the shift of each part in `TEXCOORD7`, which these shaders add.
- Colliders, names and the object tree stay. Only the drawn parts are replaced.
- Limits: the picture stays the same (compare the same place), the level's memory grows by less than 100 MiB, and the count of draws in the first view of Gold_1 falls by a third or more.
- Out of scope for now: objects with levels of detail, plants (they move by their own place).

## Fewer draws: candidates
Measured in the emulator with the package of 2026-12-30 23:41, bowl in level 1, by switching parts off in one run (`-iamfish-cycle=noshadow,shadow30,shadow60,lod`). Counts, not times:

| Variant | Draws | Triangles | Vertices |
|---|---|---|---|
| usual | 1230 | 2.57 million | 3.67 million |
| no shadows | 916 | 2.02 million | 2.95 million |
| no shadows from objects under 30 cm | 1213 | 2.59 million | 3.68 million |
| no shadows from objects under 60 cm | 1178 | 2.54 million | 3.64 million |
| `lod` | 1220 | 2.57 million | 3.66 million |

Without shadows 2.02 million triangles are drawn, but the visible objects have only 1.41 million. Most of the difference fits the family `Layered` (0.54 million in 116 objects), which is drawn twice on OpenGL ES ([why](../hdrp-urp-visual-remediation/gles3-readiness.md#layered)). Most promising first:

0. **Draw `Layered` once on Switch.** The second pass exists because OpenGL ES promises only 16 textures and the family needs 25. The log of a console gives the limit of its chip (`fragment texture units`). Estimate for the bowl's picture: about 100 draws and up to 0.5 million triangles fewer, and light worked out once instead of twice for these surfaces. The layers would mix before lighting, as in the original, so the picture may change slightly, towards the original. Unity compiles it for OpenGL ES (`check_urp_shaders.py`, 2026-12-31). Phones keep two passes. Done, see [below](#layered-family-drawn-once).
1. **Shadows of objects with levels of detail.** They keep their own shadow draws, because joining leaves them out. All shadows together are 314 draws, so that is the limit; leaving out small objects saves only 17 to 52. Joining the shadows of the simplest level would save perhaps 100 to 150 (a guess: how many of the 314 belong to such objects is not counted).
2. **Join objects of different materials.** The material alone keeps most still objects apart: 1282 joined draws would be 734 without it. Needs textures put together in arrays for the family `Layered`, or one material with the values in the vertices. The largest gain and the most work.
3. **Hide small far objects sooner.** 140 to 190 of the objects in view are the shop's small things.
4. **Larger cubes for joining** (40 m instead of 20): 822 instead of 1079 draws by the survey's simple count, but objects out of view are drawn more often, which costs vertices.

Not worth work: equal materials under different names. 836 of 2998 repeat another, but nearly all belong to effects, not to the levels.

## Distant scenery
Status: seen in the emulator, not yet on a console. In level 1, `vista_island_houses_01` goes from 794 265 to 418 794 vertices (511 to 1394 m away) and `_2` from 686 365 to 459 305 (195 to 1042 m); together 41 % fewer. With one tolerance for each whole object, `_01` kept 491 708 and `_2` all of its vertices. The shadow meshes go from 1 337 777 to 410 154 triangles.

- The Android build gives objects named `vista_*` with 5000 vertices or more a simpler mesh while it writes a level (`scripts/merging/IamFishSimplifyVistas.cs`). The project's scenes do not change. The editor argument `-iamfishNoSimplify` leaves them.
- The tolerance is one pixel of the Switch screen (720 lines, 60 degrees), for each vertex at its own distance to the nearest body of the level, with at least 20 m of room around each body. A part that near a body stays as it is, while far parts of the same object get simpler. Tolerances go in steps of 1.25; vertices at one place have one distance, so they stay together.
- Vertices within one cell of that size that face the same way and show the same sixteenth of the texture become one. All vertices of a cell share one place, so no gaps open.
- A mesh that would lose less than a fifth of its vertices stays as it is.
- Limits: no visible difference between two pictures of the same place through the shop's window and outdoors; fewer vertices in the probe's report.

## Acceptance
- The probe's draw count agrees with Unity's own count.
- Each change that stays has a before and after from one method above, and pictures of the same place without missing objects.
- A console run writes the same report to `iamfish.log`. With `-iamfish-console-report` it also logs every 5 s what the game read from files and how long its threads waited for it (`files:`), which tells whether the card limits loading.

## Out of scope
Raising clocks beyond what the system gives to games.

## Package H in the emulator

2026-12-31, release build with `--scenes test`, start values of the Switch in the hand (half resolution, low, no shadows, low textures), `run_emulator.py --fast`, level 1 loaded:

| | Package G | Package H |
|---|---|---|
| Memory in use | 2407 MiB | 1541 MiB |
| Graphics and libraries | about 1505 MiB | 749 MiB |
| Unity's pages | 829 MiB | 721 MiB |

The level loads and nothing crashes. The saving comes from the low textures and from the joined meshes, which are no longer held twice; the two parts were not measured apart. Not measured yet: the console, a phone, the dock.

**Open: too bright without shadows.** The sun then shines through the walls, and the first room of level 1 is overexposed. The owner chooses between no shadows with a weaker sun and low shadows, with pictures of the same view.

### Package H on Android

- Android emulator with 4 GB: level 1 loads, no crash before the test closes the game. The crash at that exit is inside the emulator's ARM translator (`libndk_translation`). The smoke summary says FAILED only because it refuses a software graphics renderer. Memory of the level was not measured: the test ends seconds after the load (1.53 GB PSS in the menu).
- Moto G30 (3.8 GB): level 1 is playable about a minute after the start, where package G crashed while loading it. Watched for 2 minutes. Memory not measured (the phone tool shows none, the app log was empty). Battery 32.6 to 37.5 °C in about 7 minutes. The picture is overexposed as in the Switch emulator, and the control hints are white shapes.

## Where the work stopped (2026-12-31)

The owner ended the round after these tests. Next, in this order:

1. Owner's choice on the brightness: no shadows with a weaker sun, or low shadows; show both, and full beside half resolution.
2. Console (V2): copy package H and the new program, set the stored video options to the light values in the menu, measure loading time and frames per second in the same still view; dock if possible; check one start by the home menu shortcut.
3. Dock values in the Switch emulator (`run_emulator.py --docked`).
4. Debug build with the frame counter; a guard so that a failed sound does not crash; a plan with the cost of each part of a frame before more speed work.
