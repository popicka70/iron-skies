# ADR-0041: living weather — cloud types, one shared cloud field and light that follows from it

- **Status:** Accepted (extends [ADR-0040](0040-photoreal-rendering-architecture.md); replaces the
  cloud part of its step P5; amended by [ADR-0067](0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md))
- **Date:** 2026-12-23
- **Area:** atmosphere, weather, rendering, flight model, AI, multiplayer, UI
- **Related:** [ADR-0004](0004-networking.md),
  [ADR-0024](0024-realistic-aircraft-visibility-and-spotting.md),
  [ADR-0067](0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md),
  [spec 0024](../specs/0024-regional-variable-weather.md),
  [spec 0028](../specs/0028-volumetric-3d-clouds.md),
  [spec 0058](../specs/0058-realistic-clouds-and-synoptic-weather-maps.md),
  [spec 0154](../specs/0154-photoreal-atmosphere-tonemap-bloom-and-optical-finish.md),
  [spec 0155](../specs/0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md),
  [weather wiki](../wiki/weather-and-clouds.md)

## Context

Owner feedback, 2026-12-23: there should be more types of clouds, there are very few weather presets,
cloudy weather is not implemented well, and weather should create an endless variety of light, not only
raindrops while flying through a cloud.

Twelve views of `f57d1026` at `Ultra` confirm it:

![Twelve weather views](../media/photoreal-baseline/weather-baseline-2026-12-23.jpg)

**What is wrong, and why**

| # | Fault | Cause in the code or data |
| --- | --- | --- |
| 1 | Convective clouds hang as torn vertical curtains. Edges break into white specks. | Cloud outlines come from flat 2D masks that are extruded through the whole layer (`volumetric_clouds_density.glslinc`), so a tall cloud is a carved column. The cause of the specks is not isolated yet. |
| 2 | Rain and fronts are almost black, fog and stratus tops are blank white. Under April showers 90 % of pixels lie between 0.22 and 0.25 display luminance. | Fixed exposure (ADR-0040) and hand-tuned cloud colours. Overcast light is not calculated from the cloud above. |
| 3 | There is no real choice of cloud type. | A layer stores only base, top, coverage and a storm flag. `ClassifyMorphology` guesses the type from those four values. |
| 4 | At most three layers exist, one per height band. High cloud is one flat sheet. | `WeatherSample` has exactly one low, one mid and one high layer. |
| 5 | Nothing local happens: no single shower, storm line or clearing behind it. | The 519 regions in the shipped maps all have an outer radius of 180 km or more. Inside a region the sky is statistically the same everywhere. |
| 6 | The sky repeats. The same preset puts the same clouds over the same town in every flight. | The cloud noise has no seed. |
| 7 | Clouds and weather come apart during a flight. | Wind and rain follow simulation time. The drawn clouds are always sampled at time zero (fixed in spec 0082). |
| 8 | Drops and mist appear in clear gaps, and AI sight ignores individual clouds. | Both use the average layer at that place, not the cloud that is drawn. |
| 9 | Flak shoots through solid cloud. | `Main.LivingWorld.cs` and `NetworkServer.LivingWorld.cs` pass empty cloud layers to the AAA model. |
| 10 | Rain exists only around the camera. No distant rain shafts; lightning is a flash with no place in the sky. | `PrecipitationController` is a camera box and `ComputeLightningFlash` has no position. |
| 11 | Clouds do nothing to the aircraft. | Turbulence does not depend on cloud. There are no updraughts, downdraughts or icing. |
| 12 | Normandy offers four weather choices. | `WeatherPresetHelper.FilterForTheatre` hides all regional maps outside `europe-1944`. |

Faults 7, 9 and 12 are small defects and can be fixed at once. The others share one root: weather is a
few averages, and each consumer (picture, shadows, rain, AI, flak, physics) invents its own version of
the cloud.

## Decision

### 1. Clouds have a type, and the type is data

A cloud catalogue (`cloud-types.json`) describes each type once: shape, vertical profile, typical size,
water or ice, extinction, organisation, rain and air motion. The first version has 18 types:

