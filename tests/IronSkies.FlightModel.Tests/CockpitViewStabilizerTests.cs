using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public sealed class CockpitViewStabilizerTests
{
    [Fact]
    public void DisabledStabilizer_ReturnsExactNormalizedOrientationBitIdentically()
    {
        var stabilizer = new CockpitViewStabilizer();
        Quat q1 = Quat.FromAxisAngle(new Vec3(1.0, 0.3, -0.2), 0.42).Normalized();
        Quat q2 = Quat.FromAxisAngle(new Vec3(0.2, 1.0, 0.1), -0.75).Normalized();

        Assert.Equal(q1, stabilizer.Step(q1, 1.0 / 60.0, stabilizeEnabled: false));
        Assert.Equal(q2, stabilizer.Step(q2, 1.0 / 60.0, stabilizeEnabled: false));
    }

    [Fact]
    public void SteadyOrientation_ConvergesToExactMatch()
    {
        var stabilizer = new CockpitViewStabilizer();
        Quat initial = Quat.Identity;
        Quat target = Quat.FromAxisAngle(Vec3.UnitZ, 0.03).Normalized();

        _ = stabilizer.Step(initial, 1.0 / 60.0, stabilizeEnabled: true);
        Quat current = initial;
        for (int i = 0; i < 120; i++)
        {
            current = stabilizer.Step(target, 1.0 / 60.0, stabilizeEnabled: true);
        }

        double residualRad = CockpitViewStabilizer.AngleBetweenRad(current, target);
        Assert.True(residualRad < 1e-4, $"Expected convergence < 1e-4 rad, got {residualRad:F6}");
    }

    [Fact]
    public void HighFrequencyTurbulenceAndBuffet_AttenuatedByOver75PercentRms()
    {
        var stabilizer = new CockpitViewStabilizer();
        const double dt = 1.0 / 120.0;
        const int steps = 480;
        double sumRawSq = 0.0;
        double sumStabSq = 0.0;

        for (int i = 0; i < steps; i++)
        {
            double t = i * dt;
            double ampRad = 1.2 * DeterministicMath.DegToRad;
            double rollOsc = ampRad * (0.65 * System.Math.Sin(2.0 * System.Math.PI * 10.0 * t)
                + 0.35 * System.Math.Sin(2.0 * System.Math.PI * 18.0 * t + 0.9));
            double pitchOsc = ampRad * 0.7 * System.Math.Cos(2.0 * System.Math.PI * 14.0 * t);

            Quat raw = (Quat.FromAxisAngle(Vec3.UnitX, rollOsc)
                * Quat.FromAxisAngle(Vec3.UnitY, pitchOsc)).Normalized();
            Quat stab = stabilizer.Step(raw, dt, stabilizeEnabled: true);

            if (i >= 60)
            {
                double rawErr = CockpitViewStabilizer.AngleBetweenRad(raw, Quat.Identity);
                double stabErr = CockpitViewStabilizer.AngleBetweenRad(stab, Quat.Identity);
                sumRawSq += rawErr * rawErr;
                sumStabSq += stabErr * stabErr;
            }
        }

        double rmsRaw = System.Math.Sqrt(sumRawSq / (steps - 60));
        double rmsStab = System.Math.Sqrt(sumStabSq / (steps - 60));
        double reduction = 1.0 - rmsStab / rmsRaw;
        Assert.True(reduction > 0.75,
            $"Expected > 75% RMS tremor reduction, got {reduction * 100.0:F1}% (raw={rmsRaw:F5}, stab={rmsStab:F5})");
    }

    [Fact]
    public void RapidManeuver_RespectsMaxLagAngleAndCatchesUp()
    {
        var stabilizer = new CockpitViewStabilizer();
        const double dt = 1.0 / 60.0;
        double maxAngleSeenDeg = 0.0;
        Quat q = Quat.Identity;

        // 90 deg/s continuous roll for 1.5 s.
        for (int i = 0; i < 90; i++)
        {
            q = (Quat.FromAxisAngle(Vec3.UnitX, (90.0 * DeterministicMath.DegToRad) * dt) * q).Normalized();
            Quat stab = stabilizer.Step(q, dt, stabilizeEnabled: true);
            double lagDeg = CockpitViewStabilizer.AngleBetweenRad(stab, q) / DeterministicMath.DegToRad;
            if (lagDeg > maxAngleSeenDeg)
            {
                maxAngleSeenDeg = lagDeg;
            }
        }

        double maxAllowedDeg = CockpitViewStabilizer.MaxLagAngleRad / DeterministicMath.DegToRad + 0.01;
        Assert.True(maxAngleSeenDeg <= maxAllowedDeg,
            $"Expected lag <= {maxAllowedDeg:F2} deg, got {maxAngleSeenDeg:F2} deg");

        // Hold final attitude and verify smooth settle.
        Quat settled = Quat.Identity;
        for (int i = 0; i < 90; i++)
        {
            settled = stabilizer.Step(q, dt, stabilizeEnabled: true);
        }

        Assert.True(CockpitViewStabilizer.AngleBetweenRad(settled, q) < 1e-4);
    }

    [Fact]
    public void NonFiniteInputs_AreGuardedWithoutCorruptingState()
    {
        var stabilizer = new CockpitViewStabilizer();
        Quat valid = Quat.FromAxisAngle(Vec3.UnitY, 0.25).Normalized();
        Quat baseline = stabilizer.Step(valid, 1.0 / 60.0, stabilizeEnabled: true);

        Quat badQuat = new(double.NaN, double.PositiveInfinity, 0.0, 1.0);
        Quat afterBadQ = stabilizer.Step(badQuat, 1.0 / 60.0, stabilizeEnabled: true);
        Assert.Equal(baseline, afterBadQ);

        Quat target = Quat.FromAxisAngle(Vec3.UnitY, 0.5).Normalized();
        Quat afterBadDt = stabilizer.Step(target, double.NaN, stabilizeEnabled: true);
        Assert.Equal(baseline, afterBadDt);
    }

    [Fact]
    public void AllocationProbe_StepAllocatesZeroBytes()
    {
        var stabilizer = new CockpitViewStabilizer();
        Quat q = Quat.FromAxisAngle(Vec3.UnitX, 0.15).Normalized();
        _ = stabilizer.Step(q, 1.0 / 60.0, stabilizeEnabled: true);

        long bytes = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => stabilizer.Reset(),
            body: () =>
            {
                for (int i = 0; i < 600; i++)
                {
                    _ = stabilizer.Step(q, 1.0 / 60.0, stabilizeEnabled: true);
                }
            });

        Assert.Equal(0L, bytes);
    }
}
