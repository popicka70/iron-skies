using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Engine-free obstacle query and structure crash check (spec 0009 step 15):
/// oriented-box geometry, swept tests (no tunnelling), cell/landmark decoding,
/// deterministic bits and the simulator's terminal crash state.
/// </summary>
public class StructureObstacleTests
{
    private const double Dt = 1.0 / 240.0;

    private sealed class TestGround : IGroundSurface
    {
        private readonly Func<double, double, double> _height;

        public TestGround(Func<double, double, double> height)
        {
            _height = height;
        }

        public double HeightAt(double eastMeters, double northMeters) =>
            _height(eastMeters, northMeters);
    }

    private static ObstacleIndex Index(params ObstacleBox[] boxes) =>
        new(boxes, 32.0);

    private static StructureCell.Data Cell(StructureCell.Record[]? records = null,
        StructureCell.Mesh[]? meshes = null, StructureCell.Line[]? lines = null) => new()
    {
        X = 0,
        Y = 0,
        Records = records ?? Array.Empty<StructureCell.Record>(),
        Meshes = meshes ?? Array.Empty<StructureCell.Mesh>(),
        Lines = lines ?? Array.Empty<StructureCell.Line>(),
    };

    // ----------------------------------------------------------------- geometry

    [Fact]
    public void Point_InsideAndOutsideRotatedBox()
    {
        var index = Index(new ObstacleBox(0.0, 0.0, DeterministicMath.Pi * 0.25,
            10.0, 5.0, 0.0, 20.0));

        // Local (5, 2) rotated 45°.
        double c = DeterministicMath.Cos(DeterministicMath.Pi * 0.25);
        double s = DeterministicMath.Sin(DeterministicMath.Pi * 0.25);
        var inside = new Vec3(5.0 * c - 2.0 * s, 5.0 * s + 2.0 * c, 10.0);
        var outsideSide = new Vec3(11.0 * c - 2.0 * s, 11.0 * s + 2.0 * c, 10.0);
        var outsideHeight = new Vec3(inside.X, inside.Y, 25.0);

        Assert.True(index.Intersects(inside));
        Assert.False(index.Intersects(outsideSide));
        Assert.False(index.Intersects(outsideHeight));
    }

    [Fact]
    public void SweptSegment_ThroughOneMetreSpire_At150Ms_DoesNotTunnel()
    {
        // A 1 m square spire at east 100. One 1/60 s tick at 150 m/s covers 2.5 m,
        // far more than the spire's width; only a swept test can hit it.
        var index = Index(new ObstacleBox(100.0, 0.0, 0.0, 0.5, 0.5, 0.0, 60.0));
        double tickDistance = 150.0 / 60.0;
        bool hit = false;
        double firstT = 0.0;
        for (int tick = 0; tick < 4; tick++)
        {
            var from = new Vec3(98.0 + tick * tickDistance, 0.0, 30.0);
            var to = new Vec3(98.0 + (tick + 1) * tickDistance, 0.0, 30.0);
            if (index.SegmentHits(from, to, out double t))
            {
                hit = true;
                firstT = t;
                break;
            }
        }

        Assert.True(hit);
        Assert.InRange(firstT, 0.0, 1.0);
    }

    [Fact]
    public void SegmentThreeMetersOverChurchRoof_Misses()
    {
        var record = new StructureCell.Record
        {
            Id = 1,
            East = 0.0f,
            North = 0.0f,
            Elevation = 0.0f,
            Yaw = 0.0f,
            Length = 30.0f,
            Width = 10.0f,
            Eave = 9.0f,
            Roof = StructureCell.Roof.Gable,
            Pitch = 45,
            Archetype = 6,   // church
            Variant = 0,
            Flags = StructureCell.FlagLandmark,
        };
        ObstacleBox[] boxes = StructureObstacles.FromCell(
            Cell(new[] { record }), 0.0, 0.0, FlatGround.Instance);
        var index = Index(boxes);

        // Gable ridge = eave + min(width/2·tan45, width·0.9, 14) = 9 + 5 = 14 m.
        var over = new Vec3(-20.0, 0.0, 17.0);
        var overTo = new Vec3(20.0, 0.0, 17.0);
        var through = new Vec3(-20.0, 0.0, 10.0);
        var throughTo = new Vec3(20.0, 0.0, 10.0);

        Assert.False(index.SegmentHits(over, overTo, out _));
        Assert.True(index.SegmentHits(through, throughTo, out _));
    }

