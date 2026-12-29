using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>Physical road carriageway surface material (Spec 0148).</summary>
public enum RoadSurfaceType : byte { Asphalt = 0, Paved = 1, Gravel = 2, Dirt = 3 }

/// <summary>Regional WW2 1944 road character matching the 8 architectural kit profiles.</summary>
public enum RoadRegionStyle : byte
{
    WesternAtlantic = 0,
    British = 1,
    ParisUrban = 2,
    CentralEurope = 3,
    EasternEurope = 4,
    Mediterranean = 5,
    Nordic = 6,
    NorthAfrica = 7,
}

/// <summary>Classified road surface material, calibrated sRGB vertex tint, and shader flags.</summary>
public readonly record struct RoadSurfaceStyle(
    RoadSurfaceType Surface, float R, float G, float B, bool IsUrban, bool IsMajor, bool IsGrassyTrack)
{
    public float ShaderCode => (float)((int)Surface
        | (IsUrban ? 4 : 0)
        | (IsMajor ? 8 : 0)
        | (IsGrassyTrack ? 16 : 0));
}

/// <summary>Reusable 16x16 smoothed building-density grid for one 2 km cell or 8 km block (zero-alloc on reuse).</summary>
public sealed class RoadUrbanGrid
{
    public const int GridDim = 16;
    private const int GridCells = GridDim * GridDim;
    private const double ReferenceCellBucketAreaM2 = 15625.0; // (2000 / 16)^2
    private const double CellHalfSaturation = 3.2;
    private const double BlockHalfSaturation = 0.032;

    private readonly byte[] _grid = new byte[GridCells];
    private readonly float[] _raw = new float[GridCells];
    private double _originEast, _originNorth, _tileSizeMeters;
    private bool _populated;

    /// <summary>Populates smoothed [0, 1] urbanity from <paramref name="data"/> records and meshes (including block prisms).</summary>
    public void Populate(StructureCell.Data data, double originEast, double originNorth, double tileSizeMeters, bool isBlock)
    {
        ArgumentNullException.ThrowIfNull(data);
        (_originEast, _originNorth, _tileSizeMeters) = (originEast, originNorth, tileSizeMeters);

        if (tileSizeMeters <= 0.0 || double.IsNaN(tileSizeMeters) || double.IsInfinity(tileSizeMeters))
        {
            Array.Clear(_grid);
            _populated = false;
            return;
        }

        Array.Clear(_raw);
        double invBucket = GridDim / tileSizeMeters;
        double bucketSize = tileSizeMeters / GridDim;
        double bucketArea = bucketSize * bucketSize;

        AccumulateRecords(data.Records, invBucket, bucketArea, isBlock);
        AccumulateMeshes(data.Meshes, invBucket, bucketSize, bucketArea, isBlock);

        double halfSat = isBlock ? BlockHalfSaturation : CellHalfSaturation * (bucketArea / ReferenceCellBucketAreaM2);
        SmoothAndQuantize(halfSat);
        _populated = true;
    }

    /// <summary>Bilinearly samples smoothed urbanity in [0, 1] inside tile bounds; returns 0 outside bounds.</summary>
    public float SampleUrbanity(double worldEast, double worldNorth)
    {
        if (!_populated || _tileSizeMeters <= 0.0) return 0.0f;

        double localE = worldEast - _originEast, localN = worldNorth - _originNorth;
        if (localE < 0.0 || localE > _tileSizeMeters || localN < 0.0 || localN > _tileSizeMeters) return 0.0f;

        double u = localE * (GridDim / _tileSizeMeters) - 0.5;
        double v = localN * (GridDim / _tileSizeMeters) - 0.5;
        int x0 = (int)DeterministicMath.Floor(u), y0 = (int)DeterministicMath.Floor(v);
        double fx = u - x0, fy = v - y0;

        int cx0 = ClampIndex(x0), cx1 = ClampIndex(x0 + 1);
        int cy0 = ClampIndex(y0), cy1 = ClampIndex(y0 + 1);
        double v00 = _grid[cy0 * GridDim + cx0], v10 = _grid[cy0 * GridDim + cx1];
        double v01 = _grid[cy1 * GridDim + cx0], v11 = _grid[cy1 * GridDim + cx1];

        double bottom = v00 + (v10 - v00) * fx, top = v01 + (v11 - v01) * fx;
        return (float)DeterministicMath.Clamp((bottom + (top - bottom) * fy) * (1.0 / 255.0), 0.0, 1.0);
    }

