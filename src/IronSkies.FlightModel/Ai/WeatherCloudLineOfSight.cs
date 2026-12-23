using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Ai;

/// <summary>
/// Cloud line of sight for every AI observer: fighters, defensive gunners and optically aimed flak
/// (spec 0082 step 2). It asks the weather map itself, so the answer does not depend on the graphics
/// settings and is the same in single-player and on the server. Positions are theatre-local ENU
/// metres. The layers come from a 1 km cell and a 5 s time step at the middle of the line, which
/// makes a result depend only on place and time, never on what was asked before. No allocation.
/// </summary>
public sealed class WeatherCloudLineOfSight : ILineOfSightQuery
{
    /// <summary>Converts theatre-local east/north metres to degrees.</summary>
    public delegate void LocalToGeodetic(double eastM, double northM, out double latDeg, out double lonDeg);

    private const double CellSizeM = 1_000.0;
    private const double TimeStepSec = 5.0;
    private const double SampleAltitudeM = 1_500.0; // same height as the drawn cloud field
    private const int CacheSize = 64;               // power of two

    private struct Entry
    {
        public bool Valid;
        public long East;
        public long North;
        public long Time;
        public CloudLayerSpec Low;
        public CloudLayerSpec Mid;
        public CloudLayerSpec High;
        public bool HasStormCell;
    }

    private readonly LocalToGeodetic _toGeodetic;
    private readonly Entry[] _cache = new Entry[CacheSize];
    private WeatherPreset? _preset;
    private long _time;

    public WeatherCloudLineOfSight(LocalToGeodetic toGeodetic)
    {
        ArgumentNullException.ThrowIfNull(toGeodetic);
        _toGeodetic = toGeodetic;
    }

    /// <summary>Sets the active weather and time. Without a preset every line is clear.</summary>
    public void SetWeather(WeatherPreset? preset, double simTimeSec)
    {
        if (!ReferenceEquals(preset, _preset))
        {
            _preset = preset;
            Array.Clear(_cache);
        }

        _time = double.IsFinite(simTimeSec) ? (long)DeterministicMath.Floor(simTimeSec / TimeStepSec) : 0;
    }

    /// <inheritdoc />
    public bool IsClear(Vec3 observerPosition, Vec3 displacement)
    {
        double midEast = observerPosition.X + 0.5 * displacement.X;
        double midNorth = observerPosition.Y + 0.5 * displacement.Y;
        if (_preset is null || !double.IsFinite(midEast) || !double.IsFinite(midNorth))
        {
            return true;
        }

        long east = (long)DeterministicMath.Floor(midEast / CellSizeM);
        long north = (long)DeterministicMath.Floor(midNorth / CellSizeM);
        ref Entry entry = ref _cache[(int)((east * 31 + north) & (CacheSize - 1))];
        if (!entry.Valid || entry.East != east || entry.North != north || entry.Time != _time)
        {
            _toGeodetic((east + 0.5) * CellSizeM, (north + 0.5) * CellSizeM, out double lat, out double lon);
            WeatherSample sample = _preset.SampleAt(lat, lon, SampleAltitudeM, _time * TimeStepSec);
            entry = new Entry
            {
                Valid = true,
                East = east,
                North = north,
                Time = _time,
                Low = sample.LowCloud,
                Mid = sample.MidCloud,
                High = sample.HighCloud,
                HasStormCell = sample.HasStormCell,
            };
        }

        return CloudSlabLineOfSight.IsClearSegment(
            observerPosition, displacement, in entry.Low, in entry.Mid, in entry.High, entry.HasStormCell);
    }
}
