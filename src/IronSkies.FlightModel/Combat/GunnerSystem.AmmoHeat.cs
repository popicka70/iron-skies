using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// Zero-allocation read-only snapshot of one defensive mount's animation, thermal, ammo,
/// reload, cutout, and angular-rate state for HUD, 3D turret rigs, and audio (Spec 0095).
/// </summary>
public readonly record struct GunnerMountTelemetry(
    double BarrelRecoil,
    double ReloadProgress,
    double BarrelHeat,
    bool IsOverheated,
    bool IsCutout,
    bool IsReloading,
    double AngularSpeedDegPerSec,
    double AzimuthVelDegPerSec,
    double ElevationVelDegPerSec,
    int AmmoInMag,
    int ReserveMagazines,
    int TotalAmmoRemaining,
    bool TriggerBlockedByCutout);

public sealed partial class GunnerSystem
{
    /// <summary>Thermal overheat threshold (normalized barrel heat in [0..1]).</summary>
    public const double OverheatTripThreshold = 1.0;

    /// <summary>Thermal recovery threshold below which an overheated barrel unlocks firing.</summary>
    public const double OverheatClearThreshold = 0.45;

    private const double MgHeatPerShot = 0.017;
    private const double CannonHeatPerShot = 0.025;
    private const double BaseBarrelCoolCoeffPerSec = 0.11;
    private const double ConvectiveIasCoolScale = 0.006;
    private const double BaseLinearCoolFloorPerSec = 0.012;
    private const double BarrelRecoilTauSec = 0.045;

    private sealed partial class MountState
    {
        public int MagazineRoundsRemaining;
        public int ReserveMagazines;
        public double ReloadRemainingSec;
        public double ReloadDurationSec;
        public bool IsReloading;
        public double BarrelHeat;
        public bool IsOverheated;
        public double BarrelRecoil;
    }

    public int MountAmmoInMag(int index) => _mounts[index].MagazineRoundsRemaining;
    public int MountReserveMagazines(int index) => _mounts[index].ReserveMagazines;
    public bool MountIsReloading(int index) => _mounts[index].IsReloading;
    public double MountReloadRemainingSec(int index) => _mounts[index].ReloadRemainingSec;
    public double MountBarrelHeat(int index) => _mounts[index].BarrelHeat;
    public bool MountIsOverheated(int index) => _mounts[index].IsOverheated;
    public double MountBarrelRecoil(int index) => _mounts[index].BarrelRecoil;

    /// <summary>Normalized reload progress in <c>[0..1]</c> while reloading, or <c>0.0</c> when ready.</summary>
    public double MountReloadProgress(int index)
    {
        MountState m = _mounts[index];
        if (!m.IsReloading || m.ReloadDurationSec <= 1e-6)
        {
            return 0.0;
        }

        return DeterministicMath.Clamp(1.0 - m.ReloadRemainingSec / m.ReloadDurationSec, 0.0, 1.0);
    }

    /// <summary>Returns a zero-allocation read-only telemetry struct for mount <paramref name="mountIndex"/>.</summary>
    public GunnerMountTelemetry GetMountTelemetry(int mountIndex)
    {
        MountState m = _mounts[mountIndex];
        return new GunnerMountTelemetry(
            BarrelRecoil: m.BarrelRecoil,
            ReloadProgress: MountReloadProgress(mountIndex),
            BarrelHeat: m.BarrelHeat,
            IsOverheated: m.IsOverheated,
            IsCutout: m.IsCutout,
            IsReloading: m.IsReloading,
            AngularSpeedDegPerSec: m.AngularSpeedDegPerSec,
            AzimuthVelDegPerSec: m.AzimuthVelDegPerSec,
            ElevationVelDegPerSec: m.ElevationVelDegPerSec,
            AmmoInMag: m.MagazineRoundsRemaining,
            ReserveMagazines: m.ReserveMagazines,
            TotalAmmoRemaining: m.Ammo,
            TriggerBlockedByCutout: m.TriggerBlockedByCutout);
    }

    /// <summary>
    /// Initiates a manual drum/pan magazine reload (<c>Shift+R</c>) on <paramref name="mountIndex"/>.
    /// Returns <see langword="true"/> if reload began; returns <see langword="false"/> for belt-fed
    /// mounts, killed crew, full drums, already reloading, or no spare drums remaining.
    /// </summary>
    public bool RequestManualReload(int mountIndex)
    {
        if ((uint)mountIndex >= (uint)_mounts.Length)
        {
            return false;
        }

        MountState m = _mounts[mountIndex];
        if (m.Crew == GunnerState.Killed
            || m.Def.FeedKind != GunFeedKind.Drum
            || m.Def.MagazineCapacity <= 0
            || m.IsReloading
            || m.ReserveMagazines <= 0
            || m.MagazineRoundsRemaining >= m.Def.MagazineCapacity)
        {
            return false;
        }

        // Swapping a partially spent drum discards the leftover rounds in that drum.
        int remaining = m.Ammo - m.MagazineRoundsRemaining;
        m.Ammo = remaining > 0 ? remaining : 0;
        m.MagazineRoundsRemaining = 0;
        StartReload(m);
        return true;
    }

