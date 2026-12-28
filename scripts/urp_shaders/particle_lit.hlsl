half4 base = SAMPLE_TEXTURE2D(Texture2D_23DD87FD, samplerTexture2D_23DD87FD, i.uv.xy) * i.color;
surface.albedo = base.rgb;
surface.occlusion = 1;
surface.smoothness = SMOOTHNESS;
surface.normalTS = NORMAL;
surface.alpha = _Surface != 0 ? PositivePow(base.a, ALPHA_POWER) * saturate((DepthBehind(i.pos, i.world) - FADE.x) / max(0.0001, FADE.y - FADE.x)) : 1;
