using System;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>Unit tests for deterministic road surface classification and urbanity grid (Spec 0147).</summary>
public class RoadSurfaceModelTests
{
    [Theory]
    [InlineData("french_atlantic", RoadRegionStyle.WesternAtlantic)]
    [InlineData("british_victorian", RoadRegionStyle.British)]
    [InlineData("paris_haussmann", RoadRegionStyle.ParisUrban)]
    [InlineData("central_europe", RoadRegionStyle.CentralEurope)]
    [InlineData("eastern_europe", RoadRegionStyle.EasternEurope)]
    [InlineData("mediterranean", RoadRegionStyle.Mediterranean)]
    [InlineData("nordic", RoadRegionStyle.Nordic)]
    [InlineData("north_africa", RoadRegionStyle.NorthAfrica)]
    [InlineData("  BRITISH_VICTORIAN  ", RoadRegionStyle.British)]
    [InlineData(null, RoadRegionStyle.WesternAtlantic)]
    [InlineData("", RoadRegionStyle.WesternAtlantic)]
    [InlineData("unknown_kit", RoadRegionStyle.WesternAtlantic)]
    public void RegionFromKitId_maps_all_eight_kits_and_defaults(string? kitId, RoadRegionStyle expected)
    {
        Assert.Equal(expected, RoadSurfaceModel.RegionFromKitId(kitId));
    }

    [Fact]
    public void ShaderCode_packs_surface_and_flags_in_contract_bit_layout()
    {
        Assert.Equal(0.0f, new RoadSurfaceStyle(RoadSurfaceType.Asphalt, 0.3f, 0.3f, 0.3f, false, false, false).ShaderCode);
        Assert.Equal(1.0f, new RoadSurfaceStyle(RoadSurfaceType.Paved, 0.5f, 0.5f, 0.5f, false, false, false).ShaderCode);
        Assert.Equal(2.0f, new RoadSurfaceStyle(RoadSurfaceType.Gravel, 0.6f, 0.6f, 0.5f, false, false, false).ShaderCode);
        Assert.Equal(3.0f, new RoadSurfaceStyle(RoadSurfaceType.Dirt, 0.4f, 0.3f, 0.2f, false, false, false).ShaderCode);
        Assert.Equal(12.0f, new RoadSurfaceStyle(RoadSurfaceType.Asphalt, 0.3f, 0.3f, 0.3f, true, true, false).ShaderCode);
        Assert.Equal(19.0f, new RoadSurfaceStyle(RoadSurfaceType.Dirt, 0.4f, 0.3f, 0.2f, false, false, true).ShaderCode);
        Assert.Equal(31.0f, new RoadSurfaceStyle(RoadSurfaceType.Dirt, 0.4f, 0.3f, 0.2f, true, true, true).ShaderCode);
    }

    [Fact]
    public void ClassifyDefault_produces_valid_calibrated_styles_for_every_line_kind()
    {
        foreach (StructureCell.LineKind kind in Enum.GetValues<StructureCell.LineKind>())
        {
            RoadSurfaceStyle style = RoadSurfaceModel.ClassifyDefault(kind);
            Assert.InRange(style.R, 0.1f, 0.9f);
            Assert.InRange(style.G, 0.1f, 0.9f);
            Assert.InRange(style.B, 0.1f, 0.9f);
        }

        RoadSurfaceStyle primary = RoadSurfaceModel.ClassifyDefault(StructureCell.LineKind.Primary);
        Assert.Equal(RoadSurfaceType.Asphalt, primary.Surface);
        Assert.True(primary.IsMajor);
        Assert.True(primary.B >= primary.R);

        RoadSurfaceStyle lane = RoadSurfaceModel.ClassifyDefault(StructureCell.LineKind.Lane);
        Assert.Equal(RoadSurfaceType.Dirt, lane.Surface);
        Assert.True(lane.R > lane.B);
    }

