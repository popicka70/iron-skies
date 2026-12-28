using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Threading;
using Godot;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;

namespace IronSkies.Game.Net;

/// <summary>Dedicated server security &amp; bounded rolling log configuration (Spec 0144).</summary>
public sealed record ServerSecurityConfig
{
    public ServerIngressConfig Ingress { get; init; } = new();
    public ServerRollingLogConfig? RollingLog { get; init; }
}

public sealed partial class NetworkServer
{
    private const double SecurityPruneIntervalSeconds = 30.0;
    private const double SecurityHealthLogIntervalSeconds = 300.0;
    private const int MaxAutoBansInAdminState = 64;

    internal ServerSecurityConfig? SecurityConfig { get; set; }

    private ServerIngressGuard _ingressGuard = new();
    private ServerRollingLogger? _rollingLogger;
    private SemaphoreSlim? _oidcValidateSemaphore;
    private double _securityPruneAccum;
    private double _securityHealthAccum;
    private bool _securityProcessExitHooked;
    private string _autoBanStorePath = string.Empty;

    private static long CurrentUnixSeconds() => DateTimeOffset.UtcNow.ToUnixTimeSeconds();

    private void InitSecurity(int port)
    {
        ServerSecurityConfig cfg = SecurityConfig ?? new ServerSecurityConfig();
        var invalidTrusted = new List<string>();
        _ingressGuard = new ServerIngressGuard(cfg.Ingress, invalidTrusted);
        for (int i = 0; i < invalidTrusted.Count; i++)
        {
            GD.PushWarning($"[security] Ignoring invalid --trusted-ip entry '{invalidTrusted[i]}'.");
        }

        _oidcValidateSemaphore?.Dispose();
        int maxOidcConc = Math.Clamp(cfg.Ingress.MaxConcurrentOidcValidations, 1, 32);
        _oidcValidateSemaphore = new SemaphoreSlim(maxOidcConc, maxOidcConc);

        _rollingLogger?.Dispose();
        _rollingLogger = null;
        if (cfg.RollingLog is not null && !string.IsNullOrWhiteSpace(cfg.RollingLog.LogDirectory))
        {
            try
            {
                _rollingLogger = new ServerRollingLogger(cfg.RollingLog);
            }
            catch (Exception ex)
            {
                GD.PushError($"[security] Failed to initialize rolling logger in '{cfg.RollingLog.LogDirectory}': {ex.Message}");
            }
        }

        _autoBanStorePath = ResolveAutoBanPersistencePath(cfg);
        long now = CurrentUnixSeconds();
        if (!string.IsNullOrEmpty(_autoBanStorePath))
        {
            try
            {
                if (_ingressGuard.LoadPersistedAutoBans(_autoBanStorePath, now))
                {
                    int active = _ingressGuard.GetActiveAutoBans(now).Count;
                    GD.Print($"[security] Restored {active} active auto-ban(s) from '{_autoBanStorePath}'.");
                }
            }
            catch (Exception ex)
            {
                GD.PushWarning($"[security] Could not load persisted auto-bans from '{_autoBanStorePath}': {ex.Message}");
            }
        }

        if (!_securityProcessExitHooked)
        {
            _securityProcessExitHooked = true;
            AppDomain.CurrentDomain.ProcessExit += OnSecurityProcessExit;
        }

        _securityPruneAccum = 0.0;
        _securityHealthAccum = 0.0;

        string logLabel = _rollingLogger is null ? "disabled" : _rollingLogger.LogDirectory;
        GD.Print(string.Create(
            CultureInfo.InvariantCulture,
            $"[security] ingress={(cfg.Ingress.Enabled ? "on" : "off")} loopbackLimit={(cfg.Ingress.RateLimitLoopback ? "on" : "off")} trusted={cfg.Ingress.TrustedIps.Count} maxPending={cfg.Ingress.MaxGlobalPending} maxOidcConc={maxOidcConc} logDir={logLabel}"));

        LogServerEvent(
            "server_started",
            LogField.Int("port", port),
            LogField.Str("world", IsGlobe ? "globe" : "flat"),
            LogField.Str("auth", AuthModeLogLabel()),
            LogField.Str("operation", _onlineDirector?.Operation.Id ?? "free-flight"),
            LogField.Str("play_mode", _onlineDirector is not null
                ? OnlineMissionModeHelpers.FormatPlayMode(_onlineDirector.PlayMode)
                : "free-flight"));
    }

