using System;
using System.Collections.Generic;
using System.IO;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0024 Phase 2 tests: TypeWeatherMap wire round-trip (up to 64 regions),
/// malformed/truncated packet guards, legacy TypeWeather=11 compatibility, server-to-client
/// regional weather parity without local custom JSONs, and external drop-in file discovery.
/// </summary>
public sealed class NetWeatherMapTests
{
    private static WeatherPreset BuildMultiRegionEuropeanPreset()
    {
        var channelFront = new WeatherRegion(
            name: "english-channel",
            latDeg: 50.1,
            lonDeg: -1.4,
            innerRadiusKm: 150.0,
            outerRadiusKm: 480.0,
            surfaceWindSpeedMs: 15.5,
            surfaceWindDirectionDeg: 252.0,
            shearExponent: 0.142857,
            gradientHeightM: 450.0,
            surfaceTurbulence: 0.62,
            turbulenceScaleHeightM: 220.0,
            turbulenceFloor: 0.09,
            visibilityKm: 6.5,
            fogTopMslM: 1800.0,
            surfaceTemperatureOffsetC: -2.5,
            freezingLevelMslM: 1750.0,
            cloudLayers:
            [
                new CloudLayerSpec(550.0, 2100.0, 0.90, isStormCell: false),
                new CloudLayerSpec(3200.0, 7800.0, 0.75, isStormCell: true),
            ],
            precipitationKind: PrecipitationKind.Rain,
            precipitationIntensity: 0.80,
            thunderstormActivity: 0.45,
            weight: 1.5);

        var alpineSnow = new WeatherRegion(
            name: "alps-snowstorm",
            latDeg: 46.4,
            lonDeg: 9.8,
            innerRadiusKm: 140.0,
            outerRadiusKm: 360.0,
            surfaceWindSpeedMs: 11.2,
            surfaceWindDirectionDeg: 315.0,
            shearExponent: 0.16,
            gradientHeightM: 500.0,
            surfaceTurbulence: 0.50,
            turbulenceScaleHeightM: 190.0,
            turbulenceFloor: 0.08,
            visibilityKm: 3.2,
            fogTopMslM: 3400.0,
            surfaceTemperatureOffsetC: -9.5,
            freezingLevelMslM: null,
            cloudLayers:
            [
                new CloudLayerSpec(850.0, 5600.0, 0.95, isStormCell: true),
            ],
            precipitationKind: null, // auto-resolve rain/snow from freezing level
            precipitationIntensity: 0.85,
            thunderstormActivity: 0.30,
            weight: 1.0);

        var rhineFog = new WeatherRegion(
            name: "rhine-valley-fog",
            latDeg: 50.6,
            lonDeg: 7.2,
            innerRadiusKm: 60.0,
            outerRadiusKm: 180.0,
            surfaceWindSpeedMs: 1.5,
            surfaceWindDirectionDeg: 110.0,
            shearExponent: 0.142857,
            gradientHeightM: 220.0,
            surfaceTurbulence: 0.03,
            turbulenceScaleHeightM: 100.0,
            turbulenceFloor: 0.0,
            visibilityKm: 1.2,
            fogTopMslM: 420.0,
            surfaceTemperatureOffsetC: -1.0,
            freezingLevelMslM: 1900.0,
            cloudLayers: Array.Empty<CloudLayerSpec>(),
            precipitationKind: null,
            precipitationIntensity: 0.0,
            thunderstormActivity: 0.0,
            weight: 1.2);

        return new WeatherPreset(
            name: "europe-autumn-front",
            surfaceWindSpeedMs: 5.5,
            surfaceWindDirectionDeg: 235.0,
            shearExponent: 0.142857,
            gradientHeightM: 320.0,
            surfaceTurbulence: 0.18,
            turbulenceScaleHeightM: 160.0,
            turbulenceFloor: 0.02,
            visibilityKm: 42.0,
            hazeTopM: 2100.0,
            season: "autumn",
            displayName: "Europe Autumn Front",
            summary: "Channel gale, Rhine valley fog, and Alpine snowstorm.",
            surfaceTemperatureOffsetC: 1.0,
            freezingLevelMslM: 2400.0,
            cloudLayers:
            [
                new CloudLayerSpec(1500.0, 2600.0, 0.35, isStormCell: false),
            ],
            precipitationKind: null,
            precipitationIntensity: 0.0,
            thunderstormActivity: 0.0,
            regions: new[] { channelFront, alpineSnow, rhineFog });
    }

