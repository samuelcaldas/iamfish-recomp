using System;

namespace IamFish.Audio
{
    /// <summary>The file sounds.json of scripts/wwise/convert_banks.py. Plain fields, as Unity's JsonUtility needs.</summary>
    [Serializable]
    public sealed class SoundData
    {
        public SoundEvent[] events = Array.Empty<SoundEvent>();
        public SoundNode[] nodes = Array.Empty<SoundNode>();
        public Attenuation[] attenuations = Array.Empty<Attenuation>();
        public Parameter[] parameters = Array.Empty<Parameter>();
        public DrivenSwitch[] drivenSwitches = Array.Empty<DrivenSwitch>();
        public Media[] media = Array.Empty<Media>();
    }

    [Serializable]
    public sealed class SoundEvent
    {
        public uint id;
        public string name = "";
        public SoundAction[] actions = Array.Empty<SoundAction>();
    }

    [Serializable]
    public sealed class SoundAction
    {
        public string kind = "";
        public uint target;
        public uint group;
        public bool onObject;
        public bool everything;
        public float delay;
        public float fade;
        public float probability = 100f;
        public float value;
        public bool offset;
        public uint[] except = Array.Empty<uint>();
    }

    [Serializable]
    public class CurveData
    {
        public bool decibel;
        public float[] x = Array.Empty<float>();
        public float[] y = Array.Empty<float>();
        public int[] shape = Array.Empty<int>();
    }

    [Serializable]
    public sealed class ParameterCurve : CurveData
    {
        public uint parameter;
        public string property = "";
        public bool multiply;
    }

    [Serializable]
    public sealed class BlendCurve : CurveData
    {
        public uint child;
        public uint parameter;
    }

    [Serializable]
    public sealed class StateLevels
    {
        public uint group;
        public uint state;
        public float volume;
        public float pitch;
        public float lowpass;
        public float highpass;
    }

    [Serializable]
    public sealed class Duck
    {
        public uint bus;
        public float volume;
        public float fadeOut;
        public float fadeIn;
    }

    /// <summary>One object of the sound tree. Which fields matter depends on the kind.</summary>
    [Serializable]
    public sealed class SoundNode
    {
        public uint id;
        public string kind = "";
        public uint parent;
        public uint bus;
        public uint media;
        public uint attenuation;
        public float volume;
        public float pitch;
        public float lowpass;
        public float highpass;
        public float[] volumeRange = Array.Empty<float>();
        public float[] pitchRange = Array.Empty<float>();
        public ParameterCurve[] curves = Array.Empty<ParameterCurve>();
        public StateLevels[] states = Array.Empty<StateLevels>();
        public Duck[] ducks = Array.Empty<Duck>();
        public bool ownPosition;
        public bool panned;
        public bool attenuated;
        public int limit;
        public bool keepOld;
        public bool wholeGame;
        public uint[] children = Array.Empty<uint>();
        public int[] weights = Array.Empty<int>();
        public bool sequence;
        public bool continuous;
        public int avoidRepeat;
        public int loop = 1;
        public int transition;
        public float transitionTime;
        public uint group;
        public bool usesState;
        public uint defaultCase;
        public uint[] cases = Array.Empty<uint>();
        public bool follows;
        public BlendCurve[] blends = Array.Empty<BlendCurve>();
        public int[] loops = Array.Empty<int>();
        public float entry;
        public float duration;
        public float playAt;
        public float trimBegin;
        public float trimEnd;
    }

    [Serializable]
    public sealed class Attenuation
    {
        public uint id;
        public CurveData volume = new CurveData();
        public CurveData lowpass = new CurveData();
        public CurveData highpass = new CurveData();
    }

    [Serializable]
    public sealed class Parameter
    {
        public uint id;
        public float value;
        public int ramp;
        public float up;
        public float down;
        public bool distance;
    }

    [Serializable]
    public sealed class DrivenSwitch
    {
        public uint group;
        public uint parameter;
        public float[] x = Array.Empty<float>();
        public uint[] cases = Array.Empty<uint>();
    }

    [Serializable]
    public sealed class Media
    {
        public uint id;
        public int channels;
        public float seconds;
    }
}
