using System;
using System.Buffers.Binary;
using System.IO;
using System.IO.Compression;
using System.Numerics;
using IronSkies.Game.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class ForestCanopyTests
{
    private const double EuropeHalfM = 2_000_000.0;

    [Fact]
    public void AbsentManifestOrMissingEastKeyStaysOff()
    {
        Assert.False(ForestCanopyManifest.Parse(null).HasEast);
        Assert.False(ForestCanopyManifest.Parse("").HasEast);
        Assert.False(ForestCanopyManifest.Parse("{}").HasEast);
        Assert.False(ForestCanopyManifest.Parse("not-json").HasEast);

        const string legacyJson = """
            {
              "format": 1,
              "canopyFile": "canopy.png.bin",
              "canopyRect": [-2000000.0, -2000000.0, 4000000.0, 4000000.0]
            }
            """;
        ForestCanopyManifest legacy = ForestCanopyManifest.Parse(legacyJson);
        Assert.Equal("canopy.png.bin", legacy.CanopyFile);
        Assert.False(legacy.HasEast);
        Assert.False(legacy.ShouldLoadEast(isGlobe: false));
        Assert.False(legacy.ShouldLoadEast(isGlobe: true));
    }

    [Fact]
    public void EastCanopyPageLoadsOnlyUnderGlobe()
    {
        const string extendedJson = """
            {
              "format": 1,
              "canopyFile": "canopy.png.bin",
              "canopyRect": [-2000000.0, -2000000.0, 4000000.0, 4000000.0],
              "canopyEastFile": "canopy_east.png.bin",
              "canopyEastRect": [2000000.0, -2000000.0, 2000000.0, 4000000.0]
            }
            """;
        ForestCanopyManifest manifest = ForestCanopyManifest.Parse(extendedJson);
        Assert.True(manifest.HasEast);
        Assert.False(manifest.ShouldLoadEast(isGlobe: false));
        Assert.True(manifest.ShouldLoadEast(isGlobe: true));
        Assert.Equal("canopy_east.png.bin", manifest.CanopyEastFile);
        Assert.Equal(new ForestCanopyRect(2_000_000, -2_000_000, 2_000_000, 4_000_000),
            manifest.CanopyEastRect);
    }

    [Fact]
    public void InvalidOrEmptyEastRectIsTreatedAsAbsent()
    {
        const string badJson = """
            {
              "canopyEastFile": "canopy_east.png.bin",
              "canopyEastRect": [2000000.0, -2000000.0, 0.0, 4000000.0]
            }
            """;
        ForestCanopyManifest manifest = ForestCanopyManifest.Parse(badJson);
        Assert.False(manifest.HasEast);
        Assert.Null(manifest.CanopyEastFile);
        Assert.Null(manifest.CanopyEastRect);
    }

    [Fact]
    public void PageSelectionHandlesWestEastSeamAndOutOfBounds()
    {
        const string extendedJson = """
            {
              "canopyFile": "canopy.png.bin",
              "canopyRect": [-2000000.0, -2000000.0, 4000000.0, 4000000.0],
              "canopyEastFile": "canopy_east.png.bin",
              "canopyEastRect": [2000000.0, -2000000.0, 2000000.0, 4000000.0]
            }
            """;
        ForestCanopyManifest manifest = ForestCanopyManifest.Parse(extendedJson);

        // Normandy (inside main square) -> page 0
        int page = manifest.SelectPage(0.0, 0.0, EuropeHalfM, isGlobe: true, out double u, out double v);
        Assert.Equal(0, page);
        Assert.Equal(0.5, u, 6);
        Assert.Equal(0.5, v, 6);

        // Seam at east = +2,000,000 m -> main right edge u=1.0; +1 m east -> east page u≈0
        Assert.Equal(0, manifest.SelectPage(2_000_000.0, 0.0, EuropeHalfM, isGlobe: true, out double uSeam, out _));
        Assert.Equal(1.0, uSeam, 6);
        Assert.Equal(1, manifest.SelectPage(2_000_001.0, 0.0, EuropeHalfM, isGlobe: true, out double uEastSeam, out double vEastSeam));
        Assert.InRange(uEastSeam, 0.0, 1e-5);
        Assert.Equal(0.5, vEastSeam, 6);

        // Kyiv outskirts (E=2,155,026, N=691,476) -> east page under globe, absent in flat
        Assert.Equal(-1, manifest.SelectPage(2_155_026.0, 691_476.0, EuropeHalfM, isGlobe: false, out _, out _));
        Assert.Equal(1, manifest.SelectPage(2_155_026.0, 691_476.0, EuropeHalfM, isGlobe: true, out double uKyiv, out double vKyiv));
        Assert.Equal((2_155_026.0 - 2_000_000.0) / 2_000_000.0, uKyiv, 6);
        Assert.Equal((2_000_000.0 - 691_476.0) / 4_000_000.0, vKyiv, 6);

        // Odessa (E=2,381,400, N=274,100) -> east page under globe
        Assert.Equal(1, manifest.SelectPage(2_381_400.0, 274_100.0, EuropeHalfM, isGlobe: true, out double uOdessa, out double vOdessa));
        Assert.Equal((2_381_400.0 - 2_000_000.0) / 2_000_000.0, uOdessa, 6);
        Assert.Equal((2_000_000.0 - 274_100.0) / 4_000_000.0, vOdessa, 6);

        // Beyond +4,000 km -> outside all pages (-1, no border clamping smear)
        Assert.Equal(-1, manifest.SelectPage(4_500_000.0, 0.0, EuropeHalfM, isGlobe: true, out _, out _));
    }

    [Fact]
    public void ShaderRectMatchesRenderOriginRebase()
    {
        var eastRect = new ForestCanopyRect(2_000_000.0, -2_000_000.0, 2_000_000.0, 4_000_000.0);
        // Render origin near Kyiv (E=2,156,000, N=692,000)
        (float rx, float ry, float rw, float rh) = eastRect.ToShaderRect(2_156_000.0, 692_000.0);
        // source_pos for Kyiv = (east - originE, -north + originN)
        double srcX = 2_155_026.0 - 2_156_000.0;
        double srcZ = -691_476.0 + 692_000.0;
        double shaderU = (srcX - rx) / rw;
        double shaderV = (srcZ - ry) / rh;
        Assert.True(eastRect.TrySampleUv(2_155_026.0, 691_476.0, out double expectedU, out double expectedV));
        Assert.Equal(expectedU, shaderU, 6);
        Assert.Equal(expectedV, shaderV, 6);
    }

    [Fact]
    public void ExtendedZone30TileAddressingHasNoCollisionsBeyondX125()
    {
        // Verify Kyiv (134,43), Odessa (148,17), eastern Ukraine (203,80) alongside west (-27,-90)
        Assert.Equal(134, ForestTileAddressing.TileIndex(2_155_026.0));
        Assert.Equal(43, ForestTileAddressing.TileIndex(691_476.0));
        Assert.Equal(148, ForestTileAddressing.TileIndex(2_381_400.0));
        Assert.Equal(17, ForestTileAddressing.TileIndex(274_100.0));
        Assert.Equal(203, ForestTileAddressing.TileIndex(3_263_000.0));

        var keys = new System.Collections.Generic.HashSet<int>();
        for (int y = -100; y <= 140; y++)
        {
            for (int x = -50; x <= 250; x++)
            {
                Assert.True(keys.Add(ForestTileAddressing.TileKey(x, y)));
                int slot = ForestTileAddressing.CanopySlot(x, y);
                Assert.InRange(slot, 0, 8);
            }
        }
    }

    [Fact]
    public void MidThinningKeepsExpectedDensityAndHasNoDiagonalPeriod()
    {
        const int side = 256;
        const int total = side * side;
        const int tileX = 114;
        const int tileY = 112; // Karelian Isthmus

        // Band 0: <= 2.7 km low level keeps 37.5 % (~1,465/km², matching near at 2 km).
        int keptNear = 0;
        // Band 1: 2.7-3.8 km keeps 25 % (within +-2 % relative).
        int keptMid = 0;
        // Band 2: > 3.8 km keeps 12.5 % (within +-2 % relative).
        int keptFar = 0;
        // High AGL (> 1.5 km): keeps 12.5 % even at <= 2.7 km.
        int keptHighAgl = 0;

        int[] diagSumBuckets = new int[8];
        int[] diagDiffBuckets = new int[8];
        bool[,] keptGrid = new bool[side, side];

        for (int cy = 0; cy < side; cy++)
        {
            for (int cx = 0; cx < side; cx++)
            {
                bool skipNear = ForestMidThinning.ShouldSkip(tileX, tileY, cx, cy, 2200.0, 500.0);
                bool skipMid = ForestMidThinning.ShouldSkip(tileX, tileY, cx, cy, 3200.0, 500.0);
                bool skipFar = ForestMidThinning.ShouldSkip(tileX, tileY, cx, cy, 4500.0, 500.0);
                bool skipHigh = ForestMidThinning.ShouldSkip(tileX, tileY, cx, cy, 2200.0, 1600.0);

                // Determinism check on every cell.
                Assert.Equal(skipFar, ForestMidThinning.ShouldSkip(tileX, tileY, cx, cy, 4500.0, 500.0));
                // Monotonic nesting: far (1/8) subset of mid (2/8) subset of near (3/8).
                if (!skipFar)
                {
                    Assert.False(skipMid);
                }

                if (!skipMid)
                {
                    Assert.False(skipNear);
                }

                if (!skipNear) keptNear++;
                if (!skipMid) keptMid++;
                if (!skipHigh) keptHighAgl++;
                if (!skipFar)
                {
                    keptFar++;
                    keptGrid[cy, cx] = true;
                    diagSumBuckets[(cx + cy) & 7]++;
                    diagDiffBuckets[(cx - cy) & 7]++;
                }
            }
        }

        double nearDensity = (double)keptNear / total;
        double midDensity = (double)keptMid / total;
        double farDensity = (double)keptFar / total;
        double highDensity = (double)keptHighAgl / total;
        Assert.InRange(nearDensity, 0.375 * 0.98, 0.375 * 1.02);
        Assert.InRange(midDensity, 0.25 * 0.98, 0.25 * 1.02);
        Assert.InRange(farDensity, 0.125 * 0.98, 0.125 * 1.02);
        Assert.InRange(highDensity, 0.125 * 0.98, 0.125 * 1.02);

        // No diagonal striping: all 8 residue classes of (cx + cy) mod 8 and (cx - cy) mod 8
        // must receive ~1/8 of kept cells (the old stride test put 100 % in bucket 0).
        double expectedPerBucket = keptFar / 8.0;
        for (int b = 0; b < 8; b++)
        {
            Assert.InRange(diagSumBuckets[b], expectedPerBucket * 0.88, expectedPerBucket * 1.12);
            Assert.InRange(diagDiffBuckets[b], expectedPerBucket * 0.88, expectedPerBucket * 1.12);
        }

        // Check diagonal autocorrelation along both (dx=+k, dy=-k) and (dx=+k, dy=+k) for k=1..8.
        double p = farDensity;
        double variance = p * (1.0 - p);
        for (int k = 1; k <= 8; k++)
        {
            double covAnti = 0.0;
            double covMain = 0.0;
            int nAnti = 0;
            int nMain = 0;
            for (int y = k; y < side; y++)
            {
                for (int x = 0; x < side - k; x++)
                {
                    double a = (keptGrid[y, x] ? 1.0 : 0.0) - p;
                    double b = (keptGrid[y - k, x + k] ? 1.0 : 0.0) - p;
                    covAnti += a * b;
                    nAnti++;
                }
            }

            for (int y = 0; y < side - k; y++)
            {
                for (int x = 0; x < side - k; x++)
                {
                    double a = (keptGrid[y, x] ? 1.0 : 0.0) - p;
                    double b = (keptGrid[y + k, x + k] ? 1.0 : 0.0) - p;
                    covMain += a * b;
                    nMain++;
                }
            }

            double rAnti = (covAnti / nAnti) / variance;
            double rMain = (covMain / nMain) / variance;
            Assert.InRange(rAnti, -0.03, 0.03);
            Assert.InRange(rMain, -0.03, 0.03);
        }
    }

    [Fact]
    public void SwampExtensionAbsentStaysOffAndPresentDecodesFlagsAndCells()
    {
        // Legacy tile buffer with no trailing SWP1 bytes: absent = off.
        byte[] legacy = new byte[] { 1, 2, 3, 4 };
        Assert.False(ForestSwampRules.TryReadSwampExtension(
            legacy, offset: 4, polygonCount: 3, expectedCellBytes: 2,
            out bool[] legacyFlags, out byte[] legacyCells));
        Assert.Empty(legacyFlags);
        Assert.Empty(legacyCells);

        // Buffer with valid trailing SWP1 block: 3 polygons (false, true, true) and 2 cell bytes.
        using var ms = new System.IO.MemoryStream();
        ms.Write(new byte[] { 0xAA, 0xBB }); // prefix simulating end of LeafCells
        int extOffset = (int)ms.Length;
        ms.Write("SWP1"u8);
        ms.Write(BitConverter.GetBytes(1));          // polyFlagsLen = 1
        ms.WriteByte(0b0110_0000);                   // poly 0=false, 1=true, 2=true
        ms.Write(BitConverter.GetBytes(2));          // cellLen = 2
        ms.Write(new byte[] { 0b1000_0001, 0b0010_0000 });
        byte[] buf = ms.ToArray();

        Assert.True(ForestSwampRules.TryReadSwampExtension(
            buf, extOffset, polygonCount: 3, expectedCellBytes: 2,
            out bool[] flags, out byte[] cells));
        Assert.Equal(new[] { false, true, true }, flags);
        Assert.Equal(new byte[] { 0b1000_0001, 0b0010_0000 }, cells);

        // Density thinning keeps ~50 % and mid swamp broadleaf omits beech/fir.
        int kept = 0;
        for (int i = 0; i < 4096; i++)
        {
            uint h = ForestMidThinning.CellHash(130, 50, i & 63, i >> 6, ForestSwampRules.DensitySalt);
            if (!ForestSwampRules.ShouldSkipForSwampDensity(h))
            {
                kept++;
            }

            int sp = ForestSwampRules.MidSwampSpecies(0, h);
            Assert.True(sp == 5 || sp == 1, $"broadleaf swamp should be birch(5) or oak(1), got {sp}");
        }

        Assert.InRange(kept / 4096.0, 0.46, 0.54);
    }

    [Fact]
    public void NearThinningClosesTopDownCanopyAndMatchesMidAtTwoKmHandover()
    {
        // Close range (<= 650 m): 100 % kept (~3,460 stems/km² for closed canopy from above).
        Assert.Equal(32u, ForestNearThinning.KeepBuckets(300.0));
        Assert.InRange(ForestNearThinning.StemsPerSquareKm(300.0), 3400.0, 3520.0);

        // Monotonic nesting: every outer ring is a strict subset of inner rings.
        for (uint h = 0; h < 32u; h++)
        {
            bool skipNear = ForestNearThinning.ShouldSkip(400.0, h);
            bool skipBand1 = ForestNearThinning.ShouldSkip(900.0, h);
            bool skipBand2 = ForestNearThinning.ShouldSkip(1300.0, h);
            bool skipHandover = ForestNearThinning.ShouldSkip(1900.0, h);
            Assert.False(skipNear);
            if (!skipHandover) Assert.False(skipBand2);
            if (!skipBand2) Assert.False(skipBand1);
        }

        // At 1.8-2.0 km handover, near stem density (~1,514/km²) matches mid (~1,465/km²) within 4 %.
        double nearAt2Km = ForestNearThinning.StemsPerSquareKm(1900.0);
        double midAt2Km = (1_000_000.0 / (16.0 * 16.0)) * (ForestMidThinning.KeepBuckets(1900.0, 400.0) / 8.0);
        Assert.InRange(nearAt2Km / midAt2Km, 0.96, 1.04);
    }

    [Fact]
    public void SwampExtensionZeroCopySpanMatchesLegacyOutput()
    {
        using var ms = new MemoryStream();
        ms.Write(new byte[] { 0x12, 0x34 });
        int extOffset = (int)ms.Length;
        ms.Write("SWP1"u8);
        ms.Write(BitConverter.GetBytes(2));
        ms.Write(new byte[] { 0b1010_0000, 0b0100_0000 }); // 10 polygons: 0, 2, 9 are swamp
        ms.Write(BitConverter.GetBytes(3));
        ms.Write(new byte[] { 0x81, 0x20, 0x04 });
        byte[] buf = ms.ToArray();

        Assert.True(ForestSwampRules.TryReadSwampExtension(
            buf, extOffset, polygonCount: 10, expectedCellBytes: 3,
            out bool[] legacyFlags, out byte[] legacyCells));
        Assert.True(ForestSwampRules.TryReadSwampExtension(
            buf.AsSpan(), extOffset, expectedCellBytes: 3,
            out ReadOnlySpan<byte> bitset, out ReadOnlySpan<byte> cellsSpan));

        Assert.Equal(legacyCells, cellsSpan.ToArray());
        for (int i = 0; i < legacyFlags.Length; i++)
        {
            Assert.Equal(legacyFlags[i], ForestSwampRules.IsPolygonSwamp(bitset, i));
        }

        Assert.False(ForestSwampRules.TryReadSwampExtension(
            buf.AsSpan(), offset: 0, expectedCellBytes: 3,
            out _, out _));
    }

    [Fact]
    public void FlatForestTileDecodeAndCanopyRasterizationAreDeterministic()
    {
        byte[] compressed = BuildSyntheticIsf1Tile(includeSwamp: true);
        ForestTile? tileA = ForestTileCodec.DecodeFromCompressedBytes(12, -4, compressed);
        Assert.NotNull(tileA);
        Assert.Equal(12, tileA!.X);
        Assert.Equal(-4, tileA.Y);
        Assert.Equal(2, tileA.Polygons.Length);
        Assert.Equal(4, tileA.RingStarts.Length); // 2 rings (outer+hole) + 1 ring + sentinel

        // Polygon 0: upland broadleaf [100, 0, 0, 0, 0, 0] with outer square [160..480] and hole [240..320].
        ForestPolygon upland = tileA.Polygons[0];
        Assert.False(upland.IsSwamp);
        Assert.Equal(0, upland.Leaf);
        Assert.Equal(100, upland.WeightAt(0));
        Assert.Equal(0, upland.WeightAt(2));
        Assert.Equal(160f, upland.MinX);
        Assert.Equal(480f, upland.MaxX);
        Assert.True(ForestTileCodec.PointInPolygon(tileA, in upland, 200.0, 200.0));
        Assert.False(ForestTileCodec.PointInPolygon(tileA, in upland, 280.0, 280.0)); // inside hole
        Assert.Equal(0, ForestTileCodec.PickSpecies(in upland, 42u));

        // Polygon 1: swamp conifer [0, 0, 80, 20, 0, 0] overlapping upland in [320..640].
        ForestPolygon swamp = tileA.Polygons[1];
        Assert.True(swamp.IsSwamp);
        Assert.Equal(1, swamp.Leaf);
        Assert.Equal(80, swamp.WeightAt(2));
        Assert.Equal(20, swamp.WeightAt(3));
        Assert.True(tileA.IsSwampCell(0));
        Assert.False(tileA.IsSwampCell(1));

        // File decode matches memory decode bit-identically.
        string tempPath = Path.Combine(Path.GetTempPath(), $"forest_test_{Guid.NewGuid():N}.bin.gz");
        try
        {
            File.WriteAllBytes(tempPath, compressed);
            ForestTile? fromFile = ForestTileCodec.DecodeFromFile(12, -4, tempPath);
            Assert.NotNull(fromFile);
            Assert.Equal(tileA.Bytes, fromFile!.Bytes);
            Assert.Equal(tileA.Polygons.Length, fromFile.Polygons.Length);
            Assert.Equal(tileA.Points, fromFile.Points);
            Assert.Equal(tileA.RingStarts, fromFile.RingStarts);
            Assert.Equal(tileA.UplandCanopyHeights, fromFile.UplandCanopyHeights);
            Assert.Equal(tileA.SwampCanopyHeights, fromFile.SwampCanopyHeights);

            byte[] freshOut = ForestTileCodec.RasterizeCanopy(tileA);
            byte[] fileOut = ForestTileCodec.RasterizeCanopy(fromFile);
            Assert.Equal(freshOut, fileOut);

            // Verify upland precedence (weight 2 => R=255) over swamp (weight 1 => R=128),
            // and hole exclusion (R=0) at texel (17, 17) -> [272..288].
            int uplandPx = (12 * ForestTile.CanopyPixels + 12) * 2; // (192..208, 192..208) inside upland only
            int holePx = (17 * ForestTile.CanopyPixels + 17) * 2;   // (272..288, 272..288) inside hole
            int swampPx = (35 * ForestTile.CanopyPixels + 35) * 2;  // (560..576, 560..576) inside swamp only
            Assert.Equal(255, freshOut[uplandPx]);
            Assert.Equal(0, freshOut[uplandPx + 1]); // 100% broadleaf -> 0 conifer ratio
            Assert.Equal(0, freshOut[holePx]);
            Assert.Equal(128, freshOut[swampPx]);
            Assert.Equal(127, freshOut[swampPx + 1]); // weight=1 -> (254*1 + 4)/8? sample=255 => 254*1=254 => (254+4)/8=32? Wait: 4 subsamples * 254 * 1 / 8 = 127!
        }
        finally
        {
            if (File.Exists(tempPath))
            {
                File.Delete(tempPath);
            }
        }
    }

    [Fact]
    public void ForestCanopyScratchReuseProducesBitIdenticalOutputAndReleasesCleanly()
    {
        byte[] tileACompressed = BuildSyntheticIsf1Tile(includeSwamp: true);
        byte[] tileBCompressed = BuildSyntheticIsf1Tile(includeSwamp: false);
        ForestTile tileA = ForestTileCodec.DecodeFromCompressedBytes(1, 2, tileACompressed)!;
        ForestTile tileB = ForestTileCodec.DecodeFromCompressedBytes(3, 4, tileBCompressed)!;

        byte[] expectedA = ForestTileCodec.RasterizeCanopy(tileA).ToArray();
        byte[] expectedB = ForestTileCodec.RasterizeCanopy(tileB).ToArray();

        var pooled = new ForestCanopyScratch();
        byte[] firstA = ForestTileCodec.RasterizeCanopy(tileA, pooled);
        Assert.Equal(expectedA, firstA);

        byte[] secondB = ForestTileCodec.RasterizeCanopy(tileB, pooled);
        Assert.Equal(expectedB, secondB);

        // Re-rasterizing tileA with the exact same pooled scratch must be bit-identical
        // with zero stale pixels or crossings from tileB.
        byte[] thirdA = ForestTileCodec.RasterizeCanopy(tileA, pooled);
        Assert.Equal(expectedA, thirdA);

        pooled.Release();
        Assert.Null(pooled.Samples);
        Assert.Null(pooled.Weights);
        Assert.Null(pooled.Crossings);
        Assert.Null(pooled.Output);
    }

    private static byte[] BuildSyntheticIsf1Tile(bool includeSwamp)
    {
        using var raw = new MemoryStream();
        using var bw = new BinaryWriter(raw);
        bw.Write("ISF1"u8);
        bw.Write(includeSwamp ? 2 : 1);

        // Polygon 0: upland broadleaf with outer square [160,160..480,480] and hole [240,240..320,320].
        bw.Write(1001u);
        bw.Write((byte)0); // broadleaf
        bw.Write(new byte[] { 100, 0, 0, 0, 0, 0 });
        bw.Write((ushort)2); // 2 rings
        bw.Write((byte)0); // outer
        bw.Write((ushort)4);
        WriteRect(bw, 160, 160, 480, 480);
        bw.Write((byte)1); // hole
        bw.Write((ushort)4);
        WriteRect(bw, 240, 240, 320, 320);

        if (includeSwamp)
        {
            // Polygon 1: swamp conifer [320,320..640,640]
            bw.Write(1002u);
            bw.Write((byte)1); // conifer
            bw.Write(new byte[] { 0, 0, 80, 20, 0, 0 });
            bw.Write((ushort)1);
            bw.Write((byte)0);
            bw.Write((ushort)4);
            WriteRect(bw, 320, 320, 640, 640);
        }

        // MaskWidth, MaskHeight, Coverage, LeafCells (16x16 minimal grid -> 32 bytes coverage, 64 bytes leaf)
        bw.Write(16);
        bw.Write(16);
        bw.Write(32);
        bw.Write(new byte[32]);
        bw.Write(64);
        bw.Write(new byte[64]);

        if (includeSwamp)
        {
            bw.Write("SWP1"u8);
            bw.Write(1);
            bw.Write((byte)0b0100_0000); // polygon 1 is swamp
            bw.Write(32);
            var swampCells = new byte[32];
            swampCells[0] = 0b1000_0000;
            bw.Write(swampCells);
        }

        bw.Flush();
        using var gzOut = new MemoryStream();
        using (var gzip = new GZipStream(gzOut, CompressionLevel.Fastest, leaveOpen: true))
        {
            byte[] payload = raw.ToArray();
            gzip.Write(payload, 0, payload.Length);
        }

        return gzOut.ToArray();
    }

    [Fact]
    public void PolygonEdgeIndex_MatchesBruteForcePointInPolygonAcrossConcaveMultiRingPolygon()
    {
        using var raw = new MemoryStream();
        using var bw = new BinaryWriter(raw, System.Text.Encoding.UTF8, leaveOpen: true);
        bw.Write("ISF1"u8);
        bw.Write(1); // 1 polygon
        bw.Write(42);
        bw.Write((byte)2);
        bw.Write(new byte[] { 50, 50, 0, 0, 0, 0 });
        bw.Write((ushort)2); // outer concave ring + inner hole ring

        // Outer scalloped polygon with 400 vertices (well above MinPolygonVerticesForIndex = 128)
        const int outerVerts = 400;
        bw.Write((byte)0);
        bw.Write((ushort)outerVerts);
        for (int i = 0; i < outerVerts; i++)
        {
            double angle = 2.0 * System.Math.PI * i / outerVerts;
            double r = 3000.0 + 1100.0 * System.Math.Sin(7.0 * angle) + 350.0 * System.Math.Cos(19.0 * angle);
            short x = (short)System.Math.Round(6000.0 + r * System.Math.Cos(angle));
            short y = (short)System.Math.Round(7000.0 + r * System.Math.Sin(angle));
            bw.Write(x);
            bw.Write(y);
        }

        // Inner concave hole with 180 vertices
        const int holeVerts = 180;
        bw.Write((byte)1);
        bw.Write((ushort)holeVerts);
        for (int i = 0; i < holeVerts; i++)
        {
            double angle = 2.0 * System.Math.PI * i / holeVerts;
            double r = 900.0 + 280.0 * System.Math.Cos(5.0 * angle);
            short x = (short)System.Math.Round(6000.0 + r * System.Math.Cos(angle));
            short y = (short)System.Math.Round(7000.0 + r * System.Math.Sin(angle));
            bw.Write(x);
            bw.Write(y);
        }

        // MaskWidth, MaskHeight, Coverage, LeafCells (16x16 minimal)
        bw.Write(16);
        bw.Write(16);
        bw.Write(32);
        bw.Write(new byte[32]);
        bw.Write(64);
        bw.Write(new byte[64]);
        bw.Flush();

        using var gzOut = new MemoryStream();
        using (var gzip = new GZipStream(gzOut, CompressionLevel.Fastest, leaveOpen: true))
        {
            byte[] payload = raw.ToArray();
            gzip.Write(payload, 0, payload.Length);
        }

        ForestTile? tile = ForestTileCodec.DecodeFromCompressedBytes(90, 13, gzOut.ToArray());
        Assert.NotNull(tile);
        Assert.Single(tile!.Polygons);
        // Lazy construction: decode leaves EdgeIndices empty until near-tree placement requests it.
        Assert.Empty(tile.EdgeIndices);
        ForestTileCodec.EnsureEdgeIndices(tile);
        ref readonly ForestPolygon poly = ref tile.Polygons[0];
        Assert.True(poly.EdgeIndexOneBased > 0);
        Assert.Single(tile.EdgeIndices);

        // Verify 5,000 pseudo-random points + explicit band/vertex boundaries + outside AABB
        var rng = new Random(194408);
        int insideCount = 0;
        for (int s = 0; s < 5000; s++)
        {
            double x = 1000.0 + rng.NextDouble() * 10000.0;
            double y = 2000.0 + rng.NextDouble() * 10000.0;
            bool expected = ForestTileCodec.PointInPolygonBruteForce(tile, in poly, x, y);
            bool actual = ForestTileCodec.PointInPolygon(tile, in poly, x, y);
            Assert.Equal(expected, actual);
            if (actual)
            {
                insideCount++;
            }
        }

        Assert.InRange(insideCount, 500, 4000);
        // Center is inside the hole -> false
        Assert.False(ForestTileCodec.PointInPolygon(tile, in poly, 6000.0, 7000.0));
        // Ring midpoint -> true
        Assert.True(ForestTileCodec.PointInPolygon(tile, in poly, 8000.0, 7000.0));
        // Outside AABB -> false
        Assert.False(ForestTileCodec.PointInPolygon(tile, in poly, poly.MinX - 1.0, 7000.0));
        Assert.False(ForestTileCodec.PointInPolygon(tile, in poly, 6000.0, poly.MaxY + 1.0));
    }

    private static void WriteRect(BinaryWriter bw, short x0, short y0, short x1, short y1)
    {
        bw.Write(x0); bw.Write(y0);
        bw.Write(x1); bw.Write(y0);
        bw.Write(x1); bw.Write(y1);
        bw.Write(x0); bw.Write(y1);
    }
}
