using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game.Net;

/// <summary>
/// Dedicated-server logistics, transport sorties (C-47 / Ju 52/3m resupply &amp; paratroop capture),
/// packet 53 (<see cref="OnlineLogisticsNetProtocol.TypeLogisticsState"/>) broadcast, and
/// crash-safe dynamic campaign persistence (<see cref="OnlineCampaignStore"/>) for ADR-0063 Phase 3
/// (Spec 0129). Steady-state ticking allocates zero bytes and never blocks on disk I/O.
/// </summary>
public sealed partial class NetworkServer
{
    private const double CampaignCheckpointIntervalSeconds = 60.0;
    private const double AirfieldDirectBombRadiusMeters = 1200.0;
    private const double BridgeCollapseMatchRadiusMeters = 2000.0;
    private const double SeaLevelAirDensityKgM3 = 1.225;
    private const double FastTestParatroopDescentSeconds = 2.0;

    private OnlineLogisticsModel? _onlineLogistics;
    private OnlineTransportModel? _onlineTransport;
    private OnlineCampaignStore? _onlineCampaignStore;
    private readonly ParatroopTouchdownEvent[] _paratroopTouchdownScratch =
        new ParatroopTouchdownEvent[OnlineTransportModel.MaxTouchdownEvents];
    private readonly Dictionary<ulong, ulong> _reportedBridgeSpanMasks = new();

    private double _onlineCampaignCheckpointAccum;
    private bool _onlineLogisticsForceBriefing;
    private bool _campaignTreeExitingWired;
    private int _campaignStoreDisposed;
    private volatile bool _campaignSigTermRequested;
    private PosixSignalRegistration? _campaignSigTermReg;

    // Optional headless E2E test scenario state (--online-test-campaign-scenario, default OFF).
    private bool _onlineTestCampaignActive, _onlineTestResupplyDone, _onlineTestParatroopsDropped;
    private bool _onlineTestParatroopCaptured, _onlineTestCycleAdvanced;
    private double _onlineTestCycleDelayRemaining;

    private bool IsOnlineLogisticsDirty => _onlineLogistics is { LogisticsDirty: true };
    private void ClearOnlineLogisticsDirty() => _onlineLogistics?.ClearDirtyFlag();

    private double ConfiguredParatroopDescentSeconds() =>
        (OnlineOpsConfig?.FastTestTimers ?? false) || (OnlineOpsConfig?.TestCampaignScenario ?? false)
            ? FastTestParatroopDescentSeconds
            : OnlineTransportModel.DefaultChuteDescentSeconds;

    private void InitOnlineLogistics()
    {
        if (_onlineDirector is null) return;

        FlushAndDisposeOnlineCampaignStore(captureFinalSnapshot: false);
        _reportedBridgeSpanMasks.Clear();
        _onlineCampaignCheckpointAccum = 0.0;
        _onlineLogisticsForceBriefing = false;
        _onlineTestCampaignActive = _onlineTestResupplyDone = _onlineTestParatroopsDropped = false;
        _onlineTestParatroopCaptured = _onlineTestCycleAdvanced = false;
        _onlineTestCycleDelayRemaining = 0.0;

        OnlineCampaignMode mode = OnlineOpsConfig?.CampaignMode ?? OnlineCampaignMode.Rotating;
        _onlineDirector.CampaignMode = mode;
        _onlineLogistics = new OnlineLogisticsModel(_onlineDirector.Operation, _onlineDirector.SpawnSlots);
        _onlineTransport = new OnlineTransportModel(chuteDescentSeconds: ConfiguredParatroopDescentSeconds());

        bool restored = false;
        string dbLabel = "none";
        if (mode == OnlineCampaignMode.Dynamic)
        {
            string dbPath = ResolveCampaignDbPath();
            dbLabel = dbPath;
            try
            {
                Volatile.Write(ref _campaignStoreDisposed, 0);
                _campaignSigTermRequested = false;
                _onlineCampaignStore = new OnlineCampaignStore(dbPath, startBackgroundWriter: true);
                WireCampaignShutdownHooks();

                if (_onlineCampaignStore.TryLoad(out OnlineCampaignSnapshot? snap, out OnlineCampaignLoadReport report)
                    && snap is not null)
                {
                    if (OnlineCampaignStore.ApplySnapshot(snap, _onlineDirector, _onlineLogistics))
                    {
                        restored = true;
                        SyncServerClockAndWeatherFromDirector();
                        GD.Print(FormattableString.Invariant(
                            $"[online-campaign] restored-meta schema={report.SchemaVersionRead} walFrames={report.WalFramesApplied} recoveredCorrupt={report.RecoveredFromCorruptWal} migrated={report.Migrated}"));
                    }
                    else
                    {
                        GD.PushWarning(
                            $"[online-campaign] Persisted DB '{dbPath}' is for operation '{snap.Meta.OperationId}', " +
                            $"not '{_onlineDirector.Operation.Id}'; starting fresh dynamic campaign.");
                    }
                }
            }
            catch (Exception ex)
            {
                GD.PushError($"[online-campaign] Failed to open campaign store '{dbPath}': {ex.Message}");
                _onlineCampaignStore = null;
            }
        }

        string modeLabel = mode == OnlineCampaignMode.Dynamic ? "dynamic" : "rotating";
        GD.Print(FormattableString.Invariant(
            $"[online-campaign] mode={modeLabel} db={dbLabel} restored={(restored ? "true" : "false")} cycle={_onlineDirector.CycleNumber} date={_onlineDirector.CurrentMissionDate.ToIsoString()} sectors={_onlineDirector.Sectors.Length} airfields={_onlineLogistics.Airfields.Length} links={_onlineLogistics.Links.Length}"));

        if (restored) LogCampaignStateSummary("restored-state");
        else if (_onlineCampaignStore is not null) RequestCampaignCheckpoint("init");

        if (OnlineOpsConfig?.TestCampaignScenario == true && !restored) InitOnlineTestCampaignScenario();
    }

