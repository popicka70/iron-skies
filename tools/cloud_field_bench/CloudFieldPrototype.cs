using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

/// <summary>One version 3 layer of a region (prototype).</summary>
readonly record struct LayerV3(
    byte Type, double BaseM, double TopM, double Cover, double Density,
    double BaseVarM, double TopVarM, double CellKm, double AlignDeg);

struct EnvLayer
{
    public double Cover, Base, Top, Extinction, WindE, WindN, CellM, CosA, SinA;
    public CloudOrganisation Kind;
    public int Pattern; // region that sets kind, cell size and alignment
}

readonly record struct ColumnLayer(double BaseM, double TopM, double ExtinctionPerM);

struct StormCell
{
    public double MidEast, MidNorth, WindE, WindN, MidTime, RadiusM;
}

/// <summary>
/// Prototype of the shared cloud field (spec 0082 step 4), in game grid metres. A coarse lattice of
/// weather nodes (NodeM, NodeSec) holds the region blend; the cloud pattern is evaluated per question.
/// Node values depend only on their index, so caching never changes an answer. Not thread-safe: each
/// thread uses its own instance.
/// </summary>
sealed class CloudFieldPrototype
{
    public const int Layers = 6;
    public const double NodeM = 8_000.0;
    public const double NodeSec = 120.0;
    private const int NodeCache = 4096;
    private const int TileCache = 256;
    private const double StormSquareM = 32_000.0;
    private const double StormLifeSec = 4_800.0;

    private sealed class Tile
    {
        public long X = long.MinValue, Y, T;
        public readonly EnvLayer[] Corner = new EnvLayer[8 * Layers];
        public readonly double[] MinBase = new double[Layers];
        public readonly double[] MaxTop = new double[Layers];
        public readonly bool[] Active = new bool[Layers];
        public readonly StormCell[] Storms = new StormCell[24];
        public int StormCount;
    }

    private readonly WeatherRegion[] _regions;
    private readonly LayerV3[][] _layers;
    private readonly double[] _rx, _ry, _rz, _cosOuter;
    private readonly ulong _seed;
    private readonly long[] _nodeKeyX = new long[NodeCache], _nodeKeyY = new long[NodeCache], _nodeKeyT = new long[NodeCache];
    private readonly EnvLayer[] _nodes = new EnvLayer[NodeCache * Layers];
    private readonly double[] _nodeStorm = new double[NodeCache];
    private readonly Tile[] _tiles = new Tile[TileCache];
    private Tile _last;
    public long NodesBuilt, TilesBuilt;

    public CloudFieldPrototype(WeatherRegion[] regions, LayerV3[][] layers, ulong seed)
    {
        (_regions, _layers, _seed) = (regions, layers, seed);
        int n = regions.Length;
        (_rx, _ry, _rz, _cosOuter) = (new double[n], new double[n], new double[n], new double[n]);
        for (int i = 0; i < n; i++)
        {
            Unit(regions[i].LatDeg, regions[i].LonDeg, out _rx[i], out _ry[i], out _rz[i]);
            _cosOuter[i] = DeterministicMath.Cos(regions[i].OuterRadiusKm / RegionalWeatherMap.EarthRadiusKm);
        }

        Array.Fill(_nodeKeyX, long.MinValue);
        for (int i = 0; i < TileCache; i++) _tiles[i] = new Tile();
        _last = _tiles[0];
    }

    private static void Unit(double lat, double lon, out double x, out double y, out double z)
    {
        double la = lat * DeterministicMath.DegToRad, lo = lon * DeterministicMath.DegToRad;
        double c = DeterministicMath.Cos(la);
        (x, y, z) = (c * DeterministicMath.Cos(lo), c * DeterministicMath.Sin(lo), DeterministicMath.Sin(la));
    }

    private int Node(long ix, long iy, long it)
    {
        int slot = (int)((ulong)(ix * 73 + iy * 1021 + it * 7919) & (NodeCache - 1));
        if (_nodeKeyX[slot] != ix || _nodeKeyY[slot] != iy || _nodeKeyT[slot] != it)
        {
            BuildNode(ix * NodeM, iy * NodeM, _nodes.AsSpan(slot * Layers, Layers), out _nodeStorm[slot]);
            (_nodeKeyX[slot], _nodeKeyY[slot], _nodeKeyT[slot]) = (ix, iy, it);
        }

        return slot;
    }

