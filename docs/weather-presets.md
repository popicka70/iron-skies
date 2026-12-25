# Weather Presets & Continental Weather Maps

Iron Skies simulates deterministic, spatially varying European weather across the 4,000 km theatre and `--globe` mode. Weather maps can be selected in the launcher, passed on the command line to solo flights or dedicated servers, and dropped into external folders as standalone JSON files **without rebuilding or repacking the game**.

---

## Shipped Presets

### Baseline Uniform Presets (`game/assets/weather/presets.json`)

| ID | Wind (10 m AGL) | Visibility | Purpose |
| --- | --- | --- | --- |
| `calm` | `0 km/h` | `80 km` | Clear ISA zero-wind baseline (default; keeps takeoff/replay goldens bit-identical) |
| `breezy` | `18 km/h` from `240°` | `40 km` | Light SW breeze with mild boundary-layer turbulence |
| `gusty` | `32 km/h` from `270°` | `25 km` | Brisk westerly crosswind and moderate low-level gusts |
| `stormy` | `58 km/h` from `290°` | `9 km` | Strong WNW wind and low visibility in deep precipitation haze |

### Curated Continental European Weather Maps (`game/assets/weather/presets/*.json`)

| ID | Season | Summary |
| --- | --- | --- |
| `clear-summer` | `summer` | High-pressure clear summer across Europe: warm high-visibility air (`55–95 km`), light fair-weather cumulus, and gentle Channel sea-breezes. |
| `channel-front` | `summer` | Active frontal trough bringing rain squalls (`3.8–8 km` vis), low overcast decks, and gusty westerlies across Normandy, the Channel, and North Sea, clearing toward southern France, the Alps, and eastern Europe. |
| `alpine-winter-snowstorm` | `winter` | Deep winter snowstorms and whiteout (`1.8–2.4 km` vis) across the Alps, Carpathians, and Scandes paired with cold crisp overcast lowlands and clearing south of the Alps. |
| `autumn-fog-and-squalls` | `autumn` | Dense morning radiation/advection fog banks (`< 3 km` vis, low `fogTopMslM`) in the Channel, Rhine valley, and Po valley alongside brisk North Sea and Atlantic rain squalls. |
| `north-sea-gale` | `autumn` | Deep North Sea storm depression (`~80 km/h` westerlies, heavy rain, lightning/thunderstorms over the North Sea, UK, and Low Countries) with calm, clear high pressure over the Mediterranean. |

### Monthly Continental European Weather Maps (`game/assets/weather/presets/monthly/*.json`)

Built deterministically by `tools/build_monthly_weather_presets.py` (backed by `tools/weather_presets/`) from the committed 5-year Open-Meteo Copernicus ERA5 monthly climatology snapshot (`data/weather/era5_europe_monthly_climatology.json`, 16 European & North African stations, CC BY 4.0): **96 continental presets** (`8` synoptic patterns × `12` months, `12–16` blended regional cells each) tagged with `"scope": "continental"` and `"month": 1..12`. The 36 original v2 presets stay bit-identical, while the 60 expanded schema-v3 presets add 5 new synoptic regimes per month (convective cloud streets & showers, marine/valley fog & low stratus, Baltic/Eastern Front/Carpathian regimes, Mediterranean/Iberian/North African regimes, and jet/mountain-wave/multi-deck frontal systems) covering all 18 cloud types.

- **Launcher:** every theatre offers the **Month** picker (`All Months` or `January`–`December`), the regional weather maps and the interactive **Continental Weather Map** preview (`Radar / Rain`, `Clouds`, `Wind`, `Temp / 0°C` layers, **`Forecast: Now / +2h / +4h`** time preview for dynamic weather, and live hover/click `RegionalWeatherMap.SampleAt` inspection). Theatres smaller than `europe-1944` list the uniform presets (`calm`, `breezy`, `gusty`, `stormy`) first; on **`europe-1944`** only the regional maps are listed.

