float Hash(float2 p) { return frac(sin(dot(p, float2(12.9898, 78.233))) * 43758.5453); }
float ValueNoise(float2 p) {
    float2 cell = floor(p), t = smoothstep(0, 1, frac(p));
    return lerp(lerp(Hash(cell), Hash(cell + float2(1,0)), t.x), lerp(Hash(cell + float2(0,1)), Hash(cell + 1), t.x), t.y);
}
float SimpleNoise(float2 p) { return ValueNoise(p) * 0.125 + ValueNoise(p * 0.5) * 0.25 + ValueNoise(p * 0.25) * 0.5; }
