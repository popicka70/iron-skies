using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Ai;

/// <summary>
/// Cloud line of sight for every AI observer: fighters, defensive gunners and optically aimed flak
/// (spec 0082). It asks the shared <see cref="CloudFieldModel"/>, so the answer is the cloud, rain and snow
/// that the player sees, does not depend on the graphics settings and is the same in single-player and on the
/// server. Positions are theatre-local grid metres.
/// <para>
/// Observers ask 240 times a second. Both ends are therefore rounded to 50 m and time to half a second,
/// and answers are kept; a result depends only on place and time, never on earlier questions. No
/// allocation after a weather change. Not thread-safe.
/// </para>
/// </summary>
public sealed class WeatherCloudLineOfSight : ILineOfSightQuery
{
    /// <summary>Koschmieder limit: 5 % of the contrast is left, the target is hidden.</summary>
    public const double HiddenOpticalDepth = 3.0;

    private const double CellM = 50.0;
    private const double TimeStepSec = 0.5;
    private const int CacheSize = 1024; // power of two

    private readonly record struct Question(long Ax, long Ay, long Az, long Bx, long By, long Bz, long Time);

    private struct Entry
    {
        public bool Valid;
        public bool Clear;
        public Question Question;
    }

    private readonly Func<WeatherPreset, CloudFieldModel> _createField;
    private readonly Vec3 _origin;
    private readonly Entry[] _cache = new Entry[CacheSize];
    private WeatherPreset? _preset;
    private CloudFieldModel? _field;
    private long _time;

    /// <param name="createField">Creates the cloud model of a preset with the seed of the session.</param>
    /// <param name="originEastM">Grid easting of the theatre origin.</param>
    /// <param name="originNorthM">Grid northing of the theatre origin.</param>
    public WeatherCloudLineOfSight(
        Func<WeatherPreset, CloudFieldModel> createField, double originEastM, double originNorthM)
    {
        ArgumentNullException.ThrowIfNull(createField);
        _createField = createField;
        _origin = new Vec3(originEastM, originNorthM, 0.0);
    }

    /// <summary>Sets the active weather and time. Without a preset every line is clear.</summary>
    public void SetWeather(WeatherPreset? preset, double simTimeSec)
    {
        if (!ReferenceEquals(preset, _preset))
        {
            _preset = preset;
            _field = preset is null ? null : _createField(preset);
            Array.Clear(_cache);
        }

        _time = double.IsFinite(simTimeSec) ? (long)DeterministicMath.Floor(simTimeSec / TimeStepSec) : 0;
    }

    /// <inheritdoc />
    public bool IsClear(Vec3 observerPosition, Vec3 displacement)
    {
        Vec3 target = observerPosition + displacement;
        if (_field is not { HasClouds: true } field || !double.IsFinite(target.X + target.Y + target.Z)
            || !double.IsFinite(observerPosition.X + observerPosition.Y + observerPosition.Z))
        {
            return true;
        }

        var q = new Question(
            Cell(observerPosition.X), Cell(observerPosition.Y), Cell(observerPosition.Z),
            Cell(target.X), Cell(target.Y), Cell(target.Z), _time);
        long hash = q.Ax + q.Ay * 31 + q.Az * 1_013 + q.Bx * 7_919 + q.By * 104_729 + q.Bz * 15_485_863;
        ref Entry entry = ref _cache[(int)((hash ^ (hash >> 17)) & (CacheSize - 1))];
        if (!entry.Valid || entry.Question != q)
        {
            Vec3 a = new Vec3(q.Ax, q.Ay, q.Az) * CellM + _origin;
            Vec3 b = new Vec3(q.Bx, q.By, q.Bz) * CellM + _origin;
            entry.Question = q;
            double depth = field.OpticalDepth(a, b, _time * TimeStepSec, HiddenOpticalDepth);
            depth += depth < HiddenOpticalDepth
                ? field.RainOpticalDepth(a, b, _preset!, _time * TimeStepSec, HiddenOpticalDepth - depth)
                : 0.0;
            entry.Clear = depth < HiddenOpticalDepth;
            entry.Valid = true;
        }

        return entry.Clear;
    }

    private static long Cell(double metres) => (long)DeterministicMath.Floor(metres / CellM + 0.5);
}
