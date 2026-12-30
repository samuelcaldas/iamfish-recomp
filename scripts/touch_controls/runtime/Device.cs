using System;
using UnityEngine;

namespace IamFish.Touch
{
    /// <summary>On what the game runs.</summary>
    public static class Device
    {
        private const string Console = "Nintendo";

        /// <summary>True on Switch, which always has a controller and never a keyboard.</summary>
        public static bool IsConsole { get; } = SystemInfo.deviceModel.StartsWith(Console, StringComparison.Ordinal);
    }
}
