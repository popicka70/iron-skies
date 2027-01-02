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
        Assert.Equal(34, registry.Count);
        Assert.True(registry.TryGetZone(RegionalZoneRegistry.EuropeZoneId, out RegionalZoneDescriptor? europe));
        Assert.True(registry.TryGetZone(RegionalZoneRegistry.SolomonsZoneId, out RegionalZoneDescriptor? solomons));
        Assert.True(registry.TryGetZone(RegionalZoneRegistry.PacificZoneId, out RegionalZoneDescriptor? pacific));
        Assert.Equal("EPSG:32630", europe!.Crs);
        Assert.Equal("EPSG:32757", solomons!.Crs);
        Assert.Equal("EPSG:4326", pacific!.Crs);
        Assert.Equal("pacific-geodetic-1942", pacific.PackSubdir);
        Assert.True(europe.SupportsStructures && europe.SupportsForests && europe.SupportsWaterways && europe.SupportsDetail30m);
        Assert.True(solomons.SupportsStructures && solomons.SupportsForests && !solomons.SupportsWaterways && !solomons.SupportsDetail30m);
        Assert.True(!pacific.SupportsStructures && !pacific.SupportsForests && !pacific.SupportsWaterways && !pacific.SupportsDetail30m);

        bool[] active = new bool[registry.Count];
        bool IsActive(string id)
        {
            for (int i = 0; i < registry.Count; i++)
            {
                if (registry.GetAt(i).Id == id) return active[i];
            }
            return false;
        }

        // London activates only europe-1944.
        int count = registry.EvaluateActiveZones(51.5074, -0.1278, active);
        Assert.Equal(1, count);
        Assert.True(IsActive(RegionalZoneRegistry.EuropeZoneId));
        Assert.False(IsActive(RegionalZoneRegistry.SolomonsZoneId));
        Assert.False(IsActive(RegionalZoneRegistry.PacificZoneId));

        // Central Asia (45 N, 85 E) activates zero zones.
        Array.Clear(active);
        count = registry.EvaluateActiveZones(45.0, 85.0, active);
        Assert.Equal(0, count);

        // Guadalcanal lies inside both solomons-1942 and pacific-1942.
        Array.Clear(active);
        count = registry.EvaluateActiveZones(-9.4280, 160.0548, active);
        Assert.Equal(2, count);
        Assert.False(IsActive(RegionalZoneRegistry.EuropeZoneId));
        Assert.True(IsActive(RegionalZoneRegistry.SolomonsZoneId));
        Assert.True(IsActive(RegionalZoneRegistry.PacificZoneId));

        // Singapore activates singapore-1942 and pacific-1942.
        Array.Clear(active);
        count = registry.EvaluateActiveZones(1.35, 103.82, active);
        Assert.Equal(2, count);
        Assert.True(IsActive("singapore-1942"));
        Assert.True(IsActive(RegionalZoneRegistry.PacificZoneId));

        // Midway (near Antimeridian) activates midway-1942 and pacific-1942.
        Array.Clear(active);
        count = registry.EvaluateActiveZones(28.21, -177.38, active);
        Assert.Equal(2, count);
        Assert.True(IsActive("midway-1942"));
        Assert.True(IsActive(RegionalZoneRegistry.PacificZoneId));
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
        Assert.Equal(3, count);
        Assert.True(active[0]);
        Assert.True(active[1]);
        Assert.True(active[registry.Count - 1]);

        // Dropping Guadalcanal deactivates solomons-1942 and pacific-1942 while keeping europe-1944 active.
        ObserverGeoPoint[] onlyLondon = [new(51.5074, -0.1278)];
        count = registry.EvaluateActiveZones(onlyLondon, active);
        Assert.Equal(1, count);
        Assert.True(active[0]);
        Assert.False(active[1]);
        Assert.False(active[registry.Count - 1]);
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
        AirfieldCatalog pacificAll = full.FilterForTheatre(AirfieldCatalog.PacificTheatreId);
        AirfieldCatalog global = full.FilterForEarthGlobe();

        Assert.Equal(full.Specs.Count, global.Specs.Count);
        Assert.Equal(europeOnly.Specs.Count + pacificAll.Specs.Count, global.Specs.Count);
        Assert.True(pacificAll.Specs.Count >= solomonsOnly.Specs.Count + 40,
            $"Expected >= 40 Pacific expansion airfields beyond Solomons, got {pacificAll.Specs.Count - solomonsOnly.Specs.Count}");
        Assert.Equal(AirfieldCatalog.EuropeCrs, AirfieldCatalog.CrsForRegion("france"));
        Assert.Equal(AirfieldCatalog.SolomonsCrs, AirfieldCatalog.CrsForRegion("solomons"));
        Assert.Equal(AirfieldCatalog.SolomonsCrs, AirfieldCatalog.CrsForRegion("pacific"));
        Assert.Equal(AirfieldCatalog.Wgs84Crs, AirfieldCatalog.CrsForRegion("pacific-west"));
        Assert.Equal(AirfieldCatalog.Wgs84Crs, AirfieldCatalog.CrsForRegion("pacific-central"));

        // Europe stays strictly Europe; Solomons stays strictly inside UTM 57S bounds (zero projection overflow).
        Assert.All(europeOnly.Specs, s =>
        {
            Assert.False(AirfieldCatalog.IsPacificRegion(s.Region));
            Assert.InRange(s.Latitude, 25.0, 72.0);
            Assert.InRange(s.Longitude, -50.0, 50.0);
        });
        Assert.All(solomonsOnly.Specs, s =>
        {
            Assert.True(AirfieldCatalog.IsSolomonsRegion(s.Region));
            Assert.InRange(s.Latitude, -12.0, -5.0);
            Assert.InRange(s.Longitude, 154.0, 163.0);
        });

        AirfieldPlacementSpec[] resolved = global.ResolveAllGlobal();
        Assert.Equal(global.Specs.Count, resolved.Length);

        AirfieldPlacementSpec carpiquet = resolved.Single(a => a.Id == "airfield");
        Assert.InRange(System.Math.Abs(carpiquet.CenterEast - 700.0), 0.0, 1e-6);
        Assert.InRange(System.Math.Abs(carpiquet.CenterNorth - 5900.0), 0.0, 1e-6);

        AirfieldPlacementSpec henderson = resolved.Single(a => a.Id == "airfield-henderson-field");
        Assert.InRange(System.Math.Abs(henderson.CenterEast), 0.0, 1.0);
        Assert.InRange(System.Math.Abs(henderson.CenterNorth), 0.0, 1.0);

        // Key Pacific airfields across West + Central + Antimeridian exist and resolve to finite ECEF.
        string[] expectedPacificIds =
        [
            "airfield-kallang-singapore",
            "airfield-clark-field",
            "airfield-rabaul-lakunai",
            "airfield-guam-andersen",
            "airfield-midway-henderson",
            "airfield-pearl-harbor-ford-island",
        ];
        foreach (string id in expectedPacificIds)
        {
            AirfieldPlacementSpec af = resolved.Single(a => a.Id == id);
            Assert.True(double.IsFinite(af.EcefX) && double.IsFinite(af.EcefY) && double.IsFinite(af.EcefZ));
            double r = System.Math.Sqrt(af.EcefX * af.EcefX + af.EcefY * af.EcefY + af.EcefZ * af.EcefZ);
            Assert.InRange(r, 6_350_000.0, 6_380_000.0);
        }

        // ResolveAllForTheatre must delegate earth-globe, pacific-1942, and EPSG:4326 to ResolveAllGlobal
        // without projecting Singapore/Tarawa/Midway/Pearl Harbor through Europe UTM 30N.
        AirfieldPlacementSpec[] earthResolved = full
            .FilterForTheatre(AirfieldCatalog.EarthGlobeTheatreId)
            .ResolveAllForTheatre(AirfieldCatalog.EarthGlobeTheatreId, 0.0, 0.0, AirfieldCatalog.Wgs84Crs);
        Assert.Equal(full.Specs.Count, earthResolved.Length);
        Assert.All(earthResolved, a =>
        {
            Assert.True(double.IsFinite(a.CenterEast) && double.IsFinite(a.CenterNorth)
                && double.IsFinite(a.EcefX) && double.IsFinite(a.EcefY) && double.IsFinite(a.EcefZ)
                && double.IsFinite(a.GridHeadingRad));
            if (AirfieldCatalog.IsPacificRegion(a.Region) && !AirfieldCatalog.IsSolomonsRegion(a.Region))
            {
                Assert.Equal(0.0, a.CenterEast);
                Assert.Equal(0.0, a.CenterNorth);
            }
        });

        AirfieldPlacementSpec[] pacResolved = full
            .FilterForTheatre(AirfieldCatalog.PacificTheatreId)
            .ResolveAllForTheatre(AirfieldCatalog.PacificTheatreId, 0.0, 0.0, AirfieldCatalog.Wgs84Crs);
        Assert.Equal(pacificAll.Specs.Count, pacResolved.Length);
        foreach (string id in new[]
        {
            "airfield-kallang-singapore",
            "airfield-tarawa-hawkins",
            "airfield-midway-henderson",
            "airfield-pearl-harbor-ford-island",
        })
        {
            AirfieldPlacementSpec af = pacResolved.Single(a => a.Id == id);
            Assert.Equal(0.0, af.CenterEast);
            Assert.Equal(0.0, af.CenterNorth);
            double r = System.Math.Sqrt(af.EcefX * af.EcefX + af.EcefY * af.EcefY + af.EcefZ * af.EcefZ);
            Assert.InRange(r, 6_350_000.0, 6_380_000.0);
        }
    }

    [Fact]
    public void PacificZoneActivatesAcrossAntimeridianAndExcludesAustraliaAndMainlandChinaAirfields()
    {
        RegionalZoneRegistry registry = RegionalZoneRegistry.CreateDefault();
        Assert.True(registry.TryGetZone(RegionalZoneRegistry.PacificZoneId, out RegionalZoneDescriptor? pacific));
        bool[] active = new bool[registry.Count];

        (string Label, double Lat, double Lon)[] pacificPoints =
        [
            ("Singapore",     1.35,  103.80),
            ("Manila",       14.55,  120.85),
            ("Rabaul",       -4.20,  152.17),
            ("Guam",         13.45,  144.75),
            ("Midway",       28.21, -177.37),
            ("Pearl Harbor", 21.35, -157.95),
        ];
        foreach (var pt in pacificPoints)
        {
            Array.Clear(active);
            Assert.Equal(0.0, RegionalZoneRegistry.DistanceToZoneKm(pacific!, pt.Lat, pt.Lon));
            int count = registry.EvaluateActiveZones(pt.Lat, pt.Lon, active);
            Assert.True(count >= 1, $"{pt.Label} failed to activate PacificZone");
            Assert.True(active[registry.Count - 1], $"{pt.Label} did not activate pacific-1942");
            Assert.False(active[0], $"{pt.Label} unexpectedly activated europe-1944");
        }

        // Mainland Australia (-25, 134) and mainland China (31, 118) stay outside PacificZone & SolomonsZone.
        Array.Clear(active);
        Assert.True(RegionalZoneRegistry.DistanceToZoneKm(pacific!, -25.0, 134.0) > 1000.0);
        Assert.Equal(0, registry.EvaluateActiveZones(-25.0, 134.0, active));
        Assert.False(active[1]);
        Assert.False(active[2]);

        Array.Clear(active);
        double chinaLat = 31.5; // > 250 km north of 29 N boundary
        Assert.True(RegionalZoneRegistry.DistanceToZoneKm(pacific!, chinaLat, 118.0) > 250.0);
        Assert.Equal(0, registry.EvaluateActiveZones(chinaLat, 118.0, active));

        // Verify no shipped Pacific airfield lies inside Australia (-25, 134) or mainland China (31, 118) vicinity.
        string root = FindRepoRoot();
        AirfieldCatalog full = AirfieldCatalog.Load(
            File.ReadAllText(Path.Combine(root, "game", "assets", "airfields", "airfields.json")));
        AirfieldCatalog pacificAirfields = full.FilterForTheatre(AirfieldCatalog.PacificTheatreId);
        foreach (AirfieldSpec spec in pacificAirfields.Specs)
        {
            Assert.True(RegionalZoneRegistry.GreatCircleDistanceKm(spec.Latitude, spec.Longitude, -25.0, 134.0) > 1200.0,
                $"Airfield '{spec.Id}' unexpectedly close to central Australia.");
            Assert.True(RegionalZoneRegistry.GreatCircleDistanceKm(spec.Latitude, spec.Longitude, 31.0, 118.0) > 500.0,
                $"Airfield '{spec.Id}' unexpectedly close to mainland China.");
        }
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

    [Fact]
    public void ConcretePacificZonesDoNotOverlapAndCoverAllPacificStartLocationsAndAirfields()
    {
        RegionalZoneRegistry registry = RegionalZoneRegistry.CreateDefault();
        RegionalZoneDescriptor[] pacificConcrete = registry.Zones
            .Where(z => !string.Equals(z.Id, RegionalZoneRegistry.EuropeZoneId, StringComparison.OrdinalIgnoreCase)
                && !string.Equals(z.Id, RegionalZoneRegistry.PacificZoneId, StringComparison.OrdinalIgnoreCase))
            .ToArray();
        Assert.Equal(32, pacificConcrete.Length);
        Assert.All(pacificConcrete, z => Assert.True(z.SupportsStructures && z.SupportsForests, z.Id));

        // No two concrete Pacific/Solomons zones may overlap in WGS84 lat/lon.
        for (int i = 0; i < pacificConcrete.Length; i++)
        {
            RegionalZoneDescriptor a = pacificConcrete[i];
            for (int j = i + 1; j < pacificConcrete.Length; j++)
            {
                RegionalZoneDescriptor b = pacificConcrete[j];
                bool lonOverlap = a.MinLonDeg < b.MaxLonDeg && b.MinLonDeg < a.MaxLonDeg;
                bool latOverlap = a.MinLatDeg < b.MaxLatDeg && b.MinLatDeg < a.MaxLatDeg;
                Assert.False(lonOverlap && latOverlap, $"Zones '{a.Id}' and '{b.Id}' overlap.");
            }
        }

        string root = FindRepoRoot();
        AirfieldCatalog full = AirfieldCatalog.Load(
            File.ReadAllText(Path.Combine(root, "game", "assets", "airfields", "airfields.json")));
        AirfieldCatalog pacificAirfields = full.FilterForTheatre(AirfieldCatalog.PacificTheatreId);
        Assert.Equal(58, pacificAirfields.Specs.Count);
        foreach (AirfieldSpec spec in pacificAirfields.Specs)
        {
            int hits = pacificConcrete.Count(z => RegionalZoneRegistry.DistanceToZoneKm(z, spec.Latitude, spec.Longitude) == 0.0);
            Assert.True(hits == 1, $"Pacific airfield '{spec.Id}' ({spec.Latitude}, {spec.Longitude}) covered by {hits} concrete zones (expected 1).");
        }

        using var doc = System.Text.Json.JsonDocument.Parse(
            File.ReadAllText(Path.Combine(root, "game", "assets", "starts", "start_locations.json")));
        System.Text.Json.JsonElement locs = doc.RootElement.TryGetProperty("locations", out var l) ? l : doc.RootElement;
        int pacificStarts = 0;
        foreach (var loc in locs.EnumerateArray())
        {
            double lat = loc.TryGetProperty("lat", out var la) ? la.GetDouble() : loc.GetProperty("latitude").GetDouble();
            double lon = loc.TryGetProperty("lon", out var lo) ? lo.GetDouble() : loc.GetProperty("longitude").GetDouble();
            if (lon <= 60.0 && lon >= -100.0)
            {
                continue;
            }

            pacificStarts++;
            string id = loc.TryGetProperty("id", out var idProp) ? idProp.GetString() ?? "?" : "?";
            int hits = pacificConcrete.Count(z => RegionalZoneRegistry.DistanceToZoneKm(z, lat, lon) == 0.0);
            Assert.True(hits == 1, $"Pacific start '{id}' ({lat}, {lon}) covered by {hits} concrete zones (expected 1).");
        }

        Assert.Equal(28, pacificStarts);
    }
}