    [Fact]
    public void Surface_ratios_match_ww2_mix_across_road_classes_and_urbanity()
    {
        // 40 x 40 well-spaced samples (3 km spacing > 1100 m noise cell) for accurate proportions.
        const int grid = 40;
        const int total = grid * grid;

        static int[] CountSurfaces(StructureCell.LineKind kind, float width, float urbanity, RoadRegionStyle region,
            out int majorCount, out int urbanCount, out int grassyCount)
        {
            int[] counts = new int[4];
            majorCount = 0;
            urbanCount = 0;
            grassyCount = 0;
            for (int iy = 0; iy < grid; iy++)
            {
                for (int ix = 0; ix < grid; ix++)
                {
                    double e = ix * 3373.0 + iy * 419.0 - 40000.0;
                    double n = iy * 3499.0 + ix * 317.0 - 25000.0;
                    RoadSurfaceStyle s = RoadSurfaceModel.Classify(kind, e, n, width, urbanity, region);
                    counts[(int)s.Surface]++;
                    if (s.IsMajor) majorCount++;
                    if (s.IsUrban) urbanCount++;
                    if (s.IsGrassyTrack) grassyCount++;
                }
            }

            return counts;
        }

        // Primary: mostly Asphalt, remainder Paved, never Dirt, always IsMajor.
        int[] priW = CountSurfaces(StructureCell.LineKind.Primary, 9.0f, 0.1f, RoadRegionStyle.WesternAtlantic, out int priMajor, out _, out _);
        Assert.InRange(priW[(int)RoadSurfaceType.Asphalt] / (double)total, 0.72, 0.88);
        Assert.InRange(priW[(int)RoadSurfaceType.Paved] / (double)total, 0.12, 0.28);
        Assert.Equal(0, priW[(int)RoadSurfaceType.Dirt]);
        Assert.Equal(total, priMajor);

        // Secondary: Urban mostly Asphalt/Paved; Rural mixes Gravel; IsMajor depends on width >= 6 m.
        int[] secUrban = CountSurfaces(StructureCell.LineKind.Secondary, 7.0f, 0.75f, RoadRegionStyle.WesternAtlantic, out int secWideMajor, out int secUrbanFlag, out _);
        Assert.InRange(secUrban[(int)RoadSurfaceType.Asphalt] / (double)total, 0.56, 0.74);
        Assert.InRange(secUrban[(int)RoadSurfaceType.Paved] / (double)total, 0.26, 0.44);
        Assert.Equal(0, secUrban[(int)RoadSurfaceType.Dirt]);
        Assert.Equal(total, secWideMajor);
        Assert.Equal(total, secUrbanFlag);

        _ = CountSurfaces(StructureCell.LineKind.Secondary, 5.5f, 0.1f, RoadRegionStyle.WesternAtlantic, out int secNarrowMajor, out _, out _);
        Assert.Equal(0, secNarrowMajor);

        int[] secEastRural = CountSurfaces(StructureCell.LineKind.Secondary, 6.5f, 0.05f, RoadRegionStyle.EasternEurope, out _, out _, out _);
        Assert.InRange(secEastRural[(int)RoadSurfaceType.Gravel] / (double)total, 0.36, 0.54);

        // Tertiary: Urban higher Paved in Paris/Central/Med; Rural includes Gravel & Dirt.
        int[] terParis = CountSurfaces(StructureCell.LineKind.Tertiary, 5.5f, 0.8f, RoadRegionStyle.ParisUrban, out _, out _, out _);
        Assert.True(terParis[(int)RoadSurfaceType.Paved] > terParis[(int)RoadSurfaceType.Asphalt]);

        int[] terEastRural = CountSurfaces(StructureCell.LineKind.Tertiary, 5.5f, 0.05f, RoadRegionStyle.EasternEurope, out _, out _, out _);
        Assert.InRange(terEastRural[(int)RoadSurfaceType.Dirt] / (double)total, 0.20, 0.36);

        // Minor: Urban UK mostly Asphalt; Paris/Central/Med mostly Paved; Rural Gravel + Dirt.
        int[] minUkUrban = CountSurfaces(StructureCell.LineKind.Minor, 4.5f, 0.8f, RoadRegionStyle.British, out _, out _, out _);
        Assert.InRange(minUkUrban[(int)RoadSurfaceType.Asphalt] / (double)total, 0.56, 0.74);

        int[] minRuralW = CountSurfaces(StructureCell.LineKind.Minor, 4.5f, 0.05f, RoadRegionStyle.WesternAtlantic, out _, out _, out _);
        Assert.InRange(minRuralW[(int)RoadSurfaceType.Gravel] / (double)total, 0.36, 0.54);
        Assert.InRange(minRuralW[(int)RoadSurfaceType.Dirt] / (double)total, 0.26, 0.44);

        int[] minRuralEast = CountSurfaces(StructureCell.LineKind.Minor, 4.5f, 0.05f, RoadRegionStyle.EasternEurope, out _, out _, out _);
        Assert.InRange(minRuralEast[(int)RoadSurfaceType.Dirt] / (double)total, 0.52, 0.68);

        // Lane: never Asphalt; rural ~30% Gravel / ~70% Dirt with high grassy-track coverage.
        int[] laneRural = CountSurfaces(StructureCell.LineKind.Lane, 3.0f, 0.05f, RoadRegionStyle.WesternAtlantic, out int laneMajor, out int laneRuralUrban, out int laneGrassy);
        Assert.Equal(0, laneRural[(int)RoadSurfaceType.Asphalt]);
        Assert.Equal(0, laneMajor);
        Assert.Equal(0, laneRuralUrban);
        Assert.InRange(laneRural[(int)RoadSurfaceType.Gravel] / (double)total, 0.22, 0.38);
        Assert.InRange(laneRural[(int)RoadSurfaceType.Dirt] / (double)total, 0.62, 0.78);
        Assert.InRange(laneGrassy / (double)total, 0.64, 0.84); // ~0.70*0.88 + 0.30*0.40 = 0.736

        // Village-edge lane (u = 0.38 < 0.40) can still produce grassy tracks.
        _ = CountSurfaces(StructureCell.LineKind.Lane, 3.0f, 0.38f, RoadRegionStyle.WesternAtlantic, out _, out _, out int laneVillageEdgeGrassy);
        Assert.True(laneVillageEdgeGrassy > total / 5);

        // Urban Lane: still never Asphalt, IsUrban false on Dirt.
        int[] laneUrban = CountSurfaces(StructureCell.LineKind.Lane, 3.0f, 0.8f, RoadRegionStyle.WesternAtlantic, out _, out int laneUrbanFlag, out int laneUrbanGrassy);
        Assert.Equal(0, laneUrban[(int)RoadSurfaceType.Asphalt]);
        Assert.Equal(0, laneUrbanGrassy);
        Assert.Equal(total - laneUrban[(int)RoadSurfaceType.Dirt], laneUrbanFlag);
    }

