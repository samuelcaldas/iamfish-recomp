using System;
using System.Collections.Generic;
using System.Linq;

namespace IamFish.Settings
{
    /// <summary>The frame rates that a display can really show. A frame stays for a whole number of display refreshes, so on
    /// a display of 120 Hz a limit of 90 gives 120 as well. Of such equal choices only the nearest is offered.</summary>
    public static class FrameRates
    {
        public const int Default = 30;

        private static readonly int[] Known = { Default, 60, 90, 120 };

        /// <summary>The choices for a display, from slow to fast. Never empty: 30 and 60 are always there.</summary>
        public static int[] For(int refreshRate)
        {
            int refresh = Math.Max(refreshRate, 60);
            return Known.Where(rate => rate <= refresh + 1)
                .GroupBy(rate => Refreshes(rate, refresh))
                .Select(equal => equal.OrderBy(rate => Math.Abs(rate - (float)refresh / equal.Key)).First())
                .OrderBy(rate => rate)
                .ToArray();
        }

        /// <summary>The offered rate that takes the place of a wanted one: the fastest that is not faster.</summary>
        public static int Nearest(int wanted, IReadOnlyList<int> offered) =>
            offered.Where(rate => rate <= wanted).DefaultIfEmpty(offered[0]).Max();

        private static int Refreshes(int rate, int refresh) =>
            Math.Max(1, (int)Math.Round((double)refresh / rate, MidpointRounding.AwayFromZero));
    }
}
