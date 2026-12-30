using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>Surviving sensor quality driving AAA ballistic burst dispersion (ADR-0035).</summary>
public enum AaaSensorTier : byte
{
    /// <summary>All radars, directors, and illuminating searchlights lost: 90–160 m fixed box.</summary>
    DegradedBarrage = 0,

    /// <summary>Clear-weather optical director / predictor only: 35–55 m sigma.</summary>
    OpticalDirector = 1,

    /// <summary>Fire-control radar or night searchlight lock: 18–35 m sigma.</summary>
    FireControlRadar = 2,
}

/// <summary>Deterministic 3D lead-intercept solution computed by <see cref="AaaBallisticsSolver"/>.</summary>
public readonly record struct AaaInterceptSolution(
    bool Valid,
    Vec3 AimDirection,
    Vec3 AimPoint,
    double FlightTimeSeconds,
    double SlantRangeM,
    double DispersionSigmaM,
    AaaSensorTier SensorTier);

/// <summary>
/// Pure, engine-free, deterministic 3D ballistic lead solver for heavy timed-fuze AAA
/// (<c>ToF 8–18 s</c>) and light automatic tracer guns (Spec 0065 / ADR-0035).
/// Strictly uses <see cref="double"/> and <see cref="DeterministicMath"/>; allocates 0 B.
/// </summary>
public static class AaaBallisticsSolver
{
    public const double GravityMs2 = 9.80665;
    public const double HeavyMinTimeOfFlightSec = 1.5;
    public const double HeavyMaxTimeOfFlightSec = 45.0;
    public const double LightMinTimeOfFlightSec = 0.05;
    public const double LightMaxTimeOfFlightSec = 9.0;

    public const double RadarSigmaMinM = 18.0;
    public const double RadarSigmaMaxM = 35.0;
    public const double OpticalSigmaMinM = 35.0;
    public const double OpticalSigmaMaxM = 55.0;
    public const double BarrageSigmaMinM = 90.0;
    public const double BarrageSigmaMaxM = 160.0;

    public const double DefaultLethalRadiusM = 45.0;
    public const double DefaultLightRadiusM = 90.0;

    private const int FixedPointIterations = 6;

    /// <summary>
    /// Computes dispersion standard deviation (metres) strictly from surviving sensor tier
    /// and slant range.
    /// </summary>
    public static double ComputeDispersionSigmaM(AaaSensorTier tier, double slantRangeM)
    {
        double rangeNorm = DeterministicMath.Clamp((slantRangeM - 1000.0) / 10000.0, 0.0, 1.0);
        return tier switch
        {
            AaaSensorTier.FireControlRadar => DeterministicMath.Lerp(RadarSigmaMinM, RadarSigmaMaxM, rangeNorm),
            AaaSensorTier.OpticalDirector => DeterministicMath.Lerp(OpticalSigmaMinM, OpticalSigmaMaxM, rangeNorm),
            _ => DeterministicMath.Lerp(BarrageSigmaMinM, BarrageSigmaMaxM, rangeNorm),
        };
    }

    /// <summary>
    /// Solves the 3D wind-, gravity-, and drag-compensated timed-fuze intercept point.
    /// Heavy AAA enforces <c>8.0–18.0 s</c> flight-time envelopes so maneuvering aircraft
    /// naturally defeat the predicted burst point.
    /// </summary>
    public static AaaInterceptSolution SolveIntercept(
        Vec3 gunPosition,
        Vec3 targetPosition,
        Vec3 targetVelocity,
        Vec3 windVelocity,
        double muzzleVelocityMs,
        double dragPerMeter,
        double minRangeM,
        double maxRangeM,
        double minAltM,
        double maxAltM,
        bool isHeavyTimedFuze,
        AaaSensorTier sensorTier)
    {
        if (muzzleVelocityMs <= 1.0)
        {
            return default;
        }

        Vec3 rel = targetPosition - gunPosition;
        double currentRange = rel.Length;
        double targetAltAboveGun = targetPosition.Z - gunPosition.Z;
        if (!double.IsFinite(currentRange) || currentRange < minRangeM || currentRange > maxRangeM)
        {
            return default;
        }
        if (targetAltAboveGun < minAltM || targetAltAboveGun > maxAltM)
        {
            return default;
        }

        double tMin = isHeavyTimedFuze ? HeavyMinTimeOfFlightSec : LightMinTimeOfFlightSec;
        double tMax = isHeavyTimedFuze ? HeavyMaxTimeOfFlightSec : LightMaxTimeOfFlightSec;

        double tof = DeterministicMath.Clamp(currentRange / muzzleVelocityMs, tMin, tMax);
        Vec3 predicted = targetPosition;
        Vec3 aimVec = rel;
        double effRange = currentRange;

        for (int iter = 0; iter < FixedPointIterations; iter++)
        {
            predicted = targetPosition + targetVelocity * tof;
            Vec3 d = predicted - gunPosition;
            // Subtract wind drift accumulated by shell and compensate gravity drop (+Z up in ENU).
            Vec3 windShift = windVelocity * tof;
            Vec3 gravShift = new(0.0, 0.0, 0.5 * GravityMs2 * tof * tof);
            aimVec = d - windShift + gravShift;
            effRange = d.Length;

            double avgSpeed = muzzleVelocityMs * DeterministicMath.Exp(-dragPerMeter * effRange * 0.5);
            if (avgSpeed < 120.0)
            {
                avgSpeed = 120.0;
            }

            double nextTof = effRange / avgSpeed;
            tof = DeterministicMath.Clamp(nextTof, tMin, tMax);
        }

        double finalRange = (predicted - gunPosition).Length;
        if (finalRange < minRangeM * 0.85 || finalRange > maxRangeM * 1.15)
        {
            return default;
        }

        // For degraded barrage mode, suppress fine velocity lead into a coarser fixed-box prediction.
        if (sensorTier == AaaSensorTier.DegradedBarrage && isHeavyTimedFuze)
        {
            predicted = targetPosition + targetVelocity * (tof * 0.5);
            aimVec = (predicted - gunPosition) - windVelocity * tof + new Vec3(0.0, 0.0, 0.5 * GravityMs2 * tof * tof);
        }

        Vec3 aimDir = aimVec.NormalizedOrZero();
        double sigma = ComputeDispersionSigmaM(sensorTier, finalRange);
        return new AaaInterceptSolution(
            Valid: true,
            AimDirection: aimDir,
            AimPoint: predicted,
            FlightTimeSeconds: tof,
            SlantRangeM: finalRange,
            DispersionSigmaM: sigma,
            SensorTier: sensorTier);
    }

