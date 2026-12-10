using System;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class PilotGVisionTests
{
    [Theory]
    [InlineData(-1.5)]
    [InlineData(-1.0)]
    [InlineData(0.0)]
    [InlineData(0.5)]
    [InlineData(1.0)]
    [InlineData(2.5)]
    [InlineData(3.6)]
    public void NormalFlightEnvelope_IsStrictlyInvariantAndInactive(double normalG)
    {
        var model = new PilotGVisionModel();
        for (int i = 0; i < 600; i++)
        {
            PilotGVisionModel.PilotGVisionSample sample = model.Step(normalG, 1.0 / 60.0, inCockpit: true);
            Assert.False(sample.Active);
            Assert.Equal(0.0f, sample.GreyOut);
            Assert.Equal(0.0f, sample.Blackout);
            Assert.Equal(0.0f, sample.TunnelStrength);
            Assert.Equal(0.0f, sample.RedOut);
            Assert.Equal(0.0f, sample.PulsePhase);
        }

        Assert.Equal(0.0, model.PositiveDeficit);
        Assert.Equal(0.0, model.NegativeCongestion);
    }

    [Fact]
    public void NonFiniteAndInvalidInputs_AreClampedSafely()
    {
        var model = new PilotGVisionModel();

        double[] badG = { double.NaN, double.PositiveInfinity, double.NegativeInfinity };
        double[] badDt = { double.NaN, double.PositiveInfinity, double.NegativeInfinity, -1.0, 0.0 };

        foreach (double g in badG)
        {
            foreach (double dt in badDt)
            {
                PilotGVisionModel.PilotGVisionSample s = model.Step(g, dt, inCockpit: true);
                Assert.False(s.Active);
                Assert.Equal(0.0f, s.GreyOut);
                Assert.Equal(0.0f, s.Blackout);
                Assert.Equal(0.0f, s.TunnelStrength);
                Assert.Equal(0.0f, s.RedOut);
                Assert.True(float.IsFinite(s.PulsePhase));
            }
        }

        // Even while active, non-finite inputs must never poison internal state with NaN.
        for (int i = 0; i < 120; i++)
        {
            model.Step(6.5, 1.0 / 60.0, inCockpit: true);
        }

        PilotGVisionModel.PilotGVisionSample afterBad = model.Step(double.NaN, double.NaN, inCockpit: true);
        Assert.True(float.IsFinite(afterBad.GreyOut));
        Assert.True(float.IsFinite(afterBad.Blackout));
        Assert.True(float.IsFinite(afterBad.TunnelStrength));
        Assert.True(float.IsFinite(afterBad.RedOut));
        Assert.True(float.IsFinite(afterBad.PulsePhase));
        Assert.True(double.IsFinite(model.PositiveDeficit));
        Assert.True(double.IsFinite(model.NegativeCongestion));

        // Extreme finite G inputs clamp cleanly into [0, 1].
        var extremePos = new PilotGVisionModel();
        PilotGVisionModel.PilotGVisionSample posSample = default;
        for (int i = 0; i < 400; i++)
        {
            posSample = extremePos.Step(999.0, 0.5, inCockpit: true);
        }

        Assert.True(posSample.Active);
        Assert.InRange(posSample.GreyOut, 0.0f, 1.0f);
        Assert.InRange(posSample.Blackout, 0.0f, 1.0f);
        Assert.InRange(posSample.TunnelStrength, 0.0f, 1.0f);
        Assert.Equal(0.0f, posSample.RedOut);

        var extremeNeg = new PilotGVisionModel();
        PilotGVisionModel.PilotGVisionSample negSample = default;
        for (int i = 0; i < 400; i++)
        {
            negSample = extremeNeg.Step(-999.0, 0.5, inCockpit: true);
        }

        Assert.True(negSample.Active);
        Assert.Equal(0.0f, negSample.GreyOut);
        Assert.Equal(0.0f, negSample.Blackout);
        Assert.Equal(0.0f, negSample.TunnelStrength);
        Assert.InRange(negSample.RedOut, 0.0f, 1.0f);
    }

    [Fact]
    public void PositiveGProgression_GreyOutToTunnelToFullBlackout()
    {
        // Moderate +5.0 G: produces clear peripheral grey-out without deep blackout.
        var modModel = new PilotGVisionModel();
        PilotGVisionModel.PilotGVisionSample mod5g = default;
        for (int i = 0; i < 240; i++) // 4.0 s
        {
            mod5g = modModel.Step(5.0, 1.0 / 60.0, inCockpit: true);
        }

        Assert.True(mod5g.Active);
        Assert.InRange(mod5g.GreyOut, 0.35f, 0.85f);
        Assert.Equal(0.0f, mod5g.Blackout);
        Assert.InRange(mod5g.TunnelStrength, 0.05f, 0.35f);
        Assert.Equal(0.0f, mod5g.RedOut);

        // Sustained +7.2 G: deepens into pronounced radial blackout tunnel around central sight.
        var highModel = new PilotGVisionModel();
        PilotGVisionModel.PilotGVisionSample high7g = default;
        for (int i = 0; i < 240; i++) // 4.0 s
        {
            high7g = highModel.Step(7.2, 1.0 / 60.0, inCockpit: true);
        }

        Assert.True(high7g.Active);
        Assert.True(high7g.GreyOut > mod5g.GreyOut);
        Assert.InRange(high7g.TunnelStrength, 0.70f, 0.99f);
        Assert.InRange(high7g.Blackout, 0.45f, 0.88f);
        Assert.Equal(0.0f, high7g.RedOut);

        // Extreme sustained +9.0 G: full blackout.
        var extremeModel = new PilotGVisionModel();
        PilotGVisionModel.PilotGVisionSample extreme9g = default;
        for (int i = 0; i < 300; i++) // 5.0 s
        {
            extreme9g = extremeModel.Step(9.0, 1.0 / 60.0, inCockpit: true);
        }

        Assert.True(extreme9g.Active);
        Assert.Equal(1.0f, extreme9g.GreyOut);
        Assert.True(extreme9g.TunnelStrength >= 0.98f);
        Assert.True(extreme9g.Blackout >= 0.95f);
        Assert.True(extreme9g.Blackout > high7g.Blackout);
    }

    [Fact]
    public void NegativeGRedout_MonotonicOnsetBelowThreshold()
    {
        var neg25 = new PilotGVisionModel();
        var neg30 = new PilotGVisionModel();
        var neg40 = new PilotGVisionModel();

        PilotGVisionModel.PilotGVisionSample s25 = default;
        PilotGVisionModel.PilotGVisionSample s30 = default;
        PilotGVisionModel.PilotGVisionSample s40 = default;

        for (int i = 0; i < 240; i++) // 4.0 s
        {
            s25 = neg25.Step(-2.5, 1.0 / 60.0, inCockpit: true);
            s30 = neg30.Step(-3.0, 1.0 / 60.0, inCockpit: true);
            s40 = neg40.Step(-4.0, 1.0 / 60.0, inCockpit: true);
        }

        Assert.True(s25.Active);
        Assert.True(s30.Active);
        Assert.True(s40.Active);

        Assert.Equal(0.0f, s30.GreyOut);
        Assert.Equal(0.0f, s30.Blackout);
        Assert.Equal(0.0f, s30.TunnelStrength);

        Assert.InRange(s25.RedOut, 0.25f, 0.55f);
        Assert.InRange(s30.RedOut, 0.48f, 0.75f);
        Assert.InRange(s40.RedOut, 0.80f, 1.0f);
        Assert.True(s25.RedOut < s30.RedOut);
        Assert.True(s30.RedOut < s40.RedOut);
    }

    [Fact]
    public void UnloadingToOneG_RecoversSmoothlyToInactiveZero()
    {
        // Positive-G recovery.
        var posModel = new PilotGVisionModel();
        PilotGVisionModel.PilotGVisionSample peak = default;
        for (int i = 0; i < 180; i++) // 3.0 s at +7.2 G
        {
            peak = posModel.Step(7.2, 1.0 / 60.0, inCockpit: true);
        }

        Assert.True(peak.Active);
        Assert.True(peak.Blackout > 0.4f);

        // Immediately after unloading for one frame, still recovering smoothly (not an instant snap).
        PilotGVisionModel.PilotGVisionSample firstUnload = posModel.Step(1.0, 1.0 / 60.0, inCockpit: true);
        Assert.True(firstUnload.Active);
        Assert.True(firstUnload.Blackout < peak.Blackout);
        Assert.True(firstUnload.Blackout > 0.3f);

        // Monotonic decay back to strict zero within ~6 s.
        float prevDeficit = (float)posModel.PositiveDeficit;
        PilotGVisionModel.PilotGVisionSample finalPos = firstUnload;
        for (int i = 0; i < 420; i++)
        {
            finalPos = posModel.Step(1.0, 1.0 / 60.0, inCockpit: true);
            float curDeficit = (float)posModel.PositiveDeficit;
            Assert.True(curDeficit <= prevDeficit);
            prevDeficit = curDeficit;
        }

        Assert.False(finalPos.Active);
        Assert.Equal(0.0f, finalPos.GreyOut);
        Assert.Equal(0.0f, finalPos.Blackout);
        Assert.Equal(0.0f, finalPos.TunnelStrength);

        // Negative-G recovery.
        var negModel = new PilotGVisionModel();
        PilotGVisionModel.PilotGVisionSample negPeak = default;
        for (int i = 0; i < 180; i++)
        {
            negPeak = negModel.Step(-3.2, 1.0 / 60.0, inCockpit: true);
        }

        Assert.True(negPeak.Active);
        Assert.True(negPeak.RedOut > 0.5f);

        PilotGVisionModel.PilotGVisionSample negFirstUnload = negModel.Step(1.0, 1.0 / 60.0, inCockpit: true);
        Assert.True(negFirstUnload.Active);
        Assert.True(negFirstUnload.RedOut < negPeak.RedOut);

        PilotGVisionModel.PilotGVisionSample finalNeg = negFirstUnload;
        for (int i = 0; i < 360; i++)
        {
            finalNeg = negModel.Step(1.0, 1.0 / 60.0, inCockpit: true);
        }

        Assert.False(finalNeg.Active);
        Assert.Equal(0.0f, finalNeg.RedOut);
    }

    [Fact]
    public void NonCockpitAndReset_ClearImmediately()
    {
        var model = new PilotGVisionModel();
        for (int i = 0; i < 180; i++)
        {
            model.Step(7.5, 1.0 / 60.0, inCockpit: true);
        }

        Assert.True(model.PositiveDeficit > 0.5);

        // Leaving cockpit clears immediately even while still pulling 7.5 G.
        PilotGVisionModel.PilotGVisionSample exterior = model.Step(7.5, 1.0 / 60.0, inCockpit: false);
        Assert.False(exterior.Active);
        Assert.Equal(0.0f, exterior.GreyOut);
        Assert.Equal(0.0f, exterior.Blackout);
        Assert.Equal(0.0f, exterior.TunnelStrength);
        Assert.Equal(0.0f, exterior.RedOut);
        Assert.Equal(0.0, model.PositiveDeficit);
        Assert.Equal(0.0, model.NegativeCongestion);

        // Build negative-G redout, then Reset() must clear immediately.
        for (int i = 0; i < 180; i++)
        {
            model.Step(-3.5, 1.0 / 60.0, inCockpit: true);
        }

        Assert.True(model.NegativeCongestion > 0.5);
        model.Reset();
        Assert.Equal(0.0, model.PositiveDeficit);
        Assert.Equal(0.0, model.NegativeCongestion);

        PilotGVisionModel.PilotGVisionSample afterReset = model.Step(1.0, 1.0 / 60.0, inCockpit: true);
        Assert.False(afterReset.Active);
        Assert.Equal(0.0f, afterReset.RedOut);
    }

    [Fact]
    public void Step_IsBitDeterministicAcrossIdenticalTimelines()
    {
        var a = new PilotGVisionModel();
        var b = new PilotGVisionModel();

        double[] profile = { 1.0, 4.8, 7.2, 5.5, 1.0, -3.1, 1.0, 8.6, 2.0 };
        for (int seg = 0; seg < profile.Length; seg++)
        {
            double g = profile[seg];
            for (int tick = 0; tick < 60; tick++)
            {
                PilotGVisionModel.PilotGVisionSample sa = a.Step(g, 1.0 / 60.0, inCockpit: true);
                PilotGVisionModel.PilotGVisionSample sb = b.Step(g, 1.0 / 60.0, inCockpit: true);
                Assert.Equal(sa, sb);
            }
        }
    }

    [Fact]
    public void AllocationProbe_StepIsZeroAllocation()
    {
        var model = new PilotGVisionModel();
        float sink = 0.0f;

        // Warm up JIT cleanly before measuring allocations.
        for (int i = 0; i < 1024; i++)
        {
            double g = (i & 1) == 0 ? 7.0 : -3.0;
            var s = model.Step(g, 1.0 / 60.0, inCockpit: true);
            sink += s.GreyOut + s.Blackout + s.TunnelStrength + s.RedOut + s.PulsePhase;
        }
        model.Reset();

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 2000; i++)
            {
                double g = i < 700 ? 6.8 : i < 1200 ? 1.0 : -3.2;
                var s = model.Step(g, 1.0 / 60.0, inCockpit: true);
                sink += s.GreyOut + s.Blackout + s.TunnelStrength + s.RedOut + s.PulsePhase;
            }
            model.Reset();
        });

        Assert.Equal(0L, allocated);
        Assert.True(float.IsFinite(sink));
    }
}
