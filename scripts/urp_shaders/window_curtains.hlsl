half3 net = SAMPLE_TEXTURE2D(_curtainUtilityMap, sampler_curtainUtilityMap, i.uv.xy + nearShift).g * _netCurtainColour.rgb;
half4 cloth = SAMPLE_TEXTURE2D(_curtainUtilityMap, sampler_curtainUtilityMap, i.uv.xy + farShift);
half3 folds = TransformTangentToWorld(UnpackNormal(SAMPLE_TEXTURE2D(_curtainNormalMap, sampler_curtainUtilityMap, i.uv.xy + farShift)), frame);
half edge = PositivePow(1 - saturate(dot(normalize(folds), view)), _curtainColourEdgePower);
half3 room = lerp(net, lerp(_curtainColour.rgb, _curtainColourEdge.rgb, edge) * cloth.r, cloth.b) * (1 - _globalCurtainDarkening);
float2 glossUV = ObjectUV(i.uv.xy, _glossUVs, float2(_glossEnableAutoUVOffsetU, _glossEnableAutoUVOffsetV), _glossAutoUVOffsetSpeed, i.objectOffset);
surface.smoothness = lerp(_glossMin, _glossMax, SAMPLE_TEXTURE2D(_curtainUtilityMap, sampler_curtainUtilityMap, glossUV).a);
