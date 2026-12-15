# Plan: Prioritizing the 588 URP Audit Blockers

- **Status:** P1 ledger and serialized-scene prioritization are implemented. P0 keyboard flow is verified through Saves → MapScene → `Gold_1_Master` and the cutscene Skip button. The Main Menu color-transfer fix restores visible fish color, while the post-cutscene Gold 1 render remains defective. The optimized current-player strict audit completed in 4m51s and reports all 588 baseline records open.
- **Snapshot:** `generated/urp-audit-report-2026-12-14-color-copy-fix-current-player.json` (588 stable baseline IDs, priority and evidence state included). The reviewable [priority queue](priority-queue.csv) was regenerated from this report; its current evidence states distinguish live findings from baseline records that require player evidence.
- **Parent plan:** [HDRP-to-URP remediation plan](plan.md).
- **Evidence:** [visual evidence](visual-evidence.md) and [scene matrix](scene-matrix.md).

## Goal

Resolve the current strict-audit blockers in an order that unlocks runtime validation early, fixes the most visible and widely shared issues first, and preserves evidence for every exception. The audit count is a structural work queue; it is not a count of confirmed visible defects.

## Current blocker ledger

The approved attachment used an earlier 473-item snapshot (314 texture records, 133 Volume records, 17 placeholder-shader materials, and nine pass candidates). The 588-ID baseline remains the queue. The December 14 source scan now has 129 unbound-material files and 109 additional texture-consumer files; 12 placeholder-material references and nine custom-pass candidates remain. The unchanged 588 total includes 196 baseline materials/shader references that no longer appear in the structural scan but still need player evidence. A disappeared finding is not automatically resolved.

The last completed Development Build audit computed 588 open blockers from these disjoint records:

| Records | Count | What the audit sees |
|---|---:|---|
| Unsupported HDRP Volume overrides | 133 | 42 HDRP Fog, 31 VisualEnvironment, 21 HDShadowSettings, 19 IndirectLightingController, 13 PhysicallyBasedSky, 3 SSR, 2 refraction, 1 HDRI Sky, and 1 Gradient Sky components. They occur across 80 referenced profiles. |
| Materials with unbound non-standard texture properties | 129 | Material files with texture properties whose URP shader binding is not established. |
| Additional unverified texture-consumer files | 109 | Consumer files beyond the 129 unbound-material files. The audit lists 223 consumer files total; 114 overlap the unbound-material set, so only 109 are added to the blocker total. |
| Materials referencing placeholder shaders | 12 | These reference assets from the set of 225 placeholder shaders. The shader count alone does not establish player use. |
| Unverified custom-render-pass candidates | 9 | `PreWaterTransparentFX`, `PostWaterTransparentFX`, `WaterDepthPrePass`, `WaterIntersectionMask`, `TranslucentShadowManager`, `TranslucentShadowRenderer`, `WaterMaps`, `WaterForcesService`, and `VehicularWaterArbitrary`. |
| Baseline records awaiting player evidence | 196 | These material and transition shader records no longer match a current structural finding, but remain blocked until player evidence or a reproducible no-runtime-consumer result is recorded. |
| **Total** | **588** | Sum used by the strict audit. |

The baseline contains 588 stable IDs: 429 material/consumer files, 133 Volume components, 17 placeholder-material references, and nine custom-pass candidates. The current live scan detects 392 baseline records; the other 196 remain blocked until player evidence is recorded. Do not add all 223 consumer rows to the 129 unbound-material rows: 114 files overlap.

## Current serialized-scene ranking

The current audit report carries detailed priority fields, source GUID/fileID where available, affected scenes, texture/shader/pass details, and runtime reachability for all 588 stable IDs. The optimized rerun completed in 4m51s; it still reports 588 open records, and this ranking does not close any item.

The reviewable, rank-ordered snapshot is [priority-queue.csv](priority-queue.csv). It includes the 588 open IDs with priority, evidence state, reachability, shared-consumer count, source identity, scene list, and ranking basis. Records missing from the structural scan retain their affected-scene priority and remain blocked until player evidence is recorded. Regenerate it from the latest audit report with `python3 scripts/export_urp_priority_queue.py --report generated/urp-audit-report-2026-12-14-color-copy-fix-current-player.json`.

