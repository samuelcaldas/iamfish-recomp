using System;
using UnityEngine;

namespace IamFish.Effects
{
    /// <summary>
    /// Chooses how the shader "Layered" is drawn. With all layers at once it reads 25 textures. The computer and the Switch
    /// offer that many (the Switch 32, see "fragment texture units" in its log); a phone promises only 16 and draws the
    /// upper layers in a second pass. The two forms differ in the level of the shader (scripts/urp_opaque.py), and every
    /// other shader of the game lies below the limit set here.
    /// </summary>
    internal static class LayeredPasses
    {
        /// <summary>Below the level of the form with all layers, above all other shaders.</summary>
        public const int TwoPassLevel = 1000;

        private const string Console = "Nintendo";

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSplashScreen)]
        private static void Choose()
        {
            bool phone = Application.platform == RuntimePlatform.Android
                && !SystemInfo.deviceModel.StartsWith(Console, StringComparison.Ordinal);
            if (phone)
            {
                Shader.globalMaximumLOD = TwoPassLevel;
            }
            Debug.Log($"[iamfish-layers] {(phone ? "two passes" : "one pass")} on {SystemInfo.deviceModel}");
        }
    }
}
