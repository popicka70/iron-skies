using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>Converts game grid metres to degrees.</summary>
public delegate void GridToGeodetic(double eastM, double northM, out double latDeg, out double lonDeg);

/// <summary>
/// One cloud above one place. <see cref="ExtinctionPerM"/> is the value at the densest height;
/// where two types meet, the vertical profile is a mix of both.
/// </summary>
public readonly record struct CloudColumnLayer(
    int Slot, CloudType Type, CloudType SecondType, double SecondShare,
    double BaseM, double TopM, double ExtinctionPerM, double OpticalDepth);

/// <summary>Average of one layer around a place, whether there is a cloud right there or not.</summary>
public readonly record struct CloudSurroundings(
    int Slot, CloudType Type, double Cover, double BaseM, double TopM, double WindEastMs, double WindNorthMs,
    double ExtinctionPerM, double CellM);

/// <summary>
/// Shape of one layer at a place, for the picture. <see cref="Inside"/> is the distance from the rim in
/// units of the pattern: 0 at the rim, 1 where the cloud reaches its full height, negative in the gaps.
/// <see cref="TopM"/> is that full height; at <see cref="Inside"/> x the top stands at
/// <see cref="CloudFieldModel.Dome"/> of it.
/// </summary>
public readonly record struct CloudShape(int Slot, CloudType Type, double Inside, double BaseM, double TopM);

/// <summary>
/// The shared cloud field (spec 0082): which cloud is at a place, height and time. A pure function of
/// the preset, the session seed and simulation time, so the picture, AI, flak, server and clients get
/// the same answer. Positions are game grid metres with height above sea level.
/// <para>
/// A node every 8 km and 120 s holds the blended regions; the cloud pattern is evaluated per question.
/// Nodes depend only on their index, so the caches never change an answer. An instance is not
/// thread-safe: use one per thread. Queries do not allocate.
/// </para>
/// </summary>
public sealed partial class CloudFieldModel
{
    /// <summary>Layers per place, without storm cells.</summary>
    public const int Slots = 6;

    /// <summary>Size of the result span for <see cref="SampleColumn"/>.</summary>
    public const int MaxColumnLayers = Slots + 2;

    public const double NodeM = 8_000.0;
    public const double NodeSec = 120.0;

    /// <summary>Horizontal step of <see cref="OpticalDepth"/>; the pattern holds nothing smaller.</summary>
    public const double LineStepM = 250.0;

    /// <summary>Step for lines longer than <see cref="LongLineM"/>, to keep the cost of one question bounded.</summary>
    public const double LongLineStepM = 500.0;

    public const double LongLineM = 10_000.0;

    /// <summary>Smallest element of the pattern. Finer types are drawn as patches of elements.</summary>
    public const double MinPatternCellM = 250.0;

    private const int NodeCache = 4096;
    private const int TileCache = 256;
    private const double MinCover = 0.005;
    private const double MaxWindMs = 38.0;    // as RegionalWeatherMap
    private const double SteeringHeightM = 3_000.0;
    private const double EdgeGain = 4.0;      // full density a quarter of a standard deviation inside
    private const double PatchPerElement = 20.0;
    private const double MaxCellChange = 2.0; // larger clouds need another pattern

    /// <summary>Heaps reach their full height this far from the rim, so that small ones stay low.</summary>
    public const double HeapReach = 1.8;

    // Base heights that belong to the slots: fog, low, low heaps, middle, upper middle, high.
    private static readonly double[] SlotBaseM = [0.0, 600.0, 1_400.0, 3_500.0, 5_000.0, 8_500.0];

    // Cloud that a front brings where the map has none; same heights as RegionalWeatherMap.
    private static readonly (int Slot, CloudType Type, double BaseM, double TopM)[] FrontLayers =
    [
        (2, CloudType.Nimbostratus, 650.0, 2_600.0),
        (3, CloudType.Altostratus, 3_100.0, 6_800.0),
        (5, CloudType.Cirrostratus, 7_600.0, 9_600.0),
    ];

    private struct Pattern
    {
        public CloudTypeSpec Spec;
        public CloudOrganisation Organisation;
        public double CellM, CosA, SinA, MinFill, Reach;
        public ulong Seed;
        public int Field; // patterns with the same number have their clouds at the same places
    }

    // One slot of a region, of the baseline outside all regions, or of a node. At a node, heights and
    // wind are averages weighted by cover.
    private struct SlotLayer
    {
        public double Cover, BaseM, TopM, Extinction, WindE, WindN, BaseVariationM, TopVariationM;
        public double RainMmH; // below the middle of a cloud
        public int Pattern;
    }

    private sealed class Tile
    {
        public long X = long.MinValue, Y, T;
        public readonly SlotLayer[] Corners = new SlotLayer[8 * Slots];
        public readonly double[] LowestM = new double[Slots];
        public readonly double[] HighestM = new double[Slots];
        public readonly double[] RainMmH = new double[Slots]; // most at any corner
        public readonly StormSeed[] Storms = new StormSeed[MaxStormsPerTile];
        public int StormCount;
        public double StormLowestM, StormHighestM;
    }

    private readonly CloudTypeCatalog _catalog;
    private readonly GridToGeodetic _toGeodetic;
    private readonly ValleyFloorMap? _floors;
    private readonly ulong _seed;
    private readonly WeatherRegion[] _regions;
    private readonly SynopticSystem[] _systems;
    private readonly double[] _unitX, _unitY, _unitZ, _cosOuter;
    private readonly WeatherTimeline? _timeline;
    private readonly RegionalWeatherDynamics _dynamics;

    // [source * Slots + slot]: the regions and then the baseline, or the keys of the timeline.
    private readonly SlotLayer[] _sources;
    private readonly StormSource[] _stormSources;
    private readonly Pattern[] _patterns;
    private readonly int _frontPattern;
    private readonly bool _hasStorms;
    private readonly double _shearExponent, _gradientHeightM;

