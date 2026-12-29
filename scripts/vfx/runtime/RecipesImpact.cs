using UnityEngine;

namespace IamFish.Effects
{
    /// <summary>Effects the game triggers: impacts, sparks and breaking wood.</summary>
    internal static partial class Recipes
    {
        // The originals slow the sheet from 64 to 1 frames per second over the life.
        private const float SlowingSheet = 32f;

        private static EffectLayer DustCloud(EffectValues values, string name, float size) => new EffectLayer
        {
            Name = name, Size = new Span(0.24f, 0.48f).Times(size), Acceleration = Vector3.down, Drag = 5f, Lit = true,
            Blend = LayerBlend.Additive, AlphaScale = values.Number("Alpha_Multiply", 1f),
            Colors = Ramps.Colors(new[] { Ramps.At(0f, 1f, 1f, 1f), Ramps.At(1f, 0.5f, 0.5f, 0.5f) },
                Ramps.Alpha(0f, 0f), Ramps.Alpha(0.165f, 0.7843f), Ramps.Alpha(0.726f, 0.5882f), Ramps.Alpha(1f, 0f)),
            Frames = new Vector2Int(8, 8), FramesPerSecond = SlowingSheet, Image = values.Asset<Texture>("vfx_dust_cloud_01")
        };

        private static EffectLayer[] DustImpact(EffectValues values)
        {
            float size = values.Number("Size_Multiply", 1.5f);
            EffectLayer cloud = DustCloud(values, "Dust", size);
            cloud.Burst = 12f;
            cloud.Life = new Span(0.24f, 0.48f).Times(values.Number("Lifetime_Multiply", 1.5f));
            cloud.VelocityLow = new Vector3(-1f, 0.25f, -1f) * size;
            cloud.VelocityHigh = new Vector3(1f, 0.5f, 1f) * size;
            return new[] { cloud };
        }

        private static EffectLayer[] RadialImpact(EffectValues values)
        {
            float size = values.Number("Size_Multiply", 1.5f);
            float life = values.Number("Lifetime_Multiply", 0.75f);
            EffectLayer cloud = DustCloud(values, "Dust", size);
            cloud.Burst = 16f;
            cloud.Life = new Span(0.16f, 0.32f).Times(life);
            cloud.Shape = SpawnShape.SphereSurface;
            cloud.Radius = 0.1f * size;
            cloud.OutwardSpeed = size;
            cloud.Size = new Span(0.6f, 1.1f).Times(size);
            cloud.SizeOverLife = Ramps.Curve(0f, 0.4f, 1f, 0.842f);
            EffectLayer ring = DustCloud(values, "Ring", size);
            ring.Burst = 32f;
            ring.Life = new Span(0.24f, 0.48f).Times(life);
            ring.Shape = SpawnShape.Circle;
            ring.ShapeRotation = AlongUp;
            ring.Radius = 0.03f * size;
            ring.OutwardSpeed = new Span(1.5f, 2f).Times(size);
            ring.Size = new Span(0.6f, 0.85f).Times(size);
            ring.SizeOverLife = Ramps.Curve(0f, 0f, 1f, 0.7311f);
            var flash = new EffectLayer
            {
                Name = "Flash", Burst = 1f, Life = 0.24f * life, Size = size, SizeOverLife = Ramps.Curve(0f, 0.0778f, 1f, 0.9902f),
                Blend = LayerBlend.Additive, Lit = true, Image = values.Asset<Texture>("vfx_radial_impact_01"),
                Colors = Ramps.Colors(new[] { Ramps.At(0f, 0.6509f, 0.6509f, 0.6509f), Ramps.At(1f, 0.0943f, 0.0943f, 0.0943f) },
                    Ramps.Alpha(0f, 0f), Ramps.Alpha(0.123f, 0.6863f), Ramps.Alpha(0.557f, 0.4902f), Ramps.Alpha(1f, 0f))
            };
            return new[] { cloud, ring, flash };
        }

