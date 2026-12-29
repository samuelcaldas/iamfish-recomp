# Game Audio Without the Wwise Library

- **Status**: `approved`. On 2026-12-28 the user gave full freedom over the Linux, Android and Switch editions. Linux: music plays in the menu and in Gold_1 (2026-12-29, probe peaks 0.06 to 0.12, no exceptions; the fixed library was swapped into a finished player). Sound effects, Android and Switch: not verified yet.
- **Plan**: [plan.md](plan.md) · **Decision**: [ADR 0008](../../adr/0008-game-audio-on-unity.md)

## Problem
The game plays every sound through Wwise. Its library is licensed, and only the Windows version came with the game. All three editions run with an empty stub, so they are silent.

## Goal
The original sounds, played at the right moments, on Linux, Android and Switch, from the user's own game files and with no licensed library.

## Evidence
From `scripts/wwise/census_banks.py` and the decompiled game:
- 22 banks of version 135, with 713 different events and 883 different sounds (916 and 1,380 when the copies in several banks count). Every sound is Wwise Vorbis.
- 88% of the event actions stop, play or set a state: 734 play, 267 stop, 67 set state. The rest pause, resume, set volume or pitch.
- The game posts events by name, sets parameters (RTPC) and states, and loads banks. It never asks for a callback or a play position.

## Requirements
1. A converter turns the banks into Ogg Vorbis files and one description of events, containers, curves and buses. It repacks the sound without a second compression.
2. A player in C# answers the calls that the Wwise stub receives today, so no game code changes. It uses Unity audio sources.
3. Supported: play, stop, pause and resume with fades; random, sequence, switch and layer containers; states and switches; volume, pitch and loops inherited through mixers and buses; parameters that drive volume and pitch; distance attenuation; music playlists.
4. What is not supported is named in the converter report and logged once in the game, never an error: reverb and other effects, LFO, rooms, reflections, obstruction.
5. The music, effects and master volumes of the settings menu work.
6. The converted sound replaces the Windows banks in the Android and Switch packages.
7. On Switch, sound leaves through `audout`, fed by Unity's own mixer.

## Acceptance
- Each of the 713 events leads to decodable sound or to a valid other action, or is on the list of unsupported ones with a reason. Two are on it: `IceCube_Impacts` and `Roll_Glass_Default_OldPitched`, whose data the original game does not have either.
- The length of every converted file equals the length in the header of its source.
- In a run of the main menu and `Gold_1_Master`, the recorded output is not silent, and the log has no error of the player.

## Edge cases
Event name with spaces around it (the game has one) or unknown; object destroyed while it plays; the same event many times in one frame; bank not loaded; a stream cut short in the bank, whose whole version is a separate file; pause while a fade runs; more sounds than voices.

## Out of scope
Exact Wwise loudness compensation, effects, spatial audio with rooms, and sound authoring.
