<p align="center">
  <img src="game/assets/ui/icon/iron-skies-128.png" alt="Iron Skies icon" width="96" height="96">
</p>

# Iron Skies

**An open-code WW2 combat flight simulator for Linux and Windows, built on Godot 4.7 and .NET 10.**

Iron Skies pairs a deterministic, zero-allocation 240 Hz 6-DOF flight model with a
4,000 km European theatre and an opt-in WGS84 round-Earth globe mode generated from real,
openly licensed geodata: Copernicus elevation, Sentinel-2 imagery, era-filtered 1944
OpenStreetMap settlements, authored European landmarks, multi-species forests and wooded
swamps, bank-bounded rivers, hero 3D cockpits, physics-driven procedural engine sound,
and authoritative multiplayer load-tested with 64 clients.

![Spitfire LF Mk IX over the Normandy coast](docs/media/showcase/06-three-quarter-closeup.jpg)

*Supermarine Spitfire LF Mk IX (`MK392 JE-J`) over the Normandy coast — the current
photorealistic showcase airframe ([more showcase frames](docs/media/showcase/README.md)).*

---

## The world and the flight experience

All frames below are unedited 1280×720 in-game captures from the current build
([exact regeneration commands and honest notes](docs/media/readme/README.md)). Exterior
views show only the Spitfire LF Mk IX showcase model while the rest of the fleet awaits
its photorealistic rebuild.

### Cities, era-filtered 1944 structures and authored landmarks
Forty-four regional bundles stream 1944-filtered settlements, road/rail networks,
bridges and 60+ authored European monuments across the theatre
([architecture](docs/architecture/structures.md)).

![Paris with the Eiffel Tower, Les Invalides and the Seine](docs/media/readme/01-paris-landmarks.jpg)

*Paris at ~490 m MSL: authored Tour Eiffel and Les Invalides, the Seine with bridges,
and era-filtered Haussmann blocks stretching to the horizon.*

### Rivers, valleys and coastal water
Per-region hydrography packs render bank-bounded, height-profiled rivers and lakes with
flow-aligned ripples, Fresnel sky reflections and a far water mask that stays legible
from altitude ([spec 0014](docs/specs/0014-water-and-rivers.md)).

![Rhine valley near the Siebengebirge](docs/media/readme/02-rhine-valley.jpg)

*The Rhine curving between wooded Siebengebirge slopes and red-roofed riverside towns.*

### Multi-species forests and wooded swamps
Over 20,700 streamed forest tiles (8.8 million OSM polygons) place six European tree
species across volumetric near meshes, dithered impostors and a far terrain canopy,
including lower, open wooded swamps (`wetland=swamp`) across Eastern and Northern Europe
([spec 0017](docs/specs/0017-vegetation-forests.md)).

![Low pass over volumetric Siebengebirge forest](docs/media/readme/03-forest-low-pass.jpg)

*Volumetric beech, oak and conifer crowns along the Siebengebirge ridges and forest tracks.*

![Pripyat wooded swamp and braided river in globe mode](docs/media/readme/04-pripyat-swamp.jpg)

*Stunted alder/birch wooded swamps and braided river meanders near Pinsk in `--globe` mode.*

### Continental Europe, mountain ranges and WGS84 globe mode
A composite height stack (30 m GLO-30 tiles, 17 high-resolution mountain patches,
Sentinel-2 mosaics) pairs with altitude-dependent far terrain (up to 200 km in clear air)
and an opt-in WGS84/EGM2008 round-Earth mode (`--globe`) with ECEF physics, geodesic
navigation and globe multiplayer ([spec 0021](docs/specs/0021-round-earth-world.md)).

![Round-Earth globe view at 8,500 m over northern Italy and the Alps](docs/media/readme/05-globe-high-altitude.jpg)

*8,500 m MSL over northern Italy (`--globe`): Lake Como, valley settlements, aerial
perspective and the curved Alpine chain.*

![Bernina and Engadin Alps at 4,200 m](docs/media/readme/06-alps-peaks.jpg)

*Snow-capped Alpine ridges at 4,200 m MSL combining Copernicus GLO-30 relief with 30 m
Sentinel-2 imagery.*

### Hero 3D cockpits and procedural engine audio
Ten flyable aircraft ship measured 3D hero cockpits with 2K dial atlases, live gauges and
reflector sights ([spec 0016](docs/specs/0016-photoreal-cockpits.md)). Every engine —
V12, radial, H-24 and turbojet — is synthesised at runtime with zero audio samples from
combustion firing orders, propeller blade-pass acoustics, supercharger whine and exhaust
mass flow ([engine sound guide](docs/audio/engine-sound.md)).

![Spitfire LF Mk IX hero 3D cockpit over the Alps](docs/media/readme/07-cockpit-alps.jpg)

*Spitfire LF Mk IX cockpit over the Alps: live instruments, glowing Mk II reflector sight
and wing-mounted Hispano cannons.*

### Missions, formations, replays and multiplayer
Single-player includes free flight from airfields, capitals and mountain ranges, scripted
sorties (Strike, Free Hunt, Bomber Intercept, Duel; [docs/missions.md](docs/missions.md)),
formation AI ([spec 0013](docs/specs/0013-formation-ai.md)) and bit-exact deterministic
replays ([docs/replay.md](docs/replay.md)). Dedicated headless servers run authoritative
240 Hz physics with 30 Hz ack-based delta snapshots, lag-compensated hitboxes and LAN
discovery, load-tested to 64 players ([docs/multiplayer.md](docs/multiplayer.md)).

![Spitfire LF Mk IX formation patrol over Normandy](docs/media/readme/08-formation-sortie.jpg)

*Spitfire LF Mk IX patrol over 1944 Normandy fields, villages and scattered cumulus clouds.*