---

## Drop-In Locations (No Rebuild Required)

At startup (and whenever returning to the Launcher menu), `WeatherPresetDiscovery` loads presets in deterministic layered order via `WeatherPresetLoader`:

1. **Built-in manifest:** `res://assets/weather/presets.json`
2. **Built-in loose JSONs:** `res://assets/weather/*.json` (sorted lexically)
3. **Built-in curated directory:** `res://assets/weather/presets/*.json` (sorted lexically)
4. **Built-in monthly continental directory:** `res://assets/weather/presets/monthly/*.json` (sorted lexically)
5. **Executable sidecar directory:** `<exe_dir>/weather/*.json` (sorted lexically)
6. **User data directory:** `user://weather/*.json` (sorted lexically)
   - **Linux:** `~/.local/share/godot/app_userdata/Iron Skies/weather/`
   - **Windows:** `%APPDATA%\Godot\app_userdata\Iron Skies\weather\`

**Override & fault-tolerance rules:**
- Later sources with the same `name` override earlier ones cleanly, so you can customise a built-in preset by placing a file with the same `"name"` in `user://weather/` or `<exe_dir>/weather/`.
- Malformed JSON or out-of-range fields log a `[weather]` warning and are skipped without crashing the launcher, client, or dedicated server.
- Built-in `calm` is always guaranteed as a fallback even if external or manifest files fail validation.

---

## JSON Schema Reference

A `.json` file can define either **a single preset** (with `"name"` at the JSON root, recommended for drop-in files) or **a multi-preset manifest** (`"version"` + `"presets": [ ... ]`). Property names are **case-insensitive**. Schema `version` may be `1`, `2` or `3` (optional on single-preset files; a file without it may use every field). Version 3 adds cloud types, layer shape and a vertical profile. A file that declares version 1 or 2 loads as before, and version 3 fields in it are ignored with a warning.

> **What version 3 changes today.** The profile sets wind and temperature above the ground; near the ground the surface wind rules, and both meet at `gradientHeightM`. Cloud types act in the shared cloud model, but the picture does not show the types yet ([spec 0082](specs/0082-weather-data-and-shared-cloud-field.md), steps 7 to 12). One exception: a storm type sets `isStormCell`, which works today.

### Preset Root Fields