    private void AccumulateRecords(StructureCell.Record[] records, double invBucket, double bucketArea, bool isBlock)
    {
        for (int i = 0; i < records.Length; i++)
        {
            ref readonly StructureCell.Record r = ref records[i];
            int gx = (int)DeterministicMath.Floor(r.East * invBucket);
            int gy = (int)DeterministicMath.Floor(r.North * invBucket);
            if ((uint)gx >= GridDim || (uint)gy >= GridDim) continue;

            double weight = isBlock
                ? DeterministicMath.Max(1200.0, (double)r.Length * r.Width * 4.0) / bucketArea
                : (0.90 + DeterministicMath.Clamp((DeterministicMath.Max(60.0, (double)r.Length * r.Width) - 60.0) / 180.0, 0.0, 3.10))
                    * ArchetypeUrbanMultiplier(r.Archetype);
            _raw[gy * GridDim + gx] += (float)weight;
        }
    }

    private void AccumulateMeshes(StructureCell.Mesh[] meshes, double invBucket, double bucketSize, double bucketArea, bool isBlock)
    {
        for (int i = 0; i < meshes.Length; i++)
        {
            StructureCell.Mesh mesh = meshes[i];
            float[] pts = mesh.Points;
            if (pts is null || pts.Length < 6) continue;

            int totalPts = pts.Length / 2;
            int outerCount = mesh.RingSizes is { Length: > 0 }
                ? (mesh.RingSizes[0] < totalPts ? mesh.RingSizes[0] : totalPts)
                : totalPts;
            if (outerCount < 3) continue;

            double minE = double.MaxValue, minN = double.MaxValue, maxE = double.MinValue, maxN = double.MinValue, twiceArea = 0.0;
            for (int k = 0; k < outerCount; k++)
            {
                double x0 = pts[k * 2], y0 = pts[k * 2 + 1];
                int next = k + 1 < outerCount ? k + 1 : 0;
                if (x0 < minE) minE = x0;
                if (x0 > maxE) maxE = x0;
                if (y0 < minN) minN = y0;
                if (y0 > maxN) maxN = y0;
                twiceArea += x0 * pts[next * 2 + 1] - pts[next * 2] * y0;
            }

            if (maxE < 0.0 || minE > _tileSizeMeters || maxN < 0.0 || minN > _tileSizeMeters) continue;

            double bboxArea = (maxE - minE) * (maxN - minN);
            double polyArea = DeterministicMath.Abs(twiceArea) * 0.5;
            if (polyArea < 1.0) polyArea = bboxArea;

            double weight = isBlock
                ? DeterministicMath.Max(300.0, polyArea) / bucketArea
                : DeterministicMath.Max(1.0, polyArea / 100.0) * ArchetypeUrbanMultiplier(mesh.Archetype);

            int gx0 = ClampIndex((int)DeterministicMath.Floor(minE * invBucket));
            int gx1 = ClampIndex((int)DeterministicMath.Floor(maxE * invBucket));
            int gy0 = ClampIndex((int)DeterministicMath.Floor(minN * invBucket));
            int gy1 = ClampIndex((int)DeterministicMath.Floor(maxN * invBucket));

            if (gx0 == gx1 && gy0 == gy1)
            {
                _raw[gy0 * GridDim + gx0] += (float)weight;
                continue;
            }

            if (bboxArea <= 1e-6)
            {
                int cgx = ClampIndex((int)DeterministicMath.Floor((minE + maxE) * 0.5 * invBucket));
                int cgy = ClampIndex((int)DeterministicMath.Floor((minN + maxN) * 0.5 * invBucket));
                _raw[cgy * GridDim + cgx] += (float)weight;
                continue;
            }

            double invBboxArea = 1.0 / bboxArea;
            for (int gy = gy0; gy <= gy1; gy++)
            {
                double oy = DeterministicMath.Min(maxN, (gy + 1) * bucketSize) - DeterministicMath.Max(minN, gy * bucketSize);
                if (oy <= 0.0) continue;

                int row = gy * GridDim;
                for (int gx = gx0; gx <= gx1; gx++)
                {
                    double ox = DeterministicMath.Min(maxE, (gx + 1) * bucketSize) - DeterministicMath.Max(minE, gx * bucketSize);
                    if (ox > 0.0) _raw[row + gx] += (float)(weight * (ox * oy * invBboxArea));
                }
            }
        }
    }

