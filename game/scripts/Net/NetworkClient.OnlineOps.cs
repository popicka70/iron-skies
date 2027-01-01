using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;

namespace IronSkies.Game.Net;

/// <summary>
/// Client-side Online Theatre Operations wire transport, state buffering, and headless CLI
/// automation hooks for Channel 0 packets <c>46..55</c> (ADR-0063 / Specs 0127–0130).
/// </summary>
public sealed partial class NetworkClient
{
    public event Action<OnlineBriefingPacket>? MissionBriefingReceived;
    public event Action<OnlineFrontlinePacket>? FrontlineStateReceived;
    public event Action<OnlineObjectivePacket>? ObjectiveUpdateReceived;
    public event Action<OnlineSortieResultPacket>? SortieResultReceived;
    public event Action<OnlineGciVectorPacket>? GciVectorReceived;
    public event Action<OnlineRosterPacket>? RosterUpdateReceived;
    public event Action<OnlineLogisticsStatePacket>? LogisticsStateReceived;
    public event Action<OnlineLogbookSnapshotPacket>? LogbookSnapshotReceived;

    public bool IsOnlineOpsSession { get; private set; }
    public bool InReadyRoom { get; private set; }
    public OnlineBriefingPacket? LatestBriefing { get; private set; }
    public OnlineFrontlinePacket? LatestFrontline { get; private set; }
    public OnlineObjectivePacket? LatestObjectives { get; private set; }
    public OnlineRosterPacket? LatestRoster { get; private set; }
    public OnlineSortieResultPacket? LatestSortieResult { get; private set; }
    public OnlineGciVectorPacket? LatestGciVector { get; private set; }
    public OnlineLogisticsStatePacket? LatestLogistics { get; private set; }
    public OnlineLogbookSnapshotPacket? LatestLogbook { get; private set; }
    public int GciVectorsReceivedCount { get; private set; }

    public string ActiveSortieCoalition { get; private set; } = string.Empty;
    public string ActiveSortieAirfieldId { get; private set; } = string.Empty;
    public string ActiveSortieAircraftId { get; private set; } = string.Empty;
    public string ActiveSortieLoadout { get; private set; } = string.Empty;
    public SpawnKind ActiveSortieSpawnKind { get; private set; } = SpawnKind.RunwayThreshold;
    public double ActiveSortieFuelFraction { get; private set; } = 1.0;
    public double ActiveSortieConvergenceMeters { get; private set; } = 250.0;

    public long LocalPeerId => _multiplayer is not null && Connected ? _multiplayer.GetUniqueId() : 0L;
    internal bool HasExplicitCliSortie => _cliSortieRequest is not null;

    private string _lastLoggedOperationId = string.Empty;
    private string _pendingCoalition = string.Empty;
    private string _pendingAirfieldId = string.Empty;
    private string _pendingAircraftId = string.Empty;
    private string _pendingLoadout = string.Empty;
    private SpawnKind _pendingSpawnKind = SpawnKind.RunwayThreshold;
    private double _pendingFuelFraction = 1.0;
    private double _pendingConvergenceMeters = 250.0;
    private bool _inActiveSortieFlight;

    private bool _isHeadlessClientArg;
    private OnlineSortieRequestPacket? _cliSortieRequest;
    private bool _cliSortieSent;
    private bool _cliSortieResultLogged;
    private bool _hasCliFinishSortie;
    private double _cliFinishSortieDelayS;
    private bool _cliFinishSortieArmed;
    private double _cliFinishSortieRemainingS;
    private bool _cliFinishSortieSent;
    private bool _holdGroundIdleForHeadlessSortie;
    private bool _hasCliRequestVector;
    private double _cliRequestVectorDelayS;
    private bool _cliRequestVectorArmed;
    private double _cliRequestVectorRemainingS;
    private bool _cliRequestVectorSent;

    internal static bool HasReadyRoomShotFlag()
    {
        string[] args = OS.GetCmdlineUserArgs();
        for (int i = 0; i < args.Length - 1; i++)
        {
            if (args[i] == "--ready-room-shot" && !string.IsNullOrWhiteSpace(args[i + 1]))
            {
                return true;
            }
        }

        return false;
    }

    public void SendSelectCoalition(string coalitionId)
    {
        if (string.IsNullOrWhiteSpace(coalitionId))
        {
            return;
        }

        _pendingCoalition = coalitionId.Trim();
        SendSortieRequest(new OnlineSortieRequestPacket(
            SortieRequestAction.SelectCoalition,
            Coalition: _pendingCoalition));
    }

