using System;
using System.IO;
using System.Text.Json;
using System.Text.RegularExpressions;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;

namespace IronSkies.FlightModel.Tests;

public sealed class DiagnosticsAndUpdateTests
{
    private const double Dt = 1.0 / 240.0;

    [Fact]
    public void ScrubSensitiveText_StripsPathsEmailsIpsAndAuthTokens()
    {
        string raw = string.Join("\n", new[]
        {
            "Exception at /home/alice/GitHub/iron-skies/Main.cs:42",
            "User dir /Users/bob.smith/Library/Application Support/Iron Skies/settings.cfg",
            @"Windows path C:\Users\charlie\AppData\Roaming\Godot\app_userdata\Iron Skies",
            @"Json windows path C:\\Users\\charlie\\Documents\\log.txt",
            "Contact pilot.ace+test@example.org or admin@sub.domain.co.uk",
            "Connected from 192.168.1.42:7777 and peer 203.0.113.9",
            "IPv6 clients [2001:0db8:85a3:0000:0000:8a2e:0370:7334] fe80::1ff:fe23:4567:890a ::1 ::ffff:192.0.2.128",
            "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.secret.payload",
            "registry_token=super-secret-token-99 password=\"hunter2\" api_key:mykey123",
            "Timestamp 2026-12-08T14:31:37Z Version 1.0.0",
        });

        string scrubbed = CrashReportBundle.ScrubSensitiveText(raw);

        Assert.DoesNotContain("alice", scrubbed, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain("bob.smith", scrubbed, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain("charlie", scrubbed, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain("pilot.ace", scrubbed, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain("example.org", scrubbed, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain("admin@sub.domain.co.uk", scrubbed, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain("192.168.1.42", scrubbed, StringComparison.Ordinal);
        Assert.DoesNotContain("203.0.113.9", scrubbed, StringComparison.Ordinal);
        Assert.DoesNotContain("2001:0db8", scrubbed, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain("fe80::", scrubbed, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain("::1", scrubbed, StringComparison.Ordinal);
        Assert.DoesNotContain("192.0.2.128", scrubbed, StringComparison.Ordinal);
        Assert.DoesNotContain("eyJhbGciOiJIUzI1NiJ9", scrubbed, StringComparison.Ordinal);
        Assert.DoesNotContain("super-secret-token-99", scrubbed, StringComparison.Ordinal);
        Assert.DoesNotContain("hunter2", scrubbed, StringComparison.Ordinal);
        Assert.DoesNotContain("mykey123", scrubbed, StringComparison.Ordinal);

        Assert.Contains("/home/<redacted>/GitHub/iron-skies/Main.cs:42", scrubbed, StringComparison.Ordinal);
        Assert.Contains("/Users/<redacted>/Library/Application Support", scrubbed, StringComparison.Ordinal);
        Assert.Contains(@"C:\Users\<redacted>\AppData", scrubbed, StringComparison.Ordinal);
        Assert.Contains("<redacted-email>", scrubbed, StringComparison.Ordinal);
        Assert.Contains("<redacted-ip>", scrubbed, StringComparison.Ordinal);
        Assert.Contains("<redacted>", scrubbed, StringComparison.Ordinal);
        Assert.Contains("2026-12-08T14:31:37Z", scrubbed, StringComparison.Ordinal);
        Assert.Contains("Version 1.0.0", scrubbed, StringComparison.Ordinal);
    }

    [Fact]
    public void DiagnosticEventRing_RecordsWithZeroHeapAllocationsAndPreservesChronologicalOrder()
    {
        var ring = new DiagnosticEventRing(capacity: 4);
        for (int i = 1; i <= 6; i++)
        {
            ring.Record(i * 0.5, DiagnosticSeverity.Info, "sim", "step", i, i * 2.0);
        }

        Assert.Equal(4, ring.Count);
        Assert.Equal(6, ring.TotalRecorded);
        DiagnosticEvent[] ordered = ring.SnapshotOrdered();
        Assert.Equal(4, ordered.Length);
        Assert.Equal(3L, ordered[0].Sequence);
        Assert.Equal(4L, ordered[1].Sequence);
        Assert.Equal(5L, ordered[2].Sequence);
        Assert.Equal(6L, ordered[3].Sequence);

        var hotRing = new DiagnosticEventRing(capacity: 64);
        for (int i = 0; i < 128; i++)
        {
            hotRing.Record(i * Dt, DiagnosticSeverity.Info, "soak", "tick", i, 1.0);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 1_000; i++)
            {
                hotRing.Record(i * Dt, DiagnosticSeverity.Info, "soak", "tick", i, 1.0);
            }
        });

        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void CrashReportBundle_ToJson_IsDeterministicScrubbedAndHandlesNonFiniteMetrics()
    {
        var ring = new DiagnosticEventRing(capacity: 8);
        ring.Record(1.25, DiagnosticSeverity.Warning, "net", "connect /home/secretuser/cfg 198.51.100.7", 1.0, 2.0);

        StabilityHealthReport health = StabilityHealthReport.Evaluate(new StabilityHealthSample(
            SimStepCount: 2400,
            SimTimeSeconds: double.NaN,
            LastFrameMs: 12.5,
            MaxFrameMs: double.PositiveInfinity,
            MeanFrameMs: 11.2,
            ManagedHeapBytes: 64 * 1024 * 1024,
            Gen0Collections: 3,
            Gen1Collections: 1,
            Gen2Collections: 0,
            NonFiniteStateCount: 1,
            DroppedFrameCount: 0));

        Assert.Equal(HealthStatus.Unhealthy, health.Status);
        Assert.True(health.HasNonFiniteValues);

        CrashReportBundle bundle1 = CrashReportBundle.Create(
            appVersion: "1.0.0",
            platform: "Linux",
            runtimeDescription: ".NET 10",
            theatre: "normandy-1944",
            aircraft: "spitfire-mk9",
            mode: "singleplayer",
            timestampUtc: "2026-12-08T14:31:37Z",
            reason: "Unhandled exception for /home/secretuser/game",
            health: health,
            events: ring.SnapshotOrdered(),
            exceptionType: "System.InvalidOperationException",
            exceptionMessage: "Failed auth Bearer token-abc-999 for pilot@example.com at 2001:db8::9",
            stackTrace: "   at IronSkies.Main() in /home/secretuser/src/Main.cs:line 99");

        CrashReportBundle bundle2 = CrashReportBundle.Create(
            appVersion: "1.0.0",
            platform: "Linux",
            runtimeDescription: ".NET 10",
            theatre: "normandy-1944",
            aircraft: "spitfire-mk9",
            mode: "singleplayer",
            timestampUtc: "2026-12-08T14:31:37Z",
            reason: "Unhandled exception for /home/secretuser/game",
            health: health,
            events: ring.SnapshotOrdered(),
            exceptionType: "System.InvalidOperationException",
            exceptionMessage: "Failed auth Bearer token-abc-999 for pilot@example.com at 2001:db8::9",
            stackTrace: "   at IronSkies.Main() in /home/secretuser/src/Main.cs:line 99");

        string json1 = bundle1.ToJson();
        string json2 = bundle2.ToJson();
        Assert.Equal(json1, json2);

        Assert.DoesNotContain("secretuser", json1, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain("198.51.100.7", json1, StringComparison.Ordinal);
        Assert.DoesNotContain("token-abc-999", json1, StringComparison.Ordinal);
        Assert.DoesNotContain("pilot@example.com", json1, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain("2001:db8::9", json1, StringComparison.OrdinalIgnoreCase);

        using JsonDocument doc = JsonDocument.Parse(json1);
        Assert.Equal(CrashReportBundle.CurrentSchemaVersion, doc.RootElement.GetProperty("schemaVersion").GetInt32());
        Assert.Equal("Unhealthy", doc.RootElement.GetProperty("health").GetProperty("status").GetString());
        Assert.Equal(1, doc.RootElement.GetProperty("events").GetArrayLength());

        string summary = bundle1.ToSummaryText();
        Assert.DoesNotContain("secretuser", summary, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain("pilot@example.com", summary, StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public void StabilityHealthReport_ChecksBudgetsAndSimStateInvariants()
    {
        Assert.True(StabilityHealthReport.CheckSimStateInvariants(
            100.0, 2000.0, -50.0,
            120.0, 0.0, 0.0,
            1.0, 0.0, 0.0, 0.0));
        Assert.False(StabilityHealthReport.CheckSimStateInvariants(
            double.NaN, 2000.0, -50.0,
            120.0, 0.0, 0.0,
            1.0, 0.0, 0.0, 0.0));
        Assert.False(StabilityHealthReport.CheckSimStateInvariants(
            0.0, 0.0, 0.0,
            0.0, 0.0, 0.0,
            0.0, 0.0, 0.0, 0.0));

        StabilityHealthReport healthy = StabilityHealthReport.Evaluate(new StabilityHealthSample(
            SimStepCount: 7200,
            SimTimeSeconds: 30.0,
            LastFrameMs: 8.3,
            MaxFrameMs: 14.0,
            MeanFrameMs: 8.5,
            ManagedHeapBytes: 128 * 1024 * 1024,
            Gen0Collections: 2,
            Gen1Collections: 0,
            Gen2Collections: 0,
            NonFiniteStateCount: 0,
            DroppedFrameCount: 0));
        Assert.Equal(HealthStatus.Healthy, healthy.Status);
        Assert.Empty(healthy.Warnings);

        StabilityHealthReport degradedFrame = StabilityHealthReport.Evaluate(new StabilityHealthSample(
            SimStepCount: 7200,
            SimTimeSeconds: 30.0,
            LastFrameMs: 42.0,
            MaxFrameMs: 110.0,
            MeanFrameMs: 40.0,
            ManagedHeapBytes: 128 * 1024 * 1024,
            Gen0Collections: 2,
            Gen1Collections: 0,
            Gen2Collections: 0,
            NonFiniteStateCount: 0,
            DroppedFrameCount: 2));
        Assert.Equal(HealthStatus.Degraded, degradedFrame.Status);
        Assert.False(degradedFrame.FrameTimeWithinBudget);
        Assert.Contains("frame_time_budget_exceeded", degradedFrame.Warnings);
    }

    [Fact]
    public void SemanticVersion_ParsesAndOrdersPerSemVer200()
    {
        string[] ordered =
        {
            "0.9.0",
            "1.0.0-alpha",
            "1.0.0-alpha.1",
            "1.0.0-alpha.beta",
            "1.0.0-beta",
            "1.0.0-rc.1",
            "1.0.0",
            "1.0.1",
            "1.1.0",
            "2.0.0",
        };

        for (int i = 0; i < ordered.Length; i++)
        {
            Assert.True(SemanticVersion.TryParse(ordered[i], out SemanticVersion a), $"Failed parse: {ordered[i]}");
            for (int j = i + 1; j < ordered.Length; j++)
            {
                Assert.True(SemanticVersion.TryParse(ordered[j], out SemanticVersion b));
                Assert.True(UpdateCheckModel.CompareVersions(a, b) < 0, $"{a} should be < {b}");
                Assert.True(UpdateCheckModel.CompareVersions(b, a) > 0, $"{b} should be > {a}");
            }
        }

        Assert.True(SemanticVersion.TryParse("v1.0.0+build.42", out SemanticVersion withMeta));
        Assert.True(SemanticVersion.TryParse("1.0.0", out SemanticVersion plain));
        Assert.Equal(0, UpdateCheckModel.CompareVersions(withMeta, plain));

        string[] invalid = { "", " ", "1.0", "01.0.0", "1.0.0-", "1.0.0-01", "-1.0.0", "1.0.0.0", "nope" };
        foreach (string bad in invalid)
        {
            Assert.False(SemanticVersion.TryParse(bad, out _), $"Expected invalid: {bad}");
        }
    }

    [Fact]
    public void UpdateCheckModel_EvaluatesManifestStatusesCorrectly()
    {
        string validSha = new('a', 64);
        string upToDateJson = $$"""
        {
          "version": "1.0.0",
          "tag": "v1.0.0",
          "notesUrl": "https://example.org/releases/v1.0.0",
          "sha256": "{{validSha}}",
          "minSupportedVersion": "0.9.0",
          "publishedUtc": "2026-12-08T12:00:00Z"
        }
        """;
        UpdateCheckResult upToDate = UpdateCheckModel.EvaluateManifest("1.0.0", upToDateJson);
        Assert.Equal(UpdateCheckStatus.UpToDate, upToDate.Status);
        Assert.Equal("1.0.0", upToDate.CurrentVersion);
        Assert.Equal("1.0.0", upToDate.LatestVersion);
        Assert.True(upToDate.MeetsMinSupportedVersion);

        string updateAvailJson = $$"""
        {
          "version": "1.2.0",
          "tag": "v1.2.0",
          "notesUrl": "https://example.org/releases/v1.2.0",
          "sha256": "{{validSha}}",
          "minSupportedVersion": "1.1.0",
          "publishedUtc": "2026-12-20T09:00:00Z"
        }
        """;
        UpdateCheckResult avail = UpdateCheckModel.EvaluateManifest("1.0.0", updateAvailJson);
        Assert.Equal(UpdateCheckStatus.UpdateAvailable, avail.Status);
        Assert.Equal("1.2.0", avail.LatestVersion);
        Assert.Equal("v1.2.0", avail.Tag);
        Assert.Equal(validSha, avail.Sha256);
        Assert.False(avail.MeetsMinSupportedVersion);

        UpdateCheckResult badJson = UpdateCheckModel.EvaluateManifest("1.0.0", "{broken");
        Assert.Equal(UpdateCheckStatus.Invalid, badJson.Status);

        UpdateCheckResult badUrl = UpdateCheckModel.EvaluateManifest("1.0.0", """
        { "version": "1.1.0", "notesUrl": "file:///etc/passwd" }
        """);
        Assert.Equal(UpdateCheckStatus.Invalid, badUrl.Status);

        UpdateCheckResult badSha = UpdateCheckModel.EvaluateManifest("1.0.0", """
        { "version": "1.1.0", "sha256": "deadbeef" }
        """);
        Assert.Equal(UpdateCheckStatus.Invalid, badSha.Status);
    }

    [Fact]
    public void DiagnosticsAndUpdateModel_SourceContainsZeroForbiddenTokens()
    {
        string repoRoot = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", ".."));
        string modelPath = Path.Combine(repoRoot, "src", "IronSkies.FlightModel", "Control", "DiagnosticsAndUpdateModel.cs");
        Assert.True(File.Exists(modelPath), $"Expected source file at {modelPath}");

        string source = File.ReadAllText(modelPath);
        string[] forbiddenPatterns =
        {
            @"\bSystem\.Math\.",
            @"(?<![A-Za-z0-9_])Math\.",
            @"\bMathF\.",
            @"\bfloat\b",
            @"\bRandom\b",
            @"\bParallel\b",
            @"\bGodot\b",
        };

        foreach (string pattern in forbiddenPatterns)
        {
            Assert.DoesNotMatch(new Regex(pattern), source);
        }
    }

    [Fact]
    public void SimSoak_10000Steps_AllocatesZeroBytesAndProducesZeroNonFiniteStates()
    {
        AircraftDefinition def = AircraftDefinition.TrainingAircraft;
        AircraftState initialState = AircraftState.CreateAirborne(def, 3000.0, 150.0);
        var controls = new Controls(Elevator: 0.02, Aileron: 0.005, Throttle: 0.75);
        var sim = new AircraftSimulator(def, initialState.Clone());
        var ring = new DiagnosticEventRing(capacity: 128);

        // Warm up JIT cleanly before AllocationProbe.
        for (int i = 0; i < 2_000; i++)
        {
            sim.Step(controls, Dt);
            _ = StabilityHealthReport.CheckSimStateInvariants(
                sim.State.Position.X, sim.State.Position.Y, sim.State.Position.Z,
                sim.State.VelocityEnu.X, sim.State.VelocityEnu.Y, sim.State.VelocityEnu.Z,
                sim.State.Orientation.W, sim.State.Orientation.X, sim.State.Orientation.Y, sim.State.Orientation.Z);
            if ((i & 255) == 0)
            {
                ring.Record(i * Dt, DiagnosticSeverity.Info, "soak", "heartbeat", sim.State.AltitudeMeters, sim.State.VelocityEnu.Length);
            }
        }

        int nonFiniteCount = 0;
        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () =>
            {
                sim = new AircraftSimulator(def, initialState.Clone());
                ring.Clear();
                nonFiniteCount = 0;
            },
            body: () =>
            {
                for (int i = 0; i < 10_000; i++)
                {
                    sim.Step(controls, Dt);
                    if (!StabilityHealthReport.CheckSimStateInvariants(
                        sim.State.Position.X, sim.State.Position.Y, sim.State.Position.Z,
                        sim.State.VelocityEnu.X, sim.State.VelocityEnu.Y, sim.State.VelocityEnu.Z,
                        sim.State.Orientation.W, sim.State.Orientation.X, sim.State.Orientation.Y, sim.State.Orientation.Z))
                    {
                        nonFiniteCount++;
                    }

                    if ((i & 255) == 0)
                    {
                        ring.Record(i * Dt, DiagnosticSeverity.Info, "soak", "heartbeat", sim.State.AltitudeMeters, sim.State.VelocityEnu.Length);
                    }
                }
            });

        Assert.Equal(0L, allocated);
        Assert.Equal(0, nonFiniteCount);

        ulong hash1 = sim.State.StateHash();

        var sim2 = new AircraftSimulator(def, initialState.Clone());
        for (int i = 0; i < 10_000; i++)
        {
            sim2.Step(controls, Dt);
        }

        Assert.Equal(hash1, sim2.State.StateHash());

        StabilityHealthReport report = StabilityHealthReport.Evaluate(new StabilityHealthSample(
            SimStepCount: 10_000,
            SimTimeSeconds: 10_000 * Dt,
            LastFrameMs: 4.17,
            MaxFrameMs: 6.2,
            MeanFrameMs: 4.17,
            ManagedHeapBytes: GC.GetTotalMemory(false),
            Gen0Collections: GC.CollectionCount(0),
            Gen1Collections: GC.CollectionCount(1),
            Gen2Collections: GC.CollectionCount(2),
            NonFiniteStateCount: nonFiniteCount,
            DroppedFrameCount: 0));
        Assert.Equal(HealthStatus.Healthy, report.Status);
    }
}
