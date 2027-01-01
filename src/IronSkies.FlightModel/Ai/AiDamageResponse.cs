using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Ai;

/// <summary>
/// Zero-allocation snapshot of an aircraft's multi-engine, thermal, fire, structural,
/// flutter, and control-linkage damage state for AI pilots (ADR-0068 Pillar 5, Spec 0160).
/// Pure IEEE 754 <c>double</c> and <see cref="DeterministicMath"/> only.
/// </summary>
public readonly struct AiDamageAssessment
{
    public readonly bool HasAnyDamage;
    public readonly double HealthNormalized;
    public readonly double MinEngineIntegrity;
    public readonly double WingAsymmetry;
    public readonly int TotalEngineCount;
    public readonly int RunningEngineCount;

    public readonly bool AnyThermalOrLeakStress;
    public readonly bool SevereThermalOrLeakStress;
    public readonly bool AnyEngineFire;
    public readonly bool AnyZoneFire;
    public readonly bool AnyFire;

    public readonly byte BurningEngineMask;
    public readonly byte ExtinguishableEngineMask;
    public readonly byte DischargingExtinguisherMask;
    public readonly byte DesiredFeatherMask;
    public readonly byte DesiredFuelShutoffMask;

    /// <summary>Fire deflection side: -1 port, +1 starboard, 0 nose/center, 2 none.</summary>
    public readonly int FireSlipSide;
    public readonly bool CanAttemptDiveBlowout;
    public readonly double BlowoutTargetIasMs;

    public readonly FuelSelectorMode RecommendedFuelSelector;
    public readonly byte RecommendedBoostPumpMask;

    public readonly double SafePositiveG;
    public readonly double SafeNegativeG;
    public readonly double MinFlutterSpeedMs;
    public readonly double SafeIasMs;
    public readonly double MaxSafeBankRad;
    public readonly double MinWingStrengthRatio;

    public readonly bool HasControlDamage;
    public readonly bool ElevatorSeveredWithTrim;
    public readonly bool RudderSeveredWithTrim;

    public readonly bool ShouldRtb;
    public readonly bool Unrecoverable;
    public readonly bool PilotWounded;
    public readonly bool PilotKilled;

    public AiDamageAssessment(
        bool hasAnyDamage,
        double healthNormalized,
        double minEngineIntegrity,
        double wingAsymmetry,
        int totalEngineCount,
        int runningEngineCount,
        bool anyThermalOrLeakStress,
        bool severeThermalOrLeakStress,
        bool anyEngineFire,
        bool anyZoneFire,
        byte burningEngineMask,
        byte extinguishableEngineMask,
        byte dischargingExtinguisherMask,
        byte desiredFeatherMask,
        byte desiredFuelShutoffMask,
        int fireSlipSide,
        bool canAttemptDiveBlowout,
        double blowoutTargetIasMs,
        FuelSelectorMode recommendedFuelSelector,
        byte recommendedBoostPumpMask,
        double safePositiveG,
        double safeNegativeG,
        double minFlutterSpeedMs,
        double safeIasMs,
        double maxSafeBankRad,
        double minWingStrengthRatio,
        bool hasControlDamage,
        bool elevatorSeveredWithTrim,
        bool rudderSeveredWithTrim,
        bool shouldRtb,
        bool unrecoverable,
        bool pilotWounded,
        bool pilotKilled)
    {
        HasAnyDamage = hasAnyDamage;
        HealthNormalized = healthNormalized;
        MinEngineIntegrity = minEngineIntegrity;
        WingAsymmetry = wingAsymmetry;
        TotalEngineCount = totalEngineCount;
        RunningEngineCount = runningEngineCount;
        AnyThermalOrLeakStress = anyThermalOrLeakStress;
        SevereThermalOrLeakStress = severeThermalOrLeakStress;
        AnyEngineFire = anyEngineFire;
        AnyZoneFire = anyZoneFire;
        AnyFire = anyEngineFire || anyZoneFire;
        BurningEngineMask = burningEngineMask;
        ExtinguishableEngineMask = extinguishableEngineMask;
        DischargingExtinguisherMask = dischargingExtinguisherMask;
        DesiredFeatherMask = desiredFeatherMask;
        DesiredFuelShutoffMask = desiredFuelShutoffMask;
        FireSlipSide = fireSlipSide;
        CanAttemptDiveBlowout = canAttemptDiveBlowout;
        BlowoutTargetIasMs = blowoutTargetIasMs;
        RecommendedFuelSelector = recommendedFuelSelector;
        RecommendedBoostPumpMask = recommendedBoostPumpMask;
        SafePositiveG = safePositiveG;
        SafeNegativeG = safeNegativeG;
        MinFlutterSpeedMs = minFlutterSpeedMs;
        SafeIasMs = safeIasMs;
        MaxSafeBankRad = maxSafeBankRad;
        MinWingStrengthRatio = minWingStrengthRatio;
        HasControlDamage = hasControlDamage;
        ElevatorSeveredWithTrim = elevatorSeveredWithTrim;
        RudderSeveredWithTrim = rudderSeveredWithTrim;
        ShouldRtb = shouldRtb;
        Unrecoverable = unrecoverable;
        PilotWounded = pilotWounded;
        PilotKilled = pilotKilled;
    }
}

/// <summary>
/// Per-pilot zero-allocation mutable state tracking latched fuel shutoffs, edge-triggered
/// extinguisher pulses, feather requests, RTB latch, and bailout state (Spec 0160).
/// </summary>
public struct AiDamageResponseState
{
    public bool RtbLatched;
    public bool BailoutRequested;
    public byte LatchedFuelShutoffMask;
    public byte LatchedFeatherMask;
    public byte LastSentExtinguishMask;

    public void Reset()
    {
        RtbLatched = false;
        BailoutRequested = false;
        LatchedFuelShutoffMask = 0;
        LatchedFeatherMask = 0;
        LastSentExtinguishMask = 0;
    }
}

