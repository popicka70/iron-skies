using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.Game.UI;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>Choice and preview of generated weather (spec 0085).</summary>
public sealed partial class Launcher
{
    private static readonly string[] CompassPoints = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];

    private WeatherLayerDiagram _weatherLayers = null!;
    private HBoxContainer _situationRow = null!;
    private Button _newWeatherButton = null!;
    private CheckButton _changingWeatherCheck = null!;
    private ulong _weatherSeed = WeatherSituations.NewSeed();
    private bool _weatherConstant;
    private (string Code, double Hours, string Place, WeatherPreset Preset)? _madeWeather;

    /// <summary>Month for generated weather; "all months" stands for June, as for the maps.</summary>
    private int SituationMonth =>
        _selectedWeatherMonth is >= 1 and <= 12 ? _selectedWeatherMonth : WeatherPresetHelper.DefaultContinentalMonth;

    private void BuildSituationControls(VBoxContainer box)
    {
        _situationRow = new HBoxContainer();
        _situationRow.AddThemeConstantOverride("separation", 6);
        box.AddChild(_situationRow);
        _newWeatherButton = new Button { CustomMinimumSize = new Vector2(0.0f, 26.0f) };
        _newWeatherButton.AddThemeFontSizeOverride("font_size", 12);
        _newWeatherButton.Pressed += () =>
        {
            _weatherSeed = WeatherSituations.NewSeed();
            ApplySituationSettings(persist: true);
        };
        _situationRow.AddChild(_newWeatherButton);
        _changingWeatherCheck = new CheckButton { ButtonPressed = !_weatherConstant };
        _changingWeatherCheck.AddThemeFontSizeOverride("font_size", 12);
        _changingWeatherCheck.Toggled += pressed =>
        {
            if (_syncingWeatherPickers || _syncingSinglePlayer)
            {
                return;
            }

            _weatherConstant = !pressed;
            ApplySituationSettings(persist: true);
        };
        _situationRow.AddChild(_changingWeatherCheck);
        LocalizeSituationControls();
    }

    private void LocalizeSituationControls()
    {
        if (_newWeatherButton is not null)
        {
            _newWeatherButton.Text = LocalizationService.Tr("weather.choice.reroll");
            _changingWeatherCheck.Text = LocalizationService.Tr("weather.choice.changing");
            _weatherLayers?.QueueRedraw();
        }
    }

    // The seed, the month and the switch for change apply to both the own flight and the hosted game.
    private void ApplySituationSettings(bool persist = false)
    {
        _selectedWeather = WithSeed(_selectedWeather);
        _selectedHostWeather = WithSeed(_selectedHostWeather);
        LaunchConfig.Weather = _selectedWeather;
        if (persist)
        {
            SaveSinglePlayerSettings();
        }
        RefreshSingleWeatherSummary();
        RefreshSinglePlayerSummary();
        UpdateWeatherOptionTooltip(_hostWeatherOption, _selectedHostWeather);
        RefreshHostWeatherMapPreview();
    }

    private string WithSeed(string weather) =>
        WeatherCode.TryParse(weather, out WeatherCode code)
            ? new WeatherCode(code.Situation, _weatherSeed, _weatherConstant, SituationMonth).ToString()
            : weather;

    /// <summary>The code with the settings of the launcher, or typical weather when the month does not allow it.</summary>
    private string ValidSituation(string weather)
    {
        if (!WeatherCode.TryParse(weather, out WeatherCode code))
        {
            return WithSeed(WeatherCode.Prefix + WeatherCode.Typical);
        }

        if (weather == ReadOption("--weather") && code.Seed != _weatherSeed)
        {
            (_weatherSeed, _weatherConstant) = (code.Seed, code.Constant);
            _changingWeatherCheck?.SetPressedNoSignal(!_weatherConstant);
        }

        foreach (WeatherSituation situation in PossibleSituations())
        {
            if (situation.Id == code.Situation)
            {
                return WithSeed(weather);
            }
        }

        return WithSeed(WeatherCode.Prefix + WeatherCode.Typical);
    }

    private List<WeatherSituation> PossibleSituations()
    {
        (double lat, double lon) = SituationPlace();
        ClimateNormal normal = WeatherSituations.Generator.Climate.At(lat, lon, SituationMonth);
        var possible = new List<WeatherSituation>();
        foreach (WeatherSituation situation in WeatherSituations.Generator.Situations)
        {
            bool here = situation.Zones.Count == 0
                || (situation.Zones.TryGetValue(normal.Zone, out double share) ? share : situation.Zones.GetValueOrDefault("*")) > 0.0;
            if (here && situation.Months[SituationMonth - 1] > 0.0 && WeatherSituations.Generator.IsPossible(situation, in normal))
            {
                possible.Add(situation);
            }
        }

        possible.Sort((a, b) => string.Compare(
            LocalizedSituationName(a.Id, a.DisplayName), LocalizedSituationName(b.Id, b.DisplayName), StringComparison.CurrentCulture));
        return possible;
    }

    /// <summary>Adds the entries before the fixed presets. Returns the index of the next free entry.</summary>
    private int AddSituations(OptionButton option, string selected, out int selectedIndex)
    {
        WeatherCode.TryParse(selected, out WeatherCode code);
        int index = 0, chosen = 0;
        void Add(string id, string name)
        {
            option.AddItem(LocalizedSituationName(id, name));
            option.SetItemMetadata(index, WeatherCode.Prefix + id);
            chosen = id == code.Situation ? index : chosen;
            index++;
        }

        void Header(string key)
        {
            option.AddSeparator(LocalizationService.Tr(key));
            index++;
        }

        Add(WeatherCode.Typical, WeatherCode.Typical);
        Header("weather.choice.situations");
        foreach (WeatherSituation situation in PossibleSituations())
        {
            Add(situation.Id, situation.DisplayName);
        }

        Header("weather.choice.presets");
        selectedIndex = chosen;
        return index;
    }

    private (double LatDeg, double LonDeg) SituationPlace() =>
        TheatreCatalog.FindStartLocation(_selectedStartId) is { } start
            ? (start.Latitude, start.Longitude)
            : WeatherSituations.StartPlace(ReadOption);

    /// <summary>The preset or the generated weather behind a choice; the last generated one is kept.</summary>
    private WeatherPreset ResolveLauncherWeather(string weather)
    {
        if (!WeatherCode.TryParse(weather, out WeatherCode code))
        {
            return _weatherLoadResult!.Library.TryResolve(weather, out WeatherPreset preset)
                ? preset
                : _weatherLoadResult.Library.Default;
        }

        if (_madeWeather is { } last && last.Code == weather && last.Hours == _selectedTimeOfDayHours && last.Place == _selectedStartId)
        {
            return last.Preset;
        }

        (double lat, double lon) = SituationPlace();
        WeatherPreset made;
        try
        {
            made = WeatherSituations.Generator.Generate(
                code, new WeatherRequest(lat, lon, WeatherRequest.MiddleOf(SituationMonth), _selectedTimeOfDayHours));
        }
        catch (ArgumentException error)
        {
            GD.PushWarning($"[weather] {error.Message}");
            return _weatherLoadResult!.Library.Default;
        }

        _madeWeather = (weather, _selectedTimeOfDayHours, _selectedStartId, made);
        return made;
    }

    private void RefreshSituationControls(WeatherPreset preset)
    {
        if (_situationRow is null)
        {
            return;
        }

        _situationRow.Modulate = WeatherCode.IsCode(_selectedWeather) ? Colors.White : new Color(1.0f, 1.0f, 1.0f, 0.35f);
        _newWeatherButton.Disabled = _changingWeatherCheck.Disabled = !WeatherCode.IsCode(_selectedWeather);
        (double lat, double lon) = SituationPlace();
        _weatherLayers?.Show(preset, lat, lon);
    }

    private static string LocalizedSituationName(WeatherPreset preset) =>
        WeatherCode.TryParse(preset.Name, out WeatherCode code)
            ? LocalizedSituationName(code.Situation, preset.DisplayName)
            : LocalizedWeatherDisplayName(preset);

    private static string LocalizedSituationName(string id, string displayName)
    {
        string key = $"weather.situation.{id}";
        return LocalizationService.Catalog.ContainsKey(key) ? LocalizationService.Tr(key) : displayName;
    }

    /// <summary>Kind of weather, clouds, visibility, wind, icing and what comes next.</summary>
    private string FormatWeatherOutlook(WeatherPreset preset)
    {
        (double lat, double lon) = SituationPlace();
        WeatherOutlook now = WeatherOutlook.Of(preset, lat, lon);
        static string Height(double metres) => (Math.Round(metres / 50.0) * 50.0).ToString("0", CultureInfo.InvariantCulture);
        var parts = new List<string>(8)
        {
            LocalizedSituationName(preset),
            now.CloudBaseM is { } bottom && now.CloudTopM is { } top
                ? LocalizationService.Tr("weather.brief.clouds", Height(bottom), Height(top))
                : LocalizationService.Tr("weather.brief.no_clouds"),
        };
        if (now.VisibilityKm is { } km)
        {
            parts.Add(LocalizationService.Tr("weather.cond.vis_km", km.ToString(km < 10.0 ? "0.#" : "0", CultureInfo.InvariantCulture)));
        }

        parts.Add(LocalizationService.Tr(
            "weather.cond.wind_dir", (now.WindSpeedMs * 3.6).ToString("F0", CultureInfo.InvariantCulture),
            CompassPoints[(int)Math.Floor((now.WindFromDeg + 22.5) / 45.0) & 7]));
        if (now.Rain || now.Snow)
        {
            parts.Add(LocalizationService.Tr(now.Snow ? "weather.cond.snow" : "weather.cond.rain"));
        }

        if (now.Storms)
        {
            parts.Add(LocalizationService.Tr("weather.cond.storms"));
        }

        parts.Add(LocalizationService.Tr("weather.brief.icing", Height(now.FreezingLevelM)));
        parts.Add(LocalizationService.Tr(now.Trend switch
        {
            WeatherTrend.MoreCloud => "weather.trend.more_cloud",
            WeatherTrend.LessCloud => "weather.trend.less_cloud",
            WeatherTrend.RainComing => "weather.trend.rain_coming",
            WeatherTrend.StormsComing => "weather.trend.storms_coming",
            WeatherTrend.FogClearing => "weather.trend.fog_clearing",
            WeatherTrend.RainEnding => "weather.trend.rain_ending",
            _ => "weather.trend.steady",
        }));
        return string.Join(" · ", parts);
    }
}
