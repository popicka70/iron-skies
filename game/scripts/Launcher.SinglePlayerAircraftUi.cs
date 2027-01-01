using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.Game.UI;

namespace IronSkies.Game;

/// <summary>
/// Dedicated nested Aircraft Setup dialog opened from the Single Player setup screen
/// (spec 0184). Provides era-filtered aircraft selection, a live orbitable 3D preview
/// with live modular livery and attached external ordnance, specifications, fixed &amp;
/// defensive armament breakdown, selectable loadouts, and modular camouflage/markings/immatriculation.
/// </summary>
public sealed partial class Launcher : Control
{
    private Control _singleAircraftOverlay = null!;
    private PanelContainer _singleAircraftPanel = null!;
    private Label _aircraftDialogTitleLabel = null!;
    private Label _aircraftDialogEraLabel = null!;
    private OptionButton _aircraftDialogEraOption = null!;
    private Label _aircraftDialogRosterHeader = null!;
    private LineEdit _aircraftDialogSearch = null!;
    private Button _aircraftDialogSearchClear = null!;
    private ItemList _aircraftDialogList = null!;
    private AircraftPreviewViewport _aircraftPreviewViewport = null!;

    private Label _acSpecSectionHeader = null!;
    private Label _acSpecNameLabel = null!;
    private Label _acSpecServiceLabel = null!;
    private Label _acSpecPowerplantKey = null!;
    private Label _acSpecPowerplantVal = null!;
    private Label _acSpecWingspanKey = null!;
    private Label _acSpecWingspanVal = null!;
    private Label _acSpecMassKey = null!;
    private Label _acSpecMassVal = null!;
    private Label _acSpecVneKey = null!;
    private Label _acSpecVneVal = null!;

    private Label _acArmamentSectionHeader = null!;
    private Label _acFixedGunsKey = null!;
    private Label _acFixedGunsVal = null!;
    private Label _acDefensiveGunsKey = null!;
    private Label _acDefensiveGunsVal = null!;
    private Label _acLoadoutDetailLabel = null!;
    private Label _acGunsightLabel = null!;
    private OptionButton _acGunsightOption = null!;
    private Label _acLiverySectionHeader = null!;
    private Button _aircraftDialogBackButton = null!;

    private readonly Dictionary<string, SinglePlayerAircraftSpecs> _aircraftSpecsCache = new(StringComparer.Ordinal);
    private bool _syncingAircraftDialogList;

