// The third UV set addresses a palette: V picks one of seven trims, U one of its four colours.
half3 base = SAMPLE_TEXTURE2D(_baseColourMap, sampler_baseColourMap, i.uv.xy).rgb;
half3 mask = SAMPLE_TEXTURE2D(_mgoMap, sampler_baseColourMap, i.uv.xy).rgb;
float row = 1 - i.uv.w, column = i.uv.z * 8;
half4 cell = half4(column <= 2, column > 2 && column <= 4, column > 4 && column <= 6, column > 6 && column <= 8);
half3 paint = _trimGColour01.rgb * cell.x + _trimGColour02.rgb * cell.y + _trimGColour03.rgb * cell.z + _trimGColour04.rgb * cell.w;
half gloss = dot(_trimGGloss, cell), bump = _trimGNormalStrength, shade = _trimGAOIntensity;
// TRIMS
surface.albedo = base * paint;
surface.metallic = mask.r * _globalMetallicStrength;
surface.smoothness = saturate(gloss);
surface.occlusion = saturate(mask.b + 1 - shade);
surface.normalTS = UnpackGraphNormal(SAMPLE_TEXTURE2D(_normalMap, sampler_baseColourMap, i.uv.xy), bump);