    /// <summary>Blends the regions at one lattice node; layers are merged by slot.</summary>
    public void BuildNode(double east, double north, Span<EnvLayer> result, out double storm)
    {
        NodesBuilt++;
        GlobeGeodesy.Geodetic geo = GlobeGeodesy.Unproject(east, north);
        // Rounded, so a last-digit difference between platforms cannot reach the result.
        double lat = DeterministicMath.Floor(geo.Latitude / GlobeGeodesy.Degrees * 1e7 + 0.5) * 1e-7;
        double lon = DeterministicMath.Floor(geo.Longitude / GlobeGeodesy.Degrees * 1e7 + 0.5) * 1e-7;
        Unit(lat, lon, out double x, out double y, out double z);
        result.Clear();
        storm = 0.0;
        double total = 0.0, outside = 1.0;
        Span<double> bestWeight = stackalloc double[Layers];
        bestWeight.Clear();
        for (int i = 0; i < _regions.Length; i++)
        {
            double dot = x * _rx[i] + y * _ry[i] + z * _rz[i];
            if (dot <= _cosOuter[i]) continue;
            double km = RegionalWeatherMap.EarthRadiusKm * DeterministicMath.Acos(dot);
            double f = _regions[i].FalloffAtDistanceKm(km);
            if (f <= 0.0) continue;
            outside *= 1.0 - f;
            double w = f * _regions[i].Weight;
            total += w;
            storm += w * _regions[i].ThunderstormActivity;
            LayerV3[] ls = _layers[i];
            for (int l = 0; l < ls.Length; l++)
            {
                LayerV3 s = ls[l];
                ref EnvLayer d = ref result[l];
                double cw = w * (s.Cover + 1e-3);
                Vec3 wind = _regions[i].WindAt(0.5 * (s.BaseM + s.TopM));
                d.Cover += w * s.Cover;
                d.Base += cw * s.BaseM;
                d.Top += cw * s.TopM;
                d.Extinction += cw * 0.02 * s.Density;
                d.WindE += cw * wind.X;
                d.WindN += cw * wind.Y;
                if (cw > bestWeight[l])
                {
                    bestWeight[l] = cw;
                    d.Kind = (CloudOrganisation)(s.Type % 5);
                    d.Pattern = i;
                    d.CellM = s.CellKm * 1_000.0;
                    d.CosA = DeterministicMath.Cos(s.AlignDeg * DeterministicMath.DegToRad);
                    d.SinA = DeterministicMath.Sin(s.AlignDeg * DeterministicMath.DegToRad);
                }
            }
        }

        if (total <= 0.0) return;
        double share = (1.0 - outside) / total;
        storm *= share;
        for (int l = 0; l < Layers; l++)
        {
            ref EnvLayer d = ref result[l];
            double cw = d.Cover + 1e-3 * total;
            d.Cover *= share;
            double inv = 1.0 / cw;
            d.Base *= inv; d.Top *= inv; d.Extinction *= inv; d.WindE *= inv; d.WindN *= inv;
        }
    }

    private Tile GetTile(long ix, long iy, long it)
    {
        Tile tile = _last;
        if (tile.X == ix && tile.Y == iy && tile.T == it) return tile;
        tile = _tiles[(int)((ulong)(ix * 13 + iy * 197 + it * 31) & (TileCache - 1))];
        _last = tile;
        if (tile.X == ix && tile.Y == iy && tile.T == it) return tile;
        TilesBuilt++;
        (tile.X, tile.Y, tile.T) = (ix, iy, it);
        Array.Fill(tile.MinBase, 1e9);
        Array.Clear(tile.MaxTop);
        Array.Clear(tile.Active);
        for (int c = 0; c < 8; c++)
        {
            int node = Node(ix + (c & 1), iy + ((c >> 1) & 1), it + (c >> 2));
            for (int l = 0; l < Layers; l++)
            {
                EnvLayer e = _nodes[node * Layers + l];
                tile.Corner[l * 8 + c] = e;
                if (e.Cover <= 0.005) continue;
                tile.Active[l] = true;
                tile.MinBase[l] = DeterministicMath.Min(tile.MinBase[l], e.Base);
                tile.MaxTop[l] = DeterministicMath.Max(tile.MaxTop[l], e.Top);
            }
        }

        CollectStorms(tile, (ix + 0.5) * NodeM, (iy + 0.5) * NodeM, (it + 0.5) * NodeSec);
        return tile;
    }

