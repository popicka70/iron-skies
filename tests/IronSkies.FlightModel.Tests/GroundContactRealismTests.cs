using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0027 Phases 2–3: Consequential ground contact, airframe structure impacts,
/// belly landings, propeller/wingtip strikes, high-speed bounce, hard-landing damage,
/// ultimate-load gear collapse, and zero-allocation verification across all 26 aircraft.
/// </summary>
public sealed class GroundContactRealismTests
{
    private const double Dt = 1.0 / 240.0;
    private readonly ITestOutputHelper _output;

    public GroundContactRealismTests(ITestOutputHelper output) => _output = output;

    private static string AircraftRoot => Path.Combine(AppContext.BaseDirectory, "aircraft");

    private static IEnumerable<string> AllAircraftIds() =>
        Directory.GetDirectories(AircraftRoot)
            .Where(dir => File.Exists(Path.Combine(dir, "aircraft.json")))
            .Select(Path.GetFileName)
            .OrderBy(id => id, StringComparer.Ordinal)!;

    public static IEnumerable<object[]> AllAircraftTheoryData() =>
        AllAircraftIds().Select(id => new object[] { id });

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, id));

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void FleetSweep_FirmLanding_2_5MsSink_RemainsIntactWithoutCollapse(string id)
    {
        AircraftDefinition d = Load(id);
        GroundContactScenarios.TouchdownResult result =
            GroundContactScenarios.RunTouchdownSink(d, sinkRateMs: 2.5);

        Assert.False(result.Crashed, $"{id}: 2.5 m/s firm landing crashed ({result.CrashCause})");
        Assert.False(result.AnyGearCollapsed, $"{id}: 2.5 m/s firm landing collapsed gear");
        Assert.Equal(d.StructuralHealth, result.HealthAfter, 9);
    }

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void FleetSweep_30DegTerrainDive_CrashesFatallyAndHalts(string id)
    {
        AircraftDefinition d = Load(id);
        // Ultra-light biplanes (Vne < 80 m/s, e.g. Po-2) have 31 kg/m^2 wing loading and pull
        // out of a 30 deg / 75 m dive before touching ground; test a steeper 45 deg / 50 m/s dive within Vne.
        double diveAngle = d.VneIasMs < 80.0 ? 45.0 : 30.0;
        double diveSpeed = d.VneIasMs < 80.0 ? 50.0 : 120.0;
        GroundContactScenarios.TerrainImpactResult result =
            GroundContactScenarios.RunTerrainImpact(d, diveAngleDeg: diveAngle, speedMs: diveSpeed, gearDown: false);

        Assert.True(result.Crashed, $"{id}: {diveAngle:F0} deg dive at {diveSpeed:F0} m/s must crash fatally");
        Assert.Equal(0.0, result.FinalHealth, 9);
        Assert.Equal(0.0, result.FinalSpeedMs, 6);
        if (d.HasRetractableGear)
        {
            Assert.Equal(CrashCause.Terrain, result.CrashCause);
        }
        else
        {
            // Short-coupled fixed-gear aircraft (e.g. Fokker Dr.I) may impact terrain main-wheels-first in a 45 deg dive.
            Assert.True(
                result.CrashCause == CrashCause.Terrain || result.CrashCause == CrashCause.GearCollapse,
                $"{id}: expected fatal Terrain or GearCollapse crash, got {result.CrashCause}");
        }
    }

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void FleetSweep_BellyLanding_45Ms_StopsUnder450m_WithOnGroundAndPropStrike(string id)
    {
        AircraftDefinition d = Load(id);
        if (!d.HasRetractableGear)
        {
            // Fixed-gear types (e.g. Ju 52/3m, spec 0027 step 4) cannot retract their gear onto the belly.
            Assert.False(d.HasRetractableGear);
            return;
        }

        GroundContactScenarios.BellyLandingResult result =
            GroundContactScenarios.RunBellyLanding(d, initialSpeedMs: 45.0, durationSeconds: 60.0);

        _output.WriteLine(
            $"{id,-14} dist={result.SlideDistanceMeters,5:F1}m vEnd={result.FinalSpeedMs,4:F2}m/s hp={result.FinalHealth,6:F1}/{d.StructuralHealth,6:F1} prop={result.PropellerStruck} crashed={result.Crashed}");

        Assert.True(result.OnGroundEver, $"{id}: belly landing must set OnGround=true");
        Assert.True(result.SlideDistanceMeters < 450.0,
            $"{id}: belly slide {result.SlideDistanceMeters:F1} m >= 450 m");
        Assert.True(result.FinalSpeedMs < 1.0,
            $"{id}: belly slide did not halt (vEnd={result.FinalSpeedMs:F2} m/s)");
        Assert.True(result.FinalHealth < d.StructuralHealth,
            $"{id}: belly slide must inflict structural damage");

        bool hasPistonProp = d.EngineUnits.Any(e => !e.IsDirectThrust && e.PropellerDiameterM > 0.0);
        if (hasPistonProp)
        {
            Assert.True(result.PropellerStruck, $"{id}: piston belly landing must strike propeller");
        }
        else
        {
            Assert.False(result.PropellerStruck, $"{id}: jet belly landing must not report prop strike");
        }
    }

    [Fact]
    public void Spitfire_FastFlatTouchdown_58Ms_BouncesCleanlyWithoutDestruction()
    {
        AircraftDefinition d = Load("spitfire-mk9");
        GroundContactScenarios.FastBounceResult result =
            GroundContactScenarios.RunFastFlatTouchdown(d, speedMs: 58.0, sinkRateMs: 2.4);

        _output.WriteLine(
            $"Spitfire 58 m/s bounce: touched={result.TouchedDown} maxRebound={result.MaxReboundHeightMeters:F3}m hp={result.HealthAfter:F1} collapsed={result.AnyGearCollapsed} crashed={result.Crashed}");

        Assert.True(result.TouchedDown, "Aircraft must touch down before bouncing");
        Assert.False(result.Crashed, "Fast flat touchdown must not falsely destroy the aircraft");
        Assert.False(result.AnyGearCollapsed, "58 m/s flat touchdown at 2.4 m/s sink must not collapse gear");
        Assert.True(result.MaxReboundHeightMeters > 0.30,
            $"Expected clear bounce > 0.30 m at 58 m/s, got {result.MaxReboundHeightMeters:F3} m");
    }

    [Fact]
    public void Spitfire_HardLanding_4_5MsSink_InflictsDamageWithoutCollapse()
    {
        AircraftDefinition d = Load("spitfire-mk9");
        GroundContactScenarios.TouchdownResult result =
            GroundContactScenarios.RunTouchdownSink(d, sinkRateMs: 4.5);

        _output.WriteLine(
            $"Spitfire 4.5 m/s hard landing: peak={result.PeakTotalGearLoadW:F2}W hp={result.HealthAfter:F1}/{d.StructuralHealth:F1} collapsed={result.AnyGearCollapsed} crashed={result.Crashed}");

        Assert.False(result.Crashed, "4.5 m/s hard landing should be survivable");
        Assert.False(result.AnyGearCollapsed, "4.5 m/s hard landing must not falsely collapse gear");
        Assert.True(result.HealthAfter < d.StructuralHealth - 20.0,
            $"Expected measurable structural damage, got {result.HealthAfter:F1}/{d.StructuralHealth:F1}");
        Assert.True(result.HealthAfter > 0.0);
    }

    [Fact]
    public void Spitfire_ExtremeSlam_7_5MsCollapsesGear_And_12MsCrashesFatally()
    {
        AircraftDefinition d = Load("spitfire-mk9");

        // 7.5 m/s slam: collapses overloaded main gear and settles onto belly/prop contacts.
        GroundContactScenarios.TouchdownResult slam75 =
            GroundContactScenarios.RunTouchdownSink(d, sinkRateMs: 7.5);
        Assert.True(slam75.AnyGearCollapsed,
            $"Expected gear collapse at 7.5 m/s slam (peak={slam75.PeakTotalGearLoadW:F2} W)");
        Assert.True(slam75.HealthAfter < d.StructuralHealth);

        // 12.0 m/s slam: catastrophic failure.
        GroundContactScenarios.TouchdownResult slam12 =
            GroundContactScenarios.RunTouchdownSink(d, sinkRateMs: 12.0);
        Assert.True(slam12.Crashed, "12.0 m/s slam must crash fatally");
        Assert.Equal(0.0, slam12.HealthAfter, 9);
        Assert.True(slam12.AnyGearCollapsed);
        Assert.True(slam12.CrashCause == CrashCause.GearCollapse || slam12.CrashCause == CrashCause.Terrain);
    }

    [Fact]
    public void Spitfire_WingtipScrape_ProducesYawDragAndStructuralDamage()
    {
        AircraftDefinition d = Load("spitfire-mk9");
        GroundContactScenarios.WingtipScrapeResult result =
            GroundContactScenarios.RunWingtipScrape(d, speedMs: 42.0, bankDeg: 22.0, durationSeconds: 0.75);

        _output.WriteLine(
            $"Spitfire wingtip scrape: struck={result.WingtipStruck} hdg={result.HeadingChangeDeg:F2}deg maxYawRate={result.MaxYawRateDegS:F2}deg/s hp={result.HealthAfter:F1}/{d.StructuralHealth:F1} crashed={result.Crashed}");

        Assert.True(result.WingtipStruck, "Banked low pass must register wingtip strike");
        Assert.False(result.Crashed, "Gentle wingtip scrape should damage rather than instantly destroy");
        Assert.True(result.MaxYawRateDegS > 1.0,
            $"Right wingtip scrape must produce positive yaw drag toward right wing, got {result.MaxYawRateDegS:F2} deg/s");
        Assert.True(result.HeadingChangeDeg > 0.5,
            $"Right wingtip scrape must yaw heading right, got {result.HeadingChangeDeg:F2} deg");
        Assert.True(result.HealthAfter < d.StructuralHealth,
            $"Wingtip scrape must inflict structural damage (hp={result.HealthAfter:F1}/{d.StructuralHealth:F1})");
    }

    [Fact]
    public void Spitfire_TouchdownAboveVle_CollapsesOverloadedGear()
    {
        AircraftDefinition d = Load("spitfire-mk9");
        double speedOverVle = 95.0; // > VLE (~78 m/s)
        Quat tdOrient = Quat.FromHeading(0.0);
        double lowestZ = d.GearLegs.Min(l => tdOrient.Rotate(l.ContactBody).Z);
        var state = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, -lowestZ + 0.02),
            VelocityEnu = new Vec3(0.0, speedOverVle, -2.5),
            Orientation = tdOrient,
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };

        var sim = new AircraftSimulator(d, state, FlatGround.Instance);
        sim.SetGearAndFlaps(1.0, 0.0);
        for (int i = 0; i < 240 && !sim.AnyGearCollapsed && !sim.Crashed; i++)
        {
            sim.Step(new Controls(Throttle: 0.0, GearDown: 1.0), Dt);
        }

        Assert.True(sim.AnyGearCollapsed, "Landing well above VLE must collapse overloaded gear");
        Assert.True(sim.IsGearLegCollapsed(0) || sim.IsGearLegCollapsed(1));
    }

    [Fact]
    public void Spitfire_CollapsedGear_SettlesOntoBellyAndStrikesPropeller()
    {
        AircraftDefinition d = Load("spitfire-mk9");
        Quat tdOrient = Quat.FromHeading(0.0)
            * Quat.FromAxisAngle(Vec3.UnitY, 2.0 * DeterministicMath.DegToRad);
        double lowestZ = d.GearLegs.Min(l => tdOrient.Rotate(l.ContactBody).Z);
        var state = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, -lowestZ + 0.02),
            VelocityEnu = new Vec3(0.0, 34.0, -6.2),
            Orientation = tdOrient,
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };

        var sim = new AircraftSimulator(d, state, FlatGround.Instance);
        sim.SetGearAndFlaps(1.0, 1.0);
        bool onGroundAfterCollapse = false;
        for (int i = 0; i < 12 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 0.0, Flaps: 1.0, GearDown: 1.0), Dt);
            if (sim.AnyGearCollapsed && sim.Telemetry.OnGround)
            {
                onGroundAfterCollapse = true;
            }
        }

        _output.WriteLine(
            $"Spitfire 6.2 m/s collapse settle: collapsed=[{sim.IsGearLegCollapsed(0)},{sim.IsGearLegCollapsed(1)},{sim.IsGearLegCollapsed(2)}] prop={sim.PropellerStruck} z={sim.State.Position.Z:F2}m v={sim.State.VelocityEnu.Length:F2}m/s hp={sim.Health:F1} crashed={sim.Crashed} cause={sim.CrashCause}");

        Assert.True(sim.AnyGearCollapsed, "6.2 m/s slam must collapse gear");
        Assert.True(sim.PropellerStruck, "Settling onto belly after gear collapse must strike propeller");
        Assert.True(sim.EngineFailedAt(0), "Propeller strike must seize engine 0");
        Assert.True(onGroundAfterCollapse, "Belly contacts must support collapsed aircraft on ground");
        Assert.True(sim.State.Position.Z < 1.0,
            $"Collapsed aircraft should rest on belly keel (< 1.0 m), got {sim.State.Position.Z:F2} m");
    }

    [Fact]
    public void Spitfire_SevereCrabbedSideLoad_CollapsesGear()
    {
        AircraftDefinition d = Load("spitfire-mk9");
        Quat tdOrient = Quat.FromHeading(0.0);
        double lowestZ = d.GearLegs.Min(l => tdOrient.Rotate(l.ContactBody).Z);
        var state = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, -lowestZ + 0.02),
            VelocityEnu = new Vec3(22.0, 35.0, -3.5), // ~32 deg crabbed slam
            Orientation = tdOrient,
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };

        var sim = new AircraftSimulator(d, state, FlatGround.Instance);
        sim.SetGearAndFlaps(1.0, 1.0);
        for (int i = 0; i < 240 && !sim.AnyGearCollapsed && !sim.Crashed; i++)
        {
            sim.Step(new Controls(Throttle: 0.0, Flaps: 1.0, GearDown: 1.0), Dt);
        }

        Assert.True(sim.AnyGearCollapsed, "Severe crabbed side-load must collapse gear");
    }

    [Fact]
    public void Spitfire_InvertedTerrainImpact_CrashesFatally()
    {
        AircraftDefinition d = Load("spitfire-mk9");
        Quat inverted = Quat.FromHeading(0.0)
            * Quat.FromAxisAngle(Vec3.UnitX, DeterministicMath.Pi);
        var state = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, 0.4),
            VelocityEnu = new Vec3(0.0, 40.0, -2.0),
            Orientation = inverted,
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };

        var sim = new AircraftSimulator(d, state, FlatGround.Instance);
        sim.SetGearAndFlaps(0.0, 0.0);
        for (int i = 0; i < 240 && !sim.Crashed; i++)
        {
            sim.Step(new Controls(Throttle: 0.0, GearDown: 0.0), Dt);
        }

        Assert.True(sim.Crashed, "Inverted impact above 15 m/s must crash fatally");
        Assert.Equal(CrashCause.Terrain, sim.CrashCause);
        Assert.Equal(0.0, sim.Health, 9);
        Assert.Equal(0.0, sim.State.VelocityEnu.Length, 6);
    }

    [Fact]
    public void ParkedStationaryAircraft_DoesNotSpuriouslyCrash()
    {
        AircraftDefinition d = Load("spitfire-mk9");
        var sim = new AircraftSimulator(d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);
        for (int i = 0; i < 4 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 0.0, GearDown: 1.0, Brake: 1.0), Dt);
        }

        Assert.False(sim.Crashed);
        Assert.False(sim.AnyGearCollapsed);
        Assert.False(sim.PropellerStruck);
        Assert.Equal(d.StructuralHealth, sim.Health, 9);
    }

    [Theory]
    [InlineData("flight")]
    [InlineData("rolling")]
    [InlineData("belly")]
    [InlineData("impact")]
    public void Step_AllocatesZeroBytes_AcrossFlightRollingBellyAndImpact(string mode)
    {
        AircraftDefinition d = Load("spitfire-mk9");

        AircraftSimulator MakeSim(out Controls ctrl)
        {
            switch (mode)
            {
                case "flight":
                    ctrl = new Controls(Throttle: 0.7, GearDown: 0.0);
                    var sFlight = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1000.0, 120.0), FlatGround.Instance);
                    sFlight.SetGearAndFlaps(0.0, 0.0);
                    return sFlight;
                case "rolling":
                    ctrl = new Controls(Throttle: 0.2, GearDown: 1.0, Brake: 0.3);
                    return new AircraftSimulator(d, AircraftState.CreateOnGround(d, 0.0, speedMs: 25.0), FlatGround.Instance);
                case "belly":
                    ctrl = new Controls(Throttle: 0.0, Flaps: 1.0, GearDown: 0.0);
                    var bellyState = new AircraftState
                    {
                        Position = new Vec3(0.0, 0.0, 0.8),
                        VelocityEnu = new Vec3(0.0, 45.0, 0.0),
                        Orientation = Quat.FromHeading(0.0),
                        AngularVelocityBody = Vec3.Zero,
                        MassKg = d.MassKg,
                        FuelKg = d.FuelMassKg,
                    };
                    var sBelly = new AircraftSimulator(d, bellyState, FlatGround.Instance);
                    sBelly.SetGearAndFlaps(0.0, 1.0);
                    return sBelly;
                default:
                    ctrl = new Controls(Throttle: 0.0, GearDown: 0.0);
                    Quat diveQ = Quat.FromHeading(0.0) * Quat.FromAxisAngle(Vec3.UnitY, -30.0 * DeterministicMath.DegToRad);
                    var impactState = new AircraftState
                    {
                        Position = new Vec3(0.0, 0.0, 20.0),
                        VelocityEnu = diveQ.Rotate(new Vec3(120.0, 0.0, 0.0)),
                        Orientation = diveQ,
                        AngularVelocityBody = Vec3.Zero,
                        MassKg = d.MassKg,
                        FuelKg = d.FuelMassKg,
                    };
                    var sImpact = new AircraftSimulator(d, impactState, FlatGround.Instance);
                    sImpact.SetGearAndFlaps(0.0, 0.0);
                    return sImpact;
            }
        }

        // Warm up JIT.
        AircraftSimulator warm = MakeSim(out Controls controls);
        for (int i = 0; i < 1_000; i++)
        {
            warm.Step(controls, Dt);
        }

        AircraftSimulator sim = warm;
        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => sim = MakeSim(out controls),
            body: () =>
            {
                for (int i = 0; i < 600; i++)
                {
                    sim.Step(controls, Dt);
                }
            });

        Assert.Equal(0L, allocated);
        if (mode == "belly")
        {
            Assert.True(sim.PropellerStruck);
        }
        else if (mode == "impact")
        {
            Assert.True(sim.Crashed);
            Assert.Equal(CrashCause.Terrain, sim.CrashCause);
        }
    }

    private sealed class SlopedSteppedCurvedGround : ICurvedGroundSurface
    {
        private const double SlopeTan = 0.02618592156586066; // tan(1.5 deg)

        public double HeightAt(double eastMeters, double northMeters) =>
            GroundElevation(northMeters);

        public GroundContact ContactAt(Vec3 point)
        {
            double z = GroundElevation(point.Y);
            // Simulate a 1 m quantized DEM wall between north = 20 m and 21 m (local tilt ~27 deg)
            // followed by a steady 1.5-degree runway upslope.
            Vec3 normal = point.Y >= 20.0 && point.Y <= 21.0
                ? new Vec3(0.0, -0.45, 0.893).NormalizedOrZero()
                : new Vec3(0.0, -SlopeTan, 1.0).NormalizedOrZero();
            return new GroundContact(new Vec3(point.X, point.Y, z), normal);
        }

        private static double GroundElevation(double northMeters)
        {
            double baseSlope = northMeters * SlopeTan;
            return northMeters >= 20.5 ? baseSlope + 0.25 : baseSlope;
        }
    }

    [Theory]
    [InlineData(35.5, 0.8, 9.5, 0.0)]
    [InlineData(36.0, 1.5, 9.5, 2.0)]
    public void Spitfire_GentleThreePointLandings_ZeroDamageAndNoBounce(
        double speedMs, double sinkRateMs, double pitchDeg, double rollDeg)
    {
        AircraftDefinition d = Load("spitfire-mk9");
        double vy = DeterministicMath.Sqrt(DeterministicMath.Max(1.0, speedMs * speedMs - sinkRateMs * sinkRateMs));
        double tdPitchRad = pitchDeg * DeterministicMath.DegToRad;
        Quat tdOrient = Quat.FromHeading(0.0)
            * Quat.FromAxisAngle(Vec3.UnitY, tdPitchRad)
            * Quat.FromAxisAngle(Vec3.UnitX, rollDeg * DeterministicMath.DegToRad);
        double lowestZ = d.GearLegs.Min(l => tdOrient.Rotate(l.ContactBody).Z);
        var state = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, -lowestZ + 0.02),
            VelocityEnu = new Vec3(0.0, vy, -sinkRateMs),
            Orientation = tdOrient,
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };

        double cmAtTd = AeroModel.PitchMomentCoefficient(d, tdPitchRad, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0);
        double flareElev = DeterministicMath.Clamp(-cmAtTd / d.CmElevatorPerRad, 0.0, 0.65);

        var sim = new AircraftSimulator(d, state, FlatGround.Instance);
        sim.SetGearAndFlaps(1.0, 1.0);
        bool touched = false;
        double maxReboundZ = 0.0;
        for (int i = 0; i < 4 * 240; i++)
        {
            Vec3 fwd = sim.State.Orientation.Rotate(Vec3.UnitX);
            Vec3 right = sim.State.Orientation.Rotate(Vec3.UnitY);
            double headingRad = DeterministicMath.Atan2(fwd.X, fwd.Y);
            double bankRad = DeterministicMath.Asin(DeterministicMath.Clamp(right.Z, -1.0, 1.0));
            double p = sim.State.AngularVelocityBody.X;
            double r = sim.State.AngularVelocityBody.Z;
            double aileron = DeterministicMath.Clamp(bankRad * 2.5 - p * 0.5, -0.35, 0.35);
            double rudder = DeterministicMath.Clamp(-headingRad * 3.0 - r * 1.5, -0.6, 0.6);

            sim.Step(new Controls(
                Elevator: flareElev, Aileron: aileron, Rudder: rudder,
                Throttle: 0.0, Flaps: 1.0, GearDown: 1.0), Dt);
            if (sim.Telemetry.OnGround)
            {
                touched = true;
            }
            else if (touched)
            {
                double minClearance = double.MaxValue;
                for (int leg = 0; leg < d.GearLegs.Length; leg++)
                {
                    double z = (sim.State.Position + sim.State.Orientation.Rotate(d.GearLegs[leg].ContactBody)).Z;
                    if (z < minClearance)
                    {
                        minClearance = z;
                    }
                }
                if (minClearance > maxReboundZ)
                {
                    maxReboundZ = minClearance;
                }
            }
        }

        Assert.True(touched, "Gentle landing must make gear contact");
        Assert.False(sim.Crashed);
        Assert.False(sim.AnyGearCollapsed);
        Assert.False(sim.PropellerStruck);
        Assert.Equal(d.StructuralHealth, sim.Health, 9);
        Assert.True(maxReboundZ < 0.15,
            $"Gentle landing ({speedMs} m/s, {sinkRateMs} m/s sink) bounced {maxReboundZ:F3} m");
    }

    [Fact]
    public void Spitfire_GentleLanding_OnSlopedAndSteppedCurvedSurface_ZeroDamageAndNoBounce()
    {
        AircraftDefinition d = Load("spitfire-mk9");
        var surface = new SlopedSteppedCurvedGround();
        const double speedMs = 35.5;
        const double sinkRateMs = 0.8;
        double tdPitchRad = 9.5 * DeterministicMath.DegToRad;
        Quat tdOrient = Quat.FromHeading(0.0)
            * Quat.FromAxisAngle(Vec3.UnitY, tdPitchRad);
        double lowestZ = d.GearLegs.Min(l => tdOrient.Rotate(l.ContactBody).Z);
        var state = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, -lowestZ + 0.02),
            VelocityEnu = new Vec3(0.0, speedMs, -sinkRateMs),
            Orientation = tdOrient,
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };

        double cmAtTd = AeroModel.PitchMomentCoefficient(d, tdPitchRad, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0);
        double flareElev = DeterministicMath.Clamp(-cmAtTd / d.CmElevatorPerRad, 0.0, 0.65);

        var sim = new AircraftSimulator(d, state, surface);
        sim.SetGearAndFlaps(1.0, 1.0);
        bool touched = false;
        double maxClearanceAfterTouchM = 0.0;
        for (int i = 0; i < 3 * 240; i++)
        {
            Vec3 fwd = sim.State.Orientation.Rotate(Vec3.UnitX);
            Vec3 right = sim.State.Orientation.Rotate(Vec3.UnitY);
            double headingRad = DeterministicMath.Atan2(fwd.X, fwd.Y);
            double bankRad = DeterministicMath.Asin(DeterministicMath.Clamp(right.Z, -1.0, 1.0));
            double p = sim.State.AngularVelocityBody.X;
            double r = sim.State.AngularVelocityBody.Z;
            double aileron = DeterministicMath.Clamp(bankRad * 2.5 - p * 0.5, -0.35, 0.35);
            double rudder = DeterministicMath.Clamp(-headingRad * 3.0 - r * 1.5, -0.6, 0.6);

            sim.Step(new Controls(
                Elevator: flareElev, Aileron: aileron, Rudder: rudder,
                Throttle: 0.0, Flaps: 1.0, GearDown: 1.0), Dt);
            if (sim.Telemetry.OnGround)
            {
                touched = true;
            }
            else if (touched)
            {
                double minClearance = double.MaxValue;
                for (int leg = 0; leg < d.GearLegs.Length; leg++)
                {
                    Vec3 wp = sim.State.Position + sim.State.Orientation.Rotate(d.GearLegs[leg].ContactBody);
                    double clearance = wp.Z - surface.HeightAt(wp.X, wp.Y);
                    if (clearance < minClearance)
                    {
                        minClearance = clearance;
                    }
                }
                if (minClearance > maxClearanceAfterTouchM)
                {
                    maxClearanceAfterTouchM = minClearance;
                }
            }
        }

        Assert.True(touched, "Spitfire must touch down on curved sloped/stepped surface");
        Assert.False(sim.Crashed);
        Assert.False(sim.AnyGearCollapsed);
        Assert.False(sim.PropellerStruck);
        Assert.Equal(d.StructuralHealth, sim.Health, 9);
        Assert.True(maxClearanceAfterTouchM < 0.25,
            $"DEM step/slope launched aircraft {maxClearanceAfterTouchM:F3} m above strip");
    }

    [Fact]
    public void Spitfire_FullFlaps_ProduceRealisticSplitFlapDragAndDeceleration()
    {
        AircraftDefinition d = Load("spitfire-mk9");
        double qbar = 0.5 * Isa.SeaLevelDensityKgM3 * 52.0 * 52.0;
        double clTarget = (d.MassKg * Isa.Gravity) / (qbar * d.WingAreaM2);
        double alphaApprox = (clTarget - d.Cl0 - d.ClFlapsPerUnit) / d.ClAlphaPerRad;

        double cdCleanFlapsUp = AeroModel.DragCoefficient(d, alphaApprox, 0.0, flaps: 0.0, gear: 1.0, radiator: 0.5);
        double cdFullFlaps = AeroModel.DragCoefficient(d, alphaApprox, 0.0, flaps: 1.0, gear: 1.0, radiator: 0.5);
        double clFullFlaps = AeroModel.LiftCoefficient(d, alphaApprox, 0.0, flaps: 1.0);
        double ldRatio = clFullFlaps / cdFullFlaps;
        double flapDragDelta = cdFullFlaps - cdCleanFlapsUp;

        _output.WriteLine(
            $"Spitfire 52 m/s gear down: CD(0%)={cdCleanFlapsUp:F4} CD(100%)={cdFullFlaps:F4} delta={flapDragDelta:F4} L/D={ldRatio:F2}:1");

        Assert.True(flapDragDelta >= 0.095, $"Expected split-flap drag delta >= 0.095, got {flapDragDelta:F4}");
        Assert.InRange(ldRatio, 4.5, 5.8);

        static (double EndSpeedMs, double EnergyDropJPerKg, double HeightLossM) RunPowerOffApproachCut(AircraftDefinition def, double flaps)
        {
            var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 500.0, 58.0), FlatGround.Instance);
            AirborneTrimResult trim = AirborneSpawnTrimmer.SolveAndSettle(
                sim, headingRad: 0.0, speedMs: 58.0, flightPathAngleRad: -0.066, gearDown: 1.0, flaps: flaps);
            // Airframe drag only: the braking of a throttled propeller has its own tests (spec 0070).
            sim.SetEngineFeathered(0, true);
            double initialEnergy = 0.5 * 58.0 * 58.0 + Isa.Gravity * 500.0;
            for (int i = 0; i < 10 * 240; i++)
            {
                sim.Step(new Controls(
                    Throttle: 0.0,
                    Flaps: flaps,
                    GearDown: 1.0,
                    TrimElevator: trim.TrimElevator,
                    TrimAileron: trim.TrimAileron,
                    TrimRudder: trim.TrimRudder), Dt);
            }
            double finalSpeed = sim.Telemetry.SpeedMs;
            double finalEnergy = 0.5 * finalSpeed * finalSpeed + Isa.Gravity * sim.State.Position.Z;
            return (finalSpeed, initialEnergy - finalEnergy, 500.0 - sim.State.Position.Z);
        }

        var (vNoFlaps, energyDropNoFlaps, heightLossNoFlaps) = RunPowerOffApproachCut(d, flaps: 0.0);
        var (vFullFlaps, energyDropFullFlaps, heightLossFullFlaps) = RunPowerOffApproachCut(d, flaps: 1.0);

        _output.WriteLine(
            $"Spitfire 10 s power-off approach from 58 m/s: flaps=0% -> v={vNoFlaps:F1} m/s dE={energyDropNoFlaps:F0} J/kg dh={heightLossNoFlaps:F1} m, flaps=100% -> v={vFullFlaps:F1} m/s dE={energyDropFullFlaps:F0} J/kg dh={heightLossFullFlaps:F1} m");
        Assert.True(energyDropFullFlaps > energyDropNoFlaps * 1.65,
            $"Expected full split flaps to dissipate >1.65x specific energy of flaps-up (full={energyDropFullFlaps:F0} J/kg, zero={energyDropNoFlaps:F0} J/kg)");
        // Trim held hands-off: a speed-stable aircraft returns toward its trim airspeed after the power
        // cut (ADR-0018 inertial dynamics), so the extra split-flap drag shows up as a steeper glide —
        // more height lost at a similar speed — not as a lower speed.
        Assert.True(heightLossFullFlaps > heightLossNoFlaps * 1.5,
            $"Expected full split flaps to steepen the power-off glide (>1.5x height loss): full={heightLossFullFlaps:F1} m, zero={heightLossNoFlaps:F1} m");
        Assert.True(vFullFlaps <= vNoFlaps + 1.0,
            $"Full split flaps must not leave the approach faster than flaps-up (full={vFullFlaps:F1} m/s, zero={vNoFlaps:F1} m/s)");
    }
}
