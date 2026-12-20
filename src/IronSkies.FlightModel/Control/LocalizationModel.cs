using System.Collections.Frozen;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Text.Json;

namespace IronSkies.FlightModel.Control;

/// <summary>
/// Severity levels emitted while loading or validating locale JSON bundles.
/// </summary>
public enum LocalizationDiagnosticSeverity
{
    Warning = 0,
    Error = 1,
}

/// <summary>
/// Structured diagnostic produced during deterministic locale bundle loading.
/// </summary>
public readonly record struct LocalizationDiagnostic(
    LocalizationDiagnosticSeverity Severity,
    string Source,
    string Message);

/// <summary>
/// Source descriptor kinds accepted by <see cref="LocalizationCatalog.LoadFromSources"/>.
/// </summary>
public enum LocalizationSourceKind
{
    File = 0,
    Directory = 1,
    JsonText = 2,
}

/// <summary>
/// Ordered discovery source passed to <see cref="LocalizationCatalog.LoadFromSources"/>.
/// </summary>
public sealed class LocalizationSource
{
    private LocalizationSource(
        LocalizationSourceKind kind,
        string pathOrName,
        string? jsonText,
        bool allowOverride)
    {
        Kind = kind;
        PathOrName = pathOrName;
        JsonText = jsonText;
        AllowOverride = allowOverride;
    }

    public LocalizationSourceKind Kind { get; }
    public string PathOrName { get; }
    public string? JsonText { get; }
    public bool AllowOverride { get; }

    public static LocalizationSource FromFile(string path, bool allowOverride = true)
    {
        if (string.IsNullOrWhiteSpace(path))
        {
            throw new ArgumentException("File path must not be empty.", nameof(path));
        }

        return new LocalizationSource(LocalizationSourceKind.File, path, null, allowOverride);
    }

    public static LocalizationSource FromDirectory(string path, bool allowOverride = true)
    {
        if (string.IsNullOrWhiteSpace(path))
        {
            throw new ArgumentException("Directory path must not be empty.", nameof(path));
        }

        return new LocalizationSource(LocalizationSourceKind.Directory, path, null, allowOverride);
    }

    public static LocalizationSource FromJson(string json, string sourceName, bool allowOverride = true)
    {
        ArgumentNullException.ThrowIfNull(json);
        if (string.IsNullOrWhiteSpace(sourceName))
        {
            throw new ArgumentException("Source name must not be empty.", nameof(sourceName));
        }

        return new LocalizationSource(LocalizationSourceKind.JsonText, sourceName, json, allowOverride);
    }
}

/// <summary>
/// Immutable metadata and exact-key string table parsed from a locale JSON file.
/// </summary>
public sealed class LocaleDescriptor
{
    public LocaleDescriptor(
        string code,
        string nativeName,
        string? fallbackCode,
        FrozenDictionary<string, string> strings)
    {
        if (string.IsNullOrWhiteSpace(code))
        {
            throw new ArgumentException("Locale code must not be empty.", nameof(code));
        }

        ArgumentNullException.ThrowIfNull(strings);

        Code = LocalizationCatalog.NormalizeCode(code);
        NativeName = string.IsNullOrWhiteSpace(nativeName) ? Code : nativeName.Trim();
        string? normalizedFallback = LocalizationCatalog.NormalizeCode(fallbackCode);
        FallbackCode = string.IsNullOrEmpty(normalizedFallback) ? null : normalizedFallback;
        Strings = strings;
    }

    public string Code { get; }
    public string NativeName { get; }
    public string? FallbackCode { get; }
    public FrozenDictionary<string, string> Strings { get; }

    public string DisplayLabel =>
        string.Equals(NativeName, Code, StringComparison.OrdinalIgnoreCase)
            ? Code
            : $"{NativeName} ({Code})";
}

/// <summary>
/// Deterministic, engine-free localisation catalog with pre-resolved fallback chains
/// (<c>requested -&gt; fallback_code -&gt; en -&gt; key</c>), safe placeholder formatting,
/// and zero heap allocations on steady cached <see cref="Translate"/> lookups.
/// </summary>
public sealed class LocalizationCatalog
{
    public const string CanonicalLocaleCode = "en";
    private const int MaxFallbackChainDepth = 16;

