// [iamfish-switch-runtime] Mirror of IamFishPadState in switch/source/game/game_bridge.h. Keep the field order and size (24 bytes).
using System.Runtime.InteropServices;

namespace IAF.Switch
{
    [StructLayout(LayoutKind.Sequential)]
    public struct IamFishSwitchPadState
    {
        public uint Buttons;
        public int LeftX;
        public int LeftY;
        public int RightX;
        public int RightY;
        public byte Connected;
        public byte Layout;
        public byte Reserved0;
        public byte Reserved1;
    }
}
