<p align="center">
  <img src="game/assets/ui/icon/iron-skies-128.png" alt="Iron Skies icon" width="96" height="96">
</p>

# Iron Skies

**An open-code WW2 combat flight simulator for Linux and Windows, built on Godot 4.7 and .NET 10.**

Iron Skies pairs a deterministic, zero-allocation 240 Hz 6-DOF flight model with **26
flyable WW2 aircraft** (blueprint-scored 4K PBR exteriors, 26/26 hero 3D cockpits,
historically authentic night lighting, and zero-sample procedural engine sound) over a
**4,000+ km Europe and North Africa theatre** in flat or WGS84 round-Earth `--globe` mode
built from real, openly licensed geodata: Copernicus elevation, Sentinel-2 imagery,
era-filtered destructible 1944 settlements across 49 regions, 297 authored landmarks,
multi-species volumetric forests and wooded swamps, bank-bounded rivers, 1944 night
operations, continental drop-in weather maps, OpenTrack 6-DOF head tracking, and
authoritative multiplayer load-tested to 64 players.

![P-51D-25 Mustang over the Normandy coast](docs/media/readme/01-hero-p51d-normandy.jpg)

*North American P-51D-25 Mustang (`PE-H`) over the Normandy coast — 4K bare-metal PBR
exterior, sky-coupled Fresnel bubble canopy and motion-blur propeller disc
([more showcase frames & procedural audio](docs/media/showcase/README.md)).*

---

## The world and the flight experience

All frames below are unedited 1280×720 in-game captures from the current build across
eight flyable types ([exact regeneration commands and honest notes](docs/media/readme/README.md)).

### 26 flyable WW2 aircraft, 4K PBR exteriors and 6-DOF aerodynamics
All **26/26 flyable RAF, USAAF and Luftwaffe aircraft** — single-engine fighters, twin-engine
heavy fighters and bombers, four-engine heavy bombers, transports and twin turbojets — ship
blueprint-scored 4K PBR exteriors ([spec 0006](docs/specs/0006-blueprint-driven-aircraft.md)),
sky/night-coupled Fresnel Perspex canopies (`docs/media/showcase/fleet-glass/`), motion-blur
propeller discs, exhaust and jet-plume FX (`docs/media/showcase/fleet-prop-exhaust/`),
contrails, wingtip vortices, and physics-driven procedural engine/airframe/weapon soundscapes
([spec 0020](docs/specs/0020-engine-sound.md), [engine sound guide](docs/audio/engine-sound.md)).
The engine-free 6-DOF flight model adds wind/Dryden turbulence, propeller gyroscopics,
asymmetric rigging, MIL-F-8785C Level 1 turn damping, high-speed control stiffening and
stall/spin dynamics across the fleet ([spec 0012](docs/specs/0012-flight-model-realism.md),
[spec 0023](docs/specs/0023-flight-handling-and-stability.md)).

### 26/26 hero 3D cockpits, night lighting and OpenTrack 6-DOF
Every flyable aircraft includes a dedicated 3D hero cockpit with 2K dial atlases, live
instruments, collimated gunsights, RPM/G-inertia cockpit motion and damped FOV zoom
([spec 0016](docs/specs/0016-photoreal-cockpits.md)). After dusk, historically calibrated
night lighting activates smoothly across the fleet — **RAF crimson flood + radium**,
**USAAF amber-red + yellow-green fluorescent**, and **Luftwaffe UV *Schwarzlicht* +
*Leuchtfarbe*** — paired with clean-room **OpenTrack UDP 6-DOF head tracking** and
per-aircraft canopy clamping ([spec 0026](docs/specs/0026-opentrack-head-tracking.md)).

![Spitfire LF Mk IX hero 3D cockpit over the Alps](docs/media/readme/06-cockpit-day-spitfire.jpg)

*Daylight hero cockpit: Spitfire LF Mk IX over the Alps with live 2K gauges, collimated
Mk II\* reflector sight, Perspex reflections and wing-mounted Hispano cannons.*

