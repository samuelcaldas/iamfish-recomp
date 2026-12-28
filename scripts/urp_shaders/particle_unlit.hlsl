shown = SAMPLE_TEXTURE2D(Texture2D_8FEEBB68, samplerTexture2D_8FEEBB68, i.uv) * i.color;
if (_Surface != 0)
    shown.a *= saturate((DepthBehind(i.pos, i.world) - Vector2_4F8D01F9.x) / max(0.0001, Vector2_4F8D01F9.y - Vector2_4F8D01F9.x));
