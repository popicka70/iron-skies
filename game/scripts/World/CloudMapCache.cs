using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.Game.World;

/// <summary>Wind drift of the fine cloud detail in metres, one pair per deck.</summary>
internal readonly record struct CloudDrift(
    double LowEastM, double LowNorthM, double MidEastM, double MidNorthM, double HighEastM, double HighNorthM)
{
    /// <summary>
    /// What a shader adds to a position relative to the render origin. Wrapped to the period of the
    /// noise, so a new render origin does not move any detail.
    /// </summary>
    public CloudDrift RelativeTo(double originEastM, double originNorthM) => new(
        Wrap(originEastM - LowEastM), Wrap(originNorthM - LowNorthM),
        Wrap(originEastM - MidEastM), Wrap(originNorthM - MidNorthM),
        Wrap(originEastM - HighEastM), Wrap(originNorthM - HighNorthM));

    private static double Wrap(double metres) =>
        VolumetricCloudModel.WrapPeriod(metres, VolumetricCloudModel.WrapPeriodMeters);
}

/// <summary>
/// One time step of a cloud map: where and when it is valid and what is in it. Times are simulation
/// seconds, positions absolute grid metres.
/// </summary>
internal readonly record struct CloudMapSlice(
    double CenterEastM, double CenterNorthM, double TimeSec, int Layer,
    bool HasClouds, float LowestBaseM, float HighestTopM, float RainTopM = 0.0f);

/// <summary>
/// A square window of the shared cloud model as texels for the graphics card (spec 0082 step 10).
/// A worker fills one time step ahead; the picture fades from <see cref="From"/> to <see cref="To"/>.
/// The graphics card holds three layers per map: two are shown while the third is loaded in strips.
/// <list type="bullet">
/// <item><description>Texels0 (four half floats): <see cref="CloudShape.Inside"/>, base and full top of the
/// low deck, storm weight.</description></item>
/// <item><description>Texels1: the same three of the middle deck, <see cref="CloudShape.Inside"/> of the high
/// deck.</description></item>
/// <item><description>Regional (<see cref="RegionalSize"/>²): type of the low, middle and high deck, wind
/// direction in radians without a jump at north.</description></item>
/// <item><description>RegionalMatter: greatest extinction (1/m) of the low and middle deck, optical depth
/// of the high deck, cell size of the low deck in metres.</description></item>
/// <item><description>Rain (<see cref="RainSize"/>²): mm per hour at the cloud base, height of that base, the part of the
/// rate that falls evenly from a layer.</description></item>
/// </list>
/// Free of engine types. The caller must hold one lock for all members except the fill itself.
/// </summary>
internal sealed class CloudMap
{
    public const int Size = 512;
    public const int RegionalSize = 64;
    public const int RainSize = 256;
    public const int StripRows = 64;
    public const int BytesPerTexel = 8;

    private const double MinBlendSec = 1.0;
    private const float StormLowShare = 0.35f;     // part of a tower that belongs to the low deck
    private const float AnvilStormWeight = 0.2f;   // below the value where the shader joins the decks
    private const float AnvilTowerWeight = 0.8f;   // a tower below its anvil
    private const float YoungStormWeight = 1.0f;   // a tower without an anvil

    private enum Loading
    {
        Idle,
        Filling,
        Uploading,
        Ready,
    }

    private readonly CloudFieldModel _field;
    private readonly Action<string> _reportError;
    private readonly float[] _regions = new float[RegionalSize * RegionalSize * RegionValues];
    private readonly Queue<int> _queue = new();
    private Loading _loading;
    private CloudMapSlice _next;
    private double _blendStartSec;
    private double _flowRad;

    public CloudMap(double extentM, double stepSec, CloudFieldModel field, Action<string> reportError)
    {
        ExtentM = extentM;
        StepSec = stepSec;
        _field = field;
        _reportError = reportError;
    }

