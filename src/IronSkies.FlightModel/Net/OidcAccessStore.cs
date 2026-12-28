using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.Json;

namespace IronSkies.FlightModel.Net;

/// <summary>Result of evaluating an OIDC-authenticated player's access to the server.</summary>
public readonly record struct OidcAccessDecision(
    AccessDecisionKind Kind,
    string Reason,
    OidcRole Role,
    bool BootstrappedOwner = false,
    bool RoleResolved = false);

/// <summary>Result of an operator RBAC mutation on <see cref="OidcAccessStore"/>.</summary>
public readonly record struct OidcMutationResult(bool Ok, string Message, bool Modified = false);

/// <summary>Bounded audit log record stored in <see cref="OidcAccessStore"/>.</summary>
public sealed record OidcAuditEntry(
    DateTimeOffset TimestampUtc, string Actor, string Action, string Target, string Detail);

/// <summary>
/// Thread-safe, engine-free OIDC identity access control store: roles (Owner/Admin/Player),
/// one-time owner bootstrap, verified-email &amp; <c>iss|sub</c> allowlist, identity &amp; IP/CIDR bans,
/// bounded audit log, and atomic mode-0600 JSON persistence (ADR-0062 / Spec 0125).
/// </summary>
public sealed class OidcAccessStore
{
    public const int MaxAuditEntries = 500;
    public const string ConfigAdminPrefix = "config:";
    private const string DefaultBanReason = "Banned by administrator";
    private const string DefaultNotWhitelistedReason = "Not on server allowlist";

    private readonly struct IpCidrRule
    {
        public readonly byte[] NetworkBytes;
        public readonly int PrefixLength;
        public readonly AddressFamily Family;
        public readonly string Canonical;

        public IpCidrRule(byte[] networkBytes, int prefixLength, AddressFamily family, string canonical)
        {
            NetworkBytes = networkBytes;
            PrefixLength = prefixLength;
            Family = family;
            Canonical = canonical;
        }

        public bool Matches(IPAddress address)
        {
            IPAddress norm = address.IsIPv4MappedToIPv6 ? address.MapToIPv4() : address;
            if (norm.AddressFamily != Family) return false;
            byte[] candidate = norm.GetAddressBytes();
            if (candidate.Length != NetworkBytes.Length) return false;
            int fullBytes = PrefixLength / 8;
            for (int i = 0; i < fullBytes; i++)
                if (candidate[i] != NetworkBytes[i]) return false;
            int remBits = PrefixLength % 8;
            if (remBits > 0)
            {
                byte mask = (byte)(0xFF << (8 - remBits));
                if ((candidate[fullBytes] & mask) != (NetworkBytes[fullBytes] & mask)) return false;
            }

            return true;
        }
    }

    private sealed class StoredBan
    {
        public required string Id;
        public required string Target;
        public bool IsIpRule;
        public IpCidrRule? IpRule;
        public string Reason = "";
        public DateTimeOffset CreatedUtc;
        public string Actor = "";
    }

    private readonly object _sync = new();
    private readonly Func<DateTimeOffset> _utcNow;
    private readonly Dictionary<string, OidcRole> _roles = new(StringComparer.Ordinal);
    private readonly HashSet<string> _adminEmails = new(StringComparer.OrdinalIgnoreCase);
    private readonly HashSet<string> _configuredAdminIdentities = new(StringComparer.Ordinal);
    private readonly HashSet<string> _configuredAdminEmails = new(StringComparer.OrdinalIgnoreCase);
    private readonly HashSet<string> _sessionConfiguredEmailAdmins = new(StringComparer.Ordinal);
    private readonly HashSet<string> _sessionIdpAdmins = new(StringComparer.Ordinal);
    private readonly HashSet<string> _allowlistIdentities = new(StringComparer.Ordinal);
    private readonly HashSet<string> _allowlistEmails = new(StringComparer.OrdinalIgnoreCase);
    private readonly Dictionary<string, StoredBan> _identityBans = new(StringComparer.Ordinal);
    private readonly Dictionary<string, StoredBan> _ipBans = new(StringComparer.Ordinal);
    private readonly List<OidcAuditEntry> _auditLog = new();
    private string? _bootstrapOwnerEmail;
    private long _nextBanSequence = 1;
    private bool _whitelistEnabled;

    public OidcAccessStore(Func<DateTimeOffset>? utcNow = null) =>
        _utcNow = utcNow ?? (() => DateTimeOffset.UtcNow);

    public bool WhitelistEnabled
    {
        get { lock (_sync) { return _whitelistEnabled; } }
        set { lock (_sync) { _whitelistEnabled = value; } }
    }

    public string? StoragePath { get; set; }
    public bool HasOwner { get { lock (_sync) { return HasOwnerLocked(); } } }
    public string? PendingBootstrapOwnerEmail { get { lock (_sync) { return _bootstrapOwnerEmail; } } }
    public int AllowlistCount { get { lock (_sync) { return _allowlistIdentities.Count + _allowlistEmails.Count; } } }
    public int BanCount { get { lock (_sync) { return _identityBans.Count + _ipBans.Count; } } }

