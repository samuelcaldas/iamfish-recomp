Shader "IAmFish/StencilOnly"
{
    // The original water masks only mark the stencil buffer. URP passes do not read it yet, so nothing is drawn.
    SubShader {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="Transparent" "RenderType"="Transparent" }
        Pass {
            Tags { "LightMode"="UniversalForward" }
            ZWrite Off ColorMask 0
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            float4 vert(float3 position : POSITION) : SV_POSITION { return TransformObjectToHClip(position); }
            half4 frag() : SV_Target { return 0; }
            ENDHLSL
        }
    }
}
