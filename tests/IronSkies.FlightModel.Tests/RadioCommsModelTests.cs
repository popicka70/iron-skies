using System.Text.RegularExpressions;
using IronSkies.FlightModel.Control;

namespace IronSkies.FlightModel.Tests;

public sealed class RadioCommsModelTests
{
    private static readonly string[] AllLocaleCodes =
    {
        "en",
        "be", "bg", "cs", "da", "de", "el", "es", "et", "fi", "fr",
        "hr", "hu", "is", "it", "lt", "lv", "nb", "nl", "pl", "pt",
        "ro", "ru", "sk", "sl", "sq", "sr", "sv", "uk",
    };

    private static string BuiltInLocaleDir =>
        Path.Combine(AppContext.BaseDirectory, "locale");

    [Fact]
    public void EveryRadioMessageIdMapsToValidKeyAndExpectedPlaceholderCountAcrossAll29Locales()
    {
        LocalizationCatalog catalog = LocalizationCatalog.LoadFromSources(
            new[] { LocalizationSource.FromDirectory(BuiltInLocaleDir) });

        Assert.False(catalog.HasErrors);
        Assert.Equal(AllLocaleCodes.Length, catalog.Count);

        foreach (string code in AllLocaleCodes)
        {
            Assert.True(catalog.TryGetExactLocale(code, out LocaleDescriptor? locale), $"Missing '{code}'");
            Assert.NotNull(locale);

            foreach (RadioChannel ch in Enum.GetValues<RadioChannel>())
            {
                string chKey = RadioCommsCatalog.LocaleKey(ch);
                Assert.True(locale!.Strings.ContainsKey(chKey), $"'{code}' missing channel key '{chKey}'");
            }

            foreach (RadioSpeakerRole sp in Enum.GetValues<RadioSpeakerRole>())
            {
                string spKey = RadioCommsCatalog.LocaleKey(sp);
                Assert.True(locale!.Strings.ContainsKey(spKey), $"'{code}' missing speaker key '{spKey}'");
            }

            foreach (RadioMessageId id in RadioCommsCatalog.AllMessageIds)
            {
                string key = RadioCommsCatalog.GetLocaleKey(id);
                Assert.True(locale!.Strings.TryGetValue(key, out string? template), $"'{code}' missing '{key}'");
                Assert.False(string.IsNullOrWhiteSpace(template), $"'{code}' has blank '{key}'");

                int expectedArgs = RadioCommsCatalog.GetExpectedArgCount(id);
                HashSet<int> indices = ExtractPlaceholders(template!);
                Assert.True(
                    indices.Count == expectedArgs && indices.All(i => i >= 0 && i < expectedArgs),
                    $"'{code}' key '{key}' placeholder mismatch: expected 0..{expectedArgs - 1}, got {{{string.Join(",", indices.OrderBy(i => i))}}}");
            }
        }
    }

    [Fact]
    public void FormatMessageRendersLocalizedAtcAndFlightCallsAcrossRepresentativeFamilies()
    {
        LocalizationCatalog catalog = LocalizationCatalog.LoadFromSources(
            new[] { LocalizationSource.FromDirectory(BuiltInLocaleDir) });

        string[] sampleCodes = { "en", "de", "fr", "pl", "cs", "sk", "hu", "it", "ru", "fi", "el", "uk", "sr" };
        foreach (string code in sampleCodes)
        {
            string clearance = RadioCommsCatalog.FormatMessage(
                catalog, code, RadioMessageId.TowerClearedTakeoff, "Spitfire 1", "09", "270/8");
            Assert.Contains("Spitfire 1", clearance);
            Assert.Contains("09", clearance);
            Assert.Contains("270/8", clearance);
            Assert.DoesNotContain("{0}", clearance);

            string checkSix = RadioCommsCatalog.FormatMessage(
                catalog, code, RadioMessageId.FlightCheckSix, "Red 2");
            Assert.Contains("Red 2", checkSix);

            if (code != "en")
            {
                string enClearance = RadioCommsCatalog.FormatMessage(
                    catalog, "en", RadioMessageId.TowerClearedTakeoff, "Spitfire 1", "09", "270/8");
                Assert.NotEqual(enClearance, clearance);
            }
        }
    }

