using System;

namespace IronSkies.Game;

/// <summary>
/// Pure-math kinematics and auxiliary-gauge models for <see cref="FighterCockpit"/> aircraft.
/// Engine-free (no Godot dependency) and allocation-free so every lever arc, indicator threshold,
/// gunsight reticle flag, and engine-pressure reading can be unit-tested directly.
/// </summary>
public static class FighterCockpitMotionModel
{
    /// <summary>Mechanical geometry of a fighter cockpit's <c>FlapLever</c> node.</summary>
    public enum FlapControlStyle
    {
        /// <summary>Spitfire-style panel toggle lever (0 deg UP to +115 deg DOWN).</summary>
        DefaultToggle = 0,
        /// <summary>Bf 109 port sidewall concentric flap handwheel (2 full turns, 0 to -720 deg).</summary>
        ConcentricHandwheel = 1,
        /// <summary>Forward-pointing (-Z) port sidewall lever (Me 262 / Ho 229: +20 deg UP to -35 deg DOWN).</summary>
        ForwardSidewallLever = 2,
        /// <summary>Upward-aft port console lever (Bf 110 G-4: -25 deg UP to +20 deg DOWN).</summary>
        ConsoleAftLever = 3,
        /// <summary>Upward-forward port console lever (Me 163 B-1a: 0 deg UP to +50 deg DOWN).</summary>
        ConsoleForwardLever = 4,
    }

    /// <summary>Mechanical geometry of a fighter cockpit's <c>GearLever</c> node.</summary>
    public enum GearControlStyle
    {
        /// <summary>Upward-pointing console lever (-25 deg UP to +25 deg DOWN).</summary>
        DefaultConsoleLever = 0,
        /// <summary>Forward-pointing (-Z) port sidewall lever (Me 262 / Ho 229: +25 deg UP to -25 deg DOWN).</summary>
        ForwardSidewallLever = 1,
    }

    /// <summary>Illuminated state of the Fw 190 3-lamp electric flap annunciator (EIN / START / LAND).</summary>
    public readonly record struct Fw190FlapLampState(bool RetractedLit, bool TakeoffLit, bool LandingLit);

    /// <summary>Bf 109 dual oil/fuel pressure (Fl.20512/20515, 0..12 kg/cm2) and K-4 MW-50 feed pressure (0..1.5 kg/cm2).</summary>
    public readonly record struct Bf109PressureReadings(
        float OilPressureKgCm2,
        float FuelPressureKgCm2,
        float Mw50PressureKgCm2);

    /// <summary>Resolves the <c>FlapLever</c> kinematic style for <paramref name="aircraftId"/>.</summary>
    public static FlapControlStyle ResolveFlapControlStyle(string? aircraftId) => aircraftId switch
    {
        "bf109-f2" or "bf109-g6" or "bf109-k4" => FlapControlStyle.ConcentricHandwheel,
        "me262-a1a" or "ho229-v3" => FlapControlStyle.ForwardSidewallLever,
        "bf110-g4" => FlapControlStyle.ConsoleAftLever,
        "me163-b1a" => FlapControlStyle.ConsoleForwardLever,
        _ => FlapControlStyle.DefaultToggle,
    };

    /// <summary>Resolves the <c>GearLever</c> kinematic style for <paramref name="aircraftId"/>.</summary>
    public static GearControlStyle ResolveGearControlStyle(string? aircraftId) => aircraftId switch
    {
        "me262-a1a" or "ho229-v3" => GearControlStyle.ForwardSidewallLever,
        _ => GearControlStyle.DefaultConsoleLever,
    };

    /// <summary>
    /// Computes the Godot local X rotation (degrees) for <c>FlapLever</c> from flap extension
    /// (0 = retracted/UP, 1 = extended/DOWN), matching each cockpit's actual lever or handwheel geometry.
    /// </summary>
    public static float ComputeFlapLeverDeg(string? aircraftId, double flapPosition)
    {
        double f = SanitizeClamp(flapPosition, 0.0, 1.0);
        return ResolveFlapControlStyle(aircraftId) switch
        {
            FlapControlStyle.ConcentricHandwheel => (float)(-720.0 * f),
            FlapControlStyle.ForwardSidewallLever => (float)(20.0 - 55.0 * f),
            FlapControlStyle.ConsoleAftLever => (float)(-25.0 + 45.0 * f),
            FlapControlStyle.ConsoleForwardLever => (float)(50.0 * f),
            _ => SpitfireCockpitMotionModel.ComputeFlapLeverDeg(f),
        };
    }

