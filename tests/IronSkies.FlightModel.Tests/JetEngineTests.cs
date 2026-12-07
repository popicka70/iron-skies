using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Propulsion;
using IronSkies.FlightModel.Replay;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0011 S3: turbojet (Jumo 004B class) propulsion. The model is selected by
/// <c>engines[].type: "jet"</c>; absent <c>type</c> keeps the piston model and the
/// pre-S3 trajectory (the golden tests in <see cref="MultiEngineTests"/> cover that).
///
/// Jumo 004B data used (all cited in <see cref="JetEngineModel"/>): 8.8 kN at 8,700 rpm,
/// idle 3,000 rpm, TSFC 1.43 kg/(daN·h) (143 kg/kNh, Deutsches Museum), spool idle→full
/// ~15 s (key.aero), flame-out above ~6,000 m / fast throttle below 6,000 rpm, relight
/// only below ~4,000 m (Me 262 manual / key.aero).
/// </summary>
public sealed class JetEngineTests
{
    private const double Dt = 1.0 / 240.0;
    private const double MaxStaticThrustN = 8_800.0; // Jumo 004B, Deutsches Museum / Wikipedia
    private const double IdleRpm = 3_000.0;          // Me 262 manual
    private const double MaxRpm = 8_700.0;           // Jumo 004B
    private const double FullFlowKgPerSec = 0.342;   // 1273 kg/h (Deutsches Museum) → TSFC 1.4

    // --- fixtures ---------------------------------------------------------------

    private static EngineDefinition Jet(
        double y = 0.0, double x = 3.0, double exponent = 1.0, double curvature = 0.0) => new()
    {
        Id = y < 0.0 ? "left" : "right",
        Type = "jet",
        PositionBody = new Vec3(x, y, 0.0),
        ThrustAxisBody = Vec3.UnitX,
        Rotation = EngineRotation.None,
        PropellerDiameterM = 0.0,
        MaxStaticThrustN = MaxStaticThrustN,
        FuelBurnKgPerSecondAtFullThrottle = FullFlowKgPerSec,
        PropellerEfficiency = 1.0,
        IdleRpm = IdleRpm,
        MaxRpm = MaxRpm,
        RpmLagSeconds = 1.0,
        MaxManifoldPressureInHg = 36.0,
        CoolantMaxC = 150.0,
        OilMaxC = 120.0,
        JetThrustAltitudeExponent = exponent,
        JetThrustAltitudeCurvature = curvature,
    };

    private static AircraftDefinition SingleJet() => new()
    {
        Id = "test-jet",
        DisplayName = "Test jet",
        EmptyMassKg = 10_000.0,
        FuelMassKg = 400.0,
        IxxKgM2 = 100_000.0,
        IyyKgM2 = 100_000.0,
        IzzKgM2 = 100_000.0,
        Engines = new[] { Jet() },
    };

    private static AircraftDefinition TwinJet() => new()
    {
        Id = "test-twin-jet",
        DisplayName = "Test twin jet",
        EmptyMassKg = 10_000.0,
        FuelMassKg = 400.0,
        IxxKgM2 = 100_000.0,
        IyyKgM2 = 100_000.0,
        IzzKgM2 = 100_000.0,
        Engines = new[] { Jet(-2.0), Jet(2.0) },
    };

    private static JetEngineModel SpoolToMax(JetEngineModel model, int seconds = 40)
    {
        for (int i = 0; i < seconds * 240; i++)
        {
            model.Step(1.0, 1.0, 0.5, Isa.Sample(0.0), Dt, 1_000.0);
        }

        return model;
    }

    // --- spool ------------------------------------------------------------------

    [Fact]
    public void Spool_IdleToFull_IsWithinThePublishedRange()
    {
        // Published idle→full ~15 s (key.aero); the model's rpm-dependent lag + accel cap
        // must land in the 15–20 s band (time to 95 % of max rpm from idle at full throttle).
        var model = new JetEngineModel(Jet());
        double target = IdleRpm + 0.95 * (MaxRpm - IdleRpm);
        int steps = 0;
        while (model.Rpm < target && steps < 60 * 240)
        {
            model.Step(1.0, 1.0, 0.5, Isa.Sample(0.0), Dt, 1_000.0);
            steps++;
        }

        double seconds = steps * Dt;
        Assert.InRange(seconds, 15.0, 20.0);
    }

