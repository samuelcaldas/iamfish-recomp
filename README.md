# I Am Fish — Static Recompilation

Statically recompiled port of **I Am Fish** (PC x86_64 -> C), inspired by `pc_decomp_ts2`.

## Targets
- **PC Desktop (`-DIAMFISH_DESKTOP_TEST`)**: Linux desktop test build used strictly to validate decompilation, lifting, and static recompilation behavior.
- **Android**: ARM64 (`arm64-v8a`) and ARMv7 (`armeabi-v7a`) via Android NDK / CMake.
- **Nintendo Switch**: Homebrew `.nro` via `devkitA64` / `libnx`.

## Quick Start
1. Place the original *I Am Fish* game files inside `original/` (see `original/README.md`).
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
4. Run static checks and the PC desktop validation build:
   ```bash
   python3 tools/check_all.py
   python3 tools/build_desktop.py
   ```
