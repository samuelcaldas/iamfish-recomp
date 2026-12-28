float band = _useUV1Masking != 0 ? i.streams.x : i.uv.x;
half3 bandColour = 0, bandEmission = 0;
half bandMetal = 0, bandGloss = 0, bandEV = 0;
BANDS
float2 uv = (_useUV01Textures != 0 ? i.streams.xy : i.uv.xy) * _uvTilingOffset.xy + _uvTilingOffset.zw;
surface.albedo = bandColour;
surface.metallic = bandMetal;
surface.smoothness = bandGloss;
surface.occlusion = PositivePow(SAMPLE_TEXTURE2D(_occlusionMap, sampler_normalMap, uv).r, _occlusionMapIntensity);
surface.normalTS = UnpackGraphNormal(SAMPLE_TEXTURE2D(_normalMap, sampler_normalMap, uv), _normalMapStrength);
surface.emission = GraphEmission(bandEmission, bandEV);
