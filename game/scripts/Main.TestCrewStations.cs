using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// Headless end-to-end verification suites for Spec 0095:
/// <list type="bullet">
///   <item><c>--crew-autopilot-test</c>: pilot-leave automatic Spec 0069 straight-and-level handoff,
///   station-to-station continuity, 15% stick-noise immunity, Option B smooth breakout on F1, and
///   single-seat-lean <c>ar234-b2</c> non-handoff verification.</item>
///   <item><c>--crew-station-test</c>: fleet-wide multi-crew <see cref="CrewManifest"/>, station
///   switching across all Pilot/Bombardier/Gunner/Observer seats, manual aim &amp; fire, reload/ROE,
///   gimbal-safe camera rig poses, and zero-exception schematic/HUD sync.</item>
/// </list>
/// </summary>
public partial class Main : Node3D
{
    private static readonly string[] MultiCrewTestAircraft =
    [
        "b17g",
        "b24j",
        "b25j",
        "b26b",
        "a20g",
        "lancaster-b1",
        "halifax-b3",
        "wellington-bx",
        "il4",
        "he111-h16",
        "he177",
        "ju87d",
        "d3a1",
        "g4m1",
        "po2",
        "ju88-a4",
        "bf110-g4",
        "ju52-3m",
        "sm79",
        "mosquito-fb6",
        "c47",
        "tu2",
    ];

    private bool RunCrewAutopilotTestSuite()
    {
        bool prevAutoLevel = GameSettings.AutoLevelOnCrewStation;
        try
        {
            GameSettings.AutoLevelOnCrewStation = true;

            bool ok1 = RunB17CrewAutopilotHandoffCheck(out string msg1);
            GD.Print($"CREW AUTOPILOT TEST {(ok1 ? "PASS" : "FAIL")} [1/3 b17g-handoff] {msg1}");

            bool ok2 = RunAr234SingleSeatLeanCheck(out string msg2);
            GD.Print($"CREW AUTOPILOT TEST {(ok2 ? "PASS" : "FAIL")} [2/3 ar234-single-seat-lean] {msg2}");

            bool ok3 = RunAutoLevelOptOutCheck(out string msg3);
            GD.Print($"CREW AUTOPILOT TEST {(ok3 ? "PASS" : "FAIL")} [3/3 opt-out-setting] {msg3}");

            bool allPass = ok1 && ok2 && ok3;
            int passed = (ok1 ? 1 : 0) + (ok2 ? 1 : 0) + (ok3 ? 1 : 0);
            GD.Print($"[crew-autopilot-test] {(allPass ? "PASS" : "FAIL")} summary={passed}/3");
            return allPass;
        }
        finally
        {
            GameSettings.AutoLevelOnCrewStation = prevAutoLevel;
        }
    }

