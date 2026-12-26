using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;

namespace IronSkies.Game;

/// <summary>
/// Client-side Online Theatre Operations logistics, supply-line, airfield-readiness,
/// paratroop drop-zone, and dynamic campaign notification handler for packet
/// <see cref="OnlineLogisticsNetProtocol.TypeLogisticsState"/> (<c>53</c>) (ADR-0063 Phase 3 / Spec 0129).
/// </summary>
public sealed partial class MultiplayerMain : Node3D
{
    private const double LogisticsLogThrottleSeconds = 10.0;
    private const double LogisticsAnimRedrawIntervalS = 0.25;

    private OnlineLogisticsStatePacket? _prevLogisticsSnapshot;
    private readonly Dictionary<string, string> _prevLogisticsSectorOwners = new(StringComparer.OrdinalIgnoreCase);
    private string _lastLogisticsLogSig = string.Empty;
    private double _logisticsLogCooldownS;
    private double _logisticsAnimRefreshAccum;

    private void ResetOnlineLogisticsState()
    {
        _prevLogisticsSnapshot = null;
        _prevLogisticsSectorOwners.Clear();
        _lastLogisticsLogSig = string.Empty;
        _logisticsLogCooldownS = 0.0;
        _logisticsAnimRefreshAccum = 0.0;
        _readyRoomPanel?.UpdateLogistics(null);
        _mpKneeboardPanel?.SetOnlineLogisticsOverlay(null, _client?.LatestBriefing?.Airfields);
    }

    private void TickOnlineLogisticsClient(double delta)
    {
        if (delta <= 0.0)
        {
            return;
        }

        if (_logisticsLogCooldownS > 0.0)
        {
            _logisticsLogCooldownS = Math.Max(0.0, _logisticsLogCooldownS - delta);
        }

        if (_headlessClient || _prevLogisticsSnapshot is null || _readyRoomPanel is not { IsOpen: true })
        {
            return;
        }

        bool hasAnimatedFeature = false;
        for (int i = 0; i < _prevLogisticsSnapshot.Links.Count; i++)
        {
            if (_prevLogisticsSnapshot.Links[i].Status == LogisticsLinkStatus.ConvoyEnRoute)
            {
                hasAnimatedFeature = true;
                break;
            }
        }

        if (!hasAnimatedFeature)
        {
            for (int i = 0; i < _prevLogisticsSnapshot.Sectors.Count; i++)
            {
                if (_prevLogisticsSnapshot.Sectors[i].ActiveChuteCount > 0)
                {
                    hasAnimatedFeature = true;
                    break;
                }
            }
        }

        if (!hasAnimatedFeature)
        {
            return;
        }

        _logisticsAnimRefreshAccum += delta;
        if (_logisticsAnimRefreshAccum >= LogisticsAnimRedrawIntervalS)
        {
            _logisticsAnimRefreshAccum = 0.0;
            _readyRoomPanel.RequestMapRedrawIfVisible();
        }
    }

    private void OnClientLogisticsState(OnlineLogisticsStatePacket packet)
    {
        if (packet is null)
        {
            return;
        }

        OnlineLogisticsStatePacket? previous = _prevLogisticsSnapshot;
        _prevLogisticsSnapshot = packet;

        if (!_headlessClient)
        {
            _readyRoomPanel?.UpdateLogistics(packet);
            _mpKneeboardPanel?.SetOnlineLogisticsOverlay(packet, _client?.LatestBriefing?.Airfields);

            if (previous is not null && _localSim is not null)
            {
                string? notice = DetectLogisticsTransitionNotice(previous, packet);
                if (!string.IsNullOrWhiteSpace(notice))
                {
                    ShowHeadTrackStatus(notice, 7.5);
                }
            }
        }

        LogThrottledLogisticsSummary(packet);
    }