    /// <summary>
    /// Configures one-time owner bootstrap from normalized email or canonical <c>iss|sub</c>.
    /// No-op when an owner already exists in persisted state.
    /// </summary>
    public bool BootstrapOwner(string? ownerSpec)
    {
        if (string.IsNullOrWhiteSpace(ownerSpec)) return false;
        string trimmed = ownerSpec.Trim();
        lock (_sync)
        {
            if (HasOwnerLocked()) return false;
            if (IsValidCanonicalId(trimmed))
            {
                _roles[trimmed] = OidcRole.Owner;
                _bootstrapOwnerEmail = null;
                AppendAuditLocked("system", "bootstrap_owner", trimmed, "direct canonical id");
                return true;
            }

            if (TryNormalizeEmail(trimmed, out string email))
            {
                _bootstrapOwnerEmail = email;
                AppendAuditLocked("system", "bootstrap_owner_pending", email, "awaiting verified login");
                return true;
            }

            return false;
        }
    }

    /// <summary>
    /// Configures runtime-only server admins from CLI/env (<c>--oidc-admin</c> / <c>IRON_SKIES_ADMINS</c>).
    /// Never serialized to <c>oidc-access.json</c> so removing an entry revokes admin on restart.
    /// </summary>
    public int ConfigureStaticAdmins(IEnumerable<string>? adminSpecs, out List<string> invalidSpecs)
    {
        invalidSpecs = new List<string>();
        lock (_sync)
        {
            _configuredAdminIdentities.Clear();
            _configuredAdminEmails.Clear();
            _sessionConfiguredEmailAdmins.Clear();
            if (adminSpecs is null) return 0;
            int added = 0;
            foreach (string raw in adminSpecs)
            {
                if (string.IsNullOrWhiteSpace(raw)) continue;
                string trimmed = raw.Trim();
                if (IsValidCanonicalId(trimmed))
                {
                    if (_configuredAdminIdentities.Add(trimmed)) added++;
                }
                else if (TryNormalizeEmail(trimmed, out string email))
                {
                    if (_configuredAdminEmails.Add(email)) added++;
                }
                else
                {
                    invalidSpecs.Add(trimmed);
                }
            }

            return added;
        }
    }

    public int ConfigureStaticAdmins(IEnumerable<string>? adminSpecs) =>
        ConfigureStaticAdmins(adminSpecs, out _);

    public OidcRole GetRole(string? canonicalId)
    {
        if (string.IsNullOrEmpty(canonicalId)) return OidcRole.Player;
        lock (_sync) { return GetRoleLocked(canonicalId); }
    }

    public bool IsIpBanned(string? remoteIp)
    {
        if (!NetAccessControl.TryNormalizeIpAddress(remoteIp, out IPAddress ip)) return false;
        lock (_sync) { return FindIpBanLocked(ip) is not null; }
    }

    public OidcAccessDecision EvaluateAccess(
        OidcValidatedIdentity identity, string? remoteIp, OidcAuthMode mode)
    {
        ArgumentNullException.ThrowIfNull(identity);
        lock (_sync)
        {
            if (_identityBans.TryGetValue(identity.CanonicalId, out StoredBan? idBan))
                return new OidcAccessDecision(
                    AccessDecisionKind.Banned, NonEmptyOr(idBan.Reason, DefaultBanReason), GetRoleLocked(identity.CanonicalId));

            if (_ipBans.Count > 0 && NetAccessControl.TryNormalizeIpAddress(remoteIp, out IPAddress ip)
                && FindIpBanLocked(ip) is { } ipBan)
                return new OidcAccessDecision(
                    AccessDecisionKind.Banned, NonEmptyOr(ipBan.Reason, DefaultBanReason), GetRoleLocked(identity.CanonicalId));

            bool bootstrapped = false;
            bool roleResolved = false;
            string verifiedEmail = string.Empty;
            bool hasVerifiedEmail = identity.EmailVerified && TryNormalizeEmail(identity.Email, out verifiedEmail);
            if (!string.IsNullOrEmpty(_bootstrapOwnerEmail)
                && !HasOwnerLocked()
                && hasVerifiedEmail
                && string.Equals(verifiedEmail, _bootstrapOwnerEmail, StringComparison.OrdinalIgnoreCase))
            {
                _roles[identity.CanonicalId] = OidcRole.Owner;
                _bootstrapOwnerEmail = null;
                bootstrapped = true;
                AppendAuditLocked("system", "bootstrap_owner_resolved", identity.CanonicalId, "verified email");
            }

            if (identity.HasAdminClaim)
                _sessionIdpAdmins.Add(identity.CanonicalId);
            else
                _sessionIdpAdmins.Remove(identity.CanonicalId);

            if (hasVerifiedEmail && _configuredAdminEmails.Contains(verifiedEmail))
                _sessionConfiguredEmailAdmins.Add(identity.CanonicalId);
            else
                _sessionConfiguredEmailAdmins.Remove(identity.CanonicalId);

            if (hasVerifiedEmail && _adminEmails.Remove(verifiedEmail))
            {
                if (!_roles.TryGetValue(identity.CanonicalId, out OidcRole currentRole) || currentRole < OidcRole.Admin)
                    _roles[identity.CanonicalId] = OidcRole.Admin;
                roleResolved = true;
                AppendAuditLocked("system", "admin_email_resolved", identity.CanonicalId, "verified email");
            }

            OidcRole role = GetRoleLocked(identity.CanonicalId);
            bool enforceWhitelist = mode == OidcAuthMode.OidcWhitelist
                || (mode == OidcAuthMode.Oidc && _whitelistEnabled);
            if (!enforceWhitelist || role >= OidcRole.Admin || _allowlistIdentities.Contains(identity.CanonicalId))
                return new OidcAccessDecision(AccessDecisionKind.Allowed, string.Empty, role, bootstrapped, roleResolved);

            if (hasVerifiedEmail && _allowlistEmails.Contains(verifiedEmail))
                return new OidcAccessDecision(AccessDecisionKind.Allowed, string.Empty, role, bootstrapped, roleResolved);

            return new OidcAccessDecision(
                AccessDecisionKind.NotWhitelisted, DefaultNotWhitelistedReason, role, bootstrapped, roleResolved);
        }
    }

