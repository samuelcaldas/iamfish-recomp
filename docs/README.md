# Documentation Index

- [Unity Linux storage](specs/unity-build-storage/spec.md), [operations](specs/unity-build-storage/plan.md) and [retention](specs/unity-build-storage/retention-policy.md).

- [Architecture](sot/architecture.md): Porting pipeline, repository layout, and target platforms.
- [Game Stack & Technical Inventory](sot/game-stack.md): Unity 2020.3.9f1, Mono, HDRP, managed DLLs, native x86_64 plugins, and `IAmFish_Data` layout.
- [Quality Gates](sot/quality-gates.md): Active and planned automated quality gates (static, Roslyn, Unity Editor, Linux Vulkan, URP/EGL, Android, Switch).
- [HDRP → URP Mapping & Porting Status](sot/hdrp-to-urp-mapping.md): Target mappings, the URP-only package policy, current automation limits, and structural guardrails.
- [HDRP-to-URP Visual Artifact Diagnosis & Remediation](specs/hdrp-urp-visual-remediation/spec.md), [Plan](specs/hdrp-urp-visual-remediation/plan.md), [588-blocker priorities](specs/hdrp-urp-visual-remediation/blocker-prioritization.md), [Scene Matrix](specs/hdrp-urp-visual-remediation/scene-matrix.md), and [Visual Evidence](specs/hdrp-urp-visual-remediation/visual-evidence.md): Evidence-backed diagnosis, prioritized correction order, all-scene inventory, and status for all 21 scenes.
- [Visual root causes](specs/hdrp-urp-visual-remediation/root-causes.md): Why the URP image is wrong, how many assets each cause reaches, and the evidence. Read before any visual fix.
- [GLES3 readiness for Android](specs/hdrp-urp-visual-remediation/gles3-readiness.md): OpenGL ES 3.0 blockers with counts, the sky and fog and over-limit shader designs, texture formats and memory per scene class.
- [Decompilation Scope & Blocker Inventory](sot/decompilation-blockers.md): Empirical Tier 1–3 managed decompilation counts, AssetRipper deferral rationale, and 9-category compilation/portability blockers.
- [Specifications Index](specs/README.md): Feature and porting specifications (`docs/specs/`).
- [Nintendo Switch Foundation](specs/switch-port/spec.md), [Plan](specs/switch-port/plan.md) and [Loader](specs/switch-port/loader.md): Read before any change under `switch/`.
- [Android layer for the Switch port](specs/switch-port/android-layer.md): Read before changing `switch/source/android/` or the Android symbol gate.
- [Button labels on Switch](specs/switch-port/button-labels.md): Read before changing the button names or pictures that the Switch edition shows.
- [Switch game services](specs/switch-port/game-services.md): Read before changing `switch/source/game/`, the Switch C# runtime, its installer or the data packager (window, EGL, pad, saves, audio status, packaging).
- [Game audio](specs/game-audio/spec.md), [Plan](specs/game-audio/plan.md): Read before changing sound, the Wwise stub or the bank converter.
- [Particle fallback for effects](specs/effects-fallback/spec.md), [Plan](specs/effects-fallback/plan.md): Read before changing checkpoints, dust, rain, sparks or any other particle effect.
- [Switch memory budget](specs/switch-port/memory-budget.md): Read before judging whether a scene fits full or applet mode on the Switch.
- [Android Runtime Readiness](specs/unity-extraction-android/android-runtime-readiness.md): Ranked Android IL2CPP blockers with evidence, the input and save answers, the Switch bridge needs, and open decisions. Read before any Android build or runtime change.
- [Active 588-blocker implementation plan](plans/enchanted-inventing-falcon-of-e8951f5d-be63-4962-a1de-527c682d1657.md): Current execution plan, evidence gates, and verification order.
- [ADR 0001: Spec-Driven Development](adr/0001-spec-driven-development.md): Adoption of Spec-Driven Development.
- [ADR 0002: Unity Project Reconstruction & Android-First Strategy](adr/0002-unity-project-reconstruction-strategy.md): Pivot from `x86_64 -> C` engine lifting to Unity reconstruction + Android ARM64 IL2CPP.
- [ADR 0007: Switch input route](adr/0007-switch-input-route.md): Accepted. Pad input reaches Unity through the Android input bridge, not Rewired's custom platform. Read before changing Switch input.
- [ADR 0003: Cross-Platform Bridge, URP/EGL Migration & Switch Integration](adr/0003-cross-platform-bridge-and-urp-egl-strategy.md): Shared Linux/Android/Switch codebase, `iamfish_switch_bridge`, URP/GLES3 EGL conversion, and Switch RAM/thread budgets.
- [ADR 0004: Reference Exposure](adr/0004-reference-exposure.md): One conversion factor from HDRP physical units to URP (accepted).
- [ADR 0005: GPU Effects with Particle Fallback](adr/0005-gpu-effects-with-particle-fallback.md): How the 22 VFX Graph effects are rebuilt for each target.
- [ADR 0008: Game audio on Unity](adr/0008-game-audio-on-unity.md): Why a C# player over Unity audio replaces Wwise.
- [ADR 0006: CPU Sky and Ambient](adr/0006-cpu-sky-and-ambient.md): One sky model that gives background, ambient light, reflections and fog color.
