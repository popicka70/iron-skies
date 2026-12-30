using System;
using System.Collections.Generic;
using System.IO;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class OnlineRadioGuidanceFormatterTests
{
    private static string FindDir(params string[] parts)
    {
        string? dir = AppContext.BaseDirectory;
        while (!string.IsNullOrEmpty(dir))
        {
            string candidate = Path.Combine(new[] { dir }.Concat(parts).ToArray());
            if (Directory.Exists(candidate)) return candidate;
            dir = Path.GetDirectoryName(dir);
        }
        throw new DirectoryNotFoundException($"Could not locate {Path.Combine(parts)}.");
    }

    [Theory]
    [InlineData(0.0, 0.0, 12)]
    [InlineData(355.0, 5.0, 12)]
    [InlineData(10.0, 358.0, 12)]
    [InlineData(0.0, 30.0, 1)]
    [InlineData(0.0, 60.0, 2)]
    [InlineData(0.0, 90.0, 3)]
    [InlineData(90.0, 180.0, 3)]
    [InlineData(0.0, 180.0, 6)]
    [InlineData(0.0, 270.0, 9)]
    [InlineData(120.0, 175.0, 2)]
    [InlineData(120.0, 60.0, 10)]
    public void ComputeRelativeClock_HandlesWrapAroundAndAllQuadrants(double pilotHdg, double targetBrg, int expectedClock)
    {
        Assert.Equal(expectedClock, OnlineRadioGuidanceFormatter.ComputeRelativeClock(pilotHdg, targetBrg));
    }

    [Fact]
    public void AltitudeFormatting_ConvertsAngelsToMetricAndClassifiesRelation()
    {
        Assert.Equal(3000, OnlineRadioGuidanceFormatter.AngelsToRoundedMeters(10));
        Assert.Equal(1500, OnlineRadioGuidanceFormatter.AngelsToRoundedMeters(5));
        Assert.Equal(0, OnlineRadioGuidanceFormatter.AngelsToRoundedMeters(0));

        Assert.Equal(RadioAltitudeRelation.Higher,
            OnlineRadioGuidanceFormatter.ClassifyAltitudeRelation(10, 2000.0, hasLivePilot: true));
        Assert.Equal(RadioAltitudeRelation.Lower,
            OnlineRadioGuidanceFormatter.ClassifyAltitudeRelation(10, 4000.0, hasLivePilot: true));
        Assert.Equal(RadioAltitudeRelation.Level,
            OnlineRadioGuidanceFormatter.ClassifyAltitudeRelation(10, 2900.0, hasLivePilot: true));
        Assert.Equal(RadioAltitudeRelation.Unknown,
            OnlineRadioGuidanceFormatter.ClassifyAltitudeRelation(10, 2000.0, hasLivePilot: false));

        string higher = OnlineRadioGuidanceFormatter.FormatAltitudeToken(10, 2000.0, true,
            (k, a) => k == "online.gci.alt_higher" ? $"{a[0]} m (higher)" : $"{a[0]} m");
        Assert.Equal("3,000 m (higher)", higher);

        string steerLive = OnlineRadioGuidanceFormatter.FormatSteerToken(175, 120.0, true,
            (k, a) => k == "online.gci.steer_clock" ? $"{a[0]}° ({a[1]} o'clock)" : $"{a[0]}°");
        Assert.Equal("175° (2 o'clock)", steerLive);

        string steerReadyRoom = OnlineRadioGuidanceFormatter.FormatSteerToken(175, 120.0, false,
            (k, a) => $"{a[0]}°");
        Assert.Equal("175°", steerReadyRoom);
    }

    [Fact]
    public void TryProjectReportedPoint_ProjectsStaticCoarseZoneAlongVector()
    {
        // From Kursk (51.73, 36.19), bearing 155°, range 85 km -> near Prokhorovka (~51.04, 36.71).
        bool ok = OnlineRadioGuidanceFormatter.TryProjectReportedPoint(
            51.73, 36.19, bearingDeg: 155, rangeKm: 85, out double lat, out double lon);
        Assert.True(ok);
        Assert.InRange(lat, 50.95, 51.15);
        Assert.InRange(lon, 36.60, 36.85);

        Assert.False(OnlineRadioGuidanceFormatter.TryProjectReportedPoint(51.73, 36.19, 155, 0, out _, out _));
        Assert.False(OnlineRadioGuidanceFormatter.TryProjectReportedPoint(double.NaN, 36.19, 155, 50, out _, out _));
    }

    [Fact]
    public void GciDirector_AssignsRaidSectorNearestToEnemyCentroid_NotDetectingRadarSector()
    {
        string opPath = Path.Combine(FindDir("game", "assets", "online_operations"), "kursk-belgorod-1943.json");
        OperationDefinition op = OperationDefinition.Parse(File.ReadAllText(opPath));
        Assert.True(op.Sectors.Length >= 2);

        // Locate Prokhorovka sector and a distant sector in Kursk operation.
        OperationSectorDef prokhorovka = Array.Find(op.Sectors,
            s => s.Name.Contains("Prokhorovka", StringComparison.OrdinalIgnoreCase))
            ?? op.Sectors[0];
        OperationSectorDef otherSector = Array.Find(op.Sectors,
            s => !string.Equals(s.Id, prokhorovka.Id, StringComparison.OrdinalIgnoreCase))
            ?? op.Sectors[op.Sectors.Length - 1];

        string defCoalition = op.Coalitions[0].Id;
        string atkCoalition = op.Coalitions[1].Id;
        var gci = new OnlineGciDirector(op, minBroadcastIntervalSeconds: 5.0, maxBroadcastIntervalSeconds: 10.0);
        // Place defending early-warning radar in the OTHER sector, far from Prokhorovka.
        var radars = new[]
        {
            new AaaRadarSiteState(1001, defCoalition, otherSector.Lat, otherSector.Lon, ElevationM: 220.0, MaxRangeKm: 220.0, Alive: true, otherSector.Id),
        };
        // Place enemy raid directly over Prokhorovka.
        var contacts = new[]
        {
            new GciAircraftContact(201, atkCoalition, prokhorovka.Lat, prokhorovka.Lon, 3000.0, 2800.0, 270.0, 130.0, IsBomber: false),
            new GciAircraftContact(202, atkCoalition, prokhorovka.Lat + 0.01, prokhorovka.Lon + 0.01, 3050.0, 2850.0, 270.0, 130.0, IsBomber: false),
        };

        var broadcasts = new OnlineGciBroadcast[8];
        int emitted = gci.Step(1.0, radars, contacts, broadcasts);

        Assert.True(emitted > 0);
        Assert.Equal(prokhorovka.Id, broadcasts[0].SectorId);
    }

    [Fact]
    public void All29Locales_HaveNavMapLegendAndUnambiguousRadioKeys()
    {
        string localeDir = FindDir("game", "assets", "locale");
        LocalizationCatalog catalog = LocalizationCatalog.LoadFromSources(
            new[] { LocalizationSource.FromDirectory(localeDir) });

        Assert.False(catalog.HasErrors);
        Assert.True(catalog.Count >= 29);

        foreach (LocaleDescriptor locale in catalog.Locales)
        {
            string code = locale.Code;
            // Verify every pictogram has both title & description.
            foreach (NavLegendItem item in NavigationChartLegendCatalog.Items)
            {
                string title = catalog.TranslateForLocale(code, item.TitleKey);
                string desc = catalog.TranslateForLocale(code, item.DescriptionKey);
                Assert.False(string.IsNullOrWhiteSpace(title), $"{code} missing {item.TitleKey}");
                Assert.False(string.IsNullOrWhiteSpace(desc), $"{code} missing {item.DescriptionKey}");
                Assert.NotEqual(item.TitleKey, title);
                Assert.NotEqual(item.DescriptionKey, desc);
            }

            // Verify steer & altitude helper tokens expand cleanly without duplicate degree signs.
            string steer = OnlineRadioGuidanceFormatter.FormatSteerToken(
                175, 120.0, hasLivePilot: true, (k, a) => catalog.FormatForLocale(code, k, a));
            string alt = OnlineRadioGuidanceFormatter.FormatAltitudeToken(
                10, 2000.0, hasLivePilot: true, (k, a) => catalog.FormatForLocale(code, k, a));
            string msg = RadioCommsCatalog.FormatMessage(
                catalog, code, RadioMessageId.GciBanditVector,
                "Flight (4)", steer, "42", alt, "west", "Prokhorovka");

            Assert.Contains("175°", msg);
            Assert.DoesNotContain("°°", msg);
            Assert.Contains("Prokhorovka", msg);
            Assert.Contains("3,000", msg);
            Assert.DoesNotContain("{0}", msg);
            Assert.DoesNotContain("{5}", msg);
        }
    }
}