    [Fact]
    public void RadioLanguageResolverFollowsUiWhenAutoAndRespectsExplicitOverrideAndAliases()
    {
        LocalizationCatalog catalog = LocalizationCatalog.LoadFromSources(
            new[] { LocalizationSource.FromDirectory(BuiltInLocaleDir) });

        Assert.Equal("auto", RadioCommsLanguageResolver.NormalizeSetting(null));
        Assert.Equal("auto", RadioCommsLanguageResolver.NormalizeSetting(""));
        Assert.Equal("auto", RadioCommsLanguageResolver.NormalizeSetting("AUTO"));
        Assert.Equal("auto", RadioCommsLanguageResolver.NormalizeSetting("follow"));
        Assert.Equal("auto", RadioCommsLanguageResolver.NormalizeSetting("ui"));

        Assert.Equal("sk", RadioCommsLanguageResolver.ResolveEffectiveLocale(catalog, "sk", "auto"));
        Assert.Equal("ru", RadioCommsLanguageResolver.ResolveEffectiveLocale(catalog, "ru", null));
        Assert.Equal("de", RadioCommsLanguageResolver.ResolveEffectiveLocale(catalog, "sk", "de"));
        Assert.Equal("nb", RadioCommsLanguageResolver.ResolveEffectiveLocale(catalog, "en", "no-NO"));
        Assert.Equal("cs", RadioCommsLanguageResolver.ResolveEffectiveLocale(catalog, "fr", "cz"));
        Assert.Equal("en", RadioCommsLanguageResolver.ResolveEffectiveLocale(catalog, "en", "xx-invalid"));
    }

    [Fact]
    public void VoiceClipPathResolutionWalksFallbackChainDeterministically()
    {
        const string skJson = """
        {
          "code": "sk",
          "native_name": "Slovenčina",
          "fallback_code": "cs",
          "strings": { "atc.tower.cleared_takeoff": "{0}, vzlet povolený, dráha {1}, vietor {2}." }
        }
        """;
        const string csJson = """
        {
          "code": "cs",
          "native_name": "Čeština",
          "fallback_code": "en",
          "strings": { "atc.tower.cleared_takeoff": "{0}, vzlet povolen, dráha {1}, vítr {2}." }
        }
        """;
        LocalizationCatalog catalog = LocalizationCatalog.LoadFromSources(new[]
        {
            LocalizationSource.FromJson(skJson, "sk.json"),
            LocalizationSource.FromJson(csJson, "cs.json"),
        });

        string skPath = RadioCommsCatalog.VoiceClipRelativePath("sk", RadioMessageId.TowerClearedTakeoff);
        string csPath = RadioCommsCatalog.VoiceClipRelativePath("cs", RadioMessageId.TowerClearedTakeoff);
        string enPath = RadioCommsCatalog.VoiceClipRelativePath("en", RadioMessageId.TowerClearedTakeoff);

        Assert.Equal(skPath, RadioCommsCatalog.ResolveVoiceClipPath(catalog, "sk", RadioMessageId.TowerClearedTakeoff, p => p == skPath));
        Assert.Equal(csPath, RadioCommsCatalog.ResolveVoiceClipPath(catalog, "sk", RadioMessageId.TowerClearedTakeoff, p => p == csPath));
        Assert.Equal(enPath, RadioCommsCatalog.ResolveVoiceClipPath(catalog, "sk", RadioMessageId.TowerClearedTakeoff, p => p == enPath));
        Assert.Null(RadioCommsCatalog.ResolveVoiceClipPath(catalog, "sk", RadioMessageId.TowerClearedTakeoff, _ => false));
    }

    [Fact]
    public void RadioCommsFeedRingBufferWrapsOldestToNewestWithMonotonicSequence()
    {
        var feed = new RadioCommsFeed(capacity: 3);
        Assert.Equal(0, feed.Count);
        Assert.Equal(0, feed.Sequence);

        for (int i = 1; i <= 5; i++)
        {
            var entry = new RadioCommsEntry(
                SimTimeSeconds: i,
                Channel: RadioChannel.Tower,
                Speaker: RadioSpeakerRole.Tower,
                MessageId: RadioMessageId.TowerClearedTakeoff,
                FormattedText: $"msg-{i}",
                LocaleCode: "en",
                VoiceClipPath: null);
            feed.Push(in entry);
        }

        Assert.Equal(3, feed.Count);
        Assert.Equal(5, feed.Sequence);
        Assert.Equal("msg-3", feed.GetAt(0).FormattedText);
        Assert.Equal("msg-4", feed.GetAt(1).FormattedText);
        Assert.Equal("msg-5", feed.GetAt(2).FormattedText);

        feed.Clear();
        Assert.Equal(0, feed.Count);
        Assert.Equal(5, feed.Sequence);
    }

