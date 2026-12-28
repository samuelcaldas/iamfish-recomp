# I Am Fish — Port & Recompilation

Porting and recompilation project for **I Am Fish** (Unity `2020.3.9f1`, Mono backend), targeting **Android (`arm64-v8a`, IL2CPP)** first and **Nintendo Switch (`.nro`, `devkitA64` / `libnx`)**, with a Linux desktop harness (`-DIAMFISH_DESKTOP_TEST`) for runtime validation.

See [docs/README.md](docs/README.md) for the full documentation index, [Architecture](docs/sot/architecture.md), [Game Stack](docs/sot/game-stack.md), and [ADR 0002](docs/adr/0002-unity-project-reconstruction-strategy.md).

## Targets
- **Android (`arm64-v8a`, IL2CPP)**: Primary target built via Unity `2020.3.9f1` and validated in Docker (`docker/Dockerfile.android` with headless x86_64 emulator).
- **Nintendo Switch (`.nro`)**: Homebrew target via `devkitA64` / `libnx` (`docker/Dockerfile.switch`) and validated in Docker (`docker/Dockerfile.switch-emulator` with `Ryujinx.Headless.SDL2`).
- **PC Desktop (`-DIAMFISH_DESKTOP_TEST`)**: Linux desktop test build used strictly to validate runtime shims and lifting behavior.

## Quick Start
1. Place the original *I Am Fish* game files inside `original/I Am Fish/` (see [original/README.md](original/README.md)).
2. Create a Python virtual environment and install dependencies:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
3. Inspect the game binaries and generate `port.json`:
   ```bash
   python3 tools/inspect_game.py --write-port
   ```
4. Decompile managed C# assemblies (`generated/decompiled_cs/`):
   ```bash
   python3 tools/decompile_managed.py
   ```
5. For Linux player builds, first read the [storage and local editor workflow](docs/specs/unity-build-storage/plan.md). Unity image creation requires Docker storage off the root disk. Build Docker toolchains (`unity`, `extract`, `android`, `switch`, `switch-emulator`):
   ```bash
   python3 tools/docker_tools.py unity extract
   ```
6. Run static checks and the PC desktop validation build:
   ```bash
   python3 tools/check_all.py
   python3 tools/build_desktop.py
   ```
