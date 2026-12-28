// [iamfish-switch-runtime] Converts raw libnx stick values to the -1..1 range Unity expects.
using System;

namespace IAF.Switch
{
    public static class IamFishSwitchStick
    {
        public const int RAW_LIMIT = 32767;
        public const float DEADZONE = 0.15f;

        /// <summary>Maps a raw axis to -1..1 with a radial-free deadzone that is rescaled to keep full range.</summary>
        /// <param name="raw">Raw libnx axis value, clamped to +/- RAW_LIMIT.</param>
        public static float Normalize(int raw)
        {
            float value = Math.Max(-RAW_LIMIT, Math.Min(RAW_LIMIT, raw)) / (float)RAW_LIMIT;
            float magnitude = Math.Abs(value);
            if (magnitude <= DEADZONE)
            {
                return 0f;
            }
            float scaled = (magnitude - DEADZONE) / (1f - DEADZONE);
            return value < 0f ? -scaled : scaled;
        }
    }
}
