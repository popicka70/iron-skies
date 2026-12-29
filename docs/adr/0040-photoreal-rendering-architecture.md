# ADR-0040: photoreal rendering — physical light, composed ground and reference-matched acceptance

- **Status:** Accepted (extends [ADR-0025](0025-ground-photorealism-pipeline.md) and [ADR-0009](0009-aircraft-visual-review-loop.md); confirms [ADR-0001](0001-engine-and-language.md); amended by [ADR-0067](0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md))
- **Date:** 2026-12-23
- **Area:** rendering, terrain, structures, vegetation, aircraft, assets, tools
- **Related:** [ADR-0008](0008-ortho-imagery-source.md), [ADR-0011](0011-world-structures.md),
  [ADR-0015](0015-open-code-protected-assets.md),
  [ADR-0026](0026-europe-coastal-canopy-and-baked-lod-imagery.md),
  [ADR-0067](0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md),
  [spec 0028](../specs/0028-volumetric-3d-clouds.md), [spec 0037](../specs/0037-temporal-aa-experiment.md),
  [spec 0038](../specs/0038-cockpit-frame-pacing.md),
  [spec 0154](../specs/0154-photoreal-atmosphere-tonemap-bloom-and-optical-finish.md),
  [spec 0155](../specs/0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md),
  [rendering architecture](../architecture/rendering.md)

## Context

The goal is a photorealistic simulator. After ADR-0025 Milestones A to C2 the owner still judges
the picture "far from that" (2026-12-23). Eight views of `f57d1026` at `Ultra`, 1920×1080, agree:

![Eight baseline views](../media/photoreal-baseline/baseline-2026-12-23.jpg)

*Left to right, top to bottom: Caen cockpit, London chase, London cockpit, London at 4,000 m, Dover,
Tyrol, Normandy storm, Normandy evening.*

**What makes the picture look synthetic**

| # | Visible fault | Cause in the code or data |
| --- | --- | --- |
| 1 | The ground between buildings is one grey, cracked texture. There are no pavements, yards, gardens or plot edges, so cities look like models on a carpet. | `terrain_common.gdshaderinc` blends 10 generic detail slices over 30 m satellite colour. `TerrainGroundMaskCache` knows where buildings and roads are, but not what lies between them. |
| 2 | Midday is flat and grey. In London at 4,000 m, 90 % of ground pixels lie between 0.26 and 0.52 display luminance. | Exposure is fixed for every scene; `game/scripts` creates no `CameraAttributes`. |
| 3 | A storm is an even navy wash and evening ground is nearly black (mean 0.19 and 0.13). | Same fixed exposure, plus colours chosen by hand for each weather state. |
| 4 | The sky is a two-colour gradient with a hard horizon. Distant land keeps its full colour. | `SkyAtmosphereModel` holds hand-picked midday sRGB constants "preserved verbatim". Haze is a separate Godot depth-fog curve, so sky, haze, sun and ambient do not come from one atmosphere. |
| 5 | Cloud shadows look like stains. | The world shaders multiply `ALBEDO` by a fixed tint instead of blocking sunlight. The aircraft receives no cloud shadow. |
| 6 | Buildings repeat: saturated red or cream boxes, identical punched windows, huge plain roofs. | Facades are drawn by formula in `structure_common.gdshaderinc`; ordinary houses have no chimneys, and windows are painted on without depth. |
| 7 | Trees are separate bright green balls with visible dithering. | Six species whose crowns are all lit as spheres (`ForestAssets.cs`), so leaves and gaps do not read. |
| 8 | Aircraft and cockpits look like plain plastic. | No local reflections (no `ReflectionProbe`, SSR off), no clear-coat paint anywhere in the game, and the first shadow cascade is 900 m deep on `Ultra`. |

Global illumination is also missing: the `Ultra` profile sets `SdfgiEnabled: true`, but
`GraphicsQualityApplier` always switches it off because world meshes are excluded from it.
`rendering.md` still describes SDFGI, SSR and probes as part of the pipeline.

**Two throwaway experiments show that tuning will not fix this**

- *Light constants.* Sun energy 1.4 → 3.0, a warmer sun, slightly more ambient light and earlier haze
  made every daylight view brighter (median ground 0.36 → 0.47 at 4,000 m). None looked more real.

  ![Baseline left, brighter constants right](../media/photoreal-baseline/lighting-constants-experiment.jpg)

- *Shadow splits.* Moving the first cascade from 900 m to 36 m, on top of the first experiment, changed
  the cockpit only slightly and added striped shadow errors on the wing. Aircraft need their own shadow
  map, not a new split setting.

