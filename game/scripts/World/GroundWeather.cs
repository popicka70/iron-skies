using System;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Map of wet and white ground around the camera for all world shaders (<c>ground_weather.gdshaderinc</c>,
/// spec 0086 step 8). A worker calculates the next map from the past rain of the shared cloud model; the
/// texture object stays the same, only its content changes.
/// </summary>
internal sealed class GroundWeather(Func<WeatherPreset, ulong, CloudFieldModel> createField)
{
    public const int Size = 128;
    public const double TexelM = 1_000.0;
    private const double ExtentM = Size * TexelM;
    private const double StepSec = 30.0;
    private const double LeaveCenterM = 0.15 * ExtentM;

    private static readonly StringName ParamMap = new("ground_weather_map");
    private static readonly StringName ParamArea = new("ground_weather_area");
    private static readonly StringName ParamLevels = new("ground_weather_levels");

    private sealed class Map
    {
        public readonly byte[] Texels = new byte[Size * Size * 4];
        public double EastM, NorthM, TimeSec;
        public bool Any;
        public double White;
    }

    private readonly GroundWater[] _water = new GroundWater[Size * Size]; // one worker at a time
    private Map _shown = new(), _next = new();
    private Task? _work;
    private WeatherPreset? _preset;
    private ulong _seed;
    private CloudFieldModel? _field; // the worker's own
    private bool _valid;
    private byte[]? _uniform;
    private ImageTexture? _texture;
    private Vector4 _area = new(float.NaN, 0.0f, 0.0f, 0.0f), _levels = new(float.NaN, 0.0f, 0.0f, 0.0f);

    /// <summary>True while some ground around the camera is wet or freshly white.</summary>
    public static bool Active { get; private set; }

    /// <summary>Share of the land around the observer that is white; it follows slowly.</summary>
    public static float WhiteShare { get; private set; }


    /// <summary>
    /// Follows weather, observer (absolute grid metres), simulation time, calendar day-of-year,
    /// and latitude. <paramref name="region"/> is used for weather that rains without clouds.
    /// </summary>
    public void Update(
        WeatherPreset preset, ulong seed, Vec3 observer, double renderEastM, double renderNorthM,
        double groundM, double freezingLevelM, in WorldSurfaceWeatherState region, double timeSec,
        int dayOfYear = CelestialEphemeris.DefaultSolsticeDayOfYear,
        double latitudeDeg = double.NaN)
    {
        bool lost = !_valid;
        if (!ReferenceEquals(preset, _preset) || seed != _seed)
        {
            _work?.Wait();
            (_work, _preset, _seed, _valid) = (null, preset, seed, false);
            _field = createField(preset, seed);
        }

        bool clouds = _field is { HasClouds: true };
        if (clouds)
        {
            Follow(observer, timeSec);
        }
        else
        {
            FillWith(in region);
        }

        Active = clouds ? _shown.Any : region.AnyActive;
        var area = new Vector4(
            (float)(_shown.EastM - renderEastM), (float)(_shown.NorthM - renderNorthM),
            clouds ? (float)(1.0 / ExtentM) : 0.0f, Active ? 1.0f : 0.0f);
        double time = Active && double.IsFinite(timeSec) && timeSec > 0.0
            ? timeSec % WorldSurfaceWeatherModel.FlowTimePeriodSec : 0.0;
        // Weather without clouds says itself whether it brings rain or snow.
        double coldM = clouds || region.SnowCover <= 0.0 ? freezingLevelM - GroundWater.SnowBelowFreezingM : -10_000.0;
        double resolvedLat = double.IsFinite(latitudeDeg)
            ? latitudeDeg
            : AirfieldCatalog.LocalGridToGeodeticDegreesForCrs(
                observer.X, observer.Y, 0.0, 0.0, GlobeGeodesy.ActiveProjection.Crs).LatitudeDeg;
        double snowLineM = WorldSurfaceWeatherModel.ClimaticSnowLineMslM(dayOfYear, resolvedLat, freezingLevelM);
        double canopyWinter = WorldSurfaceWeatherModel.CanopyWinterSnowFactor(dayOfYear, resolvedLat);
        var levels = new Vector4(
            (float)coldM, (float)snowLineM, (float)time, (float)canopyWinter);
        double cold = Math.Clamp((groundM - levels.X) / 300.0, 0.0, 1.0);
        double white = Math.Max(
            (clouds ? _shown.White : region.SnowCover) * cold, Math.Clamp((groundM - levels.Y + 100.0) / 500.0, 0.0, 0.95));
        WhiteShare = lost ? (float)white : WhiteShare + (float)((white - WhiteShare) * 0.02);
        if (area != _area)
        {
            _area = area;
            RenderingServer.GlobalShaderParameterSet(ParamArea, area);
        }

        if (levels != _levels)
        {
            _levels = levels;
            RenderingServer.GlobalShaderParameterSet(ParamLevels, levels);
        }
    }

    /// <summary>The ground at a place of the map, for effects that one material shows as a whole.</summary>
    public WorldSurfaceWeatherState At(Vec3 place, double groundM, in WorldSurfaceWeatherState region)
    {
        if (!_valid)
        {
            return region;
        }

        int x = Math.Clamp((int)((place.X - _shown.EastM) / TexelM + 0.5 * Size), 0, Size - 1);
        int y = Math.Clamp((int)((place.Y - _shown.NorthM) / TexelM + 0.5 * Size), 0, Size - 1);
        ReadOnlySpan<byte> texel = _shown.Texels.AsSpan(4 * (x + Size * y), 4);
        double cold = Math.Clamp((groundM - _levels.X) / 300.0, 0.0, 1.0);
        return region with
        {
            Wetness = texel[0] / 255.0 * (1.0 - cold),
            PuddleFill = texel[1] / 255.0 * (1.0 - cold),
            SnowCover = texel[2] / 255.0 * cold,
            FlowTimeSec = _levels.Z,
            AnyActive = texel[0] > 1 || texel[2] > 1,
        };
    }

    /// <summary>For scenes without weather.</summary>
    public void Reset()
    {
        Active = false;
        WhiteShare = 0.0f;
        _area.X = _levels.X = float.NaN;
        RenderingServer.GlobalShaderParameterSet(ParamArea, Vector4.Zero);
        RenderingServer.GlobalShaderParameterSet(ParamLevels, new Vector4(1e6f, 1e6f, 0.0f, 0.0f));
    }

    private void Follow(Vec3 observer, double timeSec)
    {
        bool lost = !_valid || timeSec < _shown.TimeSec - 2.0 * StepSec || timeSec > _shown.TimeSec + 6.0 * StepSec
            || Away(_shown, observer) > 2.0 * LeaveCenterM;
        if (lost)
        {
            _work?.Wait();
            _work = null;
            Prepare(observer, timeSec);
            Fill();
            Show();
            return;
        }

        if (_work is null)
        {
            Prepare(observer, _shown.TimeSec + StepSec);
            _work = Task.Run(Fill);
        }
        else if (_work.IsCompleted && (timeSec >= _next.TimeSec || Away(_shown, observer) > LeaveCenterM))
        {
            bool filled = _work.IsCompletedSuccessfully;
            if (!filled)
            {
                GD.PushError($"[weather] The map of wet ground could not be calculated: {_work.Exception}");
            }

            _work = null;
            if (filled)
            {
                Show();
            }
        }
    }

    private static double Away(Map map, Vec3 observer) =>
        Math.Max(Math.Abs(observer.X - map.EastM), Math.Abs(observer.Y - map.NorthM));

    // The new map follows the observer in whole texels.
    private void Prepare(Vec3 observer, double timeSec) => (_next.EastM, _next.NorthM, _next.TimeSec) =
        (Math.Round(observer.X / TexelM) * TexelM, Math.Round(observer.Y / TexelM) * TexelM, timeSec);

    private void Fill()
    {
        Array.Clear(_water);
        double west = _next.EastM - 0.5 * ExtentM, south = _next.NorthM - 0.5 * ExtentM;
        for (int moment = 0; moment < CloudFieldModel.GroundMoments; moment++)
        {
            for (int i = 0; i < _water.Length; i++)
            {
                double east = west + (i % Size + 0.5) * TexelM, north = south + (i / Size + 0.5) * TexelM;
                _field!.AddPast(moment, east, north, CloudFields.Floors.At(east, north, out _), _next.TimeSec, ref _water[i]);
            }
        }

        _next.Any = false;
        double snow = 0.0;
        for (int i = 0; i < _water.Length; i++)
        {
            GroundWater water = _water[i];
            Span<byte> texel = _next.Texels.AsSpan(4 * i, 4);
            Write(texel, water.Wetness, water.PuddleFill, water.SnowCover, new Precipitation(water.RainNowMmH, 0.0, 0.0).Intensity);
            _next.Any |= texel[0] > 1 || texel[2] > 1;
            bool middle = Math.Abs(i % Size - Size / 2) < 8 && Math.Abs(i / Size - Size / 2) < 8;
            snow += middle ? water.SnowCover / 225.0 : 0.0;
        }

        _next.White = snow;
    }

    private void Show()
    {
        (_shown, _next) = (_next, _shown);
        _valid = true;
        _uniform = null;
        Upload(_shown.Texels);
    }

    // Rain or snow from a weather file without any cloud: the same everywhere.
    private void FillWith(in WorldSurfaceWeatherState region)
    {
        Span<byte> texel = stackalloc byte[4];
        Write(texel, region.Wetness, region.PuddleFill, region.SnowCover, region.PuddleFill);
        if (_uniform is not null && texel.SequenceEqual(_uniform.AsSpan(0, 4)))
        {
            return;
        }

        _uniform ??= new byte[Size * Size * 4];
        for (int i = 0; i < _uniform.Length; i++)
        {
            _uniform[i] = texel[i & 3];
        }

        _valid = false;
        Upload(_uniform);
    }

    private static void Write(Span<byte> texel, double wet, double puddles, double snow, double rain)
    {
        texel[0] = (byte)Math.Round(255.0 * wet);
        texel[1] = (byte)Math.Round(255.0 * puddles);
        texel[2] = (byte)Math.Round(255.0 * snow);
        texel[3] = (byte)Math.Round(255.0 * rain);
    }

    private void Upload(byte[] texels)
    {
        using Image image = Image.CreateFromData(Size, Size, false, Image.Format.Rgba8, texels);
        if (_texture is null)
        {
            _texture = ImageTexture.CreateFromImage(image);
            RenderingServer.GlobalShaderParameterSet(ParamMap, _texture);
        }
        else
        {
            _texture.Update(image);
        }
    }
}
