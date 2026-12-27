using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0027 Phases 1–3: Ground-contact regression and acceptance tests across the 8
/// representative fleet aircraft. Replaces the Phase 1 known-wrong G1/G2/G3 rows with
/// ADR-0017 Phase 2/3 acceptance assertions while retaining the G5 ground-roll baseline
/// where the wing remains clear of terrain.
/// </summary>
public sealed class GroundContactBaselineTests
{
    private const double RelativeTolerance = 0.01; // +-1 %

    private static readonly Lazy<GroundContactBaselineFile> Baseline = new(LoadBaseline);

    private static GroundContactBaselineFile LoadBaseline()
    {
        string path = Path.Combine(AppContext.BaseDirectory, "data", "ground_contact_baseline.json");
        string json = File.ReadAllText(path);
        var options = new JsonSerializerOptions
        {
            PropertyNameCaseInsensitive = true,
            ReadCommentHandling = JsonCommentHandling.Skip,
            AllowTrailingCommas = true,
        };
        return JsonSerializer.Deserialize<GroundContactBaselineFile>(json, options)
            ?? throw new InvalidDataException($"Empty baseline file: {path}");
    }

    public static IEnumerable<object[]> BaselineAircraftTheoryData() =>
        GroundContactScenarios.BaselineAircraftIds.Select(id => new object[] { id });

    public static IEnumerable<object[]> TouchdownSinkTheoryData()
    {
        foreach (string id in GroundContactScenarios.BaselineAircraftIds)
        {
            foreach (double sink in GroundContactScenarios.TouchdownSinkRatesMs)
            {
                yield return new object[] { id, sink };
            }
        }
    }

    public static IEnumerable<object[]> TerrainImpactTheoryData()
    {
        foreach (string id in GroundContactScenarios.BaselineAircraftIds)
        {
            foreach (var (diveAngleDeg, speedMs) in GroundContactScenarios.TerrainImpactCases)
            {
                yield return new object[] { id, diveAngleDeg, speedMs, false };
                yield return new object[] { id, diveAngleDeg, speedMs, true };
            }
        }
    }

    public static IEnumerable<object[]> GroundRollTheoryData()
    {
        foreach (string id in GroundContactScenarios.BaselineAircraftIds)
        {
            foreach (double speedMs in GroundContactScenarios.GroundRollSpeedsMs)
            {
                yield return new object[] { id, speedMs };
            }
        }
    }

    [Fact]
    public void BaselineFile_ContainsCommitAndAllEightRequiredTypes()
    {
        GroundContactBaselineFile file = Baseline.Value;
        Assert.False(string.IsNullOrWhiteSpace(file.MeasuredCommit));
        Assert.Equal(8, file.Aircraft.Count);
        foreach (string id in GroundContactScenarios.BaselineAircraftIds)
        {
            Assert.True(file.Aircraft.ContainsKey(id), $"Baseline missing aircraft '{id}'.");
        }
    }

