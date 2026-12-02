using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0012 remaining work 2: ground effect. Within about one span of the terrain the
/// induced drag falls (McCormick's factor φ = (16 h/b)² / (1 + (16 h/b)²)) and the lift
/// curve gains an increment that fades to zero at h/b ≈ 1. Default strength 0 leaves the
/// pre-spec behaviour byte-identical.
/// </summary>
public class GroundEffectTests
{
    private const double Dt = 1.0 / 240.0;

    private static AircraftDefinition Def(double strength) => new()
    {
        Id = "ge",
        DisplayName = "Ground effect test",
        GroundEffectStrength = strength,
    };

    [Fact]
    public void GroundEffectOff_LeavesCoefficientsUnchanged()
    {
        // Strength 0 (the default): the coefficient must not depend on h/b at all.
        AircraftDefinition d = Def(0.0);
        double clFree = AeroModel.LiftCoefficient(d, 0.1, 0.0, 0.0);
        double clNear = AeroModel.LiftCoefficient(d, 0.1, 0.0, 0.0, 0.1);
        double clFar = AeroModel.LiftCoefficient(d, 0.1, 0.0, 0.0, 2.0);
        Assert.Equal(clFree, clNear, 15);
        Assert.Equal(clFree, clFar, 15);

        double cdFree = AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0);
        double cdNear = AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0, 0.1);
        double cdFar = AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0, 2.0);
        Assert.Equal(cdFree, cdNear, 15);
        Assert.Equal(cdFree, cdFar, 15);
    }

    [Fact]
    public void GroundEffectOn_IncreasesLiftAndReducesDragNearGround()
    {
        AircraftDefinition d = Def(1.0);

        double clNear = AeroModel.LiftCoefficient(d, 0.0, 0.0, 0.0, 0.1);
        double clFar = AeroModel.LiftCoefficient(d, 0.0, 0.0, 0.0, 2.0);
        Assert.True(clNear > clFar,
            $"lift should be higher at h/b=0.1 than h/b=2: near={clNear:F6} far={clFar:F6}");

        double cdNear = AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0, 0.1);
        double cdFar = AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0, 2.0);
        Assert.True(cdNear < cdFar,
            $"induced drag should be lower at h/b=0.1 than h/b=2: near={cdNear:F6} far={cdFar:F6}");
    }

    [Fact]
    public void GroundEffectLiftIncrement_FadesToZeroAtOneSpan()
    {
        AircraftDefinition d = Def(1.0);
        double clFree = AeroModel.LiftCoefficient(d, 0.0, 0.0, 0.0);

        // The increment is maximum at the ground and zero at/above h/b = 1.
        double clGround = AeroModel.LiftCoefficient(d, 0.0, 0.0, 0.0, 0.0);
        double clOne = AeroModel.LiftCoefficient(d, 0.0, 0.0, 0.0, 1.0);
        double clBeyond = AeroModel.LiftCoefficient(d, 0.0, 0.0, 0.0, 1.5);
        Assert.True(clGround > clFree, "the lift increment should be positive at the ground");
        Assert.Equal(clFree, clOne, 15);
        Assert.Equal(clFree, clBeyond, 15);
    }

    [Fact]
    public void GroundEffect_IsSmoothAcrossTheFadeoutHeight()
    {
        // No step in CL or CD as the wing crosses h/b = 1: the increment fades with a
        // smoothstep (C1) and the McCormick factor is smooth, so the change across the
        // fade-out height is tiny compared with the change from free air to the ground.
        AircraftDefinition d = Def(1.0);
        double clStep = DeterministicMath.Abs(
            AeroModel.LiftCoefficient(d, 0.0, 0.0, 0.0, 1.01)
            - AeroModel.LiftCoefficient(d, 0.0, 0.0, 0.0, 0.99));
        double clSpan = DeterministicMath.Abs(
            AeroModel.LiftCoefficient(d, 0.0, 0.0, 0.0, 0.0)
            - AeroModel.LiftCoefficient(d, 0.0, 0.0, 0.0, 2.0));
        Assert.True(clStep < 0.01 * clSpan,
            $"lift should be smooth across h/b=1: step={clStep:E3} span={clSpan:E3}");

        double cdStep = DeterministicMath.Abs(
            AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0, 1.01)
            - AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0, 0.99));
        double cdSpan = DeterministicMath.Abs(
            AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0, 0.0)
            - AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0, 2.0));
        Assert.True(cdStep < 0.05 * cdSpan,
            $"drag should be smooth across h/b=1: step={cdStep:E3} span={cdSpan:E3}");
    }

    [Fact]
    public void GroundEffect_NeverNegativeOrBeyondTextbookLimit()
    {
        AircraftDefinition d = Def(1.0);
        double clFree = AeroModel.LiftCoefficient(d, 0.1, 0.0, 0.0);

        for (int i = 0; i <= 40; i++)
        {
            double hb = i * 0.1; // 0 … 4 spans
            double cl = AeroModel.LiftCoefficient(d, 0.1, 0.0, 0.0, hb);
            double cd = AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0, hb);
            Assert.True(cd >= 0.0, $"drag must never be negative at h/b={hb:F2}");
            Assert.True(cl >= clFree - 1e-12,
                $"the lift increment must never be negative at h/b={hb:F2}");
            // The increment is bounded by the documented maximum (0.1 ΔC_L at strength 1).
            Assert.True(cl - clFree <= 0.1 + 1e-12,
                $"the lift increment must not exceed the textbook bound at h/b={hb:F2}");
        }
    }

    [Fact]
    public void GroundEffectOff_TrajectoryIsBitForBitIdentical()
    {
        // Default strength 0 must reproduce the pre-spec trajectory exactly: a takeoff roll
        // followed by a low pass. The hash is the golden value captured before the change.
        const ulong Golden = 13458062910915085014;

        static ulong Run()
        {
            AircraftDefinition d = AircraftDefinition.TrainingAircraft;
            var sim = new AircraftSimulator(d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);
            for (int i = 0; i < 8 * 240; i++)
            {
                sim.Step(new Controls(Throttle: 1.0, Elevator: 0.15), Dt);
            }

            sim.State.Position = new Vec3(sim.State.Position.X, sim.State.Position.Y, 30.0);
            for (int i = 0; i < 3 * 240; i++)
            {
                sim.Step(new Controls(Throttle: 0.7, Elevator: 0.02), Dt);
            }

            return sim.State.StateHash();
        }

        Assert.Equal(Golden, Run());
    }
}