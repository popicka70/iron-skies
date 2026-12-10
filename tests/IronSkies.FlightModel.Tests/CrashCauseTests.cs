using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0027 Phase 1, Step 5: Verifies <see cref="CrashCause"/> enum values,
/// set-once semantics in <see cref="AircraftSimulator"/>, derived
/// <see cref="AircraftSimulator.CrashedIntoCanopy"/>, log labels, and 0 B
/// <see cref="AircraftSimulator.Step"/> allocation.
/// </summary>
public sealed class CrashCauseTests
{
    private const double Dt = 1.0 / 240.0;

    private sealed class ConstantCanopy(double heightMeters, double minNorthMeters = double.NegativeInfinity)
        : IForestCanopyQuery
    {
        public double CanopyHeightAt(double eastMeters, double northMeters) =>
            northMeters >= minNorthMeters ? heightMeters : 0.0;
    }

    [Fact]
    public void CrashCauseEnum_DefinesActiveAndPhase2ReservedValues()
    {
        Assert.Equal(0, (int)CrashCause.None);
        Assert.Equal(1, (int)CrashCause.Structure);
        Assert.Equal(2, (int)CrashCause.ForestCanopy);
        Assert.Equal(3, (int)CrashCause.Terrain);
        Assert.Equal(4, (int)CrashCause.Water);
        Assert.Equal(5, (int)CrashCause.GearCollapse);

        Assert.Equal("none", AircraftSimulator.CrashCauseLabel(CrashCause.None));
        Assert.Equal("structure", AircraftSimulator.CrashCauseLabel(CrashCause.Structure));
        Assert.Equal("forest canopy", AircraftSimulator.CrashCauseLabel(CrashCause.ForestCanopy));
        Assert.Equal("terrain", AircraftSimulator.CrashCauseLabel(CrashCause.Terrain));
        Assert.Equal("water", AircraftSimulator.CrashCauseLabel(CrashCause.Water));
        Assert.Equal("gear collapse", AircraftSimulator.CrashCauseLabel(CrashCause.GearCollapse));
    }

    [Fact]
    public void UncrashedAircraft_HasCauseNone_AndNotCrashedIntoCanopy()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 500.0, 120.0));
        sim.SetGearAndFlaps(0.0, 0.0);

        for (int i = 0; i < 60; i++)
        {
            sim.Step(new Controls(Throttle: 0.7, GearDown: 0.0), Dt);
        }

        Assert.False(sim.Crashed);
        Assert.Equal(CrashCause.None, sim.CrashCause);
        Assert.False(sim.CrashedIntoCanopy);
    }

    [Fact]
    public void StructureImpact_SetsCauseStructureOnce_EvenWithCanopyPresent()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var wall = new ObstacleIndex(
            new[] { new ObstacleBox(0.0, 40.0, 0.0, 30.0, 10.0, 0.0, 80.0) }, 32.0);
        // Canopy starts behind the front wall face (north >= 30), so the aircraft flies
        // through clear air, hits the wall first (CheckObstacles -> Structure), and stops
        // inside the canopy zone where CheckForestCanopy must not overwrite CrashCause.
        var canopy = new ConstantCanopy(60.0, minNorthMeters: 30.0);
        AircraftState state = AircraftState.CreateAirborne(
            d, altitudeMeters: 30.0, speedMs: 120.0, headingRad: 0.0);
        var sim = new AircraftSimulator(
            d, state, FlatGround.Instance, obstacles: wall, forestCanopy: canopy);
        sim.SetGearAndFlaps(0.0, 0.0);

        var controls = new Controls(Throttle: 0.7, GearDown: 0.0);
        for (int i = 0; i < 120; i++)
        {
            sim.Step(controls, Dt);
        }

        Assert.True(sim.Crashed);
        Assert.True(sim.Destroyed);
        Assert.Equal(CrashCause.Structure, sim.CrashCause);
        Assert.False(sim.CrashedIntoCanopy);
    }

    [Fact]
    public void ForestCanopyDeepPlunge_SetsCauseForestCanopy_AndDerivesCrashedIntoCanopy()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var canopy = new ConstantCanopy(30.0);
        AircraftState state = AircraftState.CreateAirborne(
            d, altitudeMeters: 22.0, speedMs: 120.0, headingRad: 0.0);
        var sim = new AircraftSimulator(d, state, FlatGround.Instance, forestCanopy: canopy);
        sim.SetGearAndFlaps(0.0, 0.0);

        sim.Step(new Controls(Throttle: 0.7, GearDown: 0.0), Dt);

        Assert.True(sim.Crashed);
        Assert.True(sim.Destroyed);
        Assert.Equal(CrashCause.ForestCanopy, sim.CrashCause);
        Assert.True(sim.CrashedIntoCanopy);

        // Subsequent steps never clear or alter CrashCause.
        for (int i = 0; i < 60; i++)
        {
            sim.Step(new Controls(Throttle: 0.0, GearDown: 0.0), Dt);
        }
        Assert.Equal(CrashCause.ForestCanopy, sim.CrashCause);
        Assert.True(sim.CrashedIntoCanopy);
    }

    [Fact]
    public void Step_WithCrashCauseCheck_AllocatesZeroBytes()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var wall = new ObstacleIndex(
            new[] { new ObstacleBox(0.0, 5000.0, 0.0, 30.0, 10.0, 0.0, 80.0) }, 32.0);
        var canopy = new ConstantCanopy(20.0);
        var controls = new Controls(Throttle: 0.7, GearDown: 0.0);

        AircraftSimulator MakeSim()
        {
            var s = new AircraftSimulator(
                d, AircraftState.CreateAirborne(d, 500.0, 120.0),
                FlatGround.Instance, obstacles: wall, forestCanopy: canopy);
            s.SetGearAndFlaps(0.0, 0.0);
            return s;
        }

        AircraftSimulator sim = MakeSim();
        for (int i = 0; i < 1_000; i++)
        {
            sim.Step(controls, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => sim = MakeSim(),
            body: () =>
            {
                for (int i = 0; i < 2_000; i++)
                {
                    sim.Step(controls, Dt);
                }
            });

        Assert.Equal(0L, allocated);
        Assert.Equal(CrashCause.None, sim.CrashCause);
    }
}