    [Theory]
    [MemberData(nameof(TouchdownSinkTheoryData))]
    public void TouchdownSinkSweep_MeetsPhase3OverloadAndCollapseTargets(string id, double sinkRateMs)
    {
        AircraftDefinition d = GroundContactScenarios.LoadAircraft(id);
        TouchdownBaseline expected = Baseline.Value.Aircraft[id].Touchdowns
            .Single(t => System.Math.Abs(t.SinkRateMs - sinkRateMs) < 1e-6);

        GroundContactScenarios.TouchdownResult actual =
            GroundContactScenarios.RunTouchdownSink(d, sinkRateMs);

        AssertWithinTolerance(expected.TouchdownSpeedMs, actual.TouchdownSpeedMs,
            $"{id} sink={sinkRateMs} touchdownSpeedMs");

        if (sinkRateMs <= 3.05)
        {
            // Normal/firm touchdown remains undamaged, upright, and matches the baseline oleo curve.
            AssertWithinTolerance(expected.PeakTotalGearLoadW, actual.PeakTotalGearLoadW,
                $"{id} sink={sinkRateMs} peakTotalGearLoadW");
            AssertWithinTolerance(expected.PeakStrokePercent, actual.PeakStrokePercent,
                $"{id} sink={sinkRateMs} peakStrokePercent");
            Assert.Equal(d.StructuralHealth, actual.HealthAfter, 9);
            Assert.False(actual.AnyGearCollapsed, $"{id}: normal 3.0 m/s touchdown must not collapse gear");
            Assert.False(actual.Crashed, $"{id}: normal 3.0 m/s touchdown must not crash");
        }
        else if (sinkRateMs < 5.8)
        {
            // Hard landing (~4.5 m/s): exceeds limit load -> measurable structural damage, gear stays upright.
            Assert.True(actual.HealthAfter < d.StructuralHealth,
                $"{id} sink={sinkRateMs}: expected structural damage, health={actual.HealthAfter:F1}/{d.StructuralHealth:F1}");
            Assert.True(actual.HealthAfter > 0.0,
                $"{id} sink={sinkRateMs}: hard landing must remain survivable");
            Assert.False(actual.AnyGearCollapsed,
                $"{id} sink={sinkRateMs}: hard landing should not collapse gear");
            Assert.False(actual.Crashed,
                $"{id} sink={sinkRateMs}: hard landing should not crash fatally");
        }
        else if (sinkRateMs < 8.5)
        {
            // Severe slam (6.0 m/s): exceeds ultimate load -> collapses overloaded gear leg(s).
            Assert.True(actual.AnyGearCollapsed,
                $"{id} sink={sinkRateMs}: expected gear collapse at 6.0 m/s slam (peak={actual.PeakTotalGearLoadW:F2} W)");
            Assert.True(actual.HealthAfter < d.StructuralHealth,
                $"{id} sink={sinkRateMs}: expected structural damage on gear collapse");
        }
        else
        {
            // Extreme slam (9.0 / 12.0 m/s): catastrophic failure.
            Assert.True(actual.Crashed,
                $"{id} sink={sinkRateMs}: expected catastrophic crash at {sinkRateMs:F1} m/s sink");
            Assert.Equal(0.0, actual.HealthAfter, 9);
            Assert.True(actual.AnyGearCollapsed,
                $"{id} sink={sinkRateMs}: expected collapsed gear on extreme slam");
            Assert.True(actual.CrashCause == CrashCause.GearCollapse || actual.CrashCause == CrashCause.Terrain,
                $"{id} sink={sinkRateMs}: unexpected crash cause {actual.CrashCause}");
        }
    }

    [Theory]
    [MemberData(nameof(TerrainImpactTheoryData))]
    public void TerrainImpact_SteepDives_CrashFatallyAndHalt(
        string id, double diveAngleDeg, double speedMs, bool gearDown)
    {
        AircraftDefinition d = GroundContactScenarios.LoadAircraft(id);

        GroundContactScenarios.TerrainImpactResult actual =
            GroundContactScenarios.RunTerrainImpact(d, diveAngleDeg, speedMs, gearDown);

        Assert.True(actual.Crashed,
            $"{id} {diveAngleDeg}deg {speedMs}m/s gearDown={gearDown}: expected fatal terrain crash");
        Assert.Equal(0.0, actual.FinalHealth, 9);
        Assert.Equal(0.0, actual.FinalSpeedMs, 6);
        Assert.True(actual.CrashCause == CrashCause.Terrain || actual.CrashCause == CrashCause.GearCollapse,
            $"{id} {diveAngleDeg}deg {speedMs}m/s gearDown={gearDown}: unexpected cause {actual.CrashCause}");
    }

