using System;
using System.Collections.Generic;

namespace IronSkies.FlightModel.Control;

/// <summary>
/// Radio / ATC channel taxonomy for structured WW2 voice and subtitle transmissions.
/// </summary>
public enum RadioChannel
{
    Tower = 0,
    Approach = 1,
    GroundControl = 2,
    Flight = 3,
    Guard = 4,
}

/// <summary>
/// Speaker role taxonomy for structured WW2 ATC and tactical radio transmissions.
/// </summary>
public enum RadioSpeakerRole
{
    Tower = 0,
    Approach = 1,
    GroundController = 2,
    FlightLead = 3,
    Wingman = 4,
    BomberLead = 5,
    Pilot = 6,
}

/// <summary>
/// Language-neutral identifiers for all WW2 Air Traffic Control (ATC), GCI radar vectoring,
/// and tactical flight radio calls. Each entry maps 1-to-1 to a locale string key and an
/// optional future voice-pack asset path under <c>assets/audio/radio/{locale}/</c>.
/// </summary>
public enum RadioMessageId
{
    // Tower / Ground / ATC (8)
    TowerClearedTakeoff = 0,
    TowerHoldShort = 1,
    TowerLineUpAndWait = 2,
    TowerClearedToLand = 3,
    TowerGoAround = 4,
    TowerJoinPattern = 5,
    GroundTaxiRunway = 6,
    TowerAbortTakeoff = 7,

    // Approach / Weather (2)
    ApproachVectorToBase = 8,
    ApproachWeatherAdvisory = 9,

    // Pilot -> ATC (7)
    PilotRequestTakeoff = 10,
    PilotRequestLanding = 11,
    PilotRequestVectors = 12,
    PilotRogerWilco = 13,
    PilotGoingAround = 14,
    PilotMayday = 15,
    PilotBailingOut = 16,

    // GCI Radar Vectoring (2)
    GciBanditsBearing = 17,
    GciBombersInbound = 18,

    // Flight / Wingman Combat (12)
    FlightTallyHo = 19,
    FlightEngaging = 20,
    FlightBreakLeft = 21,
    FlightBreakRight = 22,
    FlightCheckSix = 23,
    FlightSplashOne = 24,
    FlightFormUp = 25,
    FlightCoverMe = 26,
    FlightRtb = 27,
    FlightBingoFuel = 28,
    FlightBombsAway = 29,
    FlightTargetDestroyed = 30,

    // Online Radar-Driven GCI (4 — Spec 0128 / ADR-0063)
    GciBanditVector = 31,
    GciBomberRaid = 32,
    GciRadarLost = 33,
    GciTaskAssigned = 34,

    // Online Player-Relative Action Guidance (4 — Spec 0147 / ADR-0063)
    GciActionVector = 35,
    GciStrikeVector = 36,
    GciSupplyVector = 37,
    GciPatrolVector = 38,
}

/// <summary>
/// Resolves the active radio / ATC language setting (<c>"auto"</c> follows the UI language;
/// any explicit BCP-47 tag or alias overrides the radio/ATC locale independently).
/// </summary>
public static class RadioCommsLanguageResolver
{
    public const string FollowUiToken = "auto";

    public static string NormalizeSetting(string? raw)
    {
        string normalized = LocalizationCatalog.NormalizeCode(raw);
        if (string.IsNullOrEmpty(normalized)
            || string.Equals(normalized, FollowUiToken, StringComparison.Ordinal)
            || string.Equals(normalized, "follow", StringComparison.Ordinal)
            || string.Equals(normalized, "ui", StringComparison.Ordinal))
        {
            return FollowUiToken;
        }

        return normalized;
    }

    public static string ResolveEffectiveLocale(
        LocalizationCatalog catalog,
        string? uiLocale,
        string? radioSetting)
    {
        ArgumentNullException.ThrowIfNull(catalog);
        string normalizedRadio = NormalizeSetting(radioSetting);
        if (string.Equals(normalizedRadio, FollowUiToken, StringComparison.Ordinal))
        {
            return catalog.ResolveAvailableCode(uiLocale);
        }

        return catalog.ResolveAvailableCode(normalizedRadio);
    }
}

