shown = SAMPLE_TEXTURE2D(_UnlitColorMap, sampler_UnlitColorMap, i.uv * _UnlitColorMap_ST.xy + _UnlitColorMap_ST.zw) * _UnlitColor;
// The migration stored emissive * (1 - w + w * E). Only the weighted share follows exposure.
float3 emissive = _EmissionColor.rgb / (1 + (REFERENCE_EXPOSURE - 1) * _EmissiveExposureWeight);
shown.rgb += emissive * (1 - _EmissiveExposureWeight);
emitted = emissive * (_EmissiveExposureWeight * REFERENCE_EXPOSURE);
