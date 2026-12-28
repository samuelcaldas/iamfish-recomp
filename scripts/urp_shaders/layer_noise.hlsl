float2 noiseEnabled = float2(_GBCNMEnableAutoUVOffsetU, _GBCNMAutoUVOffsetV);
half noiseR = SAMPLE_TEXTURE2D(_globalBaseColourNoiseMap, sampler_lyr00BaseColour, ObjectUV(i.uv.xy, _GBCNMRUVs, noiseEnabled, _GBCNMAutoUVOffsetSpeed * 0.5, i.objectOffset)).r;
half noiseG = SAMPLE_TEXTURE2D(_globalBaseColourNoiseMap, sampler_lyr00BaseColour, ObjectUV(i.uv.xy, _GBCNMGUVs, noiseEnabled, _GBCNMAutoUVOffsetSpeed * 0.7, i.objectOffset)).r;
half noiseB = SAMPLE_TEXTURE2D(_globalBaseColourNoiseMap, sampler_lyr00BaseColour, ObjectUV(i.uv.xy, _GBCNMBUVs, noiseEnabled, _GBCNMAutoUVOffsetSpeed, i.objectOffset)).r;
surface.albedo = saturate(surface.albedo * (1 - lerp(noiseR, noiseG, noiseB) * _GBCNMIntensity));
