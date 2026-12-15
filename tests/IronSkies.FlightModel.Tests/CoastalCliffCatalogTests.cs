using System;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class CoastalCliffCatalogTests
{
    private const string SampleJson = """
    {
      "materials": {
        "chalk_white": {
          "id": 0,
          "baseAlbedoSrgb": [0.85, 0.84, 0.79],
          "strataDarkSrgb": [0.46, 0.45, 0.42],
          "talusAlbedoSrgb": [0.80, 0.79, 0.74]
        }
      },
      "corridors": [
        {
          "id": "dover-white-cliffs",
          "material": "chalk_white",
          "halfWidthMeters": 750,
          "maxElevMeters": 175,
          "minSlopeSin": 0.18,
          "fullSlopeSin": 0.34,
          "seaDirEnu": [0.75, -0.66],
          "pointsLonLat": [
            [1.298, 51.116],
            [1.365, 51.140]
          ]
        }
      ]
    }
    """;

    [Fact]
    public void ProjectsDoverCorridorAndMatchesNearbyBoxAndSelection()
    {
        CoastalCliffCatalog catalog = CoastalCliffCatalog.FromJson(SampleJson);
        Assert.Equal(1, catalog.SegmentCount);

        // Dover Langdon Cliffs ~ (112500 E, 218000 N) in local theatre metres.
        Assert.True(catalog.IntersectsBox(110_000, 216_000, 114_000, 220_000));
        // Central London ~ (-10000 E, 260000 N) must not intersect.
        Assert.False(catalog.IntersectsBox(-12_000, 258_000, -8_000, 262_000));

        Span<CoastalCliffCatalog.CliffSegment> selected = stackalloc CoastalCliffCatalog.CliffSegment[4];
        int nearDover = catalog.SelectNearestSegments(112_500, 218_000, 65_000, selected);
        Assert.Equal(1, nearDover);
        Assert.Equal(0, selected[0].MaterialId);
        Assert.True(selected[0].Material.BaseR > 0.6f);

        int nearLondon = catalog.SelectNearestSegments(-10_000, 260_000, 65_000, selected);
        Assert.Equal(0, nearLondon);
    }
}
