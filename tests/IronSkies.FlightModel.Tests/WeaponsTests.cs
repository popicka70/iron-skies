using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public class WeaponsTests
{
    private const double Dt = 1.0 / 240.0;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9"));

    [Fact]
    public void SpitfireData_HasFourGunsAndFullAmmo()
    {
        AircraftDefinition d = Load();
        Assert.Equal(4, d.Weapons.Length);

        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1000.0, 100.0));
        Assert.Equal(740, sim.Weapons.TotalAmmo);
    }

    [Fact]
    public void Firing_ConsumesAmmoAndCreatesProjectiles()
    {
        AircraftDefinition d = Load();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1000.0, 100.0));

        for (int i = 0; i < 120; i++)
        {
            sim.Step(new Controls(Fire: true), Dt);
        }

        Assert.True(sim.Weapons.TotalAmmo < 740);
        Assert.True(sim.Weapons.Projectiles.Count > 0);
    }

    [Fact]
    public void RateOfFire_IsInTheExpectedBand()
    {
        AircraftDefinition d = Load();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));

        for (int i = 0; i < 240; i++)
        {
            sim.Step(new Controls(Fire: true), Dt);
        }

        int spent = 740 - sim.Weapons.TotalAmmo;
        // 2 × 600 rpm + 2 × 800 rpm over one second ≈ 46 rounds.
        Assert.InRange(spent, 38, 54);
    }

    [Fact]
    public void NoseHit_DamagesTheEngine()
    {
        AircraftDefinition d = Load();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1000.0, 100.0));
        var target = new DamageTarget
        {
            Position = new Vec3(0.0, 300.0, 1000.0),
            Orientation = Quat.FromHeading(System.Math.PI),
            Radius = 5.0,
            MaxHealth = 1000.0,
            Health = 1000.0,
            Static = false,
        };
        sim.AddTarget(target);

        for (int i = 0; i < 120; i++)
        {
            sim.Step(new Controls(Fire: true), Dt);
        }

        Assert.True(target.Health < target.MaxHealth);
        Assert.True(target.EngineDamage > 0.0,
            $"nose hits: engine={target.EngineDamage:F3} control={target.ControlDamage:F3} " +
            $"fuel={target.FuelDamage:F3}");
    }

    [Fact]
    public void WingHit_DamagesTheControls()
    {
        AircraftDefinition d = Load();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1000.0, 100.0));
        var target = new DamageTarget
        {
            Position = new Vec3(0.0, 300.0, 1000.0),
            Orientation = Quat.FromHeading(System.Math.PI / 2.0),
            Radius = 5.0,
            MaxHealth = 1000.0,
            Health = 1000.0,
            Static = false,
        };
        sim.AddTarget(target);

        for (int i = 0; i < 120; i++)
        {
            sim.Step(new Controls(Fire: true), Dt);
        }

        Assert.True(target.Health < target.MaxHealth);
        Assert.True(target.ControlDamage > 0.0, "wing hits did not damage the controls");
    }

    [Fact]
    public void Projectile_HitsAndDestroysATarget()
    {
        AircraftDefinition d = Load();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1000.0, 100.0));
        // Trimmed level flight keeps the guns on the target: the untrimmed alpha = 0 spawn pitches
        // nose-down and walks the stream below it once the translational dynamics are inertial
        // (ADR-0018); the spurious -omega x v lift used to hold the flight path up.
        AirborneTrimResult trim = AirborneSpawnTrimmer.SolveAndSettle(
            sim, headingRad: 0.0, speedMs: 100.0, flightPathAngleRad: 0.0, gearDown: 0.0, flaps: 0.0);
        Vec3 muzzleAxis = sim.State.Orientation.Rotate(Vec3.UnitX);
        var target = new DamageTarget
        {
            Position = sim.State.Position + muzzleAxis * 300.0,
            Radius = 5.0,
            MaxHealth = 100.0,
            Health = 100.0,
        };
        sim.AddTarget(target);

        for (int i = 0; i < 240; i++)
        {
            sim.Step(new Controls(
                Fire: i < 180, Throttle: trim.Throttle, TrimElevator: trim.TrimElevator,
                TrimAileron: trim.TrimAileron, TrimRudder: trim.TrimRudder), Dt);
        }

        Assert.True(target.Health < target.MaxHealth);
        Assert.Equal(0.0, target.Health);
        Assert.Equal(0, sim.Weapons.AliveTargets);
    }

    [Fact]
    public void Projectiles_FallUnderGravity()
    {
        AircraftDefinition d = Load();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 3000.0, 100.0));

        for (int i = 0; i < 12; i++)
        {
            sim.Step(new Controls(Fire: true), Dt);
        }

        for (int i = 0; i < 240; i++)
        {
            sim.Step(Controls.Neutral, Dt);
        }

        Assert.True(sim.Weapons.Projectiles.Count > 0);
        Assert.True(sim.Weapons.Projectiles[0].Position.Z < 3000.0);
    }

    [Fact]
    public void Ammo_Exhausts()
    {
        AircraftDefinition d = Load();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2500.0, 120.0));

        for (int i = 0; i < 20 * 240; i++)
        {
            sim.Step(new Controls(Fire: true), Dt);
        }

        Assert.Equal(0, sim.Weapons.TotalAmmo);
    }
}
