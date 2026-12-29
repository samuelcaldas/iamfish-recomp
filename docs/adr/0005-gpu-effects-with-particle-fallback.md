# ADR 0005: GPU Effects with a Particle System Fallback

- **Status**: Accepted (decided by the user on 2026-12-28)
- **Date**: 2026-12-28
- **Related**: [particle fallback spec](../specs/effects-fallback/spec.md); [visual remediation plan](../specs/hdrp-urp-visual-remediation/plan.md), phase P5; [root causes](../specs/hdrp-urp-visual-remediation/root-causes.md), R7

## Context
The game uses 22 distinct VFX Graph effects in 985 components. The export holds only compiled effect assets and placeholder shaders, so the editable graphs must be rebuilt either way. VFX Graph runs on compute shaders. Linux supports them; the GLES3 path for Switch has not been tested, and Android support varies by device.

## Decision
1. Rebuild each effect as a URP VFX Graph and use it where the GPU supports it.
2. Give each effect a Particle System fallback with the same trigger, duration and overall look.
3. Use the GPU version only where it exists and the device can run it; use the fallback everywhere else. Only one version of an effect runs at a time. (Amended 2026-12-29: the first text chose by compute capability alone, which would leave Linux with invisible effects until the GPU versions exist.)
4. Game code talks to one small interface: play, stop, event and named float. Seven game scripts reference `VisualEffect`, and the calls in `Checkpoint`, `PlayVisualEffect`, `EmitOnRigidbodyMove` and `GameEffectEnableAutoDisable` move to it.
5. Deliver effect by effect, fallback first, so every target always has a working version.

## Alternatives
- **Particle System only**: less work, lower fidelity on capable GPUs.
- **VFX Graph only**: no effects where compute is unavailable.

## Consequences
- Each effect is authored and reviewed twice.
- The Linux gate must capture both modes; otherwise the fallback is never exercised before Switch.
- The two versions will not match exactly in rain collision, sprinkler and rocket flames.
