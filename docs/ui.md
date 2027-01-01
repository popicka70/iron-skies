# UI screens and Back navigation

The main menu is the graph root, clearly split into **Single Player** and **Online** sections,
with an always-available top-right **Language** selector bar separate from Settings (shared
across every Launcher screen and the In-Game Menu). Every child screen has a visible **Back**
button and Escape performs the same action. In-session *Host & Play* has been removed; online
play connects to dedicated servers through the **Online** dialog.

| Screen / dialog | Opened from | Back target | Back control / Escape behavior |
| --- | --- | --- | --- |
| Main menu | Application start or returning from a game | None (graph root) | Escape does not quit; **Quit** is the explicit exit action. |
| Language bar | Always visible top-right on Launcher and In-Game Menu | — | Instant UI language switch across all 29 European locales without opening Settings. |
| Single-player setup | Main menu; single-player in-game menu | Main menu | **Back** or Escape. Hosts the **Era** (`WW1` / `WW2`) and **Theatre** selectors, concise **Aircraft** and **Weather** summary cards (`Setup aircraft...` / `Setup weather...`), scenario/forces/altitude, and the two-level Countries/Locations picker. When the search field is non-empty, Escape clears the search first; the next Escape returns to the main menu. |
| Single-player weather setup | Single-player setup (`Setup weather...`) | Single-player setup | **Done** or Escape returns to single-player setup and restores focus to `Setup weather...`. Houses month, weather/situation selector, semi-dynamic / reroll / changing toggles, time of day, local conditions readout, interactive Continental Weather Map (`Radar`, `Clouds`, `Wind`, `Temp / 0°C` + `Now / +2h / +4h`), and vertical `WeatherLayerDiagram`. |
| Single-player aircraft setup | Single-player setup (`Setup aircraft...`) | Single-player setup | **Done** or Escape returns to single-player setup and restores focus to `Setup aircraft...` (when the aircraft filter box is non-empty, Escape clears the filter first). Houses a synced **Era** selector, searchable era-filtered aircraft roster, interactive live 3D aircraft preview (drag orbit, scroll zoom, `3/4 Front` / `Side` / `Top` / `Rear` / `Spin`, live modular livery & external stores), specifications, fixed & defensive armament, loadout picker with store breakdown, and full modular livery controls (historical filter, national markings, camouflage, immatriculation, custom code/colour, Reset default). |
| Mission selection | Main menu or single-player setup | The opener: main menu or single-player setup | **Back** or Escape. |
| Online dialog | Main menu; multiplayer Leave Server or auth failure (`LaunchConfig.OpenOnlineSetup`) | Main menu | **Back** or Escape cancels active server scans/probes or in-progress OIDC login waits and returns to the main menu. Houses the **Online Account** section (Sign in with Google / Sign out, signed-in account badge, editable persisted Callsign, collapsible Custom OIDC Provider settings, and Device-Code / Manual Redirect-Code fallback), aircraft/loadout pickers, LAN/Internet server browser, direct connect (persisting last server address/port), password, and Join Server. |
| Settings | Main menu, single-player setup, or Online dialog | The opener: main menu, single-player setup, or Online dialog | **Back** or Escape. Radio/ATC language stays in Settings; UI Language lives in the top-right Language bar. |
| Key bindings | Settings | Settings | **Back** or Escape. While waiting for a key, Escape cancels only the capture; the next Escape returns. |
| Joystick / HOTAS | Settings | Settings | **Back** or Escape. While binding/calibrating, Escape cancels the active operation first. |
| Aircraft gallery | Main menu | Main menu | **Back to Menu** or Escape. |
| Single-player pause menu | Current flight via Escape or gamepad Start | Flight | **Continue**, Escape or gamepad Start resumes and recaptures the mouse. |
| Single-player pause confirmation | Restart, Main menu or Exit action | Pause menu | **No** or Escape cancels; **Yes** performs the action. |
| Multiplayer in-game menu | Current multiplayer flight via Escape or gamepad Start | Flight | **Continue**, Escape or gamepad Start. The flight/network continue and the last controls stay held. Theatre Operations sessions add **Finish Sortie** (awards full RTB airframe refund when stopped on a friendly airfield). Authenticated `Owner` and `Admin` players also see **Server Admin**. |
| Online Ready Room & Briefing Map | Joining a Theatre Operations (`--operation` / `--operation-playlist`) server, or returning from sortie debrief | Leave server (to Online dialog) | Full-screen in-server briefing below the top-right Language bar without spawning mid-air. Features coalition selector & ticket bars, interactive AO Briefing Map (sectors, supply corridors, `[F]/[T]/[S]` airfields, targets), and five right-hand tabs (**Sortie** [airfield, Parking Apron / Runway / Air Gate spawnpoint, stock-filtered aircraft & loadout, internal fuel `30–100%`, gun convergence `150–600 m`], **Weather** [per-airfield METAR + `Now / +2h / +4h` forecast map], **Objectives**, **Roster**, and **Logbook** [OIDC Career vs Session-Only badge, `All Operations` / `Current Operation` filter, editable `[TAG]` squadron tag for OIDC accounts, 10 career stat cards, Per-Aircraft Breakdown, and Theatre Leaderboard — zero email or raw `sub` display]) with **Fly Sortie**, Owner/Admin-only **Server Admin**, and **Leave server**. |
| Online Sortie Debrief | **Finish Sortie**, crash, bailout, or mission end in a Theatre Operations session | Online Ready Room | Displays sortie outcome (`Rtb`, `Aborted`, `Killed`, `BailedOut`, `MissionEnd`), score, and scarce-airframe RTB refund status without disconnecting ENet; returns cleanly to the Ready Room. |
| In-game Server Admin panel | Ready Room (**Server Admin**) or multiplayer in-game menu (**Server Admin**), visible only to authenticated `Owner` or `Admin` | Ready Room or multiplayer in-game menu | **Back** or Escape returns directly to the Ready Room when opened from there, or to the multiplayer menu in flight without pausing flight. Displays live roster of Ready Room and in-flight peers (`Callsign`, `Role`, canonical ID — never raw player emails) with Kick, Ban, and Owner-only Promote/Demote Admin controls, Owner-only **Server Admins** section (add/remove offline admins by verified email or `iss|sub`, plus read-only `[Config]` entries), Whitelist toggle, Allowlist add/remove, Ban list unban, and **Operation Rotation** (**Next Operation** and **Switch Operation** selector across the active playlist for zero-SSH live theatre switching). |
| Multiplayer confirmation | Leave server, Main menu or Exit action | Multiplayer in-game menu | **No** or Escape cancels; **Yes** disconnects/returns/exits (Leave server returns to Online dialog; Main menu returns to Main menu). |
| Authentication failure message | Online join (password or OIDC failure after silent-refresh retry) | Online dialog | Timed return to the Online dialog (`LaunchConfig.OpenOnlineSetup`) with localized password or OIDC sign-in status. |
| Startup splash | Application start | — | Godot boot splash: `game/assets/ui/splash.png` (generated by `tools/textures/gen_splash.py`), Cover stretch. |
| Loading screen | Every scene change: single-player start, missions, duel, gallery, online join, restart, return to menu | — | Not interactive. Shows the destination, the current build stage and a tip; fades out once the new scene has drawn behind it. |

