using System;
using UnityEngine;

namespace IamFish.Audio
{
    /// <summary>One audio source with its filters. Waits for its file, then starts at the right place in time.</summary>
    public sealed class UnityVoice : ISoundVoice
    {
        /// <summary>Room for sounds that the original plays louder than full scale, as a factor.</summary>
        private const float Headroom = 0.5f;

        private const float FastestRate = 3f;
        private const float FilterFloor = 0.5f;
        private const double ScheduleMargin = 0.05;
        private const double LateLimit = 0.03;
        private const float LongClipSeconds = 10f;

        private readonly AudioSource _source;
        private readonly ClipStore _clips;
        private AudioLowPassFilter _lowpass;
        private AudioHighPassFilter _highpass;
        private uint _media;
        private double _startAt;
        private bool _wanted;
        private bool _started;
        private bool _paused;

        public UnityVoice(Transform parent, ClipStore clips)
        {
            var holder = new GameObject("IamFishVoice");
            holder.transform.SetParent(parent, false);
            _source = holder.AddComponent<AudioSource>();
            _source.playOnAwake = false;
            _source.dopplerLevel = 0f;
            _source.rolloffMode = AudioRolloffMode.Custom;
            _source.SetCustomCurve(AudioSourceCurveType.CustomRolloff, AnimationCurve.Constant(0f, 1f, 1f));
            _clips = clips;
        }

        public bool Finished { get; private set; } = true;

        public ulong Owner { get; private set; }

        public void Open(uint media, ulong owner, bool loop, bool panned)
        {
            _media = media;
            Owner = owner;
            Finished = false;
            _wanted = _started = _paused = false;
            _clips.Hold(media);
            _source.loop = loop;
            _source.spatialBlend = panned ? 1f : 0f;
        }

        public void Start(float delay)
        {
            _wanted = true;
            _startAt = AudioSettings.dspTime + delay;
            Refresh();
        }

        public void Apply(float gain, Levels levels)
        {
            if (Finished) return;
            _source.volume = Mathf.Clamp01(gain * Headroom);
            _source.pitch = Mathf.Clamp(levels.Rate, 0.01f, FastestRate);
            SetLowpass(levels.Lowpass);
            SetHighpass(levels.Highpass);
        }

        public void Pause(bool paused)
        {
            if (Finished || _paused == paused) return;
            _paused = paused;
            if (!_started) return;
            if (paused) _source.Pause();
            else _source.UnPause();
        }

        public void Stop()
        {
            if (Finished) return;
            _source.Stop();
            _source.clip = null;
            _clips.Release(_media);
            Finished = true;
        }

        /// <summary>One line about this voice for the probe.</summary>
        public string Describe()
        {
            AudioClip clip = _source.clip;
            string file = clip == null ? _clips.Describe(_media) : $"{clip.loadState} at {_source.time:F1}/{clip.length:F1} s";
            return $"{_media}: {file}, volume {_source.volume:F3}, pitch {_source.pitch:F2}, playing {_source.isPlaying}, "
                + $"virtual {_source.isVirtual}, wanted {_wanted}, paused {_paused}";
        }

        public void Place(Vector3 position) => _source.transform.position = position;

        /// <summary>Once a frame: start when the file is there, notice the end.</summary>
        public void Refresh()
        {
            if (Finished || !_wanted || _paused) return;
            if (_started)
            {
                if (!_source.isPlaying && AudioSettings.dspTime > _startAt) Stop();
                return;
            }
            AudioClip clip = _clips.Ready(_media);
            if (clip != null) Begin(clip);
            else if (_clips.Failed(_media)) Stop();
        }

        /// <summary>Long sounds that load late skip the time they missed, so that tracks of one song stay together.</summary>
        private void Begin(AudioClip clip)
        {
            _source.clip = clip;
            double late = AudioSettings.dspTime - _startAt;
            if (late > LateLimit && clip.length > LongClipSeconds)
            {
                double target = AudioSettings.dspTime + ScheduleMargin;
                _source.timeSamples = (int)((target - _startAt) * clip.frequency) % clip.samples;
                _startAt = target;
            }
            else
            {
                _source.timeSamples = 0;
                _startAt = Math.Max(_startAt, AudioSettings.dspTime);
            }
            _source.PlayScheduled(_startAt);
            _started = true;
        }

        private void SetLowpass(float strength)
        {
            bool needed = strength > FilterFloor;
            if (needed && _lowpass == null) _lowpass = _source.gameObject.AddComponent<AudioLowPassFilter>();
            if (_lowpass == null) return;
            _lowpass.enabled = needed;
            if (needed) _lowpass.cutoffFrequency = FilterScale.Lowpass(strength);
        }

        private void SetHighpass(float strength)
        {
            bool needed = strength > FilterFloor;
            if (needed && _highpass == null) _highpass = _source.gameObject.AddComponent<AudioHighPassFilter>();
            if (_highpass == null) return;
            _highpass.enabled = needed;
            if (needed) _highpass.cutoffFrequency = FilterScale.Highpass(strength);
        }
    }

    /// <summary>Wwise gives filters from 0 to 100. The exact table is not public, so this is a close even scale.</summary>
    public static class FilterScale
    {
        private const float Top = 20000f;
        private const float LowpassEnd = 200f;
        private const float HighpassStart = 20f;
        private const float HighpassEnd = 8000f;

        public static float Lowpass(float strength) => Top * Mathf.Pow(LowpassEnd / Top, Mathf.Clamp01(strength / 100f));

        public static float Highpass(float strength) => HighpassStart * Mathf.Pow(HighpassEnd / HighpassStart, Mathf.Clamp01(strength / 100f));
    }
}
