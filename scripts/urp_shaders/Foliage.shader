Shader "IAmFish/Foliage"
{
    Properties {
        [NoScaleOffset] _agt ("AO, gloss and thickness", 2D) = "white" {}
        [NoScaleOffset] _windMap ("Wind map", 2D) = "bump" {}
        [NoScaleOffset] _baseColourMaskAlpha ("Base color and alpha mask", 2D) = "white" {}
        [NoScaleOffset] _normalMap ("Normal map", 2D) = "bump" {}
        _tintR ("Leaf tint", Color) = (0.3095698,0.4056604,0.13777144,1)
        _tintG ("Green tint", Color) = (0,1,0,0)
        _tintB ("Blue tint", Color) = (0,0,1,0)
        _BaseColor ("Base color", Color) = (1,1,1,1)
        _Cutoff ("Alpha cutoff", Range(0,1)) = 0.5
        _glossMin ("Minimum gloss", Range(0,1)) = 0
        _glossMax ("Maximum gloss", Range(0,1)) = 0.5
        _windNoiseIntensity ("Wind noise intensity", Float) = 1
        _windNoiseScale ("Wind noise scale", Float) = 0.1
        _windNoiseFrequency ("Wind noise frequency", Float) = 0.1
        _windIntensity ("Wind intensity", Float) = 0.25
        _windScale ("Wind scale", Float) = 0.08
        _windSpeedX ("Wind speed x", Float) = 0.1
        _windSpeedZ ("Wind speed z", Float) = 0.25
        _windDirection ("Wind direction", Range(0,360)) = 0
        _windGustMin ("Wind gust minimum", Range(0,5)) = 0.8
        _windGustMax ("Wind gust maximum", Range(0,5)) = 1.5
        _windGustFrequency ("Wind gust frequency", Float) = 0.15
        _normalMapStrength ("Normal map strength", Float) = 1
    }
    SubShader {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="AlphaTest" "RenderType"="TransparentCutout" }
        Pass {
            Tags { "LightMode"="UniversalForward" }
            Cull Off
            ZWrite On
            AlphaToMask On
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.5
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile _ _ADDITIONAL_LIGHTS
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            TEXTURE2D(_agt);
            TEXTURE2D(_windMap);
            TEXTURE2D(_baseColourMaskAlpha);
            TEXTURE2D(_normalMap);
            SAMPLER(sampler_agt);
            SAMPLER(sampler_windMap);
            SAMPLER(sampler_baseColourMaskAlpha);
            SAMPLER(sampler_normalMap);
            CBUFFER_START(UnityPerMaterial)
            half4 _tintR, _tintG, _tintB, _BaseColor;
            float _Cutoff, _glossMin, _glossMax, _windNoiseIntensity;
            float _windNoiseScale, _windNoiseFrequency, _windIntensity, _windScale;
            float _windSpeedX, _windSpeedZ, _windDirection, _windGustMin;
            float _windGustMax, _windGustFrequency, _normalMapStrength;
            CBUFFER_END
            struct Attributes {
                float3 positionOS : POSITION;
                float3 normalOS : NORMAL;
                float4 tangentOS : TANGENT;
                float2 uv : TEXCOORD0;
                half4 color : COLOR;
            };
            struct Varyings {
                float4 positionCS : SV_POSITION;
                float3 positionWS : TEXCOORD0;
                float2 uv : TEXCOORD1;
                half3 normalWS : TEXCOORD2;
                half4 tangentWS : TEXCOORD3;
                half4 color : COLOR;
            };
            Varyings vert(Attributes input) {
                Varyings output;
                float3 positionWS = TransformObjectToWorld(input.positionOS);
                half3 windSample = UnpackNormal(SAMPLE_TEXTURE2D_LOD(_windMap, sampler_windMap, input.uv, 0));
                float phase = _Time.y * (_windSpeedX + _windSpeedZ) +
                    (positionWS.x + positionWS.z) * _windNoiseFrequency;
                float gust = lerp(_windGustMin, _windGustMax, 0.5 + 0.5 * sin(phase * max(0.01, _windGustFrequency)));
                float bend = sin(phase + windSample.x * _windNoiseIntensity) * _windIntensity * _windScale * gust;
                float3 direction = float3(sin(radians(_windDirection)), 0, cos(radians(_windDirection)));
                positionWS += direction * bend * saturate(input.positionOS.y);
                output.positionWS = positionWS;
                output.positionCS = TransformWorldToHClip(positionWS);
                output.normalWS = TransformObjectToWorldNormal(input.normalOS);
                output.tangentWS = half4(TransformObjectToWorldDir(input.tangentOS.xyz), input.tangentOS.w * GetOddNegativeScale());
                output.uv = input.uv;
                output.color = input.color;
                return output;
            }
            half4 frag(Varyings input) : SV_Target {
                half4 surface = SAMPLE_TEXTURE2D(_baseColourMaskAlpha, sampler_baseColourMaskAlpha, input.uv);
                clip(surface.a - _Cutoff);
                half3 mask = surface.rgb;
                half3 tint = lerp(_tintR.rgb, _tintG.rgb, saturate(mask.g));
                tint = lerp(tint, _tintB.rgb, saturate(mask.b));
                half3 albedo = surface.rgb * tint * _BaseColor.rgb;
                half4 agt = SAMPLE_TEXTURE2D(_agt, sampler_agt, input.uv);
                half3 normalTS = UnpackNormalScale(SAMPLE_TEXTURE2D(_normalMap, sampler_normalMap, input.uv), _normalMapStrength);
                half3 bitangent = cross(input.normalWS, input.tangentWS.xyz) * input.tangentWS.w;
                half3 normalWS = NormalizeNormalPerPixel(TransformTangentToWorld(normalTS,
                    half3x3(input.tangentWS.xyz, bitangent, input.normalWS)));
                InputData data = (InputData)0;
                data.positionWS = input.positionWS;
                data.normalWS = normalWS;
                data.viewDirectionWS = SafeNormalize(GetWorldSpaceViewDir(input.positionWS));
                data.shadowCoord = TransformWorldToShadowCoord(input.positionWS);
                data.bakedGI = SampleSH(normalWS);
                data.normalizedScreenSpaceUV = GetNormalizedScreenSpaceUV(input.positionCS);
                data.shadowMask = 1;
                half smoothness = lerp(_glossMin, _glossMax, agt.g);
                half occlusion = agt.r;
                return UniversalFragmentPBR(data, albedo, agt.g, half3(0,0,0), smoothness, occlusion, 0, 1);
            }
            ENDHLSL
        }
    }
}
