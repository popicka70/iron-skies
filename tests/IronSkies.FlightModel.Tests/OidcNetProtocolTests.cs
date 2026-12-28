using System;
using System.Buffers.Binary;
using System.Security.Cryptography;
using System.Text;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Tests;

public sealed class OidcNetProtocolTests
{
    [Fact]
    public void PacketIdsAndAuthFailCodes_MatchLockedContractWithoutCollisions()
    {
        Assert.Equal(41, CrewNetProtocol.TypeInputGunner);
        Assert.Equal(42, OidcNetProtocol.TypeAuthOidcChallenge);
        Assert.Equal(43, OidcNetProtocol.TypeAuthOidcToken);
        Assert.Equal(44, OidcNetProtocol.TypeAdminCommand);
        Assert.Equal(45, OidcNetProtocol.TypeAdminState);

        Assert.Equal(8, NetProtocol.AuthFailKicked);
        Assert.Equal(9, OidcNetProtocol.AuthFailOidcRequired);
        Assert.Equal(10, OidcNetProtocol.AuthFailOidcInvalid);
        Assert.Equal(11, OidcNetProtocol.AuthFailOidcExpired);

        byte[] failPacket = NetProtocol.EncodeAuthFailed(OidcNetProtocol.AuthFailOidcExpired);
        Assert.True(NetProtocol.TryDecodeAuthFailed(failPacket, out byte reason));
        Assert.Equal(OidcNetProtocol.AuthFailOidcExpired, reason);
    }

    [Theory]
    [InlineData("open", OidcAuthMode.Open)]
    [InlineData("OPEN", OidcAuthMode.Open)]
    [InlineData("password", OidcAuthMode.Password)]
    [InlineData("oidc", OidcAuthMode.Oidc)]
    [InlineData(" oidc-whitelist ", OidcAuthMode.OidcWhitelist)]
    [InlineData("oidc_whitelist", OidcAuthMode.OidcWhitelist)]
    public void TryParseAuthMode_ParsesValidModes(string raw, OidcAuthMode expected)
    {
        Assert.True(OidcNetProtocol.TryParseAuthMode(raw, out OidcAuthMode actual));
        Assert.Equal(expected, actual);
        Assert.True(OidcNetProtocol.TryParseAuthMode(OidcNetProtocol.FormatAuthMode(actual), out OidcAuthMode rt));
        Assert.Equal(expected, rt);
    }

    [Theory]
    [InlineData(null)]
    [InlineData("")]
    [InlineData("   ")]
    [InlineData("basic")]
    [InlineData("oidc-open")]
    public void TryParseAuthMode_RejectsInvalidModes(string? raw)
    {
        Assert.False(OidcNetProtocol.TryParseAuthMode(raw, out _));
    }

    [Fact]
    public void ChallengePacket_RoundTripsProvidersNonceAndPublicKey()
    {
        using ECDiffieHellman serverKey = OidcTokenEnvelope.CreateServerEphemeralKey();
        byte[] serverPub = OidcTokenEnvelope.ExportUncompressedPublicKey(serverKey);
        byte[] nonce = OidcTokenEnvelope.CreateChallengeNonce();
        var original = new OidcChallengePacket(
            OidcAuthMode.OidcWhitelist,
            new[]
            {
                new OidcProviderHint("https://accounts.google.com", "client-123.apps.example", "Google"),
                new OidcProviderHint("https://idp.squadron.example", "iron-skies-client", "Squadron SSO"),
            },
            nonce,
            serverPub);

        byte[] wire = OidcNetProtocol.EncodeChallenge(original);
        Assert.Equal(OidcNetProtocol.TypeAuthOidcChallenge, wire[0]);

        Assert.True(OidcNetProtocol.TryDecodeChallenge(wire, out OidcChallengePacket? decoded));
        Assert.NotNull(decoded);
        Assert.Equal(OidcAuthMode.OidcWhitelist, decoded.AuthMode);
        Assert.Equal(nonce, decoded.ChallengeNonce);
        Assert.Equal(serverPub, decoded.ServerEphemeralPublicKey);
        Assert.Equal(2, decoded.Providers.Count);
        Assert.Equal("https://accounts.google.com", decoded.Providers[0].Issuer);
        Assert.Equal("client-123.apps.example", decoded.Providers[0].ClientId);
        Assert.Equal("Google", decoded.Providers[0].DisplayName);
        Assert.Equal("Squadron SSO", decoded.Providers[1].DisplayName);

        // Trailing garbage, truncation, bad mode, bad key prefix, and excessive provider count must fail.
        byte[] withExtra = new byte[wire.Length + 1];
        wire.CopyTo(withExtra, 0);
        Assert.False(OidcNetProtocol.TryDecodeChallenge(withExtra, out _));
        Assert.False(OidcNetProtocol.TryDecodeChallenge(wire.AsSpan(0, wire.Length - 1), out _));

        byte[] badMode = wire.ToArray();
        badMode[1] = (byte)OidcAuthMode.Open;
        Assert.False(OidcNetProtocol.TryDecodeChallenge(badMode, out _));

        byte[] badPoint = wire.ToArray();
        badPoint[2 + OidcNetProtocol.ChallengeNonceSize] = 0x02;
        Assert.False(OidcNetProtocol.TryDecodeChallenge(badPoint, out _));

        byte[] tooManyProviders = wire.ToArray();
        tooManyProviders[2 + OidcNetProtocol.ChallengeNonceSize + OidcNetProtocol.UncompressedP256PublicKeySize] =
            OidcNetProtocol.MaxProviders + 1;
        Assert.False(OidcNetProtocol.TryDecodeChallenge(tooManyProviders, out _));
    }

