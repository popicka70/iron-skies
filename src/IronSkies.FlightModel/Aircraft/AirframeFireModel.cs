using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>Physical onboard fire class governing fuel feed, airflow response, and extinguishing physics (Spec 0159).</summary>
public enum FireClass : byte
{
    None = 0,
    EngineOilFuel = 1,
    PressurizedFuelLine = 2,
    FuelTank = 3,
    Tailpipe = 4,
}

/// <summary>Historical engine-bay chemical fire extinguishing agent class (Spec 0159).</summary>
public enum ExtinguisherType : byte
{
    None = 0,
    Co2 = 1,
    MethylBromide = 2,
}

/// <summary>Historical ammunition propellant chemistry governing thermal cook-off threshold (Spec 0159).</summary>
public enum AmmoPropellantType : byte
{
    Cordite = 0,
    Nitrocellulose = 1,
}

/// <summary>
/// Zero-allocation per-step flight, atmosphere, propulsion, and countermeasure snapshot passed into
/// <see cref="AirframeDamageState.StepFireAndThermals"/> (Spec 0159).
/// </summary>
public readonly struct FireFlightContext
{
    public readonly double AmbientPressurePa;
    public readonly double AmbientTempC;
    public readonly double AirDensityRatio;
    public readonly double IasMs;
    public readonly double BetaRad;
    public readonly double RemainingFuelKg;
    public readonly bool ExtinguishPressed;
    public readonly byte EngineExtinguishMask;
    public readonly byte FuelShutoffMask;
    public readonly byte EngineFeatheredMask;
    public readonly byte EngineFuelCutMask;
    public readonly byte EngineWindmillingMask;
    public readonly double CowlOpen0;
    public readonly double CowlOpen1;
    public readonly double CowlOpen2;
    public readonly double CowlOpen3;
    public readonly double ExhaustTempC0;
    public readonly double ExhaustTempC1;
    public readonly double ExhaustTempC2;
    public readonly double ExhaustTempC3;
    public readonly double OilPressurePsi0;
    public readonly double OilPressurePsi1;
    public readonly double OilPressurePsi2;
    public readonly double OilPressurePsi3;
    public readonly bool EnforceFiniteExtinguisher;

    public FireFlightContext(
        double ambientPressurePa,
        double ambientTempC,
        double airDensityRatio,
        double iasMs,
        double betaRad,
        double remainingFuelKg,
        bool extinguishPressed,
        byte engineExtinguishMask,
        byte fuelShutoffMask,
        byte engineFeatheredMask,
        byte engineFuelCutMask,
        byte engineWindmillingMask,
        double cowlOpen0,
        double cowlOpen1,
        double cowlOpen2,
        double cowlOpen3,
        double exhaustTempC0,
        double exhaustTempC1,
        double exhaustTempC2,
        double exhaustTempC3,
        double oilPressurePsi0,
        double oilPressurePsi1,
        double oilPressurePsi2,
        double oilPressurePsi3,
        bool enforceFiniteExtinguisher = true)
    {
        AmbientPressurePa = ambientPressurePa;
        AmbientTempC = ambientTempC;
        AirDensityRatio = airDensityRatio;
        IasMs = iasMs;
        BetaRad = betaRad;
        RemainingFuelKg = remainingFuelKg;
        ExtinguishPressed = extinguishPressed;
        EngineExtinguishMask = engineExtinguishMask;
        FuelShutoffMask = fuelShutoffMask;
        EngineFeatheredMask = engineFeatheredMask;
        EngineFuelCutMask = engineFuelCutMask;
        EngineWindmillingMask = engineWindmillingMask;
        CowlOpen0 = cowlOpen0;
        CowlOpen1 = cowlOpen1;
        CowlOpen2 = cowlOpen2;
        CowlOpen3 = cowlOpen3;
        ExhaustTempC0 = exhaustTempC0;
        ExhaustTempC1 = exhaustTempC1;
        ExhaustTempC2 = exhaustTempC2;
        ExhaustTempC3 = exhaustTempC3;
        OilPressurePsi0 = oilPressurePsi0;
        OilPressurePsi1 = oilPressurePsi1;
        OilPressurePsi2 = oilPressurePsi2;
        OilPressurePsi3 = oilPressurePsi3;
        EnforceFiniteExtinguisher = enforceFiniteExtinguisher;
    }

    public double CowlOpenAt(int e) => e switch
    {
        0 => CowlOpen0,
        1 => CowlOpen1,
        2 => CowlOpen2,
        _ => CowlOpen3,
    };

    public double ExhaustTempCAt(int e) => e switch
    {
        0 => ExhaustTempC0,
        1 => ExhaustTempC1,
        2 => ExhaustTempC2,
        _ => ExhaustTempC3,
    };

    public double OilPressurePsiAt(int e) => e switch
    {
        0 => OilPressurePsi0,
        1 => OilPressurePsi1,
        2 => OilPressurePsi2,
        _ => OilPressurePsi3,
    };

    public bool IsEngineFeathered(int e) => (EngineFeatheredMask & (1 << e)) != 0;
    public bool IsEngineFuelCut(int e) => (EngineFuelCutMask & (1 << e)) != 0 || (FuelShutoffMask & (1 << e)) != 0;
    public bool IsEngineWindmilling(int e) => (EngineWindmillingMask & (1 << e)) != 0;

    /// <summary>Creates a sea-level default flight context for standalone <see cref="AirframeDamageState.TickSystems"/> callers.</summary>
    public static FireFlightContext CreateDefault(bool extinguish, double remainingFuelKg) => new(
        ambientPressurePa: 101_325.0,
        ambientTempC: 15.0,
        airDensityRatio: 1.0,
        iasMs: 85.0,
        betaRad: 0.0,
        remainingFuelKg: remainingFuelKg,
        extinguishPressed: extinguish,
        engineExtinguishMask: 0,
        fuelShutoffMask: 0,
        engineFeatheredMask: 0,
        engineFuelCutMask: 0,
        engineWindmillingMask: 0,
        cowlOpen0: 0.5,
        cowlOpen1: 0.5,
        cowlOpen2: 0.5,
        cowlOpen3: 0.5,
        exhaustTempC0: 350.0,
        exhaustTempC1: 350.0,
        exhaustTempC2: 350.0,
        exhaustTempC3: 350.0,
        oilPressurePsi0: 0.0,
        oilPressurePsi1: 0.0,
        oilPressurePsi2: 0.0,
        oilPressurePsi3: 0.0,
        enforceFiniteExtinguisher: true);
}

