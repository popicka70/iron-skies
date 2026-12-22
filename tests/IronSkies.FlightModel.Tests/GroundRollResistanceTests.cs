using System.IO;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0069: unbraked roll-out by surface and a parked aircraft that stays parked.</summary>
public sealed class GroundRollResistanceTests
{
    private const double Dt = 1.0 / 240.0;

    private sealed class Ground(GroundSurfaceKind kind, double grade = 0.0) : IGroundSurface, ISurfaceMaterialQuery
    {
        public double HeightAt(double eastMeters, double northMeters) => northMeters * grade;
        public SurfaceSample SurfaceAt(double eastMeters, double northMeters) => new(kind);
    }

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static double RollOutMetres(string id, GroundSurfaceKind kind)
    {
        AircraftDefinition definition = Load(id);
        var sim = new AircraftSimulator(
            definition, AircraftState.CreateOnGround(definition, 0.0, speedMs: 40.0), new Ground(kind));
        var controls = new Controls(Throttle: 0.0, GearDown: 1.0, Elevator: 0.4);
        double distance = 0.0;
        for (int i = 0; i < 240 * 150 && sim.State.VelocityEnu.Length > 0.5; i++)
        {
            sim.Step(controls, Dt);
            distance += sim.State.VelocityEnu.Length * Dt;
        }

        Assert.False(sim.Crashed);
        Assert.True(sim.State.VelocityEnu.Length <= 0.5, $"{id} still rolling on {kind}");
        return distance;
    }

    [Theory]
    [InlineData("b25j")]
    [InlineData("lancaster-b1")]
    [InlineData("p38j")]
    public void UnbrakedRollOut_IsMuchShorterOffTheHardSurface(string id)
    {
        double tarmac = RollOutMetres(id, GroundSurfaceKind.Tarmac);
        double grass = RollOutMetres(id, GroundSurfaceKind.Grass);
        double field = RollOutMetres(id, GroundSurfaceKind.RoughField);

        Assert.True(grass < tarmac * 0.60, $"{id}: grass {grass:F0} m vs tarmac {tarmac:F0} m");
        Assert.True(field < tarmac * 0.40, $"{id}: field {field:F0} m vs tarmac {tarmac:F0} m");
    }

    [Theory]
    [InlineData("spitfire-mk9", 0.015, 0.0)]
    [InlineData("spitfire-mk9", 0.0, -8.0)]
    [InlineData("b17g", 0.015, 0.0)]
    [InlineData("b17g", 0.0, -8.0)]
    [InlineData("p51d-25", 0.015, -8.0)]
    [InlineData("c47", -0.015, 0.0)]
    public void ParkedAircraft_DoesNotCreepOnGradeOrInHeadwind(string id, double grade, double windNorthMs)
    {
        AircraftDefinition definition = Load(id);
        var sim = new AircraftSimulator(
            definition, AircraftState.CreateOnGround(definition, 0.0), new Ground(GroundSurfaceKind.Tarmac, grade))
        {
            WindVelocityEnu = new Vec3(0.0, windNorthMs, 0.0),
        };
        var idle = new Controls(Throttle: 0.0, GearDown: 1.0);
        for (int i = 0; i < 240 * 5; i++)
        {
            sim.Step(idle, Dt);
        }

        double settled = sim.State.Position.Y;
        for (int i = 0; i < 240 * 60; i++)
        {
            sim.Step(idle, Dt);
        }

        Assert.InRange(sim.State.Position.Y - settled, -0.02, 0.02);
    }

    [Fact]
    public void RoughField_ResistsMoreThanAnyRunwaySurface()
    {
        double field = SurfaceMaterialTable.Get(GroundSurfaceKind.RoughField).RollingFriction;
        foreach (GroundSurfaceKind kind in new[]
                 {
                     GroundSurfaceKind.Concrete, GroundSurfaceKind.Tarmac, GroundSurfaceKind.SommerfeldTrack,
                     GroundSurfaceKind.CrushedLimestone, GroundSurfaceKind.CompactedEarth, GroundSurfaceKind.Grass,
                 })
        {
            Assert.True(field > SurfaceMaterialTable.Get(kind).RollingFriction, kind.ToString());
        }
    }
}
