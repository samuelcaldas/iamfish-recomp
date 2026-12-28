float2 PARTUV = _PARTUnnormalisedCellUVs != 0 ? i.uv.xy * float2(_PARTNumberColumns, _PARTNumberRows) : i.uv.xy;
PARTUV = AtlasCell(PARTUV, _PARTEnableDynamicAtlas != 0 ? AtlasSeed(origin, _PARTSeedFrequency) : _PARTSeedFrequency, float2(_PARTNumberColumns, _PARTNumberRows));
half2 PARTMask = SAMPLE_TEXTURE2D(_PARTMGO, sampler_labelBaseColour, PARTUV).rg;
half3 PARTColour = SAMPLE_TEXTURE2D(_PARTBaseColour, sampler_labelBaseColour, PARTUV).rgb;
half3 PARTNormal = UnpackGraphNormal(SAMPLE_TEXTURE2D(_PARTNormalMap, sampler_labelBaseColour, PARTUV), _PARTNormalStrength);
half2 PARTGloss = half2(PARTMask.x * _PARTMetallicStrength, lerp(_PARTGlossMin, _PARTGlossMax, PARTMask.y));
