half patchA = SAMPLE_TEXTURE2D(_baseColour, sampler_baseColour, i.uv.xy * Vector4_19E12CA5.xy + Vector4_19E12CA5.zw).r;
half patchB = SAMPLE_TEXTURE2D(_baseColour, sampler_baseColour, uv).r;
half overlay = patchA <= 0.5 ? 2 * patchA * patchB : 1 - 2 * (1 - patchA) * (1 - patchB);
half3 base = lerp(_baseColourA.rgb, _baseColourB.rgb, overlay);
half settled = SAMPLE_TEXTURE2D(DUST_MASK, sampler_baseColour, i.uv.xy * Vector4_21837265.xy + Vector4_21837265.zw).r;
half3 dust = Color_DFA3E27.rgb * SAMPLE_TEXTURE2D(DUST_COLOUR, sampler_baseColour, i.uv.xy).rgb;
if (Boolean_D132D61F != 0)
    base = lerp(base, dust, saturate(normalize(i.normal).y) * settled);
