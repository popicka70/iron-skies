using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Verification suite for Spec 0160 §2 / ADR-0068 Pillar 5 OBB blast &amp; flak shrapnel integration:
/// directional bomb/flak hits into 32-part + subsystem OBBs, tank puncture &amp; fire ignition,
/// zero glycol leaks on air-cooled radials (fw190-a8, b17g) and jets (ar234-b2), legacy scalar
/// fallback preservation, and 0 B allocation.
/// </summary>
public sealed class BlastShrapnelDamageTests
{
    private readonly ITestOutputHelper _output;

    public BlastShrapnelDamageTests(ITestOutputHelper output) => _output = output;

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static string CombatAssetDir()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !Directory.Exists(Path.Combine(dir.FullName, "game", "assets", "combat")))
        {
            dir = dir.Parent;
        }
        Assert.NotNull(dir);
        return Path.Combine(dir!.FullName, "game", "assets", "combat");
    }

    [Fact]
    public void ApplyBlastShrapnel_DamagesAspectFacingWingAndTailPartsMoreThanShieldedSide()
    {
        AircraftDefinition spit = Load("spitfire-mk9");
        var layout = AirframeHitboxLayout.FromDefinition(spit);

        // 1. Port-side blast (-Y): port wing & aileron take heavy damage while starboard outer wing stays shielded.
        var portAf = new AirframeDamageState(spit.EngineCount);
        portAf.ConfigureAircraftTopology(spit, layout);
        var rngPort = new DeterministicRandom(0xB1A5_7001UL);
        bool portHit = BallisticHitResolver.ApplyBlastShrapnel(
            layout, portAf, new Vec3(0.0, -7.5, 0.0), explosiveMassKg: 4.5, distanceM: 7.5, radiusM: 32.0, ref rngPort);
        Assert.True(portHit);

        double portWingLoss = (1.0 - portAf.GetIntegrity(AirframePartId.WingOuterL))
            + (1.0 - portAf.GetIntegrity(AirframePartId.WingInnerL));
        double stbdWingLoss = (1.0 - portAf.GetIntegrity(AirframePartId.WingOuterR))
            + (1.0 - portAf.GetIntegrity(AirframePartId.WingInnerR));
        Assert.True(portWingLoss > 0.15, $"Expected significant port wing damage, got {portWingLoss:F3}");
        Assert.True(portWingLoss > stbdWingLoss * 2.0,
            $"Port wing loss ({portWingLoss:F3}) should greatly exceed shielded starboard loss ({stbdWingLoss:F3})");

        // 2. Tail-side blast (-X): rear fuselage & empennage take heavy damage while nose engine stays shielded.
        var tailAf = new AirframeDamageState(spit.EngineCount);
        tailAf.ConfigureAircraftTopology(spit, layout);
        var rngTail = new DeterministicRandom(0xB1A5_7002UL);
        bool tailHit = BallisticHitResolver.ApplyBlastShrapnel(
            layout, tailAf, new Vec3(-7.0, 0.0, 0.0), explosiveMassKg: 4.5, distanceM: 7.0, radiusM: 32.0, ref rngTail);
        Assert.True(tailHit);

        double tailLoss = (1.0 - tailAf.GetIntegrity(AirframePartId.FuselageRear))
            + (1.0 - tailAf.GetIntegrity(AirframePartId.Fin))
            + (1.0 - tailAf.GetIntegrity(AirframePartId.TailplaneL))
            + (1.0 - tailAf.GetIntegrity(AirframePartId.TailplaneR));
        double noseLoss = 1.0 - tailAf.GetIntegrity(AirframePartId.Engine0);
        Assert.True(tailLoss > 0.20, $"Expected significant empennage damage, got {tailLoss:F3}");
        Assert.True(tailLoss > noseLoss * 2.0,
            $"Empennage loss ({tailLoss:F3}) should greatly exceed shielded nose loss ({noseLoss:F3})");
    }

    [Fact]
    public void ApplyBlastShrapnel_ZeroGlycolLeaksOnAirCooledRadialsAndJets_ButLiquidCooledLeaks()
    {
        Vec3[] aspects =
        [
            new(5.0, 0.0, 0.0),
            new(2.0, -5.0, 0.5),
            new(2.0, 5.0, 0.5),
            new(0.0, 0.0, 4.0),
        ];

        // Air-cooled radials: Fw 190 A-8 and B-17G must NEVER produce a glycol/coolant leak!
        foreach (string radialId in new[] { "fw190-a8", "b17g" })
        {
            AircraftDefinition def = Load(radialId);
            var layout = AirframeHitboxLayout.FromDefinition(def);
            var af = new AirframeDamageState(def.EngineCount);
            af.ConfigureAircraftTopology(def, layout);
            var rng = new DeterministicRandom(0xB1A5_8800UL);

            for (int a = 0; a < aspects.Length; a++)
            {
                BallisticHitResolver.ApplyBlastShrapnel(
                    layout, af, aspects[a], explosiveMassKg: 8.0, distanceM: aspects[a].Length, radiusM: 35.0, ref rng);
            }

            bool anyRadialEngineEffect = false;
            for (int e = 0; e < def.EngineCount; e++)
            {
                Assert.Equal(CoolingType.AirRadial, af.EngineCoolingTypeAt(e));
                Assert.Equal(0.0, af.EngineCoolantLeakRateAt(e));
                Assert.Equal(1.0, af.EngineCoolantAt(e));
                if (af.EngineDeadCylindersAt(e) > 0 || af.EngineBaffleIntegrityAt(e) < 1.0 || af.EngineOilLeakRateAt(e) > 0.0)
                {
                    anyRadialEngineEffect = true;
                }
            }
            Assert.True(anyRadialEngineEffect, $"Expected radial-authentic engine damage on {radialId}.");
        }

        // Axial turbojet: Ar 234 B-2 must also have 0 glycol leaks.
        AircraftDefinition ar234 = Load("ar234-b2");
        var jetLayout = AirframeHitboxLayout.FromDefinition(ar234);
        var jetAf = new AirframeDamageState(ar234.EngineCount);
        jetAf.ConfigureAircraftTopology(ar234, jetLayout);
        var rngJet = new DeterministicRandom(0xB1A5_8801UL);
        for (int a = 0; a < aspects.Length; a++)
        {
            BallisticHitResolver.ApplyBlastShrapnel(
                jetLayout, jetAf, aspects[a], explosiveMassKg: 8.0, distanceM: aspects[a].Length, radiusM: 35.0, ref rngJet);
        }
        for (int e = 0; e < ar234.EngineCount; e++)
        {
            Assert.Equal(0.0, jetAf.EngineCoolantLeakRateAt(e));
            Assert.Equal(1.0, jetAf.EngineCoolantAt(e));
        }

        // Liquid-cooled Spitfire Mk IX MUST suffer coolant leak under close blast!
        AircraftDefinition spit = Load("spitfire-mk9");
        var spitLayout = AirframeHitboxLayout.FromDefinition(spit);
        var spitAf = new AirframeDamageState(spit.EngineCount);
        spitAf.ConfigureAircraftTopology(spit, spitLayout);
        var rngSpit = new DeterministicRandom(0xB1A5_8802UL);
        for (int a = 0; a < aspects.Length; a++)
        {
            BallisticHitResolver.ApplyBlastShrapnel(
                spitLayout, spitAf, aspects[a], explosiveMassKg: 8.0, distanceM: aspects[a].Length, radiusM: 35.0, ref rngSpit);
        }
        Assert.True(spitAf.EngineCoolantLeakRateAt(0) > 0.0, "Liquid-cooled Spitfire Mk IX should suffer coolant leak from close blasts.");
    }

    [Fact]
    public void ApplyBlastShrapnel_PuncturesExposedFuelTanksAndIgnitesFire()
    {
        AircraftDefinition b17 = Load("b17g");
        var layout = AirframeHitboxLayout.FromDefinition(b17);

        bool anyTankPunctured = false;
        bool anyFireIgnited = false;
        for (ulong seed = 1; seed <= 12; seed++)
        {
            var af = new AirframeDamageState(b17.EngineCount);
            af.ConfigureAircraftTopology(b17, layout);
            // Half-full wing tanks expose flammable ullage + liquid fuel for Spec 0159 fire/explosion checks.
            af.SetZoneFuelFraction(1, 0.55);
            af.SetZoneFuelFraction(2, 0.55);
            var rng = new DeterministicRandom(0xF18E_0160_0000UL + seed);

            BallisticHitResolver.ApplyBlastShrapnel(
                layout, af, new Vec3(0.0, -5.0, 1.5), explosiveMassKg: 25.0, distanceM: 5.2, radiusM: 40.0, ref rng);

            if (af.TankLeakAreaCm2(1) > 0.0 || af.TankLeakAreaCm2(0) > 0.0 || af.TankLeakAreaCm2(2) > 0.0)
            {
                anyTankPunctured = true;
            }
            if (af.MaxFireIntensity() > 0.0 || (af.BurningMask & 0x7Fu) != 0u)
            {
                anyFireIgnited = true;
            }
            if (anyTankPunctured && anyFireIgnited)
            {
                break;
            }
        }

        Assert.True(anyTankPunctured, "Close explosive blast must puncture exposed wing/center fuel tanks.");
        Assert.True(anyFireIgnited, "Close explosive blast must ignite Spec 0159 aircraft fire.");
    }

    [Fact]
    public void StoreSystemDetonate_RoutesObbTargetsIntoBlastShrapnel_AndPreservesScalarFallback()
    {
        var bomb = new StoreDefinition
        {
            Id = "test-250kg-gp",
            DisplayName = "Test 250 kg GP",
            Kind = StoreKind.Bomb,
            MassKg = 250.0,
            ReferenceAreaM2 = 0.08,
            ExplosiveMassKg = 125.0,
            DamageRadiusM = 50.0,
            WarheadClass = WarheadClass.GeneralPurpose,
        };
        var loadout = new LoadoutDefinition
        {
            Name = "bomb-test",
            Stations = [new StoreStation { StoreId = bomb.Id, PositionBody = Vec3.Zero, Count = 1 }],
        };
        var catalogue = new Dictionary<string, StoreDefinition>(StringComparer.Ordinal) { [bomb.Id] = bomb };
        var stores = new StoreSystem(loadout, catalogue);

        AircraftDefinition fw = Load("fw190-a8");
        var fwLayout = AirframeHitboxLayout.FromDefinition(fw);
        var fwAf = new AirframeDamageState(fw.EngineCount);
        fwAf.ConfigureAircraftTopology(fw, fwLayout);

        var obbTarget = new DamageTarget
        {
            Position = new Vec3(0.0, -14.0, 2.0),
            Orientation = Quat.Identity,
            MaxHealth = fw.StructuralHealth,
            Health = fw.StructuralHealth,
            HitboxLayout = fwLayout,
            AirframeDamage = fwAf,
            Static = false,
        };
        var scalarTarget = new DamageTarget
        {
            Position = new Vec3(0.0, 25.0, 0.0),
            MaxHealth = 2000.0,
            Health = 2000.0,
            Static = true,
        };

        stores.AddTarget(obbTarget);
        stores.AddTarget(scalarTarget);

        // Release bomb at 20 m AGL straight over origin and step until ground detonation.
        FlatGround ground = FlatGround.Instance;
        stores.Step(release: true, jettison: false, Quat.Identity, new Vec3(0.0, 0.0, 20.0), Vec3.Zero, ground, 1.0 / 60.0);
        bool detonated = false;
        for (int step = 0; step < 300; step++)
        {
            stores.Step(release: false, jettison: false, Quat.Identity, new Vec3(0.0, 0.0, 20.0), Vec3.Zero, ground, 1.0 / 60.0);
            if (stores.DetonationCount > 0)
            {
                detonated = true;
                break;
            }
        }

        Assert.True(detonated, "Bomb should detonate on ground contact.");
        Assert.False(fwAf.IsIntact, "OBB target AirframeDamageState should record real structural/shrapnel blast damage.");
        Assert.True(obbTarget.Health < obbTarget.MaxHealth, "OBB target health should drop.");
        Assert.Equal(0.0, fwAf.EngineCoolantLeakRateAt(0)); // Fw 190 A-8 is air-cooled radial!

        // Legacy scalar target at 25 m from 50 m radius bomb: exact 50% falloff = 125 * 12 * 0.5 = 750 damage -> 1250 HP.
        double expectedScalarHp = 2000.0 - (125.0 * StoreSystem.DamagePerKgExplosive) * (1.0 - 25.0 / 50.0);
        Assert.InRange(scalarTarget.Health, expectedScalarHp - 2.0, expectedScalarHp + 2.0);
    }

    [Fact]
    public void AaaBatteryModel_FlakAirburst_ResolvesIntoObbHitboxesWithZeroRadialGlycolLeak()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        AaaSiteSpec site = new()
        {
            Id = 601,
            Slug = "obb-flak-test",
            Name = "OBB Flak Test",
            Theatre = "test",
            Faction = AaaFaction.Axis,
            SectorId = "test",
            Units =
            [
                new AaaSiteUnitPlacement { EquipmentId = "wurzburg", OffsetEastM = 0, OffsetNorthM = 0, Revetment = false },
                new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = 15, OffsetNorthM = 0, Revetment = false },
            ],
        };

        var model = new AaaBatteryModel([site], [Vec3.Zero], catalog, seed: 202UL);
        Vec3 initPos = new(4200.0, 0.0, 4800.0);
        Vec3 initVel = new(-110.0, 0.0, 0.0);

        Span<AaaFireRecord> fires = stackalloc AaaFireRecord[AaaBatteryModel.MaxFireEvents];
        Span<AaaAirframeDamageEvent> dmgs = stackalloc AaaAirframeDamageEvent[AaaBatteryModel.MaxDamageEvents];

        Vec3 burstPos = Vec3.Zero;
        bool fired = false;
        ReadOnlySpan<AaaAircraftTarget> acquireTarget = [new(1u, initPos, initVel, AaaFaction.Allied)];
        for (int i = 0; i < 40 && !fired; i++)
        {
            model.Step(0.5, acquireTarget, 30.0, null, Vec3.Zero);
            int nf = model.DrainFireEvents(fires);
            for (int f = 0; f < nf; f++)
            {
                if (fires[f].Kind == AaaFireEventKind.HeavyMuzzleFire)
                {
                    fired = true;
                }
            }
            if (fired)
            {
                for (int slot = 0; slot < model.ProjectileSlotCount; slot++)
                {
                    if (model.TryGetActiveProjectile(slot, out AaaProjectileSnapshot snap)
                        && snap.Kind == AaaProjectileKind.HeavyTimed)
                    {
                        burstPos = snap.PlannedBurstPosition;
                        break;
                    }
                }
            }
        }
        Assert.True(fired, "88 mm battery should fire heavy airburst shell.");
        Assert.True(burstPos.Length > 1000.0);

        AircraftDefinition fw = Load("fw190-a8");
        var fwLayout = AirframeHitboxLayout.FromDefinition(fw);
        var fwAf = new AirframeDamageState(fw.EngineCount);
        fwAf.ConfigureAircraftTopology(fw, fwLayout);

        // Place Fw 190 A-8 6 m starboard of the flak burst (burst is off port wing, -Y in body frame).
        ReadOnlySpan<AaaAircraftTarget> obbTarget =
        [
            new(42u, burstPos + new Vec3(0.0, 6.0, 0.0), Vec3.Zero, AaaFaction.Allied,
                Quat.Identity, fwLayout, fwAf),
        ];

        bool damaged = false;
        for (int i = 0; i < 80 && !damaged; i++)
        {
            model.Step(0.5, obbTarget, 30.0, null, Vec3.Zero);
            int nd = model.DrainDamageEvents(dmgs);
            for (int d = 0; d < nd; d++)
            {
                if (dmgs[d].AircraftId == 42u)
                {
                    Assert.True(dmgs[d].AppliedToAirframe);
                    damaged = true;
                    break;
                }
            }
        }

        Assert.True(damaged, "Pending 88 mm flak burst should detonate and hit OBB aircraft target.");
        Assert.False(fwAf.IsIntact, "Flak airburst must damage real 32-part OBB volumes.");
        Assert.Equal(0.0, fwAf.EngineCoolantLeakRateAt(0));
        Assert.Equal(1.0, fwAf.EngineCoolantAt(0));

        // Verify shared engine-free LivingWorld hazard helper also routes through OBBs deterministically.
        var fwAf2 = new AirframeDamageState(fw.EngineCount);
        fwAf2.ConfigureAircraftTopology(fw, fwLayout);
        Assert.True(AaaBatteryModel.ApplyAirframeHazardShrapnel(
            fwLayout, fwAf2, Vec3.Zero, Quat.Identity, new Vec3(0.0, -8.0, 0.0), 0.35));
        Assert.False(fwAf2.IsIntact);
        Assert.Equal(0.0, fwAf2.EngineCoolantLeakRateAt(0));
    }

    [Fact]
    public void ApplyBlastShrapnel_IsDeterministicAndAllocatesZeroBytes()
    {
        AircraftDefinition b17 = Load("b17g");
        var layout = AirframeHitboxLayout.FromDefinition(b17);

        var afA = new AirframeDamageState(b17.EngineCount);
        var afB = new AirframeDamageState(b17.EngineCount);
        afA.ConfigureAircraftTopology(b17, layout);
        afB.ConfigureAircraftTopology(b17, layout);
        var rngA = new DeterministicRandom(0x1234_5678_9ABCUL);
        var rngB = new DeterministicRandom(0x1234_5678_9ABCUL);

        BallisticHitResolver.ApplyBlastShrapnel(layout, afA, new Vec3(2.0, -6.0, 1.0), 12.0, 6.4, 38.0, ref rngA);
        BallisticHitResolver.ApplyBlastShrapnel(layout, afB, new Vec3(2.0, -6.0, 1.0), 12.0, 6.4, 38.0, ref rngB);

        Assert.Equal(afA.Revision, afB.Revision);
        Assert.Equal(afA.DetachedMask, afB.DetachedMask);
        Assert.Equal(afA.BurningMask, afB.BurningMask);
        for (int p = 0; p < AirframePartHierarchy.PartCount; p++)
        {
            Assert.Equal(afA.GetIntegrity((AirframePartId)p), afB.GetIntegrity((AirframePartId)p));
        }

        // Strict 0 B allocation probe.
        var afAlloc = new AirframeDamageState(b17.EngineCount);
        afAlloc.ConfigureAircraftTopology(b17, layout);
        var rngAlloc = new DeterministicRandom(0x9999UL);
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            afAlloc.Reset();
            BallisticHitResolver.ApplyBlastShrapnel(layout, afAlloc, new Vec3(2.0, -6.0, 1.0), 12.0, 6.4, 38.0, ref rngAlloc);
        });

        _output.WriteLine($"ApplyBlastShrapnel allocation probe: {allocated} B");
        Assert.Equal(0L, allocated);
    }
}
