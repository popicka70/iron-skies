using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests.World;

public sealed class AlpineOutcropModelTests
{
    [Fact]
    public void FlatLowlandFastSkip_RejectsLondonAndNormandyCells()
    {
        ref readonly AlpineLithologyPalette fallback = ref AlpineOutcropModel.GetPalette(AlpineRangeId.EuropeanFallback);
        // Flat London/Normandy 144 m cell (~25 m MSL, 4 m relief).
        Assert.False(AlpineOutcropModel.CanCellContainOutcrops(in fallback, 22.0, 25.0, 24.0, 26.0, 24.5));
        // Rolling English hills (180 m MSL, 25 m relief) still well below alpine crag floor.
        Assert.False(AlpineOutcropModel.CanCellContainOutcrops(in fallback, 165.0, 190.0, 170.0, 185.0, 178.0));

        // High Tatras rocky wall (1900 m MSL, 85 m relief) passes!
        ref readonly AlpineLithologyPalette tatras = ref AlpineOutcropModel.GetPalette(AlpineRangeId.HighTatras);
        Assert.True(AlpineOutcropModel.CanCellContainOutcrops(in tatras, 1860.0, 1945.0, 1880.0, 1920.0, 1905.0));

        // Scottish Highlands Glencoe flank (450 m MSL, 52 m relief) passes!
        ref readonly AlpineLithologyPalette scotland = ref AlpineOutcropModel.GetPalette(AlpineRangeId.ScottishHighlands);
        Assert.True(AlpineOutcropModel.CanCellContainOutcrops(in scotland, 410.0, 462.0, 420.0, 455.0, 440.0));
    }

