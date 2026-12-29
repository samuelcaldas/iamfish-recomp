// The golden fish scale over a checkpoint, from the original program of VFX_checkpoint_Scale (System).
// Inputs come from scripts/vfx/runtime/CheckpointScale.cs. The numbers are the original's packed constants.
Shader "IAmFish/CheckpointScale"
{
    Properties {
        [NoScaleOffset] _Mask ("Mask: metallic, detail, smoothness in alpha", 2D) = "white" {}
        [NoScaleOffset] [Normal] _Normal ("Normal", 2D) = "bump" {}
        [NoScaleOffset] _Noise ("Noise", 2D) = "gray" {}
        [NoScaleOffset] _Ramp ("Orange ramp", 2D) = "white" {}
        _BaseColour ("Base colour", Vector) = (1.70688, 0.61662, 0, 1)
        _DetailColour ("Detail colour", Vector) = (0.33, 0, 0, 1)
        _Opacity ("Opacity", Float) = 1
    }
    SubShader {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="Transparent" "RenderType"="Transparent" }
        Pass {
            Tags { "LightMode"="UniversalForward" }
            Blend One OneMinusSrcAlpha
            ZWrite On
            Cull Back
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.5
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            TEXTURE2D(_Mask); SAMPLER(sampler_Mask);
            TEXTURE2D(_Normal); SAMPLER(sampler_Normal);
            TEXTURE2D(_Noise); SAMPLER(sampler_Noise);
            TEXTURE2D(_Ramp); SAMPLER(sampler_Ramp);
            CBUFFER_START(UnityPerMaterial)
            half4 _BaseColour, _DetailColour;
            float _Opacity;
            CBUFFER_END
            float _IamFishUnlitScale;

            struct Attributes { float3 position : POSITION; float3 normal : NORMAL; float4 tangent : TANGENT; float2 uv : TEXCOORD0; };
            struct Varyings {
                float4 pos : SV_POSITION; float2 uv : TEXCOORD0; float3 world : TEXCOORD1;
                half3 normal : TEXCOORD2; half4 tangent : TEXCOORD3;
            };

            Varyings vert(Attributes a) {
                Varyings o;
                o.world = TransformObjectToWorld(a.position);
                o.pos = TransformWorldToHClip(o.world);
                o.uv = a.uv;
                o.normal = TransformObjectToWorldNormal(a.normal);
                o.tangent = half4(TransformObjectToWorldDir(a.tangent.xyz), a.tangent.w * GetOddNegativeScale());
                return o;
            }

            half3 ScaleColour(float2 uv, half detail, half edge) {
                half noise = SAMPLE_TEXTURE2D(_Noise, sampler_Noise, uv * 0.4 + float2(0, -0.01 * _Time.y)).r;
                float position = noise * detail - edge * 2.4 + 1 + _Time.y * 0.2;
                half3 ramp = SAMPLE_TEXTURE2D(_Ramp, sampler_Ramp, position.xx).rgb;
                half streak = saturate((edge * detail - (1 - noise * detail) * 0.16) * -2.128);
                half glow = streak * streak * (3 - 2 * streak) + step(1 - edge * detail, 0.3);
                half centre = smoothstep(0.4, 6.0, 1 - edge) * 26;
                half3 gold = ramp * (2 * glow + centre) * detail + _BaseColour.rgb;
                return lerp(_DetailColour.rgb, gold, detail);
            }

            half4 frag(Varyings i) : SV_Target {
                half4 mask = SAMPLE_TEXTURE2D(_Mask, sampler_Mask, i.uv);
                half3 view = SafeNormalize(GetCameraPositionWS() - i.world);
                half3 flat = normalize(i.normal);
                half3 bump = UnpackNormal(SAMPLE_TEXTURE2D(_Normal, sampler_Normal, i.uv));
                half3 side = cross(flat, i.tangent.xyz) * i.tangent.w;
                half3 normal = normalize(bump.x * i.tangent.xyz + bump.y * side + bump.z * flat);
                half3 colour = ScaleColour(i.uv, mask.g, 1 - saturate(dot(flat, view)));

                BRDFData brdf;
                half opaque = 1;
                InitializeBRDFData(saturate(colour), mask.r, half3(0, 0, 0), mask.a, opaque, brdf);
                half3 lit = GlobalIllumination(brdf, SampleSH(normal), 1, normal, view);
                lit += LightingPhysicallyBased(brdf, GetMainLight(), normal, view);
                // Half of the glow ignores exposure in the original, so it is scaled like unlit colour.
                float unlit = _IamFishUnlitScale > 0 ? _IamFishUnlitScale : 1;
                lit += colour / max(1e-6, Luminance(colour)) * 0.125 * unlit;
                half cover = saturate(_Opacity);
                return half4(lit * cover, cover);
            }
            ENDHLSL
        }
    }
}
