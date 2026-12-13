using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0025 Phase 1 tests: North Africa historical start locations across
/// Morocco, Algeria, Tunisia, Libya, and Egypt (25-37.5 N, 10 W-35 E),
/// WGS84/ECEF/ENU globe continuity, flight initialisation, and desert weather presets.
/// </summary>
public sealed class NorthAfricaTheatreTests
{
    private const double Dt = 1.0 / 240.0;

    private static readonly GlobeDatum Datum = new(File.ReadAllBytes(
        Path.Combine(AppContext.BaseDirectory, "geodesy", "egm2008-europe.gz")));

    private static readonly (string Id, string Country)[] ExpectedNorthAfricaStarts =
    {
        ("city-casablanca", "Morocco"),
        ("city-rabat", "Morocco"),
        ("city-tangier", "Morocco"),
        ("city-marrakech", "Morocco"),
        ("city-algiers", "Algeria"),
        ("city-oran", "Algeria"),
        ("city-constantine", "Algeria"),
        ("city-annaba", "Algeria"),
        ("city-tunis", "Tunisia"),
        ("city-bizerte", "Tunisia"),
        ("city-sfax", "Tunisia"),
        ("city-gabes", "Tunisia"),
        ("city-tripoli", "Libya"),
        ("city-benghazi", "Libya"),
        ("city-tobruk", "Libya"),
        ("city-derna", "Libya"),
        ("city-el-alamein", "Egypt"),
        ("city-mersa-matruh", "Egypt"),
        ("city-alexandria", "Egypt"),
        ("city-cairo", "Egypt"),
        ("city-port-said", "Egypt"),
        ("city-suez", "Egypt"),
    };

    private static StartLocationEntry[] LoadMainStarts()
    {
        string baseDir = AppContext.BaseDirectory;
        AirfieldCatalog afCatalog = AirfieldCatalog.Load(
            File.ReadAllText(Path.Combine(baseDir, "airfields", "airfields.json")));
        string json = File.ReadAllText(Path.Combine(baseDir, "starts", "start_locations.json"));
        return StartLocationCatalog.Merge(
            StartLocationCatalog.FromAirfieldCatalog(afCatalog),
            StartLocationCatalog.ParseFile(json));
    }

    private static WeatherLoadResult LoadShippedWeather() =>
        WeatherPresetLoader.LoadLayered(
            Path.Combine(AppContext.BaseDirectory, "weather", "presets.json"),
            Path.Combine(AppContext.BaseDirectory, "weather", "presets"),
            externalDirectories: null);

    [Fact]
    public void All22NorthAfricaStartsExistWithValidGlobeBoundsAndCountryGrouping()
    {
        StartLocationEntry[] all = LoadMainStarts();
        var byId = all.ToDictionary(e => e.Id, StringComparer.Ordinal);
        Assert.Equal(all.Length, byId.Count);

        foreach ((string id, string expectedCountry) in ExpectedNorthAfricaStarts)
        {
            Assert.True(byId.TryGetValue(id, out StartLocationEntry? entry),
                $"Missing North Africa start '{id}'.");
            Assert.Equal(expectedCountry, entry!.Country);
            Assert.Equal(StartLocationKind.City, entry.Kind);
            Assert.True(entry.Airborne, $"{id} must be airborne.");
            Assert.True(entry.GlobeOnly, $"{id} must be globe_only=true.");
            Assert.Equal(StartLocationCatalog.EuropeLayerId, entry.LayerId);
            Assert.InRange(entry.Latitude, 25.0, 37.5);
            Assert.InRange(entry.Longitude, -10.0, 35.0);
            Assert.InRange(entry.AltitudeMeters, 400.0, 2500.0);
            Assert.InRange(entry.HeadingDegrees, 0.0, 360.0);
        }

        string[] countries = StartLocationCatalog.Countries(all);
        foreach (string country in new[] { "Algeria", "Egypt", "Libya", "Morocco", "Tunisia" })
        {
            Assert.Contains(country, countries);
            StartLocationEntry[] entries = StartLocationCatalog.ForCountry(all, country);
            Assert.True(entries.Length >= 4, $"Expected >= 4 starts in {country}, got {entries.Length}.");
        }

        for (int i = 1; i < countries.Length; i++)
        {
            Assert.True(StringComparer.OrdinalIgnoreCase.Compare(countries[i - 1], countries[i]) < 0,
                $"Countries list not sorted at '{countries[i - 1]}' -> '{countries[i]}'.");
        }
    }