/// <summary>
/// Engine-free catalog mapping structured <see cref="RadioMessageId"/> events to locale keys,
/// channels, speakers, argument counts, localized text formatting, and future voice-clip paths.
/// </summary>
public static class RadioCommsCatalog
{
    private const int MaxVoiceChainDepth = 16;

    private static readonly RadioMessageId[] AllIds = Enum.GetValues<RadioMessageId>();

    public static IReadOnlyList<RadioMessageId> AllMessageIds => AllIds;

    public static string LocaleKey(RadioChannel channel) => channel switch
    {
        RadioChannel.Tower => "radio.channel.tower",
        RadioChannel.Approach => "radio.channel.approach",
        RadioChannel.GroundControl => "radio.channel.gci",
        RadioChannel.Flight => "radio.channel.flight",
        RadioChannel.Guard => "radio.channel.guard",
        _ => "radio.channel.flight",
    };

    public static string LocaleKey(RadioSpeakerRole speaker) => speaker switch
    {
        RadioSpeakerRole.Tower => "radio.speaker.tower",
        RadioSpeakerRole.Approach => "radio.speaker.approach",
        RadioSpeakerRole.GroundController => "radio.speaker.gci",
        RadioSpeakerRole.FlightLead => "radio.speaker.flight_lead",
        RadioSpeakerRole.Wingman => "radio.speaker.wingman",
        RadioSpeakerRole.BomberLead => "radio.speaker.bomber_lead",
        RadioSpeakerRole.Pilot => "radio.speaker.pilot",
        _ => "radio.speaker.pilot",
    };

    public static string GetLocaleKey(RadioMessageId id) => id switch
    {
        RadioMessageId.TowerClearedTakeoff => "atc.tower.cleared_takeoff",
        RadioMessageId.TowerHoldShort => "atc.tower.hold_short",
        RadioMessageId.TowerLineUpAndWait => "atc.tower.line_up_wait",
        RadioMessageId.TowerClearedToLand => "atc.tower.cleared_land",
        RadioMessageId.TowerGoAround => "atc.tower.go_around",
        RadioMessageId.TowerJoinPattern => "atc.tower.join_pattern",
        RadioMessageId.GroundTaxiRunway => "atc.tower.taxi_runway",
        RadioMessageId.TowerAbortTakeoff => "atc.tower.abort_takeoff",
        RadioMessageId.ApproachVectorToBase => "atc.approach.vector_base",
        RadioMessageId.ApproachWeatherAdvisory => "atc.approach.weather_advisory",
        RadioMessageId.PilotRequestTakeoff => "atc.pilot.request_takeoff",
        RadioMessageId.PilotRequestLanding => "atc.pilot.request_landing",
        RadioMessageId.PilotRequestVectors => "atc.pilot.request_vectors",
        RadioMessageId.PilotRogerWilco => "atc.pilot.roger_wilco",
        RadioMessageId.PilotGoingAround => "atc.pilot.going_around",
        RadioMessageId.PilotMayday => "atc.pilot.mayday",
        RadioMessageId.PilotBailingOut => "atc.pilot.bailing_out",
        RadioMessageId.GciBanditsBearing => "radio.gci.bandits_bearing",
        RadioMessageId.GciBombersInbound => "radio.gci.bombers_inbound",
        RadioMessageId.GciBanditVector => "radio.gci.bandit_vector",
        RadioMessageId.GciBomberRaid => "radio.gci.bomber_raid",
        RadioMessageId.GciRadarLost => "radio.gci.radar_lost",
        RadioMessageId.GciTaskAssigned => "radio.gci.task_assigned",
        RadioMessageId.GciActionVector => "radio.gci.action_vector",
        RadioMessageId.GciStrikeVector => "radio.gci.strike_vector",
        RadioMessageId.GciSupplyVector => "radio.gci.supply_vector",
        RadioMessageId.GciPatrolVector => "radio.gci.patrol_vector",
        RadioMessageId.FlightTallyHo => "radio.flight.tally_ho",
        RadioMessageId.FlightEngaging => "radio.flight.engaging",
        RadioMessageId.FlightBreakLeft => "radio.flight.break_left",
        RadioMessageId.FlightBreakRight => "radio.flight.break_right",
        RadioMessageId.FlightCheckSix => "radio.flight.check_six",
        RadioMessageId.FlightSplashOne => "radio.flight.splash_one",
        RadioMessageId.FlightFormUp => "radio.flight.form_up",
        RadioMessageId.FlightCoverMe => "radio.flight.cover_me",
        RadioMessageId.FlightRtb => "radio.flight.rtb",
        RadioMessageId.FlightBingoFuel => "radio.flight.bingo_fuel",
        RadioMessageId.FlightBombsAway => "radio.flight.bombs_away",
        RadioMessageId.FlightTargetDestroyed => "radio.flight.target_destroyed",
        _ => "atc.pilot.roger_wilco",
    };

