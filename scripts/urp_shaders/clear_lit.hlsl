// HDRP/Lit with a transparent surface. "Preserve specular" adds reflections in full, whatever the opacity.
float2 uv = i.uv.xy * _BaseMap_ST.xy + _BaseMap_ST.zw;
half4 base = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, uv) * _BaseColor;
surface.albedo = base.rgb;
surface.metallic = _Metallic;
surface.smoothness = _Smoothness;
surface.occlusion = 1;
#ifdef _METALLICSPECGLOSSMAP
half4 mask = SAMPLE_TEXTURE2D(_MetallicGlossMap, sampler_BaseMap, uv); // metal, occlusion, detail, gloss
surface.metallic = mask.r;
surface.smoothness = lerp(_SmoothnessRemapMin, _SmoothnessRemapMax, mask.a);
surface.occlusion = lerp(_AORemapMin, _AORemapMax, mask.g);
#endif
surface.normalTS = UnpackNormalScale(SAMPLE_TEXTURE2D(_BumpMap, sampler_BaseMap, uv), _BumpScale);
surface.emission = 0;
bool preserveSpecular = _EnableBlendModePreserveSpecularLighting != 0;
surface.transmittance = base.a; // real opacity, for the composition after lighting
surface.alpha = preserveSpecular ? base.a : 1;
half3 coatNormal = NormalizeNormalPerPixel(TransformTangentToWorld(half3(0, 0, 1), frame));
half coatFresnel = 0.04 + 0.96 * Pow4(1 - saturate(dot(coatNormal, view))) * (1 - saturate(dot(coatNormal, view)));
surface.emission = GlossyEnvironmentReflection(reflect(-view, coatNormal), 0.01, surface.occlusion) * coatFresnel * _CoatMask;