/// <summary>
/// Shared deterministic, zero-allocation damage-response policy helper for
/// <see cref="Combat.PursuitPilot"/>, <see cref="Combat.BomberPilot"/>,
/// <see cref="TacticalIntentLayer"/>, and <see cref="LearnedPilot"/> (ADR-0068 Pillar 5, Spec 0160).
/// Acts strictly through <see cref="Controls"/> and pilot cockpit switches (Spec 0036).
/// </summary>
public static class AiDamageResponse
{
    private const double RtbHealthThreshold = 0.35;
    private const double RtbHealthReleaseThreshold = 0.65;
    private const double RtbEngineIntegrityThreshold = 0.45;
    private const double RtbWingAsymmetryThreshold = 0.35;
    private const double FireActiveThreshold = 0.05;
    private const double CockpitBreachTempC = 75.0;

    /// <summary>
    /// Evaluates full multi-engine, fluid, thermal, fire, structural, flutter, and linkage
    /// damage across all engines <c>0..EngineCount-1</c> and fuel zones <c>0..2</c> (0 B alloc).
    /// </summary>
    public static AiDamageAssessment Assess(AircraftSimulator sim)
    {
        AircraftDefinition d = sim.Definition;
        AirframeDamageState af = sim.AirframeDamage;
        int engineCount = System.Math.Clamp(sim.EngineCount, 1, AirframeDamageState.MaxEngines);
        double healthNorm = sim.Health / DeterministicMath.Max(1.0, d.StructuralHealth);

        // Ultra-fast intact check: zero overhead and bit-identical behavior when undamaged & cool.
        if (af.IsIntact && healthNorm >= 0.999)
        {
            bool anyEngineHotOrFailed = false;
            EngineDefinition[] units = d.EngineUnits;
            for (int e = 0; e < engineCount; e++)
            {
                EngineDefinition cfg = e < units.Length ? units[e] : units[0];
                double coolMax = cfg.CoolantMaxC > 0.0 ? cfg.CoolantMaxC : 135.0;
                double oilMax = cfg.OilMaxC > 0.0 ? cfg.OilMaxC : 95.0;
                if (sim.EngineFailedAt(e)
                    || sim.EngineThermalWearAt(e) > 0.05
                    || sim.EngineCoolantAt(e) > coolMax - 5.0
                    || sim.EngineOilAt(e) > oilMax - 5.0
                    || sim.EnginePropGovernorRunawayAt(e))
                {
                    anyEngineHotOrFailed = true;
                    break;
                }
            }

            if (!anyEngineHotOrFailed)
            {
                double vne = d.VneIasMs > 0.0 ? d.VneIasMs : 210.0;
                double intactLimPos = d.LimitLoadPositiveG > 0.0 ? d.LimitLoadPositiveG : 7.5;
                double intactLimNeg = d.LimitLoadNegativeG < 0.0 ? d.LimitLoadNegativeG : -3.5;
                return new AiDamageAssessment(
                    hasAnyDamage: false,
                    healthNormalized: healthNorm,
                    minEngineIntegrity: 1.0,
                    wingAsymmetry: 0.0,
                    totalEngineCount: engineCount,
                    runningEngineCount: engineCount,
                    anyThermalOrLeakStress: false,
                    severeThermalOrLeakStress: false,
                    anyEngineFire: false,
                    anyZoneFire: false,
                    burningEngineMask: 0,
                    extinguishableEngineMask: 0,
                    dischargingExtinguisherMask: 0,
                    desiredFeatherMask: 0,
                    desiredFuelShutoffMask: 0,
                    fireSlipSide: 2,
                    canAttemptDiveBlowout: false,
                    blowoutTargetIasMs: 0.0,
                    recommendedFuelSelector: FuelSelectorMode.All,
                    recommendedBoostPumpMask: Controls.BoostPumpAllOn,
                    safePositiveG: intactLimPos,
                    safeNegativeG: intactLimNeg,
                    minFlutterSpeedMs: vne,
                    safeIasMs: vne * 0.92,
                    maxSafeBankRad: 1.15,
                    minWingStrengthRatio: 1.0,
                    hasControlDamage: false,
                    elevatorSeveredWithTrim: false,
                    rudderSeveredWithTrim: false,
                    shouldRtb: false,
                    unrecoverable: false,
                    pilotWounded: false,
                    pilotKilled: false);
            }
        }

        // 1. Inspect ALL engines 0..EngineCount-1.
        double minEngineIntegrity = 1.0;
        int runningEngines = 0;
        bool anyThermalStress = false;
        bool severeThermalStress = false;
        bool anyEngineFire = false;
        bool anyEngineSevereRtb = false;
        byte burningEngineMask = 0;
        byte extinguishableMask = 0;
        byte desiredFeatherMask = 0;
        byte desiredShutoffMask = 0;
        int fireSlipSide = 2;
        bool anyFirewallBreachedBurning = false;
        bool anyBlowableEngineFire = false;
        bool anyUnblowableEngineFire = false;
        double maxBlowoutSpeed = 0.0;

        EngineDefinition[] engineUnits = d.EngineUnits;
        for (int e = 0; e < engineCount; e++)
        {
            byte bit = (byte)(1 << e);
            AirframePartId engPart = (AirframePartId)((int)AirframePartId.Engine0 + e);
            bool detached = af.IsDetached(engPart);
            double engInt = detached ? 0.0 : af.EngineIntegrityAt(e);
            if (engInt < minEngineIntegrity)
            {
                minEngineIntegrity = engInt;
            }

            EngineDefinition cfg = e < engineUnits.Length ? engineUnits[e] : engineUnits[0];
            bool isLiquid = af.EngineCoolingTypeAt(e) == CoolingType.Liquid;
            bool isRadial = af.EngineCoolingTypeAt(e) == CoolingType.AirRadial;
            bool isJet = af.EngineCoolingTypeAt(e) == CoolingType.AxialJet;
            bool isDirectThrust = cfg.IsDirectThrust;

            double coolLeak = isLiquid ? af.EngineCoolantLeakRateAt(e) : 0.0;
            double coolLvl = isLiquid ? af.EngineCoolantAt(e) : 1.0;
            bool coolBreach = isLiquid && af.EngineCoolantBreachAt(e) != CoolantBreachType.None;
            bool coolBoiling = isLiquid && sim.EngineCoolantBoilingAt(e);
            double oilLeak = af.EngineOilLeakRateAt(e);
            double oilLvl = af.EngineOilAt(e);
            double oilPsi = sim.EngineOilPressurePsiAt(e);
            double rpm = sim.EngineRpmAt(e);
            double coolC = sim.EngineCoolantAt(e);
            double oilC = sim.EngineOilAt(e);
            double wear = sim.EngineThermalWearAt(e);
            bool failed = detached || sim.EngineFailedAt(e);
            bool feathered = sim.EngineFeatheredAt(e);
            bool govRunaway = sim.EnginePropGovernorRunawayAt(e);
            int deadCyls = isRadial ? af.EngineDeadCylindersAt(e) : 0;
            int totalCyls = System.Math.Max(1, af.EngineCylinderCountAt(e));
            double baffleInt = isRadial ? af.EngineBaffleIntegrityAt(e) : 1.0;
            double bladeDmg = isJet ? af.EngineBladeDamageAt(e) : 0.0;

            double fireI = af.EngineFireIntensity(e);
            bool burning = fireI > FireActiveThreshold;
            if (burning)
            {
                anyEngineFire = true;
                burningEngineMask |= bit;
                desiredShutoffMask |= bit;
                anyEngineSevereRtb = true;

                if (af.EngineExtinguisherChargesAt(e) > 0 && af.EngineExtinguisherActiveSecondsAt(e) <= 0.0)
                {
                    extinguishableMask |= bit;
                }

                AirframePartId host = af.EngineAttachmentPart(e);
                int side = host == AirframePartId.WingInnerL ? -1 : (host == AirframePartId.WingInnerR ? 1 : 0);
                if (fireSlipSide == 2 || side == 0)
                {
                    fireSlipSide = side;
                }

                if (af.FirewallIntegrityAt(e) <= 0.10)
                {
                    anyFirewallBreachedBurning = true;
                }

                FireClass fc = af.EngineFireClassAt(e);
                // After fuel shutoff, PressurizedFuelLine/Tailpipe drop to fFuel=0 (blowable);
                // EngineOilFuel drops <= 0.15 when oil is nearly gone or feathered.
                double postCutFeed = fc is FireClass.PressurizedFuelLine or FireClass.Tailpipe
                    ? 0.0
                    : ((feathered || isDirectThrust || oilLvl <= 0.25) ? 0.08 : 0.35);
                if (AirframeFireModel.CanBlowOutByDive(fc, postCutFeed, cowlOpen01: 0.0))
                {
                    anyBlowableEngineFire = true;
                    double vb = AirframeFireModel.ComputeBlowoutSpeedMs(postCutFeed);
                    if (vb > maxBlowoutSpeed)
                    {
                        maxBlowoutSpeed = vb;
                    }
                }
                else
                {
                    anyUnblowableEngineFire = true;
                }
            }

            if (engineCount >= 2 && !isDirectThrust && !detached)
            {
                if (burning || failed || govRunaway || engInt < 0.15)
                {
                    desiredFeatherMask |= bit;
                }
                if (failed || engInt < 0.15)
                {
                    desiredShutoffMask |= bit;
                }
            }

            if (!failed && !burning && !feathered)
            {
                runningEngines++;
            }

            if (!failed && !burning)
            {
                double coolMax = cfg.CoolantMaxC > 0.0 ? cfg.CoolantMaxC : 135.0;
                double oilMax = cfg.OilMaxC > 0.0 ? cfg.OilMaxC : 95.0;
                bool lowOilPsi = !isDirectThrust && oilLvl < 0.99 && oilPsi < 28.0 && rpm > 300.0;
                bool hotCoolant = isLiquid ? coolC > coolMax - 8.0 : (isRadial && baffleInt < 0.99 && coolC > 245.0);
                bool hotOil = !isDirectThrust && oilC > oilMax - 5.0;

                bool engThermal = coolLeak > 0.0 || coolBreach || coolLvl < 0.90 || coolBoiling
                    || oilLeak > 0.0 || oilLvl < 0.88 || lowOilPsi
                    || hotCoolant || hotOil || wear > 0.12
                    || baffleInt < 0.85 || bladeDmg > 0.15;
                if (engThermal)
                {
                    anyThermalStress = true;
                }

                bool engSevereThermal = coolLeak > 0.0005 || coolBreach || coolLvl < 0.78 || coolBoiling
                    || oilLeak > 0.0005 || oilLvl < 0.78 || lowOilPsi
                    || (isLiquid && coolC > coolMax - 3.0) || (!isDirectThrust && oilC > oilMax)
                    || wear >= 0.25 || baffleInt < 0.65 || bladeDmg >= 0.30;
                if (engSevereThermal)
                {
                    severeThermalStress = true;
                }
            }

            if (engInt < RtbEngineIntegrityThreshold
                || failed
                || govRunaway
                || coolLeak > 0.0005 || coolBreach || coolLvl < 0.65
                || oilLeak > 0.0005 || oilLvl < 0.65
                || wear >= 0.40
                || deadCyls >= System.Math.Max(2, totalCyls / 4)
                || bladeDmg >= 0.35)
            {
                anyEngineSevereRtb = true;
            }
        }

        // 2. Inspect fuel zones 0..2 (fires, leaks, tank isolation).
        bool anyZoneFire = false;
        bool anySevereFuelLeak = false;
        bool anyBlowableZoneFire = false;
        byte boostPumpMask = Controls.BoostPumpAllOn;
        int damagedFuelZonesMask = 0;

        for (int z = 0; z < AirframeDamageState.MaxFuelZones; z++)
        {
            double zFire = af.ZoneFire(z);
            double zLeak = af.TankLeakAreaCm2(z);
            bool zPress = af.HasTankPressurizedFeedLeak(z);
            if (zFire > FireActiveThreshold)
            {
                anyZoneFire = true;
                damagedFuelZonesMask |= (1 << z);
                boostPumpMask &= (byte)~(1 << z);
                int side = z == 1 ? -1 : (z == 2 ? 1 : 0);
                if (fireSlipSide == 2 || side == 0)
                {
                    fireSlipSide = side;
                }

                // Once isolated or fuel-cut, external tank fire feed drops <= 0.14 (blowable).
                FireClass fc = af.ZoneFireClassAt(z);
                if (AirframeFireModel.CanBlowOutByDive(fc, fuelFeed: 0.14, cowlOpen01: 1.0))
                {
                    anyBlowableZoneFire = true;
                    double vb = AirframeFireModel.ComputeBlowoutSpeedMs(0.14);
                    if (vb > maxBlowoutSpeed)
                    {
                        maxBlowoutSpeed = vb;
                    }
                }
            }
            if (zLeak >= 2.0 || zPress)
            {
                anySevereFuelLeak = true;
                damagedFuelZonesMask |= (1 << z);
                if (zPress)
                {
                    boostPumpMask &= (byte)~(1 << z);
                }
            }
        }

        FuelSelectorMode recommendedFuelSelector = FuelSelectorMode.All;
        if (damagedFuelZonesMask != 0)
        {
            // Isolate damaged tank zone when another intact zone still holds usable fuel.
            bool z0Ok = (damagedFuelZonesMask & 1) == 0 && af.ZoneFuelKg(0) > 2.0;
            bool z1Ok = (damagedFuelZonesMask & 2) == 0 && af.ZoneFuelKg(1) > 2.0;
            bool z2Ok = (damagedFuelZonesMask & 4) == 0 && af.ZoneFuelKg(2) > 2.0;
            if (z0Ok)
            {
                recommendedFuelSelector = FuelSelectorMode.Main;
            }
            else if (z1Ok && !z2Ok)
            {
                recommendedFuelSelector = FuelSelectorMode.WingL;
            }
            else if (z2Ok && !z1Ok)
            {
                recommendedFuelSelector = FuelSelectorMode.WingR;
            }
        }

        // 3. Structural strength (n_ult,eff), wing asymmetry, and aeroelastic flutter speed V_f.
        double wingInL = af.GetIntegrity(AirframePartId.WingInnerL);
        double wingOutL = af.GetIntegrity(AirframePartId.WingOuterL);
        double wingInR = af.GetIntegrity(AirframePartId.WingInnerR);
        double wingOutR = af.GetIntegrity(AirframePartId.WingOuterR);
        double leftWing = 0.5 * (wingInL + wingOutL);
        double rightWing = 0.5 * (wingInR + wingOutR);
        double wingAsymmetry = 0.5 * (leftWing - rightWing);

        StructuralArchetype arch = af.StructuralArchetype;
        bool davis = af.DavisWingOverride;
        double kArchL = StructuralArchetypeCurves.ResidualBendingFactor(arch, wingInL, davis);
        double kArchR = StructuralArchetypeCurves.ResidualBendingFactor(arch, wingInR, davis);
        double kTL = af.SparThermalStrengthFactor(0);
        double kTR = af.SparThermalStrengthFactor(1);
        double fatL = af.WingFatigue(0);
        double fatR = af.WingFatigue(1);
        double strengthL = kArchL * kTL * (1.0 - fatL);
        double strengthR = kArchR * kTR * (1.0 - fatR);
        double minWingStrength = DeterministicMath.Min(strengthL, strengthR);

        double limPos = d.LimitLoadPositiveG > 0.0 ? d.LimitLoadPositiveG : 7.5;
        double limNeg = d.LimitLoadNegativeG < 0.0 ? d.LimitLoadNegativeG : -3.5;
        double safePosG = limPos;
        double safeNegG = limNeg;
        bool wingHeatedOrBurning = af.SparTemperatureC(0) > 135.0 || af.SparTemperatureC(1) > 135.0;
        if (minWingStrength < 0.98 || wingHeatedOrBurning || fatL > 0.04 || fatR > 0.04 || anyEngineFire || anyZoneFire)
        {
            // Keep peak maneuvers safely below yield onset (n_lim * k_arch * k_T * (1 - D_fat)).
            safePosG = DeterministicMath.Clamp(0.78 * limPos * minWingStrength, 1.35, limPos);
            if (wingHeatedOrBurning)
            {
                safePosG = DeterministicMath.Min(safePosG, 1.85);
            }
            safeNegG = DeterministicMath.Clamp(-0.45 * safePosG, limNeg, -0.5);
        }

        double maxBankCos = DeterministicMath.Clamp(1.0 / DeterministicMath.Max(1.05, 0.85 * safePosG), 0.25, 0.985);
        double maxSafeBankRad = DeterministicMath.Acos(maxBankCos);
        if (minWingStrength >= 0.98 && !wingHeatedOrBurning && !anyEngineFire && !anyZoneFire)
        {
            maxSafeBankRad = 1.15;
        }
        else
        {
            maxSafeBankRad = DeterministicMath.Clamp(maxSafeBankRad, 0.22, 0.85);
        }

        double minVf = d.VneIasMs > 0.0 ? d.VneIasMs : 210.0;
        for (int s = 0; s < 2; s++)
        {
            AirframePartId inner = s == 0 ? AirframePartId.WingInnerL : AirframePartId.WingInnerR;
            if (!af.IsDetached(inner))
            {
                double vfW = sim.ComputeWingFlutterSpeedMs(s);
                if (vfW < minVf)
                {
                    minVf = vfW;
                }
            }
            AirframePartId tail = s == 0 ? AirframePartId.TailplaneL : AirframePartId.TailplaneR;
            if (!af.IsDetached(tail))
            {
                double vfT = sim.ComputeTailplaneFlutterSpeedMs(s);
                if (vfT < minVf)
                {
                    minVf = vfT;
                }
            }
        }
        for (int idx = 0; idx < AirframeDamageState.MovableSurfaceCount; idx++)
        {
            AirframePartId part = AirframePartHierarchy.MovableSurfacePart(idx);
            if (af.IsDetached(part))
            {
                continue;
            }
            if (part is AirframePartId.FlapL or AirframePartId.FlapR
                && af.GetMassBalanceIntegrity(part) >= 0.999
                && !af.IsFreeFloating(part))
            {
                continue;
            }
            double vfC = sim.ComputeControlSurfaceFlutterSpeedMs(part);
            if (vfC < minVf)
            {
                minVf = vfC;
            }
        }
        double safeIasMs = minVf * 0.85;

        // 4. Control linkages & fly-by-tab availability.
        bool hasControlDamage = af.JammedMask != 0u
            || af.FreeFloatingMask != 0u
            || af.HasControlLinkageOrTrimDamage()
            || af.IsEquipmentFailed(EquipmentFailureFlags.ControlCables);
        bool elevSevered = af.GetControlRunState(ControlRunAxis.Elevator) == ControlLinkageState.Severed
            || (af.IsFreeFloating(AirframePartId.ElevatorL) && af.IsFreeFloating(AirframePartId.ElevatorR));
        bool elevSeveredWithTrim = elevSevered
            && d.Trim.Elevator
            && af.EffectiveTrimTabAuthority(0) > 0.10
            && !(af.IsDetached(AirframePartId.ElevatorL) && af.IsDetached(AirframePartId.ElevatorR));
        bool rudSevered = af.GetControlRunState(ControlRunAxis.Rudder) == ControlLinkageState.Severed
            || af.IsFreeFloating(AirframePartId.Rudder);
        bool rudSeveredWithTrim = rudSevered
            && d.Trim.Rudder
            && af.EffectiveTrimTabAuthority(2) > 0.10
            && !af.IsDetached(AirframePartId.Rudder);

        // 5. Pilot, cockpit breach, RTB & bailout classification.
        bool pilotWounded = af.Pilot == PilotCondition.Wounded;
        bool pilotKilled = af.Pilot == PilotCondition.Killed;
        if (pilotWounded && af.PilotStatus == PilotHealthStatus.SeverelyWounded)
        {
            safePosG = DeterministicMath.Min(safePosG, 2.2);
        }
        bool cockpitSmoke = af.IsEquipmentFailed(EquipmentFailureFlags.CockpitSmoke);
        byte dischargingMask = af.EngineExtinguisherActiveMask;

        bool wingDetached = af.IsDetached(AirframePartId.WingInnerL)
            || af.IsDetached(AirframePartId.WingInnerR)
            || (af.IsDetached(AirframePartId.WingOuterL) && af.IsDetached(AirframePartId.WingOuterR));
        bool isTailless = d.EffectiveCmaWingBody < 0.0;
        bool tailDetached = (!isTailless && af.IsDetached(AirframePartId.TailplaneL) && af.IsDetached(AirframePartId.TailplaneR))
            || (!isTailless && af.IsDetached(AirframePartId.Fin))
            || af.IsDetached(AirframePartId.FuselageRear)
            || af.IsDetached(AirframePartId.FuselageCenter);
        bool unextinguishedCockpitBreach = (anyEngineFire || anyZoneFire)
            && dischargingMask == 0
            && extinguishableMask == 0
            && (af.CockpitTemperatureC >= CockpitBreachTempC || cockpitSmoke || anyFirewallBreachedBurning);
        bool unrecoverable = !pilotKilled && (wingDetached || tailDetached || unextinguishedCockpitBreach || af.IsDestroyed);

        bool shouldRtb = unrecoverable
            || healthNorm < RtbHealthThreshold
            || anyEngineSevereRtb
            || anyZoneFire
            || anySevereFuelLeak
            || DeterministicMath.Abs(wingAsymmetry) > RtbWingAsymmetryThreshold
            || wingInL < 0.55 || wingInR < 0.55
            || fatL >= 0.30 || fatR >= 0.30
            || hasControlDamage
            || pilotWounded
            || cockpitSmoke;

        bool canAttemptDiveBlowout = (anyEngineFire || anyZoneFire)
            && dischargingMask == 0
            && extinguishableMask == 0
            && !anyUnblowableEngineFire
            && (anyBlowableEngineFire || anyBlowableZoneFire)
            && maxBlowoutSpeed > 0.0
            && maxBlowoutSpeed + 5.0 <= safeIasMs;

        bool hasAnyDamage = !af.IsIntact
            || healthNorm < 0.999
            || anyThermalStress
            || anyEngineFire
            || anyZoneFire
            || hasControlDamage
            || shouldRtb;

        return new AiDamageAssessment(
            hasAnyDamage: hasAnyDamage,
            healthNormalized: healthNorm,
            minEngineIntegrity: minEngineIntegrity,
            wingAsymmetry: wingAsymmetry,
            totalEngineCount: engineCount,
            runningEngineCount: runningEngines,
            anyThermalOrLeakStress: anyThermalStress,
            severeThermalOrLeakStress: severeThermalStress,
            anyEngineFire: anyEngineFire,
            anyZoneFire: anyZoneFire,
            burningEngineMask: burningEngineMask,
            extinguishableEngineMask: extinguishableMask,
            dischargingExtinguisherMask: dischargingMask,
            desiredFeatherMask: desiredFeatherMask,
            desiredFuelShutoffMask: desiredShutoffMask,
            fireSlipSide: fireSlipSide,
            canAttemptDiveBlowout: canAttemptDiveBlowout,
            blowoutTargetIasMs: maxBlowoutSpeed > 0.0 ? DeterministicMath.Min(maxBlowoutSpeed + 12.0, safeIasMs) : 0.0,
            recommendedFuelSelector: recommendedFuelSelector,
            recommendedBoostPumpMask: boostPumpMask,
            safePositiveG: safePosG,
            safeNegativeG: safeNegG,
            minFlutterSpeedMs: minVf,
            safeIasMs: safeIasMs,
            maxSafeBankRad: maxSafeBankRad,
            minWingStrengthRatio: minWingStrength,
            hasControlDamage: hasControlDamage,
            elevatorSeveredWithTrim: elevSeveredWithTrim,
            rudderSeveredWithTrim: rudSeveredWithTrim,
            shouldRtb: shouldRtb,
            unrecoverable: unrecoverable,
            pilotWounded: pilotWounded,
            pilotKilled: pilotKilled);
    }

