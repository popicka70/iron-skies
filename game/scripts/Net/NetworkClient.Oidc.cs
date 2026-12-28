using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;

namespace IronSkies.Game.Net;

/// <summary>
/// Client-side OIDC challenge/encrypted-token authentication, max-1 silent refresh retry,
/// in-game admin RPC transport, and headless CLI test hooks (ADR-0062 / Spec 0126).
/// </summary>
public sealed partial class NetworkClient
{
    public event Action<OidcAdminStatePacket>? AdminStateReceived;

    public OidcAdminStatePacket? LatestAdminState { get; private set; }
    public OidcRole LocalAdminRole => LatestAdminState?.CallerRole ?? OidcRole.Player;
    public bool IsAdmin => LocalAdminRole >= OidcRole.Admin;

    private bool _oidcExplicitlyConfigured;
    private string? _oidcRawCliCallsign;
    private bool _oidcHasCliTokenOverride;
    private string? _oidcCliTokenOverride;
    private string? _oidcCliRefreshFile;
    private readonly Queue<OidcAdminCommandPacket> _pendingCliAdminCmds = new();

    private OidcChallengePacket? _activeOidcChallenge;
    private CancellationTokenSource? _oidcCts;
    private Task<string?>? _oidcChallengeRefreshTask;
    private Task<string?>? _oidcReconnectRefreshTask;
    private string? _oidcRefreshedIdToken;
    private bool _oidcRefreshRetried;
    private bool _oidcRefreshInFlight;
    private bool _oidcSuppressDisconnectError;

    /// <summary>
    /// Optional explicit OIDC client configuration before <see cref="Start"/>. When omitted,
    /// <see cref="Start"/> reads headless CLI flags (<c>--oidc-token*</c>, <c>--oidc-admin-cmd</c>)
    /// and lazily consults <see cref="OidcSessionService"/> only if the server challenges.
    /// </summary>
    public void ConfigureOidc(
        string? explicitIdToken = null,
        string? refreshTokenFile = null,
        IEnumerable<OidcAdminCommandPacket>? scriptedAdminCommands = null,
        string? rawCallsign = null)
    {
        _oidcExplicitlyConfigured = true;
        _oidcRawCliCallsign = rawCallsign;
        _oidcHasCliTokenOverride = explicitIdToken is not null;
        _oidcCliTokenOverride = explicitIdToken?.Trim();
        _oidcCliRefreshFile = string.IsNullOrWhiteSpace(refreshTokenFile) ? null : refreshTokenFile.Trim();
        _pendingCliAdminCmds.Clear();
        if (scriptedAdminCommands is not null)
        {
            foreach (OidcAdminCommandPacket cmd in scriptedAdminCommands)
            {
                _pendingCliAdminCmds.Enqueue(cmd);
            }
        }
    }

    /// <summary>Sends an authenticated in-game operator RPC (<see cref="OidcNetProtocol.TypeAdminCommand"/> = 44).</summary>
    public void SendAdminCommand(OidcAdminCommandPacket command)
    {
        ArgumentNullException.ThrowIfNull(command);
        if (!Connected || (!Joined && !IsOnlineOpsSession) || _multiplayer is null)
        {
            return;
        }

        try
        {
            byte[] encoded = OidcNetProtocol.EncodeAdminCommand(command);
            _multiplayer.SendBytes(encoded, 1, MultiplayerPeer.TransferModeEnum.Reliable, 0);
        }
        catch (Exception ex)
        {
            GD.PushError($"[oidc-admin] failed to encode admin command {command.Op}: {ex.Message}");
        }
    }

    /// <summary>Requests the server to advance to the next operation in the active playlist.</summary>
    public void SendAdminNextOperation(string reason = "") =>
        SendAdminCommand(OidcAdminCommandPacket.CreateNextOperation(reason));

    /// <summary>Requests the server to switch immediately to the given operation ID.</summary>
    public void SendAdminSwitchOperation(string operationId, string reason = "")
    {
        if (string.IsNullOrWhiteSpace(operationId))
        {
            return;
        }

        SendAdminCommand(OidcAdminCommandPacket.CreateSwitchOperation(operationId.Trim(), reason));
    }

