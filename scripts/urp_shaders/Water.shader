Shader "IAmFish/Water"
{
    Properties {
        _BaseColor ("Shallow", Color) = (0.3,0.6,0.7,0.4)
        _DepthColor ("Deep", Color) = (0.04,0.23,0.28,1)
        _DepthLength ("Absorption length", Float) = 20
        Vector1_11D0081E ("Refraction index", Float) = 1.333
        Vector1_526A3662 ("Smoothness", Float) = 0.9
        Vector1_CD982C23 ("Foam tile size", Float) = 1
        Vector1_07bb40772da74223ad0bcf9f27eea361 ("Foam speed", Float) = 0
        [HDR] Color_866AC131 ("Foam color", Color) = (1,1,1,1)
        [NoScaleOffset] Texture2D_898B780F ("Foam mask", 2D) = "black" {}
        [NoScaleOffset] Texture2D_f9438c40f3654999aaa1eb29c30a9199 ("Foam noise", 2D) = "white" {}
    }
    SubShader {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="Transparent" "RenderType"="Transparent" }
        Pass {
            Tags { "LightMode"="UniversalForward" }
            ZWrite Off Cull Off Blend SrcAlpha OneMinusSrcAlpha
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.5
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareOpaqueTexture.hlsl"
            TEXTURE2D(Texture2D_898B780F);
            TEXTURE2D(Texture2D_f9438c40f3654999aaa1eb29c30a9199);
            SAMPLER(sampler_Texture2D_898B780F);
            CBUFFER_START(UnityPerMaterial)
            float4 _BaseColor, _DepthColor, Color_866AC131;
            float _DepthLength, Vector1_11D0081E, Vector1_526A3662, Vector1_CD982C23;
            float Vector1_07bb40772da74223ad0bcf9f27eea361;
            CBUFFER_END
            float4 _IamFishScreen, _IamFishIndirect;
            struct Varyings { float4 pos : SV_POSITION; float3 world : TEXCOORD0; float3 normal : TEXCOORD1; };
            Varyings vert(float3 pos : POSITION, float3 normal : NORMAL) {
                Varyings o;
                o.world = TransformObjectToWorld(pos);
                o.pos = TransformWorldToHClip(o.world);
                o.normal = TransformObjectToWorldNormal(normal);
                return o;
            }
            half4 frag(Varyings i) : SV_Target {
                float2 uv = GetNormalizedScreenSpaceUV(i.pos);
                float surface = -TransformWorldToView(i.world).z;
                float thickness = max(0, LinearEyeDepth(SampleSceneDepth(uv), _ZBufferParams) - surface);
                float3 view = SafeNormalize(GetWorldSpaceViewDir(i.world));
                float3 n = normalize(i.normal);
                if (dot(n, view) < 0) n = -n;
                float ior = max(1.001, Vector1_11D0081E);
                float r = (ior - 1) / (ior + 1);
                float fresnel = lerp(r*r, 1, pow(1 - saturate(dot(n, view)), 5));
                float2 offset = mul((float3x3)UNITY_MATRIX_V, n).xy * (1 - 1/ior) * saturate(thickness) * 0.06;
                float edgeDistance = min(min(uv.x, uv.y), min(1-uv.x, 1-uv.y));
                offset *= saturate(edgeDistance / max(0.0001, _IamFishScreen.w));
                float2 distorted = saturate(uv + offset);
                if (LinearEyeDepth(SampleSceneDepth(distorted), _ZBufferParams) < surface) distorted = uv;
                float absorption = 1 - exp(-thickness / max(0.01, _DepthLength));
                half3 tint = lerp(_BaseColor.rgb, _DepthColor.rgb, absorption);
                half3 refracted = lerp(SampleSceneColor(distorted), tint, saturate(_BaseColor.a + absorption));
                half3 reflected = GlossyEnvironmentReflection(reflect(-view, n), 1-saturate(Vector1_526A3662), 1);
                reflected *= lerp(1, _IamFishIndirect.y, _IamFishIndirect.w);
                if (_IamFishScreen.x > 0) {
                    float3 dir = reflect(-view, n);
                    [loop] for (int stepIndex = 1; stepIndex <= 16; ++stepIndex) {
                        float3 rayPoint = i.world + dir * (0.1 * stepIndex * stepIndex);
                        float4 clipPos = ComputeScreenPos(TransformWorldToHClip(rayPoint));
                        float2 rayUV = clipPos.xy / max(0.001, clipPos.w);
                        if (clipPos.w <= 0 || any(rayUV < 0) || any(rayUV > 1)) break;
                        float delta = -TransformWorldToView(rayPoint).z - LinearEyeDepth(SAMPLE_TEXTURE2D_X_LOD(_CameraDepthTexture, sampler_CameraDepthTexture, rayUV, 0).r, _ZBufferParams);
                        if (delta >= 0 && delta <= _IamFishScreen.z) {
                            float border = min(min(rayUV.x, rayUV.y), min(1-rayUV.x, 1-rayUV.y));
                            reflected = lerp(reflected, SAMPLE_TEXTURE2D_X_LOD(_CameraOpaqueTexture, sampler_CameraOpaqueTexture, rayUV, 0).rgb, saturate(border / max(0.001, _IamFishScreen.y)));
                            break;
                        }
                    }
                }
                float2 foamUV = i.world.xz / max(0.01, Vector1_CD982C23);
                foamUV.x += _Time.y * Vector1_07bb40772da74223ad0bcf9f27eea361;
                half noise = SAMPLE_TEXTURE2D(Texture2D_f9438c40f3654999aaa1eb29c30a9199, sampler_Texture2D_898B780F, foamUV).r;
                half foam = SAMPLE_TEXTURE2D(Texture2D_898B780F, sampler_Texture2D_898B780F, foamUV + noise * 0.05).r;
                half edge = foam * (1 - smoothstep(0, 0.3, thickness));
                return half4(lerp(lerp(refracted, reflected, fresnel), Color_866AC131.rgb, edge), saturate(thickness * 50));
            }
            ENDHLSL
        }
    }
}