    private void SmoothAndQuantize(double halfSat)
    {
        for (int y = 0; y < GridDim; y++)
        {
            int row = y * GridDim;
            for (int x = 0; x < GridDim; x++)
            {
                double acc = 0.0, wSum = 0.0;
                for (int dy = -1; dy <= 1; dy++)
                {
                    int ny = y + dy;
                    if ((uint)ny >= GridDim) continue;
                    int nRow = ny * GridDim;
                    for (int dx = -1; dx <= 1; dx++)
                    {
                        int nx = x + dx;
                        if ((uint)nx >= GridDim) continue;
                        double kw = (dx == 0 && dy == 0) ? 8.0 : ((dx == 0 || dy == 0) ? 2.0 : 1.0);
                        acc += _raw[nRow + nx] * kw;
                        wSum += kw;
                    }
                }

                double smoothed = wSum > 0.0 ? acc / wSum : 0.0;
                double u = smoothed > 0.0 ? smoothed / (smoothed + halfSat) : 0.0;
                int q = (int)(u * 255.0 + 0.5);
                _grid[row + x] = (byte)(q < 0 ? 0 : (q > 255 ? 255 : q));
            }
        }
    }

    private static int ClampIndex(int idx) => idx < 0 ? 0 : (idx >= GridDim ? GridDim - 1 : idx);

    private static double ArchetypeUrbanMultiplier(byte archetype) => archetype switch
    {
        1 or 2 => 1.40,              // townhouse, apartment
        3 or 4 or 5 or 20 => 0.40,   // farmhouse, barn, shed, windmill
        _ => 1.0,
    };
}

/// <summary>Engine-free, deterministic, zero-allocation road surface classifier (Spec 0148).</summary>
public static class RoadSurfaceModel
{
    private const double MajorCellScaleMeters = 1800.0;
    private const double MinorCellScaleMeters = 650.0;
    private const double AgeCellScaleMeters = 260.0;
    private const double RuralAnchor = 0.18, VillageAnchor = 0.35, UrbanAnchor = 0.50, UrbanKerbThreshold = 0.45;
    private const double GrassyTrackMaxUrbanity = 0.40;
    private const uint TrackSalt = 0x6C8E9CF5u;

    // Symmetric 33-point CDF for smoothstep-interpolated 2D value noise (uniform marginal on [0, 1]).
    private static readonly double[] ValueNoiseCdf =
    {
        0.00000, 0.00214, 0.00902, 0.02000, 0.03576, 0.05576, 0.07987, 0.10846,
        0.14052, 0.17660, 0.21617, 0.25853, 0.30360, 0.35083, 0.39934, 0.44952,
        0.50000, 0.55048, 0.60066, 0.64917, 0.69640, 0.74147, 0.78383, 0.82340,
        0.85948, 0.89154, 0.92013, 0.94424, 0.96424, 0.98000, 0.99098, 0.99786, 1.00000,
    };

    private readonly record struct MixPct(byte Asphalt, byte Paved, byte Gravel);
    private readonly record struct Rgb(float R, float G, float B);

    // Indexed by [region * 3 + band], band: 0 = Rural, 1 = Village, 2 = Urban.
    private static readonly MixPct[] PrimaryMix =
    {
        new(80, 20, 0),  new(80, 20, 0),  new(80, 20, 0),  // WesternAtlantic
        new(85, 15, 0),  new(85, 15, 0),  new(85, 15, 0),  // British
        new(75, 25, 0),  new(75, 25, 0),  new(75, 25, 0),  // ParisUrban
        new(78, 22, 0),  new(78, 22, 0),  new(78, 22, 0),  // CentralEurope
        new(45, 20, 35), new(50, 30, 20), new(55, 45, 0),  // EasternEurope
        new(60, 25, 15), new(62, 30, 8),  new(65, 35, 0),  // Mediterranean
        new(60, 15, 25), new(62, 25, 13), new(65, 35, 0),  // Nordic
        new(55, 15, 30), new(58, 27, 15), new(60, 40, 0),  // NorthAfrica
    };

