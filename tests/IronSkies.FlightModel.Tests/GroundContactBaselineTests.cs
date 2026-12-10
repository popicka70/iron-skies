using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0027 Phase 1, Step 2: Regression baseline tests reproducing the ADR-0017
/// ground-contact probe (G1-G5) across the 8 representative fleet aircraft.
/// Every metric is compared against <c>tests/data/ground_contact_baseline.json</c>
/// within +-1 %. Later phases that fix a gap replace the affected baseline rows with
/// ADR-0017 acceptance assertions rather than loosening tolerances.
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
    public void TouchdownSinkSweep_MatchesBaselineWithinOnePercent(string id, double sinkRateMs)
    {
        AircraftDefinition d = GroundContactScenarios.LoadAircraft(id);
        TouchdownBaseline expected = Baseline.Value.Aircraft[id].Touchdowns
            .Single(t => System.Math.Abs(t.SinkRateMs - sinkRateMs) < 1e-6);

        GroundContactScenarios.TouchdownResult actual =
            GroundContactScenarios.RunTouchdownSink(d, sinkRateMs);

        AssertWithinTolerance(expected.TouchdownSpeedMs, actual.TouchdownSpeedMs,
            $"{id} sink={sinkRateMs} touchdownSpeedMs");
        AssertWithinTolerance(expected.PeakTotalGearLoadW, actual.PeakTotalGearLoadW,
            $"{id} sink={sinkRateMs} peakTotalGearLoadW");
        AssertWithinTolerance(expected.PeakStrokePercent, actual.PeakStrokePercent,
            $"{id} sink={sinkRateMs} peakStrokePercent");
        AssertWithinTolerance(expected.HealthAfter, actual.HealthAfter,
            $"{id} sink={sinkRateMs} healthAfter");
        Assert.Equal(expected.Crashed, actual.Crashed);
    }

    [Theory]
    [MemberData(nameof(TerrainImpactTheoryData))]
    public void TerrainImpact_MatchesBaselineWithinOnePercent(
        string id, double diveAngleDeg, double speedMs, bool gearDown)
    {
        AircraftDefinition d = GroundContactScenarios.LoadAircraft(id);
        TerrainImpactBaseline expected = Baseline.Value.Aircraft[id].TerrainImpacts
            .Single(t =>
                System.Math.Abs(t.DiveAngleDeg - diveAngleDeg) < 1e-6
                && System.Math.Abs(t.SpeedMs - speedMs) < 1e-6
                && t.GearDown == gearDown);

        GroundContactScenarios.TerrainImpactResult actual =
            GroundContactScenarios.RunTerrainImpact(d, diveAngleDeg, speedMs, gearDown);

        AssertWithinTolerance(expected.FinalSpeedMs, actual.FinalSpeedMs,
            $"{id} {diveAngleDeg}deg {speedMs}m/s gearDown={gearDown} finalSpeedMs");
        AssertWithinTolerance(expected.PeakTotalGearLoadW, actual.PeakTotalGearLoadW,
            $"{id} {diveAngleDeg}deg {speedMs}m/s gearDown={gearDown} peakTotalGearLoadW");
        AssertWithinTolerance(expected.FinalHealth, actual.FinalHealth,
            $"{id} {diveAngleDeg}deg {speedMs}m/s gearDown={gearDown} finalHealth");
        Assert.Equal(expected.Crashed, actual.Crashed);
        Assert.Equal(expected.OnGroundEver, actual.OnGroundEver);
    }

    [Theory]
    [MemberData(nameof(BaselineAircraftTheoryData))]
    public void BellyLanding_45Ms_MatchesBaselineWithinOnePercent(string id)
    {
        AircraftDefinition d = GroundContactScenarios.LoadAircraft(id);
        BellyLandingBaseline expected = Baseline.Value.Aircraft[id].BellyLanding;

        GroundContactScenarios.BellyLandingResult actual =
            GroundContactScenarios.RunBellyLanding(d);

        AssertWithinTolerance(expected.SlideDistanceMeters, actual.SlideDistanceMeters,
            $"{id} belly slideDistanceMeters");
        AssertWithinTolerance(expected.FinalSpeedMs, actual.FinalSpeedMs,
            $"{id} belly finalSpeedMs");
        AssertWithinTolerance(expected.FinalHealth, actual.FinalHealth,
            $"{id} belly finalHealth");
        Assert.Equal(expected.Crashed, actual.Crashed);
        Assert.Equal(expected.OnGroundEver, actual.OnGroundEver);
    }

    [Theory]
    [MemberData(nameof(GroundRollTheoryData))]
    public void FullRudderGroundRoll_MatchesBaselineWithinOnePercent(string id, double speedMs)
    {
        AircraftDefinition d = GroundContactScenarios.LoadAircraft(id);
        GroundRollBaseline expected = Baseline.Value.Aircraft[id].GroundRolls
            .Single(g => System.Math.Abs(g.InitialSpeedMs - speedMs) < 1e-6);

        GroundContactScenarios.GroundRollResult actual =
            GroundContactScenarios.RunFullRudderGroundRoll(d, speedMs);

        AssertWithinTolerance(expected.HeadingChangeDeg, actual.HeadingChangeDeg,
            $"{id} roll {speedMs}m/s headingChangeDeg");
        AssertWithinTolerance(expected.FinalSpeedMs, actual.FinalSpeedMs,
            $"{id} roll {speedMs}m/s finalSpeedMs");
        AssertWithinTolerance(expected.MaxBankDeg, actual.MaxBankDeg,
            $"{id} roll {speedMs}m/s maxBankDeg");
        Assert.Equal(expected.Crashed, actual.Crashed);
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
