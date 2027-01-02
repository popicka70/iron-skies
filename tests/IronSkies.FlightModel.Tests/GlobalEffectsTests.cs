using System;
using System.Reflection;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0193 verification: global biome gating, hemisphere seasons, latitude-driven
/// ocean tropicality, forest/treeline global behavior, Antimeridian (±180°) weather
/// and navigation-chart continuity, Aurora Australis symmetry, zero-alloc hot paths,
/// and pure-double IL compliance for <see cref="GlobalBiomeModel"/>.
/// </summary>
public sealed class GlobalEffectsTests
{
    [Fact]
    public void ResolveSeason_HandlesTropicsAndHemisphereInversion()
    {
        // Tropics stay evergreen summer year-round.
        foreach (double lat in new[] { -23.5, -9.43, 0.0, 12.0, 23.5 })
        {
            foreach (int doy in new[] { 1, 75, 172, 288, 355 })
            {
                Assert.Equal(ForestSeason.Summer, GlobalBiomeModel.ResolveSeason(lat, doy));
            }
        }

        // Northern Hemisphere temperate (London 51.5 N).
        Assert.Equal(ForestSeason.Winter, GlobalBiomeModel.ResolveSeason(51.5, 15));
        Assert.Equal(ForestSeason.Summer, GlobalBiomeModel.ResolveSeason(51.5, 172));
        Assert.Equal(ForestSeason.Autumn, GlobalBiomeModel.ResolveSeason(51.5, 288));
        Assert.Equal(ForestSeason.Winter, GlobalBiomeModel.ResolveSeason(51.5, 355));

        // Southern Hemisphere temperate (-40 S, inverted +182.625 days).
        Assert.Equal(ForestSeason.Summer, GlobalBiomeModel.ResolveSeason(-40.0, 15));
        Assert.Equal(ForestSeason.Winter, GlobalBiomeModel.ResolveSeason(-40.0, 172));
        Assert.Equal(ForestSeason.Summer, GlobalBiomeModel.ResolveSeason(-40.0, 288));
        Assert.Equal(ForestSeason.Autumn, GlobalBiomeModel.ResolveSeason(-40.0, 105));
        Assert.Equal(ForestSeason.Summer, GlobalBiomeModel.ResolveSeason(-40.0, 355));
    }

    [Fact]
    public void TropicalSeaFactor_SmoothsBetween18And28Degrees()
    {
        Assert.Equal(1.0, GlobalBiomeModel.TropicalSeaFactor(0.0), 12);
        Assert.Equal(1.0, GlobalBiomeModel.TropicalSeaFactor(-9.43), 12);
        Assert.Equal(1.0, GlobalBiomeModel.TropicalSeaFactor(18.0), 12);
        Assert.Equal(1.0, GlobalBiomeModel.TropicalSeaFactor(-18.0), 12);

        Assert.Equal(0.5, GlobalBiomeModel.TropicalSeaFactor(23.0), 12);
        Assert.Equal(0.5, GlobalBiomeModel.TropicalSeaFactor(-23.0), 12);

        Assert.Equal(0.0, GlobalBiomeModel.TropicalSeaFactor(28.0), 12);
        Assert.Equal(0.0, GlobalBiomeModel.TropicalSeaFactor(-28.0), 12);
        Assert.Equal(0.0, GlobalBiomeModel.TropicalSeaFactor(51.5), 12);
        Assert.Equal(0.0, GlobalBiomeModel.TropicalSeaFactor(-45.0), 12);
    }