        // Bursts come at random times in the originals (0.5 to 1.5 s and 0.1 to 1 s); here at their mean.
        // Not carried over: sparks bouncing on the depth image, and the colour ramp a component may set itself.
        private static EffectLayer[] ElectricSparks(EffectValues values)
        {
            float steady = Mathf.Max(0f, values.Number("Constant Spawn Rate", 0f));
            float directional = Mathf.Max(0f, values.Number("Directional Sparks Burst Amount", 12f));
            float central = Mathf.Max(0f, values.Number("Center Sparks Burst Amount", 8f));
            float dustFall = values.Number("Dust Gravity", -0.5f);
            EffectLayer streaks = SparkCone(values, "Streaks", "vfx_particle_directionalsparks");
            streaks.Rate = steady;
            streaks.Burst = new Span(0.5f * directional, directional);
            streaks.Every = 1f;
            streaks.Limit = 256;
            streaks.Life = new Span(0.5f, 1f).Times(values.Number("Directional Sparks Lifetime", 2f));
            streaks.OutwardSpeed = new Span(1.5f, 3f);
            streaks.Acceleration = Vector3.down * 9.81f;
            streaks.Size = new Span(0.08f, 0.2f);
            streaks.FollowVelocity = true;
            streaks.Stretch = new Vector2(1f, 3f);
            EffectLayer points = SparkCone(values, "Points", "vfx_particle_sparks");
            points.Rate = steady;
            points.Burst = central;
            points.Every = 0.55f;
            points.Limit = 128;
            points.Life = new Span(0.3f, 0.8f);
            points.OutwardSpeed = new Span(0.5f, 2f);
            points.Acceleration = Vector3.down * 3f;
            points.Size = 0.08f;
            points.SizeOverLife = Ramps.Curve(0f, 1.7275f, 1f, 0.5f);
            EffectLayer smoke = SparkCone(values, "Smoke", "vfx_particle_dustmotes");
            smoke.Rate = steady;
            smoke.Burst = central;
            smoke.Every = 0.55f;
            smoke.Limit = 64;
            smoke.Life = new Span(values.Number("Dust Min Life", 1f), values.Number("Dust Max Life", 4f));
            smoke.OutwardSpeed = new Span(0.1f, 1f);
            smoke.Acceleration = Vector3.up * dustFall;
            smoke.Drag = 0.5f;
            smoke.Size = 0.8f;
            smoke.SizeOverLife = Ramps.Curve(0f, 0.2044f, 0.198f, 0.5765f, 1f, 1f);
            smoke.Blend = LayerBlend.Premultiplied;
            smoke.Frames = new Vector2Int(2, 2);
            smoke.Colors = Ramps.Colors(
                new[] { Ramps.At(0f, 30f, 30f, 30f), Ramps.At(0.1f, 0.5f, 0.5f, 0.5f), Ramps.At(0.612f, 0.1056f, 0.0926f, 0.0952f), Ramps.At(1f, 0f, 0f, 0f) },
                Ramps.Alpha(0f, 0.21f), Ramps.Alpha(0.5f, 0.05f), Ramps.Alpha(1f, 0f));
            return new[] { streaks, points, smoke };
        }

        private static EffectLayer SparkCone(EffectValues values, string name, string image)
        {
            float radius = values.Number("Emitter Shape_radius0", 0.01f);
            float height = values.Number("Emitter Shape_height", 0.1f);
            return new EffectLayer
            {
                Name = name, Shape = SpawnShape.Cone, ShapeRotation = AlongUp, WorldSpace = true, ConeHeight = height,
                Center = values.Vector("Emitter Shape_center", Vector4.zero), Radius = new Span(0f, radius),
                ConeAngle = Mathf.Atan2(values.Number("Emitter Shape_radius1", 0.1f) - radius, height) * Mathf.Rad2Deg,
                Blend = LayerBlend.Additive, Colors = CoolingSpark(), Image = SparkImage(values, image)
            };
        }

        private static Texture SparkImage(EffectValues values, string name)
        {
            switch (name)
            {
                case "vfx_particle_sparks": return values.Asset<Texture>("vfx_particle_sparks");
                case "vfx_particle_dustmotes": return values.Asset<Texture>("vfx_particle_dustmotes");
                default: return values.Asset<Texture>("vfx_particle_directionalsparks");
            }
        }

        /// <summary>White-hot to blue. The original ramp is read by the life that is left.</summary>
        private static Gradient CoolingSpark() => Ramps.Colors(
            new[]
            {
                Ramps.At(0f, 236.0201f, 230.6172f, 192.2578f), Ramps.At(0.271f, 3.59f, 40.6329f, 45.2548f),
                Ramps.At(0.565f, 0f, 0.1712f, 0.8148f), Ramps.At(1f, 0.0029f, 0.0331f, 0.1175f)
            },
            Ramps.Alpha(0f, 1f), Ramps.Alpha(1f, 0f));