| Priority detail | Count | Queue |
|---|---:|---|
| P0 | 1 | Restore and verify the UI path before relying on save, map, or gameplay captures. |
| P2.1 | 13 | Unsupported Volume records referenced by MainMenu or Puffer 1. |
| P2.2 | 10 | Volume records referenced by multiple scenes. |
| P2.3 | 110 | Other unsupported Volume records; order by profile reuse and scene review. |
| P3.1 | 58 | Material records referenced by MainMenu or Puffer 1, including records awaiting visual evidence. |
| P3.2 | 165 | Material records shared across multiple serialized consumers or scenes. |
| P3.3 | 171 | Material records with one serialized scene consumer, including records awaiting visual evidence. |
| P3.4 | 4 | Material records under `Resources`; code-loaded use still needs inspection. |
| P3.5 | 31 | Material records with no serialized scene path; runtime use is unverified. |
| P4.1 | 4 | Custom-pass candidates referenced by serialized scenes, including the two priority scenes. |
| P4.3 | 17 | Placeholder-material references under `Resources` or awaiting evidence with no serialized scene path. |
| P4.4 | 5 | Custom-pass candidates with no serialized scene path. |

### P3.1 material mapping progress

The P3.1 binding inventory covers all **58 unique material files** in the priority-scene queue. It resolves **346 non-null migrated texture slots** and **338 source texture slots** to imported files. The source labels support 26 `_BaseMap` candidates, 33 `_BumpMap` candidates, eight HDRP mask-map candidates for `_MetallicGlossMap` plus `_OcclusionMap`, and three TMP atlas bindings; 268 other source slots need a family-specific shader or remain unresolved. These are semantic candidates, not proof that the target shader samples the property or preserves graph behavior: AssetRipper's exported shader bodies are placeholders. Direct renderer references were found for 39 materials; 19 P3.1 materials still need prefab/indirect-consumer tracing.

The shared-material mapping now also covers all **165 P3.2 files**. It adds **1,550 migrated slots** and **1,479 source texture slots**; 160 files have direct renderer names in serialized scenes, and five still require prefab/indirect tracing. Across P3.1/P3.2, the map contains 223 unique materials, 1,896 migrated texture slots, and 1,817 source slots. The strict audit still reports 129 unbound-material files and 109 additional unverified consumer files; no material finding is closed by the inventory. See [priority material binding map](priority-material-binding-map.csv).

**Evidence state:** 196 baseline records no longer appear in the structural scan and still require player evidence. They retain blocked status and are ranked by affected scenes and shared use, so this evidence count overlaps the priority tiers rather than forming a separate lowest-priority bucket.

**Runtime evidence escalation:** the December 14 player maps `fishfoodtub_genericFish_dissovle` and `fishfoodtub_ourFish_dissolve` to `IAmFish/Dissolve`, preserves their three source texture bindings, and exposes `_disolveValue`. The new Gold 1 log no longer has the missing-property warning, but the post-cutscene capture remains pale and close-up. Keep both records open: the property warning is fixed, while the visual cause and result are not confirmed.

The report's reachability scan covers 21 serialized scenes and 455 material/shader/pass targets. Across all baseline rows, 531 have a serialized scene path, 21 are `Resources` runtime candidates, and 36 have no serialized path. The last two groups remain unverified: code-loaded, Addressables, and other string-based references are not ruled out. Scene reachability is a triage signal, not proof that an asset is visible in a particular camera view. The highest shared-consumer examples are `vfx_sewer_bubble.mat` (17 consuming files across 17 scenes), `goldfish_bowl_water_top.mat` (15 files across 12 scenes), and `mat_Bread_pickUp.mat` (15 files across 15 scenes).

## Execution order

### P0 — Restore a trustworthy UI path

This work is outside the 588 count, but it blocks visual checks of saves, the map, and gameplay.

