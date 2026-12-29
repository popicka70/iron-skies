using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Draws the ground between the buildings of one 2 km structure cell (spec 0077): plots with gardens,
/// yards, paths and fences, pavements, farmyards, works yards and railway ballast. The plan depends only on
/// the cell data, so two clients see the same garden. A plot is the ground nearer to its house than to any
/// other: behind a terrace that gives the long strips of real back gardens.
/// Output: block-compressed colour (BC1, sRGB, all mips) and an 8-bit map that says where the plan counts.
/// Row 0 is the south edge. Not thread-safe: one composer per worker thread. Calls do not allocate.
/// </summary>
public sealed partial class GroundPlanComposer
{
    public const int CoverSize = 512;

    /// <summary>Metres from a building at which its plot ends at the latest.</summary>
    public const double Reach = 44.0;

    private const ushort None = ushort.MaxValue;
    private const byte RoadAsphalt = 255, RoadPaved = 248, RoadGravel = 240, RoadDirt = 232;
    private const byte RoadKerb = 220, RoadPavement = 160, RoadBallast = 120, RoadFront = 60;

    private readonly int _size;
    private readonly ushort[] _nearest;
    private readonly float[] _distance;
    private readonly byte[] _road;
    private readonly byte[] _cover;
    private readonly uint[] _colour;
    private readonly RoadUrbanGrid _urbanGrid = new();
    private Plot[] _plots = new Plot[1024];
    private int _plotCount;
    private double _metres;     // per pixel
    private int _seedX, _seedY; // pixel address of the corner, for noise that goes on in the next cell

    public GroundPlanComposer(int size)
    {
        if (size is not (512 or 1024 or 2048))
        {
            throw new ArgumentOutOfRangeException(nameof(size), "Size must be 512, 1024 or 2048.");
        }

        _size = size;
        _nearest = new ushort[size * size];
        _distance = new float[size * size];
        _road = new byte[size * size];
        _cover = new byte[size * size];
        _colour = new uint[size * size];
    }

    public int Size => _size;

    public int ColourByteLength => Bc1MipBytes(_size);

    public static int CoverByteLength => 349_525; // 512² and its mips

    /// <summary>Size of a BC1 picture with all mips.</summary>
    public static int Bc1MipBytes(int size)
    {
        int bytes = 0;
        for (int dim = size; ; dim >>= 1)
        {
            int blocks = System.Math.Max(1, (dim + 3) / 4);
            bytes += blocks * blocks * 8;
            if (dim <= 1)
            {
                return bytes;
            }
        }
    }

    private enum Use : byte { Terrace, House, Flats, Works, Farm, Church }

    private struct Plot
    {
        public double X, Y;          // middle, pixels
        public double Cos, Sin;
        public double HalfL, HalfW;  // pixels
        public uint Seed;
        public Use Use;
        public bool FrontOnLength;   // the front looks along the long axis
        public sbyte Front;          // +1 or -1 on that axis; 0: no road seen
    }

    /// <summary>False when the cell has no buildings and no railway; the outputs then stay as they were.</summary>
    public bool Compose(
        StructureCell.Data data,
        double cellSizeMeters,
        byte[] colour,
        byte[] cover,
        RoadRegionStyle region = RoadRegionStyle.WesternAtlantic)
    {
        ArgumentNullException.ThrowIfNull(data);
        if (colour.Length < ColourByteLength || cover.Length < CoverByteLength)
        {
            throw new ArgumentException("Output buffers are too small.");
        }

        _metres = cellSizeMeters / _size;
        _seedX = unchecked(data.X * _size);
        _seedY = unchecked(data.Y * _size);
        CollectPlots(data);
        bool rails = false;
        foreach (StructureCell.Line line in data.Lines)
        {
            rails |= line.IsRail;
        }

        if (_plotCount == 0 && !rails)
        {
            return false;
        }

        Array.Fill(_nearest, None);
        Array.Fill(_distance, (float)(Reach / _metres));
        Array.Clear(_road);
        DrawRoads(data, cellSizeMeters, region);
        SeedPlots();
        SpreadPlots();
        FindFronts();
        Paint();
        CompressBc1(_colour, _size, colour);
        BuildCover(cover);
        return true;
    }

    /// <summary>For tests and the preview tool: colour of a pixel as 0xBBGGRR after <see cref="Compose"/>.</summary>
    public uint ColourAt(int x, int y) => _colour[y * _size + x] & 0xFFFFFF;

    /// <summary>For tests: index of the plot at a pixel, or -1.</summary>
    public int PlotAt(int x, int y) => _nearest[y * _size + x] is var id && id == None ? -1 : id;

    /// <summary>For tests: true inside a building.</summary>
    public bool InBuilding(int x, int y) => _nearest[y * _size + x] != None && _distance[y * _size + x] <= 0f;

