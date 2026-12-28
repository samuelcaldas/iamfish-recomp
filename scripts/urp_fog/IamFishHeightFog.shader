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
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"
            #include "Packages/com.unity.render-pipelines.core/ShaderLibrary/VolumeRendering.hlsl"
            TEXTURE2D_X(_IamFishSceneColor);
            SAMPLER(sampler_IamFishSceneColor);
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            TEXTURECUBE(_SkyCube);
            SAMPLER(sampler_SkyCube);
            TEXTURECUBE(_SpaceCube);
            SAMPLER(sampler_SpaceCube);
            float4 _Params, _Mode, _FogColor, _Albedo, _Tint, _FogRange, _Ambient;
            float _Rotation, _SkyGain, _DiagnosticMode, _DepthReversedZ;
            // The small cube already holds the sky in scene units; only the authored panorama needs more detail.
            float3 SkyColor(float3 ray, float mip)
            {
                float3 color = SAMPLE_TEXTURECUBE_LOD(_SkyCube, sampler_SkyCube, ray, mip).rgb;
                if (_Mode.x == 0) color = GlossyEnvironmentReflection(ray, 0.5, 1);
                return color;
            }
            float3 Background(float3 ray)
            {
                float3 color = SkyColor(ray, 0);
                float c = cos(_Rotation), s = sin(_Rotation);
                ray.xz = mul(float2x2(c, -s, s, c), ray.xz);
                if (_Mode.x == 1) color = SAMPLE_TEXTURECUBE_LOD(_SpaceCube, sampler_SpaceCube, ray, 0).rgb * _SkyGain;
                return color;
            }
            // Part of the fog in front of the surface that the sun reaches.
            float SunInFog(float3 ray, float range, float2 pixel)
            {
                #if defined(SHADER_API_GLES3)
                const int steps = 4;
                #else
                const int steps = 8;
                #endif
                float lit = 0, jitter = InterleavedGradientNoise(pixel, 0);
                for (int index = 0; index < steps; index++)
                {
                    float3 position = _WorldSpaceCameraPos + ray * range * (index + jitter) / steps;
                    lit += MainLightRealtimeShadow(TransformWorldToShadowCoord(position));
                }
                return lit / steps;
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
                #if !UNITY_REVERSED_Z
                // OpenGL stores depth as 0..1 but its clip space runs from -1 to 1.
                reconstructionDepth = lerp(UNITY_NEAR_CLIP_VALUE, 1, reconstructionDepth);
                #endif
                float3 world = ComputeWorldSpacePosition(screenUV, reconstructionDepth, UNITY_MATRIX_I_VP);
                float3 ray = world - _WorldSpaceCameraPos;
                float rayLength = length(ray);
                if (!(rayLength > 0.0001) || rayLength > 1e20) return scene;
                ray /= rayLength;
                if (background && _Mode.x != 0) scene.rgb = Background(ray);
                if (_Params.z <= 0.0) return scene;

                float fogDistance = background ? max(0.0, _Params.w) : min(rayLength, _Params.w);
                float2 heightExponents = float2(rcp(_Params.y), _Params.y);
                float range = _Mode.z > 0 ? min(fogDistance, _FogRange.x) : 0;
                float3 through = exp(-max(0.0, float3(
                    OpticalDepthHeightFog(_Params.z, _Params.x, heightExponents, ray.y, _WorldSpaceCameraPos.y, range),
                    OpticalDepthHeightFog(_Params.z, _Params.x, heightExponents, ray.y, _WorldSpaceCameraPos.y, fogDistance), 0)));
                float near = 1.0 - through.x, far = max(0.0, through.x - through.y);

                // Beyond the volumetric range HDRP showed the sky itself, blurred more the closer the surface is.
                float mip = (1.0 - _FogRange.y * saturate((fogDistance - _FogRange.z) / (_FogRange.w - _FogRange.z))) * 6.0;
                float3 distant = _Mode.y == 1 ? SkyColor(ray, mip) * _Tint.rgb : _FogColor.rgb;
                float3 fog = 0;
                if (_Mode.z > 0)
                {
                    distant *= _Albedo.rgb;
                    Light main = GetMainLight();
                    float g = _Mode.w;
                    float phase = (1 - g * g) / (4 * PI * pow(max(0.001, 1 + g * g - 2 * g * dot(ray, main.direction)), 1.5));
                    // URP stores illuminance divided by pi.
                    fog = _Albedo.rgb * (_Ambient.rgb + PI * phase * main.color * SunInFog(ray, range, input.positionCS.xy));
                }
                scene.rgb = scene.rgb * through.y + fog * near + distant * far;
                return scene;
            }
            ENDHLSL
        }
        Pass
        {
            Name "SpaceFace"
            ZWrite Off ZTest Always Cull Off
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #pragma target 3.5
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            TEXTURECUBE(_SpaceCube);
            SAMPLER(sampler_SpaceCube);
            float4 _FaceForward, _FaceRight, _FaceDown;
            float _Rotation, _SkyGain;
            struct Attributes { float4 positionOS : POSITION; float2 uv : TEXCOORD0; };
            struct Varyings { float4 positionCS : SV_POSITION; float2 uv : TEXCOORD0; };
            Varyings Vert(Attributes input)
            {
                Varyings output;
                output.positionCS = TransformObjectToHClip(input.positionOS.xyz);
                output.uv = input.uv;
                return output;
            }
            float4 Frag(Varyings input) : SV_Target
            {
                float2 place = input.uv * 2 - 1;
                float3 ray = normalize(_FaceForward.xyz + _FaceRight.xyz * place.x + _FaceDown.xyz * place.y);
                float c = cos(_Rotation), s = sin(_Rotation);
                ray.xz = mul(float2x2(c, -s, s, c), ray.xz);
                return float4(SAMPLE_TEXTURECUBE_LOD(_SpaceCube, sampler_SpaceCube, ray, 5).rgb * _SkyGain, 1);
            }
            ENDHLSL
        }
        Pass
        {
            Name "ToneCurve"
            ZWrite Off ZTest Always Cull Off
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #pragma target 3.5
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.core/ShaderLibrary/ACES.hlsl"
            #include "Packages/com.unity.render-pipelines.core/ShaderLibrary/Color.hlsl"
            TEXTURE2D(_IamFishToneSource);
            SAMPLER(sampler_PointClamp);
            float4 _ToneCurve;       // x: one over the white point, y: end of the toe, z: start of the shoulder
            float4 _ToneSegments[6]; // toe, middle, shoulder; each as offset and scale, then ln(A) and B
            float _ToneMode;
            struct Attributes { float4 positionOS : POSITION; float2 uv : TEXCOORD0; };
            struct Varyings { float4 positionCS : SV_POSITION; float2 uv : TEXCOORD0; };
            Varyings Vert(Attributes input)
            {
                Varyings output;
                output.positionCS = TransformObjectToHClip(input.positionOS.xyz);
                output.uv = input.uv;
                return output;
            }
            float Segment(float value, float4 place, float2 power)
            {
                float x = (value - place.x) * place.z;
                return (x > 0 ? exp(power.x + power.y * log(x)) : 0) * place.w + place.y;
            }
            float Curve(float value)
            {
                value *= _ToneCurve.x;
                if (value < _ToneCurve.y) return Segment(value, _ToneSegments[0], _ToneSegments[1].xy);
                if (value < _ToneCurve.z) return Segment(value, _ToneSegments[2], _ToneSegments[3].xy);
                return Segment(value, _ToneSegments[4], _ToneSegments[5].xy);
            }
            float4 Frag(Varyings input) : SV_Target
            {
                float3 color = SAMPLE_TEXTURE2D_LOD(_IamFishToneSource, sampler_PointClamp, input.uv, 0).rgb;
                if (_ToneMode > 2.5) color = float3(Curve(color.r), Curve(color.g), Curve(color.b));
                else if (_ToneMode > 1.5) color = AcesTonemap(unity_to_ACES(color));
                else if (_ToneMode > 0.5) color = NeutralTonemap(color);
                return float4(color, 1);
            }
            ENDHLSL
        }
    }
}
