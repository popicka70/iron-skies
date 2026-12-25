using System.Text;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Net;

/// <summary>The weather of a session as received (spec 0024 phase 2, spec 0082 step 11).</summary>
public sealed class NetWeatherMap
{
    public required WeatherPreset Preset { get; init; }
    public required ulong SessionSeed { get; init; }

    /// <summary>Simulation time of the server when it sent the message; clouds and fronts depend on it.</summary>
    public required double ServerTimeSec { get; init; }

    /// <summary>What the weather does to aircraft; nothing in messages from before version 5.</summary>
    public required WeatherEffects Effects { get; init; }

    public string PresetName => Preset.Name;

    public WeatherPreset ToPreset() => Preset;
}

/// <summary>
/// The complete weather message (type 25), also stored in sessions and replays.
/// <para>
/// Version 2 adds cloud detail, vertical profiles and the server's time. Cloud layers and profiles are
/// packed in decimal steps, so ordinary values from a file survive exactly; the other fields are full
/// doubles. The preset loader returns <see cref="Canonical"/> presets, so both sides calculate with the
/// same numbers. Version 3 has the same layout; the shape of the clouds changed. Version 4 adds the
/// timeline of changing weather (spec 0085).
/// </para>
/// </summary>
public static class WeatherNetProtocol
{
    /// <summary>
    /// Raise this when the layout changes, and also when the same message would produce another sky or
    /// wind: a server and a client that disagree must not fly together.
    /// </summary>
    public const byte Version = 9;

    public const int MaxMessageBytes = 24 * 1024;
    public const int MaxCloudLayersPerScope = 64;
    public const int MaxStringBytes = 4096;

    private const double CoverSteps = 10_000.0;
    private const double DensitySteps = 10_000.0;
    private const double HundredthSteps = 100.0;
    private const double TemperatureOffsetC = 200.0;
    private const byte NoPrecipitationKind = 255;

    private const byte FlagStorm = 1;
    private const byte FlagDensity = 2;
    private const byte FlagBaseVariation = 4;
    private const byte FlagTopVariation = 8;
    private const byte FlagCellSize = 16;
    private const byte FlagAlignment = 32;
    private const byte AllFlags = 63;

    /// <summary>
    /// Encodes a preset. Throws <see cref="ArgumentException"/> with a readable reason when it does not
    /// fit; the preset loader therefore refuses such a map before anybody can choose it.
    /// </summary>
    public static byte[] Encode(
        WeatherPreset preset, ulong sessionSeed, double serverTimeSec = 0.0, WeatherEffects effects = WeatherEffects.All)
    {
        ArgumentNullException.ThrowIfNull(preset);
        using var stream = new MemoryStream();
        using var w = new BinaryWriter(stream);
        w.Write(NetProtocol.TypeWeatherMap);
        w.Write(Version);
        w.Write(sessionSeed);
        w.Write(double.IsFinite(serverTimeSec) ? serverTimeSec : 0.0);
        w.Write((byte)(effects & WeatherEffects.All));
        WriteState(w, preset);
        w.Write((byte)preset.Regions.Count);
        foreach (WeatherRegion r in preset.Regions)
        {
            WriteText(w, r.Name);
            WriteDoubles(w,
            [
                r.LatDeg, r.LonDeg, r.InnerRadiusKm, r.OuterRadiusKm, r.Weight,
                r.SurfaceWindSpeedMs, r.SurfaceWindDirectionDeg, r.ShearExponent, r.GradientHeightM,
                r.SurfaceTurbulence, r.TurbulenceScaleHeightM, r.TurbulenceFloor,
                r.VisibilityKm ?? double.NaN, r.FogTopMslM ?? double.NaN,
                r.SurfaceTemperatureOffsetC, r.FreezingLevelMslM ?? double.NaN,
                r.PrecipitationIntensity, r.ThunderstormActivity,
            ]);
            w.Write(r.ExplicitPrecipitationKind is { } regionKind ? (byte)regionKind : NoPrecipitationKind);
            WriteLayers(w, r.CloudLayers, r.Name);
            WriteProfile(w, r.Profile);
        }

        w.Write((byte)(preset.Timeline?.Keys.Count ?? 0));
        if (preset.Timeline is { } timeline)
        {
            WriteDoubles(w, [timeline.FrontSpeedMs, timeline.FrontTowardDeg, timeline.RefLatDeg, timeline.RefLonDeg]);
            foreach (WeatherKey key in timeline.Keys)
            {
                w.Write(key.TimeSec);
                WriteState(w, key.State);
            }
        }

        bool hasDynamics = preset.Dynamics.IsActive;
        w.Write((byte)(hasDynamics ? 1 : 0));
        if (hasDynamics)
        {
            RegionalWeatherDynamics d = preset.Dynamics;
            WriteDoubles(w,
            [
                d.DriftEastKmh, d.DriftNorthKmh, d.RefLatDeg, d.StartUtcHours,
                d.CyclePeriodHours, d.CyclePhaseRad, d.IntensityAmplitude,
                d.DiurnalStrength, d.WindVeerAmplitudeDeg,
            ]);
        }

        w.Flush();
        if (stream.Length > MaxMessageBytes)
        {
            throw new ArgumentException(
                $"Weather '{preset.Name}' needs {stream.Length} bytes and does not fit into a network message "
                + $"(limit {MaxMessageBytes}). Use fewer regions, cloud layers or profile levels.", nameof(preset));
        }

        return stream.ToArray();
    }