## Navigation rules

- **Back never quits.** Exit and Quit are separate, explicitly labelled actions.
- Confirmation dialogs always have a non-destructive No path.
- Scene transitions unpause the single-player tree before changing scenes.
- **No dialog stays on screen during a load.** Every user-facing scene change goes through
  `LoadingScreen.Go` (autoload, `game/scripts/LoadingScreen.cs`): the cover is drawn first,
  then the scene changes. The next scene builds on the main thread, so the builders report
  stages with `LoadingScreen.Step`, which redraws the cover and answers the window system
  (the desktop never flags the game as not responding; the longest gap measured was about
  3.4 s with 37 regions). Headless runs change scene directly.
- **Screenshots:** Print Screen, or F12 because many desktops take Print Screen for themselves,
  saves the current frame as a PNG in `~/Pictures/Iron Skies/` (else `user://screenshots/`), in
  every scene and with the game paused. A short confirmation names the file and is never in the
  picture (autoload `game/scripts/ScreenshotKey.cs`).
- The launcher stores actual history, so Settings opened from Single Player or Online
  returns there instead of always returning to the main menu.
- Key bindings can persist modifier chords. All default trim chords use the same
  comma/period pair: elevator with no modifier, aileron with Shift, rudder with Ctrl;
  Z resets all three. The binding screen shows the complete chord (including live
  modifier preview on Windows and Linux) and uses two-step confirmation to reassign
  a conflicting key or button (auto-yielding uncustomized `Look*` numpad defaults).
