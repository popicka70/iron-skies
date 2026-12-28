using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Security.Cryptography;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Net;

namespace IronSkies.Game.Net;

/// <summary>Dedicated server OIDC configuration supplied by CLI/entrypoint before <see cref="NetworkServer.Start"/>.</summary>
public sealed record OidcServerConfig
{
    public OidcAuthMode AuthMode { get; init; } = OidcAuthMode.Open;
    public bool ExplicitAuthMode { get; init; }
    public IReadOnlyList<OidcProviderConfig> Providers { get; init; } = Array.Empty<OidcProviderConfig>();
    public string? AccessFilePath { get; init; }
    public string? BootstrapOwner { get; init; }
    public IReadOnlyList<string> StaticAdmins { get; init; } = Array.Empty<string>();
    public bool RequireWhitelist { get; init; }
}

public sealed partial class NetworkServer
{
    private const int MaxOidcPendingPerIp = 4;

    private sealed class OidcPendingState
    {
        public required long Generation { get; init; }
        public required string NormalizedIp { get; init; }
        public required byte[] ChallengeNonce { get; init; }
        public ECDiffieHellman? EphemeralKey;
        public bool TokenReceived;

        public void DisposeKey()
        {
            EphemeralKey?.Dispose();
            EphemeralKey = null;
        }
    }

    private sealed class OidcPeerSession
    {
        public required long Generation { get; init; }
        public required string CanonicalId { get; init; }
        public required string RemoteIp { get; init; }
        public required string Callsign { get; init; }
        public string? VerifiedEmail { get; init; }
        public OidcRole Role;
    }

    private readonly record struct OidcVerificationCompletion(
        long PeerId,
        long Generation,
        string RequestedCallsign,
        OidcValidationResult Result);

    internal OidcServerConfig? OidcConfig { get; set; }

    private OidcAccessStore? _oidcAccessStore;
    private OidcJwksCache? _oidcJwksCache;
    private OidcTokenValidator? _oidcValidator;
    private OidcProviderHint[] _oidcProviderHints = Array.Empty<OidcProviderHint>();
    private CancellationTokenSource? _oidcShutdownCts;
    private readonly Dictionary<long, OidcPendingState> _oidcPending = new();
    private readonly Dictionary<long, OidcPeerSession> _oidcSessions = new();
    private readonly ConcurrentQueue<OidcVerificationCompletion> _oidcCompletions = new();
    private readonly ConcurrentQueue<string> _oidcLogQueue = new();
    private long _oidcNextGeneration;
    private bool _oidcDeferAdminBroadcast;

    private bool IsOidcMode => OidcConfig is { AuthMode: OidcAuthMode.Oidc or OidcAuthMode.OidcWhitelist };

    private OidcAuthMode EffectiveOidcAuthMode =>
        _oidcAccessStore is { WhitelistEnabled: true }
            ? OidcAuthMode.OidcWhitelist
            : OidcAuthMode.Oidc;

    private bool EffectiveWhitelistEnabled =>
        _accessControl.WhitelistEnabled || (_oidcAccessStore?.WhitelistEnabled ?? false);

    private string AuthModeLogLabel() =>
        IsOidcMode
            ? OidcNetProtocol.FormatAuthMode(EffectiveOidcAuthMode)
            : (_passwordHash is null ? "open" : "password-protected");

