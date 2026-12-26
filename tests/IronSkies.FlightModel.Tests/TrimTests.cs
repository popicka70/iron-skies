using IronSkies.FlightModel.Aircraft;

namespace IronSkies.FlightModel.Tests;

public sealed class TrimTests
{
    private const double Dt = 1.0 / 240.0;

    [Fact]
    public void AircraftLoader_AbsentTrimIsElevatorOnly()
    {
        AircraftDefinition definition = AircraftLoader.Parse(MinimalJson(""));

        Assert.True(definition.Trim.Elevator);
        Assert.False(definition.Trim.Aileron);
        Assert.False(definition.Trim.Rudder);
        Assert.Equal(0.10, definition.TrimAileronAuthority, 1e-12);
        Assert.Equal(0.20, definition.TrimRudderAuthority, 1e-12);
    }

    [Fact]
    public void AircraftLoader_ReadsTrimFitAndAuthorities()
    {
        AircraftDefinition definition = AircraftLoader.Parse(MinimalJson(
            """
              "trim": {
                "elevator": true,
                "aileron": true,
                "rudder": true
              },
              "trimAileronAuthority": 0.12,
              "trimRudderAuthority": 0.18
            """));

        Assert.Equal(new TrimFit(true, true, true), definition.Trim);
        Assert.Equal(0.12, definition.TrimAileronAuthority, 1e-12);
        Assert.Equal(0.18, definition.TrimRudderAuthority, 1e-12);
    }

    [Theory]
    [InlineData("hurricane-mk2b", false, true)]
    [InlineData("il2m3", false, true)]
    [InlineData("spitfire-mk2a", false, true)]
    [InlineData("spitfire-mk9", false, true)]
    [InlineData("spitfire-mk14", false, true)]
    [InlineData("p51d-25", true, true)]
    [InlineData("p47b", true, true)]
    [InlineData("p47d-25", true, true)]
    [InlineData("typhoon-1b", false, true)]
    [InlineData("tempest-v", false, true)]
    [InlineData("bf109-f2", false, false)]
    [InlineData("bf109-g6", false, false)]
    [InlineData("bf109-k4", false, false)]
    [InlineData("fw190-a8", false, false)]
    [InlineData("fw190-d9", false, false)]
    [InlineData("b17g", true, true)]
    [InlineData("b24j", true, true)]
    [InlineData("b25j", true, true)]
    [InlineData("b26b", true, true)]
    [InlineData("a20g", true, true)]
    [InlineData("lancaster-b1", true, true)]
    [InlineData("halifax-b3", true, true)]
    [InlineData("wellington-bx", true, true)]
    [InlineData("pe2", true, true)]
    [InlineData("hs129", true, true)]
    [InlineData("il4", true, true)]
    [InlineData("tu2", true, true)]
    [InlineData("ju88-a4", false, true)]
    [InlineData("he111-h16", true, true)]
    [InlineData("bf110-g4", false, true)]
    [InlineData("ju52-3m", false, false)]
    [InlineData("c47", true, true)]
    [InlineData("mosquito-fb6", true, true)]
    [InlineData("p38j", true, true)]
    [InlineData("p39q", true, true)]
    [InlineData("me262-a1a", false, true)]
    [InlineData("ar234-b2", false, true)]
    [InlineData("ho229-v3", false, true)]
    [InlineData("me163-b1a", false, true)]
    [InlineData("yak3", false, false)]
    [InlineData("la7", false, true)]
    [InlineData("i16", false, false)]
    public void FlyableAircraft_HaveDocumentedTrimFit(
        string aircraftId, bool aileron, bool rudder)
    {
        AircraftDefinition definition = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", aircraftId));

        Assert.True(definition.Trim.Elevator);
        Assert.Equal(aileron, definition.Trim.Aileron);
        Assert.Equal(rudder, definition.Trim.Rudder);
    }

    [Fact]
    public void UnfittedAileronAndRudderTrim_IsByteIdenticalToZero()
    {
        AircraftDefinition definition = Definition(TrimFit.ElevatorOnly);
        var neutral = Simulate(definition, new Controls(Throttle: 0.7));
        var trimmed = Simulate(
            definition,
            new Controls(Throttle: 0.7, TrimAileron: 1.0, TrimRudder: -1.0));

        Assert.Equal(neutral.State.StateHash(), trimmed.State.StateHash());
        Assert.Equal(neutral.State.Position, trimmed.State.Position);
        Assert.Equal(neutral.State.VelocityEnu, trimmed.State.VelocityEnu);
        Assert.Equal(neutral.State.Orientation, trimmed.State.Orientation);
    }

    [Fact]
    public void FittedAileronAndRudderTrim_ChangeRollAndYawAtFixedStick()
    {
        AircraftDefinition definition = Definition(new TrimFit(true, true, true));
        AircraftSimulator neutral = Simulate(definition, new Controls(Throttle: 0.7));
        AircraftSimulator rollTrim = Simulate(
            definition, new Controls(Throttle: 0.7, TrimAileron: 1.0));
        AircraftSimulator yawTrim = Simulate(
            definition, new Controls(Throttle: 0.7, TrimRudder: 1.0));

        Assert.True(
            rollTrim.State.AngularVelocityBody.X >
            neutral.State.AngularVelocityBody.X + 0.001,
            $"roll trim rate {rollTrim.State.AngularVelocityBody.X:F9} rad/s was not greater than neutral {neutral.State.AngularVelocityBody.X:F9}");
        Assert.True(
            System.Math.Abs(
                yawTrim.State.AngularVelocityBody.Z
                - neutral.State.AngularVelocityBody.Z) > 0.001,
            $"yaw trim rate {yawTrim.State.AngularVelocityBody.Z:F9} rad/s did not differ from neutral {neutral.State.AngularVelocityBody.Z:F9}");
    }

    private static AircraftDefinition Definition(TrimFit fit) => new()
    {
        Id = "trim-test",
        DisplayName = "Trim test",
        Trim = fit,
        TrimAileronAuthority = 0.10,
        TrimRudderAuthority = 0.20,
    };

    private static AircraftSimulator Simulate(AircraftDefinition definition, Controls controls)
    {
        var simulator = new AircraftSimulator(
            definition,
            AircraftState.CreateAirborne(definition, 2000.0, 120.0),
            FlatGround.Instance);
        for (int i = 0; i < 240; i++)
        {
            simulator.Step(controls, Dt);
        }

        return simulator;
    }

    private static string MinimalJson(string extra) =>
        """
        {
          "id": "trim-test",
          "displayName": "Trim test",
          "wingAreaM2": 22.5,
          "wingSpanM": 11.2,
          "meanChordM": 2.0,
          "emptyMassKg": 3000,
          "fuelMassKg": 400,
          "ixxKgM2": 1200,
          "iyyKgM2": 2200,
          "izzKgM2": 3200,
          "alphaStallDeg": 16,
          "stallBlendDeg": 3,
          "maxStaticThrustN": 8000,
          "propellerEfficiency": 0.85,
          "fuelBurnKgPerSecondAtFullThrottle": 0.05,
          "idleRpm": 600,
          "maxRpm": 2800,
          "rpmLagSeconds": 1,
          "maxManifoldPressureInHg": 36,
          "boostLimitSeconds": 300,
          "coolantMaxC": 135,
          "oilMaxC": 95
        """ + (string.IsNullOrWhiteSpace(extra) ? "" : ",\n" + extra) + "\n}";
}
