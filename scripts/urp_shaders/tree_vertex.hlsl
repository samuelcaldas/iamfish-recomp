// Each leaf card opens towards the camera from its UV, then sways with two gradient noises.
float3 facing = mul(float3(a.uv.xy * 2 - 1, -1), (float3x3)UNITY_MATRIX_V);
facing = SafeNormalize(mul((float3x3)UNITY_MATRIX_I_M, facing));
float3 leaf = a.position + Vector1_102A1ADD * (facing * Vector1_218FDD52 + a.normal * Vector1_8501F0B2);
float sway = lerp(1, a.color.r - a.color.g, Vector1_C26EBDFE) * Vector1_9A366E79;
float drift = _Time.y * Vector1_2989D983;
a.position = leaf + float3(sway * GradientNoise((leaf.xz + drift) * Vector1_F388E3F5), 0,
                           sway * GradientNoise((leaf.xz * 0.5 + drift) * Vector1_2CC84FF4));