/// <summary>
/// Engine-free deterministic aircraft fire, Antoine ullage flammability, lumped-capacitance thermal
/// softening, and historical countermeasure physics (ADR-0068 Pillar 4, Spec 0159).
/// Uses IEEE-754 <c>double</c> and <see cref="DeterministicMath"/> exclusively; zero heap allocations.
/// </summary>
public static class AirframeFireModel
{
    public const double SeaLevelPressurePa = 101_325.0;
    public const double SeaLevelPressureKpa = 101.325;

    // Avgas 100/130 and J2 kerosene vapor flammability bounds (volume fraction).
    public const double AvgasLfl = 0.013;
    public const double AvgasUfl = 0.076;
    public const double J2Lfl = 0.007;
    public const double J2Ufl = 0.050;
    public const double UllageMinFraction = 0.12;

    // Ammunition propellant thermal cook-off autoignition thresholds (°C).
    public const double CorditeCookOffTempC = 165.0;
    public const double NitrocelluloseCookOffTempC = 185.0;

    // Aluminum 2024-T3 permanent overaging onset (°C).
    public const double Al2024OveragingOnsetC = 200.0;

    // Chemical extinguisher burst durations (s).
    public const double Co2BurstSeconds = 3.5;
    public const double MethylBromideBurstSeconds = 3.0;

    /// <summary>Parses a lowercase snake_case <c>extinguisherType</c> JSON token (ADR-0012/ADR-0068).</summary>
    public static ExtinguisherType ParseExtinguisherType(string? value, string field)
    {
        if (string.IsNullOrWhiteSpace(value))
        {
            return ExtinguisherType.None;
        }

        return value.Trim().ToLowerInvariant() switch
        {
            "none" => ExtinguisherType.None,
            "co2" => ExtinguisherType.Co2,
            "methyl_bromide" => ExtinguisherType.MethylBromide,
            _ => throw new InvalidDataException(
                $"{field} must be 'none', 'co2', or 'methyl_bromide' (got '{value}')."),
        };
    }