    [Fact]
    public void All_eight_regions_respect_invariants_and_color_calibration()
    {
        static double Luma(RoadSurfaceStyle s) => 0.299 * s.R + 0.587 * s.G + 0.114 * s.B;

        foreach (RoadRegionStyle region in Enum.GetValues<RoadRegionStyle>())
        {
            double[] lumaSum = new double[4];
            int[] counts = new int[4];
            double minAsphaltLuma = double.MaxValue, maxAsphaltLuma = double.MinValue;

            StructureCell.LineKind[] kinds =
            {
                StructureCell.LineKind.Primary,
                StructureCell.LineKind.Secondary,
                StructureCell.LineKind.Tertiary,
                StructureCell.LineKind.Minor,
                StructureCell.LineKind.Lane,
            };

            foreach (StructureCell.LineKind kind in kinds)
            {
                for (int i = 0; i < 120; i++)
                {
                    double e = i * 1777.0 + (int)region * 9000.0;
                    double n = i * 2311.0 - 15000.0;
                    float urb = (i % 3) switch { 0 => 0.05f, 1 => 0.35f, _ => 0.80f };
                    RoadSurfaceStyle s = RoadSurfaceModel.Classify(kind, e, n, 6.0f, urb, region);

                    if (kind == StructureCell.LineKind.Primary) Assert.NotEqual(RoadSurfaceType.Dirt, s.Surface);
                    if (kind == StructureCell.LineKind.Lane) Assert.NotEqual(RoadSurfaceType.Asphalt, s.Surface);
                    if (s.Surface == RoadSurfaceType.Dirt) Assert.False(s.IsUrban);

                    double luma = Luma(s);
                    lumaSum[(int)s.Surface] += luma;
                    counts[(int)s.Surface]++;

                    if (s.Surface == RoadSurfaceType.Asphalt)
                    {
                        // Neutral-cool charcoal: no brown cast and no steel-blue tint.
                        Assert.InRange(s.B - s.R, 0.007f, 0.015f);
                        minAsphaltLuma = System.Math.Min(minAsphaltLuma, luma);
                        maxAsphaltLuma = System.Math.Max(maxAsphaltLuma, luma);
                    }
                    else if (s.Surface == RoadSurfaceType.Dirt)
                    {
                        Assert.True(s.R > s.B + 0.06f, $"Region {region} dirt should be warm earth: ({s.R},{s.G},{s.B})");
                    }
                }
            }

            // All four surface types must appear in every region.
            for (int t = 0; t < 4; t++)
            {
                Assert.True(counts[t] > 10, $"Region {region} missing surface type {(RoadSurfaceType)t}");
            }

            double avgAsphalt = lumaSum[(int)RoadSurfaceType.Asphalt] / counts[(int)RoadSurfaceType.Asphalt];
            double avgPaved = lumaSum[(int)RoadSurfaceType.Paved] / counts[(int)RoadSurfaceType.Paved];
            double avgGravel = lumaSum[(int)RoadSurfaceType.Gravel] / counts[(int)RoadSurfaceType.Gravel];
            double avgDirt = lumaSum[(int)RoadSurfaceType.Dirt] / counts[(int)RoadSurfaceType.Dirt];

            Assert.True(avgPaved > avgAsphalt + 0.08, $"Region {region}: Paved ({avgPaved:F3}) must be lighter than Asphalt ({avgAsphalt:F3})");
            Assert.True(avgPaved < 0.48, $"Region {region}: Paved ({avgPaved:F3}) should not glow chalky white");
            Assert.True(avgGravel > avgAsphalt + 0.16, $"Region {region}: Gravel ({avgGravel:F3}) must be paler than Asphalt ({avgAsphalt:F3})");
            Assert.True(avgGravel > avgDirt + 0.075, $"Region {region}: Gravel ({avgGravel:F3}) must be paler than Dirt ({avgDirt:F3})");
            Assert.True(avgGravel < 0.58, $"Region {region}: Gravel ({avgGravel:F3}) should not glow chalky white");
            Assert.True(maxAsphaltLuma - minAsphaltLuma > 0.020, $"Region {region}: expected per-road age/tone variety on Asphalt");
        }
    }