    public static RadioChannel GetChannel(RadioMessageId id) => id switch
    {
        RadioMessageId.TowerClearedTakeoff
            or RadioMessageId.TowerHoldShort
            or RadioMessageId.TowerLineUpAndWait
            or RadioMessageId.TowerClearedToLand
            or RadioMessageId.TowerGoAround
            or RadioMessageId.TowerJoinPattern
            or RadioMessageId.GroundTaxiRunway
            or RadioMessageId.TowerAbortTakeoff
            or RadioMessageId.PilotRequestTakeoff
            or RadioMessageId.PilotRequestLanding
            or RadioMessageId.PilotGoingAround => RadioChannel.Tower,

        RadioMessageId.ApproachVectorToBase
            or RadioMessageId.ApproachWeatherAdvisory
            or RadioMessageId.PilotRequestVectors => RadioChannel.Approach,

        RadioMessageId.GciBanditsBearing
            or RadioMessageId.GciBombersInbound
            or RadioMessageId.GciBanditVector
            or RadioMessageId.GciBomberRaid
            or RadioMessageId.GciRadarLost
            or RadioMessageId.GciTaskAssigned
            or RadioMessageId.GciActionVector
            or RadioMessageId.GciStrikeVector
            or RadioMessageId.GciSupplyVector
            or RadioMessageId.GciPatrolVector => RadioChannel.GroundControl,

        RadioMessageId.PilotMayday
            or RadioMessageId.PilotBailingOut => RadioChannel.Guard,

        _ => RadioChannel.Flight,
    };

    public static RadioSpeakerRole GetDefaultSpeaker(RadioMessageId id) => id switch
    {
        RadioMessageId.TowerClearedTakeoff
            or RadioMessageId.TowerHoldShort
            or RadioMessageId.TowerLineUpAndWait
            or RadioMessageId.TowerClearedToLand
            or RadioMessageId.TowerGoAround
            or RadioMessageId.TowerJoinPattern
            or RadioMessageId.GroundTaxiRunway
            or RadioMessageId.TowerAbortTakeoff => RadioSpeakerRole.Tower,

        RadioMessageId.ApproachVectorToBase
            or RadioMessageId.ApproachWeatherAdvisory => RadioSpeakerRole.Approach,

        RadioMessageId.GciBanditsBearing
            or RadioMessageId.GciBombersInbound
            or RadioMessageId.GciBanditVector
            or RadioMessageId.GciBomberRaid
            or RadioMessageId.GciRadarLost
            or RadioMessageId.GciTaskAssigned
            or RadioMessageId.GciActionVector
            or RadioMessageId.GciStrikeVector
            or RadioMessageId.GciSupplyVector
            or RadioMessageId.GciPatrolVector => RadioSpeakerRole.GroundController,

        RadioMessageId.PilotRequestTakeoff
            or RadioMessageId.PilotRequestLanding
            or RadioMessageId.PilotRequestVectors
            or RadioMessageId.PilotRogerWilco
            or RadioMessageId.PilotGoingAround
            or RadioMessageId.PilotMayday
            or RadioMessageId.PilotBailingOut => RadioSpeakerRole.Pilot,

        RadioMessageId.FlightBombsAway => RadioSpeakerRole.BomberLead,
        RadioMessageId.FlightFormUp or RadioMessageId.FlightRtb => RadioSpeakerRole.FlightLead,
        _ => RadioSpeakerRole.Wingman,
    };