    [Fact]
    public void TokenEnvelope_EncryptsAndDecrypts_AndRejectsTamperingWrongKeyOrWrongNonce()
    {
        using ECDiffieHellman serverKey = OidcTokenEnvelope.CreateServerEphemeralKey();
        using ECDiffieHellman wrongServerKey = OidcTokenEnvelope.CreateServerEphemeralKey();
        byte[] serverPub = OidcTokenEnvelope.ExportUncompressedPublicKey(serverKey);
        byte[] nonce = OidcTokenEnvelope.CreateChallengeNonce();
        byte[] otherNonce = OidcTokenEnvelope.CreateChallengeNonce();

        const string sampleJwt = "eyJhbGciOiJSUzI1NiIsImtpZCI6ImExIn0.eyJzdWIiOiJwaWxvdC00MiJ9.c2lnbmF0dXJl";
        var payload = new OidcTokenPayload(sampleJwt, "RedLeader 1", nonce);
        Assert.DoesNotContain(sampleJwt, payload.ToString(), StringComparison.Ordinal);

        byte[] wire1 = OidcTokenEnvelope.EncryptTokenPacket(serverPub, payload);
        byte[] wire2 = OidcTokenEnvelope.EncryptTokenPacket(serverPub, payload);

        Assert.Equal(OidcNetProtocol.TypeAuthOidcToken, wire1[0]);
        Assert.Equal(OidcTokenEnvelope.FlagEncrypted, wire1[1]);
        Assert.NotEqual(wire1, wire2); // fresh client ephemeral key and AES-GCM nonce every time

        // Plaintext JWT must never appear in ciphertext.
        string wireAscii = Encoding.Latin1.GetString(wire1);
        Assert.DoesNotContain(sampleJwt, wireAscii, StringComparison.Ordinal);
        Assert.DoesNotContain("RedLeader", wireAscii, StringComparison.Ordinal);

        // Both overloads decrypt cleanly.
        Assert.True(OidcTokenEnvelope.DecryptTokenPacket(serverKey, nonce, wire1, out OidcTokenPayload? dec1));
        Assert.NotNull(dec1);
        Assert.Equal(sampleJwt, dec1.IdToken);
        Assert.Equal("RedLeader 1", dec1.RequestedCallsign);
        Assert.Equal(nonce, dec1.ChallengeNonce);

        Assert.True(OidcTokenEnvelope.DecryptTokenPacket(serverKey, wire2, out OidcTokenPayload? dec2));
        Assert.NotNull(dec2);
        Assert.Equal(sampleJwt, dec2.IdToken);

        // Wrong server key rejected.
        Assert.False(OidcTokenEnvelope.DecryptTokenPacket(wrongServerKey, nonce, wire1, out _));

        // Wrong expected challenge nonce (replay to another connection) rejected.
        Assert.False(OidcTokenEnvelope.DecryptTokenPacket(serverKey, otherNonce, wire1, out _));

        // Plaintext/unknown flags byte rejected.
        byte[] badFlag = wire1.ToArray();
        badFlag[1] = 0x00;
        Assert.False(OidcTokenEnvelope.DecryptTokenPacket(serverKey, nonce, badFlag, out _));

        // Tampered header nonce, client key, AES nonce, tag, and ciphertext each fail AEAD verification.
        foreach (int idx in new[] { 2, 20, 85, 96, wire1.Length - 1 })
        {
            byte[] tampered = wire1.ToArray();
            tampered[idx] ^= 0xFF;
            Assert.False(OidcTokenEnvelope.DecryptTokenPacket(serverKey, tampered, out _));
        }
    }