    public void SendSortieSpawn(
        string coalition,
        string airfieldId,
        SpawnKind spawnKind,
        string aircraftId,
        string loadoutName,
        double fuelFraction,
        double convergenceMeters)
    {
        _pendingCoalition = (coalition ?? string.Empty).Trim();
        _pendingAirfieldId = (airfieldId ?? string.Empty).Trim();
        _pendingAircraftId = (aircraftId ?? string.Empty).Trim();
        _pendingLoadout = (loadoutName ?? string.Empty).Trim();
        _pendingSpawnKind = spawnKind;
        _pendingFuelFraction = DeterministicMath.Clamp(
            double.IsFinite(fuelFraction) ? fuelFraction : 1.0,
            OnlineMissionDirector.MinFuelFraction,
            OnlineMissionDirector.MaxFuelFraction);
        _pendingConvergenceMeters = double.IsFinite(convergenceMeters) && convergenceMeters > 0.0
            ? convergenceMeters
            : 250.0;

        SendSortieRequest(new OnlineSortieRequestPacket(
            SortieRequestAction.Spawn,
            Coalition: _pendingCoalition,
            AirfieldId: _pendingAirfieldId,
            SpawnKind: spawnKind,
            AircraftId: _pendingAircraftId,
            LoadoutName: _pendingLoadout,
            FuelFraction: fuelFraction,
            ConvergenceMeters: convergenceMeters));
    }

    public void SendFinishSortie()
    {
        SendSortieRequest(new OnlineSortieRequestPacket(SortieRequestAction.FinishSortie));
    }

    public void SendReturnToReadyRoom()
    {
        SendSortieRequest(new OnlineSortieRequestPacket(SortieRequestAction.ReturnToReadyRoom));
    }

    public void SendRequestVector()
    {
        SendSortieRequest(new OnlineSortieRequestPacket(SortieRequestAction.RequestVector));
    }

    public void SendSortieRequest(OnlineSortieRequestPacket request)
    {
        ArgumentNullException.ThrowIfNull(request);
        if (!Connected || _multiplayer is null)
        {
            return;
        }

        try
        {
            byte[] encoded = OnlineNetProtocol.EncodeSortieRequest(request);
            _multiplayer.SendBytes(encoded, 1, MultiplayerPeer.TransferModeEnum.Reliable, 0);
        }
        catch (Exception ex)
        {
            GD.PushError($"[online-client] failed to encode sortie request {request.Action}: {ex.Message}");
        }
    }

    public void SendLogbookRequest(string operationFilter = "")
    {
        string trimmed = (operationFilter ?? string.Empty).Trim();
        string safeFilter = OperationPlaylist.IsValidSlug(trimmed) ? trimmed : string.Empty;
        SendLogbookAction(new OnlineLogbookActionPacket(
            LogbookActionKind.RequestSnapshot,
            SquadronTag: string.Empty,
            OperationFilter: safeFilter));
    }

    public void SendSetSquadronTag(string tag)
    {
        string cleanTag = OnlinePilotLogbook.SanitizeSquadronTag(tag);
        string activeFilter = LatestLogbook?.OperationFilter ?? string.Empty;
        SendLogbookAction(new OnlineLogbookActionPacket(
            LogbookActionKind.SetSquadronTag,
            SquadronTag: cleanTag,
            OperationFilter: activeFilter));
    }

    private void SendLogbookAction(OnlineLogbookActionPacket action)
    {
        if (!Connected || _multiplayer is null)
        {
            return;
        }

        try
        {
            byte[] encoded = OnlineLogbookNetProtocol.EncodeLogbookAction(action);
            _multiplayer.SendBytes(encoded, 1, MultiplayerPeer.TransferModeEnum.Reliable, 0);
        }
        catch (Exception ex)
        {
            GD.PushError($"[online-client] failed to encode logbook action {action.Action}: {ex.Message}");
        }
    }

    internal void TickOnlineOps(double delta)
    {
        if (!Connected || !_inActiveSortieFlight)
        {
            return;
        }

        if (_cliRequestVectorArmed && !_cliRequestVectorSent)
        {
            _cliRequestVectorRemainingS -= delta;
            if (_cliRequestVectorRemainingS <= 0.0)
            {
                _cliRequestVectorSent = true;
                SendRequestVector();
                GD.Print("[online-client] sent manual RequestVector");
            }
        }

        if (_cliFinishSortieArmed && !_cliFinishSortieSent)
        {
            _cliFinishSortieRemainingS -= delta;
            if (_cliFinishSortieRemainingS <= 0.0)
            {
                _cliFinishSortieSent = true;
                SendFinishSortie();
            }
        }
    }

