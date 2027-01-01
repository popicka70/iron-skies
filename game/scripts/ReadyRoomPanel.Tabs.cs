using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.Game.UI;

namespace IronSkies.Game;

public sealed partial class ReadyRoomPanel : CanvasLayer
{
    private static readonly double[] ConvergenceOptionsM = [150.0, 200.0, 250.0, 300.0, 350.0, 400.0];

    private Label _airfieldHeading = null!, _airfieldBadgeLabel = null!, _spawnModeHeading = null!, _spawnModeDetailLabel = null!;
    private Label _aircraftHeading = null!, _loadoutHeading = null!, _fuelHeading = null!, _fuelValueLabel = null!, _convergenceHeading = null!;
    private OptionButton _airfieldOption = null!, _aircraftOption = null!, _loadoutOption = null!, _convergenceOption = null!;
    private readonly Button[] _spawnModeButtons = new Button[3];
    private HSlider _fuelSlider = null!;
    private PanelContainer _statusBanner = null!;
    private Label _statusBannerLabel = null!;

    private PanelContainer _metarCard = null!;
    private Label _metarTitleLabel = null!, _metarBodyLabel = null!;
    private WeatherMapPreview _weatherPreview = null!;

    private Label _objEnemyHeader = null!, _objFriendlyHeader = null!, _objDynamicHeader = null!, _objLogisticsHeader = null!, _rosterHeaderLabel = null!;
    private VBoxContainer _objEnemyList = null!, _objFriendlyList = null!, _objDynamicList = null!, _objLogisticsList = null!, _rosterList = null!;

    private OnlineLogisticsStatePacket? _logistics;
    private HBoxContainer? _campaignStrip;
    private PanelContainer _playModeBadgePanel = null!, _paceBadgePanel = null!, _profileBadgePanel = null!;
    private Label _playModeBadgeLabel = null!, _paceBadgeLabel = null!, _profileBadgeLabel = null!;
    private PanelContainer _campaignBadgePanel = null!, _afLogisticsCard = null!;
    private Label _campaignBadgeLabel = null!, _campaignSummaryLabel = null!;
    private Label _afLogisticsReadinessLabel = null!, _afLogisticsPadsLabel = null!, _afLogisticsHintLabel = null!, _transportHintLabel = null!;
    private ProgressBar _afLogisticsReadinessBar = null!;

    public void UpdateLogistics(OnlineLogisticsStatePacket? logistics)
    {
        _logistics = logistics;
        if (!_built) return;
        if (!Visible)
        {
            _uiRefreshPendingWhileHidden = true;
            return;
        }
        _mapModel.UpdateLogistics(logistics);
        RefreshCampaignHeaderStrip();
        RefreshSelectedAirfieldLogisticsCard();
        RefreshObjectivesTab();
        _mapCanvas.QueueRedraw();
    }

    public void RequestMapRedrawIfVisible() { if (_built && Visible) _mapCanvas.QueueRedraw(); }

    public void UpdateGciAlerts(IReadOnlyList<OnlineGciSectorAlert>? alerts)
    {
        _mapModel.SetGciAlerts(alerts);
        if (_built && Visible)
        {
            _mapCanvas.QueueRedraw();
        }
    }

    public void ShowRejectReason(SortieRejectReason reason)
    {
        if (reason == SortieRejectReason.None) { ClearStatusMessage(); return; }
        ShowInlineError(FormatRejectReason(reason));
    }

    public void ShowInlineError(string message)
    {
        if (_statusBanner is null) return;
        _statusBanner.AddThemeStyleboxOverride("panel", MakeBox(DangerBg, DangerBorder, 1, 10.0f, 6.0f));
        _statusBannerLabel.AddThemeColorOverride("font_color", new Color(0.99f, 0.80f, 0.78f));
        _statusBannerLabel.Text = message;
        _statusBanner.Visible = !string.IsNullOrWhiteSpace(message);
    }

    public void ShowInlineWarning(string message)
    {
        if (_statusBanner is null) return;
        _statusBanner.AddThemeStyleboxOverride("panel", MakeBox(new Color(0.24f, 0.18f, 0.06f, 0.95f), ContestedColor, 1, 10.0f, 6.0f));
        _statusBannerLabel.AddThemeColorOverride("font_color", new Color(0.99f, 0.89f, 0.62f));
        _statusBannerLabel.Text = message;
        _statusBanner.Visible = !string.IsNullOrWhiteSpace(message);
    }

    public void ClearStatusMessage()
    {
        if (_statusBanner is null) return;
        _statusBanner.Visible = false;
        _statusBannerLabel.Text = string.Empty;
    }

