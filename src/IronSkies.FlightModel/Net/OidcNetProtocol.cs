using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Text;
using IronSkies.FlightModel.Online;

namespace IronSkies.FlightModel.Net;

/// <summary>Dedicated server authentication policy mode (ADR-0062 / Spec 0125).</summary>
public enum OidcAuthMode : byte { Open = 0, Password = 1, Oidc = 2, OidcWhitelist = 3 }

/// <summary>Verified player authorization role on an OIDC-authenticated server.</summary>
public enum OidcRole : byte { Player = 0, Admin = 1, Owner = 2 }

/// <summary>Public OIDC provider hint advertised in <see cref="OidcChallengePacket"/>.</summary>
public readonly record struct OidcProviderHint(string Issuer, string ClientId, string DisplayName);

/// <summary>Server → client OIDC challenge (<see cref="OidcNetProtocol.TypeAuthOidcChallenge"/> = 42).</summary>
public sealed record OidcChallengePacket(
    OidcAuthMode AuthMode,
    IReadOnlyList<OidcProviderHint> Providers,
    byte[] ChallengeNonce,
    byte[] ServerEphemeralPublicKey);

/// <summary>Decrypted client → server OIDC token payload (<see cref="OidcNetProtocol.TypeAuthOidcToken"/> = 43).</summary>
public sealed record OidcTokenPayload(string IdToken, string RequestedCallsign, byte[] ChallengeNonce)
{
    public override string ToString() =>
        $"OidcTokenPayload(IdToken=[REDACTED], RequestedCallsign={RequestedCallsign}, NonceBytes={ChallengeNonce?.Length ?? 0})";
}

/// <summary>In-game operator RPC operations (<see cref="OidcNetProtocol.TypeAdminCommand"/> = 44).</summary>
public enum OidcAdminOp : byte
{
    RequestState = 0,
    Kick = 1,
    BanIdentity = 2,
    BanIp = 3,
    Unban = 4,
    SetWhitelistMode = 5,
    AllowlistAdd = 6,
    AllowlistRemove = 7,
    SetRole = 8,
    NextOperation = 9,
    SwitchOperation = 10,
    SetPlayMode = 11,
}

/// <summary>Client → server operator admin command (<see cref="OidcNetProtocol.TypeAdminCommand"/> = 44).</summary>
public sealed record OidcAdminCommandPacket(
    OidcAdminOp Op,
    string Target = "",
    string Reason = "",
    bool BoolArg = false,
    OidcRole RoleArg = OidcRole.Player)
{
    /// <summary>Alias for <see cref="Target"/> when <see cref="Op"/> is <see cref="OidcAdminOp.SwitchOperation"/>.</summary>
    public string TargetOperationId => Target;

    public static OidcAdminCommandPacket CreateNextOperation(string reason = "") =>
        new(OidcAdminOp.NextOperation, Target: string.Empty, Reason: reason ?? string.Empty);

    public static OidcAdminCommandPacket CreateSwitchOperation(string targetOperationId, string reason = "") =>
        new(OidcAdminOp.SwitchOperation, Target: targetOperationId ?? string.Empty, Reason: reason ?? string.Empty);

    public static OidcAdminCommandPacket CreateSetPlayMode(
        OnlinePlayMode mode, string? coopCoalition = "", string reason = "")
    {
        string target = mode == OnlinePlayMode.Coop
            ? (string.IsNullOrWhiteSpace(coopCoalition) ? "coop" : $"coop:{coopCoalition.Trim()}")
            : "pvp";
        return new(OidcAdminOp.SetPlayMode, Target: target, Reason: reason ?? string.Empty);
    }

    public static bool TryParsePlayModeTarget(string? rawTarget, out OnlinePlayMode mode, out string coopCoalition)
    {
        mode = OnlinePlayMode.Competitive;
        coopCoalition = string.Empty;
        if (string.IsNullOrWhiteSpace(rawTarget)) return false;
        string trimmed = rawTarget.Trim();
        int sep = trimmed.IndexOf(':');
        if (sep < 0)
        {
            return OnlineMissionModeHelpers.TryParsePlayMode(trimmed, out mode);
        }

        string modePart = trimmed[..sep].Trim();
        string sidePart = trimmed[(sep + 1)..].Trim();
        if (!OnlineMissionModeHelpers.TryParsePlayMode(modePart, out mode)) return false;
        if (mode == OnlinePlayMode.Coop)
        {
            if (sidePart.Length == 0) return false;
            coopCoalition = sidePart;
            return true;
        }

        return sidePart.Length == 0;
    }
}

/// <summary>Connected peer entry in <see cref="OidcAdminStatePacket"/> (never carries player emails).</summary>
public readonly record struct OidcAdminPeerEntry(
    long PeerId, string Callsign, string CanonicalId, OidcRole Role);

/// <summary>Active ban entry in <see cref="OidcAdminStatePacket"/>.</summary>
public readonly record struct OidcAdminBanEntry(
    string Id, string Target, string Reason, DateTimeOffset CreatedUtc);