    [Theory]
    [MemberData(nameof(BaselineAircraftTheoryData))]
    public void BellyLanding_45Ms_HaltsUnder450m_WithOnGroundAndPropStrike(string id)
    {
        AircraftDefinition d = GroundContactScenarios.LoadAircraft(id);

        GroundContactScenarios.BellyLandingResult actual =
            GroundContactScenarios.RunBellyLanding(d);

        Assert.True(actual.OnGroundEver, $"{id}: belly landing must report OnGround=true");
        Assert.False(actual.Crashed,
            $"{id}: shallow 45 m/s belly landing should be survivable (cause={actual.CrashCause})");
        Assert.True(actual.SlideDistanceMeters < 450.0,
            $"{id}: belly slide {actual.SlideDistanceMeters:F1} m exceeded 450 m");
        Assert.True(actual.FinalSpeedMs < 1.0,
            $"{id}: belly landing did not come to a halt (final speed={actual.FinalSpeedMs:F2} m/s)");
        Assert.True(actual.FinalHealth < d.StructuralHealth,
            $"{id}: belly slide should inflict structural damage (health={actual.FinalHealth:F1}/{d.StructuralHealth:F1})");
        Assert.True(actual.FinalHealth > 0.0,
            $"{id}: survivable belly landing should retain positive health");

        bool hasPistonProp = d.EngineUnits.Any(e => !e.IsDirectThrust && e.PropellerDiameterM > 0.0);
        if (hasPistonProp)
        {
            Assert.True(actual.PropellerStruck,
                $"{id}: piston belly landing must trigger propeller strike");
        }
        else
        {
            Assert.False(actual.PropellerStruck,
                $"{id}: jet belly landing must not report propeller strike");
        }
    }

    [Theory]
    [MemberData(nameof(GroundRollTheoryData))]
    public void FullRudderGroundRoll_MatchesBaselineOrWingtipContactBounds(string id, double speedMs)
    {
        AircraftDefinition d = GroundContactScenarios.LoadAircraft(id);
        GroundRollBaseline expected = Baseline.Value.Aircraft[id].GroundRolls
            .Single(g => System.Math.Abs(g.InitialSpeedMs - speedMs) < 1e-6);

        GroundContactScenarios.GroundRollResult actual =
            GroundContactScenarios.RunFullRudderGroundRoll(d, speedMs);

        if (expected.MaxBankDeg <= 16.0) // Bf 109 on its real 1.93 m track: 15.9 deg at 30 m/s
        {
            // Upright G5 ground-roll rows stay bit-identical within +-1% until phase 3 wheel modes land.
            AssertWithinTolerance(expected.HeadingChangeDeg, actual.HeadingChangeDeg,
                $"{id} roll {speedMs}m/s headingChangeDeg");
            AssertWithinTolerance(expected.FinalSpeedMs, actual.FinalSpeedMs,
                $"{id} roll {speedMs}m/s finalSpeedMs");
            AssertWithinTolerance(expected.MaxBankDeg, actual.MaxBankDeg,
                $"{id} roll {speedMs}m/s maxBankDeg");
            Assert.Equal(expected.Crashed, actual.Crashed);
        }
        else
        {
            // Previously rolled 22-82 deg with the wingtip tunneling metres underground; wingtip
            // structure contacts now prevent unphysical subterranean rollover.
            Assert.True(actual.MaxBankDeg < expected.MaxBankDeg,
                $"{id} roll {speedMs}m/s: wingtip contact should limit bank below legacy {expected.MaxBankDeg:F1} deg, got {actual.MaxBankDeg:F1} deg");
            Assert.True(actual.MaxBankDeg < 60.0,
                $"{id} roll {speedMs}m/s: bank {actual.MaxBankDeg:F1} deg still exceeded 60 deg");
            Assert.True(actual.HeadingChangeDeg > 5.0,
                $"{id} roll {speedMs}m/s: expected significant yaw during ground loop, got {actual.HeadingChangeDeg:F1} deg");
        }
    }

    private static void AssertWithinTolerance(double expected, double actual, string label)
    {
        if (expected == 0.0)
        {
            Assert.True(System.Math.Abs(actual) <= 1e-9,
                $"{label}: expected 0.0, got {actual:G6}");
            return;
        }

        double maxDelta = System.Math.Abs(expected) * RelativeTolerance;
        double delta = System.Math.Abs(actual - expected);
        Assert.True(delta <= maxDelta,
            $"{label}: expected {expected:F4} +-1% ({maxDelta:F4}), got {actual:F4} (delta={delta:F4})");
    }