        private static EffectLayer[] SplinteredWood(EffectValues values)
        {
            float amount = values.Number("Particle Amount", 128f);
            EffectLayer chunks = Wood(values, "Chunks", new Span(0.3f, values.Number("Chunks Max Speed", 3f)));
            chunks.Burst = 0.25f * amount;
            chunks.Life = new Span(2f, 4f);
            chunks.Size = new Span(0.022f, 0.2f).Times(values.Number("Wood Chunks Particle Size", 2f));
            EffectLayer splinters = Wood(values, "Splinters", new Span(0.1f, values.Number("Splinters Max Speed", 5f)));
            splinters.Burst = amount;
            splinters.Life = new Span(2f, 6f);
            splinters.Size = new Span(0.02f, 0.2f).Times(values.Number("Splinter Particle Size", 1f));
            EffectLayer dust = Wood(values, "Dust", new Span(0f, 0.5f * values.Number("Splinters Max Speed", 5f)));
            dust.Burst = Mathf.Min(64f, 0.25f * amount);
            dust.Life = new Span(1f, 6f);
            dust.Size = new Span(0.47f, 0.6f).Times(values.Number("Smoke Particle Size", 3f));
            dust.SizeOverLife = Ramps.Curve(0f, 0.2044f, 0.149f, 0.6586f, 1f, 1.3399f);
            dust.Acceleration = Vector3.down * 0.3f;
            dust.Drag = 3f;
            dust.Tint = values.Color("Dust Color and Alpha", new Color(0.72f, 0.65f, 0.6f, 0.2f));
            dust.Colors = White(Ramps.Alpha(0f, 0.7977f), Ramps.Alpha(1f, 0f));
            dust.Frames = new Vector2Int(2, 2);
            dust.Stretch = Vector2.one;
            dust.FaceCamera = true;
            dust.TurnAllAxes = false;
            dust.Image = values.Asset<Texture>("vfx_particle_dustmotes");
            return new[] { chunks, splinters, dust };
        }

        private static EffectLayer Wood(EffectValues values, string name, Span speed)
        {
            float radius = values.Number("Shape_radius0", 0.1f);
            float height = values.Number("Shape_height", 0.2f);
            float slope = Mathf.Atan2(values.Number("Shape_radius1", 0.3f) - radius, height) * Mathf.Rad2Deg;
            float outward = Mathf.Lerp(slope, 60f, values.Number("Radial Direction Influence", 1f));
            return new EffectLayer
            {
                Name = name, Shape = SpawnShape.Cone, ShapeRotation = AlongUp, WorldSpace = true, ConeHeight = height, ConeAngle = outward,
                Center = values.Vector("Shape_center", Vector4.zero), Radius = new Span(0f, radius), OutwardSpeed = speed,
                Acceleration = Vector3.down * 4.5f, Drag = values.Number("Drag Force", 5f), FaceCamera = false, TurnAllAxes = true,
                Spin = new Span(-60f, 60f), Stretch = new Vector2(1f, 1.35f), Lit = true, Frames = new Vector2Int(3, 2),
                Colors = White(Ramps.Alpha(0f, 1f), Ramps.Alpha(0.775f, 1f), Ramps.Alpha(1f, 0f)),
                Image = values.Asset<Texture>("vfx_splinteredbark_albedo")
            };
        }

        // The original places particles on the car's surface from a baked map. Here they fill a car-sized box.
        private static EffectLayer[] CarSparkles(EffectValues values)
        {
            EffectLayer stars = OnCar("Stars", values.Asset<Texture>("vfx_car_sparks"), SparkColours());
            stars.Rate = values.Number("Sparks_Number", 48f);
            stars.Life = new Span(0.24f, 0.64f).Times(values.Number("Sparks_Life_Mult", 0.75f));
            stars.Size = new Span(0.11f, 0.15f).Times(values.Number("Sparks_Size_Mult", 1f));
            EffectLayer glints = OnCar("Glints", values.Asset<Texture>("vfx_car_shining_particles"), Ramps.Colors(
                new[] { Ramps.At(0f, 95.8745f, 0f, 0f), Ramps.At(0.274f, 27.1294f, 0f, 0f), Ramps.At(1f, 8f, 0f, 0f) },
                Ramps.Alpha(0f, 0f), Ramps.Alpha(0.315f, 1f), Ramps.Alpha(0.685f, 0.8f), Ramps.Alpha(1f, 0f)));
            glints.Rate = values.Number("Particles_Number", 512f);
            glints.Life = new Span(0.16f, 0.24f).Times(values.Number("Particles_Life_Mult", 1f));
            glints.Size = 0.1f * values.Number("Particles_Size_Mult", 0.2f);
            glints.Frames = new Vector2Int(2, 2);
            return new[] { stars, glints };
        }

        private static EffectLayer OnCar(string name, Texture image, Gradient colours) => new EffectLayer
        {
            Name = name, Shape = SpawnShape.Box, Center = new Vector3(0f, 0.7f, 0f), BoxSize = new Vector3(1.8f, 1.2f, 4f),
            Blend = LayerBlend.Additive, Colors = colours, Image = image
        };
    }
}
