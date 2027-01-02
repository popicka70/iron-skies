using System;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Combat;

/// <summary>Historical aviation era of a playable/AI aircraft (ADR-0072).</summary>
public enum AircraftEra : byte
{
    Ww2 = 0,
    Ww1 = 1,
}

/// <summary>Historical operating nationality of a playable/AI aircraft.</summary>
public enum AircraftNationality : byte
{
    Unknown = 0,
    Germany = 1,
    UnitedKingdom = 2,
    UnitedStates = 3,
    SovietUnion = 4,
    France = 5,
    Japan = 6,
    Italy = 7,
}

/// <summary>
/// Canonical engine-free, zero-allocation mapping from aircraft ID to historical era,
/// nationality, and <see cref="AaaFaction"/> (Axis/Central Powers vs. Allied/Entente).
/// Shared across Single Player (<c>Main.LivingWorld</c>, <c>Main.WorldBuild</c>),
/// Multiplayer (<c>NetworkServer</c>), and AAA hostility checks so aircraft always keep
/// their historical side.
/// </summary>
public static class AircraftFactionResolver
{
    /// <summary>Armistice of Cassibile (8 September 1943) separating Regia Aeronautica Axis service from post-Armistice ICBAF co-belligerent operations.</summary>
    public static readonly MissionDate ItalianArmisticeDate = new(1943, 9, 8);

    /// <summary>Returns the historical era (<see cref="AircraftEra.Ww1"/> or <see cref="AircraftEra.Ww2"/>) for <paramref name="aircraftId"/>.</summary>
    public static AircraftEra ResolveEra(string? aircraftId)
    {
        if (string.IsNullOrWhiteSpace(aircraftId))
        {
            return AircraftEra.Ww2;
        }

        ReadOnlySpan<char> id = aircraftId.AsSpan().Trim();
        if (id.Equals("fokker-dr1", StringComparison.OrdinalIgnoreCase)
            || id.Equals("albatros-dva", StringComparison.OrdinalIgnoreCase)
            || id.Equals("nieuport-17", StringComparison.OrdinalIgnoreCase)
            || id.Equals("sopwith-triplane", StringComparison.OrdinalIgnoreCase)
            || id.Equals("sopwith-camel", StringComparison.OrdinalIgnoreCase))
        {
            return AircraftEra.Ww1;
        }

        return AircraftEra.Ww2;
    }

    /// <summary>Returns true when <paramref name="aircraftId"/> belongs to the WW1 (1914–1918) roster.</summary>
    public static bool IsWw1Aircraft(string? aircraftId) =>
        ResolveEra(aircraftId) == AircraftEra.Ww1;

    /// <summary>Parses an <c>era</c> string from <c>aircraft.json</c> (defaults to <see cref="AircraftEra.Ww2"/>).</summary>
    public static AircraftEra ParseEra(string? era)
    {
        if (string.IsNullOrWhiteSpace(era))
        {
            return AircraftEra.Ww2;
        }

        return era.Trim().ToLowerInvariant() switch
        {
            "ww2" => AircraftEra.Ww2,
            "ww1" => AircraftEra.Ww1,
            _ => throw new InvalidDataException($"Unknown aircraft era '{era}' (expected 'ww2' or 'ww1')."),
        };
    }

