using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0012 step 6 (goal 2): the compressibility model for aircraft without a 2-D
/// (alpha × Mach) table. Opt-in via <see cref="AircraftDefinition.DragDivergenceMach"/> and
/// <see cref="AircraftDefinition.CriticalMach"/> (both default 0 = off):
/// <list type="bullet">
/// <item>wave drag <c>ΔC_D = WaveDragFactor · (M − M_dd)⁴</c> above <c>M_dd</c> (Korn/Lock
/// fourth-power law), none at/below;</item>
/// <item>a lift-curve-slope loss above <c>M_cr</c> (floored at half);</item>
/// <item>a nose-down Mach-tuck <c>ΔC_m = −MachTuckFactor · (M − M_cr)</c> above <c>M_cr</c>.</item>
/// </list>
/// A 2-D table already carries the Mach variation, so all three are skipped when one is set.
/// Defaults (0) leave the pre-spec path byte-identical.
/// </summary>
public sealed class CompressibilityTests
{
    private static AircraftDefinition Def(
        double criticalMach = 0.0, double dragDivergenceMach = 0.0,
        double waveDragFactor = 20.0, double machTuckFactor = 0.0) => new()
        {
            Id = "comp",
            DisplayName = "Compressibility test",
            CriticalMach = criticalMach,
            DragDivergenceMach = dragDivergenceMach,
            WaveDragFactor = waveDragFactor,
            MachTuckFactor = machTuckFactor,
        };

