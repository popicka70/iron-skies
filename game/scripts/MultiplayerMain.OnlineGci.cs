using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Client-side Radar-Driven GCI &amp; Action Radio callout handler, synthesized WW2 VHF radio cue,
/// on-demand <c>RequestVector</c> hotkey, and coarse fading sector-alert tracker
/// (ADR-0063 / Spec 0128 / Spec 0147). Maps <see cref="OnlineGciVectorPacket"/>
/// (<c>TypeGciVector = 51</c>) to localized <see cref="RadioMessageId"/> entries rendered in
/// the dedicated <see cref="HudRadioFeedPanel"/> (never clobbered by status toasts) and feeds
/// strictly coarse sector alert rings (never enemy GPS pins or HUD markers) into the maps.
/// </summary>
public sealed partial class MultiplayerMain : Node3D
{
    private const int MaxActiveGciAlerts = 16;
    private const double DefaultGciVectorAlertSeconds = 45.0;
    private const double DefaultGciRadarLostAlertSeconds = 60.0;
    private const double DefaultGciCoarseRadiusKm = 22.0;
    private const double ClientVectorRequestCooldownSeconds = 8.0;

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
    private AudioStreamWav? _vhfCueAdvisoryWav;
    private AudioStreamWav? _vhfCueUrgentWav;
    private AudioStreamWav? _vhfCuePilotKeyWav;
    private double _gciClockSeconds;
    private double _gciUiRefreshAccum;
    private double _vectorRequestCooldownS;
    private bool _prevVectorRequestKey;

    private void ClearOnlineGciAlerts()
    {
        _onlineGciAlerts.Clear();
        _radioFeedPanel?.Clear();
        _mpKneeboardPanel?.ClearRadioLog();
        _readyRoomPanel?.UpdateGciAlerts(_onlineGciAlerts);
        _mpKneeboardPanel?.SetOnlineOperationOverlay(
            _client?.LatestFrontline, _client?.LatestObjectives, _client?.ActiveSortieCoalition, _onlineGciAlerts);
    }

    private void ReadMpRadioVectorControls()
    {
        if (_client is null || !_client.IsOnlineOpsSession || _localSim is null || _headlessClient)
        {
            _prevVectorRequestKey = false;
            return;
        }

        bool down = FlightInput.Pressed(FlightAction.RadioRequestVector)
            || HotasInput.Pressed(HotasButton.RadioRequestVector);
        if (down && !_prevVectorRequestKey)
        {
            RequestOnlineActionVectorFromCockpit();
        }

        _prevVectorRequestKey = down;
    }

