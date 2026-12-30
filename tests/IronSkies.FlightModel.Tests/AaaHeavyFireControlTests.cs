using System;
using System.Diagnostics;
using System.IO;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Verification suite for Spec 0162 / ADR-0069 Pillar 2:
/// heavy turret slew/zenith dead cone, radar ground-clutter floor, stereoscopic quadratic R^2 error,
/// searchlight slew/capture restoring OpticalDirector tier, stateful alpha-beta director (zero velocity peeking),
/// weaving fighter immunity, bomber evasion vs straight bomb run, low/fast impossibility, friendly deconfliction,
/// determinism, and 0 B/tick allocation.
/// </summary>
public sealed class AaaHeavyFireControlTests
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

    private static AaaSiteSpec BuildHeavy88Battery(ushort id, string slug) =>
        new()
        {
            Id = id,
            Slug = slug,
            Name = slug,
            Theatre = "test",
            Faction = AaaFaction.Axis,
            SectorId = "test",
            Units =
            [
                new AaaSiteUnitPlacement { EquipmentId = "wurzburg", OffsetEastM = -40, OffsetNorthM = 0, HeadingDeg = 0 },
                new AaaSiteUnitPlacement { EquipmentId = "kommandogeraet-40", OffsetEastM = 0, OffsetNorthM = 0, HeadingDeg = 0 },
                new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = 30, OffsetNorthM = 20, HeadingDeg = 0 },
                new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = 30, OffsetNorthM = -20, HeadingDeg = 0 },
                new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = -30, OffsetNorthM = 20, HeadingDeg = 0 },
                new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = -30, OffsetNorthM = -20, HeadingDeg = 0 },
            ],
        };

    [Fact]
    public void WeavingFighterAt6000m_ForcesBoxBarrageAndSustainsUnder1PercentHitRate()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        AaaSiteSpec battery = BuildHeavy88Battery(801, "weave-88-battery");
        var model = new AaaBatteryModel([battery], [Vec3.Zero], catalog, seed: 0x1620_0001UL);

        Span<AaaFireRecord> fires = stackalloc AaaFireRecord[AaaBatteryModel.MaxFireEvents];
        Span<AaaAirframeDamageEvent> dmgs = stackalloc AaaAirframeDamageEvent[AaaBatteryModel.MaxDamageEvents];

        // Fighter weaves around the battery at 6,000 m altitude, ±25°–45° banked 2.0 g turns every 9 s.
        double speed = 155.0; // ~558 km/h TAS
        Vec3 pos = new(-3200.0, 2600.0, 6000.0);
        double headingRad = 90.0 * DeterministicMath.DegToRad;
        double turnTimer = 0.0;
        double turnSign = 1.0;

        int totalShotsFired = 0;
        int totalAirbursts = 0;
        int totalHits = 0;
        int lethalHits = 0;
        int barrageTicks = 0;

        const double dt = 0.1;
        for (int step = 0; step < 3000; step++) // 300 s
        {
            turnTimer += dt;
            if (turnTimer >= 9.0)
            {
                turnTimer -= 9.0;
                turnSign = -turnSign;
            }

            // Keep fighter orbiting within 1.5..5.5 km of battery while vigorously weaving (~2.0 g lateral turn rate).
            double turnRateRadSec = turnSign * (2.0 * 9.80665 / speed);
            Vec3 toOrigin = new(-pos.X, -pos.Y, 0.0);
            double horizDist = toOrigin.Length;
            if (horizDist > 4800.0)
            {
                double desiredHdg = DeterministicMath.Atan2(toOrigin.X, toOrigin.Y);
                double diff = AaaTurretKinematics.WrapAngleRad(desiredHdg - headingRad);
                turnRateRadSec = DeterministicMath.Clamp(diff * 0.5, -0.16, 0.16);
            }

            headingRad = AaaTurretKinematics.WrapAngleRad(headingRad + turnRateRadSec * dt);
            double climbRate = 18.0 * DeterministicMath.Sin(step * dt * 0.45);
            Vec3 vel = new(DeterministicMath.Sin(headingRad) * speed, DeterministicMath.Cos(headingRad) * speed, climbRate);
            pos += vel * dt;

            ReadOnlySpan<AaaAircraftTarget> tgts =
                [new(10u, pos, vel, AaaFaction.Allied, WingspanM: 10.5, AltitudeAglM: pos.Z, IsMultiEngine: false)];
            model.Step(dt, tgts, 35.0, null, new Vec3(6.0, 2.0, 0.0));

            if (model.GetSiteFireMode(0) == AaaHeavyFireMode.BoxBarrage)
            {
                barrageTicks++;
            }

            int nf = model.DrainFireEvents(fires);
            for (int i = 0; i < nf; i++)
            {
                if (fires[i].Kind == AaaFireEventKind.HeavyMuzzleFire) totalShotsFired++;
                else if (fires[i].Kind == AaaFireEventKind.HeavyAirburst) totalAirbursts++;
            }

            int nd = model.DrainDamageEvents(dmgs);
            for (int i = 0; i < nd; i++)
            {
                totalHits++;
                if (dmgs[i].DistanceM <= 12.0)
                {
                    lethalHits++;
                }
            }
        }

        Assert.True(totalShotsFired > 30, $"Expected heavy battery to fire over 300 s (got {totalShotsFired}).");
        Assert.True(totalAirbursts > 20, $"Expected airbursts over 300 s (got {totalAirbursts}).");
        Assert.True(barrageTicks > 200, $"Weaving fighter must force director into BoxBarrage (got {barrageTicks} ticks).");
        double hitRate = (double)totalHits / totalShotsFired;
        Assert.True(hitRate < 0.01, $"Weaving fighter hit rate {hitRate:P2} ({totalHits}/{totalShotsFired}) must be < 1%.");
        Assert.Equal(0, lethalHits);
    }

    [Fact]
    public void SteadyB17gBombRun_TakesAtLeast4xMoreHitsThanEvadingB17g()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        AaaSiteSpec battery = BuildHeavy88Battery(802, "bomber-88-battery");

        int SimulateBomberPass(bool evading, ulong seed)
        {
            var model = new AaaBatteryModel([battery], [Vec3.Zero], catalog, seed: seed);
            Span<AaaFireRecord> fires = stackalloc AaaFireRecord[AaaBatteryModel.MaxFireEvents];
            Span<AaaAirframeDamageEvent> dmgs = stackalloc AaaAirframeDamageEvent[AaaBatteryModel.MaxDamageEvents];

            double speed = 105.0; // ~378 km/h TAS B-17G at 6,500 m
            Vec3 pos = new(-6200.0, 1200.0, 6500.0);
            double baseHeading = 90.0 * DeterministicMath.DegToRad;
            double heading = baseHeading;
            double targetAlt = 6500.0;
            double evTimer = 0.0;
            int evStep = 0;
            int hits = 0;

            const double dt = 0.25;
            for (int i = 0; i < 480; i++) // 120 s pass across the battery
            {
                if (evading)
                {
                    evTimer += dt;
                    if (evTimer >= 16.0)
                    {
                        evTimer -= 16.0;
                        evStep++;
                        double deltaHdg = ((evStep & 1) == 0 ? 22.0 : -22.0) * DeterministicMath.DegToRad;
                        heading = baseHeading + deltaHdg;
                        targetAlt = 6500.0 + ((evStep & 1) == 0 ? 180.0 : -180.0);
                    }
                }

                double vz = DeterministicMath.Clamp((targetAlt - pos.Z) * 0.18, -12.0, 12.0);
                double vh = DeterministicMath.Sqrt(DeterministicMath.Max(100.0, speed * speed - vz * vz));
                Vec3 vel = new(DeterministicMath.Sin(heading) * vh, DeterministicMath.Cos(heading) * vh, vz);
                pos += vel * dt;

                ReadOnlySpan<AaaAircraftTarget> tgts =
                    [new(20u, pos, vel, AaaFaction.Allied, WingspanM: 31.6, AltitudeAglM: pos.Z, IsMultiEngine: true)];
                model.Step(dt, tgts, 35.0, null, Vec3.Zero);
                _ = model.DrainFireEvents(fires);
                hits += model.DrainDamageEvents(dmgs);
            }

            return hits;
        }

        // Aggregate across 6 deterministic runs so Poisson sampling variance is smoothed.
        int steadyTotal = 0;
        int evadingTotal = 0;
        for (ulong s = 1; s <= 6; s++)
        {
            steadyTotal += SimulateBomberPass(evading: false, seed: 0xB170_0000UL + s * 97UL);
            evadingTotal += SimulateBomberPass(evading: true, seed: 0xB170_0000UL + s * 97UL);
        }

        Assert.True(steadyTotal >= 12, $"Steady straight-and-level B-17G should take meaningful flak damage (got {steadyTotal}).");
        Assert.True(
            steadyTotal >= 4 * System.Math.Max(1, evadingTotal),
            $"Steady B-17G ({steadyTotal} hits) must sustain >= 4x more hits than evading B-17G ({evadingTotal} hits).");
    }

    [Fact]
    public void Heavy88Battery_FiresZeroAimedShotsAt560KmhLowCrosserAt400m()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        AaaSiteSpec battery = BuildHeavy88Battery(803, "low-fast-88-battery");
        var model = new AaaBatteryModel([battery], [Vec3.Zero], catalog, seed: 803UL);

        Span<AaaFireRecord> fires = stackalloc AaaFireRecord[AaaBatteryModel.MaxFireEvents];
        Span<AaaAirframeDamageEvent> dmgs = stackalloc AaaAirframeDamageEvent[AaaBatteryModel.MaxDamageEvents];

        // 560 km/h (155.6 m/s) fighter crossing at 250 m AGL, passing 400 m slant range (~312 m horizontal offset).
        double speed = 155.6;
        Vec3 pos = new(-700.0, 312.0, 250.0);
        Vec3 vel = new(speed, 0.0, 0.0);

        int shots = 0;
        int hits = 0;
        const double dt = 0.05;
        for (int i = 0; i < 200; i++) // 10 s pass
        {
            pos += vel * dt;
            ReadOnlySpan<AaaAircraftTarget> tgts =
                [new(30u, pos, vel, AaaFaction.Allied, WingspanM: 10.5, AltitudeAglM: 250.0, IsMultiEngine: false)];
            model.Step(dt, tgts, 35.0, null, Vec3.Zero);

            int nf = model.DrainFireEvents(fires);
            for (int f = 0; f < nf; f++)
            {
                if (fires[f].Kind is AaaFireEventKind.HeavyMuzzleFire or AaaFireEventKind.HeavyAirburst)
                {
                    shots++;
                }
            }
            hits += model.DrainDamageEvents(dmgs);
        }

        Assert.Equal(0, shots);
        Assert.Equal(0, hits);

        // Also directly prove AaaTurretKinematics saturates on this 28.5°/s crossing rate for an 11°/s 8.8 cm mount.
        Assert.True(catalog.TryGetEquipment("flak-88-36", out AaaEquipmentSpec? flak88));
        AaaTurretKinematics.ComputeAngularRates(Vec3.Zero, new Vec3(0.0, 312.0, 250.0), vel, out double azRate, out double elRate, out _);
        Assert.True(DeterministicMath.Abs(azRate) * (180.0 / DeterministicMath.Pi) > 25.0);

        var turret = new AaaTurretState { CurrentAzimuthRad = 0.0, CurrentElevationRad = 35.0 * DeterministicMath.DegToRad };
        AaaTurretKinematics.StepSlew(ref turret, 0.0, 38.7 * DeterministicMath.DegToRad, flak88!, 1.0, 0.05, azRate, elRate);
        Assert.True(turret.ZenithSaturated);
        Assert.False(turret.LaidToleranceMet);
        Assert.True(turret.SlewRateUtil01 > 1.0);
    }

    [Fact]
    public void ZenithDeadCone_RadarClutterFloors_StereoR2Error_AndFriendlyDeconfliction()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        Assert.True(catalog.TryGetEquipment("flak-88-36", out AaaEquipmentSpec? flak88));
        Assert.True(catalog.TryGetEquipment("wurzburg", out AaaEquipmentSpec? wurzburg));
        Assert.True(catalog.TryGetEquipment("scr-584", out AaaEquipmentSpec? scr584));

        // 1. Zenith dead cone: target passing within 5° of zenith (elevation = 86°).
        var turret = new AaaTurretState
        {
            CurrentAzimuthRad = 0.0,
            CurrentElevationRad = 80.0 * DeterministicMath.DegToRad,
        };
        AaaTurretKinematics.StepSlew(ref turret, 0.0, 86.0 * DeterministicMath.DegToRad, flak88!, 1.0, 0.5);
        Assert.True(turret.ZenithSaturated);
        Assert.False(turret.LaidToleranceMet);

        // 2. Radar clutter floor: 200 m AGL target breaks Würzburg (min 350 m AGL) while SCR-584 (min 150 m AGL) holds lock!
        Vec3 lowTarget = new(1800.0, 0.0, 200.0); // elev = 6.34°, AGL = 200 m
        Assert.False(AaaSensorTracker.IsRadarClutterClear(wurzburg!, Vec3.Zero, lowTarget, 200.0));
        Assert.True(AaaSensorTracker.IsRadarClutterClear(scr584!, Vec3.Zero, lowTarget, 200.0));

        // 3. Stereoscopic quadratic R^2 error for Em 4m R (B=4 m, M=24x): ~11 m @ 3 km, ~43 m @ 6 km, ~97 m @ 9 km.
        double s3 = AaaSensorTracker.ComputeStereoRangeSigmaM(3000.0, 4.0, 24.0, sunGlare: false);
        double s6 = AaaSensorTracker.ComputeStereoRangeSigmaM(6000.0, 4.0, 24.0, sunGlare: false);
        double s9 = AaaSensorTracker.ComputeStereoRangeSigmaM(9000.0, 4.0, 24.0, sunGlare: false);
        Assert.InRange(s3, 9.0, 13.0);
        Assert.InRange(s6, 39.0, 48.0);
        Assert.InRange(s9, 90.0, 105.0);
        Assert.InRange(s6 / s3, 3.8, 4.2); // exact R^2 scaling

        // 4. Friendly deconfliction (Sperrhöhe): friendly fighter within 500 m of enemy bomber triggers HoldFireFriendly.
        AaaSiteSpec battery = BuildHeavy88Battery(804, "friendly-deconflict-88");
        var model = new AaaBatteryModel([battery], [Vec3.Zero], catalog, seed: 804UL);
        Span<AaaFireRecord> fires = stackalloc AaaFireRecord[AaaBatteryModel.MaxFireEvents];
        Vec3 bomberPos = new(4200.0, 0.0, 5200.0);
        Vec3 bomberVel = new(-95.0, 0.0, 0.0);
        int shotsFired = 0;

        for (int i = 0; i < 60; i++) // 30 s with friendly escort dogfighting 400 m away
        {
            bomberPos += bomberVel * 0.5;
            ReadOnlySpan<AaaAircraftTarget> tgts =
            [
                new(40u, bomberPos, bomberVel, AaaFaction.Allied, WingspanM: 31.6, AltitudeAglM: 5200.0, IsMultiEngine: true),
                new(41u, bomberPos + new Vec3(0.0, 400.0, 0.0), bomberVel, AaaFaction.Axis, WingspanM: 10.5, AltitudeAglM: 5200.0),
            ];
            model.Step(0.5, tgts, 35.0, null, Vec3.Zero);
            int nf = model.DrainFireEvents(fires);
            for (int f = 0; f < nf; f++)
            {
                if (fires[f].Kind is AaaFireEventKind.HeavyMuzzleFire or AaaFireEventKind.HeavyAirburst)
                {
                    shotsFired++;
                }
            }
        }

        Assert.Equal(AaaHeavyFireMode.HoldFireFriendly, model.GetSiteFireMode(0));
        Assert.Equal(0, shotsFired);
    }

    [Fact]
    public void HeavyDirector_NeverPeeksAtTargetVelocity_AndIsZeroAllocDeterministic()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        AaaSiteSpec battery = BuildHeavy88Battery(805, "no-vel-peek");

        // Feed identical true position trajectories with completely different fake target.Velocity values:
        // heavy director tracks & shots MUST be bit-identical because director never reads target.Velocity!
        var mA = new AaaBatteryModel([battery], [Vec3.Zero], catalog, seed: 555UL);
        var mB = new AaaBatteryModel([battery], [Vec3.Zero], catalog, seed: 555UL);

        Vec3 pos = new(4500.0, 1000.0, 5000.0);
        Vec3 trueVel = new(-100.0, 0.0, 0.0);
        Span<AaaFireRecord> fa = stackalloc AaaFireRecord[AaaBatteryModel.MaxFireEvents];
        Span<AaaFireRecord> fb = stackalloc AaaFireRecord[AaaBatteryModel.MaxFireEvents];

        for (int i = 0; i < 60; i++)
        {
            pos += trueVel * 0.5;
            ReadOnlySpan<AaaAircraftTarget> ta = [new(1u, pos, trueVel, AaaFaction.Allied, IsMultiEngine: true)];
            ReadOnlySpan<AaaAircraftTarget> tb = [new(1u, pos, new Vec3(999.0, -777.0, 555.0), AaaFaction.Allied, IsMultiEngine: true)];
            mA.Step(0.5, ta, 30.0, null, Vec3.Zero);
            mB.Step(0.5, tb, 30.0, null, Vec3.Zero);

            int na = mA.DrainFireEvents(fa);
            int nb = mB.DrainFireEvents(fb);
            Assert.Equal(na, nb);
            for (int f = 0; f < na; f++)
            {
                Assert.Equal(fa[f], fb[f]);
            }
        }

        Assert.True(mA.TryGetSiteDirectorTrack(0, out _, out Vec3 estPosA, out Vec3 estVelA, out _));
        Assert.True(mB.TryGetSiteDirectorTrack(0, out _, out Vec3 estPosB, out Vec3 estVelB, out _));
        Assert.Equal(estPosA, estPosB);
        Assert.Equal(estVelA, estVelB);
        Assert.InRange(estVelA.X, -125.0, -75.0); // converged onto real -100 m/s strictly from noisy positions!

        // Zero-allocation verification across 32 active batteries.
        var sites = new AaaSiteSpec[32];
        var origins = new Vec3[32];
        for (int i = 0; i < 32; i++)
        {
            sites[i] = BuildHeavy88Battery((ushort)(900 + i), $"alloc-bat-{i}");
            origins[i] = new Vec3((i % 8) * 1500.0, (i / 8) * 1500.0, 0.0);
        }
        var fleet = new AaaBatteryModel(sites, origins, catalog, seed: 900UL);
        var targets = new AaaAircraftTarget[]
        {
            new(1u, new Vec3(4000.0, 3000.0, 5500.0), new Vec3(-100.0, 0.0, 0.0), AaaFaction.Allied, IsMultiEngine: true),
        };
        var wind = new Vec3(5.0, 2.0, 0.0);

        long minAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            fleet.Step(0.05, targets, 30.0, null, wind);
        });
        Assert.Equal(0L, minAlloc);
    }
}