    public OidcMutationResult AuthorizeKick(string actorCanonicalId, string targetCanonicalId, string? reason = null)
    {
        lock (_sync)
        {
            if (!CheckTargetHierarchyLocked(actorCanonicalId, targetCanonicalId, "kick", out OidcMutationResult denied))
                return denied;
            AppendAuditLocked(actorCanonicalId, "kick", targetCanonicalId,
                SanitizeText(reason, OidcNetProtocol.MaxAdminReasonUtf8Bytes));
            return new OidcMutationResult(true, "Kick authorized.", Modified: false);
        }
    }

    public OidcMutationResult BanIdentity(string actorCanonicalId, string targetCanonicalId, string? reason = null)
    {
        if (!IsValidCanonicalId(targetCanonicalId))
            return new OidcMutationResult(false, "Invalid canonical identity (expected issuer|subject).");
        string target = targetCanonicalId.Trim();
        lock (_sync)
        {
            if (!CheckTargetHierarchyLocked(actorCanonicalId, target, "ban", out OidcMutationResult denied))
                return denied;

            bool exists = _identityBans.TryGetValue(target, out StoredBan? existing);
            if (!exists && _identityBans.Count + _ipBans.Count >= OidcNetProtocol.MaxBanEntries)
                return new OidcMutationResult(false, $"Ban list is full (max {OidcNetProtocol.MaxBanEntries}).");

            string cleanReason = SanitizeText(reason, OidcNetProtocol.MaxAdminReasonUtf8Bytes);
            string id = exists ? existing!.Id : AllocateBanIdLocked();
            _identityBans[target] = new StoredBan
            {
                Id = id, Target = target, IsIpRule = false,
                Reason = cleanReason, CreatedUtc = _utcNow(), Actor = actorCanonicalId,
            };
            AppendAuditLocked(actorCanonicalId, "ban_identity", target, cleanReason);
            return new OidcMutationResult(true, $"Banned identity {target}.", Modified: true);
        }
    }

    public OidcMutationResult BanIp(string actorCanonicalId, string ipOrCidr, string? reason = null)
    {
        if (!TryParseIpOrCidr(ipOrCidr, out IpCidrRule rule))
            return new OidcMutationResult(false, "Invalid IP or CIDR rule.");
        lock (_sync)
        {
            if (GetRoleLocked(actorCanonicalId) < OidcRole.Admin)
                return new OidcMutationResult(false, "Permission denied: admin role required.");

            bool exists = _ipBans.TryGetValue(rule.Canonical, out StoredBan? existing);
            if (!exists && _identityBans.Count + _ipBans.Count >= OidcNetProtocol.MaxBanEntries)
                return new OidcMutationResult(false, $"Ban list is full (max {OidcNetProtocol.MaxBanEntries}).");

            string cleanReason = SanitizeText(reason, OidcNetProtocol.MaxAdminReasonUtf8Bytes);
            string id = exists ? existing!.Id : AllocateBanIdLocked();
            _ipBans[rule.Canonical] = new StoredBan
            {
                Id = id, Target = rule.Canonical, IsIpRule = true, IpRule = rule,
                Reason = cleanReason, CreatedUtc = _utcNow(), Actor = actorCanonicalId,
            };
            AppendAuditLocked(actorCanonicalId, "ban_ip", rule.Canonical, cleanReason);
            return new OidcMutationResult(true, $"Banned IP/CIDR {rule.Canonical}.", Modified: true);
        }
    }

    public OidcMutationResult Unban(string actorCanonicalId, string idOrTarget)
    {
        if (string.IsNullOrWhiteSpace(idOrTarget))
            return new OidcMutationResult(false, "Ban identifier or target is required.");
        string key = idOrTarget.Trim();
        lock (_sync)
        {
            if (GetRoleLocked(actorCanonicalId) < OidcRole.Admin)
                return new OidcMutationResult(false, "Permission denied: admin role required.");

            if (_identityBans.Remove(key))
            {
                AppendAuditLocked(actorCanonicalId, "unban", key, "by identity");
                return new OidcMutationResult(true, $"Unbanned {key}.", Modified: true);
            }

            if (TryParseIpOrCidr(key, out IpCidrRule rule) && _ipBans.Remove(rule.Canonical))
            {
                AppendAuditLocked(actorCanonicalId, "unban", rule.Canonical, "by ip");
                return new OidcMutationResult(true, $"Unbanned {rule.Canonical}.", Modified: true);
            }

            if (TryRemoveBanByIdLocked(_identityBans, key, out string removedTarget)
                || TryRemoveBanByIdLocked(_ipBans, key, out removedTarget))
            {
                AppendAuditLocked(actorCanonicalId, "unban", removedTarget, $"by id {key}");
                return new OidcMutationResult(true, $"Unbanned {removedTarget}.", Modified: true);
            }

            return new OidcMutationResult(false, $"No ban matching '{key}'.");
        }
    }

    public OidcMutationResult SetWhitelistMode(string actorCanonicalId, bool enabled)
    {
        lock (_sync)
        {
            if (GetRoleLocked(actorCanonicalId) < OidcRole.Admin)
                return new OidcMutationResult(false, "Permission denied: admin role required.");
            bool changed = _whitelistEnabled != enabled;
            _whitelistEnabled = enabled;
            AppendAuditLocked(actorCanonicalId, "set_whitelist", enabled ? "on" : "off", string.Empty);
            return new OidcMutationResult(true, enabled ? "Whitelist enabled." : "Whitelist disabled.", Modified: changed);
        }
    }