    [Fact]
    public void EvaluateCandidate_SelectsExpectedArchetypesByGeomorphologyAndRange()
    {
        // 1. Sharp convex summit crest in High Tatras -> RidgeTooth
        AlpineTreelineProfile tatras = AlpineTreelineModel.ResolveProfile(20.155, 49.130);
        ref readonly AlpineLithologyPalette tatrasPal = ref AlpineOutcropModel.GetPalette(tatras.Range);
        AlpineOutcropCandidate tooth = AlpineOutcropModel.EvaluateCandidate(
            in tatras, in tatrasPal, elevMeters: 2350.0, sinSlope: 0.42, laplacianMeters: 6.5, cellMaxSlopeSin: 0.65, hash: 0x101u);
        Assert.True(tooth.Valid);
        Assert.Equal(AlpineOutcropArchetype.RidgeTooth, tooth.Archetype);
        Assert.InRange(tooth.ScaleY, 10.0, 21.0);

        // 2. Sheer cliff in High Tatras (granodiorite, StrataPreference=0) -> CliffButtress (15–30 m, 55% embedded)
        AlpineOutcropCandidate buttress = AlpineOutcropModel.EvaluateCandidate(
            in tatras, in tatrasPal, elevMeters: 2050.0, sinSlope: 0.72, laplacianMeters: 0.2, cellMaxSlopeSin: 0.75, hash: 0x202u);
        Assert.True(buttress.Valid);
        Assert.Equal(AlpineOutcropArchetype.CliffButtress, buttress.Archetype);
        Assert.InRange(buttress.ScaleY, 14.0, 32.0);
        Assert.True(buttress.EmbedInwardMeters > 3.5);

        // Sub-treeline forested slope rejects outcrops (no white rocks inside green valley forest).
        AlpineOutcropCandidate forestedSlope = AlpineOutcropModel.EvaluateCandidate(
            in tatras, in tatrasPal, elevMeters: 1300.0, sinSlope: 0.56, laplacianMeters: 0.0, cellMaxSlopeSin: 0.58, hash: 0x202u, clusterDensity: 0.85, inForest: true);
        Assert.False(forestedSlope.Valid);

        // 3. Sheer calcareous cliff in Dolomites (StrataPreference=0.88) -> heavily favors StratifiedLedge
        AlpineTreelineProfile dolomites = AlpineTreelineModel.ResolveProfile(11.765, 46.555);
        ref readonly AlpineLithologyPalette doloPal = ref AlpineOutcropModel.GetPalette(dolomites.Range);
        int stratifiedCount = 0;
        for (uint h = 0; h < 100; h++)
        {
            AlpineOutcropCandidate c = AlpineOutcropModel.EvaluateCandidate(
                in dolomites, in doloPal, elevMeters: 2400.0, sinSlope: 0.76, laplacianMeters: 0.0, cellMaxSlopeSin: 0.80, hash: h * 2654435761u + 5u);
            Assert.True(c.Valid);
            if (c.Archetype == AlpineOutcropArchetype.StratifiedLedge) stratifiedCount++;
        }
        Assert.InRange(stratifiedCount, 75, 98);
        Assert.True(doloPal.PrimaryLinearR > tatrasPal.PrimaryLinearR);

        // 4. Concave cliff-base scree apron (26 deg, sin=0.44) -> TalusBoulder (1.5–4.5 m)
        AlpineOutcropCandidate boulder = AlpineOutcropModel.EvaluateCandidate(
            in tatras, in tatrasPal, elevMeters: 1750.0, sinSlope: 0.44, laplacianMeters: -2.4, cellMaxSlopeSin: 0.62, hash: 0x303u);
        Assert.True(boulder.Valid);
        Assert.Equal(AlpineOutcropArchetype.TalusBoulder, boulder.Archetype);
        Assert.InRange(boulder.ScaleX, 1.2, 6.2);
        Assert.True(boulder.AlbedoLinearR > tatrasPal.PrimaryLinearR * 1.2); // paler scree vs dark rock!

        // 5. Scottish Highlands: gentle grassy 25° flank rejected; steep rocky 36° flank -> MoorCrag
        AlpineTreelineProfile scotland = AlpineTreelineModel.ResolveProfile(-5.070, 56.670);
        ref readonly AlpineLithologyPalette scotPal = ref AlpineOutcropModel.GetPalette(scotland.Range);
        Assert.False(AlpineOutcropModel.EvaluateCandidate(
            in scotland, in scotPal, elevMeters: 620.0, sinSlope: 0.42, laplacianMeters: 0.2, cellMaxSlopeSin: 0.44, hash: 0x55u).Valid);
        int moorCount = 0;
        for (uint h = 0; h < 100; h++)
        {
            AlpineOutcropCandidate c = AlpineOutcropModel.EvaluateCandidate(
                in scotland, in scotPal, elevMeters: 620.0, sinSlope: 0.57, laplacianMeters: 0.4, cellMaxSlopeSin: 0.57, hash: h * 1103515245u + 9u);
            if (c.Valid && c.Archetype == AlpineOutcropArchetype.MoorCrag) moorCount++;
        }
        Assert.True(moorCount >= 40);
        Assert.True(scotPal.PrimaryLinearR < 0.08); // dark charcoal volcanic rock
    }

    [Fact]
    public void QualityBudgets_ScaleCleanlyFromLowOffToUltraFull()
    {
        AlpineOutcropQualityBudget low = AlpineOutcropModel.BudgetForQuality(GraphicsQualityPreset.Low);
        AlpineOutcropQualityBudget med = AlpineOutcropModel.BudgetForQuality(GraphicsQualityPreset.Medium);
        AlpineOutcropQualityBudget high = AlpineOutcropModel.BudgetForQuality(GraphicsQualityPreset.High);
        AlpineOutcropQualityBudget ultra = AlpineOutcropModel.BudgetForQuality(GraphicsQualityPreset.Ultra);

        Assert.False(low.Enabled);
        Assert.True(med.Enabled && high.Enabled && ultra.Enabled);
        Assert.True(med.MaxButtresses < high.MaxButtresses && high.MaxButtresses < ultra.MaxButtresses);
        Assert.Equal(2800, ultra.MaxButtresses);
        Assert.Equal(2200, ultra.MaxRidgeTeeth + ultra.MaxStratifiedLedges + ultra.MaxMoorCrags);
        Assert.Equal(4000, ultra.MaxBoulders);
        Assert.False(high.CastNearButtressShadows);
        Assert.True(ultra.CastNearButtressShadows);
    }

