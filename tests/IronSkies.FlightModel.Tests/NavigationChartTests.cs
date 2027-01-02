using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class NavigationChartTests
{
    [Fact]
    public void ShippedNavGazetteer_ParsesCleanlyAndCoversKeyWw2Battlefields()
    {
        string path = Path.Combine(AppContext.BaseDirectory, "starts", "nav_gazetteer.json");
        Assert.True(File.Exists(path), $"Missing {path}");
        NavGazetteerRecord[] records = NavGazetteerParser.Parse(File.ReadAllText(path));

        Assert.True(records.Length >= 250, $"Expected rich gazetteer, found {records.Length}");
        var names = new HashSet<string>(records.Select(r => r.Name), StringComparer.OrdinalIgnoreCase);

        // Must include the exact Eastern Front & multi-theatre towns previously missing from the map.
        Assert.Contains("Prokhorovka", names);
        Assert.Contains("Oboyan", names);
        Assert.Contains("Belgorod", names);
        Assert.Contains("Korocha", names);
        Assert.Contains("Voronezh", names);
        Assert.Contains("Poltava", names);
        Assert.Contains("Bayeux", names);
        Assert.Contains("Saint-Lô", names);
        Assert.Contains("Bastogne", names);
        Assert.Contains("St. Vith", names);
        Assert.Contains("El Alamein", names);
        Assert.Contains("Mersa Matruh", names);

        foreach (NavGazetteerRecord r in records)
        {
            Assert.False(string.IsNullOrWhiteSpace(r.Id));
            Assert.False(string.IsNullOrWhiteSpace(r.Name));
            bool inEurope = r.LatDeg is >= 25.0 and <= 72.0 && r.LonDeg is >= -20.0 and <= 50.0;
            bool inSolomons = r.LatDeg is >= -15.0 and <= 0.0 && r.LonDeg is >= 150.0 and <= 168.0;
            bool inPacific = r.LatDeg is >= -14.0 and <= 29.0 && (r.LonDeg >= 99.0 || r.LonDeg <= -153.0);
            Assert.True(inEurope || inSolomons || inPacific, $"Gazetteer entry '{r.Id}' ({r.LatDeg}, {r.LonDeg}) outside supported theatre envelopes.");
            Assert.InRange(r.Priority, (byte)1, (byte)10);
        }
    }

    [Fact]
    public void CatalogDeduplication_KeepsHighestPriorityAndSortsDescending()
    {
        var raw = new[]
        {
            new NavPlaceEntry("Prokhorovka", "Town", NavPlaceKind.Town, 0, 0, 51.03, 36.73, 240, 5),
            new NavPlaceEntry("Prokhorovka", "Sector", NavPlaceKind.OperationSector, 0, 0, 50.98, 36.75, 240, 10),
            new NavPlaceEntry("Belgorod", "City", NavPlaceKind.MajorCity, 0, 0, 50.59, 36.58, 130, 8),
        };

        NavPlaceEntry[] deduped = NavigationChartCatalog.DeduplicateAndSortPlaces(raw);
        Assert.Equal(2, deduped.Length);
        Assert.Equal("Prokhorovka", deduped[0].Name);
        Assert.Equal(NavPlaceKind.OperationSector, deduped[0].Kind);
        Assert.Equal("Belgorod", deduped[1].Name);
    }

    [Fact]
    public void TerrainRasterizer_RendersReliefContoursWaterForestNightAndSpotHeights_WithZeroSteadyStateAllocs()
    {
        var ws = new NavigationChartTerrainRasterizer.Workspace(128);
        static double MountainHill(double e, double n)
        {
            // Sea in western strip (e < -20 km), mountain peak around (+15 km, +12 km) at 1,150 m.
            if (e < -20_000.0) return -5.0;
            double dx = (e - 15_000.0) / 14_000.0;
            double dy = (n - 12_000.0) / 14_000.0;
            double peak = 1150.0 * System.Math.Exp(-(dx * dx + dy * dy));
            double ridge = 260.0 * System.Math.Exp(-((e + 5_000.0) * (e + 5_000.0)) / (18_000.0 * 18_000.0));
            return 80.0 + peak + ridge;
        }

        static byte MaskSampler(double e, double n)
        {
            bool sea = e < -20_000.0;
            int forest = (!sea && e > -10_000.0 && n < 0.0) ? 5 : 0;
            int urban = (!sea && System.Math.Abs(e) < 3_000.0 && System.Math.Abs(n) < 3_000.0) ? 2 : 0;
            return NavTerrainMaskBits.Pack(sea, false, forest, urban);
        }

        var dayReq = new NavigationChartTerrainRasterizer.RenderRequest(
            CenterEastM: 0.0, CenterNorthM: 0.0, CenterLatDeg: 50.0, CenterLonDeg: 10.0,
            HalfExtentMeters: 40_000.0, UseGlobeGeodetic: false,
            NightFactor: 0.0f, ShowRelief: true, ShowContours: true, ShowForestAndUrban: true);

        NavigationChartTerrainRasterizer.Render(ws, in dayReq, MountainHill, MaskSampler);

        Assert.True(ws.MaxElevationM > 1100.0);
        Assert.True(ws.MinElevationM < 0.0);
        Assert.Equal(100.0, ws.MinorContourIntervalM);
        Assert.Equal(500.0, ws.MajorContourIntervalM);
        Assert.True(ws.SpotHeightCount >= 1, "Expected mountain peak spot height to be detected.");
        Assert.Contains(ws.SpotHeights.Take(ws.SpotHeightCount), s => s.ElevationMeters >= 1000);

        // Sea pixel (left edge) should be cooler/bluer than land parchment pixel (center-right).
        int seaOff = (64 * 128 + 4) * 4;
        int landOff = (64 * 128 + 90) * 4;
        Assert.True(ws.RgbaBytes[seaOff + 2] > ws.RgbaBytes[seaOff], "Sea should be blue-dominant in day palette.");
        Assert.True(ws.RgbaBytes[landOff] > ws.RgbaBytes[landOff + 2], "Parchment land should be warm in day palette.");

        // Night mode must suppress luminance and shift to dark red-cockpit vision.
        var nightReq = dayReq with { NightFactor = 1.0f };
        NavigationChartTerrainRasterizer.Render(ws, in nightReq, MountainHill, MaskSampler);
        int nightLandOff = (64 * 128 + 90) * 4;
        Assert.True(ws.RgbaBytes[nightLandOff] < 75, "Night chart must be low-glare.");
        Assert.True(ws.RgbaBytes[nightLandOff] >= ws.RgbaBytes[nightLandOff + 2], "Night land must stay red-shifted.");

        // Steady-state re-renders allocate strictly 0 bytes.
        Func<double, double, double> hDelegate = MountainHill;
        Func<double, double, byte> mDelegate = MaskSampler;
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 4; i++)
            {
                NavigationChartTerrainRasterizer.Render(ws, in dayReq, hDelegate, mDelegate);
            }
        });
        Assert.Equal(0L, alloc);
    }

    [Fact]
    public void ViewportModel_SupportsDualSizesPanCursorZoomRulerEdgePointerAndZeroAlloc()
    {
        var vp = new NavigationChartViewportModel();
        Assert.Equal(NavMapDisplayMode.Hidden, vp.DisplayMode);

        vp.ToggleCompact();
        Assert.Equal(NavMapDisplayMode.Compact, vp.DisplayMode);
        vp.ToggleExpandCompact();
        Assert.Equal(NavMapDisplayMode.Large, vp.DisplayMode);
        Assert.True(vp.FollowOwnship);

        // Player at Belgorod heading due North (000°) at 100 m/s.
        vp.UpdatePlayer(0, 0, 50.60, 36.58, useGlobeGeodetic: true, headingDeg: 0.0, speedMs: 100.0);
        Assert.Equal(50.60, vp.CenterLatDeg, 6);

        // Pan east/north unlocks ownship follow.
        vp.PanByNormalizedDelta(-0.15, 0.10, aspect: 1.5);
        Assert.False(vp.FollowOwnship);
        Assert.True(vp.CenterLonDeg > 36.58);
        Assert.True(vp.CenterLatDeg > 50.60);

        // Cursor-anchored zoom keeps the world coordinate under the cursor stable.
        vp.ScreenToWorld(0.70, 0.30, 1.5, out _, out _, out double latBefore, out double lonBefore);
        vp.ZoomByFactor(0.75, anchorU: 0.70, anchorV: 0.30, aspect: 1.5);
        vp.ScreenToWorld(0.70, 0.30, 1.5, out _, out _, out double latAfter, out double lonAfter);
        Assert.InRange(System.Math.Abs(latAfter - latBefore), 0.0, 0.002);
        Assert.InRange(System.Math.Abs(lonAfter - lonBefore), 0.0, 0.004);

        // Recenter snaps back to ownship.
        vp.RecenterOnOwnship();
        Assert.True(vp.FollowOwnship);
        Assert.Equal(50.60, vp.CenterLatDeg, 6);

        // Clock position math: heading 090° (East), target due South (180°) -> 3 o'clock.
        Assert.Equal(3, NavigationChartViewportModel.ComputeRelativeClock(90.0, 180.0));
        Assert.Equal(9, NavigationChartViewportModel.ComputeRelativeClock(90.0, 0.0));
        Assert.Equal(12, NavigationChartViewportModel.ComputeRelativeClock(355.0, 5.0));
        Assert.Equal(6, NavigationChartViewportModel.ComputeRelativeClock(45.0, 225.0));

        // Ruler 2-click measurement computes valid distance, bearing, reciprocal & ETE.
        vp.RulerModeActive = true;
        vp.ClickRulerPoint(0.5, 0.5, 1.0);
        vp.ClickRulerPoint(0.5, 0.25, 1.0);
        NavRulerMeasurement ruler = vp.EvaluateRuler(0.5, 0.25, 1.0, hasHover: true);
        Assert.True(ruler.Active && ruler.HasAnchorB);
        Assert.True(ruler.DistanceKm > 10.0);
        Assert.True(ruler.BearingDeg < 5.0 || ruler.BearingDeg > 355.0);
        Assert.InRange(ruler.ReciprocalDeg, 175.0, 185.0);
        Assert.True(ruler.EteSeconds > 100.0);

        // Off-screen pointer activates for distant target when zoomed in.
        vp.SetDisplayMode(NavMapDisplayMode.Compact);
        vp.SetZoomHalfExtent(25_000.0, forLarge: false);
        Assert.True(vp.TryComputeOffscreenPointer(0, 0, 51.04, 36.73, aspect: 1.0, out NavOffscreenPointer edge));
        Assert.True(edge.DistanceKm > 40.0);
        Assert.InRange(edge.EdgeU, 0.04, 0.96);
        Assert.InRange(edge.EdgeV, 0.04, 0.96);

        // Steady-state frame updates allocate strictly 0 bytes.
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 200; i++)
            {
                vp.UpdatePlayer(i * 5.0, i * 10.0, 50.60 + i * 0.0001, 36.58, true, (i * 2) % 360, 105.0);
                _ = vp.EvaluateCursor(0.6, 0.4, 1.0, 210.0);
                _ = vp.EvaluateRuler(0.6, 0.4, 1.0, true);
                _ = vp.TryComputeOffscreenPointer(0, 0, 51.04, 36.73, 1.0, out _);
            }
        });
        Assert.Equal(0L, alloc);
    }

    [Fact]
    public void LegendCatalog_CoversEveryPictogramKindWithUniqueKeys()
    {
        var allKinds = Enum.GetValues<NavPictogramKind>();
        Assert.Equal(allKinds.Length, NavigationChartLegendCatalog.Items.Count);
        var titles = new HashSet<string>(StringComparer.Ordinal);
        var descs = new HashSet<string>(StringComparer.Ordinal);
        foreach (NavPictogramKind kind in allKinds)
        {
            NavLegendItem item = NavigationChartLegendCatalog.Get(kind);
            Assert.Equal(kind, item.Kind);
            Assert.True(titles.Add(item.TitleKey), $"Duplicate title key {item.TitleKey}");
            Assert.True(descs.Add(item.DescriptionKey), $"Duplicate desc key {item.DescriptionKey}");
        }
    }
}
