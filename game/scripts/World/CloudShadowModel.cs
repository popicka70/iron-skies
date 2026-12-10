using System;

namespace IronSkies.Game.World;

/// <summary>
/// Pure, engine-free, deterministic, zero-allocation model computing sun-projected,
/// wind-drifted cumulus cloud-shadow shader parameters shared by continental/regional
/// terrain (<c>terrain_common.gdshaderinc</c>) and open-sea water
/// (<c>water_plane.gdshader</c>) across both flat-theatre ENU and <c>--globe</c> modes.
/// </summary>
public static class CloudShadowModel
{
    /// <summary>Total cloud coverage at or below which cloud shadows stay strictly inactive.</summary>
    public const float MinCloudCoverage = 0.05f;

    /// <summary>Solar elevation (degrees) at or below which cloud shadows stay strictly inactive (twilight/night).</summary>
    public const float MinSunElevationDeg = 2.0f;

    /// <summary>Lower bound on effective elevation used for horizontal sun-projection shift so low sun never blows up.</summary>
    public const float MinProjectionElevationDeg = 8.0f;

    /// <summary>Hard horizontal cap (metres) on cloud-base sun-projection offset.</summary>
    public const float MaxProjectionShiftMeters = 12_000.0f;

    /// <summary>Fallback cloud-base altitude (metres MSL) when coverage is active but no layer base is supplied.</summary>
    public const float DefaultCloudBaseMeters = 1_500.0f;

    /// <summary>Minimum clamped cloud-base altitude (metres MSL).</summary>
    public const float MinCloudBaseMeters = 150.0f;

    /// <summary>Maximum clamped cloud-base altitude (metres MSL).</summary>
    public const float MaxCloudBaseMeters = 12_000.0f;

    /// <summary>Ratio of cloud-deck advection speed to surface wind speed.</summary>
    public const float CloudDriftSpeedFactor = 1.25f;

    /// <summary>
    /// Exact world-space tiling period (metres) of the procedural shader noise field
    /// (<c>128 * 6,400 m = 819.2 km</c>). Wrapping horizontal offsets in double precision
    /// modulo this period preserves sub-millimetre float32 stability across floating-origin
    /// rebases and arbitrarily long sorties with zero visible seams.
    /// </summary>
    public const double WrapPeriodMeters = 819_200.0;

    /// <summary>
    /// Evaluated per-frame cloud-shadow shading parameters. Immutable value type with zero heap allocations.
    /// </summary>
    public readonly record struct CloudShadowParams(
        bool Active,
        float Strength,
        float Coverage,
        float Softness,
        float OffsetX,
        float OffsetZ,
        float ProjectionShiftX,
        float ProjectionShiftZ,
        float WindDriftX,
        float WindDriftZ);