    private void OnClientFrontlineStateForLogistics(OnlineFrontlinePacket frontline)
    {
        if (frontline is null)
        {
            return;
        }

        string? capturedNotice = null;
        for (int i = 0; i < frontline.Sectors.Count; i++)
        {
            OnlineFrontlineSector s = frontline.Sectors[i];
            if (string.IsNullOrWhiteSpace(s.Id))
            {
                continue;
            }

            if (_prevLogisticsSectorOwners.TryGetValue(s.Id, out string? prevOwner)
                && !string.IsNullOrWhiteSpace(prevOwner)
                && !string.IsNullOrWhiteSpace(s.OwnerCoalition)
                && !string.Equals(prevOwner, s.OwnerCoalition, StringComparison.OrdinalIgnoreCase)
                && capturedNotice is null)
            {
                string sectorName = string.IsNullOrWhiteSpace(s.Name) ? s.Id : s.Name;
                string ownerName = ReadyRoomPanel.LocalizeCoalitionName(s.OwnerCoalition, s.OwnerCoalition);
                capturedNotice = LocalizationService.Tr(
                    "online.logistics.notify.sector_captured", sectorName, ownerName);
            }

            _prevLogisticsSectorOwners[s.Id] = s.OwnerCoalition ?? string.Empty;
        }

        if (!_headlessClient && _localSim is not null && !string.IsNullOrWhiteSpace(capturedNotice))
        {
            ShowHeadTrackStatus(capturedNotice, 8.0);
        }
    }

    private void LogThrottledLogisticsSummary(OnlineLogisticsStatePacket packet)
    {
        int droppableCount = 0;
        int totalChutes = 0;
        for (int i = 0; i < packet.Sectors.Count; i++)
        {
            if (packet.Sectors[i].ParatroopDroppable) droppableCount++;
            totalChutes += packet.Sectors[i].ActiveChuteCount;
        }

        int cutLinks = 0;
        for (int i = 0; i < packet.Links.Count; i++)
        {
            LogisticsLinkStatus st = packet.Links[i].Status;
            if (st is LogisticsLinkStatus.BridgeCut or LogisticsLinkStatus.RailCut) cutLinks++;
        }

        int readinessSum = 0;
        for (int i = 0; i < packet.Airfields.Count; i++)
        {
            readinessSum += packet.Airfields[i].ReadinessPercent;
        }

        string modeTag = packet.CampaignMode == OnlineCampaignMode.Dynamic ? "dynamic" : "rotating";
        string sig = string.Create(CultureInfo.InvariantCulture,
            $"{modeTag}|{packet.CycleNumber}|{packet.MissionDate}|{packet.Links.Count}|{cutLinks}|{packet.Airfields.Count}|{readinessSum}|{droppableCount}|{totalChutes}");
        if (string.Equals(sig, _lastLogisticsLogSig, StringComparison.Ordinal) && _logisticsLogCooldownS > 0.0)
        {
            return;
        }

        _lastLogisticsLogSig = sig;
        _logisticsLogCooldownS = LogisticsLogThrottleSeconds;
        GD.Print(string.Create(CultureInfo.InvariantCulture,
            $"[online-logistics-client] mode={modeTag} cycle={packet.CycleNumber} date={packet.MissionDate} " +
            $"links={packet.Links.Count} airfields={packet.Airfields.Count} droppable={droppableCount} chutes={totalChutes}"));
    }

