// The beam pulses in width and swings around its Y axis.
float pulse = (2 * SAMPLE_TEXTURE2D_LOD(BEAM, samplerBEAM, a.uv, 0).r * sin(_Time.y * Vector1_71a6b245ce424f0da1779b5f6c8cd40e) * Vector1_340236fba99e4036805b9d7bb78d9f62 - 1)
    * sin(_Time.y * Vector1_fb0cd5dd4efa45039f415f969614821b);
float width = 0.01 * Vector1_a2cbebe2c2724254bec335dd672aec28;
width *= lerp(1, Vector1_01acbbe1e09548178fdf47b069aa1d32, a.color.g) * (1 - pulse);
float3 beam = (a.position + a.normal * width) * saturate(max(a.color.r, Vector1_e0a0d29fa56f469e81a64ccd8e55873c));
float reach = lerp(Vector1_bd126aa974df4d1f929edba928d01bf3, 2, a.color.g);
float swing = reach + (2 * sin(_Time.y * Vector1_d035c716f58041f2b1911fce44137257) - 1) * (1 - 2 * reach);
a.position = float3(beam.x * cos(swing) - beam.z * sin(swing), beam.y, beam.x * sin(swing) + beam.z * cos(swing));
