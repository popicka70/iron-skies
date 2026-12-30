using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>Live per-unit mechanical laying, zenith saturation, and fuze-setter dead-time state (Spec 0162).</summary>
public struct AaaTurretState
{
    public double CurrentAzimuthRad;
    public double CurrentElevationRad;
    public double CommandedAzimuthRad;
    public double CommandedElevationRad;
    public double SlewRateUtil01;
    public bool LaidToleranceMet;
    public bool ZenithSaturated;

    // Fuze-setter & breech ramming commit pipeline (heavy guns).
    public bool SalvoCommitted;
    public double DeadTimeRemainingSec;
    public double CommittedAzimuthRad;
    public double CommittedElevationRad;
    public double CommittedFuzeSec;
    public Vec3 CommittedAimPoint;
    public bool CommittedVt;

    // Searchlight beam capture accumulator (searchlights only).
    public double SearchlightCaptureSec;
    public bool SearchlightLocked;
}

/// <summary>
/// Engine-free, deterministic, zero-allocation turret traverse/elevation slew and zenith gimbal-lock
/// kinematics for WW2 heavy guns, light automatic mounts, and searchlights (Spec 0162 / ADR-0069 Pillar 2).
/// </summary>
public static class AaaTurretKinematics
{
    public const double DefaultLaidToleranceRad = 1.5 * DeterministicMath.DegToRad;
    public const double SearchlightCaptureToleranceRad = 3.0 * DeterministicMath.DegToRad;
    public const double DamagedSlewScale = 0.55;

    /// <summary>Wraps an angle to <c>[-pi, pi]</c>.</summary>
    public static double WrapAngleRad(double rad)
    {
        while (rad > DeterministicMath.Pi) rad -= DeterministicMath.TwoPi;
        while (rad < -DeterministicMath.Pi) rad += DeterministicMath.TwoPi;
        return rad;
    }

    /// <summary>Computes ENU azimuth (0 = +North/+Y, +pi/2 = +East/+X) and elevation from a displacement vector.</summary>
    public static void ComputeAngles(Vec3 displacement, out double azRad, out double elRad)
    {
        double rh = DeterministicMath.Sqrt(displacement.X * displacement.X + displacement.Y * displacement.Y);
        azRad = DeterministicMath.Atan2(displacement.X, displacement.Y);
        elRad = DeterministicMath.Atan2(displacement.Z, rh);
    }

    /// <summary>Converts ENU azimuth and elevation angles into a unit direction vector.</summary>
    public static Vec3 DirectionFromAngles(double azRad, double elRad)
    {
        double cosEl = DeterministicMath.Cos(elRad);
        return new Vec3(
            DeterministicMath.Sin(azRad) * cosEl,
            DeterministicMath.Cos(azRad) * cosEl,
            DeterministicMath.Sin(elRad));
    }

    /// <summary>
    /// Computes spherical azimuth and elevation angular rates (rad/s) demanded by a target moving with
    /// velocity <paramref name="estimatedVelocity"/> relative to <paramref name="mountPos"/>.
    /// Azimuth rate diverges as <c>1 / (r * cos(el))</c> near zenith.
    /// </summary>
    public static void ComputeAngularRates(
        Vec3 mountPos,
        Vec3 targetPos,
        Vec3 estimatedVelocity,
        out double azRateRadSec,
        out double elRateRadSec,
        out double losElevRad)
    {
        Vec3 r = targetPos - mountPos;
        double rhSq = r.X * r.X + r.Y * r.Y;
        double rSq = rhSq + r.Z * r.Z;
        if (rSq < 1.0)
        {
            azRateRadSec = 0.0;
            elRateRadSec = 0.0;
            losElevRad = DeterministicMath.HalfPi;
            return;
        }

        double rh = DeterministicMath.Sqrt(rhSq);
        losElevRad = DeterministicMath.Atan2(r.Z, rh);

        // In ENU with az = atan2(X, Y): d(az)/dt = (Y * Vx - X * Vy) / (X^2 + Y^2).
        if (rhSq < 4.0)
        {
            // Target practically straight overhead: horizontal motion causes huge azimuth rate saturation.
            double horizSpeed = DeterministicMath.Sqrt(estimatedVelocity.X * estimatedVelocity.X + estimatedVelocity.Y * estimatedVelocity.Y);
            azRateRadSec = horizSpeed > 1.0 ? 10.0 : 0.0;
        }
        else
        {
            azRateRadSec = (r.Y * estimatedVelocity.X - r.X * estimatedVelocity.Y) / rhSq;
        }

        double rhDot = rh > 1e-3 ? (r.X * estimatedVelocity.X + r.Y * estimatedVelocity.Y) / rh : 0.0;
        elRateRadSec = (rh * estimatedVelocity.Z - r.Z * rhDot) / rSq;
    }