    /// <summary>Requests the server to switch between Competitive (PvP) and Co-op (Players vs AI) mode.</summary>
    public void SendAdminSetPlayMode(OnlinePlayMode mode, string? coopCoalition = "", string reason = "") =>
        SendAdminCommand(OidcAdminCommandPacket.CreateSetPlayMode(mode, coopCoalition, reason));

    public override void _Process(double delta)
    {
        PollChallengeRefreshTask();
        PollReconnectRefreshTask();
    }

    private void InitOidcForStart(string? cliCallsign)
    {
        OidcSessionService.EnsureInitializedOnMainThread();
        CancelOidcOperations();
        LatestAdminState = null;
        _activeOidcChallenge = null;
        _oidcRefreshedIdToken = null;
        _oidcRefreshRetried = false;
        _oidcRefreshInFlight = false;
        _oidcSuppressDisconnectError = false;

        if (_oidcExplicitlyConfigured)
        {
            return;
        }

        _oidcRawCliCallsign = cliCallsign;
        _oidcHasCliTokenOverride = false;
        _oidcCliTokenOverride = null;
        _oidcCliRefreshFile = null;
        _pendingCliAdminCmds.Clear();

        string[] args = OS.GetCmdlineUserArgs();
        for (int i = 0; i < args.Length; i++)
        {
            string arg = args[i];
            if (arg == "--oidc-token" && i + 1 < args.Length)
            {
                _oidcHasCliTokenOverride = true;
                _oidcCliTokenOverride = args[++i].Trim();
            }
            else if (arg == "--oidc-token-file" && i + 1 < args.Length)
            {
                string path = args[++i].Trim();
                _oidcHasCliTokenOverride = true;
                _oidcCliTokenOverride = ReadTokenFileSafe(path, "--oidc-token-file");
            }
            else if (arg == "--oidc-token-refresh-file" && i + 1 < args.Length)
            {
                _oidcCliRefreshFile = args[++i].Trim();
            }
            else if (arg == "--oidc-admin-cmd" && i + 1 < args.Length)
            {
                string rawCmd = args[++i];
                if (TryParseCliAdminCommand(rawCmd, out OidcAdminCommandPacket? parsed) && parsed is not null)
                {
                    _pendingCliAdminCmds.Enqueue(parsed);
                }
                else
                {
                    GD.PushWarning($"[oidc-admin] ignoring malformed --oidc-admin-cmd '{rawCmd}'");
                }
            }
        }
    }

    private void CancelOidcOperations()
    {
        _oidcChallengeRefreshTask = null;
        _oidcReconnectRefreshTask = null;
        _oidcRefreshInFlight = false;
        _oidcSuppressDisconnectError = false;
        _activeOidcChallenge = null;
        if (_oidcCts is not null)
        {
            try { _oidcCts.Cancel(); } catch { }
            _oidcCts.Dispose();
            _oidcCts = null;
        }
    }

    private bool DispatchOidcPacket(byte[] packet)
    {
        switch (packet[0])
        {
            case OidcNetProtocol.TypeAuthOidcChallenge when OidcNetProtocol.TryDecodeChallenge(
                packet, out OidcChallengePacket? challenge) && challenge is not null:
                HandleOidcChallenge(challenge);
                return true;

            case OidcNetProtocol.TypeAdminState when OidcNetProtocol.TryDecodeAdminState(
                packet, out OidcAdminStatePacket? adminState) && adminState is not null:
                HandleAdminState(adminState);
                return true;

            default:
                return false;
        }
    }