    // --- plots ---------------------------------------------------------------------------------------

    private void CollectPlots(StructureCell.Data data)
    {
        _plotCount = 0;
        int wanted = System.Math.Min(data.Records.Length + data.Meshes.Length, None - 1);
        if (_plots.Length < wanted)
        {
            _plots = new Plot[wanted + wanted / 4];
        }

        double k = 1.0 / _metres;
        foreach (ref readonly StructureCell.Record r in data.Records.AsSpan())
        {
            if (_plotCount >= wanted)
            {
                return;
            }

            Add(r.East * k, r.North * k, r.Yaw, System.Math.Max(2.0, r.Length) * 0.5 * k,
                System.Math.Max(2.0, r.Width) * 0.5 * k, r.Archetype, Hash((uint)r.Id, (uint)(r.Id >> 32)));
        }

        foreach (StructureCell.Mesh m in data.Meshes)
        {
            int points = m.RingSizes.Length > 0 ? System.Math.Min(m.RingSizes[0], m.Points.Length / 2) : m.Points.Length / 2;
            if (_plotCount >= wanted || points < 3)
            {
                continue;
            }

            // The rectangle around the outline, along its longest side.
            double best = 0.0, dirX = 1.0, dirY = 0.0;
            for (int i = 0; i < points; i++)
            {
                int j = (i + 1) % points;
                double dx = m.Points[j * 2] - m.Points[i * 2], dy = m.Points[j * 2 + 1] - m.Points[i * 2 + 1];
                double length = dx * dx + dy * dy;
                if (length > best)
                {
                    (best, dirX, dirY) = (length, dx, dy);
                }
            }

            if (best <= 0.0)
            {
                continue;
            }

            double inverse = 1.0 / DeterministicMath.Sqrt(best);
            (dirX, dirY) = (dirX * inverse, dirY * inverse);
            double loA = double.MaxValue, hiA = double.MinValue, loB = double.MaxValue, hiB = double.MinValue;
            for (int i = 0; i < points; i++)
            {
                double x = m.Points[i * 2], y = m.Points[i * 2 + 1];
                double a = x * dirX + y * dirY, b = y * dirX - x * dirY;
                (loA, hiA) = (System.Math.Min(loA, a), System.Math.Max(hiA, a));
                (loB, hiB) = (System.Math.Min(loB, b), System.Math.Max(hiB, b));
            }

            double ca = (loA + hiA) * 0.5, cb = (loB + hiB) * 0.5;
            ref Plot p = ref Add((ca * dirX - cb * dirY) * k, (ca * dirY + cb * dirX) * k, 0.0,
                (hiA - loA) * 0.5 * k, (hiB - loB) * 0.5 * k, m.Archetype, Hash((uint)m.Id, (uint)(m.Id >> 32)));
            (p.Cos, p.Sin) = (dirX, dirY);
        }
    }

    private ref Plot Add(double x, double y, double yaw, double halfL, double halfW, byte archetype, uint seed)
    {
        ref Plot p = ref _plots[_plotCount++];
        p = new Plot
        {
            X = x, Y = y, Cos = DeterministicMath.Cos(yaw), Sin = DeterministicMath.Sin(yaw),
            HalfL = halfL, HalfW = halfW, Seed = seed,
            Use = (archetype < StructureCell.Archetypes.Length ? StructureCell.Archetypes[archetype] : "house") switch
            {
                "townhouse" => Use.Terrace,
                "house" or "manor" => Use.House,
                "apartment" => Use.Flats,
                "farmhouse" or "barn" or "windmill" => Use.Farm,
                "shed" => Use.House,
                "industrial" or "hangar" or "station" or "water_tower" or "chimney" => Use.Works,
                _ => Use.Church,
            },
        };
        return ref p;
    }

    /// <summary>Distance in pixels from a point to the rectangle of a building; 0 inside.</summary>
    private static double Distance(in Plot p, double x, double y)
    {
        double dx = x - p.X, dy = y - p.Y;
        double a = System.Math.Abs(dx * p.Cos + dy * p.Sin) - p.HalfL;
        double b = System.Math.Abs(dy * p.Cos - dx * p.Sin) - p.HalfW;
        if (a <= 0.0)
        {
            return System.Math.Max(b, 0.0);
        }

        return b <= 0.0 ? a : DeterministicMath.Sqrt(a * a + b * b);
    }

