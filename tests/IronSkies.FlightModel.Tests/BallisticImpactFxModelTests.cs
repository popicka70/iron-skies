using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class BallisticImpactFxModelTests
{
    [Fact]
    public void PayloadClassifier_SeparatesAllFiveDistinctImpactModes()
    {
        // 1. AP / Ball / APCR (including 20 mm AP-T and 30 mm APCR): zero HE blast!
        var ap20Target = new ProjectileImpactEvent(
            Vec3.Zero, Vec3.UnitX * 800.0, 20.0, Explosive: false, ProjectileImpactKind.Target,
            AmmunitionKind.ArmorPiercing, Incendiary: false, ExplosiveMassKg: 0.0, BlastRadiusM: 0.0);
        Assert.Equal(BallisticImpactVisualKind.ArmorSparks, BallisticImpactFxModel.ClassifyImpact(in ap20Target, false));

        var apcr30Ground = new ProjectileImpactEvent(
            Vec3.Zero, Vec3.UnitX * 900.0, 30.0, Explosive: false, ProjectileImpactKind.Ground,
            AmmunitionKind.ArmorPiercing, Incendiary: false, ExplosiveMassKg: 0.0, BlastRadiusM: 0.0);
        Assert.Equal(BallisticImpactVisualKind.GroundDirt, BallisticImpactFxModel.ClassifyImpact(in apcr30Ground, false));

        // 2. Incendiary (De Wilde I / M23 I / M8 API / M20 API-T): bright white-blue/amber flash + white tuft.
        var incTarget = new ProjectileImpactEvent(
            Vec3.Zero, Vec3.UnitX * 850.0, 12.7, Explosive: false, ProjectileImpactKind.Target,
            AmmunitionKind.Incendiary, Incendiary: true, ExplosiveMassKg: 0.0, BlastRadiusM: 0.0);
        Assert.Equal(BallisticImpactVisualKind.IncendiaryFlash, BallisticImpactFxModel.ClassifyImpact(in incTarget, false));

        var apiTarget = new ProjectileImpactEvent(
            Vec3.Zero, Vec3.UnitX * 850.0, 12.7, Explosive: false, ProjectileImpactKind.Target,
            AmmunitionKind.ArmorPiercingIncendiary, Incendiary: true, ExplosiveMassKg: 0.0, BlastRadiusM: 0.0);
        Assert.Equal(BallisticImpactVisualKind.IncendiaryFlash, BallisticImpactFxModel.ClassifyImpact(in apiTarget, false));

        // 3. HE / HEI / SAPI (13/15/20 mm): orange-yellow flash + dark explosive burst on airframe & ground.
        var hei13Target = new ProjectileImpactEvent(
            Vec3.Zero, Vec3.UnitX * 750.0, 13.0, Explosive: true, ProjectileImpactKind.Target,
            AmmunitionKind.HighExplosiveIncendiary, Incendiary: true, ExplosiveMassKg: 0.0018, BlastRadiusM: 0.4);
        Assert.Equal(BallisticImpactVisualKind.ArmorHeBurst, BallisticImpactFxModel.ClassifyImpact(in hei13Target, false));

        var hei15Ground = new ProjectileImpactEvent(
            Vec3.Zero, Vec3.UnitX * 850.0, 15.0, Explosive: true, ProjectileImpactKind.Ground,
            AmmunitionKind.HighExplosiveIncendiary, Incendiary: true, ExplosiveMassKg: 0.003, BlastRadiusM: 0.6);
        Assert.Equal(BallisticImpactVisualKind.GroundHeBurst, BallisticImpactFxModel.ClassifyImpact(in hei15Ground, false));

        // 4. 30 mm Minengeschoss: high-energy orange-white blast flash + large 2.8-4.0 m dark blast cloud.
        var mg30Target = new ProjectileImpactEvent(
            Vec3.Zero, Vec3.UnitX * 540.0, 30.0, Explosive: true, ProjectileImpactKind.Target,
            AmmunitionKind.Minengeschoss, Incendiary: false, ExplosiveMassKg: 0.075, BlastRadiusM: 3.5);
        Assert.Equal(BallisticImpactVisualKind.MinengeschossBlast, BallisticImpactFxModel.ClassifyImpact(in mg30Target, false));

        // 5. Zerleger Airburst: dedicated spherical mid-air smoke puff (NEVER GroundHeBurst dirt fountain!).
        var zerleger20 = new ProjectileImpactEvent(
            Vec3.Zero, Vec3.UnitX * 400.0, 20.0, Explosive: true, ProjectileImpactKind.Airburst,
            AmmunitionKind.HighExplosiveIncendiary, Incendiary: true, ExplosiveMassKg: 0.006, BlastRadiusM: 1.1);
        Assert.Equal(BallisticImpactVisualKind.AirburstPuff, BallisticImpactFxModel.ClassifyImpact(in zerleger20, false));
        Assert.Equal(BallisticImpactVisualKind.AirburstPuff, BallisticImpactFxModel.ClassifyImpact(in zerleger20, isWaterSurface: true));

        // Water impact routes to WaterColumn regardless of payload.
        Assert.Equal(BallisticImpactVisualKind.WaterColumn, BallisticImpactFxModel.ClassifyImpact(in apcr30Ground, isWaterSurface: true));
    }

    [Fact]
    public void PayloadEnvelopes_MatchSpec0093DimensionsAndLifetimes()
    {
        // AP ArmorSparks: zero HE flash, sharp metallic sparks.
        var ap = BallisticImpactFxModel.Evaluate(BallisticImpactVisualKind.ArmorSparks, 0.025f, 20.0f, explosive: false);
        Assert.True(ap.Active);
        Assert.Equal(0.0f, ap.FlashIntensity);
        Assert.True(ap.SparkIntensity > 0.75f);

        // IncendiaryFlash: 0.40-0.90 m diameter flash (radius 0.20-0.45 m) over 40-80 ms + white tuft.
        var incEarly = BallisticImpactFxModel.Evaluate(BallisticImpactVisualKind.IncendiaryFlash, 0.015f, 12.7f, explosive: false);
        var incLate = BallisticImpactFxModel.Evaluate(BallisticImpactVisualKind.IncendiaryFlash, 0.120f, 12.7f, explosive: false);
        Assert.True(incEarly.Active && incEarly.FlashIntensity > 0.50f);
        Assert.InRange(incEarly.FlashRadiusMeters * 2.0f, 0.36f, 0.96f);
        Assert.Equal(0.0f, incLate.FlashIntensity);
        Assert.True(incLate.PlumeOpacity > 0.25f);

        // ArmorHeBurst (20 mm): flash core + dark spherical burst.
        var he20 = BallisticImpactFxModel.Evaluate(BallisticImpactVisualKind.ArmorHeBurst, 0.020f, 20.0f, explosive: true);
        Assert.True(he20.Active && he20.FlashIntensity > 0.70f);
        Assert.Equal(he20.PlumeWidthMeters, he20.PlumeHeightMeters);

        // 30 mm Minengeschoss: 2.8-4.0 m peak dark blast cloud + stronger flash than 20 mm HE.
        var mg30Early = BallisticImpactFxModel.Evaluate(BallisticImpactVisualKind.MinengeschossBlast, 0.030f, 30.0f, explosive: true);
        var mg30Mid = BallisticImpactFxModel.Evaluate(BallisticImpactVisualKind.MinengeschossBlast, 0.90f, 30.0f, explosive: true);
        Assert.True(mg30Early.FlashRadiusMeters > he20.FlashRadiusMeters);
        Assert.InRange(mg30Mid.PlumeWidthMeters, 2.8f, 4.2f);
        Assert.Equal(mg30Mid.PlumeWidthMeters, mg30Mid.PlumeHeightMeters);

        // Zerleger AirburstPuff: spherical (width == height) 1.2-2.2 m grey-white cottony puff + millisecond flash.
        var airEarly = BallisticImpactFxModel.Evaluate(BallisticImpactVisualKind.AirburstPuff, 0.012f, 20.0f, explosive: true);
        var airMid = BallisticImpactFxModel.Evaluate(BallisticImpactVisualKind.AirburstPuff, 0.55f, 20.0f, explosive: true);
        Assert.True(airEarly.Active && airEarly.FlashIntensity > 0.40f);
        Assert.Equal(0.0f, airMid.FlashIntensity);
        Assert.Equal(airMid.PlumeWidthMeters, airMid.PlumeHeightMeters);
        Assert.InRange(airMid.PlumeWidthMeters, 1.2f, 2.25f);
    }

    [Fact]
    public void PayloadImpactEvaluation_AllocatesZeroBytes()
    {
        float sink = 0.0f;
        var evt = new ProjectileImpactEvent(
            new Vec3(10, 20, 30), new Vec3(500, 0, -20), 30.0, true, ProjectileImpactKind.Airburst,
            AmmunitionKind.Minengeschoss, false, 0.075, 3.5);

        void Run()
        {
            for (int i = 0; i < 400; i++)
            {
                var kind = BallisticImpactFxModel.ClassifyImpact(in evt, isWaterSurface: (i & 1) == 0);
                var s = BallisticImpactFxModel.Evaluate((BallisticImpactVisualKind)(i % 8), 0.04f, 20.0f, true, 15.0f, 0.5f);
                sink += (int)kind + s.PlumeOpacity + s.FlashIntensity + s.SparkIntensity;
            }
        }

        Run();
        long allocated = AllocationProbe.MinAllocatedBytes(Run);
        Assert.Equal(0L, allocated);
        Assert.True(float.IsFinite(sink));
    }
}