    private void HandleOidcChallenge(OidcChallengePacket challenge)
    {
        _activeOidcChallenge = challenge;
        GD.Print($"[oidc-client] challenge mode={OidcNetProtocol.FormatAuthMode(challenge.AuthMode)} " +
                 $"providers={challenge.Providers.Count}");

        // 1. Fresh ID token obtained from the max-1 silent refresh retry.
        if (!string.IsNullOrWhiteSpace(_oidcRefreshedIdToken))
        {
            string refreshed = _oidcRefreshedIdToken;
            _oidcRefreshedIdToken = null;
            SendEncryptedOidcToken(challenge, refreshed);
            return;
        }

        // 2. Deterministic CLI override (--oidc-token / --oidc-token-file): never performs online refresh.
        if (_oidcHasCliTokenOverride)
        {
            if (string.IsNullOrWhiteSpace(_oidcCliTokenOverride))
            {
                FailOidcAuth(LocalizationService.Tr("oidc.err.sign_in_required"), closePeer: true);
                return;
            }

            SendEncryptedOidcToken(challenge, _oidcCliTokenOverride);
            return;
        }

        // 3. Normal interactive session backed by user://auth/oidc.json.
        OidcStoredTokens? stored = OidcSessionService.GetCachedTokens();
        if (stored is null || string.IsNullOrWhiteSpace(stored.IdToken))
        {
            FailOidcAuth(LocalizationService.Tr("oidc.err.sign_in_required"), closePeer: true);
            return;
        }

        if (!stored.IsExpiredOrExpiringSoon(DateTimeOffset.UtcNow))
        {
            SendEncryptedOidcToken(challenge, stored.IdToken);
            return;
        }

        if (!string.IsNullOrWhiteSpace(stored.RefreshToken))
        {
            BeginChallengeSilentRefresh(challenge);
            return;
        }

        // Token appears expired and no refresh token is stored; send it so the server enforces policy
        // (or rejects with AuthFailOidcExpired if outside clock skew).
        SendEncryptedOidcToken(challenge, stored.IdToken);
    }

    private void BeginChallengeSilentRefresh(OidcChallengePacket challenge)
    {
        ResetOidcCts();
        CancellationToken ct = _oidcCts!.Token;
        _oidcChallengeRefreshTask = RefreshFromSessionAsync(challenge, ct);
    }

    private void PollChallengeRefreshTask()
    {
        if (_oidcChallengeRefreshTask is not { IsCompleted: true } task)
        {
            return;
        }

        _oidcChallengeRefreshTask = null;
        if (!Connected || _activeOidcChallenge is null || _authFailed)
        {
            return;
        }

        string? token = ExtractTaskToken(task);
        if (string.IsNullOrWhiteSpace(token))
        {
            FailOidcAuth(LocalizationService.Tr("oidc.err.session_expired"), closePeer: true);
            return;
        }

        if (OidcSessionService.GetCachedTokens() is { } cached)
        {
            OidcSessionService.SyncDisplayNameToSettings(cached, saveSettings: false);
        }

        SendEncryptedOidcToken(_activeOidcChallenge, token);
    }

    private void SendEncryptedOidcToken(OidcChallengePacket challenge, string idToken)
    {
        if (!Connected || _multiplayer is null)
        {
            return;
        }

        string requestedCallsign = OidcSessionService.ResolveCallsign(_oidcRawCliCallsign);
        try
        {
            var payload = new OidcTokenPayload(idToken, requestedCallsign, challenge.ChallengeNonce);
            byte[] encrypted = OidcTokenEnvelope.EncryptTokenPacket(challenge.ServerEphemeralPublicKey, payload);
            _multiplayer.SendBytes(encrypted, 1, MultiplayerPeer.TransferModeEnum.Reliable, 0);
            GD.Print($"[oidc-client] token_sent callsign={requestedCallsign}");
        }
        catch (Exception ex)
        {
            GD.PushError($"[oidc-client] failed to encrypt OIDC token packet: {ex.GetType().Name}");
            FailOidcAuth(LocalizationService.Tr("oidc.err.token_invalid"), closePeer: true);
        }
    }

    private bool TryHandleOidcAuthFailed(byte reason)
    {
        switch (reason)
        {
            case OidcNetProtocol.AuthFailOidcRequired:
                GD.Print("[oidc-client] auth_failed reason=oidc_required");
                FailOidcAuth(LocalizationService.Tr("oidc.err.sign_in_required"), closePeer: false);
                return true;

            case OidcNetProtocol.AuthFailOidcInvalid:
                GD.Print("[oidc-client] auth_failed reason=oidc_invalid");
                FailOidcAuth(LocalizationService.Tr("oidc.err.token_invalid"), closePeer: false);
                return true;

            case OidcNetProtocol.AuthFailOidcExpired:
                if (TryBeginSilentRefreshReconnect())
                {
                    return true;
                }

                GD.Print("[oidc-client] auth_failed reason=oidc_expired");
                FailOidcAuth(LocalizationService.Tr("oidc.err.session_expired"), closePeer: false);
                return true;

            default:
                return false;
        }
    }

