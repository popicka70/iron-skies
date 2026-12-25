using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0011 S5b rework goal 3: the HUD <see cref="StoreHudState"/> per-kind remaining
/// counts must stay in step with the authoritative <see cref="StoreSystem"/> after a
/// release and a jettison, in every release mode (single / pairs / salvo). The HUD is a
/// display-only mirror; this proves the mirror matches the sim, so the "STORES ..." line
/// the player reads is the real remaining loadout. Every number is measured on this branch.
/// </summary>
public sealed class StoreHudStateTests
{
    private const double Dt = 1.0 / 240.0;

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static Dictionary<string, StoreDefinition> Catalogue() =>
        StoreLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"))
            .ToDictionary(s => s.Id);

    private static LoadoutDefinition Loadout(string id, string name)
    {
        LoadoutDefinition[] all = LoadoutLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", id));
        return all.First(l => l.Name == name);
    }

    private static LoadoutDefinition MultiStore(
        string storeId, int count, ReleaseMode mode) =>
        new()
        {
            Name = "test",
            ReleaseMode = mode,
            Stations = new[]
            {
                new StoreStation
                {
                    StoreId = storeId, Count = count, PositionBody = new Vec3(0.4, 0.0, 1.15),
                },
            },
        };

    private static (int Sim, int Hud) Counts(AircraftSimulator sim, StoreHudState hud) =>
        (sim.Stores.RemainingStores, hud.TotalRemaining);

    [Fact]
    public void PairsLoadout_RemainingMatchesStoreSystemAfterReleaseAndJettison()
    {
        AircraftDefinition d = Load("p47d-25");
        LoadoutDefinition loadout = Loadout("p47d-25", "2x500lb+108gal");  // pairs
        var sim = new AircraftSimulator(
            d, AircraftState.CreateAirborne(d, 1000.0, 111.1),
            loadout: loadout, storeCatalogue: Catalogue());
        var hud = new StoreHudState();
        hud.Build(loadout);

        // Full loadout: two 500 lb bombs + one 108 gal tank.
        (int sim0, int hud0) = Counts(sim, hud);
        Assert.Equal(3, sim0);
        Assert.Equal(sim0, hud0);

        // Release the pair: both bombs gone, the tank remains.
        sim.Step(new Controls(Release: true), Dt);
        hud.ApplyRelease();
        (int sim1, int hud1) = Counts(sim, hud);
        Assert.Equal(1, sim1);
        Assert.Equal(sim1, hud1);

        // Jettison the rest: everything gone.
        sim.Step(new Controls(Jettison: true), Dt);
        hud.Clear();
        (int sim2, int hud2) = Counts(sim, hud);
        Assert.Equal(0, sim2);
        Assert.Equal(sim2, hud2);
    }

    [Fact]
    public void SingleMode_RemainingMatchesStoreSystemAfterEachRelease()
    {
        AircraftDefinition d = Load("p47d-25");
        LoadoutDefinition loadout = MultiStore("an-m64-500", 3, ReleaseMode.Single);
        var sim = new AircraftSimulator(
            d, AircraftState.CreateAirborne(d, 1000.0, 111.1),
            loadout: loadout, storeCatalogue: Catalogue());
        var hud = new StoreHudState();
        hud.Build(loadout);

        // The StoreSystem edge-triggers release, so clear the edge between single releases.
        for (int i = 0; i < 3; i++)
        {
            sim.Step(new Controls(Release: false), Dt);
            sim.Step(new Controls(Release: true), Dt);
            hud.ApplyRelease();
            (int s, int h) = Counts(sim, hud);
            Assert.Equal(3 - (i + 1), s);
            Assert.Equal(s, h);
        }

        // A fourth release is a no-op on both (empty).
        sim.Step(new Controls(Release: false), Dt);
        sim.Step(new Controls(Release: true), Dt);
        hud.ApplyRelease();
        (int s4, int h4) = Counts(sim, hud);
        Assert.Equal(0, s4);
        Assert.Equal(s4, h4);
    }

