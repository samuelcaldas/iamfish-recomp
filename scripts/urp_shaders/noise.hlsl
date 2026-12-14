float2 shift = _Time.y * _GBCNMAutoUVOffsetSpeed * float2(_GBCNMEnableAutoUVOffsetU, _GBCNMAutoUVOffsetV);
half3 noiseRGB;
noiseRGB.r = SAMPLE_TEXTURE2D(_globalBaseColourNoiseMap, sampler_lyr00BaseColour, i.uv * _GBCNMRUVs.xy + _GBCNMRUVs.zw + shift).r;
noiseRGB.g = SAMPLE_TEXTURE2D(_globalBaseColourNoiseMap, sampler_lyr00BaseColour, i.uv * _GBCNMGUVs.xy + _GBCNMGUVs.zw + shift).g;
noiseRGB.b = SAMPLE_TEXTURE2D(_globalBaseColourNoiseMap, sampler_lyr00BaseColour, i.uv * _GBCNMBUVs.xy + _GBCNMBUVs.zw + shift).b;
albedo *= lerp(half3(1,1,1), noiseRGB, _GBCNMIntensity);