    public OidcMutationResult AddAllowlist(string actorCanonicalId, string entry)
    {
        if (string.IsNullOrWhiteSpace(entry))
            return new OidcMutationResult(false, "Allowlist entry is required.");
        string trimmed = entry.Trim();
        lock (_sync)
        {
            if (GetRoleLocked(actorCanonicalId) < OidcRole.Admin)
                return new OidcMutationResult(false, "Permission denied: admin role required.");
            if (IsValidCanonicalId(trimmed))
            {
                if (!_allowlistIdentities.Contains(trimmed)
                    && _allowlistIdentities.Count + _allowlistEmails.Count >= OidcNetProtocol.MaxAllowlistEntries)
                    return new OidcMutationResult(false, $"Allowlist is full (max {OidcNetProtocol.MaxAllowlistEntries}).");
                bool added = _allowlistIdentities.Add(trimmed);
                if (added) AppendAuditLocked(actorCanonicalId, "allowlist_add", trimmed, "canonical id");
                return new OidcMutationResult(true,
                    added ? $"Added {trimmed} to allowlist." : $"{trimmed} already on allowlist.", Modified: added);
            }

            if (TryNormalizeEmail(trimmed, out string email))
            {
                if (!_allowlistEmails.Contains(email)
                    && _allowlistIdentities.Count + _allowlistEmails.Count >= OidcNetProtocol.MaxAllowlistEntries)
                    return new OidcMutationResult(false, $"Allowlist is full (max {OidcNetProtocol.MaxAllowlistEntries}).");
                bool added = _allowlistEmails.Add(email);
                if (added) AppendAuditLocked(actorCanonicalId, "allowlist_add", email, "email");
                return new OidcMutationResult(true,
                    added ? $"Added {email} to allowlist." : $"{email} already on allowlist.", Modified: added);
            }

            return new OidcMutationResult(false, "Allowlist entry must be a valid email or issuer|subject.");
        }
    }

    public OidcMutationResult RemoveAllowlist(string actorCanonicalId, string entry)
    {
        if (string.IsNullOrWhiteSpace(entry))
            return new OidcMutationResult(false, "Allowlist entry is required.");
        string trimmed = entry.Trim();
        lock (_sync)
        {
            if (GetRoleLocked(actorCanonicalId) < OidcRole.Admin)
                return new OidcMutationResult(false, "Permission denied: admin role required.");
            if (_allowlistIdentities.Remove(trimmed))
            {
                AppendAuditLocked(actorCanonicalId, "allowlist_remove", trimmed, "canonical id");
                return new OidcMutationResult(true, $"Removed {trimmed} from allowlist.", Modified: true);
            }

            if (TryNormalizeEmail(trimmed, out string email) && _allowlistEmails.Remove(email))
            {
                AppendAuditLocked(actorCanonicalId, "allowlist_remove", email, "email");
                return new OidcMutationResult(true, $"Removed {email} from allowlist.", Modified: true);
            }

            return new OidcMutationResult(false, $"No allowlist entry matching '{trimmed}'.");
        }
    }

    public OidcMutationResult SetRole(string actorCanonicalId, string targetIdentityOrEmail, OidcRole newRole)
    {
        if (string.IsNullOrWhiteSpace(targetIdentityOrEmail))
            return new OidcMutationResult(false, "Admin target (email or issuer|subject) is required.");
        if (newRole is not (OidcRole.Player or OidcRole.Admin))
            return new OidcMutationResult(false, "Role can only be set to Player or Admin.");

        string target = targetIdentityOrEmail.Trim();
        lock (_sync)
        {
            if (GetRoleLocked(actorCanonicalId) != OidcRole.Owner)
                return new OidcMutationResult(false, "Permission denied: only the server owner can change roles.");

            if (IsValidCanonicalId(target))
            {
                if (GetRoleLocked(target) == OidcRole.Owner)
                    return new OidcMutationResult(false, "Cannot modify the server owner's role.");

                if (newRole == OidcRole.Player)
                {
                    bool removed = _roles.Remove(target);
                    if (IsExternalAdminGrantLocked(target))
                    {
                        if (removed) AppendAuditLocked(actorCanonicalId, "set_role", target, "removed persisted admin; still config/idp admin");
                        return new OidcMutationResult(
                            false, "Cannot remove admin: granted by server config (--oidc-admin) or IdP claim.", Modified: removed);
                    }

                    AppendAuditLocked(actorCanonicalId, "set_role", target, "player");
                    return new OidcMutationResult(true, $"Set {target} role to player.", Modified: removed);
                }

                bool alreadyAdmin = _roles.TryGetValue(target, out OidcRole prev) && prev == OidcRole.Admin;
                if (!alreadyAdmin && CountPersistedAdminsLocked() >= OidcNetProtocol.MaxAdminEntries)
                    return new OidcMutationResult(false, $"Admin list is full (max {OidcNetProtocol.MaxAdminEntries}).");
                _roles[target] = OidcRole.Admin;
                AppendAuditLocked(actorCanonicalId, "set_role", target, "admin");
                return new OidcMutationResult(true, $"Set {target} role to admin.", Modified: !alreadyAdmin);
            }

            if (TryNormalizeEmail(target, out string email))
            {
                if (newRole == OidcRole.Admin)
                {
                    if (!_adminEmails.Contains(email) && CountPersistedAdminsLocked() >= OidcNetProtocol.MaxAdminEntries)
                        return new OidcMutationResult(false, $"Admin list is full (max {OidcNetProtocol.MaxAdminEntries}).");
                    bool added = _adminEmails.Add(email);
                    if (added) AppendAuditLocked(actorCanonicalId, "set_role_email", email, "admin");
                    return new OidcMutationResult(true,
                        added ? $"Added {email} as pending admin (applies on verified sign-in)." : $"{email} is already a pending admin.",
                        Modified: added);
                }

                if (_adminEmails.Remove(email))
                {
                    AppendAuditLocked(actorCanonicalId, "set_role_email", email, "player");
                    return new OidcMutationResult(true, $"Removed {email} from pending admins.", Modified: true);
                }

                if (_configuredAdminEmails.Contains(email))
                    return new OidcMutationResult(false, "Cannot remove admin: configured via server config (--oidc-admin).");

                return new OidcMutationResult(false, $"No pending admin email matching '{email}'.");
            }

            return new OidcMutationResult(false, "Invalid admin target (expected verified email or issuer|subject).");
        }
    }

