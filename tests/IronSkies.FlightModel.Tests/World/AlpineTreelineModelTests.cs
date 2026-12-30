using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests.World;

public sealed class AlpineTreelineModelTests
{
    [Theory]
    [InlineData(20.155, 49.130, AlpineRangeId.HighTatras, 1550.0, 1800.0)]
    [InlineData(11.392, 47.272, AlpineRangeId.NorthernCalcareousAlps, 1800.0, 2050.0)]
    [InlineData( 7.732, 46.012, AlpineRangeId.WesternAlpsGranite, 1980.0, 2180.0)]
    [InlineData(11.765, 46.555, AlpineRangeId.Dolomites, 2000.0, 2180.0)]
    [InlineData(-0.006, 42.738, AlpineRangeId.Pyrenees, 2050.0, 2220.0)]
    [InlineData(24.730, 45.600, AlpineRangeId.CarpathiansFagaras, 1700.0, 1950.0)]
    [InlineData(-5.070, 56.670, AlpineRangeId.ScottishHighlands, 400.0, 450.0)]
    [InlineData(19.030, 43.130, AlpineRangeId.DinaricBalkanKarst, 1750.0, 1950.0)]
    public void ResolveProfile_MatchesCalibratedRangeTimberlinesAndKrummholzCeilings(
        double lonDeg, double latDeg, AlpineRangeId expectedRange,
        double expectedTimberline, double expectedKrummholzCeiling)
    {
        AlpineTreelineProfile profile = AlpineTreelineModel.ResolveProfile(lonDeg, latDeg);
        Assert.Equal(expectedRange, profile.Range);
        Assert.InRange(profile.TimberlineMeters, expectedTimberline - 15.0, expectedTimberline + 15.0);
        Assert.InRange(profile.KrummholzCeilingMeters, expectedKrummholzCeiling - 15.0, expectedKrummholzCeiling + 15.0);
        Assert.False(profile.OasisOnlyValleyForest);
    }

    [Fact]
    public void ResolveProfile_NorwayTapersFromInland850mToOuterFjordCoast350m()
    {
        AlpineTreelineProfile outerCoast = AlpineTreelineModel.ResolveProfile(6.210, 58.976); // Lysefjord
        AlpineTreelineProfile trollveggen = AlpineTreelineModel.ResolveProfile(7.775, 62.508); // Romsdalen outer coast
        AlpineTreelineProfile inlandScandes = AlpineTreelineModel.ResolveProfile(11.20, 61.50); // Inland eastern Norway

        Assert.Equal(AlpineRangeId.NorwegianFjordsScandes, outerCoast.Range);
        Assert.Equal(AlpineRangeId.NorwegianFjordsScandes, trollveggen.Range);
        Assert.Equal(AlpineRangeId.NorwegianFjordsScandes, inlandScandes.Range);
        Assert.InRange(outerCoast.TimberlineMeters, 340.0, 460.0);
        Assert.InRange(trollveggen.TimberlineMeters, 320.0, 420.0);
        Assert.InRange(inlandScandes.TimberlineMeters, 800.0, 860.0);
        Assert.True(inlandScandes.TimberlineMeters > outerCoast.TimberlineMeters + 350.0);
    }

    [Fact]
    public void ResolveProfile_HighAtlasRestrictsTreesToFlatValleyOases()
    {
        AlpineTreelineProfile atlas = AlpineTreelineModel.ResolveProfile(-7.91, 31.06);
        Assert.Equal(AlpineRangeId.HighAtlas, atlas.Range);
        Assert.True(atlas.OasisOnlyValleyForest);
        Assert.Equal(0.0, atlas.TimberlineMeters);

        // Flat valley bottom oasis allowed; sloped mountain flanks & high elevations culled.
        int flatKept = 0;
        for (uint h = 0; h < 64; h++)
        {
            if (AlpineTreelineModel.Evaluate(in atlas, 1100.0, 0.04, h * 97u + 3u).Keep)
            {
                flatKept++;
            }

            Assert.False(AlpineTreelineModel.Evaluate(in atlas, 1100.0, 0.25, h * 97u + 3u).Keep);
            Assert.False(AlpineTreelineModel.Evaluate(in atlas, 2400.0, 0.02, h * 97u + 3u).Keep);
        }

        Assert.True(flatKept > 32);
    }

    [Fact]
    public void FallbackTimberline_TapersSmoothlyFrom44NTo65N()
    {
        double south = AlpineTreelineModel.FallbackTimberlineMeters(44.0);
        double mid = AlpineTreelineModel.FallbackTimberlineMeters(54.5);
        double north = AlpineTreelineModel.FallbackTimberlineMeters(65.0);

        Assert.Equal(2150.0, south, 3);
        Assert.InRange(mid, 1300.0, 1450.0);
        Assert.Equal(600.0, north, 3);
    }