    // Everything but the regions and the timeline.
    private static void WriteState(BinaryWriter w, WeatherPreset preset)
    {
        WriteText(w, preset.Name);
        WriteText(w, preset.DisplayName);
        WriteText(w, preset.Summary);
        WriteText(w, preset.Season);
        w.Write((byte)(preset.Month ?? 0));
        w.Write((byte)preset.Scope);
        WriteDoubles(w,
        [
            preset.SurfaceWindSpeedMs, preset.SurfaceWindDirectionDeg, preset.ShearExponent, preset.GradientHeightM,
            preset.SurfaceTurbulence, preset.TurbulenceScaleHeightM, preset.TurbulenceFloor,
            preset.VisibilityKm ?? double.NaN, preset.HazeTopM ?? double.NaN,
            preset.SurfaceTemperatureOffsetC, preset.FreezingLevelMslM ?? double.NaN,
            preset.PrecipitationIntensity, preset.ThunderstormActivity,
        ]);
        w.Write(preset.ExplicitPrecipitationKind is { } kind ? (byte)kind : NoPrecipitationKind);
        WriteLayers(w, preset.CloudLayers, preset.Name);
        WriteProfile(w, preset.Profile);
    }

    /// <summary>The preset with exactly the numbers that a client receives.</summary>
    public static WeatherPreset Canonical(WeatherPreset preset) =>
        TryDecode(Encode(preset, 0UL), out NetWeatherMap map)
            ? map.Preset
            : throw new ArgumentException($"Weather '{preset.Name}' cannot be sent over the network.", nameof(preset));

    /// <summary>True for a weather message of a version other than <see cref="Version"/>.</summary>
    public static bool IsOtherVersion(ReadOnlySpan<byte> data, out byte version)
    {
        version = data.Length >= 2 && data[0] == NetProtocol.TypeWeatherMap ? data[1] : Version;
        return version != Version;
    }