    private bool TryBeginSilentRefreshReconnect()
    {
        if (_oidcRefreshRetried || _oidcRefreshInFlight)
        {
            return false;
        }

        bool hasCliRefresh = !string.IsNullOrWhiteSpace(_oidcCliRefreshFile);
        bool hasSessionRefresh = !_oidcHasCliTokenOverride && OidcSessionService.CanSilentRefresh();
        if (!hasCliRefresh && !hasSessionRefresh)
        {
            return false;
        }

        _oidcRefreshRetried = true;
        _oidcRefreshInFlight = true;
        _oidcSuppressDisconnectError = true;
        Connected = false;
        Joined = false;
        GD.Print("[oidc-client] silent_refresh_retry");

        // Close the expiring ENet peer immediately so the reconnect uses a fresh peer & server challenge.
        DetachMultiplayerSignals();
        Multiplayer.MultiplayerPeer?.Close();
        Multiplayer.MultiplayerPeer = null;

        ResetOidcCts();
        CancellationToken ct = _oidcCts!.Token;
        if (hasCliRefresh)
        {
            string refreshPath = _oidcCliRefreshFile!;
            _oidcReconnectRefreshTask = Task.Run(
                () => ReadTokenFileSafe(refreshPath, "--oidc-token-refresh-file"),
                ct);
        }
        else
        {
            _oidcReconnectRefreshTask = RefreshFromSessionAsync(_activeOidcChallenge, ct);
        }

        return true;
    }

    private void PollReconnectRefreshTask()
    {
        if (_oidcReconnectRefreshTask is not { IsCompleted: true } task)
        {
            return;
        }

        _oidcReconnectRefreshTask = null;
        _oidcRefreshInFlight = false;
        string? newToken = ExtractTaskToken(task);
        if (string.IsNullOrWhiteSpace(newToken))
        {
            _oidcSuppressDisconnectError = false;
            GD.Print("[oidc-client] silent_refresh_failed");
            FailOidcAuth(LocalizationService.Tr("oidc.err.session_expired"), closePeer: false);
            return;
        }

        if (!_oidcHasCliTokenOverride && OidcSessionService.GetCachedTokens() is { } cached)
        {
            OidcSessionService.SyncDisplayNameToSettings(cached, saveSettings: false);
        }

        _oidcRefreshedIdToken = newToken;
        _activeOidcChallenge = null;
        _authFailed = false;
        Failed = false;
        Connected = false;
        Joined = false;
        _oidcSuppressDisconnectError = false;

        if (!AttachFreshPeerConnection())
        {
            FailOidcAuth(LocalizationService.Tr("oidc.err.session_expired"), closePeer: false);
            return;
        }

        GD.Print($"[oidc-client] reconnecting to {Address}:{Port} after silent refresh ...");
    }

    private void HandleAdminState(OidcAdminStatePacket state)
    {
        LatestAdminState = state;
        string roleText = OidcNetProtocol.FormatRole(state.CallerRole);
        string wlText = state.WhitelistEnabled ? "true" : "false";
        GD.Print($"[oidc-admin] role={roleText} whitelist={wlText} peers={state.Peers.Count} " +
                 $"allowlist={state.Allowlist.Count} bans={state.Bans.Count} msg={state.StatusMessage}");
        AdminStateReceived?.Invoke(state);

        if (_pendingCliAdminCmds.Count > 0)
        {
            OidcAdminCommandPacket next = _pendingCliAdminCmds.Dequeue();
            SendAdminCommand(next);
        }
    }

    private void FailOidcAuth(string message, bool closePeer)
    {
        Failed = true;
        _authFailed = true;
        _oidcSuppressDisconnectError = false;
        if (closePeer)
        {
            Connected = false;
            Joined = false;
            DetachMultiplayerSignals();
            Multiplayer.MultiplayerPeer?.Close();
        }

        GD.PushError(message);
        AuthenticationFailed?.Invoke(message);
    }

