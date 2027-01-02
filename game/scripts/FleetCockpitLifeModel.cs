using System;

namespace IronSkies.Game;

/// <summary>
/// Fleet-wide calibrated pilot-eye and instrument-panel life model across all 26 aircraft
/// (engine-RPM harmonic vibration + G-induced head inertia). Engine-free (no Godot dependency)
/// and strictly allocation-free. Preserves <c>spitfire-mk9</c> bit-identically via
/// <see cref="SpitfireCockpitMotionModel.StepPilotLife"/>.
/// </summary>
public static class FleetCockpitLifeModel
{
    public enum CockpitLifeClass
    {
        SpitfireShowcase = 0,
        SinglePistonFighter = 1,
        TwinPistonFighter = 2,
        HeavyMultiEngine = 3,
        Turbojet = 4,
    }

    public readonly record struct CockpitLifeProfile(
        CockpitLifeClass AirframeClass,
        double PropReductionRatio,
        int BladeCount,
        double IdleRumbleRpm,
        double IdleRumbleWeight,
        double FreqScale,
        double PanelVibScale,
        double EyeVibScale,
        double AngleVibScale,
        double GFilterTauSec,
        double GOffsetScale);

    private static readonly CockpitLifeProfile SpitfireShowcaseProfile = new(
        AirframeClass: CockpitLifeClass.SpitfireShowcase,
        PropReductionRatio: 0.477,
        BladeCount: 4,
        IdleRumbleRpm: 800.0,
        IdleRumbleWeight: 0.55,
        FreqScale: 1.00,
        PanelVibScale: 1.00,
        EyeVibScale: 1.00,
        AngleVibScale: 1.00,
        GFilterTauSec: 0.14,
        GOffsetScale: 1.00);

    private static readonly CockpitLifeProfile SingleInline3BladeProfile = new(
        AirframeClass: CockpitLifeClass.SinglePistonFighter,
        PropReductionRatio: 0.590, // DB 605 / Jumo 213 typical reduction
        BladeCount: 3,
        IdleRumbleRpm: 780.0,
        IdleRumbleWeight: 0.52,
        FreqScale: 1.00,
        PanelVibScale: 0.96,
        EyeVibScale: 0.96,
        AngleVibScale: 0.95,
        GFilterTauSec: 0.14,
        GOffsetScale: 1.00);

    private static readonly CockpitLifeProfile SingleInline4BladeProfile = new(
        AirframeClass: CockpitLifeClass.SinglePistonFighter,
        PropReductionRatio: 0.479, // Packard Merlin / Sabre typical reduction
        BladeCount: 4,
        IdleRumbleRpm: 800.0,
        IdleRumbleWeight: 0.55,
        FreqScale: 1.00,
        PanelVibScale: 1.00,
        EyeVibScale: 1.00,
        AngleVibScale: 1.00,
        GFilterTauSec: 0.14,
        GOffsetScale: 1.00);

    private static readonly CockpitLifeProfile SingleInline5BladeProfile = new(
        AirframeClass: CockpitLifeClass.SinglePistonFighter,
        PropReductionRatio: 0.510, // Griffon 65 5-blade Rotol
        BladeCount: 5,
        IdleRumbleRpm: 800.0,
        IdleRumbleWeight: 0.56,
        FreqScale: 1.02,
        PanelVibScale: 1.00,
        EyeVibScale: 1.00,
        AngleVibScale: 1.00,
        GFilterTauSec: 0.14,
        GOffsetScale: 1.00);

    private static readonly CockpitLifeProfile SingleRadialFighterProfile = new(
        AirframeClass: CockpitLifeClass.SinglePistonFighter,
        PropReductionRatio: 0.500, // BMW 801 / R-2800 radial throb
        BladeCount: 4,
        IdleRumbleRpm: 720.0,
        IdleRumbleWeight: 0.62,
        FreqScale: 0.92,
        PanelVibScale: 0.95,
        EyeVibScale: 0.95,
        AngleVibScale: 0.94,
        GFilterTauSec: 0.14,
        GOffsetScale: 1.00);

    private static readonly CockpitLifeProfile TwinPistonFighterProfile = new(
        AirframeClass: CockpitLifeClass.TwinPistonFighter,
        PropReductionRatio: 0.500, // Wing-mounted Allison / Merlin / DB 605 twins
        BladeCount: 3,
        IdleRumbleRpm: 760.0,
        IdleRumbleWeight: 0.45,
        FreqScale: 0.94,
        PanelVibScale: 0.80,
        EyeVibScale: 0.80,
        AngleVibScale: 0.78,
        GFilterTauSec: 0.15,
        GOffsetScale: 0.96);

