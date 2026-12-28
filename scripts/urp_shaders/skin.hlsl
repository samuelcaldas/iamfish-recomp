half4 base = SAMPLE_TEXTURE2D(_baseColourMap, sampler_baseColourMap, i.uv.xy);
half3 mask = _useBaseColourTintMask != 0 ? SAMPLE_TEXTURE2D(_baseColourTintMask, sampler_baseColourMap, i.uv.xy).rgb : half3(1,0,0);
half3 skin = TintedAlbedo(base.rgb, half4(mask, 0), _tintR, _tintG, _tintB, 0);
half4 packedNormal = SAMPLE_TEXTURE2D(_normalMap, sampler_baseColourMap, i.uv.xy);
half3 utility = SAMPLE_TEXTURE2D(_utilityMask, sampler_baseColourMap, i.uv.xy).rgb; // fuzz, gloss, occlusion
half3 fuzzNormal = NormalizeNormalPerPixel(TransformTangentToWorld(UnpackGraphNormal(packedNormal, _peachFuzzNormalStrength), frame));
half fuzz = PositivePow(1 - saturate(dot(fuzzNormal, view)), _peachFuzzIntensity) * _peachFuzzOpacity * utility.r;
surface.albedo = lerp(skin, _peachFuzzColour.rgb, fuzz);
surface.smoothness = lerp(_glossMin, _glossMax, utility.g);
surface.occlusion = PositivePow(utility.b, _occlusionIntensity) * _occlusionOpacity;
surface.normalTS = UnpackGraphNormal(packedNormal, _normalStrength);