    private bool RunB17CrewAutopilotHandoffCheck(out string summary)
    {
        const double dt = PhysicsDt;
        const double cruiseAltM = 3000.0;
        const double cruiseSpeedMs = 95.0;

        _definition = LoadAircraft("b17g");
        _bombingSpec = StoreCatalog.LoadBombingSpec("b17g");
        _ground = FlatGround.Instance;
        _playerGunner = CreateGunner(_definition, 0x5EED_9501UL);
        if (_bombingSpec is null || _playerGunner is null)
        {
            summary = "missing b17g bombing.json or gunners.json";
            return false;
        }

        AircraftState state = AircraftState.CreateAirborne(_definition, cruiseAltM, cruiseSpeedMs, 0.0, 0.0, 0.0);
        _sim = new AircraftSimulator(_definition, state, _ground, 0x5EED_9502UL, ammoCatalogue: AmmoCatalog.Catalogue);
        _sim.ConfigureBombing(_bombingSpec);
        _sim.SetGearAndFlaps(0.0, 0.0);

        // Trim B-17G into steady level cruise before testing crew handoff.
        AirborneTrimResult trim = AirborneSpawnTrimmer.SolveAndSettle(
            _sim, 0.0, cruiseSpeedMs, 0.0, 0.0, 0.0, 0.85, 0.5);
        _trimElevator = trim.TrimElevator;
        _trimAileron = trim.TrimAileron;
        _trimRudder = trim.TrimRudder;
        _throttle = trim.Throttle;
        _flapTarget = 0.0;
        _gearTarget = 0.0;
        _radiator = 0.5;
        _mixture = 0.85;
        _elevator = 0.0;
        _aileron = 0.0;
        _rudder = 0.0;
        _flightAssist.Reset();
        _awayFromPilotSeat = false;
        _cameraMode = CameraMode.Cockpit;

        BuildCrewManifestForCurrentAircraft();
        int topIdx = _crewManifest!.FindStationIndex("top");
        int bombIdx = _crewManifest.BombardierStationIndex;
        int ballIdx = _crewManifest.FindStationIndex("ball");
        if (topIdx < 0 || bombIdx < 0 || ballIdx < 0)
        {
            summary = $"missing b17g stations top={topIdx} bomb={bombIdx} ball={ballIdx}";
            return false;
        }

        // Briefly settle wings-level cruise in pilot seat with AP off.
        var baseCruise = new Controls(
            Throttle: _throttle,
            Radiator: _radiator,
            Mixture: _mixture,
            Flaps: 0.0,
            GearDown: 0.0,
            TrimElevator: _trimElevator,
            TrimAileron: _trimAileron,
            TrimRudder: _trimRudder);
        for (int i = 0; i < 240 * 2; i++)
        {
            _sim.Step(baseCruise, dt);
        }

        bool apOffBeforeLeave = !_flightAssist.AutopilotEngaged;

        // Phase A: Pilot -> Top Gunner (auto-engage Spec 0069 level hold).
        EnterCrewStation(topIdx, flashSchematic: false);
        bool engagedOnGunner = _cameraMode == CameraMode.Gunner
            && IsCrewStationAwayFromPilotSeat()
            && _flightAssist.AutopilotEngaged
            && _flightAssist.AutopilotOrigin == AutopilotOrigin.AutoCrewHandoff;

        double maxAltErrM = 0.0;
        double maxBankDeg = 0.0;
        bool stayedEngagedWithNoise = true;

        void StepWithSyntheticNoise(int ticks, int tickOffset, bool measureAltitude)
        {
            for (int t = 0; t < ticks; t++)
            {
                double phase = (tickOffset + t) * dt;
                double noiseEle = 0.15 * DeterministicMath.Sin(phase * 3.7);
                double noiseAil = 0.15 * DeterministicMath.Cos(phase * 2.9);
                double noiseRud = 0.15 * DeterministicMath.Sin(phase * 4.3);
                _elevator = noiseEle;
                _aileron = noiseAil;
                _rudder = noiseRud;

                Controls noisy = baseCruise with
                {
                    Elevator = noiseEle,
                    Aileron = noiseAil,
                    Rudder = noiseRud,
                };
                Controls applied = ApplyFlightAssist(in noisy, IsCrewStationAwayFromPilotSeat());
                _sim.Step(applied, dt);

                if (!_flightAssist.AutopilotEngaged)
                {
                    stayedEngagedWithNoise = false;
                }

                // Measure steady altitude/bank after initial 5 s altitude capture settle.
                if (measureAltitude)
                {
                    double altErr = DeterministicMath.Abs(_sim.State.Position.Z - _flightAssist.TargetAltitudeM);
                    if (altErr > maxAltErrM)
                    {
                        maxAltErrM = altErr;
                    }

                    Vec3 right = _sim.State.Orientation.Rotate(Vec3.UnitY);
                    Vec3 up = -_sim.State.Orientation.Rotate(Vec3.UnitZ);
                    double bankDeg = DeterministicMath.Abs(DeterministicMath.Atan2(-right.Z, up.Z)) / DeterministicMath.DegToRad;
                    if (bankDeg > maxBankDeg)
                    {
                        maxBankDeg = bankDeg;
                    }
                }
            }
        }

        // First 5 s settle for altitude capture, then 15 s measured in top gunner.
        StepWithSyntheticNoise(240 * 5, 0, measureAltitude: false);
        StepWithSyntheticNoise(240 * 15, 240 * 5, measureAltitude: true);

        // Phase B: Top Gunner -> Bombardier (seamless continuity).
        EnterCrewStation(bombIdx, flashSchematic: false);
        bool engagedOnBombardier = _cameraMode == CameraMode.Bombardier
            && IsCrewStationAwayFromPilotSeat()
            && _flightAssist.AutopilotEngaged
            && _flightAssist.AutopilotOrigin == AutopilotOrigin.AutoCrewHandoff;
        StepWithSyntheticNoise(240 * 20, 240 * 20, measureAltitude: true);

        // Phase C: Bombardier -> Ball Gunner (seamless continuity).
        EnterCrewStation(ballIdx, flashSchematic: false);
        bool engagedOnBall = _cameraMode == CameraMode.Gunner
            && IsCrewStationAwayFromPilotSeat()
            && _flightAssist.AutopilotEngaged
            && _flightAssist.AutopilotOrigin == AutopilotOrigin.AutoCrewHandoff;
        StepWithSyntheticNoise(240 * 20, 240 * 40, measureAltitude: true);

        // Phase D: F1 return to Pilot with off-center 12% stick -> Option B holds AP until >20% delta.
        _elevator = 0.12;
        _aileron = 0.12;
        _rudder = 0.0;
        ReturnToPilotSeat(flashSchematic: false);
        bool heldOnReturn = _cameraMode == CameraMode.Cockpit
            && !IsCrewStationAwayFromPilotSeat()
            && _flightAssist.AutopilotEngaged;

        for (int t = 0; t < 240 * 2; t++)
        {
            Controls slight = baseCruise with { Elevator = 0.12, Aileron = 0.12, Rudder = 0.0 };
            Controls applied = ApplyFlightAssist(in slight, IsCrewStationAwayFromPilotSeat());
            _sim.Step(applied, dt);
        }
        bool heldWithSmallStick = _flightAssist.AutopilotEngaged;

        // Intentional >20% stick pull past the 0.12 reference (0.38 - 0.12 = 0.26 > 0.20) must break out cleanly.
        for (int t = 0; t < 10; t++)
        {
            Controls pull = baseCruise with { Elevator = 0.38, Aileron = 0.12, Rudder = 0.0 };
            Controls applied = ApplyFlightAssist(in pull, IsCrewStationAwayFromPilotSeat());
            _sim.Step(applied, dt);
        }
        bool brokeOutCleanly = !_flightAssist.AutopilotEngaged;

        bool pass = apOffBeforeLeave
            && engagedOnGunner && engagedOnBombardier && engagedOnBall
            && stayedEngagedWithNoise
            && !_sim.Crashed
            && maxAltErrM <= 1.0
            && maxBankDeg <= 2.0
            && heldOnReturn && heldWithSmallStick && brokeOutCleanly;

        summary = string.Format(
            CultureInfo.InvariantCulture,
            "apBefore={0} gun={1} bomb={2} ball={3} noiseHold={4} altErr={5:F3}m bank={6:F2}deg optBHold={7}/{8} breakout={9} crashed={10}",
            apOffBeforeLeave, engagedOnGunner, engagedOnBombardier, engagedOnBall,
            stayedEngagedWithNoise, maxAltErrM, maxBankDeg, heldOnReturn, heldWithSmallStick,
            brokeOutCleanly, _sim.Crashed);
        return pass;
    }

