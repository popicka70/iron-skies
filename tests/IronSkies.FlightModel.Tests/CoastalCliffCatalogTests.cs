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

    [Fact]
    public void RepoCoastalCliffsCoversAllWave1Lithologies()
    {
        string path = FindRepoFile("game/assets/terrain/cliffs/coastal_cliffs.json");
        CoastalCliffCatalog catalog = CoastalCliffCatalog.FromJson(System.IO.File.ReadAllText(path));
        Assert.True(catalog.SegmentCount >= 40);

        Span<CoastalCliffCatalog.CliffSegment> selected = stackalloc CoastalCliffCatalog.CliffSegment[16];
        var checks = new (double Lon, double Lat, int ExpectedMat)[]
        {
            (0.201, 49.708, 0),   // Etretat (chalk_white)
            (1.709, 50.925, 0),   // Cap Blanc-Nez (chalk_white)
            (5.540, 43.210, 1),   // Calanques / Cap Canaille (limestone_pale)
            (-5.716, 50.066, 2),  // Land's End (granite_dark)
            (-9.430, 52.971, 2),  // Cliffs of Moher (granite_dark)
            (-3.235, 50.678, 3),  // Devon Red Cliffs (sandstone_warm)
            (13.663, 54.573, 0),  // Rugen Konigsstuhl (chalk_white)
            (12.550, 54.964, 0),  // Mons Klint (chalk_white)
            (6.140, 58.975, 2),   // Lysefjord / Preikestolen (granite_dark)
            (7.888, 54.182, 3),   // Helgoland Red Cliffs (sandstone_warm)
            (14.612, 40.633, 1),  // Amalfi Coast (limestone_pale)
            (14.235, 40.541, 1),  // Capri (limestone_pale)
            (13.473, 37.290, 0),  // Scala dei Turchi (chalk_white)
            (15.285, 37.850, 2),  // Sicily Taormina (granite_dark)
            (14.382, 35.850, 1),  // Malta Dingli Cliffs (limestone_pale)
            (18.110, 42.638, 1),  // Dubrovnik / Dalmatia (limestone_pale)
            (23.960, 35.225, 1),  // Crete Samaria south cliffs (limestone_pale)
            (33.485, 44.502, 1),  // Crimea Cape Fiolent (limestone_pale)
        };

        foreach ((double lon, double lat, int expectedMat) in checks)
        {
            AirfieldCatalog.Wgs84Projection.Utm utm = AirfieldCatalog.Wgs84Projection.Project(
                lat * IronSkies.FlightModel.Math.DeterministicMath.DegToRad,
                lon * IronSkies.FlightModel.Math.DeterministicMath.DegToRad);
            double e = utm.East - AirfieldCatalog.DefaultEuropeOriginEasting;
            double n = utm.North - AirfieldCatalog.DefaultEuropeOriginNorthing;
            int count = catalog.SelectNearestSegments(e, n, 25_000, selected);
            Assert.True(count > 0, $"No cliff segment found near ({lon}, {lat})");
            bool foundMat = false;
            for (int i = 0; i < count; i++)
            {
                if (selected[i].MaterialId == expectedMat)
                {
                    foundMat = true;
                    break;
                }
            }
            Assert.True(foundMat, $"Expected material {expectedMat} near ({lon}, {lat})");
        }
    }

    private static string FindRepoFile(string relativePath)
    {
        var dir = new System.IO.DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null)
        {
            string candidate = System.IO.Path.Combine(dir.FullName, relativePath);
            if (System.IO.File.Exists(candidate))
            {
                return candidate;
            }
            dir = dir.Parent;
        }
        throw new System.IO.FileNotFoundException($"Could not locate {relativePath}");
    }
}