    [Fact]
    public void CellCache_NoCollisionsAcrossFull63x63Window()
    {
        var cache = new AlpineOutcropCellCache();
        for (int dy = -AlpineOutcropModel.GridRadiusCells; dy <= AlpineOutcropModel.GridRadiusCells; dy++)
        {
            for (int dx = -AlpineOutcropModel.GridRadiusCells; dx <= AlpineOutcropModel.GridRadiusCells; dx++)
            {
                int gx = 100 + dx;
                int gy = -50 + dy;
                Assert.False(cache.TryGetCell(gx, gy, 1, out int slot));
                cache.CommitCell(slot, gx, gy, 1, isEmpty: true, gx * 144.0, gy * 144.0, 0);
            }
        }

        cache.ResetStats();
        for (int dy = -AlpineOutcropModel.GridRadiusCells; dy <= AlpineOutcropModel.GridRadiusCells; dy++)
        {
            for (int dx = -AlpineOutcropModel.GridRadiusCells; dx <= AlpineOutcropModel.GridRadiusCells; dx++)
            {
                Assert.True(cache.TryGetCell(100 + dx, -50 + dy, 1, out _));
            }
        }

        Assert.Equal(0L, cache.MissCount);
        int side = 2 * AlpineOutcropModel.GridRadiusCells + 1;
        Assert.Equal((long)side * side, cache.HitCount);
    }

    [Fact]
    public void PackCustomA_BitExactRoundTripForTerrainNormalStrataAndSeed()
    {
        float packed = AlpineOutcropModel.PackCustomA(-0.62, 0.51, strataLevel: 4, seed01: 0.75);
        int pk = (int)System.Math.Round(packed);
        double decNx = (pk & 255) * (2.0 / 255.0) - 1.0;
        double decNz = ((pk >> 8) & 255) * (2.0 / 255.0) - 1.0;
        int decStrata = (pk >> 16) & 7;
        int decSeed = (pk >> 19) & 15;

        Assert.InRange(decNx, -0.63, -0.61);
        Assert.InRange(decNz, 0.50, 0.52);
        Assert.Equal(4, decStrata);
        Assert.Equal(12, decSeed);
    }

    [Fact]
    public void StencilAndCandidateEvaluation_ZeroHeapAllocations()
    {
        AlpineTreelineProfile profile = AlpineTreelineModel.ResolveProfile(11.765, 46.555);
        AlpineLithologyPalette palette = AlpineOutcropModel.GetPalette(profile.Range);
        var cache = new AlpineOutcropCellCache();
        int validCount = 0;

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 1024; i++)
            {
                double hC = 2000.0 + (i & 31) * 4.0;
                AlpineOutcropModel.AnalyzeStencil(
                    hC, hC + 22.0, hC - 18.0, hC + 10.0, hC - 14.0, 28.0,
                    out double sinSlope, out double lap, out _, out _, out _, out _, out _);
                AlpineOutcropCandidate c = AlpineOutcropModel.EvaluateCandidate(
                    in profile, in palette, hC, sinSlope, lap, 0.72, (uint)i * 2654435761u);
                if (c.Valid) validCount++;

                int gx = i & 31;
                int gy = (i >> 5) & 31;
                if (!cache.TryGetCell(gx, gy, 1, out int slot))
                {
                    cache.CommitCell(slot, gx, gy, 1, isEmpty: true, gx * 144.0, gy * 144.0, 0);
                }
            }
        });

        Assert.Equal(0L, allocated);
        Assert.True(validCount > 0);
    }
}