    private static readonly CockpitLifeProfile HeavyMultiEngineProfile = new(
        AirframeClass: CockpitLifeClass.HeavyMultiEngine,
        PropReductionRatio: 0.560, // Heavy wing-mounted multi-engine bombers & transports
        BladeCount: 3,
        IdleRumbleRpm: 650.0,
        IdleRumbleWeight: 0.30,
        FreqScale: 0.72,
        PanelVibScale: 0.58,
        EyeVibScale: 0.55,
        AngleVibScale: 0.50,
        GFilterTauSec: 0.18,
        GOffsetScale: 0.80);

    private static readonly CockpitLifeProfile TurbojetProfile = new(
        AirframeClass: CockpitLifeClass.Turbojet,
        PropReductionRatio: 0.0,
        BladeCount: 0,
        IdleRumbleRpm: 0.0,
        IdleRumbleWeight: 0.0,
        FreqScale: 1.00,
        PanelVibScale: 0.28,
        EyeVibScale: 0.24,
        AngleVibScale: 0.20,
        GFilterTauSec: 0.14,
        GOffsetScale: 1.00);

    /// <summary>
    /// Resolves the calibrated cockpit-life vibration and G-inertia profile for any of the 26 aircraft.
    /// </summary>
    public static CockpitLifeProfile ResolveProfile(string aircraftId) => aircraftId switch
    {
        "spitfire-mk9" => SpitfireShowcaseProfile,
        "spitfire-mk14" => SingleInline5BladeProfile,
        "p51d-25" or "typhoon-1b" or "tempest-v" => SingleInline4BladeProfile,
        "hurricane-mk2b" or "il2m3" or "p39q" or "yak1" or "yak9" or "yak3" or "spitfire-mk2a" or "bf109-f2" or "bf109-g6" or "bf109-k4" or "fw190-d9" or "ju87d" or "albatros-dva" or "mc202" => SingleInline3BladeProfile,
        "fw190-a8" or "p47b" or "p47d-25" or "la5fn" or "la7" or "i16" or "a6m2" or "a6m5" or "d3a1" or "cr42" or "ki43" or "po2" or "fokker-dr1" or "nieuport-17" or "sopwith-triplane" or "sopwith-camel" => SingleRadialFighterProfile,
        "p38j" or "mosquito-fb6" or "bf110-g4" or "hs129" => TwinPistonFighterProfile,
        "b17g" or "b24j" or "lancaster-b1" or "halifax-b3" or "wellington-bx"
            or "he111-h16" or "he177" or "ju88-a4" or "ju52-3m" or "sm79" or "c47"
            or "b25j" or "b26b" or "a20g" or "pe2" or "il4" or "tu2" or "g4m1" => HeavyMultiEngineProfile,
        "me262-a1a" or "ar234-b2" or "ho229-v3" or "me163-b1a" => TurbojetProfile,
        _ => SingleInline4BladeProfile,
    };