    private void ResetOidcCts()
    {
        if (_oidcCts is not null)
        {
            try { _oidcCts.Cancel(); } catch { }
            _oidcCts.Dispose();
        }

        _oidcCts = new CancellationTokenSource();
    }

    private static async Task<string?> RefreshFromSessionAsync(
        OidcChallengePacket? challenge, CancellationToken ct)
    {
        OidcStoredTokens refreshed = await OidcSessionService.RefreshCachedTokensAsync(challenge, ct)
            .ConfigureAwait(false);
        return refreshed.IdToken;
    }

    private static string? ExtractTaskToken(Task<string?> task)
    {
        if (task.IsCanceled || task.IsFaulted)
        {
            return null;
        }

        string? result = task.GetAwaiter().GetResult();
        return string.IsNullOrWhiteSpace(result) ? null : result.Trim();
    }

    private static string? ReadTokenFileSafe(string path, string flagName)
    {
        try
        {
            if (!File.Exists(path))
            {
                GD.PushWarning($"[oidc-client] {flagName} not found: {path}");
                return string.Empty;
            }

            return File.ReadAllText(path, Encoding.UTF8).Trim();
        }
        catch (Exception ex)
        {
            GD.PushWarning($"[oidc-client] could not read {flagName}: {ex.GetType().Name}");
            return string.Empty;
        }
    }

    internal static bool TryParseCliAdminCommand(string raw, out OidcAdminCommandPacket? packet)
    {
        packet = null;
        if (string.IsNullOrWhiteSpace(raw))
        {
            return false;
        }

        string trimmed = raw.Trim();
        int firstPipe = trimmed.IndexOf('|');
        string opRaw = firstPipe >= 0 ? trimmed[..firstPipe].Trim() : trimmed;
        string rest = firstPipe >= 0 ? trimmed[(firstPipe + 1)..] : string.Empty;

        if (!TryParseAdminOp(opRaw, out OidcAdminOp op))
        {
            return false;
        }

        switch (op)
        {
            case OidcAdminOp.RequestState:
                packet = new OidcAdminCommandPacket(OidcAdminOp.RequestState);
                return true;

            case OidcAdminOp.NextOperation:
                packet = OidcAdminCommandPacket.CreateNextOperation(rest.Trim());
                return true;

            case OidcAdminOp.SwitchOperation:
            {
                SplitTargetAndReason(rest, out string targetOp, out string reason);
                if (string.IsNullOrEmpty(targetOp))
                {
                    return false;
                }

                packet = OidcAdminCommandPacket.CreateSwitchOperation(targetOp, reason);
                return true;
            }

            case OidcAdminOp.SetWhitelistMode:
            {
                string boolText = rest.Replace("|", string.Empty, StringComparison.Ordinal).Trim();
                if (!TryParseBoolArg(boolText, out bool enabled))
                {
                    return false;
                }

                packet = new OidcAdminCommandPacket(OidcAdminOp.SetWhitelistMode, BoolArg: enabled);
                return true;
            }

            case OidcAdminOp.AllowlistAdd:
            case OidcAdminOp.AllowlistRemove:
            case OidcAdminOp.Unban:
            {
                string target = rest.TrimEnd('|').Trim();
                if (string.IsNullOrEmpty(target))
                {
                    return false;
                }

                packet = new OidcAdminCommandPacket(op, Target: target);
                return true;
            }

            case OidcAdminOp.SetRole:
            {
                int lastPipe = rest.LastIndexOf('|');
                if (lastPipe <= 0 || lastPipe >= rest.Length - 1)
                {
                    return false;
                }

                string target = rest[..lastPipe].Trim();
                string roleRaw = rest[(lastPipe + 1)..].Trim();
                if (string.IsNullOrEmpty(target) || !OidcNetProtocol.TryParseRole(roleRaw, out OidcRole role))
                {
                    return false;
                }

                packet = new OidcAdminCommandPacket(OidcAdminOp.SetRole, Target: target, RoleArg: role);
                return true;
            }

            case OidcAdminOp.Kick:
            case OidcAdminOp.BanIdentity:
            case OidcAdminOp.BanIp:
            {
                SplitTargetAndReason(rest, out string target, out string reason);
                if (string.IsNullOrEmpty(target))
                {
                    return false;
                }

                packet = new OidcAdminCommandPacket(op, Target: target, Reason: reason);
                return true;
            }

            case OidcAdminOp.SetPlayMode:
            {
                SplitTargetAndReason(rest, out string target, out string reason);
                if (!OidcAdminCommandPacket.TryParsePlayModeTarget(target, out OnlinePlayMode playMode, out string coopSide))
                {
                    return false;
                }

                packet = OidcAdminCommandPacket.CreateSetPlayMode(playMode, coopSide, reason);
                return true;
            }

            default:
                return false;
        }
    }

