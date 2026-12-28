// Fading LODs shrink towards their pivot. Multi-pivot meshes pick one of three by vertex blue.
float shrink = unity_LODFade.x > 0 ? unity_LODFade.x : 1;
float3 pivot = _LodShrinkPivotOffset0.xyz;
if (_MultiPivot != 0)
    pivot = a.color.b < 0.33 ? pivot : (a.color.b < 0.66 ? _LodShrinkPivotOffset1.xyz : _LodShrinkPivotOffset2.xyz);
a.position = lerp(pivot, a.position, shrink);
