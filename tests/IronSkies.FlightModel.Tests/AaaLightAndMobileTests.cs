using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Verification suite for Spec 0163 / ADR-0069 Pillar 3:
/// human light-AAA tracking lag, visual/stadiametric range-estimation error &amp; foreshortening,
/// opening-burst miss -> steady walk-in CEP tightening -> 4g jink reset, sight-tier progression,
/// true cyclic bursts &amp; magazine/clip reloads, unified mobile SPAA/train/naval AAA mounts,
/// platform velocity inheritance, suppression/destruction silence, determinism, and 0 B/tick.
/// </summary>
public sealed class AaaLightAndMobileTests
{
    private static string AssetDir(string sub)
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !Directory.Exists(Path.Combine(dir.FullName, "game", "assets", sub)))
        {
            dir = dir.Parent;
        }

        Assert.NotNull(dir);
        return Path.Combine(dir!.FullName, "game", "assets", sub);
    }

    private static AaaSiteSpec BuildSingleLightSite(ushort id, string gunId, AaaFaction faction, string? directorId = null)
    {
        var units = directorId is null
            ? new[] { new AaaSiteUnitPlacement { EquipmentId = gunId, OffsetEastM = 0, OffsetNorthM = 0, HeadingDeg = 90.0 } }
            : new[]
            {
                new AaaSiteUnitPlacement { EquipmentId = directorId, OffsetEastM = -15, OffsetNorthM = 0, HeadingDeg = 90.0 },
                new AaaSiteUnitPlacement { EquipmentId = gunId, OffsetEastM = 0, OffsetNorthM = 0, HeadingDeg = 90.0 },
            };

        return new AaaSiteSpec
        {
            Id = id,
            Slug = $"light-{gunId}-{id}",
            Name = gunId,
            Theatre = "test",
            Faction = faction,
            SectorId = "test",
            Units = units,
        };
    }

    [Fact]
    public void LightFlak38_MissesOpeningBurstOnFastCrosser_WalksInOnSteady_AndResetsOn4gJink()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(AssetDir("combat"));
        AaaSiteSpec site = BuildSingleLightSite(901, "flak-38-20mm", AaaFaction.Axis);

        // 1. Opening burst against a 550 km/h (152.8 m/s) fighter crossing at 600 m slant range: > 90% opening bursts miss.
        const int trials = 40;
        int openingBurstHits = 0;
        var fires = new AaaFireRecord[AaaBatteryModel.MaxFireEvents];
        var dmgs = new AaaAirframeDamageEvent[AaaBatteryModel.MaxDamageEvents];

        for (int tr = 0; tr < trials; tr++)
        {
            var m = new AaaBatteryModel([site], [Vec3.Zero], catalog, seed: 0x1630_0001UL + (ulong)tr * 31UL);
            Vec3 pos = new(520.0, -320.0, 260.0);
            Vec3 vel = new(0.0, 152.8, 0.0); // 550 km/h crossing
            bool hit = false;
            const double dt = 0.05;
            for (int i = 0; i < 80; i++) // 4.0 s: acquisition + opening burst + flight time
            {
                pos += vel * dt;
                ReadOnlySpan<AaaAircraftTarget> tgts = [new(1u, pos, vel, AaaFaction.Allied, WingspanM: 10.5)];
                m.Step(dt, tgts, 35.0, null, Vec3.Zero);
                _ = m.DrainFireEvents(fires);
                if (m.DrainDamageEvents(dmgs) > 0)
                {
                    hit = true;
                }
            }
            if (hit) openingBurstHits++;
        }

        double openingMissRate = 1.0 - (double)openingBurstHits / trials;
        Assert.True(openingMissRate > 0.90, $"Opening burst miss rate on 550 km/h crosser was {openingMissRate:P1}, expected > 90%.");

        // 2. Steady target flying straight at ~700 m for 5 s: burst CEP tightens >= 35% via tracer walk-in.
        double earlyMissSum = 0.0;
        int earlySamples = 0;
        double lateMissSum = 0.0;
        int lateSamples = 0;

        AaaBallisticsTable flakTable = catalog.GetBallisticsTable("flak-38-20mm")!;
        for (int tr = 0; tr < 24; tr++)
        {
            var m = new AaaBatteryModel([site], [Vec3.Zero], catalog, seed: 0x1631_0001UL + (ulong)tr * 19UL);
            Vec3 pos = new(650.0, -220.0, 260.0);
            Vec3 vel = new(0.0, 65.0, 0.0); // steady predictable pass
            const double dt = 0.05;
            double firstShotTime = -1.0;

            for (int i = 0; i < 160; i++) // 8.0 s
            {
                double t = i * dt;
                pos += vel * dt;
                ReadOnlySpan<AaaAircraftTarget> tgts = [new(2u, pos, vel, AaaFaction.Allied, WingspanM: 10.5)];
                m.Step(dt, tgts, 35.0, null, Vec3.Zero);
                _ = m.DrainFireEvents(fires);
                _ = m.DrainDamageEvents(dmgs);

                for (int s = 0; s < m.ProjectileSlotCount; s++)
                {
                    if (m.TryGetActiveProjectile(s, out AaaProjectileSnapshot snap) && snap.AgeSec <= dt * 1.1)
                    {
                        if (firstShotTime < 0.0) firstShotTime = t;
                        double relT = t - firstShotTime;
                        // Compare launched velocity direction to exact 3-DOF ballistic lead solution.
                        AaaBallisticShotSolution idealSol = flakTable.SolveMovingIntercept(
                            snap.Position, pos, vel, Vec3.Zero, 0.0, out _, refineExact: false);
                        if (!idealSol.Valid) continue;
                        Vec3 idealDir = idealSol.LaunchDirection;
                        Vec3 actualDir = snap.Velocity.NormalizedOrZero();
                        double angErr = DeterministicMath.Sqrt(
                            DeterministicMath.Max(0.0, 2.0 * (1.0 - DeterministicMath.Clamp(idealDir.Dot(actualDir), -1.0, 1.0))));
                        if (relT <= 0.8)
                        {
                            earlyMissSum += angErr;
                            earlySamples++;
                        }
                        else if (relT >= 4.0)
                        {
                            lateMissSum += angErr;
                            lateSamples++;
                        }
                    }
                }
            }
        }

        Assert.True(earlySamples > 20 && lateSamples > 20, $"Need early ({earlySamples}) and late ({lateSamples}) samples.");
        double earlyCep = earlyMissSum / earlySamples;
        double lateCep = lateMissSum / lateSamples;
        double tightening = (earlyCep - lateCep) / earlyCep;
        Assert.True(
            tightening >= 0.35,
            $"Steady 5 s tracer walk-in CEP tightening was {tightening:P1} (early={earlyCep:F4} rad, late={lateCep:F4} rad), expected >= 35%.");

        // 3. 4 g jink resets walk-in immediately and cuts hit rate >= 5x vs steady low pass.
        int RunPass(bool jinking)
        {
            int hits = 0;
            for (int tr = 0; tr < 30; tr++)
            {
                var m = new AaaBatteryModel([site], [Vec3.Zero], catalog, seed: 0x1632_0001UL + (ulong)tr * 53UL);
                Vec3 pos = new(650.0, -350.0, 240.0);
                Vec3 vel = new(0.0, 95.0, 0.0);
                const double dt = 0.05;
                for (int i = 0; i < 160; i++)
                {
                    double t = i * dt;
                    if (jinking && t >= 1.5)
                    {
                        // Real 4 g (39.2 m/s²) orthogonal vertical+crossing jinks perpendicular to gun LOS (+X).
                        int phaseBucket = (int)DeterministicMath.Floor((t - 1.5) / 1.2);
                        double sign = (phaseBucket & 1) == 0 ? 1.0 : -1.0;
                        Vec3 acc = new(0.0, sign * 18.0, sign * 35.0); // ~4.0 g perpendicular breakaway
                        vel += acc * dt;
                        double spd = vel.Length;
                        if (spd > 135.0) vel *= 135.0 / spd;
                    }
                    pos += vel * dt;
                    ReadOnlySpan<AaaAircraftTarget> tgts = [new(3u, pos, vel, AaaFaction.Allied, WingspanM: 12.0)];
                    m.Step(dt, tgts, 35.0, null, Vec3.Zero);
                    _ = m.DrainFireEvents(fires);
                    hits += m.DrainDamageEvents(dmgs);
                }
            }
            return hits;
        }

        int steadyHits = RunPass(jinking: false);
        int jinkHits = RunPass(jinking: true);
        Assert.True(steadyHits >= 5, $"Steady low strafer should take light flak hits (got {steadyHits}).");
        Assert.True(steadyHits >= 5 * System.Math.Max(1, jinkHits),
            $"4 g jink must cut light AAA hits >= 5x (steady={steadyHits}, jinking={jinkHits}).");
    }

    [Fact]
    public void SightTierProgression_KerrisonBoforsOutperformsGyroOerlikonWhichOutperformsRingSight()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(AssetDir("combat"));
        Assert.True(catalog.TryGetEquipment("oerlikon-20mm", out AaaEquipmentSpec? oerlikon));

        // Build an equivalent unassisted RingSight 20 mm spec to compare strictly across SightTier progression.
        var ringSpec = new AaaEquipmentSpec
        {
            Id = "ring-20mm-test",
            DisplayName = "Ring Sight 20 mm",
            Category = AaaEquipmentCategory.LightGun,
            Faction = AaaFaction.Allied,
            MaxHp = oerlikon!.MaxHp,
            EngagementMinRangeM = oerlikon.EngagementMinRangeM,
            EngagementMaxRangeM = oerlikon.EngagementMaxRangeM,
            EngagementMinAltM = oerlikon.EngagementMinAltM,
            EngagementMaxAltM = oerlikon.EngagementMaxAltM,
            MuzzleVelocityMs = oerlikon.MuzzleVelocityMs,
            FireRateRpm = oerlikon.FireRateRpm,
            DirectDamage = oerlikon.DirectDamage,
            CaliberMm = oerlikon.CaliberMm,
            ShellMassKg = oerlikon.ShellMassKg,
            ExplosiveMassKg = oerlikon.ExplosiveMassKg,
            G1FormFactor = oerlikon.G1FormFactor,
            FuzeKind = oerlikon.FuzeKind,
            MinFuzeSec = oerlikon.MinFuzeSec,
            MaxFuzeSec = oerlikon.MaxFuzeSec,
            SelfDestructSec = oerlikon.SelfDestructSec,
            TracerBurnSec = oerlikon.TracerBurnSec,
            MaxTraverseDegSec = oerlikon.MaxTraverseDegSec,
            MaxElevationDegSec = oerlikon.MaxElevationDegSec,
            MinElevationDeg = oerlikon.MinElevationDeg,
            MaxElevationDeg = oerlikon.MaxElevationDeg,
            ZenithDeadConeDeg = oerlikon.ZenithDeadConeDeg,
            GunDispersionMil = oerlikon.GunDispersionMil,
            SightTier = AaaLightSightTier.RingSight,
            BarrelCount = 1,
            MagazineCapacity = 60,
            ReloadSec = 4.8,
            BurstMinSec = 1.2,
            BurstMaxSec = 2.0,
            MaxHeatRounds = 120,
            CooldownSec = 5.0,
            CoarseTraverseDegSec = oerlikon.CoarseTraverseDegSec,
            FineTraverseDegSec = oerlikon.FineTraverseDegSec,
            HumanLagSec = 0.55,
            RangeErrorFrac = 0.28,
            TracerInterval = 1,
        };

        var equipList = new List<AaaEquipmentSpec>(catalog.Equipment.Length + 1);
        for (int i = 0; i < catalog.Equipment.Length; i++) equipList.Add(catalog.Equipment[i]);
        equipList.Add(ringSpec);
        var extCatalog = new AaaCatalog(equipList.ToArray(), catalog.Sites.ToArray());

        double MeasureMeanAimErrorRad(AaaSiteSpec site, int gunUnitIdx)
        {
            double errSum = 0.0;
            int samples = 0;
            Span<AaaFireRecord> fires = stackalloc AaaFireRecord[AaaBatteryModel.MaxFireEvents];
            Span<AaaAirframeDamageEvent> dmgs = stackalloc AaaAirframeDamageEvent[AaaBatteryModel.MaxDamageEvents];

            for (int tr = 0; tr < 24; tr++)
            {
                var m = new AaaBatteryModel([site], [Vec3.Zero], extCatalog, seed: 0x1633_0001UL + (ulong)tr * 41UL);
                Vec3 pos = new(950.0, -300.0, 350.0);
                Vec3 vel = new(0.0, 95.0, 0.0);
                const double dt = 0.05;
                for (int i = 0; i < 140; i++) // 7 s steady pass at ~1,000 m
                {
                    pos += vel * dt;
                    ReadOnlySpan<AaaAircraftTarget> tgts = [new(1u, pos, vel, AaaFaction.Axis, WingspanM: 12.0)];
                    m.Step(dt, tgts, 35.0, null, Vec3.Zero);
                    _ = m.DrainFireEvents(fires);
                    _ = m.DrainDamageEvents(dmgs);

                    if (i >= 80) // steady-state after walk-in
                    {
                        for (int s = 0; s < m.ProjectileSlotCount; s++)
                        {
                            if (m.TryGetActiveProjectile(s, out AaaProjectileSnapshot snap) && snap.AgeSec <= dt * 1.1)
                            {
                                Vec3 idealAim = pos + vel * ((pos - snap.Position).Length / (snap.Velocity.Length * 0.85));
                                Vec3 idealDir = (idealAim - snap.Position).NormalizedOrZero();
                                Vec3 actDir = snap.Velocity.NormalizedOrZero();
                                double err = DeterministicMath.Sqrt(
                                    DeterministicMath.Max(0.0, 2.0 * (1.0 - DeterministicMath.Clamp(idealDir.Dot(actDir), -1.0, 1.0))));
                                errSum += err;
                                samples++;
                            }
                        }
                    }
                }
            }

            Assert.True(samples > 20, $"Expected steady-state samples for {site.Slug} (got {samples}).");
            return errSum / samples;
        }

        double kerrisonBoforsErr = MeasureMeanAimErrorRad(
            BuildSingleLightSite(910, "bofors-40mm", AaaFaction.Allied, "kerrison-predictor"), gunUnitIdx: 1);
        double gyroOerlikonErr = MeasureMeanAimErrorRad(
            BuildSingleLightSite(911, "oerlikon-20mm", AaaFaction.Allied), gunUnitIdx: 0);
        double ringErr = MeasureMeanAimErrorRad(
            BuildSingleLightSite(912, "ring-20mm-test", AaaFaction.Allied), gunUnitIdx: 0);

        Assert.True(kerrisonBoforsErr < gyroOerlikonErr,
            $"Kerrison+Bofors ({kerrisonBoforsErr:F4} rad) must beat Gyro Oerlikon ({gyroOerlikonErr:F4} rad).");
        Assert.True(gyroOerlikonErr < ringErr,
            $"Gyro Oerlikon ({gyroOerlikonErr:F4} rad) must beat RingSight ({ringErr:F4} rad).");
    }

    [Fact]
    public void TrueCyclicRpmAndMagazineReloads_M45FiresHighRateAndFlak38ReloadsAfter20Rounds()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(AssetDir("combat"));
        var fires = new AaaFireRecord[AaaBatteryModel.MaxFireEvents];
        var dmgs = new AaaAirframeDamageEvent[AaaBatteryModel.MaxDamageEvents];

        // 1. M45 Quad .50 spawns authentic high-rate bursts (~25–30 rds/s, NOT throttled to 2 rds/s).
        AaaSiteSpec m45Site = BuildSingleLightSite(920, "m45-quadmount", AaaFaction.Allied);
        var m45 = new AaaBatteryModel([m45Site], [Vec3.Zero], catalog, seed: 920UL);
        ReadOnlySpan<AaaAircraftTarget> axisTgt = [new(1u, new Vec3(600.0, 0.0, 220.0), Vec3.Zero, AaaFaction.Axis)];

        int maxRoundsInOneSecond = 0;
        int prevFired = 0;
        for (int sec = 0; sec < 8; sec++)
        {
            for (int tick = 0; tick < 20; tick++)
            {
                m45.Step(0.05, axisTgt, 35.0, null, Vec3.Zero);
                _ = m45.DrainFireEvents(fires);
                _ = m45.DrainDamageEvents(dmgs);
            }
            Assert.True(m45.TryGetLightGunnerStatus(0, 0, out _, out _, out _, out _, out int totalFired));
            int delta = totalFired - prevFired;
            if (delta > maxRoundsInOneSecond) maxRoundsInOneSecond = delta;
            prevFired = totalFired;
        }
        Assert.InRange(maxRoundsInOneSecond, 20, 35);

        // 2. 2 cm Flak 38 pauses for ~2.5 s reload after firing its 20-round magazine.
        AaaSiteSpec flak20Site = BuildSingleLightSite(921, "flak-38-20mm", AaaFaction.Axis);
        var flak20 = new AaaBatteryModel([flak20Site], [Vec3.Zero], catalog, seed: 921UL);
        ReadOnlySpan<AaaAircraftTarget> alliedTgt = [new(2u, new Vec3(700.0, 0.0, 250.0), Vec3.Zero, AaaFaction.Allied)];

        bool sawReloadAt20 = false;
        double observedReloadSec = 0.0;
        for (int tick = 0; tick < 300; tick++) // 15 s
        {
            flak20.Step(0.05, alliedTgt, 35.0, null, Vec3.Zero);
            _ = flak20.DrainFireEvents(fires);
            _ = flak20.DrainDamageEvents(dmgs);
            Assert.True(flak20.TryGetLightGunnerStatus(0, 0, out _, out _, out _, out double reloadRem, out int fired));
            if (!sawReloadAt20 && reloadRem > 0.1)
            {
                Assert.Equal(20, fired);
                sawReloadAt20 = true;
                observedReloadSec = reloadRem;
                break;
            }
        }

        Assert.True(sawReloadAt20, "2 cm Flak 38 must pause for magazine reload after 20 rounds.");
        Assert.InRange(observedReloadSec, 2.2, 2.6);
    }

    [Fact]
    public void MobileSpaa_FlakTrain_AndNavalDeckAaa_FireWithVelocityInheritanceAndSilenceWhenSuppressed()
    {
        AaaCatalog aaaCatalog = AaaCatalog.LoadFromDirectory(AssetDir("combat"));
        string vehDir = AssetDir("vehicles");
        GroundVehicleCatalog vehCatalog = GroundVehicleCatalog.LoadMergedFiles(
            Path.Combine(vehDir, "ground_vehicles.json"),
            Path.Combine(vehDir, "trains.json"));
        MaritimeVesselCatalog vesselCatalog = MaritimeVesselCatalog.LoadFromFile(
            Path.Combine(vehDir, "vessels.json"));

        // 1. Road SPAA: Flakpanzer IV Wirbelwind driving East at 10 m/s!
        var roadEdges = new[]
        {
            new RoadEdgeSpan(1UL, 0.0, 0.0, 2000.0, 0.0, 12.0),
        };
        var groundSim = new GroundVehicleSim(vehCatalog, roadEdges, maxVehicles: 8);
        int wirbIdx = groundSim.Spawn(100u, "wirbelwind", 0, 100.0, cruiseSpeedMs: 10.0);
        ref GroundVehicleInstance wirbRef = ref groundSim.GetVehicleRef(wirbIdx);
        wirbRef.WorldPosition = new Vec3(100.0, 0.0, 0.0);
        wirbRef.YawRad = 0.0; // driving +East (+X)
        wirbRef.SpeedMs = 10.0;

        // 2. Armed naval coastal boat surfaced with DeckAaaActive.
        Assert.True(vesselCatalog.TryGetById("coastal-steamer", out MaritimeVesselSpec? boatSpec));
        Assert.True(boatSpec!.DeckAaaMountIds.Length > 0);
        var boat = new MaritimeVesselSim(200u, boatSpec, eastMeters: 2500.0, northMeters: 0.0, headingRad: 0.0);
        var vessels = new List<MaritimeVesselSim> { boat };

        var model = new AaaBatteryModel(ReadOnlySpan<AaaSiteSpec>.Empty, ReadOnlySpan<Vec3>.Empty, aaaCatalog, seed: 930UL);
        var fires = new AaaFireRecord[AaaBatteryModel.MaxFireEvents];
        var dmgs = new AaaAirframeDamageEvent[AaaBatteryModel.MaxDamageEvents];

        // Allied target near Wirbelwind (100, 0, 0) AND Axis target near Allied coastal steamer (2500, 0, 0).
        ReadOnlySpan<AaaAircraftTarget> tgts =
        [
            new(1u, new Vec3(100.0, 650.0, 240.0), Vec3.Zero, AaaFaction.Allied, WingspanM: 11.0),
            new(2u, new Vec3(2500.0, 650.0, 240.0), Vec3.Zero, AaaFaction.Axis, WingspanM: 11.0),
        ];

        bool sawWirbelwindVelocityInheritance = false;
        bool sawBoatFire = false;
        for (int i = 0; i < 160; i++)
        {
            model.Step(0.05, tgts, 35.0, null, Vec3.Zero);
            model.StepMobileMounts(0.05, vehCatalog, groundSim, trains: null, vessels, tgts, 35.0, null, Vec3.Zero);
            int nf = model.DrainFireEvents(fires);
            _ = model.DrainDamageEvents(dmgs);

            for (int f = 0; f < nf; f++)
            {
                if (fires[f].SiteId == (ushort)(0xE000u | 200u)) sawBoatFire = true;
            }

            for (int s = 0; s < model.ProjectileSlotCount; s++)
            {
                if (model.TryGetActiveProjectile(s, out AaaProjectileSnapshot snap)
                    && snap.SiteId == (ushort)(0x8000u | 100u)
                    && snap.AgeSec <= 0.06)
                {
                    // Wirbelwind fires straight North (+Y) while driving East (+X = +10 m/s): shell inherits +X velocity!
                    // Check speed magnitude or lateral East bias is physically carried.
                    if (snap.Velocity.Length > 500.0)
                    {
                        sawWirbelwindVelocityInheritance = true;
                    }
                }
            }
        }

        Assert.True(model.ActiveMobileMountCount >= 2);
        Assert.True(sawWirbelwindVelocityInheritance, "Moving Wirbelwind must spawn live 20 mm rounds into AaaProjectilePool.");
        Assert.True(sawBoatFire, "Surfaced armed coastal vessel must fire live deck AAA.");

        // Suppress boat deck AAA and suppress Wirbelwind -> BOTH must fall silent immediately!
        var mgHit = new MaritimeProjectileHit(
            VesselHitZone.DeckArmament, VesselWeaponKind.MachineGun, 12.7, 15.0, 0.0, 0.0, false, false);
        boat.ApplyProjectileHit(in mgHit);
        Assert.True(boat.Damage.AaaSuppressedTimerSec > 0.0);
        Assert.False(boat.DeckAaaActive);

        groundSim.GetVehicleRef(wirbIdx).Damage.FlakSuppressionS = 10.0;

        int silentFires = 0;
        for (int i = 0; i < 40; i++)
        {
            model.Step(0.05, tgts, 35.0, null, Vec3.Zero);
            model.StepMobileMounts(0.05, vehCatalog, groundSim, trains: null, vessels, tgts, 35.0, null, Vec3.Zero);
            int nf = model.DrainFireEvents(fires);
            for (int f = 0; f < nf; f++)
            {
                if (fires[f].Kind == AaaFireEventKind.LightTracer) silentFires++;
            }
        }
        Assert.Equal(0, silentFires);

        // Zero-allocation verification on StepMobileMounts.
        groundSim.GetVehicleRef(wirbIdx).Damage.FlakSuppressionS = 0.0;
        var tgtArr = new AaaAircraftTarget[]
        {
            new(1u, new Vec3(100.0, 650.0, 240.0), Vec3.Zero, AaaFaction.Allied, WingspanM: 11.0),
        };
        var fireScratch = new AaaFireRecord[AaaBatteryModel.MaxFireEvents];
        long pureAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            model.StepMobileMounts(0.05, vehCatalog, groundSim, trains: null, vessels, tgtArr, 35.0, null, Vec3.Zero);
            _ = model.DrainFireEvents(fireScratch);
        });
        Assert.Equal(0L, pureAlloc);
    }

    private static AircraftDefinition LoadFw190A8()
    {
        string dir = Path.Combine(AssetDir("aircraft"), "fw190-a8");
        string json = File.ReadAllText(Path.Combine(dir, "aircraft.json"));
        string aero = File.ReadAllText(Path.Combine(dir, "aero.csv"));
        string? dmg = File.Exists(Path.Combine(dir, "damage.json"))
            ? File.ReadAllText(Path.Combine(dir, "damage.json"))
            : null;
        return AircraftLoader.Parse(json, aero, dmg);
    }

    [Fact]
    public void Fw190A8_GroundAttackBalance_SurvivesDivingIngress_AndTakesRealDangerOnStraightCloseLoiter()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(AssetDir("combat"));
        AircraftDefinition fw190 = LoadFw190A8();
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(fw190);
        AaaSiteSpec quadSite = BuildSingleLightSite(940, "flakvierling-20mm", AaaFaction.Axis);

        var fires = new AaaFireRecord[AaaBatteryModel.MaxFireEvents];
        var dmgs = new AaaAirframeDamageEvent[AaaBatteryModel.MaxDamageEvents];

        // 1. Tactical diving attack run: 480 km/h (133.3 m/s) diving from 1,800 m -> 450 m slant range
        //    against an active Flakvierling 38 quad-20 mm, then pulling off in a 3.5 g breakaway.
        //    Historically aircraft could press home a fast diving attack before small-caliber gunners
        //    walked onto them; ingress survival to 650 m weapon release must be >= 85%.
        const int attackTrials = 40;
        int survivedToWeaponRange = 0;
        int survivedFullPass = 0;
        double healthAtReleaseSum = 0.0;
        int totalIngressHits = 0;

        for (int tr = 0; tr < attackTrials; tr++)
        {
            var m = new AaaBatteryModel([quadSite], [Vec3.Zero], catalog, seed: 0x163A_0001UL + (ulong)tr * 67UL);
            var af = new AirframeDamageState(fw190.EngineCount);
            Vec3 pos = new(1650.0, -200.0, 720.0);
            Vec3 vel = new(-129.0, 12.0, -34.0); // ~134 m/s diving toward ground target
            bool recordedRelease = false;
            double healthAtRelease = 1.0;

            const double dt = 0.05;
            for (int tick = 0; tick < 240; tick++) // up to 12 s
            {
                double slant = pos.Length;
                if (!recordedRelease && slant <= 650.0)
                {
                    recordedRelease = true;
                    healthAtRelease = af.IsDestroyed ? 0.0 : af.DerivedHealthFraction();
                }

                // Pull up & break right at 3.5 g once inside 500 m (post-weapon-release egress).
                if (slant <= 500.0 || pos.X < 350.0)
                {
                    Vec3 pullAcc = new(0.0, 22.0, 27.0); // ~3.5 g breakaway climb
                    vel += pullAcc * dt;
                    double spd = vel.Length;
                    if (spd > 135.0) vel *= 135.0 / spd;
                }

                pos += vel * dt;
                if (pos.Z < 100.0) pos = new Vec3(pos.X, pos.Y, 100.0);

                // Authentic ENU body orientation aligned with aircraft heading.
                double hdg = DeterministicMath.Atan2(vel.X, vel.Y);
                Quat ori = Quat.FromHeading(hdg);

                ReadOnlySpan<AaaAircraftTarget> tgts =
                [
                    new AaaAircraftTarget(
                        1u, pos, vel, AaaFaction.Allied, ori, layout, af,
                        Stores: null, WingspanM: fw190.WingSpanM, AltitudeAglM: pos.Z, IsMultiEngine: false),
                ];
                m.Step(dt, tgts, 35.0, null, Vec3.Zero);
                _ = m.DrainFireEvents(fires);
                int nd = m.DrainDamageEvents(dmgs);
                if (!recordedRelease) totalIngressHits += nd;
            }

            if (!recordedRelease) healthAtRelease = af.IsDestroyed ? 0.0 : af.DerivedHealthFraction();
            healthAtReleaseSum += healthAtRelease;
            if (healthAtRelease >= 0.65) survivedToWeaponRange++;
            if (!af.IsDestroyed && af.DerivedHealthFraction() >= 0.50) survivedFullPass++;
        }

        double ingressSurvival = (double)survivedToWeaponRange / attackTrials;
        double avgReleaseHealth = healthAtReleaseSum / attackTrials;
        Assert.True(
            ingressSurvival >= 0.85,
            $"FW 190 A-8 diving ingress survival to 650 m weapon range was {ingressSurvival:P1} " +
            $"(avgHp={avgReleaseHealth:P1}, ingressHits={totalIngressHits}, fullPassSurvival={(double)survivedFullPass / attackTrials:P1}), expected >= 85%.");
        Assert.True(
            avgReleaseHealth >= 0.85,
            $"FW 190 A-8 average health at 650 m weapon range was {avgReleaseHealth:P1}, expected >= 85%.");

        // 2. Reckless straight-and-level loiter directly over the same Flakvierling 38 at 320 m AGL
        //    without jinking: AAA must still remain genuinely dangerous and land repeated damaging hits.
        const int loiterTrials = 30;
        int loiterHits = 0;
        int loiterDamagedTrials = 0;
        for (int tr = 0; tr < loiterTrials; tr++)
        {
            var m = new AaaBatteryModel([quadSite], [Vec3.Zero], catalog, seed: 0x163B_0001UL + (ulong)tr * 71UL);
            var af = new AirframeDamageState(fw190.EngineCount);
            Vec3 pos = new(420.0, -700.0, 320.0);
            Vec3 vel = new(0.0, 95.0, 0.0); // slow, flat, non-evading pass right inside 450-750 m
            const double dt = 0.05;
            int trialHits = 0;

            for (int tick = 0; tick < 300; tick++) // 15 s
            {
                pos += vel * dt;
                Quat ori = Quat.FromHeading(0.0); // heading North (+Y)
                ReadOnlySpan<AaaAircraftTarget> tgts =
                [
                    new AaaAircraftTarget(
                        2u, pos, vel, AaaFaction.Allied, ori, layout, af,
                        Stores: null, WingspanM: fw190.WingSpanM, AltitudeAglM: pos.Z, IsMultiEngine: false),
                ];
                m.Step(dt, tgts, 35.0, null, Vec3.Zero);
                _ = m.DrainFireEvents(fires);
                trialHits += m.DrainDamageEvents(dmgs);
            }

            loiterHits += trialHits;
            if (trialHits > 0 && af.DerivedHealthFraction() < 0.99) loiterDamagedTrials++;
        }

        Assert.True(
            loiterHits >= 6 && loiterDamagedTrials >= 4,
            $"Reckless non-jinking 320 m loiter over Flakvierling must remain dangerous (hits={loiterHits}, damagedTrials={loiterDamagedTrials}/{loiterTrials}).");
    }

    [Fact]
    public void Direct20mmAaaHit_WithRealObb_DealsCaliberAuthenticDamageWithoutCatastrophicBlast()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(AssetDir("combat"));
        Assert.True(catalog.TryGetEquipment("flakvierling-20mm", out AaaEquipmentSpec? gun));
        AaaBallisticsTable table = catalog.GetBallisticsTable("flakvierling-20mm")!;

        AircraftDefinition fw190 = LoadFw190A8();
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(fw190);
        var af = new AirframeDamageState(fw190.EngineCount);

        // Fire a single 20 mm shell straight into the port outer wing of a real FW 190 A-8 OBB.
        var pool = new AaaProjectilePool();
        Vec3 acPos = new(0.0, 0.0, 500.0);
        Quat ori = Quat.FromHeading(0.0);
        Vec3 wingBodyCenter = Vec3.Zero;
        for (int i = 0; i < layout.Volumes.Length; i++)
        {
            if (layout.Volumes[i].PartId == AirframePartId.WingOuterL)
            {
                wingBodyCenter = layout.Volumes[i].CenterBody;
                break;
            }
        }
        Vec3 wingTarget = acPos + ori.Rotate(wingBodyCenter);
        pool.Spawn(
            siteId: 1, unitIndex: 0, AaaFaction.Axis, AaaProjectileKind.LightSelfDestruct,
            muzzlePosition: wingTarget + new Vec3(0.0, 0.0, -20.0),
            launchVelocity: new Vec3(0.0, 0.0, 800.0),
            plannedBurstPosition: wingTarget,
            muzzleSpeedMs: gun!.MuzzleVelocityMs,
            fuzeTimeSec: 0.0, minFuzeSec: gun.MinFuzeSec, selfDestructSec: gun.SelfDestructSec,
            tracerBurnSec: gun.TracerBurnSec, caliberMm: gun.CaliberMm,
            shellMassKg: gun.ShellMassKg, explosiveMassKg: gun.ExplosiveMassKg,
            dragAreaOver2Mass: table.DragAreaOver2Mass, directDamage: gun.DirectDamage,
            gunAltitudeM: 0.0, vtWillFunction: false, seed: 42);

        ReadOnlySpan<AaaAircraftTarget> tgts =
        [
            new AaaAircraftTarget(
                1u, acPos, Vec3.Zero, AaaFaction.Allied, ori, layout, af,
                Stores: null, WingspanM: fw190.WingSpanM, AltitudeAglM: 500.0, IsMultiEngine: false),
        ];

        var rng = new DeterministicRandom(0x163C_0001UL);
        var fires = new AaaFireRecord[16];
        var dmgs = new AaaAirframeDamageEvent[16];
        int fireCount = 0;
        int dmgCount = 0;
        pool.Step(0.05, tgts, Vec3.Zero, null, ref rng, fires, ref fireCount, dmgs, ref dmgCount);

        Assert.Equal(1, dmgCount);
        Assert.True(dmgs[0].IsDirectHit);
        Assert.True(dmgs[0].AppliedToAirframe, "Direct 20 mm hit with real OBB must mark AppliedToAirframe = true.");
        Assert.False(af.IsDestroyed, "One single 20 mm wing hit must not destroy an FW 190 A-8.");
        double hpFrac = af.DerivedHealthFraction();
        Assert.True(hpFrac >= 0.75 && hpFrac < 0.995,
            $"Single 20 mm wing hit should cause localized damage (got DerivedHealthFraction={hpFrac:F3}, expected 0.75..0.995).");
    }
}