    private Control BuildSortieTab()
    {
        var scroll = new ScrollContainer { HorizontalScrollMode = ScrollContainer.ScrollMode.Disabled, FollowFocus = true };
        var body = new VBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        body.AddThemeConstantOverride("separation", 7);
        scroll.AddChild(body);
        BuildCampaignHeaderStrip();

        var afHeaderRow = new HBoxContainer();
        afHeaderRow.AddThemeConstantOverride("separation", 6);
        body.AddChild(afHeaderRow);

        _airfieldHeading = MakeLabel(12, TextMuted);
        _airfieldHeading.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        afHeaderRow.AddChild(_airfieldHeading);
        _airfieldBadgeLabel = MakeLabel(11, BrassAccent, HorizontalAlignment.Right);
        afHeaderRow.AddChild(_airfieldBadgeLabel);

        _airfieldOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 30.0f) };
        RegisterScale(_airfieldOption, 13);
        _airfieldOption.ItemSelected += idx =>
        {
            if (_syncingUi) return;
            _selectedAirfieldId = _airfieldOption.GetItemMetadata((int)idx).AsString();
            ClearStatusMessage();
            RefreshSortieTab();
            RefreshWeatherTab();
            RefreshMapSelection();
            RefreshFlyButtonState();
        };
        body.AddChild(_airfieldOption);

        _afLogisticsCard = new PanelContainer { Visible = false };
        _afLogisticsCard.AddThemeStyleboxOverride("panel", MakeBox(SubCardBg, SubtleBorder, 1, 8.0f, 5.0f));
        body.AddChild(_afLogisticsCard);
        var afLogCol = MakeListContainer(_afLogisticsCard);
        _afLogisticsReadinessLabel = MakeLabel(11, TextIvory); afLogCol.AddChild(_afLogisticsReadinessLabel);
        _afLogisticsReadinessBar = new ProgressBar { MinValue = 0.0, MaxValue = 100.0, Value = 100.0, ShowPercentage = false, CustomMinimumSize = new Vector2(0.0f, 6.0f) };
        _afLogisticsReadinessBar.AddThemeStyleboxOverride("background", MakeBox(new Color(0.05f, 0.07f, 0.09f, 0.95f), SubtleBorder, 1, 0, 0));
        afLogCol.AddChild(_afLogisticsReadinessBar);
        _afLogisticsPadsLabel = MakeLabel(11, TextMuted); afLogCol.AddChild(_afLogisticsPadsLabel);
        _afLogisticsHintLabel = MakeLabel(10, ContestedColor);
        _afLogisticsHintLabel.AutowrapMode = TextServer.AutowrapMode.WordSmart;
        _afLogisticsHintLabel.Visible = false; afLogCol.AddChild(_afLogisticsHintLabel);

        _spawnModeHeading = MakeLabel(12, TextMuted);
        body.AddChild(_spawnModeHeading);
        var spawnRow = new HBoxContainer();
        spawnRow.AddThemeConstantOverride("separation", 5);
        body.AddChild(spawnRow);

        SpawnKind[] kinds = [SpawnKind.ApronPad, SpawnKind.RunwayThreshold, SpawnKind.AirSpawnGate];
        for (int i = 0; i < kinds.Length; i++)
        {
            SpawnKind kind = kinds[i];
            var btn = new Button { ToggleMode = true, SizeFlagsHorizontal = Control.SizeFlags.ExpandFill, CustomMinimumSize = new Vector2(0.0f, 28.0f) };
            RegisterScale(btn, 11);
            btn.Pressed += () => { if (_syncingUi) return; _selectedSpawnKind = kind; SyncSpawnModeButtons(); RefreshSpawnModeDetail(); };
            spawnRow.AddChild(btn);
            _spawnModeButtons[i] = btn;
        }

        _spawnModeDetailLabel = MakeLabel(11, TextMuted);
        _spawnModeDetailLabel.AutowrapMode = TextServer.AutowrapMode.WordSmart;
        body.AddChild(_spawnModeDetailLabel);

        _aircraftHeading = MakeLabel(12, TextMuted);
        body.AddChild(_aircraftHeading);
        _aircraftOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 30.0f) };
        RegisterScale(_aircraftOption, 13);
        _aircraftOption.ItemSelected += idx =>
        {
            if (_syncingUi) return;
            _selectedAircraftId = _aircraftOption.GetItemMetadata((int)idx).AsString();
            ClearStatusMessage();
            PopulateLoadoutsForSelectedAircraft();
            RefreshFlyButtonState();
        };
        body.AddChild(_aircraftOption);

        _loadoutHeading = MakeLabel(12, TextMuted);
        body.AddChild(_loadoutHeading);
        _loadoutOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 30.0f) };
        RegisterScale(_loadoutOption, 13);
        _loadoutOption.ItemSelected += idx => { if (!_syncingUi) { _selectedLoadout = _loadoutOption.GetItemMetadata((int)idx).AsString(); RefreshTransportHint(); } };
        body.AddChild(_loadoutOption);
        _transportHintLabel = MakeLabel(10, new Color(0.32f, 0.90f, 0.76f, 1.0f));
        _transportHintLabel.AutowrapMode = TextServer.AutowrapMode.WordSmart;
        _transportHintLabel.Visible = false;
        body.AddChild(_transportHintLabel);

        var fuelRow = new HBoxContainer();
        body.AddChild(fuelRow);
        _fuelHeading = MakeLabel(12, TextMuted);
        _fuelHeading.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        fuelRow.AddChild(_fuelHeading);
        _fuelValueLabel = MakeLabel(12, TextIvory, HorizontalAlignment.Right);
        _fuelValueLabel.Text = "80%";
        fuelRow.AddChild(_fuelValueLabel);

        _fuelSlider = new HSlider { MinValue = 30.0, MaxValue = 100.0, Step = 5.0, Value = 80.0, CustomMinimumSize = new Vector2(0.0f, 22.0f) };
        _fuelSlider.ValueChanged += val => { _selectedFuelFraction = Math.Clamp(val / 100.0, 0.30, 1.00); _fuelValueLabel.Text = $"{Mathf.RoundToInt((float)val)}%"; };
        body.AddChild(_fuelSlider);

        var convRow = new HBoxContainer();
        convRow.AddThemeConstantOverride("separation", 8);
        body.AddChild(convRow);
        _convergenceHeading = MakeLabel(12, TextMuted);
        _convergenceHeading.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        _convergenceHeading.SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        convRow.AddChild(_convergenceHeading);

        _convergenceOption = new OptionButton { CustomMinimumSize = new Vector2(128.0f, 28.0f) };
        RegisterScale(_convergenceOption, 12);
        for (int i = 0; i < ConvergenceOptionsM.Length; i++)
        {
            double meters = ConvergenceOptionsM[i];
            _convergenceOption.AddItem($"{(int)meters} m");
            _convergenceOption.SetItemMetadata(i, meters);
            if (Math.Abs(meters - _selectedConvergenceM) < 1.0) _convergenceOption.Selected = i;
        }
        _convergenceOption.ItemSelected += idx => _selectedConvergenceM = _convergenceOption.GetItemMetadata((int)idx).AsDouble();
        convRow.AddChild(_convergenceOption);

        _statusBanner = new PanelContainer { Visible = false };
        body.AddChild(_statusBanner);
        _statusBannerLabel = MakeLabel(12, TextIvory);
        _statusBannerLabel.AutowrapMode = TextServer.AutowrapMode.WordSmart;
        _statusBanner.AddChild(_statusBannerLabel);
        return scroll;
    }

    private Control BuildWeatherTab()
    {
        var box = new VBoxContainer();
        box.AddThemeConstantOverride("separation", 6);

        _metarCard = new PanelContainer();
        _metarCard.AddThemeStyleboxOverride("panel", MakeBox(SubCardBg, SubtleBorder, 1, 10.0f, 6.0f));
        box.AddChild(_metarCard);

        var metarCol = new VBoxContainer();
        metarCol.AddThemeConstantOverride("separation", 2);
        _metarCard.AddChild(metarCol);
        _metarTitleLabel = MakeLabel(11, BrassAccent);
        metarCol.AddChild(_metarTitleLabel);
        _metarBodyLabel = MakeLabel(11, TextIvory);
        _metarBodyLabel.AutowrapMode = TextServer.AutowrapMode.WordSmart;
        metarCol.AddChild(_metarBodyLabel);

        _weatherPreview = new WeatherMapPreview { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill, SizeFlagsVertical = Control.SizeFlags.ExpandFill };
        _weatherPreview.SetLayer(WeatherMapLayer.Radar);
        box.AddChild(_weatherPreview);
        return box;
    }

    private Control BuildObjectivesTab()
    {
        var scroll = new ScrollContainer { HorizontalScrollMode = ScrollContainer.ScrollMode.Disabled, FollowFocus = true };
        var body = new VBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        body.AddThemeConstantOverride("separation", 8);
        scroll.AddChild(body);

        _objEnemyHeader = MakeLabel(12, AxisColor);
        body.AddChild(_objEnemyHeader);
        _objEnemyList = MakeListContainer(body);

        _objFriendlyHeader = MakeLabel(12, AlliesColor);
        body.AddChild(_objFriendlyHeader);
        _objFriendlyList = MakeListContainer(body);

        _objDynamicHeader = MakeLabel(12, BrassAccent);
        body.AddChild(_objDynamicHeader);
        _objDynamicList = MakeListContainer(body);

        _objLogisticsHeader = MakeLabel(12, new Color(0.32f, 0.90f, 0.76f, 1.0f));
        body.AddChild(_objLogisticsHeader);
        _objLogisticsList = MakeListContainer(body);
        return scroll;
    }

    private Control BuildRosterTab()
    {
        var box = new VBoxContainer();
        box.AddThemeConstantOverride("separation", 6);
        _rosterHeaderLabel = MakeLabel(12, BrassAccent);
        box.AddChild(_rosterHeaderLabel);

        var scroll = new ScrollContainer
        {
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
            SizeFlagsVertical = Control.SizeFlags.ExpandFill,
            HorizontalScrollMode = ScrollContainer.ScrollMode.Disabled,
        };
        box.AddChild(scroll);
        _rosterList = MakeListContainer(scroll);
        return box;
    }

    private static VBoxContainer MakeListContainer(Node parent)
    {
        var v = new VBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        v.AddThemeConstantOverride("separation", 4);
        parent.AddChild(v);
        return v;
    }

    private void EnsureValidSelectedAirfield()
    {
        if (_briefing is null) { _selectedAirfieldId = string.Empty; return; }
        string? firstMatch = null;
        string? preferredMatch = null;
        SpawnKind prefSpawn = _briefing.PreferredDefaultSpawn;
        for (int i = 0; i < _briefing.Airfields.Count; i++)
        {
            OnlineBriefingAirfield af = _briefing.Airfields[i];
            if (!string.Equals(af.Coalition, _selectedCoalition, StringComparison.OrdinalIgnoreCase)) continue;
            if (string.Equals(af.AirfieldId, _selectedAirfieldId, StringComparison.OrdinalIgnoreCase)) return;
            if (firstMatch is null || (af.Operational && !IsAirfieldOperational(firstMatch))) firstMatch = af.AirfieldId;
            if (preferredMatch is null && af.Operational && IsSpawnKindAllowed(af.SpawnModes, prefSpawn))
                preferredMatch = af.AirfieldId;
        }

        _selectedAirfieldId = preferredMatch ?? firstMatch ?? string.Empty;
    }

    private bool IsAirfieldOperational(string airfieldId)
    {
        if (_briefing is null) return false;
        for (int i = 0; i < _briefing.Airfields.Count; i++)
            if (string.Equals(_briefing.Airfields[i].AirfieldId, airfieldId, StringComparison.OrdinalIgnoreCase))
                return _briefing.Airfields[i].Operational;
        return false;
    }

    private bool TryGetSelectedAirfield(out OnlineBriefingAirfield airfield)
    {
        airfield = default;
        if (_briefing is null) return false;
        for (int i = 0; i < _briefing.Airfields.Count; i++)
            if (string.Equals(_briefing.Airfields[i].AirfieldId, _selectedAirfieldId, StringComparison.OrdinalIgnoreCase))
            { airfield = _briefing.Airfields[i]; return true; }
        return false;
    }

    private void RefreshSortieTab()
    {
        if (_briefing is null || _airfieldOption is null) return;
        _syncingUi = true;
        try
        {
            _airfieldOption.Clear();
            int selIdx = -1;
            for (int i = 0; i < _briefing.Airfields.Count; i++)
            {
                OnlineBriefingAirfield af = _briefing.Airfields[i];
                if (!string.Equals(af.Coalition, _selectedCoalition, StringComparison.OrdinalIgnoreCase)) continue;
                int idx = _airfieldOption.ItemCount;
                byte liveReadiness = _mapModel.TryGetAirfieldLogistics(af.AirfieldId, out OnlineLogisticsAirfield laf)
                    ? laf.ReadinessPercent : af.ReadinessPercent;
                string airTag = af.HasAirSpawnGate
                    ? $" · {LocalizationService.Tr("online.ready.air_gate_short", Mathf.RoundToInt((float)af.AirGateAltitudeM))}"
                    : string.Empty;
                string suffix = af.Operational
                    ? $"[{FormatTierLabel(af.Tier)} · {liveReadiness}%{airTag}]"
                    : $"[{LocalizationService.Tr("online.ready.closed")}]";
                _airfieldOption.AddItem($"{_mapModel.GetFullAirfieldName(af.AirfieldId)}  {suffix}");
                _airfieldOption.SetItemMetadata(idx, af.AirfieldId);
                if (string.Equals(af.AirfieldId, _selectedAirfieldId, StringComparison.OrdinalIgnoreCase)) selIdx = idx;
            }

            if (selIdx >= 0) _airfieldOption.Selected = selIdx;
            else if (_airfieldOption.ItemCount > 0) { _airfieldOption.Selected = 0; _selectedAirfieldId = _airfieldOption.GetItemMetadata(0).AsString(); }

            if (TryGetSelectedAirfield(out OnlineBriefingAirfield selectedAf))
            {
                _airfieldBadgeLabel.Text = selectedAf.Operational
                    ? $"{FormatTierLabel(selectedAf.Tier)}  ·  {LocalizationService.Tr("online.ready.readiness", selectedAf.ReadinessPercent)}"
                    : LocalizationService.Tr("online.ready.closed");
                _airfieldBadgeLabel.AddThemeColorOverride("font_color", selectedAf.Operational ? BrassAccent : AxisColor);

                if (!IsSpawnKindAllowed(selectedAf.SpawnModes, _selectedSpawnKind))
                {
                    if (IsSpawnKindAllowed(selectedAf.SpawnModes, _briefing.PreferredDefaultSpawn))
                        _selectedSpawnKind = _briefing.PreferredDefaultSpawn;
                    else
                        _selectedSpawnKind = (selectedAf.SpawnModes & SpawnModeFlags.Runway) != 0 ? SpawnKind.RunwayThreshold
                            : (selectedAf.SpawnModes & SpawnModeFlags.Apron) != 0 ? SpawnKind.ApronPad : SpawnKind.AirSpawnGate;
                }

                SyncSpawnModeButtons();
                RefreshSpawnModeDetail();
                PopulateAircraftForAirfield(selectedAf);
                PopulateLoadoutsForSelectedAircraft();
            }

            RefreshSelectedAirfieldLogisticsCard();
        }
        finally { _syncingUi = false; }
    }

    private void SyncSpawnModeButtons()
    {
        if (!TryGetSelectedAirfield(out OnlineBriefingAirfield af)) return;
        SpawnKind[] kinds = [SpawnKind.ApronPad, SpawnKind.RunwayThreshold, SpawnKind.AirSpawnGate];
        for (int i = 0; i < kinds.Length; i++)
        {
            bool allowed = IsSpawnKindAllowed(af.SpawnModes, kinds[i]);
            bool active = allowed && _selectedSpawnKind == kinds[i];
            Button btn = _spawnModeButtons[i];
            btn.Disabled = !allowed;
            btn.SetPressedNoSignal(active);
            StyleBoxFlat st = MakeBox(active ? new Color(0.14f, 0.25f, 0.34f, 0.98f) : SubCardBg, active ? BrassAccent : SubtleBorder, active ? 2 : 1, 6.0f, 3.0f);
            btn.AddThemeStyleboxOverride("normal", st);
            btn.AddThemeStyleboxOverride("pressed", st);
            btn.AddThemeStyleboxOverride("disabled", MakeBox(new Color(0.06f, 0.07f, 0.09f, 0.65f), new Color(0.20f, 0.24f, 0.28f, 0.45f), 1, 6.0f, 3.0f));
            btn.AddThemeColorOverride("font_color", active ? BrassAccent : TextIvory);
            btn.AddThemeColorOverride("font_disabled_color", new Color(0.42f, 0.46f, 0.50f));
        }
    }

    private void RefreshSpawnModeDetail()
    {
        if (!TryGetSelectedAirfield(out OnlineBriefingAirfield af)) { _spawnModeDetailLabel.Text = string.Empty; return; }
        string airGateKey = _briefing?.MissionProfile switch
        {
            OnlineMissionProfile.BlitzWaveDefense => "online.ready.spawn_desc.air_gate_blitz",
            OnlineMissionProfile.FastAirCombat => "online.ready.spawn_desc.air_gate_fast",
            OnlineMissionProfile.LongRangeBomber => "online.ready.spawn_desc.air_gate_bomber",
            OnlineMissionProfile.BomberSwarmDefense => "online.ready.spawn_desc.air_gate_defense",
            _ => "online.ready.spawn_desc.air_gate",
        };
        _spawnModeDetailLabel.Text = _selectedSpawnKind switch
        {
            SpawnKind.ApronPad => LocalizationService.Tr("online.ready.spawn_desc.apron"),
            SpawnKind.RunwayThreshold => LocalizationService.Tr("online.ready.spawn_desc.runway"),
            SpawnKind.AirSpawnGate when af.HasAirSpawnGate => LocalizationService.Tr(
                airGateKey, Mathf.RoundToInt((float)af.AirGateAltitudeM), Mathf.RoundToInt((float)af.AirGateHeadingDeg)),
            _ => string.Empty,
        };
        if (_briefing is { MissionAssignedAircraft: true } && !string.IsNullOrWhiteSpace(_selectedAircraftId))
        {
            string note = LocalizationService.Tr(
                "online.blitz.assigned_aircraft_note",
                AircraftRegistry.DisplayNameFor(_selectedAircraftId));
            _spawnModeDetailLabel.Text = string.IsNullOrEmpty(_spawnModeDetailLabel.Text)
                ? note
                : $"{_spawnModeDetailLabel.Text}\n{note}";
        }
    }

    private void PopulateAircraftForAirfield(OnlineBriefingAirfield af)
    {
        _aircraftOption.Clear();
        int matchIdx = -1, firstAvailIdx = -1;
        for (int i = 0; i < af.Planeset.Count; i++)
        {
            OnlineBriefingPlaneStock ps = af.Planeset[i];
            string stockTag = ps.MaxStock < 0
                ? LocalizationService.Tr("online.ready.stock_unlimited")
                : LocalizationService.Tr("online.ready.stock_count", ps.AvailableStock, ps.MaxStock);
            int idx = _aircraftOption.ItemCount;
            _aircraftOption.AddItem($"{AircraftRegistry.DisplayNameFor(ps.AircraftId)}  [{stockTag}]");
            _aircraftOption.SetItemMetadata(idx, ps.AircraftId);
            bool hasStock = ps.MaxStock < 0 || ps.AvailableStock > 0;
            _aircraftOption.SetItemDisabled(idx, !hasStock);
            if (hasStock && firstAvailIdx < 0) firstAvailIdx = idx;
            if (hasStock && string.Equals(ps.AircraftId, _selectedAircraftId, StringComparison.OrdinalIgnoreCase)) matchIdx = idx;
        }

        int pick = matchIdx >= 0 ? matchIdx : firstAvailIdx;
        if (_briefing is { MissionAssignedAircraft: true } && !string.IsNullOrWhiteSpace(_briefing.AssignedAircraftId))
        {
            for (int i = 0; i < _aircraftOption.ItemCount; i++)
            {
                if (string.Equals(_aircraftOption.GetItemMetadata(i).AsString(), _briefing.AssignedAircraftId, StringComparison.OrdinalIgnoreCase))
                {
                    pick = i;
                    break;
                }
            }
        }
        if (pick >= 0) { _aircraftOption.Selected = pick; _selectedAircraftId = _aircraftOption.GetItemMetadata(pick).AsString(); }
        else _selectedAircraftId = string.Empty;
        _aircraftOption.Disabled = _briefing is { MissionAssignedAircraft: true };
    }

    private void PopulateLoadoutsForSelectedAircraft()
    {
        _loadoutOption.Clear();
        if (!TryGetSelectedAirfield(out OnlineBriefingAirfield af) || string.IsNullOrEmpty(_selectedAircraftId)) { _selectedLoadout = string.Empty; return; }
        OnlineBriefingPlaneStock? found = null;
        for (int i = 0; i < af.Planeset.Count; i++)
            if (string.Equals(af.Planeset[i].AircraftId, _selectedAircraftId, StringComparison.OrdinalIgnoreCase)) { found = af.Planeset[i]; break; }
        if (found is null) { _selectedLoadout = string.Empty; return; }

        OnlineBriefingPlaneStock stock = found.Value;
        LoadoutDefinition[] installed = StoreCatalog.LoadFor(_selectedAircraftId);
        var installedNames = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        for (int i = 0; i < installed.Length; i++) installedNames.Add(installed[i].Name);

        var allowed = new List<string>();
        if (stock.AllowedLoadouts.Count == 0)
        {
            allowed.Add(string.Empty);
            for (int i = 0; i < installed.Length; i++) allowed.Add(installed[i].Name);
        }
        else
        {
            for (int i = 0; i < stock.AllowedLoadouts.Count; i++)
                if (string.IsNullOrEmpty(stock.AllowedLoadouts[i]) || installedNames.Contains(stock.AllowedLoadouts[i]))
                    allowed.Add(stock.AllowedLoadouts[i]);
        }

        int selIdx = 0;
        for (int i = 0; i < allowed.Count; i++)
        {
            string name = allowed[i];
            string display = string.IsNullOrEmpty(name)
                ? LocalizationService.Tr("online.ready.loadout_clean")
                : (string.Equals(name, OnlineTransportModel.CargoLoadoutId, StringComparison.OrdinalIgnoreCase)
                    ? LocalizationService.Tr("online.transport.loadout.supply_cargo")
                    : (string.Equals(name, OnlineTransportModel.ParatroopLoadoutId, StringComparison.OrdinalIgnoreCase)
                        ? LocalizationService.Tr("online.transport.loadout.paratroop_stick")
                        : name));
            _loadoutOption.AddItem(display);
            _loadoutOption.SetItemMetadata(i, name);
            if (string.Equals(name, _selectedLoadout, StringComparison.OrdinalIgnoreCase)) selIdx = i;
        }

        if (_loadoutOption.ItemCount > 0) { _loadoutOption.Selected = selIdx; _selectedLoadout = _loadoutOption.GetItemMetadata(selIdx).AsString(); }
        else _selectedLoadout = string.Empty;
        RefreshTransportHint();
    }

    private void RefreshWeatherTab()
    {
        if (_metarBodyLabel is null || _weatherPreview is null) return;
        _metarTitleLabel.Text = LocalizationService.Tr("online.weather.metar_header");
        if (TryGetSelectedAirfield(out OnlineBriefingAirfield af))
        {
            double simSec = _briefing is not null ? _briefing.ElapsedSeconds + _localElapsedOffsetS : 0.0;
            _metarBodyLabel.Text = OnlineBriefingMapModel.FormatMetarSummary(
                _weatherPreset, _mapModel.GetFullAirfieldName(af.AirfieldId), af.Lat, af.Lon, _mapModel.GetRunwayHeadingDeg(af.AirfieldId), simSec);
            _weatherPreview.SetSpawnLocation(af.Lat, af.Lon, _mapModel.GetShortAirfieldName(af.AirfieldId));
        }
        else
        {
            _metarBodyLabel.Text = LocalizationService.Tr("online.weather.no_data");
        }

        _weatherPreview.SetPreset(_weatherPreset);
    }

    private void RefreshObjectivesTab()
    {
        if (_objEnemyList is null) return;
        ClearChildren(_objEnemyList);
        ClearChildren(_objFriendlyList);
        ClearChildren(_objDynamicList);
        RefreshLogisticsObjectivesSection();
        if (_objectives is null) return;

        int enemyCount = 0, friendlyCount = 0;
        for (int i = 0; i < _objectives.StaticTargets.Count; i++)
        {
            OnlineStaticTargetStatus t = _objectives.StaticTargets[i];
            bool isFriendly = string.Equals(t.OwnerCoalition, _selectedCoalition, StringComparison.OrdinalIgnoreCase);
            if (isFriendly) { friendlyCount++; _objFriendlyList.AddChild(BuildTargetRow(t, isFriendly: true)); }
            else { enemyCount++; _objEnemyList.AddChild(BuildTargetRow(t, isFriendly: false)); }
        }

        if (enemyCount == 0) AddEmptyNote(_objEnemyList, "online.obj.none");
        if (friendlyCount == 0) AddEmptyNote(_objFriendlyList, "online.obj.none");

        if (_objectives.DynamicTasks.Count == 0)
        {
            AddEmptyNote(_objDynamicList, "online.obj.dynamic_placeholder");
        }
        else
        {
            for (int i = 0; i < _objectives.DynamicTasks.Count; i++)
            {
                _objDynamicList.AddChild(BuildDynamicTaskRow(_objectives.DynamicTasks[i]));
            }
        }
    }

    private Control BuildDynamicTaskRow(OnlineDynamicTaskSlot task)
    {
        OnlineTaskKind kind = (OnlineTaskKind)task.Kind;
        OnlineTaskStatus status = (OnlineTaskStatus)task.Status;
        bool isActive = status == OnlineTaskStatus.Active;
        Color reconCol = new(0.32f, 0.90f, 0.76f, 1.0f);
        Color accent = task.RevealedByRecon
            ? reconCol
            : status switch
            {
                OnlineTaskStatus.Succeeded => FlyGreenBorder,
                OnlineTaskStatus.Failed or OnlineTaskStatus.Expired => AxisColor,
                _ => kind == OnlineTaskKind.AerialRecon ? ContestedColor : BrassAccent,
            };

        var panel = new PanelContainer();
        panel.AddThemeStyleboxOverride("panel", MakeBox(SubCardBg, task.RevealedByRecon ? reconCol : SubtleBorder, 1, 8.0f, 5.0f));
        var col = new VBoxContainer();
        col.AddThemeConstantOverride("separation", 3);
        panel.AddChild(col);

        var top = new HBoxContainer();
        top.AddThemeConstantOverride("separation", 6);
        col.AddChild(top);

        Label titleLbl = MakeLabel(12, isActive ? TextIvory : TextMuted, registerStaticScale: false);
        titleLbl.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        titleLbl.AutowrapMode = TextServer.AutowrapMode.WordSmart;
        titleLbl.Text = LocalizationService.Tr(task.TitleKey);
        top.AddChild(titleLbl);

        Label metaLbl = MakeLabel(11, accent, HorizontalAlignment.Right, registerStaticScale: false);
        metaLbl.Text = isActive
            ? $"{task.ProgressPercent}%  ·  {FormatRemainingMmSs(task.TimeRemainingS)}"
            : FormatDynamicTaskStatus(status);
        top.AddChild(metaLbl);

        if (task.RevealedByRecon || (kind == OnlineTaskKind.AerialRecon && isActive))
        {
            Label badgeLbl = MakeLabel(10, task.RevealedByRecon ? reconCol : ContestedColor, registerStaticScale: false);
            badgeLbl.Text = task.RevealedByRecon
                ? $"[{LocalizationService.Tr("online.task.recon_revealed")}]"
                : $"[{LocalizationService.Tr("online.task.recon_search")}]";
            col.AddChild(badgeLbl);
        }

        var bar = new ProgressBar
        {
            MinValue = 0.0, MaxValue = 100.0, Value = task.ProgressPercent,
            ShowPercentage = false, CustomMinimumSize = new Vector2(0.0f, 5.0f),
        };
        bar.AddThemeStyleboxOverride("background", MakeBox(new Color(0.05f, 0.07f, 0.09f, 0.95f), SubtleBorder, 1, 0, 0));
        bar.AddThemeStyleboxOverride("fill", MakeBox(accent, accent, 0, 0, 0));
        col.AddChild(bar);
        return panel;
    }

    internal static string FormatDynamicTaskStatus(OnlineTaskStatus status) => status switch
    {
        OnlineTaskStatus.Succeeded => LocalizationService.Tr("online.task.status.succeeded"),
        OnlineTaskStatus.Failed => LocalizationService.Tr("online.task.status.failed"),
        OnlineTaskStatus.Expired => LocalizationService.Tr("online.task.status.expired"),
        _ => LocalizationService.Tr("online.task.status.active"),
    };

    internal static string FormatRemainingMmSs(double seconds)
    {
        int total = Math.Max(0, (int)Math.Ceiling(double.IsFinite(seconds) ? seconds : 0.0));
        return string.Create(CultureInfo.InvariantCulture, $"{total / 60:00}:{total % 60:00}");
    }

    private void AddEmptyNote(VBoxContainer parent, string key)
    {
        Label lbl = MakeLabel(11, TextMuted, registerStaticScale: false);
        lbl.AutowrapMode = TextServer.AutowrapMode.WordSmart;
        lbl.Text = LocalizationService.Tr(key);
        parent.AddChild(lbl);
    }

    private Control BuildTargetRow(OnlineStaticTargetStatus t, bool isFriendly) => BuildMeterCard(
        $"{t.Name}  ({FormatTargetKindLabel(t.Kind)})", t.Destroyed ? TextMuted : TextIvory, 12,
        t.Destroyed ? LocalizationService.Tr("online.obj.destroyed") : $"{t.HealthPercent}%",
        t.Destroyed ? AxisColor : (isFriendly ? AlliesColor : BrassAccent), 11,
        SubtleBorder, t.Destroyed ? 0.0 : t.HealthPercent, isFriendly ? AlliesColor : AxisColor, 6.0f);

    private Control BuildMeterCard(
        string lhsText, Color lhsCol, int lhsPx, string rhsText, Color rhsCol, int rhsPx,
        Color border, double barValue, Color barCol, float barHeight)
    {
        var panel = new PanelContainer();
        panel.AddThemeStyleboxOverride("panel", MakeBox(SubCardBg, border, 1, 8.0f, 4.0f));
        var box = MakeListContainer(panel);
        var top = new HBoxContainer(); top.AddThemeConstantOverride("separation", 6); box.AddChild(top);
        Label lhs = MakeLabel(lhsPx, lhsCol, registerStaticScale: false); lhs.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill; lhs.Text = lhsText; top.AddChild(lhs);
        Label rhs = MakeLabel(rhsPx, rhsCol, HorizontalAlignment.Right, registerStaticScale: false); rhs.Text = rhsText; top.AddChild(rhs);
        if (barValue >= 0.0)
        {
            var bar = new ProgressBar { MinValue = 0.0, MaxValue = 100.0, Value = barValue, ShowPercentage = false, CustomMinimumSize = new Vector2(0.0f, barHeight) };
            bar.AddThemeStyleboxOverride("background", MakeBox(new Color(0.05f, 0.07f, 0.09f, 0.95f), SubtleBorder, 1, 0, 0));
            bar.AddThemeStyleboxOverride("fill", MakeBox(barCol, barCol, 0, 0, 0));
            box.AddChild(bar);
        }
        return panel;
    }

    private void RefreshRosterTab()
    {
        if (_rosterList is null) return;
        ClearChildren(_rosterList);
        int count = _roster?.Entries.Count ?? 0;
        _rosterHeaderLabel.Text = LocalizationService.Tr("online.roster.header_count", count);
        if (_roster is null || _roster.Entries.Count == 0) { AddEmptyNote(_rosterList, "admin.no_players"); return; }

        for (int i = 0; i < _roster.Entries.Count; i++)
        {
            OnlineRosterEntry e = _roster.Entries[i];
            bool isSelf = _localPeerId != 0 && e.PeerId == _localPeerId;
            var card = new PanelContainer();
            card.AddThemeStyleboxOverride("panel", MakeBox(SubCardBg, isSelf ? BrassAccent : SubtleBorder, 1, 8.0f, 5.0f));
            var row = new HBoxContainer();
            row.AddThemeConstantOverride("separation", 6);
            card.AddChild(row);

            Color colTint = _briefing is not null && _briefing.Coalitions.Count > 0
                && string.Equals(e.Coalition, _briefing.Coalitions[0].Id, StringComparison.OrdinalIgnoreCase)
                ? AlliesColor : (string.IsNullOrEmpty(e.Coalition) ? TextMuted : AxisColor);

            Label nameCol = MakeLabel(12, isSelf ? BrassAccent : colTint, registerStaticScale: false);
            nameCol.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
            nameCol.AutowrapMode = TextServer.AutowrapMode.WordSmart;
            string acName = string.IsNullOrWhiteSpace(e.AircraftId) ? "—" : AircraftRegistry.DisplayNameFor(e.AircraftId);
            string baseName = _mapModel.GetShortAirfieldName(e.AirfieldId);
            string status = LocalizationService.Tr(e.InFlight ? "online.roster.in_flight" : "online.roster.ready_room");
            nameCol.Text = string.IsNullOrEmpty(baseName)
                ? $"{e.Callsign}  ·  {acName}  ({status})"
                : $"{e.Callsign}  ·  {acName}  @ {baseName}  ({status})";
            row.AddChild(nameCol);

            Label statsCol = MakeLabel(11, TextIvory, HorizontalAlignment.Right, registerStaticScale: false);
            statsCol.Text = string.Format(CultureInfo.InvariantCulture, "{0}/{1}/{2}  ·  {3}", e.AirKills, e.GroundKills, e.RtbCount, e.Score);
            row.AddChild(statsCol);
            _rosterList.AddChild(card);
        }
    }

    private void RefreshFlyButtonState()
    {
        _flyButton.Disabled = !(_briefing is not null && !_briefing.InDebrief
            && TryGetSelectedAirfield(out OnlineBriefingAirfield af) && af.Operational && !string.IsNullOrEmpty(_selectedAircraftId));
    }

    private void ApplyTabsLocalization()
    {
        if (_airfieldHeading is null) return;
        _airfieldHeading.Text = LocalizationService.Tr("online.ready.airfield");
        _spawnModeHeading.Text = LocalizationService.Tr("online.ready.spawnpoint");
        _spawnModeButtons[0].Text = LocalizationService.Tr("online.ready.spawn.apron");
        _spawnModeButtons[1].Text = LocalizationService.Tr("online.ready.spawn.runway");
        _spawnModeButtons[2].Text = LocalizationService.Tr("online.ready.spawn.air_gate");
        _aircraftHeading.Text = LocalizationService.Tr("single.aircraft");
        _loadoutHeading.Text = LocalizationService.Tr("single.loadout");
        _fuelHeading.Text = LocalizationService.Tr("online.ready.fuel");
        _convergenceHeading.Text = LocalizationService.Tr("online.ready.convergence");
        _objEnemyHeader.Text = LocalizationService.Tr("online.obj.enemy_targets");
        _objFriendlyHeader.Text = LocalizationService.Tr("online.obj.friendly_assets");
        _objDynamicHeader.Text = LocalizationService.Tr("online.obj.dynamic_tasks");
        _objLogisticsHeader.Text = LocalizationService.Tr("online.logistics.section_title");
        RefreshCampaignHeaderStrip();
        RefreshSelectedAirfieldLogisticsCard();
        RefreshTransportHint();
        _weatherPreview?.ApplyLocalizedTexts();
    }

    private void BuildCampaignHeaderStrip()
    {
        if (_campaignStrip is not null || _missionStateBadge?.GetParent()?.GetParent()?.GetParent() is not VBoxContainer outer) return;
        _campaignStrip = new HBoxContainer { Visible = false }; _campaignStrip.AddThemeConstantOverride("separation", 8);
        outer.AddChild(_campaignStrip); outer.MoveChild(_campaignStrip, 1);
        _playModeBadgePanel = new PanelContainer(); _playModeBadgePanel.AddThemeStyleboxOverride("panel", MakeBox(SubCardBg, BrassBorder, 1, 8.0f, 2.0f));
        _campaignStrip.AddChild(_playModeBadgePanel);
        _playModeBadgeLabel = MakeLabel(11, BrassAccent); _playModeBadgePanel.AddChild(_playModeBadgeLabel);
        _paceBadgePanel = new PanelContainer(); _paceBadgePanel.AddThemeStyleboxOverride("panel", MakeBox(SubCardBg, ContestedColor, 1, 8.0f, 2.0f));
        _campaignStrip.AddChild(_paceBadgePanel);
        _paceBadgeLabel = MakeLabel(11, ContestedColor); _paceBadgePanel.AddChild(_paceBadgeLabel);
        _profileBadgePanel = new PanelContainer(); _profileBadgePanel.AddThemeStyleboxOverride("panel", MakeBox(SubCardBg, SubtleBorder, 1, 8.0f, 2.0f));
        _campaignStrip.AddChild(_profileBadgePanel);
        _profileBadgeLabel = MakeLabel(11, TextIvory); _profileBadgePanel.AddChild(_profileBadgeLabel);
        _campaignBadgePanel = new PanelContainer(); _campaignBadgePanel.AddThemeStyleboxOverride("panel", MakeBox(SubCardBg, BrassAccent, 1, 8.0f, 2.0f));
        _campaignStrip.AddChild(_campaignBadgePanel);
        _campaignBadgeLabel = MakeLabel(11, BrassAccent); _campaignBadgePanel.AddChild(_campaignBadgeLabel);
        _campaignSummaryLabel = MakeLabel(11, TextMuted); _campaignSummaryLabel.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill; _campaignSummaryLabel.SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        _campaignStrip.AddChild(_campaignSummaryLabel);
    }

    private void RefreshCampaignHeaderStrip()
    {
        if (_campaignStrip is null) return;
        if (_briefing is null && _logistics is null) { _campaignStrip.Visible = false; return; }
        _campaignStrip.Visible = true;

        if (_briefing is not null)
        {
            bool isCoop = _briefing.PlayMode == OnlinePlayMode.Coop;
            Color coopCol = new(0.32f, 0.90f, 0.76f, 1.0f);
            Color modeBorder = isCoop ? coopCol : BrassAccent;
            Color modeBg = isCoop ? new Color(0.08f, 0.24f, 0.22f, 0.95f) : SubCardBg;
            _playModeBadgePanel.Visible = true;
            _playModeBadgePanel.AddThemeStyleboxOverride("panel", MakeBox(modeBg, modeBorder, 1, 8.0f, 2.0f));
            _playModeBadgeLabel.AddThemeColorOverride("font_color", modeBorder);
            _playModeBadgeLabel.Text = LocalizationService.Tr(isCoop ? "online.mode.coop_badge" : "online.mode.pvp_badge");

            (string paceKey, Color paceCol, Color paceBg) = _briefing.EffectiveMissionPace switch
            {
                OnlineMissionPace.Blitz => ("online.pace.blitz_badge", new Color(1.00f, 0.38f, 0.24f, 1.0f), new Color(0.30f, 0.08f, 0.06f, 0.96f)),
                OnlineMissionPace.Fast => ("online.pace.fast_badge", new Color(0.99f, 0.64f, 0.22f, 1.0f), new Color(0.26f, 0.14f, 0.05f, 0.95f)),
                OnlineMissionPace.Medium => ("online.pace.medium_badge", new Color(0.36f, 0.78f, 0.98f, 1.0f), new Color(0.08f, 0.19f, 0.27f, 0.95f)),
                _ => ("online.pace.long_term_badge", BrassAccent, new Color(0.19f, 0.16f, 0.09f, 0.95f)),
            };
            _paceBadgePanel.Visible = true;
            _paceBadgePanel.AddThemeStyleboxOverride("panel", MakeBox(paceBg, paceCol, 1, 8.0f, 2.0f));
            _paceBadgeLabel.AddThemeColorOverride("font_color", paceCol);
            _paceBadgeLabel.Text = LocalizationService.Tr(paceKey);

            (string profKey, Color profCol) = _briefing.MissionProfile switch
            {
                OnlineMissionProfile.BlitzWaveDefense => ("online.profile.blitz_wave_defense", new Color(1.00f, 0.42f, 0.24f, 1.0f)),
                OnlineMissionProfile.FastAirCombat => ("online.profile.fast_air_combat", ContestedColor),
                OnlineMissionProfile.LongRangeBomber => ("online.profile.long_range_bomber", AlliesColor),
                OnlineMissionProfile.BomberSwarmDefense => ("online.profile.bomber_swarm_defense", AxisColor),
                _ => ("online.profile.theatre_ops", TextMuted),
            };
            _profileBadgePanel.Visible = true;
            _profileBadgePanel.AddThemeStyleboxOverride("panel", MakeBox(SubCardBg, profCol, 1, 8.0f, 2.0f));
            _profileBadgeLabel.AddThemeColorOverride("font_color", profCol);
            _profileBadgeLabel.Text = LocalizationService.Tr(profKey);
        }
        else
        {
            _playModeBadgePanel.Visible = false;
            _paceBadgePanel.Visible = false;
            _profileBadgePanel.Visible = false;
        }

        if (_logistics is null)
        {
            _campaignBadgePanel.Visible = false;
            _campaignSummaryLabel.Text = string.Empty;
            return;
        }

        _campaignBadgePanel.Visible = true;
        bool dyn = _logistics.CampaignMode == OnlineCampaignMode.Dynamic;
        _campaignBadgePanel.AddThemeStyleboxOverride("panel", MakeBox(SubCardBg, dyn ? BrassAccent : SubtleBorder, 1, 8.0f, 2.0f));
        _campaignBadgeLabel.AddThemeColorOverride("font_color", dyn ? BrassAccent : TextMuted);
        _campaignBadgeLabel.Text = dyn ? LocalizationService.Tr("online.campaign.mode_dynamic", _logistics.CycleNumber, _logistics.MissionDate) : LocalizationService.Tr("online.campaign.mode_rotating");
        int total = _logistics.Links.Count, intact = 0, cut = 0, drop = 0;
        for (int i = 0; i < total; i++)
        {
            LogisticsLinkStatus st = _logistics.Links[i].Status;
            if (st is LogisticsLinkStatus.Intact or LogisticsLinkStatus.ConvoyEnRoute) intact++;
            else if (st is LogisticsLinkStatus.BridgeCut or LogisticsLinkStatus.RailCut) cut++;
        }
        for (int i = 0; i < _logistics.Sectors.Count; i++) if (_logistics.Sectors[i].ParatroopDroppable) drop++;
        string s = total > 0 ? LocalizationService.Tr("online.campaign.summary_links", intact, total) : string.Empty;
        if (cut > 0) s = string.IsNullOrEmpty(s) ? LocalizationService.Tr("online.campaign.summary_cut", cut) : $"{s}  ·  {LocalizationService.Tr("online.campaign.summary_cut", cut)}";
        if (drop > 0) s = string.IsNullOrEmpty(s) ? LocalizationService.Tr("online.campaign.summary_drop_ready", drop) : $"{s}  ·  {LocalizationService.Tr("online.campaign.summary_drop_ready", drop)}";
        _campaignSummaryLabel.Text = s;
    }

    private void RefreshSelectedAirfieldLogisticsCard()
    {
        if (_afLogisticsCard is null) return;
        if (!TryGetSelectedAirfield(out OnlineBriefingAirfield af)) { _afLogisticsCard.Visible = false; return; }
        _afLogisticsCard.Visible = true;
        bool hasLog = _mapModel.TryGetAirfieldLogistics(af.AirfieldId, out OnlineLogisticsAirfield laf);
        byte readiness = hasLog ? laf.ReadinessPercent : af.ReadinessPercent;
        Color barCol = readiness >= 70 ? FlyGreenBorder : (readiness >= 30 ? ContestedColor : AxisColor);
        _afLogisticsReadinessBar.Value = readiness;
        _afLogisticsReadinessBar.AddThemeStyleboxOverride("fill", MakeBox(barCol, barCol, 0, 0, 0));
        _afLogisticsReadinessLabel.Text = hasLog
            ? LocalizationService.Tr("online.logistics.airfield_readiness_rate", laf.ReadinessPercent, laf.SupplyRatePerMin.ToString("0.#", CultureInfo.InvariantCulture))
            : LocalizationService.Tr("online.ready.readiness", readiness);
        _afLogisticsPadsLabel.Visible = hasLog;
        _afLogisticsHintLabel.Visible = hasLog && (laf.NeedsResupply || laf.ClosedPadCount > 0);
        if (!hasLog) return;
        _afLogisticsPadsLabel.Text = laf.ClosedPadCount > 0
            ? LocalizationService.Tr("online.logistics.pads_damaged", laf.ClosedPadCount, laf.TotalPadCount)
            : LocalizationService.Tr("online.logistics.pads_open", Math.Max(0, laf.TotalPadCount - laf.ClosedPadCount), laf.TotalPadCount);
        _afLogisticsPadsLabel.AddThemeColorOverride("font_color", laf.ClosedPadCount > 0 ? AxisColor : TextMuted);
        _afLogisticsHintLabel.Text = LocalizationService.Tr("online.logistics.needs_resupply_hint");
    }

    private void RefreshTransportHint()
    {
        if (_transportHintLabel is null) return;
        bool isCargo = string.Equals(_selectedLoadout, OnlineTransportModel.CargoLoadoutId, StringComparison.OrdinalIgnoreCase);
        bool isPara = string.Equals(_selectedLoadout, OnlineTransportModel.ParatroopLoadoutId, StringComparison.OrdinalIgnoreCase);
        _transportHintLabel.Visible = isCargo || isPara || OnlineTransportModel.IsTransportAircraft(_selectedAircraftId);
        if (!_transportHintLabel.Visible) return;
        _transportHintLabel.Text = LocalizationService.Tr(isPara ? "online.transport.hint_paratroop" : "online.transport.hint_cargo");
        _transportHintLabel.AddThemeColorOverride("font_color", isPara ? new Color(0.32f, 0.90f, 0.76f, 1.0f) : (isCargo ? BrassAccent : TextMuted));
    }

    private void RefreshLogisticsObjectivesSection()
    {
        if (_objLogisticsList is null) return;
        ClearChildren(_objLogisticsList);
        if (_logistics is null || (_logistics.Links.Count == 0 && _logistics.Sectors.Count == 0)) { AddEmptyNote(_objLogisticsList, "online.logistics.links_none"); return; }

        for (int pass = 0; pass < 2; pass++)
            for (int i = 0; i < _logistics.Links.Count; i++)
            {
                OnlineLogisticsLinkState l = _logistics.Links[i];
                bool friendly = string.Equals(l.Coalition, _selectedCoalition, StringComparison.OrdinalIgnoreCase);
                if ((pass == 0 && !friendly) || (pass == 1 && friendly)) continue;
                Color col = l.Status switch
                {
                    LogisticsLinkStatus.BridgeCut or LogisticsLinkStatus.RailCut => AxisColor,
                    LogisticsLinkStatus.DepotDamaged => new Color(0.96f, 0.56f, 0.20f, 1.0f),
                    LogisticsLinkStatus.ConvoyEnRoute => ContestedColor,
                    _ => friendly ? FlyGreenBorder : TextMuted,
                };
                string lhs = $"{MultiplayerMain.FormatLogisticsLinkName(l.Id)}  [{LocalizeCoalitionName(l.Coalition, l.Coalition)} · {MultiplayerMain.FormatCorridorKind(l.CorridorKind)}]";
                string rhs = l.RepairRemainingS > 1.0
                    ? $"{MultiplayerMain.FormatLogisticsStatus(l.Status)} · {LocalizationService.Tr("online.logistics.repair_eta", FormatRemainingMmSs(l.RepairRemainingS))}"
                    : $"{MultiplayerMain.FormatLogisticsStatus(l.Status)} · {l.ThroughputPercent}%";
                _objLogisticsList.AddChild(BuildMeterCard(lhs, friendly ? TextIvory : TextMuted, 11, rhs, col, 10, SubtleBorder, l.ThroughputPercent, col, 4.0f));
            }

        Color dzCol = new(0.32f, 0.90f, 0.76f, 1.0f);
        Label dzHdr = MakeLabel(11, dzCol, registerStaticScale: false); dzHdr.Text = LocalizationService.Tr("online.transport.drop_zones_header"); _objLogisticsList.AddChild(dzHdr);
        int dzCount = 0;
        for (int i = 0; i < _logistics.Sectors.Count; i++)
        {
            OnlineLogisticsSectorState sec = _logistics.Sectors[i];
            if (!sec.ParatroopDroppable && sec.ActiveChuteCount == 0) continue;
            dzCount++;
            string rhs = sec.ActiveChuteCount > 0 ? LocalizationService.Tr("online.transport.sector_chutes", sec.ActiveChuteCount) : LocalizationService.Tr("online.transport.sector_droppable");
            _objLogisticsList.AddChild(BuildMeterCard(
                $"{ResolveFrontlineSectorName(sec.SectorId)}  ·  {LocalizationService.Tr("online.transport.sector_garrison", sec.GarrisonPercent)}",
                TextIvory, 11, rhs, sec.ActiveChuteCount > 0 ? ContestedColor : dzCol, 10, dzCol, -1.0, dzCol, 0.0f));
        }
        if (dzCount == 0) AddEmptyNote(_objLogisticsList, "online.transport.drop_zones_none");
    }

    private string ResolveFrontlineSectorName(string sectorId)
    {
        if (_frontline is not null)
            for (int i = 0; i < _frontline.Sectors.Count; i++)
                if (string.Equals(_frontline.Sectors[i].Id, sectorId, StringComparison.OrdinalIgnoreCase))
                    return string.IsNullOrWhiteSpace(_frontline.Sectors[i].Name) ? sectorId : _frontline.Sectors[i].Name;
        return MultiplayerMain.FormatLogisticsLinkName(sectorId);
    }

    private static bool IsSpawnKindAllowed(SpawnModeFlags modes, SpawnKind kind) => kind switch
    {
        SpawnKind.ApronPad => (modes & SpawnModeFlags.Apron) != 0,
        SpawnKind.RunwayThreshold => (modes & SpawnModeFlags.Runway) != 0,
        SpawnKind.AirSpawnGate => (modes & SpawnModeFlags.AirGate) != 0,
        _ => false,
    };

    private static void ClearChildren(Node parent) { foreach (Node c in parent.GetChildren()) c.QueueFree(); }

    internal static string FormatTierLabel(AirfieldTier tier) => tier switch
    {
        AirfieldTier.Tactical => LocalizationService.Tr("online.tier.tactical"),
        AirfieldTier.Strategic => LocalizationService.Tr("online.tier.strategic"),
        _ => LocalizationService.Tr("online.tier.forward"),
    };

    internal static string FormatTargetKindLabel(StaticTargetKind kind) => kind switch
    {
        StaticTargetKind.AirfieldInfra => LocalizationService.Tr("online.target_kind.airfield"),
        StaticTargetKind.Bridge => LocalizationService.Tr("online.target_kind.bridge"),
        StaticTargetKind.Dam => LocalizationService.Tr("online.target_kind.dam"),
        StaticTargetKind.RailYard => LocalizationService.Tr("online.target_kind.rail_yard"),
        StaticTargetKind.AaaRadar => LocalizationService.Tr("online.target_kind.aaa_radar"),
        _ => LocalizationService.Tr("online.target_kind.strategic"),
    };

    public static string FormatRejectReason(SortieRejectReason reason) => reason switch
    {
        SortieRejectReason.MissionInDebrief => LocalizationService.Tr("online.reject.mission_in_debrief"),
        SortieRejectReason.CoalitionNotSelected => LocalizationService.Tr("online.reject.coalition_not_selected"),
        SortieRejectReason.UnknownCoalition => LocalizationService.Tr("online.reject.unknown_coalition"),
        SortieRejectReason.CoalitionImbalanced => LocalizationService.Tr("online.reject.coalition_imbalanced"),
        SortieRejectReason.SideSwitchCooldown => LocalizationService.Tr("online.reject.side_switch_cooldown"),
        SortieRejectReason.UnknownAirfield => LocalizationService.Tr("online.reject.unknown_airfield"),
        SortieRejectReason.WrongCoalition => LocalizationService.Tr("online.reject.wrong_coalition"),
        SortieRejectReason.AirfieldClosed => LocalizationService.Tr("online.reject.airfield_closed"),
        SortieRejectReason.SpawnModeNotAllowed => LocalizationService.Tr("online.reject.spawn_mode_not_allowed"),
        SortieRejectReason.AircraftNotInPlaneset => LocalizationService.Tr("online.reject.aircraft_not_in_planeset"),
        SortieRejectReason.LoadoutNotAllowed => LocalizationService.Tr("online.reject.loadout_not_allowed"),
        SortieRejectReason.OutOfStock => LocalizationService.Tr("online.reject.out_of_stock"),
        SortieRejectReason.NoSpawnSlotAvailable => LocalizationService.Tr("online.reject.no_spawn_slot"),
        SortieRejectReason.AlreadyInFlight => LocalizationService.Tr("online.reject.already_in_flight"),
        SortieRejectReason.InvalidFuelOrConvergence => LocalizationService.Tr("online.reject.invalid_fuel_conv"),
        SortieRejectReason.CoalitionAiOnly => LocalizationService.Tr("online.reject.coalition_ai_only"),
        _ => LocalizationService.Tr("online.reject.invalid_request"),
    };
}