    /// <summary>Returns the historical nationality for <paramref name="aircraftId"/>.</summary>
    public static AircraftNationality ResolveNationality(string? aircraftId)
    {
        if (string.IsNullOrWhiteSpace(aircraftId))
        {
            return AircraftNationality.Unknown;
        }

        ReadOnlySpan<char> id = aircraftId.AsSpan().Trim();
        if (id.Equals("ar234-b2", StringComparison.OrdinalIgnoreCase)
            || id.Equals("albatros-dva", StringComparison.OrdinalIgnoreCase)
            || id.Equals("bf109-f2", StringComparison.OrdinalIgnoreCase)
            || id.Equals("bf109-g6", StringComparison.OrdinalIgnoreCase)
            || id.Equals("bf109-k4", StringComparison.OrdinalIgnoreCase)
            || id.Equals("bf110-g4", StringComparison.OrdinalIgnoreCase)
            || id.Equals("fokker-dr1", StringComparison.OrdinalIgnoreCase)
            || id.Equals("fw190-a8", StringComparison.OrdinalIgnoreCase)
            || id.Equals("fw190-d9", StringComparison.OrdinalIgnoreCase)
            || id.Equals("he111-h16", StringComparison.OrdinalIgnoreCase)
            || id.Equals("he177", StringComparison.OrdinalIgnoreCase)
            || id.Equals("ho229-v3", StringComparison.OrdinalIgnoreCase)
            || id.Equals("hs129", StringComparison.OrdinalIgnoreCase)
            || id.Equals("ju52-3m", StringComparison.OrdinalIgnoreCase)
            || id.Equals("ju87d", StringComparison.OrdinalIgnoreCase)
            || id.Equals("ju88-a4", StringComparison.OrdinalIgnoreCase)
            || id.Equals("me163-b1a", StringComparison.OrdinalIgnoreCase)
            || id.Equals("me262-a1a", StringComparison.OrdinalIgnoreCase))
        {
            return AircraftNationality.Germany;
        }

        if (id.Equals("halifax-b3", StringComparison.OrdinalIgnoreCase)
            || id.Equals("hurricane-mk2b", StringComparison.OrdinalIgnoreCase)
            || id.Equals("lancaster-b1", StringComparison.OrdinalIgnoreCase)
            || id.Equals("mosquito-fb6", StringComparison.OrdinalIgnoreCase)
            || id.Equals("sopwith-camel", StringComparison.OrdinalIgnoreCase)
            || id.Equals("sopwith-triplane", StringComparison.OrdinalIgnoreCase)
            || id.Equals("spitfire-mk2a", StringComparison.OrdinalIgnoreCase)
            || id.Equals("spitfire-mk9", StringComparison.OrdinalIgnoreCase)
            || id.Equals("spitfire-mk14", StringComparison.OrdinalIgnoreCase)
            || id.Equals("tempest-v", StringComparison.OrdinalIgnoreCase)
            || id.Equals("typhoon-1b", StringComparison.OrdinalIgnoreCase)
            || id.Equals("wellington-bx", StringComparison.OrdinalIgnoreCase))
        {
            return AircraftNationality.UnitedKingdom;
        }

        if (id.Equals("nieuport-17", StringComparison.OrdinalIgnoreCase))
        {
            return AircraftNationality.France;
        }

        if (id.Equals("a20g", StringComparison.OrdinalIgnoreCase)
            || id.Equals("b17g", StringComparison.OrdinalIgnoreCase)
            || id.Equals("b24j", StringComparison.OrdinalIgnoreCase)
            || id.Equals("b25j", StringComparison.OrdinalIgnoreCase)
            || id.Equals("b26b", StringComparison.OrdinalIgnoreCase)
            || id.Equals("c47", StringComparison.OrdinalIgnoreCase)
            || id.Equals("p38j", StringComparison.OrdinalIgnoreCase)
            || id.Equals("p39q", StringComparison.OrdinalIgnoreCase)
            || id.Equals("p47b", StringComparison.OrdinalIgnoreCase)
            || id.Equals("p47d-25", StringComparison.OrdinalIgnoreCase)
            || id.Equals("p51d-25", StringComparison.OrdinalIgnoreCase))
        {
            return AircraftNationality.UnitedStates;
        }

        if (id.Equals("i16", StringComparison.OrdinalIgnoreCase)
            || id.Equals("il2m3", StringComparison.OrdinalIgnoreCase)
            || id.Equals("il4", StringComparison.OrdinalIgnoreCase)
            || id.Equals("la5fn", StringComparison.OrdinalIgnoreCase)
            || id.Equals("la7", StringComparison.OrdinalIgnoreCase)
            || id.Equals("pe2", StringComparison.OrdinalIgnoreCase)
            || id.Equals("po2", StringComparison.OrdinalIgnoreCase)
            || id.Equals("tu2", StringComparison.OrdinalIgnoreCase)
            || id.Equals("yak1", StringComparison.OrdinalIgnoreCase)
            || id.Equals("yak3", StringComparison.OrdinalIgnoreCase)
            || id.Equals("yak9", StringComparison.OrdinalIgnoreCase))
        {
            return AircraftNationality.SovietUnion;
        }

        if (id.Equals("a6m2", StringComparison.OrdinalIgnoreCase)
            || id.Equals("a6m5", StringComparison.OrdinalIgnoreCase)
            || id.Equals("d3a1", StringComparison.OrdinalIgnoreCase)
            || id.Equals("g4m1", StringComparison.OrdinalIgnoreCase)
            || id.Equals("ki43", StringComparison.OrdinalIgnoreCase))
        {
            return AircraftNationality.Japan;
        }

        if (id.Equals("mc202", StringComparison.OrdinalIgnoreCase)
            || id.Equals("sm79", StringComparison.OrdinalIgnoreCase)
            || id.Equals("cr42", StringComparison.OrdinalIgnoreCase))
        {
            return AircraftNationality.Italy;
        }

        return AircraftNationality.Unknown;
    }