    public double ExtentM { get; }
    public double StepSec { get; }
    public double TexelM => ExtentM / Size;
    public byte[] Texels0 { get; } = new byte[Size * Size * BytesPerTexel];
    public byte[] Texels1 { get; } = new byte[Size * Size * BytesPerTexel];
    public byte[] Regional { get; } = new byte[RegionalSize * RegionalSize * BytesPerTexel];
    public byte[] Rain { get; } = new byte[RainSize * RainSize * BytesPerTexel];
    public byte[] RegionalMatter { get; } = new byte[RegionalSize * RegionalSize * BytesPerTexel];

    public CloudMapSlice From { get; private set; }
    public CloudMapSlice To { get; private set; }

    /// <summary>Layer on the graphics card that waits for texels, or -1.</summary>
    public int UploadLayer => _loading == Loading.Uploading ? _next.Layer : -1;

    public int UploadRow { get; private set; }

    public bool NeedsRestart(double eastM, double northM, double timeSec) =>
        Math.Max(Math.Abs(eastM - To.CenterEastM), Math.Abs(northM - To.CenterNorthM)) > 0.2 * ExtentM
        || timeSec < From.TimeSec - StepSec
        || timeSec > To.TimeSec + 3.0 * StepSec;

    /// <summary>Fills the first time step on the calling thread. Everything has to be uploaded afterwards.</summary>
    public void Start(double eastM, double northM, double timeSec)
    {
        _next = Prepare(eastM, northM, StepAfter(timeSec), layer: 0);
        Fill(ref _next);
        From = To = _next;
        _blendStartSec = To.TimeSec;
        (_loading, UploadRow) = (Loading.Uploading, 0);
    }

    /// <summary>Starts the worker for the next time step when the last one is in use.</summary>
    public void Continue(double eastM, double northM, double timeSec, object gate)
    {
        if (_loading != Loading.Idle)
        {
            return;
        }

        int layer = From.Layer == To.Layer ? (To.Layer + 1) % 3 : 3 - From.Layer - To.Layer;
        CloudMapSlice next = Prepare(eastM, northM, Math.Max(To.TimeSec + StepSec, StepAfter(timeSec)), layer);
        _loading = Loading.Filling;
        StartFill(next, gate);
    }

    // Keeps the closure out of Continue, which runs every frame.
    private void StartFill(CloudMapSlice next, object gate)
    {
        _ = Task.Run(() =>
        {
            bool filled = false;
            try
            {
                Fill(ref next);
                filled = true;
            }
            catch (Exception ex)
            {
                _reportError($"[weather] The cloud map could not be calculated: {ex}");
            }

            lock (gate)
            {
                // After an error the picture keeps the last time step; NeedsRestart then starts again.
                (_next, UploadRow) = (next, 0);
                _loading = filled ? Loading.Uploading : Loading.Filling;
            }
        });
    }

    public void StripUploaded()
    {
        UploadRow += StripRows;
        if (UploadRow < Size)
        {
            return;
        }

        // The very first time step is already the one that is shown.
        _loading = _next == To ? Loading.Idle : Loading.Ready;
    }

    /// <summary>Moves on to the loaded time step when its turn has come. True after a change.</summary>
    public bool Rotate(double timeSec)
    {
        if (_loading != Loading.Ready || timeSec < To.TimeSec)
        {
            return false;
        }

        (From, To) = (To, _next);
        _blendStartSec = timeSec; // not the planned time: a late map must not jump
        _loading = Loading.Idle;
        return true;
    }

    /// <summary>Share of <see cref="To"/> in the picture.</summary>
    public float Blend(double timeSec)
    {
        double end = Math.Max(To.TimeSec, _blendStartSec + MinBlendSec);
        return From.Layer == To.Layer ? 1.0f : (float)Math.Clamp((timeSec - _blendStartSec) / (end - _blendStartSec), 0.0, 1.0);
    }

    private double StepAfter(double timeSec) => (Math.Floor(timeSec / StepSec) + 1.0) * StepSec;

