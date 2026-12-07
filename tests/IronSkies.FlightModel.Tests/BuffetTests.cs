using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0012 step 6 (goal 3): deterministic buffet and asymmetric wing drop above the
/// stall. Both are opt-in (<see cref="AircraftDefinition.BuffetStrength"/> /
/// <see cref="AircraftDefinition.WingDropStrength"/>, default 0 = off), bounded, and
/// vanish below the stall. The buffet is a deterministic function of the simulation time
/// (a sum of incommensurate sinusoids), so it is reproducible and allocation-free; the
/// wing-drop sign is chosen deterministically from the sideslip angle β.
/// </summary>
public sealed class BuffetTests
{
    private const double Dt = 1.0 / 240.0;

    private static AircraftDefinition Def(double buffet = 0.0, double wingDrop = 0.0) => new()
    {
        Id = "buffet",
        DisplayName = "Buffet test",
        BuffetStrength = buffet,
        WingDropStrength = wingDrop,
    };

    /// <summary>
    /// An airborne state with the given angle of attack and sideslip (identity orientation,
    /// so the body-frame air velocity is the ENU velocity). alpha = atan2(Vz, Vx),
    /// beta = atan2(Vy, √(Vx²+Vz²)).
    /// </summary>
    private static AircraftState StalledState(
        AircraftDefinition d, double alpha, double beta, double speed = 80.0)
    {
        double ca = System.Math.Cos(alpha);
        double sa = System.Math.Sin(alpha);
        double cb = System.Math.Cos(beta);
        double sb = System.Math.Sin(beta);
        return new AircraftState
        {
            Position = new Vec3(0.0, 0.0, 3000.0),
            VelocityEnu = new Vec3(speed * ca * cb, speed * sb, speed * sa * cb),
            Orientation = Quat.Identity,
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };
    }

    [Fact]
    public void BuffetIntensity_IsZeroBelowStall()
    {
        AircraftDefinition d = Def(buffet: 1.0);
        var sim = new AircraftSimulator(d, StalledState(d, 0.0, 0.0)); // alpha 0 < stall
        sim.Step(Controls.Neutral, Dt);
        Assert.Equal(0.0, sim.Telemetry.BuffetIntensity, 15);
    }

    [Fact]
    public void BuffetIntensity_IsPositiveAndBoundedAboveStall()
    {
        AircraftDefinition d = Def(buffet: 0.8);
        var sim = new AircraftSimulator(d, StalledState(d, 0.5, 0.0)); // alpha 0.5 >> stall
        sim.Step(Controls.Neutral, Dt);
        // The intensity is the envelope BuffetStrength * stallBlend; well above the stall the
        // blend is 1, so the intensity equals the strength and never exceeds it.
        Assert.Equal(0.8, sim.Telemetry.BuffetIntensity, 12);
        Assert.True(sim.Telemetry.BuffetIntensity <= d.BuffetStrength + 1e-12);
    }

    [Fact]
    public void Buffet_IsDeterministicAcrossTwoRuns()
    {
        static ulong Run()
        {
            AircraftDefinition d = Def(buffet: 0.7);
            var sim = new AircraftSimulator(d, StalledState(d, 0.5, 0.05));
            for (int i = 0; i < 2 * 240; i++)
            {
                sim.Step(new Controls(Elevator: 0.05, Throttle: 0.5), Dt);
            }

            return sim.State.StateHash();
        }

        Assert.Equal(Run(), Run());
    }

    [Fact]
    public void Buffet_DefaultOff_LeavesIntensityZero()
    {
        AircraftDefinition d = Def(); // both 0
        var sim = new AircraftSimulator(d, StalledState(d, 0.5, 0.0));
        sim.Step(Controls.Neutral, Dt);
        Assert.Equal(0.0, sim.Telemetry.BuffetIntensity, 15);
    }