    // Storm cells are born in 32 km squares; two life spans overlap. Position at mid-life lies in the square.
    private void CollectStorms(Tile tile, double east, double north, double time)
    {
        tile.StormCount = 0;
        long sx = (long)DeterministicMath.Floor(east / StormSquareM);
        long sy = (long)DeterministicMath.Floor(north / StormSquareM);
        for (int dy = -2; dy <= 2; dy++)
        {
            for (int dx = -2; dx <= 2; dx++)
            {
                for (int lane = 0; lane < 2; lane++)
                {
                    // NodeSec divides StormLifeSec / 2, so a life span never starts inside a time step.
                    long gen = (long)DeterministicMath.Floor(time / StormLifeSec + 0.5 * lane);
                    ulong h = CloudPattern.Hash(sx + dx, sy + dy, _seed + 1_000UL + (ulong)(gen * 2 + lane));
                    double ce = (sx + dx + (h & 0xFFFF) / 65536.0) * StormSquareM;
                    double cn = (sy + dy + ((h >> 16) & 0xFFFF) / 65536.0) * StormSquareM;
                    int node = Node((long)DeterministicMath.Floor(ce / NodeM), (long)DeterministicMath.Floor(cn / NodeM), 0);
                    if (((h >> 32) & 0xFFFF) / 65536.0 >= _nodeStorm[node] * 0.6) continue;
                    double midTime = (gen + 0.5 - 0.5 * lane) * StormLifeSec;
                    EnvLayer wind = _nodes[node * Layers + 3];
                    double radius = 3_000.0 + 5_000.0 * ((h >> 48) & 0xFFFF) / 65536.0;
                    double nowE = ce + wind.WindE * (time - midTime);
                    double nowN = cn + wind.WindN * (time - midTime);
                    double reach = radius + 0.5 * NodeM + 0.5 * NodeSec * 80.0; // margin for movement in this step
                    if (DeterministicMath.Abs(nowE - east) > reach || DeterministicMath.Abs(nowN - north) > reach
                        || tile.StormCount == tile.Storms.Length) continue;
                    tile.Storms[tile.StormCount++] = new StormCell
                    {
                        MidEast = ce, MidNorth = cn, WindE = wind.WindE, WindN = wind.WindN, MidTime = midTime, RadiusM = radius,
                    };
                }
            }
        }
    }

    private bool Layer(Tile tile, int l, double east, double north, double fx, double fy, double ft, double time, out ColumnLayer column)
    {
        ReadOnlySpan<EnvLayer> c = tile.Corner.AsSpan(l * 8, 8);
        double cover = 0, bas = 0, top = 0, ext = 0, we = 0, wn = 0;
        double x0 = 1.0 - fx, y0 = 1.0 - fy, t0 = 1.0 - ft;
        // Weight per pattern; two patterns blend where regions meet, so no straight seam appears.
        Span<int> first = stackalloc int[8];
        Span<double> weight = stackalloc double[8];
        int patterns = 0;
        for (int i = 0; i < 8; i++)
        {
            ref readonly EnvLayer e = ref c[i];
            double w = ((i & 1) != 0 ? fx : x0) * ((i & 2) != 0 ? fy : y0) * ((i & 4) != 0 ? ft : t0);
            cover += w * e.Cover; bas += w * e.Base; top += w * e.Top;
            ext += w * e.Extinction; we += w * e.WindE; wn += w * e.WindN;
            int p = 0;
            while (p < patterns && c[first[p]].Pattern != e.Pattern) p++;
            if (p == patterns) { first[p] = i; weight[p] = 0.0; patterns++; }
            weight[p] += w * e.Cover;
        }

        column = default;
        if (cover <= 0.005) return false;
        ulong seed = _seed + (ulong)l * 7_919UL;
        double value;
        if (patterns == 1)
        {
            value = Pattern(in c[0], east, north, we, wn, seed, time);
        }
        else
        {
            int a = 0, b = -1;
            double third = 0.0;
            for (int p = 1; p < patterns; p++)
            {
                if (weight[p] > weight[a]) { if (b >= 0) third = DeterministicMath.Max(third, weight[b]); b = a; a = p; }
                else if (b < 0 || weight[p] > weight[b]) { if (b >= 0) third = DeterministicMath.Max(third, weight[b]); b = p; }
                else third = DeterministicMath.Max(third, weight[p]);
            }

            // Subtracting the third weight keeps the result continuous where the second and third swap.
            double wa = weight[a] - third, wb = weight[b] - third;
            double sum = wa + wb;
            if (sum <= 1e-12) { wa = 1.0; wb = 0.0; }
            else { wa /= sum; wb /= sum; }
            value = wa > 1e-6 ? wa * Pattern(in c[first[a]], east, north, we, wn, seed, time) : 0.0;
            if (wb > 1e-6) value += wb * Pattern(in c[first[b]], east, north, we, wn, seed, time);
            value /= DeterministicMath.Sqrt(wa * wa + wb * wb);
        }

        double excess = value - CloudPattern.Threshold(cover);
        if (excess <= 0.0) return false;
        double fill = DeterministicMath.Min(1.0, 0.35 + 0.65 * excess);
        column = new ColumnLayer(bas, bas + (top - bas) * fill, ext * DeterministicMath.Min(1.0, excess * 4.0));
        return true;
    }

