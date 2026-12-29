using System.Collections.Generic;
using UnityEngine;

namespace IamFish.Effects
{
    /// <summary>Turns a layer description into a particle system under the effect's object.</summary>
    internal static class LayerBuilder
    {
        private const int FadeKeys = 6;
        private static readonly List<ParticleSystemVertexStream> Streams = new List<ParticleSystemVertexStream>
        {
            ParticleSystemVertexStream.Position, ParticleSystemVertexStream.Normal, ParticleSystemVertexStream.Color,
            ParticleSystemVertexStream.UV, ParticleSystemVertexStream.AgePercent
        };

        public static ParticleSystem Build(EffectLayer layer, Transform parent, Material material)
        {
            var holder = new GameObject(layer.Name) { layer = parent.gameObject.layer };
            holder.SetActive(false);
            holder.transform.SetParent(parent, false);
            var system = holder.AddComponent<ParticleSystem>();
            Main(system, layer);
            Spawn(system, layer);
            Move(system, layer);
            Look(system, layer);
            Draw(holder.GetComponent<ParticleSystemRenderer>(), layer, material);
            holder.SetActive(true);
            return system;
        }

        /// <summary>Applies the values the game changes while an effect runs.</summary>
        public static void Tune(ParticleSystem system, EffectLayer layer)
        {
            ParticleSystem.EmissionModule emission = system.emission;
            emission.rateOverTime = layer.Rate;
            ParticleSystem.VelocityOverLifetimeModule velocity = system.velocityOverLifetime;
            velocity.radial = -layer.Pull;
            ParticleSystem.MainModule main = system.main;
            main.startColor = Tints(layer);
            main.loop = main.loop || layer.Rate > 0f;
            main.maxParticles = Mathf.Max(main.maxParticles, layer.AliveLimit);
            system.transform.localScale = layer.Scale;
        }

        private static void Main(ParticleSystem system, EffectLayer layer)
        {
            ParticleSystem.MainModule main = system.main;
            main.playOnAwake = false;
            main.loop = layer.Rate > 0f || layer.Every > 0f;
            main.duration = layer.Every > 0f ? layer.Every : Mathf.Max(0.05f, layer.Prewarm, layer.Life.High);
            main.startDelay = layer.Delay;
            main.prewarm = layer.Prewarm > 0f && main.loop;
            main.maxParticles = layer.AliveLimit;
            main.simulationSpace = layer.WorldSpace ? ParticleSystemSimulationSpace.World : ParticleSystemSimulationSpace.Local;
            main.scalingMode = ParticleSystemScalingMode.Hierarchy;
            main.startSpeed = layer.OutwardSpeed.Curve;
            main.startLifetime = layer.Life.Curve;
            main.startColor = Tints(layer);
            StartSize(main, layer);
            StartTurn(main, layer);
        }

        private static ParticleSystem.MinMaxGradient Tints(EffectLayer layer) =>
            new ParticleSystem.MinMaxGradient(layer.Tint, layer.OtherTint ?? layer.Tint);

        private static void StartSize(ParticleSystem.MainModule main, EffectLayer layer)
        {
            if (layer.Stretch == Vector2.one || layer.FollowVelocity)
            {
                main.startSize = layer.Size.Curve;
                return;
            }
            main.startSize3D = true;
            main.startSizeX = layer.Size.Times(layer.Stretch.x).Curve;
            main.startSizeY = layer.Size.Times(layer.Stretch.y).Curve;
            main.startSizeZ = layer.Size.Curve;
        }

        private static void StartTurn(ParticleSystem.MainModule main, EffectLayer layer)
        {
            ParticleSystem.MinMaxCurve turn = layer.Turn.Times(Mathf.Deg2Rad).Curve;
            main.startRotation3D = layer.TurnAllAxes;
            if (!layer.TurnAllAxes)
            {
                main.startRotation = turn;
                return;
            }
            main.startRotationX = turn;
            main.startRotationY = turn;
            main.startRotationZ = turn;
        }

        private static void Spawn(ParticleSystem system, EffectLayer layer)
        {
            ParticleSystem.EmissionModule emission = system.emission;
            emission.rateOverTime = layer.Rate;
            if (layer.Burst.High > 0f)
            {
                emission.SetBursts(new[] { new ParticleSystem.Burst(0f, layer.Burst.Curve) });
            }
            ParticleSystem.ShapeModule shape = system.shape;
            shape.enabled = layer.Shape != SpawnShape.Point;
            shape.position = layer.Center;
            shape.rotation = layer.ShapeRotation;
            shape.radius = Mathf.Max(0.0001f, layer.Radius.High);
            shape.radiusThickness = layer.Radius.High > 0f ? 1f - layer.Radius.Low / layer.Radius.High : 0f;
            shape.angle = layer.ConeAngle;
            shape.length = layer.ConeHeight;
            shape.shapeType = TypeOf(layer.Shape);
            shape.scale = layer.Shape == SpawnShape.Box ? layer.BoxSize : Vector3.one;
        }

        private static ParticleSystemShapeType TypeOf(SpawnShape shape)
        {
            switch (shape)
            {
                case SpawnShape.Box: return ParticleSystemShapeType.Box;
                case SpawnShape.Circle: return ParticleSystemShapeType.Circle;
                case SpawnShape.Cone: return ParticleSystemShapeType.ConeVolume;
                default: return ParticleSystemShapeType.Sphere;
            }
        }

