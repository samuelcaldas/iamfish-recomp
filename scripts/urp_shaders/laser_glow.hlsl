float turn = sin(_Time.y * SPIN);
half3 glow = half3(SAMPLE_TEXTURE2D_LOD(BEAM, samplerBEAM, i.uv, 0).r, SAMPLE_TEXTURE2D_LOD(BEAM, samplerBEAM, Spun(i.uv, turn), 0).g,
                   SAMPLE_TEXTURE2D_LOD(BEAM, samplerBEAM, Spun(i.uv, 1.25 - 2 * turn), 0).b);
shown.rgb = dot(glow, 1) * COLOUR.rgb;
emitted = shown.rgb * REFERENCE_EXPOSURE;
