using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>Rain or snow at a point.</summary>
/// <param name="RateMmH">Amount of water in millimetres per hour.</param>
/// <param name="SnowShare">1 above the melting level, 0 a little below it.</param>
/// <param name="BaseM">Height above the sea of the cloud that it falls from.</param>
/// <param name="Hail">1 in the hail shaft of a storm, 0 outside.</param>
public readonly record struct Precipitation(double RateMmH, double SnowShare, double BaseM, double Hail = 0.0)
{
    /// <summary>Strength from 0 to 1 as in weather files: 0.5 is steady rain of 2 mm per hour.</summary>
    public double Intensity => RateMmH <= 0.01
        ? 0.0 : DeterministicMath.Min(1.0, 0.5 * DeterministicMath.Pow(0.5 * RateMmH, 0.4));

    /// <summary>
    /// Extinction of light (1/m), after the relations of ITU-R P.1814: rain 1.076·R^⅔, wet snow
    /// 3.79·R^0.72 and dry snow 5.50·R^1.38 decibel per kilometre.
    /// </summary>
    public double ExtinctionPerM
    {
        get
        {
            if (RateMmH <= 0.0)
            {
                return 0.0;
            }

            double rain = 1.076 * DeterministicMath.Pow(RateMmH, 2.0 / 3.0);
            double snow = DeterministicMath.Min(
                3.79 * DeterministicMath.Pow(RateMmH, 0.72), 5.50 * DeterministicMath.Pow(RateMmH, 1.38));
            return DeterministicMath.Lerp(rain, snow, SnowShare) / DecibelPerNeper / 1_000.0;
        }
    }

    private const double DecibelPerNeper = 4.342944819;
}

/// <summary>What leaves the clouds above a place.</summary>
/// <param name="RateMmH">Millimetres of water per hour at the cloud base.</param>
/// <param name="BaseM">Height of that base above the sea.</param>
/// <param name="Steady">1 below a layer, where rain falls evenly; 0 below heaps and storms.</param>
/// <param name="Hail">1 in the core of a strong storm, before the stones melt.</param>
public readonly record struct RainFall(double RateMmH, double BaseM, double Steady, double Hail);

/// <summary>
/// Rain and snow below the clouds of the shared model (spec 0086), so that a shower stands where the
/// picture shows its cloud. How much a cloud type rains comes from the catalogue, how strong the weather
/// is from the preset.
/// </summary>
public sealed partial class CloudFieldModel
{
    /// <summary>
    /// What dry air below a cloud takes from the rain on each metre of its fall, in mm per hour. An estimate:
    /// drizzle from 600 m does not reach the ground, a shower does. The same number stands in
    /// <c>volumetric_clouds_rain.glslinc</c>.
    /// </summary>
    public const double EvaporationPerM = 0.0002;

    /// <summary>Snow melts over this height below the freezing level.</summary>
    public const double MeltingDepthM = 300.0;

    // Estimates: hail falls in the middle of storms with heavy rain, and small stones melt when they fall
    // through 3 to 4.5 km of warm air.
    private const double HailFromMmH = 8.0, HailFullMmH = 13.0, HailMeltsFromM = 3_000.0, HailMeltedM = 4_500.0;

    private const double RainCloudBaseM = 3_500.0;
    private const double RainTypeMmH = 2.0; // a type that can reach this rate is a rain cloud

    /// <summary>Rain at the base of the clouds above a place. False when nothing falls there.</summary>
    public bool TryRain(double eastM, double northM, double timeSec, out double rateMmH, out double baseM)
    {
        bool falls = TryRain(eastM, northM, timeSec, out RainFall rain);
        (rateMmH, baseM) = (rain.RateMmH, rain.BaseM);
        return falls;
    }

    /// <summary>The same with the kind of rain.</summary>
    public bool TryRain(double eastM, double northM, double timeSec, out RainFall rain)
    {
        rain = default;
        if (!TryLocate(eastM, northM, timeSec, out Tile tile, out Place at))
        {
            return false;
        }

        for (int slot = 0; slot < Slots; slot++)
        {
            if (tile.RainMmH[slot] <= 0.0
                || !TryShape(tile, slot, in at, double.MinValue, double.MaxValue, 0.0, out LayerShape s) || s.RainMmH <= 0.0)
            {
                continue;
            }

            // A sheet rains nearly everywhere, a heap only when it has grown.
            double inside = s.Inside / s.Reach;
            double rate = s.RainMmH * (s.Reach > 1.0 ? SmoothStep(0.25, 0.65, inside) : SmoothStep(0.0, 0.35, inside));
            rain = rate > rain.RateMmH ? new RainFall(rate, s.BaseM, s.Reach > 1.0 ? 0.0 : 1.0, 0.0) : rain;
        }

        for (int i = 0; i < tile.StormCount; i++)
        {
            StormCell cell = At(in tile.Storms[i], at.TimeSec);
            double inside = 1.0 - DistanceSquared(in at, cell.RainEastM, cell.RainNorthM) / (cell.RainRadiusM * cell.RainRadiusM);
            double rate = inside > 0.0 ? cell.RainRateMmH * cell.Strength * SmoothStep(0.0, 0.8, inside) : 0.0;
            double hail = SmoothStep(0.55, 0.8, inside) * SmoothStep(HailFromMmH, HailFullMmH, rate);
            rain = rate > rain.RateMmH ? new RainFall(rate, cell.BaseM, 0.0, hail) : rain;
        }

        return rain.RateMmH > 0.0;
    }

