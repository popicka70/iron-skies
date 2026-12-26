---
updated: 2026-12-26
covers:
  - "*"
related_adrs:
  - "0009"
  - "0015"
  - "0017"
  - "0018"
  - "0021"
  - "0022"
  - "0024"
  - "0026"
  - "0029"
  - "0038"
  - "0040"
  - "0041"
  - "0062"
  - "0063"
related_specs:
  - "0016"
  - "0024"
  - "0026"
  - "0028"
  - "0034"
  - "0035"
  - "0037"
  - "0038"
  - "0039"
  - "0041"
  - "0048"
  - "0049"
  - "0050"
  - "0051"
  - "0052"
  - "0053"
  - "0054"
  - "0057"
  - "0058"
  - "0059"
  - "0060"
  - "0071"
  - "0116"
  - "0117"
  - "0123"
  - "0125"
  - "0126"
---

# Owner Preferences & Product Taste

Standing owner decisions collected from direct feedback. Update or replace bullets in place whenever guidance changes — never append a chronological log.

## Non-Negotiable Invariants

- **Pilot aids are optional and simple (spec 0069, owner 2026-12-22):** rudder assistance and the autopilot are hotkey toggles, off by default. The autopilot flies straight and level and nothing else; never grow it into navigation, throttle or landing help without being asked.
- **Clean UI / HUD minimalism:** When the HUD is enabled (`H`), do **not** show legacy top-left debug text by default (keep debug text on `F11`); always include the top compass strip. Never show the yellow `+` crosshair in outside views (`Chase`, `Fly-By`, `Track`, `Top`) or inside hero 3D cockpits that have their own gunsight.
- **Historical authenticity over cartoons:** Drop exaggerated/cartoonish artwork (e.g., old inflated Tempest canopy renders) and ground aircraft/cockpit geometry, markings, and landmarks (e.g., true stepped/smooth pyramids in Egypt, Prague Castle, Slovakian landmarks) in real historical proportions and reference photos. Cockpit and exterior armoured windscreen framing must match real historical photographs and museum airframes per variant (never invent boxy headers or outward-flaring mullions — e.g. P-47D-25 bubble-top uses an arch-topped integral flat pane inside a continuous horseshoe bow, while P-47B razorback uses a curved wrap-around outer windscreen with a curved upper brow and an internal flat rectangular bulletproof glass slab).
- **Armoured windscreen periscope matters:** Thick angled fighter windscreen armour refracts the outside view upward by a few centimetres; never dismiss this effect — gunsights (`Revi 16 B`, `EZ 42`, `K-14A`) sit behind that sloped glass and depend on the eye-point + periscopic lift to see over the engine cowling.
- **Protect user configuration & open-code / protected-assets boundary:** Never mutate `~/.local/share/godot/app_userdata/Iron Skies/settings.cfg`, never commit `reference-photos/`, and never label new original art CC BY (ADR-0015).
- **No god classes (`<= 1,200` lines) & zero-alloc refactoring (spec 0039):** All C# (`src/`, `game/scripts/`, `tests/`) and Python tool/test files (excluding single-asset Blender scripts `tools/blender/**/build_*.py`) are capped at `1,200` lines via `tools/check_file_sizes.py` (`sizes` gate in `tools/run_gates.sh`) with a strict ratchet in `tools/file_size_baseline.json` so grandfathered files can never grow. Decompose large Godot roots/streamers via `partial class` splits, `struct`s, and `static` helpers — never introduce hot-path heap allocations, LINQ, closures, or Gen2 object-graph bloat.

## Owner Feedback & Lessons Learned

- **Full autonomy and a workflow that improves itself (owner, 2026-12-25):** do not ask for review of single decisions. Agents evaluate what works and what hinders, change the workflow and merge it ([`agent-workflow-loop.md`](agent-workflow-loop.md)). Say without being asked what is merged, rebuilt and still running: questions like "is it progressing?", "is it rebuilt?" and "why is it unmerged?" were the most common interruptions.
- **Model routing by strength (explicit owner preference):**
  - Use **Claude** for 3D cockpit geometry, spatial alignment (`cockpits`, `gunsights`, `refraction`), complex landmarks (e.g. Slovakian landmarks), and high-reasoning physics audits (landing physics / ADR-0018).
  - Use capable agents over small local models when visual quality matters; only inspect downscaled screenshots (`<= 1200 px`).
