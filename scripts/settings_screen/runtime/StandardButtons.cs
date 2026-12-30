using System.Collections.Generic;

namespace IamFish.Settings
{
    /// <summary>The buttons that the game uses on a controller, for the list shown while none is connected.</summary>
    public static class StandardButtons
    {
        private const string Unknown = "-";

        private static readonly Dictionary<string, string> Names = new Dictionary<string, string>
        {
            { "LeftStickH", "Left Stick X" },
            { "LeftStickV", "Left Stick Y" },
            { "RightShoulder", "Right Shoulder" },
            { "Menu/Start", "Start" },
            { "ButtonY", "Y" },
            { "RightTrigger", "Right Trigger" },
            { "LeftTrigger", "Left Trigger" }
        };

        public static string Name(string found, string action) =>
            HandheldRows.IsHandheld && found == Unknown && Names.TryGetValue(action, out string standard) ? standard : found;
    }
}
