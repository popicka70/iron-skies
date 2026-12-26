# ADR-0064: Multi-crew UI mode separation, weapon safety & always-visible non-pilot station schematic

- **Status:** Accepted (extends [ADR-0046](0046-non-pilot-crew-stations-architecture.md) Pillar 4; preserves [ADR-0001](0001-engine-and-language.md), [ADR-0007](0007-csharp-runtime.md), [ADR-0029](0029-multilingual-localization-and-radio-comms.md), and [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md))
- **Date:** 2026-12-26
- **Area:** UI, input, cameras, combat, multiplayer, localization
- **Related:** [ADR-0046](0046-non-pilot-crew-stations-architecture.md),
  [owner preferences](../wiki/owner-preferences.md),
  [camera and HUD policy](../wiki/camera-and-hud.md),
  [spec 0095](../specs/0095-non-pilot-crew-stations-core.md),
  [spec 0131](../specs/0131-crew-station-ui-mode-and-weapon-separation.md)

## Context

[ADR-0046](0046-non-pilot-crew-stations-architecture.md) and [Spec 0095](../specs/0095-non-pilot-crew-stations-core.md) delivered first-person 3D non-pilot crew stations and the bottom-right clickable `CrewStationSchematicOverlay` across all multi-crew aircraft. Hands-on playtesting and a targeted audit of `CrewStationSchematicOverlay.cs`, `GunnerSightOverlay.cs`, `Main.PlayerGunner.cs`, `Main.InputAndMenu.cs`, `MultiplayerMain.Crew.cs`, and `MultiplayerMain.InputAndMenu.cs` identified five interacting UX and input-arbitration defects:

1. **Clicking a crew position also fires weapons (five compounding causes):**
   - **No LMB release latch across station/capture transitions:** Clicking a station node triggers `_GuiInput` -> `EnterCrewStation` -> `SyncMouseModeForActiveView()`, which immediately switches `Input.MouseMode` to `Captured` (on entering Gunner) or switches to `Cockpit` (on clicking Pilot). Because a human click stays held for `70–150 ms` while `_PhysicsProcess` polls `Input.IsMouseButtonPressed(MouseButton.Left)` at `240 Hz`, the very next physics tick (`~4 ms` later) sees `MouseMode == Captured` (or `Cockpit` with unpinned schematic) and fires a live burst from the turret or pilot forward guns.
   - **Unabsorbed panel clicks:** `CrewStationSchematicOverlay._GuiInput` only calls `AcceptEvent()` within the `15 px` node hit radius; clicks on the silhouette background, header, border, or footer fall through to `_UnhandledInput` and fire weapons.
   - **Incomplete Pilot/MP mouse-fire gating:** `Main.InputAndMenu.cs` only suppresses pilot mouse fire when `IsPinned == true` (firing pilot guns when clicking an auto-flashing schematic), and `MultiplayerMain.InputAndMenu.cs` never suppresses mouse fire for the schematic or Bombardier at all.
   - **Multiplayer `_Input` ordering inversion:** `MultiplayerMain.Crew.cs` hooks `MpCrewInputHook._Input`, which runs *before* Godot `_GuiInput`, swallowing clicks over the schematic and firing the gun before `CrewStationSchematicOverlay` receives the event.
   - **Half-safe pinned gunner state:** While pinned (`Ctrl+C`), gunner mouse aiming stops, yet clicking outside the schematic still sets `_gunnerTriggerHeld = true` and fires blind with a visible cursor.
2. **Impossible to tell at a glance whether the player is operating the weapon or selecting a station:** `GunnerSightOverlay` displays identical `TRACK` / `SIGHT` badges and `LMB Fire` hints regardless of whether mouse capture / weapon control is active or free-cursor station selection is active.
3. **Awkward mode switching:** Switching between turret operation and cursor station selection requires the two-key chord `Ctrl+C` both to enter and to exit, with no single-key toggle, no clickable mode button on the schematic, and no safe click-on-view re-engagement.
4. **Non-pilot silhouette disappears after `3.5 s`:** In non-pilot seats (`Gunner`, `Bombardier`, `Observer`), the aircraft planform auto-hides after `3.5 s`, removing continuous awareness of own-aircraft station layout, AI crew health/ammo, and mouse-over position selection.
5. **Multiplayer menu-resume cursor regression & engine-count mismatch:** `MultiplayerMain.InputAndMenu.cs` (`OnInGameMenuContinued`) unconditionally sets `Input.MouseMode = Captured` instead of syncing to the active crew mode, and `CrewStationSchematicOverlay.InferEngineCount` draws twin wing nacelles even for single-engine multi-crew types (`ju87d`, `po2`).

## Decision