/// <summary>
/// Server → client admin state snapshot (<see cref="OidcNetProtocol.TypeAdminState"/> = 45).
/// Roster, allowlist, and bans are populated only for authenticated Admin/Owner callers.
/// </summary>
public sealed record OidcAdminStatePacket(
    OidcRole CallerRole,
    bool WhitelistEnabled,
    string StatusMessage,
    IReadOnlyList<OidcAdminPeerEntry> Peers,
    IReadOnlyList<string> Allowlist,
    IReadOnlyList<OidcAdminBanEntry> Bans,
    IReadOnlyList<string>? Admins = null);

/// <summary>
/// Ephemeral ECDH P-256 + HKDF-SHA256 + AES-256-GCM envelope protecting
/// <see cref="OidcNetProtocol.TypeAuthOidcToken"/> over unencrypted ENet UDP.
/// </summary>
public static class OidcTokenEnvelope
{
    public const byte FlagEncrypted = 0x01;
    private const int CoordinateSize = 32;
    private const int AesKeySize = 32;
    private const int PreTagHeaderSize =
        1 + 1 + OidcNetProtocol.ChallengeNonceSize + OidcNetProtocol.UncompressedP256PublicKeySize
        + OidcNetProtocol.AesGcmNonceSize;
    private const int FixedHeaderSize = PreTagHeaderSize + OidcNetProtocol.AesGcmTagSize + 2;
    private const int AadSize = PreTagHeaderSize + 2 + OidcNetProtocol.UncompressedP256PublicKeySize;

    private static readonly byte[] HkdfInfoPrefix = Encoding.ASCII.GetBytes("IronSkies-OIDC-Token-v1");

    public static ECDiffieHellman CreateServerEphemeralKey() =>
        ECDiffieHellman.Create(ECCurve.NamedCurves.nistP256);

    public static byte[] CreateChallengeNonce() =>
        RandomNumberGenerator.GetBytes(OidcNetProtocol.ChallengeNonceSize);

    /// <summary>Exports an ECDH P-256 public key as a 65-byte SEC1 uncompressed point (0x04 || X || Y).</summary>
    public static byte[] ExportUncompressedPublicKey(ECDiffieHellman key)
    {
        ArgumentNullException.ThrowIfNull(key);
        ECParameters p = key.ExportParameters(includePrivateParameters: false);
        if (p.Q.X is null || p.Q.Y is null || p.Q.X.Length > CoordinateSize || p.Q.Y.Length > CoordinateSize)
            throw new CryptographicException("Invalid P-256 public key coordinates.");

        byte[] point = new byte[OidcNetProtocol.UncompressedP256PublicKeySize];
        point[0] = 0x04;
        p.Q.X.CopyTo(point, 1 + (CoordinateSize - p.Q.X.Length));
        p.Q.Y.CopyTo(point, 1 + CoordinateSize + (CoordinateSize - p.Q.Y.Length));
        return point;
    }

