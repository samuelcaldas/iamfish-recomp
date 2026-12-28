// Each copy picks its atlas cell from its position.
float Chance(float seed) { return frac(sin(dot(seed.xx, float2(12.9898, 78.233))) * 43758.5453); }
float2 AtlasCell(float2 uv, float seed, float2 cells) {
    float2 cell = ceil(float2(Chance(seed), Chance(seed + 3)) * (cells + 0.9) - 0.9);
    return (uv + cell) / cells;
}
float AtlasSeed(float3 origin, float frequency) { return dot(ceil(origin * frequency), 1); }
float3 ObjectOrigin() { return float3(UNITY_MATRIX_M._m03, UNITY_MATRIX_M._m13, UNITY_MATRIX_M._m23); }
