using System;

namespace IronSkies.Game.World;

/// <summary>
/// Pure, engine-free, deterministic, zero-allocation model computing high-latitude
/// northern night Aurora Borealis shader parameters from observer geodetic latitude,
/// solar elevation, overcast attenuation, lunar illumination, and simulation time.
/// </summary>
public static class AuroraSkyModel
{
    /// <summary>
    /// Minimum WGS84 north latitude (degrees) below which aurora stays strictly inactive.
    /// Guarantees 100% bit-identical renders across Normandy (49°N), London (51°N),
    /// the Alps (46°N), and North Africa (31°N) with zero extra shader ALU.
    /// </summary>
    public const double MinLatitudeDeg = 55.0;

    /// <summary>
    /// Geomagnetic auroral oval peak latitude (degrees) where the northern latitude ramp
    /// reaches full strength (Arctic Circle / Trondheim–Narvik–Lapland–Iceland–Murmansk).
    /// </summary>
    public const double PeakOvalLatitudeDeg = 66.0;

    /// <summary>
    /// Solar elevation (degrees) at or above which aurora stays strictly inactive
    /// (daytime and bright civil twilight).
    /// </summary>
    public const float MaxSunElevationDeg = -4.0f;

    /// <summary>
    /// Solar elevation (degrees) at or below which night-sky darkness reaches full clarity
    /// for auroral emission.
    /// </summary>
    public const float FullDarkSunElevationDeg = -11.0f;

    /// <summary>
    /// Overcast weight in [0, 1] at or above which solid cloud decks fully block aurora.
    /// </summary>
    public const float MaxOvercastWeight = 0.85f;

    /// <summary>
    /// Minimum effective strength threshold below which aurora snaps cleanly to inactive
    /// so the sky shader takes the zero-ALU early-out branch.
    /// </summary>
    public const float MinActiveStrength = 0.001f;

    /// <summary>
    /// Maximum lunar glare attenuation factor applied at full moon (illumination == 1.0).
    /// Bright moonlight softens auroral contrast gently without extinguishing high-latitude
    /// displays.
    /// </summary>
    public const float MaxMoonAttenuation = 0.28f;

    /// <summary>
    /// Exact periodic wrap duration (seconds) for shader time (<c>200 * pi</c> s ≈ 628.32 s).
    /// Keeps float32 precision high across arbitrarily long sorties while remaining seamlessly
    /// periodic for shader frequencies that are integer multiples of 0.01 rad/s.
    /// </summary>
    public const double TimeWrapPeriodSec = 200.0 * Math.PI;

    /// <summary>
    /// Evaluated per-frame aurora uniforms. Immutable value type with zero heap allocations.
    /// </summary>
    public readonly record struct AuroraSkyParams(
        bool Active,
        float Strength,
        float OvalFactor,
        float MoonGlare,
        float TimeSec);

    private static AuroraSkyParams s_current;

    /// <summary>
    /// Latest published aurora shader parameters (reset to inactive by
    /// <see cref="SkyAtmosphereApplier.ResetToMidday"/>).
    /// </summary>
    public static AuroraSkyParams Current
    {
        get => s_current;
        set => s_current = value;
    }