    private readonly long[] _nodeX = new long[NodeCache], _nodeY = new long[NodeCache], _nodeT = new long[NodeCache];
    private readonly SlotLayer[] _nodes = new SlotLayer[NodeCache * Slots];
    private readonly StormNode[] _stormNodes = new StormNode[NodeCache];
    private readonly Tile[] _tiles = new Tile[TileCache];
    private Tile _lastTile;

    /// <param name="floors">Ground on which fog lies; without it fog lies at the height of the sea.</param>
    public CloudFieldModel(
        WeatherPreset preset, CloudTypeCatalog catalog, ulong sessionSeed, GridToGeodetic toGeodetic,
        ValleyFloorMap? floors = null)
    {
        ArgumentNullException.ThrowIfNull(preset);
        ArgumentNullException.ThrowIfNull(catalog);
        ArgumentNullException.ThrowIfNull(toGeodetic);
        _catalog = catalog;
        _toGeodetic = toGeodetic;
        _floors = floors;
        _seed = sessionSeed;
        _shearExponent = preset.ShearExponent;
        _gradientHeightM = preset.GradientHeightM;

        _timeline = preset.Timeline;
        _dynamics = preset.Dynamics;
        int n = _timeline?.Keys.Count - 1 ?? preset.Regions.Count;
        _regions = [.. preset.Regions];
        _systems = [.. preset.SynopticSystems];
        (_unitX, _unitY, _unitZ, _cosOuter) = (new double[n], new double[n], new double[n], new double[n]);
        _sources = new SlotLayer[(n + 1) * Slots];
        _stormSources = new StormSource[n + 1];
        _frontPattern = (n + 1) * Slots;
        _patterns = new Pattern[_frontPattern + Slots];
        for (int i = 0; i < _regions.Length; i++)
        {
            WeatherRegion r = _regions[i];
            ToUnit(r.LatDeg, r.LonDeg, out _unitX[i], out _unitY[i], out _unitZ[i]);
            _cosOuter[i] = DeterministicMath.Cos(r.OuterRadiusKm / RegionalWeatherMap.EarthRadiusKm);
            AddSource(i, [.. r.CloudLayers], r.PrecipitationIntensity, r.ThunderstormActivity,
                h => r.WindAt(h, h));
        }

        if (_timeline is not null)
        {
            for (int i = 0; i <= n; i++)
            {
                WeatherPreset state = _timeline.Keys[i].State;
                AddSource(i, [.. state.CloudLayers], state.PrecipitationIntensity, state.ThunderstormActivity,
                    h => state.WindAt(h, h));
                ShareFields(i);
            }
        }
        else
        {
            CloudLayerSpec[] baseline = [.. preset.CloudLayers];
            if (n == 0 && !baseline.Any(l => l.Coverage > VolumetricCloudModel.MinActiveCoverage)
                && VolumetricCloudModel.TryGetFallbackUniformClouds(
                    preset.Name, out CloudLayerSpec low, out CloudLayerSpec mid, out CloudLayerSpec high))
            {
                baseline = [low, mid, high];
            }

            AddSource(n, baseline, preset.PrecipitationIntensity, preset.ThunderstormActivity,
                h => preset.WindAt(h, h));
        }

        foreach ((int slot, CloudType type, double baseM, double topM) in FrontLayers)
        {
            _patterns[_frontPattern + slot] = CreatePattern(
                catalog.Resolve(new CloudLayerSpec(baseM, topM, 1.0), type, preset.SurfaceWindDirectionDeg),
                _frontPattern + slot);
        }

        Array.Fill(_nodeX, long.MinValue);
        for (int i = 0; i < TileCache; i++)
        {
            _tiles[i] = new Tile();
        }

        _lastTile = _tiles[0];
        _hasStorms = _systems.Length > 0 || _stormSources.Any(s => s.Activity > 0.0);
        HasClouds = _hasStorms || _sources.Any(s => s.Cover > 0.0);
        _ = CloudPattern.Threshold(0.5); // builds the pattern tables now, not at the first question
    }

    /// <summary>False when no place can ever have cloud; every query then returns nothing.</summary>
    public bool HasClouds { get; }

    /// <summary>
    /// All clouds above a place, from low to high slots and then the storm cell and its anvil.
    /// Returns their number, at most <see cref="MaxColumnLayers"/>.
    /// </summary>
    public int SampleColumn(double eastM, double northM, double timeSec, Span<CloudColumnLayer> result)
    {
        if (!TryLocate(eastM, northM, timeSec, out Tile tile, out Place at))
        {
            return 0;
        }

        int count = 0;
        for (int slot = 0; slot < Slots; slot++)
        {
            if (tile.HighestM[slot] > 0.0 && TryLayer(tile, slot, in at, double.MinValue, double.MaxValue, out CloudColumnLayer layer))
            {
                result[count++] = layer;
            }
        }

        if (tile.StormCount > 0)
        {
            SampleStorms(tile, in at, out CloudColumnLayer tower, out CloudColumnLayer anvil);
            if (tower.OpticalDepth > 0.0)
            {
                result[count++] = tower;
            }

            if (anvil.OpticalDepth > 0.0)
            {
                result[count++] = anvil;
            }
        }

        return count;
    }

    /// <summary>
    /// Shapes of all layers with cloud somewhere near, also where the place itself is in a gap; at most
    /// <see cref="MaxColumnLayers"/>. The clouds are the same as those of <see cref="SampleColumn"/>.
    /// </summary>
    public int SampleShapes(double eastM, double northM, double timeSec, Span<CloudShape> result)
    {
        if (!TryLocate(eastM, northM, timeSec, out Tile tile, out Place at))
        {
            return 0;
        }

        int count = 0;
        for (int slot = 0; slot < Slots; slot++)
        {
            if (tile.HighestM[slot] > 0.0 && TryShape(
                    tile, slot, in at, double.MinValue, double.MaxValue, -1.0, out LayerShape shape))
            {
                result[count++] = new CloudShape(slot, shape.Type, shape.Inside, shape.BaseM, shape.FullTopM);
            }
        }

        return tile.StormCount > 0 ? AddStormShapes(tile, in at, result, count) : count;
    }

