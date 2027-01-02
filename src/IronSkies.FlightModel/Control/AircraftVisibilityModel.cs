using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>
/// Persisted user setting controlling physically grounded distant aircraft visibility
/// enhancements (<see cref="Off"/>, <see cref="Realistic"/>, <see cref="Enhanced"/>).
/// </summary>
public enum AircraftVisibilityMode
{
    Off = 0,
    Realistic = 1,
    Enhanced = 2,
}

/// <summary>
/// Airframe proportions and surface optical finish parameters for visibility evaluation.
/// </summary>
public readonly record struct AircraftVisibilityProfile(
    double WingSpanM,
    double LengthM,
    double HeightM,
    double GlintReflectivity,
    double AlbedoLuminance);

/// <summary>
/// Atmospheric and solar inputs (Y-up world axes: +X East, +Y Up, +Z South) driving
/// silhouette contrast, analytical sun glint, and low-AGL ground shadows.
/// </summary>
public readonly record struct VisibilityAtmosphereInput(
    double SunDirX,
    double SunDirY,
    double SunDirZ,
    double SunElevationDeg,
    double OvercastFactor,
    double VisibilityMeters,
    double NightFactor);

/// <summary>
/// Result of evaluating the far 3D oriented aspect silhouette for one aircraft.
/// </summary>
public readonly record struct SilhouetteEvaluation(
    bool Visible,
    double Alpha,
    double ScaleMultiplier,
    double MinHalfThicknessM,
    double ContrastDarkening,
    double Transmittance,
    double MaxRangeM);

/// <summary>
/// Result of evaluating analytical canopy/wing/fuselage sun glint for one aircraft.
/// </summary>
public readonly record struct GlintEvaluation(
    bool Visible,
    double Intensity,
    double RadiusM,
    double Warmth);

/// <summary>
/// Result of evaluating the extended low-altitude ground shadow for one aircraft.
/// </summary>
public readonly record struct GroundShadowEvaluation(
    bool Visible,
    double OffsetX,
    double OffsetZ,
    double SpanM,
    double LengthM,
    double Opacity,
    double Softness);

/// <summary>
/// Engine-free, deterministic, zero-allocation model for realistic distant aircraft
/// spotting on flat raster monitors (ADR-0024 / Spec 0041).
/// </summary>
public static class AircraftVisibilityModel
{
    public const AircraftVisibilityMode DefaultMode = AircraftVisibilityMode.Realistic;

    public const double SilhouetteFadeInStartM = 350.0;
    public const double SilhouetteFadeInEndM = 1_350.0;
    public const double GlintMinDistanceM = 220.0;
    public const double GlintMaxDistanceM = 14_000.0;
    public const double GroundShadowMinAglM = 4.0;
    public const double GroundShadowMaxAglM = 480.0;
    public const double GroundShadowMaxCamDistanceM = 7_500.0;
    public const double EnhancedScaleStartM = 400.0;
    public const double EnhancedScaleEndM = 1_750.0;
    public const double EnhancedMaxMeshScale = 1.55;

    public static string ToConfigString(AircraftVisibilityMode mode) => mode switch
    {
        AircraftVisibilityMode.Off => "off",
        AircraftVisibilityMode.Enhanced => "enhanced",
        _ => "realistic",
    };

    public static AircraftVisibilityMode ParseMode(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return DefaultMode;
        }

        string normalized = raw.Trim();
        if (string.Equals(normalized, "off", StringComparison.OrdinalIgnoreCase)
            || string.Equals(normalized, "0", StringComparison.Ordinal)
            || string.Equals(normalized, "false", StringComparison.OrdinalIgnoreCase))
        {
            return AircraftVisibilityMode.Off;
        }

        if (string.Equals(normalized, "enhanced", StringComparison.OrdinalIgnoreCase)
            || string.Equals(normalized, "2", StringComparison.Ordinal))
        {
            return AircraftVisibilityMode.Enhanced;
        }

        if (string.Equals(normalized, "realistic", StringComparison.OrdinalIgnoreCase)
            || string.Equals(normalized, "1", StringComparison.Ordinal))
        {
            return AircraftVisibilityMode.Realistic;
        }

