using System;
using System.Collections.Generic;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class RoadsideAvenuePlannerTests
{
    private static StructureCell.Data MakeBlock(
        StructureCell.Line[]? lines = null,
        StructureCell.Mesh[]? meshes = null,
        StructureCell.Record[]? records = null) => new()
    {
        X = 0,
        Y = 0,
        Lines = lines ?? Array.Empty<StructureCell.Line>(),
        Meshes = meshes ?? Array.Empty<StructureCell.Mesh>(),
        Records = records ?? Array.Empty<StructureCell.Record>(),
    };

    private static StructureCell.Line MakeLine(
        StructureCell.LineKind kind,
        float width,
        float[] points,
        byte flags = 0,
        StructureCell.Bridge bridge = StructureCell.Bridge.None) => new()
    {
        Kind = kind,
        Width = width,
        Points = points,
        Flags = flags,
        Bridge = bridge,
    };

    private static StructureCell.Mesh MakeBoxMesh(float cx, float cy, float halfSize) => new()
    {
        Id = 1,
        RingSizes = new[] { 4 },
        Points = new[]
        {
            cx - halfSize, cy - halfSize,
            cx + halfSize, cy - halfSize,
            cx + halfSize, cy + halfSize,
            cx - halfSize, cy + halfSize,
        },
        Triangles = new ushort[] { 0, 1, 2, 0, 2, 3 },
    };

    /// <summary>
    /// Finds a block-local coordinate where SelectAvenueMode picks an avenue for the given kind.
    /// </summary>
    private static (int BlockX, int BlockY) FindAvenueBlock(StructureCell.LineKind kind, float width)
    {
        var data = MakeBlock(lines: new[]
        {
            MakeLine(kind, width, new float[] { 1000.0f, 1000.0f, 1600.0f, 1000.0f }),
        });
        for (int bx = 0; bx < 40; bx++)
        {
            RoadsideBlockData plan = RoadsideAvenuePlanner.PlanBlock(bx, 0, 8000.0, data);
            if (plan.Candidates.Length > 0)
            {
                return (bx, 0);
            }
        }

        throw new InvalidOperationException($"No block produced an avenue for {kind}");
    }

    [Fact]
    public void PlanBlock_IsDeterministicAcrossCalls()
    {
        (int bx, int by) = FindAvenueBlock(StructureCell.LineKind.Primary, 7.5f);
        var data = MakeBlock(lines: new[]
        {
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new float[] { 1000f, 1000f, 1600f, 1000f }),
        });

        RoadsideBlockData first = RoadsideAvenuePlanner.PlanBlock(bx, by, 8000.0, data);
        RoadsideBlockData second = RoadsideAvenuePlanner.PlanBlock(bx, by, 8000.0, data);

        Assert.NotEmpty(first.Candidates);
        Assert.Equal(first.Candidates, second.Candidates);
    }

    [Fact]
    public void BuildCellExclusion_DoesNotLeakThreadStaticUrbanCountsFromPriorBlock()
    {
        var denseRecords = new StructureCell.Record[24];
        for (int i = 0; i < denseRecords.Length; i++)
        {
            denseRecords[i] = new StructureCell.Record
            {
                East = 500.0f + (i % 6) * 4.0f,
                North = 500.0f + (i / 6) * 4.0f,
                Length = 10.0f,
                Width = 8.0f,
                Eave = 6.0f,
            };
        }

        RoadsideExclusionIndex urbanBlock = RoadsideAvenuePlanner.PlanBlock(
            0, 0, 8000.0, MakeBlock(records: denseRecords)).Exclusion;
        Assert.True(urbanBlock.IsUrban(505.0, 505.0));

        // Immediately build an empty 2 km cell on the same thread; reused scratch must be cleared.
        RoadsideExclusionIndex emptyCell = RoadsideAvenuePlanner.BuildCellExclusion(
            0, 0, 2000.0, MakeBlock());
        Assert.False(emptyCell.IsUrban(505.0, 505.0));
    }

    [Fact]
    public void PlanBlock_SkipsIneligibleRoadsShortSegmentsAndBridges()
    {
        (int bx, int by) = FindAvenueBlock(StructureCell.LineKind.Primary, 7.5f);
        var data = MakeBlock(lines: new[]
        {
            MakeLine(StructureCell.LineKind.Rail, 3.8f, new float[] { 1000f, 1000f, 1600f, 1000f }),
            MakeLine(StructureCell.LineKind.Minor, 4.5f, new float[] { 1000f, 1000f, 1600f, 1000f }),
            MakeLine(StructureCell.LineKind.Lane, 3.2f, new float[] { 1000f, 1000f, 1600f, 1000f }),
            MakeLine(StructureCell.LineKind.RailService, 3.2f, new float[] { 1000f, 1000f, 1600f, 1000f }),
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new float[] { 1000f, 1000f, 1060f, 1000f }),
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new float[] { 1000f, 1000f, 1600f, 1000f },
                flags: StructureCell.LineDisused),
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new float[] { 1000f, 1000f, 1600f, 1000f },
                flags: StructureCell.LineBridge, bridge: StructureCell.Bridge.StoneArch),
        });

        RoadsideBlockData plan = RoadsideAvenuePlanner.PlanBlock(bx, by, 8000.0, data);
        Assert.Empty(plan.Candidates);
    }

    [Fact]
    public void PlanBlock_ExcludesBridgeApproaches()
    {
        (int bx, int by) = FindAvenueBlock(StructureCell.LineKind.Primary, 7.5f);
        double originE = bx * 8000.0;
        var data = MakeBlock(lines: new[]
        {
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new float[] { 1000f, 1000f, 1400f, 1000f }),
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new float[] { 1400f, 1000f, 1480f, 1000f },
                flags: StructureCell.LineBridge, bridge: StructureCell.Bridge.StoneArch),
        });

        RoadsideBlockData plan = RoadsideAvenuePlanner.PlanBlock(bx, by, 8000.0, data);
        Assert.NotEmpty(plan.Candidates);
        foreach (RoadsideTreeCandidate c in plan.Candidates)
        {
            double de = c.East - (originE + 1400.0);
            double dn = c.North - 1000.0;
            double distToBridgeStart = System.Math.Sqrt(de * de + dn * dn);
            Assert.True(distToBridgeStart > RoadsideAvenuePlanner.BridgeClearanceMeters - 0.01);
        }
    }

    [Fact]
    public void PlanBlock_ExcludesIntersectingRoadAndRailwayTracks()
    {
        (int bx, int by) = FindAvenueBlock(StructureCell.LineKind.Primary, 7.5f);
        double originE = bx * 8000.0;
        var data = MakeBlock(lines: new[]
        {
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new float[] { 1000f, 1000f, 1600f, 1000f }),
            // Crossing railway at local east = 1300 m.
            MakeLine(StructureCell.LineKind.Rail, 3.8f, new float[] { 1300f, 800f, 1300f, 1200f }),
        });

        RoadsideBlockData plan = RoadsideAvenuePlanner.PlanBlock(bx, by, 8000.0, data);
        Assert.NotEmpty(plan.Candidates);
        double minRailClearance = 3.8 * 0.5 + RoadsideAvenuePlanner.RoadEdgeClearanceMeters;
        foreach (RoadsideTreeCandidate c in plan.Candidates)
        {
            Assert.True(System.Math.Abs(c.East - (originE + 1300.0)) > minRailClearance - 0.01);
        }
    }

    [Fact]
    public void PlanBlock_ExcludesUrbanDistrictsAndBuildingFootprints()
    {
        (int bx, int by) = FindAvenueBlock(StructureCell.LineKind.Primary, 7.5f);
        double originE = bx * 8000.0;
        var meshes = new List<StructureCell.Mesh>
        {
            // Isolated rural farmhouse right on the north verge at east = 1120 m, north = 1008 m.
            MakeBoxMesh(1120f, 1008f, 6f),
        };
        // Dense urban cluster (>= 6 meshes) in the 200 m cell [1400..1600, 800..1000/1000..1200].
        for (int i = 0; i < 7; i++)
        {
            meshes.Add(MakeBoxMesh(1430f + i * 20f, 1040f, 5f));
        }

        var data = MakeBlock(
            lines: new[]
            {
                MakeLine(StructureCell.LineKind.Primary, 7.5f, new float[] { 1000f, 1000f, 1600f, 1000f }),
            },
            meshes: meshes.ToArray());

        RoadsideBlockData plan = RoadsideAvenuePlanner.PlanBlock(bx, by, 8000.0, data);
        Assert.NotEmpty(plan.Candidates);
        foreach (RoadsideTreeCandidate c in plan.Candidates)
        {
            double localE = c.East - originE;
            // Inside urban 200 m cell [1400..1600, 1000..1200]: excluded on north side.
            if (localE >= 1400.0 && localE <= 1600.0 && c.North >= 1000.0)
            {
                Assert.Fail($"Expected urban exclusion at ({localE:F1}, {c.North:F1})");
            }

            // Inside farmhouse clearance box [1104..1136, 992..1024]: excluded.
            Assert.False(localE >= 1104.0 && localE <= 1136.0 && c.North >= 992.0 && c.North <= 1024.0);
        }
    }

    [Fact]
    public void PlanBlock_RespectsPrecinctFilterAndExtraExclusions()
    {
        (int bx, int by) = FindAvenueBlock(StructureCell.LineKind.Primary, 7.5f);
        double originE = bx * 8000.0;
        var data = MakeBlock(lines: new[]
        {
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new float[] { 1000f, 1000f, 1600f, 1000f }),
        });

        var precincts = new LandmarkPrecinctIndex();
        precincts.Add(new (double E, double N)[]
        {
            (originE + 1100.0, 950.0),
            (originE + 1250.0, 950.0),
            (originE + 1250.0, 1050.0),
            (originE + 1100.0, 1050.0),
        });

        RoadsideBlockData plan = RoadsideAvenuePlanner.PlanBlock(
            bx, by, 8000.0, data,
            precinctFilter: precincts,
            extraExcluded: (e, _) => e >= originE + 1400.0);

        Assert.NotEmpty(plan.Candidates);
        foreach (RoadsideTreeCandidate c in plan.Candidates)
        {
            Assert.False(precincts.Contains(c.East, c.North));
            Assert.True(c.East < originE + 1400.0);
        }
    }

    [Fact]
    public void BuildCellExclusion_BlocksNearRecordsAndMinorRoads()
    {
        var cellData = MakeBlock(
            lines: new[]
            {
                MakeLine(StructureCell.LineKind.Lane, 3.2f, new float[] { 400f, 200f, 400f, 600f }),
            },
            records: new[]
            {
                new StructureCell.Record
                {
                    Id = 42,
                    East = 900f,
                    North = 500f,
                    Length = 14f,
                    Width = 8f,
                },
            });

        RoadsideExclusionIndex index = RoadsideAvenuePlanner.BuildCellExclusion(0, 0, 2000.0, cellData);
        Assert.True(index.IsBlocked(400.5, 350.0));   // on Lane
        Assert.True(index.IsBlocked(905.0, 504.0));   // inside farmhouse + 10 m clearance
        Assert.False(index.IsBlocked(700.0, 700.0));  // open farmland
    }

    [Fact]
    public void PlanBlock_ReversedPolylineDigitizationPreservesSide()
    {
        var forwardData = MakeBlock(lines: new[]
        {
            MakeLine(StructureCell.LineKind.Tertiary, 5.5f, new float[] { 1000f, 1000f, 1600f, 1000f }),
        });
        var reversedData = MakeBlock(lines: new[]
        {
            MakeLine(StructureCell.LineKind.Tertiary, 5.5f, new float[] { 1600f, 1000f, 1000f, 1000f }),
        });

        for (int bx = 0; bx < 40; bx++)
        {
            RoadsideBlockData fwd = RoadsideAvenuePlanner.PlanBlock(bx, 0, 8000.0, forwardData);
            if (fwd.Candidates.Length == 0) continue;
            RoadsideBlockData rev = RoadsideAvenuePlanner.PlanBlock(bx, 0, 8000.0, reversedData);
            Assert.Equal(fwd.Candidates.Length, rev.Candidates.Length);
            bool fwdHasNorth = Array.Exists(fwd.Candidates, c => c.North > 1000.0);
            bool fwdHasSouth = Array.Exists(fwd.Candidates, c => c.North < 1000.0);
            bool revHasNorth = Array.Exists(rev.Candidates, c => c.North > 1000.0);
            bool revHasSouth = Array.Exists(rev.Candidates, c => c.North < 1000.0);
            Assert.Equal(fwdHasNorth, revHasNorth);
            Assert.Equal(fwdHasSouth, revHasSouth);
            return;
        }

        Assert.Fail("Expected at least one Tertiary block to produce an avenue");
    }

    [Fact]
    public void PlanBlock_EmitsBocageHedgerowsAndBroadleafAlongTertiaryRoads()
    {
        bool sawHedgerow = false;
        bool sawBroadleafOrPoplar = false;
        var data = MakeBlock(lines: new[]
        {
            MakeLine(StructureCell.LineKind.Tertiary, 5.5f, new float[] { 800f, 1000f, 2200f, 1000f }),
        });

        for (int bx = 0; bx < 40; bx++)
        {
            RoadsideBlockData plan = RoadsideAvenuePlanner.PlanBlock(bx, 2, 8000.0, data);
            foreach (RoadsideTreeCandidate c in plan.Candidates)
            {
                if (c.Kind == RoadsideAvenuePlanner.KindHedgerow) sawHedgerow = true;
                if (c.Kind is RoadsideAvenuePlanner.KindBroadleaf or RoadsideAvenuePlanner.KindPoplar) sawBroadleafOrPoplar = true;
                Assert.True(System.Math.Abs(c.North - 1000.0) >= 2.75 + RoadsideAvenuePlanner.RoadEdgeClearanceMeters - 0.05);
            }
            if (sawHedgerow && sawBroadleafOrPoplar)
            {
                return;
            }
        }

        Assert.True(sawHedgerow, "Expected bocage hedgerow segments across Tertiary road sample blocks");
    }
}
