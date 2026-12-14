# Menu vegetation migration

## Evidence

In `MainMenuEnvironment.unity`, several renderers named `oceanplants_long` use `leafyboiz.mat` or `leafyboiz_orange.mat`. Both materials include `Texture2D_8ED1370B` and `Color_12311D30`, unique properties of the extracted `Shader Graphs/Tree` shader. Its property list names `Color_12311D30` “Color”, describes `_AlphaCutoffEnable` as enabled by default, and names `Texture2D_8ED1370B` “Texture”. AssetRipper replaced the original shader code with a dummy, so the original graph's operations and cutoff threshold are not recoverable from the exported code alone.

The materials reference `aquarium_decoration_plants_mat_d.png` (`faffeffc9d2f2f34faf8387901d20495`), a grayscale atlas with substantial transparent regions and antialiased edges. The current URP/Lit materials bind that atlas but do not enable `_ALPHATEST_ON`; the opaque surface therefore draws texture RGB in transparent atlas regions. Their `_BaseColor` is the same HDRP-derived green even though the graph's color input differs between green and orange variants. `leafyboiz 1.mat` has the same source graph properties and atlas. The graph color's alpha is zero for two variants; treating this as surface opacity would make those leaves invisible.

`oceanplants_fat` instead uses `aquarium_decoration_plants_mat_0.mat`; its texture property is null. The same atlas is a plausible candidate, but no direct serialized binding was found, so that material requires further evidence before repair.

## Change and acceptance

For the three explicitly identified `leafyboiz` materials only, if the expected graph property and exact atlas GUID are present, preserve the atlas and set an opaque alpha-clipped URP/Lit material. Use the existing cutoff when available; 0.5 is an approximation pending comparison because the source graph implementation was not exported. Copy the RGB of the source graph's Color property to `_BaseColor` while retaining its existing alpha; this approximates the graph's use of the color input, which cannot be established exactly from the dummy exporter. Keep existing culling and rendering queue. Enable the alpha-test keyword and ensure the migration is idempotent. Mismatched source properties or bindings must be flagged rather than guessed.

A structural audit checks that these three materials preserve the source atlas, enable alpha clipping, and retain the intended RGB tint. Passing the audit establishes serialization only. Rebuild and compare menu and all affected levels, including foliage edges, color, translucency, wind and underwater lighting, before visual acceptance. Full graph reconstruction and the unbound `oceanplants_fat` material remain open.
