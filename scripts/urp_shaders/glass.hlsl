// Opaque copies of the glass materials exist; HDRP ignores the opacity on them.
surface.alpha = _Surface != 0 ? Vector1_722C94D3 : 1;
half3 glassNormal = NormalizeNormalPerPixel(TransformTangentToWorld(surface.normalTS, frame));
half3 mirror = SAMPLE_TEXTURECUBE_LOD(Cubemap_4E94A0C2, samplerCubemap_4E94A0C2, reflect(-view, glassNormal), 0).rgb;
surface.albedo += mirror * Vector1_837A553C * (1 - saturate(dot(glassNormal, view)));
