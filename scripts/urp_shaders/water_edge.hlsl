// Fades both ends of the sheet along U, broken up by the edge texture, then thins it with panning noise.
half EdgeRamp(float from, float u) {
    return smoothstep(0, 1, saturate((from - u) / max(0.0001, min(1 - from, _EdgeDistort))));
}
half SheetPresence(float2 uv) {
    float3 origin = float3(UNITY_MATRIX_M._m03, UNITY_MATRIX_M._m13, UNITY_MATRIX_M._m23) + 2;
    half ends = EdgeRamp(saturate(_EdgeOffset + 1), uv.x) * (1 - EdgeRamp(saturate(_EdgeOffset), uv.x));
    float2 edgeUV = float2(uv.x, uv.y + 0.66 * dot(origin.xy, origin.yz)) * _EdgeTiling.xy;
    ends = saturate(ends + ends * SAMPLE_TEXTURE2D_LOD(_EdgeDistortTex, sampler_EdgeDistortTex, edgeUV, 0).r);
    float2 noiseUV = uv * Vector2_41e3c221d28f49f8b578b8bb55883738.xy + _Time.y * _ClipNoisePanning.xy;
    half fine = SAMPLE_TEXTURE2D_LOD(_EdgeDistortTex, sampler_EdgeDistortTex, noiseUV, 0).g;
    half coarse = SAMPLE_TEXTURE2D_LOD(_EdgeDistortTex, sampler_EdgeDistortTex, noiseUV * 0.5, 0).g;
    return ends * min(1, max(_ClipNoiseMin, lerp(_ClipNoiseMin, _ClipNoiseMax, Overlay(coarse, fine))));
}
