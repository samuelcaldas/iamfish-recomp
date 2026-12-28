// The script sends colour, simulated height and normals per vehicle. The volume is cut at the waves.
surface.albedo = _Color.rgb;
surface.smoothness = _Smoothness;
surface.occlusion = 1;
surface.alpha = _Color.a;
surface.normalTS = half3(0, 0, 1);
float2 waveUV = WaveUV(i.world);
if (_VehicleTop != 0) {
    half3 wave = SAMPLE_TEXTURE2D(_WaterNormals, sampler_WaterNormals, waveUV).xyz;
    surface.normalTS = TransformWorldToTangent(dot(wave, view) < 0 ? -wave : wave, frame);
} else {
    float middle = TransformObjectToWorld(_FluidBoundsOffset.xyz).y;
    float height = SAMPLE_TEXTURE2D_LOD(_WaterHeight, sampler_WaterHeight, waveUV, 0).r;
    clip(middle + (height * 2 - 1) * _FluidExtents.y - i.world.y);
}
