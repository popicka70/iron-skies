using System;
using System.Reflection;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.Game;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0028 Phase 1 unit tests for <see cref="VolumetricCloudModel"/>, sky/above-cloud
/// decoupling, zero-allocation stepping, and IL determinism purity.
/// </summary>
public sealed class VolumetricCloudModelTests
{
    [Fact]
    public void WrapPeriod_MatchesCloudShadowModelAndWrapsCleanlyAcrossBoundaries()
    {
        Assert.Equal(CloudShadowModel.WrapPeriodMeters, VolumetricCloudModel.WrapPeriodMeters);

        const double p = VolumetricCloudModel.WrapPeriodMeters;
        Assert.Equal(0.0, VolumetricCloudModel.WrapPeriod(0.0, p));
        Assert.Equal(0.0, VolumetricCloudModel.WrapPeriod(-0.0, p));
        Assert.Equal(0.0, VolumetricCloudModel.WrapPeriod(p, p));
        Assert.Equal(0.0, VolumetricCloudModel.WrapPeriod(-p, p));
        Assert.Equal(123.5, VolumetricCloudModel.WrapPeriod(3.0 * p + 123.5, p), 9);
        Assert.Equal(p - 123.5, VolumetricCloudModel.WrapPeriod(-2.0 * p - 123.5, p), 9);
        Assert.Equal(0.0, VolumetricCloudModel.WrapPeriod(double.NaN, p));
        Assert.Equal(0.0, VolumetricCloudModel.WrapPeriod(double.PositiveInfinity, p));
    }

    [Fact]
    public void ComputeAdvection_MovesDownwindWithAltitudeShearAndIsRebaseInvariant()
    {
        // Wind FROM West (270 deg) blows toward East (+East, 0 North).
        CloudAdvectionOffsets a0 = VolumetricCloudModel.ComputeAdvection(
            windSpeedMs: 10.0,
            windDirectionDeg: 270.0,
            simTimeSec: 60.0,
            renderOriginEastM: 0.0,
            renderOriginNorthM: 0.0);

        Assert.Equal(10.0 * 60.0 * VolumetricCloudModel.LowDriftSpeedFactor, a0.LowOffsetEastM, 6);
        Assert.Equal(0.0, a0.LowOffsetNorthM, 6);
        Assert.True(a0.MidOffsetEastM > a0.LowOffsetEastM);
        Assert.True(a0.HighOffsetEastM > a0.MidOffsetEastM);

        // 4 km floating-origin rebase invariance:
        // For any absolute world point (absE, absN),
        // WrapPeriod((absE - originE) + originRelativeE, P) == WrapPeriod(absE - driftE, P).
        const double absE = 18_742.5;
        const double absN = -31_295.25;
        const double p = VolumetricCloudModel.WrapPeriodMeters;

        CloudAdvectionOffsets beforeRebase = VolumetricCloudModel.ComputeAdvection(
            14.5, 255.0, 1_840.0, renderOriginEastM: 16_000.0, renderOriginNorthM: -32_000.0);
        CloudAdvectionOffsets afterRebase = VolumetricCloudModel.ComputeAdvection(
            14.5, 255.0, 1_840.0, renderOriginEastM: 20_000.0, renderOriginNorthM: -28_000.0);

        double sampleLowEBefore = VolumetricCloudModel.WrapPeriod(
            (absE - 16_000.0) + beforeRebase.LowOriginRelativeEastM, p);
        double sampleLowEAfter = VolumetricCloudModel.WrapPeriod(
            (absE - 20_000.0) + afterRebase.LowOriginRelativeEastM, p);
        double sampleLowNBefore = VolumetricCloudModel.WrapPeriod(
            (absN - (-32_000.0)) + beforeRebase.LowOriginRelativeNorthM, p);
        double sampleLowNAfter = VolumetricCloudModel.WrapPeriod(
            (absN - (-28_000.0)) + afterRebase.LowOriginRelativeNorthM, p);

        Assert.Equal(sampleLowEBefore, sampleLowEAfter, 9);
        Assert.Equal(sampleLowNBefore, sampleLowNAfter, 9);

        double sampleMidEBefore = VolumetricCloudModel.WrapPeriod(
            (absE - 16_000.0) + beforeRebase.MidOriginRelativeEastM, p);
        double sampleMidEAfter = VolumetricCloudModel.WrapPeriod(
            (absE - 20_000.0) + afterRebase.MidOriginRelativeEastM, p);
        Assert.Equal(sampleMidEBefore, sampleMidEAfter, 9);

        double sampleHighEBefore = VolumetricCloudModel.WrapPeriod(
            (absE - 16_000.0) + beforeRebase.HighOriginRelativeEastM, p);
        double sampleHighEAfter = VolumetricCloudModel.WrapPeriod(
            (absE - 20_000.0) + afterRebase.HighOriginRelativeEastM, p);
        Assert.Equal(sampleHighEBefore, sampleHighEAfter, 9);
    }

