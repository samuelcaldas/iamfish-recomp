# iamfish

Statically recompiled port of *I Am Fish* (PC x86_64 -> C).
Targets:
- Linux desktop test build (`-DIAMFISH_DESKTOP_TEST`) for decomp/recomp validation only.
- Android (`arm64-v8a`, `armeabi-v7a`).
- Nintendo Switch homebrew (`.nro` via `devkitA64` / `libnx`).

## Workflow
- **Spec-Driven Development**: All new features, lifting passes, and platform changes start with a written spec/ADR under `docs/adr/` or `docs/specs/` before implementation.

## Documentation
- [README](README.md): Read when onboarding, setting up `.venv`/Docker toolchains, or running quick-start commands.
- [docs/README.md](docs/README.md): Read when locating any architecture, game-stack, decompilation-blocker, spec, or ADR document (documentation chain root).

## Key Commands
- Inspect game binaries in `original/`: `python3 tools/inspect_game.py`
- Decompile core Tier 1 managed assemblies: `python3 tools/decompile_managed.py`
- Decompile all 27 Tier 1 + Tier 2 assemblies & scan Tier 3 `ImplMap` P/Invokes: `python3 scripts/decompile_all_managed.py [--strict]` (outputs to gitignored `generated/decompiled_cs/`, `generated/decompiled_cs_partial/`, `generated/logs/`, and `generated/decompilation-report.json`)
- Inventory compilation & portability blockers across decompiled C# and `IAmFish_Data/`: `python3 scripts/inventory_blockers.py` (reads `generated/decompilation-report.json` + `generated/decompiled_cs*` + `original/I Am Fish/IAmFish_Data/`, writes gitignored `generated/blocker-inventory.json`)
- All static checks: `python3 tools/check_all.py`
- Desktop validation build & run: `python3 tools/build_desktop.py`
- Android build: `python3 tools/build_android.py`
- Switch `.nro` build: `python3 tools/build_switch.py`

## Security & Repo Rules
- Never commit game binaries (`*.exe`, `*.dll`, `original/*`), keys, `.nro`, or `.apk`.
- Keep `docs/README.md` and `docs/sot/architecture.md` updated when architecture changes.
