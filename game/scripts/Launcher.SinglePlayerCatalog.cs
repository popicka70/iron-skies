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
    private void PopulateSingleMissionDateOptions()
    {
        if (_singleDateOption is null)
        {
            return;
        }

        string targetDate = _selectedMissionDate?.ToIsoString() ?? "";
        _singleDateOption.Clear();
        (string Key, string DateText)[] presets =
        {
            ("single.date.all", ""),
            ("single.date.bob", "1940-08-15"),
            ("single.date.barbarossa", "1941-06-22"),
            ("single.date.alamein", "1942-10-23"),
            ("single.date.sicily_kursk", "1943-07-10"),
            ("single.date.normandy", "1944-06-20"),
            ("single.date.endgame", "1945-04-15"),
        };
        int selectedIndex = 0;
        for (int i = 0; i < presets.Length; i++)
        {
            _singleDateOption.AddItem(LocalizationService.Tr(presets[i].Key));
            _singleDateOption.SetItemMetadata(i, presets[i].DateText);
            if (string.Equals(presets[i].DateText, targetDate, StringComparison.Ordinal))
            {
                selectedIndex = i;
            }
        }

        _singleDateOption.Select(selectedIndex);
    }

    private void OnSingleMissionDateSelected(long index)
    {
        if (_syncingSinglePlayer || _singleDateOption is null || index < 0 || index >= _singleDateOption.ItemCount)
        {
            return;
        }

        string raw = _singleDateOption.GetItemMetadata((int)index).AsString();
        _selectedMissionDate = !string.IsNullOrEmpty(raw) && MissionDate.TryParse(raw, out MissionDate parsed)
            ? parsed
            : null;
        SaveSinglePlayerSettings();
        PopulateCountryList();
        if (!string.IsNullOrWhiteSpace(_singleSearch.Text))
        {
            PopulateSearchResults(_singleSearch.Text);
        }
        else
        {
            PopulateLocationsForCountry(_selectedCountry);
        }
    }

    private void PopulateCountryList()
    {
        _countryList.Clear();
        IReadOnlyList<StartLocationEntry> all = TheatreCatalog.StartLocationsForDate(_selectedMissionDate);
        string[] countries = StartLocationCatalog.Countries(all);
        var counts = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
        for (int i = 0; i < all.Count; i++)
        {
            string c = all[i].Country;
            counts[c] = counts.TryGetValue(c, out int n) ? n + 1 : 1;
        }

        int selectedIdx = 0;
        for (int i = 0; i < countries.Length; i++)
        {
            string country = countries[i];
            string displayCountry = LocalizationService.CountryDisplayName(country);
            int idx = _countryList.AddItem($"{displayCountry} ({counts[country]})");
            _countryList.SetItemMetadata(idx, country);
            if (string.Equals(country, _selectedCountry, StringComparison.OrdinalIgnoreCase))
            {
                selectedIdx = idx;
            }
        }

        if (_countryList.ItemCount > 0)
        {
            _countryList.Select(selectedIdx);
            _countryList.EnsureCurrentIsVisible();
            _selectedCountry = _countryList.GetItemMetadata(selectedIdx).AsString();
        }
    }

    private void SelectCountryByName(string country)
    {
        for (int i = 0; i < _countryList.ItemCount; i++)
        {
            string name = _countryList.GetItemMetadata(i).AsString();
            if (string.Equals(name, country, StringComparison.OrdinalIgnoreCase))
            {
                _countryList.Select(i);
                _countryList.EnsureCurrentIsVisible();
                OnCountrySelected(i);
                return;
            }
        }
    }

    private void OnCountrySelected(long index)
    {
        if (index < 0 || index >= _countryList.ItemCount)
        {
            return;
        }

        _selectedCountry = _countryList.GetItemMetadata((int)index).AsString();
        PopulateLocationsForCountry(_selectedCountry);
    }

    private void OnSingleSearchChanged(string query)
    {
        bool searching = !string.IsNullOrWhiteSpace(query);
        _singleSearchClear.Visible = searching;
        _singleCountryPane.Visible = !searching;
        if (searching)
        {
            PopulateSearchResults(query);
        }
        else
        {
            PopulateLocationsForCountry(_selectedCountry);
        }
    }

    private void PopulateLocationsForCountry(string country)
    {
        _locationList.Clear();
        StartLocationEntry[] entries = StartLocationCatalog.ForCountry(
            TheatreCatalog.StartLocationsForDate(_selectedMissionDate), country);
        string displayCountry = LocalizationService.CountryDisplayName(country);
        _locationHeader.Text = LocalizationService.Tr(
            "single.locations_country_count",
            displayCountry.ToUpperInvariant(),
            entries.Length);

        var counts = new Dictionary<StartLocationKind, int>();
        foreach (StartLocationEntry entry in entries)
        {
            counts[entry.Kind] = counts.TryGetValue(entry.Kind, out int n) ? n + 1 : 1;
        }

        StartLocationKind? currentKind = null;
        int rememberIdx = -1;
        int firstSelectableIdx = -1;
        string rememberedId = _selectedStartId;

        foreach (StartLocationEntry entry in entries)
        {
            if (currentKind != entry.Kind)
            {
                currentKind = entry.Kind;
                string header =
                    $"── {LocalizedKindGroupLabel(entry.Kind).ToUpperInvariant()} " +
                    $"({counts[entry.Kind]}) ──";
                int headerIdx = _locationList.AddItem(header, selectable: false);
                _locationList.SetItemCustomFgColor(headerIdx, new Color(0.62f, 0.78f, 0.68f));
                _locationList.SetItemMetadata(headerIdx, "");
            }

            int idx = AddLocationListItem(entry, includeCountry: false, rememberedId);
            if (entry.Id == _selectedStartId || (rememberIdx < 0 && entry.Id == rememberedId))
            {
                rememberIdx = idx;
            }

            if (firstSelectableIdx < 0 && !_locationList.IsItemDisabled(idx))
            {
                firstSelectableIdx = idx;
            }
        }

        SelectLocationIndex(rememberIdx >= 0 ? rememberIdx : firstSelectableIdx);
    }

    private void PopulateSearchResults(string query)
    {
        _locationList.Clear();
        IReadOnlyList<StartLocationEntry> pool = TheatreCatalog.StartLocationsForDate(_selectedMissionDate);
        StartLocationEntry[] matches = StartLocationCatalog.Search(pool, query);
        // Also match against localized country display names (e.g. searching in Russian/German/Polish).
        string trimmedQuery = query.Trim();
        if (trimmedQuery.Length > 0)
        {
            var seenIds = new HashSet<string>(matches.Length, StringComparer.Ordinal);
            var combined = new List<StartLocationEntry>(matches.Length);
            for (int i = 0; i < matches.Length; i++)
            {
                if (seenIds.Add(matches[i].Id))
                {
                    combined.Add(matches[i]);
                }
            }

            string[] tokens = trimmedQuery.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
            for (int i = 0; i < pool.Count; i++)
            {
                StartLocationEntry entry = pool[i];
                if (seenIds.Contains(entry.Id))
                {
                    continue;
                }

                string locCountry = LocalizationService.CountryDisplayName(entry.Country);
                string locKindGroup = LocalizedKindGroupLabel(entry.Kind);
                string locKindSingle = LocalizedKindSingularLabel(entry.Kind);
                bool allMatch = true;
                for (int t = 0; t < tokens.Length; t++)
                {
                    string tok = tokens[t];
                    bool hit = locCountry.Contains(tok, StringComparison.OrdinalIgnoreCase)
                        || locKindGroup.Contains(tok, StringComparison.OrdinalIgnoreCase)
                        || locKindSingle.Contains(tok, StringComparison.OrdinalIgnoreCase)
                        || entry.Label.Contains(tok, StringComparison.OrdinalIgnoreCase)
                        || entry.Country.Contains(tok, StringComparison.OrdinalIgnoreCase)
                        || entry.Id.Contains(tok, StringComparison.OrdinalIgnoreCase);
                    if (!hit)
                    {
                        allMatch = false;
                        break;
                    }
                }

                if (allMatch && seenIds.Add(entry.Id))
                {
                    combined.Add(entry);
                }
            }

            matches = combined.ToArray();
        }

        _locationHeader.Text = LocalizationService.Tr(
            "single.search_results_header",
            matches.Length,
            trimmedQuery);

        if (matches.Length == 0)
        {
            int emptyIdx = _locationList.AddItem(
                LocalizationService.Tr("single.search_no_matches"),
                selectable: false);
            _locationList.SetItemCustomFgColor(emptyIdx, new Color(0.65f, 0.68f, 0.66f));
            _locationList.SetItemMetadata(emptyIdx, "");
            UpdateLocationDetail(null);
            return;
        }

        int rememberIdx = -1;
        int firstSelectableIdx = -1;
        string rememberedId = _selectedStartId;
        foreach (StartLocationEntry entry in matches)
        {
            int idx = AddLocationListItem(entry, includeCountry: true, rememberedId);
            if (entry.Id == _selectedStartId)
            {
                rememberIdx = idx;
            }

            if (firstSelectableIdx < 0 && !_locationList.IsItemDisabled(idx))
            {
                firstSelectableIdx = idx;
            }
        }

        SelectLocationIndex(rememberIdx >= 0 ? rememberIdx : firstSelectableIdx);
    }

    private int AddLocationListItem(
        StartLocationEntry entry, bool includeCountry, string rememberedId)
    {
        StartLocationAvailability availability = TheatreCatalog.CheckStartAvailability(entry);
        string displayCountry = LocalizationService.CountryDisplayName(entry.Country);
        string text = includeCountry
            ? $"{entry.Label}  ·  {displayCountry} ({LocalizedKindSingularLabel(entry.Kind)})"
            : entry.Label;
        if (entry.GlobeOnly)
        {
            text += $"  {LocalizationService.Tr("single.tag_globe")}";
        }

        if (entry.Id == rememberedId)
        {
            text += $"  {LocalizationService.Tr("single.tag_current")}";
        }

        if (!availability.Available)
        {
            text += $"  — {LocalizedDisabledReason(entry, availability)}";
        }

        int idx = _locationList.AddItem(text);
        _locationList.SetItemMetadata(idx, entry.Id);
        if (!availability.Available)
        {
            _locationList.SetItemDisabled(idx, true);
            _locationList.SetItemCustomFgColor(idx, new Color(0.52f, 0.56f, 0.54f));
        }
        else if (entry.Id == rememberedId)
        {
            _locationList.SetItemCustomFgColor(idx, new Color(0.84f, 0.96f, 0.78f));
        }
        else if (entry.GlobeOnly)
        {
            _locationList.SetItemCustomFgColor(idx, new Color(0.76f, 0.88f, 0.96f));
        }

        return idx;
    }

    private void SelectLocationIndex(int index)
    {
        if (index < 0 || index >= _locationList.ItemCount)
        {
            UpdateLocationDetail(null);
            return;
        }

        _locationList.Select(index);
        _locationList.EnsureCurrentIsVisible();
        OnLocationSelected(index);
    }

    private void FocusFirstSelectableLocation()
    {
        if (_locationList.ItemCount == 0)
        {
            return;
        }

        int[] selected = _locationList.GetSelectedItems();
        if (selected.Length == 0)
        {
            for (int i = 0; i < _locationList.ItemCount; i++)
            {
                if (_locationList.IsItemSelectable(i) && !_locationList.IsItemDisabled(i))
                {
                    SelectLocationIndex(i);
                    break;
                }
            }
        }

        _locationList.GrabFocus();
    }

    private void OnLocationSelected(long index)
    {
        if (index < 0 || index >= _locationList.ItemCount)
        {
            UpdateLocationDetail(null);
            return;
        }

        string id = _locationList.GetItemMetadata((int)index).AsString();
        StartLocationEntry? entry = TheatreCatalog.FindStartLocation(id);
        double? previousLonDeg = TheatreCatalog.FindStartLocation(_selectedStartId)?.Longitude;
        if (entry is not null)
        {
            _selectedStartId = entry.Id;
            OnMissionPlaceOrMonthChanged(previousLonDeg);
            SaveSinglePlayerSettings();
        }

        SyncSingleAlternativeSelection();
        UpdateLocationDetail(entry);
        UpdateWeatherDialogLocationBanner();
        RefreshSingleWeatherSummary();
        RefreshSinglePlayerSummary();
    }

    private void UpdateLocationDetail(StartLocationEntry? entry)
    {
        if (entry is null)
        {
            _locationDetail.Text = LocalizationService.Tr("single.detail_select_prompt");
            _locationDetail.AddThemeColorOverride("font_color", new Color(0.70f, 0.75f, 0.72f));
            _singleFlyButton.Disabled = true;
            _singleFlyButton.Text = LocalizationService.Tr("single.fly");
            return;
        }

        StartLocationAvailability availability = TheatreCatalog.CheckStartAvailability(entry);
        string latDir = entry.Latitude >= 0 ? "N" : "S";
        string lonDir = entry.Longitude >= 0 ? "E" : "W";
        bool effectiveAirborne = SinglePlayerMissionSettingsModel.IsEffectivelyAirborne(
            entry, _selectedStartAltitudeM);
        double effectiveAltM = SinglePlayerMissionSettingsModel.ResolveDisplayAltitudeAglMeters(
            entry, _selectedStartAltitudeM);
        string altText = effectiveAirborne
            ? LocalizationService.Tr(
                "single.detail_airborne",
                effectiveAltM.ToString("0", CultureInfo.InvariantCulture),
                entry.HeadingDegrees.ToString("000", CultureInfo.InvariantCulture))
            : LocalizationService.Tr("single.detail_runway_start");
        string modeText = TheatreCatalog.IsUniversalGlobe(GameSettings.Theatre)
            ? LocalizedTheatreName(TheatreCatalog.EarthGlobeId)
            : entry.GlobeOnly
                ? LocalizationService.Tr("single.detail_globe_auto")
                : entry.RequiresEurope
                    ? LocalizationService.Tr("single.detail_europe_theatre")
                    : LocalizedTheatreName(GameSettings.Theatre);

        if (!availability.Available)
        {
            _locationDetail.Text = LocalizationService.TrFormat(
                "single.detail_unavailable",
                entry.Label,
                LocalizationService.CountryDisplayName(entry.Country),
                LocalizedDisabledReason(entry, availability));
            _locationDetail.AddThemeColorOverride("font_color", new Color(0.92f, 0.72f, 0.45f));
            _singleFlyButton.Disabled = true;
            _singleFlyButton.Text = LocalizationService.Tr("single.unavailable");
            return;
        }

        _locationDetail.Text =
            $"{entry.Label} · {LocalizationService.CountryDisplayName(entry.Country)} · {Math.Abs(entry.Latitude):F2}°{latDir}, " +
            $"{Math.Abs(entry.Longitude):F2}°{lonDir} · {altText} · {modeText}";
        _singleWeatherMapPreview?.SetSpawnLocation(entry.Latitude, entry.Longitude, entry.Label);
        _locationDetail.AddThemeColorOverride(
            "font_color",
            entry.GlobeOnly
                ? new Color(0.74f, 0.88f, 0.96f)
                : new Color(0.74f, 0.85f, 0.76f));
        _singleFlyButton.Disabled = false;
        SingleMissionScenarioSpec activeScenario = SingleMissionScenarioModel.Resolve(_selectedScenarioId);
        if (activeScenario.Id == SingleMissionScenarioId.FreeFlight)
        {
            _singleFlyButton.Text = entry.GlobeOnly
                ? LocalizationService.Tr("single.fly_from_globe", entry.Label)
                : LocalizationService.Tr("single.fly_from", entry.Label);
        }
        else
        {
            string scenarioName = LocalizedScenarioDisplayName(activeScenario);
            _singleFlyButton.Text = entry.GlobeOnly
                ? LocalizationService.Tr("single.fly_scenario_globe", scenarioName)
                : LocalizationService.Tr("single.fly_scenario", scenarioName);
        }
    }

    private void PopulateSingleTimeOptions()
    {
        if (_singleTimeOption is null)
        {
            return;
        }

        _singleTimeOption.Clear();
        for (int i = 0; i < TimeOfDayModel.Presets.Length; i++)
        {
            TimeOfDayPreset preset = TimeOfDayModel.Presets[i];
            _singleTimeOption.AddItem(LocalizedTimePresetDisplayName(preset));
            _singleTimeOption.SetItemMetadata(i, preset.Id);
        }

        int customIdx = _singleTimeOption.ItemCount;
        _singleTimeOption.AddItem(LocalizationService.Tr("single.time_custom"));
        _singleTimeOption.SetItemMetadata(customIdx, "");
    }

    private void SyncSingleTimePicker()
    {
        if (_singleTimeOption is null || _singleTimeSpin is null)
        {
            return;
        }

        (double lat, double lon) = SituationPlace();
        double offset = TimeOfDayModel.LocalTimeOffsetHours(lon);
        double localHours = TimeOfDayModel.UtcToLocalHours(_selectedTimeOfDayHours, offset);
        double displayHours = _selectedTimeReference == TimeReferenceMode.Utc
            ? TimeOfDayModel.WrapHours24(_selectedTimeOfDayHours)
            : localHours;
        int dayOfYear = WeatherRequest.MiddleOf(SituationMonth);

        _syncingTimePicker = true;
        try
        {
            _singleTimeSpin.Value = TimeOfDayModel.RoundHalfHour(displayHours);
            if (_singleTimeLocalButton is not null)
            {
                _singleTimeLocalButton.SetPressedNoSignal(_selectedTimeReference == TimeReferenceMode.Local);
            }

            if (_singleTimeUtcButton is not null)
            {
                _singleTimeUtcButton.SetPressedNoSignal(_selectedTimeReference == TimeReferenceMode.Utc);
            }

            int presetIdx = -1;
            if (!string.IsNullOrEmpty(_selectedTimePresetId))
            {
                for (int i = 0; i < TimeOfDayModel.Presets.Length; i++)
                {
                    if (string.Equals(TimeOfDayModel.Presets[i].Id, _selectedTimePresetId, StringComparison.OrdinalIgnoreCase))
                    {
                        presetIdx = i;
                        break;
                    }
                }
            }

            if (presetIdx < 0)
            {
                presetIdx = TimeOfDayModel.FindLocalPresetIndex(localHours, lat, lon, dayOfYear);
            }

            _singleTimeOption.Selected = presetIdx >= 0
                ? presetIdx
                : _singleTimeOption.ItemCount - 1;

            if (_singleTimeDualLabel is not null)
            {
                _singleTimeDualLabel.Text = TimeOfDayModel.FormatDualTime(
                    _selectedTimeOfDayHours, lon, _selectedTimeReference);
            }
        }
        finally
        {
            _syncingTimePicker = false;
        }
    }

    private void OnMissionPlaceOrMonthChanged(double? previousLonDeg = null)
    {
        (double lat, double lon) = SituationPlace();
        int dayOfYear = WeatherRequest.MiddleOf(SituationMonth);
        if (!string.IsNullOrEmpty(_selectedTimePresetId))
        {
            _selectedTimeOfDayHours = TimeOfDayModel.ResolvePresetUtcHours(
                _selectedTimePresetId, lat, lon, dayOfYear);
        }
        else if (_selectedTimeReference == TimeReferenceMode.Local && previousLonDeg.HasValue)
        {
            double prevOffset = TimeOfDayModel.LocalTimeOffsetHours(previousLonDeg.Value);
            double localHours = TimeOfDayModel.UtcToLocalHours(_selectedTimeOfDayHours, prevOffset);
            double newOffset = TimeOfDayModel.LocalTimeOffsetHours(lon);
            _selectedTimeOfDayHours = TimeOfDayModel.LocalToUtcHours(localHours, newOffset);
        }

        LaunchConfig.TimeOfDayUtcHours = _selectedTimeOfDayHours;
        PopulateSingleTimeOptions();
        SyncSingleTimePicker();
    }

    private string FormatMissionTimeSummary()
    {
        (_, double lon) = SituationPlace();
        return TimeOfDayModel.FormatDualTime(_selectedTimeOfDayHours, lon, _selectedTimeReference);
    }

    private void PopulateSingleScenarioOptions()
    {
        if (_singleScenarioOption is null)
        {
            return;
        }

        _singleScenarioOption.Clear();
        for (int i = 0; i < SingleMissionScenarioModel.All.Length; i++)
        {
            SingleMissionScenarioSpec spec = SingleMissionScenarioModel.All[i];
            _singleScenarioOption.AddItem(LocalizedScenarioDisplayName(spec));
            _singleScenarioOption.SetItemMetadata(i, spec.Key);
        }
    }

    private void PopulateSingleAlternativeOptions(SingleMissionScenarioSpec spec)
    {
        if (_singleAlternativeOption is null)
        {
            return;
        }

        _singleAlternativeOption.Clear();
        for (int i = 0; i < spec.Alternatives.Length; i++)
        {
            ScenarioAlternative alt = spec.Alternatives[i];
            _singleAlternativeOption.AddItem(alt.Label);
            _singleAlternativeOption.SetItemMetadata(i, alt.StartLocationId);
        }

        int customIdx = _singleAlternativeOption.ItemCount;
        _singleAlternativeOption.AddItem(LocalizationService.Tr("single.alternative_custom"));
        _singleAlternativeOption.SetItemMetadata(customIdx, "");
    }

    private void SyncSingleAlternativeSelection()
    {
        if (_singleAlternativeOption is null)
        {
            return;
        }

        SingleMissionScenarioSpec spec = SingleMissionScenarioModel.Resolve(_selectedScenarioId);
        _syncingScenarioPickers = true;
        try
        {
            int altIdx = SingleMissionScenarioModel.FindAlternativeIndex(spec, _selectedStartId);
            _singleAlternativeOption.Selected = altIdx >= 0
                ? altIdx
                : _singleAlternativeOption.ItemCount - 1;
        }
        finally
        {
            _syncingScenarioPickers = false;
        }
    }

    private void SyncSingleScenarioPickers()
    {
        if (_singleScenarioOption is null || _singleAlternativeOption is null)
        {
            return;
        }

        SingleMissionScenarioSpec spec = SingleMissionScenarioModel.Resolve(_selectedScenarioId);
        _selectedScenarioId = spec.Key;
        _syncingScenarioPickers = true;
        try
        {
            for (int i = 0; i < _singleScenarioOption.ItemCount; i++)
            {
                if (string.Equals(_singleScenarioOption.GetItemMetadata(i).AsString(), spec.Key, StringComparison.OrdinalIgnoreCase))
                {
                    _singleScenarioOption.Selected = i;
                    break;
                }
            }

            PopulateSingleAlternativeOptions(spec);
            int altIdx = SingleMissionScenarioModel.FindAlternativeIndex(spec, _selectedStartId);
            _singleAlternativeOption.Selected = altIdx >= 0
                ? altIdx
                : _singleAlternativeOption.ItemCount - 1;
        }
        finally
        {
            _syncingScenarioPickers = false;
        }

        if (_singleScenarioSummary is not null)
        {
            _singleScenarioSummary.Text = LocalizedScenarioSummary(spec);
        }
    }

    private void SelectSingleScenario(string scenarioKey)
    {
        SingleMissionScenarioSpec spec = SingleMissionScenarioModel.Resolve(scenarioKey);
        _selectedScenarioId = spec.Key;
        LaunchConfig.Scenario = spec.Key;

        (int defBandits, int defAllies, double defAltM) =
            SinglePlayerMissionSettingsModel.DefaultForcesAndAltitude(spec);
        _selectedBandits = defBandits;
        _selectedAllies = defAllies;
        _selectedStartAltitudeM = defAltM;
        SyncSingleForcesAndAltitudeControls();

        // If switching to an airfield-specific scenario (Take-off or Approach) while a non-airfield
        // location is selected, jump automatically to the scenario's default airfield preset.
        if (spec.UseApproachGeometry || spec.ForceOnGround)
        {
            StartLocationEntry? current = TheatreCatalog.FindStartLocation(_selectedStartId);
            if (current is null || current.Kind != StartLocationKind.Airfield)
            {
                SelectStartLocationInLists(spec.Alternatives[0].StartLocationId);
            }
        }

        SyncSingleScenarioPickers();
        SaveSinglePlayerSettings();
        UpdateLocationDetail(TheatreCatalog.FindStartLocation(_selectedStartId));
        RefreshSinglePlayerSummary();
    }

    private void OnSingleAlternativeSelected(int index)
    {
        if (_singleAlternativeOption is null || index < 0 || index >= _singleAlternativeOption.ItemCount)
        {
            return;
        }

        string startId = _singleAlternativeOption.GetItemMetadata(index).AsString();
        if (string.IsNullOrEmpty(startId))
        {
            return;
        }

        SelectStartLocationInLists(startId);
    }

    private void SelectStartLocationInLists(string startLocationId)
    {
        StartLocationEntry? entry = TheatreCatalog.FindStartLocation(startLocationId);
        if (entry is null)
        {
            return;
        }

        double? previousLonDeg = TheatreCatalog.FindStartLocation(_selectedStartId)?.Longitude;
        _selectedStartId = entry.Id;
        _selectedCountry = entry.Country;
        OnMissionPlaceOrMonthChanged(previousLonDeg);
        if (!string.IsNullOrEmpty(_singleSearch.Text))
        {
            _singleSearch.Text = "";
            _singleSearchClear.Visible = false;
            _singleCountryPane.Visible = true;
        }

        SelectCountryByName(entry.Country);
        SyncSingleAlternativeSelection();
        UpdateWeatherDialogLocationBanner();
        RefreshSinglePlayerSummary();
    }

}