- The HOTAS screen enumerates separate pitch/roll/yaw trim axes, directional trim
  buttons and Reset all trim; bindings remain per enum name and are saved to isolated
  `hotas_axis_*` / `hotas_button_*` sections. Both the **Keyboard** and **Joystick
  button** columns in Key Bindings accept digital joystick buttons as well as
  spring-centered rocker/paddle axis halves (`Axis N−` / `Axis N+`).

## Controls and what cannot be mapped

Every `FlightAction` in **Settings → Key bindings** supports a keyboard chord and a
joystick/HOTAS button (or spring-centered axis half) side by side, and every
continuous flight axis is bindable under **Settings → Joystick / HOTAS**. The
following inputs are reserved, fixed, or constrained by OS/hardware layers and
**cannot** be assigned as custom flight bindings:

- **`Esc` (`Escape`):** Always cancels an active capture in Settings and opens/closes
  the pause/in-game menu or navigates **Back**.
- **`Print Screen` and `F12`:** Reserved globally by `ScreenshotKey` to save PNG
  screenshots in every scene; rejected during key capture.
- **Standalone modifier and lock keys (`Shift`, `Ctrl`, `Alt`, `Meta`/`Win`,
  `Caps Lock`, `Num Lock`, `Scroll Lock`):** Cannot be bound on their own; modifiers
  must be held together with a main key (for example `Ctrl+.` or `Shift+Space`).
  *(Unmodified `Delete` and `Backspace` can be bound on the keyboard; use the
  **Clear binding** button in capture mode or the row **Clear** button to unbind,
  and `Delete`/`Backspace` remains a shortcut to clear joystick-only slots.)*
- **OS-intercepted shortcuts and dead keys:** System chords (`Win`/`Super` shortcuts,
  `Alt+Tab`, `Alt+F4`, `Ctrl+Alt+Del`, desktop screenshot grabs) are consumed by the
  OS before reaching the simulator. Bindings record layout-independent physical key
  positions (`PhysicalKeycode`), so non-US layouts (e.g. Czech QWERTZ, German,
  French) display US key labels (`Z`/`Y`, `Comma`/`Period`) and cannot bind standalone
  dead-key or `AltGr` Unicode glyphs (`AltGr` reports `Ctrl+Alt` on Windows).
- **Fixed camera, HUD, map, seat, and crew-jump hotkeys:** `F1`–`F5` (direct camera
  views), `H` (HUD toggle), `F9` (engine HUD), `F10` (telemetry graphs), `F11` (debug
  HUD text), `M` (Compact military navigation kneeboard), `Shift+M` (Large interactive
  military topographic map with `LMB` pan, wheel zoom, layer filters, ruler, `?` Pictogram
  Legend, and `Radio & Ops` log; `Esc` closes it before opening the pause menu, and
  `=`/`-`/`Kp+`/`Kp-` zoom either map), `PageUp`/`PageDown` (cockpit seat height), `Home`
  (alternate cockpit view recenter alongside rebindable `LookCenter` / `Kp5`), and `1`–`0`
  (direct multi-crew station jump while occupying a crew station) are fixed hotkeys not
  listed in Key Bindings.
