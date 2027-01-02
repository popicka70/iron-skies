using IronSkies.FlightModel.Combat;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0011 S5 goal 2: the per-aircraft loadouts
/// (<c>game/assets/aircraft/&lt;id&gt;/loadouts.json</c>) load and validate, and every
/// station references a store that exists in the catalogue. An absent file yields no
/// loadouts (byte-identical pre-S5 behaviour).
/// </summary>
public sealed class LoadoutLoaderTests
{
    private static StoreDefinition[] Catalogue() =>
        StoreLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"));

    private static LoadoutDefinition[] Load(string id) =>
        LoadoutLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static void AssertStationsResolve(LoadoutDefinition[] loadouts, StoreDefinition[] catalogue)
    {
        var ids = new HashSet<string>(catalogue.Select(s => s.Id));
        foreach (LoadoutDefinition loadout in loadouts)
        {
            Assert.False(string.IsNullOrWhiteSpace(loadout.Source), $"{loadout.Name} has no source");
            Assert.True(loadout.Stations.Length > 0 || loadout.WeaponAdditions.Length > 0,
                $"{loadout.Name} must declare at least one store station or weapon addition");
            foreach (StoreStation station in loadout.Stations)
            {
                Assert.True(ids.Contains(station.StoreId),
                    $"{loadout.Name}: unknown store '{station.StoreId}'");
                Assert.True(station.Count >= 1);
            }
        }
    }

    [Fact]
    public void AbsentFile_MeansNoLoadouts()
    {
        // spitfire-mk2a is an early fighter with no external store loadouts.json.
        Assert.Empty(Load("spitfire-mk2a"));
    }

    [Fact]
    public void AllCombatAndAuxiliaryAircraft_HaveValidResolvedLoadouts()
    {
        StoreDefinition[] catalogue = Catalogue();
        Dictionary<string, StoreDefinition> byId = catalogue.ToDictionary(s => s.Id, StringComparer.Ordinal);
        string aircraftRoot = Path.Combine(AppContext.BaseDirectory, "aircraft");
        string[] dirs = Directory.GetDirectories(aircraftRoot)
            .Where(d => File.Exists(Path.Combine(d, "aircraft.json")))
            .OrderBy(d => Path.GetFileName(d), StringComparer.Ordinal)
            .ToArray();
        Assert.Equal(57, dirs.Length);

        int armedCount = 0;
        foreach (string dir in dirs)
        {
            string id = Path.GetFileName(dir);
            LoadoutDefinition[] loadouts = Load(id);
            if (id is "me163-b1a" or "p47b" or "spitfire-mk2a" or "yak9" or "yak3" or "fokker-dr1" or "albatros-dva" or "sopwith-triplane" or "sopwith-camel")
            {
                Assert.Empty(loadouts);
                continue;
            }

            armedCount++;
            Assert.NotEmpty(loadouts);
            AssertStationsResolve(loadouts, catalogue);

            foreach (LoadoutDefinition loadout in loadouts)
            {
                double totalMassKg = loadout.Stations.Sum(s => s.Count * byId[s.StoreId].MassKg)
                    + loadout.WeaponAdditions.Sum(w => w.PodMassKg);
                Assert.True(totalMassKg > 0.0, $"{id}/{loadout.Name}: total store/weapon mass must be positive");

                if (loadout.ReleaseMode == ReleaseMode.Pairs)
                {
                    var offCenter = loadout.Stations
                        .Where(s => System.Math.Abs(s.PositionBody.Y) > 0.05)
                        .ToArray();
                    foreach (StoreStation station in offCenter)
                    {
                        bool hasMirror = offCenter.Any(other =>
                            other.StoreId == station.StoreId &&
                            System.Math.Abs(other.PositionBody.Y + station.PositionBody.Y) < 0.02 &&
                            System.Math.Abs(other.PositionBody.X - station.PositionBody.X) < 0.02);
                        Assert.True(hasMirror,
                            $"{id}/{loadout.Name}: paired station at y={station.PositionBody.Y} lacks mirror");
                    }
                }
            }
        }

        Assert.Equal(48, armedCount);
    }

    [Fact]
    public void P47_HasBombsAndHvarLoadouts()
    {
        LoadoutDefinition[] loadouts = Load("p47d-25");
        AssertStationsResolve(loadouts, Catalogue());
        Assert.Contains(loadouts, l => l.Name == "2x500lb+108gal");
        Assert.Contains(loadouts, l => l.Name == "10xHVAR");
        LoadoutDefinition hvar = loadouts.First(l => l.Name == "10xHVAR");
        Assert.Equal(10, hvar.Stations.Sum(s => s.Count));
    }