![Bf 110 G-4 night-fighter cockpit with UV Schwarzlicht over blackout Caen](docs/media/readme/07-cockpit-night-bf110.jpg)

*Night hero cockpit: Messerschmitt Bf 110 G-4 with Luftwaffe UV Schwarzlicht lighting,
self-illuminated Leuchtfarbe dials and Revi 16 B gunsight over 1944 blackout Caen.*

### 1944 night operations: flare-lit airfields and blackout towns
Twilight and night flights (`--time-of-day` or Launcher time presets) light 1944 airfields
with gooseneck paraffin runway flare paths, green approach thresholds, red stop bars,
blackout-shielded blue dispersal markers, illuminated windsocks and warm Watch Office
windows alongside fleet-wide port/starboard/tail navigation lights, gear-down landing beams,
moonlit Perspex canopies and sparse warm-amber 1944 blackout-curtain towns.

![Spitfire LF Mk IX on the flare-lit Normandy ALG at dusk](docs/media/readme/08-night-airfield-flares.jpg)

*Normandy ALG at dusk/night: Spitfire LF Mk IX landing light raking across PSP matting,
red/green nav lights, gooseneck paraffin flares, green threshold bar and Watch Office glow.*

![Me 262 A-1a night patrol over 1944 blackout Caen](docs/media/readme/09-night-blackout-me262.jpg)

*Messerschmitt Me 262 A-1a patrolling over 1944 blackout-curtain Caen with wingtip/tail
navigation lights and sparse warm tungsten window slits beneath a starry sky.*

### Destructible 1944 cities, landmarks, rivers and volumetric forests
Forty-nine regional structure bundles (45 European + 4 North African) stream 1944-filtered
settlements, road/rail networks, bridges and **297 authored landmarks**
([architecture](docs/architecture/structures.md)), with bomb- and rocket-destructible
buildings synced over multiplayer ([spec 0022](docs/specs/0022-destructible-buildings.md)).
Per-region hydrography packs render bank-bounded rivers and lakes with flow-aligned ripples
and sky Fresnel reflections ([spec 0014](docs/specs/0014-water-and-rivers.md)), while over
20,700 forest tiles (8.8 million OSM polygons) stream six European tree species and wooded
swamps across volumetric near meshes, impostors and a far canopy
([spec 0017](docs/specs/0017-vegetation-forests.md)).

![B-17G Flying Fortress over Paris with the Eiffel Tower, Les Invalides and the Seine](docs/media/readme/02-b17g-paris-landmarks.jpg)

*Boeing B-17G Flying Fortress over Paris: unobstructed Tour Eiffel, golden dome of Les
Invalides, the Seine with bridges and era-filtered Haussmann blocks to the horizon.*

![Spitfire LF Mk IX over the Rhine valley and volumetric Siebengebirge forest](docs/media/readme/03-spitfire-rhine-forest.jpg)

*Spitfire LF Mk IX (`JE-J`) banking between volumetric Siebengebirge beech/oak/conifer
forests, red-roofed riverside villages and the Fresnel-reflective Rhine.*

### 4,000+ km round-Earth Europe & North Africa theatre
A composite height stack (30 m GLO-30 tiles, 17 high-resolution mountain patches with
crest-preserving CDLOD geomorphing and procedural triplanar rock/scree, Sentinel-2 mosaics)
pairs with altitude- and weather-coupled far terrain up to 200 km
([spec 0015](docs/specs/0015-view-range.md)) and an opt-in **WGS84/EGM2008 round-Earth
mode (`--globe`)** covering Europe and **North Africa** (`26°–64° N`, `14° W–42° E`) with
22 North African city starts, 8 desert ALGs, 4 Africa OSM structure bundles, 20 authored
landmarks (Giza, Saqqara, Dahshur, Cairo, Alexandria, Tripoli, Tunis, Algiers) and
`water-north-africa-1944` ([spec 0021](docs/specs/0021-round-earth-world.md),
[spec 0025](docs/specs/0025-north-africa-theatre.md)).