| Field | Type | Default / Constraint | Description |
| --- | --- | --- | --- |
| `version` | `int` | `1`, `2` or `3` (optional) | Schema version. |
| `name` | `string` | **required**, non-empty | Unique preset ID used by `--weather <name>` and internal lookup (kebab-case recommended). |
| `displayName` | `string` | `name` | Human-readable label shown in the Launcher dropdown. |
| `summary` | `string` | `null` | Short description shown in the Launcher tooltip. |
| `season` | `string` | `null` (`"summer"`) | Optional forest/foliage season: `"summer"`, `"autumn"`, or `"winter"`. Can be overridden on CLI via `--season`. |
| `month` | `int` | `null` (`1..12`) | Optional calendar month (`1` = January … `12` = December) for monthly filtering on `europe-1944`. |
| `scope` | `string` | `"local"` (v1) / `"any"` (v2) | Optional scope: `"local"` (uniform preset, not listed on `europe-1944`), `"continental"` (regional map, listed in every theatre), or `"any"` (decided by whether the preset has regions). |
| `surfaceWindSpeedMs` | `double` | `0.0` (`>= 0`) | Baseline wind speed at `10 m` AGL (m/s; `1 m/s = 3.6 km/h`). |
| `surfaceWindDirectionDeg` | `double` | `0.0` | Meteorological **from** direction in degrees clockwise from true north (`0` = from N, `270` = from W). |
| `shearExponent` | `double` | `0.142857` (`[0, 1]`) | Hellmann boundary-layer wind-shear exponent (`1/7` open terrain default). |
| `gradientHeightM` | `double` | `300.0` (`> 0`) | Height AGL (m) above which wind speed stays constant. |
| `surfaceTurbulence` | `double` | `0.0` (`[0, 1]`) | Surface turbulence intensity (`0` smooth … `1` severe). |
| `turbulenceScaleHeightM` | `double` | `150.0` (`> 0`) | Exponential turbulence decay scale height (m AGL). |
| `turbulenceFloor` | `double` | `0.0` (`[0, surfaceTurbulence]`) | Free-air turbulence floor above the boundary layer. |
| `visibilityKm` | `double` | `null` (`> 0`) | Koschmieder 5%-contrast meteorological visibility (km). When `null`, uses the altitude-only view-range curve. |
| `hazeTopM` | `double` | `null` (`> 0`) | Haze/fog top (m AGL) above which extinction thins exponentially. (`fogTopMslM` is accepted as an alias on the root preset if `hazeTopM` is omitted.) |
| `surfaceTemperatureOffsetC` | `double` | `0.0` (`[-80, 60]`) | Surface temperature offset (°C) relative to ISA sea level (`15 °C`). |
| `freezingLevelMslM` | `double` | derived (`>= 0`) | Explicit `0 °C` isotherm altitude (m MSL). If omitted, derived from ISA + `surfaceTemperatureOffsetC`. |
| `cloudLayers` | `CloudLayer[]` | `[]` (max `64`; `6` in version 3) | Baseline cloud decks outside/between regional cells. |
| `profile` | `ProfileLevel[]` | `null` (`2`–`8` levels) | Version 3: temperature, humidity and wind over height, see below. |
| `precipitationKind` | `string` | `"auto"` | `"none"`, `"rain"`, `"snow"`, or `"auto"` (resolves to snow at/above freezing level and rain below it when `precipitationIntensity > 0`). |
| `precipitationIntensity` | `double` | `0.0` (`[0, 1]`) | Baseline precipitation intensity (cannot be `> 0` if `precipitationKind` is `"none"`). |
| `thunderstormActivity` | `double` | `0.0` (`[0, 1]`) | Baseline thunderstorm/lightning activity. |
| `regions` | `WeatherRegion[]` | `[]` (max `64`) | Regional WGS84 cells blended over the baseline. |

### `regions[]` Fields (WGS84 Spatial Cells)

Each entry in `regions` defines a circular meteorological zone centred at `(latDeg, lonDeg)`:
- Inside `innerRadiusKm`: full regional influence (`1.0`).
- Between `innerRadiusKm` and `outerRadiusKm`: smooth cosine falloff from `1.0` to `0.0`.
- Beyond `outerRadiusKm`: `0.0` (continuous fallback to the preset baseline outside all active regions).
- Overlapping regions blend smoothly via `weight` and partition-of-unity weights, with zero allocations and bit-identical determinism across Linux and Windows.

| Field | Type | Default / Constraint | Description |
| --- | --- | --- | --- |
| `name` | `string` | `"region-<index>"` | Region identifier (non-empty if specified). |
| `latDeg` | `double` | **required** (`[-90, 90]`) | Cell centre latitude in WGS84 degrees. |
| `lonDeg` | `double` | **required** (`[-180, 180]`) | Cell centre longitude in WGS84 degrees. |
| `innerRadiusKm` | `double` | `0.0` (`>= 0`) | Full-strength core radius in km. |
| `outerRadiusKm` | `double` | **required** (`> 0`, `>= innerRadiusKm`) | Outer zero-influence radius in km. |
| `weight` | `double` | `1.0` (`> 0`) | Relative blend weight when multiple regions overlap (higher weight lets embedded storm cells dominate a broader front). |
| *Atmospheric overrides* | — | inherits from root preset | Optional `surfaceWindSpeedMs`, `surfaceWindDirectionDeg`, `shearExponent`, `gradientHeightM`, `surfaceTurbulence`, `turbulenceScaleHeightM`, `turbulenceFloor`, `visibilityKm`, `fogTopMslM` (m MSL), `surfaceTemperatureOffsetC`, `freezingLevelMslM`, `cloudLayers`, `profile`, `precipitationKind`, `precipitationIntensity`, `thunderstormActivity`. |