    [Fact]
    public void Typhoon_HasBombsAndRp3Loadouts()
    {
        LoadoutDefinition[] loadouts = Load("typhoon-1b");
        AssertStationsResolve(loadouts, Catalogue());
        Assert.Contains(loadouts, l => l.Name == "2x1000lb");
        Assert.Contains(loadouts, l => l.Name == "8xRP3");
    }

    [Fact]
    public void B26_HasAnInternalBayLoadout()
    {
        LoadoutDefinition[] loadouts = Load("b26b");
        AssertStationsResolve(loadouts, Catalogue());
        LoadoutDefinition bay = loadouts.First();
        Assert.Equal(8, bay.Stations.Sum(s => s.Count));
        Assert.All(bay.Stations, s => Assert.True(s.Internal));
    }

    [Fact]
    public void B17_Has12x500And6x1000()
    {
        LoadoutDefinition[] loadouts = Load("b17g");
        AssertStationsResolve(loadouts, Catalogue());
        Assert.Equal(12, loadouts.First(l => l.Name == "12x500lb").Stations.Sum(s => s.Count));
        Assert.Equal(6, loadouts.First(l => l.Name == "6x1000lb").Stations.Sum(s => s.Count));
    }

    [Fact]
    public void Lancaster_HasCookieAnd14x1000()
    {
        LoadoutDefinition[] loadouts = Load("lancaster-b1");
        AssertStationsResolve(loadouts, Catalogue());
        LoadoutDefinition cookie = loadouts.First(l => l.Name == "cookie+12x500lb");
        Assert.Contains(cookie.Stations, s => s.StoreId == "uk-hc-4000");
        Assert.Equal(13, cookie.Stations.Sum(s => s.Count));
        Assert.Equal(14, loadouts.First(l => l.Name == "14x1000lb").Stations.Sum(s => s.Count));
    }

    [Fact]
    public void Ju88_HasInternalSc50AndExternalSc250AndSc500()
    {
        LoadoutDefinition[] loadouts = Load("ju88-a4");
        AssertStationsResolve(loadouts, Catalogue());
        LoadoutDefinition mixed = loadouts.First(l => l.Name == "internal-sc50+2xsc250");
        Assert.Equal(4, mixed.Stations.Count(s => s.Internal));
        Assert.Equal(2, mixed.Stations.Count(s => !s.Internal));
        Assert.Contains(loadouts, l => l.Name == "2xsc500");
    }

    [Fact]
    public void B25_Has6x500Internal()
    {
        LoadoutDefinition[] loadouts = Load("b25j");
        AssertStationsResolve(loadouts, Catalogue());
        LoadoutDefinition bay = loadouts.First();
        Assert.Equal(6, bay.Stations.Sum(s => s.Count));
        Assert.All(bay.Stations, s => Assert.True(s.Internal));
    }

    [Fact]
    public void Parse_RejectsUnknownReleaseModeAndMissingStore()
    {
        Assert.Throws<InvalidDataException>(() => LoadoutLoader.Parse(
            "{\"loadouts\":[{\"name\":\"x\",\"releaseMode\":\"wild\",\"stations\":[{\"store\":\"a\",\"position\":[0,0,0]}]}]}"));
        Assert.Throws<InvalidDataException>(() => LoadoutLoader.Parse(
            "{\"loadouts\":[{\"name\":\"x\",\"stations\":[{\"position\":[0,0,0]}]}]}"));
    }

    [Fact]
    public void Parse_ParsesTrainModeAndInterval_RejectsInvalidInterval()
    {
        LoadoutDefinition[] parsed = LoadoutLoader.Parse(
            "{\"loadouts\":[{\"name\":\"stick\",\"releaseMode\":\"train\",\"releaseIntervalSeconds\":0.45,\"stations\":[{\"store\":\"an-m64-500\",\"count\":1,\"position\":[0,0,1],\"internal\":true}]}]}");
        Assert.Single(parsed);
        Assert.Equal(ReleaseMode.Train, parsed[0].ReleaseMode);
        Assert.Equal(0.45, parsed[0].ReleaseIntervalSeconds, 1e-9);

        Assert.Throws<InvalidOperationException>(() => LoadoutLoader.Parse(
            "{\"loadouts\":[{\"name\":\"bad\",\"releaseMode\":\"train\",\"releaseIntervalSeconds\":-0.1,\"stations\":[{\"store\":\"an-m64-500\",\"count\":1,\"position\":[0,0,1]}]}]}"));
    }
}