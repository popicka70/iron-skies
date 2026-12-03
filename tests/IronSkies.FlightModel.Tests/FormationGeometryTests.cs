using IronSkies.FlightModel.Ai;

namespace IronSkies.FlightModel.Tests;

public class FormationGeometryTests
{
    private static FormationCatalog Load() =>
        FormationCatalog.Load(Path.Combine(
            AppContext.BaseDirectory, "ai", "formations.json"));

    [Fact]
    public void CombatBox_HasTwentyOneOrderedSlotsAndBalancedSquadrons()
    {
        FormationGeometry geometry = Load().CreateGeometry("combat-box", 21, 21.64, 41UL);

        Assert.Equal(21, geometry.Slots.Length);
        Assert.Equal(default, geometry.Slots[0]);

        double sumRight = 0.0;
        double sumDown = 0.0;
        for (int i = 0; i < geometry.Slots.Length; i++)
        {
            sumRight += geometry.Slots[i].RightMeters;
            sumDown += geometry.Slots[i].DownMeters;
        }

        Assert.Equal(0.0, sumRight, 10);
        Assert.Equal(0.0, sumDown, 10);
        Assert.True(geometry.Slots[1].DownMeters < 0.0);
        Assert.True(geometry.Slots[4].DownMeters > 0.0);
        Assert.True(geometry.Slots[7].RightMeters > 0.0);
        Assert.True(geometry.Slots[14].RightMeters < 0.0);
    }

    [Fact]
    public void CombatBox_ScalesOffsetsWithAircraftSpan()
    {
        FormationGeometry geometry = Load().CreateGeometry("combat-box", 18, 10.82, 41UL);

        Assert.Equal(-30.0, geometry.Slots[2].RightMeters);
        Assert.Equal(85.0, geometry.Slots[2].BackMeters);
    }

    [Fact]
    public void Stream_UsesSeededScatterInsideConfiguredCorridor()
    {
        FormationCatalog catalog = Load();
        FormationGeometry first = catalog.CreateGeometry("stream", 36, 21.64, 1234UL);
        FormationGeometry second = catalog.CreateGeometry("stream", 36, 21.64, 1234UL);
        FormationGeometry different = catalog.CreateGeometry("stream", 36, 21.64, 999UL);

        Assert.Equal(first.Slots, second.Slots);
        Assert.NotEqual(first.Slots, different.Slots);
        Assert.Equal(default, first.Slots[0]);
        for (int i = 1; i < first.Slots.Length; i++)
        {
            Assert.InRange(first.Slots[i].RightMeters, -250.0, 250.0);
            Assert.Equal(180.0 * i, first.Slots[i].BackMeters, 10);
            Assert.InRange(first.Slots[i].DownMeters, -120.0, 120.0);
        }
    }

    [Theory]
    [InlineData("vic", 3)]
    [InlineData("echelon", 4)]
    public void SmallShapes_LoadExpectedSlotCounts(string id, int expected)
    {
        FormationGeometry geometry = Load().CreateGeometry(id, expected, 11.2, 1UL);

        Assert.Equal(expected, geometry.Slots.Length);
        Assert.Equal(default, geometry.Slots[0]);
    }

    [Fact]
    public void Catalog_RejectsDuplicateIds()
    {
        const string json = """
            {
              "version": 1,
              "minimumSeparationM": 30,
              "formations": [
                {
                  "id": "vic",
                  "referenceWingSpanM": 11.2,
                  "source": { "name": "test" },
                  "slots": [[0, 0, 0]]
                },
                {
                  "id": "vic",
                  "referenceWingSpanM": 11.2,
                  "source": { "name": "test" },
                  "slots": [[0, 0, 0]]
                }
              ]
            }
            """;

        Assert.Throws<InvalidDataException>(() => FormationCatalog.Parse(json));
    }

    [Fact]
    public void Catalog_RejectsLeaderOutsideSlotZero()
    {
        const string json = """
            {
              "version": 1,
              "minimumSeparationM": 30,
              "formations": [
                {
                  "id": "broken",
                  "referenceWingSpanM": 11.2,
                  "source": { "name": "test" },
                  "slots": [[5, 0, 0]]
                }
              ]
            }
            """;

        Assert.Throws<InvalidDataException>(() => FormationCatalog.Parse(json));
    }
}