- **Mouse buttons and mouse axes:** Left mouse click (`LMB`) controls clickable in-flight
  UI everywhere (maps, legend, bombsight, crew schematic) and **never fires weapons outside
  an active defensive Gunner station (`WeaponControl`)** — forward pilot weapons fire via
  keyboard (`Space`, `Ctrl+1`/`Ctrl+2`, `Shift+Space`, `T`) or HOTAS bindings. Right mouse
  drag (`RMB`) controls camera look/orbit (or Gunner ADS sight zoom), `MMB` controls gunner
  free-look, and the scroll wheel zooms maps/bombsights or cycles turret mounts. Mouse
  buttons/axes cannot be mapped in Key Bindings or Joystick / HOTAS.
- **Parked/unipolar levers as digital buttons:** Continuous levers that rest at an
  endpoint (throttles, rotary sliders) are intentionally ignored by digital button
  capture so they never misfire — bind them under **Continuous Axes** instead.
  Spring-centered axes (such as a HOTAS throttle rocker paddle) bind half-by-half
  (`Axis N−` / `Axis N+`).
- **HOTAS hardware mode switches & raw SDL button overlap:**
  - On sticks with a physical axis-mode switch such as the **Thrustmaster T-Flight
    HOTAS X**, **4-axis mode (red LED)** merges the throttle rocker with stick twist
    in hardware so it cannot be bound separately; switch to **5-axis mode (green LED)**
    before launching so the rocker appears as an independent 5th axis.
  - Unmapped HOTAS devices (`Input.IsJoyKnown == false`, i.e. not in SDL's console
    gamepad database) report raw buttons `0..N` directly. On 12-button sticks with a
    POV HAT (such as the T-Flight HOTAS X), raw **Button 12** (`jbutton 11`) shares
    index `11` with **`HAT Up`** (`JoyButton.DpadUp`) inside Godot's SDL joypad layer
    and therefore cannot be mapped independently from `HAT Up`. (Gamepad `Start`/`Back`
    menu navigation is gated on `Input.IsJoyKnown` so raw HOTAS buttons 5 and 7 never
    close menus or pause flights.)
- **Per-aircraft historical trim fits:** Even when mapped, in-flight aileron or rudder
  trim has no effect on aircraft whose real-world counterparts only had fixed or
  ground-adjustable trim tabs (for example Bf 109, Fw 190, Ju 52 — see
  [`docs/trim.md`](trim.md)).

## Single-player dialog and start locations

- **Era selection & nested setup dialogs (spec 0184):** the single-player dialog begins with
  a persisted **Era** selector (`World War I (1914–1918)` / `World War II (1939–1945)`) paired
  with **Theatre**, followed by side-by-side **Aircraft** and **Weather** summary cards:
  - **Aircraft Setup (`Setup aircraft...`):** opens a dedicated nested dialog with a synced Era
    picker, searchable era-filtered aircraft roster (remembering the last aircraft per era),
    an isolated interactive 3D preview viewport (`AircraftPreviewViewport`, paused whenever
    hidden and skipped in `--headless`), specifications, fixed & defensive armament summary,
    loadout picker with live external store rendering, and modular camouflage/markings/immatriculation
    controls. Single Player, Online, and Settings all share the same flyable aircraft catalog
    discovered from `game/assets/aircraft/*/aircraft.json` (`AircraftCatalog` / `AircraftRegistry`)
    and persist through `GameSettings`.
  - **Weather Setup (`Setup weather...`):** opens a dedicated nested dialog with the active
    forecast location banner, month/weather/situation controls, semi-dynamic/reroll/changing
    toggles, time of day, local conditions outlook, interactive Continental Weather Map, and
    `WeatherLayerDiagram`, keeping the main Single Player panel uncluttered for start selection.
