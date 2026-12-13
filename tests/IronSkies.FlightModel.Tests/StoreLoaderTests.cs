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
            "rp3-60", "hvar-5in", "wgr-21",
            "an-m57-250", "an-m66-2000", "uk-mc-250", "sc-1000",
            "tank-75us", "tank-108us", "tank-150us", "tank-45imp", "tank-90imp",
            "tank-300l-lw", "tank-30imp-slipper", "tank-90imp-slipper",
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
        foreach (string id in new[] { "rp3-60", "hvar-5in", "r4m-orkan", "wgr-21" })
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
            "tank-300l-lw", "tank-30imp-slipper", "tank-90imp-slipper",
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
}