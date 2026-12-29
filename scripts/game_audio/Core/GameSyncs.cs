using System.Collections.Generic;

namespace IamFish.Audio
{
    /// <summary>What the game told the sound: states, switches and parameters.</summary>
    public sealed class GameSyncs
    {
        /// <summary>Scope of a value that belongs to no object.</summary>
        public const ulong Everywhere = ulong.MaxValue;

        private const int RampSpeed = 1;
        private const int RampTime = 2;

        private readonly Dictionary<uint, uint> _states = new Dictionary<uint, uint>();
        private readonly Dictionary<(uint, ulong), uint> _switches = new Dictionary<(uint, ulong), uint>();
        private readonly Dictionary<(uint, ulong), Ramp> _values = new Dictionary<(uint, ulong), Ramp>();
        private readonly Dictionary<uint, Parameter> _parameters = new Dictionary<uint, Parameter>();
        private readonly Dictionary<uint, DrivenSwitch> _driven = new Dictionary<uint, DrivenSwitch>();
        private readonly System.Func<ulong, float> _distance;

        public GameSyncs(SoundData data, System.Func<ulong, float> distance)
        {
            _distance = distance;
            foreach (Parameter parameter in data.parameters) _parameters[parameter.id] = parameter;
            foreach (DrivenSwitch driven in data.drivenSwitches) _driven[driven.group] = driven;
        }

        public void SetState(uint group, uint state) => _states[group] = state;

        public uint State(uint group) => _states.TryGetValue(group, out uint state) ? state : 0u;

        public void SetSwitch(uint group, uint value, ulong owner) => _switches[(group, owner)] = value;

        /// <summary>Current switch of an object, or 0 when nothing chose one.</summary>
        public uint Switch(uint group, ulong owner)
        {
            if (_driven.TryGetValue(group, out DrivenSwitch driven)) return Case(driven, Value(driven.parameter, owner));
            return _switches.TryGetValue((group, owner), out uint value) ? value : 0u;
        }

        /// <summary>Set a parameter for one object, or everywhere. A time in seconds replaces the parameter's own ramp.</summary>
        public void SetValue(uint id, float value, ulong owner, float seconds = 0f)
        {
            if (!_values.TryGetValue((id, owner), out Ramp ramp))
            {
                ramp = new Ramp(Value(id, owner));
                _values[(id, owner)] = ramp;
            }
            Move(ramp, id, value, seconds);
        }

        public float Value(uint id, ulong owner)
        {
            _parameters.TryGetValue(id, out Parameter parameter);
            if (parameter != null && parameter.distance) return _distance(owner);
            if (_values.TryGetValue((id, owner), out Ramp own)) return own.Value;
            if (_values.TryGetValue((id, Everywhere), out Ramp shared)) return shared.Value;
            return parameter?.value ?? 0f;
        }

        public void Tick(float seconds)
        {
            foreach (Ramp ramp in _values.Values) ramp.Tick(seconds);
        }

        /// <summary>Drop the values of an object that no longer exists.</summary>
        public void Forget(ulong owner)
        {
            foreach ((uint, ulong) key in KeysOf(_values.Keys, owner)) _values.Remove(key);
            foreach ((uint, ulong) key in KeysOf(_switches.Keys, owner)) _switches.Remove(key);
        }

        private static List<(uint, ulong)> KeysOf(IEnumerable<(uint, ulong)> keys, ulong owner)
        {
            var found = new List<(uint, ulong)>();
            foreach ((uint, ulong) key in keys)
            {
                if (key.Item2 == owner) found.Add(key);
            }
            return found;
        }

        private void Move(Ramp ramp, uint id, float value, float seconds)
        {
            _parameters.TryGetValue(id, out Parameter parameter);
            float limit = parameter == null ? 0f : value > ramp.Value ? parameter.up : parameter.down;
            if (seconds > 0f || limit <= 0f) ramp.MoveTo(value, seconds);
            else if (parameter.ramp == RampSpeed) ramp.MoveAtSpeed(value, limit);
            else ramp.MoveTo(value, parameter.ramp == RampTime ? limit : 0f);
        }

        private static uint Case(DrivenSwitch driven, float value)
        {
            int index = 0;
            while (index + 1 < driven.x.Length && driven.x[index + 1] <= value) index++;
            return driven.cases.Length > index ? driven.cases[index] : 0u;
        }
    }
}
