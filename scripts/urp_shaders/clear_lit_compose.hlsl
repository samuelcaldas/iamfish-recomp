                // URP turns reflectivity into opacity, so metallic glass would hide the scene. HDRP keeps the authored opacity.
                if (_EnableBlendModePreserveSpecularLighting == 0) lit.rgb *= surface.transmittance.x;
                lit.a = surface.transmittance.x;