1. Keep the existing save data; the latest player log confirms slot 1 exists.
2. Record `UIPanelManager.CurrentPanel`, the active state of `MainMenus` and `SelectGame`, each Canvas's enabled state and sorting order, `EventSystem.currentSelectedGameObject`, and the Rewired controller before and after opening Saves.
3. Capture the next rendered frame from Unity itself as well as the X11 window. `import -window` is stale for this Vulkan window and cannot prove the panel is absent.
4. Keep the verified keyboard path as the regression flow. Explicitly select the cutscene Skip button before the Rewired Submit action; capture the Save and Pause panels with Unity's renderer when X11 capture is stale.

**Progress:** the December 14 keyboard flow visibly opens Saves, loads the existing slot into `MapScene`, selects Level 1, and loads `Gold_1_Master` without a mouse fallback. `PauseCutSceneScreen` selects `SKIP CUTSCENE` before Submit ends `StartOfLevel`. The report records zero crashes, `NullReferenceException`, and `DllNotFoundException`; the current Development Build also reports six supported graphics dropdowns and `navigation=OK` for null, empty, singleton, and multi-value option arrays. The post-cutscene frame still shows a pale close-up with development-console messages, so it verifies the UI route, not visual acceptance.

**Exit criteria:** met for the UI path. The latest player report, internal Save/Pause captures, Map/Gold 1 frames, and build fingerprints are recorded in [visual evidence](visual-evidence.md). Game-scene visual approval remains open in P2/M5.

### P1 — Make the blocker ledger evidence-aware

Before resolving records in bulk, enrich the baseline and strict audit so a blocker can close only with reviewable evidence.

1. Preserve the current stable record IDs; add source GUID/fileID where available, affected scenes, runtime/player reachability, material properties or Volume type, and shared-consumer count.
2. Add an explicit resolution state (`open`, `fixed`, or `not_applicable`) and a repository-relative evidence path for fixed and inapplicable records.
3. Keep missing, invalid, or unsupported evidence blocked. Add regression tests proving that an evidence path must exist and that the audit still blocks records without evidence.
4. Rank records by confirmed visibility in the main menu/Puffer 1, number of reachable scenes, shared use, and runtime inclusion. Editor-only or unreferenced assets can be lower priority only after the no-runtime-consumer claim is proven.

**Exit criteria:** the report lists stable IDs, priority, and evidence state for every record; an unexplained record still fails `--strict`.

**Implemented:** `baseline.json` now includes all 588 IDs and an empty `resolutions` map. A `fixed` resolution closes only after its finding disappears from the live scan. A `not_applicable` resolution may close a live finding only when it has a reason and an existing repository-relative file under `docs/`. Unknown IDs and malformed ledger categories remain audit blockers. The report emits each record's status, evidence state, priority tier, source identity, scene path, runtime-reachability label, and shared-consumer count, plus an ordered `prioritized_queue` of open IDs. The 455 material/shader/pass targets are traversed through scene, prefab, material, and ScriptableObject GUID references. Regression checks cover missing, invalid, unknown, fixed, and not-applicable evidence, priority ordering, and nested scene-to-prefab-to-material reachability. The live snapshot still has 588 open blockers.

### P2 — Fix the two reviewed scenes and shared environment settings

Use `MainMenuEnvironment` and `Puffer_1_Master` as controlled first targets. The latest source-derived default sky/fog values did not fix their visible defects, so diagnose each active path before tuning.

1. For each scene, record the active camera, URP Volume mask, active Volume/profile, environment feature state, sky/fog values, exposure/color grading, lights, and affected renderers.
2. Map the 133 Volume records from the clean HDRP reference by component type and shared profile. Apply source-derived conversions only where URP has matching semantics; build a custom URP behavior where required.
3. Calibrate the main menu and Pet Shop against their supplied/original captures before rolling a shared change to other scenes.
4. Next review scenes with the most unsupported profile records: Aquarium (22), Flying 1 and 3 (15 each), Piranha 2 (14), then scenes with 12 or fewer, ordered by runtime visibility and shared-profile reuse.

**Exit criteria:** each converted Volume record has a source mapping and runtime evidence; the menu and Pet Shop captures show a measured improvement; no change silently alters unrelated profile fields.

**Current evidence:** the Main Menu Volume selects physical sky (`skyType=4`) without a local physical-sky override; the registered feature uses defaults from the clean default profile. The new menu capture remains blue-gray, and the direct Puffer 1 smoke capture still includes the persistent menu UI over a pale scene. These are diagnostic results, not controlled before/after improvements; the 13 P2.1 records remain open.