    private void RequestOnlineActionVectorFromCockpit()
    {
        if (_client is null || !_client.IsOnlineOpsSession || _localSim is null)
            return;
        if (_vectorRequestCooldownS > 0.0)
            return;

        _vectorRequestCooldownS = ClientVectorRequestCooldownSeconds;
        _client.SendRequestVector();

        double simTime = _tick * PhysicsDt;
        string station = LocalizationService.Tr("radio.speaker.gci");
        string callsign = !string.IsNullOrWhiteSpace(GameSettings.PlayerCallsign)
            ? GameSettings.PlayerCallsign
            : LocalizationService.Tr("radio.speaker.pilot");
        RadioCommsEntry pilotCall = RadioCommsService.Emit(simTime, RadioMessageId.PilotRequestVectors, station, callsign);
        if (!_headlessClient)
        {
            _radioFeedPanel?.PushMessage(
                LocalizationService.Tr("online.radio.tag_pilot"),
                pilotCall.FormattedText,
                RadioFeedAccent.Pilot,
                durationSeconds: 5.5);
            TryPlaySynthesizedVhfCue(RadioFeedAccent.Pilot);
        }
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
        bool isRadarGciKind = kind is OnlineGciCalloutKind.BanditVector
            or OnlineGciCalloutKind.BomberRaid
            or OnlineGciCalloutKind.RadarLost
            or OnlineGciCalloutKind.TaskAssigned;
        string logPrefix = isRadarGciKind ? "[online-gci]" : "[online-radio-guide]";
        GD.Print(string.Create(CultureInfo.InvariantCulture,
            $"{logPrefix} kind={kind} sector={sectorTag} bearing={packet.BearingDeg:000} " +
            $"rangeKm={packet.RangeKm} angels={packet.AltitudeAngels} size={packet.ContactSize}"));

        RadioCommsEntry radioEntry = EmitLocalizedGciRadio(kind, packet, sectorName);

        // Compute static WW2 grease-pencil reported zone from quantized radio bearing & range when spawned.
        bool hasReportedPoint = false;
        double reportedLat = sectorLat;
        double reportedLon = sectorLon;
        if (kind != OnlineGciCalloutKind.RadarLost && _localGlobe is { } lg && packet.RangeKm > 0)
        {
            double pilotLat = lg.PositionMsl.Latitude / GlobeGeodesy.Degrees;
            double pilotLon = lg.PositionMsl.Longitude / GlobeGeodesy.Degrees;
            hasReportedPoint = OnlineRadioGuidanceFormatter.TryProjectReportedPoint(
                pilotLat, pilotLon, packet.BearingDeg, packet.RangeKm, out reportedLat, out reportedLon);
        }

        if (!_headlessClient)
        {
            if (_localSim is not null && !string.IsNullOrWhiteSpace(radioEntry.FormattedText))
            {
                RadioFeedAccent accent = AccentForCalloutKind(kind);
                string tag = TagForCalloutKind(kind);
                if (_radioFeedPanel is not null)
                {
                    _radioFeedPanel.PushMessage(tag, radioEntry.FormattedText, accent);
                }
                else
                {
                    ShowHeadTrackStatus(radioEntry.FormattedText, 7.5);
                }

                double focusLat = hasReportedPoint ? reportedLat : sectorLat;
                double focusLon = hasReportedPoint ? reportedLon : sectorLon;
                _mpKneeboardPanel?.PushRadioLogEntry(new NavRadioLogEntry(
                    _tick * PhysicsDt,
                    tag,
                    radioEntry.FormattedText,
                    kind,
                    sectorId,
                    sectorName,
                    focusLat,
                    focusLon,
                    hasGeo || hasReportedPoint,
                    packet.BearingDeg,
                    packet.RangeKm));
            }

            if (!TryPlayGciVoiceClip(radioEntry.VoiceClipPath))
            {
                TryPlaySynthesizedVhfCue(AccentForCalloutKind(kind));
            }
        }

        if (hasGeo || hasReportedPoint)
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
                duration,
                reportedLat,
                reportedLon,
                hasReportedPoint);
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
        if (_vectorRequestCooldownS > 0.0)
        {
            _vectorRequestCooldownS = Math.Max(0.0, _vectorRequestCooldownS - delta);
        }

        if (!_headlessClient && _radioFeedPanel is not null)
        {
            bool hoodedEyepiece = _cameraMode == CameraMode.Bombardier && _mpBombardierEyepiece;
            bool canShowRadio = _hasWelcome
                && _localSim is not null
                && _hudVisible
                && !hoodedEyepiece
                && !_inGameMenu.IsOpen
                && !GetTree().Paused
                && !IsOnlineOpsUiOpen();
            _radioFeedPanel.Tick(
                delta,
                canShowRadio,
                GameSettings.HudScale,
                GameSettings.UiTextScale,
                GetViewport().GetVisibleRect().Size,
                GameSettings.ColorVision,
                GameSettings.HudHighContrast);
        }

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
        bool hasLivePilot = _localSim is not null;
        double pilotHeadingDeg = 0.0;
        double pilotAltM = 0.0;
        if (_localSim is not null)
        {
            pilotHeadingDeg = _localGlobe is { } gf
                ? HudCompassModel.WrapDegrees(gf.TrueHeading / GlobeGeodesy.Degrees)
                : HudCompassModel.HeadingDegreesFromEnuOrientation(_localSim.State.Orientation);
            pilotAltM = _localSim.State.AltitudeMeters;
        }

        string steerStr = OnlineRadioGuidanceFormatter.FormatSteerToken(
            packet.BearingDeg, pilotHeadingDeg, hasLivePilot, static (k, a) => LocalizationService.TrArgs(k, a));
        string altStr = OnlineRadioGuidanceFormatter.FormatAltitudeToken(
            packet.AltitudeAngels, pilotAltM, hasLivePilot, static (k, a) => LocalizationService.TrArgs(k, a));
        string rngStr = packet.RangeKm.ToString(CultureInfo.InvariantCulture);

