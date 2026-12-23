using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class ExplosionShockwaveAndCollapseTests
{
    private static Dictionary<string, StoreDefinition> LoadStoreCatalog() =>
        StoreLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"))
            .ToDictionary(s => s.Id, StringComparer.Ordinal);

    private static string StructuresAssetDir()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !Directory.Exists(Path.Combine(dir.FullName, "game", "assets", "structures")))
        {
            dir = dir.Parent;
        }

        Assert.NotNull(dir);
        return Path.Combine(dir!.FullName, "game", "assets", "structures");
    }

    [Fact]
    public void AirburstMedium_ProducesFlakPuffWithZeroCraterZeroGroundDustAndRoundTrips42Bytes()
    {
        Assert.Equal((byte)8, (byte)ImpactMediumKind.Air);

        var airEvt = new DetonationEvent(
            new Vec3(1200.0, -450.0, 4000.0),
            Radius: 18.0,
            ExplosiveKg: 1.4,
            Warhead: WarheadClass.GeneralPurpose,
            Filler: ExplosiveFillerKind.Tnt,
            Medium: ImpactMediumKind.Air);

        DetonationFxProfile p = DetonationFxModel.Compute(in airEvt, relativeHumidity01: 0.65);
        Assert.True(p.IsAirburst);
        Assert.False(p.IsWater);
        Assert.False(p.IsThermite);
        Assert.False(p.IsFuelFire);
        Assert.False(p.HasGroundScour);
        Assert.Equal(0.0, p.GroundDustScale);
        Assert.Equal(0.0, p.CraterDiameterM);
        Assert.Equal(CraterStyleKind.None, p.CraterStyle);
        Assert.Equal(0.0, p.WaterColumnHeightM);
        Assert.True(p.ShockwaveScourRadiusM > 0.0);
        Assert.True(p.FlashDurationSec > 0.0 && p.FlashPeakEnergy > 0.0);
        Assert.True(p.HasIncendiarySparks);
        Assert.Equal(-90.0, p.EjectaConeMinDeg);
        Assert.Equal(90.0, p.EjectaConeMaxDeg);
        Assert.True(p.PlumeHeightM > 0.0);

        // Airbursts must never kindle ground secondary fires.
        SecondaryFireDecision fire = SurfaceFlammabilityModel.Evaluate(
            WarheadClass.IncendiaryOil, ExplosiveFillerKind.HydrocarbonFuel, ImpactMediumKind.Air, 0.0, 0.0, 0.0, fuelMassKg: 500.0);
        Assert.False(fire.CanIgnite);

        // Wire round-trip preserves ImpactMediumKind.Air in exact 42 B TypeStructDetonation packet.
        NetStructureDetonation wire = NetStructureDetonation.FromEvent(in airEvt, isEcef: false);
        byte[] encoded = DestructionNetProtocol.EncodeDetonation(in wire);
        Assert.Equal(DestructionNetProtocol.DetonationExtendedPacketSize, encoded.Length);
        Assert.True(DestructionNetProtocol.TryDecodeDetonation(encoded, out NetStructureDetonation decoded));
        Assert.Equal(ImpactMediumKind.Air, decoded.Medium);
    }

    [Fact]
    public void ShockwaveKinematics_SedovTaylorAcousticArrivalAndOverpressureAreExactAndMonotonic()
    {
        double w = 220.0; // ~SC 500 equivalent TNT kg
        double[] distances = [2.0, 8.0, 25.0, 100.0, 350.0, 1000.0];
        double prevTime = 0.0;
        double prevP = double.PositiveInfinity;

        foreach (double d in distances)
        {
            double tArr = DetonationFxModel.ComputeShockArrivalSec(d, w);
            Assert.True(tArr > prevTime);
            // Supersonic near-field arrives strictly faster than pure 343 m/s acoustic propagation.
            Assert.True(tArr < d / DetonationFxModel.SpeedOfSoundMs);

            // Exact inverse round-trip: ComputeFreeAirShockRadiusAt(ComputeShockArrivalSec(d, w), w) == d.
            double rBack = DetonationFxModel.ComputeFreeAirShockRadiusAt(tArr, w);
            Assert.Equal(d, rBack, 6);

            double pKpa = DetonationFxModel.ComputeOverpressureKpa(d, w);
            Assert.True(pKpa > 0.0 && pKpa < prevP);
            prevTime = tArr;
            prevP = pKpa;
        }

        // Far-field acoustic propagation slope matches 343 m/s.
        double t1000 = DetonationFxModel.ComputeShockArrivalSec(1000.0, w);
        double t1343 = DetonationFxModel.ComputeShockArrivalSec(1343.0, w);
        Assert.Equal(1.0, t1343 - t1000, 6);

        // Hopkinson-Cranz self-similarity: scaling R by 2x and W by 8x gives identical overpressure.
        double p1 = DetonationFxModel.ComputeOverpressureKpa(50.0, 100.0);
        double p8 = DetonationFxModel.ComputeOverpressureKpa(100.0, 800.0);
        Assert.Equal(p1, p8, 9);

        // Finite positive overpressure at epicenter and zero for zero yield.
        Assert.True(double.IsFinite(DetonationFxModel.ComputeOverpressureKpa(0.0, w)));
        Assert.True(DetonationFxModel.ComputeOverpressureKpa(0.0, w) > 5000.0);
        Assert.Equal(0.0, DetonationFxModel.ComputeOverpressureKpa(50.0, 0.0));
        Assert.Equal(1.0, DetonationFxModel.ComputeShockArrivalSec(343.0, 0.0), 9);
    }

    [Fact]
    public void TallboyBuried_TriggersSubterraneanEarthquakeHeaveInsteadOfOverSuppression()
    {
        var cat = LoadStoreCatalog();
        StoreDefinition tallboy = cat["uk-tallboy-12000"];
        Assert.True(tallboy.ExplosiveMassKg >= DetonationFxModel.SubterraneanHeaveMinExplosiveKg);

        var openEvt = new DetonationEvent(Vec3.Zero, tallboy.DamageRadiusM, tallboy.ExplosiveMassKg,
            tallboy.WarheadClass, tallboy.ExplosiveFiller, ImpactMediumKind.SoilGrass,
            tallboy.FuzeDelaySeconds, new Vec3(0, 0, -320), IsBuriedOrInterior: false);
        var buriedEvt = openEvt with { IsBuriedOrInterior = true };

        DetonationFxProfile open = DetonationFxModel.Compute(in openEvt, 0.72);
        DetonationFxProfile heave = DetonationFxModel.Compute(in buriedEvt, 0.72);

        Assert.False(open.IsSubterraneanHeave);
        Assert.True(heave.IsSubterraneanHeave);
        // Suppresses initial prompt actinic flash while boosting seismic ground shockwave, earth column & crater.
        Assert.True(heave.FlashPeakEnergy < open.FlashPeakEnergy * 0.40);
        Assert.True(heave.ShockwaveScourRadiusM > open.ShockwaveScourRadiusM);
        Assert.True(heave.PlumeHeightM > open.PlumeHeightM);
        Assert.True(heave.EjectaHeightM > open.EjectaHeightM * 1.4);
        Assert.True(heave.CraterDiameterM > open.CraterDiameterM * 1.4);
        Assert.True(heave.GroundDustScale > 1.2);
    }

    [Fact]
    public void StrategicHazardResolver_BlevePropagatesNonZeroFuelMassForToweringFireball()
    {
        string dir = StructuresAssetDir();
        HazardPropertyCatalog hazards = HazardPropertyCatalog.LoadFromFile(Path.Combine(dir, "hazard_properties.json"));
        StrategicFacilityCatalog facilities = StrategicFacilityCatalog.LoadFromFile(Path.Combine(dir, "strategic_facilities.json"), hazards);
        StrategicFacilitySpec? refinery = null;
        for (int i = 0; i < facilities.Facilities.Length; i++)
        {
            if (facilities.Facilities[i].Slug == "gelsenkirchen-refinery")
            {
                refinery = facilities.Facilities[i];
                break;
            }
        }
        Assert.NotNull(refinery);

        var resolver = new StrategicHazardResolver([refinery!], [Vec3.Zero], hazards, seed: 42UL);
        Assert.True(resolver.ApplyCannonHit(refinery!.Id, 1, 20.0, isIncendiary: true, rawDamage: 500.0, penetrationMmRha: 18.0));
        Assert.True(resolver.IsComponentBlevePending(0, 1));

        Span<StrategicAircraftBlastHazard> ah = stackalloc StrategicAircraftBlastHazard[2];
        Span<DetonationEvent> dets = stackalloc DetonationEvent[64];
        DetonationEvent? bleveEvt = null;
        for (int i = 0; i < 110 && bleveEvt is null; i++)
        {
            resolver.Step(1.0, 0.0, 0.0, 0.0, ReadOnlySpan<Vec3>.Empty, ah, out _);
            int n = resolver.DrainDetonations(dets);
            for (int k = 0; k < n; k++)
            {
                if (dets[k].EventKind == DetonationEventKind.FuelDeflagration)
                {
                    bleveEvt = dets[k];
                    break;
                }
            }
        }

        Assert.NotNull(bleveEvt);
        Assert.True(bleveEvt!.Value.FuelMassKg >= 1000.0, $"Expected large BLEVE FuelMassKg, got {bleveEvt.Value.FuelMassKg}");

        DetonationFxProfile profile = DetonationFxModel.Compute(bleveEvt.Value, 0.60);
        Assert.True(profile.IsFuelFire);
        Assert.True(profile.FireballDiameterM > 35.0, $"Expected towering BLEVE fireball > 35 m, got {profile.FireballDiameterM}");
        Assert.True(profile.PlumeHeightM > 100.0, $"Expected towering BLEVE plume > 100 m, got {profile.PlumeHeightM}");
        Assert.True(profile.ShockwaveScourRadiusM > 20.0);
    }

    [Fact]
    public void TargetCollapseModel_CoversAllModesDeterministicallyWithDustPeakAndZeroAlloc()
    {
        var seenModes = new HashSet<TargetCollapseMode>();
        (CollapseTargetKind Kind, double H, double Foot, double Dist, ulong Seed)[] cases =
        [
            (CollapseTargetKind.BuildingResidential, 10.0, 8.0, 2.0, 11UL),     // Pancake
            (CollapseTargetKind.BuildingResidential, 14.0, 6.0, 20.0, 12UL),    // DirectionalTopple
            (CollapseTargetKind.BuildingIndustrial, 12.0, 14.0, 18.0, 13UL),    // RoofShear
            (CollapseTargetKind.BridgeSpan, 15.0, 10.0, 12.0, 14UL),            // HingedSpanBuckle
            (CollapseTargetKind.DamBay, 32.0, 12.0, 10.0, 15UL),                // DamMonolithCalve
            (CollapseTargetKind.CrackingTower, 36.0, 4.0, 15.0, 16UL),          // TowerTopple
            (CollapseTargetKind.OilTank, 14.0, 12.0, 10.0, 17UL),               // TankLidLaunch
        ];

        foreach (var c in cases)
        {
            // Blast is west of target => impulse points strictly +East (away from blast).
            TargetCollapsePlan planA = TargetCollapseModel.PlanCollapse(
                c.Kind, targetEastM: c.Dist, targetNorthM: 0.0, c.H, c.Foot,
                blastEastM: 0.0, blastNorthM: 0.0, equivalentTntKg: 250.0, c.Seed);
            TargetCollapsePlan planB = TargetCollapseModel.PlanCollapse(
                c.Kind, targetEastM: c.Dist, targetNorthM: 0.0, c.H, c.Foot,
                blastEastM: 0.0, blastNorthM: 0.0, equivalentTntKg: 250.0, c.Seed);

            Assert.Equal(planA, planB);
            seenModes.Add(planA.Mode);
            Assert.InRange(planA.DurationSec, TargetCollapseModel.MinDurationSec, TargetCollapseModel.MaxDurationSec);
            Assert.True(planA.ImpulseDirEast > 0.99);
            Assert.InRange(planA.RuinRevealStartSec, 0.0, planA.DustCurtainPeakSec);
            Assert.InRange(planA.DustCurtainPeakSec, planA.RuinRevealStartSec, planA.RuinRevealEndSec);

            TargetCollapseSample s0 = TargetCollapseModel.EvaluateCollapse(in planA, 0.0);
            TargetCollapseSample sPeak = TargetCollapseModel.EvaluateCollapse(in planA, planA.DustCurtainPeakSec);
            TargetCollapseSample sEnd = TargetCollapseModel.EvaluateCollapse(in planA, planA.DurationSec);

            Assert.False(s0.IsComplete);
            Assert.Equal(0.0, s0.RuinReveal01);
            Assert.Equal(1.0, sPeak.DustCurtainIntensity01, 6);
            Assert.InRange(sPeak.RuinReveal01, 0.2, 0.9);
            Assert.True(sEnd.IsComplete);
            Assert.Equal(1.0, sEnd.RuinReveal01, 6);
        }

        Assert.Equal(7, seenModes.Count);

        // Hinged bridge half-span: buckles 0° -> 75°, shears free, plunges under gravity.
        HingedSpanCollapsePlan span = TargetCollapseModel.ComputeHingedSpanPlan(halfSpanLengthM: 18.0, deckHeightAboveSurfaceM: 28.0, blastImpulseStrength: 1.5);
        Assert.Equal(TargetCollapseModel.HingedSpanShearAngleRad, span.ShearAngleRad, 9);
        Assert.True(span.PlungeImpactSec > span.ShearTimeSec);
        HingedSpanSample midSpan = TargetCollapseModel.EvaluateHingedSpan(in span, span.ShearTimeSec * 0.5);
        HingedSpanSample postShear = TargetCollapseModel.EvaluateHingedSpan(in span, span.ShearTimeSec + 0.15);
        HingedSpanSample plunged = TargetCollapseModel.EvaluateHingedSpan(in span, span.PlungeImpactSec + 0.1);
        Assert.InRange(midSpan.HingeAngleRad, 0.05, span.ShearAngleRad);
        Assert.False(midSpan.HasShearedFree);
        Assert.True(postShear.HasShearedFree && postShear.DropOffsetM > 0.0);
        Assert.True(plunged.HasPlunged && plunged.PlungeSpeedMs > 10.0);

        // Dam monolith: Torricelli launch speed scales with sqrt(2 g h) (4x head => 2x speed).
        CollapsePieceTrajectory lowHead = TargetCollapseModel.ComputeDamMonolith(0, 8, hydraulicHeadM: 10.0, bayWidthM: 12.0, 1.0, 0.0, 10.0, 55UL);
        CollapsePieceTrajectory highHead = TargetCollapseModel.ComputeDamMonolith(0, 8, hydraulicHeadM: 40.0, bayWidthM: 12.0, 1.0, 0.0, 40.0, 55UL);
        Assert.Equal(2.0, highHead.VelEastMs / lowHead.VelEastMs, 6);
        CollapsePiecePose landedBlock = TargetCollapseModel.EvaluateBallisticPiece(in highHead, highHead.ImpactTimeSec + 1.0);
        Assert.True(landedBlock.HasImpacted);
        Assert.Equal(0.0, landedBlock.OffsetUpM, 9);

        // Tank lid launch: 25..45 m/s vertical skyward launch and ground settle.
        CollapsePieceTrajectory lid = TargetCollapseModel.ComputeTankLidLaunch(12.0, 1.0, 0.0, 2200.0, 99UL);
        Assert.InRange(lid.VelUpMs, 25.0, 45.0);
        CollapsePiecePose lidLanded = TargetCollapseModel.EvaluateBallisticPiece(in lid, lid.ImpactTimeSec + 0.5);
        Assert.True(lidLanded.HasImpacted);
        Assert.Equal(0.0, lidLanded.OffsetUpM, 9);

        // Zero-allocation verification across collapse planning, evaluation, span & monolith math.
        double sink = 0.0;
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 500; i++)
            {
                TargetCollapsePlan p = TargetCollapseModel.PlanCollapse(
                    CollapseTargetKind.BuildingResidential, 20.0, 5.0, 12.0, 6.0, 0.0, 0.0, 250.0, (ulong)i);
                TargetCollapseSample s = TargetCollapseModel.EvaluateCollapse(in p, 0.6);
                HingedSpanCollapsePlan hs = TargetCollapseModel.ComputeHingedSpanPlan(16.0, 22.0, 1.2);
                HingedSpanSample hss = TargetCollapseModel.EvaluateHingedSpan(in hs, 0.8);
                CollapsePieceTrajectory dm = TargetCollapseModel.ComputeDamMonolith(i & 7, 8, 25.0, 14.0, 1.0, 0.0, 25.0, (ulong)i);
                CollapsePiecePose dmp = TargetCollapseModel.EvaluateBallisticPiece(in dm, 1.2);
                sink += s.SinkOffsetM + hss.HingeAngleRad + dmp.OffsetEastM
                    + DetonationFxModel.ComputeShockArrivalSec(120.0, 250.0)
                    + DetonationFxModel.ComputeOverpressureKpa(120.0, 250.0);
            }
        });
        Assert.Equal(0L, alloc);
        Assert.True(double.IsFinite(sink));
    }
}
