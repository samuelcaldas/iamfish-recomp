half fade = 1;
if (Boolean_51361FCC != 0) fade = smoothstep(0, 1, Softened(DepthBehind(i.pos, i.world), Vector1_496E7721, Vector1_B6FF2A2A));
half3 up = normalize(i.normal);
half rim = saturate(PositivePow(1 - saturate(dot(up, view)), Vector1_C1EEEEC) * Vector1_51479248);
half ground = GroundShade(up.y, Vector1_1D65FC5C);
half core = (Boolean_5BF02199 != 0 ? 1 - rim : rim) * ground;
half4 colour = lerp(_fresnelColor, _waterCol, core);
half cover = fade * i.color.a * _alpha, ripple = fade, smoothness = Vector1_7FF798C8;
half3 foamNormal = half3(0, 0, 1);
half foamWeight = 0;
// SHEET
cover = saturate(cover);
clip(cover - Vector1_8d404c7fdab14f92b547896509d2a7d8);
ShadeWater(colour, cover, smoothness, Vector1_F53B050A, _waterCol.rgb, _thicknessColFill, ground, surface);
half3 water = UnpackGraphNormal(SAMPLE_TEXTURE2D(Texture2D_C456E22D, samplerTexture2D_C456E22D,
    (i.uv.xy + i.streams.zw + Vector4_A2A414ED.zw * _Time.y) * Vector4_A2A414ED.xy), Vector1_AADBA9A * ripple);
surface.normalTS = lerp(water, foamNormal, foamWeight);
