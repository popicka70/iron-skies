using System;
using System.IO;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Tests;

public sealed class OidcAccessStoreTests
{
    private const string Issuer = "https://accounts.google.com";
    private static readonly DateTimeOffset BaseNow = new(2026, 12, 26, 12, 0, 0, TimeSpan.Zero);

    private static OidcValidatedIdentity Id(
        string sub, string? email = null, bool emailVerified = true, string callsign = "Pilot") =>
        new(Issuer, sub, $"{Issuer}|{sub}", email, emailVerified, callsign, BaseNow + TimeSpan.FromHours(1));

    [Fact]
    public void BootstrapOwner_EmailRequiresVerified_AndResolvesOnceOnly()
    {
        var store = new OidcAccessStore(() => BaseNow);
        Assert.True(store.BootstrapOwner("Owner@Example.com"));
        Assert.Equal("owner@example.com", store.PendingBootstrapOwnerEmail);
        Assert.False(store.HasOwner);

        // Unverified email matching owner MUST NOT become Owner.
        OidcAccessDecision unverified = store.EvaluateAccess(
            Id("spoof-1", "owner@example.com", emailVerified: false), "198.51.100.10", OidcAuthMode.OidcWhitelist);
        Assert.Equal(AccessDecisionKind.NotWhitelisted, unverified.Kind);
        Assert.Equal(OidcRole.Player, unverified.Role);
        Assert.False(unverified.BootstrappedOwner);
        Assert.False(store.HasOwner);

        // Verified email (case-insensitive) promotes to Owner and passes whitelist.
        OidcAccessDecision verified = store.EvaluateAccess(
            Id("owner-sub", "OWNER@example.com", emailVerified: true), "198.51.100.11", OidcAuthMode.OidcWhitelist);
        Assert.Equal(AccessDecisionKind.Allowed, verified.Kind);
        Assert.Equal(OidcRole.Owner, verified.Role);
        Assert.True(verified.BootstrappedOwner);
        Assert.True(store.HasOwner);
        Assert.Null(store.PendingBootstrapOwnerEmail);

        // One-time: subsequent BootstrapOwner is a no-op and another sub with same email stays Player.
        Assert.False(store.BootstrapOwner("other@example.com"));
        OidcAccessDecision secondSub = store.EvaluateAccess(
            Id("other-sub", "owner@example.com", emailVerified: true), "198.51.100.12", OidcAuthMode.Oidc);
        Assert.Equal(OidcRole.Player, secondSub.Role);
        Assert.False(secondSub.BootstrappedOwner);
    }

    [Fact]
    public void WhitelistAndBans_CheckBansFirst_AndEnforceEmailVerified()
    {
        var store = new OidcAccessStore(() => BaseNow);
        string ownerId = $"{Issuer}|owner-1";
        string adminId = $"{Issuer}|admin-1";
        string playerA = $"{Issuer}|player-a";
        string playerB = $"{Issuer}|player-b";

        Assert.True(store.BootstrapOwner(ownerId));
        Assert.True(store.SetRole(ownerId, adminId, OidcRole.Admin).Ok);
        Assert.True(store.AddAllowlist(adminId, playerA).Ok);
        Assert.True(store.AddAllowlist(adminId, "SquadronMate@Example.com").Ok);

        // Owner, Admin, canonical allowlist, and verified email allowlist pass OidcWhitelist.
        Assert.Equal(AccessDecisionKind.Allowed, store.EvaluateAccess(Id("owner-1"), "1.1.1.1", OidcAuthMode.OidcWhitelist).Kind);
        Assert.Equal(AccessDecisionKind.Allowed, store.EvaluateAccess(Id("admin-1"), "1.1.1.2", OidcAuthMode.OidcWhitelist).Kind);
        Assert.Equal(AccessDecisionKind.Allowed, store.EvaluateAccess(Id("player-a"), "1.1.1.3", OidcAuthMode.OidcWhitelist).Kind);
        Assert.Equal(AccessDecisionKind.Allowed,
            store.EvaluateAccess(Id("player-b", "squadronmate@example.com", emailVerified: true), "1.1.1.4", OidcAuthMode.OidcWhitelist).Kind);

        // Unverified email matching allowlist is DENIED.
        Assert.Equal(AccessDecisionKind.NotWhitelisted,
            store.EvaluateAccess(Id("player-b", "squadronmate@example.com", emailVerified: false), "1.1.1.4", OidcAuthMode.OidcWhitelist).Kind);

        // Identity ban overrides allowlist.
        Assert.True(store.BanIdentity(adminId, playerA, "Teamkilling").Ok);
        OidcAccessDecision bannedId = store.EvaluateAccess(Id("player-a"), "1.1.1.3", OidcAuthMode.OidcWhitelist);
        Assert.Equal(AccessDecisionKind.Banned, bannedId.Kind);
        Assert.Equal("Teamkilling", bannedId.Reason);

        // IP/CIDR ban (including IPv4-mapped IPv6) overrides allowlist and Oidc mode.
        Assert.True(store.BanIp(adminId, "203.0.113.0/24", "Subnet abuse").Ok);
        OidcAccessDecision bannedIp = store.EvaluateAccess(
            Id("player-b", "squadronmate@example.com", emailVerified: true), "::ffff:203.0.113.42", OidcAuthMode.Oidc);
        Assert.Equal(AccessDecisionKind.Banned, bannedIp.Kind);
        Assert.Equal("Subnet abuse", bannedIp.Reason);
        Assert.True(store.IsIpBanned("203.0.113.99"));

        // Unban by ID and by identity restores access.
        IReadOnlyList<OidcAdminBanEntry> bans = store.GetBanEntries();
        Assert.Equal(2, bans.Count);
        string ipBanId = bans[1].Target == "203.0.113.0/24" ? bans[1].Id : bans[0].Id;
        Assert.True(store.Unban(adminId, ipBanId).Ok);
        Assert.True(store.Unban(adminId, playerA).Ok);
        Assert.Equal(0, store.BanCount);
        Assert.Equal(AccessDecisionKind.Allowed, store.EvaluateAccess(Id("player-a"), "203.0.113.42", OidcAuthMode.OidcWhitelist).Kind);
    }