    private CloudMapSlice Prepare(double eastM, double northM, double timeSec, int layer) => new(
        Math.Round(eastM / TexelM) * TexelM, Math.Round(northM / TexelM) * TexelM, timeSec, layer, false, 0.0f, 0.0f);

    // --- Texels ---

    // Low base and top, middle base and top, three types, two filled flags, extinction low and middle,
    // optical depth high, cell size low.
    private const int RegionValues = 13;

    private void Fill(ref CloudMapSlice slice)
    {
        FillRegions(in slice);
        Span<Half> t0 = MemoryMarshal.Cast<byte, Half>(Texels0.AsSpan());
        Span<Half> t1 = MemoryMarshal.Cast<byte, Half>(Texels1.AsSpan());
        Span<CloudShape> shapes = stackalloc CloudShape[CloudFieldModel.MaxColumnLayers];
        Span<float> around = stackalloc float[4];
        double lowest = double.MaxValue, highest = 0.0;
        bool any = false;
        double west = slice.CenterEastM - 0.5 * ExtentM, south = slice.CenterNorthM - 0.5 * ExtentM;
        for (int y = 0; y < Size; y++)
        {
            for (int x = 0; x < Size; x++)
            {
                int count = _field.SampleShapes(
                    west + (x + 0.5) * TexelM, south + (y + 0.5) * TexelM, slice.TimeSec, shapes);
                CloudShape low = Nothing, mid = Nothing, tower = Nothing, anvil = Nothing;
                double high = -1.0;
                foreach (CloudShape shape in shapes[..count])
                {
                    if (shape.Slot == HighSlot)
                    {
                        high = shape.Inside;
                        any |= high > 0.0;
                        continue;
                    }

                    if (shape.Inside > 0.0)
                    {
                        any = true;
                        lowest = Math.Min(lowest, shape.BaseM);
                        highest = Math.Max(highest, shape.TopM);
                    }

                    if (shape.Slot == CloudFieldModel.AnvilSlot && shape.Inside > 0.0)
                    {
                        anvil = shape;
                    }

                    if (shape.Slot == CloudFieldModel.StormSlot)
                    {
                        tower = shape;
                    }
                    else if (shape.Slot >= FirstMidSlot)
                    {
                        mid = Matters(in shape) > Matters(in mid) ? shape : mid;
                    }
                    else
                    {
                        low = Matters(in shape) > Matters(in low) ? shape : low;
                    }
                }

                if (low.TopM <= 0.0 || mid.TopM <= 0.0)
                {
                    RegionHeights(x, y, around);
                }

                float lowBase = low.TopM > 0.0 ? (float)low.BaseM : around[0];
                float lowTop = low.TopM > 0.0 ? (float)low.TopM : around[1];
                float midBase = mid.TopM > 0.0 ? (float)mid.BaseM : around[2];
                float midTop = mid.TopM > 0.0 ? (float)mid.TopM : around[3];
                double lowInside = low.Inside, midInside = mid.Inside;
                float storm = mid.Slot == CloudFieldModel.AnvilSlot && midInside > 0.0 ? AnvilStormWeight : 0.0f;
                // Its heads bulge outwards over the rim, so a tower also keeps the ground right beside it.
                // Small clouds there would cut them off along the edges of the texels.
                if (tower.Inside > 0.0 || (tower.TopM > 0.0 && tower.Inside > lowInside
                    && (tower.Inside > -RimReach || tower.Inside > midInside)))
                {
                    lowInside = midInside = tower.Inside;
                    storm = anvil.TopM > 0.0 ? AnvilTowerWeight : YoungStormWeight;
                    (lowBase, midTop) = ((float)tower.BaseM, (float)tower.TopM);
                    lowTop = midBase = lowBase + StormLowShare * (midTop - lowBase);
                    low = mid = Tower;
                    if (anvil.TopM > 0.0)
                    {
                        // The anvil goes on over the tower. Another height there would hang a curtain
                        // from it all around the tower.
                        midInside = Math.Max(anvil.Inside, tower.Inside);
                        lowTop = midBase = (float)anvil.BaseM;
                        midTop = (float)anvil.TopM; // a turret at the side may still be lower
                        mid = anvil;
                    }
                }

                _lowSlots[y * Size + x] = (sbyte)low.Slot;
                _midSlots[y * Size + x] = (sbyte)mid.Slot;
                int o = (y * Size + x) * 4;
                (t0[o], t0[o + 1], t0[o + 2], t0[o + 3]) =
                    (Rim(lowInside), (Half)lowBase, (Half)lowTop, (Half)storm);
                (t1[o], t1[o + 1], t1[o + 2], t1[o + 3]) =
                    (Rim(midInside), (Half)midBase, (Half)midTop, Rim(high));
            }
        }

        Separate(t0, _lowSlots);
        Separate(t1, _midSlots);
        bool decks = lowest < double.MaxValue;
        slice = slice with
        {
            HasClouds = any,
            LowestBaseM = decks ? (float)lowest : 0.0f,
            HighestTopM = decks ? (float)highest : 0.0f,
            RainTopM = any ? FillRain(in slice) : 0.0f,
        };
    }

