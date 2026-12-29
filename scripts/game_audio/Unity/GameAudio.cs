using UnityEngine;

namespace IamFish.Audio
{
    /// <summary>Answers the calls that the game sends to Wwise. The Wwise stub forwards to this class.</summary>
    public static class GameAudio
    {
        private const int Success = 1;
        private const int Fail = 2;

        private static SoundDriver _driver;
        private static bool _absent;

        public static void Track(ulong id, GameObject item)
        {
            if (Ready()) _driver.Track(id, item);
        }

        public static uint Id(string name) => SoundMath.Hash(name);

        public static uint Post(uint eventId, ulong owner) => Ready() ? _driver.Player.Post(eventId, owner) : 0u;

        public static uint Post(string name, ulong owner) => Ready() ? _driver.Player.Post(Id(name), owner, name) : 0u;

        public static void StopPlaying(uint playingId, int milliseconds = 0)
        {
            if (Ready()) _driver.Player.Stop(playingId, milliseconds / 1000f);
        }

        public static void StopAll(ulong owner = GameSyncs.Everywhere)
        {
            if (Ready()) _driver.Player.StopAll(owner);
        }

        public static int SetValue(string name, float value, ulong owner = GameSyncs.Everywhere, int milliseconds = 0) =>
            SetValue(Id(name), value, owner, milliseconds);

        public static int SetValue(uint id, float value, ulong owner = GameSyncs.Everywhere, int milliseconds = 0)
        {
            if (!Ready()) return Fail;
            _driver.Player.Syncs.SetValue(id, value, owner, milliseconds / 1000f);
            return Success;
        }

        public static int SetState(string group, string state) => SetState(Id(group), Id(state));

        public static int SetState(uint group, uint state)
        {
            if (!Ready()) return Fail;
            _driver.Player.Syncs.SetState(group, state);
            return Success;
        }

        public static int SetSwitch(string group, string value, ulong owner) => SetSwitch(Id(group), Id(value), owner);

        public static int SetSwitch(uint group, uint value, ulong owner)
        {
            if (!Ready()) return Fail;
            _driver.Player.Syncs.SetSwitch(group, value, owner);
            return Success;
        }

        private static bool Ready()
        {
            if (_driver != null) return true;
            if (_absent || !Application.isPlaying) return false;
            _driver = SoundDriver.Create();
            _absent = _driver == null;
            return !_absent;
        }
    }
}
