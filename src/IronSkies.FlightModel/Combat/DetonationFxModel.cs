using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>Linear RGB colour tuple for engine-free detonation FX palettes (spec 0057).</summary>
public readonly record struct DetonationColorRgb(double R, double G, double B);

/// <summary>Procedural crater rendering style selected by impact medium and warhead (spec 0057).</summary>
public enum CraterStyleKind : byte
{
    None = 0,
    SoilPit = 1,
    SandBowl = 2,
    SnowPit = 3,
    ConcreteSpall = 4,
}

/// <summary>
/// Hopkinson–Cranz scaled, medium- and chemistry-differentiated physical envelope for one
/// bomb/rocket/drop-tank detonation or impact event. Engine-free, deterministic, zero-alloc.
/// </summary>
public readonly struct DetonationFxProfile
{
    public double CubeRootYield { get; init; }
    public double EquivalentTntKg { get; init; }

    public double FlashDurationSec { get; init; }
    public double FlashPeakEnergy { get; init; }
    public double FlashRadiusM { get; init; }

    public double FireballDiameterM { get; init; }
    public double FireballDurationSec { get; init; }

    public double ShockwaveScourRadiusM { get; init; }
    public double ShockwaveDurationSec { get; init; }
    public double WilsonCloudRadiusM { get; init; }
    public double WilsonCloudDurationSec { get; init; }
    public double WilsonCloudOpacity { get; init; }

    public double EjectaHeightM { get; init; }
    public double EjectaConeMinDeg { get; init; }
    public double EjectaConeMaxDeg { get; init; }
    public int DebrisCountBase { get; init; }
    public bool HasIncendiarySparks { get; init; }
    public bool HasAluminizedStreaks { get; init; }

    public double WaterColumnHeightM { get; init; }
    public double WaterFoamRadiusM { get; init; }
    public double WaterFoamLifeSec { get; init; }

    public double CraterDiameterM { get; init; }
    public CraterStyleKind CraterStyle { get; init; }

    public double PlumeHeightM { get; init; }
    public double PlumeLifetimeSec { get; init; }
    public double PlumeCapRadiusM { get; init; }
    public double PlumeEmitSeconds { get; init; }

    public DetonationColorRgb SmokeShadow { get; init; }
    public DetonationColorRgb SmokeLit { get; init; }
    public DetonationColorRgb DustShadow { get; init; }
    public DetonationColorRgb DustLit { get; init; }
    public DetonationColorRgb FireCoreRgb { get; init; }
    public DetonationColorRgb FireOuterRgb { get; init; }
    public DetonationColorRgb FlashRgb { get; init; }

    public ImpactMediumKind Medium { get; init; }
    public bool HasGroundScour { get; init; }
    public double GroundDustScale { get; init; }
    public bool IsSubterraneanHeave { get; init; }
    public bool IsThermite { get; init; }
    public bool IsFuelFire { get; init; }

    public bool IsWater => WaterColumnHeightM > 0.0;
    public bool IsAirburst => Medium == ImpactMediumKind.Air;
}

/// <summary>
/// Deterministic Hopkinson–Cranz (<c>W_eq^(1/3)</c>) scaling model governing WW2 aerial
/// bomb explosions, Mach-stem scour rings, humidity-gated Wilson condensation clouds,
/// ejecta cones, toroidal smoke plumes, water columns, and surface craters (spec 0057).
/// Strictly uses <see cref="double"/> + <see cref="DeterministicMath"/>; allocates 0 B.
/// </summary>
public static class DetonationFxModel
{
    public const double WilsonHumidityThreshold = 0.58;
    public const double SpeedOfSoundMs = 343.0;
    public const double AmbientPressureKpa = 101.325;
    /// <summary>Threshold explosive filler mass (kg) triggering Tallboy/earthquake subterranean heave when buried.</summary>
    public const double SubterraneanHeaveMinExplosiveKg = 1500.0;
    /// <summary>Sedov–Taylor strong-blast front constant <c>k</c> in <c>R(t) = k · W^(1/5) · t^(2/5)</c>.</summary>
    private const double SedovTaylorCoeff = 23.0;

    /// <summary>TNT relative effectiveness (RE) per explosive chemistry.</summary>
    public static double RelativeEffectiveness(ExplosiveFillerKind filler) => filler switch
    {
        ExplosiveFillerKind.Tnt => 1.00,
        ExplosiveFillerKind.Amatol => 1.00,
        ExplosiveFillerKind.RdxCompB => 1.30,
        ExplosiveFillerKind.Aluminized => 1.10,
        ExplosiveFillerKind.ThermiteMagnesium => 0.0,
        ExplosiveFillerKind.HydrocarbonFuel => 0.0,
        _ => 1.00,
    };

    /// <summary>
    /// Deterministic ambient relative-humidity proxy <c>[0.12, 0.98]</c> derived from active
    /// weather preset signals so Wilson condensation domes appear in humid/overcast/rain/maritime
    /// weather and stay absent in arid <c>desert-clear</c> conditions.
    /// </summary>
    public static double ComputeAmbientRelativeHumidity(
        double rainIntensity,
        double overcastFactor,
        double surfaceWetness,
        bool isDesert,
        bool isCoastal)
    {
        double rain = Clamp01(rainIntensity);
        double overcast = Clamp01(overcastFactor);
        double wet = Clamp01(surfaceWetness);
        double baseRh = isDesert ? 0.22 : (isCoastal ? 0.72 : 0.52);
        double rh = baseRh + overcast * 0.22 + rain * 0.34 + wet * 0.16;
        return DeterministicMath.Clamp(rh, 0.12, 0.98);
    }

