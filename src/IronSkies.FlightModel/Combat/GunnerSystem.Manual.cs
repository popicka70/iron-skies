using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

public sealed partial class GunnerSystem
{
    private int _manualMountIndex = -1;

    /// <summary>Index of the currently player-manned mount, or <c>-1</c> when all mounts are AI-controlled.</summary>
    public int ManualMountIndex => _manualMountIndex;

    public GunMountDefinition MountDefinition(int index) => _mounts[index].Def;
    public double MountAzimuthDeg(int index) => _mounts[index].AzimuthDeg;
    public double MountElevationDeg(int index) => _mounts[index].ElevationDeg;
    public double MountTargetAzimuthDeg(int index) =>
        _mounts[index].ManualControl ? _mounts[index].ManualTargetAzimuthDeg : _mounts[index].AzimuthDeg;
    public double MountTargetElevationDeg(int index) =>
        _mounts[index].ManualControl ? _mounts[index].ManualTargetElevationDeg : _mounts[index].ElevationDeg;
    public bool MountIsManual(int index) => _mounts[index].ManualControl;
    public bool MountIsOccluded(int index) => _mounts[index].ManualBlockedByOcclusion;
    public int MountFiredCount(int index) => _mounts[index].FiredCount;

    /// <summary>
    /// Hands manual mouse-aim and trigger control of <paramref name="mountIndex"/> to the player.
    /// Any previously manned mount returns immediately to AI control.
    /// </summary>
    public void TakeManualControl(int mountIndex)
    {
        if (mountIndex < 0 || mountIndex >= _mounts.Length)
        {
            ReleaseManualControl();
            return;
        }

        for (int i = 0; i < _mounts.Length; i++)
        {
            MountState m = _mounts[i];
            if (i == mountIndex)
            {
                if (!m.ManualControl)
                {
                    m.ManualControl = true;
                    m.ManualTargetAzimuthDeg = ClampAzimuthToArc(m.Def, m.AzimuthDeg);
                    m.ManualTargetElevationDeg = DeterministicMath.Clamp(
                        m.ElevationDeg, m.Def.ElevationMinDeg, m.Def.ElevationMaxDeg);
                    m.ManualTrigger = false;
                    m.ManualBlockedByOcclusion = false;
                    m.TargetIndex = -1;
                    m.InBurst = false;
                    m.BurstBiasAz = 0.0;
                    m.BurstBiasEl = 0.0;
                    m.WobbleAz = 0.0;
                    m.WobbleEl = 0.0;
                }
            }
            else if (m.ManualControl)
            {
                m.ManualControl = false;
                m.ManualTrigger = false;
                m.ManualBlockedByOcclusion = false;
            }
        }

        _manualMountIndex = mountIndex;
    }

    /// <summary>Returns all mounts to AI control.</summary>
    public void ReleaseManualControl()
    {
        for (int i = 0; i < _mounts.Length; i++)
        {
            MountState m = _mounts[i];
            m.ManualControl = false;
            m.ManualTrigger = false;
            m.ManualBlockedByOcclusion = false;
        }

        _manualMountIndex = -1;
    }

    /// <summary>
    /// Sets the player's desired aim angles (degrees, body frame) and trigger state on a manually
    /// controlled mount, clamping smoothly to the mount's mechanical traverse and elevation stops.
    /// </summary>
    public void SetManualAim(int mountIndex, double targetAzimuthDeg, double targetElevationDeg, bool trigger)
    {
        if (mountIndex < 0 || mountIndex >= _mounts.Length)
        {
            return;
        }

        MountState m = _mounts[mountIndex];
        if (!m.ManualControl)
        {
            TakeManualControl(mountIndex);
        }

        m.ManualTargetAzimuthDeg = ClampAzimuthToArc(m.Def, targetAzimuthDeg);
        m.ManualTargetElevationDeg = DeterministicMath.Clamp(
            targetElevationDeg, m.Def.ElevationMinDeg, m.Def.ElevationMaxDeg);
        m.ManualTrigger = trigger;
    }

    /// <summary>
    /// Applies incremental mouse delta (degrees) to the active manual mount's desired aim,
    /// respecting full-360° wrapping and mechanical arc stops.
    /// </summary>
    public void ApplyManualAimDelta(int mountIndex, double deltaAzimuthDeg, double deltaElevationDeg, bool trigger)
    {
        if (mountIndex < 0 || mountIndex >= _mounts.Length)
        {
            return;
        }

        MountState m = _mounts[mountIndex];
        if (!m.ManualControl)
        {
            TakeManualControl(mountIndex);
        }

        double nextAz = StepAzimuthWithinArc(m.Def, m.ManualTargetAzimuthDeg, deltaAzimuthDeg);
        double nextEl = DeterministicMath.Clamp(
            m.ManualTargetElevationDeg + deltaElevationDeg,
            m.Def.ElevationMinDeg,
            m.Def.ElevationMaxDeg);

        m.ManualTargetAzimuthDeg = nextAz;
        m.ManualTargetElevationDeg = nextEl;
        m.ManualTrigger = trigger;
    }

