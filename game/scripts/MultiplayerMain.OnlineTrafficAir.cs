using System;
using System.Collections.Generic;
using System.Diagnostics;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Real pooled <see cref="AircraftVisual"/> renderer for online ambient <see cref="TrafficDomain.Air"/>
/// proxies (replacing placeholder box MultiMeshes) with async preloading, per-frame staged building
/// inside <see cref="StreamBudget"/>, spinning propellers, retracted gear, and ADR-0024 distant
/// <see cref="AircraftVisibilityFx"/> submission.
/// </summary>
public sealed partial class MultiplayerMain : Node3D
{
    private const int MaxOnlineAirVisualSlots = 24;
    private const double OnlineAirVisualPromoteRadiusM = 38_000.0;
    private const double OnlineAirVisualDemoteRadiusM = 42_000.0;
    private const double OnlineAirCruiseRpm = 2100.0;

    private sealed class OnlineAirVisualSlot
    {
        public bool Active;
        public uint ActorId32;
        public string AircraftId = string.Empty;
        public TrafficFaction Faction;
        public AircraftVisual? Visual;
        public AircraftVisual? PendingVisual;
        public int PendingBuildStage;
    }

    private readonly OnlineAirVisualSlot[] _mpOnlineAirVisualSlots = new OnlineAirVisualSlot[MaxOnlineAirVisualSlots];
    private readonly Dictionary<uint, int> _mpOnlineAirSlotByActor = new(MaxOnlineAirVisualSlots);
    private readonly Dictionary<string, Stack<AircraftVisual>> _mpOnlineAirVisualPool = new(StringComparer.Ordinal);
    private readonly HashSet<string> _mpOnlineAirPreloadRequested = new(StringComparer.Ordinal);
    private readonly int[] _mpOnlineAirCandPoolSlots = new int[MaxOnlineAirProxies];
    private readonly double[] _mpOnlineAirCandDistSq = new double[MaxOnlineAirProxies];
    private bool _mpOnlineAirSlotsInit;
    private int _mpOnlineAirActiveVisualSlots;

    private void EnsureOnlineAirVisualSlotsInitialized()
    {
        if (_mpOnlineAirSlotsInit) return;
        _mpOnlineAirSlotsInit = true;
        for (int i = 0; i < _mpOnlineAirVisualSlots.Length; i++)
        {
            _mpOnlineAirVisualSlots[i] = new OnlineAirVisualSlot();
        }
    }

    private static (string AircraftId, double WingSpanM, double FuselageLengthM) ResolveOnlineAirSpec(
        TrafficFaction faction, uint archetypeId)
    {
        if (AirTrafficPlanner.TryGetArchetype(archetypeId, out AirTrafficArchetype arch))
        {
            return (arch.AircraftId, arch.WingSpanM, arch.FuselageLengthM);
        }

        return faction switch
        {
            TrafficFaction.Axis => ("ju52-3m", 29.2, 18.9),
            TrafficFaction.Soviet => ("il4", 21.44, 14.85),
            _ => ("c47", 29.1, 19.6),
        };
    }

    private static Color FallbackTintForAirFaction(TrafficFaction faction) => faction switch
    {
        TrafficFaction.Axis => new Color(0.42f, 0.44f, 0.42f),
        TrafficFaction.Soviet => new Color(0.24f, 0.34f, 0.22f),
        _ => new Color(0.24f, 0.29f, 0.20f),
    };

    private void AttachOnlineAirVisual(OnlineAirVisualSlot slot, AircraftVisual visual)
    {
        visual.SetContrailsEnabled(!_noContrails);
        visual.Visible = false;
        if (visual.GetParent() is null)
        {
            AddChild(visual);
        }
        slot.Visual = visual;
    }

    private void ReleaseOnlineAirVisualToPool(string aircraftId, AircraftVisual? visual)
    {
        if (visual is null || string.IsNullOrEmpty(aircraftId)) return;
        visual.Visible = false;
        if (!_mpOnlineAirVisualPool.TryGetValue(aircraftId, out Stack<AircraftVisual>? stack))
        {
            stack = new Stack<AircraftVisual>(4);
            _mpOnlineAirVisualPool[aircraftId] = stack;
        }
        stack.Push(visual);
    }