    /// <summary>
    /// Updates per-pilot persistent latches (RTB hysteresis, bailout, fuel shutoff, feathering)
    /// and actuates multi-engine propeller feather switches on <paramref name="sim"/> (0 B alloc).
    /// </summary>
    public static void UpdateStateAndActuateFeather(
        AircraftSimulator sim,
        in AiDamageAssessment a,
        ref AiDamageResponseState state)
    {
        if (a.ShouldRtb)
        {
            state.RtbLatched = true;
        }
        else if (state.RtbLatched
            && a.HealthNormalized >= RtbHealthReleaseThreshold
            && a.MinEngineIntegrity >= 0.70
            && !a.AnyFire
            && !a.AnyThermalOrLeakStress
            && !a.HasControlDamage
            && !a.PilotWounded)
        {
            state.RtbLatched = false;
        }

        if (a.Unrecoverable)
        {
            state.BailoutRequested = true;
        }

        state.LatchedFuelShutoffMask |= a.DesiredFuelShutoffMask;
        state.LatchedFeatherMask |= a.DesiredFeatherMask;

        if (state.LatchedFeatherMask != 0 && a.TotalEngineCount >= 2)
        {
            for (int e = 0; e < a.TotalEngineCount; e++)
            {
                if ((state.LatchedFeatherMask & (1 << e)) != 0 && !sim.EngineFeatheredAt(e))
                {
                    sim.SetEngineFeathered(e, true);
                }
            }
        }
    }

