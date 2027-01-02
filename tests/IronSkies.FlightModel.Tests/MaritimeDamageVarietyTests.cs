using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Vehicles;

namespace IronSkies.FlightModel.Tests;

public class MaritimeDamageVarietyTests
{
    private const double Dt = 0.1;

    private static string AssetDir(string sub)
    {
        string dir = AppContext.BaseDirectory;
        for (int i = 0; i < 8; i++)
        {
            string candidate = Path.Combine(dir, "game", "assets", sub);
            if (Directory.Exists(candidate))
            {
                return candidate;
            }

            DirectoryInfo? parent = Directory.GetParent(dir);
            if (parent is null)
            {
                break;
            }

            dir = parent.FullName;
        }

        throw new DirectoryNotFoundException($"Could not locate game/assets/{sub}");
    }

    private static MaritimeVesselCatalog LoadCatalog() =>
        MaritimeVesselCatalog.LoadFromFile(Path.Combine(AssetDir("vehicles"), "vessels.json"));

    [Fact]
    public void HitGeometry_IntersectsMountsSuperstructureHullAndRotatedBlastBoxes()
    {
        MaritimeVesselCatalog catalog = LoadCatalog();
        MaritimeVesselSpec ddSpec = catalog.GetRequired("destroyer");
        var dd = new MaritimeVesselSim(1, ddSpec, eastMeters: 1000.0, northMeters: 2000.0, headingRad: DeterministicMath.HalfPi);

        // Heading East (+pi/2): bow is +East (+X), starboard is -North (-Y).
        MaritimeHitGeometry.GetDeckMountLocalPos(ddSpec, 0, out double ma, out double mc, out double mu);
        Vec3 mountWorld = MaritimeHitGeometry.LocalToWorld(ma, mc, mu, dd.EastM, dd.NorthM, dd.ElevationM, dd.HeadingRad);
        bool hitMount = MaritimeHitGeometry.TryIntersectSegment(
            dd, mountWorld + new Vec3(0.0, -20.0, 2.0), mountWorld + new Vec3(0.0, 20.0, -2.0), out MaritimeSegmentHit segMount);
        Assert.True(hitMount);
        Assert.Equal(VesselHitZone.DeckArmament, segMount.Zone);
        Assert.Equal(0, segMount.DeckMountIndex);

        // Bow waterline shot hits Bow zone, SideSign = starboard (+1 when approaching from South).
        Vec3 bowLocal = MaritimeHitGeometry.LocalToWorld(ddSpec.LengthM * 0.40, 0.0, 0.5, dd.EastM, dd.NorthM, dd.ElevationM, dd.HeadingRad);
        bool hitBow = MaritimeHitGeometry.TryIntersectSegment(
            dd, bowLocal + new Vec3(0.0, -25.0, 0.0), bowLocal + new Vec3(0.0, 25.0, 0.0), out MaritimeSegmentHit segBow);
        Assert.True(hitBow);
        Assert.Equal(VesselHitZone.Bow, segBow.Zone);
        Assert.True(segBow.IsWaterline);
        Assert.True(segBow.SideSign > 0.0);

        // Long 251 m battleship bow blast is within 10 m of hull OBB even though 125 m from ship center.
        MaritimeVesselSpec bbSpec = catalog.GetRequired("battleship-bismarck");
        var bb = new MaritimeVesselSim(2, bbSpec, 0.0, 0.0, headingRad: 0.0);
        Vec3 nearBow = new(0.0, bbSpec.LengthM * 0.5 + 4.0, 0.0);
        Assert.True(MaritimeHitGeometry.TryEvaluateBlastOnVessel(bb, nearBow, maxDistanceM: 12.0, out MaritimeBlastHit blast));
        Assert.Equal(VesselHitZone.Bow, blast.Zone);
        Assert.InRange(blast.ClosestDistanceM, 3.0, 5.0);
        Assert.False(MaritimeHitGeometry.TryEvaluateBlastOnVessel(bb, new Vec3(60.0, 0.0, 0.0), maxDistanceM: 12.0, out _));
    }