    /// <summary>
    /// Height of the cloud top as a share of the full height, <paramref name="inside"/> the cloud.
    /// Round like a dome; <paramref name="rim"/> is the share at the very rim.
    /// </summary>
    public static double Dome(double inside, double rim)
    {
        double left = 1.0 - DeterministicMath.Clamp(inside, 0.0, 1.0);
        return rim + (1.0 - rim) * (1.0 - left * left * left);
    }

    /// <summary>
    /// Average layers around a place without the cloud pattern and without storm cells; at most
    /// <see cref="Slots"/>. For the picture, which needs heights and types also between clouds.
    /// </summary>
    public int SampleSurroundings(double eastM, double northM, double timeSec, Span<CloudSurroundings> result)
    {
        if (!TryLocate(eastM, northM, timeSec, out Tile tile, out Place at))
        {
            return 0;
        }

        int count = 0;
        for (int slot = 0; slot < Slots; slot++)
        {
            double cover = 0.0, bas = 0.0, top = 0.0, windE = 0.0, windN = 0.0, most = 0.0, ext = 0.0;
            int pattern = 0;
            for (int i = 0; i < 8; i++)
            {
                ref readonly SlotLayer c = ref tile.Corners[slot * 8 + i];
                double w = ((i & 1) != 0 ? at.Fx : 1.0 - at.Fx) * ((i & 2) != 0 ? at.Fy : 1.0 - at.Fy)
                    * ((i & 4) != 0 ? at.Ft : 1.0 - at.Ft) * c.Cover;
                cover += w;
                bas += w * c.BaseM;
                top += w * c.TopM;
                windE += w * c.WindE;
                windN += w * c.WindN;
                ext += w * c.Extinction;
                if (w > most)
                {
                    (most, pattern) = (w, c.Pattern);
                }
            }

            if (cover > MinCover)
            {
                double inv = 1.0 / cover;
                double lift = cover * FogLift(slot, in at, out _);
                (bas, top) = (bas + lift, top + lift);
                result[count++] = new CloudSurroundings(
                    slot, _patterns[pattern].Spec.Type, cover, bas * inv, top * inv, windE * inv, windN * inv,
                    ext * inv, _patterns[pattern].CellM);
            }
        }

        return count;
    }

    /// <summary>Extinction (1/m) at a point.</summary>
    public double ExtinctionAt(Vec3 gridPoint, double timeSec) =>
        TryLocate(gridPoint.X, gridPoint.Y, timeSec, out Tile tile, out Place at)
            ? MeanExtinction(tile, in at, gridPoint.Z, gridPoint.Z)
            : 0.0;

    /// <summary>
    /// Optical depth between two points. Stops as soon as <paramref name="stopAt"/> is reached, so a
    /// result at or above it means only "at least that much".
    /// </summary>
    public double OpticalDepth(Vec3 a, Vec3 b, double timeSec, double stopAt = double.PositiveInfinity)
    {
        Vec3 d = b - a;
        double length = d.Length;
        double flat = DeterministicMath.Sqrt(d.X * d.X + d.Y * d.Y);
        if (!HasClouds || !(length > 0.0) || !double.IsFinite(length))
        {
            return 0.0;
        }

        int steps = 1 + (int)DeterministicMath.Min(flat / (flat > LongLineM ? LongLineStepM : LineStepM), 4_000.0);
        double depth = 0.0;
        for (int i = 0; i < steps && depth < stopAt; i++)
        {
            double s = (i + 0.5) / steps;
            if (TryLocate(a.X + d.X * s, a.Y + d.Y * s, timeSec, out Tile tile, out Place at))
            {
                depth += MeanExtinction(tile, in at, a.Z + d.Z * i / steps, a.Z + d.Z * (i + 1) / steps) * length / steps;
            }
        }

        return depth;
    }

    /// <summary>Extinction of one column layer at a height.</summary>
    public double ExtinctionAt(in CloudColumnLayer layer, double heightMslM) =>
        MeanExtinction(in layer, heightMslM, heightMslM);

    private readonly record struct Place(double EastM, double NorthM, double TimeSec, double Fx, double Fy, double Ft);

    private bool TryLocate(double eastM, double northM, double timeSec, out Tile tile, out Place at)
    {
        double x = eastM / NodeM, y = northM / NodeM, t = timeSec / NodeSec;
        const double limit = 1e7; // far outside any map; also rejects NaN
        if (!HasClouds || !(DeterministicMath.Abs(x) < limit) || !(DeterministicMath.Abs(y) < limit)
            || !(DeterministicMath.Abs(t) < limit))
        {
            tile = _lastTile;
            at = default;
            return false;
        }

        double ix = DeterministicMath.Floor(x), iy = DeterministicMath.Floor(y), it = DeterministicMath.Floor(t);
        at = new Place(eastM, northM, timeSec, x - ix, y - iy, t - it);
        tile = GetTile((long)ix, (long)iy, (long)it);
        return true;
    }

    // Mean extinction over a range of heights in one column.
    private double MeanExtinction(Tile tile, in Place at, double z0, double z1)
    {
        double low = DeterministicMath.Min(z0, z1), high = DeterministicMath.Max(z0, z1);
        double sum = 0.0;
        for (int slot = 0; slot < Slots; slot++)
        {
            if (high >= tile.LowestM[slot] && low <= tile.HighestM[slot]
                && TryLayer(tile, slot, in at, low, high, out CloudColumnLayer layer))
            {
                sum += MeanExtinction(in layer, low, high);
            }
        }

        if (tile.StormCount > 0 && high >= tile.StormLowestM && low <= tile.StormHighestM)
        {
            SampleStorms(tile, in at, out CloudColumnLayer tower, out CloudColumnLayer anvil);
            sum += MeanExtinction(in tower, low, high) + MeanExtinction(in anvil, low, high);
        }

        return sum;
    }