    [Fact]
    public void WeatherMapMessage_HasUniqueTypeIdAndRoundTripsMultiRegionPreset()
    {
        // Ensure zero packet ID collision across NetProtocol (1..14), GlobeNetProtocol (15..17),
        // and DestructionNetProtocol (18..24).
        Assert.Equal(11, NetProtocol.TypeWeather);
        Assert.Equal(25, NetProtocol.TypeWeatherMap);
        Assert.True(NetProtocol.TypeWeatherMap > DestructionNetProtocol.TypeStructCompat);
        Assert.True(NetProtocol.TypeWeatherMap > GlobeNetProtocol.TypeWelcome);

        WeatherPreset original = BuildMultiRegionEuropeanPreset();
        const ulong seed = 0xCAFEBABE12345678UL;

        byte[] wire = NetProtocol.EncodeWeatherMap(original, seed);
        Assert.True(NetProtocol.TryDecodeWeatherMap(wire, out NetWeatherMap decoded));

        Assert.Equal(seed, decoded.SessionSeed);
        Assert.Equal(original.Name, decoded.PresetName);
        Assert.Equal(original.DisplayName, decoded.DisplayName);
        Assert.Equal(original.Summary, decoded.Summary);
        Assert.Equal(original.Season, decoded.Season);
        Assert.Equal(original.Regions.Count, decoded.Regions.Length);
        Assert.Equal(original.CloudLayers.Count, decoded.CloudLayers.Length);

        WeatherPreset rebuilt = decoded.ToPreset();
        Assert.Equal(original.Name, rebuilt.Name);
        Assert.Equal(original.DisplayName, rebuilt.DisplayName);
        Assert.Equal(original.Summary, rebuilt.Summary);
        Assert.Equal(original.Season, rebuilt.Season);
        Assert.Equal(original.VisibilityKm!.Value, rebuilt.VisibilityKm!.Value, 0.0);
        Assert.Equal(original.HazeTopM!.Value, rebuilt.HazeTopM!.Value, 0.0);
        Assert.Equal(original.FreezingLevelMslM!.Value, rebuilt.FreezingLevelMslM!.Value, 0.0);
        Assert.Equal(original.Regions.Count, rebuilt.Regions.Count);

        // Client with zero local custom presets samples bit-identical values as the server.
        var emptyClientLibrary = new WeatherLibrary(new[] { WeatherPresetLoader.CreateFallbackCalmPreset() });
        Assert.False(emptyClientLibrary.TryResolve(original.Name, out _));

        (double Lat, double Lon, double Alt, double Ground, double Time)[] probes =
        {
            (50.1, -1.4, 800.0, 20.0, 12.5),    // English Channel storm core
            (46.4, 9.8, 2500.0, 900.0, 44.0),   // Alpine snowstorm above freezing level
            (46.4, 9.8, 400.0, 200.0, 44.0),    // Alpine valley below freezing level (rain)
            (50.6, 7.2, 150.0, 60.0, 8.0),      // Rhine valley fog
            (48.2, 3.8, 1200.0, 140.0, 19.25),  // Blend zone
            (54.0, 18.0, 3000.0, 10.0, 95.0),   // Outside all cells -> baseline
        };

        foreach ((double lat, double lon, double alt, double ground, double t) in probes)
        {
            WeatherSample srv = original.SampleAt(lat, lon, alt, t, ground);
            WeatherSample cli = rebuilt.SampleAt(lat, lon, alt, t, ground);

            Assert.Equal(BitConverter.DoubleToInt64Bits(srv.WindVelocityEnu.X), BitConverter.DoubleToInt64Bits(cli.WindVelocityEnu.X));
            Assert.Equal(BitConverter.DoubleToInt64Bits(srv.WindVelocityEnu.Y), BitConverter.DoubleToInt64Bits(cli.WindVelocityEnu.Y));
            Assert.Equal(BitConverter.DoubleToInt64Bits(srv.WindVelocityEnu.Z), BitConverter.DoubleToInt64Bits(cli.WindVelocityEnu.Z));
            Assert.Equal(BitConverter.DoubleToInt64Bits(srv.TurbulenceIntensity), BitConverter.DoubleToInt64Bits(cli.TurbulenceIntensity));
            Assert.Equal(BitConverter.DoubleToInt64Bits(srv.VisibilityKm!.Value), BitConverter.DoubleToInt64Bits(cli.VisibilityKm!.Value));
            Assert.Equal(BitConverter.DoubleToInt64Bits(srv.FreezingLevelMslM), BitConverter.DoubleToInt64Bits(cli.FreezingLevelMslM));
            Assert.Equal(BitConverter.DoubleToInt64Bits(srv.TotalCloudCoverage), BitConverter.DoubleToInt64Bits(cli.TotalCloudCoverage));
            Assert.Equal(srv.PrecipitationKind, cli.PrecipitationKind);
            Assert.Equal(BitConverter.DoubleToInt64Bits(srv.PrecipitationIntensity), BitConverter.DoubleToInt64Bits(cli.PrecipitationIntensity));
            Assert.Equal(BitConverter.DoubleToInt64Bits(srv.ThunderstormActivity), BitConverter.DoubleToInt64Bits(cli.ThunderstormActivity));
            Assert.Equal(BitConverter.DoubleToInt64Bits(srv.LightningIntensity), BitConverter.DoubleToInt64Bits(cli.LightningIntensity));
            Assert.Equal(srv.HasStormCell, cli.HasStormCell);
            Assert.Equal(srv.ActiveRegionCount, cli.ActiveRegionCount);
        }
    }

