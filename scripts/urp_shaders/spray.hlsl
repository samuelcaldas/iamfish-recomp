float2 streams = i.uv.xy + i.streams.zw;
float2 uvA = (streams + Vector4_B71C7C02.zw * _Time.y) * Vector4_B71C7C02.xy;
float2 uvB = (streams + Vector4_B1E2A70E.zw * _Time.y) * Vector4_B1E2A70E.xy;
half4 layerA = SAMPLE_TEXTURE2D(Texture2D_ED8D7AB9, samplerTexture2D_ED8D7AB9, uvA);
half4 layerB = SAMPLE_TEXTURE2D(Texture2D_F5854A51, samplerTexture2D_F5854A51, uvB);
// Transition, front and back ramps along U.
float3 widths = float3(Vector1_85C69895, Vector1_A0E81A49, Vector1_994CB2F3);
float3 marks = float3(Vector1_CF2FA016, Vector1_B515562C, Vector1_3FBB244B) + Vector1_641356DE;
half3 ramp = saturate((i.uv.x / Vector1_8DFB204A - 0.5 - (marks * 2 - 1)) / widths + 0.5);
half mask = lerp(layerA.a * Vector1_35777E53, layerB.a * Vector1_58360FE2, ramp.x)
    * SAMPLE_TEXTURE2D(Texture2D_59549E4, samplerTexture2D_ED8D7AB9, i.uv.xy).r * i.color.a;
half side = dot(frame[1], view) * 0.5 + 0.5;
half thickness = saturate(saturate(2 * side * (1 - side)) * Vector1_EC5515A5);
surface.albedo = lerp(layerA.rgb * Color_60FBEAC6.rgb, layerB.rgb * Color_E58BA67F.rgb, ramp.x) * i.color.rgb;
surface.alpha = thickness * ramp.z * (1 - ramp.y) * saturate(PositivePow(mask, Vector1_64F302DF) * Vector1_C652B8);
surface.smoothness = lerp(Vector2_9BC96617.x, Vector2_9BC96617.y, PositivePow(mask, Vector1_EF08A506));
surface.occlusion = 1;
surface.normalTS = lerp(UnpackNormal(SAMPLE_TEXTURE2D(Texture2D_B7A0CFA9, samplerTexture2D_ED8D7AB9, uvA)),
                        UnpackNormal(SAMPLE_TEXTURE2D(Texture2D_99E8168B, samplerTexture2D_F5854A51, uvB)), ramp.x);
