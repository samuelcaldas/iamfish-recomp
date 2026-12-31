using System;
using System.Linq;
using IamFish.Settings;

internal static class Checks
{
    private static int _failed;

    private static void Same(string what, string wanted, string found)
    {
        if (wanted == found) return;
        _failed++;
        Console.WriteLine($"FAILED {what}: wanted {wanted}, found {found}");
    }

    private static string List(int refresh) => string.Join(",", FrameRates.For(refresh));

    private static int Main()
    {
        Same("60 Hz", "30,60", List(60));
        Same("59 Hz", "30,60", List(59));
        Same("unknown", "30,60", List(0));
        Same("90 Hz", "30,60,90", List(90));
        Same("120 Hz: 90 would give 120", "30,60,120", List(120));
        Same("144 Hz: 90 would give 72", "30,60,120", List(144));
        Same("120 stored, 60 Hz", "60", FrameRates.Nearest(120, FrameRates.For(60)).ToString());
        Same("90 stored, 120 Hz", "60", FrameRates.Nearest(90, FrameRates.For(120)).ToString());
        Same("nonsense stored", "30", FrameRates.Nearest(0, FrameRates.For(60)).ToString());
        Same("default is offered", "True", FrameRates.For(60).Contains(FrameRates.Default).ToString());
        return _failed;
    }
}