    [Fact]
    public void HardSlopeCulling_FullAt32Deg_TapersAcross32To42_ZeroAbove42Deg()
    {
        // High Tatras well below timberline (900 m) to isolate slope culling.
        AlpineTreelineProfile tatras = AlpineTreelineModel.ResolveProfile(20.155, 49.130);

        int keptFlat = 0;
        int keptMid = 0;
        int keptSheer = 0;
        for (uint i = 0; i < 200; i++)
        {
            uint hash = i * 2654435761u + 17u;
            AlpineTreeEvaluation flat = AlpineTreelineModel.Evaluate(in tatras, 900.0, 0.45, hash);
            AlpineTreeEvaluation mid = AlpineTreelineModel.Evaluate(in tatras, 900.0, 0.60, hash);
            AlpineTreeEvaluation sheer = AlpineTreelineModel.Evaluate(in tatras, 900.0, 0.68, hash);
            AlpineTreeEvaluation cliff65 = AlpineTreelineModel.Evaluate(in tatras, 900.0, 0.906, hash);

            if (flat.Keep) keptFlat++;
            if (mid.Keep) keptMid++;
            if (sheer.Keep) keptSheer++;
            Assert.False(cliff65.Keep);
            Assert.Equal(1.0, flat.DensityFactor, 5);
        }

        Assert.Equal(200, keptFlat);
        Assert.InRange(keptMid, 20, 100);
        Assert.Equal(0, keptSheer);
    }

    [Fact]
    public void KrummholzBelt_TapersHeightToDwarfPineAndCullsAboveCeiling()
    {
        AlpineTreelineProfile tatras = AlpineTreelineModel.ResolveProfile(20.155, 49.130);

        AlpineTreeEvaluation valley = AlpineTreelineModel.Evaluate(in tatras, 1100.0, 0.15, 42u);
        AlpineTreeEvaluation midKrumm = AlpineTreelineModel.Evaluate(in tatras, 1680.0, 0.15, 42u);
        AlpineTreeEvaluation topKrumm = AlpineTreelineModel.Evaluate(in tatras, 1790.0, 0.15, 42u);
        AlpineTreeEvaluation above = AlpineTreelineModel.Evaluate(in tatras, 1810.0, 0.15, 42u);

        Assert.True(valley.Keep);
        Assert.Equal(1.0, valley.HeightScale, 5);
        Assert.InRange(midKrumm.HeightScale, 0.25, 0.72);
        Assert.InRange(topKrumm.HeightScale, AlpineTreelineModel.MinKrummholzHeightScale, 0.22);
        Assert.True(topKrumm.WidthScale > topKrumm.HeightScale * 2.0);
        Assert.True(midKrumm.ConiferBias > 0.7);
        Assert.False(above.Keep);

        // Verify Scotland Glencoe summit (950 m) has zero trees.
        AlpineTreelineProfile glencoe = AlpineTreelineModel.ResolveProfile(-5.070, 56.670);
        Assert.False(AlpineTreelineModel.Evaluate(in glencoe, 500.0, 0.10, 7u).Keep);
        Assert.False(AlpineTreelineModel.Evaluate(in glencoe, 950.0, 0.20, 7u).Keep);
        Assert.True(AlpineTreelineModel.Evaluate(in glencoe, 180.0, 0.15, 7u).Keep);
    }

    [Fact]
    public void ResolveAlpineSpecies_BiasesKrummholzTowardDwarfPineConifers()
    {
        int coniferCount = 0;
        for (uint i = 0; i < 100; i++)
        {
            int sp = AlpineTreelineModel.ResolveAlpineSpecies(
                ForestSpeciesCatalog.Beech,
                coniferBias: 0.95,
                krummholzFactor: 0.75,
                AlpineRangeId.HighTatras,
                i * 7919u + 13u);
            if (ForestSpeciesCatalog.IsConifer(sp))
            {
                coniferCount++;
            }
        }

        Assert.Equal(100, coniferCount);
    }

    [Fact]
    public void ComputeSinSlopeFrom3Tap_MatchesAnalyticalSlope()
    {
        // 45-degree eastward ramp: rise 25 m over 25 m -> sin(45°) = sqrt(2)/2 ≈ 0.707107.
        double sin45 = AlpineTreelineModel.ComputeSinSlopeFrom3Tap(1000.0, 1025.0, 1000.0, 25.0);
        Assert.InRange(sin45, 0.707, 0.708);
        Assert.Equal(0.0, AlpineTreelineModel.ComputeSinSlopeFrom3Tap(1000.0, 1000.0, 1000.0, 25.0), 9);
    }

    [Fact]
    public void EvaluateAndResolveProfile_ZeroHeapAllocations()
    {
        AlpineTreelineProfile profile = AlpineTreelineModel.ResolveProfile(20.155, 49.130);
        int sink = 0;

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 1024; i++)
            {
                double lon = -5.0 + (i & 31) * 0.9;
                double lat = 42.0 + ((i >> 5) & 31) * 0.6;
                AlpineTreelineProfile p = AlpineTreelineModel.ResolveProfile(lon, lat);
                double sinSlope = AlpineTreelineModel.ComputeSinSlopeFrom3Tap(
                    1500.0, 1500.0 + (i & 15) * 1.5, 1500.0 + ((i >> 4) & 15) * 1.2, 25.0);
                AlpineTreeEvaluation eval = AlpineTreelineModel.Evaluate(in p, 1200.0 + (i & 511) * 2.0, sinSlope, (uint)i);
                int sp = AlpineTreelineModel.ResolveAlpineSpecies(
                    ForestSpeciesCatalog.Beech, eval.ConiferBias, eval.KrummholzFactor, eval.Range, (uint)i);
                if (eval.Keep) sink += sp;
            }
        });

        Assert.Equal(0L, allocated);
        Assert.True(sink >= 0);
        Assert.Equal(AlpineRangeId.HighTatras, profile.Range);
    }
}
