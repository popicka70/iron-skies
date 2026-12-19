using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class DetonationFxModelTests
{
    private static Dictionary<string, StoreDefinition> LoadCatalogue() =>
        StoreLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"))
            .ToDictionary(s => s.Id, StringComparer.Ordinal);

    private static DetonationEvent EventFor(StoreDefinition s, ImpactMediumKind med = ImpactMediumKind.SoilGrass, bool buried = false) =>
        new(Vec3.Zero, s.DamageRadiusM, s.ExplosiveMassKg, s.WarheadClass, s.ExplosiveFiller, med,
            s.FuzeDelaySeconds, new Vec3(0, 0, -180), buried);

    [Fact]
    public void ExplosiveStores_ScaleMonotonicallyAcrossYields()
    {
        var cat = LoadCatalogue();
        string[] ordered =
        {
            "r4m-orkan", "hvar-5in", "wgr-21", "rp3-60", "sc-50", "uk-mc-250",
            "an-m57-250", "an-m64-500", "uk-mc-500", "an-m65-1000", "sc-250",
            "uk-mc-1000", "sc-500", "an-m66-2000", "sc-1000", "uk-hc-4000",
        };

        double prevFireball = 0.0;
        double prevShock = 0.0;
        double prevPlume = 0.0;
        double prevCrater = 0.0;
        foreach (string id in ordered)
        {
            DetonationFxProfile p = DetonationFxModel.Compute(EventFor(cat[id]), relativeHumidity01: 0.72);
            Assert.True(p.FireballDiameterM >= prevFireball, $"{id} fireball regressed");
            Assert.True(p.ShockwaveScourRadiusM >= prevShock, $"{id} shock regressed");
            Assert.True(p.PlumeHeightM >= prevPlume, $"{id} plume regressed");
            Assert.True(p.CraterDiameterM >= prevCrater, $"{id} crater regressed");
            prevFireball = p.FireballDiameterM;
            prevShock = p.ShockwaveScourRadiusM;
            prevPlume = p.PlumeHeightM;
            prevCrater = p.CraterDiameterM;
        }
    }

    [Fact]
    public void AnchorStores_MatchResearchTableRanges()
    {
        var cat = LoadCatalogue();

        DetonationFxProfile r4m = DetonationFxModel.Compute(EventFor(cat["r4m-orkan"]), 0.75);
        Assert.InRange(r4m.FireballDiameterM, 1.9, 2.8);
        Assert.InRange(r4m.ShockwaveScourRadiusM, 5.5, 7.5);
        Assert.InRange(r4m.PlumeHeightM, 12.0, 17.0);
        Assert.InRange(r4m.PlumeLifetimeSec, 9.0, 13.0);

        DetonationFxProfile m64 = DetonationFxModel.Compute(EventFor(cat["an-m64-500"]), 0.75);
        Assert.InRange(m64.FireballDiameterM, 10.5, 13.5);
        Assert.InRange(m64.FireballDurationSec, 0.55, 0.90);
        Assert.InRange(m64.ShockwaveScourRadiusM, 32.0, 40.0);
        Assert.InRange(m64.CraterDiameterM, 5.5, 7.0);
        Assert.InRange(m64.PlumeHeightM, 75.0, 92.0);
        Assert.InRange(m64.PlumeLifetimeSec, 44.0, 56.0);

        DetonationFxProfile cookie = DetonationFxModel.Compute(EventFor(cat["uk-hc-4000"]), 0.75);
        Assert.InRange(cookie.FireballDiameterM, 47.0, 57.0);
        Assert.InRange(cookie.FireballDurationSec, 1.9, 2.5);
        Assert.InRange(cookie.ShockwaveScourRadiusM, 108.0, 128.0);
        Assert.InRange(cookie.CraterDiameterM, 16.5, 19.5);
        Assert.InRange(cookie.PlumeHeightM, 240.0, 290.0);
        Assert.InRange(cookie.PlumeLifetimeSec, 130.0, 160.0);
    }

    [Fact]
    public void Water_SuppressesFireSootCraterAndCreatesWaterColumn()
    {
        var cat = LoadCatalogue();
        DetonationFxProfile p = DetonationFxModel.Compute(EventFor(cat["an-m64-500"], ImpactMediumKind.Water), 0.5);
        Assert.True(p.IsWater);
        Assert.Equal(0.0, p.FireballDiameterM);
        Assert.Equal(0.0, p.FireballDurationSec);
        Assert.Equal(0.0, p.PlumeHeightM);
        Assert.Equal(0.0, p.CraterDiameterM);
        Assert.Equal(CraterStyleKind.None, p.CraterStyle);
        Assert.InRange(p.WaterColumnHeightM, 55.0, 72.0);
        Assert.True(p.WaterFoamRadiusM > 20.0);
        Assert.True(p.WaterFoamLifeSec >= 20.0);
    }

    [Fact]
    public void BuriedSap_SuppressesSurfaceFireAndShootsSteepGeyser()
    {
        var cat = LoadCatalogue();
        DetonationFxProfile open = DetonationFxModel.Compute(EventFor(cat["uk-sap-500"], buried: false), 0.75);
        DetonationFxProfile buried = DetonationFxModel.Compute(EventFor(cat["uk-sap-500"], buried: true), 0.75);
        Assert.True(buried.FireballDiameterM < open.FireballDiameterM * 0.4);
        Assert.True(buried.ShockwaveScourRadiusM < open.ShockwaveScourRadiusM * 0.5);
        Assert.True(buried.EjectaConeMinDeg >= 75.0);
        Assert.True(buried.CraterDiameterM > open.CraterDiameterM * 1.2);
    }

    [Fact]
    public void WilsonCloud_IsGatedByHumidity()
    {
        var cat = LoadCatalogue();
        double dryRh = DetonationFxModel.ComputeAmbientRelativeHumidity(0.0, 0.05, 0.0, isDesert: true, isCoastal: false);
        double wetRh = DetonationFxModel.ComputeAmbientRelativeHumidity(0.6, 0.85, 0.7, isDesert: false, isCoastal: true);
        Assert.True(dryRh < DetonationFxModel.WilsonHumidityThreshold);
        Assert.True(wetRh > 0.80);

        DetonationFxProfile dry = DetonationFxModel.Compute(EventFor(cat["uk-hc-4000"]), dryRh);
        DetonationFxProfile wet = DetonationFxModel.Compute(EventFor(cat["uk-hc-4000"]), wetRh);
        Assert.Equal(0.0, dry.WilsonCloudOpacity);
        Assert.True(wet.WilsonCloudOpacity > 0.4);
        Assert.True(wet.WilsonCloudRadiusM > 40.0);
    }

    [Fact]
    public void ShockwaveRadius_FollowsStrongBlastCurve()
    {
        var cat = LoadCatalogue();
        DetonationFxProfile p = DetonationFxModel.Compute(EventFor(cat["sc-500"]), 0.7);
        double rEarly = DetonationFxModel.ComputeShockwaveRadiusAt(in p, p.ShockwaveDurationSec * 0.1);
        double rMid = DetonationFxModel.ComputeShockwaveRadiusAt(in p, p.ShockwaveDurationSec * 0.5);
        double rEnd = DetonationFxModel.ComputeShockwaveRadiusAt(in p, p.ShockwaveDurationSec);
        Assert.True(rEarly > 0.0 && rEarly < rMid && rMid < rEnd);
        Assert.Equal(p.ShockwaveScourRadiusM, rEnd, 6);
    }
}
