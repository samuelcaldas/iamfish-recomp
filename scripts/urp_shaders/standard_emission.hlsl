half energy = ENERGY;
half3 emissiveColour = _enableAlbedoEmission != 0 ? surface.albedo : _emissiveColour.rgb;
float emissiveEV = _enableAlbedoEmission != 0 ? _albedoEmissionIntensity : _emissiveColourIntensity;
surface.emission = _enableEmission != 0 ? GraphEmission(energy * emissiveColour, emissiveEV) : 0;