    /// <summary>
    /// Computes the Godot local X rotation (degrees) for <c>GearLever</c> from gear extension
    /// (0 = retracted/UP, 1 = extended/DOWN). For forward-pointing (-Z) sidewall levers (Me 262 / Ho 229),
    /// positive X rotation tilts the handle UP and negative X rotation tilts it DOWN.
    /// </summary>
    public static float ComputeGearLeverDeg(string? aircraftId, double gearPosition)
    {
        double g = SanitizeClamp(gearPosition, 0.0, 1.0);
        return ResolveGearControlStyle(aircraftId) switch
        {
            GearControlStyle.ForwardSidewallLever => (float)(25.0 - 50.0 * g),
            _ => (float)(g * 50.0 - 25.0),
        };
    }

    /// <summary>
    /// True for fighters fitted with a computing gyro gunsight (K-14 on P-51D/P-47, EZ 42 on Fw 190 D-9)
    /// rather than a fixed reflector reticle (Revi C/12D, Revi 16 B, Mk II).
    /// </summary>
    public static bool HasGyroGunsight(string? aircraftId) => aircraftId is
        "p51d-25" or "p47b" or "p47d-25" or "fw190-d9";

    /// <summary>
    /// Evaluates the Fw 190 A-8 / D-9 electric flap position annunciator lamps:
    /// <c>EIN</c> (&lt;= 2%), <c>START</c> (15%..65% takeoff/approach band), and <c>LAND</c> (&gt;= 85%).
    /// </summary>
    public static Fw190FlapLampState ComputeFw190FlapLamps(double flapPosition)
    {
        double f = SanitizeClamp(flapPosition, 0.0, 1.0);
        return new Fw190FlapLampState(
            RetractedLit: f <= 0.02,
            TakeoffLit: f >= 0.15 && f <= 0.65,
            LandingLit: f >= 0.85);
    }

    /// <summary>Conversion factor from pounds per square inch (psi) to kgf/cm² (1 psi = 0.070307 kg/cm²).</summary>
    public const double PsiToKgCm2 = 0.070307;

    /// <summary>
    /// Computes physically grounded DB 601/605 oil pressure, fuel supply pressure, and DB 605DC MW-50
    /// injection feed pressure (all in kg/cm2) for Bf 109 F-2/G-6/K-4 cockpit needles. When
    /// <paramref name="oilPressurePsi"/> is finite (live simulator reading from
    /// <c>EngineOilPressurePsiAt(0)</c>), oil pressure converts directly as <c>psi * 0.070307</c> so
    /// oil exhaustion drops the needle to <c>0 kg/cm²</c>. Zero allocations.
    /// </summary>
    public static Bf109PressureReadings ComputeBf109Pressures(
        double engineRpm,
        double idleRpm,
        double maxRpm,
        double oilC,
        double manifoldPressureInHg,
        double fuelKg,
        double oilPressurePsi = double.NaN)
    {
        double rpm = double.IsFinite(engineRpm) ? Math.Max(0.0, engineRpm) : 0.0;
        if (rpm < 50.0)
        {
            return default;
        }

        double idle = double.IsFinite(idleRpm) && idleRpm > 0.0 ? idleRpm : 600.0;
        double max = double.IsFinite(maxRpm) && maxRpm > idle + 100.0 ? maxRpm : 2800.0;
        double rpmFrac = Math.Clamp((rpm - idle) / (max - idle), 0.0, 1.0);
        float oilPressure;
        if (double.IsFinite(oilPressurePsi))
        {
            oilPressure = (float)Math.Clamp(Math.Max(0.0, oilPressurePsi) * PsiToKgCm2, 0.0, 12.0);
        }
        else
        {
            double safeOilC = double.IsFinite(oilC) ? oilC : 70.0;
            double viscosityFactor = 1.0 + Math.Clamp((65.0 - safeOilC) / 140.0, -0.15, 0.25);
            oilPressure = (float)Math.Clamp((3.2 + 5.0 * rpmFrac) * viscosityFactor, 0.0, 12.0);
        }

        bool hasFuel = double.IsFinite(fuelKg) && fuelKg > 0.1;
        float fuelPressure = hasFuel
            ? (float)Math.Clamp(1.3 + 0.7 * rpmFrac, 0.0, 12.0)
            : 0.0f;

        double safeMap = double.IsFinite(manifoldPressureInHg) ? Math.Max(0.0, manifoldPressureInHg) : 0.0;
        double ata = safeMap * (3386.389 / 98066.5);
        float mw50Pressure = hasFuel && ata > 1.20
            ? (float)Math.Clamp((ata - 1.20) / 0.78 * 0.95, 0.0, 1.5)
            : 0.0f;

        return new Bf109PressureReadings(oilPressure, fuelPressure, mw50Pressure);
    }

    private static double SanitizeClamp(double value, double min, double max) =>
        double.IsFinite(value) ? Math.Clamp(value, min, max) : min;
}
