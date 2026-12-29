using System;
using System.Collections.Generic;
using UnityEngine;

namespace IamFish.Audio
{
    /// <summary>Runs the player once a frame and holds the ears of the game.</summary>
    [DefaultExecutionOrder(1000)]
    public sealed class SoundDriver : MonoBehaviour
    {
        private const string ProbeArgument = "-iamfish-audio-probe";
        private const float CleanSeconds = 5f;
        private const float LongestStep = 0.1f;
        private const int ProbeSamples = 1024;
        private const int ProbeVoices = 6;

        private UnityOutput _output;
        private float _untilClean = CleanSeconds;
        private float[] _probe;
        private float _peak;

        public SoundPlayer Player { get; private set; }

        /// <summary>Create the player, or return null when this build has no sound data.</summary>
        public static SoundDriver Create()
        {
            var text = Resources.Load<TextAsset>(ClipStore.Folder + "sounds");
            if (text == null)
            {
                Debug.LogWarning("[iamfish-audio] no sound data in this build, the game stays silent");
                return null;
            }
            var data = JsonUtility.FromJson<SoundData>(text.text);
            Resources.UnloadAsset(text);
            var holder = new GameObject("IamFishAudio");
            DontDestroyOnLoad(holder);
            holder.AddComponent<AudioListener>();
            var driver = holder.AddComponent<SoundDriver>();
            driver.Begin(data);
            Debug.Log($"[iamfish-audio] ready: {data.events.Length} events, {data.media.Length} sounds");
            return driver;
        }

        public void Track(ulong id, GameObject item) => _output.Track(id, item);

        private static Transform Ears()
        {
            foreach (AkAudioListener listener in AkAudioListener.DefaultListeners.ListenerList)
            {
                if (listener != null && listener.isActiveAndEnabled) return listener.transform;
            }
            return Camera.main != null ? Camera.main.transform : null;
        }

        private void Begin(SoundData data)
        {
            _output = new UnityOutput(transform);
            Player = new SoundPlayer(data, _output, new System.Random());
            if (Array.IndexOf(Environment.GetCommandLineArgs(), ProbeArgument) >= 0) _probe = new float[ProbeSamples];
        }

        private void LateUpdate()
        {
            Transform ears = Ears();
            if (ears != null) _output.MoveListener(ears);
            _output.Refresh();
            Player.Tick(Mathf.Min(Time.unscaledDeltaTime, LongestStep));
            Measure();
            _untilClean -= Time.unscaledDeltaTime;
            if (_untilClean <= 0f) Clean();
        }

        private void Clean()
        {
            _untilClean = CleanSeconds;
            IReadOnlyList<ulong> gone = _output.Clean();
            foreach (ulong id in gone) Player.Syncs.Forget(id);
            if (_probe == null) return;
            Debug.Log($"[iamfish-audio] peak {_peak:F4}, {Player.PlayingCount} events, {_output.VoiceCount} voices, "
                + $"listener {AudioListener.volume:F2}, clock {AudioSettings.dspTime:F1} s\n{_output.Describe(ProbeVoices)}");
            _peak = 0f;
        }

        /// <summary>With the probe argument, keep the loudest sample that left the mixer.</summary>
        private void Measure()
        {
            if (_probe == null) return;
            AudioListener.GetOutputData(_probe, 0);
            foreach (float sample in _probe) _peak = Mathf.Max(_peak, Mathf.Abs(sample));
        }
    }
}