    private void ReleaseOnlineAirVisualSlot(int slotIndex)
    {
        OnlineAirVisualSlot slot = _mpOnlineAirVisualSlots[slotIndex];
        if (!slot.Active) return;

        _mpOnlineAirSlotByActor.Remove(slot.ActorId32);
        if (slot.PendingVisual is { } pending && GodotObject.IsInstanceValid(pending))
        {
            pending.Free();
        }
        slot.PendingVisual = null;
        slot.PendingBuildStage = 0;

        if (slot.Visual is { } visual)
        {
            ReleaseOnlineAirVisualToPool(slot.AircraftId, visual);
            slot.Visual = null;
        }

        slot.Active = false;
        slot.ActorId32 = 0u;
        slot.AircraftId = string.Empty;
        if (_mpOnlineAirActiveVisualSlots > 0) _mpOnlineAirActiveVisualSlots--;
    }

    private void ReleaseOnlineAirVisualForActor(uint actorId32)
    {
        if (_mpOnlineAirSlotByActor.TryGetValue(actorId32, out int slotIndex))
        {
            ReleaseOnlineAirVisualSlot(slotIndex);
        }
    }

    private void ResetOnlineTrafficAirVisuals()
    {
        if (!_mpOnlineAirSlotsInit) return;
        for (int i = 0; i < _mpOnlineAirVisualSlots.Length; i++)
        {
            if (_mpOnlineAirVisualSlots[i].Active)
            {
                ReleaseOnlineAirVisualSlot(i);
            }
        }
    }

    private void DisposeOnlineTrafficAirVisualsOnExit()
    {
        if (!_mpOnlineAirSlotsInit) return;
        for (int i = 0; i < _mpOnlineAirVisualSlots.Length; i++)
        {
            OnlineAirVisualSlot slot = _mpOnlineAirVisualSlots[i];
            if (slot.PendingVisual is { } pending && GodotObject.IsInstanceValid(pending))
            {
                pending.Free();
                slot.PendingVisual = null;
            }
        }
    }

    /// <summary>
    /// Adopts a finished async-preloaded <see cref="AircraftVisual"/> from <see cref="ProcessWarmQueue"/>
    /// when no remote combat player claimed it, assigning it to a waiting online air traffic slot or
    /// pooling it for immediate reuse.
    /// </summary>
    private bool TryAdoptPreloadedOnlineAirVisual(string aircraftId, AircraftVisual built)
    {
        if (_headlessClient || string.IsNullOrEmpty(aircraftId)) return false;
        EnsureOnlineAirVisualSlotsInitialized();

        for (int i = 0; i < _mpOnlineAirVisualSlots.Length; i++)
        {
            OnlineAirVisualSlot slot = _mpOnlineAirVisualSlots[i];
            if (slot.Active && slot.Visual is null && slot.PendingVisual is null
                && string.Equals(slot.AircraftId, aircraftId, StringComparison.Ordinal))
            {
                AttachOnlineAirVisual(slot, built);
                return true;
            }
        }

        if (_mpOnlineAirPreloadRequested.Contains(aircraftId))
        {
            built.SetContrailsEnabled(!_noContrails);
            built.Visible = false;
            if (built.GetParent() is null)
            {
                AddChild(built);
            }
            ReleaseOnlineAirVisualToPool(aircraftId, built);
            return true;
        }

        return false;
    }

    private int FindFreeOnlineAirVisualSlot()
    {
        for (int i = 0; i < _mpOnlineAirVisualSlots.Length; i++)
        {
            if (!_mpOnlineAirVisualSlots[i].Active) return i;
        }
        return -1;
    }

    private void PromoteOnlineAirProxyToVisualSlot(in OnlineTrafficProxy p, int slotIndex)
    {
        (string aircraftId, _, _) = ResolveOnlineAirSpec(p.Faction, p.ArchetypeId);
        OnlineAirVisualSlot slot = _mpOnlineAirVisualSlots[slotIndex];
        slot.Active = true;
        slot.ActorId32 = p.ActorId32;
        slot.AircraftId = aircraftId;
        slot.Faction = p.Faction;
        slot.Visual = null;
        slot.PendingVisual = null;
        slot.PendingBuildStage = 0;
        _mpOnlineAirSlotByActor[p.ActorId32] = slotIndex;
        _mpOnlineAirActiveVisualSlots++;

        if (_mpOnlineAirVisualPool.TryGetValue(aircraftId, out Stack<AircraftVisual>? stack) && stack.Count > 0)
        {
            AttachOnlineAirVisual(slot, stack.Pop());
            return;
        }

        if (!AircraftVisual.IsWarmed(aircraftId))
        {
            if (DisplayServer.GetName() == "headless")
            {
                AircraftVisual.Warm(aircraftId);
            }
            else if (_mpOnlineAirPreloadRequested.Add(aircraftId))
            {
                AircraftVisual.RequestAsyncPreload(aircraftId);
            }
        }
    }