    /// <summary>Computes the full multi-stage physical detonation profile for one event.</summary>
    public static DetonationFxProfile Compute(in DetonationEvent evt, double relativeHumidity01)
    {
        double rh = Clamp01(double.IsFinite(relativeHumidity01) ? relativeHumidity01 : 0.55);
        ComputeMediumDustPalette(evt.Medium, out DetonationColorRgb dustShadow, out DetonationColorRgb dustLit);

        if (evt.EventKind == DetonationEventKind.KineticImpact)
        {
            return ComputeKineticImpact(in evt, dustShadow, dustLit);
        }

        if (evt.EventKind == DetonationEventKind.FuelDeflagration || evt.Warhead == WarheadClass.FuelTank)
        {
            return ComputeFuelDeflagration(in evt, dustShadow, dustLit);
        }

        if (evt.Warhead == WarheadClass.IncendiaryOil)
        {
            return ComputeOilIncendiary(in evt, dustShadow, dustLit);
        }

        if (evt.Warhead == WarheadClass.IncendiaryThermite)
        {
            return ComputeThermiteIncendiary(in evt, dustShadow, dustLit);
        }

        return ComputeHighExplosive(in evt, rh, dustShadow, dustLit);
    }

    /// <summary>
    /// Computes the unconstrained physical blast front radius (m) at <paramref name="elapsedSec"/>
    /// following a C¹-smooth Sedov–Taylor (<c>t^0.4</c>) supersonic strong-blast expansion
    /// transitioning to acoustic propagation at <see cref="SpeedOfSoundMs"/> (<c>343 m/s</c>).
    /// </summary>
    public static double ComputeFreeAirShockRadiusAt(double elapsedSec, double tntEquivalentKg)
    {
        if (!double.IsFinite(elapsedSec) || elapsedSec <= 0.0)
        {
            return 0.0;
        }

        if (!double.IsFinite(tntEquivalentKg) || tntEquivalentKg <= 0.0)
        {
            return SpeedOfSoundMs * elapsedSec;
        }

        ComputeSedovTransition(tntEquivalentKg, out double kW, out double tc, out double rc);
        if (elapsedSec <= tc)
        {
            return kW * DeterministicMath.Pow(elapsedSec, 0.4);
        }

        return rc + SpeedOfSoundMs * (elapsedSec - tc);
    }

    /// <summary>
    /// Exact inverse of <see cref="ComputeFreeAirShockRadiusAt"/>: returns shockwave arrival time (s)
    /// at <paramref name="distanceM"/> for <paramref name="tntEquivalentKg"/> TNT equivalent,
    /// matching supersonic Sedov–Taylor near-field and <c>343 m/s</c> acoustic far-field.
    /// </summary>
    public static double ComputeShockArrivalSec(double distanceM, double tntEquivalentKg)
    {
        if (!double.IsFinite(distanceM) || distanceM <= 0.0)
        {
            return 0.0;
        }

        if (!double.IsFinite(tntEquivalentKg) || tntEquivalentKg <= 0.0)
        {
            return distanceM / SpeedOfSoundMs;
        }

        ComputeSedovTransition(tntEquivalentKg, out double kW, out double tc, out double rc);
        if (distanceM <= rc)
        {
            double ratio = distanceM / kW;
            return DeterministicMath.Pow(ratio, 2.5);
        }

        return tc + (distanceM - rc) / SpeedOfSoundMs;
    }

    /// <summary>
    /// Deterministic Kinney–Graham / Friedlander peak incident blast overpressure (kPa) at
    /// <paramref name="distanceM"/> for <paramref name="tntEquivalentKg"/> TNT equivalent.
    /// Used to drive optical shockwave refraction strength, tree whip, and airframe buffet.
    /// </summary>
    public static double ComputeOverpressureKpa(double distanceM, double tntEquivalentKg)
    {
        if (!double.IsFinite(distanceM) || !double.IsFinite(tntEquivalentKg) || tntEquivalentKg <= 0.0)
        {
            return 0.0;
        }

        double cbrtW = DeterministicMath.Pow(tntEquivalentKg, 1.0 / 3.0);
        double d = distanceM < 0.0 ? 0.0 : distanceM;
        double z = DeterministicMath.Max(0.25, d / cbrtW);

        double z45 = z / 4.5;
        double z048 = z / 0.048;
        double z032 = z / 0.32;
        double z135 = z / 1.35;

        double num = 808.0 * (1.0 + z45 * z45);
        double den = DeterministicMath.Sqrt(1.0 + z048 * z048)
            * DeterministicMath.Sqrt(1.0 + z032 * z032)
            * DeterministicMath.Sqrt(1.0 + z135 * z135);
        return AmbientPressureKpa * (num / den);
    }