    private bool RunAr234SingleSeatLeanCheck(out string summary)
    {
        _definition = LoadAircraft("ar234-b2");
        _bombingSpec = StoreCatalog.LoadBombingSpec("ar234-b2");
        _ground = FlatGround.Instance;
        _playerGunner = CreateGunner(_definition, 0x5EED_9503UL);

        AircraftState state = AircraftState.CreateAirborne(_definition, 3000.0, 160.0, 0.0, 0.0, 0.0);
        _sim = new AircraftSimulator(_definition, state, _ground, 0x5EED_9504UL, ammoCatalogue: AmmoCatalog.Catalogue);
        _sim.ConfigureBombing(_bombingSpec);
        _sim.SetGearAndFlaps(0.0, 0.0);
        _flightAssist.Reset();
        _awayFromPilotSeat = false;
        _cameraMode = CameraMode.Cockpit;
        _bombsightEyepieceActive = false;

        BuildCrewManifestForCurrentAircraft();

        bool dedicatedFalse = !CrewManifest.HasDedicatedBombardierStation(_bombingSpec)
            && !HasDedicatedBombardierStation(_bombingSpec);
        bool manifestSingleSeat = _crewManifest is { StationCount: 1, HasNonPilotStations: false, HasNonPilotBombardier: false }
            && !_crewManifest[0].RequiresLeavingPilotSeat;

        // Leaning into Lotfe 7K eyepiece from pilot seat must stay in Cockpit and NEVER trigger crew handoff.
        ToggleBombsightView();
        bool stayedInPilot = _cameraMode == CameraMode.Cockpit
            && !IsCrewStationAwayFromPilotSeat()
            && !_flightAssist.AutopilotEngaged;

        bool pass = dedicatedFalse && manifestSingleSeat && stayedInPilot;
        summary = $"posture={_bombingSpec?.Station?.Posture ?? "null"} dedicated={(!dedicatedFalse)} stations={_crewManifest?.StationCount ?? -1} stayedPilot={stayedInPilot} apEngaged={_flightAssist.AutopilotEngaged}";
        return pass;
    }

