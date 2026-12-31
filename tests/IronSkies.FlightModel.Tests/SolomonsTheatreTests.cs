using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class SolomonsTheatreTests
{
    private static string FindRepoRoot()
    {
        string? dir = AppContext.BaseDirectory;
        while (!string.IsNullOrEmpty(dir))
        {
            if (File.Exists(Path.Combine(dir, "game", "assets", "starts", "start_locations.json")))
            {
                return dir;
            }
            dir = Directory.GetParent(dir)?.FullName;
        }
        throw new DirectoryNotFoundException("Could not locate Iron Skies repository root.");
    }

    [Fact]
    public void Utm57SProjectionMatchesProjWithinOneMillimetreAndRoundTrips()
    {
        // PROJ reference values from: proj -f %.6f +proj=utm +zone=57 +south +ellps=WGS84
        (string Name, double Lat, double Lon, double ExpectedE, double ExpectedN)[] refs =
        {
            ("Henderson Field", -9.4280, 160.0548, 615804.018585, 8957654.151064),
            ("Honiara",         -9.4300, 159.9500, 604296.611544, 8957465.982671),
            ("Munda Point",     -8.3280, 157.2630, 308711.857365, 9079020.878902),
            ("Buka",            -5.4223, 154.6728,  20180.062407, 9398940.363115),
        };

        foreach (var r in refs)
        {
            GlobeGeodesy.Geodetic geo = GlobeGeodesy.Geodetic.FromDegrees(r.Lat, r.Lon);
            GlobeGeodesy.Utm utm = GlobeGeodesy.Project(geo, GlobeGeodesy.SolomonsUtm57S);
            double errE = System.Math.Abs(utm.East - r.ExpectedE);
            double errN = System.Math.Abs(utm.North - r.ExpectedN);
            Assert.True(errE < 1e-3 && errN < 1e-3, $"{r.Name}: UTM 57S error ({errE:E3}, {errN:E3}) m");

            GlobeGeodesy.Geodetic back = GlobeGeodesy.Unproject(utm.East, utm.North, GlobeGeodesy.SolomonsUtm57S);
            Assert.InRange(System.Math.Abs(back.Latitude / GlobeGeodesy.Degrees - r.Lat), 0.0, 1e-7);
            Assert.InRange(System.Math.Abs(back.Longitude / GlobeGeodesy.Degrees - r.Lon), 0.0, 1e-7);

            // AirfieldCatalog engine-free UTM 57S projection must agree sub-mm with GlobeGeodesy.
            (double ae, double an, double aConv) = AirfieldCatalog.ProjectToCrs(r.Lat, r.Lon, AirfieldCatalog.SolomonsCrs);
            Assert.True(System.Math.Abs(ae - utm.East) < 1e-3 && System.Math.Abs(an - utm.North) < 1e-3,
                $"{r.Name}: AirfieldCatalog UTM 57S mismatch");
            Assert.True(System.Math.Abs(aConv - utm.Convergence) < 1e-8);
        }
    }

    [Fact]
    public void SolomonsEgm2008DatumMatchesProjCctReferenceHeights()
    {
        string root = FindRepoRoot();
        byte[] gz = File.ReadAllBytes(Path.Combine(root, "game", "assets", "geodesy", "egm2008-solomons.gz"));
        GlobeDatum datum = GlobeDatum.LoadSolomons(gz);

        // PROJ reference values: cct +proj=vgridshift +grids=us_nga_egm08_25.tif +multiplier=1
        (string Name, double Lat, double Lon, double ExpectedM)[] refs =
        {
            ("Henderson Field", -9.4280, 160.0548, 66.1361),
            ("Munda Point",     -8.3280, 157.2630, 69.9778),
            ("Buka",            -5.4223, 154.6728, 69.2564),
        };

        foreach (var r in refs)
        {
            double n = datum.Undulation(r.Lat * GlobeGeodesy.Degrees, r.Lon * GlobeGeodesy.Degrees);
            Assert.InRange(System.Math.Abs(n - r.ExpectedM), 0.0, 0.02);
        }
    }

    [Fact]
    public void SolomonsAirfieldsAndStartsResolveCleanlyInUtm57S()
    {
        string root = FindRepoRoot();
        string airfieldsJson = File.ReadAllText(Path.Combine(root, "game", "assets", "airfields", "airfields.json"));
        AirfieldCatalog solomons = AirfieldCatalog.Load(airfieldsJson).FilterForTheatre(AirfieldCatalog.SolomonsTheatreId);
        Assert.True(solomons.Specs.Count >= 12, $"Expected >= 12 Solomon Islands airfields, got {solomons.Specs.Count}");

        AirfieldPlacementSpec[] resolved = solomons.ResolveAllForTheatre(
            AirfieldCatalog.SolomonsTheatreId,
            AirfieldCatalog.DefaultSolomonsOriginEasting,
            AirfieldCatalog.DefaultSolomonsOriginNorthing,
            AirfieldCatalog.SolomonsCrs);
        Assert.Equal(solomons.Specs.Count, resolved.Length);

        AirfieldPlacementSpec henderson = resolved.Single(a => a.Id == "airfield-henderson-field");
        Assert.InRange(System.Math.Abs(henderson.CenterEast), 0.0, 1.0);
        Assert.InRange(System.Math.Abs(henderson.CenterNorth), 0.0, 1.0);
        Assert.Equal("pacific-psp", henderson.ProfileId);
        Assert.Equal(GroundSurfaceKind.SommerfeldTrack, GradedAirfieldGround.ResolveRunwaySurfaceKind(henderson.ProfileId, null));
        Assert.Equal(GroundSurfaceKind.CrushedLimestone, GradedAirfieldGround.ResolveRunwaySurfaceKind("pacific-coral", null));

        // Verify StartLocationCatalog exposes all 12 airfields + 12 island/mountain starts with globe_only=true.
        StartLocationEntry[] airStarts = StartLocationCatalog.FromAirfieldCatalog(solomons);
        StartLocationEntry[] jsonStarts = StartLocationCatalog.ParseFile(
            File.ReadAllText(Path.Combine(root, "game", "assets", "starts", "start_locations.json")));
        StartLocationEntry[] solJsonStarts = jsonStarts.Where(s => s.LayerId == StartLocationCatalog.SolomonsLayerId).ToArray();
        Assert.True(solJsonStarts.Length >= 12, $"Expected >= 12 Solomon Islands starts, got {solJsonStarts.Length}");
        Assert.All(airStarts.Concat(solJsonStarts), entry =>
        {
            Assert.True(entry.GlobeOnly);
            Assert.Equal(StartLocationCatalog.SolomonsLayerId, entry.RequiredTheatre);
            Assert.InRange(entry.Latitude, -12.0, -5.0);
            Assert.InRange(entry.Longitude, 154.0, 163.0);
        });
    }

    [Fact]
    public void TropicalNatureUsesEvergreenPalmsRainforestPeakTreelineAndVolcanicLithology()
    {
        // Tropical Pacific classification, evergreen palms on coast, emergent/canopy rainforest on ridges.
        Assert.Equal(ForestRegion.TropicalPacific, ForestSpeciesCatalog.ClassifyRegion(160.05, -9.43, 12.0));
        var coastSeen = new HashSet<int>();
        var ridgeSeen = new HashSet<int>();
        var swampSeen = new HashSet<int>();
        for (uint h = 0; h < 200; h++)
        {
            uint hash = h * 2654435761u + 17u;
            coastSeen.Add(ForestSpeciesCatalog.ResolveRegionalSpecies(0, 160.05, -9.43, 12.0, hash, false));
            ridgeSeen.Add(ForestSpeciesCatalog.ResolveRegionalSpecies(0, 160.06, -9.70, 1400.0, hash, false));
            swampSeen.Add(ForestSpeciesCatalog.ResolveRegionalSpecies(0, 157.27, -8.33, 2.0, hash, true));
        }

        Assert.Contains(ForestSpeciesCatalog.CoconutPalm, coastSeen);
        Assert.Contains(ForestSpeciesCatalog.TropicalCanopy, coastSeen);
        Assert.Contains(ForestSpeciesCatalog.TropicalEmergent, ridgeSeen);
        Assert.Contains(ForestSpeciesCatalog.TropicalMangrove, swampSeen);
        Assert.All(coastSeen.Concat(ridgeSeen).Concat(swampSeen), s =>
        {
            Assert.True(ForestSpeciesCatalog.IsTropicalSpecies(s));
            Assert.False(ForestSpeciesCatalog.IsDeciduous(s));
        });

        // Tropical treeline climbs over Guadalcanal's 2,335 m Mt Popomanaseu without alpine snow.
        AlpineTreelineProfile profile = AlpineTreelineModel.ResolveProfile(160.06, -9.70);
        Assert.Equal(AlpineRangeId.TropicalPacific, profile.Range);
        Assert.True(profile.TimberlineMeters >= 3000.0);
        Assert.True(WorldSurfaceWeatherModel.ClimaticSnowLineMslM(15, -9.43) >= 4500.0);
        Assert.True(WorldSurfaceWeatherModel.ClimaticSnowLineMslM(200, -9.43) >= 4500.0);

        // Volcanic lithology zone loads cleanly in EPSG:32757.
        string root = FindRepoRoot();
        string lithJson = File.ReadAllText(Path.Combine(root, "game", "assets", "terrain", "rock", "mountain_lithology.json"));
        MountainLithologyCatalog solLith = MountainLithologyCatalog.FromJson(
            lithJson,
            AirfieldCatalog.DefaultSolomonsOriginEasting,
            AirfieldCatalog.DefaultSolomonsOriginNorthing,
            AirfieldCatalog.SolomonsCrs);
        Assert.True(solLith.ZoneCount >= 1);
        var active = new MountainLithologyCatalog.LithologyZone[4];
        int count = solLith.SelectActiveZones(0.0, 0.0, 150_000.0, active);
        Assert.Equal(1, count);
        Assert.Equal("solomons-volcanic", active[0].Id);
        Assert.True(active[0].Profile.WeightDarkGneiss >= 0.85);
    }

    [Fact]
    public void TropicalWeatherStationsPresetsAndSouthernHemisphereCoriolisWork()
    {
        string root = FindRepoRoot();
        string presetsDir = Path.Combine(root, "game", "assets", "weather", "presets");
        WeatherLibrary library = WeatherPresetLoader.LoadLayered(null, presetsDir, null).Library;

        Assert.True(library.TryResolve("solomons-trade-winds", out WeatherPreset trades));
        Assert.True(library.TryResolve("solomons-tropical-squalls", out WeatherPreset squalls));
        WeatherSample tradeSample = trades.SampleAt(-9.43, 160.05, 500.0, 0.0);
        WeatherSample squallSample = squalls.SampleAt(-9.25, 159.90, 500.0, 0.0);
        Assert.True(tradeSample.TemperatureK > 296.0);
        Assert.True(squallSample.PrecipitationIntensity > 0.4);
        Assert.True(squallSample.ThunderstormActivity > 0.4);

        // Verify WeatherNetProtocol round-trip for tropical presets.
        byte[] wire = WeatherNetProtocol.Encode(squalls, 42);
        Assert.True(WeatherNetProtocol.TryDecode(wire, out NetWeatherMap decoded));
        Assert.Equal(squallSample, decoded.Preset.SampleAt(-9.25, 159.90, 500.0, 0.0));

        // Verify Southern Hemisphere Low rotates clockwise (opposite of Northern Hemisphere CCW).
        var nhLow = new SynopticSystem(
            SynopticSystemKind.Low, 48.0, 10.0, 990.0, 220.0, 950.0, 18.0, 1.2, 210.0, 110.0, 1.5, 0.8, 0.6, 0.3, 0.0);
        var shLow = nhLow with { CenterLatDeg = -9.5, CenterLonDeg = 160.0 };
        // Evaluate directly north of center (rx = 0, ry = +1):
        // NH CCW blows westward (E < 0); SH CW blows eastward (E > 0).
        SynopticFieldSample nhNorth = SynopticFieldModel.EvaluateAt([nhLow], 50.0, 10.0, 0.0);
        SynopticFieldSample shNorth = SynopticFieldModel.EvaluateAt([shLow], -7.5, 160.0, 0.0);
        Assert.True(nhNorth.VortexWindEastMs < -2.0, $"NH Low north of eye should blow west, got {nhNorth.VortexWindEastMs}");
        Assert.True(shNorth.VortexWindEastMs > 2.0, $"SH Low north of eye should blow east, got {shNorth.VortexWindEastMs}");
    }
}
