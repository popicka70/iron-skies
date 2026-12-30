using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>Evaluated sensor accuracy and best active tracker metadata for a battery (zero alloc).</summary>
public readonly record struct AaaSensorMeasurementSpec(
    AaaSensorState State,
    double RangeSigmaM,
    double AngleSigmaRad,
    double DirectorSmoothSec,
    double AcquisitionSec,
    Vec3 SensorPosition);

/// <summary>
/// Engine-free, deterministic, zero-allocation WW2 AAA sensor physics (Spec 0162 / ADR-0069 Pillar 2):
/// radar ground-clutter blind floors, stereoscopic quadratic $R^2$ optical range error, sun glare,
/// searchlight beam capture restoring <see cref="AaaSensorTier.OpticalDirector"/> (not radar tier),
/// and 3D noisy position observation generation.
/// </summary>
public static class AaaSensorTracker
{
    /// <summary>Field combat stereoscopic acuity (~24 arcsec = 1.15e-4 rad) matching Em 4m R tables.</summary>
    public const double FieldStereoAcuityRad = 1.15e-4;
    public const double SunGlareConeCos = 0.9659258262890683; // cos(15 deg)
    public const double DefaultOpticalAngleSigmaRad = 0.12 * DeterministicMath.DegToRad;
    public const double DefaultBarrageRangeSigmaM = 160.0;
    public const double DefaultBarrageAngleSigmaRad = 1.8 * DeterministicMath.DegToRad;

    /// <summary>
    /// Returns true if a radar unit is clear of its low-altitude ground-clutter blind floor
    /// (<c>elevDeg &gt;= radarMinElevDeg</c> and <c>targetAglM &gt;= radarMinAglM</c>).
    /// </summary>
    public static bool IsRadarClutterClear(
        AaaEquipmentSpec radarSpec,
        Vec3 radarPos,
        Vec3 targetPos,
        double targetAglM)
    {
        if (!double.IsFinite(targetAglM))
        {
            targetAglM = targetPos.Z - radarPos.Z;
        }

        if (targetAglM < radarSpec.RadarMinAglM)
        {
            return false;
        }

        Vec3 disp = targetPos - radarPos;
        double rh = DeterministicMath.Sqrt(disp.X * disp.X + disp.Y * disp.Y);
        double elevDeg = DeterministicMath.Atan2(disp.Z, rh) * (180.0 / DeterministicMath.Pi);
        return elevDeg >= radarSpec.RadarMinElevDeg;
    }

    /// <summary>
    /// Computes quadratic stereoscopic range standard deviation $\sigma_R(R) = R^2 \epsilon / (B \cdot M)$,
    /// yielding ~11 m @ 3 km, ~43 m @ 6 km, and ~97 m @ 9 km for a German Em 4m R (B = 4 m, M = 24x).
    /// </summary>
    public static double ComputeStereoRangeSigmaM(
        double slantRangeM,
        double stereoBaseM,
        double stereoMagnification,
        bool sunGlare)
    {
        double bm = DeterministicMath.Max(12.0, stereoBaseM * stereoMagnification);
        double sigma = (slantRangeM * slantRangeM * FieldStereoAcuityRad) / bm;
        sigma = DeterministicMath.Clamp(sigma, 4.0, 350.0);
        return sunGlare ? sigma * 2.2 : sigma;
    }

    /// <summary>Checks whether viewing along <paramref name="losDirection"/> looks within 15° of the sun.</summary>
    public static bool IsInSunGlare(Vec3 losDirection, double sunElevationDeg, double sunAzimuthRad = DeterministicMath.Pi)
    {
        if (sunElevationDeg < 3.0 || sunElevationDeg > 80.0 || losDirection.Z <= 0.0)
        {
            return false;
        }

        // Fast hemisphere reject for default southern sun (az = pi -> -North / -Y).
        if (sunAzimuthRad == DeterministicMath.Pi && losDirection.Y >= 0.0)
        {
            return false;
        }

        double sunElRad = sunElevationDeg * DeterministicMath.DegToRad;
        Vec3 sunDir = AaaTurretKinematics.DirectionFromAngles(sunAzimuthRad, sunElRad);
        return losDirection.NormalizedOrZero().Dot(sunDir) >= SunGlareConeCos;
    }

    /// <summary>
    /// Generates a deterministic 3D noisy sensor position measurement $\tilde{\mathbf{p}} = \mathbf{p} + \boldsymbol{\varepsilon}$
    /// decomposed into radial range noise and transverse angular noise (0 B alloc).
    /// </summary>
    public static Vec3 SampleNoisyPosition(
        Vec3 sensorPos,
        Vec3 trueTargetPos,
        double rangeSigmaM,
        double angleSigmaRad,
        ref DeterministicRandom rng,
        out double combinedSigmaM)
    {
        Vec3 rel = trueTargetPos - sensorPos;
        double range = rel.Length;
        if (range < 1.0)
        {
            combinedSigmaM = DeterministicMath.Max(10.0, rangeSigmaM);
            return trueTargetPos;
        }

        Vec3 u = rel * (1.0 / range);
        // Build orthonormal transverse basis (right, up) perpendicular to u.
        Vec3 refUp = DeterministicMath.Abs(u.Z) < 0.95 ? Vec3.UnitZ : Vec3.UnitX;
        Vec3 right = Vec3.Cross(u, refUp).NormalizedOrZero();
        Vec3 up = Vec3.Cross(right, u);

        double transSigma = range * angleSigmaRad;
        combinedSigmaM = DeterministicMath.Sqrt(rangeSigmaM * rangeSigmaM + transSigma * transSigma);

        double nr = SampleNormal(rangeSigmaM, ref rng);
        double nt1 = SampleNormal(transSigma, ref rng);
        double nt2 = SampleNormal(transSigma, ref rng);
        return trueTargetPos + u * nr + right * nt1 + up * nt2;
    }

    /// <summary>Resolves AGL height of a target above ground (using explicit AGL if finite, else site Z).</summary>
    public static double ResolveTargetAglM(in AaaAircraftTarget target, double siteGroundZ) =>
        double.IsFinite(target.AltitudeAglM) ? target.AltitudeAglM : (target.Position.Z - siteGroundZ);

    /// <summary>Deterministic Box-Muller normal sample (0 B alloc).</summary>
    public static double SampleNormal(double sigma, ref DeterministicRandom rng)
    {
        if (sigma <= 0.0)
        {
            return 0.0;
        }

        double u1 = DeterministicMath.Max(1e-9, rng.NextDouble());
        double u2 = rng.NextDouble();
        double mag = DeterministicMath.Sqrt(-2.0 * DeterministicMath.Log(u1));
        return mag * DeterministicMath.Cos(DeterministicMath.TwoPi * u2) * sigma;
    }
}
