using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0012 remaining work 2: ground effect. Within about one span of the terrain the
/// induced drag falls (McCormick's factor φ = (16 h/b)² / (1 + (16 h/b)²)) and the
/// <em>lift-curve slope</em> rises: the ground-effect C_L is the wing's own (attached) C_L
/// scaled by the ratio of the ground-effect to the free-air 3-D lift slopes, faded to zero
/// at h/b ≈ 1. Because the factor multiplies the wing's own C_L, the increment is zero at
/// the zero-lift alpha, has the same sign as C_L at negative alpha, and vanishes in the
/// stalled region. Default strength 0 leaves the pre-spec behaviour byte-identical.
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
    public void GroundEffectLift_FadesToZeroAtOneSpan()
    {
        AircraftDefinition d = Def(1.0);
        double clFree = AeroModel.LiftCoefficient(d, 0.0, 0.0, 0.0);

        // The factor is maximum at the ground and exactly 1 at/above h/b = 1.
        double clGround = AeroModel.LiftCoefficient(d, 0.0, 0.0, 0.0, 0.0);
        double clOne = AeroModel.LiftCoefficient(d, 0.0, 0.0, 0.0, 1.0);
        double clBeyond = AeroModel.LiftCoefficient(d, 0.0, 0.0, 0.0, 1.5);
        Assert.True(clGround > clFree, "the lift factor should be > 1 at the ground");
        Assert.Equal(clFree, clOne, 15);
        Assert.Equal(clFree, clBeyond, 15);
    }

    [Fact]
    public void GroundEffect_IsSmoothAcrossTheFadeoutHeight()
    {
        // No step in CL or CD as the wing crosses h/b = 1: the factor fades with a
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
    public void GroundEffect_FactorNeverBelowOneOrBeyondBound()
    {
        // The factor is always ≥ 1 (the lift magnitude never drops in ground effect) and never
        // exceeds the 2-D limit: the 3-D slope can at most reach the 2-D slope, so the gain is
        // bounded by K = a/(π e AR − a) (the free-air → 2-D slope ratio minus 1). The factor
        // is checked directly (not the absolute ΔC_L, which scales with the base C_L).
        AircraftDefinition d = Def(1.0);
        double piEAr = DeterministicMath.Pi * d.OswaldEfficiency * d.AspectRatio;
        double kMax = d.ClAlphaPerRad / (piEAr - d.ClAlphaPerRad);

        for (int i = 0; i <= 40; i++)
        {
            double hb = i * 0.1; // 0 … 4 spans
            double cl = AeroModel.LiftCoefficient(d, 0.1, 0.0, 0.0, hb);
            double clFree = AeroModel.LiftCoefficient(d, 0.1, 0.0, 0.0);
            double cd = AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0, hb);
            Assert.True(cd >= 0.0, $"drag must never be negative at h/b={hb:F2}");
            Assert.True(cl >= clFree - 1e-12,
                $"the lift factor must never be below 1 at h/b={hb:F2}");
            Assert.True(cl - clFree <= kMax * clFree + 1e-12,
                $"the lift-slope gain must not exceed the 2-D limit at h/b={hb:F2}");
        }
    }

    [Fact]
    public void GroundEffectLift_IsZeroAtTheZeroLiftAlpha()
    {
        // The defect fix: the increment is proportional to the wing's own C_L, so at the
        // zero-lift alpha (C_L = 0) the ground-effect C_L must stay 0 — no additive constant.
        AircraftDefinition d = Def(1.0);
        double alpha0 = -d.Cl0 / d.ClAlphaPerRad; // zero-lift alpha (attached, linear region)

        double clFree = AeroModel.LiftCoefficient(d, alpha0, 0.0, 0.0);
        Assert.True(DeterministicMath.Abs(clFree) < 1e-12,
            $"base C_L at the zero-lift alpha should be 0: {clFree:E3}");

        double clGround = AeroModel.LiftCoefficient(d, alpha0, 0.0, 0.0, 0.0);
        Assert.True(DeterministicMath.Abs(clGround) < 1e-12,
            $"ground-effect C_L at the zero-lift alpha must be 0: {clGround:E3}");
    }

    [Fact]
    public void GroundEffectLift_HasSameSignAsBaseLiftAtNegativeAlpha()
    {
        // The defect fix: at negative alpha the increment must have the same sign as C_L
        // (more negative), not add lift to a nose-down wing.
        AircraftDefinition d = Def(1.0);
        double alpha = -0.1; // attached (|alpha| < stall), negative C_L

        double clFree = AeroModel.LiftCoefficient(d, alpha, 0.0, 0.0);
        double clGround = AeroModel.LiftCoefficient(d, alpha, 0.0, 0.0, 0.1);
        Assert.True(clFree < 0.0, $"base C_L should be negative at negative alpha: {clFree:F6}");
        Assert.True(clGround < clFree,
            $"ground-effect C_L must be more negative: free={clFree:F6} ground={clGround:F6}");
        Assert.True(clGround - clFree < 0.0,
            "the increment must have the same (negative) sign as C_L");
    }

    [Fact]
    public void GroundEffectLift_RatioAtTenthSpanIsWithinTextbookBound()
    {
        // The lift-slope gain at h/b ≈ 0.1 is ~10–11 % for a typical fighter (AR ≈ 5.6,
        // e ≈ 0.8), within the 10–15 % textbook range. The ratio is the ground-effect C_L
        // over the free-air C_L at the same (attached, positive) alpha.
        AircraftDefinition d = Def(1.0);
        double alpha = 0.1;
        double clFree = AeroModel.LiftCoefficient(d, alpha, 0.0, 0.0);
        double clNear = AeroModel.LiftCoefficient(d, alpha, 0.0, 0.0, 0.1);
        double ratio = clNear / clFree;
        Assert.True(ratio > 1.08 && ratio < 1.18,
            $"lift ratio at h/b=0.1 should be within the ~10–15 % textbook bound: {ratio:F5}");
    }

    [Fact]
    public void GroundEffectLift_IncrementIsProportionalToBaseLift()
    {
        // The defect fix: the ground-effect C_L is the base C_L scaled by a factor that
        // depends only on h/b (not alpha), so the ratio is constant across alpha — including
        // the stalled region — rather than an additive constant that would add lift at any
        // alpha (zero-lift, negative, stalled).
        AircraftDefinition d = Def(1.0);
        double[] alphas = { -0.1, 0.0, 0.1, 0.2, 0.5 }; // attached + stalled
        double ratio0 = 0.0;
        foreach (double alpha in alphas)
        {
            double clFree = AeroModel.LiftCoefficient(d, alpha, 0.0, 0.0);
            if (DeterministicMath.Abs(clFree) < 1e-6)
            {
                continue; // skip the near-zero-lift alpha (ratio 0/0)
            }

            double clNear = AeroModel.LiftCoefficient(d, alpha, 0.0, 0.0, 0.1);
            double ratio = clNear / clFree;
            if (ratio0 == 0.0)
            {
                ratio0 = ratio;
            }

            Assert.Equal(ratio0, ratio, 10);
        }
    }

    [Fact]
    public void GroundEffect_DragNeverIncreases()
    {
        // The induced drag is reduced by φ and based on the base C_L, so the ground effect
        // can only lower the drag, never raise it (the textbook behaviour).
        AircraftDefinition d = Def(1.0);
        double cdFree = AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0);
        for (int i = 0; i <= 40; i++)
        {
            double hb = i * 0.1; // 0 … 4 spans
            double cd = AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0, hb);
            Assert.True(cd <= cdFree + 1e-12,
                $"drag must never increase in ground effect at h/b={hb:F2}: ge={cd:F6} free={cdFree:F6}");
        }
    }

    [Fact]
    public void GroundEffectOff_TrajectoryIsBitForBitIdentical()
    {
        // Zero strength keeps the corrected ground-contact trajectory followed by a low pass.
        // The airborne-only compatibility goldens are unchanged by the gear revision.
        // Re-recorded for ADR-0018 (inertial translational integration) and for the spec 0069
        // standstill tyre hold, which changes only the first metres of the ground roll.
        const ulong Golden = 14857729914524185705;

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