using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.Game.UI;

namespace IronSkies.Game;

/// <summary>
/// 5th Ready Room tab: OIDC Pilot Logbook, editable Squadron Tag, Career Stat Cards,
/// Per-Aircraft Breakdown table, and Theatre Leaderboard (ADR-0063 Phase 4 / Spec 0130).
/// Dynamic table rows are NEVER registered in <c>_scaledControls</c> (<c>registerStaticScale: false</c>)
/// so re-opening or rescaling never hits <see cref="ObjectDisposedException"/>.
/// </summary>
public sealed partial class ReadyRoomPanel : CanvasLayer
{
    private OnlineLogbookSnapshotPacket? _logbook;
    private bool _logbookFilterCurrentOp;
    private string _lastSyncedSquadronTag = string.Empty;

    private PanelContainer _logbookHeaderCard = null!;
    private Label _logbookCallsignLabel = null!;
    private PanelContainer _logbookIdentityBadgePanel = null!;
    private Label _logbookIdentityBadgeLabel = null!;
    private Button _logbookFilterAllBtn = null!;
    private Button _logbookFilterCurrentBtn = null!;
    private Button _logbookRefreshBtn = null!;

    private HBoxContainer _logbookTagRow = null!;
    private Label _logbookTagHeading = null!;
    private LineEdit _logbookTagInput = null!;
    private Button _logbookTagSaveBtn = null!;
    private Label _logbookTagFeedbackLabel = null!;
    private Label _logbookAwaitingLabel = null!;

    private GridContainer _logbookStatsGrid = null!;
    private readonly Label[] _statCardTitles = new Label[10];
    private readonly Label[] _statCardValues = new Label[10];
    private Label _logbookFriendlyFireLabel = null!;

    private Label _logbookAircraftHeader = null!;
    private Label _acColAircraft = null!, _acColSorties = null!, _acColRtb = null!, _acColTime = null!;
    private Label _acColAir = null!, _acColGround = null!, _acColSupply = null!;
    private VBoxContainer _logbookAircraftList = null!;

    private Label _logbookLeaderboardHeader = null!;
    private Label _lbColRank = null!, _lbColPilot = null!, _lbColSorties = null!, _lbColRtb = null!;
    private Label _lbColAir = null!, _lbColGround = null!, _lbColSupply = null!, _lbColCap = null!, _lbColScore = null!;
    private VBoxContainer _logbookLeaderboardList = null!;

    private Control BuildLogbookTab()
    {
        var scroll = new ScrollContainer
        {
            HorizontalScrollMode = ScrollContainer.ScrollMode.Disabled,
            FollowFocus = true,
        };
        var body = new VBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        body.AddThemeConstantOverride("separation", 7);
        scroll.AddChild(body);

        BuildLogbookHeaderCard(body);

        _logbookAwaitingLabel = MakeLabel(11, TextMuted);
        _logbookAwaitingLabel.AutowrapMode = TextServer.AutowrapMode.WordSmart;
        body.AddChild(_logbookAwaitingLabel);

        BuildLogbookStatCards(body);

        _logbookFriendlyFireLabel = MakeLabel(10, AxisColor);
        _logbookFriendlyFireLabel.AutowrapMode = TextServer.AutowrapMode.WordSmart;
        _logbookFriendlyFireLabel.Visible = false;
        body.AddChild(_logbookFriendlyFireLabel);

        BuildLogbookAircraftSection(body);
        BuildLogbookLeaderboardSection(body);
        return scroll;
    }

