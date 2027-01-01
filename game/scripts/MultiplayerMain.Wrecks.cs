using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.Game.Net;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Client-only wrecks of remote players (spec 0071). The server replaces a dead player's aircraft
/// after five seconds, often long before the wreck is down. The client then keeps the old visual and
/// flies it to the ground with the same flight model, while the player gets a new visual. Wrecks are
/// scenery: they are never sent over the network and cannot be hit (ADR-0020).
/// </summary>
public partial class MultiplayerMain
{
    private const int MaxWrecks = 16;
    private const int MaxWreckTicksPerFrame = 24;
    private const double WreckRestSeconds = 5.0;
    private const double MaxWreckAgeSeconds = 240.0;
    private const double RestHeightMeters = 5.0;

    private sealed class FallingWreck
    {
        public required byte PlayerId { get; init; }
        public required AircraftVisual Visual { get; init; }
        public required DamageSmoke Smoke { get; init; }
        public required AircraftSimulator Sim { get; init; }
        public required GlobeFlight? Globe { get; init; }
        public required float SmokeLevel { get; init; }
        public required float FireLevel { get; init; }
        public bool Resting;
        public double RestSeconds;
        public double AgeSeconds;
        public double PendingSeconds;
    }

    private readonly List<FallingWreck> _wrecks = new();

    /// <summary>
    /// Hands the remote's current visual over to a local wreck. Called at the first sign of a
    /// respawn, which is either the reset damage message or the first living snapshot.
    /// </summary>
    private void ReleaseRemoteWreck(RemotePlayer remote)
    {
        AirframeDamageState? damage = remote.AirframeDamage;
        AircraftDefinition definition = _definitions[
            Math.Clamp((int)remote.AircraftType, 0, _definitions.Length - 1)];
        bool hasPose = remote.Interpolator.HasSample;
        Vec3 velocity = remote.Motion.Velocity;
        RemotePose pose = NetworkClient.EvaluateRemotePose(in remote.Interpolator, RemotePoseClockSeconds());

        // The respawned aircraft starts clean, somewhere else: no old damage, no glide from the wreck.
        remote.AwaitingRespawnPose = true;
        remote.AirframeDamage = CreateRemoteAirframeDamage(definition);
        remote.Interpolator.Reset();
        if (remote.Visual is not { } visual || remote.Smoke is not { } smoke)
        {
            return;
        }

        remote.Visual = null;
        remote.Smoke = null;
        if (!hasPose)
        {
            visual.QueueFree();
            return;
        }

        Vec3 wreckPos = pose.Position;
        if (_renderOrigin.Globe is { } wreckGlobe)
        {
            if (!wreckGlobe.TryGridAt(GlobeGeodesy.FromEcef(pose.Position), out wreckPos))
            {
                visual.QueueFree();
                return;
            }
        }

        var state = new AircraftState
        {
            Position = wreckPos,
            VelocityEnu = velocity,
            Orientation = pose.Orientation,
            AngularVelocityBody = remote.Motion.BodyRates,
            MassKg = definition.MassKg,
            FuelKg = definition.FuelMassKg,
        };
        GlobeFlight? globe = null;
        if (_globe)
        {
            globe = new GlobeFlight(_map.Meta.Origin, _ground, state, definition, airborne: true);
            globe.SetNetworkPose(state, pose.Position, velocity, pose.Orientation);
        }

        var sim = new AircraftSimulator(definition, state, globe ?? _ground)
        {
            AllowIrreversibleStructuralFailure = false,
        };
        sim.SetGearAndFlaps(pose.Gear, pose.Flap);
        if (damage is not null)
        {
            NetProtocol.NetAirframeDamage.PopulateFrom(remote.Current.PlayerId, damage).ApplyTo(sim.AirframeDamage);
            NetAirframeDamageExt.PopulateFrom(
                remote.Current.PlayerId, damage, null, DamageExtNetProtocol.AllSectionsMask)
                .ApplyTo(sim.AirframeDamage);
        }
        sim.Health = 0.0;

        if (_wrecks.Count >= MaxWrecks)
        {
            RemoveWreckAt(0);
        }
        double fire = remote.Current.Fire / 255.0;
        var wreck = new FallingWreck
        {
            PlayerId = remote.Current.PlayerId,
            Visual = visual,
            Smoke = smoke,
            Sim = sim,
            Globe = globe,
            SmokeLevel = (float)Math.Max(0.8, fire),
            FireLevel = (float)fire,
            Resting = velocity.LengthSquared < 1.0 && HeightAboveGround(state.Position) < RestHeightMeters,
        };
        _wrecks.Add(wreck);
        LogWreck("released", wreck);
    }

