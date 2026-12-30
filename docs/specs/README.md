# Specifications Index

- [Unity Linux storage](unity-build-storage/spec.md), [operations](unity-build-storage/plan.md) and [retention](unity-build-storage/retention-policy.md).
- [GLES3 readiness for Android](hdrp-urp-visual-remediation/gles3-readiness.md) (`draft`): OpenGL ES 3.0 shader and texture blockers, the sky and fog pass design, texture plan and memory per scene class.

| Spec | Plan | Status | Summary |
|---|---|---|---|
| [Unity Project Extraction & Android Build](unity-extraction-android/spec.md) | [Implementation Plan](unity-extraction-android/plan.md) | `draft` | Phase 1 (Unity `2020.3.9f1` AssetRipper `2.0.0` extraction, UPM/C# 8.0 remediation, Gate A Roslyn pre-gate passed; Gate B `BLOCKED_NO_LICENSE`); Phase 2 (Android `arm64-v8a` IL2CPP `.apk` + Emulator pending). |
| [HDRP-to-URP Visual Artifact Diagnosis & Remediation](hdrp-urp-visual-remediation/spec.md) | [Plan](hdrp-urp-visual-remediation/plan.md) · [Root causes](hdrp-urp-visual-remediation/root-causes.md) (amendment `approved`) · [588-blocker priorities](hdrp-urp-visual-remediation/blocker-prioritization.md) · [Scene Matrix](hdrp-urp-visual-remediation/scene-matrix.md) | `in progress` | Documents confirmed conversion gaps, the execution priority for current audit blockers, and visual correction coverage for all 21 scenes. |
| [Nintendo Switch Foundation](switch-port/spec.md) | [Plan](switch-port/plan.md) | `approved` | A `.nro` that loads the Android ARM64 libraries: ELF loader, Android layer and game services. |
| [Game Audio Without the Wwise Library](game-audio/spec.md) | [Plan](game-audio/plan.md) | `approved` | The original sounds on Linux, Android and Switch: banks converted offline, played in C# over Unity audio. |
| [Particle Fallback for Effects](effects-fallback/spec.md) | [Plan](effects-fallback/plan.md) | `approved` | Particle System versions of the 21 VFX Graph effects that draw something, from the original values and programs. |
| [Linux PC Build Mode](linux-pc-build-mode.md) | — | `implemented` | Defaults Linux Standalone PC builds to Development Build, with `--release` as an explicit opt-out. |
| [URP Graphics Settings and Texture Restoration](urp-graphics-settings-and-textures.md) | [588-blocker priorities](hdrp-urp-visual-remediation/blocker-prioritization.md) | `in progress` | Fixes Linux graphics-setting options and prioritizes visually confirmed URP environment/material defects with source-correct texture bindings. |
| [30 Frames per Second on Switch](switch-performance/spec.md) | — | `approved` | Goal, measuring rules and the decision about the graphics driver. |
| [Hiding What Walls Cover](occlusion/spec.md) | — | `approved` | Occlusion data for every level, so that objects behind walls are not drawn. |
| [Settings Screen on Android and Switch](settings-screen/spec.md) | [Plan](settings-screen/plan.md) | `approved` | Video, touch and tilt options that make sense on Android and Switch, without the ones of a computer. |
| [Touch, Tilt and Threads](touch-and-tilt/spec.md) | [Plan](touch-and-tilt/plan.md) | `approved` | Touch buttons and tilt steering beside the normal controllers, and drawing on a thread of its own, on Android and Switch. |
