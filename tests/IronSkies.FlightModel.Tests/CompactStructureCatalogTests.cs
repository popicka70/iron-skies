using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public class CompactStructureCatalogTests
{
    [Fact]
    public void EmptyCatalogReturnsNoKeysOrEntries()
    {
        CompactStructureCatalog empty = new CompactStructureCatalog.Builder(isBlock: false).Build();

        Assert.Equal(0, empty.KeyCount);
        Assert.Equal(0, empty.EntryCount);
        Assert.Equal(0, empty.SharedKeyCount);
        Assert.Equal(0, empty.CustomFileCount);
        Assert.False(empty.ContainsKey(123L));
        Assert.False(empty.TryGetEntries(123L, out _));
    }

    [Fact]
    public void StandardFilenamesReconstructDeterministicallyWithZeroCustomStrings()
    {
        var cells = new CompactStructureCatalog.Builder(isBlock: false);
        cells.Add(100L, -12, 34, 2, "cells/c_-12_34.bin");
        cells.Add(50L, 0, -5, 1, "cells/c_0_-5.bin");
        CompactStructureCatalog cellCatalog = cells.Build();

        Assert.Equal(2, cellCatalog.KeyCount);
        Assert.Equal(2, cellCatalog.EntryCount);
        Assert.Equal(0, cellCatalog.SharedKeyCount);
        Assert.Equal(0, cellCatalog.CustomFileCount);
        Assert.True(cellCatalog.ContainsKey(100L));
        Assert.True(cellCatalog.TryGetEntries(100L, out ReadOnlySpan<CompactStructureCatalog.EntryRef> cellEntries));
        Assert.Equal(1, cellEntries.Length);
        Assert.Equal("cells/c_-12_34.bin", cellCatalog.ResolveRelativePath(in cellEntries[0], isBlock: false));

        var blocks = new CompactStructureCatalog.Builder(isBlock: true);
        blocks.Add(77L, 214, -25, 0, "blocks/b_214_-25.bin");
        CompactStructureCatalog blockCatalog = blocks.Build();

        Assert.Equal(0, blockCatalog.CustomFileCount);
        Assert.True(blockCatalog.TryGetEntries(77L, out ReadOnlySpan<CompactStructureCatalog.EntryRef> blockEntries));
        Assert.Equal("blocks/b_214_-25.bin", blockCatalog.ResolveRelativePath(in blockEntries[0], isBlock: true));
    }

    [Fact]
    public void NonStandardFilenamesPreserveVerbatimPath()
    {
        var builder = new CompactStructureCatalog.Builder(isBlock: false);
        builder.Add(10L, 1, 2, 0, "cells/c_01_02.bin");
        builder.Add(20L, 3, 4, 1, "custom/override.bin");
        CompactStructureCatalog catalog = builder.Build();

        Assert.Equal(2, catalog.CustomFileCount);
        Assert.True(catalog.TryGetEntries(10L, out ReadOnlySpan<CompactStructureCatalog.EntryRef> e1));
        Assert.Equal("cells/c_01_02.bin", catalog.ResolveRelativePath(in e1[0], isBlock: false));
        Assert.True(catalog.TryGetEntries(20L, out ReadOnlySpan<CompactStructureCatalog.EntryRef> e2));
        Assert.Equal("custom/override.bin", catalog.ResolveRelativePath(in e2[0], isBlock: false));
    }

    [Fact]
    public void SharedKeysPreserveRegionInsertionOrderAndCountSharedKeys()
    {
        var builder = new CompactStructureCatalog.Builder(isBlock: false);
        builder.Add(200L, 5, 6, 4, "cells/c_5_6.bin");
        builder.Add(100L, 1, 2, 0, "cells/c_1_2.bin");
        builder.Add(200L, 5, 6, 9, "cells/c_5_6.bin");
        builder.Add(300L, 7, 8, 2, "cells/c_7_8.bin");
        builder.Add(200L, 5, 6, 1, "cells/c_5_6.bin");
        CompactStructureCatalog catalog = builder.Build();

        Assert.Equal(3, catalog.KeyCount);
        Assert.Equal(5, catalog.EntryCount);
        Assert.Equal(1, catalog.SharedKeyCount);
        Assert.False(catalog.ContainsKey(999L));

        Assert.True(catalog.TryGetEntries(200L, out ReadOnlySpan<CompactStructureCatalog.EntryRef> shared));
        Assert.Equal(3, shared.Length);
        Assert.Equal(4, shared[0].RegionIndex);
        Assert.Equal(9, shared[1].RegionIndex);
        Assert.Equal(1, shared[2].RegionIndex);

        int visitedShared = 0;
        catalog.ForEachSharedKey((key, entries) =>
        {
            visitedShared++;
            Assert.Equal(200L, key);
            Assert.Equal(3, entries.Length);
        });
        Assert.Equal(1, visitedShared);
    }
}
