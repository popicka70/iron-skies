using System;
using System.Collections.Generic;
using System.IO;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Verifies that every aircraft in <c>game/assets/aircraft/</c> has an explicit historical WW2
/// nationality classification and that Axis/Allied/Neutral AAA respects those factions strictly.
/// </summary>
public sealed class AircraftFactionResolverTests
{
    private static string AssetDir(string sub)
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !Directory.Exists(Path.Combine(dir.FullName, "game", "assets", sub)))
        {
            dir = dir.Parent;
        }

        Assert.NotNull(dir);
        return Path.Combine(dir!.FullName, "game", "assets", sub);
    }

    [Fact]
    public void EveryInstalledAircraft_HasExplicitHistoricalNationality()
    {
        string aircraftRoot = AssetDir("aircraft");
        var missing = new List<string>();
        int count = 0;

        foreach (string dir in Directory.EnumerateDirectories(aircraftRoot))
        {
            string id = Path.GetFileName(dir);
            if (!File.Exists(Path.Combine(dir, "aircraft.json")))
            {
                continue;
            }

            count++;
            if (AircraftFactionResolver.ResolveNationality(id) == AircraftNationality.Unknown)
            {
                missing.Add(id);
            }
        }

        Assert.True(count >= 47, $"Expected >= 47 aircraft directories, found {count}.");
        Assert.Empty(missing);
    }

    [Theory]
    [InlineData("fw190-a8", AircraftNationality.Germany, AaaFaction.Axis)]
    [InlineData("bf109-g6", AircraftNationality.Germany, AaaFaction.Axis)]
    [InlineData("ju88-a4", AircraftNationality.Germany, AaaFaction.Axis)]
    [InlineData("he111-h16", AircraftNationality.Germany, AaaFaction.Axis)]
    [InlineData("he177", AircraftNationality.Germany, AaaFaction.Axis)]
    [InlineData("a6m2", AircraftNationality.Japan, AaaFaction.Axis)]
    [InlineData("ju52-3m", AircraftNationality.Germany, AaaFaction.Axis)]
    [InlineData("me262-a1a", AircraftNationality.Germany, AaaFaction.Axis)]
    [InlineData("spitfire-mk9", AircraftNationality.UnitedKingdom, AaaFaction.Allied)]
    [InlineData("lancaster-b1", AircraftNationality.UnitedKingdom, AaaFaction.Allied)]
    [InlineData("p51d-25", AircraftNationality.UnitedStates, AaaFaction.Allied)]
    [InlineData("b17g", AircraftNationality.UnitedStates, AaaFaction.Allied)]
    [InlineData("il2m3", AircraftNationality.SovietUnion, AaaFaction.Allied)]
    [InlineData("yak3", AircraftNationality.SovietUnion, AaaFaction.Allied)]
    public void KnownAircraft_ResolveToHistoricalNationalityAndAaaFaction(
        string id,
        AircraftNationality expectedNation,
        AaaFaction expectedFaction)
    {
        Assert.Equal(expectedNation, AircraftFactionResolver.ResolveNationality(id));
        Assert.Equal(expectedFaction, AircraftFactionResolver.ResolveAaaFaction(id));
        Assert.Equal(expectedFaction == AaaFaction.Axis, AircraftFactionResolver.IsAxisAircraft(id));
    }

    [Fact]
    public void AxisAaa_HoldsFireOnFw190A8AndNeutral_AndEngagesSpitfireMk9()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(AssetDir("combat"));
        var axisSite = new AaaSiteSpec
        {
            Id = 9501,
            Slug = "prague-axis-test",
            Name = "Prague Axis Flak",
            Theatre = "europe-1944",
            Faction = AaaFaction.Axis,
            SectorId = "prague",
            Units =
            [
                new AaaSiteUnitPlacement { EquipmentId = "flakvierling-20mm", OffsetEastM = 0.0, OffsetNorthM = 0.0, HeadingDeg = 0.0 },
                new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = 40.0, OffsetNorthM = 0.0, HeadingDeg = 0.0 },
            ],
        };

        var fires = new AaaFireRecord[AaaBatteryModel.MaxFireEvents];
        var dmgs = new AaaAirframeDamageEvent[AaaBatteryModel.MaxDamageEvents];

        // 1. Axis Fw 190 A-8 + Neutral Ju 52 flying over Axis AAA -> zero shots fired.
        var friendlyModel = new AaaBatteryModel([axisSite], [Vec3.Zero], catalog, seed: 9501UL);
        ReadOnlySpan<AaaAircraftTarget> friendlyTargets =
        [
            new(1u, new Vec3(500.0, 0.0, 350.0), new Vec3(0.0, 100.0, 0.0), AircraftFactionResolver.ResolveAaaFaction("fw190-a8")),
            new(2u, new Vec3(600.0, 0.0, 450.0), new Vec3(0.0, 60.0, 0.0), AaaFaction.Neutral),
        ];

        int friendlyFires = 0;
        for (int i = 0; i < 120; i++)
        {
            friendlyModel.Step(0.05, friendlyTargets, 35.0, null, Vec3.Zero);
            friendlyFires += friendlyModel.DrainFireEvents(fires);
            _ = friendlyModel.DrainDamageEvents(dmgs);
        }
        Assert.Equal(0, friendlyFires);
        Assert.Equal(0, friendlyModel.ActiveProjectileCount);

        // 2. Allied Spitfire Mk IX flying the exact same path over Axis AAA -> actively engaged!
        var hostileModel = new AaaBatteryModel([axisSite], [Vec3.Zero], catalog, seed: 9501UL);
        ReadOnlySpan<AaaAircraftTarget> hostileTargets =
        [
            new(3u, new Vec3(500.0, 0.0, 350.0), new Vec3(0.0, 100.0, 0.0), AircraftFactionResolver.ResolveAaaFaction("spitfire-mk9")),
        ];

        int hostileFires = 0;
        for (int i = 0; i < 120; i++)
        {
            hostileModel.Step(0.05, hostileTargets, 35.0, null, Vec3.Zero);
            hostileFires += hostileModel.DrainFireEvents(fires);
            _ = hostileModel.DrainDamageEvents(dmgs);
        }
        Assert.True(hostileFires > 0, "Axis AAA must engage Allied Spitfire Mk IX.");
    }

    [Fact]
    public void NeutralFaction_IsNeverHostileToAxisOrAllied()
    {
        Assert.False(AircraftFactionResolver.AreHostile(AaaFaction.Axis, AaaFaction.Axis));
        Assert.False(AircraftFactionResolver.AreHostile(AaaFaction.Allied, AaaFaction.Allied));
        Assert.False(AircraftFactionResolver.AreHostile(AaaFaction.Axis, AaaFaction.Neutral));
        Assert.False(AircraftFactionResolver.AreHostile(AaaFaction.Allied, AaaFaction.Neutral));
        Assert.False(AircraftFactionResolver.AreHostile(AaaFaction.Neutral, AaaFaction.Axis));
        Assert.False(AircraftFactionResolver.AreHostile(AaaFaction.Neutral, AaaFaction.Allied));
        Assert.True(AircraftFactionResolver.AreHostile(AaaFaction.Axis, AaaFaction.Allied));
        Assert.True(AircraftFactionResolver.AreHostile(AaaFaction.Allied, AaaFaction.Axis));
    }
}