- **Photorealism bar (owner, 2026-12-23):** the game still looks far from photorealistic after ADR-0025; do not call visual work photorealistic because a milestone shipped. For large visual changes, propose the direction as an ADR before building ([ADR-0040](../adr/0040-photoreal-rendering-architecture.md), accepted).
- **Camera defaults & controls feel:**
  - Both single-player and online missions start in **Cockpit** (`F1`). Single-player keeps `C` toggling `Cockpit <-> Chase` (`Top` stays on `F5`; CLI captures opt into Chase via `--camera chase` or `--chase-*`), while **online missions disallow all outside views** (`MultiplayerMain` remains locked to `Cockpit` — owner 2026-12-22).
  - **Fly-By (`F3`)** must behave as a true fly-by pass when automatic and stay cleanly where placed when positioned with the mouse — never drift overhead or snap away.
  - **Cockpit camera shake** defaults to **OFF**, and when disabled the camera stays rigidly locked to the airframe with zero relative canopy-bar lag or wobble (do not run view-stabilizer angular lag against cockpit frames when shake is off).
  - **Anti-aliasing (spec 0037):** `High` defaults to MSAA 4×; players choose the technique in Settings (`Automatic`, `Off`, `FXAA`, `SMAA`, `MSAA 2×/4×`, experimental `TAA`/`FSR 2`). Decide AA and other image-quality changes from measured side-by-side evidence, not from engine feature lists.
