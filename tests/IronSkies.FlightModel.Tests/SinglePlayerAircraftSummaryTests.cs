using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class SinglePlayerAircraftSummaryTests
{
    private static readonly string AircraftRoot = Path.Combine(AppContext.BaseDirectory, "aircraft");
    private static readonly string StoresPath = Path.Combine(AppContext.BaseDirectory, "stores", "stores.json");

    [Fact]
    public void EraFilteringPartitionsEntireFleetWithValidDefaults()
    {
        AircraftCatalogEntry[] all = AircraftCatalog.LoadFromDirectory(AircraftRoot);
        Assert.True(all.Length >= 54, $"Expected >= 54 fleet aircraft, found {all.Length}");

        AircraftCatalogEntry[] ww1 = AircraftCatalog.FilterByEra(all, AircraftEra.Ww1);
        AircraftCatalogEntry[] ww2 = AircraftCatalog.FilterByEra(all, AircraftEra.Ww2);

        Assert.Equal(5, ww1.Length);
        Assert.Equal(all.Length - ww1.Length, ww2.Length);
        Assert.All(ww1, e => Assert.Equal(AircraftEra.Ww1, e.Era));
        Assert.All(ww2, e => Assert.Equal(AircraftEra.Ww2, e.Era));

        // Preferred aircraft in the same era is preserved; cross-era preference falls back to era default.
        Assert.Equal("sopwith-camel", AircraftCatalog.ResolveAircraftForEra(all, AircraftEra.Ww1, "sopwith-camel"));
        Assert.Equal(
            AircraftCatalog.DefaultWw1AircraftId,
            AircraftCatalog.ResolveAircraftForEra(all, AircraftEra.Ww1, "spitfire-mk9"));
        Assert.Equal("bf109-g6", AircraftCatalog.ResolveAircraftForEra(all, AircraftEra.Ww2, "bf109-g6"));
        Assert.Equal(
            AircraftCatalog.DefaultAircraftId,
            AircraftCatalog.ResolveAircraftForEra(all, AircraftEra.Ww2, "fokker-dr1"));
    }

    [Fact]
    public void FormatSpecsCoversAllFleetAircraftIncludingWw1RotaryJetsBombersAndJapan()
    {
        AircraftCatalogEntry[] all = AircraftCatalog.LoadFromDirectory(AircraftRoot);
        Assert.True(all.Length >= 54);

        var byId = new Dictionary<string, SinglePlayerAircraftSpecs>(StringComparer.Ordinal);
        foreach (AircraftCatalogEntry entry in all)
        {
            string dir = Path.Combine(AircraftRoot, entry.Id);
            AircraftDefinition def = AircraftLoader.LoadFromDirectory(dir);
            string gunnersPath = Path.Combine(dir, "gunners.json");
            GunMountDefinition[]? mounts = File.Exists(gunnersPath)
                ? GunnerLoader.Parse(File.ReadAllText(gunnersPath))
                : null;

            SinglePlayerAircraftSpecs specs = SinglePlayerAircraftSummaryModel.FormatSpecs(def, mounts);
            Assert.Equal(entry.Id, specs.Id);
            Assert.Equal(entry.Era, specs.Era);
            Assert.NotEmpty(specs.DisplayName);
            Assert.NotEmpty(specs.ServiceKey);
            Assert.True(specs.EngineCount >= 1);
            Assert.True(specs.WingSpanM > 3.0);
            Assert.True(specs.LoadedMassKg > 200.0);
            Assert.DoesNotContain("Left", specs.FixedArmamentSummary, StringComparison.OrdinalIgnoreCase);
            Assert.DoesNotContain("Right", specs.FixedArmamentSummary, StringComparison.OrdinalIgnoreCase);
            byId[entry.Id] = specs;
        }

        Assert.Equal(AircraftPowerplantKind.Rotary, byId["fokker-dr1"].PowerplantKind);
        Assert.Equal("single.service.ww1_germany", byId["fokker-dr1"].ServiceKey);
        Assert.Equal("2× 7.92 mm lMG 08/15", byId["fokker-dr1"].FixedArmamentSummary);

        Assert.Equal(AircraftPowerplantKind.Piston, byId["albatros-dva"].PowerplantKind);
        Assert.Equal(AircraftPowerplantKind.Rotary, byId["sopwith-camel"].PowerplantKind);
        Assert.Equal("single.service.ww1_uk", byId["sopwith-camel"].ServiceKey);
        Assert.Equal("single.service.ww1_france", byId["nieuport-17"].ServiceKey);

        Assert.Equal(AircraftPowerplantKind.Turbojet, byId["me262-a1a"].PowerplantKind);
        Assert.Equal(AircraftPowerplantKind.Rocket, byId["me163-b1a"].PowerplantKind);

        Assert.Equal("single.service.ww2_japan", byId["a6m2"].ServiceKey);
        Assert.Contains("20 mm Type 99", byId["a6m2"].FixedArmamentSummary);
        Assert.Contains("7.7 mm Type 97", byId["a6m2"].FixedArmamentSummary);

        Assert.Equal(9, byId["b17g"].DefensiveStationCount);
        Assert.Equal(13, byId["b17g"].DefensiveBarrelCount);
        Assert.Equal("13× .50 cal M2", byId["b17g"].DefensiveArmamentSummary);
    }

    [Fact]
    public void FormatLoadoutSummarizesExternalInternalStoresAndCleanAirframe()
    {
        StoreDefinition[] storeDefs = StoreLoader.Parse(File.ReadAllText(StoresPath));
        Dictionary<string, StoreDefinition> catalogue = storeDefs.ToDictionary(s => s.Id, StringComparer.Ordinal);

        SinglePlayerLoadoutSummary clean = SinglePlayerAircraftSummaryModel.FormatLoadout(null, catalogue);
        Assert.False(clean.HasLoadout);
        Assert.Equal(0.0, clean.TotalMassKg);

        LoadoutDefinition[] bf109Loadouts = LoadoutLoader.Parse(
            File.ReadAllText(Path.Combine(AircraftRoot, "bf109-g6", "loadouts.json")));
        LoadoutDefinition sc250 = bf109Loadouts.First(l => l.Name == "1xsc250");
        SinglePlayerLoadoutSummary extSummary = SinglePlayerAircraftSummaryModel.FormatLoadout(sc250, catalogue);
        Assert.True(extSummary.HasLoadout);
        Assert.Equal(1, extSummary.ExternalStoreCount);
        Assert.Equal(0, extSummary.InternalStoreCount);
        Assert.True(extSummary.TotalMassKg >= 200.0);
        Assert.Contains("1× ", extSummary.StoresText);

        LoadoutDefinition[] b17Loadouts = LoadoutLoader.Parse(
            File.ReadAllText(Path.Combine(AircraftRoot, "b17g", "loadouts.json")));
        LoadoutDefinition bayLoad = b17Loadouts.First(l => l.Name == "12x500lb");
        SinglePlayerLoadoutSummary baySummary = SinglePlayerAircraftSummaryModel.FormatLoadout(bayLoad, catalogue);
        Assert.True(baySummary.HasLoadout);
        Assert.Equal(0, baySummary.ExternalStoreCount);
        Assert.Equal(12, baySummary.InternalStoreCount);
        Assert.Contains("12× ", baySummary.StoresText);
    }

    [Fact]
    public void FormatCompactLiveryLineHandlesPresetUnmarkedAndCustomCodes()
    {
        string? dir = AppContext.BaseDirectory;
        string? repoRoot = null;
        while (!string.IsNullOrEmpty(dir))
        {
            if (File.Exists(Path.Combine(dir, "game", "assets", "liveries", "markings.json")))
            {
                repoRoot = dir;
                break;
            }

            dir = Directory.GetParent(dir)?.FullName;
        }

        Assert.NotNull(repoRoot);
        string liveriesDir = Path.Combine(repoRoot!, "game", "assets", "liveries");
        var cat = new AircraftLiveryCatalog();
        cat.LoadMarkingsJson(File.ReadAllText(Path.Combine(liveriesDir, "markings.json")));
        cat.LoadImmatriculationsJson(File.ReadAllText(Path.Combine(liveriesDir, "immatriculations.json")));
        cat.LoadAircraftLiveryJson(
            "spitfire-mk9",
            File.ReadAllText(Path.Combine(repoRoot!, "game", "assets", "aircraft", "spitfire-mk9", "livery.json")));

        Assert.True(cat.TryResolve("spitfire-mk9", AircraftLiverySelection.Empty, out ResolvedAircraftLivery resolvedDefault));
        string defaultLine = SinglePlayerAircraftSummaryModel.FormatCompactLiveryLine(
            resolvedDefault, "Unmarked", "Custom");
        Assert.Contains(resolvedDefault.Camouflage.DisplayName, defaultLine);
        Assert.Contains(resolvedDefault.Markings.DisplayName, defaultLine);

        Assert.True(cat.TryResolve(
            "spitfire-mk9",
            new AircraftLiverySelection(
                resolvedDefault.Selection.CamouflageId,
                AircraftLiverySelection.NoneId,
                AircraftLiverySelection.CustomImmatriculationId,
                "SK-44",
                "yellow"),
            out ResolvedAircraftLivery resolvedCustom));
        string customLine = SinglePlayerAircraftSummaryModel.FormatCompactLiveryLine(
            resolvedCustom, "Unmarked", "Custom");
        Assert.Contains("Unmarked", customLine);
        Assert.Contains("Custom: SK-44", customLine);
    }

    [Fact]
    public void ItalianServiceKey_And_JapaneseItalianWeaponLabelNormalization()
    {
        Assert.Equal(
            "single.service.ww2_italy",
            SinglePlayerAircraftSummaryModel.ResolveServiceLocalizationKey(AircraftEra.Ww2, AircraftNationality.Italy));

        Assert.Equal("7.7 mm Type 89", SinglePlayerAircraftSummaryModel.NormalizeWeaponLabel("7.7 mm Type 89 (left wing)"));
        Assert.Equal("7.7 mm Type 92", SinglePlayerAircraftSummaryModel.NormalizeWeaponLabel("7.7 mm Type 92 (rear flexible)"));
        Assert.Equal("12.7 mm Ho-103", SinglePlayerAircraftSummaryModel.NormalizeWeaponLabel("12.7 mm Type 1 Ho-103 Left"));
        Assert.Equal("13.2 mm Type 3", SinglePlayerAircraftSummaryModel.NormalizeWeaponLabel("13.2 mm Type 3 (right wing)"));
        Assert.Equal("20 mm Type 99", SinglePlayerAircraftSummaryModel.NormalizeWeaponLabel("20 mm Type 99 Model 1 (left wing)"));
        Assert.Equal("20 mm Type 99 Mk 2", SinglePlayerAircraftSummaryModel.NormalizeWeaponLabel("20 mm Type 99 Model 2 (left wing)"));
        Assert.Equal("20 mm Type 99 Mk 2", SinglePlayerAircraftSummaryModel.NormalizeWeaponLabel("20 mm Type 99 Mk 2 Right"));
        Assert.Equal("20 mm Ho-5", SinglePlayerAircraftSummaryModel.NormalizeWeaponLabel("20 mm Ho-5 (right wing)"));
        Assert.Equal("30 mm Type 5", SinglePlayerAircraftSummaryModel.NormalizeWeaponLabel("30 mm Type 5 (nose)"));
        Assert.Equal("37 mm Ho-203", SinglePlayerAircraftSummaryModel.NormalizeWeaponLabel("37 mm Ho-203 (nose)"));
        Assert.Equal("7.7 mm Breda-SAFAT", SinglePlayerAircraftSummaryModel.NormalizeWeaponLabel("7.7 mm Breda-SAFAT (left wing)"));
        Assert.Equal("12.7 mm Breda-SAFAT", SinglePlayerAircraftSummaryModel.NormalizeWeaponLabel("12.7 mm Breda-SAFAT Right"));
    }
}
