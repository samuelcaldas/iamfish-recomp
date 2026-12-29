using System;
using UnityEngine;

namespace IamFish.Effects
{
    public enum LayerBlend { Alpha, Additive, Premultiplied }

    public enum SpawnShape { Point, SphereSurface, SphereVolume, Box, Circle, Cone }

    /// <summary>A pair of limits. Each particle draws one value between them.</summary>
    [Serializable]
    public struct Span
    {
        public float Low;
        public float High;

        public Span(float low, float high)
        {
            Low = low;
            High = high;
        }

        public Span Times(float factor) => new Span(Low * factor, High * factor);

        public ParticleSystem.MinMaxCurve Curve => new ParticleSystem.MinMaxCurve(Low, High);

        public static implicit operator Span(float value) => new Span(value, value);
    }

    /// <summary>Everything one particle layer of an effect needs. Units are metres, seconds and degrees.</summary>
    public sealed class EffectLayer
    {
        public string Name = "Layer";

        // How many
        public float Rate;
        public Span Burst;
        public float Every;
        public float Delay;
        public Span Life = 1f;
        public int Limit = 1000;
        public float Prewarm;

        // Where and how they start
        public SpawnShape Shape = SpawnShape.Point;
        public Vector3 Center;
        public Vector3 BoxSize = Vector3.one;
        public Span Radius = 0f;
        public float ConeAngle;
        public float ConeHeight;
        public Vector3 ShapeRotation;
        public bool WorldSpace;
        public Vector3 VelocityLow;
        public Vector3 VelocityHigh;
        public Span OutwardSpeed = 0f;

        // How they move
        public Vector3 Acceleration;
        public float Pull;
        public float Drag;
        public float NoiseStrength;
        public float NoiseFrequency = 0.5f;

        // How they look
        public Span Size = 1f;
        public Vector2 Stretch = Vector2.one;
        public AnimationCurve SizeOverLife;
        public Span Turn = new Span(0f, 360f);
        public bool TurnAllAxes;
        public Span Spin = 0f;
        public bool FaceCamera = true;
        public bool FollowVelocity;
        public Gradient Colors;
        public float ColorScale = 1f;
        public Color Tint = Color.white;
        public Color? OtherTint;
        public float AlphaScale = 1f;
        public Texture Image;
        public bool AlphaFromRed;
        public Mesh Shape3D;
        public Vector2Int Frames = Vector2Int.one;
        public float FramesPerSecond;
        public LayerBlend Blend = LayerBlend.Alpha;
        public bool Lit;
        public Vector3 Scale = Vector3.one;

        private float BurstsAlive => Every > 0f ? Mathf.Ceil(Life.High / Every) + 1f : 1f;

        /// <summary>The largest number of particles that can be alive at once.</summary>
        public int AliveLimit => Mathf.Clamp(Mathf.CeilToInt(Rate * Life.High + Burst.High * BurstsAlive) + 1, 1, Limit);
    }
}
