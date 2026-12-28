half3 mirror = SAMPLE_TEXTURECUBE_LOD(_cubemap, sampler_cubemap, reflect(-view, normalize(i.normal)), 0).rgb;
mirror = lerp(Luminance(mirror).xxx, mirror, _cubemapSaturation) * _cubemapIntensity;
float3 eye = normalize(mul(frame, view));
float2 slope = eye.xy / (eye.z + 0.42);
float netScale = _parallaxScale * _parallaxScaleRatioNetCurtain;
float2 nearShift = slope * (_parallaxReferenceHeight * _parallaxScale - _parallaxScale * 0.5);
float2 farShift = slope * (_parallaxReferenceHeight * netScale - netScale * 0.5);
// WINDOW
surface.albedo = saturate(mirror * _cubemapTint.rgb + room);
surface.occlusion = 1;
surface.normalTS = half3(0, 0, 1);