    [Fact]
    public void TokenEnvelope_EnforcesSizeBounds()
    {
        using ECDiffieHellman serverKey = OidcTokenEnvelope.CreateServerEphemeralKey();
        byte[] serverPub = OidcTokenEnvelope.ExportUncompressedPublicKey(serverKey);
        byte[] nonce = OidcTokenEnvelope.CreateChallengeNonce();

        string hugeJwt = new('a', OidcNetProtocol.MaxIdTokenUtf8Bytes + 1);
        Assert.Throws<ArgumentException>(() =>
            OidcTokenEnvelope.EncryptTokenPacket(serverPub, new OidcTokenPayload(hugeJwt, "Pilot", nonce)));

        string hugeCallsign = new('x', OidcNetProtocol.MaxCallsignUtf8Bytes + 1);
        Assert.Throws<ArgumentException>(() =>
            OidcTokenEnvelope.EncryptTokenPacket(serverPub, new OidcTokenPayload("a.b.c", hugeCallsign, nonce)));
    }

    [Fact]
    public void AdminCommandPacket_RoundTripsAndRejectsMalformed()
    {
        var cmd = new OidcAdminCommandPacket(
            OidcAdminOp.SetRole,
            Target: "https://accounts.google.com|sub-999",
            Reason: "Squadron officer",
            BoolArg: true,
            RoleArg: OidcRole.Admin);

        byte[] wire = OidcNetProtocol.EncodeAdminCommand(cmd);
        Assert.Equal(OidcNetProtocol.TypeAdminCommand, wire[0]);
        Assert.True(OidcNetProtocol.TryDecodeAdminCommand(wire, out OidcAdminCommandPacket? decoded));
        Assert.Equal(cmd, decoded);

        // Invalid op, bool, role, truncated, trailing.
        byte[] badOp = wire.ToArray();
        badOp[1] = 99;
        Assert.False(OidcNetProtocol.TryDecodeAdminCommand(badOp, out _));

        byte[] badBool = wire.ToArray();
        badBool[2] = 2;
        Assert.False(OidcNetProtocol.TryDecodeAdminCommand(badBool, out _));

        byte[] badRole = wire.ToArray();
        badRole[3] = 5;
        Assert.False(OidcNetProtocol.TryDecodeAdminCommand(badRole, out _));

        Assert.False(OidcNetProtocol.TryDecodeAdminCommand(wire.AsSpan(0, wire.Length - 2), out _));
    }

    [Fact]
    public void AdminStatePacket_RoundTripsAndEnforcesDoSBounds()
    {
        var created = new DateTimeOffset(2026, 12, 26, 12, 0, 0, TimeSpan.Zero);
        var state = new OidcAdminStatePacket(
            CallerRole: OidcRole.Owner,
            WhitelistEnabled: true,
            StatusMessage: "Whitelist enabled.",
            Peers: new[]
            {
                new OidcAdminPeerEntry(1001, "Red One", "https://accounts.google.com|u1", OidcRole.Owner),
                new OidcAdminPeerEntry(1002, "Blue Two", "https://accounts.google.com|u2", OidcRole.Player),
            },
            Allowlist: new[] { "pilot@example.com", "https://accounts.google.com|u3" },
            Bans: new[]
            {
                new OidcAdminBanEntry("ban-1", "https://accounts.google.com|bad", "Ramming", created),
                new OidcAdminBanEntry("ban-2", "198.51.100.0/24", "Abuse", created),
            });

        byte[] wire = OidcNetProtocol.EncodeAdminState(state);
        Assert.Equal(OidcNetProtocol.TypeAdminState, wire[0]);
        Assert.True(OidcNetProtocol.TryDecodeAdminState(wire, out OidcAdminStatePacket? decoded));
        Assert.NotNull(decoded);
        Assert.Equal(OidcRole.Owner, decoded.CallerRole);
        Assert.True(decoded.WhitelistEnabled);
        Assert.Equal("Whitelist enabled.", decoded.StatusMessage);
        Assert.Equal(2, decoded.Peers.Count);
        Assert.Equal(state.Peers[0], decoded.Peers[0]);
        Assert.Equal(state.Peers[1], decoded.Peers[1]);
        Assert.Equal(state.Allowlist, decoded.Allowlist);
        Assert.Equal(state.Bans, decoded.Bans);

        // Spoofed peer count larger than packet / limit must be rejected without OOM.
        byte[] spoofed = new byte[16];
        spoofed[0] = OidcNetProtocol.TypeAdminState;
        spoofed[1] = (byte)OidcRole.Admin;
        spoofed[2] = 0;
        BinaryPrimitives.WriteUInt16LittleEndian(spoofed.AsSpan(3, 2), 0); // empty status
        BinaryPrimitives.WriteUInt16LittleEndian(spoofed.AsSpan(5, 2), OidcNetProtocol.MaxRosterEntries + 1);
        Assert.False(OidcNetProtocol.TryDecodeAdminState(spoofed, out _));

        // Even within MaxRosterEntries, claiming 100 peers in a 16-byte packet must fail before allocating.
        BinaryPrimitives.WriteUInt16LittleEndian(spoofed.AsSpan(5, 2), 100);
        Assert.False(OidcNetProtocol.TryDecodeAdminState(spoofed, out _));
    }