    private string? DetectLogisticsTransitionNotice(
        OnlineLogisticsStatePacket prev,
        OnlineLogisticsStatePacket curr)
    {
        // 1. Dynamic campaign advanced to next day / cycle.
        if (curr.CampaignMode == OnlineCampaignMode.Dynamic
            && (curr.CycleNumber > prev.CycleNumber
                || !string.Equals(curr.MissionDate, prev.MissionDate, StringComparison.Ordinal)))
        {
            return LocalizationService.Tr(
                "online.logistics.notify.cycle_advanced", curr.CycleNumber, curr.MissionDate);
        }

        // 2. Paratroop sticks newly descending into a sector.
        for (int i = 0; i < curr.Sectors.Count; i++)
        {
            OnlineLogisticsSectorState cs = curr.Sectors[i];
            if (cs.ActiveChuteCount == 0) continue;
            if (!TryFindSectorState(prev.Sectors, cs.SectorId, out OnlineLogisticsSectorState ps)
                || ps.ActiveChuteCount == 0)
            {
                return LocalizationService.Tr(
                    "online.logistics.notify.chutes_deployed",
                    ResolveLogisticsSectorName(cs.SectorId),
                    cs.ActiveChuteCount);
            }
        }

        // 3. Supply bridge or rail corridor newly cut.
        for (int i = 0; i < curr.Links.Count; i++)
        {
            OnlineLogisticsLinkState cl = curr.Links[i];
            if (cl.Status is not (LogisticsLinkStatus.BridgeCut or LogisticsLinkStatus.RailCut)) continue;
            if (!TryFindLinkState(prev.Links, cl.Id, out OnlineLogisticsLinkState pl) || pl.Status != cl.Status)
            {
                string key = cl.Status == LogisticsLinkStatus.BridgeCut
                    ? "online.logistics.notify.bridge_cut"
                    : "online.logistics.notify.rail_cut";
                return LocalizationService.Tr(
                    key,
                    FormatLogisticsLinkName(cl.Id),
                    ReadyRoomPanel.FormatRemainingMmSs(cl.RepairRemainingS));
            }
        }

        // 4. Friendly airfield resupplied (readiness jumped >= 10%).
        string myCoalition = _client?.ActiveSortieCoalition ?? string.Empty;
        for (int i = 0; i < curr.Airfields.Count; i++)
        {
            OnlineLogisticsAirfield ca = curr.Airfields[i];
            if (!IsAirfieldFriendlyOrAny(ca.AirfieldId, myCoalition)) continue;
            if (TryFindAirfieldState(prev.Airfields, ca.AirfieldId, out OnlineLogisticsAirfield pa)
                && ca.ReadinessPercent >= pa.ReadinessPercent + 10)
            {
                string afName = _readyRoomPanel?.MapModel.GetFullAirfieldName(ca.AirfieldId) ?? ca.AirfieldId;
                return LocalizationService.Tr(
                    "online.logistics.notify.airfield_resupplied", afName, ca.ReadinessPercent);
            }
        }

        // 5. Sector softened to paratroop-droppable threshold (<= 35% garrison).
        for (int i = 0; i < curr.Sectors.Count; i++)
        {
            OnlineLogisticsSectorState cs = curr.Sectors[i];
            if (!cs.ParatroopDroppable) continue;
            if (!TryFindSectorState(prev.Sectors, cs.SectorId, out OnlineLogisticsSectorState ps)
                || !ps.ParatroopDroppable)
            {
                return LocalizationService.Tr(
                    "online.logistics.notify.sector_droppable",
                    ResolveLogisticsSectorName(cs.SectorId),
                    cs.GarrisonPercent);
            }
        }

        return null;
    }

    private string ResolveLogisticsSectorName(string sectorId)
    {
        OnlineFrontlinePacket? frontline = _client?.LatestFrontline;
        if (frontline is not null)
        {
            for (int i = 0; i < frontline.Sectors.Count; i++)
            {
                if (string.Equals(frontline.Sectors[i].Id, sectorId, StringComparison.OrdinalIgnoreCase))
                {
                    return string.IsNullOrWhiteSpace(frontline.Sectors[i].Name)
                        ? sectorId
                        : frontline.Sectors[i].Name;
                }
            }
        }

        return FormatLogisticsLinkName(sectorId);
    }

    private bool IsAirfieldFriendlyOrAny(string airfieldId, string coalition)
    {
        if (string.IsNullOrWhiteSpace(coalition) || _client?.LatestBriefing is not { } br)
        {
            return true;
        }

        for (int i = 0; i < br.Airfields.Count; i++)
        {
            if (string.Equals(br.Airfields[i].AirfieldId, airfieldId, StringComparison.OrdinalIgnoreCase))
            {
                return string.Equals(br.Airfields[i].Coalition, coalition, StringComparison.OrdinalIgnoreCase);
            }
        }

        return false;
    }