    private void ShutdownSecurity()
    {
        if (_securityProcessExitHooked)
        {
            _securityProcessExitHooked = false;
            AppDomain.CurrentDomain.ProcessExit -= OnSecurityProcessExit;
        }

        long now = CurrentUnixSeconds();
        TryPersistAutoBans(now, force: false);
        LogServerEvent(
            "server_stopped",
            LogField.Int("players", TotalConnectedPlayerCount),
            LogField.Int("auto_bans_issued", _ingressGuard.TotalAutoBansIssued),
            LogField.Int("connects_rejected", _ingressGuard.TotalConnectsRejected),
            LogField.Int("packets_dropped", _ingressGuard.TotalPacketsDropped));

        _rollingLogger?.FlushAndClose(2000);
        _rollingLogger = null;
        _oidcValidateSemaphore?.Dispose();
        _oidcValidateSemaphore = null;
    }

    private void OnSecurityProcessExit(object? sender, EventArgs e)
    {
        try
        {
            TryPersistAutoBans(CurrentUnixSeconds(), force: false);
            _rollingLogger?.FlushAndClose(1500);
        }
        catch
        {
        }
    }

    private void TickSecurity(double delta)
    {
        _securityPruneAccum += delta;
        if (_securityPruneAccum >= SecurityPruneIntervalSeconds)
        {
            _securityPruneAccum = 0.0;
            long now = CurrentUnixSeconds();
            _ingressGuard.PruneExpired(now);
            TryPersistAutoBans(now, force: false);
        }

        if (_rollingLogger is null) return;
        _securityHealthAccum += delta;
        if (_securityHealthAccum >= SecurityHealthLogIntervalSeconds)
        {
            _securityHealthAccum = 0.0;
            long now = CurrentUnixSeconds();
            IngressMetricsSnapshot m = _ingressGuard.GetMetrics(now);
            double avgTick = _tickSamples > 0 ? _tickMsAccum / _tickSamples : 0.0;
            LogServerEvent(
                "health",
                LogField.Int("players_flying", _players.Count),
                LogField.Int("players_total", TotalConnectedPlayerCount),
                LogField.Int("pending", _pending.Count),
                LogField.Str("avg_tick_ms", avgTick.ToString("F2", CultureInfo.InvariantCulture)),
                LogField.Int("tracked_ips", m.TrackedIps),
                LogField.Int("active_auto_bans", m.ActiveAutoBans),
                LogField.Int("connects_rejected", m.TotalConnectsRejected),
                LogField.Int("packets_dropped", m.TotalPacketsDropped),
                LogField.Int("auto_bans_issued", m.TotalAutoBansIssued),
                LogField.Int("log_dropped", _rollingLogger.DroppedCount));
        }
    }

    private bool TryAdmitPeerSecurity(long peerId, string remoteIp)
    {
        long now = CurrentUnixSeconds();
        IngressDecision decision = _ingressGuard.EvaluateConnect(peerId, remoteIp, _pending.Count, now);
        if (decision.IsAllowed)
        {
            return true;
        }

        EmitIngressDecisionLogs(peerId, decision);
        if (decision.IssuedAutoBan)
        {
            TryPersistAutoBans(now, force: false);
        }

        // Silent immediate drop: zero reply packets (prevents UDP amplification) and zero ECDH keygen.
        _multiplayer.DisconnectPeer((int)peerId);
        return false;
    }

    private bool CheckIncomingPacketSecurity(long peerId, byte[] packet)
    {
        long now = CurrentUnixSeconds();
        IngressDecision decision = _ingressGuard.EvaluatePacket(peerId, packet, now);
        if (decision.IsAllowed)
        {
            return true;
        }

        EmitIngressDecisionLogs(peerId, decision);
        if (decision.ShouldDisconnect)
        {
            DropAbusivePeerSilently(peerId, now, decision.IssuedAutoBan);
        }

        return false;
    }

    private bool CheckCommandRateSecurity(long peerId, IngressCommandKind kind)
    {
        long now = CurrentUnixSeconds();
        IngressDecision decision = _ingressGuard.EvaluateCommand(peerId, kind, now);
        if (decision.IsAllowed)
        {
            return true;
        }

        EmitIngressDecisionLogs(peerId, decision);
        if (decision.ShouldDisconnect)
        {
            DropAbusivePeerSilently(peerId, now, decision.IssuedAutoBan);
        }

        return false;
    }

    private void RecordAuthFailureSecurity(long peerId, string remoteIp, bool isTokenExpired, string detail)
    {
        long now = CurrentUnixSeconds();
        string normIp = ServerIngressGuard.NormalizeIp(remoteIp);
        _rollingLogger?.LogSecurity(
            "auth_failure",
            normIp,
            LogField.Int("peer", peerId),
            LogField.Str("reason", detail));

        IngressDecision decision = _ingressGuard.RecordAuthFailure(peerId, remoteIp, isTokenExpired, now);
        if (decision.IssuedAutoBan)
        {
            EmitIngressDecisionLogs(peerId, decision);
            TryPersistAutoBans(now, force: false);
        }
    }

