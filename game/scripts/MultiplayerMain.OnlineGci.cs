using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;

namespace IronSkies.Game;

/// <summary>
/// Client-side Radar-Driven GCI radio callout handler and coarse fading sector-alert tracker
/// (ADR-0063 / Spec 0128). Maps <see cref="OnlineGciVectorPacket"/> (<c>TypeGciVector = 51</c>)
/// to the 4 localized <see cref="RadioMessageId"/> entries via <see cref="RadioCommsService"/>
/// and feeds strictly coarse sector alert rings (never real-time enemy GPS pins or HUD markers)
/// into <see cref="KneeboardMapPanel"/> and <see cref="ReadyRoomPanel"/>.
/// </summary>
public sealed partial class MultiplayerMain : Node3D
{
    private const int MaxActiveGciAlerts = 16;
    private const double DefaultGciVectorAlertSeconds = 45.0;
    private const double DefaultGciRadarLostAlertSeconds = 60.0;
    private const double DefaultGciCoarseRadiusKm = 22.0;

    private static readonly string[] GciOctantLocaleKeys =
    [
        "online.gci.octant.n",
        "online.gci.octant.ne",
        "online.gci.octant.e",
        "online.gci.octant.se",
        "online.gci.octant.s",
        "online.gci.octant.sw",
        "online.gci.octant.w",
        "online.gci.octant.nw",
    ];

    private readonly List<OnlineGciSectorAlert> _onlineGciAlerts = new(MaxActiveGciAlerts);
    private AudioStreamPlayer? _gciVoicePlayer;
    private double _gciClockSeconds;
    private double _gciUiRefreshAccum;

    private void ClearOnlineGciAlerts()
    {
        _onlineGciAlerts.Clear();
        _readyRoomPanel?.UpdateGciAlerts(_onlineGciAlerts);
        _mpKneeboardPanel?.SetOnlineOperationOverlay(
            _client?.LatestFrontline, _client?.LatestObjectives, _client?.ActiveSortieCoalition, _onlineGciAlerts);
    }

    private void OnClientGciVector(OnlineGciVectorPacket packet)
    {
        if (packet is null)
        {
            return;
        }

        OnlineGciCalloutKind kind = ResolveGciCalloutKind(packet.RadioMessageId);
        if (kind == OnlineGciCalloutKind.None)
        {
            return;
        }

        ResolveCoarseGciSector(
            packet.SectorId,
            out string sectorId,
            out string sectorName,
            out double sectorLat,
            out double sectorLon,
            out double sectorRadiusKm,
            out bool hasGeo);

        string sectorTag = string.IsNullOrWhiteSpace(sectorId) ? "ao" : sectorId;
        GD.Print(string.Create(CultureInfo.InvariantCulture,
            $"[online-gci] kind={kind} sector={sectorTag} bearing={packet.BearingDeg:000} " +
            $"rangeKm={packet.RangeKm} angels={packet.AltitudeAngels} size={packet.ContactSize}"));

        RadioCommsEntry radioEntry = EmitLocalizedGciRadio(kind, packet, sectorName);

        if (!_headlessClient)
        {
            if (_localSim is not null && !string.IsNullOrWhiteSpace(radioEntry.FormattedText))
            {
                ShowHeadTrackStatus(radioEntry.FormattedText, 7.5);
            }

            TryPlayGciVoiceClip(radioEntry.VoiceClipPath);
        }

        if (hasGeo)
        {
            double duration = kind == OnlineGciCalloutKind.RadarLost
                ? DefaultGciRadarLostAlertSeconds
                : DefaultGciVectorAlertSeconds;
            var alert = new OnlineGciSectorAlert(
                sectorId,
                sectorName,
                sectorLat,
                sectorLon,
                sectorRadiusKm,
                kind,
                packet.BearingDeg,
                packet.RangeKm,
                packet.AltitudeAngels,
                packet.HeadingOctant,
                packet.ContactSize,
                duration,
                duration);
            UpsertGciSectorAlert(in alert);
            PushGciAlertsToOverlays();
        }
    }

    private void TickOnlineGciClient(double delta)
    {
        if (delta <= 0.0)
        {
            return;
        }

        _gciClockSeconds += delta;
        if (_onlineGciAlerts.Count == 0)
        {
            return;
        }

        bool changed = false;
        for (int i = _onlineGciAlerts.Count - 1; i >= 0; i--)
        {
            OnlineGciSectorAlert cur = _onlineGciAlerts[i];
            double nextRem = cur.RemainingSeconds - delta;
            if (nextRem <= 0.0)
            {
                _onlineGciAlerts.RemoveAt(i);
                changed = true;
            }
            else
            {
                _onlineGciAlerts[i] = cur with { RemainingSeconds = nextRem };
            }
        }

        _gciUiRefreshAccum += delta;
        if (changed || _gciUiRefreshAccum >= 0.20)
        {
            _gciUiRefreshAccum = 0.0;
            PushGciAlertsToOverlays();
        }
    }

