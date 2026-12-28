half3 mask = SAMPLE_TEXTURE2D(_baseColourMaskAlpha, sampler_baseColourMaskAlpha, i.uv.xy).rgb;
surface.albedo = saturate(saturate(_tintR.a) * _tintR.rgb * mask.r + saturate(_tintG.a) * _tintG.rgb * mask.g + saturate(_tintB.a) * _tintB.rgb * mask.b);
half3 agt = SAMPLE_TEXTURE2D(_agt, sampler_baseColourMaskAlpha, i.uv.xy).rgb; // occlusion, gloss, thickness
half shimmer = saturate(dot(FoliageWind(i.world), float2(0.8, 0.5))) * _windShimmerGlossIntensity;
surface.smoothness = saturate((lerp(_glossMin, _glossMax, agt.g) + shimmer) * i.color.g);
surface.occlusion = agt.r;
surface.normalTS = UnpackNormal(SAMPLE_TEXTURE2D(_normalMap, sampler_baseColourMaskAlpha, i.uv.xy));
// Foliage diffusion profile: thickness range 1.785 mm, scattering distance (0.757, 0.702, 0.243).
half3 depth = agt.b * 1.7848835 / half3(0.75686276, 0.7019608, 0.24313726);
surface.transmittance = 0.25 * exp(-depth) + 0.75 * exp(-depth / 3);
