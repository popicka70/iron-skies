using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class SurfaceFlammabilityModelTests
{
    [Theory]
    [InlineData(WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt)]
    [InlineData(WarheadClass.HighCapacity, ExplosiveFillerKind.Amatol)]
    [InlineData(WarheadClass.IncendiaryOil, ExplosiveFillerKind.HydrocarbonFuel)]
    [InlineData(WarheadClass.IncendiaryThermite, ExplosiveFillerKind.ThermiteMagnesium)]
    [InlineData(WarheadClass.FuelTank, ExplosiveFillerKind.HydrocarbonFuel)]
    public void Water_StrictlyForbidsSecondaryFire(WarheadClass warhead, ExplosiveFillerKind filler)
    {
        SecondaryFireDecision d = SurfaceFlammabilityModel.Evaluate(
            warhead, filler, ImpactMediumKind.Water, 0.0, 0.0, 0.0, fuelMassKg: 300.0);
        Assert.False(d.CanIgnite);
    }

    [Theory]
    [InlineData(ImpactMediumKind.SoilGrass)]
    [InlineData(ImpactMediumKind.DrySand)]
    [InlineData(ImpactMediumKind.Mud)]
    [InlineData(ImpactMediumKind.Snow)]
    [InlineData(ImpactMediumKind.ConcreteTarmac)]
    public void NonCombustibleSurfaces_ZeroFireForHe(ImpactMediumKind medium)
    {
        SecondaryFireDecision gp = SurfaceFlammabilityModel.Evaluate(
            WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, medium, 0.0, 0.0, 0.0);
        SecondaryFireDecision hc = SurfaceFlammabilityModel.Evaluate(
            WarheadClass.HighCapacity, ExplosiveFillerKind.Amatol, medium, 0.0, 0.0, 0.0);
        Assert.False(gp.CanIgnite);
        Assert.False(hc.CanIgnite);
    }

    [Fact]
    public void OilIncendiaryAndFullDropTank_CreateFuelPoolsOnLand()
    {
        SecondaryFireDecision oil = SurfaceFlammabilityModel.Evaluate(
            WarheadClass.IncendiaryOil, ExplosiveFillerKind.HydrocarbonFuel, ImpactMediumKind.ConcreteTarmac, 0.0, 0.0, 0.0);
        Assert.True(oil.CanIgnite);
        Assert.True(oil.IsOilFuelPool);
        Assert.InRange(oil.BurnDurationSeconds, 8.0, 22.0);

        SecondaryFireDecision fullTank = SurfaceFlammabilityModel.Evaluate(
            WarheadClass.FuelTank, ExplosiveFillerKind.HydrocarbonFuel, ImpactMediumKind.SoilGrass, 0.0, 0.0, 0.0, fuelMassKg: 230.0);
        Assert.True(fullTank.CanIgnite);
        Assert.True(fullTank.IsOilFuelPool);

        SecondaryFireDecision emptyTank = SurfaceFlammabilityModel.Evaluate(
            WarheadClass.FuelTank, ExplosiveFillerKind.HydrocarbonFuel, ImpactMediumKind.SoilGrass, 0.0, 0.0, 0.0, fuelMassKg: 2.0);
        Assert.False(emptyTank.CanIgnite);
    }

    [Fact]
    public void UrbanStructure_WarheadRankingWeatherAttenuationAndKindlingDelay()
    {
        SecondaryFireDecision thermite = SurfaceFlammabilityModel.Evaluate(
            WarheadClass.IncendiaryThermite, ExplosiveFillerKind.ThermiteMagnesium, ImpactMediumKind.UrbanStructure, 0.0, 0.0, 0.0);
        SecondaryFireDecision alum = SurfaceFlammabilityModel.Evaluate(
            WarheadClass.GeneralPurpose, ExplosiveFillerKind.Aluminized, ImpactMediumKind.UrbanStructure, 0.0, 0.0, 0.0);
        SecondaryFireDecision gp = SurfaceFlammabilityModel.Evaluate(
            WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, ImpactMediumKind.UrbanStructure, 0.0, 0.0, 0.0);
        SecondaryFireDecision sap = SurfaceFlammabilityModel.Evaluate(
            WarheadClass.SemiArmorPiercing, ExplosiveFillerKind.Amatol, ImpactMediumKind.UrbanStructure, 0.0, 0.0, 0.0);
        SecondaryFireDecision wetGp = SurfaceFlammabilityModel.Evaluate(
            WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, ImpactMediumKind.UrbanStructure, 0.85, 0.70, 0.0);

        Assert.True(thermite.IgnitionChanceMultiplier > alum.IgnitionChanceMultiplier);
        Assert.True(alum.IgnitionChanceMultiplier > gp.IgnitionChanceMultiplier);
        Assert.True(gp.IgnitionChanceMultiplier > sap.IgnitionChanceMultiplier);
        Assert.True(wetGp.IgnitionChanceMultiplier < gp.IgnitionChanceMultiplier * 0.45);
        Assert.InRange(thermite.KindleDelaySeconds, 2.5, 15.0);
        Assert.InRange(gp.KindleDelaySeconds, 2.5, 15.0);
        Assert.InRange(wetGp.KindleDelaySeconds, 2.5, 15.0);
        Assert.True(wetGp.KindleDelaySeconds > gp.KindleDelaySeconds);
    }

    [Fact]
    public void ForestWoodland_RequiresDryConditionsForHe_OrIncendiary()
    {
        SecondaryFireDecision dryHe = SurfaceFlammabilityModel.Evaluate(
            WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, ImpactMediumKind.ForestWoodland, 0.0, 0.0, 0.0);
        SecondaryFireDecision wetHe = SurfaceFlammabilityModel.Evaluate(
            WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, ImpactMediumKind.ForestWoodland, 0.5, 0.3, 0.0);
        SecondaryFireDecision snowHe = SurfaceFlammabilityModel.Evaluate(
            WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, ImpactMediumKind.ForestWoodland, 0.0, 0.0, 0.2);
        SecondaryFireDecision wetInc = SurfaceFlammabilityModel.Evaluate(
            WarheadClass.IncendiaryThermite, ExplosiveFillerKind.ThermiteMagnesium, ImpactMediumKind.ForestWoodland, 0.5, 0.3, 0.0);

        Assert.True(dryHe.CanIgnite);
        Assert.False(wetHe.CanIgnite);
        Assert.False(snowHe.CanIgnite);
        Assert.True(wetInc.CanIgnite);
    }

    [Fact]
    public void KindlingRamp_SmoothlyTransitionsFromZeroToOne()
    {
        Assert.Equal(0.0, SurfaceFlammabilityModel.ComputeKindlingRamp(0.0, 6.0));
        double mid = SurfaceFlammabilityModel.ComputeKindlingRamp(3.0, 6.0);
        Assert.InRange(mid, 0.49, 0.51);
        Assert.Equal(1.0, SurfaceFlammabilityModel.ComputeKindlingRamp(6.0, 6.0));
        Assert.Equal(1.0, WorldDestructionState.ComputeKindlingRamp(12.0, 6.0));
    }
}