    private void ResetOnlineLogisticsForRotation()
    {
        if (_onlineDirector is null) return;
        _reportedBridgeSpanMasks.Clear();
        _onlineLogisticsForceBriefing = false;
        _onlineLogistics = new OnlineLogisticsModel(_onlineDirector.Operation, _onlineDirector.SpawnSlots);
        _onlineTransport = new OnlineTransportModel(chuteDescentSeconds: ConfiguredParatroopDescentSeconds());
    }

    private string ResolveCampaignDbPath() =>
        !string.IsNullOrWhiteSpace(OnlineOpsConfig?.CampaignDbPath)
            ? Path.GetFullPath(OnlineOpsConfig.CampaignDbPath.Trim())
            : Path.GetFullPath(ProjectSettings.GlobalizePath("user://campaign.db"));

    private void SyncServerClockAndWeatherFromDirector()
    {
        if (_onlineDirector is null) return;
        OperationDefinition op = _onlineDirector.Operation;
        _weather = ResolveOperationWeather(op, out _weatherSeed, _onlineDirector.CurrentWeatherSeed);
        _timeOfDayUtcHours = op.UtcStartHour;
        _dayOfYear = _onlineDirector.CurrentMissionDate.DayOfYear;
        _missionDatePacked = _onlineDirector.CurrentMissionDate.Packed;
    }

    private void WireCampaignShutdownHooks()
    {
        if (!_campaignTreeExitingWired)
        {
            _campaignTreeExitingWired = true;
            TreeExiting += OnOnlineCampaignTreeExiting;
        }

        AppDomain.CurrentDomain.ProcessExit -= OnOnlineCampaignProcessExit;
        AppDomain.CurrentDomain.ProcessExit += OnOnlineCampaignProcessExit;

        if (!OperatingSystem.IsWindows() && _campaignSigTermReg is null)
        {
            try { _campaignSigTermReg = PosixSignalRegistration.Create(PosixSignal.SIGTERM, OnOnlineCampaignSigTerm); }
            catch { /* Sandbox/platform may disallow POSIX signal hooks; TreeExiting + ProcessExit still flush. */ }
        }
    }

    private void OnOnlineCampaignTreeExiting() => FlushAndDisposeOnlineCampaignStore(captureFinalSnapshot: true);
    private void OnOnlineCampaignProcessExit(object? sender, EventArgs e) =>
        FlushAndDisposeOnlineCampaignStore(captureFinalSnapshot: false);

    private void OnOnlineCampaignSigTerm(PosixSignalContext ctx)
    {
        if (!_campaignSigTermRequested
            && _onlineCampaignStore is not null
            && Volatile.Read(ref _campaignStoreDisposed) == 0)
        {
            ctx.Cancel = true;
            _campaignSigTermRequested = true;
        }
    }

    private void FlushAndDisposeOnlineCampaignStore(bool captureFinalSnapshot)
    {
        if (Interlocked.Exchange(ref _campaignStoreDisposed, 1) != 0) return;

        AppDomain.CurrentDomain.ProcessExit -= OnOnlineCampaignProcessExit;
        try { _campaignSigTermReg?.Dispose(); } catch { /* ignore during shutdown */ }
        _campaignSigTermReg = null;

        OnlineCampaignStore? store = _onlineCampaignStore;
        _onlineCampaignStore = null;
        if (store is null) return;

        try
        {
            if (captureFinalSnapshot && _onlineDirector is not null && _onlineLogistics is not null)
                store.EnqueueCheckpoint(OnlineCampaignStore.CaptureSnapshot(_onlineDirector, _onlineLogistics));

            store.FlushAndDispose();
            if (captureFinalSnapshot && _onlineDirector is not null && _onlineLogistics is not null)
            {
                GD.Print(FormattableString.Invariant(
                    $"[online-campaign] flushed db={store.DbPath} cycle={_onlineDirector.CycleNumber} date={_onlineDirector.CurrentMissionDate.ToIsoString()}"));
                LogCampaignStateSummary("saved-state");
            }
        }
        catch (Exception ex)
        {
            GD.PushError($"[online-campaign] Failed to flush campaign store '{store.DbPath}': {ex.Message}");
        }
    }

    private void RequestCampaignCheckpoint(string reason)
    {
        if (_onlineCampaignStore is null || _onlineDirector is null || _onlineLogistics is null) return;
        if (Volatile.Read(ref _campaignStoreDisposed) != 0) return;

        try
        {
            _onlineCampaignStore.EnqueueCheckpoint(OnlineCampaignStore.CaptureSnapshot(_onlineDirector, _onlineLogistics));
            _onlineCampaignCheckpointAccum = 0.0;
        }
        catch (Exception ex)
        {
            GD.PushWarning($"[online-campaign] checkpoint ({reason}) skipped: {ex.Message}");
        }
    }

