using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0011 S5 goal 1: the store catalogue (<c>game/assets/stores/stores.json</c>)
/// loads and validates in the engine-free core. Every number is cited in the file; these
/// tests pin the catalogue so a data edit that drops a type or a dimension fails loudly.
/// </summary>
public sealed class StoreLoaderTests
{
    private static StoreDefinition[] Load() =>
        StoreLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "stores"));

    private static StoreDefinition Get(StoreDefinition[] stores, string id) =>
        stores.First(s => s.Id == id);

    [Fact]
    public void Catalogue_LoadsEveryRequiredType()
    {
        StoreDefinition[] stores = Load();
        string[] required =
        {
            "an-m64-500", "an-m65-1000",
            "uk-mc-500", "uk-mc-1000", "uk-hc-4000",
            "sc-50", "sc-250", "sc-500",
            "fab-50sv", "fab-100", "fab-250sv", "fab-500sv",
            "rp3-60", "hvar-5in", "wgr-21", "rs-82", "rs-132",
            "an-m57-250", "an-m66-2000", "uk-mc-250", "sc-1000",
            "tank-75us", "tank-108us", "tank-150us", "tank-45imp", "tank-90imp",
            "tank-300l-lw", "tank-30imp-slipper", "tank-90imp-slipper", "tank-200l-ija",
            "ijn-type99-800-ap", "ijn-type80-800-he",
            "ija-50kg", "ija-100kg", "ija-250kg",
            "it-f200-torp", "it-50t", "it-100m", "it-250m", "it-500m",
        };
        foreach (string id in required)
        {
            Assert.Contains(stores, s => s.Id == id);
        }
    }

    [Fact]
    public void Ids_AreUniqueAndEverySourceIsCited()
    {
        StoreDefinition[] stores = Load();
        Assert.Equal(stores.Length, stores.Select(s => s.Id).Distinct().Count());
        foreach (StoreDefinition store in stores)
        {
            Assert.False(string.IsNullOrWhiteSpace(store.Source), $"{store.Id} has no source");
        }
    }

    [Fact]
    public void Bombs_AreBombsWithExplosiveAndRadius()
    {
        StoreDefinition[] stores = Load();
        foreach (string id in new[]
        {
            "an-m57-250", "an-m64-500", "an-m65-1000", "an-m66-2000",
            "uk-mc-250", "uk-mc-500", "uk-mc-1000", "uk-hc-4000",
            "sc-50", "sc-250", "sc-500", "sc-1000",
            "fab-50sv", "fab-100", "fab-250sv", "fab-500sv",
            "ijn-type99-800-ap", "ijn-type80-800-he",
            "ija-50kg", "ija-100kg", "ija-250kg",
            "it-50t", "it-100m", "it-250m", "it-500m",
        })
        {
            StoreDefinition s = Get(stores, id);
            Assert.Equal(StoreKind.Bomb, s.Kind);
            Assert.True(s.ExplosiveMassKg > 0.0, $"{id} explosive");
            Assert.True(s.DamageRadiusM > 0.0, $"{id} radius");
            Assert.Equal(0.0, s.MotorThrustN, 2);
        }
    }

    [Fact]
    public void Rockets_HaveAMotorAndNoFuelCapacity()
    {
        StoreDefinition[] stores = Load();
        foreach (string id in new[] { "rp3-60", "hvar-5in", "r4m-orkan", "wgr-21", "rs-82", "rs-132" })
        {
            StoreDefinition s = Get(stores, id);
            Assert.Equal(StoreKind.Rocket, s.Kind);
            Assert.True(s.MotorThrustN > 0.0, $"{id} thrust");
            Assert.True(s.MotorBurnSeconds > 0.0, $"{id} burn");
            Assert.True(s.PropellantMassKg > 0.0, $"{id} propellant");
            Assert.True(s.PropellantMassKg < s.MassKg, $"{id} propellant < mass");
            Assert.Equal(0.0, s.FuelCapacityKg, 2);
        }
    }

    [Fact]
    public void DropTanks_HaveFuelCapacityAndNoExplosive()
    {
        StoreDefinition[] stores = Load();
        foreach (string id in new[]
        {
            "tank-75us", "tank-108us", "tank-150us", "tank-45imp", "tank-90imp",
            "tank-300l-lw", "tank-30imp-slipper", "tank-90imp-slipper", "tank-200l-ija",
        })
        {
            StoreDefinition s = Get(stores, id);
            Assert.Equal(StoreKind.DropTank, s.Kind);
            Assert.True(s.FuelCapacityKg > 0.0, $"{id} capacity");
            Assert.Equal(0.0, s.ExplosiveMassKg, 2);
            Assert.Equal(0.0, s.DamageRadiusM, 2);
        }
    }

    [Fact]
    public void ReferenceArea_MatchesTheStatedDiameter()
    {
        StoreDefinition[] stores = Load();
        foreach (StoreDefinition s in stores)
        {
            double bodyArea = DeterministicMath.Pi * 0.25 * s.DiameterM * s.DiameterM;
            // The reference area must be at least the body frontal area; rockets may use a
            // larger area (including the fin span) for the tumbling free-fall drag.
            Assert.True(s.ReferenceAreaM2 >= bodyArea - 0.002,
                $"{s.Id} reference area {s.ReferenceAreaM2} must be >= body area {bodyArea}");
        }
    }

    [Fact]
    public void Cookie_IsTheHeaviestAndLargestBomb()
    {
        StoreDefinition s = Get(Load(), "uk-hc-4000");
        Assert.Equal(1814.0, s.MassKg, 1.0);
        Assert.Equal(1360.0, s.ExplosiveMassKg, 1.0);
        Assert.Equal(0.94, s.DiameterM, 0.01);
    }

    [Fact]
    public void Parse_RejectsUnknownKindAndDuplicateId()
    {
        Assert.Throws<InvalidDataException>(() => StoreLoader.Parse(
            "{\"stores\":[{\"id\":\"x\",\"kind\":\"nuke\",\"massKg\":1,\"referenceAreaM2\":0.1,\"lengthM\":1,\"diameterM\":0.1}]}"));
        Assert.Throws<InvalidDataException>(() => StoreLoader.Parse(
            "{\"stores\":[{\"id\":\"x\",\"kind\":\"bomb\",\"massKg\":1,\"referenceAreaM2\":0.1,\"lengthM\":1,\"diameterM\":0.1,\"explosiveMassKg\":1,\"damageRadiusM\":1},{\"id\":\"x\",\"kind\":\"bomb\",\"massKg\":1,\"referenceAreaM2\":0.1,\"lengthM\":1,\"diameterM\":0.1,\"explosiveMassKg\":1,\"damageRadiusM\":1}]}"));
    }

    [Fact]
    public void SovietOrdnance_VisualFieldsAndRocketDeltaV_MatchHistoricalSpecs()
    {
        StoreDefinition[] stores = Load();
        Assert.Equal(66, stores.Length);
        StoreDefinition ijaTank = Get(stores, "tank-200l-ija");
        Assert.Equal(StoreKind.DropTank, ijaTank.Kind);
        Assert.Equal(144.0, ijaTank.FuelCapacityKg, 2);
        Assert.Equal("tank-teardrop", ijaTank.VisualProfile);
        Assert.Equal("ija-aluminum-tank", ijaTank.VisualPaintScheme);
        foreach (string tid in new[] { "lt-f5b", "uk-mk12-torp", "us-mk13-torp", "vvs-45-36an", "ijn-type91-mod2", "it-f200-torp" })
        {
            StoreDefinition torp = Get(stores, tid);
            Assert.Equal(StoreKind.Torpedo, torp.Kind);
            Assert.Equal(WarheadClass.Torpedo, torp.WarheadClass);
            Assert.True(torp.TorpedoRunSpeedMs > 15.0, $"{tid} run speed");
            Assert.True(torp.TorpedoMaxRangeM >= 2000.0, $"{tid} max range");
        }

        // Spec 0194 Japanese & Italian stores visual profiles, paint schemes & torpedo/AP parameters.
        StoreDefinition ijnAp = Get(stores, "ijn-type99-800-ap");
        Assert.Equal(797.0, ijnAp.MassKg, 2);
        Assert.Equal(22.8, ijnAp.ExplosiveMassKg, 2);
        Assert.Equal("impact+delay", ijnAp.Fuze);
        Assert.Equal(0.12, ijnAp.FuzeDelaySeconds, 3);
        Assert.Equal(2.5, ijnAp.ArmingVaneMinSeconds, 3);
        Assert.Equal("us-ap-boxfin", ijnAp.VisualProfile);
        Assert.Equal("ijn-ap-grey-band", ijnAp.VisualPaintScheme);

        StoreDefinition ijnHe = Get(stores, "ijn-type80-800-he");
        Assert.Equal(805.0, ijnHe.MassKg, 2);
        Assert.Equal(382.0, ijnHe.ExplosiveMassKg, 2);
        Assert.Equal("vvs-fab-ring", ijnHe.VisualProfile);
        Assert.Equal("ijn-navy-grey", ijnHe.VisualPaintScheme);
        Assert.True(ijnHe.EffectiveSkipCapable);

        foreach (string id in new[] { "ija-50kg", "ija-100kg", "ija-250kg" })
        {
            StoreDefinition ija = Get(stores, id);
            Assert.Equal("vvs-fab-ring", ija.VisualProfile);
            Assert.Equal("ija-olive-brown", ija.VisualPaintScheme);
            Assert.True(ija.EffectiveSkipCapable);
        }

        StoreDefinition itTorp = Get(stores, "it-f200-torp");
        Assert.Equal(900.0, itTorp.MassKg, 2);
        Assert.Equal(200.0, itTorp.ExplosiveMassKg, 2);
        Assert.Equal(20.6, itTorp.TorpedoRunSpeedMs, 2);
        Assert.Equal(3.0, itTorp.TorpedoRunDepthM, 2);
        Assert.Equal(3000.0, itTorp.TorpedoMaxRangeM, 2);
        Assert.Equal(180.0, itTorp.TorpedoArmingDistanceM, 2);
        Assert.Equal(92.0, itTorp.TorpedoMaxDropSpeedMs, 2);
        Assert.Equal(110.0, itTorp.TorpedoMaxDropAltitudeM, 2);
        Assert.Equal(18.0, itTorp.TorpedoMaxEntryPitchDeg, 2);
        Assert.Equal(20.0, itTorp.TorpedoMaxDropBankDeg, 2);
        Assert.Equal("torpedo-ww2-tailbox", itTorp.VisualProfile);
        Assert.Equal("it-torpedo-steel", itTorp.VisualPaintScheme);

        foreach (string id in new[] { "it-50t", "it-100m", "it-250m", "it-500m" })
        {
            StoreDefinition itBomb = Get(stores, id);
            Assert.Equal("lw-sc-ring", itBomb.VisualProfile);
            Assert.Equal("it-bomb-grey-blue", itBomb.VisualPaintScheme);
            Assert.True(itBomb.EffectiveSkipCapable);
        }

        foreach (string id in new[] { "fab-50sv", "fab-100", "fab-250sv", "fab-500sv" })
        {
            StoreDefinition bomb = Get(stores, id);
            Assert.Equal("vvs-fab-ring", bomb.VisualProfile);
            Assert.Equal("vvs-grey-fab", bomb.VisualPaintScheme);
            Assert.True(bomb.EffectiveSkipCapable);
        }

        StoreDefinition rs82 = Get(stores, "rs-82");
        Assert.Equal(6.8, rs82.MassKg, 2);
        Assert.Equal("rocket-rs82", rs82.VisualProfile);
        Assert.Equal("vvs-rocket-grey-green", rs82.VisualPaintScheme);

        StoreDefinition rs132 = Get(stores, "rs-132");
        Assert.Equal(23.1, rs132.MassKg, 2);
        Assert.Equal("rocket-rs132", rs132.VisualProfile);
        Assert.Equal("vvs-rocket-grey-green", rs132.VisualPaintScheme);

        // Verify simulated RS-82 (~340 m/s) and RS-132 (~350 m/s) motor burnout delta-v within ±10%.
        AssertRocketDeltaV(stores, "rs-82", 310.0, 375.0);
        AssertRocketDeltaV(stores, "rs-132", 315.0, 385.0);
    }

    private static void AssertRocketDeltaV(StoreDefinition[] stores, string storeId, double minDeltaV, double maxDeltaV)
    {
        var catalogue = stores.ToDictionary(s => s.Id, StringComparer.Ordinal);
        var loadout = new LoadoutDefinition
        {
            Name = $"probe-{storeId}",
            ReleaseMode = ReleaseMode.Single,
            Stations =
            [
                new StoreStation
                {
                    StoreId = storeId,
                    Count = 1,
                    PositionBody = new Vec3(0.0, -2.0, 0.35),
                },
            ],
        };
        var system = new StoreSystem(loadout, catalogue);
        const double launchSpeed = 110.0;
        const double dt = 1.0 / 240.0;
        Quat level = Quat.FromHeading(0.0);
        Vec3 pos = new(0.0, 0.0, 1000.0);
        Vec3 vel = level.Rotate(new Vec3(launchSpeed, 0.0, 0.0));

        system.Step(release: true, jettison: false, level, pos, vel, FlatGround.Instance, dt);
        Assert.Equal(1, system.FallingCount);

        double burnS = catalogue[storeId].MotorBurnSeconds;
        int steps = (int)System.Math.Ceiling(burnS / dt) + 2;
        double peakSpeed = launchSpeed;
        for (int i = 0; i < steps; i++)
        {
            system.Step(release: false, jettison: false, level, pos, vel, FlatGround.Instance, dt);
            if (system.FallingCount > 0)
            {
                peakSpeed = System.Math.Max(peakSpeed, system.FallingVelocityAt(0).Length);
            }
        }

        double deltaV = peakSpeed - launchSpeed;
        Assert.InRange(deltaV, minDeltaV, maxDeltaV);
    }
}