    [Fact]
    public void WeatherMapMessage_SupportsMax64RegionsAndNullFields()
    {
        var regions = new WeatherRegion[RegionalWeatherMap.MaxRegions];
        for (int i = 0; i < regions.Length; i++)
        {
            regions[i] = new WeatherRegion(
                name: $"cell-{i:D2}",
                latDeg: 38.0 + (i % 16) * 1.1,
                lonDeg: -6.0 + (i / 16) * 6.5,
                innerRadiusKm: 40.0,
                outerRadiusKm: 140.0,
                surfaceWindSpeedMs: 4.0 + i * 0.2,
                surfaceWindDirectionDeg: (i * 17.0) % 360.0);
        }

        var preset = new WeatherPreset(
            name: "europe-64-cells",
            surfaceWindSpeedMs: 0.0,
            surfaceWindDirectionDeg: 0.0,
            shearExponent: 0.142857,
            gradientHeightM: 250.0,
            surfaceTurbulence: 0.0,
            turbulenceScaleHeightM: 120.0,
            turbulenceFloor: 0.0,
            visibilityKm: null,
            hazeTopM: null,
            season: null,
            displayName: null,
            summary: null,
            regions: regions);

        byte[] wire = NetProtocol.EncodeWeatherMap(preset, 0x0102030405060708UL);
        Assert.True(NetProtocol.TryDecodeWeatherMap(wire, out NetWeatherMap decoded));

        WeatherPreset rebuilt = decoded.ToPreset();
        Assert.Equal(RegionalWeatherMap.MaxRegions, rebuilt.Regions.Count);
        Assert.Null(rebuilt.VisibilityKm);
        Assert.Null(rebuilt.HazeTopM);
        Assert.Null(rebuilt.Season);
        Assert.Null(rebuilt.Summary);
        Assert.Equal(preset.SampleAt(44.6, 7.0, 900.0, 5.0), rebuilt.SampleAt(44.6, 7.0, 900.0, 5.0));
    }

