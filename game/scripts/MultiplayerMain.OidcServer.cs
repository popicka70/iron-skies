using System;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Text;
using Godot;
using IronSkies.FlightModel.Net;
using IronSkies.Game.Net;

namespace IronSkies.Game;

public sealed partial class MultiplayerMain
{
    private bool ConfigureServerOidc(NetworkServer server, string? password)
    {
        string? rawAuth = ReadOption("--auth");
        if (string.IsNullOrWhiteSpace(rawAuth))
        {
            // Default backward-compatible mode: password if --password non-empty, else open.
            // Zero outbound HTTP requests.
            server.OidcConfig = null;
            return true;
        }

        if (!OidcNetProtocol.TryParseAuthMode(rawAuth, out OidcAuthMode mode))
        {
            GD.PushError(
                $"[oidc] Invalid --auth mode '{rawAuth}'. Expected: open, password, oidc, or oidc-whitelist.");
            return false;
        }

        if (mode == OidcAuthMode.Open)
        {
            server.OidcConfig = new OidcServerConfig
            {
                AuthMode = OidcAuthMode.Open,
                ExplicitAuthMode = true,
            };
            return true;
        }

        if (mode == OidcAuthMode.Password)
        {
            if (string.IsNullOrEmpty(password))
            {
                GD.PushError("[oidc] --auth password requires --password <secret>.");
                return false;
            }

            server.OidcConfig = null;
            return true;
        }

        List<string> rawIssuers = ReadOptions("--oidc-issuer");
        if (rawIssuers.Count == 0)
        {
            rawIssuers.Add(OidcProviderConfig.GoogleIssuer);
        }

        var issuers = new List<string>(rawIssuers.Count);
        var seenIssuers = new HashSet<string>(StringComparer.Ordinal);
        for (int i = 0; i < rawIssuers.Count; i++)
        {
            string normalized = rawIssuers[i].Trim().TrimEnd('/');
            if (!Uri.TryCreate(normalized, UriKind.Absolute, out Uri? uri)
                || !IsAllowedOidcIssuerUri(uri)
                || Encoding.UTF8.GetByteCount(normalized) > OidcNetProtocol.MaxProviderStringUtf8Bytes)
            {
                GD.PushError($"[oidc] Invalid --oidc-issuer URL '{rawIssuers[i]}' (must be https:// or loopback http://).");
                return false;
            }

            if (seenIssuers.Add(normalized))
            {
                issuers.Add(normalized);
            }
        }

        if (issuers.Count > OidcNetProtocol.MaxProviders)
        {
            GD.PushError($"[oidc] Too many --oidc-issuer values ({issuers.Count} > max {OidcNetProtocol.MaxProviders}).");
            return false;
        }

        List<string> clientIds = ReadOptions("--oidc-client-id");
        if (clientIds.Count == 0)
        {
            GD.PushError($"[oidc] --auth {OidcNetProtocol.FormatAuthMode(mode)} requires --oidc-client-id <client-id>.");
            return false;
        }

        if (clientIds.Count != 1 && clientIds.Count != issuers.Count)
        {
            GD.PushError(
                $"[oidc] --oidc-client-id count ({clientIds.Count}) must be 1 or match --oidc-issuer count ({issuers.Count}).");
            return false;
        }

        for (int i = 0; i < clientIds.Count; i++)
        {
            if (Encoding.UTF8.GetByteCount(clientIds[i]) > OidcNetProtocol.MaxProviderStringUtf8Bytes)
            {
                GD.PushError("[oidc] --oidc-client-id exceeds maximum UTF-8 byte length.");
                return false;
            }
        }

        string? jwksFile = ReadOption("--oidc-jwks-file");
        if (!string.IsNullOrWhiteSpace(jwksFile))
        {
            jwksFile = Path.GetFullPath(jwksFile.Trim());
            if (!File.Exists(jwksFile))
            {
                GD.PushError($"[oidc] --oidc-jwks-file not found: '{jwksFile}'.");
                return false;
            }
        }
        else
        {
            jwksFile = null;
        }

        string? adminClaim = ReadOption("--oidc-admin-claim");
        adminClaim = string.IsNullOrWhiteSpace(adminClaim) ? null : adminClaim.Trim();
        List<string> adminRoleValues = ReadOptions("--oidc-admin-role");
        if (adminClaim is null && adminRoleValues.Count > 0)
        {
            GD.PushError("[oidc] --oidc-admin-role requires --oidc-admin-claim <claim-path>.");
            return false;
        }

        if (adminClaim is not null)
        {
            string[] segments = adminClaim.Split('.');
            if (adminClaim.Length > 128 || segments.Length == 0 || segments.Length > 6)
            {
                GD.PushError($"[oidc] Invalid --oidc-admin-claim '{adminClaim}'.");
                return false;
            }

            for (int i = 0; i < segments.Length; i++)
            {
                if (string.IsNullOrWhiteSpace(segments[i]))
                {
                    GD.PushError($"[oidc] Invalid --oidc-admin-claim '{adminClaim}'.");
                    return false;
                }
            }
        }

        IReadOnlyList<string>? claimRolesArg = adminRoleValues.Count > 0 ? adminRoleValues.ToArray() : null;

        var providers = new OidcProviderConfig[issuers.Count];
        for (int i = 0; i < issuers.Count; i++)
        {
            string issuer = issuers[i];
            string clientId = clientIds.Count == 1 ? clientIds[0] : clientIds[i];
            if (string.Equals(issuer, OidcProviderConfig.GoogleIssuer, StringComparison.Ordinal))
            {
                providers[i] = jwksFile is null
                    ? OidcProviderConfig.CreateGoogleDefault(clientId, adminClaim, claimRolesArg)
                    : new OidcProviderConfig(
                        issuer, clientId, "Google", StaticJwksFilePath: jwksFile,
                        AdminRoleClaim: adminClaim, AdminRoleValues: claimRolesArg);
            }
            else
            {
                providers[i] = new OidcProviderConfig(
                    issuer, clientId, DeriveOidcProviderDisplayName(issuer), StaticJwksFilePath: jwksFile,
                    AdminRoleClaim: adminClaim, AdminRoleValues: claimRolesArg);
            }
        }

        string? accessFile = ReadOption("--access-file");
        accessFile = string.IsNullOrWhiteSpace(accessFile) ? null : Path.GetFullPath(accessFile.Trim());
        string? bootstrapOwner = ReadOption("--oidc-owner");
        bootstrapOwner = string.IsNullOrWhiteSpace(bootstrapOwner) ? null : bootstrapOwner.Trim();
        List<string> staticAdmins = ReadOptions("--oidc-admin");

        server.OidcConfig = new OidcServerConfig
        {
            AuthMode = mode,
            ExplicitAuthMode = true,
            Providers = providers,
            AccessFilePath = accessFile,
            BootstrapOwner = bootstrapOwner,
            StaticAdmins = staticAdmins,
            RequireWhitelist = HasFlag("--require-whitelist"),
        };
        return true;
    }

