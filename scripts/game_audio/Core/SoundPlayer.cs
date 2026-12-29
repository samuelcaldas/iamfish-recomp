using System;
using System.Collections.Generic;

namespace IamFish.Audio
{
    /// <summary>Does what the game asks of Wwise: events, states and parameters.</summary>
    public sealed class SoundPlayer
    {
        private const float ShortestFade = 0.02f;
        private const float OrphanFade = 0.3f;

        private readonly SoundMap _map;
        private readonly ISoundOutput _output;
        private readonly Mixer _mixer;
        private readonly Picker _picker;
        private readonly RunnerFactory _factory;
        private readonly List<Playing> _playing = new List<Playing>();
        private readonly List<Pending> _pending = new List<Pending>();
        private readonly HashSet<uint> _reported = new HashSet<uint>();
        private readonly HashSet<uint> _buses = new HashSet<uint>();
        private uint _lastId;

        public SoundPlayer(SoundData data, ISoundOutput output, Random random)
        {
            _output = output;
            _map = new SoundMap(data);
            Syncs = new GameSyncs(data, output.Distance);
            _mixer = new Mixer(_map, Syncs, output.Distance);
            _picker = new Picker(random);
            _factory = new RunnerFactory(_map, Syncs, _mixer, _picker, output);
        }

        public GameSyncs Syncs { get; }

        /// <summary>Events that sound now.</summary>
        public int PlayingCount => _playing.Count;

        /// <summary>Run an event for an object. Returns the number to stop it with, or 0 for an unknown event.</summary>
        public uint Post(uint eventId, ulong owner, string name = null)
        {
            SoundEvent item = _map.Event(eventId);
            if (item == null)
            {
                if (_reported.Add(eventId)) _output.Report($"unknown sound event {name ?? eventId.ToString()}");
                return 0u;
            }
            uint playingId = ++_lastId;
            foreach (SoundAction action in item.actions) Plan(action, owner, playingId);
            return playingId;
        }

        public void Stop(uint playingId, float seconds)
        {
            _pending.RemoveAll(item => item.PlayingId == playingId);
            foreach (Playing item in _playing)
            {
                if (item.Id == playingId) item.FadeOut(Math.Max(seconds, ShortestFade));
            }
        }

        public void StopAll(ulong owner)
        {
            foreach (Playing item in _playing)
            {
                if (owner == GameSyncs.Everywhere || item.Owner == owner) item.FadeOut(ShortestFade);
            }
        }

        public void Tick(float seconds)
        {
            Syncs.Tick(seconds);
            _mixer.Tick(seconds);
            RunPending(seconds);
            _buses.Clear();
            _factory.CollectBuses(_buses);
            _mixer.Duck(_buses);
            foreach (Playing item in _playing)
            {
                if (item.Endless && !_output.Alive(item.Owner)) item.FadeOut(OrphanFade);
                item.Tick(seconds);
            }
            _playing.RemoveAll(item => item.Finished);
        }

        private void Plan(SoundAction action, ulong owner, uint playingId)
        {
            if (action.probability < 100f && _picker.Between(0f, 100f) >= action.probability) return;
            var item = new Pending(action, owner, playingId);
            if (item.Wait <= 0f) Run(item);
            else _pending.Add(item);
        }

        private void RunPending(float seconds)
        {
            foreach (Pending item in _pending) item.Wait -= seconds;
            List<Pending> due = _pending.FindAll(item => item.Wait <= 0f);
            _pending.RemoveAll(item => item.Wait <= 0f);
            foreach (Pending item in due) Run(item);
        }

        private void Run(Pending item)
        {
            SoundAction action = item.Action;
            float fade = action.fade / 1000f;
            ulong scope = action.onObject ? item.Owner : GameSyncs.Everywhere;
            switch (action.kind)
            {
                case "play": Play(item, fade); return;
                case "stop": Affect(action, scope, playing => playing.FadeOut(Math.Max(fade, ShortestFade))); return;
                case "pause": Affect(action, scope, playing => playing.Pause(Math.Max(fade, ShortestFade))); return;
                case "resume": Affect(action, scope, playing => playing.Resume(fade)); return;
                case "state": Syncs.SetState(action.group, action.target); return;
                case "parameter": SetParameter(action, scope, fade); return;
                case "event": Post(action.target, item.Owner); return;
                case "volume": _mixer.SetVolume(action.target, action.value, action.offset, fade); return;
                case "resetVolume": _mixer.SetVolume(action.target, 0f, false, fade); return;
                case "lowpass": _mixer.SetLowpass(action.target, action.value, action.offset, fade); return;
            }
        }

        private void Play(Pending item, float fade)
        {
            Runner runner = _factory.Create(item.Action.target, item.Owner);
            if (runner == null) return;
            var playing = new Playing(item.PlayingId, item.Owner, item.Action.target, runner);
            playing.Start(fade);
            if (!playing.Finished) _playing.Add(playing);
        }

        private void SetParameter(SoundAction action, ulong scope, float fade)
        {
            float value = action.offset ? Syncs.Value(action.target, scope) + action.value : action.value;
            Syncs.SetValue(action.target, value, scope, fade);
        }

        private void Affect(SoundAction action, ulong scope, Action<Playing> work)
        {
            foreach (Playing playing in _playing)
            {
                if (scope != GameSyncs.Everywhere && playing.Owner != scope) continue;
                if (!action.everything && !_map.Contains(playing.Node, action.target)) continue;
                if (Array.Exists(action.except, id => _map.Contains(playing.Node, id))) continue;
                work(playing);
            }
        }

        private sealed class Pending
        {
            public Pending(SoundAction action, ulong owner, uint playingId)
            {
                Action = action;
                Owner = owner;
                PlayingId = playingId;
                Wait = action.delay / 1000f;
            }

            public SoundAction Action { get; }

            public ulong Owner { get; }

            public uint PlayingId { get; }

            public float Wait { get; set; }
        }
    }
}