    [Fact]
    public void WeatherMapMessage_RejectsTruncatedPaddedAndMalformedPacketsSafely()
    {
        WeatherPreset preset = BuildMultiRegionEuropeanPreset();
        byte[] valid = NetProtocol.EncodeWeatherMap(preset, 42UL);

        Assert.False(NetProtocol.TryDecodeWeatherMap(null, out _));
        Assert.False(NetProtocol.TryDecodeWeatherMap(Array.Empty<byte>(), out _));

        // Truncate at multiple byte boundaries.
        for (int len = 1; len < valid.Length; len += System.Math.Max(1, valid.Length / 17))
        {
            byte[] truncated = valid[..len];
            Assert.False(NetProtocol.TryDecodeWeatherMap(truncated, out _));
        }

        // Trailing garbage byte must be rejected.
        byte[] padded = new byte[valid.Length + 1];
        Array.Copy(valid, padded, valid.Length);
        Assert.False(NetProtocol.TryDecodeWeatherMap(padded, out _));

        // Wrong message type or wire version must be rejected.
        byte[] wrongType = (byte[])valid.Clone();
        wrongType[0] = NetProtocol.TypeWeather;
        Assert.False(NetProtocol.TryDecodeWeatherMap(wrongType, out _));

        byte[] wrongVersion = (byte[])valid.Clone();
        wrongVersion[1] = 99;
        Assert.False(NetProtocol.TryDecodeWeatherMap(wrongVersion, out _));

        // Legacy TypeWeather=11 stays compatible alongside TypeWeatherMap.
        byte[] legacy = NetProtocol.EncodeWeather(preset, 42UL);
        Assert.True(NetProtocol.TryDecodeWeather(legacy, out NetWeather legacyDecoded));
        Assert.Equal(preset.Name, legacyDecoded.PresetName);
        Assert.Equal(preset.SurfaceWindSpeedMs, legacyDecoded.SurfaceWindSpeedMs, 0.0);
    }

