using System;
using System.IO;
using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Propulsion;
using Xunit;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Unit tests for ADR-0072 / Spec 0175: WW1 era &amp; nationality separation,
/// rotary engine blip-switch ignition cuts &amp; instant windmilling refire,
/// total-loss castor-oil burn, rigid-body CW rotary gyroscopic precession,
/// brakeless main gear + wooden tail-skid ground model, and WW1 ammunition belts.
/// </summary>
public sealed class Ww1CoreAndRotaryTests
{
    private static AircraftDefinition CreateSyntheticRotaryScout(bool isRotary = true) => new()
    {
        Id = "test-rotary-scout",
        DisplayName = "Test Rotary Scout",
        Era = AircraftEra.Ww1,
        IsRotary = isRotary,
        EmptyMassKg = 420.0,
        FuelMassKg = 85.0,
        FixedPayloadKg = 155.0,
        WingAreaM2 = 21.46,
        WingSpanM = 8.53,
        MeanChordM = 1.37,
        FuselageLengthM = 5.71,
        Cl0 = 0.24,
        ClAlphaPerRad = 4.6,
        Cd0 = 0.036,
        OswaldEfficiency = 0.74,
        IxxKgM2 = 520.0,
        IyyKgM2 = 620.0,
        IzzKgM2 = 1050.0,
        MaxStaticThrustN = 3200.0,
        FuelBurnKgPerSecondAtFullThrottle = 0.011,
        PropellerEfficiency = 0.75,
        PropellerDiameterM = 2.59,
        PropellerInertiaKgM2 = isRotary ? 11.6 : 2.2,
        Rotation = EngineRotation.Clockwise,
        IdleRpm = 550.0,
        MaxRpm = 1250.0,
        RpmLagSeconds = 1.1,
        MaxManifoldPressureInHg = 29.8,
        CoolantMaxC = 230.0,
        OilMaxC = 95.0,
        CoolingType = CoolingType.AirRadial,
        PropGovernorType = PropGovernorType.FixedPitch,
        CylinderCount = 9,
        EnginePower = new EnginePowerTable(
            new[] { 0.0, 2000.0, 4000.0, 6000.0 },
            new[] { 130.0, 102.0, 78.0, 56.0 }),
        GearLegs = new[]
        {
            new GearLeg
            {
                ContactBody = new Vec3(0.55, -0.78, 1.38),
                SpringNPerMeter = 28_000.0,
                DampingNsPerMeter = 6_500.0,
                MaxCompressionMeters = 0.20,
                RollingFriction = 0.032,
                LateralFriction = 0.90,
                Braked = false,
                Role = GearLegRole.Main,
                Retractable = false,
            },
            new GearLeg
            {
                ContactBody = new Vec3(0.55, 0.78, 1.38),
                SpringNPerMeter = 28_000.0,
                DampingNsPerMeter = 6_500.0,
                MaxCompressionMeters = 0.20,
                RollingFriction = 0.032,
                LateralFriction = 0.90,
                Braked = false,
                Role = GearLegRole.Main,
                Retractable = false,
            },
            new GearLeg
            {
                ContactBody = new Vec3(-3.85, 0.0, 0.42),
                SpringNPerMeter = 12_000.0,
                DampingNsPerMeter = 2_800.0,
                MaxCompressionMeters = 0.20,
                RollingFriction = 0.22,
                LateralFriction = 0.85,
                Braked = false,
                Role = GearLegRole.Tail,
                IsTailSkid = true,
                Steerable = false,
                Retractable = false,
            },
        },
        StructuralHealth = 520.0,
        VneIasMs = 73.6,
        LimitLoadPositiveG = 5.2,
        LimitLoadNegativeG = -2.4,
    };

