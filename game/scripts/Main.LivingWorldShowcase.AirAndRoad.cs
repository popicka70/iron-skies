using System;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private ulong _lwShowcaseTrackedVehicleId;
    private ulong _lwShowcaseLoggedVehicleId;
    private ulong _lwShowcaseTrackedAirId;
    private ulong _lwShowcaseLoggedAirId;

    private bool TryComputeRoadTrafficShowcaseCamera(
        double t,
        out Vector3 desiredPos,
        out Vector3 desiredLook,
        out Vector3 lookUp,
        out float fov)
    {
        desiredPos = Vector3.Zero;
        desiredLook = Vector3.Zero;
        lookUp = Vector3.Up;
        fov = 46.0f;

        if (_groundVehicles is null)
        {
            return false;
        }

        Vec3 focus = ResolveLivingWorldPlayerFocusLocal();
        EnsureLivingWorldRoadsSeeded(focus.X, focus.Y);
        SyncLivingWorldRoadBubble(focus.X, focus.Y, force: _groundVehicles.Count == 0);
        if (_groundVehicles.Count == 0)
        {
            return false;
        }

        int vIdx = _lwShowcaseTrackedVehicleId != 0
            ? _groundVehicles.FindVehicleIndex(_lwShowcaseTrackedVehicleId)
            : -1;
        if (vIdx < 0)
        {
            vIdx = FindBestRoadShowcaseVehicleIndex(focus.X, focus.Y);
            if (vIdx < 0)
            {
                return false;
            }
            _lwShowcaseTrackedVehicleId = _groundVehicles.GetVehicleRef(vIdx).ActorId;
            _lwShowcaseCamInit = false;
        }

        double subTick = GetLivingWorldSubTickFraction();
        _groundVehicles.GetInterpolatedPose(vIdx, subTick, out Vec3 vPos, out double vYaw, out _, out _);
        ref readonly GroundVehicleInstance inst = ref _groundVehicles.GetVehicleRef(vIdx);

        // Average with nearby convoy/apron peers within 120 m so multi-vehicle groups frame cleanly.
        double sumE = vPos.X;
        double sumN = vPos.Y;
        double sumZ = vPos.Z;
        int groupCnt = 1;
        for (int i = 0; i < _groundVehicles.Count; i++)
        {
            if (i == vIdx) continue;
            ref readonly GroundVehicleInstance other = ref _groundVehicles.GetVehicleRef(i);
            if (!other.Active || other.Damage.IsDestroyed) continue;
            double dx = other.EastM - vPos.X;
            double dy = other.NorthM - vPos.Y;
            if (dx * dx + dy * dy <= 120.0 * 120.0)
            {
                sumE += other.EastM;
                sumN += other.NorthM;
                sumZ += other.WorldPosition.Z;
                groupCnt++;
            }
        }

        double lookE = sumE / groupCnt;
        double lookN = sumN / groupCnt;
        double lookZ = sumZ / groupCnt + 1.8;
        FocusTerrainOnShowcase(lookE, lookN);

        double sweep = Math.Clamp(t / 18.0, 0.0, 1.0);
        double baseAngle = 0.55 + sweep * 0.85;
        double dist = groupCnt > 1 ? 40.0 : 28.0;
        double camAlt = groupCnt > 1 ? 16.0 : 12.0;
        double fwdE = Math.Cos(vYaw);
        double fwdN = Math.Sin(vYaw);
        double rightE = Math.Sin(vYaw);
        double rightN = -Math.Cos(vYaw);

        // Pick an unoccluded camera offset so downtown rooftops never block the tracked road convoy.
        double camE = lookE + (fwdE * Math.Cos(baseAngle) + rightE * Math.Sin(baseAngle)) * dist;
        double camN = lookN + (fwdN * Math.Cos(baseAngle) + rightN * Math.Sin(baseAngle)) * dist;
        double camGround = _ground.HeightAt(camE, camN);
        double camZ = Math.Max(camGround + 6.0, lookZ + camAlt);
        if (IsShowcaseSightlineOccluded(lookE, lookN, lookZ, camE, camN, camZ))
        {
            double[] angleOffsets = { 0.0, 0.85, -0.85, 1.65, -1.65, Math.PI };
            double[] altSteps = { camAlt, 24.0, 34.0, 46.0 };
            bool foundClear = false;
            for (int a = 0; a < altSteps.Length && !foundClear; a++)
            {
                for (int o = 0; o < angleOffsets.Length; o++)
                {
                    double tryAng = baseAngle + angleOffsets[o];
                    double tryE = lookE + (fwdE * Math.Cos(tryAng) + rightE * Math.Sin(tryAng)) * dist;
                    double tryN = lookN + (fwdN * Math.Cos(tryAng) + rightN * Math.Sin(tryAng)) * dist;
                    double tryG = _ground.HeightAt(tryE, tryN);
                    double tryZ = Math.Max(tryG + 6.0, lookZ + altSteps[a]);
                    if (!IsShowcaseSightlineOccluded(lookE, lookN, lookZ, tryE, tryN, tryZ))
                    {
                        camE = tryE;
                        camN = tryN;
                        camZ = tryZ;
                        foundClear = true;
                        break;
                    }
                }
            }
            if (!foundClear)
            {
                camZ = Math.Max(camGround + 38.0, lookZ + 44.0);
            }
        }

        if (_lwShowcaseLoggedVehicleId != inst.ActorId)
        {
            _lwShowcaseLoggedVehicleId = inst.ActorId;
            _terrain?.SetFocus(new Vector3((float)lookE, 0.0f, (float)-lookN), immediatePatches: true);
            GD.Print($"[living-world-showcase] road-traffic tracking actor={inst.ActorId} " +
                     $"parked={inst.IsParked} spd={inst.SpeedMs:F2}m/s group={groupCnt} " +
                     $"E={vPos.X:F0} N={vPos.Y:F0} Z={vPos.Z:F1}m totalVehicles={_groundVehicles.Count}");
        }

        ComputeShowcaseWorldFrame(lookE, lookN, lookZ, camE, camN, camZ, out desiredLook, out desiredPos, out lookUp);
        return true;
    }

    private bool IsShowcaseSightlineOccluded(
        double lookE,
        double lookN,
        double lookZ,
        double camE,
        double camN,
        double camZ)
    {
        if (_obstacles is null)
        {
            return false;
        }

        // Sample camera point + intermediate sightline points with a 3 m clearance margin.
        for (int s = 1; s <= 4; s++)
        {
            double frac = s * 0.25;
            double pe = lookE + (camE - lookE) * frac;
            double pn = lookN + (camN - lookN) * frac;
            double pz = lookZ + (camZ - lookZ) * frac;
            if (_obstacles.Intersects(new Vec3(pe, pn, pz))
                || _obstacles.Intersects(new Vec3(pe, pn, pz - 3.0)))
            {
                return true;
            }
        }

        return false;
    }

    private bool IsRoadSpotOpenForShowcase(double eastM, double northM, double elevM)
    {
        if (_obstacles is null)
        {
            return true;
        }

        const double checkRadius = 24.0;
        double z = elevM + 6.0;
        return !_obstacles.Intersects(new Vec3(eastM + checkRadius, northM, z))
            && !_obstacles.Intersects(new Vec3(eastM - checkRadius, northM, z))
            && !_obstacles.Intersects(new Vec3(eastM, northM + checkRadius, z))
            && !_obstacles.Intersects(new Vec3(eastM, northM - checkRadius, z));
    }

    private int FindBestRoadShowcaseVehicleIndex(double focusE, double focusN)
    {
        if (_groundVehicles is null || _groundVehicles.Count == 0)
        {
            return -1;
        }

        int bestOpenMoving = -1;
        double bestOpenMovingDistSq = double.MaxValue;
        int bestMoving = -1;
        double bestMovingDistSq = double.MaxValue;
        int bestParked = -1;
        double bestParkedDistSq = double.MaxValue;
        for (int i = 0; i < _groundVehicles.Count; i++)
        {
            ref readonly GroundVehicleInstance v = ref _groundVehicles.GetVehicleRef(i);
            if (!v.Active || v.Damage.IsDestroyed)
            {
                continue;
            }
            double dx = v.EastM - focusE;
            double dy = v.NorthM - focusN;
            double dSq = dx * dx + dy * dy;
            if (!v.IsParked && v.SpeedMs > 1.0)
            {
                if (IsRoadSpotOpenForShowcase(v.EastM, v.NorthM, v.WorldPosition.Z) && dSq < bestOpenMovingDistSq)
                {
                    bestOpenMovingDistSq = dSq;
                    bestOpenMoving = i;
                }
                if (dSq < bestMovingDistSq)
                {
                    bestMovingDistSq = dSq;
                    bestMoving = i;
                }
            }
            else if (dSq < bestParkedDistSq)
            {
                bestParkedDistSq = dSq;
                bestParked = i;
            }
        }

        if (bestOpenMoving >= 0) return bestOpenMoving;
        return bestMoving >= 0 ? bestMoving : bestParked;
    }

    private bool TryComputeMedMaritimeShowcaseCamera(
        double t,
        out Vector3 desiredPos,
        out Vector3 desiredLook,
        out Vector3 lookUp,
        out float fov)
    {
        Vec3 focus = ResolveLivingWorldPlayerFocusLocal();
        EnsureLivingWorldMaritimeSeeded(focus.X, focus.Y);
        SyncLivingWorldMaritimeBubble(focus.X, focus.Y, force: _vessels.Count == 0);

        // Prefer cruising military patrol or convoy in the Mediterranean, falling back to docked harbour berths.
        if (TryComputeConvoyShowcaseCamera(t, out desiredPos, out desiredLook, out lookUp, out fov))
        {
            return true;
        }

        return TryComputeHarbourShowcaseCamera(t, out desiredPos, out desiredLook, out lookUp, out fov);
    }

    private bool TryComputeAirTrafficShowcaseCamera(
        double t,
        out Vector3 desiredPos,
        out Vector3 desiredLook,
        out Vector3 lookUp,
        out float fov)
    {
        desiredPos = Vector3.Zero;
        desiredLook = Vector3.Zero;
        lookUp = Vector3.Up;
        fov = 46.0f;

        Vec3 focus = ResolveLivingWorldPlayerFocusLocal();
        if (_airActiveSlotCount == 0)
        {
            SyncLivingWorldAirBubble(focus.X, focus.Y, maxPromotionsPerCall: 4);
        }

        AirTrafficSlot? slot = null;
        if (_lwShowcaseTrackedAirId != 0)
        {
            for (int i = 0; i < _airTrafficSlots.Length; i++)
            {
                if (_airTrafficSlots[i].Active && _airTrafficSlots[i].ActorId == _lwShowcaseTrackedAirId)
                {
                    slot = _airTrafficSlots[i];
                    break;
                }
            }
        }

        if (slot is null)
        {
            slot = FindBestAirTrafficShowcaseSlot(focus.X, focus.Y);
            if (slot is null)
            {
                return false;
            }
            _lwShowcaseTrackedAirId = slot.ActorId;
            _lwShowcaseCamInit = false;
        }

        ref readonly AirTrafficPlanRecord plan = ref _airTrafficPlanner.GetPlanReadOnly(slot.PlanIndex);
        Transform3D aiXform = EvaluateAiTransform(in slot.Pose, slot.Sim);
        Vector3 aiPos = aiXform.Origin;
        Basis aiBasis = aiXform.Basis;

        FocusTerrainOnShowcase(plan.EastM, plan.NorthM);

        double sweep = Math.Clamp(t / 20.0, 0.0, 1.0);
        float angle = (float)(0.58 + sweep * 0.92);
        Vector3 fwd = (-aiBasis.Z);
        if (fwd.LengthSquared() < 1e-4f) fwd = Vector3.Forward;
        fwd = fwd.Normalized();
        Vector3 up = aiBasis.Y.LengthSquared() > 1e-4f ? aiBasis.Y.Normalized() : Vector3.Up;
        Vector3 right = fwd.Cross(up);
        if (right.LengthSquared() < 1e-4f) right = Vector3.Right;
        right = right.Normalized();

        float span = (float)Math.Clamp(slot.Sim.Definition.WingSpanM, 10.0, 32.0);
        float dist = Math.Clamp(span * 1.9f, 24.0f, 52.0f);
        float heightOff = plan.Phase is AirTrafficPhase.TakeoffRoll or AirTrafficPhase.Rollout or AirTrafficPhase.Flare
            ? 8.5f
            : 11.0f;

        desiredLook = aiPos + up * 1.5f;
        desiredPos = aiPos + fwd * (MathF.Cos(angle) * dist) + right * (MathF.Sin(angle) * dist) + up * heightOff;
        lookUp = Vector3.Up;

        if (_lwShowcaseLoggedAirId != slot.ActorId)
        {
            _lwShowcaseLoggedAirId = slot.ActorId;
            _terrain?.SetFocus(new Vector3((float)plan.EastM, 0.0f, (float)-plan.NorthM), immediatePatches: true);
            GD.Print($"[living-world-showcase] air-traffic tracking actor={slot.ActorId} " +
                     $"type={slot.AircraftId} phase={plan.Phase} circuit={plan.MissionKind == AirTrafficMissionKind.TrainingCircuit} " +
                     $"E={plan.EastM:F0} N={plan.NorthM:F0} alt={plan.AltitudeM:F1}m spd={slot.Sim.Telemetry.SpeedMs:F1}m/s " +
                     $"tier0={_airActiveSlotCount} plans={_airTrafficPlanner.PlanCount}");
        }

        return true;
    }

    private AirTrafficSlot? FindBestAirTrafficShowcaseSlot(double focusE, double focusN)
    {
        AirTrafficSlot? best = null;
        int bestPriority = int.MaxValue;
        double bestDistSq = double.MaxValue;

        for (int i = 0; i < _airTrafficSlots.Length; i++)
        {
            AirTrafficSlot slot = _airTrafficSlots[i];
            if (!slot.Active || slot.Sim.Destroyed)
            {
                continue;
            }

            ref readonly AirTrafficPlanRecord plan = ref _airTrafficPlanner.GetPlanReadOnly(slot.PlanIndex);
            int priority = plan.Phase switch
            {
                AirTrafficPhase.TakeoffRoll => 0,
                AirTrafficPhase.FinalApproach => 1,
                AirTrafficPhase.Flare => 1,
                AirTrafficPhase.Rollout => 1,
                AirTrafficPhase.InitialClimb => 2,
                AirTrafficPhase.PatternEntry or AirTrafficPhase.Downwind or AirTrafficPhase.Base => 3,
                _ => plan.MissionKind == AirTrafficMissionKind.TrainingCircuit ? 4 : 5,
            };
            double dx = plan.EastM - focusE;
            double dy = plan.NorthM - focusN;
            double dSq = dx * dx + dy * dy;

            if (priority < bestPriority || (priority == bestPriority && dSq < bestDistSq))
            {
                bestPriority = priority;
                bestDistSq = dSq;
                best = slot;
            }
        }

        return best;
    }

    private void ComputeShowcaseWorldFrame(
        double lookE,
        double lookN,
        double lookZ,
        double camE,
        double camN,
        double camZ,
        out Vector3 desiredLook,
        out Vector3 desiredPos,
        out Vector3 lookUp)
    {
        double originE = _renderOrigin.East;
        double originN = _renderOrigin.North;
        GlobeRender? globe = _renderOrigin.Globe;
        GlobeGeodesy.Frame? globeAnchor = globe is { } g ? g.UnitAt(originE, originN).Basis : null;
        MaritimeVesselRenderer.ComputeLocalFrame(
            globe, lookE, lookN, lookZ, originE, originN, globeAnchor,
            out desiredLook, out _, out _, out lookUp);
        MaritimeVesselRenderer.ComputeLocalFrame(
            globe, camE, camN, camZ, originE, originN, globeAnchor,
            out desiredPos, out _, out _, out _);
    }
}
