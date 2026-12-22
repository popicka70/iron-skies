using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class DetonationAudioSynthTests
{
    [Fact]
    public void SpeedOfSoundDelay_MatchesDistanceOver343()
    {
        var synth = new DetonationAudioSynth();
        var evt = new DetonationEvent(Vec3.Zero, 15.0, 68.0, WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, ImpactMediumKind.SoilGrass);
        DetonationFxProfile profile = DetonationFxModel.Compute(in evt, 0.65);

        double delay = synth.Trigger(in evt, in profile, new Vec3(686.0, 0.0, 0.0), Vec3.UnitX);
        Assert.InRange(delay, 1.98, 2.02);

        // Before arrival (~1.9 s) output is strictly silent.
        float peakEarly = 0.0f;
        for (int i = 0; i < (int)(DetonationAudioSynth.Rate * 1.9); i++)
        {
            synth.Next(out float l, out float r);
            peakEarly = System.Math.Max(peakEarly, System.Math.Max(System.Math.Abs(l), System.Math.Abs(r)));
        }
        Assert.Equal(0.0f, peakEarly);

        // Immediately after arrival (2.0..2.5 s) output is non-zero, finite, and panned right.
        float sumL = 0.0f, sumR = 0.0f;
        for (int i = 0; i < (int)(DetonationAudioSynth.Rate * 0.5); i++)
        {
            synth.Next(out float l, out float r);
            Assert.True(float.IsFinite(l) && float.IsFinite(r));
            sumL += l * l;
            sumR += r * r;
        }
        Assert.True(sumR > 0.01f);
        Assert.True(sumR > sumL * 4.0f, "Expected sound panned strongly to the right");
    }

    [Fact]
    public void Next_AllocatesZeroBytesAndTerminatesCleanly()
    {
        var synth = new DetonationAudioSynth();
        var evt = new DetonationEvent(Vec3.Zero, 22.0, 204.0, WarheadClass.MediumCapacity, ExplosiveFillerKind.Amatol, ImpactMediumKind.Water);
        DetonationFxProfile profile = DetonationFxModel.Compute(in evt, 0.8);
        synth.Trigger(in evt, in profile, new Vec3(50.0, 0.0, 0.0), Vec3.UnitX);
        synth.Next(out _, out _);

        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < DetonationAudioSynth.Rate * 6; i++)
        {
            synth.Next(out float l, out float r);
            Assert.True(System.Math.Abs(l) <= 1.0f && System.Math.Abs(r) <= 1.0f);
        }
        long after = GC.GetAllocatedBytesForCurrentThread();
        Assert.Equal(0L, after - before);
        Assert.False(synth.IsActive);
    }

    [Fact]
    public void FarEventBeyondMaxRange_IsCulled()
    {
        var synth = new DetonationAudioSynth();
        var evt = new DetonationEvent(Vec3.Zero, 15.0, 68.0);
        DetonationFxProfile profile = DetonationFxModel.Compute(in evt, 0.65);
        double delay = synth.Trigger(in evt, in profile, new Vec3(15_000.0, 0.0, 0.0), Vec3.UnitX);
        Assert.True(delay < 0.0);
        Assert.False(synth.IsActive);
    }

    [Fact]
    public void HeBlastShockFront_PeaksWithinFirstFewMillisecondsAndDominatesTail()
    {
        var gp500 = MakeGp500();
        double[] mono = RenderFromArrival(gp500, 300.0, cockpit: false, canopyOpen: 1.0, seconds: 2.5);

        int n60 = (int)(DetonationAudioSynth.Rate * 0.060);
        int n150 = (int)(DetonationAudioSynth.Rate * 0.150);
        int t0 = (int)(DetonationAudioSynth.Rate * 0.250);
        int t1 = (int)(DetonationAudioSynth.Rate * 2.000);

        double posPeak = double.MinValue;
        double negPeak = double.MaxValue;
        int peakIdx = 0;
        double absPeak = 0.0;
        for (int i = 0; i < n60; i++)
        {
            double s = mono[i];
            if (s > posPeak) posPeak = s;
            if (s < negPeak) negPeak = s;
            if (System.Math.Abs(s) > absPeak)
            {
                absPeak = System.Math.Abs(s);
                peakIdx = i;
            }
        }

        double peakTimeMs = peakIdx * 1000.0 / DetonationAudioSynth.Rate;
        Assert.InRange(peakTimeMs, 0.2, 4.0);
        Assert.True(posPeak > 0.35, $"Expected strong Friedlander positive shock front, got {posPeak:F3}");
        Assert.True(negPeak < -0.08, $"Expected negative rarefaction trough, got {negPeak:F3}");
        Assert.True(posPeak > System.Math.Abs(negPeak) * 1.35,
            $"Expected asymmetric positive shock > negative trough (pos={posPeak:F3}, neg={negPeak:F3})");

        double rmsEarly = Rms(mono, 0, n150);
        double rmsTail = Rms(mono, t0, t1);
        double earlyOverTailDb = 20.0 * System.Math.Log10(rmsEarly / System.Math.Max(rmsTail, 1e-9));
        Assert.True(earlyOverTailDb >= 8.0, $"Expected early shock to dominate tail by >= 8 dB, got {earlyOverTailDb:F1} dB");
    }

    [Fact]
    public void HeBlastSpectrum_DominatedByLowBlastEnergyWithNoBroadbandHiss()
    {
        var gp500 = MakeGp500();
        double[] mono = RenderFromArrival(gp500, 300.0, cockpit: false, canopyOpen: 1.0, seconds: 2.5);

        int n150 = (int)(DetonationAudioSynth.Rate * 0.150);
        int t0 = (int)(DetonationAudioSynth.Rate * 0.250);
        int t1 = (int)(DetonationAudioSynth.Rate * 2.000);

        double earlyLowVsHiss = BandRatioDb(mono, 0, n150, 20.0, 350.0, 2500.0, 10000.0);
        double tailLowVsHiss = BandRatioDb(mono, t0, t1, 20.0, 350.0, 2500.0, 10000.0);

        Assert.True(earlyLowVsHiss >= 12.0, $"Expected early low-vs-hiss >= +12 dB, got {earlyLowVsHiss:F1} dB");
        Assert.True(tailLowVsHiss >= 25.0, $"Expected tail low-vs-hiss >= +25 dB, got {tailLowVsHiss:F1} dB");
    }

    [Fact]
    public void DistanceAttenuation_RollsOffHighFrequenciesAndOverallLevel()
    {
        var gp500 = MakeGp500();
        double[] dists = [80.0, 300.0, 1000.0, 3500.0];
        double prevPeak = double.PositiveInfinity;
        double prevLowVsHiss = double.NegativeInfinity;
        int n150 = (int)(DetonationAudioSynth.Rate * 0.150);

        foreach (double d in dists)
        {
            double[] mono = RenderFromArrival(gp500, d, cockpit: false, canopyOpen: 1.0, seconds: 0.4);
            double peak = Peak(mono);
            double lowVsHiss = BandRatioDb(mono, 0, n150, 20.0, 350.0, 2500.0, 10000.0);
            Assert.True(peak < prevPeak, $"Expected peak at {d} m ({peak:F4}) < previous ({prevPeak:F4})");
            Assert.True(lowVsHiss > prevLowVsHiss,
                $"Expected HF rolloff to increase LowVsHiss at {d} m ({lowVsHiss:F1} dB) > previous ({prevLowVsHiss:F1} dB)");
            prevPeak = peak;
            prevLowVsHiss = lowVsHiss;
        }
    }

    [Fact]
    public void YieldScaling_Cookie4000HasDeeperSpectrumAndLongerBlastThanSc50()
    {
        var sc50 = new DetonationEvent(Vec3.Zero, 10.0, 25.0, WarheadClass.GeneralPurpose, ExplosiveFillerKind.Aluminized, ImpactMediumKind.SoilGrass);
        var hc4000 = new DetonationEvent(Vec3.Zero, 42.0, 1360.0, WarheadClass.HighCapacity, ExplosiveFillerKind.Amatol, ImpactMediumKind.SoilGrass);

        double[] sSmall = RenderFromArrival(sc50, 300.0, cockpit: false, canopyOpen: 1.0, seconds: 5.5);
        double[] sLarge = RenderFromArrival(hc4000, 300.0, cockpit: false, canopyOpen: 1.0, seconds: 5.5);

        int n150 = (int)(DetonationAudioSynth.Rate * 0.150);
        double centSmall = SpectralCentroid(sSmall, 0, n150, 20.0, 4000.0);
        double centLarge = SpectralCentroid(sLarge, 0, n150, 20.0, 4000.0);
        Assert.True(centLarge < centSmall * 0.70,
            $"Expected HC-4000 centroid ({centLarge:F0} Hz) markedly below SC-50 ({centSmall:F0} Hz)");

        double lateSmall = Rms(sSmall, (int)(DetonationAudioSynth.Rate * 2.5), (int)(DetonationAudioSynth.Rate * 4.0));
        double lateLarge = Rms(sLarge, (int)(DetonationAudioSynth.Rate * 2.5), (int)(DetonationAudioSynth.Rate * 4.0));
        Assert.True(lateLarge > lateSmall * 2.5,
            $"Expected HC-4000 late rumble ({lateLarge:F4}) > 2.5x SC-50 ({lateSmall:F4})");
    }

    [Fact]
    public void ClosedCanopy_AppliesPhysicalLowPassWhileTransmittingBlastThump()
    {
        var gp500 = MakeGp500();
        double[] closed = RenderFromArrival(gp500, 300.0, cockpit: true, canopyOpen: 0.0, seconds: 0.25);
        double[] open = RenderFromArrival(gp500, 300.0, cockpit: true, canopyOpen: 1.0, seconds: 0.25);

        int n150 = (int)(DetonationAudioSynth.Rate * 0.150);
        double lowOpen = BandPower(open, 0, n150, 30.0, 180.0);
        double lowClosed = BandPower(closed, 0, n150, 30.0, 180.0);
        double hfOpen = BandPower(open, 0, n150, 2000.0, 10000.0);
        double hfClosed = BandPower(closed, 0, n150, 2000.0, 10000.0);

        double lowAttenDb = 10.0 * System.Math.Log10(lowOpen / System.Math.Max(lowClosed, 1e-18));
        double hfAttenDb = 10.0 * System.Math.Log10(hfOpen / System.Math.Max(hfClosed, 1e-18));
        Assert.True(hfAttenDb - lowAttenDb >= 12.0,
            $"Expected closed canopy to attenuate HF by >=12 dB more than low blast (hfAtten={hfAttenDb:F1} dB, lowAtten={lowAttenDb:F1} dB)");
    }

    [Fact]
    public void WarheadAndMediumSignatures_AreAcousticallyDistinctAndStickIsHeadroomSafe()
    {
        var soil = MakeGp500();
        var buried = new DetonationEvent(Vec3.Zero, 15.0, 68.0, WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, ImpactMediumKind.SoilGrass, IsBuriedOrInterior: true);
        var water = new DetonationEvent(Vec3.Zero, 15.0, 68.0, WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, ImpactMediumKind.Water);
        var fuel = new DetonationEvent(Vec3.Zero, 12.0, 0.0, WarheadClass.FuelTank, ExplosiveFillerKind.HydrocarbonFuel, ImpactMediumKind.SoilGrass, FuelMassKg: 180.0, EventKind: DetonationEventKind.FuelDeflagration);

        double[] sSoil = RenderFromArrival(soil, 250.0, cockpit: false, canopyOpen: 1.0, seconds: 2.2);
        double[] sBuried = RenderFromArrival(buried, 250.0, cockpit: false, canopyOpen: 1.0, seconds: 2.2);
        double[] sWater = RenderFromArrival(water, 250.0, cockpit: false, canopyOpen: 1.0, seconds: 2.2);
        double[] sFuel = RenderFromArrival(fuel, 200.0, cockpit: false, canopyOpen: 1.0, seconds: 2.2);

        int n150 = (int)(DetonationAudioSynth.Rate * 0.150);
        double soilLowVsHiss = BandRatioDb(sSoil, 0, n150, 20.0, 350.0, 2500.0, 10000.0);
        double buriedLowVsHiss = BandRatioDb(sBuried, 0, n150, 20.0, 350.0, 2500.0, 10000.0);
        Assert.True(buriedLowVsHiss > soilLowVsHiss + 10.0,
            $"Expected buried blast ({buriedLowVsHiss:F1} dB) markedly more muffled than surface HE ({soilLowVsHiss:F1} dB)");

        // Fuel deflagration must peak slowly (> 80 ms whoomp), unlike HE shock (< 4 ms).
        int n500 = (int)(DetonationAudioSynth.Rate * 0.500);
        int fuelPeakIdx = 0;
        double fuelPeak = 0.0;
        for (int i = 0; i < n500; i++)
        {
            double a = System.Math.Abs(sFuel[i]);
            if (a > fuelPeak)
            {
                fuelPeak = a;
                fuelPeakIdx = i;
            }
        }
        double fuelPeakMs = fuelPeakIdx * 1000.0 / DetonationAudioSynth.Rate;
        Assert.True(fuelPeakMs > 80.0, $"Expected slow fuel deflagration peak > 80 ms, got {fuelPeakMs:F1} ms");

        // Water plume tail carries noticeably more 250-900 Hz surge/rain energy than dry soil.
        int t0 = (int)(DetonationAudioSynth.Rate * 0.700);
        int t1 = (int)(DetonationAudioSynth.Rate * 2.000);
        double waterMidTail = BandPower(sWater, t0, t1, 250.0, 900.0);
        double soilMidTail = BandPower(sSoil, t0, t1, 250.0, 900.0);
        Assert.True(waterMidTail > soilMidTail * 4.0,
            $"Expected water splash/rain tail ({waterMidTail:E2}) > 4x soil ({soilMidTail:E2})");

        // 12-bomb stick stays strictly bounded and allocates zero bytes in the audio hot loop.
        DetonationAudioSynth synth = null!;
        DetonationEvent stick = soil;
        DetonationFxProfile profile = DetonationFxModel.Compute(in stick, 0.65);
        long allocated = AllocationProbe.MinAllocatedBytes(() => synth = new DetonationAudioSynth(), () =>
        {
            for (int k = 0; k < 12; k++)
            {
                double pan = -0.8 + 1.6 * k / 11.0;
                double dist = 280.0 + 15.0 * k;
                var rel = new Vec3(dist * pan, 0.0, dist * System.Math.Sqrt(1.0 - pan * pan));
                synth.Trigger(in stick, in profile, rel, Vec3.UnitX);
            }
            for (int i = 0; i < DetonationAudioSynth.Rate * 2; i++)
            {
                synth.Next(out float l, out float r);
                Assert.True(float.IsFinite(l) && float.IsFinite(r));
                Assert.True(System.Math.Abs(l) <= 1.0f && System.Math.Abs(r) <= 1.0f);
            }
        });
        Assert.Equal(0L, allocated);
    }

    private static DetonationEvent MakeGp500() =>
        new(Vec3.Zero, 15.0, 68.0, WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, ImpactMediumKind.SoilGrass);

    private static double[] RenderFromArrival(
        in DetonationEvent evt,
        double distM,
        bool cockpit,
        double canopyOpen,
        double seconds)
    {
        var synth = new DetonationAudioSynth();
        synth.SetListenerContext(cockpit, canopyOpen);
        DetonationFxProfile profile = DetonationFxModel.Compute(in evt, 0.65);
        double delaySec = synth.Trigger(in evt, in profile, new Vec3(0.0, 0.0, distM), Vec3.UnitX);
        int skip = delaySec > 0.0 ? (int)System.Math.Floor(delaySec * DetonationAudioSynth.Rate) : 0;
        for (int i = 0; i < skip; i++)
        {
            synth.Next(out _, out _);
        }

        // Wait up to 3 samples for the exact first non-silent arrival sample.
        int frames = (int)System.Math.Round(seconds * DetonationAudioSynth.Rate);
        double[] buf = new double[frames];
        int written = 0;
        bool started = false;
        for (int guard = 0; guard < frames + 16 && written < frames; guard++)
        {
            synth.Next(out float l, out float r);
            double m = 0.5 * (l + r);
            if (!started)
            {
                if (System.Math.Abs(m) < 1e-6) continue;
                started = true;
            }
            buf[written++] = m;
        }
        return buf;
    }

    private static double Rms(double[] x, int start, int end)
    {
        double sum = 0.0;
        int n = System.Math.Max(1, end - start);
        for (int i = start; i < end; i++) sum += x[i] * x[i];
        return System.Math.Sqrt(sum / n);
    }

    private static double Peak(double[] x)
    {
        double p = 0.0;
        for (int i = 0; i < x.Length; i++) p = System.Math.Max(p, System.Math.Abs(x[i]));
        return p;
    }

    private static double BandRatioDb(
        double[] x, int start, int end,
        double lo0, double lo1, double hi0, double hi1)
    {
        double pLo = BandPower(x, start, end, lo0, lo1);
        double pHi = BandPower(x, start, end, hi0, hi1);
        return 10.0 * System.Math.Log10(System.Math.Max(pLo, 1e-18) / System.Math.Max(pHi, 1e-18));
    }

    private static double BandPower(double[] x, int start, int end, double fMin, double fMax)
    {
        int n = end - start;
        if (n <= 8) return 0.0;
        int bins = 24;
        double powerSum = 0.0;
        double log0 = System.Math.Log(fMin);
        double log1 = System.Math.Log(fMax);
        for (int b = 0; b < bins; b++)
        {
            double f = System.Math.Exp(log0 + (log1 - log0) * (b + 0.5) / bins);
            double df = System.Math.Exp(log0 + (log1 - log0) * (b + 1.0) / bins)
                - System.Math.Exp(log0 + (log1 - log0) * b / bins);
            powerSum += GoertzelPower(x, start, n, f) * df;
        }
        return powerSum;
    }

    private static double SpectralCentroid(double[] x, int start, int end, double fMin, double fMax)
    {
        int n = end - start;
        int bins = 36;
        double num = 0.0;
        double den = 0.0;
        double log0 = System.Math.Log(fMin);
        double log1 = System.Math.Log(fMax);
        for (int b = 0; b < bins; b++)
        {
            double f = System.Math.Exp(log0 + (log1 - log0) * (b + 0.5) / bins);
            double df = System.Math.Exp(log0 + (log1 - log0) * (b + 1.0) / bins)
                - System.Math.Exp(log0 + (log1 - log0) * b / bins);
            double p = GoertzelPower(x, start, n, f) * df;
            num += f * p;
            den += p;
        }
        return den > 1e-18 ? num / den : 0.0;
    }

    private static double GoertzelPower(double[] x, int start, int n, double freqHz)
    {
        double w = System.Math.Tau * freqHz / DetonationAudioSynth.Rate;
        double coeff = 2.0 * System.Math.Cos(w);
        double s1 = 0.0;
        double s2 = 0.0;
        double winScale = System.Math.Tau / System.Math.Max(1, n - 1);
        for (int i = 0; i < n; i++)
        {
            double hann = 0.5 - 0.5 * System.Math.Cos(i * winScale);
            double s0 = x[start + i] * hann + coeff * s1 - s2;
            s2 = s1;
            s1 = s0;
        }
        return (s1 * s1 + s2 * s2 - coeff * s1 * s2) / (n * (double)n);
    }
}