| Level | Types |
| --- | --- |
| Low | fog, stratus, stratus fractus (scud), stratocumulus sheet, stratocumulus rolls, fair-weather cumulus, cumulus streets, broken cumulus |
| Deep | towering cumulus, cumulonimbus, cumulonimbus with anvil, nimbostratus |
| Middle | altostratus, altocumulus field, altocumulus lenticularis |
| High | cirrus, cirrocumulus, cirrostratus |

A place may hold up to **six layers** at any height, so real gaps between layers exist. Layers may also
carry density and height variation. A region may add a vertical profile of temperature, humidity and
wind. Existing presets keep working; missing fields are filled by today's classification.

### 2. One deterministic cloud field feeds everything

- An engine-free `CloudFieldModel` answers one question: *what cloud is at this place, height and time?*
  It is a pure function of the weather, the session seed and simulation time.
- It places clouds down to about 500 m. Showers and storms are explicit **cells** with a position, a
  life cycle (growing, mature, dissolving), an anvil, a rain area and a downdraught.
- The client evaluates it on a worker thread into two sliding maps (128 km at 250 m, 512 km at 1 km)
  for the GPU. The GPU only adds detail smaller than that.
- Server, AI, flak, turbulence, icing, canopy moisture and spotting ask the same function. If a player
  hides in a cumulus, the AI and the flak lose sight of the player too.

This is the central choice. A GPU-only field cannot serve the headless server and may differ between
graphics cards.

### 3. Light follows from the clouds

Requires the ADR-0040 atmosphere and exposure (step P1).

- Clouds use physical extinction per type and are lit by the shared sun, sky and ground light, with an
  approximation of multiple scattering. Hand-picked cloud and storm colours are removed.
- A layered cloud shadow map stores where the shadow starts and how dense the cloud is. It therefore
  works on the ground, between two layers and on aircraft. A near level is sharp enough for the shadow
  of a single small cumulus.
- Skylight under clouds is calculated per place, so it is dark under a storm and bright at its edge,
  with warm light entering below the cloud base in the evening. Snow and sea change the light from below.
- Sunbeams through gaps come from the same shadow map.

### 4. Weather is generated and it changes

- About 24 **situations** (for example fair cumulus, cloud streets, approaching warm front, showers
  behind a cold front, squall line, valley fog, winter gloom, mountain waves) define ranges, not fixed
  values. Situation, month, place and seed give a new sky for each flight.
- The month weights come from the ERA5 climatology already in the repository.
- Weather develops during a flight: fog burns off, cumulus grows by noon, a front passes.
- All theatres offer all situations. The four uniform presets and all current maps remain.

### 5. Weather can be seen, felt and used

- **Seen:** distant rain and snow shafts, virga, lightning inside its own cloud, thunder with distance
  delay, rainbow, halo, glory, wet or snowy ground where it actually rained or snowed.
- **Felt:** visibility inside cloud from real density, turbulence and vertical air by cloud type,
  gust fronts, and icing from temperature and water content.
- **Used:** AI sight, flak, searchlights and spotting distance respect the drawn cloud.

### Order and gates

| Step | Content | Spec | Needs |
| --- | --- | --- | --- |
| W0 | Fix faults 7, 9 and 12 | [0082](../specs/0082-weather-data-and-shared-cloud-field.md) | nothing |
| W1 | Cloud types, layers, shared field, network format | [0082](../specs/0082-weather-data-and-shared-cloud-field.md) | nothing |
| W2 | Cloud shapes for all types | [0083](../specs/0083-cloud-shapes-and-layers.md) | W1 |
| W3 | Cloud light, shadows and sunbeams | [0084](../specs/0084-cloud-light-and-shadows.md) | W2, ADR-0040 P1 |
| W4 | Situations, development, launcher | [0085](../specs/0085-weather-situations-and-evolution.md) | W1 |
| W5 | Rain, fog, storms, lightning, optical effects | [0086](../specs/0086-precipitation-fog-and-storms.md) | W2, W3 |
| W6 | Turbulence, icing, AI, flak and spotting | [0087](../specs/0087-weather-effects-on-flight-and-combat.md) | W1 |

