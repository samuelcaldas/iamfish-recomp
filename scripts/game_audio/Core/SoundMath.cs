using System;

namespace IamFish.Audio
{
    /// <summary>Formulas of Wwise: name hash, decibels and curve shapes.</summary>
    public static class SoundMath
    {
        public const float Silence = -96f;
        private const uint HashStart = 2166136261u;
        private const uint HashStep = 16777619u;

        /// <summary>FNV-1 of the lower-case name, the id Wwise gives to events, states and parameters.</summary>
        public static uint Hash(string name)
        {
            uint hash = HashStart;
            foreach (char letter in name ?? string.Empty)
            {
                char lower = letter >= 'A' && letter <= 'Z' ? (char)(letter + 32) : letter;
                hash = unchecked(hash * HashStep) ^ (byte)lower;
            }
            return hash;
        }

        public static float ToGain(float decibels) => decibels <= Silence ? 0f : (float)Math.Pow(10.0, decibels / 20.0);

        public static float ToDecibels(float gain) => gain <= 0f ? Silence : Math.Max(Silence, (float)(20.0 * Math.Log10(gain)));

        public static bool HasPoints(CurveData curve) => curve != null && curve.x != null && curve.x.Length > 0;

        /// <summary>Value of a curve. Volume curves come back in decibels.</summary>
        public static float Evaluate(CurveData curve, float x)
        {
            float raw = Raw(curve, x);
            return curve.decibel ? ToDecibels(1f + raw) : raw;
        }

        private static float Raw(CurveData curve, float x)
        {
            int last = curve.x.Length - 1;
            if (x <= curve.x[0]) return curve.y[0];
            if (x >= curve.x[last]) return curve.y[last];
            int index = 0;
            while (curve.x[index + 1] <= x) index++;
            float ratio = (x - curve.x[index]) / (curve.x[index + 1] - curve.x[index]);
            return curve.y[index] + (curve.y[index + 1] - curve.y[index]) * Shape(curve.shape[index], ratio);
        }

        /// <summary>Progress from 0 to 1 between two points, by the shape number of Wwise.</summary>
        private static float Shape(int shape, float t)
        {
            switch (shape)
            {
                case 0: return 1f - (1f - t) * (1f - t) * (1f - t);
                case 1: return (float)Math.Sin(t * Math.PI / 2);
                case 2: return t * (3f - t) / 2f;
                case 3:
                case 5: return (float)(1 - Math.Cos(t * Math.PI)) / 2f;
                case 6: return t * (t + 1f) / 2f;
                case 7: return 1f - (float)Math.Cos(t * Math.PI / 2);
                case 8: return t * t * t;
                case 9: return 0f;
                default: return t;
            }
        }
    }

    /// <summary>A value that moves to its target in a straight line.</summary>
    public sealed class Ramp
    {
        private float _step;

        public Ramp(float value)
        {
            Value = value;
            Target = value;
        }

        public float Value { get; private set; }

        public float Target { get; private set; }

        public bool Arrived => Value == Target;

        public void MoveTo(float target, float seconds)
        {
            Target = target;
            _step = seconds > 0f ? Math.Abs(target - Value) / seconds : float.PositiveInfinity;
            if (seconds <= 0f) Value = target;
        }

        /// <summary>Move with a fixed speed in units for each second.</summary>
        public void MoveAtSpeed(float target, float speed)
        {
            Target = target;
            _step = speed;
        }

        public void Tick(float seconds)
        {
            if (Arrived) return;
            float distance = _step * seconds;
            Value = Math.Abs(Target - Value) <= distance ? Target : Value + Math.Sign(Target - Value) * distance;
        }
    }
}