    [Fact]
    public void ClimateBands_GateByLongitudeAndLatitude_PreventingCrossContinentBleed()
    {
        // Normandy bocage & European field zone stay exact in Europe.
        Assert.Equal(1.0, GlobalBiomeModel.NormandyBocageFactor(-0.5, 49.0), 12);
        Assert.Equal(1.0, GlobalBiomeModel.NormandyBocageFactor(359.5, 49.0), 12);
        Assert.Equal(1.0, GlobalBiomeModel.EuropeanFieldZoneFactor(-0.5, 49.0), 12);
        Assert.Equal(1.0, GlobalBiomeModel.EuropeanFieldZoneFactor(21.0, 52.2), 12);
        Assert.Equal(1.0, GlobalBiomeModel.EuropeanFieldZoneFactor(10.0, 65.0), 12);

        // No Normandy bocage or European field grids in Mongolia, Canada, Japan, China, USA, Australia.
        Assert.Equal(0.0, GlobalBiomeModel.NormandyBocageFactor(105.0, 49.0), 12);
        Assert.Equal(0.0, GlobalBiomeModel.NormandyBocageFactor(-100.0, 49.0), 12);
        Assert.Equal(0.0, GlobalBiomeModel.EuropeanFieldZoneFactor(105.0, 46.0), 12);
        Assert.Equal(0.0, GlobalBiomeModel.EuropeanFieldZoneFactor(-100.0, 50.0), 12);
        Assert.Equal(0.0, GlobalBiomeModel.EuropeanFieldZoneFactor(140.0, 43.0), 12);
        Assert.Equal(0.0, GlobalBiomeModel.EuropeanFieldZoneFactor(115.0, 38.0), 12);
        Assert.Equal(0.0, GlobalBiomeModel.EuropeanFieldZoneFactor(-95.0, 40.0), 12);
        Assert.Equal(0.0, GlobalBiomeModel.EuropeanFieldZoneFactor(135.0, -30.0), 12);

        // Sahara / North Africa / Arabia stay arid; Japan / Okinawa / Florida / China / Solomons do not.
        Assert.Equal(1.0, GlobalBiomeModel.AridClimateFactor(10.0, 28.0), 12);
        Assert.Equal(1.0, GlobalBiomeModel.AridClimateFactor(31.2, 30.0), 12);
        Assert.Equal(1.0, GlobalBiomeModel.AridClimateFactor(45.0, 24.0), 12);
        Assert.True(GlobalBiomeModel.IsAridGroundClutter(31.2, 30.0));
        Assert.True(GlobalBiomeModel.IsAridGroundClutter(133.0, -25.0)); // Outback
        Assert.True(GlobalBiomeModel.IsAridGroundClutter(15.0, -24.0));  // Namib

        Assert.Equal(0.0, GlobalBiomeModel.AridClimateFactor(127.8, 26.5), 12); // Okinawa
        Assert.Equal(0.0, GlobalBiomeModel.AridClimateFactor(-81.5, 27.5), 12); // Florida
        Assert.Equal(0.0, GlobalBiomeModel.AridClimateFactor(136.0, 34.0), 12); // Japan
        Assert.Equal(0.0, GlobalBiomeModel.AridClimateFactor(115.0, 30.0), 12); // China
        Assert.Equal(0.0, GlobalBiomeModel.AridClimateFactor(160.0, -9.4), 12); // Solomons
        Assert.False(GlobalBiomeModel.IsAridGroundClutter(127.8, 26.5));
        Assert.False(GlobalBiomeModel.IsAridGroundClutter(-81.5, 27.5));
        Assert.False(GlobalBiomeModel.IsAridGroundClutter(136.0, 34.0));
        Assert.False(GlobalBiomeModel.IsAridGroundClutter(115.0, 30.0));
        Assert.False(GlobalBiomeModel.IsAridGroundClutter(160.0, -9.4));

        // Mediterranean basin exact in Europe, 0 outside.
        Assert.Equal(1.0, GlobalBiomeModel.MediterraneanClimateFactor(12.5, 41.9), 12);
        Assert.Equal(1.0, GlobalBiomeModel.MediterraneanClimateFactor(23.7, 38.0), 12);
        Assert.Equal(1.0, GlobalBiomeModel.MediterraneanClimateFactor(-3.7, 40.4), 12);
        Assert.Equal(0.0, GlobalBiomeModel.MediterraneanClimateFactor(139.7, 35.7), 12);
        Assert.Equal(0.0, GlobalBiomeModel.MediterraneanClimateFactor(-81.5, 28.0), 12);
        Assert.Equal(0.0, GlobalBiomeModel.MediterraneanClimateFactor(118.0, 32.0), 12);
        Assert.Equal(0.0, GlobalBiomeModel.MediterraneanClimateFactor(160.0, -9.4), 12);
    }

