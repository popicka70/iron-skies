using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public class FuelMassTests
{
    private const string Header = """
        "id":"tank-test","displayName":"Tank test","emptyMassKg":900,"fuelMassKg":100,
        "wingAreaM2":22.5,"wingSpanM":11.2,"meanChordM":2,"alphaStallDeg":16,"stallBlendDeg":3,
        "ixxKgM2":1200,"iyyKgM2":2200,"izzKgM2":3200,
        "fuelBurnKgPerSecondAtFullThrottle":0.05,"maxStaticThrustN":8000,
        "propellerEfficiency":0.85,"maxRpm":3000,"idleRpm":600,"rpmLagSeconds":0.5,
        "maxManifoldPressureInHg":50,"coolantMaxC":110,"oilMaxC":110
        """;
    private const string Tanks = """
        "fuelTanks":[
          {"name":"left","arm":[0,-2,0],"capacityKg":30,"drainGroup":1},
          {"name":"aft","arm":[-2,0,1],"capacityKg":60,"initialKg":40,"drainGroup":0},
          {"name":"right","arm":[0,2,0],"capacityKg":30,"drainGroup":1}
        ]
        """;

    private static AircraftDefinition LoadTanks() => AircraftLoader.Parse($"{{{Header},{Tanks}}}");

    [Fact]
    public void AftTankDrainsFirst_AndInertiaIsTranslatedAboutTheNewCenter()
    {
        var model = new FuelMassModel(LoadTanks());
        var full = model.At(100);
        Assert.Equal(Vec3.Zero, full.CenterBody);
        Assert.Equal(new Vec3(1200, 2200, 3200), full.Inertia.Diagonal);
        Assert.Equal(Vec3.Zero, full.Inertia.Products);

        var drained = model.At(60);
        Vec3 expectedCenter = new Vec3(80, 0, -40) / 960;
        Assert.Equal(expectedCenter, drained.CenterBody);
        Assert.Equal(2200 - 40 * 5 - 960 * expectedCenter.LengthSquared, drained.Inertia.Diagonal.Y, 10);
        Assert.Equal(-80 + 960 * expectedCenter.X * expectedCenter.Z, drained.Inertia.Products.Y, 10);
        Assert.Equal(0, model.At(30).CenterBody.Y);
        Assert.Equal(0, model.At(0).Inertia.Products.X);

        var appliedMoment = new Vec3(4, -2, 10);
        Assert.InRange((drained.Inertia.Multiply(drained.Inertia.Solve(appliedMoment)) - appliedMoment)
            .Length, 0, 1e-12);
    }

    [Fact]
    public void MustangDrainingTheFuselageToLandingReserveMovesTheCenterForward()
    {
        var definition = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "p51d-25"));
        var model = new FuelMassModel(definition);

        var atReserve = model.At(367.2);
        Assert.Equal(40.8 * 1.50 / (definition.MassKg - 40.8), atReserve.CenterBody.X, 10);
        Assert.Equal(0, atReserve.CenterBody.Y);
        Assert.True(atReserve.Inertia.Diagonal.Y < model.At(definition.FuelMassKg).Inertia.Diagonal.Y);
        Assert.True(model.At(68).CenterBody.X > atReserve.CenterBody.X);
        Assert.True(model.At(0).CenterBody.X > model.At(68).CenterBody.X);
    }

    [Theory]
    [InlineData("""{"name":"bad arm","arm":[1,2],"capacityKg":100}""")]
    [InlineData("""{"name":"overfilled","arm":[0,0,0],"capacityKg":99,"initialKg":100}""")]
    [InlineData("""{"name":"mismatched","arm":[0,0,0],"capacityKg":90}""")]
    [InlineData("""{"name":"too far","arm":[-330,0,0],"capacityKg":100}""")]
    public void InvalidTankDataIsRejected(string tank)
    {
        var error = Record.Exception(() => AircraftLoader.Parse($"{{{Header},\"fuelTanks\":[{tank}]}}"));
        Assert.True(error is InvalidDataException or InvalidOperationException, error?.ToString());
    }

    [Fact]
    public void NoTankData_KeepsTheLegacyTrajectoryBitIdentical()
    {
        var fromJson = AircraftLoader.Parse($"{{{Header}}}");
        var legacy = AircraftLoader.Parse($"{{{Header},\"fixedPayloadKg\":0,\"fuelTanks\":null}}");
        Assert.Null(fromJson.FuelTanks);
        Assert.Equal(Fly(legacy).State.StateHash(), Fly(fromJson).State.StateHash());
    }

    [Fact]
    public void OptInSimulation_BurnsFuelMovesCenterAndDoesNotAllocate()
    {
        AircraftDefinition d = LoadTanks();
        var sim = Fly(d);
        Assert.True(sim.State.FuelKg < d.FuelMassKg);
        Assert.True(sim.CenterOfGravityBody.X > 0);
        Assert.True(sim.CenterOfGravityBody.Z < 0);
        Assert.Equal(sim.State.StateHash(), Fly(d).State.StateHash());
        var controls = new Controls(Throttle: 0.8);
        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => sim = Fly(d),
            body: () =>
            {
                for (int i = 0; i < 240; i++)
                    sim.Step(controls, 1.0 / 240);
            });
        Assert.Equal(0, allocated);
    }

    private static AircraftSimulator Fly(AircraftDefinition definition)
    {
        var sim = new AircraftSimulator(definition, AircraftState.CreateAirborne(definition, 2000, 130));
        for (int i = 0; i < 480; i++)
            sim.Step(new Controls(Throttle: 0.8, Elevator: 0.05), 1.0 / 240);
        return sim;
    }
}
