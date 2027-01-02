using System;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class RegionalZoneTests
{
    private static string FindRepoRoot()
    {
        string? dir = AppContext.BaseDirectory;
        while (!string.IsNullOrEmpty(dir))
        {
            if (File.Exists(Path.Combine(dir, "game", "assets", "airfields", "airfields.json")))
            {
                return dir;
            }

            dir = Directory.GetParent(dir)?.FullName;
        }

        throw new DirectoryNotFoundException("Could not locate Iron Skies repository root.");
    }

    [Fact]
    public void BuiltInZonesActivateIndependentlyForLondonCentralAsiaAndGuadalcanal()
    {
        RegionalZoneRegistry registry = RegionalZoneRegistry.CreateDefault();
        Assert.Equal(2, registry.Count);
        Assert.True(registry.TryGetZone(RegionalZoneRegistry.EuropeZoneId, out RegionalZoneDescriptor? europe));
        Assert.True(registry.TryGetZone(RegionalZoneRegistry.SolomonsZoneId, out RegionalZoneDescriptor? solomons));
        Assert.Equal("EPSG:32630", europe!.Crs);
        Assert.Equal("EPSG:32757", solomons!.Crs);
        Assert.True(europe.SupportsStructures && europe.SupportsForests && europe.SupportsWaterways && europe.SupportsDetail30m);
        Assert.True(!solomons.SupportsStructures && solomons.SupportsForests && !solomons.SupportsWaterways && !solomons.SupportsDetail30m);

        bool[] active = new bool[registry.Count];

        // London activates only europe-1944.
        int count = registry.EvaluateActiveZones(51.5074, -0.1278, active);
        Assert.Equal(1, count);
        Assert.True(active[0]);
        Assert.False(active[1]);

        // Central Asia (45 N, 85 E) activates zero zones.
        Array.Clear(active);
        count = registry.EvaluateActiveZones(45.0, 85.0, active);
        Assert.Equal(0, count);
        Assert.False(active[0]);
        Assert.False(active[1]);

        // Guadalcanal activates only solomons-1942.
        Array.Clear(active);
        count = registry.EvaluateActiveZones(-9.4280, 160.0548, active);
        Assert.Equal(1, count);
        Assert.False(active[0]);
        Assert.True(active[1]);
    }

    [Fact]
    public void HysteresisPreventsBoundaryThrashingAt250KmAnd300Km()
    {
        RegionalZoneRegistry registry = RegionalZoneRegistry.CreateDefault();
        Assert.True(registry.TryGetZone(RegionalZoneRegistry.SolomonsZoneId, out RegionalZoneDescriptor? solomons));
        bool[] active = new bool[registry.Count];

        // Directly north of Solomons maxLat = -5.0 at lon = 158.0 (inside longitude span).
        // 1 deg latitude ~ 111.195 km.
        double dist222Lat = -3.0;  // ~222.4 km (< 250 km -> activate)
        double dist278Lat = -2.5;  // ~278.0 km (between 250 and 300 km -> retain prior state)
        double dist333Lat = -2.0;  // ~333.6 km (> 300 km -> deactivate)

        double d222 = RegionalZoneRegistry.DistanceToZoneKm(solomons!, dist222Lat, 158.0);
        double d278 = RegionalZoneRegistry.DistanceToZoneKm(solomons!, dist278Lat, 158.0);
        double d333 = RegionalZoneRegistry.DistanceToZoneKm(solomons!, dist333Lat, 158.0);
        Assert.InRange(d222, 215.0, 230.0);
        Assert.InRange(d278, 270.0, 285.0);
        Assert.InRange(d333, 325.0, 340.0);

        // Start outside at ~278 km: does NOT activate yet.
        registry.EvaluateActiveZones(dist278Lat, 158.0, active);
        Assert.False(active[1]);

        // Approach to ~222 km: activates.
        registry.EvaluateActiveZones(dist222Lat, 158.0, active);
        Assert.True(active[1]);

        // Retreat back to ~278 km: stays active inside hysteresis band.
        registry.EvaluateActiveZones(dist278Lat, 158.0, active);
        Assert.True(active[1]);

        // Retreat past 300 km to ~333 km: deactivates.
        registry.EvaluateActiveZones(dist333Lat, 158.0, active);
        Assert.False(active[1]);

        // Return to ~278 km: stays inactive until crossing back inside 250 km.
        registry.EvaluateActiveZones(dist278Lat, 158.0, active);
        Assert.False(active[1]);

        // Cross inside 250 km again: reactivates.
        registry.EvaluateActiveZones(dist222Lat, 158.0, active);
        Assert.True(active[1]);
    }

    [Fact]
    public void AntimeridianWrapHandlesAdjacentAndSpanningPacificZones()
    {
        var registry = new RegionalZoneRegistry();
        var adjacentZone = new RegionalZoneDescriptor(
            Id: "east-of-solomons",
            DisplayName: "Date Line West",
            Crs: "EPSG:32760",
            OriginEasting: 500_000.0,
            OriginNorthing: 8_500_000.0,
            MinLatDeg: -20.0,
            MaxLatDeg: -10.0,
            MinLonDeg: 175.0,
            MaxLonDeg: 179.5);
        var spanningZone = new RegionalZoneDescriptor(
            Id: "fiji-date-line",
            DisplayName: "Fiji Spanning",
            Crs: "EPSG:32760",
            OriginEasting: 500_000.0,
            OriginNorthing: 8_000_000.0,
            MinLatDeg: -20.0,
            MaxLatDeg: -15.0,
            MinLonDeg: 175.0,
            MaxLonDeg: -175.0);

        registry.Register(adjacentZone);
        registry.Register(spanningZone);

        // Observer just east of Date Line (-179.5) is ~1 deg (~107 km at 15 S) from 179.5 E.
        double distAdjacent = RegionalZoneRegistry.DistanceToZoneKm(adjacentZone, -15.0, -179.5);
        Assert.InRange(distAdjacent, 100.0, 115.0);

        // Observer on both sides of +/-180 lies strictly inside the spanning zone.
        Assert.Equal(0.0, RegionalZoneRegistry.DistanceToZoneKm(spanningZone, -17.5, 179.9));
        Assert.Equal(0.0, RegionalZoneRegistry.DistanceToZoneKm(spanningZone, -17.5, -179.9));
        Assert.Equal(0.0, RegionalZoneRegistry.DistanceToZoneKm(spanningZone, -17.5, 180.0));
        Assert.Equal(0.0, RegionalZoneRegistry.DistanceToZoneKm(spanningZone, -17.5, -180.0));

        bool[] active = new bool[registry.Count];
        int count = registry.EvaluateActiveZones(-15.0, -179.5, active);
        Assert.Equal(2, count);
        Assert.True(active[0]);
        Assert.True(active[1]);

        // Observer far away across the Pacific (0 N, -140 W) activates neither.
        count = registry.EvaluateActiveZones(0.0, -140.0, active);
        Assert.Equal(0, count);
    }

    [Fact]
    public void MultiObserverServerActivatesLondonAndGuadalcanalSimultaneously()
    {
        RegionalZoneRegistry registry = RegionalZoneRegistry.CreateDefault();
        ObserverGeoPoint[] observers =
        [
            new(51.5074, -0.1278),   // London
            new(-9.4280, 160.0548),  // Guadalcanal
        ];
        bool[] active = new bool[registry.Count];

        int count = registry.EvaluateActiveZones(observers, active);
        Assert.Equal(2, count);
        Assert.True(active[0]);
        Assert.True(active[1]);

        // Dropping Guadalcanal deactivates solomons-1942 while keeping europe-1944 active.
        ObserverGeoPoint[] onlyLondon = [new(51.5074, -0.1278)];
        count = registry.EvaluateActiveZones(onlyLondon, active);
        Assert.Equal(1, count);
        Assert.True(active[0]);
        Assert.False(active[1]);
    }

    [Fact]
    public void EvaluateActiveZonesAllocatesZeroBytesInSteadyState()
    {
        RegionalZoneRegistry registry = RegionalZoneRegistry.CreateDefault();
        bool[] active = new bool[registry.Count];
        ObserverGeoPoint[] observers =
        [
            new(51.5074, -0.1278),
            new(-9.4280, 160.0548),
        ];

        // Warm up JIT.
        registry.EvaluateActiveZones(51.5074, -0.1278, active);
        registry.EvaluateActiveZones(observers, active);

        long singleBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 1000; i++)
            {
                registry.EvaluateActiveZones(51.5074, -0.1278, active);
            }
        });
        long multiBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 1000; i++)
            {
                registry.EvaluateActiveZones(observers, active);
            }
        });

        Assert.Equal(0L, singleBytes);
        Assert.Equal(0L, multiBytes);
    }

    [Fact]
    public void AirfieldCatalogFilterForEarthGlobeAndResolveAllGlobalKeepBothRegions()
    {
        string root = FindRepoRoot();
        string json = File.ReadAllText(Path.Combine(root, "game", "assets", "airfields", "airfields.json"));
        AirfieldCatalog full = AirfieldCatalog.Load(json);
        AirfieldCatalog europeOnly = full.FilterForTheatre("europe-1944");
        AirfieldCatalog solomonsOnly = full.FilterForTheatre(AirfieldCatalog.SolomonsTheatreId);
        AirfieldCatalog global = full.FilterForEarthGlobe();

        Assert.Equal(full.Specs.Count, global.Specs.Count);
        Assert.Equal(europeOnly.Specs.Count + solomonsOnly.Specs.Count, global.Specs.Count);
        Assert.Equal(AirfieldCatalog.EuropeCrs, AirfieldCatalog.CrsForRegion("france"));
        Assert.Equal(AirfieldCatalog.SolomonsCrs, AirfieldCatalog.CrsForRegion("solomons"));
        Assert.Equal(AirfieldCatalog.SolomonsCrs, AirfieldCatalog.CrsForRegion("pacific"));

        AirfieldPlacementSpec[] resolved = global.ResolveAllGlobal();
        Assert.Equal(global.Specs.Count, resolved.Length);

        AirfieldPlacementSpec carpiquet = resolved.Single(a => a.Id == "airfield");
        Assert.InRange(System.Math.Abs(carpiquet.CenterEast - 700.0), 0.0, 1e-6);
        Assert.InRange(System.Math.Abs(carpiquet.CenterNorth - 5900.0), 0.0, 1e-6);

        AirfieldPlacementSpec henderson = resolved.Single(a => a.Id == "airfield-henderson-field");
        Assert.InRange(System.Math.Abs(henderson.CenterEast), 0.0, 1.0);
        Assert.InRange(System.Math.Abs(henderson.CenterNorth), 0.0, 1.0);
    }

    [Fact]
    public void MultiZoneCanopyCatalogRoutesLookupsByZoneAndCrs()
    {
        var catalog = new MultiZoneCanopyCatalog();
        catalog.AddOrReplace(new ForestCanopyZoneEntry(
            "europe-1944",
            "EPSG:32630",
            2_000_000.0,
            new ForestCanopyManifest(
                "canopy.png.bin",
                new ForestCanopyRect(-500_000.0, -500_000.0, 1_000_000.0, 1_000_000.0),
                "canopy-east.png.bin",
                new ForestCanopyRect(500_000.0, -500_000.0, 500_000.0, 1_000_000.0))));
        catalog.AddOrReplace(new ForestCanopyZoneEntry(
            "solomons-1942",
            "EPSG:32757",
            650_000.0,
            new ForestCanopyManifest(
                "canopy.png.bin",
                new ForestCanopyRect(-300_000.0, -250_000.0, 600_000.0, 500_000.0),
                null,
                null)));

        Assert.Equal(2, catalog.Count);
        Assert.Equal(0, catalog.SelectPage("europe-1944", 0.0, 0.0, isGlobe: false, out double euU, out double euV));
        Assert.InRange(System.Math.Abs(euU - 0.5), 0.0, 1e-9);
        Assert.InRange(System.Math.Abs(euV - 0.5), 0.0, 1e-9);

        // East page activates only on globe.
        Assert.Equal(-1, catalog.SelectPage("europe-1944", 750_000.0, 0.0, isGlobe: false, out _, out _));
        Assert.Equal(1, catalog.SelectPage("europe-1944", 750_000.0, 0.0, isGlobe: true, out double eastU, out _));
        Assert.InRange(System.Math.Abs(eastU - 0.5), 0.0, 1e-9);

        // CRS lookup isolates Solomon Islands rect from Europe rect.
        Assert.Equal(0, catalog.SelectPage(0.0, 0.0, "EPSG:32757", isGlobe: true, out string? zoneId, out _, out _));
        Assert.Equal("solomons-1942", zoneId);
    }
}
