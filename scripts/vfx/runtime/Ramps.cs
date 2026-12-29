using UnityEngine;

namespace IamFish.Effects
{
    /// <summary>Builders for the curves and colour ramps of the original effects.</summary>
    public static class Ramps
    {
        private const int RampWidth = 128;

        /// <summary>Curve through (time, value) pairs, smoothed at the keys.</summary>
        public static AnimationCurve Curve(params float[] pairs)
        {
            var keys = new Keyframe[pairs.Length / 2];
            for (int i = 0; i < keys.Length; i++)
            {
                keys[i] = new Keyframe(pairs[2 * i], pairs[2 * i + 1]);
            }
            var curve = new AnimationCurve(keys);
            for (int i = 0; i < keys.Length; i++)
            {
                curve.SmoothTangents(i, 0f);
            }
            return curve;
        }

        public static GradientColorKey At(float time, float r, float g, float b) =>
            new GradientColorKey(new Color(r, g, b), time);

        public static GradientAlphaKey Alpha(float time, float alpha) => new GradientAlphaKey(alpha, time);

        public static Gradient Colors(GradientColorKey[] colors, params GradientAlphaKey[] alphas)
        {
            var gradient = new Gradient();
            gradient.SetKeys(colors, alphas);
            return gradient;
        }

        /// <summary>Writes a ramp to a half-float texture, because particle colours stop at 1.</summary>
        public static Texture2D Bake(Gradient gradient)
        {
            var texture = new Texture2D(RampWidth, 1, TextureFormat.RGBAHalf, false, true)
            {
                name = "Effect ramp", wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Bilinear
            };
            for (int x = 0; x < RampWidth; x++)
            {
                texture.SetPixel(x, 0, gradient.Evaluate(x / (RampWidth - 1f)));
            }
            texture.Apply(false, true);
            return texture;
        }
    }
}
