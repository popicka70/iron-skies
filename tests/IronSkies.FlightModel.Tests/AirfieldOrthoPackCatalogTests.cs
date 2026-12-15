using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class AirfieldOrthoPackCatalogTests
{
    [Fact]
    public void ParseJson_ParsesValidManifestAndComputesUv2Rect()
    {
        const string json = """
        {
          "version": 1,
          "airfields": [
            {
              "id": "airfield-carpiquet",
              "file": "airfield-carpiquet.jpg.bin",
              "centerEast": 512000.0,
              "centerNorth": 210000.0,
              "extentMeters": 4096.0,
              "resolutionMeters": 2.0,
              "sourceId": "ign-bdortho",
              "licence": "Etalab Open Licence 2.0",
              "attribution": "IGN BD ORTHO",
              "sha256": "abc123"
            }
          ]
        }
        """;

        var catalog = AirfieldOrthoPackCatalog.ParseJson(json);

        Assert.Equal(1, catalog.Count);
        Assert.True(catalog.TryGet("AIRFIELD-CARPIQUET", out AirfieldOrthoEntry entry));
        Assert.Equal("airfield-carpiquet.jpg.bin", entry.FileName);
        Assert.Equal(2.0, entry.ResolutionMeters);

        (float minX, float minZ, float w, float h) = AirfieldOrthoPackCatalog.ComputeRect(in entry);
        Assert.Equal(512000.0f - 2048.0f, minX);
        Assert.Equal(-210000.0f - 2048.0f, minZ);
        Assert.Equal(4096.0f, w);
        Assert.Equal(4096.0f, h);
    }

    [Fact]
    public void ParseJson_RejectsInvalidEntriesAndHandlesEmptyManifest()
    {
        Assert.Equal(0, AirfieldOrthoPackCatalog.ParseJson("").Count);
        Assert.Equal(0, AirfieldOrthoPackCatalog.ParseJson("""{"airfields":[]}""").Count);

        const string invalid = """
        {
          "airfields": [
            { "id": "", "file": "bad.jpg.bin", "centerEast": 0, "centerNorth": 0, "extentMeters": 4096 },
            { "id": "zero-extent", "file": "z.jpg.bin", "centerEast": 0, "centerNorth": 0, "extentMeters": 0 },
            { "id": "neg-extent", "file": "n.jpg.bin", "centerEast": 0, "centerNorth": 0, "extentMeters": -100 },
            { "id": "missing-file", "centerEast": 0, "centerNorth": 0, "extentMeters": 4096 },
            { "id": "valid-one", "file": "v.jpg.bin", "centerEast": 1000, "centerNorth": -2000, "extentMeters": 2048 }
          ]
        }
        """;

        var catalog = AirfieldOrthoPackCatalog.ParseJson(invalid);
        Assert.Equal(1, catalog.Count);
        Assert.False(catalog.TryGet("zero-extent", out _));
        Assert.True(catalog.TryGet("valid-one", out AirfieldOrthoEntry valid));
        Assert.Equal(4.0, valid.ResolutionMeters);
    }
}
