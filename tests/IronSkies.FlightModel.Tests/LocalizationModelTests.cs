using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using IronSkies.FlightModel.Control;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class LocalizationModelTests
{
    private static readonly string[] BuiltInLocaleCodes =
    {
        "en",
        "be", "bg", "cs", "da", "de", "el", "es", "et", "fi", "fr",
        "hr", "hu", "is", "it", "lt", "lv", "nb", "nl", "pl", "pt",
        "ro", "ru", "sk", "sl", "sq", "sr", "sv", "uk",
    };

    private static string BuiltInLocaleDir =>
        Path.Combine(AppContext.BaseDirectory, "locale");

    private static string CanonicalEnglishPath =>
        Path.Combine(BuiltInLocaleDir, "en.json");

    [Fact]
    public void CanonicalEnglishLocaleFileParsesCleanlyWithAllDomainsCovered()
    {
        Assert.True(File.Exists(CanonicalEnglishPath), $"Missing {CanonicalEnglishPath}");

        LocalizationCatalog catalog = LocalizationCatalog.LoadFromSources(
            new[] { LocalizationSource.FromFile(CanonicalEnglishPath) });

        Assert.False(catalog.HasErrors);
        Assert.Empty(catalog.Diagnostics);
        Assert.Equal("en", catalog.ActiveLanguage);
        Assert.True(catalog.TryGetExactLocale("en", out LocaleDescriptor? english));
        Assert.NotNull(english);
        Assert.Equal("English", english!.NativeName);
        Assert.Equal("English (en)", english.DisplayLabel);

        string[] requiredKeys =
        {
            // Main menu
            "menu.title", "menu.subtitle", "menu.section_single_player", "menu.section_online",
            "menu.single_player", "menu.missions", "menu.duel", "menu.online",
            "menu.aircraft_gallery", "menu.join_server", "menu.settings", "menu.quit", "menu.back",
            // Online dialog
            "online.title", "online.subtitle", "online.direct_connect",
            // Single mission & single player
            "single.title", "single.fly", "single.countries", "single.locations",
            "missions.title", "missions.strike_start", "missions.hunt_start", "missions.bombers_start",
            // Multiplayer dialogs
            "mp.joining_title", "mp.starting_server", "mp.connecting_to", "mp.no_answer",
            // Settings & language
            "settings.title", "settings.pause_title", "settings.language", "settings.theatre",
            "settings.accessibility_section", "settings.color_vision_mode", "settings.ui_text_scale",
            "settings.hud_high_contrast", "settings.visual_captions",
            // Pause menu
            "pause.title_single", "pause.title_multiplayer", "pause.continue",
            "pause.restart_mission", "pause.leave_server", "pause.confirm_heading",
            "pause.yes", "pause.no",
            // HUD labels & alert captions
            "hud.key_legend_sp", "hud.banner.mission_complete", "hud.banner.takeoff_prompt",
            "hud.alert.flameout", "hud.alert.overheat",
            "caption.fire", "caption.stall", "caption.engine_overheat", "caption.flaps",
            // Accessibility mode labels
            "accessibility.color_vision.default",
            "accessibility.color_vision.deuteranopia",
            "accessibility.color_vision.protanopia",
            "accessibility.color_vision.tritanopia",
        };

        foreach (string key in requiredKeys)
        {
            Assert.True(catalog.ContainsKey(key), $"Canonical en.json missing key '{key}'");
            string value = catalog.Translate(key);
            Assert.False(string.IsNullOrWhiteSpace(value), $"Canonical en.json has blank value for '{key}'");
            Assert.NotEqual(key, value);
        }
    }

    [Fact]
    public void FallbackChainResolvesRequestedThenFallbackThenEnglishThenKeyLiteral()
    {
        const string frJson = """
        {
          "code": "fr",
          "native_name": "Français",
          "fallback_code": "en",
          "strings": {
            "menu.settings": "Paramètres",
            "menu.back": "Retour"
          }
        }
        """;

        const string frCaJson = """
        {
          "code": "fr-CA",
          "native_name": "Français (Canada)",
          "fallback_code": "fr",
          "strings": {
            "menu.back": "Précédent"
          }
        }
        """;

        LocalizationCatalog catalog = LocalizationCatalog.LoadFromSources(new[]
        {
            LocalizationSource.FromFile(CanonicalEnglishPath),
            LocalizationSource.FromJson(frJson, "test:fr.json"),
            LocalizationSource.FromJson(frCaJson, "test:fr-CA.json"),
        });

        Assert.False(catalog.HasErrors);
        Assert.Equal(3, catalog.Count);
        Assert.Equal("en", catalog.Locales[0].Code);

        // Requesting fr-ca: uses fr-ca override, inherits fr for menu.settings, inherits en for menu.quit
        Assert.True(catalog.SetLanguage("fr_CA"));
        Assert.Equal("fr-ca", catalog.ActiveLanguage);
        Assert.Equal("Précédent", catalog.Translate("menu.back"));
        Assert.Equal("Paramètres", catalog.Translate("menu.settings"));
        Assert.Equal("Quit", catalog.Translate("menu.quit"));
        Assert.Equal("unknown.missing.key", catalog.Translate("unknown.missing.key"));

        // Requesting fr: uses fr, falls back to en, falls back to key literal
        Assert.True(catalog.SetLanguage("FR"));
        Assert.Equal("fr", catalog.ActiveLanguage);
        Assert.Equal("Paramètres", catalog.Translate("menu.settings"));
        Assert.Equal("Retour", catalog.Translate("menu.back"));
        Assert.Equal("Quit", catalog.Translate("menu.quit"));
        Assert.Equal("missing.id", catalog.Translate("missing.id"));

        // Unknown regional subtag falls back to primary subtag ("fr-BE" -> "fr")
        Assert.False(catalog.SetLanguage("fr-BE"));
        Assert.Equal("fr", catalog.ActiveLanguage);

        // Unknown language falls back cleanly to "en"
        Assert.True(catalog.SetLanguage("xx-unknown"));
        Assert.Equal("en", catalog.ActiveLanguage);
        Assert.Equal("Settings", catalog.Translate("menu.settings"));
    }

    [Fact]
    public void CyclicFallbackAndMalformedJsonAreHandledDeterministicallyWithoutThrowing()
    {
        const string badJson = "{ not valid json";
        const string cycleA = """
        {
          "code": "aa",
          "native_name": "Alpha",
          "fallback_code": "bb",
          "strings": { "key.a": "ValA" }
        }
        """;
        const string cycleB = """
        {
          "code": "bb",
          "native_name": "Beta",
          "fallback_code": "aa",
          "strings": { "key.b": "ValB" }
        }
        """;

        LocalizationCatalog catalog = LocalizationCatalog.LoadFromSources(new[]
        {
            LocalizationSource.FromFile(CanonicalEnglishPath),
            LocalizationSource.FromJson(badJson, "broken.json"),
            LocalizationSource.FromJson(cycleA, "aa.json"),
            LocalizationSource.FromJson(cycleB, "bb.json"),
        });

        Assert.True(catalog.HasErrors);
        Assert.Contains(catalog.Diagnostics, d => d.Source == "broken.json");

        catalog.SetLanguage("aa");
        Assert.Equal("ValA", catalog.Translate("key.a"));
        Assert.Equal("ValB", catalog.Translate("key.b"));
        Assert.Equal("Settings", catalog.Translate("menu.settings"));
        Assert.Equal("no.such.key", catalog.Translate("no.such.key"));
    }

    [Fact]
    public void OverrideSourcesPatchExistingLocaleStringsWithoutDroppingBaseKeys()
    {
        const string overrideEn = """
        {
          "code": "en",
          "strings": {
            "menu.settings": "Preferences"
          }
        }
        """;

        LocalizationCatalog catalog = LocalizationCatalog.LoadFromSources(new[]
        {
            LocalizationSource.FromFile(CanonicalEnglishPath),
            LocalizationSource.FromJson(overrideEn, "user://locale/en.json", allowOverride: true),
        });

        Assert.Equal("Preferences", catalog.Translate("menu.settings"));
        Assert.Equal("Quit", catalog.Translate("menu.quit"));
    }

    [Fact]
    public void SafeFormattingNeverThrowsOnMissingExtraMalformedOrUnknownKeys()
    {
        const string customJson = """
        {
          "code": "en",
          "native_name": "English",
          "strings": {
            "fmt.one": "{0} server(s) found",
            "fmt.two": "{0} ({1} starts)",
            "fmt.missing_arg": "Host {0} port {1} region {2}",
            "fmt.malformed": "Value {abc} and {unclosed and } and {{escaped}} {0}",
            "fmt.plain": "Plain text"
          }
        }
        """;

        LocalizationCatalog catalog = LocalizationCatalog.LoadFromSources(new[]
        {
            LocalizationSource.FromJson(customJson, "custom.json"),
        });

        Assert.Equal("3 server(s) found", catalog.Format("fmt.one", 3));
        Assert.Equal("France (42 starts)", catalog.Format("fmt.two", "France", 42));
        Assert.Equal("Host alpha port {1} region {2}", catalog.Format("fmt.missing_arg", "alpha"));
        Assert.Equal("Plain text", catalog.Format("fmt.plain", "ignored", 99));
        Assert.Equal("Value {abc} and {unclosed and } and {escaped} 12.5",
            catalog.Format("fmt.malformed", 12.5));
        Assert.Equal("unknown.fmt.key", catalog.Format("unknown.fmt.key", "arg0"));
        Assert.Equal("unknown.fmt.key", catalog.Format("unknown.fmt.key", "arg0", "arg1"));
    }

    [Fact]
    public void LoadingAndLookupAreDeterministicAcrossRepeatedRuns()
    {
        LocalizationSource[] sources =
        {
            LocalizationSource.FromFile(CanonicalEnglishPath),
            LocalizationSource.FromJson(
                """{"code":"de","native_name":"Deutsch","fallback_code":"en","strings":{"menu.settings":"Einstellungen"}}""",
                "de.json"),
        };

        LocalizationCatalog c1 = LocalizationCatalog.LoadFromSources(sources);
        LocalizationCatalog c2 = LocalizationCatalog.LoadFromSources(sources);

        Assert.Equal(c1.Count, c2.Count);
        for (int i = 0; i < c1.Count; i++)
        {
            Assert.Equal(c1.Locales[i].Code, c2.Locales[i].Code);
            Assert.Equal(c1.Locales[i].NativeName, c2.Locales[i].NativeName);
        }

        c1.SetLanguage("de");
        c2.SetLanguage("de");
        Assert.Equal(c1.Translate("menu.settings"), c2.Translate("menu.settings"));
        Assert.Equal(c1.Translate("menu.quit"), c2.Translate("menu.quit"));
    }

    [Fact]
    public void SteadyCachedTranslateLookupAllocatesZeroBytes()
    {
        const string frJson = """
        {
          "code": "fr",
          "native_name": "Français",
          "fallback_code": "en",
          "strings": {
            "menu.settings": "Paramètres"
          }
        }
        """;

        LocalizationCatalog catalog = LocalizationCatalog.LoadFromSources(new[]
        {
            LocalizationSource.FromFile(CanonicalEnglishPath),
            LocalizationSource.FromJson(frJson, "fr.json"),
        });

        catalog.SetLanguage("fr");

        // Warm up JIT before probing allocations.
        for (int i = 0; i < 100; i++)
        {
            _ = catalog.Translate("menu.settings");
            _ = catalog.Translate("menu.quit");
            _ = catalog.Translate("nonexistent.key");
            _ = catalog.Format("menu.quit", "ignored");
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 500; i++)
            {
                _ = catalog.Translate("menu.settings");
                _ = catalog.Translate("menu.quit");
                _ = catalog.Translate("nonexistent.key");
                _ = catalog.Format("menu.quit", "ignored");
            }
        });

        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void BuiltInEuropeanLocalesParseCleanlyWithoutDuplicateKeysOrEmptyMetadata()
    {
        Assert.True(Directory.Exists(BuiltInLocaleDir), $"Missing {BuiltInLocaleDir}");

        foreach (string code in BuiltInLocaleCodes)
        {
            string path = Path.Combine(BuiltInLocaleDir, $"{code}.json");
            Assert.True(File.Exists(path), $"Missing built-in locale file {path}");

            string json = File.ReadAllText(path, Encoding.UTF8);
            Assert.True(
                LocalizationCatalog.TryParseLocaleJson(json, path, out LocaleDescriptor? descriptor, out LocalizationDiagnostic? error),
                $"Locale {code}.json failed to parse: {error?.Message}");
            Assert.NotNull(descriptor);
            Assert.Null(error);
            Assert.Equal(code, descriptor!.Code);
            Assert.False(string.IsNullOrWhiteSpace(descriptor.NativeName), $"{code}.json has empty native_name");
            Assert.NotEqual(code, descriptor.NativeName);

            using JsonDocument doc = JsonDocument.Parse(json);
            JsonElement root = doc.RootElement;
            Assert.Equal(JsonValueKind.Object, root.ValueKind);

            var rootProps = new HashSet<string>(StringComparer.Ordinal);
            foreach (JsonProperty prop in root.EnumerateObject())
            {
                Assert.True(rootProps.Add(prop.Name), $"Duplicate top-level key '{prop.Name}' in {code}.json");
            }

            Assert.True(root.TryGetProperty("native_name", out JsonElement nativeNameEl));
            Assert.False(string.IsNullOrWhiteSpace(nativeNameEl.GetString()), $"{code}.json missing non-empty native_name");

            Assert.True(root.TryGetProperty("strings", out JsonElement stringsEl));
            Assert.Equal(JsonValueKind.Object, stringsEl.ValueKind);

            var seenKeys = new HashSet<string>(StringComparer.Ordinal);
            foreach (JsonProperty entry in stringsEl.EnumerateObject())
            {
                Assert.True(seenKeys.Add(entry.Name), $"Duplicate string key '{entry.Name}' in {code}.json");
                Assert.Equal(JsonValueKind.String, entry.Value.ValueKind);
                Assert.False(
                    string.IsNullOrWhiteSpace(entry.Value.GetString()),
                    $"Blank value for key '{entry.Name}' in {code}.json");
            }
        }
    }

    [Fact]
    public void BuiltInEuropeanLocalesHaveFullKeyAndPlaceholderParityWithEnglish()
    {
        LocalizationCatalog catalog = LocalizationCatalog.LoadFromSources(
            new[] { LocalizationSource.FromDirectory(BuiltInLocaleDir) });

        Assert.False(catalog.HasErrors);
        Assert.Empty(catalog.Diagnostics);

        Assert.True(catalog.TryGetExactLocale("en", out LocaleDescriptor? english));
        Assert.NotNull(english);

        var englishKeys = new HashSet<string>(english!.Strings.Keys, StringComparer.Ordinal);
        Assert.Contains("single.scenario", englishKeys);
        Assert.Contains("single.alternative", englishKeys);
        Assert.Contains("single.alternative_custom", englishKeys);

        foreach (string code in BuiltInLocaleCodes)
        {
            Assert.True(catalog.TryGetExactLocale(code, out LocaleDescriptor? locale), $"Catalog missing locale '{code}'");
            Assert.NotNull(locale);

            var localeKeys = new HashSet<string>(locale!.Strings.Keys, StringComparer.Ordinal);

            var missing = englishKeys.Except(localeKeys, StringComparer.Ordinal).OrderBy(k => k, StringComparer.Ordinal).ToList();
            Assert.True(missing.Count == 0, $"Locale '{code}' is missing keys: {string.Join(", ", missing)}");

            var extra = localeKeys.Except(englishKeys, StringComparer.Ordinal).OrderBy(k => k, StringComparer.Ordinal).ToList();
            Assert.True(extra.Count == 0, $"Locale '{code}' has stale extra keys: {string.Join(", ", extra)}");

            foreach (KeyValuePair<string, string> kv in english.Strings)
            {
                string translated = locale.Strings[kv.Key];
                Assert.False(string.IsNullOrWhiteSpace(translated), $"Locale '{code}' has blank value for '{kv.Key}'");

                HashSet<int> expectedPlaceholders = ExtractPlaceholderIndices(kv.Value);
                HashSet<int> actualPlaceholders = ExtractPlaceholderIndices(translated);
                Assert.True(
                    expectedPlaceholders.SetEquals(actualPlaceholders),
                    $"Placeholder mismatch for key '{kv.Key}' in '{code}': expected {{{string.Join(",", expectedPlaceholders.OrderBy(i => i))}}} but got {{{string.Join(",", actualPlaceholders.OrderBy(i => i))}}}");
            }
        }
    }

    [Fact]
    public void BuiltInLocaleCatalogDiscoversAndSwitchesCleanlyAcrossAllFiveLanguages()
    {
        LocalizationCatalog catalog = LocalizationCatalog.LoadFromSources(
            new[] { LocalizationSource.FromDirectory(BuiltInLocaleDir) });

        Assert.False(catalog.HasErrors);
        Assert.Empty(catalog.Diagnostics);
        Assert.Equal(BuiltInLocaleCodes.Length, catalog.Count);
        Assert.Equal("en", catalog.Locales[0].Code);

        var discoveredCodes = catalog.Locales.Select(l => l.Code).ToHashSet(StringComparer.Ordinal);
        foreach (string code in BuiltInLocaleCodes)
        {
            Assert.Contains(code, discoveredCodes);
        }

        var expectedNativeNames = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["en"] = "English",
            ["cs"] = "Čeština",
            ["de"] = "Deutsch",
            ["fr"] = "Français",
            ["pl"] = "Polski",
        };

        var expectedSingleTitles = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["en"] = "SINGLE PLAYER",
            ["cs"] = "HRA PRO JEDNOHO HRÁČE",
            ["de"] = "EINZELSPIELER",
            ["fr"] = "UN JOUEUR",
            ["pl"] = "GRA POJEDYNCZA",
        };

        foreach (string code in new[] { "cs", "de", "fr", "pl", "en" })
        {
            Assert.True(catalog.SetLanguage(code), $"Expected language switch to '{code}' to succeed");
            Assert.Equal(code, catalog.ActiveLanguage);
            Assert.True(catalog.TryGetExactLocale(code, out LocaleDescriptor? desc));
            Assert.Equal(expectedNativeNames[code], desc!.NativeName);
            Assert.Equal(expectedSingleTitles[code], catalog.Translate("single.title"));
            Assert.Equal("IRON SKIES", catalog.Translate("menu.title"));
            Assert.False(string.IsNullOrWhiteSpace(catalog.Format("single.locations_country_count", "France", 12)));
        }
    }

    [Fact]
    public void ScenariosTimePresetsGraphicsQualityAndLauncherKeysAreCoveredAcrossAllFiveLocales()
    {
        LocalizationCatalog catalog = LocalizationCatalog.LoadFromSources(
            new[] { LocalizationSource.FromDirectory(BuiltInLocaleDir) });

        Assert.False(catalog.HasErrors);
        Assert.Empty(catalog.Diagnostics);

        string[] launcherKeys =
        {
            "single.missions_builder",
            "single.fly_from",
            "single.fly_from_globe",
            "single.fly_scenario",
            "single.fly_scenario_globe",
            "single.unavailable",
            "single.detail_runway_start",
            "single.detail_airborne",
            "single.detail_select_prompt",
            "single.kind_group.airfield",
            "single.kind_group.city",
            "single.kind_group.landmark",
            "single.kind_group.mountain",
            "single.tag_current",
            "single.tag_globe",
            "single.disabled.europe_not_installed",
            "single.disabled.globe_not_installed",
            "single.disabled.layer_not_installed",
            "single.disabled.region_not_installed",
            "weather.preset.calm",
            "weather.cond.calm",
            "weather.cond.vis_km",
            "theatre.normandy-1944",
            "theatre.europe-1944",
            "missions.builder_title",
            "missions.campaign_summary",
            "missions.fly_mission",
            "settings.graphics_quality",
            "settings.graphics_quality.low",
            "settings.graphics_quality.medium",
            "settings.graphics_quality.high",
            "settings.graphics_quality.ultra",
            "settings.anti_aliasing",
            "settings.anti_aliasing.auto",
            "settings.anti_aliasing.off",
            "settings.anti_aliasing.fxaa",
            "settings.anti_aliasing.smaa",
            "settings.anti_aliasing.msaa2",
            "settings.anti_aliasing.msaa4",
            "settings.anti_aliasing.taa",
            "settings.anti_aliasing.fsr2",
            "settings.vsync",
            "settings.vsync.on",
            "settings.vsync.adaptive",
            "settings.vsync.mailbox",
            "settings.vsync.off",
            "settings.frame_rate_cap",
            "settings.frame_rate_cap.off",
            "settings.frame_rate_cap.refresh",
            "settings.frame_rate_cap.half_refresh",
            "settings.frame_rate_cap.third_refresh",
            "settings.frame_rate_cap.60",
            "settings.frame_rate_cap.90",
            "settings.frame_rate_cap.120",
            "settings.frame_rate_cap.auto",
            "settings.hotas.buttons_section",
            "settings.hotas.reset",
            "settings.keys.press_key",
        };

        var expectedGraphicsQualityLabel = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["en"] = "Graphics quality",
            ["cs"] = "Kvalita grafiky",
            ["de"] = "Grafikqualität",
            ["fr"] = "Qualité graphique",
            ["pl"] = "Jakość grafiki",
        };

        foreach (string code in new[] { "cs", "de", "fr", "pl", "en" })
        {
            Assert.True(catalog.SetLanguage(code), $"Expected language switch to '{code}' to succeed");
            Assert.Equal(code, catalog.ActiveLanguage);
            Assert.Equal(expectedGraphicsQualityLabel[code], catalog.Translate("settings.graphics_quality"));

            foreach (string key in launcherKeys)
            {
                Assert.True(catalog.ContainsKey(key), $"Missing key '{key}' in '{code}'");
                string val = catalog.Translate(key);
                Assert.False(string.IsNullOrWhiteSpace(val), $"Blank translation for '{key}' in '{code}'");
                Assert.NotEqual(key, val);
            }

            foreach (SingleMissionScenarioSpec spec in SingleMissionScenarioModel.All)
            {
                string nameKey = SingleMissionScenarioModel.GetDisplayNameKey(spec);
                string summaryKey = SingleMissionScenarioModel.GetSummaryKey(spec);
                Assert.Equal(nameKey, SingleMissionScenarioModel.GetDisplayNameKey(spec.Id));
                Assert.Equal(summaryKey, SingleMissionScenarioModel.GetSummaryKey(spec.Id));

                Assert.True(catalog.ContainsKey(nameKey), $"Missing scenario name key '{nameKey}' in '{code}'");
                Assert.True(catalog.ContainsKey(summaryKey), $"Missing scenario summary key '{summaryKey}' in '{code}'");
                string nameVal = catalog.Translate(nameKey);
                string summaryVal = catalog.Translate(summaryKey);
                Assert.False(string.IsNullOrWhiteSpace(nameVal));
                Assert.False(string.IsNullOrWhiteSpace(summaryVal));
                if (code == "en")
                {
                    Assert.Equal(spec.DisplayName, nameVal);
                    Assert.Equal(spec.Summary, summaryVal);
                }
                else
                {
                    Assert.NotEqual(spec.DisplayName, nameVal);
                    Assert.NotEqual(spec.Summary, summaryVal);
                }
            }

            foreach (TimeOfDayPreset preset in TimeOfDayModel.Presets)
            {
                string key = $"single.time_preset.{preset.Id}";
                Assert.True(catalog.ContainsKey(key), $"Missing time preset key '{key}' in '{code}'");
                string val = catalog.Translate(key);
                Assert.False(string.IsNullOrWhiteSpace(val));
                if (code == "en")
                {
                    Assert.Equal(preset.DisplayName, val);
                }
                else
                {
                    Assert.NotEqual(preset.DisplayName, val);
                }
            }

            // Dynamic formatting checks
            Assert.Contains("Carpiquet", catalog.Format("single.fly_from", "Carpiquet"));
            Assert.Contains("med-islands-1944", catalog.Format("single.disabled.region_not_installed", "med-islands-1944"));
            Assert.Contains("80", catalog.Format("weather.cond.vis_km", "80"));
        }
    }

    [Fact]
    public void LegacyAndRegionalLocaleAliasesResolveDeterministically()
    {
        LocalizationCatalog catalog = LocalizationCatalog.LoadFromSources(
            new[] { LocalizationSource.FromDirectory(BuiltInLocaleDir) });

        Assert.False(catalog.HasErrors);
        Assert.Equal(BuiltInLocaleCodes.Length, catalog.Count);

        Assert.Equal("nb", catalog.ResolveAvailableCode("no"));
        Assert.Equal("nb", catalog.ResolveAvailableCode("no-NO"));
        Assert.Equal("nb", catalog.ResolveAvailableCode("nn"));
        Assert.Equal("cs", catalog.ResolveAvailableCode("cz"));
        Assert.Equal("el", catalog.ResolveAvailableCode("gr"));
        Assert.Equal("uk", catalog.ResolveAvailableCode("ua"));
        Assert.Equal("sv", catalog.ResolveAvailableCode("se"));
        Assert.Equal("da", catalog.ResolveAvailableCode("dk"));
        Assert.Equal("hr", catalog.ResolveAvailableCode("sh"));
        Assert.Equal("hr", catalog.ResolveAvailableCode("bs"));
        Assert.Equal("sr", catalog.ResolveAvailableCode("me"));
        Assert.Equal("sr", catalog.ResolveAvailableCode("sr-Cyrl-RS"));
        Assert.Equal("ro", catalog.ResolveAvailableCode("mo"));
        Assert.Equal("de", catalog.ResolveAvailableCode("de-AT"));
        Assert.Equal("en", catalog.ResolveAvailableCode("xx-unknown"));

        var nativeNames = new HashSet<string>(StringComparer.Ordinal);
        foreach (string code in BuiltInLocaleCodes)
        {
            Assert.True(catalog.TryGetExactLocale(code, out LocaleDescriptor? desc), $"Missing '{code}'");
            Assert.NotNull(desc);
            Assert.True(nativeNames.Add(desc!.NativeName), $"Duplicate native name '{desc.NativeName}' on '{code}'");
            catalog.SetLanguage(code);
            Assert.Equal(code, catalog.ActiveLanguage);
            Assert.NotEqual("settings.radio_language", catalog.Translate("settings.radio_language"));
            Assert.NotEqual("gallery.title", catalog.Translate("gallery.title"));
            Assert.NotEqual("map_editor.title", catalog.Translate("map_editor.title"));
        }

        // Zero-allocation check on TranslateForLocale.
        for (int i = 0; i < 64; i++)
        {
            _ = catalog.TranslateForLocale("ru", "settings.title");
            _ = catalog.TranslateForLocale("el", "menu.settings");
        }

        long allocForLocale = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 500; i++)
            {
                _ = catalog.TranslateForLocale("ru", "settings.title");
                _ = catalog.TranslateForLocale("el", "menu.settings");
            }
        });
        Assert.Equal(0L, allocForLocale);
    }

    private static HashSet<int> ExtractPlaceholderIndices(string template)
    {
        var indices = new HashSet<int>();
        string withoutEscaped = template.Replace("{{", string.Empty).Replace("}}", string.Empty);
        foreach (Match match in Regex.Matches(withoutEscaped, @"\{(\d+)\}"))
        {
            indices.Add(int.Parse(match.Groups[1].Value, System.Globalization.CultureInfo.InvariantCulture));
        }

        return indices;
    }
}