    private void BuildLogbookHeaderCard(VBoxContainer parent)
    {
        _logbookHeaderCard = new PanelContainer();
        _logbookHeaderCard.AddThemeStyleboxOverride("panel", MakeBox(SubCardBg, BrassBorder, 1, 8.0f, 6.0f));
        parent.AddChild(_logbookHeaderCard);

        var col = new VBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        col.AddThemeConstantOverride("separation", 5);
        _logbookHeaderCard.AddChild(col);

        var idRow = new HBoxContainer();
        idRow.AddThemeConstantOverride("separation", 6);
        col.AddChild(idRow);

        _logbookCallsignLabel = MakeLabel(13, BrassAccent);
        _logbookCallsignLabel.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        _logbookCallsignLabel.ClipText = true;
        idRow.AddChild(_logbookCallsignLabel);

        _logbookIdentityBadgePanel = new PanelContainer { SizeFlagsVertical = Control.SizeFlags.ShrinkCenter };
        _logbookIdentityBadgePanel.AddThemeStyleboxOverride("panel", MakeBox(CardBg, SubtleBorder, 1, 6.0f, 2.0f));
        idRow.AddChild(_logbookIdentityBadgePanel);
        _logbookIdentityBadgeLabel = MakeLabel(10, TextMuted);
        _logbookIdentityBadgePanel.AddChild(_logbookIdentityBadgeLabel);

        var filterRow = new HBoxContainer();
        filterRow.AddThemeConstantOverride("separation", 5);
        col.AddChild(filterRow);

        _logbookFilterAllBtn = new Button
        {
            ToggleMode = true,
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(0.0f, 26.0f),
            ClipText = true,
        };
        RegisterScale(_logbookFilterAllBtn, 11);
        _logbookFilterAllBtn.Pressed += () => SetLogbookOperationFilter(currentOnly: false);
        filterRow.AddChild(_logbookFilterAllBtn);

        _logbookFilterCurrentBtn = new Button
        {
            ToggleMode = true,
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(0.0f, 26.0f),
            ClipText = true,
        };
        RegisterScale(_logbookFilterCurrentBtn, 11);
        _logbookFilterCurrentBtn.Pressed += () => SetLogbookOperationFilter(currentOnly: true);
        filterRow.AddChild(_logbookFilterCurrentBtn);

        _logbookRefreshBtn = new Button { CustomMinimumSize = new Vector2(76.0f, 26.0f) };
        RegisterScale(_logbookRefreshBtn, 11);
        _logbookRefreshBtn.Pressed += RequestLogbookRefresh;
        filterRow.AddChild(_logbookRefreshBtn);

        _logbookTagRow = new HBoxContainer();
        _logbookTagRow.AddThemeConstantOverride("separation", 6);
        col.AddChild(_logbookTagRow);

        _logbookTagHeading = MakeLabel(11, TextMuted);
        _logbookTagHeading.SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        _logbookTagRow.AddChild(_logbookTagHeading);

        _logbookTagInput = new LineEdit
        {
            MaxLength = OnlinePilotLogbook.MaxSquadronTagLength,
            CustomMinimumSize = new Vector2(110.0f, 26.0f),
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
        };
        RegisterScale(_logbookTagInput, 12);
        _logbookTagInput.TextSubmitted += _ => SubmitSquadronTag();
        _logbookTagRow.AddChild(_logbookTagInput);

        _logbookTagSaveBtn = new Button { CustomMinimumSize = new Vector2(84.0f, 26.0f) };
        RegisterScale(_logbookTagSaveBtn, 11);
        _logbookTagSaveBtn.Pressed += SubmitSquadronTag;
        _logbookTagRow.AddChild(_logbookTagSaveBtn);

        _logbookTagFeedbackLabel = MakeLabel(10, TextMuted);
        _logbookTagFeedbackLabel.AutowrapMode = TextServer.AutowrapMode.WordSmart;
        _logbookTagFeedbackLabel.Visible = false;
        col.AddChild(_logbookTagFeedbackLabel);
    }

    private void BuildLogbookStatCards(VBoxContainer parent)
    {
        _logbookStatsGrid = new GridContainer
        {
            Columns = 2,
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
        };
        _logbookStatsGrid.AddThemeConstantOverride("h_separation", 6);
        _logbookStatsGrid.AddThemeConstantOverride("v_separation", 5);
        parent.AddChild(_logbookStatsGrid);

        for (int i = 0; i < _statCardTitles.Length; i++)
        {
            var card = new PanelContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
            card.AddThemeStyleboxOverride("panel", MakeBox(SubCardBg, SubtleBorder, 1, 8.0f, 4.0f));
            _logbookStatsGrid.AddChild(card);

            var row = new HBoxContainer();
            row.AddThemeConstantOverride("separation", 6);
            card.AddChild(row);

            Label title = MakeLabel(10, TextMuted);
            title.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
            title.SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
            title.ClipText = true;
            row.AddChild(title);

            Label value = MakeLabel(12, i == 3 ? BrassAccent : TextIvory, HorizontalAlignment.Right);
            value.SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
            value.Text = "—";
            row.AddChild(value);

            _statCardTitles[i] = title;
            _statCardValues[i] = value;
        }
    }

