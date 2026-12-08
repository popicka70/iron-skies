using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

public sealed class MosquitoFb6DataTests(ITestOutputHelper output)
{
    private const double KgPerPound = 0.45359237;
    private const double MetresPerFoot = 0.3048;
    private const double MpsPerMph = 0.44704;

    private static AircraftDefinition Load() => AircraftLoader.LoadFromDirectory(
        Path.Combine(AppContext.BaseDirectory, "aircraft", "mosquito-fb6"));

    [Theory]
    [InlineData(12000, 20000, 368)]
    [InlineData(14000, 19100, 383)] // Approximate reading of Hatfield Fig. 2, April no-tanks curve.
    public void CleanLevelSpeedInFullSupercharger(int heightFt, int weightLb, int expectedMph)
    {
        var aircraft = Load();
        double altitude = heightFt * MetresPerFoot;
        double weight = weightLb * KgPerPound * Isa.Gravity;
        double lo = 130, hi = 200;
        for (int i = 0; i < 40; i++)
        {
            double speed = (lo + hi) / 2;
            if (ExcessPower(aircraft, weight, altitude, speed, 0, 1, 1) > 0)
                lo = speed;
            else
                hi = speed;
        }
        double mph = (lo + hi) / (2 * MpsPerMph);
        output.WriteLine($"Clean full-throttle level speed at {heightFt:N0} ft: {mph:F1} mph TAS");
        Assert.InRange(mph, expectedMph * 0.97, expectedMph * 1.03);
    }

    [Theory]
    [InlineData(10400, 1740, 200, 0)]
    [InlineData(17000, 1440, 221, 1)]
    public void RadiatorsOpenClimbAtBoscombe(int altitudeFt, int rateFpm, int trueSpeedMph, int gear)
    {
        var aircraft = Load();
        double weight = 21020 * KgPerPound * Isa.Gravity;
        double altitude = altitudeFt * MetresPerFoot;
        // Approximate +9 lb / 2,850 rpm climb power as a fraction of all-out brake power.
        double rate = ExcessPower(aircraft, weight, altitude, trueSpeedMph * MpsPerMph,
            1, 0.89, gear, externalCd: 0.001) / weight;
        double climbFpm = rate * 60 / MetresPerFoot;
        output.WriteLine($"Climb at {altitudeFt:N0} ft: {climbFpm:F0} ft/min");
        Assert.InRange(climbFpm, rateFpm * 0.95, rateFpm * 1.05);
    }

    [Fact]
    public void PowerOffStallAtPilotsNotesWeight()
    {
        var aircraft = Load();
        double weight = 18000 * KgPerPound * Isa.Gravity;
        double clMax = Enumerable.Range(0, 31)
            .Max(alpha => AeroModel.LiftCoefficient(aircraft, alpha * System.Math.PI / 180, 0, 0));
        double stall = System.Math.Sqrt(2 * weight / (Isa.SeaLevelDensityKgM3 * aircraft.WingAreaM2 * clMax));
        double knots = stall * 3600 / 1852;
        output.WriteLine($"Power-off clean stall: {knots:F1} kt ({stall / MpsPerMph:F1} mph)");
        // ~105 mph (91.2 kt) at 18,000 lb with calibrated CLmax = 1.40 (Spec 0023 Phase 3).
        Assert.InRange(knots, 91.2 * 0.95, 91.2 * 1.05);
    }

    [Theory]
    [InlineData(0)]
    [InlineData(1)]
    public void FeatheredTwinCanHoldHeadingAndAltitude(int failed)
    {
        var aircraft = Load();
        var state = AircraftState.CreateAirborne(aircraft, 1200, 85, 0);
        var sim = new AircraftSimulator(aircraft, state);
        sim.SetGearAndFlaps(0, 0);
        sim.SetEngineFailed(failed, true);
        sim.SetEngineFeathered(failed, true);
        double loss = 0, maxHeading = 0, maxBank = 0;
        for (int i = 0; i < 20 * 240; i++)
        {
            var s = sim.State;
            var q = s.Orientation;
            var forward = q.Rotate(Vec3.UnitX);
            double bank = System.Math.Asin(q.Rotate(Vec3.UnitY).Z);
            double pitch = System.Math.Asin(forward.Z);
            double heading = System.Math.Atan2(forward.X, forward.Y);
            double altitudeError = s.AltitudeMeters - 1200;
            double pitchTarget = System.Math.Clamp(
                0.08 - altitudeError * 0.0007 - s.VelocityEnu.Z * 0.023, -0.07, 0.14);
            var rates = s.AngularVelocityBody;
            sim.Step(new Controls(
                Throttle: 1, GearDown: 0, Mixture: 0.85,
                Elevator: System.Math.Clamp((pitchTarget - pitch) * 2.4 - rates.Y * 1.5, -0.5, 0.5),
                Aileron: System.Math.Clamp(bank * 1.8 - rates.X * 0.7, -0.8, 0.8),
                Rudder: System.Math.Clamp(-heading * 2.8 - rates.Z * 1.8, -1, 1)), 1.0 / 240);
            loss = System.Math.Max(loss, -altitudeError);
            maxHeading = System.Math.Max(maxHeading, System.Math.Abs(heading));
            maxBank = System.Math.Max(maxBank, System.Math.Abs(bank));
        }
        output.WriteLine($"Engine {failed} feathered: {loss:F1} m loss, "
            + $"{maxHeading * 180 / System.Math.PI:F1}° heading, "
            + $"{maxBank * 180 / System.Math.PI:F1}° bank, {sim.State.VelocityEnu.Length:F1} m/s final");
        Assert.True(sim.State.IsFinite);
        Assert.InRange(loss, 0, 45);
        Assert.InRange(maxHeading, 0, 0.26);
        Assert.InRange(maxBank, 0, 0.26);
        Assert.True(sim.State.VelocityEnu.Length > 65);
    }

    private static double ExcessPower(AircraftDefinition aircraft, double weight, double altitude,
        double speed, double radiator, double powerFraction, int gear, double externalCd = 0)
    {
        var air = Isa.Sample(altitude);
        double qArea = 0.5 * air.DensityKgM3 * speed * speed * aircraft.WingAreaM2;
        double lo = 0, hi = 15 * System.Math.PI / 180;
        for (int i = 0; i < 40; i++)
        {
            double alpha = (lo + hi) / 2;
            if (AeroModel.LiftCoefficient(aircraft, alpha, 0, 0) * qArea < weight)
                lo = alpha;
            else
                hi = alpha;
        }
        double drag = qArea * (AeroModel.DragCoefficient(aircraft, (lo + hi) / 2, 0, 0, 0, radiator) + externalCd);
        double thrust = aircraft.EngineUnits.Sum(engine =>
        {
            var selected = new SuperchargerGearbox([engine.SuperchargerGears![gear]]);
            return System.Math.Min(selected.PowerWattsAt(altitude, air.DensityRatio) * engine.PropellerEfficiency
                * powerFraction / speed, engine.MaxStaticThrustN);
        });
        return (thrust - drag) * speed;
    }
}