Extend [ADR-0046](0046-non-pilot-crew-stations-architecture.md) Pillar 4 with a clean, deterministic, engine-free two-mode crew-control contract shared 1:1 by Single-Player and Multiplayer:

### 1. Engine-Free `CrewStationControlModel` & Absolute Weapon/UI Separation

Introduce `src/IronSkies.FlightModel/Control/CrewStationControlModel.cs` (`0 B/frame`, pure C#, shared by `Main` and `MultiplayerMain`) governing two explicit modes:

- **`CrewControlMode.WeaponControl` ("WEAPON LIVE"):** Actively operating the current gunner turret (`Input.MouseMode = Captured` for unbounded `360°` traverse; mouse slews gun, `LMB`/`Space`/HOTAS `Fire` fires weapon after LMB latch clears, `RMB` engages ADS `SIGHT`, `MMB` free-looks).
- **`CrewControlMode.StationSelect` ("CREW SELECT · SAFE"):** Free OS cursor (`Input.MouseMode = Visible`) dedicated to choosing crew stations and viewing status. **All gunner weapon triggers (`LMB`, `Space`, HOTAS `Fire`), turret mouse slewing, and `RMB` ADS are strictly inhibited** so the player can never fire accidentally while selecting positions.

Enforce three ironclad weapon-safety invariants:
1. **LMB release latch:** Any click on the crew schematic (station node, mode button, or panel background), any `StationSelect -> WeaponControl` grab click, and any resume from Pause/Menu arms `_suppressMouseFireUntilLmbReleased = true`, suppressing all mouse weapon fire across all `240 Hz` physics ticks and input handlers until the physical left mouse button is fully released.
2. **Unconditional over-silhouette suppression & full panel containment:** Whenever the schematic is visible with an uncaptured cursor (`Pilot` auto-flash or pinned, `Gunner` `StationSelect`, `Bombardier`, `Observer`), hovering over the schematic unconditionally suppresses mouse weapon fire, and `CrewStationSchematicOverlay._GuiInput` absorbs every mouse button click inside its panel rect (`AcceptEvent()`).
3. **Multiplayer `_UnhandledInput` parity:** Route `MultiplayerMain.Crew.cs` through `_UnhandledInput` (after `_GuiInput`, matching `Main.InputAndMenu.cs`), apply `CrewStationControlModel` to MP pilot/gunner firing, and route `OnInGameMenuContinued` through `SyncMpMouseModeForCrewStation()`.

### 2. Always-Visible Aircraft Silhouette in Non-Pilot Stations

- **Pilot (`CameraMode.Cockpit`):** Preserve minimal cockpit HUD hygiene — silhouette remains hidden by default, auto-flashes `3.5 s` on station switch (hover/click still 100% weapon-safe), and pins on demand via `~` (`CrewControlMode`) or `Ctrl+C` (`CrewStationSchematic`).
- **All non-pilot stations (`Gunner`, `Bombardier` compartment, `Observer`):** Keep `CrewStationSchematicOverlay` **always visible** while HUD is enabled (`H`) and unpaused:
  - In `Gunner` `WeaponControl`: displayed at calm `0.78` opacity with neutral border (`MouseFilter = Ignore` while captured) so own-crew status, ammo, and AI firing pulses stay continuously visible without distracting from target tracking.
  - In `Gunner` `StationSelect`, `Bombardier` compartment, and `Observer`: displayed at full interactive clarity (`1.0` opacity in `StationSelect` or on hover; `0.86` idle in `Bombardier`/`Observer`) with a highlighted safe-select border, `PointingHand` hover feedback, and instant click-to-select with zero weapon fire.
  - **Full-screen hooded bombsight eyepiece (`BombsightOverlay.IsFullScreenInteractive`):** Auto-hides unless explicitly pinned so Norden/Mk XIV/Lotfe dials and the bottom switch bar remain 100% unobstructed at `1280×720`.
- **Single-engine & tri-engine silhouettes:** Draw accurate nose/wing nacelle layouts for `1`-engine (`ju87d`, `po2`), `2`-engine, `3`-engine (`ju52-3m`), and `4`-engine multi-crew aircraft.

### 3. Unmistakable Dual-Coded Operating-Mode Indicators

Make operating-weapon vs. safe-selection state readable in under `0.2 s` across all four `AccessibilityModel` color-vision palettes (dual shape + hue + wording, zero 2D HUD crosshairs in hero 3D stations):

- **Top-left `GunnerSightOverlay` plaque:**
  - **`WeaponControl`:** Warm amber-gold left accent stripe (`FocusHighlight`), solid filled vector status dot, **`LIVE · TRACK`** or **`LIVE · SIGHT`** pill, and live controls hint naming the current mode-toggle key.
  - **`StationSelect`:** Cool cyan-blue left accent stripe (`Accent`), hollow vector status ring, **`SAFE · CURSOR`** pill, dedicated below-plaque banner **`WEAPONS SAFE — Click view or press ~ to operate`**, and safe-mode controls hint.
  - **`Observer`:** Calm neutral **`OBSERVER`** pill clearly distinguishing unarmed stations.
- **Bottom-right `CrewStationSchematicOverlay` mode bar:**
  - Compact clickable tactical status bar directly beneath the header showing solid dot **`WEAPON LIVE`** (`[~]`) in `WeaponControl`, highlighted clickable button with hollow ring **`SAFE · OPERATE WEAPON [~]`** in `StationSelect`, and **`SELECT POSITION (SAFE)`** in non-gunner stations.

### 4. Effortless Mode Switching & Browsing Ergonomics

- **New single-key action `FlightAction.CrewControlMode` / `HotasButton.CrewControlMode`** (1:1 HOTAS parity, zero modifier chord, zero conflicts): defaults to `Key.Quoteleft` (physical key left of `1`, displayed cleanly as `~`, directly adjacent to the `1–0` station row). Toggles `WeaponControl <-> StationSelect` in Gunner seats and pins/unpins the schematic in Pilot/eyepiece views.
- **Backward-compatible `Ctrl+C` (`CrewStationSchematic`):** Preserved with identical toggle semantics.
- **Zero-ceremony combat entry vs. effortless multi-seat browsing:**
  - Entering a gunner seat via keyboard (`F7`, `Shift+F7`, `Ctrl+F7`, `1–0` from Pilot/Live) enters **`WeaponControl`** immediately (zero extra click to fight).
  - Clicking a gunner seat on the silhouette enters/stays in **`StationSelect`** (cursor remains right on the silhouette, weapons stay SAFE) so players can browse multiple seats on 6–11 station bombers in consecutive clicks without fighting mouse capture.
  - Re-engaging **`WeaponControl`** from `StationSelect` takes one effortless action: **click anywhere in the 3D turret view outside the silhouette** (safely latched so that click never fires a round!), **click the mode button on the silhouette**, or **press `~` / `Ctrl+C`**.

## Alternatives Considered

| Decision | Rejected Alternative | Why Rejected |
| --- | --- | --- |
| Explicit `WeaponControl` (captured) vs. `StationSelect` (visible cursor) with always-visible silhouette | Keep OS cursor always visible (`MouseMode.Visible`) in Gunner seats and aim by cursor position | Fails `360°` continuous turret traverse when the pointer hits monitor/window edges, and Wayland disallows pointer warping in `Visible` mode. |
| Click-on-silhouette stays in `StationSelect`; click 3D view / button / `~` enters `WeaponControl` (with LMB latch) | Immediately re-capture mouse on every silhouette station click | Forces repeated mode toggles whenever checking 2–3 turrets in sequence on heavy bombers (`B-17G`, `B-24J`, `He 111`). |
| Dedicated single-key `FlightAction.CrewControlMode` (`~` / `Key.Quoteleft`) + `Ctrl+C` alias | Keep `Ctrl+C` chord only, or bind `Alt` hold | Two-key `Ctrl+C` adds friction under combat stress; `Alt` mnemonics are forbidden by ADR-0046 / Spec 0061 and clash with Linux window managers. |
| Inhibit `LMB`, `Space`, and HOTAS `Fire` in Gunner `StationSelect` mode | Suppress only `LMB` over the schematic rect | Leaves an ambiguous half-safe state where guns can still fire blind while aiming is frozen and the HUD claims `WEAPONS SAFE`. |
| Auto-hide silhouette only inside full-screen hooded bombsight eyepiece (still summonable via `~` / `Ctrl+C`) | Keep silhouette forced over full-screen Norden / Mk XIV / Lotfe eyepiece at `1280×720` | Crowds the right-side bombsight dials and bottom `EXIT` / `DROP` control bar on `1280×720` displays. |

## Consequences

- **Zero accidental gunfire on station selection:** Clicking any crew node, panel background, mode button, or click-to-operate transition in Single-Player or Multiplayer can never fire pilot or turret weapons.
- **Immediate visual clarity & continuous non-pilot awareness:** Every non-pilot station keeps the aircraft silhouette visible at bottom-right while both overlays clearly distinguish `WEAPON LIVE` from `CREW SELECT · SAFE` across all four accessibility palettes and all 29 locales.
- **Deterministic testability & SP/MP parity:** Putting all transition and weapon-gating rules in engine-free `CrewStationControlModel` enables exhaustive xUnit coverage (`0 B/frame`), headless `--crew-station-test` assertions, and identical Single-Player / Multiplayer behavior.
