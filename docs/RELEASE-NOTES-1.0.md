# Iron Skies 1.0 Release Notes

**Version:** `1.0.2` (`v1.0.2`, 2026-12-19)

Iron Skies is a free, open-code WW2 combat flight simulator for Linux (x86-64) and
Windows (x86-64), built on Godot 4.7 and .NET 10.

---

## Installation (Automated Setup & Modular World Packs — ADR-0028)

### Option A — Automated User-Friendly Setup (Recommended)

Zero prerequisites, no administrator/root password required, resumable SHA-256 downloads,
desktop/Start Menu shortcuts, and clean uninstall preserving your settings & replays:

- **Windows 10 / 11 (x86-64):** Download and double-click **`IronSkies-Setup-win-x64.exe`**.
  Choose **Full Europe & North Africa** (~32.8 GiB download / ~38.2 GiB disk) or
  **Normandy Starter** (~1.2 GiB, upgradeable anytime from Start Menu → *Manage World Packs*).
  Supports automated installs via `--silent --edition full|starter --dir <path>` and clean
  uninstall from Windows *Settings → Apps*.
- **Linux (x86-64):** Download and run **`iron-skies-setup-linux.sh`**
  (`chmod +x iron-skies-setup-linux.sh && ./iron-skies-setup-linux.sh`). Opens a graphical
  wizard (`zenity` / `kdialog`) on desktop sessions or an interactive terminal wizard on
  headless servers; supports **Full Europe & North Africa**, **Normandy Starter**, and
  **Dedicated Server**, plus `--yes --edition full|starter|server` for unattended setup.

### Option B — Manual Portable Archives

Each platform release ships Normandy + all 26 aircraft (~1.2 GiB client, ~114 MiB
dedicated server) and automatically mounts modular `.pck` packs placed in `packs/` at
startup (`ContentPackLoader`). All platforms share the exact same world content release
(`world-pck-2026.12.19`, 27 packs, all `< 1.8 GiB`), so future simulator patches only
require updating the base binary without re-downloading the world:

- **Linux desktop (full Europe & North Africa):**
  1. Extract `iron-skies-1.0.2-linux-x86_64.tar.gz`.
  2. Run `./install-world-packs.sh` (~31.6 GiB download, ~37.0 GiB installed in `packs/`,
     SHA-256 verified and resumable).
  3. Launch with `./iron-skies.sh`.
- **Windows desktop (full Europe & North Africa):**
  1. Extract `iron-skies-1.0.2-windows-x86_64.zip`.
  2. Double-click `install-world-packs.cmd` (or run `install-world-packs.ps1` — built-in
     PowerShell/.NET, zero extra installs needed).
  3. Launch with `iron-skies.cmd`.
- **Linux dedicated server (full Europe & North Africa collision/sim world):**
  1. Extract `iron-skies-1.0.2-server-linux-x86_64.tar.gz`.
  2. Run `./install-world-packs.sh` (auto-selects `--profile server`: 16 sim packs,
     ~18.2 GiB download, skipping client-only visual packs).
  3. Start with `./iron-skies-server.sh --headless -- --server --port 7777`.

*(While the repository is private, run `gh auth login` once before running an installer, or
paste a read-only GitHub personal access token when prompted. Pass `--no-packs` to launch
Normandy-only, or `--packs-dir <path>` to mount packs from a shared directory.)*

---

## Highlights

### 1. Deterministic 6-DOF Flight Simulation, Fleet & Hero Cockpits
- **240 Hz engine-free flight model** (`IronSkies.FlightModel`) using `double` precision
  and deterministic polynomial math (`DeterministicMath`) with zero managed heap
  allocations on the simulation step.
- **26 flyable aircraft** with blueprint-lofted 4K PBR exteriors, coefficient-table
  aerodynamics, compressible/Mach effects, hands-off cruise rigging & MIL-F-8785C Level 1
  dynamic stability, two-speed supercharger/radiator thermal limits, fuel mass shifts,
  inertial ground contact & taildragger handling, and procedural sample-free engine,
  propeller, and wind acoustics (`EngineSynth`).