    /// <summary>
    /// Computes deterministic Aurora Borealis shader parameters from live observer latitude,
    /// solar elevation, overcast cloud cover, lunar illumination, and elapsed time.
    /// Strictly returns <c>default</c> (<see cref="AuroraSkyParams.Active"/> == <c>false</c>,
    /// <see cref="AuroraSkyParams.Strength"/> == <c>0.0f</c>) whenever any input is non-finite,
    /// <paramref name="latitudeDeg"/> &lt; 55.0, <paramref name="sunElevationDeg"/> &gt;= -4.0,
    /// or <paramref name="overcastWeight"/> &gt;= 0.85.
    /// </summary>
    /// <param name="latitudeDeg">Observer WGS84 geodetic latitude in degrees North.</param>
    /// <param name="sunElevationDeg">Solar elevation angle above horizon in degrees.</param>
    /// <param name="overcastWeight">Local overcast cloud attenuation in [0, 1].</param>
    /// <param name="moonIllumination">Lunar illuminated fraction in [0, 1].</param>
    /// <param name="elapsedTimeSec">Simulation elapsed time in seconds.</param>
    public static AuroraSkyParams Compute(
        double latitudeDeg,
        float sunElevationDeg,
        float overcastWeight,
        float moonIllumination,
        double elapsedTimeSec)
    {
        if (!double.IsFinite(latitudeDeg)
            || !float.IsFinite(sunElevationDeg)
            || !float.IsFinite(overcastWeight)
            || !float.IsFinite(moonIllumination)
            || !double.IsFinite(elapsedTimeSec))
        {
            return default;
        }

        if (latitudeDeg < MinLatitudeDeg
            || sunElevationDeg >= MaxSunElevationDeg
            || overcastWeight >= MaxOvercastWeight)
        {
            return default;
        }

        // Smooth C1 geomagnetic oval ramp across 55 deg N -> 66 deg N:
        // subtle over Scotland/Southern Norway/Helsinki, vivid over Trondheim/Narvik/Lapland/Iceland.
        float ovalFactor = SmoothStepDouble(MinLatitudeDeg, PeakOvalLatitudeDeg, latitudeDeg);
        if (ovalFactor <= 0.0f)
        {
            return default;
        }

        // Smooth C1 darkness ramp from -4 deg (end of bright twilight) to -11 deg (deep night).
        float darkness = SmoothStepDescending(MaxSunElevationDeg, FullDarkSunElevationDeg, sunElevationDeg);

        // Smooth overcast transmission: clear sky = 1.0, solid overcast (>= 0.85) = 0.0.
        float clampedOvercast = Math.Clamp(overcastWeight, 0.0f, 1.0f);
        float clearSky = 1.0f - SmoothStep(0.05f, MaxOvercastWeight, clampedOvercast);

        // Gentle attenuation under bright full-moon glare.
        float clampedMoon = Math.Clamp(moonIllumination, 0.0f, 1.0f);
        float moonTransmission = 1.0f - MaxMoonAttenuation * clampedMoon;

        float strength = Math.Clamp(ovalFactor * darkness * clearSky * moonTransmission, 0.0f, 1.0f);
        if (strength <= MinActiveStrength)
        {
            return default;
        }

        float wrappedTime = (float)WrapPeriod(elapsedTimeSec, TimeWrapPeriodSec);

        return new AuroraSkyParams(
            Active: true,
            Strength: strength,
            OvalFactor: ovalFactor,
            MoonGlare: clampedMoon,
            TimeSec: wrappedTime);
    }

    private static float SmoothStep(float edge0, float edge1, float x)
    {
        if (edge1 <= edge0)
        {
            return x >= edge1 ? 1.0f : 0.0f;
        }

        float t = Math.Clamp((x - edge0) / (edge1 - edge0), 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    }

    private static float SmoothStepDescending(float startHigh, float fullLow, float x)
    {
        if (x >= startHigh)
        {
            return 0.0f;
        }

        if (x <= fullLow)
        {
            return 1.0f;
        }

        float t = Math.Clamp((startHigh - x) / (startHigh - fullLow), 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    }

    private static float SmoothStepDouble(double edge0, double edge1, double x)
    {
        if (x <= edge0)
        {
            return 0.0f;
        }

        if (x >= edge1)
        {
            return 1.0f;
        }

        double t = Math.Clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0);
        return (float)(t * t * (3.0 - 2.0 * t));
    }

    private static double WrapPeriod(double value, double period)
    {
        double m = value % period;
        if (m < 0.0)
        {
            m += period;
        }

        return m >= period || m == 0.0 ? 0.0 : m;
    }
}
