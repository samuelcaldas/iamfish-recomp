using UnityEngine;

namespace IamFish.Touch
{
    public enum TouchPlace
    {
        Menu,
        Film,
        Map,
        Play
    }

    public enum TouchButton
    {
        None,
        Up,
        Down,
        Ability,
        Respawn,
        Pause,
        Tilt
    }

    /// <summary>Where the buttons are, in pixels from the bottom left. No Unity objects, so that it can be tested alone.</summary>
    public sealed class TouchLayout
    {
        // Parts of the height of the screen, so that the buttons fit the thumbs at every resolution.
        private const float Large = 0.095f;
        private const float Small = 0.06f;
        private const float Edge = 0.03f;
        private const float StickRadiusPart = 0.15f;
        private const float Grace = 1.2f;

        private readonly Rect _area;
        private readonly float _height;

        public TouchLayout(Rect safeArea, float screenHeight)
        {
            _area = safeArea;
            _height = screenHeight;
        }

        public static readonly TouchButton[] Buttons =
        {
            TouchButton.Up, TouchButton.Down, TouchButton.Ability, TouchButton.Respawn, TouchButton.Pause, TouchButton.Tilt
        };

        public float StickRadius => StickRadiusPart * _height;

        public float Radius(TouchButton button) =>
            (button == TouchButton.Up || button == TouchButton.Down || button == TouchButton.Ability ? Large : Small) * _height;

        public Vector2 Centre(TouchButton button, TouchPlace place)
        {
            // The map shows the score in the right corner.
            if (place == TouchPlace.Map)
            {
                button = TouchButton.Tilt;
            }
            float large = (Large + Edge) * _height;
            float small = (Small + Edge) * _height;
            switch (button)
            {
                case TouchButton.Down: return new Vector2(_area.xMax - large, _area.yMin + large);
                case TouchButton.Up: return new Vector2(_area.xMax - large, _area.yMin + large + 2.2f * Large * _height);
                case TouchButton.Ability: return new Vector2(_area.xMax - large - 2.2f * Large * _height, _area.yMin + large);
                case TouchButton.Respawn: return new Vector2(_area.xMax - small - 3f * Small * _height, _area.yMax - small);
                case TouchButton.Pause: return new Vector2(_area.xMax - small, _area.yMax - small);
                default: return new Vector2(_area.xMin + small, _area.yMax - small);
            }
        }

        public static bool IsShown(TouchButton button, TouchPlace place, bool canTilt, bool canRespawn)
        {
            if (place == TouchPlace.Film || place == TouchPlace.Map)
            {
                return button == TouchButton.Pause;
            }
            return place == TouchPlace.Play && (button != TouchButton.Tilt || canTilt)
                && (button != TouchButton.Respawn || canRespawn);
        }

        public TouchButton At(Vector2 point, TouchPlace place, bool canTilt, bool canRespawn)
        {
            foreach (TouchButton button in Buttons)
            {
                if (IsShown(button, place, canTilt, canRespawn) && (point - Centre(button, place)).magnitude < Radius(button) * Grace)
                {
                    return button;
                }
            }
            return TouchButton.None;
        }

        public bool IsStickSide(Vector2 point) => point.x < _area.center.x;

        /// <summary>The stick for a thumb that landed at the origin and is now at the point.</summary>
        public Vector2 Stick(Vector2 origin, Vector2 point) => Vector2.ClampMagnitude((point - origin) / StickRadius, 1f);
    }
}
