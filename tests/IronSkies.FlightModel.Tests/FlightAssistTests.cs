using System.Collections.Generic;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0069: rudder assistance and the straight-and-level autopilot, for every aircraft.</summary>
public sealed class FlightAssistTests
{
    private const double Dt = 1.0 / 240.0;

    public static IEnumerable<object[]> Fleet() =>
        Directory.GetDirectories(Path.Combine(AppContext.BaseDirectory, "aircraft"))
            .Where(d => File.Exists(Path.Combine(d, "aircraft.json")))
            .Select(d => new object[] { Path.GetFileName(d)! });

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static (AircraftSimulator Sim, Controls Trimmed) Cruise(string id, double bankDeg = 0.0)
    {
        AircraftDefinition definition = Load(id);
        double cruiseSpeedMs = definition.VneIasMs < 130.0 ? definition.VneIasMs * 0.62 : 110.0;
        var sim = new AircraftSimulator(
            definition, AircraftState.CreateAirborne(definition, 2_000.0, cruiseSpeedMs, 0.0), FlatGround.Instance);
        AirborneTrimResult trim = AirborneSpawnTrimmer.SolveAndSettle(sim, 0.0, cruiseSpeedMs, 0.0, 0.0, 0.0);
        sim.State.Orientation = (sim.State.Orientation
            * Quat.FromAxisAngle(Vec3.UnitX, bankDeg * DeterministicMath.DegToRad)).Normalized();
        var controls = new Controls(
            Throttle: trim.Throttle, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5,
            TrimElevator: trim.TrimElevator, TrimAileron: trim.TrimAileron, TrimRudder: trim.TrimRudder);
        sim.Step(controls, Dt);
        return (sim, controls);
    }

    private static double HeadingDeg(AircraftSimulator sim)
    {
        Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
        return DeterministicMath.Atan2(forward.X, forward.Y) / DeterministicMath.DegToRad;
    }

    private static double BankDeg(AircraftSimulator sim)
    {
        Vec3 right = sim.State.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -sim.State.Orientation.Rotate(Vec3.UnitZ);
        return DeterministicMath.Atan2(-right.Z, up.Z) / DeterministicMath.DegToRad;
    }

    [Theory]
    [MemberData(nameof(Fleet))]
    public void Autopilot_LevelsFromABankAndHoldsHeadingAndAltitude(string id)
    {
        (AircraftSimulator sim, Controls pilot) = Cruise(id, bankDeg: 40.0);
        var assist = new FlightAssist();
        Assert.True(assist.EngageAutopilot(sim.State, sim.Telemetry, pilot));
        for (int i = 0; i < 240 * 20; i++)
        {
            sim.Step(assist.Apply(sim.State, sim.Telemetry, pilot, Dt), Dt);
        }

        double heading = HeadingDeg(sim);
        for (int i = 0; i < 240 * 60; i++)
        {
            sim.Step(assist.Apply(sim.State, sim.Telemetry, pilot, Dt), Dt);
            Assert.InRange(sim.State.Position.Z - assist.TargetAltitudeM, -3.0, 3.0);
        }

        Assert.True(assist.AutopilotEngaged);
        Assert.InRange(BankDeg(sim), -1.0, 1.0);
        Assert.InRange(HeadingDeg(sim) - heading, -2.0, 2.0);
        Assert.InRange(sim.State.VelocityEnu.Z, -0.3, 0.3);
    }

    [Theory]
    [MemberData(nameof(Fleet))]
    public void RudderAssist_KeepsTheTakeOffRunStraight(string id)
    {
        AircraftDefinition definition = Load(id);
        var sim = new AircraftSimulator(
            definition, AircraftState.CreateOnGround(definition, 0.0), FlatGround.Instance);
        var assist = new FlightAssist { RudderAssistEnabled = true };
        double maxOffset = 0.0;
        for (int i = 0; i < 240 * 40; i++)
        {
            Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
            double elevator = sim.Telemetry.SpeedMs < 30.0
                ? 0.0
                : DeterministicMath.Clamp((0.14 - forward.Z) * 3.0 - sim.State.AngularVelocityBody.Y, -1.0, 1.0);
            double aileron = DeterministicMath.Clamp(
                -BankDeg(sim) * 0.035 - sim.State.AngularVelocityBody.X * 0.5, -1.0, 1.0);
            // The pilot never touches the rudder.
            var pilot = new Controls(
                Throttle: DeterministicMath.Min(1.0, i / 720.0), GearDown: 1.0, Mixture: 0.9, Radiator: 0.6,
                Elevator: elevator, Aileron: aileron, Flaps: 0.3);
            sim.Step(assist.Apply(sim.State, sim.Telemetry, pilot, Dt), Dt);
            if (sim.State.Position.Z > 5.0)
            {
                break;
            }

            if (sim.Telemetry.OnGround)
            {
                maxOffset = DeterministicMath.Max(maxOffset, DeterministicMath.Abs(sim.State.Position.X));
            }
        }

        Assert.False(sim.Crashed);
        Assert.True(maxOffset < 12.0, $"{id} left the centreline by {maxOffset:F1} m");
    }

