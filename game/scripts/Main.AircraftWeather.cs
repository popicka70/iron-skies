using System;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>What the weather does to aircraft and to the sight of the AI in solo flight (spec 0087).</summary>
public sealed partial class Main
{
    private WeatherCloudLineOfSight? _aiCloudSight;
    private AircraftWeather? _aircraftWeather;
    private WeatherEffects? _recordedWeatherEffects;
    private IceWarning _iceWarning;

    private AircraftWeather AirWeather => _aircraftWeather ??= new AircraftWeather(
        () => _weatherSessionSeed, _heightmap.Meta.Origin)
    {
        // A recording from before spec 0087 has no such effects.
        Effects = _replayData is null
            ? AircraftWeather.FromSettings()
            : _recordedWeatherEffects ?? WeatherEffects.None,
    };

    /// <summary>
    /// Weather at the aircraft for its next step: average wind (specs 0012 and 0024), the air of the clouds,
    /// icing and runway grip. In <c>--globe</c> mode the wind is turned into <see cref="GlobeFlight.Axes"/>.
    /// </summary>
    private void ApplyWeather(AircraftSimulator sim, GlobeFlight? globe = null) =>
        WeatherPresetDiscovery.ApplyWeatherToSim(
            sim, _weatherPreset, _ground, _heightmap.Meta.Origin, _tick * PhysicsDt, globe, AirWeather);

    /// <summary>Cloud sight of every AI observer in solo flight, at the current simulation time.</summary>
    private WeatherCloudLineOfSight AiCloudSight()
    {
        _aiCloudSight ??= CloudFields.CreateSight(() => _weatherSessionSeed, _heightmap.Meta.Origin);
        _aiCloudSight.SetWeather(_weatherPreset, _tick * PhysicsDt);
        return _aiCloudSight;
    }

    /// <summary>
    /// The enemy that a wingman attacks: the nearest one in sight, then the last known course of a target
    /// that went into cloud, then the place in the formation.
    /// </summary>
    private (AircraftState State, Vec3 Ecef) WingmanTarget(Wingman wingman, out bool visible)
    {
        double now = _tick * PhysicsDt;
        visible = TryFindVisibleEnemy(wingman, AiCloudSight(), out AircraftState state, out Vec3 ecef);
        if (visible)
        {
            wingman.LastSeen.See(state.Position, state.VelocityEnu, now);
            return (state, ecef);
        }

        return wingman.LastSeen.TryGuess(now, out Vec3 position, out Vec3 velocity)
            ? PointToFollow(position, velocity)
            : WingmanFormationPoint(wingman);
    }

    private (AircraftState State, Vec3 Ecef) WingmanFormationPoint(Wingman wingman)
    {
        Vec3 forward = _sim.State.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = _sim.State.Orientation.Rotate(Vec3.UnitY);
        int rank = wingman.SlotIndex / 2;
        double lateral = wingman.Side * (120.0 + rank * 90.0);
        double ahead = 100.0 - rank * 60.0;
        Vec3 target = _sim.State.Position + forward * ahead + right * lateral;
        double safeZ = System.Math.Max(target.Z, _ground.HeightAt(target.X, target.Y) + 250.0);
        target = new Vec3(target.X, target.Y, safeZ);
        Vec3 velocity = _sim.State.VelocityEnu.Length >= 60.0
            ? _sim.State.VelocityEnu
            : forward * 120.0;
        return PointToFollow(target, velocity);
    }

    private (AircraftState State, Vec3 Ecef) PointToFollow(Vec3 point, Vec3 velocity) =>
        (new AircraftState
        {
            Position = point,
            VelocityEnu = velocity,
            Orientation = _sim.State.Orientation,
            MassKg = _definition.MassKg,
            FuelKg = _definition.FuelMassKg,
        }, _globeNavigation?.GridToEcef(point) ?? default);

    /// <summary>Tells the player once about each stage of icing, early enough to leave the cloud.</summary>
    private void UpdateIceWarning()
    {
        if (AircraftWeather.Text(_iceWarning.Update(_sim.IceDragShare)) is { } text)
        {
            ShowHeadTrackStatus(text, 6.0);
        }
    }

    /// <summary>End of a recording or of its replay; the replay smoke test compares the two.</summary>
    private string ReplayEndLine() => FormattableString.Invariant(
        $"[replay] end position={_sim.State.Position.X:R} {_sim.State.Position.Y:R} {_sim.State.Position.Z:R} ")
        + FormattableString.Invariant($"ice={_sim.Ice.ClearM + _sim.Ice.RimeM:R}");
}