### `cloudLayers[]` Fields

| Field | Type | Constraint | Description |
| --- | --- | --- | --- |
| `baseMslM` | `double` | **required**, `>= 0` | Cloud base altitude in metres MSL. |
| `topMslM` | `double` | **required**, `>= baseMslM` | Cloud top altitude in metres MSL. |
| `coverage` | `double` | **required**, `[0, 1]` | Fractional sky cover (`0` clear … `1` overcast). |
| `isStormCell` | `bool` | `false` | Darkens cloud undersides and increases convective storm overcast/turbulence appearance. With a `type`, leave it out: it follows from the type. |
| `type` | `string` | version 3, optional | One of the 18 cloud types below. Without it the type follows from height, thickness, cover and rain, as today. |
| `density` | `double` | version 3, above `0` to `3`, default `1` | Factor on the water content of the type: `0.5` is thinner, `2` is thicker. |
| `baseVariationM` | `double` | version 3, `[0, 5000]` | How far the cloud base rises and falls. |
| `topVariationM` | `double` | version 3, `[0, 5000]` | How far the cloud tops rise and fall. |
| `cellSizeKm` | `double` | version 3, `[0.02, 100]` | Size of one cloud, cell or wave. |
| `alignmentDeg` | `double` | version 3, `[0, 360]` | Compass direction in which rows or wave crests run. Default: rows along the wind, crests across it. |

Missing version 3 values come from the cloud type catalogue
([`cloud-types.json`](../game/assets/weather/catalog/cloud-types.json), sources in
[cloud type properties](research/cloud-type-properties.md)).

| Level | `type` |
| --- | --- |
| Low | `fog`, `stratus`, `stratus-fractus` (scud), `stratocumulus`, `stratocumulus-rolls`, `cumulus-humilis` (fair weather), `cumulus-streets`, `cumulus-mediocris` (broken) |
| Deep | `cumulus-congestus` (towering), `cumulonimbus`, `cumulonimbus-incus` (with anvil), `nimbostratus` |
| Middle | `altostratus`, `altocumulus`, `altocumulus-lenticularis` |
| High | `cirrus`, `cirrocumulus`, `cirrostratus` |

At runtime, layers are grouped into canonical **low** (`baseMslM < 2,500 m`), **mid** (`2,500–5,999 m`), and **high** (`>= 6,000 m`) bands so spatial interpolation stays allocation-free.

### `profile[]` Fields (version 3)

Levels from low to high, as a weather balloon measures them. All fields are required. Values between
two levels are linear; below the first and above the last level the nearest level applies. A region
without `profile` uses the one of the preset.

| Field | Type | Constraint | Description |
| --- | --- | --- | --- |
| `heightMslM` | `double` | `[0, 20000]`, rising | Height in metres MSL. |
| `temperatureC` | `double` | `[-100, 60]` | Air temperature. |
| `humidityPercent` | `double` | `[0, 100]` | Relative humidity. |
| `windSpeedMs` | `double` | `[0, 150]` | Wind speed. |
| `windDirectionDeg` | `double` | `[0, 360]` | Direction the wind blows **from**. |