    /// <summary>
    /// Advances a mount's physical azimuth and elevation by <paramref name="dt"/> within mechanical
    /// traverse/elevation limits, enforcing elevation stops and overhead zenith gimbal-lock saturation.
    /// </summary>
    public static void StepSlew(
        ref AaaTurretState state,
        double cmdAzRad,
        double cmdElRad,
        AaaEquipmentSpec spec,
        double speedScale,
        double dt,
        double demandedAzRateRadSec = 0.0,
        double demandedElRateRadSec = 0.0,
        double laidToleranceRad = DefaultLaidToleranceRad)
    {
        state.CommandedAzimuthRad = WrapAngleRad(cmdAzRad);
        state.CommandedElevationRad = cmdElRad;

        if (dt <= 0.0 || speedScale <= 0.0)
        {
            state.LaidToleranceMet = false;
            return;
        }

        double maxTrav = spec.MaxTraverseDegSec * DeterministicMath.DegToRad * speedScale;
        double maxElevRate = spec.MaxElevationDegSec * DeterministicMath.DegToRad * speedScale;
        double minEl = spec.MinElevationDeg * DeterministicMath.DegToRad;
        double maxEl = spec.MaxElevationDeg * DeterministicMath.DegToRad;
        double zenithCone = spec.ZenithDeadConeDeg * DeterministicMath.DegToRad;
        double zenithLimitEl = DeterministicMath.HalfPi - zenithCone;

        double clampedCmdEl = DeterministicMath.Clamp(cmdElRad, minEl, maxEl);

        double azErr = WrapAngleRad(state.CommandedAzimuthRad - state.CurrentAzimuthRad);
        double elErr = clampedCmdEl - state.CurrentElevationRad;

        double maxAzStep = maxTrav * dt;
        double maxElStep = maxElevRate * dt;

        double azStep = DeterministicMath.Clamp(azErr, -maxAzStep, maxAzStep);
        double elStep = DeterministicMath.Clamp(elErr, -maxElStep, maxElStep);

        state.CurrentAzimuthRad = WrapAngleRad(state.CurrentAzimuthRad + azStep);
        state.CurrentElevationRad = DeterministicMath.Clamp(state.CurrentElevationRad + elStep, minEl, maxEl);

        double remAz = DeterministicMath.Abs(WrapAngleRad(state.CommandedAzimuthRad - state.CurrentAzimuthRad));
        double remEl = DeterministicMath.Abs(clampedCmdEl - state.CurrentElevationRad);

        double azUtilStep = maxAzStep > 1e-6 ? DeterministicMath.Abs(azErr) / maxAzStep : 0.0;
        double azUtilRate = maxTrav > 1e-6 ? DeterministicMath.Abs(demandedAzRateRadSec) / maxTrav : 0.0;
        double elUtilRate = maxElevRate > 1e-6 ? DeterministicMath.Abs(demandedElRateRadSec) / maxElevRate : 0.0;
        double util = DeterministicMath.Max(azUtilRate, DeterministicMath.Max(elUtilRate, azUtilStep));
        state.SlewRateUtil01 = DeterministicMath.Clamp(util, 0.0, 4.0);

        bool outOfElevEnvelope = cmdElRad < minEl - 0.005 || cmdElRad > maxEl + 0.005;
        bool inZenithCone = cmdElRad > zenithLimitEl;
        bool rateSaturated = azUtilRate > 1.0 || elUtilRate > 1.0;

        state.ZenithSaturated = inZenithCone || rateSaturated;
        state.LaidToleranceMet = !outOfElevEnvelope
            && !state.ZenithSaturated
            && remAz <= laidToleranceRad
            && remEl <= laidToleranceRad;
    }
}