    private void SeedPlots()
    {
        for (int i = 0; i < _plotCount; i++)
        {
            ref readonly Plot p = ref _plots[i];
            double rx = p.HalfL * System.Math.Abs(p.Cos) + p.HalfW * System.Math.Abs(p.Sin) + 1.0;
            double ry = p.HalfL * System.Math.Abs(p.Sin) + p.HalfW * System.Math.Abs(p.Cos) + 1.0;
            (int x0, int x1) = Range(p.X - rx, p.X + rx);
            (int y0, int y1) = Range(p.Y - ry, p.Y + ry);
            for (int y = y0; y <= y1; y++)
            {
                for (int x = x0; x <= x1; x++)
                {
                    Offer(y * _size + x, i, x + 0.5, y + 0.5);
                }
            }
        }
    }

    private (int From, int To) Range(double from, double to) => (
        System.Math.Max(0, (int)System.Math.Floor(from)), System.Math.Min(_size - 1, (int)System.Math.Ceiling(to)));

    private void Offer(int at, int plot, double x, double y)
    {
        double d = Distance(_plots[plot], x, y);
        if (d < _distance[at])
        {
            _distance[at] = (float)d;
            _nearest[at] = (ushort)plot;
        }
    }

    /// <summary>Every pixel asks its neighbours for their building, once downwards and once upwards.</summary>
    private void SpreadPlots()
    {
        int n = _size;
        for (int y = 0; y < n; y++)
        {
            int row = y * n;
            for (int x = 0; x < n; x++)
            {
                Ask(row + x, x, y, x > 0 ? row + x - 1 : -1, y > 0 ? row - n + x : -1,
                    y > 0 && x > 0 ? row - n + x - 1 : -1, y > 0 && x < n - 1 ? row - n + x + 1 : -1);
            }

            for (int x = n - 2; x >= 0; x--)
            {
                Ask(row + x, x, y, row + x + 1, -1, -1, -1);
            }
        }

        for (int y = n - 2; y >= 0; y--)
        {
            int row = y * n;
            for (int x = n - 1; x >= 0; x--)
            {
                Ask(row + x, x, y, x < n - 1 ? row + x + 1 : -1, row + n + x,
                    x > 0 ? row + n + x - 1 : -1, x < n - 1 ? row + n + x + 1 : -1);
            }

            for (int x = 1; x < n; x++)
            {
                Ask(row + x, x, y, row + x - 1, -1, -1, -1);
            }
        }
    }

    private void Ask(int at, int x, int y, int a, int b, int c, int d)
    {
        ushort own = _nearest[at];
        if (_distance[at] <= 0f)
        {
            return;
        }

        ushort tried = own;
        ReadOnlySpan<int> around = [a, b, c, d];
        foreach (int other in around)
        {
            if (other >= 0 && _nearest[other] is var id && id != None && id != own && id != tried)
            {
                tried = id;
                Offer(at, id, x + 0.5, y + 0.5);
            }
        }
    }

    /// <summary>The front is the free side from which a road is seen first.</summary>
    private void FindFronts()
    {
        for (int i = 0; i < _plotCount; i++)
        {
            ref Plot p = ref _plots[i];
            double best = double.MaxValue;
            for (int side = 0; side < 4; side++)
            {
                bool onLength = side < 2;
                int sign = (side & 1) == 0 ? 1 : -1;
                double nx = (onLength ? p.Cos : -p.Sin) * sign, ny = (onLength ? p.Sin : p.Cos) * sign;
                double start = onLength ? p.HalfL : p.HalfW;
                double step = 1.5 / _metres;
                for (double t = step; t < 36.0 / _metres; t += step)
                {
                    int x = (int)(p.X + nx * (start + t)), y = (int)(p.Y + ny * (start + t));
                    if ((uint)x >= (uint)_size || (uint)y >= (uint)_size)
                    {
                        break;
                    }

                    int at = y * _size + x;
                    if (_distance[at] <= 0f && _nearest[at] != i && _nearest[at] != None)
                    {
                        break; // a neighbour stands here
                    }

                    if (_road[at] >= RoadPavement)
                    {
                        if (t < best)
                        {
                            (best, p.FrontOnLength, p.Front) = (t, onLength, (sbyte)sign);
                        }

                        break;
                    }
                }
            }

            if (p.Front == 0)
            {
                p.FrontOnLength = p.HalfW * 1.4 < p.HalfL && p.Use == Use.Terrace;
            }
        }
    }

    // --- roads ---------------------------------------------------------------------------------------

