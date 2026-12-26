using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Event-driven airframe mass, CoG shift, and parallel-axis inertia adjustment cached whenever
/// <see cref="AirframeDamageState.DetachedMask"/> changes (ADR-0020). Zero allocations in Step.
/// </summary>
internal sealed class AirframeMassProperties
{
    private readonly double _emptyMassKg;
    private readonly DamagePartVolume[] _volumes;
    private readonly double _baseDiagX;
    private readonly double _baseDiagY;
    private readonly double _baseDiagZ;

    private uint _cachedDetachedMask;
    private double _detachedMassKg;
    private Vec3 _detachedFirstMoment;
    private InertiaTensor _detachedInertiaAtDatum;

    public AirframeMassProperties(AircraftDefinition definition, AirframeHitboxLayout layout)
    {
        _emptyMassKg = definition.EmptyMassKg;
        _volumes = layout.MassParts;
        _baseDiagX = definition.IxxKgM2;
        _baseDiagY = definition.IyyKgM2;
        _baseDiagZ = definition.IzzKgM2;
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

        for (int i = 0; i < _volumes.Length; i++)
        {
            ref readonly DamagePartVolume vol = ref _volumes[i];
            if (vol.MassFraction <= 0.0)
            {
                continue;
            }

            if ((detachedMask & (1u << (int)vol.PartId)) == 0u)
            {
                continue;
            }

            double partMass = _emptyMassKg * vol.MassFraction;
            massSum += partMass;
            momentSum += vol.CenterBody * partMass;
            InertiaTensor pt = InertiaTensor.PointMass(partMass, vol.CenterBody);
            diagSum += pt.Diagonal;
            prodSum += pt.Products;
        }

        _detachedMassKg = DeterministicMath.Min(massSum, _emptyMassKg * 0.70);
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

        effectiveMassKg = DeterministicMath.Max(_emptyMassKg * 0.30, baseMassKg - _detachedMassKg);
        Vec3 newCenter = (baseProps.CenterBody * baseMassKg - _detachedFirstMoment) / effectiveMassKg;

        // Translate base inertia from baseCenter to datum, subtract detached point masses, then
        // translate back to newCenter using Steiners' parallel-axis theorem.
        InertiaTensor baseAtDatum = baseProps.Inertia + InertiaTensor.PointMass(baseMassKg, baseProps.CenterBody);
        Vec3 remainingDiag = baseAtDatum.Diagonal - _detachedInertiaAtDatum.Diagonal;
        Vec3 remainingProd = baseAtDatum.Products - _detachedInertiaAtDatum.Products;
        InertiaTensor atNewCenterShift = InertiaTensor.PointMass(effectiveMassKg, newCenter);
        InertiaTensor candidate = new(
            new Vec3(
                DeterministicMath.Max(_baseDiagX * 0.25, remainingDiag.X - atNewCenterShift.Diagonal.X),
                DeterministicMath.Max(_baseDiagY * 0.25, remainingDiag.Y - atNewCenterShift.Diagonal.Y),
                DeterministicMath.Max(_baseDiagZ * 0.25, remainingDiag.Z - atNewCenterShift.Diagonal.Z)),
            remainingProd - atNewCenterShift.Products);

        return candidate.IsPositiveDefinite()
            ? new FuelMassProperties(newCenter, candidate)
            : new FuelMassProperties(newCenter, baseProps.Inertia);
    }
}
