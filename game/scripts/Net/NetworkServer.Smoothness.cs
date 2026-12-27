using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game.Net;

/// <summary>
/// ADR-0066 Pillar 1 dedicated-server smoothness helpers: shared AO-sized <see cref="GeodeticTerrain"/>
/// warm-up, async altitude-gated obstacle prewarm, zero-alloc server tick scratch buffers,
/// idle tick-EMA reset, and closed-loop hard-overload AI shedding.
/// </summary>
public sealed partial class NetworkServer
{
    private readonly List<long> _rejectedPeersScratch = new(16);
    private readonly List<long> _expiredPeersScratch = new(16);
    private readonly List<NetGlobeEntity> _globeEntitiesScratch = new(GlobeNetProtocol.MaxEntities);
    private readonly double[][] _humanEngineDmgScratchByCount =
    [
        Array.Empty<double>(),
        Array.Empty<double>(),
        new double[2],
        new double[3],
        new double[4],
    ];

    private GlobeNetworkGround? GetOrCreateSharedGlobeGround()
    {
        if (!IsGlobe)
        {
            return null;
        }

        _aiSharedGlobeGround ??= GlobeGroundFactory?.Invoke();
        return _aiSharedGlobeGround;
    }

    private void WarmSharedGlobeAoMidPages(OperationDefinition? op)
    {
        if (op is null || !IsGlobe)
        {
            return;
        }

        GlobeNetworkGround? shared = GetOrCreateSharedGlobeGround();
        if (shared is null)
        {
            return;
        }

        int warmed = shared.WarmAoMidBounds(
            op.AoBounds.MinLat, op.AoBounds.MaxLat,
            op.AoBounds.MinLon, op.AoBounds.MaxLon);
        GD.Print(FormattableString.Invariant(
            $"[globe-terrain] warmed op={op.Id} midPages={warmed} {shared.Terrain.Residency}"));
    }

    private void RefreshSharedGlobeAirfields(AirfieldPlacementSpec[] resolvedAirfields)
    {
        _aiSharedGlobeGround?.ReplaceAirfields(resolvedAirfields);
        foreach (ServerPlayer player in _players.Values)
        {
            if (player.GlobeGround is not null && !ReferenceEquals(player.GlobeGround, _aiSharedGlobeGround))
            {
                player.GlobeGround.ReplaceAirfields(resolvedAirfields);
            }
        }
    }

    private void QueueServerObstaclesAsync()
    {
        if (_structureObstacles is not { } obstacleField)
        {
            return;
        }

        obstacleField.DrainPrewarmed();
        foreach (ServerPlayer player in _players.Values)
        {
            if (player.Globe is { } globe && _globeEcefObstacles is { } ecefObstacles)
            {
                ecefObstacles.QueuePrewarmAtCallerAltitude(globe.PositionEcef, 1000.0, verticalMarginMeters: 40.0);
            }
            else
            {
                double lowestZ = player.Sim.State.Position.Z - 40.0;
                obstacleField.QueuePrewarm(
                    player.Sim.State.Position.X,
                    player.Sim.State.Position.Y,
                    1000.0,
                    lowestZ);
            }
        }
    }

    private double[] BorrowHumanEngineDamageScratch(int engineCount)
    {
        if (engineCount <= 1)
        {
            return Array.Empty<double>();
        }

        if (engineCount < _humanEngineDmgScratchByCount.Length)
        {
            double[] buf = _humanEngineDmgScratchByCount[engineCount];
            Array.Clear(buf);
            return buf;
        }

        return new double[engineCount];
    }

    private IReadOnlyList<NetGlobeEntity> CollectGlobeEntitiesZeroAlloc(Vec3 anchor)
    {
        _globeEntitiesScratch.Clear();
        double maxDistSq = RelevanceMeters * RelevanceMeters;
        foreach (ServerPlayer player in _players.Values)
        {
            StoreSystem stores = player.Sim.Stores;
            int count = stores.FallingCount;
            for (int i = 0; i < count && _globeEntitiesScratch.Count < GlobeNetProtocol.MaxEntities; i++)
            {
                Vec3 pos = stores.FallingPositionAt(i);
                if ((pos - anchor).LengthSquared <= maxDistSq)
                {
                    _globeEntitiesScratch.Add(new NetGlobeEntity(
                        NetGlobeEntityKind.Store, player.Id, pos, stores.FallingVelocityAt(i)));
                }
            }
        }

        AppendOnlineAiGlobeEntities(anchor, _globeEntitiesScratch);
        return _globeEntitiesScratch;
    }

