Shader "IAmFish/Cutout"
{
    Properties
    {
        _baseColour ("Base Color", 2D) = "white" {}
        _normalMap ("Normal", 2D) = "bump" {}
        _mgoeMap ("Mask", 2D) = "white" {}
        _tintMask ("Tint Mask", 2D) = "white" {}
        Texture2D_EE867E53 ("Opacity", 2D) = "white" {}
        Texture2D_B5D032B4 ("Alpha", 2D) = "white" {}
        _alphaClip ("Alpha Clip", Range(0,1)) = 0.5
    }
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="TransparentCutout" }
        Pass
        {
            Name "UniversalForward"
            Tags { "LightMode"="UniversalForward" }
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            struct Attributes { float4 positionOS : POSITION; float2 uv : TEXCOORD0; };
            struct Varyings { float4 positionHCS : SV_POSITION; float2 uv : TEXCOORD0; };
            TEXTURE2D(_baseColour); SAMPLER(sampler_baseColour);
            TEXTURE2D(_normalMap); SAMPLER(sampler_normalMap);
            TEXTURE2D(_mgoeMap); SAMPLER(sampler_mgoeMap);
            TEXTURE2D(_tintMask); SAMPLER(sampler_tintMask);
            TEXTURE2D(Texture2D_EE867E53); SAMPLER(sampler_Texture2D_EE867E53);
            TEXTURE2D(Texture2D_B5D032B4); SAMPLER(sampler_Texture2D_B5D032B4);
            float _alphaClip;
            Varyings vert(Attributes input) { Varyings output; output.positionHCS = TransformObjectToHClip(input.positionOS.xyz); output.uv = input.uv; return output; }
            half4 frag(Varyings input) : SV_Target
            {
                half4 color = SAMPLE_TEXTURE2D(_baseColour, sampler_baseColour, input.uv);
                half4 normal = SAMPLE_TEXTURE2D(_normalMap, sampler_normalMap, input.uv);
                half4 mask = SAMPLE_TEXTURE2D(_mgoeMap, sampler_mgoeMap, input.uv);
                half4 tint = SAMPLE_TEXTURE2D(_tintMask, sampler_tintMask, input.uv);
                half opacity = SAMPLE_TEXTURE2D(Texture2D_EE867E53, sampler_Texture2D_EE867E53, input.uv).r;
                half alpha = SAMPLE_TEXTURE2D(Texture2D_B5D032B4, sampler_Texture2D_B5D032B4, input.uv).r;
                clip(max(opacity, alpha) - _alphaClip);
                return color * half4(mask.rgb * tint.rgb, 1) + normal * 0;
            }
            ENDHLSL
        }
    }
}
