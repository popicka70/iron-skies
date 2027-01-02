using System;
using System.IO;
using IronSkies.FlightModel;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.Game;
using Xunit;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Unit tests for Spec 0188: selectable WW1 collimators/iron sights (<see cref="AircraftGunsightModel"/>),
/// optional Nieuport 17 fuselage Vickers / overwing Lewis loadouts (<see cref="LoadoutDefinition.ReplaceFixedWeapons"/>),
/// and <see cref="HullSkinModel.ContractNodes"/> runtime visibility protection.
/// </summary>
public sealed class AircraftGunsightModelTests
{
    [Theory]
    [InlineData("fokker-dr1", "kreiskorn", "oigee-1x", AircraftGunsightModel.TubeStyleOigee)]
    [InlineData("albatros-dva", "kreiskorn", "oigee-1x", AircraftGunsightModel.TubeStyleOigee)]
    [InlineData("nieuport-17", "ring-bead", "chretien-1x", AircraftGunsightModel.TubeStyleChretien)]
    [InlineData("sopwith-triplane", "aldis-1x", "ring-bead", AircraftGunsightModel.TubeStyleNone)]
    [InlineData("sopwith-camel", "aldis-1x", "ring-bead", AircraftGunsightModel.TubeStyleNone)]
    public void Ww1FightersExposeSelectableCollimatorAndIronSightsWithSafeDefaults(
        string aircraftId,
        string expectedDefault,
        string alternateId,
        int expectedAltStyle)
    {
        Assert.True(AircraftGunsightModel.HasSelectableGunsight(aircraftId));
        GunsightOption[] opts = AircraftGunsightModel.GetOptions(aircraftId);
        Assert.Equal(3, opts.Length);

        Assert.True(AircraftGunsightModel.TryResolve(aircraftId, null, out GunsightOption def));
        Assert.Equal(expectedDefault, def.Id);

        Assert.True(AircraftGunsightModel.TryResolve(aircraftId, alternateId, out GunsightOption alt));
        Assert.Equal(alternateId, alt.Id);
        Assert.Equal(expectedAltStyle, alt.OpticalTubeStyle);

        // Unknown / malformed ID cleanly falls back to historical default.
        Assert.True(AircraftGunsightModel.TryResolve(aircraftId, "invalid!!sight", out GunsightOption fallback));
        Assert.Equal(expectedDefault, fallback.Id);

        // Every WW1 fighter includes open iron blade & notch as a clean option.
        Assert.True(AircraftGunsightModel.TryResolve(aircraftId, "iron-post", out GunsightOption minimal));
        Assert.True(minimal.ShowsIronMinimal);
        Assert.False(minimal.ShowsOpticalTube);
        Assert.False(minimal.UsesOpticalAperture);
    }

    [Theory]
    [InlineData("spitfire-mk9")]
    [InlineData("bf109-g6")]
    [InlineData("p51d-25")]
    [InlineData("a6m2")]
    [InlineData("a6m5")]
    public void Ww2AircraftDoNotExposeWw1SelectableSightOverride(string aircraftId)
    {
        Assert.False(AircraftGunsightModel.HasSelectableGunsight(aircraftId));
        Assert.Empty(AircraftGunsightModel.GetOptions(aircraftId));
        Assert.False(AircraftGunsightModel.TryResolve(aircraftId, "aldis-1x", out _));
    }

    [Fact]
    public void Nieuport17OptionalVickersAndLewisLoadoutsSwapWeaponsMassAndVisualsCleanly()
    {
        string acDir = Path.Combine(AppContext.BaseDirectory, "aircraft", "nieuport-17");
        AircraftDefinition def = AircraftLoader.LoadFromDirectory(acDir);
        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(acDir);
        Assert.Equal(2, loadouts.Length);

        LoadoutDefinition lewisOnly = Array.Find(loadouts, l => l.Name == "lewis-overwing")!;
        LoadoutDefinition dualGuns = Array.Find(loadouts, l => l.Name == "vickers+lewis")!;
        Assert.NotNull(lewisOnly);
        Assert.NotNull(dualGuns);
        Assert.True(lewisOnly.ReplaceFixedWeapons);
        Assert.False(dualGuns.ReplaceFixedWeapons);

        // Visual node visibility across all 3 fits.
        Assert.Equal((true, false), AircraftGunsightModel.ResolveOptionalGunVisibility("nieuport-17", null, ""));
        Assert.Equal((false, true), AircraftGunsightModel.ResolveOptionalGunVisibility("nieuport-17", lewisOnly));
        Assert.Equal((true, true), AircraftGunsightModel.ResolveOptionalGunVisibility("nieuport-17", dualGuns));

        // Simulate all 3 weapon configurations: clean Vickers-only, Lewis-only (no Vickers!), and dual-gun.
        var simClean = new AircraftSimulator(def, loadout: null);
        var simLewis = new AircraftSimulator(def, loadout: lewisOnly);
        var simDual = new AircraftSimulator(def, loadout: dualGuns);

        Assert.Equal(1, simClean.Weapons.SlotCount);
        Assert.Contains("Vickers", simClean.Weapons.SlotDefinition(0).Name);

        Assert.Equal(1, simLewis.Weapons.SlotCount);
        Assert.Contains("Lewis", simLewis.Weapons.SlotDefinition(0).Name);
        Assert.True(simLewis.Weapons.SlotDefinition(0).MuzzleOffsetBody.Z < -1.15,
            "Overwing Lewis muzzle must sit above the upper wing clearing the propeller arc.");
        Assert.True(simLewis.State.MassKg < simClean.State.MassKg,
            "Removing fuselage Vickers + sync gear for overwing Lewis must reduce total mass.");

        Assert.Equal(2, simDual.Weapons.SlotCount);
        Assert.Contains("Vickers", simDual.Weapons.SlotDefinition(0).Name);
        Assert.Contains("Lewis", simDual.Weapons.SlotDefinition(1).Name);
        Assert.True(simDual.State.MassKg > simClean.State.MassKg + 15.0,
            "Dual-gun N2474 fit must add overwing Lewis + Foster rail mass.");
    }

    [Fact]
    public void HullSkinModelProtectsOptionalWeaponAndSelectableSightContractNodes()
    {
        string[] required =
        {
            "OptionalVickersGun",
            "OptionalLewisFoster",
            "SightOpticalTube",
            "SightIronRing",
            "SightIronBackup",
            "SightIronMinimal",
        };

        foreach (string node in required)
        {
            Assert.Contains(node, HullSkinModel.ContractNodes);
            Assert.False(HullSkinModel.IsHullSkin(node, parentName: null, materialName: "gun_blued_steel"));
        }
    }
}
