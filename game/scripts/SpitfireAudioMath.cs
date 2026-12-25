using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// Pure-math acoustics, rate-of-fire timing, Doppler propagation, airflow/buffet/damage
/// curves, Merlin 66 electric starter envelope, and bus-mixing laws for the showcase
/// Supermarine Spitfire LF Mk IX soundscape (Protected, ADR-0015).
/// Engine-free (no Godot dependency) and strictly allocation-free so every calculation
/// can be unit-tested directly alongside the flight model.
/// </summary>
public static class SpitfireAudioMath
{
    public const int SampleRate = EngineSynth.Rate; // 44,100 Hz

    // -----------------------------------------------------------------------
    // 1. Historical weapon cyclic rates of fire (rounds per minute)
    // - 20 mm Hispano Mk II (AP 1641B): 600-650 rpm (600 rpm in aircraft.json -> 10.0 Hz).
    // - .50 in AN/M2 Browning (USAAF TM 9-225 / E-wing): 750-850 rpm (800 rpm in aircraft.json -> 13.33 Hz).
    // - .303 in Browning Mk II (AP 1641C / C-wing): 1,150-1,200 rpm (1,150 rpm nominal -> 19.17 Hz).
    // -----------------------------------------------------------------------
    public const double Hispano20mmRpm = 600.0;
    public const double Browning50Rpm = 800.0;
    public const double Browning303Rpm = 1150.0;

    // Reference exterior propagation distances (m).
    public const double ExteriorReferenceDistanceM = 12.0;
    public const double ExteriorMaxAudibleDistanceM = 1800.0;
    public const double MinDopplerRatio = 0.45;
    public const double MaxDopplerRatio = 2.00;

    // Documented stem mixing gains (linear, matching game/default_bus_layout.tres).
    // Master soft limiter engages gently above 0.78 (-2.16 dBFS) and caps strictly < 0.96 (-0.35 dBFS).
    public const double BusEngineGain = 0.86;
    public const double BusWeaponsGain = 0.78;
    public const double BusAirframeGain = 0.72;
    public const double BusAmbienceGain = 0.55;
    public const double MasterLimiterKnee = 0.78;
    public const double MasterLimiterCeiling = 0.95;

    // Thresholds matching SpitfireCombatFxModel & SpitfireExteriorMotionModel.
    public const double GlycolDamageThreshold = 0.15;
    public const double GlycolBoilTempC = 125.0;
    public const double RoughRunningDamageThreshold = 0.20;
    public const double HighGStressThreshold = 3.2;
    public const double DiveWhistleMinSpeedMs = 140.0;
    public const double DiveWhistleFullSpeedMs = 235.0;

    // Merlin 66 electric starter sequence duration (AP 1565J-P.N.: 24V Rotax electric starter
    // + trembler booster coil + Ki-Gass priming; NOT a Coffman cartridge starter).
    public const double StartupSequenceDurationSec = 6.5;
    public const double ShutdownSequenceDurationSec = 3.6;

    public enum GunCalibre
    {
        Hispano20mm = 0,
        Browning50 = 1,
        Browning303 = 2,
        Cannon30mm = 3,
    }

    public enum FleetAcousticClass
    {
        SpitfireShowcase = 0,
        SinglePistonFighter = 1,
        TwinPistonFighter = 2,
        HeavyMultiEngine = 3,
        Turbojet = 4,
    }

    /// <summary>
    /// Data-driven per-aircraft acoustic profile calibrated from <see cref="AircraftDefinition"/>
    /// and <see cref="EngineSoundData"/>. Value type (zero heap allocations).
    /// </summary>
    public readonly record struct FleetSoundscapeProfile(
        bool IsSpitfireShowcase,
        FleetAcousticClass AirframeClass,
        int EngineCount,
        bool IsJet,
        bool HasRetractableGear,
        bool IsTricycleGear,
        bool HasForwardGuns,
        bool HasLiquidCoolant,
        double ReferenceSpeedMs,
        double DiveWhistleMinSpeedMs,
        double DiveWhistleFullSpeedMs,
        double HighGThreshold,
        double GCreakFreqScale,
        double BuffetFreqHz,
        double CockpitCutoffClosedHz,
        double CockpitCutoffOpenDeltaHz,
        double CockpitDryLeakageClosed,
        double OpenWindScale,
        double PanelRattleScale,
        double GroundRollScale,
        double MultiEngineHarmonicScale,
        double JetCompressorBlades,
        double JetTurbineBlades,
        double JetRatedRpm,
        bool IsRocket = false)
    {
        public static readonly FleetSoundscapeProfile SpitfireShowcase = new(
            IsSpitfireShowcase: true,
            AirframeClass: FleetAcousticClass.SpitfireShowcase,
            EngineCount: 1,
            IsJet: false,
            HasRetractableGear: true,
            IsTricycleGear: false,
            HasForwardGuns: true,
            HasLiquidCoolant: true,
            ReferenceSpeedMs: 165.0,
            DiveWhistleMinSpeedMs: DiveWhistleMinSpeedMsConst,
            DiveWhistleFullSpeedMs: DiveWhistleFullSpeedMsConst,
            HighGThreshold: HighGStressThreshold,
            GCreakFreqScale: 1.0,
            BuffetFreqHz: 19.5,
            CockpitCutoffClosedHz: 650.0,
            CockpitCutoffOpenDeltaHz: 2150.0,
            CockpitDryLeakageClosed: 0.14,
            OpenWindScale: 1.0,
            PanelRattleScale: 1.0,
            GroundRollScale: 1.0,
            MultiEngineHarmonicScale: 0.0,
            JetCompressorBlades: 0.0,
            JetTurbineBlades: 0.0,
            JetRatedRpm: 0.0);
    }

    private const double DiveWhistleMinSpeedMsConst = DiveWhistleMinSpeedMs;
    private const double DiveWhistleFullSpeedMsConst = DiveWhistleFullSpeedMs;

    public readonly record struct JetAcousticParams(
        double CompressorWhineGain,
        double CompressorWhineHz,
        double EffluxRoarGain,
        double EffluxCutoffHz,
        double CompressorStallSeverity);

    /// <summary>
    /// Returns <c>true</c> for all 26 flyable fleet aircraft (safe <c>false</c> fallback for unknown/placeholder IDs).
    /// </summary>
    public static bool IsShowcaseAircraftId(string? aircraftId) => aircraftId switch
    {
        "a20g" or "ar234-b2" or "b17g" or "b24j" or "b25j" or "b26b"
            or "bf109-f2" or "bf109-g6" or "bf109-k4" or "bf110-g4" or "c47"
            or "fw190-a8" or "fw190-d9" or "halifax-b3" or "he111-h16" or "hurricane-mk2b"
            or "ju52-3m" or "ju88-a4" or "lancaster-b1" or "me262-a1a"
            or "mosquito-fb6" or "p38j" or "p47b" or "p47d-25" or "p51d-25"
            or "spitfire-mk14" or "spitfire-mk2a" or "spitfire-mk9" or "tempest-v" or "typhoon-1b" or "wellington-bx" or "ho229-v3" or "me163-b1a" or "pe2" => true,
        _ => false,
    };