    private bool InitOidc()
    {
        if (OidcConfig is { ExplicitAuthMode: true, AuthMode: OidcAuthMode.Open })
        {
            _passwordHash = null;
            return true;
        }

        if (!IsOidcMode)
        {
            return true;
        }

        OidcServerConfig cfg = OidcConfig!;
        _passwordHash = null;

        if (cfg.Providers.Count == 0)
        {
            GD.PushError("[oidc] Cannot start OIDC mode without at least one configured provider.");
            return false;
        }

        var store = new OidcAccessStore();
        bool loadedExisting = false;
        if (!string.IsNullOrWhiteSpace(cfg.AccessFilePath))
        {
            string fullPath = Path.GetFullPath(cfg.AccessFilePath);
            try
            {
                loadedExisting = store.Load(fullPath);
                if (!loadedExisting)
                {
                    GD.Print($"[oidc] Access file '{fullPath}' does not exist yet; starting fresh store.");
                }
            }
            catch (Exception ex)
            {
                GD.PushError($"[oidc] Failed to load access file '{fullPath}': {ex.Message}");
                GetTree()?.Quit(2);
                return false;
            }
        }

        if (string.IsNullOrEmpty(_accessControl.WhitelistPath))
        {
            // Keep whitelist enforcement solely in _oidcAccessStore when --require-whitelist is
            // used without a legacy --whitelist file; otherwise legacy TryCompletePendingJoin
            // would reject every OIDC user (including Owner) against an empty callsign list.
            _accessControl.WhitelistEnabled = false;
        }

        if (!loadedExisting || cfg.AuthMode == OidcAuthMode.OidcWhitelist || cfg.RequireWhitelist)
        {
            store.WhitelistEnabled = cfg.AuthMode == OidcAuthMode.OidcWhitelist || cfg.RequireWhitelist;
        }

        bool bootstrappedAtStartup = false;
        if (!string.IsNullOrWhiteSpace(cfg.BootstrapOwner))
        {
            if (store.HasOwner)
            {
                GD.Print("[oidc] Owner already exists in persisted access store; ignoring --oidc-owner.");
            }
            else if (store.BootstrapOwner(cfg.BootstrapOwner))
            {
                bootstrappedAtStartup = true;
                GD.Print(store.HasOwner
                    ? "[oidc] Bootstrapped server owner from canonical ID."
                    : "[oidc] Configured one-time owner bootstrap (awaiting verified email login).");
            }
            else
            {
                GD.PushWarning("[oidc] Ignoring invalid --oidc-owner value (expected email or issuer|subject).");
            }
        }

        if (bootstrappedAtStartup && !string.IsNullOrEmpty(store.StoragePath))
        {
            TrySaveOidcAccessStore(store);
        }

        if (cfg.StaticAdmins is { Count: > 0 })
        {
            int staticCount = store.ConfigureStaticAdmins(cfg.StaticAdmins, out List<string> invalidAdmins);
            if (staticCount > 0)
            {
                GD.Print($"[oidc] Configured {staticCount} runtime static admin(s) via --oidc-admin.");
            }

            for (int i = 0; i < invalidAdmins.Count; i++)
            {
                GD.PushWarning($"[oidc] Ignoring invalid --oidc-admin value '{invalidAdmins[i]}' (expected email or issuer|subject).");
            }
        }

        _oidcAccessStore = store;
        _oidcJwksCache = new OidcJwksCache();
        _oidcValidator = new OidcTokenValidator(cfg.Providers, _oidcJwksCache);
        _oidcProviderHints = new OidcProviderHint[cfg.Providers.Count];
        for (int i = 0; i < cfg.Providers.Count; i++)
        {
            _oidcProviderHints[i] = cfg.Providers[i].ToHint();
        }

        _oidcShutdownCts = new CancellationTokenSource();
        CancellationToken ct = _oidcShutdownCts.Token;
        for (int i = 0; i < cfg.Providers.Count; i++)
        {
            OidcProviderConfig provider = cfg.Providers[i];
            if (!string.IsNullOrWhiteSpace(provider.StaticJwksFilePath)
                || !string.IsNullOrWhiteSpace(provider.StaticJwksJson))
            {
                continue;
            }

            OidcJwksCache cache = _oidcJwksCache;
            _ = Task.Run(async () =>
            {
                try
                {
                    bool ok = await cache.PreloadAsync(provider, ct).ConfigureAwait(false);
                    if (!ok && !ct.IsCancellationRequested)
                    {
                        _oidcLogQueue.Enqueue(
                            $"[oidc] JWKS preload deferred for '{provider.Issuer}'; will retry on client login.");
                    }
                }
                catch (OperationCanceledException)
                {
                }
                catch (Exception ex)
                {
                    if (!ct.IsCancellationRequested)
                    {
                        _oidcLogQueue.Enqueue(
                            $"[oidc] JWKS preload failed for '{provider.Issuer}': {ex.GetType().Name}");
                    }
                }
            }, ct);
        }

        string accessLabel = string.IsNullOrEmpty(store.StoragePath) ? "none" : store.StoragePath;
        GD.Print($"[oidc] auth={OidcNetProtocol.FormatAuthMode(EffectiveOidcAuthMode)} " +
                 $"issuers={cfg.Providers.Count} access_file={accessLabel}");
        return true;
    }

    private void ShutdownOidc()
    {
        if (_oidcShutdownCts is not null)
        {
            try
            {
                _oidcShutdownCts.Cancel();
            }
            catch
            {
            }

            _oidcShutdownCts.Dispose();
            _oidcShutdownCts = null;
        }

        foreach (OidcPendingState pending in _oidcPending.Values)
        {
            pending.DisposeKey();
        }

        _oidcPending.Clear();
        _oidcSessions.Clear();
        while (_oidcCompletions.TryDequeue(out _)) { }
        while (_oidcLogQueue.TryDequeue(out _)) { }

        _oidcValidator?.Dispose();
        _oidcValidator = null;
        _oidcJwksCache?.Dispose();
        _oidcJwksCache = null;
    }

    private void TickOidc(double delta)
    {
        _ = delta;
        while (_oidcLogQueue.TryDequeue(out string? logLine))
        {
            GD.Print(logLine);
        }

        if (!IsOidcMode)
        {
            return;
        }

        while (_oidcCompletions.TryDequeue(out OidcVerificationCompletion completion))
        {
            ProcessOidcVerificationCompletion(completion);
        }
    }

