using System;
using UnityEngine;

namespace IamFish.Touch
{
    /// <summary>The pictures of the buttons, drawn from shapes, so that no file or font is needed.</summary>
    internal static class TouchSymbols
    {
        private const int Side = 128;
        private const float Soft = Side / 4f;

        public static Sprite Disc() => Draw("Disc", (x, y) => 1f - Mathf.Sqrt(x * x + y * y));

        /// <summary>Each shape gives the distance to its edge, positive inside, for points from -1 to 1.</summary>
        public static Sprite For(TouchButton button)
        {
            switch (button)
            {
                case TouchButton.Up: return Draw("Up", (x, y) => Arrow(x, y));
                case TouchButton.Down: return Draw("Down", (x, y) => Arrow(x, -y));
                case TouchButton.Ability: return Draw("Ability", Star);
                case TouchButton.Respawn: return Draw("Respawn", TurnBack);
                case TouchButton.Pause: return Draw("Pause", (x, y) => Bar(Mathf.Abs(x) - 0.4f, y, 0.2f, 0.75f));
                default: return Draw("Tilt", Tilted);
            }
        }

        private static float Bar(float x, float y, float halfWidth, float halfHeight) =>
            Mathf.Min(halfWidth - Mathf.Abs(x), halfHeight - Mathf.Abs(y));

        private static float Arrow(float x, float y) => Mathf.Min(y + 0.55f, (0.75f - y) * 0.6f - Mathf.Abs(x));

        private static float Star(float x, float y)
        {
            float angle = Mathf.Repeat(Mathf.Atan2(x, y), 2f * Mathf.PI / 5f) - Mathf.PI / 5f;
            float edge = Mathf.Lerp(0.42f, 0.95f, Mathf.Abs(angle) / (Mathf.PI / 5f));
            return edge - Mathf.Sqrt(x * x + y * y);
        }

        private static float TurnBack(float x, float y)
        {
            float ring = 0.13f - Mathf.Abs(Mathf.Sqrt(x * x + y * y) - 0.6f);
            float open = Mathf.Max(-x, -y);
            return Mathf.Max(Mathf.Min(ring, open), Arrow((y - 0.6f) * 1.6f, (0.1f - x) * -1.6f + 0.2f) / 1.6f);
        }

        /// <summary>A device turned to the right.</summary>
        private static float Tilted(float x, float y)
        {
            const float cos = 0.906f;
            const float sin = -0.423f;
            float along = x * cos + y * sin;
            float across = y * cos - x * sin;
            return Mathf.Max(Mathf.Min(Bar(along, across, 0.85f, 0.5f), -Bar(along, across, 0.7f, 0.35f)),
                0.12f - Mathf.Sqrt(along * along + across * across));
        }

        private static Sprite Draw(string name, Func<float, float, float> inside)
        {
            var texture = new Texture2D(Side, Side, TextureFormat.RGBA32, false) { name = name, wrapMode = TextureWrapMode.Clamp };
            var pixels = new Color32[Side * Side];
            for (int index = 0; index < pixels.Length; index++)
            {
                float x = (index % Side + 0.5f) / Side * 2f - 1f;
                float y = (index / Side + 0.5f) / Side * 2f - 1f;
                pixels[index] = new Color(1f, 1f, 1f, Mathf.Clamp01(inside(x, y) * Soft + 0.5f));
            }
            texture.SetPixels32(pixels);
            texture.Apply(false, true);
            var sprite = Sprite.Create(texture, new Rect(0, 0, Side, Side), new Vector2(0.5f, 0.5f));
            sprite.name = name;
            return sprite;
        }
    }
}