    private void StepOnlineTrafficAirVisualBuilds()
    {
        if (!_mpOnlineAirSlotsInit || _mpOnlineAirActiveVisualSlots == 0) return;

        // Continue any in-progress staged build (one stage per frame inside StreamBudget).
        for (int i = 0; i < _mpOnlineAirVisualSlots.Length; i++)
        {
            OnlineAirVisualSlot slot = _mpOnlineAirVisualSlots[i];
            if (!slot.Active || slot.PendingVisual is not { } pending) continue;

            long start = Stopwatch.GetTimestamp();
            int stageIndex = slot.PendingBuildStage;
            bool done = pending.StepStagedBuild(slot.PendingBuildStage++);
            double spent = Stopwatch.GetElapsedTime(start).TotalMilliseconds;
            if (stageIndex < 5)
            {
                StreamBudget.Consume(spent);
                PerfTrace.AddAircraftMerge(spent);
            }

            if (done)
            {
                slot.PendingVisual = null;
                slot.PendingBuildStage = 0;
                AttachOnlineAirVisual(slot, pending);
            }
            return;
        }

        // Start a staged build for the next waiting online air slot whose type is warmed.
        for (int i = 0; i < _mpOnlineAirVisualSlots.Length; i++)
        {
            OnlineAirVisualSlot slot = _mpOnlineAirVisualSlots[i];
            if (!slot.Active || slot.Visual is not null || slot.PendingVisual is not null) continue;
            if (!AircraftVisual.IsWarmed(slot.AircraftId)) continue;

            long start = Stopwatch.GetTimestamp();
            var visual = new AircraftVisual();
            bool needsStages = visual.BeginStagedBuild(slot.AircraftId, FallbackTintForAirFaction(slot.Faction));
            double spent = Stopwatch.GetElapsedTime(start).TotalMilliseconds;
            StreamBudget.Consume(spent);
            PerfTrace.AddAircraftMerge(spent);
            if (needsStages)
            {
                slot.PendingVisual = visual;
                slot.PendingBuildStage = 0;
            }
            else
            {
                AttachOnlineAirVisual(slot, visual);
            }
            return;
        }
    }