    private static readonly FrozenDictionary<string, string> LocaleAliases =
        new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["no"] = "nb",
            ["nn"] = "nb",
            ["cz"] = "cs",
            ["gr"] = "el",
            ["ua"] = "uk",
            ["se"] = "sv",
            ["dk"] = "da",
            ["sh"] = "hr",
            ["bs"] = "hr",
            ["me"] = "sr",
            ["mo"] = "ro",
        }.ToFrozenDictionary(StringComparer.Ordinal);

    private static readonly JsonDocumentOptions ParseOptions = new()
    {
        AllowTrailingCommas = true,
        CommentHandling = JsonCommentHandling.Skip,
    };

    private readonly FrozenDictionary<string, LocaleDescriptor> _localesByCode;
    private readonly FrozenDictionary<string, FrozenDictionary<string, string>> _resolvedByCode;
    private readonly LocaleDescriptor[] _orderedLocales;
    private readonly LocalizationDiagnostic[] _diagnostics;

    private string _activeLanguage;
    private FrozenDictionary<string, string> _activeResolvedStrings;

    private LocalizationCatalog(
        FrozenDictionary<string, LocaleDescriptor> localesByCode,
        FrozenDictionary<string, FrozenDictionary<string, string>> resolvedByCode,
        LocaleDescriptor[] orderedLocales,
        LocalizationDiagnostic[] diagnostics)
    {
        _localesByCode = localesByCode;
        _resolvedByCode = resolvedByCode;
        _orderedLocales = orderedLocales;
        _diagnostics = diagnostics;

        _activeLanguage = CanonicalLocaleCode;
        _activeResolvedStrings = resolvedByCode[CanonicalLocaleCode];
    }

    public string ActiveLanguage => _activeLanguage;
    public IReadOnlyList<LocaleDescriptor> Locales => _orderedLocales;
    public IReadOnlyList<LocalizationDiagnostic> Diagnostics => _diagnostics;
    public int Count => _orderedLocales.Length;

    public bool HasErrors
    {
        get
        {
            for (int i = 0; i < _diagnostics.Length; i++)
            {
                if (_diagnostics[i].Severity == LocalizationDiagnosticSeverity.Error)
                {
                    return true;
                }
            }

            return false;
        }
    }

    /// <summary>
    /// Normalizes a locale tag to lowercase BCP-47 hyphenated form (e.g. <c>"EN_us"</c> -&gt; <c>"en-us"</c>).
    /// Returns <see cref="string.Empty"/> when null or whitespace.
    /// </summary>
    public static string NormalizeCode(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return string.Empty;
        }

        string trimmed = raw.Trim().Replace('_', '-').ToLowerInvariant();
        return trimmed.Trim('-');
    }

    /// <summary>
    /// Normalizes a locale tag or falls back to <see cref="CanonicalLocaleCode"/> (<c>"en"</c>).
    /// </summary>
    public static string NormalizeOrDefault(string? raw)
    {
        string normalized = NormalizeCode(raw);
        return string.IsNullOrEmpty(normalized) ? CanonicalLocaleCode : normalized;
    }

    public static LocaleDescriptor CreateMinimalFallbackEnglish()
    {
        var fallback = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["menu.title"] = "IRON SKIES",
            ["menu.subtitle"] = "WW2 combat flight simulator",
            ["menu.settings"] = "Settings",
            ["menu.back"] = "Back",
            ["settings.title"] = "SETTINGS",
            ["settings.language"] = "Language",
        };
        return new LocaleDescriptor(
            CanonicalLocaleCode,
            "English",
            CanonicalLocaleCode,
            fallback.ToFrozenDictionary(StringComparer.Ordinal));
    }

    public static bool TryParseLocaleJson(
        string json,
        string sourceName,
        out LocaleDescriptor? descriptor,
        out LocalizationDiagnostic? error)
    {
        var diagnostics = new List<LocalizationDiagnostic>();
        descriptor = ParseLocaleJsonCore(json, sourceName, diagnostics);
        error = null;
        for (int i = 0; i < diagnostics.Count; i++)
        {
            if (diagnostics[i].Severity == LocalizationDiagnosticSeverity.Error)
            {
                error = diagnostics[i];
                break;
            }
        }

        return descriptor is not null && error is null;
    }

    public static LocalizationCatalog LoadFromSources(
        IEnumerable<LocalizationSource> sources,
        LocaleDescriptor? fallbackEnglish = null)
    {
        ArgumentNullException.ThrowIfNull(sources);

        var diagnostics = new List<LocalizationDiagnostic>();
        var mutableByCode = new Dictionary<string, MutableLocale>(StringComparer.Ordinal);

        foreach (LocalizationSource source in sources)
        {
            switch (source.Kind)
            {
                case LocalizationSourceKind.JsonText:
                    IngestJson(source.JsonText ?? string.Empty, source.PathOrName, source.AllowOverride, mutableByCode, diagnostics);
                    break;
                case LocalizationSourceKind.File:
                    IngestFile(source.PathOrName, source.AllowOverride, mutableByCode, diagnostics);
                    break;
                case LocalizationSourceKind.Directory:
                    IngestDirectory(source.PathOrName, source.AllowOverride, mutableByCode, diagnostics);
                    break;
            }
        }

        if (!mutableByCode.ContainsKey(CanonicalLocaleCode))
        {
            LocaleDescriptor english = fallbackEnglish ?? CreateMinimalFallbackEnglish();
            var enStrings = new Dictionary<string, string>(StringComparer.Ordinal);
            foreach (KeyValuePair<string, string> kv in english.Strings)
            {
                enStrings[kv.Key] = kv.Value;
            }

            mutableByCode[CanonicalLocaleCode] = new MutableLocale(
                english.Code,
                english.NativeName,
                english.FallbackCode,
                enStrings);
        }

        var descriptors = new Dictionary<string, LocaleDescriptor>(mutableByCode.Count, StringComparer.Ordinal);
        foreach (KeyValuePair<string, MutableLocale> kv in mutableByCode)
        {
            MutableLocale m = kv.Value;
            descriptors[kv.Key] = new LocaleDescriptor(
                m.Code,
                m.NativeName,
                m.FallbackCode,
                m.Strings.ToFrozenDictionary(StringComparer.Ordinal));
        }

        var resolved = new Dictionary<string, FrozenDictionary<string, string>>(descriptors.Count, StringComparer.Ordinal);
        foreach (KeyValuePair<string, LocaleDescriptor> kv in descriptors)
        {
            resolved[kv.Key] = BuildResolvedTable(kv.Value, descriptors);
        }

        var ordered = new LocaleDescriptor[descriptors.Count];
        int writeIdx = 0;
        if (descriptors.TryGetValue(CanonicalLocaleCode, out LocaleDescriptor? canonical))
        {
            ordered[writeIdx++] = canonical;
        }

        var remaining = new List<string>(descriptors.Count);
        foreach (string code in descriptors.Keys)
        {
            if (!string.Equals(code, CanonicalLocaleCode, StringComparison.Ordinal))
            {
                remaining.Add(code);
            }
        }

        remaining.Sort(StringComparer.Ordinal);
        for (int i = 0; i < remaining.Count; i++)
        {
            ordered[writeIdx++] = descriptors[remaining[i]];
        }

        return new LocalizationCatalog(
            descriptors.ToFrozenDictionary(StringComparer.Ordinal),
            resolved.ToFrozenDictionary(StringComparer.Ordinal),
            ordered,
            diagnostics.ToArray());
    }

    public bool TryGetLocale(string? code, out LocaleDescriptor? descriptor)
    {
        string resolved = ResolveAvailableCode(code);
        return _localesByCode.TryGetValue(resolved, out descriptor);
    }

    public bool TryGetExactLocale(string? code, out LocaleDescriptor? descriptor)
    {
        string normalized = NormalizeCode(code);
        if (string.IsNullOrEmpty(normalized))
        {
            descriptor = null;
            return false;
        }

        return _localesByCode.TryGetValue(normalized, out descriptor);
    }

    /// <summary>
    /// Resolves <paramref name="code"/> to an available locale
    /// (<c>exact -&gt; alias(exact) -&gt; primary subtag -&gt; alias(primary subtag) -&gt; en</c>).
    /// </summary>
    public string ResolveAvailableCode(string? code)
    {
        string normalized = NormalizeCode(code);
        if (string.IsNullOrEmpty(normalized))
        {
            return CanonicalLocaleCode;
        }

        if (_resolvedByCode.ContainsKey(normalized))
        {
            return normalized;
        }

        if (LocaleAliases.TryGetValue(normalized, out string? alias) && _resolvedByCode.ContainsKey(alias))
        {
            return alias;
        }

        int dashIdx = normalized.IndexOf('-');
        if (dashIdx > 0)
        {
            string primary = normalized.Substring(0, dashIdx);
            if (_resolvedByCode.ContainsKey(primary))
            {
                return primary;
            }

            if (LocaleAliases.TryGetValue(primary, out string? primaryAlias)
                && _resolvedByCode.ContainsKey(primaryAlias))
            {
                return primaryAlias;
            }
        }

        return CanonicalLocaleCode;
    }

    /// <summary>
    /// Resolves a normalized legacy/BCP-47 alias code if one exists; otherwise returns <paramref name="normalizedCode"/>.
    /// </summary>
    public static string ResolveAlias(string? normalizedCode)
    {
        string normalized = NormalizeCode(normalizedCode);
        if (string.IsNullOrEmpty(normalized))
        {
            return string.Empty;
        }

        return LocaleAliases.TryGetValue(normalized, out string? alias) ? alias : normalized;
    }

    /// <summary>
    /// Selects the active locale, falling back deterministically through primary subtag to <c>en</c>.
    /// Returns <c>true</c> if the active locale changed.
    /// </summary>
    public bool SetLanguage(string? code)
    {
        string resolved = ResolveAvailableCode(code);
        if (string.Equals(resolved, _activeLanguage, StringComparison.Ordinal))
        {
            return false;
        }

        _activeLanguage = resolved;
        _activeResolvedStrings = _resolvedByCode[resolved];
        return true;
    }

    /// <summary>
    /// Looks up <paramref name="key"/> in the active pre-resolved dictionary (<c>requested -&gt; fallback -&gt; en</c>).
    /// Returns <paramref name="key"/> cleanly when missing and performs zero heap allocations on steady hits.
    /// </summary>
    public string Translate(string? key)
    {
        if (string.IsNullOrEmpty(key))
        {
            return string.Empty;
        }

        return _activeResolvedStrings.TryGetValue(key, out string? value)
            ? value
            : key;
    }

    /// <summary>
    /// Looks up <paramref name="key"/> in a specific locale without mutating <see cref="ActiveLanguage"/>.
    /// Falls back through <c>localeCode -&gt; fallback_code -&gt; en -&gt; key</c>.
    /// </summary>
    public string TranslateForLocale(string? localeCode, string? key)
    {
        if (string.IsNullOrEmpty(key))
        {
            return string.Empty;
        }

        string resolved = ResolveAvailableCode(localeCode);
        return _resolvedByCode[resolved].TryGetValue(key, out string? value)
            ? value
            : key;
    }

    public bool ContainsKey(string? key)
    {
        if (string.IsNullOrEmpty(key))
        {
            return false;
        }

        return _activeResolvedStrings.ContainsKey(key);
    }

    public string Format(string? key, object? arg0)
    {
        string template = Translate(key);
        return FormatSafe(template, arg0, null, null, 1);
    }

    public string Format(string? key, object? arg0, object? arg1)
    {
        string template = Translate(key);
        return FormatSafe(template, arg0, arg1, null, 2);
    }

    public string Format(string? key, params object?[]? args)
    {
        string template = Translate(key);
        if (args is null || args.Length == 0)
        {
            return FormatSafe(template, null, null, null, 0);
        }

        if (args.Length == 1)
        {
            return FormatSafe(template, args[0], null, null, 1);
        }

        if (args.Length == 2)
        {
            return FormatSafe(template, args[0], args[1], null, 2);
        }

        return FormatSafe(template, null, null, args, args.Length);
    }

    public string FormatForLocale(string? localeCode, string? key, object? arg0)
    {
        string template = TranslateForLocale(localeCode, key);
        return FormatSafe(template, arg0, null, null, 1);
    }

    public string FormatForLocale(string? localeCode, string? key, object? arg0, object? arg1)
    {
        string template = TranslateForLocale(localeCode, key);
        return FormatSafe(template, arg0, arg1, null, 2);
    }

    public string FormatForLocale(string? localeCode, string? key, params object?[]? args)
    {
        string template = TranslateForLocale(localeCode, key);
        if (args is null || args.Length == 0)
        {
            return FormatSafe(template, null, null, null, 0);
        }

        if (args.Length == 1)
        {
            return FormatSafe(template, args[0], null, null, 1);
        }

        if (args.Length == 2)
        {
            return FormatSafe(template, args[0], args[1], null, 2);
        }

        return FormatSafe(template, null, null, args, args.Length);
    }

    /// <summary>
    /// Safe positional token substitution (<c>{0}</c>, <c>{1}</c>, ...) that never throws on missing
    /// arguments, extra arguments, out-of-range indices, or malformed braces.
    /// </summary>
    public static string FormatSafe(string template, params object?[]? args)
    {
        if (string.IsNullOrEmpty(template))
        {
            return string.Empty;
        }

        if (args is null || args.Length == 0)
        {
            return FormatSafe(template, null, null, null, 0);
        }

        if (args.Length == 1)
        {
            return FormatSafe(template, args[0], null, null, 1);
        }

        if (args.Length == 2)
        {
            return FormatSafe(template, args[0], args[1], null, 2);
        }

        return FormatSafe(template, null, null, args, args.Length);
    }

    private static string FormatSafe(
        string template,
        object? arg0,
        object? arg1,
        object?[]? extraArgs,
        int argCount)
    {
        if (string.IsNullOrEmpty(template))
        {
            return string.Empty;
        }

        if (template.IndexOf('{') < 0 && template.IndexOf('}') < 0)
        {
            return template;
        }

        var sb = new StringBuilder(template.Length + 16);
        int len = template.Length;
        int i = 0;
        while (i < len)
        {
            char c = template[i];
            if (c == '{')
            {
                if (i + 1 < len && template[i + 1] == '{')
                {
                    sb.Append('{');
                    i += 2;
                    continue;
                }

                int j = i + 1;
                int index = 0;
                bool overflow = false;
                while (j < len && template[j] >= '0' && template[j] <= '9')
                {
                    int digit = template[j] - '0';
                    if (index > 100_000)
                    {
                        overflow = true;
                    }
                    else
                    {
                        index = index * 10 + digit;
                    }

                    j++;
                }

                if (j > i + 1 && j < len && template[j] == '}' && !overflow && index < argCount)
                {
                    object? value = extraArgs is not null
                        ? extraArgs[index]
                        : (index == 0 ? arg0 : arg1);
                    if (value is not null)
                    {
                        sb.Append(Convert.ToString(value, CultureInfo.InvariantCulture));
                    }

                    i = j + 1;
                    continue;
                }

                sb.Append('{');
                i++;
                continue;
            }

            if (c == '}')
            {
                if (i + 1 < len && template[i + 1] == '}')
                {
                    sb.Append('}');
                    i += 2;
                    continue;
                }

                sb.Append('}');
                i++;
                continue;
            }

            sb.Append(c);
            i++;
        }

        return sb.ToString();
    }

    private static FrozenDictionary<string, string> BuildResolvedTable(
        LocaleDescriptor target,
        Dictionary<string, LocaleDescriptor> allLocales)
    {
        var chain = new List<LocaleDescriptor>(4);
        var visited = new HashSet<string>(StringComparer.Ordinal);
        LocaleDescriptor? cursor = target;
        int depth = 0;

        while (cursor is not null && depth < MaxFallbackChainDepth && visited.Add(cursor.Code))
        {
            chain.Add(cursor);
            depth++;
            if (cursor.FallbackCode is null || !allLocales.TryGetValue(cursor.FallbackCode, out LocaleDescriptor? next))
            {
                break;
            }

            cursor = next;
        }

        var merged = new Dictionary<string, string>(StringComparer.Ordinal);
        if (allLocales.TryGetValue(CanonicalLocaleCode, out LocaleDescriptor? english))
        {
            foreach (KeyValuePair<string, string> kv in english.Strings)
            {
                merged[kv.Key] = kv.Value;
            }
        }

        for (int i = chain.Count - 1; i >= 0; i--)
        {
            foreach (KeyValuePair<string, string> kv in chain[i].Strings)
            {
                merged[kv.Key] = kv.Value;
            }
        }

        return merged.ToFrozenDictionary(StringComparer.Ordinal);
    }

    private static void IngestDirectory(
        string directoryPath,
        bool allowOverride,
        Dictionary<string, MutableLocale> mutableByCode,
        List<LocalizationDiagnostic> diagnostics)
    {
        if (!Directory.Exists(directoryPath))
        {
            return;
        }

        string[] files = Directory.GetFiles(directoryPath, "*.json");
        Array.Sort(files, StringComparer.Ordinal);
        for (int i = 0; i < files.Length; i++)
        {
            IngestFile(files[i], allowOverride, mutableByCode, diagnostics);
        }
    }

    private static void IngestFile(
        string filePath,
        bool allowOverride,
        Dictionary<string, MutableLocale> mutableByCode,
        List<LocalizationDiagnostic> diagnostics)
    {
        if (!File.Exists(filePath))
        {
            diagnostics.Add(new LocalizationDiagnostic(
                LocalizationDiagnosticSeverity.Warning,
                filePath,
                "Locale file not found."));
            return;
        }

        string json;
        try
        {
            json = File.ReadAllText(filePath, Encoding.UTF8);
        }
        catch (IOException ex)
        {
            diagnostics.Add(new LocalizationDiagnostic(
                LocalizationDiagnosticSeverity.Error,
                filePath,
                $"Could not read locale file: {ex.Message}"));
            return;
        }

        IngestJson(json, filePath, allowOverride, mutableByCode, diagnostics);
    }

    private static void IngestJson(
        string json,
        string sourceName,
        bool allowOverride,
        Dictionary<string, MutableLocale> mutableByCode,
        List<LocalizationDiagnostic> diagnostics)
    {
        LocaleDescriptor? parsed = ParseLocaleJsonCore(json, sourceName, diagnostics);
        if (parsed is null)
        {
            return;
        }

        if (!mutableByCode.TryGetValue(parsed.Code, out MutableLocale? existing))
        {
            var copy = new Dictionary<string, string>(parsed.Strings.Count, StringComparer.Ordinal);
            foreach (KeyValuePair<string, string> kv in parsed.Strings)
            {
                copy[kv.Key] = kv.Value;
            }

            mutableByCode[parsed.Code] = new MutableLocale(
                parsed.Code,
                parsed.NativeName,
                parsed.FallbackCode,
                copy);
            return;
        }

        if (!allowOverride)
        {
            diagnostics.Add(new LocalizationDiagnostic(
                LocalizationDiagnosticSeverity.Warning,
                sourceName,
                $"Locale '{parsed.Code}' already defined and override is disabled; skipping."));
            return;
        }

        if (!string.Equals(parsed.NativeName, parsed.Code, StringComparison.OrdinalIgnoreCase))
        {
            existing.NativeName = parsed.NativeName;
        }

        if (!string.IsNullOrEmpty(parsed.FallbackCode))
        {
            existing.FallbackCode = parsed.FallbackCode;
        }

        foreach (KeyValuePair<string, string> kv in parsed.Strings)
        {
            existing.Strings[kv.Key] = kv.Value;
        }
    }

    private static LocaleDescriptor? ParseLocaleJsonCore(
        string json,
        string sourceName,
        List<LocalizationDiagnostic> diagnostics)
    {
        if (string.IsNullOrWhiteSpace(json))
        {
            diagnostics.Add(new LocalizationDiagnostic(
                LocalizationDiagnosticSeverity.Error,
                sourceName,
                "Locale JSON content is empty."));
            return null;
        }

        JsonDocument doc;
        try
        {
            doc = JsonDocument.Parse(json, ParseOptions);
        }
        catch (JsonException ex)
        {
            diagnostics.Add(new LocalizationDiagnostic(
                LocalizationDiagnosticSeverity.Error,
                sourceName,
                $"Malformed JSON: {ex.Message}"));
            return null;
        }

        using (doc)
        {
            JsonElement root = doc.RootElement;
            if (root.ValueKind != JsonValueKind.Object)
            {
                diagnostics.Add(new LocalizationDiagnostic(
                    LocalizationDiagnosticSeverity.Error,
                    sourceName,
                    "Locale JSON root must be an object."));
                return null;
            }

            if (!root.TryGetProperty("code", out JsonElement codeEl)
                || codeEl.ValueKind != JsonValueKind.String)
            {
                diagnostics.Add(new LocalizationDiagnostic(
                    LocalizationDiagnosticSeverity.Error,
                    sourceName,
                    "Locale JSON is missing string property 'code'."));
                return null;
            }

            string code = NormalizeCode(codeEl.GetString());
            if (string.IsNullOrEmpty(code))
            {
                diagnostics.Add(new LocalizationDiagnostic(
                    LocalizationDiagnosticSeverity.Error,
                    sourceName,
                    "Locale property 'code' must not be empty."));
                return null;
            }

            string nativeName = code;
            if (root.TryGetProperty("native_name", out JsonElement nativeEl))
            {
                if (nativeEl.ValueKind == JsonValueKind.String && !string.IsNullOrWhiteSpace(nativeEl.GetString()))
                {
                    nativeName = nativeEl.GetString()!.Trim();
                }
                else if (nativeEl.ValueKind != JsonValueKind.Null)
                {
                    diagnostics.Add(new LocalizationDiagnostic(
                        LocalizationDiagnosticSeverity.Warning,
                        sourceName,
                        "Locale property 'native_name' should be a string."));
                }
            }

            string? fallbackCode = string.Equals(code, CanonicalLocaleCode, StringComparison.Ordinal)
                ? CanonicalLocaleCode
                : CanonicalLocaleCode;
            if (root.TryGetProperty("fallback_code", out JsonElement fallbackEl))
            {
                if (fallbackEl.ValueKind == JsonValueKind.String)
                {
                    string normFallback = NormalizeCode(fallbackEl.GetString());
                    fallbackCode = string.IsNullOrEmpty(normFallback) ? null : normFallback;
                }
                else if (fallbackEl.ValueKind == JsonValueKind.Null)
                {
                    fallbackCode = null;
                }
                else
                {
                    diagnostics.Add(new LocalizationDiagnostic(
                        LocalizationDiagnosticSeverity.Warning,
                        sourceName,
                        "Locale property 'fallback_code' should be a string or null."));
                }
            }

            var strings = new Dictionary<string, string>(StringComparer.Ordinal);
            if (root.TryGetProperty("strings", out JsonElement stringsEl))
            {
                if (stringsEl.ValueKind != JsonValueKind.Object)
                {
                    diagnostics.Add(new LocalizationDiagnostic(
                        LocalizationDiagnosticSeverity.Error,
                        sourceName,
                        "Locale property 'strings' must be an object."));
                    return null;
                }

                foreach (JsonProperty prop in stringsEl.EnumerateObject())
                {
                    if (string.IsNullOrEmpty(prop.Name))
                    {
                        continue;
                    }

                    if (prop.Value.ValueKind == JsonValueKind.String)
                    {
                        strings[prop.Name] = prop.Value.GetString() ?? string.Empty;
                    }
                    else
                    {
                        diagnostics.Add(new LocalizationDiagnostic(
                            LocalizationDiagnosticSeverity.Warning,
                            sourceName,
                            $"Ignoring non-string value for key '{prop.Name}'."));
                    }
                }
            }
            else
            {
                diagnostics.Add(new LocalizationDiagnostic(
                    LocalizationDiagnosticSeverity.Warning,
                    sourceName,
                    "Locale JSON does not contain a 'strings' object."));
            }

            return new LocaleDescriptor(
                code,
                nativeName,
                fallbackCode,
                strings.ToFrozenDictionary(StringComparer.Ordinal));
        }
    }

    private sealed class MutableLocale
    {
        public MutableLocale(
            string code,
            string nativeName,
            string? fallbackCode,
            Dictionary<string, string> strings)
        {
            Code = code;
            NativeName = nativeName;
            FallbackCode = fallbackCode;
            Strings = strings;
        }

        public string Code { get; }
        public string NativeName { get; set; }
        public string? FallbackCode { get; set; }
        public Dictionary<string, string> Strings { get; }
    }
}