    [Fact]
    public void Buffet_DoesNotAllocate()
    {
        AircraftDefinition d = Def(buffet: 0.7, wingDrop: 0.5);
        var sim = new AircraftSimulator(d, StalledState(d, 0.5, 0.05));
        var controls = new Controls(Elevator: 0.05, Throttle: 0.5);

        for (int i = 0; i < 5_000; i++)
        {
            sim.Step(controls, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => sim = new AircraftSimulator(d, StalledState(d, 0.5, 0.05)),
            body: () =>
            {
                for (int i = 0; i < 10_000; i++)
                {
                    sim.Step(controls, Dt);
                }
            });
        Assert.True(allocated == 0, $"Step allocated {allocated} bytes over 10 000 ticks");
    }

    [Fact]
    public void WingDrop_ProducesRollTowardTheSideslip()
    {
        // The wing drop is a steady roll moment whose sign is deterministic from β:
        // β > 0 -> roll one way, β < 0 -> the other. Check the resulting roll rate sign.
        AircraftDefinition d = Def(wingDrop: 0.5);

        var simRight = new AircraftSimulator(d, StalledState(d, 0.5, 0.1));
        simRight.Step(Controls.Neutral, Dt);
        double omegaRight = simRight.State.AngularVelocityBody.X;

        var simLeft = new AircraftSimulator(d, StalledState(d, 0.5, -0.1));
        simLeft.Step(Controls.Neutral, Dt);
        double omegaLeft = simLeft.State.AngularVelocityBody.X;

        Assert.True(omegaRight < 0.0, $"β>0 should roll negative: {omegaRight:F6}");
        Assert.True(omegaLeft > 0.0, $"β<0 should roll positive: {omegaLeft:F6}");
    }

    [Fact]
    public void WingDrop_IsZeroBelowStall()
    {
        // Below the stall the wing drop vanishes: with β = 0 there is no dihedral roll
        // either, so the roll rate stays zero.
        AircraftDefinition d = Def(wingDrop: 0.5);
        var sim = new AircraftSimulator(d, StalledState(d, 0.0, 0.0)); // alpha 0 < stall
        sim.Step(Controls.Neutral, Dt);
        Assert.True(DeterministicMath.Abs(sim.State.AngularVelocityBody.X) < 1e-12,
            $"no wing drop below the stall: {sim.State.AngularVelocityBody.X:F6}");
    }

    [Fact]
    public void WingDrop_IsBounded()
    {
        // The roll moment from the wing drop is bounded by WingDropStrength: the roll rate
        // after one step is bounded by qbar*S*b*(|ClBeta*beta| + WingDropStrength)*dt/Ixx.
        AircraftDefinition d = Def(wingDrop: 0.5);
        double alpha = 0.5;
        double beta = 0.1;
        var sim = new AircraftSimulator(d, StalledState(d, alpha, beta));
        sim.Step(Controls.Neutral, Dt);
        double omega = sim.State.AngularVelocityBody.X;

        double speed = 80.0;
        double rho = 1.225; // sea-level-ish; the bound is generous
        double qbar = 0.5 * rho * speed * speed;
        double rollCoefBound = DeterministicMath.Abs(d.ClBetaPerRad * beta) + d.WingDropStrength;
        double bound = qbar * d.WingAreaM2 * d.WingSpanM * rollCoefBound * Dt / d.IxxKgM2;
        Assert.True(DeterministicMath.Abs(omega) <= bound * 1.5 + 1e-9,
            $"roll must be bounded: {omega:F6} vs {bound:F6}");
    }

    [Fact]
    public void WingDrop_DefaultOff_LeavesRollUnchanged()
    {
        // With both strengths 0 the stalled state rolls only from the dihedral effect; the
        // buffet/wing-drop block is skipped entirely, so the roll is the small base value
        // (well below the ~0.5 rad/s the wing drop would add).
        AircraftDefinition d = Def();
        var sim = new AircraftSimulator(d, StalledState(d, 0.5, 0.1));
        sim.Step(Controls.Neutral, Dt);
        double omega = sim.State.AngularVelocityBody.X;
        Assert.True(DeterministicMath.Abs(omega) < 0.05,
            $"only dihedral roll, no wing drop: {omega:F6}");
    }

    [Fact]
    public void Buffet_IsPresentWithA2DAble()
    {
        // A 2-D (alpha × Mach) table carries the stall C_L/C_D/C_m, not the buffet
        // oscillation or the asymmetric wing drop, so those two terms must apply with or
        // without a 2-D table (only the compressibility terms are redundant with a Mach
        // table). Build a 2-D table covering the stalled alpha and check the buffet is
        // present (intensity > 0).
        var table = new AeroTable(
            new[] { 0.0, 0.3, 0.6 },
            new[] { 0.4, 0.8 },
            new[,] { { 0.5, 0.4 }, { 1.0, 0.8 }, { 1.5, 1.2 } },
            new[,] { { 0.03, 0.04 }, { 0.04, 0.06 }, { 0.08, 0.12 } },
            new[,] { { 0.0, 0.0 }, { 0.0, 0.0 }, { 0.0, 0.0 } });
        var d = new AircraftDefinition
        {
            Id = "buffet2d",
            DisplayName = "Buffet with 2-D table",
            BuffetStrength = 0.7,
            Table = table,
        };

        var sim = new AircraftSimulator(d, StalledState(d, 0.5, 0.0)); // alpha 0.5 >> stall
        sim.Step(Controls.Neutral, Dt);

        // The buffet envelope is BuffetStrength * stallBlend; well above the stall the blend
        // is 1, so the intensity equals the strength (the 2-D table does not suppress it).
        Assert.Equal(0.7, sim.Telemetry.BuffetIntensity, 12);
        Assert.True(sim.Telemetry.BuffetIntensity > 0.0,
            "buffet must be present with a 2-D table");
    }

    [Fact]
    public void WingDrop_IsPresentWithA2DAble()
    {
        // The wing drop must also apply with a 2-D table (the table carries C_L/C_D/C_m,
        // not the asymmetric wing drop). With only the wing drop enabled (no buffet to mask
        // the roll), β > 0 must roll negative.
        var table = new AeroTable(
            new[] { 0.0, 0.3, 0.6 },
            new[] { 0.4, 0.8 },
            new[,] { { 0.5, 0.4 }, { 1.0, 0.8 }, { 1.5, 1.2 } },
            new[,] { { 0.03, 0.04 }, { 0.04, 0.06 }, { 0.08, 0.12 } },
            new[,] { { 0.0, 0.0 }, { 0.0, 0.0 }, { 0.0, 0.0 } });
        var d = new AircraftDefinition
        {
            Id = "wingdrop2d",
            DisplayName = "Wing drop with 2-D table",
            WingDropStrength = 0.5,
            Table = table,
        };

        var sim = new AircraftSimulator(d, StalledState(d, 0.5, 0.05)); // alpha 0.5 >> stall
        sim.Step(Controls.Neutral, Dt);

        // The wing drop rolls negative for β > 0 (the 2-D table does not suppress it).
        Assert.True(sim.State.AngularVelocityBody.X < 0.0,
            $"wing drop must roll with a 2-D table: {sim.State.AngularVelocityBody.X:F6}");
    }
}