    public static byte[] EncryptTokenPacket(
        ReadOnlySpan<byte> serverEphemeralPublicKey, OidcTokenPayload payload)
    {
        ArgumentNullException.ThrowIfNull(payload);
        if (!IsValidUncompressedP256Point(serverEphemeralPublicKey))
            throw new ArgumentException("Expected 65-byte uncompressed P-256 point.", nameof(serverEphemeralPublicKey));
        if (payload.ChallengeNonce is null || payload.ChallengeNonce.Length != OidcNetProtocol.ChallengeNonceSize)
            throw new ArgumentException("ChallengeNonce must be 16 bytes.", nameof(payload));
        if (string.IsNullOrEmpty(payload.IdToken))
            throw new ArgumentException("IdToken cannot be empty.", nameof(payload));

        byte[] idTokenBytes = OidcNetProtocol.StrictUtf8.GetBytes(payload.IdToken);
        if (idTokenBytes.Length > OidcNetProtocol.MaxIdTokenUtf8Bytes)
            throw new ArgumentException($"IdToken exceeds {OidcNetProtocol.MaxIdTokenUtf8Bytes} UTF-8 bytes.", nameof(payload));

        byte[] callsignBytes = OidcNetProtocol.StrictUtf8.GetBytes(payload.RequestedCallsign ?? string.Empty);
        if (callsignBytes.Length > OidcNetProtocol.MaxCallsignUtf8Bytes)
            throw new ArgumentException($"RequestedCallsign exceeds {OidcNetProtocol.MaxCallsignUtf8Bytes} UTF-8 bytes.", nameof(payload));

        byte[] plaintext = new byte[OidcNetProtocol.ChallengeNonceSize + 2 + idTokenBytes.Length + 2 + callsignBytes.Length];
        byte[]? sharedSecret = null;
        byte[] aesKey = new byte[AesKeySize];
        try
        {
            int pos = 0;
            payload.ChallengeNonce.CopyTo(plaintext, pos);
            pos += OidcNetProtocol.ChallengeNonceSize;
            BinaryPrimitives.WriteUInt16LittleEndian(plaintext.AsSpan(pos, 2), (ushort)idTokenBytes.Length);
            pos += 2;
            idTokenBytes.CopyTo(plaintext, pos);
            pos += idTokenBytes.Length;
            BinaryPrimitives.WriteUInt16LittleEndian(plaintext.AsSpan(pos, 2), (ushort)callsignBytes.Length);
            pos += 2;
            callsignBytes.CopyTo(plaintext, pos);

            using ECDiffieHellman serverPub = ImportUncompressedPublicKey(serverEphemeralPublicKey);
            using ECDiffieHellman clientKey = ECDiffieHellman.Create(ECCurve.NamedCurves.nistP256);
            byte[] clientPub = ExportUncompressedPublicKey(clientKey);
            sharedSecret = clientKey.DeriveRawSecretAgreement(serverPub.PublicKey);
            DeriveEnvelopeKey(sharedSecret, payload.ChallengeNonce, serverEphemeralPublicKey, clientPub, aesKey);

            byte[] aesNonce = RandomNumberGenerator.GetBytes(OidcNetProtocol.AesGcmNonceSize);
            byte[] packet = new byte[FixedHeaderSize + plaintext.Length];
            Span<byte> pSpan = packet;
            int hdr = 0;
            pSpan[hdr++] = OidcNetProtocol.TypeAuthOidcToken;
            pSpan[hdr++] = FlagEncrypted;
            payload.ChallengeNonce.CopyTo(pSpan.Slice(hdr, OidcNetProtocol.ChallengeNonceSize));
            hdr += OidcNetProtocol.ChallengeNonceSize;
            clientPub.CopyTo(pSpan.Slice(hdr, OidcNetProtocol.UncompressedP256PublicKeySize));
            hdr += OidcNetProtocol.UncompressedP256PublicKeySize;
            aesNonce.CopyTo(pSpan.Slice(hdr, OidcNetProtocol.AesGcmNonceSize));
            hdr += OidcNetProtocol.AesGcmNonceSize;
            Span<byte> tagSpan = pSpan.Slice(hdr, OidcNetProtocol.AesGcmTagSize);
            hdr += OidcNetProtocol.AesGcmTagSize;
            BinaryPrimitives.WriteUInt16LittleEndian(pSpan.Slice(hdr, 2), (ushort)plaintext.Length);
            hdr += 2;

            Span<byte> aad = stackalloc byte[AadSize];
            BuildAad(pSpan[..FixedHeaderSize], serverEphemeralPublicKey, aad);

            using var aes = new AesGcm(aesKey, OidcNetProtocol.AesGcmTagSize);
            aes.Encrypt(aesNonce, plaintext, pSpan.Slice(hdr, plaintext.Length), tagSpan, aad);
            return packet;
        }
        finally
        {
            CryptographicOperations.ZeroMemory(plaintext);
            CryptographicOperations.ZeroMemory(aesKey);
            if (sharedSecret is not null) CryptographicOperations.ZeroMemory(sharedSecret);
        }
    }

    public static bool DecryptTokenPacket(
        ECDiffieHellman serverKey, ReadOnlySpan<byte> packet, out OidcTokenPayload? payload) =>
        DecryptTokenPacketCore(serverKey, default, hasExpectedNonce: false, packet, out payload);

    public static bool DecryptTokenPacket(
        ECDiffieHellman serverKey,
        ReadOnlySpan<byte> expectedChallengeNonce,
        ReadOnlySpan<byte> packet,
        out OidcTokenPayload? payload)
    {
        if (expectedChallengeNonce.Length != OidcNetProtocol.ChallengeNonceSize)
        {
            payload = null;
            return false;
        }

        return DecryptTokenPacketCore(serverKey, expectedChallengeNonce, hasExpectedNonce: true, packet, out payload);
    }

