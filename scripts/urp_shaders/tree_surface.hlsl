surface.albedo = SAMPLE_TEXTURE2D(Texture2D_8ED1370B, samplerTexture2D_8ED1370B, i.uv.xy).rgb * Color_12311D30.rgb;
surface.smoothness = Vector1_9AA82EBD;
surface.occlusion = 1;
surface.normalTS = half3(0, 0, 1);
surface.emission = (1 - saturate(dot(normalize(i.normal), view))) * Color_D2DF4BAA.rgb * REFERENCE_EXPOSURE;
surface.transmittance = _Transmittance.rgb;