        private static void Move(ParticleSystem system, EffectLayer layer)
        {
            ParticleSystemSimulationSpace space = layer.WorldSpace ? ParticleSystemSimulationSpace.World : ParticleSystemSimulationSpace.Local;
            ParticleSystem.VelocityOverLifetimeModule velocity = system.velocityOverLifetime;
            velocity.enabled = true;
            velocity.space = space;
            velocity.x = Slowed(layer, layer.VelocityLow.x, layer.VelocityHigh.x);
            velocity.y = Slowed(layer, layer.VelocityLow.y, layer.VelocityHigh.y);
            velocity.z = Slowed(layer, layer.VelocityLow.z, layer.VelocityHigh.z);
            velocity.radial = -layer.Pull;
            ParticleSystem.ForceOverLifetimeModule force = system.forceOverLifetime;
            force.enabled = layer.Acceleration != Vector3.zero;
            force.space = space;
            force.x = layer.Acceleration.x;
            force.y = layer.Acceleration.y;
            force.z = layer.Acceleration.z;
            ParticleSystem.LimitVelocityOverLifetimeModule limit = system.limitVelocityOverLifetime;
            limit.enabled = layer.Drag > 0f;
            limit.limit = float.MaxValue;
            limit.drag = layer.Drag;
            ParticleSystem.NoiseModule noise = system.noise;
            noise.enabled = layer.NoiseStrength > 0f;
            noise.strength = layer.NoiseStrength;
            noise.frequency = layer.NoiseFrequency;
        }

        /// <summary>Unity's drag leaves this velocity alone, so the curves carry it.</summary>
        private static ParticleSystem.MinMaxCurve Slowed(EffectLayer layer, float low, float high)
        {
            float rate = layer.Drag * 0.5f * (layer.Life.Low + layer.Life.High);
            return new ParticleSystem.MinMaxCurve(1f, Fading(low, rate), Fading(high, rate));
        }

        private static AnimationCurve Fading(float start, float rate)
        {
            var keys = new Keyframe[FadeKeys];
            for (int i = 0; i < FadeKeys; i++)
            {
                // Dense at the start, where the speed changes most.
                float time = Mathf.Pow(i / (FadeKeys - 1f), 2f);
                float value = start * Mathf.Exp(-rate * time);
                keys[i] = new Keyframe(time, value, -rate * value, -rate * value);
            }
            return new AnimationCurve(keys);
        }

        private static void Look(ParticleSystem system, EffectLayer layer)
        {
            ParticleSystem.SizeOverLifetimeModule size = system.sizeOverLifetime;
            size.enabled = layer.SizeOverLife != null;
            size.size = new ParticleSystem.MinMaxCurve(1f, layer.SizeOverLife ?? AnimationCurve.Constant(0f, 1f, 1f));
            ParticleSystem.RotationOverLifetimeModule spin = system.rotationOverLifetime;
            spin.enabled = layer.Spin.Low != 0f || layer.Spin.High != 0f;
            spin.z = layer.Spin.Times(Mathf.Deg2Rad).Curve;
            ParticleSystem.TextureSheetAnimationModule sheet = system.textureSheetAnimation;
            sheet.enabled = layer.Frames != Vector2Int.one;
            sheet.numTilesX = layer.Frames.x;
            sheet.numTilesY = layer.Frames.y;
            sheet.startFrame = new ParticleSystem.MinMaxCurve(0f, layer.FramesPerSecond > 0f ? 0f : 1f);
            sheet.frameOverTime = layer.FramesPerSecond > 0f ? PlayedFrames(layer) : new ParticleSystem.MinMaxCurve(0f);
            sheet.cycleCount = Mathf.Max(1, Mathf.RoundToInt(PlayedSheets(layer)));
        }

        private static float PlayedSheets(EffectLayer layer) =>
            layer.Life.High * layer.FramesPerSecond / (layer.Frames.x * layer.Frames.y);

        /// <summary>Plays the sheet at its speed. A particle that outlives the sheet starts it again.</summary>
        private static ParticleSystem.MinMaxCurve PlayedFrames(EffectLayer layer)
        {
            return new ParticleSystem.MinMaxCurve(Mathf.Min(1f, PlayedSheets(layer)), AnimationCurve.Linear(0f, 0f, 1f, 1f));
        }

        private static void Draw(ParticleSystemRenderer renderer, EffectLayer layer, Material material)
        {
            renderer.sharedMaterial = material;
            renderer.enableGPUInstancing = false;
            renderer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            renderer.receiveShadows = false;
            renderer.minParticleSize = 0f;
            renderer.maxParticleSize = 10f;
            renderer.alignment = layer.FaceCamera ? ParticleSystemRenderSpace.View : ParticleSystemRenderSpace.Local;
            renderer.renderMode = layer.FollowVelocity ? ParticleSystemRenderMode.Stretch : ParticleSystemRenderMode.Billboard;
            renderer.lengthScale = layer.FollowVelocity ? layer.Stretch.y / layer.Stretch.x : 1f;
            if (layer.Shape3D != null)
            {
                renderer.renderMode = ParticleSystemRenderMode.Mesh;
                renderer.mesh = layer.Shape3D;
            }
            renderer.SetActiveVertexStreams(Streams);
        }
    }
}