    private static bool DecryptTokenPacketCore(
        ECDiffieHellman serverKey,
        ReadOnlySpan<byte> expectedChallengeNonce,
        bool hasExpectedNonce,
        ReadOnlySpan<byte> packet,
        out OidcTokenPayload? payload)
    {
        payload = null;
        if (serverKey is null || packet.Length < FixedHeaderSize + OidcNetProtocol.ChallengeNonceSize + 4) return false;
        if (packet[0] != OidcNetProtocol.TypeAuthOidcToken || packet[1] != FlagEncrypted) return false;

        int pos = 2;
        ReadOnlySpan<byte> headerNonce = packet.Slice(pos, OidcNetProtocol.ChallengeNonceSize);
        pos += OidcNetProtocol.ChallengeNonceSize;
        if (hasExpectedNonce && !CryptographicOperations.FixedTimeEquals(headerNonce, expectedChallengeNonce))
            return false;

        ReadOnlySpan<byte> clientPub = packet.Slice(pos, OidcNetProtocol.UncompressedP256PublicKeySize);
        pos += OidcNetProtocol.UncompressedP256PublicKeySize;
        if (!IsValidUncompressedP256Point(clientPub)) return false;

        ReadOnlySpan<byte> aesNonce = packet.Slice(pos, OidcNetProtocol.AesGcmNonceSize);
        pos += OidcNetProtocol.AesGcmNonceSize;
        ReadOnlySpan<byte> tag = packet.Slice(pos, OidcNetProtocol.AesGcmTagSize);
        pos += OidcNetProtocol.AesGcmTagSize;
        ushort cipherLen = BinaryPrimitives.ReadUInt16LittleEndian(packet.Slice(pos, 2));
        pos += 2;

        const int maxPlaintext = OidcNetProtocol.ChallengeNonceSize + 2 + OidcNetProtocol.MaxIdTokenUtf8Bytes
            + 2 + OidcNetProtocol.MaxCallsignUtf8Bytes;
        if (cipherLen < OidcNetProtocol.ChallengeNonceSize + 4 || cipherLen > maxPlaintext || packet.Length != pos + cipherLen)
            return false;

        byte[] plaintext = new byte[cipherLen];
        byte[]? sharedSecret = null;
        byte[] aesKey = new byte[AesKeySize];
        try
        {
            byte[] serverPub = ExportUncompressedPublicKey(serverKey);
            using ECDiffieHellman peerKey = ImportUncompressedPublicKey(clientPub);
            sharedSecret = serverKey.DeriveRawSecretAgreement(peerKey.PublicKey);

            ReadOnlySpan<byte> effectiveNonce = hasExpectedNonce ? expectedChallengeNonce : headerNonce;
            DeriveEnvelopeKey(sharedSecret, effectiveNonce, serverPub, clientPub, aesKey);

            Span<byte> aad = stackalloc byte[AadSize];
            BuildAad(packet[..FixedHeaderSize], serverPub, aad);

            using var aes = new AesGcm(aesKey, OidcNetProtocol.AesGcmTagSize);
            aes.Decrypt(aesNonce, packet.Slice(pos, cipherLen), tag, plaintext, aad);

            ReadOnlySpan<byte> inner = plaintext;
            ReadOnlySpan<byte> innerNonce = inner[..OidcNetProtocol.ChallengeNonceSize];
            if (!CryptographicOperations.FixedTimeEquals(innerNonce, effectiveNonce)) return false;

            int off = OidcNetProtocol.ChallengeNonceSize;
            if (!OidcNetProtocol.TryReadString(inner, ref off, OidcNetProtocol.MaxIdTokenUtf8Bytes, out string idToken)
                || string.IsNullOrEmpty(idToken)
                || !OidcNetProtocol.TryReadString(inner, ref off, OidcNetProtocol.MaxCallsignUtf8Bytes, out string callsign)
                || off != inner.Length)
                return false;

            payload = new OidcTokenPayload(idToken, callsign, innerNonce.ToArray());
            return true;
        }
        catch (Exception ex) when (ex is CryptographicException or DecoderFallbackException or ArgumentException)
        {
            return false;
        }
        finally
        {
            CryptographicOperations.ZeroMemory(plaintext);
            CryptographicOperations.ZeroMemory(aesKey);
            if (sharedSecret is not null) CryptographicOperations.ZeroMemory(sharedSecret);
        }
    }

    internal static bool IsValidUncompressedP256Point(ReadOnlySpan<byte> point) =>
        point.Length == OidcNetProtocol.UncompressedP256PublicKeySize && point[0] == 0x04;

    private static ECDiffieHellman ImportUncompressedPublicKey(ReadOnlySpan<byte> point)
    {
        if (!IsValidUncompressedP256Point(point))
            throw new CryptographicException("Expected 65-byte uncompressed P-256 point.");
        return ECDiffieHellman.Create(new ECParameters
        {
            Curve = ECCurve.NamedCurves.nistP256,
            Q = new ECPoint
            {
                X = point.Slice(1, CoordinateSize).ToArray(),
                Y = point.Slice(1 + CoordinateSize, CoordinateSize).ToArray(),
            },
        });
    }

    private static void DeriveEnvelopeKey(
        ReadOnlySpan<byte> sharedSecret,
        ReadOnlySpan<byte> challengeNonce,
        ReadOnlySpan<byte> serverPub,
        ReadOnlySpan<byte> clientPub,
        Span<byte> destination)
    {
        Span<byte> info = stackalloc byte[HkdfInfoPrefix.Length + serverPub.Length + clientPub.Length];
        HkdfInfoPrefix.CopyTo(info);
        serverPub.CopyTo(info.Slice(HkdfInfoPrefix.Length));
        clientPub.CopyTo(info.Slice(HkdfInfoPrefix.Length + serverPub.Length));
        HKDF.DeriveKey(HashAlgorithmName.SHA256, sharedSecret, destination, salt: challengeNonce, info: info);
    }

