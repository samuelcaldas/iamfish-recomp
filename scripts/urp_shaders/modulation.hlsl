float2 modUV = i.uv * LAYERVBMMUVs.xy + LAYERVBMMUVs.zw;
modUV += _Time.y * LAYERVBMMAutoOffsetSpeed * float2(LAYERVBMMEnableAutoUVOffsetU, LAYERVBMMEnableAutoUVOffsetV);
half4 modMask = SAMPLE_TEXTURE2D(LAYERVBMM, sampler_lyr00BaseColour, modUV);
half adjustment = lerp(modMask.r, modMask.g, LAYERVBMMChannelROrG);
adjustment = lerp(adjustment, modMask.b, LAYERVBMMChannelRGOrB);
adjustment = lerp(adjustment, modMask.a, LAYERVBMMChannelRGBOrA);
adjustment = lerp(adjustment, 1 - adjustment, LAYERVBMMInvert);
half weight = saturate((WEIGHT * adjustment - 0.5) * CONTRAST + 0.5);