    [Fact]
    public void NorthAfricaStartsProjectCleanlyToGlobeEcefLocalEnuAndInitializeFlightWithoutNaNs()
    {
        StartLocationEntry[] all = LoadMainStarts();
        var byId = all.ToDictionary(e => e.Id, StringComparer.Ordinal);
        AircraftDefinition spitfire = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9"));

        foreach ((string id, _) in ExpectedNorthAfricaStarts)
        {
            StartLocationEntry entry = byId[id];
            Geodetic geo = Geodetic.FromDegrees(entry.Latitude, entry.Longitude, entry.AltitudeMeters);
            Assert.True(Datum.TryUndulation(geo.Latitude, geo.Longitude, out double undulation),
                $"{id} outside EGM2008 crop.");
            Assert.True(double.IsFinite(undulation));

            Geodetic ellipsoidal = geo with { Height = geo.Height + undulation };
            Vec3 ecef = ToEcef(ellipsoidal);
            Assert.True(double.IsFinite(ecef.X) && double.IsFinite(ecef.Y) && double.IsFinite(ecef.Z));
            Geodetic roundTrip = FromEcef(ecef);
            Assert.InRange((ToEcef(roundTrip) - ecef).Length, 0.0, 1e-5);

            Frame tangent = Tangent(ellipsoidal);
            Assert.InRange(tangent.East.Length, 0.999999, 1.000001);
            Assert.InRange(tangent.North.Length, 0.999999, 1.000001);
            Assert.InRange(tangent.Up.Length, 0.999999, 1.000001);

            Assert.True(GlobeGeodesy.TryProject(geo, out Utm utm), $"{id} failed extended zone-30 projection.");
            (double east, double north) = entry.ToLocalMeters();
            Assert.True(double.IsFinite(east) && double.IsFinite(north) && double.IsFinite(utm.Scale));
            Assert.InRange(System.Math.Abs(east), 0.0, 5_000_000.0);
            Assert.InRange(System.Math.Abs(north), 0.0, 5_000_000.0);

            AircraftState state = AircraftState.CreateAirborne(
                spitfire, entry.AltitudeMeters, 95.0, entry.HeadingDegrees * Degrees);
            var simA = new AircraftSimulator(spitfire, state, randomSeed: 19421023UL);
            var simB = new AircraftSimulator(
                spitfire,
                AircraftState.CreateAirborne(spitfire, entry.AltitudeMeters, 95.0, entry.HeadingDegrees * Degrees),
                randomSeed: 19421023UL);

            var controls = new Controls(Throttle: 0.75, Mixture: 0.9);
            for (int tick = 0; tick < 240; tick++)
            {
                simA.Step(controls, Dt);
                simB.Step(controls, Dt);
            }

            AircraftState s = simA.State;
            Assert.True(double.IsFinite(s.Position.X) && double.IsFinite(s.Position.Y) && double.IsFinite(s.Position.Z));
            Assert.True(double.IsFinite(s.VelocityEnu.X) && double.IsFinite(s.VelocityEnu.Y) && double.IsFinite(s.VelocityEnu.Z));
            Assert.True(double.IsFinite(s.Orientation.X) && double.IsFinite(s.Orientation.Y)
                && double.IsFinite(s.Orientation.Z) && double.IsFinite(s.Orientation.W));
            Assert.Equal(s.StateHash(), simB.State.StateHash());
        }
    }