    [Theory]
    [InlineData("fokker-dr1", AircraftEra.Ww1, AircraftNationality.Germany, AaaFaction.Axis)]
    [InlineData("albatros-dva", AircraftEra.Ww1, AircraftNationality.Germany, AaaFaction.Axis)]
    [InlineData("nieuport-17", AircraftEra.Ww1, AircraftNationality.France, AaaFaction.Allied)]
    [InlineData("sopwith-triplane", AircraftEra.Ww1, AircraftNationality.UnitedKingdom, AaaFaction.Allied)]
    [InlineData("sopwith-camel", AircraftEra.Ww1, AircraftNationality.UnitedKingdom, AaaFaction.Allied)]
    [InlineData("spitfire-mk9", AircraftEra.Ww2, AircraftNationality.UnitedKingdom, AaaFaction.Allied)]
    [InlineData("bf109-g6", AircraftEra.Ww2, AircraftNationality.Germany, AaaFaction.Axis)]
    public void FactionResolver_MapsWw1EraNationalityAndFaction(
        string id, AircraftEra expectedEra, AircraftNationality expectedNation, AaaFaction expectedFaction)
    {
        Assert.Equal(expectedEra, AircraftFactionResolver.ResolveEra(id));
        Assert.Equal(expectedEra == AircraftEra.Ww1, AircraftFactionResolver.IsWw1Aircraft(id));
        Assert.Equal(expectedNation, AircraftFactionResolver.ResolveNationality(id));
        Assert.Equal(expectedFaction, AircraftFactionResolver.ResolveAaaFaction(id));
    }

