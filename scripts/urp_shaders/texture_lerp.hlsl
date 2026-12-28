half3 first = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, i.uv.xy).rgb;
half3 second = SAMPLE_TEXTURE2D(_BaseColorMapB, sampler_BaseMap, i.uv.xy).rgb;
half4 mask = SAMPLE_TEXTURE2D(_MetallicGlossMap, sampler_BaseMap, i.uv.xy); // metal, -, -, gloss
surface.albedo = lerp(first, second, saturate(_BaseTextureLerp)) * _BaseColor.rgb;
surface.metallic = mask.r;
surface.occlusion = SAMPLE_TEXTURE2D(_OcclusionMap, sampler_BaseMap, i.uv.xy).g;
surface.smoothness = mask.a * _Smoothness;
// The original feeds this plain RGB texture to the lighting without unpacking it.
surface.normalTS = SAMPLE_TEXTURE2D(_BumpMap, sampler_BaseMap, i.uv.xy).rgb;
