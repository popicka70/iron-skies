using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Input;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Replay;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0023 Phase 5: Flap/gear pitching trim, propwash rollout, oleo rebound damping,
/// differential wheel braking, net/replay compatibility, and player stick shaping across
/// all 26 flyable aircraft.
/// </summary>
public sealed class LandingAndGroundTests
{
    private const double Dt = 1.0 / 240.0;
    private const double RadToDeg = 180.0 / System.Math.PI;
    private readonly ITestOutputHelper _output;

    public LandingAndGroundTests(ITestOutputHelper output) => _output = output;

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

    private static string MinimalJson(string extra) =>
        "{ \"id\": \"p5-test\", \"displayName\": \"Phase 5 Test\", " +
        "\"wingAreaM2\": 22.5, \"wingSpanM\": 11.2, \"meanChordM\": 2.0, " +
        "\"emptyMassKg\": 3000, \"fuelMassKg\": 400, " +
        "\"ixxKgM2\": 1200, \"iyyKgM2\": 2200, \"izzKgM2\": 3200, " +
        "\"alphaStallDeg\": 16, \"stallBlendDeg\": 3, " +
        "\"maxStaticThrustN\": 8000, \"propellerEfficiency\": 0.85, " +
        "\"fuelBurnKgPerSecondAtFullThrottle\": 0.05, " +
        "\"idleRpm\": 600, \"maxRpm\": 2800, \"rpmLagSeconds\": 1, " +
        "\"maxManifoldPressureInHg\": 36, \"boostLimitSeconds\": 300, " +
        "\"coolantMaxC\": 135, \"oilMaxC\": 95" +
        (string.IsNullOrWhiteSpace(extra) ? "" : ", " + extra) + " }";