    private static void InitMountAmmoHeat(MountState m)
    {
        m.ReloadDurationSec = DeterministicMath.Max(0.0, m.Def.ReloadDurationSec);
        m.ReloadRemainingSec = 0.0;
        m.IsReloading = false;
        m.BarrelHeat = 0.0;
        m.IsOverheated = false;
        m.BarrelRecoil = 0.0;

        if (m.Def.FeedKind == GunFeedKind.Drum && m.Def.MagazineCapacity > 0)
        {
            int cap = m.Def.MagazineCapacity;
            int loaded = m.Ammo < cap ? m.Ammo : cap;
            m.MagazineRoundsRemaining = loaded;
            if (m.Def.ReserveMagazines > 0)
            {
                m.ReserveMagazines = m.Def.ReserveMagazines;
                m.Ammo = loaded + m.ReserveMagazines * cap;
            }
            else if (m.Ammo > cap)
            {
                m.ReserveMagazines = (m.Ammo - cap) / cap;
                m.Ammo = loaded + m.ReserveMagazines * cap;
            }
            else
            {
                m.ReserveMagazines = 0;
            }
        }
        else
        {
            m.MagazineRoundsRemaining = m.Ammo;
            m.ReserveMagazines = 0;
        }
    }

    private static bool CanMountFire(MountState m)
    {
        if (m.Crew == GunnerState.Killed || m.IsReloading || m.IsOverheated || m.Ammo <= 0)
        {
            return false;
        }

        if (m.Def.FeedKind == GunFeedKind.Drum && m.Def.MagazineCapacity > 0)
        {
            return m.MagazineRoundsRemaining > 0;
        }

        return true;
    }

    private static void StepMountThermalAndRecoil(MountState m, double dt, double coolingIasMs)
    {
        if (dt <= 0.0)
        {
            return;
        }

        if (m.BarrelRecoil > 0.0)
        {
            m.BarrelRecoil *= DeterministicMath.Exp(-dt / BarrelRecoilTauSec);
            if (m.BarrelRecoil < 1e-4)
            {
                m.BarrelRecoil = 0.0;
            }
        }

        if (m.BarrelHeat > 0.0)
        {
            double airspeedFactor = 1.0 + DeterministicMath.Max(0.0, coolingIasMs) * ConvectiveIasCoolScale;
            double coolCoeff = BaseBarrelCoolCoeffPerSec * airspeedFactor;
            double decay = DeterministicMath.Exp(-coolCoeff * dt);
            double nextHeat = m.BarrelHeat * decay - BaseLinearCoolFloorPerSec * airspeedFactor * dt;
            m.BarrelHeat = DeterministicMath.Max(0.0, nextHeat);

            if (m.IsOverheated && m.BarrelHeat < OverheatClearThreshold)
            {
                m.IsOverheated = false;
            }
        }
    }

    private static void StepMountReload(MountState m, double dt)
    {
        if (!m.IsReloading || dt <= 0.0)
        {
            return;
        }

        m.ReloadRemainingSec -= dt;
        if (m.ReloadRemainingSec <= 0.0)
        {
            m.ReloadRemainingSec = 0.0;
            m.IsReloading = false;
            if (m.ReserveMagazines > 0 && m.Def.MagazineCapacity > 0)
            {
                m.ReserveMagazines--;
                m.MagazineRoundsRemaining = m.Def.MagazineCapacity;
                m.Ammo = m.MagazineRoundsRemaining + m.ReserveMagazines * m.Def.MagazineCapacity;
            }
        }
    }

    private static void OnMountFired(MountState m)
    {
        m.BarrelRecoil = 1.0;

        double heatDelta = m.CaliberMm >= 15.0 ? CannonHeatPerShot : MgHeatPerShot;
        m.BarrelHeat = DeterministicMath.Min(1.0, m.BarrelHeat + heatDelta);
        if (m.BarrelHeat >= OverheatTripThreshold)
        {
            m.BarrelHeat = 1.0;
            m.IsOverheated = true;
        }

        if (m.Def.FeedKind == GunFeedKind.Drum && m.Def.MagazineCapacity > 0)
        {
            if (m.MagazineRoundsRemaining > 0)
            {
                m.MagazineRoundsRemaining--;
            }

            m.Ammo = m.MagazineRoundsRemaining + m.ReserveMagazines * m.Def.MagazineCapacity;
            if (m.MagazineRoundsRemaining == 0 && m.ReserveMagazines > 0)
            {
                StartReload(m);
            }
        }
        else
        {
            m.MagazineRoundsRemaining = m.Ammo;
        }
    }

    private static void StartReload(MountState m)
    {
        if (m.ReloadDurationSec <= 0.0)
        {
            if (m.ReserveMagazines > 0 && m.Def.MagazineCapacity > 0)
            {
                m.ReserveMagazines--;
                m.MagazineRoundsRemaining = m.Def.MagazineCapacity;
                m.Ammo = m.MagazineRoundsRemaining + m.ReserveMagazines * m.Def.MagazineCapacity;
            }

            m.IsReloading = false;
            m.ReloadRemainingSec = 0.0;
            return;
        }

        m.IsReloading = true;
        m.ReloadRemainingSec = m.ReloadDurationSec;
    }
}