    private void BuildSinglePlayerAircraftOverlay()
    {
        _singleAircraftOverlay = BuildOverlay();
        _singleAircraftPanel = (PanelContainer)_singleAircraftOverlay.GetChild(1);
        _singleAircraftPanel.OffsetLeft = -660.0f;
        _singleAircraftPanel.OffsetRight = 660.0f;
        _singleAircraftPanel.OffsetTop = -375.0f;
        _singleAircraftPanel.OffsetBottom = 385.0f;

        var content = (VBoxContainer)_singleAircraftPanel.GetChild(0);
        content.AddThemeConstantOverride("separation", 8);

        // Header row: title + synced era selector
        var headerRow = new HBoxContainer();
        headerRow.AddThemeConstantOverride("separation", 12);
        content.AddChild(headerRow);

        var leftSpacer = new Control { CustomMinimumSize = new Vector2(315.0f, 0.0f) };
        headerRow.AddChild(leftSpacer);

        _aircraftDialogTitleLabel = new Label
        {
            Text = LocalizationService.Tr("single.aircraft_dialog.title"),
            HorizontalAlignment = HorizontalAlignment.Center,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_aircraftDialogTitleLabel, 22);
        headerRow.AddChild(_aircraftDialogTitleLabel);

        var eraHeaderBox = new HBoxContainer { CustomMinimumSize = new Vector2(315.0f, 0.0f) };
        eraHeaderBox.AddThemeConstantOverride("separation", 6);
        headerRow.AddChild(eraHeaderBox);

        _aircraftDialogEraLabel = new Label
        {
            Text = LocalizationService.Tr("single.era"),
            VerticalAlignment = VerticalAlignment.Center,
        };
        RegisterFontScale(_aircraftDialogEraLabel, 12);
        _aircraftDialogEraLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        eraHeaderBox.AddChild(_aircraftDialogEraLabel);

        _aircraftDialogEraOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(265.0f, 30.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            FitToLongestItem = false,
            ClipText = true,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        RegisterFontScale(_aircraftDialogEraOption, 13);
        PopulateEraOptionControl(_aircraftDialogEraOption);
        _aircraftDialogEraOption.ItemSelected += index =>
        {
            if (_syncingEraPickers)
            {
                return;
            }

            AircraftEra era = SinglePlayerMissionSettingsModel.ParseEraSetting(
                _aircraftDialogEraOption.GetItemMetadata((int)index).AsString(), _selectedEra);
            SelectSingleEra(era);
        };
        eraHeaderBox.AddChild(_aircraftDialogEraOption);

        // Main 3-column body: Roster | 3D Preview + Specs | Armament & Livery
        var bodySplit = new HBoxContainer
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        bodySplit.AddThemeConstantOverride("separation", 12);
        content.AddChild(bodySplit);

        BuildAircraftRosterColumn(bodySplit);
        BuildAircraftPreviewAndSpecsColumn(bodySplit);
        BuildAircraftConfigColumn(bodySplit);

        // Footer bar
        var actions = new HBoxContainer();
        actions.AddThemeConstantOverride("separation", 10);
        content.AddChild(actions);

        actions.AddChild(new Control { SizeFlagsHorizontal = SizeFlags.ExpandFill });

        _aircraftDialogBackButton = new Button
        {
            Text = LocalizationService.Tr("single.weather_dialog.done"),
            CustomMinimumSize = new Vector2(180.0f, 36.0f),
        };
        RegisterFontScale(_aircraftDialogBackButton, 15);
        _aircraftDialogBackButton.Pressed += Back;
        actions.AddChild(_aircraftDialogBackButton);

        WireSingleAircraftFocusChain();
    }

    private void BuildAircraftRosterColumn(HBoxContainer bodySplit)
    {
        var rosterCol = new VBoxContainer
        {
            CustomMinimumSize = new Vector2(275.0f, 0.0f),
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        rosterCol.AddThemeConstantOverride("separation", 5);
        bodySplit.AddChild(rosterCol);

        _aircraftDialogRosterHeader = new Label
        {
            Text = LocalizationService.Tr("single.aircraft_dialog.roster_header", 0),
        };
        RegisterFontScale(_aircraftDialogRosterHeader, 12);
        _aircraftDialogRosterHeader.AddThemeColorOverride("font_color", new Color(0.65f, 0.78f, 0.70f));
        rosterCol.AddChild(_aircraftDialogRosterHeader);

        var searchRow = new HBoxContainer();
        searchRow.AddThemeConstantOverride("separation", 5);
        rosterCol.AddChild(searchRow);

        _aircraftDialogSearch = new LineEdit
        {
            PlaceholderText = LocalizationService.Tr("single.aircraft_dialog.search_placeholder"),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(0.0f, 28.0f),
        };
        RegisterFontScale(_aircraftDialogSearch, 13);
        _aircraftDialogSearch.TextChanged += text =>
        {
            _aircraftDialogSearchClear.Visible = !string.IsNullOrWhiteSpace(text);
            PopulateAircraftDialogList();
        };
        searchRow.AddChild(_aircraftDialogSearch);

        _aircraftDialogSearchClear = new Button
        {
            Text = LocalizationService.Tr("single.search_clear"),
            CustomMinimumSize = new Vector2(56.0f, 28.0f),
            Visible = false,
        };
        RegisterFontScale(_aircraftDialogSearchClear, 12);
        _aircraftDialogSearchClear.Pressed += () =>
        {
            _aircraftDialogSearch.Text = "";
            _aircraftDialogSearchClear.Visible = false;
            PopulateAircraftDialogList();
            _aircraftDialogList.GrabFocus();
        };
        searchRow.AddChild(_aircraftDialogSearchClear);

        _aircraftDialogList = new ItemList
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
            AllowRmbSelect = false,
        };
        RegisterFontScale(_aircraftDialogList, 13);
        _aircraftDialogList.ItemSelected += index =>
        {
            if (_syncingAircraftDialogList || index < 0 || index >= _aircraftDialogList.ItemCount)
            {
                return;
            }

            string aircraftId = _aircraftDialogList.GetItemMetadata((int)index).AsString();
            if (!string.IsNullOrEmpty(aircraftId))
            {
                SelectPlayerAircraft(aircraftId);
            }
        };
        _aircraftDialogList.ItemActivated += _ => Back();
        rosterCol.AddChild(_aircraftDialogList);
    }

    private void BuildAircraftPreviewAndSpecsColumn(HBoxContainer bodySplit)
    {
        var centerCol = new VBoxContainer
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        centerCol.AddThemeConstantOverride("separation", 8);
        bodySplit.AddChild(centerCol);

        _aircraftPreviewViewport = new AircraftPreviewViewport
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        centerCol.AddChild(_aircraftPreviewViewport);

        // Compact specifications strip directly below the 3D preview
        PanelContainer specCard = CreateSubCardPanel(12.0f, 8.0f);
        centerCol.AddChild(specCard);

        var specBox = new VBoxContainer();
        specBox.AddThemeConstantOverride("separation", 4);
        specCard.AddChild(specBox);

        var titleLine = new HBoxContainer();
        titleLine.AddThemeConstantOverride("separation", 10);
        specBox.AddChild(titleLine);

        _acSpecNameLabel = new Label
        {
            Text = "",
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            ClipText = true,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        RegisterFontScale(_acSpecNameLabel, 15);
        _acSpecNameLabel.AddThemeColorOverride("font_color", new Color(0.95f, 0.96f, 0.92f));
        titleLine.AddChild(_acSpecNameLabel);

        _acSpecServiceLabel = new Label
        {
            Text = "",
            HorizontalAlignment = HorizontalAlignment.Right,
        };
        RegisterFontScale(_acSpecServiceLabel, 12);
        _acSpecServiceLabel.AddThemeColorOverride("font_color", new Color(0.86f, 0.76f, 0.50f));
        titleLine.AddChild(_acSpecServiceLabel);

        _acSpecSectionHeader = new Label { Text = LocalizationService.Tr("single.aircraft_dialog.specs_section") };
        RegisterFontScale(_acSpecSectionHeader, 11);
        _acSpecSectionHeader.AddThemeColorOverride("font_color", new Color(0.58f, 0.68f, 0.64f));
        specBox.AddChild(_acSpecSectionHeader);

        var grid = new GridContainer { Columns = 4 };
        grid.AddThemeConstantOverride("h_separation", 10);
        grid.AddThemeConstantOverride("v_separation", 3);
        specBox.AddChild(grid);

        (_acSpecPowerplantKey, _acSpecPowerplantVal) = AddAircraftSpecPair(grid, "gallery.spec.powerplant");
        (_acSpecWingspanKey, _acSpecWingspanVal) = AddAircraftSpecPair(grid, "gallery.spec.wingspan");
        (_acSpecMassKey, _acSpecMassVal) = AddAircraftSpecPair(grid, "gallery.spec.loaded_mass");
        (_acSpecVneKey, _acSpecVneVal) = AddAircraftSpecPair(grid, "single.aircraft_dialog.max_speed_vne");
    }

    private void BuildAircraftConfigColumn(HBoxContainer bodySplit)
    {
        var rightScroll = new ScrollContainer
        {
            CustomMinimumSize = new Vector2(360.0f, 0.0f),
            SizeFlagsVertical = SizeFlags.ExpandFill,
            FollowFocus = true,
            HorizontalScrollMode = ScrollContainer.ScrollMode.Disabled,
        };
        bodySplit.AddChild(rightScroll);

        var rightCol = new VBoxContainer
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        rightCol.AddThemeConstantOverride("separation", 8);
        rightScroll.AddChild(rightCol);

        // Card 1: Armament & Loadout
        PanelContainer armCard = CreateSubCardPanel(12.0f, 10.0f);
        rightCol.AddChild(armCard);

        var armBox = new VBoxContainer();
        armBox.AddThemeConstantOverride("separation", 5);
        armCard.AddChild(armBox);

        _acArmamentSectionHeader = new Label { Text = LocalizationService.Tr("single.aircraft_dialog.armament_section") };
        RegisterFontScale(_acArmamentSectionHeader, 12);
        _acArmamentSectionHeader.AddThemeColorOverride("font_color", new Color(0.66f, 0.84f, 0.90f));
        armBox.AddChild(_acArmamentSectionHeader);

        var gunGrid = new GridContainer { Columns = 2 };
        gunGrid.AddThemeConstantOverride("h_separation", 8);
        gunGrid.AddThemeConstantOverride("v_separation", 3);
        armBox.AddChild(gunGrid);

        (_acFixedGunsKey, _acFixedGunsVal) = AddAircraftInfoRow(gunGrid, "single.aircraft_dialog.fixed_guns");
        (_acDefensiveGunsKey, _acDefensiveGunsVal) = AddAircraftInfoRow(gunGrid, "single.aircraft_dialog.defensive_guns");

        armBox.AddChild(new HSeparator());

        _singleLoadoutLabel = new Label { Text = LocalizationService.Tr("single.loadout") };
        RegisterFontScale(_singleLoadoutLabel, 12);
        _singleLoadoutLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        armBox.AddChild(_singleLoadoutLabel);

        _singleLoadoutOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 30.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            FitToLongestItem = false,
            ClipText = true,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        RegisterFontScale(_singleLoadoutOption, 13);
        _singleLoadoutOption.ItemSelected += index =>
        {
            if (_syncingAircraftPickers)
            {
                return;
            }

            string loadout = index == 0
                ? ""
                : _singleLoadoutOption.GetItemMetadata((int)index).AsString();
            SelectPlayerLoadout(loadout);
        };
        armBox.AddChild(_singleLoadoutOption);

        _acLoadoutDetailLabel = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_acLoadoutDetailLabel, 12);
        _acLoadoutDetailLabel.AddThemeColorOverride("font_color", new Color(0.74f, 0.85f, 0.76f));
        armBox.AddChild(_acLoadoutDetailLabel);

        _acGunsightLabel = new Label
        {
            Text = LocalizationService.Tr("gunsight.label"),
            Visible = false,
        };
        RegisterFontScale(_acGunsightLabel, 12);
        _acGunsightLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        armBox.AddChild(_acGunsightLabel);

        _acGunsightOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 30.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            FitToLongestItem = false,
            ClipText = true,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
            Visible = false,
        };
        RegisterFontScale(_acGunsightOption, 13);
        _acGunsightOption.ItemSelected += index =>
        {
            if (_syncingAircraftPickers)
            {
                return;
            }

            string sightId = _acGunsightOption.GetItemMetadata((int)index).AsString();
            string acId = GameSettings.PlayerAircraft;
            GameSettings.SetAircraftGunsight(acId, sightId);
            GameSettings.Save();
            _aircraftPreviewViewport?.ApplyGunsight(sightId);
        };
        armBox.AddChild(_acGunsightOption);

        // Card 2: Camouflage, National Markings & Immatriculation
        PanelContainer liveryCard = CreateSubCardPanel(12.0f, 10.0f);
        rightCol.AddChild(liveryCard);

        var liveryBox = new VBoxContainer();
        liveryBox.AddThemeConstantOverride("separation", 5);
        liveryCard.AddChild(liveryBox);

        _acLiverySectionHeader = new Label { Text = LocalizationService.Tr("livery.section") };
        RegisterFontScale(_acLiverySectionHeader, 12);
        _acLiverySectionHeader.AddThemeColorOverride("font_color", new Color(0.66f, 0.84f, 0.90f));
        liveryBox.AddChild(_acLiverySectionHeader);

        BuildLiveryVerticalCard(liveryBox);
    }

