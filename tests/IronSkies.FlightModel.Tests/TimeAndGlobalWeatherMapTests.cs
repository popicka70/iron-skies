using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;

namespace IronSkies.FlightModel.Tests;

public sealed class TimeAndGlobalWeatherMapTests
{
    [Theory]
    [InlineData(-0.36, 0.0, "UTC")]
    [InlineData(13.40, 1.0, "UTC+1")]
    [InlineData(37.62, 3.0, "UTC+3")]
    [InlineData(103.82, 7.0, "UTC+7")]
    [InlineData(120.98, 8.0, "UTC+8")]
    [InlineData(139.69, 9.0, "UTC+9")]
    [InlineData(144.79, 10.0, "UTC+10")]
    [InlineData(160.05, 11.0, "UTC+11")]
    [InlineData(-177.38, -12.0, "UTC-12")]
    [InlineData(-150.0, -10.0, "UTC-10")]
    public void TimeOfDayModel_LocalTimeOffsetAndFormatting_MatchesLongitude(
        double lonDeg, double expectedOffset, string expectedLabel)
    {
        double offset = TimeOfDayModel.LocalTimeOffsetHours(lonDeg);
        Assert.Equal(expectedOffset, offset, 6);
        Assert.Equal(expectedLabel, TimeOfDayModel.FormatUtcOffset(offset));

        double local = TimeOfDayModel.UtcToLocalHours(23.0, offset);
        double backUtc = TimeOfDayModel.LocalToUtcHours(local, offset);
        Assert.Equal(23.0, backUtc, 6);
    }

    [Fact]
    public void TimeOfDayModel_FormatDualTime_RespectsPrimaryMode()
    {
        string localPrimary = TimeOfDayModel.FormatDualTime(23.5, 103.82, TimeReferenceMode.Local);
        string utcPrimary = TimeOfDayModel.FormatDualTime(23.5, 103.82, TimeReferenceMode.Utc);
        Assert.Equal("06:30 Local (UTC+7) · 23:30 UTC", localPrimary);
        Assert.Equal("23:30 UTC · 06:30 Local (UTC+7)", utcPrimary);
    }

    [Theory]
    [InlineData(49.27, -0.36, 172)]    // Normandy June
    [InlineData(49.27, -0.36, 355)]    // Normandy December
    [InlineData(1.35, 103.82, 172)]    // Singapore equator
    [InlineData(-9.43, 160.05, 220)]   // Guadalcanal Southern Hemisphere
    [InlineData(21.35, -157.95, 341)]  // Pearl Harbor December
    public void TimeOfDayModel_SolarPresets_AlignDawnDuskAndMiddayWithSun(
        double latDeg, double lonDeg, int dayOfYear)
    {
        double dawnUtc = TimeOfDayModel.ResolvePresetUtcHours("dawn", latDeg, lonDeg, dayOfYear);
        double duskUtc = TimeOfDayModel.ResolvePresetUtcHours("dusk", latDeg, lonDeg, dayOfYear);
        double middayUtc = TimeOfDayModel.ResolvePresetUtcHours("midday", latDeg, lonDeg, dayOfYear);
        double nightUtc = TimeOfDayModel.ResolvePresetUtcHours("night", latDeg, lonDeg, dayOfYear);

        double dawnEl = CelestialEphemeris.Evaluate(dawnUtc, latDeg, lonDeg, dayOfYear).SolarElevationDeg;
        double duskEl = CelestialEphemeris.Evaluate(duskUtc, latDeg, lonDeg, dayOfYear).SolarElevationDeg;
        double middayEl = CelestialEphemeris.Evaluate(middayUtc, latDeg, lonDeg, dayOfYear).SolarElevationDeg;
        double nightEl = CelestialEphemeris.Evaluate(nightUtc, latDeg, lonDeg, dayOfYear).SolarElevationDeg;

        Assert.InRange(dawnEl, -9.0, 6.0);
        Assert.InRange(duskEl, -9.0, 6.0);
        Assert.True(middayEl > 15.0, $"midday elevation {middayEl:F1}° too low");
        Assert.True(nightEl < -10.0, $"night elevation {nightEl:F1}° too high");

        double dawnLocal = TimeOfDayModel.ResolvePresetLocalHours("dawn", latDeg, lonDeg, dayOfYear);
        Assert.Equal(1, TimeOfDayModel.FindLocalPresetIndex(dawnLocal, latDeg, lonDeg, dayOfYear));
    }