    private bool TryStartOidcHandshake(long peerId, string remoteIp)
    {
        if (!IsOidcMode || _oidcAccessStore is null || _oidcValidator is null)
        {
            return false;
        }

        if (_oidcAccessStore.IsIpBanned(remoteIp))
        {
            GD.Print($"[oidc] peer={peerId} rejected reason=IpBanned ip={remoteIp}");
            SendRejectNoticeAndScheduleDisconnect(peerId, NetProtocol.AuthFailBanned, "Banned by administrator");
            return true;
        }

        string normalizedIp = NormalizePendingIp(remoteIp);
        if (CountOidcPendingForIp(normalizedIp) >= MaxOidcPendingPerIp)
        {
            GD.Print($"[oidc] peer={peerId} rejected reason=PendingCap ip={remoteIp}");
            SendRejectNoticeAndScheduleDisconnect(
                peerId, OidcNetProtocol.AuthFailOidcRequired, "Too many pending sign-in handshakes.");
            return true;
        }

        CleanupOidcPeer(peerId);
        long generation = ++_oidcNextGeneration;
        ECDiffieHellman serverKey = OidcTokenEnvelope.CreateServerEphemeralKey();
        byte[] nonce = OidcTokenEnvelope.CreateChallengeNonce();
        byte[] serverPub = OidcTokenEnvelope.ExportUncompressedPublicKey(serverKey);

        _pending[peerId] = new PendingPeer { RemoteIp = remoteIp, Authenticated = false };
        _oidcPending[peerId] = new OidcPendingState
        {
            Generation = generation,
            NormalizedIp = normalizedIp,
            ChallengeNonce = nonce,
            EphemeralKey = serverKey,
        };

        var challenge = new OidcChallengePacket(
            EffectiveOidcAuthMode, _oidcProviderHints, nonce, serverPub);
        _multiplayer.SendBytes(
            OidcNetProtocol.EncodeChallenge(challenge), (int)peerId,
            MultiplayerPeer.TransferModeEnum.Reliable, 0);
        GD.Print($"[oidc] peer={peerId} challenged mode={OidcNetProtocol.FormatAuthMode(EffectiveOidcAuthMode)}");
        return true;
    }

    private bool TryHandleOidcPendingPacket(long peerId, PendingPeer pending, byte[] packet)
    {
        if (!IsOidcMode)
        {
            return false;
        }

        if (pending.Authenticated || packet.Length == 0)
        {
            return true;
        }

        if (packet[0] == NetProtocol.TypeAuthResponse)
        {
            _pending.Remove(peerId);
            CleanupOidcPending(peerId);
            GD.Print($"[oidc] peer={peerId} rejected reason=OidcRequired");
            SendRejectNoticeAndScheduleDisconnect(
                peerId, OidcNetProtocol.AuthFailOidcRequired, "This server requires OIDC sign-in.");
            return true;
        }

        if (packet[0] != OidcNetProtocol.TypeAuthOidcToken)
        {
            return true;
        }

        if (!_oidcPending.TryGetValue(peerId, out OidcPendingState? state))
        {
            return true;
        }

        if (state.TokenReceived || state.EphemeralKey is null)
        {
            _pending.Remove(peerId);
            CleanupOidcPending(peerId);
            GD.Print($"[oidc] peer={peerId} rejected reason=ReplayTokenPacket");
            SendRejectNoticeAndScheduleDisconnect(
                peerId, OidcNetProtocol.AuthFailOidcInvalid, "Duplicate OIDC token packet.");
            return true;
        }

        state.TokenReceived = true;
        bool decrypted;
        OidcTokenPayload? payload;
        try
        {
            decrypted = OidcTokenEnvelope.DecryptTokenPacket(
                state.EphemeralKey, state.ChallengeNonce, packet, out payload);
        }
        finally
        {
            state.DisposeKey();
        }

        if (!decrypted || payload is null)
        {
            _pending.Remove(peerId);
            CleanupOidcPending(peerId);
            GD.Print($"[oidc] peer={peerId} rejected reason=InvalidEnvelope");
            RecordAuthFailureSecurity(peerId, pending.RemoteIp, isTokenExpired: false, "oidc_invalid_envelope");
            SendRejectNoticeAndScheduleDisconnect(
                peerId, OidcNetProtocol.AuthFailOidcInvalid, "Invalid OIDC authentication token.");
            return true;
        }

        long gen = state.Generation;
        string idToken = payload.IdToken;
        string requestedCallsign = payload.RequestedCallsign;
        OidcTokenValidator validator = _oidcValidator!;
        SemaphoreSlim? sem = _oidcValidateSemaphore;
        CancellationToken ct = _oidcShutdownCts?.Token ?? CancellationToken.None;
        _ = Task.Run(async () =>
        {
            OidcValidationResult result;
            bool acquired = false;
            try
            {
                if (sem is not null)
                {
                    acquired = await sem.WaitAsync(TimeSpan.FromSeconds(5), ct).ConfigureAwait(false);
                    if (!acquired)
                    {
                        result = OidcValidationResult.Fail(
                            OidcValidationError.ProviderUnavailable, "Authentication service busy.");
                        _oidcCompletions.Enqueue(new OidcVerificationCompletion(peerId, gen, requestedCallsign, result));
                        return;
                    }
                }

                result = await validator.ValidateAsync(idToken, ct).ConfigureAwait(false);
            }
            catch (OperationCanceledException)
            {
                return;
            }
            catch (ObjectDisposedException)
            {
                return;
            }
            catch (Exception ex)
            {
                result = OidcValidationResult.Fail(
                    OidcValidationError.ProviderUnavailable, $"Validation error: {ex.GetType().Name}");
            }
            finally
            {
                if (acquired)
                {
                    try { sem?.Release(); } catch (ObjectDisposedException) { }
                }
            }

            _oidcCompletions.Enqueue(new OidcVerificationCompletion(peerId, gen, requestedCallsign, result));
        }, ct);

        return true;
    }