```json
{
  "version": 3,
  "name": "channel-streets",
  "cloudLayers": [
    { "baseMslM": 1100, "topMslM": 1800, "coverage": 0.35, "type": "cumulus-streets", "cellSizeKm": 6 },
    { "baseMslM": 8200, "topMslM": 9400, "coverage": 0.25, "type": "cirrus" }
  ],
  "profile": [
    { "heightMslM": 0, "temperatureC": 16, "humidityPercent": 70, "windSpeedMs": 6, "windDirectionDeg": 240 },
    { "heightMslM": 1800, "temperatureC": 3, "humidityPercent": 85, "windSpeedMs": 11, "windDirectionDeg": 255 },
    { "heightMslM": 9000, "temperatureC": -44, "humidityPercent": 45, "windSpeedMs": 32, "windDirectionDeg": 270 }
  ]
}
```

---

## Generated Weather: Situations (spec 0085)

A **situation** is a kind of weather with ranges and a course over the day or around a front. From a
situation, a place, a month, a start time and a **seed** the game makes one definite weather. The same
five values always give the same weather. It **changes during the flight**: fog clears, cumulus grows,
fronts travel over the map.

- **Launcher:** in the **Weather** list, "Typical for the month" draws a situation by the climate of the
  place; below it are the situations that are possible there in that month, then the fixed presets.
  **Other weather** takes a new seed, **Weather changes** off keeps the weather of the start. The text
  and the diagram show clouds, rain and the freezing level for the next four hours.
- **Command line** (flight and server):

  ```bash
  # Squall line in July, always the same one
  godot --path game scenes/Main.tscn -- --weather situation:squall-line:seed=42:month=7

  # Server with the typical weather of a day in October; the log shows the seed that was used
  godot --headless --path game scenes/Multiplayer.tscn -- --server --weather-situation typical --month-day 288
  ```

  | Option | Meaning |
  | --- | --- |
  | `--weather-situation <id>` | Situation, or `typical`. |
  | `--weather-seed <number>` | Seed; without it every start is different. |
  | `--weather-constant` | Keep the weather of the start. |
  | `--no-icing` | No ice on aircraft, solo or on this server. |
  | `--weather situation:<id>:seed=<n>[:month=<1-12>][:constant]` | All in one text, as in the log and in missions. |
  | `--weather-elapsed <seconds>` | For pictures: the weather as it is after this time, frozen. |

- **Missions and sessions:** a scripted mission may use such a text as its weather. Otherwise its preset
  stays fixed. A saved session keeps its weather.
- **Radio:** when wind, visibility, low cloud, rain or storms change clearly, the controller sends a
  weather report (at most one in ten minutes; not with a broken radio).

### Own situations

Put a JSON file into `user://weather/situations/` or `<exe_dir>/weather/situations/`. A file with the
`id` of a shipped situation ([`game/assets/weather/situations/`](../game/assets/weather/situations/))
replaces it. A wrong file is skipped with a `[weather]` warning that names the field. Unknown fields are
errors, so that a typing mistake does not go unnoticed.

```json
{
  "version": 1,
  "id": "my-morning-haze",
  "displayName": "Morning haze, then small clouds",
  "clock": "day",
  "months": [0, 0, 0, 1, 2, 3, 3, 3, 2, 1, 0, 0],
  "windFactor": [0.3, 0.7],
  "steps": [
    { "at": 0.0, "visibilityKm": [3, 6], "layers": [] },
    { "at": 0.5, "visibilityKm": [15, 30], "turbulence": [0.1, 0.2],
      "layers": [{ "type": "cumulus-humilis", "cover": [0.1, 0.25], "baseM": [900, 1300], "depthM": [200, 400] }] }
  ]
}
```

A value is a range `[lowest, highest]`; the seed chooses inside it.