    private bool RunAutoLevelOptOutCheck(out string summary)
    {
        GameSettings.AutoLevelOnCrewStation = false;
        _definition = LoadAircraft("b17g");
        _bombingSpec = StoreCatalog.LoadBombingSpec("b17g");
        _ground = FlatGround.Instance;
        _playerGunner = CreateGunner(_definition, 0x5EED_9505UL);
        AircraftState state = AircraftState.CreateAirborne(_definition, 3000.0, 95.0, 0.0, 0.0, 0.0);
        _sim = new AircraftSimulator(_definition, state, _ground, 0x5EED_9506UL, ammoCatalogue: AmmoCatalog.Catalogue);
        _sim.SetGearAndFlaps(0.0, 0.0);
        _flightAssist.Reset();
        _awayFromPilotSeat = false;
        _cameraMode = CameraMode.Cockpit;
        BuildCrewManifestForCurrentAircraft();

        int topIdx = _crewManifest!.FindStationIndex("top");
        EnterCrewStation(topIdx, flashSchematic: false);
        bool didNotEngage = !_flightAssist.AutopilotEngaged && _cameraMode == CameraMode.Gunner;
        ReturnToPilotSeat(flashSchematic: false);
        GameSettings.AutoLevelOnCrewStation = true;

        summary = $"optOutRespected={didNotEngage} apEngaged={_flightAssist.AutopilotEngaged}";
        return didNotEngage;
    }

    private bool RunCrewStationTestSuite()
    {
        bool prevAutoLevel = GameSettings.AutoLevelOnCrewStation;
        int passedAircraft = 0;
        int totalStationsChecked = 0;
        int totalGunnerShotsFired = 0;

        var schematic = new CrewStationSchematicOverlay { Name = "TestCrewSchematic" };
        AddChild(schematic);

        try
        {
            GameSettings.AutoLevelOnCrewStation = true;
            _ground = FlatGround.Instance;

            for (int a = 0; a < MultiCrewTestAircraft.Length; a++)
            {
                string id = MultiCrewTestAircraft[a];
                bool ok = VerifyAircraftCrewStations(
                    id, schematic, out int stationsChecked, out int shotsFired, out string detail);
                totalStationsChecked += stationsChecked;
                totalGunnerShotsFired += shotsFired;
                if (ok)
                {
                    passedAircraft++;
                }

                GD.Print($"CREW STATION TEST {(ok ? "PASS" : "FAIL")} [{a + 1}/{MultiCrewTestAircraft.Length} {id}] {detail}");
            }

            bool ar234Ok = VerifyAr234PilotOnly(out string ar234Detail);
            GD.Print($"CREW STATION TEST {(ar234Ok ? "PASS" : "FAIL")} [pilot-only ar234-b2] {ar234Detail}");

            bool modeUiOk = VerifyCrewModeAndWeaponSeparation(schematic, out string modeUiDetail);
            GD.Print($"CREW STATION TEST {(modeUiOk ? "PASS" : "FAIL")} [mode-ui-separation] {modeUiDetail}");

            bool allPass = passedAircraft == MultiCrewTestAircraft.Length && ar234Ok && modeUiOk;
            GD.Print($"[crew-station-test] {(allPass ? "PASS" : "FAIL")} aircraft={passedAircraft}/{MultiCrewTestAircraft.Length} ar234PilotOnly={ar234Ok} modeUiSep={modeUiOk} stations={totalStationsChecked} shots={totalGunnerShotsFired}");
            return allPass;
        }
        finally
        {
            schematic.QueueFree();
            GameSettings.AutoLevelOnCrewStation = prevAutoLevel;
        }
    }