[Collection(WallClockCollection.Name)]
[Trait("Category", WallClockCollection.Name)]
public sealed class AaaHeavyFireControlTimingTests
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
    public void ThirtyTwoActiveHeavyBatteries_Meet0_20MsPerTickCpuBudget()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        var sites = new AaaSiteSpec[32];
        var origins = new Vec3[32];
        for (int i = 0; i < 32; i++)
        {
            sites[i] = new AaaSiteSpec
            {
                Id = (ushort)(1200 + i),
                Slug = $"perf-bat-{i}",
                Name = $"Perf Battery {i}",
                Theatre = "test",
                Faction = AaaFaction.Axis,
                SectorId = "test",
                Units =
                [
                    new AaaSiteUnitPlacement { EquipmentId = "wurzburg", OffsetEastM = -40, OffsetNorthM = 0 },
                    new AaaSiteUnitPlacement { EquipmentId = "kommandogeraet-40", OffsetEastM = 0, OffsetNorthM = 0 },
                    new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = 30, OffsetNorthM = 20 },
                    new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = 30, OffsetNorthM = -20 },
                    new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = -30, OffsetNorthM = 20 },
                    new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = -30, OffsetNorthM = -20 },
                ],
            };
            origins[i] = new Vec3((i % 8) * 1200.0, (i / 8) * 1200.0, 0.0);
        }

        var fleet = new AaaBatteryModel(sites, origins, catalog, seed: 1200UL);
        var targets = new AaaAircraftTarget[]
        {
            new(1u, new Vec3(4000.0, 2000.0, 5500.0), new Vec3(-100.0, 0.0, 0.0), AaaFaction.Allied, IsMultiEngine: true),
            new(2u, new Vec3(4200.0, 2300.0, 5600.0), new Vec3(-100.0, 0.0, 0.0), AaaFaction.Allied, IsMultiEngine: true),
        };
        var wind = new Vec3(6.0, 2.0, 0.0);
        var fireBuf = new AaaFireRecord[AaaBatteryModel.MaxFireEvents];
        var dmgBuf = new AaaAirframeDamageEvent[AaaBatteryModel.MaxDamageEvents];

        // Warm up JIT + acquisition so all 32 batteries are actively tracking & firing.
        for (int w = 0; w < 220; w++)
        {
            fleet.Step(0.05, targets, 30.0, null, wind);
            _ = fleet.DrainFireEvents(fireBuf);
            _ = fleet.DrainDamageEvents(dmgBuf);
        }

        var sw = Stopwatch.StartNew();
        const int benchTicks = 120;
        for (int t = 0; t < benchTicks; t++)
        {
            fleet.Step(0.05, targets, 30.0, null, wind);
            _ = fleet.DrainFireEvents(fireBuf);
            _ = fleet.DrainDamageEvents(dmgBuf);
        }
        sw.Stop();

        double msPerTick = sw.Elapsed.TotalMilliseconds / benchTicks;
        Assert.True(msPerTick <= 0.20, $"32 active heavy batteries took {msPerTick:F4} ms/tick (budget <= 0.20 ms/tick).");
    }
}