    private static double Pattern(
        in EnvLayer k, double east, double north, double we, double wn, ulong seed, double time) =>
        CloudPattern.Value(k.Kind, east, north, we, wn, k.CellM, k.CosA, k.SinA, seed + (ulong)k.Pattern * 31UL, time);

    private static double Storm(Tile tile, double east, double north, double time, out double bas, out double top)
    {
        double best = 0.0;
        bas = top = 0.0;
        for (int i = 0; i < tile.StormCount; i++)
        {
            ref readonly StormCell s = ref tile.Storms[i];
            double dt = time - s.MidTime;
            double age = dt / StormLifeSec + 0.5;
            double strength = DeterministicMath.Clamp(4.0 * DeterministicMath.Min(age, 1.0 - age), 0.0, 1.0);
            double de = east - s.MidEast - s.WindE * dt, dn = north - s.MidNorth - s.WindN * dt;
            double r2 = (de * de + dn * dn) / (s.RadiusM * s.RadiusM);
            if (r2 >= 1.0) continue;
            double v = (1.0 - r2) * strength;
            if (v > best) (best, bas, top) = (v, 900.0, 5_000.0 + 6_000.0 * strength);
        }

        return best;
    }

    private Tile Locate(double east, double north, double time, out double fx, out double fy, out double ft)
    {
        double x = east / NodeM, y = north / NodeM, t = time / NodeSec;
        double ix = DeterministicMath.Floor(x), iy = DeterministicMath.Floor(y), it = DeterministicMath.Floor(t);
        (fx, fy, ft) = (x - ix, y - iy, t - it);
        return GetTile((long)ix, (long)iy, (long)it);
    }

    /// <summary>All cloud above one place: up to six layers plus a storm cell in the last entry.</summary>
    public int SampleColumn(double east, double north, double time, Span<ColumnLayer> result)
    {
        Tile tile = Locate(east, north, time, out double fx, out double fy, out double ft);
        int count = 0;
        for (int l = 0; l < Layers; l++)
        {
            if (tile.Active[l] && Layer(tile, l, east, north, fx, fy, ft, time, out ColumnLayer c)) result[count++] = c;
        }

        double storm = Storm(tile, east, north, time, out double b, out double t);
        if (storm > 0.0) result[count++] = new ColumnLayer(b, t, 0.05 * storm);
        return count;
    }

    public double ExtinctionAt(double east, double north, double alt, double time)
    {
        Tile tile = Locate(east, north, time, out double fx, out double fy, out double ft);
        double sum = 0.0;
        for (int l = 0; l < Layers; l++)
        {
            if (!tile.Active[l] || alt < tile.MinBase[l] || alt > tile.MaxTop[l]) continue;
            if (Layer(tile, l, east, north, fx, fy, ft, time, out ColumnLayer c) && alt >= c.BaseM && alt <= c.TopM) sum += c.ExtinctionPerM;
        }

        double storm = Storm(tile, east, north, time, out double b, out double t);
        return storm > 0.0 && alt >= b && alt <= t ? sum + 0.05 * storm : sum;
    }

    /// <summary>Optical depth along a line, stopping at <paramref name="limit"/>.</summary>
    public double OpticalDepth(Vec3 a, Vec3 b, double time, double limit, double stepM)
    {
        Vec3 d = b - a;
        double length = d.Length;
        int n = 1 + (int)(length / stepM);
        double tau = 0.0;
        for (int i = 0; i < n && tau < limit; i++)
        {
            double s = (i + 0.5) / n;
            tau += ExtinctionAt(a.X + d.X * s, a.Y + d.Y * s, a.Z + d.Z * s, time) * length / n;
        }

        return tau;
    }

    /// <summary>Fills one map; heights and extinction of six layers per texel.</summary>
    public void FillMap(double west, double south, double texelM, int size, double time, ColumnLayer[] map)
    {
        Span<ColumnLayer> column = stackalloc ColumnLayer[Layers + 1];
        for (int by = 0; by < size; by += 32)
        {
            for (int bx = 0; bx < size; bx += 32)
            {
                for (int y = by; y < System.Math.Min(by + 32, size); y++)
                {
                    for (int x = bx; x < System.Math.Min(bx + 32, size); x++)
                    {
                        int count = SampleColumn(west + (x + 0.5) * texelM, south + (y + 0.5) * texelM, time, column);
                        int o = (y * size + x) * (Layers + 1);
                        for (int l = 0; l < Layers + 1; l++) map[o + l] = l < count ? column[l] : default;
                    }
                }
            }
        }
    }
}