    /// <summary>
    /// Expanding shockwave scour/dome front radius at <paramref name="elapsedSec"/>, following
    /// Sedov–Taylor (<c>t^0.4</c>) transitioning smoothly to acoustic <c>343 m/s</c> expansion
    /// and reaching <see cref="DetonationFxProfile.ShockwaveScourRadiusM"/> at
    /// <see cref="DetonationFxProfile.ShockwaveDurationSec"/>.
    /// </summary>
    public static double ComputeShockwaveRadiusAt(in DetonationFxProfile profile, double elapsedSec)
    {
        if (profile.ShockwaveScourRadiusM <= 0.0 || profile.ShockwaveDurationSec <= 0.0 || elapsedSec <= 0.0)
        {
            return 0.0;
        }

        if (elapsedSec >= profile.ShockwaveDurationSec)
        {
            return profile.ShockwaveScourRadiusM;
        }

        if (profile.EquivalentTntKg > 0.0)
        {
            double rNow = ComputeFreeAirShockRadiusAt(elapsedSec, profile.EquivalentTntKg);
            double rEnd = ComputeFreeAirShockRadiusAt(profile.ShockwaveDurationSec, profile.EquivalentTntKg);
            if (rEnd > 1e-9)
            {
                return profile.ShockwaveScourRadiusM * DeterministicMath.Clamp(rNow / rEnd, 0.0, 1.0);
            }
        }

        double u = DeterministicMath.Clamp(elapsedSec / profile.ShockwaveDurationSec, 0.0, 1.0);
        return profile.ShockwaveScourRadiusM * DeterministicMath.Pow(u, 0.42);
    }

    private static void ComputeSedovTransition(double tntEquivalentKg, out double kW, out double tc, out double rc)
    {
        kW = SedovTaylorCoeff * DeterministicMath.Pow(tntEquivalentKg, 0.2);
        double speedRatio = (0.4 * kW) / SpeedOfSoundMs;
        tc = DeterministicMath.Pow(speedRatio, 5.0 / 3.0);
        rc = kW * DeterministicMath.Pow(tc, 0.4);
    }

