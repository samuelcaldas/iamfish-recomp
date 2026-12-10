# Documentation Index

- [Architecture](sot/architecture.md): Porting pipeline, repository layout, and target platforms.
- [Game Stack & Technical Inventory](sot/game-stack.md): Unity 2020.3.9f1, Mono, HDRP, managed DLLs, native x86_64 plugins, and `IAmFish_Data` layout.
- [Quality Gates](sot/quality-gates.md): Active and planned automated quality gates (static, Roslyn, Unity Editor, Linux Vulkan, URP/EGL, Android, Switch).
- [HDRP → URP De-Para Mapping](sot/hdrp-to-urp-mapping.md): Exhaustive 1:1 HDRP-to-URP shader, material, lighting, component, and C# mapping table.
- [Decompilation Scope & Blocker Inventory](sot/decompilation-blockers.md): Empirical Tier 1–3 managed decompilation counts, AssetRipper deferral rationale, and 9-category compilation/portability blockers.
- [Specifications Index](specs/README.md): Feature and porting specifications (`docs/specs/`).
- [ADR 0001: Spec-Driven Development](adr/0001-spec-driven-development.md): Adoption of Spec-Driven Development.
- [ADR 0002: Unity Project Reconstruction & Android-First Strategy](adr/0002-unity-project-reconstruction-strategy.md): Pivot from `x86_64 -> C` engine lifting to Unity reconstruction + Android ARM64 IL2CPP.
- [ADR 0003: Cross-Platform Bridge, URP/EGL Migration & Switch Integration](adr/0003-cross-platform-bridge-and-urp-egl-strategy.md): Shared Linux/Android/Switch codebase, `iamfish_switch_bridge`, URP/GLES3 EGL conversion, and Switch RAM/thread budgets.