    [Fact]
    public void NorthAfricaWeatherPresetsLoadDeterministicallyWithZeroAllocationsAndNetRoundTrip()
    {
        WeatherLoadResult loaded = LoadShippedWeather();
        Assert.False(loaded.HasErrors);
        Assert.Empty(loaded.Diagnostics);

        foreach (string name in new[] { "desert-clear", "khamsin-dust" })
        {
            Assert.True(loaded.Library.TryResolve(name, out WeatherPreset preset), $"Missing preset '{name}'.");
            Assert.Equal("summer", preset.Season);
            Assert.False(string.IsNullOrWhiteSpace(preset.DisplayName));
            Assert.False(string.IsNullOrWhiteSpace(preset.Summary));
            Assert.True(preset.Regions.Count >= 4);

            byte[] wire = NetProtocol.EncodeWeatherMap(preset, 0x19421104ABCDEF01UL);
            Assert.True(NetProtocol.TryDecodeWeatherMap(wire, out NetWeatherMap netMap));
            WeatherPreset decoded = netMap.ToPreset();

            foreach (StartLocationEntry site in LoadMainStarts().Where(e => e.Country is "Morocco" or "Algeria" or "Tunisia" or "Libya" or "Egypt"))
            {
                WeatherSample a = preset.SampleAt(site.Latitude, site.Longitude, 600.0, 12.0, 20.0);
                WeatherSample b = preset.SampleAt(site.Latitude, site.Longitude, 600.0, 12.0, 20.0);
                WeatherSample c = decoded.SampleAt(site.Latitude, site.Longitude, 600.0, 12.0, 20.0);

                Assert.Equal(PrecipitationKind.None, a.PrecipitationKind);
                Assert.Equal(0.0, a.PrecipitationIntensity);
                Assert.True(a.VisibilityKm is double vis && double.IsFinite(vis) && vis > 0.0);
                Assert.True(double.IsFinite(a.WindSpeedMs) && a.WindSpeedMs >= 0.0);
                Assert.Equal(BitConverter.DoubleToInt64Bits(a.WindVelocityEnu.X), BitConverter.DoubleToInt64Bits(b.WindVelocityEnu.X));
                Assert.Equal(BitConverter.DoubleToInt64Bits(a.WindVelocityEnu.Y), BitConverter.DoubleToInt64Bits(b.WindVelocityEnu.Y));
                Assert.Equal(BitConverter.DoubleToInt64Bits(a.WindVelocityEnu.X), BitConverter.DoubleToInt64Bits(c.WindVelocityEnu.X));
                Assert.Equal(BitConverter.DoubleToInt64Bits(a.VisibilityKm!.Value), BitConverter.DoubleToInt64Bits(c.VisibilityKm!.Value));
            }

            for (int w = 0; w < 100; w++)
            {
                _ = preset.SampleAt(32.0836, 23.9764, 600.0, w * 0.1, 20.0);
            }
            double sink = 0.0;
            long alloc = AllocationProbe.MinAllocatedBytes(() =>
            {
                for (int i = 0; i < 1_000; i++)
                {
                    WeatherSample s = preset.SampleAt(30.0 + (i % 7) * 1.0, -5.0 + (i % 10) * 3.8, 800.0, i * 0.05, 10.0);
                    sink += s.WindSpeedMs + s.TurbulenceIntensity;
                }
            });
            Assert.Equal(0L, alloc);
            Assert.True(double.IsFinite(sink));
        }

        WeatherPreset desertClear = loaded.Library.Resolve("desert-clear");
        WeatherSample tunisClear = desertClear.SampleAt(36.8065, 10.1815, 600.0, 0.0);
        Assert.True(tunisClear.VisibilityKm!.Value >= 60.0);

        WeatherPreset khamsin = loaded.Library.Resolve("khamsin-dust");
        WeatherSample tobrukKhamsin = khamsin.SampleAt(32.0836, 23.9764, 600.0, 0.0);
        WeatherSample alameinKhamsin = khamsin.SampleAt(30.8333, 28.9500, 600.0, 0.0);
        WeatherSample casablancaFlank = khamsin.SampleAt(33.5731, -7.5898, 600.0, 0.0);
        Assert.True(tobrukKhamsin.VisibilityKm!.Value < 12.0);
        Assert.True(alameinKhamsin.VisibilityKm!.Value < 10.0);
        Assert.True(casablancaFlank.VisibilityKm!.Value > 40.0);
        Assert.True(alameinKhamsin.WindSpeedMs > casablancaFlank.WindSpeedMs);
    }