    internal sealed class GroundContactBaselineFile
    {
        [JsonPropertyName("measuredCommit")]
        public string MeasuredCommit { get; init; } = "";

        [JsonPropertyName("dtSeconds")]
        public double DtSeconds { get; init; }

        [JsonPropertyName("tolerancePercent")]
        public double TolerancePercent { get; init; }

        [JsonPropertyName("notes")]
        public string Notes { get; init; } = "";

        [JsonPropertyName("aircraft")]
        public Dictionary<string, AircraftGroundContactBaseline> Aircraft { get; init; } = new();
    }

    internal sealed class AircraftGroundContactBaseline
    {
        [JsonPropertyName("touchdowns")]
        public List<TouchdownBaseline> Touchdowns { get; init; } = new();

        [JsonPropertyName("terrainImpacts")]
        public List<TerrainImpactBaseline> TerrainImpacts { get; init; } = new();

        [JsonPropertyName("bellyLanding")]
        public BellyLandingBaseline BellyLanding { get; set; } = new();

        [JsonPropertyName("groundRolls")]
        public List<GroundRollBaseline> GroundRolls { get; init; } = new();
    }

    internal sealed class TouchdownBaseline
    {
        [JsonPropertyName("sinkRateMs")]
        public double SinkRateMs { get; init; }

        [JsonPropertyName("touchdownSpeedMs")]
        public double TouchdownSpeedMs { get; init; }

        [JsonPropertyName("peakTotalGearLoadW")]
        public double PeakTotalGearLoadW { get; init; }

        [JsonPropertyName("peakStrokePercent")]
        public double PeakStrokePercent { get; init; }

        [JsonPropertyName("healthAfter")]
        public double HealthAfter { get; init; }

        [JsonPropertyName("crashed")]
        public bool Crashed { get; init; }
    }

    internal sealed class TerrainImpactBaseline
    {
        [JsonPropertyName("diveAngleDeg")]
        public double DiveAngleDeg { get; init; }

        [JsonPropertyName("speedMs")]
        public double SpeedMs { get; init; }

        [JsonPropertyName("gearDown")]
        public bool GearDown { get; init; }

        [JsonPropertyName("finalSpeedMs")]
        public double FinalSpeedMs { get; init; }

        [JsonPropertyName("peakTotalGearLoadW")]
        public double PeakTotalGearLoadW { get; init; }

        [JsonPropertyName("finalHealth")]
        public double FinalHealth { get; init; }

        [JsonPropertyName("crashed")]
        public bool Crashed { get; init; }

        [JsonPropertyName("onGroundEver")]
        public bool OnGroundEver { get; init; }
    }

    internal sealed class BellyLandingBaseline
    {
        [JsonPropertyName("initialSpeedMs")]
        public double InitialSpeedMs { get; init; }

        [JsonPropertyName("durationSeconds")]
        public double DurationSeconds { get; init; }

        [JsonPropertyName("slideDistanceMeters")]
        public double SlideDistanceMeters { get; init; }

        [JsonPropertyName("finalSpeedMs")]
        public double FinalSpeedMs { get; init; }

        [JsonPropertyName("finalHealth")]
        public double FinalHealth { get; init; }

        [JsonPropertyName("crashed")]
        public bool Crashed { get; init; }

        [JsonPropertyName("onGroundEver")]
        public bool OnGroundEver { get; init; }
    }

    internal sealed class GroundRollBaseline
    {
        [JsonPropertyName("initialSpeedMs")]
        public double InitialSpeedMs { get; init; }

        [JsonPropertyName("durationSeconds")]
        public double DurationSeconds { get; init; }

        [JsonPropertyName("headingChangeDeg")]
        public double HeadingChangeDeg { get; init; }

        [JsonPropertyName("finalSpeedMs")]
        public double FinalSpeedMs { get; init; }

        [JsonPropertyName("maxBankDeg")]
        public double MaxBankDeg { get; init; }

        [JsonPropertyName("crashed")]
        public bool Crashed { get; init; }
    }
}
