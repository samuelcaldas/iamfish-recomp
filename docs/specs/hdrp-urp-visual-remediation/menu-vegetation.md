# Menu vegetation migration

## Evidence

The clean reference contains 31 materials using the extracted `Shader Graphs/Tree` shader. Its property list names `Color_12311D30` “Color” and `Texture2D_8ED1370B` “Texture”. AssetRipper replaced the original shader code with a dummy, so the original graph's operations and tint multiplication are not recoverable from the exported code alone. In the current export, 30 materials have a populated graph texture; one material (`aquarium_decoration_plants_mat_0.mat`, used by `oceanplants_fat`) has a null texture.

The leafy menu materials reference `aquarium_decoration_plants_mat_d.png`, a grayscale atlas with substantial transparent regions and antialiased edges. Several other Tree materials have their own authored atlases. The graph Color's alpha is zero for multiple variants; treating that value as surface opacity would make those leaves invisible. The previously confirmed three `leafyboiz` materials also have alpha clipping disabled in their source material despite transparent atlas regions.

`oceanplants_fat` instead uses `aquarium_decoration_plants_mat_0.mat`; its texture property is null. The same atlas is a plausible candidate, but no direct serialized binding was found, so that material requires further evidence before repair.

## Change and acceptance

For all Tree materials with a populated `Texture2D_8ED1370B`, copy the graph Color RGB to URP/Lit's `_BaseColor` only when the resolved texture reference, scale, and offset exactly match the migrated `_BaseMap`. Preserve the target alpha; add missing `_BaseColor` with alpha 1 so the graph color's zero alpha is not treated as opacity. Continue using the source `_AlphaCutoffEnable` and authored cutoff. Retain the narrow alpha-clip repair for the three `leafyboiz` materials with the verified grayscale atlas. The null-texture `aquarium_decoration_plants_mat_0` is left unchanged. This source-scoped conversion is idempotent; it does not reconstruct the missing graph code or prove the Color node's exact use.

A structural audit checks the matched Tree texture bindings, RGB tint, source alpha-clip state, and the three explicit `leafyboiz` alpha-clip repairs. Passing establishes serialization only. Rebuild and compare menu and all affected levels, including foliage edges, color, translucency, wind and underwater lighting, before visual acceptance. Full graph reconstruction, visual acceptance, and the unbound `oceanplants_fat` material remain open.
