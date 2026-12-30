# Hiding What Walls Cover

Status: approved (part of "otimizações específicas pra switch", asked by the user on 2026-12-29). Related: [Switch port](../switch-port/spec.md).

The original levels have no occlusion data, so inside the pet shop the game also draws the street outside. Each drawn object costs the processor of a phone or of a Switch more than it costs the graphics chip.

## What must be true
1. Each level has occlusion data that Unity uses in every camera, on all editions.
2. Nothing visible disappears: only objects that never move and are not see-through may hide others.
3. The data comes from a script that can run again; the original files and the hand-written code of the levels do not change.
4. A build without the data still works, and a level whose data does not match its scene is reported.

## How
`python3 scripts/bake_occlusion.py --scenes 6` opens the levels in the editor with `scripts/occlusion/IamFishOcclusionBake.cs`, marks the objects in memory, lets Unity compute the data and does not save the scene. The script then writes only the link to the data into the scene file. An object hides others when all of this is true: every material is solid, it was part of the baked light of the original game or has no moving part above it, and it is 1 to 150 units wide. Only the region that holds most objects of a level is computed. A camera outside of it sees everything drawn, as without the data.

## Checks
`tests/test_bake_occlusion.py` (the link in the scene file). For each level, compare pictures and `-iamfish-speed-probe` numbers from the same place before and after.

## Measured
Gold_1, first view in the glass bowl (camera at the same place), Switch emulator, 2026-12-30: 2175 to about 1850 draws. The picture is the same there. The frame time also fell (330 to 282 ms), but another emulator was running during the first measurement, so the gain in time is not proven. The other levels are computed, but not looked at or measured yet.
