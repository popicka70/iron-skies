using System;
using System.IO;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public class StreamingBudgetModelTests
{
    [Fact]
    public void EmptySummary_HasZeroValuesAndFails()
    {
        var model = new StreamingBudgetModel(128);
        TraversalSummary summary = model.ComputeSummary();

        Assert.Equal(0L, summary.FrameCount);
        Assert.Equal(0.0, summary.TotalDistanceMeters);
        Assert.Equal(0.0, summary.EffectiveFps);
        Assert.False(summary.Passed);
    }

    [Fact]
    public void RecordPositionSample_IntegratesDistanceAndDuration()
    {
        var model = new StreamingBudgetModel(1024);
        var queues = new StreamingQueueDepths(PendingChunks: 2);

        // 3-4-5 right triangles across 40 km+
        Assert.True(model.RecordPositionSample(8.0, 0.0, 0.0, 0.01, in queues));
        for (int i = 1; i <= 10; i++)
        {
            double east = i * 3_000.0;
            double north = i * 4_000.0;
            Assert.True(model.RecordPositionSample(8.0, east, north, 0.01, in queues));
        }

        TraversalSummary summary = model.ComputeSummary();
        Assert.Equal(11L, summary.FrameCount);
        Assert.Equal(50_000.0, summary.TotalDistanceMeters, 6);
        Assert.Equal(50.0, summary.TotalDistanceKm, 6);
        Assert.Equal(0.11, summary.DurationSeconds, 9);
        Assert.True(summary.Passed);
    }

    [Fact]
    public void PercentilesAndEffectiveFps_MatchExactDistribution()
    {
        var model = new StreamingBudgetModel(256);
        var queues = default(StreamingQueueDepths);

        // 101 samples: 1.0, 2.0, ..., 101.0 ms (shuffled insertion order via step stride)
        for (int i = 0; i <= 100; i++)
        {
            int val = (i * 37) % 101;
            Assert.True(model.RecordSample(val + 1.0, 400.0, 0.01, in queues));
        }

        TraversalSummary summary = model.ComputeSummary();
        Assert.Equal(101L, summary.FrameCount);
        Assert.Equal(1.0, summary.MinMs, 9);
        Assert.Equal(51.0, summary.MeanMs, 9);
        Assert.Equal(51.0, summary.P50Ms, 9);
        Assert.Equal(96.0, summary.P95Ms, 9);
        Assert.Equal(100.0, summary.P99Ms, 9);
        Assert.Equal(101.0, summary.MaxMs, 9);

        double expectedFps = (101.0 * 1000.0) / (101.0 * 51.0);
        Assert.Equal(expectedFps, summary.EffectiveFps, 9);
        Assert.False(summary.Passed);
    }

    [Fact]
    public void HitchThresholds_CountStrictlyAboveBoundaries()
    {
        var model = new StreamingBudgetModel(64);
        var queues = default(StreamingQueueDepths);

        double[] frames =
        {
            16.67,   // at boundary: not a hitch
            16.671,  // > 16.67
            33.33,   // > 16.67, not > 33.33
            33.331,  // > 16.67 and > 33.33
            50.00,   // > 16.67 and > 33.33, not > 50.0
            50.001,  // > 16.67, > 33.33, and > 50.0
        };

        foreach (double ms in frames)
        {
            Assert.True(model.RecordSample(ms, 8_000.0, 0.02, in queues));
        }

        TraversalSummary summary = model.ComputeSummary();
        Assert.Equal(5, summary.Hitches16Ms);
        Assert.Equal(3, summary.Hitches33Ms);
        Assert.Equal(1, summary.Hitches50Ms);
    }

    [Fact]
    public void QueuePeaks_TrackAllSubsystems()
    {
        var model = new StreamingBudgetModel(64);

        model.RecordSample(8.0, 10_000.0, 1.0, new StreamingQueueDepths(12, 3, 7, 2, 1));
        model.RecordSample(9.0, 10_000.0, 1.0, new StreamingQueueDepths(4, 19, 2, 8, 0));
        model.RecordSample(7.0, 20_000.0, 1.0, new StreamingQueueDepths(1, 0, 15, 3, 5));

        TraversalSummary summary = model.ComputeSummary();
        Assert.Equal(12, summary.PeakPendingChunks);
        Assert.Equal(19, summary.PeakPendingStructures);
        Assert.Equal(15, summary.PeakPendingForests);
        Assert.Equal(8, summary.PeakPendingWater);
        Assert.Equal(5, summary.PeakPendingOrtho);
        Assert.True(summary.Passed);
    }

    [Fact]
    public void InvalidSamples_AreIgnoredAndAcceptanceChecksThresholds()
    {
        var model = new StreamingBudgetModel(64);
        var queues = default(StreamingQueueDepths);

        Assert.False(model.RecordSample(double.NaN, 100.0, 0.01, in queues));
        Assert.False(model.RecordSample(double.PositiveInfinity, 100.0, 0.01, in queues));
        Assert.False(model.RecordSample(-0.5, 100.0, 0.01, in queues));
        Assert.Equal(0L, model.FrameCount);

        // 39.9 km fails distance threshold even at 120 FPS
        for (int i = 0; i < 100; i++)
        {
            model.RecordSample(8.33, 399.0, 0.01, in queues);
        }

        TraversalSummary shortRun = model.ComputeSummary();
        Assert.Equal(39_900.0, shortRun.TotalDistanceMeters, 6);
        Assert.False(shortRun.Passed);

        // 100 more meters passes distance and FPS/P95
        model.RecordSample(8.33, 100.0, 0.01, in queues);
        TraversalSummary fullRun = model.ComputeSummary();
        Assert.Equal(40_000.0, fullRun.TotalDistanceMeters, 6);
        Assert.True(fullRun.Passed);
    }

    [Fact]
    public void RingWindow_PreservesExactTotalsWhenExceedingCapacity()
    {
        var model = new StreamingBudgetModel(capacity: 10);
        var queues = default(StreamingQueueDepths);

        for (int i = 0; i < 10; i++)
        {
            model.RecordSample(40.0, 2_000.0, 0.1, in queues);
        }

        for (int i = 0; i < 10; i++)
        {
            model.RecordSample(10.0, 2_000.0, 0.1, in queues);
        }

        TraversalSummary summary = model.ComputeSummary();
        Assert.Equal(20L, summary.FrameCount);
        Assert.Equal(40_000.0, summary.TotalDistanceMeters, 6);
        Assert.Equal(25.0, summary.MeanMs, 9);
        Assert.Equal(10.0, summary.MinMs, 9);
        Assert.Equal(40.0, summary.MaxMs, 9);
        Assert.Equal(10, summary.Hitches16Ms);
        Assert.Equal(10, summary.Hitches33Ms);
        Assert.Equal(10.0, summary.P50Ms, 9);
        Assert.Equal(10.0, summary.P95Ms, 9);
    }

    [Fact]
    public void RecordSample_And_RecordPositionSample_DoNotAllocate()
    {
        var model = new StreamingBudgetModel(1024);
        var queues = new StreamingQueueDepths(3, 4, 5, 1, 2);

        long sampleAlloc = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => model.Reset(),
            body: () =>
            {
                for (int i = 0; i < 1000; i++)
                {
                    model.RecordSample(10.0 + (i & 3), 20.0, 0.01, in queues);
                }
            });
        Assert.Equal(0L, sampleAlloc);

        long posAlloc = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => model.Reset(),
            body: () =>
            {
                for (int i = 0; i < 1000; i++)
                {
                    model.RecordPositionSample(10.0 + (i & 3), i * 15.0, i * 20.0, 0.01, in queues);
                }
            });
        Assert.Equal(0L, posAlloc);
    }

    [Fact]
    public void Summary_IsBitIdenticalAcrossIndependentRuns()
    {
        TraversalSummary RunOnce()
        {
            var model = new StreamingBudgetModel(512);
            for (int i = 0; i < 300; i++)
            {
                double frameMs = 7.5 + (i % 13) * 0.65;
                var queues = new StreamingQueueDepths(i % 9, i % 5, i % 4, i % 3, i % 2);
                model.RecordPositionSample(frameMs, i * 100.0, i * 120.0, 0.016, in queues);
            }

            return model.ComputeSummary();
        }

        TraversalSummary a = RunOnce();
        TraversalSummary b = RunOnce();
        Assert.Equal(a, b);
    }

    [Fact]
    public void StreamingBudgetModelSource_HasNoForbiddenDeterminismTokens()
    {
        string? dir = AppContext.BaseDirectory;
        string? repoRoot = null;
        while (dir is not null)
        {
            if (File.Exists(Path.Combine(dir, "IronSkies.sln")))
            {
                repoRoot = dir;
                break;
            }

            dir = Directory.GetParent(dir)?.FullName;
        }

        Assert.NotNull(repoRoot);
        string sourcePath = Path.Combine(
            repoRoot!, "src", "IronSkies.FlightModel", "World", "StreamingBudgetModel.cs");
        string source = File.ReadAllText(sourcePath);

        string[] forbiddenPatterns =
        {
            @"\bSystem\.Math\.",
            @"\bMath\.",
            @"\bMathF\.",
            @"\bfloat\b",
            @"\bRandom\b",
            @"\bParallel\b",
            @"\bGodot\b",
        };
        foreach (string pattern in forbiddenPatterns)
        {
            Assert.False(
                System.Text.RegularExpressions.Regex.IsMatch(source, pattern),
                $"Forbidden determinism token matched pattern '{pattern}'.");
        }
    }
}
