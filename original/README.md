# `original/` — Original Game Files

Place your legally owned **I Am Fish** PC game files in this directory before starting inspection and static recompilation.

Expected contents (exact names may vary by version):
- `IAmFish.exe`
- `UnityPlayer.dll`
- `GameAssembly.dll` (or `MonoBleedingEdge/` if Mono build)
- `IAmFish_Data/`

> **Note**: Everything inside `original/` (except this `README.md`) is gitignored and will never be committed.

Once the files are in place, run:
```bash
python3 tools/inspect_game.py --write-port
```
