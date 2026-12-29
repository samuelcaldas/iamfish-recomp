using System;
using System.Collections.Generic;

namespace IamFish.Audio
{
    /// <summary>Adds up the levels of a sound from its node, parents, buses, states, parameters and distance.</summary>
    public sealed class Mixer
    {
        private readonly SoundMap _map;
        private readonly GameSyncs _syncs;
        private readonly Func<ulong, float> _distance;
        private readonly Dictionary<uint, Ramp> _volumes = new Dictionary<uint, Ramp>();
        private readonly Dictionary<uint, Ramp> _lowpasses = new Dictionary<uint, Ramp>();
        private readonly Dictionary<uint, Ramp> _ducks = new Dictionary<uint, Ramp>();

        public Mixer(SoundMap map, GameSyncs syncs, Func<ulong, float> distance)
        {
            _map = map;
            _syncs = syncs;
            _distance = distance;
        }

        public void SetVolume(uint node, float value, bool offset, float seconds) => Move(_volumes, node, value, offset, seconds);

        public void SetLowpass(uint node, float value, bool offset, float seconds) => Move(_lowpasses, node, value, offset, seconds);

        /// <summary>Quieten the listed buses while others sound. sounding holds the ids of the buses in use.</summary>
        public void Duck(ISet<uint> sounding)
        {
            foreach (SoundNode source in _map.Duckers)
            {
                bool active = sounding.Contains(source.id);
                foreach (Duck duck in source.ducks) MoveDuck(duck, active);
            }
        }

        public void Tick(float seconds)
        {
            foreach (Ramp ramp in _volumes.Values) ramp.Tick(seconds);
            foreach (Ramp ramp in _lowpasses.Values) ramp.Tick(seconds);
            foreach (Ramp ramp in _ducks.Values) ramp.Tick(seconds);
        }

        /// <summary>Everything except states, which the caller smooths.</summary>
        public Levels Compute(uint id, ulong owner)
        {
            var levels = new Levels { Speed = 1f };
            foreach (SoundNode node in _map.Path(id)) AddNode(ref levels, node, owner);
            AddDistance(ref levels, id, owner);
            return levels;
        }

        public Levels States(uint id)
        {
            var levels = new Levels { Speed = 1f };
            foreach (SoundNode node in _map.Path(id))
            {
                foreach (StateLevels state in node.states)
                {
                    if (_syncs.State(state.group) == state.state) AddState(ref levels, state);
                }
            }
            return levels;
        }

        private static void AddState(ref Levels levels, StateLevels state)
        {
            levels.Volume += state.volume;
            levels.Pitch += state.pitch;
            levels.Lowpass += state.lowpass;
            levels.Highpass += state.highpass;
        }

        private void AddNode(ref Levels levels, SoundNode node, ulong owner)
        {
            levels.Volume += node.volume + Read(_volumes, node.id) + Read(_ducks, node.id);
            levels.Pitch += node.pitch;
            levels.Lowpass += node.lowpass + Read(_lowpasses, node.id);
            levels.Highpass += node.highpass;
            foreach (ParameterCurve curve in node.curves)
            {
                if (SoundMath.HasPoints(curve)) AddCurve(ref levels, curve, SoundMath.Evaluate(curve, _syncs.Value(curve.parameter, owner)));
            }
        }

        private static void AddCurve(ref Levels levels, ParameterCurve curve, float value)
        {
            switch (curve.property)
            {
                case "volume": levels.Volume += value; return;
                case "pitch": levels.Pitch += value; return;
                case "lowpass": levels.Lowpass += value; return;
                case "highpass": levels.Highpass += value; return;
                case "speed": levels.Speed *= value; return;
            }
        }

        private void AddDistance(ref Levels levels, uint id, ulong owner)
        {
            Attenuation loss = _map.Loss(_map.Placement(id));
            if (loss == null) return;
            float distance = _distance(owner);
            if (SoundMath.HasPoints(loss.volume)) levels.Volume += SoundMath.Evaluate(loss.volume, distance);
            if (SoundMath.HasPoints(loss.lowpass)) levels.Lowpass += SoundMath.Evaluate(loss.lowpass, distance);
            if (SoundMath.HasPoints(loss.highpass)) levels.Highpass += SoundMath.Evaluate(loss.highpass, distance);
        }

        private void MoveDuck(Duck duck, bool active)
        {
            float target = active ? duck.volume : 0f;
            Ramp ramp = Obtain(_ducks, duck.bus);
            if (ramp.Target != target) ramp.MoveTo(target, (active ? duck.fadeOut : duck.fadeIn) / 1000f);
        }

        private static void Move(Dictionary<uint, Ramp> ramps, uint node, float value, bool offset, float seconds)
        {
            Ramp ramp = Obtain(ramps, node);
            ramp.MoveTo(offset ? ramp.Target + value : value, seconds);
        }

        private static Ramp Obtain(Dictionary<uint, Ramp> ramps, uint id)
        {
            if (!ramps.TryGetValue(id, out Ramp ramp)) ramps[id] = ramp = new Ramp(0f);
            return ramp;
        }

        private static float Read(Dictionary<uint, Ramp> ramps, uint id) => ramps.TryGetValue(id, out Ramp ramp) ? ramp.Value : 0f;
    }
}
