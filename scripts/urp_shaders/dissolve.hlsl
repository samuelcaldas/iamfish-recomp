float DissolveHash(float2 p) { return frac(sin(dot(p, float2(12.9898, 78.233))) * 43758.5453); }
float DissolveOctave(float2 p) {
    float2 cell = floor(p), blend = frac(p);
    blend = blend * blend * (3 - 2 * blend);
    float lower = lerp(DissolveHash(cell), DissolveHash(cell + float2(1,0)), blend.x);
    float upper = lerp(DissolveHash(cell + float2(0,1)), DissolveHash(cell + 1), blend.x);
    return lerp(lower, upper, blend.y);
}
float DissolveNoise(float2 uv) {
    return DissolveOctave(uv * 30) * 0.125 + DissolveOctave(uv * 15) * 0.25 + DissolveOctave(uv * 7.5) * 0.5;
}
