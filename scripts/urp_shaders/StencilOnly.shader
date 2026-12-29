Shader "IAmFish/StencilOnly"
{
    // Water walls that draw no color: they mark where IAmFish/BowlWater may show its surface.
    Properties {
        [NoScaleOffset] _WaterHeight ("Water height", 2D) = "white" {}
        _FluidExtents ("Fluid extents", Vector) = (0,0,0,0)
        _FluidBoundsOffset ("Fluid bounds offset", Vector) = (0,0,0,0)
        _CullModeForward ("Cull", Float) = 2
        _CustomStencilWriteMask ("Stencil write mask", Float) = 128
        _CustomStencilWriteValue ("Stencil value", Float) = 128
    }
    SubShader {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="Transparent" "RenderType"="Transparent" }
        Pass {
            Tags { "LightMode"="UniversalForward" }
            ZWrite Off ColorMask 0 Cull [_CullModeForward]
            Stencil { Ref [_CustomStencilWriteValue] WriteMask [_CustomStencilWriteMask] Comp Always Pass Replace }
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            TEXTURE2D(_WaterHeight);
            SAMPLER(sampler_WaterHeight);
            CBUFFER_START(UnityPerMaterial)
            float4 _FluidExtents, _FluidBoundsOffset;
            float _CullModeForward, _CustomStencilWriteMask, _CustomStencilWriteValue;
            CBUFFER_END
            struct Varyings { float4 pos : SV_POSITION; float3 world : TEXCOORD0; };

            Varyings vert(float3 position : POSITION) {
                Varyings o;
                o.world = TransformObjectToWorld(position);
                o.pos = TransformWorldToHClip(o.world);
                return o;
            }

            half4 frag(Varyings i) : SV_Target {
                float3 middle = TransformObjectToWorld(_FluidBoundsOffset.xyz);
                float2 uv = (i.world.xz - middle.xz + _FluidExtents.xz) / max(2 * _FluidExtents.xz, 0.0001);
                float height = SAMPLE_TEXTURE2D(_WaterHeight, sampler_WaterHeight, uv).r;
                clip(middle.y + (height * 2 - 1) * _FluidExtents.y - i.world.y);
                return 0;
            }
            ENDHLSL
        }
    }
}
