using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Catalog merge used by the renderer and the obstacle field (spec 0010 P7
/// follow-up): two regions may list the same 2 km cell / 8 km block key with
/// disjoint contents, so grouping must keep both entries in registry order.
/// </summary>
public class StructureBundleCatalogTests
{
    [Fact]
    public void SameKeyKeepsBothEntriesInOrder()
    {
        var entries = new List<KeyValuePair<long, string>>
        {
            new(10L, "region-a"),
            new(20L, "region-c"),
            new(10L, "region-b"),
        };

        Dictionary<long, List<string>> catalog = StructureBundleCatalog.Group(entries);

        Assert.Equal(2, catalog.Count);
        Assert.Equal(new[] { "region-a", "region-b" }, catalog[10L]);
        Assert.Equal(new[] { "region-c" }, catalog[20L]);
        Assert.Equal(1, StructureBundleCatalog.SharedKeys(catalog));
    }

    [Fact]
    public void InteriorKeysCostOneEntry()
    {
        var entries = new List<KeyValuePair<long, int>>
        {
            new(1L, 100),
            new(2L, 200),
        };

        Dictionary<long, List<int>> catalog = StructureBundleCatalog.Group(entries);

        Assert.Equal(0, StructureBundleCatalog.SharedKeys(catalog));
        Assert.All(catalog.Values, list => Assert.Single(list));
    }
}