    [Fact]
    public void Spatial_coherence_keeps_highway_chunks_consistent_while_crossing_classes_vary()
    {
        int agree = 0;
        const int pairs = 500;
        for (int i = 0; i < pairs; i++)
        {
            double e = i * 2411.0 - 50000.0;
            double n = (i * 1733.0) % 70000.0;
            RoadSurfaceStyle a = RoadSurfaceModel.Classify(StructureCell.LineKind.Secondary, e, n, 7.0f, 0.10f, RoadRegionStyle.WesternAtlantic);
            RoadSurfaceStyle b = RoadSurfaceModel.Classify(StructureCell.LineKind.Secondary, e + 300.0, n, 7.0f, 0.10f, RoadRegionStyle.WesternAtlantic);
            if (a.Surface == b.Surface) agree++;
        }

        Assert.True(agree / (double)pairs >= 0.78, $"Expected >=78% 300m coherence, got {agree / (double)pairs:P1}");

        // Crossing roads of different classes at the exact same point should frequently differ.
        int differ = 0;
        for (int i = 0; i < pairs; i++)
        {
            double e = i * 1999.0;
            double n = i * 1307.0;
            RoadSurfaceStyle major = RoadSurfaceModel.Classify(StructureCell.LineKind.Primary, e, n, 9.0f, 0.65f, RoadRegionStyle.ParisUrban);
            RoadSurfaceStyle minor = RoadSurfaceModel.Classify(StructureCell.LineKind.Minor, e, n, 4.5f, 0.65f, RoadRegionStyle.ParisUrban);
            if (major.Surface != minor.Surface) differ++;
        }

        Assert.InRange(differ / (double)pairs, 0.30, 0.70);
    }

