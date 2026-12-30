using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>Outcome of evaluating one AAA airburst against one aircraft (zero alloc).</summary>
public readonly record struct AaaFragmentationResult(
    bool InCoreBlast,
    int FragmentHits,
    double DistanceM,
    double NormalizedDamage,
    double TurbulenceImpulseMs,
    double MaxRadiusM);

/// <summary>
/// Stochastic $1/r^2$ equatorial Poisson fragmentation and Hopkinson–Cranz blast turbulence model
/// for heavy timed/VT AAA shells and medium *Zerleger* self-destruct puffs (Spec 0161 / ADR-0069 Pillar 1).
/// Strictly uses IEEE 754 <see cref="double"/>, <see cref="DeterministicMath"/>, and <see cref="DeterministicRandom"/>;
/// allocates 0 B.
/// </summary>
public static class AaaFragmentationModel
{
    public const int MaxSampledFragments = 24;
    public const double DefaultFighterProjectedAreaM2 = 15.0;

    /// <summary>Inner blast-overpressure + dense fragmentation radius (metres) by caliber.</summary>
    public static double CoreBlastRadiusM(double caliberMm) =>
        caliberMm >= 120.0 ? 16.0
        : caliberMm >= 100.0 ? 14.0
        : caliberMm >= 75.0 ? 12.0
        : caliberMm >= 35.0 ? 4.0
        : 2.5;

    /// <summary>Maximum outer shrapnel hazard radius (metres) by caliber.</summary>
    public static double MaxFragmentRadiusM(double caliberMm) =>
        caliberMm >= 120.0 ? 130.0
        : caliberMm >= 100.0 ? 115.0
        : caliberMm >= 75.0 ? 95.0
        : caliberMm >= 35.0 ? 6.0
        : 4.0;

    /// <summary>Aerodynamic velocity-decay length $L_{\text{frag}}$ (metres) for steel splinters.</summary>
    public static double FragmentDecayLengthM(double caliberMm) =>
        caliberMm >= 120.0 ? 52.0
        : caliberMm >= 100.0 ? 44.0
        : caliberMm >= 75.0 ? 36.0
        : 6.0;

    /// <summary>Effective penetrating fragment count $N_{\text{eff}} \propto m_{\text{shell}}^{0.85}$.</summary>
    public static double EffectiveFragmentCount(double shellMassKg, double caliberMm)
    {
        if (caliberMm >= 75.0)
        {
            double ratio = DeterministicMath.Max(1.0, shellMassKg) / 9.24;
            return 900.0 * DeterministicMath.Pow(ratio, 0.85);
        }

        double lightRatio = DeterministicMath.Max(0.05, shellMassKg) / 0.90;
        return 35.0 * DeterministicMath.Pow(lightRatio, 0.80);
    }

    /// <summary>
    /// Estimates an aircraft's mean projected presentation area ($m^2$) from its 32-part OBB layout
    /// or target wingspan/class metadata (zero alloc), defaulting to <see cref="DefaultFighterProjectedAreaM2"/> (<c>15 m²</c>).
    /// </summary>
    public static double EstimateProjectedAreaM2(in AaaAircraftTarget target)
    {
        if (target.HitboxLayout is { Volumes.Length: > 0 })
        {
            return EstimateProjectedAreaM2(target.HitboxLayout);
        }

        if (target.WingspanM > 4.0 && double.IsFinite(target.WingspanM))
        {
            // Single-engine fighter (~10.5 m) -> ~15 m²; B-17G (31.6 m) -> ~80 m².
            return DeterministicMath.Clamp(0.08 * target.WingspanM * target.WingspanM, 12.0, 95.0);
        }

        return target.IsMultiEngine ? 65.0 : DefaultFighterProjectedAreaM2;
    }

    /// <summary>
    /// Estimates an aircraft's mean projected presentation area ($m^2$) from its 32-part OBB layout
    /// (zero alloc), defaulting to <see cref="DefaultFighterProjectedAreaM2"/> (<c>15 m²</c>).
    /// </summary>
    public static double EstimateProjectedAreaM2(AirframeHitboxLayout? layout)
    {
        if (layout is null || layout.Volumes.Length == 0)
        {
            return DefaultFighterProjectedAreaM2;
        }

        double minX = double.PositiveInfinity, maxX = double.NegativeInfinity;
        double minY = double.PositiveInfinity, maxY = double.NegativeInfinity;
        double minZ = double.PositiveInfinity, maxZ = double.NegativeInfinity;
        DamagePartVolume[] vols = layout.Volumes;
        for (int i = 0; i < vols.Length; i++)
        {
            Vec3 c = vols[i].CenterBody;
            Vec3 h = vols[i].HalfExtentsBody;
            if (c.X - h.X < minX) minX = c.X - h.X;
            if (c.X + h.X > maxX) maxX = c.X + h.X;
            if (c.Y - h.Y < minY) minY = c.Y - h.Y;
            if (c.Y + h.Y > maxY) maxY = c.Y + h.Y;
            if (c.Z - h.Z < minZ) minZ = c.Z - h.Z;
            if (c.Z + h.Z > maxZ) maxZ = c.Z + h.Z;
        }

        double lenX = DeterministicMath.Max(2.0, maxX - minX);
        double spanY = DeterministicMath.Max(2.0, maxY - minY);
        double heightZ = DeterministicMath.Max(1.0, maxZ - minZ);
        return DeterministicMath.Clamp(0.11 * spanY * lenX + 0.22 * lenX * heightZ, 10.0, 95.0);
    }

