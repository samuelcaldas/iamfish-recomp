float Hash(float2 p) { return frac(sin(dot(p, float2(12.9898, 78.233))) * 43758.5453); }
float ValueNoise(float2 p) {
    float2 cell = floor(p), t = smoothstep(0, 1, frac(p));
    return lerp(lerp(Hash(cell), Hash(cell + float2(1,0)), t.x), lerp(Hash(cell + float2(0,1)), Hash(cell + 1), t.x), t.y);
}
float3 Wobbled(float2 uv, float3 normal) {
    float3 phase = ((_sineDirToggle != 0 ? uv.x : uv.y) - _sineSpeed.xyz * _Time.y) * _sineFreq.xyz;
    float noise = ValueNoise(phase.xy * 5) * 0.125 + ValueNoise(phase.xy * 2.5) * 0.25 + ValueNoise(phase.xy * 1.25) * 0.5;
    float3 wave = sin(phase * 3.14) - (noise * 2 - 1) * _sineNoiseStr;
    return lerp(wave, normal * (wave * 0.5 + 0.5), _sineNormalInfluence.xyz) * _sineStr.xyz * 0.01;
}