    private void PromotePeerSecurityStage(long peerId, IngressPeerStage stage) =>
        _ingressGuard.PromotePeerStage(peerId, stage);

    private void OnPeerDisconnectedSecurity(long peerId) =>
        _ingressGuard.OnPeerDisconnected(peerId);

    private void DropAbusivePeerSilently(long peerId, long nowUnix, bool persistBans)
    {
        _pending.Remove(peerId);
        _disconnectAt.Remove(peerId);
        CleanupOidcPending(peerId);
        OnPeerDisconnectedLivingWorld(peerId);
        OnOnlineOpsPeerDisconnected(peerId);
        if (RemovePeer(peerId, out _) && _players.Count > 0)
        {
            Broadcast();
        }
        else
        {
            CleanupOidcPeer(peerId);
        }

        _ingressGuard.OnPeerDisconnected(peerId);
        if (persistBans)
        {
            TryPersistAutoBans(nowUnix, force: false);
        }

        _multiplayer.DisconnectPeer((int)peerId);
    }

    private void EmitIngressDecisionLogs(long peerId, IngressDecision decision)
    {
        string reason = ServerIngressGuard.FormatReason(decision.Reason);
        if (decision.IssuedAutoBan)
        {
            GD.Print(string.Create(
                CultureInfo.InvariantCulture,
                $"[security] auto_ban ip={decision.NormalizedIp} reason={reason} offense={decision.OffenseCount} duration={decision.BanDurationSeconds}s peer={peerId}"));
            _rollingLogger?.LogSecurity(
                "auto_ban",
                decision.NormalizedIp,
                LogField.Str("reason", reason),
                LogField.Int("offense", decision.OffenseCount),
                LogField.Int("duration_s", decision.BanDurationSeconds),
                LogField.Int("expires_unix", decision.BanExpiresUnixSeconds),
                LogField.Int("peer", peerId),
                LogField.Int("suppressed", decision.SuppressedSinceLastLog));
            return;
        }

        if (!decision.ShouldLog) return;

        string evt = decision.Verdict == IngressVerdictKind.RejectConnection
            ? "connect_rejected"
            : "packet_dropped";
        GD.Print(string.Create(
            CultureInfo.InvariantCulture,
            $"[security] {evt} ip={decision.NormalizedIp} reason={reason} strikes={decision.StrikeCount} suppressed={decision.SuppressedSinceLastLog} peer={peerId}"));
        _rollingLogger?.LogSecurity(
            evt,
            decision.NormalizedIp,
            LogField.Str("reason", reason),
            LogField.Int("strikes", decision.StrikeCount),
            LogField.Int("suppressed", decision.SuppressedSinceLastLog),
            LogField.Int("peer", peerId));
    }

    private void LogServerEvent(string eventName, params LogField[] fields) =>
        _rollingLogger?.LogEvent(eventName, fields);

    private void LogSecurityModeration(
        string eventName, string? ip, string actorLabel, string target, string detail)
    {
        _rollingLogger?.LogSecurity(
            eventName,
            ip,
            LogField.Str("actor", actorLabel),
            LogField.Str("target", target),
            LogField.Str("detail", detail));
    }