    private void ProcessOidcVerificationCompletion(OidcVerificationCompletion completion)
    {
        if (!_pending.TryGetValue(completion.PeerId, out PendingPeer? pending)
            || !_oidcPending.TryGetValue(completion.PeerId, out OidcPendingState? state)
            || state.Generation != completion.Generation)
        {
            return;
        }

        _oidcPending.Remove(completion.PeerId);
        state.DisposeKey();

        if (!completion.Result.IsValid || completion.Result.Identity is null)
        {
            _pending.Remove(completion.PeerId);
            byte failCode = completion.Result.Error == OidcValidationError.TokenExpired
                ? OidcNetProtocol.AuthFailOidcExpired
                : OidcNetProtocol.AuthFailOidcInvalid;
            string notice = completion.Result.Error == OidcValidationError.TokenExpired
                ? "OIDC session expired."
                : "OIDC authentication token rejected.";
            GD.Print($"[oidc] peer={completion.PeerId} rejected reason={completion.Result.Error}");
            RecordAuthFailureSecurity(
                completion.PeerId,
                pending.RemoteIp,
                isTokenExpired: completion.Result.Error == OidcValidationError.TokenExpired,
                $"oidc_{completion.Result.Error}");
            SendRejectNoticeAndScheduleDisconnect(completion.PeerId, failCode, notice);
            return;
        }

        OidcValidatedIdentity identity = completion.Result.Identity;
        OidcAccessStore store = _oidcAccessStore!;
        OidcAccessDecision decision = store.EvaluateAccess(identity, pending.RemoteIp, EffectiveOidcAuthMode);
        if (decision.Kind != AccessDecisionKind.Allowed)
        {
            _pending.Remove(completion.PeerId);
            byte failCode = decision.Kind == AccessDecisionKind.Banned
                ? NetProtocol.AuthFailBanned
                : NetProtocol.AuthFailNotWhitelisted;
            GD.Print($"[oidc] peer={completion.PeerId} rejected reason={decision.Kind} id={identity.CanonicalId}");
            SendRejectNoticeAndScheduleDisconnect(completion.PeerId, failCode, decision.Reason);
            return;
        }

        if ((decision.BootstrappedOwner || decision.RoleResolved) && !string.IsNullOrEmpty(store.StoragePath))
        {
            TrySaveOidcAccessStore(store);
        }

        string callsign = OidcTokenValidator.SanitizeCallsign(
            completion.RequestedCallsign, identity.SuggestedCallsign);
        _oidcSessions[completion.PeerId] = new OidcPeerSession
        {
            Generation = completion.Generation,
            CanonicalId = identity.CanonicalId,
            RemoteIp = pending.RemoteIp,
            Callsign = callsign,
            VerifiedEmail = identity.EmailVerified && !string.IsNullOrWhiteSpace(identity.Email)
                ? identity.Email.Trim().ToLowerInvariant()
                : null,
            Role = decision.Role,
        };

        pending.Callsign = callsign;
        pending.Authenticated = true;
        GD.Print($"[oidc] peer={completion.PeerId} authenticated id={identity.CanonicalId} " +
                 $"role={OidcNetProtocol.FormatRole(decision.Role)} callsign={callsign}");

        if (pending.HasType)
        {
            TryCompletePendingJoin(completion.PeerId, pending);
        }
    }

    private bool OnOidcPendingTimeout(long peerId)
    {
        if (!IsOidcMode || !_oidcPending.Remove(peerId, out OidcPendingState? pending))
        {
            return false;
        }

        pending.DisposeKey();
        GD.Print($"[oidc] peer={peerId} rejected reason=Timeout");
        SendRejectNoticeAndScheduleDisconnect(
            peerId, OidcNetProtocol.AuthFailOidcRequired, "OIDC authentication timed out.");
        return true;
    }

    private void OnOidcPlayerJoined(long peerId)
    {
        if (!IsOidcMode || _oidcAccessStore is null || !_oidcSessions.TryGetValue(peerId, out OidcPeerSession? session))
        {
            return;
        }

        session.Role = _oidcAccessStore.GetRole(session.CanonicalId);
        SendOidcAdminState(peerId, session.Role, string.Empty);
        BroadcastOidcAdminStateToAdmins(excludePeerId: peerId, statusMessage: string.Empty);
    }

    private void OnOidcPeerRemoved(long peerId)
    {
        if (!IsOidcMode)
        {
            return;
        }

        if (_oidcSessions.Remove(peerId) && !_oidcDeferAdminBroadcast)
        {
            BroadcastOidcAdminStateToAdmins(excludePeerId: peerId, statusMessage: string.Empty);
        }
    }

    private void CleanupOidcPending(long peerId)
    {
        if (_oidcPending.Remove(peerId, out OidcPendingState? pending))
        {
            pending.DisposeKey();
        }
    }

