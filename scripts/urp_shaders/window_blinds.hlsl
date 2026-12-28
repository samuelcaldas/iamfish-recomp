float place = UNITY_MATRIX_M._m03 + UNITY_MATRIX_M._m13 - UNITY_MATRIX_M._m23;
half3 net = SAMPLE_TEXTURE2D(_curtainUtilityMap, sampler_curtainUtilityMap, i.uv.xy + place * Vector1_435F6109 + nearShift).a * _netCurtainColour.rgb;
float descent = Chance(ceil(place * _blindsOffsetSpeed)) * _blindsMaxDescent;
half3 blind = SAMPLE_TEXTURE2D(_curtainUtilityMap, sampler_curtainUtilityMap, float2(i.uv.x, i.uv.y - descent) + farShift).rgb;
half3 paint = lerp(Color_4E835C34.rgb, Color_7B8146E2.rgb, blind.r);
paint = paint <= 0.5 ? 2 * paint * blind.g : 1 - 2 * (1 - paint) * (1 - blind.g);
half3 room = lerp(net, paint, max(blind.r, blind.b)) * (1 - _globalDarkening);
surface.smoothness = _glassGloss;