    // Returns the highest cloud base with rain, 0 without rain.
    private float FillRain(in CloudMapSlice slice)
    {
        Span<Half> texels = MemoryMarshal.Cast<byte, Half>(Rain.AsSpan());
        Span<float> around = stackalloc float[4];
        double texel = ExtentM / RainSize;
        double west = slice.CenterEastM - 0.5 * ExtentM, south = slice.CenterNorthM - 0.5 * ExtentM;
        double top = 0.0;
        for (int y = 0; y < RainSize; y++)
        {
            for (int x = 0; x < RainSize; x++)
            {
                bool wet = _field.TryRain(
                    west + (x + 0.5) * texel, south + (y + 0.5) * texel, slice.TimeSec, out RainFall rain);
                (double rate, double baseM) = (rain.RateMmH, rain.BaseM);
                if (!wet)
                {
                    // The height counts also beside the rain, because the graphics card mixes texels.
                    RegionHeights(x * Size / RainSize, y * Size / RainSize, around);
                    baseM = around[0];
                }

                int o = (y * RainSize + x) * 4;
                (texels[o], texels[o + 1], texels[o + 2]) = ((Half)rate, (Half)baseM, (Half)(rate * rain.Steady));
                top = rate > 0.02 ? Math.Max(top, baseM) : top;
            }
        }

        return (float)top;
    }

    // Storm towers fill both decks and stay as they are; only the clouds around them give way.
    private const sbyte TowerCell = sbyte.MaxValue;
    private static readonly CloudShape Tower = new(TowerCell, CloudType.Cumulonimbus, 0.0, 0.0, 0.0);
    private readonly sbyte[] _lowSlots = new sbyte[Size * Size], _midSlots = new sbyte[Size * Size];
    private readonly float[] _insides = new float[Size * Size];
    private readonly Half[] _heights = new Half[Size * Size * 2];

    // Noise in the shader moves a rim by this much, so a texel just outside may still show cloud. The same
    // value as VC_RIM_REACH in volumetric_clouds_density.glslinc.
    public const double RimReach = 0.55;