    private static readonly MixPct[] SecondaryMix =
    {
        new(60, 18, 22), new(63, 27, 10), new(65, 35, 0),  // WesternAtlantic
        new(65, 15, 20), new(68, 22, 10), new(72, 28, 0),  // British
        new(60, 22, 18), new(58, 34, 8),  new(55, 45, 0),  // ParisUrban
        new(58, 20, 22), new(60, 29, 11), new(62, 38, 0),  // CentralEurope
        new(40, 15, 45), new(48, 25, 27), new(55, 35, 10), // EasternEurope
        new(55, 20, 25), new(58, 30, 12), new(60, 40, 0),  // Mediterranean
        new(42, 13, 45), new(52, 23, 25), new(62, 33, 5),  // Nordic
        new(40, 15, 45), new(48, 25, 27), new(55, 35, 10), // NorthAfrica
    };

    private static readonly MixPct[] TertiaryMix =
    {
        new(35, 15, 40), new(35, 30, 35), new(50, 50, 0),  // WesternAtlantic
        new(40, 15, 38), new(42, 28, 30), new(60, 40, 0),  // British
        new(35, 20, 35), new(30, 40, 30), new(38, 62, 0),  // ParisUrban
        new(33, 17, 40), new(32, 36, 32), new(40, 60, 0),  // CentralEurope
        new(15, 10, 47), new(20, 25, 45), new(35, 55, 10), // EasternEurope
        new(28, 15, 42), new(30, 35, 35), new(40, 60, 0),  // Mediterranean
        new(25, 10, 50), new(30, 25, 45), new(48, 47, 5),  // Nordic
        new(18, 10, 45), new(22, 23, 45), new(40, 48, 12), // NorthAfrica
    };

    private static readonly MixPct[] MinorMix =
    {
        new(15, 5, 45),  new(25, 30, 35), new(45, 50, 5),  // WesternAtlantic
        new(22, 5, 45),  new(35, 28, 30), new(65, 35, 0),  // British
        new(15, 8, 45),  new(22, 38, 32), new(35, 60, 5),  // ParisUrban
        new(14, 6, 45),  new(22, 35, 33), new(35, 60, 5),  // CentralEurope
        new(5, 0, 35),   new(10, 20, 45), new(25, 55, 15), // EasternEurope
        new(12, 5, 43),  new(20, 35, 35), new(35, 60, 5),  // Mediterranean
        new(10, 3, 50),  new(20, 25, 43), new(42, 48, 10), // Nordic
        new(5, 0, 35),   new(12, 20, 43), new(25, 50, 20), // NorthAfrica
    };

    private static readonly MixPct[] LaneMix =
    {
        new(0, 0, 30), new(0, 15, 55), new(0, 15, 55), // WesternAtlantic
        new(0, 0, 35), new(0, 16, 56), new(0, 18, 55), // British
        new(0, 0, 32), new(0, 18, 54), new(0, 22, 53), // ParisUrban
        new(0, 0, 30), new(0, 16, 54), new(0, 18, 52), // CentralEurope
        new(0, 0, 20), new(0, 10, 45), new(0, 10, 45), // EasternEurope
        new(0, 0, 32), new(0, 16, 54), new(0, 18, 52), // Mediterranean
        new(0, 0, 35), new(0, 12, 58), new(0, 12, 58), // Nordic
        new(0, 0, 22), new(0, 10, 45), new(0, 10, 45), // NorthAfrica
    };

