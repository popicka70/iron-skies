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
}