    // The graphics card interpolates heights between texels. Where one layer ends and another begins, that
    // would draw a cone from one height to the other. So an empty texel takes the heights of the cloud
    // beside it, and two clouds of different layers get a small gap between them.
    private void Separate(Span<Half> texels, sbyte[] slots)
    {
        for (int i = 0; i < _insides.Length; i++)
        {
            _insides[i] = (float)texels[i * 4];
            (_heights[i * 2], _heights[i * 2 + 1]) = (texels[i * 4 + 1], texels[i * 4 + 2]);
        }

        for (int y = 0; y < Size; y++)
        {
            for (int x = 0; x < Size; x++)
            {
                int at = y * Size + x, taken = -1;
                float own = _insides[at]; // strongest cloud of the same layer here or beside
                bool filled = own > 0.0f;
                for (int side = 0; side < 8 && !(filled && slots[at] == TowerCell); side++)
                {
                    int step = side < 4 ? side : side + 1; // the eight texels around, without the middle
                    int nx = x + step % 3 - 1, ny = y + step / 3 - 1, next = ny * Size + nx;
                    if (nx < 0 || ny < 0 || nx >= Size || ny >= Size || _insides[next] <= -RimReach
                        || (filled && _insides[next] <= 0.0f))
                    {
                        continue;
                    }

                    if (slots[next] == slots[at])
                    {
                        own = Math.Max(own, _insides[next]);
                    }
                    else if (taken < 0 || _insides[next] > _insides[taken])
                    {
                        taken = next;
                    }
                }

                if (taken < 0)
                {
                    continue;
                }

                if (own > -RimReach)
                {
                    // As far outside as possible: then the cloud on either side ends close to its own texel.
                    texels[at * 4] = (Half)(-1.0f);
                }

                if (!filled && _insides[taken] > own)
                {
                    (texels[at * 4 + 1], texels[at * 4 + 2]) = (_heights[taken * 2], _heights[taken * 2 + 1]);
                }
            }
        }
    }

    private const int FirstMidSlot = 3;
    private const int HighSlot = 5;
    private static readonly CloudShape Nothing = new(-1, CloudType.Stratus, -1.0, 0.0, 0.0);

    private static Half Rim(double inside) => (Half)Math.Clamp(inside, -1.0, 2.0);

    // Two layers of one deck above the same place: the one with more cloud is drawn. In a gap of both,
    // the one with the nearer rim.
    private static double Matters(in CloudShape shape) =>
        shape.Inside > 0.0 ? 1.0 + Math.Min(shape.Inside, 1.0) * (shape.TopM - shape.BaseM) : shape.Inside;