    private double MeanExtinction(in CloudColumnLayer layer, double low, double high)
    {
        if (layer.ExtinctionPerM <= 0.0 || high < layer.BaseM || low > layer.TopM)
        {
            return 0.0;
        }

        CloudTypeSpec first = _catalog[layer.Type];
        CloudTypeSpec second = _catalog[layer.SecondType];
        double thickness = layer.TopM - layer.BaseM;
        double range = high - low;
        double p0 = (low - layer.BaseM) / thickness;
        if (range < 1.0)
        {
            double middle = p0 + 0.5 * range / thickness;
            return layer.ExtinctionPerM * DeterministicMath.Lerp(
                first.RelativeDensityAt(middle), second.RelativeDensityAt(middle), layer.SecondShare);
        }

        double p1 = (high - layer.BaseM) / thickness;
        double mean = DeterministicMath.Lerp(
            first.DensityBelow(p1) - first.DensityBelow(p0),
            second.DensityBelow(p1) - second.DensityBelow(p0),
            layer.SecondShare);
        return layer.ExtinctionPerM * mean * thickness / range;
    }

    private CloudColumnLayer CreateLayer(
        int slot, CloudType type, CloudType second, double secondShare, double baseM, double topM, double extinction)
    {
        double mean = DeterministicMath.Lerp(
            _catalog[type].DensityBelow(1.0), _catalog[second].DensityBelow(1.0), secondShare);
        return new CloudColumnLayer(
            slot, type, second, secondShare, baseM, topM, extinction, extinction * mean * (topM - baseM));
    }

    private readonly record struct LayerShape(
        CloudType Type, CloudType SecondType, double SecondShare, double Inside, double Rim, double Reach,
        double BaseM, double FullTopM, double TopBumpM, double ExtinctionPerM, double RainMmH);

    // False without cloud between the two heights.
    private bool TryLayer(Tile tile, int slot, in Place at, double low, double high, out CloudColumnLayer layer)
    {
        if (!TryShape(tile, slot, in at, low, high, 0.0, out LayerShape s))
        {
            layer = default;
            return false;
        }

        double topM = s.BaseM + (s.FullTopM - s.TopBumpM - s.BaseM) * Dome(s.Inside / s.Reach, s.Rim) + s.TopBumpM;
        layer = CreateLayer(
            slot, s.Type, s.SecondType, s.SecondShare, s.BaseM, DeterministicMath.Max(topM, s.BaseM + 20.0),
            s.ExtinctionPerM * DeterministicMath.Min(1.0, s.Inside * EdgeGain));
        return true;
    }

    // False without the layer between the two heights, or when the place is not more than
    // leastInside in a cloud. The costly pattern is only asked when it matters.
    private bool TryShape(
        Tile tile, int slot, in Place at, double low, double high, double leastInside, out LayerShape shape)
    {
        shape = default;
        ReadOnlySpan<SlotLayer> corners = tile.Corners.AsSpan(slot * 8, 8);
        double x0 = 1.0 - at.Fx, y0 = 1.0 - at.Fy, t0 = 1.0 - at.Ft;
        double cover = 0.0, bas = 0.0, top = 0.0, ext = 0.0, windE = 0.0, windN = 0.0, baseVar = 0.0, topVar = 0.0;
        double rain = 0.0;
        Span<int> ids = stackalloc int[8];
        Span<double> weights = stackalloc double[8];
        int found = 0;
        for (int i = 0; i < 8; i++)
        {
            ref readonly SlotLayer c = ref corners[i];
            double w = ((i & 1) != 0 ? at.Fx : x0) * ((i & 2) != 0 ? at.Fy : y0) * ((i & 4) != 0 ? at.Ft : t0) * c.Cover;
            if (w <= 0.0)
            {
                continue;
            }

            cover += w;
            bas += w * c.BaseM;
            top += w * c.TopM;
            ext += w * c.Extinction;
            windE += w * c.WindE;
            windN += w * c.WindN;
            baseVar += w * c.BaseVariationM;
            topVar += w * c.TopVariationM;
            rain += w * c.RainMmH;
            int p = 0;
            while (p < found && ids[p] != c.Pattern)
            {
                p++;
            }

            if (p == found)
            {
                ids[found] = c.Pattern;
                weights[found++] = 0.0;
            }

            weights[p] += w;
        }

        if (cover <= MinCover)
        {
            return false;
        }

        double inv = 1.0 / cover;
        double lift = FogLift(slot, in at, out double drained);
        if (high - lift < (bas - baseVar) * inv || low - lift > (top + baseVar + topVar) * inv + 20.0)
        {
            return false;
        }

        windE *= inv;
        windN *= inv;

        // Two patterns blend where regions meet; choosing the nearest one would leave a straight seam.
        PickTwo(ids[..found], weights[..found], out int first, out int second, out double secondShare);
        ref readonly Pattern a = ref _patterns[first];
        ref readonly Pattern b = ref _patterns[second];
        double value = PatternValue(in a, in at, windE, windN);
        if (secondShare > 0.0 && b.Field != a.Field)
        {
            double firstShare = 1.0 - secondShare;
            value = (firstShare * value + secondShare * PatternValue(in b, in at, windE, windN))
                / DeterministicMath.Sqrt(firstShare * firstShare + secondShare * secondShare);
        }

        double inside = value - CloudPattern.Threshold(cover) - drained;
        if (inside <= leastInside)
        {
            return false;
        }

        // The size of the noise must not be blended: far from the origin that would tear it apart.
        ulong seed = _seed + (ulong)slot;
        double baseNoise = VariationNoise(in a, in at, seed + 501UL), topNoise = VariationNoise(in a, in at, seed + 601UL);
        if (secondShare > 0.0 && b.CellM != a.CellM)
        {
            baseNoise = DeterministicMath.Lerp(baseNoise, VariationNoise(in b, in at, seed + 501UL), secondShare);
            topNoise = DeterministicMath.Lerp(topNoise, VariationNoise(in b, in at, seed + 601UL), secondShare);
        }

        double baseM = bas * inv + lift + baseVar * inv * Unit(baseNoise);
        double bumpM = topVar * inv * Unit(topNoise);
        shape = new LayerShape(
            a.Spec.Type, b.Spec.Type, secondShare, inside, DeterministicMath.Lerp(a.MinFill, b.MinFill, secondShare),
            DeterministicMath.Lerp(a.Reach, b.Reach, secondShare),
            baseM, baseM + (top - bas) * inv + bumpM, bumpM, ext * inv, rain * inv);
        return true;
    }

