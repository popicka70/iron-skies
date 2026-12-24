using System;
using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.Game.World;

/// <summary>Engine-free sRGB colour triple for pure atmospheric calculations.</summary>
public readonly record struct Rgb(float R, float G, float B)
{
    public static Rgb Lerp(Rgb a, Rgb b, float t)
    {
        float u = Math.Clamp(t, 0.0f, 1.0f);
        return new Rgb(
            a.R + (b.R - a.R) * u,
            a.G + (b.G - a.G) * u,
            a.B + (b.B - a.B) * u);
    }
}

/// <summary>
/// Elevation-coupled sky, sun, fog, ground-bounce and cloud lighting parameters.
/// Colours and energies come from <see cref="PhysicalAtmosphere"/> when <see cref="Physical"/> is set
/// (spec 0075). The hand-picked values below serve <c>--legacy-light</c>, the gallery and tests.
/// </summary>
public readonly record struct SkyAtmosphereState(
    float SunElevationDegrees,
    float OpticalAirMass,
    float LowSunFactor,
    Rgb DirectionalLightColor,
    float DirectionalLightEnergy,
    Rgb SunDiscColor,
    Rgb SkyTopColor,
    Rgb SkyHorizonColor,
    Rgb SkySolarHorizonColor,
    Rgb SkyAntiSolarHorizonColor,
    Rgb GroundBottomColor,
    Rgb GroundHorizonColor,
    Rgb FogLightColor,
    Rgb CloudTint,
    float AmbientSkyContribution,
    float SunGlowStrength,
    float NightFactor = 0.0f,
    float OvercastFactor = 0.0f,
    float LightningFlash = 0.0f,
    float MoonElevationDegrees = -24.0f,
    float MoonIllumination = 0.0f,
    float MoonGlowStrength = 0.0f,
    bool Physical = false);

/// <summary>
/// Pure, deterministic atmospheric scattering curve coupling solar elevation to sky
/// gradient, directional-light colour/energy, fog tint, cloud illumination and reflection
/// colours. Uses the Kasten-Young (1989) optical air-mass model blended smoothly into
/// the baseline midday palette so high-sun renders stay invariant (midday Delta-E &lt;= 2).
/// </summary>
public static class SkyAtmosphereModel
{
    public const float DefaultMiddayElevationDeg = 42.0f;
    public const float LowSunStartElevationDeg = 24.0f;
    public const float BlackoutStartElevationDeg = 3.0f;
    public const float BlackoutFullElevationDeg = -5.0f;
    public const double EarthRadiusMeters = 6_371_000.0;
    public const float SeaHazeStartFraction = 0.55f;
    public const float SeaHazeEndFraction = 0.96f;

    /// <summary>
    /// Distance to the geometric curved-Earth tangent horizon for an observer at
    /// <paramref name="heightMeters"/> above sea level (clamped to &gt;= 1 m).
    /// </summary>
    public static double HorizonTangentDistanceMeters(double heightMeters)
    {
        double h = Math.Max(heightMeters, 1.0);
        return Math.Sqrt(h * (2.0 * EarthRadiusMeters + h));
    }

    /// <summary>
    /// Smooth sea-horizon atmospheric haze blend factor in [0, 1] matching
    /// <c>water_plane.gdshader</c> for both flat curved-sea and <c>--globe</c> modes.
    /// Reaches 1.0 just inside the curved tangent or outer mesh edge so the sea melts
    /// into the azimuthal sky horizon without a skirt band.
    /// </summary>
    public static float SeaHorizonHazeFactor(
        double distanceMeters, double cameraHeightMeters, double outerMeshMeters)
    {
        double tangent = HorizonTangentDistanceMeters(cameraHeightMeters - 0.3);
        double horizon = Math.Min(tangent, Math.Max(outerMeshMeters, 1.0));
        double start = SeaHazeStartFraction * horizon;
        double end = SeaHazeEndFraction * horizon;
        if (distanceMeters <= start)
        {
            return 0.0f;
        }

        if (distanceMeters >= end)
        {
            return 1.0f;
        }

        double t = (distanceMeters - start) / Math.Max(end - start, 1e-6);
        return (float)(t * t * (3.0 - 2.0 * t));
    }

