using UnityEngine;

namespace IamFish.Touch
{
    /// <summary>Turns the pull of gravity into a stick, from the position in which the player holds the device.</summary>
    public sealed class TiltSteering
    {
        private const float DeadZone = 5f;
        // Degrees for a full stick at the lowest, normal and highest sensitivity.
        private const float FullLowest = 45f;
        private const float Full = 25f;
        private const float FullHighest = 12f;
        private const float Smoothing = 10f;
        private const float LeastPull = 0.3f;

        private Vector3 _neutral;
        private Vector2 _stick;
        private bool _known;

        /// <summary>The next reading becomes the neutral position.</summary>
        public void Recentre()
        {
            _known = false;
            _stick = Vector2.zero;
        }

        /// <summary>Gravity in Unity's axes: x right, y top, z towards the player. Right edge down steers right; top edge
        /// away steers forward. Sensitivity is 0 to 2, normally 1.</summary>
        public Vector2 Read(Vector3 gravity, float seconds, float sensitivity = 1f)
        {
            if (gravity.magnitude < LeastPull)
            {
                return Vector2.zero;
            }
            Vector3 pull = gravity.normalized;
            if (!_known)
            {
                _neutral = pull;
                _known = true;
            }
            float side = Degrees(Mathf.Asin(Mathf.Clamp(pull.x, -1f, 1f)) - Mathf.Asin(Mathf.Clamp(_neutral.x, -1f, 1f)));
            float ahead = Mathf.DeltaAngle(Pitch(_neutral), Pitch(pull));
            float full = FullTilt(sensitivity);
            var wanted = Vector2.ClampMagnitude(new Vector2(Part(side, full), Part(ahead, full)), 1f);
            _stick = Vector2.Lerp(_stick, wanted, Mathf.Clamp01(Smoothing * seconds));
            return _stick;
        }

        // 0 when the device lies with the screen up, -90 when it stands: it grows as the top edge goes away and down.
        private static float Pitch(Vector3 pull) => Degrees(Mathf.Atan2(pull.y, -pull.z));

        private static float Degrees(float radians) => radians * Mathf.Rad2Deg;

        private static float FullTilt(float sensitivity) => sensitivity < 1f
            ? Mathf.Lerp(FullLowest, Full, sensitivity)
            : Mathf.Lerp(Full, FullHighest, sensitivity - 1f);

        private static float Part(float degrees, float full) =>
            Mathf.Sign(degrees) * Mathf.Clamp01((Mathf.Abs(degrees) - DeadZone) / (full - DeadZone));
    }
}