    private void BuildLogbookAircraftSection(VBoxContainer parent)
    {
        _logbookAircraftHeader = MakeLabel(11, BrassAccent);
        parent.AddChild(_logbookAircraftHeader);

        HBoxContainer hdrRow = MakeAlignedTableHeaderRow(parent);

        _acColAircraft = MakeStaticTableHeader(hdrRow, expand: true, minW: 112.0f, HorizontalAlignment.Left);
        _acColSorties = MakeStaticTableHeader(hdrRow, expand: false, minW: 30.0f, HorizontalAlignment.Right);
        _acColRtb = MakeStaticTableHeader(hdrRow, expand: false, minW: 30.0f, HorizontalAlignment.Right);
        _acColTime = MakeStaticTableHeader(hdrRow, expand: false, minW: 42.0f, HorizontalAlignment.Right);
        _acColAir = MakeStaticTableHeader(hdrRow, expand: false, minW: 28.0f, HorizontalAlignment.Right);
        _acColGround = MakeStaticTableHeader(hdrRow, expand: false, minW: 28.0f, HorizontalAlignment.Right);
        _acColSupply = MakeStaticTableHeader(hdrRow, expand: false, minW: 54.0f, HorizontalAlignment.Right);

        _logbookAircraftList = MakeListContainer(parent);
    }

    private void BuildLogbookLeaderboardSection(VBoxContainer parent)
    {
        _logbookLeaderboardHeader = MakeLabel(11, BrassAccent);
        parent.AddChild(_logbookLeaderboardHeader);

        HBoxContainer hdrRow = MakeAlignedTableHeaderRow(parent);

        _lbColRank = MakeStaticTableHeader(hdrRow, expand: false, minW: 22.0f, HorizontalAlignment.Left);
        _lbColPilot = MakeStaticTableHeader(hdrRow, expand: true, minW: 120.0f, HorizontalAlignment.Left);
        _lbColSorties = MakeStaticTableHeader(hdrRow, expand: false, minW: 26.0f, HorizontalAlignment.Right);
        _lbColRtb = MakeStaticTableHeader(hdrRow, expand: false, minW: 26.0f, HorizontalAlignment.Right);
        _lbColAir = MakeStaticTableHeader(hdrRow, expand: false, minW: 24.0f, HorizontalAlignment.Right);
        _lbColGround = MakeStaticTableHeader(hdrRow, expand: false, minW: 24.0f, HorizontalAlignment.Right);
        _lbColSupply = MakeStaticTableHeader(hdrRow, expand: false, minW: 48.0f, HorizontalAlignment.Right);
        _lbColCap = MakeStaticTableHeader(hdrRow, expand: false, minW: 24.0f, HorizontalAlignment.Right);
        _lbColScore = MakeStaticTableHeader(hdrRow, expand: false, minW: 44.0f, HorizontalAlignment.Right);

        _logbookLeaderboardList = MakeListContainer(parent);
    }

    private static HBoxContainer MakeAlignedTableHeaderRow(VBoxContainer parent)
    {
        var margin = new MarginContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        margin.AddThemeConstantOverride("margin_left", 7);
        margin.AddThemeConstantOverride("margin_right", 7);
        parent.AddChild(margin);
        var hdrRow = new HBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        hdrRow.AddThemeConstantOverride("separation", 4);
        margin.AddChild(hdrRow);
        return hdrRow;
    }

    private Label MakeStaticTableHeader(HBoxContainer parent, bool expand, float minW, HorizontalAlignment align)
    {
        Label lbl = MakeLabel(10, TextMuted, align, registerStaticScale: true);
        lbl.CustomMinimumSize = new Vector2(minW, 0.0f);
        lbl.ClipText = true;
        if (expand)
        {
            lbl.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        }

        parent.AddChild(lbl);
        return lbl;
    }