    private static void BuildAad(
        ReadOnlySpan<byte> packetHeader, ReadOnlySpan<byte> serverPub, Span<byte> destination)
    {
        packetHeader[..PreTagHeaderSize].CopyTo(destination);
        packetHeader.Slice(PreTagHeaderSize + OidcNetProtocol.AesGcmTagSize, 2).CopyTo(destination.Slice(PreTagHeaderSize));
        serverPub.CopyTo(destination.Slice(PreTagHeaderSize + 2));
    }
}

/// <summary>
/// Standalone Channel 0 reliable binary codec for OIDC authentication and in-game admin RPCs
/// (ADR-0062 / Spec 0125). Leaves <c>NetProtocol.cs</c> byte-identical.
/// </summary>
public static class OidcNetProtocol
{
    public const byte TypeAuthOidcChallenge = 42;
    public const byte TypeAuthOidcToken = 43;
    public const byte TypeAdminCommand = 44;
    public const byte TypeAdminState = 45;

    public const byte AuthFailOidcRequired = 9;
    public const byte AuthFailOidcInvalid = 10;
    public const byte AuthFailOidcExpired = 11;

    public const int ChallengeNonceSize = 16;
    public const int UncompressedP256PublicKeySize = 65;
    public const int AesGcmNonceSize = 12;
    public const int AesGcmTagSize = 16;

    public const int MaxIdTokenUtf8Bytes = 8192;
    public const int MaxCallsignUtf8Bytes = 64;
    public const int MaxProviders = 8;
    public const int MaxProviderStringUtf8Bytes = 256;
    public const int MaxRosterEntries = 128;
    public const int MaxAllowlistEntries = 512;
    public const int MaxBanEntries = 512;
    public const int MaxAdminEntries = 128;
    private const byte AdminStateExtMagic0 = 0xA7;
    private const byte AdminStateExtMagic1 = 0x01;
    public const int MaxCanonicalIdUtf8Bytes = 320;
    public const int MaxAdminTargetUtf8Bytes = MaxCanonicalIdUtf8Bytes;
    public const int MaxAdminReasonUtf8Bytes = 256;
    public const int MaxStatusMessageUtf8Bytes = 512;
    public const int MaxBanIdUtf8Bytes = 64;
    public const int MaxAdminStatePacketBytes = 262_144;

    internal static readonly UTF8Encoding StrictUtf8 = new(encoderShouldEmitUTF8Identifier: false, throwOnInvalidBytes: true);

    public static bool TryParseAuthMode(string? raw, out OidcAuthMode mode)
    {
        mode = OidcAuthMode.Open;
        if (string.IsNullOrWhiteSpace(raw)) return false;
        switch (raw.Trim().ToLowerInvariant())
        {
            case "open": mode = OidcAuthMode.Open; return true;
            case "password": mode = OidcAuthMode.Password; return true;
            case "oidc": mode = OidcAuthMode.Oidc; return true;
            case "oidc-whitelist":
            case "oidc_whitelist": mode = OidcAuthMode.OidcWhitelist; return true;
            default: return false;
        }
    }

    public static string FormatAuthMode(OidcAuthMode mode) => mode switch
    {
        OidcAuthMode.Open => "open",
        OidcAuthMode.Password => "password",
        OidcAuthMode.Oidc => "oidc",
        OidcAuthMode.OidcWhitelist => "oidc-whitelist",
        _ => "open",
    };

    public static bool TryParseRole(string? raw, out OidcRole role)
    {
        role = OidcRole.Player;
        if (string.IsNullOrWhiteSpace(raw)) return false;
        switch (raw.Trim().ToLowerInvariant())
        {
            case "player": role = OidcRole.Player; return true;
            case "admin": role = OidcRole.Admin; return true;
            case "owner": role = OidcRole.Owner; return true;
            default: return false;
        }
    }

    public static string FormatRole(OidcRole role) => role switch
    {
        OidcRole.Owner => "owner",
        OidcRole.Admin => "admin",
        _ => "player",
    };

    public static byte[] EncodeChallenge(OidcChallengePacket challenge)
    {
        ArgumentNullException.ThrowIfNull(challenge);
        if (challenge.AuthMode is not (OidcAuthMode.Oidc or OidcAuthMode.OidcWhitelist))
            throw new ArgumentException("OIDC challenge requires Oidc or OidcWhitelist mode.", nameof(challenge));
        if (challenge.ChallengeNonce is null || challenge.ChallengeNonce.Length != ChallengeNonceSize)
            throw new ArgumentException("ChallengeNonce must be 16 bytes.", nameof(challenge));
        if (challenge.ServerEphemeralPublicKey is null
            || !OidcTokenEnvelope.IsValidUncompressedP256Point(challenge.ServerEphemeralPublicKey))
            throw new ArgumentException("ServerEphemeralPublicKey must be 65-byte uncompressed P-256.", nameof(challenge));

        IReadOnlyList<OidcProviderHint> providers = challenge.Providers ?? Array.Empty<OidcProviderHint>();
        if (providers.Count > MaxProviders)
            throw new ArgumentException($"Provider count exceeds maximum ({MaxProviders}).", nameof(challenge));

        var buffer = new List<byte>(128 + providers.Count * 96) { TypeAuthOidcChallenge, (byte)challenge.AuthMode };
        buffer.AddRange(challenge.ChallengeNonce);
        buffer.AddRange(challenge.ServerEphemeralPublicKey);
        buffer.Add((byte)providers.Count);
        for (int i = 0; i < providers.Count; i++)
        {
            WriteString(buffer, providers[i].Issuer, MaxProviderStringUtf8Bytes, nameof(challenge));
            WriteString(buffer, providers[i].ClientId, MaxProviderStringUtf8Bytes, nameof(challenge));
            WriteString(buffer, providers[i].DisplayName, MaxProviderStringUtf8Bytes, nameof(challenge));
        }

        return buffer.ToArray();
    }

