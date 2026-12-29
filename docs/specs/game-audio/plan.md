# Plan: Game Audio

[Spec](spec.md) · [ADR 0008](../../adr/0008-game-audio-on-unity.md)

| Step | Output | Gate |
|---|---|---|
| 1. Census | `scripts/wwise/census_banks.py` | Counts in the spec |
| 2. Fetch tools | `scripts/wwise/fetch_tools.py`: wwiser and ww2ogg at pinned commits, in the runtime folder | Commit check |
| 3. Convert | `scripts/wwise/convert_banks.py`: Ogg files and `sounds.json` in `generated/wwise/` | Every event resolves; lengths match |
| 4. Player | `scripts/game_audio/*.cs`, installed into the project behind the stub | Tests with `dotnet`, no Unity |
| 5. Unity | Audio on, player installed on every build, banks replaced | Linux run with recorded sound |
| 6. Android | Payload and memory | Emulator run |
| 7. Switch | `org.fmod.FMODAudioDevice` and an `audout` thread | Emulator run |
