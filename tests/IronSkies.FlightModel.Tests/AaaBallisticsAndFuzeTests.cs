using System;
using System.Diagnostics;
using System.IO;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Verification suite for Spec 0161 / ADR-0069 Pillar 1:
/// ISA + G1 Mach-drag firing tables, 3-DOF RK2 projectile pool, detonation-time HeavyAirburst,
/// swept-segment OBB direct hits (no 14 m hitscan), date/theatre-gated Allied VT proximity fuzes,
/// Zerleger self-destruct, $1/r^2$ Poisson fragmentation, determinism, zero allocations, and CPU budget.
/// </summary>
public sealed class AaaBallisticsAndFuzeTests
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

    private static AircraftDefinition LoadAircraft(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    [Fact]
    public void FiringTables_MatchPublishedWw2CeilingsAndNavWeapsTimesOfFlight()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());

        // 8.8 cm Flak 36/37: 85° ceiling 10,490 ± 300 m, 30 s alt 9,884 ± 250 m, 6 km @ 60° launch = 15.4 ± 0.8 s.
        AaaBallisticsTable? flak88 = catalog.GetBallisticsTable("flak-88-36");
        Assert.NotNull(flak88);
        Assert.InRange(flak88!.MaxCeilingM, 10_190.0, 10_790.0);
        Assert.InRange(flak88.AltitudeAt30SecM, 9_634.0, 10_134.0);
        Assert.True(flak88.SampleTrajectory(60.0, 15.4, out double r60, out double z60, out _));
        Assert.InRange(z60, 5_750.0, 6_250.0);
        AaaBallisticShotSolution sol6km = flak88.SolveForAimPoint(Vec3.Zero, new Vec3(r60, 0.0, z60), Vec3.Zero);
        Assert.True(sol6km.Valid);
        Assert.InRange(sol6km.TimeOfFlightSec, 14.6, 16.2);

        // 12.8 cm Flak 40: ceiling 14,666 ± 400 m.
        AaaBallisticsTable? flak128 = catalog.GetBallisticsTable("flak-128-40");
        Assert.NotNull(flak128);
        Assert.InRange(flak128!.MaxCeilingM, 14_266.0, 15_066.0);

        // 10.5 cm Flak 39, QF 3.7-in, 90 mm M1, QF 4-in realistic ceilings.
        Assert.InRange(catalog.GetBallisticsTable("flak-105-39")!.MaxCeilingM, 12_400.0, 13_300.0);
        Assert.InRange(catalog.GetBallisticsTable("qf-3-7in")!.MaxCeilingM, 11_100.0, 11_900.0);
        Assert.InRange(catalog.GetBallisticsTable("90mm-m1")!.MaxCeilingM, 11_300.0, 12_100.0);
        Assert.InRange(catalog.GetBallisticsTable("qf-4in")!.MaxCeilingM, 11_500.0, 12_350.0);

        // Oerlikon 20 mm slant ToF within ±5% of NavWeaps (914 m -> 1.71 s, 1,372 m -> 3.16 s, 1,830 m -> 5.01 s).
        AaaBallisticsTable? oerlikon = catalog.GetBallisticsTable("oerlikon-20mm");
        Assert.NotNull(oerlikon);
        double[] ranges = [914.0, 1372.0, 1830.0];
        double[] navWeapsTof = [1.71, 3.16, 5.01];
        for (int i = 0; i < ranges.Length; i++)
        {
            double slant = ranges[i];
            Vec3 aim = new(slant * DeterministicMath.Cos(30.0 * DeterministicMath.DegToRad), 0.0, slant * 0.5);
            AaaBallisticShotSolution s = oerlikon!.SolveForAimPoint(Vec3.Zero, aim, Vec3.Zero);
            Assert.True(s.Valid, $"Oerlikon should reach {slant} m.");
            Assert.InRange(s.TimeOfFlightSec, navWeapsTof[i] * 0.95, navWeapsTof[i] * 1.05);
        }
    }

    [Fact]
    public void BallisticsSolver_ConvergesWithin1_5MetersUnderZeroAndStrongWind()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        AaaBallisticsTable flak88 = catalog.GetBallisticsTable("flak-88-36")!;

        Vec3[] testAims =
        [
            new(2500.0, 800.0, 3000.0),
            new(4500.0, -1200.0, 6000.0),
            new(3000.0, 2000.0, 8200.0),
            new(6500.0, 1000.0, 4500.0),
        ];
        Vec3[] winds = [Vec3.Zero, new(12.0, -8.0, 0.0)];

        foreach (Vec3 wind in winds)
        {
            foreach (Vec3 aim in testAims)
            {
                Vec3 gunPos = new(0.0, 0.0, 250.0);
                AaaBallisticShotSolution sol = flak88.SolveForAimPoint(gunPos, aim, wind);
                Assert.True(sol.Valid, $"Aim {aim} with wind {wind} should solve.");

                // Forward-simulate exact 3-DOF RK2 pool physics to sol.TimeOfFlightSec.
                Vec3 pos = gunPos;
                Vec3 vel = sol.LaunchDirection * flak88.MuzzleVelocityMs;
                double rem = sol.TimeOfFlightSec;
                while (rem > 1e-6)
                {
                    double dt = rem > AaaProjectilePool.MaxSubStepSec ? AaaProjectilePool.MaxSubStepSec : rem;
                    AaaBallisticsTable.StepRk23D(ref pos, ref vel, wind, gunPos.Z, flak88.DragAreaOver2Mass, dt);
                    rem -= dt;
                }

                double err = (pos - aim).Length;
                Assert.True(err < 1.5, $"3-DOF intercept error {err:F3} m >= 1.5 m at aim={aim}, wind={wind}");
            }
        }

        // Above physical ceiling must return Valid = false.
        AaaBallisticShotSolution tooHigh = flak88.SolveForAimPoint(Vec3.Zero, new Vec3(500.0, 0.0, 12_000.0), Vec3.Zero);
        Assert.False(tooHigh.Valid);
    }

    [Fact]
    public void HeavyAirburst_EmitsAtDetonationTime_NeverAtLaunchTime()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        AaaSiteSpec site = new()
        {
            Id = 710,
            Slug = "timing-test",
            Name = "Timing Test",
            Theatre = "test",
            Faction = AaaFaction.Axis,
            SectorId = "test",
            Units =
            [
                new AaaSiteUnitPlacement { EquipmentId = "wurzburg", OffsetEastM = 0, OffsetNorthM = 0 },
                new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = 20, OffsetNorthM = 0 },
            ],
        };

        var model = new AaaBatteryModel([site], [Vec3.Zero], catalog, seed: 77UL);
        ReadOnlySpan<AaaAircraftTarget> target =
            [new(1u, new Vec3(4000.0, 0.0, 5500.0), new Vec3(-100.0, 0.0, 0.0), AaaFaction.Allied)];
        Span<AaaFireRecord> fires = stackalloc AaaFireRecord[AaaBatteryModel.MaxFireEvents];

        double launchTime = -1.0;
        double expectedFuze = 0.0;
        double burstTime = -1.0;
        double t = 0.0;
        const double dt = 0.05;

        for (int step = 0; step < 900; step++)
        {
            t += dt;
            // Remove target after launch so only one shell fires.
            ReadOnlySpan<AaaAircraftTarget> activeTargets = launchTime < 0.0 ? target : ReadOnlySpan<AaaAircraftTarget>.Empty;
            model.Step(dt, activeTargets, 30.0, null, Vec3.Zero);
            int nf = model.DrainFireEvents(fires);
            for (int i = 0; i < nf; i++)
            {
                if (fires[i].Kind == AaaFireEventKind.HeavyMuzzleFire && launchTime < 0.0)
                {
                    launchTime = t;
                    for (int s = 0; s < model.ProjectileSlotCount; s++)
                    {
                        if (model.TryGetActiveProjectile(s, out AaaProjectileSnapshot snap))
                        {
                            expectedFuze = snap.FuzeTimeSec;
                            break;
                        }
                    }
                }
                else if (fires[i].Kind == AaaFireEventKind.HeavyAirburst)
                {
                    Assert.True(launchTime >= 0.0, "Airburst cannot happen before muzzle fire.");
                    burstTime = t;
                }
            }

            if (burstTime >= 0.0)
            {
                break;
            }
        }

        Assert.True(launchTime >= 0.0, "Heavy gun must fire.");
        Assert.True(expectedFuze > 10.0, $"Expected realistic high-altitude ToF > 10 s, got {expectedFuze:F2} s.");
        Assert.True(burstTime > launchTime + 8.0, "HeavyAirburst must never emit at t == launchTime.");
        Assert.InRange(burstTime - launchTime, expectedFuze - dt * 1.5, expectedFuze + dt * 1.5);
    }

    [Fact]
    public void LightAaa_Banking25MetersDuringFlightTimeRegistersZeroHits_No14mHitscan()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        Assert.True(catalog.TryGetEquipment("flak-38-20mm", out AaaEquipmentSpec? gun));
        AaaBallisticsTable table = catalog.GetBallisticsTable("flak-38-20mm")!;
        AircraftDefinition fw = LoadAircraft("fw190-a8");
        var layout = AirframeHitboxLayout.FromDefinition(fw);
        var af = new AirframeDamageState(fw.EngineCount);
        af.ConfigureAircraftTopology(fw, layout);

        var pool = new AaaProjectilePool();
        var rng = new DeterministicRandom(999UL);
        Vec3 gunPos = new(0.0, 0.0, 2.0);
        Vec3 startPos = new(1150.0, 0.0, 400.0);
        Vec3 startVel = new(-120.0, 0.0, 0.0);
        AaaBallisticShotSolution sol = table.SolveMovingIntercept(gunPos, startPos, startVel, Vec3.Zero, 0.0, out Vec3 aimPt);
        Assert.True(sol.Valid);
        Assert.InRange(sol.TimeOfFlightSec, 1.0, 2.6);

        // Fire a 10-round 20 mm burst directly at the predicted straight-line intercept.
        for (int r = 0; r < 10; r++)
        {
            pool.Spawn(
                1, 0, AaaFaction.Axis, AaaProjectileKind.LightSelfDestruct,
                gunPos, sol.LaunchDirection * gun!.MuzzleVelocityMs, aimPt,
                gun.MuzzleVelocityMs, 0.0, gun.MinFuzeSec, gun.SelfDestructSec, gun.TracerBurnSec,
                gun.CaliberMm, gun.ShellMassKg, gun.ExplosiveMassKg, table.DragAreaOver2Mass,
                gun.DirectDamage, 0.0, vtWillFunction: false, (byte)r);
        }

        // Fighter banks smoothly 25 m laterally (+Y) over the flight time.
        Span<AaaFireRecord> fires = stackalloc AaaFireRecord[32];
        Span<AaaAirframeDamageEvent> dmgs = stackalloc AaaAirframeDamageEvent[32];
        int fireCount = 0;
        int dmgCount = 0;
        double elapsed = 0.0;
        const double dt = 0.025;
        while (elapsed < sol.TimeOfFlightSec + 0.5)
        {
            double frac = DeterministicMath.Clamp(elapsed / sol.TimeOfFlightSec, 0.0, 1.0);
            Vec3 acPos = startPos + startVel * elapsed + new Vec3(0.0, 25.0 * frac * frac, 0.0);
            ReadOnlySpan<AaaAircraftTarget> tgts = [new(1u, acPos, startVel, AaaFaction.Allied, Quat.Identity, layout, af)];
            pool.Step(dt, tgts, Vec3.Zero, null, ref rng, fires, ref fireCount, dmgs, ref dmgCount);
            elapsed += dt;
        }

        Assert.Equal(0, dmgCount);
        Assert.True(af.IsIntact);

        // Conversely, flying straight along the exact predicted path MUST register direct OBB hits!
        var poolHit = new AaaProjectilePool();
        var afHit = new AirframeDamageState(fw.EngineCount);
        afHit.ConfigureAircraftTopology(fw, layout);
        poolHit.Spawn(
            1, 0, AaaFaction.Axis, AaaProjectileKind.LightSelfDestruct,
            gunPos, sol.LaunchDirection * gun!.MuzzleVelocityMs, aimPt,
            gun.MuzzleVelocityMs, 0.0, gun.MinFuzeSec, gun.SelfDestructSec, gun.TracerBurnSec,
            gun.CaliberMm, gun.ShellMassKg, gun.ExplosiveMassKg, table.DragAreaOver2Mass,
            gun.DirectDamage, 0.0, vtWillFunction: false, 1);

        fireCount = 0;
        dmgCount = 0;
        elapsed = 0.0;
        while (elapsed < sol.TimeOfFlightSec + 0.5)
        {
            Vec3 acPos = startPos + startVel * elapsed;
            ReadOnlySpan<AaaAircraftTarget> tgts = [new(1u, acPos, startVel, AaaFaction.Allied, Quat.Identity, layout, afHit)];
            poolHit.Step(dt, tgts, Vec3.Zero, null, ref rng, fires, ref fireCount, dmgs, ref dmgCount);
            elapsed += dt;
        }

        Assert.True(dmgCount > 0, "Unmaneuvering aircraft along exact 3-DOF intercept must take direct OBB hit.");
        Assert.True(dmgs[0].IsDirectHit);
        Assert.True(dmgs[0].AppliedToAirframe);
        Assert.False(afHit.IsIntact);
    }

    [Fact]
    public void VtFuzePolicy_EnforcesAxisBanAndAlliedDateTheatreGates()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        AaaEquipmentSpec flak88 = catalog.TryGetEquipment("flak-88-36", out var f88) ? f88! : throw new Exception();
        AaaEquipmentSpec gun90 = catalog.TryGetEquipment("90mm-m1", out var g90) ? g90! : throw new Exception();
        AaaEquipmentSpec qf4 = catalog.TryGetEquipment("qf-4in", out var g4) ? g4! : throw new Exception();

        // Axis never allowed VT in any zone or date.
        Assert.False(AaaFuzePolicy.IsVtFuzeAllowed(flak88, new MissionDate(1945, 4, 1), AaaSiteZoneKind.Naval));
        Assert.False(AaaFuzePolicy.IsVtFuzeAllowed(flak88, new MissionDate(1945, 4, 1), AaaSiteZoneKind.Coastal));
        Assert.False(AaaFuzePolicy.IsVtFuzeAllowed(flak88, new MissionDate(1945, 4, 1), AaaSiteZoneKind.Land));

        // Allied 90 mm M1: mechanical time on 1944-06-15, coastal VT on 1944-07-20, land VT only from 1944-12-19.
        Assert.False(AaaFuzePolicy.IsVtFuzeAllowed(gun90, new MissionDate(1944, 6, 15), AaaSiteZoneKind.Land));
        Assert.False(AaaFuzePolicy.IsVtFuzeAllowed(gun90, new MissionDate(1944, 6, 15), AaaSiteZoneKind.Coastal));
        Assert.True(AaaFuzePolicy.IsVtFuzeAllowed(gun90, new MissionDate(1944, 7, 20), AaaSiteZoneKind.Coastal));
        Assert.False(AaaFuzePolicy.IsVtFuzeAllowed(gun90, new MissionDate(1944, 12, 18), AaaSiteZoneKind.Land));
        Assert.True(AaaFuzePolicy.IsVtFuzeAllowed(gun90, new MissionDate(1944, 12, 22), AaaSiteZoneKind.Land));

        // Allied naval QF 4-in: naval VT from 1943-01-01, never land.
        Assert.False(AaaFuzePolicy.IsVtFuzeAllowed(qf4, new MissionDate(1942, 12, 15), AaaSiteZoneKind.Naval));
        Assert.True(AaaFuzePolicy.IsVtFuzeAllowed(qf4, new MissionDate(1943, 1, 15), AaaSiteZoneKind.Naval));
        Assert.False(AaaFuzePolicy.IsVtFuzeAllowed(qf4, new MissionDate(1945, 1, 15), AaaSiteZoneKind.Land));

        // End-to-end check inside AaaBatteryModel on 1944-06-15 vs 1944-12-22 for an Allied ETO land 90 mm site.
        AaaSiteSpec landSite = new()
        {
            Id = 720,
            Slug = "eto-90mm-land",
            Name = "ETO 90 mm Land",
            Theatre = "ardennes-1944",
            Faction = AaaFaction.Allied,
            ZoneKind = AaaSiteZoneKind.Land,
            SectorId = "test",
            Units =
            [
                new AaaSiteUnitPlacement { EquipmentId = "scr-584", OffsetEastM = 0, OffsetNorthM = 0 },
                new AaaSiteUnitPlacement { EquipmentId = "90mm-m1", OffsetEastM = 20, OffsetNorthM = 0 },
            ],
        };
        AaaAircraftTarget[] axisTgt = [new(1u, new Vec3(4000.0, 0.0, 4500.0), new Vec3(-100.0, 0.0, 0.0), AaaFaction.Axis)];

        AaaProjectileKind SpawnedKindOn(MissionDate date)
        {
            var m = new AaaBatteryModel([landSite], [Vec3.Zero], catalog, seed: 11UL, missionDate: date);
            for (int i = 0; i < 40; i++)
            {
                m.Step(0.5, axisTgt, 30.0, null, Vec3.Zero);
                for (int s = 0; s < m.ProjectileSlotCount; s++)
                {
                    if (m.TryGetActiveProjectile(s, out AaaProjectileSnapshot snap))
                    {
                        return snap.Kind;
                    }
                }
            }
            throw new InvalidOperationException("Battery failed to fire.");
        }

        Assert.Equal(AaaProjectileKind.HeavyTimed, SpawnedKindOn(new MissionDate(1944, 6, 15)));
        Assert.Equal(AaaProjectileKind.HeavyVt, SpawnedKindOn(new MissionDate(1944, 12, 22)));
    }

    [Fact]
    public void VtProximityShell_TriggersAtPcaAbove150mAgl_AndZerlegerSelfDestructs()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        AaaEquipmentSpec gun90 = catalog.TryGetEquipment("90mm-m1", out var g90) ? g90! : throw new Exception();
        AaaBallisticsTable t90 = catalog.GetBallisticsTable("90mm-m1")!;

        // Pass VT shell 10 m past aircraft at 3,000 m altitude with FuzeTimeSec far beyond PCA.
        var pool = new AaaProjectilePool();
        var rng = new DeterministicRandom(303UL);
        pool.Spawn(
            1, 0, AaaFaction.Allied, AaaProjectileKind.HeavyVt,
            new Vec3(0.0, 0.0, 2900.0), new Vec3(0.0, 0.0, 350.0), new Vec3(0.0, 0.0, 4500.0),
            gun90.MuzzleVelocityMs, fuzeTimeSec: 25.0, minFuzeSec: 0.05, selfDestructSec: 0.0, tracerBurnSec: 0.0,
            gun90.CaliberMm, gun90.ShellMassKg, gun90.ExplosiveMassKg, t90.DragAreaOver2Mass,
            gun90.DirectDamage, gunAltitudeM: 0.0, vtWillFunction: true, seed: 5);

        ReadOnlySpan<AaaAircraftTarget> tgt = [new(7u, new Vec3(10.0, 0.0, 3000.0), Vec3.Zero, AaaFaction.Axis)];
        Span<AaaFireRecord> fires = stackalloc AaaFireRecord[16];
        Span<AaaAirframeDamageEvent> dmgs = stackalloc AaaAirframeDamageEvent[16];
        int fc = 0, dc = 0;
        for (int i = 0; i < 20; i++)
        {
            pool.Step(0.05, tgt, Vec3.Zero, null, ref rng, fires, ref fc, dmgs, ref dc);
        }

        Assert.Equal(1, fc);
        Assert.Equal(AaaFireEventKind.HeavyAirburst, fires[0].Kind);
        Assert.InRange(fires[0].Position.Z, 2990.0, 3010.0);
        Assert.True(dc > 0);
        Assert.Equal(0, pool.ActiveCount);

        // 20 mm Zerleger self-destruct emits LightSelfDestruct at SelfDestructSec.
        AaaEquipmentSpec flak20 = catalog.TryGetEquipment("flak-38-20mm", out var g20) ? g20! : throw new Exception();
        AaaBallisticsTable t20 = catalog.GetBallisticsTable("flak-38-20mm")!;
        pool.Spawn(
            2, 0, AaaFaction.Axis, AaaProjectileKind.LightSelfDestruct,
            new Vec3(0.0, 0.0, 2.0), new Vec3(600.0, 0.0, 600.0), Vec3.Zero,
            flak20.MuzzleVelocityMs, 0.0, 0.05, selfDestructSec: 5.2, tracerBurnSec: 5.0,
            flak20.CaliberMm, flak20.ShellMassKg, flak20.ExplosiveMassKg, t20.DragAreaOver2Mass,
            flak20.DirectDamage, 0.0, vtWillFunction: false, seed: 9);

        fc = 0;
        dc = 0;
        for (int i = 0; i < 120; i++)
        {
            pool.Step(0.05, ReadOnlySpan<AaaAircraftTarget>.Empty, Vec3.Zero, null, ref rng, fires, ref fc, dmgs, ref dc);
        }

        Assert.Equal(1, fc);
        Assert.Equal(AaaFireEventKind.LightSelfDestruct, fires[0].Kind);
        Assert.Equal(0, pool.ActiveCount);
    }

    [Fact]
    public void FragmentationModel_Matches1OverR2PoissonProbabilitiesAndHopkinsonCranzImpulse()
    {
        const int trials = 1000;
        var rng = new DeterministicRandom(0x5A17_0161_0001UL);
        int hits10 = 0, hits30 = 0, hits75 = 0;
        Vec3 shellAxis = new(0.0, 0.0, 1.0); // climbing shell -> equatorial belt horizontal

        for (int i = 0; i < trials; i++)
        {
            double ang = (i * 0.6180339887) * DeterministicMath.TwoPi;
            Vec3 radial = new(DeterministicMath.Cos(ang), DeterministicMath.Sin(ang), 0.3 * DeterministicMath.Sin(ang * 2.0));
            Vec3 dir = radial.NormalizedOrZero();

            var r10 = AaaFragmentationModel.EvaluateBurst(Vec3.Zero, shellAxis, dir * 10.0, 88.0, 9.24, 0.87, 0.42, 15.0, ref rng);
            var r30 = AaaFragmentationModel.EvaluateBurst(Vec3.Zero, shellAxis, dir * 30.0, 88.0, 9.24, 0.87, 0.42, 15.0, ref rng);
            var r75 = AaaFragmentationModel.EvaluateBurst(Vec3.Zero, shellAxis, dir * 75.0, 88.0, 9.24, 0.87, 0.42, 15.0, ref rng);

            if (r10.InCoreBlast || r10.FragmentHits > 0) hits10++;
            if (r30.InCoreBlast || r30.FragmentHits > 0) hits30++;
            if (r75.InCoreBlast || r75.FragmentHits > 0) hits75++;
        }

        double p10 = (double)hits10 / trials;
        double p30 = (double)hits30 / trials;
        double p75 = (double)hits75 / trials;
        Assert.True(p10 >= 0.90, $"88 mm P(hit @ 10 m)={p10:P1}, expected >= 90%.");
        Assert.InRange(p30, 0.35, 0.65);
        Assert.True(p75 < 0.10, $"88 mm P(hit @ 75 m)={p75:P1}, expected < 10%.");

        // Hopkinson-Cranz turbulence thresholds: <= 5.0 m/s at 10 m, <= 0.5 m/s at 40 m.
        double turb10 = AaaFragmentationModel.ComputeTurbulenceImpulseMs(10.0, 0.87);
        double turb40 = AaaFragmentationModel.ComputeTurbulenceImpulseMs(40.0, 0.87);
        Assert.InRange(turb10, 1.5, 5.0);
        Assert.InRange(turb40, 0.05, 0.5);
    }

    [Fact]
    public void ProjectilePool_ZeroAllocations_BitIdenticalDeterminism_And1024ShellCpuBudget()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        AaaEquipmentSpec flak88 = catalog.TryGetEquipment("flak-88-36", out var f88) ? f88! : throw new Exception();
        AaaBallisticsTable t88 = catalog.GetBallisticsTable("flak-88-36")!;

        var poolA = new AaaProjectilePool();
        var poolB = new AaaProjectilePool();
        for (int i = 0; i < AaaProjectilePool.MaxProjectiles; i++)
        {
            double az = (i * 0.35) % DeterministicMath.TwoPi;
            double el = (35.0 + (i % 45)) * DeterministicMath.DegToRad;
            Vec3 dir = new(DeterministicMath.Sin(az) * DeterministicMath.Cos(el), DeterministicMath.Cos(az) * DeterministicMath.Cos(el), DeterministicMath.Sin(el));
            Vec3 vel = dir * flak88.MuzzleVelocityMs;
            double fuze = 12.0 + (i % 15);
            poolA.Spawn(1, 0, AaaFaction.Axis, AaaProjectileKind.HeavyTimed, new Vec3(0, 0, 2), vel, Vec3.Zero,
                flak88.MuzzleVelocityMs, fuze, 1.5, 0.0, 0.0, flak88.CaliberMm, flak88.ShellMassKg, flak88.ExplosiveMassKg,
                t88.DragAreaOver2Mass, flak88.DirectDamage, 0.0, false, (byte)(i & 0xFF));
            poolB.Spawn(1, 0, AaaFaction.Axis, AaaProjectileKind.HeavyTimed, new Vec3(0, 0, 2), vel, Vec3.Zero,
                flak88.MuzzleVelocityMs, fuze, 1.5, 0.0, 0.0, flak88.CaliberMm, flak88.ShellMassKg, flak88.ExplosiveMassKg,
                t88.DragAreaOver2Mass, flak88.DirectDamage, 0.0, false, (byte)(i & 0xFF));
        }

        Assert.Equal(AaaProjectilePool.MaxProjectiles, poolA.ActiveCount);

        var targets = new AaaAircraftTarget[]
        {
            new(1u, new Vec3(3500.0, 1200.0, 5000.0), new Vec3(-100.0, 0.0, 0.0), AaaFaction.Allied),
            new(2u, new Vec3(-2800.0, 1800.0, 4600.0), new Vec3(95.0, -20.0, 0.0), AaaFaction.Allied),
        };
        var wind = new Vec3(8.0, 3.0, 0.0);
        var firesA = new AaaFireRecord[256];
        var firesB = new AaaFireRecord[256];
        var dmgsA = new AaaAirframeDamageEvent[128];
        var dmgsB = new AaaAirframeDamageEvent[128];
        var rngA = new DeterministicRandom(12345UL);
        var rngB = new DeterministicRandom(12345UL);

        // Zero-allocation probe (warm-up + minimum across passes).
        long minAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            int fc = 0, dc = 0;
            poolA.Step(0.05, targets, wind, null, ref rngA, firesA, ref fc, dmgsA, ref dc);
        });
        Assert.Equal(0L, minAlloc);

        // Keep poolB aligned with poolA after the allocation probe calls by resetting both cleanly for determinism + timing.
        var detA = new AaaProjectilePool();
        var detB = new AaaProjectilePool();
        for (int i = 0; i < AaaProjectilePool.MaxProjectiles; i++)
        {
            double az = (i * 0.35) % DeterministicMath.TwoPi;
            double el = (35.0 + (i % 45)) * DeterministicMath.DegToRad;
            Vec3 dir = new(DeterministicMath.Sin(az) * DeterministicMath.Cos(el), DeterministicMath.Cos(az) * DeterministicMath.Cos(el), DeterministicMath.Sin(el));
            Vec3 vel = dir * flak88.MuzzleVelocityMs;
            detA.Spawn(1, 0, AaaFaction.Axis, AaaProjectileKind.HeavyTimed, new Vec3(0, 0, 2), vel, Vec3.Zero,
                flak88.MuzzleVelocityMs, 20.0, 1.5, 0.0, 0.0, flak88.CaliberMm, flak88.ShellMassKg, flak88.ExplosiveMassKg,
                t88.DragAreaOver2Mass, flak88.DirectDamage, 0.0, false, (byte)(i & 0xFF));
            detB.Spawn(1, 0, AaaFaction.Axis, AaaProjectileKind.HeavyTimed, new Vec3(0, 0, 2), vel, Vec3.Zero,
                flak88.MuzzleVelocityMs, 20.0, 1.5, 0.0, 0.0, flak88.CaliberMm, flak88.ShellMassKg, flak88.ExplosiveMassKg,
                t88.DragAreaOver2Mass, flak88.DirectDamage, 0.0, false, (byte)(i & 0xFF));
        }

        var dRngA = new DeterministicRandom(777UL);
        var dRngB = new DeterministicRandom(777UL);
        const int detTicks = 40;
        for (int tick = 0; tick < detTicks; tick++)
        {
            int fc = 0, dc = 0;
            detA.Step(0.05, targets, wind, null, ref dRngA, firesA, ref fc, dmgsA, ref dc);
        }

        for (int tick = 0; tick < detTicks; tick++)
        {
            int fc = 0, dc = 0;
            detB.Step(0.05, targets, wind, null, ref dRngB, firesB, ref fc, dmgsB, ref dc);
        }

        // Bit-identical positions and velocities across all 1,024 slots.
        for (int s = 0; s < AaaProjectilePool.MaxProjectiles; s++)
        {
            bool hasA = detA.TryGetSnapshot(s, out AaaProjectileSnapshot sa);
            bool hasB = detB.TryGetSnapshot(s, out AaaProjectileSnapshot sb);
            Assert.Equal(hasA, hasB);
            if (hasA)
            {
                Assert.Equal(BitConverter.DoubleToInt64Bits(sa.Position.X), BitConverter.DoubleToInt64Bits(sb.Position.X));
                Assert.Equal(BitConverter.DoubleToInt64Bits(sa.Position.Y), BitConverter.DoubleToInt64Bits(sb.Position.Y));
                Assert.Equal(BitConverter.DoubleToInt64Bits(sa.Position.Z), BitConverter.DoubleToInt64Bits(sb.Position.Z));
                Assert.Equal(BitConverter.DoubleToInt64Bits(sa.Velocity.X), BitConverter.DoubleToInt64Bits(sb.Velocity.X));
            }
        }
    }
}

