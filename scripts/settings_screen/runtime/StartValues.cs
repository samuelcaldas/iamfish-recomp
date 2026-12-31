using System.Collections.Generic;
using UnityEngine;
using Option = GraphicsService.SettingOption;

namespace IamFish.Settings
{
    /// <summary>The video options until the player changes them. The numbers are places in the lists of HandheldGraphicsSettings.</summary>
    internal static class StartValues
    {
        private static readonly Dictionary<Option, int> Phone = new Dictionary<Option, int>
        {
            { Option.resolution, 0 },
            { Option.qualityLevel, 1 },
            { Option.shadowsCascadeCount, 3 },
            { Option.textureQuality, 0 },
            { Option.antiAliasing, 0 },
            // An even 30 looks better than a rate that jumps between 30 and 60, and keeps a phone cool.
            { Option.targetFrameRate, FrameRates.Default }
        };

        // Half resolution, no shadows and everything low: the graphics chip limits the speed. Chosen by the owner.
        private static readonly Dictionary<Option, int> Weak = new Dictionary<Option, int>
        {
            { Option.resolution, 3 },
            { Option.qualityLevel, 0 },
            { Option.shadowsCascadeCount, 0 },
            { Option.textureQuality, 2 },
            { Option.antiAliasing, 0 },
            { Option.targetFrameRate, FrameRates.Default }
        };

        // In the dock the graphics chip runs about twice as fast, for a picture of 1080 lines instead of 720.
        private static readonly Dictionary<Option, int> Docked = new Dictionary<Option, int>
        {
            { Option.resolution, 3 },
            { Option.qualityLevel, 1 },
            { Option.shadowsCascadeCount, 0 },
            { Option.textureQuality, 1 },
            { Option.antiAliasing, 0 },
            { Option.targetFrameRate, FrameRates.Default }
        };

        // The size of the picture is set when the game starts, so this does not change while it runs.
        private static bool InDock { get; } = Touch.Device.IsConsole && Screen.height > 720;

        // A phone of 4 GB reports less than that. Level 1 with high textures used up its memory, and the game ended.
        private static bool IsWeak { get; } = Touch.Device.IsConsole || SystemInfo.systemMemorySize < 4500;

        public static IReadOnlyDictionary<Option, int> OfThisDevice { get; } = InDock ? Docked : IsWeak ? Weak : Phone;

        /// <summary>Start of the names under which choices are stored: the dock keeps its own.</summary>
        public static string Prefix { get; } = InDock ? "iamfish.docked." : "iamfish.handheld.";
    }
}