    [Fact]
    public void Spool_DoesNotExceedMaxRpm()
    {
        JetEngineModel model = SpoolToMax(new JetEngineModel(Jet()));
        Assert.True(model.Rpm <= MaxRpm + 1e-6, $"rpm {model.Rpm} must not exceed {MaxRpm}");
    }

    // --- thrust curve -----------------------------------------------------------

    [Fact]
    public void StaticThrust_AtMaxRpm_MatchesThePublishedValue()
    {
        JetEngineModel model = SpoolToMax(new JetEngineModel(Jet()));
        double thrust = model.ThrustN(0.0, Isa.Sample(0.0));
        Assert.Equal(MaxStaticThrustN, thrust, MaxStaticThrustN * 0.02);
    }

    [Fact]
    public void Thrust_FallsWithAltitude_AsDensityRatio()
    {
        JetEngineModel model = SpoolToMax(new JetEngineModel(Jet()));
        double seaLevel = model.ThrustN(0.0, Isa.Sample(0.0));
        double previous = seaLevel;
        foreach (double altitude in new[] { 3_000.0, 6_000.0, 9_000.0 })
        {
            double thrust = model.ThrustN(0.0, Isa.Sample(altitude));
            Assert.True(thrust < previous,
                $"thrust must fall with altitude: {previous:F0} → {thrust:F0} at {altitude:F0} m");
            double expected = seaLevel * Isa.Sample(altitude).DensityRatio; // k = 1
            Assert.Equal(expected, thrust, expected * 0.01);
            previous = thrust;
        }
    }

    [Fact]
    public void Thrust_FollowsTheMachCurve()
    {
        JetEngineModel model = SpoolToMax(new JetEngineModel(Jet()));
        double seaLevel = model.ThrustN(0.0, Isa.Sample(0.0));
        foreach (double mach in new[] { 0.2, 0.4, 0.6, 0.8 })
        {
            double speed = mach * Isa.Sample(0.0).SpeedOfSoundMs;
            double thrust = model.ThrustN(speed, Isa.Sample(0.0));
            double expected = seaLevel * (1.0 - 0.5 * mach); // g(M) = 1 − 0.5·M
            Assert.Equal(expected, thrust, expected * 0.01);
        }
    }

    [Fact]
    public void FlamedOutEngine_ProducesOnlyWindmillDrag()
    {
        // A flamed-out engine makes no forward thrust; the windmilling spool is a bluff
        // body, so the net axial force is the windmill drag (negative, opposing motion).
        var model = new JetEngineModel(Jet());
        model.Step(0.0, 1.0, 0.5, Isa.Sample(0.0), Dt, 1_000.0); // establish baseline
        model.Step(1.0, 1.0, 0.5, Isa.Sample(0.0), Dt, 1_000.0); // fast advance → flame out
        Assert.True(model.FlamedOut);
        double staticThrust = model.ThrustN(0.0, Isa.Sample(0.0));
        Assert.Equal(0.0, staticThrust, 1e-9); // no windmill drag at zero airspeed
        double drag = model.ThrustN(120.0, Isa.Sample(0.0));
        Assert.True(drag < 0.0, $"a flamed-out engine must drag, got {drag:F1}");
    }

    // --- fuel -------------------------------------------------------------------

    [Fact]
    public void FuelBurn_AtFullThrust_IsTsfcTimesThrust()
    {
        JetEngineModel model = SpoolToMax(new JetEngineModel(Jet()));
        double thrust = model.ThrustN(0.0, Isa.Sample(0.0));
        model.Step(1.0, 1.0, 0.5, Isa.Sample(0.0), Dt, 1_000.0);
        double tsfc = FullFlowKgPerSec / MaxStaticThrustN; // kg/(N·s)
        double expected = tsfc * thrust;                    // + small idle flow
        Assert.InRange(model.FuelBurnKgPerSecond, expected, expected + 0.02);
    }

    // --- handling: flame-out ----------------------------------------------------