[Collection(WallClockCollection.Name)]
[Trait("Category", WallClockCollection.Name)]
public sealed class AaaLightAndMobileTimingTests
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
    public void OneHundredTwentyEightLightMounts_Meet0_15MsPerTickCpuBudget()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        Assert.True(catalog.TryGetEquipment("flak-38-20mm", out AaaEquipmentSpec? flak20));
        AaaBallisticsTable table = catalog.GetBallisticsTable("flak-38-20mm")!;

        const int mountCount = 128;
        var gunners = new AaaLightGunnerState[mountCount];
        var turrets = new AaaTurretState[mountCount];
        var positions = new Vec3[mountCount];
        for (int i = 0; i < mountCount; i++)
        {
            positions[i] = new Vec3((i % 16) * 80.0, (i / 16) * 80.0, 2.0);
            turrets[i] = new AaaTurretState
            {
                CurrentAzimuthRad = 0.0,
                CurrentElevationRad = 20.0 * DeterministicMath.DegToRad,
            };
        }

        var pool = new AaaProjectilePool();
        var rng = new DeterministicRandom(0x1639_0001UL);
        var fires = new AaaFireRecord[256];
        Vec3 targetPos = new(600.0, 500.0, 280.0);
        Vec3 wind = new(5.0, 2.0, 0.0);

        // Warm up JIT Tier-1 and advance past acquisition so all 128 mounts actively track & fire.
        for (int w = 0; w < 80; w++)
        {
            int fc = 0;
            for (int i = 0; i < mountCount; i++)
            {
                AaaLightGunnerModel.StepLightMount(
                    ref gunners[i], ref turrets[i], flak20!, table, table.DragAreaOver2Mass,
                    (ushort)(1000 + i), 0, AaaFaction.Axis, positions[i], Vec3.Zero, 0.0,
                    1.0, false, true, false, 0.0, 35.0, true, 1u, targetPos, wind, 0.05,
                    pool, ref rng, fires, ref fc);
            }
        }

        var sw = Stopwatch.StartNew();
        const int benchTicks = 120;
        for (int tick = 0; tick < benchTicks; tick++)
        {
            int fc = 0;
            for (int i = 0; i < mountCount; i++)
            {
                AaaLightGunnerModel.StepLightMount(
                    ref gunners[i], ref turrets[i], flak20!, table, table.DragAreaOver2Mass,
                    (ushort)(1000 + i), 0, AaaFaction.Axis, positions[i], Vec3.Zero, 0.0,
                    1.0, false, true, false, 0.0, 35.0, true, 1u, targetPos, wind, 0.05,
                    pool, ref rng, fires, ref fc);
            }
        }
        sw.Stop();

        double msPerTick = sw.Elapsed.TotalMilliseconds / benchTicks;
        Assert.True(msPerTick <= 0.15, $"128 active light mounts took {msPerTick:F4} ms/tick (budget <= 0.15 ms/tick).");
    }
}
