// Distance to the opaque scene behind the fragment, in metres.
float DepthBehind(float4 pos, float3 world) {
    float scene = LinearEyeDepth(SampleSceneDepth(GetNormalizedScreenSpaceUV(pos)), _ZBufferParams);
    return scene + TransformWorldToView(world).z;
}
