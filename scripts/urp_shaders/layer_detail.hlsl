// GLES3 promises 16 texture units. Upper layers keep colour and blend mask there, and take neutral detail.
#if defined(SHADER_API_GLES3)
#define LAYER_DETAIL(map, uv, neutral) (neutral)
#else
#define LAYER_DETAIL(map, uv, neutral) SAMPLE_TEXTURE2D(map, sampler_lyr00BaseColour, uv)
#endif
