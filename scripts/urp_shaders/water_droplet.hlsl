float2 streams = i.uv.xy + i.streams.zw;
half3 warp = UnpackGraphNormal(SAMPLE_TEXTURE2D(Texture2D_5361EC86, samplerTexture2D_5361EC86,
    Vector4_45AA8385.xy * streams + _Time.y * (Vector4_45AA8385.xy * Vector4_45AA8385.zw + i.streams.zw * 0.3)), _distortionStr);
float2 uv = (i.uv.xy - 0.5) * Vector1_FFA0730D + warp.xy + 0.5;
half decay = SAMPLE_TEXTURE2D(Decay_Noise, samplerDecay_Noise,
    Vector4_12F648F7.xy * streams + _Time.y * (Vector4_12F648F7.xy * Vector4_12F648F7.zw + i.streams.zw * 0.1)).a;
half life = i.color.a * _alpha;
half fade = Boolean_F492564E != 0 ? Softened(DepthBehind(i.pos, i.world), Vector1_DF39DBF6, Vector1_2A27A40D) : 1;
half shape = SAMPLE_TEXTURE2D(Texture2D_247E11C1, samplerTexture2D_247E11C1, uv).a;
half cover = fade * life * saturate(shape - saturate(decay - (life * 2 - 1)));
clip(cover - Vector1_23F07435);
half3 drop = UnpackNormal(SAMPLE_TEXTURE2D(Texture2D_45CCEE33, samplerTexture2D_247E11C1, uv));
drop = normalize(half3(drop.xy + warp.xy, drop.z * warp.z));
half core = min(1, PositivePow(drop.z * Vector1_4EF8CA7D, Vector1_7CAB7912));
if (Boolean_FF37AD12 == 0) core = 1 - core;
half3 bumped = normalize(TransformTangentToWorld(drop, frame));
half ground = GroundShade(bumped.x == 0 ? bumped.y : bumped.z, Vector1_625DAAB4);
core *= ground;
half3 tint = _waterCol.rgb * i.color.rgb;
half4 colour = half4(lerp(_fresnelColor.rgb, tint, core), lerp(_fresnelColor.a, Vector1_23F07435 + 0.01, core));
ShadeWater(colour, cover, Vector1_19053AE7, Vector1_CF78E6F5, tint, _thicknessColFill, ground, surface);
surface.normalTS = half3(drop.xy * cover, lerp(1, drop.z, saturate(cover)));
