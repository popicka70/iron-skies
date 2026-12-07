using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class TakeoffPilotTests
{
    private const double Dt = 1.0 / 240.0;

    [Fact]
    public void Controls_AdvanceThrottleProgressively()
    {
        AircraftDefinition definition = AircraftDefinition.TrainingAircraft;
        var sim = new AircraftSimulator(
            definition, AircraftState.CreateOnGround(definition, 0.0), FlatGround.Instance);
        var pilot = new TakeoffPilot(definition);

        Controls first = pilot.Compute(sim.State, sim.Telemetry, Dt);
        for (int i = 1; i < 2 * 240; i++)
        {
            pilot.Compute(sim.State, sim.Telemetry, Dt);
        }

        Controls middle = pilot.Compute(sim.State, sim.Telemetry, Dt);
        for (int i = 2 * 240 + 1; i < 4 * 240; i++)
        {
            pilot.Compute(sim.State, sim.Telemetry, Dt);
        }

        Controls full = pilot.Compute(sim.State, sim.Telemetry, Dt);
        Assert.InRange(first.Throttle, 0.50, 0.51);
        Assert.InRange(middle.Throttle, 0.74, 0.76);
        Assert.Equal(1.0, full.Throttle, 12);
    }

    [Fact]
    public void LoadsTakeoffProfileFromAircraftData()
    {
        AircraftDefinition definition = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "a20g"));

        Assert.Equal(49.2, definition.Takeoff.RotateSpeedMs);
        Assert.Equal(8.0 * DeterministicMath.DegToRad,
            definition.Takeoff.PitchTargetRad!.Value, 12);
        Assert.Equal(0.0, definition.Takeoff.Flaps);
        Assert.Equal(4.0, definition.Takeoff.ThrottleRampSeconds);
    }

    [Fact]
    public void Compute_DoesNotAllocate()
    {
        AircraftDefinition definition = AircraftDefinition.TrainingAircraft;
        var sim = new AircraftSimulator(
            definition, AircraftState.CreateOnGround(definition, 0.0), FlatGround.Instance);
        var pilot = new TakeoffPilot(definition);
        pilot.Compute(sim.State, sim.Telemetry, Dt);

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 10_000; i++)
            {
                pilot.Compute(sim.State, sim.Telemetry, Dt);
            }
        });

        Assert.Equal(0, allocated);
    }

}