    private void ApplyLogbookTabLocalization()
    {
        if (_logbookFilterAllBtn is null) return;

        _logbookFilterAllBtn.Text = LocalizationService.Tr("online.logbook.filter_all");
        _logbookFilterCurrentBtn.Text = LocalizationService.Tr("online.logbook.filter_current");
        _logbookRefreshBtn.Text = LocalizationService.Tr("online.logbook.refresh");
        _logbookTagHeading.Text = LocalizationService.Tr("online.logbook.squadron_tag");
        _logbookTagInput.PlaceholderText = LocalizationService.Tr("online.logbook.tag_placeholder");
        _logbookTagSaveBtn.Text = LocalizationService.Tr("online.logbook.save_tag");
        _logbookAwaitingLabel.Text = LocalizationService.Tr("online.logbook.awaiting_data");

        string[] statKeys =
        [
            "online.logbook.stat.sorties",
            "online.logbook.stat.rtb",
            "online.logbook.stat.flight_time",
            "online.logbook.stat.score",
            "online.logbook.stat.air_kills",
            "online.logbook.stat.ground_kills",
            "online.logbook.stat.maritime_kills",
            "online.logbook.stat.supply",
            "online.logbook.stat.captures",
            "online.logbook.stat.strategic_hits",
        ];
        for (int i = 0; i < statKeys.Length; i++)
        {
            _statCardTitles[i].Text = LocalizationService.Tr(statKeys[i]);
        }

        _logbookAircraftHeader.Text = LocalizationService.Tr("online.logbook.section_aircraft");
        _acColAircraft.Text = LocalizationService.Tr("online.logbook.col.aircraft");
        _acColSorties.Text = LocalizationService.Tr("online.logbook.col.sorties");
        _acColSorties.TooltipText = LocalizationService.Tr("online.logbook.stat.sorties");
        _acColRtb.Text = LocalizationService.Tr("online.logbook.col.rtb");
        _acColRtb.TooltipText = LocalizationService.Tr("online.logbook.stat.rtb");
        _acColTime.Text = LocalizationService.Tr("online.logbook.col.time");
        _acColTime.TooltipText = LocalizationService.Tr("online.logbook.stat.flight_time");
        _acColAir.Text = LocalizationService.Tr("online.logbook.col.air");
        _acColAir.TooltipText = LocalizationService.Tr("online.logbook.stat.air_kills");
        _acColGround.Text = LocalizationService.Tr("online.logbook.col.ground");
        _acColGround.TooltipText = LocalizationService.Tr("online.logbook.stat.ground_kills");
        _acColSupply.Text = LocalizationService.Tr("online.logbook.col.supply");
        _acColSupply.TooltipText = LocalizationService.Tr("online.logbook.stat.supply");

        _logbookLeaderboardHeader.Text = LocalizationService.Tr("online.logbook.section_leaderboard");
        _lbColRank.Text = LocalizationService.Tr("online.logbook.col.rank");
        _lbColPilot.Text = LocalizationService.Tr("online.logbook.col.pilot");
        _lbColSorties.Text = LocalizationService.Tr("online.logbook.col.sorties");
        _lbColSorties.TooltipText = LocalizationService.Tr("online.logbook.stat.sorties");
        _lbColRtb.Text = LocalizationService.Tr("online.logbook.col.rtb");
        _lbColRtb.TooltipText = LocalizationService.Tr("online.logbook.stat.rtb");
        _lbColAir.Text = LocalizationService.Tr("online.logbook.col.air");
        _lbColAir.TooltipText = LocalizationService.Tr("online.logbook.stat.air_kills");
        _lbColGround.Text = LocalizationService.Tr("online.logbook.col.ground");
        _lbColGround.TooltipText = LocalizationService.Tr("online.logbook.stat.ground_kills");
        _lbColSupply.Text = LocalizationService.Tr("online.logbook.col.supply");
        _lbColSupply.TooltipText = LocalizationService.Tr("online.logbook.stat.supply");
        _lbColCap.Text = LocalizationService.Tr("online.logbook.col.captures");
        _lbColCap.TooltipText = LocalizationService.Tr("online.logbook.stat.captures");
        _lbColScore.Text = LocalizationService.Tr("online.logbook.col.score");
        _lbColScore.TooltipText = LocalizationService.Tr("online.logbook.stat.score");
    }

