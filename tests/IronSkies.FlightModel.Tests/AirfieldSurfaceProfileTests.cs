using System.IO;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public sealed class AirfieldSurfaceProfileTests
{
    private static AirfieldProfileLibrary LoadShipped()
    {
        string path = Path.Combine(AppContext.BaseDirectory, "airfields", "airfields.json");
        return AirfieldProfileLibrary.Load(File.ReadAllText(path));
    }

    [Fact]
    public void ShippedCatalogLoadsAllTwelveRegionalProfilesAndAllSurfaceTypes()
    {
        AirfieldProfileLibrary lib = LoadShipped();
        Assert.Equal(14, lib.Profiles.Count);
        Assert.Equal(AirfieldSurfaceType.SommerfeldTrack, lib.Resolve("solomons-1942").Surface);
        Assert.Equal(AirfieldSurfaceType.CrushedLimestone, lib.Resolve("solomons-1942", profileOverride: "pacific-coral").Surface);
        Assert.Equal(AirfieldSurfaceType.SommerfeldTrack, lib.Resolve("normandy-1944").Surface);
        Assert.Equal(AirfieldSurfaceType.Concrete, lib.Resolve("normandy-1944", profileOverride: "raf-bomber-class-a").Surface);
        Assert.Equal(AirfieldSurfaceType.Tarmac, lib.Resolve("normandy-1944", profileOverride: "luftwaffe-fliegerhorst").Surface);
        Assert.Equal(AirfieldSurfaceType.Grass, lib.Resolve("normandy-1944", profileOverride: "luftwaffe-feldflugplatz").Surface);
        Assert.Equal(AirfieldSurfaceType.DesertSand, lib.Resolve("europe-1944", profileOverride: "desert-alg").Surface);
        Assert.Equal(AirfieldSurfaceType.Grass, lib.Resolve("europe-1944", profileOverride: "raf-fighter-sector").Surface);
        Assert.Equal(AirfieldSurfaceType.Concrete, lib.Resolve("europe-1944", profileOverride: "vvs-permanent").Surface);
        Assert.Equal(AirfieldSurfaceType.CompactedEarth, lib.Resolve("europe-1944", profileOverride: "vvs-forward-steppe").Surface);
        Assert.Equal(AirfieldSurfaceType.CrushedLimestone, lib.Resolve("europe-1944", profileOverride: "regia-aeronautica-med").Surface);
        Assert.Equal(AirfieldSurfaceType.Tarmac, lib.Resolve("europe-1944", profileOverride: "nordic-forest-strip").Surface);
        Assert.Equal(AirfieldSurfaceType.Tarmac, lib.Resolve("europe-1944", profileOverride: "alpine-valley-base").Surface);
        Assert.Equal(AirfieldSurfaceType.WinterSnow, lib.Resolve("europe-1944", profileOverride: "winter-snow-strip").Surface);
    }

    [Fact]
    public void NormandyAlgHasPeriodCorrectMinimalMarkings()
    {
        AirfieldProfileLibrary lib = LoadShipped();
        AirfieldSurfaceProfile alg = lib.Resolve("normandy-1944");
        Assert.Equal("normandy-alg", alg.Id);
        Assert.Equal(AirfieldSurfaceType.SommerfeldTrack, alg.Surface);
        Assert.False(alg.PaintedCentreline);
        Assert.True(alg.ThresholdMarkers);
    }

    [Fact]
    public void SurfaceOverrideWinsOverProfileAndTheatreDefaults()
    {
        AirfieldProfileLibrary lib = LoadShipped();
        AirfieldSurfaceProfile resolved = lib.Resolve(
            "normandy-1944",
            profileOverride: "luftwaffe-feldflugplatz",
            surfaceOverride: "concrete");
        Assert.Equal(AirfieldSurfaceType.Concrete, resolved.Surface);
        Assert.True(resolved.PaintedCentreline);
    }

    [Theory]
    [InlineData("concrete", AirfieldSurfaceType.Concrete)]
    [InlineData("tarmac", AirfieldSurfaceType.Tarmac)]
    [InlineData("asphalt", AirfieldSurfaceType.Tarmac)]
    [InlineData("grass", AirfieldSurfaceType.Grass)]
    [InlineData("turf", AirfieldSurfaceType.Grass)]
    [InlineData("sommerfeld", AirfieldSurfaceType.SommerfeldTrack)]
    [InlineData("psp", AirfieldSurfaceType.SommerfeldTrack)]
    [InlineData("SMT", AirfieldSurfaceType.SommerfeldTrack)]
    [InlineData("desert-sand", AirfieldSurfaceType.DesertSand)]
    [InlineData("sand", AirfieldSurfaceType.DesertSand)]
    [InlineData("crushed-limestone", AirfieldSurfaceType.CrushedLimestone)]
    [InlineData("limestone", AirfieldSurfaceType.CrushedLimestone)]
    [InlineData("compacted-earth", AirfieldSurfaceType.CompactedEarth)]
    [InlineData("earth", AirfieldSurfaceType.CompactedEarth)]
    [InlineData("dirt", AirfieldSurfaceType.CompactedEarth)]
    [InlineData("winter-snow", AirfieldSurfaceType.WinterSnow)]
    [InlineData("snow", AirfieldSurfaceType.WinterSnow)]
    [InlineData("ice", AirfieldSurfaceType.WinterSnow)]
    public void SurfaceAliasesParseCleanly(string input, AirfieldSurfaceType expected)
    {
        Assert.True(AirfieldSurfaceProfile.TryParseSurface(input, out AirfieldSurfaceType parsed));
        Assert.Equal(expected, parsed);
    }

    [Fact]
    public void UnknownTheatreAndInvalidOverrideFallBackSafely()
    {
        AirfieldProfileLibrary lib = LoadShipped();
        AirfieldSurfaceProfile resolved = lib.Resolve("unknown-theatre", "missing-profile", "nonsense");
        Assert.Equal(lib.Default.Id, resolved.Id);
    }

    [Fact]
    public void PspFadeCurvesPreserveCloseDetailAndEliminateMidFarWaffleAliasing()
    {
        // Close ground view (~8 m, 0.01 m/px): crisp perforations, plank tone and cross seams.
        Assert.Equal(1.0f, AirfieldPspFadeModel.DetailWeight(0.010f, 8.0f));
        Assert.Equal(1.0f, AirfieldPspFadeModel.PlankVariationWeight(0.020f, 8.0f));
        Assert.Equal(1.0f, AirfieldPspFadeModel.CrossSeamWeight(0.020f, 8.0f));

        // 50 m approach (~0.18 m/px along): perforations gone (0), plank hash heavily damped.
        Assert.Equal(0.0f, AirfieldPspFadeModel.DetailWeight(0.18f, 50.0f));
        Assert.InRange(AirfieldPspFadeModel.PlankVariationWeight(0.18f, 50.0f), 0.0f, 0.25f);

        // 2 km approach: all high-frequency mat terms cleanly zeroed.
        Assert.Equal(0.0f, AirfieldPspFadeModel.DetailWeight(1.5f, 2000.0f));
        Assert.Equal(0.0f, AirfieldPspFadeModel.PlankVariationWeight(1.5f, 2000.0f));
        Assert.Equal(0.0f, AirfieldPspFadeModel.CrossSeamWeight(1.5f, 2000.0f));

        // Monotonically non-increasing with distance and footprint.
        float prevDist = 1.0f;
        for (float d = 5.0f; d <= 160.0f; d += 5.0f)
        {
            float w = AirfieldPspFadeModel.PlankVariationWeight(0.04f, d);
            Assert.True(w <= prevDist + 1e-6f && w >= 0.0f);
            prevDist = w;
        }
    }
}