    [Fact]
    public void BridgeDeck_HitFromSide_MissAboveAndBelow()
    {
        var line = new StructureCell.Line
        {
            Kind = StructureCell.LineKind.Secondary,
            Flags = StructureCell.LineBridge,
            Bridge = StructureCell.Bridge.StoneArch,
            Width = 8.0f,
            Points = new[] { 0.0f, 0.0f, 100.0f, 0.0f },
        };
        var ground = new TestGround((east, north) => east > 20.0 && east < 80.0 ? -5.0 : 0.0);
        ObstacleBox[] boxes = StructureObstacles.FromCell(
            Cell(lines: new[] { line }), 0.0, 0.0, ground);
        var index = Index(boxes);

        // Deck top ≈ 0.52 m on this flat span (the river does not hump it).
        var side = new Vec3(50.0, -10.0, 0.0);
        var sideTo = new Vec3(50.0, 10.0, 0.0);
        var above = new Vec3(50.0, -10.0, 3.0);
        var aboveTo = new Vec3(50.0, 10.0, 3.0);
        var below = new Vec3(50.0, -10.0, -4.0);
        var belowTo = new Vec3(50.0, 10.0, -4.0);

        Assert.True(index.SegmentHits(side, sideTo, out _));
        Assert.False(index.SegmentHits(above, aboveTo, out _));
        Assert.False(index.SegmentHits(below, belowTo, out _));
    }

    [Fact]
    public void LandmarkCrossingSpire_RouenLike151m_HitsAt148_MissesAt155()
    {
        // A Rouen-like cathedral footprint: 120 × 40 m, crossing apex 151 m.
        var landmark = new LandmarkDefinition
        {
            Key = 0xF000000000000001UL,
            Id = "test-cathedral",
            Kind = "cathedral",
            Style = "gothic",
            HeightMeters = 30.0,
            WestTowersMeters = 0.0,
            CrossingMeters = 151.0,
            CrossingSpire = true,
            CentreEast = 0.0,
            CentreNorth = 0.0,
            Ring = new[]
            {
                -60.0, -20.0,
                60.0, -20.0,
                60.0, 20.0,
                -60.0, 20.0,
            },
        };

        ObstacleBox[] boxes = LandmarkObstacles.Build(landmark, FlatGround.Instance);
        var index = new ObstacleIndex(boxes, 64.0);

        // Crossing tower centre: East(0.6·length) with westEnd at −60 and
        // length = 0.94·120, i.e. −60 + 0.6·112.8 = 7.68.
        var hit = new Vec3(7.68, 0.0, 148.0);
        var miss = new Vec3(7.68, 0.0, 155.0);

        Assert.True(index.Intersects(hit));
        Assert.False(index.Intersects(miss));
    }

    [Fact]
    public void LandmarkTower_EiffelLike330m_CoversLegsAndApex_LeavesTheArchOpen()
    {
        var landmark = new LandmarkDefinition
        {
            Key = 0xF000000000000002UL,
            Id = "test-tower",
            Kind = "tower",
            Style = "",
            HeightMeters = 330.0,
            CentreEast = 0.0,
            CentreNorth = 0.0,
            Ring = new[]
            {
                -62.5, -62.5,
                62.5, -62.5,
                62.5, 62.5,
                -62.5, 62.5,
            },
        };

        ObstacleBox[] boxes = LandmarkObstacles.Build(landmark, FlatGround.Instance);
        var index = new ObstacleIndex(boxes, 64.0);

        // A leg at a footprint corner is solid; the apex is solid; the open
        // arch between the legs at ground level is not.
        Assert.True(index.Intersects(new Vec3(56.0, 56.0, 10.0)));
        Assert.True(index.Intersects(new Vec3(0.0, 0.0, 329.0)));
        // The hull over-covers by 1.5 m so the visible spire is never exposed.
        Assert.False(index.Intersects(new Vec3(0.0, 0.0, 333.0)));
        Assert.False(index.Intersects(new Vec3(0.0, 0.0, 20.0)));
        // The legs follow the real taper: by the first platform (57 m) their
        // outer corner has moved in to ~35 m, so the base corner is empty there.
        Assert.False(index.Intersects(new Vec3(60.0, 60.0, 57.0)));
        Assert.True(index.Intersects(new Vec3(32.0, 32.0, 57.0)));
    }