    private void RefreshLogbookTab()
    {
        if (_logbookHeaderCard is null) return;

        SyncLogbookFilterButtons();
        OnlineLogbookSnapshotPacket? snap = _logbook;
        bool hasSnap = snap is not null;
        _logbookAwaitingLabel.Visible = !hasSnap;

        if (!hasSnap)
        {
            _logbookCallsignLabel.Text = "—";
            _logbookIdentityBadgeLabel.Text = LocalizationService.Tr("online.logbook.status_session");
            _logbookIdentityBadgeLabel.AddThemeColorOverride("font_color", TextMuted);
            _logbookIdentityBadgePanel.AddThemeStyleboxOverride("panel", MakeBox(CardBg, SubtleBorder, 1, 6.0f, 2.0f));
            SetSquadronTagEditorEnabled(enabled: false, showOidcTooltip: true);
            _logbookTagFeedbackLabel.Visible = false;
            _logbookFriendlyFireLabel.Visible = false;
            for (int i = 0; i < _statCardValues.Length; i++) _statCardValues[i].Text = "—";
            ClearChildren(_logbookAircraftList);
            AddEmptyNote(_logbookAircraftList, "online.logbook.no_aircraft");
            ClearChildren(_logbookLeaderboardList);
            AddEmptyNote(_logbookLeaderboardList, "online.logbook.no_leaderboard");
            return;
        }

        _logbookCallsignLabel.Text = FormatPilotBadge(snap!.DisplayCallsign, snap.SquadronTag);
        Color idColor = snap.IsPersistent ? FlyGreenBorder : ContestedColor;
        _logbookIdentityBadgeLabel.Text = LocalizationService.Tr(
            snap.IsPersistent ? "online.logbook.status_persistent" : "online.logbook.status_session");
        _logbookIdentityBadgeLabel.AddThemeColorOverride("font_color", idColor);
        _logbookIdentityBadgePanel.AddThemeStyleboxOverride("panel", MakeBox(CardBg, idColor, 1, 6.0f, 2.0f));

        if (!_logbookTagInput.HasFocus() || !string.Equals(_lastSyncedSquadronTag, snap.SquadronTag, StringComparison.Ordinal))
        {
            _logbookTagInput.Text = snap.SquadronTag;
            _lastSyncedSquadronTag = snap.SquadronTag;
        }

        SetSquadronTagEditorEnabled(enabled: snap.IsPersistent, showOidcTooltip: !snap.IsPersistent);
        if (!snap.IsPersistent)
        {
            _logbookTagFeedbackLabel.Text = LocalizationService.Tr("online.logbook.tag_oidc_only");
            _logbookTagFeedbackLabel.AddThemeColorOverride("font_color", TextMuted);
            _logbookTagFeedbackLabel.Visible = true;
        }

        _statCardValues[0].Text = snap.Sorties.ToString(CultureInfo.InvariantCulture);
        _statCardValues[1].Text = string.Format(
            CultureInfo.InvariantCulture, "{0} ({1:0.#}%)", snap.RtbCount, snap.RtbRatePercent);
        _statCardValues[2].Text = FormatFlightHoursMinutes(snap.FlightSeconds);
        _statCardValues[3].Text = snap.Score.ToString("N0", CultureInfo.InvariantCulture);
        _statCardValues[3].AddThemeColorOverride("font_color", snap.Score < 0 ? AxisColor : BrassAccent);
        _statCardValues[4].Text = snap.AirKills.ToString(CultureInfo.InvariantCulture);
        _statCardValues[5].Text = snap.GroundKills.ToString(CultureInfo.InvariantCulture);
        _statCardValues[6].Text = snap.MaritimeKills.ToString(CultureInfo.InvariantCulture);
        _statCardValues[7].Text = string.Format(
            CultureInfo.InvariantCulture, "{0:N0} kg", Math.Max(0.0, Math.Round(snap.SupplyKgDelivered)));
        _statCardValues[8].Text = snap.SectorsCaptured.ToString(CultureInfo.InvariantCulture);
        _statCardValues[9].Text = snap.StrategicHits.ToString(CultureInfo.InvariantCulture);

        _logbookFriendlyFireLabel.Visible = snap.FriendlyFireKills > 0;
        if (snap.FriendlyFireKills > 0)
        {
            _logbookFriendlyFireLabel.Text = LocalizationService.Tr(
                "online.logbook.friendly_fire_note", snap.FriendlyFireKills);
        }

        RebuildLogbookAircraftRows(snap);
        RebuildLogbookLeaderboardRows(snap);
    }

