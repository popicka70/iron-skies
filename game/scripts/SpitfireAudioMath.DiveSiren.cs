using System;

namespace IronSkies.Game;

public static partial class SpitfireAudioMath
{
    public const double DiveSirenBrakeOnsetIasMs = 68.0;
    public const double DiveSirenCleanOnsetIasMs = 92.0;
    public const double DiveSirenFullIasMs = 152.0;

    public readonly record struct DiveSirenParams(
        double Gain,
        double FundamentalHz,
        double HarmonicMix);

    /// <summary>
    /// Classifies a weapon slot name/index into acoustic calibre, covering Western Front
    /// and Eastern Front WW2 armaments (ShKAS, Berezin UBS/UBT, ShVAK, VYa-23, NS-37,
    /// US 37 mm M4, and Luftwaffe BK 3.7).
    /// </summary>
    public static GunCalibre ClassifyGunCalibre(int slotIndex, string? weaponName = null)
    {
        if (!string.IsNullOrEmpty(weaponName))
        {
            if (weaponName.Contains("108", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("103", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("30 mm", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("30mm", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("NS-37", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("BK 3.7", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("BK3.7", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("M4 37", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("37 mm", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("37mm", StringComparison.OrdinalIgnoreCase))
            {
                return GunCalibre.Cannon30mm;
            }
            if (weaponName.Contains("20", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("151", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("Hispano", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("ShVAK", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("VYa", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("23 mm", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("23mm", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("15 mm", StringComparison.OrdinalIgnoreCase))
            {
                return GunCalibre.Hispano20mm;
            }
            if (weaponName.Contains("303", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains(".303", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("7.7", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("7.92", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("7.62", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("ShKAS", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("MG 17", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("MG 81", StringComparison.OrdinalIgnoreCase))
            {
                return GunCalibre.Browning303;
            }
            if (weaponName.Contains("50", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("M2", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("131", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("UBS", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("UBT", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("Berezin", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("12.7", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("13 mm", StringComparison.OrdinalIgnoreCase))
            {
                return GunCalibre.Browning50;
            }
        }
        return slotIndex <= 1 ? GunCalibre.Hispano20mm : GunCalibre.Browning50;
    }

    /// <summary>
    /// Classifies a weapon installation into acoustic calibre primarily from authoritative
    /// projectile mass (kg) with weapon-name fallback.
    /// </summary>
    public static GunCalibre ClassifyGunCalibre(int slotIndex, string? weaponName, double projectileMassKg)
    {
        if (double.IsFinite(projectileMassKg) && projectileMassKg > 0.0)
        {
            if (projectileMassKg >= 0.220)
            {
                return GunCalibre.Cannon30mm;
            }
            if (projectileMassKg >= 0.075)
            {
                return GunCalibre.Hispano20mm;
            }
            if (projectileMassKg >= 0.025)
            {
                return GunCalibre.Browning50;
            }
            return GunCalibre.Browning303;
        }

        return ClassifyGunCalibre(slotIndex, weaponName);
    }

    /// <summary>
    /// Evaluates the wind-driven Junkers Ju 87 <i>Jericho-Trompete</i> dive siren acoustics
    /// (Spec 0115). Strictly silent (<c>Gain == 0</c>) when <paramref name="enabled"/> is
    /// <see langword="false"/>, on the ground, or below airspeed onset so all non-siren
    /// fleet aircraft stay byte-identical.
    /// </summary>
    public static DiveSirenParams ComputeDiveSiren(
        double speedMs,
        double densityKgM3,
        double diveBrakeFraction,
        bool onGround,
        bool enabled)
    {
        if (!enabled || onGround || !double.IsFinite(speedMs) || speedMs <= 0.0)
        {
            return new DiveSirenParams(0.0, 460.0, 0.0);
        }

        double rho = double.IsFinite(densityKgM3) && densityKgM3 > 0.05 ? densityKgM3 : 1.225;
        double ias = speedMs * Math.Sqrt(rho / 1.225);
        double brake = double.IsFinite(diveBrakeFraction) ? Math.Clamp(diveBrakeFraction, 0.0, 1.0) : 0.0;

        // With dive brakes deployed, the siren blades clutch in early (~245 km/h IAS);
        // clean dives above cruise speed (~331 km/h IAS) spin up the siren automatically.
        double onsetIas = DiveSirenCleanOnsetIasMs - (DiveSirenCleanOnsetIasMs - DiveSirenBrakeOnsetIasMs) * brake;
        if (ias <= onsetIas)
        {
            return new DiveSirenParams(0.0, 460.0, 0.0);
        }

        double norm = Math.Clamp((ias - onsetIas) / (DiveSirenFullIasMs - onsetIas), 0.0, 1.15);
        double gainEnv = SmoothRamp(ias, onsetIas, onsetIas + 18.0);
        double gain = Math.Clamp(gainEnv * (0.22 + 0.78 * Math.Min(1.0, norm) * Math.Min(1.0, norm)), 0.0, 1.0);
        double freqHz = Math.Clamp(460.0 + 920.0 * norm, 420.0, 1650.0);
        double harmonicMix = Math.Clamp(0.28 + 0.34 * Math.Min(1.0, norm), 0.0, 0.70);
        return new DiveSirenParams(gain, freqHz, harmonicMix);
    }
}
