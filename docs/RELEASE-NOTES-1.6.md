# Iron Skies 1.6 Release Notes

**Version:** `1.6.1` (`v1.6.1`, 2026-12-30)

Iron Skies is a free, open-code WW2 combat flight simulator for Linux (x86-64) and
Windows (x86-64), built on Godot 4.7 and .NET 10.

---

## What's New in 1.6.1 (since 1.6.0)

> **World packs (`world-pck-2026.12.19`) are unchanged** — existing players keep their
> `packs/*.pck` directory untouched and only need to update the thin base binary (zero
> ~32 GiB terrain re-download).
>
> **Multiplayer protocol compatibility:** `WeatherNetProtocol.Version` (`9`),
> `GlobeNetProtocol.Version` (`1`), and all `NetProtocol` / `OnlineNetProtocol` /
> `OidcNetProtocol` wire formats are unchanged from `1.6.0`; `1.6.1` clients and servers
> remain wire-compatible with `1.6.0`.

- **Frame-Pacing, Combat, Bombing & Heavy-Weather Performance Overhaul (PR #215):**
  - **Eliminated periodic `200 m` refocus GPU-readback stalls across all flights:**
    Replaced in-place `MultiMesh.Mesh` swaps on populated L0a/L0b roof layers in
    `StructureStreamer.NearDetail` (which forced Godot 4.7 Forward+ `RD::buffer_get_data()`
    pipeline drains every 200 m) with one-way `MultiMesh` rebuilds from retained CPU
    buffers, and converted all remaining destruction overlay/roof/furniture updates to bulk
    `RenderingServer.MultimeshSetBuffer` uploads (London Spitfire `Ultra` hitches `3 → 0`,
    `max 30.34 → 21.23 ms`; B-17G `High` `9 → 0`, `max 16.06 → 10.77 ms`; London `--globe`
    `2 → 0`, `max 28.61 → 21.60 ms`).
  - **Gunfire & carpet-bombing physics + JIT prewarm:** Added lock-free
    `IGroundSurfaceBounds.UpperBoundHeightAt` terrain height-bound gating (including
    conservative 7-dam radius gating in `DamReservoirAndFloodRenderer` and fused
    `CarvedTerrain.DetailedGround.HeightAt`), `Isa.Density`, and combined vehicle/train
    AABB early-outs (`Hurricane Mk IIb` 12-gun fire `50.5 → 63.9 fps`, `phys 12.36 → 4.27 ms`,
    back to 100% GPU-bound parity with idle). Added an open-addressed 4 km spatial edge
    grid to `RailNetworkGraph` for zero-alloc `RailNetworkState.ApplyBlast` over 201k
    edges plus `WarmDetonationAndDestructionJit()` pre-JIT during loading (B-17G
    `20×250lb` bomb-bay `max 485.31 → 24.24 ms`, hitches `23 → 2`; Lancaster
    `cookie+12×500lb` `max 67.69 → 34.37 ms`, hitches `9 → 2`).
  - **Living-world train & `--globe` CPU cuts:** Staggered `TrainConsistSim` consists
    across 10 Hz sub-ticks, skipped settled parked/dwelling car pose queries, cached
    `Globe.SurfaceAt` per consist and stationary ground vehicle, and throttled `--globe`
    ambient air `ApplyWeather` to 10 Hz.
  - **Heavy-weather volumetric clouds & runtime hygiene:** Optimized
    `volumetric_clouds_raymarch.glsl` and `volumetric_clouds_rain.glslinc` (cutting 4K
    `Ultra` thunderstorm cloud pass `10.25 → 8.41 ms` / `-18%`, `37.4 → 40.5 fps`, and
    fog-stratus `-10%` with indistinguishable visuals), disposed
    `OpticalFinishCompositorEffect` RD resources in `_ExitTree()` (`7 → 0` leaked RD
    RIDs), and raised `rendering/limits/global_shader_variables/buffer_size=262144`
    (`0` dense-city shader instance-uniform overflow errors).
- **North Africa Landmarks & Desert Biome Overhaul (Spec 0025, PR #214):**
  - Sculpted all **15 Egyptian pyramids** (Giza plateau, Saqqara Step Pyramid, Dahshur
    Bent & Red Pyramids, and Meidum) and the **Great Sphinx** in full mid-1944
    running-bond limestone/granite detail with embedded Copernicus GLO-90 DEM sand-apron
    seating and carved masonry features (including Menkaure's 3D north-face demolition
    breach and Khafre's smooth Tura apex cap).
  - Overhauled **Cairo Citadel** (Mosque of Muhammad Ali, Mosque of Al-Nasir Muhammad,
    Saladin escarpment), **Alexandria Qaitbay Citadel**, **Tripoli Red Castle**, and
    **Algiers Casbah Citadel** with AgX-calibrated stone/limewash tones, matte stone
    grain (`landmark_packed_common.gdshaderinc`), watertight harbour/hillside walls, and
    **20 registered visual precincts**.
  - Fixed the North Africa desert biome shading in `terrain_common.gdshaderinc` and
    suppressed European field hedgerows (`FieldBocageModel`) and meadow ground clutter
    (`GroundClutterRing`) in arid desert terrain.
- **Automated Windows & Linux installers:**
  - Updated `IronSkies-Setup-win-x64.exe` and `iron-skies-setup-linux.sh` to `v1.6.1`.

---

## Previously in 1.6.0 (since 1.5.0)

> **World packs (`world-pck-2026.12.19`) are unchanged** — existing players keep their
> `packs/*.pck` directory untouched and only need to update the thin base binary (zero
> ~32 GiB terrain re-download).
>
> **Multiplayer protocol compatibility:** `WeatherNetProtocol.Version` (`9`),
> `GlobeNetProtocol.Version` (`1`), and core `NetProtocol` (`Entity`, `Destruction`,
> `AAA`, and `Hazard` v1) are unchanged, so standard competitive TheatreOps sessions remain
> wire-compatible with `1.5.0`. However, `OnlineNetProtocol` and `OidcNetProtocol` add
> optional trailing wire extensions for Co-op play mode, mission profiles & pacing tiers,
> action-radio vector requests, and OIDC admin roster sync — **servers and clients using
> Online Operations Co-op, mission pacing tiers, action radio, or managed OIDC admin
> controls should update to `1.6.0` together.**

- **ADR-0067 Photorealistic Rendering Leap (Specs 0154, 0155, 0079, 0080; PRs #195, #206–#211):**
  - **Shadow-aware atmosphere, photographic AgX & optical finish (Spec 0154):** Added
    `atmo_fog_lit` shadow-aware foreground aerial perspective (removing the milky blue
    foreground veil inside cloud shadows while preserving distant Koschmieder visibility),
    calibrated photographic `AgX` contrast and high-threshold HDR optical sun-break bloom,
    added the lightweight `OpticalFinishCompositorEffect` (halo-clamped anti-shimmer CAS
    plus subtle exterior-only lens vignette; `0 ms` on Low or `--no-optical-finish`),
    strengthened exterior camera-shutter propeller blur while preserving clean cockpit
    visibility, and deepened urban contact AO and slate/terracotta roof finish.
  - **Volumetric cloud undersides, self-shadowing, silver lining & sky reflections (Spec 0155, PR #195):**
    Sculpted Nyquist-bandlimited billowing undersides and optical-thickness relief across
    stratiform and convective clouds, tightened deterministic local billow self-shadowing,
    added dual-lobe forward-scatter silver lining and crepuscular sun-gap shafts with
    anti-shimmer crispness fixes, packed a `128²` spatial skylight map, and mirrored live
    overhead clouds into the sky/reflection probe.
  - **3D Normandy *bocage* hedgerows & 11-species forest canopy (Spec 0079):** Shipped
    two-tier 3D *bocage* hedgerows (shader-space ridge normal/shadow relief out to `~4 km`
    handed off smoothly from zero-alloc deterministic `MultiMesh` 3D field hedges and
    emergent oak/elm trees), expanded European forests to **11 tree species** with regional
    and seasonal mixes, added leaf-cluster shading and depth-shaded impostors, and added a
    continuous bumpy far forest canopy.
  - **Unified fleet-wide layered aircraft & cockpit PBR materials (Spec 0080):** Added
    engine-free `AircraftMaterialFinishModel` and a shared layered PBR shader core across
    all **47 flyable aircraft** (pre-warmed for intact and battle-damaged states with zero
    mid-flight swap hitches) delivering Alclad bare-metal grain and panel breakup, satin
    wartime camouflage, doped linen fabric, stressed-skin waviness, deterministic squadron
    wear, dynamic rain wetness, distinct cockpit material classes, and subtle sun-facing
    canopy micro-scratches.
- **Fleet-Wide 47-Aircraft 3D Model, Cockpit & Station Fidelity Overhaul + Realistic Roads (Specs 0136, 0138–0141, 0145–0153; PRs #135–#175, #178–#184, #186–#189, #194, #196, #198–#204):**
  - Fixed inverted green channels across 40 cockpit normal maps, closed glazing slits and
    free canopy bar ends across all 47 aircraft, sealed extended cockpit see-through across
    all closed-cockpit fighters, bombers, and transports (`0.0 deg²`), and locked **47/47**
    Spec 0139 cockpit station layouts and Spec 0140 side profiles in CI.
  - Completed Spec 0138 exterior shape overhauls across 17 multi-engine, bomber, and
    specialist airframes (Wellington, Mosquito, Po-2, B-25J, B-26B, B-17G, A-20G,
    Lancaster, Ar 234, He 111, B-24J, Ju 88, Il-4, Tu-2S, Ju 87 D-5, Halifax, and Pe-2FT),
    alongside C-47A, Spitfire Mk IIa, Bf 109 hood-sill, and P-51D-25 refinements.
  - Completed dedicated exterior, landing-gear, 4K PBR skin, and hero 3D cockpit fidelity
    overhauls for the **La-5FN** (Spec 0145), **La-7** (Spec 0146), **I-16 Type 24**
    (Spec 0149), **Yak-1** (Spec 0150), **Yak-3** (Spec 0151), **Yak-9D** (Spec 0152), and
    **Fw 190 A-8** (Spec 0153).
  - Upgraded roads to realistic multi-surface asphalt, paved, gravel, and dirt materials
    (Spec 0148, PR #198) and removed the unnecessary runway takeoff prompt hint (PR #203).
- **Online Multiplayer, Co-op & Server Hardening (Specs 0142–0144, 0147; PRs #176, #177, #185, #190, #197):**
  - Added the managed official server list (`ManagedServerListModel`) and Ready Room Server
    Admin / OIDC RBAC management controls (Spec 0142, PR #176).
  - Added Online mission variety, Co-op and PvP play modes, airborne combat, long-range
    bomber missions, and AI bomber-swarm defense (Spec 0143, PR #185).
  - Added online action-radio guidance, VHF HUD radio feed, and Fast / Medium / Long-Term
    mission pacing tiers (Spec 0147, PR #197).
  - Hardened dedicated servers against DDoS floods with packet rate limiting, automatic
    bans (`ServerIngressGuard`), and bounded rolling server logs (`ServerRollingLogger`,
    Spec 0144, PR #190).
  - Fixed controls rebinding for rocker axes, `Delete`/`Backspace` clearing, and unmapped
    HOTAS Start/Back gating (PR #177).
- **Automated Windows & Linux installers:**
  - Updated `IronSkies-Setup-win-x64.exe` and `iron-skies-setup-linux.sh` to `v1.6.0`.

---

## Installation (Automated Setup & Modular World Packs — ADR-0028)

> **Upgrading from `v1.0.x` / `v1.1.0` / `v1.2.0` / `v1.3.x` / `v1.4.x` / `v1.5.0` / `v1.6.0`?** World
> pack release **`world-pck-2026.12.19` is unchanged**. Existing players keep their
> `packs/*.pck` directory untouched and only need to update the thin base binary (no
> ~32 GiB world re-download).

### Option A — Automated User-Friendly Setup (Recommended)

Zero prerequisites, no administrator/root password required, resumable SHA-256 downloads,
desktop/Start Menu shortcuts, and clean uninstall preserving your settings & replays:

- **Windows 10 / 11 (x86-64):** Download and double-click **`IronSkies-Setup-win-x64.exe`**.
  Choose **Full Europe & North Africa** or **Normandy Starter** (upgradeable anytime from
  Start Menu → *Manage World Packs*). Supports unattended installs via
  `--silent --edition full|starter --dir <path>` and clean uninstall from Windows
  *Settings → Apps*.
- **Linux (x86-64):** Download and run **`iron-skies-setup-linux.sh`**
  (`chmod +x iron-skies-setup-linux.sh && ./iron-skies-setup-linux.sh`). Opens a graphical
  wizard (`zenity` / `kdialog`) on desktop sessions or an interactive terminal wizard on
  headless servers; supports **Full Europe & North Africa**, **Normandy Starter**, and
  **Dedicated Server**, plus `--yes --edition full|starter|server` for unattended setup.

### Option B — Manual Portable Archives

Each platform release ships Normandy + all 47 aircraft and automatically mounts modular
`.pck` packs placed in `packs/` at startup (`ContentPackLoader`). All platforms share the
exact same world content release (`world-pck-2026.12.19`, 27 packs, all `< 1.8 GiB`):

- **Linux desktop (full Europe & North Africa):**
  1. Extract `iron-skies-1.6.1-linux-x86_64.tar.gz`.
  2. Run `./install-world-packs.sh` (~31.6 GiB download, ~37.0 GiB installed in `packs/`,
     SHA-256 verified and resumable; skip if copying an existing `packs/` folder).
  3. Launch with `./iron-skies.sh`.
- **Windows desktop (full Europe & North Africa):**
  1. Extract `iron-skies-1.6.1-windows-x86_64.zip`.
  2. Double-click `install-world-packs.cmd` (or run `install-world-packs.ps1` — built-in
     PowerShell/.NET, zero extra installs needed; skip if copying an existing `packs/`).
  3. Launch with `iron-skies.cmd`.
- **Linux dedicated server (full Europe & North Africa collision/sim world):**
  1. Extract `iron-skies-1.6.1-server-linux-x86_64.tar.gz`.
  2. Run `./install-world-packs.sh` (auto-selects `--profile server`: 16 sim packs,
     ~18.2 GiB download, skipping client-only visual packs).
  3. Start with `./iron-skies-server.sh --headless -- --server --port 7777` (see
     [`docs/dedicated-server.md`](dedicated-server.md) for `--globe`, OIDC, and online
     operation playlist options).

*(Pass `--no-packs` to launch Normandy-only, or `--packs-dir <path>` to mount packs from a
shared directory.)*

---

## Verification & Smoke Gates

- `./tools/run_gates.sh` (full 15-check release gate: `build`, `unittest` + `timing`
  — **5,096** `.NET` `IronSkies.FlightModel.Tests` passing, `python` — **1,084** Python
  unit tests plus fleet gun-placement, side-profile, crew-station & station-arc gates,
  `licenses`, `docs`, `sizes`, `takeoffs`, `mission`, `formation`, `strike`, `gunner`,
  `destruction`, `net`, `alloc`)
- `./tools/diagnostics_smoke_test.sh` (offline diagnostic bundle scrubbing, local HTTP
  manifest checks for `1.6.1`, and 10,000-step deterministic simulation soak)
- `dotnet test tools/installer/IronSkies.Installer.Tests -c Release` (**14** `.NET`
  installer tests; **5,110** `.NET` tests total) and
  `python3 -m unittest tests/python/test_linux_installer.py` (**4** Linux installer tests)
- `python3 tools/gen_export_presets.py --check`, `python3 tools/check_docs.py`,
  `python3 tools/check_licenses.py`, `python3 tools/check_file_sizes.py`, and
  `python3 tools/check_gun_placement.py`
- Exported Minimal binary smoke verification (`build/minimal/linux/iron-skies.sh --headless -- --takeoff-test`,
  `build/minimal/server/iron-skies-server.sh --headless -- --server --port 7819`, and
  packaged client-to-globe-server join verification)