### Dynamic atmosphere and golden-hour lighting
Regional weather maps (`clear-summer`, `channel-front`, `alpine-winter-snowstorm`,
`autumn-fog-and-squalls`, `north-sea-gale`, plus drop-in custom JSON presets in
[docs/weather-presets.md](docs/weather-presets.md)) drive spatially blended wind shear,
turbulence, Koschmieder visibility, multi-layer clouds, fog, rain, snowstorms and
lightning across Europe ([spec 0024](docs/specs/0024-regional-variable-weather.md)),
paired with sun-elevation-coupled twilight/golden-hour sky lighting and shaded 1944
airfield surfaces.

![Normandy coast at golden hour](docs/media/readme/09-coast-golden-hour.jpg)

*Normandy bay at golden hour (`--sun-elevation 7.5`) over the continental Europe theatre.*

---

## Getting started

Prerequisites: **.NET SDK 10**, **Python 3.11+**, **Git LFS** (`git lfs install` before
cloning), and **Godot 4.7.2 (.NET build)** to run the game (the simulation library builds
and tests without Godot). Full build, export and server instructions live in
[docs/building.md](docs/building.md) and [docs/dedicated-server.md](docs/dedicated-server.md).

A fresh clone includes the committed 40 km Normandy sample and the continental overview.
Download the optional continental terrain and world-structures packs (~8.4 GiB packed,
SHA-256 verified and incrementally updated via `content/manifest.json`):

```bash
gh auth login                                   # while the repository is private
python3 tools/fetch_assets.py --list            # inspect profiles and sizes
python3 tools/fetch_assets.py --profile europe  # or: minimal, normandy
```

Build, test and fly:

```bash
dotnet test                                     # pure .NET 6-DOF sim core (no Godot needed)
dotnet build game/IronSkies.Game.csproj
godot --path game                               # launcher (Single Player / Host & Play / Join)

# Fly directly over Paris, or launch round-Earth globe mode over the Alps
godot --path game scenes/Main.tscn -- --theatre europe-1944 --start-location capital-paris
godot --path game scenes/Main.tscn -- --globe --theatre europe-1944 --air-start \
  --spawn-lat 45.80 --spawn-lon 9.60 --altitude 5000 --heading 335

# Dedicated headless server + client
godot --headless --path game scenes/Multiplayer.tscn -- --server --port 7777
godot --path game scenes/Multiplayer.tscn -- --connect 127.0.0.1 --port 7777
```

## Controls

Every flight key and multi-device **Joystick / HOTAS** axis or button (with calibration,
deadzone and inversion) can be rebound under **Settings** ([UI & navigation](docs/ui.md),
[per-aircraft trim fits](docs/trim.md)).

| Input | Action |
| --- | --- |
| `W` / `S` · `↑` `↓` `←` `→` · `A` / `D` | Throttle · Pitch & Roll · Rudder |
| `B` · `F` · `G` · `K` / `L` | Brakes · Flaps · Gear · Radiator |
| `,` / `.` (`Shift` / `Ctrl`, `Z`) | Elevator (aileron / rudder) trim, reset trim |
| `C` · `RMB` · `Wheel` · `Home` | Cycle camera · Orbit / look · Zoom · Reset view |
| `Space` / `LMB` · `H` · `M` · `F12` · `Esc` | Fire · Toggle HUD · Globe nav plot · Screenshot · Pause |

## Project status

Tracked in [docs/ROADMAP.md](docs/ROADMAP.md) and [docs/specs/](docs/specs/README.md):

- **M0 Bootstrap & M1 Flight core** — complete: engine-free 6-DOF deterministic core
  (`0.125 µs`/step, zero allocations), engine/damage/trim/formation systems, replays,
  continental terrain streaming, floating origin, procedural engine audio.
- **M2 Photoreal vertical slice** — in progress: 44 European structure regions, 60+
  authored landmarks, multi-species forests/swamps, bank-bounded rivers, altitude-coupled
  view range, ten hero 3D cockpits and the Spitfire LF Mk IX showcase exterior are in.
  Remaining exterior airframes are awaiting a blueprint-audited photoreal art rebuild.
- **M3 Multiplayer** — vertical slice & 64-player load tests passing (authoritative
  server, delta snapshots, lag compensation, LAN browser, Docker); internet registry and
  admin tools remain open.
- **M4 Persistence & M5 Content / 1.0** — opt-in round-Earth WGS84 globe mode (`--globe`),
  scripted sorties and game icon are in; SQLite world persistence, in-engine editor,
  campaign and 1.0 polish are ahead.

## How it is built

Iron Skies uses a spec-driven, ADR-backed workflow documented in [AGENTS.md](AGENTS.md),
[docs/SPEC.md](docs/SPEC.md) and [docs/agent-orchestration.md](docs/agent-orchestration.md).
Living specifications in [docs/specs/](docs/specs/README.md) define budgets and acceptance
criteria, irreversible choices live in [docs/adr/](docs/adr/), and parallel AI coding
lanes work in isolated git worktrees verified against `tools/run_gates.sh` (builds, unit
and Python tests, licence checks, deterministic take-off goldens, mission/formation/strike/
gunner tests and multiplayer smoke tests) before merge.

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
- **Other open datasets & assets:** Natural Earth 1:10m, NOAA ETOPO1, NASA Blue Marble, NGA EGM2008 via PROJ-data (public domain); Poly Haven / ambientCG materials (CC0); Black Ops One font (SIL OFL 1.1); Spitfire LF Mk IXc MH434 base mesh by `mgg8` / airmuseums (CC0 1.0, adapted).
- **Engine & runtime:** Godot Engine 4.7, .NET 10, Jolt Physics, ENet (MIT). Full per-path register: [docs/assets-and-licensing.md](docs/assets-and-licensing.md).