    [Fact]
    public void ComputeLineMidpoint_is_arc_length_accurate_and_invariant_to_vertex_reversal()
    {
        // L-shape: (0,0) -> (100,0) -> (100,300), total length = 400 m, midpoint at 200 m = (100, 100).
        var forward = new StructureCell.Line { Points = [0f, 0f, 100f, 0f, 100f, 300f] };
        var reversed = new StructureCell.Line { Points = [100f, 300f, 100f, 0f, 0f, 0f] };

        RoadSurfaceModel.ComputeLineMidpoint(forward, 6000.0, -4000.0, out double fe, out double fn);
        RoadSurfaceModel.ComputeLineMidpoint(reversed, 6000.0, -4000.0, out double re, out double rn);

        Assert.Equal(6100.0, fe, precision: 6);
        Assert.Equal(-3900.0, fn, precision: 6);
        Assert.Equal(fe, re);
        Assert.Equal(fn, rn);

        // Asymmetric multi-vertex polyline: bit-identical when reversed.
        float[] pts = [12.5f, 40.2f, 88.1f, 95.7f, 160.3f, 70.4f, 310.9f, 222.6f, 450.0f, 180.1f];
        float[] revPts = new float[pts.Length];
        int count = pts.Length / 2;
        for (int i = 0; i < count; i++)
        {
            revPts[i * 2] = pts[(count - 1 - i) * 2];
            revPts[i * 2 + 1] = pts[(count - 1 - i) * 2 + 1];
        }

        RoadSurfaceModel.ComputeLineMidpoint(new StructureCell.Line { Points = pts }, 12000.0, -8000.0, out double e1, out double n1);
        RoadSurfaceModel.ComputeLineMidpoint(new StructureCell.Line { Points = revPts }, 12000.0, -8000.0, out double e2, out double n2);
        Assert.Equal(BitConverter.DoubleToInt64Bits(e1), BitConverter.DoubleToInt64Bits(e2));
        Assert.Equal(BitConverter.DoubleToInt64Bits(n1), BitConverter.DoubleToInt64Bits(n2));
    }

    [Fact]
    public void RoadUrbanGrid_detects_cell_records_block_meshes_and_returns_zero_outside_bounds()
    {
        var grid = new RoadUrbanGrid();
        byte house = (byte)Array.IndexOf(StructureCell.Archetypes, "house");
        byte townhouse = (byte)Array.IndexOf(StructureCell.Archetypes, "townhouse");
        byte barn = (byte)Array.IndexOf(StructureCell.Archetypes, "barn");

        // 2 km cell: dense city core around (1000, 1000), isolated rural barn at (1800, 1800).
        var records = new StructureCell.Record[401];
        for (int i = 0; i < 400; i++)
        {
            records[i] = new StructureCell.Record
            {
                Id = (ulong)(i + 1),
                East = 750f + (i % 20) * 25f,
                North = 750f + (i / 20) * 25f,
                Length = 12f,
                Width = 8f,
                Archetype = townhouse,
            };
        }

        records[400] = new StructureCell.Record { Id = 999, East = 1800f, North = 1800f, Length = 18f, Width = 9f, Archetype = barn };
        var cityCell = new StructureCell.Data { X = 2, Y = -1, Records = records };

        grid.Populate(cityCell, 4000.0, -2000.0, 2000.0, isBlock: false);
        float coreUrb = grid.SampleUrbanity(5000.0, -1000.0);
        float barnUrb = grid.SampleUrbanity(5800.0, -200.0);
        float ruralUrb = grid.SampleUrbanity(4100.0, -1900.0);

        Assert.InRange(coreUrb, 0.70f, 1.0f);
        Assert.InRange(barnUrb, 0.0f, 0.20f);
        Assert.Equal(0.0f, ruralUrb);
        Assert.Equal(0.0f, grid.SampleUrbanity(3999.0, -1000.0));
        Assert.Equal(0.0f, grid.SampleUrbanity(6001.0, -1000.0));

        // Village cell: 14 houses in ~220 m cluster -> 0.25-0.55.
        var villageRecords = new StructureCell.Record[14];
        for (int i = 0; i < villageRecords.Length; i++)
        {
            villageRecords[i] = new StructureCell.Record
            {
                Id = (ulong)(i + 1),
                East = 900f + (i % 4) * 55f,
                North = 900f + (i / 4) * 65f,
                Length = 10f,
                Width = 8f,
                Archetype = house,
            };
        }

        grid.Populate(new StructureCell.Data { Records = villageRecords }, 0.0, 0.0, 2000.0, isBlock: false);
        Assert.InRange(grid.SampleUrbanity(1000.0, 1000.0), 0.25f, 0.55f);

        // 8 km block with merged urban prisms in data.Meshes -> detects city core vs rural corner.
        var blockMeshes = new StructureCell.Mesh[16];
        for (int iy = 0; iy < 4; iy++)
        {
            for (int ix = 0; ix < 4; ix++)
            {
                float x0 = 3400f + ix * 300f, y0 = 3400f + iy * 300f;
                blockMeshes[iy * 4 + ix] = new StructureCell.Mesh
                {
                    Id = (ulong)(iy * 4 + ix + 1),
                    RingSizes = [4],
                    Points = [x0, y0, x0 + 200f, y0, x0 + 200f, y0 + 200f, x0, y0 + 200f],
                };
            }
        }

        grid.Populate(new StructureCell.Data { Meshes = blockMeshes }, 8000.0, 16000.0, 8000.0, isBlock: true);
        Assert.InRange(grid.SampleUrbanity(12000.0, 20000.0), 0.70f, 1.0f);
        Assert.InRange(grid.SampleUrbanity(8500.0, 16500.0), 0.0f, 0.15f);

        // Repopulating with empty data clears stale state.
        grid.Populate(new StructureCell.Data(), 0.0, 0.0, 2000.0, isBlock: false);
        Assert.Equal(0.0f, grid.SampleUrbanity(1000.0, 1000.0));
    }