    [Fact]
    public void RoleHierarchy_EnforcesOwnerAndAdminBoundaries()
    {
        var store = new OidcAccessStore(() => BaseNow);
        string ownerId = $"{Issuer}|owner";
        string admin1 = $"{Issuer}|admin1";
        string admin2 = $"{Issuer}|admin2";
        string player = $"{Issuer}|player";

        store.BootstrapOwner(ownerId);
        Assert.True(store.SetRole(ownerId, admin1, OidcRole.Admin).Ok);
        Assert.True(store.SetRole(ownerId, admin2, OidcRole.Admin).Ok);

        // Player cannot execute any admin operation.
        Assert.False(store.AuthorizeKick(player, admin1).Ok);
        Assert.False(store.BanIdentity(player, admin1).Ok);
        Assert.False(store.BanIp(player, "198.51.100.5").Ok);
        Assert.False(store.SetWhitelistMode(player, true).Ok);
        Assert.False(store.AddAllowlist(player, player).Ok);
        Assert.False(store.SetRole(player, admin1, OidcRole.Player).Ok);

        // Admin cannot kick/ban Owner or another Admin, nor change roles.
        Assert.False(store.AuthorizeKick(admin1, ownerId).Ok);
        Assert.False(store.BanIdentity(admin1, ownerId).Ok);
        Assert.False(store.AuthorizeKick(admin1, admin2).Ok);
        Assert.False(store.BanIdentity(admin1, admin2).Ok);
        Assert.False(store.SetRole(admin1, player, OidcRole.Admin).Ok);

        // Admin CAN kick/ban a Player.
        Assert.True(store.AuthorizeKick(admin1, player, "AFK").Ok);
        Assert.True(store.BanIdentity(admin1, player, "Griefing").Ok);

        // Owner CAN kick/ban Admin, promote/demote Admin, but cannot kick/ban/demote Owner or grant Owner.
        Assert.True(store.AuthorizeKick(ownerId, admin2).Ok);
        Assert.True(store.BanIdentity(ownerId, admin2, "Abuse").Ok);
        Assert.True(store.SetRole(ownerId, admin2, OidcRole.Player).Ok);
        Assert.Equal(OidcRole.Player, store.GetRole(admin2));
        Assert.False(store.SetRole(ownerId, admin1, OidcRole.Owner).Ok);
        Assert.False(store.SetRole(ownerId, ownerId, OidcRole.Player).Ok);
        Assert.False(store.BanIdentity(ownerId, ownerId).Ok);

        // BuildAdminStatePacket hides roster/allowlist/bans from Player callers.
        var peers = new[] { new OidcAdminPeerEntry(1, "Boss", ownerId, OidcRole.Owner) };
        OidcAdminStatePacket playerView = store.BuildAdminStatePacket(OidcRole.Player, "ok", peers);
        Assert.Empty(playerView.Peers);
        Assert.Empty(playerView.Allowlist);
        Assert.Empty(playerView.Bans);

        OidcAdminStatePacket adminView = store.BuildAdminStatePacket(OidcRole.Admin, "ok", peers);
        Assert.Single(adminView.Peers);
        Assert.NotEmpty(adminView.Bans);
    }