    private void CleanupOidcPeer(long peerId)
    {
        CleanupOidcPending(peerId);
        _oidcSessions.Remove(peerId);
    }

    private bool IsOidcPeerBanned(long peerId, string remoteIp)
    {
        if (!IsOidcMode || _oidcAccessStore is null)
        {
            return false;
        }

        if (_oidcAccessStore.IsIpBanned(remoteIp))
        {
            return true;
        }

        if (_oidcSessions.TryGetValue(peerId, out OidcPeerSession? session))
        {
            IReadOnlyList<OidcAdminBanEntry> bans = _oidcAccessStore.GetBanEntries();
            for (int i = 0; i < bans.Count; i++)
            {
                if (string.Equals(bans[i].Target, session.CanonicalId, StringComparison.Ordinal))
                {
                    return true;
                }
            }
        }

        return false;
    }

    private bool TryHandleOidcAdminPacket(long peerId, byte[] packet)
    {
        if (packet.Length == 0 || packet[0] != OidcNetProtocol.TypeAdminCommand)
        {
            return false;
        }

        if (!IsOidcMode || _oidcAccessStore is null || !_oidcSessions.TryGetValue(peerId, out OidcPeerSession? actor))
        {
            return true;
        }

        if (!CheckCommandRateSecurity(peerId, IngressCommandKind.AdminCommand))
        {
            return true;
        }

        if (!OidcNetProtocol.TryDecodeAdminCommand(packet, out OidcAdminCommandPacket? cmd) || cmd is null)
        {
            GD.PushWarning($"[oidc-admin] Ignoring malformed admin command from peer {peerId}");
            return true;
        }

        OidcRole actorRole = _oidcAccessStore.GetRole(actor.CanonicalId);
        actor.Role = actorRole;
        OidcMutationResult result;
        bool broadcastAdmins = false;
        string? roleChangedCanonicalId = null;

        _oidcDeferAdminBroadcast = true;
        try
        {
            switch (cmd.Op)
            {
                case OidcAdminOp.RequestState:
                    result = new OidcMutationResult(true, string.Empty, Modified: false);
                    break;

                case OidcAdminOp.Kick:
                    result = ExecuteOidcKick(actor, actorRole, cmd.Target, cmd.Reason);
                    broadcastAdmins = result.Ok;
                    break;

                case OidcAdminOp.BanIdentity:
                    result = ExecuteOidcBanIdentity(actor, actorRole, cmd.Target, cmd.Reason);
                    broadcastAdmins = result.Ok;
                    break;

                case OidcAdminOp.BanIp:
                    result = ExecuteOidcBanIp(actor, cmd.Target, cmd.Reason);
                    broadcastAdmins = result.Ok;
                    break;

                case OidcAdminOp.Unban:
                    result = _oidcAccessStore.Unban(actor.CanonicalId, cmd.Target);
                    if (actorRole >= OidcRole.Admin && ClearAutoBanFromUnbanTarget(cmd.Target, actor.Callsign))
                    {
                        if (!result.Ok)
                        {
                            result = new OidcMutationResult(true, $"Cleared auto-ban for '{cmd.Target}'.", Modified: false);
                        }
                    }

                    broadcastAdmins = result.Ok;
                    break;

                case OidcAdminOp.SetWhitelistMode:
                    result = _oidcAccessStore.SetWhitelistMode(actor.CanonicalId, cmd.BoolArg);
                    if (result.Ok)
                    {
                        _registryReporter?.UpdateState(_players.Count, EffectiveWhitelistEnabled);
                        broadcastAdmins = true;
                    }

                    break;

                case OidcAdminOp.AllowlistAdd:
                    result = _oidcAccessStore.AddAllowlist(actor.CanonicalId, cmd.Target);
                    broadcastAdmins = result.Ok;
                    break;

                case OidcAdminOp.AllowlistRemove:
                    result = _oidcAccessStore.RemoveAllowlist(actor.CanonicalId, cmd.Target);
                    broadcastAdmins = result.Ok;
                    break;

                case OidcAdminOp.SetRole:
                    string roleTarget = ResolveCanonicalTarget(cmd.Target);
                    result = _oidcAccessStore.SetRole(actor.CanonicalId, roleTarget, cmd.RoleArg);
                    if (result.Ok)
                    {
                        roleChangedCanonicalId = roleTarget;
                        broadcastAdmins = true;
                    }

                    break;

                case OidcAdminOp.NextOperation:
                case OidcAdminOp.SwitchOperation:
                    result = HandleAdminOperationRotation(peerId, actor, actorRole, cmd);
                    broadcastAdmins = result.Ok;
                    break;

                case OidcAdminOp.SetPlayMode:
                    result = HandleAdminSetPlayMode(peerId, actor, actorRole, cmd);
                    broadcastAdmins = result.Ok;
                    break;

                default:
                    result = new OidcMutationResult(false, "Unknown admin command.");
                    break;
            }
        }
        finally
        {
            _oidcDeferAdminBroadcast = false;
        }

        if ((result.Modified || (result.Ok && cmd.Op == OidcAdminOp.Kick))
            && !string.IsNullOrEmpty(_oidcAccessStore.StoragePath))
        {
            TrySaveOidcAccessStore(_oidcAccessStore);
        }

        GD.Print($"[oidc-admin] actor={actor.CanonicalId} op={cmd.Op} target={cmd.Target} ok={result.Ok} msg={result.Message}");
        if (cmd.Op != OidcAdminOp.RequestState)
        {
            LogSecurityModeration("admin_command", actor.RemoteIp, actor.Callsign, cmd.Target, $"{cmd.Op} ok={result.Ok}");
        }

        // Refresh actor's own role and send immediate admin state reply.
        actorRole = _oidcAccessStore.GetRole(actor.CanonicalId);
        actor.Role = actorRole;
        SendOidcAdminState(peerId, actorRole, result.Message);

        if (roleChangedCanonicalId is not null)
        {
            NotifyRoleChangedPeers(roleChangedCanonicalId, excludePeerId: peerId);
        }

        if (broadcastAdmins)
        {
            BroadcastOidcAdminStateToAdmins(
                excludePeerId: peerId, statusMessage: string.Empty, skipCanonicalId: roleChangedCanonicalId);
        }

        return true;
    }