    /// <summary>
    /// Computes Hopkinson–Cranz scaled blast turbulence delta-V impulse (m/s):
    /// yields &lt;= 5.0 m/s at 10 m and &lt;= 0.5 m/s at 40 m for an 88 mm (0.87 kg TNT) shell.
    /// </summary>
    public static double ComputeTurbulenceImpulseMs(double distanceM, double explosiveMassKg)
    {
        if (!double.IsFinite(distanceM) || explosiveMassKg <= 0.0)
        {
            return 0.0;
        }

        double r = DeterministicMath.Max(1.0, distanceM);
        double wCubeRoot = DeterministicMath.Pow(DeterministicMath.Max(0.02, explosiveMassKg), 1.0 / 3.0);
        double scaledDist = r / wCubeRoot;
        double dv = 380.0 / (scaledDist * scaledDist);
        return DeterministicMath.Clamp(dv, 0.0, 12.0);
    }

    /// <summary>
    /// Computes expected penetrating fragment count $\lambda$ at distance $r$ including equatorial
    /// shell-body spray factor $f_{\text{aspect}}(\theta) = 0.45 + 0.90 \sin^2\theta$.
    /// </summary>
    public static double ComputeExpectedFragmentHits(
        Vec3 burstPosition,
        Vec3 shellVelocityDirection,
        Vec3 aircraftPosition,
        double caliberMm,
        double shellMassKg,
        double projectedAreaM2,
        out double distanceM)
    {
        Vec3 rel = aircraftPosition - burstPosition;
        distanceM = rel.Length;
        double maxR = MaxFragmentRadiusM(caliberMm);
        if (!double.IsFinite(distanceM) || distanceM > maxR)
        {
            return 0.0;
        }

        double rEff = DeterministicMath.Max(1.5, distanceM);
        double sinSq = 0.6666666666666666; // isotropic fallback if velocity unknown
        if (distanceM > 1e-4 && shellVelocityDirection.LengthSquared > 0.25)
        {
            Vec3 toAc = rel * (1.0 / distanceM);
            Vec3 axis = shellVelocityDirection.NormalizedOrZero();
            double cosT = DeterministicMath.Clamp(toAc.Dot(axis), -1.0, 1.0);
            sinSq = DeterministicMath.Max(0.0, 1.0 - cosT * cosT);
        }

        double fAspect = 0.45 + 0.90 * sinSq;
        double nEff = EffectiveFragmentCount(shellMassKg, caliberMm);
        double lFrag = FragmentDecayLengthM(caliberMm);
        double solidFrac = projectedAreaM2 / (4.0 * DeterministicMath.Pi * rEff * rEff);
        return nEff * solidFrac * DeterministicMath.Exp(-rEff / lFrag) * fAspect;
    }

    /// <summary>
    /// Evaluates one airburst detonation against an aircraft, sampling $K \sim \text{Poisson}(\lambda)$
    /// deterministically (0 B alloc). Returns <c>FragmentHits == 0 &amp;&amp; !InCoreBlast</c> for a miss.
    /// </summary>
    public static AaaFragmentationResult EvaluateBurst(
        Vec3 burstPosition,
        Vec3 shellVelocityDirection,
        Vec3 aircraftPosition,
        double caliberMm,
        double shellMassKg,
        double explosiveMassKg,
        double baseDirectDamage,
        double projectedAreaM2,
        ref DeterministicRandom rng)
    {
        double maxR = MaxFragmentRadiusM(caliberMm);
        double lambda = ComputeExpectedFragmentHits(
            burstPosition,
            shellVelocityDirection,
            aircraftPosition,
            caliberMm,
            shellMassKg,
            projectedAreaM2,
            out double distM);

        if (!double.IsFinite(distM) || distM > maxR)
        {
            return new AaaFragmentationResult(false, 0, distM, 0.0, 0.0, maxR);
        }

        double coreR = CoreBlastRadiusM(caliberMm);
        bool inCore = distM <= coreR;
        int hits = SamplePoisson(lambda, ref rng);
        if (inCore && hits < 3 && caliberMm >= 75.0)
        {
            hits = 3;
        }

        if (!inCore && hits == 0)
        {
            return new AaaFragmentationResult(false, 0, distM, 0.0, 0.0, maxR);
        }

        double turb = ComputeTurbulenceImpulseMs(distM, explosiveMassKg);
        double normDamage;
        if (inCore)
        {
            double u = 1.0 - distM / DeterministicMath.Max(1.0, coreR);
            normDamage = DeterministicMath.Clamp(baseDirectDamage * (0.65 + 0.85 * u), 0.12, 1.0);
        }
        else
        {
            double distAtten = DeterministicMath.Clamp(1.0 - distM / maxR, 0.15, 1.0);
            double perFrag = (caliberMm >= 75.0 ? 0.065 : 0.030) * (0.55 + 0.45 * distAtten);
            normDamage = DeterministicMath.Clamp(hits * perFrag, 0.02, 0.75);
        }

        return new AaaFragmentationResult(inCore, hits, distM, normDamage, turb, maxR);
    }

    /// <summary>Exact deterministic Knuth Poisson sampler capped at <see cref="MaxSampledFragments"/> (0 B alloc).</summary>
    public static int SamplePoisson(double lambda, ref DeterministicRandom rng)
    {
        if (lambda <= 0.0 || !double.IsFinite(lambda))
        {
            return 0;
        }

        double clamped = DeterministicMath.Min(lambda, MaxSampledFragments);
        double threshold = DeterministicMath.Exp(-clamped);
        int k = 0;
        double p = 1.0;
        while (k < MaxSampledFragments)
        {
            p *= DeterministicMath.Max(1e-12, rng.NextDouble());
            if (p <= threshold)
            {
                break;
            }
            k++;
        }

        return k;
    }
}
