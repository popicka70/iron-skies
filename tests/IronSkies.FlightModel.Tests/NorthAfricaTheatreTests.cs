using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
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
        string json = File.ReadAllText(Path.Combine(
            AppContext.BaseDirectory, "starts", "start_locations.json"));
        return StartLocationCatalog.ParseFile(json);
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
}
