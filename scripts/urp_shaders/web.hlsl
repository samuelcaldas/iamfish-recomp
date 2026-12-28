float3 origin = float3(length(UNITY_MATRIX_M._m00_m10_m20), length(UNITY_MATRIX_M._m01_m11_m21), 0);
half web = SAMPLE_TEXTURE2D(_webMap, sampler_webMap, (i.uv.xy * _webMapUVs.xy + _webMapUVs.zw) * origin.xy).r;
surface.albedo = web * _webColour.rgb * _webBrightness;
surface.alpha = saturate(web * (i.color.g + _alphaModFloodErode));
surface.smoothness = _gloss;
surface.occlusion = 1;
surface.normalTS = half3(0, 0, 1);
