using System;
using System.Collections.Generic;
using UnityEngine;

namespace IamFish.Effects
{
    /// <summary>
    /// One recipe per effect. The numbers come from the original assets (scripts/vfx/census_effects.py) and
    /// simulation programs (scripts/vfx/extract_programs.py); defaults are the originals' own.
    /// </summary>
    internal static partial class Recipes
    {
        private const float Centimetre = 0.01f;

        // Some originals turn by a fixed angle every frame. The PC game runs at 60 frames per second.
        private const float OriginalFrameRate = 60f;

        private static readonly Dictionary<string, Func<EffectValues, EffectLayer[]>> ByName =
            new Dictionary<string, Func<EffectValues, EffectLayer[]>>
            {
                ["VFX_checkpoint_Scale"] = CheckpointGlow,
                ["VFX_IdleDust"] = IdleDust,
                ["VFX_CollectBreadCrumb"] = Crumbs,
                ["vfx_BreadSparkle"] = BreadSparkle,
                ["vfx_dustmotes"] = DustMotes,
                ["vfx_car_exhaust"] = Exhaust,
                ["VFX_pond_flies"] = PondFlies,
                ["vfx_fallingleaves"] = FallingLeaves,
                ["vfx_fallingdust"] = FallingDust,
                ["vfx_dust_suspended"] = SuspendedDust,
                ["vfx_fireplace_embers"] = Fireplace,
                ["vfx_dustimpact_generic"] = DustImpact,
                ["vfx_dustimpact_radial"] = RadialImpact,
                ["vfx_sparks_setdressing"] = ElectricSparks,
                ["vfx_sparks_setdressing_no_collision"] = ElectricSparks,
                ["vfx_splintered_wood"] = SplinteredWood,
                ["vfx_clean_car_sparkles"] = CarSparkles,
                ["vfx_winddebris"] = WindDebris,
                ["VFX_Rain_collision"] = Rain,
                ["VFX_sprinkler_Body"] = Sprinkler,
                ["vfx-space-flames"] = SpaceFlames,
            };

        public static Func<EffectValues, EffectLayer[]> For(string effect)
        {
            if (ByName.TryGetValue(effect, out Func<EffectValues, EffectLayer[]> recipe))
            {
                return recipe;
            }
            throw new KeyNotFoundException($"No particle recipe for the effect {effect}");
        }

        /// <summary>A flash behind the scale. The game grows and fades it when the checkpoint is reached.</summary>
        private static EffectLayer[] CheckpointGlow(EffectValues values)
        {
            Color glow = values.Color("GlowColor", Color.clear);
            return new[]
            {
                new EffectLayer
                {
                    Name = "Glow", Burst = 1f, Life = 500f, Turn = 0f, Size = 0.1f, Blend = LayerBlend.Additive,
                    Scale = Vector3.one * values.Number("GlowSize", 0f),
                    Tint = new Color(glow.r, glow.g, glow.b) * values.Number("GlowColorScalar", 0f) + Color.black,
                    Image = values.Asset<Texture>("testGradientCircle")
                }
            };
        }

        private static EffectLayer[] IdleDust(EffectValues values)
        {
            float size = values.Number("Size", 1f);
            return new[]
            {
                new EffectLayer
                {
                    Name = "Dust", Rate = Mathf.Max(0f, values.Number("EmissionRate", 1f)), Life = new Span(1f, 3f),
                    Shape = SpawnShape.SphereVolume, Turn = 0f,
                    Radius = new Span(values.Number("Spawn Radius min", 1f), values.Number("Spawn radius max", 0.1f)),
                    NoiseStrength = values.Number("Speed", 0.3f) * FieldAverage, NoiseFrequency = 1f,
                    Pull = values.Number("AttractionStrength", 1f), Size = new Span(0.5f * size, 1.2f * size),
                    SizeOverLife = Ramps.Curve(0f, 0f, 0.197f, 1f, 0.793f, 1f, 1f, 0f),
                    Blend = LayerBlend.Additive, Image = values.Asset<Texture>("Texture")
                }
            };
        }

        // The vector field of the original pushes particles by a small part of its nominal speed on average.
        private const float FieldAverage = 0.05f;

        private static EffectLayer[] Crumbs(EffectValues values)
        {
            Color colour = values.Color("Colour", Color.white);
            return new[]
            {
                new EffectLayer
                {
                    Name = "Crumbs", Burst = Mathf.Max(0f, values.Number("Burst Amont", 5f)), Limit = 100,
                    Life = new Span(values.Number("Life Min", 1f), values.Number("Life Max", 2f)),
                    Shape = SpawnShape.SphereSurface, Radius = values.Number("Spawn shape radius", 1f) * Centimetre,
                    Center = new Vector3(0f, values.Number("Spawn Shape height offset", 1f) * Centimetre, 0f),
                    VelocityLow = new Vector3(-0.333f, 0.2f, -0.333f), VelocityHigh = new Vector3(0.333f, 1f, 0.333f),
                    Acceleration = new Vector3(0f, values.Number("Gravity", -2f), 0f),
                    Size = new Span(values.Number("Size Min", 0.01f), values.Number("Size Max", 0f)).Times(0.1f),
                    SizeOverLife = Ramps.Curve(0f, 1f, 0.959f, 1f, 1f, 0f),
                    Spin = values.Number("Rotation per frame", 2f) * OriginalFrameRate, Lit = true, Blend = LayerBlend.Alpha,
                    Tint = new Color(colour.r, colour.g, colour.b, 1f), Image = values.Asset<Texture>("Diffuse")
                }
            };
        }

        private static EffectLayer[] BreadSparkle(EffectValues values)
        {
            float size = values.Number("Sparks_Size_Mult", 1f);
            float life = values.Number("Sparks_Life_Mult", 0.75f);
            return new[]
            {
                new EffectLayer
                {
                    Name = "Sparks", Rate = values.Number("Sparks_Number", 48f),
                    Life = new Span(0.24f, 0.64f).Times(life), Size = new Span(0.11f, 0.15f).Times(size),
                    Shape = SpawnShape.SphereSurface, Radius = values.Number("Spawn shape radius", 1f) * Centimetre,
                    Center = new Vector3(0f, values.Number("Spawn shape height offset", 0f) * Centimetre, 0f),
                    Colors = SparkColours(), Blend = LayerBlend.Additive, Image = values.Asset<Texture>("vfx_car_sparks")
                }
            };
        }

        private static Gradient SparkColours() => Ramps.Colors(
            new[]
            {
                Ramps.At(0.062f, 95.8745f, 75.7961f, 40.6588f), Ramps.At(0.106f, 23.9686f, 19.0745f, 10.2902f),
                Ramps.At(0.6f, 2.9961f, 2.5569f, 2.3686f), Ramps.At(1f, 1.1137f, 1.1137f, 1.1137f)
            },
            Ramps.Alpha(0f, 0f), Ramps.Alpha(0.068f, 1f), Ramps.Alpha(0.768f, 0.6902f), Ramps.Alpha(0.988f, 0f));
    }
}
