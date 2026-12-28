{
    float2 enabled = float2(LAYEREnableAutoUVOffsetU, LAYEREnableAutoUVOffsetV);
    float2 uv = ObjectUV(i.uv.xy, LAYERUVs, enabled, LAYERAutoUVOffsetSpeed, i.objectOffset);
    float2 maskUV = LAYERTintMaskUseUV2 != 0 ? i.uv.zw : i.uv.xy;
    maskUV = LAYERTintMaskEnableCustomUVControls != 0
        ? ObjectUV(maskUV, LAYERTintMaskCustomUVs, float2(LAYERTintMaskEnableAUTOU, LAYERTintMaskEnableAUTOV), LAYERTintMaskAUTOSpeed, i.objectOffset)
        : ObjectUV(maskUV, LAYERUVs, enabled, LAYERAutoUVOffsetSpeed, i.objectOffset);
    half3 base = SAMPLE_TEXTURE2D(LAYERBaseColour, sampler_lyr00BaseColour, uv).rgb;
    half4 mask = SAMPLE_TEXTURE2D(LAYERTintMask, sampler_lyr00BaseColour, maskUV);
    mask = LAYERUseAlbedoTintMask != 0 ? half4(mask.rgb, mask.a * (LAYERTintMaskEnableChanA != 0)) : half4(1,0,0,0);
    half4 packed = SAMPLE_TEXTURE2D(LAYERMGOE, sampler_lyr00BaseColour, uv);
    half3 layerAlbedo = TintedAlbedo(base, mask, LAYERTintR, LAYERTintG, LAYERTintB, LAYERTintA);
    half3 layerNormal = UnpackGraphNormal(SAMPLE_TEXTURE2D(LAYERNormalMap, sampler_lyr00BaseColour, uv), LAYERNormalStrength);
    half3 glow = packed.a * (LAYEREnableAlbedoEmission != 0 ? layerAlbedo : LAYEREmissionColour.rgb);
    float glowEV = LAYEREnableAlbedoEmission != 0 ? LAYERAlbedoEmissionIntensity : LAYEREmissiveColourIntensity;
    half3 layerEmission = LAYEREnableEmission != 0 ? GraphEmission(glow, glowEV) : 0;
    half weight = WEIGHT;
    surface.albedo = lerp(surface.albedo, layerAlbedo, weight);
    surface.normalTS = lerp(surface.normalTS, layerNormal, weight);
    surface.metallic = lerp(surface.metallic, packed.r * LAYERMetallicStrength, weight);
    surface.smoothness = lerp(surface.smoothness, lerp(LAYERGlossMin, LAYERGlossMax, packed.g), weight);
    surface.occlusion = lerp(surface.occlusion, packed.b, weight);
    surface.emission = lerp(surface.emission, layerEmission, weight);
}