    [Fact]
    public void SouthernCorridorStartsResolveGeodeticPagesAndDetailGridCells()
    {
        StartLocationEntry[] all = LoadMainStarts();
        StartLocationEntry[] southern = all
            .Where(e => e.Country is "Morocco" or "Egypt"
                && e.Latitude < 32.0
                && (e.Kind != StartLocationKind.Airfield || e.Id.StartsWith("airfield-", StringComparison.Ordinal)))
            .OrderBy(e => e.Id, StringComparer.Ordinal)
            .ToArray();

        string[] expectedSouthernIds =
        {
            "airfield-cairo-west",
            "airfield-el-alamein-lg104",
            "city-alexandria",
            "city-cairo",
            "city-el-alamein",
            "city-marrakech",
            "city-mersa-matruh",
            "city-port-said",
            "city-suez",
        };
        Assert.Equal(expectedSouthernIds, southern.Select(e => e.Id).ToArray());

        foreach (StartLocationEntry entry in southern)
        {
            Assert.InRange(entry.Latitude, 26.0, 32.0);
            Assert.InRange(entry.Longitude, -14.0, 42.0);

            GeodeticDetailGrid.Corner corner = GeodeticDetailGrid.NearestCorner(entry.Longitude, entry.Latitude);
            Assert.True(
                GeodeticDetailGrid.TrySampleCell(
                    corner, 0xF, entry.Longitude, entry.Latitude,
                    out double u, out double v, out int col, out int row),
                $"Failed to map '{entry.Id}' ({entry.Latitude}, {entry.Longitude}) into 2x2 detail window.");
            Assert.InRange(u, 0.0, 1.0);
            Assert.InRange(v, 0.0, 1.0);
            Assert.InRange(col, 0, 1);
            Assert.InRange(row, 0, 1);

            GeodeticDetailGrid.Cell cell = GeodeticDetailGrid.WindowCell(corner, col, row);
            int expectedWestHalf = (int)System.Math.Floor(entry.Longitude * GeodeticDetailGrid.SubdivisionsPerDegree);
            int expectedSouthHalf = (int)System.Math.Floor(entry.Latitude * GeodeticDetailGrid.SubdivisionsPerDegree);
            Assert.Equal(expectedWestHalf, cell.WestHalfDeg);
            Assert.Equal(expectedSouthHalf, cell.SouthHalfDeg);
        }
    }