    [Fact]
    public void EvaluateAltitudeState_ClassifiesBandsAndRestoresFullSunlightAboveDeck()
    {
        var low = new CloudLayerSpec(900.0, 2_400.0, 0.88, isStormCell: false);
        var mid = new CloudLayerSpec(3_200.0, 4_600.0, 0.55, isStormCell: false);
        var high = new CloudLayerSpec(7_800.0, 9_000.0, 0.25, isStormCell: false);

        CloudDeckAltitudeState below = VolumetricCloudModel.EvaluateAltitudeState(500.0, in low, in mid, in high);
        CloudDeckAltitudeState inLow = VolumetricCloudModel.EvaluateAltitudeState(1_600.0, in low, in mid, in high);
        CloudDeckAltitudeState abovePrimary = VolumetricCloudModel.EvaluateAltitudeState(5_200.0, in low, in mid, in high);
        CloudDeckAltitudeState aboveAll = VolumetricCloudModel.EvaluateAltitudeState(9_500.0, in low, in mid, in high);

        Assert.Equal(CloudAltitudeBand.BelowDeck, below.Band);
        Assert.Equal(0.0, below.DeckBlend);
        Assert.Equal(0.0, below.InCloudFactor);
        Assert.True(below.OverheadOpticalDepth > 0.8);
        Assert.True(below.OverheadTransmittance < 0.50);

        Assert.Equal(CloudAltitudeBand.InCloud, inLow.Band);
        Assert.InRange(inLow.DeckBlend, 0.01, 0.99);
        Assert.True(inLow.InCloudFactor > 0.80);
        Assert.True(inLow.OverheadTransmittance > below.OverheadTransmittance);

        Assert.Equal(CloudAltitudeBand.AboveDeck, abovePrimary.Band);
        Assert.Equal(1.0, abovePrimary.DeckBlend);
        Assert.Equal(0.0, abovePrimary.InCloudFactor);
        Assert.True(abovePrimary.OverheadTransmittance > 0.95);

        Assert.Equal(CloudAltitudeBand.AboveDeck, aboveAll.Band);
        Assert.Equal(0.0, aboveAll.OverheadOpticalDepth);
        Assert.Equal(1.0, aboveAll.OverheadTransmittance);
    }

    [Fact]
    public void QualityFor_MapsAllFourGraphicsQualityPresets()
    {
        VolumetricCloudQualityConfig low = VolumetricCloudModel.QualityFor(GraphicsQualityPreset.Low);
        VolumetricCloudQualityConfig med = VolumetricCloudModel.QualityFor(GraphicsQualityPreset.Medium);
        VolumetricCloudQualityConfig high = VolumetricCloudModel.QualityFor(GraphicsQualityPreset.High);
        VolumetricCloudQualityConfig ultra = VolumetricCloudModel.QualityFor(GraphicsQualityPreset.Ultra);

        Assert.Equal(0.25, low.ResolutionScale);
        Assert.Equal(2, low.CheckerboardSize);
        Assert.Equal(28, low.PrimarySteps);
        Assert.Equal(4, low.LightSteps);

        Assert.Equal(0.50, med.ResolutionScale);
        Assert.Equal(2, med.CheckerboardSize);
        Assert.Equal(36, med.PrimarySteps);
        Assert.Equal(5, med.LightSteps);

        Assert.Equal(0.50, high.ResolutionScale);
        Assert.Equal(2, high.CheckerboardSize);
        Assert.Equal(48, high.PrimarySteps);
        Assert.Equal(6, high.LightSteps);

        Assert.Equal(0.50, ultra.ResolutionScale);
        // Spec 0038 L3: Ultra's march is checkerboarded like High's (measured invisible), at 3.8x High's rays.
        Assert.Equal(2, ultra.CheckerboardSize);
        Assert.Equal(64, ultra.PrimarySteps);
        Assert.Equal(6, ultra.LightSteps);
    }

