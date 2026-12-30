---
updated: 2026-12-30
covers:
  - "game/scripts/CameraCinemaModel.cs"
  - "game/scripts/PromoCameraModel.cs"
  - "game/scripts/BombBayVisual.cs"
  - "game/scripts/BombingHudStrip.cs"
  - "game/scripts/BombardierCameraRig.cs"
  - "game/scripts/BombsightOverlay*.cs"
  - "game/scripts/CrewStationSchematicOverlay.cs"
  - "game/scripts/GunnerCameraRig.cs"
  - "game/scripts/GunnerSightOverlay.cs"
  - "game/scripts/HudMessagePolicy.cs"
  - "game/scripts/FlightInput.cs"
  - "game/scripts/CockpitCameraImpulseModel.cs"
  - "game/scripts/FleetCockpitLifeModel.cs"
  - "game/scripts/Main*.cs"
  - "game/scripts/MultiplayerMain*.cs"
  - "game/scripts/Input/OpenTrackUdpReceiver.cs"
  - "src/IronSkies.FlightModel/Combat/CrewManifest.cs"
  - "src/IronSkies.FlightModel/Control/CockpitLookModel.cs"
  - "src/IronSkies.FlightModel/Control/CockpitViewStabilizer.cs"
  - "src/IronSkies.FlightModel/Control/CrewStationControlModel.cs"
  - "src/IronSkies.FlightModel/Control/HeadTrackingModel.cs"
related_adrs:
  - "0001"
  - "0006"
  - "0007"
  - "0030"
  - "0042"
  - "0046"
  - "0064"
related_specs:
  - "0007"
  - "0018"
  - "0026"
  - "0054"
  - "0061"
  - "0088"
  - "0090"
  - "0095"
  - "0131"
  - "0132"
---

# Camera, Head Tracking & HUD Policy

Contracts for external cameras (`Chase`, `Fly-By`, `Target Track`, `Top`), cockpit view stabilization, OpenTrack 6-DOF UDP, and minimal HUD visibility.

## Non-Negotiable Invariants