![Bf 109 G-6 over the Alps in round-Earth globe mode](docs/media/readme/04-bf109-alps-globe.jpg)

*Messerschmitt Bf 109 G-6 at 5,200 m MSL in `--globe` mode above Alpine valleys,
snow-capped Bernina/Engadin ridges and curved Earth aerial perspective.*

![He 111 H-16 over the Giza Pyramids and Nile valley in North Africa](docs/media/readme/05-north-africa-giza-globe.jpg)

*Heinkel He 111 H-16 (`A1+AF`) in `--globe` mode (`desert-clear`) passing the authored
Giza Pyramids and Sphinx with Cairo and the Nile valley stretching behind.*

### Formations, missions, continental weather and multiplayer
Single-player ships free flight from 215 cities/airfields and 440 landmark starts, scripted
sorties (Strike, Free Hunt, Bomber Intercept, Duel; [docs/missions.md](docs/missions.md)),
formation AI ([spec 0013](docs/specs/0013-formation-ai.md)), bit-exact replays
([docs/replay.md](docs/replay.md)), and seven regional continental weather maps
(`clear-summer`, `channel-front`, `alpine-winter-snowstorm`, `autumn-fog-and-squalls`,
`north-sea-gale`, `desert-clear`, `khamsin-dust`, plus external drop-in JSON presets;
[spec 0024](docs/specs/0024-regional-variable-weather.md),
[docs/weather-presets.md](docs/weather-presets.md)). Dedicated headless Linux servers run
authoritative 240 Hz physics with 30 Hz ack-based delta snapshots, lag-compensated hitboxes,
destruction sync, LAN/internet browser and Docker deployment, load-tested to 64 players
([docs/multiplayer.md](docs/multiplayer.md)).

![P-47D-25 Thunderbolt formation patrol over Normandy](docs/media/readme/10-formation-weather-p47d.jpg)

*Republic P-47D-25 Thunderbolts in `clear-summer` continental weather over Normandy,
with a banking wingman trailing wingtip condensation vortices overhead.*

---

## Getting started

### Easy install for players (Windows & Linux)

