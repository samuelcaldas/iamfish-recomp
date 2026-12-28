half3 pulses = ceil(sin(float3(_Time.y * _flickerAnimPhaseFrequency, (_Time.y + 0.5) * 6, (_Time.y + 0.8) * 50)));
float2 cell = ceil(i.uv.xy);
half chance = SAMPLE_TEXTURE2D(FLICKER, samplerFLICKER, cell + _Time.y + 0.2).b
    * SAMPLE_TEXTURE2D(FLICKER, samplerFLICKER, cell * float2(0.4, 1) - (_Time.y + 0.5) * 0.8).r;
half lit = saturate(pulses.x + lerp(pulses.y, pulses.z, chance * saturate(pulses.y + pulses.z)));
float strength = exp2(lerp(_emissiveMultiplierMin, _emissiveMultiplierMax, lit) * _emissiveColourIntensity - 3);
surface.albedo = _baseColour.rgb;
surface.emission = _emissiveColour.rgb * (strength * (1 + (REFERENCE_EXPOSURE - 1) * _emissiveColourExposureWeight));
surface.smoothness = _gloss;
surface.occlusion = 1;
surface.normalTS = half3(0, 0, 1);