    /// <summary>Fog and the lowest scud: their heights count from the valley floor, all others from the sea.</summary>
    public const int FogSlot = 0;

    private const double DrainedSlope = 0.05; // from here on fog runs down to the valley (estimate)

    private double FogLift(int slot, in Place at, out double drained)
    {
        drained = 0.0;
        if (slot != FogSlot || _floors is null)
        {
            return 0.0;
        }

        double floorM = _floors.At(at.EastM, at.NorthM, out double slope);
        drained = DeterministicMath.Max(0.0, slope / DrainedSlope - 1.0);
        return floorM;
    }

    private static double VariationNoise(in Pattern p, in Place at, ulong seed)
    {
        double wavelength = 1.0 / (2.0 * p.CellM);
        return CloudPattern.Noise(at.EastM * wavelength, at.NorthM * wavelength, seed);
    }

    private static double Unit(double noise) => DeterministicMath.Clamp(1.6 * noise, -1.0, 1.0);

    private static double PatternValue(in Pattern p, in Place at, double windE, double windN) =>
        CloudPattern.Value(p.Organisation, at.EastM, at.NorthM, windE, windN, p.CellM, p.CosA, p.SinA, p.Seed, at.TimeSec);

    // Subtracting the third weight keeps the result continuous where the second and third swap places.
    private static void PickTwo(
        ReadOnlySpan<int> ids, ReadOnlySpan<double> weights, out int first, out int second, out double secondShare)
    {
        int a = 0, b = -1;
        double third = 0.0;
        for (int p = 1; p < ids.Length; p++)
        {
            int loser = p;
            if (weights[p] > weights[a])
            {
                (a, b, loser) = (p, a, b);
            }
            else if (b < 0 || weights[p] > weights[b])
            {
                (b, loser) = (p, b);
            }

            if (loser >= 0)
            {
                third = DeterministicMath.Max(third, weights[loser]);
            }
        }

        first = second = ids[a];
        secondShare = 0.0;
        double sum = b < 0 ? 0.0 : weights[a] + weights[b] - 2.0 * third;
        if (sum > 1e-12)
        {
            second = ids[b];
            secondShare = (weights[b] - third) / sum;
        }
    }

    private Tile GetTile(long ix, long iy, long it)
    {
        Tile tile = _lastTile;
        if (tile.X == ix && tile.Y == iy && tile.T == it)
        {
            return tile;
        }

        tile = _tiles[(int)((ulong)(ix * 13 + iy * 197 + it * 31) & (TileCache - 1))];
        _lastTile = tile;
        if (tile.X == ix && tile.Y == iy && tile.T == it)
        {
            return tile;
        }

        (tile.X, tile.Y, tile.T) = (ix, iy, it);
        Array.Fill(tile.LowestM, double.MaxValue);
        Array.Clear(tile.HighestM);
        Array.Clear(tile.RainMmH);
        for (int c = 0; c < 8; c++)
        {
            int node = GetNode(ix + (c & 1), iy + ((c >> 1) & 1), it + (c >> 2));
            for (int slot = 0; slot < Slots; slot++)
            {
                ref readonly SlotLayer layer = ref _nodes[node * Slots + slot];
                tile.Corners[slot * 8 + c] = layer;
                if (layer.Cover > 0.0)
                {
                    tile.LowestM[slot] = DeterministicMath.Min(tile.LowestM[slot], layer.BaseM - layer.BaseVariationM);
                    tile.HighestM[slot] = DeterministicMath.Max(
                        tile.HighestM[slot], layer.TopM + layer.BaseVariationM + layer.TopVariationM + 20.0);
                    tile.RainMmH[slot] = DeterministicMath.Max(tile.RainMmH[slot], layer.RainMmH);
                }
            }
        }

        if (_floors is not null && tile.HighestM[FogSlot] > 0.0)
        {
            _floors.Range(ix * NodeM, iy * NodeM, NodeM, out double lowestM, out double highestM);
            tile.LowestM[FogSlot] += lowestM;
            tile.HighestM[FogSlot] += highestM;
        }

        CollectStorms(tile);
        return tile;
    }

    private int GetNode(long ix, long iy, long it)
    {
        int slot = (int)((ulong)(ix * 73 + iy * 1021 + it * 7919) & (NodeCache - 1));
        if (_nodeX[slot] != ix || _nodeY[slot] != iy || _nodeT[slot] != it)
        {
            BuildNode(ix * NodeM, iy * NodeM, it * NodeSec, _nodes.AsSpan(slot * Slots, Slots), out _stormNodes[slot]);
            (_nodeX[slot], _nodeY[slot], _nodeT[slot]) = (ix, iy, it);
        }

        return slot;
    }

