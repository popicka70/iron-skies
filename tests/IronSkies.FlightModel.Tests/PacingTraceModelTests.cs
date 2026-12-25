using System.IO;
using System.Linq;
using System.Text.Json;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0038: the engine-free part of the <c>--pacing-trace</c> diagnostic.</summary>
public class PacingTraceModelTests
{
    [Fact]
    public void ShownMilliseconds_ProjectsDisplacementOnVelocity()
    {
        var velocity = new Vec3(30.0, 110.0, -2.0);
        // 12.5 ms of motion along the velocity plus a sideways component that must not count.
        Vec3 along = velocity * 0.0125;
        Vec3 side = new Vec3(110.0, -30.0, 0.0) * 0.004;
        Assert.Equal(12.5, PacingTraceBuffer.ShownMilliseconds(along + side, velocity), 9);
    }

    [Fact]
    public void ShownMilliseconds_IsNaNWhenStationary()
    {
        Assert.True(double.IsNaN(PacingTraceBuffer.ShownMilliseconds(new Vec3(1, 0, 0), Vec3.Zero)));
    }

    [Fact]
    public void TryAppend_DoesNotAllocateAndStopsWhenFull()
    {
        var buffer = new PacingTraceBuffer(64);
        var frame = new PacingFrame { FrameMs = 6.25, Ticks = 1, ShownMs = 4.1667 };
        long allocated = AllocationProbe.MinAllocatedBytes(
            () => buffer.Clear(),
            () =>
            {
                for (int i = 0; i < 64; i++)
                {
                    buffer.TryAppend(in frame);
                }
            });
        Assert.Equal(0, allocated);
        Assert.True(buffer.IsFull);
        Assert.False(buffer.TryAppend(in frame));
        Assert.Equal(64, buffer.Count);
    }

    [Fact]
    public void SchedulerWait_ReadsTheSecondNumberAndAllocatesNothing()
    {
        Assert.Equal(12.5, SchedulerWait.Parse("987654321 12500000 4711\n"u8));
        Assert.True(double.IsNaN(SchedulerWait.Parse(""u8)));
        Assert.True(double.IsNaN(SchedulerWait.Parse("12 x"u8)));

        using var wait = new SchedulerWait();
        double first = wait.TotalMs();
        double second = 0.0;
        Assert.Equal(0, AllocationProbe.MinAllocatedBytes(() => second = wait.TotalMs()));
        Assert.True(!OperatingSystem.IsLinux() || double.IsNaN(first) || second >= first);
    }

    [Fact]
    public void Csv_HasMetaHeaderAndOneValuePerColumn()
    {
        var buffer = new PacingTraceBuffer(16);
        for (int i = 0; i < 3; i++)
        {
            var f = new PacingFrame
            {
                TMs = i * 7.0,
                FrameMs = 7.0,
                Ticks = 2,
                ShownMs = double.NaN,
                JitMs = 0.25,
                JitMethods = 1,
                ObsLoads = 1,
                ObsLoadMs = 0.5,
                PhysSimMs = 0.1,
                PhysAiMs = 0.2,
                PhysVisMs = 0.3,
                CpuWaitMs = 0.4,
                FeltMarker = i == 2 ? 1 : 0,
            };
            buffer.TryAppend(in f);
        }

        var writer = new StringWriter();
        buffer.WriteCsv(writer, "{\"vsync\":\"Disabled\"}");
        string[] lines = writer.ToString().TrimEnd().Split('\n').Select(l => l.TrimEnd('\r')).ToArray();
        Assert.Equal("# {\"vsync\":\"Disabled\"}", lines[0]);
        Assert.Equal(string.Join(",", PacingTraceBuffer.Columns), lines[1]);
        Assert.Equal(5, lines.Length);
        foreach (string row in lines.Skip(2))
        {
            Assert.Equal(PacingTraceBuffer.Columns.Length, row.Split(',').Length);
        }
        Assert.Contains(",nan,", lines[2]);
    }

    [Fact]
    public void Summary_ReportsSpikeJudderAndTicks()
    {
        var buffer = new PacingTraceBuffer(256);
        const double tick = 1000.0 / 240.0;
        for (int i = 0; i < 200; i++)
        {
            // Every tenth frame is 4 ms long; motion advances in whole ticks.
            double frameMs = i % 10 == 0 ? 11.0 : 7.0;
            int ticks = i % 2 == 0 ? 2 : 1;
            var f = new PacingFrame
            {
                FrameMs = frameMs,
                Ticks = ticks,
                ShownMs = ticks * tick,
                Gc0 = i == 50 ? 1 : 0,
                JitMs = i == 10 ? 2.5 : 0.0,
                JitMethods = i == 10 ? 3 : 0,
                ObsLoads = i == 20 ? 2 : 0,
                ObsLoadMs = i == 20 ? 3.25 : 0.0,
                FeltMarker = i == 30 ? 1 : 0,
            };
            buffer.TryAppend(in f);
        }

        using JsonDocument doc = JsonDocument.Parse(buffer.SummaryJson("x.csv", truncated: false));
        JsonElement root = doc.RootElement;
        Assert.Equal(200, root.GetProperty("frames").GetInt32());
        Assert.Equal(7.0, root.GetProperty("p50_ms").GetDouble(), 3);
        Assert.Equal(11.0, root.GetProperty("p95_ms").GetDouble(), 3);
        Assert.Equal(4.0, root.GetProperty("spike_ms").GetDouble(), 3);
        Assert.True(root.GetProperty("judder_rms_ms").GetDouble() > 1.0);
        Assert.Equal(100, root.GetProperty("ticks").GetProperty("1").GetInt32());
        Assert.Equal(100, root.GetProperty("ticks").GetProperty("2").GetInt32());
        Assert.Equal(1, root.GetProperty("gc0").GetInt32());
        Assert.Equal(2.5, root.GetProperty("jit_ms").GetDouble(), 3);
        Assert.Equal(3, root.GetProperty("jit_methods").GetInt64());
        Assert.Equal(2, root.GetProperty("obs_loads").GetInt64());
        Assert.Equal(3.25, root.GetProperty("obs_load_ms").GetDouble(), 3);
        Assert.Equal(1, root.GetProperty("felt_markers").GetInt64());
    }
}
