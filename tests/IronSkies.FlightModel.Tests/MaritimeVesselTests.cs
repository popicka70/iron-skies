using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public class MaritimeVesselTests
{
    private const double Dt = 0.1;

    private static string VesselsJsonPath()
    {
        string dir = AppContext.BaseDirectory;
        for (int i = 0; i < 8; i++)
        {
            string candidate = Path.Combine(dir, "game", "assets", "vehicles", "vessels.json");
            if (File.Exists(candidate))
            {
                return candidate;
            }

            DirectoryInfo? parent = Directory.GetParent(dir);
            if (parent is null)
            {
                break;
            }

            dir = parent.FullName;
        }

        throw new FileNotFoundException("Could not locate game/assets/vehicles/vessels.json from test output dir.");
    }

    private static MaritimeVesselCatalog LoadCatalog() => MaritimeVesselCatalog.LoadFromFile(VesselsJsonPath());

    [Fact]
    public void Catalog_LoadsAllTwentySevenArchetypes_AndFiltersByMissionDateAndFaction()
    {
        MaritimeVesselCatalog catalog = LoadCatalog();
        Assert.Equal(27, catalog.Count);

        string[] expectedIds =
        {
            "river-barge", "harbour-tug", "fishing-trawler", "coastal-steamer", "landing-craft",
            "e-boat", "mtb-mgb", "vorpostenboot", "freighter", "oil-tanker",
            "corvette", "destroyer", "light-cruiser",
            "type-viic-uboat", "type-ixc-uboat", "rn-s-class-sub",
            "hms-tiger", "hms-revenge", "allied-battleship", "uss-nc-battleship",
            "cruiser-admiral-scheer", "battleship-bismarck",
            "torpedo-boat", "trawler-rita", "merchant-coaster-ii", "merchant-coaster-hh", "merchant-boat-uuu",
        };
        foreach (string id in expectedIds)
        {
            MaritimeVesselSpec spec = catalog.GetRequired(id);
            Assert.InRange(spec.CompartmentCount, 1, 6);
            Assert.True(spec.DraftM > 0.0);
            Assert.True(spec.TurningCircleDiameterM > 0.0);
            if (spec.IsSubmarine)
            {
                Assert.NotNull(spec.Submarine);
                Assert.InRange(spec.Submarine!.CrashDiveDurationSec, 25.0, 45.0);
                Assert.InRange(spec.Submarine.CrashDivePitchDeg, -18.0, -12.0);
                Assert.True(spec.Submarine.MinSafeDiveDepthM >= 20.0);
            }
        }

        Assert.Equal(VesselCargoHazardClass.FuelTanker, catalog.GetRequired("oil-tanker").CargoHazardClass);
        Assert.Equal("fuel-depot", catalog.GetRequired("oil-tanker").HazardProfileId);
        Assert.Contains("flak-88-36", catalog.GetRequired("vorpostenboot").DeckAaaMountIds);
        Assert.Contains("flak-38-20mm", catalog.GetRequired("type-viic-uboat").DeckAaaMountIds);
        Assert.Contains("flakvierling-20mm", catalog.GetRequired("light-cruiser").DeckAaaMountIds);
        Assert.Contains("flak-105-39", catalog.GetRequired("light-cruiser").DeckAaaMountIds);
        Assert.Contains("flak-37mm", catalog.GetRequired("e-boat").DeckAaaMountIds);
        Assert.Contains("qf-4in", catalog.GetRequired("destroyer").DeckAaaMountIds);
        Assert.Equal("Admiralty V-Class Destroyer", catalog.GetRequired("destroyer").DisplayName);
        Assert.Equal("res://assets/vehicles/vessels/destroyer-v-class.glb", catalog.GetRequired("destroyer").ModelPath);

        (string Id, string Glb, double Loa)[] merchantAndCraft =
        [
            ("freighter", "res://assets/vehicles/vessels/freighter-liberty.glb", 134.6),
            ("coastal-steamer", "res://assets/vehicles/vessels/coastal-steamer.glb", 55.0),
            ("fishing-trawler", "res://assets/vehicles/vessels/fishing-trawler.glb", 26.0),
            ("harbour-tug", "res://assets/vehicles/vessels/harbour-boat-aaa.glb", 22.0),
            ("e-boat", "res://assets/vehicles/vessels/torpedo-boat.glb", 34.9),
            ("mtb-mgb", "res://assets/vehicles/vessels/torpedo-boat.glb", 22.0),
            ("torpedo-boat", "res://assets/vehicles/vessels/torpedo-boat.glb", 38.0),
            ("trawler-rita", "res://assets/vehicles/vessels/trawler-rita.glb", 28.0),
            ("merchant-coaster-ii", "res://assets/vehicles/vessels/merchant-coaster-ii.glb", 42.0),
            ("merchant-coaster-hh", "res://assets/vehicles/vessels/merchant-coaster-hh.glb", 48.0),
            ("merchant-boat-uuu", "res://assets/vehicles/vessels/merchant-boat-uuu.glb", 36.0),
            ("type-viic-uboat", "res://assets/vehicles/vessels/type-viic-uboat.glb", 67.1),
        ];
        foreach (var boat in merchantAndCraft)
        {
            MaritimeVesselSpec spec = catalog.GetRequired(boat.Id);
            Assert.Equal(boat.Glb, spec.ModelPath);
            Assert.Equal(boat.Loa, spec.LengthM, 1e-6);
        }

        (string Id, string Glb, double Loa, double Beam, double Draft, double Freeboard, VesselFaction Faction, string Nation)[] capitals =
        [
            ("hms-tiger", "res://assets/vehicles/vessels/hms-tiger.glb", 214.6, 27.6, 8.7, 7.2, VesselFaction.Allied, "UK"),
            ("hms-revenge", "res://assets/vehicles/vessels/hms-revenge.glb", 189.1, 27.0, 8.7, 6.8, VesselFaction.Allied, "UK"),
            ("allied-battleship", "res://assets/vehicles/vessels/allied-battleship.glb", 225.0, 31.4, 9.5, 7.5, VesselFaction.Allied, "UK"),
            ("uss-nc-battleship", "res://assets/vehicles/vessels/uss-nc-battleship.glb", 222.1, 33.0, 9.6, 7.6, VesselFaction.Allied, "US"),
            ("cruiser-admiral-scheer", "res://assets/vehicles/vessels/cruiser-admiral-scheer.glb", 186.0, 21.7, 7.3, 6.2, VesselFaction.Axis, "DE"),
            ("battleship-bismarck", "res://assets/vehicles/vessels/battleship-bismarck.glb", 251.0, 36.0, 9.3, 8.0, VesselFaction.Axis, "DE"),
        ];
        foreach (var cap in capitals)
        {
            MaritimeVesselSpec spec = catalog.GetRequired(cap.Id);
            Assert.Equal(cap.Glb, spec.ModelPath);
            Assert.Equal(cap.Loa, spec.LengthM, 1e-6);
            Assert.Equal(cap.Beam, spec.BeamM, 1e-6);
            Assert.Equal(cap.Draft, spec.DraftM, 1e-6);
            Assert.Equal(cap.Freeboard, spec.FreeboardM, 1e-6);
            Assert.Equal(cap.Faction, spec.Faction);
            Assert.Equal(cap.Nation, spec.Nation);
            Assert.Equal("ammo-depot", spec.HazardProfileId);
            Assert.NotEmpty(spec.DeckAaaMountIds);
        }

        var earlyDate = new MissionDate(1940, 2, 1);
        var dDayDate = new MissionDate(1944, 6, 6);
        var postVeDate = new MissionDate(1945, 6, 1);

        Assert.False(catalog.GetRequired("landing-craft").IsActiveOn(earlyDate));
        Assert.True(catalog.GetRequired("landing-craft").IsActiveOn(dDayDate));
        Assert.False(catalog.GetRequired("type-ixc-uboat").IsActiveOn(earlyDate));
        Assert.True(catalog.GetRequired("type-ixc-uboat").IsActiveOn(dDayDate));
        Assert.False(catalog.GetRequired("type-viic-uboat").IsActiveOn(postVeDate));

        List<MaritimeVesselSpec> axis1944 = catalog.Filter(dDayDate, VesselFaction.Axis);
        Assert.NotEmpty(axis1944);
        Assert.All(axis1944, v => Assert.Equal(VesselFaction.Axis, v.Faction));
    }

    [Fact]
    public void Catalog_RejectsOutOfRangeSubmarineAndCompartmentSpecs()
    {
        string badJson = """
        {
          "version": 1,
          "vessels": [
            {
              "id": "bad-sub",
              "vesselClass": "Submarine",
              "faction": "Axis",
              "activeFrom": "1941-01-01",
              "activeTo": "1945-01-01",
              "lengthM": 60, "beamM": 6, "freeboardM": 2.5, "draftM": 4.0, "displacementTonnes": 700,
              "maxSpeedMs": 8, "maxReverseSpeedMs": 3, "submergedSpeedMs": 4,
              "accelMs2": 0.2, "decelMs2": 0.2, "turningCircleDiameterM": 200, "maxRudderAngleDeg": 35,
              "compartmentCount": 4, "beltArmorMmRha": 18, "deckArmorMmRha": 18,
              "superstructureArmorMmRha": 12, "deckArmamentArmorMmRha": 8,
              "hullStrength": 180, "superstructureStrength": 70, "deckArmamentStrength": 35,
              "reserveBuoyancyFactor": 0.42, "naturalRollPeriodSec": 7, "naturalPitchPeriodSec": 5,
              "submarine": {
                "periscopeDepthM": 12, "snorkelDepthM": 9, "patrolDepthM": 40,
                "minSafeDiveDepthM": 15, "maxOperatingDepthM": 120, "crushDepthM": 200,
                "crashDiveDurationSec": 30, "crashDivePitchDeg": -15,
                "normalDiveRateMs": 1, "surfaceRateMs": 1, "emergencyBlowRateMs": 2,
                "pressureHullStrength": 200
              }
            }
          ]
        }
        """;

        Assert.Throws<InvalidDataException>(() => MaritimeVesselCatalog.Parse(badJson));
    }

    [Fact]
    public void Grounding_And_InlandWaterway_Gating_WorkCorrectly()
    {
        MaritimeVesselCatalog catalog = LoadCatalog();
        var barge = new MaritimeVesselSim(1, catalog.GetRequired("river-barge"), 0.0, 0.0);
        var tanker = new MaritimeVesselSim(2, catalog.GetRequired("oil-tanker"), 0.0, 0.0);

        for (int i = 0; i < 150; i++)
        {
            barge.Step(new MaritimeControlInput(Throttle: 1.0, Rudder: 0.0), ConstantWaterQuery.InlandRiver, 0.0, 0.0, Dt);
            tanker.Step(new MaritimeControlInput(Throttle: 1.0, Rudder: 0.0), ConstantWaterQuery.InlandRiver, 0.0, 0.0, Dt);
        }

        Assert.False(barge.IsGrounded);
        Assert.True(barge.SpeedMs > 1.0);
        Assert.True(tanker.IsGrounded);
        Assert.Equal(0.0, tanker.SpeedMs);

        var destroyer = new MaritimeVesselSim(3, catalog.GetRequired("destroyer"), 0.0, 0.0);
        destroyer.Step(new MaritimeControlInput(Throttle: 1.0, Rudder: 0.0), ConstantWaterQuery.DryLand, 0.0, 0.0, Dt);
        Assert.True(destroyer.IsGrounded);
        Assert.Equal(0.0, destroyer.SpeedMs);
    }

    [Fact]
    public void TurningCircle_And_StoppingInertia_FollowCatalogSpecs()
    {
        MaritimeVesselCatalog catalog = LoadCatalog();
        MaritimeVesselSpec spec = catalog.GetRequired("destroyer");
        var ship = new MaritimeVesselSim(10, spec, 0.0, 0.0, headingRad: 0.0);

        // Zero-speed rudder produces zero yaw.
        ship.Step(new MaritimeControlInput(Throttle: 0.0, Rudder: 1.0), ConstantWaterQuery.OpenOcean, 0.0, 0.0, Dt);
        Assert.Equal(0.0, ship.YawRateRadSec);
        Assert.Equal(0.0, ship.HeadingRad);

        // Bring to full ahead straight, then apply full starboard rudder.
        for (int i = 0; i < 800; i++)
        {
            ship.Step(new MaritimeControlInput(Throttle: 1.0, Rudder: 0.0), ConstantWaterQuery.OpenOcean, 0.0, 0.0, Dt);
        }

        Assert.InRange(ship.SpeedMs, spec.MaxSpeedMs * 0.75, spec.MaxSpeedMs * 1.02);

        double startEast = ship.EastM;
        double maxEast = startEast;
        double minEast = startEast;
        for (int i = 0; i < 1200; i++)
        {
            ship.Step(new MaritimeControlInput(Throttle: 1.0, Rudder: 1.0), ConstantWaterQuery.OpenOcean, 0.0, 0.0, Dt);
            if (ship.EastM > maxEast) maxEast = ship.EastM;
            if (ship.EastM < minEast) minEast = ship.EastM;
        }

        double measuredDiameter = maxEast - minEast;
        Assert.InRange(measuredDiameter, spec.TurningCircleDiameterM * 0.85, spec.TurningCircleDiameterM * 1.25);
        Assert.Equal(MaritimeVesselSim.KelvinHalfAngleRad, ship.Wake.HalfAngleRad, 1e-6);
        Assert.True(ship.Wake.FroudeNumber > 0.2);
        Assert.True(ship.Wake.LengthM > 50.0);

        // Cutting throttle stops smoothly via inertia, not instantaneously.
        double beforeStop = ship.SpeedMs;
        ship.Step(new MaritimeControlInput(Throttle: 0.0, Rudder: 0.0), ConstantWaterQuery.OpenOcean, 0.0, 0.0, Dt);
        Assert.True(ship.SpeedMs > beforeStop * 0.9 && ship.SpeedMs < beforeStop);
    }

    [Fact]
    public void AnalyticalSwell_ScalesWithWeatherWind_AndAttenuatesInlandAndSubmerged()
    {
        MaritimeVesselCatalog catalog = LoadCatalog();
        var calmWeather = new WeatherPreset("calm", 0.0, 270.0, 0.14, 200.0, 0.0, 100.0, 0.0);
        var stormWeather = new WeatherPreset("storm", 18.0, 270.0, 0.14, 300.0, 0.5, 200.0, 0.05);

        MaritimeVesselSpec spec = catalog.GetRequired("coastal-steamer");
        var calmShip = new MaritimeVesselSim(20, spec, 0.0, 0.0, 0.0, seed: 42UL);
        var stormShip = new MaritimeVesselSim(21, spec, 0.0, 0.0, 0.0, seed: 42UL);
        var inlandShip = new MaritimeVesselSim(22, spec, 0.0, 0.0, 0.0, seed: 42UL);

        double maxStormRoll = 0.0;
        double maxInlandRoll = 0.0;
        for (int i = 0; i < 200; i++)
        {
            calmShip.Step(new MaritimeControlInput(0.0, 0.0), ConstantWaterQuery.OpenOcean, calmWeather, Dt);
            stormShip.Step(new MaritimeControlInput(0.0, 0.0), ConstantWaterQuery.OpenOcean, stormWeather, Dt);
            inlandShip.Step(new MaritimeControlInput(0.0, 0.0), ConstantWaterQuery.InlandRiver, stormWeather, Dt);
            Assert.Equal(0.0, calmShip.SwellRollDeg);
            maxStormRoll = DeterministicMath.Max(maxStormRoll, DeterministicMath.Abs(stormShip.SwellRollDeg));
            maxInlandRoll = DeterministicMath.Max(maxInlandRoll, DeterministicMath.Abs(inlandShip.SwellRollDeg));
        }

        Assert.True(maxStormRoll > 3.0);
        Assert.True(maxInlandRoll < maxStormRoll * 0.25);

        // Submerged submarine feels drastically reduced swell compared to surfaced.
        var sub = new MaritimeVesselSim(23, catalog.GetRequired("type-viic-uboat"), 0.0, 0.0, 0.0, seed: 77UL);
        for (int i = 0; i < 450; i++)
        {
            sub.Step(new MaritimeControlInput(0.4, 0.0, HostileAircraftAlert: true), ConstantWaterQuery.OpenOcean, stormWeather, Dt);
        }

        Assert.Equal(SubmarineState.Submerged, sub.State);
        Assert.True(sub.DepthM > 25.0);
        Assert.True(DeterministicMath.Abs(sub.SwellRollDeg) < 1.0);
    }

    [Fact]
    public void SubmarineCrashDive_DepthGating_GunImmunity_And_CannotDiveEmergencyBlow()
    {
        MaritimeVesselCatalog catalog = LoadCatalog();
        MaritimeVesselSpec uboatSpec = catalog.GetRequired("type-viic-uboat");

        // Shallow shoal (< 20 m) blocks diving.
        var shallowSub = new MaritimeVesselSim(30, uboatSpec, 0.0, 0.0);
        for (int i = 0; i < 50; i++)
        {
            shallowSub.Step(new MaritimeControlInput(0.2, 0.0, HostileAircraftAlert: true), ConstantWaterQuery.ShallowShoal, 4.0, 90.0, Dt);
        }

        Assert.False(shallowSub.CanDive);
        Assert.Equal(SubmarineState.Surfaced, shallowSub.State);
        Assert.Equal(0.0, shallowSub.DepthM);

        // Deep water (>= 20 m) executes 30 s crash dive at -15 deg bow-down pitch and silences deck gun.
        var deepSub = new MaritimeVesselSim(31, uboatSpec, 0.0, 0.0);
        deepSub.Step(new MaritimeControlInput(0.4, 0.0, HostileAircraftAlert: true), ConstantWaterQuery.OpenOcean, 0.0, 0.0, Dt);
        Assert.Equal(SubmarineState.CrashDiving, deepSub.State);
        Assert.True(deepSub.BallastVentActive);
        Assert.False(deepSub.DeckAaaActive);
        Assert.InRange(deepSub.PitchDeg, -18.5, -3.0);

        bool gunHitBelow6mDeflected = false;
        double diveTime = Dt;
        for (int i = 0; i < 400; i++)
        {
            deepSub.Step(new MaritimeControlInput(0.4, 0.0, HostileAircraftAlert: true), ConstantWaterQuery.OpenOcean, 0.0, 0.0, Dt);
            diveTime += Dt;
            if (deepSub.DepthM > 6.5 && !gunHitBelow6mDeflected)
            {
                bool hit = deepSub.ApplyProjectileHit(new MaritimeProjectileHit(
                    VesselHitZone.Midships, VesselWeaponKind.Cannon20mm, 19.0, 40.0, 0.0, 0.0, IsWaterline: true));
                Assert.False(hit);
                gunHitBelow6mDeflected = true;
            }

            if (deepSub.State == SubmarineState.Submerged)
            {
                break;
            }
        }

        Assert.True(gunHitBelow6mDeflected);
        Assert.Equal(SubmarineState.Submerged, deepSub.State);
        Assert.InRange(diveTime, 25.0, 45.0);
        Assert.Equal(0.0, deepSub.Wake.Intensity01);

        // Underwater near-miss shock remains lethal past 6 m gun-immunity depth.
        double preHull = deepSub.Damage.PressureHullIntegrity01;
        bool shockApplied = deepSub.ApplyUnderwaterShock(new MaritimeBlastShock(
            deepSub.WorldPosition + new Vec3(5.0, 0.0, 4.0),
            ExplosiveKg: 136.0,
            DamageRadiusM: 19.0,
            ExplosiveFillerKind.Tnt,
            ImpactMediumKind.Water));
        Assert.True(shockApplied);
        Assert.True(deepSub.Damage.PressureHullIntegrity01 < preHull);

        // Out-of-range underwater shock (> 1.5 * damageRadiusM) deals zero damage.
        double postFirstShock = deepSub.Damage.PressureHullIntegrity01;
        bool missApplied = deepSub.ApplyUnderwaterShock(new MaritimeBlastShock(
            deepSub.WorldPosition + new Vec3(40.0, 0.0, 0.0),
            ExplosiveKg: 136.0,
            DamageRadiusM: 19.0,
            ExplosiveFillerKind.Tnt,
            ImpactMediumKind.Water));
        Assert.False(missApplied);
        Assert.Equal(postFirstShock, deepSub.Damage.PressureHullIntegrity01);

        // Drive pressure hull below 60% via underwater shock -> CannotDive + emergency blow to surface.
        deepSub.ApplyUnderwaterShock(new MaritimeBlastShock(
            deepSub.WorldPosition + new Vec3(2.0, 0.0, 2.0),
            ExplosiveKg: 110.0,
            DamageRadiusM: 22.0,
            ExplosiveFillerKind.RdxCompB,
            ImpactMediumKind.Water));
        Assert.True(deepSub.Damage.CannotDive);
        Assert.True(deepSub.EmergencyBlowActive || deepSub.State == SubmarineState.Sinking);
    }

    [Fact]
    public void WaterlineRocketAndSkipBomb_ArmorCalibration_And_ProgressiveSinkingWithHazards()
    {
        MaritimeVesselCatalog catalog = LoadCatalog();

        // Heavy light-cruiser belt (50 mm) shrugs off MG fire (7-9 mm pen).
        var cruiser = new MaritimeVesselSim(40, catalog.GetRequired("light-cruiser"), 0.0, 0.0);
        bool mgPen = cruiser.ApplyProjectileHit(new MaritimeProjectileHit(
            VesselHitZone.Midships, VesselWeaponKind.MachineGun, 9.0, 20.0, 0.0, 0.0, IsWaterline: true));
        Assert.False(mgPen);
        Assert.Equal(1.0, cruiser.Damage.HullIntegrity01);
        Assert.Equal(0.0, cruiser.Damage.TotalFlood01);

        // DeckArmament strafing suppresses cruiser AAA mounts.
        bool aaaHit = cruiser.ApplyProjectileHit(new MaritimeProjectileHit(
            VesselHitZone.DeckArmament, VesselWeaponKind.Cannon20mm, 19.0, 18.0, 0.0, 0.0));
        Assert.True(aaaHit);
        Assert.True(cruiser.Damage.DeckArmamentSilenced);

        // Waterline RP-3 rocket breach on freighter causes rapid compartment flooding + trim/list.
        var freighter = new MaritimeVesselSim(41, catalog.GetRequired("freighter"), 0.0, 0.0);
        bool rocketHit = freighter.ApplyProjectileHit(new MaritimeProjectileHit(
            VesselHitZone.Bow, VesselWeaponKind.Rocket, 40.0, 55.0, 12.0, 8.5, IsWaterline: true, SideSign: 1.0));
        Assert.True(rocketHit);
        Assert.True(freighter.Damage.GetCompartmentFlood01(0) > 0.10);
        Assert.True(freighter.Damage.TrimPitchDeg < -1.0); // Bow flood => bow-down pitch
        Assert.True(freighter.Damage.ListRollDeg > 0.0);   // Starboard hit => starboard roll
        for (int i = 0; i < 150; i++)
        {
            freighter.Step(new MaritimeControlInput(0.0, 0.0), ConstantWaterQuery.OpenOcean, 0.0, 0.0, Dt);
        }
        Assert.True(freighter.Damage.TrimPitchDeg < -4.0);

        // Skip-bomb + incendiary on oil tanker triggers TankerBleve + oil slick ignition + progressive Sinking -> Sunk.
        var tanker = new MaritimeVesselSim(42, catalog.GetRequired("oil-tanker"), 0.0, 0.0);
        tanker.ApplyProjectileHit(new MaritimeProjectileHit(
            VesselHitZone.Midships, VesselWeaponKind.SkipBomb, 45.0, 260.0, 279.0, 24.0, IsIncendiary: true, IsWaterline: true, SideSign: -1.0));
        Assert.True(tanker.Damage.OilSlickActive);
        Assert.True(tanker.Damage.OilSlickIgnited);
        Assert.Equal(SubmarineState.Sinking, tanker.State);

        bool sawBleve = false;
        while (tanker.Damage.TryDequeueHazardEvent(out MaritimeHazardEvent evt))
        {
            if (evt.Kind == MaritimeHazardEventKind.TankerBleve && evt.IsCatastrophic)
            {
                sawBleve = true;
            }
        }

        Assert.True(sawBleve);
        double preOilRadius = tanker.Damage.OilSlickRadiusM;
        for (int i = 0; i < 400; i++)
        {
            tanker.Step(new MaritimeControlInput(0.0, 0.0), ConstantWaterQuery.OpenOcean, 5.0, 180.0, Dt);
        }

        Assert.True(tanker.Damage.OilSlickRadiusM > preOilRadius);
        Assert.Equal(SubmarineState.Sunk, tanker.State);
    }

    [Fact]
    public void Determinism_And_ZeroAllocation_OverTenThousandTicks()
    {
        MaritimeVesselCatalog catalog = LoadCatalog();
        MaritimeVesselSpec subSpec = catalog.GetRequired("type-viic-uboat");
        var weather = new WeatherPreset("breezy", 6.5, 240.0, 0.14, 300.0, 0.2, 150.0, 0.02);

        ulong hashA = RunScenario(subSpec, weather);
        ulong hashB = RunScenario(subSpec, weather);
        Assert.Equal(hashA, hashB);

        var sim = new MaritimeVesselSim(99, subSpec, 0.0, 0.0, 0.25, seed: 12345UL);
        var input = new MaritimeControlInput(Throttle: 0.65, Rudder: 0.25, HostileAircraftAlert: false);
        for (int i = 0; i < 200; i++)
        {
            sim.Step(input, ConstantWaterQuery.OpenOcean, weather, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => sim = new MaritimeVesselSim(99, subSpec, 0.0, 0.0, 0.25, seed: 12345UL),
            body: () =>
            {
                for (int i = 0; i < 10_000; i++)
                {
                    sim.Step(input, ConstantWaterQuery.OpenOcean, weather, Dt);
                }
            });
        Assert.Equal(0, allocated);
    }

    [Fact]
    public void GetInterpolatedPose_InterpolatesSmoothly_HandlesHeadingWraparound_AndZeroAlloc()
    {
        MaritimeVesselCatalog catalog = LoadCatalog();
        MaritimeVesselSpec subSpec = catalog.GetRequired("type-viic-uboat");
        var weather = new WeatherPreset("breezy", 6.5, 240.0, 0.14, 300.0, 0.2, 150.0, 0.02);

        // 1. Before first Step, alpha=0/0.5/1 all return exact spawn pose (zero jump).
        double spawnE = 120.0;
        double spawnN = -45.0;
        double spawnHdg = DeterministicMath.Pi - 0.01;
        var sim = new MaritimeVesselSim(101, subSpec, spawnE, spawnN, spawnHdg, seed: 42UL);
        sim.GetInterpolatedPose(0.0, out double e0, out double n0, out double z0, out double d0, out double h0, out double r0, out double p0);
        Assert.Equal(spawnE, e0, 9);
        Assert.Equal(spawnN, n0, 9);
        Assert.Equal(0.0, z0, 9);
        Assert.Equal(0.0, d0, 9);
        Assert.Equal(spawnHdg, h0, 9);
        Assert.Equal(0.0, r0, 9);
        Assert.Equal(0.0, p0, 9);

        // 2. Accelerate and steer starboard across the +pi / -pi heading wraparound boundary.
        var turnRight = new MaritimeControlInput(Throttle: 0.9, Rudder: 1.0);
        bool crossedBoundary = false;
        for (int i = 0; i < 80; i++)
        {
            sim.Step(turnRight, ConstantWaterQuery.OpenOcean, weather, Dt);
            if (sim.PrevHeadingRad > 2.5 && sim.HeadingRad < -2.5)
            {
                crossedBoundary = true;
                sim.GetInterpolatedPose(0.5, out _, out _, out _, out _, out double midHdg, out _, out _);
                // Shortest arc across ±pi must stay near ±pi, never jumping through 0.
                Assert.True(DeterministicMath.Abs(midHdg) > 2.8, $"Expected shortest-arc wrap near ±pi, got {midHdg}");
                break;
            }
        }
        Assert.True(crossedBoundary, "Vessel should cross +pi -> -pi boundary when turning starboard");

        // 3. Monotonic interpolation across 0.0 -> 0.25 -> 0.5 -> 0.75 -> 1.0 during crash dive.
        var diveCmd = new MaritimeControlInput(Throttle: 0.85, Rudder: 0.0, HostileAircraftAlert: true, RequestDive: true);
        for (int i = 0; i < 15; i++)
        {
            sim.Step(diveCmd, ConstantWaterQuery.OpenOcean, weather, Dt);
        }
        Assert.Equal(SubmarineState.CrashDiving, sim.State);
        Assert.True(sim.DepthM > sim.PrevDepthM);

        double prevD = -1.0;
        double prevDist = -1.0;
        double[] alphas = { 0.0, 0.25, 0.5, 0.75, 1.0 };
        foreach (double a in alphas)
        {
            sim.GetInterpolatedPose(a, out double ie, out double inorth, out double iz, out double id, out _, out _, out _);
            double distFromPrev = DeterministicMath.Sqrt(
                (ie - sim.PrevEastM) * (ie - sim.PrevEastM) + (inorth - sim.PrevNorthM) * (inorth - sim.PrevNorthM));
            Assert.True(id >= prevD);
            Assert.True(distFromPrev >= prevDist - 1e-9);
            Assert.True(iz <= 0.0);
            prevD = id;
            prevDist = distFromPrev;
        }

        // 4. Zero heap allocations on hot render path.
        double sink = 0.0;
        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => sink = 0.0,
            body: () =>
            {
                for (int i = 0; i < 10_000; i++)
                {
                    sim.GetInterpolatedPose(0.5, out double ae, out double an, out double az, out double ad, out double ah, out double ar, out double ap);
                    sink += ae + an + az + ad + ah + ar + ap;
                }
            });
        Assert.Equal(0, allocated);
        Assert.True(double.IsFinite(sink));
    }

    private static ulong RunScenario(MaritimeVesselSpec spec, WeatherPreset weather)
    {
        var sim = new MaritimeVesselSim(77, spec, 100.0, 200.0, 0.5, seed: 987654321UL);
        for (int i = 0; i < 600; i++)
        {
            bool alert = i >= 120 && i < 420;
            double rudder = i < 120 ? 0.35 : -0.2;
            sim.Step(new MaritimeControlInput(0.7, rudder, HostileAircraftAlert: alert), ConstantWaterQuery.OpenOcean, weather, Dt);
            if (i == 50)
            {
                sim.ApplyProjectileHit(new MaritimeProjectileHit(
                    VesselHitZone.Superstructure, VesselWeaponKind.Cannon20mm, 19.0, 12.0, 0.0, 0.0, IsIncendiary: true));
            }
        }

        return sim.StateHash();
    }
}