    /// <summary>Energy that a full lightning flash adds to the main light.</summary>
    public const float FlashEnergy = 0.60f;

    // Exact baseline midday (42 deg) palette — preserved verbatim for elevation >= 24 deg.
    public static readonly Rgb MiddayLightColor = new(1.00f, 1.00f, 1.00f);
    public const float MiddayLightEnergy = 1.40f;
    public static readonly Rgb MiddaySunDisc = new(1.00f, 0.94f, 0.82f);
    public static readonly Rgb MiddaySkyTop = new(0.15f, 0.32f, 0.62f);
    public static readonly Rgb MiddaySkyHorizon = new(0.68f, 0.76f, 0.84f);
    public static readonly Rgb MiddayGroundBottom = new(0.34f, 0.34f, 0.33f);
    public static readonly Rgb MiddayGroundHorizon = new(0.50f, 0.53f, 0.56f);
    public static readonly Rgb MiddayFogColor = new(0.65f, 0.72f, 0.80f);
    public static readonly Rgb MiddayCloudTint = new(0.97f, 0.98f, 1.00f);
    public const float MiddayAmbientContribution = 0.80f;

    // Horizon / dawn anchor (~1-2 deg solar elevation) driven by strong Rayleigh extinction
    // of blue light along long optical paths (m ~ 20-30) and forward Mie scattering.
    private static readonly Rgb HorizonLightColor = new(1.00f, 0.64f, 0.36f);
    private const float HorizonLightEnergy = 0.84f;
    private static readonly Rgb HorizonSunDisc = new(1.00f, 0.58f, 0.24f);
    private static readonly Rgb HorizonSkyTop = new(0.065f, 0.165f, 0.44f);
    private static readonly Rgb HorizonSkyHorizon = new(0.92f, 0.62f, 0.42f);
    private static readonly Rgb HorizonSolarHorizon = new(1.00f, 0.62f, 0.26f);
    private static readonly Rgb HorizonAntiSolarHorizon = new(0.42f, 0.46f, 0.64f);
    private static readonly Rgb HorizonGroundBottom = new(0.24f, 0.22f, 0.20f);
    private static readonly Rgb HorizonGroundHorizon = new(0.56f, 0.47f, 0.39f);
    private static readonly Rgb HorizonFogColor = new(0.84f, 0.62f, 0.48f);
    private static readonly Rgb HorizonCloudTint = new(1.00f, 0.82f, 0.64f);

    // Moonlit night anchor (<= -5.5 deg solar elevation).
    private static readonly Rgb NightLightColor = new(0.64f, 0.77f, 1.00f);
    private const float NightLightEnergy = 0.22f;
    private static readonly Rgb NightMoonDisc = new(0.84f, 0.90f, 1.00f);
    private static readonly Rgb NightSkyTop = new(0.022f, 0.036f, 0.092f);
    private static readonly Rgb NightSkyHorizon = new(0.062f, 0.088f, 0.165f);
    private static readonly Rgb NightSolarHorizon = new(0.072f, 0.092f, 0.168f);
    private static readonly Rgb NightAntiSolarHorizon = new(0.044f, 0.064f, 0.125f);
    private static readonly Rgb NightGroundBottom = new(0.018f, 0.024f, 0.038f);
    private static readonly Rgb NightGroundHorizon = new(0.054f, 0.076f, 0.138f);
    private static readonly Rgb NightFogColor = new(0.056f, 0.078f, 0.145f);
    private static readonly Rgb NightCloudTint = new(0.26f, 0.32f, 0.44f);
    private const float NightAmbientContribution = 0.86f;