    /// <summary>Parses a lowercase snake_case <c>ammoPropellantType</c> JSON token (ADR-0068).</summary>
    public static AmmoPropellantType ParseAmmoPropellantType(string? value, string field)
    {
        if (string.IsNullOrWhiteSpace(value))
        {
            return AmmoPropellantType.Nitrocellulose;
        }

        return value.Trim().ToLowerInvariant() switch
        {
            "cordite" => AmmoPropellantType.Cordite,
            "nitrocellulose" => AmmoPropellantType.Nitrocellulose,
            _ => throw new InvalidDataException(
                $"{field} must be 'cordite' or 'nitrocellulose' (got '{value}')."),
        };
    }

    /// <summary>Returns the chemical burst duration (s) per finite bottle for <paramref name="type"/>.</summary>
    public static double ExtinguisherBurstDurationSeconds(ExtinguisherType type) => type switch
    {
        ExtinguisherType.Co2 => Co2BurstSeconds,
        ExtinguisherType.MethylBromide => MethylBromideBurstSeconds,
        _ => 0.0,
    };

    /// <summary>Returns the propellant cook-off ignition threshold (°C) for <paramref name="propellant"/>.</summary>
    public static double AmmoCookOffThresholdC(AmmoPropellantType propellant) => propellant switch
    {
        AmmoPropellantType.Cordite => CorditeCookOffTempC,
        _ => NitrocelluloseCookOffTempC,
    };

    /// <summary>
    /// Computes deterministic Antoine saturation vapor pressure (kPa) for <paramref name="fuelType"/>
    /// at bulk fuel temperature <paramref name="fuelTempC"/> (°C) (Spec 0159):
    /// Avgas: <c>10^(5.18 - 920/(T + 225))</c>; J2: <c>10^(6.20 - 1650/(T + 215))</c>.
    /// </summary>
    public static double ComputeSaturationPressureKpa(FuelType fuelType, double fuelTempC)
    {
        double t = double.IsFinite(fuelTempC) ? DeterministicMath.Clamp(fuelTempC, -80.0, 120.0) : 15.0;
        return fuelType switch
        {
            FuelType.Avgas100 => DeterministicMath.Pow(10.0, 5.18 - 920.0 / (t + 225.0)),
            FuelType.J2Kerosene => DeterministicMath.Pow(10.0, 6.20 - 1650.0 / (t + 215.0)),
            _ => 0.0,
        };
    }

    /// <summary>Computes tank ullage vapor mole fraction <c>y_vap = P_sat(T_fuel) / P_amb_kPa</c>.</summary>
    public static double ComputeVaporMoleFraction(FuelType fuelType, double fuelTempC, double ambientPressureKpa)
    {
        double pAmb = DeterministicMath.Max(5.0, double.IsFinite(ambientPressureKpa) ? ambientPressureKpa : SeaLevelPressureKpa);
        return ComputeSaturationPressureKpa(fuelType, fuelTempC) / pAmb;
    }

    /// <summary>Returns true when <paramref name="yVap"/> lies inside the <c>[0.85 * LFL, 1.15 * UFL]</c> explosive band.</summary>
    public static bool IsInUllageFlammableBand(FuelType fuelType, double yVap)
    {
        if (!double.IsFinite(yVap) || yVap <= 0.0)
        {
            return false;
        }
        return fuelType switch
        {
            FuelType.Avgas100 => yVap >= 0.85 * AvgasLfl && yVap <= 1.15 * AvgasUfl,
            FuelType.J2Kerosene => yVap >= 0.85 * J2Lfl && yVap <= 1.15 * J2Ufl,
            _ => false,
        };
    }

    /// <summary>Projectile thermal ignition factor for ullage explosion checks (Spec 0159).</summary>
    public static double ProjectileUllageThermalFactor(
        AmmunitionKind kind, double caliberMm, bool incendiary, bool isTracer, bool isExplosiveHit)
    {
        if ((isExplosiveHit || kind is AmmunitionKind.HighExplosiveIncendiary or AmmunitionKind.Minengeschoss)
            && caliberMm >= 18.0 && (incendiary || kind is AmmunitionKind.HighExplosiveIncendiary or AmmunitionKind.Minengeschoss))
        {
            return 0.85;
        }
        if (incendiary || kind is AmmunitionKind.ArmorPiercingIncendiary or AmmunitionKind.Incendiary
            or AmmunitionKind.SemiArmorPiercingIncendiary or AmmunitionKind.HighExplosiveIncendiary)
        {
            return 0.55;
        }
        if (isTracer)
        {
            return 0.22;
        }
        return 0.04;
    }

