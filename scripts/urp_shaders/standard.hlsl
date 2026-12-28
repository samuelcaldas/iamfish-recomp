float2 uv = i.uv * _UVs.xy + _UVs.zw;
uv += _Time.y * _autoUVOffsetSpeed * float2(_enableAutoUVOffsetU, _enableAutoUVOffsetV);
half3 base = SAMPLE_TEXTURE2D(_baseColour, sampler_baseColour, uv).rgb;
half3 weights = SAMPLE_TEXTURE2D(_tintMask, sampler_baseColour, uv).rgb;
half3 tint = weights.r * _tintR.rgb + weights.g * _tintG.rgb + weights.b * _tintB.rgb;
tint += saturate(1 - weights.r - weights.g - weights.b);
albedo = base * lerp(half3(1,1,1), tint, _UseBaseColourTintMask);
half4 packed = SAMPLE_TEXTURE2D(_mgoeMap, sampler_baseColour, uv);
metallic = packed.r * _metallicStrength;
smoothness = lerp(_glossMin, _glossMax, lerp(packed.g, packed.a, _enableIfMODGIsUsed));
occlusion = saturate(1 - (1 - lerp(packed.b, packed.g, _enableIfMODGIsUsed)) * _occlusionIntensity);
normalTS = UnpackNormalScale(SAMPLE_TEXTURE2D(_normalMap, sampler_baseColour, uv), _normalMapStrength);
half3 standalone = SAMPLE_TEXTURE2D(Texture2D_de65cdccc62040f28bf1363eefaf12cd, sampler_baseColour, uv).rgb;
half3 energy = lerp(packed.aaa * (1 - _enableIfMODGIsUsed), standalone, _enableIfStandAloneIsUsed);
// Original graph: intensity is EV100, converted to nits as 2^(EV - 3); albedo emission replaces the color.
half3 emissiveColour = _enableAlbedoEmission != 0 ? albedo : _emissiveColour.rgb;
float emissiveEV = _enableAlbedoEmission != 0 ? _albedoEmissionIntensity : _emissiveColourIntensity;
emission = _enableEmission != 0 ? energy * emissiveColour * (exp2(emissiveEV - 3) * REFERENCE_EXPOSURE) : 0;
