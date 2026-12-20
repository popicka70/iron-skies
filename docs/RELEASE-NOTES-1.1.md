# Iron Skies 1.1 Release Notes

**Version:** `1.1.0` (`v1.1.0`, 2026-12-20)

Iron Skies is a free, open-code WW2 combat flight simulator for Linux (x86-64) and
Windows (x86-64), built on Godot 4.7 and .NET 10.

---

## What's New in 1.1.0 (since 1.0.2)

- **27 flyable aircraft — P-47B razorback & photoreal P-47D-25 rebuild:**
  - Added the flyable **Republic P-47B Thunderbolt** (razorback) with coefficient-table
    aerodynamics, 4K PBR exterior, LODs, hero razorback cockpit, and takeoff golden.
  - Rebuilt the **P-47D-25** bubble-top exterior, 4K PBR skin, and refitted cockpit.
  - Rebuilt both front armored windscreens to match real historical airframes: bubble-top
    arch-topped integral flat pane inside a continuous horseshoe bow on the P-47D-25, and
    curved wrap-around outer windscreen with riveted brow arch and internal flat
    rectangular armored glass slab on the P-47B (with synced periscopic optics).
- **29 European WW2 languages & ATC/radio comms** (Spec 0060 / ADR-0029):
  - Expanded localization from 5 to **29 complete European WW2 JSON locales** (`707` keys
    each), covering all game dialogs and structured ATC/radio phrases.
  - Bundled `NotoSans-Regular.ttf` (OFL) fallback font for Latin-Ext, Cyrillic, and Greek
    glyph coverage.
  - Added BCP-47 / legacy locale alias resolution, independent persisted
    `general/radio_language` (`"auto"` follows UI language), and the engine-free
    `RadioCommsModel` (`31` events).
- **Multi-genus volumetric clouds & synoptic forecast weather maps** (Spec 0058):
  - Added shimmer-free multi-genus WMO cloud morphology and fixed volumetric cloud
    compositing over transparent water and terrain.
  - Added ERA5 synoptic weather pattern grids, rotating spiraling cyclone fields, and a
    forecast-grade continental weather map with Natural Earth 110 m coastlines, MSLP
    isobars, WMO fronts, and wind streamlines.
- **Friedlander bomb blast-shock acoustics** (Spec 0059):
  - Replaced white-noise blast hiss with physically modeled Friedlander shockwave DSP,
    distance-attenuated N-wave air snap, rolling atmospheric thunder, canopy low-pass
    filtering, and yield/warhead/medium differentiation.
- **Automated Windows & Linux installers:**
  - Ships updated one-step `IronSkies-Setup-win-x64.exe` (Windows 10/11 GUI wizard) and
    `iron-skies-setup-linux.sh` (Linux GUI/CLI setup) preserving `packs/*.pck` across
    upgrades and preserving player settings and replays on uninstall by default.

---

## Installation (Automated Setup & Modular World Packs — ADR-0028)

> **Upgrading from `v1.0.1` / `v1.0.2`?** World pack release **`world-pck-2026.12.19` is
> unchanged**. Existing players keep their `packs/*.pck` directory untouched and only need
> to update the thin base binary (no ~32 GiB world re-download).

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

Each platform release ships Normandy + all 27 aircraft (~1.2 GiB client, ~114 MiB
dedicated server) and automatically mounts modular `.pck` packs placed in `packs/` at
startup (`ContentPackLoader`). All platforms share the exact same world content release
(`world-pck-2026.12.19`, 27 packs, all `< 1.8 GiB`):

- **Linux desktop (full Europe & North Africa):**
  1. Extract `iron-skies-1.1.0-linux-x86_64.tar.gz`.
  2. Run `./install-world-packs.sh` (~31.6 GiB download, ~37.0 GiB installed in `packs/`,
     SHA-256 verified and resumable; skip if copying an existing `packs/` folder).
  3. Launch with `./iron-skies.sh`.
- **Windows desktop (full Europe & North Africa):**
  1. Extract `iron-skies-1.1.0-windows-x86_64.zip`.
  2. Double-click `install-world-packs.cmd` (or run `install-world-packs.ps1` — built-in
     PowerShell/.NET, zero extra installs needed; skip if copying an existing `packs/`).
  3. Launch with `iron-skies.cmd`.
- **Linux dedicated server (full Europe & North Africa collision/sim world):**
  1. Extract `iron-skies-1.1.0-server-linux-x86_64.tar.gz`.
  2. Run `./install-world-packs.sh` (auto-selects `--profile server`: 16 sim packs,
     ~18.2 GiB download, skipping client-only visual packs).
  3. Start with `./iron-skies-server.sh --headless -- --server --port 7777`.

*(While the repository is private, run `gh auth login` once before running an installer, or
paste a read-only GitHub personal access token when prompted. Pass `--no-packs` to launch
Normandy-only, or `--packs-dir <path>` to mount packs from a shared directory.)*

---

## Verification & Smoke Gates

- `./tools/run_gates.sh` (full 13-check release gate: `build`, `unittest`, `python`,
  `licenses`, `docs`, `sizes`, `takeoffs`, `mission`, `formation`, `strike`, `gunner`,
  `destruction`, `net`, `alloc`)
- `./tools/diagnostics_smoke_test.sh` (offline diagnostic bundle scrubbing, local HTTP
  manifest checks for `1.1.0`, and 10,000-step deterministic simulation soak)
- `dotnet test tools/installer/IronSkies.Installer.Tests -c Release` and
  `python3 -m unittest tests/python/test_linux_installer.py`
- Exported Minimal binary smoke verification (`build/minimal/linux/iron-skies.sh --headless -- --takeoff-test`
  and `build/minimal/server/iron-skies-server.sh --headless -- --server --port 7819`)