    private void ResetIdleOnlineAiTickEma()
    {
        if (_onlineAiEmaTickMs > 0.0)
        {
            _onlineAiEmaTickMs = 0.0;
        }
    }

    /// <summary>
    /// Sheds excess online AI flights when no humans are connected (clearing even engaged CAP so
    /// idle sessions never hold stale aircraft) or when <see cref="_onlineAiEmaTickMs"/> exceeds
    /// <see cref="OnlineAiScaler.HardOverloadTickMs"/> (shedding farthest excess CAP and non-CAP
    /// flights down to <paramref name="budget"/> so <c>ServerTick</c> never sustains &gt; 33.33 ms).
    /// </summary>
    private void ShedOnlineAiOverBudget(in OnlineAiBudget budget, bool allowEngagedAndNonCap)
    {
        if (_onlineAiAircraft.Count == 0)
        {
            return;
        }

        if (budget.TotalCombatCap <= 0)
        {
            for (int i = _onlineAiAircraft.Count - 1; i >= 0; i--)
            {
                RemoveOnlineAiAt(i);
            }
            _onlineAiFlights.Clear();
            return;
        }

        if (!allowEngagedAndNonCap)
        {
            DespawnIdleCapOverBudget(budget.MaxCapFighters);
            return;
        }

        ShedRoleToLimit(OnlineAiRole.CapFighter, budget.MaxCapFighters);
        ShedRoleToLimit(OnlineAiRole.EscortFighter, budget.MaxEscortFighters);
        ShedRoleToLimit(OnlineAiRole.BomberRaid, budget.MaxBomberRaidAircraft);
        ShedRoleToLimit(OnlineAiRole.Recon, budget.MaxReconAircraft);
    }

    private void ShedRoleToLimit(OnlineAiRole role, int maxAllowed)
    {
        int activeCount = 0;
        for (int i = 0; i < _onlineAiAircraft.Count; i++)
        {
            OnlineAiAircraft ai = _onlineAiAircraft[i];
            if (!ai.Sim.Destroyed && ai.Role == role)
            {
                activeCount++;
            }
        }

        while (activeCount > maxAllowed)
        {
            int victimIndex = PickFarthestAiIndexForRole(role);
            if (victimIndex < 0)
            {
                break;
            }

            RemoveOnlineAiAt(victimIndex);
            activeCount--;
        }
    }

    private int PickFarthestAiIndexForRole(OnlineAiRole role)
    {
        int bestIdx = -1;
        double bestScore = -1.0;

        for (int i = 0; i < _onlineAiAircraft.Count; i++)
        {
            OnlineAiAircraft ai = _onlineAiAircraft[i];
            if (ai.Role != role)
            {
                continue;
            }

            // Prefer shedding non-human-engaged aircraft first, then farthest from any human.
            double minHumanDistSq = double.PositiveInfinity;
            Vec3 aiPos = AiPosition(ai);
            foreach (ServerPlayer human in _players.Values)
            {
                double dSq = (Position(human) - aiPos).LengthSquared;
                if (dSq < minHumanDistSq)
                {
                    minHumanDistSq = dSq;
                }
            }

            double distScore = double.IsPositiveInfinity(minHumanDistSq) ? 1e18 : minHumanDistSq;
            if (!ai.ActiveEnemyIsHuman)
            {
                distScore += 1e15;
            }

            if (distScore > bestScore)
            {
                bestScore = distScore;
                bestIdx = i;
            }
        }

        return bestIdx;
    }

    private static double ComputeServerAglMeters(
        Vec3 pos, IGroundSurface surface, GlobeFlight? globe)
    {
        if (globe is not null)
        {
            return System.Math.Max(0.0, globe.HeightAboveGround);
        }

        double groundH = surface is IAltitudeAwareGroundSurface altitudeAware
            ? altitudeAware.HeightAtForAltitude(pos.X, pos.Y, pos.Z)
            : surface.HeightAt(pos.X, pos.Y);
        return System.Math.Max(0.0, pos.Z - groundH);
    }
}