- **Camera hotkeys, defaults & online lock:** Both single-player (`Main`) and multiplayer (`MultiplayerMain`) start in `Cockpit` by default (CLI captures opt into Chase with `--camera chase` or `--chase-*`). In single-player, `C` toggles strictly `Cockpit <-> Chase` and direct keys are `F1` Cockpit, `F2` Chase, `F3` Fly-By, `F4` Track (SP), `F5` Top. In online missions (`MultiplayerMain`), external views (`Chase`/`Fly-By`/`Track`/`Top`) remain strictly disallowed (`C`, `F2`, `F5` keep the camera inside `Cockpit`), while interior multi-crew stations (`Bombardier`, `Gunner`, `Observer`) run at full SP/MP parity (`MultiplayerMain.Crew.cs`, `TypeInputGunner = 41`).
- **Unified non-pilot crew stations, weapon/select separation & pilot-leave autopilot handoff (Specs 0095–0108, 0131; ADRs 0046, 0064):** `CrewManifest` unifies Pilot, Bombardier, Gunner, and Observer stations across all multi-crew aircraft (`ar234-b2` `single-seat-lean` and single-seat fighters stay pilot-only). `CrewStationControlModel` (shared 1:1 by SP and MP, `0 B/frame`, MP routed through `_UnhandledInput` so schematic `_GuiInput` runs first) enforces strict separation between `WeaponControl` (mouse captured, guns live) and `StationSelect` (visible cursor, all gunner firing/aiming/ADS inhibited) with an LMB release latch and full schematic panel click absorption so clicking any crew position or clicking the 3D view to grab the gun never fires a round. Controls: `~` (`FlightAction.CrewControlMode` / `HotasButton.CrewControlMode`, alias `Ctrl+C`) or the clickable schematic mode bar toggles `WeaponControl <-> StationSelect` (clicking the 3D view in `StationSelect` re-engages `WeaponControl` safely without firing); `F7` enters/cycles gunner stations, `Shift+F7`/`Ctrl+F7` step next/previous, `V` enters Bombardier, `1–0` direct-jump stations, `F1` returns instantly to Pilot, `RMB` blends `0.12 s` Tracking `<->` Nestle-to-Sight ADS, `MMB` / OpenTrack decouple local look in Tracking and clamp to `±2.5 cm` eye-box parallax in ADS, `Shift+R` reloads drum/pan feeds, and `Shift+G`/`Ctrl+G` cycle AI ROE/range band. `CrewStationSchematicOverlay` stays **always visible** in all non-pilot stations (calm `0.78` alpha in `WeaponControl`, full bright cyan highlight in `StationSelect`, auto-hidden only inside full-screen hooded bombsight eyepieces unless pinned; auto-flashes `3.5 s` or pins on demand in Pilot seat), while `GunnerSightOverlay` displays dual-coded `LIVE · TRACK`/`LIVE · SIGHT` (solid amber dot) vs. `SAFE · SELECT` (hollow cyan ring + `WEAPONS SAFE` banner) and `OBSERVER` badges. Leaving the pilot seat airborne (`RequiresLeavingPilotSeat == true`) engages pure Spec 0069 straight-and-level `AutopilotOrigin.AutoCrewHandoff` (persisted `GameSettings.AutoLevelOnCrewStation`, default `true`), locks out joystick noise breakout while away, and retains Option B smooth stick breakout (`>20%` delta) upon `F1` return.
- **2D crosshair retirement & pilot HUD suppression in hero stations:** `HudMessagePolicy.ShouldShowFallbackCrosshair` and `GunnerSightOverlay` retire all 2D yellow reticles/bore pips whenever a hero 3D cockpit or `<id>_stations.glb` station is active (using physical/collimated 3D sights exclusively); pilot `_enginePanel` (`ENGINES ×N`), pilot `_keyLegend`, and forward pilot `_fire` are strictly suppressed outside `CameraMode.Cockpit`, and `GunnerSightOverlay` dynamically measures/wraps top-left plaque hints across all 29 locales.
- **Zero-allocation view math:** `CameraCinemaModel`, `CockpitViewStabilizer`, `CockpitCameraImpulseModel`, and `HeadTrackingModel` run every frame with strictly zero heap allocations.
- **Cockpit camera shake default OFF:** When `GameSettings.CockpitCameraShakeEnabled == false`, `FleetCockpitLifeModel.StepPilotLife` returns `Zero`, `CockpitCameraImpulseModel.Step` returns `Zero`, and the camera is locked to the airframe (`stabilizeView = false`; no angular lag against the canopy bars). Spec 0088 shock-arrival cockpit jolt polled via `DetonationFxSystem.EvaluateAircraftShockBuffet` in `Main.ExplosionsAndDestruction.cs` and `MultiplayerMain.ExplosionsAndDestruction.cs` is likewise strictly gated on `GameSettings.CockpitCameraShakeEnabled` (`cockpit_camera_shake`, default `false`).
- **Cockpit tremble with shake OFF is float32, not a shake model (owner report 2026-12-23) — and MP single-transform parity (2026-12-30):** Render coordinates reach 8 km (16 km origin cell) plus the altitude, and the engine's `view * model` leaves 1–2 mm of noise at arm's length: 3–4 px at 4K. `CockpitRigidView.cs` gives every cockpit mesh its own origin and the shaders `cockpit_to_view`; `cockpit_rigid.gdshaderinc` replaces only the translation column (falling back to `engine_origin` whenever `min(to_now, to_before) > 0.01 m`). Rules: keep the pilot's `seat` offset relative to the aircraft and never add the aircraft position before `SetCockpitCamera`; both `Main.Camera.cs` and `MultiplayerMain.CameraAndHud.cs` must call it **from the exact same aircraft `Transform3D` assigned to `_aircraft`/`_playerVisual`** (in `--globe` MP, computing `_playerVisual` from ECEF extrapolation and the camera from UTM-grid extrapolation separated them fore/aft by `v * alpha * dt * (1 - 1/k)` — up to `47–89 mm` at Kursk/El Alamein — tripping the `10 mm` shader guard and pumping the cockpit like rapid FOV oscillation); a new cockpit shader must include the file and set `MODELVIEW_MATRIX[3]` first in `vertex()`. Plain GLB materials are mirrored automatically; an unsupported feature logs a warning. Publish per-frame shader globals as `vec4` rows: a `Projection`/`Transform3D` Variant allocates 112 bytes per call and fails the alloc gate. Measure with `--write-movie` at `--spawn-east 7000 --spawn-north 7000`, A/B with `--no-cockpit-rigid`. The exterior (engine cowl) keeps the engine transform and still moves up to ~1.5 px at the edge of a cell.