    private void TickOnlineLogistics(double delta)
    {
        if (_campaignSigTermRequested)
        {
            _campaignSigTermRequested = false;
            FlushAndDisposeOnlineCampaignStore(captureFinalSnapshot: true);
            FlushAndDisposeOnlineLogbook(captureFinalSnapshot: true);
            GetTree()?.Quit(0);
            return;
        }

        if (_onlineDirector is null || _onlineLogistics is null || _onlineTransport is null) return;
        if (!ShouldAdvanceOnlineOperationClock()) return;

        _onlineLogistics.Tick(delta, _onlineDirector.Planeset, _onlineDirector);
        PollHumanParatroopReleases();

        _onlineTransport.Tick(delta, _onlineDirector, _onlineLogistics);
        int drained = _onlineTransport.DrainTouchdownEvents(_paratroopTouchdownScratch);
        for (int i = 0; i < drained; i++)
        {
            ref readonly ParatroopTouchdownEvent evt = ref _paratroopTouchdownScratch[i];
            if (evt.SectorFlipped)
            {
                GD.Print(FormattableString.Invariant(
                    $"[online-logistics] paratroop-capture sector={evt.SectorId} newOwner={evt.CoalitionId} capturedAirfields={evt.FlippedAirfieldCount} progress={evt.NewCaptureProgress:F1}"));
                if (evt.PeerId != 0) RecordOnlineLogbookSectorCapture(evt.PeerId);
                _onlineLogisticsForceBriefing = true;
                RequestCampaignCheckpoint("paratroop-capture");
                if (_onlineTestCampaignActive && string.Equals(evt.SectorId, "caen-sector", StringComparison.OrdinalIgnoreCase))
                {
                    _onlineTestParatroopCaptured = true;
                    _onlineTestCycleDelayRemaining = 1.0;
                }
            }
            else
            {
                GD.Print(FormattableString.Invariant(
                    $"[online-logistics] paratroop-touchdown sector={evt.SectorId} coalition={evt.CoalitionId} progress={evt.NewCaptureProgress:F1}"));
                RequestCampaignCheckpoint("paratroop-touchdown");
            }
        }

        if (_onlineCampaignStore is not null)
        {
            _onlineCampaignCheckpointAccum += delta;
            if (_onlineCampaignCheckpointAccum >= CampaignCheckpointIntervalSeconds)
                RequestCampaignCheckpoint("periodic-60s");
        }

        if (_onlineTestCampaignActive) StepOnlineTestCampaignScenario(delta);
    }

    private bool TryCheckLogisticsSpawnPadClosure(
        long peerId, OnlineSortieRequestPacket request, out SortieRejectReason rejectReason)
    {
        rejectReason = SortieRejectReason.None;
        if (_onlineDirector is null || _onlineLogistics is null) return false;
        if (request.SpawnKind is not (SpawnKind.ApronPad or SpawnKind.RunwayThreshold)) return false;

        int afIdx = _onlineDirector.Operation.FindAirfieldIndex(request.AirfieldId);
        if (afIdx < 0) return false;

        int peerCol = _onlineDirector.Planeset.GetPeerCoalitionIndex(peerId);
        if (peerCol < 0 && !string.IsNullOrWhiteSpace(request.Coalition))
            peerCol = _onlineDirector.Operation.FindCoalitionIndex(request.Coalition);

        // Let CoalitionPlaneset.ValidateSortie return WrongCoalition / CoalitionNotSelected first.
        if (peerCol < 0 || _onlineDirector.Planeset.GetAirfieldCoalitionIndex(afIdx) != peerCol) return false;

        ref readonly AirfieldLogisticsState af = ref _onlineLogistics.Airfields[afIdx];
        if (af.ClosedPadCount <= 0) return false;

        if (af.ClosedPadCount >= af.TotalPadCount && af.TotalPadCount > 0)
        {
            rejectReason = SortieRejectReason.AirfieldClosed;
            return true;
        }

        if (request.SpawnKind == SpawnKind.ApronPad && af.ClosedPadCount > 0)
        {
            int openPads = af.TotalPadCount - af.ClosedPadCount;
            int occupiedPads = af.TotalPadCount - _onlineDirector.SpawnSlots.CountFreeSlots(afIdx, SpawnKind.ApronPad);
            if (occupiedPads >= openPads)
            {
                rejectReason = SortieRejectReason.NoSpawnSlotAvailable;
                return true;
            }
        }

        return false;
    }

    private void TryCompleteOnlineAirfieldResupply(
        long peerId, ServerPlayer player, string landingAirfieldId, bool verifiedFriendlyRtb)
    {
        if (_onlineDirector is null || _onlineLogistics is null || _onlineTransport is null) return;
        if (!_onlineLobbyPeers.TryGetValue(peerId, out OnlineLobbyPeer? lobby)) return;
        if (!OnlineTransportModel.IsTransportAircraft(lobby.ActiveAircraftId)
            || !OnlineTransportModel.IsCargoLoadout(lobby.ActiveLoadoutName)) return;

        // Require the cargo crates to still be aboard on landing (not jettisoned mid-flight).
        bool cargoIntact = player.Sim.Stores.HasCargoStores;
        string coalition = _onlineDirector.Planeset.GetPeerCoalitionId(peerId);
        if (_onlineTransport.TryCompleteAirfieldResupply(
                coalition, landingAirfieldId, lobby.ActiveAircraftId, lobby.ActiveLoadoutName,
                verifiedFriendlyRtb && cargoIntact, _onlineLogistics, _onlineDirector.Planeset, _onlineDirector,
                out AirfieldResupplyResult res, peerId: peerId))
        {
            _onlineLogisticsForceBriefing = true;
            RecordOnlineLogbookSupplyDelivery(peerId, lobby.ActiveAircraftId, TransportResupplySupplyKg);
            GD.Print(FormattableString.Invariant(
                $"[online-logistics] resupply peer={peerId} coalition={coalition} airfield={res.AirfieldId} aircraft={lobby.ActiveAircraftId} readiness={res.ReadinessAfter:F1} padsReopened={res.PadsReopened} stockReplenished={res.ScarcePlanesReplenished}"));
            RequestCampaignCheckpoint("resupply");
            if (_onlineTestCampaignActive) _onlineTestResupplyDone = true;
        }
    }