    private void DrawRoads(StructureCell.Data data, double cellSizeMeters, RoadRegionStyle region)
    {
        double originEast = data.X * cellSizeMeters;
        double originNorth = data.Y * cellSizeMeters;
        _urbanGrid.Populate(data, originEast, originNorth, cellSizeMeters, isBlock: false);

        foreach (StructureCell.Line line in data.Lines)
        {
            if ((line.Flags & StructureCell.LineBridge) != 0 || line.Bridge != StructureCell.Bridge.None)
            {
                continue;
            }

            if (line.IsRail)
            {
                for (int i = 0; i + 3 < line.Points.Length; i += 2)
                {
                    double ax = line.Points[i] / _metres, ay = line.Points[i + 1] / _metres;
                    double bx = line.Points[i + 2] / _metres, by = line.Points[i + 3] / _metres;
                    DrawSegment(ax, ay, bx, by, 2.6 / _metres, 0.0, RoadBallast);
                }

                continue;
            }

            RoadSurfaceModel.ComputeLineMidpoint(line, originEast, originNorth, out double midEast, out double midNorth);
            float urbanity = _urbanGrid.SampleUrbanity(midEast, midNorth);
            RoadSurfaceStyle style = RoadSurfaceModel.Classify(
                line.Kind, midEast, midNorth, line.Width, urbanity, region);

            byte centre = style.Surface switch
            {
                RoadSurfaceType.Asphalt => RoadAsphalt,
                RoadSurfaceType.Paved => RoadPaved,
                RoadSurfaceType.Gravel => RoadGravel,
                _ => RoadDirt,
            };

            bool hasSidewalk = line.Kind != StructureCell.LineKind.Lane
                && style.IsUrban
                && style.Surface is RoadSurfaceType.Asphalt or RoadSurfaceType.Paved;
            double half = System.Math.Max(2.4, line.Width) * 0.5 / _metres;
            double pavement = hasSidewalk ? 2.2 / _metres : 0.0;

            for (int i = 0; i + 3 < line.Points.Length; i += 2)
            {
                double ax = line.Points[i] / _metres, ay = line.Points[i + 1] / _metres;
                double bx = line.Points[i + 2] / _metres, by = line.Points[i + 3] / _metres;
                DrawSegment(ax, ay, bx, by, half, pavement, centre);
            }
        }
    }

    private void DrawSegment(double ax, double ay, double bx, double by, double half, double pavement, byte centre)
    {
        double front = centre == RoadBallast ? 0.0 : 1.3 / _metres;
        double kerb = 0.35 / _metres;
        double reach = half + pavement + front;
        (int x0, int x1) = Range(System.Math.Min(ax, bx) - reach, System.Math.Max(ax, bx) + reach);
        (int y0, int y1) = Range(System.Math.Min(ay, by) - reach, System.Math.Max(ay, by) + reach);
        double vx = bx - ax, vy = by - ay;
        double lengthSquared = System.Math.Max(vx * vx + vy * vy, 1e-9);
        for (int y = y0; y <= y1; y++)
        {
            for (int x = x0; x <= x1; x++)
            {
                double px = x + 0.5 - ax, py = y + 0.5 - ay;
                double t = System.Math.Clamp((px * vx + py * vy) / lengthSquared, 0.0, 1.0);
                double dx = px - t * vx, dy = py - t * vy;
                double d2 = dx * dx + dy * dy;
                if (d2 > reach * reach)
                {
                    continue;
                }

                byte value = d2 <= half * half ? centre
                    : d2 <= (half + kerb) * (half + kerb) && pavement > 0.0 ? RoadKerb
                    : d2 <= (half + pavement) * (half + pavement) ? RoadPavement : RoadFront;
                ref byte old = ref _road[y * _size + x];
                old = System.Math.Max(old, value);
            }
        }
    }

    // --- cover ---------------------------------------------------------------------------------------

    private void BuildCover(byte[] cover)
    {
        int step = _size / CoverSize;
        int count = step * step;
        for (int y = 0; y < CoverSize; y++)
        {
            for (int x = 0; x < CoverSize; x++)
            {
                int sum = 0;
                for (int yy = 0; yy < step; yy++)
                {
                    int row = (y * step + yy) * _size + x * step;
                    for (int xx = 0; xx < step; xx++)
                    {
                        sum += _cover[row + xx];
                    }
                }

                cover[y * CoverSize + x] = (byte)(sum / count);
            }
        }

        int from = 0;
        for (int dim = CoverSize; dim > 1; dim >>= 1)
        {
            int to = from + dim * dim;
            int half = dim >> 1;
            for (int y = 0; y < half; y++)
            {
                int r0 = from + y * 2 * dim, r1 = r0 + dim;
                for (int x = 0; x < half; x++)
                {
                    cover[to + y * half + x] = (byte)((cover[r0 + x * 2] + cover[r0 + x * 2 + 1]
                        + cover[r1 + x * 2] + cover[r1 + x * 2 + 1] + 2) >> 2);
                }
            }

            from = to;
        }
    }

    private static uint Hash(uint a, uint b)
    {
        unchecked
        {
            uint h = a * 0x9E3779B1u ^ (b + 0x7F4A7C15u) * 0x85EBCA77u;
            h ^= h >> 15;
            h *= 0xC2B2AE3Du;
            return h ^ (h >> 13);
        }
    }
}
