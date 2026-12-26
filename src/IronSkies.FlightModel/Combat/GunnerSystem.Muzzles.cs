using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

public sealed partial class GunnerSystem
{
    /// <summary>
    /// Computes an orthonormal lateral right-axis vector perpendicular to
    /// <paramref name="aimDirBody"/> in Sim Body coordinates (<c>+X</c> forward, <c>+Y</c> right,
    /// <c>+Z</c> down). Uses <c>cross(aimDir, upRef)</c> with <c>upRef = (0, 0, -1)</c> (Body UP),
    /// falling back to <c>+X</c> near vertical gimbal lock. Allocation-free and deterministic.
    /// </summary>
    public static Vec3 ComputeTurretRightBody(Vec3 aimDirBody)
    {
        Vec3 dir = aimDirBody.LengthSquared > 1e-12
            ? aimDirBody.NormalizedOrZero()
            : Vec3.UnitX;

        // Body UP is -Z. cross(UnitX, -UnitZ) = +UnitY (starboard/right).
        Vec3 upRef = DeterministicMath.Abs(dir.Z) < 0.99
            ? new Vec3(0.0, 0.0, -1.0)
            : Vec3.UnitX;
        Vec3 right = Vec3.Cross(dir, upRef);
        double lenSq = right.LengthSquared;
        if (lenSq <= 1e-12)
        {
            return Vec3.UnitY;
        }

        return right * (1.0 / DeterministicMath.Sqrt(lenSq));
    }

    /// <summary>
    /// Returns the lateral offset (m) for barrel <paramref name="barrelIndex"/> of
    /// <paramref name="def"/>, using <see cref="GunMountDefinition.BarrelLateralOffsetsM"/>
    /// when configured or symmetric spacing otherwise.
    /// </summary>
    public static double GetBarrelLateralOffsetM(GunMountDefinition def, int barrelIndex)
    {
        if (def.BarrelLateralOffsetsM is { Length: > 0 } offsets)
        {
            int clamped = barrelIndex < 0
                ? 0
                : (barrelIndex < offsets.Length ? barrelIndex : offsets.Length - 1);
            return offsets[clamped];
        }

        int count = def.GunCount > 0 ? def.GunCount : 1;
        return (barrelIndex - (count - 1) * 0.5) * GunLateralSpacingM;
    }

    /// <summary>
    /// Computes the muzzle-tip position in Sim Body coordinates (m) for barrel
    /// <paramref name="barrelIndex"/> of mount <paramref name="def"/> aimed along
    /// <paramref name="aimDirBody"/>:
    /// <c>pivot + dir * barrelLengthM + right * lateralOffsetM</c>.
    /// </summary>
    public static Vec3 ComputeBarrelMuzzleBody(
        GunMountDefinition def, Vec3 aimDirBody, int barrelIndex)
    {
        Vec3 dir = aimDirBody.LengthSquared > 1e-12
            ? aimDirBody.NormalizedOrZero()
            : Vec3.UnitX;
        Vec3 right = ComputeTurretRightBody(dir);
        double lateral = GetBarrelLateralOffsetM(def, barrelIndex);
        return def.PivotBody + dir * def.BarrelLengthM + right * lateral;
    }

    /// <summary>
    /// Current muzzle-tip position in Sim Body coordinates (m) for barrel
    /// <paramref name="barrelIndex"/> of mount <paramref name="mountIndex"/>.
    /// </summary>
    public Vec3 MountBarrelMuzzleBody(int mountIndex, int barrelIndex)
    {
        MountState m = _mounts[mountIndex];
        Vec3 dir = FromAzEl(m.AzimuthDeg, m.ElevationDeg);
        return ComputeBarrelMuzzleBody(m.Def, dir, barrelIndex);
    }

    /// <summary>Configured barrel length (m) for mount <paramref name="mountIndex"/>.</summary>
    public double MountBarrelLengthM(int mountIndex) => _mounts[mountIndex].Def.BarrelLengthM;

    /// <summary>Optional Godot node name for retractable turret vertical offset tracking.</summary>
    public string? MountRetractNode(int mountIndex) => _mounts[mountIndex].Def.RetractNode;

    /// <summary>
    /// Landing gear of the aircraft (0 = up, 1 = down); the owner sets it before each step. A retractable
    /// turret is drawn into the fuselage with the gear, so it fires only with the gear up (spec 0097).
    /// </summary>
    public double GearPosition { get; set; }

    /// <summary>Gear positions up to this one count as up, as on the HUD.</summary>
    private const double GearUpPosition = 0.05;

    private bool IsStowed(MountState m) => m.Def.RetractNode is not null && GearPosition > GearUpPosition;
}