    private void BuildNode(double eastM, double northM, double timeSec, Span<SlotLayer> layers, out StormNode storm)
    {
        _toGeodetic(eastM, northM, out double lat, out double lon);

        // Rounded, so a last-digit difference between platforms in the map projection cannot reach a result.
        lat = DeterministicMath.Floor(lat * 1e7 + 0.5) * 1e-7;
        lon = DeterministicMath.Floor(lon * 1e7 + 0.5) * 1e-7;
        if (_timeline is not null)
        {
            BuildTimelineNode(lat, lon, timeSec, layers, out storm);
            return;
        }

        double evalLat = lat;
        double evalLon = lon;
        bool hasDynamics = _dynamics.IsActive && timeSec != 0.0;
        if (hasDynamics)
        {
            _dynamics.AdvectLookup(lat, lon, timeSec, out evalLat, out evalLon);
        }

        ToUnit(evalLat, evalLon, out double x, out double y, out double z);

        Span<int> active = stackalloc int[RegionalWeatherMap.MaxRegions];
        Span<double> influence = stackalloc double[RegionalWeatherMap.MaxRegions];
        int count = 0;
        double total = 0.0, outside = 1.0;
        for (int i = 0; i < _regions.Length; i++)
        {
            double dot = x * _unitX[i] + y * _unitY[i] + z * _unitZ[i];
            if (dot <= _cosOuter[i])
            {
                continue;
            }

            double falloff = _regions[i].FalloffAtDistanceKm(RegionalWeatherMap.EarthRadiusKm * DeterministicMath.Acos(dot));
            if (falloff > 0.0)
            {
                outside *= 1.0 - falloff;
                active[count] = i;
                influence[count] = falloff * _regions[i].Weight;
                total += influence[count++];
            }
        }

        layers.Clear();
        storm = default;
        Span<double> strongest = stackalloc double[Slots];
        strongest.Clear();
        Vec3 steering = Vec3.Zero;
        if (total <= 0.0)
        {
            outside = 1.0;
        }
        else
        {
            for (int k = 0; k < count; k++)
            {
                AddToNode(active[k], (1.0 - outside) * influence[k] / total, layers, strongest, ref storm, ref steering);
            }
        }

        AddToNode(_regions.Length, outside, layers, strongest, ref storm, ref steering);
        FinishNode(layers);
        storm.Finish();
        if (_systems.Length > 0)
        {
            ApplyPressureSystems(evalLat, evalLon, timeSec, layers, strongest, ref storm, ref steering);
        }

        if (hasDynamics)
        {
            DynamicsModulation mod = _dynamics.EvaluateModulation(lat, lon, timeSec);
            RegionalWeatherDynamics.ApplyWind(steering.X, steering.Y, in mod, MaxWindMs, out double sE, out double sN);
            steering = new Vec3(sE, sN, 0.0);
            for (int slot = 0; slot < Slots; slot++)
            {
                ref SlotLayer layer = ref layers[slot];
                if (layer.Cover > 0.0)
                {
                    layer.Cover = RegionalWeatherDynamics.ApplyCloudCoverage(layer.Cover, layer.BaseM, in mod);
                    layer.RainMmH *= mod.PrecipScale;
                    RegionalWeatherDynamics.ApplyWind(layer.WindE, layer.WindN, in mod, MaxWindMs, out layer.WindE, out layer.WindN);
                }
            }

            storm.Activity = DeterministicMath.Clamp(storm.Activity * mod.StormScale, 0.0, 1.0);
        }

        storm.SetWind(steering);
    }

    private void BuildTimelineNode(double lat, double lon, double timeSec, Span<SlotLayer> layers, out StormNode storm)
    {
        layers.Clear();
        storm = default;
        Span<double> strongest = stackalloc double[Slots];
        strongest.Clear();
        Vec3 steering = Vec3.Zero;
        _timeline!.Locate(lat, lon, timeSec, out int first, out int second, out double share);
        AddToNode(first, 1.0 - share, layers, strongest, ref storm, ref steering, fade: true);
        AddToNode(second, share, layers, strongest, ref storm, ref steering, fade: true);
        FinishNode(layers);
        for (int slot = 0; slot < Slots; slot++)
        {
            double most = DeterministicMath.Max(
                _sources[first * Slots + slot].Cover, _sources[second * Slots + slot].Cover);
            layers[slot].Cover = DeterministicMath.Min(layers[slot].Cover, most);
        }

        storm.Finish();
        storm.SetWind(steering);
    }

    private static void FinishNode(Span<SlotLayer> layers)
    {
        for (int slot = 0; slot < Slots; slot++)
        {
            ref SlotLayer layer = ref layers[slot];
            if (layer.Cover <= 0.0)
            {
                continue;
            }

            double inv = 1.0 / layer.Cover;
            layer.BaseM *= inv;
            layer.TopM *= inv;
            layer.Extinction *= inv;
            layer.WindE *= inv;
            layer.WindN *= inv;
            layer.BaseVariationM *= inv;
            layer.TopVariationM *= inv;
            layer.RainMmH *= inv;
        }
    }

    private void AddToNode(
        int source, double share, Span<SlotLayer> layers, Span<double> strongest, ref StormNode storm, ref Vec3 steering,
        bool fade = false)
    {
        if (share <= 0.0)
        {
            return;
        }

        ref readonly StormSource s = ref _stormSources[source];
        storm.Add(in s, share);
        steering += s.SteeringWind * share;
        for (int slot = 0; slot < Slots; slot++)
        {
            ref readonly SlotLayer from = ref _sources[source * Slots + slot];
            double w = from.Cover * (fade ? WeatherTimeline.FadeShare(from.Cover, share) : share);
            if (w <= 0.0)
            {
                continue;
            }

            ref SlotLayer to = ref layers[slot];
            to.Cover += w;
            to.BaseM += w * from.BaseM;
            to.TopM += w * from.TopM;
            to.Extinction += w * from.Extinction;
            to.WindE += w * from.WindE;
            to.WindN += w * from.WindN;
            to.BaseVariationM += w * from.BaseVariationM;
            to.TopVariationM += w * from.TopVariationM;
            to.RainMmH += w * from.RainMmH;
            if (w > strongest[slot])
            {
                strongest[slot] = w;
                to.Pattern = from.Pattern;
            }
        }
    }