    private static DetonationFxProfile ComputeHighExplosive(
        in DetonationEvent evt,
        double rh,
        DetonationColorRgb dustShadow,
        DetonationColorRgb dustLit)
    {
        double explosiveKg = double.IsFinite(evt.ExplosiveKg) && evt.ExplosiveKg > 0.0 ? evt.ExplosiveKg : 1.0;
        double re = evt.Filler == ExplosiveFillerKind.RdxCompB && evt.Warhead != WarheadClass.RocketHe
            ? 1.25
            : (evt.Filler == ExplosiveFillerKind.RdxCompB ? 1.15 : RelativeEffectiveness(evt.Filler));
        if (re <= 0.0) re = 1.0;
        double wEq = explosiveKg * re;
        double c = DeterministicMath.Pow(wEq, 1.0 / 3.0);

        bool isHc = evt.Warhead == WarheadClass.HighCapacity;
        bool isMc = evt.Warhead == WarheadClass.MediumCapacity;
        bool isTorpedo = evt.Warhead == WarheadClass.Torpedo;
        bool isAlum = evt.Filler == ExplosiveFillerKind.Aluminized || isTorpedo;
        bool isWater = evt.Medium == ImpactMediumKind.Water || isTorpedo;
        bool isAir = evt.Medium == ImpactMediumKind.Air;
        bool isBuried = evt.IsBuriedOrInterior && !isWater && !isAir;
        bool isEarthquakeHeave = isBuried && explosiveKg >= SubterraneanHeaveMinExplosiveKg;

        // Fireball scaling (short-lived cased HE core; MC/HC/Aluminized expand further).
        double fireballDia = isHc
            ? 4.25 * DeterministicMath.Pow(c, 1.04)
            : 2.60 * DeterministicMath.Pow(c, 1.06) * (isAlum ? 1.10 : (isMc ? 1.08 : 1.0));
        double fireballDur = 0.16 * DeterministicMath.Pow(c, 1.02)
            * (isHc ? 1.18 : 1.0)
            * (isAlum ? 1.15 : 1.0);

        // Actinic flash (5-60 ms blinding core + ground bounce).
        double flashDur = DeterministicMath.Clamp(0.022 + 0.008 * c, 0.025, 0.11);
        double flashEnergy = DeterministicMath.Clamp(4.0 + 3.2 * c, 5.0, 42.0);
        double flashRadius = DeterministicMath.Clamp(22.0 + 18.0 * c, 28.0, 260.0);

        // Mach-stem ground dust scour ring.
        double shockR = 7.4 * DeterministicMath.Pow(c, 1.12) * (isHc ? 1.08 : 1.0);
        double shockDur = DeterministicMath.Clamp(0.28 + 0.13 * c, 0.30, 1.80);

        // Humidity-gated Wilson condensation dome (suppressed in dry desert air).
        double wilsonOpacity = 0.0;
        double wilsonR = 0.0;
        double wilsonDur = 0.0;
        if (rh >= WilsonHumidityThreshold || isWater)
        {
            double effRh = isWater ? DeterministicMath.Max(rh, 0.72) : rh;
            double rhFrac = Clamp01((effRh - WilsonHumidityThreshold) / (1.0 - WilsonHumidityThreshold));
            wilsonOpacity = (0.18 + 0.42 * rhFrac) * (isHc ? 1.25 : 1.0);
            wilsonOpacity = DeterministicMath.Clamp(wilsonOpacity, 0.0, 0.72);
            wilsonR = (isHc ? 5.8 : 4.2) * c;
            wilsonDur = DeterministicMath.Clamp(0.11 + 0.026 * c, 0.10, 0.45);
        }

        // Ejecta curtain cone angle & debris budget.
        double coneMin = isHc ? 30.0 : (evt.Warhead == WarheadClass.RocketHe ? 35.0 : 45.0);
        double coneMax = isHc ? 50.0 : (evt.Warhead == WarheadClass.RocketHe ? 60.0 : 65.0);
        double ejectaH = 8.2 * DeterministicMath.Pow(c, 1.20) * (isTorpedo ? 1.45 : 1.0);
        int debrisCount = (int)DeterministicMath.Clamp(16.0 + 5.2 * c, 14.0, 64.0);
        if (isHc) debrisCount = (int)DeterministicMath.Clamp(debrisCount * 0.70, 14.0, 48.0);

        // Crater excavation.
        double soilCrater = 1.35 * DeterministicMath.Pow(c, 1.08);
        CraterStyleKind craterStyle = CraterStyleKind.SoilPit;
        double craterDia = soilCrater;
        switch (evt.Medium)
        {
            case ImpactMediumKind.Water:
            case ImpactMediumKind.Air:
                craterStyle = CraterStyleKind.None;
                craterDia = 0.0;
                break;
            case ImpactMediumKind.DrySand:
                craterStyle = CraterStyleKind.SandBowl;
                craterDia = soilCrater * 1.18;
                break;
            case ImpactMediumKind.Snow:
                craterStyle = CraterStyleKind.SnowPit;
                craterDia = soilCrater * 1.05;
                break;
            case ImpactMediumKind.ConcreteTarmac:
                craterStyle = CraterStyleKind.ConcreteSpall;
                craterDia = soilCrater * 0.36;
                break;
            case ImpactMediumKind.UrbanStructure:
                craterStyle = CraterStyleKind.ConcreteSpall;
                craterDia = soilCrater * 0.55;
                break;
        }

        // Buoyant toroidal smoke plume.
        double plumeH = 16.2 * DeterministicMath.Pow(c, 1.16);
        double plumeLife = DeterministicMath.Clamp(11.5 * DeterministicMath.Pow(c, 1.05), 10.0, 160.0);
        double plumeCapR = DeterministicMath.Clamp(plumeH * 0.28, 4.0, 82.0);
        double plumeEmit = DeterministicMath.Clamp(plumeLife * 0.14, 1.8, 12.0);

        double groundDustScale = (isWater || isAir) ? 0.0 : 1.0;

        // Buried / delayed AP-SAP suppression vs Tallboy/earthquake subterranean heave.
        if (isEarthquakeHeave)
        {
            // Deep subterranean seismic heave (e.g. Tallboy 12,000 lb): suppress initial prompt actinic
            // flash while driving a massive dark earth column, steep rock geyser and strong seismic wave.
            flashEnergy *= 0.28;
            flashDur *= 0.65;
            fireballDia *= 0.42;
            fireballDur *= 0.65;
            shockR *= 1.18;
            shockDur = DeterministicMath.Clamp(shockDur * 1.25, 0.35, 2.40);
            wilsonOpacity *= 0.55;
            coneMin = 68.0;
            coneMax = 88.0;
            ejectaH *= 1.55;
            craterDia *= 1.48;
            plumeH *= 1.28;
            plumeCapR *= 1.15;
            plumeLife = DeterministicMath.Clamp(plumeLife * 1.25, 10.0, 210.0);
            debrisCount = (int)DeterministicMath.Clamp(debrisCount * 1.35, 24.0, 96.0);
            groundDustScale = 1.45;
        }
        else if (isBuried)
        {
            fireballDia *= 0.28;
            fireballDur *= 0.45;
            flashEnergy *= 0.30;
            shockR *= 0.35;
            wilsonOpacity *= 0.25;
            coneMin = 75.0;
            coneMax = 88.0;
            ejectaH *= 1.18;
            craterDia *= 1.35;
            plumeH *= 0.72;
            plumeCapR *= 0.68;
        }

        // Airburst / flak puff: spherical air shockwave, sharp actinic flash, black/grey cordite cloud,
        // spherical steel fragmentation sparks, zero ground dust skirt, zero crater.
        if (isAir)
        {
            fireballDia *= 0.65;
            fireballDur *= 0.55;
            shockR *= 0.75;
            shockDur = DeterministicMath.Clamp(shockDur * 0.75, 0.16, 1.35);
            coneMin = -90.0;
            coneMax = 90.0;
            ejectaH = DeterministicMath.Clamp(5.5 * c, 4.0, 48.0);
            debrisCount = (int)DeterministicMath.Clamp(12.0 + 4.0 * c, 12.0, 40.0);
            plumeH = DeterministicMath.Clamp(4.5 * c, 4.0, 38.0);
            plumeCapR = DeterministicMath.Clamp(2.4 * c, 2.5, 22.0);
            plumeLife = DeterministicMath.Clamp(7.0 + 2.8 * c, 7.0, 26.0);
            plumeEmit = DeterministicMath.Clamp(0.35 + 0.15 * c, 0.35, 1.8);
            groundDustScale = 0.0;
        }

        // Water medium: Cole/Glasstone hollow aerated water column, zero fire/soot/crater.
        double waterColH = 0.0;
        double waterFoamR = 0.0;
        double waterFoamLife = 0.0;
        if (isWater)
        {
            fireballDia = 0.0;
            fireballDur = 0.0;
            flashEnergy *= 0.55;
            waterColH = 11.2 * DeterministicMath.Pow(c, 1.21);
            waterFoamR = 7.2 * c;
            waterFoamLife = DeterministicMath.Clamp(18.0 + 3.0 * c, 20.0, 48.0);
            plumeH = 0.0;
            plumeLife = 0.0;
            plumeCapR = 0.0;
            plumeEmit = 0.0;
        }

        ComputeFillerPalette(
            evt.Filler,
            out DetonationColorRgb smokeShadow,
            out DetonationColorRgb smokeLit,
            out DetonationColorRgb fireCore,
            out DetonationColorRgb fireOuter,
            out DetonationColorRgb flashRgb);

        if (isAir)
        {
            smokeShadow = new DetonationColorRgb(0.018, 0.018, 0.020);
            smokeLit = new DetonationColorRgb(0.12, 0.12, 0.13);
        }
        else if (isEarthquakeHeave)
        {
            // Dark excavated earth & soot column.
            smokeShadow = new DetonationColorRgb(
                smokeShadow.R * 0.5 + dustShadow.R * 0.5,
                smokeShadow.G * 0.5 + dustShadow.G * 0.5,
                smokeShadow.B * 0.5 + dustShadow.B * 0.5);
            smokeLit = new DetonationColorRgb(
                smokeLit.R * 0.45 + dustLit.R * 0.55,
                smokeLit.G * 0.45 + dustLit.G * 0.55,
                smokeLit.B * 0.45 + dustLit.B * 0.55);
        }

        return new DetonationFxProfile
        {
            Medium = evt.Medium,
            HasGroundScour = !isWater && !isAir && shockR > 0.0,
            GroundDustScale = groundDustScale,
            IsSubterraneanHeave = isEarthquakeHeave,
            IsThermite = false,
            IsFuelFire = false,
            CubeRootYield = c,
            EquivalentTntKg = wEq,
            FlashDurationSec = flashDur,
            FlashPeakEnergy = flashEnergy,
            FlashRadiusM = flashRadius,
            FireballDiameterM = fireballDia,
            FireballDurationSec = fireballDur,
            ShockwaveScourRadiusM = shockR,
            ShockwaveDurationSec = shockDur,
            WilsonCloudRadiusM = wilsonR,
            WilsonCloudDurationSec = wilsonDur,
            WilsonCloudOpacity = wilsonOpacity,
            EjectaHeightM = ejectaH,
            EjectaConeMinDeg = coneMin,
            EjectaConeMaxDeg = coneMax,
            DebrisCountBase = isWater ? 0 : debrisCount,
            HasIncendiarySparks = evt.Filler == ExplosiveFillerKind.RdxCompB || isAir,
            HasAluminizedStreaks = isAlum && !isWater,
            WaterColumnHeightM = waterColH,
            WaterFoamRadiusM = waterFoamR,
            WaterFoamLifeSec = waterFoamLife,
            CraterDiameterM = craterDia,
            CraterStyle = craterStyle,
            PlumeHeightM = plumeH,
            PlumeLifetimeSec = plumeLife,
            PlumeCapRadiusM = plumeCapR,
            PlumeEmitSeconds = plumeEmit,
            SmokeShadow = smokeShadow,
            SmokeLit = smokeLit,
            DustShadow = dustShadow,
            DustLit = dustLit,
            FireCoreRgb = fireCore,
            FireOuterRgb = fireOuter,
            FlashRgb = flashRgb,
        };
    }

