# iamfish

Statically recompiled port of *I Am Fish* (PC x86_64 -> C).
Targets:
- Linux desktop test build (`-DIAMFISH_DESKTOP_TEST`) for decomp/recomp validation only.
- Android (`arm64-v8a`, `armeabi-v7a`).
- Nintendo Switch homebrew (`.nro` via `devkitA64` / `libnx`).

## Workflow
- **Spec-Driven Development**: All new features, lifting passes, and platform changes start with a written spec/ADR under `docs/adr/` or `docs/specs/` before implementation.

## Key Commands
- Inspect game binaries in `original/`: `python3 tools/inspect_game.py`
- All static checks: `python3 tools/check_all.py`
- Desktop validation build & run: `python3 tools/build_desktop.py`
- Android build: `python3 tools/build_android.py`
- Switch `.nro` build: `python3 tools/build_switch.py`

## Security & Repo Rules
- Never commit game binaries (`*.exe`, `*.dll`, `original/*`), keys, `.nro`, or `.apk`.
- Keep `docs/README.md` and `docs/sot/architecture.md` updated when architecture changes.
