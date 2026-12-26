using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class GroundClutterModelTests
{
    [Fact]
    public void ComputeAglFade_FadesSmoothlyBetween190And270Meters()
    {
        Assert.Equal(1.0, GroundClutterModel.ComputeAglFade(0.0));
        Assert.Equal(1.0, GroundClutterModel.ComputeAglFade(190.0));
        double mid = GroundClutterModel.ComputeAglFade(230.0);
        Assert.InRange(mid, 0.45, 0.55);
        Assert.Equal(0.0, GroundClutterModel.ComputeAglFade(270.0));
        Assert.Equal(0.0, GroundClutterModel.ComputeAglFade(1200.0));
    }

    [Fact]
    public void HashCell_IsDeterministicAcrossCalls()
    {
        uint a = GroundClutterModel.HashCell(42, -19, 7u);
        uint b = GroundClutterModel.HashCell(42, -19, 7u);
        uint c = GroundClutterModel.HashCell(43, -19, 7u);

        Assert.Equal(a, b);
        Assert.NotEqual(a, c);
    }

    [Fact]
    public void Classify_AssignsRocksToSteepAlpineAndGrassToLowlands()
    {
        ClutterCategory steepAlpine = GroundClutterModel.Classify(1350.0, 0.55, 10u);
        ClutterCategory flatLowland = GroundClutterModel.Classify(45.0, 0.05, 12u);

        Assert.Equal(ClutterCategory.Rock, steepAlpine);
        Assert.Equal(ClutterCategory.MeadowGrass, flatLowland);
    }

    [Fact]
    public void ItemsPerCellForDistance_ConcentratesCarpetNearCameraAndHalvesInForest()
    {
        int nearMeadow = GroundClutterModel.ItemsPerCellForDistance(30.0 * 30.0, inForest: false, onAirfieldVerge: false);
        int midMeadow = GroundClutterModel.ItemsPerCellForDistance(110.0 * 110.0, inForest: false, onAirfieldVerge: false);
        int farMeadow = GroundClutterModel.ItemsPerCellForDistance(200.0 * 200.0, inForest: false, onAirfieldVerge: false);
        int nearForest = GroundClutterModel.ItemsPerCellForDistance(30.0 * 30.0, inForest: true, onAirfieldVerge: false);

        Assert.True(nearMeadow > midMeadow && midMeadow > farMeadow);
        Assert.Equal(nearMeadow / 2, nearForest);
    }

    [Fact]
    public void IsOnAirfieldHardSurface_ExcludesRunwayAndWestApronsWhileAllowingEastVergeGrass()
    {
        AirfieldPlacementSpec af = AirfieldCatalog.DefaultNormandyPlacement;
        double halfL = af.LengthMeters * 0.5;
        double alongSpawn = AirfieldPlacementSpec.SpawnAlongMeters - halfL;

        // Runway centerline at spawn -> hard surface.
        Assert.True(GroundClutterModel.IsOnAirfieldHardSurface(
            in af, af.CenterEast + af.FwdE * alongSpawn, af.CenterNorth + af.FwdN * alongSpawn));

        // West dispersal pad (Bay 0, across = -45 m, along = 120 m) -> hard surface.
        Assert.True(GroundClutterModel.IsOnAirfieldHardSurface(
            in af,
            af.CenterEast + af.FwdE * alongSpawn - af.RightE * 45.0,
            af.CenterNorth + af.FwdN * alongSpawn - af.RightN * 45.0));

        // East grass verge right beside runway shoulder (across = +42 m, along = 120 m) -> grass lawn!
        Assert.False(GroundClutterModel.IsOnAirfieldHardSurface(
            in af,
            af.CenterEast + af.FwdE * alongSpawn + af.RightE * 42.0,
            af.CenterNorth + af.FwdN * alongSpawn + af.RightN * 42.0));
    }
}
