#if defined(LIGHTMAP_ON)
#define SAMPLE_VERTEX_SH half3(0,0,0)
#else
#define SAMPLE_VERTEX_SH i.vertexSH
#endif
// ComputeTransmittanceDisney without the tint. Thickness and scattering distance in millimetres.
half3 Transmittance(float thickness, half3 scattering) {
    half3 depth = thickness / scattering;
    return 0.25 * exp(-depth) + 0.75 * exp(-depth / 3);
}
// HDRP thin-object transmission: wrapped light from behind, with SSS_WRAP_LIGHT = cos(75 deg).
half3 ThroughLight(Light light, half3 normal) {
    half wrapped = saturate((dot(-normal, light.direction) + 0.2588) / (1.2588 * 1.2588));
    return light.color * (light.distanceAttenuation * light.shadowAttenuation * wrapped);
}
half3 TransmittedLight(InputData data, half3 vertexSH, half3 transmittance, half3 albedo) {
    half3 through = ThroughLight(GetMainLight(data.shadowCoord, data.positionWS, data.shadowMask), data.normalWS);
    #if defined(_ADDITIONAL_LIGHTS)
    uint count = GetAdditionalLightsCount();
    for (uint index = 0u; index < count; ++index)
        through += ThroughLight(GetAdditionalLight(index, data.positionWS, data.shadowMask), data.normalWS);
    #endif
    #if !defined(LIGHTMAP_ON)
    through += SampleSHPixel(vertexSH, -data.normalWS) * lerp(1, _IamFishIndirect.x, _IamFishIndirect.w);
    #endif
    return through * transmittance * albedo;
}
