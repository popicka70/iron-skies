using System;
using System.Collections.Generic;
using System.Globalization;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Mission;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;
using IronSkies.Game.Net;
using IronSkies.Game.UI;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class Launcher : Control
{
    private void BuildHostWeatherMapPanel()
    {
        _hostWeatherMapPanel = new PanelContainer
        {
            AnchorLeft = 1.0f,
            AnchorRight = 1.0f,
            AnchorTop = 0.5f,
            AnchorBottom = 0.5f,
            OffsetLeft = -428.0f,
            OffsetRight = -16.0f,
            OffsetTop = -205.0f,
            OffsetBottom = 205.0f,
            Visible = false,
        };
        _overlayPanels.Add(_hostWeatherMapPanel);
        AddChild(_hostWeatherMapPanel);

        var vbox = new VBoxContainer { SizeFlagsVertical = SizeFlags.ExpandFill };
        vbox.AddThemeConstantOverride("separation", 4);
        _hostWeatherMapPanel.AddChild(vbox);

        _hostWeatherMapHeader = new Label
        {
            Text = LocalizationService.Tr("weather.map.host_header"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        _hostWeatherMapHeader.AddThemeFontSizeOverride("font_size", 12);
        _hostWeatherMapHeader.AddThemeColorOverride("font_color", new Color(0.68f, 0.84f, 0.90f));
        vbox.AddChild(_hostWeatherMapHeader);

        BuildHostSituationControls(vbox);

        _hostWeatherMapPreview = new WeatherMapPreview
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        vbox.AddChild(_hostWeatherMapPreview);
    }

    private void RefreshWeatherPresets()
    {
        _weatherLoadResult = WeatherPresetDiscovery.Load();
        WeatherLibrary library = _weatherLoadResult.Library;
        string activeTheatre = GameSettings.Theatre;
        int? activeMonth = _selectedWeatherMonth >= 1 && _selectedWeatherMonth <= 12
            ? _selectedWeatherMonth
            : null;

        WeatherPreset[] visiblePresets = WeatherPresetHelper.FilterForTheatre(
            library.Presets,
            activeTheatre,
            activeMonth);

        _selectedWeather = ResolveSelectedWeatherForTheatre(library, activeTheatre, activeMonth, _selectedWeather);
        LaunchConfig.Weather = _selectedWeather;

        _selectedHostWeather = ResolveSelectedWeatherForTheatre(library, activeTheatre, activeMonth, _selectedHostWeather);

        _syncingWeatherPickers = true;
        try
        {
            PopulateMonthOption(_singleMonthOption, _selectedWeatherMonth);
            PopulateMonthOption(_hostMonthOption, _selectedWeatherMonth);
            PopulateWeatherOption(_singleWeatherOption, visiblePresets, _weatherLoadResult, _selectedWeather);
            PopulateWeatherOption(_hostWeatherOption, visiblePresets, _weatherLoadResult, _selectedHostWeather);
        }
        finally
        {
            _syncingWeatherPickers = false;
        }

        RefreshSingleWeatherSummary();
        UpdateWeatherOptionTooltip(_hostWeatherOption, _selectedHostWeather);
        RefreshHostWeatherMapPreview();
    }

    private string ResolveSelectedWeatherForTheatre(
        WeatherLibrary library,
        string activeTheatre,
        int? activeMonth,
        string current)
    {
        if (WeatherCode.IsCode(current))
        {
            return ValidSituation(current);
        }

        string baseId = PresetWeatherCode.TryParse(current, out PresetWeatherCode pre)
            ? pre.PresetId
            : current;
        string validBaseId = WeatherPresetHelper.ResolveValidForTheatre(
            library.Presets, activeTheatre, activeMonth, baseId).Name;
        return WithSeed(validBaseId);
    }

    private static void PopulateMonthOption(OptionButton? option, int selectedMonth)
    {
        if (option is null)
        {
            return;
        }

        option.Clear();
        int selectedIndex = 0;
        for (int m = 0; m <= 12; m++)
        {
            string label = LocalizedMonthName(m);
            option.AddItem(label);
            option.SetItemMetadata(m, m);
            if (m == selectedMonth)
            {
                selectedIndex = m;
            }
        }

        option.Selected = selectedIndex;
    }

    private static string LocalizedMonthName(int month)
    {
        string key = month is >= 1 and <= 12
            ? $"weather.month.{month:D2}"
            : "weather.month.all";
        return LocalizationService.Catalog.ContainsKey(key)
            ? LocalizationService.Tr(key)
            : WeatherPresetHelper.MonthEnglishName(month);
    }

    private void PopulateWeatherOption(
        OptionButton? option,
        IReadOnlyList<WeatherPreset> presets,
        WeatherLoadResult loadResult,
        string selectedName)
    {
        if (option is null)
        {
            return;
        }

        option.Clear();
        int first = AddSituations(option, selectedName, out int selectedIndex);
        string selectedPresetId = PresetWeatherCode.TryParse(selectedName, out PresetWeatherCode selectedPre)
            ? selectedPre.PresetId
            : selectedName;
        for (int k = 0; k < presets.Count; k++)
        {
            WeatherPreset preset = presets[k];
            int i = first + k;
            option.AddItem(LocalizedWeatherDisplayName(preset));
            option.SetItemMetadata(i, preset.Name);
            loadResult.PresetSources.TryGetValue(preset.Name, out string? sourcePath);
            option.SetItemTooltip(i, FormatLocalizedWeatherTooltip(preset, sourcePath));
            if (string.Equals(preset.Name, selectedPresetId, StringComparison.Ordinal))
            {
                selectedIndex = i;
            }
        }

        if (presets.Count > 0)
        {
            option.Selected = selectedIndex;
        }
    }

    private void RefreshSingleWeatherSummary()
    {
        if (_singleWeatherSummary is null || _weatherLoadResult is null)
        {
            return;
        }

        WeatherPreset preset = ResolveLauncherWeather(_selectedWeather);
        _singleWeatherSummary.Text = WeatherCode.IsCode(preset.Name) || PresetWeatherCode.IsCode(preset.Name)
            ? FormatWeatherOutlook(preset)
            : FormatLocalizedWeatherSummary(preset);
        UpdateWeatherOptionTooltip(_singleWeatherOption, _selectedWeather);
        RefreshSituationControls(preset);
        if (_singleWeatherMapPreview is not null)
        {
            _singleWeatherMapPreview.SetPreset(preset);
        }
    }

    private void RefreshHostWeatherMapPreview()
    {
        if (_hostWeatherMapPreview is null || _weatherLoadResult is null)
        {
            return;
        }

        _hostWeatherMapPreview.SetPreset(ResolveLauncherWeather(_selectedHostWeather));
        SyncHostSituationControls();
    }

    private void ApplyWeatherMapCliReviewOptions()
    {
        if (_singleWeatherMapPreview is null)
        {
            return;
        }

        string? layerArg = ReadOption("--weather-layer");
        if (!string.IsNullOrWhiteSpace(layerArg))
        {
            WeatherMapLayer layer = layerArg.Trim().ToLowerInvariant() switch
            {
                "clouds" or "cloud" => WeatherMapLayer.Clouds,
                "wind" => WeatherMapLayer.Wind,
                "temp" or "temperature" => WeatherMapLayer.Temperature,
                _ => WeatherMapLayer.Radar,
            };
            _singleWeatherMapPreview.SetLayer(layer);
        }

        string? hoverArg = ReadOption("--weather-hover");
        if (!string.IsNullOrWhiteSpace(hoverArg))
        {
            string[] parts = hoverArg.Split(',');
            if (parts.Length == 2
                && double.TryParse(parts[0], NumberStyles.Float, CultureInfo.InvariantCulture, out double lat)
                && double.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out double lon))
            {
                _singleWeatherMapPreview.SetPinnedProbe(lat, lon);
            }
        }

        string? hoursArg = ReadOption("--weather-preview-hours");
        if (!string.IsNullOrWhiteSpace(hoursArg)
            && double.TryParse(hoursArg, NumberStyles.Float, CultureInfo.InvariantCulture, out double previewHours))
        {
            _singleWeatherMapPreview.SetPreviewTimeHours(previewHours);
        }
    }

    private void UpdateWeatherOptionTooltip(OptionButton? option, string presetName)
    {
        if (option is null || _weatherLoadResult is null)
        {
            return;
        }

        if (WeatherCode.IsCode(presetName))
        {
            WeatherPreset made = ResolveLauncherWeather(presetName);
            option.TooltipText = $"{LocalizedSituationName(made)}\n{FormatWeatherOutlook(made)}\n{made.Name}";
            return;
        }

        if (PresetWeatherCode.TryParse(presetName, out PresetWeatherCode preCode))
        {
            WeatherPreset made = ResolveLauncherWeather(presetName);
            string modeLine = $"{LocalizationService.Tr("weather.tooltip.mode_semi_dynamic")} · {LocalizationService.Tr("weather.tooltip.seed", preCode.Seed.ToString(CultureInfo.InvariantCulture))}";
            string summaryPart = string.IsNullOrWhiteSpace(made.Summary) ? "" : $"\n{made.Summary}";
            option.TooltipText = $"{LocalizedSituationName(made)} ({modeLine}){summaryPart}\n{FormatWeatherOutlook(made)}\n{made.Name}";
            return;
        }

        if (!_weatherLoadResult.Library.TryResolve(presetName, out WeatherPreset preset))
        {
            preset = _weatherLoadResult.Library.Default;
        }

        _weatherLoadResult.PresetSources.TryGetValue(preset.Name, out string? sourcePath);
        option.TooltipText = FormatLocalizedWeatherTooltip(preset, sourcePath);
    }

    private static string LocalizedScenarioDisplayName(SingleMissionScenarioSpec spec)
    {
        string key = SingleMissionScenarioModel.GetDisplayNameKey(spec);
        return LocalizationService.Catalog.ContainsKey(key)
            ? LocalizationService.Tr(key)
            : spec.DisplayName;
    }

    private static string LocalizedScenarioSummary(SingleMissionScenarioSpec spec)
    {
        string key = SingleMissionScenarioModel.GetSummaryKey(spec);
        return LocalizationService.Catalog.ContainsKey(key)
            ? LocalizationService.Tr(key)
            : spec.Summary;
    }

    private static string LocalizedTimePresetDisplayName(TimeOfDayPreset preset)
    {
        string key = $"single.time_preset.{preset.Id}";
        return LocalizationService.Catalog.ContainsKey(key)
            ? LocalizationService.Tr(key)
            : preset.DisplayName;
    }

    private static string LocalizedWeatherDisplayName(WeatherPreset preset)
    {
        string key = $"weather.preset.{preset.Name}";
        return LocalizationService.Catalog.ContainsKey(key)
            ? LocalizationService.Tr(key)
            : preset.DisplayName;
    }

    private string LocalizedWeatherDisplayNameById(string weatherName)
    {
        if (WeatherCode.TryParse(weatherName, out WeatherCode code))
        {
            return LocalizedSituationName(code.Situation, code.Situation);
        }

        string lookupName = PresetWeatherCode.TryParse(weatherName, out PresetWeatherCode presetCode)
            ? presetCode.PresetId
            : weatherName;

        if (_weatherLoadResult is not null
            && _weatherLoadResult.Library.TryResolve(lookupName, out WeatherPreset preset))
        {
            return LocalizedWeatherDisplayName(preset);
        }

        string key = $"weather.preset.{lookupName}";
        return LocalizationService.Catalog.ContainsKey(key)
            ? LocalizationService.Tr(key)
            : lookupName;
    }

    private static string LocalizedTheatreName(string theatreId)
    {
        string key = $"theatre.{theatreId}";
        return LocalizationService.Catalog.ContainsKey(key)
            ? LocalizationService.Tr(key)
            : TheatreCatalog.Name(theatreId);
    }

    private static string LocalizedGraphicsQualityName(GraphicsQualityPreset preset) => preset switch
    {
        GraphicsQualityPreset.Low => LocalizationService.Tr("settings.graphics_quality.low"),
        GraphicsQualityPreset.Medium => LocalizationService.Tr("settings.graphics_quality.medium"),
        GraphicsQualityPreset.High => LocalizationService.Tr("settings.graphics_quality.high"),
        GraphicsQualityPreset.Ultra => LocalizationService.Tr("settings.graphics_quality.ultra"),
        _ => GraphicsQualityModel.DisplayName(preset),
    };

    private static string LocalizedKindGroupLabel(StartLocationKind kind) => kind switch
    {
        StartLocationKind.Airfield => LocalizationService.Tr("single.kind_group.airfield"),
        StartLocationKind.City => LocalizationService.Tr("single.kind_group.city"),
        StartLocationKind.Landmark => LocalizationService.Tr("single.kind_group.landmark"),
        StartLocationKind.Mountain => LocalizationService.Tr("single.kind_group.mountain"),
        _ => StartLocationCatalog.KindGroupLabel(kind),
    };

    private static string LocalizedKindSingularLabel(StartLocationKind kind) => kind switch
    {
        StartLocationKind.Airfield => LocalizationService.Tr("single.kind_singular.airfield"),
        StartLocationKind.City => LocalizationService.Tr("single.kind_singular.city"),
        StartLocationKind.Landmark => LocalizationService.Tr("single.kind_singular.landmark"),
        StartLocationKind.Mountain => LocalizationService.Tr("single.kind_singular.mountain"),
        _ => StartLocationCatalog.KindSingularLabel(kind),
    };

    private static string LocalizedDisabledReason(
        StartLocationEntry entry, StartLocationAvailability availability)
    {
        if (!TheatreCatalog.IsInstalled(StartLocationCatalog.EuropeLayerId))
        {
            return LocalizationService.Tr("single.disabled.europe_not_installed");
        }

        if (entry.GlobeOnly && !TheatreCatalog.IsGeodeticInstalled())
        {
            return LocalizationService.Tr("single.disabled.globe_not_installed");
        }

        if (entry.LayerId.Length > 0
            && !string.Equals(entry.LayerId, StartLocationCatalog.EuropeLayerId, StringComparison.Ordinal)
            && !TheatreCatalog.IsInstalled(entry.LayerId))
        {
            return LocalizationService.Tr("single.disabled.layer_not_installed", entry.LayerId);
        }

        if (entry.RegionId.Length > 0 && !TheatreCatalog.IsRegionInstalled(entry.RegionId))
        {
            return LocalizationService.Tr("single.disabled.region_not_installed", entry.RegionId);
        }

        return availability.DisabledReason ?? "";
    }

    private static string FormatLocalizedWeatherSummary(WeatherPreset preset)
    {
        var parts = new List<string>(5);
        double minWindKmh = preset.SurfaceWindSpeedMs * 3.6;
        double maxWindKmh = minWindKmh;
        double? minVisKm = preset.VisibilityKm;
        double? maxVisKm = preset.VisibilityKm;
        bool hasRain = preset.PrecipitationKind == PrecipitationKind.Rain && preset.PrecipitationIntensity > 0.0;
        bool hasSnow = preset.PrecipitationKind == PrecipitationKind.Snow && preset.PrecipitationIntensity > 0.0;
        bool hasStorm = preset.ThunderstormActivity > 0.0;

        for (int i = 0; i < preset.Regions.Count; i++)
        {
            WeatherRegion r = preset.Regions[i];
            double wKmh = r.SurfaceWindSpeedMs * 3.6;
            if (wKmh < minWindKmh) minWindKmh = wKmh;
            if (wKmh > maxWindKmh) maxWindKmh = wKmh;

            if (r.VisibilityKm is double rv)
            {
                minVisKm = minVisKm is double curMin ? Math.Min(curMin, rv) : rv;
                maxVisKm = maxVisKm is double curMax ? Math.Max(curMax, rv) : rv;
            }

            if (r.PrecipitationIntensity > 0.0)
            {
                if (r.ExplicitPrecipitationKind == PrecipitationKind.Snow
                    || (r.ExplicitPrecipitationKind is null && r.EffectiveFreezingLevelMslM <= 0.0))
                {
                    hasSnow = true;
                }
                else
                {
                    hasRain = true;
                }
            }

            if (r.ThunderstormActivity > 0.0)
            {
                hasStorm = true;
            }
        }

        if (maxWindKmh <= 0.05)
        {
            parts.Add(LocalizationService.Tr("weather.cond.calm"));
        }
        else if (Math.Abs(maxWindKmh - minWindKmh) < 1.0)
        {
            double wrapped = ((preset.SurfaceWindDirectionDeg % 360.0) + 360.0) % 360.0;
            string[] sectors = { "N", "NE", "E", "SE", "S", "SW", "W", "NW" };
            string dir = sectors[(int)Math.Floor((wrapped + 22.5) / 45.0) & 7];
            parts.Add(LocalizationService.Tr(
                "weather.cond.wind_dir",
                maxWindKmh.ToString("F0", CultureInfo.InvariantCulture),
                dir));
        }
        else
        {
            parts.Add(LocalizationService.Tr(
                "weather.cond.wind_range",
                minWindKmh.ToString("F0", CultureInfo.InvariantCulture),
                maxWindKmh.ToString("F0", CultureInfo.InvariantCulture)));
        }

        if (minVisKm is double vMin && maxVisKm is double vMax)
        {
            if (Math.Abs(vMax - vMin) < 0.5)
            {
                parts.Add(LocalizationService.Tr(
                    "weather.cond.vis_km",
                    vMin.ToString("0.#", CultureInfo.InvariantCulture)));
            }
            else
            {
                parts.Add(LocalizationService.Tr(
                    "weather.cond.vis_range_km",
                    vMin.ToString("0.#", CultureInfo.InvariantCulture),
                    vMax.ToString("0.#", CultureInfo.InvariantCulture)));
            }
        }
        else
        {
            parts.Add(LocalizationService.Tr("weather.cond.vis_alt"));
        }

        if (hasRain && hasSnow)
        {
            parts.Add(LocalizationService.Tr("weather.cond.rain_snow"));
        }
        else if (hasSnow)
        {
            parts.Add(LocalizationService.Tr("weather.cond.snow"));
        }
        else if (hasRain)
        {
            parts.Add(LocalizationService.Tr("weather.cond.rain"));
        }

        if (hasStorm)
        {
            parts.Add(LocalizationService.Tr("weather.cond.storms"));
        }

        if (preset.Regions.Count > 0)
        {
            parts.Add(preset.Regions.Count == 1
                ? LocalizationService.Tr("weather.cond.region_one")
                : LocalizationService.Tr("weather.cond.regions_many", preset.Regions.Count));
        }

        return string.Join(" · ", parts);
    }

    private static string FormatLocalizedWeatherTooltip(WeatherPreset preset, string? sourcePath = null)
    {
        var sb = new System.Text.StringBuilder();
        string displayName = LocalizedWeatherDisplayName(preset);
        sb.Append(displayName);
        if (!string.Equals(displayName, preset.Name, StringComparison.Ordinal))
        {
            sb.Append(" (").Append(preset.Name).Append(')');
        }

        if (!string.IsNullOrWhiteSpace(preset.Summary))
        {
            sb.AppendLine().Append(preset.Summary);
        }

        sb.AppendLine().Append(FormatLocalizedWeatherSummary(preset));
        if (!string.IsNullOrWhiteSpace(preset.Season))
        {
            sb.Append(" · ").Append(LocalizationService.Tr("weather.tooltip.season", preset.Season));
        }

        if (!string.IsNullOrWhiteSpace(sourcePath))
        {
            sb.AppendLine().Append(LocalizationService.Tr("weather.tooltip.source", sourcePath));
        }

        return sb.ToString();
    }

}