    [Fact]
    public void LandmarkCathedral_FlatWestTowerAndSouthOnly_HonoursBothKeys()
    {
        // A Rouen-like twin front: flat-topped 69 m towers, only the south one
        // (spec 0010 R03, the 1944 Saint-Denis façade).
        var landmark = new LandmarkDefinition
        {
            Key = 0xF000000000000003UL,
            Id = "test-flat-front",
            Kind = "cathedral",
            Style = "gothic",
            HeightMeters = 30.0,
            WestTowersMeters = 69.0,
            WestSpire = false,
            WestTowerSide = "south",
            CentreEast = 0.0,
            CentreNorth = 0.0,
            Ring = new[]
            {
                -60.0, -20.0,
                60.0, -20.0,
                60.0, 20.0,
                -60.0, 20.0,
            },
        };

        ObstacleBox[] boxes = LandmarkObstacles.Build(landmark, FlatGround.Instance);
        var index = new ObstacleIndex(boxes, 64.0);

        // West front at east −60, towers at north ±6.96 m; the south corner is
        // the lower-north one.
        Assert.True(index.Intersects(new Vec3(-60.0, -6.96, 67.0)));
        Assert.False(index.Intersects(new Vec3(-60.0, 6.96, 67.0)));
        // Flat: nothing above the 69 m apex (the spired hull's box also stops at
        // the apex, so check the north corner is gone rather than a spire).
        Assert.False(index.Intersects(new Vec3(-60.0, -6.96, 72.0)));
    }

    [Fact]
    public void LandmarkCathedral_CrossingDome_CoversTheDrumRadiusAndStopsAtLantern()
    {
        // Sacré-Cœur-like: 83 m dome over the crossing, drum diameter from the
        // 30 m nave width → 15 m radius (spec 0010 R03).
        var landmark = new LandmarkDefinition
        {
            Key = 0xF000000000000004UL,
            Id = "test-dome",
            Kind = "cathedral",
            Style = "romanesque",
            HeightMeters = 30.0,
            WestTowersMeters = 0.0,
            CrossingMeters = 83.0,
            CrossingDome = true,
            CentreEast = 0.0,
            CentreNorth = 0.0,
            Ring = new[]
            {
                -50.0, -25.0,
                50.0, -25.0,
                50.0, 25.0,
                -50.0, 25.0,
            },
        };

        ObstacleBox[] boxes = LandmarkObstacles.Build(landmark, FlatGround.Instance);
        var index = new ObstacleIndex(boxes, 64.0);

        // Crossing centre is at east 6.4 m (0.6 × 0.94 × 100 from the west end).
        Assert.True(index.Intersects(new Vec3(6.4, 0.0, 80.0)));
        Assert.True(index.Intersects(new Vec3(6.4, 14.0, 70.0)));
        Assert.False(index.Intersects(new Vec3(6.4, 16.0, 70.0)));
        Assert.False(index.Intersects(new Vec3(6.4, 0.0, 90.0)));
    }

    [Fact]
    public void LandmarkBelfry_SquareShaftToApexAndWidth()
    {
        // Arras-like 75 m belfry on an 8 m square; `shaft_m` is the eave, so the
        // obstacle must still reach height_m at the spire.
        var landmark = new LandmarkDefinition
        {
            Key = 0xF000000000000005UL,
            Id = "test-belfry",
            Kind = "belfry",
            Style = "",
            HeightMeters = 75.0,
            WidthMeters = 8.0,
            ShaftMeters = 61.0,
            Top = "spire",
            CentreEast = 0.0,
            CentreNorth = 0.0,
            Ring = new[]
            {
                -4.0, -4.0,
                4.0, -4.0,
                4.0, 4.0,
                -4.0, 4.0,
            },
        };

        ObstacleBox[] boxes = LandmarkObstacles.Build(landmark, FlatGround.Instance);
        var index = new ObstacleIndex(boxes, 32.0);

        Assert.True(index.Intersects(new Vec3(0.0, 0.0, 73.0)));
        Assert.False(index.Intersects(new Vec3(0.0, 0.0, 77.0)));
        Assert.True(index.Intersects(new Vec3(3.9, 0.0, 40.0)));
        Assert.False(index.Intersects(new Vec3(4.2, 0.0, 40.0)));
    }