| Field | Meaning |
| --- | --- |
| `clock` | `day`: `at` counts from sunrise (`0`) to sunset (`1`) to the next sunrise (`2`). `front`: `at` is minutes before or after the front passes. |
| `months` | Twelve numbers, how common it is from January to December; `0` = never. |
| `zones` | Optional: climate zones where it occurs with a factor, for example `{ "alpine": 1, "*": 0.2 }`. The zones are in [`stations.json`](../game/assets/weather/climate/stations.json). |
| `passageMin`, `frontSpeedKmh` | Only for fronts: minutes until it arrives, and its speed. |
| `windFactor`, `windFromDeg`, `jetMs` | Surface wind as a factor on the average of place and month, its direction, wind at 9 km. |
| `temperatureC`, `inversionM`, `inversionC`, `hazeTopM`, `freezingLevelM` | Difference to the average temperature, height and strength of an inversion, top of the haze, allowed freezing level. |
| `steps` | Two to eight states with `at`, `visibilityKm`, `rain`, `storm`, `turbulence`, `windFactor`, `veerDeg`, `temperatureC` and `layers`. |
| `layers` | `type` from the cloud types above, `cover`, `baseM` and `depthM` above the ground, optional `density`. |

---

## Semi-Dynamic Generation From Any Preset (spec 0117)

Any predefined preset — monthly continental map, curated continental map, uniform preset (`calm`, `breezy`, `gusty`, `stormy`), or custom drop-in JSON — can be used either **exactly as authored** or as the anchor for **semi-dynamic weather generation**:

- **Format:** `preset:<id>:seed=<n>[:constant]` (canonicalized through `WeatherNetProtocol` v9 for bit-identical single-player, multiplayer, and replay simulation).
- **Seeded variation:** coherently shifts and slightly rotates the preset's synoptic pattern, perturbs winds, temperatures/freezing levels, visibility, cloud decks, and precipitation/storm cores, and inserts 2–3 procedural sub-synoptic local cells while preserving the chosen preset's meteorological character and season.
- **Flight-time evolution:** unless `:constant` is set, regional presets evolve continuously via `RegionalWeatherDynamics` (steering-flow synoptic advection, cyclogenesis/decay breathing, wind veer, and solar diurnal heating / morning fog burn-off), and uniform presets evolve over a 5-key 12-hour `WeatherTimeline`. All evolution stays synchronized across `RegionalWeatherMap`, `CloudFieldModel`, `WeatherMapPreview` (`Now` / `+2h` / `+4h`), `WeatherLayerDiagram`, `WeatherOutlook`, and ATC radio (`WeatherWatch`).
- **Launcher & Host & Play:** toggle **Semi-dynamic** on any predefined preset (persisted under `[single_player] weather_semi_dynamic`), press **Other weather** to reroll the seed, toggle **Weather changes** for evolving vs frozen-at-start weather, and step the map with **Forecast: Now / +2h / +4h**.
- **Command line (solo & dedicated server):**

  ```bash
  # Deterministic semi-dynamic variation of a monthly preset
  godot --path game scenes/Main.tscn -- --globe --theatre europe-1944 \
    --weather preset:06-normandy-overlord-front:seed=42

  # Equivalent CLI convenience flags (also works with --weather-constant and --weather-elapsed)
  godot --path game scenes/Main.tscn -- --globe --theatre europe-1944 \
    --weather 06-pyrenees-alps-mountain-waves --weather-dynamic --weather-seed 55
  ```

---

## Launcher, CLI & Multiplayer Sync

- **Single Player:** Open **Single Player** in the Launcher and pick any discovered preset from the **Weather** dropdown. The **Conditions** readout summarises wind range, visibility range, precipitation, storms, and region count; hovering shows the full description, season, and source path.
- **Command-Line Overrides (Solo & Server):**
  ```bash
  # Launch single-player with a curated regional preset in globe mode
  godot --path game scenes/Main.tscn -- --globe --theatre europe-1944 --weather channel-front

  # Dedicated headless server using a custom drop-in preset
  godot --headless --path game scenes/Multiplayer.tscn -- --server --port 7777 --weather my-rhine-storm
  ```
  Optional CLI modifiers `--wind <kmh>@<deg>`, `--turbulence <0..1>`, `--visibility <km>`, and `--season <summer|autumn|winter>` override the baseline fields while preserving all regional cells.