    /// <summary>
    /// Decodes versions 2 to 5, and version 1 for sessions saved before spec 0082. A client must refuse other
    /// versions first, see <see cref="IsOtherVersion"/>. Damaged data gives false and never throws.
    /// </summary>
    public static bool TryDecode(byte[]? data, out NetWeatherMap map)
    {
        map = null!;
        if (data is null || data.Length < 2 || data.Length > 1024 * 1024
            || data[0] != NetProtocol.TypeWeatherMap || data[1] is 0 or > Version)
        {
            return false;
        }

        try
        {
            using var stream = new MemoryStream(data, 2, data.Length - 2, writable: false);
            using var r = new BinaryReader(stream);
            bool packed = data[1] >= 2;
            ulong seed = r.ReadUInt64();
            double serverTime = packed ? r.ReadDouble() : 0.0;
            WeatherEffects effects = data[1] >= 5 ? (WeatherEffects)r.ReadByte() & WeatherEffects.All : WeatherEffects.None;
            WeatherPreset preset = ReadPreset(r, packed, hasTimeline: data[1] >= 4, hasDynamics: data[1] >= 9);
            if (stream.Position != stream.Length || !double.IsFinite(serverTime))
            {
                return false;
            }

            map = new NetWeatherMap { Preset = preset, SessionSeed = seed, ServerTimeSec = serverTime, Effects = effects };
            return true;
        }
        catch (Exception error) when (error is EndOfStreamException or ArgumentException or InvalidDataException)
        {
            return false;
        }
    }

    private static WeatherPreset ReadPreset(BinaryReader r, bool packed, bool hasTimeline, bool hasDynamics)
    {
        StateFields state = ReadState(r, packed);
        int count = r.ReadByte();
        if (count > RegionalWeatherMap.MaxRegions)
        {
            throw new InvalidDataException("Too many regions.");
        }

        var regions = new WeatherRegion[count];
        for (int i = 0; i < count; i++)
        {
            string regionName = ReadText(r) ?? throw new InvalidDataException("No region name.");
            double[] f = ReadDoubles(r, 18);
            PrecipitationKind? regionKind = ReadKind(r);
            CloudLayerSpec[] regionLayers = ReadLayers(r, packed);
            WeatherProfile? regionProfile = packed ? ReadProfile(r) : null;
            regions[i] = new WeatherRegion(
                regionName, f[0], f[1], f[2], f[3], f[5], f[6], f[7], f[8], f[9], f[10], f[11],
                Nullable(f[12]), Nullable(f[13]), f[14], Nullable(f[15]),
                regionLayers, regionKind, f[16], f[17], f[4], regionProfile);
        }

        WeatherTimeline? timeline = hasTimeline ? ReadTimeline(r) : null;
        RegionalWeatherDynamics dynamics = hasDynamics ? ReadDynamics(r) : RegionalWeatherDynamics.None;
        return state.Create(regions, timeline, dynamics);
    }

    private static RegionalWeatherDynamics ReadDynamics(BinaryReader r)
    {
        byte flag = r.ReadByte();
        if (flag == 0)
        {
            return RegionalWeatherDynamics.None;
        }

        if (flag != 1)
        {
            throw new InvalidDataException("Invalid regional dynamics flag.");
        }

        double[] d = ReadDoubles(r, 9);
        var dynamics = new RegionalWeatherDynamics(d[0], d[1], d[2], d[3], d[4], d[5], d[6], d[7], d[8]);
        dynamics.Validate();
        return dynamics;
    }

    private static WeatherTimeline? ReadTimeline(BinaryReader r)
    {
        int count = r.ReadByte();
        if (count == 0)
        {
            return null;
        }

        if (count > WeatherTimeline.MaxKeys)
        {
            throw new InvalidDataException("Too many timeline keys.");
        }

        double[] front = ReadDoubles(r, 4);
        var keys = new WeatherKey[count];
        for (int i = 0; i < count; i++)
        {
            double timeSec = r.ReadDouble();
            keys[i] = new WeatherKey(timeSec, ReadState(r, packed: true).Create(regions: null, timeline: null));
        }

        return new WeatherTimeline(keys, front[0], front[1], front[2], front[3]);
    }

    private sealed record StateFields(
        string Name, string? DisplayName, string? Summary, string? Season, int Month, WeatherPresetScope Scope,
        double[] V, PrecipitationKind? Kind, CloudLayerSpec[] Layers, WeatherProfile? Profile)
    {
        public WeatherPreset Create(
            WeatherRegion[]? regions, WeatherTimeline? timeline, RegionalWeatherDynamics dynamics = default) => new(
            Name, V[0], V[1], V[2], V[3], V[4], V[5], V[6], Nullable(V[7]), Nullable(V[8]),
            Season, DisplayName, Summary, V[9], Nullable(V[10]), Layers, Kind, V[11], V[12], regions,
            Month == 0 ? null : Month, Scope, Profile, timeline, dynamics);
    }