- **Historically accurate 3D hero cockpits across all 26 aircraft** (Specs 0055–0056 &
  fleet-wide canopy-frame audit) with live instruments, reflector gunsights (`Revi 16 B`,
  `EZ 42`, `K-14A`, `Mk II`), armoured-windscreen periscopic refraction, cockpit FOV
  presets, OpenTrack 6-DOF UDP head tracking (`F8` / `Kp5`), and full keyboard/HOTAS
  binding parity.

### 2. Combat Simulation, Ordnance, Explosions & Learned AI Pilots
- **Weapons, ballistics & 32-part airframe damage** (`ammunition.json`, `stores.json`,
  fleet `loadouts.json`): quadratic ballistics, 24 bombs/rockets/drop tanks, sourced
  26-aircraft structural limits (`V_ne`/`V_fe`/`V_le`/over-G), progressive hit-zone
  separation/debris, historical intervalometer train bombing (`ReleaseMode.Train`) with
  open bomb bays, and daylight-calibrated gunfire tracers.
- **Realistic multi-stage bomb explosions** (Spec 0057): Hopkinson–Cranz scaled actinic
  flash, Mach-stem ground scour and humidity-gated Wilson condensation cloud, ballistic
  debris with dust whips, buoyant toroidal smoke plumes, hydrodynamic water columns,
  depth-projected surface craters, flammability-gated secondary fires, and speed-of-sound
  delayed detonation acoustics.
- **Learned AI fighter pilots & human-like perception** (Spec 0036): zero-allocation
  ISPN policy networks (`fighter_v1`, `fighter_bnz`, `fighter_turn`, `fighter_survivor`)
  flying the exact same 6-DOF physics and damage model as the player, paired with
  `PilotPerception` (sun glare, cloud-slab line of sight, and per-aircraft visibility
  envelopes).

### 3. Continental Europe, North Africa & Round-Earth Globe Mode
- **4,000 km Europe & North Africa theatre** built from Copernicus GLO-30 elevation,
  Sentinel-2 cloudless imagery, 17 high-resolution mountain patches, CDLOD/geomorphing
  terrain with altitude-dependent far terrain (up to 200 km in clear air), and North
  Africa coverage (`25°–37.5° N`, `10° W–35° E`, 22 cities, 8 desert airfields, 4 OSM
  structure bundles, 6 authored landmarks, and `water-north-africa-1944`).
- **Ground photorealism & pan-European coastal/forest/baked-LOD upgrade** (Specs 0043–0053,
  ADR-0025/0026): continuous aerial perspective, `AgX` tonemapping, PBR building/road
  atlases, backlit *bocage* hedgerows, `< 270 m AGL` 3D ground clutter ring, worker-rasterized
  urban ground mask pages, cadastral field furrows, optional `2–4 m/px` airfield ortho
  packs, 49 structure regions, 41 refined waterway packs (`<= 300 m` edge caps), 42
  coastal cliff corridors (including the White Cliffs of Dover, Rügen/Møns Klint, Amalfi,
  Capri, and Crimea), 43 ESA WorldCover-fused forest regions (`24,589` tiles / `43.08M`
  polygons), and `17,716` macro-sharded world-baked distant-LOD urban blocks with
  `--globe` `rgb3600` parity.
- **~1,030 historical 1940–1945 continental military airfields** (Spec 0035, ADR-0022)
  with mission-date availability (`MissionDate`), multi-runway geometry, and `O(1)`
  spatial indexing.
- **Destructible buildings, bridges & dams** (Specs 0022, 0040): session-only building
  demolition synced online plus multi-span bridge/dam destruction with 1944 reservoir
  restoration, breach waterfalls, and downstream valley flood waves.
- **WGS84 / EGM2008 round-Earth globe mode** (`--globe`) with ECEF flight physics,
  geodesic navigation, and globe multiplayer.