    [Fact]
    public void ExternalFileDiscovery_LoadsValidDropInsAndRejectsMalformedJsonSafely()
    {
        string tempRoot = Path.Combine(Path.GetTempPath(), $"iron-skies-p2-weather-{Guid.NewGuid():N}");
        string builtInRoot = Path.Combine(tempRoot, "built-in");
        string builtInPresets = Path.Combine(builtInRoot, "presets");
        string exeWeather = Path.Combine(tempRoot, "exe-weather");
        string userWeather = Path.Combine(tempRoot, "user-weather");
        Directory.CreateDirectory(builtInPresets);
        Directory.CreateDirectory(exeWeather);
        Directory.CreateDirectory(userWeather);

        try
        {
            string manifestPath = Path.Combine(builtInRoot, "presets.json");
            File.WriteAllText(manifestPath, File.ReadAllText(Path.Combine(
                AppContext.BaseDirectory, "weather", "presets.json")));

            File.WriteAllText(Path.Combine(builtInPresets, "channel.json"), """
            {
              "name": "channel-dropin",
              "displayName": "Channel Drop-In",
              "summary": "Built-in presets/*.json discovery check.",
              "surfaceWindSpeedMs": 10.0,
              "surfaceWindDirectionDeg": 250.0,
              "visibilityKm": 18.0,
              "regions": [
                {
                  "name": "channel-core",
                  "latDeg": 50.0,
                  "lonDeg": -1.0,
                  "innerRadiusKm": 90.0,
                  "outerRadiusKm": 260.0,
                  "surfaceWindSpeedMs": 16.0,
                  "precipitationKind": "rain",
                  "precipitationIntensity": 0.65
                }
              ]
            }
            """);

            File.WriteAllText(Path.Combine(userWeather, "creator-custom.json"), """
            {
              "name": "creator-nordic-snow",
              "displayName": "Creator Nordic Snow",
              "season": "winter",
              "surfaceWindSpeedMs": 8.0,
              "surfaceWindDirectionDeg": 30.0,
              "visibilityKm": 9.0,
              "surfaceTemperatureOffsetC": -15.0,
              "precipitationKind": "auto",
              "precipitationIntensity": 0.7
            }
            """);

            File.WriteAllText(Path.Combine(userWeather, "broken.json"), "{ invalid json !!");

            var sources = new List<WeatherPresetSource>
            {
                WeatherPresetSource.FromFile(manifestPath, allowOverride: true),
                WeatherPresetSource.FromDirectory(builtInPresets, allowOverride: true),
            };
            WeatherPresetHelper.AppendExternalDirectories(
                sources,
                new[] { exeWeather, userWeather, userWeather + Path.DirectorySeparatorChar });

            // Duplicate userWeather directory was deduplicated (2 built-ins + exeWeather + userWeather = 4).
            Assert.Equal(4, sources.Count);

            WeatherLoadResult result = WeatherPresetLoader.EnsureFallbackPreset(
                WeatherPresetLoader.LoadFromSources(sources));

            Assert.True(result.HasErrors);
            Assert.Single(result.Diagnostics);
            Assert.True(result.Library.TryResolve("calm", out _));
            Assert.True(result.Library.TryResolve("channel-dropin", out WeatherPreset channel));
            Assert.True(result.Library.TryResolve("creator-nordic-snow", out WeatherPreset nordic));

            Assert.Equal(PrecipitationKind.Rain, channel.SampleAt(50.0, -1.0, 200.0, 0.0).PrecipitationKind);
            Assert.Equal(PrecipitationKind.Snow, nordic.SampleAt(59.9, 10.7, 300.0, 0.0).PrecipitationKind);

            // Even when presets.json is corrupt alongside a valid custom file, EnsureFallbackPreset keeps 'calm'.
            WeatherLoadResult brokenManifestResult = WeatherPresetLoader.EnsureFallbackPreset(
                WeatherPresetLoader.LoadFromSources(new[]
                {
                    WeatherPresetSource.FromJson("{ bad", "broken-manifest.json"),
                    WeatherPresetSource.FromDirectory(userWeather),
                }));
            Assert.True(brokenManifestResult.Library.TryResolve("calm", out _));
            Assert.True(brokenManifestResult.Library.TryResolve("creator-nordic-snow", out _));
        }
        finally
        {
            if (Directory.Exists(tempRoot))
            {
                Directory.Delete(tempRoot, recursive: true);
            }
        }
    }

    [Fact]
    public void WeatherPresetHelper_FormatsSummaryTooltipAndPreservesRegionsOnOverrides()
    {
        WeatherPreset preset = BuildMultiRegionEuropeanPreset();

        string summary = WeatherPresetHelper.FormatSummary(preset);
        Assert.Contains("km/h", summary);
        Assert.Contains("vis", summary);
        Assert.Contains("3 regions", summary);
        Assert.Contains("storms", summary);

        string tooltip = WeatherPresetHelper.FormatTooltip(preset, "user://weather/front.json");
        Assert.Contains("Europe Autumn Front", tooltip);
        Assert.Contains("Channel gale, Rhine valley fog, and Alpine snowstorm.", tooltip);
        Assert.Contains("season: autumn", tooltip);
        Assert.Contains("user://weather/front.json", tooltip);

        WeatherPreset overridden = WeatherPresetHelper.ApplyOverrides(
            preset,
            windSpeedMs: 12.0,
            windDirectionDeg: 180.0,
            turbulence: 0.4,
            visibilityKm: 30.0);

        Assert.Equal(12.0, overridden.SurfaceWindSpeedMs, 0.0);
        Assert.Equal(180.0, overridden.SurfaceWindDirectionDeg, 0.0);
        Assert.Equal(0.4, overridden.SurfaceTurbulence, 0.0);
        Assert.Equal(30.0, overridden.VisibilityKm!.Value, 0.0);
        Assert.Equal(preset.Regions.Count, overridden.Regions.Count);
        Assert.Equal(preset.DisplayName, overridden.DisplayName);
        Assert.Equal(preset.Summary, overridden.Summary);
        Assert.Equal(preset.Season, overridden.Season);
    }