    public readonly record struct StereoGains(double Left, double Right);

    public readonly record struct WindProfile(
        double ClosedBoundaryGain,
        double OpenTurbulenceGain,
        double LowRumbleGain,
        double HighHissCutoffHz);

    public readonly record struct DiveWhistleParams(double Gain, double FrequencyHz);

    public readonly record struct CockpitAcousticParams(
        double LowPassCutoffHz,
        double DryLeakage,
        double ExhaustRoarTransmission,
        double PanelRattleBaseGain);

    public readonly record struct StartupEnvelope(
        double EffectiveRpm,
        double Load,
        bool Burning,
        double BoosterBuzzGain,
        double StarterMotorGain,
        double StarterMotorHz,
        double CompressionChugGain,
        double CoughFactor,
        double SolenoidClickTrigger);

    public readonly record struct ShutdownEnvelope(
        double EffectiveRpm,
        bool Burning,
        double CoastWhineGain,
        double CoastWhineHz,
        double CompressionStopGain);

    /// <summary>Returns inter-shot period in seconds for a gun firing at <paramref name="rpm"/>.</summary>
    public static double ShotIntervalSeconds(double rpm)
    {
        if (!double.IsFinite(rpm) || rpm <= 0.0)
        {
            return double.PositiveInfinity;
        }
        return 60.0 / rpm;
    }

