using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public sealed class TelemetryGraphModelTests
{
    [Fact]
    public void RingBuffer_WrapsAroundAndPreservesChronologicalOrder()
    {
        var model = new TelemetryGraphModel();
        Assert.Equal(TelemetryGraphModel.DefaultCapacity, model.Capacity);
        Assert.Equal(0, model.Count);

        AircraftDefinition def = AircraftDefinition.TrainingAircraft;
        var state = AircraftState.CreateAirborne(def, altitudeMeters: 1500.0, speedMs: 120.0);

        const int total = 250;
        for (int i = 0; i < total; i++)
        {
            var timing = new FrameTimingSample(
                FrameTimeMs: 1.0 + i,
                ActiveChunks: 100 + i,
                GcPauseMs: i * 0.1);
            model.PushSample(state, in timing);
        }

        Assert.Equal(TelemetryGraphModel.DefaultCapacity, model.Count);
        Assert.Equal(total, model.TotalSamplesPushed);

        int oldestExpectedIndex = total - TelemetryGraphModel.DefaultCapacity; // 70
        Assert.Equal(1.0 + oldestExpectedIndex, model.GetSample(TelemetryChannel.FrameTimeMs, 0), 6);
        Assert.Equal(1.0 + (total - 1), model.GetSample(TelemetryChannel.FrameTimeMs, model.Count - 1), 6);
        Assert.Equal(100 + oldestExpectedIndex, model.GetSample(TelemetryChannel.ActiveChunks, 0), 6);
        Assert.Equal(100 + (total - 1), model.GetSample(TelemetryChannel.ActiveChunks, model.Count - 1), 6);

        Span<double> copy = stackalloc double[TelemetryGraphModel.DefaultCapacity];
        int copied = model.CopySamples(TelemetryChannel.FrameTimeMs, copy);
        Assert.Equal(TelemetryGraphModel.DefaultCapacity, copied);
        for (int i = 0; i < copied; i++)
        {
            Assert.Equal(1.0 + oldestExpectedIndex + i, copy[i], 6);
        }

        model.Clear();
        Assert.Equal(0, model.Count);
        Assert.Equal(0, model.TotalSamplesPushed);
        TelemetrySeriesStats empty = model.GetStats(TelemetryChannel.FrameTimeMs);
        Assert.Equal(0, empty.Count);
        Assert.Equal(0.0, empty.Current);
        Assert.Equal(0.0, empty.Min);
        Assert.Equal(0.0, empty.Max);
        Assert.Equal(0.0, empty.P95);
    }

    [Fact]
    public void Statistics_ComputesCurrentMinMaxAndP95Accurately()
    {
        var model = new TelemetryGraphModel();
        AircraftDefinition def = AircraftDefinition.TrainingAircraft;
        var state = AircraftState.CreateAirborne(def, altitudeMeters: 1000.0, speedMs: 110.0);

        // Push 1..100 in shuffled order (alternating ends) so sorting is exercised.
        for (int i = 0; i < 50; i++)
        {
            double low = 1.0 + i;
            double high = 100.0 - i;
            model.PushSample(state, new FrameTimingSample(FrameTimeMs: low, ActiveChunks: 400));
            model.PushSample(state, new FrameTimingSample(FrameTimeMs: high, ActiveChunks: 400));
        }

        TelemetrySeriesStats stats = model.GetStats(TelemetryChannel.FrameTimeMs);
        Assert.Equal(100, stats.Count);
        Assert.Equal(51.0, stats.Current, 6);
        Assert.Equal(1.0, stats.Min, 6);
        Assert.Equal(100.0, stats.Max, 6);
        // Linear interpolation at 0.95 * (100 - 1) = 94.05 -> 95.05 on 1..100.
        Assert.Equal(95.05, stats.P95, 6);
    }

    [Fact]
    public void ConversionsAndAutoRange_MatchExpectedUnitsAndReferenceLines()
    {
        var model = new TelemetryGraphModel();
        AircraftDefinition def = AircraftDefinition.TrainingAircraft;
        var state = AircraftState.CreateAirborne(def, altitudeMeters: 1000.0, speedMs: 100.0);
        state.VelocityEnu = new Vec3(100.0, 0.0, 10.0); // +10 m/s climb -> +1968.5 ft/min
        state.AngularVelocityBody = new Vec3(
            0.5 * DeterministicMath.DegToRad * 40.0,   // +20 deg/s roll
            -15.0 * DeterministicMath.DegToRad,        // -15 deg/s pitch
            5.0 * DeterministicMath.DegToRad);         // +5 deg/s yaw

        var telemetry = new FlightTelemetry(
            AlphaRad: 4.5 * DeterministicMath.DegToRad,
            BetaRad: 0.0,
            Mach: 0.3,
            LoadFactorG: 2.25,
            ThrustN: 5000.0,
            DynamicPressurePa: 0.5 * 1.225 * 100.0 * 100.0, // 100 m/s sea-level IAS = 194.384 kt
            SpeedMs: 100.0,
            DensityKgM3: 1.225,
            OnGround: false);

        model.PushSample(state, in telemetry, new FrameTimingSample(FrameTimeMs: 8.5, ActiveChunks: 576, GcPauseMs: 0.4));

        Assert.Equal(100.0 * (3600.0 / 1852.0), model.GetStats(TelemetryChannel.AirspeedIasKt).Current, 4);
        Assert.Equal(10.0 * (60.0 / 0.3048), model.GetStats(TelemetryChannel.VerticalSpeedFpm).Current, 4);
        Assert.Equal(4.5, model.GetStats(TelemetryChannel.AoADeg).Current, 6);
        Assert.Equal(2.25, model.GetStats(TelemetryChannel.LoadFactorG).Current, 6);
        Assert.Equal(20.0, model.GetStats(TelemetryChannel.RollRateDegPerSec).Current, 6);
        Assert.Equal(-15.0, model.GetStats(TelemetryChannel.PitchRateDegPerSec).Current, 6);
        Assert.Equal(5.0, model.GetStats(TelemetryChannel.YawRateDegPerSec).Current, 6);
        Assert.Equal(8.5, model.GetStats(TelemetryChannel.FrameTimeMs).Current, 6);
        Assert.Equal(0.4, model.GetStats(TelemetryChannel.GcPauseMs).Current, 6);
        Assert.Equal(576.0, model.GetStats(TelemetryChannel.ActiveChunks).Current, 6);

        TelemetryAxisRange aoaRange = model.ComputeAutoRange(TelemetryChannel.AoADeg);
        Assert.True(aoaRange.Min <= 0.0 && aoaRange.Max >= 4.5);

        TelemetryAxisRange loadRange = model.ComputeAutoRange(TelemetryChannel.LoadFactorG);
        Assert.True(loadRange.Min <= 1.0 && loadRange.Max >= 2.25);

        TelemetryAxisRange ratesRange = model.ComputeRatesAutoRange();
        Assert.Equal(-ratesRange.Min, ratesRange.Max, 6);
        Assert.True(ratesRange.Max >= 20.0);

        TelemetryAxisRange frameRange = model.ComputeFrameAndGcAutoRange();
        Assert.Equal(0.0, frameRange.Min, 6);
        Assert.True(frameRange.Max >= TelemetryGraphModel.FrameBudget60FpsMs);
    }

    [Fact]
    public void PushSample_SanitizesNanAndInfinityInputs()
    {
        var model = new TelemetryGraphModel();
        AircraftDefinition def = AircraftDefinition.TrainingAircraft;
        var badState = new AircraftState
        {
            Position = new Vec3(double.NaN, double.PositiveInfinity, double.NegativeInfinity),
            VelocityEnu = new Vec3(double.NaN, double.PositiveInfinity, double.PositiveInfinity),
            Orientation = Quat.Identity,
            AngularVelocityBody = new Vec3(double.NaN, double.PositiveInfinity, double.NegativeInfinity),
            MassKg = def.MassKg,
            FuelKg = def.FuelMassKg,
        };

        var badTelemetry = new FlightTelemetry(
            AlphaRad: double.NaN,
            BetaRad: double.NaN,
            Mach: double.PositiveInfinity,
            LoadFactorG: double.PositiveInfinity,
            ThrustN: double.NaN,
            DynamicPressurePa: double.PositiveInfinity,
            SpeedMs: double.NaN,
            DensityKgM3: double.NaN,
            OnGround: false);

        model.PushSample(
            badState,
            in badTelemetry,
            new FrameTimingSample(FrameTimeMs: double.NaN, ActiveChunks: -10, GcPauseMs: double.PositiveInfinity));

        model.PushSample(
            badState,
            new FrameTimingSample(FrameTimeMs: double.PositiveInfinity, ActiveChunks: 500_000, GcPauseMs: double.NegativeInfinity));

        Assert.Equal(2, model.Count);
        foreach (TelemetryChannel channel in Enum.GetValues<TelemetryChannel>())
        {
            TelemetrySeriesStats stats = model.GetStats(channel);
            Assert.True(double.IsFinite(stats.Current), $"{channel} Current not finite");
            Assert.True(double.IsFinite(stats.Min), $"{channel} Min not finite");
            Assert.True(double.IsFinite(stats.Max), $"{channel} Max not finite");
            Assert.True(double.IsFinite(stats.P95), $"{channel} P95 not finite");

            TelemetryAxisRange range = model.ComputeAutoRange(channel);
            Assert.True(double.IsFinite(range.Min) && double.IsFinite(range.Max));
            Assert.True(range.Max > range.Min);
        }
    }

    [Fact]
    public void PushSampleAndStats_DoNotAllocate()
    {
        var model = new TelemetryGraphModel();
        AircraftDefinition def = AircraftDefinition.TrainingAircraft;
        var state = AircraftState.CreateAirborne(def, altitudeMeters: 1200.0, speedMs: 115.0);
        var telemetry = new FlightTelemetry(
            AlphaRad: 0.04,
            BetaRad: 0.0,
            Mach: 0.34,
            LoadFactorG: 1.25,
            ThrustN: 4500.0,
            DynamicPressurePa: 7200.0,
            SpeedMs: 115.0,
            DensityKgM3: 1.1,
            OnGround: false);
        var timing = new FrameTimingSample(FrameTimeMs: 6.4, ActiveChunks: 576, GcPauseMs: 0.2);

        // Warm up JIT for all hot methods before probing allocations.
        for (int i = 0; i < 500; i++)
        {
            model.PushSample(state, in telemetry, in timing);
            model.PushSample(state, in timing);
            _ = model.GetStats(TelemetryChannel.FrameTimeMs);
            _ = model.ComputeAutoRange(TelemetryChannel.AirspeedIasKt);
            _ = model.ComputeRatesAutoRange();
            _ = model.ComputeFrameAndGcAutoRange();
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => model.Clear(),
            body: () =>
            {
                for (int i = 0; i < 2_000; i++)
                {
                    model.PushSample(state, in telemetry, in timing);
                    _ = model.GetStats(TelemetryChannel.AirspeedIasKt);
                    _ = model.GetStats(TelemetryChannel.FrameTimeMs);
                    _ = model.ComputeAutoRange(TelemetryChannel.AirspeedIasKt);
                    _ = model.ComputeRatesAutoRange();
                    _ = model.ComputeFrameAndGcAutoRange();
                }
            });

        Assert.Equal(0L, allocated);
    }
}