- **Two-level start picker:**
  - **Level 1 — Country:** present-day country names are used for findability (matching
    the region list rather than 1944 borders), with per-country start counts.
  - **Level 2 — Locations:** starts inside the chosen country are grouped in order:
    **Airfield**, **Cities**, **Landmarks**, **Mountains**.
  - **Cross-country search:** typing in the search box filters across all countries by
    name, country, kind, id, or `globe`. Pressing Escape clears an active search before
    a second Escape returns to the main menu.
  - Entries whose required terrain layer, geodetic catalog, or structure region is not
    installed appear disabled with an explicit reason.
  - Beyond-square locations (`globe_only: true`, outside the flat ±2,000 km Europe square)
    carry a `[Globe]` indicator and enable round-Earth (`--globe`) mode automatically.
- **Data files and regeneration:**
  - Hand-authored airfield, city, and mountain starts live in
    `game/assets/starts/start_locations.json` (WGS84 `lat`/`lon`, `altitude_m` in AGL
    metres, true `heading_deg`, required `layer_id`/`region_id`, and `globe_only`).
  - Landmark starts live in the generated companion file
    `game/assets/starts/start_locations_landmarks.json` (2.5 km southern airborne approach
    at 450 m AGL heading 0° true North towards each landmark).
  - Regenerate after adding or editing any `theatres/*/landmarks.toml` with:
    `python3 tools/generate_landmark_starts.py` (or `--check` to verify freshness).
    Both C# (`StartLocationCatalogTests`) and Python (`test_generate_landmark_starts.py`)
    tests fail if any landmark in `theatres/*/landmarks.toml` is missing.

## Visual review

The 1280×720 captures under `docs/media/ui/` use isolated user-data directories.
Review copies were downscaled before inspection; the committed PNGs retain the
1280×720 dimensions.

