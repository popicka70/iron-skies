using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public sealed class CrewAutopilotHandoffTests
{
    private const double Dt = 1.0 / 240.0;

    private static (AircraftSimulator Sim, Controls Trimmed) Cruise(string id, double bankDeg = 0.0)
    {
        AircraftDefinition def = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", id));
        var sim = new AircraftSimulator(
            def, AircraftState.CreateAirborne(def, 2_000.0, 95.0, 0.0), FlatGround.Instance);
        AirborneTrimResult trim = AirborneSpawnTrimmer.SolveAndSettle(sim, 0.0, 95.0, 0.0, 0.0, 0.0);
        if (bankDeg != 0.0)
        {
            sim.State.Orientation = (sim.State.Orientation
                * Quat.FromAxisAngle(Vec3.UnitX, bankDeg * DeterministicMath.DegToRad)).Normalized();
        }

        var controls = new Controls(
            Throttle: trim.Throttle, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5,
            TrimElevator: trim.TrimElevator, TrimAileron: trim.TrimAileron, TrimRudder: trim.TrimRudder);
        sim.Step(controls, Dt);
        return (sim, controls);
    }

    private static double BankDeg(AircraftSimulator sim)
    {
        Vec3 right = sim.State.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -sim.State.Orientation.Rotate(Vec3.UnitZ);
        return DeterministicMath.Atan2(-right.Z, up.Z) / DeterministicMath.DegToRad;
    }

    [Fact]
    public void OriginTracking_DistinguishesManualF6AndAutoCrewHandoff()
    {
        Assert.Equal((byte)0, (byte)AutopilotOrigin.None);
        Assert.Equal((byte)1, (byte)AutopilotOrigin.ManualF6);
        Assert.Equal((byte)2, (byte)AutopilotOrigin.AutoCrewHandoff);

        (AircraftSimulator sim, Controls pilot) = Cruise("b17g");
        var assist = new FlightAssist();

        Assert.Equal(AutopilotOrigin.None, assist.AutopilotOrigin);
        Assert.False(assist.AutopilotEngaged);

        // Engage via crew handoff.
        Assert.True(assist.EngageCrewHandoff(sim.State, sim.Telemetry, pilot));
        Assert.True(assist.AutopilotEngaged);
        Assert.Equal(AutopilotOrigin.AutoCrewHandoff, assist.AutopilotOrigin);

        // Station-to-station handoff stays continuously engaged (returns false = already active).
        Assert.False(assist.EngageCrewHandoff(sim.State, sim.Telemetry, pilot));
        Assert.Equal(AutopilotOrigin.AutoCrewHandoff, assist.AutopilotOrigin);

        // Disengage clears origin.
        assist.DisengageAutopilot();
        Assert.False(assist.AutopilotEngaged);
        Assert.Equal(AutopilotOrigin.None, assist.AutopilotOrigin);

        // Manual F6 origin is preserved even if player enters a crew station afterward.
        Assert.True(assist.EngageAutopilot(sim.State, sim.Telemetry, pilot));
        Assert.Equal(AutopilotOrigin.ManualF6, assist.AutopilotOrigin);
        Assert.False(assist.EngageCrewHandoff(sim.State, sim.Telemetry, pilot));
        Assert.Equal(AutopilotOrigin.ManualF6, assist.AutopilotOrigin);

        assist.Reset();
        Assert.Equal(AutopilotOrigin.None, assist.AutopilotOrigin);
    }

    [Fact]
    public void CrewHandoff_HoldsLevelUnder15PercentJoystickNoiseAndRejectsBreakoutWhileAway()
    {
        (AircraftSimulator sim, Controls trimmed) = Cruise("b17g", bankDeg: 15.0);
        var assist = new FlightAssist();
        Assert.True(assist.EngageCrewHandoff(sim.State, sim.Telemetry, trimmed));

        // Let wings level & heading/altitude capture for 20 s (matching Spec 0069 FlightAssistTests)
        // while away in gunner seat with synthetic 15% joystick & rudder noise.
        for (int i = 0; i < 240 * 20; i++)
        {
            double noise = 0.15 * DeterministicMath.Sin(i * 0.07);
            Controls noisy = trimmed with { Elevator = noise, Aileron = -noise, Rudder = noise };
            Controls applied = assist.Apply(sim.State, sim.Telemetry, noisy, Dt, suppressStickBreakout: true);
            // Spec 0069 invariant: autopilot never touches throttle, flaps, or gear.
            Assert.Equal(trimmed.Throttle, applied.Throttle, 12);
            Assert.Equal(trimmed.Flaps, applied.Flaps, 12);
            Assert.Equal(trimmed.GearDown, applied.GearDown, 12);
            sim.Step(applied, Dt);
        }

        // Now verify 60 s straight-and-level hold under continuous 15% noise + transient 45% bump while away.
        double refAlt = sim.State.Position.Z;
        for (int i = 0; i < 240 * 60; i++)
        {
            double stickNoise = i == 1000 ? 0.45 : 0.15 * DeterministicMath.Sin(i * 0.05);
            Controls noisy = trimmed with { Elevator = stickNoise, Aileron = -stickNoise, Rudder = 0.15 };
            Controls applied = assist.Apply(sim.State, sim.Telemetry, noisy, Dt, suppressStickBreakout: true);
            sim.Step(applied, Dt);

            Assert.True(assist.AutopilotEngaged, "Autopilot must never disengage while away from pilot seat.");
            Assert.Equal(AutopilotOrigin.AutoCrewHandoff, assist.AutopilotOrigin);
            Assert.InRange(sim.State.Position.Z - refAlt, -1.0, 1.0);
            Assert.InRange(BankDeg(sim), -2.0, 2.0);
        }

        // Returning to pilot seat (suppressStickBreakout: false) keeps Option B smooth breakout:
        // small <= 15% stick stays engaged, > 20% intentional deflection hands back smoothly.
        Controls minorStick = trimmed with { Elevator = 0.15 };
        assist.Apply(sim.State, sim.Telemetry, minorStick, Dt, suppressStickBreakout: false);
        Assert.True(assist.AutopilotEngaged);
        Assert.False(assist.DisengagedByPilot);

        Controls intentionalPush = trimmed with { Elevator = -0.35 };
        Controls handback = assist.Apply(sim.State, sim.Telemetry, intentionalPush, Dt, suppressStickBreakout: false);
        Assert.False(assist.AutopilotEngaged);
        Assert.True(assist.DisengagedByPilot);
        Assert.Equal(AutopilotOrigin.None, assist.AutopilotOrigin);
        Assert.Equal(-0.35, handback.Elevator, 10);
    }

    [Fact]
    public void SyncStickReference_PreventsImmediateSnapWhenReturningToOffCenterStick()
    {
        (AircraftSimulator sim, Controls trimmed) = Cruise("b17g");
        var assist = new FlightAssist();
        Assert.True(assist.EngageCrewHandoff(sim.State, sim.Telemetry, trimmed));

        Controls offCenter = trimmed with { Elevator = 0.30, Aileron = -0.25 };
        assist.Apply(sim.State, sim.Telemetry, offCenter, Dt, suppressStickBreakout: true);
        Assert.True(assist.AutopilotEngaged);

        // Re-latch on F1 return so existing off-center stick does not snap autopilot off immediately.
        assist.SyncStickReference(offCenter);
        assist.Apply(sim.State, sim.Telemetry, offCenter, Dt, suppressStickBreakout: false);
        Assert.True(assist.AutopilotEngaged);
        Assert.False(assist.DisengagedByPilot);
    }

    [Fact]
    public void FlightAssistApply_WithSuppressStickBreakout_AllocatesZeroBytes()
    {
        (AircraftSimulator sim, Controls pilot) = Cruise("b17g");
        var assist = new FlightAssist { RudderAssistEnabled = true };
        Assert.True(assist.EngageCrewHandoff(sim.State, sim.Telemetry, pilot));

        // Warm up JIT for both suppressStickBreakout branches.
        for (int i = 0; i < 60; i++)
        {
            assist.Apply(sim.State, sim.Telemetry, pilot, Dt, suppressStickBreakout: true);
            assist.Apply(sim.State, sim.Telemetry, pilot, Dt, suppressStickBreakout: false);
        }

        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 1000; i++)
        {
            _ = assist.Apply(sim.State, sim.Telemetry, pilot, Dt, suppressStickBreakout: true);
            _ = assist.Apply(sim.State, sim.Telemetry, pilot, Dt, suppressStickBreakout: false);
        }

        long allocated = GC.GetAllocatedBytesForCurrentThread() - before;
        Assert.Equal(0L, allocated);
    }
}
