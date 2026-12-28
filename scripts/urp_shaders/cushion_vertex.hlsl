// FishVehiculeSquasher moves this sphere. Vertex red marks the soft part.
float3 pressed = TransformObjectToWorld(a.position);
float3 away = pressed - _MaskObjectPosition;
float reach = length(away);
float squash = (1 - saturate((reach - _MaskRadius) / max(0.0001, 1 - _MaskHardness))) * a.color.r;
pressed += squash * (_MaskRadius - reach) * away / max(0.0001, reach);
a.position = TransformWorldToObject(pressed);