    [Fact]
    public void FastThrottleAtLowRpm_FlamesOut()
    {
        var sim = new AircraftSimulator(SingleJet(), AircraftState.CreateAirborne(SingleJet(), 1000.0, 120.0));
        // One step at idle, then slam the throttle from 0 to 1 in a single step (rate 240/s).
        sim.Step(new Controls(Throttle: 0.0, Mixture: 1.0, GearDown: 0.0), Dt);
        sim.Step(new Controls(Throttle: 1.0, Mixture: 1.0, GearDown: 0.0), Dt);
        Assert.True(sim.EngineFlamedOutAt(0), "a fast throttle advance below the stall rpm must flame out");
    }

    [Fact]
    public void SlowThrottleAtLowRpm_DoesNotFlameOut()
    {
        var sim = new AircraftSimulator(SingleJet(), AircraftState.CreateAirborne(SingleJet(), 1000.0, 120.0));
        // Advance the throttle slowly (full over 20 s = 0.05/s, well below the 0.1/s limit).
        for (int i = 0; i < 20 * 240; i++)
        {
            double throttle = i / (20.0 * 240.0);
            sim.Step(new Controls(Throttle: throttle, Mixture: 1.0, GearDown: 0.0), Dt);
        }

        Assert.False(sim.EngineFlamedOutAt(0), "a slow throttle advance must not flame out");
    }

    // --- handling: relight ------------------------------------------------------

