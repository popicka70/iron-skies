using IronSkies.FlightModel.Aircraft;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class PauseClockTests
{
    private const double Dt = 1.0 / 240.0;

    [Fact]
    public void PausedClockFreezesTicksAndFractionalTime()
    {
        var clock = new FixedStepClock();
        clock.AddDelta(Dt * 2.5);
        Assert.True(clock.TryTakeStep(Dt));
        double accumulator = clock.Accumulator;

        clock.SetPaused(true);
        clock.AddDelta(Dt * 20.0);

        Assert.False(clock.TryTakeStep(Dt));
        Assert.Equal(1, clock.StepCount);
        Assert.Equal(accumulator, clock.Accumulator);

        clock.SetPaused(false);
        Assert.True(clock.TryTakeStep(Dt));
        Assert.Equal(2, clock.StepCount);
    }

    [Theory]
    [InlineData("--takeoff-test", true)]
    [InlineData("--strike-test", true)]
    [InlineData("--formation-test", false)]
    [InlineData("--gunner-test", true)]
    [InlineData("--mission-test", false)]
    [InlineData("--perf-box", false)]
    [InlineData("--structures-test", false)]
    [InlineData("--forests-test", false)]
    [InlineData("--record", false)]
    [InlineData("--replay", false)]
    public void HeadlessTestModesAdvanceSimulationTicks(string mode, bool forceSingleStep)
    {
        var clock = new FixedStepClock();
        for (int frame = 0; frame < 30; frame++)
        {
            clock.BeginFrame(forceSingleStep ? 0.0 : Dt, Dt, forceSingleStep);
            Assert.True(clock.TryTakeStep(Dt), mode);
        }

        Assert.Equal(30, clock.StepCount);
    }

    [Fact]
    public void PauseDoesNotChangeReplayStateHash()
    {
        AircraftDefinition definition = AircraftDefinition.TrainingAircraft;
        AircraftState initial = AircraftState.CreateAirborne(
            definition, 1200.0, 115.0, 0.4, 100.0, 200.0);
        var uninterrupted = new AircraftSimulator(definition, initial.Clone());
        var paused = new AircraftSimulator(definition, initial.Clone());
        var clock = new FixedStepClock();

        for (int frame = 0; frame < 240; frame++)
        {
            var controls = new Controls(
                Elevator: 0.1,
                Aileron: System.Math.Sin(frame * 0.03) * 0.08,
                Rudder: 0.02,
                Throttle: 0.72,
                TrimElevator: 0.03);

            uninterrupted.Step(controls, Dt);
            clock.AddDelta(Dt);
            if (clock.TryTakeStep(Dt))
            {
                paused.Step(controls, Dt);
            }

            if (frame == 120)
            {
                ulong hash = paused.State.StateHash();
                long ticks = clock.StepCount;
                clock.SetPaused(true);
                for (int idle = 0; idle < 100; idle++)
                {
                    clock.AddDelta(0.5);
                    Assert.False(clock.TryTakeStep(Dt));
                }

                Assert.Equal(ticks, clock.StepCount);
                Assert.Equal(hash, paused.State.StateHash());
                clock.SetPaused(false);
            }
        }

        Assert.Equal(uninterrupted.State.StateHash(), paused.State.StateHash());
    }
}