    private bool VerifyAircraftCrewStations(
        string aircraftId,
        CrewStationSchematicOverlay schematic,
        out int stationsVisited,
        out int shotsFired,
        out string detail)
    {
        stationsVisited = 0;
        shotsFired = 0;

        _definition = LoadAircraft(aircraftId);
        _bombingSpec = StoreCatalog.LoadBombingSpec(aircraftId);
        _playerGunner = CreateGunner(_definition, 0x7095_0000UL + (ulong)aircraftId.GetHashCode(StringComparison.Ordinal));

        AircraftState state = AircraftState.CreateAirborne(_definition, 2500.0, 95.0, 0.0, 0.0, 0.0);
        _sim = new AircraftSimulator(_definition, state, _ground, 0x7095_1000UL, ammoCatalogue: AmmoCatalog.Catalogue);
        _sim.ConfigureBombing(_bombingSpec);
        _sim.SetGearAndFlaps(0.0, 0.0);
        _sim.Step(new Controls(Throttle: 0.75, GearDown: 0.0, Flaps: 0.0, Mixture: 0.85, Radiator: 0.5), PhysicsDt);

        _flightAssist.Reset();
        _awayFromPilotSeat = false;
        _cameraMode = CameraMode.Cockpit;

        // Require real on-disk crew.json for every one of the 14 multi-crew aircraft (Specs 0096-0108).
        string? crewJson = LoadCrewJsonForAircraft(aircraftId);
        if (string.IsNullOrWhiteSpace(crewJson))
        {
            detail = "missing on-disk crew.json";
            return false;
        }

        GunMountDefinition[]? mounts = null;
        if (_playerGunner is { MountCount: > 0 } pg)
        {
            mounts = new GunMountDefinition[pg.MountCount];
            for (int i = 0; i < mounts.Length; i++)
            {
                mounts[i] = pg.MountDefinition(i);
            }
        }

        _crewManifest = CrewManifest.Build(aircraftId, _bombingSpec, mounts, crewJson);
        schematic.Configure(_crewManifest);
        schematic.TriggerAutoFlash();

        if (_crewManifest.StationCount < 2 || _crewManifest.PilotStationIndex != 0)
        {
            detail = $"expected multi-crew manifest (>=2 stations), got {_crewManifest.StationCount}";
            return false;
        }

        Vector3 aircraftPos = Vector3.Zero;
        Basis aircraftBasis = Basis.Identity;
        GunnerCameraRigState rigState = default;
        bool roeOk = true;
        bool reloadOk = true;
        bool rigPosesOk = true;

        // Visit EVERY station in CrewManifest (Pilot, Bombardier, every Gunner, every Observer).
        for (int s = 0; s < _crewManifest.StationCount; s++)
        {
            CrewStationDefinition st = _crewManifest[s];
            EnterCrewStation(s, flashSchematic: false);
            stationsVisited++;

            schematic.SyncFrom(
                _crewManifest,
                _playerGunner,
                s,
                CurrentCrewAliveMask(),
                hudVisible: true,
                paused: false,
                deltaSeconds: 1.0 / 60.0,
                hudScale: 1.0f,
                viewportSize: new Vector2(1280.0f, 720.0f));

            if (st.Kind == CrewStationKind.Pilot)
            {
                if (_cameraMode != CameraMode.Cockpit)
                {
                    detail = "pilot station did not enter Cockpit";
                    return false;
                }
            }
            else if (st.Kind == CrewStationKind.Bombardier)
            {
                if (_cameraMode != CameraMode.Bombardier || !_flightAssist.AutopilotEngaged)
                {
                    detail = $"bombardier station failed mode={_cameraMode} ap={_flightAssist.AutopilotEngaged}";
                    return false;
                }

                bool okTrack = BombardierCameraRig.TryComputeStationPose(
                    null, _bombingSpec, aircraftPos, aircraftBasis, 0.1, -0.1, eyepieceMode: false, default,
                    out Vector3 camP, out Basis camB, out _, out float fov, out _);
                bool okEye = BombardierCameraRig.TryComputeStationPose(
                    null, _bombingSpec, aircraftPos, aircraftBasis, 0.0, 0.0, eyepieceMode: true, default,
                    out Vector3 eyeP, out Basis eyeB, out _, out float eyeFov, out _);
                if (!okTrack || !okEye || !IsFinitePose(camP, camB, fov) || !IsFinitePose(eyeP, eyeB, eyeFov))
                {
                    rigPosesOk = false;
                }
            }
            else if (st.Kind == CrewStationKind.Observer)
            {
                if (_cameraMode != CameraMode.Observer || !_flightAssist.AutopilotEngaged)
                {
                    detail = $"observer '{st.Id}' failed mode={_cameraMode} ap={_flightAssist.AutopilotEngaged}";
                    return false;
                }

                bool okObs = GunnerCameraRig.TryComputeObserverPose(
                    null, st, aircraftPos, aircraftBasis, 0.25, -0.10, default,
                    out Vector3 obsP, out Basis obsB, out _, out float obsFov, out _);
                if (!okObs || !IsFinitePose(obsP, obsB, obsFov))
                {
                    rigPosesOk = false;
                }
            }
            else if (st.Kind == CrewStationKind.Gunner && _playerGunner is not null)
            {
                int m = st.LinkedMountIndex;
                if (_cameraMode != CameraMode.Gunner
                    || _playerGunner.ManualMountIndex != m
                    || !_flightAssist.AutopilotEngaged)
                {
                    detail = $"gunner '{st.Id}' failed mode={_cameraMode} manual={_playerGunner.ManualMountIndex} ap={_flightAssist.AutopilotEngaged}";
                    return false;
                }

                // Move aim smoothly to an un-occluded direction, verify tracking & ADS poses, and fire.
                GunMountDefinition def = _playerGunner.MountDefinition(m);
                _playerGunner.SetFlightEnvironment(
                    _sim.Telemetry.DynamicPressurePa, _sim.Telemetry.SpeedMs, _sim.Telemetry.LoadFactorG);
                _playerGunner.GearPosition = _sim.GearPosition;

                _playerGunner.ApplyManualAimDelta(m, 4.0, 2.0, trigger: false);
                if (_playerGunner.MountIsOccluded(m))
                {
                    // Legacy ju52-3m dorsal pre-Wave-4 default starts at 0 deg inside forward cone: aim aft 180 deg.
                    _playerGunner.SetManualAim(m, 180.0, 15.0, trigger: false);
                    for (int step = 0; step < 240 * 4; step++)
                    {
                        _playerGunner.Step(_sim.State.Orientation, _sim.State.Position, _sim.State.VelocityEnu, _ground, PhysicsDt);
                    }
                }

                int firedBefore = _playerGunner.MountFiredCount(m);
                _playerGunner.SetManualAim(
                    m, _playerGunner.MountTargetAzimuthDeg(m), _playerGunner.MountTargetElevationDeg(m), trigger: true);
                for (int step = 0; step < 60; step++)
                {
                    _playerGunner.Step(_sim.State.Orientation, _sim.State.Position, _sim.State.VelocityEnu, _ground, PhysicsDt);
                }
                int firedDelta = _playerGunner.MountFiredCount(m) - firedBefore;
                shotsFired += firedDelta;
                _playerGunner.SetManualAim(
                    m, _playerGunner.MountTargetAzimuthDeg(m), _playerGunner.MountTargetElevationDeg(m), trigger: false);

                // Verify GunnerCameraRig Tracking & ADS poses + gimbal-safe -90 deg basis.
                rigState.Reset();
                var trackIn = new GunnerCameraRigInput(m, AdsRequested: false, FreeLookHeld: false, 0.0f, 0.0f, false, default, 1.0 / 60.0);
                var adsIn = new GunnerCameraRigInput(m, AdsRequested: true, FreeLookHeld: false, 0.0f, 0.0f, false, default, 0.2);
                bool okTrack = GunnerCameraRig.TryComputeRigPose(null, _playerGunner, aircraftPos, aircraftBasis, in trackIn, ref rigState, out GunnerCameraRigPose pTrack);
                bool okAds = GunnerCameraRig.TryComputeRigPose(null, _playerGunner, aircraftPos, aircraftBasis, in adsIn, ref rigState, out GunnerCameraRigPose pAds);
                Basis nadirBasis = GunnerCameraRig.BuildGimbalSafeMountBasis(180.0, -90.0);
                if (!okTrack || !okAds
                    || !IsFinitePose(pTrack.CameraPosWorld, pTrack.CameraBasisWorld, pTrack.FovDeg)
                    || !IsFinitePose(pAds.CameraPosWorld, pAds.CameraBasisWorld, pAds.FovDeg)
                    || !IsFinitePose(Vector3.Zero, nadirBasis, 65.0f))
                {
                    rigPosesOk = false;
                }

                // Exercise manual reload request (drum/belt safe) on first gunner mount.
                if (m == 0)
                {
                    bool reloadStarted = _playerGunner.RequestManualReload(m);
                    if (def.FeedKind == GunFeedKind.Drum && firedDelta > 0 && !reloadStarted)
                    {
                        reloadOk = false;
                    }
                }
            }
        }

        // Verify AI ROE & range band cycling when gunners exist.
        if (_playerGunner is { MountCount: > 0 })
        {
            GunnerRoe r0 = _playerGunner.Roe;
            GunnerRoe r1 = _playerGunner.CycleRoe();
            GunnerRoe r2 = _playerGunner.CycleRoe();
            GunnerRangeBand b0 = _playerGunner.RangeBand;
            GunnerRangeBand b1 = _playerGunner.CycleRangeBand();
            GunnerRangeBand b2 = _playerGunner.CycleRangeBand();
            GunnerRangeBand b3 = _playerGunner.CycleRangeBand();
            roeOk = r1 != r0 && r2 == r0 && b1 != b0 && b2 != b1 && b3 == b0;
        }

        // Verify F7 cycling and F1 return to Pilot.
        ReturnToPilotSeat(flashSchematic: false);
        bool returnedToPilot = _cameraMode == CameraMode.Cockpit && !IsCrewStationAwayFromPilotSeat();

        bool gunsFiredOk = _playerGunner is null || shotsFired > 0;
        bool pass = stationsVisited == _crewManifest.StationCount
            && gunsFiredOk && roeOk && reloadOk && rigPosesOk && returnedToPilot;

        detail = string.Format(
            CultureInfo.InvariantCulture,
            "stations={0} (gun={1} bomb={2} obs={3}) shots={4} roe={5} reload={6} rigs={7} returnPilot={8}",
            stationsVisited,
            _crewManifest.GunnerStationCount,
            _crewManifest.HasNonPilotBombardier ? 1 : 0,
            _crewManifest.ObserverStationCount,
            shotsFired,
            roeOk,
            reloadOk,
            rigPosesOk,
            returnedToPilot);
        return pass;
    }

