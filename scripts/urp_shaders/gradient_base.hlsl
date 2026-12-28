half drive = SAMPLE_TEXTURE2D(_gradientDriveMap, sampler_gradientDriveMap, uv).r;
half3 base = SAMPLE_TEXTURE2D(_gradientMap, sampler_gradientMap, float2(drive, 1)).rgb;
half3 driveMask = _UseBaseColourTintMask != 0 ? SAMPLE_TEXTURE2D(_tintMask, sampler_gradientDriveMap, uv).rgb : half3(1,0,0);
base += dot(saturate(half3(_tintR.a, _tintG.a, _tintB.a) * driveMask), 1) * (drive - base);
