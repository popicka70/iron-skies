using System;

namespace IronSkies.FlightModel.Combat;

/// <summary>Historical WW2 operating nationality of a playable/AI aircraft.</summary>
public enum AircraftNationality : byte
{
    Unknown = 0,
    Germany = 1,
    UnitedKingdom = 2,
    UnitedStates = 3,
    SovietUnion = 4,
}

/// <summary>
/// Canonical engine-free, zero-allocation mapping from aircraft ID to historical WW2
/// nationality and <see cref="AaaFaction"/> (Axis vs. Allied). Shared across Single Player
/// (<c>Main.LivingWorld</c>, <c>Main.WorldBuild</c>), Multiplayer (<c>NetworkServer</c>),
/// and AAA hostility checks so aircraft always keep their historical side.
/// </summary>
public static class AircraftFactionResolver
{
    /// <summary>Returns the historical WW2 nationality for <paramref name="aircraftId"/>.</summary>
    public static AircraftNationality ResolveNationality(string? aircraftId)
    {
        if (string.IsNullOrWhiteSpace(aircraftId))
        {
            return AircraftNationality.Unknown;
        }

        string id = aircraftId.Trim();
        if (id.Equals("ar234-b2", StringComparison.OrdinalIgnoreCase)
            || id.Equals("bf109-f2", StringComparison.OrdinalIgnoreCase)
            || id.Equals("bf109-g6", StringComparison.OrdinalIgnoreCase)
            || id.Equals("bf109-k4", StringComparison.OrdinalIgnoreCase)
            || id.Equals("bf110-g4", StringComparison.OrdinalIgnoreCase)
            || id.Equals("fw190-a8", StringComparison.OrdinalIgnoreCase)
            || id.Equals("fw190-d9", StringComparison.OrdinalIgnoreCase)
            || id.Equals("he111-h16", StringComparison.OrdinalIgnoreCase)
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
            || id.Equals("spitfire-mk2a", StringComparison.OrdinalIgnoreCase)
            || id.Equals("spitfire-mk9", StringComparison.OrdinalIgnoreCase)
            || id.Equals("spitfire-mk14", StringComparison.OrdinalIgnoreCase)
            || id.Equals("tempest-v", StringComparison.OrdinalIgnoreCase)
            || id.Equals("typhoon-1b", StringComparison.OrdinalIgnoreCase)
            || id.Equals("wellington-bx", StringComparison.OrdinalIgnoreCase))
        {
            return AircraftNationality.UnitedKingdom;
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

        return AircraftNationality.Unknown;
    }

    /// <summary>Returns true when <paramref name="aircraftId"/> is a historical Axis aircraft.</summary>
    public static bool IsAxisAircraft(string? aircraftId) =>
        ResolveNationality(aircraftId) == AircraftNationality.Germany;

    /// <summary>Resolves the historical WW2 <see cref="AaaFaction"/> for <paramref name="aircraftId"/>.</summary>
    public static AaaFaction ResolveAaaFaction(string? aircraftId) =>
        IsAxisAircraft(aircraftId) ? AaaFaction.Axis : AaaFaction.Allied;

    /// <summary>
    /// Returns true when <paramref name="shooterFaction"/> and <paramref name="targetFaction"/> are
    /// opposing combatants (neither side is <see cref="AaaFaction.Neutral"/> and factions differ).
    /// </summary>
    public static bool AreHostile(AaaFaction shooterFaction, AaaFaction targetFaction) =>
        shooterFaction != AaaFaction.Neutral
        && targetFaction != AaaFaction.Neutral
        && shooterFaction != targetFaction;
}