    /// <summary>Classifies a weapon slot name/index into acoustic calibre.</summary>
    public static GunCalibre ClassifyGunCalibre(int slotIndex, string? weaponName = null)
    {
        if (!string.IsNullOrEmpty(weaponName))
        {
            if (weaponName.Contains("108", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("103", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("30 mm", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("30mm", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("37 mm", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("NS-37", StringComparison.OrdinalIgnoreCase))
            {
                return GunCalibre.Cannon30mm;
            }
            if (weaponName.Contains("20", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("151", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("Hispano", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("15 mm", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("ShVAK", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("VYa", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("23 mm", StringComparison.OrdinalIgnoreCase))
            {
                return GunCalibre.Hispano20mm;
            }
            if (weaponName.Contains("303", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains(".303", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("7.7", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("7.62", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("7.92", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("ShKAS", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("MG 17", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("MG 81", StringComparison.OrdinalIgnoreCase))
            {
                return GunCalibre.Browning303;
            }
            if (weaponName.Contains("50", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("M2", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("131", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("12.7", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("13 mm", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("Berezin", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("UBT", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("UB ", StringComparison.OrdinalIgnoreCase))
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

    /// <summary>Returns stereo pan [-1..+1] for Spitfire wing weapon stations.</summary>
    public static double GunPanForSlot(int slotIndex) => slotIndex switch
    {
        0 => -0.35, // Port 20 mm Hispano
        1 => +0.35, // Starboard 20 mm Hispano
        2 => -0.50, // Port outboard Browning
        3 => +0.50, // Starboard outboard Browning
        _ => 0.0,
    };

    /// <summary>
    /// Computes stereo pan [-0.65..+0.65] for any fleet weapon station from its lateral
    /// muzzle offset (body +Y right). Preserves <c>spitfire-mk9</c> verbatim.
    /// </summary>
    public static double ComputeWeaponSlotPan(string? aircraftId, int slotIndex, double muzzleOffsetY, double wingSpanM)
    {
        if (string.Equals(aircraftId, "spitfire-mk9", StringComparison.Ordinal))
        {
            return GunPanForSlot(slotIndex);
        }
        if (!double.IsFinite(muzzleOffsetY) || Math.Abs(muzzleOffsetY) < 0.05)
        {
            return 0.0;
        }
        if (Math.Abs(muzzleOffsetY) < 0.50)
        {
            return Math.Clamp(muzzleOffsetY / 1.4, -0.28, 0.28);
        }
        double halfSpan = double.IsFinite(wingSpanM) && wingSpanM > 4.0 ? wingSpanM * 0.5 : 5.6;
        return Math.Clamp(muzzleOffsetY / (halfSpan * 0.85), -0.65, 0.65);
    }

    /// <summary>
    /// Derives a calibrated <see cref="FleetSoundscapeProfile"/> directly from
    /// <see cref="AircraftDefinition"/> traits (propulsion, mass, geometry, undercarriage, weapons).
    /// </summary>
    public static FleetSoundscapeProfile BuildFleetProfile(AircraftDefinition aircraft) =>
        BuildFleetProfileCore(aircraft, isRadialHint: null, compBlades: 32.0, turbBlades: 61.0);

    internal static FleetSoundscapeProfile BuildFleetProfile(AircraftDefinition aircraft, EngineSoundData?[]? soundData)
    {
        bool? isRadial = null;
        double compBlades = 32.0;
        double turbBlades = 61.0;
        if (soundData is { Length: > 0 } && soundData[0] is { } sd)
        {
            isRadial = sd.Layout.StartsWith("radial", StringComparison.OrdinalIgnoreCase);
            if (sd.IsJet)
            {
                compBlades = sd.CompressorBlades > 0 ? sd.CompressorBlades : 32.0;
                turbBlades = sd.TurbineBlades > 0 ? sd.TurbineBlades : 61.0;
            }
        }
        return BuildFleetProfileCore(aircraft, isRadial, compBlades, turbBlades);
    }

    private static FleetSoundscapeProfile BuildFleetProfileCore(
        AircraftDefinition aircraft,
        bool? isRadialHint,
        double compBlades,
        double turbBlades)
    {
        if (string.Equals(aircraft.Id, "spitfire-mk9", StringComparison.Ordinal))
        {
            return FleetSoundscapeProfile.SpitfireShowcase;
        }

        EngineDefinition[] engines = aircraft.EngineUnits;
        int engineCount = Math.Max(1, engines.Length);
        bool isJet = engines.Length > 0 && engines[0].IsDirectThrust;
        bool isRocket = engines.Length > 0 && engines[0].IsRocket;

        // Retractable vs fixed undercarriage: fixed gear uses sentinel travel >= 120 s (e.g. ju52-3m = 999 s) or <= 0.
        bool hasRetractableGear = double.IsFinite(aircraft.GearTravelSeconds)
            && aircraft.GearTravelSeconds > 0.0
            && aircraft.GearTravelSeconds < 120.0;

        // Tricycle vs taildragger: compare unbraked nose/tail auxiliary gear X against braked main gear mean X.
        bool isTricycleGear = DetectTricycleGear(aircraft.GearLegs);
        bool hasForwardGuns = aircraft.Weapons.Length > 0;

        bool isRadial = isRadialHint ?? (!isJet && aircraft.CoolantMaxC > 140.0);
        bool hasLiquidCoolant = !isJet && !isRadial;

        // Physics-derived reference speed envelope from drag area and installed thrust/power.
        double refSpeedMs = EstimateReferenceSpeedMs(aircraft, engines, isJet);

        FleetAcousticClass airframeClass;
        if (isJet)
        {
            airframeClass = FleetAcousticClass.Turbojet;
        }
        else if (engineCount >= 3 || aircraft.EmptyMassKg >= 8_400.0 || (engineCount == 2 && !hasForwardGuns))
        {
            airframeClass = FleetAcousticClass.HeavyMultiEngine;
        }
        else if (engineCount == 2)
        {
            airframeClass = FleetAcousticClass.TwinPistonFighter;
        }
        else
        {
            airframeClass = FleetAcousticClass.SinglePistonFighter;
        }

        double diveMin = Math.Clamp(refSpeedMs * 0.84, 78.0, 205.0);
        double diveFull = diveMin + 95.0;

        double highG = airframeClass == FleetAcousticClass.HeavyMultiEngine ? 2.2 : 3.2;
        double gFreqScale = airframeClass switch
        {
            FleetAcousticClass.HeavyMultiEngine => 0.68,
            FleetAcousticClass.TwinPistonFighter => 0.88,
            FleetAcousticClass.Turbojet => 1.08,
            _ => 1.00,
        };
        double buffetHz = airframeClass switch
        {
            FleetAcousticClass.HeavyMultiEngine => 13.5,
            FleetAcousticClass.TwinPistonFighter => 16.5,
            FleetAcousticClass.Turbojet => 22.5,
            _ => 19.5,
        };
        double cutoffClosed = airframeClass switch
        {
            FleetAcousticClass.HeavyMultiEngine => 560.0,
            FleetAcousticClass.TwinPistonFighter => 610.0,
            FleetAcousticClass.Turbojet => 720.0,
            _ => 650.0,
        };
        double cutoffOpenDelta = airframeClass switch
        {
            FleetAcousticClass.HeavyMultiEngine => 1250.0,
            FleetAcousticClass.TwinPistonFighter => 1750.0,
            FleetAcousticClass.Turbojet => 1850.0,
            _ => 2150.0,
        };
        double dryLeakClosed = airframeClass switch
        {
            FleetAcousticClass.HeavyMultiEngine => 0.11,
            FleetAcousticClass.TwinPistonFighter => 0.13,
            FleetAcousticClass.Turbojet => 0.16,
            _ => 0.14,
        };
        double openWindScale = airframeClass == FleetAcousticClass.HeavyMultiEngine ? 0.48 : 1.0;
        double panelRattleScale = airframeClass switch
        {
            FleetAcousticClass.Turbojet => 0.42,
            FleetAcousticClass.HeavyMultiEngine => 0.65,
            FleetAcousticClass.TwinPistonFighter => 0.78,
            _ => 1.00,
        };
        double groundRollScale = airframeClass == FleetAcousticClass.HeavyMultiEngine || !hasRetractableGear
            ? 1.25
            : 1.00;
        double multiEngineHarmonic = isJet
            ? 0.0
            : engineCount switch
            {
                >= 4 => 0.105,
                3 => 0.075,
                2 => 0.055,
                _ => 0.0,
            };

        double ratedRpm = engines.Length > 0 && (engines[0].MaxRpm > 500.0 || (isRocket && engines[0].MaxRpm > 0.0))
            ? engines[0].MaxRpm
            : (isJet ? 8700.0 : 3000.0);

        return new FleetSoundscapeProfile(
            IsSpitfireShowcase: false,
            AirframeClass: airframeClass,
            EngineCount: engineCount,
            IsJet: isJet,
            HasRetractableGear: hasRetractableGear,
            IsTricycleGear: isTricycleGear,
            HasForwardGuns: hasForwardGuns,
            HasLiquidCoolant: hasLiquidCoolant,
            ReferenceSpeedMs: refSpeedMs,
            DiveWhistleMinSpeedMs: diveMin,
            DiveWhistleFullSpeedMs: diveFull,
            HighGThreshold: highG,
            GCreakFreqScale: gFreqScale,
            BuffetFreqHz: buffetHz,
            CockpitCutoffClosedHz: cutoffClosed,
            CockpitCutoffOpenDeltaHz: cutoffOpenDelta,
            CockpitDryLeakageClosed: dryLeakClosed,
            OpenWindScale: openWindScale,
            PanelRattleScale: panelRattleScale,
            GroundRollScale: groundRollScale,
            MultiEngineHarmonicScale: multiEngineHarmonic,
            JetCompressorBlades: isJet ? compBlades : 0.0,
            JetTurbineBlades: isJet ? turbBlades : 0.0,
            JetRatedRpm: isJet ? ratedRpm : 0.0,
            IsRocket: isRocket);
    }

    private static bool DetectTricycleGear(GearLeg[] legs)
    {
        if (legs.Length == 0)
        {
            return false;
        }
        double brakedSumX = 0.0;
        int brakedCount = 0;
        double unbrakedSumX = 0.0;
        int unbrakedCount = 0;
        for (int i = 0; i < legs.Length; i++)
        {
            if (legs[i].Braked)
            {
                brakedSumX += legs[i].ContactBody.X;
                brakedCount++;
            }
            else
            {
                unbrakedSumX += legs[i].ContactBody.X;
                unbrakedCount++;
            }
        }
        if (brakedCount == 0 || unbrakedCount == 0)
        {
            return false;
        }
        return (unbrakedSumX / unbrakedCount) > (brakedSumX / brakedCount) + 0.5;
    }

    private static double EstimateReferenceSpeedMs(
        AircraftDefinition aircraft,
        EngineDefinition[] engines,
        bool isJet)
    {
        double area = aircraft.WingAreaM2 > 1.0 ? aircraft.WingAreaM2 : 22.5;
        double cd0 = aircraft.Cd0 > 0.005 ? aircraft.Cd0 : 0.022;
        double dragArea = area * cd0;

        double vEst;
        if (isJet)
        {
            double totalThrustN = 0.0;
            for (int i = 0; i < engines.Length; i++)
            {
                totalThrustN += engines[i].MaxStaticThrustN > 0.0 ? engines[i].MaxStaticThrustN : 8000.0;
            }
            vEst = Math.Sqrt(2.0 * totalThrustN / Math.Max(0.1, dragArea)) * 0.92;
        }
        else
        {
            double totalPowerW = 0.0;
            for (int i = 0; i < engines.Length; i++)
            {
                EngineDefinition eng = engines[i];
                double pW = eng.EnginePower?.MaxPowerWatts
                    ?? aircraft.EnginePower?.MaxPowerWatts
                    ?? (eng.MaxStaticThrustN * 110.0);
                totalPowerW += Math.Max(150_000.0, pW);
            }
            double propWatts = totalPowerW * 0.82;
            vEst = Math.Cbrt(2.0 * propWatts / Math.Max(0.1, 0.9 * dragArea));
        }

        return double.IsFinite(vEst) ? Math.Clamp(vEst, 85.0, 265.0) : 165.0;
    }

    /// <summary>ISA speed of sound (m/s) at geometric altitude <paramref name="altitudeM"/>.</summary>
    public static double SpeedOfSoundMs(double altitudeM)
    {
        double alt = double.IsFinite(altitudeM) ? Math.Clamp(altitudeM, -500.0, 25_000.0) : 0.0;
        double tempK = Math.Max(216.65, 288.15 - 0.0065 * alt);
        return Math.Sqrt(401.9 * tempK);
    }

    /// <summary>
    /// Exact classical Doppler frequency ratio <c>f_obs / f_src</c> for a moving source and
    /// moving listener in still air: <c>(c - v_L · u) / (c - v_S · u)</c>, where
    /// <c>u = normalize(p_L - p_S)</c> points from source toward listener.
    /// Approaching source yields &gt; 1.0 (higher pitch); receding yields &lt; 1.0 (lower pitch);
    /// co-moving chase camera yields exactly 1.0.
    /// </summary>
    public static double ComputeDopplerRatio(
        Vec3 sourcePos,
        Vec3 sourceVel,
        Vec3 listenerPos,
        Vec3 listenerVel,
        double speedOfSoundMs)
    {
        double c = double.IsFinite(speedOfSoundMs) && speedOfSoundMs > 100.0 ? speedOfSoundMs : 340.3;
        Vec3 toListener = listenerPos - sourcePos;
        double distSq = toListener.LengthSquared;
        if (!double.IsFinite(distSq) || distSq < 1e-6)
        {
            return 1.0;
        }
        double invDist = 1.0 / Math.Sqrt(distSq);
        Vec3 u = toListener * invDist;

        double vSourceAlongU = sourceVel.Dot(u);
        double vListenerAlongU = listenerVel.Dot(u);
        if (!double.IsFinite(vSourceAlongU) || !double.IsFinite(vListenerAlongU))
        {
            return 1.0;
        }

        double denom = Math.Max(0.20 * c, c - vSourceAlongU);
        double numer = Math.Max(0.20 * c, c - vListenerAlongU);
        return Math.Clamp(numer / denom, MinDopplerRatio, MaxDopplerRatio);
    }

    /// <summary>
    /// Smooth inverse-distance exterior gain rolloff with a raised-cosine far fade to 0
    /// at <paramref name="maxDistanceM"/>. Equals 1.0 inside <paramref name="refDistanceM"/>.
    /// </summary>
    public static double ComputeDistanceAttenuation(
        double distanceM,
        double refDistanceM = ExteriorReferenceDistanceM,
        double maxDistanceM = ExteriorMaxAudibleDistanceM)
    {
        if (!double.IsFinite(distanceM) || distanceM < 0.0)
        {
            return 1.0;
        }
        if (distanceM >= maxDistanceM)
        {
            return 0.0;
        }
        double r = Math.Max(1.0, refDistanceM);
        double d = Math.Max(r, distanceM);
        double invLaw = r / d;
        // Smooth cosine rolloff over the final 30% of maxDistanceM so distant contacts never pop.
        double fadeStart = maxDistanceM * 0.70;
        if (distanceM > fadeStart)
        {
            double t = (distanceM - fadeStart) / (maxDistanceM - fadeStart);
            invLaw *= 0.5 * (1.0 + Math.Cos(Math.PI * t));
        }
        return Math.Clamp(invLaw, 0.0, 1.0);
    }

    /// <summary>
    /// Atmospheric high-frequency air-absorption low-pass cutoff (Hz) as a function of
    /// propagation distance (m). Near field passes full bandwidth (~18 kHz); 300 m rolls
    /// down to ~3.4 kHz; 1,200 m rolls down to ~1.0 kHz.
    /// </summary>
    public static double ComputeAirAbsorptionCutoffHz(double distanceM)
    {
        double d = double.IsFinite(distanceM) ? Math.Max(0.0, distanceM) : 0.0;
        double cutoff = 18_000.0 / (1.0 + d / 70.0);
        return Math.Clamp(cutoff, 650.0, 18_000.0);
    }

    /// <summary>
    /// Constant-power stereo pan from bearing relative to listener right vector.
    /// Returns pan in [-1, +1] and equal-power (Left, Right) gains whose squares sum to 1.
    /// </summary>
    public static StereoGains ComputeStereoPan(
        Vec3 sourcePos,
        Vec3 listenerPos,
        Vec3 listenerRight,
        out double pan)
    {
        Vec3 delta = sourcePos - listenerPos;
        double distSq = delta.LengthSquared;
        if (!double.IsFinite(distSq) || distSq < 1e-6)
        {
            pan = 0.0;
            return new StereoGains(0.70710678, 0.70710678);
        }
        Vec3 dir = delta * (1.0 / Math.Sqrt(distSq));
        double p = Math.Clamp(dir.Dot(listenerRight), -1.0, 1.0);
        if (!double.IsFinite(p))
        {
            p = 0.0;
        }
        pan = p;
        return ConstantPowerPan(p);
    }

    /// <summary>Constant-power stereo law for pan in [-1 (left), +1 (right)].</summary>
    public static StereoGains ConstantPowerPan(double pan)
    {
        double p = double.IsFinite(pan) ? Math.Clamp(pan, -1.0, 1.0) : 0.0;
        double angle = (p + 1.0) * (Math.PI * 0.25); // 0 .. pi/2
        return new StereoGains(Math.Cos(angle), Math.Sin(angle));
    }

    /// <summary>
    /// Speed- and canopy-dependent airflow gains. Opening the Spitfire sliding hood dramatically
    /// increases turbulent wind shear around the windscreen rim and widens the air-noise spectrum.
    /// </summary>
    public static WindProfile ComputeWindProfile(
        double speedMs,
        double densityKgM3,
        double canopyOpenFraction,
        bool cockpit)
    {
        double v = double.IsFinite(speedMs) ? Math.Max(0.0, speedMs) : 0.0;
        double rho = double.IsFinite(densityKgM3) && densityKgM3 > 0.05 ? densityKgM3 : 1.225;
        double open = double.IsFinite(canopyOpenFraction) ? Math.Clamp(canopyOpenFraction, 0.0, 1.0) : 0.0;

        // Indicated airspeed proxy: scales smoothly with sqrt(q / q_ref).
        double ias = v * Math.Sqrt(rho / 1.225);
        double speedNorm = Math.Clamp(ias / 165.0, 0.0, 1.45);
        double speedQuad = speedNorm * speedNorm;

        if (!cockpit)
        {
            // Exterior chase/flyby: clean slipstream rush without enclosed cabin boom.
            double extGain = 0.012 + 0.14 * speedNorm + 0.05 * speedQuad;
            return new WindProfile(
                ClosedBoundaryGain: extGain,
                OpenTurbulenceGain: 0.0,
                LowRumbleGain: 0.03 * speedNorm,
                HighHissCutoffHz: 650.0 + 1800.0 * Math.Min(1.0, speedNorm));
        }

        // Inside cockpit: closed hood has smooth boundary-layer hiss; open hood brings loud
        // turbulent windscreen buffeting and wide high-frequency air rush.
        double closedGain = (0.010 + 0.115 * speedNorm + 0.035 * speedQuad) * (1.0 - 0.35 * open);
        double openGain = open * (0.040 + 0.36 * speedNorm + 0.14 * speedQuad);
        double rumbleGain = (0.025 + 0.085 * open) * speedNorm + 0.035 * speedQuad;
        double cutoffHz = 520.0 + 880.0 * Math.Min(1.0, speedNorm) + open * (1400.0 + 1600.0 * Math.Min(1.0, speedNorm));

        return new WindProfile(closedGain, openGain, rumbleGain, Math.Clamp(cutoffHz, 350.0, 5200.0));
    }

    /// <summary>Stall/compressibility aerodynamic buffet shudder gain [0..1] from read-only sim telemetry.</summary>
    public static double ComputeStallBuffetGain(double buffetIntensity, double speedMs, bool onGround)
    {
        if (onGround || !double.IsFinite(buffetIntensity) || buffetIntensity <= 0.01)
        {
            return 0.0;
        }
        double vScale = double.IsFinite(speedMs) ? Math.Clamp((speedMs - 22.0) / 45.0, 0.0, 1.0) : 0.0;
        return Math.Clamp(buffetIntensity, 0.0, 1.0) * vScale;
    }

    /// <summary>High-g airframe structural stress/creak gain [0..1]; strictly 0 below 3.2 g or on ground.</summary>
    public static double ComputeGStressGain(double loadFactorG, double dynamicPressurePa, bool onGround)
    {
        if (onGround || !double.IsFinite(loadFactorG))
        {
            return 0.0;
        }
        double absG = Math.Abs(loadFactorG);
        if (absG <= HighGStressThreshold)
        {
            return 0.0;
        }
        double gNorm = Math.Clamp((absG - HighGStressThreshold) / 4.3, 0.0, 1.0);
        double qScale = double.IsFinite(dynamicPressurePa)
            ? Math.Clamp(dynamicPressurePa / 6_000.0, 0.25, 1.0)
            : 1.0;
        return gNorm * gNorm * qScale;
    }

    /// <summary>
    /// High-speed dive aerodynamic whistle (gun ports, radiator lip, canopy rails).
    /// Strictly silent below 140 m/s (~272 kt); rises smoothly in gain and pitch (680 -> 2,250 Hz)
    /// into high-speed dives and compressibility.
    /// </summary>
    public static DiveWhistleParams ComputeDiveWhistle(
        double speedMs,
        double mach,
        double criticalMach,
        bool onGround)
    {
        if (onGround || !double.IsFinite(speedMs) || speedMs <= DiveWhistleMinSpeedMs)
        {
            return new DiveWhistleParams(0.0, 680.0);
        }
        double sNorm = Math.Clamp(
            (speedMs - DiveWhistleMinSpeedMs) / (DiveWhistleFullSpeedMs - DiveWhistleMinSpeedMs),
            0.0, 1.0);
        double m = double.IsFinite(mach) ? mach : 0.0;
        double mCrit = double.IsFinite(criticalMach) && criticalMach > 0.3 ? criticalMach : 0.70;
        double machBoost = Math.Clamp((m - (mCrit - 0.14)) / 0.18, 0.0, 1.0);
        double gain = Math.Clamp(sNorm * sNorm * 0.75 + machBoost * 0.35, 0.0, 1.0);
        double freqHz = 680.0 + 1150.0 * sNorm + 420.0 * machBoost;
        return new DiveWhistleParams(gain, freqHz);
    }

    /// <summary>Pressurized Merlin 66 ethylene-glycol leak steam hiss gain [0..1].</summary>
    public static double ComputeGlycolHissGain(double engineDamage, double coolantC)
    {
        double dmg = double.IsFinite(engineDamage) ? Math.Clamp(engineDamage, 0.0, 1.0) : 0.0;
        double temp = double.IsFinite(coolantC) ? coolantC : 80.0;

        double fromDmg = dmg > GlycolDamageThreshold
            ? Math.Clamp((dmg - GlycolDamageThreshold) / 0.60, 0.0, 1.0)
            : 0.0;
        double fromBoil = temp > GlycolBoilTempC
            ? Math.Clamp((temp - GlycolBoilTempC) / 25.0, 0.0, 0.75)
            : 0.0;
        return Math.Max(fromDmg, fromBoil);
    }

    /// <summary>Damaged Merlin 66 rough-running / misfire severity [0..1]; strictly 0 below 0.20 damage.</summary>
    public static double ComputeRoughRunningSeverity(double engineDamage, bool burning)
    {
        if (!burning || !double.IsFinite(engineDamage) || engineDamage <= RoughRunningDamageThreshold)
        {
            return 0.0;
        }
        return Math.Clamp((engineDamage - RoughRunningDamageThreshold) / 0.75, 0.0, 1.0);
    }

    /// <summary>
    /// Canopy-aware cockpit acoustic transmission parameters.
    /// Closed canopy muffles exterior engine/roar through a 650 Hz cabin low-pass + 13% direct leakage;
    /// sliding the hood open progressively restores full exterior treble and exhaust roar.
    /// </summary>
    public static CockpitAcousticParams ComputeCockpitFilterParams(bool cockpit, double canopyOpenFraction)
    {
        if (!cockpit)
        {
            return new CockpitAcousticParams(
                LowPassCutoffHz: 18_000.0,
                DryLeakage: 1.0,
                ExhaustRoarTransmission: 1.0,
                PanelRattleBaseGain: 0.0);
        }

        double open = double.IsFinite(canopyOpenFraction) ? Math.Clamp(canopyOpenFraction, 0.0, 1.0) : 0.0;
        double cutoffHz = 650.0 + open * 2150.0;         // 650 Hz closed -> 2,800 Hz open
        double dryLeakage = 0.14 + open * 0.58;          // 14% closed -> 72% open
        double roarTx = 0.38 + open * 0.50;              // 38% closed (matches 0020) -> 88% open
        double panelRattle = 0.11 * (1.0 - 0.30 * open); // Stronger enclosed structural resonance
        return new CockpitAcousticParams(cutoffHz, dryLeakage, roarTx, panelRattle);
    }

    /// <summary>
    /// Evaluates the historically accurate Spitfire LF Mk IX Merlin 66 starting sequence
    /// (A.P. 1565J-P.N.: 24V electric starter motor + trembler booster coil + Ki-Gass priming;
    /// NOT a Coffman cartridge starter) at elapsed time <paramref name="elapsedSec"/> [0..6.5 s].
    /// </summary>
    public static StartupEnvelope EvaluateStartupPhase(double elapsedSec)
    {
        double t = double.IsFinite(elapsedSec) ? Math.Max(0.0, elapsedSec) : 0.0;

        // 0.00 - 0.35 s: Ignition switches ON, booster coil & starter pushbuttons pressed (solenoid click + trembler buzz).
        double solenoidClick = t < 0.04 ? 1.0 : 0.0;
        double boosterBuzz = t >= 0.05 && t < 2.55
            ? SmoothRamp(t, 0.05, 0.14) * (1.0 - SmoothRamp(t, 2.30, 2.55))
            : 0.0;

        // 0.28 - 2.35 s: 24V Rotax electric starter motor turns the geared Merlin crank (~55 -> 115 RPM).
        double starterGain = t >= 0.28 && t < 2.45
            ? SmoothRamp(t, 0.28, 0.45) * (1.0 - SmoothRamp(t, 2.15, 2.45))
            : 0.0;
        double crankProgress = Math.Clamp((t - 0.28) / 1.90, 0.0, 1.0);
        double starterHz = 410.0 + 210.0 * crankProgress;
        double chugGain = t >= 0.35 && t < 2.25
            ? SmoothRamp(t, 0.35, 0.55) * (1.0 - SmoothRamp(t, 1.95, 2.25))
            : 0.0;

        // 1.90 - 3.20 s: First cylinders fire unevenly (coughing/sputtering) before catching cleanly.
        double cough = t >= 1.85 && t < 3.25
            ? SmoothRamp(t, 1.85, 2.10) * (1.0 - SmoothRamp(t, 2.75, 3.25))
            : 0.0;

        // RPM progression: 0 -> ~95 RPM cranking -> coughing surge -> 1,180 RPM catch flare -> 700 RPM warm idle.
        double rpm;
        double load;
        bool burning;
        if (t < 0.28)
        {
            rpm = 0.0;
            load = 0.0;
            burning = false;
        }
        else if (t < 1.90)
        {
            rpm = 45.0 + 55.0 * SmoothRamp(t, 0.28, 1.85);
            load = 0.05;
            burning = false;
        }
        else if (t < 3.15)
        {
            double catchT = SmoothRamp(t, 1.90, 3.10);
            rpm = 100.0 + 1080.0 * catchT;
            load = 0.22 + 0.34 * SmoothRamp(t, 2.05, 2.95);
            burning = true;
        }
        else
        {
            double settleT = SmoothRamp(t, 3.15, 5.40);
            rpm = 1180.0 - 480.0 * settleT; // Settles smoothly onto 700 RPM idle
            load = 0.56 - 0.42 * settleT;   // Settles to 0.14 idle load
            burning = true;
        }

        return new StartupEnvelope(
            EffectiveRpm: rpm,
            Load: load,
            Burning: burning,
            BoosterBuzzGain: boosterBuzz,
            StarterMotorGain: starterGain,
            StarterMotorHz: starterHz,
            CompressionChugGain: chugGain,
            CoughFactor: cough,
            SolenoidClickTrigger: solenoidClick);
    }

    /// <summary>Evaluates Merlin 66 engine shut-down (idle cut-off pulled aft, prop coast-down to rest).</summary>
    public static ShutdownEnvelope EvaluateShutdownPhase(double elapsedSec, double initialRpm = 700.0)
    {
        double t = double.IsFinite(elapsedSec) ? Math.Max(0.0, elapsedSec) : 0.0;
        double startRpm = double.IsFinite(initialRpm) ? Math.Clamp(initialRpm, 200.0, 3000.0) : 700.0;
        double frac = Math.Clamp(t / ShutdownSequenceDurationSec, 0.0, 1.0);
        // Exponential-like deceleration from compression drag, reaching 0 cleanly at end.
        double remain = (1.0 - frac) * (1.0 - frac);
        double rpm = startRpm * remain;
        double coastWhine = remain > 0.02 ? Math.Sqrt(remain) * (1.0 - SmoothRamp(t, 2.8, ShutdownSequenceDurationSec)) : 0.0;
        double coastHz = 110.0 + 360.0 * remain;
        double compressionStop = t >= 0.4 && t < 3.2 ? SmoothRamp(t, 0.4, 0.9) * (1.0 - SmoothRamp(t, 2.6, 3.2)) : 0.0;

        return new ShutdownEnvelope(
            EffectiveRpm: rpm,
            Burning: false,
            CoastWhineGain: coastWhine,
            CoastWhineHz: coastHz,
            CompressionStopGain: compressionStop);
    }

    /// <summary>
    /// Smooth C1 hyperbolic soft peak limiter: strictly identity for <c>|x| &lt;= knee</c>
    /// and asymptotically bounded strictly below <paramref name="ceiling"/> (&lt; 1.0),
    /// preventing any full-scale clipping without introducing hard-clip harmonic distortion.
    /// </summary>
    public static double SoftLimit(double sample, double knee = MasterLimiterKnee, double ceiling = MasterLimiterCeiling)
    {
        if (!double.IsFinite(sample))
        {
            return 0.0;
        }
        double mag = Math.Abs(sample);
        if (mag <= knee)
        {
            return sample;
        }
        double headroom = Math.Max(0.01, ceiling - knee);
        double over = mag - knee;
        double limited = knee + headroom * over / (headroom + over);
        return Math.CopySign(limited, sample);
    }

    /// <summary>Computes one-pole low-pass smoothing coefficient for cutoff <paramref name="hz"/> at 44.1 kHz.</summary>
    public static double OnePoleAlpha(double hz)
    {
        double f = double.IsFinite(hz) ? Math.Clamp(hz, 5.0, SampleRate * 0.45) : 1000.0;
        return 1.0 - Math.Exp(-Math.Tau * f / SampleRate);
    }

    /// <summary>Profile-calibrated wind profile (delegates Spitfire showcase verbatim).</summary>
    public static WindProfile ComputeWindProfile(
        double speedMs,
        double densityKgM3,
        double canopyOpenFraction,
        bool cockpit,
        in FleetSoundscapeProfile profile)
    {
        if (profile.IsSpitfireShowcase)
        {
            return ComputeWindProfile(speedMs, densityKgM3, canopyOpenFraction, cockpit);
        }

        double v = double.IsFinite(speedMs) ? Math.Max(0.0, speedMs) : 0.0;
        double rho = double.IsFinite(densityKgM3) && densityKgM3 > 0.05 ? densityKgM3 : 1.225;
        double open = double.IsFinite(canopyOpenFraction) ? Math.Clamp(canopyOpenFraction, 0.0, 1.0) : 0.0;

        double refSpeed = profile.ReferenceSpeedMs > 40.0 ? profile.ReferenceSpeedMs : 165.0;
        double ias = v * Math.Sqrt(rho / 1.225);
        double speedNorm = Math.Clamp(ias / refSpeed, 0.0, 1.45);
        double speedQuad = speedNorm * speedNorm;

        if (!cockpit)
        {
            double extGain = 0.012 + 0.14 * speedNorm + 0.05 * speedQuad;
            return new WindProfile(
                ClosedBoundaryGain: extGain,
                OpenTurbulenceGain: 0.0,
                LowRumbleGain: 0.03 * speedNorm,
                HighHissCutoffHz: 650.0 + 1800.0 * Math.Min(1.0, speedNorm));
        }

        double effOpen = open * profile.OpenWindScale;
        double closedGain = (0.010 + 0.115 * speedNorm + 0.035 * speedQuad) * (1.0 - 0.35 * effOpen);
        double openGain = effOpen * (0.040 + 0.36 * speedNorm + 0.14 * speedQuad);
        double rumbleGain = (0.025 + 0.085 * effOpen) * speedNorm + 0.035 * speedQuad;
        double cutoffHz = 520.0 + 880.0 * Math.Min(1.0, speedNorm)
            + effOpen * (1400.0 + 1600.0 * Math.Min(1.0, speedNorm));

        return new WindProfile(closedGain, openGain, rumbleGain, Math.Clamp(cutoffHz, 350.0, 5200.0));
    }

    /// <summary>Profile-calibrated high-g stress gain (delegates Spitfire showcase verbatim).</summary>
    public static double ComputeGStressGain(
        double loadFactorG,
        double dynamicPressurePa,
        bool onGround,
        in FleetSoundscapeProfile profile)
    {
        if (profile.IsSpitfireShowcase)
        {
            return ComputeGStressGain(loadFactorG, dynamicPressurePa, onGround);
        }
        if (onGround || !double.IsFinite(loadFactorG))
        {
            return 0.0;
        }
        double threshold = profile.HighGThreshold > 1.2 ? profile.HighGThreshold : HighGStressThreshold;
        double absG = Math.Abs(loadFactorG);
        if (absG <= threshold)
        {
            return 0.0;
        }
        double span = profile.AirframeClass == FleetAcousticClass.HeavyMultiEngine ? 2.5 : 4.3;
        double gNorm = Math.Clamp((absG - threshold) / span, 0.0, 1.0);
        double qScale = double.IsFinite(dynamicPressurePa)
            ? Math.Clamp(dynamicPressurePa / 6_000.0, 0.25, 1.0)
            : 1.0;
        return gNorm * gNorm * qScale;
    }

    /// <summary>Profile-calibrated high-speed dive whistle (delegates Spitfire showcase verbatim).</summary>
    public static DiveWhistleParams ComputeDiveWhistle(
        double speedMs,
        double mach,
        double criticalMach,
        bool onGround,
        in FleetSoundscapeProfile profile)
    {
        if (profile.IsSpitfireShowcase)
        {
            return ComputeDiveWhistle(speedMs, mach, criticalMach, onGround);
        }
        double minSpd = profile.DiveWhistleMinSpeedMs > 40.0 ? profile.DiveWhistleMinSpeedMs : DiveWhistleMinSpeedMs;
        double fullSpd = profile.DiveWhistleFullSpeedMs > minSpd + 10.0 ? profile.DiveWhistleFullSpeedMs : minSpd + 95.0;
        if (onGround || !double.IsFinite(speedMs) || speedMs <= minSpd)
        {
            return new DiveWhistleParams(0.0, 680.0);
        }
        double sNorm = Math.Clamp((speedMs - minSpd) / (fullSpd - minSpd), 0.0, 1.0);
        double m = double.IsFinite(mach) ? mach : 0.0;
        double mCrit = double.IsFinite(criticalMach) && criticalMach > 0.3 ? criticalMach : 0.70;
        double machBoost = Math.Clamp((m - (mCrit - 0.14)) / 0.18, 0.0, 1.0);
        double gain = Math.Clamp(sNorm * sNorm * 0.75 + machBoost * 0.35, 0.0, 1.0);
        double baseFreq = profile.AirframeClass == FleetAcousticClass.HeavyMultiEngine ? 540.0 : 680.0;
        double freqHz = baseFreq + 1150.0 * sNorm + 420.0 * machBoost;
        return new DiveWhistleParams(gain, freqHz);
    }

    /// <summary>Profile-calibrated cockpit acoustic filter parameters (delegates Spitfire showcase verbatim).</summary>
    public static CockpitAcousticParams ComputeCockpitFilterParams(
        bool cockpit,
        double canopyOpenFraction,
        in FleetSoundscapeProfile profile)
    {
        if (profile.IsSpitfireShowcase)
        {
            return ComputeCockpitFilterParams(cockpit, canopyOpenFraction);
        }
        if (!cockpit)
        {
            return new CockpitAcousticParams(
                LowPassCutoffHz: 18_000.0,
                DryLeakage: 1.0,
                ExhaustRoarTransmission: 1.0,
                PanelRattleBaseGain: 0.0);
        }

        double open = double.IsFinite(canopyOpenFraction) ? Math.Clamp(canopyOpenFraction, 0.0, 1.0) : 0.0;
        double cutoffHz = profile.CockpitCutoffClosedHz + open * profile.CockpitCutoffOpenDeltaHz;
        double dryLeakage = Math.Clamp(profile.CockpitDryLeakageClosed + open * (0.58 * profile.OpenWindScale), 0.05, 0.90);
        double roarTx = Math.Clamp(0.38 + open * (0.50 * profile.OpenWindScale), 0.25, 0.95);
        double panelRattle = 0.11 * profile.PanelRattleScale * (1.0 - 0.30 * open);
        return new CockpitAcousticParams(cutoffHz, dryLeakage, roarTx, panelRattle);
    }

    /// <summary>Oleo/tyre ground-roll rumble gain [0..1] during runway/turf taxi &amp; takeoff roll.</summary>
    public static double ComputeGroundRollGain(double speedMs, bool onGround, in FleetSoundscapeProfile profile)
    {
        if (!onGround || !double.IsFinite(speedMs) || speedMs <= 0.5)
        {
            return 0.0;
        }
        double norm = Math.Clamp((speedMs - 0.5) / 38.0, 0.0, 1.0);
        return Math.Clamp(norm * (0.35 + 0.65 * norm) * 0.24 * profile.GroundRollScale, 0.0, 0.45);
    }

    /// <summary>Wheel brake metallic squeal/chatter gain [0..1] when braking on the ground.</summary>
    public static double ComputeBrakeSquealGain(double speedMs, double brakeFraction, bool onGround)
    {
        if (!onGround || !double.IsFinite(speedMs) || !double.IsFinite(brakeFraction))
        {
            return 0.0;
        }
        double brake = Math.Clamp(brakeFraction, 0.0, 1.0);
        if (brake <= 0.05 || speedMs <= 1.2)
        {
            return 0.0;
        }
        double speedEnv = SmoothRamp(speedMs, 1.2, 6.0) * (1.0 - 0.45 * SmoothRamp(speedMs, 28.0, 55.0));
        return Math.Clamp((brake - 0.05) / 0.95 * speedEnv * 0.16, 0.0, 0.22);
    }

    /// <summary>Axial turbojet / rocket showcase acoustic parameters.</summary>
    public static JetAcousticParams ComputeJetAcousticParams(
        double rpm, double load, bool burning, double engineDamage, double dopplerRatio, in FleetSoundscapeProfile profile)
    {
        if (!profile.IsJet)
            return default;
        double rated = profile.IsRocket
            ? (profile.JetRatedRpm > 0.0 ? profile.JetRatedRpm : 100.0)
            : (profile.JetRatedRpm > 500.0 ? profile.JetRatedRpm : 8700.0);
        double rpmNorm = double.IsFinite(rpm) ? Math.Clamp(rpm / rated, 0.0, 1.15) : 0.0;
        double l = double.IsFinite(load) ? Math.Clamp(load, 0.0, 1.0) : 0.0;
        double dop = double.IsFinite(dopplerRatio) ? Math.Clamp(dopplerRatio, MinDopplerRatio, MaxDopplerRatio) : 1.0;

        if (profile.IsRocket)
        {
            double roarGain = burning && rpmNorm > 0.04
                ? Math.Clamp(0.08 + 0.48 * Math.Pow(rpmNorm, 1.2) * (0.35 + 0.65 * l), 0.0, 0.56)
                : 0.0;
            double roarCutHz = Math.Clamp((320.0 + 780.0 * rpmNorm + 220.0 * l) * dop, 180.0, 1900.0);
            return new JetAcousticParams(0.0, 0.0, roarGain, roarCutHz, 0.0);
        }

        // Jumo 004 axial compressor 1st-stage acoustic whine (scaled into crisp audible 1.1 - 4.7 kHz).
        double blades = profile.JetCompressorBlades > 1.0 ? profile.JetCompressorBlades : 32.0;
        double baseWhineHz = (rpmNorm * rated / 60.0) * blades;
        // Sub-harmonic inlet guide-vane tone (~0.5x blade-pass) sits right in the iconic 1.2-2.4 kHz jet whine band.
        double whineHz = Math.Clamp(baseWhineHz * 0.50 * dop, 320.0, 6200.0);
        double whineGain = rpmNorm > 0.06
            ? Math.Clamp((0.060 + 0.130 * rpmNorm + 0.055 * l) * (burning ? 1.0 : 0.55) * SmoothRamp(rpmNorm, 0.06, 0.25), 0.0, 0.26)
            : 0.0;

        // Broadband jet efflux roar: steep exhaust-velocity power law; drops cleanly on flameout.
        double effluxGain = burning && rpmNorm > 0.10
            ? Math.Clamp(0.045 + 0.48 * Math.Pow(rpmNorm, 2.4) * (0.30 + 0.70 * l), 0.0, 0.52)
            : (rpmNorm > 0.15 ? 0.018 * rpmNorm : 0.0);
        double effluxCutHz = Math.Clamp((240.0 + 540.0 * rpmNorm + 220.0 * l) * dop, 140.0, 1800.0);

        double dmg = double.IsFinite(engineDamage) ? Math.Clamp(engineDamage, 0.0, 1.0) : 0.0;
        double stallSeverity = burning && dmg > RoughRunningDamageThreshold
            ? Math.Clamp((dmg - RoughRunningDamageThreshold) / 0.75, 0.0, 1.0)
            : 0.0;

        return new JetAcousticParams(whineGain, whineHz, effluxGain, effluxCutHz, stallSeverity);
    }

    /// <summary>Evaluates Jumo 004B Riedel starter + turbine spool-up sequence [0..6.5 s].</summary>
    public static StartupEnvelope EvaluateJetStartupPhase(double elapsedSec, double ratedRpm = 8700.0)
    {
        double t = double.IsFinite(elapsedSec) ? Math.Max(0.0, elapsedSec) : 0.0;
        double maxRpm = double.IsFinite(ratedRpm) && ratedRpm > 1000.0 ? ratedRpm : 8700.0;
        double idleRpm = maxRpm * 0.345; // ~3000 RPM Jumo 004 idle

        double solenoidClick = t < 0.04 ? 1.0 : 0.0;
        double riedelGain = t >= 0.15 && t < 3.00
            ? SmoothRamp(t, 0.15, 0.45) * (1.0 - SmoothRamp(t, 2.45, 3.00))
            : 0.0;
        double riedelHz = 520.0 + 340.0 * Math.Clamp((t - 0.15) / 2.4, 0.0, 1.0);

        double rpm;
        double load;
        bool burning;
        if (t < 0.30)
        {
            rpm = 0.0;
            load = 0.0;
            burning = false;
        }
        else if (t < 2.10)
        {
            rpm = idleRpm * 0.35 * SmoothRamp(t, 0.30, 2.05);
            load = 0.04;
            burning = false;
        }
        else
        {
            double spoolT = SmoothRamp(t, 2.10, 5.60);
            rpm = idleRpm * (0.35 + 0.65 * spoolT);
            load = 0.18 - 0.06 * SmoothRamp(t, 3.40, 5.60);
            burning = true;
        }

        return new StartupEnvelope(
            EffectiveRpm: rpm,
            Load: load,
            Burning: burning,
            BoosterBuzzGain: 0.0,
            StarterMotorGain: riedelGain,
            StarterMotorHz: riedelHz,
            CompressionChugGain: 0.0,
            CoughFactor: 0.0,
            SolenoidClickTrigger: solenoidClick);
    }

    /// <summary>Evaluates Jumo 004B turbine spool-down sequence [0..3.6 s] (no piston compression stops).</summary>
    public static ShutdownEnvelope EvaluateJetShutdownPhase(double elapsedSec, double initialRpm = 3000.0, double ratedRpm = 8700.0)
    {
        double t = double.IsFinite(elapsedSec) ? Math.Max(0.0, elapsedSec) : 0.0;
        double maxRpm = double.IsFinite(ratedRpm) && ratedRpm > 1000.0 ? ratedRpm : 8700.0;
        double startRpm = double.IsFinite(initialRpm) ? Math.Clamp(initialRpm, 400.0, maxRpm) : maxRpm * 0.345;
        double frac = Math.Clamp(t / ShutdownSequenceDurationSec, 0.0, 1.0);
        double remain = (1.0 - frac) * (1.0 - frac);
        double rpm = startRpm * remain;
        double coastWhine = remain > 0.01 ? Math.Sqrt(remain) * 0.85 : 0.0;
        double coastHz = 260.0 + 1350.0 * remain;

        return new ShutdownEnvelope(
            EffectiveRpm: rpm,
            Burning: false,
            CoastWhineGain: coastWhine,
            CoastWhineHz: coastHz,
            CompressionStopGain: 0.0);
    }

    private static double SmoothRamp(double x, double a, double b)
    {
        if (b <= a) return x >= a ? 1.0 : 0.0;
        double t = Math.Clamp((x - a) / (b - a), 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }
}
