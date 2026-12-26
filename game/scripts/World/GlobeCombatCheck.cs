using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

/// <summary>Portable gameplay fixture: a dive release and fixed-gun burst at inert range markers.</summary>
internal static class GlobeCombatCheck
{
    private const int Hz = 240;
    private const double Dt = 1.0 / Hz;
    private const ulong Offset = 1469598103934665603UL;

    internal static bool Dive(bool globe, bool replay = false)
    {
        const string id = "p47d-25";
        const string folder = "res://assets/aircraft/" + id;
        var definition = AircraftLoader.Parse(FileAccess.GetFileAsString($"{folder}/aircraft.json"),
            FileAccess.GetFileAsString($"{folder}/aero.csv"), AircraftVisual.ReadDamageJson(folder));
        var loadout = StoreCatalog.Find(id, "2x500lb+108gal")
            ?? throw new InvalidOperationException("Missing dive fixture loadout.");
        var origin = new TerrainOrigin { Easting = 691506.364, Northing = 5455241.9 };
        var navigation = new GlobeNavigation(origin);
        var grid = new Vec3(900, 5999, 250);
        AircraftState state = AircraftState.CreateAirborne(definition, grid.Z, 120, 0, grid.X, grid.Y);
        state.Orientation *= Quat.FromAxisAngle(Vec3.UnitY, -20 * Degrees);
        state.VelocityEnu = state.Orientation.Rotate(Vec3.UnitX) * 120;
        GlobeFlight? flight = globe ? new GlobeFlight(origin, FlatGround.Instance, state, definition, airborne: true) : null;
        var sim = new AircraftSimulator(definition, state, flight, loadout: loadout, storeCatalogue: StoreCatalog.Catalogue);
        sim.SetGearAndFlaps(0, 0);

        DamageTarget Marker(Vec3 position, double radius, double health) => new()
        {
            Position = globe ? navigation.GridToEcef(position) : position,
            Radius = radius, Health = health, MaxHealth = health,
        };
        DamageTarget air = Marker(grid + state.Orientation.Rotate(Vec3.UnitX) * 70, 8, 10);
        DamageTarget ground = Marker(new Vec3(900, 6460, 1.5), 2, 100);
        sim.Weapons.AddTarget(air);
        sim.Stores.AddTarget(ground);

        var renderOrigin = new RenderOrigin();
        renderOrigin.Update(grid.X, grid.Y);
        Vec3 firstPrevious = default;
        double rebaseStep = 0, closest = double.PositiveInfinity;
        int crossings = 0, detonations = 0, hitTick = -1, tick = 0;
        int ammoBefore = sim.Weapons.TotalAmmo;
        ulong rolling = Offset;
        for (; tick < 7 * Hz && detonations < 2; tick++)
        {
            var controls = new Controls(Throttle: 0.65, Mixture: 0.9,
                Elevator: 0.16, Fire: tick < 3, Release: tick == 1);
            if (flight is null)
                sim.Step(controls, Dt);
            else
                flight.Step(sim, controls, Dt);

            var rounds = sim.Weapons.Projectiles;
            bool cellChanged = renderOrigin.Update(state.Position.X, state.Position.Y);
            if (cellChanged && firstPrevious != default && rounds.Count > 0 && sim.Stores.FallingCount > 0)
            {
                crossings++;
                rebaseStep = Math.Max(rebaseStep, (rounds[0].Position - firstPrevious).Length);
            }
            if (rounds.Count > 0)
                firstPrevious = rounds[0].Position;
            if (!air.Alive && hitTick < 0)
                hitTick = tick + 1;
            detonations += sim.Stores.DetonationCount;
            for (int i = 0; i < sim.Stores.DetonationCount; i++)
                closest = Math.Min(closest, (sim.Stores.DetonationAt(i).Position - ground.Position).Length);
            if (replay)
            {
                rolling = Mix(rolling, flight!.StateHash(state));
                rolling = Mix(rolling, (ulong)sim.Weapons.TotalAmmo);
                rolling = Mix(rolling, (ulong)sim.Stores.RemainingStores);
                rolling = Mix(rolling, Bits(air.Health));
                rolling = Mix(rolling, Bits(ground.Health));
                foreach (Projectile round in rounds)
                {
                    rolling = MixVector(rolling, round.Position);
                    rolling = MixVector(rolling, round.Velocity);
                }
                for (int i = 0; i < sim.Stores.FallingCount; i++)
                {
                    rolling = MixVector(rolling, sim.Stores.FallingPositionAt(i));
                    rolling = MixVector(rolling, sim.Stores.FallingVelocityAt(i));
                }
                for (int i = 0; i < sim.Stores.DetonationCount; i++)
                    rolling = MixVector(rolling, sim.Stores.DetonationAt(i).Position);
                GD.Print($"[globe-combat-tick] {tick + 1} {rolling:X16}");
            }
        }

        bool pass = hitTick > 0 && detonations == 2 && !ground.Alive
            && crossings == 1 && rebaseStep > 0 && rebaseStep < 10
            && state.IsFinite && (flight is null || flight.Reanchors == tick);
        string tag = replay ? "globe-combat-replay" : "dive-strike-test";
        GD.Print(FormattableString.Invariant(
            $"[{tag}] {(pass ? "PASS" : "FAIL")} globe={globe} ticks={tick} rounds={ammoBefore - sim.Weapons.TotalAmmo} hitTick={hitTick} hits={(ground.Alive ? 0 : 1)}/1 detonations={detonations} closest={closest:F3}m liveCrossings={crossings} crossingStep={rebaseStep:F6}m rolling={rolling:X16}"));
        return pass;
    }

    private static ulong Bits(double value) => (ulong)BitConverter.DoubleToInt64Bits(value);
    private static ulong Mix(ulong hash, ulong value) => unchecked((hash ^ value) * 1099511628211UL);
    private static ulong MixVector(ulong hash, Vec3 v) => Mix(Mix(Mix(hash, Bits(v.X)), Bits(v.Y)), Bits(v.Z));
}
