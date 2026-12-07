using IronSkies.FlightModel.Aircraft;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// The simulation hot path must not allocate. This is what keeps the GC idle during
/// flight and makes frame-time spikes a non-issue; see docs/adr/0007-csharp-runtime.md.
/// </summary>
public class AllocationTests
{
    private const double Dt = 1.0 / 240.0;

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void Step_DoesNotAllocate(bool onGround)
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        AircraftState state = onGround ? AircraftState.CreateOnGround(d, 0.0)
            : AircraftState.CreateAirborne(d, 3000.0, 150.0);
        var sim = new AircraftSimulator(d, state);
        var controls = onGround ? new Controls(Throttle: 0.4, Brake: 1.0)
            : new Controls(Elevator: 0.05, Aileron: 0.01, Throttle: 0.7);

        // Warm up the JIT so compilation does not pollute the measurement.
        for (int i = 0; i < 5_000; i++)
        {
            sim.Step(controls, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => sim = new AircraftSimulator(d, state),
            body: () =>
            {
                for (int i = 0; i < 10_000; i++)
                {
                    sim.Step(controls, Dt);
                }
            });
        if (onGround)
        {
            Assert.True(sim.Telemetry.OnGround);
        }
        Assert.True(allocated == 0, $"Step allocated {allocated} bytes over 10 000 ticks");
    }

    [Fact]
    public void StateHash_DoesNotAllocate()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var sim = new AircraftSimulator(d);
        for (int i = 0; i < 1_000; i++)
        {
            sim.Step(Controls.Neutral, Dt);
            _ = sim.State.StateHash();
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 10_000; i++)
            {
                _ = sim.State.StateHash();
            }
        });

        Assert.Equal(0, allocated);
    }
}