    [Fact]
    public void RotaryBlipSwitch_CutsCombustionImmediatelyAndRefiresWithoutStarterCrank()
    {
        AircraftDefinition def = CreateSyntheticRotaryScout(isRotary: true);
        var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, altitudeMeters: 600.0, speedMs: 42.0));
        const double dt = 1.0 / 240.0;

        // Establish steady full-throttle cruise first (~3 s >= 2.7 tau).
        var cruise = new Controls(Throttle: 1.0, GearDown: 1.0, Mixture: 0.9, Radiator: 0.5, BlipSwitch: false);
        for (int i = 0; i < 720; i++)
        {
            sim.Step(cruise, dt);
        }
        double rpmBeforeBlip = sim.EngineRpmAt(0);
        Assert.True(rpmBeforeBlip > 1100.0, $"Expected rotary RPM > 1100, got {rpmBeforeBlip:F1}");
        Assert.True(sim.HasRotaryEngines);
        Assert.False(sim.EngineBlipCutAt(0));

        // Hold blip switch for 0.75 s: power cuts immediately, RPM coasts smoothly without killing IgnitionEnabled.
        var blipped = cruise with { BlipSwitch = true };
        for (int i = 0; i < 180; i++)
        {
            sim.Step(blipped, dt);
        }
        Assert.True(sim.EngineBlipCutAt(0));
        Assert.True(sim.EngineIgnitionEnabledAt(0));
        Assert.False(sim.EngineStartingAt(0));
        Assert.Equal(0.0, sim.Telemetry.ThrustN, 3);
        Assert.True(sim.EngineRpmAt(0) < rpmBeforeBlip - 40.0,
            $"Expected rotary RPM to coast down during blip cut ({sim.EngineRpmAt(0):F1} vs {rpmBeforeBlip:F1})");
        Assert.True(sim.EngineRpmAt(0) > 400.0,
            $"Expected windmilling rotary RPM to stay > 400 during 0.75 s blip ({sim.EngineRpmAt(0):F1})");

        // Release blip switch: must refire instantaneously with zero 4.2 s starter sequence!
        sim.Step(cruise, dt);
        Assert.False(sim.EngineBlipCutAt(0));
        Assert.False(sim.EngineStartingAt(0));
        Assert.True(sim.Telemetry.ThrustN > 500.0,
            $"Expected immediate rotary thrust recovery on blip release, got {sim.Telemetry.ThrustN:F1} N");
    }

    [Fact]
    public void NonRotaryEngine_IgnoresBlipSwitch()
    {
        AircraftDefinition def = CreateSyntheticRotaryScout(isRotary: false);
        var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, altitudeMeters: 600.0, speedMs: 42.0));
        const double dt = 1.0 / 240.0;

        var blipped = new Controls(Throttle: 1.0, GearDown: 1.0, Mixture: 0.9, BlipSwitch: true);
        for (int i = 0; i < 120; i++)
        {
            sim.Step(blipped, dt);
        }

        Assert.False(sim.HasRotaryEngines);
        Assert.False(sim.EngineBlipCutAt(0));
        Assert.True(sim.Telemetry.ThrustN > 500.0);
    }

    [Fact]
    public void RotaryEngine_TotalLossCastorOil_ConsumesGradually()
    {
        AircraftDefinition def = CreateSyntheticRotaryScout(isRotary: true);
        var engine = new EngineModel(def.EngineUnits[0]);
        AtmosphereSample atm = Isa.Sample(500.0);
        double oilStart = engine.OilLevel;
        for (int i = 0; i < 240 * 60; i++)
        {
            engine.Step(1.0, 0.9, 0.5, atm, 1.0 / 240.0, 80.0);
        }
        Assert.True(engine.OilLevel < oilStart, "Expected rotary engine to consume total-loss castor oil.");
        Assert.True(engine.OilLevel > 0.95, $"Expected gentle castor oil consumption over 60 s, got OilLevel={engine.OilLevel:F4}");
    }

    [Fact]
    public void ClockwiseRotaryGyroscopicPrecession_MatchesRealCamelPhysicsSigns()
    {
        // Verified Euler sign check (ADR-0072):
        // CW rotor viewed from cockpit has L_prop = (+L, 0, 0).
        // 1) Pull pitch up (omega.Y > 0) -> -omega x L = (0, 0, +q*L) -> yaws RIGHT (omega.Z increases).
        // 2) Yaw right (omega.Z > 0) -> -omega x L = (0, -r*L, 0) -> pitches NOSE DOWN (omega.Y decreases).
        // 3) Yaw left (omega.Z < 0) -> -omega x L = (0, +|r|*L, 0) -> pitches NOSE UP (omega.Y increases).
        AircraftDefinition rotaryDef = CreateSyntheticRotaryScout(isRotary: true);
        AircraftDefinition inlineDef = CreateSyntheticRotaryScout(isRotary: false);
        const double dt = 1.0 / 240.0;
        var neutral = new Controls(Throttle: 1.0, GearDown: 1.0, Mixture: 0.9);

        var simPitchPullRot = new AircraftSimulator(rotaryDef, AircraftState.CreateAirborne(rotaryDef, 800.0, 45.0));
        var simPitchPullInl = new AircraftSimulator(inlineDef, AircraftState.CreateAirborne(inlineDef, 800.0, 45.0));
        for (int i = 0; i < 120; i++)
        {
            simPitchPullRot.Step(neutral, dt);
            simPitchPullInl.Step(neutral, dt);
        }
        simPitchPullRot.State.AngularVelocityBody = new Vec3(0.0, 0.8, 0.0);
        simPitchPullInl.State.AngularVelocityBody = new Vec3(0.0, 0.8, 0.0);
        simPitchPullRot.Step(neutral, dt);
        simPitchPullInl.Step(neutral, dt);
        Assert.True(simPitchPullRot.State.AngularVelocityBody.Z > simPitchPullInl.State.AngularVelocityBody.Z + 0.002,
            $"Pitch-up must induce stronger RIGHT yaw on CW rotary ({simPitchPullRot.State.AngularVelocityBody.Z:F5} vs {simPitchPullInl.State.AngularVelocityBody.Z:F5})");

        var simYawRightRot = new AircraftSimulator(rotaryDef, AircraftState.CreateAirborne(rotaryDef, 800.0, 45.0));
        var simYawRightInl = new AircraftSimulator(inlineDef, AircraftState.CreateAirborne(inlineDef, 800.0, 45.0));
        for (int i = 0; i < 120; i++)
        {
            simYawRightRot.Step(neutral, dt);
            simYawRightInl.Step(neutral, dt);
        }
        simYawRightRot.State.AngularVelocityBody = new Vec3(0.0, 0.0, 0.8);
        simYawRightInl.State.AngularVelocityBody = new Vec3(0.0, 0.0, 0.8);
        simYawRightRot.Step(neutral, dt);
        simYawRightInl.Step(neutral, dt);
        Assert.True(simYawRightRot.State.AngularVelocityBody.Y < simYawRightInl.State.AngularVelocityBody.Y - 0.003,
            $"Right yaw must induce stronger NOSE-DOWN pitch on CW rotary ({simYawRightRot.State.AngularVelocityBody.Y:F5} vs {simYawRightInl.State.AngularVelocityBody.Y:F5})");
    }

    [Fact]
    public void BrakelessMainGearAndTailSkid_ClassifyAsMainLegsAndIgnoreWheelBrakes()
    {
        AircraftDefinition def = CreateSyntheticRotaryScout(isRotary: true);
        Assert.True(def.GearLegs[0].IsMainLeg);
        Assert.True(def.GearLegs[1].IsMainLeg);
        Assert.False(def.GearLegs[2].IsMainLeg);
        Assert.True(def.GearLegs[2].IsTailSkid);

        AirframeContactModel contacts = AirframeContactModel.FromDefinition(def);
        Assert.True(contacts.GearLimits[0].StaticShareN > contacts.GearLimits[2].StaticShareN,
            "Brakeless main legs with Role=Main must carry main-wheel static load share, not auxiliary share.");

        // Roll out on ground: applying Brake = 1.0 must produce identical deceleration to Brake = 0.0!
        var simUnbraked = new AircraftSimulator(def, AircraftState.CreateOnGround(def, 0.0, speedMs: 12.0));
        var simBraked = new AircraftSimulator(def, AircraftState.CreateOnGround(def, 0.0, speedMs: 12.0));
        const double dt = 1.0 / 240.0;
        for (int i = 0; i < 240; i++)
        {
            simUnbraked.Step(new Controls(Throttle: 0.0, GearDown: 1.0, Brake: 0.0), dt);
            simBraked.Step(new Controls(Throttle: 0.0, GearDown: 1.0, Brake: 1.0), dt);
        }
        Assert.Equal(simUnbraked.State.VelocityEnu.Y, simBraked.State.VelocityEnu.Y, 6);
        Assert.True(simUnbraked.State.VelocityEnu.Y < 11.2,
            $"Wooden tail skid + rolling resistance must decelerate unbraked WW1 scout (v={simUnbraked.State.VelocityEnu.Y:F2} m/s).");
    }

    [Fact]
    public void RotaryStep_AllocatesZeroBytes()
    {
        AircraftDefinition def = CreateSyntheticRotaryScout(isRotary: true);
        var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, altitudeMeters: 700.0, speedMs: 42.0));
        var cRun = new Controls(Throttle: 1.0, GearDown: 1.0, Mixture: 0.9, BlipSwitch: false);
        var cBlip = cRun with { BlipSwitch = true };
        for (int i = 0; i < 60; i++)
        {
            sim.Step(cRun, 1.0 / 240.0);
        }
        long bytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            sim.Step(cRun, 1.0 / 240.0);
            sim.Step(cBlip, 1.0 / 240.0);
        });
        Assert.Equal(0L, bytes);
    }

    [Fact]
    public void Ww1AmmunitionBelts_LoadFromCatalog()
    {
        AmmunitionCatalogue catalog = AmmunitionLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "weapons"));

        Assert.True(catalog.TryGetBelt("imperial-792-lmg0815", out BeltDefinition spandau));
        Assert.True(catalog.TryGetBelt("entente-303-vickers-ww1", out BeltDefinition vickers));
        Assert.True(catalog.TryGetBelt("entente-303-lewis-ww1", out BeltDefinition lewis));

        Assert.Equal(5, spandau.Rounds.Length);
        Assert.Equal(7.92, spandau.Rounds[0].CaliberMm, 2);
        Assert.Equal(5, vickers.Rounds.Length);
        Assert.Equal(7.7, vickers.Rounds[0].CaliberMm, 2);
        Assert.Equal(4, lewis.Rounds.Length);
        Assert.Contains(vickers.Rounds, r => r.Incendiary);
        Assert.Contains(spandau.Rounds, r => r.TracerColor == TracerColorKind.YellowWhite);
    }
}