    private void UpdateWrecks(double delta)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("wrecks");
        for (int i = _wrecks.Count - 1; i >= 0; i--)
        {
            FallingWreck wreck = _wrecks[i];
            wreck.AgeSeconds += delta;
            StepWreck(wreck, delta);
            DrawWreck(wreck, delta);

            // Keep the visual until its own chunks are down as well: they are drawn by it.
            if ((wreck.RestSeconds >= WreckRestSeconds && !wreck.Visual.HasFallingDebris)
                || wreck.AgeSeconds >= MaxWreckAgeSeconds)
            {
                RemoveWreckAt(i);
            }
        }
    }

    private void StepWreck(FallingWreck wreck, double delta)
    {
        if (wreck.Resting)
        {
            wreck.RestSeconds += delta;
            return;
        }

        var controls = new Controls(GearDown: wreck.Sim.GearPosition, Mixture: 0.9);
        wreck.PendingSeconds = Math.Min(wreck.PendingSeconds + delta, MaxWreckTicksPerFrame * PhysicsDt);
        while (wreck.PendingSeconds >= PhysicsDt && !wreck.Resting)
        {
            wreck.PendingSeconds -= PhysicsDt;
            if (wreck.Globe is { } globe)
                globe.Step(wreck.Sim, controls, PhysicsDt);
            else
                wreck.Sim.Step(controls, PhysicsDt);

            if ((wreck.Sim.Crashed || wreck.Sim.Telemetry.OnGround)
                && wreck.Sim.State.VelocityEnu.LengthSquared < 1.0)
            {
                wreck.Resting = true;
                wreck.PendingSeconds = 0.0;
                LogWreck("grounded", wreck);
            }
        }
    }

    private void DrawWreck(FallingWreck wreck, double delta)
    {
        AircraftSimulator sim = wreck.Sim;
        AircraftState state = sim.State;
        Vec3 position = state.Position + state.VelocityEnu * wreck.PendingSeconds;
        AircraftVisual visual = wreck.Visual;
        visual.GlobalTransform = SimBridge.ToGodot(state.Orientation, position, _renderOrigin);
        visual.UpdateExternal(sim.EngineRpmAt(0), sim.FlapPosition, sim.GearPosition, delta);
        visual.SetDebrisWorld(_ground, _renderOrigin);
        visual.UpdateRemoteAirframeDamage(
            sim.AirframeDamage, position, state.Orientation, state.VelocityEnu, delta);
        wreck.Smoke.Update(wreck.SmokeLevel, wreck.FireLevel);

        AircraftDefinition definition = sim.Definition;
        _aircraftVisibility?.SubmitAircraft(
            definition.Id,
            definition.WingSpanM,
            definition.FuselageLengthM > 1.0 ? definition.FuselageLengthM : definition.MeanChordM * 4.5,
            visual.GlobalTransform,
            position,
            _ground,
            _renderOrigin,
            isLocalPlayer: false,
            cockpitView: false,
            visual);
    }

    private void RemoveWreckAt(int index)
    {
        _wrecks[index].Visual.QueueFree();
        _wrecks.RemoveAt(index);
    }

    private double HeightAboveGround(Vec3 position) =>
        position.Z - _ground.HeightAt(position.X, position.Y);

    private void LogWreck(string what, FallingWreck wreck)
    {
        GD.Print(string.Create(
            CultureInfo.InvariantCulture,
            $"[mp] wreck {what} player={wreck.PlayerId} agl={HeightAboveGround(wreck.Sim.State.Position):F1} speed={wreck.Sim.State.VelocityEnu.Length:F1} age={wreck.AgeSeconds:F1}"));
    }
}
