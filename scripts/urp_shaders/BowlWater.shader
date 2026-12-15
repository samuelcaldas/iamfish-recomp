Shader "IAmFish/BowlWater"
{
    Properties {
        _Color ("Color", Color) = (1,0.9685534,0.9685534,0)
        _Smoothness ("Smoothness", Range(0,1)) = 0.5
        _RefractionIndex ("Refraction index", Range(1,2)) = 1.333
        _RefractionDistance ("Refraction distance", Float) = 0.1
        _ViewRange ("View range", Float) = 10
        _RippleMapScale ("Ripple map scale", Float) = 1
        _FluidExtents ("Fluid extents", Vector) = (0,0,0,0)
        _FluidBoundsOffset ("Fluid bounds offset", Vector) = (0,0,0,0)
        _EmissionColor ("Emission color", Color) = (0,0,0,0)
        _TimeScalar ("Time scalar", Vector) = (0.1,0.005,0,0)
        _AnimatedStrength ("Animated strength", Float) = 0.5
        _SurfaceStencilReadMask ("Stencil read mask", Float) = 255
        _SurfaceStencilWriteMask ("Stencil write mask", Float) = 255
        _SurfaceStencilRef ("Stencil ref", Float) = 0
        _SurfaceStencilComp ("Stencil comparison", Float) = 8
        _SurfaceStencilPass ("Stencil pass", Float) = 0
        _SurfaceZFail ("Stencil z fail", Float) = 0
        _ColorMask ("Color mask", Float) = 15
        _Cull ("Cull", Float) = 0
        [NoScaleOffset] _WaterHeight ("Water height", 2D) = "white" {}
        [NoScaleOffset] _WaterNormals ("Water normals", 2D) = "bump" {}
        [NoScaleOffset] _AnimatedRefractionNormals ("Animated refraction normals", 2D) = "bump" {}
        _VehicleTop ("Vehicle top", Float) = 0
    }
    SubShader {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="Transparent" "RenderType"="Transparent" }
        Pass {
            Tags { "LightMode"="UniversalForward" }
            ZWrite Off
            Cull [_Cull]
            Blend SrcAlpha OneMinusSrcAlpha
            ColorMask [_ColorMask]
            Stencil {
                Ref [_SurfaceStencilRef]
                ReadMask [_SurfaceStencilReadMask]
                WriteMask [_SurfaceStencilWriteMask]
                Comp [_SurfaceStencilComp]
                Pass [_SurfaceStencilPass]
                ZFail [_SurfaceZFail]
            }
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.5
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareOpaqueTexture.hlsl"
            TEXTURE2D(_WaterHeight);
            TEXTURE2D(_WaterNormals);
            TEXTURE2D(_AnimatedRefractionNormals);
            SAMPLER(sampler_WaterHeight);
            SAMPLER(sampler_WaterNormals);
            SAMPLER(sampler_AnimatedRefractionNormals);
            CBUFFER_START(UnityPerMaterial)
            half4 _Color, _EmissionColor;
            float _Smoothness, _RefractionIndex, _RefractionDistance, _ViewRange;
            float _RippleMapScale, _AnimatedStrength, _VehicleTop;
            float4 _FluidExtents, _FluidBoundsOffset, _TimeScalar;
            CBUFFER_END
            struct Varyings {
                float4 positionCS : SV_POSITION;
                float3 positionWS : TEXCOORD0;
                float3 normalWS : TEXCOORD1;
                float2 uv : TEXCOORD2;
            };
            Varyings vert(float3 positionOS : POSITION, float3 normalOS : NORMAL, float2 uv : TEXCOORD0) {
                Varyings output;
                output.positionWS = TransformObjectToWorld(positionOS);
                output.positionCS = TransformWorldToHClip(output.positionWS);
                output.normalWS = TransformObjectToWorldNormal(normalOS);
                output.uv = uv;
                return output;
            }
            half4 frag(Varyings input) : SV_Target {
                float2 screenUV = GetNormalizedScreenSpaceUV(input.positionCS);
                float surfaceDepth = -TransformWorldToView(input.positionWS).z;
                float sceneDepth = LinearEyeDepth(SampleSceneDepth(screenUV), _ZBufferParams);
                float thickness = min(max(sceneDepth - surfaceDepth, 0), max(0.1, _ViewRange));
                float2 normalUV = input.uv * max(0.001, _RippleMapScale) + _Time.y * _TimeScalar.xy;
                half3 normalTS = UnpackNormal(SAMPLE_TEXTURE2D(_AnimatedRefractionNormals,
                    sampler_AnimatedRefractionNormals, normalUV));
                half3 normalWS = normalize(input.normalWS + TransformObjectToWorldDir(normalTS) * 0.25);
                half3 viewDirection = SafeNormalize(GetWorldSpaceViewDir(input.positionWS));
                if (dot(normalWS, viewDirection) < 0) normalWS = -normalWS;

                float ior = max(1.001, _RefractionIndex);
                float f0 = (ior - 1.0) / (ior + 1.0);
                f0 *= f0;
                float fresnel = lerp(f0, 1.0, pow(1.0 - saturate(dot(normalWS, viewDirection)), 5.0));
                float absorption = 1.0 - exp(-thickness / max(0.01, _RefractionDistance));
                float2 distortion = normalTS.xy * _AnimatedStrength * 0.025;
                float2 refractedUV = saturate(screenUV + distortion);
                if (LinearEyeDepth(SampleSceneDepth(refractedUV), _ZBufferParams) < surfaceDepth)
                    refractedUV = screenUV;

                half3 refracted = SampleSceneColor(refractedUV);
                half3 reflected = GlossyEnvironmentReflection(reflect(-viewDirection, normalWS),
                    1.0 - saturate(_Smoothness), 1.0);
                half3 water = lerp(refracted * _Color.rgb, reflected + _EmissionColor.rgb, fresnel);
                float alpha = saturate(max(_Color.a, 0.04 + fresnel * 0.65 + absorption * 0.15));
                return half4(water, alpha);
            }
            ENDHLSL
        }
    }
}
