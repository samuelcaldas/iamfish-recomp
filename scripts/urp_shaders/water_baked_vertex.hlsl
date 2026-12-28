// Splash pieces scale and travel from a centre baked in the vertex colour.
float3 centre = (a.color.rgb * 2 - 1) * _localBounds.xyz * float3(1, 1, -1) + _boundsCenter.xyz;
a.position += a.position * _elementScale + centre * (_elementTranslation - _elementScale + 1);
