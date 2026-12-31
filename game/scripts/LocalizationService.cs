using System;
using System.Collections.Generic;
using System.IO;
using Godot;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

/// <summary>
/// Runtime localisation discovery and translation service backed by
/// <see cref="LocalizationCatalog"/>. Discovers built-in locale bundles under
/// <c>res://assets/locale/*.json</c> plus external override/drop-in folders
/// (<c>&lt;exe_dir&gt;/locale/</c> and <c>user://locale/</c>), matching the weather preset
/// discovery pattern.
/// </summary>
public static class LocalizationService
{
    public const string BuiltInLocaleResDir = "res://assets/locale";
    public const string CanonicalLocaleResPath = "res://assets/locale/en.json";
    public const string UserLocaleResDir = "user://locale";

    private static LocalizationCatalog? _catalog;

    public static event Action? LanguageChanged;
    public static event Action? RadioLanguageChanged;

    public static LocalizationCatalog Catalog
    {
        get
        {
            EnsureInitialized();
            return _catalog!;
        }
    }

    public static string CurrentLanguage => Catalog.ActiveLanguage;

    public static string EffectiveRadioLanguage =>
        RadioCommsLanguageResolver.ResolveEffectiveLocale(
            Catalog, CurrentLanguage, GameSettings.RadioLanguage);

    public static IReadOnlyList<LocaleDescriptor> AvailableLocales => Catalog.Locales;

    public static void EnsureInitialized()
    {
        if (_catalog is null)
        {
            Reload();
        }
    }

    public static void Reload(
        string? executableDirOverride = null,
        string? userLocaleDirOverride = null,
        bool logDiagnostics = true)
    {
        var sources = new List<LocalizationSource>();
        bool addedCanonical = false;

        using (DirAccess? dir = DirAccess.Open(BuiltInLocaleResDir))
        {
            if (dir is not null)
            {
                var files = new List<string>();
                dir.ListDirBegin();
                try
                {
                    while (true)
                    {
                        string entry = dir.GetNext();
                        if (string.IsNullOrEmpty(entry))
                        {
                            break;
                        }

                        if (dir.CurrentIsDir()
                            || entry.StartsWith(".", StringComparison.Ordinal)
                            || !entry.EndsWith(".json", StringComparison.OrdinalIgnoreCase))
                        {
                            continue;
                        }

                        files.Add(entry);
                    }
                }
                finally
                {
                    dir.ListDirEnd();
                }

                files.Sort(StringComparer.Ordinal);
                for (int i = 0; i < files.Count; i++)
                {
                    string resPath = $"{BuiltInLocaleResDir}/{files[i]}";
                    if (!Godot.FileAccess.FileExists(resPath))
                    {
                        continue;
                    }

                    string json = Godot.FileAccess.GetFileAsString(resPath);
                    sources.Add(LocalizationSource.FromJson(json, resPath, allowOverride: true));
                    if (string.Equals(resPath, CanonicalLocaleResPath, StringComparison.Ordinal))
                    {
                        addedCanonical = true;
                    }
                }
            }
        }

        if (!addedCanonical && Godot.FileAccess.FileExists(CanonicalLocaleResPath))
        {
            string json = Godot.FileAccess.GetFileAsString(CanonicalLocaleResPath);
            sources.Insert(0, LocalizationSource.FromJson(json, CanonicalLocaleResPath, allowOverride: true));
        }

        string? exeLocaleDir = ResolveExecutableLocaleDirectory(executableDirOverride);
        string? userLocaleDir = ResolveUserLocaleDirectory(userLocaleDirOverride);
        AppendExternalDirectories(sources, new[] { exeLocaleDir, userLocaleDir });

        LocalizationCatalog catalog = LocalizationCatalog.LoadFromSources(
            sources,
            LocalizationCatalog.CreateMinimalFallbackEnglish());

        if (logDiagnostics)
        {
            for (int i = 0; i < catalog.Diagnostics.Count; i++)
            {
                LocalizationDiagnostic diag = catalog.Diagnostics[i];
                if (diag.Severity == LocalizationDiagnosticSeverity.Error)
                {
                    GD.PushError($"[locale] {diag.Source}: {diag.Message}");
                }
                else
                {
                    GD.PushWarning($"[locale] {diag.Source}: {diag.Message}");
                }
            }
        }

        _catalog = catalog;
    }

    public static void ApplyFromSettings()
    {
        EnsureInitialized();
        _catalog!.SetLanguage(GameSettings.Language);
    }

