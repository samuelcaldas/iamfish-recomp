# Particle fallback: plan

Parent: [spec](spec.md).

## Design

| Part | Where | Role |
|---|---|---|
| Recipes | `scripts/vfx/runtime/Recipes*.cs` | One function per effect. Turns the component's values into layers |
| Layer | `scripts/vfx/runtime/EffectLayer.cs` | Plain data: rate, burst, life, size, shape, velocity, forces, ramp, texture, blend |
| Builder | `scripts/vfx/runtime/LayerBuilder.cs` | Layer to `ParticleSystem` |
| Component | `scripts/vfx/runtime/ParticleFallback.cs` | Sits beside each `VisualEffect`. Holds the effect name, overrides, textures, meshes and shader. Follows the source's enabled state |
| Shader | `scripts/urp_shaders/EffectParticle.shader` | Unlit particle. Reads colour from a ramp texture by particle age, as the original does, because particle colours are 8-bit and the ramps go up to 1000 |
| Installer | `scripts/install_particle_fallbacks.py` | Copies the scripts, adds the component to scenes and prefabs, points the game's calls at the fallback. Can run again without changes |

## Order

1. Checkpoint, idle dust, crumbs and bread sparkle (609 components).
2. Ambient: dust motes, exhaust, flies, leaves, falling dust, suspended dust, embers.
3. Triggered: dust impacts, sparks, splinters, car sparkles, wind debris.
4. Rain, sprinkler, space flames.

Each step: recipe, compile check, Linux capture, commit.
