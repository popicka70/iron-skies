using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public class FormationDeterminismTests
{
    private const double Dt = 1.0 / 240.0;

    [Fact]
    public void FormationCompute_DoesNotAllocate()
    {
        Formation formation = CreateFormation();
        AircraftState[] states = CreateStates();
        var destroyed = new bool[18];
        var controls = new Controls[18];
        for (int i = 0; i < 1_000; i++)
        {
            formation.Compute(states, destroyed, controls, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => formation = CreateFormation(),
            body: () =>
            {
                for (int i = 0; i < 10_000; i++)
                {
                    formation.Compute(states, destroyed, controls, Dt);
                }
            });
        Assert.Equal(0, allocated);
    }

    [Fact]
    public void StreamFormationCompute_DoesNotAllocate()
    {
        FormationGeometry geometry = Catalog().CreateGeometry(
            "stream", 36, 21.64, 123UL);
        FormationRouteWaypoint[] route =
        [
            new(new Vec3(0.0, 20_000.0, 1_400.0), 105.0, 4.0),
        ];
        var formation = new Formation(geometry, route);
        var states = new AircraftState[36];
        for (int i = 0; i < states.Length; i++)
        {
            FormationSlot slot = geometry.Slots[i];
            states[i] = CreateStreamState(slot);
        }

        var destroyed = new bool[36];
        var controls = new Controls[36];
        for (int i = 0; i < 1_000; i++)
        {
            formation.Compute(states, destroyed, controls, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => formation = new Formation(geometry, route),
            body: () =>
            {
                for (int i = 0; i < 10_000; i++)
                {
                    formation.Compute(states, destroyed, controls, Dt);
                }
            });
        Assert.Equal(0, allocated);
    }

    [Fact]
    public void EighteenShipFormation_TwoMinuteRunsMatchBitForBit()
    {
        AircraftState[] first = RunForTwoMinutes();
        AircraftState[] second = RunForTwoMinutes();

        Assert.Equal(first.Length, second.Length);
        for (int i = 0; i < first.Length; i++)
        {
            Assert.Equal(first[i].Position, second[i].Position);
            Assert.Equal(first[i].VelocityEnu, second[i].VelocityEnu);
            Assert.Equal(first[i].Orientation, second[i].Orientation);
            Assert.Equal(first[i].AngularVelocityBody, second[i].AngularVelocityBody);
            Assert.Equal(first[i].MassKg, second[i].MassKg);
            Assert.Equal(first[i].FuelKg, second[i].FuelKg);
            Assert.Equal(first[i].StateHash(), second[i].StateHash());
        }
    }

    private static AircraftState[] RunForTwoMinutes()
    {
        Formation formation = CreateFormation();
        AircraftState[] states = CreateStates();
        var destroyed = new bool[18];
        var controls = new Controls[18];

        for (int tick = 0; tick < 120 * 240; tick++)
        {
            formation.Compute(states, destroyed, controls, Dt);
            for (int member = 0; member < states.Length; member++)
            {
                Advance(states[member], controls[member]);
            }
        }

        return states;
    }

    private static void Advance(AircraftState state, Controls controls)
    {
        Vec3 forward = state.Orientation.Rotate(Vec3.UnitX);
        double heading = DeterministicMath.Atan2(forward.X, forward.Y);
        heading += controls.Aileron * 0.025 * Dt;
        state.Orientation = Quat.FromHeading(heading);

        double speed = state.VelocityEnu.Length;
        speed += (controls.Throttle - 0.68) * 0.8 * Dt;
        speed = DeterministicMath.Max(speed, 35.0);
        double climbRate = controls.Elevator * 2.5;
        state.VelocityEnu = state.Orientation.Rotate(
            new Vec3(speed, 0.0, -climbRate));
        state.Position += state.VelocityEnu * Dt;
    }

    private static Formation CreateFormation()
    {
        FormationGeometry geometry = Catalog().CreateGeometry(
            "combat-box", 18, 21.64, 123UL);
        return new Formation(
            geometry,
            [
                new(new Vec3(0.0, 20_000.0, 1_400.0), 105.0, 4.0),
                new(new Vec3(10_000.0, 20_000.0, 1_400.0), 105.0, 4.0),
            ]);
    }

    private static AircraftState[] CreateStates()
    {
        FormationGeometry geometry = Catalog().CreateGeometry(
            "combat-box", 18, 21.64, 123UL);
        var states = new AircraftState[18];
        for (int i = 0; i < states.Length; i++)
        {
            FormationSlot slot = geometry.Slots[i];
            states[i] = new AircraftState
            {
                Position = new Vec3(
                    slot.RightMeters,
                    -slot.BackMeters,
                    1400.0 - slot.DownMeters),
                VelocityEnu = new Vec3(0.0, 105.0, 0.0),
                Orientation = Quat.FromHeading(0.0),
                MassKg = 15_000.0,
                FuelKg = 2_000.0,
            };
        }

        return states;
    }

    private static AircraftState CreateStreamState(FormationSlot slot) => new()
    {
        Position = new Vec3(slot.RightMeters, -slot.BackMeters, 1400.0 + slot.DownMeters),
        VelocityEnu = new Vec3(0.0, 105.0, 0.0),
        Orientation = Quat.FromHeading(0.0),
        MassKg = 15_000.0,
        FuelKg = 2_000.0,
    };

    private static FormationCatalog Catalog() =>
        FormationCatalog.Load(Path.Combine(
            AppContext.BaseDirectory, "ai", "formations.json"));
}