    private static SkyAtmosphereState s_current = Evaluate(DefaultMiddayElevationDeg);
    private static (float X, float Y, float Z) s_currentSunDirection = (-0.426f, 0.669f, 0.609f);
    private static (float X, float Y, float Z) s_currentMoonDirection = (0.350f, 0.410f, -0.842f);
    private static float s_currentMoonIllumination = 0.85f;
    private static int s_currentRevision = 1;

    /// <summary>
    /// Monotonic revision counter incremented whenever <see cref="Current"/>,
    /// <see cref="CurrentSunDirection"/>, <see cref="CurrentMoonDirection"/>, or
    /// <see cref="CurrentMoonIllumination"/> changes. Allows shaders (e.g. fleet canopy glass)
    /// to dirty-check with a single integer compare and zero steady-state cost.
    /// </summary>
    public static int CurrentRevision => s_currentRevision;

    /// <summary>
    /// Active scene atmosphere state (updated by Main / MultiplayerMain / Gallery so
    /// aircraft canopy shaders pick up the same sky without hardcoding cool midday blue).
    /// </summary>
    public static SkyAtmosphereState Current
    {
        get => s_current;
        set
        {
            if (s_current != value)
            {
                s_current = value;
                unchecked { s_currentRevision++; }
            }
        }
    }

    /// <summary>Active scene sun direction (pointing toward the sun, unit length in Godot world space).</summary>
    public static (float X, float Y, float Z) CurrentSunDirection
    {
        get => s_currentSunDirection;
        set
        {
            if (s_currentSunDirection != value)
            {
                s_currentSunDirection = value;
                unchecked { s_currentRevision++; }
            }
        }
    }

    /// <summary>Active scene moon direction (pointing toward the moon, unit length in Godot world space).</summary>
    public static (float X, float Y, float Z) CurrentMoonDirection
    {
        get => s_currentMoonDirection;
        set
        {
            if (s_currentMoonDirection != value)
            {
                s_currentMoonDirection = value;
                unchecked { s_currentRevision++; }
            }
        }
    }

    /// <summary>Active scene lunar illumination phase in [0, 1].</summary>
    public static float CurrentMoonIllumination
    {
        get => s_currentMoonIllumination;
        set
        {
            if (s_currentMoonIllumination != value)
            {
                s_currentMoonIllumination = value;
                unchecked { s_currentRevision++; }
            }
        }
    }

    /// <summary>Active scene simulation time in seconds for subtle star twinkle.</summary>
    public static float CurrentSimTimeSec { get; set; } = 0.0f;

    /// <summary>
    /// Kasten &amp; Young (1989) relative optical air mass <c>m(theta)</c> for solar elevation
    /// in degrees (clamped to [0.25, 90]). Equals 1.0 at zenith, ~1.49 at 42 deg, ~7.3 at
    /// 7.5 deg, ~11.4 at 4.5 deg, and ~31.8 at 0.25 deg.
    /// </summary>
    public static float OpticalAirMass(float elevationDegrees)
    {
        double deg = Math.Clamp(elevationDegrees, 0.25, 90.0);
        double rad = deg * (Math.PI / 180.0);
        double denom = Math.Sin(rad) + 0.50572 * Math.Pow(deg + 6.07995, -1.6364);
        return (float)(1.0 / Math.Max(denom, 1e-4));
    }

    /// <summary>
    /// Smooth, monotonic low-sun blend factor in [0, 1]:
    /// 0.0 for elevations &gt;= 24 deg (exact midday invariance), rising smoothly through
    /// golden hour (~0.66 at 7.5 deg) and dawn (~0.84 at 4.5 deg) to 1.0 near the horizon.
    /// </summary>
    public static float LowSunFactor(float elevationDegrees)
    {
        float deg = Math.Clamp(elevationDegrees, 0.25f, 90.0f);
        if (deg >= LowSunStartElevationDeg)
        {
            return 0.0f;
        }

        // Physical Beer-Lambert-inspired Rayleigh attenuation excess over the 24 deg threshold,
        // multiplied by a smooth C1 gate so the curve departs gently at 24 deg.
        float m = OpticalAirMass(deg);
        float mStart = OpticalAirMass(LowSunStartElevationDeg);
        float excess = Math.Max(0.0f, m - mStart);
        float atten = 1.0f - MathF.Exp(-0.205f * excess);
        float u = Math.Clamp((LowSunStartElevationDeg - deg) / 10.0f, 0.0f, 1.0f);
        float gate = u * u * (3.0f - 2.0f * u);
        return Math.Clamp(atten * gate, 0.0f, 1.0f);
    }

