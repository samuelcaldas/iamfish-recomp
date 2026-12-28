// Port of HDRP's sample lens flare, driven by HDRPLensFlare.cs: the mesh carries the light position and
// the vertex stage places each quad on screen, so any other shader draws loose quads in the scene.
// uv1 = ray position, rotation (below zero follows the light), size; uv2 = world position, radius;
// uv3 = near fade start and end, far fade start and end.
Shader "IAmFish/LensFlare" {
    Properties {
        _MainTex ("Texture", 2D) = "white" {}
        _OccludedSizeScale ("Occluded size scale", Float) = 1
    }
    SubShader {
        Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="Transparent" "Queue"="Transparent" }
        Pass {
            Tags { "LightMode"="UniversalForward" }
            Blend One OneMinusSrcAlpha
            ZTest Always ZWrite Off Cull Off
            HLSLPROGRAM
            #pragma target 3.5
            #pragma vertex vert
            #pragma fragment frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"
            TEXTURE2D(_MainTex); SAMPLER(sampler_MainTex);
            CBUFFER_START(UnityPerMaterial)
            float _OccludedSizeScale;
            CBUFFER_END
            float _IamFishUnlitScale;
            struct Attributes {
                float4 corner : POSITION; float2 uv : TEXCOORD0; half4 color : COLOR;
                float4 flare : TEXCOORD1; float4 light : TEXCOORD2; float4 fade : TEXCOORD3;
            };
            struct Varyings { float4 pos : SV_POSITION; float2 uv : TEXCOORD0; half4 color : TEXCOORD1; };

            static const float2 SAMPLES[32] = {
                float2(0.6588, -0.0978), float2(0.5054, -0.8629), float2(-0.6787, 0.1205), float2(-0.4294, -0.5018),
                float2(-0.2398, 0.5775), float2(-0.6668, -0.7452), float2(0.1479, -0.3047), float2(0.0334, 0.2634),
                float2(-0.1647, -0.1708), float2(0.2892, 0.0227), float2(0.1096, -0.9940), float2(-1.0000, -0.0027),
                float2(0.8043, 0.5942), float2(0.2403, -0.6536), float2(-0.3139, 0.9494), float2(0.3869, 0.4809),
                float2(0.9798, -0.2001), float2(0.5059, -0.4075), float2(0.6172, 0.2476), float2(-0.6721, 0.7404),
                float2(-0.3053, -0.9523), float2(0.4936, 0.8697), float2(0.0982, 0.9952), float2(0.9764, 0.2160),
                float2(-0.3089, 0.1502), float2(-0.5862, -0.1967), float2(-0.9125, -0.4092), float2(0.0960, 0.6664),
                float2(0.8133, -0.5819), float2(-0.9148, 0.4038), float2(-0.5421, 0.4322), float2(-0.1068, -0.6182)
            };
            // Screen position with Y up, and the view depth.
            float3 OnScreen(float3 world) {
                float4 clip = TransformWorldToHClip(world);
                return float3(clip.x, clip.y * _ProjectionParams.x, clip.w) / float3(clip.ww, 1);
            }
            float Visible(float2 centre, float2 radius, float depth) {
                float visible = 0;
                for (int n = 0; n < 32; n++) {
                    float2 uv = (centre + radius * SAMPLES[n]) * 0.5 + 0.5;
                    if (any(uv < 0) || any(uv > 1)) continue;
                    float raw = SAMPLE_TEXTURE2D_X_LOD(_CameraDepthTexture, sampler_CameraDepthTexture, uv, 0).r;
                    visible += LinearEyeDepth(raw, _ZBufferParams) >= depth ? 1.0 / 32 : 0;
                }
                return visible;
            }
            Varyings vert(Attributes a) {
                Varyings o;
                float aspect = _ScreenParams.x / _ScreenParams.y;
                float3 centre = OnScreen(a.light.xyz);
                float radius = distance(centre.xy, OnScreen(a.light.xyz + UNITY_MATRIX_V[1].xyz * a.light.w).xy);
                float visible = centre.z > 0 ? Visible(centre.xy, float2(radius / aspect, radius), centre.z - a.light.w) : 0;
                float2 range = saturate((centre.z - a.fade.xz) / (a.fade.yw - a.fade.xz));
                float shown = visible * range.x * (1 - range.y);
                float angle = a.flare.y < 0 ? atan2(centre.y, centre.x) + HALF_PI : a.flare.y;
                float2 size = shown > 0 ? lerp(_OccludedSizeScale, 1, visible) * a.flare.zw * a.corner.xy : 0;
                float2 turned = float2(size.x * cos(angle) - size.y * sin(angle), size.x * sin(angle) + size.y * cos(angle));
                float2 place = centre.xy * (1 - a.flare.x) + turned / float2(aspect, 1);
                o.pos = float4(place.x, place.y * _ProjectionParams.x, UNITY_NEAR_CLIP_VALUE, 1);
                o.uv = a.uv;
                o.color = a.color * shown * min(1, length(centre.xy * 2)) * (_IamFishUnlitScale > 0 ? _IamFishUnlitScale : 1);
                return o;
            }
            half4 frag(Varyings i) : SV_Target {
                return SAMPLE_TEXTURE2D(_MainTex, sampler_MainTex, i.uv) * i.color;
            }
            ENDHLSL
        }
    }
}