    private static StateFields ReadState(BinaryReader r, bool packed)
    {
        string name = ReadText(r) ?? throw new InvalidDataException("No preset name.");
        string? displayName = ReadText(r), summary = ReadText(r), season = ReadText(r);
        int month = packed ? r.ReadByte() : 0;
        WeatherPresetScope scope = packed ? ReadScope(r) : WeatherPresetScope.Any;
        double[] v = ReadDoubles(r, 13);
        PrecipitationKind? kind = ReadKind(r);
        CloudLayerSpec[] layers = ReadLayers(r, packed);
        return new StateFields(
            name, displayName, summary, season, month, scope, v, kind, layers, packed ? ReadProfile(r) : null);
    }

    private static WeatherPresetScope ReadScope(BinaryReader r)
    {
        var scope = (WeatherPresetScope)r.ReadByte();
        return Enum.IsDefined(scope) ? scope : throw new InvalidDataException("Unknown preset scope.");
    }

    private static double? Nullable(double value) => double.IsNaN(value) ? null : value;

    private static void WriteDoubles(BinaryWriter w, ReadOnlySpan<double> values)
    {
        foreach (double value in values)
        {
            w.Write(value);
        }
    }

    private static double[] ReadDoubles(BinaryReader r, int count)
    {
        var values = new double[count];
        for (int i = 0; i < count; i++)
        {
            values[i] = r.ReadDouble();
        }

        return values;
    }

    private static PrecipitationKind? ReadKind(BinaryReader r)
    {
        byte raw = r.ReadByte();
        return raw == NoPrecipitationKind ? null
            : raw <= (byte)PrecipitationKind.Snow ? (PrecipitationKind)raw
            : throw new InvalidDataException("Unknown precipitation kind.");
    }

    private static void WriteText(BinaryWriter w, string? text)
    {
        if (text is null)
        {
            w.Write(ushort.MaxValue);
            return;
        }

        byte[] bytes = Encoding.UTF8.GetBytes(text);
        if (bytes.Length > MaxStringBytes)
        {
            throw new ArgumentException($"A weather text is longer than {MaxStringBytes} bytes.");
        }

        w.Write((ushort)bytes.Length);
        w.Write(bytes);
    }

    private static string? ReadText(BinaryReader r)
    {
        int length = r.ReadUInt16();
        if (length == ushort.MaxValue)
        {
            return null;
        }

        byte[] bytes = length <= MaxStringBytes ? r.ReadBytes(length) : [];
        return bytes.Length == length ? Encoding.UTF8.GetString(bytes) : throw new EndOfStreamException();
    }

    private static void WriteSteps(BinaryWriter w, double value, double steps)
    {
        double scaled = DeterministicMath.Floor(value * steps + 0.5);
        if (!(scaled >= 0.0 && scaled <= ushort.MaxValue))
        {
            throw new ArgumentException($"Weather value {value} does not fit into the network format.");
        }

        w.Write((ushort)scaled);
    }

    private static double ReadSteps(BinaryReader r, double steps) => r.ReadUInt16() / steps;

    private static void WriteLayers(BinaryWriter w, IReadOnlyList<CloudLayerSpec> layers, string owner)
    {
        if (layers.Count > MaxCloudLayersPerScope)
        {
            throw new ArgumentException($"'{owner}' has more than {MaxCloudLayersPerScope} cloud layers.");
        }

        w.Write((ushort)layers.Count);
        foreach (CloudLayerSpec layer in layers)
        {
            CloudLayerDetail? d = layer.Detail;
            byte flags = (byte)((layer.IsStormCell ? FlagStorm : 0)
                | (d?.Density is null ? 0 : FlagDensity)
                | (d?.BaseVariationM is null ? 0 : FlagBaseVariation)
                | (d?.TopVariationM is null ? 0 : FlagTopVariation)
                | (d?.CellSizeKm is null ? 0 : FlagCellSize)
                | (d?.AlignmentDeg is null ? 0 : FlagAlignment));
            w.Write((byte)(d?.Type ?? 0));
            w.Write(flags);
            WriteSteps(w, layer.BaseMslM, 1.0);
            WriteSteps(w, layer.TopMslM, 1.0);
            WriteSteps(w, layer.Coverage, CoverSteps);
            WriteOptional(w, d?.Density, DensitySteps);
            WriteOptional(w, d?.BaseVariationM, 1.0);
            WriteOptional(w, d?.TopVariationM, 1.0);
            WriteOptional(w, d?.CellSizeKm, HundredthSteps);
            WriteOptional(w, d?.AlignmentDeg, HundredthSteps);
        }
    }

