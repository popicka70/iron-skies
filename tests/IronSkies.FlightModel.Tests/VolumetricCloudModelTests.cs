using System;
using System.Reflection;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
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
        Assert.Equal(1, ultra.CheckerboardSize);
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

        Assert.True(double.IsFinite(sink));
        Assert.Equal(0L, advBytes);
        Assert.Equal(0L, altBytes);
        Assert.Equal(0L, qualBytes);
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
