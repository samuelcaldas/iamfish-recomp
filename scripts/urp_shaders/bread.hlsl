surface.albedo = SAMPLE_TEXTURE2D_LOD(CRUST, samplerCRUST, i.uv.xy, 0).rgb * COLOUR.rgb;
surface.occlusion = 1;
surface.normalTS = UnpackNormal(SAMPLE_TEXTURE2D_LOD(BUMPS, samplerCRUST, i.uv.xy, 0));
