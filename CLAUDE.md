# iamfish

Unity `2020.3.9f1` project reconstruction and cross-platform port of *I Am Fish* (PC Mono/HDRP -> Android `arm64-v8a` IL2CPP first, then Nintendo Switch `.nro` via `devkitA64`/`libnx`), with a Linux desktop C11 test harness (`-DIAMFISH_DESKTOP_TEST`) for runtime shim validation. See [ADR 0002](docs/adr/0002-unity-project-reconstruction-strategy.md) and [Architecture](docs/sot/architecture.md).

## Workflow
- **Spec-Driven Development**: All new features, remediation passes, and platform changes start with a written spec/plan/ADR under `docs/adr/` or `docs/specs/` before implementation.

## Documentation
- [README](README.md): Read when onboarding, setting up `.venv`/Docker toolchains, or running quick-start commands.
- [docs/README.md](docs/README.md): Read when locating any architecture, game-stack, decompilation-blocker, spec, plan, or ADR document (documentation chain root).

## Key Commands
- Inspect game binaries in `original/`: `python3 tools/inspect_game.py`
- Decompile core Tier 1 managed assemblies: `python3 tools/decompile_managed.py`
- Decompile all 27 Tier 1 + Tier 2 assemblies & scan Tier 3 `ImplMap` P/Invokes: `python3 scripts/decompile_all_managed.py [--strict]` (outputs to gitignored `generated/decompiled_cs/`, `generated/decompiled_cs_partial/`, `generated/logs/`, and `generated/decompilation-report.json`)
- Inventory compilation & portability blockers: `python3 scripts/inventory_blockers.py` (writes gitignored `generated/blocker-inventory.json`)
- Extract full Unity `2020.3.9f1` project via `AssetRipper 2.0.0` (`docker-dev`): `python3 scripts/extract_unity_project.py` (outputs to gitignored `generated/unity_project/` -> `/mnt/svn/iamfish_unity_project`, `generated/logs/extract_unity_project.log`, `generated/extraction-report.json`)
- Prepare extracted project for C# 8.0 / Unity `2020.3.9f1` (UPM remap, `.asmdef`, Scene/Transition probes): `python3 scripts/prepare_unity_project.py` (updates `generated/unity_project/`, writes gitignored `generated/upm-guid-map.json`, `generated/prepare-report.json`, `generated/logs/prepare_unity_project.log`; runtime captures and context manifests go under `.playwright-mcp/`). The GPU transition diagnostic is opt-in with `-iamfish-transition-probe`; the default Linux smoke path skips it so shader/readback diagnostics cannot block scene coverage. `scripts/build_unity_linux.py` focuses and periodically refocuses its Vulkan player during smoke so boot and capture coroutines continue under X11.
- Verify Unity `2020.3.9f1` C# compilation (Gate A offline Roslyn + Gate B headless Unity Editor): `python3 scripts/verify_unity_compile.py [--gate-a-only | --license-file PATH]` (writes gitignored `generated/unity-compile-report.json`, `generated/logs/unity_roslyn_check.log`, `generated/logs/unity_editor_compile.log`, and `generated/logs/Unity_v2020.3.9f1.alf` when unlicensed)
- Convert baked GI from HDRP nits, after `scripts/migrate_hdrp_to_urp.py`: `.venv/bin/python scripts/urp_baked_lighting.py [--check]` (writes the project and `generated/baked-lighting-report.json`)
- Diagnose visual defects by root cause ([findings](docs/specs/hdrp-urp-visual-remediation/root-causes.md)): `python3 scripts/urp_diagnostics/{census_conversion_loss,census_compiled_out_scripts}.py` (write `generated/*.json`); `extract_original_shaders.py` (recovers original shader programs, needs UnityPy) and `exposure_experiment.py` (patched player, needs UnityPy and numpy)
- All static checks: `python3 tools/check_all.py`
- Desktop validation build & run: `python3 tools/build_desktop.py`
- Android build: `python3 tools/build_android.py`
- Switch `.nro` build: `python3 tools/build_switch.py`

## Quality Gates
All changes must pass the automated gates documented in [Quality Gates](docs/sot/quality-gates.md) before advancing targets (**Linux → Android → Nintendo Switch**). Every new subsystem, migration pass, or bug fix must add or enrich an automated Quality Gate (static audit, compile check, or runtime/UI test) to prevent regressions:
- **Gate 0 (Static & Repo Hygiene)**: `python3 tools/check_all.py`
- **Gate A / B (Unity C# 8.0 & Editor)**: `python3 scripts/verify_unity_compile.py [--gate-a-only | --license-file PATH]` (`0` errors)
- **Gate URP/EGL (HDRP → URP De-Para)**: `python3 scripts/audit_urp_migration.py --strict` (enforces [HDRP → URP Mapping](docs/sot/hdrp-to-urp-mapping.md))
- **Gate Linux (Build & UI/Vulkan Smoke)**: `python3 scripts/build_unity_linux.py` and `python3 scripts/test_linux_ui_flow.py` (`0` crashes, `0` `NullReferenceException`, `0` `DllNotFoundException`)

## Security & Repo Rules
- Never commit game binaries (`*.exe`, `*.dll`, `original/*`), extracted Unity assets/scripts (`generated/unity_project/*`), Unity `.ulf` licenses, `.env`, keys, `.nro`, or `.apk`.
- Keep `AGENTS.md` and `GEMINI.md` as symlinks to `CLAUDE.md`, and keep `docs/README.md` and `docs/sot/architecture.md` updated when architecture changes.
