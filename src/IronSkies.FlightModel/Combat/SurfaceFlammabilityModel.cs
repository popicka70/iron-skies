using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>Deterministic flammability and kindling evaluation for one detonation event (spec 0057).</summary>
public readonly record struct SecondaryFireDecision(
    bool CanIgnite,
    double IgnitionChanceMultiplier,
    double KindleDelaySeconds,
    double BurnDurationSeconds,
    double FireScale,
    bool IsOilFuelPool);

/// <summary>
/// Engine-free, deterministic secondary-fire gating model (spec 0057 Layer 6b).
/// Models blast-snuff kindling delays (<c>2.5–15 s</c>), warhead incendiary multipliers,
/// weather attenuation (wetness, rain, snow), dry woodland fires, and hydrocarbon fuel
/// pools while strictly forbidding sustained HE fires on water, bare soil, sand, mud,
/// snow, or concrete runways. Allocates 0 B.
/// </summary>
public static class SurfaceFlammabilityModel
{
    public const double MinKindleDelaySeconds = 2.5;
    public const double MaxKindleDelaySeconds = 15.0;

    public static readonly SecondaryFireDecision NoFire =
        new(false, 0.0, 0.0, 0.0, 0.0, false);

    public static SecondaryFireDecision Evaluate(
        WarheadClass warhead,
        ExplosiveFillerKind filler,
        ImpactMediumKind medium,
        double surfaceWetness01,
        double rainIntensity01,
        double snowCover01,
        double fuelMassKg = 0.0)
    {
        // Water and mid-air bursts strictly extinguish/preclude ground fires for every ordnance type.
        if (medium == ImpactMediumKind.Water || medium == ImpactMediumKind.Air)
        {
            return NoFire;
        }

        double wet = Clamp01(double.IsFinite(surfaceWetness01) ? surfaceWetness01 : 0.0);
        double rain = Clamp01(double.IsFinite(rainIntensity01) ? rainIntensity01 : 0.0);
        double snow = Clamp01(double.IsFinite(snowCover01) ? snowCover01 : 0.0);
        double wxFactor = (1.0 - 0.55 * wet) * (1.0 - 0.50 * rain) * (1.0 - 0.45 * snow);

        bool isOilOrTank = warhead is WarheadClass.IncendiaryOil or WarheadClass.FuelTank;
        bool isThermite = warhead == WarheadClass.IncendiaryThermite;
        bool isIncendiary = isOilOrTank || isThermite;

        if (medium == ImpactMediumKind.UrbanStructure)
        {
            double warheadMult = warhead switch
            {
                WarheadClass.IncendiaryThermite => 3.00,
                WarheadClass.IncendiaryOil => 2.80,
                WarheadClass.FuelTank => 1.80,
                WarheadClass.HighCapacity => 1.35,
                WarheadClass.ArmorPiercing or WarheadClass.SemiArmorPiercing => 0.45,
                _ => filler == ExplosiveFillerKind.Aluminized ? 1.35 : 1.00,
            };

            if (warhead == WarheadClass.FuelTank && fuelMassKg <= StoreSystem.DropTankFireMinFuelKg)
            {
                return NoFire;
            }

            double mult = DeterministicMath.Clamp(warheadMult * wxFactor, 0.08, 3.0);
            double baseDelay = isIncendiary
                ? (isThermite ? 2.5 : 3.2)
                : (warhead is WarheadClass.ArmorPiercing or WarheadClass.SemiArmorPiercing ? 10.2 : 6.2);
            double delay = DeterministicMath.Clamp(
                baseDelay + wet * 3.0 + rain * 2.4 + snow * 1.8,
                MinKindleDelaySeconds,
                MaxKindleDelaySeconds);
            return new SecondaryFireDecision(
                CanIgnite: true,
                IgnitionChanceMultiplier: mult,
                KindleDelaySeconds: delay,
                BurnDurationSeconds: 180.0,
                FireScale: isIncendiary ? 1.15 : 1.0,
                IsOilFuelPool: isOilOrTank);
        }

        if (medium == ImpactMediumKind.ForestWoodland)
        {
            bool dryEnough = wet < 0.25 && snow < 0.05 && rain < 0.10;
            if (!dryEnough && !isIncendiary)
            {
                return NoFire;
            }

            if (warhead == WarheadClass.FuelTank && fuelMassKg <= StoreSystem.DropTankFireMinFuelKg)
            {
                return NoFire;
            }

            double mult = isIncendiary ? DeterministicMath.Clamp(1.6 * wxFactor, 0.2, 2.0) : DeterministicMath.Clamp(0.55 * wxFactor, 0.1, 0.7);
            if (mult <= 0.12 && !isThermite)
            {
                return NoFire;
            }

            double delay = DeterministicMath.Clamp(
                (isIncendiary ? 4.0 : 8.5) + wet * 3.5 + rain * 2.0,
                4.0,
                14.0);
            double burn = isOilOrTank ? 55.0 : (isThermite ? 95.0 : 75.0);
            return new SecondaryFireDecision(
                CanIgnite: true,
                IgnitionChanceMultiplier: mult,
                KindleDelaySeconds: delay,
                BurnDurationSeconds: burn,
                FireScale: isIncendiary ? 1.05 : 0.85,
                IsOilFuelPool: isOilOrTank);
        }

        // Non-combustible surfaces (SoilGrass, DrySand, Mud, ConcreteTarmac, Snow):
        // strictly zero sustained fire for HE warheads; short oil/avgas pool only for oil incendiaries & full drop tanks.
        if (isOilOrTank)
        {
            if (warhead == WarheadClass.FuelTank && fuelMassKg <= StoreSystem.DropTankFireMinFuelKg)
            {
                return NoFire;
            }

            if (rain > 0.75)
            {
                return NoFire;
            }

            double mass = warhead == WarheadClass.FuelTank ? fuelMassKg : 82.0;
            double burnSec = DeterministicMath.Clamp((8.0 + DeterministicMath.Pow(mass, 1.0 / 3.0) * 1.9) * (1.0 - 0.40 * rain) * (1.0 - 0.25 * snow), 6.0, 22.0);
            return new SecondaryFireDecision(
                CanIgnite: true,
                IgnitionChanceMultiplier: 1.0,
                KindleDelaySeconds: 0.4,
                BurnDurationSeconds: burnSec,
                FireScale: DeterministicMath.Clamp(0.55 + DeterministicMath.Pow(mass, 1.0 / 3.0) * 0.08, 0.6, 1.25),
                IsOilFuelPool: true);
        }

        return NoFire;
    }

    /// <summary>Smooth blast-snuff kindling ramp <c>[0, 1]</c> from smouldering embers to full active flame.</summary>
    public static double ComputeKindlingRamp(double elapsedSec, double kindleDelaySec)
    {
        if (elapsedSec <= 0.0) return 0.0;
        if (kindleDelaySec <= 0.01) return 1.0;
        double t = Clamp01(elapsedSec / kindleDelaySec);
        return t * t * (3.0 - 2.0 * t);
    }

    private static double Clamp01(double v) => v < 0.0 ? 0.0 : (v > 1.0 ? 1.0 : v);
}