- **Cockpit frame pacing & display defaults (spec 0038, owner decisions 2026-12-14):** Spitfire rear-view mirror renders only when visible and keeps near buildings only (no distant blocks); `Ultra` 4K keeps SSAO/SSIL on (`--uhd-ultra-budget` remains off by default); `display/frame_rate_cap` defaults to `auto` (`FrameClockGovernor` caps windowed play to the highest held refresh divisor and parks uncapped in fullscreen VRR); Linux/Windows launch wrappers (`tools/launch.sh`, `tools/launch.cmd`, shipped `iron-skies.sh`/`iron-skies.cmd`/`iron-skies-server.sh`, and `Dockerfile`) export `DOTNET_GCgen0size=0x400000` by default to eliminate `>10 ms` Gen1 pauses.
  - **Daylight tracer visibility & instant Ultra switching:** Gunfire tracers must read clearly in bright sunlight via view-space screen-space minimum pixel expansion + HDR core contrast + subtle smoke ribbons (`tracer_streak.gdshader`, `spitfire_tracer.gdshader`), and switching graphics presets to **Ultra** must remain responsive without synchronous multi-second SDFGI stalls.
  - **Realistic distant aircraft spotting (ADR-0024 / spec 0041):** Avoid arcade HUD flags or floating markers; improve air-to-air and look-down ground-contrast spotting via resolution/FOV-independent 3D oriented silhouettes, analytical canopy/airframe sun glint, and extended low-AGL ground shadows (`graphics/aircraft_visibility`, default `Realistic`, options `Off` / `Realistic` / `Enhanced`).
  - **Cockpit head movement** supports ±145° horizontal neck rotation, HAT/key panning, and filtered 6-DOF OpenTrack UDP without injecting artificial in-game head wobble on top.
  - **Cockpit FOV** defaults to 3 hotkey presets (`[` / `\` / `]`) with optional joystick-axis mode in settings.
  - **Key Bindings & HOTAS parity:** Every `FlightAction` in the Key Bindings screen supports both a keyboard shortcut and a joystick/HOTAS button binding side-by-side (`HotasInput.TryGetHotasButton` 1-to-1 parity across SP/MP, including `Pitch`/`Roll`/`Rudder`, `Feather`, and cockpit FOV presets), preserving keyboard defaults as a backup when a joystick button is bound; each row's Clear button clears both keyboard and joystick bindings for that action, while capture mode supports clearing just the selected slot via the Clear binding button or `Delete`/`Backspace`.
- **Flight & landing believability:**
  - Aircraft start cleanly trimmed for the active regime (cruise or landing approach) instead of rolling hard into torque immediately at spawn. On **airfield/ground starts**, throttle initializes to **0%** and holds idle via `GroundThrottleLatch` until a connected HOTAS throttle axis actually moves from its initial sampled position (preventing SDL's unmoved `0.0` -> `0.50` unipolar default or a parked mid-travel lever from rolling immediately — owner 2026-12-22).
  - No inconsequential ground bouncing: realistic touchdown energy absorption, prop strike vs gear overload vs fatal crash consequences, while remaining flyable/landable by human players.
- **AI pilots (spec 0036):** AI must fly the same flight, damage and G-physiology model as the player, never by its own rules, and should feel human: varied, imperfect, sometimes cunning. Human-like `PilotPerception` (`--ai-senses`) is enabled **by default** for AI bandits (owner, 2026-12-15; `--no-ai-senses` opts out for A/B). Learned pilots are small RL policies, not an LLM, and must be **taught autonomously** via RL, automated curricula, and self-play (`train_autonomous.py` / `train_league.py`) — never rely on human-recorded demonstrations as a teacher since human inputs are inconsistent (owner, 2026-12-17). Learned pilot training must also account for aerobatic feasibility based on AGL height, airspeed/stall margin, and engine power/TWR, train close-to-ground maneuvering over rolling terrain, and strictly avoid exceeding `VneIasMs` / `CriticalMachLimit` to prevent overspeed structural damage and compressibility loss of control (owner, 2026-12-17). Trained weights are MIT like code (owner, 2026-12-13; ADR-0027).
- **Weather & clouds (specs 0024, 0028, 0058, 0117):** Continental `europe-1944` uses rich, drop-in JSON weather maps inspired by Windy/ECMWF with **96 monthly ERA5 presets (8 per month)**, Natural Earth 110 m coastlines, MSLP isobars, WMO fronts, curved streamlines/barbs, and spiraling rotating cyclone comma clouds/dry slots. Any predefined preset also supports **semi-dynamic generation** (`preset:<id>:seed=N[:constant]`, persisted `Semi-dynamic` toggle, seed reroll, evolving vs constant toggle, and `Now/+2h/+4h` forecast map steps; owner 2026-12-25) while plain presets stay bit-identical. In 3D flight, clouds must be shimmer-free multi-genus translucent volumetric layers with bases/tops (no dark ink rims, no river/ground bleed-through over clouds) that cast synchronized ground shadows and yield clear views above tops. Surface wetness must respect permeability: impermeable asphalt roads, runways, and paved urban yards take a wet sheen and puddles readily, whereas open grass fields absorb rain, stay damp-matte rather than glassy/flooded, and only collect sparse puddles in isolated flat hollows during prolonged heavy rain (`terrain_common.gdshaderinc`). The owner wants many more cloud types, endless variety of light and weather that matters beyond rain on the canopy ([ADR-0041](../adr/0041-living-weather-and-cloud-light.md), accepted 2026-12-23): weather changes during a mission by default, icing is on by default, and AI never sees through clouds.
- **Promotional videos & cockpit showcase (spec 0054, owner 2026-12-17):** Promo clips (`~15–20 s`, longer `25–42 s` for high-altitude bombing) showcase cockpit views across **diverse aircraft**, altitudes, and weather conditions combining steady forward holds with natural looking around and low-altitude cockpit ground-object fixation flybys past landmarks, alongside 4-engine heavy bombers (`b17g`, `b24j`, `lancaster-b1`, `halifax-b3`) dropping historical intervalometer sticks (`1–2.5` bombs/s via `ReleaseMode.Train`, not instant salvos) from an **open bomb bay** (`--camera bombbay`) onto destructible urban areas with visible building demolition.
- **Performance benchmarks match real flight:** Performance tests and benchmarks must keep the camera aimed at the landscape (never drifting upward into the sky) and stay completely isolated from live HOTAS switches, OpenTrack UDP, and mouse input.
- **Continental 1940–1945 airfields & mission-date availability ([ADR-0022](../adr/0022-continental-multi-runway-airfields.md), [Spec 0035](../specs/0035-ww2-military-airfields-1940-1945.md)):** Implement all ~1,030 airfields across Tiers 1–3 (including neutral nations and historically authentic 1940–1945 sites later urbanized, clearing post-war OSM structures/trees inside active strips) with explicit `activeFrom`/`activeTo`/`periods[]` availability adjusted dynamically by mission date (`MissionDate`), multi-runway geometry, lazy `RunwayGradeProfile` caching, and `O(1)` spatial indexing.
- **Coastlines, cliffs, rural woodland & distant-city LOD continuity ([ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md), [Specs 0048](../specs/0048-southern-england-coastlines-sea-and-cliffs.md)–[0053](../specs/0053-europe-rollout-wave3-mediterranean-east-and-packaging.md)):** Coastlines must be smooth (no blocky harbour sea-mask stairs, sawtooth cliff teeth, or offshore foaming sea triangles), iconic coastal geology such as the White Cliffs of Dover must read clearly as stratified white chalk, farmland/countryside woodland must include unmapped copses/shaws via open satellite canopy fusion, and high-altitude city views (e.g. London) must eliminate the visible building-LOD circle via sun-neutral world-baked distant-LOD bitmaps rather than drawing more 3D buildings. Always pilot and owner-evaluate in **Southern England** first before rolling out across Europe in waves.
- **Realistic WW2 bomb explosion presentation ([Spec 0057](../specs/0057-realistic-bomb-explosions.md), [Spec 0059](../specs/0059-realistic-bomb-blast-acoustics.md), owner 2026-12-18 / 2026-12-20):** Ordnance detonations must follow real-world physics rather than uniform campfire puffs or hissing white noise — visually: actinic flash, Mach-stem shockwave dust scour & humidity-gated Wilson condensation cloud, ballistic debris/ejecta with trailing dust whips, buoyant toroidal-vortex smoke plumes, hydrodynamic white water columns on water, surface-aware craters, and delayed flammability-gated secondary fires; acoustically: a dominant Hopkinson–Cranz/Friedlander blast shockwave on arrival, brief distance-attenuated N-wave air snap, `-24 dB/oct` rolling atmospheric thunder (zero sustained broadband hiss), physical cockpit canopy low-pass filtering, and yield/warhead/medium differentiation (`44.1 kHz` `"Weapons"` bus, zero-alloc).
- **User-friendly automated distribution (owner 2026-12-20):** Public GitHub Releases must ship one-step automated installers for non-technical desktop players on both **Windows** (`IronSkies-Setup-win-x64.exe`, self-contained WinForms wizard) and **Linux** (`iron-skies-setup-linux.sh`, auto-detecting `zenity`/`kdialog` GUI or terminal wizard) with zero runtime prerequisites, no admin/sudo prompts, resumable SHA-256 downloads, choice of Full Europe vs quick Normandy Starter, native shortcuts/Add-Remove registration, and clean uninstall preserving player settings and replays by default (`tools/build_installers.sh`).
- **Pan-European WW2 multilingual UI & ATC/radio ([ADR-0029](../adr/0029-multilingual-localization-and-radio-comms.md), [Spec 0060](../specs/0060-multilingual-european-localization-and-atc-comms.md), owner 2026-12-20):** Support all 29 European WW2 languages (including `en`, `de`, `fr`, `pl`, `cs`, `sk`, `hu`, `it`, `ru`, `fi`, plus remaining theatre languages) with persisted `[general] language` and independent persisted `[general] radio_language` (`"auto"` follows UI) covering all game dialogs and future ATC/tactical radio communications, while keeping canonical English IDs/CLI flags stable.
- **Single Player vs Online dialog split & always-available Language switcher ([Spec 0123](../specs/0123-launcher-online-split-and-language-bar.md), owner 2026-12-26):** Keep the Main Menu cleanly split between **Single Player** and **Online** (dedicated Online dialog for server browser, direct connect, aircraft/loadout, and join). Remove in-session *Host & Play* (online runs on dedicated servers only). Keep UI **Language** selection always visible in a dedicated top-right bar across Launcher screens and the In-Game Menu, separate from Settings (Radio/ATC language stays in Settings).
- **Simple online auth via OIDC & no SSH in daily use (owner, 2026-12-26):** SSH is for operating the host; regular moderation belongs in the game. Local keypairs + invite links ([ADR-0061](../adr/0061-server-access-with-invites-and-player-keys.md)) were rejected as too complicated and superseded by standard **OIDC authentication** (Google default + custom OIDC issuer support, encrypted ECDH/AES-GCM token envelope, in-game Owner/Admin moderation; [ADR-0062](../adr/0062-oidc-online-authentication.md) shipped under [Spec 0125](../specs/0125-oidc-core-server-and-deploy.md) & [Spec 0126](../specs/0126-oidc-client-login-and-admin-ui.md); `open` and `password` modes stay for LAN/private servers). Online server gameplay content (Theatre Operations, Ready Room, planesets, airfields, spawnpoints, targets, weather, and living AI) is accepted in [ADR-0063](../adr/0063-online-server-gameplay-content.md) and specified across [Specs 0127](../specs/0127-online-theatre-operations-and-ready-room.md)–[0130](../specs/0130-online-playlist-and-oidc-logbook.md).
- **README images must always be `.jpg` (owner 2026-12-20):** Always use `.jpg` images in `README.md` (converting non-JPEG assets such as the top icon to `.jpg` variants under `docs/media/readme/`) because some external websites only support JPEG.
- **Frequent modular releases & mandatory LLM feedback persistence (owner 2026-12-20):** Follow [`.opencode/skills/release-publish/SKILL.md`](../../.opencode/skills/release-publish/SKILL.md) for frequent app releases (reuse `world-pck-*` whenever `game/assets/terrain/` is unchanged; existing installers auto-discover new `v*` releases and `world-packs.json` dynamically). At the end of every task, proactively reflect on owner requests, corrections, and recurring workflow questions and persist durable updates into `AGENTS.md`, `docs/wiki/*.md`, or `.opencode/skills/` so instructions improve automatically across sessions.
- **Forensic 3D model vetting & vertex-colour linearity (2026-12-21):** Inspect every user-supplied or downloaded 3D model before ingesting it: reject ripped game assets (World of Warships, War Thunder), SketchUp 3D Warehouse re-uploads (`"Not my model."`), and GPL/FlightGear sources even when mislabelled CC0/CC BY on Sketchfab, log exclusions in `art/reference-models/README.md`, and substitute a 100% original procedural ADR-0015 asset where needed (e.g. `destroyer-v-class.glb`). When rendering vertex-coloured GLB meshes in Godot (`MaritimeVesselRenderer.ModelLoader.cs`), convert sRGB vertex colours to linear (`SrgbToLinear()`) so hulls do not render washed out.
- **Maximize Google AI Ultra Colab GPU offload (owner, 2026-12-22):** Actively use the owner's Google AI Ultra Colab allocation (`colab` CLI + `tools/colab/` + [`colab-gpu-offload`](../../.opencode/skills/colab-gpu-offload/SKILL.md) skill) for OptiX 4K Cycles texture baking, permissively licensed generative 3D base meshes (vehicles/ships/AAA/landmarks/props — **never** blueprint-lofted hero aircraft exteriors or cockpits), seamless PBR/ortho upscaling, 29-language WW2 VHF radio voice packs, and background RL training. Keep Godot Vulkan rendering, C# builds/tests, `bmesh` geometry scripts, and continental DEM/OSM `.pck` baking local.
- **Single Player mission settings persistence, forces & starting altitude ([Spec 0116](../specs/0116-single-player-mission-settings.md), owner 2026-12-25):** Every Single Player setup control — aircraft, loadout, theatre, month, weather (preset or generated situation code, seed, changing toggle, and map layer), time of day, scenario, bandits (`0–12`), allies (`0–12`), starting altitude (`0–12,000 m AGL`, `0 m` = runway at airfields / location default at cities), mission date, and start location — persists immediately in `user://settings.cfg` (`[single_player]` + `[game]`) and restores verbatim across restarts and in-session returns. Keep direct CLI/gate launches isolated via `LaunchConfig` (never read `[single_player]` overrides in `Main` when bypassing the Launcher), and restore start location/date before `RefreshWeatherPresets()` so climate-specific weather situations are not dropped.
- **Realistic physical friendly fire & advanced airframe damage ([ADR-0038](../adr/0038-realistic-friendly-fire-and-advanced-damage.md), [Spec 0071](../specs/0071-advanced-damage-and-friendly-fire.md), owner 2026-12-22):** Physical friendly fire is always **ON** — bullets, turret rounds, flak, and bombs never discriminate friend or foe once fired, while AI pilots, gunners, and AAA still avoid aiming at or through friendlies. Terminal ballistics must separate calibers strongly (`7.62/7.7 mm << 12.7/13 mm << 15/20 mm << 30 mm`), coolant/oil leaks degrade engines gradually to seizure (throttling back slows wear), fuel leaks drain finite per-tank fuel and stop/starve fires when empty, persistent fires progressively fail onboard equipment, damaged airframes exhibit asymmetric handling/fracture seams/spar stubs/fuel-leak mist ribbons, and intact flight remains unchanged. Aircraft may disintegrate in the air, but every part must fall to the ground: nothing may hang or vanish in mid-air.

## Key Entry Points

- Global rules & gates: [`AGENTS.md`](../../AGENTS.md)
- Orchestration routing & worker pool: [`docs/agent-orchestration.md`](../agent-orchestration.md)
- Game settings persistence: `game/scripts/GameSettings.cs`

## Verification

- Confirm any user-facing UI/HUD, camera, or visual change respects defaults in `GameSettings.cs` and is verified with an isolated `XDG_DATA_HOME` capture rather than assumptions.