    /// <summary>
    /// Computes the center and half-span (degrees) of a mount's azimuth arc. Handles normal
    /// ranges (<c>[-70, 70]</c>), extended rear ranges (<c>[100, 260]</c>), wrapped ranges
    /// (<c>min &gt; max</c>), and full 360° turrets (<c>[-180, 180]</c>).
    /// </summary>
    public static void GetAzimuthArcBounds(
        GunMountDefinition def, out double centerDeg, out double halfSpanDeg, out bool isFull360)
    {
        double min = def.AzimuthMinDeg;
        double max = def.AzimuthMaxDeg;
        double span = min <= max ? (max - min) : ((360.0 - min) + max);
        if (span >= 359.999)
        {
            centerDeg = 0.0;
            halfSpanDeg = 180.0;
            isFull360 = true;
            return;
        }

        isFull360 = false;
        halfSpanDeg = 0.5 * span;
        centerDeg = NormalizeDeg(min + halfSpanDeg);
    }

    /// <summary>Clamps an arbitrary azimuth angle (degrees) to a mount's physical traverse arc.</summary>
    public static double ClampAzimuthToArc(GunMountDefinition def, double azimuthDeg)
    {
        GetAzimuthArcBounds(def, out double centerDeg, out double halfSpanDeg, out bool isFull360);
        if (isFull360)
        {
            return NormalizeDeg(azimuthDeg);
        }

        double offset = NormalizeDeg(azimuthDeg - centerDeg);
        double clamped = DeterministicMath.Clamp(offset, -halfSpanDeg, halfSpanDeg);
        return NormalizeDeg(centerDeg + clamped);
    }

    /// <summary>Steps an azimuth angle by <paramref name="deltaDeg"/> without jumping across forbidden zones.</summary>
    public static double StepAzimuthWithinArc(GunMountDefinition def, double currentDeg, double deltaDeg)
    {
        GetAzimuthArcBounds(def, out double centerDeg, out double halfSpanDeg, out bool isFull360);
        if (isFull360)
        {
            return NormalizeDeg(currentDeg + deltaDeg);
        }

        double offset = NormalizeDeg(currentDeg - centerDeg);
        double nextOffset = DeterministicMath.Clamp(offset + deltaDeg, -halfSpanDeg, halfSpanDeg);
        return NormalizeDeg(centerDeg + nextOffset);
    }

    /// <summary>Returns true when <paramref name="azDeg"/>/<paramref name="elDeg"/> lie within the mount's physical arc.</summary>
    public static bool IsWithinMountArc(GunMountDefinition def, double azDeg, double elDeg)
    {
        if (elDeg < def.ElevationMinDeg - 1e-4 || elDeg > def.ElevationMaxDeg + 1e-4)
        {
            return false;
        }

        GetAzimuthArcBounds(def, out double centerDeg, out double halfSpanDeg, out bool isFull360);
        if (isFull360)
        {
            return true;
        }

        double offset = NormalizeDeg(azDeg - centerDeg);
        return DeterministicMath.Abs(offset) <= halfSpanDeg + 1e-4;
    }

    private void StepManualMount(
        int mountIndex, MountState m, Quat orientation, Vec3 position, Vec3 velocity, double dt,
        ICombatFrame? frame)
    {
        // Zero AI errors under direct player hand/mouse aim; only the weapon's real dispersion applies.
        m.BurstBiasAz = 0.0;
        m.BurstBiasEl = 0.0;
        m.WobbleAz = 0.0;
        m.WobbleEl = 0.0;
        m.LastAimErrorDeg = 0.0;

        double maxAzStep = m.Def.TraverseRateDegPerSec * dt;
        double maxElStep = m.Def.ElevationRateDegPerSec * dt;

        GetAzimuthArcBounds(m.Def, out double centerDeg, out double halfSpanDeg, out bool isFull360);
        if (isFull360)
        {
            m.AzimuthDeg = MoveAngleToward(m.AzimuthDeg, m.ManualTargetAzimuthDeg, maxAzStep);
        }
        else
        {
            // Slew inside the permitted arc so a limited turret never whips across the fuselage.
            double curOffset = DeterministicMath.Clamp(NormalizeDeg(m.AzimuthDeg - centerDeg), -halfSpanDeg, halfSpanDeg);
            double tgtOffset = DeterministicMath.Clamp(NormalizeDeg(m.ManualTargetAzimuthDeg - centerDeg), -halfSpanDeg, halfSpanDeg);
            double nextOffset = MoveToward(curOffset, tgtOffset, maxAzStep);
            m.AzimuthDeg = NormalizeDeg(centerDeg + nextOffset);
        }

        double targetEl = DeterministicMath.Clamp(
            m.ManualTargetElevationDeg, m.Def.ElevationMinDeg, m.Def.ElevationMaxDeg);
        m.ElevationDeg = MoveToward(m.ElevationDeg, targetEl, maxElStep);

        Vec3 curDir = FromAzEl(m.AzimuthDeg, m.ElevationDeg);
        bool occluded = IsOccluded(m, curDir);
        m.ManualBlockedByOcclusion = occluded;

        if (!m.ManualTrigger || m.Ammo <= 0 || m.Cooldown > 0.0 || occluded)
        {
            return;
        }

        if (!IsWithinMountArc(m.Def, m.AzimuthDeg, m.ElevationDeg))
        {
            return;
        }

        Fire(mountIndex, m, orientation, position, velocity, curDir, frame);
    }
}