    [Fact]
    public void LandmarkBelfry_DefaultWidthFromObb_ClampedToSixMetres()
    {
        // A narrow town-hall belfry footprint (4 m OBB short side) must still
        // get the 6 m minimum shaft the kit builds.
        var landmark = new LandmarkDefinition
        {
            Key = 0xF000000000000006UL,
            Id = "test-slim-belfry",
            Kind = "belfry",
            Style = "",
            HeightMeters = 47.0,
            CentreEast = 0.0,
            CentreNorth = 0.0,
            Ring = new[]
            {
                -20.0, -2.0,
                20.0, -2.0,
                20.0, 2.0,
                -20.0, 2.0,
            },
        };

        ObstacleBox[] boxes = LandmarkObstacles.Build(landmark, FlatGround.Instance);
        var index = new ObstacleIndex(boxes, 32.0);

        Assert.True(index.Intersects(new Vec3(0.0, 2.9, 45.0)));
        Assert.False(index.Intersects(new Vec3(0.0, 3.2, 45.0)));
        Assert.False(index.Intersects(new Vec3(0.0, 0.0, 49.0)));
    }

    [Fact]
    public void LandmarkPen_OneConcreteBoxToHeight()
    {
        // Keroman-like 80 x 40 m pen at 20 m. Modern OSM carries no height, so
        // the box is what stops an aircraft from flying through the shelter.
        var landmark = new LandmarkDefinition
        {
            Key = 0xF000000000000006UL,
            Id = "test-pen",
            Kind = "pen",
            Style = "",
            HeightMeters = 20.0,
            RoofMeters = 4.0,
            Bays = 8,
            WaterDegrees = 205.0,
            CentreEast = 0.0,
            CentreNorth = 0.0,
            Ring = new[]
            {
                -40.0, -20.0,
                40.0, -20.0,
                40.0, 20.0,
                -40.0, 20.0,
            },
        };

        ObstacleBox[] boxes = LandmarkObstacles.Build(landmark, FlatGround.Instance);
        Assert.Single(boxes);
        var index = new ObstacleIndex(boxes, 32.0);

        Assert.True(index.Intersects(new Vec3(0.0, 0.0, 18.0)));
        Assert.False(index.Intersects(new Vec3(0.0, 0.0, 21.0)));
        Assert.True(index.Intersects(new Vec3(39.0, 19.0, 5.0)));
        Assert.False(index.Intersects(new Vec3(41.0, 0.0, 5.0)));
    }

    [Fact]
    public void LandmarkArchBridge_Through_CoversRibsAndTowers_LeavesTheArchOpen()
    {
        // Remagen-like: three 100 m through-arch spans, 12 m deck, apex 30 m
        // above the deck, and a pair of 18 m masonry towers at each end.
        var landmark = new LandmarkDefinition
        {
            Key = 0xF000000000000007UL,
            Id = "test-arch",
            Kind = "bridge_arch",
            Style = "through",
            HeightMeters = 30.0,
            Spans = 3,
            TowerMeters = 18.0,
            CentreEast = 0.0,
            CentreNorth = 0.0,
            Ring = new[]
            {
                -150.0, -6.0,
                150.0, -6.0,
                150.0, 6.0,
                -150.0, 6.0,
            },
        };

        ObstacleBox[] boxes = LandmarkObstacles.Build(landmark, FlatGround.Instance);
        var index = new ObstacleIndex(boxes, 32.0);

        // Deck at 0.55 m; the rib at ±5.45 m reaches 30.55 m at the crown.
        Assert.True(index.Intersects(new Vec3(-12.0, 5.45, 29.0)));
        Assert.False(index.Intersects(new Vec3(-12.0, 5.45, 33.0)));
        // Between the ribs the arch is open above the deck.
        Assert.False(index.Intersects(new Vec3(-12.0, 0.0, 29.0)));
        Assert.True(index.Intersects(new Vec3(-120.0, 3.0, 0.2)));
        // Bridgehead towers: 10.4 m square, 18 m above the deck.
        Assert.True(index.Intersects(new Vec3(-144.8, 11.2, 10.0)));
        Assert.False(index.Intersects(new Vec3(-144.8, 11.2, 25.0)));
    }

