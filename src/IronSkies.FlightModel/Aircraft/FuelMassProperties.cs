using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>Internal fuel loading at the fixed airframe datum; equal drain groups feed proportionally.</summary>
public readonly record struct FuelTank(
    string Name,
    Vec3 ArmBody,
    double CapacityKg,
    double InitialKg,
    int DrainGroup,
    int ZoneIndex = -1,
    bool SelfSealing = true,
    bool Unprotected = false)
{
    /// <summary>True when this tank carries self-sealing rubber lining (false for unprotected or drop tanks).</summary>
    public bool EffectiveSelfSealing => SelfSealing && !Unprotected;
}

internal readonly record struct FuelMassProperties(Vec3 CenterBody, InertiaTensor Inertia);

// Products are the signed entries of the symmetric inertia matrix, not the unsigned
// integrals of xy, xz and yz.
internal readonly record struct InertiaTensor(Vec3 Diagonal, Vec3 Products)
{
    public static InertiaTensor PointMass(double mass, Vec3 r) => new(
        new Vec3(r.Y * r.Y + r.Z * r.Z, r.X * r.X + r.Z * r.Z, r.X * r.X + r.Y * r.Y) * mass,
        new Vec3(-r.X * r.Y, -r.X * r.Z, -r.Y * r.Z) * mass);

    public static InertiaTensor operator +(InertiaTensor a, InertiaTensor b) =>
        new(a.Diagonal + b.Diagonal, a.Products + b.Products);

    public Vec3 Multiply(Vec3 v) => new(
        Diagonal.X * v.X + Products.X * v.Y + Products.Y * v.Z,
        Products.X * v.X + Diagonal.Y * v.Y + Products.Z * v.Z,
        Products.Y * v.X + Products.Z * v.Y + Diagonal.Z * v.Z);

    private (double Y, double Z, double L21, double L31, double L32) Factor()
    {
        double l21 = Products.X / Diagonal.X;
        double l31 = Products.Y / Diagonal.X;
        double y = Diagonal.Y - l21 * Products.X;
        double yz = Products.Z - l31 * Products.X;
        double l32 = yz / y;
        double z = Diagonal.Z - l31 * Products.Y - l32 * yz;
        return (y, z, l21, l31, l32);
    }

    public bool IsPositiveDefinite()
    {
        var (y, z, _, _, _) = Factor();
        return double.IsFinite(Diagonal.X) && double.IsFinite(y) && double.IsFinite(z)
            && Diagonal.X > 0.0 && y > 0.0 && z > 0.0;
    }

    /// <summary>
    /// True when all entries are finite and every LDL^T Cholesky pivot exceeds both
    /// <c>1e-4</c> and <paramref name="minRelativeMargin"/> times the corresponding diagonal entry.
    /// </summary>
    public bool HasCholeskyMargin(double minRelativeMargin)
    {
        if (!double.IsFinite(Diagonal.X) || !double.IsFinite(Diagonal.Y) || !double.IsFinite(Diagonal.Z)
            || !double.IsFinite(Products.X) || !double.IsFinite(Products.Y) || !double.IsFinite(Products.Z))
        {
            return false;
        }
        if (Diagonal.X <= 1e-4 || Diagonal.Y <= 1e-4 || Diagonal.Z <= 1e-4)
        {
            return false;
        }

        var (y, z, _, _, _) = Factor();
        double minY = DeterministicMath.Max(1e-4, Diagonal.Y * minRelativeMargin);
        double minZ = DeterministicMath.Max(1e-4, Diagonal.Z * minRelativeMargin);
        return double.IsFinite(y) && double.IsFinite(z) && y > minY && z > minZ;
    }

    public Vec3 Solve(Vec3 v)
    {
        var (dy, dz, l21, l31, l32) = Factor();
        double y = v.Y - l21 * v.X;
        double z = (v.Z - l31 * v.X - l32 * y) / dz;
        y = y / dy - l32 * z;
        return new Vec3(v.X / Diagonal.X - l21 * y - l31 * z, y, z);
    }
}

/// <summary>
/// The initial internal fuel load defines the datum CoG and the supplied diagonal
/// inertia. Subtract its point masses to infer the fixed body, then add back the fuel
/// remaining and translate the resulting tensor to the current CoG.
/// </summary>
internal sealed class FuelMassModel
{
    private readonly record struct Group(double InitialKg, Vec3 FirstMoment, InertiaTensor Inertia);
    private readonly Group[] _reverseDrainOrder;
    private readonly Vec3[] _tankArms;
    private readonly double[] _tankInitialKg;
    private readonly double[] _tankCapacityKg;
    private readonly double _fixedMass;
    private readonly double _initialFuel;
    private readonly InertiaTensor _referenceInertia;

