half thickness = _UseBaseColourTintMask != 0 ? SAMPLE_TEXTURE2D(_tintMask, sampler_baseColour, uv).a : 1;
surface.transmittance = Transmittance(max(0, thickness - _ThicknessBoost) * 8.152544, half3(0.7568628, 0.32156864, 0.2)) * half3(0.7568628, 0.32156864, 0.2);
