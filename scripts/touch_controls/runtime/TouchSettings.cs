using UnityEngine;

namespace IamFish.Touch
{
    /// <summary>What the player chose for touch and tilt. The controls read it in every frame.</summary>
    public static class TouchSettings
    {
        private const string Tilt = "iamfish.tilt";
        private const string Touch = "iamfish.touch.sensitivity";
        private const string TiltStrength = "iamfish.tilt.sensitivity";

        private static bool? _tiltOn;
        private static float? _touchSensitivity;
        private static float? _tiltSensitivity;

        public static bool TiltOn
        {
            get => _tiltOn ?? (_tiltOn = PlayerPrefs.GetInt(Tilt, 1) == 1).Value;
            set
            {
                _tiltOn = value;
                PlayerPrefs.SetInt(Tilt, value ? 1 : 0);
            }
        }

        /// <summary>1 is normal, 2 the strongest.</summary>
        public static float TouchSensitivity
        {
            get => _touchSensitivity ?? (_touchSensitivity = PlayerPrefs.GetFloat(Touch, 1f)).Value;
            set
            {
                _touchSensitivity = value;
                PlayerPrefs.SetFloat(Touch, value);
            }
        }

        /// <summary>1 is normal, 2 the strongest.</summary>
        public static float TiltSensitivity
        {
            get => _tiltSensitivity ?? (_tiltSensitivity = PlayerPrefs.GetFloat(TiltStrength, 1f)).Value;
            set
            {
                _tiltSensitivity = value;
                PlayerPrefs.SetFloat(TiltStrength, value);
            }
        }
    }
}