    public FuelMassModel(AircraftDefinition definition)
    {
        _fixedMass = definition.ZeroFuelMassKg;
        _initialFuel = definition.FuelMassKg;
        _referenceInertia = new InertiaTensor(
            new Vec3(definition.IxxKgM2, definition.IyyKgM2, definition.IzzKgM2), Vec3.Zero);

        if (!double.IsFinite(_fixedMass) || _fixedMass <= 0.0 || !double.IsFinite(_initialFuel)
            || _initialFuel <= 0.0 || definition.FuelTanks is not { Length: > 0 } tanks)
            throw new InvalidOperationException($"{definition.Id}: fuel tanks require positive fixed and fuel masses.");

        _tankArms = new Vec3[tanks.Length];
        _tankInitialKg = new double[tanks.Length];
        _tankCapacityKg = new double[tanks.Length];
        var groups = new SortedDictionary<int, Group>();
        double sum = 0;
        Vec3 firstMoment = Vec3.Zero;
        InertiaTensor fixedInertia = _referenceInertia;
        for (int i = 0; i < tanks.Length; i++)
        {
            FuelTank tank = tanks[i];
            if (string.IsNullOrWhiteSpace(tank.Name) || !double.IsFinite(tank.ArmBody.LengthSquared)
                || !double.IsFinite(tank.CapacityKg) || tank.CapacityKg <= 0.0
                || !double.IsFinite(tank.InitialKg) || tank.InitialKg < 0.0
                || tank.InitialKg > tank.CapacityKg || tank.DrainGroup < 0)
                throw new InvalidOperationException($"{definition.Id}: invalid fuel tank '{tank.Name}'.");
            _tankArms[i] = tank.ArmBody;
            _tankInitialKg[i] = tank.InitialKg;
            _tankCapacityKg[i] = tank.CapacityKg;
            if (tank.InitialKg == 0.0)
                continue;
            groups.TryGetValue(tank.DrainGroup, out Group group);
            Vec3 moment = tank.ArmBody * tank.InitialKg;
            sum += tank.InitialKg;
            firstMoment += moment;
            fixedInertia += InertiaTensor.PointMass(-tank.InitialKg, tank.ArmBody);
            groups[tank.DrainGroup] = new Group(group.InitialKg + tank.InitialKg,
                group.FirstMoment + moment, group.Inertia + InertiaTensor.PointMass(-tank.InitialKg, tank.ArmBody));
        }
        if (System.Math.Abs(sum - _initialFuel) > 1e-6)
            throw new InvalidOperationException($"{definition.Id}: initial tank loads must sum to fuelMassKg.");
        fixedInertia += InertiaTensor.PointMass(-_fixedMass, -firstMoment / _fixedMass);
        if (!fixedInertia.IsPositiveDefinite())
            throw new InvalidOperationException($"{definition.Id}: tank geometry leaves an invalid zero-fuel inertia.");
        _reverseDrainOrder = groups.Values.Reverse().ToArray();
    }

    public FuelMassProperties At(double fuelKg)
    {
        double remaining = DeterministicMath.Clamp(fuelKg, 0.0, _initialFuel);
        if (remaining == _initialFuel)
            return new FuelMassProperties(Vec3.Zero, _referenceInertia);

        double mass = _fixedMass + remaining;
        Vec3 firstMoment = Vec3.Zero;
        InertiaTensor inertia = _referenceInertia;
        foreach (Group group in _reverseDrainOrder)
        {
            double left = DeterministicMath.Min(remaining, group.InitialKg);
            remaining -= left;
            double fractionBurned = 1.0 - left / group.InitialKg;
            firstMoment -= group.FirstMoment * fractionBurned;
            inertia += new InertiaTensor(group.Inertia.Diagonal * fractionBurned,
                group.Inertia.Products * fractionBurned);
        }
        Vec3 center = firstMoment / mass;
        return new FuelMassProperties(center, inertia + InertiaTensor.PointMass(-mass, center));
    }

    /// <summary>
    /// Computes exact CoG shift and Steiner-translated inertia tensor from per-tank fuel masses
    /// (zero allocations, Spec 0158). Handles asymmetric wing-tank leaks, battle drain, and manual
    /// fuel tank selection with SPD Cholesky safety projection.
    /// </summary>
    public FuelMassProperties AtPerTank(ReadOnlySpan<double> tankFuelKg)
    {
        double totalFuel = 0.0;
        Vec3 firstMoment = Vec3.Zero;
        InertiaTensor inertia = _referenceInertia;
        bool anyDelta = false;
        for (int i = 0; i < _tankArms.Length; i++)
        {
            double curKg = i < tankFuelKg.Length
                ? DeterministicMath.Clamp(tankFuelKg[i], 0.0, _tankCapacityKg[i])
                : _tankInitialKg[i];
            totalFuel += curKg;
            double deltaKg = curKg - _tankInitialKg[i];
            if (deltaKg != 0.0)
            {
                anyDelta = true;
                firstMoment += _tankArms[i] * deltaKg;
                inertia += InertiaTensor.PointMass(deltaKg, _tankArms[i]);
            }
        }

        if (!anyDelta)
        {
            return new FuelMassProperties(Vec3.Zero, _referenceInertia);
        }

        double mass = DeterministicMath.Max(1.0, _fixedMass + totalFuel);
        Vec3 center = firstMoment / mass;
        InertiaTensor shifted = inertia + InertiaTensor.PointMass(-mass, center);
        if (!shifted.HasCholeskyMargin(1e-3))
        {
            Vec3 minDiag = _referenceInertia.Diagonal * 0.25;
            Vec3 clampedDiag = new(
                DeterministicMath.Max(DeterministicMath.Max(1.0, minDiag.X), shifted.Diagonal.X),
                DeterministicMath.Max(DeterministicMath.Max(1.0, minDiag.Y), shifted.Diagonal.Y),
                DeterministicMath.Max(DeterministicMath.Max(1.0, minDiag.Z), shifted.Diagonal.Z));
            shifted = AirframeMassProperties.ProjectToSpdCone(clampedDiag, shifted.Products);
        }

        return new FuelMassProperties(center, shifted);
    }
}