    [Fact]
    public void Relight_InsideTheEnvelope_AfterTheDelay()
    {
        var sim = new AircraftSimulator(SingleJet(), AircraftState.CreateAirborne(SingleJet(), 1000.0, 120.0));
        sim.Step(new Controls(Throttle: 0.0, Mixture: 1.0, GearDown: 0.0), Dt);
        sim.Step(new Controls(Throttle: 1.0, Mixture: 1.0, GearDown: 0.0), Dt); // flame out
        Assert.True(sim.EngineFlamedOutAt(0));

        // Inside the envelope: low altitude, high speed. Hold the throttle and step past the delay.
        for (int i = 0; i < 5 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 0.5, Mixture: 1.0, GearDown: 0.0), Dt);
        }

        Assert.False(sim.EngineFlamedOutAt(0), "the engine must relight inside the envelope after the delay");
    }

    [Fact]
    public void Relight_OutsideTheEnvelope_DoesNotRelight()
    {
        var sim = new AircraftSimulator(SingleJet(), AircraftState.CreateAirborne(SingleJet(), 8000.0, 120.0));
        sim.Step(new Controls(Throttle: 0.0, Mixture: 1.0, GearDown: 0.0), Dt);
        sim.Step(new Controls(Throttle: 1.0, Mixture: 1.0, GearDown: 0.0), Dt); // flame out (high alt)
        Assert.True(sim.EngineFlamedOutAt(0));

        // Stay above the relight altitude (8,000 m > 4,000 m): no relight.
        for (int i = 0; i < 5 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 0.5, Mixture: 1.0, GearDown: 0.0), Dt);
        }

        Assert.True(sim.EngineFlamedOutAt(0), "the engine must not relight above the relight altitude");
    }

    // --- abuse: over-temperature seizes through the existing hook ---------------

    [Fact]
    public void SustainedFullThrottle_SeizesTheEngine()
    {
        // EGT at full throttle exceeds the continuous limit; after the grace period the
        // engine seizes itself (SelfSeized), through the existing Seized hook.
        var sim = new AircraftSimulator(SingleJet(), AircraftState.CreateAirborne(SingleJet(), 1000.0, 120.0));
        for (int i = 0; i < 90 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 1.0, Mixture: 1.0, GearDown: 0.0), Dt);
        }

        Assert.True(sim.EngineFailedAt(0), "sustained full throttle must seize the engine");
    }

    // --- determinism / allocation ----------------------------------------------

    [Fact]
    public void TwoIdenticalRuns_AreBitForBitIdentical()
    {
        ulong a = RunJetTrajectory();
        ulong b = RunJetTrajectory();
        Assert.Equal(a, b);
    }

    private static ulong RunJetTrajectory()
    {
        AircraftDefinition d = TwinJet();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 130.0, 0.3));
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

    [Fact]
    public void JetStep_DoesNotAllocate()
    {
        AircraftDefinition d = TwinJet();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 140.0));
        var controls = new Controls(Elevator: 0.05, Throttle: 0.7, Mixture: 0.85);

        for (int i = 0; i < 5_000; i++)
        {
            sim.Step(controls, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 140.0)),
            body: () =>
            {
                for (int i = 0; i < 10_000; i++)
                {
                    sim.Step(controls, Dt);
                }
            });
        Assert.True(allocated == 0, $"jet Step allocated {allocated} bytes");
    }

    // --- net and replay ---------------------------------------------------------

    [Fact]
    public void Snapshot_RoundTripsTheFlamedOutFlag()
    {
        var snapshot = new NetSnapshot
        {
            Tick = 1,
            SelfId = 1,
            Players = new[]
            {
                new NetPlayerState
                {
                    PlayerId = 1,
                    Health = 1000,
                    Rpm = 5500,
                    EngineRpm = new[] { 3000.0, 8000.0 },
                    EngineDamagePerEngine = new byte[] { 0, 0 },
                    EngineFeathered = new[] { false, false },
                    EngineFlamedOut = new[] { true, false },
                },
            },
        };

        byte[] full = NetProtocol.EncodeSnapshot(snapshot);
        Assert.Equal(NetProtocol.TypeSnapshotMulti, full[0]);
        Assert.True(NetProtocol.TryDecodeSnapshot(full, out NetSnapshot decoded));
        Assert.True(decoded.Players[0].EngineFlamedOut[0]);
        Assert.False(decoded.Players[0].EngineFlamedOut[1]);
        Assert.False(decoded.Players[0].EngineFeathered[0]);
    }

    [Fact]
    public void Snapshot_FlamedOutAndFeatheredShareTheFlagsByte()
    {
        // bit 0 feathered, bit 1 flamed out: both set must round-trip independently.
        var snapshot = new NetSnapshot
        {
            Tick = 1,
            SelfId = 1,
            Players = new[]
            {
                new NetPlayerState
                {
                    PlayerId = 1,
                    Health = 1000,
                    Rpm = 3000,
                    EngineRpm = new[] { 3000.0, 3000.0 },
                    EngineDamagePerEngine = new byte[] { 0, 0 },
                    EngineFeathered = new[] { true, false },
                    EngineFlamedOut = new[] { true, false },
                },
            },
        };

        byte[] full = NetProtocol.EncodeSnapshot(snapshot);
        Assert.True(NetProtocol.TryDecodeSnapshot(full, out NetSnapshot decoded));
        Assert.True(decoded.Players[0].EngineFeathered[0]);
        Assert.True(decoded.Players[0].EngineFlamedOut[0]);
        Assert.False(decoded.Players[0].EngineFeathered[1]);
        Assert.False(decoded.Players[0].EngineFlamedOut[1]);
    }

    [Fact]
    public void FromSimulator_CapturesTheFlamedOutEngine()
    {
        AircraftDefinition d = TwinJet();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1000.0, 120.0));
        // Flame out engine 0 only: slam its throttle while engine 1 stays at idle.
        sim.SetEngineThrottle(1, 0.0);
        sim.Step(new Controls(Throttle: 0.0, Mixture: 1.0, GearDown: 0.0), Dt);
        sim.SetEngineThrottle(0, 1.0); // fast advance on engine 0 → flame out
        sim.Step(new Controls(Throttle: 0.0, Mixture: 1.0, GearDown: 0.0), Dt);

        NetPlayerState state = NetPlayerState.FromSimulator(1, sim);
        Assert.True(state.EngineFlamedOut[0]);
        Assert.False(state.EngineFlamedOut[1]);
    }

    [Fact]
    public void ReplayV2_ReconstructsTheJetFlameOutAndRelight()
    {
        // A scripted throttle that flames the jets out (fast advance at low rpm) and then
        // relights them (slow advance in the envelope). The replay must reconstruct the
        // per-engine state (flame-out, relight) bit-for-bit, with no extra wire state.
        AircraftDefinition d = TwinJet();
        var initial = AircraftState.CreateAirborne(d, 1500.0, 110.0, 0.2);
        var start = initial.Clone();
        var sim = new AircraftSimulator(d, initial);
        var frames = new Controls[480];
        var engineFrames = new EngineControlFrame[frames.Length][];

        for (int i = 0; i < frames.Length; i++)
        {
            // 0–1 s: idle; 1–2 s: fast advance (flame out); 2–4 s: slow advance (relight).
            double throttle = i < 240 ? 0.0
                : i < 480 ? 0.5 * (i - 240) / 240.0
                : 0.5;
            frames[i] = new Controls(Throttle: throttle, Mixture: 1.0, GearDown: 0.0);
            engineFrames[i] = new[]
            {
                new EngineControlFrame(throttle, 1.0, false, false),
                new EngineControlFrame(throttle, 1.0, false, false),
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

        var replayer = new AircraftSimulator(d, decoded!.InitialState.Clone());
        replayer.Health = decoded.InitialHealth;
        for (int i = 0; i < decoded.Frames.Length; i++)
        {
            ApplyEngineFrame(replayer, decoded.EngineFrames![i]);
            replayer.Step(decoded.Frames[i], decoded.Dt);
        }

        Assert.Equal(sim.State.StateHash(), replayer.State.StateHash());
        Assert.Equal(sim.State.FuelKg, replayer.State.FuelKg, 1e-9);
        Assert.Equal(sim.EngineFlamedOutAt(0), replayer.EngineFlamedOutAt(0));
        Assert.Equal(sim.EngineFlamedOutAt(1), replayer.EngineFlamedOutAt(1));
    }

    private static void ApplyEngineFrame(AircraftSimulator sim, EngineControlFrame[] frames)
    {
        for (int i = 0; i < frames.Length; i++)
        {
            sim.SetEngineThrottle(i, frames[i].Throttle);
            sim.SetEngineMixture(i, frames[i].Mixture);
            sim.SetEngineFeathered(i, frames[i].Feathered);
            sim.SetEngineFailed(i, frames[i].Failed);
        }
    }

    // --- integration: one jet out on a twin ------------------------------------

    [Fact]
    public void OneJetOut_YawsLikeTheS1OneEngineOut()
    {
        // Same geometry as MultiEngineTests.LeftEngineOnly_YawsTheNoseRightByTheExpectedMoment,
        // but with jets: the left engine at full, the right at idle → yaw right.
        AircraftDefinition d = TwinJet();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1000.0, 100.0));
        sim.SetEngineThrottle(1, 0.0); // right engine idle
        // Spool the left engine to full thrust (~15 s idle to max), then read the yaw rate
        // while the fixture is still in free air: an uncontrolled 30 s run ends in a dive
        // near the ground, where gear contact, not the thrust asymmetry, sets the yaw.
        double yawRate = 0.0;
        double altitude = 0.0;
        for (int i = 0; i < 16 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 1.0, Mixture: 1.0, GearDown: 0.0), Dt);
        }

        yawRate = sim.State.AngularVelocityBody.Z;
        altitude = sim.State.Position.Z;
        Assert.True(altitude > 500.0, $"the fixture must still be in free air, z={altitude:F1}");
        Assert.True(yawRate > 0.0, $"one jet out must yaw right, got {yawRate:F6}");
    }
    [Fact]
    public void AltitudeCurvature_IsOffByDefault_AndSteepensTheLapseAtAltitude()
    {
        // Default 0 must reproduce the single-exponent model exactly; the
        // second parameter only lowers thrust as σ falls (Me 262 fit).
        JetEngineModel flat = SpoolToMax(new JetEngineModel(Jet(exponent: 0.70)));
        JetEngineModel curved = SpoolToMax(new JetEngineModel(
            Jet(exponent: 0.375, curvature: 0.75)));

        AtmosphereSample sea = Isa.Sample(0.0);
        AtmosphereSample sixKm = Isa.Sample(6_000.0);
        AtmosphereSample ceiling = Isa.Sample(11_450.0);

        Assert.InRange(System.Math.Abs(flat.ThrustN(150.0, sea) - curved.ThrustN(150.0, sea)),
            0.0, 0.01);
        Assert.True(curved.ThrustN(240.0, sixKm) < flat.ThrustN(240.0, sixKm));
        Assert.True(curved.ThrustN(200.0, ceiling) < flat.ThrustN(200.0, ceiling));
    }

}