    [Fact]
    public void WeatherMapViewport_CentersOnSpawnAndWrapsAntimeridian()
    {
        Assert.True(WeatherMapViewport.ForSpawn(49.27, -0.36).IsEurope);

        (double Lat, double Lon)[] places =
        {
            (1.35, 103.82),    // Singapore
            (14.59, 120.98),   // Manila
            (-9.43, 160.05),   // Guadalcanal
            (21.35, -157.95),  // Pearl Harbor
            (28.21, -177.38),  // Midway (Antimeridian!)
        };

        foreach ((double lat, double lon) in places)
        {
            WeatherMapViewport vp = WeatherMapViewport.ForSpawn(lat, lon);
            Assert.False(vp.IsEurope);
            Assert.True(vp.Contains(lat, lon));

            (double u, double v) = WeatherMapPreviewModel.Project(in vp, lat, lon);
            Assert.InRange(u, 0.45, 0.55);
            Assert.InRange(v, 0.40, 0.60);

            (double backLat, double backLon) = WeatherMapPreviewModel.Unproject(in vp, u, v);
            Assert.Equal(lat, backLat, 6);
            Assert.True(System.Math.Abs(WeatherMapPreviewModel.WrapLonDeg(backLon - lon)) < 1e-6);
        }

        // Antimeridian continuity test at Midway: +179°E sits west (u < 0.5) of -177.38°W.
        WeatherMapViewport midway = WeatherMapViewport.ForSpawn(28.21, -177.38);
        (double uEast179, _) = WeatherMapPreviewModel.Project(in midway, 28.21, 179.0);
        Assert.InRange(uEast179, 0.0, 0.5);
    }

    [Fact]
    public void GlobalCoastlines_CoverEuropeAndPacificBattlefields()
    {
        Assert.True(WeatherMapPreviewModel.GlobalCoastlines.Length >= 100);
        Assert.Equal(8, WeatherMapPreviewModel.Coastlines.Length);

        bool nearSingapore = false, nearOahu = false, nearGuadalcanal = false;
        foreach (WeatherMapPolyline poly in WeatherMapPreviewModel.GlobalCoastlines)
        {
            for (int i = 0; i < poly.LatLonPairs.Length; i += 2)
            {
                double lat = poly.LatLonPairs[i];
                double lon = poly.LatLonPairs[i + 1];
                if (System.Math.Abs(lat - 1.35) < 0.5 && System.Math.Abs(lon - 103.82) < 0.5) nearSingapore = true;
                if (System.Math.Abs(lat - 21.45) < 0.6 && System.Math.Abs(lon + 158.0) < 0.6) nearOahu = true;
                if (System.Math.Abs(lat + 9.6) < 0.8 && System.Math.Abs(lon - 160.0) < 1.0) nearGuadalcanal = true;
            }
        }

        Assert.True(nearSingapore, "Expected Singapore coastline in GlobalCoastlines");
        Assert.True(nearOahu, "Expected Oahu coastline in GlobalCoastlines");
        Assert.True(nearGuadalcanal, "Expected Guadalcanal coastline in GlobalCoastlines");
    }

    [Fact]
    public void PresetWeatherGenerator_ShiftsEuropeanRegionalPresetToSingaporeSpawn()
    {
        WeatherLibrary lib = ShippedWeather.LoadAll().Library;
        Assert.True(lib.TryResolve("channel-front", out WeatherPreset channel));
        var code = new PresetWeatherCode(channel.Name, 4242, Constant: false);

        WeatherPreset shifted = PresetWeatherGenerator.Generate(channel, code, startUtcHours: 4.0, refLatDeg: 1.35, refLonDeg: 103.82);
        WeatherMapViewport vp = WeatherMapViewport.ForSpawn(1.35, 103.82);
        WeatherMapPreviewData preview = WeatherMapPreviewModel.BuildPreview(shifted, cols: 48, rows: 32, viewport: vp);

        Assert.True(shifted.Regions.Count > 0);
        double avgLat = shifted.Regions.Average(r => r.LatDeg);
        Assert.InRange(avgLat, -10.0, 12.0);
        Assert.True(preview.SynopticMarkers.Length > 0, "Expected shifted synoptic markers inside Singapore viewport");
        Assert.Equal(vp, preview.Viewport);
    }

    [Fact]
    public void WeatherClimate_IncludesPacificStations()
    {
        string path = Path.Combine(ShippedWeather.Root, "climate", "stations.json");
        WeatherClimate climate = WeatherClimate.Parse(File.ReadAllText(path));
        var ids = climate.Stations.Select(s => s.Id).ToHashSet(StringComparer.Ordinal);
        foreach (string expected in new[] { "singapore", "manila", "pearl_harbor", "guam", "midway", "rabaul", "port_moresby", "okinawa" })
        {
            Assert.Contains(expected, ids);
        }

        ClimateNormal sg = climate.At(1.35, 103.82, 7);
        Assert.InRange(sg.SeaLevelTempC, 24.0, 31.0);
    }
}