    private void PollHumanParatroopReleases()
    {
        if (_onlineDirector is null || _onlineLogistics is null || _onlineTransport is null || _players.Count == 0) return;

        foreach ((long peerId, ServerPlayer player) in _players)
        {
            int released = player.Sim.Stores.TotalReleasedParatroops;
            if (released <= 0 || !_onlineLobbyPeers.TryGetValue(peerId, out OnlineLobbyPeer? lobby)) continue;
            if (released <= lobby.LastReleasedParatroops) continue;

            lobby.LastReleasedParatroops = released;
            if (lobby.ParatroopStickAccepted) continue;

            string coalition = _onlineDirector.Planeset.GetPeerCoalitionId(peerId);
            GetPlayerGeodetic(player, out double latDeg, out double lonDeg);
            double aglM = player.Globe is { } flight
                ? flight.HeightAboveGround
                : player.Sim.State.Position.Z - (player.GlobeGround?.Surface ?? _map).HeightAt(
                    player.Sim.State.Position.X, player.Sim.State.Position.Y);
            double qPa = player.Sim.Telemetry.DynamicPressurePa;
            double iasMs = qPa > 0.0
                ? DeterministicMath.Sqrt(2.0 * qPa / SeaLevelAirDensityKgM3)
                : player.Sim.Telemetry.SpeedMs;

            if (_onlineTransport.TryDropParatroops(
                    peerId, coalition, lobby.ActiveAircraftId, lobby.ActiveLoadoutName,
                    latDeg, lonDeg, aglM, iasMs, _onlineDirector, _onlineLogistics,
                    out ParatroopDropResult dropRes, trooperCount: OnlineTransportModel.DefaultParatroopStickSize))
            {
                lobby.ParatroopStickAccepted = true;
                lobby.LastParatroopRejectReason = ParatroopDropRejectReason.None;
                GD.Print(FormattableString.Invariant(
                    $"[online-logistics] paratroop-drop peer={peerId} coalition={coalition} sector={dropRes.SectorId} dropId={dropRes.DropId} troopers={dropRes.TrooperCount} agl={aglM:F0}m iasKmh={iasMs * 3.6:F0}"));
            }
            else if (lobby.LastParatroopRejectReason != dropRes.RejectReason)
            {
                lobby.LastParatroopRejectReason = dropRes.RejectReason;
                GD.Print(FormattableString.Invariant(
                    $"[online-logistics] paratroop-rejected peer={peerId} reason={dropRes.RejectReason} agl={aglM:F0}m iasKmh={iasMs * 3.6:F0}"));
            }
        }
    }

    private void AdvanceOnlineDynamicCampaignCycle()
    {
        if (_onlineDirector is null || _onlineLogistics is null) return;

        // Return any airborne pilots cleanly to Ready Room without dropping ENet or OIDC sessions.
        _onlineRotatePeersScratch.Clear();
        foreach (long peerId in _players.Keys) _onlineRotatePeersScratch.Add(peerId);
        for (int i = 0; i < _onlineRotatePeersScratch.Count; i++)
        {
            long peerId = _onlineRotatePeersScratch[i];
            string activeAc = _onlineLobbyPeers.TryGetValue(peerId, out OnlineLobbyPeer? lp)
                ? lp.ActiveAircraftId
                : string.Empty;
            bool intactInFlight = _players.TryGetValue(peerId, out ServerPlayer? activePlayer)
                && !activePlayer.Sim.Destroyed && !activePlayer.Sim.Crashed
                && activePlayer.Sim.Health > 0.0 && activePlayer.Sim.State.IsFinite;
            SortieOutcomeKind endOutcome = intactInFlight ? SortieOutcomeKind.Rtb : SortieOutcomeKind.Aborted;
            string? refundAirfield = intactInFlight && lp is not null && lp.ActiveAirfieldId.Length > 0
                ? lp.ActiveAirfieldId
                : null;
            _onlineDirector.FinishSortie(peerId, endOutcome, landingAirfieldId: refundAirfield, out OnlineSortieResultPacket debrief);
            RecordOnlineLogbookSortie(peerId, activeAc, rtb: intactInFlight, debrief.DurationSeconds);
            RemoveFlightPlayerKeepSession(peerId, out _);
            SendOnlineSortieResult(peerId, debrief);
            GD.Print(FormattableString.Invariant(
                $"[online-ops] peer={peerId} debrief outcome={debrief.OutcomeKind} rtb_refund={debrief.RtbAirframeReturned} score={debrief.ScoreDelta}"));
        }

        DynamicCycleAdvanceResult advance = _onlineDirector.AdvanceDynamicCycle(maxSectorShiftsPerCycle: 1);
        RefreshAirfieldsForMissionDate(advance.NewMissionDate);
        _onlineLogistics.Tick(0.0, _onlineDirector.Planeset, _onlineDirector);
        _onlineLogistics.MarkDirty();
        _onlineTransport = new OnlineTransportModel(chuteDescentSeconds: ConfiguredParatroopDescentSeconds());

        SyncServerClockAndWeatherFromDirector();
        _onlineBriefingRefreshAccum = 0.0;
        ResetLivingWorldForOperationRotation();
        ResetOnlineAiSystemsForDynamicCycle();
        foreach (long peerId in _onlineLobbyPeers.Keys) SendSessionWeatherAndTime(peerId);

        RequestCampaignCheckpoint("cycle-advance");
        GD.Print(FormattableString.Invariant(
            $"[online-campaign] cycle-advanced cycle={advance.CycleNumber} date={advance.NewMissionDate.ToIsoString()} winner={(string.IsNullOrEmpty(advance.WinnerCoalitionId) ? "draw" : advance.WinnerCoalitionId)} shifted=[{string.Join(",", advance.ShiftedSectorIds)}] flippedAirfields={advance.FlippedAirfieldCount} retreating={(string.IsNullOrEmpty(advance.RetreatingCoalitionId) ? "none" : advance.RetreatingCoalitionId)} elasticity={advance.RetreatingSupplyElasticity:F2}"));
        LogOnlineOpsActive(_onlineDirector);
        FlushOnlineOpsBroadcasts(forceBriefing: true);
    }

    private ulong ComputeDynamicCycleTaskSeed()
    {
        if (_onlineDirector is null) return 1UL;
        ulong baseSeed = 0xC47_1944_0129UL
            ^ ((ulong)(uint)_onlineDirector.CycleNumber << 32)
            ^ (ulong)(uint)_onlineDirector.CurrentMissionDate.Packed
            ^ _onlineDirector.CurrentWeatherSeed;
        return baseSeed == 0UL ? 1UL : baseSeed;
    }