    public IReadOnlyList<string> GetAdminEntries()
    {
        lock (_sync)
        {
            var entries = new List<string>();
            foreach ((string id, OidcRole role) in _roles)
                if (role == OidcRole.Admin) entries.Add(id);
            foreach (string email in _adminEmails) entries.Add(email);
            entries.Sort(StringComparer.OrdinalIgnoreCase);

            var cfgEntries = new List<string>(_configuredAdminIdentities.Count + _configuredAdminEmails.Count);
            foreach (string id in _configuredAdminIdentities) cfgEntries.Add(ConfigAdminPrefix + id);
            foreach (string email in _configuredAdminEmails) cfgEntries.Add(ConfigAdminPrefix + email);
            cfgEntries.Sort(StringComparer.OrdinalIgnoreCase);
            entries.AddRange(cfgEntries);
            return entries;
        }
    }

    public IReadOnlyDictionary<string, OidcRole> GetRoles()
    {
        lock (_sync) { return new Dictionary<string, OidcRole>(_roles, StringComparer.Ordinal); }
    }

    public IReadOnlyList<string> GetAllowlistEntries()
    {
        lock (_sync)
        {
            var list = new List<string>(_allowlistIdentities.Count + _allowlistEmails.Count);
            list.AddRange(_allowlistIdentities);
            list.AddRange(_allowlistEmails);
            list.Sort(StringComparer.OrdinalIgnoreCase);
            return list;
        }
    }

    public IReadOnlyList<OidcAdminBanEntry> GetBanEntries()
    {
        lock (_sync)
        {
            var list = new List<OidcAdminBanEntry>(_identityBans.Count + _ipBans.Count);
            foreach (StoredBan b in _identityBans.Values) list.Add(new OidcAdminBanEntry(b.Id, b.Target, b.Reason, b.CreatedUtc));
            foreach (StoredBan b in _ipBans.Values) list.Add(new OidcAdminBanEntry(b.Id, b.Target, b.Reason, b.CreatedUtc));
            list.Sort((a, b) => StringComparer.Ordinal.Compare(a.Id, b.Id));
            return list;
        }
    }

    public IReadOnlyList<OidcAuditEntry> GetAuditLog() { lock (_sync) { return _auditLog.ToArray(); } }

    public OidcAdminStatePacket BuildAdminStatePacket(
        OidcRole callerRole, string statusMessage, IReadOnlyList<OidcAdminPeerEntry>? connectedPeers)
    {
        string safeStatus = SanitizeText(statusMessage, OidcNetProtocol.MaxStatusMessageUtf8Bytes);
        if (callerRole < OidcRole.Admin)
            return new OidcAdminStatePacket(
                callerRole, WhitelistEnabled, safeStatus,
                Array.Empty<OidcAdminPeerEntry>(), Array.Empty<string>(), Array.Empty<OidcAdminBanEntry>(),
                Array.Empty<string>());

        return new OidcAdminStatePacket(
            callerRole, WhitelistEnabled, safeStatus,
            CapList(connectedPeers ?? Array.Empty<OidcAdminPeerEntry>(), OidcNetProtocol.MaxRosterEntries),
            CapList(GetAllowlistEntries(), OidcNetProtocol.MaxAllowlistEntries),
            CapList(GetBanEntries(), OidcNetProtocol.MaxBanEntries),
            callerRole == OidcRole.Owner
                ? CapList(GetAdminEntries(), OidcNetProtocol.MaxAdminEntries)
                : Array.Empty<string>());
    }

    private static IReadOnlyList<T> CapList<T>(IReadOnlyList<T> items, int max)
    {
        if (items.Count <= max) return items;
        var capped = new T[max];
        for (int i = 0; i < max; i++) capped[i] = items[i];
        return capped;
    }

    public bool Load(string path)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(path);
        StoragePath = path;
        if (!File.Exists(path)) return false;

        using JsonDocument doc = JsonDocument.Parse(File.ReadAllText(path, Encoding.UTF8));
        JsonElement root = doc.RootElement;
        if (root.ValueKind != JsonValueKind.Object)
            throw new FormatException("OIDC access store JSON root must be an object.");

