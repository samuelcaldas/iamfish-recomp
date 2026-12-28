if (ENABLE_WIND != 0) {
    float3 world = TransformObjectToWorld(a.position);
    float3 bent = a.position;
    bent.xz += FoliageWind(world) * _windIntensity;
    float2 noiseUV = world.xz * _windNoiseScale + _Time.y * _windNoiseFrequency;
    float noise = UnpackNormal(SAMPLE_TEXTURE2D_LOD(_windMap, sampler_windMap, noiseUV, 0)).x;
    bent = RotateAround(bent, SafeNormalize(world), noise * _windNoiseIntensity);
    a.position = lerp(a.position, bent, a.color.g);
}