    /// <summary>
    /// Computes ullage vapor-space explosion probability for a projectile penetrating a fuel tank (Spec 0159).
    /// Returns 0.0 for full liquid tanks (<c>u_z &lt;= 0.12</c>), empty tanks, or mixtures outside the
    /// Antoine flammable band. Soviet <paramref name="hasUllageInerting"/> reduces probability by 85%;
    /// small-caliber self-sealing reduces probability by 55%.
    /// </summary>
    public static double ComputeUllageExplosionProbability(
        FuelType fuelType,
        double fillFraction,
        double fuelTempC,
        double ambientPressureKpa,
        double projectileThermalFactor,
        bool hasUllageInerting,
        bool smallCaliberSelfSealing)
    {
        if (fuelType == FuelType.HypergolicRocket || fillFraction <= 0.005 || projectileThermalFactor <= 0.0)
        {
            return 0.0;
        }

        double ullage = 1.0 - DeterministicMath.Clamp(fillFraction, 0.0, 1.0);
        if (ullage <= UllageMinFraction)
        {
            return 0.0;
        }

        double yVap = ComputeVaporMoleFraction(fuelType, fuelTempC, ambientPressureKpa);
        if (!IsInUllageFlammableBand(fuelType, yVap))
        {
            return 0.0;
        }

        double t = DeterministicMath.Clamp((ullage - UllageMinFraction) / 0.33, 0.0, 1.0);
        double smoothUllage = t * t * (3.0 - 2.0 * t);

        double prob = projectileThermalFactor * smoothUllage;
        if (hasUllageInerting)
        {
            prob *= 1.0 - 0.85;
        }
        if (smallCaliberSelfSealing)
        {
            prob *= 1.0 - 0.55;
        }
        return DeterministicMath.Clamp(prob, 0.0, 0.98);
    }

    /// <summary>Altitude oxygen availability factor <c>phi_O2(h) = (P_amb / P_0)^0.70</c> (~0.50 at 7.5 km).</summary>
    public static double ComputeOxygenFactor(double ambientPressurePa)
    {
        double ratio = DeterministicMath.Clamp(ambientPressurePa / SeaLevelPressurePa, 0.05, 1.20);
        return DeterministicMath.Pow(ratio, 0.70);
    }

    /// <summary>
    /// Engine-bay airflow ventilation factor <c>phi_air</c> driven by cowl/radiator shutter opening,
    /// indicated airspeed, and propeller feathering (cuts ventilation by 40%) (Spec 0159).
    /// </summary>
    public static double ComputeEngineAirflowFactor(double cowlOpen01, double iasMs, bool feathered)
    {
        double cowl = DeterministicMath.Clamp(cowlOpen01, 0.0, 1.0);
        double speedTerm = 1.0 + 0.65 * DeterministicMath.Clamp(iasMs / 100.0, 0.0, 1.5);
        double baseAir = (0.35 + 0.65 * cowl) * speedTerm;
        return feathered ? baseAir * 0.60 : baseAir;
    }