    [Fact]
    public void LandmarkArchBridge_DeckStyle_PutsTheArchBelowTheDeck()
    {
        // Müngsten-like: the deck crosses an 80 m gorge and the arch hangs below.
        var landmark = new LandmarkDefinition
        {
            Key = 0xF000000000000008UL,
            Id = "test-deck-arch",
            Kind = "bridge_arch",
            Style = "deck",
            HeightMeters = 100.0,
            Spans = 1,
            CentreEast = 0.0,
            CentreNorth = 0.0,
            Ring = new[]
            {
                -200.0, -6.0,
                200.0, -6.0,
                200.0, 6.0,
                -200.0, 6.0,
            },
        };

        var ground = new TestGround((east, _) => east > -100.0 && east < 100.0 ? -80.0 : 0.0);
        ObstacleBox[] boxes = LandmarkObstacles.Build(landmark, ground);
        var index = new ObstacleIndex(boxes, 32.0);

        // Deck at 0.55 m. The ribs spring at ±72 m (the middle 36 %) from -82 m
        // and reach the deck underside at the crown; at x = -60 the rib is ≈ -61 m.
        Assert.True(index.Intersects(new Vec3(0.0, 5.45, -1.0)));
        Assert.False(index.Intersects(new Vec3(0.0, 0.0, -1.0)));
        Assert.True(index.Intersects(new Vec3(-60.0, 5.45, -61.0)));
        Assert.False(index.Intersects(new Vec3(-60.0, 5.45, -30.0)));
        // The space under the arch stays open.
        Assert.False(index.Intersects(new Vec3(0.0, 0.0, -40.0)));
    }

    [Fact]
    public void LandmarkDamCrestTowers_SitAtTwoThirdsAndAreOptional()
    {
        var withTowers = new LandmarkDefinition
        {
            Key = 0xF000000000000009UL,
            Id = "test-dam-towers",
            Kind = "dam",
            Style = "gravity",
            HeightMeters = 40.0,
            Towers = 2,
            TowerMeters = 10.0,
            CentreEast = 0.0,
            CentreNorth = 0.0,
            Ring = new[]
            {
                -100.0, -4.0,
                100.0, -4.0,
                100.0, 4.0,
                -100.0, 4.0,
            },
        };

        ObstacleBox[] boxes = LandmarkObstacles.Build(withTowers, FlatGround.Instance);
        var index = new ObstacleIndex(boxes, 32.0);
        Assert.True(index.Intersects(new Vec3(-33.33, 0.0, 45.0)));
        Assert.True(index.Intersects(new Vec3(33.33, 0.0, 45.0)));
        Assert.False(index.Intersects(new Vec3(0.0, 0.0, 45.0)));

        // Absent `towers` = off: the crest ends at 40 m (plus the valve house).
        var plain = new LandmarkDefinition
        {
            Key = 0xF00000000000000AUL,
            Id = "test-dam-plain",
            Kind = "dam",
            Style = "gravity",
            HeightMeters = 40.0,
            CentreEast = 0.0,
            CentreNorth = 0.0,
            Ring = withTowers.Ring,
        };
        ObstacleBox[] plainBoxes = LandmarkObstacles.Build(plain, FlatGround.Instance);
        var plainIndex = new ObstacleIndex(plainBoxes, 32.0);
        Assert.False(plainIndex.Intersects(new Vec3(-33.33, 0.0, 45.0)));

        // `towers` without `towers_m` uses the 8 m default above the crest.
        var defaultHeight = new LandmarkDefinition
        {
            Key = 0xF00000000000000BUL,
            Id = "test-dam-default-towers",
            Kind = "dam",
            Style = "gravity",
            HeightMeters = 40.0,
            Towers = 2,
            CentreEast = 0.0,
            CentreNorth = 0.0,
            Ring = withTowers.Ring,
        };
        ObstacleBox[] defaultBoxes = LandmarkObstacles.Build(defaultHeight,
            FlatGround.Instance);
        var defaultIndex = new ObstacleIndex(defaultBoxes, 32.0);
        Assert.True(defaultIndex.Intersects(new Vec3(-33.33, 0.0, 45.0)));
        Assert.False(defaultIndex.Intersects(new Vec3(-33.33, 0.0, 49.0)));
    }