    /// <summary>
    /// Computes gentle, guns-cold RTB / fire-emergency / bailout controls obeying damaged
    /// thermal, fire, G-limit, and flutter envelopes (0 B alloc).
    /// </summary>
    public static Controls ComputeDamagedFlightControls(
        AircraftSimulator sim,
        in AiDamageAssessment a,
        ref AiDamageResponseState state,
        Vec3 homeDirectionEnu)
    {
        AircraftState self = sim.State;
        Vec3 forward = self.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = self.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -self.Orientation.Rotate(Vec3.UnitZ);

        double heading = DeterministicMath.Atan2(forward.X, forward.Y);
        double pitch = DeterministicMath.Atan2(forward.Z, DeterministicMath.Sqrt(
            forward.X * forward.X + forward.Y * forward.Y));
        double bank = DeterministicMath.Atan2(-right.Z, up.Z);

        double agl = DeterministicMath.Max(0.0, self.Position.Z - sim.GroundHeightAt(self.Position.X, self.Position.Y));
        double desiredBank;
        double desiredPitch;
        double throttle;

        if (state.BailoutRequested)
        {
            // Hold wings level and cut power so crew can abandon ship.
            desiredBank = 0.0;
            desiredPitch = 0.0;
            throttle = 0.0;
        }
        else if (a.CanAttemptDiveBlowout && agl > 550.0)
        {
            // Fuel-cut external fire with no chemical bottle: shallow dive toward blowout IAS while staying below V_f.
            desiredBank = 0.0;
            desiredPitch = -0.22;
            throttle = 0.0;
        }
        else
        {
            Vec3 home = homeDirectionEnu.LengthSquared > 1e-6 ? homeDirectionEnu : Vec3.UnitX;
            double homeHeading = DeterministicMath.Atan2(home.X, home.Y);
            double headingError = NormalizeAngle(homeHeading - heading);
            double bankCap = DeterministicMath.Min(0.42, a.MaxSafeBankRad);
            desiredBank = DeterministicMath.Clamp(headingError * 1.1, -bankCap, bankCap);

            // Stay level in cruise so throttled-back wounded engines keep crisp cooling airflow without stalling.
            desiredPitch = agl < 450.0 ? 0.18 : (agl < 750.0 ? 0.03 : 0.0);
            throttle = a.AnyThermalOrLeakStress ? 0.42 : 0.62;
        }

        double aileron = DeterministicMath.Clamp((desiredBank - bank) * 1.8 - self.AngularVelocityBody.X * 0.40, -0.85, 0.85);
        double elevator = DeterministicMath.Clamp((desiredPitch - pitch) * 2.2 - self.AngularVelocityBody.Y * 0.55, -0.65, 0.70);
        double rudder = DeterministicMath.Clamp(-self.AngularVelocityBody.Z * 0.40, -0.50, 0.50);

        Controls raw = new Controls(
            Elevator: elevator,
            Aileron: aileron,
            Rudder: rudder,
            Throttle: throttle,
            Flaps: 0.0,
            GearDown: 0.0,
            Radiator: 0.5,
            TrimElevator: 0.0,
            TrimAileron: 0.0,
            TrimRudder: 0.0,
            Mixture: 0.9,
            Fire: false);

        return ApplySafetyAndCountermeasures(sim, raw, in a, ref state);
    }