    /// <summary>
    /// Sideslip flame-plume deflection multiplier <c>psi_slip(beta)</c> (Spec 0159).
    /// <paramref name="side"/>: <c>-1</c> = port wing/nacelle, <c>+1</c> = starboard wing/nacelle, <c>0</c> = centerline/nose.
    /// In Iron Skies body axes, <c>beta &gt; 0</c> means wind arrives from starboard pushing flames port (-Y).
    /// Slipping away reduces heat flux toward <c>0.30</c>; slipping into the fuselage raises it toward <c>1.35</c>.
    /// </summary>
    public static double ComputeSideslipPlumeFactor(double betaRad, int side)
    {
        if (!double.IsFinite(betaRad) || DeterministicMath.Abs(betaRad) < 1e-6)
        {
            return 1.0;
        }

        const double deadbandRad = 2.5 * DeterministicMath.DegToRad;
        const double fullSlipSpanRad = (10.0 - 2.5) * DeterministicMath.DegToRad;
        if (side == 0)
        {
            double absBeta = DeterministicMath.Abs(betaRad);
            if (absBeta <= deadbandRad)
            {
                return 1.0;
            }
            double tCenter = DeterministicMath.Clamp((absBeta - deadbandRad) / fullSlipSpanRad, 0.0, 1.0);
            return 1.0 - 0.55 * tCenter;
        }

        // side == -1 (port): beta > 0 pushes flame outboard (-Y, away from fuselage) -> awayRad = +beta > 0.
        // side == +1 (starboard): beta < 0 pushes flame outboard (+Y, away from fuselage) -> awayRad = -beta > 0.
        double awayRad = -side * betaRad;
        if (DeterministicMath.Abs(awayRad) <= deadbandRad)
        {
            return 1.0;
        }
        if (awayRad > 0.0)
        {
            double t = DeterministicMath.Clamp((awayRad - deadbandRad) / fullSlipSpanRad, 0.0, 1.0);
            return 1.0 - 0.70 * t;
        }

        double tIn = DeterministicMath.Clamp((-awayRad - deadbandRad) / fullSlipSpanRad, 0.0, 1.0);
        return 1.0 + 0.35 * tIn;
    }

    /// <summary>
    /// Computes material thermal yield-strength retention <c>k_T(T_eff)</c> in <c>[0.05, 1.0]</c> (Spec 0159).
    /// 2024-T3 Alclad uses permanent overaging once <paramref name="maxTempSeenC"/> reaches 200 °C;
    /// wood/plywood drops linearly from 180 °C to 0.10 at 330 °C.
    /// </summary>
    public static double ComputeThermalStrengthRetention(
        StructuralArchetype archetype, double currentTempC, double maxTempSeenC)
    {
        if (archetype == StructuralArchetype.WoodMonocoque)
        {
            // Pyrolysis char is irreversible in flight.
            double tWood = DeterministicMath.Max(currentTempC, maxTempSeenC);
            if (tWood <= 180.0)
            {
                return 1.0;
            }
            if (tWood >= 330.0)
            {
                return 0.10;
            }
            return 1.0 - ((tWood - 180.0) / 150.0) * 0.90;
        }

        // 2024-T3 Alclad / duralumin (including GeodeticFabric metal lattice): permanent overaging once >= 200 °C.
        double tEff = maxTempSeenC >= Al2024OveragingOnsetC
            ? DeterministicMath.Max(currentTempC, maxTempSeenC)
            : currentTempC;
        return ComputeAl2024StrengthRetention(tEff);
    }

    /// <summary>Piecewise-linear 2024-T3 Alclad yield retention curve <c>k_T(T)</c> (Spec 0159).</summary>
    public static double ComputeAl2024StrengthRetention(double tempC)
    {
        if (tempC <= 150.0)
        {
            return 1.00;
        }
        if (tempC <= 200.0)
        {
            return 1.00 - ((tempC - 150.0) / 50.0) * (1.00 - 0.74);
        }
        if (tempC <= 260.0)
        {
            return 0.74 - ((tempC - 200.0) / 60.0) * (0.74 - 0.42);
        }
        if (tempC <= 315.0)
        {
            return 0.42 - ((tempC - 260.0) / 55.0) * (0.42 - 0.20);
        }
        if (tempC <= 400.0)
        {
            return 0.20 - ((tempC - 315.0) / 85.0) * (0.20 - 0.05);
        }
        return 0.05;
    }

    /// <summary>Relative wing-spar thermal capacitance by structural archetype and delta-drevesina treatment.</summary>
    public static double SparThermalCapacitanceScale(StructuralArchetype archetype, bool deltaDrevesina)
    {
        double baseScale = archetype switch
        {
            StructuralArchetype.SingleSparMetal => 1.00,
            StructuralArchetype.MultiSparMetal => 1.30,
            StructuralArchetype.HeavyTrussBomber => 2.35,
            StructuralArchetype.GeodeticFabric => 1.95,
            StructuralArchetype.WoodMonocoque => 1.40,
            StructuralArchetype.LightAlloy => 0.80,
            StructuralArchetype.EarlyJet => 1.25,
            _ => 1.00,
        };
        return archetype == StructuralArchetype.WoodMonocoque && deltaDrevesina
            ? baseScale * 1.50
            : baseScale;
    }