    [Fact]
    public void DragDivergenceOff_LeavesDragIndependentOfMach()
    {
        // Default DragDivergenceMach 0: the wave-drag term is off, so C_D does not depend on
        // Mach (the linear base C_D is a function of alpha only).
        AircraftDefinition d = Def();
        double cd0 = AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0, double.PositiveInfinity, 0.3);
        double cd1 = AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0, double.PositiveInfinity, 0.85);
        Assert.Equal(cd0, cd1, 15);
    }

    [Fact]
    public void DragDivergenceOn_RisesAsFourthPowerAboveMdd()
    {
        const double Mdd = 0.70;
        const double K = 20.0;
        AircraftDefinition d = Def(dragDivergenceMach: Mdd, waveDragFactor: K);

        double cdMdd = AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0, double.PositiveInfinity, Mdd);
        foreach (double m in new[] { 0.72, 0.78, 0.82, 0.85 })
        {
            double cd = AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0, double.PositiveInfinity, m);
            double expected = K * System.Math.Pow(m - Mdd, 4.0);
            Assert.Equal(expected, cd - cdMdd, 12);
        }
    }

    [Fact]
    public void DragDivergenceOn_NoneAtOrBelowMdd()
    {
        const double Mdd = 0.70;
        AircraftDefinition d = Def(dragDivergenceMach: Mdd, waveDragFactor: 20.0);
        double cdMdd = AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0, double.PositiveInfinity, Mdd);
        foreach (double m in new[] { 0.2, 0.5, 0.69, 0.70 })
        {
            double cd = AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0, double.PositiveInfinity, m);
            Assert.Equal(cdMdd, cd, 15);
        }
    }

    [Fact]
    public void DragDivergence_IsZeroWhenFactorIsZero()
    {
        // A non-zero M_dd with WaveDragFactor 0 must not change the drag.
        AircraftDefinition d = Def(dragDivergenceMach: 0.7, waveDragFactor: 0.0);
        double cd0 = AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0, double.PositiveInfinity, 0.3);
        double cd1 = AeroModel.DragCoefficient(d, 0.1, 0.0, 0.0, 0.0, 0.0, double.PositiveInfinity, 0.85);
        Assert.Equal(cd0, cd1, 15);
    }

    [Fact]
    public void MachTuck_SignAndOnset()
    {
        const double Mcr = 0.70;
        const double Tuck = 0.5;
        AircraftDefinition d = Def(criticalMach: Mcr, machTuckFactor: Tuck);

        // At/below the critical Mach the tuck is zero: C_m is independent of Mach.
        double cmMcr = AeroModel.PitchMomentCoefficient(d, 0.1, 0.0, 0.0, Mcr);
        foreach (double m in new[] { 0.2, 0.5, 0.69, 0.70 })
        {
            double cm = AeroModel.PitchMomentCoefficient(d, 0.1, 0.0, 0.0, m);
            Assert.Equal(cmMcr, cm, 15);
        }

        // Above the critical Mach the increment is nose-down (negative) and linear in (M − M_cr).
        foreach (double m in new[] { 0.75, 0.80, 0.85 })
        {
            double cm = AeroModel.PitchMomentCoefficient(d, 0.1, 0.0, 0.0, m);
            double delta = cm - cmMcr;
            Assert.True(delta < 0.0, $"tuck must be nose-down at M={m}: {delta:F6}");
            Assert.Equal(-Tuck * (m - Mcr), delta, 12);
        }
    }

    [Fact]
    public void MachTuck_IsZeroWhenFactorIsZero()
    {
        AircraftDefinition d = Def(criticalMach: 0.7, machTuckFactor: 0.0);
        double cm0 = AeroModel.PitchMomentCoefficient(d, 0.1, 0.0, 0.0, 0.3);
        double cm1 = AeroModel.PitchMomentCoefficient(d, 0.1, 0.0, 0.0, 0.85);
        Assert.Equal(cm0, cm1, 15);
    }

    [Fact]
    public void LiftSlopeChange_ReducesClAboveCriticalMach()
    {
        const double Mcr = 0.70;
        AircraftDefinition d = Def(criticalMach: Mcr);

        // At/below the critical Mach the lift slope is unchanged.
        double clMcr = AeroModel.LiftCoefficient(d, 0.1, 0.0, 0.0, double.PositiveInfinity, Mcr);
        foreach (double m in new[] { 0.2, 0.5, 0.69, 0.70 })
        {
            double cl = AeroModel.LiftCoefficient(d, 0.1, 0.0, 0.0, double.PositiveInfinity, m);
            Assert.Equal(clMcr, cl, 15);
        }

        // Above the critical Mach the lift is reduced (lift-slope loss).
        foreach (double m in new[] { 0.75, 0.80, 0.85 })
        {
            double cl = AeroModel.LiftCoefficient(d, 0.1, 0.0, 0.0, double.PositiveInfinity, m);
            Assert.True(cl < clMcr, $"lift must fall above M_cr at M={m}: {cl:F6} vs {clMcr:F6}");
        }
    }

    [Fact]
    public void LiftSlopeChange_IsFlooredAtHalf()
    {
        // The lift-slope factor is floored at 0.5, so the C_L ratio never drops below 0.5.
        AircraftDefinition d = Def(criticalMach: 0.5);
        double clRef = AeroModel.LiftCoefficient(d, 0.1, 0.0, 0.0, double.PositiveInfinity, 0.5);
        double clHigh = AeroModel.LiftCoefficient(d, 0.1, 0.0, 0.0, double.PositiveInfinity, 1.2);
        double ratio = clHigh / clRef;
        Assert.True(ratio >= 0.5 - 1e-12, $"lift ratio must not fall below 0.5: {ratio:F4}");
        Assert.Equal(0.5, ratio, 6);
    }

    [Fact]
    public void Compressibility_IsSkippedWhenA2DAbleExists()
    {
        // A 2-D (alpha × Mach) table already carries the Mach variation, so the
        // compressibility corrections must not also apply. Build a 2x2 table and check the
        // coefficients equal the table lookup exactly (no extra lift-slope factor / wave drag).
        var table = new AeroTable(
            new[] { 0.0, 0.1 },
            new[] { 0.4, 0.8 },
            new[,] { { 0.5, 0.4 }, { 1.0, 0.8 } },
            new[,] { { 0.03, 0.08 }, { 0.04, 0.12 } },
            new[,] { { 0.0, 0.0 }, { 0.0, 0.0 } });
        var d = new AircraftDefinition
        {
            Id = "comp2d",
            DisplayName = "Compressibility with 2-D table",
            CriticalMach = 0.5,
            MachTuckFactor = 0.5,
            DragDivergenceMach = 0.5,
            WaveDragFactor = 20.0,
            Table = table,
        };

        double alpha = 0.05;
        double mach = 0.7;
        double cl = AeroModel.LiftCoefficient(d, alpha, 0.0, 0.0, double.PositiveInfinity, mach);
        Assert.Equal(table.ClAt(alpha, mach), cl, 15);

        double cd = AeroModel.DragCoefficient(d, alpha, 0.0, 0.0, 0.0, 0.0, double.PositiveInfinity, mach);
        Assert.Equal(table.CdAt(alpha, mach), cd, 15);

        double cm = AeroModel.PitchMomentCoefficient(d, alpha, 0.0, 0.0, mach);
        Assert.Equal(table.CmAt(alpha, mach), cm, 15);
    }

    [Fact]
    public void CompressibilityOff_LeavesCoefficientsIndependentOfMach()
    {
        // All defaults (CriticalMach 0, DragDivergenceMach 0): C_L, C_D and C_m are
        // independent of Mach (the pre-spec behaviour).
        AircraftDefinition d = Def();
        double cl0 = AeroModel.LiftCoefficient(d, 0.1, 0.0, 0.0, double.PositiveInfinity, 0.3);
        double cl1 = AeroModel.LiftCoefficient(d, 0.1, 0.0, 0.0, double.PositiveInfinity, 0.85);
        Assert.Equal(cl0, cl1, 15);

        double cm0 = AeroModel.PitchMomentCoefficient(d, 0.1, 0.0, 0.0, 0.3);
        double cm1 = AeroModel.PitchMomentCoefficient(d, 0.1, 0.0, 0.0, 0.85);
        Assert.Equal(cm0, cm1, 15);
    }
}