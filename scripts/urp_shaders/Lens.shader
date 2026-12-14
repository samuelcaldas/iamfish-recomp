Shader "IAmFish/Lens"
{
    Properties {
        _Smoothness ("Smoothness", Range(0,1)) = 1
        _BaseColor ("Tint", Color) = (1,1,1,0)
    }
    SubShader {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="Transparent" "RenderType"="Transparent" }
        Pass {
            Tags { "LightMode"="UniversalForward" }
            Blend SrcAlpha OneMinusSrcAlpha ZWrite Off Cull Back
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            CBUFFER_START(UnityPerMaterial)
            half _Smoothness;
            half4 _BaseColor;
            CBUFFER_END
            struct Varyings { float4 pos : SV_POSITION; float3 world : TEXCOORD0; float3 normal : TEXCOORD1; };
            Varyings vert(float3 pos : POSITION, float3 normal : NORMAL) {
                Varyings o;
                o.world = TransformObjectToWorld(pos);
                o.pos = TransformWorldToHClip(o.world);
                o.normal = TransformObjectToWorldNormal(normal);
                return o;
            }
            half4 frag(Varyings i) : SV_Target {
                half3 n = normalize(i.normal);
                half3 v = SafeNormalize(GetWorldSpaceViewDir(i.world));
                Light sun = GetMainLight();
                half spec = pow(saturate(dot(n, SafeNormalize(v + sun.direction))), exp2(3 + 6 * _Smoothness));
                half3 reflection = GlossyEnvironmentReflection(reflect(-v,n), 1 - _Smoothness, 1);
                half fresnel = 0.025 + 0.975 * pow(1 - saturate(dot(n,v)), 5);
                return half4(reflection * _BaseColor.rgb + sun.color * spec, saturate(fresnel + spec));
            }
            ENDHLSL
        }
    }
}