    private bool OnOnlineLogisticsFacilityHealthChanged(int facilityId, double health01, ulong componentMask)
    {
        if (_onlineDirector is null || _onlineLogistics is null || facilityId <= 0) return false;
        ReadOnlySpan<StaticTargetState> targets = _onlineDirector.StaticTargets;
        bool changed = false;
        for (int i = 0; i < targets.Length; i++)
            if (targets[i].FacilityId == facilityId && _onlineLogistics.SetFacilityHealth(targets[i].Id, health01, componentMask))
                changed = true;

        if (changed)
        {
            _onlineLogistics.Tick(0.0, _onlineDirector.Planeset, _onlineDirector);
            RequestCampaignCheckpoint("facility-damage");
        }
        return changed;
    }

    private void SyncOnlineLogisticsFromDirectorImmediate()
    {
        if (_onlineDirector is null || _onlineLogistics is null) return;
        _onlineLogistics.Tick(0.0, _onlineDirector.Planeset, _onlineDirector);
        RequestCampaignCheckpoint("aaa-damage");
    }

    private bool OnOnlineLogisticsDetonation(
        double latDeg, double lonDeg, in DetonationEvent det,
        string? hitTargetId, StaticTargetKind? hitTargetKind, bool areaApplied)
    {
        if (_onlineDirector is null || _onlineLogistics is null) return false;
        bool changed = false;

        if (hitTargetId is not null && hitTargetKind is { } kind)
        {
            if (kind == StaticTargetKind.Bridge)
            {
                int tIdx = _onlineDirector.Operation.FindStaticTargetIndex(hitTargetId);
                if (tIdx >= 0 && (_onlineDirector.StaticTargets[tIdx].Destroyed || _onlineDirector.StaticTargets[tIdx].Health <= 0.05)
                    && _onlineLogistics.NotifyBridgeCut(hitTargetId, collapsedSpanMask: 1UL) > 0)
                {
                    changed = true;
                    GD.Print($"[online-logistics] bridge-cut target={hitTargetId} spanMask=1");
                }
            }
            else if (kind == StaticTargetKind.RailYard && areaApplied)
            {
                int tIdx = _onlineDirector.Operation.FindStaticTargetIndex(hitTargetId);
                if (tIdx >= 0 && _onlineDirector.StaticTargets[tIdx].Health <= 0.50
                    && _onlineLogistics.NotifyRailCut(hitTargetId) > 0)
                {
                    changed = true;
                    GD.Print($"[online-logistics] rail-cut target={hitTargetId}");
                }
            }
            else if (kind == StaticTargetKind.AirfieldInfra && areaApplied)
            {
                _onlineLogistics.Tick(0.0, _onlineDirector.Planeset, _onlineDirector);
                _onlineLogisticsForceBriefing = true;
                changed = true;
            }
        }

        // Direct runway/apron bomb impact near an operation airfield outside an AirfieldInfra target.
        if (hitTargetKind != StaticTargetKind.AirfieldInfra && det.ExplosiveKg >= 20.0)
        {
            OperationAirfieldDef[] afs = _onlineDirector.Operation.Airfields;
            for (int a = 0; a < afs.Length; a++)
            {
                if (!_onlineDirector.TryGetAirfieldCenter(afs[a].AirfieldId, out double afLat, out double afLon)) continue;
                if (SpawnSlotManager.HorizontalDistanceMeters(afLat, afLon, latDeg, lonDeg) > AirfieldDirectBombRadiusMeters) continue;
                double dmgPct = DeterministicMath.Clamp(det.ExplosiveKg / 12.0, 2.0, 40.0);
                if (_onlineLogistics.ApplyAirfieldDamage(afs[a].AirfieldId, dmgPct, _onlineDirector.Planeset))
                {
                    _onlineLogisticsForceBriefing = true;
                    changed = true;
                }
                break;
            }
        }

        if (changed)
        {
            _onlineLogistics.Tick(0.0, _onlineDirector.Planeset, _onlineDirector);
            RequestCampaignCheckpoint("detonation");
        }
        return changed;
    }

    private void OnLivingWorldRailBlastCut(double localEast, double localNorth)
    {
        if (_onlineDirector is null || _onlineLogistics is null) return;
        WeatherPresetDiscovery.LocalToGeodetic(
            GlobeOrigin ?? DefaultWeatherOrigin, localEast, localNorth, out double latDeg, out double lonDeg);

        ReadOnlySpan<LogisticsLinkRuntimeState> links = _onlineLogistics.Links;
        string bestLinkId = string.Empty;
        double bestDistM = double.MaxValue;
        for (int i = 0; i < links.Length; i++)
        {
            if (!links[i].RailCuttable) continue;
            double midLat = 0.5 * (links[i].FromLat + links[i].ToLat);
            double midLon = 0.5 * (links[i].FromLon + links[i].ToLon);
            double d = DeterministicMath.Min(
                SpawnSlotManager.HorizontalDistanceMeters(midLat, midLon, latDeg, lonDeg),
                DeterministicMath.Min(
                    SpawnSlotManager.HorizontalDistanceMeters(links[i].FromLat, links[i].FromLon, latDeg, lonDeg),
                    SpawnSlotManager.HorizontalDistanceMeters(links[i].ToLat, links[i].ToLon, latDeg, lonDeg)));
            if (d < bestDistM) { bestDistM = d; bestLinkId = links[i].Id; }
        }

        if (bestLinkId.Length > 0 && _onlineLogistics.NotifyRailCut(bestLinkId) > 0)
        {
            GD.Print($"[online-logistics] rail-cut link={bestLinkId}");
            RequestCampaignCheckpoint("rail-cut");
            FlushOnlineOpsBroadcasts(forceBriefing: false);
        }
    }