    private bool VerifyAr234PilotOnly(out string detail)
    {
        _definition = LoadAircraft("ar234-b2");
        _bombingSpec = StoreCatalog.LoadBombingSpec("ar234-b2");
        _playerGunner = CreateGunner(_definition, 0x7095_2340UL);
        string? crewJson = LoadCrewJsonForAircraft("ar234-b2");

        _crewManifest = CrewManifest.Build("ar234-b2", _bombingSpec, null, crewJson);
        bool noCrewJson = string.IsNullOrWhiteSpace(crewJson);
        bool noGunners = _playerGunner is null || _playerGunner.MountCount == 0;
        bool postureLean = string.Equals(_bombingSpec?.Station?.Posture, "single-seat-lean", StringComparison.OrdinalIgnoreCase);
        bool dedicatedFalse = !CrewManifest.HasDedicatedBombardierStation(_bombingSpec)
            && !HasDedicatedBombardierStation(_bombingSpec);
        bool pilotOnly = _crewManifest.StationCount == 1
            && !_crewManifest.HasNonPilotStations
            && !_crewManifest.HasNonPilotBombardier
            && _crewManifest[0].Kind == CrewStationKind.Pilot
            && !_crewManifest[0].RequiresLeavingPilotSeat;

        bool pass = noCrewJson && noGunners && postureLean && dedicatedFalse && pilotOnly;
        detail = $"stations={_crewManifest.StationCount} posture={_bombingSpec?.Station?.Posture ?? "null"} dedicated={(!dedicatedFalse)} noCrewJson={noCrewJson} noGunners={noGunners}";
        return pass;
    }