    private (Label Key, Label Value) AddAircraftSpecPair(GridContainer grid, string keyId)
    {
        var k = new Label { Text = LocalizationService.Tr(keyId) };
        RegisterFontScale(k, 11);
        k.AddThemeColorOverride("font_color", new Color(0.60f, 0.68f, 0.64f));
        grid.AddChild(k);

        var v = new Label
        {
            Text = "—",
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            ClipText = true,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        RegisterFontScale(v, 12);
        v.AddThemeColorOverride("font_color", new Color(0.90f, 0.93f, 0.89f));
        grid.AddChild(v);
        return (k, v);
    }

    private (Label Key, Label Value) AddAircraftInfoRow(GridContainer grid, string keyId)
    {
        var k = new Label
        {
            Text = LocalizationService.Tr(keyId),
            VerticalAlignment = VerticalAlignment.Top,
            CustomMinimumSize = new Vector2(106.0f, 0.0f),
        };
        RegisterFontScale(k, 12);
        k.AddThemeColorOverride("font_color", new Color(0.62f, 0.70f, 0.66f));
        grid.AddChild(k);

        var v = new Label
        {
            Text = "—",
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(v, 12);
        v.AddThemeColorOverride("font_color", new Color(0.90f, 0.93f, 0.89f));
        grid.AddChild(v);
        return (k, v);
    }

    private void WireSingleAircraftFocusChain()
    {
        UiAccessibility.WireVerticalChain(new Control[]
        {
            _aircraftDialogEraOption,
            _aircraftDialogSearch,
            _aircraftDialogList,
            _singleLoadoutOption,
            _aircraftDialogBackButton,
        }, wrap: true);

        UiAccessibility.WireHorizontalChain(new Control[] { _aircraftDialogSearch, _aircraftDialogSearchClear });
        _aircraftDialogList.FocusNeighborRight = _singleLoadoutOption.GetPath();
        _singleLoadoutOption.FocusNeighborLeft = _aircraftDialogList.GetPath();
    }

    private void ShowSinglePlayerAircraft()
    {
        _syncingSinglePlayer = true;
        try
        {
            if (_aircraftDialogSearch is not null)
            {
                _aircraftDialogSearch.Text = "";
            }

            if (_aircraftDialogSearchClear is not null)
            {
                _aircraftDialogSearchClear.Visible = false;
            }

            SyncEraPickers();
            SyncAircraftPickers();
            PopulateAircraftDialogList();
            RefreshAircraftDialogDetails(reloadPreview: true);
        }
        finally
        {
            _syncingSinglePlayer = false;
        }

        NavigateTo(LauncherScreen.SinglePlayerAircraft);
    }

    private void HideSinglePlayerAircraft()
    {
        _aircraftPreviewViewport?.SetPreviewActive(false);
        if (_singleAircraftOverlay is not null)
        {
            _singleAircraftOverlay.Visible = false;
        }
    }

    private void PopulateAircraftDialogList()
    {
        if (_aircraftDialogList is null)
        {
            return;
        }

        AircraftCatalogEntry[] eraEntries = AircraftCatalog.FilterByEra(AircraftRegistry.All, _selectedEra);
        string query = _aircraftDialogSearch?.Text.Trim() ?? "";

        _syncingAircraftDialogList = true;
        try
        {
            _aircraftDialogList.Clear();
            int selectedIndex = -1;
            int shownCount = 0;

            for (int i = 0; i < eraEntries.Length; i++)
            {
                AircraftCatalogEntry entry = eraEntries[i];
                if (query.Length > 0
                    && !entry.DisplayName.Contains(query, StringComparison.OrdinalIgnoreCase)
                    && !entry.Id.Contains(query, StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }

                int idx = _aircraftDialogList.AddItem(entry.DisplayName);
                _aircraftDialogList.SetItemMetadata(idx, entry.Id);
                if (string.Equals(entry.Id, GameSettings.PlayerAircraft, StringComparison.Ordinal))
                {
                    selectedIndex = idx;
                }

                shownCount++;
            }

            if (_aircraftDialogRosterHeader is not null)
            {
                _aircraftDialogRosterHeader.Text = LocalizationService.Tr(
                    "single.aircraft_dialog.roster_header", shownCount);
            }

            if (selectedIndex >= 0)
            {
                _aircraftDialogList.Select(selectedIndex);
                _aircraftDialogList.EnsureCurrentIsVisible();
            }
        }
        finally
        {
            _syncingAircraftDialogList = false;
        }
    }

    private SinglePlayerAircraftSpecs GetAircraftSpecs(string aircraftId)
    {
        if (_aircraftSpecsCache.TryGetValue(aircraftId, out SinglePlayerAircraftSpecs cached))
        {
            return cached;
        }

        string jsonPath = $"res://assets/aircraft/{aircraftId}/aircraft.json";
        AircraftDefinition def;
        if (FileAccess.FileExists(jsonPath))
        {
            def = AircraftLoader.Parse(FileAccess.GetFileAsString(jsonPath));
        }
        else
        {
            def = AircraftDefinition.TrainingAircraft;
        }

        GunMountDefinition[]? mounts = null;
        string gunnerPath = $"res://assets/aircraft/{aircraftId}/gunners.json";
        if (FileAccess.FileExists(gunnerPath))
        {
            try
            {
                mounts = GunnerLoader.Parse(FileAccess.GetFileAsString(gunnerPath));
            }
            catch (Exception error)
            {
                GD.PushWarning($"[aircraft-dialog] Could not parse gunners.json for {aircraftId}: {error.Message}");
            }
        }

        SinglePlayerAircraftSpecs specs = SinglePlayerAircraftSummaryModel.FormatSpecs(def, mounts);
        _aircraftSpecsCache[aircraftId] = specs;
        return specs;
    }

    private void RefreshAircraftDialogDetails(bool reloadPreview)
    {
        string aircraftId = GameSettings.PlayerAircraft;
        SinglePlayerAircraftSpecs specs = GetAircraftSpecs(aircraftId);
        LoadoutDefinition? loadout = StoreCatalog.Find(aircraftId, GameSettings.PlayerLoadout);
        SinglePlayerLoadoutSummary loadoutSummary = SinglePlayerAircraftSummaryModel.FormatLoadout(
            loadout, StoreCatalog.Catalogue);

        if (_acSpecNameLabel is not null)
        {
            _acSpecNameLabel.Text = specs.DisplayName;
        }

        if (_acSpecServiceLabel is not null)
        {
            string eraShort = LocalizationService.Tr(SinglePlayerAircraftSummaryModel.EraShortLocalizationKey(specs.Era));
            string service = LocalizationService.Tr(specs.ServiceKey);
            _acSpecServiceLabel.Text = $"{eraShort} · {service}";
        }

        if (_acSpecPowerplantVal is not null)
        {
            _acSpecPowerplantVal.Text = FormatLocalizedPowerplant(specs);
        }

        if (_acSpecWingspanVal is not null)
        {
            _acSpecWingspanVal.Text = specs.WingSpanLabel;
        }

        if (_acSpecMassVal is not null)
        {
            _acSpecMassVal.Text = specs.LoadedMassLabel;
        }

        if (_acSpecVneVal is not null)
        {
            _acSpecVneVal.Text = specs.VneLabel;
        }

        if (_acFixedGunsVal is not null)
        {
            string fixedSummary = loadoutSummary.ReplaceFixedWeapons && !string.IsNullOrEmpty(loadoutSummary.WeaponAdditionsText)
                ? loadoutSummary.WeaponAdditionsText
                : specs.FixedArmamentSummary;
            _acFixedGunsVal.Text = string.IsNullOrEmpty(fixedSummary)
                ? LocalizationService.Tr("gallery.armament.none")
                : fixedSummary;
        }

        if (_acDefensiveGunsKey is not null && _acDefensiveGunsVal is not null)
        {
            bool hasTurrets = specs.DefensiveStationCount > 0;
            _acDefensiveGunsKey.Visible = hasTurrets;
            _acDefensiveGunsVal.Visible = hasTurrets;
            if (hasTurrets)
            {
                _acDefensiveGunsVal.Text = LocalizationService.Tr(
                    "single.aircraft_dialog.turret_stations",
                    specs.DefensiveArmamentSummary,
                    specs.DefensiveStationCount);
            }
        }

        if (_acLoadoutDetailLabel is not null)
        {
            _acLoadoutDetailLabel.Text = FormatLocalizedLoadoutDetail(loadoutSummary);
        }

        SyncAircraftDialogGunsightPicker(aircraftId);

        if (_aircraftPreviewViewport is not null)
        {
            AircraftLiverySelection effective = GameSettings.GetEffectiveLivery(aircraftId);
            string effectiveSight = GameSettings.GetEffectiveGunsight(aircraftId);
            if (reloadPreview)
            {
                _aircraftPreviewViewport.ApplyGunsight(effectiveSight);
                _aircraftPreviewViewport.ShowAircraft(aircraftId, effective, loadout);
            }
            else
            {
                _aircraftPreviewViewport.ApplyLivery(effective);
                _aircraftPreviewViewport.ApplyLoadout(loadout);
                _aircraftPreviewViewport.ApplyGunsight(effectiveSight);
            }
        }

        RefreshSinglePlayerAircraftCard(specs, loadoutSummary);
    }

    private void RefreshSinglePlayerAircraftCard(
        SinglePlayerAircraftSpecs specs,
        SinglePlayerLoadoutSummary loadoutSummary)
    {
        if (_singleAircraftCardName is null || _singleAircraftCardDetail is null)
        {
            return;
        }

        string eraShort = LocalizationService.Tr(SinglePlayerAircraftSummaryModel.EraShortLocalizationKey(specs.Era));
        string service = LocalizationService.Tr(specs.ServiceKey);
        _singleAircraftCardName.Text = $"{specs.DisplayName}  ({eraShort} · {service})";

        var lines = new List<string>(2);

        string armamentText = string.IsNullOrEmpty(specs.FixedArmamentSummary)
            ? (specs.DefensiveStationCount > 0
                ? LocalizationService.Tr("single.aircraft_dialog.turret_stations", specs.DefensiveArmamentSummary, specs.DefensiveStationCount)
                : LocalizationService.Tr("gallery.armament.none"))
            : specs.FixedArmamentSummary;
        string loadoutText = loadoutSummary.HasLoadout
            ? loadoutSummary.Name
            : LocalizationService.Tr("single.loadout_none");
        lines.Add(
            $"{LocalizationService.Tr("single.aircraft_card_armament", armamentText)} · " +
            LocalizationService.Tr("single.aircraft_card_loadout", loadoutText));

        string aircraftId = specs.Id;
        AircraftLiverySelection effective = GameSettings.GetEffectiveLivery(aircraftId);
        if (AircraftLiveryRuntime.TryResolve(aircraftId, effective, out ResolvedAircraftLivery resolved))
        {
            string liveryLine = SinglePlayerAircraftSummaryModel.FormatCompactLiveryLine(
                resolved,
                LocalizationService.Tr("single.aircraft_card_unmarked"),
                LocalizationService.Tr("single.aircraft_card_custom"));
            if (!string.IsNullOrWhiteSpace(liveryLine))
            {
                lines.Add(LocalizationService.Tr("single.aircraft_card_livery", liveryLine));
            }
        }

        _singleAircraftCardDetail.Text = string.Join("\n", lines);
    }

    private static string FormatLocalizedPowerplant(SinglePlayerAircraftSpecs specs)
    {
        string kind = specs.PowerplantKind switch
        {
            AircraftPowerplantKind.Rotary => LocalizationService.Tr("single.aircraft_dialog.powerplant_rotary"),
            AircraftPowerplantKind.Turbojet => LocalizationService.Tr("gallery.powerplant.turbojet"),
            AircraftPowerplantKind.Rocket => LocalizationService.Tr("single.aircraft_dialog.powerplant_rocket"),
            _ => LocalizationService.Tr("gallery.powerplant.piston"),
        };
        return $"{specs.EngineCount}× {kind}";
    }

    private static string FormatLocalizedLoadoutDetail(SinglePlayerLoadoutSummary summary)
    {
        if (!summary.HasLoadout)
        {
            return LocalizationService.Tr("single.aircraft_dialog.loadout_clean");
        }

        var parts = new List<string>(3);
        if (!string.IsNullOrEmpty(summary.StoresText))
        {
            string storePart = summary.InternalStoreCount > 0 && summary.ExternalStoreCount == 0
                ? $"{summary.StoresText} ({LocalizationService.Tr("single.aircraft_dialog.loadout_bay_tag")})"
                : summary.StoresText;
            parts.Add(storePart);
        }

        if (!string.IsNullOrEmpty(summary.WeaponAdditionsText))
        {
            parts.Add(summary.ReplaceFixedWeapons
                ? summary.WeaponAdditionsText
                : LocalizationService.Tr("single.aircraft_dialog.loadout_pods", summary.WeaponAdditionsText));
        }

        if (Math.Abs(summary.TotalMassKg) > 0.5)
        {
            string massText = summary.TotalMassKg > 0.0
                ? LocalizationService.Tr(
                    "single.aircraft_dialog.loadout_mass",
                    summary.TotalMassKg.ToString("N0", CultureInfo.InvariantCulture))
                : string.Format(CultureInfo.InvariantCulture, "{0:N0} kg", summary.TotalMassKg);
            parts.Add(massText);
        }

        return string.Join(" · ", parts);
    }

    private void ApplySingleAircraftDialogLocalizedTexts()
    {
        if (_aircraftDialogTitleLabel is not null)
        {
            _aircraftDialogTitleLabel.Text = LocalizationService.Tr("single.aircraft_dialog.title");
        }

        if (_aircraftDialogEraLabel is not null)
        {
            _aircraftDialogEraLabel.Text = LocalizationService.Tr("single.era");
        }

        if (_aircraftDialogSearch is not null)
        {
            _aircraftDialogSearch.PlaceholderText = LocalizationService.Tr("single.aircraft_dialog.search_placeholder");
        }

        if (_aircraftDialogSearchClear is not null)
        {
            _aircraftDialogSearchClear.Text = LocalizationService.Tr("single.search_clear");
        }

        if (_acSpecSectionHeader is not null)
        {
            _acSpecSectionHeader.Text = LocalizationService.Tr("single.aircraft_dialog.specs_section");
        }

        if (_acSpecPowerplantKey is not null) _acSpecPowerplantKey.Text = LocalizationService.Tr("gallery.spec.powerplant");
        if (_acSpecWingspanKey is not null) _acSpecWingspanKey.Text = LocalizationService.Tr("gallery.spec.wingspan");
        if (_acSpecMassKey is not null) _acSpecMassKey.Text = LocalizationService.Tr("gallery.spec.loaded_mass");
        if (_acSpecVneKey is not null) _acSpecVneKey.Text = LocalizationService.Tr("single.aircraft_dialog.max_speed_vne");

        if (_acArmamentSectionHeader is not null)
        {
            _acArmamentSectionHeader.Text = LocalizationService.Tr("single.aircraft_dialog.armament_section");
        }

        if (_acFixedGunsKey is not null) _acFixedGunsKey.Text = LocalizationService.Tr("single.aircraft_dialog.fixed_guns");
        if (_acDefensiveGunsKey is not null) _acDefensiveGunsKey.Text = LocalizationService.Tr("single.aircraft_dialog.defensive_guns");
        if (_acGunsightLabel is not null) _acGunsightLabel.Text = LocalizationService.Tr("gunsight.label");
        if (_acLiverySectionHeader is not null) _acLiverySectionHeader.Text = LocalizationService.Tr("livery.section");
        if (_aircraftDialogBackButton is not null) _aircraftDialogBackButton.Text = LocalizationService.Tr("single.weather_dialog.done");

        _aircraftPreviewViewport?.ApplyLocalizedTexts();
        PopulateAircraftDialogList();
        RefreshAircraftDialogDetails(reloadPreview: false);
    }

    private void SyncAircraftDialogGunsightPicker(string aircraftId)
    {
        if (_acGunsightLabel is null || _acGunsightOption is null)
        {
            return;
        }

        GunsightOption[] options = AircraftGunsightModel.GetOptions(aircraftId);
        bool hasSights = options.Length > 0;
        _acGunsightLabel.Visible = hasSights;
        _acGunsightOption.Visible = hasSights;
        if (!hasSights)
        {
            return;
        }

        string effective = GameSettings.GetEffectiveGunsight(aircraftId);
        bool prevSync = _syncingAircraftPickers;
        _syncingAircraftPickers = true;
        try
        {
            _acGunsightOption.Clear();
            int selIdx = 0;
            for (int i = 0; i < options.Length; i++)
            {
                _acGunsightOption.AddItem(LocalizationService.Tr(options[i].LocaleKey));
                _acGunsightOption.SetItemMetadata(i, options[i].Id);
                if (string.Equals(options[i].Id, effective, StringComparison.Ordinal))
                {
                    selIdx = i;
                }
            }

            if (_acGunsightOption.ItemCount > 0)
            {
                _acGunsightOption.Selected = selIdx;
            }
        }
        finally
        {
            _syncingAircraftPickers = prevSync;
        }
    }
}
