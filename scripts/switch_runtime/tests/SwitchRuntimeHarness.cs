// Host harness for the Switch runtime C# files. Compiled with csc -langversion:8.0 and run with dotnet.
// Covers the pure mapping and the disk save store; the native store needs the Horizon shim and is not run here.
using System;
using System.IO;
using IAF.Switch;

internal static class SwitchRuntimeHarness
{
    private static int _checks;
    private static int _failures;

    private static void Check(bool condition, string label)
    {
        _checks++;
        if (condition)
        {
            return;
        }
        _failures++;
        Console.WriteLine("FAIL: " + label);
    }

    private static void CheckStickMapping()
    {
        Check(IamFishSwitchStick.Normalize(0) == 0f, "centre is zero");
        Check(IamFishSwitchStick.Normalize(4000) == 0f, "inside deadzone is zero");
        Check(IamFishSwitchStick.Normalize(-4000) == 0f, "negative inside deadzone is zero");
        Check(Math.Abs(IamFishSwitchStick.Normalize(IamFishSwitchStick.RAW_LIMIT) - 1f) < 1e-6f, "full right is 1");
        Check(Math.Abs(IamFishSwitchStick.Normalize(-IamFishSwitchStick.RAW_LIMIT) + 1f) < 1e-6f, "full left is -1");
        Check(Math.Abs(IamFishSwitchStick.Normalize(int.MaxValue) - 1f) < 1e-6f, "overflow clamps to 1");
        Check(Math.Abs(IamFishSwitchStick.Normalize(int.MinValue) + 1f) < 1e-6f, "underflow clamps to -1");
        float half = IamFishSwitchStick.Normalize(IamFishSwitchStick.RAW_LIMIT / 2);
        Check(half > 0.40f && half < 0.43f, "half deflection rescaled past deadzone");
    }

    private static void CheckSnapshot()
    {
        IamFishSwitchPadState state = new IamFishSwitchPadState { Buttons = 1u << 3, Connected = 1, LeftX = 32767 };
        IamFishSwitchPadSnapshot pad = new IamFishSwitchPadSnapshot(state);
        Check(pad.IsConnected, "connected flag read");
        Check(pad.IsDown(1u << 3), "button bit read");
        Check(!pad.IsDown(1u << 0), "other button bit clear");
        Check(Math.Abs(pad.LeftX - 1f) < 1e-6f, "left stick X mapped");
        Check(pad.RightX == 0f, "untouched stick is zero");

        IamFishSwitchPadState off = new IamFishSwitchPadState { Buttons = 0xFFFFFFFFu, Connected = 0 };
        Check(!new IamFishSwitchPadSnapshot(off).IsDown(1u << 3), "disconnected pad reports no buttons");
    }

    private static void CheckDiskStore(string root)
    {
        IamFishDiskSaveStore store = new IamFishDiskSaveStore();
        string path = Path.Combine(root, "_SaveData_0.sav");
        Check(!store.Exists(path), "missing save does not exist");
        store.WriteAllText(path, "{\"k\":\"v\"}");
        Check(store.Exists(path), "written save exists");
        Check(store.ReadAllText(path) == "{\"k\":\"v\"}", "round trip text");
        store.Delete(path);
        Check(!store.Exists(path), "deleted save is gone");
        store.Delete(path);
        Check(!store.Exists(path), "deleting a missing save is not an error");
    }

    private static void CheckFacade(string root)
    {
        string path = Path.Combine(root, "facade.sav");
        IamFishSwitchFiles.WriteAllText(path, "facade");
        Check(IamFishSwitchFiles.Exists(path), "facade write then exists");
        Check(IamFishSwitchFiles.ReadAllText(path) == "facade", "facade read");
        IamFishSwitchFiles.Delete(path);
        Check(!IamFishSwitchFiles.Exists(path), "facade delete");
    }

    private static int Main(string[] args)
    {
        string root = args.Length > 0 ? args[0] : Path.Combine(Path.GetTempPath(), "iamfish-switch-harness");
        Directory.CreateDirectory(root);
        CheckStickMapping();
        CheckSnapshot();
        CheckDiskStore(root);
        CheckFacade(root);
        Console.WriteLine($"switch runtime checks: {_checks}, failures: {_failures}");
        return _failures == 0 ? 0 : 1;
    }
}
