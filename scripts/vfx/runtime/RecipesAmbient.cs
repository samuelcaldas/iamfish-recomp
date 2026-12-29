using UnityEngine;

namespace IamFish.Effects
{
    /// <summary>Effects that run all the time in the scenery.</summary>
    internal static partial class Recipes
    {
        private const float VariableRateMean = 1.25f;
        private const float StartedBefore = 5f;
        private static readonly Vector3 AlongUp = new Vector3(-90f, 0f, 0f);

        private static EffectLayer[] DustMotes(EffectValues values)
        {
            Color colour = values.Color("Color", new Color(1.20693f, 1.1146f, 0.79143f));
            Vector4 speed = values.Vector("Min/Max Speed", new Vector4(0.01f, 0.3f));
            float brightest = Mathf.Max(1f, colour.maxColorComponent);
            return new[]
            {
                new EffectLayer
                {
                    Name = "Motes", Rate = values.Number("Emission Rate", 150f) * VariableRateMean, Limit = 5000,
                    Burst = values.Number("Burst Emission", 0f), Prewarm = StartedBefore, Life = new Span(8f, 12f),
                    Shape = SpawnShape.Box, Center = values.Vector("Shape_center", Vector4.zero),
                    BoxSize = values.Vector("Shape_size", new Vector4(4f, 2f, 4f)),
                    VelocityLow = Vector3.one * (-0.5f * speed.y), VelocityHigh = Vector3.one * (0.5f * speed.y),
                    Acceleration = new Vector3(0f, values.Number("Gravity", 0f), 0f),
                    Size = 0.03f * values.Number("Particulate Scale", 1f),
                    SizeOverLife = Ramps.Curve(0.002f, 0.0276f, 0.301f, 0.3f, 0.732f, 0.3f, 0.999f, 0.0233f),
                    Colors = White(Ramps.Alpha(0f, 0f), Ramps.Alpha(0.45f, 1f), Ramps.Alpha(1f, 0f)),
                    ColorScale = brightest, Frames = new Vector2Int(2, 2),
                    Tint = new Color(colour.r / brightest, colour.g / brightest, colour.b / brightest, colour.a),
                    Image = values.Asset<Texture>("vfx_particle_dustmotes")
                }
            };
        }

        private static EffectLayer[] Exhaust(EffectValues values) => new[]
        {
            new EffectLayer
            {
                Name = "Fumes", Rate = 32f, Limit = 32, Life = new Span(0.56f, 1.24f), WorldSpace = true,
                NoiseStrength = 0.5f, NoiseFrequency = 1f, Size = values.Number("Size_Multiply", 1.5f),
                SizeOverLife = Ramps.Curve(0.004f, 0.07f, 0.227f, 0.68f, 1f, 1.2539f),
                Colors = Ramps.Colors(
                    new[] { Ramps.At(0f, 0.0755f, 0.0755f, 0.0755f), Ramps.At(1f, 0.0472f, 0.0472f, 0.0472f) },
                    Ramps.Alpha(0f, 0f), Ramps.Alpha(0.21f, 0.6863f), Ramps.Alpha(0.795f, 0.4902f), Ramps.Alpha(1f, 0f)),
                Tint = new Color(1f, 1f, 1f, values.Number("Alpha_Multiply", 0.75f)),
                Frames = new Vector2Int(5, 5), FramesPerSecond = 13f, Image = values.Asset<Texture>("vfx_car_fumes_5x5")
            }
        };

        private static EffectLayer[] PondFlies(EffectValues values) => new[]
        {
            new EffectLayer
            {
                Name = "Flies", Rate = Mathf.Max(0f, values.Number("Amount", 1f)), Limit = 2000, Life = new Span(10f, 20f),
                Shape = SpawnShape.Circle, Radius = new Span(0f, values.Number("Spawn Radius", 1f)), ShapeRotation = AlongUp,
                Center = (Vector3)values.Vector("Bounds_center", Vector4.zero) + Vector3.up * 0.5f * values.Number("Spawn Height", 1f),
                NoiseStrength = values.Number("Noise strength", 0.3f) * 0.25f, NoiseFrequency = 1f,
                Pull = 0.2f * values.Number("Attraction strength", 1f), Turn = 0f,
                Size = new Span(0.8f, 1.2f).Times(values.Number("Size", 1f)),
                SizeOverLife = Ramps.Curve(0f, 0f, 0.04f, 1f, 0.95f, 1f, 1f, 0f), Image = values.Asset<Texture>("Texture")
            }
        };

        private static EffectLayer[] FallingLeaves(EffectValues values)
        {
            EffectLayer leaves = Leaves(values, values.Vector("Wind", new Vector4(1f, 0f, 0f)));
            leaves.Rate = Mathf.Max(0f, values.Number("Density", 12f));
            leaves.BoxSize = values.Vector("Volume_Size_vector", new Vector4(10f, 5f, 20f));
            leaves.Size = new Span(0.15f, 0.2f);
            return new[] { leaves };
        }