    /// <summary>
    /// Samples a deterministic 3D Gaussian burst offset (mean 0, std-dev <paramref name="sigmaM"/>)
    /// using <see cref="DeterministicMath"/> only.
    /// </summary>
    public static Vec3 SampleGaussianOffset(double sigmaM, ref DeterministicRandom rng)
    {
        if (sigmaM <= 0.0)
        {
            return Vec3.Zero;
        }

        double u1 = DeterministicMath.Max(1e-9, rng.NextDouble());
        double u2 = rng.NextDouble();
        double u3 = DeterministicMath.Max(1e-9, rng.NextDouble());
        double u4 = rng.NextDouble();

        double r1 = DeterministicMath.Sqrt(-2.0 * DeterministicMath.Log(u1));
        double t1 = DeterministicMath.TwoPi * u2;
        double gx = r1 * DeterministicMath.Cos(t1);
        double gy = r1 * DeterministicMath.Sin(t1);

        double r2 = DeterministicMath.Sqrt(-2.0 * DeterministicMath.Log(u3));
        double t2 = DeterministicMath.TwoPi * u4;
        // Vertical fuze dispersion is slightly tighter than horizontal slant error.
        double gz = r2 * DeterministicMath.Cos(t2) * 0.65;

        return new Vec3(gx * sigmaM, gy * sigmaM, gz * sigmaM);
    }

    /// <summary>
    /// Evaluates heavy timed-fuze shrapnel damage and blast turbulence impulse at distance
    /// <c>|aircraftPos - burstPos|</c>. Lethal/moderate within <paramref name="lethalRadiusM"/>
    /// (default <c>45 m</c>), light fragmentation within <paramref name="lightRadiusM"/>
    /// (default <c>90 m</c>).
    /// </summary>
    public static double EvaluateAirburstShrapnel(
        Vec3 burstPosition,
        Vec3 aircraftPosition,
        double lethalRadiusM,
        double lightRadiusM,
        double directDamage,
        out double distanceM,
        out double turbulenceImpulseMs)
    {
        distanceM = (aircraftPosition - burstPosition).Length;
        turbulenceImpulseMs = 0.0;
        if (!double.IsFinite(distanceM) || directDamage <= 0.0 || lightRadiusM <= 0.0)
        {
            return 0.0;
        }

        if (distanceM > lightRadiusM)
        {
            return 0.0;
        }

        if (distanceM <= lethalRadiusM && lethalRadiusM > 0.0)
        {
            double u = 1.0 - distanceM / lethalRadiusM;
            double severity = DeterministicMath.Pow(DeterministicMath.Clamp(u, 0.0, 1.0), 1.35);
            turbulenceImpulseMs = DeterministicMath.Clamp(12.0 * (0.35 + 0.65 * u), 0.0, 12.0);
            return directDamage * severity;
        }

        double denom = DeterministicMath.Max(1.0, lightRadiusM - lethalRadiusM);
        double outer = DeterministicMath.Clamp(1.0 - (distanceM - lethalRadiusM) / denom, 0.0, 1.0);
        turbulenceImpulseMs = 3.2 * outer;
        return directDamage * 0.28 * outer;
    }
}
