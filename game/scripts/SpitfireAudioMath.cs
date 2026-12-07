using System;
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
    }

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
            if (weaponName.Contains("20", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("Hispano", StringComparison.OrdinalIgnoreCase))
            {
                return GunCalibre.Hispano20mm;
            }
            if (weaponName.Contains("303", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains(".303", StringComparison.OrdinalIgnoreCase))
            {
                return GunCalibre.Browning303;
            }
            if (weaponName.Contains("50", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("M2", StringComparison.OrdinalIgnoreCase))
            {
                return GunCalibre.Browning50;
            }
        }
        return slotIndex <= 1 ? GunCalibre.Hispano20mm : GunCalibre.Browning50;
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

    private static double SmoothRamp(double x, double a, double b)
    {
        if (b <= a) return x >= a ? 1.0 : 0.0;
        double t = Math.Clamp((x - a) / (b - a), 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }
}