ADR-0025 improved individual shaders. The remaining faults come from how light and ground are built.

## Decision

Stay on Godot 4.7 Forward+ without forking it, and replace four parts of the picture with
project-owned systems. Each one ships only if it wins a comparison against real photographs.

### 1. Reference photographs decide, not opinion

- Build a set of 12 fixed views, each paired with openly licensed photographs of a similar place,
  height, sun angle and weather. Photographs that may not be redistributed stay in the ignored
  `reference-photos/`.
- `tools/photoreal_review.sh` captures the views on `High` and `Ultra` and writes side-by-side sheets,
  tone and colour statistics, and GPU time.
- The owner compares old and new without labels. A step merges when it wins at least 9 of 12 views and
  no view gets clearly worse. Statistics catch regressions; they never approve a step.

### 2. One physical light model

- **Atmosphere:** compute Rayleigh, Mie and ozone scattering into small lookup tables
  (Hillaire, 2020). Sun colour, sky, ambient light, haze, clouds and water all read the same tables.
  Hand-picked midday colours and the rule that midday must stay unchanged are dropped.
- **Exposure:** calculate it from sun height, cloud cover and view (cockpit or outside), with a small,
  slow correction from measured image brightness. Night stays dark.
- **Cloud shadows** reduce direct sunlight only, and also fall on aircraft.
- **Aircraft light:** a separate shadow map fitted to the player's aircraft, and a reflection probe of
  sky and ground, updated a face at a time.
- **Tone:** keep `AgX` and set its contrast after exposure is correct.

Spotting distance is gameplay. ADR-0024 silhouettes and glint are retuned and checked after this step.

### 3. A composed ground

- Extend `TerrainGroundMaskCache` into a cached ground clipmap: four 2048² levels at 0.25, 1, 4 and
  16 m per pixel, about 170 MiB with colour, normal, roughness and material.
- Compute shaders fill it only where the view moves, from data the project already ships: land use,
  roads, building outlines, water, forests and airfields.
- Rules fill the space between buildings: kerbs, pavements, back gardens, yards, hedges, paths, worn
  field gates and tracks. Satellite imagery only sets regional colour.
- The terrain shader then reads the finished surface instead of mixing layers for every pixel. The
  time saved must pay for the clipmap.
- **Period evidence:** use the IGN 1950–1965 orthophotos of France (Licence Ouverte 2.0) and the 1953
  set of Mecklenburg-Vorpommern (0.8 m, CC BY 4.0) to measure plot sizes, field shapes, hedges and
  street trees. Ship the derived rules or outlines, not the photographs.
- **Changed on 2026-12-24 (spec 0077):** the ground is not filled by compute shaders into a clipmap. A worker
  draws one plan of 2048² for each 2 km structure cell from its buildings and roads (BC1, 7×7 cells, 154 MiB),
  and fields are calculated in the terrain shader. Reasons: the outlines already are on the worker, a drawn
  cell never has to be drawn again while the view moves, compression makes 1 m per pixel affordable over
  14 km, and the frame time stayed the same. The cost: nothing finer than 1 m except the detail textures.

### 4. Better content for what the camera sees most

- **Buildings:** regional kits with real roof shapes, chimneys, party walls and dormers; windows with
  depth and glass; material colours measured from photographs. Large sheds get proper industrial roofs.
- **Vegetation:** 8 to 12 species with several crown shapes each, impostors with depth, and a
  continuous canopy surface from middle distance outward.
- **Aircraft:** layered paint (primer, paint, clear coat, dirt), subtle skin waviness and panel
  variation. Geometry stays blueprint-driven (ADR-0010).

### Order and gates

| Step | Content | Why here |
| --- | --- | --- |
| P0 | Reference set, review tool, current scores | Nothing can be judged without it |
| P1 | Physical light, exposure, cloud shadows, aircraft shadow and probe | Affects every pixel; materials cannot be calibrated before it |
| P2 | Composed ground: Southern England, then Normandy against the IGN photographs | The largest single fault; Southern England is the standing pilot area |
| P3 | Building kits, London and Caen first | Needs P2 ground around it |
| P4 | Vegetation | Needs P1 light to judge leaves |
| P5 | Aircraft and cockpit materials, then water | Uses the P1 probe and shadow map |

