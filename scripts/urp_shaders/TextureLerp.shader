Shader "IAmFish/TextureLerp"
{
    Properties
    {
        _BaseColorMap ("Base Color A", 2D) = "white" {}
        _BaseColorMapB ("Base Color B", 2D) = "white" {}
        _NormalMap ("Normal", 2D) = "bump" {}
        _MaskMap ("Mask", 2D) = "white" {}
        _BaseMap ("Base Map", 2D) = "white" {}
        _BumpMap ("Bump Map", 2D) = "bump" {}
        _MetallicGlossMap ("Metallic Gloss", 2D) = "white" {}
        _OcclusionMap ("Occlusion", 2D) = "white" {}
        _BaseTextureLerp ("Texture Lerp", Range(0,1)) = 0
    }
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="Opaque" }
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
            TEXTURE2D(_BaseColorMap); SAMPLER(sampler_BaseColorMap);
            TEXTURE2D(_BaseColorMapB); SAMPLER(sampler_BaseColorMapB);
            TEXTURE2D(_NormalMap); SAMPLER(sampler_NormalMap);
            TEXTURE2D(_MaskMap); SAMPLER(sampler_MaskMap);
            TEXTURE2D(_BaseMap); SAMPLER(sampler_BaseMap);
            TEXTURE2D(_BumpMap); SAMPLER(sampler_BumpMap);
            TEXTURE2D(_MetallicGlossMap); SAMPLER(sampler_MetallicGlossMap);
            TEXTURE2D(_OcclusionMap); SAMPLER(sampler_OcclusionMap);
            float _BaseTextureLerp;
            Varyings vert(Attributes input) { Varyings output; output.positionHCS = TransformObjectToHClip(input.positionOS.xyz); output.uv = input.uv; return output; }
            half4 frag(Varyings input) : SV_Target
            {
                half4 baseA = SAMPLE_TEXTURE2D(_BaseColorMap, sampler_BaseColorMap, input.uv);
                half4 baseB = SAMPLE_TEXTURE2D(_BaseColorMapB, sampler_BaseColorMapB, input.uv);
                half4 normal = SAMPLE_TEXTURE2D(_NormalMap, sampler_NormalMap, input.uv);
                half4 mask = SAMPLE_TEXTURE2D(_MaskMap, sampler_MaskMap, input.uv);
                half4 baseMap = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, input.uv);
                half4 bumpMap = SAMPLE_TEXTURE2D(_BumpMap, sampler_BumpMap, input.uv);
                half4 metallic = SAMPLE_TEXTURE2D(_MetallicGlossMap, sampler_MetallicGlossMap, input.uv);
                half4 occlusion = SAMPLE_TEXTURE2D(_OcclusionMap, sampler_OcclusionMap, input.uv);
                return lerp(baseA, baseB, saturate(_BaseTextureLerp)) * half4(mask.rgb, 1) * baseMap * occlusion + (normal + bumpMap + metallic) * 0;
            }
            ENDHLSL
        }
    }
}
