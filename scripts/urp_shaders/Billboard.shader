// Light glow billboard, ported from IamFish/Lighting/unlit-billboard.
// The original writes display-referred colour, so the pass cancels the camera post exposure (ADR 0004).
Shader "IAmFish/Billboard"
{
    Properties {
        _Color ("Color", Color) = (1,1,1,1)
        _Intensity ("Intensity", Float) = 1
        _Density ("Density", Float) = 0.15
        _HorizontalSize ("Horizontal size", Float) = 1
        _VerticalSize ("Vertical size", Float) = 1
        _CameraOffset ("Offset towards the camera", Float) = 0
        [Toggle(DEPTHFADE_ON)] _DepthFade ("Depth fade", Float) = 0
        _Depth ("Depth fade distance", Float) = 0.5
        _Opacity ("Depth fade opacity", Float) = 1
        [Toggle(DISTFADE_ON)] _DistanceFade ("Distance fade", Float) = 0
        _NearDistFade ("Near fade start", Float) = 0.5
        _NearFadeTransition ("Near fade end", Float) = 2.5
        _FarDistFade ("Far fade end", Float) = 40
        _FarFadeTransition ("Far fade start", Float) = 30
        [Toggle(DISTSCALE_ON)] _DistanceScale ("Distance scale", Float) = 0
        _NearDistScale ("Near scale start", Float) = 0.5
        _NearDistScaleTransition ("Near scale end", Float) = 1.5
        _FarDistScale ("Far scale end", Float) = 40
        _SrcBlend ("Source blend", Float) = 1
        _DstBlend ("Destination blend", Float) = 10
    }
    SubShader {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="Transparent" "RenderType"="Transparent" "DisableBatching"="True" }
        Pass {
            Tags { "LightMode"="UniversalForward" }
            Blend [_SrcBlend] [_DstBlend] ZWrite Off Cull Off
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.5
            #pragma shader_feature_local DEPTHFADE_ON
            #pragma shader_feature_local DISTFADE_ON
            #pragma shader_feature_local DISTSCALE_ON
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"
            #include "Packages/com.unity.render-pipelines.core/ShaderLibrary/Color.hlsl"
            CBUFFER_START(UnityPerMaterial)
            half4 _Color;
            float _Intensity, _Density, _HorizontalSize, _VerticalSize, _CameraOffset, _Depth, _Opacity;
            float _NearDistFade, _NearFadeTransition, _FarDistFade, _FarFadeTransition;
            float _NearDistScale, _NearDistScaleTransition, _FarDistScale;
            float _DepthFade, _DistanceFade, _DistanceScale, _SrcBlend, _DstBlend;
            CBUFFER_END
            float _IamFishUnlitScale; // 2^-postExposure of the camera, 0 until the renderer feature runs

            struct Varyings {
                float4 pos : SV_POSITION; float2 uv : TEXCOORD0; float2 fade : TEXCOORD1; // eye depth, distance fade
            };
            // smoothstep() with reversed or equal edges is undefined on some GLES drivers.
            float Ramp(float from, float to, float value) {
                float span = to - from;
                float t = saturate((value - from) / (abs(span) < 0.0001 ? 0.0001 : span));
                return t * t * (3 - 2 * t);
            }
            Varyings vert(float3 position : POSITION, float2 uv : TEXCOORD0) {
                Varyings o;
                float3 origin = float3(UNITY_MATRIX_M._m03, UNITY_MATRIX_M._m13, UNITY_MATRIX_M._m23);
                float3 centre = origin + SafeNormalize(_WorldSpaceCameraPos - origin) * _CameraOffset;
                float range = distance(centre, _WorldSpaceCameraPos);
                float3 size = float3(length(UNITY_MATRIX_M._m00_m10_m20) * _HorizontalSize,
                                     length(UNITY_MATRIX_M._m01_m11_m21) * _VerticalSize, length(UNITY_MATRIX_M._m02_m12_m22));
                #if defined(DISTSCALE_ON)
                size *= Ramp(_FarDistScale, _FarFadeTransition, range) * Ramp(_NearDistScale, _NearDistScaleTransition, range);
                #endif
                float3 world = centre + mul((float3x3)UNITY_MATRIX_I_V, position * size);
                o.pos = TransformWorldToHClip(world);
                o.uv = uv;
                o.fade = float2(-TransformWorldToView(world).z, 1);
                #if defined(DISTFADE_ON)
                o.fade.y = Ramp(_FarDistFade, _FarFadeTransition, range) * Ramp(_NearDistFade, _NearFadeTransition, range);
                #endif
                return o;
            }
            half4 frag(Varyings i) : SV_Target {
                float opacity = i.fade.y;
                #if defined(DEPTHFADE_ON)
                float scene = LinearEyeDepth(SampleSceneDepth(GetNormalizedScreenSpaceUV(i.pos)), _ZBufferParams);
                opacity *= saturate((scene - i.fade.x) / max(_Depth, 0.001)) * _Opacity;
                #endif
                float edge = min(1, PositivePow(2 * length(i.uv - 0.5), _Density));
                float alpha = saturate(_Intensity) * (1 - SRGBToLinear(edge)) * saturate(opacity);
                clip(alpha - 0.001);
                // The graph multiplies by opacity and the HDRP blend mode multiplies again.
                float scale = _IamFishUnlitScale > 0 ? _IamFishUnlitScale : 1;
                return half4(_Color.rgb * (_Intensity * alpha * alpha * scale), alpha);
            }
            ENDHLSL
        }
    }
}
