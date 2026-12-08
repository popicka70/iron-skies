# Iron Skies 1.0 Release Notes

**Version:** `1.0.0`

Iron Skies is a free, open-code WW2 combat flight simulator for Linux (x86-64) and
Windows (x86-64), built on Godot 4.7 and .NET 10.

---

## Highlights

### 1. Deterministic 6-DOF Flight Simulation & Fleet
- **240 Hz engine-free flight model** (`IronSkies.FlightModel`) using `double` precision
  and deterministic polynomial math (`DeterministicMath`) with zero managed heap
  allocations on the simulation step.
- **26 aircraft definitions** with coefficient-table aerodynamics, compressible/Mach
  effects, engine/supercharger/radiator thermal limits, fuel mass shifts, taildragger
  ground handling, realistic ballistics, and progressive component/hit-zone damage.
- **Hero 3D cockpits** with live instruments, reflector sights, and procedural
  Sample-free engine/prop/wind acoustics (`EngineSynth`).

### 2. Continental Europe Theatre & Round-Earth Globe Mode
- **4,000 km European theatre** built from Copernicus GLO-30 elevation, Sentinel-2
  quarterly cloudless imagery, 17 high-resolution mountain patches, and CDLOD/geomorphing
  terrain with altitude-dependent far terrain (up to 200 km in clear air).
- **Era-filtered 1944 world structures & vegetation:** 44 regional structure bundles
  (settlements, road/rail networks, procedural bridges, and 60+ authored European
  landmarks), bank-bounded hydrography, and streamed multi-species forests and wooded
  swamps.
- **WGS84 / EGM2008 round-Earth globe mode** (`--globe`) with ECEF flight physics,
  geodesic navigation, and globe multiplayer.

### 3. Missions, Campaigns, Replays & In-Engine Map Editor
- **Single-player & scripted sorties:** Free flight from airfields, capitals, and
  mountain ranges; Strike, Free Hunt, Bomber Intercept, Duel, and editable scripted
  mission campaigns with deterministic AI wingmen and bomber formations.
- **Bit-exact deterministic replays** (`--record` / `--replay`).
- **In-engine Map Editor** (`--map-editor`) with delta persistence and ground paint
  decals.

### 4. Dynamic Regional Weather & Atmosphere
- Spatially blended continental weather maps (`clear-summer`, `channel-front`,
  `alpine-winter-snowstorm`, `autumn-fog-and-squalls`, `north-sea-gale`, plus drop-in
  custom JSON presets) driving wind shear, turbulence, Koschmieder visibility,
  multi-layer cumulus/overcast clouds, rain, snow, and lightning.

### 5. Authoritative Multiplayer & Dedicated Server
- Headless Linux dedicated server running authoritative 240 Hz physics with 30 Hz
  ack-based delta snapshots, client prediction, lag-compensated hitboxes, LAN
  broadcast discovery, optional Internet registry (`--registry-url`), server passwords,
  and whitelists, load-tested to 64 clients.

### 6. Accessibility, Localisation, Packaging & Hardening
- **Accessibility & localisation:** Colour-vision palettes (Default, Deuteranopia,
  Protanopia, Tritanopia), high-contrast HUD, visual captions, UI text scaling,
  and an extensible JSON localisation catalog (`en` canonical + drop-in `user://locale/`).
- **Packaging & content distribution:** Linux/Windows release and minimal export presets
  (`tools/export_builds.sh`) with SHA-256 verified optional terrain packs
  (`tools/fetch_assets.py`).
- **Privacy-first diagnostics & opt-in update check:**
  - `CrashReportingEnabled` and `AutoUpdateCheckEnabled` are **`false` by default**
    (strictly opt-in; zero background outbound network traffic on launch).
  - Diagnostic bundles (`DiagnosticEventRing`, `CrashReportBundle`,
    `StabilityHealthReport`) scrub user home paths, e-mails, IPv4/IPv6 addresses, and
    bearer/auth tokens before writing JSON or summary reports (`--write-diagnostic-bundle`
    or Settings → *Export diagnostic bundle*).
  - SemVer 2.0.0 update manifest evaluation (`--check-update-url`) using a generic
    User-Agent with zero personal metadata.
- **Stability & soak hardening:** Verified 0-byte hot-path allocations (`AllocationProbe`),
  non-finite state guards (`NaN`/`Inf`), and reproducible smoke gates across flight,
  missions, combat, and multiplayer.

---

## Verification & Smoke Gates

- `dotnet test` (C# unit & 10,000-step deterministic sim soak tests)
- `dotnet build game/IronSkies.Game.csproj`
- `python3 tools/check_licenses.py`
- `tools/run_gates.sh` (mission, formation, strike, gunner, takeoffs, multiplayer smoke)
- `tools/diagnostics_smoke_test.sh` (offline diagnostic bundle scrubbing, local HTTP
  manifest checks, and deterministic soak check)
