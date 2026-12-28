// One shell shows the stomach wall above the acid line, the other only the acid.
half submerged = i.world.y <= _AcidHeight ? 1 : 0;
clip(submerged + (_IsBack != 0 ? 1 : 0) - 0.1);
half4 wall = _IsBack != 0 ? SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, i.uv.xy) * _BaseColor : 0;
half4 colour = lerp(wall, _AcidColor, submerged);
surface.albedo = colour.rgb;
surface.alpha = _Surface != 0 ? colour.a : 1;
surface.smoothness = _Smoothness;
surface.occlusion = 1;
half3 bumps = SAMPLE_TEXTURE2D(_BumpMap, sampler_BaseMap, i.uv.xy).rgb;
surface.normalTS = half3(bumps.xy * _NormalStrength, lerp(1, bumps.z, saturate(_NormalStrength)));