    /// <summary>
    /// Computes deterministic cloud-shadow shader uniforms from live weather and solar state.
    /// Strictly returns <c>default</c> (<see cref="CloudShadowParams.Active"/> == <c>false</c>,
    /// <see cref="CloudShadowParams.Strength"/> == <c>0.0f</c>) when any input is non-finite,
    /// <paramref name="cloudCoverage"/> &lt;= 0.05, or <paramref name="sunElevationDeg"/> &lt;= 2.0 deg,
    /// guaranteeing 100% bit-identical clear-sky and night renders with zero extra shader ALU.
    /// </summary>
    /// <param name="cloudCoverage">Local total cloud coverage in [0, 1].</param>
    /// <param name="sunElevationDeg">Solar elevation angle above horizon in degrees.</param>
    /// <param name="sunDirX">World/local Godot X (+East) component pointing toward the sun.</param>
    /// <param name="sunDirY">World/local Godot Y (+Up) component pointing toward the sun.</param>
    /// <param name="sunDirZ">World/local Godot Z (+South / -North) component pointing toward the sun.</param>
    /// <param name="windSpeedMs">Surface wind speed in m/s.</param>
    /// <param name="windDirDeg">Meteorological wind "from" direction in degrees clockwise from North.</param>
    /// <param name="cloudBaseM">Cloud deck base altitude in metres MSL (falls back to 1,500 m if &lt;= 0).</param>
    /// <param name="elapsedTimeSec">Simulation elapsed time in seconds driving continuous wind advection.</param>
    /// <param name="renderOriginEastM">Current floating-origin Easting in metres (0 in unit tests / un-rebased origin).</param>
    /// <param name="renderOriginNorthM">Current floating-origin Northing in metres (0 in unit tests / un-rebased origin).</param>
    public static CloudShadowParams Compute(
        float cloudCoverage,
        float sunElevationDeg,
        float sunDirX,
        float sunDirY,
        float sunDirZ,
        float windSpeedMs,
        float windDirDeg,
        float cloudBaseM,
        double elapsedTimeSec,
        double renderOriginEastM = 0.0,
        double renderOriginNorthM = 0.0)
    {
        if (!float.IsFinite(cloudCoverage)
            || !float.IsFinite(sunElevationDeg)
            || !float.IsFinite(sunDirX)
            || !float.IsFinite(sunDirY)
            || !float.IsFinite(sunDirZ)
            || !float.IsFinite(windSpeedMs)
            || !float.IsFinite(windDirDeg)
            || !float.IsFinite(cloudBaseM)
            || !double.IsFinite(elapsedTimeSec)
            || !double.IsFinite(renderOriginEastM)
            || !double.IsFinite(renderOriginNorthM))
        {
            return default;
        }

        if (cloudCoverage <= MinCloudCoverage || sunElevationDeg <= MinSunElevationDeg)
        {
            return default;
        }

        float coverage = Math.Clamp(cloudCoverage, 0.0f, 1.0f);
        float sunElev = Math.Clamp(sunElevationDeg, 0.0f, 90.0f);
        float windSpeed = Math.Clamp(windSpeedMs, 0.0f, 60.0f);
        float safeCloudBase = cloudBaseM > 0.0f
            ? Math.Clamp(cloudBaseM, MinCloudBaseMeters, MaxCloudBaseMeters)
            : DefaultCloudBaseMeters;

        // Contrast rises smoothly from 0.05 into scattered/broken cumulus (0.30..0.70 peak)
        // and gracefully softens toward solid overcast (>= 0.88) where uniform deck already
        // suppresses direct sun contrast.
        float cumulusRise = SmoothStep(MinCloudCoverage, 0.38f, coverage);
        float overcastSoften = 1.0f - 0.74f * SmoothStep(0.66f, 0.96f, coverage);
        float sunElevFade = SmoothStep(MinSunElevationDeg, 18.0f, sunElev);
        float strength = Math.Clamp(cumulusRise * overcastSoften * sunElevFade, 0.0f, 1.0f);

        if (strength <= 0.001f)
        {
            return default;
        }

        // Penumbra softens gently at low sun angles, higher cloud decks, and solid overcast.
        float lowSunSoft = 1.0f - SmoothStep(4.0f, 25.0f, sunElev);
        float highBaseSoft = SmoothStep(1_500.0f, 5_000.0f, safeCloudBase);
        float overcastSoft = SmoothStep(0.68f, 0.96f, coverage);
        float softness = 0.16f + 0.05f * lowSunSoft + 0.03f * highBaseSoft + 0.08f * overcastSoft;

        // Sun-angle horizontal projection shift: trace from ground toward the sun up to cloudBaseM.
        // Clamped in elevation and total shift distance so grazing sun angles never diverge.
        float horizLen = MathF.Sqrt(sunDirX * sunDirX + sunDirZ * sunDirZ);
        float projShiftX = 0.0f;
        float projShiftZ = 0.0f;
        if (horizLen > 1e-4f)
        {
            float clampedElevRad = Math.Clamp(sunElev, MinProjectionElevationDeg, 89.5f) * (MathF.PI / 180.0f);
            float tanElev = MathF.Tan(clampedElevRad);
            float projDist = tanElev > 1e-4f
                ? Math.Clamp(safeCloudBase / tanElev, 0.0f, MaxProjectionShiftMeters)
                : MaxProjectionShiftMeters;
            float invHoriz = 1.0f / horizLen;
            projShiftX = sunDirX * invHoriz * projDist;
            projShiftZ = sunDirZ * invHoriz * projDist;
        }

        // Meteorological "from" direction -> Godot world XZ (+East, +South = -North) direction air moves to.
        double windRad = windDirDeg * (Math.PI / 180.0);
        double moveX = -Math.Sin(windRad);
        double moveZ = Math.Cos(windRad);
        double driftSpeed = windSpeed * (double)CloudDriftSpeedFactor;
        double rawDriftX = moveX * driftSpeed * elapsedTimeSec;
        double rawDriftZ = moveZ * driftSpeed * elapsedTimeSec;

        // Wrap drift and combined world-space shader offset modulo the exact shader noise period.
        // In shader: sample_coord = source_pos + cloud_shadow_offset
        //          = (east - originEast) + (originEast + projShiftX - windDriftX)
        //          = east + projShiftX - windDriftX  (mod WrapPeriodMeters).
        float windDriftX = (float)WrapPeriod(rawDriftX, WrapPeriodMeters);
        float windDriftZ = (float)WrapPeriod(rawDriftZ, WrapPeriodMeters);
        float offsetX = (float)WrapPeriod(renderOriginEastM + projShiftX - rawDriftX, WrapPeriodMeters);
        float offsetZ = (float)WrapPeriod(-renderOriginNorthM + projShiftZ - rawDriftZ, WrapPeriodMeters);

        return new CloudShadowParams(
            Active: true,
            Strength: strength,
            Coverage: coverage,
            Softness: softness,
            OffsetX: offsetX,
            OffsetZ: offsetZ,
            ProjectionShiftX: projShiftX,
            ProjectionShiftZ: projShiftZ,
            WindDriftX: windDriftX,
            WindDriftZ: windDriftZ);
    }

    private static double WrapPeriod(double value, double period)
    {
        double m = value % period;
        if (m < 0.0)
        {
            m += period;
        }
        // Guard against -0.0f or rounding right onto period.
        return m >= period || m == 0.0 ? 0.0 : m;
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
}
