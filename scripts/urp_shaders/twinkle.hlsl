float phase = frac(i.objectOffset * _twinkleOffsetFrequency) + _Time.y * _twinkleSpeed;
phase = frac(phase + SAMPLE_TEXTURE2D(NOISE, samplerNOISE, i.uv).r);
float ev = _emissionIntensity;
if (_enableTwinkle != 0)
    ev *= lerp(_emissionIntensityMultiplierMin, _emissionIntensityMultiplierMax, abs(phase * 2 - 1));
shown.rgb = _baseColour.rgb + _emissiveColour.rgb * exp2(ev - 3) * (1 - _emissionExposureWeight);
emitted = _emissiveColour.rgb * (exp2(ev - 3) * _emissionExposureWeight * REFERENCE_EXPOSURE);