    private OidcMutationResult ExecuteOidcKick(
        OidcPeerSession actor, OidcRole actorRole, string rawTarget, string reason)
    {
        if (actorRole < OidcRole.Admin)
        {
            return new OidcMutationResult(false, "Permission denied: admin role required.");
        }

        List<long> matchedPeers = FindConnectedPeersForTarget(rawTarget);
        if (matchedPeers.Count == 0)
        {
            return new OidcMutationResult(false, $"No connected player matching '{rawTarget}'.");
        }

        string cleanReason = string.IsNullOrWhiteSpace(reason) ? "Kicked by administrator" : reason.Trim();
        int kicked = 0;
        for (int i = 0; i < matchedPeers.Count; i++)
        {
            long targetPeerId = matchedPeers[i];
            if (!_oidcSessions.TryGetValue(targetPeerId, out OidcPeerSession? targetSession))
            {
                continue;
            }

            OidcMutationResult auth = _oidcAccessStore!.AuthorizeKick(
                actor.CanonicalId, targetSession.CanonicalId, cleanReason);
            if (!auth.Ok)
            {
                return auth;
            }

            if (KickPeer(targetPeerId, cleanReason))
            {
                kicked++;
            }
        }

        return kicked > 0
            ? new OidcMutationResult(true, $"Kicked {kicked} player(s).", Modified: false)
            : new OidcMutationResult(false, $"No connected player matching '{rawTarget}'.");
    }

    private OidcMutationResult ExecuteOidcBanIdentity(
        OidcPeerSession actor, OidcRole actorRole, string rawTarget, string reason)
    {
        if (actorRole < OidcRole.Admin)
        {
            return new OidcMutationResult(false, "Permission denied: admin role required.");
        }

        string targetCanonicalId = ResolveCanonicalTarget(rawTarget);
        OidcMutationResult result = _oidcAccessStore!.BanIdentity(actor.CanonicalId, targetCanonicalId, reason);
        if (!result.Ok)
        {
            return result;
        }

        string cleanReason = string.IsNullOrWhiteSpace(reason) ? "Banned by administrator" : reason.Trim();
        var toKick = new List<long>();
        foreach ((long pid, OidcPeerSession session) in _oidcSessions)
        {
            if (string.Equals(session.CanonicalId, targetCanonicalId, StringComparison.Ordinal))
            {
                toKick.Add(pid);
            }
        }

        for (int i = 0; i < toKick.Count; i++)
        {
            KickPeer(toKick[i], cleanReason);
        }

        return result;
    }

