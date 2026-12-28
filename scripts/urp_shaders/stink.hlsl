float2 drift = _Time.y * PANNING.xy * 0.1;
float2 seed = dot(ObjectOrigin().xy + 2, ObjectOrigin().yz + 2) + i.uv;
half warp = SAMPLE_TEXTURE2D_LOD(SMOKE, samplerSMOKE, i.uv * WARPTILING.xy + _Time.y * WARPPANNING.xy * 0.1, 0).r;
half low = SAMPLE_TEXTURE2D_LOD(SMOKE, samplerSMOKE, lerp(seed * TILING.xy * 0.5 + drift, warp, WARPING * 0.1), 0).b;
half high = SAMPLE_TEXTURE2D_LOD(SMOKE, samplerSMOKE, lerp(seed * TILING.xy + drift, warp, WARPING * 0.1), 0).b;
half smoke = low <= 0.5 ? 2 * low * high : 1 - 2 * (1 - low) * (1 - high);
smoke = saturate(lerp(REMAP.x, REMAP.y, smoke)) * (1 - i.color.g);
shown = half4(COLOUR.rgb, saturate(smoke * saturate(DepthBehind(i.pos, i.world) + 1 - SOFTNESS) * COLOUR.a));