    private static List<string> ReadOptions(string name)
    {
        var values = new List<string>();
        string[] args = OS.GetCmdlineUserArgs();
        for (int i = 0; i < args.Length - 1; i++)
        {
            if (args[i] != name)
            {
                continue;
            }

            string raw = args[i + 1];
            if (string.IsNullOrWhiteSpace(raw))
            {
                continue;
            }

            string[] parts = raw.Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
            for (int j = 0; j < parts.Length; j++)
            {
                if (!string.IsNullOrEmpty(parts[j]))
                {
                    values.Add(parts[j]);
                }
            }
        }

        return values;
    }

    private static bool IsAllowedOidcIssuerUri(Uri uri)
    {
        if (string.IsNullOrWhiteSpace(uri.Host))
        {
            return false;
        }

        if (string.Equals(uri.Scheme, Uri.UriSchemeHttps, StringComparison.OrdinalIgnoreCase))
        {
            return true;
        }

        if (!string.Equals(uri.Scheme, Uri.UriSchemeHttp, StringComparison.OrdinalIgnoreCase))
        {
            return false;
        }

        return uri.IsLoopback
            || string.Equals(uri.Host, "localhost", StringComparison.OrdinalIgnoreCase)
            || (IPAddress.TryParse(uri.Host, out IPAddress? ip) && IPAddress.IsLoopback(ip));
    }

    private static string DeriveOidcProviderDisplayName(string issuer)
    {
        if (Uri.TryCreate(issuer, UriKind.Absolute, out Uri? uri) && !string.IsNullOrWhiteSpace(uri.Host))
        {
            string host = uri.Host.Trim();
            return host.Length <= 64 ? host : host[..64];
        }

        return "OIDC";
    }
}
