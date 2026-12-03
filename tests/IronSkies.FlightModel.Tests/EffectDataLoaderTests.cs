using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0012 data pass: the loader must parse the new per-aircraft effect keys
/// (propeller diameter/inertia/rotation, adverse yaw, roll-from-rudder, ground effect,
/// propwash) and the per-weapon projectile mass / gas factor, and an absent key must
/// leave the pre-spec value (0 / None / 1.0) so the default trajectory is unchanged.
/// </summary>
public sealed class EffectDataLoaderTests
{
    private static string MinimalJson(string extra) =>
        "{ \"id\": \"test\", \"displayName\": \"Test\", " +
        "\"wingAreaM2\": 22.5, \"wingSpanM\": 11.2, \"meanChordM\": 2.0, " +
        "\"emptyMassKg\": 3000, \"fuelMassKg\": 400, " +
        "\"ixxKgM2\": 1200, \"iyyKgM2\": 2200, \"izzKgM2\": 3200, " +
        "\"alphaStallDeg\": 16, \"stallBlendDeg\": 3, " +
        "\"maxStaticThrustN\": 8000, \"propellerEfficiency\": 0.85, " +
        "\"fuelBurnKgPerSecondAtFullThrottle\": 0.05, " +
        "\"idleRpm\": 600, \"maxRpm\": 2800, \"rpmLagSeconds\": 1, " +
        "\"maxManifoldPressureInHg\": 36, \"boostLimitSeconds\": 300, " +
        "\"coolantMaxC\": 135, \"oilMaxC\": 95, " +
        extra + " }";

    [Fact]
    public void SingleEngineEffectKeys_ParseIntoDefinitionAndSynthesizedEngine()
    {
        string json = MinimalJson(
            "\"propellerDiameterM\": 3.27, \"propellerInertiaKgM2\": 25.0, " +
            "\"rotation\": \"cw\", \"cnAileronPerRad\": -0.0135, " +
            "\"clRudderPerRad\": 0.012, \"groundEffectStrength\": 1.0, " +
            "\"propwashLiftFactor\": 0.3, \"propwashTailFactor\": 0.7");
        AircraftDefinition d = AircraftLoader.Parse(json);

        Assert.Equal(3.27, d.PropellerDiameterM, 1e-9);
        Assert.Equal(25.0, d.PropellerInertiaKgM2, 1e-9);
        Assert.Equal(EngineRotation.Clockwise, d.Rotation);
        Assert.Equal(-0.0135, d.CnAileronPerRad, 1e-9);
        Assert.Equal(0.012, d.ClRudderPerRad, 1e-9);
        Assert.Equal(1.0, d.GroundEffectStrength, 1e-9);
        Assert.Equal(0.3, d.PropwashLiftFactor, 1e-9);
        Assert.Equal(0.7, d.PropwashTailFactor, 1e-9);

        // The synthesized single engine must inherit the top-level propeller keys.
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(3.27, d.EngineUnits[0].PropellerDiameterM, 1e-9);
        Assert.Equal(25.0, d.EngineUnits[0].PropellerInertiaKgM2, 1e-9);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[0].Rotation);
    }

    [Fact]
    public void AbsentEffectKeys_KeepThePreSpecDefaults()
    {
        AircraftDefinition d = AircraftLoader.Parse(MinimalJson(""));

        Assert.Equal(0.0, d.PropellerDiameterM, 1e-12);
        Assert.Equal(0.0, d.PropellerInertiaKgM2, 1e-12);
        Assert.Equal(EngineRotation.None, d.Rotation);
        Assert.Equal(0.0, d.CnAileronPerRad, 1e-12);
        Assert.Equal(0.0, d.ClRudderPerRad, 1e-12);
        Assert.Equal(0.0, d.GroundEffectStrength, 1e-12);
        Assert.Equal(0.0, d.PropwashLiftFactor, 1e-12);
        Assert.Equal(0.0, d.PropwashTailFactor, 1e-12);

        // The synthesized engine keeps the pre-S1 values (no disc, no rotation, no inertia).
        Assert.Equal(0.0, d.EngineUnits[0].PropellerDiameterM, 1e-12);
        Assert.Equal(0.0, d.EngineUnits[0].PropellerInertiaKgM2, 1e-12);
        Assert.Equal(EngineRotation.None, d.EngineUnits[0].Rotation);
    }

    [Fact]
    public void PerEnginePropellerInertia_ParsesOnEachEngine()
    {
        string json = MinimalJson(
            "\"engines\": [" +
            "{\"id\": \"l\", \"positionM\": [3, -2.7, 0], \"propellerDiameterM\": 3.4, \"propellerInertiaKgM2\": 22.0, \"rotation\": \"cw\"}," +
            "{\"id\": \"r\", \"positionM\": [3, 2.7, 0], \"propellerDiameterM\": 3.4, \"propellerInertiaKgM2\": 22.0, \"rotation\": \"cw\"}]");
        AircraftDefinition d = AircraftLoader.Parse(json);

        Assert.Equal(2, d.EngineCount);
        Assert.Equal(22.0, d.EngineUnits[0].PropellerInertiaKgM2, 1e-9);
        Assert.Equal(22.0, d.EngineUnits[1].PropellerInertiaKgM2, 1e-9);
        Assert.Equal(3.4, d.EngineUnits[0].PropellerDiameterM, 1e-9);
    }

    [Fact]
    public void WeaponProjectileMassAndGasFactor_Parse()
    {
        string json = MinimalJson(
            "\"weapons\": [{\"name\": \"cannon\", \"projectileMassKg\": 0.092, " +
            "\"recoilGasFactor\": 1.41, \"muzzleVelocity\": 790, \"rpm\": 700, \"ammo\": 200}]");
        AircraftDefinition d = AircraftLoader.Parse(json);

        Assert.Single(d.Weapons);
        Assert.Equal(0.092, d.Weapons[0].ProjectileMassKg, 1e-9);
        Assert.Equal(1.41, d.Weapons[0].RecoilGasFactor, 1e-9);
    }

    [Fact]
    public void WeaponAbsentGasFactor_DefaultsToOne()
    {
        string json = MinimalJson(
            "\"weapons\": [{\"name\": \"gun\", \"projectileMassKg\": 0.046, \"muzzleVelocity\": 880, \"rpm\": 800, \"ammo\": 100}]");
        AircraftDefinition d = AircraftLoader.Parse(json);

        Assert.Equal(1.0, d.Weapons[0].RecoilGasFactor, 1e-12);
    }
}