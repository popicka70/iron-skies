using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0092 Step 5 deterministic ballistics, convergence, gunner parity, belt ratio,
/// payload-typed impact routing, and replay parity verification suite.
/// </summary>
public sealed class WeaponBallisticsDivergenceTests(ITestOutputHelper output)
{
    private const double Dt = 1.0 / 240.0;

    private static AmmunitionCatalogue LoadCatalogue() =>
        AmmunitionLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "weapons"));

    private readonly record struct TrajectorySample(double TimeS, double DropM, double RemSpeedMs);

    private static TrajectorySample[] MeasureTrajectory(
        string ammoId,
        double muzzleVelocityMs,
        double altitudeM,
        double shooterSpeedMs,
        AmmunitionCatalogue catalogue)
    {
        Assert.True(catalogue.TryGetAmmunition(ammoId, out AmmunitionDefinition ammo));
        var def = new AircraftDefinition
        {
            Id = $"probe-{ammoId}",
            DisplayName = ammoId,
            Weapons =
            [
                new WeaponDefinition
                {
                    Name = ammoId,
                    MuzzleVelocityMs = muzzleVelocityMs,
                    RoundsPerMinute = 600.0,
                    Ammo = 5,
                    Damage = 10.0,
                    DispersionRad = 0.0,
                    DragFactorM2PerKg = ammo.DragFactorM2PerKg,
                    MuzzleOffsetBody = Vec3.Zero,
                },
            ],
        };

        var ws = new WeaponSystem(def, 1001UL, catalogue);
        // Body +X -> ENU +X, Body +Z down -> ENU -Z (level flight along +X).
        Quat levelEast = Quat.FromAxisAngle(Vec3.UnitX, DeterministicMath.Pi);
        Vec3 shooterPos = new(0.0, 0.0, altitudeM);
        Vec3 shooterVel = new(shooterSpeedMs, 0.0, 0.0);

        ws.Step(true, levelEast, shooterPos, shooterVel, FlatGround.Instance, Dt);
        Assert.Single(ws.Projectiles);

        double[] targetRanges = [300.0, 500.0, 800.0];
        var results = new TrajectorySample[targetRanges.Length];
        int nextIdx = 0;

        double prevRelX = 0.0;
        double prevDrop = 0.0;
        double prevSpeed = muzzleVelocityMs;
        double prevTime = 0.0;

        for (int step = 1; step <= 240 * 4 && nextIdx < targetRanges.Length; step++)
        {
            shooterPos += shooterVel * Dt;
            ws.Step(false, levelEast, shooterPos, shooterVel, FlatGround.Instance, Dt);
            if (ws.Projectiles.Count == 0)
            {
                break;
            }

            Projectile p = ws.Projectiles[0];
            double relX = p.Position.X - shooterPos.X;
            double drop = altitudeM - p.Position.Z;
            double speed = (p.Velocity - shooterVel).Length;
            double time = p.Age;

            while (nextIdx < targetRanges.Length && relX >= targetRanges[nextIdx])
            {
                double dx = relX - prevRelX;
                double frac = dx > 1e-9 ? DeterministicMath.Clamp((targetRanges[nextIdx] - prevRelX) / dx, 0.0, 1.0) : 1.0;
                results[nextIdx] = new TrajectorySample(
                    prevTime + (time - prevTime) * frac,
                    prevDrop + (drop - prevDrop) * frac,
                    prevSpeed + (speed - prevSpeed) * frac);
                nextIdx++;
            }

            prevRelX = relX;
            prevDrop = drop;
            prevSpeed = speed;
            prevTime = time;
        }

        Assert.Equal(targetRanges.Length, nextIdx);
        return results;
    }

    [Fact]
    public void CaliberTrajectories_StaticSeaLevelAndAirToAir_SeparateMonotonically()
    {
        AmmunitionCatalogue catalogue = LoadCatalogue();

        TrajectorySample[] sl303 = MeasureTrajectory("303-ball", 745.0, 100.0, 0.0, catalogue);
        TrajectorySample[] sl50 = MeasureTrajectory("50-m2-ball", 880.0, 100.0, 0.0, catalogue);
        TrajectorySample[] slHispano = MeasureTrajectory("20mm-hispano-hei", 860.0, 100.0, 0.0, catalogue);
        TrajectorySample[] slMg151 = MeasureTrajectory("20mm-mg151-minengeschoss", 790.0, 100.0, 0.0, catalogue);
        TrajectorySample[] slMk108 = MeasureTrajectory("30mm-mk108-minengeschoss", 540.0, 100.0, 0.0, catalogue);

        TrajectorySample[] air303 = MeasureTrajectory("303-ball", 745.0, 3000.0, 150.0, catalogue);
        TrajectorySample[] air50 = MeasureTrajectory("50-m2-ball", 880.0, 3000.0, 150.0, catalogue);
        TrajectorySample[] airHispano = MeasureTrajectory("20mm-hispano-hei", 860.0, 3000.0, 150.0, catalogue);
        TrajectorySample[] airMg151 = MeasureTrajectory("20mm-mg151-minengeschoss", 790.0, 3000.0, 150.0, catalogue);
        TrajectorySample[] airMk108 = MeasureTrajectory("30mm-mk108-minengeschoss", 540.0, 3000.0, 150.0, catalogue);
        TrajectorySample[] airMg131 = MeasureTrajectory("13mm-hei-t", 750.0, 3000.0, 150.0, catalogue);

        output.WriteLine("=== Static SL (~100 m) Drop / V_rem @ 300 / 500 / 800 m ===");
        output.WriteLine($".50 M2 (880, kd=0.00099):      {sl50[0].DropM:F2} / {sl50[1].DropM:F2} / {sl50[2].DropM:F2} m (V800={sl50[2].RemSpeedMs:F1} m/s)");
        output.WriteLine($"20mm Hispano (860, kd=0.00129):{slHispano[0].DropM:F2} / {slHispano[1].DropM:F2} / {slHispano[2].DropM:F2} m (V800={slHispano[2].RemSpeedMs:F1} m/s)");
        output.WriteLine($"20mm MG151 (790, kd=0.00185):  {slMg151[0].DropM:F2} / {slMg151[1].DropM:F2} / {slMg151[2].DropM:F2} m (V800={slMg151[2].RemSpeedMs:F1} m/s)");
        output.WriteLine($".303 Ball (745, kd=0.00160):   {sl303[0].DropM:F2} / {sl303[1].DropM:F2} / {sl303[2].DropM:F2} m (V800={sl303[2].RemSpeedMs:F1} m/s)");
        output.WriteLine($"30mm MK108 (540, kd=0.00150):  {slMk108[0].DropM:F2} / {slMk108[1].DropM:F2} / {slMk108[2].DropM:F2} m (V800={slMk108[2].RemSpeedMs:F1} m/s)");
        output.WriteLine("=== Air-to-Air (3000 m, 150 m/s TAS) Drop / t800 @ 300 / 500 / 800 m ===");
        output.WriteLine($".50 M2:       {air50[0].DropM:F2} / {air50[1].DropM:F2} / {air50[2].DropM:F2} m (t800={air50[2].TimeS:F2} s)");
        output.WriteLine($"20mm Hispano: {airHispano[0].DropM:F2} / {airHispano[1].DropM:F2} / {airHispano[2].DropM:F2} m (t800={airHispano[2].TimeS:F2} s)");
        output.WriteLine($".303 Ball:    {air303[0].DropM:F2} / {air303[1].DropM:F2} / {air303[2].DropM:F2} m (t800={air303[2].TimeS:F2} s)");
        output.WriteLine($"13mm MG131:   {airMg131[0].DropM:F2} / {airMg131[1].DropM:F2} / {airMg131[2].DropM:F2} m (t800={airMg131[2].TimeS:F2} s)");
        output.WriteLine($"20mm MG151:   {airMg151[0].DropM:F2} / {airMg151[1].DropM:F2} / {airMg151[2].DropM:F2} m (t800={airMg151[2].TimeS:F2} s)");
        output.WriteLine($"30mm MK108:   {airMk108[0].DropM:F2} / {airMk108[1].DropM:F2} / {airMk108[2].DropM:F2} m (t800={airMk108[2].TimeS:F2} s)");

        // Monotonic separation at 300 / 500 / 800 m in both static SL and air-to-air:
        // drop_50 < drop_hispano < drop_303 < drop_mk108
        for (int r = 0; r < 3; r++)
        {
            Assert.True(sl50[r].DropM < slHispano[r].DropM);
            Assert.True(slHispano[r].DropM < sl303[r].DropM);
            Assert.True(sl303[r].DropM < slMk108[r].DropM);

            Assert.True(air50[r].DropM < airHispano[r].DropM);
            Assert.True(airHispano[r].DropM < air303[r].DropM);
            Assert.True(air303[r].DropM < airMk108[r].DropM);
        }

        // Key calibration bands at 800 m static SL (research §4.2):
        Assert.InRange(sl50[2].DropM, 5.4, 6.1);
        Assert.InRange(sl50[2].RemSpeedMs, 520.0, 565.0);
        Assert.InRange(sl303[2].DropM, 9.6, 11.0);
        Assert.InRange(slMk108[2].DropM, 17.5, 20.0);

        // Bf 109 K-4 mixed battery (13 mm MG 131 vs 30 mm MK 108) split >= 3.0 m at 500 m air-to-air.
        double k4Split500 = airMk108[1].DropM - airMg131[1].DropM;
        output.WriteLine($"Bf 109 K-4 air-to-air split (MK 108 - MG 131) @ 500 m: {k4Split500:F2} m");
        Assert.True(k4Split500 >= 3.0, $"Expected Bf 109 K-4 500 m split >= 3.0 m, got {k4Split500:F2} m");
    }

    [Fact]
    public void GunnerSystem_MatchesWeaponSystem_UnderIsaDragAndWind()
    {
        AmmunitionCatalogue catalogue = LoadCatalogue();
        Assert.True(catalogue.TryGetAmmunition("50-m2-ball", out AmmunitionDefinition m2));
        const double v0 = 880.0;
        const double startZ = 200.0;
        Vec3 wind = new(-8.0, 12.0, 0.0);

        var weaponDef = new WeaponDefinition
        {
            Name = ".50 M2",
            MuzzleVelocityMs = v0,
            RoundsPerMinute = 600.0,
            Ammo = 5,
            Damage = 4.0,
            DispersionRad = 0.0,
            DragFactorM2PerKg = m2.DragFactorM2PerKg,
            MuzzleOffsetBody = Vec3.Zero,
        };

        var acDef = new AircraftDefinition
        {
            Id = "parity-fighter",
            DisplayName = "Parity Fighter",
            Weapons = [weaponDef],
        };

        var mount = new GunMountDefinition
        {
            Name = "test-turret",
            PivotBody = Vec3.Zero,
            Gun = weaponDef,
            GunCount = 1,
            AzimuthMinDeg = -30.0,
            AzimuthMaxDeg = 30.0,
            ElevationMinDeg = -30.0,
            ElevationMaxDeg = 30.0,
            TraverseRateDegPerSec = 180.0,
            ElevationRateDegPerSec = 180.0,
            Powered = true,
            CrewStationBody = Vec3.Zero,
            Occlusion = [],
            Source = "unit test",
        };

        var ws = new WeaponSystem(acDef, 7UL, catalogue);
        var gs = new GunnerSystem([mount], 7UL, catalogue);
        gs.TakeManualControl(0);
        gs.SetManualAim(0, targetAzimuthDeg: 0.0, targetElevationDeg: 0.0, trigger: true);

        Quat levelEast = Quat.FromAxisAngle(Vec3.UnitX, DeterministicMath.Pi);
        Vec3 pos = new(0.0, 0.0, startZ);

        ws.Step(true, levelEast, pos, Vec3.Zero, FlatGround.Instance, Dt, null, wind, WeaponFireMask.All);
        gs.Step(levelEast, pos, Vec3.Zero, FlatGround.Instance, Dt, null, wind);
        gs.SetManualAim(0, targetAzimuthDeg: 0.0, targetElevationDeg: 0.0, trigger: false);

        Assert.Single(ws.Projectiles);
        Assert.Equal(1, gs.ActiveProjectileCount);

        double[] ranges = [300.0, 500.0, 800.0];
        int checkedIdx = 0;
        for (int step = 0; step < 240 * 3 && checkedIdx < ranges.Length; step++)
        {
            ws.Step(false, levelEast, pos, Vec3.Zero, FlatGround.Instance, Dt, null, wind, WeaponFireMask.All);
            gs.Step(levelEast, pos, Vec3.Zero, FlatGround.Instance, Dt, null, wind);

            Projectile wp = ws.Projectiles[0];
            Vec3 gp = gs.ProjectilePositionAt(0);
            Vec3 gv = gs.ProjectileVelocityAt(0);

            if (wp.Position.X >= ranges[checkedIdx])
            {
                double posDiff = (wp.Position - gp).Length;
                double velDiff = (wp.Velocity - gv).Length;
                output.WriteLine($"Gunner vs Weapon .50 M2 @ {ranges[checkedIdx]:F0} m: posDiff={posDiff:F6} m, velDiff={velDiff:F6} m/s, drop={startZ - gp.Z:F2} m, V={gv.Length:F1} m/s");
                Assert.True(posDiff <= 0.05, $"Expected Gunner vs Weapon match <= 0.05 m at {ranges[checkedIdx]} m, got {posDiff:F4} m");
                Assert.True(velDiff <= 0.5, $"Expected Gunner vs Weapon velocity match <= 0.5 m/s, got {velDiff:F4} m/s");
                checkedIdx++;
            }
        }

        Assert.Equal(ranges.Length, checkedIdx);
        // Verify drag slowed the gunner round realistically at 800 m (far below vacuum 880 m/s).
        Assert.InRange(gs.ProjectileVelocityAt(0).Length, 515.0, 570.0);
        Assert.InRange(startZ - gs.ProjectilePositionAt(0).Z, 5.4, 6.3);
    }

    [Theory]
    [InlineData(300.0)]
    [InlineData(500.0)]
    [InlineData(800.0)]
    public void GunnerComputeLead_WithQuadraticDragAndWind_HitsCrossingTarget(double rangeM)
    {
        const double v0 = 880.0;
        const double kd = 0.00102;
        const double altM = 3000.0;
        Vec3 shooterPos = new(0.0, 0.0, altM);
        Vec3 shooterVel = new(70.0, 0.0, 0.0);
        Vec3 targetStart = new(rangeM, 0.0, altM);
        Vec3 targetVel = new(0.0, 100.0, 0.0);
        Vec3 wind = new(-6.0, 8.0, 0.0);

        Vec3 leadDir = GunnerSystem.ComputeLead(
            shooterPos, shooterVel, targetStart, targetVel, v0, kd, altM, wind, out double tof);
        Assert.True(tof > 0.25 && tof < 2.0);

        // Integrate the actual 240 Hz dragged projectile to verify closest approach.
        Vec3 p = shooterPos;
        Vec3 v = shooterVel + leadDir * v0;
        double bestDist = double.MaxValue;
        for (int step = 0; step < 240 * 3; step++)
        {
            double t = step * Dt;
            Vec3 targetPos = targetStart + targetVel * t;
            double d = (p - targetPos).Length;
            if (d < bestDist)
            {
                bestDist = d;
            }

            Vec3 vRel = v - wind;
            double speedRel = vRel.Length;
            double rho = Isa.Sample(p.Z).DensityKgM3;
            Vec3 accel = new Vec3(0.0, 0.0, -Isa.Gravity) - vRel * (0.5 * rho * kd * speedRel);
            v += accel * Dt;
            p += v * Dt;
        }

        output.WriteLine($"Drag-aware ComputeLead @ {rangeM:F0} m (3000 m, wind): tof={tof:F3} s, miss={bestDist:F3} m");
        Assert.True(bestDist < 1.0, $"Drag-aware ComputeLead missed by {bestDist:F3} m at {rangeM:F0} m");
    }

    [Theory]
    [InlineData("50-m2-ball", 880.0, 275.0)]
    [InlineData("20mm-hispano-hei", 860.0, 275.0)]
    [InlineData("20mm-mg151-minengeschoss", 790.0, 275.0)]
    [InlineData("30mm-mk108-minengeschoss", 540.0, 275.0)]
    public void DragCompensatedConvergence_CrossesSightDatumWithinThreeCm(
        string ammoId, double v0, double convM)
    {
        AmmunitionCatalogue catalogue = LoadCatalogue();
        Assert.True(catalogue.TryGetAmmunition(ammoId, out AmmunitionDefinition ammo));
        var def = new AircraftDefinition
        {
            Id = $"conv-{ammoId}",
            DisplayName = ammoId,
            ConvergenceDistanceM = convM,
            Weapons =
            [
                new WeaponDefinition
                {
                    Name = $"{ammoId}-L",
                    MuzzleVelocityMs = v0,
                    RoundsPerMinute = 600.0,
                    Ammo = 5,
                    DispersionRad = 0.0,
                    DragFactorM2PerKg = ammo.DragFactorM2PerKg,
                    MuzzleOffsetBody = new Vec3(1.5, -2.8, 0.0),
                },
                new WeaponDefinition
                {
                    Name = $"{ammoId}-R",
                    MuzzleVelocityMs = v0,
                    RoundsPerMinute = 600.0,
                    Ammo = 5,
                    DispersionRad = 0.0,
                    DragFactorM2PerKg = ammo.DragFactorM2PerKg,
                    MuzzleOffsetBody = new Vec3(1.5, 2.8, 0.0),
                },
            ],
        };

        var ws = new WeaponSystem(def, 5UL, catalogue);
        Quat headingNorth = Quat.FromHeading(0.0);
        const double altM = 50.0;
        Vec3 shooterPos = new(0.0, 0.0, altM);

        ws.Step(true, headingNorth, shooterPos, Vec3.Zero, FlatGround.Instance, Dt);
        Assert.Equal(2, ws.Projectiles.Count);

        double targetY = 1.5 + convM;
        double prevY = ws.Projectiles[0].Position.Y;
        double prevZ = ws.Projectiles[0].Position.Z;
        double prevXL = ws.Projectiles[0].Position.X;
        double prevXR = ws.Projectiles[1].Position.X;

        double zErr = double.MaxValue;
        double latSpread = double.MaxValue;
        for (int step = 0; step < 240 * 3; step++)
        {
            ws.Step(false, headingNorth, shooterPos, Vec3.Zero, FlatGround.Instance, Dt);
            Projectile pL = ws.Projectiles[0];
            Projectile pR = ws.Projectiles[1];
            if (pL.Position.Y >= targetY)
            {
                double frac = DeterministicMath.Clamp((targetY - prevY) / (pL.Position.Y - prevY), 0.0, 1.0);
                double zAt = prevZ + (pL.Position.Z - prevZ) * frac;
                double xLAt = prevXL + (pL.Position.X - prevXL) * frac;
                double xRAt = prevXR + (pR.Position.X - prevXR) * frac;
                zErr = DeterministicMath.Abs(zAt - altM);
                latSpread = DeterministicMath.Abs(xLAt - xRAt);
                break;
            }

            prevY = pL.Position.Y;
            prevZ = pL.Position.Z;
            prevXL = pL.Position.X;
            prevXR = pR.Position.X;
        }

        output.WriteLine($"Convergence {ammoId} @ {convM:F0} m: zErr={zErr * 100.0:F2} cm, latSpread={latSpread * 100.0:F2} cm");
        Assert.True(zErr <= 0.03, $"Expected vertical error <= 3 cm at {convM} m, got {zErr * 100.0:F2} cm");
        Assert.True(latSpread <= 0.03, $"Expected lateral spread <= 3 cm at {convM} m, got {latSpread * 100.0:F2} cm");
    }

    [Fact]
    public void BeltsAndImpacts_EnforceNonTracerRatiosAndPayloadTypedImpactEvents()
    {
        AmmunitionCatalogue catalogue = LoadCatalogue();

        // Non-tracer fraction verification across all historical belts.
        static double DarkFraction(BeltDefinition belt) =>
            (double)belt.Rounds.Count(r => r.TracerColor == TracerColorKind.None) / belt.Rounds.Length;

        string[] allBeltIds =
        [
            "raf-303-4to1", "raf-hispano-1944", "usaaf-20mm-anm2", "usaaf-50-late",
            "usaaf-50-bomber-m21", "lw-mg81-def", "lw-mg131-mix", "lw-mg151-mgeschoss",
            "lw-mg151-night-glimmspur", "lw-mk108-bomber", "lw-mk108-night-glimmspur",
            "lw-mg17-fighter", "lw-mg151-15", "lw-mk103-heavy",
            "ija-77-type89", "ijn-77-type92-flex", "ija-127-ho103", "ijn-132-type3",
            "ijn-20-type99-mk2", "ija-20-ho5", "ijn-30-type5", "ija-37-ho203",
            "it-77-breda-safat", "it-127-breda-safat",
        ];
        foreach (string beltId in allBeltIds)
        {
            Assert.True(catalogue.TryGetBelt(beltId, out BeltDefinition belt));
            double dark = DarkFraction(belt);
            Assert.True(dark >= 0.50 && dark <= 0.85, $"Belt '{beltId}' dark fraction {dark:P0} out of [50%, 85%]");
        }

        // Fire belts straight down into the ground to verify exact payload-typed impact events.
        static List<ProjectileImpactEvent> CollectBeltGroundImpacts(
            string beltId, int roundsToFire, AmmunitionCatalogue cat)
        {
            var def = new AircraftDefinition
            {
                Id = $"impact-{beltId}",
                DisplayName = beltId,
                Weapons =
                [
                    new WeaponDefinition
                    {
                        Name = beltId,
                        MuzzleVelocityMs = 800.0,
                        RoundsPerMinute = 14_400.0, // 1 round/tick
                        Ammo = roundsToFire,
                        Damage = 10.0,
                        DispersionRad = 0.0,
                        BeltId = beltId,
                        MuzzleOffsetBody = Vec3.Zero,
                    },
                ],
            };
            var ws = new WeaponSystem(def, 19UL, cat);
            Quat straightDown = Quat.FromAxisAngle(Vec3.UnitY, DeterministicMath.Pi / 2.0);
            Vec3 pos = new(0.0, 0.0, 2.0);
            for (int i = 0; i < roundsToFire + 20; i++)
            {
                ws.Step(i < roundsToFire, straightDown, pos, Vec3.Zero, FlatGround.Instance, Dt);
            }

            var list = new List<ProjectileImpactEvent>();
            for (int i = 0; i < ws.ImpactEventCount; i++)
            {
                list.Add(ws.ImpactEventAt(i));
            }
            return list;
        }

        // 20 mm Hispano AP-T (index 3) must NOT be Explosive!
        List<ProjectileImpactEvent> hispano = CollectBeltGroundImpacts("raf-hispano-1944", 4, catalogue);
        Assert.Equal(4, hispano.Count);
        Assert.True(hispano[0].Explosive && hispano[0].RoundKind == AmmunitionKind.HighExplosiveIncendiary);
        Assert.True(hispano[1].Explosive && hispano[1].RoundKind == AmmunitionKind.SemiArmorPiercingIncendiary);
        Assert.False(hispano[3].Explosive);
        Assert.Equal(AmmunitionKind.ArmorPiercing, hispano[3].RoundKind);
        Assert.Equal(0.0, hispano[3].ExplosiveMassKg);

        // 30 mm MK 103 APCR (index 2) must NOT be Explosive; M-Geschoss (index 0) IS Minengeschoss.
        List<ProjectileImpactEvent> mk103 = CollectBeltGroundImpacts("lw-mk103-heavy", 3, catalogue);
        Assert.Equal(3, mk103.Count);
        Assert.True(mk103[0].Explosive && mk103[0].RoundKind == AmmunitionKind.Minengeschoss);
        Assert.Equal(0.085, mk103[0].ExplosiveMassKg, 6);
        Assert.False(mk103[2].Explosive);
        Assert.Equal(AmmunitionKind.ArmorPiercing, mk103[2].RoundKind);

        // 13 mm MG 131 HEI / HEI-T MUST be Explosive + Incendiary; 13 mm AP-I is Incendiary, NOT Explosive.
        List<ProjectileImpactEvent> mg131 = CollectBeltGroundImpacts("lw-mg131-mix", 3, catalogue);
        Assert.Equal(3, mg131.Count);
        Assert.True(mg131[0].Explosive && mg131[0].Incendiary && mg131[0].RoundKind == AmmunitionKind.HighExplosiveIncendiary);
        Assert.False(mg131[1].Explosive);
        Assert.True(mg131[1].Incendiary && mg131[1].RoundKind == AmmunitionKind.ArmorPiercingIncendiary);
        Assert.True(mg131[2].Explosive && mg131[2].Incendiary && mg131[2].RoundKind == AmmunitionKind.HighExplosiveIncendiary);

        // .50 M23 I and .303 De Wilde MUST emit RoundKind == Incendiary, Incendiary == true.
        List<ProjectileImpactEvent> fifty = CollectBeltGroundImpacts("usaaf-50-late", 5, catalogue);
        Assert.Equal(5, fifty.Count);
        Assert.Equal(AmmunitionKind.Incendiary, fifty[1].RoundKind);
        Assert.True(fifty[1].Incendiary);

        List<ProjectileImpactEvent> raf303 = CollectBeltGroundImpacts("raf-303-4to1", 5, catalogue);
        Assert.Equal(5, raf303.Count);
        Assert.Equal(AmmunitionKind.Incendiary, raf303[1].RoundKind);
        Assert.True(raf303[1].Incendiary);
        Assert.False(raf303[1].Explosive);

        // Spec 0194 Japanese & Italian payload-typed impacts: HEI explosive vs AP-I / AP-T kinetic.
        List<ProjectileImpactEvent> ho103 = CollectBeltGroundImpacts("ija-127-ho103", 4, catalogue);
        Assert.Equal(4, ho103.Count);
        Assert.False(ho103[0].Explosive);
        Assert.Equal(AmmunitionKind.ArmorPiercingIncendiary, ho103[0].RoundKind);
        Assert.True(ho103[1].Explosive && ho103[1].Incendiary && ho103[1].RoundKind == AmmunitionKind.HighExplosiveIncendiary);

        List<ProjectileImpactEvent> it127 = CollectBeltGroundImpacts("it-127-breda-safat", 4, catalogue);
        Assert.Equal(4, it127.Count);
        Assert.False(it127[0].Explosive);
        Assert.Equal(AmmunitionKind.ArmorPiercingIncendiary, it127[0].RoundKind);
        Assert.True(it127[1].Explosive && it127[1].Incendiary && it127[1].RoundKind == AmmunitionKind.HighExplosiveIncendiary);

        List<ProjectileImpactEvent> ijn30 = CollectBeltGroundImpacts("ijn-30-type5", 3, catalogue);
        Assert.Equal(3, ijn30.Count);
        Assert.True(ijn30[0].Explosive && ijn30[0].RoundKind == AmmunitionKind.HighExplosiveIncendiary);
        Assert.Equal(0.045, ijn30[0].ExplosiveMassKg, 6);
        Assert.False(ijn30[2].Explosive);
        Assert.Equal(AmmunitionKind.ArmorPiercing, ijn30[2].RoundKind);

        List<ProjectileImpactEvent> ija37 = CollectBeltGroundImpacts("ija-37-ho203", 3, catalogue);
        Assert.Equal(3, ija37.Count);
        Assert.True(ija37[0].Explosive && ija37[0].RoundKind == AmmunitionKind.HighExplosiveIncendiary);
        Assert.Equal(0.040, ija37[0].ExplosiveMassKg, 6);
        Assert.False(ija37[2].Explosive);
        Assert.Equal(AmmunitionKind.ArmorPiercing, ija37[2].RoundKind);
    }

    [Fact]
    public void GunnerSystem_BeltImpactsZerlegerAndZeroAllocWithDragAndWind()
    {
        AmmunitionCatalogue catalogue = LoadCatalogue();
        var mount = new GunMountDefinition
        {
            Name = "dorsal",
            PivotBody = Vec3.Zero,
            Gun = new WeaponDefinition
            {
                Name = "MG 151/15",
                MuzzleVelocityMs = 850.0,
                RoundsPerMinute = 750.0,
                Ammo = 300,
                Damage = 6.0,
                DispersionRad = 0.0,
                BeltId = "lw-mg151-15",
            },
            GunCount = 1,
            AzimuthMinDeg = -180.0,
            AzimuthMaxDeg = 180.0,
            ElevationMinDeg = -10.0,
            ElevationMaxDeg = 85.0,
            TraverseRateDegPerSec = 180.0,
            ElevationRateDegPerSec = 180.0,
            Powered = true,
            CrewStationBody = Vec3.Zero,
            Occlusion = [],
            Source = "unit test",
        };

        var gs = new GunnerSystem([mount], 42UL, catalogue);
        Assert.True(gs.MountHasBelt(0));
        gs.TakeManualControl(0);
        gs.SetManualAim(0, 0.0, 20.0, trigger: true);

        Quat levelEast = Quat.FromAxisAngle(Vec3.UnitX, DeterministicMath.Pi);
        Vec3 pos = new(0.0, 0.0, 4000.0);
        Vec3 wind = new(5.0, -3.0, 0.0);

        // Fire 6 rounds (includes 2x 15mm-mg151-15-heit with orange tracer & 2.10 s Zerleger)
        bool sawOrangeTracer = false;
        bool sawDarkRound = false;
        for (int i = 0; i < 120; i++)
        {
            gs.Step(levelEast, pos, Vec3.Zero, FlatGround.Instance, Dt, null, wind);
            for (int s = 0; s < gs.ProjectileCapacity; s++)
            {
                if (gs.TryGetProjectileBallistics(
                    s, out _, out _, out _, out _, out double cal,
                    out TracerColorKind tc, out _, out double burn))
                {
                    Assert.Equal(15.0, cal);
                    if (tc == TracerColorKind.Orange)
                    {
                        sawOrangeTracer = true;
                        Assert.Equal(1.80, burn, 6);
                    }
                    else if (tc == TracerColorKind.None)
                    {
                        sawDarkRound = true;
                    }
                }
            }
        }

        Assert.True(sawOrangeTracer, "Expected MG 151/15 gunner belt to emit orange tracer rounds");
        Assert.True(sawDarkRound, "Expected MG 151/15 gunner belt to emit dark non-tracer rounds");

        // Stop firing and advance past 2.10 s self-destruct to confirm Zerleger Airburst event.
        gs.SetManualAim(0, 0.0, 20.0, trigger: false);
        bool sawAirburst = false;
        for (int i = 0; i < 600; i++)
        {
            gs.Step(levelEast, pos, Vec3.Zero, FlatGround.Instance, Dt, null, wind);
            for (int e = 0; e < gs.ImpactEventCount; e++)
            {
                ProjectileImpactEvent ev = gs.ImpactEventAt(e);
                if (ev.Kind == ProjectileImpactKind.Airburst)
                {
                    sawAirburst = true;
                    Assert.Equal(15.0, ev.CaliberMm);
                    Assert.True(ev.Explosive);
                    Assert.Equal(AmmunitionKind.HighExplosiveIncendiary, ev.RoundKind);
                    Assert.True(ev.Incendiary);
                }
            }
            if (sawAirburst)
            {
                break;
            }
        }

        Assert.True(sawAirburst, "Expected GunnerSystem Zerleger round to record ProjectileImpactKind.Airburst");

        // Zero-allocation verification with belt + drag + wind + airburst active.
        var allocGs = new GunnerSystem([mount], 99UL, catalogue);
        allocGs.TakeManualControl(0);
        allocGs.SetManualAim(0, 0.0, 20.0, trigger: true);
        for (int i = 0; i < 720; i++)
        {
            allocGs.Step(levelEast, pos, Vec3.Zero, FlatGround.Instance, Dt, null, wind);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () =>
            {
                allocGs = new GunnerSystem([mount], 99UL, catalogue);
                allocGs.TakeManualControl(0);
                allocGs.SetManualAim(0, 0.0, 20.0, trigger: true);
            },
            body: () =>
            {
                for (int i = 0; i < 1200; i++)
                {
                    allocGs.Step(levelEast, pos, Vec3.Zero, FlatGround.Instance, Dt, null, wind);
                }
            });
        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void ReplaySimulator_WithAmmoCatalogue_MatchesLiveTrajectoriesBitForBit()
    {
        AmmunitionCatalogue catalogue = LoadCatalogue();
        AircraftDefinition def = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "bf109-k4"));
        AircraftState start = AircraftState.CreateAirborne(def, 2500.0, 140.0);

        var liveSim = new AircraftSimulator(def, start.Clone(), FlatGround.Instance, ammoCatalogue: catalogue);
        var replaySim = new AircraftSimulator(def, start.Clone(), FlatGround.Instance, ammoCatalogue: catalogue);

        for (int i = 0; i < 480; i++)
        {
            var ctrl = new Controls(Fire: i < 120, Throttle: 0.85, GearDown: 0.0);
            liveSim.Step(ctrl, Dt);
            replaySim.Step(ctrl, Dt);
        }

        Assert.Equal(liveSim.State.StateHash(), replaySim.State.StateHash());
        Assert.Equal(liveSim.Weapons.Projectiles.Count, replaySim.Weapons.Projectiles.Count);
        Assert.True(liveSim.Weapons.Projectiles.Count > 0);
        for (int i = 0; i < liveSim.Weapons.Projectiles.Count; i++)
        {
            Projectile a = liveSim.Weapons.Projectiles[i];
            Projectile b = replaySim.Weapons.Projectiles[i];
            Assert.Equal(a.Position, b.Position);
            Assert.Equal(a.Velocity, b.Velocity);
            Assert.Equal(a.TracerColor, b.TracerColor);
            Assert.Equal(a.DragFactorM2PerKg, b.DragFactorM2PerKg);
            Assert.Equal(a.Kind, b.Kind);
        }
    }

    [Fact]
    public void FleetAircraftData_HasNormalizedDispersionConvergenceAndHistoricalBelts()
    {
        AmmunitionCatalogue catalogue = LoadCatalogue();
        string aircraftRoot = Path.Combine(AppContext.BaseDirectory, "aircraft");
        int armedCount = 0;

        foreach (string dir in Directory.GetDirectories(aircraftRoot).OrderBy(d => d, StringComparer.Ordinal))
        {
            string jsonPath = Path.Combine(dir, "aircraft.json");
            if (!File.Exists(jsonPath))
            {
                continue;
            }

            AircraftDefinition def = AircraftLoader.LoadFromDirectory(dir);
            if (def.Weapons.Length == 0)
            {
                continue;
            }

            armedCount++;
            Assert.True(def.ConvergenceDistanceM >= 250.0 && def.ConvergenceDistanceM <= 400.0,
                $"{def.Id}: expected ConvergenceDistanceM in [250, 400], got {def.ConvergenceDistanceM}");

            foreach (WeaponDefinition w in def.Weapons)
            {
                Assert.InRange(w.DispersionRad, 0.0020, 0.0065);
                Assert.False(string.IsNullOrWhiteSpace(w.BeltId), $"{def.Id}/{w.Name} missing beltId");
                Assert.True(catalogue.TryGetBelt(w.BeltId!, out _), $"{def.Id}/{w.Name} unknown belt '{w.BeltId}'");
            }

            if (def.Id is "spitfire-mk2a" or "hurricane-mk2b")
            {
                Assert.All(def.Weapons, w => Assert.Equal(745.0, w.MuzzleVelocityMs));
            }
            else if (def.Id == "p38j")
            {
                Assert.Contains(def.Weapons, w => w.BeltId == "usaaf-20mm-anm2");
            }
            else if (def.Id == "bf110-g4")
            {
                Assert.Contains(def.Weapons, w => w.BeltId == "lw-mk108-night-glimmspur");
            }
        }

        Assert.Equal(46, armedCount);
    }
}
