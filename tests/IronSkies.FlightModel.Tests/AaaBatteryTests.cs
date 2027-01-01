using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class AaaBatteryTests
{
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
    public void Catalog_LoadsCanonicalEquipmentAndFiltersByMissionDate()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());

        Assert.Equal(31, catalog.Equipment.Length);
        Assert.True(catalog.TryGetEquipment("90mm-m1", out _));
        Assert.True(catalog.TryGetEquipment("qf-4in", out AaaEquipmentSpec? naval));
        Assert.True(naval!.MountsOnMobile);
        Assert.True(catalog.TryGetEquipment("flak-88-36", out _));
        Assert.True(catalog.TryGetEquipment("flakvierling-20mm", out _));
        Assert.True(catalog.TryGetEquipment("wurzburg-riese", out _));
        Assert.True(catalog.TryGetEquipment("scr-584", out _));
        Assert.True(catalog.TryGetEquipment("barrage-balloon", out _));

        var early = new List<AaaSiteSpec>();
        catalog.GetActiveSites(new MissionDate(1940, 6, 1), early);
        Assert.DoesNotContain(early, s => s.Slug == "normandy-beachhead-aaa");

        var ddayPlus = new List<AaaSiteSpec>();
        catalog.GetActiveSites(new MissionDate(1944, 6, 12), ddayPlus);
        Assert.Contains(ddayPlus, s => s.Slug == "normandy-beachhead-aaa");
        Assert.Contains(ddayPlus, s => s.Slug == "duisburg-ruhr-belt");
    }

    [Fact]
    public void BallisticsSolver_DispersionFollowsSensorTiersStrictly()
    {
        double radarMin = AaaBallisticsSolver.ComputeDispersionSigmaM(AaaSensorTier.FireControlRadar, 1000.0);
        double radarMax = AaaBallisticsSolver.ComputeDispersionSigmaM(AaaSensorTier.FireControlRadar, 11000.0);
        double optMin = AaaBallisticsSolver.ComputeDispersionSigmaM(AaaSensorTier.OpticalDirector, 1000.0);
        double optMax = AaaBallisticsSolver.ComputeDispersionSigmaM(AaaSensorTier.OpticalDirector, 11000.0);
        double barMin = AaaBallisticsSolver.ComputeDispersionSigmaM(AaaSensorTier.DegradedBarrage, 1000.0);
        double barMax = AaaBallisticsSolver.ComputeDispersionSigmaM(AaaSensorTier.DegradedBarrage, 11000.0);

        Assert.InRange(radarMin, 18.0, 35.0);
        Assert.InRange(radarMax, 18.0, 35.0);
        Assert.InRange(optMin, 35.0, 55.0);
        Assert.InRange(optMax, 35.0, 55.0);
        Assert.InRange(barMin, 90.0, 160.0);
        Assert.InRange(barMax, 90.0, 160.0);
        Assert.True(radarMax <= optMin);
        Assert.True(optMax < barMin);
    }

    [Fact]
    public void BallisticsSolver_ManeuveringDefeatsTimedFuzeFlak()
    {
        Vec3 gunPos = Vec3.Zero;
        Vec3 tgtPos = new(4500.0, 0.0, 5200.0);
        Vec3 tgtVel = new(-120.0, 0.0, 0.0);
        Vec3 wind = new(8.0, 4.0, 0.0);

        AaaInterceptSolution sol = AaaBallisticsSolver.SolveIntercept(
            gunPos, tgtPos, tgtVel, wind,
            muzzleVelocityMs: 820.0,
            dragPerMeter: 0.000042,
            minRangeM: 900.0,
            maxRangeM: 10500.0,
            minAltM: 400.0,
            maxAltM: 9800.0,
            isHeavyTimedFuze: true,
            sensorTier: AaaSensorTier.FireControlRadar);

        Assert.True(sol.Valid);
        Assert.InRange(sol.FlightTimeSeconds, 8.0, 22.0);

        Vec3 straightAtBurst = tgtPos + tgtVel * sol.FlightTimeSeconds;
        double straightDmg = AaaBallisticsSolver.EvaluateAirburstShrapnel(
            sol.AimPoint, straightAtBurst, 45.0, 90.0, 0.42, out double straightDist, out _);
        Assert.True(straightDist < 1.0);
        Assert.True(straightDmg > 0.35);

        // Hard lateral + dive jink during the 8-18 s flight time opens miss distance past 90 m.
        Vec3 evadedPos = straightAtBurst + new Vec3(0.0, 180.0, -120.0);
        double evadedDmg = AaaBallisticsSolver.EvaluateAirburstShrapnel(
            sol.AimPoint, evadedPos, 45.0, 90.0, 0.42, out double evadedDist, out _);
        Assert.True(evadedDist > 90.0);
        Assert.Equal(0.0, evadedDmg);
    }

    [Fact]
    public void BatteryModel_SensorDegradationCloudOcclusionAndSearchlightKills()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        AaaSiteSpec site = new()
        {
            Id = 500,
            Slug = "test-site",
            Name = "Test Site",
            Theatre = "test",
            Faction = AaaFaction.Axis,
            SectorId = "test",
            Units =
            [
                new AaaSiteUnitPlacement { EquipmentId = "wurzburg", OffsetEastM = 0, OffsetNorthM = 0, Revetment = false },
                new AaaSiteUnitPlacement { EquipmentId = "kommandogeraet-40", OffsetEastM = 20, OffsetNorthM = 0, Revetment = false },
                new AaaSiteUnitPlacement { EquipmentId = "flakscheinwerfer-150", OffsetEastM = 40, OffsetNorthM = 0, Revetment = false },
                new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = 60, OffsetNorthM = 0, Revetment = true },
            ],
        };

        var model = new AaaBatteryModel([site], [Vec3.Zero], catalog);
        Vec3 target = new(3500.0, 0.0, 5000.0);
        var overcast = new Overcast();

        // Day overcast: radar still tracks -> FireControlRadar.
        AaaSensorState s1 = model.EvaluateSensors(0, target, 30.0, overcast);
        Assert.Equal(AaaSensorTier.FireControlRadar, s1.EffectiveTier);

        // Kill radar -> day clear uses OpticalDirector, day overcast drops to DegradedBarrage.
        Assert.True(model.ApplyUnitDamage(500, 0, 500.0, 20.0, 15.0, isDirectHit: true, out AaaUnitState radState));
        Assert.Equal(AaaUnitState.Destroyed, radState);

        AaaSensorState sClearDay = model.EvaluateSensors(0, target, 30.0, null);
        Assert.Equal(AaaSensorTier.OpticalDirector, sClearDay.EffectiveTier);

        AaaSensorState sCloudDay = model.EvaluateSensors(0, target, 30.0, overcast);
        Assert.Equal(AaaSensorTier.DegradedBarrage, sCloudDay.EffectiveTier);

        // Clear night with searchlight intact restores OpticalDirector tracking tier (Spec 0162, never FireControlRadar).
        AaaSensorState sNightLit = model.EvaluateSensors(0, target, -15.0, null);
        Assert.True(sNightLit.HasSearchlightLock);
        Assert.Equal(AaaSensorTier.OpticalDirector, sNightLit.EffectiveTier);

        // Kill searchlight -> night falls back to DegradedBarrage.
        Assert.True(model.ApplyUnitDamage(500, 2, 500.0, 12.7, 10.0, isDirectHit: true, out AaaUnitState lampState));
        Assert.Equal(AaaUnitState.Destroyed, lampState);

        AaaSensorState sNightDark = model.EvaluateSensors(0, target, -15.0, null);
        Assert.False(sNightDark.HasSearchlightLock);
        Assert.Equal(AaaSensorTier.DegradedBarrage, sNightDark.EffectiveTier);
    }

    [Fact]
    public void BatteryModel_CrewSuppressionRevetmentShieldingAndCookOff()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        AaaSiteSpec site = new()
        {
            Id = 501,
            Slug = "suppression-test",
            Name = "Suppression Test",
            Theatre = "test",
            Faction = AaaFaction.Axis,
            SectorId = "test",
            Units =
            [
                new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = 0, OffsetNorthM = 0, Revetment = true },
                new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = 30, OffsetNorthM = 0, Revetment = false },
            ],
        };

        var model = new AaaBatteryModel([site], [Vec3.Zero], catalog);

        // Indirect blast damages revetted unit less than unrevetted unit (45% shielding: 55 vs 100 dmg on 420 HP).
        model.ApplyUnitDamage(501, 0, 100.0, 100.0, 25.0, isDirectHit: false, out _);
        model.ApplyUnitDamage(501, 1, 100.0, 100.0, 25.0, isDirectHit: false, out _);
        Assert.Equal(365.0, model.GetUnitHp(0, 0), 3);
        Assert.Equal(320.0, model.GetUnitHp(0, 1), 3);
        Assert.Equal(AaaUnitState.Intact, model.GetUnitState(0, 0));   // 365/420 = 86.9% >= 85%
        Assert.Equal(AaaUnitState.Damaged, model.GetUnitState(0, 1));  // 320/420 = 76.2% < 85%

        // MG strafing suppresses crew for 8-15 s.
        model.ApplyUnitDamage(501, 0, 20.0, 12.7, 10.0, isDirectHit: true, out AaaUnitState supState);
        model.ApplyUnitDamage(501, 0, 20.0, 12.7, 10.0, isDirectHit: true, out supState);
        Assert.Equal(AaaUnitState.Suppressed, supState);

        // Destroying unit with ready ammo emits secondary cook-off event.
        model.ApplyUnitDamage(501, 1, 1000.0, 20.0, 20.0, isDirectHit: true, out AaaUnitState deadState);
        Assert.Equal(AaaUnitState.Destroyed, deadState);
        Span<AaaCookOffEvent> cooks = stackalloc AaaCookOffEvent[4];
        int n = model.DrainCookOffEvents(cooks);
        Assert.Equal(1, n);
        Assert.InRange(cooks[0].EquivalentTntKg, 12.0, 65.0);
    }

    [Fact]
    public void AaaNetProtocol_RoundTripsSiteStatesAckAnd18ByteFireEvent()
    {
        Span<AaaUnitState> unitStates = [AaaUnitState.Intact, AaaUnitState.Suppressed, AaaUnitState.Damaged, AaaUnitState.Destroyed, AaaUnitState.Suppressed];
        AaaNetProtocol.PackUnitStates(unitStates, out byte count, out ulong low, out ulong high);
        var entries = new AaaSiteNetEntry[] { new(1003, 7, count, low, high) };

        Span<byte> buf = stackalloc byte[AaaNetProtocol.MaxSiteStatePacketSize];
        int written = AaaNetProtocol.EncodeSiteStates(12345u, 9, isEcef: true, entries, buf, out int sitesWritten);
        Assert.Equal(1, sitesWritten);
        Assert.True(written <= AaaNetProtocol.MaxSiteStatePacketSize);

        Span<AaaSiteNetEntry> decoded = stackalloc AaaSiteNetEntry[8];
        Assert.True(AaaNetProtocol.TryDecodeSiteStates(buf[..written], decoded, out uint tick, out ushort rev, out bool isAck, out bool isEcef, out int entryCount));
        Assert.Equal(12345u, tick);
        Assert.Equal((ushort)9, rev);
        Assert.False(isAck);
        Assert.True(isEcef);
        Assert.Equal(1, entryCount);
        for (int i = 0; i < unitStates.Length; i++)
        {
            Assert.Equal(unitStates[i], AaaNetProtocol.UnpackUnitState(in decoded[0], i));
        }

        int ackLen = AaaNetProtocol.EncodeSiteStateAck(12345u, 9, buf);
        Assert.True(AaaNetProtocol.TryDecodeSiteStates(buf[..ackLen], decoded, out _, out ushort ackRev, out bool ackFlag, out _, out int ackCount));
        Assert.True(ackFlag);
        Assert.Equal((ushort)9, ackRev);
        Assert.Equal(0, ackCount);

        var fire = new AaaFireNetEvent(1003, 4, AaaFireEventKind.HeavyAirburst, IsEcef: true, RadiusCode: 2, Seed: 0xAB, new Vec3(4012345.5, -123456.25, 4876543.75));
        Span<byte> fbuf = stackalloc byte[AaaNetProtocol.FireEventPacketSize];
        int fLen = AaaNetProtocol.EncodeFireEvent(in fire, fbuf);
        Assert.Equal(18, fLen);
        Assert.True(AaaNetProtocol.TryDecodeFireEvent(fbuf, out AaaFireNetEvent decodedFire));
        Assert.Equal(fire.SiteId, decodedFire.SiteId);
        Assert.Equal(fire.UnitIndex, decodedFire.UnitIndex);
        Assert.Equal(fire.Kind, decodedFire.Kind);
        Assert.Equal(fire.Seed, decodedFire.Seed);
        Assert.True(decodedFire.IsEcef);
        Assert.True((decodedFire.Position - fire.Position).Length <= 0.25);
    }

    [Fact]
    public void BatteryModel_IsDeterministicAndAllocatesZeroBytesPerTick()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        AaaSiteSpec site = catalog.Sites[2];
        var a = new AaaBatteryModel([site], [Vec3.Zero], catalog, seed: 42UL);
        var b = new AaaBatteryModel([site], [Vec3.Zero], catalog, seed: 42UL);
        ReadOnlySpan<AaaAircraftTarget> targets = [new(1u, new Vec3(3800.0, 400.0, 4500.0), new Vec3(-110.0, 0.0, 0.0), AaaFaction.Allied)];
        Vec3 wind = new(5.0, 2.0, 0.0);

        // Warm up JIT.
        a.Step(0.5, targets, 25.0, null, wind);
        b.Step(0.5, targets, 25.0, null, wind);

        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 40; i++)
        {
            a.Step(0.5, targets, 25.0, null, wind);
        }
        long after = GC.GetAllocatedBytesForCurrentThread();
        Assert.Equal(0L, after - before);

        for (int i = 0; i < 40; i++)
        {
            b.Step(0.5, targets, 25.0, null, wind);
        }

        Span<AaaFireRecord> fa = stackalloc AaaFireRecord[AaaBatteryModel.MaxFireEvents];
        Span<AaaFireRecord> fb = stackalloc AaaFireRecord[AaaBatteryModel.MaxFireEvents];
        int na = a.DrainFireEvents(fa);
        int nb = b.DrainFireEvents(fb);
        Assert.Equal(na, nb);
        Assert.True(na > 0);
        for (int i = 0; i < na; i++)
        {
            Assert.Equal(fa[i], fb[i]);
        }
    }

    [Fact]
    public void BatteryModel_DoesNotAimAtFriendlies_ButFlakBurstDamagesFriendlyInRadius()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        AaaSiteSpec site = new()
        {
            Id = 502,
            Slug = "friendly-fire-flak",
            Name = "Friendly Fire Flak Test",
            Theatre = "test",
            Faction = AaaFaction.Axis,
            SectorId = "test",
            Units =
            [
                new AaaSiteUnitPlacement { EquipmentId = "wurzburg", OffsetEastM = 0, OffsetNorthM = 0, Revetment = false },
                new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = 20, OffsetNorthM = 0, Revetment = false },
            ],
        };

        Vec3 wind = Vec3.Zero;

        // (a) Only friendly aircraft in range -> battery never alerts or fires.
        var friendlyOnlyModel = new AaaBatteryModel([site], [Vec3.Zero], catalog, seed: 101UL);
        ReadOnlySpan<AaaAircraftTarget> onlyFriendly =
        [
            new(1u, new Vec3(3500.0, 0.0, 4500.0), new Vec3(-100.0, 0.0, 0.0), AaaFaction.Axis),
        ];
        Span<AaaFireRecord> fires = stackalloc AaaFireRecord[AaaBatteryModel.MaxFireEvents];
        Span<AaaAirframeDamageEvent> dmgs = stackalloc AaaAirframeDamageEvent[AaaBatteryModel.MaxDamageEvents];
        for (int i = 0; i < 40; i++)
        {
            friendlyOnlyModel.Step(0.5, onlyFriendly, 30.0, null, wind);
        }

        Assert.False(friendlyOnlyModel.IsSiteAlerted(0));
        Assert.Equal(0, friendlyOnlyModel.DrainFireEvents(fires));
        Assert.Equal(0, friendlyOnlyModel.DrainDamageEvents(dmgs));

        // (b) Battery fires at an enemy target; HeavyAirburst does NOT emit at t = 0 (only HeavyMuzzleFire).
        //     A friendly flying directly at the shell's detonation point when the fuze fires DOES take shrapnel damage.
        var model = new AaaBatteryModel([site], [Vec3.Zero], catalog, seed: 202UL);
        Vec3 enemyPos = new(4200.0, 0.0, 4800.0);
        Vec3 enemyVel = new(-110.0, 0.0, 0.0);
        ReadOnlySpan<AaaAircraftTarget> initialTargets =
        [
            new(10u, enemyPos, enemyVel, AaaFaction.Allied),
        ];

        Vec3 burstPos = Vec3.Zero;
        bool fired = false;
        // Allow historical acquisition + turret slew + fuze-setter dead time (~12–16 s) before first heavy shot.
        for (int i = 0; i < 40; i++)
        {
            model.Step(0.5, initialTargets, 30.0, null, wind);
            int nf = model.DrainFireEvents(fires);
            for (int f = 0; f < nf; f++)
            {
                Assert.NotEqual(AaaFireEventKind.HeavyAirburst, fires[f].Kind);
                if (fires[f].Kind == AaaFireEventKind.HeavyMuzzleFire)
                {
                    fired = true;
                }
            }

            if (fired)
            {
                AaaBallisticsTable? t88 = catalog.GetBallisticsTable("flak-88-36");
                for (int slot = 0; slot < model.ProjectileSlotCount; slot++)
                {
                    if (model.TryGetActiveProjectile(slot, out AaaProjectileSnapshot snap)
                        && snap.Kind == AaaProjectileKind.HeavyTimed)
                    {
                        // Forward-integrate the live shell to its actual sampled FuzeTimeSec (accounting for clockwork scatter).
                        Vec3 p = snap.Position;
                        Vec3 v = snap.Velocity;
                        double rem = DeterministicMath.Max(0.0, snap.FuzeTimeSec - snap.AgeSec);
                        while (rem > 1e-6)
                        {
                            double step = rem > AaaProjectilePool.MaxSubStepSec ? AaaProjectilePool.MaxSubStepSec : rem;
                            AaaBallisticsTable.StepRk23D(ref p, ref v, wind, 0.0, t88!.DragAreaOver2Mass, step);
                            rem -= step;
                        }
                        burstPos = p;
                        break;
                    }
                }
                break;
            }
        }

        Assert.True(fired, "Heavy AAA battery should fire at the Allied aircraft.");
        Assert.True(burstPos.Length > 1000.0, "Active airborne heavy shell should track its physical intercept point.");

        // Place a friendly Axis fighter 7 m off the burst center (outside direct 4.5 m hitbox, inside 12 m core blast).
        ReadOnlySpan<AaaAircraftTarget> targetsAtDetonation =
        [
            new(10u, enemyPos + new Vec3(-2500.0, 1200.0, 0.0), enemyVel, AaaFaction.Allied),
            new(99u, burstPos + new Vec3(7.0, 0.0, 0.0), Vec3.Zero, AaaFaction.Axis),
        ];

        bool airburstEmitted = false;
        bool friendlyDamaged = false;
        for (int i = 0; i < 80 && !friendlyDamaged; i++)
        {
            model.Step(0.5, targetsAtDetonation, 30.0, null, wind);
            int nf = model.DrainFireEvents(fires);
            for (int f = 0; f < nf; f++)
            {
                if (fires[f].Kind == AaaFireEventKind.HeavyAirburst)
                {
                    airburstEmitted = true;
                }
            }
            int nd = model.DrainDamageEvents(dmgs);
            for (int d = 0; d < nd; d++)
            {
                if (dmgs[d].AircraftId == 99u)
                {
                    Assert.True(dmgs[d].NormalizedDamage > 0.0);
                    Assert.False(dmgs[d].IsDirectHit);
                    friendlyDamaged = true;
                    break;
                }
            }
        }

        Assert.True(airburstEmitted, "HeavyAirburst must emit at actual fuze detonation time.");
        Assert.True(friendlyDamaged, "Friendly aircraft inside a detonating flak burst must take shrapnel damage.");
    }

    [Fact]
    public void BatteryModel_FireTempoScale_ReducesFireVolumeAndZeroHoldsFireWithZeroAlloc()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        AaaSiteSpec site = catalog.Sites[2]; // calais-cap-gris-nez (heavy + light)
        var full = new AaaBatteryModel([site], [Vec3.Zero], catalog, seed: 77UL) { FireTempoScale = 1.0 };
        var toned = new AaaBatteryModel([site], [Vec3.Zero], catalog, seed: 77UL) { FireTempoScale = 0.45 };
        var muted = new AaaBatteryModel([site], [Vec3.Zero], catalog, seed: 77UL) { FireTempoScale = 0.0 };

        AaaAircraftTarget[] targets =
        [
            new(1u, new Vec3(3800.0, 200.0, 4400.0), new Vec3(-95.0, 0.0, 0.0), AaaFaction.Allied),
            new(2u, new Vec3(900.0, 100.0, 500.0), new Vec3(-80.0, 0.0, 0.0), AaaFaction.Allied),
        ];
        Vec3 wind = new(4.0, 1.0, 0.0);
        Span<AaaFireRecord> fires = stackalloc AaaFireRecord[AaaBatteryModel.MaxFireEvents];

        int fullShots = 0, tonedShots = 0, mutedShots = 0;
        for (int i = 0; i < 601; i++)
        {
            toned.Step(0.1, targets, 30.0, null, wind);
            int nt = toned.DrainFireEvents(fires);
            for (int f = 0; f < nt; f++)
            {
                if (fires[f].Kind is AaaFireEventKind.HeavyMuzzleFire or AaaFireEventKind.LightTracer)
                    tonedShots++;
            }

            full.Step(0.1, targets, 30.0, null, wind);
            int nf = full.DrainFireEvents(fires);
            for (int f = 0; f < nf; f++)
            {
                if (fires[f].Kind is AaaFireEventKind.HeavyMuzzleFire or AaaFireEventKind.LightTracer)
                    fullShots++;
            }

            muted.Step(0.1, targets, 30.0, null, wind);
            int nm = muted.DrainFireEvents(fires);
            for (int f = 0; f < nm; f++)
            {
                if (fires[f].Kind is AaaFireEventKind.HeavyMuzzleFire or AaaFireEventKind.LightTracer)
                    mutedShots++;
            }
        }

        long tonedStepAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            Span<AaaFireRecord> scratch = stackalloc AaaFireRecord[AaaBatteryModel.MaxFireEvents];
            for (int i = 0; i < 30; i++)
            {
                toned.Step(0.1, targets, 30.0, null, wind);
                toned.DrainFireEvents(scratch);
            }
        });
        Assert.Equal(0L, tonedStepAlloc);

        Assert.True(fullShots > 15, $"Full tempo should produce active AAA fire (got {fullShots}).");
        Assert.True(tonedShots > 0 && tonedShots < fullShots,
            $"Toned tempo (0.45) should fire less than full tempo (toned={tonedShots}, full={fullShots}).");
        Assert.Equal(0, mutedShots);
        Assert.True(muted.IsSiteAlerted(0), "Sensors/radars stay active for GCI even when FireTempoScale == 0.");
    }

    private sealed class Overcast : ILineOfSightQuery
    {
        public bool IsClear(Vec3 observerPosition, Vec3 displacement) => false;
    }
}
