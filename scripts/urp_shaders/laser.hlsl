half beam = SAMPLE_TEXTURE2D_LOD(BEAM, samplerBEAM, i.uv, 0).g * saturate(DepthBehind(i.pos, i.world) + 1 - SOFTNESS);
shown.rgb = beam * COLOUR.rgb;
emitted = shown.rgb * REFERENCE_EXPOSURE;
