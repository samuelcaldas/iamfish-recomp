half4 packed = SAMPLE_TEXTURE2D_LOD(Texture2D_C456E22D, samplerTexture2D_C456E22D,
    (a.uv.xy + a.uv.zw + Vector4_A2A414ED.zw * _Time.y) * Vector4_A2A414ED.xy, 0);
a.position += (float3(packed.x * packed.w, packed.y, packed.x * packed.w) * 2 - 1) * (Vector1_39896c868b454c69a55211905410b5aa * 0.01);
