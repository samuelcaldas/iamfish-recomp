half film = SAMPLE_TEXTURE2D(Texture2D_CDA70B61, samplerTexture2D_CDA70B61, i.uv.xy).r;
half3 tint = lerp(Color_6425A3D4.rgb, Color_E9C895DA.rgb, film);
surface.albedo = lerp(tint, 1, Vector1_8e24623c59b8402aa305956ac377c892);
surface.smoothness = saturate(film * Vector1_ee420c5a6d8640c99e4133575e23cdc8);
surface.occlusion = 1;
surface.normalTS = UnpackGraphNormal(SAMPLE_TEXTURE2D(Texture2D_D362E804, samplerTexture2D_CDA70B61, i.uv.xy), normal_str);
surface.alpha = saturate(film * Vector1_4044F3A0 * i.color.a * saturate(DepthBehind(i.pos, i.world) * 2.857143));
