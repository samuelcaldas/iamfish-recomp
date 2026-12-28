                if (_Surface != 0 && _RefractionModel != 0)
                    lit = half4(lit.rgb + SceneThroughWater(i, data.normalWS, data.viewDirectionWS) * (1 - surface.alpha), 1);
