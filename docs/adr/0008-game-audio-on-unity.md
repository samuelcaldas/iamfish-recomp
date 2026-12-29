# ADR 0008: Game audio on Unity instead of Wwise

- Status: Accepted on 2026-12-29.
- Context: [Game audio spec](../specs/game-audio/spec.md)

## Context
The game needs Wwise for sound, and no library exists for our targets without a license. Three ways were compared.

| Way | For | Against |
|---|---|---|
| Player in C# over Unity audio | One code for three editions. Unity decodes, streams, mixes and places sound in space. | Unity audio must be turned on. Wwise effects are lost. |
| Own mixer in C with the names of the Wwise library | The game's Wwise code stays as it is. | Decoder, mixer and one output for each system to write and keep. |
| The Wwise SDK | Exact sound. | Licensed. Not available for a homebrew Switch build. |

The Switch decided it. Unity for Android opens OpenSL ES and, when that is absent, falls back to a small Java class, `org.fmod.FMODAudioDevice`. The class only asks for the format and copies finished sound (`fmodGetInfo`, `fmodProcess`). The Android layer of the Switch port imitates Java classes already, so Unity's mixer reaches `audout` with one class more.

## Decision
A C# player behind the existing stub of `AkSoundEnginePINVOKE`, fed by an offline conversion of the user's banks. Open tools do the format work: [wwiser](https://github.com/bnnm/wwiser) reads the banks and [ww2ogg](https://github.com/hcs64/ww2ogg) repacks the sound. Both are pinned to a commit and stay outside the repository.

## Consequences
- `m_DisableAudio` in the project settings becomes 0.
- Converted sound is game content: it stays under `generated/` and is never committed.
- Reverb and rooms are missing, so closed places sound drier than the original.
