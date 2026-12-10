using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Engine-free mirror of the <c>--formation-test</c> gate (B-26 combat box, 18 ships, leader
/// lost at 120 s) so formation-AI regressions show up in <c>dotnet test</c>, not only in Godot.
/// ADR-0018: the slot pilot flies the flight path (vertical-speed pitch bias) and heavies bank
/// 12 degrees by default.
/// </summary>
public sealed class FormationGateScenarioTests(ITestOutputHelper output)
{
    [Fact]
    public void B26CombatBox_MeetsTheFormationGateCriteria()
    {
        FormationGateScenario.Result r = FormationGateScenario.Run();
        output.WriteLine(r.ToString());
        Assert.True(r.LevelMean <= 15.0, $"level mean {r.LevelMean:F2} m");
        Assert.True(r.LevelP95 <= 35.0, $"level p95 {r.LevelP95:F2} m");
        Assert.True(r.TurnP95 <= 60.0, $"turn p95 {r.TurnP95:F2} m");
        Assert.InRange(r.SuccessionSeconds, 0.0, 1.0);
        Assert.InRange(r.ReformedSeconds, 0.0, 60.0);
        Assert.True(r.ReformedMean <= 25.0, $"reformed mean {r.ReformedMean:F2} m");
        Assert.True(r.Safe);
    }
}