    private void RebuildLogbookAircraftRows(OnlineLogbookSnapshotPacket snap)
    {
        ClearChildren(_logbookAircraftList);
        if (snap.AircraftRows.Count == 0)
        {
            AddEmptyNote(_logbookAircraftList, "online.logbook.no_aircraft");
            return;
        }

        for (int i = 0; i < snap.AircraftRows.Count; i++)
        {
            OnlineLogbookAircraftRow r = snap.AircraftRows[i];
            var card = new PanelContainer();
            card.AddThemeStyleboxOverride("panel", MakeBox(SubCardBg, SubtleBorder, 1, 6.0f, 3.0f));
            var row = new HBoxContainer();
            row.AddThemeConstantOverride("separation", 4);
            card.AddChild(row);

            string acDisplay = AircraftRegistry.DisplayNameFor(r.AircraftId);
            AddDynamicCell(row, acDisplay, TextIvory, expand: true, minW: 112.0f, HorizontalAlignment.Left, tooltip: acDisplay);
            AddDynamicCell(row, r.Sorties.ToString(CultureInfo.InvariantCulture), TextIvory, false, 30.0f, HorizontalAlignment.Right);
            AddDynamicCell(row, r.RtbCount.ToString(CultureInfo.InvariantCulture), TextMuted, false, 30.0f, HorizontalAlignment.Right);
            AddDynamicCell(row, FormatFlightHoursMinutes(r.FlightSeconds), TextMuted, false, 42.0f, HorizontalAlignment.Right);
            AddDynamicCell(row, r.AirKills.ToString(CultureInfo.InvariantCulture), BrassAccent, false, 28.0f, HorizontalAlignment.Right);
            AddDynamicCell(row, r.GroundKills.ToString(CultureInfo.InvariantCulture), TextIvory, false, 28.0f, HorizontalAlignment.Right);
            AddDynamicCell(row, FormatSupplyCompact(r.SupplyKgDelivered), TextMuted, false, 54.0f, HorizontalAlignment.Right);
            _logbookAircraftList.AddChild(card);
        }
    }

