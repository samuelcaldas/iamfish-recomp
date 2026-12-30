# Switch memory budget

[Game services](game-services.md) · [Plan](plan.md) · [GLES3 readiness](../hdrp-urp-visual-remediation/gles3-readiness.md)

This sets out the memory budget for the Switch port in two modes. The numbers are estimates, not measurements. Nothing here has run on a console.

## Verdict

- **Full mode: fits the planned peak, with little headroom.** The largest planned scene (Flying_3_Master) peaks at about 1.73 GB of textures today, and 0.98 GB once its lightmaps are converted, against a budget of about 3.2 GB. Today that leaves about 1.5 GB for meshes, GPU buffers, the IL2CPP heap and loader copies. None of those is measured yet.
- **Applet mode: not assessed.** No figure exists for it. The game stops with a message when the program has less than 3000 MiB (`game_console_report_nx.c`).
- **The unmeasured items decide the outcome.** Meshes, the IL2CPP heap, GPU allocations and the loader's copies of each library are all missing from the numbers.

## Inputs

| Input | Value | Source |
|---|---|---|
| Whole-game budget, full mode | about 3.2 GB | [GLES3 readiness](../hdrp-urp-visual-remediation/gles3-readiness.md), "Against the Switch budget" |
| Largest planned scene peak, natives only | 1.73 GB today, 0.98 GB with converted lightmaps (Flying_3_Master) | same, Android estimate |
| Same scene, baseline (no plan) | 3.24 GB | same |
| Piranha_3_Master, planned and baseline | 0.94 GB and 3.09 GB | same |
| Natives total, planned and baseline | 1.55 GB and 3.71 GB | same |
| Applet mode budget | not known | not measured |

The readiness figures are Android estimates. Switch samples ASTC on Tegra X1, so its texture sizes may differ.

## Accounting rules

- **Library images are counted once.** The loader keeps a heap copy of each library image, and that copy backs the mapping for the life of the process. Count each image's size once, from the heap copy. Do not add the file size as well.
- **GPU allocations share the pool.** Textures and buffers come out of the same memory as the rest. The natives figures do not include GPU buffers.
- **Scenes stream.** Scene totals are not summed across the game, so no whole-game total is claimed.
- **Thread stacks and blocks** are small but real. Each thread that runs library code also has a thread block (see [Game services](game-services.md#threads)).

## Measured in the emulator (2026-12-29)

The emulator gives the game 3274 MiB, as full mode does. The partial Android build has eight scenes and textures in ASTC 4x4.

| Moment | Heap in use |
|---|---|
| Main menu shown | 1.1 GiB |
| Loading `Gold_1_Master` | above 3.2 GiB, the load fails |

`scripts/switch/census_textures.py` reads what the packaged data asks for: `Gold_1_Master` alone held 891 MiB of textures and 348 MiB of meshes, without the assets it shares with other scenes. The texture plan of the [GLES3 readiness](../hdrp-urp-visual-remediation/gles3-readiness.md) is therefore required for the Switch.

With the texture plan applied (build `d8f1ee3130434df88f4b3d8e2ba4a6b2`), `Gold_1_Master` holds 243 MiB of textures and 348 MiB of meshes, loads, and the game uses 2,551 to 2,852 MiB of 3,274 in that level. Meshes leave little to gain: most already use half precision, and only 125 MiB of the project's 3,155 MiB keep a second copy for scripts.

## What is still unmeasured

1. Meshes and vertex or index buffers for each scene.
2. The IL2CPP managed heap during a level.
3. GPU allocations, including render targets and the sky and fog passes.
4. The loader's per-image heap copies, summed over `libunity.so`, `libil2cpp.so` and any other libraries packaged in `lib/`.
5. Applet-mode memory, for the whole process.

## How to measure on hardware

- At start-up and after each scene load, read the process's memory use with `svcGetInfo` (the Horizon memory-usage query). Log the value to the Switch log file, next to the GL log.
- Record each peak with its scene name. Compare it against the mode budget.
- Repeat in applet mode.

Until these readings exist, the verdict above is an estimate.

## Lightmaps in BC6H and BC7

The project stores lightmaps in BC6H and BC7. Phones do not read these formats, so Unity expands them there. The Switch GPU reads them, and `switch-mesa` offers `GL_EXT_texture_compression_bptc`, but Unity only looks for the desktop name. `game_gl_names.c` gives it that name.

Status: the driver offers the format (emulator log, 2026-12-29). Not verified yet: that Unity then keeps the lightmaps compressed. Until a level run shows it, the converter stays on the list for Switch too. Android phones need it in any case.

The converter now exists and the Android build uses it (`scripts/convert_android_lightmaps.py`). All 223 lightmap files together take 1,124 MiB in the original formats and 1,476 MiB converted. So if Switch keeps BC6H compressed, the original formats use less memory there, and a Switch data build should skip the converter.