        lock (_sync)
        {
            _roles.Clear();
            _adminEmails.Clear();
            _allowlistIdentities.Clear();
            _allowlistEmails.Clear();
            _identityBans.Clear();
            _ipBans.Clear();
            _auditLog.Clear();
            _bootstrapOwnerEmail = null;
            _whitelistEnabled = root.TryGetProperty("whitelistEnabled", out JsonElement wlEl)
                && wlEl.ValueKind == JsonValueKind.True;
            _nextBanSequence = root.TryGetProperty("nextBanSequence", out JsonElement seqEl)
                && seqEl.TryGetInt64(out long seq) && seq > 0 ? seq : 1;

            if (TryNormalizeEmail(GetStr(root, "bootstrapOwnerEmail"), out string bootEmail))
                _bootstrapOwnerEmail = bootEmail;

            if (root.TryGetProperty("roles", out JsonElement rolesEl) && rolesEl.ValueKind == JsonValueKind.Object)
            {
                foreach (JsonProperty p in rolesEl.EnumerateObject())
                    if (IsValidCanonicalId(p.Name) && p.Value.ValueKind == JsonValueKind.String
                        && OidcNetProtocol.TryParseRole(p.Value.GetString(), out OidcRole r) && r >= OidcRole.Admin)
                        _roles[p.Name] = r;
            }

            if (root.TryGetProperty("adminEmails", out JsonElement adminEmailEl) && adminEmailEl.ValueKind == JsonValueKind.Array)
            {
                foreach (JsonElement item in adminEmailEl.EnumerateArray())
                    if (item.ValueKind == JsonValueKind.String && TryNormalizeEmail(item.GetString(), out string em))
                        _adminEmails.Add(em);
            }

            if (root.TryGetProperty("allowlist", out JsonElement allowEl) && allowEl.ValueKind == JsonValueKind.Array)
            {
                foreach (JsonElement item in allowEl.EnumerateArray())
                {
                    if (item.ValueKind != JsonValueKind.String) continue;
                    string? raw = item.GetString();
                    if (raw is not null && IsValidCanonicalId(raw.Trim())) _allowlistIdentities.Add(raw.Trim());
                    else if (TryNormalizeEmail(raw, out string em)) _allowlistEmails.Add(em);
                }
            }

            if (root.TryGetProperty("bans", out JsonElement bansEl) && bansEl.ValueKind == JsonValueKind.Array)
            {
                foreach (JsonElement item in bansEl.EnumerateArray())
                {
                    if (item.ValueKind != JsonValueKind.Object) continue;
                    string? target = GetStr(item, "target");
                    if (string.IsNullOrWhiteSpace(target)) continue;
                    bool isIp = item.TryGetProperty("isIpRule", out JsonElement ipEl) && ipEl.ValueKind == JsonValueKind.True;
                    string id = GetStr(item, "id") is { Length: > 0 } rawId ? rawId.Trim() : AllocateBanIdLocked();
                    string reason = SanitizeText(GetStr(item, "reason"), OidcNetProtocol.MaxAdminReasonUtf8Bytes);
                    DateTimeOffset createdUtc = TryGetUnixTime(item, "createdUtc", out DateTimeOffset ts) ? ts : DateTimeOffset.UnixEpoch;
                    string actor = GetStr(item, "actor") ?? string.Empty;

                    if (isIp && TryParseIpOrCidr(target, out IpCidrRule rule))
                        _ipBans[rule.Canonical] = new StoredBan
                        {
                            Id = id, Target = rule.Canonical, IsIpRule = true,
                            IpRule = rule, Reason = reason, CreatedUtc = createdUtc, Actor = actor,
                        };
                    else if (!isIp && IsValidCanonicalId(target.Trim()))
                        _identityBans[target.Trim()] = new StoredBan
                        {
                            Id = id, Target = target.Trim(), IsIpRule = false,
                            Reason = reason, CreatedUtc = createdUtc, Actor = actor,
                        };
                }
            }

            if (root.TryGetProperty("auditLog", out JsonElement auditEl) && auditEl.ValueKind == JsonValueKind.Array)
            {
                foreach (JsonElement item in auditEl.EnumerateArray())
                {
                    if (item.ValueKind != JsonValueKind.Object) continue;
                    DateTimeOffset ts = TryGetUnixTime(item, "timestampUtc", out DateTimeOffset parsed)
                        ? parsed : DateTimeOffset.UnixEpoch;
                    _auditLog.Add(new OidcAuditEntry(
                        ts, GetStr(item, "actor") ?? "", GetStr(item, "action") ?? "",
                        GetStr(item, "target") ?? "", GetStr(item, "detail") ?? ""));
                }

                TrimAuditLocked();
            }

            if (HasOwnerLocked()) _bootstrapOwnerEmail = null;
            return true;
        }
    }

    public void Save(string? path = null)
    {
        string target = path ?? StoragePath ?? throw new InvalidOperationException("No storage path configured.");
        StoragePath = target;
        string json;
        lock (_sync) { json = SerializeJsonLocked(); }
        WriteAtomicSecretFile(target, json);
    }

    internal static void WriteAtomicSecretFile(string path, string content, bool restrictParentDir = false)
    {
        string fullPath = Path.GetFullPath(path);
        string? dir = Path.GetDirectoryName(fullPath);
        if (!string.IsNullOrEmpty(dir))
        {
            Directory.CreateDirectory(dir);
            if (restrictParentDir && !OperatingSystem.IsWindows())
                File.SetUnixFileMode(dir, UnixFileMode.UserRead | UnixFileMode.UserWrite | UnixFileMode.UserExecute);
        }

        string tmpPath = $"{fullPath}.tmp.{Guid.NewGuid():N}";
        try
        {
            var options = new FileStreamOptions
            {
                Mode = FileMode.CreateNew, Access = FileAccess.Write, Share = FileShare.None,
            };
            if (!OperatingSystem.IsWindows())
                options.UnixCreateMode = UnixFileMode.UserRead | UnixFileMode.UserWrite;

            using (var fs = new FileStream(tmpPath, options))
            using (var writer = new StreamWriter(fs, new UTF8Encoding(encoderShouldEmitUTF8Identifier: false)))
            {
                writer.Write(content);
                writer.Flush();
                fs.Flush(flushToDisk: true);
            }

            if (!OperatingSystem.IsWindows())
                File.SetUnixFileMode(tmpPath, UnixFileMode.UserRead | UnixFileMode.UserWrite);
            File.Move(tmpPath, fullPath, overwrite: true);
        }
        finally
        {
            try { if (File.Exists(tmpPath)) File.Delete(tmpPath); } catch { }
        }
    }

    private string SerializeJsonLocked()
    {
        using var ms = new MemoryStream();
        using (var w = new Utf8JsonWriter(ms, new JsonWriterOptions { Indented = true }))
        {
            w.WriteStartObject();
            w.WriteNumber("version", 1);
            w.WriteBoolean("whitelistEnabled", _whitelistEnabled);
            if (!string.IsNullOrEmpty(_bootstrapOwnerEmail)) w.WriteString("bootstrapOwnerEmail", _bootstrapOwnerEmail);
            w.WriteNumber("nextBanSequence", _nextBanSequence);

            w.WriteStartObject("roles");
            var roleKeys = new List<string>(_roles.Keys);
            roleKeys.Sort(StringComparer.Ordinal);
            foreach (string key in roleKeys) w.WriteString(key, OidcNetProtocol.FormatRole(_roles[key]));
            w.WriteEndObject();

            if (_adminEmails.Count > 0)
            {
                w.WriteStartArray("adminEmails");
                var pendingAdmins = new List<string>(_adminEmails);
                pendingAdmins.Sort(StringComparer.OrdinalIgnoreCase);
                foreach (string email in pendingAdmins) w.WriteStringValue(email);
                w.WriteEndArray();
            }

            w.WriteStartArray("allowlist");
            var allow = new List<string>(_allowlistIdentities.Count + _allowlistEmails.Count);
            allow.AddRange(_allowlistIdentities);
            allow.AddRange(_allowlistEmails);
            allow.Sort(StringComparer.OrdinalIgnoreCase);
            foreach (string entry in allow) w.WriteStringValue(entry);
            w.WriteEndArray();

            w.WriteStartArray("bans");
            var allBans = new List<StoredBan>(_identityBans.Count + _ipBans.Count);
            allBans.AddRange(_identityBans.Values);
            allBans.AddRange(_ipBans.Values);
            allBans.Sort((a, b) => StringComparer.Ordinal.Compare(a.Id, b.Id));
            foreach (StoredBan b in allBans)
            {
                w.WriteStartObject();
                w.WriteString("id", b.Id);
                w.WriteString("target", b.Target);
                w.WriteBoolean("isIpRule", b.IsIpRule);
                w.WriteString("reason", b.Reason);
                w.WriteNumber("createdUtc", b.CreatedUtc.ToUnixTimeSeconds());
                w.WriteString("actor", b.Actor);
                w.WriteEndObject();
            }

            w.WriteEndArray();
            w.WriteStartArray("auditLog");
            foreach (OidcAuditEntry a in _auditLog)
            {
                w.WriteStartObject();
                w.WriteNumber("timestampUtc", a.TimestampUtc.ToUnixTimeSeconds());
                w.WriteString("actor", a.Actor);
                w.WriteString("action", a.Action);
                w.WriteString("target", a.Target);
                w.WriteString("detail", a.Detail);
                w.WriteEndObject();
            }

            w.WriteEndArray();
            w.WriteEndObject();
        }

        return Encoding.UTF8.GetString(ms.ToArray()) + "\n";
    }

    private bool CheckTargetHierarchyLocked(
        string actorCanonicalId, string targetCanonicalId, string verb, out OidcMutationResult denied)
    {
        OidcRole actorRole = GetRoleLocked(actorCanonicalId);
        if (actorRole < OidcRole.Admin)
        {
            denied = new OidcMutationResult(false, "Permission denied: admin role required.");
            return false;
        }

        OidcRole targetRole = GetRoleLocked(targetCanonicalId);
        if (targetRole == OidcRole.Owner)
        {
            denied = new OidcMutationResult(false, $"Cannot {verb} the server owner.");
            return false;
        }

        if (actorRole <= targetRole)
        {
            denied = new OidcMutationResult(false, $"Permission denied: cannot {verb} an equal or higher role.");
            return false;
        }

        denied = default;
        return true;
    }

    private StoredBan? FindIpBanLocked(IPAddress ip)
    {
        foreach (StoredBan ban in _ipBans.Values)
            if (ban.IpRule is { } rule && rule.Matches(ip)) return ban;
        return null;
    }

    private static bool TryRemoveBanByIdLocked(
        Dictionary<string, StoredBan> dict, string id, out string removedTarget)
    {
        foreach ((string k, StoredBan ban) in dict)
        {
            if (string.Equals(ban.Id, id, StringComparison.OrdinalIgnoreCase))
            {
                dict.Remove(k);
                removedTarget = k;
                return true;
            }
        }

        removedTarget = string.Empty;
        return false;
    }

    private bool HasOwnerLocked()
    {
        foreach (OidcRole role in _roles.Values)
            if (role == OidcRole.Owner) return true;
        return false;
    }

    private OidcRole GetRoleLocked(string canonicalId)
    {
        if (_roles.TryGetValue(canonicalId, out OidcRole role))
        {
            if (role == OidcRole.Owner) return OidcRole.Owner;
            if (role == OidcRole.Admin) return OidcRole.Admin;
        }

        return IsExternalAdminGrantLocked(canonicalId) ? OidcRole.Admin : OidcRole.Player;
    }

    private bool IsExternalAdminGrantLocked(string canonicalId) =>
        _configuredAdminIdentities.Contains(canonicalId)
        || _sessionConfiguredEmailAdmins.Contains(canonicalId)
        || _sessionIdpAdmins.Contains(canonicalId);

    private int CountPersistedAdminsLocked()
    {
        int count = _adminEmails.Count;
        foreach (OidcRole r in _roles.Values)
            if (r == OidcRole.Admin) count++;
        return count;
    }

    private string AllocateBanIdLocked() =>
        string.Create(CultureInfo.InvariantCulture, $"ban-{_nextBanSequence++}");

    private void AppendAuditLocked(string actor, string action, string target, string detail)
    {
        _auditLog.Add(new OidcAuditEntry(_utcNow(), actor, action, target, detail));
        TrimAuditLocked();
    }

    private void TrimAuditLocked()
    {
        if (_auditLog.Count > MaxAuditEntries)
            _auditLog.RemoveRange(0, _auditLog.Count - MaxAuditEntries);
    }

    private static string NonEmptyOr(string value, string fallback) =>
        string.IsNullOrEmpty(value) ? fallback : value;

    private static string? GetStr(JsonElement obj, string name) =>
        obj.TryGetProperty(name, out JsonElement el) && el.ValueKind == JsonValueKind.String ? el.GetString() : null;

    private static bool TryGetUnixTime(JsonElement obj, string name, out DateTimeOffset utc)
    {
        utc = default;
        if (!obj.TryGetProperty(name, out JsonElement el) || !el.TryGetInt64(out long unix)) return false;
        try { utc = DateTimeOffset.FromUnixTimeSeconds(unix); return true; }
        catch (ArgumentOutOfRangeException) { return false; }
    }

    private static bool IsValidCanonicalId(string value)
    {
        if (string.IsNullOrWhiteSpace(value)
            || Encoding.UTF8.GetByteCount(value) > OidcNetProtocol.MaxCanonicalIdUtf8Bytes)
            return false;
        int sep = value.IndexOf('|');
        if (sep <= 0 || sep >= value.Length - 1) return false;
        foreach (char ch in value)
            if (char.IsControl(ch) || char.IsWhiteSpace(ch)) return false;
        return true;
    }

    private static bool TryNormalizeEmail(string? raw, out string normalized)
    {
        normalized = string.Empty;
        if (string.IsNullOrWhiteSpace(raw)) return false;
        string trimmed = raw.Trim().ToLowerInvariant();
        if (trimmed.Length > 254 || trimmed.Contains('|', StringComparison.Ordinal)) return false;
        int at = trimmed.IndexOf('@');
        if (at <= 0 || at >= trimmed.Length - 1 || trimmed.IndexOf('@', at + 1) >= 0) return false;
        foreach (char ch in trimmed)
            if (char.IsControl(ch) || char.IsWhiteSpace(ch)) return false;
        normalized = trimmed;
        return true;
    }

    private static string SanitizeText(string? raw, int maxUtf8Bytes)
    {
        if (string.IsNullOrWhiteSpace(raw)) return string.Empty;
        var sb = new StringBuilder(raw.Length);
        int bytes = 0;
        foreach (char ch in raw.Trim())
        {
            if (char.IsControl(ch)) continue;
            int chBytes = Encoding.UTF8.GetByteCount(new ReadOnlySpan<char>(in ch));
            if (bytes + chBytes > maxUtf8Bytes) break;
            sb.Append(ch);
            bytes += chBytes;
        }

        return sb.ToString().Trim();
    }

    private static bool TryParseIpOrCidr(string? raw, out IpCidrRule rule)
    {
        rule = default;
        if (string.IsNullOrWhiteSpace(raw)) return false;
        string trimmed = raw.Trim();
        int slash = trimmed.IndexOf('/');
        if (slash >= 0)
        {
            if (trimmed.IndexOf('/', slash + 1) >= 0) return false;
            if (!NetAccessControl.TryNormalizeIpAddress(trimmed[..slash], out IPAddress addr)) return false;
            int maxBits = addr.AddressFamily == AddressFamily.InterNetwork ? 32 : 128;
            if (!int.TryParse(trimmed[(slash + 1)..], NumberStyles.None, CultureInfo.InvariantCulture, out int prefix)
                || prefix < 0 || prefix > maxBits)
                return false;

            byte[] bytes = addr.GetAddressBytes();
            int fullBytes = prefix / 8;
            int remBits = prefix % 8;
            if (fullBytes < bytes.Length && remBits > 0) bytes[fullBytes++] &= (byte)(0xFF << (8 - remBits));
            for (int i = fullBytes; i < bytes.Length; i++) bytes[i] = 0;
            rule = new IpCidrRule(
                bytes, prefix, addr.AddressFamily,
                string.Create(CultureInfo.InvariantCulture, $"{new IPAddress(bytes)}/{prefix}"));
            return true;
        }

        if (!NetAccessControl.TryNormalizeIpAddress(trimmed, out IPAddress single)) return false;
        int singlePrefix = single.AddressFamily == AddressFamily.InterNetwork ? 32 : 128;
        rule = new IpCidrRule(single.GetAddressBytes(), singlePrefix, single.AddressFamily, single.ToString());
        return true;
    }
}