    private static void SplitTargetAndReason(string rest, out string target, out string reason)
    {
        string trimmed = rest.Trim();
        int splitIndex;
        if (trimmed.StartsWith("https://", StringComparison.OrdinalIgnoreCase)
            || trimmed.StartsWith("http://", StringComparison.OrdinalIgnoreCase))
        {
            // Canonical IDs take the form "<issuer>|<sub>", so the first '|' belongs to the target.
            int firstPipe = trimmed.IndexOf('|');
            splitIndex = firstPipe >= 0 ? trimmed.IndexOf('|', firstPipe + 1) : -1;
        }
        else
        {
            splitIndex = trimmed.IndexOf('|');
        }

        if (splitIndex < 0)
        {
            target = trimmed;
            reason = string.Empty;
            return;
        }

        target = trimmed[..splitIndex].Trim();
        reason = trimmed[(splitIndex + 1)..].Trim();
    }

    private static bool TryParseAdminOp(string raw, out OidcAdminOp op)
    {
        op = OidcAdminOp.RequestState;
        if (string.IsNullOrWhiteSpace(raw))
        {
            return false;
        }

        string norm = raw.Trim().ToLowerInvariant().Replace('_', '-');
        switch (norm)
        {
            case "request-state":
            case "requeststate":
            case "state":
            case "refresh":
                op = OidcAdminOp.RequestState;
                return true;
            case "kick":
                op = OidcAdminOp.Kick;
                return true;
            case "ban-identity":
            case "banidentity":
            case "ban":
            case "ban-id":
                op = OidcAdminOp.BanIdentity;
                return true;
            case "ban-ip":
            case "banip":
                op = OidcAdminOp.BanIp;
                return true;
            case "unban":
                op = OidcAdminOp.Unban;
                return true;
            case "set-whitelist-mode":
            case "setwhitelistmode":
            case "whitelist":
            case "whitelist-mode":
                op = OidcAdminOp.SetWhitelistMode;
                return true;
            case "allowlist-add":
            case "allowlistadd":
            case "allow-add":
            case "allow":
                op = OidcAdminOp.AllowlistAdd;
                return true;
            case "allowlist-remove":
            case "allowlistremove":
            case "allow-remove":
            case "unallow":
                op = OidcAdminOp.AllowlistRemove;
                return true;
            case "set-role":
            case "setrole":
            case "role":
                op = OidcAdminOp.SetRole;
                return true;
            case "next-operation":
            case "nextoperation":
            case "next-op":
            case "nextop":
                op = OidcAdminOp.NextOperation;
                return true;
            case "switch-operation":
            case "switchoperation":
            case "switch-op":
            case "switchop":
                op = OidcAdminOp.SwitchOperation;
                return true;
            case "set-play-mode":
            case "setplaymode":
            case "play-mode":
            case "playmode":
                op = OidcAdminOp.SetPlayMode;
                return true;
            default:
                return false;
        }
    }

    private static bool TryParseBoolArg(string raw, out bool value)
    {
        value = false;
        switch (raw.Trim().ToLowerInvariant())
        {
            case "1":
            case "true":
            case "on":
            case "yes":
            case "enable":
            case "enabled":
                value = true;
                return true;
            case "0":
            case "false":
            case "off":
            case "no":
            case "disable":
            case "disabled":
                value = false;
                return true;
            default:
                return false;
        }
    }
}
