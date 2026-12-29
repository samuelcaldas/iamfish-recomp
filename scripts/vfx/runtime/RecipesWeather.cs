using UnityEngine;

namespace IamFish.Effects
{
    /// <summary>Wind, rain, sprinklers and the rocket's flames.</summary>
    internal static partial class Recipes
    {
        // The original gust goes from still to full wind and back; this is its mean.
        private const float MeanGust = 0.5f;

        // Clear water: the original refracts the scene, which particles cannot do cheaply.
        private const float WaterOpacity = 0.4f;

        private static EffectLayer[] WindDebris(EffectValues values)
        {
            Vector3 wind = (Vector3)values.Vector("Wind", new Vector4(1f, 0f, 0f)) * MeanGust;
            Vector3 box = values.Vector("Volume_Size_vector", new Vector4(4f, 1f, 4f));
            float density = values.Number("Density", 1f);
            EffectLayer leaves = Leaves(values, wind);
            leaves.Rate = values.Number("Leaves", 1f) * (density + 4f);
            leaves.BoxSize = box;
            EffectLayer packs = Litter(values.Asset<Texture>("vfx_chips_2x2"), "Crisp packs", wind, box);
            packs.Rate = values.Number("Crisp_packs", 1f) * (density + 1f);
            packs.Life = new Span(3.2f, 7.2f);
            packs.Size = new Span(0.13f, 0.19f);
            packs.Frames = new Vector2Int(2, 2);
            EffectLayer papers = Litter(values.Asset<Texture>("vfx_newspaper_01"), "Newspapers", wind, box);
            papers.Rate = values.Number("Newspapers", 1f) * density;
            papers.Life = new Span(3.2f, 6.4f);
            papers.Size = 0.4f;
            return new[] { leaves, packs, papers };
        }

        private static EffectLayer Litter(Texture image, string name, Vector3 wind, Vector3 box) => new EffectLayer
        {
            Name = name, Limit = 512, Shape = SpawnShape.Box, BoxSize = box, Lit = true, FaceCamera = false, TurnAllAxes = true,
            VelocityLow = wind + new Vector3(-0.333f, -0.6f, -0.333f), VelocityHigh = wind + new Vector3(0.333f, 0f, 0.333f),
            NoiseStrength = 0.33f, Spin = new Span(-60f, 60f), Tint = Color.white, OtherTint = new Color(0.5189f, 0.5189f, 0.5189f),
            Colors = White(Ramps.Alpha(0f, 0f), Ramps.Alpha(0.1f, 1f), Ramps.Alpha(0.8f, 1f), Ramps.Alpha(1f, 0f)), Image = image
        };

        // Not carried over: drops ending on the depth image, and their splashes.
        private static EffectLayer[] Rain(EffectValues values)
        {
            EffectLayer drops = Water(values, values.Number("Chaos", 0.36f), 5f);
            drops.Shape = SpawnShape.Box;
            drops.Center = values.Vector("BoundingBox_center", Vector4.zero);
            drops.BoxSize = values.Vector("BoundingBox_size", Vector4.one);
            return new[] { drops };
        }

        private static EffectLayer[] Sprinkler(EffectValues values) =>
            new[] { Water(values, values.Number("Angle", 0.36f), 5.39f) };

        private static EffectLayer Water(EffectValues values, float spread, float life)
        {
            Vector4 small = values.Vector("DropLet size min", Vector4.zero);
            Vector4 large = values.Vector("Droplet size max", Vector4.zero);
            Color colour = values.Color("Colour", Color.clear);
            var width = new Span(small.x, large.x);
            return new EffectLayer
            {
                Name = "Drops", Rate = Mathf.Max(0f, values.Number("Density", 3000f)), Limit = 5000,
                Life = new Span(0.5f, 1.2f).Times(values.Number("LifeTime", life)),
                VelocityLow = new Vector3(-spread, 0f, -spread), VelocityHigh = new Vector3(spread, 0f, spread),
                Acceleration = Vector3.up * (1f - values.Number("Gravity", 1f)), Size = width, FollowVelocity = true,
                Stretch = new Vector2(1f, (small.y + large.y) / Mathf.Max(0.001f, small.x + large.x)),
                SizeOverLife = Ramps.Curve(0f, 0f, 0.496f, 0.9923f, 1f, 0f), Lit = true, AlphaFromRed = true, Turn = 0f,
                Tint = Water(colour, 0.5f), OtherTint = Water(colour, 1.2f), Image = values.Asset<Texture>("DropletPacked")
            };
        }

        private static Color Water(Color colour, float brightness) =>
            new Color(colour.r * brightness, colour.g * brightness, colour.b * brightness, WaterOpacity);

        private static EffectLayer[] SpaceFlames(EffectValues values)
        {
            float density = values.Number("Density", 64f);
            var life = new Span(0.32f, 0.64f);
            return new[]
            {
                Flame(values, "Front", density, life, new Vector3(0.5f, 0f, 0.5f), new Vector3(1f, 2f, 5f)),
                Flame(values, "Side", 0.25f * density, life, new Vector3(-0.5f, -2f, -1.5f), new Vector3(1f, 0.1f, 1f)),
                Flame(values, "Down", 0.5f * density, life, new Vector3(0f, -2f, -1.5f), new Vector3(2f, 0.1f, 1f)),
                Flame(values, "Down long", 0.5f * density, new Span(0.42f, 0.96f), new Vector3(-1f, -2f, -1.5f), new Vector3(2f, 0.1f, 1f))
            };
        }

        private static EffectLayer Flame(EffectValues values, string name, float rate, Span life, Vector3 centre, Vector3 box) => new EffectLayer
        {
            Name = name, Rate = rate, Life = life, Limit = 256, Shape = SpawnShape.Box, Center = centre, BoxSize = box,
            VelocityLow = new Vector3(-0.2f, values.Number("Speed-Min", 7f), -0.2f),
            VelocityHigh = new Vector3(0.2f, values.Number("Speed-Max", 15f), 0.2f),
            Size = values.Number("Size_Multipy", 5f), SizeOverLife = Ramps.Curve(0f, 0f, 0.5f, 1f, 1f, 0f), Turn = 0f,
            Colors = Ramps.Colors(
                new[] { Ramps.At(0.132f, 1021.2228f, 1024f, 574.7925f), Ramps.At(0.313f, 239.7675f, 137.7669f, 49.0132f), Ramps.At(1f, 6.4222f, 3.0262f, 1.345f) },
                Ramps.Alpha(0f, 0f), Ramps.Alpha(0.1f, 1f), Ramps.Alpha(0.8f, 1f), Ramps.Alpha(1f, 0f)),
            ColorScale = values.Number("Color_Intensity", 2f), Blend = LayerBlend.Additive, Frames = new Vector2Int(8, 8),
            FramesPerSecond = 64f, Image = values.Asset<Texture>("vfx_space-flames")
        };
    }
}