    [Fact]
    public void RudderAssist_CoordinatesARollIntoATurn()
    {
        double Run(bool enabled)
        {
            (AircraftSimulator sim, Controls trimmed) = Cruise("bf109-g6");
            var assist = new FlightAssist { RudderAssistEnabled = enabled };
            double worst = 0.0;
            for (int i = 0; i < 240 * 6; i++)
            {
                double aileron = i < 240 ? 0.5 : DeterministicMath.Clamp((45.0 - BankDeg(sim)) * 0.03, -0.5, 0.5);
                Controls pilot = trimmed with { Aileron = aileron, Elevator = 0.10 };
                sim.Step(assist.Apply(sim.State, sim.Telemetry, pilot, Dt), Dt);
                worst = DeterministicMath.Max(worst, DeterministicMath.Abs(sim.Telemetry.BetaRad));
            }

            return worst;
        }

        double free = Run(false);
        double assisted = Run(true);
        Assert.True(assisted < free * 0.6, $"assisted {assisted:F4} rad vs free {free:F4} rad");
    }

    [Fact]
    public void RudderAssist_GivesFullAuthorityToThePilotsFeet()
    {
        (AircraftSimulator sim, Controls trimmed) = Cruise("spitfire-mk9");
        var assist = new FlightAssist { RudderAssistEnabled = true };
        Controls pilot = trimmed with { Rudder = 0.6 };
        Controls applied = pilot;
        for (int i = 0; i < 240; i++)
        {
            applied = assist.Apply(sim.State, sim.Telemetry, pilot, Dt);
            sim.Step(applied, Dt);
        }

        Assert.Equal(0.6, applied.Rudder, 6);
    }

    [Fact]
    public void Autopilot_HandsBackOnStickInput_ButNotWhenAHeldStickIsReleased()
    {
        (AircraftSimulator sim, Controls trimmed) = Cruise("spitfire-mk9");
        var assist = new FlightAssist();
        Controls held = trimmed with { Elevator = 0.4 };
        Assert.True(assist.EngageAutopilot(sim.State, sim.Telemetry, held));
        sim.Step(assist.Apply(sim.State, sim.Telemetry, held, Dt), Dt);
        Assert.True(assist.AutopilotEngaged);
        sim.Step(assist.Apply(sim.State, sim.Telemetry, trimmed, Dt), Dt);
        Assert.True(assist.AutopilotEngaged);

        Controls push = trimmed with { Elevator = -0.35 };
        Controls applied = assist.Apply(sim.State, sim.Telemetry, push, Dt);
        Assert.False(assist.AutopilotEngaged);
        Assert.True(assist.DisengagedByPilot);
        Assert.Equal(-0.35, applied.Elevator, 10);
    }

    [Fact]
    public void Autopilot_RefusesOnTheGround_AndLeavesControlsUntouchedWhenOff()
    {
        AircraftDefinition definition = Load("spitfire-mk9");
        var sim = new AircraftSimulator(
            definition, AircraftState.CreateOnGround(definition, 0.0), FlatGround.Instance);
        var pilot = new Controls(Throttle: 0.2, GearDown: 1.0, Rudder: 0.1, Elevator: 0.3);
        sim.Step(pilot, Dt);
        var assist = new FlightAssist();
        Assert.False(assist.EngageAutopilot(sim.State, sim.Telemetry, pilot));
        Assert.Equal(pilot, assist.Apply(sim.State, sim.Telemetry, pilot, Dt));
    }

    [Fact]
    public void Autopilot_WithoutPower_SinksInsteadOfStalling()
    {
        (AircraftSimulator sim, Controls trimmed) = Cruise("spitfire-mk9");
        var assist = new FlightAssist();
        Controls idle = trimmed with { Throttle = 0.0 };
        Assert.True(assist.EngageAutopilot(sim.State, sim.Telemetry, idle));
        for (int i = 0; i < 240 * 120; i++)
        {
            sim.Step(assist.Apply(sim.State, sim.Telemetry, idle, Dt), Dt);
            Assert.InRange(BankDeg(sim), -25.0, 25.0);
        }

        Assert.True(sim.State.Position.Z < 1_900.0);
        Assert.InRange(sim.Telemetry.AlphaRad, 0.0, 0.25);
    }

    [Fact]
    public void Apply_AllocatesNothing()
    {
        (AircraftSimulator sim, Controls pilot) = Cruise("spitfire-mk9");
        var assist = new FlightAssist { RudderAssistEnabled = true };
        assist.EngageAutopilot(sim.State, sim.Telemetry, pilot);
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 240; i++)
            {
                assist.Apply(sim.State, sim.Telemetry, pilot, Dt);
            }
        });
        Assert.Equal(0, allocated);
    }
}