    [Fact]
    public void OnlineGciRadioMessageIdsMapToGroundControlAndFormatAcrossAllLocales()
    {
        LocalizationCatalog catalog = LocalizationCatalog.LoadFromSources(
            new[] { LocalizationSource.FromDirectory(BuiltInLocaleDir) });

        RadioMessageId[] gciIds =
        {
            RadioMessageId.GciBanditVector,
            RadioMessageId.GciBomberRaid,
            RadioMessageId.GciRadarLost,
            RadioMessageId.GciTaskAssigned,
            RadioMessageId.GciActionVector,
            RadioMessageId.GciStrikeVector,
            RadioMessageId.GciSupplyVector,
            RadioMessageId.GciPatrolVector,
        };

        foreach (RadioMessageId id in gciIds)
        {
            Assert.Equal(RadioChannel.GroundControl, RadioCommsCatalog.GetChannel(id));
            Assert.Equal(RadioSpeakerRole.GroundController, RadioCommsCatalog.GetDefaultSpeaker(id));
            Assert.StartsWith("radio.gci.", RadioCommsCatalog.GetLocaleKey(id), StringComparison.Ordinal);
        }

        Assert.Equal(6, RadioCommsCatalog.GetExpectedArgCount(RadioMessageId.GciBanditVector));
        Assert.Equal(6, RadioCommsCatalog.GetExpectedArgCount(RadioMessageId.GciBomberRaid));
        Assert.Equal(1, RadioCommsCatalog.GetExpectedArgCount(RadioMessageId.GciRadarLost));
        Assert.Equal(1, RadioCommsCatalog.GetExpectedArgCount(RadioMessageId.GciTaskAssigned));
        Assert.Equal(6, RadioCommsCatalog.GetExpectedArgCount(RadioMessageId.GciActionVector));
        Assert.Equal(3, RadioCommsCatalog.GetExpectedArgCount(RadioMessageId.GciStrikeVector));
        Assert.Equal(3, RadioCommsCatalog.GetExpectedArgCount(RadioMessageId.GciSupplyVector));
        Assert.Equal(3, RadioCommsCatalog.GetExpectedArgCount(RadioMessageId.GciPatrolVector));

        string enVector = RadioCommsCatalog.FormatMessage(
            catalog, "en", RadioMessageId.GciBanditVector, "Flight (3)", "270", "45", "12", "east", "Caen");
        Assert.Contains("270", enVector);
        Assert.Contains("45", enVector);
        Assert.Contains("12", enVector);
        Assert.Contains("Caen", enVector);
        Assert.DoesNotContain("{0}", enVector);

        string[] sampleCodes = { "de", "fr", "pl", "cs", "ru", "el", "hu", "fi", "uk", "sr" };
        foreach (string code in sampleCodes)
        {
            string vec = RadioCommsCatalog.FormatMessage(
                catalog, code, RadioMessageId.GciBanditVector, "Flight (3)", "270", "45", "12", "east", "Caen");
            string raid = RadioCommsCatalog.FormatMessage(
                catalog, code, RadioMessageId.GciBomberRaid, "Large formation (6)", "090", "60", "18", "west", "Cherbourg");
            string lost = RadioCommsCatalog.FormatMessage(
                catalog, code, RadioMessageId.GciRadarLost, "Caen");
            string task = RadioCommsCatalog.FormatMessage(
                catalog, code, RadioMessageId.GciTaskAssigned, "Caen");
            string action = RadioCommsCatalog.FormatMessage(
                catalog, code, RadioMessageId.GciActionVector, "Flight (2)", "085", "18", "10", "west", "Caen");
            string strike = RadioCommsCatalog.FormatMessage(
                catalog, code, RadioMessageId.GciStrikeVector, "115", "42", "Ruhr");
            string supply = RadioCommsCatalog.FormatMessage(
                catalog, code, RadioMessageId.GciSupplyVector, "275", "30", "Manston");
            string patrol = RadioCommsCatalog.FormatMessage(
                catalog, code, RadioMessageId.GciPatrolVector, "045", "22", "Bayeux");

            Assert.NotEqual(enVector, vec);
            Assert.Contains("270", vec);
            Assert.Contains("090", raid);
            Assert.Contains("Caen", lost);
            Assert.Contains("Caen", task);
            Assert.Contains("085", action);
            Assert.Contains("Ruhr", strike);
            Assert.Contains("Manston", supply);
            Assert.Contains("Bayeux", patrol);
            Assert.DoesNotContain("{0}", vec);
            Assert.DoesNotContain("{5}", raid);
            Assert.DoesNotContain("{0}", action);
            Assert.DoesNotContain("{2}", strike);
            Assert.DoesNotContain("{2}", supply);
            Assert.DoesNotContain("{2}", patrol);
        }
    }

    private static HashSet<int> ExtractPlaceholders(string template)
    {
        var indices = new HashSet<int>();
        string cleaned = template.Replace("{{", string.Empty).Replace("}}", string.Empty);
        foreach (Match match in Regex.Matches(cleaned, @"\{(\d+)\}"))
        {
            indices.Add(int.Parse(match.Groups[1].Value, System.Globalization.CultureInfo.InvariantCulture));
        }

        return indices;
    }
}
