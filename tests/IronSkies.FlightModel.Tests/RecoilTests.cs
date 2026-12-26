using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0012 step 4: firing a gun produces a recoil impulse on the aircraft — the
/// projectiles carry momentum forward, so the airframe is pushed back (and, for an
/// off-centre gun, yawed). Recoil is off unless the weapon declares a
/// <see cref="WeaponDefinition.ProjectileMassKg"/> (default 0).
/// </summary>
public class RecoilTests
{
    private const double Dt = 1.0 / 240.0;

    /// <summary>A single 0.1 kg cannon at 880 m/s, 600 rpm, so recoil is unambiguous.</summary>
    private static AircraftDefinition WithGun() => new()
    {
        Id = "recoil",
        DisplayName = "Recoil test",
        Weapons = new[]
        {
            new WeaponDefinition
            {
                Name = "cannon",
                ProjectileMassKg = 0.1,
                MuzzleVelocityMs = 880.0,
                RoundsPerMinute = 600.0,
                Ammo = 1000,
            },
        },
    };

    [Fact]
    public void Firing_ProducesABackwardRecoilImpulse()
    {
        var sim = new AircraftSimulator(WithGun(), AircraftState.CreateAirborne(WithGun(), 2000.0, 120.0));
        sim.Step(new Controls(Fire: true), Dt);

        RecoilImpulse recoil = sim.Weapons.Recoil;
        Assert.True(recoil.LinearBody.X < 0.0,
            "recoil should push the aircraft backward (−X) when firing forward (+X)");
        Assert.True(recoil.LinearBody.LengthSquared > 0.0);
    }

    [Fact]
    public void NoProjectileMass_ProducesNoRecoil()
    {
        // Default ProjectileMassKg = 0: a gun with no declared mass must not recoil.
        AircraftDefinition d = new()
        {
            Id = "norecoil",
            DisplayName = "No recoil",
            Weapons = new[] { new WeaponDefinition { Name = "gun" } },
        };
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));
        for (int i = 0; i < 240; i++)
        {
            sim.Step(new Controls(Fire: true), Dt);
        }

        Assert.Equal(0.0, sim.Weapons.Recoil.LinearBody.LengthSquared, 6);
    }

    [Fact]
    public void Recoil_ReducesForwardSpeed()
    {
        static double SpeedAfter(bool fire)
        {
            var sim = new AircraftSimulator(WithGun(), AircraftState.CreateAirborne(WithGun(), 3000.0, 160.0));
            for (int i = 0; i < 240; i++)
            {
                sim.Step(new Controls(Fire: fire), Dt);
            }

            return sim.Telemetry.SpeedMs;
        }

        double calm = SpeedAfter(false);
        double firing = SpeedAfter(true);
        Assert.True(firing < calm,
            $"recoil should slow the aircraft: calm={calm:F4} firing={firing:F4}");
    }

    [Fact]
    public void GasFactor_ScalesTheRecoilImpulse()
    {
        // The propellant gases add momentum: the recoil impulse is
        // RecoilGasFactor · mass · muzzleVelocity. A factor of 2.0 must double the
        // impulse of the same gun at 1.0 (spec 0012 data pass).
        static double ImpulsePerShot(double gasFactor)
        {
            AircraftDefinition d = new()
            {
                Id = "gas",
                DisplayName = "Gas factor test",
                Weapons = new[]
                {
                    new WeaponDefinition
                    {
                        Name = "cannon",
                        ProjectileMassKg = 0.1,
                        RecoilGasFactor = gasFactor,
                        MuzzleVelocityMs = 880.0,
                        RoundsPerMinute = 600.0,
                        Ammo = 1000,
                    },
                },
            };
            var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));
            sim.Step(new Controls(Fire: true), Dt);
            return -sim.Weapons.Recoil.LinearBody.X;
        }

        double one = ImpulsePerShot(1.0);
        double two = ImpulsePerShot(2.0);
        Assert.True(one > 0.0);
        Assert.Equal(2.0 * one, two, 1e-9);
    }

    [Fact]
    public void DefaultGasFactor_IsOne_ProjectileMomentumOnly()
    {
        // Omitting recoilGasFactor must default to 1.0 (the pre-spec behaviour).
        AircraftDefinition d = new()
        {
            Id = "defaultgas",
            DisplayName = "Default gas factor",
            Weapons = new[]
            {
                new WeaponDefinition
                {
                    Name = "cannon",
                    ProjectileMassKg = 0.1,
                    MuzzleVelocityMs = 880.0,
                    RoundsPerMinute = 600.0,
                    Ammo = 1000,
                    DispersionRad = 0.0,
                },
            },
        };
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));
        sim.Step(new Controls(Fire: true), Dt);
        double expected = 0.1 * 880.0; // mass · muzzle velocity, no gas
        Assert.Equal(expected, -sim.Weapons.Recoil.LinearBody.X, 1e-6);
    }

    [Fact]
    public void EveryShippedFixedGun_DeclaresItsProjectileMass()
    {
        // The loader ignores an unknown key, so a mistyped one left the Pe-2 firing massless rounds.
        string[] massless = Directory.GetDirectories(Path.Combine(AppContext.BaseDirectory, "aircraft"))
            .Where(dir => File.Exists(Path.Combine(dir, "aircraft.json")))
            .Select(AircraftLoader.LoadFromDirectory)
            .SelectMany(d => d.Weapons.Where(w => w.ProjectileMassKg <= 0.0).Select(w => $"{d.Id}: {w.Name}"))
            .ToArray();
        Assert.Empty(massless);
    }
}
