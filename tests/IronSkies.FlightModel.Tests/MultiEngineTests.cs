using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Replay;

namespace IronSkies.FlightModel.Tests;

public sealed class MultiEngineTests
{
    private const double Dt = 1.0 / 240.0;

    private static string AircraftPath(string id) =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", id);

    // --- absent engines = today -------------------------------------------------

    // Hashes re-recorded for Spec 0133 (flapped induced-drag & Oswald fix; flapless po2 unchanged).
    // Spec 0156 & Spec 0157: all 23 aero-intact trajectories stay bit-identical; po2 (130 m/s = 2.02*V_ne)
    // triggers overspeed flutter & structural breakup and exercises Spec 0156/0157 damaged aero, controls & CoG shift.
    [Theory]
    [InlineData("hurricane-mk2b", 0x4B28F0BE7EA802E5UL)]
    [InlineData("yak9", 0x2FA4BC229F1D62B2UL)]
    [InlineData("yak1", 0xD2298A233BEC2AA6UL)]
    [InlineData("spitfire-mk2a", 0x33DF2D83A42F6483UL)]
    [InlineData("spitfire-mk9", 0x41F1F3AAA5E61F42UL)]
    [InlineData("bf109-f2", 0xBCAD2D7E36A1E8EDUL)]
    [InlineData("bf109-g6", 0x69ABE4C921C3F60BUL)]
    [InlineData("bf109-k4", 0x2C26FFF4B7BC7EC3UL)]
    [InlineData("p51d-25", 0x5F940B827156346BUL)]
    [InlineData("fw190-a8", 0xA781763BC00AA69CUL)]
    [InlineData("p47b", 0x01A529C5243F7208UL)]
    [InlineData("p47d-25", 0x451EE7AD3AC34C82UL)]
    [InlineData("typhoon-1b", 0xBA13BBA988DB92D5UL)]
    [InlineData("tempest-v", 0x157EA8A0AFBA7CE3UL)]
    [InlineData("spitfire-mk14", 0x961731D0C9634C9AUL)]
    [InlineData("fw190-d9", 0x2960D22870F2A648UL)]
    [InlineData("la5fn", 0x1E454F8E3DC1B790UL)]
    [InlineData("la7", 0x7275105A9C24E063UL)]
    [InlineData("p39q", 0xAC093820C5410DBBUL)]
    [InlineData("yak3", 0xE1C03A60590E25CDUL)]
    [InlineData("i16", 0x2424B94F5CB204B9UL)]
    [InlineData("il2m3", 0x4875EE5BBEBEF335UL)]
    [InlineData("ju87d", 0x5B2EB852FC6C74FAUL)]
    [InlineData("po2", 0x593028725E5059C9UL)]
    public void ShippedSingleEngineAircraft_KeepTheRecordedTrajectory(
        string id, ulong expectedHash)
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(AircraftPath(id));
        Assert.Empty(d.Engines);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(expectedHash, RunGoldenTrajectory(d));
    }

    [Fact]
    public void Ju88WithoutEngines_KeepsThePreS1Trajectory()
    {
        // Pre-S1 copy of the Ju 88 data (ship copy is read-only history for this
        // contract; the shipped file now has two engines and a bomber drag table).
        AircraftDefinition legacy = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft-legacy", "ju88-legacy"));

        Assert.Empty(legacy.Engines);
        Assert.Equal(0x82E25384A79F0D83UL, RunGoldenTrajectory(legacy));
    }

    private static ulong RunGoldenTrajectory(AircraftDefinition d)
    {
        var sim = new AircraftSimulator(
            d, AircraftState.CreateAirborne(d, 2000.0, 130.0, 0.3));
        for (int i = 0; i < 10 * 240; i++)
        {
            double t = i * Dt;
            sim.Step(new Controls(
                Elevator: 0.10 * System.Math.Sin(t * 1.7),
                Aileron: 0.05 * System.Math.Cos(t * 0.9),
                Rudder: 0.02 * System.Math.Sin(t * 0.4),
                Throttle: 0.8,
                Flaps: 0.1 * System.Math.Sin(t * 0.2),
                Radiator: 0.5,
                Mixture: 0.85), Dt);
        }

        return sim.State.StateHash();
    }

    // --- loader validation ------------------------------------------------------

    [Fact]
    public void Loader_RejectsEmptyEngineArray()
    {
        string json = MinimalJson("\"engines\": []");
        Assert.Throws<InvalidDataException>(() => AircraftLoader.Parse(json));
    }

    [Fact]
    public void Loader_RejectsBadEnginePosition()
    {
        string json = MinimalJson(
            "\"engines\": [{\"id\": \"l\", \"positionM\": [0, 0]}]");
        Assert.Throws<InvalidDataException>(() => AircraftLoader.Parse(json));
    }

    [Fact]
    public void Loader_RejectsUnknownEngineKey()
    {
        string json = MinimalJson(
            "\"engines\": [{\"id\": \"l\", \"positionM\": [0, 0, 0], \"bogus\": 1}]");
        Assert.ThrowsAny<Exception>(() => AircraftLoader.Parse(json));
    }

    [Fact]
    public void Loader_InheritsUnspecifiedEngineKeys()
    {
        string json = MinimalJson(
            "\"maxRpm\": 2800, \"idleRpm\": 600, \"maxStaticThrustN\": 8000, " +
            "\"propellerEfficiency\": 0.85, " +
            "\"fuelBurnKgPerSecondAtFullThrottle\": 0.05, " +
            "\"rpmLagSeconds\": 1, \"maxManifoldPressureInHg\": 36, " +
            "\"boostLimitSeconds\": 300, \"coolantMaxC\": 135, \"oilMaxC\": 95, " +
            "\"engines\": [{\"id\": \"l\", \"positionM\": [1, -2, 0]}]");
        AircraftDefinition d = AircraftLoader.Parse(json);

        Assert.Equal(1, d.EngineCount);
        Assert.Equal(2800.0, d.EngineUnits[0].MaxRpm);
        Assert.Equal(600.0, d.EngineUnits[0].IdleRpm);
        Assert.Equal(8000.0, d.EngineUnits[0].MaxStaticThrustN);
        Assert.Equal(new Vec3(1.0, -2.0, 0.0), d.EngineUnits[0].PositionBody);
        Assert.Equal(Vec3.UnitX, d.EngineUnits[0].ThrustAxisBody);
        Assert.Equal(EngineRotation.None, d.EngineUnits[0].Rotation);
    }

    private static string MinimalJson(string extra) =>
        "{ \"id\": \"test\", \"displayName\": \"Test\", " +
        "\"wingAreaM2\": 22.5, \"wingSpanM\": 11.2, \"meanChordM\": 2.0, " +
        "\"emptyMassKg\": 3000, \"fuelMassKg\": 400, " +
        "\"ixxKgM2\": 1200, \"iyyKgM2\": 2200, \"izzKgM2\": 3200, " +
        "\"alphaStallDeg\": 16, \"stallBlendDeg\": 3, " +
        extra + " }";

    // --- physics ----------------------------------------------------------------

    [Fact]
    public void LeftEngineOnly_YawsTheNoseRightByTheExpectedMoment()
    {
        AircraftDefinition d = Twin(
            Engine(-2.0, EngineRotation.None), Engine(2.0, EngineRotation.None),
            izz: 100_000.0);
        var sim = new AircraftSimulator(
            d, AircraftState.CreateAirborne(d, 1000.0, 100.0));
        sim.SetEngineThrottle(1, 0.0);
        sim.Step(new Controls(Throttle: 1.0, GearDown: 0.0), Dt);

        // r x F with r = (0,-2,0), F = (50000,0,0) gives Mz = +100000 Nm.
        double expected = 2.0 * 50_000.0 / 100_000.0 * Dt;
        Assert.True(sim.State.AngularVelocityBody.Z > 0.0, "left thrust must yaw right");
        Assert.Equal(expected, sim.State.AngularVelocityBody.Z, expected * 0.05);
    }

    [Fact]
    public void CounterRotatingPair_CancelsTorqueAndYaw()
    {
        AircraftDefinition d = Twin(
            Engine(-2.0, EngineRotation.Clockwise),
            Engine(2.0, EngineRotation.CounterClockwise),
            izz: 100_000.0, ixx: 100_000.0);
        var sim = new AircraftSimulator(
            d, AircraftState.CreateAirborne(d, 1000.0, 100.0));
        sim.Step(new Controls(Throttle: 1.0, GearDown: 0.0), Dt);

        Assert.Equal(0.0, sim.State.AngularVelocityBody.X, 1e-9);
        Assert.Equal(0.0, sim.State.AngularVelocityBody.Z, 1e-9);
    }

    [Fact]
    public void ClockwiseEngine_ReactsWithNegativeRoll()
    {
        AircraftDefinition d = Twin(
            Engine(0.0, EngineRotation.Clockwise), Engine(0.0, EngineRotation.Clockwise),
            izz: 100_000.0, ixx: 100_000.0);
        var sim = new AircraftSimulator(
            d, AircraftState.CreateAirborne(d, 1000.0, 100.0));
        sim.SetEngineThrottle(1, 0.0);
        sim.Step(new Controls(Throttle: 1.0, GearDown: 0.0), Dt);

        Assert.True(sim.State.AngularVelocityBody.X < 0.0,
            $"cw propeller must roll left, got {sim.State.AngularVelocityBody.X}");
    }

    [Fact]
    public void FeatheredEngine_DragsLessThanAWindmillingOne()
    {
        AircraftDefinition d = Twin(
            Engine(-2.0, EngineRotation.None, diameter: 3.4),
            Engine(2.0, EngineRotation.None, diameter: 3.4));

        double windmill = SpeedAfterOneStep(d, feather: false);
        double feathered = SpeedAfterOneStep(d, feather: true);

        Assert.True(feathered > windmill,
            $"feathered {feathered:F5} m/s should be faster than windmilling {windmill:F5}");

        double rho = Isa.Density(1000.0);
        double q = 0.5 * rho * 150.0 * 150.0;
        double area = System.Math.PI * 3.4 * 3.4 * 0.25;
        double expected = q * area * (0.12 - 0.015) * Dt / d.MassKg;
        Assert.InRange(feathered - windmill, expected * 0.75, expected * 1.25);
    }

    private static double SpeedAfterOneStep(AircraftDefinition d, bool feather)
    {
        var sim = new AircraftSimulator(
            d, AircraftState.CreateAirborne(d, 1000.0, 150.0));
        sim.SetEngineFailed(0, true);
        sim.SetEngineFeathered(0, feather);
        sim.Step(new Controls(Throttle: 0.0, GearDown: 0.0, Mixture: 0.85), Dt);
        return sim.State.VelocityEnu.Length;
    }

    [Fact]
    public void FuelBurn_IsTheSumOfTheEngines()
    {
        EngineDefinition one = Engine(-2.0, EngineRotation.None);
        AircraftDefinition single = Twin(one, one, single: true);
        AircraftDefinition twin = Twin(one, Engine(2.0, EngineRotation.None));

        double singleBurn = FuelUsed(single);
        double twinBurn = FuelUsed(twin);

        Assert.Equal(singleBurn * 2.0, twinBurn, singleBurn * 0.01);
    }

    private static double FuelUsed(AircraftDefinition d)
    {
        var sim = new AircraftSimulator(
            d, AircraftState.CreateAirborne(d, 1000.0, 120.0));
        double before = sim.State.FuelKg;
        for (int i = 0; i < 240; i++)
        {
            sim.Step(new Controls(Throttle: 1.0, GearDown: 0.0, Mixture: 0.85), Dt);
        }

        return before - sim.State.FuelKg;
    }

    [Fact]
    public void HitsMapToTheNearestEngine()
    {
        EngineDefinition[] engines =
        {
            Engine(-2.0, EngineRotation.None),
            Engine(2.0, EngineRotation.None),
        };
        var target = new DamageTarget { Static = false };
        target.ConfigureEngines(engines);

        WeaponSystem.ApplyZoneDamage(target, new Vec3(3.0, -2.0, 0.0), 600.0);
        Assert.Equal(1.0, target.EngineDamageByEngine[0], 1e-12);
        Assert.Equal(0.0, target.EngineDamageByEngine[1]);

        WeaponSystem.ApplyZoneDamage(target, new Vec3(3.0, 2.0, 0.0), 300.0);
        Assert.Equal(0.5, target.EngineDamageByEngine[1], 1e-12);
        Assert.Equal(1.0, target.EngineDamage, 1e-12);
    }

    [Fact]
    public void TargetWithoutEnginePositions_KeepsTheLegacyZoneRule()
    {
        var target = new DamageTarget { Static = false };
        WeaponSystem.ApplyZoneDamage(target, new Vec3(3.0, 1.5, 0.0), 300.0);

        Assert.True(target.EngineDamage > 0.0);
        Assert.Empty(target.EngineDamageByEngine);
    }

    [Fact]
    public void TwinStep_DoesNotAllocate()
    {
        AircraftDefinition d = Twin(
            Engine(-2.0, EngineRotation.Clockwise),
            Engine(2.0, EngineRotation.CounterClockwise));
        var sim = new AircraftSimulator(
            d, AircraftState.CreateAirborne(d, 2000.0, 140.0));
        var controls = new Controls(Elevator: 0.05, Throttle: 0.7);

        for (int i = 0; i < 5_000; i++)
        {
            sim.Step(controls, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => sim = new AircraftSimulator(
                d, AircraftState.CreateAirborne(d, 2000.0, 140.0)),
            body: () =>
            {
                for (int i = 0; i < 10_000; i++)
                {
                    sim.Step(controls, Dt);
                }
            });
        Assert.True(allocated == 0, $"twin Step allocated {allocated} bytes");
    }

    // --- net and replay ---------------------------------------------------------

    [Fact]
    public void ReplayV2_RoundTripsPerEngineControls()
    {
        AircraftDefinition d = Twin(
            Engine(-2.0, EngineRotation.Clockwise),
            Engine(2.0, EngineRotation.CounterClockwise));
        var initial = AircraftState.CreateAirborne(d, 1500.0, 110.0, 0.2);
        var start = initial.Clone();
        var sim = new AircraftSimulator(d, initial);
        var frames = new Controls[240];
        var engineFrames = new EngineControlFrame[frames.Length][];

        for (int i = 0; i < frames.Length; i++)
        {
            frames[i] = new Controls(Throttle: 0.9, Elevator: 0.02, GearDown: 0.0,
                Mixture: 0.85);
            bool feather = i >= 120;
            engineFrames[i] = new[]
            {
                new EngineControlFrame(1.0, 0.85, false, false),
                new EngineControlFrame(0.4, 0.85, feather, false),
            };
            ApplyEngineFrame(sim, engineFrames[i]);
            sim.Step(frames[i], Dt);
        }

        var replay = new ReplayData
        {
            AircraftId = d.Id,
            InitialState = start,
            InitialHealth = d.StructuralHealth,
            Dt = Dt,
            Frames = frames,
            EngineFrames = engineFrames,
        };

        byte[] encoded = ReplayCodec.Encode(replay);
        Assert.Equal(4, encoded[4]);
        Assert.True(ReplayCodec.TryDecode(encoded, out ReplayData? decoded));
        Assert.NotNull(decoded);
        Assert.NotNull(decoded!.EngineFrames);
        Assert.Equal(frames.Length, decoded.EngineFrames!.Length);

        var replayer = new AircraftSimulator(d, decoded.InitialState.Clone());
        replayer.Health = decoded.InitialHealth;
        for (int i = 0; i < decoded.Frames.Length; i++)
        {
            ApplyEngineFrame(replayer, decoded.EngineFrames![i]);
            replayer.Step(decoded.Frames[i], decoded.Dt);
        }

        Assert.Equal(sim.State.StateHash(), replayer.State.StateHash());
        Assert.Equal(sim.State.FuelKg, replayer.State.FuelKg, 1e-9);
        Assert.True(replayer.EngineFeatheredAt(1));
    }

    [Fact]
    public void ReplayV3_UsesTheTrimAwareVersion()
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(AircraftPath("spitfire-mk9"));
        var replay = new ReplayData
        {
            AircraftId = d.Id,
            InitialState = AircraftState.CreateAirborne(d, 1000.0, 110.0),
            Dt = Dt,
            Frames = new[] { new Controls(Throttle: 0.6) },
        };

        byte[] encoded = ReplayCodec.Encode(replay);
        Assert.Equal(3, encoded[4]);
        Assert.True(ReplayCodec.TryDecode(encoded, out ReplayData? decoded));
        Assert.NotNull(decoded);
        Assert.Null(decoded!.EngineFrames);
        Assert.Single(decoded.Frames);
    }

    [Fact]
    public void MultiEngineSnapshot_RoundTripsAndLegacyStaysSingle()
    {
        var baseline = new NetSnapshot
        {
            Tick = 10,
            SelfId = 7,
            Anchor = new Vec3(0, 0, 2000),
            Players = new[]
            {
                new NetPlayerState
                {
                    PlayerId = 7,
                    Health = 2400,
                    Position = new Vec3(10, 20, 2000),
                    Orientation = Quat.Identity,
                    Rpm = 2450,
                    EngineRpm = new[] { 2460.0, 2440.0 },
                    EngineDamagePerEngine = new byte[] { 0, 210 },
                    EngineFeathered = new[] { false, true },
                    Flap = 0.0,
                    Gear = 0.0,
                },
            },
        };

        byte[] full = NetProtocol.EncodeSnapshot(baseline);
        Assert.Equal(NetProtocol.TypeSnapshotMulti, full[0]);
        Assert.True(NetProtocol.TryDecodeSnapshot(full, out NetSnapshot decoded));
        Assert.Equal(2, decoded.Players[0].EngineRpm.Length);
        Assert.Equal(2460.0, decoded.Players[0].EngineRpm[0], 0.5);
        Assert.Equal(2440.0, decoded.Players[0].EngineRpm[1], 0.5);
        Assert.Equal(210, decoded.Players[0].EngineDamagePerEngine[1]);
        Assert.True(decoded.Players[0].EngineFeathered[1]);

        var current = new NetSnapshot
        {
            Tick = 11,
            SelfId = 7,
            Anchor = baseline.Anchor,
            Players = new[]
            {
                new NetPlayerState
                {
                    PlayerId = 7,
                    Health = 2400,
                    Position = new Vec3(11, 21, 2000),
                    Orientation = Quat.Identity,
                    Rpm = 2300,
                    EngineRpm = new[] { 2400.0, 2200.0 },
                    EngineDamagePerEngine = new byte[] { 0, 210 },
                    EngineFeathered = new[] { false, true },
                },
            },
        };

        byte[] delta = NetProtocol.EncodeSnapshotDelta(current, baseline);
        Assert.Equal(NetProtocol.TypeSnapshotDeltaMulti, delta[0]);
        Assert.True(NetProtocol.TryDecodeSnapshotDelta(delta, baseline, out NetSnapshot decodedDelta));
        Assert.Equal(2, decodedDelta.Players[0].EngineRpm.Length);
        Assert.Equal(2400.0, decodedDelta.Players[0].EngineRpm[0], 0.5);
        Assert.Equal(2200.0, decodedDelta.Players[0].EngineRpm[1], 0.5);

        var legacy = new NetSnapshot
        {
            Tick = 12,
            SelfId = 1,
            Players = new[]
            {
                new NetPlayerState { PlayerId = 1, Health = 1000.0, Rpm = 2100.0 },
            },
        };
        byte[] legacyBytes = NetProtocol.EncodeSnapshot(legacy);
        Assert.Equal(NetProtocol.TypeSnapshot, legacyBytes[0]);
        Assert.True(NetProtocol.TryDecodeSnapshot(legacyBytes, out NetSnapshot legacyDecoded));
        Assert.Empty(legacyDecoded.Players[0].EngineRpm);
        Assert.Equal(2100.0, legacyDecoded.Players[0].Rpm, 0.5);
    }

    private static void ApplyEngineFrame(
        AircraftSimulator sim, EngineControlFrame[] frames)
    {
        for (int i = 0; i < frames.Length; i++)
        {
            sim.SetEngineThrottle(i, frames[i].Throttle);
            sim.SetEngineMixture(i, frames[i].Mixture);
            sim.SetEngineFeathered(i, frames[i].Feathered);
            sim.SetEngineFailed(i, frames[i].Failed);
        }
    }

    // --- fixtures ---------------------------------------------------------------

    private static EngineDefinition Engine(
        double y, EngineRotation rotation, double diameter = 0.0) => new()
    {
        Id = y < 0.0 ? "left" : "right",
        PositionBody = new Vec3(3.0, y, 0.0),
        Rotation = rotation,
        PropellerDiameterM = diameter,
        MaxStaticThrustN = 50_000.0,
        PropellerEfficiency = 1.0,
        FuelBurnKgPerSecondAtFullThrottle = 0.25,
        IdleRpm = 500.0,
        MaxRpm = 2600.0,
        RpmLagSeconds = 1.0,
        MaxManifoldPressureInHg = 36.0,
        CoolantMaxC = 150.0,
        OilMaxC = 120.0,
        EnginePower = new EnginePowerTable(
            new[] { 0.0, 20_000.0 }, new[] { 10_000.0, 10_000.0 }),
    };

    private static AircraftDefinition Twin(
        EngineDefinition left, EngineDefinition right,
        double izz = 100_000.0, double ixx = 100_000.0, bool single = false) => new()
    {
        Id = "test-twin",
        DisplayName = "Test twin",
        EmptyMassKg = 10_000.0,
        FuelMassKg = 400.0,
        IxxKgM2 = ixx,
        IyyKgM2 = 100_000.0,
        IzzKgM2 = izz,
        Engines = single ? new[] { left } : new[] { left, right },
    };
}
