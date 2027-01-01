using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;
using IronSkies.Game;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Regression and calibration suite for WW1 fighter destructibility and the deterministic
/// Pilot Health State system (Issue #5: all 5 WW1 scouts, ray-order ballistics, open-cockpit
/// pilot lethality before structural breakup, WW2 directional seat-back/windscreen armor,
/// bleeding/clotting/G-tolerance/control degradation, player &amp; AI incapacitation, MP byte-20
/// sync, cockpit vision vignette, and 0 B/tick allocation invariants).
/// </summary>
public sealed class Ww1DamageAndPilotHealthTests
{
    private const double Dt = 1.0 / 240.0;
    private readonly ITestOutputHelper _output;

    public Ww1DamageAndPilotHealthTests(ITestOutputHelper output) => _output = output;

    private static string FindRepoRoot()
    {
        for (var dir = new DirectoryInfo(AppContext.BaseDirectory); dir is not null; dir = dir.Parent)
        {
            if (File.Exists(Path.Combine(dir.FullName, "AGENTS.md")))
            {
                return dir.FullName;
            }
        }
        throw new DirectoryNotFoundException("Repository root not found above " + AppContext.BaseDirectory);
    }

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static AmmunitionCatalogue LoadCatalogue() =>
        AmmunitionLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "weapons"));

    private static Projectile MakeRound(
        AmmunitionDefinition ammo,
        double muzzleMs,
        double baseDamage,
        Vec3 dirUnit,
        double speedScale = 0.88) => new()
    {
        Velocity = dirUnit * (muzzleMs * speedScale),
        MuzzleSpeedMs = muzzleMs,
        Damage = baseDamage * ammo.DamageScale,
        CaliberMm = ammo.CaliberMm,
        Kind = ammo.Kind,
        PenetrationMmRha = ammo.PenetrationMmRha,
        ExplosiveMassKg = ammo.ExplosiveMassKg,
        BlastRadiusM = ammo.BlastRadiusM,
        Incendiary = ammo.Incendiary,
        TracerColor = ammo.TracerColor,
    };

    // ---- 1. All 5 WW1 fighters destructible under realistic WW1 rifle-caliber gunfire --------

    [Theory]
    [InlineData("fokker-dr1", "303-ball", "303-buckingham-ww1", 744.0, 2.15)]
    [InlineData("albatros-dva", "303-ball", "303-buckingham-ww1", 744.0, 2.15)]
    [InlineData("nieuport-17", "792-s-patrone", "792-phosphor-ww1", 860.0, 2.2)]
    [InlineData("sopwith-triplane", "792-s-patrone", "792-phosphor-ww1", 860.0, 2.2)]
    [InlineData("sopwith-camel", "792-s-patrone", "792-phosphor-ww1", 860.0, 2.2)]
    public void Ww1Fighters_AreDestructibleUnderRealisticWw1RifleCaliberFire(
        string aircraftId, string ballAmmoId, string incAmmoId, double muzzleMs, double weaponDamage)
    {
        AircraftDefinition def = Load(aircraftId);
        AmmunitionCatalogue cat = LoadCatalogue();
        Assert.True(cat.TryGetAmmunition(ballAmmoId, out AmmunitionDefinition ballAmmo));
        Assert.True(cat.TryGetAmmunition(incAmmoId, out AmmunitionDefinition incAmmo));

        // Verify WW1 gun damage is calibrated to full rifle-caliber parity (>= 2.1).
        Assert.All(def.Weapons, w => Assert.InRange(w.Damage, 2.1, 2.5));

        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(def);

        // (a) Inner wing spar detachment under WW1 rifle fire (<= 35 hits, previously 110+!).
        int wingHits = ShootPartUntilDetached(def, layout, AirframePartId.WingInnerL, ballAmmo, muzzleMs, weaponDamage, maxShots: 45);
        Assert.InRange(wingHits, 10, 35);

        // (b) Rear fuselage structural failure / destruction via lateral burst (<= 35 hits, previously 100+!).
        int rearHits = ShootPartUntilDetached(
            def, layout, AirframePartId.FuselageRear, ballAmmo, muzzleMs, weaponDamage, maxShots: 45, lateral: true);
        Assert.InRange(rearHits, 8, 35);

        // (c) Non-self-sealing main fuel tank is reachable from 6 o'clock (not occluded by Engine0!) and ignites.
        DamagePartVolume tankVol = layout.Volumes.First(v => v.PartId == AirframePartId.FuelTankMain);
        Assert.False(tankVol.SelfSealing);
        var tankState = new AirframeDamageState(def.EngineCount);
        tankState.ConfigureAircraftTopology(def, layout);
        var tankRng = new DeterministicRandom(101UL);
        int tankShots = 0;
        for (int s = 0; s < 25 && tankState.ZoneFire(0) <= 0.05; s++)
        {
            // Shoot from astern (+X direction) along tank centerline.
            Projectile incProj = MakeRound(incAmmo, muzzleMs, weaponDamage, Vec3.UnitX);
            Vec3 segA = new(tankVol.CenterBody.X - 5.0, tankVol.CenterBody.Y, tankVol.CenterBody.Z);
            Vec3 segB = new(tankVol.CenterBody.X + 5.0, tankVol.CenterBody.Y, tankVol.CenterBody.Z);
            if (BallisticHitResolver.ResolveProjectileHit(
                segA, segB, incProj, Vec3.Zero, Quat.Identity, layout, tankState, ref tankRng, out _))
            {
                tankShots++;
            }
        }
        Assert.True(tankState.TankLeakAreaCm2(0) > 0.0,
            $"{aircraftId}: 6 o'clock rifle rounds must puncture FuelTankMain (not be blocked by Engine0)");
        Assert.True(tankState.ZoneFire(0) > 0.05,
            $"{aircraftId}: WW1 incendiary rounds must ignite non-self-sealing FuelTankMain within 25 hits (took {tankShots})");

        // (d) Engine suffers cylinder knockout (rotary) or coolant/oil breach within a short rifle burst.
        DamagePartVolume engVol = layout.Volumes.First(v => v.PartId == AirframePartId.Engine0);
        var engState = new AirframeDamageState(def.EngineCount);
        engState.ConfigureAircraftTopology(def, layout);
        var engRng = new DeterministicRandom(202UL);
        for (int s = 0; s < 12; s++)
        {
            Projectile proj = MakeRound(s % 3 == 0 ? incAmmo : ballAmmo, muzzleMs, weaponDamage, -Vec3.UnitX);
            Vec3 segA = new(engVol.CenterBody.X + 3.0, engVol.CenterBody.Y, engVol.CenterBody.Z);
            Vec3 segB = new(engVol.CenterBody.X - 3.0, engVol.CenterBody.Y, engVol.CenterBody.Z);
            BallisticHitResolver.ResolveProjectileHit(
                segA, segB, proj, Vec3.Zero, Quat.Identity, layout, engState, ref engRng, out _);
        }
        Assert.True(engState.EngineIntegrityAt(0) < 0.70,
            $"{aircraftId}: expected engine integrity < 0.70 after 12 rifle hits, got {engState.EngineIntegrityAt(0):F2}");
        if (def.EngineUnits[0].CoolingType == CoolingType.AirRadial)
        {
            Assert.True(engState.EngineDeadCylindersAt(0) >= 1,
                $"{aircraftId}: expected rotary cylinder knock-outs under rifle fire");
        }
        else
        {
            Assert.True(engState.EngineCoolantLeakRateAt(0) > 0.0,
                $"{aircraftId}: expected inline coolant leak under rifle fire");
        }

        // (e) WW1 fabric skin + thin aluminum baffle firewall breaches rapidly (< 40 s vs WW2 60-180 s).
        var simFire = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 1500.0, 45.0));
        Assert.True(simFire.AirframeDamage.HasFabricSkin, $"{aircraftId}: WW1 linen-covered fighter must set HasFabricSkin");
        simFire.AirframeDamage.IgniteEngine(0, 0.85, FireClass.EngineOilFuel);
        double breachSec = -1.0;
        for (int tick = 0; tick < 240 * 45; tick++)
        {
            simFire.Step(new Controls(Throttle: 0.7, Mixture: 0.9, GearDown: 1.0, Radiator: 0.5), Dt);
            if (simFire.FirewallIntegrityAt(0) <= 0.0)
            {
                breachSec = (tick + 1) * Dt;
                break;
            }
        }
        Assert.InRange(breachSec, 5.0, 40.0);

        _output.WriteLine($"{aircraftId}: wingDetach={wingHits} hits, rearDetach={rearHits} hits, tankFire={tankShots} hits, engInt={engState.EngineIntegrityAt(0):F2}, baffleBreach={breachSec:F1}s");
    }

    // ---- 2. WW1 unarmored pilot wounded/killed BEFORE airframe breakup -----------------------

    [Theory]
    [InlineData("fokker-dr1")]
    [InlineData("albatros-dva")]
    [InlineData("nieuport-17")]
    [InlineData("sopwith-triplane")]
    [InlineData("sopwith-camel")]
    public void Ww1OpenCockpit_HasZeroArmor_AndPilotIsWoundedOrKilledBeforeAirframeBreakup(string aircraftId)
    {
        AircraftDefinition def = Load(aircraftId);
        AmmunitionCatalogue cat = LoadCatalogue();
        Assert.True(cat.TryGetAmmunition("303-ball", out AmmunitionDefinition r303));
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(def);
        DamagePartVolume cockpit = layout.Volumes.First(v => v.PartId == AirframePartId.Cockpit);

        Assert.Equal(0.0, cockpit.ArmorMmRha, 6);

        // (a) Single rifle shot through pilot head in open cockpit kills pilot immediately while airframe is intact!
        var headState = new AirframeDamageState(def.EngineCount);
        headState.ConfigureAircraftTopology(def, layout);
        var headRng = new DeterministicRandom(31UL);
        Vec3 headAim = new(cockpit.CenterBody.X - 0.12 * cockpit.HalfExtentsBody.X,
            cockpit.CenterBody.Y,
            cockpit.CenterBody.Z - 0.58 * cockpit.HalfExtentsBody.Z);
        int headHits = 0;
        for (int s = 0; s < 3 && !headState.IsPilotKilled; s++)
        {
            Projectile p = MakeRound(r303, 744.0, 2.15, Vec3.UnitX, speedScale: 0.95);
            if (BallisticHitResolver.ResolveProjectileHit(
                headAim + new Vec3(-4.0, 0.0, 0.0), headAim + new Vec3(4.0, 0.0, 0.0),
                p, Vec3.Zero, Quat.Identity, layout, headState, ref headRng, out _))
            {
                headHits++;
            }
        }
        Assert.True(headState.IsPilotKilled, $"{aircraftId}: unarmored head hit must kill pilot");
        Assert.InRange(headHits, 1, 2);
        Assert.Equal(PilotHealthStatus.Incapacitated, headState.PilotStatus);
        Assert.True(headState.IsDestroyed);
        Assert.False(headState.IsDetached(AirframePartId.FuselageCenter));
        Assert.False(headState.IsDetached(AirframePartId.WingInnerL));
        Assert.True(headState.GetIntegrity(AirframePartId.FuselageCenter) > 0.70,
            $"{aircraftId}: pilot should be killed before fuselage structural breakup (integrity={headState.GetIntegrity(AirframePartId.FuselageCenter):F2})");

        // (b) Torso hits from 6 o'clock wound & bleed on first hit, kill within 2-3 hits before fuselage breaks.
        var torsoState = new AirframeDamageState(def.EngineCount);
        torsoState.ConfigureAircraftTopology(def, layout);
        var torsoRng = new DeterministicRandom(41UL);
        Vec3 torsoAim = new(cockpit.CenterBody.X - 0.08 * cockpit.HalfExtentsBody.X,
            cockpit.CenterBody.Y,
            cockpit.CenterBody.Z - 0.02 * cockpit.HalfExtentsBody.Z);

        Projectile firstTorso = MakeRound(r303, 744.0, 2.15, Vec3.UnitX, speedScale: 0.90);
        Assert.True(BallisticHitResolver.ResolveProjectileHit(
            torsoAim + new Vec3(-4.0, 0.0, 0.0), torsoAim + new Vec3(4.0, 0.0, 0.0),
            firstTorso, Vec3.Zero, Quat.Identity, layout, torsoState, ref torsoRng, out _));
        Assert.True(torsoState.PilotHealth < 0.70, $"{aircraftId}: torso hit must reduce PilotHealth");
        Assert.True((torsoState.PilotTrauma & PilotTraumaFlags.Torso) != 0);
        if (!torsoState.IsPilotKilled)
        {
            Assert.True(torsoState.IsPilotBleeding, $"{aircraftId}: torso gunshot wound must bleed");
            for (int s = 0; s < 3 && !torsoState.IsPilotKilled; s++)
            {
                Projectile follow = MakeRound(r303, 744.0, 2.15, Vec3.UnitX, speedScale: 0.90);
                BallisticHitResolver.ResolveProjectileHit(
                    torsoAim + new Vec3(-4.0, 0.0, 0.0), torsoAim + new Vec3(4.0, 0.0, 0.0),
                    follow, Vec3.Zero, Quat.Identity, layout, torsoState, ref torsoRng, out _);
            }
        }
        Assert.True(torsoState.IsPilotKilled);
        Assert.False(torsoState.IsDetached(AirframePartId.FuselageCenter));
        Assert.False(torsoState.IsDetached(AirframePartId.FuselageRear));

        // (c) Limb hit inflicts non-fatal wound without instant kill.
        var limbState = new AirframeDamageState(def.EngineCount);
        limbState.ConfigureAircraftTopology(def, layout);
        var limbRng = new DeterministicRandom(51UL);
        Vec3 limbAim = new(cockpit.CenterBody.X + 0.10 * cockpit.HalfExtentsBody.X,
            cockpit.CenterBody.Y,
            cockpit.CenterBody.Z + 0.52 * cockpit.HalfExtentsBody.Z);
        Projectile limbProj = MakeRound(r303, 744.0, 2.15, Vec3.UnitX, speedScale: 0.85);
        Assert.True(BallisticHitResolver.ResolveProjectileHit(
            limbAim + new Vec3(-4.0, 0.0, 0.0), limbAim + new Vec3(4.0, 0.0, 0.0),
            limbProj, Vec3.Zero, Quat.Identity, layout, limbState, ref limbRng, out _));
        Assert.Equal(PilotCondition.Wounded, limbState.Pilot);
        Assert.InRange(limbState.PilotHealth, 0.50, 0.88);
        Assert.True((limbState.PilotTrauma & PilotTraumaFlags.Limb) != 0);
    }

    // ---- 3. WW2 armored seat-back/windscreen protection vs unprotected canopy/heavy AP -------

    [Theory]
    [InlineData("spitfire-mk9")]
    [InlineData("bf109-g6")]
    [InlineData("b17g")]
    public void Ww2ArmoredCockpit_BlocksAsternRifleFire_WhileHeavyApAndBeamCanopyShotsPenetrate(string aircraftId)
    {
        AircraftDefinition def = Load(aircraftId);
        AmmunitionCatalogue cat = LoadCatalogue();
        Assert.True(cat.TryGetAmmunition("303-ball", out AmmunitionDefinition r303));
        Assert.True(cat.TryGetAmmunition("792-s-patrone", out AmmunitionDefinition r792));
        Assert.True(cat.TryGetAmmunition("50-m8-api", out AmmunitionDefinition r50));

        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(def);
        DamagePartVolume cockpit = layout.Volumes.First(v => v.PartId == AirframePartId.Cockpit);
        Assert.True(cockpit.ArmorMmRha >= 10.0);

        Vec3 torsoAim = new(cockpit.CenterBody.X - 0.08 * cockpit.HalfExtentsBody.X,
            cockpit.CenterBody.Y,
            cockpit.CenterBody.Z - 0.02 * cockpit.HalfExtentsBody.Z);

        // (a) 6 o'clock rifle fire stopped by seat-back steel plate.
        var rearRifleState = new AirframeDamageState(def.EngineCount);
        var rng = new DeterministicRandom(71UL);
        for (int s = 0; s < 10; s++)
        {
            Projectile p = MakeRound(s % 2 == 0 ? r303 : r792, 745.0, 2.2, Vec3.UnitX, speedScale: 1.0);
            BallisticHitResolver.ResolveProjectileHit(
                torsoAim + new Vec3(-2.5, 0.0, 0.0), torsoAim + new Vec3(2.5, 0.0, 0.0),
                p, Vec3.Zero, Quat.Identity, layout, rearRifleState, ref rng, out _);
        }
        Assert.Equal(PilotCondition.Ok, rearRifleState.Pilot);
        Assert.Equal(1.0, rearRifleState.PilotHealth, 6);

        // (b) 6 o'clock .50 BMG M8 API punches right through seat-back plate and injures/kills pilot.
        var rearHeavyState = new AirframeDamageState(def.EngineCount);
        for (int s = 0; s < 4 && !rearHeavyState.IsPilotKilled; s++)
        {
            Projectile p = MakeRound(r50, 885.0, 4.0, Vec3.UnitX, speedScale: 1.0);
            BallisticHitResolver.ResolveProjectileHit(
                torsoAim + new Vec3(-2.5, 0.0, 0.0), torsoAim + new Vec3(2.5, 0.0, 0.0),
                p, Vec3.Zero, Quat.Identity, layout, rearHeavyState, ref rng, out _);
        }
        Assert.True(rearHeavyState.PilotHealth < 0.70,
            $"{aircraftId}: .50 M8 API from astern must penetrate seat-back armor (hp={rearHeavyState.PilotHealth:F2})");

        // (c) Beam shot through thin canopy glazing on standard fighters penetrates and wounds pilot.
        if (cockpit.ArmorMmRha < 14.0)
        {
            var beamState = new AirframeDamageState(def.EngineCount);
            Projectile beamProj = MakeRound(r303, 745.0, 2.2, Vec3.UnitY, speedScale: 0.95);
            BallisticHitResolver.ResolveProjectileHit(
                torsoAim + new Vec3(0.0, -2.0, 0.0), torsoAim + new Vec3(0.0, 2.0, 0.0),
                beamProj, Vec3.Zero, Quat.Identity, layout, beamState, ref rng, out _);
            Assert.True(beamState.PilotHealth < 0.80,
                $"{aircraftId}: pure lateral shot through canopy glass should injure pilot (hp={beamState.PilotHealth:F2})");
        }
    }

    [Fact]
    public void ArmoredAttackTubIl2_ProtectsPilotFromBeamRifleFire_WhileUnarmoredZeroDoesNot()
    {
        AmmunitionCatalogue cat = LoadCatalogue();
        Assert.True(cat.TryGetAmmunition("303-ball", out AmmunitionDefinition r303));
        var rng = new DeterministicRandom(88UL);

        // Il-2M3 (16 mm armored tub): stops .303 from beam.
        AircraftDefinition il2 = Load("il2m3");
        AirframeHitboxLayout il2Layout = AirframeHitboxLayout.FromDefinition(il2);
        DamagePartVolume il2Cockpit = il2Layout.Volumes.First(v => v.PartId == AirframePartId.Cockpit);
        var il2State = new AirframeDamageState(il2.EngineCount);
        for (int s = 0; s < 5; s++)
        {
            Projectile p = MakeRound(r303, 745.0, 2.2, Vec3.UnitY, speedScale: 1.0);
            BallisticHitResolver.ResolveProjectileHit(
                il2Cockpit.CenterBody + new Vec3(0.0, -2.0, 0.0), il2Cockpit.CenterBody + new Vec3(0.0, 2.0, 0.0),
                p, Vec3.Zero, Quat.Identity, il2Layout, il2State, ref rng, out _);
        }
        Assert.Equal(1.0, il2State.PilotHealth, 6);

        // A6M2 Zero (1.8 mm unarmored): .303 from astern penetrates and wounds/kills pilot.
        AircraftDefinition zero = Load("a6m2");
        AirframeHitboxLayout zeroLayout = AirframeHitboxLayout.FromDefinition(zero);
        DamagePartVolume zeroCockpit = zeroLayout.Volumes.First(v => v.PartId == AirframePartId.Cockpit);
        var zeroState = new AirframeDamageState(zero.EngineCount);
        Vec3 zeroTorso = new(zeroCockpit.CenterBody.X - 0.08 * zeroCockpit.HalfExtentsBody.X,
            zeroCockpit.CenterBody.Y, zeroCockpit.CenterBody.Z - 0.02 * zeroCockpit.HalfExtentsBody.Z);
        Projectile zp = MakeRound(r303, 745.0, 2.2, Vec3.UnitX, speedScale: 1.0);
        BallisticHitResolver.ResolveProjectileHit(
            zeroTorso + new Vec3(-2.5, 0.0, 0.0), zeroTorso + new Vec3(2.5, 0.0, 0.0),
            zp, Vec3.Zero, Quat.Identity, zeroLayout, zeroState, ref rng, out _);
        Assert.True(zeroState.PilotHealth < 0.70);
    }

    // ---- 4. Pilot bleeding, clotting, G-tolerance, control degradation & cockpit vision ------

    [Fact]
    public void PilotPhysiology_SevereBleedIncapacitates_LightWoundClots_AndDegradesGControlsAndVision()
    {
        AircraftDefinition dr1 = Load("fokker-dr1");

        // (a) Severe bleeding drains health to 0 -> PilotKilled event, sim.Destroyed == true, controls cut out.
        var bleedSim = new AircraftSimulator(dr1, AircraftState.CreateAirborne(dr1, 1500.0, 44.0));
        bleedSim.AirframeDamage.ApplyPilotDamage(0.58, bleedRatePerSec: 0.020, PilotTraumaFlags.Torso, painShock: 0.70);
        Assert.Equal(PilotHealthStatus.SeverelyWounded, bleedSim.AirframeDamage.PilotStatus);
        Assert.True(bleedSim.AirframeDamage.IsPilotBleeding);
        Assert.True((bleedSim.AirframeDamage.ConsumeEvents() & AirframeDamageEventFlags.PilotWounded) != 0);

        bool sawKilledEvent = false;
        double deathSec = -1.0;
        var combatCtrl = new Controls(Throttle: 1.0, Elevator: 0.25, Aileron: 0.20, Rudder: 0.10, Fire: true, GearDown: 1.0, Mixture: 1.0);
        for (int tick = 0; tick < 240 * 35; tick++)
        {
            bleedSim.Step(combatCtrl, Dt);
            if ((bleedSim.AirframeDamage.ConsumeEvents() & AirframeDamageEventFlags.PilotKilled) != 0)
            {
                sawKilledEvent = true;
            }
            if (bleedSim.AirframeDamage.IsPilotKilled)
            {
                deathSec = (tick + 1) * Dt;
                break;
            }
        }
        Assert.True(bleedSim.AirframeDamage.IsPilotKilled);
        Assert.True(sawKilledEvent);
        Assert.InRange(deathSec, 15.0, 26.0);
        Assert.True(bleedSim.Destroyed);
        Assert.Equal(0.0, bleedSim.Health, 6);

        // Once pilot is dead, stepping with Fire=true and full stick fires zero rounds and commands zero stick.
        int ammoAtDeath = bleedSim.Weapons.TotalAmmo;
        for (int i = 0; i < 60; i++)
        {
            bleedSim.Step(combatCtrl, Dt);
        }
        Assert.Equal(ammoAtDeath, bleedSim.Weapons.TotalAmmo);
        Assert.Equal(dr1.FixedElevatorTabBias, bleedSim.LastElevatorDeflection, 5);
        Assert.Equal(0.0, bleedSim.LastAileronDeflection, 6);
        Assert.Equal(0.0, bleedSim.LastRudderDeflection, 6);

        // (b) Light limb wound clots naturally and stabilizes alive.
        var clotState = new AirframeDamageState(1);
        clotState.ApplyPilotDamage(0.24, bleedRatePerSec: 0.0030, PilotTraumaFlags.Limb, painShock: 0.40);
        Assert.Equal(PilotHealthStatus.Wounded, clotState.PilotStatus);
        Assert.True(clotState.IsPilotBleeding);
        for (int i = 0; i < 240 * 30; i++)
        {
            clotState.StepPilotPhysiology(Dt);
        }
        Assert.False(clotState.IsPilotKilled);
        Assert.False(clotState.IsPilotBleeding);
        Assert.InRange(clotState.PilotHealth, 0.65, 0.78);
        Assert.Equal(0.0, clotState.PilotPainShock, 6);

        // (c) Graded G-tolerance: severely wounded blacks out at +2.6 g while healthy & moderately wounded stay unaffected.
        var gHealthy = new PilotGPhysiology();
        var gModerate = new PilotGPhysiology();
        var gSevere = new PilotGPhysiology();
        for (int i = 0; i < 180; i++)
        {
            gHealthy.Step(2.6, 1.0 / 60.0, wounded: false, pilotHealth01: 1.0);
            gModerate.Step(2.6, 1.0 / 60.0, wounded: true, pilotHealth01: 0.65);
            gSevere.Step(2.6, 1.0 / 60.0, wounded: true, pilotHealth01: 0.30);
        }
        Assert.Equal(0.0, gHealthy.PositiveDeficit);
        Assert.Equal(0.0, gModerate.PositiveDeficit);
        Assert.True(gSevere.PositiveDeficit > 0.08, $"Expected severe-wound G deficit at 2.6 g, got {gSevere.PositiveDeficit:F3}");

        // (d) Control degradation: severely wounded pilot achieves lower elevator deflection than healthy pilot.
        var healthyCtrlSim = new AircraftSimulator(dr1, AircraftState.CreateAirborne(dr1, 1500.0, 44.0));
        var woundedCtrlSim = new AircraftSimulator(dr1, AircraftState.CreateAirborne(dr1, 1500.0, 44.0));
        woundedCtrlSim.AirframeDamage.ApplyPilotDamage(0.65, 0.0, PilotTraumaFlags.Limb | PilotTraumaFlags.Torso, painShock: 0.50);
        var pullCtrl = new Controls(Throttle: 0.8, Elevator: 1.0, GearDown: 1.0, Mixture: 0.9);
        for (int i = 0; i < 24; i++)
        {
            healthyCtrlSim.Step(pullCtrl, Dt);
            woundedCtrlSim.Step(pullCtrl, Dt);
        }
        Assert.True(woundedCtrlSim.LastElevatorDeflection < healthyCtrlSim.LastElevatorDeflection * 0.72,
            $"Severely wounded deflection {woundedCtrlSim.LastElevatorDeflection:F3} should be much smaller than healthy {healthyCtrlSim.LastElevatorDeflection:F3}");

        // (e) Cockpit PilotGVisionModel: strictly inactive when healthy, red peripheral vignette when wounded, dark fadeout when killed.
        var vision = new PilotGVisionModel();
        PilotGVisionModel.PilotGVisionSample healthySample = vision.Step(1.0, 1.0 / 60.0, inCockpit: true, pilotWounded: false, pilotHealth01: 1.0);
        Assert.False(healthySample.Active);

        PilotGVisionModel.PilotGVisionSample woundedSample = vision.Step(1.0, 1.0 / 60.0, inCockpit: true, pilotWounded: true, pilotHealth01: 0.45, pilotPainShock: 0.50, pilotBleeding: true);
        Assert.True(woundedSample.Active);
        Assert.True(woundedSample.RedOut > 0.30f && woundedSample.GreyOut > 0.25f);

        PilotGVisionModel.PilotGVisionSample deadSample = default;
        for (int i = 0; i < 180; i++)
        {
            deadSample = vision.Step(1.0, 1.0 / 60.0, inCockpit: true, pilotWounded: true, pilotHealth01: 0.0, pilotPainShock: 0.0, pilotBleeding: false);
        }
        Assert.True(deadSample.Active);
        Assert.True(deadSample.Blackout > 0.85f && deadSample.TunnelStrength > 0.85f);

        // External camera strictly disables overlay.
        PilotGVisionModel.PilotGVisionSample extSample = vision.Step(1.0, 1.0 / 60.0, inCockpit: false, pilotWounded: true, pilotHealth01: 0.0);
        Assert.False(extSample.Active);

        // Respawn reset immediately clears incapacitation fadeout without blackout carryover.
        for (int i = 0; i < 120; i++)
        {
            vision.Step(1.0, 1.0 / 60.0, inCockpit: true, pilotWounded: true, pilotHealth01: 0.0);
        }
        vision.Reset();
        PilotGVisionModel.PilotGVisionSample respawnedSample = vision.Step(1.0, 1.0 / 60.0, inCockpit: true, pilotWounded: false, pilotHealth01: 1.0);
        Assert.False(respawnedSample.Active);
        Assert.Equal(0.0f, respawnedSample.Blackout);
    }

    [Fact]
    public void KilledPilot_CannotLaunchRocketsOrReleaseStores_EvenOnBleedOutTick()
    {
        AircraftDefinition spit = Load("spitfire-mk9");
        IReadOnlyDictionary<string, StoreDefinition> storeCat = StoreLoader
            .LoadFromDirectory(Path.Combine(FindRepoRoot(), "game", "assets", "stores"))
            .ToDictionary(s => s.Id, StringComparer.Ordinal);
        var rocketLoadout = new LoadoutDefinition
        {
            Name = "test-rockets",
            ReleaseMode = ReleaseMode.Pairs,
            Stations = new[]
            {
                new StoreStation { StoreId = "rs-82", Count = 1, PositionBody = new Vec3(0.1, -2.0, 0.5) },
                new StoreStation { StoreId = "rs-82", Count = 1, PositionBody = new Vec3(0.1, 2.0, 0.5) },
            },
        };

        // Sanity: live pilot launches rockets with FireRockets=true.
        var aliveSim = new AircraftSimulator(
            spit, AircraftState.CreateAirborne(spit, 1500.0, 110.0),
            loadout: rocketLoadout, storeCatalogue: storeCat);
        aliveSim.Step(new Controls(Throttle: 0.8, GearDown: 0.0, FireRockets: true), Dt);
        Assert.Equal(0, aliveSim.Stores.RemainingStores);

        // Pilot already killed: FireRockets, Release, Jettison, and Fire are all suppressed.
        var deadSim = new AircraftSimulator(
            spit, AircraftState.CreateAirborne(spit, 1500.0, 110.0),
            loadout: rocketLoadout, storeCatalogue: storeCat);
        deadSim.AirframeDamage.DamagePilot(severe: true);
        int ammoBefore = deadSim.Weapons.TotalAmmo;
        for (int i = 0; i < 10; i++)
        {
            deadSim.Step(new Controls(Throttle: 1.0, GearDown: 0.0, Fire: true, FireRockets: true, Release: true, Jettison: true), Dt);
        }
        Assert.Equal(2, deadSim.Stores.RemainingStores);
        Assert.Equal(ammoBefore, deadSim.Weapons.TotalAmmo);

        // Pilot dies mid-step via bleeding on the exact tick FireRockets=true is pressed -> 0 rockets launched.
        var bleedOutSim = new AircraftSimulator(
            spit, AircraftState.CreateAirborne(spit, 1500.0, 110.0),
            loadout: rocketLoadout, storeCatalogue: storeCat);
        bleedOutSim.AirframeDamage.ApplyPilotDamage(0.9999, bleedRatePerSec: 0.05, PilotTraumaFlags.Torso, painShock: 0.9);
        Assert.False(bleedOutSim.AirframeDamage.IsPilotKilled);
        bleedOutSim.Step(new Controls(Throttle: 1.0, GearDown: 0.0, Fire: true, FireRockets: true, Release: true), Dt);
        Assert.True(bleedOutSim.AirframeDamage.IsPilotKilled);
        Assert.Equal(2, bleedOutSim.Stores.RemainingStores);
    }

    // ---- 5. AI pilots share pilot health: wounded disengages, killed goes hands-off ----------

    [Fact]
    public void AiPilots_WoundedDisengagesWithSharedPhysiology_AndKilledStopsFlyingAndCountsAsKill()
    {
        AircraftDefinition dr1 = Load("fokker-dr1");
        AircraftDefinition camel = Load("sopwith-camel");
        PolicyNetwork fighterPolicy = PolicyNetwork.Load(
            Path.Combine(FindRepoRoot(), "game", "assets", "ai", "policies", "fighter_v1.ispn"));

        AircraftState bandit = AircraftState.CreateAirborne(camel, 1500.0, 44.0, 0.0, 0.0, 300.0);

        // (a) Wounded PursuitPilot disengages / RTBs with guns cold and degraded perception under G.
        var simPursuit = new AircraftSimulator(dr1, AircraftState.CreateAirborne(dr1, 1500.0, 44.0));
        var pursuit = new PursuitPilot(new PilotPerception(PerceptionProfile.Average, seed: 12UL))
        {
            HomeDirectionEnu = -Vec3.UnitY,
        };
        simPursuit.AirframeDamage.ApplyPilotDamage(0.55, 0.010, PilotTraumaFlags.Torso, painShock: 0.50);
        Controls woundedCtrl = pursuit.Compute(simPursuit, bandit, Dt);
        Assert.True(pursuit.RtbDamaged);
        Assert.False(woundedCtrl.Fire);
        Assert.True(pursuit.Perception!.Vision.Acuity < 0.85,
            $"Wounded AI perception acuity should drop ({pursuit.Perception.Vision.Acuity:F2})");

        // (b) Killed AI pilot immediately returns zero hands-off controls across PursuitPilot, LearnedPilot, BomberPilot.
        simPursuit.AirframeDamage.DamagePilot(severe: true);
        Controls deadPursuit = pursuit.Compute(simPursuit, bandit, Dt);
        Assert.Equal(Controls.Neutral, deadPursuit);
        Assert.False(pursuit.FireRequested);

        var learned = new LearnedPilot(fighterPolicy, new PilotPerception(PerceptionProfile.Average, seed: 13UL));
        Controls deadLearned = learned.Compute(simPursuit, bandit, Dt);
        Assert.Equal(Controls.Neutral, deadLearned);
        Assert.False(learned.FireRequested);

        var bomber = new BomberPilot();
        Controls deadBomber = bomber.Compute(simPursuit, new Vec3(0.0, 10_000.0, 1500.0), Dt);
        Assert.Equal(Controls.Neutral, deadBomber);

        // Step once: aircraft is Destroyed (counts as kill) while continuing ballistically (not frozen/Crashed in air).
        simPursuit.Step(deadPursuit, Dt);
        Assert.True(simPursuit.Destroyed);
        Assert.False(simPursuit.Crashed);
        Assert.True(simPursuit.State.VelocityEnu.Length > 30.0);
    }

    // ---- 6. Multiplayer byte-20 wire sync, legacy compatibility, scheduler & snapshot --------

    [Fact]
    public void MultiplayerPilotHealthSync_RoundTripsInExisting44Bytes_AndRestoresSnapshots()
    {
        // (a) Healthy -> 0x00, Killed -> 0x02 (100% legacy wire-compatible).
        var healthy = new AirframeDamageState(1);
        Assert.Equal((byte)0x00, healthy.PackPilotWireByte());
        var killed = new AirframeDamageState(1);
        killed.DamagePilot(severe: true);
        Assert.Equal((byte)0x02, killed.PackPilotWireByte());

        // (b) Wounded + bleeding round-trips through 44 B NetAirframeDamage with 4-bit health precision.
        var server = new AirframeDamageState(1);
        server.ApplyPilotDamage(0.60, bleedRatePerSec: 0.015, PilotTraumaFlags.Torso, painShock: 0.65); // hp = 0.40
        ushort revBeforeBleed = server.Revision;
        NetProtocol.NetAirframeDamage tx = NetProtocol.NetAirframeDamage.PopulateFrom(5, server);
        byte[] packet = NetProtocol.EncodeAirframeDamage(tx);
        Assert.Equal(44, packet.Length);
        Assert.True(NetProtocol.TryDecodeAirframeDamage(packet, out NetProtocol.NetAirframeDamage rx));

        var client = new AirframeDamageState(1);
        rx.ApplyTo(client);
        Assert.Equal(PilotCondition.Wounded, client.Pilot);
        Assert.Equal(PilotHealthStatus.SeverelyWounded, client.PilotStatus);
        Assert.True(client.IsPilotBleeding);
        Assert.InRange(client.PilotHealth, 0.32, 0.48);

        // Bleeding progression bumps Revision across 4-bit quantization steps so DamageSyncScheduler syncs it.
        for (int i = 0; i < 240 * 8; i++)
        {
            server.StepPilotPhysiology(Dt);
        }
        Assert.True(server.Revision > revBeforeBleed, "Progressive pilot bleeding must bump Revision for MP sync");

        // (c) Legacy wire byte 0x01 (plain PilotCondition.Wounded without extended bit) decodes safely.
        var legacyRx = new NetProtocol.NetAirframeDamage { PlayerId = 2, Revision = 3, Pilot = (byte)PilotCondition.Wounded };
        var legacyClient = new AirframeDamageState(1);
        legacyRx.ApplyTo(legacyClient);
        Assert.Equal(PilotCondition.Wounded, legacyClient.Pilot);
        Assert.InRange(legacyClient.PilotHealth, 0.45, 0.60);

        // (d) AirframeAndPropulsionSnapshot captures and restores all pilot fields without drift.
        AircraftDefinition dr1 = Load("fokker-dr1");
        var sim = new AircraftSimulator(dr1, AircraftState.CreateAirborne(dr1, 1500.0, 44.0));
        sim.AirframeDamage.ApplyPilotDamage(0.45, bleedRatePerSec: 0.012, PilotTraumaFlags.Torso | PilotTraumaFlags.Limb, painShock: 0.60);
        var snap = new AirframeAndPropulsionSnapshot();
        sim.CaptureAirframeAndPropulsionSnapshot(snap);
        double hpAtSnap = sim.AirframeDamage.PilotHealth;
        double bleedAtSnap = sim.AirframeDamage.PilotBleedRatePerSecond;
        double shockAtSnap = sim.AirframeDamage.PilotPainShock;

        for (int i = 0; i < 240 * 5; i++)
        {
            sim.Step(new Controls(Throttle: 0.7, GearDown: 1.0, Mixture: 0.9), Dt);
        }
        Assert.True(sim.AirframeDamage.PilotHealth < hpAtSnap - 0.04);

        sim.RestoreAirframeAndPropulsionSnapshot(snap);
        Assert.Equal(hpAtSnap, sim.AirframeDamage.PilotHealth, 12);
        Assert.Equal(bleedAtSnap, sim.AirframeDamage.PilotBleedRatePerSecond, 12);
        Assert.Equal(shockAtSnap, sim.AirframeDamage.PilotPainShock, 12);
        Assert.Equal(PilotTraumaFlags.Torso | PilotTraumaFlags.Limb, sim.AirframeDamage.PilotTrauma);
    }

    // ---- 7. Zero heap allocations across Step, BallisticHitResolver, Vision & NetCodec -------

    [Fact]
    public void PilotHealthSimulationBallisticsVisionAndNetSync_AllocateZeroBytes()
    {
        AircraftDefinition dr1 = Load("fokker-dr1");
        AmmunitionCatalogue cat = LoadCatalogue();
        Assert.True(cat.TryGetAmmunition("303-ball", out AmmunitionDefinition r303));
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(dr1);
        DamagePartVolume cockpit = layout.Volumes.First(v => v.PartId == AirframePartId.Cockpit);

        var sim = new AircraftSimulator(dr1, AircraftState.CreateAirborne(dr1, 1500.0, 44.0));
        var ctrl = new Controls(Throttle: 0.8, Elevator: 0.15, Aileron: -0.10, Rudder: 0.05, GearDown: 1.0, Mixture: 0.9);
        var vision = new PilotGVisionModel();
        var rng = new DeterministicRandom(999UL);
        var tx = new NetProtocol.NetAirframeDamage();
        var rx = new NetProtocol.NetAirframeDamage();
        byte[] wireBuf = new byte[NetProtocol.AirframeDamageSize];
        var remoteState = new AirframeDamageState(1);

        // Warm up JIT across wounded + cockpit hit + vision + net codec paths.
        sim.AirframeDamage.ApplyPilotDamage(0.45, 0.012, PilotTraumaFlags.Torso, 0.60);
        for (int i = 0; i < 60; i++)
        {
            sim.Step(ctrl, Dt);
            vision.Step(2.8, 1.0 / 60.0, true, true, sim.AirframeDamage.PilotHealth, sim.AirframeDamage.PilotPainShock, sim.AirframeDamage.IsPilotBleeding);
            NetProtocol.NetAirframeDamage.PopulateFrom(1, sim.AirframeDamage, tx);
            NetProtocol.EncodeAirframeDamage(tx, wireBuf);
            NetProtocol.TryDecodeAirframeDamage(wireBuf, rx);
            rx.ApplyTo(remoteState);
        }

        Projectile proj = MakeRound(r303, 744.0, 2.15, Vec3.UnitX, speedScale: 0.9);
        Vec3 hitA = cockpit.CenterBody + new Vec3(-3.0, 0.0, 0.0);
        Vec3 hitB = cockpit.CenterBody + new Vec3(3.0, 0.0, 0.0);
        BallisticHitResolver.ResolveProjectileHit(hitA, hitB, proj, Vec3.Zero, Quat.Identity, layout, remoteState, ref rng, out _);

        long allocBytes = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () =>
            {
                sim.AirframeDamage.Reset();
                sim.AirframeDamage.ApplyPilotDamage(0.45, 0.012, PilotTraumaFlags.Torso, 0.60);
                remoteState.Reset();
            },
            body: () =>
            {
                for (int i = 0; i < 120; i++)
                {
                    sim.Step(ctrl, Dt);
                    vision.Step(2.8, 1.0 / 60.0, true, true, sim.AirframeDamage.PilotHealth, sim.AirframeDamage.PilotPainShock, sim.AirframeDamage.IsPilotBleeding);
                    NetProtocol.NetAirframeDamage.PopulateFrom(1, sim.AirframeDamage, tx);
                    NetProtocol.EncodeAirframeDamage(tx, wireBuf);
                    NetProtocol.TryDecodeAirframeDamage(wireBuf, rx);
                    rx.ApplyTo(remoteState);
                }
                BallisticHitResolver.ResolveProjectileHit(hitA, hitB, proj, Vec3.Zero, Quat.Identity, layout, remoteState, ref rng, out _);
            });

        Assert.Equal(0L, allocBytes);
    }

    private static int ShootPartUntilDetached(
        AircraftDefinition def,
        AirframeHitboxLayout layout,
        AirframePartId partId,
        AmmunitionDefinition ammo,
        double muzzleMs,
        double weaponDamage,
        int maxShots,
        bool lateral = false)
    {
        var state = new AirframeDamageState(def.EngineCount);
        state.ConfigureAircraftTopology(def, layout);
        var rng = new DeterministicRandom(77UL);
        DamagePartVolume vol = layout.Volumes.First(v => v.PartId == partId);
        Vec3 dir = lateral ? Vec3.UnitY : Vec3.UnitX;

        int hits = 0;
        for (int shot = 0; shot < maxShots && !state.IsDetached(partId); shot++)
        {
            Projectile p = MakeRound(ammo, muzzleMs, weaponDamage, dir, speedScale: 0.86);
            Vec3 segA = vol.CenterBody - dir * 4.0;
            Vec3 segB = vol.CenterBody + dir * 4.0;
            if (BallisticHitResolver.ResolveProjectileHit(
                segA, segB, p, Vec3.Zero, Quat.Identity, layout, state, ref rng, out _))
            {
                hits++;
            }
        }
        Assert.True(state.IsDetached(partId),
            $"{def.Id}: {partId} failed to detach within {maxShots} WW1 rifle hits (integrity={state.GetIntegrity(partId):F2})");
        return hits;
    }
}