    private bool TryHandleSecurityAdminConsoleCommand(string commandLine, out string output)
    {
        output = string.Empty;
        string trimmed = commandLine.Trim();
        if (string.Equals(trimmed, "security", StringComparison.OrdinalIgnoreCase))
        {
            long now = CurrentUnixSeconds();
            IngressMetricsSnapshot m = _ingressGuard.GetMetrics(now);
            output = string.Create(
                CultureInfo.InvariantCulture,
                $"security enabled={_ingressGuard.Config.Enabled} trackedIps={m.TrackedIps} activeAutoBans={m.ActiveAutoBans} pending={m.GlobalPendingPeers} connectsRejected={m.TotalConnectsRejected} packetsDropped={m.TotalPacketsDropped} autoBansIssued={m.TotalAutoBansIssued} logDir={(_rollingLogger?.LogDirectory ?? "disabled")}");
            return true;
        }

        if (string.Equals(trimmed, "autobans", StringComparison.OrdinalIgnoreCase))
        {
            long now = CurrentUnixSeconds();
            IReadOnlyList<ActiveAutoBanInfo> bans = _ingressGuard.GetActiveAutoBans(now);
            if (bans.Count == 0)
            {
                output = "Active auto-bans: none.";
                return true;
            }

            var sb = new System.Text.StringBuilder();
            sb.Append(FormattableString.Invariant($"Active auto-bans ({bans.Count}):"));
            for (int i = 0; i < bans.Count; i++)
            {
                ActiveAutoBanInfo b = bans[i];
                long rem = Math.Max(0L, b.ExpiresUnixSeconds - now);
                sb.Append(FormattableString.Invariant(
                    $"\n  ip={b.Ip} reason={b.Reason} offense={b.OffenseCount} remaining={rem}s"));
            }

            output = sb.ToString();
            return true;
        }

        if (trimmed.StartsWith("unban-auto ", StringComparison.OrdinalIgnoreCase))
        {
            string target = trimmed["unban-auto ".Length..].Trim();
            bool cleared = _ingressGuard.UnbanAutoIp(target);
            if (cleared)
            {
                TryPersistAutoBans(CurrentUnixSeconds(), force: true);
                LogSecurityModeration("auto_ban_cleared", target, "console", target, "cleared via console");
                output = $"Cleared auto-ban(s) for '{target}'.";
            }
            else
            {
                output = $"No active auto-ban matching '{target}'.";
            }

            return true;
        }

        return false;
    }

    private bool ClearAutoBanFromUnbanTarget(string target, string actorLabel)
    {
        string clean = (target ?? string.Empty).Trim();
        if (clean.StartsWith("auto:", StringComparison.OrdinalIgnoreCase))
        {
            clean = clean["auto:".Length..].Trim();
        }

        if (!_ingressGuard.UnbanAutoIp(clean)) return false;
        TryPersistAutoBans(CurrentUnixSeconds(), force: true);
        LogSecurityModeration("auto_ban_cleared", clean, actorLabel, clean, "cleared via unban");
        return true;
    }

    private OidcAdminStatePacket MergeAutoBansIntoAdminState(OidcAdminStatePacket packet, OidcRole role)
    {
        if (role < OidcRole.Admin) return packet;
        long now = CurrentUnixSeconds();
        IReadOnlyList<ActiveAutoBanInfo> autoBans = _ingressGuard.GetActiveAutoBans(now);
        if (autoBans.Count == 0) return packet;

        var merged = new List<OidcAdminBanEntry>(packet.Bans.Count + Math.Min(autoBans.Count, MaxAutoBansInAdminState));
        var existingTargets = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        for (int i = 0; i < packet.Bans.Count; i++)
        {
            merged.Add(packet.Bans[i]);
            existingTargets.Add(packet.Bans[i].Target);
        }

        int added = 0;
        for (int i = 0; i < autoBans.Count && added < MaxAutoBansInAdminState; i++)
        {
            ActiveAutoBanInfo b = autoBans[i];
            if (!existingTargets.Add(b.Ip)) continue;
            long remMin = Math.Max(1L, (b.ExpiresUnixSeconds - now + 59) / 60);
            merged.Add(new OidcAdminBanEntry(
                Id: $"auto:{b.Ip}",
                Target: b.Ip,
                Reason: FormattableString.Invariant($"[AUTO #{b.OffenseCount}, {remMin}m] {b.Reason}"),
                CreatedUtc: DateTimeOffset.FromUnixTimeSeconds(b.BannedAtUnixSeconds)));
            added++;
        }

        return packet with { Bans = merged };
    }

    private string ResolveAutoBanPersistencePath(ServerSecurityConfig cfg)
    {
        if (!string.IsNullOrWhiteSpace(cfg.Ingress.AutoBanPersistencePath))
        {
            return Path.GetFullPath(cfg.Ingress.AutoBanPersistencePath.Trim());
        }

        if (_rollingLogger is not null)
        {
            return Path.Combine(_rollingLogger.LogDirectory, "active-autobans.json");
        }

        if (OidcConfig is { AccessFilePath: { Length: > 0 } accessPath })
        {
            return Path.GetFullPath(accessPath) + ".autobans.json";
        }

        return string.Empty;
    }

    private void TryPersistAutoBans(long nowUnix, bool force)
    {
        if (string.IsNullOrEmpty(_autoBanStorePath)) return;
        try
        {
            _ingressGuard.SavePersistedAutoBansIfDirty(_autoBanStorePath, nowUnix, force);
        }
        catch (Exception ex)
        {
            GD.PushWarning($"[security] Failed to persist auto-bans to '{_autoBanStorePath}': {ex.Message}");
        }
    }
}
