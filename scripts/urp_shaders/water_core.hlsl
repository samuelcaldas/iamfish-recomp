// Shared by every VFX water graph. HDRP composites the refracted scene in the shader:
// lerp(diffuse, scene * tint * (1 - F), 1 - opacity) + specular. The slab is 5 mm thick.
static half3 waterTint;
static float waterIor;

half Softened(float distance, float scale, float power) { return min(1, PositivePow(max(0, distance * scale), power)); }
half GroundShade(half up, float power) { return min(1, 2 * PositivePow(up * 0.5 + 0.5, power) + 0.1); }
half FoamLight(half base, half blend) {
    return blend >= 0.5 ? sqrt(base) * (2 * blend - 1) + 2 * base * (1 - blend)
                        : 2 * base * blend + base * base * (1 - 2 * blend);
}
half Overlay(half base, half blend) { return base <= 0.5 ? 2 * base * blend : 1 - 2 * (1 - base) * (1 - blend); }
half Threshold(half value) { return saturate((value - 0.2) * 10); }

// Colour alpha carries the opacity of the water body, cover the presence of water at this pixel.
void ShadeWater(half4 colour, half cover, half smoothness, float ior, half3 tint, half fill, half ground, inout SurfaceValues surface) {
    half opacity = saturate(colour.a);
    surface.albedo = colour.rgb;
    surface.alpha = saturate(opacity * cover);
    surface.smoothness = lerp(1, smoothness, cover);
    surface.occlusion = PositivePow(ground, 1.2846);
    waterIor = lerp(1, ior, cover);
    waterTint = lerp(lerp(1, tint, cover), 1, saturate(2 - opacity - 2 * fill));
}

// Only the sphere model bends the ray. Plane and thin leave along the view direction.
float3 ExitDirection(half3 normal, half3 view) {
    if (_RefractionModel != 2) return -view;
    float3 inside = refract(-view, normal, 1 / waterIor);
    float3 outward = SafeNormalize(-normal * 0.5 - inside * dot(-normal, inside));
    float3 leaving = refract(inside, outward, waterIor);
    return dot(leaving, leaving) > 0 ? leaving : -view;
}
half3 SceneThroughWater(Varyings i, half3 normal, half3 view) {
    float3 leaving = ExitDirection(normal, view);
    float3 forward = -UNITY_MATRIX_V[2].xyz;
    float reach = max(0, DepthBehind(i.pos, i.world)) / max(0.1, dot(leaving, forward));
    float4 clip = TransformWorldToHClip(i.world + leaving * reach);
    float4 screen = ComputeScreenPos(clip);
    float2 straight = GetNormalizedScreenSpaceUV(i.pos);
    float2 bent = saturate(screen.xy / max(0.0001, screen.w));
    float front = LinearEyeDepth(SampleSceneDepth(bent), _ZBufferParams) + TransformWorldToView(i.world).z;
    half facing = saturate(dot(normal, view));
    float path = _RefractionModel == 2 ? facing : 1 / max(0.05, facing);
    return SampleSceneColor(front > 0 ? bent : straight) * PositivePow(waterTint, path) * (0.96 * (1 - pow(1 - facing, 5)));
}
