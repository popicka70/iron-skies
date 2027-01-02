using System;
using Godot;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Creates the shared cloud model (spec 0082) for a theatre. The model works in absolute grid metres,
/// so callers add the theatre origin to their local positions.
/// </summary>
internal static class CloudFields
{
    private const string CatalogPath = "res://assets/weather/catalog/cloud-types.json";
    private const string FloorsPath = "res://assets/weather/catalog/valley-floors.gz";
    private static CloudTypeCatalog? _catalog;
    private static ValleyFloorMap? _floors;

    public static CloudTypeCatalog Catalog => _catalog ??= CloudTypeCatalog.Parse(
        Godot.FileAccess.GetFileAsString(CatalogPath));

    public static ValleyFloorMap Floors => _floors ??= ValleyFloorMap.Parse(
        Godot.FileAccess.GetFileAsBytes(FloorsPath));

    internal static GlobeTangentAnchor? ActiveUniversalAnchor { get; set; }

    /// <summary>One instance per thread: a model keeps caches.</summary>
    public static CloudFieldModel Create(WeatherPreset preset, ulong sessionSeed) =>
        new(preset, Catalog, sessionSeed, ToGeodetic, Floors);

    /// <summary>
    /// Creates a cloud model bound directly to a projection-free <see cref="GlobeTangentAnchor"/>
    /// so queries never invoke UTM projection (Spec 0191).
    /// </summary>
    public static CloudFieldModel Create(WeatherPreset preset, ulong sessionSeed, GlobeTangentAnchor anchor) =>
        new(preset, Catalog, sessionSeed, (double x, double y, out double latDeg, out double lonDeg) =>
        {
            if (anchor.TryUnproject(x, y, out _, out double latRad, out double lonRad))
            {
                latDeg = latRad * GlobeTangentAnchor.RadToDeg;
                lonDeg = lonRad * GlobeTangentAnchor.RadToDeg;
                return;
            }

            latDeg = anchor.LatitudeDeg;
            lonDeg = anchor.LongitudeDeg;
        }, Floors);

    /// <summary>
    /// Cloud sight for the AI of one process. <paramref name="sessionSeed"/> is read at every weather change.
    /// </summary>
    public static WeatherCloudLineOfSight CreateSight(Func<ulong> sessionSeed, TerrainOrigin origin) =>
        new(preset => Create(preset, sessionSeed()), origin.Easting, origin.Northing);

    /// <summary>Log line of the server and of a client in a network test.</summary>
    public static string Describe(WeatherPreset preset, ulong sessionSeed, TerrainOrigin origin, double timeSec) =>
        FormattableString.Invariant(
            $"[weather-net] version={WeatherNetProtocol.Version} seed=0x{sessionSeed:X16} time={timeSec:F1} ")
        + FormattableString.Invariant($"flashes={CountFlashes(Create(preset, sessionSeed), origin, static (in LightningStrike _) => { })} ")
        + FormattableString.Invariant($"field={Fingerprint(preset, sessionSeed, origin):X16}");

    private delegate void OnFlash(in LightningStrike strike);

    // The lightning of the first four minutes within 60 km.
    private static int CountFlashes(CloudFieldModel field, TerrainOrigin origin, OnFlash onFlash)
    {
        Span<LightningStrike> strikes = stackalloc LightningStrike[24];
        int total = 0;
        for (long slot = 0; slot < 60; slot++)
        {
            int count = field.LightningIn(slot, new Vec3(origin.Easting, origin.Northing, 1_000.0), 60_000.0, strikes);
            foreach (ref readonly LightningStrike strike in strikes[..count])
            {
                onFlash(in strike);
            }

            total += count;
        }

        return total;
    }

    /// <summary>
    /// Hash of clouds, rain, wind and temperature at 100 places and of the lightning. The server and its clients log it, and the
    /// network smoke test compares the two.
    /// </summary>
    public static ulong Fingerprint(WeatherPreset preset, ulong sessionSeed, TerrainOrigin origin)
    {
        CloudFieldModel field = Create(preset, sessionSeed);
        Span<CloudColumnLayer> layers = stackalloc CloudColumnLayer[CloudFieldModel.MaxColumnLayers];
        ulong hash = 14695981039346656037UL;
        void Add(double value) =>
            hash = unchecked((hash ^ (ulong)BitConverter.DoubleToInt64Bits(value)) * 1099511628211UL);

        for (int i = 0; i < 100; i++)
        {
            double east = origin.Easting + (i % 10 - 4.5) * 9_700.0;
            double north = origin.Northing + (i / 10 - 4.5) * 9_700.0;
            double timeSec = i * 97.0;
            int count = field.SampleColumn(east, north, timeSec, layers);
            Add(count);
            foreach (CloudColumnLayer layer in layers[..count])
            {
                Add(layer.BaseM);
                Add(layer.TopM);
                Add(layer.OpticalDepth);
            }

            ToGeodetic(east, north, out double latDeg, out double lonDeg);
            WeatherSample sample = preset.SampleAt(latDeg, lonDeg, i * 90.0, timeSec);
            Add(sample.WindVelocityEnu.X);
            Add(sample.WindVelocityEnu.Y);
            Add(sample.TemperatureK);
            Precipitation falls = field.PrecipitationAt(new Vec3(east, north, 300.0), sample.FreezingLevelMslM, timeSec);
            Add(falls.RateMmH);
            Add(falls.SnowShare);
        }

        CountFlashes(field, origin, (in LightningStrike strike) =>
        {
            Add(strike.TimeSec);
            Add(strike.EastM);
            Add(strike.NorthM);
        });

        return hash;
    }

    private static void ToGeodetic(double eastM, double northM, out double latDeg, out double lonDeg)
    {
        if (GlobeGeodesy.CoordinateMode == GlobeCoordinateMode.UniversalTangent
            && ActiveUniversalAnchor is { } anchor
            && anchor.TryUnproject(eastM, northM, out _, out double latRad, out double lonRad))
        {
            latDeg = latRad * GlobeTangentAnchor.RadToDeg;
            lonDeg = lonRad * GlobeTangentAnchor.RadToDeg;
            return;
        }

        GlobeGeodesy.Geodetic place = GlobeGeodesy.Unproject(eastM, northM);
        latDeg = place.Latitude / GlobeGeodesy.Degrees;
        lonDeg = place.Longitude / GlobeGeodesy.Degrees;
    }
}