    [Fact]
    public void ForestAndTreelineModels_HandleGlobalRegionsAndSouthernHemisphere()
    {
        // Preserves existing Europe & Solomons classifications.
        Assert.Equal(ForestRegion.England, ForestSpeciesCatalog.ClassifyRegion(0.75, 51.2, 80.0));
        Assert.Equal(ForestRegion.Normandy, ForestSpeciesCatalog.ClassifyRegion(-0.95, 49.08, 120.0));
        Assert.Equal(ForestRegion.Alps, ForestSpeciesCatalog.ClassifyRegion(11.32, 47.26, 700.0));
        Assert.Equal(ForestRegion.TropicalPacific, ForestSpeciesCatalog.ClassifyRegion(160.05, -9.43, 12.0));

        // Non-European elevated regions no longer masquerade as European Alps.
        Assert.Equal(ForestRegion.TemperatePacific, ForestSpeciesCatalog.ClassifyRegion(138.7, 35.4, 1200.0));
        Assert.Equal(ForestRegion.SouthernTemperate, ForestSpeciesCatalog.ClassifyRegion(170.1, -43.6, 1100.0));

        int jpSp = ForestSpeciesCatalog.ResolveRegionalSpecies(ForestSpeciesCatalog.Beech, 138.7, 35.4, 800.0, 12345u, false);
        int nzSp = ForestSpeciesCatalog.ResolveRegionalSpecies(ForestSpeciesCatalog.Oak, 170.1, -43.6, 600.0, 54321u, false);
        Assert.InRange(jpSp, 0, ForestSpeciesCatalog.ForestSpeciesCount - 1);
        Assert.InRange(nzSp, 0, ForestSpeciesCatalog.ForestSpeciesCount - 1);
        Assert.Equal(ForestSpeciesCatalog.Spruce,
            ForestSpeciesCatalog.ResolveRegionalSpecies(ForestSpeciesCatalog.Spruce, 138.7, 35.4, 800.0, 99u, false));

        // Symmetric treeline fallback across both hemispheres.
        Assert.Equal(2150.0, AlpineTreelineModel.FallbackTimberlineMeters(44.0), 9);
        Assert.Equal(2150.0, AlpineTreelineModel.FallbackTimberlineMeters(-44.0), 9);
        Assert.Equal(600.0, AlpineTreelineModel.FallbackTimberlineMeters(65.0), 9);
        Assert.Equal(600.0, AlpineTreelineModel.FallbackTimberlineMeters(-65.0), 9);
        Assert.Equal(
            AlpineTreelineModel.FallbackTimberlineMeters(54.5),
            AlpineTreelineModel.FallbackTimberlineMeters(-54.5),
            9);

        // Longitude wrapping on AlpineTreelineModel.ResolveProfile.
        Assert.Equal(
            AlpineTreelineModel.ResolveProfile(-179.5, 48.0),
            AlpineTreelineModel.ResolveProfile(180.5, 48.0));
    }