    // Average heights, types and wind between the clouds, on a coarse grid. Nodes without any layer
    // take over the values of the nearest node that has one.
    private void FillRegions(in CloudMapSlice slice)
    {
        Span<CloudSurroundings> layers = stackalloc CloudSurroundings[CloudFieldModel.Slots];
        Span<Half> texels = MemoryMarshal.Cast<byte, Half>(Regional.AsSpan());
        double cell = ExtentM / RegionalSize;
        for (int y = 0; y < RegionalSize; y++)
        {
            for (int x = 0; x < RegionalSize; x++)
            {
                int count = _field.SampleSurroundings(
                    slice.CenterEastM - 0.5 * ExtentM + (x + 0.5) * cell,
                    slice.CenterNorthM - 0.5 * ExtentM + (y + 0.5) * cell, slice.TimeSec, layers);
                int node = y * RegionalSize + x;
                Span<float> r = _regions.AsSpan(node * RegionValues, RegionValues);
                r.Clear();
                (r[0], r[1], r[2], r[3], r[4], r[5]) = (1_000.0f, 1_400.0f, 3_000.0f, 3_500.0f, 0.38f, 0.5f);
                (r[9], r[10], r[11], r[12]) = (0.04f, 0.02f, 0.3f, 1_500.0f);
                CloudSurroundings low = default, mid = default;
                double windE = 0.0, windN = 0.0;
                foreach (CloudSurroundings layer in layers[..count])
                {
                    windE += layer.Cover * layer.WindEastMs;
                    windN += layer.Cover * layer.WindNorthMs;
                    if (layer.Slot == HighSlot)
                    {
                        r[6] = Genus(layer.Type);
                        r[11] = (float)(layer.ExtinctionPerM * (layer.TopM - layer.BaseM));
                    }
                    else if (layer.Slot >= FirstMidSlot)
                    {
                        mid = layer.Cover > mid.Cover ? layer : mid;
                    }
                    else
                    {
                        low = layer.Cover > low.Cover ? layer : low;
                    }
                }

                if (low.Cover > 0.0)
                {
                    (r[0], r[1], r[4], r[7]) = ((float)low.BaseM, (float)low.TopM, Genus(low.Type), 1.0f);
                    (r[9], r[12]) = ((float)low.ExtinctionPerM, (float)low.CellM);
                }

                if (mid.Cover > 0.0)
                {
                    (r[2], r[3], r[5], r[8]) = ((float)mid.BaseM, (float)mid.TopM, Genus(mid.Type), 1.0f);
                    r[10] = (float)mid.ExtinctionPerM;
                }

                // Direction the wind comes from, as in weather reports. Each node continues from its
                // neighbour, so that mixing two texels never turns the wind the long way round.
                double before = x > 0 ? (double)texels[(node - 1) * 4 + 3]
                    : y > 0 ? (double)texels[(node - RegionalSize) * 4 + 3] : _flowRad;
                double angle = windE * windE + windN * windN > 1e-6 ? Math.Atan2(-windE, -windN) : before;
                angle += Math.Round((before - angle) / Math.Tau) * Math.Tau;
                _flowRad = node == 0 ? angle : _flowRad;
                texels[node * 4 + 3] = (Half)angle;
            }
        }

        Spread(flag: 7, [0, 1, 4, 9, 12]);
        Spread(flag: 8, [2, 3, 5, 10]);
        Span<Half> matter = MemoryMarshal.Cast<byte, Half>(RegionalMatter.AsSpan());
        for (int node = 0; node < RegionalSize * RegionalSize; node++)
        {
            ReadOnlySpan<float> r = _regions.AsSpan(node * RegionValues, RegionValues);
            (texels[node * 4], texels[node * 4 + 1], texels[node * 4 + 2]) = ((Half)r[4], (Half)r[5], (Half)r[6]);
            for (int i = 0; i < 4; i++)
            {
                matter[node * 4 + i] = (Half)r[9 + i];
            }
        }
    }

    private void Spread(int flag, ReadOnlySpan<int> values)
    {
        _queue.Clear();
        for (int node = 0; node < RegionalSize * RegionalSize; node++)
        {
            if (_regions[node * RegionValues + flag] > 0.0f)
            {
                _queue.Enqueue(node);
            }
        }

        while (_queue.TryDequeue(out int node))
        {
            int x = node % RegionalSize, y = node / RegionalSize;
            for (int side = 0; side < 4; side++)
            {
                int nx = x + (side == 0 ? -1 : side == 1 ? 1 : 0);
                int ny = y + (side == 2 ? -1 : side == 3 ? 1 : 0);
                int to = (ny * RegionalSize + nx) * RegionValues;
                if (nx < 0 || ny < 0 || nx >= RegionalSize || ny >= RegionalSize || _regions[to + flag] > 0.0f)
                {
                    continue;
                }

                foreach (int value in values)
                {
                    _regions[to + value] = _regions[node * RegionValues + value];
                }

                _regions[to + flag] = 1.0f;
                _queue.Enqueue(to / RegionValues);
            }
        }
    }

    // Bilinear heights of the coarse grid at a texel of the map.
    private void RegionHeights(int x, int y, Span<float> result)
    {
        const float Scale = (float)RegionalSize / Size;
        float u = Math.Clamp((x + 0.5f) * Scale - 0.5f, 0.0f, RegionalSize - 1.001f);
        float v = Math.Clamp((y + 0.5f) * Scale - 0.5f, 0.0f, RegionalSize - 1.001f);
        int x0 = (int)u, y0 = (int)v;
        float fx = u - x0, fy = v - y0;
        int node = (y0 * RegionalSize + x0) * RegionValues;
        const int Row = RegionalSize * RegionValues;
        for (int i = 0; i < 4; i++)
        {
            float a = _regions[node + i] + (_regions[node + RegionValues + i] - _regions[node + i]) * fx;
            float b = _regions[node + Row + i]
                + (_regions[node + Row + RegionValues + i] - _regions[node + Row + i]) * fx;
            result[i] = a + (b - a) * fy;
        }
    }