    /// <summary>Returns true when <paramref name="aircraftId"/> is a historical Axis (WW2) or Central Powers (WW1) aircraft.</summary>
    public static bool IsAxisAircraft(string? aircraftId)
    {
        AircraftNationality nat = ResolveNationality(aircraftId);
        return nat == AircraftNationality.Germany
            || nat == AircraftNationality.Japan
            || nat == AircraftNationality.Italy;
    }

    /// <summary>Resolves the historical <see cref="AaaFaction"/> for <paramref name="aircraftId"/>.</summary>
    public static AaaFaction ResolveAaaFaction(string? aircraftId) =>
        IsAxisAircraft(aircraftId) ? AaaFaction.Axis : AaaFaction.Allied;

    /// <summary>
    /// Resolves the <see cref="AaaFaction"/> for <paramref name="aircraftId"/> in an explicit
    /// mission context. Defaults to the aircraft's historical side (<see cref="ResolveAaaFaction"/>),
    /// and assigns <see cref="AaaFaction.Allied"/> to Italian aircraft when the mission explicitly
    /// models post-Armistice (<c>&gt;= 1943-09-08</c>) Italian Co-Belligerent Air Force (ICBAF)
    /// operations while preserving ADR-0073 §5's visual-only livery boundary.
    /// </summary>
    public static AaaFaction ResolveAaaFactionForMission(
        string? aircraftId,
        MissionDate missionDate,
        bool coBelligerentItalianAllied = false)
    {
        AircraftNationality nat = ResolveNationality(aircraftId);
        if (coBelligerentItalianAllied
            && nat == AircraftNationality.Italy
            && missionDate >= ItalianArmisticeDate)
        {
            return AaaFaction.Allied;
        }

        return nat == AircraftNationality.Germany
            || nat == AircraftNationality.Japan
            || nat == AircraftNationality.Italy
            ? AaaFaction.Axis
            : AaaFaction.Allied;
    }

    /// <summary>
    /// Returns true when <paramref name="shooterFaction"/> and <paramref name="targetFaction"/> are
    /// opposing combatants (neither side is <see cref="AaaFaction.Neutral"/> and factions differ).
    /// </summary>
    public static bool AreHostile(AaaFaction shooterFaction, AaaFaction targetFaction) =>
        shooterFaction != AaaFaction.Neutral
        && targetFaction != AaaFaction.Neutral
        && shooterFaction != targetFaction;
}