    [Fact]
    public void DamageOutcomes_CoverRicochetPerMountAaaBilgeRudderDeadInWaterAndCookoff()
    {
        MaritimeVesselCatalog catalog = LoadCatalog();

        // 1. Oblique grazing gun hit ricochets with no damage.
        var cruiser = new MaritimeVesselSim(10, catalog.GetRequired("light-cruiser"), 0.0, 0.0);
        MaritimeHitResult rico = cruiser.Damage.ApplyDetailedProjectileHit(
            new MaritimeProjectileHit(
                VesselHitZone.Midships, VesselWeaponKind.Cannon20mm, 30.0, 25.0, 0.0, 0.0,
                IsWaterline: true, ImpactObliquityDeg: 76.0),
            0.0, cruiser.WorldPosition);
        Assert.False(rico.Applied);
        Assert.True(rico.CausedRicochet);
        Assert.Equal(VesselDamageOutcome.Ricochet, rico.Outcome);

        // 2. Per-mount AAA loss damages then destroys mount 0 while mount 1 stays fully operational!
        MaritimeHitResult mHit1 = cruiser.Damage.ApplyDetailedProjectileHit(
            new MaritimeProjectileHit(
                VesselHitZone.DeckArmament, VesselWeaponKind.HeavyCannon, 40.0, 120.0, 2.0, 3.0,
                DeckMountIndex: 0),
            0.0, cruiser.WorldPosition);
        Assert.True(mHit1.Applied);
        Assert.Equal(VesselDamageOutcome.AaaMountDamaged, mHit1.Outcome);
        MaritimeHitResult mHit = cruiser.Damage.ApplyDetailedProjectileHit(
            new MaritimeProjectileHit(
                VesselHitZone.DeckArmament, VesselWeaponKind.HeavyCannon, 40.0, 120.0, 2.0, 3.0,
                DeckMountIndex: 0),
            0.0, cruiser.WorldPosition);
        Assert.True(mHit.Applied);
        Assert.Equal(0, mHit.AffectedMountIndex);
        Assert.Equal(VesselDamageOutcome.AaaMountDestroyed, mHit.Outcome);
        Assert.False(cruiser.Damage.IsDeckMountOperational(0));
        Assert.True(cruiser.Damage.IsDeckMountOperational(1));
        Assert.True(cruiser.Damage.HasAnyOperationalDeckMount);

        // 3. Steering gear hit jams rudder and forces vessel into turning circle even with Rudder = 0.
        var dd = new MaritimeVesselSim(11, catalog.GetRequired("destroyer"), 0.0, 0.0);
        MaritimeHitResult jam = dd.Damage.ApplyDetailedProjectileHit(
            new MaritimeProjectileHit(
                VesselHitZone.Stern, VesselWeaponKind.Rocket, 40.0, 150.0, 20.0, 8.0,
                IsWaterline: true, SideSign: 1.0, TargetModule: VesselVitalModule.SteeringGear),
            0.0, dd.WorldPosition);
        Assert.Equal(VesselDamageOutcome.SteeringJammed, jam.Outcome);
        Assert.True(dd.Damage.RudderJammed);
        for (int i = 0; i < 300; i++)
        {
            dd.Step(new MaritimeControlInput(0.7, 0.0), ConstantWaterQuery.OpenOcean, 0.0, 0.0, Dt);
        }
        Assert.True(DeterministicMath.Abs(dd.HeadingRad) > 0.12,
            $"Expected jammed rudder turn > 0.12 rad, got hdg={dd.HeadingRad:F4}, speed={dd.SpeedMs:F2}, auth={dd.Damage.RudderAuthority01:F2}, jammed={dd.Damage.JammedRudderAngle:F2}");

        // 4. Precision machinery hits progress from Degraded -> PartiallyDisabled -> DeadInWater without sinking the hull.
        var merchant = new MaritimeVesselSim(12, catalog.GetRequired("freighter"), 0.0, 0.0);
        merchant.Damage.ApplyDetailedProjectileHit(
            new MaritimeProjectileHit(
                VesselHitZone.Midships, VesselWeaponKind.Rocket, 50.0, 120.0, 15.0, 8.0,
                TargetModule: VesselVitalModule.Machinery),
            0.0, merchant.WorldPosition);
        Assert.Equal(VesselOperationalStatus.Degraded, merchant.Damage.GetOperationalStatus());
        merchant.Damage.ApplyDetailedProjectileHit(
            new MaritimeProjectileHit(
                VesselHitZone.Midships, VesselWeaponKind.HeavyCannon, 50.0, 85.0, 0.0, 0.0,
                TargetModule: VesselVitalModule.Machinery),
            0.0, merchant.WorldPosition);
        Assert.Equal(VesselOperationalStatus.PartiallyDisabled, merchant.Damage.GetOperationalStatus());
        for (int i = 0; i < 3; i++)
        {
            merchant.Damage.ApplyDetailedProjectileHit(
                new MaritimeProjectileHit(
                    VesselHitZone.Midships, VesselWeaponKind.HeavyCannon, 50.0, 65.0, 0.0, 0.0,
                    TargetModule: VesselVitalModule.Machinery),
                0.0, merchant.WorldPosition);
        }
        Assert.Equal(VesselOperationalStatus.DeadInWater, merchant.Damage.GetOperationalStatus());

        // 5. Small waterline gun leak is stabilized by bilge pumps.
        var leakShip = new MaritimeVesselSim(13, catalog.GetRequired("coastal-steamer"), 0.0, 0.0);
        MaritimeHitResult leakRes = leakShip.Damage.ApplyDetailedProjectileHit(
            new MaritimeProjectileHit(
                VesselHitZone.Bow, VesselWeaponKind.Cannon20mm, 24.0, 14.0, 0.0, 0.0,
                IsWaterline: true, SideSign: -1.0),
            0.0, leakShip.WorldPosition);
        Assert.Equal(VesselDamageOutcome.FloodingControlled, leakRes.Outcome);
        leakShip.Step(new MaritimeControlInput(0.0, 0.0), ConstantWaterQuery.OpenOcean, 0.0, 0.0, Dt);
        Assert.True(leakShip.Damage.FloodingStabilized);
        Assert.Equal(0.0, leakShip.Damage.ActiveFloodRatePerSec);

        // 6. Fuel fire on an afloat ship promotes to Major Burning Target and resists crew firefighting,
        //    and a sinking oil-tanker BLEVE with ignited oil slick stays a Major Burning Target until sunk.
        var burningFreighter = new MaritimeVesselSim(14, catalog.GetRequired("freighter"), 0.0, 0.0);
        burningFreighter.Damage.ApplyDetailedProjectileHit(
            new MaritimeProjectileHit(
                VesselHitZone.Midships, VesselWeaponKind.Rocket, 40.0, 60.0, 25.0, 10.0,
                IsIncendiary: true, TargetModule: VesselVitalModule.FuelBunker),
            0.0, burningFreighter.WorldPosition);
        Assert.False(burningFreighter.Damage.IsSinking);
        Assert.True(burningFreighter.Damage.IsMajorBurningTarget);
        double fireStart = burningFreighter.Damage.FireIntensity01;
        for (int i = 0; i < 100; i++)
        {
            burningFreighter.Step(new MaritimeControlInput(0.0, 0.0), ConstantWaterQuery.OpenOcean, 0.0, 0.0, Dt);
        }
        Assert.True(burningFreighter.Damage.FireIntensity01 >= fireStart - 0.02);

        var tanker = new MaritimeVesselSim(140, catalog.GetRequired("oil-tanker"), 0.0, 0.0);
        tanker.ApplyProjectileHit(new MaritimeProjectileHit(
            VesselHitZone.Midships, VesselWeaponKind.SkipBomb, 45.0, 260.0, 279.0, 24.0,
            IsIncendiary: true, IsWaterline: true, SideSign: -1.0));
        Assert.True(tanker.Damage.IsSinking);
        Assert.True(tanker.Damage.OilSlickIgnited);
        for (int i = 0; i < 100; i++)
        {
            tanker.Step(new MaritimeControlInput(0.0, 0.0), ConstantWaterQuery.OpenOcean, 0.0, 0.0, Dt);
        }
        Assert.True(tanker.Damage.IsMajorBurningTarget);
        Assert.True(tanker.Damage.FireIntensity01 >= 0.55);

        // 7. Delayed thermal magazine cook-off counts down and detonates catastrophically.
        var cookoffShip = new MaritimeVesselSim(15, catalog.GetRequired("destroyer"), 0.0, 0.0);
        MaritimeHitResult cookRes = cookoffShip.Damage.ApplyDetailedProjectileHit(
            new MaritimeProjectileHit(
                VesselHitZone.Midships, VesselWeaponKind.Rocket, 45.0, 50.0, 18.0, 8.0,
                IsIncendiary: true, TargetModule: VesselVitalModule.Magazine),
            0.0, cookoffShip.WorldPosition);
        Assert.Equal(VesselDamageOutcome.DelayedMagazineCookoff, cookRes.Outcome);
        Assert.InRange(cookoffShip.Damage.DelayedMagazineTimerSec, 8.0, 35.0);
        bool detonated = false;
        for (int i = 0; i < 400; i++)
        {
            cookoffShip.Step(new MaritimeControlInput(0.0, 0.0), ConstantWaterQuery.OpenOcean, 0.0, 0.0, Dt);
            while (cookoffShip.Damage.TryDequeueHazardEvent(out MaritimeHazardEvent evt))
            {
                if (evt.Kind == MaritimeHazardEventKind.MagazineDetonation)
                {
                    detonated = true;
                }
            }
        }
        Assert.True(detonated);
        Assert.True(cookoffShip.IsHullBroken);

        // 8. Instant magazine detonation on heavy armor-defeating hit.
        var instMag = new MaritimeVesselSim(16, catalog.GetRequired("light-cruiser"), 0.0, 0.0);
        MaritimeHitResult instRes = instMag.ApplyDetailedProjectileHit(
            new MaritimeProjectileHit(
                VesselHitZone.Midships, VesselWeaponKind.DirectBomb, 120.0, 600.0, 260.0, 24.0,
                TargetModule: VesselVitalModule.Magazine));
        Assert.True(instRes.TriggeredCatastrophic);
        Assert.True(instMag.IsHullBroken);
        Assert.Equal(SubmarineState.Sinking, instMag.State);
    }