    // Same rules as RegionalWeatherMap.ApplySynopticModulation, applied to the separate layers.
    private void ApplyPressureSystems(
        double lat, double lon, double timeSec, Span<SlotLayer> layers, Span<double> strongest,
        ref StormNode storm, ref Vec3 steering)
    {
        SynopticFieldSample syn = SynopticFieldModel.EvaluateAt(_systems, lat, lon, timeSec);
        steering = TurnWind(steering, SteeringHeightM, in syn);
        for (int slot = 0; slot < Slots; slot++)
        {
            ref SlotLayer layer = ref layers[slot];
            if (layer.Cover > 0.0)
            {
                bool high = layer.BaseM >= CloudTypeClassifier.HighBandBaseM;
                layer.Cover *= 1.0 - syn.DrySlotSuppress * (high ? 0.72 : 0.88);
                Vec3 wind = TurnWind(new Vec3(layer.WindE, layer.WindN, 0.0), 0.5 * (layer.BaseM + layer.TopM), in syn);
                (layer.WindE, layer.WindN) = (wind.X, wind.Y);
            }
        }

        AddFront(0, 0, 3, syn.CommaCloudAdd > 0.01 ? syn.CommaCloudAdd * 0.94 : 0.0, layers, strongest, steering);
        AddFront(1, 3, 5, syn.CommaCloudAdd > 0.01 ? syn.CommaCloudAdd * 0.86 : 0.0, layers, strongest, steering);
        AddFront(2, 5, 6, syn.HighCloudAdd > 0.01 ? syn.HighCloudAdd * 0.88 : 0.0, layers, strongest, steering);
        storm.Activity = DeterministicMath.Max(
            storm.Activity * (1.0 - syn.DrySlotSuppress * 0.92), syn.StormBoost);
    }

    private Vec3 TurnWind(Vec3 wind, double heightM, in SynopticFieldSample syn)
    {
        if (syn.VortexWeight <= 1e-6)
        {
            return wind;
        }

        double scale = DeterministicMath.Pow(
            DeterministicMath.Clamp(heightM, 0.0, _gradientHeightM) / WeatherPreset.ReferenceHeightM, _shearExponent);
        var turned = new Vec3(
            DeterministicMath.Lerp(wind.X, syn.VortexWindEastMs * scale, syn.VortexWeight),
            DeterministicMath.Lerp(wind.Y, syn.VortexWindNorthMs * scale, syn.VortexWeight),
            0.0);
        double speed = turned.Length;
        return speed > MaxWindMs ? turned * (MaxWindMs / speed) : turned;
    }

    // Raises the cover of one height band to what the front brings.
    private void AddFront(
        int front, int fromSlot, int toSlot, double cover, Span<SlotLayer> layers, Span<double> strongest, Vec3 wind)
    {
        (int slot, CloudType type, double baseM, double topM) = FrontLayers[front];
        double othersClear = 1.0;
        for (int i = fromSlot; i < toSlot; i++)
        {
            othersClear *= i == slot ? 1.0 : 1.0 - DeterministicMath.Clamp(layers[i].Cover, 0.0, 1.0);
        }

        ref SlotLayer layer = ref layers[slot];
        double wanted = othersClear > 1e-6 ? 1.0 - (1.0 - cover) / othersClear : 0.0;
        double added = wanted - layer.Cover;
        if (added <= 0.0)
        {
            return;
        }

        CloudTypeSpec spec = _catalog[type];
        if (layer.Cover <= MinCover)
        {
            layer.BaseM = baseM;
            layer.TopM = topM;
            layer.Extinction = spec.ExtinctionPerM;
            layer.WindE = wind.X;
            layer.WindN = wind.Y;
            layer.BaseVariationM = spec.BaseVariationM;
            layer.TopVariationM = spec.TopVariationM;
            layer.RainMmH = spec.RainRateMmH.Typical;
        }

        if (added > strongest[slot])
        {
            layer.Extinction = spec.ExtinctionPerM;
            layer.RainMmH = spec.RainRateMmH.Typical;
            layer.Pattern = _frontPattern + slot;
        }

        layer.Cover = wanted;
    }

    private void AddSource(
        int source, CloudLayerSpec[] all, double precipitation, double thunder, Func<double, Vec3> windAt)
    {
        CloudLayerSpec[] layers = SelectLayers(all);
        var types = new CloudType[layers.Length];
        CloudTypeClassifier.Classify(layers, precipitation, thunder, types);
        _stormSources[source] = CreateStormSource(layers, types, thunder, windAt(SteeringHeightM));

        // In a timeline a kind of cloud keeps its slot, so that it rises and grows instead of a second
        // cloud appearing above it. Families start at 1; 0 is a slot without cloud.
        Span<int> slots = stackalloc int[Slots], kinds = stackalloc int[Slots], before = stackalloc int[Slots];
        before.Clear();
        for (int i = 0; i < layers.Length; i++)
        {
            kinds[i] = 1 + (int)_catalog[types[i]].Family;
        }

        for (int slot = 0; slot < Slots && _timeline is not null && source > 0; slot++)
        {
            int last = (source - 1) * Slots + slot;
            before[slot] = _sources[last].Cover > 0.0 ? 1 + (int)_patterns[last].Spec.Family : 0;
        }

        AssignSlots(layers, slots, kinds, before);
        int stormPattern = -1;
        for (int i = 0; i < layers.Length; i++)
        {
            bool isStorm = CloudTypes.IsStorm(types[i]);
            Vec3 surface = windAt(WeatherPreset.ReferenceHeightM);

            // The low and middle layer of one thunderstorm are one tower: same wind and same pattern.
            Vec3 wind = windAt(isStorm ? SteeringHeightM : 0.5 * (layers[i].BaseMslM + layers[i].TopMslM));
            Vec3 along = wind.Length > 0.5 ? wind : surface;
            double from = DeterministicMath.Atan2(-along.X, -along.Y) / DeterministicMath.DegToRad;
            ResolvedCloudLayer r = _catalog.Resolve(in layers[i], types[i], from);
            int pattern = source * Slots + slots[i];
            _patterns[pattern] = CreatePattern(in r, pattern);
            if (isStorm)
            {
                stormPattern = stormPattern < 0 ? pattern : stormPattern;
            }

            _sources[source * Slots + slots[i]] = new SlotLayer
            {
                Cover = r.Coverage,
                BaseM = r.BaseMslM,
                TopM = r.TopMslM,
                Extinction = _catalog[types[i]].ExtinctionPerM * r.Density,
                WindE = wind.X,
                WindN = wind.Y,
                BaseVariationM = r.BaseVariationM,
                TopVariationM = r.TopVariationM,
                RainMmH = RainOfLayer(layers, types, i, precipitation),
                Pattern = isStorm ? stormPattern : pattern,
            };
        }
    }

