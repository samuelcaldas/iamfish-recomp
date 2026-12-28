half3 normal = normalize(i.normal), view = GetWorldSpaceNormalizeViewDir(i.world);
half rim = 1 - saturate(dot(normal, view)), facing = saturate(dot(view, _LightDirection.xyz));
half halo = Boolean_ACB3B4BD != 0 ? PositivePow(rim, (1 - facing) * Vector1_AF3075F1) * facing * Vector1_95F3B240 : 0;
emitted = saturate(dot(-_LightDirection.xyz, normal)) * (Vector1_A857B7B9 * PositivePow(rim, Vector1_C8E704C5) + halo) * Color_B055460E.rgb * REFERENCE_EXPOSURE;
shown.rgb = 0;