    // Calibrated sRGB palettes indexed by [region * 4 + (int)surface]: Asphalt, Paved, Gravel, Dirt.
    private static readonly Rgb[] BasePalettes =
    {
        new(0.304f, 0.309f, 0.315f), new(0.402f, 0.400f, 0.397f), new(0.512f, 0.494f, 0.448f), new(0.390f, 0.344f, 0.278f), // WesternAtlantic
        new(0.296f, 0.301f, 0.308f), new(0.392f, 0.392f, 0.394f), new(0.500f, 0.486f, 0.450f), new(0.378f, 0.335f, 0.274f), // British
        new(0.300f, 0.305f, 0.312f), new(0.408f, 0.406f, 0.404f), new(0.518f, 0.500f, 0.454f), new(0.396f, 0.350f, 0.284f), // ParisUrban
        new(0.310f, 0.314f, 0.320f), new(0.406f, 0.400f, 0.392f), new(0.502f, 0.488f, 0.450f), new(0.386f, 0.338f, 0.268f), // CentralEurope
        new(0.315f, 0.319f, 0.325f), new(0.408f, 0.403f, 0.395f), new(0.498f, 0.482f, 0.440f), new(0.378f, 0.330f, 0.262f), // EasternEurope
        new(0.355f, 0.359f, 0.365f), new(0.465f, 0.448f, 0.412f), new(0.558f, 0.534f, 0.474f), new(0.440f, 0.385f, 0.305f), // Mediterranean
        new(0.295f, 0.300f, 0.308f), new(0.396f, 0.398f, 0.402f), new(0.485f, 0.490f, 0.485f), new(0.382f, 0.338f, 0.274f), // Nordic
        new(0.368f, 0.371f, 0.376f), new(0.476f, 0.456f, 0.412f), new(0.582f, 0.556f, 0.490f), new(0.530f, 0.465f, 0.360f), // NorthAfrica
    };

    /// <summary>Maps an architectural kit identifier (e.g. <c>french_atlantic</c>) to a regional road style.</summary>
    public static RoadRegionStyle RegionFromKitId(string? kitId)
    {
        if (string.IsNullOrWhiteSpace(kitId)) return RoadRegionStyle.WesternAtlantic;
        ReadOnlySpan<char> id = kitId.AsSpan().Trim();
        if (id.Equals("british_victorian", StringComparison.OrdinalIgnoreCase) || id.Equals("british", StringComparison.OrdinalIgnoreCase)) return RoadRegionStyle.British;
        if (id.Equals("paris_haussmann", StringComparison.OrdinalIgnoreCase) || id.Equals("paris", StringComparison.OrdinalIgnoreCase)) return RoadRegionStyle.ParisUrban;
        if (id.Equals("central_europe", StringComparison.OrdinalIgnoreCase)) return RoadRegionStyle.CentralEurope;
        if (id.Equals("eastern_europe", StringComparison.OrdinalIgnoreCase)) return RoadRegionStyle.EasternEurope;
        if (id.Equals("mediterranean", StringComparison.OrdinalIgnoreCase)) return RoadRegionStyle.Mediterranean;
        if (id.Equals("nordic", StringComparison.OrdinalIgnoreCase)) return RoadRegionStyle.Nordic;
        if (id.Equals("north_africa", StringComparison.OrdinalIgnoreCase) || id.Equals("northafrica", StringComparison.OrdinalIgnoreCase)) return RoadRegionStyle.NorthAfrica;
        return RoadRegionStyle.WesternAtlantic;
    }

    /// <summary>Returns the canonical position-independent style for a road class.</summary>
    public static RoadSurfaceStyle ClassifyDefault(StructureCell.LineKind kind)
    {
        RoadSurfaceType surface = kind switch
        {
            StructureCell.LineKind.Primary or StructureCell.LineKind.Secondary => RoadSurfaceType.Asphalt,
            StructureCell.LineKind.Tertiary => RoadSurfaceType.Paved,
            StructureCell.LineKind.Minor => RoadSurfaceType.Gravel,
            StructureCell.LineKind.Lane => RoadSurfaceType.Dirt,
            _ => RoadSurfaceType.Gravel,
        };
        bool isMajor = kind is StructureCell.LineKind.Primary or StructureCell.LineKind.Secondary;
        Rgb c = BasePalettes[(int)surface];
        return new RoadSurfaceStyle(surface, c.R, c.G, c.B, false, isMajor, kind == StructureCell.LineKind.Lane);
    }