    [Fact]
    public void SynopticAndRegionalWeather_WrapContinuouslyAcrossAntimeridian()
    {
        Assert.Equal(-0.2, SynopticFieldModel.WrapDeltaLonDeg(179.9 - (-179.9)), 9);
        Assert.Equal(0.2, SynopticFieldModel.WrapDeltaLonDeg(-179.9 - 179.9), 9);
        Assert.Equal(-0.2, RegionalWeatherMap.WrapDeltaLonDeg(179.9 - (-179.9)), 9);

        // Baseline pressure has zero jump across ±180°.
        double pEast = SynopticFieldModel.EvaluateAt([], 10.0, 179.99, 0.0).PressureHpa;
        double pWest = SynopticFieldModel.EvaluateAt([], 10.0, -179.99, 0.0).PressureHpa;
        Assert.True(System.Math.Abs(pEast - pWest) < 0.05, $"Baseline pressure jump: {pEast} vs {pWest}");

        // Great-circle distance across Date Line is ~22 km, not ~40,000 km.
        double distKm = RegionalWeatherMap.GreatCircleDistanceKm(0.0, 179.9, 0.0, -179.9);
        Assert.InRange(distKm, 21.0, 23.5);

        // Rotating cyclone centered at 179.9° E stays continuous on both sides of ±180°.
        var regions = new[]
        {
            MakeStormRegion("r1", 32.0, 179.8, 0.9, 16.0, 0.8),
            MakeStormRegion("r2", 33.0, -179.9, 0.8, 14.0, 0.7),
            MakeStormRegion("r3", 31.2, 179.5, 0.7, 13.0, 0.6),
            MakeStormRegion("r4", 32.5, -179.5, 0.75, 12.0, 0.5),
            MakeStormRegion("r5", 29.0, 170.0, 0.0, 4.0, 0.0),
        };
        var map = new RegionalWeatherMap(
            surfaceWindSpeedMs: 5.0,
            surfaceWindDirectionDeg: 250.0,
            shearExponent: 0.14,
            gradientHeightM: 600.0,
            surfaceTurbulence: 0.1,
            turbulenceScaleHeightM: 1000.0,
            turbulenceFloor: 0.02,
            regions: regions);

        Assert.NotEmpty(map.SynopticSystems);
        double pA = map.SamplePressureHpa(32.0, 179.99, 0.0);
        double pB = map.SamplePressureHpa(32.0, -179.99, 0.0);
        Assert.True(System.Math.Abs(pA - pB) < 0.2, $"Pressure jump across ±180°: {pA} vs {pB}");

        WeatherSample sA = map.SampleAt(32.0, 179.99, 500.0, 0.0, 0.0);
        WeatherSample sB = map.SampleAt(32.0, -179.99, 500.0, 0.0, 0.0);
        Assert.True(System.Math.Abs(sA.WindSpeedMs - sB.WindSpeedMs) < 0.25);
        Assert.True(System.Math.Abs(sA.TotalCloudCoverage - sB.TotalCloudCoverage) < 0.05);
    }

    [Fact]
    public void NavigationChart_WrapsCleanlyAcrossAntimeridian()
    {
        var vp = new NavigationChartViewportModel();
        vp.UpdatePlayer(0.0, 0.0, 0.0, 179.9, useGlobeGeodetic: true, headingDeg: 90.0, speedMs: 120.0);

        // Projection places -179.8° east of 179.9° (u > 0.5).
        bool inside = vp.ProjectWorldToUv(0.0, 0.0, 0.0, -179.8, 1.0, out double u, out double v, out _);
        Assert.True(inside);
        Assert.True(u > 0.5, $"Expected u > 0.5 east across Date Line, got {u}");
        Assert.InRange(v, 0.49, 0.51);

        // Panning eastward crosses +180° into negative west longitudes.
        vp.PanByNormalizedDelta(-0.4, 0.0, 1.0);
        Assert.InRange(vp.CenterLonDeg, -180.0, -179.0);

        // FitGeoBounds across 178° E .. -178° W centers on the Date Line, not Prime Meridian.
        vp.FitGeoBounds(-2.0, 2.0, 178.0, -178.0, 1.0);
        Assert.True(System.Math.Abs(GlobalBiomeModel.WrapDeltaLonDeg(vp.CenterLonDeg - 180.0)) < 0.1);
        Assert.InRange(vp.LargeHalfExtentMeters, 200_000.0, 350_000.0);

        // Rasterizer wraps sampled & spot-height longitudes into [-180, 180).
        double minLonSeen = double.PositiveInfinity;
        double maxLonSeen = double.NegativeInfinity;
        var ws = new NavigationChartTerrainRasterizer.Workspace(32);
        var req = new NavigationChartTerrainRasterizer.RenderRequest(
            CenterEastM: 0.0,
            CenterNorthM: 0.0,
            CenterLatDeg: 0.0,
            CenterLonDeg: 179.9,
            HalfExtentMeters: 60_000.0,
            UseGlobeGeodetic: true,
            NightFactor: 0.0f,
            ShowRelief: true,
            ShowContours: true,
            ShowForestAndUrban: false);
        NavigationChartTerrainRasterizer.Render(ws, in req, (lat, lon) =>
        {
            Assert.InRange(lon, -180.0, 180.0);
            if (lon < minLonSeen) minLonSeen = lon;
            if (lon > maxLonSeen) maxLonSeen = lon;
            return lon > 0.0 ? 250.0 : 120.0;
        });
        Assert.True(minLonSeen < -179.0 && maxLonSeen > 179.0);
        for (int i = 0; i < ws.SpotHeightCount; i++)
        {
            Assert.InRange(ws.SpotHeights[i].LonDeg, -180.0, 180.0);
        }
    }

