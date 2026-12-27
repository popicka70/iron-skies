# Iron Skies 1.5 Release Notes

**Version:** `1.5.0` (`v1.5.0`, 2026-12-27)

Iron Skies is a free, open-code WW2 combat flight simulator for Linux (x86-64) and
Windows (x86-64), built on Godot 4.7 and .NET 10.

---

## What's New in 1.5.0 (since 1.4.1)

> **World packs (`world-pck-2026.12.19`) are unchanged** — existing players keep their
> `packs/*.pck` directory untouched and only need to update the thin base binary.
> `WeatherNetProtocol.Version` (`9`) and `GlobeNetProtocol.Version` (`1`) are unchanged
> (fully wire-compatible with `1.4.1` servers and clients).

- **Aerial Building Visual Realism Overhaul (Spec 0078, PR #121):**
  - Upgraded procedural building shaders (`structure_common.gdshaderinc`), extruded roof
    geometry (`ExtrudedRoofBuilder`), regional architectural palettes
    (`BuildingPaletteResolver`), and lazy close-range L0a roof/façade detail furniture
    across all 8 European and North African regional kits.
- **Factory-Drawing P-51D-25 Cockpit, Exterior & Undercarriage Rework (Specs 0139–0141, PRs #119, #122, #132):**
  - Repositioned the P-51D-25 pilot eye, instrument panel, and cockpit controls on measured
    stations backed by a new automated cockpit-layout gate (PR #117).
  - Rebuilt the P-51D-25 exterior canopy, spine, fin, tailplane, radiator scoop, exhausts,
    and lower body directly to North American Aviation drawing `109-00-109`.
  - Moved the main landing gear 31 cm forward on a properly raked leg, aligning visual
    wheels and ground-contact physics together.
- **Fleet-Wide Hull Liners, Merged-Skin Tangents & Airframe Polish (Spec 0138, PRs #118, #123, #127–#131, #133):**
  - Added interior hull liners across all **47 flyable aircraft** (including merged hull
    parts and station covers) so open bays and exterior views never expose see-through
    backfaces.
  - Unified the glazed windscreen roof, sharp bow corners, pillar bolts, and K-4 sheet
    metal camouflage across the **Bf 109 F-2, G-6, and K-4** with real tangents on merged
    aircraft skins.
  - Closed the spine fairing slit behind the canopy and unified the rounded fin/rudder tip
    on the **La-7**, and fixed inverted vertical panel-line normal-map grooves on the
    **Il-2m3** backed by a fleet-wide normal-map sign audit.
- **Automated Windows & Linux installers:**
  - Updated `IronSkies-Setup-win-x64.exe` and `iron-skies-setup-linux.sh` to `v1.5.0`.

---

## Installation (Automated Setup & Modular World Packs — ADR-0028)

> **Upgrading from `v1.0.x` / `v1.1.0` / `v1.2.0` / `v1.3.x` / `v1.4.x`?** World pack
> release **`world-pck-2026.12.19` is unchanged**. Existing players keep their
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
  1. Extract `iron-skies-1.5.0-linux-x86_64.tar.gz`.
  2. Run `./install-world-packs.sh` (~31.6 GiB download, ~37.0 GiB installed in `packs/`,
     SHA-256 verified and resumable; skip if copying an existing `packs/` folder).
  3. Launch with `./iron-skies.sh`.
- **Windows desktop (full Europe & North Africa):**
  1. Extract `iron-skies-1.5.0-windows-x86_64.zip`.
  2. Double-click `install-world-packs.cmd` (or run `install-world-packs.ps1` — built-in
     PowerShell/.NET, zero extra installs needed; skip if copying an existing `packs/`).
  3. Launch with `iron-skies.cmd`.
- **Linux dedicated server (full Europe & North Africa collision/sim world):**
  1. Extract `iron-skies-1.5.0-server-linux-x86_64.tar.gz`.
  2. Run `./install-world-packs.sh` (auto-selects `--profile server`: 16 sim packs,
     ~18.2 GiB download, skipping client-only visual packs).
  3. Start with `./iron-skies-server.sh --headless -- --server --port 7777` (see
     [`docs/dedicated-server.md`](dedicated-server.md) for `--globe`, OIDC, and online
     operation playlist options).

*(Pass `--no-packs` to launch Normandy-only, or `--packs-dir <path>` to mount packs from a
shared directory.)*

---

## Verification & Smoke Gates

- `./tools/run_gates.sh` (full 15-check release gate: `build`, `unittest`, `python`,
  `licenses`, `docs`, `sizes`, `takeoffs`, `mission`, `formation`, `strike`, `gunner`,
  `destruction`, `net`, `alloc`, `timing`)
- `./tools/diagnostics_smoke_test.sh` (offline diagnostic bundle scrubbing, local HTTP
  manifest checks for `1.5.0`, and 10,000-step deterministic simulation soak)
- `dotnet test tools/installer/IronSkies.Installer.Tests -c Release` and
  `python3 -m unittest tests/python/test_linux_installer.py`
- Exported Minimal binary smoke verification (`build/minimal/linux/iron-skies.sh --headless -- --takeoff-test`,
  `build/minimal/server/iron-skies-server.sh --headless -- --server --port 7819`, and
  packaged client-to-globe-server join verification)