    /// <summary>
    /// Place of a type on the scale of its deck in the shader: low 0 flat stratus, 0.38 rolls and
    /// patches, 0.69 heaps, 0.95 thunderstorm; middle 0.15 sheet, 0.5 patches, 0.85 lenses; high 0.12 fibres,
    /// 0.45 ripples, 0.85 veil.
    /// </summary>
    internal static float Genus(CloudType type) => type switch
    {
        CloudType.Fog or CloudType.Stratus => 0.08f,
        CloudType.StratusFractus => 0.69f,
        CloudType.Nimbostratus => 0.18f,
        CloudType.Stratocumulus or CloudType.StratocumulusRolls => 0.38f,
        CloudType.CumulusHumilis or CloudType.CumulusStreets or CloudType.CumulusMediocris => 0.69f,
        CloudType.CumulusCongestus => 0.74f,
        CloudType.Cumulonimbus or CloudType.CumulonimbusIncus => 0.95f,
        CloudType.Altostratus => 0.15f,
        CloudType.Altocumulus => 0.5f,
        CloudType.AltocumulusLenticularis => 0.85f,
        CloudType.Cirrus => 0.12f,
        CloudType.Cirrocumulus => 0.45f,
        CloudType.Cirrostratus => 0.85f,
        _ => 0.38f,
    };
}

