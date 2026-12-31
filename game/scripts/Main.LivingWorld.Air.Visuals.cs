using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    internal void ApplyLivingWorldAirWeatherFlat()
    {
        if (!_livingWorldEnabled || _airActiveSlotCount == 0 || _globe)
        {
            return;
        }

        for (int i = 0; i < _airTrafficSlots.Length; i++)
        {
            AirTrafficSlot slot = _airTrafficSlots[i];
            if (slot.Active)
            {
                ApplyWeather(slot.Sim);
            }
        }
    }

    internal void QueueLivingWorldAirObstaclePrewarm(StructureObstacleField obstacleField)
    {
        if (!_livingWorldEnabled || _airActiveSlotCount == 0)
        {
            return;
        }

        for (int i = 0; i < _airTrafficSlots.Length; i++)
        {
            AirTrafficSlot slot = _airTrafficSlots[i];
            if (slot.Active && !slot.Sim.Destroyed)
            {
                QueueAircraftObstaclePrewarm(obstacleField, slot.Sim, slot.Globe, 2_000.0, leadSeconds: 2.0, firingLead: false);
            }
        }
    }

    internal void BeginLivingWorldAirRenderPoseTick()
    {
        if (_poseMode == RenderPoseMode.Latest || _airActiveSlotCount == 0)
        {
            return;
        }

        for (int i = 0; i < _airTrafficSlots.Length; i++)
        {
            AirTrafficSlot slot = _airTrafficSlots[i];
            if (slot.Active)
            {
                slot.Pose.BeginTick(slot.Sim.State.Position, slot.Sim.State.Orientation);
            }
        }
    }

    internal void RecordLivingWorldAirRenderPoseTickEnd()
    {
        if (_poseMode == RenderPoseMode.Latest || _airActiveSlotCount == 0)
        {
            return;
        }

        for (int i = 0; i < _airTrafficSlots.Length; i++)
        {
            AirTrafficSlot slot = _airTrafficSlots[i];
            if (slot.Active)
            {
                AircraftState s = slot.Sim.State;
                slot.Pose.EndTick(s.Position, s.Orientation, s.VelocityEnu, s.AngularVelocityBody);
            }
        }
    }

    internal void SyncLivingWorldAirVisuals(float delta, double relHumidity)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("living-air");
        if (!_livingWorldEnabled || _airActiveSlotCount == 0)
        {
            return;
        }

        for (int i = 0; i < _airTrafficSlots.Length; i++)
        {
            AirTrafficSlot slot = _airTrafficSlots[i];
            if (!slot.Active)
            {
                continue;
            }

            if (AircraftVisual.UsesShowcaseCombatFx(slot.AircraftId))
            {
                slot.Smoke.Update(0.0, 0.0);
            }
            else
            {
                slot.Smoke.Update(slot.Sim.Damage.Smoke, slot.Sim.Damage.Fire);
            }

            Transform3D xform = EvaluateAiTransform(in slot.Pose, slot.Sim);
            slot.Visual.GlobalTransform = xform;
            slot.Visual.UpdateFrom(slot.Sim, delta, damageTarget: slot.Target, relativeHumidity: relHumidity);
            _fleetContrails?.UpdateAircraft(slot.Sim, slot.Visual, _renderOrigin, xform);

            double groundZ = _heightmap.HeightAt(slot.Sim.State.Position.X, slot.Sim.State.Position.Y);
            slot.Visual.Visible = !slot.Sim.Destroyed || slot.Sim.State.Position.Z > groundZ + 2.0;
            slot.Visual.UpdateGroundContact(_ground, _renderOrigin, slot.Sim.State.Position, slot.Sim.GearPosition);
        }
    }

    /// <summary>
    /// Submits BOTH promoted Tier-0 air traffic AND distant Tier-1 (<c>25–45 km</c>) macro proxies
    /// (<c>visual: null</c>) into <see cref="_aircraftVisibility"/> (ADR-0024 / Spec 0041).
    /// Zero allocations.
    /// </summary>
    internal void SubmitLivingWorldAirVisibilityFx()
    {
        if (!_livingWorldEnabled || _aircraftVisibility is null || _trafficDirector is null)
        {
            return;
        }

        // 1. Tier-0 full-fidelity aircraft.
        for (int i = 0; i < _airTrafficSlots.Length; i++)
        {
            AirTrafficSlot slot = _airTrafficSlots[i];
            if (!slot.Active || !slot.Visual.Visible)
            {
                continue;
            }

            AircraftDefinition def = slot.Sim.Definition;
            double len = def.FuselageLengthM > 1.0 ? def.FuselageLengthM : def.MeanChordM * 4.5;
            _aircraftVisibility.SubmitAircraft(
                def.Id,
                def.WingSpanM,
                len,
                slot.Visual.GlobalTransform,
                slot.Sim.State.Position,
                _ground,
                _renderOrigin,
                isLocalPlayer: false,
                cockpitView: false,
                slot.Visual);
        }

        // 2. Tier-1 (25-45 km) distant proxy silhouettes & canopy sun glints (zero 3D mesh cost).
        int maxTier1 = AirTrafficPlanner.GetDensityTargets(GameSettings.TrafficDensity).MaxTier1Silhouettes;
        int submittedTier1 = 0;
        int planCount = _airTrafficPlanner.PlanCount;
        for (int i = 0; i < planCount && submittedTier1 < maxTier1; i++)
        {
            ref readonly AirTrafficPlanRecord plan = ref _airTrafficPlanner.GetPlanReadOnly(i);
            if (plan.IsTier0Controlled || plan.SpeedMs < 10.0)
            {
                continue;
            }

            if (plan.DirectorIndex < 0 || plan.DirectorIndex >= _trafficDirector.ActorCount)
            {
                continue;
            }

            ref readonly TrafficActorRecord rec = ref _trafficDirector.GetActor(plan.DirectorIndex);
            if (rec.IsDead || rec.Tier != TrafficTier.Tier1)
            {
                continue;
            }

            if (!AirTrafficPlanner.TryGetArchetype(plan.ArchetypeId, out AirTrafficArchetype arch))
            {
                continue;
            }

            var enuPos = new Vec3(plan.EastM, plan.NorthM, plan.AltitudeM);
            Quat q = Quat.FromHeading(plan.HeadingRad);
            Transform3D proxyXform = SimBridge.ToGodot(q, enuPos, _renderOrigin);
            _aircraftVisibility.SubmitAircraft(
                arch.AircraftId,
                arch.WingSpanM,
                arch.FuselageLengthM,
                proxyXform,
                enuPos,
                _ground,
                _renderOrigin,
                isLocalPlayer: false,
                cockpitView: false,
                visual: null);
            submittedTier1++;
        }
    }

    internal int AppendLivingWorldAirAaaTargets(int startCount)
    {
        int n = startCount;
        if (!_livingWorldEnabled || _airActiveSlotCount == 0)
        {
            return n;
        }

        for (int i = 0; i < _airTrafficSlots.Length && n < MaxLivingWorldTargets; i++)
        {
            AirTrafficSlot slot = _airTrafficSlots[i];
            if (!slot.Active || slot.Sim.Destroyed)
            {
                continue;
            }

            AaaFaction aaaFaction = slot.Faction switch
            {
                TrafficFaction.Axis => AaaFaction.Axis,
                TrafficFaction.Neutral => AaaFaction.Neutral,
                _ => AaaFaction.Allied,
            };
            Vec3 p = slot.Sim.State.Position;
            _aaaTargetsScratch[n] = LivingWorldCatalogs.CreateAaaTarget(
                (uint)n, slot.Sim, p, aaaFaction, _ground.HeightAt(p.X, p.Y));
            _stratAircraftPosScratch[n] = p;
            n++;
        }

        return n;
    }

    internal bool TryResolveLivingWorldAirByTargetIndex(int targetIndex, int startIndex, out AircraftSimulator? sim)
    {
        sim = null;
        if (!_livingWorldEnabled || _airActiveSlotCount == 0 || targetIndex < startIndex)
        {
            return false;
        }

        int cursor = startIndex;
        for (int i = 0; i < _airTrafficSlots.Length; i++)
        {
            AirTrafficSlot slot = _airTrafficSlots[i];
            if (!slot.Active || slot.Sim.Destroyed)
            {
                continue;
            }

            if (cursor == targetIndex)
            {
                sim = slot.Sim;
                return true;
            }

            cursor++;
        }

        return false;
    }

    internal void WireLivingWorldAirDamageTargets()
    {
        if (!_livingWorldEnabled || _airActiveSlotCount == 0 || _sim is null)
        {
            return;
        }

        for (int i = 0; i < _airTrafficSlots.Length; i++)
        {
            AirTrafficSlot slot = _airTrafficSlots[i];
            if (!slot.Active)
            {
                continue;
            }

            EnsureTarget(_sim, slot.Target);
            for (int e = 0; e < _enemies.Count; e++)
            {
                EnsureTarget(_enemies[e].Sim, slot.Target);
            }
            for (int w = 0; w < _wingmen.Count; w++)
            {
                EnsureTarget(_wingmen[w].Sim, slot.Target);
            }
        }
    }

    internal void ApplyBlastToLivingWorldAir(Vec3 localPos, double radiusM, double explosiveKg)
    {
        if (!_livingWorldEnabled || _airActiveSlotCount == 0)
        {
            return;
        }

        double maxReach = radiusM * 4.5 + 30.0;
        double maxReachSq = maxReach * maxReach;
        for (int i = 0; i < _airTrafficSlots.Length; i++)
        {
            AirTrafficSlot slot = _airTrafficSlots[i];
            if (!slot.Active || slot.Sim.Destroyed)
            {
                continue;
            }

            Vec3 p = slot.Sim.State.Position;
            double dx = p.X - localPos.X;
            double dy = p.Y - localPos.Y;
            double dz = p.Z - localPos.Z;
            double dSq = dx * dx + dy * dy + dz * dz;
            if (dSq > maxReachSq)
            {
                continue;
            }

            double dist = DeterministicMath.Sqrt(dSq);
            double normDmg = DeterministicMath.Clamp((1.0 - dist / maxReach) * (explosiveKg / 120.0), 0.05, 1.0);
            double impulse = DeterministicMath.Clamp((1.0 - dist / maxReach) * 18.0, 1.0, 22.0);
            LivingWorldCatalogs.ApplyAirframeHazard(slot.Sim, normDmg, impulse, localPos);
        }
    }

}
