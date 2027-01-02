using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using IronSkies.FlightModel.World;
using IronSkies.Game;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public sealed class StartLocationCatalogTests
{
    private static readonly (string Id, double East, double North)[] LegacyCapitals =
    {
        ("capital-london", 7810, 254922),
        ("capital-paris", 201013, -29902),
        ("capital-berlin", 917480, 491144),
        ("capital-brussels", 325824, 203340),
        ("capital-amsterdam", 345444, 376637),
        ("capital-luxembourg", 467752, 80379),
        ("capital-vienna", 1244330, 68519),
        ("capital-prague", 1051102, 240090),
        ("capital-edinburgh", -203264, 745656),
        ("capital-cardiff", -203943, 248156),
    };

    private static readonly string[] LegacyMountainIds =
    {
        "alps", "pyrenees", "scandes-south", "scandes-north",
        "carpathians-west", "carpathians-east",
        "apennines-north", "apennines-south",
        "dinarides", "pindus", "iberia-central", "cantabrian",
        "sierra-nevada", "massif-central", "uk-highlands",
        "wales-lake-district", "iceland",
    };

    private static StartLocationEntry[] LoadMergedCatalog()
    {
        string baseDir = AppContext.BaseDirectory;
        string airfieldsJson = File.ReadAllText(Path.Combine(baseDir, "airfields", "airfields.json"));
        string mainJson = File.ReadAllText(Path.Combine(baseDir, "starts", "start_locations.json"));
        string landmarksJson = File.ReadAllText(
            Path.Combine(baseDir, "starts", "start_locations_landmarks.json"));
        return StartLocationCatalog.Merge(
            StartLocationCatalog.FromAirfieldCatalog(AirfieldCatalog.Load(airfieldsJson)),
            StartLocationCatalog.ParseFile(mainJson),
            StartLocationCatalog.ParseFile(landmarksJson));
    }

    private static string FindRepoRoot()
    {
        DirectoryInfo? dir = new(AppContext.BaseDirectory);
        while (dir is not null)
        {
            if (Directory.Exists(Path.Combine(dir.FullName, "theatres"))
                && Directory.Exists(Path.Combine(dir.FullName, "game")))
            {
                return dir.FullName;
            }

            dir = dir.Parent;
        }

        throw new DirectoryNotFoundException("Could not locate repository root from test directory.");
    }

    [Fact]
    public void AllIdsAreUniqueAndCoordinatesLieInsideEurope()
    {
        StartLocationEntry[] all = LoadMergedCatalog();
        Assert.True(all.Length >= 1300, $"Expected 1300+ start locations, got {all.Length}.");

        var seen = new HashSet<string>(StringComparer.Ordinal);
        foreach (StartLocationEntry entry in all)
        {
            Assert.True(seen.Add(entry.Id), $"Duplicate start location id '{entry.Id}'.");
            Assert.False(string.IsNullOrWhiteSpace(entry.Label));
            Assert.False(string.IsNullOrWhiteSpace(entry.Country));
            if (string.Equals(entry.LayerId, StartLocationCatalog.SolomonsLayerId, StringComparison.OrdinalIgnoreCase))
            {
                Assert.InRange(entry.Latitude, -12.0, -5.0);
                Assert.InRange(entry.Longitude, 154.0, 163.0);
            }
            else if (string.Equals(entry.LayerId, StartLocationCatalog.EarthGlobeLayerId, StringComparison.OrdinalIgnoreCase))
            {
                Assert.InRange(entry.Latitude, -14.0, 29.0);
                Assert.True(entry.Longitude >= 99.0 || entry.Longitude <= -153.0,
                    $"Universal-globe Pacific start '{entry.Id}' lon {entry.Longitude} outside Pacific envelope.");
            }
            else
            {
                Assert.InRange(entry.Latitude, 25.0, 72.0);
                Assert.InRange(entry.Longitude, -50.0, 50.0);
            }
            Assert.InRange(entry.AltitudeMeters, 0.0, 6000.0);
            Assert.InRange(entry.HeadingDegrees, 0.0, 360.0);
        }
    }

    [Fact]
    public void EveryLegacyIdResolvesAndCapitalsRoundTripWithinOneMetre()
    {
        StartLocationEntry[] all = LoadMergedCatalog();

        StartLocationEntry? airfield = StartLocationCatalog.FindById(all, "airfield");
        Assert.NotNull(airfield);
        Assert.Equal(StartLocationKind.Airfield, airfield.Kind);
        Assert.False(airfield.Airborne);
        Assert.Equal("", airfield.LayerId);

        foreach ((string id, double expectedEast, double expectedNorth) in LegacyCapitals)
        {
            StartLocationEntry? entry = StartLocationCatalog.FindById(all, id);
            Assert.NotNull(entry);
            Assert.Equal(StartLocationKind.City, entry.Kind);
            (double east, double north) = entry.ToLocalMeters();
            double de = east - expectedEast;
            double dn = north - expectedNorth;
            double error = System.Math.Sqrt(de * de + dn * dn);
            Assert.True(error <= 1.0,
                $"{id} round-trip error {error:F3} m exceeds 1 m (got {east:F2}, {north:F2}).");
        }

        foreach (string id in LegacyMountainIds)
        {
            StartLocationEntry? entry = StartLocationCatalog.FindById(all, id);
            Assert.NotNull(entry);
            Assert.Equal(StartLocationKind.Mountain, entry.Kind);
            Assert.False(string.IsNullOrEmpty(entry.LayerId));
        }

        string[] patchLayers = StartLocationCatalog.DistinctMountainPatchLayers(all);
        Assert.Equal(17, patchLayers.Length);
    }

    [Fact]
    public void GlobeOnlyMatchesFlatSquareBoundaryAndGeodeticCoverage()
    {
        StartLocationEntry[] all = LoadMergedCatalog();
        int globeCount = 0;

        foreach (StartLocationEntry entry in all)
        {
            if (string.Equals(entry.LayerId, StartLocationCatalog.SolomonsLayerId, StringComparison.OrdinalIgnoreCase))
            {
                Assert.True(entry.GlobeOnly, $"Solomons start '{entry.Id}' must be globe_only.");
                Assert.InRange(entry.Longitude, 154.0, 163.0);
                Assert.InRange(entry.Latitude, -12.0, -5.0);
                globeCount++;
                continue;
            }

            if (string.Equals(entry.LayerId, StartLocationCatalog.EarthGlobeLayerId, StringComparison.OrdinalIgnoreCase))
            {
                Assert.True(entry.GlobeOnly, $"Universal-globe start '{entry.Id}' must be globe_only.");
                Assert.InRange(entry.Latitude, -14.0, 29.0);
                Assert.True(entry.Longitude >= 99.0 || entry.Longitude <= -153.0,
                    $"Universal-globe start '{entry.Id}' lon {entry.Longitude} outside Pacific envelope.");
                globeCount++;
                continue;
            }

            (double east, double north) = entry.ToLocalMeters();
            bool outsideFlat = System.Math.Abs(east) > StartLocationCatalog.FlatSquareHalfExtentMeters
                || System.Math.Abs(north) > StartLocationCatalog.FlatSquareHalfExtentMeters;
            if (entry.GlobeOnly)
            {
                globeCount++;
                if (entry.Kind == StartLocationKind.Airfield)
                {
                    Assert.InRange(entry.Longitude, -50.0, 50.0);
                    Assert.InRange(entry.Latitude, 25.0, 72.0);
                }
                else
                {
                    // Non-airfield globe-only entries sit inside the core Europe + North Africa geodetic extent.
                    Assert.InRange(entry.Longitude, -14.0, 42.0);
                    Assert.InRange(entry.Latitude, 26.0, 64.0);
                }
            }
            else
            {
                Assert.False(outsideFlat,
                    $"Start '{entry.Id}' ({entry.Latitude}, {entry.Longitude}) is beyond +-2000 km but globe_only=false.");
            }
        }

        Assert.True(globeCount >= 15, $"Expected 15+ globe-only starts, got {globeCount}.");
    }

    [Fact]
    public void EveryLandmarkFromLandmarksTomlIsPresent()
    {
        StartLocationEntry[] all = LoadMergedCatalog();
        string repoRoot = FindRepoRoot();
        string theatresDir = Path.Combine(repoRoot, "theatres");

        var idRegex = new Regex(@"^\s*id\s*=\s*""([a-z0-9-]+)""\s*(?:#.*)?$", RegexOptions.Multiline);
        int checkedCount = 0;
        foreach (string tomlPath in Directory.GetFiles(theatresDir, "landmarks.toml", SearchOption.AllDirectories))
        {
            string text = File.ReadAllText(tomlPath);
            foreach (Match match in idRegex.Matches(text))
            {
                string slug = match.Groups[1].Value;
                string expectedId = $"landmark-{slug}";
                StartLocationEntry? entry = StartLocationCatalog.FindById(all, expectedId);
                Assert.True(entry is not null,
                    $"Landmark '{slug}' from {tomlPath} is missing from start_locations_landmarks.json. "
                    + "Regenerate with: python3 tools/generate_landmark_starts.py");
                Assert.Equal(StartLocationKind.Landmark, entry!.Kind);
                checkedCount++;
            }
        }

        Assert.True(checkedCount >= 264, $"Expected 264+ landmarks across theatres, found {checkedCount}.");
    }

    [Fact]
    public void CountryGroupingAndCrossCountrySearchWork()
    {
        StartLocationEntry[] all = LoadMergedCatalog();
        string[] countries = StartLocationCatalog.Countries(all);
        Assert.Contains("France", countries);
        Assert.Contains("United Kingdom", countries);
        Assert.Contains("Ukraine", countries);

        StartLocationEntry[] france = StartLocationCatalog.ForCountry(all, "France");
        Assert.Equal(StartLocationKind.Airfield, france[0].Kind);
        for (int i = 1; i < france.Length; i++)
        {
            Assert.True(france[i].Kind >= france[i - 1].Kind,
                "ForCountry must group entries in Airfield -> City -> Landmark -> Mountain order.");
        }

        StartLocationEntry[] kyivMatches = StartLocationCatalog.Search(all, "kyiv");
        Assert.NotEmpty(kyivMatches);
        Assert.Contains(kyivMatches, e => e.Id == "city-kyiv");

        StartLocationEntry[] globeMatches = StartLocationCatalog.Search(all, "ukraine globe");
        Assert.NotEmpty(globeMatches);
        Assert.All(globeMatches, e =>
        {
            Assert.Equal("Ukraine", e.Country);
            Assert.True(e.GlobeOnly);
        });
    }

    [Fact]
    public void AvailabilityChecksTerrainLayersRegionsAndGeodeticCatalog()
    {
        StartLocationEntry[] all = LoadMergedCatalog();
        StartLocationEntry airfield = StartLocationCatalog.FindById(all, "airfield")!;
        StartLocationEntry alps = StartLocationCatalog.FindById(all, "alps")!;
        StartLocationEntry kyiv = StartLocationCatalog.FindById(all, "city-kyiv")!;

        // Airfield stays available even when Europe terrain is absent.
        Assert.True(StartLocationCatalog.CheckAvailability(
            airfield, _ => false, _ => false, isGeodeticInstalled: false).Available);

        // Mountain patch requires both Europe and its specific layer.
        StartLocationAvailability noPatch = StartLocationCatalog.CheckAvailability(
            alps, id => id == "europe-1944", _ => true, isGeodeticInstalled: true);
        Assert.False(noPatch.Available);
        Assert.Contains("alps-1944", noPatch.DisabledReason);

        // Globe-only city requires geodetic catalog and its structure region.
        StartLocationAvailability noGlobe = StartLocationCatalog.CheckAvailability(
            kyiv, _ => true, _ => true, isGeodeticInstalled: false);
        Assert.False(noGlobe.Available);
        Assert.Contains("Geodetic", noGlobe.DisabledReason);

        StartLocationAvailability noRegion = StartLocationCatalog.CheckAvailability(
            kyiv, _ => true, _ => false, isGeodeticInstalled: true);
        Assert.False(noRegion.Available);
        Assert.Contains(kyiv.RegionId, noRegion.DisabledReason);

        Assert.True(StartLocationCatalog.CheckAvailability(
            kyiv, _ => true, _ => true, isGeodeticInstalled: true).Available);
    }

    [Fact]
    public void AircraftCatalogDiscoversEveryShippedFlyableAircraft()
    {
        string aircraftDir = Path.Combine(AppContext.BaseDirectory, "aircraft");
        AircraftCatalogEntry[] entries = AircraftCatalog.LoadFromDirectory(aircraftDir);
        Assert.Equal(59, entries.Length);

        var ids = new HashSet<string>(entries.Select(e => e.Id), StringComparer.Ordinal);
        Assert.Equal(59, ids.Count);
        Assert.Contains("spitfire-mk9", ids);
        Assert.Contains("b17g", ids);
        Assert.Contains("me262-a1a", ids);
        Assert.Contains("p38j", ids);
        Assert.Contains("p39q", ids);

        int spitIdx = AircraftCatalog.IndexOf(entries, "spitfire-mk9");
        Assert.True(spitIdx >= 0);
        Assert.Equal("spitfire-mk9", entries[spitIdx].Id);
        Assert.Equal(spitIdx, AircraftCatalog.IndexOf(entries, "nonexistent-aircraft"));
    }

    [Fact]
    public void FromAirfieldCatalog_FiltersByMissionDateAndPreservesLegacyIds()
    {
        string baseDir = AppContext.BaseDirectory;
        AirfieldCatalog catalog = AirfieldCatalog.Load(
            File.ReadAllText(Path.Combine(baseDir, "airfields", "airfields.json")));

        StartLocationEntry[] allAirfields = StartLocationCatalog.FromAirfieldCatalog(catalog);
        Assert.True(allAirfields.Length >= 950);
        Assert.NotNull(StartLocationCatalog.FindById(allAirfields, "airfield"));
        Assert.NotNull(StartLocationCatalog.FindById(allAirfields, "alg-b3-sainte-croix"));
        Assert.NotNull(StartLocationCatalog.FindById(allAirfields, "raf-coningsby"));

        StartLocationEntry[] oct1942 = StartLocationCatalog.FromAirfieldCatalog(
            catalog, new MissionDate(1942, 10, 23));
        Assert.Null(StartLocationCatalog.FindById(oct1942, "alg-b3-sainte-croix"));
        Assert.Null(StartLocationCatalog.FindById(oct1942, "alg-a1-saint-pierre-du-mont"));
        Assert.NotNull(StartLocationCatalog.FindById(oct1942, "airfield-el-alamein-lg104"));

        StartLocationEntry[] jun1944 = StartLocationCatalog.FromAirfieldCatalog(
            catalog, new MissionDate(1944, 6, 20));
        Assert.NotNull(StartLocationCatalog.FindById(jun1944, "alg-b3-sainte-croix"));
        Assert.NotNull(StartLocationCatalog.FindById(jun1944, "alg-a1-saint-pierre-du-mont"));
    }
}