W0, W1, W4 and W6 do not depend on new rendering and can run beside ADR-0040.

- **Amended 2026-12-29 ([ADR-0067](0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md)):** extends W2 and W3 via [spec 0155](../specs/0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md) (`St`/`Sc`/`Cu` underside billow relief, local billow self-shadowing, dual-lobe Mie silver lining, double-buffered spatial skylight map, sun-gap crepuscular shafts, and clouds mirrored in the aircraft reflection probe), paired with shadow-aware foreground haze and high-threshold HDR optical bloom in [spec 0154](../specs/0154-photoreal-atmosphere-tonemap-bloom-and-optical-finish.md), keeping the `3.0 / 4.0 ms` cloud budget and physical-only light invariant.

**Review.** Twelve weather views join the ADR-0040 reference set, matched to openly licensed photographs
and judged the same way: at least 9 of 12 wins and no view clearly worse. A cloud type ships only when
the owner can name it from an unlabelled picture; W2 needs at least 15 of the 18.

**Budget.** Measured on 2026-12-23 on the owner's Radeon RX 9060 XT at 3608×2030, London sideways (median GPU time):

| Weather | `High` | of which clouds | `Ultra` | of which clouds |
| --- | --- | --- | --- | --- |
| Clear | 10.4 ms | 0.6 ms | 16.3 ms | about 0 |
| November storm | 13.3 ms | 2.5 ms | 24.9 ms | 2.6 ms |

Clouds with their shadows may cost at most 3.0 ms on `High` and 4.0 ms on `Ultra` in the worst weather
view. The whole storm frame must not get slower than today, so the 6 ms that the storm adds on `Ultra`
without any clouds have to be found and reduced first.

**Stop rule.** If W2 and W3 do not win the review, stop before W5. The next candidate is a sparse voxel
cloud volume near the camera (see alternatives).

## Alternatives considered

| Option | Why not |
| --- | --- |
| Write more presets in the current format | Adds names, not clouds. Faults 1 to 11 stay. |
| Tune the current density shader again | Specs 0028 and 0058 did this twice. The stretched shapes and the averages remain. |
| Create the cloud field on the GPU and read it back | The dedicated server has no GPU, and results may differ between cards, so players and AI would disagree about who is hidden. |
| Sculpted voxel clouds as in Guerrilla's [Nubis Cubed](https://www.guerrilla-games.com/read/nubis-cubed) | The best close-up quality, but needs authored clouds, more memory and a new tool chain. Kept as the stop-rule option for the nearest clouds. |
| Real weather simulation or live forecast data | Far too heavy for a game server, and real fields are kilometres coarse. ERA5 statistics already give the right season and place. |
| Weather as decoration only | Cheaper, but then hiding in cloud works for the player and not for the enemy. |

## Consequences

- The drop-in JSON format gains optional fields (`version: 3`). Old files stay valid. Files that use new
  fields need a new game version.
- The weather network message gets a new version, so servers and clients must be updated together. It is
  sent on joining and when weather changes, never per frame.
- With turbulence, vertical air or icing active, flight results change, so replays need a new version.
  `calm` must stay bit-identical, which keeps the take-off tests valid.
- Placing clouds costs CPU time on a worker thread and must follow the frame-pacing and
  zero-allocation rules.
- All weather screenshots and several colour tests stop being valid references.
- `Cloudscape.cs` (old billboard clouds) can be removed once `Low` runs the new path.

**Not yet proven**

- Two to six layers and storm cells inside the `High` budget.
- Refreshing the 128 km map in small parts without visible steps.

W1 and W2 start with a prototype of these points. The W1 prototype is done: queries are fast enough and
the largest message fits in 24 KiB (numbers in spec 0082).

## Owner decisions (2026-12-23)

1. Icing is on by default. It stays a realism setting; online, the server's setting applies.
2. Weather that changes during a mission is a goal of this work, so it is the default. A "keep weather
   constant" switch remains for training and tests.
3. AI must not see through clouds. This covers fighters, gunners and optically aimed flak. Radar is not
   blocked by cloud.
