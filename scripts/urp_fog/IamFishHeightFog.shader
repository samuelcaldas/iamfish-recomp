Shader "Hidden/IAmFish/ExperimentalHeightFog"
{
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" }
        Pass
        {
            ZWrite Off ZTest Always Cull Off
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #pragma target 3.5
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"
            #include "Packages/com.unity.render-pipelines.core/ShaderLibrary/VolumeRendering.hlsl"
            TEXTURE2D_X(_IamFishSceneColor);
            SAMPLER(sampler_IamFishSceneColor);
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            TEXTURECUBE(_SkyCube);
            SAMPLER(sampler_SkyCube);
            float4 _Params, _Mode, _FogColor, _Albedo, _Tint, _Zenith, _Ground, _Horizon;
            float _Rotation, _SkyGain, _Diffusion, _DiagnosticMode, _DepthReversedZ;
            float3 skyColor(float3 ray) {
                if (_Mode.x == 1) {
                    float c = cos(_Rotation), s = sin(_Rotation);
                    ray.xz = mul(float2x2(c,-s,s,c), ray.xz);
                    return SAMPLE_TEXTURECUBE_LOD(_SkyCube, sampler_SkyCube, ray, 0).rgb * _SkyGain;
                }
                if (_Mode.x == 0) return GlossyEnvironmentReflection(ray, 0.5, 1);
                float t = pow(saturate(abs(ray.y)), max(0.01, _Diffusion));
                return lerp(_Horizon.rgb, ray.y < 0 ? _Ground.rgb : _Zenith.rgb, t) * _SkyGain;
            }
            struct Attributes { uint vertexID : SV_VertexID; };
            struct Varyings { float4 positionCS : SV_POSITION; float2 uv : TEXCOORD0; };
            Varyings Vert(Attributes input)
            {
                Varyings output;
                output.positionCS = GetFullScreenTriangleVertexPosition(input.vertexID);
                output.uv = GetFullScreenTriangleTexCoord(input.vertexID);
                return output;
            }
            half4 Frag(Varyings input) : SV_Target
            {
                float2 screenUV = GetNormalizedScreenSpaceUV(input.positionCS);
                float depth = SampleSceneDepth(screenUV);
                bool background = _DepthReversedZ > 0.5
                    ? depth <= 0.000001
                    : depth >= 0.999999;
                if (_DiagnosticMode > 2.5)
                    return SAMPLE_TEXTURE2D_X(_IamFishSceneColor, sampler_IamFishSceneColor, input.uv);
                if (_DiagnosticMode > 1.5)
                {
                    float maskSignal = background ? 64.0 : 0.0;
                    return half4(maskSignal, maskSignal, maskSignal, 1);
                }
                if (_DiagnosticMode > 0.5)
                    return half4(depth, depth, depth, 1);
                half4 scene = SAMPLE_TEXTURE2D_X(_IamFishSceneColor, sampler_IamFishSceneColor, input.uv);
                float reconstructionDepth = background ? 0.5 : depth;
                float3 world = ComputeWorldSpacePosition(screenUV, reconstructionDepth, UNITY_MATRIX_I_VP);
                float3 ray = world - _WorldSpaceCameraPos;
                float rayLength = length(ray);
                if (!(rayLength > 0.0001) || rayLength > 1e20) return scene;
                ray /= rayLength;
                float3 sky = skyColor(ray);
                if (background && _Mode.x != 0) scene.rgb = sky;
                if (_Params.z <= 0.0) return scene;

                float fogDistance = background ? max(0.0, _Params.w) : min(rayLength, _Params.w);
                float2 heightExponents = float2(rcp(_Params.y), _Params.y);
                float opticalDepth = OpticalDepthHeightFog(_Params.z, _Params.x,
                    heightExponents, ray.y, _WorldSpaceCameraPos.y, fogDistance);
                float opacity = 1.0 - exp(-max(0.0, opticalDepth));
                float3 fog = _Mode.y == 1 ? sky * _Tint.rgb : _FogColor.rgb;
                if (_Mode.z > 0) {
                    Light main = GetMainLight();
                    float g = _Mode.w;
                    float phase = (1 - g*g) / (4 * PI * pow(max(0.001, 1+g*g-2*g*dot(ray,main.direction)), 1.5));
                    fog = _Albedo.rgb * (fog + phase * main.color);
                }
                scene.rgb = lerp(scene.rgb, fog, opacity);
                return scene;
            }
            ENDHLSL
        }
    }
}