    private void RebuildLogbookLeaderboardRows(OnlineLogbookSnapshotPacket snap)
    {
        ClearChildren(_logbookLeaderboardList);
        if (snap.LeaderboardRows.Count == 0)
        {
            AddEmptyNote(_logbookLeaderboardList, "online.logbook.no_leaderboard");
            return;
        }

        for (int i = 0; i < snap.LeaderboardRows.Count; i++)
        {
            OnlineLogbookLeaderboardRow r = snap.LeaderboardRows[i];
            bool isSelf = string.Equals(r.Callsign, snap.DisplayCallsign, StringComparison.Ordinal)
                && string.Equals(r.SquadronTag, snap.SquadronTag, StringComparison.Ordinal);

            var card = new PanelContainer();
            card.AddThemeStyleboxOverride("panel", MakeBox(SubCardBg, isSelf ? BrassAccent : SubtleBorder, 1, 6.0f, 3.0f));
            var row = new HBoxContainer();
            row.AddThemeConstantOverride("separation", 4);
            card.AddChild(row);

            Color rankColor = i < 3 ? BrassAccent : TextMuted;
            string pilotText = FormatPilotBadge(r.Callsign, r.SquadronTag);
            AddDynamicCell(row, (i + 1).ToString(CultureInfo.InvariantCulture), rankColor, false, 22.0f, HorizontalAlignment.Left);
            AddDynamicCell(row, pilotText, isSelf ? BrassAccent : TextIvory, expand: true, minW: 120.0f, HorizontalAlignment.Left, tooltip: pilotText);
            AddDynamicCell(row, r.Sorties.ToString(CultureInfo.InvariantCulture), TextIvory, false, 26.0f, HorizontalAlignment.Right);
            AddDynamicCell(row, r.RtbCount.ToString(CultureInfo.InvariantCulture), TextMuted, false, 26.0f, HorizontalAlignment.Right);
            AddDynamicCell(row, r.AirKills.ToString(CultureInfo.InvariantCulture), TextIvory, false, 24.0f, HorizontalAlignment.Right);
            AddDynamicCell(row, r.GroundKills.ToString(CultureInfo.InvariantCulture), TextMuted, false, 24.0f, HorizontalAlignment.Right);
            AddDynamicCell(row, FormatSupplyCompact(r.SupplyKgDelivered), TextMuted, false, 48.0f, HorizontalAlignment.Right);
            AddDynamicCell(row, r.SectorsCaptured.ToString(CultureInfo.InvariantCulture), TextMuted, false, 24.0f, HorizontalAlignment.Right);
            AddDynamicCell(row, r.Score.ToString(CultureInfo.InvariantCulture), r.Score < 0 ? AxisColor : BrassAccent, false, 44.0f, HorizontalAlignment.Right);
            _logbookLeaderboardList.AddChild(card);
        }
    }

    private void AddDynamicCell(
        HBoxContainer parent, string text, Color color, bool expand, float minW,
        HorizontalAlignment align, string? tooltip = null)
    {
        // CRITICAL: registerStaticScale: false — dynamic rows are freed on refresh and MUST NOT enter _scaledControls.
        Label lbl = MakeLabel(10, color, align, registerStaticScale: false);
        lbl.Text = text;
        lbl.CustomMinimumSize = new Vector2(minW, 0.0f);
        lbl.ClipText = true;
        if (!string.IsNullOrEmpty(tooltip)) lbl.TooltipText = tooltip;
        if (expand) lbl.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        parent.AddChild(lbl);
    }

    private void SetSquadronTagEditorEnabled(bool enabled, bool showOidcTooltip)
    {
        _logbookTagInput.Editable = enabled;
        _logbookTagSaveBtn.Disabled = !enabled;
        string tip = showOidcTooltip ? LocalizationService.Tr("online.logbook.tag_oidc_only") : string.Empty;
        _logbookTagRow.TooltipText = tip;
        _logbookTagInput.TooltipText = tip;
        _logbookTagSaveBtn.TooltipText = tip;
    }

    private void SetLogbookOperationFilter(bool currentOnly)
    {
        bool resolved = currentOnly && _briefing is not null && !string.IsNullOrWhiteSpace(_briefing.OperationId);
        _logbookFilterCurrentOp = resolved;
        SyncLogbookFilterButtons();
        RequestLogbookRefresh();
    }

    private void SyncLogbookFilterButtons()
    {
        if (_logbookFilterAllBtn is null || _logbookFilterCurrentBtn is null) return;
        bool hasOp = _briefing is not null && !string.IsNullOrWhiteSpace(_briefing.OperationId);
        if (!hasOp) _logbookFilterCurrentOp = false;
        _logbookFilterCurrentBtn.Disabled = !hasOp;
        StyleTabButton(_logbookFilterAllBtn, active: !_logbookFilterCurrentOp);
        StyleTabButton(_logbookFilterCurrentBtn, active: _logbookFilterCurrentOp);
    }

    private void SubmitSquadronTag()
    {
        if (_logbook is not { IsPersistent: true }) return;

        if (!OnlinePilotLogbook.TrySanitizeSquadronTag(_logbookTagInput.Text, out string cleanTag))
        {
            _logbookTagFeedbackLabel.Text = LocalizationService.Tr("online.logbook.tag_invalid");
            _logbookTagFeedbackLabel.AddThemeColorOverride("font_color", AxisColor);
            _logbookTagFeedbackLabel.Visible = true;
            return;
        }

        _logbookTagInput.Text = cleanTag;
        _logbookTagFeedbackLabel.Text = LocalizationService.Tr("online.logbook.tag_saved");
        _logbookTagFeedbackLabel.AddThemeColorOverride("font_color", FlyGreenBorder);
        _logbookTagFeedbackLabel.Visible = true;
        SquadronTagChangeRequested?.Invoke(cleanTag);
    }