    private void SyncLivingWorldBridgeCollapsesToLogistics()
    {
        if (_onlineDirector is null || _onlineLogistics is null || _structureObstacles is null) return;

        int total = _destructionState.SegmentedEntryCount;
        int offset = 0;
        bool anyCut = false;
        while (offset < total)
        {
            int count = _destructionState.CopySegmentedSnapshots(_lwSegmentedScratch, offset);
            if (count <= 0) break;
            offset += count;

            for (int i = 0; i < count; i++)
            {
                ref readonly SegmentedStructureSnapshot snap = ref _lwSegmentedScratch[i];
                if (snap.Kind != SegmentedKind.Bridge || !snap.HasAnyCollapsedSection) continue;

                ulong spanMask = 0UL;
                int limit = System.Math.Min((int)snap.SectionCount, 64);
                for (int s = 0; s < limit; s++)
                    if (snap.StageAt(s) == SectionStage.Collapsed) spanMask |= 1UL << s;

                if (_reportedBridgeSpanMasks.TryGetValue(snap.CanonicalId, out ulong prevMask) && prevMask == spanMask) continue;
                _reportedBridgeSpanMasks[snap.CanonicalId] = spanMask;
                if (!_structureObstacles.LandmarkPositions.TryGetValue(snap.CanonicalId, out (double East, double North) pos)) continue;

                WeatherPresetDiscovery.LocalToGeodetic(
                    GlobeOrigin ?? DefaultWeatherOrigin, pos.East, pos.North, out double latDeg, out double lonDeg);
                string bridgeTargetId = FindNearestBridgeTargetId(latDeg, lonDeg);
                if (bridgeTargetId.Length == 0) continue;

                _onlineDirector.ApplyStaticTargetHealth(bridgeTargetId, 0.0);
                if (_onlineLogistics.NotifyBridgeCut(bridgeTargetId, spanMask) > 0)
                {
                    anyCut = true;
                    GD.Print(FormattableString.Invariant(
                        $"[online-logistics] bridge-cut target={bridgeTargetId} spanMask={spanMask}"));
                }
            }
        }

        if (anyCut)
        {
            RequestCampaignCheckpoint("bridge-cut");
            FlushOnlineOpsBroadcasts(forceBriefing: false);
        }
    }

    private string FindNearestBridgeTargetId(double latDeg, double lonDeg)
    {
        if (_onlineDirector is null) return string.Empty;
        ReadOnlySpan<StaticTargetState> targets = _onlineDirector.StaticTargets;
        string bestId = string.Empty;
        double bestDist = BridgeCollapseMatchRadiusMeters;
        for (int i = 0; i < targets.Length; i++)
        {
            if (targets[i].Kind != StaticTargetKind.Bridge) continue;
            double d = SpawnSlotManager.HorizontalDistanceMeters(targets[i].Lat, targets[i].Lon, latDeg, lonDeg);
            if (d <= bestDist) { bestDist = d; bestId = targets[i].Id; }
        }
        return bestId;
    }

    private void NotifyOnlineLogisticsConvoyLaunched(
        string coalitionId, TrafficDomain domain, string targetId,
        double startLat, double startLon, double destLat, double destLon, double speedMs,
        out string linkId, out string destAirfieldId)
    {
        linkId = destAirfieldId = string.Empty;
        if (_onlineDirector is null || _onlineLogistics is null) return;

        LogisticsCorridorKind wantedKind = domain switch
        {
            TrafficDomain.Rail => LogisticsCorridorKind.Rail,
            TrafficDomain.Sea => LogisticsCorridorKind.Sea,
            _ => LogisticsCorridorKind.Road,
        };

        ReadOnlySpan<LogisticsLinkRuntimeState> links = _onlineLogistics.Links;
        int bestLink = -1, fallbackLink = -1;
        for (int i = 0; i < links.Length; i++)
        {
            if (!string.Equals(links[i].Coalition, coalitionId, StringComparison.OrdinalIgnoreCase)) continue;
            if (fallbackLink < 0) fallbackLink = i;
            if (links[i].CutKind == LogisticsCutKind.None && links[i].CorridorKind == wantedKind) { bestLink = i; break; }
            if (bestLink < 0 && links[i].CutKind == LogisticsCutKind.None) bestLink = i;
        }

        int chosen = bestLink >= 0 ? bestLink : fallbackLink;
        if (chosen >= 0)
        {
            linkId = links[chosen].Id;
            double distM = SpawnSlotManager.HorizontalDistanceMeters(startLat, startLon, destLat, destLon);
            double transitS = DeterministicMath.Clamp(distM / DeterministicMath.Max(2.0, speedMs), 60.0, 3600.0);
            _onlineLogistics.NotifyConvoyLaunched(linkId, transitS);
        }

        // Resolve destination friendly airfield for convoy delivery credit.
        int targetAfIdx = _onlineDirector.Operation.FindAirfieldIndex(targetId);
        int colIdx = _onlineDirector.Operation.FindCoalitionIndex(coalitionId);
        if (targetAfIdx >= 0 && _onlineDirector.Planeset.GetAirfieldCoalitionIndex(targetAfIdx) == colIdx)
        {
            destAirfieldId = _onlineDirector.Operation.Airfields[targetAfIdx].AirfieldId;
            return;
        }

        ReadOnlySpan<AirfieldLogisticsState> afs = _onlineLogistics.Airfields;
        double bestDist = double.MaxValue;
        for (int a = 0; a < afs.Length; a++)
        {
            if (_onlineDirector.Planeset.GetAirfieldCoalitionIndex(a) != colIdx) continue;
            if (!_onlineDirector.TryGetAirfieldCenter(afs[a].AirfieldId, out double afLat, out double afLon)) continue;
            double d = SpawnSlotManager.HorizontalDistanceMeters(afLat, afLon, destLat, destLon);
            if (afs[a].NeedsResupply) d *= 0.5;
            if (d < bestDist) { bestDist = d; destAirfieldId = afs[a].AirfieldId; }
        }
    }