Clouds and weather have their own decision and steps in
[ADR-0041](0041-living-weather-and-cloud-light.md). Detailed plans: [spec 0074](../specs/0074-photoreal-reference-review.md)
(P0), [0075](../specs/0075-physical-atmosphere-and-exposure.md) and
[0076](../specs/0076-direct-shadows-and-aircraft-light.md) (P1), [0077](../specs/0077-composed-ground.md)
(P2), [0078](../specs/0078-regional-building-kits.md) (P3), [0079](../specs/0079-vegetation-and-canopy.md)
(P4), [0080](../specs/0080-aircraft-and-cockpit-materials.md) and
[0081](../specs/0081-sea-and-inland-water.md) (P5).

- **Amended 2026-12-29 ([ADR-0067](0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md)):** extends P1, P4, and P5 (alongside [ADR-0041](0041-living-weather-and-cloud-light.md) W2/W3) with shadow-aware foreground haze, photographic AgX/optical bloom, exterior optical finish, shutter prop blur, and urban contact AO ([spec 0154](../specs/0154-photoreal-atmosphere-tonemap-bloom-and-optical-finish.md)), volumetric cloud underside relief, silver lining, and spatial skylight ([spec 0155](../specs/0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md)), two-tier 3D *bocage* hedges & canopy ([spec 0079](../specs/0079-vegetation-and-canopy.md)), and unified layered aircraft/cockpit PBR materials ([spec 0080](../specs/0080-aircraft-and-cockpit-materials.md)), upholding the `8.5 / 16 ms` GPU budgets and rejecting real-time AI post-filters.

**Budget.** Limits on the owner's Radeon RX 9060 XT at 3608×2030, London sideways, clear weather: `High`
at most 8.5 ms, `Ultra` at most 16 ms median GPU time. After P0 the build measures 7.0 ms and 15.9 ms;
with the building detail of [ADR-0043](0043-aerial-building-detail-and-regional-architecture.md) 7.7 ms and 17.1 ms,
and with explicit draw priorities (2026-12-23) 7.2 ms and 14.8 ms.
(On 2026-12-23 `High` had measured 9.9 to 10.4 ms: ambient aircraft made the game reload building
collision data inside the simulation, [spec 0074](../specs/0074-photoreal-reference-review.md) step 6.)
P1 can therefore add about 1.2 ms on either preset. Existing frame-pacing
and zero-allocation rules stay. `Low` keeps today's simpler ground and light paths where needed.

**Exit rule.** If P1 and P2 together do not win the review in the pilot area, stop before P3 and write a
new ADR on a separate Vulkan renderer for terrain and atmosphere.

## Alternatives considered

| Option | Why not |
| --- | --- |
| Continue ADR-0025 with more shader milestones | Five milestones improved parts but left the causes above. Both experiments point the same way. |
| Turn on SDFGI, SSR and Godot's auto exposure | SDFGI excludes world meshes and stalled the game when enabled. SSR cannot show what is off-screen, which is most of what an aircraft reflects. Pure image metering would brighten the world whenever a dark cockpit fills the view. |
| Stream 0.2–1 m aerial photographs | Terabytes for Europe, gaps between countries, and modern roads, cars and roofs in the picture. |
| Separate Vulkan renderer or Godot fork now | Highest ceiling, but duplicates shadows, transparency and tooling before we know Godot is the limit. Kept as the exit rule. |
| Unreal Engine 5 | Best built-in result, but the licence conflicts with ADR-0001 and it means rewriting the client. |
| AI filter over the finished frame | Unstable between frames, can invent or hide aircraft, and ties the game to certain GPUs. Offline AI help for textures remains allowed under ADR-0015. |

## Consequences

- Every look tuned by eye (weather presets, night, smoke, tracers, glint, cockpit glass) must be checked
  again after P1. This is the largest hidden cost.
- Existing captures and "midday unchanged" tests stop being valid references.
- Baked distant city images (ADR-0026) must match the new light and ground, so they may need rebaking
  and republishing.
- The ground clipmap adds about 170 MiB of GPU memory. Low-memory cards need a smaller version.
- Flight physics, network protocol and deterministic simulation are untouched.
- New art follows ADR-0015; the two aerial photo sources must be added to `assets-and-licensing.md`
  before first use.

**Not yet proven**

- Applying the haze tables to both opaque and transparent objects with MSAA in Godot.
- Blocking only direct sunlight in world shaders without slowing them; a custom `light()` function
  replaces Godot's built-in shading and must be measured.
- Filling the ground clipmap during fast, low flight without hitches.

P1 and P2 each start with a small prototype of these points.

## Owner decisions (2026-12-23)

1. Midday colours and all weather looks may change.
2. The `High` and `Ultra` GPU limits above apply.
3. The exit rule after P2 applies.
