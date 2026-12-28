// Custom vertex streams: uv0.zw is a random offset, uv1.x the particle age.
float2 streams = i.uv.xy + i.streams.zw;
float2 drift = Distortion_UVXY.xy * (streams + Distortion_UVXY.zw * _Time.y);
float age = saturate(0.99 * (i.streams.x - Vector1_A983A1AE) / max(0.0001, 1 - Vector1_A983A1AE) + 0.01);
float amount = (PositivePow(age, Vector1_DE20050A) + Distortion) * Distortion_Max;
half2 warp = SAMPLE_TEXTURE2D(Texture2D_4F237303, samplerTexture2D_4F237303, drift).rg;
half4 base = SAMPLE_TEXTURE2D(Texture2D_CDA70B61, samplerTexture2D_CDA70B61, i.uv.xy + amount * (warp - 0.54));
half glint = SAMPLE_TEXTURE2D(GLINT, samplerGLINT, streams * 0.7 + _Time.y * float2(0.14, 0.28)).b;
half sparkle = SAMPLE_TEXTURE2D(GLINT, samplerGLINT, i.uv.xy).a * saturate((glint - 0.3) * 2.5) * Vector1_9B42F022;
half fade = min(1, PositivePow(max(0, DepthBehind(i.pos, i.world) * SoftP_Dep), SoftP_Pow));
surface.alpha = saturate(min(1, PositivePow(base.a * i.color.a, Alpha_Pow)) * fade + sparkle);
surface.albedo = surface.alpha * (i.color.rgb * base.rgb + sparkle);
surface.emission = surface.albedo * (Vector1_EDC68AA3 * REFERENCE_EXPOSURE);
surface.smoothness = saturate(surface.alpha * 2.5);
surface.occlusion = 1;
surface.normalTS = UnpackGraphNormal(SAMPLE_TEXTURE2D(Texture2D_D362E804, samplerTexture2D_CDA70B61, i.uv.xy), normal_str);
