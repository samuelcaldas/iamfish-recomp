Shader "IAmFish/ParticleClip"
{
    Properties {
        [NoScaleOffset] Texture2D_23DD87FD ("Albedo", 2D) = "white" {}
        Color_7f72fa3b1b79421b8ee1b10fad6ccdf6 ("Color", Color) = (0.6466226,0.745283,0.40545267,1)
        _BaseColor ("Base color", Color) = (0.39169973,0.5188679,0.21293165,1)
        _Cutoff ("Alpha cutoff", Range(0,1)) = 0.01
    }
    SubShader {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="Transparent" "RenderType"="Transparent" }
        Pass {
            Tags { "LightMode"="UniversalForward" }
            Cull Off
            ZWrite Off
            Blend SrcAlpha OneMinusSrcAlpha
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            TEXTURE2D(Texture2D_23DD87FD);
            SAMPLER(sampler_Texture2D_23DD87FD);
            CBUFFER_START(UnityPerMaterial)
            half4 Color_7f72fa3b1b79421b8ee1b10fad6ccdf6;
            half4 _BaseColor;
            float _Cutoff;
            CBUFFER_END
            struct Attributes {
                float3 positionOS : POSITION;
                float2 uv : TEXCOORD0;
                half4 color : COLOR;
            };
            struct Varyings {
                float4 positionCS : SV_POSITION;
                float2 uv : TEXCOORD0;
                half4 color : COLOR;
            };
            Varyings vert(Attributes input) {
                Varyings output;
                output.positionCS = TransformObjectToHClip(input.positionOS);
                output.uv = input.uv;
                output.color = input.color;
                return output;
            }
            half4 frag(Varyings input) : SV_Target {
                half4 leaf = SAMPLE_TEXTURE2D(Texture2D_23DD87FD, sampler_Texture2D_23DD87FD, input.uv);
                half4 color = leaf * Color_7f72fa3b1b79421b8ee1b10fad6ccdf6 * input.color;
                clip(color.a - _Cutoff);
                return color;
            }
            ENDHLSL
        }
    }
}
