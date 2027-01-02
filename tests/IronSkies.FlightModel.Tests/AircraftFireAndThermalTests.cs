using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Quantitative verification suite for Spec 0159 (Multi-zone aircraft fire, burn-through,
/// Antoine ullage explosion physics, steel firewalls, staggered ammo cook-off, and
/// historical countermeasures; ADR-0068 Pillar 4).
/// </summary>
public sealed class AircraftFireAndThermalTests
{
    private const double Dt = 1.0 / 240.0;
    private readonly ITestOutputHelper _output;

    public AircraftFireAndThermalTests(ITestOutputHelper output) => _output = output;

    private static string AircraftRoot => Path.Combine(AppContext.BaseDirectory, "aircraft");

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, id));

    private static AmmunitionCatalogue LoadAmmoCatalogue() =>
        AmmunitionLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "weapons"));

    private static string[] AllAircraftIds() =>
        Directory.GetDirectories(AircraftRoot)
            .Select(Path.GetFileName)
            .Where(name => !string.IsNullOrEmpty(name) && File.Exists(Path.Combine(AircraftRoot, name!, "aircraft.json")))
            .OrderBy(name => name, StringComparer.Ordinal)
            .ToArray()!;

    private static Projectile Make20mmHeiRound() => new()
    {
        Velocity = new Vec3(0.0, -780.0, 0.0),
        MuzzleSpeedMs = 780.0,
        Damage = 14.0,
        CaliberMm = 20.0,
        Kind = AmmunitionKind.HighExplosiveIncendiary,
        PenetrationMmRha = 12.0,
        ExplosiveMassKg = 0.018,
        BlastRadiusM = 1.2,
        Incendiary = true,
        TracerColor = TracerColorKind.YellowWhite,
    };

    /// <summary>Steps an airborne aircraft holding steady target load factor <paramref name="targetG"/> with clean pitch/roll stabilization.</summary>
    private static void StepHoldingLoadFactor(AircraftSimulator sim, double targetG, double baseSpeedMs, double throttle = 0.80)
    {
        Quat q = sim.State.Orientation;
        Vec3 forward = q.Rotate(Vec3.UnitX);
        Vec3 right = q.Rotate(Vec3.UnitY);
        Vec3 down = q.Rotate(Vec3.UnitZ);
        double pitchRad = DeterministicMath.Asin(DeterministicMath.Clamp(forward.Z, -1.0, 1.0));
        double rollRad = DeterministicMath.Atan2(-right.Z, DeterministicMath.Max(0.05, -down.Z));

        // For 3 g sustained pull, fly a coordinated 70.5 deg bank turn (cos(70.5°) = 1/3) so altitude & speed remain steady.
        double targetRollRad = targetG > 1.5
            ? DeterministicMath.Acos(DeterministicMath.Clamp(1.0 / targetG, 0.15, 1.0))
            : 0.0;
        double gErr = targetG - sim.Telemetry.LoadFactorG;
        double elev = targetG > 1.5
            ? DeterministicMath.Clamp(0.42 + 0.35 * gErr - 0.12 * pitchRad - 0.30 * sim.State.AngularVelocityBody.Y, -0.85, 0.95)
            : DeterministicMath.Clamp(0.02 + 0.18 * gErr - 0.80 * pitchRad - 0.40 * sim.State.AngularVelocityBody.Y, -0.60, 0.65);
        double ail = DeterministicMath.Clamp(2.2 * (targetRollRad - rollRad) - 0.65 * sim.State.AngularVelocityBody.X, -0.95, 0.95);
        double rud = DeterministicMath.Clamp(+2.5 * sim.Telemetry.BetaRad - 0.5 * sim.State.AngularVelocityBody.Z, -0.85, 0.85);

        // Keep speed gently inside cruise corridor so sustained tests measure pure thermal softening without stalling or overspeeding.
        double speed = sim.State.VelocityEnu.Length;
        if (speed > 1.0 && (speed < baseSpeedMs * 0.90 || speed > baseSpeedMs * 1.10))
        {
            double clampedSpeed = DeterministicMath.Clamp(speed, baseSpeedMs * 0.90, baseSpeedMs * 1.10);
            sim.State.VelocityEnu = sim.State.VelocityEnu * (clampedSpeed / speed);
        }

        sim.Step(new Controls(
            Elevator: elev,
            Aileron: ail,
            Rudder: rud,
            Throttle: throttle,
            Mixture: 0.90,
            GearDown: 0.0,
            Radiator: 0.5), Dt);
    }

    // ---- 1. Fleet 47-aircraft fire metadata & snake_case schema validation --------------------

    [Fact]
    public void Fleet47_FireCountermeasuresUllageInertingPropellantAndDeltaDrevesina_ValidAcrossFleet()
    {
        string[] ids = AllAircraftIds();
        Assert.Equal(59, ids.Length);

        var expectedInerting = new HashSet<string>(StringComparer.Ordinal)
        {
            "il2m3", "la5fn", "la7", "pe2", "tu2", "yak3", "yak9",
        };
        var expectedCordite = new HashSet<string>(StringComparer.Ordinal)
        {
            "halifax-b3", "hurricane-mk2b", "lancaster-b1", "mosquito-fb6",
            "spitfire-mk14", "spitfire-mk2a", "spitfire-mk9", "tempest-v",
            "typhoon-1b", "wellington-bx", "sopwith-triplane", "sopwith-camel",
        };
        var expectedDelta = new HashSet<string>(StringComparer.Ordinal) { "la5fn", "la7" };

        int co2Count = 0, mbCount = 0, noneCount = 0;
        int inertCount = 0, corditeCount = 0, ncCount = 0, deltaCount = 0;

        foreach (string id in ids)
        {
            AircraftDefinition d = Load(id);
            switch (d.ExtinguisherType)
            {
                case ExtinguisherType.Co2:
                    co2Count++;
                    Assert.InRange(d.ExtinguisherCharges, 1, 2);
                    break;
                case ExtinguisherType.MethylBromide:
                    mbCount++;
                    Assert.InRange(d.ExtinguisherCharges, 1, 2);
                    break;
                case ExtinguisherType.None:
                    noneCount++;
                    Assert.Equal(0, d.ExtinguisherCharges);
                    break;
            }

            Assert.Equal(expectedInerting.Contains(id), d.HasUllageInerting);
            if (d.HasUllageInerting) inertCount++;

            AmmoPropellantType expectedProp = expectedCordite.Contains(id)
                ? AmmoPropellantType.Cordite
                : AmmoPropellantType.Nitrocellulose;
            Assert.Equal(expectedProp, d.AmmoPropellantType);
            if (d.AmmoPropellantType == AmmoPropellantType.Cordite) corditeCount++;
            else ncCount++;

            Assert.Equal(expectedDelta.Contains(id), d.DeltaDrevesina);
            if (d.DeltaDrevesina) deltaCount++;
        }

        Assert.Equal(21, co2Count);
        Assert.Equal(5, mbCount);
        Assert.Equal(33, noneCount);
        Assert.Equal(7, inertCount);
        Assert.Equal(12, corditeCount);
        Assert.Equal(47, ncCount);
        Assert.Equal(2, deltaCount);

        // Strict snake_case parser checks.
        Assert.Equal(ExtinguisherType.MethylBromide, AirframeFireModel.ParseExtinguisherType("methyl_bromide", "extinguisherType"));
        Assert.Equal(ExtinguisherType.Co2, AirframeFireModel.ParseExtinguisherType("co2", "extinguisherType"));
        Assert.Equal(ExtinguisherType.None, AirframeFireModel.ParseExtinguisherType("none", "extinguisherType"));
        Assert.Throws<InvalidDataException>(() => AirframeFireModel.ParseExtinguisherType("halon", "extinguisherType"));
        Assert.Throws<InvalidDataException>(() => AirframeFireModel.ParseAmmoPropellantType("blackpowder", "ammoPropellantType"));
    }

    // ---- 2. Antoine ullage flammability & explosion physics -----------------------------------

    [Fact]
    public void AntoineUllageExplosion_FullTankSuppressed_ColdAvgasDetonates_ColdJ2AndSovietInertingProtected()
    {
        AircraftDefinition b17 = Load("b17g");
        AircraftDefinition me262 = Load("me262-a1a");
        AircraftDefinition yak3 = Load("yak3");
        AircraftDefinition bf109 = Load("bf109-g6");

        // Verify exact Antoine vapor mole fraction bands:
        // Cold Avgas (-20 C at SL): P_sat ~ 4.92 kPa -> y_vap ~ 0.0486 inside [0.85*0.013, 1.15*0.076] = [0.01105, 0.0874].
        double yColdAvgas = AirframeFireModel.ComputeVaporMoleFraction(FuelType.Avgas100, -20.0, 101.325);
        Assert.True(AirframeFireModel.IsInUllageFlammableBand(FuelType.Avgas100, yColdAvgas),
            $"Cold Avgas y_vap={yColdAvgas:F4} must lie inside flammable band.");

        // Warm SL Avgas (+20 C at SL): P_sat ~ 26.7 kPa -> y_vap ~ 0.264 > 1.15*UFL (over-rich!).
        double yWarmAvgas = AirframeFireModel.ComputeVaporMoleFraction(FuelType.Avgas100, 20.0, 101.325);
        Assert.False(AirframeFireModel.IsInUllageFlammableBand(FuelType.Avgas100, yWarmAvgas),
            $"Warm SL Avgas y_vap={yWarmAvgas:F4} must be over-rich (no ullage explosion).");

        // Cold J2 kerosene (-20 C & +15 C at SL): too lean for ullage explosion!
        double yColdJ2 = AirframeFireModel.ComputeVaporMoleFraction(FuelType.J2Kerosene, -20.0, 101.325);
        double ySlJ2 = AirframeFireModel.ComputeVaporMoleFraction(FuelType.J2Kerosene, 15.0, 101.325);
        Assert.False(AirframeFireModel.IsInUllageFlammableBand(FuelType.J2Kerosene, yColdJ2));
        Assert.False(AirframeFireModel.IsInUllageFlammableBand(FuelType.J2Kerosene, ySlJ2));

        // Soviet exhaust-gas ullage inerting reduces explosion probability by exact 85% (factor 0.15).
        double pNormal = AirframeFireModel.ComputeUllageExplosionProbability(
            FuelType.Avgas100, fillFraction: 0.40, fuelTempC: -20.0, ambientPressureKpa: 101.325,
            projectileThermalFactor: 0.85, hasUllageInerting: false, smallCaliberSelfSealing: false);
        double pInerted = AirframeFireModel.ComputeUllageExplosionProbability(
            FuelType.Avgas100, fillFraction: 0.40, fuelTempC: -20.0, ambientPressureKpa: 101.325,
            projectileThermalFactor: 0.85, hasUllageInerting: true, smallCaliberSelfSealing: false);
        Assert.True(pNormal > 0.80, $"Expected high cold Avgas 20 mm HEI blast prob, got {pNormal:F3}");
        Assert.Equal(pNormal * 0.15, pInerted, precision: 12);

        // 95% full Avgas tank hit by 20 mm HEI NEVER detonates in ullage, instead suffers external leak fire!
        int fullBlasts = 0;
        int fullExternalFires = 0;
        for (ulong seed = 1; seed <= 80; seed++)
        {
            var sim = new AircraftSimulator(b17, AircraftState.CreateAirborne(b17, 1000.0, 100.0));
            sim.AirframeDamage.SetZoneFuelFraction(1, 0.95);
            sim.AirframeDamage.FuelTemperatureC = -20.0;
            sim.AirframeDamage.AmbientPressureKpa = 101.325;
            var rng = new DeterministicRandom(seed);
            sim.AirframeDamage.PunctureTank(
                1, 7.5, selfSealing: false, incendiary: true, ref rng,
                blastTear: true, pressurizedLine: false,
                caliberMm: 20.0, projectileKind: AmmunitionKind.HighExplosiveIncendiary, isTracer: true, isExplosiveHit: true);
            if ((sim.AirframeDamage.ConsumeEvents() & AirframeDamageEventFlags.FuelTankUllageExplosion) != 0)
            {
                fullBlasts++;
            }
            if (sim.AirframeDamage.ZoneFire(1) > 0.0)
            {
                fullExternalFires++;
            }
            Assert.False(sim.AirframeDamage.IsDetached(AirframePartId.WingInnerL));
        }
        Assert.Equal(0, fullBlasts);
        Assert.True(fullExternalFires >= 25, $"Expected external exit-hole fires on 95% full tank, got {fullExternalFires}/80");

        // 40% full cold (-20 C) Avgas tank hit by 20 mm HEI detonates deterministically and detaches WingInnerL!
        int coldAvgasBlasts = 0;
        for (ulong seed = 1; seed <= 80; seed++)
        {
            var sim = new AircraftSimulator(b17, AircraftState.CreateAirborne(b17, 1000.0, 100.0));
            sim.AirframeDamage.SetZoneFuelFraction(1, 0.40);
            sim.AirframeDamage.FuelTemperatureC = -20.0;
            sim.AirframeDamage.AmbientPressureKpa = 101.325;
            var rng = new DeterministicRandom(seed);
            sim.AirframeDamage.PunctureTank(
                1, 7.5, selfSealing: false, incendiary: true, ref rng,
                blastTear: true, pressurizedLine: false,
                caliberMm: 20.0, projectileKind: AmmunitionKind.HighExplosiveIncendiary, isTracer: true, isExplosiveHit: true);
            bool blasted = (sim.AirframeDamage.ConsumeEvents() & AirframeDamageEventFlags.FuelTankUllageExplosion) != 0;
            if (blasted)
            {
                coldAvgasBlasts++;
                Assert.True(sim.AirframeDamage.IsDetached(AirframePartId.WingInnerL),
                    "Wing tank ullage explosion must immediately detach hosting WingInnerL.");
            }
        }
        Assert.True(coldAvgasBlasts >= 55, $"Expected ~85% ullage blast rate on cold 40% Avgas tank, got {coldAvgasBlasts}/80");

        // 40% full cold J2 kerosene tank (Me 262) NEVER ullage-explodes!
        int coldJ2Blasts = 0;
        for (ulong seed = 1; seed <= 80; seed++)
        {
            var sim = new AircraftSimulator(me262, AircraftState.CreateAirborne(me262, 1000.0, 180.0));
            sim.AirframeDamage.SetZoneFuelFraction(0, 0.40);
            sim.AirframeDamage.FuelTemperatureC = -20.0;
            sim.AirframeDamage.AmbientPressureKpa = 101.325;
            var rng = new DeterministicRandom(seed);
            sim.AirframeDamage.PunctureTank(
                0, 7.5, selfSealing: false, incendiary: true, ref rng,
                blastTear: true, pressurizedLine: false,
                caliberMm: 20.0, projectileKind: AmmunitionKind.HighExplosiveIncendiary, isTracer: true, isExplosiveHit: true);
            if ((sim.AirframeDamage.ConsumeEvents() & AirframeDamageEventFlags.FuelTankUllageExplosion) != 0)
            {
                coldJ2Blasts++;
            }
        }
        Assert.Equal(0, coldJ2Blasts);

        // Soviet Yak-3 (hasUllageInerting = true) vs Bf 109G-6 (hasUllageInerting = false) empirical blast count.
        int bf109Blasts = 0, yak3Blasts = 0;
        for (ulong seed = 1; seed <= 200; seed++)
        {
            var sBf = new AircraftSimulator(bf109, AircraftState.CreateAirborne(bf109, 1000.0, 115.0));
            sBf.AirframeDamage.SetZoneFuelFraction(0, 0.40);
            sBf.AirframeDamage.FuelTemperatureC = -20.0;
            sBf.AirframeDamage.AmbientPressureKpa = 101.325;
            var r1 = new DeterministicRandom(seed);
            sBf.AirframeDamage.PunctureTank(0, 7.5, false, true, ref r1, true, false, 20.0, AmmunitionKind.HighExplosiveIncendiary, true, true);
            if ((sBf.AirframeDamage.ConsumeEvents() & AirframeDamageEventFlags.FuelTankUllageExplosion) != 0) bf109Blasts++;

            var sYak = new AircraftSimulator(yak3, AircraftState.CreateAirborne(yak3, 1000.0, 115.0));
            sYak.AirframeDamage.SetZoneFuelFraction(1, 0.40);
            sYak.AirframeDamage.FuelTemperatureC = -20.0;
            sYak.AirframeDamage.AmbientPressureKpa = 101.325;
            var r2 = new DeterministicRandom(seed);
            sYak.AirframeDamage.PunctureTank(1, 7.5, false, true, ref r2, true, false, 20.0, AmmunitionKind.HighExplosiveIncendiary, true, true);
            if ((sYak.AirframeDamage.ConsumeEvents() & AirframeDamageEventFlags.FuelTankUllageExplosion) != 0) yak3Blasts++;
        }
        Assert.True(bf109Blasts >= 140 && yak3Blasts <= 45,
            $"Soviet inerting must cut ullage explosions ~85%: Bf109={bf109Blasts}/200, Yak3={yak3Blasts}/200");
        _output.WriteLine($"Ullage blasts: 95%-full={fullBlasts}/80 (extFires={fullExternalFires}), 40%-cold-Avgas={coldAvgasBlasts}/80, 40%-cold-J2={coldJ2Blasts}/80, Bf109={bf109Blasts}/200 vs Yak3(inerted)={yak3Blasts}/200");
    }

    // ---- 3. Hot-exhaust oil-mist, Jumo 004 tailpipe & Me 163 hypergolic ignition --------------

    [Fact]
    public void IgnitionPhysics_OilMistOnHotExhaust_JetTailpipe_AndHypergolicDeflagration()
    {
        // Pressurized oil-cooler leak on Spitfire Mk IX at combat power (~850 C exhaust) ignites EngineOilFuel; idle (<600 C) does not.
        AircraftDefinition spit = Load("spitfire-mk9");
        var simHot = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 120.0));
        simHot.SetGearAndFlaps(0.0, 0.0);
        var simIdle = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 120.0));
        simIdle.SetGearAndFlaps(0.0, 0.0);

        // Warm up engines at respective throttles for 3 s before oil-cooler breach.
        for (int i = 0; i < 240 * 3; i++)
        {
            simHot.Step(new Controls(Throttle: 1.0, Mixture: 0.90, GearDown: 0.0), Dt);
            simIdle.Step(new Controls(Throttle: 0.0, Mixture: 0.90, GearDown: 0.0), Dt);
        }

        simHot.AirframeDamage.DamageEngineOilSite(0, pressurizedCooler: true, leakRatePerSec: 0.048);
        simIdle.AirframeDamage.DamageEngineOilSite(0, pressurizedCooler: true, leakRatePerSec: 0.048);

        for (int i = 0; i < 240 * 14; i++)
        {
            simHot.Step(new Controls(Throttle: 1.0, Mixture: 0.90, GearDown: 0.0), Dt);
            simIdle.Step(new Controls(Throttle: 0.0, Mixture: 0.90, GearDown: 0.0), Dt);
        }

        Assert.True(simHot.AirframeDamage.EngineFireIntensity(0) > 0.25, "Hot combat exhaust + pressurized oil leak must ignite EngineOilFuel.");
        Assert.Equal(FireClass.EngineOilFuel, simHot.EngineFireClassAt(0));
        Assert.True((simHot.AirframeDamage.ConsumeEvents() & AirframeDamageEventFlags.FireIgnited) != 0);
        Assert.Equal(0.0, simIdle.AirframeDamage.EngineFireIntensity(0));

        // Jumo 004 axial turbojet ballistic hit triggers TailpipeFireIgnite + FireClass.Tailpipe.
        AircraftDefinition me262 = Load("me262-a1a");
        var simJet = new AircraftSimulator(me262, AircraftState.CreateAirborne(me262, 2000.0, 180.0));
        DamagePartVolume engVol = simJet.HitboxLayout.Volumes.First(v => v.PartId == AirframePartId.Engine0);
        var api127 = new Projectile
        {
            Velocity = new Vec3(0.0, 0.0, -820.0),
            MuzzleSpeedMs = 820.0,
            Damage = 6.0,
            CaliberMm = 12.7,
            Kind = AmmunitionKind.ArmorPiercingIncendiary,
            PenetrationMmRha = 19.0,
            Incendiary = true,
        };
        var rng = new DeterministicRandom(77UL);
        bool hit = BallisticHitResolver.ResolveProjectileHit(
            simJet.State.Position + simJet.State.Orientation.Rotate(engVol.CenterBody + new Vec3(0.0, 0.0, engVol.HalfExtentsBody.Z + 1.5)),
            simJet.State.Position + simJet.State.Orientation.Rotate(engVol.CenterBody - new Vec3(0.0, 0.0, engVol.HalfExtentsBody.Z + 0.2)),
            api127,
            simJet.State.Position,
            simJet.State.Orientation,
            simJet.HitboxLayout,
            simJet.AirframeDamage,
            ref rng,
            out _);
        Assert.True(hit);
        Assert.False(simJet.AirframeDamage.IsDetached(AirframePartId.Engine0));
        AirframeDamageEventFlags jetEvents = simJet.AirframeDamage.ConsumeEvents();
        Assert.True((jetEvents & AirframeDamageEventFlags.TailpipeFireIgnite) != 0);
        Assert.Equal(FireClass.Tailpipe, simJet.EngineFireClassAt(0));
        Assert.True(simJet.AirframeDamage.EngineFireIntensity(0) >= 0.45);

        // Me 163 hypergolic T-Stoff + C-Stoff cross-breach emits HypergolicDeflagration + immediate intense fire.
        AircraftDefinition me163 = Load("me163-b1a");
        var simRocket = new AircraftSimulator(me163, AircraftState.CreateAirborne(me163, 2500.0, 170.0));
        simRocket.AirframeDamage.CheckHypergolicReactivity(forceCrossBreach: true);
        AirframeDamageEventFlags rEvents = simRocket.AirframeDamage.ConsumeEvents();
        Assert.True((rEvents & AirframeDamageEventFlags.HypergolicDeflagration) != 0);
        Assert.Equal(FireClass.PressurizedFuelLine, simRocket.EngineFireClassAt(0));
        Assert.Equal(FireClass.FuelTank, simRocket.ZoneFireClassAt(0));
        Assert.True(simRocket.AirframeDamage.EngineFireIntensity(0) >= 0.85);
    }

    // ---- 4. B-17G non-teleporting wing-engine propagation & ProjectToLegacy unlatch -----------

    [Fact]
    public void B17G_WingEngineFire_HeatsAdjacentWingSparAndZone_NeverTeleportsToZone0_AndUnlatchesLegacyFire()
    {
        AircraftDefinition b17 = Load("b17g");

        // Port inner engine (Engine0 = left-inner, WingInnerL): heats WingInnerL spar & Zone 1, Zone 0 stays 0.0!
        var simPort = new AircraftSimulator(b17, AircraftState.CreateAirborne(b17, 2000.0, 100.0));
        simPort.SetGearAndFlaps(0.0, 0.0);
        Assert.Equal(AirframePartId.WingInnerL, simPort.AirframeDamage.EngineAttachmentPart(0));
        Assert.Equal(AirframePartId.WingInnerR, simPort.AirframeDamage.EngineAttachmentPart(1));

        simPort.AirframeDamage.IgniteEngine(0, 0.90, FireClass.EngineOilFuel);
        for (int i = 0; i < 240 * 45; i++)
        {
            StepHoldingLoadFactor(simPort, targetG: 1.0, baseSpeedMs: 100.0, throttle: 0.75);
        }

        Assert.True(simPort.SparTemperatureC(0) > 140.0, $"Port wing spar must heat under Engine0 fire (got {simPort.SparTemperatureC(0):F1} C).");
        double portZ1BeforeClear = simPort.AirframeDamage.ZoneFire(1);
        Assert.True(portZ1BeforeClear > 0.0, "Port wing nacelle fire must spread into adjacent port wing tank Zone 1.");
        Assert.Equal(0.0, simPort.AirframeDamage.ZoneFire(0));
        Assert.Equal(0.0, simPort.AirframeDamage.ZoneFire(2));
        Assert.True(simPort.SparTemperatureC(1) < 30.0, $"Opposite starboard spar must stay cool (got {simPort.SparTemperatureC(1):F1} C).");
        Assert.True(simPort.Damage.Fire > 0.5, "Legacy Damage.Fire must track active fire.");

        // Starboard inner engine (Engine1 = right-inner, WingInnerR): heats WingInnerR spar & Zone 2, Zone 0 stays 0.0!
        var simStbd = new AircraftSimulator(b17, AircraftState.CreateAirborne(b17, 2000.0, 100.0));
        simStbd.SetGearAndFlaps(0.0, 0.0);
        simStbd.AirframeDamage.IgniteEngine(1, 0.90, FireClass.EngineOilFuel);
        for (int i = 0; i < 240 * 45; i++)
        {
            StepHoldingLoadFactor(simStbd, targetG: 1.0, baseSpeedMs: 100.0, throttle: 0.75);
        }
        Assert.True(simStbd.SparTemperatureC(1) > 140.0, $"Starboard wing spar must heat under Engine1 fire (got {simStbd.SparTemperatureC(1):F1} C).");
        Assert.True(simStbd.AirframeDamage.ZoneFire(2) > 0.0, "Starboard wing nacelle fire must spread into adjacent starboard wing tank Zone 2.");
        Assert.Equal(0.0, simStbd.AirframeDamage.ZoneFire(0));
        Assert.Equal(0.0, simStbd.AirframeDamage.ZoneFire(1));
        Assert.True(simStbd.SparTemperatureC(0) < 30.0);

        // Bidirectional ProjectToLegacy unlatch: extinguishing all fires zeroes sim.Damage.Fire on the VERY NEXT tick!
        simPort.AirframeDamage.ClearEngineFire(0);
        simPort.AirframeDamage.ClearZoneFire(1);
        simPort.Step(new Controls(Throttle: 0.75, Mixture: 0.90, GearDown: 0.0), Dt);
        Assert.Equal(0.0, simPort.AirframeDamage.MaxFireIntensity());
        Assert.Equal(0.0, simPort.Damage.Fire);

        _output.WriteLine($"B-17G spread: Port T_sparL={simPort.SparTemperatureC(0):F1}C Z1={portZ1BeforeClear:F2} Z0={simPort.AirframeDamage.ZoneFire(0):F2} | Stbd T_sparR={simStbd.SparTemperatureC(1):F1}C Z2={simStbd.AirframeDamage.ZoneFire(2):F2} Z0={simStbd.AirframeDamage.ZoneFire(0):F2} | Unlatched Damage.Fire={simPort.Damage.Fire:F2}");
    }

    // ---- 5. Thermal burn-through windows (3 g vs 1 g) & permanent 2024-T3 overaging -----------

    [Fact]
    public void SpitfireMk9_WingFire_SnapsIn15To30sAt3G_And45To90sAt1G_AndPermanentOveragingBelow074()
    {
        AircraftDefinition spit = Load("spitfire-mk9");

        // 3 g combat load burn-through: must snap WingInnerL in 15–30 s!
        var sim3g = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 2000.0, 135.0));
        sim3g.SetGearAndFlaps(0.0, 0.0);
        sim3g.AirframeDamage.IgniteZone(1, 0.85, FireClass.FuelTank);
        double snap3gSec = -1.0;
        double avg3g = 0.0;
        int steps3g = 0;
        for (int step = 0; step < 240 * 40; step++)
        {
            StepHoldingLoadFactor(sim3g, targetG: 3.0, baseSpeedMs: 135.0, throttle: 0.90);
            avg3g += sim3g.Telemetry.LoadFactorG;
            steps3g++;
            if (sim3g.AirframeDamage.IsDetached(AirframePartId.WingInnerL))
            {
                snap3gSec = (step + 1) * Dt;
                break;
            }
        }
        avg3g /= System.Math.Max(1, steps3g);
        Assert.True(snap3gSec is >= 15.0 and <= 30.0,
            $"Spitfire 3g snap={snap3gSec:F2}s (target 15-30s; avgG={avg3g:F2}, crashed={sim3g.Crashed}, alt={sim3g.State.AltitudeMeters:F0}m, T={sim3g.SparTemperatureC(0):F1}C, kT={sim3g.AirframeDamage.SparThermalStrengthFactor(0):F3}, RcombL={sim3g.LastStructuralLoad.LeftInnerRatioRComb:F3}, fatL={sim3g.LastStructuralLoad.LeftWingFatigue:F3}).");
        Assert.False(sim3g.AirframeDamage.IsDetached(AirframePartId.WingInnerR));

        // 1 g level flight burn-through: must snap WingInnerL in 45–90 s!
        var sim1g = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 3500.0, 120.0));
        sim1g.SetGearAndFlaps(0.0, 0.0);
        sim1g.AirframeDamage.IgniteZone(1, 0.85, FireClass.FuelTank);
        double snap1gSec = -1.0;
        for (int step = 0; step < 240 * 105; step++)
        {
            StepHoldingLoadFactor(sim1g, targetG: 1.0, baseSpeedMs: 120.0, throttle: 0.75);
            if (sim1g.AirframeDamage.IsDetached(AirframePartId.WingInnerL))
            {
                snap1gSec = (step + 1) * Dt;
                break;
            }
        }
        Assert.True(snap1gSec is >= 45.0 and <= 90.0,
            $"Spitfire 1g snap={snap1gSec:F2}s (target 45-90s; crashed={sim1g.Crashed}, alt={sim1g.State.AltitudeMeters:F0}m, T={sim1g.SparTemperatureC(0):F1}C, kT={sim1g.AirframeDamage.SparThermalStrengthFactor(0):F3}, RcombL={sim1g.LastStructuralLoad.LeftInnerRatioRComb:F3}, fatL={sim1g.LastStructuralLoad.LeftWingFatigue:F3}, intL={sim1g.AirframeDamage.GetIntegrity(AirframePartId.WingInnerL):F3}).");
        Assert.False(sim1g.AirframeDamage.IsDetached(AirframePartId.WingInnerR));

        // Irreversible 2024-T3 overaging: heat spar >= 220 C, extinguish, cool back down -> k_T stays permanently < 0.74!
        var simOver = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 115.0));
        simOver.SetGearAndFlaps(0.0, 0.0);
        simOver.AirframeDamage.IgniteZone(1, 0.85, FireClass.FuelTank);
        for (int step = 0; step < 240 * 30 && simOver.SparTemperatureC(0) < 225.0; step++)
        {
            StepHoldingLoadFactor(simOver, targetG: 1.0, baseSpeedMs: 115.0, throttle: 0.75);
        }
        Assert.True(simOver.SparTemperatureC(0) >= 220.0);
        double peakTempC = simOver.SparMaxTemperatureC(0);
        simOver.AirframeDamage.ClearZoneFire(1);
        for (int step = 0; step < 240 * 90; step++)
        {
            StepHoldingLoadFactor(simOver, targetG: 1.0, baseSpeedMs: 115.0, throttle: 0.75);
        }
        Assert.True(simOver.SparTemperatureC(0) < 150.0, $"Extinguished spar should cool below 150 C (got {simOver.SparTemperatureC(0):F1} C).");
        Assert.True(simOver.SparMaxTemperatureC(0) >= peakTempC);
        double retainedKt = simOver.AirframeDamage.SparThermalStrengthFactor(0);
        Assert.True(retainedKt < 0.74, $"Overaged 2024-T3 must retain k_T < 0.74 after cooling (got {retainedKt:F3}).");

        _output.WriteLine($"Spitfire Mk IX burn-through: 3g={snap3gSec:F2}s (target 15-30s), 1g={snap1gSec:F2}s (target 45-90s), overaged cool T={simOver.SparTemperatureC(0):F1}C peak={peakTempC:F1}C kT={retainedKt:F3}");
    }

    // ---- 6. Wellington fabric burn-off vs geodetic lattice & wood vs delta-drevesina ----------

    [Fact]
    public void MaterialBurnThrough_WellingtonFabric10To25sVsGeodeticLattice_AndWoodVsDeltaDrevesina()
    {
        // Wellington Mk X (GeodeticFabric): fabric burns off in 10-25 s with aero drag/lift penalty while lattice holds >= 45 s!
        AircraftDefinition welly = Load("wellington-bx");
        var simWelly = new AircraftSimulator(welly, AircraftState.CreateAirborne(welly, 4000.0, 100.0));
        simWelly.SetGearAndFlaps(0.0, 0.0);
        double baselineDrag = simWelly.AirframeDamage.ParasiteDragIncrement();

        simWelly.AirframeDamage.IgniteZone(1, 0.85, FireClass.FuelTank);
        double fabricDoneSec = -1.0;
        double dragAtFabricDone = 0.0;
        double latticeSnapSec = -1.0;
        for (int step = 0; step < 240 * 130; step++)
        {
            StepHoldingLoadFactor(simWelly, targetG: 1.0, baseSpeedMs: 100.0, throttle: 0.80);
            double t = (step + 1) * Dt;
            if (fabricDoneSec < 0.0 && simWelly.FabricBurnFraction(0) >= 0.99)
            {
                fabricDoneSec = t;
                dragAtFabricDone = simWelly.AirframeDamage.ParasiteDragIncrement();
                Assert.False(simWelly.AirframeDamage.IsDetached(AirframePartId.WingInnerL),
                    "Geodetic alloy lattice must remain intact when fabric skin finishes burning off.");
                Assert.True(simWelly.AirframeDamage.HasAerodynamicOrControlDamage());
            }
            if (simWelly.AirframeDamage.IsDetached(AirframePartId.WingInnerL))
            {
                latticeSnapSec = t;
                break;
            }
        }
        Assert.InRange(fabricDoneSec, 10.0, 25.0);
        Assert.True(dragAtFabricDone >= baselineDrag + 0.025,
            $"Burned fabric must add large parasite drag increment (got {dragAtFabricDone:F4}).");
        Assert.True(latticeSnapSec >= 45.0 && latticeSnapSec <= 125.0,
            $"Wellington geodetic metal lattice must hold >= 45 s (snapped at {latticeSnapSec:F2} s; final T_spar={simWelly.SparTemperatureC(0):F1}C, kT={simWelly.AirframeDamage.SparThermalStrengthFactor(0):F3}, RcombL={simWelly.LastStructuralLoad.LeftInnerRatioRComb:F3}, fatL={simWelly.LastStructuralLoad.LeftWingFatigue:F3}, G={simWelly.Telemetry.LoadFactorG:F2}, Z1={simWelly.AirframeDamage.ZoneFire(1):F2}, f1={simWelly.AirframeDamage.TankFuelFraction(1):F2}).");

        // WoodMonocoque (Mosquito) vs Lavochkin delta-drevesina (La-5FN: 1.5x slower pyrolysis).
        Assert.Equal(1.50,
            AirframeFireModel.SparThermalCapacitanceScale(StructuralArchetype.WoodMonocoque, deltaDrevesina: true)
            / AirframeFireModel.SparThermalCapacitanceScale(StructuralArchetype.WoodMonocoque, deltaDrevesina: false),
            precision: 6);
        AircraftDefinition mossie = Load("mosquito-fb6");
        AircraftDefinition la5 = Load("la5fn");
        var simMos = new AircraftSimulator(mossie, AircraftState.CreateAirborne(mossie, 1500.0, 115.0));
        var simLa5 = new AircraftSimulator(la5, AircraftState.CreateAirborne(la5, 1500.0, 115.0));
        simMos.SetGearAndFlaps(0.0, 0.0);
        simLa5.SetGearAndFlaps(0.0, 0.0);
        simMos.AirframeDamage.IgniteZone(1, 0.85, FireClass.FuelTank);
        simLa5.AirframeDamage.IgniteZone(1, 0.85, FireClass.FuelTank);

        double mosWeakSec = -1.0, la5WeakSec = -1.0;
        for (int step = 0; step < 240 * 50 && (mosWeakSec < 0.0 || la5WeakSec < 0.0); step++)
        {
            double t = (step + 1) * Dt;
            if (mosWeakSec < 0.0)
            {
                StepHoldingLoadFactor(simMos, 1.0, 115.0, 0.75);
                if (simMos.AirframeDamage.SparThermalStrengthFactor(0) <= 0.50) mosWeakSec = t;
            }
            if (la5WeakSec < 0.0)
            {
                StepHoldingLoadFactor(simLa5, 1.0, 115.0, 0.75);
                if (simLa5.AirframeDamage.SparThermalStrengthFactor(0) <= 0.50) la5WeakSec = t;
            }
        }
        Assert.InRange(mosWeakSec, 15.0, 45.0);
        double deltaRatio = la5WeakSec / mosWeakSec;
        Assert.InRange(deltaRatio, 1.40, 1.60);

        _output.WriteLine($"Wellington fabric={fabricDoneSec:F2}s (drag={dragAtFabricDone:F4}), latticeSnap={latticeSnapSec:F2}s | Wood kT<=0.50: Mosquito={mosWeakSec:F2}s vs La-5FN(deltaDrevesina)={la5WeakSec:F2}s (ratio={deltaRatio:F2}x)");
    }

    // ---- 7. Historical countermeasures & anti-exploit dive blowout vs fanning -----------------

    [Fact]
    public void Countermeasures_FighterNoOp_AntiExploitDiveBlowoutVsFanning_AndLancasterB17Bottles()
    {
        // A. Single-engine fighter (Spitfire Mk IX): 0 bottles -> Controls.Extinguish is a deterministic no-op!
        AircraftDefinition spit = Load("spitfire-mk9");
        var simNoExt = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 100.0));
        var simWithExt = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 100.0));
        Assert.Equal(ExtinguisherType.None, simNoExt.ExtinguisherType);
        Assert.Equal((byte)0, simNoExt.EngineExtinguisherChargesAt(0));
        simNoExt.AirframeDamage.IgniteEngine(0, 0.75, FireClass.EngineOilFuel);
        simWithExt.AirframeDamage.IgniteEngine(0, 0.75, FireClass.EngineOilFuel);
        for (int i = 0; i < 240 * 4; i++)
        {
            simNoExt.Step(new Controls(Throttle: 0.75, Mixture: 0.90, GearDown: 0.0, Extinguish: false), Dt);
            simWithExt.Step(new Controls(Throttle: 0.75, Mixture: 0.90, GearDown: 0.0, Extinguish: true, EngineExtinguishMask: 0x01), Dt);
        }
        Assert.Equal(simNoExt.AirframeDamage.EngineFireIntensity(0), simWithExt.AirframeDamage.EngineFireIntensity(0));
        Assert.True(simWithExt.AirframeDamage.EngineFireIntensity(0) > 0.70);

        // B. Anti-exploit Damköhler dive blowout: 140 m/s IAS with fuel cut extinguishes external fire (FireExtinguishedByBlowout),
        //    whereas 140 m/s IAS on active PressurizedFuelLine fans spar heating by >= 35% and NEVER blows out!
        var simBlowout = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 155.0));
        simBlowout.SetGearAndFlaps(0.0, 0.0);
        simBlowout.AirframeDamage.IgniteZone(1, 0.75, FireClass.FuelTank);
        for (int i = 0; i < 240 * 5; i++)
        {
            // Keep TAS ~ 155 m/s at 1.5 km -> IAS ~ 143 m/s!
            double spd = simBlowout.State.VelocityEnu.Length;
            if (spd > 1.0) simBlowout.State.VelocityEnu = simBlowout.State.VelocityEnu * (155.0 / spd);
            simBlowout.Step(new Controls(Throttle: 0.0, Mixture: 0.0, GearDown: 0.0, FuelShutoffMask: 0x01), Dt);
        }
        Assert.Equal(0.0, simBlowout.AirframeDamage.ZoneFire(1));
        Assert.Equal(0.0, simBlowout.Damage.Fire);
        Assert.True((simBlowout.AirframeDamage.ConsumeEvents() & AirframeDamageEventFlags.FireExtinguishedByBlowout) != 0);

        var simCruiseLine = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 86.0));
        var simDiveLine = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 155.0));
        simCruiseLine.SetGearAndFlaps(0.0, 0.0);
        simDiveLine.SetGearAndFlaps(0.0, 0.0);
        simCruiseLine.AirframeDamage.IgniteZone(1, 0.85, FireClass.PressurizedFuelLine);
        simDiveLine.AirframeDamage.IgniteZone(1, 0.85, FireClass.PressurizedFuelLine);
        double tStartCruise = simCruiseLine.SparTemperatureC(0);
        double tStartDive = simDiveLine.SparTemperatureC(0);
        for (int i = 0; i < 240 * 5; i++)
        {
            double sc = simCruiseLine.State.VelocityEnu.Length;
            if (sc > 1.0) simCruiseLine.State.VelocityEnu = simCruiseLine.State.VelocityEnu * (86.0 / sc);
            double sd = simDiveLine.State.VelocityEnu.Length;
            if (sd > 1.0) simDiveLine.State.VelocityEnu = simDiveLine.State.VelocityEnu * (155.0 / sd);
            simCruiseLine.Step(new Controls(Throttle: 0.80, Mixture: 0.90, GearDown: 0.0), Dt);
            simDiveLine.Step(new Controls(Throttle: 0.80, Mixture: 0.90, GearDown: 0.0), Dt);
        }
        Assert.True(simDiveLine.AirframeDamage.ZoneFire(1) > 0.80, "Active pressurized fuel-line fire must NOT blow out in a 140 m/s dive.");
        double cruiseDeltaT = simCruiseLine.SparTemperatureC(0) - tStartCruise;
        double diveDeltaT = simDiveLine.SparTemperatureC(0) - tStartDive;
        double fanGainPct = (diveDeltaT / cruiseDeltaT - 1.0) * 100.0;
        Assert.True(fanGainPct >= 35.0,
            $"Diving at 140 m/s IAS on active pressurized fuel-line fire must increase spar heating >= 35% (got +{fanGainPct:F1}%).");

        // Also verify 140 m/s IAS dive fans an active open-cowl nose-engine fire's steel firewall heating >= 35%!
        var simNoseCruise = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 86.0));
        var simNoseDive = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 155.0));
        simNoseCruise.SetGearAndFlaps(0.0, 0.0);
        simNoseDive.SetGearAndFlaps(0.0, 0.0);
        simNoseCruise.AirframeDamage.IgniteEngine(0, 0.85, FireClass.EngineOilFuel);
        simNoseDive.AirframeDamage.IgniteEngine(0, 0.85, FireClass.EngineOilFuel);
        double fwStartCruise = simNoseCruise.FirewallTemperatureC(0);
        double fwStartDive = simNoseDive.FirewallTemperatureC(0);
        for (int i = 0; i < 240 * 5; i++)
        {
            double sc = simNoseCruise.State.VelocityEnu.Length;
            if (sc > 1.0) simNoseCruise.State.VelocityEnu = simNoseCruise.State.VelocityEnu * (86.0 / sc);
            double sd = simNoseDive.State.VelocityEnu.Length;
            if (sd > 1.0) simNoseDive.State.VelocityEnu = simNoseDive.State.VelocityEnu * (155.0 / sd);
            simNoseCruise.Step(new Controls(Throttle: 0.80, Mixture: 0.90, GearDown: 0.0, Radiator: 1.0), Dt);
            simNoseDive.Step(new Controls(Throttle: 0.80, Mixture: 0.90, GearDown: 0.0, Radiator: 1.0), Dt);
        }
        Assert.True(simNoseDive.AirframeDamage.EngineFireIntensity(0) > 0.80, "Open-cowl internal engine fire must NOT blow out in a 140 m/s dive.");
        double fwCruiseDelta = simNoseCruise.FirewallTemperatureC(0) - fwStartCruise;
        double fwDiveDelta = simNoseDive.FirewallTemperatureC(0) - fwStartDive;
        double fwFanGainPct = (fwDiveDelta / fwCruiseDelta - 1.0) * 100.0;
        Assert.True(fwFanGainPct >= 35.0,
            $"Diving at 140 m/s IAS on open-cowl nose-engine fire must fan firewall heating >= 35% (got +{fwFanGainPct:F1}%).");

        // C. Lancaster B.I Graviner MethylBromide (2 bottles/engine): proper drill extinguishes (2 -> 1); bad drill fails!
        AircraftDefinition lanc = Load("lancaster-b1");
        var simLancGood = new AircraftSimulator(lanc, AircraftState.CreateAirborne(lanc, 1500.0, 112.0));
        simLancGood.SetGearAndFlaps(0.0, 0.0);
        Assert.Equal(ExtinguisherType.MethylBromide, simLancGood.ExtinguisherType);
        Assert.Equal((byte)2, simLancGood.EngineExtinguisherChargesAt(0));
        simLancGood.AirframeDamage.IgniteEngine(0, 0.90, FireClass.EngineOilFuel);
        for (int i = 0; i < 240 * 4; i++)
        {
            double s = simLancGood.State.VelocityEnu.Length;
            if (s > 1.0) simLancGood.State.VelocityEnu = simLancGood.State.VelocityEnu * (112.0 / s);
            simLancGood.Step(new Controls(
                Throttle: 0.65, Mixture: 0.85, GearDown: 0.0,
                Radiator: 0.0, FuelShutoffMask: 0x01, EngineExtinguishMask: 0x01), Dt);
        }
        Assert.Equal(0.0, simLancGood.AirframeDamage.EngineFireIntensity(0));
        Assert.Equal(0.0, simLancGood.Damage.Fire);
        Assert.Equal((byte)1, simLancGood.EngineExtinguisherChargesAt(0));
        Assert.True((simLancGood.AirframeDamage.ConsumeEvents() & AirframeDamageEventFlags.FireExtinguishedByAgent) != 0);

        var simLancBad = new AircraftSimulator(lanc, AircraftState.CreateAirborne(lanc, 1500.0, 125.0));
        simLancBad.SetGearAndFlaps(0.0, 0.0);
        simLancBad.AirframeDamage.IgniteEngine(0, 0.90, FireClass.EngineOilFuel);
        for (int i = 0; i < 240 * 4; i++)
        {
            double s = simLancBad.State.VelocityEnu.Length;
            if (s > 1.0) simLancBad.State.VelocityEnu = simLancBad.State.VelocityEnu * (125.0 / s);
            simLancBad.Step(new Controls(
                Throttle: 0.85, Mixture: 0.90, GearDown: 0.0,
                Radiator: 1.0, FuelShutoffMask: 0, EngineExtinguishMask: 0x01), Dt);
        }
        Assert.Equal((byte)1, simLancBad.EngineExtinguisherChargesAt(0));
        Assert.True(simLancBad.AirframeDamage.EngineFireIntensity(0) > 0.30,
            "Discharging 1 Graviner bottle with open cowl and fuel ON > 100 m/s must fail to extinguish.");

        // D. Cowl-flap & propeller-feathering ratios + B-17G CO2 drill.
        double airOpen = AirframeFireModel.ComputeEngineAirflowFactor(cowlOpen01: 1.0, iasMs: 100.0, feathered: false);
        double airClosed = AirframeFireModel.ComputeEngineAirflowFactor(cowlOpen01: 0.0, iasMs: 100.0, feathered: false);
        double airFeath = AirframeFireModel.ComputeEngineAirflowFactor(cowlOpen01: 1.0, iasMs: 100.0, feathered: true);
        Assert.InRange(1.0 - airClosed / airOpen, 0.50, 0.65);
        Assert.Equal(0.40, 1.0 - airFeath / airOpen, precision: 6);
        double etaOpenLow = AirframeFireModel.ComputeExtinguisherEffectiveness(ExtinguisherType.MethylBromide, 1.0, 40.0, true, false, false);
        double etaClosedLow = AirframeFireModel.ComputeExtinguisherEffectiveness(ExtinguisherType.MethylBromide, 0.0, 40.0, true, false, false);
        Assert.Equal(2.0, etaClosedLow / etaOpenLow, precision: 6);

        AircraftDefinition b17 = Load("b17g");
        var simB17 = new AircraftSimulator(b17, AircraftState.CreateAirborne(b17, 1500.0, 100.0));
        simB17.SetGearAndFlaps(0.0, 0.0);
        simB17.AirframeDamage.IgniteEngine(0, 0.90, FireClass.EngineOilFuel);
        simB17.SetEngineFeathered(0, true);
        for (int i = 0; i < 240 * 4; i++)
        {
            simB17.Step(new Controls(
                Throttle: 0.65, Mixture: 0.85, GearDown: 0.0,
                Radiator: 0.0, FuelShutoffMask: 0x01, Extinguish: true), Dt);
        }
        Assert.Equal(0.0, simB17.AirframeDamage.EngineFireIntensity(0));
        Assert.Equal((byte)1, simB17.EngineExtinguisherChargesAt(0));
        Assert.True((simB17.AirframeDamage.ConsumeEvents() & AirframeDamageEventFlags.FireExtinguishedByAgent) != 0);

        _output.WriteLine($"Dive fanning: wing=+{fanGainPct:F1}% (dT {cruiseDeltaT:F1}C vs {diveDeltaT:F1}C), nose-firewall=+{fwFanGainPct:F1}% (dT {fwCruiseDelta:F1}C vs {fwDiveDelta:F1}C) | Lancaster good bottles={simLancGood.EngineExtinguisherChargesAt(0)} I={simLancGood.AirframeDamage.EngineFireIntensity(0):F2} vs bad I={simLancBad.AirframeDamage.EngineFireIntensity(0):F2}");
    }

    // ---- 8. Steel firewall breach, Zone 0 cockpit lethality, sideslip & ammo cook-off ---------

    [Fact]
    public void SteelFirewallBreach_Zone0CockpitLethality_SideslipDeflection_AndStaggeredAmmoCookOff()
    {
        AircraftDefinition spit = Load("spitfire-mk9");
        AircraftDefinition bf109 = Load("bf109-g6");
        AmmunitionCatalogue ammo = LoadAmmoCatalogue();

        // A0. Steel firewall behind nose engine (Spitfire Mk IX): holds 60-180 s, breaches with FirewallBreached -> CockpitSmoke -> Wounded -> Killed.
        var simFw = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 3000.0, 110.0));
        simFw.SetGearAndFlaps(0.0, 0.0);
        simFw.AirframeDamage.IgniteEngine(0, 0.90, FireClass.EngineOilFuel);
        double fwBreachSec = -1.0;
        double fwWoundSec = -1.0;
        double fwKillSec = -1.0;
        bool sawFwEvent = false;
        for (int step = 0; step < 240 * 210; step++)
        {
            StepHoldingLoadFactor(simFw, 1.0, 110.0, 0.75);
            double t = (step + 1) * Dt;
            if (fwBreachSec < 0.0 && simFw.FirewallIntegrityAt(0) <= 0.0)
            {
                fwBreachSec = t;
            }
            if ((simFw.AirframeDamage.ConsumeEvents() & AirframeDamageEventFlags.FirewallBreached) != 0)
            {
                sawFwEvent = true;
            }
            if (fwWoundSec < 0.0 && simFw.AirframeDamage.Pilot == PilotCondition.Wounded) fwWoundSec = t;
            if (fwKillSec < 0.0 && simFw.AirframeDamage.Pilot == PilotCondition.Killed)
            {
                fwKillSec = t;
                break;
            }
        }
        Assert.InRange(fwBreachSec, 60.0, 180.0);
        Assert.True(sawFwEvent, "Expected FirewallBreached event when nose steel firewall fails.");
        Assert.True(simFw.AirframeDamage.IsEquipmentFailed(EquipmentFailureFlags.CockpitSmoke));
        Assert.True(fwWoundSec > 0.0 && fwKillSec > fwWoundSec);

        // A. Zone 0 fighter fuselage fire kills pilot inside 15–45 s!
        var simZone0 = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1000.0, 110.0));
        simZone0.SetGearAndFlaps(0.0, 0.0);
        simZone0.AirframeDamage.IgniteZone(0, 0.85, FireClass.FuelTank);
        double woundedSec = -1.0, killedSec = -1.0;
        for (int step = 0; step < 240 * 50; step++)
        {
            StepHoldingLoadFactor(simZone0, 1.0, 110.0, 0.70);
            double t = (step + 1) * Dt;
            if (woundedSec < 0.0 && simZone0.AirframeDamage.Pilot == PilotCondition.Wounded) woundedSec = t;
            if (killedSec < 0.0 && simZone0.AirframeDamage.Pilot == PilotCondition.Killed)
            {
                killedSec = t;
                break;
            }
        }
        Assert.True(simZone0.AirframeDamage.IsEquipmentFailed(EquipmentFailureFlags.CockpitSmoke));
        Assert.True(woundedSec > 0.0 && woundedSec < killedSec);
        Assert.InRange(killedSec, 15.0, 45.0);

        // B. Sideslip plume deflection: slipping away cuts heat flux 50-70%, slipping into fuselage increases it!
        double psiAway = AirframeFireModel.ComputeSideslipPlumeFactor(+10.0 * DeterministicMath.DegToRad, side: -1);
        double psiInto = AirframeFireModel.ComputeSideslipPlumeFactor(-10.0 * DeterministicMath.DegToRad, side: -1);
        Assert.Equal(0.30, psiAway, precision: 6);
        Assert.Equal(1.35, psiInto, precision: 6);

        var stSlipAway = new AirframeDamageState(1);
        var stSlipNone = new AirframeDamageState(1);
        var stSlipInto = new AirframeDamageState(1);
        stSlipAway.IgniteZone(1, 0.85, FireClass.FuelTank);
        stSlipNone.IgniteZone(1, 0.85, FireClass.FuelTank);
        stSlipInto.IgniteZone(1, 0.85, FireClass.FuelTank);
        FireFlightContext ctxAway = FireFlightContext.CreateDefault(false, 400.0);
        ctxAway = new FireFlightContext(
            ctxAway.AmbientPressurePa, ctxAway.AmbientTempC, ctxAway.AirDensityRatio, ctxAway.IasMs,
            betaRad: +10.0 * DeterministicMath.DegToRad, ctxAway.RemainingFuelKg,
            false, 0, 0, 0, 0, 0, 0.5, 0.5, 0.5, 0.5, 350, 350, 350, 350, 0, 0, 0, 0);
        FireFlightContext ctxNone = FireFlightContext.CreateDefault(false, 400.0);
        FireFlightContext ctxInto = new FireFlightContext(
            ctxNone.AmbientPressurePa, ctxNone.AmbientTempC, ctxNone.AirDensityRatio, ctxNone.IasMs,
            betaRad: -10.0 * DeterministicMath.DegToRad, ctxNone.RemainingFuelKg,
            false, 0, 0, 0, 0, 0, 0.5, 0.5, 0.5, 0.5, 350, 350, 350, 350, 0, 0, 0, 0);
        for (int i = 0; i < 240 * 10; i++)
        {
            stSlipAway.StepFireAndThermals(Dt, in ctxAway);
            stSlipNone.StepFireAndThermals(Dt, in ctxNone);
            stSlipInto.StepFireAndThermals(Dt, in ctxInto);
        }
        double dTAway = stSlipAway.SparTemperatureC(0) - 15.0;
        double dTNone = stSlipNone.SparTemperatureC(0) - 15.0;
        double dTInto = stSlipInto.SparTemperatureC(0) - 15.0;
        Assert.InRange(1.0 - dTAway / dTNone, 0.55, 0.75);
        Assert.True(dTInto > dTNone * 1.25);

        // C. Staggered ammo cook-off: British cordite (165 C) cooks off earlier than German nitrocellulose (185 C),
        //    drains live rounds from WeaponSystem, emits AmmoCookOff, and 20 mm HEI damages hosting wing!
        var simSpitAmmo = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 110.0), ammoCatalogue: ammo);
        var simBfAmmo = new AircraftSimulator(bf109, AircraftState.CreateAirborne(bf109, 1500.0, 110.0), ammoCatalogue: ammo);
        simSpitAmmo.SetGearAndFlaps(0.0, 0.0);
        simBfAmmo.SetGearAndFlaps(0.0, 0.0);
        int spitStartAmmo = simSpitAmmo.Weapons.TotalAmmo;
        int bfStartAmmo = simBfAmmo.Weapons.TotalAmmo;
        double spitStartWingIntegrity = simSpitAmmo.AirframeDamage.GetIntegrity(AirframePartId.WingInnerL);

        // Spitfire has 20 mm Hispano + .303 in left wing (Zone 1 -> bank 0); Bf 109G-6 has nose guns (Zone 0 -> bank 2).
        simSpitAmmo.AirframeDamage.IgniteZone(1, 0.85, FireClass.FuelTank);
        simBfAmmo.AirframeDamage.IgniteZone(0, 0.85, FireClass.FuelTank);

        double spitFirstCookSec = -1.0, bfFirstCookSec = -1.0;
        for (int step = 0; step < 240 * 35; step++)
        {
            double t = (step + 1) * Dt;
            StepHoldingLoadFactor(simSpitAmmo, 1.0, 110.0, 0.75);
            StepHoldingLoadFactor(simBfAmmo, 1.0, 110.0, 0.75);

            if (spitFirstCookSec < 0.0 && (simSpitAmmo.AirframeDamage.ConsumeEvents() & AirframeDamageEventFlags.AmmoCookOff) != 0)
            {
                spitFirstCookSec = t;
            }
            if (bfFirstCookSec < 0.0 && (simBfAmmo.AirframeDamage.ConsumeEvents() & AirframeDamageEventFlags.AmmoCookOff) != 0)
            {
                bfFirstCookSec = t;
            }
        }
        Assert.True(spitFirstCookSec > 0.0 && bfFirstCookSec > 0.0,
            $"Both aircraft must cook off ammo (Spit={spitFirstCookSec:F2}s, Bf109={bfFirstCookSec:F2}s).");
        Assert.True(spitFirstCookSec < bfFirstCookSec,
            $"British cordite (165 C) must cook off earlier than German nitrocellulose (185 C): Spit={spitFirstCookSec:F2}s vs Bf109={bfFirstCookSec:F2}s");
        Assert.True(simSpitAmmo.Weapons.TotalAmmo < spitStartAmmo, "Ammo cook-off must drain live rounds in WeaponSystem.");
        Assert.True(simBfAmmo.Weapons.TotalAmmo < bfStartAmmo, "Ammo cook-off must drain live rounds in WeaponSystem.");
        Assert.True(simSpitAmmo.AirframeDamage.GetIntegrity(AirframePartId.WingInnerL) < spitStartWingIntegrity - 0.10,
            "20 mm HEI cook-off in Spitfire wing bay must inflict sympathetic blast damage to WingInnerL.");

        _output.WriteLine($"Firewall breach={fwBreachSec:F2}s (wound={fwWoundSec:F2}s kill={fwKillSec:F2}s) | Zone 0 cockpit: wounded={woundedSec:F2}s killed={killedSec:F2}s | Sideslip dT away={dTAway:F1}C none={dTNone:F1}C into={dTInto:F1}C | Cook-off: cordite={spitFirstCookSec:F2}s vs NC={bfFirstCookSec:F2}s");
    }

    // ---- 9. Zero-allocation hot path & twin-run bit-identity ----------------------------------

    [Fact]
    public void MultiZoneFireExtinguisherAndCookOff_StepAllocatesZeroBytes_AndIsBitIdentical()
    {
        AircraftDefinition spit = Load("spitfire-mk9");
        AircraftDefinition lanc = Load("lancaster-b1");
        AmmunitionCatalogue ammo = LoadAmmoCatalogue();

        AircraftSimulator BuildHotSpitfire()
        {
            var s = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 115.0), ammoCatalogue: ammo);
            s.SetGearAndFlaps(0.0, 0.0);
            s.AirframeDamage.IgniteEngine(0, 0.85, FireClass.EngineOilFuel);
            s.AirframeDamage.IgniteZone(1, 0.85, FireClass.PressurizedFuelLine);
            return s;
        }

        AircraftSimulator BuildHotLancaster()
        {
            var s = new AircraftSimulator(lanc, AircraftState.CreateAirborne(lanc, 1500.0, 105.0), ammoCatalogue: ammo);
            s.SetGearAndFlaps(0.0, 0.0);
            s.AirframeDamage.IgniteEngine(0, 0.90, FireClass.EngineOilFuel);
            s.AirframeDamage.IgniteZone(1, 0.80, FireClass.FuelTank);
            s.TriggerEngineExtinguisher(0);
            return s;
        }

        var cSpit = new Controls(Throttle: 0.80, Mixture: 0.90, GearDown: 0.0, Radiator: 0.4);
        var cLanc = new Controls(Throttle: 0.65, Mixture: 0.85, GearDown: 0.0, Radiator: 0.0, FuelShutoffMask: 0x01);

        // Warm up JIT for full fire + extinguisher + ammo cook-off path (> 22 s on Spitfire reaches cook-off!).
        AircraftSimulator warmSpit = BuildHotSpitfire();
        AircraftSimulator warmLanc = BuildHotLancaster();
        for (int i = 0; i < 240 * 24; i++)
        {
            warmSpit.Step(cSpit, Dt);
            warmLanc.Step(cLanc, Dt);
        }

        // Measure zero allocations across simultaneous multi-zone fires, active extinguisher discharge, and ammo cook-off!
        AircraftSimulator probeSpit = BuildHotSpitfire();
        AircraftSimulator probeLanc = BuildHotLancaster();
        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () =>
            {
                probeSpit = BuildHotSpitfire();
                probeLanc = BuildHotLancaster();
            },
            body: () =>
            {
                for (int i = 0; i < 240 * 24; i++)
                {
                    probeSpit.Step(cSpit, Dt);
                    probeLanc.Step(cLanc, Dt);
                }
            });
        Assert.Equal(0L, allocated);

        // Twin-run bit-identical determinism check.
        AircraftSimulator runA = BuildHotSpitfire();
        AircraftSimulator runB = BuildHotSpitfire();
        for (int i = 0; i < 240 * 25; i++)
        {
            runA.Step(cSpit, Dt);
            runB.Step(cSpit, Dt);
        }
        Assert.Equal(runA.State.StateHash(), runB.State.StateHash());
        Assert.Equal(runA.SparTemperatureC(0), runB.SparTemperatureC(0));
        Assert.Equal(runA.CockpitTemperatureC, runB.CockpitTemperatureC);
        Assert.Equal(runA.AmmoBankTemperatureC(0), runB.AmmoBankTemperatureC(0));
        Assert.Equal(runA.Weapons.TotalAmmo, runB.Weapons.TotalAmmo);
        Assert.Equal(runA.AirframeDamage.ConsumeEvents(), runB.AirframeDamage.ConsumeEvents());
    }
}
