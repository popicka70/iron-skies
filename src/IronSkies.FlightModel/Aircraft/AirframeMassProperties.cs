using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Event-driven airframe mass, CoG shift, and SPD-projected Steiner parallel-axis inertia
/// adjustment cached whenever <see cref="AirframeDamageState.DetachedMask"/> changes
/// (ADR-0020, Spec 0156). Uses measured <c>damage.json</c> centroids when available while
/// preserving intact datum and per-part mass fractions. Zero allocations in Step.
/// </summary>
internal sealed class AirframeMassProperties
{
    private const double MinRemainingMassFraction = 0.30;
    private const double MaxDetachedMassFraction = 0.70;
    private const double MinDiagonalInertiaFraction = 0.25;
    private const double MinCholeskyRelativeMargin = 1e-3; // strictly > 1e-4

    private readonly record struct MassPartEntry(
        AirframePartId PartId,
        double MassFraction,
        Vec3 CenterBody);

    private readonly double _emptyMassKg;
    private readonly MassPartEntry[] _parts;
    private readonly double _baseDiagX;
    private readonly double _baseDiagY;
    private readonly double _baseDiagZ;
    private readonly double _maxCogShiftRadiusM;

    private uint _cachedDetachedMask;
    private double _detachedMassKg;
    private Vec3 _detachedFirstMoment;
    private InertiaTensor _detachedInertiaAtDatum;

    public AirframeMassProperties(AircraftDefinition definition, AirframeHitboxLayout layout)
    {
        _emptyMassKg = definition.EmptyMassKg;
        _baseDiagX = definition.IxxKgM2;
        _baseDiagY = definition.IyyKgM2;
        _baseDiagZ = definition.IzzKgM2;
        _maxCogShiftRadiusM = DeterministicMath.Max(2.0, layout.BoundingRadiusM * 0.65);

        DamagePartVolume[] massParts = layout.MassParts;
        DamagePartVolume[] measuredVolumes = layout.Volumes;
        var rawEntries = new List<MassPartEntry>(massParts.Length);
        Vec3 totalMoment = Vec3.Zero;
        double totalFraction = 0.0;
        for (int i = 0; i < massParts.Length; i++)
        {
            ref readonly DamagePartVolume mp = ref massParts[i];
            if (mp.MassFraction <= 0.0)
            {
                continue;
            }

            Vec3 centroid = ResolveMeasuredCentroid(mp.PartId, mp.CenterBody, measuredVolumes);
            rawEntries.Add(new MassPartEntry(mp.PartId, mp.MassFraction, centroid));
            totalMoment += centroid * mp.MassFraction;
            totalFraction += mp.MassFraction;
        }

        // Express measured centroids relative to the intact airframe's mass-weighted center
        // so intact datum stays at Vec3.Zero and total breakup never creates a phantom CoG jump.
        Vec3 meanCenter = totalFraction > 1e-6 ? totalMoment / totalFraction : Vec3.Zero;
        var entries = new MassPartEntry[rawEntries.Count];
        for (int i = 0; i < rawEntries.Count; i++)
        {
            MassPartEntry e = rawEntries[i];
            entries[i] = e with { CenterBody = e.CenterBody - meanCenter };
        }

        _parts = entries;
    }

    public double DetachedMassKg => _detachedMassKg;

    public void SyncMask(uint detachedMask)
    {
        if (detachedMask == _cachedDetachedMask)
        {
            return;
        }

        _cachedDetachedMask = detachedMask;
        double massSum = 0.0;
        Vec3 momentSum = Vec3.Zero;
        Vec3 diagSum = Vec3.Zero;
        Vec3 prodSum = Vec3.Zero;

        for (int i = 0; i < _parts.Length; i++)
        {
            ref readonly MassPartEntry part = ref _parts[i];
            if ((detachedMask & (1u << (int)part.PartId)) == 0u)
            {
                continue;
            }

            double partMass = _emptyMassKg * part.MassFraction;
            massSum += partMass;
            momentSum += part.CenterBody * partMass;
            InertiaTensor pt = InertiaTensor.PointMass(partMass, part.CenterBody);
            diagSum += pt.Diagonal;
            prodSum += pt.Products;
        }

        double clampedMass = DeterministicMath.Min(massSum, _emptyMassKg * MaxDetachedMassFraction);
        if (massSum > clampedMass && massSum > 1e-9)
        {
            double scale = clampedMass / massSum;
            momentSum *= scale;
            diagSum *= scale;
            prodSum *= scale;
        }

        _detachedMassKg = clampedMass;
        _detachedFirstMoment = momentSum;
        _detachedInertiaAtDatum = new InertiaTensor(diagSum, prodSum);
    }