    [Fact]
    public void AtomicPersistenceAndBoundedAuditLog_RoundTripAndSetUnix0600()
    {
        string tempDir = Path.Combine(Path.GetTempPath(), $"ironskies_oidc_store_{Guid.NewGuid():N}");
        string filePath = Path.Combine(tempDir, "oidc-access.json");
        try
        {
            var store = new OidcAccessStore(() => BaseNow);
            Assert.False(store.Load(filePath)); // tolerant of missing file

            string ownerId = $"{Issuer}|owner";
            string adminId = $"{Issuer}|admin";
            store.BootstrapOwner(ownerId);
            store.SetRole(ownerId, adminId, OidcRole.Admin);
            store.SetWhitelistMode(ownerId, true);
            store.AddAllowlist(ownerId, "wingman@example.com");
            store.AddAllowlist(ownerId, $"{Issuer}|friend-1");
            store.BanIdentity(ownerId, $"{Issuer}|griefer", "Ramming");
            store.BanIp(ownerId, "198.51.100.77", "Flood");

            // Push audit log well past 500 entries and verify bounded cap.
            for (int i = 0; i < 550; i++)
            {
                store.AuthorizeKick(ownerId, $"{Issuer}|p-{i}", "test");
            }

            Assert.Equal(OidcAccessStore.MaxAuditEntries, store.GetAuditLog().Count);

            store.Save(filePath);
            Assert.True(File.Exists(filePath));
            Assert.Empty(Directory.GetFiles(tempDir, "*.tmp.*"));

            if (!OperatingSystem.IsWindows())
            {
                UnixFileMode mode = File.GetUnixFileMode(filePath);
                Assert.Equal(UnixFileMode.UserRead | UnixFileMode.UserWrite, mode);
            }

            var reloaded = new OidcAccessStore(() => BaseNow);
            Assert.True(reloaded.Load(filePath));
            Assert.True(reloaded.WhitelistEnabled);
            Assert.Equal(OidcRole.Owner, reloaded.GetRole(ownerId));
            Assert.Equal(OidcRole.Admin, reloaded.GetRole(adminId));
            Assert.Equal(2, reloaded.AllowlistCount);
            Assert.Equal(2, reloaded.BanCount);
            Assert.Equal(OidcAccessStore.MaxAuditEntries, reloaded.GetAuditLog().Count);
            Assert.Equal(AccessDecisionKind.Banned, reloaded.EvaluateAccess(Id("griefer"), "198.51.100.1", OidcAuthMode.Oidc).Kind);
            Assert.True(reloaded.IsIpBanned("198.51.100.77"));
        }
        finally
        {
            if (Directory.Exists(tempDir)) Directory.Delete(tempDir, recursive: true);
        }
    }

