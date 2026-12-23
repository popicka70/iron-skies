using System.Text;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Replay;
using IronSkies.Game.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

/// <summary>Weather message version 2 and the vertical profile in wind and temperature (spec 0082 step 11).</summary>
public sealed class WeatherNetProtocolTests
{
    private const ulong Seed = 0x0082_0011_CAFE_F00DUL;

    private static readonly WeatherProfile Inversion = new(
    [
        new WeatherProfileLevel(0.0, 2.35, 90.0, 3.0, 180.0),
        new WeatherProfileLevel(1_000.0, 5.1, 40.0, 14.5, 225.0),
        new WeatherProfileLevel(9_000.0, -44.7, 20.0, 41.0, 280.25),
    ]);

    private static WeatherPreset Detailed()
    {
        CloudLayerSpec[] layers =
        [
            new(812.0, 1_430.0, 0.4375, false,
                new CloudLayerDetail(CloudType.CumulusStreets, 0.85, 60.0, 180.0, 3.25, 212.5)),
            new(5_000.0, 6_100.0, 0.3, false, new CloudLayerDetail(null, null, null, 250.0, null, null)),
            new(1_100.0, 9_800.0, 0.62, true),
        ];
        var region = new WeatherRegion(
            "Údolí", 47.1, 8.2, 60.0, 180.0, 6.0, 320.0, cloudLayers: layers, profile: Inversion);
        return new WeatherPreset(
            "detail", 5.0, 200.0, 0.143, 500.0, 0.2, 200.0, 0.02, cloudLayers: layers, regions: [region],
            month: 11, scope: WeatherPresetScope.Continental, profile: Inversion);
    }

    [Fact]
    public void Layer_detail_and_profile_survive_and_a_second_pass_changes_nothing()
    {
        WeatherPreset preset = Detailed();
        byte[] wire = WeatherNetProtocol.Encode(preset, Seed, 1234.5);
        Assert.True(WeatherNetProtocol.TryDecode(wire, out NetWeatherMap map));
        Assert.Equal(Seed, map.SessionSeed);
        Assert.Equal(1234.5, map.ServerTimeSec);
        Assert.Equal(preset.Month, map.Preset.Month);
        Assert.Equal(preset.Scope, map.Preset.Scope);
        Assert.Equal(preset.CloudLayers, map.Preset.CloudLayers);
        Assert.Equal(preset.Regions[0].CloudLayers, map.Preset.Regions[0].CloudLayers);
        Assert.Equal(Inversion.Levels, map.Preset.Profile!.Levels);
        Assert.Equal(Inversion.Levels, map.Preset.Regions[0].Profile!.Levels);
        Assert.Equal(wire, WeatherNetProtocol.Encode(map.Preset, Seed, 1234.5));
    }

    [Fact]
    public void Uneven_numbers_are_rounded_once()
    {
        var preset = new WeatherPreset("uneven", 5.0, 200.0, 0.143, 500.0, 0.2, 200.0, 0.02,
            cloudLayers: [new(1_000.0 / 3.0, 2_000.0 / 3.0, 1.0 / 3.0, false,
                new CloudLayerDetail(null, 1.0 / 7.0, null, null, 100.0 / 7.0, 100.0 / 3.0))]);
        WeatherPreset once = WeatherNetProtocol.Canonical(preset);
        Assert.Equal(once.CloudLayers, WeatherNetProtocol.Canonical(once).CloudLayers);
        Assert.InRange(once.CloudLayers[0].Coverage, 0.3333, 0.33334);
    }

    [Fact]
    public void Shipped_presets_fit_and_are_already_in_network_numbers()
    {
        foreach (WeatherPreset preset in ShippedWeather.LoadAll().Library.Presets)
        {
            byte[] wire = WeatherNetProtocol.Encode(preset, Seed);
            Assert.InRange(wire.Length, 100, WeatherNetProtocol.MaxMessageBytes);
            Assert.True(WeatherNetProtocol.TryDecode(wire, out NetWeatherMap map));
            Assert.Equal(preset.CloudLayers, map.Preset.CloudLayers);
            for (int i = 0; i < preset.Regions.Count; i++)
            {
                Assert.Equal(preset.Regions[i].CloudLayers, map.Preset.Regions[i].CloudLayers);
            }
        }
    }

    [Fact]
    public void A_map_that_is_too_large_is_refused_with_a_reason()
    {
        var layers = new CloudLayerSpec[WeatherNetProtocol.MaxCloudLayersPerScope];
        for (int i = 0; i < layers.Length; i++)
        {
            layers[i] = new CloudLayerSpec(1_000.0 + i, 2_000.0 + i, 0.2);
        }

        var regions = new WeatherRegion[RegionalWeatherMap.MaxRegions];
        for (int i = 0; i < regions.Length; i++)
        {
            regions[i] = new WeatherRegion($"r{i}", 45.0, i * 0.1, 10.0, 20.0, 1.0, 0.0, cloudLayers: layers);
        }

        var preset = new WeatherPreset("huge", 1, 0, 0.143, 500, 0.0, 200, 0.0, regions: regions);
        ArgumentException error = Assert.Throws<ArgumentException>(() => WeatherNetProtocol.Encode(preset, Seed));
        Assert.Contains("huge", error.Message);
        Assert.Contains("24576", error.Message);
    }

