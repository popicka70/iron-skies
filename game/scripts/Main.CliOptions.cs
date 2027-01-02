using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Runtime;
using System.Text;
using System.Text.Json;
using Godot;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Input;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Mission;
using IronSkies.FlightModel.Replay;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private bool InitializeDisplayAndEarlyChecks()
    {
        _isHeadlessDisplay = DisplayServer.GetName() == "headless";
        // Fewer full blocking collections while flying; the hot path allocates nothing.
        GCSettings.LatencyMode = GCLatencyMode.SustainedLowLatency;
        GameSettings.Load();
        GameSettings.ApplyCommandLineOverrides(OS.GetCmdlineUserArgs());
        LocalizationService.ApplyFromSettings();
        GameSettings.ApplyAudio();
        // Evidence captures run windowed even when the user normally plays fullscreen;
        // --resolution then decides the render size instead of the monitor. The flag
        // is read before ApplyDisplay and never saved back to settings.cfg.
        if (HasUserFlag("--no-fullscreen"))
        {
            GameSettings.Fullscreen = false;
        }

        GameSettings.ApplyDisplay();
        if (HasUserFlag("--fixed-window"))
            GetWindow().Unresizable = true;
        if (HasUserFlag("--precision-test"))
        {
            GD.Print(RenderOrigin.PrecisionReport());
            _quitAfterInit = true;
            GetTree().Quit();
            return false;
        }

        if (HasUserFlag("--globe-check"))
        {
            _quitAfterInit = true;
            bool pass = false;
            try
            {
                pass = GlobeCheck.Run();
            }
            finally
            {
                GetTree().Quit(pass ? 0 : 1);
            }
            return false;
        }

        _emptyGlobeOcean = HasUserFlag(GeodeticTerrain.EmptyGlobeOceanFlag);
        _universalGlobeTransitCheck = HasUserFlag("--universal-globe-transit-check");
        _universalGlobe = HasUserFlag("--universal-globe")
            || string.Equals(ReadUserOption("--theatre"), UniversalGlobeTheatreId, StringComparison.OrdinalIgnoreCase);

        if (_universalGlobeTransitCheck)
        {
            _quitAfterInit = true;
            bool pass = false;
            try
            {
                pass = GlobeUniversalCheck.Run(emptyOcean: _emptyGlobeOcean);
            }
            finally
            {
                GetTree().Quit(pass ? 0 : 1);
            }
            return false;
        }

        if (HasUserFlag("--globe-phase2-check") || HasUserFlag("--globe-replay-hash")
            || HasUserFlag("--globe-takeoff-golden") || HasUserFlag("--globe-takeoff-gap"))
        {
            _quitAfterInit = true;
            bool pass = false;
            try
            {
                pass = HasUserFlag("--globe-phase2-check") ? GlobePhase2.Check()
                    : HasUserFlag("--globe-replay-hash") ? GlobePhase2.Replay()
                    : HasUserFlag("--globe-takeoff-golden")
                        ? GlobePhase2.Golden(ReadUserOption("--aircraft") ?? "spitfire-mk9")
                        : GlobePhase2.TakeoffGap();
            }
            finally
            {
                GetTree().Quit(pass ? 0 : 1);
            }
            return false;
        }

        bool formationReplay = HasUserFlag("--globe-formation-replay-hash");
        bool strikeRoute = HasUserFlag("--globe-strike-route-test");
        if (formationReplay || strikeRoute || HasUserFlag("--globe-formation-route-test"))
        {
            _quitAfterInit = true;
            bool pass = false;
            try
            {
                pass = GlobeFormationCheck.Run(formationReplay, strikeRoute);
            }
            finally
            {
                GetTree().Quit(pass ? 0 : 1);
            }
            return false;
        }

        if (HasUserFlag("--dive-strike-test"))
        {
            _quitAfterInit = true;
            bool pass = false;
            try
            {
                pass = GlobeCombatCheck.Dive(HasUserFlag("--globe"));
            }
            finally
            {
                GetTree().Quit(pass ? 0 : 1);
            }
            return false;
        }

        if (HasUserFlag("--bombing-test"))
        {
            _bombingTest = true;
            _quitAfterInit = true;
            bool pass = false;
            try
            {
                pass = RunBombingTestSuite();
            }
            finally
            {
                GetTree().Quit(pass ? 0 : 1);
            }
            return false;
        }

        if (HasUserFlag("--living-world-test"))
        {
            _quitAfterInit = true;
            bool pass = false;
            try
            {
                pass = RunLivingWorldTestSuite();
            }
            finally
            {
                GetTree().Quit(pass ? 0 : 1);
            }
            return false;
        }

        return true;
    }

    private bool ParseCoreCliOptions(ref StartupContext ctx)
    {

        _screenshotPath = ReadUserOption("--screenshot");
        if (_screenshotPath is not null && ReadUserOption("--screenshot-target") is { } framing)
        {
            string[] coordinates = framing.Split(',');
            if (coordinates.Length != 3
                || !double.TryParse(coordinates[0], System.Globalization.CultureInfo.InvariantCulture, out double e)
                || !double.TryParse(coordinates[1], System.Globalization.CultureInfo.InvariantCulture, out double n)
                || !double.TryParse(coordinates[2], System.Globalization.CultureInfo.InvariantCulture, out double h)
                || !double.IsFinite(e) || !double.IsFinite(n) || !double.IsFinite(h))
            {
                GD.PushError("--screenshot-target requires east,north,altitude (metres MSL)");
                _quitAfterInit = true;
                GetTree().Quit(2);
                return false;
            }
            _screenshotTarget = new Vec3(e, n, h);
        }
        if (_screenshotPath is not null && ReadUserOption("--screenshot-look") is { } look)
        {
            string[] parts = look.Split(',');
            if (parts.Length == 2
                && double.TryParse(parts[0], System.Globalization.CultureInfo.InvariantCulture, out double lookHeading)
                && double.TryParse(parts[1], System.Globalization.CultureInfo.InvariantCulture, out double lookDistance)
                && double.IsFinite(lookHeading) && lookDistance > 0.0)
                _screenshotLook = (lookHeading, lookDistance);
            else
                GD.PushError("--screenshot-look requires heading_deg,distance_m");
        }
        bool fixedCamera = _screenshotPath is not null || HasUserFlag("--frame-dump") || OS.HasFeature("movie");
        if (double.TryParse(ReadUserOption("--weather-show-rate"), NumberStyles.Float, CultureInfo.InvariantCulture, out double showRate))
        {
            _weatherShowRate = Math.Clamp(showRate, 1.0, 600.0);
        }
        if (fixedCamera && ReadUserOption("--screenshot-offset-cam") is { } offCam)
        {
            string[] parts = offCam.Split(',');
            if ((parts.Length == 3 || parts.Length == 4)
                && double.TryParse(parts[0], NumberStyles.Float, CultureInfo.InvariantCulture, out double ce)
                && double.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out double cn)
                && double.TryParse(parts[2], NumberStyles.Float, CultureInfo.InvariantCulture, out double cu)
                && double.IsFinite(ce) && double.IsFinite(cn) && double.IsFinite(cu))
            {
                float fov = 56.0f;
                if (parts.Length == 4 && float.TryParse(parts[3], NumberStyles.Float, CultureInfo.InvariantCulture, out float parsedFov) && float.IsFinite(parsedFov))
                    fov = Mathf.Clamp(parsedFov, 25.0f, 95.0f);
                _screenshotOffsetCam = (ce, cn, cu, fov);
            }
        }
        if (fixedCamera && ReadUserOption("--screenshot-offset-target") is { } offTgt)
        {
            string[] parts = offTgt.Split(',');
            if (parts.Length == 3
                && double.TryParse(parts[0], NumberStyles.Float, CultureInfo.InvariantCulture, out double te)
                && double.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out double tn)
                && double.TryParse(parts[2], NumberStyles.Float, CultureInfo.InvariantCulture, out double tu)
                && double.IsFinite(te) && double.IsFinite(tn) && double.IsFinite(tu))
            {
                _screenshotOffsetTarget = new Vec3(te, tn, tu);
            }
        }
        _recordPath = ReadUserOption("--record");
        _replayPath = ReadUserOption("--replay");
        _verifyGlobeReplay = HasUserFlag("--globe-replay-verify");
        int.TryParse(ReadUserOption("--globe-replay-check-ticks"), out _globeReplayCheckTicks);
        if (_replayPath is not null)
        {
            try
            {
                byte[] bytes = FileAccess.GetFileAsBytes(_replayPath);
                if (ReplayCodec.TryDecode(bytes, out ReplayData? replay))
                {
                    _replayData = replay;
                    _replaying = true;
                    _recordPath = null;
                }
                else
                {
                    GD.PushError($"Could not decode replay {_replayPath}");
                }
            }
            catch (Exception error)
            {
                GD.PushError($"Could not read replay {_replayPath}: {error.Message}");
            }
        }

        _airStart = HasUserFlag("--air-start");
        _telemetryEnabled = HasUserFlag("--telemetry");
        _telemetryGraphsVisible = HasUserFlag("--telemetry-graphs");
        _kneeboardOpen = HasUserFlag("--kneeboard");
        if (int.TryParse(
            ReadUserOption("--kneeboard-zoom"),
            NumberStyles.Integer,
            CultureInfo.InvariantCulture,
            out int kneeboardZoom))
        {
            _kneeboardInitialZoom = Math.Clamp(kneeboardZoom, 0, KneeboardMapModel.ZoomScaleCount - 1);
        }
        string? navMapModeOpt = ReadUserOption("--nav-map-mode");
        if (string.Equals(navMapModeOpt, "large", StringComparison.OrdinalIgnoreCase))
        {
            _navMapInitialMode = NavMapDisplayMode.Large;
            _kneeboardOpen = true;
        }
        else if (string.Equals(navMapModeOpt, "compact", StringComparison.OrdinalIgnoreCase) || _kneeboardOpen)
        {
            _navMapInitialMode = NavMapDisplayMode.Compact;
            _kneeboardOpen = true;
        }
        _navMapInitialLegend = HasUserFlag("--nav-map-legend");
        _navMapInitialRadioTab = HasUserFlag("--nav-map-radio");
        if (double.TryParse(ReadUserOption("--nav-map-zoom"), NumberStyles.Float, CultureInfo.InvariantCulture, out double navZoomKm)
            && navZoomKm >= 5.0 && navZoomKm <= 500.0)
        {
            _navMapInitialZoomKm = navZoomKm;
        }
        _navMapOnlineDemoOp = ReadUserOption("--nav-map-online-demo");
        _missionTest = HasUserFlag("--mission-test") || HasUserFlag("--hunt-test");
        _strikeShotsDir = ReadUserOption("--strike-shots");
        _strikeSmokeShots = HasUserFlag("--strike-smoke-shots");
        if (_strikeShotsDir is not null)
        {
            string shotsDir = ProjectSettings.GlobalizePath(_strikeShotsDir);
            System.IO.Directory.CreateDirectory(shotsDir);
        }

        _strikeTest = HasUserFlag("--strike-test") || _strikeShotsDir is not null;
        _destructionTest = HasUserFlag("--destruction-test");
        _detonationShowcaseDir = ReadUserOption("--detonation-showcase");
        _detonationBench = HasUserFlag("--detonation-bench");
        _shockwaveSpatialFallback = HasUserFlag("--shockwave-spatial-fallback");
        _bridgeDamTest = HasUserFlag("--bridge-dam-test");
        _visibilityTest = HasUserFlag("--visibility-test");
        _bridgeDamVisualProof = HasUserFlag("--bridge-dam-visual-proof");
        _bridgeDamProofScene = ReadUserOption("--proof-scene");
        _damageTest = HasUserFlag("--damage-test");
        if (ReadUserOption("--damage-showcase-dir") is { } damageShowcaseRaw)
        {
            _damageShowcaseDir = ProjectSettings.GlobalizePath(damageShowcaseRaw);
            System.IO.Directory.CreateDirectory(_damageShowcaseDir);
        }
        _aiSenses = !HasUserFlag("--no-ai-senses");
        _learnedAiPolicyPath = ReadUserOption("--learned-ai-policy");
        _learnedAi = (HasUserFlag("--learned-ai") || !string.IsNullOrWhiteSpace(_learnedAiPolicyPath))
            && !HasUserFlag("--classic-ai");
        _playerLearnedAi = HasUserFlag("--player-learned-ai");
        _aiTactical = HasUserFlag("--ai-tactical");
        _aiPersonalityArg = (ReadUserOption("--ai-personality") ?? "balanced").Trim().ToLowerInvariant();
        _playerAiPersonalityArg = (ReadUserOption("--player-ai-personality") ?? "balanced").Trim().ToLowerInvariant();
        _aiSkillTier = (ReadUserOption("--ai-skill") ?? "average").Trim().ToLowerInvariant() switch
        {
            "novice" => AiSkillTier.Novice,
            "veteran" => AiSkillTier.Veteran,
            _ => AiSkillTier.Average,
        };
        _takeoffTest = HasUserFlag("--takeoff-test");

        // Defensive gunners (spec 0011 S2b): --gunner-skill sets the default skill for
        // every gunner; --gunner-test flies a scripted fighter attack on a B-17G box so
        // the mounts fire, hit and damage the player (deterministic, two runs identical);
        // --gunner-shots <dir> captures the three framed screenshots.
        string? gunnerSkill = ReadUserOption("--gunner-skill");
        if (gunnerSkill is not null)
        {
            _gunnerSkill = gunnerSkill.ToLowerInvariant() switch
            {
                "novice" => GunnerSkill.Novice,
                "veteran" => GunnerSkill.Veteran,
                _ => GunnerSkill.Average,
            };
        }

        _gunnerShotsDir = ReadUserOption("--gunner-shots");
        if (_gunnerShotsDir is not null)
        {
            string shotsDir = ProjectSettings.GlobalizePath(_gunnerShotsDir);
            System.IO.Directory.CreateDirectory(shotsDir);
        }

        // Rework goal 1: --gunner-no-visuals runs the same scripted scene without binding
        // the gunner tracers/flashes, so the frame cost of the visuals is measurable.
        _gunnerNoVisuals = HasUserFlag("--gunner-no-visuals");

        // Stream-stall: --perf-trace logs the per-subsystem main-thread breakdown of any
        // frame longer than 16.7 ms (zero cost when off). See PerfTrace.
        PerfTrace.Enabled = HasUserFlag("--perf-trace");

        // Render-stall: --perf-respawn <seconds> runs the same spawn a second time in the
        // same process (one extra ResetFlight after the delay), so a first-use pipeline
        // compile (which stays compiled) can be told apart from a per-spawn cost.
        if (double.TryParse(ReadUserOption("--perf-respawn"), out double perfRespawn))
        {
            _perfRespawnAt = perfRespawn;
        }

        _gunnerGlobeGate = HasUserFlag("--gunner-globe-gate");
        _flightAssistTest = HasUserFlag("--flight-assist-test");
        _railBedCheck = HasUserFlag("--rail-bed-check");
        _gunnerTest = HasUserFlag("--gunner-test")
            || _gunnerGlobeGate
            || _gunnerShotsDir is not null;
        _gunnerParityTrace = _gunnerTest && HasUserFlag("--gunner-parity-trace");
        _gunnerFineTrace = _gunnerTest && HasUserFlag("--gunner-fine-trace");
        _gunnerGlobeFlatPhysics = _gunnerTest
            && HasUserFlag("--globe-gunner-flat-physics");
        if (double.TryParse(ReadUserOption("--gunner-start-perturb-east"),
                NumberStyles.Float, CultureInfo.InvariantCulture, out double perturb))
        {
            _gunnerStartPerturbEast = perturb;
        }
        _globeCombatDiagnostics = _gunnerGlobeFlatPhysics
            ? new GlobeFlightDiagnostics(
                FlatGravity: true,
                NoCoriolis: true,
                FlatAtmosphere: true,
                FlatContact: true)
            : default;

        _formationTest = HasUserFlag("--formation-test");
        _formationTrace = _formationTest && HasUserFlag("--formation-trace");
        _formationId = ReadUserOption("--formation");
        if (_formationTest && _formationId is null)
        {
            _formationId = "combat-box";
        }

        // --perf-box measurement scene (spec 0011 W2-09 follow-up): parse the box size,
        // escort count, duration and bomber type up front so the mission setup below can
        // use them. The draw-call measurement needs a real GPU (windowed run).
        _perfBox = HasUserFlag("--perf-box");
        // --no-merge disables the AircraftVisual static-surface merge (spec 0011 W2-09
        // follow-up) so the pre-merge draw-call baseline can be measured on this branch.
        AircraftVisual.MergeEnabled = !HasUserFlag("--no-merge");

        // --warmup-test / --no-warmup: the first-appearance measurement scene and the
        // switch that disables the load-time warm-up (the pre-warm baseline).
        _warmupTest = HasUserFlag("--warmup-test");
        _noWarmup = HasUserFlag("--no-warmup");
        if (_perfBox)
        {
            if (int.TryParse(ReadUserOption("--perf-size"), out int perfSize))
            {
                _perfSize = System.Math.Clamp(perfSize, 1, 54);
            }

            if (int.TryParse(ReadUserOption("--perf-escorts"), out int perfEscorts))
            {
                _perfEscorts = System.Math.Clamp(perfEscorts, 0, 32);
            }

            if (double.TryParse(ReadUserOption("--perf-seconds"), out double perfSeconds))
            {
                _perfSeconds = System.Math.Clamp(perfSeconds, 1.0, 120.0);
            }

            string? perfType = ReadUserOption("--perf-type");
            if (!string.IsNullOrWhiteSpace(perfType))
            {
                _perfType = perfType;
            }
        }

        if (_formationId is not null)
        {
            if (int.TryParse(ReadUserOption("--formation-size"), out int formationSize))
            {
                _formationSize = System.Math.Clamp(formationSize, 1, 54);
            }

            string? formationType = ReadUserOption("--formation-type");
            if (!string.IsNullOrWhiteSpace(formationType))
            {
                _formationTypeId = formationType;
            }
        }

        _takeoffTrace = _takeoffTest && HasUserFlag("--takeoff-trace");
        if (_takeoffTrace
            && int.TryParse(ReadUserOption("--takeoff-trace-every"),
                out int takeoffTraceEvery)
            && takeoffTraceEvery > 0)
        {
            _takeoffTraceEvery = takeoffTraceEvery;
        }
        if (double.TryParse(ReadUserOption("--spawn-east"), out double spawnEast)
            && double.TryParse(ReadUserOption("--spawn-north"), out double spawnNorth))
        {
            _spawnSet = true;
            _spawnEast = spawnEast;
            _spawnNorth = spawnNorth;
        }
        if (HasUserFlag("--spawn-lat") || HasUserFlag("--spawn-lon"))
        {
            if (HasUserFlag("--spawn-east") || HasUserFlag("--spawn-north")
                || !LauncherCommandLine.TryGeodeticCoordinates(
                    ReadUserOption("--spawn-lat"), ReadUserOption("--spawn-lon"),
                    out double latitude, out double longitude))
            {
                GD.PushError("Use paired decimal WGS84 --spawn-lat/--spawn-lon, without --spawn-east/--spawn-north.");
                _quitAfterInit = true;
                GetTree().Quit(2);
                return false;
            }
            _geodeticSpawn = GlobeGeodesy.Geodetic.FromDegrees(latitude, longitude);
        }

        // --quit-after <seconds>: wall-clock quit for headless probes of a normal
        // sortie (the test flags quit on their own verdict). Default off.
        if (double.TryParse(ReadUserOption("--quit-after"), out double quitAfter)
            && quitAfter > 0.0)
        {
            _quitAfterSeconds = quitAfter;
        }
        else if (ReadUserOption("--quit-after") is not null)
        {
            GD.PushError("--quit-after requires seconds > 0");
        }

        if (double.TryParse(ReadUserOption("--altitude"), out double altitude))
        {
            _spawnAltitude = altitude;
        }

        if (double.TryParse(
                ReadUserOption("--altitude-agl"),
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out double altitudeAgl)
            && double.IsFinite(altitudeAgl) && altitudeAgl > 0.0)
        {
            _spawnAltitudeAgl = altitudeAgl;
        }

        if (double.TryParse(ReadUserOption("--heading"), out double headingDegrees))
        {
            _spawnHeadingRad = Mathf.DegToRad(headingDegrees);
            _spawnHeadingSet = true;
        }

        _autopilot = HasUserFlag("--autopilot");
        if (double.TryParse(
                ReadUserOption("--autopilot-bank-deg"),
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out double autopilotBankDeg)
            && double.IsFinite(autopilotBankDeg))
        {
            _autopilotBankDeg = System.Math.Clamp(autopilotBankDeg, -70.0, 70.0);
        }
        _benchmarkMode = HasUserFlag("--benchmark");
        _frameDumpDir = ReadUserOption("--frame-dump");
        if (_frameDumpDir is not null && DisplayServer.GetName() != "headless")
        {
            if (int.TryParse(ReadUserOption("--frame-dump-start"), out int dumpStart) && dumpStart >= 0)
            {
                _frameDumpStart = dumpStart;
            }
            if (int.TryParse(ReadUserOption("--frame-dump-count"), out int dumpCount) && dumpCount > 0)
            {
                _frameDumpCount = Math.Min(dumpCount, 2000);
            }
            System.IO.Directory.CreateDirectory(_frameDumpDir);
            RenderingServer.Singleton.Connect(
                RenderingServer.SignalName.FramePostDraw, Callable.From(OnFrameDumpPostDraw));
        }
        else
        {
            _frameDumpDir = null;
        }
        if (double.TryParse(
                ReadUserOption("--benchmark-seconds"),
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out double benchmarkSeconds)
            && double.IsFinite(benchmarkSeconds) && benchmarkSeconds > 0.0)
        {
            _benchmarkSeconds = System.Math.Clamp(benchmarkSeconds, 0.5, 60.0);
        }
        if (double.TryParse(
                ReadUserOption("--benchmark-warmup"),
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out double benchmarkWarmup)
            && double.IsFinite(benchmarkWarmup) && benchmarkWarmup >= 0.0)
        {
            _benchmarkWarmupSeconds = System.Math.Clamp(benchmarkWarmup, 0.0, 30.0);
        }

        // Diagnostic baseline for spec 0015 captures: the pre-0015 base mesh and
        // exponential fog, without the far LOD. Off by default.
        _legacyFar = HasUserFlag("--legacy-far");
        _noContrails = HasUserFlag("--no-contrails");
        _globe = HasUserFlag("--globe") || _universalGlobe || _replayData?.Globe is not null;
        if ((_globe && _replayPath is not null && _replayData?.Globe is null)
            || (_replayData?.Globe is { } replayFrame
                && (replayFrame.GeoidSha256 != GlobeDatum.PayloadHash || _replayData.Dt != PhysicsDt)))
        {
            GD.PushError("Replay world frame, EGM2008 grid or simulation timestep does not match.");
            _quitAfterInit = true;
            GetTree().Quit(2);
            return false;
        }
        if (HasUserFlag("--globe-route"))
        {
            if (!_globe || ReadUserOption("--globe-route") != "milan" || _formationId is null || _formationTest)
            {
                GD.PushError("--globe-route milan requires --globe and --formation, without --formation-test.");
                _quitAfterInit = true;
                GetTree().Quit(2);
                return false;
            }
            _milanRoute = true;
            if (string.IsNullOrWhiteSpace(ReadUserOption("--formation-type")))
                _formationTypeId = GlobeNavigation.MilanAircraft;
        }
        ctx.GlobeTerrainCheck = HasUserFlag("--globe-terrain-check");
        if ((ctx.GlobeTerrainCheck || HasUserFlag("--globe-horizon")) && !_globe)
        {
            GD.PushError("--globe-terrain-check and --globe-horizon require --globe.");
            _quitAfterInit = true;
            GetTree().Quit(2);
            return false;
        }
        if (HasUserFlag("--globe-profile"))
        {
            if (DisplayServer.GetName() != "headless")
                DisplayServer.WindowSetVsyncMode(DisplayServer.VSyncMode.Disabled);
            Engine.MaxFps = 0;
            _globeProfileFrames = new List<double>(2048);
            PerfTrace.GlobeStages = HasUserFlag("--globe-profile-stages");
            if (PerfTrace.GlobeStages)
                RenderingServer.ViewportSetMeasureRenderTime(GetViewport().GetViewportRid(), true);
        }
        // Spec 0038: --pacing-trace <csv> records one row per presented frame after a warm-up
        // from the spawn hand-off, writes the CSV and a [pacing] summary, then quits.
        _pacing = PacingTrace.FromCommandLine(this, ReadUserOption, FillPacingSample, OnPacingTraceFinished);
        if (HasUserFlag("--alloc-probe"))
        {
            _allocProbe = true;
            if (double.TryParse(
                    ReadUserOption("--alloc-probe-seconds"),
                    NumberStyles.Float,
                    CultureInfo.InvariantCulture,
                    out double allocProbeSec)
                && double.IsFinite(allocProbeSec) && allocProbeSec > 0.0)
            {
                _allocProbeSeconds = System.Math.Clamp(allocProbeSec, 0.5, 60.0);
            }
            if (double.TryParse(
                    ReadUserOption("--alloc-probe-max-bytes"),
                    NumberStyles.Float,
                    CultureInfo.InvariantCulture,
                    out double allocProbeMaxBytes)
                && double.IsFinite(allocProbeMaxBytes) && allocProbeMaxBytes >= 0.0)
            {
                _allocProbeMaxBytes = allocProbeMaxBytes;
            }
            if (double.TryParse(
                    ReadUserOption("--alloc-probe-max-sim-bytes"),
                    NumberStyles.Float,
                    CultureInfo.InvariantCulture,
                    out double allocProbeMaxSimBytes)
                && double.IsFinite(allocProbeMaxSimBytes) && allocProbeMaxSimBytes >= 0.0)
            {
                _allocProbeMaxSimBytes = allocProbeMaxSimBytes;
            }
        }
        if (double.TryParse(
                ReadUserOption("--inject-stall-ms"),
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out double injectStallMs)
            && double.IsFinite(injectStallMs) && injectStallMs > 0.0)
        {
            _injectStallMs = System.Math.Clamp(injectStallMs, 0.5, 500.0);
        }
        ConfigureRenderPose();
        return true;
    }

    private void ParseCameraDemoAndCaptureOptions()
    {

        string? cameraOption = ReadUserOption("--camera");
        if (string.Equals(cameraOption, "cockpit", StringComparison.OrdinalIgnoreCase))
        {
            _cameraMode = CameraMode.Cockpit;
        }
        else if (string.Equals(cameraOption, "chase", StringComparison.OrdinalIgnoreCase))
        {
            _cameraMode = CameraMode.Chase;
        }
        else if (string.Equals(cameraOption, "top", StringComparison.OrdinalIgnoreCase))
        {
            _cameraMode = CameraMode.Top;
        }
        else if (string.Equals(cameraOption, "flyby", StringComparison.OrdinalIgnoreCase))
        {
            _cameraMode = CameraMode.Flyby;
        }
        else if (string.Equals(cameraOption, "track", StringComparison.OrdinalIgnoreCase))
        {
            _cameraMode = CameraMode.Track;
        }
        else if (string.Equals(cameraOption, "bombbay", StringComparison.OrdinalIgnoreCase))
        {
            _cameraMode = CameraMode.BombBay;
        }
        ParseBombingCliOptions();
        ParseGunnerCliOptions();
        _bombBayStartOpen = HasUserFlag("--bomb-bay-open");
        if (double.TryParse(
                ReadUserOption("--bomb-bay-open-at"),
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out double bayOpenAt)
            && double.IsFinite(bayOpenAt) && bayOpenAt >= 0.0)
        {
            _bombBayOpenAtSec = bayOpenAt;
        }
        if (double.TryParse(
                ReadUserOption("--bombbay-cut-at"),
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out double bayCutAt)
            && double.IsFinite(bayCutAt) && bayCutAt > 0.0)
        {
            _bombBayCutAtSec = bayCutAt;
        }
        if (ReadUserOption("--release-mode") is { } relModeOpt)
        {
            _releaseModeOverride = relModeOpt.Trim().ToLowerInvariant() switch
            {
                "single" => ReleaseMode.Single,
                "pairs" or "pair" => ReleaseMode.Pairs,
                "salvo" => ReleaseMode.Salvo,
                "train" or "ripple" or "stick" => ReleaseMode.Train,
                _ => null,
            };
        }
        if (double.TryParse(
                ReadUserOption("--release-interval"),
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out double relInterval)
            && double.IsFinite(relInterval) && relInterval > 0.0)
        {
            _releaseIntervalOverride = System.Math.Clamp(relInterval, 0.05, 10.0);
        }
        _forceCockpitOverlay = HasUserFlag("--cockpit-overlay");
        _useHeroCockpit = !HasUserFlag("--legacy-cockpit");
        _lockCockpitLook = HasUserFlag("--lock-cockpit-look");
        ParseCockpitAuditOptions();
        _cockpitLifeOptOut = HasUserFlag("--no-cockpit-life");
        SpitfireCockpit.MirrorDisabledForDiagnostics = HasUserFlag("--no-cockpit-mirror");
        _wingmenTrail = HasUserFlag("--wingmen-trail");
        _seedGearFlaps = HasUserFlag("--seed-gear-flaps");
        _flakFlag = HasUserFlag("--flak");
        _searchlightsFlag = HasUserFlag("--searchlights");
        if (ReadUserOption("--canopy") is { } canopyOpt)
        {
            if (string.Equals(canopyOpt, "open", StringComparison.OrdinalIgnoreCase))
            {
                _canopyOverrideMode = SpitfireExteriorMotionModel.CanopyOverrideMode.ForceOpen;
            }
            else if (string.Equals(canopyOpt, "closed", StringComparison.OrdinalIgnoreCase))
            {
                _canopyOverrideMode = SpitfireExteriorMotionModel.CanopyOverrideMode.ForceClosed;
            }
            else if (float.TryParse(
                         canopyOpt, System.Globalization.NumberStyles.Float,
                         System.Globalization.CultureInfo.InvariantCulture, out float frac)
                     && float.IsFinite(frac))
            {
                _canopyOverrideMode = SpitfireExteriorMotionModel.CanopyOverrideMode.FixedFraction;
                _canopyOverrideFraction = Mathf.Clamp(frac, 0.0f, 1.0f);
            }
        }
        if (ReadUserOption("--demo-controls") is { } demoSpec)
        {
            string[] parts = demoSpec.Split(',');
            double ParsePart(int index, double fallback) =>
                index < parts.Length && double.TryParse(
                    parts[index], System.Globalization.NumberStyles.Float,
                    System.Globalization.CultureInfo.InvariantCulture, out double v) && double.IsFinite(v)
                    ? v : fallback;
            _demoControls = new Controls(
                Elevator: ParsePart(0, 0.0),
                Aileron: ParsePart(1, 0.0),
                Rudder: ParsePart(2, 0.0),
                Throttle: ParsePart(3, 0.85),
                Flaps: ParsePart(4, 0.0),
                GearDown: ParsePart(5, 0.0),
                Radiator: ParsePart(8, 0.5),
                Brake: 0.0,
                TrimElevator: ParsePart(6, 0.0),
                TrimAileron: 0.0,
                TrimRudder: ParsePart(7, 0.0),
                Mixture: 0.85).Clamped();
        }
        if (ReadUserOption("--humidity") is { } humOpt
            && double.TryParse(humOpt, System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture, out double humVal)
            && double.IsFinite(humVal))
        {
            _humidityOverride = System.Math.Clamp(humVal, 0.0, 1.0);
        }
        if (ReadUserOption("--demo-damage") is { } dmgOpt)
        {
            string[] parts = dmgOpt.Split(',');
            double ParseDmg(int index, double fallback) =>
                index < parts.Length && double.TryParse(
                    parts[index], System.Globalization.NumberStyles.Float,
                    System.Globalization.CultureInfo.InvariantCulture, out double v) && double.IsFinite(v)
                    ? System.Math.Clamp(v, 0.0, 1.0) : fallback;
            _demoDamage = (
                StructuralLoss: ParseDmg(0, 0.35),
                Engine: ParseDmg(1, 0.45),
                Fuel: ParseDmg(2, 0.0),
                Fire: ParseDmg(3, 0.0));
        }
        if (ReadUserOption("--demo-g-load") is { } demoGOpt
            && double.TryParse(
                demoGOpt,
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out double demoG)
            && double.IsFinite(demoG))
        {
            _demoGLoadOverride = System.Math.Clamp(
                demoG, PilotGVisionModel.MinSafeG, PilotGVisionModel.MaxSafeG);
        }
        _demoStrafeImpactsMode = ReadUserOption("--demo-strafe-impacts");
        _demoDebriefMode = SortieDebriefModel.ParseDemoMode(ReadUserOption("--demo-debrief"));
        _demoCockpitImpulseMode = CockpitCameraImpulseModel.ParseDemoMode(
            ReadUserOption("--demo-cockpit-impulse"));
        if (ReadUserOption("--fire-burst") is { } fireBurstOpt)
        {
            string[] parts = fireBurstOpt.Split(',');
            double startSec = 0.5;
            double durSec = 4.0;
            if (parts.Length >= 1 && double.TryParse(parts[0], NumberStyles.Float, CultureInfo.InvariantCulture, out double ps) && double.IsFinite(ps) && ps >= 0.0)
                startSec = ps;
            if (parts.Length >= 2 && double.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out double pd) && double.IsFinite(pd) && pd > 0.0)
                durSec = pd;
            _scriptedFireBurstTicks = ((int)System.Math.Round(startSec * 240.0), (int)System.Math.Round((startSec + durSec) * 240.0));
        }
        else if (HasUserFlag("--fire-burst"))
        {
            _scriptedFireBurstTicks = (120, 1080);
        }
        if (SortieDebriefModel.DemoLocaleOverride(_demoDebriefMode) is { } demoDebriefLocale)
        {
            LocalizationService.SetLanguage(demoDebriefLocale);
        }
        _recordAudioPath = ReadUserOption("--record-audio");
        if (ReadUserOption("--record-audio-seconds") is { } recSecOpt
            && double.TryParse(recSecOpt, System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture, out double recSec)
            && double.IsFinite(recSec) && recSec > 0.1)
        {
            _recordAudioSeconds = System.Math.Clamp(recSec, 0.5, 30.0);
        }
        _demoAudioSequence = ReadUserOption("--demo-audio-sequence");

        if (double.TryParse(
                ReadUserOption("--look-yaw"),
                System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture,
                out double lookYaw))
        {
            _cockpitLook.SetImmediate(lookYaw, _cockpitLook.PitchRadians);
            _cockpitBaseYawRad = _cockpitLook.YawRadians;
        }

        if (double.TryParse(
                ReadUserOption("--look-pitch"),
                System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture,
                out double lookPitch))
        {
            _cockpitLook.SetImmediate(_cockpitLook.YawRadians, lookPitch);
            _cockpitBasePitchRad = _cockpitLook.PitchRadians;
        }

        if (float.TryParse(ReadUserOption("--cockpit-fov"), out float cockpitFov) && float.IsFinite(cockpitFov))
        {
            _cockpitFovModel.SetImmediate(Mathf.Clamp(cockpitFov, 30.0f, 90.0f));
        }
        if (HasUserFlag("--debug-hud-text"))
        {
            _debugHudTextVisible = true;
        }

        if (float.TryParse(ReadUserOption("--seat-height"), out float seatHeight))
        {
            _seatHeight = Mathf.Clamp(seatHeight, 0.58f, 0.86f);
        }

        if (HasUserFlag("--no-hud"))
        {
            _hudVisible = false;
        }

        bool hasChaseOption = false;
        if (float.TryParse(ReadUserOption("--chase-yaw"), out float chaseYaw))
        {
            _chaseYaw = Mathf.DegToRad(chaseYaw);
            hasChaseOption = true;
        }

        if (float.TryParse(ReadUserOption("--chase-pitch"), out float chasePitch))
        {
            _chasePitch = Mathf.Clamp(chasePitch, -12.0f, 85.0f);
            hasChaseOption = true;
        }

        if (float.TryParse(ReadUserOption("--chase-distance"), out float chaseDistance))
        {
            _chaseDistance = Mathf.Clamp(chaseDistance, 8.0f, 2_000.0f);
            hasChaseOption = true;
        }

        if (ReadUserOption("--chase-sway") is { } chaseSwayOpt)
        {
            string[] parts = chaseSwayOpt.Split(',');
            if (parts.Length >= 3
                && float.TryParse(parts[0], NumberStyles.Float, CultureInfo.InvariantCulture, out float yawAmp)
                && float.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out float pitchAmp)
                && float.TryParse(parts[2], NumberStyles.Float, CultureInfo.InvariantCulture, out float period)
                && float.IsFinite(yawAmp) && float.IsFinite(pitchAmp) && float.IsFinite(period)
                && period > 0.1f)
            {
                _chaseSwayEnabled = true;
                _chaseSwayYawAmpDeg = yawAmp;
                _chaseSwayPitchAmpDeg = pitchAmp;
                _chaseSwayPeriodSec = period;
                hasChaseOption = true;
            }
            else
            {
                GD.PushError("--chase-sway requires yawAmpDeg,pitchAmpDeg,periodSec (periodSec > 0.1).");
            }
        }

        if (float.TryParse(ReadUserOption("--chase-orbit-rate"), NumberStyles.Float, CultureInfo.InvariantCulture, out float chaseOrbitRate)
            && float.IsFinite(chaseOrbitRate))
        {
            _chaseOrbitRateDegPerSec = chaseOrbitRate;
            hasChaseOption = true;
        }

        if (string.IsNullOrEmpty(cameraOption) && hasChaseOption)
        {
            _cameraMode = CameraMode.Chase;
        }

        if (ReadUserOption("--cam-fixed-offset") is { } camFixedOpt)
        {
            string[] parts = camFixedOpt.Split(',');
            if (parts.Length >= 3
                && double.TryParse(parts[0], NumberStyles.Float, CultureInfo.InvariantCulture, out double rightM)
                && double.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out double fwdM)
                && double.TryParse(parts[2], NumberStyles.Float, CultureInfo.InvariantCulture, out double upM)
                && double.IsFinite(rightM) && double.IsFinite(fwdM) && double.IsFinite(upM))
            {
                float fovDeg = 44.0f;
                if (parts.Length >= 4
                    && float.TryParse(parts[3], NumberStyles.Float, CultureInfo.InvariantCulture, out float parsedFov)
                    && float.IsFinite(parsedFov))
                {
                    fovDeg = Mathf.Clamp(parsedFov, 18.0f, 80.0f);
                }
                _camFixedOffset = (rightM, fwdM, upM, fovDeg);
            }
            else
            {
                GD.PushError("--cam-fixed-offset requires rightM,fwdM,upFromAircraftM[,fovDeg].");
            }
        }

        if (string.Equals(ReadUserOption("--cam-fixed-target"), "bombs", StringComparison.OrdinalIgnoreCase))
        {
            _camFixedTrackBombs = true;
        }

        if (ReadUserOption("--cam-fixed-post-pan") is { } postPanOpt)
        {
            string[] parts = postPanOpt.Split(',');
            if (parts.Length >= 5
                && double.TryParse(parts[0], NumberStyles.Float, CultureInfo.InvariantCulture, out double panRight)
                && double.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out double panFwd)
                && double.TryParse(parts[2], NumberStyles.Float, CultureInfo.InvariantCulture, out double panUp)
                && double.TryParse(parts[3], NumberStyles.Float, CultureInfo.InvariantCulture, out double delaySec)
                && double.TryParse(parts[4], NumberStyles.Float, CultureInfo.InvariantCulture, out double durSec)
                && double.IsFinite(panRight) && double.IsFinite(panFwd) && double.IsFinite(panUp)
                && double.IsFinite(delaySec) && double.IsFinite(durSec)
                && delaySec >= 0.0 && durSec >= 0.0)
            {
                _camFixedPostPan = (panRight, panFwd, panUp, delaySec, durSec);
            }
            else
            {
                GD.PushError("--cam-fixed-post-pan requires rightM,fwdM,upM,delaySec,durSec.");
            }
        }

        if (ReadUserOption("--release-at") is { } releaseAtOpt)
        {
            string[] parts = releaseAtOpt.Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
            var ticks = new List<int>(parts.Length);
            foreach (string part in parts)
            {
                if (double.TryParse(part, NumberStyles.Float, CultureInfo.InvariantCulture, out double sec)
                    && double.IsFinite(sec) && sec >= 0.0)
                {
                    ticks.Add((int)System.Math.Round(sec * 240.0));
                }
            }
            ticks.Sort();
            _scriptedReleaseTicks = ticks.ToArray();
        }

        if (ReadUserOption("--cockpit-look-keyframes") is { } kfOpt)
        {
            string[] entries = kfOpt.Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
            var list = new List<CockpitLookKeyframe>(entries.Length);
            foreach (string entry in entries)
            {
                string[] cols = entry.Split(':');
                if (cols.Length >= 3
                    && double.TryParse(cols[0], NumberStyles.Float, CultureInfo.InvariantCulture, out double tSec)
                    && double.TryParse(cols[1], NumberStyles.Float, CultureInfo.InvariantCulture, out double yDeg)
                    && double.TryParse(cols[2], NumberStyles.Float, CultureInfo.InvariantCulture, out double pDeg)
                    && double.IsFinite(tSec) && double.IsFinite(yDeg) && double.IsFinite(pDeg))
                {
                    list.Add(new CockpitLookKeyframe(tSec, yDeg, pDeg));
                }
            }
            list.Sort((a, b) => a.TimeSec.CompareTo(b.TimeSec));
            _cockpitLookKeyframes = list.ToArray();
        }

        if (ReadUserOption("--cockpit-look-sway") is { } swayOpt)
        {
            string[] parts = swayOpt.Split(',');
            if (parts.Length >= 3
                && double.TryParse(parts[0], NumberStyles.Float, CultureInfo.InvariantCulture, out double yAmp)
                && double.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out double pAmp)
                && double.TryParse(parts[2], NumberStyles.Float, CultureInfo.InvariantCulture, out double period)
                && double.IsFinite(yAmp) && double.IsFinite(pAmp) && double.IsFinite(period) && period > 0.05)
            {
                _cockpitLookSway = (yAmp, pAmp, period);
            }
        }

        if (ReadUserOption("--cockpit-fixate-offset") is { } fixOffOpt)
        {
            string[] parts = fixOffOpt.Split(',');
            if (parts.Length >= 3
                && double.TryParse(parts[0], NumberStyles.Float, CultureInfo.InvariantCulture, out double rM)
                && double.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out double fM)
                && double.TryParse(parts[2], NumberStyles.Float, CultureInfo.InvariantCulture, out double uM)
                && double.IsFinite(rM) && double.IsFinite(fM) && double.IsFinite(uM))
            {
                double bIn = parts.Length >= 4 && double.TryParse(parts[3], NumberStyles.Float, CultureInfo.InvariantCulture, out double pIn) && double.IsFinite(pIn) ? pIn : 1.5;
                double ret = parts.Length >= 5 && double.TryParse(parts[4], NumberStyles.Float, CultureInfo.InvariantCulture, out double pRet) && double.IsFinite(pRet) ? pRet : 0.0;
                _cockpitFixateOffset = (rM, fM, uM, bIn, ret);
            }
        }

        if (ReadUserOption("--cockpit-fixate-latlon") is { } fixLlOpt)
        {
            string[] parts = fixLlOpt.Split(',');
            if (parts.Length >= 2
                && double.TryParse(parts[0], NumberStyles.Float, CultureInfo.InvariantCulture, out double lat)
                && double.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out double lon)
                && double.IsFinite(lat) && double.IsFinite(lon))
            {
                double uM = parts.Length >= 3 && double.TryParse(parts[2], NumberStyles.Float, CultureInfo.InvariantCulture, out double pUp) && double.IsFinite(pUp) ? pUp : 25.0;
                double bIn = parts.Length >= 4 && double.TryParse(parts[3], NumberStyles.Float, CultureInfo.InvariantCulture, out double pIn) && double.IsFinite(pIn) ? pIn : 1.5;
                double ret = parts.Length >= 5 && double.TryParse(parts[4], NumberStyles.Float, CultureInfo.InvariantCulture, out double pRet) && double.IsFinite(pRet) ? pRet : 0.0;
                _cockpitFixateLatLon = (lat, lon, uM, bIn, ret);
            }
        }

        if (int.TryParse(ReadUserOption("--screenshot-delay"), out int delaySeconds))
        {
            _screenshotTicks = delaySeconds * 240;
            _editorScreenshotDelay = System.Math.Max(0.25, delaySeconds);
        }

        _mapEditorShowcase = HasUserFlag("--map-editor-showcase");
        _mapEditorSmoke = HasUserFlag("--map-editor-smoke");
        _mapEditorMode = HasUserFlag("--map-editor") || LaunchConfig.MapEditor || _mapEditorShowcase;
        _lastCameraMode = _cameraMode;
        _editorDeltasPath = ReadUserOption("--editor-deltas");
        LaunchConfig.MapEditor = false;
    }

    private const string UniversalGlobeTheatreId = TheatreCatalog.EarthGlobeId;
    private bool _universalGlobe;
    private bool _emptyGlobeOcean;
    private bool _universalGlobeTransitCheck;
}