        switch (kind)
        {
            case OnlineGciCalloutKind.BanditVector:
                return RadioCommsService.Emit(
                    simTime,
                    RadioMessageId.GciBanditVector,
                    FormatGciRaidSize(packet.ContactSize),
                    steerStr,
                    rngStr,
                    altStr,
                    FormatGciHeadingOctant(packet.HeadingOctant),
                    sectorName);

            case OnlineGciCalloutKind.BomberRaid:
                return RadioCommsService.Emit(
                    simTime,
                    RadioMessageId.GciBomberRaid,
                    FormatGciRaidSize(packet.ContactSize),
                    steerStr,
                    rngStr,
                    altStr,
                    FormatGciHeadingOctant(packet.HeadingOctant),
                    sectorName);

            case OnlineGciCalloutKind.ActionVector:
                return RadioCommsService.Emit(
                    simTime,
                    RadioMessageId.GciActionVector,
                    FormatGciRaidSize(packet.ContactSize),
                    steerStr,
                    rngStr,
                    altStr,
                    FormatGciHeadingOctant(packet.HeadingOctant),
                    sectorName);

            case OnlineGciCalloutKind.StrikeVector:
                return RadioCommsService.Emit(simTime, RadioMessageId.GciStrikeVector, steerStr, rngStr, sectorName);

            case OnlineGciCalloutKind.SupplyVector:
                return RadioCommsService.Emit(simTime, RadioMessageId.GciSupplyVector, steerStr, rngStr, sectorName);

            case OnlineGciCalloutKind.PatrolVector:
                return RadioCommsService.Emit(simTime, RadioMessageId.GciPatrolVector, steerStr, rngStr, sectorName);

            case OnlineGciCalloutKind.RadarLost:
                return RadioCommsService.Emit(simTime, RadioMessageId.GciRadarLost, sectorName);

            default:
                return RadioCommsService.Emit(simTime, RadioMessageId.GciTaskAssigned, sectorName);
        }
    }

    private bool TryPlayGciVoiceClip(string? resVoicePath)
    {
        if (string.IsNullOrEmpty(resVoicePath) || !ResourceLoader.Exists(resVoicePath))
        {
            return false;
        }

        AudioStream? stream = GD.Load<AudioStream>(resVoicePath);
        if (stream is null)
        {
            return false;
        }

        EnsureGciVoicePlayer();
        _gciVoicePlayer!.VolumeDb = -4.0f;
        _gciVoicePlayer.Stream = stream;
        _gciVoicePlayer.Play();
        return true;
    }

    private void TryPlaySynthesizedVhfCue(RadioFeedAccent accent)
    {
        if (_headlessClient || _serverMode || DisplayServer.GetName() == "headless")
            return;

        AudioStreamWav wav = accent switch
        {
            RadioFeedAccent.Warning => _vhfCueUrgentWav ??= BuildVhfRadioCueWav(urgent: true, pilotKey: false),
            RadioFeedAccent.Pilot => _vhfCuePilotKeyWav ??= BuildVhfRadioCueWav(urgent: false, pilotKey: true),
            _ => _vhfCueAdvisoryWav ??= BuildVhfRadioCueWav(urgent: false, pilotKey: false),
        };

        EnsureGciVoicePlayer();
        _gciVoicePlayer!.VolumeDb = accent == RadioFeedAccent.Pilot ? -18.0f : -13.0f;
        _gciVoicePlayer.Stream = wav;
        _gciVoicePlayer.Play();
    }

    private void EnsureGciVoicePlayer()
    {
        if (_gciVoicePlayer is not null) return;
        _gciVoicePlayer = new AudioStreamPlayer { Name = "OnlineGciVoicePlayer" };
        AddChild(_gciVoicePlayer);
    }

    private static AudioStreamWav BuildVhfRadioCueWav(bool urgent, bool pilotKey)
    {
        const int sampleRate = 22050;
        double durationS = pilotKey ? 0.085 : (urgent ? 0.22 : 0.145);
        int sampleCount = (int)(sampleRate * durationS);
        byte[] pcm = new byte[sampleCount * 2];
        uint rng = urgent ? 0x6C1A551Du : (pilotKey ? 0x7107A123u : 0x52AD1099u);
        double lpNoise = 0.0;

        for (int i = 0; i < sampleCount; i++)
        {
            double t = (double)i / sampleRate;
            rng = rng * 1664525u + 1013904223u;
            double white = ((rng >> 9) / 4194304.0) - 1.0;
            lpNoise = lpNoise * 0.72 + white * 0.28;

            double env = 1.0;
            if (t < 0.012) env = t / 0.012;
            else if (t > durationS - 0.025) env = Math.Max(0.0, (durationS - t) / 0.025);

            double squelch = lpNoise * 0.24 * env;
            double tone = 0.0;
            if (!pilotKey)
            {
                if (urgent)
                {
                    bool secondPip = t >= 0.105 && t <= 0.185;
                    bool firstPip = t >= 0.015 && t <= 0.085;
                    if (firstPip) tone = Math.Sin(2.0 * Math.PI * 880.0 * t) * 0.26;
                    else if (secondPip) tone = Math.Sin(2.0 * Math.PI * 1046.5 * t) * 0.28;
                }
                else if (t >= 0.018 && t <= 0.11)
                {
                    tone = Math.Sin(2.0 * Math.PI * 820.0 * t) * 0.22;
                }
            }

            double sample = Math.Clamp((squelch + tone) * env, -0.95, 0.95);
            short s16 = (short)(sample * 32767.0);
            pcm[i * 2] = (byte)(s16 & 0xFF);
            pcm[i * 2 + 1] = (byte)((s16 >> 8) & 0xFF);
        }

        return new AudioStreamWav
        {
            Format = AudioStreamWav.FormatEnum.Format16Bits,
            MixRate = sampleRate,
            Stereo = false,
            Data = pcm,
        };
    }

    private static RadioFeedAccent AccentForCalloutKind(OnlineGciCalloutKind kind) => kind switch
    {
        OnlineGciCalloutKind.BomberRaid or OnlineGciCalloutKind.RadarLost => RadioFeedAccent.Warning,
        OnlineGciCalloutKind.StrikeVector or OnlineGciCalloutKind.SupplyVector or OnlineGciCalloutKind.TaskAssigned => RadioFeedAccent.Objective,
        _ => RadioFeedAccent.Advisory,
    };

    private static string TagForCalloutKind(OnlineGciCalloutKind kind) => kind switch
    {
        OnlineGciCalloutKind.StrikeVector or OnlineGciCalloutKind.SupplyVector or OnlineGciCalloutKind.PatrolVector or OnlineGciCalloutKind.TaskAssigned =>
            LocalizationService.Tr("online.radio.tag_ops"),
        _ => LocalizationService.Tr("online.radio.tag_gci"),
    };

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

        OnlineBriefingPacket? briefing = _client?.LatestBriefing;
        if (briefing is not null && sectorId.Length > 0)
        {
            for (int i = 0; i < briefing.Airfields.Count; i++)
            {
                OnlineBriefingAirfield af = briefing.Airfields[i];
                if (string.Equals(af.AirfieldId, sectorId, StringComparison.OrdinalIgnoreCase))
                {
                    sectorName = _readyRoomPanel?.MapModel.GetFullAirfieldName(af.AirfieldId) ?? FormatLogisticsLinkName(af.AirfieldId);
                    lat = af.Lat;
                    lon = af.Lon;
                    radiusKm = 16.0;
                    hasGeo = true;
                    return;
                }
            }
        }

        if (briefing is not null)
        {
            lat = 0.5 * (briefing.AoBounds.MinLat + briefing.AoBounds.MaxLat);
            lon = 0.5 * (briefing.AoBounds.MinLon + briefing.AoBounds.MaxLon);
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
        (uint)OnlineGciCalloutKind.ActionVector or (uint)RadioMessageId.GciActionVector => OnlineGciCalloutKind.ActionVector,
        (uint)OnlineGciCalloutKind.StrikeVector or (uint)RadioMessageId.GciStrikeVector => OnlineGciCalloutKind.StrikeVector,
        (uint)OnlineGciCalloutKind.SupplyVector or (uint)RadioMessageId.GciSupplyVector => OnlineGciCalloutKind.SupplyVector,
        (uint)OnlineGciCalloutKind.PatrolVector or (uint)RadioMessageId.GciPatrolVector => OnlineGciCalloutKind.PatrolVector,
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