| Capture | Review |
| --- | --- |
| `main-menu.png` | Clean split between Single Player (`Single Player`, `Missions`, `Duel`) and Online (`Online`), plus Aircraft Gallery, Settings, explicit Quit, and always-visible top-right Language selector bar. |
| `online.png` | Dedicated Online dialog centered below the top-right Language bar: Online Account (Sign in with Google / Sign out, Callsign, collapsible Provider Settings, Manual/Code fallback), Aircraft/Loadout pickers, LAN & Internet/official managed server browser, Direct Connect (managed-server selector dropdown, address/host:port, port, password), Back, Settings, and Join Server with zero vertical clipping. |
| `single-player.png` | Decluttered Single Player setup at 1280×720 below the top-right Language bar: Era (`World War II (1939–1945)`) and Theatre selectors, symmetrical Aircraft (`Setup aircraft...`) and Weather (`Setup weather...`) summary cards, Scenario/Preset, Bandits/Allies/Starting Altitude, search/date, spacious Countries & Locations lists, detail strip, and Back/Settings/Missions/Map Editor/Fly. |
| `single-player-weather.png` | Nested Weather Setup dialog at 1280×720: Forecast location banner, Month, Weather/Situation selector, Semi-dynamic / Other weather / Weather changes toggles, Time of day, Conditions inset card, Continental Weather Map (`Radar/Rain`, `Clouds`, `Wind`, `Temp / 0°C`, `Now/+2h/+4h`), vertical `WeatherLayerDiagram`, and Done button. |
| `single-player-aircraft.png` | Nested Aircraft Setup dialog at 1280×720: synced Era selector, searchable era-filtered aircraft roster (`AIRCRAFT (49)`), sunlit interactive 3D preview (`Bf 109 G-6` with live `Yellow 7` livery and attached underwing `2× WGr 21` rocket tubes, view presets & `Spin`), Specifications card, Armament & Loadout breakdown, and full modular Livery card (historical filter, national markings, camouflage, immatriculation, Reset default) with Done button. |
| `single-mission-countries.png` | Two-pane single-player dialog at 1280×720: Aircraft/Loadout pickers, search bar, scrollable Countries list (`France (131)` selected), grouped Airfield/Cities list (showing disabled `Bordeaux` with missing-region reason), detail strip, Back, Settings and Fly. |
| `single-mission-locations.png` | Country detail view (`Ukraine (22 starts)`): grouped Cities and Landmarks with `[Globe]` indicators on beyond-square starts, sky-blue detail strip noting automatic `--globe` mode, and `Fly from Kharkiv (Globe)` action. |
| `single-mission-search.png` | Cross-country search for `cathedral` (53 matches across Belgium, Czechia, Finland, France, etc.), `Clear` button, dimmed unavailable entries with reasons, and visible Back/Fly controls. |
| `missions.png` | Historical campaign list, quick sorties, briefing preview, custom builder buttons and Back remain visible below the top-right Language bar. |
| `settings.png` | Centered Settings panel with 3-column checkbox rows, Radio/ATC language, and Back; UI Language lives cleanly in the top-right Language bar. |
| `key-bindings.png` | Scrollable bindings include `Shift+,/.` aileron trim, `Ctrl+,/.` rudder trim and `Z` all-trim reset; Reset defaults and Back remain visible. |
| `hotas.png` | Pitch/roll/yaw trim axes appear in the enum-driven continuous-axis list; device refresh, Reset HOTAS and Back remain visible. |
| `hotas-trim-buttons.png` | Scrolled HOTAS proof shows directional elevator/aileron/rudder trim buttons plus Reset all trim and a visible Back control. |
| `gallery.png` | Aircraft controls, view snapshots, zoom strip and Back to Menu remain legible over the gallery scene. |
| `pause-menu.png` | Centred pause panel clearly lists Continue, Restart mission, Change mission / aircraft, Map Editor, Settings, Main menu and Exit game over a dimmed frozen cockpit, with the always-available top-right Language bar. |
| `pause-confirmation.png` | The restart confirmation has a clear Yes/No choice over the dimmed pause screen. |
| `multiplayer-menu.png` | Live terrain remains visible behind the non-pausing in-game menu; the subtitle states that the server and flight continue. |
| `multiplayer-confirmation.png` | Leave-server confirmation has a visible Yes/No return path over the live multiplayer view. |
| `ready-room.png` | Online Ready Room & Briefing Map at 1280×720 with symmetric margins below the top-right Language bar: Normandy Breakout header/clock, Allies/Axis coalition switcher and ticket bars, Channel/Normandy Theatre Briefing Map (AO box, sectors, `[F]/[T]/[S]` airfields, targets), and Sortie/Weather/Objectives/Roster/Logbook tabs showing airfield, Parking Apron / Runway / Air Gate spawnpoints, stock-filtered aircraft/loadout, fuel slider (`80%`), gun convergence (`250 m`), Fly Sortie, and Leave server with zero clipping. |
| [`ready-room-logbook.png`](media/ui/ready-room-logbook.png) | Online Ready Room **Logbook** tab at 1280×720 (`--ready-room-shot ... --ready-room-tab logbook`): Normandy Breakout Dynamic Campaign header & supply status, Theatre Briefing Map with supply corridors, five right-hand tabs (`Sortie`, `Weather`, `Objectives`, `Roster`, `Logbook`), `[RAF303] Sqn Ldr. Caldwell` `OIDC Career` badge, `All Operations` / `Current Operation` / `Refresh` controls, editable `Squadron Tag` input & `Save Tag`, 10 career stat cards, Per-Aircraft Breakdown table, and 5-pilot Theatre Leaderboard (`[RAF303]`, `[JG52]`, `[56FG]`, `[RAF617]`, `[SG2]`) with zero clipping and zero email/raw-`sub` exposure. |
| `loading-screen.png` | Splash art with the stencil title; the lower band names the destination (`Normandy — Carpiquet`), the build stage and a tip. Captured with `--loading-shot`. |
