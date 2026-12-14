using IronSkies.FlightModel.Control;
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

    // --------------------------------------------------- spec 0022 D2.1 metadata, queries & ruin collision

    [Fact]
    public void FromCell_PopulatesCanonicalBuildingIdEaveArchetypeAndBridgeFlags()
    {
        const ulong fpId = 5000UL;
        var part0 = new StructureCell.Record
        {
            Id = (fpId << 3) | 0UL,
            East = 100.0f,
            North = 100.0f,
            Length = 20.0f,
            Width = 10.0f,
            Eave = 8.0f,
            Roof = StructureCell.Roof.Gable,
            Pitch = 45,
            Archetype = 1, // townhouse
            Flags = StructureCell.FlagDestructible | StructureCell.FlagMultipart,
        };
        var part1 = new StructureCell.Record
        {
            Id = (fpId << 3) | 2UL,
            East = 115.0f,
            North = 100.0f,
            Length = 10.0f,
            Width = 10.0f,
            Eave = 8.0f,
            Roof = StructureCell.Roof.Flat,
            Pitch = 0,
            Archetype = 1,
            Flags = StructureCell.FlagDestructible | StructureCell.FlagMultipart,
        };
        var tower = new StructureCell.Record
        {
            Id = (fpId << 3) | 7UL,
            East = 90.0f,
            North = 100.0f,
            Length = 8.0f,
            Width = 8.0f,
            Eave = 20.0f,
            Roof = StructureCell.Roof.Spire,
            Pitch = 60,
            Archetype = 8, // church_tower
            Flags = StructureCell.FlagDestructible | StructureCell.FlagLandmark,
        };
        ulong procId = StructureIdentity.ProceduralBit | 0x0ABC_DEF0_1234_5677UL;
        var procedural = new StructureCell.Record
        {
            Id = procId,
            East = 200.0f,
            North = 200.0f,
            Length = 12.0f,
            Width = 8.0f,
            Eave = 6.0f,
            Roof = StructureCell.Roof.Hip,
            Pitch = 30,
            Archetype = 0, // house
            Flags = StructureCell.FlagProcedural | StructureCell.FlagDestructible,
        };
        var mesh = new StructureCell.Mesh
        {
            Id = (9000UL << 3) | 1UL,
            Archetype = 15, // industrial
            Flags = StructureCell.FlagExtruded,
            Eave = 14.0f,
            RingSizes = new[] { 4 },
            Points = new[] { 300.0f, 300.0f, 340.0f, 300.0f, 340.0f, 320.0f, 300.0f, 320.0f },
        };
        var bridge = new StructureCell.Line
        {
            Kind = StructureCell.LineKind.Primary,
            Flags = StructureCell.LineBridge,
            Bridge = StructureCell.Bridge.StoneArch,
            Width = 8.0f,
            Points = new[] { 500.0f, 500.0f, 540.0f, 500.0f },
        };

        ObstacleBox[] boxes = StructureObstacles.FromCell(
            Cell(new[] { part0, part1, tower, procedural }, new[] { mesh }, new[] { bridge }),
            0.0, 0.0, FlatGround.Instance);

        // part0 & part1 share canonical ID (fpId << 3); part0 has gable roof apex above eave.
        Assert.Equal(fpId << 3, boxes[0].BuildingId);
        Assert.Equal(fpId << 3, boxes[1].BuildingId);
        Assert.Equal(8.0, boxes[0].EaveZ, 6);
        Assert.True(boxes[0].TopZ > boxes[0].EaveZ);
        Assert.Equal((byte)1, boxes[0].Archetype);
        Assert.True(boxes[0].IsDestructible);
        Assert.False(boxes[0].IsLandmark);

        // church_tower keeps | 7 distinct from nave and spire above eave.
        Assert.Equal((fpId << 3) | 7UL, boxes[2].BuildingId);
        Assert.Equal(20.0, boxes[2].EaveZ, 6);
        Assert.True(boxes[2].TopZ > 35.0);
        Assert.Equal((byte)8, boxes[2].Archetype);

        // procedural preserves raw bit-63 ID unchanged even with low bits == 7.
        Assert.Equal(procId, boxes[3].BuildingId);
        Assert.Equal((byte)0, boxes[3].Archetype);

        // extruded mesh canonicalizes to (9000 << 3) and marks destructible.
        Assert.Equal(9000UL << 3, boxes[4].BuildingId);
        Assert.Equal(14.0, boxes[4].EaveZ, 6);
        Assert.Equal(14.0, boxes[4].TopZ, 6);
        Assert.Equal((byte)15, boxes[4].Archetype);
        Assert.True(boxes[4].IsDestructible);

        // Spec 0040: bridge line boxes are segmented destructible obstacles with stable cell-bridge IDs.
        Assert.True(boxes.Length > 5);
        for (int i = 5; i < boxes.Length; i++)
        {
            Assert.True(BridgeGeometry.IsCellBridgeId(boxes[i].BuildingId));
            Assert.True(boxes[i].IsSegmentedStructure && boxes[i].IsDestructible && !boxes[i].IsDeferredBridgeOrDam);
        }
    }

    [Fact]
    public void LandmarkObstacles_PopulatesKeyArchetypeDeferredAndUpperPartFlags()
    {
        var pen = new LandmarkDefinition
        {
            Key = StructureIdentity.LandmarkKeyBase | 0x1111UL,
            Id = "test-pen",
            Kind = "pen",
            HeightMeters = 20.0,
            CentreEast = 0.0,
            CentreNorth = 0.0,
            Ring = new[] { -40.0, -20.0, 40.0, -20.0, 40.0, 20.0, -40.0, 20.0 },
        };
        ObstacleBox[] penBoxes = LandmarkObstacles.Build(pen, FlatGround.Instance);
        Assert.Single(penBoxes);
        Assert.Equal(pen.Key, penBoxes[0].BuildingId);
        Assert.Equal(DestructionConfig.ArchetypeIndexForName("pen"), penBoxes[0].Archetype);
        Assert.True(penBoxes[0].IsLandmark);
        Assert.True(penBoxes[0].IsDestructible);
        Assert.False(penBoxes[0].IsDeferredBridgeOrDam);

        var church = new LandmarkDefinition
        {
            Key = StructureIdentity.LandmarkKeyBase | 0x2222UL,
            Id = "test-church",
            Kind = "church",
            HeightMeters = 14.0,
            WestTowersMeters = 50.0,
            WestSpire = true,
            CentreEast = 0.0,
            CentreNorth = 0.0,
            Ring = new[] { -20.0, -8.0, 20.0, -8.0, 20.0, 8.0, -20.0, 8.0 },
        };
        ObstacleBox[] churchBoxes = LandmarkObstacles.Build(church, FlatGround.Instance);
        Assert.All(churchBoxes, b =>
        {
            Assert.Equal(church.Key, b.BuildingId);
            Assert.True(b.IsLandmark);
            Assert.True(b.IsDestructible);
        });
        Assert.Contains(churchBoxes, b => b.IsUpperPart);
        Assert.Contains(churchBoxes, b => !b.IsUpperPart);

        foreach (string segKind in new[] { "bridge_arch", "bridge_bascule", "dam" })
        {
            var lm = new LandmarkDefinition
            {
                Key = StructureIdentity.LandmarkKeyBase | 0x3333UL,
                Id = $"test-{segKind}",
                Kind = segKind,
                Style = "through",
                HeightMeters = 25.0,
                Spans = 2,
                CentreEast = 0.0,
                CentreNorth = 0.0,
                Ring = new[] { -60.0, -6.0, 60.0, -6.0, 60.0, 6.0, -60.0, 6.0 },
            };
            ObstacleBox[] segBoxes = LandmarkObstacles.Build(lm, FlatGround.Instance);
            Assert.NotEmpty(segBoxes);
            Assert.All(segBoxes, b =>
            {
                Assert.Equal(lm.Key, b.BuildingId);
                Assert.True(b.IsLandmark && b.IsSegmentedStructure && b.IsDestructible);
                Assert.False(b.IsDeferredBridgeOrDam);
                Assert.True(b.SectionCount >= 1);
            });
        }
    }

    [Fact]
    public void ObstacleBox_DistanceTo_ComputesExact3DObbDistanceForInsideEdgesAndCorners()
    {
        // Long industrial hall: 200 m x 20 m, height [0, 12], axis-aligned.
        var hall = new ObstacleBox(0.0, 0.0, 0.0, 100.0, 10.0, 0.0, 12.0);
        // Inside -> 0.
        Assert.Equal(0.0, hall.DistanceTo(new Vec3(50.0, 5.0, 6.0)), 12);
        // On wall face -> 0.
        Assert.Equal(0.0, hall.DistanceTo(new Vec3(0.0, 10.0, 0.0)), 12);
        // 5 m off the middle of the long wall -> 5 m (NOT 15 m to centre).
        Assert.Equal(5.0, hall.DistanceTo(new Vec3(80.0, 15.0, 4.0)), 12);
        // Off corner (103, 14, 0) -> sqrt(3^2 + 4^2) = 5 m.
        Assert.Equal(5.0, hall.DistanceTo(new Vec3(103.0, 14.0, 0.0)), 12);
        // 3D off corner above roof (103, 14, 24) -> sqrt(3^2 + 4^2 + 12^2) = 13 m.
        Assert.Equal(13.0, hall.DistanceTo(new Vec3(103.0, 14.0, 24.0)), 12);

        // 45-degree rotated box: halfLength = 10, halfWidth = 4, height [0, 10].
        double yaw = DeterministicMath.QuarterPi;
        var rotated = new ObstacleBox(100.0, 200.0, yaw, 10.0, 4.0, 0.0, 10.0);
        double c = DeterministicMath.Cos(yaw), s = DeterministicMath.Sin(yaw);
        // Point at local (13, 8, 5) -> dx = 3, dy = 4, dz = 0 -> dist = 5.
        var cornerPt = new Vec3(
            100.0 + 13.0 * c - 8.0 * s,
            200.0 + 13.0 * s + 8.0 * c,
            5.0);
        Assert.Equal(5.0, rotated.DistanceTo(cornerPt), 9);

        // Point at local (0, -7, 0) -> dx = 0, dy = 3, dz = 0 -> dist = 3.
        var sidePt = new Vec3(
            100.0 - (-7.0) * s,
            200.0 + (-7.0) * c,
            0.0);
        Assert.Equal(3.0, rotated.DistanceTo(sidePt), 9);
    }

    [Fact]
    public void ObstacleIndex_MaxTopZAndQueryRadius_FindsObbCandidatesWithZeroAllocations()
    {
        Assert.Equal(double.NegativeInfinity, ObstacleIndex.Empty.MaxTopZ);

        // 200 m industrial hall at origin (centre 70 m from blast at (70, 15, 0), wall only 5 m away!)
        // plus a far house at (200, 0) and a tall spire at (0, 0) reaching 60 m.
        var hall = new ObstacleBox(0.0, 0.0, 0.0, 100.0, 10.0, 0.0, 12.0,
            10UL << 3, 12.0, 15);
        var spire = new ObstacleBox(0.0, 0.0, 0.0, 4.0, 4.0, 0.0, 60.0,
            (10UL << 3) | 7UL, 20.0, 8);
        var farHouse = new ObstacleBox(200.0, 0.0, 0.0, 6.0, 5.0, 0.0, 9.0,
            20UL << 3, 6.0, 0);

        var index = new ObstacleIndex(new[] { hall, spire, farHouse }, 32.0, 0, 0, 0.0, 0.0);
        Assert.Equal(60.0, index.MaxTopZ);

        Span<ObstacleRadiusHit> hits = stackalloc ObstacleRadiusHit[16];
        int count = index.QueryRadius(new Vec3(70.0, 15.0, 0.0), 10.0, hits);
        Assert.Equal(1, count);
        Assert.Equal(hall.BuildingId, hits[0].Box.BuildingId);
        Assert.Equal(5.0, hits[0].DistanceM, 9);
        Assert.Equal(0, hits[0].CellX);
        Assert.Equal(0, hits[0].CellY);

        // High-altitude airburst above MaxTopZ + radius returns 0 immediately.
        Assert.Equal(0, index.QueryRadius(new Vec3(0.0, 0.0, 100.0), 20.0, hits));

        // Allocation probe: QueryRadius and SegmentHitsBox allocate 0 B.
        var buf = new ObstacleRadiusHit[16];
        index.QueryRadius(new Vec3(70.0, 15.0, 0.0), 10.0, buf);
        index.SegmentHitsBox(new Vec3(0.0, -20.0, 30.0), new Vec3(0.0, 20.0, 30.0), out _, out _);

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 1000; i++)
            {
                index.QueryRadius(new Vec3(70.0, 15.0, 0.0), 10.0, buf);
                index.SegmentHitsBox(new Vec3(0.0, -20.0, 30.0), new Vec3(0.0, 20.0, 30.0), out _, out _);
            }
        });
        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void RuinCollision_GuttedAndRubble_LowerEffectiveTopZ_AndLetAircraftFlyThroughFormerSpire()
    {
        // A 50 m church tower at (0, 100): BaseZ = -0.4, EaveZ = 20.0, TopZ = 50.0, archetype = church_tower (rubble = 2.5 m).
        const ulong towerId = (42UL << 3) | 7UL;
        const byte churchTowerArch = 8; // maxHp = 2400, rubbleHeightM = 2.5
        var towerBox = new ObstacleBox(0.0, 100.0, 0.0, 10.0, 10.0, -0.4, 50.0,
            towerId, 20.0, churchTowerArch, ObstacleBoxFlags.Destructible);

        var destruction = new WorldDestructionState();
        var index = new ObstacleIndex(new[] { towerBox }, 32.0, 0, 0, 0.0, 0.0);

        // Null reader: intact full 50 m height.
        Assert.True(index.SegmentHits(new Vec3(-30.0, 100.0, 35.0), new Vec3(30.0, 100.0, 35.0), out double intactT));

        // Attach damage reader (still Intact -> bit-identical).
        index.DamageReader = destruction;
        Assert.True(index.SegmentHits(new Vec3(-30.0, 100.0, 35.0), new Vec3(30.0, 100.0, 35.0), out double attachedIntactT));
        Assert.Equal(BitConverter.DoubleToInt64Bits(intactT), BitConverter.DoubleToInt64Bits(attachedIntactT));

        // Light damage (600 dmg -> 1800/2400 = 75% -> Light): still full 50 m height.
        destruction.ApplyBuildingDamage(new BuildingDamageRequest
        {
            CellX = 0, CellY = 0, CanonicalId = towerId, LocalEastM = 0.0, LocalNorthM = 100.0,
            ArchetypeIndex = churchTowerArch, BlastDamage = 600.0,
        });
        Assert.True(index.SegmentHits(new Vec3(-30.0, 100.0, 35.0), new Vec3(30.0, 100.0, 35.0), out _));

        // Gutted (another 600 dmg -> 1200/2400 = 50% -> Gutted):
        // effectiveTopZ = -0.4 + (20.0 - (-0.4)) * 0.85 = 16.94 m. Spire cleared!
        destruction.ApplyBuildingDamage(new BuildingDamageRequest
        {
            CellX = 0, CellY = 0, CanonicalId = towerId, LocalEastM = 0.0, LocalNorthM = 100.0,
            ArchetypeIndex = churchTowerArch, BlastDamage = 600.0,
        });
        Assert.False(index.SegmentHits(new Vec3(-30.0, 100.0, 20.0), new Vec3(30.0, 100.0, 20.0), out _));
        Assert.True(index.SegmentHits(new Vec3(-30.0, 100.0, 15.0), new Vec3(30.0, 100.0, 15.0), out _));

        // Rubble (another 1200 dmg -> 0/2400 -> Rubble):
        // effectiveTopZ = -0.4 + 2.5 = 2.1 m.
        destruction.ApplyBuildingDamage(new BuildingDamageRequest
        {
            CellX = 0, CellY = 0, CanonicalId = towerId, LocalEastM = 0.0, LocalNorthM = 100.0,
            ArchetypeIndex = churchTowerArch, BlastDamage = 1200.0,
        });
        Assert.False(index.SegmentHits(new Vec3(-30.0, 100.0, 5.0), new Vec3(30.0, 100.0, 5.0), out _));
        Assert.True(index.SegmentHits(new Vec3(-30.0, 100.0, 1.5), new Vec3(30.0, 100.0, 1.5), out _));

        // Full AircraftSimulator fly-through check: aircraft at 30 m flies cleanly over the rubble
        // where the 50 m spire stood, whereas with null reader it crashes.
        // Both runs fly trimmed level at 30 m (ADR-0018: the untrimmed spawn climbs over the spire
        // once the spurious -omega x v downforce is gone).
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var simOverRubble = new AircraftSimulator(d,
            AircraftState.CreateAirborne(d, 30.0, 120.0, 0.0, 0.0, -250.0),
            FlatGround.Instance, obstacles: index);
        Controls levelOverRubble = LevelTrim(simOverRubble);
        for (int i = 0; i < 4 * 240; i++)
        {
            simOverRubble.Step(levelOverRubble, Dt);
        }

        Assert.False(simOverRubble.Crashed);
        Assert.True(simOverRubble.State.Position.Y > 115.0);

        index.DamageReader = null;
        var simIntoIntact = new AircraftSimulator(d,
            AircraftState.CreateAirborne(d, 30.0, 120.0, 0.0, 0.0, -250.0),
            FlatGround.Instance, obstacles: index);
        Controls levelIntoIntact = LevelTrim(simIntoIntact);
        for (int i = 0; i < 4 * 240 && !simIntoIntact.Crashed; i++)
        {
            simIntoIntact.Step(levelIntoIntact, Dt);
        }

        Assert.True(simIntoIntact.Crashed);
    }

    private static Controls LevelTrim(AircraftSimulator sim)
    {
        AirborneTrimResult trim = AirborneSpawnTrimmer.SolveAndSettle(
            sim, headingRad: 0.0, speedMs: 120.0, flightPathAngleRad: 0.0, gearDown: 0.0, flaps: 0.0);
        return new Controls(
            Throttle: trim.Throttle, GearDown: 0.0, TrimElevator: trim.TrimElevator,
            TrimAileron: trim.TrimAileron, TrimRudder: trim.TrimRudder);
    }

    [Fact]
    public void RuinCollision_LandmarkTowerAndCathedral_ClearsUpperPartsWithoutFloatingBoxes()
    {
        var destruction = new WorldDestructionState();
        var tower = new LandmarkDefinition
        {
            Key = StructureIdentity.LandmarkKeyBase | 0x0000_7001UL,
            Id = "test-eiffel",
            Kind = "tower",
            HeightMeters = 330.0,
            CentreEast = 0.0,
            CentreNorth = 0.0,
            Ring = new[] { -62.5, -62.5, 62.5, -62.5, 62.5, 62.5, -62.5, 62.5 },
        };
        var index = new ObstacleIndex(LandmarkObstacles.Build(tower, FlatGround.Instance), 64.0)
        {
            DamageReader = destruction,
        };

        // Intact: mast at 329 m and upper shaft at 200 m intersect.
        Assert.True(index.Intersects(new Vec3(0.0, 0.0, 329.0)));
        Assert.True(index.Intersects(new Vec3(0.0, 0.0, 200.0)));

        // Gutted (1200 / 2400 HP): upper shaft & mast (UpperPart) vanish completely!
        destruction.ApplyLandmarkDamage(tower.Key, "tower", 1200.0, 0, 1);
        Assert.False(index.Intersects(new Vec3(0.0, 0.0, 329.0)));
        Assert.False(index.Intersects(new Vec3(0.0, 0.0, 200.0)));

        // Rubble (0 HP): even low legs above rubble height (BaseZ = -1.0, rubbleHeightM = 2.5 -> 1.5 m) are cleared,
        // while rubble at 0.5 m at the leg base still intersects.
        destruction.ApplyLandmarkDamage(tower.Key, "tower", 1500.0, 0, 2);
        Assert.False(index.Intersects(new Vec3(56.0, 56.0, 5.0)));
        Assert.True(index.Intersects(new Vec3(56.0, 56.0, 0.5)));
    }

    [Fact]
    public void RuinCollision_RazedSubSector_LowersBuildingsInPromotedSectorOnly()
    {
        // Small cap (4 per cell) so we can trigger a deterministic razed-sector promotion in sub-sector (0, 0).
        var destruction = new WorldDestructionState(maxTrackedPerCell: 4, maxTrackedGlobal: 16);
        for (ulong i = 1; i <= 4; i++)
        {
            destruction.ApplyBuildingDamage(new BuildingDamageRequest
            {
                CellX = 0, CellY = 0, CanonicalId = i << 3,
                LocalEastM = 50.0, LocalNorthM = 50.0,
                ArchetypeIndex = 0, BlastDamage = 1000.0,
            });
        }

        // 5th building in another sub-sector triggers promotion of sub-sector (0, 0) to Razed!
        DamageApplyResult promo = destruction.ApplyBuildingDamage(new BuildingDamageRequest
        {
            CellX = 0, CellY = 0, CanonicalId = 5UL << 3,
            LocalEastM = 500.0, LocalNorthM = 500.0,
            ArchetypeIndex = 0, BlastDamage = 1000.0,
        });
        Assert.True(promo.SectorPromoted);
        Assert.Equal(0, promo.PromotedSubSector);

        // An un-hit 30 m building inside razed sub-sector (0, 0) and an identical intact building in (2, 2).
        var inRazed = new ObstacleBox(60.0, 60.0, 0.0, 8.0, 8.0, 0.0, 30.0,
            99UL << 3, 10.0, 0, ObstacleBoxFlags.Destructible);
        var outsideRazed = new ObstacleBox(300.0, 300.0, 0.0, 8.0, 8.0, 0.0, 30.0,
            100UL << 3, 10.0, 0, ObstacleBoxFlags.Destructible);

        var index = new ObstacleIndex(new[] { inRazed, outsideRazed }, 32.0, 0, 0, 0.0, 0.0)
        {
            DamageReader = destruction,
        };

        // Inside razed sub-sector: stage is either Rubble (2.0 m) or Gutted (8.5 m) -> 12 m is always clear!
        Assert.False(index.Intersects(new Vec3(60.0, 60.0, 12.0)));
        // Ground-level rubble (1.0 m) still hits!
        Assert.True(index.Intersects(new Vec3(60.0, 60.0, 1.0)));
        // Outside razed sub-sector: intact 30 m building still hits at 25 m.
        Assert.True(index.Intersects(new Vec3(300.0, 300.0, 25.0)));
    }

    [Fact]
    public void StructureObstacleField_ConfigurableLru_NullReaderBitIdentical_AndRuinQuery()
    {
        string tempRoot = Path.Combine(
            Path.GetTempPath(), $"iron-skies-d21-{Guid.NewGuid():N}");
        string bundleDir = Path.Combine(tempRoot, "test-region", "structures");
        Directory.CreateDirectory(bundleDir);
        try
        {
            string fixtureBin = Path.Combine(
                AppContext.BaseDirectory, "structures", "obstacle-fixture.bin");
            File.Copy(fixtureBin, Path.Combine(bundleDir, "c_0_0.bin"));
            File.Copy(fixtureBin, Path.Combine(bundleDir, "c_1_0.bin"));
            File.Copy(fixtureBin, Path.Combine(bundleDir, "c_2_0.bin"));

            File.WriteAllText(Path.Combine(bundleDir, "manifest.json"), """
                {
                  "version": 2,
                  "cellSizeMeters": 2000.0,
                  "registry": ["test-region"],
                  "cells": [
                    { "x": 0, "y": 0, "file": "c_0_0.bin" },
                    { "x": 1, "y": 0, "file": "c_1_0.bin" },
                    { "x": 2, "y": 0, "file": "c_2_0.bin" }
                  ]
                }
                """);

            ulong lmKey = StructureIdentity.LandmarkKeyBase | 0x0000_CAFEUL;
            File.WriteAllText(Path.Combine(bundleDir, "landmarks.json"), $$"""
                {
                  "version": 1,
                  "landmarks": [
                    {
                      "key": {{lmKey}},
                      "id": "test-belfry-lm",
                      "kind": "belfry",
                      "style": "",
                      "height_m": 60.0,
                      "width_m": 10.0,
                      "shaft_m": 40.0,
                      "centre": [500.0, 500.0],
                      "ring": [[495.0, 495.0], [505.0, 495.0], [505.0, 505.0], [495.0, 505.0]]
                    }
                  ]
                }
                """);

            // Default LRU stays 48 (brief: do not change default yet).
            StructureObstacleField? defaultField = StructureObstacleField.Discover(
                tempRoot, FlatGround.Instance);
            Assert.NotNull(defaultField);
            Assert.Equal(StructureObstacleField.DefaultMaxCells, defaultField!.MaxLoadedCells);
            Assert.Equal(48, defaultField.MaxLoadedCells);
            Assert.Null(defaultField.DamageReader);

            // Configurable LRU = 2 evicts oldest cell when 3 cells are touched.
            StructureObstacleField? lruField = StructureObstacleField.Discover(
                tempRoot, FlatGround.Instance, null, null, null, maxLoadedCells: 2);
            Assert.NotNull(lruField);
            Assert.Equal(2, lruField!.MaxLoadedCells);

            // fixture record is at local (100, 200), height 8 + gable roof (5 m) = 13 m, id = 42 -> canonical 40 (5<<3).
            Assert.True(lruField.Intersects(new Vec3(100.0, 200.0, 10.0)));
            Assert.True(lruField.Intersects(new Vec3(2100.0, 200.0, 10.0)));
            Assert.Equal(2, lruField.LoadedCells);
            Assert.True(lruField.Intersects(new Vec3(4100.0, 200.0, 10.0)));
            Assert.Equal(2, lruField.LoadedCells); // evicted oldest cell cleanly

            lruField.SetMaxLoadedCells(1);
            Assert.Equal(1, lruField.LoadedCells);

            // Null reader vs fresh intact index: bit-identical segment hit parameter t.
            var from = new Vec3(80.0, 200.0, 10.0);
            var to = new Vec3(120.0, 200.0, 10.0);
            Assert.True(defaultField.SegmentHits(from, to, out double tNull));
            ObstacleBox[] decoded = StructureObstacles.FromCell(
                StructureCell.Decode(File.ReadAllBytes(fixtureBin)), 0.0, 0.0, FlatGround.Instance);
            var rawIndex = new ObstacleIndex(decoded, 32.0);
            Assert.True(rawIndex.SegmentHits(from, to, out double tRaw));
            Assert.Equal(BitConverter.DoubleToInt64Bits(tRaw), BitConverter.DoubleToInt64Bits(tNull));

            // Attach WorldDestructionState: destroy both cell building (canonical 40) and landmark.
            var destruction = new WorldDestructionState();
            defaultField.DamageReader = destruction;

            // Landmark intact at 55 m, then Rubble -> clear at 10 m, hits at 1 m.
            Assert.True(defaultField.Intersects(new Vec3(500.0, 500.0, 55.0)));
            destruction.ApplyLandmarkDamage(lmKey, "belfry", 3000.0, 0, 1);
            Assert.False(defaultField.Intersects(new Vec3(500.0, 500.0, 10.0)));
            Assert.True(defaultField.Intersects(new Vec3(500.0, 500.0, 1.0)));

            // Cell building (id=42, flags=FlagLandmark -> canonical 40, archetype=6 church) -> Rubble.
            Assert.True(defaultField.Intersects(new Vec3(100.0, 200.0, 10.0)));
            destruction.ApplyBuildingDamage(new BuildingDamageRequest
            {
                CellX = 0, CellY = 0, CanonicalId = 40UL, LocalEastM = 100.0, LocalNorthM = 200.0,
                ArchetypeIndex = 6, BlastDamage = 3000.0,
            });
            Assert.False(defaultField.Intersects(new Vec3(100.0, 200.0, 10.0)));
            Assert.True(defaultField.Intersects(new Vec3(100.0, 200.0, 1.5)));

            // QueryRadius across prewarmed cell + landmark allocates 0 B.
            defaultField.Prewarm(100.0, 200.0, 600.0);
            var hits = new ObstacleRadiusHit[64];
            int hitCount = defaultField.QueryRadius(new Vec3(100.0, 200.0, 0.0), 500.0, hits);
            Assert.True(hitCount >= 2);
            long allocated = AllocationProbe.MinAllocatedBytes(() =>
            {
                for (int i = 0; i < 500; i++)
                {
                    defaultField.QueryRadius(new Vec3(100.0, 200.0, 0.0), 500.0, hits);
                }
            });

            Assert.Equal(0L, allocated);
        }
        finally
        {
            if (Directory.Exists(tempRoot))
            {
                Directory.Delete(tempRoot, recursive: true);
            }
        }
    }

    [Fact]
    public void StructureObstacleField_QueuePrewarmAndDrain_MatchesSynchronousPrewarmAndDisposesCleanly()
    {
        string tempRoot = Path.Combine(
            Path.GetTempPath(), $"iron-skies-prewarm-{Guid.NewGuid():N}");
        string bundleDir = Path.Combine(tempRoot, "test-region", "structures");
        Directory.CreateDirectory(bundleDir);
        try
        {
            string fixtureBin = Path.Combine(
                AppContext.BaseDirectory, "structures", "obstacle-fixture.bin");
            File.Copy(fixtureBin, Path.Combine(bundleDir, "c_0_0.bin"));
            File.Copy(fixtureBin, Path.Combine(bundleDir, "c_1_0.bin"));
            File.Copy(fixtureBin, Path.Combine(bundleDir, "c_2_0.bin"));

            File.WriteAllText(Path.Combine(bundleDir, "manifest.json"), """
                {
                  "version": 2,
                  "cellSizeMeters": 2000.0,
                  "registry": ["test-region"],
                  "cells": [
                    { "x": 0, "y": 0, "file": "c_0_0.bin" },
                    { "x": 1, "y": 0, "file": "c_1_0.bin" },
                    { "x": 2, "y": 0, "file": "c_2_0.bin" }
                  ]
                }
                """);

            using StructureObstacleField syncField = StructureObstacleField.Discover(
                tempRoot, FlatGround.Instance)!;
            using StructureObstacleField asyncField = StructureObstacleField.Discover(
                tempRoot, FlatGround.Instance)!;
            Assert.NotNull(syncField);
            Assert.NotNull(asyncField);

            syncField.Prewarm(1000.0, 200.0, 3500.0);
            Assert.Equal(3, syncField.LoadedCells);

            // Empty DrainPrewarmed allocates 0 B before any worker is started.
            asyncField.DrainPrewarmed();
            long emptyDrainAlloc = AllocationProbe.MinAllocatedBytes(() =>
            {
                for (int i = 0; i < 100; i++)
                {
                    asyncField.DrainPrewarmed();
                }
            });
            Assert.Equal(0L, emptyDrainAlloc);

            // Queue multiple times before draining to ensure no duplicate loads/evictions.
            asyncField.QueuePrewarm(1000.0, 200.0, 3500.0);
            asyncField.QueuePrewarm(1000.0, 200.0, 3500.0);

            var deadline = DateTime.UtcNow.AddSeconds(5);
            while (asyncField.LoadedCells < 3 && DateTime.UtcNow < deadline)
            {
                asyncField.DrainPrewarmed();
                Thread.Sleep(5);
            }

            Assert.Equal(3, asyncField.LoadedCells);

            // Repeated QueuePrewarm + DrainPrewarmed keeps LoadedCells exact.
            asyncField.QueuePrewarm(1000.0, 200.0, 3500.0);
            asyncField.DrainPrewarmed();
            Assert.Equal(3, asyncField.LoadedCells);

            // Bit-identical query parity between sync and async prewarm.
            var from = new Vec3(80.0, 200.0, 10.0);
            var to = new Vec3(120.0, 200.0, 10.0);
            Assert.Equal(syncField.SegmentHits(from, to, out double tSync),
                asyncField.SegmentHits(from, to, out double tAsync));
            Assert.Equal(BitConverter.DoubleToInt64Bits(tSync), BitConverter.DoubleToInt64Bits(tAsync));

            Assert.Equal(syncField.Intersects(new Vec3(2100.0, 200.0, 10.0)),
                asyncField.Intersects(new Vec3(2100.0, 200.0, 10.0)));
            Assert.Equal(syncField.Intersects(new Vec3(4100.0, 200.0, 10.0)),
                asyncField.Intersects(new Vec3(4100.0, 200.0, 10.0)));

            var syncHits = new ObstacleRadiusHit[16];
            var asyncHits = new ObstacleRadiusHit[16];
            int syncCount = syncField.QueryRadius(new Vec3(100.0, 200.0, 0.0), 500.0, syncHits);
            int asyncCount = asyncField.QueryRadius(new Vec3(100.0, 200.0, 0.0), 500.0, asyncHits);
            Assert.Equal(syncCount, asyncCount);
            Assert.True(asyncCount > 0);
            Assert.Equal(syncHits[0].Box.BuildingId, asyncHits[0].Box.BuildingId);

            // Clean Dispose + idempotent post-dispose QueuePrewarm.
            asyncField.Dispose();
            asyncField.QueuePrewarm(1000.0, 200.0, 3500.0);
            asyncField.Dispose();
        }
        finally
        {
            if (Directory.Exists(tempRoot))
            {
                Directory.Delete(tempRoot, recursive: true);
            }
        }
    }

    [Fact]
    public void TryReadManifestBounds_AndBoundedDiscover_SkipsDisjointRegionsAndKeepsUnbounded()
    {
        string tempRoot = Path.Combine(
            Path.GetTempPath(), $"iron-skies-bounds-{Guid.NewGuid():N}");
        string nearDir = Path.Combine(tempRoot, "near-region", "structures");
        string farDir = Path.Combine(tempRoot, "far-region", "structures");
        string unboundedDir = Path.Combine(tempRoot, "unbounded-region", "structures");
        Directory.CreateDirectory(nearDir);
        Directory.CreateDirectory(farDir);
        Directory.CreateDirectory(unboundedDir);
        try
        {
            string fixtureBin = Path.Combine(
                AppContext.BaseDirectory, "structures", "obstacle-fixture.bin");
            foreach (string dir in new[] { nearDir, farDir, unboundedDir })
            {
                File.Copy(fixtureBin, Path.Combine(dir, "c_0_0.bin"));
            }

            string nearManifest = Path.Combine(nearDir, "manifest.json");
            File.WriteAllText(nearManifest, """
                {
                  "version": 2,
                  "origin": { "easting": 691506.0, "northing": 5455242.0 },
                  "cellSizeMeters": 2000.0,
                  "boundsMeters": [-24000.0, -24000.0, 24000.0, 24000.0],
                  "registry": ["near-region"],
                  "cells": [{ "x": 0, "y": 0, "file": "c_0_0.bin" }]
                }
                """);

            string farManifest = Path.Combine(farDir, "manifest.json");
            File.WriteAllText(farManifest, """
                {
                  "version": 2,
                  "origin": { "easting": 691506.0, "northing": 5455242.0 },
                  "cellSizeMeters": 2000.0,
                  "boundsMeters": [500000.0, 500000.0, 700000.0, 700000.0],
                  "registry": ["far-region"],
                  "cells": [{ "x": 250, "y": 250, "file": "c_0_0.bin" }]
                }
                """);

            string unboundedManifest = Path.Combine(unboundedDir, "manifest.json");
            File.WriteAllText(unboundedManifest, """
                {
                  "version": 2,
                  "cellSizeMeters": 2000.0,
                  "registry": ["unbounded-region"],
                  "cells": [{ "x": 1, "y": 0, "file": "c_0_0.bin" }]
                }
                """);

            Assert.True(StructureObstacleField.TryReadManifestBounds(nearManifest, out StructureWorldBounds nearBounds));
            Assert.Equal(691506.0 - 24000.0, nearBounds.MinEast);
            Assert.Equal(5455242.0 + 24000.0, nearBounds.MaxNorth);

            Assert.False(StructureObstacleField.TryReadManifestBounds(unboundedManifest, out _));

            var queryBounds = new StructureWorldBounds(
                691506.0 - 40000.0,
                5455242.0 - 40000.0,
                691506.0 + 40000.0,
                5455242.0 + 40000.0);

            using StructureObstacleField bounded = StructureObstacleField.Discover(
                tempRoot, FlatGround.Instance, excluded: null, buildingFilter: null,
                damageReader: null, maxLoadedCells: 48, bounds: queryBounds)!;
            Assert.NotNull(bounded);
            Assert.Contains("near-region", bounded.Regions);
            Assert.Contains("unbounded-region", bounded.Regions);
            Assert.DoesNotContain("far-region", bounded.Regions);
        }
        finally
        {
            if (Directory.Exists(tempRoot))
            {
                Directory.Delete(tempRoot, recursive: true);
            }
        }
    }
}