    private void InitOnlineOpsForStart()
    {
        ResetOnlineOpsState();
        _isHeadlessClientArg = false;
        _cliSortieRequest = null;
        _hasCliFinishSortie = false;
        _cliFinishSortieDelayS = 0.0;
        _hasCliRequestVector = false;
        _cliRequestVectorDelayS = 0.0;

        string[] args = OS.GetCmdlineUserArgs();
        for (int i = 0; i < args.Length; i++)
        {
            string arg = args[i];
            if (arg == "--headless-client")
            {
                _isHeadlessClientArg = true;
            }
            else if (arg == "--online-sortie" && i + 1 < args.Length)
            {
                string raw = args[++i];
                if (TryParseCliOnlineSortie(raw, out OnlineSortieRequestPacket? parsed) && parsed is not null)
                {
                    _cliSortieRequest = parsed;
                }
                else
                {
                    GD.PushWarning($"[online-client] ignoring malformed --online-sortie '{raw}'");
                }
            }
            else if (arg == "--online-finish-sortie" && i + 1 < args.Length)
            {
                if (double.TryParse(
                        args[++i], NumberStyles.Float, CultureInfo.InvariantCulture, out double delayS)
                    && double.IsFinite(delayS) && delayS >= 0.0)
                {
                    _hasCliFinishSortie = true;
                    _cliFinishSortieDelayS = delayS;
                }
            }
            else if (arg == "--online-request-vector" && i + 1 < args.Length)
            {
                if (double.TryParse(
                        args[++i], NumberStyles.Float, CultureInfo.InvariantCulture, out double delayS)
                    && double.IsFinite(delayS) && delayS >= 0.0)
                {
                    _hasCliRequestVector = true;
                    _cliRequestVectorDelayS = delayS;
                }
            }
        }
    }

    private void ResetOnlineOpsState()
    {
        IsOnlineOpsSession = false;
        InReadyRoom = false;
        LatestBriefing = null;
        LatestFrontline = null;
        LatestObjectives = null;
        LatestRoster = null;
        LatestSortieResult = null;
        LatestGciVector = null;
        LatestLogistics = null;
        LatestLogbook = null;
        GciVectorsReceivedCount = 0;
        ActiveSortieCoalition = string.Empty;
        ActiveSortieAirfieldId = string.Empty;
        ActiveSortieAircraftId = string.Empty;
        ActiveSortieLoadout = string.Empty;
        ActiveSortieSpawnKind = SpawnKind.RunwayThreshold;
        ActiveSortieFuelFraction = 1.0;
        ActiveSortieConvergenceMeters = 250.0;
        _lastLoggedOperationId = string.Empty;
        _pendingCoalition = string.Empty;
        _pendingAirfieldId = string.Empty;
        _pendingAircraftId = string.Empty;
        _pendingLoadout = string.Empty;
        _pendingSpawnKind = SpawnKind.RunwayThreshold;
        _pendingFuelFraction = 1.0;
        _pendingConvergenceMeters = 250.0;
        _inActiveSortieFlight = false;
        _cliSortieSent = false;
        _cliSortieResultLogged = false;
        _cliFinishSortieArmed = false;
        _cliFinishSortieRemainingS = 0.0;
        _cliFinishSortieSent = false;
        _holdGroundIdleForHeadlessSortie = false;
        _cliRequestVectorArmed = false;
        _cliRequestVectorRemainingS = 0.0;
        _cliRequestVectorSent = false;
    }

    private Controls ApplyOnlineOpsControlOverride(Controls controls)
    {
        if (_holdGroundIdleForHeadlessSortie && _isHeadlessClientArg && _inActiveSortieFlight)
        {
            return new Controls(Throttle: 0.0, GearDown: 1.0, Brake: 1.0, Mixture: 0.9);
        }

        return controls;
    }