    /// <summary>Classifies a road segment's surface type, weathered sRGB tint, and shader flags deterministically.</summary>
    public static RoadSurfaceStyle Classify(
        StructureCell.LineKind kind, double worldEast, double worldNorth, float widthMeters, float urbanity, RoadRegionStyle region)
    {
        int regionIdx = (uint)region <= (uint)RoadRegionStyle.NorthAfrica ? (int)region : 0;
        double u = double.IsNaN(urbanity) ? 0.0 : DeterministicMath.Clamp(urbanity, 0.0, 1.0);
        double w = double.IsNaN(widthMeters) ? 0.0 : widthMeters;

        if (kind is StructureCell.LineKind.Rail or StructureCell.LineKind.NarrowGauge or StructureCell.LineKind.RailService)
        {
            Rgb ballast = BasePalettes[regionIdx * 4 + (int)RoadSurfaceType.Gravel];
            return new RoadSurfaceStyle(RoadSurfaceType.Gravel, ballast.R, ballast.G, ballast.B, false, false, false);
        }

        double cellScale = kind is StructureCell.LineKind.Primary or StructureCell.LineKind.Secondary or StructureCell.LineKind.Tertiary
            ? MajorCellScaleMeters : MinorCellScaleMeters;
        uint kindSalt = KindSalt(kind);
        double surfaceNoise = EqualizedNoise2D(worldEast / cellScale, worldNorth / cellScale, kindSalt);

        MixPct[] table = kind switch
        {
            StructureCell.LineKind.Primary => PrimaryMix,
            StructureCell.LineKind.Secondary => SecondaryMix,
            StructureCell.LineKind.Tertiary => TertiaryMix,
            StructureCell.LineKind.Minor => MinorMix,
            _ => LaneMix,
        };

        RoadSurfaceType surface = SelectSurface(table, regionIdx, u, surfaceNoise);
        bool isMajor = kind == StructureCell.LineKind.Primary || (kind == StructureCell.LineKind.Secondary && w >= 6.0);
        bool isUrban = u >= UrbanKerbThreshold && surface != RoadSurfaceType.Dirt;

        bool isGrassyTrack = false;
        if (kind == StructureCell.LineKind.Lane && u < GrassyTrackMaxUrbanity)
        {
            double trackChance = surface == RoadSurfaceType.Dirt
                ? (regionIdx == (int)RoadRegionStyle.NorthAfrica ? 0.30 : 0.88)
                : (surface == RoadSurfaceType.Gravel ? (regionIdx == (int)RoadRegionStyle.NorthAfrica ? 0.14 : 0.40) : 0.0);
            if (trackChance > 0.0)
            {
                isGrassyTrack = EqualizedNoise2D(worldEast / MinorCellScaleMeters, worldNorth / MinorCellScaleMeters, TrackSalt) < trackChance;
            }
        }

        ComputeWeatheredColor(regionIdx, surface, kind, worldEast, worldNorth, kindSalt, out float r, out float g, out float b);
        return new RoadSurfaceStyle(surface, r, g, b, isUrban, isMajor, isGrassyTrack);
    }