    public static int GetExpectedArgCount(RadioMessageId id) => id switch
    {
        RadioMessageId.TowerClearedTakeoff => 3,    // {0} callsign, {1} runway, {2} wind
        RadioMessageId.TowerHoldShort => 2,         // {0} callsign, {1} runway
        RadioMessageId.TowerLineUpAndWait => 2,     // {0} callsign, {1} runway
        RadioMessageId.TowerClearedToLand => 3,     // {0} callsign, {1} runway, {2} wind
        RadioMessageId.TowerGoAround => 1,          // {0} callsign
        RadioMessageId.TowerJoinPattern => 2,       // {0} callsign, {1} runway
        RadioMessageId.GroundTaxiRunway => 2,       // {0} callsign, {1} runway
        RadioMessageId.TowerAbortTakeoff => 1,      // {0} callsign
        RadioMessageId.ApproachVectorToBase => 3,   // {0} callsign, {1} heading°, {2} distance km
        RadioMessageId.ApproachWeatherAdvisory => 3,// {0} wind, {1} visibility km, {2} cloud base m
        RadioMessageId.PilotRequestTakeoff => 2,    // {0} station, {1} callsign
        RadioMessageId.PilotRequestLanding => 2,    // {0} station, {1} callsign
        RadioMessageId.PilotRequestVectors => 2,    // {0} station, {1} callsign
        RadioMessageId.PilotRogerWilco => 1,        // {0} callsign
        RadioMessageId.PilotGoingAround => 1,       // {0} callsign
        RadioMessageId.PilotMayday => 2,            // {0} callsign, {1} grid/position
        RadioMessageId.PilotBailingOut => 1,        // {0} callsign
        RadioMessageId.GciBanditsBearing => 3,      // {0} count, {1} bearing°, {2} range km
        RadioMessageId.GciBombersInbound => 3,      // {0} count, {1} bearing°, {2} altitude m
        RadioMessageId.GciBanditVector => 6,        // {0} size, {1} bearing°, {2} range km, {3} angels, {4} heading, {5} sector
        RadioMessageId.GciBomberRaid => 6,          // {0} size, {1} bearing°, {2} range km, {3} angels, {4} heading, {5} sector
        RadioMessageId.GciRadarLost => 1,           // {0} sector
        RadioMessageId.GciTaskAssigned => 1,        // {0} sector
        RadioMessageId.GciActionVector => 6,        // {0} size, {1} bearing°, {2} range km, {3} angels, {4} heading, {5} sector
        RadioMessageId.GciStrikeVector => 3,        // {0} bearing°, {1} range km, {2} sector
        RadioMessageId.GciSupplyVector => 3,        // {0} bearing°, {1} range km, {2} sector
        RadioMessageId.GciPatrolVector => 3,        // {0} bearing°, {1} range km, {2} sector
        RadioMessageId.FlightTallyHo => 1,          // {0} clock/bearing
        RadioMessageId.FlightEngaging => 1,         // {0} callsign
        RadioMessageId.FlightBreakLeft => 1,        // {0} callsign
        RadioMessageId.FlightBreakRight => 1,       // {0} callsign
        RadioMessageId.FlightCheckSix => 1,         // {0} callsign
        RadioMessageId.FlightSplashOne => 1,        // {0} callsign
        RadioMessageId.FlightFormUp => 1,           // {0} callsign
        RadioMessageId.FlightCoverMe => 1,          // {0} callsign
        RadioMessageId.FlightRtb => 1,              // {0} callsign
        RadioMessageId.FlightBingoFuel => 1,        // {0} callsign
        RadioMessageId.FlightBombsAway => 1,        // {0} callsign
        RadioMessageId.FlightTargetDestroyed => 1,  // {0} callsign
        _ => 0,
    };