    private void OnOnlineLogisticsConvoyArrived(
        string coalitionId, string destAirfieldId, int aliveUnits, int totalUnits)
    {
        if (_onlineDirector is null || _onlineLogistics is null || aliveUnits <= 0 || string.IsNullOrEmpty(destAirfieldId)) return;

        double survivorRatio = DeterministicMath.Clamp((double)aliveUnits / System.Math.Max(1, totalUnits), 0.25, 1.0);
        double readinessBonus = OnlineLogisticsModel.DefaultConvoyReadinessBonusPercent * survivorRatio;
        ConvoyDeliveryResult res = _onlineLogistics.CreditConvoyDelivery(
            coalitionId, destAirfieldId, readinessBonus, OnlineLogisticsModel.DefaultConvoyScarcePlaneBonus, _onlineDirector.Planeset);

        if (res.Succeeded)
        {
            _onlineLogisticsForceBriefing = true;
            GD.Print(FormattableString.Invariant(
                $"[online-logistics] convoy-delivery coalition={coalitionId} airfield={res.AirfieldId} readiness={res.ReadinessBefore:F1}->{res.ReadinessAfter:F1} padsReopened={res.PadsReopened} stockReplenished={res.ScarcePlanesReplenished}"));
            RequestCampaignCheckpoint("convoy-delivery");
        }
    }

    private void OnOnlineLogisticsFrontlineCasKills(string sectorId, int deltaDestroyed)
    {
        if (_onlineDirector is null || _onlineLogistics is null || deltaDestroyed <= 0 || string.IsNullOrWhiteSpace(sectorId)) return;
        if (_onlineDirector.DamageSectorGarrison(sectorId, deltaDestroyed * 5.0)) _onlineLogistics.MarkDirty();
    }

    private void OnOnlineLogisticsSectorFlipped()
    {
        _onlineLogistics?.MarkDirty();
        _onlineLogisticsForceBriefing = true;
        RequestCampaignCheckpoint("sector-flipped");
    }

    private byte[]? EncodeOnlineLogisticsPacket(out OnlineLogisticsStatePacket? packet)
    {
        packet = null;
        if (_onlineDirector is null || _onlineLogistics is null) return null;
        packet = _onlineLogistics.BuildLogisticsPacket(_onlineDirector, _onlineTransport);
        return OnlineLogisticsNetProtocol.EncodeLogisticsState(packet);
    }

