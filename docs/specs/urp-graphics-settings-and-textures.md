# URP Graphics Settings and Texture Restoration

## Purpose

Remove the Linux video-settings exceptions and restore the highest-impact visual materials and environment behavior in the URP player.

## Implementation status — 2026-12-14

The graphics-option crash is fixed: `GameSettingsOptions` handles null/empty lists, clamps selection, skips unsupported rows, and protects button/label access. The current player smoke reports `GRAPHICS_OPTIONS supportedDropdowns=6 navigation=OK` and `FallbackGraphicsSettings=OK`; the keyboard UI-flow logs have zero `IndexOutOfRangeException`.

The latest Development Build succeeded with zero build errors. Gate 0 passes 61 tests, the all-scene Vulkan smoke passes 21/21, and the keyboard UI flow reaches Gold 1 with zero crash/NRE/DLL errors. Migration `--check` reports zero changed files and seven ambiguous camera identities. The optimized strict audit completed against this player in 4m51s and reports 588 open records. The Main Menu camera-color fix restores visible fish color, while Puffer 1 remains unapproved and Gold 1 remains nearly white even with the environment pass disabled. See the [dated evidence](hdrp-urp-visual-remediation/visual-evidence.md) and [588-record priority queue](hdrp-urp-visual-remediation/blocker-prioritization.md).

The priority material-binding map now covers all **58 P3.1 priority-scene materials** and **165 P3.2 shared materials**. It records 1,896 migrated texture slots and 1,817 original source slots with ShaderLab labels, candidate URP properties, shader paths, resolved files, and renderer objects where directly serialized. Across the source slots, labels yield 77 `_BaseMap` candidates, 96 `_BumpMap` candidates, ten HDRP mask-map candidates for `_MetallicGlossMap` plus `_OcclusionMap`, and eight TMP atlas bindings. AssetRipper exported placeholder shader bodies, so these labels do not prove texture sampling or preserve graph blending, UV animation, or channel behavior. The other 1,626 source slots require a family-specific shader or remain unresolved; all 223 records remain open pending runtime verification: [priority material binding map](hdrp-urp-visual-remediation/priority-material-binding-map.csv).

## Scope

- Linux `StandaloneLinux64` and the shared URP migration/preparation pipeline.
- Android and Nintendo Switch graphics settings are unchanged.

## Requirements

1. Linux graphics settings expose working choices for options backed by Unity/URP APIs. Options without an implemented URP equivalent are hidden or disabled.
2. `GameSettingsOptions` safely handles null, empty, singleton, and normal option lists; navigation never indexes outside the list.
3. Main Menu and Puffer 1 are the first visual targets: preserve source-derived camera, Volume, sky/fog, lighting, and material semantics.
4. Material texture bindings are changed only when the source texture and target shader property are established. Prioritize P3.1 menu/Puffer consumers, then P3.2 shared consumers.
5. The two Gold 1 fish-dissolve materials retain their original texture inputs and implement the `_disolveValue` behavior expected by the runtime scripts.
6. Every fixed audit record has a valid visual or structural resolution record; unsupported/uncertain records remain open.

## Acceptance

- No `IndexOutOfRangeException` while navigating the Linux video settings; supported settings apply and persist.
- Development player captures show restored material/texture behavior in Main Menu, Puffer 1, and Gold 1.
- Gate 0, Linux build/UI smoke, URP strict audit, and migration repeatability pass; all 21 scenes are captured for review.
