using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;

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
    [InlineData("he177", true, true)]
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
    [InlineData("a6m2", true, true)]
    [InlineData("a6m5", true, true)]
    [InlineData("cr42", false, false)]
    [InlineData("ki43", false, true)]
    [InlineData("mc202", false, false)]
    [InlineData("sm79", true, true)]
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

    [Fact]
    public void TrimInputModel_DigitalTrimRate_IsExactOneThirdOfLegacyRate()
    {
        const double legacyRate = 0.6;
        Assert.Equal(legacyRate / 3.0, TrimInputModel.DigitalTrimRatePerSecond, 15);
        Assert.Equal(0.2, TrimInputModel.DigitalTrimRatePerSecond, 15);
    }

    [Fact]
    public void TrimInputModel_StepAxis_AdvancesAllThreeAxesAtOneThirdRateAndClamps()
    {
        double elev = 0.0;
        double ail = 0.0;
        double rud = 0.0;

        // 50 ms tap (12 ticks at 240 Hz) moves each axis by exactly 0.01 (1 HUD step).
        for (int i = 0; i < 12; i++)
        {
            elev = TrimInputModel.StepAxis(
                elev, resetPressed: false, analogAxisAvailable: false, analogAxisValue: 0.0,
                TrimInputModel.CombineDigitalDirection(true, false, false, false), Dt);
            ail = TrimInputModel.StepAxis(
                ail, resetPressed: false, analogAxisAvailable: false, analogAxisValue: 0.0,
                TrimInputModel.CombineDigitalDirection(true, false, false, false), Dt);
            rud = TrimInputModel.StepAxis(
                rud, resetPressed: false, analogAxisAvailable: false, analogAxisValue: 0.0,
                TrimInputModel.CombineDigitalDirection(false, true, false, false), Dt);
        }

        Assert.Equal(0.01, elev, 12);
        Assert.Equal(0.01, ail, 12);
        Assert.Equal(-0.01, rud, 12);

        // Continue holding to 1.0 s total (228 more ticks): each axis reaches exact ±0.2.
        for (int i = 0; i < 228; i++)
        {
            elev = TrimInputModel.StepAxis(
                elev, false, false, 0.0,
                TrimInputModel.CombineDigitalDirection(true, false, false, false), Dt);
            ail = TrimInputModel.StepAxis(
                ail, false, false, 0.0,
                TrimInputModel.CombineDigitalDirection(true, false, false, false), Dt);
            rud = TrimInputModel.StepAxis(
                rud, false, false, 0.0,
                TrimInputModel.CombineDigitalDirection(false, true, false, false), Dt);
        }

        Assert.Equal(0.2, elev, 12);
        Assert.Equal(0.2, ail, 12);
        Assert.Equal(-0.2, rud, 12);

        // Holding for another 5.0 s clamps cleanly to [-1.0, +1.0].
        for (int i = 0; i < 1200; i++)
        {
            elev = TrimInputModel.StepAxis(elev, false, false, 0.0, 1.0, Dt);
            ail = TrimInputModel.StepAxis(ail, false, false, 0.0, 1.0, Dt);
            rud = TrimInputModel.StepAxis(rud, false, false, 0.0, -1.0, Dt);
        }

        Assert.Equal(1.0, elev, 12);
        Assert.Equal(1.0, ail, 12);
        Assert.Equal(-1.0, rud, 12);
    }

    [Fact]
    public void TrimInputModel_CombineDigitalDirection_PreventsDoubleRateAndCancelsOpposing()
    {
        Assert.Equal(0.0, TrimInputModel.CombineDigitalDirection(false, false, false, false));
        Assert.Equal(1.0, TrimInputModel.CombineDigitalDirection(true, false, false, false));
        Assert.Equal(-1.0, TrimInputModel.CombineDigitalDirection(false, true, false, false));
        Assert.Equal(1.0, TrimInputModel.CombineDigitalDirection(false, false, true, false));
        Assert.Equal(-1.0, TrimInputModel.CombineDigitalDirection(false, false, false, true));

        // Simultaneous keyboard + HOTAS digital button in same direction stays at 1x rate (not 2x).
        Assert.Equal(1.0, TrimInputModel.CombineDigitalDirection(true, false, true, false));
        Assert.Equal(-1.0, TrimInputModel.CombineDigitalDirection(false, true, false, true));

        // Opposing inputs cancel cleanly to 0.
        Assert.Equal(0.0, TrimInputModel.CombineDigitalDirection(true, true, false, false));
        Assert.Equal(0.0, TrimInputModel.CombineDigitalDirection(true, false, false, true));
        Assert.Equal(0.0, TrimInputModel.CombineDigitalDirection(false, true, true, false));
    }

    [Fact]
    public void TrimInputModel_AnalogHotasAxis_MapsDirectlyWithoutScaling_AndResetZeroes()
    {
        // Analog HOTAS trim axes map 1:1 directly without applying the 1/3 digital rate.
        Assert.Equal(0.75, TrimInputModel.StepAxis(0.10, false, true, 0.75, -1.0, Dt), 12);
        Assert.Equal(-0.42, TrimInputModel.StepAxis(0.10, false, true, -0.42, 1.0, Dt), 12);
        Assert.Equal(1.0, TrimInputModel.StepAxis(0.0, false, true, 1.5, 0.0, Dt), 12);
        Assert.Equal(-1.0, TrimInputModel.StepAxis(0.0, false, true, -1.5, 0.0, Dt), 12);

        // Reset zeroes trim immediately regardless of previous trim, digital input, or analog axis.
        Assert.Equal(0.0, TrimInputModel.StepAxis(0.65, true, false, 0.0, 1.0, Dt), 12);
        Assert.Equal(0.0, TrimInputModel.StepAxis(-0.40, true, true, 0.80, -1.0, Dt), 12);

        // Non-finite inputs never propagate NaN/Infinity.
        Assert.Equal(0.0, TrimInputModel.StepAxis(double.NaN, false, false, 0.0, 0.0, Dt), 12);
        Assert.Equal(0.0, TrimInputModel.StepAxis(0.0, false, true, double.NaN, 0.0, Dt), 12);
        Assert.Equal(0.25, TrimInputModel.StepAxis(0.25, false, false, 0.0, double.NaN, Dt), 12);
        Assert.Equal(0.25, TrimInputModel.StepAxis(0.25, false, false, 0.0, 1.0, double.NaN), 12);
        Assert.Equal(0.25, TrimInputModel.StepAxis(0.25, false, false, 0.0, 1.0, -0.1), 12);
    }

    [Fact]
    public void TrimInputModel_StepAxis_AllocatesZeroBytes()
    {
        double trim = 0.0;
        // Warm up JIT.
        trim = TrimInputModel.StepAxis(trim, false, false, 0.0, 1.0, Dt);

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            double local = 0.0;
            for (int i = 0; i < 10_000; i++)
            {
                double dir = TrimInputModel.CombineDigitalDirection((i & 1) == 0, (i & 1) != 0, false, false);
                local = TrimInputModel.StepAxis(local, false, false, 0.0, dir, Dt);
            }

            Assert.True(double.IsFinite(local));
        });

        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void TrimInputModel_KeyboardHold_ProducesFinerPitchRollYawThanLegacyRate()
    {
        AircraftDefinition definition = Definition(new TrimFit(true, true, true));

        double newElev = 0.0, newAil = 0.0, newRud = 0.0;
        double legacyElev = 0.0, legacyAil = 0.0, legacyRud = 0.0;
        // Simulate 0.5 s key hold (120 ticks at 240 Hz).
        for (int i = 0; i < 120; i++)
        {
            newElev = TrimInputModel.StepAxis(newElev, false, false, 0.0, 1.0, Dt);
            newAil = TrimInputModel.StepAxis(newAil, false, false, 0.0, 1.0, Dt);
            newRud = TrimInputModel.StepAxis(newRud, false, false, 0.0, 1.0, Dt);

            legacyElev = TrimInputModel.StepAxis(legacyElev, false, false, 0.0, 1.0, Dt, ratePerSecond: 0.6);
            legacyAil = TrimInputModel.StepAxis(legacyAil, false, false, 0.0, 1.0, Dt, ratePerSecond: 0.6);
            legacyRud = TrimInputModel.StepAxis(legacyRud, false, false, 0.0, 1.0, Dt, ratePerSecond: 0.6);
        }

        Assert.Equal(0.1, newElev, 12);
        Assert.Equal(0.3, legacyElev, 12);
        Assert.Equal(0.1, newAil, 12);
        Assert.Equal(0.3, legacyAil, 12);
        Assert.Equal(0.1, newRud, 12);
        Assert.Equal(0.3, legacyRud, 12);

        AircraftSimulator neutral = Simulate(definition, new Controls(Throttle: 0.7));
        AircraftSimulator finePitch = Simulate(definition, new Controls(Throttle: 0.7, TrimElevator: newElev));
        AircraftSimulator coarsePitch = Simulate(definition, new Controls(Throttle: 0.7, TrimElevator: legacyElev));
        AircraftSimulator fineRoll = Simulate(definition, new Controls(Throttle: 0.7, TrimAileron: newAil));
        AircraftSimulator coarseRoll = Simulate(definition, new Controls(Throttle: 0.7, TrimAileron: legacyAil));
        AircraftSimulator fineYaw = Simulate(definition, new Controls(Throttle: 0.7, TrimRudder: newRud));
        AircraftSimulator coarseYaw = Simulate(definition, new Controls(Throttle: 0.7, TrimRudder: legacyRud));

        double finePitchDelta = System.Math.Abs(finePitch.State.AngularVelocityBody.Y - neutral.State.AngularVelocityBody.Y);
        double coarsePitchDelta = System.Math.Abs(coarsePitch.State.AngularVelocityBody.Y - neutral.State.AngularVelocityBody.Y);
        double fineRollDelta = System.Math.Abs(fineRoll.State.AngularVelocityBody.X - neutral.State.AngularVelocityBody.X);
        double coarseRollDelta = System.Math.Abs(coarseRoll.State.AngularVelocityBody.X - neutral.State.AngularVelocityBody.X);
        double fineYawDelta = System.Math.Abs(fineYaw.State.AngularVelocityBody.Z - neutral.State.AngularVelocityBody.Z);
        double coarseYawDelta = System.Math.Abs(coarseYaw.State.AngularVelocityBody.Z - neutral.State.AngularVelocityBody.Z);

        Assert.True(finePitchDelta > 0.0 && finePitchDelta < coarsePitchDelta);
        Assert.True(fineRollDelta > 0.0 && fineRollDelta < coarseRollDelta);
        Assert.True(fineYawDelta > 0.0 && fineYawDelta < coarseYawDelta);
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