    private OidcMutationResult ExecuteOidcBanIp(OidcPeerSession actor, string ipOrCidr, string reason)
    {
        OidcRole actorRole = _oidcAccessStore!.GetRole(actor.CanonicalId);
        if (actorRole < OidcRole.Admin)
        {
            return new OidcMutationResult(false, "Permission denied: admin role required.");
        }

        string trimmedRule = (ipOrCidr ?? string.Empty).Trim();
        int slash = trimmedRule.IndexOf('/');
        if (slash >= 0
            && int.TryParse(
                trimmedRule[(slash + 1)..],
                System.Globalization.NumberStyles.None,
                System.Globalization.CultureInfo.InvariantCulture,
                out int prefixLen)
            && prefixLen == 0)
        {
            return new OidcMutationResult(false, "Wildcard /0 IP bans are not allowed.");
        }

        // Probe the candidate rule via a throwaway store so CIDR parsing matches OidcAccessStore
        // identically before persisting anything that would lock out the actor, Owner, or >= role.
        var probeStore = new OidcAccessStore();
        const string probeActor = "probe://local|owner";
        probeStore.BootstrapOwner(probeActor);
        OidcMutationResult probeResult = probeStore.BanIp(probeActor, trimmedRule, "probe");
        if (!probeResult.Ok)
        {
            return new OidcMutationResult(false, probeResult.Message);
        }

        if (probeStore.IsIpBanned(actor.RemoteIp))
        {
            return new OidcMutationResult(false, "Cannot IP-ban an address range covering your own connection.");
        }

        foreach ((long pid, OidcPeerSession sess) in _oidcSessions)
        {
            if (!_players.ContainsKey(pid) && !_pending.ContainsKey(pid) && !IsOnlineOpsLobbyPeer(pid))
            {
                continue;
            }

            OidcRole targetRole = _oidcAccessStore.GetRole(sess.CanonicalId);
            if ((targetRole == OidcRole.Owner || targetRole >= actorRole)
                && probeStore.IsIpBanned(sess.RemoteIp))
            {
                return new OidcMutationResult(
                    false,
                    targetRole == OidcRole.Owner
                        ? "Cannot IP-ban an address range covering the server owner."
                        : "Cannot IP-ban an address range covering an equal or higher role.");
            }
        }

        OidcMutationResult result = _oidcAccessStore.BanIp(actor.CanonicalId, trimmedRule, reason);
        if (!result.Ok)
        {
            return result;
        }

        string cleanReason = string.IsNullOrWhiteSpace(reason) ? "Banned by administrator" : reason.Trim();
        var toKick = new List<long>();
        foreach ((long pid, ServerPlayer player) in _players)
        {
            if (!_oidcAccessStore.IsIpBanned(player.RemoteIp))
            {
                continue;
            }

            OidcRole targetRole = _oidcSessions.TryGetValue(pid, out OidcPeerSession? sess)
                ? _oidcAccessStore.GetRole(sess.CanonicalId)
                : OidcRole.Player;
            if (targetRole == OidcRole.Owner || targetRole >= actorRole)
            {
                continue;
            }

            toKick.Add(pid);
        }

        foreach ((long pid, OnlineLobbyPeer lobbyPeer) in _onlineLobbyPeers)
        {
            if (_players.ContainsKey(pid) || !_oidcAccessStore.IsIpBanned(lobbyPeer.RemoteIp))
            {
                continue;
            }

            OidcRole targetRole = _oidcSessions.TryGetValue(pid, out OidcPeerSession? sess)
                ? _oidcAccessStore.GetRole(sess.CanonicalId)
                : OidcRole.Player;
            if (targetRole == OidcRole.Owner || targetRole >= actorRole)
            {
                continue;
            }

            toKick.Add(pid);
        }

        foreach ((long pid, PendingPeer pending) in _pending)
        {
            if (_oidcAccessStore.IsIpBanned(pending.RemoteIp))
            {
                toKick.Add(pid);
            }
        }

        for (int i = 0; i < toKick.Count; i++)
        {
            KickPeer(toKick[i], cleanReason);
        }

        return result;
    }

    private string ResolveCanonicalTarget(string rawTarget)
    {
        string trimmed = (rawTarget ?? string.Empty).Trim();
        if (trimmed.Contains('|', StringComparison.Ordinal))
        {
            return trimmed;
        }

        if (trimmed.Contains('@', StringComparison.Ordinal))
        {
            foreach ((long pid, OidcPeerSession session) in _oidcSessions)
            {
                if ((_players.ContainsKey(pid) || IsOnlineOpsLobbyPeer(pid))
                    && !string.IsNullOrEmpty(session.VerifiedEmail)
                    && string.Equals(session.VerifiedEmail, trimmed, StringComparison.OrdinalIgnoreCase))
                {
                    return session.CanonicalId;
                }
            }

            return trimmed;
        }

        List<long> matched = FindConnectedPeersForTarget(trimmed);
        if (matched.Count == 1 && _oidcSessions.TryGetValue(matched[0], out OidcPeerSession? matchedSession))
        {
            return matchedSession.CanonicalId;
        }

        return trimmed;
    }

    private List<long> FindConnectedPeersForTarget(string rawTarget)
    {
        var matches = new List<long>();
        string trimmed = (rawTarget ?? string.Empty).Trim();
        if (string.IsNullOrEmpty(trimmed))
        {
            return matches;
        }

        if (long.TryParse(trimmed, out long targetPeerId)
            && (_players.ContainsKey(targetPeerId) || IsOnlineOpsLobbyPeer(targetPeerId)))
        {
            matches.Add(targetPeerId);
            return matches;
        }

        foreach ((long pid, OidcPeerSession session) in _oidcSessions)
        {
            if ((_players.ContainsKey(pid) || IsOnlineOpsLobbyPeer(pid))
                && string.Equals(session.CanonicalId, trimmed, StringComparison.Ordinal))
            {
                matches.Add(pid);
            }
        }

        if (matches.Count > 0)
        {
            return matches;
        }

        var seen = new HashSet<long>();
        foreach ((long pid, ServerPlayer player) in _players)
        {
            if (!string.IsNullOrEmpty(player.Callsign)
                && string.Equals(player.Callsign, trimmed, StringComparison.OrdinalIgnoreCase)
                && seen.Add(pid))
            {
                matches.Add(pid);
            }
        }

        foreach ((long pid, OnlineLobbyPeer lobbyPeer) in _onlineLobbyPeers)
        {
            if (!string.IsNullOrEmpty(lobbyPeer.Callsign)
                && string.Equals(lobbyPeer.Callsign, trimmed, StringComparison.OrdinalIgnoreCase)
                && seen.Add(pid))
            {
                matches.Add(pid);
            }
        }

        return matches;
    }