    /// <summary>Computes the world-space arc-length midpoint of <paramref name="line"/>, bit-invariant to vertex reversal.</summary>
    public static void ComputeLineMidpoint(
        StructureCell.Line line, double originEast, double originNorth, out double midEast, out double midNorth)
    {
        if (line is null || line.Points is null || line.Points.Length < 2)
        {
            (midEast, midNorth) = (originEast, originNorth);
            return;
        }

        float[] pts = line.Points;
        int ptCount = pts.Length / 2;
        if (ptCount == 1)
        {
            (midEast, midNorth) = (originEast + pts[0], originNorth + pts[1]);
            return;
        }

        bool reverse = ShouldReverseForCanonicalOrder(pts, ptCount);
        double totalLen = 0.0;
        for (int k = 0; k < ptCount - 1; k++)
        {
            int i0 = reverse ? (ptCount - 1 - k) : k, i1 = reverse ? (ptCount - 2 - k) : (k + 1);
            double dx = (double)pts[i1 * 2] - pts[i0 * 2], dy = (double)pts[i1 * 2 + 1] - pts[i0 * 2 + 1];
            totalLen += DeterministicMath.Sqrt(dx * dx + dy * dy);
        }

        if (totalLen <= 1e-9)
        {
            int first = reverse ? (ptCount - 1) : 0, last = reverse ? 0 : (ptCount - 1);
            midEast = originEast + 0.5 * ((double)pts[first * 2] + pts[last * 2]);
            midNorth = originNorth + 0.5 * ((double)pts[first * 2 + 1] + pts[last * 2 + 1]);
            return;
        }

        double halfLen = totalLen * 0.5, acc = 0.0;
        for (int k = 0; k < ptCount - 1; k++)
        {
            int i0 = reverse ? (ptCount - 1 - k) : k, i1 = reverse ? (ptCount - 2 - k) : (k + 1);
            double ax = pts[i0 * 2], ay = pts[i0 * 2 + 1];
            double dx = pts[i1 * 2] - ax, dy = pts[i1 * 2 + 1] - ay;
            double segLen = DeterministicMath.Sqrt(dx * dx + dy * dy);
            if (segLen > 0.0 && acc + segLen >= halfLen)
            {
                double t = DeterministicMath.Clamp((halfLen - acc) / segLen, 0.0, 1.0);
                (midEast, midNorth) = (originEast + ax + dx * t, originNorth + ay + dy * t);
                return;
            }

            acc += segLen;
        }

        int endIdx = reverse ? 0 : (ptCount - 1);
        (midEast, midNorth) = (originEast + pts[endIdx * 2], originNorth + pts[endIdx * 2 + 1]);
    }

    private static bool ShouldReverseForCanonicalOrder(float[] pts, int ptCount)
    {
        for (int i = 0, j = ptCount - 1; i < j; i++, j--)
        {
            if (pts[i * 2] != pts[j * 2]) return pts[i * 2] > pts[j * 2];
            if (pts[i * 2 + 1] != pts[j * 2 + 1]) return pts[i * 2 + 1] > pts[j * 2 + 1];
        }

        return false;
    }

    private static RoadSurfaceType SelectSurface(MixPct[] table, int regionIdx, double u, double noise)
    {
        int baseIdx = regionIdx * 3;
        MixPct a, b;
        double t;
        if (u <= RuralAnchor) { a = b = table[baseIdx]; t = 0.0; }
        else if (u < VillageAnchor) { a = table[baseIdx]; b = table[baseIdx + 1]; t = (u - RuralAnchor) / (VillageAnchor - RuralAnchor); }
        else if (u < UrbanAnchor) { a = table[baseIdx + 1]; b = table[baseIdx + 2]; t = (u - VillageAnchor) / (UrbanAnchor - VillageAnchor); }
        else { a = b = table[baseIdx + 2]; t = 0.0; }

        double pA = DeterministicMath.Lerp(a.Asphalt, b.Asphalt, t);
        double pP = DeterministicMath.Lerp(a.Paved, b.Paved, t);
        double pG = DeterministicMath.Lerp(a.Gravel, b.Gravel, t);

        double pct = DeterministicMath.Clamp(noise, 0.0, 0.999999) * 100.0;
        if (pA > 0.0 && pct < pA) return RoadSurfaceType.Asphalt;
        double cP = pA + pP;
        if (pP > 0.0 && pct < cP) return RoadSurfaceType.Paved;
        double cG = cP + pG;
        if (pG > 0.0 && pct < cG) return RoadSurfaceType.Gravel;
        if (100.0 - cG < 0.01) return pG > 0.0 ? RoadSurfaceType.Gravel : (pP > 0.0 ? RoadSurfaceType.Paved : RoadSurfaceType.Asphalt);
        return RoadSurfaceType.Dirt;
    }