### P3 — Resolve texture and material consumers by visible impact

Treat the 129 unbound-material files and 109 additional consumer files as a combined queue of **238 unique files**, while retaining their separate audit categories.

1. Map each material/property to its source texture, shader property, and actual renderer/scene consumers.
2. Prioritize main-menu/Puffer 1 consumers, then materials shared across multiple reachable scenes, then water, foliage, transparency, and VFX families, then single-scene low-visibility assets.
3. Bind standard PBR properties only where source semantics match URP/Lit. Implement or select a family-specific URP shader for layered blends, water, foliage, or VFX; do not guess by copying an unknown texture to `_BaseMap`.
4. Record the before/after frame, material ID, consumer scenes, and shader property mapping. Verify repeated migration produces no material drift.

**Exit criteria:** every one of the 238 files is fixed or has evidence of inapplicability; the strict audit removes only the corresponding proven records; shared materials pass visual review in every affected scene.

**Current evidence:** source-aware custom shader implementations now cover fish dissolve, bowl water, foliage, and particle clip, while texture binding is accepted only when a target shader both declares and samples the property. The three-scene build confirms the dissolve warning is gone, but its Gold 1 frame and the Main Menu/Puffer 1 frames remain visually defective. No P3.1 or P3.2 records are closed from this pass.

### P4 — Triage placeholder materials and custom passes

1. For each of the 12 placeholder-shader materials, identify scene/prefab/resource references and whether it is included or exercised in the player. Several current entries are ProBuilder picker/debug resources; prove runtime reachability before deciding priority.
2. Replace each runtime-used placeholder with a compatible URP implementation and verify its draw pass in the player. Mark unused/editor-only cases in the evidence ledger with a reproducible reference scan.
3. For the nine custom-pass candidates, inventory activation, render event/order, required textures/buffers, shader, renderer consumers, and consuming scenes. Start with water depth/intersection and pre/post-water ordering, then translucent shadows and their shared support code.
4. Do not count one registered `ScriptableRendererFeature` as proof for all nine candidates; close each candidate independently.

**Exit criteria:** all 12 material references and nine pass candidates are implemented or justified individually, with runtime or static evidence appropriate to the claim.

### P5 — Close evidence-only baseline records and camera identities

1. Use the restored UI path and scene traversal to exercise each of the 196 materials and `WellFired` transition shader records that no longer match a live structural finding.
2. Record a player frame or a reproducible no-runtime-consumer result for each record; keep it blocked when neither can be shown.
3. Resolve the seven ambiguous source-camera identities separately: two in `Gold_1_Master`, one in `Gold_3_Master`, and four in `GameIntro`. These are migration `--check` pending items outside the 588 count.

**Exit criteria:** no evidence-only baseline record or ambiguous camera remains unexplained; the migration check reports zero pending items.

### P6 — Full-scene release validation

1. Capture all 21 scenes at 1280×720 with a recorded camera/viewpoint, Vulkan device, and managed player fingerprint. Capture menu and save UI states through the fixed UI flow.
2. Compare each capture with the original or supplied reference; mark pass, fail, or pending with a short visual reason.
3. Run `tools/check_all.py`, the full unit suite, licensed Gate A/B, migration `--check`, strict URP audit, all-scene Linux build/smoke, and the UI flow.
4. Run the licensed prepare/migrate/Editor chain twice and require zero content/hash/mtime differences in `Assets`, `Packages`, and `ProjectSettings`.

**Release criteria:** the strict audit has zero unexplained blockers, all 21 scenes are visually reviewed, UI flow reaches gameplay, runtime error counts are zero, and repeatability remains at zero differences.

## Work order at a glance

`UI path → evidence-aware ledger → Main Menu/Puffer 1 environment → 238 texture/material files by consumer impact → 12 placeholder materials → 9 pass candidates → 196 evidence-only records and 7 camera identities → 21-scene release review`.

After each shared asset or renderer change, build and review every consuming scene before continuing to the next family. Keep strict-audit findings open until the code or evidence ledger provides a reviewable resolution.