        private static EffectLayer Leaves(EffectValues values, Vector3 wind) => new EffectLayer
        {
            Name = "Leaves", Limit = 512, Life = new Span(3.2f, 7.2f), Shape = SpawnShape.Box,
            VelocityLow = wind + new Vector3(-0.333f, -1.25f, -0.333f), VelocityHigh = wind + new Vector3(0.333f, -0.2f, 0.333f),
            NoiseStrength = 0.33f * values.Number("Turbulence", 1f), FaceCamera = false, TurnAllAxes = true,
            Spin = new Span(-90f, 90f), Size = new Span(0.12f, 0.14f), Lit = true, Frames = new Vector2Int(2, 2),
            Colors = White(Ramps.Alpha(0f, 0f), Ramps.Alpha(0.1f, 1f), Ramps.Alpha(0.9f, 1f), Ramps.Alpha(1f, 0f)),
            Tint = new Color(0.0613f, 0.1226f, 0f), OtherTint = new Color(0.4472f, 0.4906f, 0f),
            Image = values.Asset<Texture>("vfx_fallingleaves_basecolor")
        };

        // Not carried over: pebbles stopping on their plane, and the colour ramp four components set themselves.
        private static EffectLayer[] FallingDust(EffectValues values)
        {
            Vector4 life = values.Vector("Min/Max Lifetime", new Vector4(3f, 5f));
            Vector4 speed = values.Vector("Min/Max Speed", new Vector4(0.01f, 0.3f));
            float cloud = values.Number("Dust Cloud Size", 1f);
            float rate = values.Number("Spawn Rate", 1f) * VariableRateMean;
            float burst = values.Number("Burst Event Amount", 15f);
            float alive = rate * 0.5f * (life.x + life.y);
            float pebbles = values.Number("Pebble Spawn Rate", 1f);
            Vector3 centre = values.Vector("Spawn Shape_center", new Vector4(0.28921f, 0.13157f, 0.01595f));
            Vector3 box = values.Vector("Spawn Shape_size", new Vector4(7.6493f, 0.32672f, 2.99737f));
            var image = values.Asset<Texture>("vfx_fallingdust_shape");
            return new[]
            {
                new EffectLayer
                {
                    Name = "Dust", Rate = rate, Burst = burst, Delay = 0.12f, Prewarm = rate > 0f ? StartedBefore : 0f,
                    Limit = 1000, Life = new Span(life.x, life.y), Shape = SpawnShape.Box, Center = centre, BoxSize = box,
                    VelocityLow = Vector3.down * speed.y, VelocityHigh = Vector3.down * speed.x, Turn = 0f,
                    Size = new Span(0.8f * cloud, cloud), SizeOverLife = Ramps.Curve(0f, 0.8f, 0.23f, 0.9f, 1f, 1.5f),
                    Colors = DustColours(Ramps.Alpha(0f, 0f), Ramps.Alpha(0.1f, 0.6f), Ramps.Alpha(0.5f, 0.4f), Ramps.Alpha(1f, 0f)),
                    AlphaFromRed = true, Image = image
                },
                new EffectLayer
                {
                    Name = "Pebbles", Rate = alive * pebbles, Burst = burst * pebbles, Limit = 100,
                    Life = new Span(0.333f, 1f).Times(values.Number("Pebble Lifetime", 3f)),
                    Shape = SpawnShape.Box, Center = centre, BoxSize = box,
                    VelocityLow = new Vector3(-0.1f, 0.5f, -0.1f), VelocityHigh = new Vector3(0.1f, 0.5f, 0.1f),
                    Acceleration = Vector3.down * 8f, Drag = 2f, Size = new Span(0.1f, 0.2f).Times(values.Number("Pebble Size", 1f)),
                    SizeOverLife = Ramps.Curve(0f, 0.3666f, 0.179f, 1f, 0.591f, 1f, 1f, 0.1262f),
                    Colors = DustColours(Ramps.Alpha(0f, 1f), Ramps.Alpha(0.321f, 1f), Ramps.Alpha(1f, 0.4314f)),
                    AlphaFromRed = true, Image = image
                }
            };
        }

        private static Gradient DustColours(params GradientAlphaKey[] alphas) => Ramps.Colors(
            new[] { Ramps.At(0f, 0.2702f, 0.2196f, 0.1698f), Ramps.At(0.332f, 0.6732f, 0.4891f, 0.3163f), Ramps.At(0.803f, 0.079f, 0.0589f, 0.0403f) },
            alphas);