    private static void WriteOptional(BinaryWriter w, double? value, double steps)
    {
        if (value is { } v)
        {
            WriteSteps(w, v, steps);
        }
    }

    private static CloudLayerSpec[] ReadLayers(BinaryReader r, bool packed)
    {
        int count = r.ReadUInt16();
        if (count > MaxCloudLayersPerScope)
        {
            throw new InvalidDataException("Too many cloud layers.");
        }

        var layers = new CloudLayerSpec[count];
        for (int i = 0; i < count; i++)
        {
            if (!packed)
            {
                double[] v = ReadDoubles(r, 3);
                layers[i] = new CloudLayerSpec(v[0], v[1], v[2], r.ReadBoolean());
                continue;
            }

            byte type = r.ReadByte();
            byte flags = r.ReadByte();
            if ((flags & ~AllFlags) != 0)
            {
                throw new InvalidDataException("Unknown cloud layer flag.");
            }

            double baseM = ReadSteps(r, 1.0), topM = ReadSteps(r, 1.0), cover = ReadSteps(r, CoverSteps);
            double? Optional(byte flag, double steps) => (flags & flag) != 0 ? ReadSteps(r, steps) : null;
            double? density = Optional(FlagDensity, DensitySteps);
            double? baseVariation = Optional(FlagBaseVariation, 1.0);
            double? topVariation = Optional(FlagTopVariation, 1.0);
            double? cellSize = Optional(FlagCellSize, HundredthSteps);
            double? alignment = Optional(FlagAlignment, HundredthSteps);
            CloudLayerDetail? detail = type == 0 && (flags & ~FlagStorm) == 0
                ? null
                : new CloudLayerDetail(
                    type == 0 ? null : (CloudType)type, density, baseVariation, topVariation, cellSize, alignment);
            layers[i] = new CloudLayerSpec(baseM, topM, cover, (flags & FlagStorm) != 0, detail);
        }

        return layers;
    }

    private static void WriteProfile(BinaryWriter w, WeatherProfile? profile)
    {
        w.Write((byte)(profile?.Levels.Count ?? 0));
        if (profile is null)
        {
            return;
        }

        foreach (WeatherProfileLevel level in profile.Levels)
        {
            WriteSteps(w, level.HeightMslM, 1.0);
            WriteSteps(w, level.TemperatureC + TemperatureOffsetC, HundredthSteps);
            WriteSteps(w, level.HumidityPercent, HundredthSteps);
            WriteSteps(w, level.WindSpeedMs, HundredthSteps);
            WriteSteps(w, level.WindDirectionDeg, HundredthSteps);
        }
    }

    private static WeatherProfile? ReadProfile(BinaryReader r)
    {
        int count = r.ReadByte();
        if (count == 0)
        {
            return null;
        }

        var levels = new WeatherProfileLevel[count];
        for (int i = 0; i < count; i++)
        {
            double height = ReadSteps(r, 1.0);

            // Integer first: 21250 − 20000 over 100 is exact again, 212.5 − 200 may not be.
            double temperature = (r.ReadUInt16() - TemperatureOffsetC * HundredthSteps) / HundredthSteps;
            levels[i] = new WeatherProfileLevel(
                height, temperature, ReadSteps(r, HundredthSteps), ReadSteps(r, HundredthSteps), ReadSteps(r, HundredthSteps));
        }

        return new WeatherProfile(levels);
    }
}