    [Fact]
    public void MaxAdminTargetMatchesMaxCanonicalId_AndOffCurveP256PointReturnsFalse()
    {
        Assert.Equal(OidcNetProtocol.MaxCanonicalIdUtf8Bytes, OidcNetProtocol.MaxAdminTargetUtf8Bytes);
        string maxCanonId = "https://accounts.google.com|" + new string('u', OidcNetProtocol.MaxCanonicalIdUtf8Bytes - 28);
        Assert.Equal(OidcNetProtocol.MaxCanonicalIdUtf8Bytes, Encoding.UTF8.GetByteCount(maxCanonId));

        var cmd = new OidcAdminCommandPacket(OidcAdminOp.BanIdentity, maxCanonId, "Max length target");
        byte[] cmdWire = OidcNetProtocol.EncodeAdminCommand(cmd);
        Assert.True(OidcNetProtocol.TryDecodeAdminCommand(cmdWire, out OidcAdminCommandPacket? decCmd));
        Assert.Equal(maxCanonId, decCmd!.Target);

        // Off-curve P-256 point (0x04 + all 0xFF) must return false cleanly, never throw.
        using ECDiffieHellman serverKey = OidcTokenEnvelope.CreateServerEphemeralKey();
        byte[] serverPub = OidcTokenEnvelope.ExportUncompressedPublicKey(serverKey);
        byte[] nonce = OidcTokenEnvelope.CreateChallengeNonce();
        byte[] validWire = OidcTokenEnvelope.EncryptTokenPacket(serverPub, new OidcTokenPayload("a.b.c", "Ace", nonce));
        byte[] offCurveWire = validWire.ToArray();
        int clientPubOffset = 2 + OidcNetProtocol.ChallengeNonceSize;
        offCurveWire[clientPubOffset] = 0x04;
        Array.Fill(offCurveWire, (byte)0xFF, clientPubOffset + 1, 64);
        Assert.False(OidcTokenEnvelope.DecryptTokenPacket(serverKey, nonce, offCurveWire, out _));
    }

    [Fact]
    public void AdminStatePacket_AdminsExtensionRoundTripsAndPreservesLegacyCompat()
    {
        var baseState = new OidcAdminStatePacket(
            CallerRole: OidcRole.Owner,
            WhitelistEnabled: false,
            StatusMessage: "OK",
            Peers: Array.Empty<OidcAdminPeerEntry>(),
            Allowlist: Array.Empty<string>(),
            Bans: Array.Empty<OidcAdminBanEntry>());

        // Empty/null Admins produces compact legacy packet without extension bytes.
        byte[] legacyWire = OidcNetProtocol.EncodeAdminState(baseState);
        Assert.True(OidcNetProtocol.TryDecodeAdminState(legacyWire, out OidcAdminStatePacket? decodedLegacy));
        Assert.NotNull(decodedLegacy);
        Assert.Empty(decodedLegacy.Admins!);

        // Garbage trailing byte after legacy packet still fails closed.
        byte[] badTail = new byte[legacyWire.Length + 1];
        legacyWire.CopyTo(badTail, 0);
        badTail[^1] = 0x42;
        Assert.False(OidcNetProtocol.TryDecodeAdminState(badTail, out _));

        // Non-empty Admins round-trips cleanly.
        var withAdmins = baseState with
        {
            Admins = new[]
            {
                "https://accounts.google.com|admin-1",
                "pending@example.com",
                "config:static@example.com",
            },
        };
        byte[] extWire = OidcNetProtocol.EncodeAdminState(withAdmins);
        Assert.True(extWire.Length > legacyWire.Length);
        Assert.True(OidcNetProtocol.TryDecodeAdminState(extWire, out OidcAdminStatePacket? decodedExt));
        Assert.NotNull(decodedExt);
        Assert.Equal(withAdmins.Admins, decodedExt.Admins);

        // Spoofed admin count over limit is rejected before allocation.
        byte[] spoofedAdmins = new byte[legacyWire.Length + 4];
        legacyWire.CopyTo(spoofedAdmins, 0);
        spoofedAdmins[legacyWire.Length] = 0xA7;
        spoofedAdmins[legacyWire.Length + 1] = 0x01;
        BinaryPrimitives.WriteUInt16LittleEndian(
            spoofedAdmins.AsSpan(legacyWire.Length + 2, 2),
            OidcNetProtocol.MaxAdminEntries + 1);
        Assert.False(OidcNetProtocol.TryDecodeAdminState(spoofedAdmins, out _));
    }
}
