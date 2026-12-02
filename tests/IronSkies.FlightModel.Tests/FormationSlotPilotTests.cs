using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public class FormationSlotPilotTests
{
    private const double Dt = 1.0 / 240.0;

    [Fact]
    public void SlotPilot_SettlesIntoLevelFlightSlot()
    {
        var leader = State(new Vec3(0.0, 0.0, 1400.0), 0.0, 105.0);
        var follower = State(new Vec3(180.0, -280.0, 1250.0), 0.08, 90.0);
        var pilot = new FormationSlotPilot();
        var slot = new FormationSlot(90.0, 120.0, 25.0);
        double lastError = double.MaxValue;

        for (int tick = 0; tick < 120 * 240; tick++)
        {
            AdvanceLeader(leader, 0.0);
            _ = pilot.Compute(follower, leader, slot, 0.68, 0.0, Dt);
            AdvanceFollower(follower, pilot);
            lastError = pilot.StationErrorMeters;
        }

        Assert.True(
            lastError <= 15.0,
            $"station error {lastError:F2} m at {follower.Position}, desired {pilot.DesiredPosition}");
    }

    [Fact]
    public void SlotPilot_HoldsStationThroughNinetyDegreeTurn()
    {
        const double bank = 20.0 * DeterministicMath.DegToRad;
        const double speed = 105.0;
        double turnRate = 9.80665
            * DeterministicMath.Sin(bank)
            / (speed * DeterministicMath.Cos(bank));
        double quarterTurnSeconds = DeterministicMath.HalfPi / turnRate;
        var leader = State(new Vec3(0.0, 0.0, 1400.0), 0.0, speed);
        var slot = new FormationSlot(-80.0, 140.0, 20.0);
        var pilot = new FormationSlotPilot();
        var follower = AtSlot(leader, slot, speed);
        double leaderHeading = 0.0;
        double maximumError = 0.0;

        for (int tick = 0; tick < (int)(quarterTurnSeconds * 240.0); tick++)
        {
            leader.AngularVelocityBody = new Vec3(0.0, 0.0, turnRate);
            _ = pilot.Compute(follower, leader, slot, 0.74, bank, Dt);
            maximumError = DeterministicMath.Max(
                maximumError, pilot.StationErrorMeters);
            AdvanceFollower(follower, pilot);
            leaderHeading += turnRate * Dt;
            AdvanceLeader(leader, leaderHeading);
        }

        Assert.True(maximumError <= 60.0, $"p95 proxy maximum error {maximumError:F2} m");
        Assert.True(
            pilot.DesiredAirspeedMs > speed,
            $"outside slot speed {pilot.DesiredAirspeedMs:F2} did not exceed leader speed");
    }

    [Fact]
    public void SlotPilot_BuildsDesiredPointInLeaderFrame()
    {
        var leader = State(new Vec3(100.0, 200.0, 1500.0), DeterministicMath.HalfPi, 105.0);
        var follower = State(new Vec3(100.0, 200.0, 1500.0), DeterministicMath.HalfPi, 105.0);
        var pilot = new FormationSlotPilot();

        _ = pilot.Compute(
            follower,
            leader,
            new FormationSlot(60.0, 80.0, 20.0),
            0.7,
            0.0,
            Dt);

        Assert.Equal(20.0, pilot.DesiredPosition.X, 4);
        Assert.Equal(140.0, pilot.DesiredPosition.Y, 4);
        Assert.Equal(1480.0, pilot.DesiredPosition.Z, 4);
    }

    private static AircraftState State(Vec3 position, double heading, double speed) => new()
    {
        Position = position,
        VelocityEnu = Quat.FromHeading(heading).Rotate(new Vec3(speed, 0.0, 0.0)),
        Orientation = Quat.FromHeading(heading),
        MassKg = 15_000.0,
        FuelKg = 2_000.0,
    };

    private static AircraftState AtSlot(
        AircraftState leader,
        FormationSlot slot,
        double speed)
    {
        Vec3 forward = leader.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = leader.Orientation.Rotate(Vec3.UnitY);
        Vec3 down = leader.Orientation.Rotate(Vec3.UnitZ);
        return State(
            leader.Position + right * slot.RightMeters
                - forward * slot.BackMeters
                + down * slot.DownMeters,
            0.0,
            speed);
    }

    private static void AdvanceLeader(AircraftState leader, double heading)
    {
        leader.Orientation = Quat.FromHeading(heading);
        leader.VelocityEnu = leader.Orientation.Rotate(new Vec3(105.0, 0.0, 0.0));
        leader.Position += leader.VelocityEnu * Dt;
    }

    private static void AdvanceFollower(
        AircraftState follower,
        FormationSlotPilot pilot)
    {
        double currentSpeed = follower.VelocityEnu.Length;
        double newSpeed = DeterministicMath.Lerp(
            currentSpeed,
            pilot.DesiredAirspeedMs,
            0.025);
        Vec3 forward = follower.Orientation.Rotate(Vec3.UnitX);
        double currentHeading = DeterministicMath.Atan2(forward.X, forward.Y);
        double turnBank = pilot.DesiredBankRad;
        double turnRate = 9.80665
            * DeterministicMath.Sin(turnBank)
            / (DeterministicMath.Max(newSpeed, 20.0)
                * DeterministicMath.Cos(turnBank));
        double heading = currentHeading + turnRate * Dt;
        follower.Orientation = Quat.FromHeading(heading);
        follower.VelocityEnu = follower.Orientation.Rotate(
            new Vec3(newSpeed, 0.0, -pilot.DesiredPitchRad * newSpeed));
        follower.Position += follower.VelocityEnu * Dt;
    }
}