No Godot, .NET, or administrator privileges are required — use the automated installer from
the [GitHub Releases](https://github.com/popicka70/iron-skies/releases) page:

- **Windows 10 / 11 (64-bit):**
  1. Download **`IronSkies-Setup-win-x64.exe`** from the latest release and double-click it.
  2. Choose **Full Europe & North Africa** (~32.8 GiB download, ~38.2 GiB disk) or
     **Normandy Starter** (~1.2 GiB — play right away and add the rest of Europe anytime
     from **Start Menu → Iron Skies → Manage World Packs**).
  3. The wizard verifies every file with SHA-256, resumes automatically if interrupted,
     creates Desktop & Start Menu shortcuts, and registers clean uninstall under
     **Settings → Apps** (keeping your graphics settings, HOTAS bindings, and replays by default).
- **Linux (x86-64 — Ubuntu, Mint, Pop!_OS, Fedora, Debian, Arch, SteamOS):**
  1. Download **`iron-skies-setup-linux.sh`** from the latest release (or run the command below):
     ```bash
     curl -fsSL https://github.com/popicka70/iron-skies/releases/latest/download/iron-skies-setup-linux.sh \
       -o iron-skies-setup-linux.sh && chmod +x iron-skies-setup-linux.sh && ./iron-skies-setup-linux.sh
     ```
  2. Opens a native desktop wizard (`zenity` / `kdialog`) or friendly terminal menu with
     **Full Europe & North Africa**, **Normandy Starter**, and **Dedicated Server** options.
  3. Installs per-user into `~/.local/share/iron-skies` (no `sudo`), adds application-menu
     and Desktop shortcuts, and puts `iron-skies` / `iron-skies-setup` in `~/.local/bin`.

*(While the repository is private, run `gh auth login` first or paste a read-only GitHub token
when prompted by the installer.)*

### Building from source (developers)

Prerequisites: **.NET SDK 10**, **Python 3.11+**, **Git LFS** (`git lfs install` before
cloning), and **Godot 4.7.2 (.NET build)** to run the game (the simulation library builds
and tests without Godot). Full build, export, installer and server instructions live in
[docs/building.md](docs/building.md) and [docs/dedicated-server.md](docs/dedicated-server.md).

A fresh clone includes the committed 40 km Normandy sample and the continental overview.
Download the optional continental terrain and world-structures packs (~8.3 GiB packed,
SHA-256 verified and incrementally updated via `content/manifest.json`):

```bash
gh auth login                                   # while the repository is private
python3 tools/fetch_assets.py --list            # inspect profiles and sizes
python3 tools/fetch_assets.py --profile europe  # or: minimal, normandy
```

Build, test and fly:

```bash
dotnet test                                     # 2,143 pure .NET sim/world tests (no Godot needed)
dotnet build game/IronSkies.Game.csproj
./tools/launch.sh                               # Linux launcher (sets DOTNET_GCgen0size=0x400000)
                                                # Windows: tools\launch.cmd (or godot --path game)

# Fly directly over Paris, North Africa (Giza) in --globe mode, or Normandy at night
godot --path game scenes/Main.tscn -- --theatre europe-1944 --aircraft b17g --start-location capital-paris
godot --path game scenes/Main.tscn -- --globe --theatre europe-1944 --aircraft he111-h16 --weather desert-clear --start-location landmark-giza-great-pyramid
godot --path game scenes/Main.tscn -- --theatre europe-1944 --aircraft bf110-g4 --time-of-day 23.5 --start-location city-caen

# Dedicated headless server + client
godot --headless --path game scenes/Multiplayer.tscn -- --server --port 7777
godot --path game scenes/Multiplayer.tscn -- --connect 127.0.0.1 --port 7777
```

## Controls

Every flight key and multi-device **Joystick / HOTAS** axis or button (with calibration,
deadzone and inversion) can be rebound under **Settings** ([UI & navigation](docs/ui.md),
[per-aircraft trim fits](docs/trim.md), [OpenTrack 6-DOF guide](docs/specs/0026-opentrack-head-tracking.md)).

| Input | Action |
| --- | --- |
| `W` / `S` · `↑` `↓` `←` `→` · `A` / `D` | Throttle · Pitch & Roll · Rudder |
| `B` · `F` · `G` · `K` / `L` | Brakes · Flaps · Gear · Radiator |
| `,` / `.` (`Shift` / `Ctrl`, `Z`) | Elevator (aileron / rudder) trim, reset trim |
| `C` · `RMB` · `Wheel` · `[` `\` `]` | Cycle camera · Orbit / look · Zoom · Cockpit FOV presets |
| `F8` · `Kp5` / `Home` | Toggle OpenTrack 6-DOF head tracking · Recenter view |
| `Space` / `LMB` · `H` · `M` · `F12` · `Esc` | Fire · Toggle HUD · Globe nav plot · Screenshot · Pause |

## Project status

Tracked in [docs/ROADMAP.md](docs/ROADMAP.md) and [docs/specs/](docs/specs/README.md):

- **M0 Bootstrap & M1 Flight core** — complete: engine-free deterministic 6-DOF core
  (zero allocations, 2,143 unit tests), MIL-F-8785C stability & asymmetric rigging across all
  26 aircraft, regional weather maps, replays, continental terrain streaming, floating origin,
  and fleet-wide procedural showcase soundscape.
- **M2 Photoreal vertical slice** — complete for Waves 1–2: all 26/26 blueprint-scored 4K PBR
  exteriors + 26/26 hero 3D cockpits + night lighting + Fresnel Perspex glass + prop/exhaust FX,
  49 Europe/North Africa structure regions, 297 authored landmarks, destructible buildings,
  20,700+ forest/swamp tiles, bank-bounded waterways, CDLOD rock terrain, and 1944 night ops;
  ongoing landmark polish and Wave 3 Eastern/Mediterranean types remain in
  [spec 0010](docs/specs/0010-europe-structures.md) / [0011](docs/specs/0011-aircraft-roster.md).
- **M3 Multiplayer & M4 Persistence** — authoritative headless server (64-player load tests,
  delta snapshots, lag compensation, online destruction sync, LAN/internet browser, admin tools,
  Docker), SQLite world persistence and in-engine map editor are in.
- **M5 Content & active work** — round-Earth `--globe` Europe & North Africa theatre, OpenTrack
  6-DOF head tracking, localisation framework, scripted sorties and opt-in diagnostics are in;
  component airframe damage & ground contact ([spec 0027](docs/specs/0027-airframe-damage-and-ground-contact.md))
  is active.

## How it is built

Iron Skies uses a spec-driven, ADR-backed workflow documented in [AGENTS.md](AGENTS.md),
[docs/SPEC.md](docs/SPEC.md) and [docs/agent-orchestration.md](docs/agent-orchestration.md).
Living specifications in [docs/specs/](docs/specs/README.md) define budgets and acceptance
criteria, irreversible choices live in [docs/adr/](docs/adr/), and parallel coding lanes work
in isolated git worktrees verified against `tools/run_gates.sh` (builds, unit and Python tests,
licence checks, deterministic take-off goldens, mission/formation/strike/gunner/destruction
tests and multiplayer smoke tests) before merge.

## Licences and credits

- **Source code:** [MIT](LICENSE) (`src/`, `game/scripts/`, `tests/`, shaders, scenes and generic tools).
- **Project-original assets:** **All rights reserved**, © 2026 Pavel Opička (GitHub: [popicka70](https://github.com/popicka70)) — see [LICENSE-ASSETS.md](LICENSE-ASSETS.md) and [ADR-0015](docs/adr/0015-open-code-protected-assets.md). Covers original 3D aircraft, cockpits, landmarks, textures, sounds, UI art, per-asset generators and README/showcase media (players may install, play, record/stream and share official media unmodified with credit). Five legacy aircraft traced from share-alike drawings remain CC BY-SA 4.0 exceptions as listed in [docs/assets-and-licensing.md](docs/assets-and-licensing.md).
- **Documentation text:** CC BY 4.0.
- **Generated map bundles** (terrain, structures, forests, waterways): **ODbL 1.0** (`© OpenStreetMap contributors`) plus source attributions.

### Third-party data and software credits

- **OpenStreetMap:** © OpenStreetMap contributors ([ODbL 1.0](https://opendatacommons.org/licenses/odbl/)).
- **Copernicus DEM (GLO-30 / GLO-90) & Water Body Mask:** © DLR e.V. 2010–2014 and © Airbus DS GmbH 2017–2021.
- **Copernicus Sentinel-2 L2A & Global Mosaic (`S2MSI_L3__MCQ`):** Contains modified Copernicus Sentinel data 2017–2025.
- **GHSL built-up era mask:** GHS-BUILT-S R2023A, European Commission JRC (Pesaresi & Politis 2023), doi:10.2905/9F06F36F-4B11-47EC-ABB0-4F8B7B1D72EA (CC BY 4.0; modified: thresholded into an era mask).
- **Other open datasets & assets:** Natural Earth 1:10m, NOAA ETOPO1, NASA Blue Marble, NGA EGM2008 via PROJ-data (public domain); Poly Haven / ambientCG materials (CC0); Black Ops One font (SIL OFL 1.1); adapted CC0/CC BY reference airframes (`spitfire-mk9`, `fw190-a8`, `me262-a1a`, `p51d-25`, `bf109-g6`, `mosquito-fb6`, `tempest-v` — full author credits in [docs/assets-and-licensing.md](docs/assets-and-licensing.md)).
- **Engine & runtime:** Godot Engine 4.7, .NET 10, Jolt Physics, ENet (MIT). Full per-path register: [docs/assets-and-licensing.md](docs/assets-and-licensing.md).