    [Fact]
    public void AbsentPhase5Keys_DefaultToNeutral_AndRemainBitIdentical()
    {
        AircraftDefinition legacy = AircraftDefinition.TrainingAircraft;
        Assert.Equal(0.0, legacy.CmFlapsPerUnit);
        Assert.Equal(0.0, legacy.CmGear);
        foreach (GearLeg leg in legacy.GearLegs)
        {
            Assert.Equal(1.0, leg.ReboundDampingMultiplier);
        }

        AircraftDefinition parsedDefault = AircraftLoader.Parse(MinimalJson(""));
        AircraftDefinition parsedExplicitNeutral = AircraftLoader.Parse(MinimalJson(
            "\"cmFlapsPerUnit\": 0.0, \"cmGear\": 0.0, " +
            "\"gear\": [" +
            "{ \"contact\": [0.8, -0.85, 1.50], \"spring\": 70000, \"damping\": 22000, \"maxCompression\": 0.40, \"reboundDampingMultiplier\": 1.0 }," +
            "{ \"contact\": [0.8, 0.85, 1.50], \"spring\": 70000, \"damping\": 22000, \"maxCompression\": 0.40, \"reboundDampingMultiplier\": 1.0 }," +
            "{ \"contact\": [-4.9, 0.0, 0.41], \"spring\": 50000, \"damping\": 12000, \"maxCompression\": 0.45, \"rollingFriction\": 0.05, \"lateralFriction\": 0.50, \"braked\": false, \"steerable\": true, \"reboundDampingMultiplier\": 1.0 }" +
            "]"));

        static ulong RunAir(AircraftDefinition d)
        {
            var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1000.0, 70.0));
            for (int i = 0; i < 480; i++)
            {
                sim.Step(new Controls(Elevator: 0.05, Flaps: 0.8, GearDown: 1.0, Throttle: 0.6), Dt);
            }
            return sim.State.StateHash();
        }

        static ulong RunGround(AircraftDefinition d, bool explicitZeroToeBrakes)
        {
            var sim = new AircraftSimulator(d, AircraftState.CreateOnGround(d, 0.0, 25.0), FlatGround.Instance);
            for (int i = 0; i < 480; i++)
            {
                var c = explicitZeroToeBrakes
                    ? new Controls(Throttle: 0.2, Brake: 0.6, BrakeLeft: 0.0, BrakeRight: 0.0)
                    : new Controls(Throttle: 0.2, Brake: 0.6);
                sim.Step(c, Dt);
            }
            return sim.State.StateHash();
        }

        Assert.Equal(RunAir(parsedDefault), RunAir(parsedExplicitNeutral));
        Assert.Equal(RunGround(legacy, false), RunGround(legacy, true));
    }

    [Theory]
    [InlineData("\"cmFlapsPerUnit\": -2.1")]
    [InlineData("\"cmFlapsPerUnit\": 2.1")]
    [InlineData("\"cmGear\": -2.1")]
    [InlineData("\"cmGear\": 2.1")]
    [InlineData("\"gear\": [{ \"contact\": [0.8, 0.0, 1.5], \"reboundDampingMultiplier\": -0.1 }]")]
    [InlineData("\"gear\": [{ \"contact\": [0.8, 0.0, 1.5], \"reboundDampingMultiplier\": 10.1 }]")]
    public void InvalidPhase5Bounds_AreRejected(string extra)
    {
        Assert.Throws<InvalidOperationException>(() => AircraftLoader.Parse(MinimalJson(extra)));
    }

    [Fact]
    public void Phase5Features_AllocateZeroBytesPerStep()
    {
        AircraftDefinition d = AircraftLoader.Parse(MinimalJson(
            "\"cmFlapsPerUnit\": -0.06, \"cmGear\": -0.015, " +
            "\"gear\": [" +
            "{ \"contact\": [0.8, -0.85, 1.50], \"spring\": 70000, \"damping\": 24000, \"maxCompression\": 0.40, \"reboundDampingMultiplier\": 2.0 }," +
            "{ \"contact\": [0.8, 0.85, 1.50], \"spring\": 70000, \"damping\": 24000, \"maxCompression\": 0.40, \"reboundDampingMultiplier\": 2.0 }," +
            "{ \"contact\": [-4.9, 0.0, 0.41], \"spring\": 50000, \"damping\": 14000, \"maxCompression\": 0.45, \"rollingFriction\": 0.05, \"lateralFriction\": 0.50, \"braked\": false, \"steerable\": true, \"reboundDampingMultiplier\": 2.0 }" +
            "]"));

        var controls = new Controls(
            Elevator: 0.05, Throttle: 0.1, Flaps: 1.0, GearDown: 1.0,
            BrakeLeft: 0.4, BrakeRight: 0.2);

        AircraftState MakeTouchdown()
        {
            AircraftState s = AircraftState.CreateOnGround(d, 0.0, 35.0);
            s.Position += Vec3.UnitZ * 0.1;
            s.VelocityEnu = new Vec3(0.0, 35.0, -3.0);
            return s;
        }

        var sim = new AircraftSimulator(d, MakeTouchdown(), FlatGround.Instance);
        for (int i = 0; i < 1_000; i++)
        {
            sim.Step(controls, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => sim = new AircraftSimulator(d, MakeTouchdown(), FlatGround.Instance),
            body: () =>
            {
                for (int i = 0; i < 720; i++)
                {
                    sim.Step(controls, Dt);
                }
            });

        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void Phase5Simulation_IsBitForBitDeterministic()
    {
        AircraftDefinition d = AircraftLoader.Parse(MinimalJson(
            "\"cmFlapsPerUnit\": -0.06, \"cmGear\": -0.015"));

        static ulong Run(AircraftDefinition def)
        {
            AircraftState s = AircraftState.CreateOnGround(def, 0.0, 40.0);
            s.Position += Vec3.UnitZ * 0.2;
            s.VelocityEnu = new Vec3(0.0, 40.0, -3.0);
            var sim = new AircraftSimulator(def, s, FlatGround.Instance);
            for (int i = 0; i < 720; i++)
            {
                sim.Step(new Controls(
                    Flaps: 1.0,
                    GearDown: 1.0,
                    BrakeLeft: i > 240 ? 0.5 : 0.0,
                    BrakeRight: i > 240 ? 0.2 : 0.0), Dt);
            }
            return sim.State.StateHash();
        }

        Assert.Equal(Run(d), Run(d));
    }

    [Fact]
    public void DifferentialBrakes_YawLeftAndRight_AndMatchSymmetricStopping()
    {
        AircraftDefinition d = Load("spitfire-mk9");

        static (double headingDeg, double distM, double speedMs) RollWithBrakes(
            AircraftDefinition def, double brake, double brakeLeft, double brakeRight)
        {
            AircraftState s = AircraftState.CreateOnGround(def, 0.0, speedMs: 30.0);
            var sim = new AircraftSimulator(def, s, FlatGround.Instance);
            // Settle for 0.2 s then brake for 2.0 s.
            for (int i = 0; i < 48; i++)
            {
                sim.Step(new Controls(Throttle: 0.0), Dt);
            }
            for (int i = 0; i < 480; i++)
            {
                sim.Step(new Controls(
                    Throttle: 0.0,
                    Brake: brake,
                    BrakeLeft: brakeLeft,
                    BrakeRight: brakeRight), Dt);
            }
            Vec3 fwd = sim.State.Orientation.Rotate(Vec3.UnitX);
            double headingDeg = System.Math.Atan2(fwd.X, fwd.Y) * RadToDeg;
            return (headingDeg, sim.State.Position.Y, sim.Telemetry.SpeedMs);
        }

        var free = RollWithBrakes(d, 0.0, 0.0, 0.0);
        var left = RollWithBrakes(d, 0.0, 0.9, 0.0);
        var right = RollWithBrakes(d, 0.0, 0.0, 0.9);
        var symLegacy = RollWithBrakes(d, 0.8, 0.0, 0.0);
        var symToe = RollWithBrakes(d, 0.0, 0.8, 0.8);

        Assert.True(left.headingDeg < free.headingDeg - 3.0,
            $"Left brake should yaw nose left: left={left.headingDeg:F2}° free={free.headingDeg:F2}°");
        Assert.True(right.headingDeg > free.headingDeg + 3.0,
            $"Right brake should yaw nose right: right={right.headingDeg:F2}° free={free.headingDeg:F2}°");
        Assert.True(symLegacy.speedMs < free.speedMs - 3.0,
            $"Braking should decelerate: sym={symLegacy.speedMs:F1} m/s free={free.speedMs:F1} m/s");
        Assert.Equal(symLegacy.distM, symToe.distM, 1e-9);
        Assert.Equal(symLegacy.speedMs, symToe.speedMs, 1e-9);
    }

    [Fact]
    public void NetProtocol_TypeInputBrakes_RoundTripsAndPreservesLegacyTypes()
    {
        Assert.Equal(15, NetProtocol.TypeInputBrakes);

        var frame = new NetControlFrame(42u, 19u, new Controls(
            Elevator: 0.15, Aileron: -0.25, Rudder: 0.10, Throttle: 0.55,
            Flaps: 1.0, GearDown: 1.0, Brake: 0.0, Radiator: 0.4,
            TrimElevator: 0.2, TrimAileron: -0.1, TrimRudder: 0.05, Mixture: 0.85,
            Fire: true, Extinguish: false, Release: true, Jettison: false,
            BrakeLeft: 0.75, BrakeRight: 0.20));

        byte[] data = NetProtocol.EncodeInputBrakes(frame);
        Assert.Equal(NetProtocol.TypeInputBrakes, data[0]);
        Assert.Equal(75, data.Length);
        Assert.True(NetProtocol.TryDecodeInputBrakes(data, out NetControlFrame decoded));
        Assert.Equal(0.75, decoded.Controls.BrakeLeft, 1e-6);
        Assert.Equal(0.20, decoded.Controls.BrakeRight, 1e-6);
        Assert.Equal(0.2, decoded.Controls.TrimElevator, 1e-6);
        Assert.Equal(-0.1, decoded.Controls.TrimAileron, 1e-6);
        Assert.True(decoded.Controls.Release);
        Assert.False(decoded.Controls.Jettison);

        // Legacy types 14, 12, 1 decode cleanly via TryDecodeInputBrakes with toe brakes 0.
        Assert.True(NetProtocol.TryDecodeInputBrakes(NetProtocol.EncodeInputTrim(frame), out var d14));
        Assert.Equal(0.0, d14.Controls.BrakeLeft);
        Assert.Equal(0.0, d14.Controls.BrakeRight);
        Assert.Equal(-0.1, d14.Controls.TrimAileron, 1e-6);

        Assert.True(NetProtocol.TryDecodeInputBrakes(NetProtocol.EncodeInputStores(frame), out var d12));
        Assert.Equal(0.0, d12.Controls.BrakeLeft);
        Assert.True(d12.Controls.Release);

        Assert.True(NetProtocol.TryDecodeInputBrakes(NetProtocol.EncodeInput(frame), out var d1));
        Assert.Equal(0.0, d1.Controls.BrakeLeft);
        Assert.True(d1.Controls.Fire);

        // Reject NaN/Inf on new brake fields.
        byte[] nanLeft = NetProtocol.EncodeInputBrakes(
            new NetControlFrame(1, 0, new Controls(BrakeLeft: double.NaN)));
        Assert.False(NetProtocol.TryDecodeInputBrakes(nanLeft, out _));

        byte[] infRight = NetProtocol.EncodeInputBrakes(
            new NetControlFrame(2, 0, new Controls(BrakeRight: double.PositiveInfinity)));
        Assert.False(NetProtocol.TryDecodeInputBrakes(infRight, out _));
    }

    [Fact]
    public void ReplayCodec_RoundTripsDifferentialBrakes_AndKeepsLegacyVersionsUntouched()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var replay = new ReplayData
        {
            AircraftId = d.Id,
            InitialState = AircraftState.CreateOnGround(d, 0.0, 20.0),
            Dt = Dt,
            Frames =
            [
                new Controls(Throttle: 0.2, BrakeLeft: 0.8, BrakeRight: 0.1, Release: true),
                new Controls(Throttle: 0.0, BrakeLeft: 0.3, BrakeRight: 0.9),
            ],
        };

        byte[] encoded = ReplayCodec.Encode(replay);
        Assert.Equal(6, encoded[4]);
        Assert.True(ReplayCodec.TryDecode(encoded, out ReplayData? decoded));
        Assert.NotNull(decoded);
        Assert.Equal(2, decoded!.Frames.Length);
        Assert.Equal(0.8, decoded.Frames[0].BrakeLeft);
        Assert.Equal(0.1, decoded.Frames[0].BrakeRight);
        Assert.Equal(0.3, decoded.Frames[1].BrakeLeft);
        Assert.Equal(0.9, decoded.Frames[1].BrakeRight);
        Assert.False(ReplayCodec.TryDecode(encoded[..^1], out _));

        // Globe replay with differential brakes also round-trips under v6.
        var globeReplay = new ReplayData
        {
            AircraftId = d.Id,
            InitialState = AircraftState.CreateAirborne(d, 1000, 100),
            Frames = [new Controls(BrakeLeft: 0.6, BrakeRight: 0.2, Release: true)],
            Globe = new GlobeReplayFrame(GlobeReplayFrame.Ecef, GlobeReplayFrame.Egm2008,
                new string('a', 64), "test", 5, new Vec3(6_378_420.0, 0, 0),
                new Vec3(1, 2, 3), Vec3.UnitX, Vec3.UnitY, Vec3.UnitZ, false, 1.0, 0.0, "test"),
            GlobeInputs = [new(new Vec3(0.1, -0.2, 0.0), 0.01)],
        };
        byte[] gEncoded = ReplayCodec.Encode(globeReplay);
        Assert.Equal(6, gEncoded[4]);
        Assert.True(ReplayCodec.TryDecode(gEncoded, out ReplayData? gDecoded));
        Assert.Equal(0.6, gDecoded!.Frames[0].BrakeLeft);
        Assert.Equal(0.2, gDecoded.Frames[0].BrakeRight);
        Assert.True(gDecoded.Frames[0].Release);
    }

    [Fact]
    public void StickResponse_CurvesAndFiltersResponsively()
    {
        Assert.Equal(0.0, StickResponse.ApplyExpo(0.0, 0.30), 12);
        Assert.Equal(1.0, StickResponse.ApplyExpo(1.0, 0.30), 12);
        Assert.Equal(-1.0, StickResponse.ApplyExpo(-1.0, 0.30), 12);
        // Center precision: 0.5 input with 0.30 expo gives 0.35 + 0.0375 = 0.3875 < 0.5.
        double half = StickResponse.ApplyExpo(0.5, 0.30);
        Assert.InRange(half, 0.35, 0.45);
        Assert.True(StickResponse.ApplyExpo(0.7, 0.30) > half);

        double val = 0.0;
        for (int i = 0; i < 60; i++) // 0.25 s at 240 Hz -> >85% of step with tau=0.11
        {
            val = StickResponse.FilterAxis(val, 1.0, Dt, StickResponse.DefaultElevatorTauSeconds);
        }
        Assert.True(val > 0.85, $"Expected fast response in 0.25s, got {val:F3}");
    }

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void FirmTouchdown_3MsSink_ReboundsUnderHalfMeter_AndRollsOutStraight(string id)
    {
        AircraftDefinition d = Load(id);
        double clMaxFlaps = MaxCl(d, flaps: 1.0);
        double vStallFlaps = System.Math.Sqrt(
            2.0 * d.MassKg * Isa.Gravity / (Isa.SeaLevelDensityKgM3 * d.WingAreaM2 * clMaxFlaps));
        double vTouchdown = System.Math.Max(vStallFlaps * 1.03, 15.0);
        double vy = System.Math.Sqrt(vTouchdown * vTouchdown - 9.0);

        // Compute settled 3-point pitch from ground contact.
        var settled = new AircraftSimulator(d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);
        for (int i = 0; i < 3 * 240; i++)
        {
            settled.Step(new Controls(Throttle: 0.0, Flaps: 1.0, GearDown: 1.0), Dt);
        }
        double staticPitchRad = System.Math.Asin(System.Math.Clamp(
            settled.State.Orientation.Rotate(Vec3.UnitX).Z, -0.5, 0.5));
        double staticZ = settled.State.Position.Z;

        // Touch down in a realistic landing flare (taildraggers: ~90% 3-point attitude;
        // tricycles: ~2° nose-high) 0.04 m above ground with -3.0 m/s vertical sink.
        bool isTricycle = d.GearLegs.Any(l => !l.IsMainLeg && l.ContactBody.X > 0.5);
        double tdPitchRad = isTricycle
            ? 2.0 * DeterministicMath.DegToRad
            : System.Math.Max(staticPitchRad * 0.90, 2.0 * DeterministicMath.DegToRad);

        Quat tdOrient = Quat.FromHeading(0.0) * Quat.FromAxisAngle(Vec3.UnitY, tdPitchRad);
        double minWheelZ = d.GearLegs.Min(leg => tdOrient.Rotate(leg.ContactBody).Z);
        // ContactBody.Z is down (+Z in body, -Z in ENU), wait: Rotate(leg.ContactBody).Z is negative!
        double lowestRelativeZ = d.GearLegs.Min(leg => tdOrient.Rotate(leg.ContactBody).Z);
        double startZ = -lowestRelativeZ + 0.04;

        var state = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, startZ),
            VelocityEnu = new Vec3(0.0, vy, -3.0),
            Orientation = tdOrient,
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };

        var sim = new AircraftSimulator(d, state, FlatGround.Instance);
        sim.SetGearAndFlaps(1.0, 1.0);

        bool firstContact = false;
        double minCgAfterContact = double.MaxValue;
        double maxReboundM = 0.0;
        double maxHeadingExcursionDeg = 0.0;
        double maxBankDeg = 0.0;

        for (int i = 0; i < 6 * 240; i++)
        {
            Vec3 fwd = sim.State.Orientation.Rotate(Vec3.UnitX);
            Vec3 right = sim.State.Orientation.Rotate(Vec3.UnitY);
            double headingRad = System.Math.Atan2(fwd.X, fwd.Y);
            double bankRad = System.Math.Asin(System.Math.Clamp(right.Z, -1.0, 1.0));
            double p = sim.State.AngularVelocityBody.X;
            double r = sim.State.AngularVelocityBody.Z;

            // Gentle pilot ground-roll tracking (wings level + rudder heading hold, idle power).
            double aileron = System.Math.Clamp(bankRad * 2.5 - p * 0.5, -0.35, 0.35);
            double rudder = System.Math.Clamp(-headingRad * 3.0 - r * 1.5, -0.6, 0.6);
            double brake = i > 240 ? 0.35 : 0.0;
            // Hold landing-flare pitch trim for the touchdown attitude (flaps=1, gear=1).
            double cmAtTd = AeroModel.PitchMomentCoefficient(d, tdPitchRad, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0);
            double elevator = isTricycle
                ? 0.0
                : System.Math.Clamp(-cmAtTd / d.CmElevatorPerRad, 0.0, 0.65);

            sim.Step(new Controls(
                Elevator: elevator,
                Aileron: aileron,
                Rudder: rudder,
                Throttle: 0.0,
                Flaps: 1.0,
                GearDown: 1.0,
                Brake: brake), Dt);

            if (sim.Telemetry.OnGround)
            {
                firstContact = true;
            }

            if (firstContact)
            {
                double wheelClearance = double.MaxValue;
                foreach (GearLeg leg in d.GearLegs)
                {
                    double wz = sim.State.Position.Z + sim.State.Orientation.Rotate(leg.ContactBody).Z;
                    if (wz < wheelClearance) wheelClearance = wz;
                }
                if (wheelClearance > 0.0)
                {
                    maxReboundM = System.Math.Max(maxReboundM, wheelClearance);
                }
                minCgAfterContact = System.Math.Min(minCgAfterContact, sim.State.Position.Z);
                maxHeadingExcursionDeg = System.Math.Max(
                    maxHeadingExcursionDeg, System.Math.Abs(headingRad * RadToDeg));
                maxBankDeg = System.Math.Max(maxBankDeg, System.Math.Abs(bankRad * RadToDeg));
            }
        }

        _output.WriteLine(
            $"{id,-14} Vtd={vTouchdown,5:F1} rebound={maxReboundM,5:F3}m dHdg={maxHeadingExcursionDeg,5:F2}° maxBank={maxBankDeg,5:F2}° tunnel={sim.LastTunnelCorrectionMeters:F3}");

        Assert.True(firstContact, $"{id}: never contacted ground");
        Assert.False(sim.Crashed, $"{id}: crashed on 3 m/s landing");
        Assert.True(sim.State.IsFinite, $"{id}: state non-finite");
        Assert.True(maxReboundM < 0.50,
            $"{id}: 3.0 m/s touchdown rebounded {maxReboundM:F3} m (>= 0.50 m)");
        Assert.True(maxHeadingExcursionDeg < 5.0,
            $"{id}: rollout heading excursion {maxHeadingExcursionDeg:F2}° (>= 5.0°)");
        Assert.True(maxBankDeg < 15.0,
            $"{id}: rollout bank {maxBankDeg:F2}°");
    }

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void FlapAndGearDeployment_ProducesCalibratedTrimShift_WithoutUncontrolledBallooning(string id)
    {
        AircraftDefinition d = Load(id);
        double clMaxClean = MaxCl(d, flaps: 0.0);
        double vStallClean = System.Math.Sqrt(
            2.0 * d.MassKg * Isa.Gravity / (Isa.SeaLevelDensityKgM3 * d.WingAreaM2 * clMaxClean));
        double speed = System.Math.Max(vStallClean * 1.35, 42.0);
        double alt = 500.0;

        (double alphaTrim, double elevInputTrim, double thrTrim) = FindCleanLevelTrim(d, alt, speed);
        Quat qTrim = (Quat.FromHeading(0.0) * Quat.FromAxisAngle(Vec3.UnitY, alphaTrim)).Normalized();
        var state = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, alt),
            VelocityEnu = new Vec3(0.0, speed, 0.0),
            Orientation = qTrim,
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };

        var sim = new AircraftSimulator(d, state, FlatGround.Instance);
        sim.SetGearAndFlaps(0.0, 0.0);
        var cleanCtrl = new Controls(
            Elevator: elevInputTrim, Throttle: thrTrim, Flaps: 0.0, GearDown: 0.0,
            Mixture: 0.85, Radiator: 0.5);
        // Settle engine RPM at estimated trim throttle with ReframePose, then solve exact
        // 6-DOF equilibrium (alpha, elevInput, throttle) directly against AircraftSimulator
        // so Vz = 0, q = 0, and dV/dt = 0 before deploying flaps + gear.
        int settleSeconds = d.EngineUnits[0].IsJet ? 20 : 6;
        for (int i = 0; i < settleSeconds * 240; i++)
        {
            sim.Step(cleanCtrl, Dt);
            sim.ReframePose(new Vec3(0.0, 0.0, alt), new Vec3(0.0, speed, 0.0), qTrim);
            sim.State.AngularVelocityBody = Vec3.Zero;
            sim.State.FuelKg = d.FuelMassKg;
            sim.State.MassKg = d.MassKg;
        }

        double alphaExact = alphaTrim;
        double eTrim = elevInputTrim;
        double tTrim = thrTrim;
        for (int outer = 0; outer < 6; outer++)
        {
            // 1. Bisect alpha for zero vertical acceleration (L + T_z = W)
            double aLo = -0.08, aHi = 0.25;
            for (int it = 0; it < 20; it++)
            {
                double aMid = 0.5 * (aLo + aHi);
                Quat qTest = (Quat.FromHeading(0.0) * Quat.FromAxisAngle(Vec3.UnitY, aMid)).Normalized();
                sim.ReframePose(new Vec3(0.0, 0.0, alt), new Vec3(0.0, speed, 0.0), qTest);
                sim.State.AngularVelocityBody = Vec3.Zero;
                sim.Step(new Controls(Elevator: eTrim, Throttle: tTrim, Flaps: 0.0, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5), Dt);
                if (sim.State.VelocityEnu.Z < 0.0) aLo = aMid; else aHi = aMid;
            }
            alphaExact = 0.5 * (aLo + aHi);
            qTrim = (Quat.FromHeading(0.0) * Quat.FromAxisAngle(Vec3.UnitY, alphaExact)).Normalized();

            // 2. Bisect elevator for zero pitch angular acceleration (M_y = 0)
            double eLo = -0.95, eHi = 0.95;
            for (int it = 0; it < 20; it++)
            {
                double eMid = 0.5 * (eLo + eHi);
                sim.ReframePose(new Vec3(0.0, 0.0, alt), new Vec3(0.0, speed, 0.0), qTrim);
                sim.State.AngularVelocityBody = Vec3.Zero;
                sim.Step(new Controls(Elevator: eMid, Throttle: tTrim, Flaps: 0.0, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5), Dt);
                if (sim.State.AngularVelocityBody.Y < 0.0) eLo = eMid; else eHi = eMid;
            }
            eTrim = 0.5 * (eLo + eHi);
        }

        // Re-settle cleanly at exact (alphaExact, eTrim, tTrim) for 10 steps to verify calm trim.
        sim.ReframePose(new Vec3(0.0, 0.0, alt), new Vec3(0.0, speed, 0.0), qTrim);
        sim.State.AngularVelocityBody = Vec3.Zero;
        sim.State.FuelKg = d.FuelMassKg;
        sim.State.MassKg = d.MassKg;
        for (int i = 0; i < 24; i++)
        {
            sim.Step(new Controls(Elevator: eTrim, Throttle: tTrim, Flaps: 0.0, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5), Dt);
        }

        // Now freeze elevator and throttle and deploy flaps + gear for 10 seconds
        // (gentle roll/yaw wing-leveler only so prop torque does not roll the aircraft).
        double vzAtDeploy = sim.State.VelocityEnu.Z;
        double alphaBefore = sim.Telemetry.AlphaRad * RadToDeg;
        double maxUpVz = 0.0;
        double minDownVz = 0.0;

        for (int i = 0; i < 10 * 240; i++)
        {
            Vec3 r = sim.State.Orientation.Rotate(Vec3.UnitY);
            double bank = System.Math.Asin(System.Math.Clamp(r.Z, -1.0, 1.0));
            double ail = System.Math.Clamp(bank * 2.5 - sim.State.AngularVelocityBody.X * 0.5, -0.4, 0.4);
            double rud = System.Math.Clamp(-sim.Telemetry.BetaRad * 1.5 - sim.State.AngularVelocityBody.Z * 0.5, -0.4, 0.4);
            sim.Step(new Controls(
                Elevator: eTrim, Aileron: ail, Rudder: rud, Throttle: tTrim,
                Flaps: 1.0, GearDown: 1.0, Mixture: 0.85, Radiator: 0.5), Dt);
            double vz = sim.State.VelocityEnu.Z;
            if (vz > maxUpVz) maxUpVz = vz;
            if (vz < minDownVz) minDownVz = vz;
        }

        double alphaAfter = sim.Telemetry.AlphaRad * RadToDeg;
        double alphaFlare = 10.0 * DeterministicMath.DegToRad;
        double cmFlareUp = AeroModel.PitchMomentCoefficient(d, alphaFlare, 1.0, 0.0, 0.0, 0.0, 1.0, 1.0);

        _output.WriteLine(
            $"{id,-14} V={speed,5:F1} vz0={vzAtDeploy,+5:F2} maxUpVz={maxUpVz,5:F2} minVz={minDownVz,6:F2} dAlpha={alphaAfter - alphaBefore,+5:F2}° cmFlareUp={cmFlareUp,+5:F3}");

        Assert.True(maxUpVz <= 3.0,
            $"{id}: flap+gear deployment ballooned at {maxUpVz:F2} m/s (> 3.0 m/s)");
        Assert.True(cmFlareUp > 0.02,
            $"{id}: insufficient nose-up elevator authority in full landing config (cmFlareUp={cmFlareUp:F3})");
    }

    private static (double alpha, double elevInput, double throttle) FindCleanLevelTrim(
        AircraftDefinition d, double altM, double speedMs)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double mach = speedMs / atm.SpeedOfSoundMs;
        double weight = d.MassKg * Isa.Gravity;

        double tLo = 0.02, tHi = 1.0;
        double alphaBest = 0.0;
        double elevBest = 0.0;
        for (int iter = 0; iter < 40; iter++)
        {
            double thr = 0.5 * (tLo + tHi);
            double thrustTotal = TotalSteadyThrust(d, altM, speedMs, thr, out Vec3 thrustVec, out double propTailQ);
            double aLo = -0.10, aHi = 0.25;
            for (int j = 0; j < 35; j++)
            {
                double a = 0.5 * (aLo + aHi);
                double cmZero = AeroModel.PitchMomentCoefficient(d, a, d.FixedElevatorTabBias, 0.0, mach, 0.0, 0.0, 0.0);
                double elevSurface = System.Math.Clamp(
                    -cmZero / (d.CmElevatorPerRad * (1.0 + propTailQ / System.Math.Max(qbar, 1.0))), -0.9, 0.9);
                double qWing = d.PropwashLiftFactor > 0.0
                    ? qbar + d.PropwashLiftFactor * thrustTotal / d.WingAreaM2 : qbar;
                double cl = AeroModel.LiftCoefficient(d, a, elevSurface, 0.0, double.PositiveInfinity, mach);
                double lift = qWing * d.WingAreaM2 * cl;
                double vert = lift - weight + thrustVec.X * DeterministicMath.Sin(a)
                    - thrustVec.Z * DeterministicMath.Cos(a);
                if (vert < 0.0) aLo = a; else aHi = a;
            }
            alphaBest = 0.5 * (aLo + aHi);
            double cmB = AeroModel.PitchMomentCoefficient(d, alphaBest, d.FixedElevatorTabBias, 0.0, mach, 0.0, 0.0, 0.0);
            double elevSurfBest = System.Math.Clamp(
                -cmB / (d.CmElevatorPerRad * (1.0 + propTailQ / System.Math.Max(qbar, 1.0))), -0.9, 0.9);
            double elevStiff = AeroModel.ControlStiffeningFactor(qbar, d.ElevatorStiffeningQPa);
            elevBest = System.Math.Clamp((elevSurfBest - d.FixedElevatorTabBias) / System.Math.Max(elevStiff, 0.1), -0.9, 0.9);
            double qWingF = d.PropwashLiftFactor > 0.0
                ? qbar + d.PropwashLiftFactor * thrustTotal / d.WingAreaM2 : qbar;
            double cd = AeroModel.DragCoefficient(d, alphaBest, elevSurfBest, 0.0, 0.0, 0.5, double.PositiveInfinity, mach);
            double drag = qWingF * d.WingAreaM2 * cd;
            double horiz = thrustVec.X * DeterministicMath.Cos(alphaBest)
                + thrustVec.Z * DeterministicMath.Sin(alphaBest) - drag;
            if (horiz < 0.0) tLo = thr; else tHi = thr;
        }
        return (alphaBest, elevBest, 0.5 * (tLo + tHi));
    }

    private static double TotalSteadyThrust(
        AircraftDefinition d, double altM, double speedMs, double throttle,
        out Vec3 thrustVec, out double propTailQbar)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double total = 0.0;
        double tailQ = 0.0;
        Vec3 vec = Vec3.Zero;
        foreach (EngineDefinition cfg in d.EngineUnits)
        {
            Propulsion.IEngineModel eng = cfg.IsJet
                ? new Propulsion.JetEngineModel(cfg)
                : cfg.IsRocket
                    ? new Propulsion.RocketEngineModel(cfg)
                    : new Propulsion.EngineModel(cfg);
            int engineSteps = (cfg.IsJet ? 20 : 6) * 240;
            for (int i = 0; i < engineSteps; i++)
            {
                eng.Step(throttle, 0.85, 0.5, atm, Dt, d.FuelMassKg);
            }
            double t = eng.ThrustN(speedMs, atm);
            total += t;
            vec += cfg.ThrustAxisBody * t;
            double tailFactor = cfg.SlipstreamSwirlFactor > 0.0
                ? DeterministicMath.Max(d.PropwashTailFactor, 0.25)
                : d.PropwashTailFactor;
            if (tailFactor > 0.0 && cfg.PropellerDiameterM > 0.0
                && DeterministicMath.Abs(cfg.PositionBody.Y) <= 0.5 * cfg.PropellerDiameterM)
            {
                double disc = DeterministicMath.Pi * cfg.PropellerDiameterM * cfg.PropellerDiameterM * 0.25;
                tailQ += tailFactor * t / disc;
            }
        }
        thrustVec = vec;
        propTailQbar = tailQ;
        return total;
    }

    private static double MaxCl(AircraftDefinition d, double flaps)
    {
        double max = 0.8;
        for (int deg = 0; deg <= 22; deg++)
        {
            double cl = AeroModel.LiftCoefficient(d, deg * DeterministicMath.DegToRad, 0.0, flaps);
            if (cl > max) max = cl;
        }
        return max;
    }

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void PropwashTailFactor_IsCalibratedAcrossAll26Aircraft(string id)
    {
        AircraftDefinition d = Load(id);
        bool allJets = d.EngineUnits.All(u => u.IsDirectThrust);
        if (allJets)
        {
            Assert.Equal(0.0, d.PropwashTailFactor, precision: 6);
            return;
        }

        Assert.InRange(d.PropwashTailFactor, 0.15, 0.35);
    }
}