    [Fact]
    public void EnforcesMaxAllowlistAndBanCaps_DefensiveStateCap_AndClearsStaleBootstrapOnLoad()
    {
        var store = new OidcAccessStore(() => BaseNow);
        string ownerId = $"{Issuer}|owner";
        store.BootstrapOwner(ownerId);

        for (int i = 0; i < OidcNetProtocol.MaxAllowlistEntries; i++)
            Assert.True(store.AddAllowlist(ownerId, $"p{i}@example.com").Ok);
        Assert.False(store.AddAllowlist(ownerId, "overflow@example.com").Ok);
        Assert.True(store.AddAllowlist(ownerId, "p0@example.com").Ok); // existing entry stays idempotent

        for (int i = 0; i < OidcNetProtocol.MaxBanEntries; i++)
            Assert.True(store.BanIdentity(ownerId, $"{Issuer}|bad-{i}", "r").Ok);
        Assert.False(store.BanIdentity(ownerId, $"{Issuer}|overflow", "r").Ok);
        Assert.False(store.BanIp(ownerId, "198.51.100.55", "r").Ok);
        Assert.True(store.BanIdentity(ownerId, $"{Issuer}|bad-0", "updated reason").Ok);

        // Oversized peer roster passed into BuildAdminStatePacket is defensively capped so wire encode never throws.
        var tooManyPeers = new OidcAdminPeerEntry[OidcNetProtocol.MaxRosterEntries + 10];
        for (int i = 0; i < tooManyPeers.Length; i++)
            tooManyPeers[i] = new OidcAdminPeerEntry(i + 1, $"P{i}", $"{Issuer}|u-{i}", OidcRole.Player);
        OidcAdminStatePacket state = store.BuildAdminStatePacket(OidcRole.Owner, new string('s', 800), tooManyPeers);
        Assert.Equal(OidcNetProtocol.MaxRosterEntries, state.Peers.Count);
        byte[] wire = OidcNetProtocol.EncodeAdminState(state);
        Assert.True(OidcNetProtocol.TryDecodeAdminState(wire, out _));

        // Hand-edited JSON containing both an owner role and stale bootstrapOwnerEmail clears bootstrapOwnerEmail on Load.
        string tmpFile = Path.Combine(Path.GetTempPath(), $"ironskies_stale_boot_{Guid.NewGuid():N}.json");
        try
        {
            File.WriteAllText(tmpFile,
                $"{{\"version\":1,\"bootstrapOwnerEmail\":\"stale@example.com\",\"roles\":{{\"{ownerId}\":\"owner\"}}}}");
            var loaded = new OidcAccessStore(() => BaseNow);
            Assert.True(loaded.Load(tmpFile));
            Assert.True(loaded.HasOwner);
            Assert.Null(loaded.PendingBootstrapOwnerEmail);
        }
        finally
        {
            if (File.Exists(tmpFile)) File.Delete(tmpFile);
        }
    }

