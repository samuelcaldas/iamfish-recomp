// Shared by the vertex bend and the pixel shimmer, as in the original graph.
float2 FoliageWind(float3 world) {
    float gust = lerp(_windGustMin, _windGustMax, max(0, sin(_Time.y * _windGustFrequency)));
    float angle = radians(_windDirection);
    float2 p = world.xz * _windScale - 0.5;
    float2 turned = float2(p.y * cos(angle) - p.x * sin(angle), p.x * cos(angle) + p.y * sin(angle)) + 0.5;
    float2 drift = _Time.y * float2(_windSpeedX, _windSpeedZ);
    float2 fine = UnpackNormal(SAMPLE_TEXTURE2D_LOD(_windMap, sampler_windMap, turned.yx + drift, 0)).xy;
    float2 broad = UnpackNormal(SAMPLE_TEXTURE2D_LOD(_windMap, sampler_windMap, turned + drift * 0.25, 0)).xy;
    return gust * (fine + broad) * (ENABLE_WIND != 0);
}
float3 RotateAround(float3 v, float3 axis, float angle) {
    return v * cos(angle) + cross(axis, v) * sin(angle) + axis * dot(axis, v) * (1 - cos(angle));
}