    [Fact]
    public void LocalGeodeticBundleCoversSouthernCorridorWhenInstalled()
    {
        string? repoRoot = TryFindRepoRoot();
        if (repoRoot is null)
            return;

        string geodeticDir = Path.Combine(repoRoot, "game", "assets", "terrain", "europe-geodetic-1944");
        string catalogPath = Path.Combine(geodeticDir, "catalog.json");
        if (!File.Exists(catalogPath))
            return;

        using JsonDocument doc = JsonDocument.Parse(File.ReadAllText(catalogPath));
        JsonElement root = doc.RootElement;
        Assert.Equal(1, root.GetProperty("version").GetInt32());
        Assert.Equal("2024/Q3", root.GetProperty("quarter").GetString());
        Assert.Equal("copernicus-glo90", root.GetProperty("dem").GetString());
        int[] bounds = root.GetProperty("bounds").EnumerateArray().Select(e => e.GetInt32()).ToArray();
        Assert.Equal(4, bounds.Length);
        Assert.True(bounds[0] <= -14 && bounds[1] <= 26 && bounds[2] >= 42 && bounds[3] >= 64,
            $"Expected geodetic bounds covering [-14, 26, 42, 64], got [{string.Join(", ", bounds)}].");

        StartLocationEntry[] southern = LoadMainStarts()
            .Where(e => e.Country is "Morocco" or "Egypt"
                && e.Latitude < 32.0
                && (e.Kind != StartLocationKind.Airfield || e.Id.StartsWith("airfield-", StringComparison.Ordinal)))
            .ToArray();

        string detailDir = Path.Combine(repoRoot, "game", "assets", "terrain", "europe-geodetic-detail-1944", "rgb3600");
        bool hasDetail = Directory.Exists(detailDir);

        foreach (StartLocationEntry entry in southern)
        {
            int west = (int)System.Math.Floor(entry.Longitude);
            int south = (int)System.Math.Floor(entry.Latitude);
            foreach (string tier in new[] { "h75", "h300", "h1200", "rgb225", "rgb900" })
            {
                string pagePath = Path.Combine(geodeticDir, tier, $"{west}_{south}.bin");
                Assert.True(File.Exists(pagePath), $"Missing {tier} page for '{entry.Id}': {pagePath}");
            }

            if (hasDetail)
            {
                int w2 = (int)System.Math.Floor(entry.Longitude * GeodeticDetailGrid.SubdivisionsPerDegree);
                int s2 = (int)System.Math.Floor(entry.Latitude * GeodeticDetailGrid.SubdivisionsPerDegree);
                string detailPath = Path.Combine(detailDir, $"{w2}_{s2}.jpg.bin");
                Assert.True(File.Exists(detailPath), $"Missing rgb3600 detail page for '{entry.Id}': {detailPath}");
            }
        }
    }

    private static readonly (string Id, string Country, string Profile)[] ExpectedNorthAfricaAirfields =
    {
        ("airfield-tunis-el-aouina", "Tunisia", "luftwaffe-fliegerhorst"),
        ("airfield-tripoli-castel-benito", "Libya", "desert-alg"),
        ("airfield-benghazi-benina", "Libya", "desert-alg"),
        ("airfield-tobruk-el-adem", "Libya", "desert-alg"),
        ("airfield-el-alamein-lg104", "Egypt", "desert-alg"),
        ("airfield-cairo-west", "Egypt", "desert-alg"),
        ("airfield-algiers-maison-blanche", "Algeria", "luftwaffe-fliegerhorst"),
        ("airfield-casablanca-cazes", "Morocco", "desert-alg"),
    };

