using System;
using UnityEngine;
using UnityEngine.Rendering;

namespace IamFish.Rendering
{
    public enum IamFishFogColorMode { ConstantColor = 0, SkyColor = 1 }

    [Serializable]
    public sealed class IamFishFogColorParameter : VolumeParameter<IamFishFogColorMode>
    {
        public IamFishFogColorParameter(IamFishFogColorMode value, bool overrideState = false)
            : base(value, overrideState) { }
    }

    [Serializable, VolumeComponentMenu("I Am Fish/Experimental Height Fog")]
    public sealed class IamFishHeightFog : VolumeComponent
    {
        public BoolParameter enabled = new BoolParameter(false);
        public IamFishFogColorParameter colorMode = new IamFishFogColorParameter(IamFishFogColorMode.SkyColor);
        public ColorParameter color = new ColorParameter(Color.grey, true, false, true);
        public ColorParameter tint = new ColorParameter(Color.white, true, false, true);
        public MinFloatParameter maxFogDistance = new MinFloatParameter(5000f, 0f);
        public ClampedFloatParameter mipFogMaxMip = new ClampedFloatParameter(0.5f, 0f, 1f);
        public MinFloatParameter mipFogNear = new MinFloatParameter(0f, 0f);
        public MinFloatParameter mipFogFar = new MinFloatParameter(1000f, 0f);
        public FloatParameter baseHeight = new FloatParameter(0f);
        public FloatParameter maximumHeight = new FloatParameter(50f);
        public MinFloatParameter meanFreePath = new MinFloatParameter(400f, 1f);
        public BoolParameter enableVolumetricFog = new BoolParameter(false);
        public ColorParameter albedo = new ColorParameter(Color.white);
        public ClampedFloatParameter globalLightProbeDimmer = new ClampedFloatParameter(1f, 0f, 1f);
        public MinFloatParameter depthExtent = new MinFloatParameter(64f, 0.1f);
        public ClampedFloatParameter anisotropy = new ClampedFloatParameter(0f, -1f, 1f);
        public ClampedFloatParameter sliceDistributionUniformity = new ClampedFloatParameter(0.75f, 0f, 1f);
    }
}
