using System;
using System.IO;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests.World;

public sealed class MountainLithologyCatalogTests
{
    [Fact]
    public void RepoCatalogCoversAllTenVerifiedMountainRangesWithExpectedGeology()
    {
        string path = FindRepoFile("game/assets/terrain/rock/mountain_lithology.json");
        MountainLithologyCatalog catalog = MountainLithologyCatalog.FromJson(File.ReadAllText(path));

        Assert.True(catalog.ZoneCount >= 10);

        // 1. High Tatras: crystalline granodiorite, zero strata, cool-neutral silver-grey, treeline ~1550 m
        var tatras = catalog.SampleAtLonLat(20.14, 49.18);
        Assert.Equal(0.0, tatras.StrataStrength, 3);
        Assert.True(tatras.WeightGranite > 0.80);
        Assert.InRange(tatras.TreelineElevMeters, 1500.0, 1600.0);
        Assert.True(tatras.ScreeR > tatras.BaseR);

        // 2. Western Alps (Matterhorn / Zermatt): crystalline granite/gneiss, zero strata
        var matterhorn = catalog.SampleAtLonLat(7.66, 45.98);
        Assert.Equal(0.0, matterhorn.StrataStrength, 3);
        Assert.True(matterhorn.WeightGranite + matterhorn.WeightDarkGneiss > 0.95);
        Assert.InRange(matterhorn.TreelineElevMeters, 1900.0, 2080.0);

        // 3. Northern Calcareous Alps (Innsbruck / Nordkette): bright stratified limestone
        var nordkette = catalog.SampleAtLonLat(11.39, 47.27);
        Assert.InRange(nordkette.StrataStrength, 0.60, 0.85);
        Assert.True(nordkette.WeightLimestone > 0.80);
        Assert.True(nordkette.BaseR > tatras.BaseR);

        // 4. Dolomites (Sella massif): warm pale cream-ivory strongly stratified limestone
        var dolomites = catalog.SampleAtLonLat(11.77, 46.55);
        Assert.InRange(dolomites.StrataStrength, 0.78, 0.92);
        Assert.True(dolomites.WeightLimestone > 0.85);
        Assert.True(dolomites.BaseR > dolomites.BaseB); // warm ivory-buff hue
        Assert.True(dolomites.WaterStreakIntensity >= 0.55);

        // 5. Pyrenees (Cirque de Gavarnie): strongly stratified warm calcareous walls
        var gavarnie = catalog.SampleAtLonLat(-0.006, 42.738);
        Assert.InRange(gavarnie.StrataStrength, 0.75, 0.92);
        Assert.True(gavarnie.WeightLimestone > 0.70);
        Assert.True(gavarnie.BaseR > gavarnie.BaseB);

        // 6. Carpathians Fagaras: dual schist/granite with moderate foliation
        var fagaras = catalog.SampleAtLonLat(24.65, 45.60);
        Assert.InRange(fagaras.StrataStrength, 0.20, 0.45);
        Assert.InRange(fagaras.TreelineElevMeters, 1650.0, 1780.0);

        // 7. Norwegian Fjords (Trollveggen & Lysefjord): dark gneiss, zero strata, strong water streaks
        var trollveggen = catalog.SampleAtLonLat(7.775, 62.508);
        Assert.Equal(0.0, trollveggen.StrataStrength, 3);
        Assert.True(trollveggen.WeightDarkGneiss > 0.75);
        Assert.True(trollveggen.WaterStreakIntensity >= 0.80);
        Assert.True(trollveggen.BaseR < 0.08); // dark charcoal-slate in linear space
        Assert.True(trollveggen.ScreeR > trollveggen.BaseR * 2.5);

        var lysefjord = catalog.SampleAtLonLat(6.210, 58.976);
        Assert.Equal(0.0, lysefjord.StrataStrength, 3);
        Assert.True(lysefjord.WaterStreakIntensity >= 0.75);

        // 8. Scottish Highlands (Glencoe): dark volcanic crags, low treeline ~400 m
        var glencoe = catalog.SampleAtLonLat(-5.070, 56.670);
        Assert.True(glencoe.WeightDarkGneiss > 0.70);
        Assert.True(glencoe.WaterStreakIntensity >= 0.70);
        Assert.InRange(glencoe.TreelineElevMeters, 350.0, 460.0);

        // 9. Dinaric / Balkan Karst (Durmitor): brightest pale karst limestone
        var durmitor = catalog.SampleAtLonLat(19.03, 43.13);
        Assert.InRange(durmitor.StrataStrength, 0.65, 0.88);
        Assert.True(durmitor.WeightLimestone > 0.85);
        Assert.True(durmitor.BaseR >= 0.40);

        // 10. High Atlas (Toubkal): arid warm terracotta/brown rilled sedimentary & volcanic
        var toubkal = catalog.SampleAtLonLat(-7.91, 31.06);
        Assert.True(toubkal.WeightAridSedimentary > 0.50);
        Assert.True(toubkal.BaseR > toubkal.BaseB * 2.5);

        // Fallback far from all defined mountain zones (e.g. central Poland lowlands)
        var fallback = catalog.SampleAtLonLat(18.0, 53.0);
        Assert.Equal(catalog.DefaultProfile.BaseR, fallback.BaseR, 6);
        Assert.Equal(catalog.DefaultProfile.StrataStrength, fallback.StrataStrength, 6);
    }

    [Fact]
    public void SelectActiveZonesAndSampleAtLocalAreZeroAllocInSteadyState()
    {
        string path = FindRepoFile("game/assets/terrain/rock/mountain_lithology.json");
        MountainLithologyCatalog catalog = MountainLithologyCatalog.FromJson(File.ReadAllText(path));

        AirfieldCatalog.Wgs84Projection.Utm utm = AirfieldCatalog.Wgs84Projection.Project(
            46.555 * DeterministicMath.DegToRad,
            11.765 * DeterministicMath.DegToRad);
        double east = utm.East - AirfieldCatalog.DefaultEuropeOriginEasting;
        double north = utm.North - AirfieldCatalog.DefaultEuropeOriginNorthing;

        var buffer = new MountainLithologyCatalog.LithologyZone[MountainLithologyCatalog.MaxActiveShaderZones];

        // Warm JIT
        int warmupCount = catalog.SelectActiveZones(east, north, 120_000.0, buffer);
        Assert.True(warmupCount > 0);
        Assert.Equal("dolomites", buffer[0].Id);
        _ = catalog.SampleAtLocal(east, north);

        long allocBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 64; i++)
            {
                int n = catalog.SelectActiveZones(east + i * 10.0, north, 120_000.0, buffer);
                if (n < 0)
                    throw new InvalidOperationException();
                var p = catalog.SampleAtLocal(east + i * 10.0, north);
                if (p.BaseR < 0.0)
                    throw new InvalidOperationException();
            }
        });

        Assert.Equal(0L, allocBytes);
    }

    private static string FindRepoFile(string relativePath)
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null)
        {
            string candidate = Path.Combine(dir.FullName, relativePath);
            if (File.Exists(candidate))
                return candidate;
            dir = dir.Parent;
        }
        throw new FileNotFoundException($"Could not locate {relativePath}");
    }
}