    [Fact]
    public void FallbackUniformClouds_KeepCalmClearAndPopulateBreezyGustyStormy()
    {
        Assert.False(VolumetricCloudModel.TryGetFallbackUniformClouds("calm", out CloudLayerSpec cl, out CloudLayerSpec cm, out CloudLayerSpec ch));
        Assert.Equal(0.0, cl.Coverage);
        Assert.Equal(0.0, cm.Coverage);
        Assert.Equal(0.0, ch.Coverage);

        Assert.True(VolumetricCloudModel.TryGetFallbackUniformClouds("breezy", out CloudLayerSpec bl, out _, out _));
        Assert.True(VolumetricCloudModel.TryGetFallbackUniformClouds("gusty", out CloudLayerSpec gl, out _, out _));
        Assert.True(VolumetricCloudModel.TryGetFallbackUniformClouds("stormy", out CloudLayerSpec sl, out CloudLayerSpec sm, out _));

        Assert.InRange(bl.Coverage, 0.25, 0.40);
        Assert.InRange(gl.Coverage, 0.50, 0.65);
        Assert.InRange(sl.Coverage, 0.85, 0.98);
        Assert.True(sl.IsStormCell);
        Assert.True(sm.Coverage > 0.50);
    }

    [Fact]
    public void SkyDecoupling_PreservesBlueUpperSkyInOvercastAndClearsCompletelyAboveDeck()
    {
        var brokenDeck = new WeatherPreset(
            name: "broken-deck",
            surfaceWindSpeedMs: 8.0,
            surfaceWindDirectionDeg: 250.0,
            shearExponent: 0.142857,
            gradientHeightM: 300.0,
            surfaceTurbulence: 0.2,
            turbulenceScaleHeightM: 150.0,
            turbulenceFloor: 0.02,
            visibilityKm: 35.0,
            hazeTopM: 2_000.0,
            cloudLayers: new[] { new CloudLayerSpec(900.0, 2_300.0, 0.85) });

        WeatherSample belowSample = brokenDeck.SampleAt(49.3, -0.4, 500.0, 10.0, 50.0);
        WeatherSample aboveSample = brokenDeck.SampleAt(49.3, -0.4, 3_600.0, 10.0, 50.0);

        WeatherVisualParams belowVis = WeatherVisualParams.Compute(in belowSample, 1UL, 10.0);
        WeatherVisualParams aboveVis = WeatherVisualParams.Compute(in aboveSample, 1UL, 10.0);

        // Above the deck, residual overcast decays all the way to 0.0 and sun returns to 1.0.
        Assert.Equal(0.0, aboveVis.OvercastFactor, 12);
        Assert.Equal(1.0, aboveVis.SunDimmingFactor, 12);
        Assert.True(belowVis.OvercastFactor > 0.60);
        Assert.True(belowVis.SunDimmingFactor < 0.60);

        // Even below 85% broken clouds (with clear sub-cloud visibility), upper sky stays pure Rayleigh blue!
        SkyAtmosphereState clearMidday = SkyAtmosphereModel.Evaluate(42.0f);
        SkyAtmosphereState belowAtmo = SkyAtmosphereModel.Evaluate(42.0f, in belowVis);
        SkyAtmosphereState aboveAtmo = SkyAtmosphereModel.Evaluate(42.0f, in aboveVis);

        Assert.Equal(clearMidday.SkyTopColor, belowAtmo.SkyTopColor);
        Assert.True(belowAtmo.SkyTopColor.B > belowAtmo.SkyTopColor.R + 0.35f);
        Assert.True(belowAtmo.DirectionalLightEnergy < clearMidday.DirectionalLightEnergy);
        Assert.Equal(clearMidday.SkyTopColor, aboveAtmo.SkyTopColor);
        Assert.Equal(clearMidday.DirectionalLightEnergy, aboveAtmo.DirectionalLightEnergy);
    }