    /// <summary>What falls at a point: less further below the cloud, snow above the melting level.</summary>
    /// <param name="leanEast">How far the cloud is ahead of its rain per metre of fall, as in the picture.</param>
    public Precipitation PrecipitationAt(
        Vec3 gridPoint, double freezingLevelM, double timeSec, double leanEast = 0.0, double leanNorth = 0.0)
    {
        bool above = TryRain(gridPoint.X, gridPoint.Y, timeSec, out RainFall rain);
        double baseM = rain.BaseM;
        if (!above
            && (leanEast == 0.0 && leanNorth == 0.0
                || !TrySurroundingBase(gridPoint, timeSec, out baseM)))
        {
            return default;
        }

        double below = baseM - gridPoint.Z;
        if (below > 0.0 && (leanEast != 0.0 || leanNorth != 0.0)
            && !TryRain(gridPoint.X + leanEast * below, gridPoint.Y + leanNorth * below, timeSec, out rain))
        {
            return default;
        }

        double rate = rain.RateMmH;
        rate = below >= 0.0
            ? rate - EvaporationPerM * below
            : rate * DeterministicMath.Max(0.0, 1.0 + below / RainDepthInCloudM); // it forms in the lower part
        return rate <= 0.0
            ? default
            : new Precipitation(
                rate,
                DeterministicMath.Clamp((gridPoint.Z - freezingLevelM + MeltingDepthM) / MeltingDepthM, 0.0, 1.0), baseM,
                rain.Hail * (1.0 - SmoothStep(HailMeltsFromM, HailMeltedM, freezingLevelM - gridPoint.Z)));
    }

    /// <summary>
    /// Optical depth of the rain and snow below the clouds between two points, for eyes that must not see
    /// more than the player. The lean of a shaft in the wind, some hundred metres, is left out. Stops at
    /// <paramref name="stopAt"/> like <see cref="OpticalDepth"/>.
    /// </summary>
    public double RainOpticalDepth(Vec3 a, Vec3 b, WeatherPreset preset, double timeSec, double stopAt)
    {
        ArgumentNullException.ThrowIfNull(preset);
        Vec3 d = b - a;
        double length = d.Length;
        if (!HasClouds || !(length > 0.0) || !double.IsFinite(length) || DeterministicMath.Min(a.Z, b.Z) > RainCloudBaseM)
        {
            return 0.0;
        }

        int steps = 1 + (int)DeterministicMath.Min(length / RainLineStepM, RainLineSteps - 1.0);
        double depth = 0.0;
        double freezingLevelM = double.NaN;
        for (int i = 0; i < steps && depth < stopAt; i++)
        {
            Vec3 at = a + d * ((i + 0.5) / steps);
            if (!TryRain(at.X, at.Y, timeSec, out RainFall rain) || at.Z >= rain.BaseM)
            {
                continue; // inside the cloud its drops hide much more than its rain
            }

            if (double.IsNaN(freezingLevelM))
            {
                _toGeodetic(at.X, at.Y, out double lat, out double lon);
                freezingLevelM = preset.SampleAt(lat, lon, at.Z, timeSec).FreezingLevelMslM;
            }

            depth += PrecipitationAt(at, freezingLevelM, timeSec).ExtinctionPerM * length / steps;
        }

        return depth;
    }

    private const double RainLineStepM = 500.0;
    private const int RainLineSteps = 48;

    // Height of the lowest cloud that can rain near a place without rain.
    private bool TrySurroundingBase(Vec3 gridPoint, double timeSec, out double baseM)
    {
        baseM = 0.0;
        if (!TryLocate(gridPoint.X, gridPoint.Y, timeSec, out Tile tile, out _))
        {
            return false;
        }

        double lowest = double.MaxValue;
        for (int slot = 0; slot < Slots; slot++)
        {
            lowest = tile.RainMmH[slot] > 0.0 ? DeterministicMath.Min(lowest, tile.LowestM[slot]) : lowest;
        }

        for (int i = 0; i < tile.StormCount; i++)
        {
            lowest = DeterministicMath.Min(lowest, tile.Storms[i].BaseM);
        }

        baseM = lowest;
        return lowest < double.MaxValue;
    }

    private const double RainDepthInCloudM = 1_500.0;

    // Precipitation 0.5 in a weather file is the typical rate of the type. When no type of the file can
    // rain but the file says that it does, the lowest cloud rains.
    private double RainOfLayer(CloudLayerSpec[] layers, CloudType[] types, int index, double precipitation)
    {
        if (precipitation <= 0.0 || CloudTypes.IsStorm(types[index]))
        {
            return 0.0; // storm cells bring their own rain
        }

        double strength = DeterministicMath.Pow(2.0 * precipitation, 1.6);
        CloudValueRange range = _catalog[types[index]].RainRateMmH;
        if (range.Max >= RainTypeMmH)
        {
            // The file gives the average of the region; under a heap that rains it is much more than that.
            return _catalog[types[index]].Family == CloudFamily.Heaps
                ? DeterministicMath.Lerp(range.Typical, range.Max, precipitation)
                : DeterministicMath.Min(range.Max, range.Typical * strength);
        }

        int lowest = 0;
        bool rainCloud = false;
        for (int i = 0; i < layers.Length; i++)
        {
            rainCloud |= _catalog[types[i]].RainRateMmH.Max >= RainTypeMmH || CloudTypes.IsStorm(types[i]);
            lowest = layers[i].BaseMslM < layers[lowest].BaseMslM ? i : lowest;
        }

        return !rainCloud && index == lowest && layers[index].BaseMslM < RainCloudBaseM
            ? RainTypeMmH * strength
            : range.Max * precipitation;
    }
}