    public static bool TryDecodeChallenge(ReadOnlySpan<byte> data, out OidcChallengePacket? challenge)
    {
        challenge = null;
        const int minSize = 1 + 1 + ChallengeNonceSize + UncompressedP256PublicKeySize + 1;
        if (data.Length < minSize || data[0] != TypeAuthOidcChallenge) return false;

        var mode = (OidcAuthMode)data[1];
        if (mode is not (OidcAuthMode.Oidc or OidcAuthMode.OidcWhitelist)) return false;

        int off = 2;
        byte[] nonce = data.Slice(off, ChallengeNonceSize).ToArray();
        off += ChallengeNonceSize;
        ReadOnlySpan<byte> pubSpan = data.Slice(off, UncompressedP256PublicKeySize);
        if (!OidcTokenEnvelope.IsValidUncompressedP256Point(pubSpan)) return false;
        byte[] serverPub = pubSpan.ToArray();
        off += UncompressedP256PublicKeySize;

        int providerCount = data[off++];
        if (providerCount > MaxProviders || data.Length - off < providerCount * 6) return false;

        var providers = new OidcProviderHint[providerCount];
        for (int i = 0; i < providerCount; i++)
        {
            if (!TryReadString(data, ref off, MaxProviderStringUtf8Bytes, out string issuer)
                || !TryReadString(data, ref off, MaxProviderStringUtf8Bytes, out string clientId)
                || !TryReadString(data, ref off, MaxProviderStringUtf8Bytes, out string displayName))
                return false;
            providers[i] = new OidcProviderHint(issuer, clientId, displayName);
        }

        if (off != data.Length) return false;
        challenge = new OidcChallengePacket(mode, providers, nonce, serverPub);
        return true;
    }

    public static byte[] EncodeAdminCommand(OidcAdminCommandPacket command)
    {
        ArgumentNullException.ThrowIfNull(command);
        if ((byte)command.Op > (byte)OidcAdminOp.SetPlayMode)
            throw new ArgumentOutOfRangeException(nameof(command), "Unknown OidcAdminOp.");
        if ((byte)command.RoleArg > (byte)OidcRole.Owner)
            throw new ArgumentOutOfRangeException(nameof(command), "Unknown OidcRole.");

        var buffer = new List<byte>(64)
        {
            TypeAdminCommand, (byte)command.Op, command.BoolArg ? (byte)1 : (byte)0, (byte)command.RoleArg,
        };
        WriteString(buffer, command.Target, MaxAdminTargetUtf8Bytes, nameof(command));
        WriteString(buffer, command.Reason, MaxAdminReasonUtf8Bytes, nameof(command));
        return buffer.ToArray();
    }

    public static bool TryDecodeAdminCommand(ReadOnlySpan<byte> data, out OidcAdminCommandPacket? command)
    {
        command = null;
        if (data.Length < 8 || data[0] != TypeAdminCommand) return false;

        byte opByte = data[1], boolByte = data[2], roleByte = data[3];
        if (opByte > (byte)OidcAdminOp.SetPlayMode || boolByte > 1 || roleByte > (byte)OidcRole.Owner) return false;

        int off = 4;
        if (!TryReadString(data, ref off, MaxAdminTargetUtf8Bytes, out string target)
            || !TryReadString(data, ref off, MaxAdminReasonUtf8Bytes, out string reason)
            || off != data.Length)
            return false;

        command = new OidcAdminCommandPacket((OidcAdminOp)opByte, target, reason, boolByte == 1, (OidcRole)roleByte);
        return true;
    }