        return DefaultMode;
    }

    public static AircraftVisibilityProfile ProfileFor(
        string? aircraftId,
        double wingSpanM,
        double lengthM)
    {
        double span = double.IsFinite(wingSpanM) && wingSpanM > 1.0
            ? DeterministicMath.Clamp(wingSpanM, 5.0, 45.0)
            : 11.2;
        double len = double.IsFinite(lengthM) && lengthM > 1.0
            ? DeterministicMath.Clamp(lengthM, 5.0, 35.0)
            : 9.5;
        double height = DeterministicMath.Clamp(len * 0.24, 1.8, 7.5);

        (double glint, double albedo) = aircraftId switch
        {
            // Natural metal / polished aluminum or bright finish
            "p51d-25" or "p47d-25" or "p38j" or "b17g" or "b24j" => (0.98, 0.46),
            "b25j" or "b26b" or "c47" => (0.86, 0.36),

            // Matte / dark bomber and night finishes
            "lancaster-b1" or "halifax-b3" or "wellington-bx" => (0.56, 0.16),
            "he111-h16" or "he177" or "hs129" or "ju87d" or "ju88-a4" or "mosquito-fb6" or "pe2" or "po2" or "il4" or "tu2" or "g4m1" or "fokker-dr1" or "albatros-dva" or "sopwith-triplane" or "sopwith-camel" => (0.62, 0.20),
            "nieuport-17" => (0.72, 0.34),
            "a6m2" or "d3a1" or "ki43" => (0.80, 0.34),

            // Semi-gloss daylight camouflage + perspex bubble/framed canopies
            "hurricane-mk2b" or "p39q" or "yak1" or "yak9" or "yak3" or "spitfire-mk2a" or "spitfire-mk9" or "spitfire-mk14" or "tempest-v" or "typhoon-1b" => (0.78, 0.24),
            "bf109-f2" or "bf109-g6" or "bf109-k4" or "fw190-a8" or "fw190-d9" or "p47b" or "la5fn" or "la7" or "i16" or "mc202" or "cr42" or "a6m5" => (0.76, 0.28),
            "me262-a1a" or "ho229-v3" or "me163-b1a" or "ar234-b2" or "a20g" or "bf110-g4" or "ju52-3m" or "il2m3" or "sm79" => (0.74, 0.25),

            _ => (0.76, 0.26),
        };

        return new AircraftVisibilityProfile(span, len, height, glint, albedo);
    }

    public static double SmoothStep(double edge0, double edge1, double x)
    {
        if (edge1 <= edge0)
        {
            return x >= edge1 ? 1.0 : 0.0;
        }

        double t = DeterministicMath.Clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }

    /// <summary>
    /// Beer-Lambert / Koschmieder atmospheric transmittance in [0, 1] at
    /// <paramref name="distanceM"/> for meteorological visibility <paramref name="visibilityM"/>.
    /// </summary>
    public static double ComputeAtmosphericTransmittance(double distanceM, double visibilityM)
    {
        if (distanceM <= 0.0 || !double.IsFinite(distanceM))
        {
            return 1.0;
        }

        double vis = double.IsFinite(visibilityM)
            ? DeterministicMath.Max(visibilityM, 500.0)
            : 40_000.0;
        double tau = DeterministicMath.Exp(-3.0 * distanceM / vis);
        return DeterministicMath.Clamp(tau, 0.0, 1.0);
    }

    private static double RadiansPerPixel(double verticalFovRad, double viewportHeightPx)
    {
        double fov = double.IsFinite(verticalFovRad)
            ? DeterministicMath.Clamp(verticalFovRad, 0.08, 2.4)
            : 1.256637; // ~72 deg
        double halfFov = fov * 0.5;
        double cosHalf = DeterministicMath.Max(DeterministicMath.Cos(halfFov), 1e-4);
        double tanHalf = DeterministicMath.Sin(halfFov) / cosHalf;
        double heightPx = double.IsFinite(viewportHeightPx)
            ? DeterministicMath.Max(viewportHeightPx, 240.0)
            : 1080.0;
        return (2.0 * tanHalf) / heightPx;
    }

    /// <summary>
    /// Evaluates the far 3D oriented aspect silhouette, ensuring resolution- and FOV-independent
    /// angular readability while preserving real wing/fuselage orientation and atmospheric fade.
    /// </summary>
    public static SilhouetteEvaluation EvaluateSilhouette(
        AircraftVisibilityMode mode,
        in AircraftVisibilityProfile profile,
        double distanceM,
        double verticalFovRad,
        double viewportHeightPx,
        in VisibilityAtmosphereInput atmo)
    {
        if (mode == AircraftVisibilityMode.Off
            || !double.IsFinite(distanceM)
            || distanceM < SilhouetteFadeInStartM)
        {
            return default;
        }

        double spanFactor = DeterministicMath.Clamp(profile.WingSpanM / 11.2, 0.85, 1.45);
        double baseMaxRange = (mode == AircraftVisibilityMode.Enhanced ? 13_500.0 : 11_000.0)
            * DeterministicMath.Pow(spanFactor, 0.55);
        double visMeters = double.IsFinite(atmo.VisibilityMeters)
            ? DeterministicMath.Max(atmo.VisibilityMeters, 500.0)
            : 40_000.0;
        double maxRangeM = DeterministicMath.Min(baseMaxRange, DeterministicMath.Max(1_200.0, visMeters * 1.15));
        if (distanceM > maxRangeM)
        {
            return default;
        }

        double fadeIn = SmoothStep(SilhouetteFadeInStartM, SilhouetteFadeInEndM, distanceM);
        double fadeOut = 1.0 - SmoothStep(maxRangeM * 0.68, maxRangeM, distanceM);
        double transmittance = ComputeAtmosphericTransmittance(distanceM, visMeters);
        double nightAtten = 1.0 - 0.68 * DeterministicMath.Clamp(atmo.NightFactor, 0.0, 1.0);
        double alpha = DeterministicMath.Clamp(
            fadeIn * fadeOut * (0.28 + 0.72 * transmittance) * nightAtten,
            0.0,
            1.0);
        if (alpha < 0.01)
        {
            return default;
        }

        // Angular half-thickness floor (~2.10–2.54 arcmin), floored by 0.60 px (1.20 px full)
        // so 1440p and 4K converge at wide 72 deg FOV while 1080p never drops sub-pixel.
        double radPerPx = RadiansPerPixel(verticalFovRad, viewportHeightPx);
        double targetAngularHalfRad = mode == AircraftVisibilityMode.Enhanced ? 0.00074 : 0.00061;
        double pixelFloorHalfRad = 0.60 * radPerPx;
        double effectiveHalfRad = DeterministicMath.Max(targetAngularHalfRad, pixelFloorHalfRad);

        double ramp = SmoothStep(SilhouetteFadeInStartM, 1_450.0, distanceM);
        double maxHalfCap = mode == AircraftVisibilityMode.Enhanced ? 2.45 : 2.00;
        double minHalfThicknessM = DeterministicMath.Clamp(
            distanceM * effectiveHalfRad * ramp,
            0.0,
            maxHalfCap);

        double farScaleRamp = SmoothStep(1_250.0, 5_000.0, distanceM);
        double maxFarScale = mode == AircraftVisibilityMode.Enhanced ? 1.65 : 1.32;
        double scaleMultiplier = 1.0 + (maxFarScale - 1.0) * farScaleRamp;

        double overcast = DeterministicMath.Clamp(atmo.OvercastFactor, 0.0, 1.0);
        double contrastDarkening = (0.34 + 0.24 * (1.0 - overcast)) * transmittance;

        return new SilhouetteEvaluation(
            Visible: true,
            Alpha: alpha,
            ScaleMultiplier: scaleMultiplier,
            MinHalfThicknessM: minHalfThicknessM,
            ContrastDarkening: contrastDarkening,
            Transmittance: transmittance,
            MaxRangeM: maxRangeM);
    }

    /// <summary>
    /// Evaluates analytical sun glint from canopy dome, upper wing, and fuselage specular
    /// alignment relative to sun and observer view vectors.
    /// </summary>
    public static GlintEvaluation EvaluateSunGlint(
        AircraftVisibilityMode mode,
        in AircraftVisibilityProfile profile,
        double distanceM,
        double verticalFovRad,
        double viewportHeightPx,
        double toCamX,
        double toCamY,
        double toCamZ,
        double rightX,
        double rightY,
        double rightZ,
        double upX,
        double upY,
        double upZ,
        double fwdX,
        double fwdY,
        double fwdZ,
        in VisibilityAtmosphereInput atmo)
    {
        if (mode == AircraftVisibilityMode.Off
            || !double.IsFinite(distanceM)
            || distanceM < GlintMinDistanceM
            || distanceM > GlintMaxDistanceM
            || atmo.SunElevationDeg <= 2.0
            || atmo.OvercastFactor >= 0.85
            || atmo.NightFactor >= 0.80)
        {
            return default;
        }

        double sunLen = DeterministicMath.Sqrt(
            atmo.SunDirX * atmo.SunDirX + atmo.SunDirY * atmo.SunDirY + atmo.SunDirZ * atmo.SunDirZ);
        double camLen = DeterministicMath.Sqrt(
            toCamX * toCamX + toCamY * toCamY + toCamZ * toCamZ);
        if (sunLen < 1e-6 || camLen < 1e-6)
        {
            return default;
        }

        double sx = atmo.SunDirX / sunLen;
        double sy = atmo.SunDirY / sunLen;
        double sz = atmo.SunDirZ / sunLen;
        double vx = toCamX / camLen;
        double vy = toCamY / camLen;
        double vz = toCamZ / camLen;

        double hx = sx + vx;
        double hy = sy + vy;
        double hz = sz + vz;
        double hLen = DeterministicMath.Sqrt(hx * hx + hy * hy + hz * hz);
        if (hLen < 1e-6)
        {
            return default;
        }

        hx /= hLen;
        hy /= hLen;
        hz /= hLen;

        // 1. Curved canopy dome (upward-forward lobe)
        double cx = upX * 0.90 + fwdX * 0.22;
        double cy = upY * 0.90 + fwdY * 0.22;
        double cz = upZ * 0.90 + fwdZ * 0.22;
        double cLen = DeterministicMath.Sqrt(cx * cx + cy * cy + cz * cz);
        double canopyDot = cLen > 1e-6
            ? DeterministicMath.Max(0.0, (hx * cx + hy * cy + hz * cz) / cLen)
            : 0.0;
        double canopyLobe = canopyDot > 0.01 ? DeterministicMath.Pow(canopyDot, 26.0) : 0.0;

        // 2. Upper wing / tailplane flash when banking toward the sun-camera bisector
        double wingDot = DeterministicMath.Max(0.0, hx * upX + hy * upY + hz * upZ);
        double wingLobe = wingDot > 0.01 ? DeterministicMath.Pow(wingDot, 84.0) : 0.0;

        // 3. Cylindrical fuselage side flash
        double sideDot = DeterministicMath.Abs(hx * rightX + hy * rightY + hz * rightZ);
        double sideLobe = sideDot > 0.01 ? DeterministicMath.Pow(sideDot, 64.0) : 0.0;

        double lobeStrength = canopyLobe * 0.85 + wingLobe * 1.15 + sideLobe * 0.55;
        if (lobeStrength < 0.015)
        {
            return default;
        }

        double overcast = DeterministicMath.Clamp(atmo.OvercastFactor, 0.0, 1.0);
        double overcastGate = (1.0 - overcast) * (1.0 - overcast);
        double sunElevGate = SmoothStep(2.0, 14.0, atmo.SunElevationDeg);
        double nightGate = 1.0 - SmoothStep(0.35, 0.80, atmo.NightFactor);
        double transmittance = ComputeAtmosphericTransmittance(distanceM, atmo.VisibilityMeters);
        double distEnvelope = SmoothStep(GlintMinDistanceM, 650.0, distanceM)
            * (1.0 - SmoothStep(8_500.0, GlintMaxDistanceM, distanceM));
        double modeGain = mode == AircraftVisibilityMode.Enhanced ? 1.25 : 1.0;

        double intensity = DeterministicMath.Clamp(
            lobeStrength * profile.GlintReflectivity * overcastGate * sunElevGate
            * nightGate * transmittance * distEnvelope * modeGain,
            0.0,
            2.4);
        if (intensity < 0.025)
        {
            return default;
        }

        double radPerPx = RadiansPerPixel(verticalFovRad, viewportHeightPx);
        double angularRadiusRad = DeterministicMath.Max(0.00046, 0.85 * radPerPx);
        double radiusM = DeterministicMath.Clamp(distanceM * angularRadiusRad, 0.35, 7.2);
        double warmth = 1.0 - SmoothStep(6.0, 28.0, atmo.SunElevationDeg);

        return new GlintEvaluation(
            Visible: true,
            Intensity: intensity,
            RadiusM: radiusM,
            Warmth: warmth);
    }

    /// <summary>
    /// Evaluates the extended sun-projected ground shadow for low-flying airborne aircraft
    /// (4 m to 480 m AGL), handing off cleanly above parked/taxiing wheel contact shadows.
    /// </summary>
    public static GroundShadowEvaluation EvaluateGroundShadow(
        AircraftVisibilityMode mode,
        in AircraftVisibilityProfile profile,
        double aglMeters,
        double distanceToCamM,
        in VisibilityAtmosphereInput atmo)
    {
        if (mode == AircraftVisibilityMode.Off
            || !double.IsFinite(aglMeters)
            || !double.IsFinite(distanceToCamM)
            || aglMeters < GroundShadowMinAglM
            || aglMeters > GroundShadowMaxAglM
            || distanceToCamM > GroundShadowMaxCamDistanceM
            || atmo.SunElevationDeg < 4.0
            || atmo.OvercastFactor >= 0.85
            || atmo.NightFactor >= 0.75)
        {
            return default;
        }

        double sunY = DeterministicMath.Max(atmo.SunDirY, 0.14);
        double rawScale = aglMeters / sunY;
        double horizMag = DeterministicMath.Sqrt(
            atmo.SunDirX * atmo.SunDirX + atmo.SunDirZ * atmo.SunDirZ);
        double maxOffset = aglMeters * 4.5;
        double clampedScale = horizMag * rawScale > maxOffset && horizMag > 1e-6
            ? maxOffset / horizMag
            : rawScale;

        double offsetX = -atmo.SunDirX * clampedScale;
        double offsetZ = -atmo.SunDirZ * clampedScale;

        double fadeIn = SmoothStep(GroundShadowMinAglM, 14.0, aglMeters);
        double fadeOut = 1.0 - SmoothStep(130.0, GroundShadowMaxAglM, aglMeters);
        double camFade = 1.0 - SmoothStep(4_200.0, GroundShadowMaxCamDistanceM, distanceToCamM);
        double overcast = DeterministicMath.Clamp(atmo.OvercastFactor, 0.0, 1.0);
        double overcastGate = DeterministicMath.Pow(1.0 - overcast, 1.6);
        double sunGate = SmoothStep(4.0, 16.0, atmo.SunElevationDeg);
        double nightGate = 1.0 - SmoothStep(0.30, 0.75, atmo.NightFactor);
        double transmittance = ComputeAtmosphericTransmittance(distanceToCamM, atmo.VisibilityMeters);
        double modeGain = mode == AircraftVisibilityMode.Enhanced ? 1.15 : 1.0;

        double opacity = DeterministicMath.Clamp(
            0.62 * fadeIn * fadeOut * camFade * overcastGate * sunGate * nightGate * transmittance * modeGain,
            0.0,
            0.72);
        if (opacity < 0.015)
        {
            return default;
        }

        double penumbra = 1.0 + aglMeters * 0.0028;
        double softness = DeterministicMath.Clamp(0.14 + (aglMeters / GroundShadowMaxAglM) * 0.72, 0.14, 0.86);

        return new GroundShadowEvaluation(
            Visible: true,
            OffsetX: offsetX,
            OffsetZ: offsetZ,
            SpanM: profile.WingSpanM * penumbra,
            LengthM: profile.LengthM * penumbra,
            Opacity: opacity,
            Softness: softness);
    }

    /// <summary>
    /// Bounded Serfoss-style 3D mesh scale compensation for <see cref="AircraftVisibilityMode.Enhanced"/>.
    /// Strictly <c>1.0</c> in <see cref="AircraftVisibilityMode.Off"/> and
    /// <see cref="AircraftVisibilityMode.Realistic"/>, and clamped toward <c>1.0</c> below 120 m AGL.
    /// </summary>
    public static double EvaluateBounded3DMeshScale(
        AircraftVisibilityMode mode,
        double distanceM,
        double aglMeters)
    {
        if (mode != AircraftVisibilityMode.Enhanced || !double.IsFinite(distanceM))
        {
            return 1.0;
        }

        if (distanceM <= EnhancedScaleStartM)
        {
            return 1.0;
        }

        double distT = SmoothStep(EnhancedScaleStartM, EnhancedScaleEndM, distanceM);
        double aglGate = double.IsFinite(aglMeters)
            ? SmoothStep(25.0, 120.0, aglMeters)
            : 1.0;
        return 1.0 + (EnhancedMaxMeshScale - 1.0) * distT * aglGate;
    }
}