    /// <summary>
    /// Computes chemical extinguisher effectiveness <c>eta_ext</c> (Spec 0159):
    /// <c>MethylBromide</c>: 0.90 closed &amp; fuel off, 0.30 open &gt; 100 m/s;
    /// <c>Co2</c>: 0.75 closed &amp; feathered, 0.20 open slipstream.
    /// Closing cowl flaps doubles effectiveness (2.0×) relative to fully open cowls.
    /// </summary>
    public static double ComputeExtinguisherEffectiveness(
        ExtinguisherType type, double cowlOpen01, double iasMs, bool fuelCut, bool feathered, bool isDirectThrust)
    {
        if (type == ExtinguisherType.None)
        {
            return 0.0;
        }

        double cowl = DeterministicMath.Clamp(cowlOpen01, 0.0, 1.0);
        // Cowl closure factor: 1.0 when closed (0.0), 0.50 when fully open (1.0) -> exact 2.0x boost on closure.
        double cowlFactor = 1.0 / (1.0 + cowl);
        double slipFrac = DeterministicMath.Clamp((iasMs - 40.0) / 70.0, 0.0, 1.0);

        if (type == ExtinguisherType.MethylBromide)
        {
            double speedWash = 1.0 - (1.0 / 3.0) * cowl * slipFrac;
            double eta = 0.90 * cowlFactor * speedWash;
            return fuelCut ? eta : eta * 0.55;
        }

        // CO2 oxygen-displacement agent: sensitive to both open cowl slipstream and unfeathered prop wash.
        double co2Wash = 1.0 - (7.0 / 15.0) * cowl * slipFrac;
        double featherFactor = (feathered || isDirectThrust) ? 1.0 : 0.80;
        double co2Eta = 0.75 * cowlFactor * co2Wash * featherFactor;
        return fuelCut ? co2Eta : co2Eta * 0.55;
    }

    /// <summary>
    /// Computes anti-exploit dive fanning heat-flux multiplier (Spec 0159):
    /// diving at 140 m/s IAS into an active pressurized fuel-line or open-cowl engine fire fans
    /// combustion (+40–65% heat flux), whereas external or fuel-cut fires are never fanned.
    /// </summary>
    public static double ComputeDiveFanningMultiplier(
        FireClass fireClass, double fuelFeed, double cowlOpen01, double iasMs)
    {
        if (fuelFeed <= 0.15 || iasMs <= 80.0)
        {
            return 1.0;
        }

        double excessSpeed = DeterministicMath.Clamp((iasMs - 80.0) / 60.0, 0.0, 1.35);
        if (fireClass == FireClass.PressurizedFuelLine)
        {
            return 1.0 + 0.62 * excessSpeed;
        }
        if (fireClass == FireClass.EngineOilFuel && cowlOpen01 > 0.25)
        {
            double cowl = DeterministicMath.Clamp(cowlOpen01, 0.0, 1.0);
            return 1.0 + 0.50 * cowl * excessSpeed;
        }
        return 1.0;
    }

    /// <summary>
    /// Returns true when a fire can be extinguished by high-IAS Damköhler dive blowout (115–155 m/s IAS).
    /// Active pressurized fuel-line and active open-cowl internal engine fires CANNOT be blown out.
    /// </summary>
    public static bool CanBlowOutByDive(FireClass fireClass, double fuelFeed, double cowlOpen01)
    {
        if (fuelFeed <= 0.15)
        {
            return true;
        }
        if (fireClass == FireClass.PressurizedFuelLine)
        {
            return false;
        }
        if (fireClass == FireClass.EngineOilFuel && cowlOpen01 > 0.25)
        {
            return false;
        }
        // Active fed fuel-tank fire or tailpipe fire requires fuel cut/seal before dive blowout succeeds.
        return false;
    }

    /// <summary>Computes Damköhler dive blowout threshold speed (m/s IAS) for a blowable fire.</summary>
    public static double ComputeBlowoutSpeedMs(double fuelFeed) =>
        115.0 + 35.0 * DeterministicMath.Clamp(fuelFeed / 0.15, 0.0, 1.0);
}
