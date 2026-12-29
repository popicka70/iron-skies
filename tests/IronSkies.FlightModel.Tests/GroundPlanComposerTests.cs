using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>Ground plans with gardens and yards (spec 0077).</summary>
public class GroundPlanComposerTests
{
    private const int Size = 1024;
    private const double Metres = 2000.0 / Size;

    private static int Px(double metres) => (int)(metres / Metres);

    private static (GroundPlanComposer Composer, byte[] Colour, byte[] Cover) Compose(StructureCell.Data data)
    {
        var composer = new GroundPlanComposer(Size);
        var colour = new byte[composer.ColourByteLength];
        var cover = new byte[GroundPlanComposer.CoverByteLength];
        Assert.True(composer.Compose(data, 2000.0, colour, cover));
        return (composer, colour, cover);
    }

    /// <summary>A terrace of ten houses, 6 m wide and 10 m deep, on the south side of a road.</summary>
    private static StructureCell.Data Street()
    {
        byte townhouse = (byte)Array.IndexOf(StructureCell.Archetypes, "townhouse");
        byte barn = (byte)Array.IndexOf(StructureCell.Archetypes, "barn");
        var records = new StructureCell.Record[11];
        for (int i = 0; i < 10; i++)
        {
            records[i] = new StructureCell.Record
            {
                Id = (ulong)(1000 + i), East = 500 + i * 6, North = 500, Yaw = (float)(System.Math.PI / 2),
                Length = 10, Width = 6, Archetype = townhouse,
            };
        }

        records[10] = new StructureCell.Record { Id = 7, East = 1500, North = 1500, Length = 20, Width = 9, Archetype = barn };
        return new StructureCell.Data
        {
            X = 3, Y = -2, Records = records,
            Lines = [new StructureCell.Line { Kind = StructureCell.LineKind.Minor, Width = 5, Points = [400, 514, 700, 514] }],
        };
    }

    [Fact]
    public void Each_house_has_its_own_strip_of_garden()
    {
        (GroundPlanComposer composer, _, byte[] cover) = Compose(Street());
        int row = Px(500 - 5 - 10); // ten metres behind the houses
        for (int i = 1; i < 9; i++)
        {
            Assert.Equal(i, composer.PlotAt(Px(500 + i * 6 + 0.5), row));
        }

        Assert.True(cover[Px(485) / 2 * GroundPlanComposer.CoverSize + Px(530) / 2] == 255);
        Assert.Equal(0, cover[Px(1000) / 2 * GroundPlanComposer.CoverSize + Px(1000) / 2]);
    }

    [Fact]
    public void Gardens_leave_houses_and_the_road_free()
    {
        (GroundPlanComposer composer, _, _) = Compose(Street());
        uint house = composer.ColourAt(Px(530), Px(500));
        Assert.True(composer.InBuilding(Px(530), Px(500)));
        Assert.False(composer.InBuilding(Px(530), Px(485)));

        // Grey carriageway, and nothing green on it.
        for (int x = Px(502); x < Px(550); x++)
        {
            uint c = composer.ColourAt(x, Px(514));
            int r = (int)(c & 255), g = (int)(c >> 8 & 255), b = (int)(c >> 16 & 255);
            Assert.InRange(System.Math.Abs(r - g), 0, 6);
            Assert.InRange(System.Math.Abs(g - b), 0, 8);
        }

        Assert.NotEqual(house, composer.ColourAt(Px(530), Px(514)));
    }

    [Fact]
    public void The_same_cell_gives_the_same_plan_and_no_garbage()
    {
        StructureCell.Data data = Street();
        (GroundPlanComposer composer, byte[] colour, byte[] cover) = Compose(data);
        var again = new byte[colour.Length];
        var coverAgain = new byte[cover.Length];
        composer.Compose(data, 2000.0, again, coverAgain);
        long before = GC.GetAllocatedBytesForCurrentThread();
        composer.Compose(data, 2000.0, again, coverAgain);
        Assert.Equal(0, GC.GetAllocatedBytesForCurrentThread() - before);
        Assert.True(colour.AsSpan().SequenceEqual(again));
        Assert.True(cover.AsSpan().SequenceEqual(coverAgain));

        // The same number on Linux and Windows: two clients see the same garden.
        // Updated for Spec 0147 road-surface-aware cool Asphalt / Cobble carriageway classification.
        Assert.Equal("9087F75229055786", Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(colour))[..16]);
    }

    [Fact]
    public void Rural_dirt_and_gravel_lanes_do_not_draw_concrete_sidewalks()
    {
        byte house = (byte)Array.IndexOf(StructureCell.Archetypes, "house");
        // Single isolated rural cottage 14 m south of a narrow rural lane (low urbanity => Dirt or Gravel).
        var data = new StructureCell.Data
        {
            X = 11,
            Y = 7,
            Records =
            [
                new StructureCell.Record { Id = 42, East = 500, North = 500, Yaw = (float)(System.Math.PI / 2), Length = 10, Width = 8, Archetype = house },
            ],
            Lines =
            [
                new StructureCell.Line { Kind = StructureCell.LineKind.Lane, Width = 3.2f, Points = [400, 514, 600, 514] },
            ],
        };

        (GroundPlanComposer composer, byte[] colour, byte[] cover) = Compose(data);

        // Carriageway at y=514 is warm earthy/gravelly (R > B), not cool asphalt or grey concrete.
        uint roadCol = composer.ColourAt(Px(500), Px(514));
        int roadR = (int)(roadCol & 255), roadB = (int)(roadCol >> 16 & 255);
        Assert.True(roadR > roadB + 10, $"Expected earthy/gravel lane carriageway, got R={roadR} B={roadB}");

        // 2.8 m south of carriageway centre (where a 2.2 m concrete sidewalk would sit on an urban street)
        // must remain front garden / hedge / grass rather than concrete slabs (neutral bright grey).
        int sidewalkY = Px(514 - 2.8);
        int nonConcretePixels = 0;
        for (int x = Px(496); x <= Px(504); x++)
        {
            uint c = composer.ColourAt(x, sidewalkY);
            int r = (int)(c & 255), g = (int)(c >> 8 & 255), b = (int)(c >> 16 & 255);
            // Concrete Slabs / Kerb are bright neutral grey (~136,132,124); garden/grass/hedge is darker or greener.
            bool looksLikeConcrete = r > 120 && g > 118 && b > 108 && System.Math.Abs(r - g) <= 8 && System.Math.Abs(g - b) <= 12;
            if (!looksLikeConcrete) nonConcretePixels++;
        }

        Assert.True(nonConcretePixels > 0, "Rural lane should not draw concrete slab sidewalks beside the carriageway");

        // Optional region parameter keeps zero allocations in steady state.
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            Assert.True(composer.Compose(data, 2000.0, colour, cover, RoadRegionStyle.CentralEurope));
        });
        Assert.Equal(0L, alloc);
    }

    [Fact]
    public void A_cell_without_buildings_has_no_plan()
    {
        var composer = new GroundPlanComposer(512);
        var empty = new StructureCell.Data();
        Assert.False(composer.Compose(empty, 2000.0, new byte[composer.ColourByteLength], new byte[GroundPlanComposer.CoverByteLength]));
    }

    [Theory]
    [InlineData(512, 174_776)]
    [InlineData(2048, 2_796_216)]
    public void Compressed_size_counts_all_mips(int size, int bytes) => Assert.Equal(bytes, GroundPlanComposer.Bc1MipBytes(size));
}