    private static DetonationFxProfile ComputeFuelDeflagration(
        in DetonationEvent evt,
        DetonationColorRgb dustShadow,
        DetonationColorRgb dustLit)
    {
        bool isWater = evt.Medium == ImpactMediumKind.Water;
        bool isAir = evt.Medium == ImpactMediumKind.Air;
        double fuelKg = evt.FuelMassKg > 0.0 ? evt.FuelMassKg : 120.0;
        double f = DeterministicMath.Pow(DeterministicMath.Clamp(fuelKg, 10.0, 25_000.0), 1.0 / 3.0);
        double bleveTnt = evt.ExplosiveKg > 0.0 && double.IsFinite(evt.ExplosiveKg) ? evt.ExplosiveKg : 0.0;
        double bleveC = bleveTnt > 0.0 ? DeterministicMath.Pow(bleveTnt, 1.0 / 3.0) : 0.0;
        double bleveShockR = (!isWater && bleveC > 0.0) ? DeterministicMath.Clamp(4.6 * bleveC, 8.0, 95.0) : 0.0;
        double bleveShockDur = bleveShockR > 0.0 ? DeterministicMath.Clamp(0.28 + 0.10 * bleveC, 0.30, 1.60) : 0.0;

        return new DetonationFxProfile
        {
            Medium = evt.Medium,
            HasGroundScour = !isWater && !isAir && bleveShockR > 0.0,
            GroundDustScale = (isWater || isAir) ? 0.0 : (bleveShockR > 0.0 ? 0.65 : 0.25),
            IsSubterraneanHeave = false,
            IsThermite = false,
            IsFuelFire = !isWater,
            CubeRootYield = f * 0.55,
            EquivalentTntKg = bleveTnt,
            FlashDurationSec = isWater ? 0.0 : DeterministicMath.Clamp(0.10 + 0.014 * f, 0.14, 0.42),
            FlashPeakEnergy = isWater ? 0.0 : DeterministicMath.Clamp(7.5 + 1.2 * f, 9.5, 34.0),
            FlashRadiusM = isWater ? 0.0 : DeterministicMath.Clamp(35.0 + 8.0 * f, 65.0, 240.0),
            FireballDiameterM = isWater ? 0.0 : DeterministicMath.Clamp(2.85 * f, 10.0, 72.0),
            FireballDurationSec = isWater ? 0.0 : DeterministicMath.Clamp(1.8 + 0.36 * f, 2.8, 9.5),
            ShockwaveScourRadiusM = bleveShockR,
            ShockwaveDurationSec = bleveShockDur,
            EjectaHeightM = isWater ? 0.0 : DeterministicMath.Clamp(1.6 * f, 8.0, 38.0),
            EjectaConeMinDeg = 25.0,
            EjectaConeMaxDeg = 55.0,
            DebrisCountBase = isWater ? 0 : (int)DeterministicMath.Clamp(6.0 + 1.8 * f, 12.0, 48.0),
            WaterColumnHeightM = isWater ? 8.5 * f * 0.45 : 0.0,
            WaterFoamRadiusM = isWater ? 4.5 * f : 0.0,
            WaterFoamLifeSec = isWater ? 14.0 : 0.0,
            CraterDiameterM = 0.0,
            CraterStyle = CraterStyleKind.None,
            PlumeHeightM = isWater ? 0.0 : DeterministicMath.Clamp(9.5 * f, 36.0, 260.0),
            PlumeLifetimeSec = isWater ? 0.0 : DeterministicMath.Clamp(24.0 + 4.5 * f, 30.0, 140.0),
            PlumeCapRadiusM = isWater ? 0.0 : DeterministicMath.Clamp(3.1 * f, 12.0, 72.0),
            PlumeEmitSeconds = isWater ? 0.0 : DeterministicMath.Clamp(6.5 + 0.45 * f, 8.5, 18.0),
            SmokeShadow = new DetonationColorRgb(0.012, 0.012, 0.014),
            SmokeLit = new DetonationColorRgb(0.075, 0.072, 0.070),
            DustShadow = dustShadow,
            DustLit = dustLit,
            FireCoreRgb = new DetonationColorRgb(2.2, 0.98, 0.22),
            FireOuterRgb = new DetonationColorRgb(1.35, 0.28, 0.03),
            FlashRgb = new DetonationColorRgb(1.0, 0.68, 0.28),
        };
    }

