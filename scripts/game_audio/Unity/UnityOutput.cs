using System.Collections.Generic;
using UnityEngine;

namespace IamFish.Audio
{
    /// <summary>Voices, listener and object positions for the player.</summary>
    public sealed class UnityOutput : ISoundOutput
    {
        private readonly Transform _root;
        private readonly ClipStore _clips = new ClipStore();
        private readonly List<UnityVoice> _voices = new List<UnityVoice>();
        private readonly Dictionary<ulong, GameObject> _objects = new Dictionary<ulong, GameObject>();
        private readonly Dictionary<ulong, Vector3> _places = new Dictionary<ulong, Vector3>();
        private readonly List<ulong> _gone = new List<ulong>();

        public UnityOutput(Transform root)
        {
            _root = root;
        }

        public int VoiceCount
        {
            get
            {
                int count = 0;
                foreach (UnityVoice voice in _voices) count += voice.Finished ? 0 : 1;
                return count;
            }
        }

        /// <summary>The first voices in use, one line each, for the probe.</summary>
        public string Describe(int most)
        {
            var lines = new List<string>();
            foreach (UnityVoice voice in _voices)
            {
                if (!voice.Finished && lines.Count < most) lines.Add("  " + voice.Describe());
            }
            return string.Join("\n", lines);
        }

        /// <summary>Remember which object an id belongs to.</summary>
        public void Track(ulong id, GameObject item)
        {
            if (item == null) return;
            _objects[id] = item;
            _places[id] = item.transform.position;
        }

        public ISoundVoice Open(uint media, ulong owner, bool loop, bool panned)
        {
            UnityVoice voice = _voices.Find(item => item.Finished);
            if (voice == null)
            {
                voice = new UnityVoice(_root, _clips);
                _voices.Add(voice);
            }
            voice.Open(media, owner, loop, panned);
            voice.Place(Position(owner));
            return voice;
        }

        public void Prepare(uint media) => _clips.Prepare(media);

        public float Distance(ulong owner) => _places.ContainsKey(owner) ? Vector3.Distance(Position(owner), _root.position) : 0f;

        /// <summary>An id that never had an object counts as alive: such sounds have no place.</summary>
        public bool Alive(ulong owner) => !_objects.TryGetValue(owner, out GameObject item) || item != null;

        public void Report(string message) => Debug.Log("[iamfish-audio] " + message);

        public void MoveListener(Transform ears) => _root.SetPositionAndRotation(ears.position, ears.rotation);

        public void Refresh()
        {
            foreach (UnityVoice voice in _voices)
            {
                if (voice.Finished) continue;
                voice.Place(Position(voice.Owner));
                voice.Refresh();
            }
        }

        /// <summary>Drop unused files and the ids of destroyed objects that make no sound. Returns those ids.</summary>
        public IReadOnlyList<ulong> Clean()
        {
            _clips.DropIdle();
            _gone.Clear();
            foreach (KeyValuePair<ulong, GameObject> pair in _objects)
            {
                if (pair.Value == null && !_voices.Exists(voice => !voice.Finished && voice.Owner == pair.Key)) _gone.Add(pair.Key);
            }
            foreach (ulong id in _gone)
            {
                _objects.Remove(id);
                _places.Remove(id);
            }
            return _gone;
        }

        private Vector3 Position(ulong owner)
        {
            if (_objects.TryGetValue(owner, out GameObject item) && item != null) _places[owner] = item.transform.position;
            return _places.TryGetValue(owner, out Vector3 place) ? place : _root.position;
        }
    }
}
