float2 uv = ObjectUV(i.uv.xy, _UVs, float2(_enableAutoUVOffsetU, _enableAutoUVOffsetV), _autoUVOffsetSpeed, i.objectOffset);
half3 base = SAMPLE_TEXTURE2D(_baseColour, sampler_baseColour, uv).rgb;
half3 mask = _UseBaseColourTintMask != 0 ? SAMPLE_TEXTURE2D(_tintMask, sampler_baseColour, uv).rgb : half3(1,0,0);
surface.albedo = TintedAlbedo(base, half4(mask, 0), _tintR, _tintG, _tintB, 0);
half4 packed = SAMPLE_TEXTURE2D(_mgoeMap, sampler_baseColour, uv);
half3 masks = _enableIfMODGIsUsed != 0 ? packed.rag : packed.rgb; // metal, gloss, occlusion
surface.metallic = masks.r * _metallicStrength;
surface.smoothness = lerp(_glossMin, _glossMax, masks.g);
surface.occlusion = PositivePow(masks.b, _occlusionIntensity);
surface.normalTS = UnpackGraphNormal(SAMPLE_TEXTURE2D(_normalMap, sampler_baseColour, uv), _normalMapStrength);
