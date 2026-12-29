# Particle fallback for the VFX Graph effects

- **Status**: approved (user decision of 2026-12-28 in [ADR 0005](../../adr/0005-gpu-effects-with-particle-fallback.md); the user gave full autonomy on the three editions on 2026-12-29)
- **Related**: [visual remediation spec](../hdrp-urp-visual-remediation/spec.md), requirement 6; [plan](plan.md)

## Why

All 22 VFX Graph effects are invisible on every edition. The export has no usable shaders for them, so `scripts/urp_effect_placeholders.py` makes them draw nothing. Checkpoints, bread, dust, rain, sparks and leaves are missing.

## What the original does

- `python3 scripts/vfx/census_effects.py` lists every effect, its values, and the values each of the 985 components overrides.
- `.venv/bin/python -I scripts/vfx/extract_programs.py` recovers the 82 original simulation programs. Speeds, shapes and forces that no designer exposed come from them, not from guesses.
- `vfx_fallingleaves_water` (27 components) is empty in the original game too. It has no fallback, on purpose.
- Nine `vfx_dustmotes` objects in Flying_2 have no effect assigned. They stay empty.

## Requirements

1. Every component whose effect draws something in the original gets a Particle System version with the same trigger, rate, lifetime, size, colour and overall motion, using the component's own overrides.
2. The `VisualEffect` components stay. Turning one on or off, or calling play, stop, an event or a named value on it, does the same to the fallback.
3. An effect uses its GPU version only when that version exists. None exists today, so all editions show the fallback, Linux included. Compute support alone never decides.
4. Unlit effect colour ignores the camera's exposure, as in the original.
5. The particle limit is rate times lifetime, never the original buffer size.
6. No shader variant or asset is looked up by name at runtime.

## Acceptance

- The installer fails when an effect used in a scene has no recipe and is not on the list of empty effects, or when a texture or mesh it needs is missing.
- C# recipes compile against the real Unity assemblies.
- A Linux smoke run logs live particles for the effects of the menu and Gold_1, with no exception.
- Captures show the checkpoint scale, its glow, the bread sparkle and the crumbs.

## Out of scope

- The GPU versions (second half of ADR 0005).
- Collision of crumbs, rain and sparks with the depth buffer. Particles fall through surfaces instead of bouncing.
- Exact vector-field and noise paths. Unity's noise module replaces them.
