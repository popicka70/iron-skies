using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;

namespace IronSkies.FlightModel.Tests;

public sealed class MosquitoFb6LoadoutTests
{
    [Fact]
    public void FighterBomberFitLoadsWithTwoInternalAndTwoExternalStores()
    {
        string directory = Path.Combine(AppContext.BaseDirectory, "aircraft", "mosquito-fb6");
        var guns = AircraftLoader.LoadFromDirectory(directory).Weapons;
        Assert.Equal(8, guns.Length);
        Assert.Equal(4, guns.Count(gun => gun.Ammo == 150 && gun.MuzzleOffsetBody.Z > 0));
        Assert.Equal(4, guns.Count(gun => gun.Ammo == 750 && gun.MuzzleOffsetBody.Z < 0));

        var loadout = Assert.Single(LoadoutLoader.LoadFromDirectory(directory));
        var stores = StoreLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"));
        Assert.Equal(ReleaseMode.Pairs, loadout.ReleaseMode);
        Assert.Equal(2, loadout.Stations.Where(station => station.Internal).Sum(station => station.Count));
        Assert.Equal(2, loadout.Stations.Where(station => !station.Internal).Sum(station => station.Count));
        Assert.All(loadout.Stations, station =>
            Assert.Contains(stores, store => store.Id == station.StoreId && store.Id == "uk-mc-500"));
    }
}