    /// <summary>
    /// Smooth twilight-to-night factor in [0, 1]: 0.0 for solar elevations &gt;= 0.25 deg,
    /// rising smoothly through civil/nautical twilight to 1.0 at &lt;= -5.5 deg.
    /// </summary>
    public static float NightFactor(float elevationDegrees)
    {
        if (elevationDegrees >= 0.25f)
        {
            return 0.0f;
        }

        float t = Math.Clamp((0.25f - elevationDegrees) / 5.75f, 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    }

    /// <summary>
    /// Smooth, monotonic 1944 wartime blackout window-lighting factor in [0, 1]:
    /// strictly 0.0 for solar elevations &gt;= +3.0 deg (preserving 100% daytime pixel invariance),
    /// ramping smoothly with C1 smoothstep down to 1.0 at &lt;= -5.0 deg.
    /// </summary>
    public static float ComputeBlackoutLightFactor(float sunElevationDegrees)
    {
        if (float.IsNaN(sunElevationDegrees) || sunElevationDegrees >= BlackoutStartElevationDeg)
        {
            return 0.0f;
        }

        if (sunElevationDegrees <= BlackoutFullElevationDeg)
        {
            return 1.0f;
        }

        float t = (BlackoutStartElevationDeg - sunElevationDegrees)
            / (BlackoutStartElevationDeg - BlackoutFullElevationDeg);
        t = Math.Clamp(t, 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    }

    /// <summary>
    /// Directional light pitch in degrees: matches solar elevation above 0.25 deg, then
    /// holds slightly above the horizon across dusk before rising smoothly to an elevated
    /// moon angle (~24 deg) in night mode so moonlit terrain and trees cast natural shadows.
    /// </summary>
    public static float DirectionalLightElevationDegrees(float sunElevationDegrees)
    {
        if (sunElevationDegrees >= 0.25f)
        {
            return Math.Clamp(sunElevationDegrees, 0.25f, 90.0f);
        }

        float night = NightFactor(sunElevationDegrees);
        return 0.5f + 23.5f * night;
    }

    /// <summary>Evaluates all coupled sky, sun, fog and reflection colours at <paramref name="elevationDegrees"/>.</summary>
    public static SkyAtmosphereState Evaluate(float elevationDegrees)
    {
        if (elevationDegrees < 0.25f)
        {
            SkyAtmosphereState anchor = EvaluateAboveHorizon(0.25f);
            float night = NightFactor(elevationDegrees);
            float colorStage = MathF.Pow(night, 0.62f);
            float lightStage = MathF.Pow(night, 0.68f);
            float moonPitch = DirectionalLightElevationDegrees(elevationDegrees);
            const float defaultNightMoonIllum = 0.85f;

            return new SkyAtmosphereState(
                SunElevationDegrees: Math.Clamp(elevationDegrees, -90.0f, 0.25f),
                OpticalAirMass: anchor.OpticalAirMass,
                LowSunFactor: anchor.LowSunFactor,
                DirectionalLightColor: Rgb.Lerp(anchor.DirectionalLightColor, NightLightColor, lightStage),
                DirectionalLightEnergy: anchor.DirectionalLightEnergy + (NightLightEnergy - anchor.DirectionalLightEnergy) * lightStage,
                SunDiscColor: Rgb.Lerp(anchor.SunDiscColor, NightMoonDisc, lightStage),
                SkyTopColor: Rgb.Lerp(anchor.SkyTopColor, NightSkyTop, colorStage),
                SkyHorizonColor: Rgb.Lerp(anchor.SkyHorizonColor, NightSkyHorizon, colorStage),
                SkySolarHorizonColor: Rgb.Lerp(anchor.SkySolarHorizonColor, NightSolarHorizon, night),
                SkyAntiSolarHorizonColor: Rgb.Lerp(anchor.SkyAntiSolarHorizonColor, NightAntiSolarHorizon, colorStage),
                GroundBottomColor: Rgb.Lerp(anchor.GroundBottomColor, NightGroundBottom, colorStage),
                GroundHorizonColor: Rgb.Lerp(anchor.GroundHorizonColor, NightGroundHorizon, colorStage),
                FogLightColor: Rgb.Lerp(anchor.FogLightColor, NightFogColor, colorStage),
                CloudTint: Rgb.Lerp(anchor.CloudTint, NightCloudTint, colorStage),
                AmbientSkyContribution: anchor.AmbientSkyContribution + (NightAmbientContribution - anchor.AmbientSkyContribution) * night,
                SunGlowStrength: anchor.SunGlowStrength * (1.0f - night),
                NightFactor: night,
                MoonElevationDegrees: moonPitch,
                MoonIllumination: defaultNightMoonIllum,
                MoonGlowStrength: night * defaultNightMoonIllum);
        }

        return EvaluateAboveHorizon(elevationDegrees);
    }

    /// <summary>
    /// Evaluates coupled sky, sun, moon, fog and cloud colours from a full
    /// <see cref="CelestialBodyState"/> ephemeris evaluation.
    /// </summary>
    public static SkyAtmosphereState Evaluate(in CelestialBodyState celestial)
    {
        SkyAtmosphereState baseState = Evaluate((float)celestial.SolarElevationDeg);
        float moonEl = (float)celestial.LunarElevationDeg;
        float moonIllum = Math.Clamp((float)celestial.LunarIllumination, 0.0f, 1.0f);
        float moonVis = moonEl > -2.0f ? 1.0f : 0.0f;
        return baseState with
        {
            MoonElevationDegrees = moonEl,
            MoonIllumination = moonIllum,
            MoonGlowStrength = baseState.NightFactor * moonIllum * moonVis,
        };
    }

    /// <summary>
    /// Evaluates coupled sky, sun, moon, fog and cloud colours from a full
    /// <see cref="CelestialBodyState"/> modulated by local <see cref="WeatherVisualParams"/>.
    /// </summary>
    public static SkyAtmosphereState Evaluate(
        in CelestialBodyState celestial,
        in WeatherVisualParams weather)
    {
        SkyAtmosphereState baseState = Evaluate(in celestial);
        return ApplyWeather(baseState, in weather);
    }

    /// <summary>
    /// Evaluates coupled sky, sun, fog and cloud colours at <paramref name="elevationDegrees"/>
    /// modulated by local regional/weather parameters (<paramref name="weather"/>).
    /// Returns the clear baseline bit-identically when <see cref="WeatherVisualParams.IsClearCalmBaseline"/>.
    /// </summary>
    public static SkyAtmosphereState Evaluate(
        float elevationDegrees,
        in WeatherVisualParams weather)
    {
        SkyAtmosphereState baseState = Evaluate(elevationDegrees);
        return ApplyWeather(baseState, in weather);
    }

    /// <summary>
    /// Modulates an evaluated clear-sky <see cref="SkyAtmosphereState"/> for overcast
    /// cloud decks, low-visibility fog banks, snowstorm whiteout, and lightning flashes.
    /// </summary>
    public static SkyAtmosphereState ApplyWeather(
        SkyAtmosphereState baseState,
        in WeatherVisualParams weather)
    {
        if (weather.IsClearCalmBaseline)
        {
            return baseState;
        }

        float overcast = Math.Clamp((float)weather.OvercastFactor, 0.0f, 1.0f);
        float fogBank = Math.Clamp((float)weather.LowFogBankOpacity, 0.0f, 1.0f);
        float whiteout = Math.Clamp((float)weather.SnowWhiteoutFactor, 0.0f, 1.0f);
        float flash = Math.Clamp((float)weather.LightningFlash, 0.0f, 1.0f);
        float dayLum = Math.Clamp(
            (baseState.DirectionalLightEnergy - 0.15f) / (MiddayLightEnergy - 0.15f),
            0.12f,
            1.0f);

        static Rgb Scale(Rgb c, float s) => new(c.R * s, c.G * s, c.B * s);
        static Rgb AddScaled(Rgb c, Rgb add, float s) =>
            new(Math.Clamp(c.R + add.R * s, 0.0f, 2.0f),
                Math.Clamp(c.G + add.G * s, 0.0f, 2.0f),
                Math.Clamp(c.B + add.B * s, 0.0f, 2.0f));

        Rgb stormTop = Scale(new Rgb(0.26f, 0.30f, 0.36f), dayLum);
        Rgb stormHorizon = Scale(new Rgb(0.39f, 0.43f, 0.48f), dayLum);
        Rgb stormFog = Scale(new Rgb(0.41f, 0.45f, 0.50f), dayLum);
        Rgb stormGroundHor = Scale(new Rgb(0.34f, 0.37f, 0.42f), dayLum);
        Rgb stormCloud = Scale(new Rgb(0.76f, 0.79f, 0.84f), 0.45f + 0.55f * dayLum);

        Rgb snowTop = Scale(new Rgb(0.60f, 0.65f, 0.72f), dayLum);
        Rgb snowHorizon = Scale(new Rgb(0.74f, 0.78f, 0.83f), dayLum);
        Rgb snowFog = Scale(new Rgb(0.76f, 0.80f, 0.85f), dayLum);
        Rgb snowGroundHor = Scale(new Rgb(0.66f, 0.70f, 0.76f), dayLum);
        Rgb snowCloud = Scale(new Rgb(0.88f, 0.90f, 0.94f), 0.50f + 0.50f * dayLum);

        Rgb targetTop = Rgb.Lerp(stormTop, snowTop, whiteout);
        Rgb targetHorizon = Rgb.Lerp(stormHorizon, snowHorizon, whiteout);
        Rgb targetFog = Rgb.Lerp(stormFog, snowFog, whiteout);
        Rgb targetGroundHor = Rgb.Lerp(stormGroundHor, snowGroundHor, whiteout);
        Rgb targetCloud = Rgb.Lerp(stormCloud, snowCloud, whiteout);

        // Fog bank without heavy cloud cover blends toward pale mist tinted by the sun's horizon.
        Rgb mistColor = Rgb.Lerp(
            Scale(new Rgb(0.63f, 0.68f, 0.74f), dayLum),
            baseState.FogLightColor,
            0.35f);

        // Spec 0028: Decouple the upper Rayleigh blue sky dome from OvercastFactor so true
        // 3D volumetric clouds render in front of a physical blue sky vault — gaps between
        // broken clouds always show blue sky, and climbing above cloud tops reveals an
        // unobstructed deep-blue dome. Only genuine dense snow whiteout or surface fog banks
        // subtly veil the upper sky, while the low horizon matches sub-cloud fog cleanly.
        float topTintMix = MathF.Max(whiteout * 0.45f, fogBank * 0.18f);
        float horTintMix = MathF.Max(overcast * 0.22f, MathF.Max(fogBank * 0.82f, whiteout * 0.85f));
        float fogTintMix = MathF.Max(overcast * 0.38f, MathF.Max(fogBank * 0.82f, whiteout * 0.86f));
        Rgb fogTarget = Rgb.Lerp(mistColor, targetFog, overcast);
        Rgb horTarget = Rgb.Lerp(mistColor, targetHorizon, MathF.Max(overcast * 0.72f, whiteout));

        Rgb skyTop = Rgb.Lerp(baseState.SkyTopColor, targetTop, topTintMix);
        Rgb skyHorizon = Rgb.Lerp(baseState.SkyHorizonColor, horTarget, horTintMix);
        Rgb solarHor = Rgb.Lerp(baseState.SkySolarHorizonColor, horTarget, horTintMix);
        Rgb antiSolarHor = Rgb.Lerp(baseState.SkyAntiSolarHorizonColor, horTarget, horTintMix);
        Rgb groundHor = Rgb.Lerp(baseState.GroundHorizonColor, targetGroundHor, fogTintMix);
        Rgb fogColor = Rgb.Lerp(baseState.FogLightColor, fogTarget, fogTintMix);
        Rgb cloudTint = Rgb.Lerp(baseState.CloudTint, targetCloud, overcast * 0.88f);

        Rgb lightningTint = new(0.82f, 0.90f, 1.00f);
        if (flash > 1e-4f)
        {
            skyTop = AddScaled(skyTop, lightningTint, flash * 0.28f);
            skyHorizon = AddScaled(skyHorizon, lightningTint, flash * 0.34f);
            solarHor = AddScaled(solarHor, lightningTint, flash * 0.34f);
            antiSolarHor = AddScaled(antiSolarHor, lightningTint, flash * 0.34f);
            fogColor = AddScaled(fogColor, lightningTint, flash * 0.16f);
            cloudTint = AddScaled(cloudTint, lightningTint, flash * 0.42f);
        }

        Rgb overcastLightTint = new(0.86f, 0.90f, 0.96f);
        Rgb lightColor = Rgb.Lerp(baseState.DirectionalLightColor, overcastLightTint, overcast * 0.50f);
        lightColor = Rgb.Lerp(lightColor, lightningTint, flash * 0.65f);
        float lightEnergy = Math.Max(
            0.05f,
            baseState.DirectionalLightEnergy * (float)weather.SunDimmingFactor + flash * FlashEnergy);

        Rgb sunDisc = Rgb.Lerp(baseState.SunDiscColor, overcastLightTint, overcast * 0.55f);
        float ambient = Math.Clamp(
            baseState.AmbientSkyContribution + (0.94f - baseState.AmbientSkyContribution) * overcast * 0.75f,
            0.0f,
            1.0f);
        float sunGlow = baseState.SunGlowStrength * (1.0f - overcast * 0.85f);
        float skyOvercast = Math.Clamp(MathF.Max(overcast, fogBank * 0.45f), 0.0f, 1.0f);

        return baseState with
        {
            DirectionalLightColor = lightColor,
            DirectionalLightEnergy = lightEnergy,
            SunDiscColor = sunDisc,
            SkyTopColor = skyTop,
            SkyHorizonColor = skyHorizon,
            SkySolarHorizonColor = solarHor,
            SkyAntiSolarHorizonColor = antiSolarHor,
            GroundHorizonColor = groundHor,
            FogLightColor = fogColor,
            CloudTint = cloudTint,
            AmbientSkyContribution = ambient,
            SunGlowStrength = sunGlow,
            OvercastFactor = skyOvercast,
            LightningFlash = flash,
        };
    }

    private static SkyAtmosphereState EvaluateAboveHorizon(float elevationDegrees)
    {
        float deg = Math.Clamp(elevationDegrees, 0.25f, 90.0f);
        float airMass = OpticalAirMass(deg);
        float lowSun = LowSunFactor(deg);

        if (lowSun <= 0.0f)
        {
            return new SkyAtmosphereState(
                SunElevationDegrees: deg,
                OpticalAirMass: airMass,
                LowSunFactor: 0.0f,
                DirectionalLightColor: MiddayLightColor,
                DirectionalLightEnergy: MiddayLightEnergy,
                SunDiscColor: MiddaySunDisc,
                SkyTopColor: MiddaySkyTop,
                SkyHorizonColor: MiddaySkyHorizon,
                SkySolarHorizonColor: MiddaySkyHorizon,
                SkyAntiSolarHorizonColor: MiddaySkyHorizon,
                GroundBottomColor: MiddayGroundBottom,
                GroundHorizonColor: MiddayGroundHorizon,
                FogLightColor: MiddayFogColor,
                CloudTint: MiddayCloudTint,
                AmbientSkyContribution: MiddayAmbientContribution,
                SunGlowStrength: 0.0f);
        }

        // Subtle mid-golden intermediate colour (~8-12 deg) before deepening to burnt-orange
        // right at the horizon (< 5 deg), avoiding muddy midtones.
        float goldenStage = MathF.Pow(lowSun, 0.85f);
        float deepStage = MathF.Pow(lowSun, 1.45f);

        Rgb lightColor = Rgb.Lerp(MiddayLightColor, HorizonLightColor, goldenStage);
        float lightEnergy = MiddayLightEnergy + (HorizonLightEnergy - MiddayLightEnergy) * deepStage;
        Rgb sunDisc = Rgb.Lerp(MiddaySunDisc, HorizonSunDisc, goldenStage);

        Rgb skyTop = Rgb.Lerp(MiddaySkyTop, HorizonSkyTop, goldenStage);
        Rgb skyHorizon = Rgb.Lerp(MiddaySkyHorizon, HorizonSkyHorizon, goldenStage);
        Rgb solarHorizon = Rgb.Lerp(MiddaySkyHorizon, HorizonSolarHorizon, MathF.Pow(lowSun, 0.78f));
        Rgb antiSolarHorizon = Rgb.Lerp(MiddaySkyHorizon, HorizonAntiSolarHorizon, goldenStage);

        Rgb groundBottom = Rgb.Lerp(MiddayGroundBottom, HorizonGroundBottom, goldenStage);
        Rgb groundHorizon = Rgb.Lerp(MiddayGroundHorizon, HorizonGroundHorizon, goldenStage);
        Rgb fogColor = Rgb.Lerp(MiddayFogColor, HorizonFogColor, goldenStage);
        Rgb cloudTint = Rgb.Lerp(MiddayCloudTint, HorizonCloudTint, goldenStage);

        // Keep ambient skylight softly balanced so shadow sides pick up the warm/cool sky
        // dome without crushing dark cockpit/camo details.
        float ambient = MiddayAmbientContribution + 0.12f * lowSun;
        float glow = lowSun;

        return new SkyAtmosphereState(
            SunElevationDegrees: deg,
            OpticalAirMass: airMass,
            LowSunFactor: lowSun,
            DirectionalLightColor: lightColor,
            DirectionalLightEnergy: lightEnergy,
            SunDiscColor: sunDisc,
            SkyTopColor: skyTop,
            SkyHorizonColor: skyHorizon,
            SkySolarHorizonColor: solarHorizon,
            SkyAntiSolarHorizonColor: antiSolarHorizon,
            GroundBottomColor: groundBottom,
            GroundHorizonColor: groundHorizon,
            FogLightColor: fogColor,
            CloudTint: cloudTint,
            AmbientSkyContribution: ambient,
            SunGlowStrength: glow);
    }

    /// <summary>
    /// Indirect ambient shadow-fill energy for outdoor terrain, structures, and trees
    /// when GI/SSIL is off (ADR-0025 / Spec 0043). Prevents black-crushed shadow faces in
    /// daylight while tapering cleanly under overcast skies and at night.
    /// </summary>
    public static float ComputeAmbientLightEnergy(in SkyAtmosphereState state)
    {
        if (state.Physical)
        {
            return 1.0f; // the sky's own light, neither strengthened nor tinted
        }

        float dayFill = 1.36f - 0.24f * Math.Clamp(state.OvercastFactor, 0.0f, 1.0f);
        float night = Math.Clamp(state.NightFactor, 0.0f, 1.0f);
        return dayFill + (1.00f - dayFill) * night;
    }

    /// <summary>
    /// Cool sky-dome ambient tint (ADR-0025 / Spec 0043) so shadows take atmospheric blue-grey
    /// skylight rather than Godot's default pure-black fallback colour.
    /// </summary>
    public static Rgb ComputeAmbientLightColor(in SkyAtmosphereState state) =>
        Rgb.Lerp(state.FogLightColor, state.SkyTopColor, 0.28f);
}