    private static void ComputeWeatheredColor(
        int regionIdx, RoadSurfaceType surface, StructureCell.LineKind kind, double worldEast, double worldNorth, uint kindSalt,
        out float r, out float g, out float b)
    {
        Rgb baseCol = BasePalettes[regionIdx * 4 + (int)surface];
        double age = (EqualizedNoise2D(worldEast / AgeCellScaleMeters, worldNorth / AgeCellScaleMeters, kindSalt ^ 0x517CC1B7u) - 0.5) * 2.0;
        double tint = (EqualizedNoise2D(worldEast / AgeCellScaleMeters, worldNorth / AgeCellScaleMeters, kindSalt ^ 0x9E3779B9u) - 0.5) * 2.0;
        double classDelta = surface == RoadSurfaceType.Asphalt
            ? kind switch { StructureCell.LineKind.Primary => -0.010, StructureCell.LineKind.Secondary => 0.0, StructureCell.LineKind.Tertiary => 0.007, _ => 0.012 }
            : 0.0;

        double dLuma = age * 0.024 + classDelta;
        (double tr, double tg, double tb) = surface switch
        {
            RoadSurfaceType.Asphalt => (-0.0015, 0.0, 0.0015),
            RoadSurfaceType.Paved => (0.006, 0.0, -0.006),
            RoadSurfaceType.Gravel => (0.008, 0.003, -0.008),
            _ => (0.008, 0.003, -0.008),
        };

        double rVal = baseCol.R + dLuma + tr * tint;
        double gVal = baseCol.G + dLuma + tg * tint;
        double bVal = baseCol.B + dLuma + tb * tint;
        if (surface == RoadSurfaceType.Asphalt)
        {
            bVal = DeterministicMath.Clamp(bVal, rVal + 0.008, rVal + 0.014);
            gVal = DeterministicMath.Clamp(gVal, rVal + 0.002, bVal - 0.002);
        }

        r = (float)DeterministicMath.Clamp(rVal, 0.14, 0.88);
        g = (float)DeterministicMath.Clamp(gVal, 0.14, 0.88);
        b = (float)DeterministicMath.Clamp(bVal, 0.12, 0.88);
    }

    private static uint KindSalt(StructureCell.LineKind kind) => kind switch
    {
        StructureCell.LineKind.Primary => 0x1B873593u,
        StructureCell.LineKind.Secondary => 0x85EBCA6Bu,
        StructureCell.LineKind.Tertiary => 0xC2B2AE35u,
        StructureCell.LineKind.Minor => 0x27D4EB2Fu,
        StructureCell.LineKind.Lane => 0x165667B1u,
        _ => 0x9E3779B1u,
    };

    private static double EqualizedNoise2D(double x, double y, uint salt)
    {
        double pos = ValueNoise2D(x, y, salt) * 32.0;
        int idx = (int)pos;
        if (idx < 0) return 0.0;
        if (idx >= 32) return 1.0;
        return ValueNoiseCdf[idx] + (ValueNoiseCdf[idx + 1] - ValueNoiseCdf[idx]) * (pos - idx);
    }

    private static double ValueNoise2D(double x, double y, uint salt)
    {
        double fxFloor = DeterministicMath.Floor(x), fyFloor = DeterministicMath.Floor(y);
        int ix = (int)fxFloor, iy = (int)fyFloor;
        double fx = x - fxFloor, fy = y - fyFloor;
        double ux = fx * fx * (3.0 - 2.0 * fx), uy = fy * fy * (3.0 - 2.0 * fy);
        double a = HashToUnit(ix, iy, salt), b = HashToUnit(ix + 1, iy, salt);
        double c = HashToUnit(ix, iy + 1, salt), d = HashToUnit(ix + 1, iy + 1, salt);
        double low = a + (b - a) * ux, high = c + (d - c) * ux;
        return low + (high - low) * uy;
    }

    private static double HashToUnit(int ix, int iy, uint salt)
    {
        unchecked
        {
            uint h = ((uint)ix * 0x9E3779B1u) ^ ((uint)iy * 0x85EBCA77u) ^ (salt * 0xC2B2AE3Du);
            h ^= h >> 16;
            h *= 0x7FEB352Du;
            h ^= h >> 15;
            h *= 0x846CA68Bu;
            h ^= h >> 16;
            return (h & 0xFFFFFFu) * (1.0 / 16777216.0);
        }
    }
}