    public static bool SetLanguage(string? code, bool notify = true)
    {
        EnsureInitialized();
        bool changed = _catalog!.SetLanguage(code);
        if (changed && notify)
        {
            LanguageChanged?.Invoke();
            if (string.Equals(
                    RadioCommsLanguageResolver.NormalizeSetting(GameSettings.RadioLanguage),
                    RadioCommsLanguageResolver.FollowUiToken,
                    StringComparison.Ordinal))
            {
                RadioLanguageChanged?.Invoke();
            }
        }

        return changed;
    }

    public static bool SetRadioLanguage(string? setting, bool notify = true)
    {
        EnsureInitialized();
        string normalized = RadioCommsLanguageResolver.NormalizeSetting(setting);
        bool changed = !string.Equals(
            RadioCommsLanguageResolver.NormalizeSetting(GameSettings.RadioLanguage),
            normalized,
            StringComparison.Ordinal);
        GameSettings.RadioLanguage = normalized;
        if (changed && notify)
        {
            RadioLanguageChanged?.Invoke();
        }

        return changed;
    }

    public static string Tr(string key) => Catalog.Translate(key);

    public static string Tr(string key, object? arg0) => Catalog.Format(key, arg0);

    public static string Tr(string key, object? arg0, object? arg1) => Catalog.Format(key, arg0, arg1);

    public static string TrArgs(string key, object?[] args) => Catalog.Format(key, args);

    public static string TrFormat(string key, params object?[] args) => Catalog.Format(key, args);

    public static string TrForLocale(string? localeCode, string key, params object?[] args) =>
        Catalog.FormatForLocale(localeCode, key, args);

    public static string CountryDisplayName(string canonicalCountry)
    {
        if (string.IsNullOrWhiteSpace(canonicalCountry))
        {
            return string.Empty;
        }

        string key = CountryLocaleKey(canonicalCountry);
        return Catalog.ContainsKey(key) ? Catalog.Translate(key) : canonicalCountry;
    }

    public static string CountryLocaleKey(string canonicalCountry)
    {
        string slug = canonicalCountry.Trim().ToLowerInvariant()
            .Replace(' ', '_')
            .Replace('-', '_');
        return $"country.{slug}";
    }

    public static string ColorVisionDisplayName(ColorVisionMode mode) => mode switch
    {
        ColorVisionMode.Deuteranopia => Tr("accessibility.color_vision.deuteranopia"),
        ColorVisionMode.Protanopia => Tr("accessibility.color_vision.protanopia"),
        ColorVisionMode.Tritanopia => Tr("accessibility.color_vision.tritanopia"),
        _ => Tr("accessibility.color_vision.default"),
    };

    private static void AppendExternalDirectories(
        ICollection<LocalizationSource> sources,
        IEnumerable<string?> directories)
    {
        StringComparer pathComparer = OperatingSystem.IsWindows()
            ? StringComparer.OrdinalIgnoreCase
            : StringComparer.Ordinal;
        var seen = new HashSet<string>(pathComparer);

        foreach (string? rawDir in directories)
        {
            if (string.IsNullOrWhiteSpace(rawDir))
            {
                continue;
            }

            string normalized;
            try
            {
                normalized = Path.GetFullPath(rawDir)
                    .TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
            }
            catch (Exception)
            {
                continue;
            }

            if (seen.Add(normalized) && Directory.Exists(normalized))
            {
                sources.Add(LocalizationSource.FromDirectory(normalized, allowOverride: true));
            }
        }
    }

    private static string? ResolveExecutableLocaleDirectory(string? executableDirOverride)
    {
        string? exeDir = executableDirOverride;
        if (string.IsNullOrWhiteSpace(exeDir))
        {
            string exePath = OS.GetExecutablePath();
            exeDir = string.IsNullOrWhiteSpace(exePath) ? null : Path.GetDirectoryName(exePath);
        }

        return string.IsNullOrWhiteSpace(exeDir)
            ? null
            : Path.Combine(exeDir, "locale");
    }

    private static string? ResolveUserLocaleDirectory(string? userLocaleDirOverride)
    {
        if (!string.IsNullOrWhiteSpace(userLocaleDirOverride))
        {
            return userLocaleDirOverride;
        }

        string globalized = ProjectSettings.GlobalizePath(UserLocaleResDir);
        return string.IsNullOrWhiteSpace(globalized) ? null : globalized;
    }
}
