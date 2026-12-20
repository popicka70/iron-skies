using System;
using Godot;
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