    [Fact]
    public void RoadUrbanGrid_and_RoadSurfaceModel_allocate_zero_bytes_in_steady_state()
    {
        var grid = new RoadUrbanGrid();
        var data = new StructureCell.Data
        {
            Records =
            [
                new StructureCell.Record { Id = 1, East = 500, North = 500, Length = 10, Width = 8, Archetype = 1 },
                new StructureCell.Record { Id = 2, East = 520, North = 505, Length = 10, Width = 8, Archetype = 1 },
            ],
            Meshes =
            [
                new StructureCell.Mesh { Id = 3, RingSizes = [4], Points = [400, 400, 450, 400, 450, 450, 400, 450] },
            ],
        };
        var line = new StructureCell.Line { Kind = StructureCell.LineKind.Secondary, Width = 7f, Points = [100, 100, 500, 300, 900, 250] };

        // Warm JIT before measuring.
        grid.Populate(data, 2000.0, -4000.0, 2000.0, isBlock: false);
        _ = grid.SampleUrbanity(2500.0, -3500.0);
        _ = RoadSurfaceModel.Classify(StructureCell.LineKind.Secondary, 2500.0, -3500.0, 7.0f, 0.5f, RoadRegionStyle.CentralEurope);
        RoadSurfaceModel.ComputeLineMidpoint(line, 2000.0, -4000.0, out _, out _);
        _ = RoadSurfaceModel.RegionFromKitId("central_europe");

        long gridAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            grid.Populate(data, 2000.0, -4000.0, 2000.0, isBlock: false);
            float u = grid.SampleUrbanity(2500.0, -3500.0);
            if (u < 0.0f) throw new InvalidOperationException();
        });
        Assert.Equal(0L, gridAlloc);

        long classifyAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            float sum = 0.0f;
            for (int i = 0; i < 64; i++)
            {
                RoadSurfaceModel.ComputeLineMidpoint(line, 2000.0 + i, -4000.0, out double me, out double mn);
                RoadSurfaceStyle s = RoadSurfaceModel.Classify(StructureCell.LineKind.Minor, me, mn, 4.5f, 0.35f, RoadRegionStyle.WesternAtlantic);
                sum += s.ShaderCode + s.R;
            }

            if (sum < 0.0f) throw new InvalidOperationException();
        });
        Assert.Equal(0L, classifyAlloc);
    }
}