    [Fact]
    public void StaticAdminsPendingEmailAdminsAndIdpClaims_EnforcePrecedenceAndNonStickyPersistence()
    {
        string tempDir = Path.Combine(Path.GetTempPath(), $"ironskies_rbac_{Guid.NewGuid():N}");
        Directory.CreateDirectory(tempDir);
        string path = Path.Combine(tempDir, "oidc-access.json");
        try
        {
            var store = new OidcAccessStore(() => BaseNow);
            string ownerId = $"{Issuer}|owner";
            string staticCanonId = $"{Issuer}|static-id";
            store.BootstrapOwner(ownerId);

            int added = store.ConfigureStaticAdmins(
                new[] { "StaticAdmin@Example.com", staticCanonId, "not-valid-entry" },
                out List<string> invalid);
            Assert.Equal(2, added);
            Assert.Single(invalid);

            // Static email admin requires verified email, bypasses whitelist, and cannot be demoted in-game.
            OidcAccessDecision unverifiedStatic = store.EvaluateAccess(
                Id("u-static-unv", "staticadmin@example.com", emailVerified: false), "10.0.0.1", OidcAuthMode.OidcWhitelist);
            Assert.Equal(AccessDecisionKind.NotWhitelisted, unverifiedStatic.Kind);
            Assert.Equal(OidcRole.Player, unverifiedStatic.Role);

            OidcAccessDecision verifiedStatic = store.EvaluateAccess(
                Id("u-static-em", "STATICADMIN@example.com", emailVerified: true), "10.0.0.2", OidcAuthMode.OidcWhitelist);
            Assert.Equal(AccessDecisionKind.Allowed, verifiedStatic.Kind);
            Assert.Equal(OidcRole.Admin, verifiedStatic.Role);
            Assert.False(store.SetRole(ownerId, $"{Issuer}|u-static-em", OidcRole.Player).Ok);

            // Static canonical ID admin works immediately and bypasses whitelist.
            OidcAccessDecision staticById = store.EvaluateAccess(
                Id("static-id"), "10.0.0.3", OidcAuthMode.OidcWhitelist);
            Assert.Equal(AccessDecisionKind.Allowed, staticById.Kind);
            Assert.Equal(OidcRole.Admin, staticById.Role);

            // IdP JWT claim grants Admin on login and revokes cleanly when next login lacks claim.
            var idpAdminIdentity = new OidcValidatedIdentity(
                Issuer, "idp-user", $"{Issuer}|idp-user", "idp@example.com", true, "IdpAdmin",
                BaseNow + TimeSpan.FromHours(1), HasAdminClaim: true);
            OidcAccessDecision idpAllowed = store.EvaluateAccess(idpAdminIdentity, "10.0.0.4", OidcAuthMode.OidcWhitelist);
            Assert.Equal(AccessDecisionKind.Allowed, idpAllowed.Kind);
            Assert.Equal(OidcRole.Admin, idpAllowed.Role);
            Assert.True(store.SetWhitelistMode($"{Issuer}|idp-user", true).Ok);
            Assert.False(store.SetRole(ownerId, $"{Issuer}|idp-user", OidcRole.Player).Ok);

            // Re-login without IdP claim drops Admin immediately.
            OidcAccessDecision idpRevoked = store.EvaluateAccess(
                Id("idp-user", "idp@example.com", emailVerified: true), "10.0.0.4", OidcAuthMode.Oidc);
            Assert.Equal(OidcRole.Player, idpRevoked.Role);

            // Owner adds offline pending admin by email -> persists -> resolves to canonical ID on verified login.
            Assert.True(store.SetRole(ownerId, "OfflineFriend@Example.com", OidcRole.Admin).Ok);
            Assert.True(store.SetRole(ownerId, "RemovedFriend@Example.com", OidcRole.Admin).Ok);
            Assert.True(store.SetRole(ownerId, "removedfriend@example.com", OidcRole.Player).Ok);

            // BuildAdminStatePacket sends Admins ONLY to Owner, never to Admin or Player.
            OidcAdminStatePacket ownerState = store.BuildAdminStatePacket(OidcRole.Owner, "ok", null);
            Assert.Contains("offlinefriend@example.com", ownerState.Admins!);
            Assert.Contains("config:staticadmin@example.com", ownerState.Admins!);
            Assert.Contains($"config:{staticCanonId}", ownerState.Admins!);
            Assert.DoesNotContain("removedfriend@example.com", ownerState.Admins!);

            OidcAdminStatePacket adminState = store.BuildAdminStatePacket(OidcRole.Admin, "ok", null);
            Assert.Empty(adminState.Admins!);
            OidcAdminStatePacket playerState = store.BuildAdminStatePacket(OidcRole.Player, "ok", null);
            Assert.Empty(playerState.Admins!);

            // Save & reload WITHOUT ConfigureStaticAdmins -> static/IdP admins are gone; pending email persists!
            store.Save(path);
            var reloaded = new OidcAccessStore(() => BaseNow);
            Assert.True(reloaded.Load(path));
            Assert.Equal(OidcRole.Player, reloaded.EvaluateAccess(Id("static-id"), "10.0.0.3", OidcAuthMode.Oidc).Role);
            Assert.Equal(OidcRole.Player, reloaded.EvaluateAccess(
                Id("u-static-em", "staticadmin@example.com", emailVerified: true), "10.0.0.2", OidcAuthMode.Oidc).Role);

            // Pending email resolves to canonical Admin role upon verified login.
            OidcAccessDecision friendLogin = reloaded.EvaluateAccess(
                Id("friend-sub", "offlinefriend@example.com", emailVerified: true), "10.0.0.5", OidcAuthMode.OidcWhitelist);
            Assert.Equal(AccessDecisionKind.Allowed, friendLogin.Kind);
            Assert.Equal(OidcRole.Admin, friendLogin.Role);
            Assert.True(friendLogin.RoleResolved);
            Assert.Contains($"{Issuer}|friend-sub", reloaded.GetAdminEntries());
            Assert.DoesNotContain("offlinefriend@example.com", reloaded.GetAdminEntries());

            // Ban still overrides static admin and IdP claim admin.
            reloaded.ConfigureStaticAdmins(new[] { "banned-admin@example.com" });
            Assert.True(reloaded.BanIdentity(ownerId, $"{Issuer}|bad-idp", "Compromised").Ok);
            var bannedIdp = new OidcValidatedIdentity(
                Issuer, "bad-idp", $"{Issuer}|bad-idp", "banned-admin@example.com", true, "Bad",
                BaseNow + TimeSpan.FromHours(1), HasAdminClaim: true);
            Assert.Equal(AccessDecisionKind.Banned, reloaded.EvaluateAccess(bannedIdp, "10.0.0.6", OidcAuthMode.Oidc).Kind);
        }
        finally
        {
            if (Directory.Exists(tempDir)) Directory.Delete(tempDir, recursive: true);
        }
    }
}
