using System;
using System.IO;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class ForestVisualParamsTests
{
    private static WeatherLibrary LoadPresets() =>
        WeatherLibrary.Load(File.ReadAllText(Path.Combine(
            AppContext.BaseDirectory, "weather", "presets.json")));

    [Fact]
    public void SeasonParsingAndResolution_DefaultsToSummerAndHonorsCliOverride()
    {
        Assert.True(ForestVisualParams.TryParseSeason("summer", out ForestSeason s1));
        Assert.Equal(ForestSeason.Summer, s1);
        Assert.True(ForestVisualParams.TryParseSeason("AUTUMN", out ForestSeason s2));
        Assert.Equal(ForestSeason.Autumn, s2);
        Assert.True(ForestVisualParams.TryParseSeason("fall", out ForestSeason s3));
        Assert.Equal(ForestSeason.Autumn, s3);
        Assert.True(ForestVisualParams.TryParseSeason("  Winter ", out ForestSeason s4));
        Assert.Equal(ForestSeason.Winter, s4);

        Assert.False(ForestVisualParams.TryParseSeason(null, out ForestSeason bad1));
        Assert.Equal(ForestSeason.Summer, bad1);
        Assert.False(ForestVisualParams.TryParseSeason("spring", out ForestSeason bad2));
        Assert.Equal(ForestSeason.Summer, bad2);

        Assert.Equal(ForestSeason.Summer, ForestVisualParams.ResolveSeason(null, null));
        Assert.Equal(ForestSeason.Autumn, ForestVisualParams.ResolveSeason(null, "autumn"));
        Assert.Equal(ForestSeason.Winter, ForestVisualParams.ResolveSeason("winter", "autumn"));
        Assert.Equal(ForestSeason.Autumn, ForestVisualParams.ResolveSeason("bogus", "autumn"));
    }

    [Fact]
    public void ConiferVsDeciduous_WinterKeepsConifersAndThinsBroadleafsAndPoplars()
    {
        int[] conifers = { 2, 3, 4 }; // spruce, pine, fir
        int[] deciduous = { 0, 1, 5, ForestVisualParams.PoplarSpeciesIndex }; // beech, oak, birch, poplar

        foreach (int sp in conifers)
        {
            Assert.False(ForestVisualParams.IsDeciduousSpecies(sp));
            ForestSpeciesAppearance summer = ForestVisualParams.GetSpeciesAppearance(ForestSeason.Summer, sp);
            ForestSpeciesAppearance autumn = ForestVisualParams.GetSpeciesAppearance(ForestSeason.Autumn, sp);
            ForestSpeciesAppearance winter = ForestVisualParams.GetSpeciesAppearance(ForestSeason.Winter, sp);
            Assert.Equal(1.0f, summer.FoliageRetention);
            Assert.Equal(1.0f, autumn.FoliageRetention);
            Assert.Equal(1.0f, winter.FoliageRetention);
            Assert.Equal(0.0f, autumn.AutumnTintStrength);
        }

        foreach (int sp in deciduous)
        {
            Assert.True(ForestVisualParams.IsDeciduousSpecies(sp));
            ForestSpeciesAppearance summer = ForestVisualParams.GetSpeciesAppearance(ForestSeason.Summer, sp);
            ForestSpeciesAppearance autumn = ForestVisualParams.GetSpeciesAppearance(ForestSeason.Autumn, sp);
            ForestSpeciesAppearance winter = ForestVisualParams.GetSpeciesAppearance(ForestSeason.Winter, sp);
            Assert.Equal(1.0f, summer.FoliageRetention);
            Assert.Equal(0.0f, summer.AutumnTintStrength);
            Assert.Equal(1.0f, autumn.AutumnTintStrength);
            Assert.True(autumn.FoliageRetention > 0.8f);
            Assert.Equal(0.0f, winter.FoliageRetention);
        }
    }

    [Fact]
    public void CanopyAppearance_SummerMatchesMainAndWinterKeepsConiferGreen()
    {
        ForestCanopyAppearance summer = ForestVisualParams.GetCanopyAppearance(ForestSeason.Summer);
        ForestCanopyAppearance autumn = ForestVisualParams.GetCanopyAppearance(ForestSeason.Autumn);
        ForestCanopyAppearance winter = ForestVisualParams.GetCanopyAppearance(ForestSeason.Winter);

        // Exact pre-season constants from terrain_common.gdshaderinc.
        Assert.Equal(0, summer.SeasonMode);
        Assert.Equal(0.55f, summer.BroadleafTintR);
        Assert.Equal(0.71f, summer.BroadleafTintG);
        Assert.Equal(0.43f, summer.BroadleafTintB);
        Assert.Equal(0.36f, summer.ConiferTintR);
        Assert.Equal(0.54f, summer.ConiferTintG);
        Assert.Equal(0.37f, summer.ConiferTintB);
        Assert.Equal(1.0f, summer.BroadleafCoverageScale);

        // Autumn shifts broadleaf warm (R > G > B) while conifers stay identical green.
        Assert.Equal(1, autumn.SeasonMode);
        Assert.True(autumn.BroadleafTintR > autumn.BroadleafTintG);
        Assert.True(autumn.BroadleafTintG > autumn.BroadleafTintB);
        Assert.Equal(summer.ConiferTintR, autumn.ConiferTintR);
        Assert.Equal(summer.ConiferTintG, autumn.ConiferTintG);
        Assert.Equal(summer.ConiferTintB, autumn.ConiferTintB);

        // Winter thins broadleaf canopy coverage while conifers stay identical green.
        Assert.Equal(2, winter.SeasonMode);
        Assert.True(winter.BroadleafCoverageScale < 0.6f);
        Assert.True(winter.FloorBroadleafWeightScale < 0.5f);
        Assert.Equal(summer.ConiferTintR, winter.ConiferTintR);
        Assert.Equal(summer.ConiferTintG, winter.ConiferTintG);
        Assert.Equal(summer.ConiferTintB, winter.ConiferTintB);
    }

    [Fact]
    public void WindCurves_MonotonicAcrossWeatherPresetsAndCalmMatchesBaseline()
    {
        WeatherLibrary library = LoadPresets();
        ForestWindState calm = ForestVisualParams.ComputeWind(library.Resolve("calm"));
        ForestWindState breezy = ForestVisualParams.ComputeWind(library.Resolve("breezy"));
        ForestWindState gusty = ForestVisualParams.ComputeWind(library.Resolve("gusty"));
        ForestWindState stormy = ForestVisualParams.ComputeWind(library.Resolve("stormy"));

        Assert.Equal(ForestVisualParams.CalmWind, calm);
        Assert.Equal(0.085f, calm.NearWindStrength);
        Assert.Equal(0.035f, calm.MidWindStrength);
        Assert.Equal(0.0f, calm.LeanStrength);
        Assert.Equal(1.0f, calm.GustFrequency);

        Assert.True(calm.NearWindStrength < breezy.NearWindStrength);
        Assert.True(breezy.NearWindStrength < gusty.NearWindStrength);
        Assert.True(gusty.NearWindStrength < stormy.NearWindStrength);

        Assert.True(calm.MidWindStrength < breezy.MidWindStrength);
        Assert.True(breezy.MidWindStrength < gusty.MidWindStrength);
        Assert.True(gusty.MidWindStrength < stormy.MidWindStrength);

        Assert.True(calm.LeanStrength < breezy.LeanStrength);
        Assert.True(breezy.LeanStrength < gusty.LeanStrength);
        Assert.True(gusty.LeanStrength < stormy.LeanStrength);

        Assert.True(calm.GustFrequency < breezy.GustFrequency);
        Assert.True(breezy.GustFrequency < gusty.GustFrequency);
        Assert.True(gusty.GustFrequency < stormy.GustFrequency);

        // Gusty is 270 deg (from West -> blows +East = +X in Godot, 0 in Z).
        Assert.InRange(gusty.WindDirX, 0.999f, 1.001f);
        Assert.InRange(gusty.WindDirZ, -0.001f, 0.001f);

        // Wind from North (0 deg) blows South (+Z in Godot).
        ForestWindState fromNorth = ForestVisualParams.ComputeWind(10.0, 0.0, 0.2);
        Assert.InRange(fromNorth.WindDirX, -0.001f, 0.001f);
        Assert.InRange(fromNorth.WindDirZ, 0.999f, 1.001f);
    }

    [Fact]
    public void WeatherPreset_OptionalSeasonMetadataLoadsCleanly()
    {
        const string json = """
            {
              "version": 1,
              "presets": [
                {
                  "name": "calm",
                  "surfaceWindSpeedMs": 0.0,
                  "surfaceWindDirectionDeg": 0.0,
                  "shearExponent": 0.142857,
                  "gradientHeightM": 200.0,
                  "surfaceTurbulence": 0.0,
                  "turbulenceScaleHeightM": 100.0,
                  "turbulenceFloor": 0.0
                },
                {
                  "name": "winter-gale",
                  "surfaceWindSpeedMs": 14.0,
                  "surfaceWindDirectionDeg": 315.0,
                  "shearExponent": 0.142857,
                  "gradientHeightM": 400.0,
                  "surfaceTurbulence": 0.65,
                  "turbulenceScaleHeightM": 200.0,
                  "turbulenceFloor": 0.08,
                  "season": "winter"
                }
              ]
            }
            """;
        WeatherLibrary library = WeatherLibrary.Load(json);
        Assert.Null(library.Default.Season);
        Assert.Equal("winter", library.Resolve("winter-gale").Season);
        Assert.Equal(ForestSeason.Winter, ForestVisualParams.ResolveSeason(null, library.Resolve("winter-gale").Season));
    }

    [Fact]
    public void SteadyStateEvaluation_ZeroHeapAllocations()
    {
        var preset = new WeatherPreset(
            "gusty", 9.0, 270.0, 0.142857, 400.0, 0.45, 200.0, 0.05, 25.0, 2500.0, "autumn");
        long windBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            ForestWindState w = ForestVisualParams.ComputeWind(preset);
            if (w.NearWindStrength < 0.0f)
            {
                throw new InvalidOperationException();
            }
        });
        long seasonBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            ForestSeason s = ForestVisualParams.ResolveSeason("winter", preset.Season);
            ForestCanopyAppearance c = ForestVisualParams.GetCanopyAppearance(s);
            ForestSpeciesAppearance a = ForestVisualParams.GetSpeciesAppearance(s, 0);
            if (c.BroadleafCoverageScale < 0.0f || a.FoliageRetention < 0.0f)
            {
                throw new InvalidOperationException();
            }
        });
        long lightingShadowBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            ForestLightingState l = ForestVisualParams.ComputeLighting(-4.0f);
            ForestShadowParams sh = ForestVisualParams.ComputeShadowParams(true, 150.0, l.NearCrownGain);
            if (l.NightAmount < 0.0f || sh.FadeEndMeters < 0.0f)
            {
                throw new InvalidOperationException();
            }
        });

        Assert.Equal(0L, windBytes);
        Assert.Equal(0L, seasonBytes);
        Assert.Equal(0L, lightingShadowBytes);
    }

    [Fact]
    public void ShadowParams_GateByToggleAltitudeAndLightEnergyWithinBudgetRange()
    {
        ForestShadowParams lowDay = ForestVisualParams.ComputeShadowParams(true, 150.0, 1.40f);
        Assert.True(lowDay.Enabled);
        Assert.InRange(lowDay.ShadowCullDistanceMeters, 400.0f, 600.0f);
        Assert.InRange(lowDay.AlphaScissor, 0.35f, 0.55f);
        Assert.Equal(ForestVisualParams.DefaultShadowFadeStartMeters, lowDay.FadeStartMeters);
        Assert.Equal(ForestVisualParams.DefaultShadowFadeEndMeters, lowDay.FadeEndMeters);

        ForestShadowParams lowMoon = ForestVisualParams.ComputeShadowParams(true, 150.0, 0.16f);
        Assert.True(lowMoon.Enabled);

        ForestShadowParams highAlt = ForestVisualParams.ComputeShadowParams(
            true, ForestVisualParams.MaxShadowAglMeters + 1.0, 1.40f);
        Assert.False(highAlt.Enabled);

        ForestShadowParams disabledFlag = ForestVisualParams.ComputeShadowParams(false, 150.0, 1.40f);
        Assert.False(disabledFlag.Enabled);

        ForestShadowParams darkPitch = ForestVisualParams.ComputeShadowParams(true, 150.0, 0.0f);
        Assert.False(darkPitch.Enabled);
    }

    [Fact]
    public void LightingCurve_DaylightInvariantAndMonotonicIntoTwilightAndNight()
    {
        foreach (float dayDeg in new[] { 16.0f, 18.0f, 24.0f, 42.0f, 90.0f })
        {
            Assert.Equal(ForestVisualParams.DaylightLighting, ForestVisualParams.ComputeLighting(dayDeg));
        }

        ForestLightingState lowSun = ForestVisualParams.ComputeLighting(6.0f);
        ForestLightingState horizon = ForestVisualParams.ComputeLighting(0.5f);
        ForestLightingState twilight = ForestVisualParams.ComputeLighting(-2.0f);
        ForestLightingState night4 = ForestVisualParams.ComputeLighting(-4.0f);
        ForestLightingState deepNight = ForestVisualParams.ComputeLighting(-10.0f);

        Assert.True(lowSun.LowSunAmount > 0.0f && lowSun.NightAmount == 0.0f);
        Assert.True(horizon.LowSunAmount > lowSun.LowSunAmount);
        Assert.True(twilight.NightAmount > 0.0f && twilight.NightAmount < night4.NightAmount);
        Assert.True(night4.NightAmount > 0.70f && night4.NightAmount < deepNight.NightAmount);
        Assert.Equal(1.0f, deepNight.NightAmount);

        // Desaturation and impostor/mid gains move monotonically into night so foliage does not glow.
        Assert.True(lowSun.FoliageDesaturation < horizon.FoliageDesaturation);
        Assert.True(horizon.FoliageDesaturation < twilight.FoliageDesaturation);
        Assert.True(twilight.FoliageDesaturation < night4.FoliageDesaturation);
        Assert.True(night4.FoliageDesaturation <= deepNight.FoliageDesaturation);

        Assert.True(night4.FoliageTintB > night4.FoliageTintR);
        Assert.True(night4.NearImpostorGain < night4.NearCrownGain);
        Assert.True(night4.MidBillboardGain <= night4.NearImpostorGain);
        Assert.True(night4.TrunkGain < 1.0f && night4.TrunkGain > 0.5f);
        Assert.True(night4.CanopyNightGain < 1.0f && night4.CanopyNightDesat > 0.3f);

        // Non-finite values degrade cleanly to daylight defaults.
        Assert.Equal(ForestVisualParams.DaylightLighting, ForestVisualParams.ComputeLighting(float.NaN));
    }
}