    private static DetonationFxProfile ComputeOilIncendiary(
        in DetonationEvent evt,
        DetonationColorRgb dustShadow,
        DetonationColorRgb dustLit)
    {
        bool isWater = evt.Medium == ImpactMediumKind.Water;
        bool isAir = evt.Medium == ImpactMediumKind.Air;
        double fillKg = evt.ExplosiveKg > 0.0 ? evt.ExplosiveKg : 82.0;
        double f = DeterministicMath.Pow(fillKg, 1.0 / 3.0);
        return new DetonationFxProfile
        {
            Medium = evt.Medium,
            HasGroundScour = !isWater && !isAir,
            GroundDustScale = (isWater || isAir) ? 0.0 : 0.5,
            IsSubterraneanHeave = false,
            IsThermite = false,
            IsFuelFire = !isWater,
            CubeRootYield = f,
            EquivalentTntKg = 0.0,
            FlashDurationSec = isWater ? 0.03 : 0.12,
            FlashPeakEnergy = isWater ? 1.5 : 11.0,
            FlashRadiusM = isWater ? 18.0 : 75.0,
            FireballDiameterM = isWater ? 0.0 : DeterministicMath.Clamp(3.7 * f, 13.0, 24.0),
            FireballDurationSec = isWater ? 0.0 : DeterministicMath.Clamp(2.2 + 0.42 * f, 3.4, 5.4),
            ShockwaveScourRadiusM = isWater ? 4.0 : 7.0,
            ShockwaveDurationSec = 0.35,
            EjectaHeightM = isWater ? 0.0 : 14.0,
            EjectaConeMinDeg = 22.0,
            EjectaConeMaxDeg = 58.0,
            DebrisCountBase = isWater ? 0 : 20,
            HasIncendiarySparks = !isWater,
            WaterColumnHeightM = isWater ? 18.0 : 0.0,
            WaterFoamRadiusM = isWater ? 12.0 : 0.0,
            WaterFoamLifeSec = isWater ? 16.0 : 0.0,
            CraterDiameterM = (isWater || isAir) ? 0.0 : 1.3,
            CraterStyle = (isWater || isAir) ? CraterStyleKind.None : CraterStyleKind.SoilPit,
            PlumeHeightM = isWater ? 0.0 : 62.0,
            PlumeLifetimeSec = isWater ? 0.0 : 78.0,
            PlumeCapRadiusM = isWater ? 0.0 : 22.0,
            PlumeEmitSeconds = isWater ? 0.0 : 11.0,
            SmokeShadow = new DetonationColorRgb(0.010, 0.010, 0.012),
            SmokeLit = new DetonationColorRgb(0.068, 0.066, 0.066),
            DustShadow = dustShadow,
            DustLit = dustLit,
            FireCoreRgb = new DetonationColorRgb(2.4, 1.08, 0.25),
            FireOuterRgb = new DetonationColorRgb(1.45, 0.30, 0.03),
            FlashRgb = new DetonationColorRgb(1.0, 0.72, 0.30),
        };
    }