    public static byte[] EncodeAdminState(OidcAdminStatePacket state)
    {
        ArgumentNullException.ThrowIfNull(state);
        if ((byte)state.CallerRole > (byte)OidcRole.Owner)
            throw new ArgumentOutOfRangeException(nameof(state), "Unknown OidcRole.");

        IReadOnlyList<OidcAdminPeerEntry> peers = state.Peers ?? Array.Empty<OidcAdminPeerEntry>();
        IReadOnlyList<string> allowlist = state.Allowlist ?? Array.Empty<string>();
        IReadOnlyList<OidcAdminBanEntry> bans = state.Bans ?? Array.Empty<OidcAdminBanEntry>();
        IReadOnlyList<string> admins = state.Admins ?? Array.Empty<string>();
        if (peers.Count > MaxRosterEntries)
            throw new ArgumentException($"Peer roster exceeds maximum ({MaxRosterEntries}).", nameof(state));
        if (allowlist.Count > MaxAllowlistEntries)
            throw new ArgumentException($"Allowlist exceeds maximum ({MaxAllowlistEntries}).", nameof(state));
        if (bans.Count > MaxBanEntries)
            throw new ArgumentException($"Ban list exceeds maximum ({MaxBanEntries}).", nameof(state));
        if (admins.Count > MaxAdminEntries)
            throw new ArgumentException($"Admin list exceeds maximum ({MaxAdminEntries}).", nameof(state));

        var buffer = new List<byte>(256)
        {
            TypeAdminState, (byte)state.CallerRole, state.WhitelistEnabled ? (byte)1 : (byte)0,
        };
        WriteString(buffer, state.StatusMessage, MaxStatusMessageUtf8Bytes, nameof(state));

        WriteUInt16(buffer, (ushort)peers.Count);
        for (int i = 0; i < peers.Count; i++)
        {
            OidcAdminPeerEntry p = peers[i];
            if ((byte)p.Role > (byte)OidcRole.Owner)
                throw new ArgumentOutOfRangeException(nameof(state), "Unknown peer OidcRole.");
            WriteInt64(buffer, p.PeerId);
            buffer.Add((byte)p.Role);
            WriteString(buffer, p.Callsign, MaxCallsignUtf8Bytes, nameof(state));
            WriteString(buffer, p.CanonicalId, MaxCanonicalIdUtf8Bytes, nameof(state));
        }

        WriteUInt16(buffer, (ushort)allowlist.Count);
        for (int i = 0; i < allowlist.Count; i++)
            WriteString(buffer, allowlist[i], MaxCanonicalIdUtf8Bytes, nameof(state));

        WriteUInt16(buffer, (ushort)bans.Count);
        for (int i = 0; i < bans.Count; i++)
        {
            OidcAdminBanEntry b = bans[i];
            WriteString(buffer, b.Id, MaxBanIdUtf8Bytes, nameof(state));
            WriteString(buffer, b.Target, MaxCanonicalIdUtf8Bytes, nameof(state));
            WriteString(buffer, b.Reason, MaxAdminReasonUtf8Bytes, nameof(state));
            WriteInt64(buffer, b.CreatedUtc.ToUnixTimeSeconds());
        }

        if (admins.Count > 0)
        {
            buffer.Add(AdminStateExtMagic0);
            buffer.Add(AdminStateExtMagic1);
            WriteUInt16(buffer, (ushort)admins.Count);
            for (int i = 0; i < admins.Count; i++)
                WriteString(buffer, admins[i], MaxCanonicalIdUtf8Bytes, nameof(state));
        }

        if (buffer.Count > MaxAdminStatePacketBytes)
            throw new ArgumentException($"Admin state packet exceeds {MaxAdminStatePacketBytes} B.", nameof(state));
        return buffer.ToArray();
    }

    public static bool TryDecodeAdminState(ReadOnlySpan<byte> data, out OidcAdminStatePacket? state)
    {
        state = null;
        if (data.Length < 11 || data.Length > MaxAdminStatePacketBytes || data[0] != TypeAdminState) return false;

        byte callerRoleByte = data[1], whitelistByte = data[2];
        if (callerRoleByte > (byte)OidcRole.Owner || whitelistByte > 1) return false;

        int off = 3;
        if (!TryReadString(data, ref off, MaxStatusMessageUtf8Bytes, out string statusMessage)) return false;

        if (!TryReadUInt16(data, ref off, out ushort peerCount)
            || peerCount > MaxRosterEntries || data.Length - off < peerCount * 13)
            return false;
        var peers = new OidcAdminPeerEntry[peerCount];
        for (int i = 0; i < peerCount; i++)
        {
            if (!TryReadInt64(data, ref off, out long peerId) || off >= data.Length) return false;
            byte roleByte = data[off++];
            if (roleByte > (byte)OidcRole.Owner
                || !TryReadString(data, ref off, MaxCallsignUtf8Bytes, out string callsign)
                || !TryReadString(data, ref off, MaxCanonicalIdUtf8Bytes, out string canonicalId))
                return false;
            peers[i] = new OidcAdminPeerEntry(peerId, callsign, canonicalId, (OidcRole)roleByte);
        }

        if (!TryReadUInt16(data, ref off, out ushort allowCount)
            || allowCount > MaxAllowlistEntries || data.Length - off < allowCount * 2)
            return false;
        var allowlist = new string[allowCount];
        for (int i = 0; i < allowCount; i++)
        {
            if (!TryReadString(data, ref off, MaxCanonicalIdUtf8Bytes, out string entry)) return false;
            allowlist[i] = entry;
        }

        if (!TryReadUInt16(data, ref off, out ushort banCount)
            || banCount > MaxBanEntries || data.Length - off < banCount * 14)
            return false;
        var bans = new OidcAdminBanEntry[banCount];
        for (int i = 0; i < banCount; i++)
        {
            if (!TryReadString(data, ref off, MaxBanIdUtf8Bytes, out string id)
                || !TryReadString(data, ref off, MaxCanonicalIdUtf8Bytes, out string target)
                || !TryReadString(data, ref off, MaxAdminReasonUtf8Bytes, out string reason)
                || !TryReadInt64(data, ref off, out long createdUnix))
                return false;
            DateTimeOffset createdUtc;
            try { createdUtc = DateTimeOffset.FromUnixTimeSeconds(createdUnix); }
            catch (ArgumentOutOfRangeException) { return false; }
            bans[i] = new OidcAdminBanEntry(id, target, reason, createdUtc);
        }

        string[] admins = Array.Empty<string>();
        if (off < data.Length)
        {
            if (data.Length - off < 4
                || data[off] != AdminStateExtMagic0
                || data[off + 1] != AdminStateExtMagic1)
                return false;
            off += 2;
            if (!TryReadUInt16(data, ref off, out ushort adminCount)
                || adminCount > MaxAdminEntries || data.Length - off < adminCount * 2)
                return false;
            admins = new string[adminCount];
            for (int i = 0; i < adminCount; i++)
            {
                if (!TryReadString(data, ref off, MaxCanonicalIdUtf8Bytes, out string adminEntry)) return false;
                admins[i] = adminEntry;
            }
        }

        if (off != data.Length) return false;
        state = new OidcAdminStatePacket(
            (OidcRole)callerRoleByte, whitelistByte == 1, statusMessage, peers, allowlist, bans, admins);
        return true;
    }