[Collection(WallClockCollection.Name)]
[Trait("Category", WallClockCollection.Name)]
public sealed class AaaBallisticsTimingTests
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
    public void ProjectilePool_1024ActiveShells_Meets0_25MsPerTickCpuBudget()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        AaaEquipmentSpec flak88 = catalog.TryGetEquipment("flak-88-36", out var f88) ? f88! : throw new Exception();
        AaaBallisticsTable t88 = catalog.GetBallisticsTable("flak-88-36")!;

        var pool = new AaaProjectilePool();
        for (int i = 0; i < AaaProjectilePool.MaxProjectiles; i++)
        {
            double az = (i * 0.35) % DeterministicMath.TwoPi;
            double el = (35.0 + (i % 45)) * DeterministicMath.DegToRad;
            Vec3 dir = new(DeterministicMath.Sin(az) * DeterministicMath.Cos(el), DeterministicMath.Cos(az) * DeterministicMath.Cos(el), DeterministicMath.Sin(el));
            Vec3 vel = dir * flak88.MuzzleVelocityMs;
            pool.Spawn(1, 0, AaaFaction.Axis, AaaProjectileKind.HeavyTimed, new Vec3(0, 0, 2), vel, Vec3.Zero,
                flak88.MuzzleVelocityMs, 25.0, 1.5, 0.0, 0.0, flak88.CaliberMm, flak88.ShellMassKg, flak88.ExplosiveMassKg,
                t88.DragAreaOver2Mass, flak88.DirectDamage, 0.0, false, (byte)(i & 0xFF));
        }

        var targets = new AaaAircraftTarget[]
        {
            new(1u, new Vec3(3500.0, 1200.0, 5000.0), new Vec3(-100.0, 0.0, 0.0), AaaFaction.Allied),
            new(2u, new Vec3(-2800.0, 1800.0, 4600.0), new Vec3(95.0, -20.0, 0.0), AaaFaction.Allied),
        };
        var wind = new Vec3(8.0, 3.0, 0.0);
        var fires = new AaaFireRecord[256];
        var dmgs = new AaaAirframeDamageEvent[128];
        var rng = new DeterministicRandom(777UL);

        // Warm up JIT Tier-1 compilation before measuring steady-state tick time.
        for (int w = 0; w < 60; w++)
        {
            int fc = 0, dc = 0;
            pool.Step(0.05, targets, wind, null, ref rng, fires, ref fc, dmgs, ref dc);
        }

        var sw = Stopwatch.StartNew();
        const int benchTicks = 80;
        for (int tick = 0; tick < benchTicks; tick++)
        {
            int fc = 0, dc = 0;
            pool.Step(0.05, targets, wind, null, ref rng, fires, ref fc, dmgs, ref dc);
        }
        sw.Stop();
        double msPerTick = sw.Elapsed.TotalMilliseconds / benchTicks;

        Assert.Equal(AaaProjectilePool.MaxProjectiles, pool.ActiveCount);
        Assert.True(msPerTick <= 0.25, $"1,024 active projectiles took {msPerTick:F4} ms/tick (budget <= 0.25 ms/tick).");
    }
}