    [Fact]
    public void SalvoMode_RemainingMatchesStoreSystemAfterRelease()
    {
        AircraftDefinition d = Load("p47d-25");
        LoadoutDefinition loadout = MultiStore("an-m64-500", 4, ReleaseMode.Salvo);
        var sim = new AircraftSimulator(
            d, AircraftState.CreateAirborne(d, 1000.0, 111.1),
            loadout: loadout, storeCatalogue: Catalogue());
        var hud = new StoreHudState();
        hud.Build(loadout);

        (int sim0, int hud0) = Counts(sim, hud);
        Assert.Equal(4, sim0);
        Assert.Equal(sim0, hud0);

        // Salvo empties every station in one release.
        sim.Step(new Controls(Release: true), Dt);
        hud.ApplyRelease();
        (int sim1, int hud1) = Counts(sim, hud);
        Assert.Equal(0, sim1);
        Assert.Equal(sim1, hud1);
    }

    [Fact]
    public void PerKindLine_MatchesTheRemainingCounts()
    {
        LoadoutDefinition loadout = Loadout("p47d-25", "2x500lb+108gal");
        var hud = new StoreHudState();
        hud.Build(loadout);

        var full = new System.Text.StringBuilder();
        hud.AppendTo(full);
        Assert.Contains("2× AN-M64", full.ToString());
        Assert.Contains("1× 108 gal", full.ToString());

        // After the pair release only the tank remains.
        hud.ApplyRelease();
        var after = new System.Text.StringBuilder();
        hud.AppendTo(after);
        Assert.DoesNotContain("AN-M64", after.ToString());
        Assert.Contains("1× 108 gal", after.ToString());
    }

    [Fact]
    public void TrainMode_SyncFromStoreSystem_TracksSequentialDrops()
    {
        AircraftDefinition d = Load("b17g");
        LoadoutDefinition loadout = Loadout("b17g", "12x500lb");
        var sim = new AircraftSimulator(
            d, AircraftState.CreateAirborne(d, 3000.0, 120.0),
            loadout: loadout, storeCatalogue: Catalogue());
        var hud = new StoreHudState();
        hud.Build(loadout);

        Assert.Equal(12, hud.TotalRemaining);
        for (int t = 0; t < 240 * 6; t++)
        {
            sim.Step(new Controls(Release: t == 0), Dt);
            hud.SyncFromStoreSystem(sim.Stores);
            Assert.Equal(sim.Stores.RemainingStores, hud.TotalRemaining);
        }

        Assert.Equal(0, hud.TotalRemaining);
    }

    [Fact]
    public void SovietStores_FormatShortHudNames()
    {
        var loadout = new LoadoutDefinition
        {
            Name = "vvs-mixed",
            ReleaseMode = ReleaseMode.Pairs,
            Stations =
            [
                new StoreStation { StoreId = "fab-50sv", Count = 2, PositionBody = new Vec3(0.0, -1.5, 0.3) },
                new StoreStation { StoreId = "fab-100", Count = 2, PositionBody = new Vec3(0.0, 1.5, 0.3) },
                new StoreStation { StoreId = "fab-250sv", Count = 2, PositionBody = new Vec3(0.0, -1.8, 0.3) },
                new StoreStation { StoreId = "fab-500sv", Count = 1, PositionBody = new Vec3(0.0, 0.0, 0.4) },
                new StoreStation { StoreId = "rs-82", Count = 4, PositionBody = new Vec3(0.0, -2.5, 0.3) },
                new StoreStation { StoreId = "rs-132", Count = 4, PositionBody = new Vec3(0.0, 2.5, 0.3) },
            ],
        };
        var hud = new StoreHudState();
        hud.Build(loadout);
        var sb = new System.Text.StringBuilder();
        hud.AppendTo(sb);
        string text = sb.ToString();
        Assert.Contains("2× FAB-50", text);
        Assert.Contains("2× FAB-100", text);
        Assert.Contains("2× FAB-250", text);
        Assert.Contains("1× FAB-500", text);
        Assert.Contains("4× RS-82", text);
        Assert.Contains("4× RS-132", text);
    }
}