    private bool VerifyCrewModeAndWeaponSeparation(CrewStationSchematicOverlay schematic, out string detail)
    {
        _definition = LoadAircraft("b17g");
        _bombingSpec = StoreCatalog.LoadBombingSpec("b17g");
        _playerGunner = CreateGunner(_definition, 0x7095_5131UL);
        if (_playerGunner is null)
        {
            detail = "missing b17g gunners";
            return false;
        }

        AircraftState state = AircraftState.CreateAirborne(_definition, 2500.0, 95.0, 0.0, 0.0, 0.0);
        _sim = new AircraftSimulator(_definition, state, _ground, 0x7095_5132UL, ammoCatalogue: AmmoCatalog.Catalogue);
        _sim.ConfigureBombing(_bombingSpec);
        _sim.SetGearAndFlaps(0.0, 0.0);
        _flightAssist.Reset();
        _crewControl.Reset();
        _awayFromPilotSeat = false;
        _cameraMode = CameraMode.Cockpit;
        BuildCrewManifestForCurrentAircraft();
        schematic.Configure(_crewManifest);

        int topIdx = _crewManifest!.FindStationIndex("top");
        int tailIdx = _crewManifest.FindStationIndex("tail");
        int bombIdx = _crewManifest.BombardierStationIndex;
        if (topIdx < 0 || tailIdx < 0 || bombIdx < 0)
        {
            detail = $"missing stations top={topIdx} tail={tailIdx} bomb={bombIdx}";
            return false;
        }

        // 1. Clicking a gunner node from Pilot schematic must enter StationSelect (SAFE) & latch LMB.
        _crewControl.OnSchematicPointerPressed();
        EnterCrewStation(topIdx, flashSchematic: false, fromSchematicClick: true);
        int topMount = _crewManifest[topIdx].LinkedMountIndex;
        int shotsBefore = _playerGunner.MountFiredCount(topMount);
        bool enteredSafe = _cameraMode == CameraMode.Gunner
            && _crewControl.Mode == CrewControlMode.StationSelect
            && _crewControl.IsMouseFireLatched
            && !_crewControl.CanFireGunnerMouseWeapons(CrewStationRole.Gunner, pointerOverSchematic: false, mouseCaptured: true)
            && !_crewControl.CanFireGunnerKeyboardWeapons(CrewStationRole.Gunner);

        // Schematic must stay ALWAYS visible in non-pilot stations even without auto-flash or pin.
        bool alwaysVisGunner = _crewControl.ShouldShowSchematic(
            CrewStationRole.Gunner, true, hudVisible: true, uiModalOpen: false,
            fullScreenBombsightActive: false, autoFlashActive: false);
        schematic.SyncFrom(
            _crewManifest, _playerGunner, topIdx, CurrentCrewAliveMask(),
            hudVisible: true, paused: false, deltaSeconds: 1.0 / 60.0,
            hudScale: 1.0f, viewportSize: new Vector2(1280.0f, 720.0f),
            forceVisible: alwaysVisGunner, controlMode: _crewControl.EffectiveControlMode(CrewStationRole.Gunner),
            inGunnerStation: true, modeKeyLabel: CurrentCrewModeKeyLabel(), mouseCaptured: false);
        bool schematicVisibleInGunner = schematic.Visible;

        // 2. Clicking another gunner dot stays in StationSelect with 0 shots fired.
        _crewControl.OnSchematicPointerPressed();
        EnterCrewStation(tailIdx, flashSchematic: false, fromSchematicClick: true);
        bool stayedSafeOnSecondClick = _crewControl.Mode == CrewControlMode.StationSelect && _crewControl.IsMouseFireLatched;
        _crewControl.UpdatePointerButtonState(false);

        // 3. Clicking 3D view transitions StationSelect -> WeaponControl WITHOUT firing a shot.
        GunnerWorldClickResult grab = _crewControl.OnGunnerWorldLeftClick(pointerOverSchematic: false, mouseCaptured: false);
        bool grabSafe = grab == GunnerWorldClickResult.EnteredWeaponControlWithoutFiring
            && _crewControl.IsOperatingGunnerWeapon(CrewStationRole.Gunner)
            && _crewControl.IsMouseFireLatched
            && !_crewControl.CanFireGunnerMouseWeapons(CrewStationRole.Gunner, pointerOverSchematic: false, mouseCaptured: true);
        _crewControl.UpdatePointerButtonState(false);
        bool freshFireAllowed = _crewControl.CanFireGunnerMouseWeapons(CrewStationRole.Gunner, pointerOverSchematic: false, mouseCaptured: true);

        // 4. Bombardier compartment keeps schematic visible; clicking Pilot latches pilot mouse fire.
        EnterCrewStation(bombIdx, flashSchematic: false, fromSchematicClick: true);
        bool alwaysVisBomb = _crewControl.ShouldShowSchematic(
            CrewStationRole.Bombardier, true, hudVisible: true, uiModalOpen: false,
            fullScreenBombsightActive: false, autoFlashActive: false);
        _crewControl.OnSchematicPointerPressed();
        ReturnToPilotSeat(flashSchematic: false, fromSchematicClick: true);
        bool pilotClickLatched = _cameraMode == CameraMode.Cockpit
            && _crewControl.IsMouseFireLatched
            && !_crewControl.CanFirePilotMouseWeapons(CrewStationRole.Pilot, bombsightInteractive: false, pointerOverSchematic: false);
        _crewControl.UpdatePointerButtonState(false);
        // ADR-0071 / Spec 0170: Pilot forward weapons NEVER fire on LMB even after releasing the button.
        bool pilotLmbAlwaysSafe = !_crewControl.CanFirePilotMouseWeapons(
            CrewStationRole.Pilot, bombsightInteractive: false, pointerOverSchematic: false);

        int shotsAfter = _playerGunner.MountFiredCount(topMount);
        bool zeroAccidentalShots = shotsAfter == shotsBefore;

        bool pass = enteredSafe && alwaysVisGunner && schematicVisibleInGunner
            && stayedSafeOnSecondClick && grabSafe && freshFireAllowed
            && alwaysVisBomb && pilotClickLatched && pilotLmbAlwaysSafe && zeroAccidentalShots;
        detail = $"enteredSafe={enteredSafe} alwaysVis={alwaysVisGunner}/{schematicVisibleInGunner}/{alwaysVisBomb} secondSafe={stayedSafeOnSecondClick} grabSafe={grabSafe} freshFire={freshFireAllowed} pilotLatch={pilotClickLatched} pilotLmbSafe={pilotLmbAlwaysSafe} zeroShots={zeroAccidentalShots}";
        return pass;
    }

    private static bool IsFinitePose(Vector3 pos, Basis basis, float fovDeg)
    {
        if (!float.IsFinite(pos.X) || !float.IsFinite(pos.Y) || !float.IsFinite(pos.Z)
            || !float.IsFinite(fovDeg) || fovDeg < 5.0f || fovDeg > 130.0f)
        {
            return false;
        }

        for (int c = 0; c < 3; c++)
        {
            Vector3 v = basis[c];
            if (!float.IsFinite(v.X) || !float.IsFinite(v.Y) || !float.IsFinite(v.Z))
            {
                return false;
            }
        }

        return basis.Determinant() > 0.5f;
    }
}
