// The pick-up spins and bobs.
float turn = _Time.y * Vector1_8ba9a60d6e7f4b28889fb05869a1bbaf;
a.position.y += 0.1 * Vector1_792ba9e405a14937a32d5c379d47c0ec * (TransformObjectToWorld(a.position).y - _WorldSpaceCameraPos.y + 2 * sin(_Time.y * Vector1_4252f6a524af4109a3f1250ed4591861) - 1);
a.position.xz = float2(cos(turn) * a.position.x + sin(turn) * a.position.z, cos(turn) * a.position.z - sin(turn) * a.position.x);