    [Fact]
    public void NorthAfricaAirfieldsAndDesertProfileResolveWithMatchingStarts()
    {
        string airfieldsPath = Path.Combine(AppContext.BaseDirectory, "airfields", "airfields.json");
        string json = File.ReadAllText(airfieldsPath);
        AirfieldProfileLibrary profiles = AirfieldProfileLibrary.Load(json);
        AirfieldCatalog catalog = AirfieldCatalog.Load(json);
        StartLocationEntry[] starts = LoadMainStarts();

        AirfieldSurfaceProfile desertAlg = profiles.Resolve("europe-1944", profileOverride: "desert-alg");
        Assert.Equal("desert-alg", desertAlg.Id);
        Assert.Equal(AirfieldSurfaceType.DesertSand, desertAlg.Surface);
        Assert.False(desertAlg.PaintedCentreline);
        Assert.True(desertAlg.ThresholdMarkers);

        foreach ((string id, string country, string profileId) in ExpectedNorthAfricaAirfields)
        {
            AirfieldSpec? spec = catalog.FindById(id);
            Assert.NotNull(spec);
            Assert.Equal(country, spec!.Country);
            Assert.Equal(profileId, spec.ProfileId);
            Assert.InRange(spec.Latitude, 26.0, 37.5);
            Assert.InRange(spec.Longitude, -10.0, 35.0);

            AirfieldPlacementSpec resolved = AirfieldCatalog.Resolve(spec);
            Assert.True(double.IsFinite(resolved.SpawnEast) && double.IsFinite(resolved.SpawnNorth));
            Assert.True(double.IsFinite(resolved.EcefX) && double.IsFinite(resolved.EcefY) && double.IsFinite(resolved.EcefZ));

            StartLocationEntry? start = StartLocationCatalog.FindById(starts, id);
            Assert.NotNull(start);
            Assert.Equal(StartLocationKind.Airfield, start!.Kind);
            Assert.Equal(country, start.Country);
            Assert.False(start.Airborne);
            Assert.True(start.GlobeOnly);
            Assert.Equal(0.0, start.AltitudeMeters);
            Assert.Equal(StartLocationCatalog.EuropeLayerId, start.LayerId);
            Geodetic geo = Geodetic.FromDegrees(start.Latitude, start.Longitude, 0.0);
            Assert.True(Datum.TryUndulation(geo.Latitude, geo.Longitude, out double undulation));
            Assert.True(double.IsFinite(undulation));
        }
    }

    [Fact]
    public void NorthAfricaStructureRegionsAreRegisteredWithGeodeticHeightSource()
    {
        string? repoRoot = TryFindRepoRoot();
        if (repoRoot is null)
            return;

        string registryPath = Path.Combine(repoRoot, "theatres", "structures-regions.toml");
        string registryText = File.ReadAllText(registryPath);
        string[] expectedRegions =
        {
            "tunisia-1944",
            "libya-1944",
            "egypt-delta-1944",
            "algeria-morocco-1944",
        };

        int prevIdx = registryText.IndexOf("\"france-southeast-1944\"", StringComparison.Ordinal);
        Assert.True(prevIdx >= 0);

        foreach (string regionId in expectedRegions)
        {
            int idx = registryText.IndexOf($"\"{regionId}\"", StringComparison.Ordinal);
            Assert.True(idx > prevIdx, $"Region '{regionId}' must be listed after existing European regions.");
            prevIdx = idx;

            string tomlPath = Path.Combine(repoRoot, "theatres", regionId, "structures.toml");
            Assert.True(File.Exists(tomlPath), $"Missing {tomlPath}");
            string toml = File.ReadAllText(tomlPath);
            Assert.Contains("era = \"northafrica\"", toml);
            Assert.Contains("palette = \"northafrica\"", toml);
            Assert.Contains("ownership = \"extracts\"", toml);
            Assert.Contains("height_source = \"geodetic\"", toml);
        }

        string palettePath = Path.Combine(repoRoot, "game", "assets", "structures", "palettes", "northafrica.json");
        Assert.True(File.Exists(palettePath));
        using JsonDocument paletteDoc = JsonDocument.Parse(File.ReadAllText(palettePath));
        Assert.Equal(16, paletteDoc.RootElement.GetProperty("walls").GetArrayLength());
        Assert.Equal(8, paletteDoc.RootElement.GetProperty("roofs").GetArrayLength());
    }

    private static readonly (string StartId, string Country, string RegionId, string Slug)[] ExpectedNorthAfricaLandmarks =
    {
        ("landmark-giza-great-pyramid", "Egypt", "egypt-delta-1944", "giza-great-pyramid"),
        ("landmark-cairo-citadel", "Egypt", "egypt-delta-1944", "cairo-citadel"),
        ("landmark-alexandria-qaitbay-citadel", "Egypt", "egypt-delta-1944", "alexandria-qaitbay-citadel"),
        ("landmark-tripoli-red-castle", "Libya", "libya-1944", "tripoli-red-castle"),
        ("landmark-tunis-zitouna-mosque", "Tunisia", "tunisia-1944", "tunis-zitouna-mosque"),
        ("landmark-algiers-casbah-citadel", "Algeria", "algeria-morocco-1944", "algiers-casbah-citadel"),
    };