    [Fact]
    public void Another_version_is_recognised_and_damaged_data_never_throws()
    {
        byte[] wire = WeatherNetProtocol.Encode(Detailed(), Seed);
        Assert.False(WeatherNetProtocol.IsOtherVersion(wire, out _));
        byte[] newer = (byte[])wire.Clone();
        newer[1]++;
        Assert.True(WeatherNetProtocol.IsOtherVersion(newer, out byte version));
        Assert.Equal(WeatherNetProtocol.Version + 1, version);
        Assert.False(WeatherNetProtocol.TryDecode(newer, out _));

        for (int length = 0; length < wire.Length; length++)
        {
            Assert.False(WeatherNetProtocol.TryDecode(wire[..length], out _));
        }

        for (int i = 2; i < wire.Length; i++)
        {
            byte[] damaged = (byte[])wire.Clone();
            damaged[i] ^= 0xFF;
            WeatherNetProtocol.TryDecode(damaged, out _);
        }
    }

    [Fact]
    public void Weather_of_a_session_saved_in_version_1_still_loads()
    {
        using var stream = new MemoryStream();
        using var w = new BinaryWriter(stream);
        void Text(string? text)
        {
            byte[] bytes = Encoding.UTF8.GetBytes(text ?? "");
            w.Write(text is null ? ushort.MaxValue : (ushort)bytes.Length);
            w.Write(bytes);
        }

        w.Write(NetProtocol.TypeWeatherMap);
        w.Write((byte)1);
        w.Write(Seed);
        Text("old");
        Text("Old");
        Text(null);
        Text("winter");
        foreach (double v in new[] { 7.0, 250.0, 0.143, 500.0, 0.3, 200.0, 0.05, 20.0, double.NaN, -3.0, double.NaN, 0.4, 0.0 })
        {
            w.Write(v);
        }

        w.Write((byte)255);
        w.Write((ushort)1);
        w.Write(812.25);
        w.Write(1_500.5);
        w.Write(0.123456789);
        w.Write((byte)0);
        w.Write((byte)0);
        w.Flush();

        Assert.True(WeatherNetProtocol.TryDecode(stream.ToArray(), out NetWeatherMap map));
        Assert.Equal("old", map.PresetName);
        Assert.Equal(Seed, map.SessionSeed);
        Assert.Equal(0.123456789, map.Preset.CloudLayers[0].Coverage);
        Assert.Equal(20.0, map.Preset.VisibilityKm);
        Assert.Null(map.Preset.HazeTopM);
        Assert.True(WeatherNetProtocol.IsOtherVersion(stream.ToArray(), out byte version) && version == 1);
    }

    [Fact]
    public void Profile_rules_above_the_gradient_height_and_the_surface_wind_at_the_ground()
    {
        WeatherPreset with = Detailed();
        var without = new WeatherPreset("plain", 5.0, 200.0, 0.143, 500.0, 0.2, 200.0, 0.02);
        const double farLat = 30.0, farLon = -30.0;

        WeatherSample ground = with.SampleAt(farLat, farLon, 10.0, 0.0);
        Assert.InRange((ground.WindVelocityEnu - without.SampleAt(farLat, farLon, 10.0, 0.0).WindVelocityEnu).Length, 0.0, 0.05);

        WeatherSample high = with.SampleAt(farLat, farLon, 9_000.0, 0.0);
        Assert.Equal(41.0, high.WindSpeedMs, 6);
        Assert.Equal(280.25, high.WindDirectionDeg, 6);
        Assert.Equal(273.15 - 44.7, high.TemperatureK, 6);

        // The inversion: 1 km is warmer than the ground.
        Assert.True(with.SampleAt(farLat, farLon, 1_000.0, 0.0).TemperatureK > ground.TemperatureK);
        Assert.Equal(1_000.0 + 8_000.0 * 5.1 / (5.1 + 44.7), high.FreezingLevelMslM, 6);

        // Inside the region too, and without a jump on the way up.
        Vec3 last = with.SampleAt(47.1, 8.2, 10.0, 0.0).WindVelocityEnu;
        for (double h = 20.0; h <= 10_000.0; h += 10.0)
        {
            Vec3 wind = with.SampleAt(47.1, 8.2, h, 0.0).WindVelocityEnu;
            Assert.InRange((wind - last).Length, 0.0, 0.8);
            last = wind;
        }
    }

    [Fact]
    public void A_wind_from_the_command_line_replaces_the_wind_of_the_profile_only()
    {
        WeatherPreset preset = WeatherPresetHelper.ApplyOverrides(Detailed(), 10.0, 90.0, null, null);
        WeatherSample high = preset.SampleAt(30.0, -30.0, 9_000.0, 0.0);
        Assert.Equal(90.0, high.WindDirectionDeg, 1);
        Assert.InRange(high.WindSpeedMs, 10.0, 25.0);
        Assert.Equal(273.15 - 44.7, high.TemperatureK, 6);
    }

    [Fact]
    public void Replay_keeps_preset_seed_and_version_of_the_weather()
    {
        AircraftDefinition definition = AircraftDefinition.TrainingAircraft;
        byte[] weather = WeatherNetProtocol.Encode(Detailed(), Seed);
        var replay = new ReplayData
        {
            AircraftId = definition.Id,
            InitialState = AircraftState.CreateAirborne(definition, 1000, 100),
            Frames = [new Controls(Throttle: 0.5, BrakeLeft: 0.25)],
            Weather = weather,
        };
        byte[] encoded = ReplayCodec.Encode(replay);
        Assert.True(ReplayCodec.TryDecode(encoded, out ReplayData? decoded));
        Assert.Equal(weather, decoded!.Weather);
        Assert.Equal(0.25, decoded.Frames[0].BrakeLeft);
        for (int length = 0; length < encoded.Length; length += 7)
        {
            Assert.False(ReplayCodec.TryDecode(encoded[..length], out _));
        }
    }
}
