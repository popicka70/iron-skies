using System;
using System.IO;
using IronSkies.FlightModel.World;
using IronSkies.Game;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public class KneeboardMapTests
{
    [Fact]
    public void ZoomScales_HaveExpectedExtentsRingsAndNavigationBounds()
    {
        var model = new KneeboardMapModel();
        Assert.Equal(KneeboardZoomScale.Sector, model.ZoomScale);

        model.SetZoom(KneeboardZoomScale.Approach);
        Assert.Equal(15_000.0, model.ActiveZoom.HalfExtentMeters);
        Assert.Equal(5.0, model.ActiveZoom.InnerRingKm);
        Assert.Equal(10.0, model.ActiveZoom.OuterRingKm);
        Assert.Equal(5.0 / 30.0, model.InnerRingRadiusUv, 9);
        Assert.Equal(10.0 / 30.0, model.OuterRingRadiusUv, 9);
        Assert.False(model.ZoomIn());

        Assert.True(model.ZoomOut());
        Assert.Equal(KneeboardZoomScale.Sector, model.ZoomScale);
        Assert.Equal(60_000.0, model.ActiveZoom.HalfExtentMeters);
        Assert.Equal(20.0, model.ActiveZoom.InnerRingKm);
        Assert.Equal(40.0, model.ActiveZoom.OuterRingKm);

        Assert.True(model.ZoomOut());
        Assert.Equal(KneeboardZoomScale.Continental, model.ZoomScale);
        Assert.Equal(250_000.0, model.ActiveZoom.HalfExtentMeters);
        Assert.Equal(80.0, model.ActiveZoom.InnerRingKm);
        Assert.Equal(160.0, model.ActiveZoom.OuterRingKm);
        Assert.False(model.ZoomOut());

        model.CycleZoom();
        Assert.Equal(KneeboardZoomScale.Approach, model.ZoomScale);
    }

    [Fact]
    public void ProjectEnu_IsNorthUpAnchoredOnPlayerAndClippedToUnitSquare()
    {
        // Player at (1000, 2000), half-extent 15 km => span 30 km.
        Assert.True(KneeboardMapModel.ProjectEnu(1000, 2000, 1000, 2000, 15_000, out double u0, out double v0, out double d0));
        Assert.Equal(0.5, u0, 9);
        Assert.Equal(0.5, v0, 9);
        Assert.Equal(0.0, d0, 9);

        // 7.5 km East, 7.5 km North => u = 0.75, v = 0.25 (north is up = smaller v).
        Assert.True(KneeboardMapModel.ProjectEnu(1000, 2000, 8500, 9500, 15_000, out double u1, out double v1, out _));
        Assert.Equal(0.75, u1, 9);
        Assert.Equal(0.25, v1, 9);

        // Beyond half-extent => clipped out of [0, 1].
        Assert.False(KneeboardMapModel.ProjectEnu(0, 0, 20_000, 0, 15_000, out double uOut, out _, out _));
        Assert.True(uOut > 1.0);
    }

    [Fact]
    public void ProjectGeodetic_MatchesNorthUpOffsetsAndWrapsAntimeridian()
    {
        // ~1 deg North at 50N is ~111.13 km; inside 250 km continental extent (v < 0.5).
        Assert.True(KneeboardMapModel.ProjectGeodetic(50.0, 0.0, 51.0, 0.0, 250_000, out double uN, out double vN, out double dSqN));
        Assert.Equal(0.5, uN, 6);
        Assert.True(vN < 0.5 && vN > 0.25);
        Assert.InRange(System.Math.Sqrt(dSqN), 110_000.0, 112_000.0);

        // Antimeridian wrap: +179.9 -> -179.9 is +0.2 deg East (u > 0.5).
        Assert.True(KneeboardMapModel.ProjectGeodetic(0.0, 179.9, 0.0, -179.9, 60_000, out double uWrap, out double vWrap, out _));
        Assert.True(uWrap > 0.5 && uWrap < 1.0);
        Assert.Equal(0.5, vWrap, 6);
    }

    [Fact]
    public void NightPaletteCoupling_BlendsMonotonicallyBelowThreeDegreesAndEliminatesGlareAtNight()
    {
        KneeboardPalette day = KneeboardMapModel.EvaluatePalette(25.0);
        KneeboardPalette threshold = KneeboardMapModel.EvaluatePalette(3.0);
        KneeboardPalette dusk = KneeboardMapModel.EvaluatePalette(-1.5);
        KneeboardPalette night = KneeboardMapModel.EvaluatePalette(-15.0);

        Assert.Equal(0.0f, day.NightFactor);
        Assert.Equal(0.0f, threshold.NightFactor);
        Assert.InRange(dusk.NightFactor, 0.45f, 0.55f);
        Assert.Equal(1.0f, night.NightFactor);

        // Day chart is bright aged parchment; night chart is deep dark-slate (< 0.08 luminance).
        Assert.True(day.ChartBackground.Luminance > 0.70f);
        Assert.True(night.ChartBackground.Luminance < 0.08f);
        Assert.True(dusk.ChartBackground.Luminance < day.ChartBackground.Luminance);
        Assert.True(dusk.ChartBackground.Luminance > night.ChartBackground.Luminance);

        // Night ink is red-shifted (R strictly dominates G and B) for dark-adapted cockpit vision.
        Assert.True(night.HeaderText.R > night.HeaderText.G * 1.8f);
        Assert.True(night.HeaderText.R > night.HeaderText.B * 3.0f);
        Assert.True(night.AirfieldRunway.R > night.AirfieldRunway.B * 3.0f);
    }

    [Fact]
    public void WindBarb_ComputesDirectionPennantsFeathersAndCalmThreshold()
    {
        // Wind blowing TO east (+10 m/s) is wind FROM West (270 deg).
        KneeboardMapModel.ComputeWindFromEnu(10.0, 0.0, out double fromDeg, out double speedMs);
        Assert.Equal(270.0, fromDeg, 4);
        Assert.Equal(10.0, speedMs, 4);

        // Calm wind (< 2.5 kt).
        KneeboardWindBarb calm = KneeboardMapModel.ComputeWindBarb(180.0, 0.5);
        Assert.True(calm.IsCalm);
        Assert.Equal(0, calm.PennantCount);
        Assert.Equal(0, calm.FullFeatherCount);
        Assert.Equal(0, calm.HalfFeatherCount);

        // 65 kt wind => 1 pennant (50) + 1 full feather (10) + 1 half feather (5).
        KneeboardWindBarb strong = KneeboardMapModel.ComputeWindBarb(270.0, 65.0 * KneeboardMapModel.MetersPerKnot);
        Assert.False(strong.IsCalm);
        Assert.Equal(1, strong.PennantCount);
        Assert.Equal(1, strong.FullFeatherCount);
        Assert.Equal(1, strong.HalfFeatherCount);
        Assert.True(strong.ShaftDirX < -0.99);
        Assert.InRange(strong.ShaftDirY, -0.01, 0.01);
    }

    [Fact]
    public void RealNormandyAndBigginHillCatalogs_ProjectRunwaysAndDeclutterCities()
    {
        string afPath = Path.Combine(AppContext.BaseDirectory, "airfields", "airfields.json");
        string stPath = Path.Combine(AppContext.BaseDirectory, "starts", "start_locations.json");
        AirfieldCatalog afCatalog = AirfieldCatalog.Load(File.ReadAllText(afPath));
        StartLocationEntry[] starts = StartLocationCatalog.ParseFile(File.ReadAllText(stPath));

        var airfields = new KneeboardAirfieldEntry[afCatalog.Specs.Count];
        for (int i = 0; i < afCatalog.Specs.Count; i++)
        {
            AirfieldSpec s = afCatalog.Specs[i];
            AirfieldPlacementSpec r = AirfieldCatalog.Resolve(s);
            airfields[i] = new KneeboardAirfieldEntry(
                KneeboardMapModel.ShortenAirfieldName(s.Name),
                r.CenterEast, r.CenterNorth, r.Latitude, r.Longitude,
                r.TrueHeadingDeg, r.LengthMeters, r.IsDefault, s.Tier);
        }

        var cityList = Array.FindAll(starts, e => e.Kind == StartLocationKind.City);
        var cities = new KneeboardCityEntry[cityList.Length];
        for (int i = 0; i < cityList.Length; i++)
        {
            var (e, n) = cityList[i].ToLocalMeters();
            cities[i] = new KneeboardCityEntry(
                cityList[i].Label, e, n, cityList[i].Latitude, cityList[i].Longitude,
                cityList[i].Id.StartsWith("capital-", StringComparison.OrdinalIgnoreCase));
        }

        var model = new KneeboardMapModel();
        model.SetCatalogs(airfields, cities);

        // Approach 15 km on Normandy Carpiquet ALG (final approach 3 km south).
        model.SetZoom(KneeboardZoomScale.Approach);
        model.Update(new KneeboardPlayerSnapshot(
            EastM: 700.0, NorthM: 2900.0,
            LatDeg: 49.246, LonDeg: -0.358, UseGlobeGeodetic: false,
            HeadingDeg: 0.0, SpeedMs: 55.0, AltitudeMslM: 280.0, AltitudeAglM: 230.0,
            WindFromHeadingDeg: 260.0, WindSpeedMs: 6.0, SunElevationDeg: 35.0));

        // Carpiquet ALG, Sainte-Croix, and Caen-Carpiquet are all within 15 km!
        Assert.True(model.VisibleAirfields.Length >= 2);
        Assert.True(model.VisibleCities.Length <= KneeboardMapModel.MaxVisibleCities);

        // Continental 250 km over RAF Biggin Hill in globe geodetic mode: strictly <= 6 cities.
        model.SetZoom(KneeboardZoomScale.Continental);
        model.Update(new KneeboardPlayerSnapshot(
            EastM: 0.0, NorthM: 0.0,
            LatDeg: 51.331, LonDeg: 0.033, UseGlobeGeodetic: true,
            HeadingDeg: 25.0, SpeedMs: 120.0, AltitudeMslM: 2200.0, AltitudeAglM: 2100.0,
            WindFromHeadingDeg: 245.0, WindSpeedMs: 8.5, SunElevationDeg: 28.0));

        Assert.True(model.VisibleAirfields.Length >= 3);
        Assert.InRange(model.VisibleCities.Length, 1, KneeboardMapModel.MaxVisibleCities);
        Assert.Equal("RAF Biggin Hill", model.VisibleAirfields[0].Label);
    }

    [Fact]
    public void NaNAndInfiniteInputs_ProduceFiniteSafeOutputsWithoutThrowing()
    {
        var model = new KneeboardMapModel();
        model.SetCatalogs(
            new[]
            {
                new KneeboardAirfieldEntry("Bad", double.NaN, double.PositiveInfinity, double.NaN, 0.0, double.NaN, double.NaN, false),
                new KneeboardAirfieldEntry("Good", 1000.0, 2000.0, 49.2, -0.3, 90.0, 1400.0, true),
            },
            new[]
            {
                new KneeboardCityEntry("BadCity", double.NegativeInfinity, 0.0, 0.0, double.NaN, false),
            });

        model.BeginEntities();
        model.AddEntity(new KneeboardEntityInput(KneeboardEntityKind.EnemyFighter, double.NaN, 0.0, 0.0, 0.0, double.NaN, Alive: true));
        model.AddEntity(new KneeboardEntityInput(KneeboardEntityKind.Bomber, 2500.0, 3000.0, 49.22, -0.32, 180.0, Alive: true));
        model.AddEntity(new KneeboardEntityInput(KneeboardEntityKind.StrikeTarget, 1000.0, 1000.0, 49.21, -0.31, 0.0, Alive: false));

        model.Update(new KneeboardPlayerSnapshot(
            double.NaN, double.PositiveInfinity, double.NaN, double.NegativeInfinity,
            UseGlobeGeodetic: false,
            HeadingDeg: double.NaN, SpeedMs: double.NaN,
            AltitudeMslM: double.PositiveInfinity, AltitudeAglM: double.NaN,
            WindFromHeadingDeg: double.NaN, WindSpeedMs: double.NaN,
            SunElevationDeg: double.NaN));

        Assert.Equal(0.0, model.Player.EastM);
        Assert.Equal(0.0, model.Player.NorthM);
        Assert.Equal(0.0, model.Player.HeadingDeg);
        Assert.Equal(0.0f, model.Palette.NightFactor);
        Assert.True(model.WindBarb.IsCalm);
        Assert.Equal(1, model.VisibleAirfields.Length);
        Assert.Equal("Good", model.VisibleAirfields[0].Label);
        Assert.Equal(1, model.VisibleEntities.Length);
        Assert.Equal(KneeboardEntityKind.Bomber, model.VisibleEntities[0].Kind);
        Assert.Equal(0, model.StrikeTargetCount);
    }

    [Fact]
    public void AllocationProbe_SteadyStateUpdateAllocatesZeroBytes()
    {
        var airfields = new KneeboardAirfieldEntry[24];
        for (int i = 0; i < airfields.Length; i++)
        {
            airfields[i] = new KneeboardAirfieldEntry(
                $"AF-{i:00}",
                (i - 12) * 3500.0,
                ((i * 7) % 15 - 7) * 4000.0,
                49.0 + (i - 12) * 0.04,
                -0.4 + ((i * 5) % 11 - 5) * 0.06,
                (i * 25.0) % 360.0,
                1400.0,
                i == 0);
        }

        var cities = new KneeboardCityEntry[32];
        for (int i = 0; i < cities.Length; i++)
        {
            cities[i] = new KneeboardCityEntry(
                $"City-{i:00}",
                (i - 16) * 5200.0,
                ((i * 11) % 19 - 9) * 4800.0,
                49.0 + (i - 16) * 0.06,
                -0.4 + ((i * 3) % 13 - 6) * 0.08,
                i % 10 == 0);
        }

        var model = new KneeboardMapModel();
        model.SetCatalogs(airfields, cities);
        model.SetZoom(KneeboardZoomScale.Sector);

        // Warm up JIT and internal state.
        RunTick(model, 0, globe: false);
        RunTick(model, 1, globe: true);

        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int tick = 0; tick < 200; tick++)
        {
            RunTick(model, tick, globe: (tick & 1) == 1);
        }
        long allocated = GC.GetAllocatedBytesForCurrentThread() - before;

        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void TierDecluttering_ContinentalExcludesTier2And3WithZeroAllocationsOver1030Airfields()
    {
        string afPath = Path.Combine(AppContext.BaseDirectory, "airfields", "airfields.json");
        AirfieldCatalog catalog = AirfieldCatalog.Load(File.ReadAllText(afPath));
        Assert.True(catalog.Specs.Count >= 950);

        var entries = new KneeboardAirfieldEntry[catalog.Specs.Count];
        for (int i = 0; i < catalog.Specs.Count; i++)
        {
            AirfieldSpec s = catalog.Specs[i];
            AirfieldPlacementSpec r = AirfieldCatalog.Resolve(s);
            entries[i] = new KneeboardAirfieldEntry(
                KneeboardMapModel.ShortenAirfieldName(s.Name),
                r.CenterEast, r.CenterNorth, r.Latitude, r.Longitude,
                r.TrueHeadingDeg, r.LengthMeters, r.IsDefault, s.Tier);
        }

        var tier2Or3Label = entries.First(e => e.Tier >= 2 && !e.IsDefault).ShortLabel;
        var model = new KneeboardMapModel();
        model.SetCatalogs(entries, Array.Empty<KneeboardCityEntry>());
        model.SetZoom(KneeboardZoomScale.Continental);

        var snap = new KneeboardPlayerSnapshot(
            EastM: 700.0, NorthM: 5900.0,
            LatDeg: 51.3, LonDeg: 0.2, UseGlobeGeodetic: true,
            HeadingDeg: 0.0, SpeedMs: 120.0, AltitudeMslM: 2500.0, AltitudeAglM: 2400.0,
            WindFromHeadingDeg: 270.0, WindSpeedMs: 8.0, SunElevationDeg: 25.0);

        model.Update(snap);
        Assert.True(model.VisibleAirfields.Length > 0);
        Assert.DoesNotContain(model.VisibleAirfields.ToArray(), a => a.Label == tier2Or3Label);

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 100; i++)
            {
                model.Update(snap);
            }
        });
        Assert.Equal(0L, allocated);
    }

    private static void RunTick(KneeboardMapModel model, int tick, bool globe)
    {
        model.BeginEntities();
        for (int i = 0; i < 16; i++)
        {
            var kind = (KneeboardEntityKind)(i & 3);
            model.AddEntity(new KneeboardEntityInput(
                kind,
                EastM: (i - 8) * 1800.0 + tick * 5.0,
                NorthM: (i - 6) * 1500.0 - tick * 3.0,
                LatDeg: 49.25 + (i - 6) * 0.015,
                LonDeg: -0.35 + (i - 8) * 0.02,
                HeadingDeg: (tick * 3 + i * 22) % 360.0,
                Alive: true));
        }

        model.Update(new KneeboardPlayerSnapshot(
            EastM: tick * 12.0,
            NorthM: tick * 9.0,
            LatDeg: 49.27 + tick * 0.0001,
            LonDeg: -0.36 + tick * 0.0001,
            UseGlobeGeodetic: globe,
            HeadingDeg: (tick * 2.5) % 360.0,
            SpeedMs: 115.0 + (tick % 20),
            AltitudeMslM: 2200.0 + tick * 0.5,
            AltitudeAglM: 2100.0 + tick * 0.5,
            WindFromHeadingDeg: 255.0,
            WindSpeedMs: 7.5,
            SunElevationDeg: -10.0 + (tick % 30)));
    }
}
