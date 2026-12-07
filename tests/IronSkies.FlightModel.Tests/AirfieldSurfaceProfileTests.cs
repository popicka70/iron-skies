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
    public void ShippedCatalogLoadsAllFour1944SurfaceTypes()
    {
        AirfieldProfileLibrary lib = LoadShipped();
        Assert.Equal(4, lib.Profiles.Count);
        Assert.Equal(AirfieldSurfaceType.SommerfeldTrack, lib.Resolve("normandy-1944").Surface);
        Assert.Equal(AirfieldSurfaceType.Concrete, lib.Resolve("normandy-1944", profileOverride: "raf-bomber-class-a").Surface);
        Assert.Equal(AirfieldSurfaceType.Tarmac, lib.Resolve("normandy-1944", profileOverride: "luftwaffe-fliegerhorst").Surface);
        Assert.Equal(AirfieldSurfaceType.Grass, lib.Resolve("normandy-1944", profileOverride: "luftwaffe-feldflugplatz").Surface);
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
}