    private static DetonationFxProfile ComputeThermiteIncendiary(
        in DetonationEvent evt,
        DetonationColorRgb dustShadow,
        DetonationColorRgb dustLit)
    {
        bool isWater = evt.Medium == ImpactMediumKind.Water;
        bool isAir = evt.Medium == ImpactMediumKind.Air;
        return new DetonationFxProfile
        {
            Medium = evt.Medium,
            HasGroundScour = false,
            GroundDustScale = 0.0,
            IsSubterraneanHeave = false,
            IsThermite = !isWater && !isAir,
            IsFuelFire = false,
            CubeRootYield = 2.0,
            EquivalentTntKg = 0.0,
            FlashDurationSec = isWater ? 0.0 : 0.35,
            FlashPeakEnergy = isWater ? 0.0 : 16.0,
            FlashRadiusM = isWater ? 0.0 : 88.0,
            FireballDiameterM = isWater ? 0.0 : 7.5,
            FireballDurationSec = isWater ? 0.0 : 2.1,
            ShockwaveScourRadiusM = 0.0,
            ShockwaveDurationSec = 0.0,
            EjectaHeightM = isWater ? 0.0 : 16.0,
            EjectaConeMinDeg = 20.0,
            EjectaConeMaxDeg = 70.0,
            DebrisCountBase = isWater ? 0 : 42,
            HasIncendiarySparks = !isWater,
            HasAluminizedStreaks = !isWater,
            WaterColumnHeightM = isWater ? 10.0 : 0.0,
            WaterFoamRadiusM = isWater ? 8.0 : 0.0,
            WaterFoamLifeSec = isWater ? 10.0 : 0.0,
            CraterDiameterM = 0.0,
            CraterStyle = CraterStyleKind.None,
            PlumeHeightM = isWater ? 0.0 : 34.0,
            PlumeLifetimeSec = isWater ? 0.0 : 38.0,
            PlumeCapRadiusM = isWater ? 0.0 : 14.0,
            PlumeEmitSeconds = isWater ? 0.0 : 7.5,
            SmokeShadow = new DetonationColorRgb(0.28, 0.29, 0.31),
            SmokeLit = new DetonationColorRgb(0.72, 0.74, 0.76),
            DustShadow = dustShadow,
            DustLit = dustLit,
            FireCoreRgb = new DetonationColorRgb(3.0, 2.9, 2.6),
            FireOuterRgb = new DetonationColorRgb(2.2, 1.9, 1.25),
            FlashRgb = new DetonationColorRgb(0.95, 0.98, 1.0),
        };
    }

    private static DetonationFxProfile ComputeKineticImpact(
        in DetonationEvent evt,
        DetonationColorRgb dustShadow,
        DetonationColorRgb dustLit)
    {
        bool isWater = evt.Medium == ImpactMediumKind.Water;
        bool isAir = evt.Medium == ImpactMediumKind.Air;
        return new DetonationFxProfile
        {
            Medium = evt.Medium,
            HasGroundScour = false,
            GroundDustScale = (isWater || isAir) ? 0.0 : 0.4,
            IsSubterraneanHeave = false,
            IsThermite = false,
            IsFuelFire = false,
            CubeRootYield = 0.7,
            EquivalentTntKg = 0.0,
            FlashDurationSec = 0.0,
            FlashPeakEnergy = 0.0,
            FlashRadiusM = 0.0,
            FireballDiameterM = 0.0,
            FireballDurationSec = 0.0,
            ShockwaveScourRadiusM = 0.0,
            ShockwaveDurationSec = 0.0,
            EjectaHeightM = (isWater || isAir) ? 0.0 : 6.0,
            EjectaConeMinDeg = 50.0,
            EjectaConeMaxDeg = 82.0,
            DebrisCountBase = (isWater || isAir) ? 0 : 6,
            WaterColumnHeightM = isWater ? 11.0 : 0.0,
            WaterFoamRadiusM = isWater ? 4.5 : 0.0,
            WaterFoamLifeSec = isWater ? 8.0 : 0.0,
            CraterDiameterM = 0.0,
            CraterStyle = CraterStyleKind.None,
            PlumeHeightM = (isWater || isAir) ? 0.0 : 7.5,
            PlumeLifetimeSec = (isWater || isAir) ? 0.0 : 3.2,
            PlumeCapRadiusM = (isWater || isAir) ? 0.0 : 3.2,
            PlumeEmitSeconds = (isWater || isAir) ? 0.0 : 0.5,
            SmokeShadow = dustShadow,
            SmokeLit = dustLit,
            DustShadow = dustShadow,
            DustLit = dustLit,
            FireCoreRgb = new DetonationColorRgb(0.0, 0.0, 0.0),
            FireOuterRgb = new DetonationColorRgb(0.0, 0.0, 0.0),
            FlashRgb = new DetonationColorRgb(0.0, 0.0, 0.0),
        };
    }