- **Authoritative Multiplayer Sync:** In **Host & Play** (via `Host Weather`) or on a dedicated `--server`, the server owns the selected preset and session turbulence seed. On join, it transmits the full regional weather map over `NetProtocol` (`TypeWeatherMap = 25`, alongside legacy `TypeWeather = 11`), so connecting clients simulate and render the exact server weather map **even if they do not have the custom `.json` file installed locally**.

---

## Quick-Start Example (Custom Scenario in Seconds)

Drop the following file as `~/.local/share/godot/app_userdata/Iron Skies/weather/rhine-autumn-storm.json` (Linux) or `%APPDATA%\Godot\app_userdata\Iron Skies\weather\rhine-autumn-storm.json` (Windows), or place it in `<exe_dir>/weather/` next to the game binary, then launch Iron Skies — it appears immediately in the **Weather** picker and `--weather rhine-autumn-storm`:

```json
{
  "version": 2,
  "name": "rhine-autumn-storm",
  "displayName": "Rhine Autumn Storm",
  "summary": "Heavy thunderstorm over Cologne/Bonn with radiation fog in the Po Valley.",
  "season": "autumn",
  "surfaceWindSpeedMs": 4.0,
  "surfaceWindDirectionDeg": 230.0,
  "visibilityKm": 45.0,
  "hazeTopM": 2000.0,
  "cloudLayers": [
    { "baseMslM": 1800.0, "topMslM": 2700.0, "coverage": 0.30 }
  ],
  "regions": [
    {
      "name": "rhine-thunderstorm",
      "latDeg": 50.7,
      "lonDeg": 7.1,
      "innerRadiusKm": 70.0,
      "outerRadiusKm": 220.0,
      "surfaceWindSpeedMs": 17.5,
      "surfaceWindDirectionDeg": 265.0,
      "surfaceTurbulence": 0.72,
      "visibilityKm": 4.2,
      "fogTopMslM": 1800.0,
      "precipitationKind": "rain",
      "precipitationIntensity": 0.85,
      "thunderstormActivity": 0.80,
      "cloudLayers": [
        { "baseMslM": 550.0, "topMslM": 2400.0, "coverage": 0.95, "isStormCell": true },
        { "baseMslM": 2900.0, "topMslM": 8200.0, "coverage": 0.82, "isStormCell": true }
      ]
    },
    {
      "name": "po-valley-fog",
      "latDeg": 45.1,
      "lonDeg": 10.2,
      "innerRadiusKm": 80.0,
      "outerRadiusKm": 210.0,
      "surfaceWindSpeedMs": 1.5,
      "visibilityKm": 1.5,
      "fogTopMslM": 380.0
    }
  ]
}
```

---

## Visual Showcase (Curated Presets)

All captures are unedited 1280×720 `--globe` frames (`docs/media/weather/`):

- [`01-clear-summer-normandy.jpg`](media/weather/01-clear-summer-normandy.jpg) — `clear-summer` over Normandy
- [`02-channel-front-normandy.jpg`](media/weather/02-channel-front-normandy.jpg) — `channel-front` rain and storm overcast over Normandy
- [`03-alpine-winter-snowstorm-alps.jpg`](media/weather/03-alpine-winter-snowstorm-alps.jpg) — `alpine-winter-snowstorm` whiteout and snowfall over the Alps
- [`04-autumn-fog-rhine.jpg`](media/weather/04-autumn-fog-rhine.jpg) — `autumn-fog-and-squalls` morning fog and autumn foliage along the Rhine valley
- [`05-north-sea-gale-dover.jpg`](media/weather/05-north-sea-gale-dover.jpg) — `north-sea-gale` storm depression over Dover / North Sea
- [`06-north-sea-gale-mediterranean.jpg`](media/weather/06-north-sea-gale-mediterranean.jpg) — `north-sea-gale` calm, clear high pressure over the Mediterranean at the same simulation time