## Owner Feedback & Lessons Learned

- **Fly-By (`F3`) mouse placement bug (fixed 2026-12-12):** Adding `_flybyYawRad` / `_flybyPitchDeg` on top of the rapidly shrinking `AnchorEnu - LookTargetEnu` caused the camera to spin, snap overhead, and replant away. Auto `StepFlyby` now runs cleanly ahead-and-aside (`predictedVertDelta` clamped `±20 m`), and first RMB/HAT movement transitions seamlessly into `ComputeFlybyPositionedPose` which locks user azimuth/elevation/distance until `F3` or `Home` resets to the next pass.
- **`Trim*` vs `Look*` key collision (`Kp2/4/6/8`) & rebinding UX (Spec 0132, updated 2026-12-28):** Numpad trim bindings collided with `FlightAction.LookUp/Down/Left/Right`, pitching Chase/Fly-By straight up (`+75°/+85°`) whenever trimming nose-up. Guard look inputs with `!FlightInput.ConflictsWithFlightAction(...)`. In the Key/HOTAS overlays (`KeyRebindModel.cs`, `Launcher.ControlsOverlay.cs`), standalone modifier keys show live chord preview on both Linux and Windows (`ModifiersIncludingKey`) instead of finishing capture, unmodified `Delete`/`Backspace` can be bound on the keyboard (clearing via the **Clear binding** button, while `Delete`/`Backspace` still clears joystick-only slots), reserved screenshot keys (`Print`/`F12`) show `settings.keys.reserved`, conflicts use two-step overwrite confirmation (auto-yielding uncustomized `Look*` defaults), spring-centered HOTAS rocker axes bind as digital button halves from **both** Key Bindings columns and the HOTAS screen (`AxisDigitalTriggerModel` `0.40` delta / `0.55` deflection + `ResolveFallbackBaseline` + `AxisHalfCaptureLatch` edge trigger), bound joypad button releases are consumed, and gamepad `Start`/`Back` menu shortcuts are gated on `Input.IsJoyKnown` so unmapped HOTAS buttons never close menus or pause flights. See `docs/ui.md#controls-and-what-cannot-be-mapped` for all reserved/unmappable inputs.
- **Engine, ordnance & canopy pilot bindings (Spec 0132):** `Ctrl+E` toggles engine ignition start/stop (`AircraftSimulator.ToggleEngineIgnition` + `EngineAudio` startup/shutdown sequences), `Shift+Space` launches rockets exclusively (`StoreSystem.ReleaseRockets` with symmetric wing pairs, preserving bombs), `T` stays *"Release bomb / rocket"*, `Ctrl+1`/`Ctrl+2` fire machine guns (`< 15 mm`) vs. cannons (`>= 15 mm`) independently while `Space`/LMB fires `WeaponFireMask.All`, and `Ctrl+O` toggles sliding canopies (guarded above `70 m/s` IAS), all with 1:1 `HotasButton` and 29-locale parity.
- **Cockpit shake still visible with toggle OFF (fixed 2026-12-12):** Zeroing `StepPilotLife` and `CockpitCameraImpulseModel` alone still left the camera rigidly coupled 1:1 to `_sim.State.Orientation` during Dryden gusts, stall buffet, and runway roll. `CockpitViewStabilizer` removes those high-frequency tremors when shake is disabled while leaving raw attitude untouched when shake is enabled.
- **Cockpit head movement & OpenTrack:** Supports ±145° neck yaw (`CockpitLookModel`), HAT/key pan, and 48-byte IEEE-754 little-endian OpenTrack UDP bound to `0.0.0.0:4242` (`IPAddress.Any` so both local `127.0.0.1` and LAN senders such as OpenTrack on another PC or SmoothTrack work directly; already filtered by OpenTrack — never inject artificial in-game head shake when shake toggle is off).
- **Head tracking is sampled at render time (spec 0038 L7):** `OpenTrackUdpReceiver` keeps every packet in a lock-free ring and `HeadTrackingModel` interpolates the packet timeline one measured packet interval behind the newest packet (default; `--head-tracking-sampling latest` restores the newest-packet read). Reading only the newest packet repeated the previous pose on up to 62 % of frames with a 60 Hz tracker and left a 32 % step error at 250 Hz; interpolation brings both to about 10 % for half a packet interval of latency (+2 ms at the owner's 250 Hz). Use a monotonic clock for packet timing, never accumulated frame deltas.
- **Bottom-centre HUD is one stack (owner 2026-12-22):** caption strip, player-aid indicator and transient status message get their positions from `HudBottomStack`, each row from the one below it. Never place a bottom-centre label at a fixed pixel offset: it overlaps the captions, more so at larger HUD scales.
- **Bombing controls, HUD strip & clean sight views (Spec 0061, ADR-0030, Spec 0090):** Conflict-free defaults use `N`/`Shift+N`/`Ctrl+N` (bay, autopilot, auto-release), `V`/`Shift+V` (bombardier/bay station & stabilized sight view), `P` (dive brakes), `Shift+T`/`Ctrl+T`/`Shift+Y` (release mode, station group, fuze), `Shift+[/]` (train interval), `Shift+W/A/S/D` (sight rate/course), `F6`/`Shift+F6` (level autopilot, rudder assistance; spec 0069), and `F7`/`Shift+F7` (defensive gunner station / next turret; spec 0090), with exact `FlightAction`/`HotasButton` parity and zero clash with `M`/`H`/`F1–F5`/`F8–F12`. `BombsightOverlay` is fully clickable (dial steppers, toggle lamps, bottom switch bar, `BAY INTERLOCK` badge, plus aperture click-to-designate target, LMB-drag course/rate, RMB-drag optics pan, and wheel zoom) while suppressing pilot forward-gun LMB fire; `CameraMode.Gunner` captures mouse for direct turret aiming with LMB triggering, RMB zoom (`68° <-> 34°`), wheel/`1`–`9` station switching, and `GunnerSightOverlay` live bore projection while keeping other mounts under AI control. `BombingHudStrip.cs` auto-hides after `4.5 s` and omits the `BAY` token whenever `BayOpenFraction < 0.0` (bay-less aircraft); `StoreHudState.cs` carries short names for all `39` stores; optical reticles stay strictly inside sight views with zero 3D floating CCIP diamonds.
- **Minimal HUD:** When HUD is visible (`H`), keep top compass visible, top-left debug text off by default (`F11` toggles telemetry text), and show no runway take-off hint banner (`HudMessagePolicy.ShouldShowBanner` displays status banners only for crash/shot-down, mission end, and wave-cleared states).
- **Promotional cinema camera flags (`CameraCinemaModel.cs`, `PromoCameraModel.cs`, `Main.cs`):** Opt-in `--chase-sway <yawAmpDeg,pitchAmpDeg,periodSec>` and `--chase-orbit-rate <degPerSec>` drive deterministic sinusoidal/orbiting chase shots via `EvaluateChaseSway`, while `--cam-fixed-offset <rightM,fwdM,upFromAircraftM[,fovDeg]>` + `--cam-fixed-target <aircraft|bombs>` + `--cam-fixed-post-pan <rightM,fwdM,upM,delaySec,durSec>` + `--release-at <sec1[,sec2,...]>` anchor a stationary spectator camera (`StepFixedVantageCamera` + `ComputeSmoothPanAlpha`). Spec `0054` adds `--altitude-agl <m>`, `--cockpit-look-keyframes` (`t:yawDeg:pitchDeg`), `--cockpit-look-sway`, `--cockpit-fixate-offset`, `--cockpit-fixate-latlon`, and `--camera bombbay` + `--bomb-bay-open` / `--bomb-bay-open-at` / `--bombbay-cut-at` (`BombBayVisual.cs` + `AircraftVisual.BombBay.cs` belly cutaway) rendered in batch by `tools/render_promo_set.py`. All lock peripheral look overrides in `IsAutomatedCameraLocked()`.
- `tools/render_weather_set.py` (17 weather clips in 4K60 with sound, `--preview` for contact sheets, `--reel` joins them with captions). Air visibility follows the height of the **aircraft**, also for a free camera, so a still from `--screenshot-offset-cam` and a chase clip at another height do not match. Flashes follow from seed and time: search the seed with `CloudFieldModel.LightningIn` instead of waiting for one.

## Key Entry Points

- `game/scripts/Main.cs` (`UpdateCamera`, `_UnhandledInput`, `ReadControls`) & `game/scripts/MultiplayerMain.cs`
- `game/scripts/CameraCinemaModel.cs`, `game/scripts/PromoCameraModel.cs`, `game/scripts/BombBayVisual.cs`, `game/scripts/BombingHudStrip.cs`, `game/scripts/BombardierCameraRig.cs`, `game/scripts/Main.Bombing.cs`, `game/scripts/HudMessagePolicy.cs`, `game/scripts/FlightInput.cs`, `game/scripts/Input/HotasInput.cs`, `game/scripts/StoreHudState.cs`
- `game/scripts/Main.CrewStations.cs`, `game/scripts/Main.PlayerGunner.cs`, `game/scripts/MultiplayerMain.Crew.cs`, `game/scripts/MultiplayerMain.CrewInput.cs`, `game/scripts/CrewStationSchematicOverlay.cs`, `game/scripts/GunnerCameraRig.cs`, `game/scripts/GunnerSightOverlay.cs`, `src/IronSkies.FlightModel/Combat/CrewManifest.cs`, `src/IronSkies.FlightModel/Control/CrewStationControlModel.cs`
- `tools/render_promo_set.py` (40-video 1080p60 AV1/MP4 promo set generator)
- `src/IronSkies.FlightModel/Control/CockpitViewStabilizer.cs`, `src/IronSkies.FlightModel/Control/HeadTrackingModel.cs`

## Verification

- `dotnet test --filter "FullyQualifiedName~CameraCinemaTests|FullyQualifiedName~PromoCameraModelTests|FullyQualifiedName~HudMessagePolicyTests|FullyQualifiedName~CockpitViewStabilizerTests|FullyQualifiedName~HeadTrackingTests|FullyQualifiedName~CrewManifestTests|FullyQualifiedName~CrewAutopilotHandoffTests|FullyQualifiedName~CrewStationControlModelTests"`
- Headless E2E: `--crew-autopilot-test` (`3/3`), `--crew-station-test` (`18/18` multi-crew + `ar234-b2` pilot-only + `mode-ui-separation`), and live GPU spot-check confirming zero centre yellow `+`, zero pilot HUD leaks, and unmistakable `LIVE` vs `SAFE · SELECT` cues in Gunner/Bombardier/Observer views.