    private void SyncOnlineTrafficAirVisuals(double camE, double camN, double dt)
    {
        EnsureOnlineAirVisualSlotsInitialized();

        // 1. Demote despawned, killed, or out-of-range air traffic slots back to pool.
        double demoteRSq = OnlineAirVisualDemoteRadiusM * OnlineAirVisualDemoteRadiusM;
        for (int i = 0; i < _mpOnlineAirVisualSlots.Length; i++)
        {
            OnlineAirVisualSlot slot = _mpOnlineAirVisualSlots[i];
            if (!slot.Active) continue;

            if (!_onlineTrafficSlotById32.TryGetValue(slot.ActorId32, out int poolIdx)
                || !_onlineTrafficPool[poolIdx].Active
                || _onlineTrafficPool[poolIdx].Dead
                || _onlineTrafficPool[poolIdx].Domain != TrafficDomain.Air)
            {
                ReleaseOnlineAirVisualSlot(i);
                continue;
            }

            ref readonly OnlineTrafficProxy p = ref _onlineTrafficPool[poolIdx];
            double dx = p.EastM - camE;
            double dy = p.NorthM - camN;
            if (dx * dx + dy * dy > demoteRSq)
            {
                ReleaseOnlineAirVisualSlot(i);
            }
        }

        // 2. Promote closest unpromoted air proxies within promote radius into free slots.
        if (_mpOnlineAirActiveVisualSlots < MaxOnlineAirVisualSlots && _onlineTrafficAirCount > _mpOnlineAirActiveVisualSlots)
        {
            double promoteRSq = OnlineAirVisualPromoteRadiusM * OnlineAirVisualPromoteRadiusM;
            int candCount = 0;
            for (int i = 0; i < _onlineTrafficActiveCount && candCount < MaxOnlineAirProxies; i++)
            {
                int poolSlot = _onlineTrafficActiveSlots[i];
                ref readonly OnlineTrafficProxy p = ref _onlineTrafficPool[poolSlot];
                if (!p.Active || p.Dead || p.Domain != TrafficDomain.Air) continue;
                if (_mpOnlineAirSlotByActor.ContainsKey(p.ActorId32)) continue;

                double dx = p.EastM - camE;
                double dy = p.NorthM - camN;
                double dSq = dx * dx + dy * dy;
                if (dSq > promoteRSq) continue;

                // Insertion sort by ascending distance squared (0 B alloc).
                int pos = candCount;
                while (pos > 0 && _mpOnlineAirCandDistSq[pos - 1] > dSq)
                {
                    _mpOnlineAirCandDistSq[pos] = _mpOnlineAirCandDistSq[pos - 1];
                    _mpOnlineAirCandPoolSlots[pos] = _mpOnlineAirCandPoolSlots[pos - 1];
                    pos--;
                }
                _mpOnlineAirCandDistSq[pos] = dSq;
                _mpOnlineAirCandPoolSlots[pos] = poolSlot;
                candCount++;
            }

            for (int c = 0; c < candCount && _mpOnlineAirActiveVisualSlots < MaxOnlineAirVisualSlots; c++)
            {
                int freeSlot = FindFreeOnlineAirVisualSlot();
                if (freeSlot < 0) break;
                PromoteOnlineAirProxyToVisualSlot(in _onlineTrafficPool[_mpOnlineAirCandPoolSlots[c]], freeSlot);
            }
        }

        // 3. Advance at most one staged build per frame without stalling.
        StepOnlineTrafficAirVisualBuilds();

        // 4. Update transforms, spinning propellers, and retracted gear on active visuals.
        for (int i = 0; i < _mpOnlineAirVisualSlots.Length; i++)
        {
            OnlineAirVisualSlot slot = _mpOnlineAirVisualSlots[i];
            if (!slot.Active || slot.Visual is not { } visual) continue;
            if (!_onlineTrafficSlotById32.TryGetValue(slot.ActorId32, out int poolIdx)) continue;

            ref readonly OnlineTrafficProxy p = ref _onlineTrafficPool[poolIdx];
            var enuPos = new Vec3(p.EastM, p.NorthM, p.AltitudeM);
            Quat q = Quat.FromHeading(p.VisualHeadingRad);
            visual.GlobalTransform = SimBridge.ToGodot(q, enuPos, _renderOrigin);
            visual.UpdateExternal(p.Dead ? 0.0 : OnlineAirCruiseRpm, flapPosition: 0.0, gearPosition: 0.0, dt);
            visual.Visible = !p.Dead;
        }
    }

    /// <summary>
    /// Submits all active online ambient air traffic proxies into <see cref="_aircraftVisibility"/>
    /// (ADR-0024 silhouettes, canopy sun glints, and low-AGL shadows) for both promoted 3D models
    /// and distant proxies beyond the 3D slot cap.
    /// </summary>
    private void SubmitOnlineTrafficAirVisibilityFx()
    {
        if (_headlessClient || _aircraftVisibility is null || _onlineTrafficAirCount <= 0) return;

        for (int i = 0; i < _onlineTrafficActiveCount; i++)
        {
            ref readonly OnlineTrafficProxy p = ref _onlineTrafficPool[_onlineTrafficActiveSlots[i]];
            if (!p.Active || p.Dead || p.Domain != TrafficDomain.Air) continue;

            (string aircraftId, double wingSpanM, double fuselageLengthM) =
                ResolveOnlineAirSpec(p.Faction, p.ArchetypeId);
            var enuPos = new Vec3(p.EastM, p.NorthM, p.AltitudeM);

            AircraftVisual? visual = null;
            Transform3D xform;
            if (_mpOnlineAirSlotByActor.TryGetValue(p.ActorId32, out int slotIdx)
                && _mpOnlineAirVisualSlots[slotIdx].Visual is { Visible: true } promoted)
            {
                visual = promoted;
                xform = promoted.GlobalTransform;
            }
            else
            {
                xform = SimBridge.ToGodot(Quat.FromHeading(p.VisualHeadingRad), enuPos, _renderOrigin);
            }

            _aircraftVisibility.SubmitAircraft(
                aircraftId,
                wingSpanM,
                fuselageLengthM,
                xform,
                enuPos,
                _ground,
                _renderOrigin,
                isLocalPlayer: false,
                cockpitView: false,
                visual);
        }
    }
}