    private static void ComputeFillerPalette(
        ExplosiveFillerKind filler,
        out DetonationColorRgb smokeShadow,
        out DetonationColorRgb smokeLit,
        out DetonationColorRgb fireCore,
        out DetonationColorRgb fireOuter,
        out DetonationColorRgb flashRgb)
    {
        switch (filler)
        {
            case ExplosiveFillerKind.Amatol:
                smokeShadow = new DetonationColorRgb(0.055, 0.048, 0.042);
                smokeLit = new DetonationColorRgb(0.30, 0.27, 0.23);
                fireCore = new DetonationColorRgb(2.45, 1.35, 0.36);
                fireOuter = new DetonationColorRgb(1.30, 0.32, 0.04);
                flashRgb = new DetonationColorRgb(1.0, 0.84, 0.52);
                break;
            case ExplosiveFillerKind.RdxCompB:
                smokeShadow = new DetonationColorRgb(0.025, 0.028, 0.032);
                smokeLit = new DetonationColorRgb(0.20, 0.21, 0.24);
                fireCore = new DetonationColorRgb(2.75, 1.95, 0.90);
                fireOuter = new DetonationColorRgb(1.55, 0.48, 0.08);
                flashRgb = new DetonationColorRgb(1.0, 0.94, 0.78);
                break;
            case ExplosiveFillerKind.Aluminized:
                smokeShadow = new DetonationColorRgb(0.045, 0.046, 0.050);
                smokeLit = new DetonationColorRgb(0.38, 0.39, 0.42);
                fireCore = new DetonationColorRgb(2.95, 2.35, 1.25);
                fireOuter = new DetonationColorRgb(1.75, 0.62, 0.12);
                flashRgb = new DetonationColorRgb(1.0, 0.96, 0.86);
                break;
            case ExplosiveFillerKind.Tnt:
            default:
                smokeShadow = new DetonationColorRgb(0.015, 0.014, 0.016);
                smokeLit = new DetonationColorRgb(0.14, 0.13, 0.12);
                fireCore = new DetonationColorRgb(2.55, 1.48, 0.38);
                fireOuter = new DetonationColorRgb(1.35, 0.26, 0.03);
                flashRgb = new DetonationColorRgb(1.0, 0.88, 0.58);
                break;
        }
    }

    private static void ComputeMediumDustPalette(
        ImpactMediumKind medium,
        out DetonationColorRgb shadow,
        out DetonationColorRgb lit)
    {
        switch (medium)
        {
            case ImpactMediumKind.DrySand:
                shadow = new DetonationColorRgb(0.22, 0.17, 0.10);
                lit = new DetonationColorRgb(0.68, 0.54, 0.34);
                break;
            case ImpactMediumKind.Mud:
                shadow = new DetonationColorRgb(0.042, 0.032, 0.024);
                lit = new DetonationColorRgb(0.19, 0.15, 0.11);
                break;
            case ImpactMediumKind.Snow:
                shadow = new DetonationColorRgb(0.32, 0.35, 0.40);
                lit = new DetonationColorRgb(0.84, 0.87, 0.92);
                break;
            case ImpactMediumKind.ConcreteTarmac:
                shadow = new DetonationColorRgb(0.19, 0.19, 0.18);
                lit = new DetonationColorRgb(0.56, 0.55, 0.53);
                break;
            case ImpactMediumKind.UrbanStructure:
                shadow = new DetonationColorRgb(0.14, 0.11, 0.10);
                lit = new DetonationColorRgb(0.46, 0.36, 0.31);
                break;
            case ImpactMediumKind.ForestWoodland:
                shadow = new DetonationColorRgb(0.075, 0.068, 0.048);
                lit = new DetonationColorRgb(0.30, 0.26, 0.18);
                break;
            case ImpactMediumKind.Water:
                shadow = new DetonationColorRgb(0.34, 0.42, 0.46);
                lit = new DetonationColorRgb(0.86, 0.92, 0.96);
                break;
            case ImpactMediumKind.Air:
                shadow = new DetonationColorRgb(0.018, 0.018, 0.020);
                lit = new DetonationColorRgb(0.12, 0.12, 0.13);
                break;
            case ImpactMediumKind.SoilGrass:
            default:
                shadow = new DetonationColorRgb(0.085, 0.068, 0.050);
                lit = new DetonationColorRgb(0.34, 0.27, 0.20);
                break;
        }
    }

    private static double Clamp01(double v) => v < 0.0 ? 0.0 : (v > 1.0 ? 1.0 : v);
}