    [Fact]
    public void AuroraAustralis_MatchesNorthernOvalSymmetrically()
    {
        // Inactive at mid-latitudes and tropics in both hemispheres.
        Assert.False(AuroraSkyModel.Compute(System.Math.Abs(49.2), -15.0f, 0.0f, 0.2f, 10.0).Active);
        Assert.False(AuroraSkyModel.Compute(System.Math.Abs(-9.4), -15.0f, 0.0f, 0.2f, 10.0).Active);

        // Active symmetrically at ±60° and ±66°.
        var north60 = AuroraSkyModel.Compute(System.Math.Abs(60.0), -15.0f, 0.0f, 0.2f, 10.0);
        var south60 = AuroraSkyModel.Compute(System.Math.Abs(-60.0), -15.0f, 0.0f, 0.2f, 10.0);
        Assert.True(south60.Active);
        Assert.Equal(north60, south60);

        var north66 = AuroraSkyModel.Compute(System.Math.Abs(66.0), -15.0f, 0.0f, 0.0f, 25.0);
        var south66 = AuroraSkyModel.Compute(System.Math.Abs(-66.0), -15.0f, 0.0f, 0.0f, 25.0);
        Assert.True(south66.Active);
        Assert.Equal(north66, south66);
    }

    [Fact]
    public void GlobalBiomeModel_HotPathsAllocateZeroBytes_AndStayPureDouble()
    {
        Type t = typeof(GlobalBiomeModel);
        const BindingFlags Flags = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static | BindingFlags.DeclaredOnly;
        foreach (MethodInfo m in t.GetMethods(Flags))
        {
            Assert.NotEqual(typeof(float), m.ReturnType);
            foreach (ParameterInfo p in m.GetParameters())
            {
                Assert.NotEqual(typeof(float), p.ParameterType);
            }
        }

        double sink = 0.0;
        int sCount = 0;
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 64; i++)
            {
                double lat = -60.0 + i * 2.0;
                double lon = 150.0 + i * 1.5;
                sink += GlobalBiomeModel.TropicalSeaFactor(lat);
                sink += GlobalBiomeModel.NormandyBocageFactor(lon, lat);
                sink += GlobalBiomeModel.AridClimateFactor(lon, lat);
                sink += GlobalBiomeModel.MediterraneanClimateFactor(lon, lat);
                sink += GlobalBiomeModel.EuropeanFieldZoneFactor(lon, lat);
                if (GlobalBiomeModel.IsAridGroundClutter(lon, lat)) sCount++;
                if (GlobalBiomeModel.ResolveSeason(lat, 172) == ForestSeason.Summer) sCount++;
            }
        });
        Assert.Equal(0L, alloc);
        Assert.True(double.IsFinite(sink) && sCount >= 0);

        var ws = new NavigationChartTerrainRasterizer.Workspace(32);
        var req = new NavigationChartTerrainRasterizer.RenderRequest(
            0.0, 0.0, 0.0, 179.9, 50_000.0, true, 0.0f, true, true, false);
        static double FlatSample(double lat, double lon) => 100.0 + lat * 2.0;
        long rasterAlloc = AllocationProbe.MinAllocatedBytes(() =>
            NavigationChartTerrainRasterizer.Render(ws, in req, FlatSample));
        Assert.Equal(0L, rasterAlloc);
    }

    private static WeatherRegion MakeStormRegion(
        string id, double lat, double lon, double precip, double windMs, double storm) =>
        new(
            name: id,
            latDeg: lat,
            lonDeg: lon,
            innerRadiusKm: 180.0,
            outerRadiusKm: 420.0,
            surfaceWindSpeedMs: windMs,
            surfaceWindDirectionDeg: 220.0,
            shearExponent: 0.14,
            gradientHeightM: 600.0,
            surfaceTurbulence: 0.25,
            turbulenceScaleHeightM: 1200.0,
            turbulenceFloor: 0.04,
            cloudLayers:
            [
                new CloudLayerSpec(700.0, 2800.0, 0.85, storm >= 0.4),
                new CloudLayerSpec(3200.0, 6800.0, 0.70, storm >= 0.4),
            ],
            precipitationIntensity: precip,
            thunderstormActivity: storm,
            weight: 1.0);
}
