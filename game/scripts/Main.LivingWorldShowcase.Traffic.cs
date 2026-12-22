using System;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Vehicles;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private uint _lwShowcaseTrackedTrainId;
    private uint _lwShowcaseLoggedTrainId;
    private uint _lwShowcaseLastCamTrainId;
    private double _lwShowcaseLastTrackRebuildE;
    private double _lwShowcaseLastTrackRebuildN;
    private bool _lwShowcaseHasTrackRebuild;
    private bool _lwShowcaseHasTerrainFocus;
    private double _lwShowcaseTerrainFocusE;
    private double _lwShowcaseTerrainFocusN;

    private void ResetShowcaseTrainCameraLock()
    {
        if (IsStagedTrainShowcase())
        {
            return;
        }

        _lwShowcaseTrackedTrainId = 0;
        _lwShowcaseLoggedTrainId = 0;
        _lwShowcaseCamInit = false;
        _lwShowcaseHasTrackRebuild = false;
        _lwShowcaseHasTerrainFocus = false;
    }

    private bool TryComputeConvoyShowcaseCamera(
        double t,
        out Vector3 desiredPos,
        out Vector3 desiredLook,
        out Vector3 lookUp,
        out float fov)
    {
        desiredPos = Vector3.Zero;
        desiredLook = Vector3.Zero;
        lookUp = Vector3.Up;
        fov = 50.0f;

        Vec3 focus = ResolveLivingWorldPlayerFocusLocal();
        SyncLivingWorldMaritimeBubble(focus.X, focus.Y, force: _vessels.Count == 0);

        int slot = _lwShowcaseTrackedVesselId != 0
            ? FindPromotedMaritimeSlotById(_lwShowcaseTrackedVesselId)
            : -1;
        if (slot < 0)
        {
            slot = FindBestConvoyVesselSlot(focus.X, focus.Y);
            if (slot < 0)
            {
                slot = FindNearestPromotedMaritimeSlot(focus.X, focus.Y, wantDocked: false);
                if (slot < 0)
                {
                    return false;
                }
            }

            _lwShowcaseTrackedVesselId = _vessels[slot].Id;
            _lwShowcaseCamInit = false;
        }

        MaritimeVesselSim anchor = _vessels[slot];
        float maritimeAlpha = GetLivingWorldMaritimeAlpha();
        anchor.GetInterpolatedPose(
            maritimeAlpha,
            out double anchorE,
            out double anchorN,
            out double anchorElev,
            out _,
            out double anchorHdg,
            out _,
            out _);
        int anchorMeta = _vesselToMetaIndex[slot];
        int anchorLane = anchorMeta >= 0 ? _maritimeActors[anchorMeta].LaneIndex : -1;
        bool isConvoy = anchorMeta >= 0 && _maritimeActors[anchorMeta].IsConvoy;

        double sinH = 0.0;
        double cosH = 0.0;
        int groupCount = 0;
        const double groupRadiusSq = 2_800.0 * 2_800.0;

        for (int s = 0; s < _vessels.Count; s++)
        {
            MaritimeVesselSim v = _vessels[s];
            if (v.State == SubmarineState.Sunk)
            {
                continue;
            }

            int mIdx = _vesselToMetaIndex[s];
            if (mIdx < 0 || _maritimeActors[mIdx].IsDocked)
            {
                continue;
            }

            v.GetInterpolatedPose(maritimeAlpha, out double vE, out double vN, out _, out _, out double vHdg, out _, out _);
            bool sameGroup = isConvoy && anchorLane >= 0
                ? _maritimeActors[mIdx].LaneIndex == anchorLane
                : ((vE - anchorE) * (vE - anchorE)
                   + (vN - anchorN) * (vN - anchorN) <= groupRadiusSq);
            if (!sameGroup)
            {
                continue;
            }

            sinH += Math.Sin(vHdg);
            cosH += Math.Cos(vHdg);
            groupCount++;
        }

        double avgHeading = groupCount > 0 ? Math.Atan2(sinH, cosH) : anchorHdg;
        double fwdE = Math.Sin(avgHeading);
        double fwdN = Math.Cos(avgHeading);
        double rightE = Math.Cos(avgHeading);
        double rightN = -Math.Sin(avgHeading);

        // Compute true longitudinal/lateral bounding-box midpoint along avgHeading so lead ships never crop.
        double minLong = double.PositiveInfinity;
        double maxLong = double.NegativeInfinity;
        double minLat = double.PositiveInfinity;
        double maxLat = double.NegativeInfinity;
        for (int s = 0; s < _vessels.Count; s++)
        {
            MaritimeVesselSim v = _vessels[s];
            if (v.State == SubmarineState.Sunk)
            {
                continue;
            }

            int mIdx = _vesselToMetaIndex[s];
            if (mIdx < 0 || _maritimeActors[mIdx].IsDocked)
            {
                continue;
            }

            v.GetInterpolatedPose(maritimeAlpha, out double vE, out double vN, out _, out _, out _, out _, out _);
            bool sameGroup = isConvoy && anchorLane >= 0
                ? _maritimeActors[mIdx].LaneIndex == anchorLane
                : ((vE - anchorE) * (vE - anchorE)
                   + (vN - anchorN) * (vN - anchorN) <= groupRadiusSq);
            if (!sameGroup)
            {
                continue;
            }

            double de = vE - anchorE;
            double dn = vN - anchorN;
            double projLong = de * fwdE + dn * fwdN;
            double projLat = de * rightE + dn * rightN;
            double halfLen = 0.5 * v.Spec.LengthM;
            double halfBeam = 0.5 * v.Spec.BeamM;
            minLong = Math.Min(minLong, projLong - halfLen);
            maxLong = Math.Max(maxLong, projLong + halfLen);
            minLat = Math.Min(minLat, projLat - halfBeam);
            maxLat = Math.Max(maxLat, projLat + halfBeam);
        }

        double centerE = anchorE;
        double centerN = anchorN;
        double halfSpan = 220.0;
        if (groupCount > 0 && maxLong >= minLong && maxLat >= minLat)
        {
            double midLong = 0.5 * (minLong + maxLong);
            double midLat = 0.5 * (minLat + maxLat);
            centerE = anchorE + fwdE * midLong + rightE * midLat;
            centerN = anchorN + fwdN * midLong + rightN * midLat;
            halfSpan = 0.5 * Math.Max(maxLong - minLong, (maxLat - minLat) * 1.35);
        }

        halfSpan = Math.Clamp(halfSpan, 220.0, 950.0);
        double sweep = Math.Clamp(t / 18.0, 0.0, 1.0);
        double bearingRad = avgHeading + 0.72 + sweep * 0.60;
        double dist = Math.Clamp(halfSpan * 1.95, 960.0, 1850.0);
        double camAlt = Math.Clamp(halfSpan * 0.30, 155.0, 260.0);
        double lookZ = anchorElev + 8.0;

        if (_lwShowcaseLoggedVesselId != anchor.Id)
        {
            _lwShowcaseLoggedVesselId = anchor.Id;
            GD.Print($"[living-world-showcase] {_lwShowcaseScenario} tracking convoy anchor={anchor.Id} " +
                     $"spec={anchor.Spec.Id} lane={anchorLane} ships={groupCount} spanR={halfSpan:F0}m " +
                     $"spd={anchor.SpeedMs:F2}m/s wake={anchor.Wake.Intensity01:F2} E={centerE:F0} N={centerN:F0}");
        }

        double originE = _renderOrigin.East;
        double originN = _renderOrigin.North;
        GlobeRender? globe = _renderOrigin.Globe;
        GlobeGeodesy.Frame? globeAnchor = globe is { } g ? g.UnitAt(originE, originN).Basis : null;
        MaritimeVesselRenderer.ComputeLocalFrame(
            globe, centerE, centerN, lookZ, originE, originN, globeAnchor,
            out desiredLook, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis);
        Vector3 offsetDir = eastAxis * (float)Math.Sin(bearingRad) + northAxis * (float)Math.Cos(bearingRad);
        desiredPos = desiredLook + offsetDir * (float)dist + upAxis * (float)(camAlt - lookZ);
        lookUp = upAxis;
        return true;
    }

    private bool TryComputeHarbourShowcaseCamera(
        double t,
        out Vector3 desiredPos,
        out Vector3 desiredLook,
        out Vector3 lookUp,
        out float fov)
    {
        desiredPos = Vector3.Zero;
        desiredLook = Vector3.Zero;
        lookUp = Vector3.Up;
        fov = 48.0f;

        Vec3 focus = ResolveLivingWorldPlayerFocusLocal();
        SyncLivingWorldMaritimeBubble(focus.X, focus.Y, force: _vessels.Count == 0);

        int slot = _lwShowcaseTrackedVesselId != 0
            ? FindPromotedMaritimeSlotById(_lwShowcaseTrackedVesselId)
            : -1;
        if (slot < 0)
        {
            slot = FindBestHarbourClusterSlot(focus.X, focus.Y);
            if (slot < 0)
            {
                return false;
            }

            _lwShowcaseTrackedVesselId = _vessels[slot].Id;
            _lwShowcaseCamInit = false;
        }

        MaritimeVesselSim anchor = _vessels[slot];
        const double clusterRadiusSq = 1_500.0 * 1_500.0;
        double sumE = 0.0;
        double sumN = 0.0;
        int groupCount = 0;
        double maxRadius = 260.0;

        // Collect up to 10 closest docked neighbours so distant anchorage buoys do not pull the camera off-harbour.
        Span<int> neighSlots = stackalloc int[10];
        Span<double> neighDistSq = stackalloc double[10];
        int kept = 0;
        for (int s = 0; s < _vessels.Count; s++)
        {
            MaritimeVesselSim v = _vessels[s];
            if (v.State == SubmarineState.Sunk)
            {
                continue;
            }

            int mIdx = _vesselToMetaIndex[s];
            if (mIdx < 0 || !_maritimeActors[mIdx].IsDocked)
            {
                continue;
            }

            double dSq = (v.EastM - anchor.EastM) * (v.EastM - anchor.EastM)
                + (v.NorthM - anchor.NorthM) * (v.NorthM - anchor.NorthM);
            if (dSq > clusterRadiusSq)
            {
                continue;
            }

            int ins = kept < neighSlots.Length ? kept : neighSlots.Length - 1;
            if (kept == neighSlots.Length && dSq >= neighDistSq[ins])
            {
                continue;
            }

            while (ins > 0 && dSq < neighDistSq[ins - 1])
            {
                neighSlots[ins] = neighSlots[ins - 1];
                neighDistSq[ins] = neighDistSq[ins - 1];
                ins--;
            }

            neighSlots[ins] = s;
            neighDistSq[ins] = dSq;
            if (kept < neighSlots.Length)
            {
                kept++;
            }
        }

        for (int i = 0; i < kept; i++)
        {
            MaritimeVesselSim v = _vessels[neighSlots[i]];
            sumE += v.EastM;
            sumN += v.NorthM;
            groupCount++;
        }

        double centerE = groupCount > 0 ? sumE / groupCount : anchor.EastM;
        double centerN = groupCount > 0 ? sumN / groupCount : anchor.NorthM;
        for (int i = 0; i < kept; i++)
        {
            MaritimeVesselSim v = _vessels[neighSlots[i]];
            double d = Math.Sqrt((v.EastM - centerE) * (v.EastM - centerE) + (v.NorthM - centerN) * (v.NorthM - centerN));
            if (d > maxRadius)
            {
                maxRadius = d;
            }
        }

        maxRadius = Math.Clamp(maxRadius, 260.0, 900.0);
        double sweep = Math.Clamp(t / 18.0, 0.0, 1.0);
        double bearingRad = anchor.HeadingRad + 0.55 + sweep * 1.15;
        double dist = Math.Clamp(maxRadius * 1.55, 420.0, 820.0);
        double camAlt = Math.Clamp(maxRadius * 0.25, 65.0, 140.0);
        double lookZ = anchor.ElevationM + 9.0;

        if (_lwShowcaseLoggedVesselId != anchor.Id)
        {
            _lwShowcaseLoggedVesselId = anchor.Id;
            GD.Print($"[living-world-showcase] {_lwShowcaseScenario} tracking harbour anchor={anchor.Id} " +
                     $"spec={anchor.Spec.Id} dockedCluster={groupCount} spanR={maxRadius:F0}m E={centerE:F0} N={centerN:F0}");
        }

        double originE = _renderOrigin.East;
        double originN = _renderOrigin.North;
        GlobeRender? globe = _renderOrigin.Globe;
        GlobeGeodesy.Frame? globeAnchor = globe is { } g ? g.UnitAt(originE, originN).Basis : null;
        MaritimeVesselRenderer.ComputeLocalFrame(
            globe, centerE, centerN, lookZ, originE, originN, globeAnchor,
            out desiredLook, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis);
        Vector3 offsetDir = eastAxis * (float)Math.Sin(bearingRad) + northAxis * (float)Math.Cos(bearingRad);
        desiredPos = desiredLook + offsetDir * (float)dist + upAxis * (float)(camAlt - lookZ);
        lookUp = upAxis;
        return true;
    }

    /// <summary>
    /// Terrain detail follows the aircraft; a camera kilometres away would see the coarse mesh,
    /// which covers roads and rails.
    /// </summary>
    private void FocusTerrainOnShowcase(double east, double north)
    {
        _lwShowcaseHasTerrainFocus = true;
        _lwShowcaseTerrainFocusE = east;
        _lwShowcaseTerrainFocusN = north;
    }

    private bool TryComputeRealTrainShowcaseCamera(
        double t,
        bool wantParked,
        out Vector3 desiredPos,
        out Vector3 desiredLook,
        out Vector3 lookUp,
        out float fov)
    {
        desiredPos = Vector3.Zero;
        desiredLook = Vector3.Zero;
        lookUp = Vector3.Up;
        fov = 46.0f;

        if (_trains is null || _railGraph is null)
        {
            return false;
        }

        Vec3 focus = ResolveLivingWorldPlayerFocusLocal();
        SyncLivingWorldTrainBubble(focus.X, focus.Y, force: _trains.Count == 0);

        int consistIdx = _lwShowcaseTrackedTrainId != 0
            ? FindConsistIndexById(_lwShowcaseTrackedTrainId)
            : -1;
        if (consistIdx < 0)
        {
            consistIdx = FindBestTrainConsistIndex(focus.X, focus.Y, wantParked);
            if (consistIdx < 0)
            {
                return false;
            }

            _lwShowcaseTrackedTrainId = _trains.GetConsist(consistIdx).ConsistId;
            _lwShowcaseCamInit = false;
        }

        TrainConsist consist = _trains.GetConsist(consistIdx);
        double subTickFraction = GetLivingWorldSubTickFraction();
        int rearIdx = Math.Min(wantParked ? 1 : 2, consist.CarCount - 1);
        _trains.GetInterpolatedCarPose(consistIdx, 0, subTickFraction, out Vec3 locoPos, out double locoYaw, out _, out _);
        _trains.GetInterpolatedCarPose(consistIdx, rearIdx, subTickFraction, out Vec3 rearPos, out _, out _, out _);

        // Guarantee OSM steel rails + sleepers + ballast are rendered directly beneath the tracked train.
        double trackDx = locoPos.X - _lwShowcaseLastTrackRebuildE;
        double trackDy = locoPos.Y - _lwShowcaseLastTrackRebuildN;
        if (_railDamageVisual is not null && (!_lwShowcaseHasTrackRebuild || trackDx * trackDx + trackDy * trackDy > 2_000.0 * 2_000.0))
        {
            _lwShowcaseLastTrackRebuildE = locoPos.X;
            _lwShowcaseLastTrackRebuildN = locoPos.Y;
            _lwShowcaseHasTrackRebuild = true;
            _railDamageVisual.RebuildAroundFocus(locoPos.X, locoPos.Y, _railGraph, _heightmap, TrainTrackVisibleRadiusM);
        }

        double lookE = 0.60 * locoPos.X + 0.40 * rearPos.X;
        double lookN = 0.60 * locoPos.Y + 0.40 * rearPos.Y;
        double lookZ = 0.60 * locoPos.Z + 0.40 * rearPos.Z
            + RailDamageVisual.RailheadHeightM + (wantParked ? 2.4 : 2.8);
        FocusTerrainOnShowcase(lookE, lookN);

        double yaw = locoYaw;
        double fwdE = Math.Cos(yaw);
        double fwdN = Math.Sin(yaw);
        double rightE = Math.Sin(yaw);
        double rightN = -Math.Cos(yaw);

        bool isEnglandTrains = !wantParked && _lwShowcaseScenario == "england-trains";
        double sweep = Math.Clamp(t / 18.0, 0.0, 1.0);
        double angle = wantParked
            ? (0.68 + sweep * 0.72)
            : (isEnglandTrains ? (0.35 + sweep * 0.50) : (0.56 + sweep * 0.68));
        double dist = wantParked ? 46.0 : (isEnglandTrains ? 64.0 : 56.0);
        double heightAboveRail = wantParked ? 16.0 : (isEnglandTrains ? 36.0 : 18.0);

        double offE = fwdE * (Math.Cos(angle) * dist) + rightE * (Math.Sin(angle) * dist);
        double offN = fwdN * (Math.Cos(angle) * dist) + rightN * (Math.Sin(angle) * dist);
        double camE = lookE + offE;
        double camN = lookN + offN;
        double camGround = _ground.HeightAt(camE, camN);
        double camZ = Math.Max(camGround + 6.0, locoPos.Z + RailDamageVisual.RailheadHeightM + heightAboveRail);

        if (_lwShowcaseLoggedTrainId != consist.ConsistId)
        {
            _lwShowcaseLoggedTrainId = consist.ConsistId;
            _terrain?.SetFocus(new Vector3((float)lookE, 0.0f, (float)-lookN), immediatePatches: true);
            GD.Print($"[living-world-showcase] {_lwShowcaseScenario} tracking real train id={consist.ConsistId} " +
                     $"parked={consist.IsParked} cars={consist.CarCount} spd={consist.SpeedMs:F2}m/s " +
                     $"E={locoPos.X:F0} N={locoPos.Y:F0} Z={locoPos.Z:F1}m");
        }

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
        return true;
    }

    private int FindBestConvoyVesselSlot(double focusE, double focusN)
    {
        int bestSlot = -1;
        int bestCount = 0;
        double bestDistSq = double.PositiveInfinity;

        for (int s = 0; s < _vessels.Count; s++)
        {
            MaritimeVesselSim v = _vessels[s];
            if (v.State == SubmarineState.Sunk)
            {
                continue;
            }

            int mIdx = _vesselToMetaIndex[s];
            if (mIdx < 0 || _maritimeActors[mIdx].IsDocked || !_maritimeActors[mIdx].IsConvoy)
            {
                continue;
            }

            int laneIdx = _maritimeActors[mIdx].LaneIndex;
            int siblings = 0;
            for (int k = 0; k < _vessels.Count; k++)
            {
                if (_vessels[k].State == SubmarineState.Sunk)
                {
                    continue;
                }

                int km = _vesselToMetaIndex[k];
                if (km >= 0 && !_maritimeActors[km].IsDocked && _maritimeActors[km].LaneIndex == laneIdx)
                {
                    siblings++;
                }
            }

            double dSq = (v.EastM - focusE) * (v.EastM - focusE) + (v.NorthM - focusN) * (v.NorthM - focusN);
            if (siblings > bestCount || (siblings == bestCount && dSq < bestDistSq))
            {
                bestCount = siblings;
                bestDistSq = dSq;
                bestSlot = s;
            }
        }

        return bestSlot;
    }

    private int FindBestHarbourClusterSlot(double focusE, double focusN)
    {
        int bestSlot = -1;
        int bestNeighbors = -1;
        double bestDistSq = double.PositiveInfinity;
        const double radiusSq = 3_500.0 * 3_500.0;

        for (int s = 0; s < _vessels.Count; s++)
        {
            MaritimeVesselSim v = _vessels[s];
            if (v.State == SubmarineState.Sunk)
            {
                continue;
            }

            int mIdx = _vesselToMetaIndex[s];
            if (mIdx < 0 || !_maritimeActors[mIdx].IsDocked)
            {
                continue;
            }

            int neighbors = 0;
            for (int k = 0; k < _vessels.Count; k++)
            {
                MaritimeVesselSim o = _vessels[k];
                if (o.State == SubmarineState.Sunk)
                {
                    continue;
                }

                int km = _vesselToMetaIndex[k];
                if (km < 0 || !_maritimeActors[km].IsDocked)
                {
                    continue;
                }

                double ndSq = (o.EastM - v.EastM) * (o.EastM - v.EastM) + (o.NorthM - v.NorthM) * (o.NorthM - v.NorthM);
                if (ndSq <= radiusSq)
                {
                    neighbors++;
                }
            }

            double dSq = (v.EastM - focusE) * (v.EastM - focusE) + (v.NorthM - focusN) * (v.NorthM - focusN);
            if (neighbors > bestNeighbors || (neighbors == bestNeighbors && dSq < bestDistSq))
            {
                bestNeighbors = neighbors;
                bestDistSq = dSq;
                bestSlot = s;
            }
        }

        return bestSlot;
    }

    private int FindConsistIndexById(uint consistId)
    {
        if (_trains is null)
        {
            return -1;
        }

        for (int i = 0; i < _trains.Count; i++)
        {
            if (_trains.GetConsist(i).ConsistId == consistId)
            {
                return i;
            }
        }

        return -1;
    }

    private int FindBestTrainConsistIndex(double focusE, double focusN, bool wantParked)
    {
        if (_trains is null)
        {
            return -1;
        }

        bool preferOpenCorridor = !wantParked && _lwShowcaseScenario == "england-trains";
        int bestIdx = -1;
        int bestTier = -1;
        double bestYardDist = -1.0;
        double bestDistSq = double.PositiveInfinity;
        for (int i = 0; i < _trains.Count; i++)
        {
            TrainConsist c = _trains.GetConsist(i);
            if (c.IsParked != wantParked || c.HasDerailed || c.CarCount < 2)
            {
                continue;
            }

            if (!wantParked && (c.SpeedMs < 4.0 || c.CarCount < 3))
            {
                continue;
            }

            Vec3 p = c.Cars[0].WorldPosition;
            double dSq = (p.X - focusE) * (p.X - focusE) + (p.Y - focusN) * (p.Y - focusN);
            if (!preferOpenCorridor)
            {
                if (dSq < bestDistSq)
                {
                    bestDistSq = dSq;
                    bestIdx = i;
                }
                continue;
            }

            // For england-trains prefer long moving consists outside dense rail yards (> 600 m),
            // falling back to the consist farthest from any yard to avoid urban apartment occlusion.
            double minYardDist = ComputeNearestYardDistanceM(p.X, p.Y);
            bool clearOfYards = minYardDist > 600.0;
            bool longEnough = c.CarCount >= 7;
            int tier = (clearOfYards ? 2 : 0) + (longEnough ? 1 : 0);
            bool better = tier > bestTier
                || (tier == bestTier && (clearOfYards
                    ? dSq < bestDistSq
                    : (minYardDist > bestYardDist || (Math.Abs(minYardDist - bestYardDist) < 1e-6 && dSq < bestDistSq))));
            if (better)
            {
                bestTier = tier;
                bestYardDist = minYardDist;
                bestDistSq = dSq;
                bestIdx = i;
            }
        }

        return bestIdx;
    }

    private double ComputeNearestYardDistanceM(double eastM, double northM)
    {
        if (_railGraph is null || _railGraph.YardCount == 0)
        {
            return double.PositiveInfinity;
        }

        double bestDistSq = double.PositiveInfinity;
        ReadOnlySpan<IronSkies.FlightModel.World.RailYardRecord> yards = _railGraph.Yards;
        for (int i = 0; i < yards.Length; i++)
        {
            double de = yards[i].EastM - eastM;
            double dn = yards[i].NorthM - northM;
            double dSq = de * de + dn * dn;
            if (dSq < bestDistSq)
            {
                bestDistSq = dSq;
            }
        }

        return Math.Sqrt(bestDistSq);
    }
}