    [Fact]
    public void LandmarkChurch_CrossingTower_IsBuiltAndLeavesTheWestEndOpen()
    {
        // Bonn Minster-like: 78 × 35 m, nave ridge 28 m, no west tower, an 81 m
        // crossing tower at 62 % of the length.
        var landmark = new LandmarkDefinition
        {
            Key = 0xF00000000000000CUL,
            Id = "test-church-crossing",
            Kind = "church",
            Style = "romanesque",
            HeightMeters = 28.0,
            WestTowersMeters = 0.0,
            CrossingMeters = 81.0,
            CentreEast = 0.0,
            CentreNorth = 0.0,
            Ring = new[]
            {
                -39.0, -17.5,
                39.0, -17.5,
                39.0, 17.5,
                -39.0, 17.5,
            },
        };

        ObstacleBox[] boxes = LandmarkObstacles.Build(landmark, FlatGround.Instance);
        var index = new ObstacleIndex(boxes, 32.0);

        // Crossing centre at -39 + 0.62 × 78 = 9.36; the square tower is 16 m wide.
        Assert.True(index.Intersects(new Vec3(9.36, 0.0, 78.0)));
        Assert.False(index.Intersects(new Vec3(9.36, 0.0, 85.0)));
        // No west tower: the façade end is only the 28 m nave.
        Assert.False(index.Intersects(new Vec3(-38.0, 0.0, 60.0)));
    }

    [Fact]
    public void SameInputs_ProduceIdenticalObstacleBits()
    {
        var record = new StructureCell.Record
        {
            Id = 7,
            East = 120.0f,
            North = -30.0f,
            Elevation = 0.0f,
            Yaw = 0.7f,
            Length = 18.0f,
            Width = 9.0f,
            Eave = 7.0f,
            Roof = StructureCell.Roof.Hip,
            Pitch = 35,
            Archetype = 0,
            Variant = 1,
            Flags = 0,
        };
        ObstacleBox[] first = StructureObstacles.FromCell(
            Cell(new[] { record }), 0.0, 0.0, FlatGround.Instance);
        ObstacleBox[] second = StructureObstacles.FromCell(
            Cell(new[] { record }), 0.0, 0.0, FlatGround.Instance);

        Assert.Equal(first.Length, second.Length);
        for (int i = 0; i < first.Length; i++)
        {
            Assert.Equal(BitConverter.DoubleToInt64Bits(first[i].CentreEast),
                BitConverter.DoubleToInt64Bits(second[i].CentreEast));
            Assert.Equal(BitConverter.DoubleToInt64Bits(first[i].CentreNorth),
                BitConverter.DoubleToInt64Bits(second[i].CentreNorth));
            Assert.Equal(BitConverter.DoubleToInt64Bits(first[i].TopZ),
                BitConverter.DoubleToInt64Bits(second[i].TopZ));
        }

        var indexA = Index(first);
        var indexB = Index(second);
        var from = new Vec3(-40.0, -40.0, 30.0);
        var to = new Vec3(40.0, 40.0, 2.0);
        Assert.Equal(indexA.SegmentHits(from, to, out double tA), 
            indexB.SegmentHits(from, to, out double tB));
        Assert.Equal(BitConverter.DoubleToInt64Bits(tA), BitConverter.DoubleToInt64Bits(tB));
    }

