using System.Collections.Generic;
using UnityEngine;

namespace IamFish.Audio
{
    /// <summary>Loads sound files when they are needed and drops them after a while.</summary>
    public sealed class ClipStore
    {
        public const string Folder = "iamfish_audio/";
        private const float KeepSeconds = 30f;

        private readonly Dictionary<uint, Entry> _entries = new Dictionary<uint, Entry>();
        private readonly List<uint> _idle = new List<uint>();

        /// <summary>The clip when it can play, null while it loads.</summary>
        public AudioClip Ready(uint media)
        {
            Entry entry = Obtain(media);
            AudioClip clip = entry.Request.isDone ? entry.Request.asset as AudioClip : null;
            if (clip == null) return null;
            // Clips that load in the background do not start by themselves.
            if (clip.loadState == AudioDataLoadState.Unloaded) clip.LoadAudioData();
            return clip.loadState == AudioDataLoadState.Loaded ? clip : null;
        }

        /// <summary>How far the file is, for the probe.</summary>
        public string Describe(uint media)
        {
            Entry entry = Obtain(media);
            if (!entry.Request.isDone) return $"request at {entry.Request.progress:P0}";
            var clip = entry.Request.asset as AudioClip;
            return clip == null ? "no file" : $"data {clip.loadState}";
        }

        public bool Failed(uint media)
        {
            Entry entry = Obtain(media);
            if (!entry.Request.isDone) return false;
            var clip = entry.Request.asset as AudioClip;
            return clip == null || clip.loadState == AudioDataLoadState.Failed;
        }

        public void Hold(uint media) => Obtain(media).Users++;

        public void Release(uint media) => Obtain(media).Users--;

        /// <summary>Start loading. The clip stays for a while even if nobody plays it.</summary>
        public void Prepare(uint media) => Obtain(media);

        public void DropIdle()
        {
            _idle.Clear();
            foreach (KeyValuePair<uint, Entry> pair in _entries)
            {
                if (pair.Value.Users > 0) pair.Value.LastUse = Time.unscaledTime;
                if (pair.Value.Request.isDone && Time.unscaledTime - pair.Value.LastUse > KeepSeconds) _idle.Add(pair.Key);
            }
            foreach (uint media in _idle) Drop(media);
        }

        private void Drop(uint media)
        {
            Object asset = _entries[media].Request.asset;
            _entries.Remove(media);
            if (asset != null) Resources.UnloadAsset(asset);
        }

        private Entry Obtain(uint media)
        {
            if (!_entries.TryGetValue(media, out Entry entry))
            {
                entry = new Entry(Resources.LoadAsync<AudioClip>(Folder + media));
                _entries[media] = entry;
            }
            entry.LastUse = Time.unscaledTime;
            return entry;
        }

        private sealed class Entry
        {
            public Entry(ResourceRequest request)
            {
                Request = request;
            }

            public ResourceRequest Request { get; }

            public int Users { get; set; }

            public float LastUse { get; set; }
        }
    }
}
