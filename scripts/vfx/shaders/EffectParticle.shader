// Particle layer of a VFX Graph fallback (ADR 0005). Inputs come from scripts/vfx/runtime/LayerMaterials.cs.
// Uses uniforms instead of keywords, so that no variant can be stripped from a player.
Shader "IAmFish/EffectParticle"
{
    Properties {
        [NoScaleOffset] _MainTex ("Image", 2D) = "white" {}
        [NoScaleOffset] _Ramp ("Colour over the particle's life", 2D) = "white" {}
        _ColorScale ("Colour scale", Float) = 1
        _Lit ("Lit", Float) = 0
        _Premultiplied ("Premultiplied", Float) = 0
        _AlphaFromRed ("Shape in the red channel", Float) = 0
        _AlphaScale ("Opacity scale", Float) = 1
        _SrcBlend ("Source blend", Float) = 5
        _DstBlend ("Destination blend", Float) = 10
    }
    SubShader {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="Transparent" "RenderType"="Transparent" }
        Pass {
            Tags { "LightMode"="UniversalForward" }
            Blend [_SrcBlend] [_DstBlend], Zero OneMinusSrcAlpha
            ZWrite Off
            Cull Off
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.5
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            TEXTURE2D(_MainTex); SAMPLER(sampler_MainTex);
            TEXTURE2D(_Ramp); SAMPLER(sampler_Ramp);
            CBUFFER_START(UnityPerMaterial)
            float _ColorScale, _Lit, _Premultiplied, _AlphaFromRed, _AlphaScale, _SrcBlend, _DstBlend;
            CBUFFER_END
            float _IamFishUnlitScale; // 2^-postExposure: HDRP does not expose unlit colour (ADR 0004)

            struct Attributes {
                float3 position : POSITION; float3 normal : NORMAL; half4 color : COLOR;
                float3 uvAndAge : TEXCOORD0;
            };
            struct Varyings {
                float4 pos : SV_POSITION; float2 uv : TEXCOORD0; half3 light : TEXCOORD1; half4 color : COLOR;
            };

            // Half-wrapped sun plus ambient, per vertex. Enough for small tumbling particles.
            half3 ParticleLight(float3 normal) {
                Light sun = GetMainLight();
                half wrapped = saturate(dot(normal, sun.direction) * 0.5 + 0.5);
                return SampleSH(normal) + sun.color * wrapped;
            }

            Varyings vert(Attributes a) {
                Varyings o;
                o.pos = TransformObjectToHClip(a.position);
                o.uv = a.uvAndAge.xy;
                half4 ramp = SAMPLE_TEXTURE2D_LOD(_Ramp, sampler_Ramp, float2(a.uvAndAge.z, 0.5), 0);
                o.color = a.color * half4(ramp.rgb * _ColorScale, ramp.a);
                float unlit = _IamFishUnlitScale > 0 ? _IamFishUnlitScale : 1;
                o.light = _Lit > 0.5 ? ParticleLight(TransformObjectToWorldNormal(a.normal)) : unlit.xxx;
                return o;
            }

            half4 frag(Varyings i) : SV_Target {
                half4 image = SAMPLE_TEXTURE2D(_MainTex, sampler_MainTex, i.uv);
                image = _AlphaFromRed > 0.5 ? half4(1, 1, 1, image.r * image.a) : image;
                half4 shown = image * i.color;
                shown.rgb *= i.light * (_Premultiplied > 0.5 ? i.color.a : 1);
                shown.a = saturate(shown.a * _AlphaScale);
                return shown;
            }
            ENDHLSL
        }
    }
}