    private bool DispatchOnlineOpsPacket(byte[] packet)
    {
        byte type = packet[0];
        if (OnlineLogbookNetProtocol.IsLogbookPacket(type))
        {
            if (type == OnlineLogbookNetProtocol.TypeLogbookSnapshot
                && OnlineLogbookNetProtocol.TryDecodeLogbookSnapshot(packet, out OnlineLogbookSnapshotPacket? logbook)
                && logbook is not null)
            {
                LatestLogbook = logbook;
                LogbookSnapshotReceived?.Invoke(logbook);
            }
            else
            {
                GD.PushWarning($"[online-client] dropped malformed online-logbook packet type={type} len={packet.Length}");
            }

            return true;
        }

        if (OnlineLogisticsNetProtocol.IsLogisticsPacket(type))
        {
            if (OnlineLogisticsNetProtocol.TryDecodeLogisticsState(packet, out OnlineLogisticsStatePacket? logistics)
                && logistics is not null)
            {
                LatestLogistics = logistics;
                LogisticsStateReceived?.Invoke(logistics);
            }
            else
            {
                GD.PushWarning($"[online-client] dropped malformed online-logistics packet type={type} len={packet.Length}");
            }

            return true;
        }

        if (!OnlineNetProtocol.IsOnlineOpsPacket(type))
        {
            return false;
        }

        switch (type)
        {
            case OnlineNetProtocol.TypeMissionBriefing when OnlineNetProtocol.TryDecodeBriefing(
                packet, out OnlineBriefingPacket? briefing) && briefing is not null:
                HandleMissionBriefing(briefing);
                return true;

            case OnlineNetProtocol.TypeFrontlineState when OnlineNetProtocol.TryDecodeFrontline(
                packet, out OnlineFrontlinePacket? frontline) && frontline is not null:
                LatestFrontline = frontline;
                FrontlineStateReceived?.Invoke(frontline);
                return true;

            case OnlineNetProtocol.TypeObjectiveUpdate when OnlineNetProtocol.TryDecodeObjectives(
                packet, out OnlineObjectivePacket? objectives) && objectives is not null:
                LatestObjectives = objectives;
                ObjectiveUpdateReceived?.Invoke(objectives);
                return true;

            case OnlineNetProtocol.TypeSortieResult when OnlineNetProtocol.TryDecodeSortieResult(
                packet, out OnlineSortieResultPacket? result) && result is not null:
                HandleSortieResult(result);
                return true;

            case OnlineNetProtocol.TypeGciVector when OnlineNetProtocol.TryDecodeGciVector(
                packet, out OnlineGciVectorPacket? gci) && gci is not null:
                LatestGciVector = gci;
                GciVectorsReceivedCount++;
                GciVectorReceived?.Invoke(gci);
                return true;

            case OnlineNetProtocol.TypeRosterUpdate when OnlineNetProtocol.TryDecodeRoster(
                packet, out OnlineRosterPacket? roster) && roster is not null:
                LatestRoster = roster;
                RosterUpdateReceived?.Invoke(roster);
                return true;

            default:
                GD.PushWarning($"[online-client] dropped malformed online-ops packet type={type} len={packet.Length}");
                return true;
        }
    }

    private void HandleMissionBriefing(OnlineBriefingPacket briefing)
    {
        bool operationChanged = !string.IsNullOrEmpty(_lastLoggedOperationId)
            && !string.Equals(_lastLoggedOperationId, briefing.OperationId, StringComparison.Ordinal);
        IsOnlineOpsSession = true;
        Joined = true;
        if (operationChanged)
        {
            _inActiveSortieFlight = false;
            _cliFinishSortieArmed = false;
            _holdGroundIdleForHeadlessSortie = false;
            InReadyRoom = true;
        }
        else if (!_inActiveSortieFlight)
        {
            InReadyRoom = true;
        }

        LatestBriefing = briefing;
        if (!string.Equals(_lastLoggedOperationId, briefing.OperationId, StringComparison.Ordinal))
        {
            _lastLoggedOperationId = briefing.OperationId;
            GD.Print($"[online-client] briefing op={briefing.OperationId} theatre={briefing.EffectiveTheatreId} profile={OnlineMissionModeHelpers.FormatMissionProfile(briefing.MissionProfile)} pace={OnlineMissionModeHelpers.FormatMissionPace(briefing.EffectiveMissionPace)} autoDeploy={briefing.AutoDeployOnJoin} autoRespawn={briefing.AutoRespawn} assignedAc={(string.IsNullOrEmpty(briefing.AssignedAircraftId) ? "-" : briefing.AssignedAircraftId)}");
        }

        MissionBriefingReceived?.Invoke(briefing);

        if (_cliSortieRequest is { } req && !_cliSortieSent)
        {
            _cliSortieSent = true;
            _cliSortieResultLogged = false;
            if (!string.IsNullOrWhiteSpace(req.Coalition))
            {
                SendSelectCoalition(req.Coalition);
            }

            SendSortieSpawn(
                req.Coalition,
                req.AirfieldId,
                req.SpawnKind,
                req.AircraftId,
                req.LoadoutName,
                req.FuelFraction,
                req.ConvergenceMeters);
        }
    }