### 4. Volumetric 3D Clouds, Regional Weather & Frame Pacing
- **True 3D volumetric clouds & synchronized ground shadows** (Spec 0028): spherical-shell
  compute raymarching (`VolumetricCloudsCompositorEffect`) with `512×512` synchronized
  ground cloud shadows across terrain, water, airfields, structures, and forests, paired
  with 36 monthly ERA5 continental weather presets and a Windy-style weather map UI.
- **Megacity throughput, AA & cockpit frame pacing** (Specs 0029–0033, 0037–0038, 0042):
  Early-Z opaque shaders, async landmark/obstacle/forest/ortho streaming, selectable
  anti-aliasing (`High` defaults to MSAA 4×), `FrameClockGovernor` (`auto` cap + VRR),
  and `DOTNET_GCgen0size=0x400000` launch wrappers eliminating `>10 ms` Gen1 pauses.
- **Realistic distant aircraft spotting** (Spec 0041, ADR-0024): resolution/FOV-independent
  3D oriented silhouettes, analytical canopy/airframe sun glint, and extended low-AGL
  ground shadows (`Off` / `Realistic` / `Enhanced`).

### 5. Authoritative Multiplayer, Missions, Replays & Map Editor
- **Headless Linux dedicated server** running authoritative 240 Hz physics with 30 Hz
  ack-based delta snapshots, client prediction, lag-compensated hitboxes, authoritative
  32-part airframe damage, destruction/detonation sync, `MissionDate` sync, LAN discovery,
  optional Internet registry (`--registry-url`), passwords, and whitelists (load-tested to
  64 clients).
- **Single-player sorties, campaigns, replays & Map Editor:** Free flight, Strike, Free
  Hunt, Bomber Intercept, Duel, editable scripted missions, bit-exact deterministic replays
  (`--record` / `--replay`), and in-engine Map Editor (`--map-editor`).

### 6. Accessibility, Localisation, Packaging & Hardening
- **Accessibility & localisation:** Colour-vision palettes (Default, Deuteranopia,
  Protanopia, Tritanopia), high-contrast HUD, visual captions, UI text scaling,
  and an extensible JSON localisation catalog (`en` canonical + drop-in `user://locale/`).
- **Packaging & content distribution:** Modular `.pck` GitHub Release distribution
  (ADR-0028: thin Linux/Windows/Server base packages with `ContentPackLoader`, shared
  `< 2 GiB` world `.pck` packs, and zero-dependency Linux/Windows pack installers),
  monolithic full exports (`tools/export_builds.sh`), GC launch wrappers (`iron-skies.sh` /
  `iron-skies.cmd` / `iron-skies-server.sh`), ADR-0015 licence notices, and SHA-256
  verified source-checkout packs (`tools/fetch_assets.py`).
- **Privacy-first diagnostics & opt-in update check:**
  - `CrashReportingEnabled` and `AutoUpdateCheckEnabled` are **`false` by default**
    (strictly opt-in; zero background outbound network traffic on launch).
  - Diagnostic bundles scrub user home paths, e-mails, IPv4/IPv6 addresses, and
    bearer/auth tokens (`--write-diagnostic-bundle` or Settings → *Export diagnostic bundle*).
  - SemVer 2.0.0 update manifest evaluation (`--check-update-url`) using a generic
    User-Agent with zero personal metadata.

---

## Verification & Smoke Gates

- `./tools/run_gates.sh` (full 13-check release gate: `build`, `unittest`, `python`,
  `licenses`, `docs`, `sizes`, `takeoffs`, `mission`, `formation`, `strike`, `gunner`,
  `destruction`, `net`, `alloc`)
- `./tools/diagnostics_smoke_test.sh` (offline diagnostic bundle scrubbing, local HTTP
  manifest checks, and 10,000-step deterministic simulation soak)
- Exported binary smoke verification (`build/linux/iron-skies.sh` takeoff, PCK asset &
  learned-AI checks, plus `build/server/iron-skies-server.sh` headless server boot)
