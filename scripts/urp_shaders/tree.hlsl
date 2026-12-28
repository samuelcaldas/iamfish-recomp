float2 GradientDirection(float2 p) {
    p = fmod(p, 289);
    float x = fmod((34 * p.x + 1) * p.x, 289) + p.y;
    x = frac(fmod((34 * x + 1) * x, 289) / 41) * 2 - 1;
    return normalize(float2(x - floor(x + 0.5), abs(x) - 0.5));
}
float GradientNoise(float2 uv) {
    float2 cell = floor(uv), local = frac(uv);
    float a = dot(GradientDirection(cell), local);
    float b = dot(GradientDirection(cell + float2(0, 1)), local - float2(0, 1));
    float c = dot(GradientDirection(cell + float2(1, 0)), local - float2(1, 0));
    float d = dot(GradientDirection(cell + 1), local - 1);
    float2 fade = local * local * local * (local * (local * 6 - 15) + 10);
    return lerp(lerp(a, b, fade.y), lerp(c, d, fade.y), fade.x) + 0.5;
}