    [Fact]
    public void HostAndClientSimulators_ProduceBitIdenticalTrajectoryAfterWeatherMapSync()
    {
        WeatherPreset serverPreset = BuildMultiRegionEuropeanPreset();
        const ulong sessionSeed = 0x1122334455667788UL;

        byte[] wire = NetProtocol.EncodeWeatherMap(serverPreset, sessionSeed);
        Assert.True(NetProtocol.TryDecodeWeatherMap(wire, out NetWeatherMap clientMap));
        WeatherPreset clientPreset = clientMap.ToPreset();

        ulong aircraftSeed = WeatherSeed.DeriveAircraftSeed(sessionSeed, playerId: 1);
        IronSkies.FlightModel.Aircraft.AircraftDefinition def =
            IronSkies.FlightModel.Aircraft.AircraftDefinition.TrainingAircraft;
        IronSkies.FlightModel.Aircraft.AircraftState initialState =
            IronSkies.FlightModel.Aircraft.AircraftState.CreateAirborne(def, 1200.0, 85.0);

        var serverSim = new IronSkies.FlightModel.Aircraft.AircraftSimulator(
            def, initialState, IronSkies.FlightModel.Aircraft.FlatGround.Instance, aircraftSeed);
        var clientSim = new IronSkies.FlightModel.Aircraft.AircraftSimulator(
            def, initialState, IronSkies.FlightModel.Aircraft.FlatGround.Instance, aircraftSeed);

        var controls = new IronSkies.FlightModel.Aircraft.Controls(Throttle: 0.85, Mixture: 0.9);
        const double dt = 1.0 / 240.0;
        for (int step = 0; step < 120; step++)
        {
            double t = step * dt;
            WeatherSample srvSample = serverPreset.SampleAt(50.1, -1.4, serverSim.State.AltitudeMeters, t, 0.0);
            WeatherSample cliSample = clientPreset.SampleAt(50.1, -1.4, clientSim.State.AltitudeMeters, t, 0.0);

            serverSim.WindVelocityEnu = srvSample.WindVelocityEnu;
            serverSim.TurbulenceIntensity = srvSample.TurbulenceIntensity;
            clientSim.WindVelocityEnu = cliSample.WindVelocityEnu;
            clientSim.TurbulenceIntensity = cliSample.TurbulenceIntensity;

            serverSim.Step(controls, dt);
            clientSim.Step(controls, dt);
        }

        Assert.Equal(
            BitConverter.DoubleToInt64Bits(serverSim.State.Position.X),
            BitConverter.DoubleToInt64Bits(clientSim.State.Position.X));
        Assert.Equal(
            BitConverter.DoubleToInt64Bits(serverSim.State.Position.Y),
            BitConverter.DoubleToInt64Bits(clientSim.State.Position.Y));
        Assert.Equal(
            BitConverter.DoubleToInt64Bits(serverSim.State.Position.Z),
            BitConverter.DoubleToInt64Bits(clientSim.State.Position.Z));
        Assert.Equal(
            BitConverter.DoubleToInt64Bits(serverSim.State.VelocityEnu.X),
            BitConverter.DoubleToInt64Bits(clientSim.State.VelocityEnu.X));
        Assert.Equal(
            BitConverter.DoubleToInt64Bits(serverSim.State.VelocityEnu.Y),
            BitConverter.DoubleToInt64Bits(clientSim.State.VelocityEnu.Y));
        Assert.Equal(
            BitConverter.DoubleToInt64Bits(serverSim.State.VelocityEnu.Z),
            BitConverter.DoubleToInt64Bits(clientSim.State.VelocityEnu.Z));
    }
}
