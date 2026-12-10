using System;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class TurbulentFireFxTests
{
    [Fact]
    public void SmokeUnderGlow_RestrainedAtDayDramaticAtNightAndZeroWhenIdleOrHigh()
    {
        // Idle / non-finite fire intensity or aloft puffs produce strictly 0 under-glow.
        Assert.Equal(0.0f, TurbulentFireFxModel.ComputeSmokeUnderGlow(-8.0f, 0.0f, 0.05f));
        Assert.Equal(0.0f, TurbulentFireFxModel.ComputeSmokeUnderGlow(-8.0f, -0.4f, 0.05f));
        Assert.Equal(0.0f, TurbulentFireFxModel.ComputeSmokeUnderGlow(-8.0f, float.NaN, 0.05f));
        Assert.Equal(0.0f, TurbulentFireFxModel.ComputeSmokeUnderGlow(-8.0f, 1.0f, 0.90f));
        Assert.Equal(0.0f, TurbulentFireFxModel.ComputeSmokeUnderGlow(-8.0f, 1.0f, 1.0f));
        Assert.Equal(0.0f, TurbulentFireFxModel.ComputeSmokeUnderGlow(-8.0f, 1.0f, float.NaN));

        // Midday (+5 deg .. +60 deg, NaN) stays restrained (<= DayMaxUnderGlow) so daytime smoke stays dark soot.
        foreach (float elev in new[] { 5.0f, 18.0f, 45.0f, 80.0f, float.NaN })
        {
            float dayThroat = TurbulentFireFxModel.ComputeSmokeUnderGlow(elev, 1.0f, 0.04f);
            Assert.True(dayThroat >= 0.0f && dayThroat <= TurbulentFireFxModel.DayMaxUnderGlow + 1e-4f,
                $"Midday throat under-glow too high at {elev} deg: {dayThroat}");
            Assert.Equal(0.0f, TurbulentFireFxModel.ComputeSmokeUnderGlow(elev, 1.0f, 0.30f));
        }

        // Monotonic ramp from midday (+5 deg) down through dusk (0 deg) to full night (-6 deg).
        float[] elevations = [5.0f, 3.0f, 1.0f, 0.0f, -2.0f, -4.0f, -5.0f, -8.0f];
        float prev = -1.0f;
        foreach (float elev in elevations)
        {
            float glow = TurbulentFireFxModel.ComputeSmokeUnderGlow(elev, 1.0f, 0.06f);
            Assert.True(float.IsFinite(glow) && glow >= 0.0f && glow <= TurbulentFireFxModel.MaxUnderGlow);
            Assert.True(glow >= prev, $"Under-glow not monotonic at {elev} deg: {glow} < {prev}");
            prev = glow;
        }

        float middayGlow = TurbulentFireFxModel.ComputeSmokeUnderGlow(35.0f, 1.0f, 0.05f);
        float nightGlow = TurbulentFireFxModel.ComputeSmokeUnderGlow(-8.0f, 1.0f, 0.05f);
        Assert.True(nightGlow > middayGlow * 4.0f,
            $"Night throat under-glow ({nightGlow}) should be dramatically brighter than midday ({middayGlow})");
    }

    [Fact]
    public void FlameTongues_GroundedVerticalAspectAndPerSeedDecorrelated()
    {
        var primary = TurbulentFireFxModel.ComputeFlameTongue(
            emitterScale: 1.15f, buildingTopHeightM: 9.0f, sunElevationDeg: -6.0f,
            seed01: 0.23f, timeSec: 4.5, isDetonation: false, tongueLayer: 0);
        var secondary = TurbulentFireFxModel.ComputeFlameTongue(
            emitterScale: 1.15f, buildingTopHeightM: 9.0f, sunElevationDeg: -6.0f,
            seed01: 0.23f, timeSec: 4.5, isDetonation: false, tongueLayer: 1);
        var neighbor = TurbulentFireFxModel.ComputeFlameTongue(
            emitterScale: 1.15f, buildingTopHeightM: 9.0f, sunElevationDeg: -6.0f,
            seed01: 0.71f, timeSec: 4.5, isDetonation: false, tongueLayer: 0);

        AssertFiniteFlame(primary);
        AssertFiniteFlame(secondary);
        AssertFiniteFlame(neighbor);

        // Tall flame tongues (Height > Width), never circular blobs.
        Assert.True(primary.HeightM > primary.WidthM * 1.15f,
            $"Expected vertical flame aspect, got {primary.WidthM}x{primary.HeightM}");
        Assert.True(secondary.WidthM < primary.WidthM);

        // Grounded inside rubble footprint: bottom edge sits near ground/rubble level, not floating high.
        float bottomY = primary.CenterOffsetYM - primary.HeightM * 0.5f;
        Assert.True(bottomY <= 3.5f, $"Flame tongue bottom floats too high: {bottomY} m");

        // Distinct seeds yield distinct phase seeds & intensity flicker.
        Assert.NotEqual(primary.PhaseSeed, secondary.PhaseSeed);
        Assert.NotEqual(primary.PhaseSeed, neighbor.PhaseSeed);

        // Zero / negative / NaN scale turns flame off cleanly.
        Assert.False(TurbulentFireFxModel.ComputeFlameTongue(0.0f, 8.0f, -6.0f, 0.2f, 1.0).Active);
        Assert.False(TurbulentFireFxModel.ComputeFlameTongue(float.NaN, 8.0f, -6.0f, 0.2f, 1.0).Active);
    }

    [Fact]
    public void DetonationFireball_PeaksEarlyAndDecaysSmoothlyToOff()
    {
        var early = TurbulentFireFxModel.ComputeFlameTongue(
            emitterScale: 1.0f, buildingTopHeightM: 0.0f, sunElevationDeg: 0.0f,
            seed01: 0.42f, timeSec: 1.0, isDetonation: true, detonationAgeFrac: 0.08f);
        var mid = TurbulentFireFxModel.ComputeFlameTongue(
            emitterScale: 1.0f, buildingTopHeightM: 0.0f, sunElevationDeg: 0.0f,
            seed01: 0.42f, timeSec: 1.0, isDetonation: true, detonationAgeFrac: 0.55f);
        var late = TurbulentFireFxModel.ComputeFlameTongue(
            emitterScale: 1.0f, buildingTopHeightM: 0.0f, sunElevationDeg: 0.0f,
            seed01: 0.42f, timeSec: 1.0, isDetonation: true, detonationAgeFrac: 0.92f);
        var done = TurbulentFireFxModel.ComputeFlameTongue(
            emitterScale: 1.0f, buildingTopHeightM: 0.0f, sunElevationDeg: 0.0f,
            seed01: 0.42f, timeSec: 1.0, isDetonation: true, detonationAgeFrac: 1.0f);

        AssertFiniteFlame(early);
        AssertFiniteFlame(mid);
        AssertFiniteFlame(late);
        Assert.True(early.Active && mid.Active && late.Active);
        Assert.False(done.Active);
        Assert.True(early.Intensity > mid.Intensity && mid.Intensity > late.Intensity);

        // Detonation smoke under-glow decays smoothly as the fireball cools.
        float ugEarly = TurbulentFireFxModel.ComputeDetonationSmokeUnderGlow(-3.0f, 0.3f, 0.06f);
        float ugMid = TurbulentFireFxModel.ComputeDetonationSmokeUnderGlow(-3.0f, 2.2f, 0.06f);
        float ugDone = TurbulentFireFxModel.ComputeDetonationSmokeUnderGlow(-3.0f, 5.0f, 0.06f);
        Assert.True(ugEarly > ugMid && ugMid > 0.0f);
        Assert.Equal(0.0f, ugDone);
    }

    [Fact]
    public void SteadySmokePlume_CohesiveOverlappingSpacingAndFiniteBounds()
    {
        const int steps = 18;
        float prevRise = -1.0f;
        float prevScale = 0.0f;

        for (int k = 0; k < steps; k++)
        {
            var puff = TurbulentFireFxModel.ComputeSteadySmokePuff(
                puffIndex: k, totalPuffs: steps, emitterScale: 1.15f,
                baseHeightM: 4.5f, columnHeightM: 120.0f, seed01: 0.0f, timeSec: 0.0,
                windEastMs: 4.8f, windNorthMs: 1.9f, activeFire: true, isRichPlume: false,
                sunElevationDeg: -6.0f);

            Assert.True(float.IsFinite(puff.RiseM) && puff.RiseM >= 4.5f);
            Assert.True(float.IsFinite(puff.DriftEastM) && float.IsFinite(puff.DriftNorthM));
            Assert.True(float.IsFinite(puff.ScaleM) && puff.ScaleM >= 5.0f && puff.ScaleM <= 150.0f);
            Assert.True(puff.ShaderAge >= 0.0f && puff.ShaderAge <= 1.0f);
            Assert.True(puff.Opacity > 0.0f && puff.Opacity <= 1.0f);
            Assert.True(puff.UnderGlow >= 0.0f && puff.UnderGlow <= TurbulentFireFxModel.MaxUnderGlow);

            // Adjacent puffs in the lower column overlap cleanly (spacing < average diameter)
            // so the plume reads as a continuous billowing column, never discrete stacked spheres.
            if (k > 0 && k <= steps / 2)
            {
                float verticalGap = puff.RiseM - prevRise;
                float avgDiameter = 0.5f * (puff.ScaleM + prevScale);
                Assert.True(verticalGap < avgDiameter * 0.72f,
                    $"Puff {k} gap ({verticalGap:F2} m) too wide vs avg diameter ({avgDiameter:F2} m)");
            }

            prevRise = puff.RiseM;
            prevScale = puff.ScaleM;
        }

        // Smouldering plumes have strictly 0 under-glow even at night.
        var smoulder = TurbulentFireFxModel.ComputeSteadySmokePuff(
            0, 10, 1.0f, 3.0f, 80.0f, 0.1f, 0.0, 4.0f, 1.0f,
            activeFire: false, isRichPlume: false, sunElevationDeg: -8.0f);
        Assert.Equal(0.0f, smoulder.UnderGlow);

        // Edge-case NaN/Inf inputs remain finite and bounded.
        var edge = TurbulentFireFxModel.ComputeSteadySmokePuff(
            -5, 0, float.NaN, float.PositiveInfinity, float.NegativeInfinity,
            float.NaN, double.NaN, float.PositiveInfinity, float.NaN,
            activeFire: true, isRichPlume: true, sunElevationDeg: float.NaN);
        Assert.True(float.IsFinite(edge.RiseM) && float.IsFinite(edge.DriftEastM)
            && float.IsFinite(edge.DriftNorthM) && float.IsFinite(edge.ScaleM)
            && float.IsFinite(edge.UnderGlow));
    }

    [Fact]
    public void SteadyStateEvaluation_ZeroHeapAllocations()
    {
        float sink = 0.0f;

        void RunPass()
        {
            for (int i = 0; i < 64; i++)
            {
                float elev = -8.0f + i * 0.25f;
                double t = i * 0.033;
                float seed = (i % 19) / 19.0f;
                var flame = TurbulentFireFxModel.ComputeFlameTongue(
                    1.2f, 8.0f, elev, seed, t, isDetonation: (i & 7) == 0,
                    detonationAgeFrac: (i % 10) * 0.09f, tongueLayer: i % 3);
                var puff = TurbulentFireFxModel.ComputeSteadySmokePuff(
                    i % 18, 18, 1.2f, 4.0f, 130.0f, seed, t, 4.5f, 1.8f,
                    activeFire: (i & 1) == 0, isRichPlume: (i & 3) == 0, elev);
                float detUg = TurbulentFireFxModel.ComputeDetonationSmokeUnderGlow(
                    elev, (i % 10) * 0.4f, (i % 10) * 0.08f);
                sink += flame.HeightM + flame.Intensity + puff.RiseM + puff.UnderGlow + detUg;
            }
        }

        // Warm up JIT.
        RunPass();

        long allocated = AllocationProbe.MinAllocatedBytes(RunPass);
        Assert.Equal(0L, allocated);
        Assert.True(float.IsFinite(sink));
    }

    private static void AssertFiniteFlame(TurbulentFireFxModel.FlameTongueSample s)
    {
        Assert.True(float.IsFinite(s.WidthM) && s.WidthM >= 0.0f && s.WidthM <= 50.0f);
        Assert.True(float.IsFinite(s.HeightM) && s.HeightM >= 0.0f && s.HeightM <= 90.0f);
        Assert.True(float.IsFinite(s.AspectStretch)
            && s.AspectStretch >= TurbulentFireFxModel.MinFlameAspectStretch
            && s.AspectStretch <= TurbulentFireFxModel.MaxFlameAspectStretch);
        Assert.True(float.IsFinite(s.Intensity) && s.Intensity >= 0.0f && s.Intensity <= 1.6f);
        Assert.True(float.IsFinite(s.EmberDensity) && s.EmberDensity >= 0.0f && s.EmberDensity <= 1.5f);
        Assert.True(float.IsFinite(s.CenterOffsetYM) && s.CenterOffsetYM >= 0.0f && s.CenterOffsetYM <= 80.0f);
    }
}