    /// <summary>
    /// Advances calibrated engine-RPM cockpit vibration (eye point + panel) and G-induced head
    /// inertia for any aircraft. Allocation-free; delegates <c>spitfire-mk9</c> verbatim to
    /// <see cref="SpitfireCockpitMotionModel.StepPilotLife"/>.
    /// </summary>
    public static SpitfireCockpitMotionModel.PilotLifeOffsets StepPilotLife(
        ref SpitfireCockpitMotionModel.PilotLifeState state,
        string aircraftId,
        double deltaSec,
        double averageEngineRpm,
        double maxEngineRpm,
        double loadFactorG,
        double sideslipRad,
        bool enabled,
        int runningEngineCount = 1,
        int totalEngineCount = 1)
    {
        if (string.Equals(aircraftId, "spitfire-mk9", StringComparison.Ordinal))
        {
            return SpitfireCockpitMotionModel.StepPilotLife(
                ref state, deltaSec, averageEngineRpm, loadFactorG, sideslipRad, enabled);
        }

        if (!enabled)
        {
            state.Reset();
            return SpitfireCockpitMotionModel.PilotLifeOffsets.Zero;
        }

        if (!state.Initialized)
        {
            state.Reset();
        }

        CockpitLifeProfile profile = ResolveProfile(aircraftId);
        double dt = double.IsFinite(deltaSec) && deltaSec > 0.0 ? Math.Min(deltaSec, 0.1) : 0.0;

        float eyeVibX = 0.0f;
        float eyeVibY = 0.0f;
        float eyeVibZ = 0.0f;
        float eyeVibPitch = 0.0f;
        float eyeVibRoll = 0.0f;
        float panelVibX = 0.0f;
        float panelVibY = 0.0f;
        float panelVibZ = 0.0f;

        if (double.IsFinite(averageEngineRpm)
            && averageEngineRpm > SpitfireCockpitMotionModel.EngineOffRpmThreshold
            && runningEngineCount > 0)
        {
            const double twoPi = Math.PI * 2.0;
            double safeMaxRpm = double.IsFinite(maxEngineRpm) && maxEngineRpm > 500.0
                ? maxEngineRpm
                : (profile.AirframeClass == CockpitLifeClass.Turbojet ? 8700.0 : 3000.0);

            int safeTotal = Math.Max(1, totalEngineCount);
            int safeRunning = Math.Clamp(runningEngineCount, 1, safeTotal);
            double engineFraction = safeTotal > 1
                ? 0.55 + 0.45 * ((double)safeRunning / safeTotal)
                : 1.0;

            if (profile.AirframeClass == CockpitLifeClass.Turbojet)
            {
                // Smooth high-frequency, low-amplitude turbine hum (no prop/piston thump).
                double rpm = Math.Clamp(averageEngineRpm, SpitfireCockpitMotionModel.EngineOffRpmThreshold, safeMaxRpm * 1.15);
                double rpmNorm = Math.Clamp((rpm - SpitfireCockpitMotionModel.EngineOffRpmThreshold) / Math.Max(1000.0, safeMaxRpm - 50.0), 0.0, 1.0);
                double ramp = Math.Clamp((rpm - SpitfireCockpitMotionModel.EngineOffRpmThreshold) / 900.0, 0.0, 1.0);
                double amp = ramp * engineFraction * 0.45 * (0.28 + 0.72 * rpmNorm);

                double fPrimary = (rpm / 60.0) * 0.52;
                double fHarmonic = fPrimary * 1.97;
                state.PhasePropRad = (state.PhasePropRad + dt * twoPi * fPrimary) % twoPi;
                state.PhaseCrankRad = (state.PhaseCrankRad + dt * twoPi * fHarmonic) % twoPi;

                double t1 = state.PhasePropRad;
                double t2 = state.PhaseCrankRad;

                double waveY = 0.65 * Math.Sin(t1) + 0.35 * Math.Sin(t2 + 0.9);
                double waveX = 0.60 * Math.Cos(t1 + 0.5) + 0.40 * Math.Sin(t2 + 2.1);
                double waveZ = 0.55 * Math.Sin(t1 + 1.8) + 0.45 * Math.Cos(t2 + 0.4);

                panelVibX = (float)(amp * 0.00070 * profile.PanelVibScale * waveX);
                panelVibY = (float)(amp * 0.00110 * profile.PanelVibScale * waveY);
                panelVibZ = (float)(amp * 0.00040 * profile.PanelVibScale * waveZ);

                double eyeWaveY = 0.65 * Math.Sin(t1 - 0.35) + 0.35 * Math.Sin(t2 + 0.4);
                double eyeWaveX = 0.60 * Math.Cos(t1 - 0.15) + 0.40 * Math.Sin(t2 + 1.6);
                eyeVibX = (float)(amp * 0.00045 * profile.EyeVibScale * eyeWaveX);
                eyeVibY = (float)(amp * 0.00065 * profile.EyeVibScale * eyeWaveY);
                eyeVibZ = (float)(amp * 0.00025 * profile.EyeVibScale * waveZ);
                eyeVibPitch = (float)(amp * 0.00035 * profile.AngleVibScale * eyeWaveY);
                eyeVibRoll = (float)(amp * 0.00045 * profile.AngleVibScale * eyeWaveX);
            }
            else
            {
                double rpm = Math.Clamp(averageEngineRpm, SpitfireCockpitMotionModel.EngineOffRpmThreshold, safeMaxRpm * 1.25);
                double rpmNorm = Math.Clamp((rpm - SpitfireCockpitMotionModel.EngineOffRpmThreshold) / Math.Max(800.0, safeMaxRpm - 50.0), 0.0, 1.0);
                double ramp = Math.Clamp((rpm - SpitfireCockpitMotionModel.EngineOffRpmThreshold) / 350.0, 0.0, 1.0);
                double idleDelta = (rpm - profile.IdleRumbleRpm) / 420.0;
                double idleRumble = Math.Exp(-(idleDelta * idleDelta)) * profile.IdleRumbleWeight;
                double powerBuzz = 0.35 + 0.65 * rpmNorm;
                double amp = ramp * engineFraction * (0.45 * powerBuzz + idleRumble);

                double fCrank = (rpm / 60.0) * profile.FreqScale;
                double fProp = fCrank * profile.PropReductionRatio;
                state.PhasePropRad = (state.PhasePropRad + dt * twoPi * fProp) % twoPi;
                state.PhaseCrankRad = (state.PhaseCrankRad + dt * twoPi * fCrank) % twoPi;

                double p1 = state.PhasePropRad;
                double c1 = state.PhaseCrankRad;
                double bladePhase = p1 * Math.Max(2, profile.BladeCount);

                double waveY = 0.58 * Math.Sin(p1) + 0.30 * Math.Sin(c1 + 0.7) + 0.12 * Math.Sin(bladePhase + 1.1);
                double waveX = 0.52 * Math.Cos(p1 + 0.4) + 0.34 * Math.Sin(c1 + 1.9) + 0.14 * Math.Cos(bladePhase + 0.5);
                double waveZ = 0.60 * Math.Sin(p1 + 2.1) + 0.40 * Math.Cos(c1 + 0.3);

                panelVibX = (float)(amp * 0.00070 * profile.PanelVibScale * waveX);
                panelVibY = (float)(amp * 0.00110 * profile.PanelVibScale * waveY);
                panelVibZ = (float)(amp * 0.00040 * profile.PanelVibScale * waveZ);

                double eyeWaveY = 0.62 * Math.Sin(p1 - 0.55) + 0.28 * Math.Sin(c1 + 0.15) + 0.10 * Math.Sin(bladePhase + 0.4);
                double eyeWaveX = 0.56 * Math.Cos(p1 - 0.15) + 0.32 * Math.Sin(c1 + 1.35) + 0.12 * Math.Cos(bladePhase - 0.1);
                eyeVibX = (float)(amp * 0.00045 * profile.EyeVibScale * eyeWaveX);
                eyeVibY = (float)(amp * 0.00065 * profile.EyeVibScale * eyeWaveY);
                eyeVibZ = (float)(amp * 0.00025 * profile.EyeVibScale * waveZ);
                eyeVibPitch = (float)(amp * 0.00035 * profile.AngleVibScale * eyeWaveY);
                eyeVibRoll = (float)(amp * 0.00045 * profile.AngleVibScale * eyeWaveX);
            }
        }

        // G-induced head inertia (first-order lag calibrated to fighter vs heavy flight deck).
        double targetG = double.IsFinite(loadFactorG) ? Math.Clamp(loadFactorG, -4.0, 10.0) : 1.0;
        double targetLat = double.IsFinite(sideslipRad) ? Math.Clamp(sideslipRad / 0.15, -1.0, 1.0) : 0.0;
        if (dt > 0.0)
        {
            double tauG = profile.GFilterTauSec;
            double tauLat = tauG * 1.14;
            float alphaG = (float)(1.0 - Math.Exp(-dt / tauG));
            float alphaLat = (float)(1.0 - Math.Exp(-dt / tauLat));
            state.FilteredLoadG += ((float)targetG - state.FilteredLoadG) * alphaG;
            state.FilteredLateral += ((float)targetLat - state.FilteredLateral) * alphaLat;
        }

        float gScale = (float)profile.GOffsetScale;
        float deltaG = state.FilteredLoadG - 1.0f;
        float gOffsetY = Math.Clamp(
            -deltaG * 0.0075f * gScale,
            -SpitfireCockpitMotionModel.MaxPositiveGSinkM * gScale,
            SpitfireCockpitMotionModel.MaxNegativeGLiftM * gScale);
        float gOffsetZ = Math.Clamp(deltaG * 0.0022f * gScale, -0.006f * gScale, 0.010f * gScale);
        float gOffsetX = Math.Clamp(
            -state.FilteredLateral * 0.012f * gScale,
            -SpitfireCockpitMotionModel.MaxLateralHeadShiftM * gScale,
            SpitfireCockpitMotionModel.MaxLateralHeadShiftM * gScale);
        float gPitchRad = Math.Clamp(-deltaG * 0.0035f * gScale, -0.018f * gScale, 0.010f * gScale);

        return new SpitfireCockpitMotionModel.PilotLifeOffsets(
            EyeOffsetX: eyeVibX + gOffsetX,
            EyeOffsetY: eyeVibY + gOffsetY,
            EyeOffsetZ: eyeVibZ + gOffsetZ,
            EyePitchRad: eyeVibPitch + gPitchRad,
            EyeRollRad: eyeVibRoll,
            PanelOffsetX: panelVibX,
            PanelOffsetY: panelVibY,
            PanelOffsetZ: panelVibZ);
    }
}
