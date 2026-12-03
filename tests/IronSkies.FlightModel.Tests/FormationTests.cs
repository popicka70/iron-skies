using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public class FormationTests
{
    private const double Dt = 1.0 / 240.0;

    [Fact]
    public void Formation_ReassignsSlotsWithoutCrossingMemberOrder()
    {
        var formation = CreateFormation(6);
        var states = CreateStates(6);
        var destroyed = new bool[6];
        var controls = new Controls[6];
        destroyed[2] = true;

        formation.Compute(states, destroyed, controls, Dt);

        Assert.Equal(0, formation.LeaderIndex);
        Assert.Equal(-1, formation.SlotIndexFor(2));
        Assert.Equal(3, formation.SlotIndexFor(3));
        Assert.Equal(4, formation.SlotIndexFor(4));
        Assert.Equal(2, formation.SlotIndexFor(5));
    }

    [Fact]
    public void Formation_LeaderLossPromotesDeputyAndContinuesRoute()
    {
        var formation = CreateFormation(6);
        var states = CreateStates(6);
        var destroyed = new bool[6];
        var controls = new Controls[6];
        int routeWaypoint = formation.RouteWaypointIndex;
        destroyed[0] = true;

        formation.Compute(states, destroyed, controls, Dt);

        Assert.Equal(1, formation.LeaderIndex);
        Assert.Equal(0, formation.SlotIndexFor(1));
        Assert.Equal(2, formation.SlotIndexFor(2));
        Assert.Equal(1, formation.SlotIndexFor(4));
        Assert.Equal(routeWaypoint, formation.RouteWaypointIndex);
        Assert.True(controls[1].Throttle > 0.0);
        Assert.True(formation.SuccessionSecondsRemaining > 29.0);
    }

    [Fact]
    public void Formation_LeaderLossKeepsOtherSquadronsInTheirSlots()
    {
        var formation = CreateFormation(18);
        var states = CreateStates(18);
        var destroyed = new bool[18];
        var controls = new Controls[18];
        destroyed[0] = true;

        formation.Compute(states, destroyed, controls, Dt);

        Assert.Equal(0, formation.SlotIndexFor(1));
        Assert.Equal(2, formation.SlotIndexFor(2));
        Assert.Equal(7, formation.SlotIndexFor(7));
        Assert.Equal(14, formation.SlotIndexFor(14));
    }

    [Fact]
    public void Formation_LeaderLossTransitionsFromCurrentStations()
    {
        var formation = CreateFormation(18);
        var states = CreateStates(18);
        var destroyed = new bool[18];
        var controls = new Controls[18];
        destroyed[0] = true;

        formation.Compute(states, destroyed, controls, Dt);

        Assert.True(
            formation.StationErrorFor(2) < 1.0,
            $"slot 2 jumped by {formation.StationErrorFor(2):F2} m");
        Assert.True(
            formation.StationErrorFor(7) < 1.0,
            $"slot 7 jumped by {formation.StationErrorFor(7):F2} m");
        Assert.Equal(2, formation.SlotIndexFor(2));
        Assert.Equal(7, formation.SlotIndexFor(7));
    }

    [Fact]
    public void Formation_SeparationOverridesStationTarget()
    {
        var formation = CreateFormation(3);
        var states = CreateStates(3);
        states[1].Position = new Vec3(0.0, -100.0, 1400.0);
        states[2].Position = states[1].Position;
        var controls = new Controls[3];

        formation.Compute(states, new bool[3], controls, Dt);

        FormationSlot first = formation.AdjustedSlotFor(1);
        FormationSlot second = formation.AdjustedSlotFor(2);
        double adjusted = DeterministicMath.Sqrt(
            (first.RightMeters - second.RightMeters)
                * (first.RightMeters - second.RightMeters)
            + (first.BackMeters - second.BackMeters)
                * (first.BackMeters - second.BackMeters)
            + (first.DownMeters - second.DownMeters)
                * (first.DownMeters - second.DownMeters));
        Assert.True(adjusted >= 30.0, $"adjusted separation {adjusted:F2} m");
        Assert.NotEqual(controls[1], controls[2]);
    }

    [Fact]
    public void Formation_AllLostReturnsNeutralControls()
    {
        var formation = CreateFormation(2);
        var states = CreateStates(2);
        var destroyed = new[] { true, true };
        var controls = new Controls[2];

        formation.Compute(states, destroyed, controls, Dt);
        formation.Compute(states, destroyed, controls, Dt);

        Assert.Equal(-1, formation.LeaderIndex);
        Assert.All(controls, control => Assert.Equal(Controls.Neutral, control));
    }

    private static Formation CreateFormation(int size)
    {
        FormationCatalog catalog = FormationCatalog.Load(Path.Combine(
            AppContext.BaseDirectory, "ai", "formations.json"));
        FormationGeometry geometry = catalog.CreateGeometry("combat-box", size, 21.64, 5UL);
        return new Formation(
            geometry,
            [
                new(new Vec3(0.0, 10_000.0, 1400.0), 105.0, 4.0),
            ]);
    }

    private static AircraftState[] CreateStates(int count)
    {
        FormationCatalog catalog = FormationCatalog.Load(Path.Combine(
            AppContext.BaseDirectory, "ai", "formations.json"));
        FormationGeometry geometry = catalog.CreateGeometry("combat-box", count, 21.64, 5UL);
        var states = new AircraftState[count];
        for (int i = 0; i < count; i++)
        {
            FormationSlot slot = geometry.Slots[i];
            states[i] = State(
                new Vec3(slot.RightMeters, -slot.BackMeters, 1400.0 + -slot.DownMeters));
        }

        return states;
    }

    private static AircraftState State(Vec3 position) => new()
    {
        Position = position,
        VelocityEnu = new Vec3(0.0, 105.0, 0.0),
        Orientation = Quat.FromHeading(0.0),
        MassKg = 15_000.0,
        FuelKg = 2_000.0,
    };
}