    private Pattern CreatePattern(in ResolvedCloudLayer layer, int id)
    {
        CloudTypeSpec spec = _catalog[layer.Type];
        double cellM = layer.CellSizeKm * 1_000.0;
        cellM = cellM < MinPatternCellM ? cellM * PatchPerElement
            : spec.Organisation == CloudOrganisation.Sheet ? cellM / 3.5 // a sheet varies over a few units
            : spec.Organisation == CloudOrganisation.Random && !CloudTypes.IsStorm(layer.Type)
                ? cellM * 1.6 // a heap fills about 0.6 of its cell; storm cells stand close together
            : cellM;
        double angle = layer.AlignmentDeg * DeterministicMath.DegToRad;
        return new Pattern
        {
            Spec = spec,
            Organisation = spec.Organisation,
            CellM = DeterministicMath.Max(cellM, MinPatternCellM),
            CosA = DeterministicMath.Cos(angle),
            SinA = DeterministicMath.Sin(angle),
            MinFill = spec.Family switch
            {
                CloudFamily.Sheet => 0.85,
                CloudFamily.Fibres => 0.7,
                CloudFamily.Cells => 0.6,
                CloudFamily.Waves => 0.5,
                _ => 0.15,
            },
            Reach = spec.Family == CloudFamily.Heaps && !CloudTypes.IsStorm(layer.Type) ? HeapReach : 1.0,
            Seed = unchecked(_seed + (ulong)(id + 1) * 7_919UL),
            Field = id,
        };
    }

    // A cloud that grows from one key of the timeline to the next stays where it is.
    private void ShareFields(int key)
    {
        for (int slot = 0; slot < Slots && key > 0; slot++)
        {
            ref Pattern now = ref _patterns[key * Slots + slot];
            Pattern before = _patterns[(key - 1) * Slots + slot];
            if (now.CellM > 0.0 && before.CellM > 0.0 && now.Organisation == before.Organisation
                && now.CellM < before.CellM * MaxCellChange && now.CellM * MaxCellChange > before.CellM)
            {
                (now.CellM, now.CosA, now.SinA) = (before.CellM, before.CosA, before.SinA);
                (now.Seed, now.Field) = (before.Seed, before.Field);
            }
        }
    }

    // Lowest base first. More than six layers: the ones with the most cloud stay.
    private static CloudLayerSpec[] SelectLayers(CloudLayerSpec[] all) =>
    [
        .. all.Where(l => l.Coverage > MinCover && l.TopMslM > l.BaseMslM)
            .OrderByDescending(l => l.Coverage * (l.TopMslM - l.BaseMslM))
            .Take(Slots)
            .OrderBy(l => l.BaseMslM)
            .ThenBy(l => l.TopMslM),
    ];

    /// <summary>
    /// Gives each layer of one region a slot by height, keeping their order. Because the slot does not
    /// depend on the place, layers of different regions meet by height and never by list position.
    /// </summary>
    private static void AssignSlots(
        ReadOnlySpan<CloudLayerSpec> layers, Span<int> slots, ReadOnlySpan<int> kinds, ReadOnlySpan<int> before)
    {
        Span<int> trial = stackalloc int[Slots];
        double best = double.MaxValue;
        for (int mask = 0; mask < 1 << Slots; mask++)
        {
            if (System.Numerics.BitOperations.PopCount((uint)mask) != layers.Length)
            {
                continue;
            }

            double cost = 0.0;
            for (int slot = 0, i = 0; slot < Slots; slot++)
            {
                if ((mask >> slot & 1) != 0)
                {
                    trial[i] = slot;
                    cost -= kinds[i] == before[slot] ? 4.0 : 0.0;
                    double baseM = layers[i++].BaseMslM;
                    cost += DeterministicMath.Abs(baseM - SlotBaseM[slot]) / (baseM + 500.0);
                    cost += Band(baseM) == Band(SlotBaseM[slot]) ? 0.0 : 10.0;
                }
            }

            if (cost < best)
            {
                best = cost;
                trial.CopyTo(slots);
            }
        }
    }

    // Low, middle or high cloud; the bands of RegionalWeatherMap.
    private static int Band(double baseM) =>
        baseM < CloudTypeClassifier.MidBandBaseM ? 0 : baseM < CloudTypeClassifier.HighBandBaseM ? 1 : 2;

    private static void ToUnit(double latDeg, double lonDeg, out double x, out double y, out double z)
    {
        double lat = latDeg * DeterministicMath.DegToRad, lon = lonDeg * DeterministicMath.DegToRad;
        double c = DeterministicMath.Cos(lat);
        (x, y, z) = (c * DeterministicMath.Cos(lon), c * DeterministicMath.Sin(lon), DeterministicMath.Sin(lat));
    }
}
