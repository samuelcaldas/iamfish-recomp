// [iamfish-switch-runtime] DllImport bindings for the game module's C ABI. Only compiled into shim builds.
#if IAMFISH_SWITCH_SHIM
using System.Runtime.InteropServices;

namespace IAF.Switch
{
    internal static class IamFishSwitchNative
    {
        private const string LIBRARY = "__Internal";

        [DllImport(LIBRARY)]
        internal static extern int iamfish_pad_read(int player, out IamFishSwitchPadState state);

        [DllImport(LIBRARY)]
        internal static extern int iamfish_pad_rumble(int player, float ampLow, float ampHigh);

        [DllImport(LIBRARY)]
        internal static extern int iamfish_save_read(string name, byte[] buffer, UIntPtr capacity);

        [DllImport(LIBRARY)]
        internal static extern int iamfish_save_write(string name, byte[] data, UIntPtr length);

        [DllImport(LIBRARY)]
        internal static extern int iamfish_save_exists(string name);

        [DllImport(LIBRARY)]
        internal static extern int iamfish_save_remove(string name);
    }
}
#endif