        private static EffectLayer[] SuspendedDust(EffectValues values)
        {
            float size = values.Number("Size_Multiply", 1.5f);
            EffectLayer cloud = DustCloud(values, "Dust", size);
            cloud.Rate = 100f;
            cloud.Limit = 15;
            cloud.Life = new Span(values.Number("LifetimeMin", 60f), values.Number("LifetimeMax", 70f)).Times(values.Number("Lifetime_Multiply", 1.5f));
            cloud.Shape = SpawnShape.Box;
            cloud.Center = values.Vector("SpawnAABB_center", Vector4.zero);
            cloud.BoxSize = values.Vector("SpawnAABB_size", Vector4.one);
            cloud.VelocityLow = new Vector3(-1f, 0.25f, -1f) * size;
            cloud.VelocityHigh = Vector3.one * size;
            cloud.FramesPerSecond = values.Number("FlipbookAnimFPS", 25f);
            return new[] { cloud };
        }

        private static EffectLayer[] Fireplace(EffectValues values)
        {
            float radius = values.Number("Radius", 0.25f);
            float density = values.Number("Embers_Density", 4f);
            float size = values.Number("Embers_Size_Mult", 1f);
            return new[]
            {
                Embers(values, "Embers", density, radius, new Span(7.2f, 12f), new Span(0.2f, 0.5f).Times(size)),
                Embers(values, "Embers fast", density, radius / 2.5f, new Span(1.8f, 3.6f), new Span(0.2f, 0.4f).Times(size)),
                new EffectLayer
                {
                    Name = "Smoke", Rate = 48f, Limit = 48, Life = new Span(1.64f, 4.2f), Shape = SpawnShape.SphereSurface, Radius = radius,
                    VelocityLow = Vector3.up * 0.05f, VelocityHigh = Vector3.up * 0.1f, Size = new Span(0.2f, 0.35f), Lit = true,
                    Colors = Ramps.Colors(new[] { Ramps.At(0.009f, 0.9623f, 0.0702f, 0f), Ramps.At(1f, 0.0849f, 0f, 0f) },
                        Ramps.Alpha(0f, 0f), Ramps.Alpha(0.103f, 0.5882f), Ramps.Alpha(0.371f, 0.3922f), Ramps.Alpha(0.8f, 0.1961f), Ramps.Alpha(1f, 0f)),
                    AlphaScale = values.Number("Smoke_Density", 1f), Image = values.Asset<Texture>("SimpleSmoke")
                },
                new EffectLayer
                {
                    Name = "Sparks", Rate = values.Number("Sparks_Count", 6f), Limit = 64, Life = new Span(1.12f, 1.24f),
                    Shape = SpawnShape.Circle, ShapeRotation = AlongUp, Radius = new Span(0f, radius),
                    VelocityLow = Vector3.up * 0.15f, VelocityHigh = Vector3.up * 0.3f, NoiseStrength = 0.5f, NoiseFrequency = 1f,
                    Size = new Span(0.088f, 0.105f), Stretch = new Vector2(1f, 2f), Turn = 0f, Blend = LayerBlend.Additive,
                    Colors = Ramps.Colors(new[] { Ramps.At(0.018f, 23.9686f, 13.5529f, 0f), Ramps.At(0.212f, 5.9922f, 2.3529f, 0f), Ramps.At(0.776f, 3.4322f, 0.8492f, 0.4371f) },
                        Ramps.Alpha(0f, 0f), Ramps.Alpha(0.141f, 1f), Ramps.Alpha(0.8f, 0.8f), Ramps.Alpha(1f, 0f)),
                    Image = values.Asset<Texture>("vfx_particle_sparks")
                }
            };
        }

        private static EffectLayer Embers(EffectValues values, string name, float rate, float radius, Span life, Span size) => new EffectLayer
        {
            Name = name, Rate = rate, Limit = 64, Life = life, Size = size, Radius = new Span(0f, radius),
            Shape = SpawnShape.Circle, ShapeRotation = AlongUp, Blend = LayerBlend.Additive, Frames = new Vector2Int(2, 2),
            Colors = Ramps.Colors(
                new[] { Ramps.At(0f, 0.749f, 0.2235f, 0f), Ramps.At(0.253f, 11.9843f, 3.5765f, 0f), Ramps.At(0.821f, 5.9922f, 0.0558f, 0f), Ramps.At(1f, 1.498f, 0f, 0f) },
                Ramps.Alpha(0f, 0f), Ramps.Alpha(0.5f, 1f), Ramps.Alpha(1f, 0f)),
            Image = values.Asset<Texture>("T_Embers_2x2")
        };

        private static Gradient White(params GradientAlphaKey[] alphas) => Ramps.Colors(new[] { Ramps.At(0f, 1f, 1f, 1f) }, alphas);
    }
}