    [Fact]
    public void NorthAfricaLandmarksHaveGlobeOnlyStartsAndValidAssets()
    {
        string landmarksStartsJson = File.ReadAllText(Path.Combine(
            AppContext.BaseDirectory, "starts", "start_locations_landmarks.json"));
        StartLocationEntry[] landmarkStarts = StartLocationCatalog.ParseFile(landmarksStartsJson);
        var byId = landmarkStarts.ToDictionary(e => e.Id, StringComparer.Ordinal);
        string? repoRoot = TryFindRepoRoot();

        foreach ((string startId, string country, string regionId, string slug) in ExpectedNorthAfricaLandmarks)
        {
            Assert.True(byId.TryGetValue(startId, out StartLocationEntry? entry),
                $"Missing North Africa landmark start '{startId}'.");
            Assert.Equal(StartLocationKind.Landmark, entry!.Kind);
            Assert.Equal(country, entry.Country);
            Assert.Equal(regionId, entry.RegionId);
            Assert.True(entry.Airborne, $"{startId} must be airborne.");
            Assert.True(entry.GlobeOnly, $"{startId} must be globe_only=true.");
            Assert.Equal(StartLocationCatalog.EuropeLayerId, entry.LayerId);
            Assert.InRange(entry.Latitude, 26.0, 37.5);
            Assert.InRange(entry.Longitude, -10.0, 35.0);
            Assert.InRange(entry.AltitudeMeters, 400.0, 600.0);

            Geodetic geo = Geodetic.FromDegrees(entry.Latitude, entry.Longitude, entry.AltitudeMeters);
            Assert.True(Datum.TryUndulation(geo.Latitude, geo.Longitude, out double undulation));
            Assert.True(double.IsFinite(undulation));
            Assert.True(GlobeGeodesy.TryProject(geo, out _));
            (double east, double north) = entry.ToLocalMeters();
            Assert.True(double.IsFinite(east) && double.IsFinite(north));

            if (repoRoot is not null)
            {
                string tomlPath = Path.Combine(repoRoot, "theatres", regionId, "landmarks.toml");
                Assert.True(File.Exists(tomlPath), $"Missing {tomlPath}");
                string toml = File.ReadAllText(tomlPath);
                Assert.Contains($"id = \"{slug}\"", toml);
                Assert.Contains($"model = \"{slug}\"", toml);

                string glbPath = Path.Combine(repoRoot, "game", "assets", "landmarks", $"{slug}.glb");
                Assert.True(File.Exists(glbPath), $"Missing authored GLB {glbPath}");
                long bytes = new FileInfo(glbPath).Length;
                // Spec 0029 bakes per-vertex COLOR_0 (u16x4) + TEXCOORD_0 (u16x2) for <=2-material packing.
                Assert.InRange(bytes, 1024L, 4_000_000L);

                string importPath = glbPath + ".import";
                Assert.True(File.Exists(importPath), $"Missing Godot .import file {importPath}");
                Assert.Contains("meshes/generate_lods=false", File.ReadAllText(importPath));
            }
        }
    }

    private static string? TryFindRepoRoot()
    {
        DirectoryInfo? dir = new(AppContext.BaseDirectory);
        while (dir is not null)
        {
            if (Directory.Exists(Path.Combine(dir.FullName, "theatres"))
                && Directory.Exists(Path.Combine(dir.FullName, "game")))
                return dir.FullName;
            dir = dir.Parent;
        }
        return null;
    }
}