    private void RequestLogbookRefresh()
    {
        string filter = _logbookFilterCurrentOp && _briefing is not null ? _briefing.OperationId : string.Empty;
        LogbookRefreshRequested?.Invoke(filter);
    }

    internal static string FormatPilotBadge(string? callsign, string? squadronTag)
    {
        string safeCallsign = string.IsNullOrWhiteSpace(callsign) ? "Pilot" : callsign.Trim();
        string safeTag = OnlinePilotLogbook.SanitizeSquadronTag(squadronTag);
        return string.IsNullOrEmpty(safeTag) ? safeCallsign : $"[{safeTag}] {safeCallsign}";
    }

    internal static string FormatFlightHoursMinutes(double seconds)
    {
        int totalMinutes = Math.Max(0, (int)Math.Floor((double.IsFinite(seconds) ? seconds : 0.0) / 60.0));
        return string.Create(CultureInfo.InvariantCulture, $"{totalMinutes / 60:00}:{totalMinutes % 60:00}");
    }

    private static string FormatSupplyCompact(double kg)
    {
        double clamped = double.IsFinite(kg) && kg > 0.0 ? kg : 0.0;
        if (clamped >= 10_000.0)
        {
            return string.Format(CultureInfo.InvariantCulture, "{0:0.#} t", clamped / 1000.0);
        }

        return string.Format(CultureInfo.InvariantCulture, "{0:0} kg", Math.Round(clamped));
    }

    internal static OnlineLogbookSnapshotPacket BuildSampleLogbookSnapshot(string activeOpId)
    {
        string[] playlist =
        [
            "battle-of-britain-1940", "el-alamein-1942", "kursk-belgorod-1943",
            "normandy-breakout-1944", "ardennes-winter-1944", "defense-of-the-reich-1945",
        ];
        int activeIdx = Array.FindIndex(playlist, id => string.Equals(id, activeOpId, StringComparison.OrdinalIgnoreCase));
        return new OnlineLogbookSnapshotPacket(
            IsPersistent: true, DisplayCallsign: "Sqn Ldr. Caldwell", SquadronTag: "RAF303", OperationFilter: string.Empty,
            Sorties: 18, RtbCount: 15, FlightSeconds: 31_680.0,
            AirKills: 11, GroundKills: 9, MaritimeKills: 1, StrategicHits: 6,
            SupplyKgDelivered: 6000.0, SectorsCaptured: 2, FriendlyFireKills: 0, Score: 2925,
            AircraftRows:
            [
                new OnlineLogbookAircraftRow("spitfire-mk9", 10, 9, 17_400.0, 9, 2, 0.0),
                new OnlineLogbookAircraftRow("typhoon-1b", 5, 4, 8_880.0, 2, 7, 0.0),
                new OnlineLogbookAircraftRow("c47", 3, 2, 5_400.0, 0, 0, 6000.0),
            ],
            LeaderboardRows:
            [
                new OnlineLogbookLeaderboardRow("Sqn Ldr. Caldwell", "RAF303", 18, 15, 11, 9, 6000.0, 2, 2925),
                new OnlineLogbookLeaderboardRow("Oblt. Hartmann", "JG52", 16, 13, 14, 4, 0.0, 1, 2400),
                new OnlineLogbookLeaderboardRow("Capt. Miller", "56FG", 14, 11, 7, 12, 2000.0, 1, 2100),
                new OnlineLogbookLeaderboardRow("F/Lt. Davies", "RAF617", 11, 9, 3, 8, 8000.0, 2, 1850),
                new OnlineLogbookLeaderboardRow("Uffz. Becker", "SG2", 10, 7, 2, 11, 4000.0, 0, 1300),
            ],
            PlaylistOperationIds: playlist, ActiveOperationIndex: activeIdx);
    }
}