    public FuelMassProperties Combine(double baseMassKg, FuelMassProperties baseProps, out double effectiveMassKg)
    {
        if (_cachedDetachedMask == 0u || _detachedMassKg <= 0.0)
        {
            effectiveMassKg = baseMassKg;
            return baseProps;
        }

        double safeBaseMass = double.IsFinite(baseMassKg) && baseMassKg > 0.0 ? baseMassKg : _emptyMassKg;
        effectiveMassKg = DeterministicMath.Max(_emptyMassKg * MinRemainingMassFraction, safeBaseMass - _detachedMassKg);
        Vec3 newCenter = (baseProps.CenterBody * safeBaseMass - _detachedFirstMoment) / effectiveMassKg;
        if (!newCenter.IsFinite)
        {
            newCenter = Vec3.Zero;
        }
        else
        {
            double radiusSq = newCenter.LengthSquared;
            double maxSq = _maxCogShiftRadiusM * _maxCogShiftRadiusM;
            if (radiusSq > maxSq)
            {
                newCenter *= _maxCogShiftRadiusM / DeterministicMath.Sqrt(radiusSq);
            }
        }

        // Translate base inertia from baseCenter to datum, subtract detached point masses, then
        // translate back to newCenter using Steiner's parallel-axis theorem.
        InertiaTensor baseAtDatum = baseProps.Inertia + InertiaTensor.PointMass(safeBaseMass, baseProps.CenterBody);
        Vec3 remainingDiag = baseAtDatum.Diagonal - _detachedInertiaAtDatum.Diagonal;
        Vec3 remainingProd = baseAtDatum.Products - _detachedInertiaAtDatum.Products;
        InertiaTensor atNewCenterShift = InertiaTensor.PointMass(effectiveMassKg, newCenter);

        double minIx = DeterministicMath.Max(1.0, _baseDiagX * MinDiagonalInertiaFraction);
        double minIy = DeterministicMath.Max(1.0, _baseDiagY * MinDiagonalInertiaFraction);
        double minIz = DeterministicMath.Max(1.0, _baseDiagZ * MinDiagonalInertiaFraction);

        double rawIx = remainingDiag.X - atNewCenterShift.Diagonal.X;
        double rawIy = remainingDiag.Y - atNewCenterShift.Diagonal.Y;
        double rawIz = remainingDiag.Z - atNewCenterShift.Diagonal.Z;
        Vec3 diag = new(
            double.IsFinite(rawIx) ? DeterministicMath.Max(minIx, rawIx) : minIx,
            double.IsFinite(rawIy) ? DeterministicMath.Max(minIy, rawIy) : minIy,
            double.IsFinite(rawIz) ? DeterministicMath.Max(minIz, rawIz) : minIz);

        Vec3 prod = remainingProd - atNewCenterShift.Products;
        if (!prod.IsFinite)
        {
            prod = Vec3.Zero;
        }

        InertiaTensor projected = ProjectToSpdCone(diag, prod);
        return new FuelMassProperties(newCenter, projected);
    }

    internal static InertiaTensor ProjectToSpdCone(Vec3 diag, Vec3 prod)
    {
        var full = new InertiaTensor(diag, prod);
        if (full.HasCholeskyMargin(MinCholeskyRelativeMargin))
        {
            return full;
        }

        // Project off-diagonal products radially onto the SPD cone with strict Cholesky margin.
        double lo = 0.0;
        double hi = 1.0;
        for (int iter = 0; iter < 16; iter++)
        {
            double mid = 0.5 * (lo + hi);
            var trial = new InertiaTensor(diag, prod * mid);
            if (trial.HasCholeskyMargin(MinCholeskyRelativeMargin))
            {
                lo = mid;
            }
            else
            {
                hi = mid;
            }
        }

        var result = new InertiaTensor(diag, prod * lo);
        return result.IsPositiveDefinite() ? result : new InertiaTensor(diag, Vec3.Zero);
    }

    private static Vec3 ResolveMeasuredCentroid(
        AirframePartId partId, Vec3 fallbackCenter, DamagePartVolume[] measuredVolumes)
    {
        Vec3 weightedSum = Vec3.Zero;
        double totalWeight = 0.0;
        for (int i = 0; i < measuredVolumes.Length; i++)
        {
            ref readonly DamagePartVolume v = ref measuredVolumes[i];
            if (v.PartId != partId)
            {
                continue;
            }

            double volumeWeight = v.HalfExtentsBody.X * v.HalfExtentsBody.Y * v.HalfExtentsBody.Z;
            if (!double.IsFinite(volumeWeight) || volumeWeight <= 0.0)
            {
                volumeWeight = 1.0;
            }

            weightedSum += v.CenterBody * volumeWeight;
            totalWeight += volumeWeight;
        }

        if (totalWeight <= 0.0)
        {
            return fallbackCenter;
        }

        Vec3 centroid = weightedSum / totalWeight;
        return centroid.IsFinite ? centroid : fallbackCenter;
    }
}