    private static bool TryFindLinkState(
        IReadOnlyList<OnlineLogisticsLinkState> list,
        string id,
        out OnlineLogisticsLinkState found)
    {
        for (int i = 0; i < list.Count; i++)
        {
            if (string.Equals(list[i].Id, id, StringComparison.OrdinalIgnoreCase))
            {
                found = list[i];
                return true;
            }
        }

        found = default;
        return false;
    }

    private static bool TryFindAirfieldState(
        IReadOnlyList<OnlineLogisticsAirfield> list,
        string airfieldId,
        out OnlineLogisticsAirfield found)
    {
        for (int i = 0; i < list.Count; i++)
        {
            if (string.Equals(list[i].AirfieldId, airfieldId, StringComparison.OrdinalIgnoreCase))
            {
                found = list[i];
                return true;
            }
        }

        found = default;
        return false;
    }

    private static bool TryFindSectorState(
        IReadOnlyList<OnlineLogisticsSectorState> list,
        string sectorId,
        out OnlineLogisticsSectorState found)
    {
        for (int i = 0; i < list.Count; i++)
        {
            if (string.Equals(list[i].SectorId, sectorId, StringComparison.OrdinalIgnoreCase))
            {
                found = list[i];
                return true;
            }
        }

        found = default;
        return false;
    }

    private void PopulateStandaloneLogisticsForScreenshot(OperationDefinition op, OnlineMissionDirector director)
    {
        if (_readyRoomPanel is null)
        {
            return;
        }

        director.CampaignMode = OnlineCampaignMode.Dynamic;
        var logistics = new OnlineLogisticsModel(op, director.SpawnSlots);
        logistics.SyncFromDirector(director);
        logistics.NotifyBridgeCut("caen-orne-bridge");
        logistics.NotifyConvoyLaunched("allies-carentan-cotentin-road", 600.0);
        logistics.ApplyAirfieldDamage("alg-b3-sainte-croix", 42.0);
        director.SetSectorGarrisonStrength("caen-sector", 28.0);
        logistics.Tick(1.0, director.Planeset);
        _readyRoomPanel.UpdateLogistics(logistics.BuildLogisticsPacket(director));
    }

    internal static string FormatLogisticsStatus(LogisticsLinkStatus status) => status switch
    {
        LogisticsLinkStatus.DepotDamaged => LocalizationService.Tr("online.logistics.status.depot_damaged"),
        LogisticsLinkStatus.BridgeCut => LocalizationService.Tr("online.logistics.status.bridge_cut"),
        LogisticsLinkStatus.RailCut => LocalizationService.Tr("online.logistics.status.rail_cut"),
        LogisticsLinkStatus.ConvoyEnRoute => LocalizationService.Tr("online.logistics.status.convoy_en_route"),
        _ => LocalizationService.Tr("online.logistics.status.intact"),
    };

    internal static string FormatCorridorKind(LogisticsCorridorKind kind) => kind switch
    {
        LogisticsCorridorKind.Rail => LocalizationService.Tr("online.logistics.corridor.rail"),
        LogisticsCorridorKind.Sea => LocalizationService.Tr("online.logistics.corridor.sea"),
        _ => LocalizationService.Tr("online.logistics.corridor.road"),
    };

    internal static string FormatLogisticsLinkName(string slug)
    {
        if (string.IsNullOrWhiteSpace(slug)) return string.Empty;
        string[] parts = slug.Split('-', StringSplitOptions.RemoveEmptyEntries);
        int start = parts.Length > 2 && (parts[0].Equals("allies", StringComparison.OrdinalIgnoreCase)
            || parts[0].Equals("axis", StringComparison.OrdinalIgnoreCase)) ? 1 : 0;
        int end = parts.Length - start > 1 && (parts[^1].Equals("road", StringComparison.OrdinalIgnoreCase)
            || parts[^1].Equals("rail", StringComparison.OrdinalIgnoreCase)
            || parts[^1].Equals("sea", StringComparison.OrdinalIgnoreCase)) ? parts.Length - 1 : parts.Length;
        for (int i = start; i < end; i++) parts[i] = char.ToUpperInvariant(parts[i][0]) + parts[i][1..];
        return string.Join(' ', parts, start, end - start);
    }
}
