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
        Assert.True(stores.Length >= 65);

        var byId = stores.ToDictionary(s => s.Id, StringComparer.Ordinal);
        Assert.Equal(WarheadClass.ArmorPiercing, byId["ijn-type99-800-ap"].WarheadClass);
        Assert.Equal(ExplosiveFillerKind.Tnt, byId["ijn-type99-800-ap"].ExplosiveFiller);
        Assert.Equal(WarheadClass.GeneralPurpose, byId["ijn-type80-800-he"].WarheadClass);
        Assert.Equal(WarheadClass.Torpedo, byId["it-f200-torp"].WarheadClass);
        Assert.Equal(ExplosiveFillerKind.Aluminized, byId["it-f200-torp"].ExplosiveFiller);
        foreach (string gpId in new[] { "ija-50kg", "ija-100kg", "ija-250kg", "it-50t", "it-100m", "it-250m", "it-500m" })
        {
            Assert.Equal(WarheadClass.GeneralPurpose, byId[gpId].WarheadClass);
            Assert.Equal(ExplosiveFillerKind.Tnt, byId[gpId].ExplosiveFiller);
        }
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

    [Fact]
    public void Catalogue_IncludesHistoricalSapAndIncendiaryStores_AndAllAircraftLoadoutsValidate()
    {
        StoreDefinition[] stores = StoreLoader.LoadFromDirectory(StoresDir);
        Assert.True(stores.Length >= 27);
        var byId = stores.ToDictionary(s => s.Id, StringComparer.Ordinal);

        StoreDefinition sap = byId["uk-sap-500"];
        Assert.Equal(WarheadClass.SemiArmorPiercing, sap.WarheadClass);
        Assert.Equal(ExplosiveFillerKind.Amatol, sap.ExplosiveFiller);
        Assert.Equal(0.12, sap.FuzeDelaySeconds);

        StoreDefinition sbc = byId["uk-sbc-4lb"];
        Assert.Equal(WarheadClass.IncendiaryThermite, sbc.WarheadClass);
        Assert.Equal(ExplosiveFillerKind.ThermiteMagnesium, sbc.ExplosiveFiller);

        StoreDefinition m76 = byId["an-m76-500-inc"];
        Assert.Equal(WarheadClass.IncendiaryOil, m76.WarheadClass);
        Assert.Equal(ExplosiveFillerKind.HydrocarbonFuel, m76.ExplosiveFiller);

        int validatedLoadouts = 0;
        foreach (string dir in Directory.GetDirectories(AircraftRoot))
        {
            string loadoutPath = Path.Combine(dir, "loadouts.json");
            if (!File.Exists(loadoutPath)) continue;
            LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(dir);
            Assert.NotEmpty(loadouts);
            foreach (LoadoutDefinition loadout in loadouts)
            {
                foreach (StoreStation station in loadout.Stations)
                {
                    Assert.True(byId.ContainsKey(station.StoreId),
                        $"{Path.GetFileName(dir)}/{loadout.Name}: missing store '{station.StoreId}'");
                }
                validatedLoadouts++;
            }
        }
        Assert.True(validatedLoadouts >= 25);

        Assert.Contains(LoadoutLoader.LoadFromDirectory(Path.Combine(AircraftRoot, "lancaster-b1")),
            l => l.Name == "cookie+12xSBC-inc");
        Assert.Contains(LoadoutLoader.LoadFromDirectory(Path.Combine(AircraftRoot, "mosquito-fb6")),
            l => l.Name == "4x500lb-SAP");
        Assert.Contains(LoadoutLoader.LoadFromDirectory(Path.Combine(AircraftRoot, "b17g")),
            l => l.Name == "12x500lb-M76-inc");

        // Spec 0129 transport cargo & paratroop stores and loadouts.
        StoreDefinition crate = byId["supply-crate-500kg"];
        Assert.Equal(StoreKind.Cargo, crate.Kind);
        Assert.Equal(500.0, crate.MassKg);
        Assert.Equal(0.0, crate.CdAttached);
        Assert.Equal(0.0, crate.ExplosiveMassKg);
        Assert.Equal(0.0, crate.DamageRadiusM);

        StoreDefinition para = byId["paratroop-stick"];
        Assert.Equal(StoreKind.Paratroop, para.Kind);
        Assert.Equal(120.0, para.MassKg);
        Assert.Equal(0.0, para.CdAttached);
        Assert.Equal(0.0, para.ExplosiveMassKg);
        Assert.Equal(0.0, para.DamageRadiusM);

        foreach (string transportId in new[] { "c47", "ju52-3m" })
        {
            LoadoutDefinition[] transportLoadouts = LoadoutLoader.LoadFromDirectory(Path.Combine(AircraftRoot, transportId));
            Assert.Contains(transportLoadouts, l => l.Name == "supply-cargo");
            Assert.Contains(transportLoadouts, l => l.Name == "paratroop-stick");
        }
    }
}
