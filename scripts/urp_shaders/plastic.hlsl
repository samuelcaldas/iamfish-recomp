surface.albedo = _BaseColor.rgb;
surface.metallic = _Metallic;
surface.smoothness = _Smoothness;
surface.occlusion = 1;
surface.normalTS = UnpackGraphNormal(SAMPLE_TEXTURE2D(_BumpMap, sampler_BumpMap, i.uv.xy), _NormalScale);
surface.alpha = _BaseColor.a;
