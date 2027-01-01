using System;
using IronSkies.FlightModel.Combat;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// One historically available gunsight configuration for a WW1 fighter (Spec 0188).
/// Pure engine-free value type (zero allocations, no <c>float</c> or <c>System.Math</c>).
/// </summary>
public readonly record struct GunsightOption(
    string Id,
    string LocaleKey,
    int OpticalTubeStyle,
    bool ShowsOpticalTube,
    bool ShowsIronRing,
    bool ShowsIronBackup,
    bool ShowsIronMinimal)
{
    public bool UsesOpticalAperture => OpticalTubeStyle > 0;
}

/// <summary>
/// Engine-free registry of selectable WW1 collimators &amp; iron sights and optional
/// airframe weapon-node visibility (Spec 0188).
/// </summary>
public static class AircraftGunsightModel
{
    public const int TubeStyleNone = 0;
    public const int TubeStyleAldis = 1;
    public const int TubeStyleOigee = 2;
    public const int TubeStyleChretien = 3;

    private static readonly GunsightOption[] GermanScoutOptions =
    {
        new("kreiskorn", "gunsight.kreiskorn", TubeStyleNone, false, true, false, false),
        new("oigee-1x", "gunsight.oigee_1x", TubeStyleOigee, true, false, true, false),
        new("iron-post", "gunsight.iron_post", TubeStyleNone, false, false, false, true),
    };

    private static readonly GunsightOption[] NieuportOptions =
    {
        new("ring-bead", "gunsight.ring_bead", TubeStyleNone, false, true, false, false),
        new("chretien-1x", "gunsight.chretien_1x", TubeStyleChretien, true, false, true, false),
        new("iron-post", "gunsight.iron_post", TubeStyleNone, false, false, false, true),
    };

    private static readonly GunsightOption[] TriplaneOptions =
    {
        new("aldis-1x", "gunsight.aldis_mk2", TubeStyleAldis, true, false, true, false),
        new("ring-bead", "gunsight.ring_bead", TubeStyleNone, false, true, false, false),
        new("iron-post", "gunsight.iron_post", TubeStyleNone, false, false, false, true),
    };

    private static readonly GunsightOption[] CamelOptions =
    {
        new("aldis-1x", "gunsight.aldis_mk3", TubeStyleAldis, true, false, true, false),
        new("ring-bead", "gunsight.ring_bead", TubeStyleNone, false, true, false, false),
        new("iron-post", "gunsight.iron_post", TubeStyleNone, false, false, false, true),
    };

    /// <summary>Returns the selectable gunsights for <paramref name="aircraftId"/>, or empty for WW2 types.</summary>
    public static GunsightOption[] GetOptions(string? aircraftId) => aircraftId switch
    {
        "fokker-dr1" or "albatros-dva" => GermanScoutOptions,
        "nieuport-17" => NieuportOptions,
        "sopwith-triplane" => TriplaneOptions,
        "sopwith-camel" => CamelOptions,
        _ => Array.Empty<GunsightOption>(),
    };

    public static bool HasSelectableGunsight(string? aircraftId) => GetOptions(aircraftId).Length > 0;

    /// <summary>Resolves <paramref name="requestedId"/> to a valid option or the aircraft's historical default.</summary>
    public static bool TryResolve(string? aircraftId, string? requestedId, out GunsightOption resolved)
    {
        GunsightOption[] options = GetOptions(aircraftId);
        if (options.Length == 0)
        {
            resolved = default;
            return false;
        }

        string clean = SanitizeId(requestedId);
        if (!string.IsNullOrEmpty(clean))
        {
            for (int i = 0; i < options.Length; i++)
            {
                if (string.Equals(options[i].Id, clean, StringComparison.Ordinal))
                {
                    resolved = options[i];
                    return true;
                }
            }
        }

        resolved = options[0];
        return true;
    }

    public static string SanitizeId(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return "";
        }

        Span<char> buf = stackalloc char[24];
        int len = 0;
        ReadOnlySpan<char> src = raw.AsSpan().Trim();
        for (int i = 0; i < src.Length && len < buf.Length; i++)
        {
            char c = char.ToLowerInvariant(src[i]);
            if ((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-')
            {
                buf[len++] = c;
            }
            else if (c == '_' || c == ' ')
            {
                buf[len++] = '-';
            }
        }

        return len > 0 ? new string(buf[..len]) : "";
    }

    /// <summary>
    /// Resolves optional exterior gun-node visibility (e.g. Nieuport 17 optional fuselage Vickers
    /// and overwing Lewis on Foster rail) strictly from <paramref name="loadout"/> or loadout name.
    /// </summary>
    public static (bool ShowVickers, bool ShowLewis) ResolveOptionalGunVisibility(
        string? aircraftId,
        LoadoutDefinition? loadout,
        string? loadoutName = null)
    {
        if (!string.Equals(aircraftId, "nieuport-17", StringComparison.Ordinal))
        {
            return (true, false);
        }

        if (loadout is not null)
        {
            bool showVickers = !loadout.ReplaceFixedWeapons;
            bool showLewis = loadout.WeaponAdditions.Length > 0;
            return (showVickers, showLewis);
        }

        string name = (loadoutName ?? "").Trim();
        if (string.Equals(name, "lewis-overwing", StringComparison.OrdinalIgnoreCase))
        {
            return (false, true);
        }

        if (string.Equals(name, "vickers+lewis", StringComparison.OrdinalIgnoreCase))
        {
            return (true, true);
        }

        return (true, false);
    }
}