    [Fact]
    public void VolumetricCloudModel_AllocatesZeroBytes()
    {
        var low = new CloudLayerSpec(850.0, 2_400.0, 0.82, isStormCell: true);
        var mid = new CloudLayerSpec(3_400.0, 5_100.0, 0.55, isStormCell: false);
        var high = new CloudLayerSpec(7_800.0, 9_200.0, 0.30, isStormCell: false);

        double sink = 0.0;
        long advBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            CloudAdvectionOffsets a = VolumetricCloudModel.ComputeAdvection(
                14.0, 260.0, 420.5, 12_000.0, -8_000.0);
            sink += a.LowOriginRelativeEastM + a.HighOffsetNorthM;
        });

        long altBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            CloudDeckAltitudeState s = VolumetricCloudModel.EvaluateAltitudeState(
                1_450.0, in low, in mid, in high, hasStormCell: true);
            sink += s.OverheadTransmittance + s.InCloudFactor;
        });

        long qualBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            VolumetricCloudQualityConfig q = VolumetricCloudModel.QualityFor(GraphicsQualityPreset.High);
            sink += q.PrimarySteps + q.ResolutionScale;
        });

        long shadowBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            VolumetricCloudShadowParams sp = VolumetricCloudModel.ComputeShadowMapParams(
                18_742.5, -31_295.25, 16_000.0, -32_000.0, 0.72, 34.0, GraphicsQualityPreset.High, 0.45);
            VolumetricCloudModel.ComputeSunProjectionShift(
                1_800.0, 34.0, -0.426, 0.609, out double se, out double sn);
            double tr = VolumetricCloudModel.EvaluateLocalSunTransmittance(
                18_742.5, -31_295.25, 450.0, 34.0, -0.426, 0.609,
                in low, in mid, in high, hasStormCell: true, 12.0, 250.0, 120.0);
            sink += sp.Strength + se + sn + tr;
        });

        Assert.True(double.IsFinite(sink));
        Assert.Equal(0L, advBytes);
        Assert.Equal(0L, altBytes);
        Assert.Equal(0L, qualBytes);
        Assert.Equal(0L, shadowBytes);
    }

    [Fact]
    public void ComputeShadowMapParams_EnforcesCalmAndTwilightCutoffsAndRebaseInvariance()
    {
        Assert.Equal(
            (double)CloudShadowModel.MinSunElevationDeg,
            VolumetricCloudModel.ShadowMapMinSunElevationDeg);
        Assert.Equal(
            (double)CloudShadowModel.MaxProjectionShiftMeters,
            VolumetricCloudModel.ShadowMapMaxProjectionShiftMeters);

        // Calm / clear sky and twilight / night strictly inactive (0.00 ms early-out).
        Assert.False(VolumetricCloudModel.ComputeShadowMapParams(
            0.0, 0.0, 0.0, 0.0, 0.0, 42.0, GraphicsQualityPreset.High).Active);
        Assert.False(VolumetricCloudModel.ComputeShadowMapParams(
            0.0, 0.0, 0.0, 0.0, 0.01, 42.0, GraphicsQualityPreset.High).Active);
        Assert.False(VolumetricCloudModel.ComputeShadowMapParams(
            0.0, 0.0, 0.0, 0.0, 0.75, 2.0, GraphicsQualityPreset.High).Active);
        Assert.False(VolumetricCloudModel.ComputeShadowMapParams(
            0.0, 0.0, 0.0, 0.0, 0.75, -5.0, GraphicsQualityPreset.High).Active);
        Assert.False(VolumetricCloudModel.ComputeShadowMapParams(
            double.NaN, 0.0, 0.0, 0.0, 0.75, 42.0, GraphicsQualityPreset.High).Active);

        // Quality mapping: Low = 256 every 2 frames; Med/High/Ultra = 512 every frame.
        VolumetricCloudShadowParams lowQ = VolumetricCloudModel.ComputeShadowMapParams(
            12_345.0, -6_789.0, 12_000.0, -8_000.0, 0.55, 38.0, GraphicsQualityPreset.Low);
        VolumetricCloudShadowParams highQ = VolumetricCloudModel.ComputeShadowMapParams(
            12_345.0, -6_789.0, 12_000.0, -8_000.0, 0.55, 38.0, GraphicsQualityPreset.High);

        Assert.True(lowQ.Active);
        Assert.Equal(256, lowQ.Resolution);
        Assert.Equal(2, lowQ.UpdateIntervalFrames);
        Assert.Equal(140_000.0, lowQ.ExtentMeters);

        Assert.True(highQ.Active);
        Assert.Equal(512, highQ.Resolution);
        Assert.Equal(1, highQ.UpdateIntervalFrames);
        Assert.Equal(1.0, highQ.Strength, 6);

        // Snapped absolute center is world-locked and invariant across a 4 km origin rebase.
        VolumetricCloudShadowParams rebased = VolumetricCloudModel.ComputeShadowMapParams(
            12_345.0, -6_789.0, 16_000.0, -4_000.0, 0.55, 38.0, GraphicsQualityPreset.High);
        Assert.Equal(highQ.CenterAbsEastM, rebased.CenterAbsEastM, 9);
        Assert.Equal(highQ.CenterAbsNorthM, rebased.CenterAbsNorthM, 9);
        Assert.Equal(highQ.CenterAbsEastM - 16_000.0, rebased.CenterRelEastM, 9);
        Assert.Equal(highQ.CenterAbsNorthM - (-4_000.0), rebased.CenterRelNorthM, 9);

        // Low golden-hour sun (> 2 deg) stays softly active; twilight fades monotonically.
        VolumetricCloudShadowParams dawn5 = VolumetricCloudModel.ComputeShadowMapParams(
            0.0, 0.0, 0.0, 0.0, 0.60, 5.0, GraphicsQualityPreset.High);
        VolumetricCloudShadowParams dawn9 = VolumetricCloudModel.ComputeShadowMapParams(
            0.0, 0.0, 0.0, 0.0, 0.60, 9.0, GraphicsQualityPreset.High);
        Assert.True(dawn5.Active);
        Assert.True(dawn5.Strength > 0.05 && dawn5.Strength < dawn9.Strength);
        Assert.True(dawn9.Strength < highQ.Strength);
    }

    [Fact]
    public void ComputeSunProjectionShift_AndLocalSunTransmittance_BehavePhysically()
    {
        // 45 deg sun from East (+X, 0 Z) with 1,500 m deck delta -> ~1,500 m East shift.
        VolumetricCloudModel.ComputeSunProjectionShift(
            1_500.0, 45.0, 0.70710678, 0.0, out double se45, out double sn45);
        Assert.InRange(se45, 1_495.0, 1_505.0);
        Assert.InRange(System.Math.Abs(sn45), 0.0, 1e-6);

        // Grazing sun clamps cleanly to MaxProjectionShiftMeters (12,000 m).
        VolumetricCloudModel.ComputeSunProjectionShift(
            5_000.0, 3.0, 0.998, 0.0, out double seLow, out double snLow);
        Assert.InRange(seLow, 11_999.0, 12_000.01);
        Assert.Equal(0.0, snLow, 9);

        var low = new CloudLayerSpec(900.0, 2_600.0, 0.78, isStormCell: false);
        var mid = new CloudLayerSpec(3_600.0, 5_000.0, 0.45, isStormCell: false);
        var high = new CloudLayerSpec(7_800.0, 9_000.0, 0.20, isStormCell: false);

        double aboveAll = VolumetricCloudModel.EvaluateLocalSunTransmittance(
            1_000.0, 2_000.0, 9_500.0, 40.0, -0.426, 0.609,
            in low, in mid, in high, hasStormCell: false, 10.0, 250.0, 60.0);
        double belowDeck = VolumetricCloudModel.EvaluateLocalSunTransmittance(
            1_000.0, 2_000.0, 300.0, 40.0, -0.426, 0.609,
            in low, in mid, in high, hasStormCell: true, 10.0, 250.0, 60.0);
        double atNight = VolumetricCloudModel.EvaluateLocalSunTransmittance(
            1_000.0, 2_000.0, 300.0, -4.0, -0.426, 0.609,
            in low, in mid, in high, hasStormCell: true, 10.0, 250.0, 60.0);

        Assert.Equal(1.0, aboveAll, 9);
        Assert.Equal(1.0, atNight, 9);
        Assert.InRange(belowDeck, 0.05, 0.92);
    }

    [Fact]
    public void CanopyWeatherFx_CloudMistCoupling_IsZeroOutsideCloudAndBoundedInside()
    {
        // Calm clear sky / outside cloud -> strictly 0.0 and inactive.
        CanopyWeatherFxModel.CanopyWeatherSample outside = CanopyWeatherFxModel.Compute(
            0.0f, 0.0f, 0.0f, 105.0, 1_500.0, 30.0, cloudImmersion: 0.0f);
        CanopyWeatherFxModel.CanopyWeatherSample subThresh = CanopyWeatherFxModel.Compute(
            0.0f, 0.0f, 0.0f, 105.0, 1_500.0, 30.0, cloudImmersion: 0.015f);
        Assert.False(outside.AnyActive);
        Assert.Equal(0.0f, outside.CloudMistStrength);
        Assert.False(subThresh.AnyActive);
        Assert.Equal(0.0f, subThresh.CloudMistStrength);

        // Inside moist cumulus -> subtle bounded peripheral mist, zero rain/frost.
        CanopyWeatherFxModel.CanopyWeatherSample thin = CanopyWeatherFxModel.Compute(
            0.0f, 0.0f, 0.0f, 95.0, 1_800.0, 30.0, cloudImmersion: 0.35f);
        CanopyWeatherFxModel.CanopyWeatherSample dense = CanopyWeatherFxModel.Compute(
            0.0f, 0.0f, 0.0f, 95.0, 1_800.0, 30.0, cloudImmersion: 0.90f);
        Assert.True(thin.AnyActive);
        Assert.True(dense.AnyActive);
        Assert.Equal(0.0f, dense.RainStrength);
        Assert.Equal(0.0f, dense.FrostRimeStrength);
        Assert.True(thin.CloudMistStrength > 0.04f);
        Assert.True(dense.CloudMistStrength > thin.CloudMistStrength);
        Assert.InRange(dense.CloudMistStrength, 0.25f, CanopyWeatherFxModel.MaxCloudMistStrength);

        // Zero managed allocations.
        float mistSink = 0.0f;
        long mistBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            CanopyWeatherFxModel.CanopyWeatherSample s = CanopyWeatherFxModel.Compute(
                0.0f, 0.0f, 0.0f, 95.0, 1_800.0, 30.0, cloudImmersion: 0.72f);
            mistSink += s.CloudMistStrength;
        });
        Assert.True(float.IsFinite(mistSink));
        Assert.Equal(0L, mistBytes);
    }

    [Fact]
    public void ComputeLowResolution_CapsHighResViewportsAndPreservesEvenDimensions()
    {
        // 1600x900 High stays 800x450; 1920x1080 High stays 960x540; 4K High caps to 960x540.
        Assert.Equal((800, 450), VolumetricCloudModel.ComputeLowResolution(1600, 900, GraphicsQualityPreset.High));
        Assert.Equal((960, 540), VolumetricCloudModel.ComputeLowResolution(1920, 1080, GraphicsQualityPreset.High));
        Assert.Equal((960, 540), VolumetricCloudModel.ComputeLowResolution(3608, 2030, GraphicsQualityPreset.High));
        Assert.Equal((960, 540), VolumetricCloudModel.ComputeLowResolution(3840, 2160, GraphicsQualityPreset.High));

        // Ultra allows up to 1920x1080; Low/Medium cap lower.
        Assert.Equal((1920, 1080), VolumetricCloudModel.ComputeLowResolution(3840, 2160, GraphicsQualityPreset.Ultra));
        Assert.Equal((640, 360), VolumetricCloudModel.ComputeLowResolution(3840, 2160, GraphicsQualityPreset.Low));
        Assert.Equal((800, 450), VolumetricCloudModel.ComputeLowResolution(3840, 2160, GraphicsQualityPreset.Medium));

        // Always even >= 16 and zero allocations.
        foreach (GraphicsQualityPreset preset in Enum.GetValues<GraphicsQualityPreset>())
        {
            (int w, int h) = VolumetricCloudModel.ComputeLowResolution(2560, 1440, preset);
            Assert.True(w >= 16 && (w & 1) == 0);
            Assert.True(h >= 16 && (h & 1) == 0);
        }

        Assert.Equal((16, 16), VolumetricCloudModel.ComputeLowResolution(0, -100, GraphicsQualityPreset.High));

        int widthSink = 0;
        long bytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            (int w, int h) = VolumetricCloudModel.ComputeLowResolution(3608, 2030, GraphicsQualityPreset.High);
            widthSink += w + h;
        });
        Assert.True(widthSink > 0);
        Assert.Equal(0L, bytes);
    }

    [Fact]
    public void ClassifyMorphology_DistinguishesAllWmoGeneraAndAllocatesZeroBytes()
    {
        WeatherSample MakeSample(double precip, double thunder, double windDeg) =>
            new(
                LatitudeDeg: 49.3,
                LongitudeDeg: -0.4,
                AltitudeMslM: 1_500.0,
                AltitudeAglM: 1_450.0,
                WindVelocityEnu: default,
                WindSpeedMs: 10.0,
                WindDirectionDeg: windDeg,
                TurbulenceIntensity: 0.2,
                VisibilityKm: 20.0,
                FogTopMslM: null,
                SurfaceTemperatureOffsetC: 0.0,
                TemperatureK: 278.0,
                FreezingLevelMslM: 2_300.0,
                LowCloud: default,
                MidCloud: default,
                HighCloud: default,
                TotalCloudCoverage: 0.5,
                LowestCloudBaseMslM: 500.0,
                HighestCloudTopMslM: 8_000.0,
                HasStormCell: false,
                PrecipitationKind: precip > 0.0 ? PrecipitationKind.Rain : PrecipitationKind.None,
                PrecipitationIntensity: precip,
                RainIntensity: precip,
                SnowIntensity: 0.0,
                ThunderstormActivity: thunder,
                LightningIntensity: 0.0,
                ActiveRegionCount: 1);

        // 1. Stratus (very low thin deck, non-storm)
        var st = VolumetricCloudModel.ClassifyMorphology(
            MakeSample(0.0, 0.0, 270.0),
            new CloudLayerSpec(300.0, 800.0, 0.85, false),
            default,
            new CloudLayerSpec(7_800.0, 9_000.0, 0.20, false),
            stormWeight: 0.05);
        Assert.InRange(st.LowType, 0.06, 0.14);
        Assert.InRange(st.HighType, 0.08, 0.22); // Cirrus

        // 2. Nimbostratus + Altostratus (heavy continuous rain overcast, low thunder)
        var ns = VolumetricCloudModel.ClassifyMorphology(
            MakeSample(0.65, 0.10, 240.0),
            new CloudLayerSpec(650.0, 2_200.0, 0.90, false),
            new CloudLayerSpec(3_000.0, 5_200.0, 0.78, false),
            new CloudLayerSpec(7_500.0, 9_000.0, 0.82, false),
            stormWeight: 0.20);
        Assert.InRange(ns.LowType, 0.14, 0.24);
        Assert.InRange(ns.MidType, 0.08, 0.22); // Altostratus
        Assert.InRange(ns.HighType, 0.75, 0.95); // Cirrostratus

        // 3. Stratocumulus + Altocumulus
        var sc = VolumetricCloudModel.ClassifyMorphology(
            MakeSample(0.0, 0.0, 355.0),
            new CloudLayerSpec(950.0, 2_400.0, 0.68, false),
            new CloudLayerSpec(3_600.0, 5_000.0, 0.42, false),
            new CloudLayerSpec(7_800.0, 9_100.0, 0.50, false),
            stormWeight: 0.10);
        Assert.InRange(sc.LowType, 0.30, 0.44);
        Assert.InRange(sc.MidType, 0.45, 0.62); // Altocumulus
        Assert.InRange(sc.HighType, 0.35, 0.55); // Cirrocumulus
        Assert.Equal(355.0, sc.FlowAngleDeg, 6);

        // 4. Cumulus
        var cu = VolumetricCloudModel.ClassifyMorphology(
            MakeSample(0.0, 0.0, -30.0),
            new CloudLayerSpec(1_100.0, 2_750.0, 0.38, false),
            default,
            default,
            stormWeight: 0.0);
        Assert.InRange(cu.LowType, 0.62, 0.76);
        Assert.Equal(330.0, cu.FlowAngleDeg, 6);

        // 5. Cumulonimbus + anvil
        var cb = VolumetricCloudModel.ClassifyMorphology(
            MakeSample(0.85, 0.75, 250.0),
            new CloudLayerSpec(600.0, 2_600.0, 0.95, true),
            new CloudLayerSpec(2_800.0, 8_500.0, 0.88, true),
            new CloudLayerSpec(8_000.0, 10_000.0, 0.70, true),
            stormWeight: 0.90);
        Assert.InRange(cb.LowType, 0.85, 1.00);
        Assert.InRange(cb.MidType, 0.85, 1.00);

        WeatherSample sample = MakeSample(0.25, 0.05, 215.0);
        var low = new CloudLayerSpec(1_000.0, 2_400.0, 0.62, false);
        var mid = new CloudLayerSpec(3_400.0, 4_800.0, 0.35, false);
        var high = new CloudLayerSpec(7_800.0, 9_200.0, 0.45, false);
        double sink = 0.0;
        long bytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 10_000; i++)
            {
                CloudMorphologyParams m = VolumetricCloudModel.ClassifyMorphology(
                    in sample, in low, in mid, in high, 0.15);
                sink += m.LowType + m.MidType + m.HighType + m.FlowAngleDeg;
            }
        });
        Assert.True(sink > 0.0);
        Assert.Equal(0L, bytes);
    }

    [Fact]
    public void VolumetricCloudModel_HasPureDoubleAndDeterministicMathSignatures()
    {
        Type[] types =
        {
            typeof(VolumetricCloudModel),
            typeof(VolumetricCloudQualityConfig),
            typeof(CloudAdvectionOffsets),
            typeof(CloudDeckAltitudeState),
            typeof(VolumetricCloudShadowParams),
            typeof(CloudMorphologyParams),
        };

        foreach (Type t in types)
        {
            foreach (FieldInfo f in t.GetFields(BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static))
            {
                Assert.NotEqual(typeof(float), f.FieldType);
            }

            foreach (MethodInfo m in t.GetMethods(BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static | BindingFlags.DeclaredOnly))
            {
                Assert.NotEqual(typeof(float), m.ReturnType);
                foreach (ParameterInfo p in m.GetParameters())
                {
                    Assert.NotEqual(typeof(float), p.ParameterType);
                }

                MethodBody? body = m.GetMethodBody();
                if (body is not null)
                {
                    foreach (LocalVariableInfo local in body.LocalVariables)
                    {
                        Assert.NotEqual(typeof(float), local.LocalType);
                    }
                }
            }
        }
    }
}