    private void HandleSortieResult(OnlineSortieResultPacket result)
    {
        LatestSortieResult = result;
        switch (result.ResultKind)
        {
            case SortieResultKind.SpawnAccepted:
                if (result.AssignedSlotId > 0)
                {
                    InReadyRoom = false;
                    _inActiveSortieFlight = true;
                    ActiveSortieCoalition = _pendingCoalition;
                    ActiveSortieAirfieldId = _pendingAirfieldId;
                    ActiveSortieAircraftId = _pendingAircraftId;
                    ActiveSortieLoadout = _pendingLoadout;
                    ActiveSortieSpawnKind = _pendingSpawnKind;
                    ActiveSortieFuelFraction = _pendingFuelFraction;
                    ActiveSortieConvergenceMeters = _pendingConvergenceMeters;
                    _holdGroundIdleForHeadlessSortie = _isHeadlessClientArg
                        && _pendingSpawnKind is SpawnKind.ApronPad or SpawnKind.RunwayThreshold;
                    _cliSortieResultLogged = true;
                    GD.Print($"[online-client] sortie_accepted slot={result.AssignedSlotId} ac={ActiveSortieAircraftId}");

                    if (_hasCliFinishSortie)
                    {
                        _cliFinishSortieArmed = true;
                        _cliFinishSortieRemainingS = _cliFinishSortieDelayS;
                        _cliFinishSortieSent = false;
                    }

                    if (_hasCliRequestVector)
                    {
                        _cliRequestVectorArmed = true;
                        _cliRequestVectorRemainingS = _cliRequestVectorDelayS;
                        _cliRequestVectorSent = false;
                    }
                }
                break;

            case SortieResultKind.SpawnRejected:
                if (!_cliSortieSent || !_cliSortieResultLogged)
                {
                    if (_cliSortieSent)
                    {
                        _cliSortieResultLogged = true;
                    }

                    GD.Print($"[online-client] sortie_rejected reason={result.RejectReason}");
                }
                break;

            case SortieResultKind.SortieDebrief:
                _inActiveSortieFlight = false;
                InReadyRoom = true;
                _cliFinishSortieArmed = false;
                _cliRequestVectorArmed = false;
                _holdGroundIdleForHeadlessSortie = false;
                GD.Print($"[online-client] debrief outcome={result.OutcomeKind} rtb_refund={result.RtbAirframeReturned}");
                break;
        }

        SortieResultReceived?.Invoke(result);
    }

    internal void SyncServerAssignedAircraft(string aircraftId)
    {
        if (!string.IsNullOrWhiteSpace(aircraftId))
        {
            ActiveSortieAircraftId = aircraftId.Trim();
        }
    }

    internal static bool TryParseCliOnlineSortie(string raw, out OnlineSortieRequestPacket? packet)
    {
        packet = null;
        if (string.IsNullOrWhiteSpace(raw))
        {
            return false;
        }

        string[] parts = raw.Split('|');
        if (parts.Length < 6 || parts.Length > 7)
        {
            return false;
        }

        string coalition = parts[0].Trim();
        string airfieldId = parts[1].Trim();
        string spawnRaw = parts[2].Trim().ToLowerInvariant();
        string aircraftId = parts[3].Trim();
        string loadout = parts[4].Trim();
        if (!TryParseSpawnKind(spawnRaw, out SpawnKind spawnKind))
        {
            return false;
        }

        if (!double.TryParse(parts[5].Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out double fuel)
            || !double.IsFinite(fuel))
        {
            return false;
        }

        double convergence = 250.0;
        if (parts.Length == 7
            && (!double.TryParse(parts[6].Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out convergence)
                || !double.IsFinite(convergence)))
        {
            return false;
        }

        packet = new OnlineSortieRequestPacket(
            SortieRequestAction.Spawn,
            Coalition: coalition,
            AirfieldId: airfieldId,
            SpawnKind: spawnKind,
            AircraftId: aircraftId,
            LoadoutName: loadout,
            FuelFraction: fuel,
            ConvergenceMeters: convergence);
        return true;
    }

    private static bool TryParseSpawnKind(string raw, out SpawnKind kind)
    {
        switch (raw)
        {
            case "apron":
            case "apron_pad":
                kind = SpawnKind.ApronPad;
                return true;
            case "runway":
            case "runway_threshold":
                kind = SpawnKind.RunwayThreshold;
                return true;
            case "air_gate":
            case "air_spawn_gate":
                kind = SpawnKind.AirSpawnGate;
                return true;
            default:
                kind = SpawnKind.RunwayThreshold;
                return false;
        }
    }
}
