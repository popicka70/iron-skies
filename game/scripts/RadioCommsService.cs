using System;
using Godot;
using System.Globalization;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

/// <summary>
/// Runtime Air Traffic Control (ATC) and tactical radio communications hub backed by
/// <see cref="RadioCommsCatalog"/> and <see cref="LocalizationService"/>.
/// Transmissions are formatted in <see cref="LocalizationService.EffectiveRadioLanguage"/>
/// and resolve optional voice-pack clips under <c>res://assets/audio/radio/{locale}/</c>
/// with deterministic fallback (<c>effective -&gt; fallback -&gt; en -&gt; subtitle-only</c>).
/// </summary>
public static class RadioCommsService
{
    private static readonly RadioCommsFeed Feed = new();

    public static event Action<RadioCommsEntry>? MessageReceived;

    public static RadioCommsFeed RecentMessages => Feed;

    public static RadioCommsEntry Emit(
        double simTimeSeconds,
        RadioMessageId messageId,
        params object?[] args)
    {
        return Emit(
            simTimeSeconds,
            messageId,
            RadioCommsCatalog.GetChannel(messageId),
            RadioCommsCatalog.GetDefaultSpeaker(messageId),
            args);
    }

    public static RadioCommsEntry Emit(
        double simTimeSeconds,
        RadioMessageId messageId,
        RadioChannel channel,
        RadioSpeakerRole speaker,
        params object?[] args)
    {
        LocalizationService.EnsureInitialized();
        string effectiveLocale = LocalizationService.EffectiveRadioLanguage;
        string text = RadioCommsCatalog.FormatMessage(
            LocalizationService.Catalog, effectiveLocale, messageId, args);
        string? voicePath = RadioCommsCatalog.ResolveVoiceClipPath(
            LocalizationService.Catalog,
            effectiveLocale,
            messageId,
            static relPath => Godot.FileAccess.FileExists($"res://{relPath}"));
        string? resVoicePath = voicePath is null ? null : $"res://{voicePath}";

        var entry = new RadioCommsEntry(
            SimTimeSeconds: simTimeSeconds,
            Channel: channel,
            Speaker: speaker,
            MessageId: messageId,
            FormattedText: text,
            LocaleCode: effectiveLocale,
            VoiceClipPath: resVoicePath);

        Feed.Push(in entry);
        MessageReceived?.Invoke(entry);
        return entry;
    }

    /// <summary>Weather report with wind (direction/m/s), visibility and cloud base. Returns the text.</summary>
    public static string EmitWeather(double simTimeSeconds, in WeatherSample near)
    {
        double direction = Math.Round(near.WindDirectionDeg / 10.0) * 10.0;
        string wind = string.Create(CultureInfo.InvariantCulture, $"{(direction < 5.0 ? 360.0 : direction):000}/{near.WindSpeedMs:0}");
        double visibilityKm = near.VisibilityKm ?? RegionalWeatherMap.DefaultClearVisibilityKm;
        CloudLayerSpec lowest = near.LowCloud.Coverage >= 0.2 ? near.LowCloud : near.MidCloud;
        string cloudBase = lowest.Coverage >= 0.2
            ? (Math.Round(lowest.BaseMslM / 50.0) * 50.0).ToString("0", CultureInfo.InvariantCulture)
            : ">6000";
        return Emit(
            simTimeSeconds, RadioMessageId.ApproachWeatherAdvisory, wind,
            visibilityKm.ToString(visibilityKm < 10.0 ? "0.#" : "0", CultureInfo.InvariantCulture), cloudBase).FormattedText;
    }

    public static string FormatPreview(RadioMessageId messageId, params object?[] args)
    {
        LocalizationService.EnsureInitialized();
        return RadioCommsCatalog.FormatMessage(
            LocalizationService.Catalog,
            LocalizationService.EffectiveRadioLanguage,
            messageId,
            args);
    }

    public static void ClearHistory() => Feed.Clear();
}
