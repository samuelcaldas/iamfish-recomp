float band = (i.uv.FOAM_AXIS / FOAM_SCALE - 2 * Vector1_1062acd89d5b4aff99c25ebf882fc651 + 1 - 0.5) / Vector1_a902e592844f49608edc2ceeccbd44ed + 0.5;
half shore = smoothstep(0, 1, saturate(band));
half ring = smoothstep(0, 1, saturate((band - Vector1_83e54512916e415bade834ea69a42158) / max(0.0001, Vector1_eec1a5b7f7bd42d59bbff122147a95c4)));
float2 foamUV = (i.uv.xy + Vector4_a7b46b9bdc1c49b39ae5926231989190.zw * _Time.y) * Vector4_a7b46b9bdc1c49b39ae5926231989190.xy;
half grain = SAMPLE_TEXTURE2D(Texture2D_3a420f49f3404b9287018d0f4e31baa7, samplerTexture2D_3a420f49f3404b9287018d0f4e31baa7, foamUV).r;
half contact = CONTACT;
half bubbles = Threshold(Overlay(ring * (1 - ring) + contact, grain * Vector1_cee55a95f4214b039c10a1685c30826f));
half foam = min(1, bubbles + Threshold(FoamLight(1 - shore + contact, grain * Vector1_d6a1c61e8a1941bfbe8c68983a75bb2c)));
colour = lerp(colour, lerp(Color_7f62634501ed4efdaf9ed5f907cdf64d, Color_971a674ab0074ca0829e518cfcad4dd9, bubbles), foam);
FOAM_COVER
ripple = FOAM_RIPPLE;
foamWeight = ripple * foam;
foamNormal = UnpackGraphNormal(SAMPLE_TEXTURE2D(Texture2D_f069475ec3be466caa57e620b07c88f9, samplerTexture2D_3a420f49f3404b9287018d0f4e31baa7, foamUV),
    Vector1_e685a3d2bbb04f1cafe28e49bc5cc43c * foamWeight);