    // ------------------------------------------------------------------ decoder

    [Fact]
    public void Decoder_MatchesPythonCodec()
    {
        string path = Path.Combine(AppContext.BaseDirectory, "structures",
            "obstacle-fixture.bin");
        StructureCell.Data data = StructureCell.Decode(File.ReadAllBytes(path));

        Assert.Equal(3, data.X);
        Assert.Equal(-4, data.Y);
        Assert.Single(data.Records);
        StructureCell.Record record = data.Records[0];
        Assert.Equal(42UL, record.Id);
        Assert.Equal(100.0f, record.East);
        Assert.Equal(200.0f, record.North);
        Assert.Equal(30.0f, record.Elevation);
        Assert.Equal(0.5, record.Yaw, 4);
        Assert.Equal(20.0f, record.Length);
        Assert.Equal(10.0f, record.Width);
        Assert.Equal(8.0f, record.Eave);
        Assert.Equal(StructureCell.Roof.Gable, record.Roof);
        Assert.Equal(40, record.Pitch);
        Assert.Equal(6, record.Archetype);
        Assert.Equal(3, record.Variant);
        Assert.Equal(StructureCell.FlagLandmark, record.Flags);

        Assert.Single(data.Meshes);
        StructureCell.Mesh mesh = data.Meshes[0];
        Assert.Equal(43UL, mesh.Id);
        Assert.Equal(StructureCell.FlagExtruded, mesh.Flags);
        Assert.Equal(6.0f, mesh.Eave);
        Assert.Equal(30.0, (double)mesh.Points[4], 4);   // third point east
        Assert.Equal(10.0, (double)mesh.Points[5], 4);   // third point north

        Assert.Single(data.Lines);
        StructureCell.Line line = data.Lines[0];
        Assert.Equal(StructureCell.LineKind.Tertiary, line.Kind);
        Assert.Equal(StructureCell.LineBridge, line.Flags & StructureCell.LineBridge);
        Assert.Equal(StructureCell.Bridge.StoneArch, line.Bridge);
        Assert.Equal(6.0f, line.Width);
        Assert.Equal(3, line.Points.Length / 2);
    }

    // ---------------------------------------------------------------- simulator

    [Fact]
    public void Aircraft_FlownIntoBox_Crashes()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var field = Index(new ObstacleBox(0.0, 100.0, 0.0, 30.0, 10.0, 0.0, 200.0));
        var sim = new AircraftSimulator(d,
            AircraftState.CreateAirborne(d, 60.0, 120.0, 0.0, 0.0, -250.0),
            FlatGround.Instance, obstacles: field);

        bool crashed = false;
        for (int i = 0; i < 6 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 0.8, GearDown: 0.0), Dt);
            if (sim.Crashed)
            {
                crashed = true;
                break;
            }
        }

        Assert.True(crashed);
        Assert.True(sim.Destroyed);
        Assert.Equal(0.0, sim.State.VelocityEnu.Length);
    }

    [Fact]
    public void Aircraft_FlownFiveMetersOverBox_DoesNotCrash()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var field = Index(new ObstacleBox(0.0, 100.0, 0.0, 30.0, 10.0, 0.0, 55.0));
        var sim = new AircraftSimulator(d,
            AircraftState.CreateAirborne(d, 60.0, 120.0, 0.0, 0.0, -250.0),
            FlatGround.Instance, obstacles: field);

        for (int i = 0; i < 4 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 0.8, GearDown: 0.0), Dt);
        }

        Assert.False(sim.Crashed);
        Assert.False(sim.Destroyed);
        Assert.True(sim.State.Position.Y > 110.0);
    }

    [Fact]
    public void LandingRoll_WithNoStructures_IsUnchanged()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var sim = new AircraftSimulator(d, AircraftState.CreateOnGround(d, 0.0),
            FlatGround.Instance, obstacles: NoObstacles.Instance);

        for (int i = 0; i < 8 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 1.0), Dt);
        }

        Assert.False(sim.Crashed);
        Assert.False(sim.Destroyed);
        Assert.True(sim.Telemetry.OnGround);
        Assert.True(sim.State.VelocityEnu.Length > 15.0);
    }
}
