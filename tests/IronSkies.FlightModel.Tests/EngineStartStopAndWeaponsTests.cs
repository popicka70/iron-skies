using System;
using System.IO;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Propulsion;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class EngineStartStopAndWeaponsTests
{
    private const double Dt = 1.0 / 240.0;

    private static string RepoRoot()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !Directory.Exists(Path.Combine(dir.FullName, "game", "assets")))
        {
            dir = dir.Parent;
        }
        return dir?.FullName ?? throw new DirectoryNotFoundException("Could not locate repo root.");
    }

    private static AircraftDefinition LoadAircraft(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(RepoRoot(), "game", "assets", "aircraft", id));

    private static AmmunitionCatalogue LoadAmmo() =>
        AmmunitionLoader.LoadFromDirectory(Path.Combine(RepoRoot(), "game", "assets", "weapons"));

    private static IReadOnlyDictionary<string, StoreDefinition> LoadStores()
    {
        var dict = new Dictionary<string, StoreDefinition>(StringComparer.Ordinal);
        foreach (StoreDefinition s in StoreLoader.LoadFromDirectory(Path.Combine(RepoRoot(), "game", "assets", "stores")))
        {
            dict[s.Id] = s;
        }
        return dict;
    }

    [Fact]
    public void PistonEngine_ShutdownCoastsToZero_AndRestartCranksThenCatches()
    {
        AircraftDefinition def = LoadAircraft("hurricane-mk2b");
        var state = AircraftState.CreateOnGround(def, 0.0);
        var sim = new AircraftSimulator(def, state, FlatGround.Instance);

        // Warm up at idle.
        var idle = new Controls(Throttle: 0.0, Brake: 1.0, GearDown: 1.0, Mixture: 0.85);
        for (int i = 0; i < 480; i++)
        {
            sim.Step(idle, Dt);
        }
        Assert.True(sim.EngineIgnitionEnabled);
        Assert.True(sim.EngineRpm > 400.0);

        // Switch ignition OFF -> RPM coasts cleanly to 0, zero power & zero fuel burn.
        Assert.False(sim.ToggleEngineIgnition());
        Assert.False(sim.EngineIgnitionEnabled);
        for (int i = 0; i < 240 * 12; i++)
        {
            sim.Step(idle, Dt);
        }
        Assert.Equal(0.0, sim.EngineRpm);
        Assert.Equal(0.0, sim.EnginePowerWatts);
        Assert.Equal(0.0, sim.Telemetry.ThrustN);

        // Switch ignition ON -> enters starter crank phase, then catches and reaches idle.
        Assert.True(sim.ToggleEngineIgnition());
        Assert.True(sim.EngineIgnitionEnabled);
        Assert.True(sim.AnyEngineStarting);

        // After ~1.0 s should be cranking around StarterCrankRpm (~115 RPM).
        for (int i = 0; i < 240; i++)
        {
            sim.Step(idle, Dt);
        }
        Assert.True(sim.AnyEngineStarting);
        Assert.InRange(sim.EngineRpm, 50.0, 220.0);

        // After full startup sequence + settling (~6 s more), should reach idle & respond to throttle.
        for (int i = 0; i < 240 * 6; i++)
        {
            sim.Step(idle, Dt);
        }
        Assert.False(sim.AnyEngineStarting);
        Assert.True(sim.EngineRpm >= def.IdleRpm * 0.85, $"Expected idle RPM, got {sim.EngineRpm:F1}");

        var throttleUp = idle with { Throttle = 0.6 };
        for (int i = 0; i < 240; i++)
        {
            sim.Step(throttleUp, Dt);
        }
        Assert.True(sim.EnginePowerWatts > 100_000.0);
        Assert.True(sim.Telemetry.ThrustN > 1000.0);
    }

    [Fact]
    public void PistonEngine_MixtureCutoffCoastsRpmToZero()
    {
        AircraftDefinition def = LoadAircraft("spitfire-mk9");
        var state = AircraftState.CreateOnGround(def, 0.0);
        var sim = new AircraftSimulator(def, state, FlatGround.Instance);

        var cutoff = new Controls(Throttle: 0.0, Brake: 1.0, GearDown: 1.0, Mixture: 0.0);
        for (int i = 0; i < 240 * 12; i++)
        {
            sim.Step(cutoff, Dt);
        }
        Assert.Equal(0.0, sim.EngineRpm);
        Assert.Equal(0.0, sim.EnginePowerWatts);
    }

    [Fact]
    public void JetEngine_ShutdownSpoolsToZeroOnGround_AndRestartsToIdle()
    {
        AircraftDefinition def = LoadAircraft("me262-a1a");
        var state = AircraftState.CreateOnGround(def, 0.0);
        var sim = new AircraftSimulator(def, state, FlatGround.Instance);
        var idle = new Controls(Throttle: 0.0, Brake: 1.0, GearDown: 1.0, Mixture: 0.85);

        sim.SetEngineIgnition(false);
        for (int i = 0; i < 240 * 25; i++)
        {
            sim.Step(idle, Dt);
        }
        Assert.Equal(0.0, sim.EngineRpmAt(0));
        Assert.Equal(0.0, sim.EngineRpmAt(1));
        Assert.True(sim.Telemetry.ThrustN <= 0.0 && DeterministicMath.Abs(sim.Telemetry.ThrustN) < 1e-3);

        sim.SetEngineIgnition(true);
        Assert.True(sim.AnyEngineStarting);
        for (int i = 0; i < 240 * 10; i++)
        {
            sim.Step(idle, Dt);
        }
        Assert.False(sim.AnyEngineStarting);
        Assert.True(sim.EngineRpmAt(0) > 2500.0, $"Expected jet idle RPM, got {sim.EngineRpmAt(0):F1}");
    }

    [Fact]
    public void RocketEngine_IgnitionOffCutsChamberThrust()
    {
        AircraftDefinition def = LoadAircraft("me163-b1a");
        var state = AircraftState.CreateAirborne(def, altitudeMeters: 1500.0, speedMs: 160.0);
        var sim = new AircraftSimulator(def, state, FlatGround.Instance);
        var full = new Controls(Throttle: 1.0, GearDown: 0.0, Mixture: 0.85);

        for (int i = 0; i < 240; i++)
        {
            sim.Step(full, Dt);
        }
        Assert.True(sim.Telemetry.ThrustN > 5000.0);

        sim.SetEngineIgnition(false);
        for (int i = 0; i < 480; i++)
        {
            sim.Step(full, Dt);
        }
        Assert.True(sim.Telemetry.ThrustN < 1.0);
    }

    [Fact]
    public void StoreSystem_FireRockets_LaunchesOnlyRocketsSymmetricallyAndPreservesBombs()
    {
        IReadOnlyDictionary<string, StoreDefinition> cat = LoadStores();
        var mixedLoadout = new LoadoutDefinition
        {
            Name = "mixed-bombs-and-rockets",
            ReleaseMode = ReleaseMode.Pairs,
            Stations = new[]
            {
                new StoreStation { StoreId = "fab-100", Count = 1, PositionBody = new Vec3(0.0, -1.0, 0.5) },
                new StoreStation { StoreId = "fab-100", Count = 1, PositionBody = new Vec3(0.0, 1.0, 0.5) },
                new StoreStation { StoreId = "rs-82", Count = 1, PositionBody = new Vec3(0.1, -2.0, 0.5) },
                new StoreStation { StoreId = "rs-82", Count = 1, PositionBody = new Vec3(0.1, -2.6, 0.5) },
                new StoreStation { StoreId = "rs-82", Count = 1, PositionBody = new Vec3(0.1, 2.0, 0.5) },
                new StoreStation { StoreId = "rs-82", Count = 1, PositionBody = new Vec3(0.1, 2.6, 0.5) },
            },
        };

        var stores = new StoreSystem(mixedLoadout, cat);
        Assert.True(stores.HasRemainingRockets);
        Assert.Equal(6, stores.RemainingStores);

        // Press FireRockets once -> should fire one left + one right rocket (stations 2 and 4), leaving both bombs untouched!
        stores.Step(
            release: false, jettison: false,
            Quat.Identity, new Vec3(0.0, 0.0, 500.0), new Vec3(0.0, 100.0, 0.0),
            FlatGround.Instance, Dt, fireRockets: true);

        Assert.Equal(1, stores.StationRemainingAt(0)); // left bomb untouched
        Assert.Equal(1, stores.StationRemainingAt(1)); // right bomb untouched
        Assert.Equal(0, stores.StationRemainingAt(2)); // left inner rocket fired
        Assert.Equal(1, stores.StationRemainingAt(3)); // left outer rocket remains
        Assert.Equal(0, stores.StationRemainingAt(4)); // right inner rocket fired
        Assert.Equal(1, stores.StationRemainingAt(5)); // right outer rocket remains
        Assert.Equal(2, stores.FallingCount);
        Assert.True(stores.HasRemainingRockets);

        // Release and press FireRockets again -> fires remaining pair; bombs still attached.
        stores.Step(false, false, Quat.Identity, new Vec3(0.0, 0.0, 500.0), new Vec3(0.0, 100.0, 0.0), FlatGround.Instance, Dt, fireRockets: false);
        stores.Step(false, false, Quat.Identity, new Vec3(0.0, 0.0, 500.0), new Vec3(0.0, 100.0, 0.0), FlatGround.Instance, Dt, fireRockets: true);
        Assert.False(stores.HasRemainingRockets);
        Assert.Equal(2, stores.RemainingStores);
        Assert.Equal(1, stores.StationRemainingAt(0));
        Assert.Equal(1, stores.StationRemainingAt(1));

        // Pressing FireRockets when no rockets remain must NOT drop bombs.
        stores.Step(false, false, Quat.Identity, new Vec3(0.0, 0.0, 500.0), new Vec3(0.0, 100.0, 0.0), FlatGround.Instance, Dt, fireRockets: false);
        stores.Step(false, false, Quat.Identity, new Vec3(0.0, 0.0, 500.0), new Vec3(0.0, 100.0, 0.0), FlatGround.Instance, Dt, fireRockets: true);
        Assert.Equal(2, stores.RemainingStores);
    }

    [Theory]
    [InlineData("spitfire-mk9")]
    [InlineData("bf109-g6")]
    public void WeaponSystem_SplitsMachineGunsAndCannonsByCaliber(string aircraftId)
    {
        AircraftDefinition def = LoadAircraft(aircraftId);
        AmmunitionCatalogue ammo = LoadAmmo();
        var weapons = new WeaponSystem(def, 12345UL, ammo);

        Assert.True(weapons.HasPrimaryGuns, $"{aircraftId} should have machine guns");
        Assert.True(weapons.HasSecondaryGuns, $"{aircraftId} should have cannons");

        // Primary only -> only < 15 mm slots fire.
        weapons.Step(true, Quat.Identity, new Vec3(0, 0, 500), new Vec3(0, 100, 0),
            FlatGround.Instance, Dt, null, Vec3.Zero, WeaponFireMask.Primary);
        Assert.NotEmpty(weapons.Projectiles);
        Assert.All(weapons.Projectiles, p => Assert.True(p.CaliberMm < 15.0, $"Expected MG round, got {p.CaliberMm} mm"));

        // Reset and fire Secondary only -> only >= 15 mm cannon slots fire.
        weapons.Reset();
        weapons.Step(true, Quat.Identity, new Vec3(0, 0, 500), new Vec3(0, 100, 0),
            FlatGround.Instance, Dt, null, Vec3.Zero, WeaponFireMask.Secondary);
        Assert.NotEmpty(weapons.Projectiles);
        Assert.All(weapons.Projectiles, p => Assert.True(p.CaliberMm >= 15.0, $"Expected cannon round, got {p.CaliberMm} mm"));
    }

    [Fact]
    public void HurricaneMk2b_HasOnlyPrimaryMachineGuns()
    {
        AircraftDefinition def = LoadAircraft("hurricane-mk2b");
        var weapons = new WeaponSystem(def, 99UL, LoadAmmo());
        Assert.True(weapons.HasPrimaryGuns);
        Assert.False(weapons.HasSecondaryGuns);
    }

    [Fact]
    public void AircraftSimulator_Step_ZeroAllocationsDuringIgnitionAndOrdnance()
    {
        AircraftDefinition def = LoadAircraft("spitfire-mk9");
        IReadOnlyDictionary<string, StoreDefinition> cat = LoadStores();
        var loadout = new LoadoutDefinition
        {
            Name = "test-rockets",
            ReleaseMode = ReleaseMode.Pairs,
            Stations = new[]
            {
                new StoreStation { StoreId = "rp3-60", Count = 1, PositionBody = new Vec3(0.2, -2.0, 0.5) },
                new StoreStation { StoreId = "rp3-60", Count = 1, PositionBody = new Vec3(0.2, 2.0, 0.5) },
            },
        };
        var state = AircraftState.CreateAirborne(def, altitudeMeters: 1000.0, speedMs: 110.0);
        var sim = new AircraftSimulator(def, state, FlatGround.Instance,
            loadout: loadout, storeCatalogue: cat, ammoCatalogue: LoadAmmo());

        // JIT warmup across all paths.
        sim.Step(new Controls(Throttle: 0.7, GearDown: 0.0, Fire: true, FireMask: WeaponFireMask.Primary), Dt);
        sim.Step(new Controls(Throttle: 0.7, GearDown: 0.0, Fire: true, FireMask: WeaponFireMask.Secondary), Dt);
        sim.SetEngineIgnition(false);
        sim.Step(new Controls(Throttle: 0.0, GearDown: 0.0), Dt);
        sim.SetEngineIgnition(true);
        sim.Step(new Controls(Throttle: 0.5, GearDown: 0.0), Dt);

        long before = GC.GetAllocatedBytesForCurrentThread();
        sim.Step(new Controls(Throttle: 0.7, GearDown: 0.0, Fire: true, FireMask: WeaponFireMask.Primary, FireRockets: true), Dt);
        sim.Step(new Controls(Throttle: 0.7, GearDown: 0.0, Fire: true, FireMask: WeaponFireMask.Secondary, FireRockets: false), Dt);
        sim.SetEngineIgnition(false);
        sim.Step(new Controls(Throttle: 0.0, GearDown: 0.0), Dt);
        long after = GC.GetAllocatedBytesForCurrentThread();

        Assert.Equal(0L, after - before);
    }
}
