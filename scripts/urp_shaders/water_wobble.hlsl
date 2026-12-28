float3 Wobbled(float2 uv, float3 normal) {
    float3 phase = ((_sineDirToggle != 0 ? uv.x : uv.y) - _sineSpeed.xyz * _Time.y) * _sineFreq.xyz;
    float noise = SimpleNoise(phase.xy * 5);
    float3 wave = sin(phase * 3.14) - (noise * 2 - 1) * _sineNoiseStr;
    return lerp(wave, normal * (wave * 0.5 + 0.5), _sineNormalInfluence.xyz) * _sineStr.xyz * 0.01;
}
