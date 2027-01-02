using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Propulsion;

namespace IronSkies.FlightModel.Tests;

public sealed class FluidLeaksAndEngineThermalsTests
{
    private const double Dt = 1.0 / 240.0;

    private static string AircraftRoot => Path.Combine(AppContext.BaseDirectory, "aircraft");

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, id));

    private static string[] AllAircraftIds() =>
        Directory.GetDirectories(AircraftRoot)
            .Select(Path.GetFileName)
            .Where(name => !string.IsNullOrEmpty(name) && File.Exists(Path.Combine(AircraftRoot, name!, "aircraft.json")))
            .OrderBy(name => name, StringComparer.Ordinal)
            .ToArray()!;

    private static IReadOnlyDictionary<string, StoreDefinition> LoadStores() =>
        StoreLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"))
            .ToDictionary(s => s.Id, StringComparer.Ordinal);

    private static LoadoutDefinition LoadLoadout(string aircraftId, string loadoutName)
    {
        LoadoutDefinition[] all = LoadoutLoader.LoadFromDirectory(Path.Combine(AircraftRoot, aircraftId));
        return all.First(l => string.Equals(l.Name, loadoutName, StringComparison.Ordinal));
    }

    private static Projectile MakeAp792Round() => new()
    {
        Velocity = new Vec3(0.0, -760.0, 0.0),
        MuzzleSpeedMs = 760.0,
        Damage = 4.5,
        CaliberMm = 7.92,
        Kind = AmmunitionKind.ArmorPiercing,
        PenetrationMmRha = 11.0,
    };

    // ---- 1. Fleet classification, fuelTanks[] & phantom wing-tank removal ---------------------

    [Fact]
    public void Fleet47_ExplicitCoolingPropGovernorFuelTanks_AndNoMisclassification()
    {
        string[] ids = AllAircraftIds();
        Assert.Equal(61, ids.Length);

        var expectedRadials = new HashSet<string>(StringComparer.Ordinal)
        {
            "a20g", "a6m2", "a6m5", "b17g", "b24j", "b26b", "c47", "cr42", "d3a1", "fw190-a8", "g4m1", "halifax-b3", "hs129", "ju52-3m",
            "i16", "ki43", "la5fn", "la7", "p47b", "p47d-25", "po2", "fokker-dr1", "nieuport-17", "sopwith-triplane", "sopwith-camel", "b25j", "il4", "sm79", "tu2", "wellington-bx",
        };
        var expectedSabres = new HashSet<string>(StringComparer.Ordinal) { "typhoon-1b", "tempest-v" };
        var expectedJets = new HashSet<string>(StringComparer.Ordinal) { "ar234-b2", "me262-a1a", "ho229-v3" };
        var expectedFuselageOnly = new HashSet<string>(StringComparer.Ordinal)
        {
            "ar234-b2", "bf109-f2", "bf109-g6", "bf109-k4", "cr42", "fw190-a8", "fw190-d9",
            "i16", "il2m3", "me262-a1a", "p47b", "p47d-25", "po2", "fokker-dr1", "albatros-dva", "nieuport-17", "sopwith-triplane", "sopwith-camel", "spitfire-mk2a", "spitfire-mk9",
        };

        foreach (string id in ids)
        {
            AircraftDefinition d = Load(id);
            Assert.NotNull(d.CoolingType);
            Assert.NotNull(d.PropGovernorType);
            Assert.NotNull(d.FuelType);
            Assert.NotNull(d.FuelTanks);
            Assert.NotEmpty(d.FuelTanks!);

            double sumInitial = d.FuelTanks!.Sum(t => t.InitialKg);
            Assert.True(System.Math.Abs(sumInitial - d.FuelMassKg) <= 1e-3,
                $"{id}: fuelTanks sum {sumInitial:F3} != fuelMassKg {d.FuelMassKg:F3}");

            EngineDefinition e0 = d.EngineUnits[0];
            if (expectedRadials.Contains(id))
            {
                Assert.Equal(CoolingType.AirRadial, e0.CoolingType);
            }
            else if (expectedSabres.Contains(id))
            {
                Assert.Equal(CoolingType.Liquid, e0.CoolingType);
            }
            else if (expectedJets.Contains(id))
            {
                Assert.Equal(CoolingType.AxialJet, e0.CoolingType);
                Assert.Equal(PropGovernorType.None, e0.PropGovernorType);
                Assert.Equal(FuelType.J2Kerosene, e0.FuelType);
            }
            else if (id == "me163-b1a")
            {
                Assert.Equal(CoolingType.Rocket, e0.CoolingType);
                Assert.Equal(PropGovernorType.None, e0.PropGovernorType);
                Assert.Equal(FuelType.HypergolicRocket, e0.FuelType);
            }
            else
            {
                Assert.Equal(CoolingType.Liquid, e0.CoolingType);
            }

            AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(d);
            bool hasWingTankVol = layout.Volumes.Any(v =>
                v.PartId is AirframePartId.FuelTankWingL or AirframePartId.FuelTankWingR);
            if (expectedFuselageOnly.Contains(id))
            {
                Assert.False(hasWingTankVol, $"{id}: fuselage-only aircraft must have zero FuelTankWingL/R volumes");
            }
        }

        // All 8 previously misclassified radials must never leak coolant under engine fluid damage.
        string[] previouslyMisclassified = { "a20g", "b17g", "b24j", "b26b", "c47", "fw190-a8", "hs129", "ju52-3m" };
        foreach (string id in previouslyMisclassified)
        {
            AircraftDefinition d = Load(id);
            AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(d);
            var dmg = new AirframeDamageState(d.EngineCount);
            dmg.ConfigureAircraftTopology(d, layout);
            dmg.DamageEngineFluid(0, coolantLeakRate: 0.08, oilLeakRate: 0.02);
            Assert.Equal(0.0, dmg.EngineCoolantLeakRateAt(0));
            Assert.Equal(CoolantBreachType.None, dmg.EngineCoolantBreachAt(0));
            Assert.True(dmg.EngineOilLeakRateAt(0) > 0.0);
        }
    }

    // ---- 2. Subsystem hitboxes, propeller/gear & active drop-tank ballistic routing -----------

    [Fact]
    public void SubSystemHitboxes_RouteRadiatorAndDropTankHits_AndKeep32CanonicalParts()
    {
        Assert.Equal(32, AirframePartHierarchy.PartCount);

        AircraftDefinition spit = Load("spitfire-mk9");
        AirframeHitboxLayout spitLayout = AirframeHitboxLayout.FromDefinition(spit);
        Assert.Contains(spitLayout.Volumes, v => v.PartId == AirframePartId.Propeller0);
        Assert.Contains(spitLayout.Volumes, v => v.PartId == AirframePartId.GearMainL);
        Assert.Contains(spitLayout.Volumes, v => v.PartId == AirframePartId.GearMainR);
        Assert.Contains(spitLayout.Volumes, v => v.PartId == AirframePartId.GearTailOrNose);
        Assert.Contains(spitLayout.SubSystemVolumes, v => v.SubSystem == DamageSubSystem.Radiator);
        Assert.Contains(spitLayout.SubSystemVolumes, v => v.SubSystem == DamageSubSystem.CoolantHeader);
        Assert.Contains(spitLayout.SubSystemVolumes, v => v.SubSystem == DamageSubSystem.OilCooler);
        Assert.Contains(spitLayout.SubSystemVolumes, v => v.SubSystem == DamageSubSystem.OilTank);

        // Radials have OilCooler + OilTank, zero Radiator or CoolantHeader.
        AircraftDefinition p47 = Load("p47d-25");
        AirframeHitboxLayout p47Layout = AirframeHitboxLayout.FromDefinition(p47);
        Assert.DoesNotContain(p47Layout.SubSystemVolumes, v =>
            v.SubSystem is DamageSubSystem.Radiator or DamageSubSystem.CoolantHeader);
        Assert.Contains(p47Layout.SubSystemVolumes, v => v.SubSystem == DamageSubSystem.OilCooler);
        Assert.Contains(p47Layout.SubSystemVolumes, v => v.SubSystem == DamageSubSystem.OilTank);

        // Ballistic shot through Spitfire Radiator subsystem opens radiator coolant breach cleanly.
        Projectile round792 = MakeAp792Round();
        DamagePartVolume radVol = spitLayout.SubSystemVolumes.First(v => v.SubSystem == DamageSubSystem.Radiator);
        var spitDmg = new AirframeDamageState(1);
        spitDmg.ConfigureAircraftTopology(spit, spitLayout);
        var rng = new DeterministicRandom(42UL);
        bool hitRad = BallisticHitResolver.ResolveProjectileHit(
            radVol.CenterBody + new Vec3(0.0, 2.0, 0.0),
            radVol.CenterBody - new Vec3(0.0, 2.0, 0.0),
            round792, Vec3.Zero, Quat.Identity, spitLayout, spitDmg, ref rng, out _);
        Assert.True(hitRad);
        Assert.Equal(CoolantBreachType.Radiator, spitDmg.EngineCoolantBreachAt(0));
        Assert.False(spitDmg.IsEngineCoolantPressurized(0));
        Assert.True(spitDmg.EngineCoolantLeakRateAt(0) > 0.0);

        // Ballistic shot through active P-51D external drop tank punctures & leaks it without self-sealing.
        AircraftDefinition p51 = Load("p51d-25");
        IReadOnlyDictionary<string, StoreDefinition> catalogue = LoadStores();
        LoadoutDefinition dropLoadout = LoadLoadout("p51d-25", "2x75gal");
        var stores = new StoreSystem(dropLoadout, catalogue);
        AirframeHitboxLayout p51Layout = AirframeHitboxLayout.FromDefinition(p51);
        var p51Dmg = new AirframeDamageState(1);
        p51Dmg.ConfigureAircraftTopology(p51, p51Layout);
        Assert.True(stores.TryGetActiveDropTankVolume(0, out Vec3 dtCenter, out _, out double dtInitialKg));
        Assert.True(dtInitialKg > 100.0);

        bool hitDrop = BallisticHitResolver.ResolveProjectileHit(
            dtCenter + new Vec3(0.0, 0.0, 1.5),
            dtCenter - new Vec3(0.0, 0.0, 1.5),
            round792, Vec3.Zero, Quat.Identity, p51Layout, p51Dmg, ref rng, out _, stores: stores);
        Assert.True(hitDrop);
        Assert.True(stores.DropTankLeakAreaCm2At(0) > 0.0);
        double leakAreaInitial = stores.DropTankLeakAreaCm2At(0);
        for (int i = 0; i < 240 * 30; i++)
        {
            stores.Step(false, false, Quat.Identity, new Vec3(0.0, 0.0, 1500.0), new Vec3(120.0, 0.0, 0.0),
                FlatGround.Instance, Dt);
        }
        Assert.Equal(leakAreaInitial, stores.DropTankLeakAreaCm2At(0)); // drop tanks never self-seal
        Assert.True(stores.DropTankFuelKg < dtInitialKg * 2.0 - 2.0);
    }

    // ---- 3. Orifice-law fuel leaks, boost pump vs gravity, isolation & self-sealing -----------

    [Fact]
    public void OrificeLawAndSelfSealing_DifferentiateBoostPumpTempHeAndUnprotected()
    {
        AircraftDefinition p51 = Load("p51d-25");
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(p51);
        var rng = new DeterministicRandom(101UL);

        // Gravity head (2-7 kPa) vs pressurized boost-pump feed (35-105 kPa) and isolation.
        var state = new AirframeDamageState(1);
        state.ConfigureAircraftTopology(p51, layout);
        state.PunctureTank(1, holeAreaCm2: 2.0, selfSealing: false, incendiary: false, ref rng, pressurizedLine: true);
        double pBoost = state.ZoneLeakPressurePa(1);
        double mBoost = state.ZoneOrificeLeakKgPerSecond(1);
        Assert.InRange(pBoost, 35_000.0, 105_000.0);

        // Cutting boost pump drops pressure to gravity head (2-7 kPa) and slows leak > 2.5x.
        state.ApplyFuelControls(FuelSelectorMode.All, boostPumpMask: 0);
        double pGrav = state.ZoneLeakPressurePa(1);
        double mGrav = state.ZoneOrificeLeakKgPerSecond(1);
        Assert.InRange(pGrav, 2_000.0, 7_000.0);
        Assert.True(mBoost > mGrav * 2.5, $"Boost leak ({mBoost:F3}) must exceed gravity leak ({mGrav:F3}) by > 2.5x");

        // Isolating zone 1 (selecting Main only) stops pressurized feed leak cleanly.
        state.ApplyFuelControls(FuelSelectorMode.Main, boostPumpMask: Controls.BoostPumpAllOn);
        Assert.Equal(0.0, state.ZoneLeakPressurePa(1));
        Assert.Equal(0.0, state.ZoneOrificeLeakKgPerSecond(1));

        // Self-sealing kinetics: warm seals faster than cold; .303/.50 seal in 5-45 s; 20 mm HE stays open.
        double MeasureSealTime(double holeCm2, double tempC, bool selfSealing, bool blastTear)
        {
            var s = new AirframeDamageState(1);
            s.ConfigureAircraftTopology(p51, layout);
            s.FuelTemperatureC = tempC;
            var r = new DeterministicRandom(55UL);
            s.PunctureTank(0, holeCm2, selfSealing, incendiary: false, ref r, blastTear: blastTear);
            for (int tick = 1; tick <= 240 * 120; tick++)
            {
                s.TickSystems(Dt, extinguish: false, remainingFuelKg: 500.0);
                if (s.ZoneOrificeLeakKgPerSecond(0) <= 1e-6 && s.TankFuelFraction(0) > 0.0)
                {
                    return tick * Dt;
                }
            }
            return double.PositiveInfinity;
        }

        double t303Warm = MeasureSealTime(1.0, +25.0, selfSealing: true, blastTear: false);
        double t303Cold = MeasureSealTime(1.0, -30.0, selfSealing: true, blastTear: false);
        double t50Nominal = MeasureSealTime(2.4, +15.0, selfSealing: true, blastTear: false);
        Assert.InRange(t303Warm, 5.0, 20.0);
        Assert.InRange(t50Nominal, 15.0, 45.0);
        Assert.True(t303Cold > t303Warm * 2.0, $"Cold seal ({t303Cold:F1}s) must be > 2x slower than warm ({t303Warm:F1}s)");

        // 3-6 cm^2 tumbled exit retains ~2% residual weep rather than sealing to 0.
        var weepState = new AirframeDamageState(1);
        weepState.ConfigureAircraftTopology(p51, layout);
        weepState.FuelTemperatureC = 15.0;
        var weepRng = new DeterministicRandom(57UL);
        weepState.PunctureTank(0, 4.5, selfSealing: true, incendiary: false, ref weepRng);
        double initWeepRate = weepState.ZoneOrificeLeakKgPerSecond(0);
        for (int i = 0; i < 240 * 80; i++)
        {
            weepState.TickSystems(Dt, extinguish: false, remainingFuelKg: 500.0);
        }
        double finalWeepRate = weepState.ZoneOrificeLeakKgPerSecond(0);
        Assert.True(finalWeepRate > 0.0 && finalWeepRate < initWeepRate * 0.05,
            $"4.5 cm^2 exit must retain small ~2% weep (init={initWeepRate:F3}, final={finalWeepRate:F4})");

        // 20 mm HE tear (> 6 cm^2) stays open until empty.
        double tHeTear = MeasureSealTime(8.5, +20.0, selfSealing: true, blastTear: true);
        Assert.True(double.IsPositiveInfinity(tHeTear), "20 mm HE tear must not seal");

        // Unprotected tank never seals.
        double tUnprotected = MeasureSealTime(1.0, +20.0, selfSealing: false, blastTear: false);
        Assert.True(double.IsPositiveInfinity(tUnprotected), "Unprotected tank must not seal");

        // Per-engine FuelShutoffMask starves only Engine 0 on P-38J.
        AircraftDefinition p38 = Load("p38j");
        var p38Sim = new AircraftSimulator(p38, AircraftState.CreateAirborne(p38, 1500.0, 125.0));
        p38Sim.SetGearAndFlaps(0.0, 0.0);
        var shutoff0 = new Controls(Throttle: 0.85, Mixture: 0.90, GearDown: 0.0, FuelShutoffMask: 0x01);
        for (int i = 0; i < 240 * 3; i++)
        {
            p38Sim.Step(shutoff0, Dt);
        }
        Assert.True(p38Sim.EngineFuelStarvedAt(0));
        Assert.False(p38Sim.EngineFuelStarvedAt(1));
        Assert.Equal(0.0, p38Sim.EnginePowerWattsAt(0));
        Assert.True(p38Sim.EnginePowerWattsAt(1) > 300_000.0);
    }

    // ---- 4. Per-tank burn & asymmetric wing-tank drain CoG shift ------------------------------

    [Fact]
    public void AsymmetricWingTankDrain_ShiftsCogRight_AndInducesRightWingDownRollBias()
    {
        AircraftDefinition p51 = Load("p51d-25");
        var sym = new AircraftSimulator(p51, AircraftState.CreateAirborne(p51, 1500.0, 130.0));
        var asym = new AircraftSimulator(p51, AircraftState.CreateAirborne(p51, 1500.0, 130.0));
        sym.SetGearAndFlaps(0.0, 0.0);
        asym.SetGearAndFlaps(0.0, 0.0);

        // Drain FuelTankWingL completely while FuelTankWingR remains full.
        asym.AirframeDamage.EmptyFuelZone(1);
        asym.State.FuelKg = asym.AirframeDamage.TotalTrackedFuelKg;
        asym.State.MassKg = p51.ZeroFuelMassKg + asym.State.FuelKg;

        var cruise = new Controls(Throttle: 0.65, Mixture: 0.90, GearDown: 0.0);
        sym.Step(cruise, Dt);
        asym.Step(cruise, Dt);
        Assert.True(asym.CenterOfGravityBody.Y > 0.04,
            $"Empty left wing tank must shift CoG right (+Y), got {asym.CenterOfGravityBody}");
        Assert.True(asym.LastAeroRollMoment > sym.LastAeroRollMoment + 500.0,
            $"Asymmetric right-heavy fuel must add right-wing-down (+Mx) roll bias: asym={asym.LastAeroRollMoment:F1} vs sym={sym.LastAeroRollMoment:F1}");

        for (int i = 1; i < 240; i++)
        {
            sym.Step(cruise, Dt);
            asym.Step(cruise, Dt);
        }
        static double BankRad(Quat q)
        {
            Vec3 rightW = q.Rotate(Vec3.UnitY);
            Vec3 upW = -q.Rotate(Vec3.UnitZ);
            return DeterministicMath.Atan2(-rightW.Z, upW.Z);
        }
        Assert.True(BankRad(asym.State.Orientation) > BankRad(sym.State.Orientation) + 0.02,
            $"Asymmetric right-heavy wing fuel must roll right-wing-down: asym={BankRad(asym.State.Orientation):F3} vs sym={BankRad(sym.State.Orientation):F3}");

        // Manual WingL fuel selector consumes only zone 1 during BurnFuel.
        var selSim = new AircraftSimulator(p51, AircraftState.CreateAirborne(p51, 1500.0, 130.0));
        selSim.SetGearAndFlaps(0.0, 0.0);
        double wingL0 = selSim.AirframeDamage.ZoneFuelKg(1);
        double wingR0 = selSim.AirframeDamage.ZoneFuelKg(2);
        var burnWingL = new Controls(Throttle: 1.0, Mixture: 0.90, GearDown: 0.0, FuelSelector: FuelSelectorMode.WingL);
        for (int i = 0; i < 240 * 35; i++)
        {
            selSim.Step(burnWingL, Dt);
        }
        Assert.True(selSim.AirframeDamage.ZoneFuelKg(1) < wingL0 - 1.5);
        Assert.Equal(wingR0, selSim.AirframeDamage.ZoneFuelKg(2), 6);
        Assert.True(selSim.CenterOfGravityBody.Y > 0.001);
    }

    // ---- 5. Liquid-cooled glycol depressurization & throttled-back survival -------------------

    [Fact]
    public void Spitfire6kmRadiatorPuncture_DropsBoilPoint_FlashBoils_AndThrottlingSurvives8Min()
    {
        AircraftDefinition spit = Load("spitfire-mk9");
        var combat = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 6000.0, 120.0));
        var nursed = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 6000.0, 120.0));
        combat.SetGearAndFlaps(0.0, 0.0);
        nursed.SetGearAndFlaps(0.0, 0.0);

        // Warm up pressurized coolant at 6 km before puncture (~95-105 C, boil point ~131 C).
        var warmCtrl = new Controls(Throttle: 0.95, Mixture: 0.90, Radiator: 0.35, GearDown: 0.0);
        for (int i = 0; i < 240 * 35; i++)
        {
            combat.Step(warmCtrl, Dt);
            nursed.Step(warmCtrl, Dt);
        }
        double pressurizedBoilC = combat.EngineCoolantBoilPointAt(0);
        Assert.InRange(pressurizedBoilC, 125.0, 136.0);
        Assert.False(combat.EngineCoolantBoilingAt(0));

        // Small radiator puncture (0.008 /s -> ~125 s drain).
        combat.AirframeDamage.DamageEngineCoolantSite(0, CoolantBreachType.Radiator, 0.008);
        nursed.AirframeDamage.DamageEngineCoolantSite(0, CoolantBreachType.Radiator, 0.008);

        var combatCtrl = new Controls(Throttle: 1.0, Mixture: 0.90, Radiator: 0.50, GearDown: 0.0);
        var nursedCtrl = new Controls(Throttle: 0.35, Mixture: 0.90, Radiator: 1.0, GearDown: 0.0);

        combat.Step(combatCtrl, Dt);
        double breachedBoilC = combat.EngineCoolantBoilPointAt(0);
        Assert.InRange(breachedBoilC, 80.0, 87.0);
        Assert.True(combat.AirframeDamage.HasEvent(AirframeDamageEventFlags.CoolantDepressurized));

        // Step combat power until seizure (must occur in 1-5 min = 60-300 s) and verify flash-boil occurs.
        bool sawBoil = false;
        double combatSeizeSec = double.PositiveInfinity;
        for (int tick = 1; tick <= 240 * 360; tick++)
        {
            // Keep altitude fixed around 6 km while testing engine thermal ODE.
            combat.State.Position = new Vec3(combat.State.Position.X, combat.State.Position.Y, 6000.0);
            combat.State.VelocityEnu = combat.State.Orientation.Rotate(new Vec3(120.0, 0.0, 0.0));
            combat.State.FuelKg = spit.FuelMassKg;
            combat.Step(combatCtrl, Dt);
            if (combat.EngineCoolantBoilingAt(0))
            {
                sawBoil = true;
            }
            if (combat.EngineFailedAt(0))
            {
                combatSeizeSec = tick * Dt;
                break;
            }
        }
        Assert.True(sawBoil, "Depressurized glycol at 6 km must enter flash-boil vapor lock");
        Assert.InRange(combatSeizeSec, 60.0, 300.0);

        // Throttled to 35% with radiator wide open must survive >= 8 min (480 s).
        for (int tick = 1; tick <= 240 * 480; tick++)
        {
            nursed.State.Position = new Vec3(nursed.State.Position.X, nursed.State.Position.Y, 6000.0);
            nursed.State.VelocityEnu = nursed.State.Orientation.Rotate(new Vec3(105.0, 0.0, 0.0));
            nursed.State.FuelKg = spit.FuelMassKg;
            nursed.Step(nursedCtrl, Dt);
        }
        Assert.False(nursed.EngineFailedAt(0),
            $"Throttled 35% + open rad must survive >= 8 min; wear={nursed.EngineThermalWearAt(0):F3}, T={nursed.CoolantC:F1}C");

        // Header and Jacket breaches progress faster than small Radiator leaks (Spec 0158 breach-site table).
        double MeasureBreachSeizeSec(CoolantBreachType site, double leakRate)
        {
            var s = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 3000.0, 125.0));
            s.SetGearAndFlaps(0.0, 0.0);
            for (int i = 0; i < 240 * 25; i++)
            {
                s.Step(warmCtrl, Dt);
            }
            s.AirframeDamage.DamageEngineCoolantSite(0, site, leakRate);
            for (int tick = 1; tick <= 240 * 240; tick++)
            {
                s.State.Position = new Vec3(s.State.Position.X, s.State.Position.Y, 3000.0);
                s.State.VelocityEnu = s.State.Orientation.Rotate(new Vec3(125.0, 0.0, 0.0));
                s.State.FuelKg = spit.FuelMassKg;
                s.Step(combatCtrl, Dt);
                if (s.EngineFailedAt(0))
                {
                    return tick * Dt;
                }
            }
            return double.PositiveInfinity;
        }

        double headerSeizeSec = MeasureBreachSeizeSec(CoolantBreachType.Header, 0.020);
        double jacketSeizeSec = MeasureBreachSeizeSec(CoolantBreachType.Jacket, 0.050);
        Assert.InRange(headerSeizeSec, 90.0, 180.0);
        Assert.InRange(jacketSeizeSec, 45.0, 120.0);
        Assert.True(jacketSeizeSec < headerSeizeSec,
            $"Jacket breach ({jacketSeizeSec:F1}s) must seize faster than Header ({headerSeizeSec:F1}s)");
    }

    // ---- 6. Viscous oil-film seizure (no 12 s cliff) & PropGovernorType differentiation ---------

    [Fact]
    public void ViscousOilSeizure_No12sCliff_Idle4To8Min_Combat15To35Min()
    {
        AircraftDefinition spit = Load("spitfire-mk9");
        AtmosphereSample atm = Isa.Sample(1500.0);

        double RunUntilSeize(double throttle, double iasMs)
        {
            var eng = new EngineModel(spit.EngineUnits[0]) { CoolantLevel = 1.0, OilLevel = 0.0 };
            eng.SetFlightAndDamageContext(iasMs, 20.0, CoolantBreachType.None, coolantPressurized: true,
                deadCylinders: 0, baffleIntegrity: 1.0, electricalFailed: false);
            for (int tick = 1; tick <= 240 * 600; tick++)
            {
                eng.Step(throttle, 1.0, 0.6, atm, Dt, 200.0);
                if (tick == 240 * 15 && throttle <= 0.05)
                {
                    Assert.False(eng.SelfSeized, "Idle oil-starved engine must NOT hit legacy 12 s hard cliff");
                }
                if (eng.SelfSeized)
                {
                    return tick * Dt;
                }
            }
            return double.PositiveInfinity;
        }

        double idleSeizeSec = RunUntilSeize(0.0, 75.0);
        double combatSeizeSec = RunUntilSeize(1.0, 125.0);

        Assert.InRange(idleSeizeSec, 240.0, 480.0);    // 4-8 min at idle
        Assert.InRange(combatSeizeSec, 90.0, 210.0);   // 1.5-3.5 min at combat power
    }

    [Fact]
    public void PropGovernors_OilLossAndElectricalFailure_MatchFleetTypes()
    {
        AtmosphereSample atm = Isa.Sample(1500.0);

        // 1. HydromaticDoubleActing (P-51D): oil loss -> overspeed runaway (>115% RPM) until electric feather;
        //    electrical failure blocks feathering.
        AircraftDefinition p51 = Load("p51d-25");
        var p51Sim = new AircraftSimulator(p51, AircraftState.CreateAirborne(p51, 1500.0, 130.0));
        p51Sim.SetGearAndFlaps(0.0, 0.0);
        var cruise = new Controls(Throttle: 0.75, Mixture: 0.90, GearDown: 0.0);
        for (int i = 0; i < 240 * 3; i++)
        {
            p51Sim.Step(cruise, Dt);
        }
        p51Sim.AirframeDamage.DamageEngineOilSite(0, pressurizedCooler: true, leakRatePerSec: 1.0);
        for (int i = 0; i < 240 * 10; i++)
        {
            p51Sim.State.VelocityEnu = p51Sim.State.Orientation.Rotate(new Vec3(130.0, 0.0, 0.0));
            p51Sim.Step(cruise, Dt);
        }
        Assert.True(p51Sim.EngineOilPressurePsiAt(0) < 25.0);
        Assert.True(p51Sim.EnginePropGovernorRunawayAt(0));
        Assert.True(p51Sim.EngineRpm > p51.EngineUnits[0].MaxRpm * 1.15,
            $"Hydromatic oil-loss runaway must exceed 115% RPM: got {p51Sim.EngineRpm:F0} vs max {p51.EngineUnits[0].MaxRpm:F0}");

        // Electrical failure blocks hydromatic electric feather pump.
        p51Sim.AirframeDamage.FailEquipment(EquipmentFailureFlags.Electrical);
        p51Sim.SetEngineFeathered(0, true);
        Assert.False(p51Sim.EngineFeatheredAt(0));

        // 2. CounterweightHydraulic (Spitfire Mk IX): oil loss drives full coarse -> safe RPM drop.
        AircraftDefinition spit = Load("spitfire-mk9");
        var cwEng = new EngineModel(spit.EngineUnits[0]) { OilLevel = 0.0 };
        cwEng.SetFlightAndDamageContext(120.0, 20.0, CoolantBreachType.None, true, 0, 1.0, false);
        for (int i = 0; i < 240 * 10; i++)
        {
            cwEng.Step(0.85, 1.0, 0.5, atm, Dt, 200.0);
        }
        Assert.False(cwEng.PropGovernorRunaway);
        Assert.True(cwEng.Rpm < spit.EngineUnits[0].MaxRpm * 0.72,
            $"Counterweight hydraulic oil loss must drive coarse (safe RPM drop), got {cwEng.Rpm:F0}");

        // 3. ElectricVdmOrCurtiss (Bf 109 G-6, Fw 190 A-8, P-47D-25): immune to oil loss;
        //    electrical failure locks pitch (RPM varies with airspeed).
        foreach (string id in new[] { "bf109-g6", "fw190-a8", "p47d-25" })
        {
            AircraftDefinition d = Load(id);
            var healthy = new EngineModel(d.EngineUnits[0]) { OilLevel = 1.0 };
            var dryOil = new EngineModel(d.EngineUnits[0]) { OilLevel = 0.0 };
            healthy.SetFlightAndDamageContext(120.0, 20.0, CoolantBreachType.None, true, 0, 1.0, false);
            dryOil.SetFlightAndDamageContext(120.0, 20.0, CoolantBreachType.None, true, 0, 1.0, false);
            for (int i = 0; i < 240 * 6; i++)
            {
                healthy.Step(0.85, 1.0, 0.5, atm, Dt, 200.0);
                dryOil.Step(0.85, 1.0, 0.5, atm, Dt, 200.0);
            }
            Assert.False(dryOil.PropGovernorRunaway);
            Assert.InRange(dryOil.Rpm, healthy.Rpm * 0.96, healthy.Rpm * 1.04);

            // Electrical failure locks pitch so faster IAS yields noticeably higher RPM.
            var elecSlow = new EngineModel(d.EngineUnits[0]) { OilLevel = 1.0 };
            var elecFast = new EngineModel(d.EngineUnits[0]) { OilLevel = 1.0 };
            elecSlow.SetFlightAndDamageContext(70.0, 15.0, CoolantBreachType.None, true, 0, 1.0, electricalFailed: true);
            elecFast.SetFlightAndDamageContext(170.0, 15.0, CoolantBreachType.None, true, 0, 1.0, electricalFailed: true);
            for (int i = 0; i < 240 * 6; i++)
            {
                elecSlow.Step(0.75, 1.0, 0.5, atm, Dt, 200.0);
                elecFast.Step(0.75, 1.0, 0.5, atm, Dt, 200.0);
            }
            Assert.True(elecFast.Rpm > elecSlow.Rpm * 1.12,
                $"{id}: locked-pitch electric prop must spin faster at higher IAS ({elecFast.Rpm:F0} vs {elecSlow.Rpm:F0})");
        }
    }

    // ---- 7. Windscreen oil (nose tractor only) ------------------------------------------------

    [Fact]
    public void WindscreenOil_AccumulatesOnlyForTractorNoseEngines()
    {
        double MeasureWindscreenOil(string id)
        {
            AircraftDefinition d = Load(id);
            var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1500.0, 120.0));
            sim.SetGearAndFlaps(0.0, 0.0);
            sim.AirframeDamage.DamageEngineOilSite(0, pressurizedCooler: true, leakRatePerSec: 0.03);
            var ctrl = new Controls(Throttle: 0.70, Mixture: 0.90, GearDown: 0.0);
            for (int i = 0; i < 240 * 12; i++)
            {
                sim.Step(ctrl, Dt);
            }
            return sim.WindscreenOilFraction;
        }

        double spitOil = MeasureWindscreenOil("spitfire-mk9");
        Assert.InRange(spitOil, 0.20, AirframeDamageState.MaxWindscreenOil);

        Assert.Equal(0.0, MeasureWindscreenOil("p39q"));       // mid-engine behind pilot
        Assert.Equal(0.0, MeasureWindscreenOil("p38j"));       // wing-boom engines
        Assert.Equal(0.0, MeasureWindscreenOil("me262-a1a"));  // wing-pod axial jets
    }

    // ---- 8. Air-cooled radial dead cylinders & baffle CHT -------------------------------------

    [Fact]
    public void RadialP47D_TwoDeadCylindersCutPower12Point8Percent_AndBaffleDamageDrivesCht()
    {
        AircraftDefinition p47 = Load("p47d-25");
        var intact = new AircraftSimulator(p47, AircraftState.CreateAirborne(p47, 1500.0, 120.0));
        var twoDead = new AircraftSimulator(p47, AircraftState.CreateAirborne(p47, 1500.0, 120.0));
        intact.SetGearAndFlaps(0.0, 0.0);
        twoDead.SetGearAndFlaps(0.0, 0.0);

        twoDead.AirframeDamage.KnockOutCylinder(0, 2);
        var ctrl = new Controls(Throttle: 0.85, Mixture: 0.90, Radiator: 0.50, GearDown: 0.0);
        for (int i = 0; i < 240 * 6; i++)
        {
            intact.Step(ctrl, Dt);
            twoDead.Step(ctrl, Dt);
        }

        Assert.Equal(2, twoDead.EngineDeadCylindersAt(0));
        Assert.False(twoDead.EngineFailedAt(0));
        Assert.Equal(0.0, twoDead.EngineThermalWearAt(0));
        double powerLossFrac = 1.0 - (twoDead.EnginePowerWatts / intact.EnginePowerWatts);
        Assert.InRange(powerLossFrac, 0.115, 0.140); // 1.15 * 2 / 18 = 12.78%

        // Baffle damage with closed cowl flaps drives CHT > 260 C (detonation derate) -> > 300 C (wear/seizure).
        AtmosphereSample atm = Isa.Sample(1500.0);
        var baffleDamaged = new EngineModel(p47.EngineUnits[0]);
        baffleDamaged.SetFlightAndDamageContext(95.0, 15.0, CoolantBreachType.None, false, 0, baffleIntegrity: 0.05, false);
        double peakCht = 0.0;
        for (int i = 0; i < 240 * 140; i++)
        {
            baffleDamaged.Step(1.0, 0.90, radiatorInput: 0.0, atm, Dt, 300.0);
            if (baffleDamaged.CoolantC > peakCht)
            {
                peakCht = baffleDamaged.CoolantC;
            }
            if (baffleDamaged.SelfSeized)
            {
                break;
            }
        }
        Assert.True(peakCht > 300.0, $"Expected baffle-damaged radial CHT > 300 C, got peak {peakCht:F1}C");
        Assert.True(baffleDamaged.ThermalWear > 0.0, "Sustained CHT > 300 C must accumulate seizure wear");
    }

    // ---- 9. Axial turbojet (Ar 234 B-2) blade damage, surge margin, EGT & Tinidur creep -------

    [Fact]
    public void AxialJetAr234_BladeDamage040_ShrinksSurge30Pct_RaisesEgt72C_TriggersTinidurCreep()
    {
        AircraftDefinition ar234 = Load("ar234-b2");
        AtmosphereSample atm = Isa.Sample(2000.0);
        var healthy = new JetEngineModel(ar234.EngineUnits[0]);
        var damaged = new JetEngineModel(ar234.EngineUnits[0]) { BladeDamage = 0.40 };

        // Surge margin shrinks by exact 30% (1 - 0.75 * 0.40 = 0.70).
        double marginRatio = damaged.EffectiveSurgeThrottleRatePerSec / ar234.EngineUnits[0].JetFlameoutThrottleRatePerSec;
        Assert.Equal(0.70, marginRatio, 6);

        // Steady-state cruise EGT rises by ~+72 C (+180 * 0.40) and thrust drops by ~34% (1 - 0.85 * 0.40).
        for (int i = 0; i < 240 * 35; i++)
        {
            healthy.Step(0.75, 1.0, 0.5, atm, Dt, 500.0);
            damaged.Step(0.75, 1.0, 0.5, atm, Dt, 500.0);
        }
        double egtDelta = damaged.ExhaustGasTempC - healthy.ExhaustGasTempC;
        Assert.InRange(egtDelta, 68.0, 76.0);
        double thrustRatio = damaged.ThrustN(160.0, atm) / healthy.ThrustN(160.0, atm);
        Assert.InRange(thrustRatio, 0.62, 0.70);

        // Sustained combat throttle drives EGT well above 750 C -> Tinidur creep rotor burst in 15-60 s + tailpipe fire flag.
        var creepJet = new JetEngineModel(ar234.EngineUnits[0]) { BladeDamage = 0.40 };
        for (int i = 0; i < 240 * 10; i++)
        {
            creepJet.Step(0.95, 1.0, 0.5, atm, Dt, 500.0);
        }
        double creepBurstSec = double.PositiveInfinity;
        AirframeDamageEventFlags raised = AirframeDamageEventFlags.None;
        for (int tick = 1; tick <= 240 * 90; tick++)
        {
            creepJet.Step(1.0, 1.0, 0.5, atm, Dt, 500.0);
            raised |= creepJet.ConsumePendingEvents();
            if (creepJet.SelfSeized)
            {
                creepBurstSec = tick * Dt;
                break;
            }
        }
        Assert.InRange(creepBurstSec, 10.0, 60.0);
        Assert.True((raised & AirframeDamageEventFlags.TailpipeFireIgnite) != 0);
    }

    // ---- 10. Me 163 hypergolic T-Stoff / C-Stoff reactivity -----------------------------------

    [Fact]
    public void Me163HypergolicRocket_SingleBreachDrainsRange_DualBreachCutsThrustAndFlagsDeflagration()
    {
        AircraftDefinition me163 = Load("me163-b1a");
        var sim = new AircraftSimulator(me163, AircraftState.CreateAirborne(me163, 4000.0, 180.0));
        sim.SetGearAndFlaps(0.0, 0.0);
        var fullBurn = new Controls(Throttle: 1.0, Mixture: 1.0, GearDown: 0.0);
        var rng = new DeterministicRandom(77UL);

        // Single T-Stoff breach (zone 0 only): leaks fuel cleanly while chamber keeps producing thrust.
        sim.AirframeDamage.PunctureTank(0, holeAreaCm2: 3.0, selfSealing: false, incendiary: false, ref rng);
        for (int i = 0; i < 240 * 3; i++)
        {
            sim.Step(fullBurn, Dt);
        }
        Assert.False(sim.AirframeDamage.HypergolicDeflagrationTriggered);
        Assert.True(sim.Telemetry.ThrustN > 10_000.0);

        // Simultaneous C-Stoff wing breach (zone 1): immediate hypergolic deflagration + chamber cutoff.
        sim.AirframeDamage.PunctureTank(1, holeAreaCm2: 3.0, selfSealing: false, incendiary: false, ref rng);
        sim.Step(fullBurn, Dt);
        Assert.True(sim.AirframeDamage.HypergolicDeflagrationTriggered);
        Assert.True(sim.AirframeDamage.HasEvent(AirframeDamageEventFlags.HypergolicDeflagration));
        Assert.Equal(0.0, sim.Telemetry.ThrustN);
        Assert.True(sim.EngineFailedAt(0));
    }

    // ---- 11. Zero allocation across Spec 0158 hot paths ---------------------------------------

    [Fact]
    public void Spec0158HotPaths_AllocateZeroBytesPerTick()
    {
        AircraftDefinition p51 = Load("p51d-25");
        var sim = new AircraftSimulator(p51, AircraftState.CreateAirborne(p51, 5000.0, 125.0));
        sim.SetGearAndFlaps(0.0, 0.0);
        var rng = new DeterministicRandom(314UL);
        sim.AirframeDamage.PunctureTank(1, 2.5, selfSealing: true, incendiary: false, ref rng, pressurizedLine: true);
        sim.AirframeDamage.DamageEngineCoolantSite(0, CoolantBreachType.Radiator, 0.01);
        sim.AirframeDamage.DamageEngineOilSite(0, pressurizedCooler: true, 0.01);

        var ctrl = new Controls(Throttle: 0.75, Mixture: 0.90, Radiator: 0.80, GearDown: 0.0,
            FuelSelector: FuelSelectorMode.All, BoostPumpMask: Controls.BoostPumpAllOn);

        // Warm up JIT & caches
        for (int i = 0; i < 60; i++)
        {
            sim.Step(ctrl, Dt);
        }

        long simAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 120; i++)
            {
                sim.Step(ctrl, Dt);
            }
        });
        Assert.Equal(0L, simAlloc);

        // Verify telemetry getters allocate 0 bytes.
        long telemAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            _ = sim.EngineOilPressurePsiAt(0);
            _ = sim.EngineThermalWearAt(0);
            _ = sim.EngineFuelStarvedAt(0);
            _ = sim.EngineDeadCylindersAt(0);
            _ = sim.EngineBladeDamageAt(0);
            _ = sim.EngineCoolantBoilingAt(0);
            _ = sim.EngineCoolantBoilPointAt(0);
            _ = sim.EnginePropGovernorRunawayAt(0);
            _ = sim.WindscreenOilFraction;
        });
        Assert.Equal(0L, telemAlloc);

        // Verify BallisticHitResolver subsystem + drop-tank path allocates 0 bytes.
        Projectile round = MakeAp792Round();
        IReadOnlyDictionary<string, StoreDefinition> catalogue = LoadStores();
        var stores = new StoreSystem(LoadLoadout("p51d-25", "2x75gal"), catalogue);
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(p51);
        var hitState = new AirframeDamageState(1);
        hitState.ConfigureAircraftTopology(p51, layout);
        DamagePartVolume radVol = layout.SubSystemVolumes.First(v => v.SubSystem == DamageSubSystem.Radiator);
        var hitRng = new DeterministicRandom(999UL);
        BallisticHitResolver.ResolveProjectileHit(
            radVol.CenterBody + new Vec3(0.0, 2.0, 0.0), radVol.CenterBody - new Vec3(0.0, 2.0, 0.0),
            round, Vec3.Zero, Quat.Identity, layout, hitState, ref hitRng, out _, stores: stores);

        long hitAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            hitState.Reset();
            BallisticHitResolver.ResolveProjectileHit(
                radVol.CenterBody + new Vec3(0.0, 2.0, 0.0), radVol.CenterBody - new Vec3(0.0, 2.0, 0.0),
                round, Vec3.Zero, Quat.Identity, layout, hitState, ref hitRng, out _, stores: stores);
        });
        Assert.Equal(0L, hitAlloc);
    }

    // ---- 12. FuelTransfer on wing+main / wing-only aircraft & leaking drop-tank mass sync -----

    [Fact]
    public void FuelTransferFailure_PreservesMainTankOnWingPlusMainAircraft_AndLeakingDropTankUpdatesMass()
    {
        // P-51D-25 has Zone 0 (fuselage main, ~26.7% <= 30% of FuelMassKg) + wing Zones 1 & 2.
        // Failing FuelTransfer at 100% fuel must NOT instantly starve the engine: wing tanks are
        // locked out while the full Zone 0 main tank remains usable until depleted.
        AircraftDefinition p51 = Load("p51d-25");
        var sim = new AircraftSimulator(p51, AircraftState.CreateAirborne(p51, 3000.0, 125.0));
        sim.SetGearAndFlaps(0.0, 0.0);
        var cruise = new Controls(Throttle: 0.85, Mixture: 0.90, Radiator: 0.60, GearDown: 0.0);
        sim.Step(cruise, Dt);

        double mainBefore = sim.AirframeDamage.ZoneFuelKg(0);
        double wingBefore = sim.AirframeDamage.ZoneFuelKg(1) + sim.AirframeDamage.ZoneFuelKg(2);
        sim.AirframeDamage.FailEquipment(EquipmentFailureFlags.FuelTransfer);

        for (int i = 0; i < 120; i++)
        {
            sim.Step(cruise, Dt);
        }

        Assert.False(sim.EngineFuelStarvedAt(0));
        Assert.True(sim.Telemetry.ThrustN > 4_000.0,
            $"p51d-25 must still run on Zone 0 main tank under FuelTransfer failure; thrust={sim.Telemetry.ThrustN:F1} N");
        Assert.True(sim.AirframeDamage.ZoneFuelKg(0) < mainBefore,
            "Engine burn under FuelTransfer failure must draw from Zone 0 main tank.");
        Assert.Equal(wingBefore, sim.AirframeDamage.ZoneFuelKg(1) + sim.AirframeDamage.ZoneFuelKg(2), precision: 6);

        // Once Zone 0 main tank is emptied, engine must starve even though wing tanks remain full.
        sim.AirframeDamage.EmptyFuelZone(0);
        for (int i = 0; i < 60; i++)
        {
            sim.Step(cruise, Dt);
        }
        Assert.True(sim.EngineFuelStarvedAt(0),
            "p51d-25 must starve once Zone 0 main tank is empty under FuelTransfer failure.");

        // Wing-only aircraft (c47) under FuelTransfer failure retains 70% usable (no double 30% deduction).
        AircraftDefinition c47 = Load("c47");
        var c47Sim = new AircraftSimulator(c47, AircraftState.CreateAirborne(c47, 2500.0, 80.0));
        c47Sim.SetGearAndFlaps(0.0, 0.0);
        c47Sim.AirframeDamage.FailEquipment(EquipmentFailureFlags.FuelTransfer);
        for (int i = 0; i < 120; i++)
        {
            c47Sim.Step(cruise, Dt);
        }
        Assert.False(c47Sim.EngineFuelStarvedAt(0));
        Assert.True(c47Sim.Telemetry.ThrustN > 4_000.0);

        // Punctured drop tank with engine shut off (zero engine burn) must still update State.MassKg.
        IReadOnlyDictionary<string, StoreDefinition> catalogue = LoadStores();
        LoadoutDefinition dropLoadout = LoadLoadout("p51d-25", "2x75gal");
        var dropSim = new AircraftSimulator(
            p51, AircraftState.CreateAirborne(p51, 3000.0, 125.0),
            loadout: dropLoadout, storeCatalogue: catalogue);
        dropSim.SetGearAndFlaps(0.0, 0.0);
        var dropRng = new DeterministicRandom(777UL);
        Assert.True(dropSim.Stores.PunctureDropTankStation(0, holeAreaCm2: 4.0, incendiary: false, ref dropRng));

        var shutoff = new Controls(Throttle: 0.0, Mixture: 0.0, GearDown: 0.0, FuelShutoffMask: 1);
        double massBefore = dropSim.State.MassKg;
        double storesBefore = dropSim.Stores.AttachedMassKg;
        for (int i = 0; i < 600; i++)
        {
            dropSim.Step(shutoff, Dt);
        }
        double storesDelta = storesBefore - dropSim.Stores.AttachedMassKg;
        double massDelta = massBefore - dropSim.State.MassKg;
        Assert.True(storesDelta > 1.0, $"Expected punctured drop tank to leak > 1 kg, leaked {storesDelta:F3} kg");
        Assert.InRange(massDelta, storesDelta - 1e-6, storesDelta + 1e-6);
    }
}