    /// <summary>
    /// Applies thermal/leak throttle &amp; radiator mitigation, fire shutoff/cowl/extinguisher/sideslip,
    /// structural G-limit &amp; flutter IAS protection, and fly-by-tab backup strictly through
    /// <see cref="Controls"/> (0 B alloc).
    /// </summary>
    public static Controls ApplySafetyAndCountermeasures(
        AircraftSimulator sim,
        Controls controls,
        in AiDamageAssessment a,
        ref AiDamageResponseState state)
    {
        if (!a.HasAnyDamage && !state.RtbLatched && !state.BailoutRequested)
        {
            return controls;
        }

        double elevator = controls.Elevator;
        double aileron = controls.Aileron;
        double rudder = controls.Rudder;
        double throttle = controls.Throttle;
        double radiator = controls.Radiator;
        double mixture = controls.Mixture;
        double trimElevator = controls.TrimElevator;
        double trimRudder = controls.TrimRudder;
        bool fire = controls.Fire;
        FuelSelectorMode fuelSelector = a.RecommendedFuelSelector != FuelSelectorMode.All
            ? a.RecommendedFuelSelector
            : controls.FuelSelector;
        byte boostPumpMask = (byte)(controls.BoostPumpMask & a.RecommendedBoostPumpMask);
        byte shutoffMask = (byte)(controls.FuelShutoffMask | state.LatchedFuelShutoffMask);

        AircraftState self = sim.State;
        FlightTelemetry tm = sim.Telemetry;
        double easMs;
        if (tm.DynamicPressurePa > 0.0)
        {
            easMs = DeterministicMath.Sqrt(2.0 * tm.DynamicPressurePa / Isa.SeaLevelDensityKgM3);
        }
        else if (tm.SpeedMs > 0.0)
        {
            easMs = tm.SpeedMs;
        }
        else
        {
            double rhoRatio = Isa.Sample(self.AltitudeMeters).DensityRatio;
            easMs = self.VelocityEnu.Length * DeterministicMath.Sqrt(DeterministicMath.Max(0.0, rhoRatio));
        }
        double weightN = DeterministicMath.Max(1.0, self.MassKg * Isa.Gravity);
        double wingArea = DeterministicMath.Max(1.0, sim.Definition.WingAreaM2);
        double vStall = DeterministicMath.Sqrt(2.0 * weightN / (Isa.SeaLevelDensityKgM3 * wingArea * 1.35));
        double agl = DeterministicMath.Max(0.0, self.Position.Z - sim.GroundHeightAt(self.Position.X, self.Position.Y));

        // 1. Edge-triggered finite onboard chemical extinguisher actuation (never wastes bottle #2 while bottle #1 discharges).
        byte extinguishMask = 0;
        bool extinguishBtn = false;
        if (a.ExtinguishableEngineMask != 0)
        {
            for (int e = 0; e < a.TotalEngineCount; e++)
            {
                byte bit = (byte)(1 << e);
                if ((a.ExtinguishableEngineMask & bit) != 0 && (state.LastSentExtinguishMask & bit) == 0)
                {
                    extinguishMask |= bit;
                    extinguishBtn = true;
                }
            }
        }
        state.LastSentExtinguishMask = extinguishMask;

        // 2. Fire countermeasures vs thermal/leak mitigation.
        if (state.BailoutRequested)
        {
            fire = false;
            throttle = 0.0;
            mixture = 0.0;
            if (a.AnyEngineFire)
            {
                radiator = 0.0;
            }
        }
        else if (a.AnyEngineFire)
        {
            fire = false;
            // Close cowl/radiator flaps during active engine fire (2.0x extinguisher effectiveness, cuts ventilation).
            radiator = 0.0;

            if (a.TotalEngineCount == 1 || a.RunningEngineCount == 0)
            {
                // Single-engine (or all engines burning): cut fuel, throttle, and mixture immediately.
                throttle = 0.0;
                mixture = 0.0;
            }
            else
            {
                // Multi-engine with surviving engines: keep enough thrust on healthy engines (burning engine is fuel-cut & feathered).
                double cap = a.AnyThermalOrLeakStress ? 0.52 : 0.72;
                throttle = DeterministicMath.Min(throttle, cap);
                if (easMs < vStall * 1.40)
                {
                    throttle = DeterministicMath.Max(throttle, 0.68);
                }
            }

            // Sideslip away from fire plume to cut firewall/spar/cockpit heat flux 55-70% (Spec 0159).
            ApplySideslipAwayFromFire(a.FireSlipSide, ref rudder, ref aileron);
        }
        else if (a.AnyZoneFire)
        {
            fire = false;
            if (a.AnyThermalOrLeakStress)
            {
                throttle = DeterministicMath.Min(throttle, 0.45);
                radiator = 1.0;
            }
            else if (a.CanAttemptDiveBlowout && agl > 550.0)
            {
                throttle = DeterministicMath.Min(throttle, 0.35);
            }
            ApplySideslipAwayFromFire(a.FireSlipSide, ref rudder, ref aileron);
        }
        else if (a.AnyThermalOrLeakStress)
        {
            // Thermal / coolant / oil leak mitigation: throttle back (0.35-0.55) and open radiator/cowl flaps (1.0)
            // so wounded engines survive >= 2x longer than full-throttle baseline (Spec 0160).
            radiator = 1.0;
            double targetCap;
            if (a.TotalEngineCount == 1)
            {
                targetCap = a.SevereThermalOrLeakStress ? 0.40 : 0.50;
            }
            else
            {
                bool multiReduced = a.RunningEngineCount < a.TotalEngineCount;
                targetCap = a.SevereThermalOrLeakStress
                    ? (multiReduced ? 0.52 : 0.42)
                    : (multiReduced ? 0.55 : 0.50);
            }

            // Stall/terrain floor guard so low throttle never drops the aircraft into a stall.
            if (easMs < vStall * 1.32 || agl < 300.0)
            {
                double energyDeficit = DeterministicMath.Clamp((vStall * 1.32 - easMs) / DeterministicMath.Max(10.0, vStall * 0.25), 0.0, 1.0);
                double floorThrottle = DeterministicMath.Lerp(targetCap, 0.65, energyDeficit);
                if (agl < 300.0)
                {
                    floorThrottle = DeterministicMath.Max(floorThrottle, 0.62);
                }
                throttle = DeterministicMath.Min(throttle, floorThrottle);
            }
            else
            {
                throttle = DeterministicMath.Min(throttle, targetCap);
            }
        }
        else if (state.RtbLatched)
        {
            fire = false;
            throttle = DeterministicMath.Min(throttle, 0.62);
            radiator = DeterministicMath.Max(radiator, 0.75);
        }

        // 3. Aeroelastic flutter IAS envelope protection (keep easMs safely below damaged V_f).
        if (a.SafeIasMs > 0.0 && (easMs > a.SafeIasMs * 0.90 || sim.AirframeDamage.FlutterFatigue > 0.01))
        {
            double speedFrac = DeterministicMath.Clamp(
                (easMs - a.SafeIasMs * 0.90) / DeterministicMath.Max(8.0, a.SafeIasMs * 0.14),
                0.0, 1.0);
            double speedThrottleCap = DeterministicMath.Lerp(0.55, 0.0, speedFrac);
            throttle = DeterministicMath.Min(throttle, speedThrottleCap);
            if (!a.AnyEngineFire && easMs > a.SafeIasMs * 0.96)
            {
                radiator = 1.0;
            }

            // Prevent pitching further down into flutter; raise nose smoothly to bleed speed below V_f.
            if (easMs > a.SafeIasMs * 0.96)
            {
                double pullUp = DeterministicMath.Clamp(
                    0.15 + 0.50 * (easMs - a.SafeIasMs * 0.96) / DeterministicMath.Max(10.0, a.SafeIasMs * 0.15),
                    0.15, 0.55);
                if (elevator < pullUp)
                {
                    elevator = pullUp;
                }
            }
            else if (elevator < -0.05)
            {
                elevator = -0.05;
            }
        }

        // 4. Structural load (n_ult,eff) G-envelope protection so wounded fighters don't snap their own wings.
        if (a.MinWingStrengthRatio < 0.98 || sim.AirframeDamage.WingFatigue(0) > 0.04 || sim.AirframeDamage.WingFatigue(1) > 0.04 || a.AnyFire)
        {
            double loadG = tm.LoadFactorG;
            double speedRatio = easMs / DeterministicMath.Max(25.0, vStall);
            double speedFactor = DeterministicMath.Max(1.0, speedRatio * speedRatio);
            double maxElevByG = DeterministicMath.Clamp(
                0.14 + 0.55 * DeterministicMath.Max(0.2, a.SafePositiveG - 1.0) / DeterministicMath.Max(1.0, speedFactor * 0.45),
                0.08, 0.65);

            if (elevator > maxElevByG)
            {
                elevator = maxElevByG;
            }

            double gWarn = 0.72 * a.SafePositiveG;
            if (loadG > gWarn)
            {
                double overFrac = DeterministicMath.Clamp(
                    (loadG - gWarn) / DeterministicMath.Max(0.35, a.SafePositiveG - gWarn),
                    0.0, 1.5);
                double elevLimit = DeterministicMath.Lerp(maxElevByG, -0.22, DeterministicMath.Clamp(overFrac, 0.0, 1.0));
                if (loadG > a.SafePositiveG)
                {
                    elevLimit = DeterministicMath.Min(elevLimit, -0.25 - 0.25 * (loadG - a.SafePositiveG));
                }
                elevLimit -= DeterministicMath.Max(0.0, self.AngularVelocityBody.Y) * 0.35;
                if (elevator > elevLimit)
                {
                    elevator = DeterministicMath.Clamp(elevLimit, -0.80, maxElevByG);
                }
            }
            else if (loadG < 0.72 * a.SafeNegativeG)
            {
                double negLimit = 0.12;
                if (elevator < negLimit)
                {
                    elevator = negLimit;
                }
            }

            // Soften roll rate under spar damage to limit rolling-G wing bending asymmetry.
            double maxAil = a.MinWingStrengthRatio < 0.70 ? 0.45 : 0.65;
            aileron = DeterministicMath.Clamp(aileron, -maxAil, maxAil);
        }

        // 5. Fly-by-tab emergency backup when primary elevator or rudder linkage is severed (Spec 0157).
        if (a.ElevatorSeveredWithTrim)
        {
            trimElevator = DeterministicMath.Clamp(elevator * 0.95, -1.0, 1.0);
        }
        if (a.RudderSeveredWithTrim)
        {
            trimRudder = DeterministicMath.Clamp(rudder * 0.95, -1.0, 1.0);
        }

        return (controls with
        {
            Elevator = elevator,
            Aileron = aileron,
            Rudder = rudder,
            Throttle = throttle,
            Radiator = radiator,
            Mixture = mixture,
            TrimElevator = trimElevator,
            TrimRudder = trimRudder,
            Fire = fire,
            Extinguish = extinguishBtn || controls.Extinguish,
            FuelSelector = fuelSelector,
            FuelShutoffMask = shutoffMask,
            BoostPumpMask = boostPumpMask,
            EngineExtinguishMask = extinguishMask,
        }).Clamped();
    }

    private static void ApplySideslipAwayFromFire(int fireSlipSide, ref double rudder, ref double aileron)
    {
        if (fireSlipSide == 2)
        {
            return;
        }

        // Spec 0159 sign convention:
        // Port fire (-1): want beta > 0 (wind from starboard blowing flames port/-Y) -> left rudder (-), right bank counter (+).
        // Starboard fire (+1): want beta < 0 (wind from port blowing flames starboard/+Y) -> right rudder (+), left bank counter (-).
        // Nose/center fire (0): moderate sideslip right rudder (+), left bank counter (-) deflects plume off cockpit.
        double slipSign = fireSlipSide == -1 ? -1.0 : 1.0;
        rudder = DeterministicMath.Clamp(rudder + slipSign * 0.42, -0.75, 0.75);
        aileron = DeterministicMath.Clamp(aileron - slipSign * 0.16, -0.55, 0.55);
    }

    private static double NormalizeAngle(double angle)
    {
        while (angle > DeterministicMath.Pi)
        {
            angle -= DeterministicMath.TwoPi;
        }

        while (angle < -DeterministicMath.Pi)
        {
            angle += DeterministicMath.TwoPi;
        }

        return angle;
    }
}