    public static string FormatMessage(
        LocalizationCatalog catalog,
        string? effectiveLocale,
        RadioMessageId id,
        params object?[] args)
    {
        ArgumentNullException.ThrowIfNull(catalog);
        return catalog.FormatForLocale(effectiveLocale, GetLocaleKey(id), args);
    }

    public static string VoiceClipRelativePath(string localeCode, RadioMessageId id)
    {
        string normalized = LocalizationCatalog.NormalizeOrDefault(localeCode);
        string slug = GetLocaleKey(id).Replace('.', '_');
        return $"assets/audio/radio/{normalized}/{slug}.ogg";
    }

    /// <summary>
    /// Walks <c>effectiveLocale -&gt; fallback_code -&gt; en</c> and returns the first existing
    /// relative voice-pack clip path, or <c>null</c> when no recorded audio exists (subtitle-only).
    /// </summary>
    public static string? ResolveVoiceClipPath(
        LocalizationCatalog catalog,
        string? effectiveLocale,
        RadioMessageId id,
        Func<string, bool> fileExists)
    {
        ArgumentNullException.ThrowIfNull(catalog);
        ArgumentNullException.ThrowIfNull(fileExists);

        string cursor = catalog.ResolveAvailableCode(effectiveLocale);
        var visited = new HashSet<string>(StringComparer.Ordinal);
        for (int depth = 0; depth < MaxVoiceChainDepth && visited.Add(cursor); depth++)
        {
            string candidate = VoiceClipRelativePath(cursor, id);
            if (fileExists(candidate))
            {
                return candidate;
            }

            if (catalog.TryGetExactLocale(cursor, out LocaleDescriptor? desc)
                && desc is not null
                && !string.IsNullOrEmpty(desc.FallbackCode))
            {
                cursor = catalog.ResolveAvailableCode(desc.FallbackCode);
            }
            else
            {
                break;
            }
        }

        if (!visited.Contains(LocalizationCatalog.CanonicalLocaleCode))
        {
            string fallback = VoiceClipRelativePath(LocalizationCatalog.CanonicalLocaleCode, id);
            if (fileExists(fallback))
            {
                return fallback;
            }
        }

        return null;
    }
}

/// <summary>Immutable snapshot of one formatted radio / ATC transmission.</summary>
public readonly record struct RadioCommsEntry(
    double SimTimeSeconds,
    RadioChannel Channel,
    RadioSpeakerRole Speaker,
    RadioMessageId MessageId,
    string FormattedText,
    string LocaleCode,
    string? VoiceClipPath);

/// <summary>
/// Fixed-capacity ring buffer storing recent radio / ATC transmissions with zero heap
/// allocations after construction.
/// </summary>
public sealed class RadioCommsFeed
{
    public const int DefaultCapacity = 32;

    private readonly RadioCommsEntry[] _buffer;
    private int _head;
    private int _count;

    public RadioCommsFeed(int capacity = DefaultCapacity)
    {
        if (capacity < 1)
        {
            throw new ArgumentOutOfRangeException(nameof(capacity), "Capacity must be at least 1.");
        }

        _buffer = new RadioCommsEntry[capacity];
    }

    public int Capacity => _buffer.Length;
    public int Count => _count;
    public long Sequence { get; private set; }

    public void Push(in RadioCommsEntry entry)
    {
        _buffer[_head] = entry;
        _head = (_head + 1) % _buffer.Length;
        if (_count < _buffer.Length)
        {
            _count++;
        }

        Sequence++;
    }

    /// <summary>
    /// Returns the entry at <paramref name="index"/> ordered oldest (<c>0</c>) to newest (<c>Count - 1</c>).
    /// </summary>
    public RadioCommsEntry GetAt(int index)
    {
        if ((uint)index >= (uint)_count)
        {
            throw new ArgumentOutOfRangeException(nameof(index));
        }

        int oldest = (_head - _count + _buffer.Length) % _buffer.Length;
        return _buffer[(oldest + index) % _buffer.Length];
    }

    public void Clear()
    {
        Array.Clear(_buffer, 0, _buffer.Length);
        _head = 0;
        _count = 0;
    }
}