    [Fact]
    public void SlowIntactSinking_vs_FastKeelBreak_TorpedoScaling_And_RuntimeFaction()
    {
        MaritimeVesselCatalog catalog = LoadCatalog();

        // Intact-keel multi-compartment rocket flooding sinks slowly (> 45 s on surface, NOT broken keel).
        var slowShip = new MaritimeVesselSim(20, catalog.GetRequired("freighter"), 0.0, 0.0);
        VesselHitZone[] zones = [VesselHitZone.Bow, VesselHitZone.Midships, VesselHitZone.Stern];
        for (int i = 0; i < 6; i++)
        {
            slowShip.ApplyProjectileHit(new MaritimeProjectileHit(
                zones[i % zones.Length], VesselWeaponKind.Rocket, 45.0, 95.0, 20.0, 10.0, IsWaterline: true, SideSign: 1.0));
        }
        for (int i = 0; i < 400; i++)
        {
            slowShip.Step(new MaritimeControlInput(0.0, 0.0), ConstantWaterQuery.OpenOcean, 0.0, 0.0, Dt);
        }
        Assert.False(slowShip.IsHullBroken);
        Assert.Equal(SubmarineState.Sinking, slowShip.State);
        Assert.Equal(VesselOperationalStatus.SlowlySinking, slowShip.Damage.GetOperationalStatus());

        // One torpedo wrecks a destroyer but a 50,000 t battleship absorbs one torpedo without instant sinking.
        var dd = new MaritimeVesselSim(21, catalog.GetRequired("destroyer"), 0.0, 0.0);
        var bb = new MaritimeVesselSim(22, catalog.GetRequired("battleship-bismarck"), 0.0, 0.0);
        var torp = new MaritimeProjectileHit(
            VesselHitZone.Midships, VesselWeaponKind.Torpedo, 250.0, 650.0, 300.0, 28.0,
            IsWaterline: true, SideSign: -1.0, Filler: ExplosiveFillerKind.Aluminized, IsBelowWaterline: true);
        dd.ApplyProjectileHit(in torp);
        bb.ApplyProjectileHit(in torp);
        Assert.Equal(SubmarineState.Sinking, dd.State);
        Assert.NotEqual(SubmarineState.Sinking, bb.State);
        Assert.InRange(bb.Damage.HullIntegrity01, 0.45, 0.90);

        // RuntimeFaction overrides static catalog faction in AaaMobileMountManager.
        AaaCatalog aaaCatalog = AaaCatalog.LoadFromDirectory(AssetDir("combat"));
        var aaaModel = new AaaBatteryModel([], [], aaaCatalog, seed: 55UL);
        var freighter = new MaritimeVesselSim(23, catalog.GetRequired("freighter"), 0.0, 0.0);
        freighter.RuntimeFaction = VesselFaction.Axis;
        var vessels = new List<MaritimeVesselSim> { freighter };
        ReadOnlySpan<AaaAircraftTarget> alliedTgt =
        [
            new(1u, new Vec3(0.0, 650.0, 240.0), Vec3.Zero, AaaFaction.Allied, WingspanM: 11.0),
        ];
        var fires = new AaaFireRecord[AaaBatteryModel.MaxFireEvents];
        bool firedAtAllied = false;
        for (int i = 0; i < 160; i++)
        {
            aaaModel.StepMobileMounts(0.05, null, null, null, vessels, alliedTgt, 35.0, null, Vec3.Zero);
            int nf = aaaModel.DrainFireEvents(fires);
            if (nf > 0) firedAtAllied = true;
        }
        Assert.True(firedAtAllied, "Allied-catalog ship reassigned to Axis via RuntimeFaction must fire on Allied aircraft.");

        // Zero-alloc check across damaged stepping.
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 200; i++)
            {
                dd.Step(new MaritimeControlInput(0.2, 0.1), ConstantWaterQuery.OpenOcean, 5.0, 90.0, Dt);
                bb.Step(new MaritimeControlInput(0.5, 0.0), ConstantWaterQuery.OpenOcean, 5.0, 90.0, Dt);
            }
        });
        Assert.Equal(0L, alloc);
    }
}
