using System;

namespace IamFish.Audio
{
    /// <summary>Plays one sound file with the levels of its place in the tree.</summary>
    public sealed class FileRunner : Runner
    {
        private const float StateSeconds = 0.15f;

        private readonly SoundNode _node;
        private readonly RunnerFactory _factory;
        private readonly float _length;
        private ISoundVoice _voice;
        private Levels _states;
        private float _volumeOffset;
        private float _pitchOffset;
        private float _elapsed;

        public FileRunner(SoundNode node, ulong owner, RunnerFactory factory)
        {
            _node = node;
            Owner = owner;
            _factory = factory;
            float seconds = factory.Map.Media(node.media)?.seconds ?? 0f;
            _length = node.loop == 0 ? float.PositiveInfinity : (seconds + (node.trimEnd - node.trimBegin) / 1000f) * node.loop;
        }

        public ulong Owner { get; }

        public uint Id => _node.id;

        public override bool Finished => _voice == null || _voice.Finished;

        public override float Remaining => Finished ? 0f : _length - _elapsed;

        public override void Start(float delay)
        {
            if (!_factory.Admit(this)) return;
            RollOffsets();
            SoundNode placement = _factory.Map.Placement(_node.id);
            _voice = _factory.Output.Open(_node.media, Owner, _node.loop != 1, placement.panned);
            if (_voice == null) return;
            float wait = delay + _node.playAt / 1000f;
            _elapsed = -wait;
            _states = _factory.Mixer.States(_node.id);
            Tick(0f, 1f);
            _voice.Start(wait);
        }

        public override void Tick(float seconds, float gain)
        {
            if (Finished) return;
            Levels levels = _factory.Mixer.Compute(_node.id, Owner);
            SmoothStates(seconds);
            Add(ref levels);
            _elapsed += seconds * levels.Rate;
            if (_elapsed >= _length && _node.trimEnd < 0f || _elapsed >= _length && _node.loop > 1)
            {
                Stop();
                return;
            }
            _voice.Apply(gain * SoundMath.ToGain(levels.Volume), levels);
        }

        public override void Pause(bool paused) => _voice?.Pause(paused);

        public override void Stop()
        {
            _voice?.Stop();
            _voice = null;
        }

        private void Add(ref Levels levels)
        {
            levels.Volume += _states.Volume + _volumeOffset;
            levels.Pitch += _states.Pitch + _pitchOffset;
            levels.Lowpass += _states.Lowpass;
            levels.Highpass += _states.Highpass;
        }

        private void RollOffsets()
        {
            foreach (SoundNode node in _factory.Map.Path(_node.id))
            {
                if (node.volumeRange.Length == 2) _volumeOffset += _factory.Picker.Between(node.volumeRange[0], node.volumeRange[1]);
                if (node.pitchRange.Length == 2) _pitchOffset += _factory.Picker.Between(node.pitchRange[0], node.pitchRange[1]);
            }
        }

        private void SmoothStates(float seconds)
        {
            Levels target = _factory.Mixer.States(_node.id);
            float part = Math.Min(1f, seconds / StateSeconds);
            _states.Volume += (target.Volume - _states.Volume) * part;
            _states.Pitch += (target.Pitch - _states.Pitch) * part;
            _states.Lowpass += (target.Lowpass - _states.Lowpass) * part;
            _states.Highpass += (target.Highpass - _states.Highpass) * part;
        }
    }
}