/// <summary>
/// The two cloud maps around the camera and the drift of the fine detail. The main thread calls
/// <see cref="Update"/> each frame, the render thread uploads and mixes; both hold <see cref="Gate"/>.
/// </summary>
internal sealed class CloudMapCache(
    Func<WeatherPreset, ulong, CloudFieldModel> createField, Action<string> reportError)
{
    /// <summary>The same numbers stand in <c>volumetric_clouds_density.glslinc</c>.</summary>
    public const double NearExtentM = 128_000.0;
    public const double FarExtentM = 512_000.0;
    public const double NearStepSec = 10.0;
    public const double FarStepSec = 30.0;

    private const float DefaultHighAltitudeM = 8_400.0f;

    private WeatherPreset? _preset;
    private ulong _seed;
    private CloudFieldModel? _field; // main thread only
    private double _lastTimeSec;
    private double _lowE, _lowN, _midE, _midN, _highE, _highN;

    public object Gate { get; } = new();

    /// <summary>Null while no cloud is possible in the current weather.</summary>
    public CloudMap? Near { get; private set; }
    public CloudMap? Far { get; private set; }

    /// <summary>Changes when both maps were replaced; the graphics card then needs them whole.</summary>
    public int Generation { get; private set; }

    /// <summary>Highest cloud base with rain within the maps, 0 without rain.</summary>
    public float RainTopM => Math.Max(
        Math.Max(Near?.From.RainTopM ?? 0.0f, Near?.To.RainTopM ?? 0.0f),
        Math.Max(Far?.From.RainTopM ?? 0.0f, Far?.To.RainTopM ?? 0.0f));

    /// <summary>
    /// How far a shaft stays behind its cloud per metre of fall: the air below is on average a fifth slower
    /// than the cloud (estimate) and drops fall 8 m/s.
    /// </summary>
    public (float East, float North) RainLean { get; private set; }

    public CloudDrift Drift => new(_lowE, _lowN, _midE, _midN, _highE, _highN);
    public float HighAltitudeM { get; private set; } = DefaultHighAltitudeM;

    public bool HasClouds => Near is { } near && Far is { } far
        && (near.From.HasClouds || near.To.HasClouds || far.From.HasClouds || far.To.HasClouds);

    /// <summary>
    /// Follows weather, camera (absolute grid metres) and simulation time. True when the maps were
    /// calculated anew at once: after a new weather, a long jump of the camera or a jump in time.
    /// </summary>
    public bool Update(WeatherPreset? preset, ulong seed, double eastM, double northM, double timeSec)
    {
        lock (Gate)
        {
            bool changed = !ReferenceEquals(preset, _preset) || seed != _seed;
            if (changed)
            {
                (_preset, _seed) = (preset, seed);
                _field = preset is null ? null : createField(preset, seed);
                (Near, Far) = (null, null);
                HighAltitudeM = DefaultHighAltitudeM;
            }

            if (preset is null || _field is not { HasClouds: true } || !double.IsFinite(eastM + northM + timeSec))
            {
                return changed;
            }

            Follow(eastM, northM, timeSec);
            if (Near is null || Far is null
                || Near.NeedsRestart(eastM, northM, timeSec) || Far.NeedsRestart(eastM, northM, timeSec))
            {
                var near = new CloudMap(NearExtentM, NearStepSec, createField(preset, seed), reportError);
                var far = new CloudMap(FarExtentM, FarStepSec, createField(preset, seed), reportError);
                StartBoth(near, far, eastM, northM, timeSec);
                (Near, Far) = (near, far);
                Generation++;
                return true;
            }

            Near.Continue(eastM, northM, timeSec, Gate);
            Far.Continue(eastM, northM, timeSec, Gate);
            return changed;
        }
    }

    // Keeps the closure out of Update, which runs every frame.
    private static void StartBoth(CloudMap near, CloudMap far, double eastM, double northM, double timeSec) =>
        Parallel.Invoke(
            () => near.Start(eastM, northM, timeSec),
            () => far.Start(eastM, northM, timeSec));

    /// <summary>Lowest base and highest top of everything that is shown or fading in.</summary>
    public (float BaseM, float TopM) Bounds()
    {
        float lowest = float.MaxValue, highest = 0.0f;
        Include(Near?.From ?? default);
        Include(Near?.To ?? default);
        Include(Far?.From ?? default);
        Include(Far?.To ?? default);
        return highest > lowest ? (lowest, highest) : (1_000.0f, 1_100.0f);

        void Include(in CloudMapSlice slice)
        {
            if (slice.HighestTopM > 0.0f)
            {
                lowest = Math.Min(lowest, slice.LowestBaseM);
                highest = Math.Max(highest, slice.HighestTopM);
            }
        }
    }

    // The fine detail drifts with the wind of the layers above the camera. Adding up small steps keeps
    // it steady when the wind changes along the flight.
    private void Follow(double eastM, double northM, double timeSec)
    {
        double dt = Math.Clamp(timeSec - _lastTimeSec, 0.0, 5.0);
        _lastTimeSec = timeSec;
        Span<CloudSurroundings> layers = stackalloc CloudSurroundings[CloudFieldModel.Slots];
        int count = _field!.SampleSurroundings(eastM, northM, timeSec, layers);
        double lowCover = 0.0, midCover = 0.0;
        double le = 0.0, ln = 0.0, me = 0.0, mn = 0.0;
        foreach (CloudSurroundings layer in layers[..count])
        {
            if (layer.Slot >= 5)
            {
                HighAltitudeM = (float)(0.5 * (layer.BaseM + layer.TopM));
                _highE += layer.WindEastMs * dt;
                _highN += layer.WindNorthMs * dt;
            }
            else if (layer.Slot >= 3 && layer.Cover > midCover)
            {
                (midCover, me, mn) = (layer.Cover, layer.WindEastMs, layer.WindNorthMs);
            }
            else if (layer.Slot < 3 && layer.Cover > lowCover)
            {
                (lowCover, le, ln) = (layer.Cover, layer.WindEastMs, layer.WindNorthMs);
            }
        }

        RainLean = ((float)(le * 0.2 / 8.0), (float)(ln * 0.2 / 8.0));
        _lowE += le * dt;
        _lowN += ln * dt;
        _midE += me * dt;
        _midN += mn * dt;
    }
}
