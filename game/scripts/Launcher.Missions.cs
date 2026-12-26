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
    private void BuildMissionsOverlay()
    {
        _missionsOverlay = BuildOverlay();
        var panel = (PanelContainer)_missionsOverlay.GetChild(1);
        panel.OffsetLeft = -540.0f;
        panel.OffsetRight = 540.0f;
        panel.OffsetTop = -306.0f;
        panel.OffsetBottom = 350.0f;
        var content = (VBoxContainer)panel.GetChild(0);
        content.AddThemeConstantOverride("separation", 6);

        _missionsTitleLabel = new Label
        {
            Text = LocalizationService.Tr("missions.builder_title"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        RegisterFontScale(_missionsTitleLabel, 22);
        content.AddChild(_missionsTitleLabel);

        _campaignSummaryLabel = new Label
        {
            Text = LocalizationService.TrFormat("missions.campaign_summary", 0, 10, 0),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        RegisterFontScale(_campaignSummaryLabel, 13);
        _campaignSummaryLabel.AddThemeColorOverride("font_color", new Color(0.76f, 0.88f, 0.78f));
        content.AddChild(_campaignSummaryLabel);

        // Quick instant-action sorties (classic strike / hunt / bombers).
        var quickRow = new HBoxContainer();
        quickRow.AddThemeConstantOverride("separation", 8);
        content.AddChild(quickRow);
        _missionsQuickLabel = new Label
        {
            Text = LocalizationService.Tr("missions.quick_sortie"),
            VerticalAlignment = VerticalAlignment.Center,
        };
        RegisterFontScale(_missionsQuickLabel, 12);
        _missionsQuickLabel.AddThemeColorOverride("font_color", new Color(0.70f, 0.76f, 0.72f));
        quickRow.AddChild(_missionsQuickLabel);

        var strike = new Button { Text = LocalizationService.Tr("missions.quick_strike"), CustomMinimumSize = new Vector2(130.0f, 30.0f) };
        RegisterFontScale(strike, 13);
        strike.Pressed += () => StartMission("strike");
        quickRow.AddChild(strike);
        _missionsQuickStrikeButton = strike;

        var hunt = new Button { Text = LocalizationService.Tr("missions.quick_hunt"), CustomMinimumSize = new Vector2(145.0f, 30.0f) };
        RegisterFontScale(hunt, 13);
        hunt.Pressed += () => StartMission("hunt");
        quickRow.AddChild(hunt);
        _missionsQuickHuntButton = hunt;

        var bomber = new Button { Text = LocalizationService.Tr("missions.quick_bombers"), CustomMinimumSize = new Vector2(145.0f, 30.0f) };
        RegisterFontScale(bomber, 13);
        bomber.Pressed += () => StartMission("bombers");
        quickRow.AddChild(bomber);
        _missionsQuickBombersButton = bomber;

        var split = new HBoxContainer
        {
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        split.AddThemeConstantOverride("separation", 12);
        content.AddChild(split);

        var leftPane = new VBoxContainer
        {
            CustomMinimumSize = new Vector2(420.0f, 0.0f),
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        leftPane.AddThemeConstantOverride("separation", 4);
        split.AddChild(leftPane);

        _missionsListHeader = new Label { Text = LocalizationService.Tr("missions.list_header") };
        RegisterFontScale(_missionsListHeader, 12);
        _missionsListHeader.AddThemeColorOverride("font_color", new Color(0.65f, 0.76f, 0.68f));
        leftPane.AddChild(_missionsListHeader);

        _missionList = new ItemList
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
            AllowRmbSelect = false,
        };
        _missionList.AddThemeFontSizeOverride("font_size", 13);
        _missionList.ItemSelected += OnMissionListSelected;
        _missionList.ItemActivated += _ => StartSelectedScriptedMission();
        leftPane.AddChild(_missionList);
        _missionFirstButton = _missionList;

        var rightPane = new VBoxContainer
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        rightPane.AddThemeConstantOverride("separation", 6);
        split.AddChild(rightPane);

        // Preview pane.
        var previewPane = new VBoxContainer
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        previewPane.AddThemeConstantOverride("separation", 8);
        rightPane.AddChild(previewPane);
        _missionPreviewPane = previewPane;

        _missionDetailTitle = new Label
        {
            Text = LocalizationService.Tr("missions.select_prompt"),
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_missionDetailTitle, 18);
        previewPane.AddChild(_missionDetailTitle);

        _missionDetailRecord = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_missionDetailRecord, 13);
        _missionDetailRecord.AddThemeColorOverride("font_color", new Color(0.84f, 0.94f, 0.78f));
        previewPane.AddChild(_missionDetailRecord);

        _missionDetailMeta = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_missionDetailMeta, 13);
        _missionDetailMeta.AddThemeColorOverride("font_color", new Color(0.75f, 0.84f, 0.78f));
        previewPane.AddChild(_missionDetailMeta);

        _missionDetailForces = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_missionDetailForces, 13);
        previewPane.AddChild(_missionDetailForces);

        _missionDetailObjectives = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_missionDetailObjectives, 13);
        _missionDetailObjectives.AddThemeColorOverride("font_color", new Color(0.80f, 0.88f, 0.96f));
        previewPane.AddChild(_missionDetailObjectives);

        _missionDetailBriefing = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_missionDetailBriefing, 14);
        previewPane.AddChild(_missionDetailBriefing);

        _missionStatusLabel = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_missionStatusLabel, 12);
        _missionStatusLabel.AddThemeColorOverride("font_color", new Color(0.92f, 0.72f, 0.45f));
        previewPane.AddChild(_missionStatusLabel);

        var builderButtons = new HBoxContainer();
        builderButtons.AddThemeConstantOverride("separation", 8);
        previewPane.AddChild(builderButtons);

        _missionNewButton = new Button { Text = LocalizationService.Tr("missions.new_custom"), CustomMinimumSize = new Vector2(160.0f, 32.0f) };
        RegisterFontScale(_missionNewButton, 13);
        _missionNewButton.Pressed += () => OpenMissionEditor(newMission: true);
        builderButtons.AddChild(_missionNewButton);

        _missionEditButton = new Button { Text = LocalizationService.Tr("missions.edit_clone"), CustomMinimumSize = new Vector2(130.0f, 32.0f) };
        RegisterFontScale(_missionEditButton, 13);
        _missionEditButton.Pressed += () => OpenMissionEditor(newMission: false);
        builderButtons.AddChild(_missionEditButton);

        _missionDeleteButton = new Button { Text = LocalizationService.Tr("missions.delete_custom"), CustomMinimumSize = new Vector2(130.0f, 32.0f) };
        RegisterFontScale(_missionDeleteButton, 13);
        _missionDeleteButton.Pressed += DeleteSelectedCustomMission;
        builderButtons.AddChild(_missionDeleteButton);

        // Inline Create / Edit Mission Builder pane.
        var editorPane = new VBoxContainer
        {
            Visible = false,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        editorPane.AddThemeConstantOverride("separation", 6);
        rightPane.AddChild(editorPane);
        _missionEditorPane = editorPane;

        _missionEditorHeader = new Label { Text = LocalizationService.Tr("missions.editor_header") };
        RegisterFontScale(_missionEditorHeader, 15);
        _missionEditorHeader.AddThemeColorOverride("font_color", new Color(0.84f, 0.94f, 0.78f));
        editorPane.AddChild(_missionEditorHeader);

        var grid = new GridContainer { Columns = 4 };
        grid.AddThemeConstantOverride("h_separation", 8);
        grid.AddThemeConstantOverride("v_separation", 6);
        editorPane.AddChild(grid);

        _missionEditId = AddEditorLineField(grid, "missions.editor.id", "custom-normandy-sortie");
        _missionEditTitle = AddEditorLineField(grid, "missions.editor.title", "Custom Normandy Sortie");

        _missionEditTheatre = AddEditorOptionField(grid, "missions.editor.theatre");
        PopulateMissionEditorTheatreOptions();

        _missionEditAircraft = AddEditorOptionField(grid, "missions.editor.aircraft");
        PopulateAircraftOption(_missionEditAircraft);

        _missionEditWeather = AddEditorOptionField(grid, "missions.editor.weather");
        RefreshMissionEditorWeatherOptions();

        _missionEditTimeLimit = AddEditorSpinField(grid, "missions.editor.time_limit", 0, 7200, 30, 900);
        _missionEditLat = AddEditorLineField(grid, "missions.editor.spawn_lat", "49.268483");
        _missionEditLon = AddEditorLineField(grid, "missions.editor.spawn_lon", "-0.357798");
        _missionEditAlt = AddEditorSpinField(grid, "missions.editor.altitude", 0, 12000, 50, 1200);
        _missionEditHeading = AddEditorSpinField(grid, "missions.editor.heading", 0, 359, 5, 0);
        _missionEditBandits = AddEditorSpinField(grid, "missions.editor.bandits", 0, ScriptedMissionCatalog.MaxBandits, 1, 2);
        _missionEditEscorts = AddEditorSpinField(grid, "missions.editor.escorts", 0, ScriptedMissionCatalog.MaxEscorts, 1, 1);
        _missionEditBombers = AddEditorSpinField(grid, "missions.editor.bombers", 0, ScriptedMissionCatalog.MaxBombers, 1, 0);
        _missionEditTargets = AddEditorSpinField(grid, "missions.editor.targets", 0, ScriptedMissionCatalog.MaxStrikeTargets, 1, 0);

        var objRow = new HBoxContainer();
        objRow.AddThemeConstantOverride("separation", 10);
        editorPane.AddChild(objRow);
        _missionObjLabel = new Label { Text = LocalizationService.Tr("missions.editor.objectives") };
        RegisterFontScale(_missionObjLabel, 12);
        objRow.AddChild(_missionObjLabel);
        _missionObjAirCombat = new CheckBox { Text = LocalizationService.Tr("missions.obj.air_combat"), ButtonPressed = true };
        _missionObjStrikeDump = new CheckBox { Text = LocalizationService.Tr("missions.obj.strike_dump") };
        _missionObjInterceptBombers = new CheckBox { Text = LocalizationService.Tr("missions.obj.intercept_bombers") };
        _missionObjReturnToBase = new CheckBox { Text = LocalizationService.Tr("missions.obj.return_to_base"), ButtonPressed = true };
        objRow.AddChild(_missionObjAirCombat);
        objRow.AddChild(_missionObjStrikeDump);
        objRow.AddChild(_missionObjInterceptBombers);
        objRow.AddChild(_missionObjReturnToBase);

        var briefRow = new HBoxContainer();
        briefRow.AddThemeConstantOverride("separation", 8);
        editorPane.AddChild(briefRow);
        _missionBriefLabel = new Label { Text = LocalizationService.Tr("missions.editor.briefing"), CustomMinimumSize = new Vector2(70.0f, 0.0f) };
        RegisterFontScale(_missionBriefLabel, 12);
        briefRow.AddChild(_missionBriefLabel);
        _missionEditBriefing = new LineEdit
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            PlaceholderText = LocalizationService.Tr("missions.editor.briefing_placeholder"),
        };
        briefRow.AddChild(_missionEditBriefing);

        _missionEditorStatus = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_missionEditorStatus, 12);
        _missionEditorStatus.AddThemeColorOverride("font_color", new Color(0.95f, 0.72f, 0.45f));
        editorPane.AddChild(_missionEditorStatus);

        var editorActions = new HBoxContainer();
        editorActions.AddThemeConstantOverride("separation", 8);
        editorPane.AddChild(editorActions);
        var saveCustom = new Button { Text = LocalizationService.Tr("missions.editor.save"), CustomMinimumSize = new Vector2(230.0f, 32.0f) };
        RegisterFontScale(saveCustom, 13);
        saveCustom.Pressed += SaveMissionFromEditor;
        editorActions.AddChild(saveCustom);
        _missionSaveButton = saveCustom;
        var cancelEdit = new Button { Text = LocalizationService.Tr("missions.editor.cancel"), CustomMinimumSize = new Vector2(100.0f, 32.0f) };
        RegisterFontScale(cancelEdit, 13);
        cancelEdit.Pressed += CloseMissionEditor;
        editorActions.AddChild(cancelEdit);
        _missionCancelButton = cancelEdit;

        var actions = new HBoxContainer();
        actions.AddThemeConstantOverride("separation", 8);
        content.AddChild(actions);

        var close = new Button { Text = LocalizationService.Tr("menu.back"), CustomMinimumSize = new Vector2(120.0f, 36.0f) };
        RegisterFontScale(close, 15);
        close.Pressed += Back;
        actions.AddChild(close);
        _missionsBackButton = close;

        _missionFlyButton = new Button
        {
            Text = LocalizationService.Tr("missions.fly_selected"),
            CustomMinimumSize = new Vector2(0.0f, 36.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        RegisterFontScale(_missionFlyButton, 16);
        _missionFlyButton.Pressed += StartSelectedScriptedMission;
        actions.AddChild(_missionFlyButton);

        UiAccessibility.WireHorizontalChain(new Control[] { strike, hunt, bomber });
        UiAccessibility.WireHorizontalChain(new Control[] { close, _missionFlyButton }, wrap: true);
    }

    private LineEdit AddEditorLineField(GridContainer grid, string labelKey, string initial)
    {
        var label = new Label { Text = LocalizationService.Tr(labelKey) };
        RegisterFontScale(label, 12);
        _missionEditorFieldLabels.Add((label, labelKey));
        grid.AddChild(label);
        var edit = new LineEdit
        {
            Text = initial,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(140.0f, 28.0f),
        };
        grid.AddChild(edit);
        return edit;
    }

    private OptionButton AddEditorOptionField(GridContainer grid, string labelKey)
    {
        var label = new Label { Text = LocalizationService.Tr(labelKey) };
        RegisterFontScale(label, 12);
        _missionEditorFieldLabels.Add((label, labelKey));
        grid.AddChild(label);
        var option = new OptionButton
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(140.0f, 28.0f),
        };
        grid.AddChild(option);
        return option;
    }

    private SpinBox AddEditorSpinField(
        GridContainer grid, string labelKey, double min, double max, double step, double value)
    {
        var label = new Label { Text = LocalizationService.Tr(labelKey) };
        RegisterFontScale(label, 12);
        _missionEditorFieldLabels.Add((label, labelKey));
        grid.AddChild(label);
        var spin = new SpinBox
        {
            MinValue = min,
            MaxValue = max,
            Step = step,
            Value = value,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(110.0f, 28.0f),
        };
        grid.AddChild(spin);
        return spin;
    }

    private void PopulateMissionEditorTheatreOptions()
    {
        if (_missionEditTheatre is null)
        {
            return;
        }

        string previous = SelectedMetadata(_missionEditTheatre, ScriptedMissionCatalog.NormandyTheatreId);
        _missionEditTheatre.Clear();
        _missionEditTheatre.AddItem($"{LocalizedTheatreName(ScriptedMissionCatalog.NormandyTheatreId)} ({ScriptedMissionCatalog.NormandyTheatreId})");
        _missionEditTheatre.SetItemMetadata(0, ScriptedMissionCatalog.NormandyTheatreId);
        _missionEditTheatre.AddItem($"{LocalizedTheatreName(ScriptedMissionCatalog.EuropeTheatreId)} ({ScriptedMissionCatalog.EuropeTheatreId})");
        _missionEditTheatre.SetItemMetadata(1, ScriptedMissionCatalog.EuropeTheatreId);
        SelectOptionByMetadata(_missionEditTheatre, previous);
    }

    private void RefreshMissionEditorWeatherOptions()
    {
        if (_missionEditWeather is null)
        {
            return;
        }

        string previous = SelectedMetadata(_missionEditWeather, "clear-summer");
        _missionEditWeather.Clear();
        WeatherLoadResult wx = _weatherLoadResult ?? WeatherPresetDiscovery.Load(logDiagnostics: false);
        IReadOnlyList<WeatherPreset> presets = wx.Library.Presets;
        for (int i = 0; i < presets.Count; i++)
        {
            _missionEditWeather.AddItem(LocalizedWeatherDisplayName(presets[i]));
            _missionEditWeather.SetItemMetadata(i, presets[i].Name);
        }

        SelectOptionByMetadata(_missionEditWeather, previous);
    }

    private void RefreshMissionsOverlay()
    {
        _missionEntries.Clear();
        _missionEntries.AddRange(MissionCatalogLoader.LoadAll(includeCustom: true));
        _campaignProgress = MissionCatalogLoader.LoadCampaignProgress();

        int builtInTotal = 0;
        int builtInCompleted = 0;
        for (int i = 0; i < _missionEntries.Count; i++)
        {
            if (!_missionEntries[i].IsCustom)
            {
                builtInTotal++;
                if (_campaignProgress.IsCompleted(_missionEntries[i].Definition.Id))
                {
                    builtInCompleted++;
                }
            }
        }

        _campaignSummaryLabel.Text = LocalizationService.TrFormat(
            "missions.campaign_summary",
            builtInCompleted,
            builtInTotal,
            _campaignProgress.TotalScore());

        _missionList.Clear();
        bool addedHistoricalHeader = false;
        bool addedCustomHeader = false;
        int selectIndex = -1;
        int firstSelectable = -1;

        for (int i = 0; i < _missionEntries.Count; i++)
        {
            ScriptedMissionEntry entry = _missionEntries[i];
            if (!entry.IsCustom && !addedHistoricalHeader)
            {
                addedHistoricalHeader = true;
                int hdr = _missionList.AddItem(LocalizationService.Tr("missions.section_historical"), selectable: false);
                _missionList.SetItemCustomFgColor(hdr, new Color(0.62f, 0.78f, 0.68f));
                _missionList.SetItemMetadata(hdr, "");
            }
            else if (entry.IsCustom && !addedCustomHeader)
            {
                addedCustomHeader = true;
                int hdr = _missionList.AddItem(LocalizationService.Tr("missions.section_custom"), selectable: false);
                _missionList.SetItemCustomFgColor(hdr, new Color(0.76f, 0.86f, 0.96f));
                _missionList.SetItemMetadata(hdr, "");
            }

            string badge = _campaignProgress.TryGetRecord(entry.Definition.Id, out MissionCompletionRecord rec) && rec.Completed
                ? $"[✓ {rec.BestGrade} {CampaignProgressModel.FormatElapsed(rec.BestTimeSeconds)}] "
                : entry.IsCustom ? LocalizationService.Tr("missions.badge_custom") : "[ ] ";
            string aircraftName = AircraftRegistry.DisplayNameFor(entry.Definition.Aircraft);
            int idx = _missionList.AddItem($"{badge}{entry.Definition.Title}  ({aircraftName})");
            _missionList.SetItemMetadata(idx, entry.Definition.Id);
            if (rec.Completed)
            {
                _missionList.SetItemCustomFgColor(idx, new Color(0.84f, 0.96f, 0.78f));
            }

            if (firstSelectable < 0)
            {
                firstSelectable = idx;
            }

            if (string.Equals(entry.Definition.Id, _selectedMissionId, StringComparison.Ordinal))
            {
                selectIndex = idx;
            }
        }

        int targetIdx = selectIndex >= 0 ? selectIndex : firstSelectable;
        if (targetIdx >= 0)
        {
            _missionList.Select(targetIdx);
            _missionList.EnsureCurrentIsVisible();
            OnMissionListSelected(targetIdx);
        }
        else
        {
            UpdateMissionDetail(null);
        }
    }

    private ScriptedMissionEntry? FindSelectedMissionEntry()
    {
        for (int i = 0; i < _missionEntries.Count; i++)
        {
            if (string.Equals(_missionEntries[i].Definition.Id, _selectedMissionId, StringComparison.Ordinal))
            {
                return _missionEntries[i];
            }
        }

        return null;
    }

    private void OnMissionListSelected(long index)
    {
        if (index < 0 || index >= _missionList.ItemCount)
        {
            UpdateMissionDetail(null);
            return;
        }

        string id = _missionList.GetItemMetadata((int)index).AsString();
        if (string.IsNullOrEmpty(id))
        {
            return;
        }

        _selectedMissionId = id;
        UpdateMissionDetail(FindSelectedMissionEntry());
    }

    private void UpdateMissionDetail(ScriptedMissionEntry? entry)
    {
        if (entry is null)
        {
            _missionDetailTitle.Text = LocalizationService.Tr("missions.none_selected");
            _missionDetailRecord.Text = "";
            _missionDetailMeta.Text = "";
            _missionDetailForces.Text = "";
            _missionDetailObjectives.Text = "";
            _missionDetailBriefing.Text = "";
            _missionStatusLabel.Text = "";
            _missionFlyButton.Disabled = true;
            _missionFlyButton.Text = LocalizationService.Tr("missions.fly_selected");
            _missionEditButton.Disabled = true;
            _missionDeleteButton.Disabled = true;
            return;
        }

        ScriptedMissionDefinition d = entry.Definition;
        string kindTag = entry.IsCustom
            ? LocalizationService.Tr("missions.kind_custom")
            : LocalizationService.Tr("missions.kind_historical");
        _missionDetailTitle.Text = $"{d.Title}  [{kindTag}]";

        if (_campaignProgress.TryGetRecord(d.Id, out MissionCompletionRecord rec) && rec.Completed)
        {
            _missionDetailRecord.Text = LocalizationService.TrFormat(
                "missions.record_completed",
                rec.BestGrade,
                CampaignProgressModel.FormatElapsed(rec.BestTimeSeconds),
                rec.BestScore,
                rec.Completions,
                rec.Attempts);
        }
        else
        {
            _missionDetailRecord.Text = rec.Attempts > 0
                ? LocalizationService.Tr("missions.record_attempts", rec.Attempts)
                : LocalizationService.Tr("missions.record_unflown");
        }

        string latDir = d.SpawnLat >= 0 ? "N" : "S";
        string lonDir = d.SpawnLon >= 0 ? "E" : "W";
        string aircraftName = AircraftRegistry.DisplayNameFor(d.Aircraft);
        _missionDetailMeta.Text = LocalizationService.TrFormat(
            "missions.detail_meta",
            LocalizedTheatreName(d.Theatre),
            aircraftName,
            LocalizedWeatherDisplayNameById(d.Weather),
            $"{Math.Abs(d.SpawnLat):F3}°{latDir}",
            $"{Math.Abs(d.SpawnLon):F3}°{lonDir}",
            d.AltitudeM.ToString("0", CultureInfo.InvariantCulture),
            d.HeadingDeg.ToString("000", CultureInfo.InvariantCulture));

        string timeText = d.TimeLimitS > 0.0
            ? $"{d.TimeLimitS:0} s"
            : LocalizationService.Tr("missions.time_no_limit");
        _missionDetailForces.Text = LocalizationService.TrFormat(
            "missions.detail_forces",
            d.Bandits,
            d.Escorts,
            d.BomberCount,
            d.StrikeTargets,
            timeText);

        var objLabels = new List<string>(d.Objectives.Count);
        for (int i = 0; i < d.Objectives.Count; i++)
        {
            objLabels.Add($"• {LocalizedObjectiveDescription(d.Objectives[i], d)}");
        }
        _missionDetailObjectives.Text =
            LocalizationService.Tr("missions.detail_objectives_header") + "\n" + string.Join("\n", objLabels);
        _missionDetailBriefing.Text = d.Briefing;

        bool theatreInstalled = TheatreCatalog.IsInstalled(d.Theatre);
        _missionStatusLabel.Text = theatreInstalled
            ? ""
            : LocalizationService.Tr("missions.theatre_not_installed_warning", d.Theatre);

        _missionFlyButton.Disabled = false;
        _missionFlyButton.Text = LocalizationService.Tr("missions.fly_mission", d.Title);
        _missionEditButton.Disabled = false;
        _missionDeleteButton.Disabled = !entry.IsCustom;
    }

    private void OpenMissionEditor(bool newMission)
    {
        RefreshMissionEditorWeatherOptions();
        ScriptedMissionDefinition? template = newMission ? null : FindSelectedMissionEntry()?.Definition;
        if (template is null)
        {
            _missionEditId.Text = $"custom-sortie-{_missionEntries.Count + 1}";
            _missionEditTitle.Text = LocalizationService.Tr("missions.editor.default_title");
            SelectOptionByMetadata(_missionEditTheatre, ScriptedMissionCatalog.NormandyTheatreId);
            SelectOptionByMetadata(_missionEditAircraft, GameSettings.PlayerAircraft);
            SelectOptionByMetadata(_missionEditWeather, "clear-summer");
            _missionEditLat.Text = "49.268483";
            _missionEditLon.Text = "-0.357798";
            _missionEditAlt.Value = 1200.0;
            _missionEditHeading.Value = 0.0;
            _missionEditBandits.Value = 2;
            _missionEditEscorts.Value = 1;
            _missionEditBombers.Value = 0;
            _missionEditTargets.Value = 0;
            _missionEditTimeLimit.Value = 900;
            _missionObjAirCombat.ButtonPressed = true;
            _missionObjStrikeDump.ButtonPressed = false;
            _missionObjInterceptBombers.ButtonPressed = false;
            _missionObjReturnToBase.ButtonPressed = true;
            _missionEditBriefing.Text = LocalizationService.Tr("missions.editor.default_briefing");
        }
        else
        {
            bool isCustom = FindSelectedMissionEntry()?.IsCustom == true;
            _missionEditId.Text = isCustom ? template.Id : $"{template.Id}-custom";
            _missionEditTitle.Text = isCustom
                ? template.Title
                : $"{template.Title} {LocalizationService.Tr("missions.editor.clone_suffix")}";
            SelectOptionByMetadata(_missionEditTheatre, template.Theatre);
            SelectOptionByMetadata(_missionEditAircraft, template.Aircraft);
            SelectOptionByMetadata(_missionEditWeather, template.Weather);
            _missionEditLat.Text = template.SpawnLat.ToString("0.######", CultureInfo.InvariantCulture);
            _missionEditLon.Text = template.SpawnLon.ToString("0.######", CultureInfo.InvariantCulture);
            _missionEditAlt.Value = template.AltitudeM;
            _missionEditHeading.Value = template.HeadingDeg;
            _missionEditBandits.Value = template.Bandits;
            _missionEditEscorts.Value = template.Escorts;
            _missionEditBombers.Value = template.BomberCount;
            _missionEditTargets.Value = template.StrikeTargets;
            _missionEditTimeLimit.Value = template.TimeLimitS;
            _missionObjAirCombat.ButtonPressed = template.Objectives.Contains(ScriptedObjectiveKind.AirCombat);
            _missionObjStrikeDump.ButtonPressed = template.Objectives.Contains(ScriptedObjectiveKind.StrikeDump);
            _missionObjInterceptBombers.ButtonPressed = template.Objectives.Contains(ScriptedObjectiveKind.InterceptBombers);
            _missionObjReturnToBase.ButtonPressed = template.Objectives.Contains(ScriptedObjectiveKind.ReturnToBase);
            _missionEditBriefing.Text = template.Briefing;
        }

        _missionEditorStatus.Text = "";
        _missionPreviewPane.Visible = false;
        _missionEditorPane.Visible = true;
    }

    private void CloseMissionEditor()
    {
        _missionEditorPane.Visible = false;
        _missionPreviewPane.Visible = true;
    }

    private void SaveMissionFromEditor()
    {
        if (!double.TryParse(_missionEditLat.Text.Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out double lat)
            || !double.TryParse(_missionEditLon.Text.Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out double lon))
        {
            _missionEditorStatus.Text = LocalizationService.Tr("missions.editor.invalid_coords");
            return;
        }

        var objectives = new List<ScriptedObjectiveKind>();
        if (_missionObjAirCombat.ButtonPressed) objectives.Add(ScriptedObjectiveKind.AirCombat);
        if (_missionObjStrikeDump.ButtonPressed) objectives.Add(ScriptedObjectiveKind.StrikeDump);
        if (_missionObjInterceptBombers.ButtonPressed) objectives.Add(ScriptedObjectiveKind.InterceptBombers);
        if (_missionObjReturnToBase.ButtonPressed) objectives.Add(ScriptedObjectiveKind.ReturnToBase);

        var draft = new ScriptedMissionDefinition
        {
            Id = ScriptedMissionCatalog.SanitizeId(_missionEditId.Text),
            Title = _missionEditTitle.Text.Trim(),
            Theatre = SelectedMetadata(_missionEditTheatre, ScriptedMissionCatalog.NormandyTheatreId),
            Aircraft = SelectedMetadata(_missionEditAircraft, AircraftCatalog.DefaultAircraftId),
            Weather = SelectedMetadata(_missionEditWeather, "clear-summer"),
            SpawnLat = lat,
            SpawnLon = lon,
            AltitudeM = _missionEditAlt.Value,
            HeadingDeg = _missionEditHeading.Value,
            Bandits = (int)_missionEditBandits.Value,
            Escorts = (int)_missionEditEscorts.Value,
            BomberCount = (int)_missionEditBombers.Value,
            StrikeTargets = (int)_missionEditTargets.Value,
            TimeLimitS = _missionEditTimeLimit.Value,
            Briefing = _missionEditBriefing.Text.Trim(),
            Objectives = objectives,
        };

        if (!MissionCatalogLoader.SaveCustomMission(draft, out ScriptedMissionDefinition saved, out string error))
        {
            _missionEditorStatus.Text = error;
            return;
        }

        _selectedMissionId = saved.Id;
        CloseMissionEditor();
        RefreshMissionsOverlay();
    }

    private void DeleteSelectedCustomMission()
    {
        ScriptedMissionEntry? entry = FindSelectedMissionEntry();
        if (entry is null || !entry.IsCustom)
        {
            return;
        }

        if (MissionCatalogLoader.DeleteCustomMission(entry.Definition.Id))
        {
            _selectedMissionId = "01-normandy-patrol";
            RefreshMissionsOverlay();
        }
    }

    private static void SelectOptionByMetadata(OptionButton option, string metadata)
    {
        for (int i = 0; i < option.ItemCount; i++)
        {
            if (string.Equals(option.GetItemMetadata(i).AsString(), metadata, StringComparison.Ordinal))
            {
                option.Selected = i;
                return;
            }
        }

        if (option.ItemCount > 0)
        {
            option.Selected = 0;
        }
    }

    private static string SelectedMetadata(OptionButton option, string fallback)
    {
        int idx = option.Selected;
        if (idx < 0 || idx >= option.ItemCount)
        {
            return fallback;
        }

        string value = option.GetItemMetadata(idx).AsString();
        return string.IsNullOrEmpty(value) ? fallback : value;
    }

    private void StartSelectedScriptedMission()
    {
        ScriptedMissionEntry? entry = FindSelectedMissionEntry();
        if (entry is null)
        {
            return;
        }

        ScriptedMissionDefinition m = entry.Definition;
        LaunchConfig.Reset();
        LaunchConfig.MissionId = m.Id;
        LaunchConfig.Aircraft = m.Aircraft;
        LaunchConfig.Weather = m.Weather;
        LaunchConfig.Theatre = m.Theatre;
        LoadingScreen.Go("res://scenes/Main.tscn", m.Title, SinglePlayerDetail());
    }

    private void StartMission(string mission)
    {
        LaunchConfig.Reset();
        LaunchConfig.Mission = mission;
        LoadingScreen.Go("res://scenes/Main.tscn", MissionTitle(mission), SinglePlayerDetail());
    }

    private static string LocalizedObjectiveDescription(ScriptedObjectiveKind kind, ScriptedMissionDefinition d) =>
        kind switch
        {
            ScriptedObjectiveKind.AirCombat => d.Bandits == 1
                ? LocalizationService.Tr("missions.obj.desc.air_combat_one")
                : LocalizationService.Tr("missions.obj.desc.air_combat_many", ScriptedMissionCatalog.ClampInt(d.Bandits, 1, ScriptedMissionCatalog.MaxBandits)),
            ScriptedObjectiveKind.StrikeDump => d.StrikeTargets == 1
                ? LocalizationService.Tr("missions.obj.desc.strike_one")
                : LocalizationService.Tr("missions.obj.desc.strike_many", ScriptedMissionCatalog.ClampInt(d.StrikeTargets, 1, ScriptedMissionCatalog.MaxStrikeTargets)),
            ScriptedObjectiveKind.InterceptBombers => d.BomberCount == 1
                ? LocalizationService.Tr("missions.obj.desc.bombers_one")
                : LocalizationService.Tr("missions.obj.desc.bombers_many", ScriptedMissionCatalog.ClampInt(d.BomberCount, 1, ScriptedMissionCatalog.MaxBombers)),
            ScriptedObjectiveKind.ReturnToBase => LocalizationService.Tr("missions.obj.desc.rtb"),
            _ => ScriptedMissionCatalog.ObjectiveLabel(kind, d),
        };

    private static string SinglePlayerDetail() => LocalizationService.Tr("loading.building_world");

    private static string MissionTitle(string mission) => mission switch
    {
        "bombers" => LocalizationService.Tr("missions.title.bombers"),
        "hunt" => LocalizationService.Tr("missions.title.hunt"),
        "strike" => LocalizationService.Tr("missions.title.strike"),
        "duel" => LocalizationService.Tr("missions.title.duel"),
        _ => char.ToUpperInvariant(mission[0]) + mission[1..],
    };

    private void ShowMissions()
    {
        RefreshWeatherPresets();
        RefreshMissionsOverlay();
        CloseMissionEditor();
        NavigateTo(LauncherScreen.Missions);
    }

    private void HideMissions()
    {
        _missionsOverlay.Visible = false;
    }

}
