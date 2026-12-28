// [iamfish-switch-runtime] One pad frame read from iamfish_pad_read. Pure: no native calls, safe to test on a host.
namespace IAF.Switch
{
    public sealed class IamFishSwitchPadSnapshot
    {
        private readonly IamFishSwitchPadState _state;

        public IamFishSwitchPadSnapshot(IamFishSwitchPadState state)
        {
            _state = state;
        }

        public bool IsConnected => _state.Connected != 0;

        public bool IsDown(uint button)
        {
            return IsConnected && (_state.Buttons & button) != 0;
        }

        public float LeftX => IamFishSwitchStick.Normalize(_state.LeftX);

        public float LeftY => IamFishSwitchStick.Normalize(_state.LeftY);

        public float RightX => IamFishSwitchStick.Normalize(_state.RightX);

        public float RightY => IamFishSwitchStick.Normalize(_state.RightY);
    }
}
