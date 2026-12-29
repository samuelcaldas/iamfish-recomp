# Particle fallback: plan

Parent: [spec](spec.md).

## Design

| Part | Where | Role |
|---|---|---|
| Recipes | `scripts/vfx/runtime/Recipes*.cs` | One function per effect. Turns the component's values into layers |
| Layer | `scripts/vfx/runtime/EffectLayer.cs` | Plain data: rate, burst, life, size, shape, velocity, forces, ramp, texture, blend |
| Builder | `scripts/vfx/runtime/LayerBuilder.cs` | Layer to `ParticleSystem` |
| Component | `scripts/vfx/runtime/ParticleFallback.cs` | Sits beside each `VisualEffect`. Holds the effect name, overrides, textures, meshes and shader. Follows the source's enabled state |
| Shader | `scripts/vfx/shaders/EffectParticle.shader` | Unlit particle. Reads colour from a ramp texture by particle age, as the original does, because particle colours are 8-bit and the ramps go up to 1000 |
| Probe | `scripts/vfx/runtime/EffectProbe.cs` | With `-iamfish-effect-probe`, logs the live particles of each effect every 5 s |
| Installer | `scripts/install_particle_fallbacks.py` | Copies the scripts, adds the component to scenes and prefabs, points the game's calls at the fallback. Can run again without changes |

## Known differences from the original

- Falling dust: pebbles do not stop on their plane, and the colour ramp that four components set themselves is not carried over.
- Sparks: bursts come at the mean of the original's random interval. The colour ramp a component may set itself is not carried over.
- Rain: no splashes. Rain and sprinkler drops do not refract the scene.
- Car sparkles (one object): particles fill a car-sized box, not the car's surface.
- Wind debris (one object): constant mean wind, not gusts. Newspapers are flat.
- Noise strengths (exhaust, flies, leaves, embers) are estimates, to be judged on captures.

## State

All 21 recipes are written and compile. The builds of Linux and Android install them. No player has been run with them yet, so the look is not verified.
