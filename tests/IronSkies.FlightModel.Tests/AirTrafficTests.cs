using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.World;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

public sealed class AirTrafficTests
{
    private const double Dt = 1.0 / 240.0;
    private readonly ITestOutputHelper _output;

    public AirTrafficTests(ITestOutputHelper output) => _output = output;

    private static string RepoRoot()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !File.Exists(Path.Combine(dir.FullName, "AGENTS.md")))
        {
            dir = dir.Parent;
        }

        Assert.NotNull(dir);
        return dir!.FullName;
    }

    private static string AircraftRoot => Path.Combine(AppContext.BaseDirectory, "aircraft");

    private static AircraftDefinition LoadAircraft(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, id));

    private sealed class GentleRollingTerrain : IGroundSurface
    {
        private readonly double _baseElevationM;

        public GentleRollingTerrain(double baseElevationM = 45.0) => _baseElevationM = baseElevationM;

        public double HeightAt(double eastMeters, double northMeters) =>
            _baseElevationM
            + 1.8 * DeterministicMath.Sin(eastMeters * 0.0012)
            + 1.4 * DeterministicMath.Cos(northMeters * 0.0015);
    }

    private static (AirfieldPlacementSpec Airfield, GradedAirfieldGround Ground) BuildTestAirfield(
        double headingDeg,
        double lengthMeters = 1400.0,
        double baseElevationM = 45.0)
    {
        var spec = new AirfieldSpec(
            Id: $"test-af-{headingDeg:0}",
            Name: $"Test Airfield {headingDeg:0}",
            Country: "France",
            ProfileId: "raf-fighter-sector",
            Latitude: 49.2728,
            Longitude: -0.3575,
            HeadingDeg: headingDeg,
            LengthMeters: lengthMeters,
            WidthMeters: 44.0,
            IsDefault: false,
            ExactLocalEast: 5_000.0,
            ExactLocalNorth: 8_000.0,
            ExactGridHeadingDeg: headingDeg,
            Operators: new[] { "RAF" });
        AirfieldPlacementSpec placement = AirfieldCatalog.Resolve(spec);
        var terrain = new GentleRollingTerrain(baseElevationM);
        var ground = new GradedAirfieldGround(
            terrain,
            new[] { placement },
            enableSurfaceMaterials: true);
        ground.WarmAirfield(0);
        return (placement, ground);
    }

    private static AirTrafficPlanRecord CreateCircuitPlan(
        in AirfieldPlacementSpec af,
        double groundZ,
        bool touchAndGo,
        AirTrafficPhase startPhase) => new()
        {
            ActorId = 900_001UL,
            DirectorIndex = 0,
            ArchetypeId = 100u,
            Faction = TrafficFaction.Allies,
            MissionKind = AirTrafficMissionKind.TrainingCircuit,
            Phase = startPhase,
            Departure = new AirRunwayRef(0, 0, RightHandPattern: false),
            Arrival = new AirRunwayRef(0, 0, RightHandPattern: false),
            GroundElevationDepM = groundZ,
            GroundElevationArrM = groundZ,
            CruiseAltitudeMsl = groundZ + AirTrafficPlanner.PatternAglMeters,
            PatternAltitudeMsl = groundZ + AirTrafficPlanner.PatternAglMeters,
            CruiseSpeedMs = 75.0,
            ApproachSpeedMs = 46.0,
            ClimbRateMs = 4.5,
            TurnaroundDurationSec = 10.0,
            TouchAndGo = touchAndGo,
            IsTier0Controlled = true,
        };

    // ---------------------------------------------------------------------------------------
    // 1. Deterministic 300 km Planner Tests across Europe & Frontlines
    // ---------------------------------------------------------------------------------------

    [Theory]
    [InlineData("Normandy", 49.27, -0.36, 1944, 6, 20, 40)]
    [InlineData("London", 51.50, -0.12, 1944, 6, 20, 60)]
    [InlineData("Berlin", 52.52, 13.40, 1944, 6, 20, 30)]
    [InlineData("Prague", 50.08, 14.44, 1944, 6, 20, 35)]
    [InlineData("Sicily", 37.50, 14.00, 1943, 8, 15, 8)]
    [InlineData("Athens", 37.95, 23.72, 1944, 6, 20, 8)]
    public void Planner_SeedsMeaningful300kmTrafficWithFactionsAndTrainingCircuits(
        string regionName,
        double latDeg,
        double lonDeg,
        int year,
        int month,
        int day,
        int minExpectedPlans)
    {
        string root = RepoRoot();
        AirfieldCatalog rawCatalog = AirfieldCatalog.Load(
            File.ReadAllText(Path.Combine(root, "game", "assets", "airfields", "airfields.json")));
        FrontlineCatalog frontlines = FrontlineCatalog.Load(
            Path.Combine(root, "game", "assets", "traffic", "frontlines.json"));

        var date = new MissionDate(year, month, day);
        AirfieldCatalog activeCatalog = rawCatalog.FilterForDate(date);
        AirfieldPlacementSpec[] resolved = activeCatalog.ResolveAll();
        var spatial = new AirfieldSpatialIndex(resolved);

        // Compute theatre-local UTM30 position matching AirfieldCatalog default Europe origin.
        AirfieldPlacementSpec probeAf = AirfieldCatalog.Resolve(new AirfieldSpec(
            Id: "probe", Name: "Probe", Country: "", ProfileId: "normandy-alg",
            Latitude: latDeg, Longitude: lonDeg, HeadingDeg: 0.0));
        double spawnE = probeAf.CenterEast;
        double spawnN = probeAf.CenterNorth;

        int playerAf = spatial.ClosestAirfieldIndexFlat(spawnE, spawnN);
        var director = new WorldTrafficDirector(0x5EED_0072UL, date, TrafficDensityPreset.Medium, maxActors: 1024);
        var planner = new AirTrafficPlanner();
        int count = planner.SeedAroundSpawn(
            director,
            resolved,
            spatial,
            frontlines,
            FlatGround.Instance,
            date,
            TrafficDensityPreset.Medium,
            0x5EED_0072UL,
            spawnE,
            spawnN,
            playerStartedOnGround: true,
            playerAirfieldIndex: playerAf);

        int trainingCount = 0;
        int ferryCount = 0;
        for (int i = 0; i < count; i++)
        {
            ref readonly AirTrafficPlanRecord p = ref planner.GetPlanReadOnly(i);
            Assert.True(AirTrafficPlanner.TryGetArchetype(p.ArchetypeId, out AirTrafficArchetype arch));
            Assert.Equal(p.Faction, arch.Faction);

            // Every seeded plan (including Pass-2 distant training airfields) must have finite elevations and pose.
            Assert.True(double.IsFinite(p.GroundElevationDepM), $"{regionName} plan {i}: GroundElevationDepM={p.GroundElevationDepM}");
            Assert.True(double.IsFinite(p.GroundElevationArrM), $"{regionName} plan {i}: GroundElevationArrM={p.GroundElevationArrM}");
            Assert.True(double.IsFinite(p.CruiseAltitudeMsl), $"{regionName} plan {i}: CruiseAltitudeMsl={p.CruiseAltitudeMsl}");
            Assert.True(double.IsFinite(p.PatternAltitudeMsl), $"{regionName} plan {i}: PatternAltitudeMsl={p.PatternAltitudeMsl}");
            Assert.True(double.IsFinite(p.EastM), $"{regionName} plan {i}: EastM={p.EastM}");
            Assert.True(double.IsFinite(p.NorthM), $"{regionName} plan {i}: NorthM={p.NorthM}");
            Assert.True(double.IsFinite(p.AltitudeM), $"{regionName} plan {i}: AltitudeM={p.AltitudeM}");
            Assert.True(double.IsFinite(p.HeadingRad), $"{regionName} plan {i}: HeadingRad={p.HeadingRad}");
            Assert.True(double.IsFinite(p.SpeedMs), $"{regionName} plan {i}: SpeedMs={p.SpeedMs}");

            // Runway length compatibility enforced on both departure and arrival.
            Assert.True(resolved[p.Departure.AirfieldIndex].LengthMeters >= arch.MinRunwayLengthM);
            Assert.True(resolved[p.Arrival.AirfieldIndex].LengthMeters >= arch.MinRunwayLengthM);

            // Player spawn runway must be reserved and never occupied by a spawned takeoff/rollout AI.
            if (p.Departure.AirfieldIndex == playerAf && p.Departure.RunwayIndex == 0)
            {
                Assert.NotEqual(AirTrafficPhase.TakeoffRoll, p.Phase);
                Assert.NotEqual(AirTrafficPhase.Rollout, p.Phase);
            }

            if (p.MissionKind == AirTrafficMissionKind.TrainingCircuit) trainingCount++;
            else ferryCount++;
        }

        _output.WriteLine($"{regionName}: seeded={count} (ferry={ferryCount}, training={trainingCount}), playerAf={playerAf}");
        Assert.True(count >= minExpectedPlans, $"{regionName}: expected >= {minExpectedPlans} plans, got {count}");
        Assert.True(trainingCount >= 1, $"{regionName}: expected >= 1 training circuit");
        Assert.True(ferryCount >= 1, $"{regionName}: expected >= 1 point-to-point ferry flight");
        Assert.True(planner.IsRunwayOccupied(playerAf, 0, requesterId: 999_999UL, simTimeSec: 1.0));
    }

    [Fact]
    public void Planner_IsBitDeterministicAcrossRepeatedRuns()
    {
        string root = RepoRoot();
        AirfieldCatalog catalog = AirfieldCatalog.Load(
            File.ReadAllText(Path.Combine(root, "game", "assets", "airfields", "airfields.json")))
            .FilterForDate(new MissionDate(1944, 6, 20));
        FrontlineCatalog frontlines = FrontlineCatalog.Load(
            Path.Combine(root, "game", "assets", "traffic", "frontlines.json"));
        AirfieldPlacementSpec[] resolved = catalog.ResolveAll();
        var spatial = new AirfieldSpatialIndex(resolved);
        var date = new MissionDate(1944, 6, 20);

        (int Count, double SumE, double SumN, double SumAlt) RunOnce()
        {
            var dir = new WorldTrafficDirector(777UL, date, TrafficDensityPreset.Medium, maxActors: 1024);
            var p = new AirTrafficPlanner();
            int n = p.SeedAroundSpawn(dir, resolved, spatial, frontlines, FlatGround.Instance, date,
                TrafficDensityPreset.Medium, 777UL, 700.0, 5900.0, playerStartedOnGround: false, playerAirfieldIndex: -1);
            for (int step = 0; step < 30; step++)
            {
                p.StepMacro(1.0, dir);
            }

            double se = 0.0, sn = 0.0, sa = 0.0;
            for (int i = 0; i < n; i++)
            {
                ref readonly AirTrafficPlanRecord rec = ref p.GetPlanReadOnly(i);
                se += rec.EastM;
                sn += rec.NorthM;
                sa += rec.AltitudeM;
            }
            return (n, se, sn, sa);
        }

        var a = RunOnce();
        var b = RunOnce();
        Assert.True(double.IsFinite(a.SumE), $"SumE was non-finite: {a.SumE}");
        Assert.True(double.IsFinite(a.SumN), $"SumN was non-finite: {a.SumN}");
        Assert.True(double.IsFinite(a.SumAlt), $"SumAlt was non-finite: {a.SumAlt}");
        Assert.Equal(a, b);
    }

    [Fact]
    public void Planner_AllSeededTrainingPlans_ProduceFinitePilotControls()
    {
        string root = RepoRoot();
        var date = new MissionDate(1944, 6, 20);
        AirfieldCatalog catalog = AirfieldCatalog.Load(
            File.ReadAllText(Path.Combine(root, "game", "assets", "airfields", "airfields.json")))
            .FilterForDate(date);
        FrontlineCatalog frontlines = FrontlineCatalog.Load(
            Path.Combine(root, "game", "assets", "traffic", "frontlines.json"));
        AirfieldPlacementSpec[] resolved = catalog.ResolveAll();
        var spatial = new AirfieldSpatialIndex(resolved);

        // Athens spawn reproduces multi-airfield Pass-2 training circuit seeding.
        AirfieldPlacementSpec probeAf = AirfieldCatalog.Resolve(new AirfieldSpec(
            Id: "probe-athens", Name: "Athens", Country: "Greece", ProfileId: "regia-aeronautica-med",
            Latitude: 37.949, Longitude: 23.725, HeadingDeg: 0.0));
        var director = new WorldTrafficDirector(0x5EED_0072UL, date, TrafficDensityPreset.Medium, maxActors: 1024);
        var planner = new AirTrafficPlanner();
        int count = planner.SeedAroundSpawn(
            director, resolved, spatial, frontlines, new GentleRollingTerrain(80.0),
            date, TrafficDensityPreset.Medium, 0x5EED_0072UL,
            probeAf.CenterEast, probeAf.CenterNorth,
            playerStartedOnGround: false, playerAirfieldIndex: -1);

        Assert.True(count > 10);
        AircraftDefinition def = LoadAircraft("ju88-a4");
        int checkedTraining = 0;
        for (int i = 0; i < count; i++)
        {
            AirTrafficPlanRecord plan = planner.GetPlanReadOnly(i);
            if (plan.MissionKind != AirTrafficMissionKind.TrainingCircuit)
            {
                continue;
            }

            checkedTraining++;
            AirfieldRunwayPlacement depRwy = resolved[plan.Departure.AirfieldIndex].GetRunway(plan.Departure.RunwayIndex);
            AirfieldRunwayPlacement arrRwy = resolved[plan.Arrival.AirfieldIndex].GetRunway(plan.Arrival.RunwayIndex);
            AircraftState state = AircraftState.CreateAirborne(
                def, DeterministicMath.Max(plan.AltitudeM, 250.0), 75.0, plan.HeadingRad, plan.EastM, plan.NorthM);
            var sim = new AircraftSimulator(def, state, FlatGround.Instance, 0x100UL + (ulong)i);
            var pilot = new AirTrafficPilot(def);
            Controls ctrl = pilot.Compute(sim.State, sim.Telemetry, in depRwy, in arrRwy, ref plan, FlatGround.Instance, Dt);
            Assert.True(double.IsFinite(ctrl.Elevator), $"plan {i} ({plan.Phase}): Elevator={ctrl.Elevator}");
            Assert.True(double.IsFinite(ctrl.Aileron), $"plan {i} ({plan.Phase}): Aileron={ctrl.Aileron}");
            Assert.True(double.IsFinite(ctrl.Rudder), $"plan {i} ({plan.Phase}): Rudder={ctrl.Rudder}");
            Assert.True(double.IsFinite(ctrl.Throttle), $"plan {i} ({plan.Phase}): Throttle={ctrl.Throttle}");
            sim.Step(ctrl, Dt);
            Assert.True(double.IsFinite(sim.State.Position.X)
                && double.IsFinite(sim.State.Position.Y)
                && double.IsFinite(sim.State.Position.Z), $"plan {i}: non-finite position {sim.State.Position}");
        }

        Assert.True(checkedTraining >= 4, $"Expected Pass-2 training circuits to be exercised, got {checkedTraining}.");
    }

    // ---------------------------------------------------------------------------------------
    // 2. Full 6-DOF Takeoff Golden Tests Across Fleet & Arbitrary Runway Headings
    // ---------------------------------------------------------------------------------------

    [Theory]
    [InlineData("c47", 0.0)]
    [InlineData("ju52-3m", 67.0)]
    [InlineData("spitfire-mk2a", 235.0)]
    [InlineData("bf109-f2", 312.0)]
    [InlineData("ju88-a4", 67.0)]
    [InlineData("b25j", 235.0)]
    public void Pilot_Full6DofTakeoff_ArbitraryHeading_TracksCenterlineAndRetractsGearFlaps(
        string aircraftId,
        double headingDeg)
    {
        AircraftDefinition def = LoadAircraft(aircraftId);
        (AirfieldPlacementSpec af, GradedAirfieldGround ground) = BuildTestAirfield(headingDeg, lengthMeters: 1500.0);
        AirfieldRunwayPlacement rwy = af.PrimaryRunway;
        double groundZ = ground.HeightAt(rwy.SpawnEast, rwy.SpawnNorth);

        AircraftState state = AircraftState.CreateOnGround(def, groundZ, rwy.GridHeadingRad, rwy.SpawnEast, rwy.SpawnNorth);
        var sim = new AircraftSimulator(def, state, ground, 0x112233UL);
        sim.SetGearAndFlaps(1.0, def.Takeoff.Flaps);

        var pilot = new AirTrafficPilot(def);
        AirTrafficPlanRecord plan = CreateCircuitPlan(in af, groundZ, touchAndGo: true, AirTrafficPhase.TakeoffRoll);

        bool liftedOff = false;
        bool liftedOffBeforeRunwayEnd = false;
        double liftOffAlongM = 0.0;
        bool reachedPatternEntry = false;

        for (int step = 0; step < 90 * 240; step++)
        {
            Controls c = pilot.Compute(sim.State, sim.Telemetry, in rwy, in rwy, ref plan, ground, Dt);
            sim.Step(c, Dt);

            double de = sim.State.Position.X - rwy.CenterEast;
            double dn = sim.State.Position.Y - rwy.CenterNorth;
            double along = de * rwy.FwdE + dn * rwy.FwdN;
            double agl = sim.State.Position.Z - ground.HeightAt(sim.State.Position.X, sim.State.Position.Y);

            if (!liftedOff && !sim.Telemetry.OnGround && agl > 2.2 && sim.State.VelocityEnu.Z > 0.5)
            {
                liftedOff = true;
                liftedOffBeforeRunwayEnd = along <= rwy.LengthMeters * 0.5;
                liftOffAlongM = along + rwy.LengthMeters * 0.5;
            }

            if (plan.Phase == AirTrafficPhase.PatternEntry)
            {
                reachedPatternEntry = true;
                break;
            }
        }

        bool hasRetractable = false;
        for (int g = 0; g < def.GearLegs.Length; g++)
        {
            if (def.GearLegs[g].Retractable) hasRetractable = true;
        }

        _output.WriteLine(
            $"{aircraftId,-14} hdg={headingDeg,3:0}° liftoff={liftOffAlongM:F0}m maxXtrack={pilot.MaxTakeoffCenterlineErrorM:F2}m " +
            $"phase={plan.Phase} gear={sim.GearPosition:F2} flaps={sim.FlapPosition:F2} hp={sim.Health:F0}/{def.StructuralHealth:F0}");

        Assert.False(sim.Crashed, $"{aircraftId}: crashed ({sim.CrashCause})");
        Assert.Equal(def.StructuralHealth, sim.Health, 6);
        Assert.True(liftedOffBeforeRunwayEnd, $"{aircraftId}: did not lift off before runway end");
        Assert.True(pilot.MaxTakeoffCenterlineErrorM < 12.0, $"{aircraftId}: centerline drift {pilot.MaxTakeoffCenterlineErrorM:F2} m");
        Assert.True(reachedPatternEntry, $"{aircraftId}: never completed InitialClimb -> PatternEntry (phase={plan.Phase})");
        if (hasRetractable)
        {
            Assert.True(sim.GearPosition <= 0.05, $"{aircraftId}: gear did not retract ({sim.GearPosition:F2})");
        }
        Assert.True(sim.FlapPosition <= 0.05, $"{aircraftId}: flaps did not retract ({sim.FlapPosition:F2})");
    }

    // ---------------------------------------------------------------------------------------
    // 3. Full 6-DOF Full-Stop Landing + Rollout + West-Apron Vacate Across Fleet
    // ---------------------------------------------------------------------------------------

    [Theory]
    [InlineData("c47", 0.0)]
    [InlineData("ju52-3m", 67.0)]
    [InlineData("spitfire-mk2a", 235.0)]
    [InlineData("bf109-f2", 312.0)]
    [InlineData("ju88-a4", 67.0)]
    [InlineData("b25j", 235.0)]
    public void Pilot_Full6DofLanding_ApproachFlareRolloutAndVacate_Undamaged(
        string aircraftId,
        double headingDeg)
    {
        AircraftDefinition def = LoadAircraft(aircraftId);
        (AirfieldPlacementSpec af, GradedAirfieldGround ground) = BuildTestAirfield(headingDeg, lengthMeters: 1500.0);
        AirfieldRunwayPlacement rwy = af.PrimaryRunway;
        double groundZ = ground.HeightAt(rwy.CenterEast, rwy.CenterNorth);

        var pilot = new AirTrafficPilot(def);
        double halfLen = rwy.LengthMeters * 0.5;
        double startAlong = -(halfLen + 2_100.0);
        double startE = rwy.CenterEast + rwy.FwdE * startAlong;
        double startN = rwy.CenterNorth + rwy.FwdN * startAlong;
        double distToTdz = (-halfLen + AirTrafficPlanner.TouchdownZoneOffsetMeters) - startAlong;
        double startAlt = groundZ + distToTdz * 0.0524077792830412 + 4.0;
        double approachSpeed = pilot.VRefMs * 1.04;

        AircraftState state = AircraftState.CreateAirborne(def, startAlt, approachSpeed, rwy.GridHeadingRad, startE, startN);
        var sim = new AircraftSimulator(def, state, ground, 0x445566UL);
        sim.SetGearAndFlaps(1.0, 0.5);
        _ = AirborneSpawnTrimmer.SolveAndSettle(sim, rwy.GridHeadingRad, approachSpeed, -3.0 * DeterministicMath.DegToRad, 1.0, 0.5);

        AirTrafficPlanRecord plan = CreateCircuitPlan(in af, groundZ, touchAndGo: false, AirTrafficPhase.FinalApproach);

        bool completedStop = false;
        int prevGa = 0;
        for (int step = 0; step < 150 * 240; step++)
        {
            Controls c = pilot.Compute(sim.State, sim.Telemetry, in rwy, in rwy, ref plan, ground, Dt);
            sim.Step(c, Dt);

            if (pilot.GoAroundCount > prevGa)
            {
                prevGa = pilot.GoAroundCount;
                double dE = sim.State.Position.X - rwy.CenterEast;
                double dN = sim.State.Position.Y - rwy.CenterNorth;
                double al = dE * rwy.FwdE + dN * rwy.FwdN;
                double ac = dE * rwy.RightE + dN * rwy.RightN;
                double aglGa = sim.State.Position.Z - ground.HeightAt(sim.State.Position.X, sim.State.Position.Y);
                _output.WriteLine($"  [GA #{prevGa}] t={step * Dt:F1}s along={al:F1} across={ac:F1} agl={aglGa:F1} spd={sim.Telemetry.SpeedMs:F1} vz={sim.State.VelocityEnu.Z:F2}");
            }

            if (plan.Phase == AirTrafficPhase.Turnaround && sim.Telemetry.OnGround && sim.Telemetry.SpeedMs < 1.5)
            {
                completedStop = true;
                break;
            }
        }

        double de = sim.State.Position.X - rwy.CenterEast;
        double dn = sim.State.Position.Y - rwy.CenterNorth;
        double finalAcross = de * rwy.RightE + dn * rwy.RightN;

        _output.WriteLine(
            $"{aircraftId,-14} hdg={headingDeg,3:0}° td={pilot.HasTouchedDown} tdSink={pilot.LastTouchdownSinkRateMs:F2}m/s " +
            $"phase={plan.Phase} spd={sim.Telemetry.SpeedMs:F2}m/s across={finalAcross:F1}m hp={sim.Health:F0}/{def.StructuralHealth:F0} crash={sim.Crashed}");

        Assert.False(sim.Crashed, $"{aircraftId}: crashed ({sim.CrashCause})");
        Assert.False(sim.AnyGearCollapsed, $"{aircraftId}: gear collapsed");
        Assert.Equal(def.StructuralHealth, sim.Health, 6);
        Assert.True(pilot.HasTouchedDown, $"{aircraftId}: never touched down");
        Assert.True(completedStop, $"{aircraftId}: did not finish full-stop + apron vacate (phase={plan.Phase}, spd={sim.Telemetry.SpeedMs:F2}, across={finalAcross:F1})");
        Assert.True(finalAcross < -22.0, $"{aircraftId}: did not clear the 44 m runway strip (across={finalAcross:F1} m)");
    }

    // ---------------------------------------------------------------------------------------
    // 4. Full 6-DOF Training Circuit + Touch-and-Go End-to-End Cycle
    // ---------------------------------------------------------------------------------------

    [Theory]
    [InlineData("c47", 0.0)]
    [InlineData("ju52-3m", 67.0)]
    [InlineData("spitfire-mk2a", 235.0)]
    [InlineData("b25j", 312.0)]
    public void Pilot_Full6DofTrainingCircuit_TakeoffPatternTouchAndGoSecondClimb_Undamaged(
        string aircraftId,
        double headingDeg)
    {
        AircraftDefinition def = LoadAircraft(aircraftId);
        (AirfieldPlacementSpec af, GradedAirfieldGround ground) = BuildTestAirfield(headingDeg, lengthMeters: 1500.0);
        AirfieldRunwayPlacement rwy = af.PrimaryRunway;
        double groundZ = ground.HeightAt(rwy.SpawnEast, rwy.SpawnNorth);

        AircraftState state = AircraftState.CreateOnGround(def, groundZ, rwy.GridHeadingRad, rwy.SpawnEast, rwy.SpawnNorth);
        var sim = new AircraftSimulator(def, state, ground, 0x778899UL);
        sim.SetGearAndFlaps(1.0, def.Takeoff.Flaps);

        var pilot = new AirTrafficPilot(def);
        AirTrafficPlanRecord plan = CreateCircuitPlan(in af, groundZ, touchAndGo: true, AirTrafficPhase.TakeoffRoll);

        bool sawDownwind = false;
        bool sawFinal = false;
        bool sawTouchAndGoClimb = false;
        int prevGoArounds = 0;

        for (int step = 0; step < 440 * 240; step++)
        {
            Controls c = pilot.Compute(sim.State, sim.Telemetry, in rwy, in rwy, ref plan, ground, Dt);
            sim.Step(c, Dt);

            if (pilot.GoAroundCount > prevGoArounds)
            {
                prevGoArounds = pilot.GoAroundCount;
                double dE = sim.State.Position.X - rwy.CenterEast;
                double dN = sim.State.Position.Y - rwy.CenterNorth;
                double al = dE * rwy.FwdE + dN * rwy.FwdN;
                double ac = dE * rwy.RightE + dN * rwy.RightN;
                double aglGa = sim.State.Position.Z - ground.HeightAt(sim.State.Position.X, sim.State.Position.Y);
                _output.WriteLine($"  [GA #{prevGoArounds}] t={step * Dt:F1}s along={al:F1} across={ac:F1} agl={aglGa:F1} spd={sim.Telemetry.SpeedMs:F1} vz={sim.State.VelocityEnu.Z:F2}");
            }

            if (plan.Phase == AirTrafficPhase.Downwind) sawDownwind = true;
            if (plan.Phase == AirTrafficPhase.FinalApproach) sawFinal = true;
            if (pilot.CompletedTouchAndGoCount >= 1 && plan.Phase == AirTrafficPhase.InitialClimb)
            {
                double agl = sim.State.Position.Z - ground.HeightAt(sim.State.Position.X, sim.State.Position.Y);
                if (agl >= 30.0)
                {
                    sawTouchAndGoClimb = true;
                    break;
                }
            }
        }

        _output.WriteLine(
            $"{aircraftId,-14} hdg={headingDeg,3:0}° downwind={sawDownwind} final={sawFinal} " +
            $"tng={pilot.CompletedTouchAndGoCount} tdSink={pilot.LastTouchdownSinkRateMs:F2}m/s " +
            $"goArounds={pilot.GoAroundCount} hp={sim.Health:F0}/{def.StructuralHealth:F0} phase={plan.Phase}");

        Assert.False(sim.Crashed, $"{aircraftId}: crashed ({sim.CrashCause})");
        Assert.Equal(def.StructuralHealth, sim.Health, 6);
        Assert.True(sawDownwind, $"{aircraftId}: never reached Downwind");
        Assert.True(sawFinal, $"{aircraftId}: never reached FinalApproach");
        Assert.True(sawTouchAndGoClimb, $"{aircraftId}: never completed Touch-and-Go + 2nd climb (phase={plan.Phase}, tng={pilot.CompletedTouchAndGoCount})");
    }

    // ---------------------------------------------------------------------------------------
    // 5. Automatic Go-Around on Occupied Runway
    // ---------------------------------------------------------------------------------------

    [Fact]
    public void Pilot_OccupiedRunwayOnShortFinal_AbortsWithCleanGoAround()
    {
        AircraftDefinition def = LoadAircraft("c47");
        (AirfieldPlacementSpec af, GradedAirfieldGround ground) = BuildTestAirfield(0.0, lengthMeters: 1500.0);
        AirfieldRunwayPlacement rwy = af.PrimaryRunway;
        double groundZ = ground.HeightAt(rwy.CenterEast, rwy.CenterNorth);

        var pilot = new AirTrafficPilot(def);
        double halfLen = rwy.LengthMeters * 0.5;
        double startAlong = -(halfLen + 1_600.0);
        double startE = rwy.CenterEast + rwy.FwdE * startAlong;
        double startN = rwy.CenterNorth + rwy.FwdN * startAlong;
        double startAlt = groundZ + 115.0;

        AircraftState state = AircraftState.CreateAirborne(def, startAlt, pilot.VRefMs, rwy.GridHeadingRad, startE, startN);
        var sim = new AircraftSimulator(def, state, ground, 0xAA55UL);
        sim.SetGearAndFlaps(1.0, 0.5);
        _ = AirborneSpawnTrimmer.SolveAndSettle(sim, rwy.GridHeadingRad, pilot.VRefMs, -3.0 * DeterministicMath.DegToRad, 1.0, 0.5);

        AirTrafficPlanRecord plan = CreateCircuitPlan(in af, groundZ, touchAndGo: false, AirTrafficPhase.FinalApproach);

        bool climbedBackUp = false;
        for (int step = 0; step < 30 * 240; step++)
        {
            Controls c = pilot.Compute(
                sim.State, sim.Telemetry, in rwy, in rwy, ref plan, ground, Dt,
                arrivalRunwayOccupied: true);
            sim.Step(c, Dt);

            double agl = sim.State.Position.Z - ground.HeightAt(sim.State.Position.X, sim.State.Position.Y);
            if (pilot.GoAroundCount >= 1 && agl > 160.0 && sim.State.VelocityEnu.Z > 1.5)
            {
                climbedBackUp = true;
                break;
            }
        }

        Assert.False(sim.Crashed);
        Assert.False(pilot.HasTouchedDown, "Go-around must abort before touching occupied runway.");
        Assert.True(pilot.GoAroundCount >= 1);
        Assert.True(climbedBackUp, "Go-around must climb cleanly away from occupied runway.");
    }

    // ---------------------------------------------------------------------------------------
    // 6. Director Tier-2 -> Tier-1 -> Tier-0 -> Demote Write-Back -> Permanent Death
    // ---------------------------------------------------------------------------------------

    [Fact]
    public void AirTraffic_ExternalMacroDirectorLifecycle_PreservesPoseDamageAndPermanentDeath()
    {
        var date = new MissionDate(1944, 6, 20);
        (AirfieldPlacementSpec af0, _) = BuildTestAirfield(0.0);
        var spec1 = new AirfieldSpec("af-east", "East Base", "France", "raf-fighter-sector", 49.27, 0.45, 90.0,
            1500.0, 44.0, ExactLocalEast: 65_000.0, ExactLocalNorth: 8_000.0, ExactGridHeadingDeg: 90.0, Operators: new[] { "RAF" });
        AirfieldPlacementSpec af1 = AirfieldCatalog.Resolve(spec1);
        AirfieldPlacementSpec[] afs = { af0, af1 };
        var spatial = new AirfieldSpatialIndex(afs);

        var director = new WorldTrafficDirector(123UL, date, TrafficDensityPreset.Medium, maxActors: 64, tickRateHz: 10);
        var planner = new AirTrafficPlanner();
        int seeded = planner.SeedAroundSpawn(director, afs, spatial, null, FlatGround.Instance, date,
            TrafficDensityPreset.Medium, 123UL, 5_000.0, 8_000.0, playerStartedOnGround: false, playerAirfieldIndex: -1);
        Assert.True(seeded >= 1);

        ref AirTrafficPlanRecord plan = ref planner.GetPlan(0);
        int dirIdx = plan.DirectorIndex;
        Assert.True(director.GetActor(dirIdx).IsExternalMacro);

        // Far player -> Tier 2.
        TrafficPlayerFocus[] far = [new(plan.EastM + 80_000.0, plan.NorthM, 1000.0)];
        planner.StepMacro(1.0, director);
        director.Tick(1, 0.1, far);
        Assert.Equal(TrafficTier.Tier2, director.GetActor(dirIdx).Tier);

        // Mid player (35 km) -> Tier 1.
        TrafficPlayerFocus[] mid = [new(plan.EastM + 35_000.0, plan.NorthM, 1000.0)];
        director.Tick(2, 0.1, mid);
        Assert.Equal(TrafficTier.Tier1, director.GetActor(dirIdx).Tier);

        // Near player (10 km) -> Tier 0.
        TrafficPlayerFocus[] near = [new(plan.EastM + 10_000.0, plan.NorthM, 1000.0)];
        director.Tick(3, 0.1, near);
        Assert.Equal(TrafficTier.Tier0, director.GetActor(dirIdx).Tier);

        // Simulate Tier-0 control, damage write-back, and demotion after leaving 28 km + 30 s combat-free.
        plan.IsTier0Controlled = true;
        Assert.True(director.TrySyncActorDamage(dirIdx, 1, 12_345, inCombat: true, simTick: 10));
        planner.WriteBackFromTier0(0, AirTrafficPhase.Cruise, plan.EastM + 500.0, plan.NorthM + 200.0, 1250.0, 1.2, 74.0);
        Assert.True(director.TrySetActorPose(dirIdx, plan.EastM, plan.NorthM, 1250, 1.2, 7400));
        Assert.True(director.TrySyncActorDamage(dirIdx, 1, 12_345, inCombat: false, simTick: 10));

        director.Tick(320, 0.1, mid); // > 28 km & >= 30 s combat-free at 10 Hz
        Assert.Equal(TrafficTier.Tier1, director.GetActor(dirIdx).Tier);
        Assert.Equal((ushort)12_345, director.GetActor(dirIdx).DamageSummary);

        // Permanent death never promotes again.
        Assert.True(director.MarkActorDead(plan.ActorId, simTick: 330));
        director.Tick(331, 0.1, near);
        Assert.True(director.GetActor(dirIdx).IsDead);
        Assert.Equal(TrafficTier.Tier2, director.GetActor(dirIdx).Tier);
    }

    // ---------------------------------------------------------------------------------------
    // 7. Strict 0 B/tick Allocation Gate (AllocationProbe)
    // ---------------------------------------------------------------------------------------

    [Fact]
    public void AirTraffic_StepMacroAndPilotStep_AllocateZeroBytesPerTick()
    {
        AircraftDefinition def = LoadAircraft("c47");
        (AirfieldPlacementSpec af, GradedAirfieldGround ground) = BuildTestAirfield(0.0);
        AirfieldRunwayPlacement rwy = af.PrimaryRunway;
        double groundZ = ground.HeightAt(rwy.SpawnEast, rwy.SpawnNorth);

        var date = new MissionDate(1944, 6, 20);
        var director = new WorldTrafficDirector(42UL, date, TrafficDensityPreset.Medium, maxActors: 128);
        var planner = new AirTrafficPlanner();
        planner.SeedAroundSpawn(director, new[] { af }, new AirfieldSpatialIndex(new[] { af }), null, ground,
            date, TrafficDensityPreset.Medium, 42UL, rwy.CenterEast, rwy.CenterNorth, false, -1);

        AircraftState state = AircraftState.CreateOnGround(def, groundZ, rwy.GridHeadingRad, rwy.SpawnEast, rwy.SpawnNorth);
        var sim = new AircraftSimulator(def, state, ground, 99UL);
        sim.SetGearAndFlaps(1.0, def.Takeoff.Flaps);
        var pilot = new AirTrafficPilot(def);
        AirTrafficPlanRecord plan = CreateCircuitPlan(in af, groundZ, touchAndGo: true, AirTrafficPhase.TakeoffRoll);

        // Warm up JIT.
        for (int i = 0; i < 120; i++)
        {
            planner.StepMacro(0.1, director);
            Controls c = pilot.Compute(sim.State, sim.Telemetry, in rwy, in rwy, ref plan, ground, Dt);
            sim.Step(c, Dt);
        }

        long macroAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 200; i++)
            {
                planner.StepMacro(0.1, director);
            }
        });
        long pilotSimAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 240; i++)
            {
                Controls c = pilot.Compute(sim.State, sim.Telemetry, in rwy, in rwy, ref plan, ground, Dt);
                sim.Step(c, Dt);
            }
        });

        Assert.Equal(0L, macroAlloc);
        Assert.Equal(0L, pilotSimAlloc);
    }
}