    internal static bool TryReadString(ReadOnlySpan<byte> data, ref int offset, int maxUtf8Bytes, out string value)
    {
        value = string.Empty;
        if (!TryReadUInt16(data, ref offset, out ushort len) || len > maxUtf8Bytes || data.Length - offset < len)
            return false;
        if (len == 0) return true;
        try
        {
            value = StrictUtf8.GetString(data.Slice(offset, len));
            offset += len;
            return true;
        }
        catch (DecoderFallbackException) { return false; }
    }

    private static void WriteString(List<byte> buffer, string? value, int maxUtf8Bytes, string paramName)
    {
        byte[] utf8 = StrictUtf8.GetBytes(value ?? string.Empty);
        if (utf8.Length > maxUtf8Bytes)
            throw new ArgumentException($"String field exceeds {maxUtf8Bytes} UTF-8 bytes.", paramName);
        WriteUInt16(buffer, (ushort)utf8.Length);
        if (utf8.Length > 0) buffer.AddRange(utf8);
    }

    private static void WriteUInt16(List<byte> buffer, ushort value)
    {
        buffer.Add((byte)(value & 0xFF));
        buffer.Add((byte)((value >> 8) & 0xFF));
    }

    private static void WriteInt64(List<byte> buffer, long value)
    {
        Span<byte> tmp = stackalloc byte[8];
        BinaryPrimitives.WriteInt64LittleEndian(tmp, value);
        for (int i = 0; i < 8; i++) buffer.Add(tmp[i]);
    }

    private static bool TryReadUInt16(ReadOnlySpan<byte> data, ref int offset, out ushort value)
    {
        value = 0;
        if (data.Length - offset < 2) return false;
        value = BinaryPrimitives.ReadUInt16LittleEndian(data.Slice(offset, 2));
        offset += 2;
        return true;
    }

    private static bool TryReadInt64(ReadOnlySpan<byte> data, ref int offset, out long value)
    {
        value = 0;
        if (data.Length - offset < 8) return false;
        value = BinaryPrimitives.ReadInt64LittleEndian(data.Slice(offset, 8));
        offset += 8;
        return true;
    }
}

/// <summary>RFC 4648 §5 Base64Url encoding/decoding shared across OIDC components.</summary>
internal static class OidcBase64Url
{
    public static string Encode(ReadOnlySpan<byte> bytes) =>
        Convert.ToBase64String(bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_');

    public static bool TryDecode(string? encoded, out byte[] bytes)
    {
        bytes = Array.Empty<byte>();
        if (string.IsNullOrEmpty(encoded)) return false;
        int mod = encoded.Length % 4;
        if (mod == 1) return false;

        int pad = mod == 0 ? 0 : 4 - mod;
        char[] chars = new char[encoded.Length + pad];
        for (int i = 0; i < encoded.Length; i++)
        {
            char c = encoded[i];
            if (c is '+' or '/' or '=' || char.IsWhiteSpace(c)) return false;
            chars[i] = c switch { '-' => '+', '_' => '/', _ => c };
        }

        for (int i = 0; i < pad; i++) chars[encoded.Length + i] = '=';
        try
        {
            bytes = Convert.FromBase64CharArray(chars, 0, chars.Length);
            return true;
        }
        catch (FormatException) { return false; }
    }
}
