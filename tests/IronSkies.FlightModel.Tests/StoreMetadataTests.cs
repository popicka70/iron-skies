using IronSkies.FlightModel.Combat;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class StoreMetadataTests
{
    private static string StoresDir => Path.Combine(AppContext.BaseDirectory, "stores");
    private static string AircraftRoot => Path.Combine(AppContext.BaseDirectory, "aircraft");

    [Fact]
    public void Catalogue_AllStoresParseWithValidWarheadAndFiller()
    {
        StoreDefinition[] stores = StoreLoader.LoadFromDirectory(StoresDir);
        Assert.True(stores.Length >= 24);

        var byId = stores.ToDictionary(s => s.Id, StringComparer.Ordinal);
        Assert.Equal(WarheadClass.GeneralPurpose, byId["an-m64-500"].WarheadClass);
        Assert.Equal(ExplosiveFillerKind.Tnt, byId["an-m64-500"].ExplosiveFiller);
        Assert.Equal(68.0, byId["an-m64-500"].ExplosiveMassKg);
        Assert.Equal(15.0, byId["an-m64-500"].DamageRadiusM);

        Assert.Equal(WarheadClass.MediumCapacity, byId["uk-mc-500"].WarheadClass);
        Assert.Equal(ExplosiveFillerKind.Amatol, byId["uk-mc-500"].ExplosiveFiller);

        Assert.Equal(WarheadClass.HighCapacity, byId["uk-hc-4000"].WarheadClass);
        Assert.Equal(ExplosiveFillerKind.Amatol, byId["uk-hc-4000"].ExplosiveFiller);
        Assert.Equal(1360.0, byId["uk-hc-4000"].ExplosiveMassKg);
        Assert.Equal(42.0, byId["uk-hc-4000"].DamageRadiusM);

        Assert.Equal(WarheadClass.GeneralPurpose, byId["sc-500"].WarheadClass);
        Assert.Equal(ExplosiveFillerKind.Aluminized, byId["sc-500"].ExplosiveFiller);

        Assert.Equal(WarheadClass.RocketHe, byId["rp3-60"].WarheadClass);
        Assert.Equal(ExplosiveFillerKind.RdxCompB, byId["rp3-60"].ExplosiveFiller);
        Assert.Equal(WarheadClass.RocketHe, byId["wgr-21"].WarheadClass);
        Assert.Equal(ExplosiveFillerKind.Tnt, byId["wgr-21"].ExplosiveFiller);

        foreach (StoreDefinition store in stores.Where(s => s.IsDropTank))
        {
            Assert.Equal(WarheadClass.FuelTank, store.WarheadClass);
            Assert.Equal(ExplosiveFillerKind.HydrocarbonFuel, store.ExplosiveFiller);
        }
    }

    [Fact]
    public void Parser_OmittingMetadata_InfersBackwardCompatibleDefaults()
    {
        const string json = """
        {
          "stores": [
            { "id": "b1", "kind": "bomb", "massKg": 100, "referenceAreaM2": 0.05, "lengthM": 1.0, "diameterM": 0.25, "explosiveMassKg": 40, "damageRadiusM": 12 },
            { "id": "r1", "kind": "rocket", "massKg": 20, "referenceAreaM2": 0.02, "lengthM": 1.0, "diameterM": 0.1, "explosiveMassKg": 5, "damageRadiusM": 6, "motorThrustN": 2000, "motorBurnSeconds": 1.0, "propellantMassKg": 4 },
            { "id": "t1", "kind": "droptank", "massKg": 25, "referenceAreaM2": 0.06, "lengthM": 1.2, "diameterM": 0.3, "fuelCapacityKg": 180 }
          ]
        }
        """;

        StoreDefinition[] parsed = StoreLoader.Parse(json);
        Assert.Equal(WarheadClass.GeneralPurpose, parsed[0].WarheadClass);
        Assert.Equal(ExplosiveFillerKind.Tnt, parsed[0].ExplosiveFiller);
        Assert.Equal(WarheadClass.RocketHe, parsed[1].WarheadClass);
        Assert.Equal(ExplosiveFillerKind.Tnt, parsed[1].ExplosiveFiller);
        Assert.Equal(WarheadClass.FuelTank, parsed[2].WarheadClass);
        Assert.Equal(ExplosiveFillerKind.HydrocarbonFuel, parsed[2].ExplosiveFiller);
    }

    [Fact]
    public void Parser_RejectsUnknownWarheadOrFiller()
    {
        const string badWarhead = """
        { "stores": [ { "id": "x", "kind": "bomb", "massKg": 100, "referenceAreaM2": 0.05, "lengthM": 1.0, "diameterM": 0.25, "explosiveMassKg": 40, "damageRadiusM": 12, "warheadType": "plasma" } ] }
        """;
        const string badFiller = """
        { "stores": [ { "id": "x", "kind": "bomb", "massKg": 100, "referenceAreaM2": 0.05, "lengthM": 1.0, "diameterM": 0.25, "explosiveMassKg": 40, "damageRadiusM": 12, "explosiveType": "antimatter" } ] }
        """;
        Assert.Throws<InvalidDataException>(() => StoreLoader.Parse(badWarhead));
        Assert.Throws<InvalidDataException>(() => StoreLoader.Parse(badFiller));
    }
}