    private RadioCommsEntry EmitLocalizedGciRadio(
        OnlineGciCalloutKind kind,
        OnlineGciVectorPacket packet,
        string sectorName)
    {
        double simTime = _localSim is not null ? _tick * PhysicsDt : _gciClockSeconds;
        switch (kind)
        {
            case OnlineGciCalloutKind.BanditVector:
                return RadioCommsService.Emit(
                    simTime,
                    RadioMessageId.GciBanditVector,
                    FormatGciRaidSize(packet.ContactSize),
                    string.Create(CultureInfo.InvariantCulture, $"{packet.BearingDeg:000}"),
                    packet.RangeKm.ToString(CultureInfo.InvariantCulture),
                    packet.AltitudeAngels.ToString(CultureInfo.InvariantCulture),
                    FormatGciHeadingOctant(packet.HeadingOctant),
                    sectorName);

            case OnlineGciCalloutKind.BomberRaid:
                return RadioCommsService.Emit(
                    simTime,
                    RadioMessageId.GciBomberRaid,
                    FormatGciRaidSize(packet.ContactSize),
                    string.Create(CultureInfo.InvariantCulture, $"{packet.BearingDeg:000}"),
                    packet.RangeKm.ToString(CultureInfo.InvariantCulture),
                    packet.AltitudeAngels.ToString(CultureInfo.InvariantCulture),
                    FormatGciHeadingOctant(packet.HeadingOctant),
                    sectorName);

            case OnlineGciCalloutKind.RadarLost:
                return RadioCommsService.Emit(simTime, RadioMessageId.GciRadarLost, sectorName);

            default:
                return RadioCommsService.Emit(simTime, RadioMessageId.GciTaskAssigned, sectorName);
        }
    }

    private void TryPlayGciVoiceClip(string? resVoicePath)
    {
        if (string.IsNullOrEmpty(resVoicePath) || !ResourceLoader.Exists(resVoicePath))
        {
            return;
        }

        AudioStream? stream = GD.Load<AudioStream>(resVoicePath);
        if (stream is null)
        {
            return;
        }

        if (_gciVoicePlayer is null)
        {
            _gciVoicePlayer = new AudioStreamPlayer { Name = "OnlineGciVoicePlayer" };
            AddChild(_gciVoicePlayer);
        }

        _gciVoicePlayer.Stream = stream;
        _gciVoicePlayer.Play();
    }

    private void UpsertGciSectorAlert(in OnlineGciSectorAlert alert)
    {
        for (int i = 0; i < _onlineGciAlerts.Count; i++)
        {
            OnlineGciSectorAlert existing = _onlineGciAlerts[i];
            if (existing.Kind == alert.Kind
                && string.Equals(existing.SectorId, alert.SectorId, StringComparison.OrdinalIgnoreCase))
            {
                _onlineGciAlerts[i] = alert;
                return;
            }
        }

        if (_onlineGciAlerts.Count >= MaxActiveGciAlerts)
        {
            _onlineGciAlerts.RemoveAt(0);
        }

        _onlineGciAlerts.Add(alert);
    }

    private void PushGciAlertsToOverlays()
    {
        if (_headlessClient)
        {
            return;
        }

        _readyRoomPanel?.UpdateGciAlerts(_onlineGciAlerts);
        _mpKneeboardPanel?.SetOnlineOperationOverlay(
            _client?.LatestFrontline, _client?.LatestObjectives, _client?.ActiveSortieCoalition, _onlineGciAlerts);
    }

    private void ResolveCoarseGciSector(
        string? rawSectorId,
        out string sectorId,
        out string sectorName,
        out double lat,
        out double lon,
        out double radiusKm,
        out bool hasGeo)
    {
        sectorId = (rawSectorId ?? string.Empty).Trim();
        sectorName = sectorId.Length > 0 ? sectorId : "AO";
        lat = 0.0;
        lon = 0.0;
        radiusKm = DefaultGciCoarseRadiusKm;
        hasGeo = false;

        OnlineFrontlinePacket? frontline = _client?.LatestFrontline;
        if (frontline is not null && sectorId.Length > 0)
        {
            for (int i = 0; i < frontline.Sectors.Count; i++)
            {
                OnlineFrontlineSector s = frontline.Sectors[i];
                if (string.Equals(s.Id, sectorId, StringComparison.OrdinalIgnoreCase))
                {
                    sectorName = string.IsNullOrWhiteSpace(s.Name) ? s.Id : s.Name;
                    lat = s.Lat;
                    lon = s.Lon;
                    radiusKm = Math.Clamp(s.RadiusKm, 12.0, 45.0);
                    hasGeo = true;
                    return;
                }
            }
        }

        if (_client?.LatestBriefing is { } br)
        {
            lat = 0.5 * (br.AoBounds.MinLat + br.AoBounds.MaxLat);
            lon = 0.5 * (br.AoBounds.MinLon + br.AoBounds.MaxLon);
            radiusKm = DefaultGciCoarseRadiusKm;
            hasGeo = true;
        }
    }

    internal static OnlineGciCalloutKind ResolveGciCalloutKind(uint wireRadioMessageId) => wireRadioMessageId switch
    {
        (uint)OnlineGciCalloutKind.BanditVector or (uint)RadioMessageId.GciBanditVector => OnlineGciCalloutKind.BanditVector,
        (uint)OnlineGciCalloutKind.BomberRaid or (uint)RadioMessageId.GciBomberRaid => OnlineGciCalloutKind.BomberRaid,
        (uint)OnlineGciCalloutKind.RadarLost or (uint)RadioMessageId.GciRadarLost => OnlineGciCalloutKind.RadarLost,
        (uint)OnlineGciCalloutKind.TaskAssigned or (uint)RadioMessageId.GciTaskAssigned => OnlineGciCalloutKind.TaskAssigned,
        _ => OnlineGciCalloutKind.None,
    };

    private static string FormatGciRaidSize(byte contactSize) => OnlineGciDirector.ClassifyRaidSize(contactSize) switch
    {
        GciRaidSize.Single => LocalizationService.Tr("online.gci.size.single"),
        GciRaidSize.Flight => LocalizationService.Tr("online.gci.size.flight", contactSize),
        GciRaidSize.LargeFormation => LocalizationService.Tr("online.gci.size.large_formation", contactSize),
        _ => LocalizationService.Tr("online.gci.size.unknown"),
    };

    private static string FormatGciHeadingOctant(byte headingOctant) =>
        LocalizationService.Tr(GciOctantLocaleKeys[headingOctant & 7]);
}