    private void NotifyRoleChangedPeers(string canonicalId, long excludePeerId)
    {
        if (_oidcAccessStore is null)
        {
            return;
        }

        OidcRole updatedRole = _oidcAccessStore.GetRole(canonicalId);
        foreach ((long pid, OidcPeerSession session) in _oidcSessions)
        {
            if (pid == excludePeerId || (!_players.ContainsKey(pid) && !IsOnlineOpsLobbyPeer(pid)))
            {
                continue;
            }

            if (string.Equals(session.CanonicalId, canonicalId, StringComparison.Ordinal))
            {
                session.Role = updatedRole;
                SendOidcAdminState(pid, updatedRole, $"Your server role is now {OidcNetProtocol.FormatRole(updatedRole)}.");
            }
        }
    }

    private void BroadcastOidcAdminStateToAdmins(
        long excludePeerId, string statusMessage, string? skipCanonicalId = null)
    {
        if (!IsOidcMode || _oidcAccessStore is null || _multiplayer is null)
        {
            return;
        }

        List<OidcAdminPeerEntry>? cachedPeers = null;
        foreach ((long pid, OidcPeerSession session) in _oidcSessions)
        {
            if (pid == excludePeerId
                || (!_players.ContainsKey(pid) && !IsOnlineOpsLobbyPeer(pid))
                || (skipCanonicalId is not null
                    && string.Equals(session.CanonicalId, skipCanonicalId, StringComparison.Ordinal)))
            {
                continue;
            }

            OidcRole role = _oidcAccessStore.GetRole(session.CanonicalId);
            session.Role = role;
            if (role < OidcRole.Admin)
            {
                continue;
            }

            cachedPeers ??= BuildOidcAdminPeerEntries();
            OidcAdminStatePacket packet = MergeAutoBansIntoAdminState(
                _oidcAccessStore.BuildAdminStatePacket(role, statusMessage, cachedPeers), role);
            _multiplayer.SendBytes(
                OidcNetProtocol.EncodeAdminState(packet), (int)pid,
                MultiplayerPeer.TransferModeEnum.Reliable, 0);
        }
    }

    private void SendOidcAdminState(long peerId, OidcRole role, string statusMessage)
    {
        if (_oidcAccessStore is null || _multiplayer is null)
        {
            return;
        }

        IReadOnlyList<OidcAdminPeerEntry>? peers = role >= OidcRole.Admin ? BuildOidcAdminPeerEntries() : null;
        OidcAdminStatePacket packet = MergeAutoBansIntoAdminState(
            _oidcAccessStore.BuildAdminStatePacket(role, statusMessage, peers), role);
        _multiplayer.SendBytes(
            OidcNetProtocol.EncodeAdminState(packet), (int)peerId,
            MultiplayerPeer.TransferModeEnum.Reliable, 0);
    }

    private List<OidcAdminPeerEntry> BuildOidcAdminPeerEntries()
    {
        var list = new List<OidcAdminPeerEntry>(_players.Count + _onlineLobbyPeers.Count);
        var seen = new HashSet<long>();
        foreach ((long pid, ServerPlayer player) in _players)
        {
            seen.Add(pid);
            list.Add(BuildOidcAdminPeerEntry(pid, player.Callsign));
        }

        foreach ((long pid, OnlineLobbyPeer lobbyPeer) in _onlineLobbyPeers)
        {
            if (seen.Add(pid))
            {
                list.Add(BuildOidcAdminPeerEntry(pid, lobbyPeer.Callsign));
            }
        }

        list.Sort((a, b) => a.PeerId.CompareTo(b.PeerId));
        return list;
    }

    private OidcAdminPeerEntry BuildOidcAdminPeerEntry(long pid, string callsign)
    {
        string canonicalId = string.Empty;
        OidcRole role = OidcRole.Player;
        if (_oidcSessions.TryGetValue(pid, out OidcPeerSession? session))
        {
            canonicalId = session.CanonicalId;
            role = _oidcAccessStore?.GetRole(canonicalId) ?? session.Role;
            session.Role = role;
        }

        return new OidcAdminPeerEntry(pid, callsign, canonicalId, role);
    }

    private int CountOidcPendingForIp(string normalizedIp)
    {
        int count = 0;
        foreach ((long pid, OidcPendingState state) in _oidcPending)
        {
            if (_pending.ContainsKey(pid)
                && string.Equals(state.NormalizedIp, normalizedIp, StringComparison.Ordinal))
            {
                count++;
            }
        }

        return count;
    }

    private static string NormalizePendingIp(string remoteIp)
    {
        if (NetAccessControl.TryNormalizeIpAddress(remoteIp, out IPAddress normalized))
        {
            return normalized.ToString();
        }

        return (remoteIp ?? string.Empty).Trim();
    }

    private static void TrySaveOidcAccessStore(OidcAccessStore store)
    {
        try
        {
            store.Save();
        }
        catch (Exception ex)
        {
            GD.PushError($"[oidc] Failed to persist access file '{store.StoragePath}': {ex.Message}");
        }
    }
}