    private void SendOnlineLogisticsToPeer(long peerId)
    {
        byte[]? bytes = EncodeOnlineLogisticsPacket(out OnlineLogisticsStatePacket? pkt);
        if (bytes is null || pkt is null) return;
        _multiplayer.SendBytes(bytes, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
        _bytesThisSecond += bytes.Length;
        GD.Print(FormattableString.Invariant(
            $"[online-logistics] sent peer={peerId} mode={(pkt.CampaignMode == OnlineCampaignMode.Dynamic ? "dynamic" : "rotating")} cycle={pkt.CycleNumber} date={pkt.MissionDate} airfields={pkt.Airfields.Count} links={pkt.Links.Count} sectors={pkt.Sectors.Count}"));
    }

    private void LogCampaignStateSummary(string tag)
    {
        if (_onlineDirector is null || _onlineLogistics is null) return;
        var sb = new StringBuilder(512);
        sb.Append(FormattableString.Invariant(
            $"[online-campaign] {tag} cycle={_onlineDirector.CycleNumber} date={_onlineDirector.CurrentMissionDate.ToIsoString()} weatherSeed={_onlineDirector.CurrentWeatherSeed}"));

        sb.Append(" sectors=");
        ReadOnlySpan<SectorControlState> sectors = _onlineDirector.Sectors;
        for (int i = 0; i < sectors.Length; i++)
        {
            if (i > 0) sb.Append(',');
            sb.Append(FormattableString.Invariant(
                $"{sectors[i].Id}:{sectors[i].OwnerCoalitionId}:{(int)System.Math.Round(sectors[i].GarrisonStrengthPercent)}"));
        }

        sb.Append(" airfields=");
        ReadOnlySpan<AirfieldLogisticsState> afs = _onlineLogistics.Airfields;
        for (int a = 0; a < afs.Length; a++)
        {
            if (a > 0) sb.Append(',');
            string owner = _onlineDirector.Planeset.GetAirfieldCoalitionId(a);
            int rPct = (int)System.Math.Round(afs[a].ReadinessPercent);
            sb.Append(FormattableString.Invariant($"{afs[a].AirfieldId}:{owner}:r={rPct}:pads={afs[a].ClosedPadCount}"));
            OperationAirfieldDef afDef = _onlineDirector.Operation.Airfields[a];
            for (int p = 0; p < afDef.Planeset.Length; p++)
            {
                PlaneStockSnapshot snap = _onlineDirector.Planeset.GetPlaneStock(a, p);
                if (snap.MaxStock > 0) sb.Append(FormattableString.Invariant($":{snap.AircraftId}={snap.AvailableStock}"));
            }
        }

        sb.Append(" targets=");
        ReadOnlySpan<TargetPersistenceState> targets = _onlineLogistics.Targets;
        bool firstTarget = true;
        for (int t = 0; t < targets.Length; t++)
        {
            ref readonly TargetPersistenceState tp = ref targets[t];
            if (tp.FacilityComponentMask == 0UL && tp.BridgeSpanMask == 0UL && !tp.RailCut && tp.Health01 >= 0.999) continue;
            if (!firstTarget) sb.Append(',');
            firstTarget = false;
            sb.Append(FormattableString.Invariant(
                $"{tp.TargetId}:hp={tp.Health01:F2}:fm={tp.FacilityComponentMask}:bm={tp.BridgeSpanMask}:rc={(tp.RailCut ? 1 : 0)}"));
        }
        if (firstTarget) sb.Append("clean");

        sb.Append(" links=");
        ReadOnlySpan<LogisticsLinkRuntimeState> links = _onlineLogistics.Links;
        for (int l = 0; l < links.Length; l++)
        {
            if (l > 0) sb.Append(',');
            sb.Append(FormattableString.Invariant(
                $"{links[l].Id}:{links[l].CutKind}:tp={(int)System.Math.Round(links[l].Throughput01 * 100.0)}"));
        }

        GD.Print(sb.ToString());
    }

    private void InitOnlineTestCampaignScenario()
    {
        if (_onlineDirector is null || _onlineLogistics is null) return;
        _onlineTestCampaignActive = true;
        CoalitionPlaneset planeset = _onlineDirector.Planeset;

        // (a) Bridge cut + strategic depot damage throttling Axis supply links.
        _onlineDirector.ApplyStaticTargetHealth("caen-orne-bridge", 0.0);
        int bridgeLinksCut = _onlineLogistics.NotifyBridgeCut("caen-orne-bridge", collapsedSpanMask: 0b101UL);
        _onlineDirector.ApplyStaticTargetHealth("cherbourg-ammo", 0.50);
        _onlineLogistics.SetFacilityHealth("cherbourg-ammo", 0.50, componentMask: 0b1101UL);

        // Damage gb-goodwood-aerodrome below 30% + drain scarce p38j / mosquito-fb6 stock for C-47 resupply.
        _onlineLogistics.ApplyAirfieldDamage("gb-goodwood-aerodrome", 75.0, planeset, damageEwr: true);
        planeset.SetPlaneStock("gb-goodwood-aerodrome", "p38j", 2);
        planeset.SetPlaneStock("gb-goodwood-aerodrome", "mosquito-fb6", 3);

        // Verify rear strategic readiness floor (>= 50%, 0 closed pads) on gb-raf-odiham, and full pad closure on alg-a1.
        _onlineLogistics.ApplyAirfieldDamage("gb-raf-odiham", 90.0, planeset);
        _onlineLogistics.ApplyAirfieldDamage("alg-a1-saint-pierre-du-mont", 100.0, planeset);

        _onlineLogistics.Tick(0.0, planeset, _onlineDirector);
        RequestCampaignCheckpoint("test-scenario-init");

        int gwIdx = _onlineLogistics.FindAirfieldIndex("gb-goodwood-aerodrome");
        int odIdx = _onlineLogistics.FindAirfieldIndex("gb-raf-odiham");
        int a1Idx = _onlineLogistics.FindAirfieldIndex("alg-a1-saint-pierre-du-mont");
        int caenRailIdx = _onlineLogistics.FindLinkIndex("axis-evreux-caen-rail");
        int cherRoadIdx = _onlineLogistics.FindLinkIndex("axis-cherbourg-saint-lo-road");
        GD.Print(FormattableString.Invariant(
            $"[online-campaign-test] phase=damage-throttle bridgeCut=caen-orne-bridge cutLinks={bridgeLinksCut} bridgeMask=5 railStatus={_onlineLogistics.Links[caenRailIdx].Status} railTp={_onlineLogistics.Links[caenRailIdx].Throughput01:F2} depot=cherbourg-ammo depotMask=13 depotStatus={_onlineLogistics.Links[cherRoadIdx].Status} depotTp={_onlineLogistics.Links[cherRoadIdx].Throughput01:F2} goodwoodR={_onlineLogistics.Airfields[gwIdx].ReadinessPercent:F1} goodwoodPads={_onlineLogistics.Airfields[gwIdx].ClosedPadCount} odihamR={_onlineLogistics.Airfields[odIdx].ReadinessPercent:F1} odihamPads={_onlineLogistics.Airfields[odIdx].ClosedPadCount} a1R={_onlineLogistics.Airfields[a1Idx].ReadinessPercent:F1} a1Pads={_onlineLogistics.Airfields[a1Idx].ClosedPadCount}"));
    }

    private void StepOnlineTestCampaignScenario(double delta)
    {
        if (_onlineDirector is null || _onlineLogistics is null || _onlineTransport is null) return;

        // (c) Once a real C-47 paratroop-stick peer is active after resupply, soften caen-sector and drop 3 sticks.
        if (_onlineTestResupplyDone && !_onlineTestParatroopsDropped)
        {
            long paraPeerId = 0;
            foreach ((long peerId, OnlineLobbyPeer lobby) in _onlineLobbyPeers)
            {
                if (_players.ContainsKey(peerId)
                    && OnlineTransportModel.IsTransportAircraft(lobby.ActiveAircraftId)
                    && OnlineTransportModel.IsParatroopLoadout(lobby.ActiveLoadoutName))
                {
                    paraPeerId = peerId;
                    break;
                }
            }

            if (paraPeerId != 0)
            {
                _onlineTestParatroopsDropped = true;
                const double caenLat = 49.17, caenLon = -0.40, validAltAglM = 350.0, validIasMs = 55.0;

                // Confirm full garrison rejects drop cleanly, then soften to 25% (<= 35%) and release 3 sticks.
                _onlineTransport.TryDropParatroops(
                    paraPeerId, "allies", "c47", "paratroop-stick",
                    caenLat, caenLon, validAltAglM, validIasMs,
                    _onlineDirector, _onlineLogistics, out ParatroopDropResult preSoften);

                _onlineDirector.SetSectorGarrisonStrength("caen-sector", 25.0);
                int accepted = 0;
                for (int s = 0; s < 3; s++)
                {
                    if (_onlineTransport.TryDropParatroops(
                            paraPeerId, "allies", "c47", "paratroop-stick",
                            caenLat, caenLon, validAltAglM, validIasMs,
                            _onlineDirector, _onlineLogistics, out _))
                        accepted++;
                }

                GD.Print(FormattableString.Invariant(
                    $"[online-campaign-test] phase=paratroops-dropped peer={paraPeerId} preSoftenReject={preSoften.RejectReason} sector=caen-sector garrison=25.0 acceptedSticks={accepted} activeChutes={_onlineTransport.GetActiveChuteCount("caen-sector")}"));
                FlushOnlineOpsBroadcasts(forceBriefing: false);
            }
        }

        // (d) After paratroop capture completes, settle briefly and advance dynamic cycle (+1 day).
        if (_onlineTestParatroopCaptured && !_onlineTestCycleAdvanced)
        {
            _onlineTestCycleDelayRemaining -= delta;
            if (_onlineTestCycleDelayRemaining <= 0.0)
            {
                _onlineTestCycleAdvanced = true;
                AdvanceOnlineDynamicCampaignCycle();
            }
        }
    }
}
