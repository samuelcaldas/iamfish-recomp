{
    float2 uv = i.uv * LAYERUVs.xy + LAYERUVs.zw;
    half4 base = SAMPLE_TEXTURE2D(LAYERBaseColour, sampler_lyr00BaseColour, uv);
    half4 mask = SAMPLE_TEXTURE2D(LAYERTintMask, sampler_lyr00BaseColour, uv);
    half4 packed = SAMPLE_TEXTURE2D(LAYERMGOE, sampler_lyr00BaseColour, uv);
    half3 n = UnpackNormalScale(SAMPLE_TEXTURE2D(LAYERNormalMap, sampler_lyr00BaseColour, uv), LAYERNormalStrength);
    half3 tint = mask.r * LAYERTintR.rgb + mask.g * LAYERTintG.rgb + mask.b * LAYERTintB.rgb;
    tint += saturate(1 - mask.r - mask.g - mask.b);
    half weight = saturate(WEIGHT);
    albedo = lerp(albedo, base.rgb * lerp(1, tint, LAYERUseAlbedoTintMask), weight);
    normalTS = lerp(normalTS, n, weight);
    metallic = lerp(metallic, packed.r * LAYERMetallicStrength, weight);
    smoothness = lerp(smoothness, lerp(LAYERGlossMin, LAYERGlossMax, packed.g), weight);
    occlusion = lerp(occlusion, packed.b, weight);
    emission = lerp(emission, packed.a * LAYEREmissionColour.rgb * (LAYEREmissiveColourIntensity * REFERENCE_EXPOSURE) * LAYEREnableEmission, weight);
}
