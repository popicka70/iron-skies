using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.Game;

public sealed partial class Launcher : Control
{
    private sealed class LiveryPickerGroup
    {
        public required Control Container;
        public required CheckBox HistoricalFilterCheck;
        public required Label MarkingsLabel;
        public required OptionButton MarkingsOption;
        public required Label CamoLabel;
        public required OptionButton CamoOption;
        public required Label ImmatLabel;
        public required OptionButton ImmatOption;
        public required Control CustomRow;
        public required Label CustomCodeLabel;
        public required LineEdit CustomCodeInput;
        public required Label CustomColorLabel;
        public required OptionButton CustomColorOption;
        public Button? ResetButton;
    }

    private readonly List<LiveryPickerGroup> _liveryGroups = new(2);
    private bool _syncingLiveryPickers;

    private void BuildLiveryRow(VBoxContainer parent, bool compact)
    {
        var outer = new VBoxContainer { Visible = false };
        outer.AddThemeConstantOverride("separation", 3);
        parent.AddChild(outer);

        var row = new HBoxContainer();
        row.AddThemeConstantOverride("separation", compact ? 8 : 12);
        outer.AddChild(row);

        float controlH = compact ? 28.0f : 30.0f;
        const int fontSize = 13;

        (Label markLabel, OptionButton markOpt) = CreateLiveryDropdown(row, "livery.markings", controlH, fontSize, compact);
        (Label camoLabel, OptionButton camoOpt) = CreateLiveryDropdown(row, "livery.camouflage", controlH, fontSize, compact);
        (Label immatLabel, OptionButton immatOpt) = CreateLiveryDropdown(row, "livery.immatriculation", controlH, fontSize, compact);

        var filterCheck = CreateHistoricalFilterCheck(compact, compact ? 22.0f : controlH, expandClip: false);
        if (compact)
        {
            var filterRow = new HBoxContainer();
            filterRow.AddChild(filterCheck);
            outer.AddChild(filterRow);
        }
        else
        {
            var filterCol = new VBoxContainer();
            filterCol.AddThemeConstantOverride("separation", 2);
            var spacer = new Label { Text = " " };
            spacer.AddThemeFontSizeOverride("font_size", 12);
            filterCol.AddChild(spacer);
            filterCol.AddChild(filterCheck);
            row.AddChild(filterCol);
        }

        (HBoxContainer customRow, Label codeLabel, LineEdit codeInput, Label colorLabel, OptionButton colorOpt) =
            BuildLiveryCustomRow(outer, controlH, fontSize, compact, stacked: false);

        RegisterLiveryGroup(new LiveryPickerGroup
        {
            Container = outer,
            HistoricalFilterCheck = filterCheck,
            MarkingsLabel = markLabel,
            MarkingsOption = markOpt,
            CamoLabel = camoLabel,
            CamoOption = camoOpt,
            ImmatLabel = immatLabel,
            ImmatOption = immatOpt,
            CustomRow = customRow,
            CustomCodeLabel = codeLabel,
            CustomCodeInput = codeInput,
            CustomColorLabel = colorLabel,
            CustomColorOption = colorOpt,
        });
    }

    private void BuildLiveryVerticalCard(VBoxContainer parent)
    {
        var outer = new VBoxContainer { Visible = false };
        outer.AddThemeConstantOverride("separation", 6);
        parent.AddChild(outer);

        const float controlH = 29.0f;
        const int fontSize = 13;

        CheckBox filterCheck = CreateHistoricalFilterCheck(registerScale: true, controlH: 24.0f, expandClip: true);
        outer.AddChild(filterCheck);

        (Label markLabel, OptionButton markOpt) = CreateVerticalLiveryDropdown(outer, "livery.markings", controlH, fontSize);
        (Label camoLabel, OptionButton camoOpt) = CreateVerticalLiveryDropdown(outer, "livery.camouflage", controlH, fontSize);
        (Label immatLabel, OptionButton immatOpt) = CreateVerticalLiveryDropdown(outer, "livery.immatriculation", controlH, fontSize);

        (Control customRow, Label codeLabel, LineEdit codeInput, Label colorLabel, OptionButton colorOpt) =
            BuildLiveryCustomRow(outer, controlH, fontSize, registerScale: true, stacked: true);

        var resetButton = new Button
        {
            Text = LocalizationService.Tr("livery.reset"),
            CustomMinimumSize = new Vector2(0.0f, 28.0f),
        };
        RegisterFontScale(resetButton, 12);
        resetButton.Pressed += ResetPlayerLiveryToDefault;
        outer.AddChild(resetButton);

        RegisterLiveryGroup(new LiveryPickerGroup
        {
            Container = outer,
            HistoricalFilterCheck = filterCheck,
            MarkingsLabel = markLabel,
            MarkingsOption = markOpt,
            CamoLabel = camoLabel,
            CamoOption = camoOpt,
            ImmatLabel = immatLabel,
            ImmatOption = immatOpt,
            CustomRow = customRow,
            CustomCodeLabel = codeLabel,
            CustomCodeInput = codeInput,
            CustomColorLabel = colorLabel,
            CustomColorOption = colorOpt,
            ResetButton = resetButton,
        });
    }

    private CheckBox CreateHistoricalFilterCheck(bool registerScale, float controlH, bool expandClip)
    {
        var filterCheck = new CheckBox
        {
            Text = LocalizationService.Tr("livery.historical_filter"),
            TooltipText = LocalizationService.Tr("livery.historical_filter_tooltip"),
            ButtonPressed = GameSettings.LiveryHistoricalFilter,
            ClipText = expandClip,
            CustomMinimumSize = new Vector2(0.0f, controlH),
        };
        if (expandClip)
        {
            filterCheck.SizeFlagsHorizontal = SizeFlags.ExpandFill;
            filterCheck.TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis;
        }
        if (registerScale) RegisterFontScale(filterCheck, 12);
        else filterCheck.AddThemeFontSizeOverride("font_size", 12);
        filterCheck.AddThemeColorOverride("font_color", new Color(0.84f, 0.90f, 0.84f));
        return filterCheck;
    }

    private (HBoxContainer Row, Label CodeLabel, LineEdit CodeInput, Label ColorLabel, OptionButton ColorOpt)
        BuildLiveryCustomRow(VBoxContainer outer, float controlH, int fontSize, bool registerScale, bool stacked)
    {
        var customRow = new HBoxContainer { Visible = false };
        customRow.AddThemeConstantOverride("separation", 8);
        outer.AddChild(customRow);

        var codeCol = stacked ? new VBoxContainer { SizeFlagsHorizontal = SizeFlags.ExpandFill } : null;
        if (codeCol is not null)
        {
            codeCol.AddThemeConstantOverride("separation", 2);
            customRow.AddChild(codeCol);
        }

        var codeLabel = new Label
        {
            Text = LocalizationService.Tr("livery.custom_code"),
            VerticalAlignment = VerticalAlignment.Center,
        };
        if (registerScale) RegisterFontScale(codeLabel, 12);
        else codeLabel.AddThemeFontSizeOverride("font_size", 12);
        codeLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        ((Container?)codeCol ?? customRow).AddChild(codeLabel);

        var codeInput = new LineEdit
        {
            PlaceholderText = LocalizationService.Tr("livery.custom_code_placeholder"),
            MaxLength = AircraftLiverySelection.MaxCustomCodeLength,
            CustomMinimumSize = new Vector2(stacked ? 0.0f : 128.0f, controlH),
            SizeFlagsHorizontal = stacked ? SizeFlags.ExpandFill : SizeFlags.Fill,
        };
        if (registerScale) RegisterFontScale(codeInput, fontSize);
        else codeInput.AddThemeFontSizeOverride("font_size", fontSize);
        ((Container?)codeCol ?? customRow).AddChild(codeInput);

        var colorCol = stacked ? new VBoxContainer { CustomMinimumSize = new Vector2(124.0f, 0.0f) } : null;
        if (colorCol is not null)
        {
            colorCol.AddThemeConstantOverride("separation", 2);
            customRow.AddChild(colorCol);
        }

        var colorLabel = new Label
        {
            Text = LocalizationService.Tr("livery.custom_color"),
            VerticalAlignment = VerticalAlignment.Center,
        };
        if (registerScale) RegisterFontScale(colorLabel, 12);
        else colorLabel.AddThemeFontSizeOverride("font_size", 12);
        colorLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        ((Container?)colorCol ?? customRow).AddChild(colorLabel);

        var colorOpt = new OptionButton
        {
            CustomMinimumSize = new Vector2(124.0f, controlH),
            SizeFlagsHorizontal = stacked ? SizeFlags.ExpandFill : SizeFlags.Fill,
            FitToLongestItem = false,
            ClipText = true,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        if (registerScale) RegisterFontScale(colorOpt, fontSize);
        else colorOpt.AddThemeFontSizeOverride("font_size", fontSize);
        ((Container?)colorCol ?? customRow).AddChild(colorOpt);

        return (customRow, codeLabel, codeInput, colorLabel, colorOpt);
    }

    private void RegisterLiveryGroup(LiveryPickerGroup group)
    {
        _liveryGroups.Add(group);

        group.HistoricalFilterCheck.Toggled += pressed =>
        {
            if (_syncingLiveryPickers) return;
            GameSettings.LiveryHistoricalFilter = pressed;
            string aid = GameSettings.PlayerAircraft;
            if (pressed
                && AircraftLiveryRuntime.TryCoerce(aid, GameSettings.GetAircraftLivery(aid), historicalOnly: true, out AircraftLiverySelection coerced))
            {
                GameSettings.SetAircraftLivery(aid, coerced);
            }

            GameSettings.Save();
            SyncLiveryPickers();
            OnPlayerLiveryChanged();
        };
        group.MarkingsOption.ItemSelected += idx =>
        {
            if (_syncingLiveryPickers) return;
            UpdatePlayerLivery(sel => sel with { MarkingsId = group.MarkingsOption.GetItemMetadata((int)idx).AsString() });
        };
        group.CamoOption.ItemSelected += idx =>
        {
            if (_syncingLiveryPickers) return;
            UpdatePlayerLivery(sel => sel with { CamouflageId = group.CamoOption.GetItemMetadata((int)idx).AsString() });
        };
        group.ImmatOption.ItemSelected += idx =>
        {
            if (_syncingLiveryPickers) return;
            UpdatePlayerLivery(sel => sel with { ImmatriculationId = group.ImmatOption.GetItemMetadata((int)idx).AsString() });
        };
        group.CustomCodeInput.TextChanged += text =>
        {
            if (_syncingLiveryPickers) return;
            UpdatePlayerLivery(sel => sel with
            {
                ImmatriculationId = AircraftLiverySelection.CustomImmatriculationId,
                CustomCode = AircraftLiverySelection.SanitizeCustomCode(text),
            });
        };
        group.CustomColorOption.ItemSelected += idx =>
        {
            if (_syncingLiveryPickers) return;
            UpdatePlayerLivery(sel => sel with { CustomColor = group.CustomColorOption.GetItemMetadata((int)idx).AsString() });
        };
    }

    private (Label Label, OptionButton Option) CreateLiveryDropdown(
        HBoxContainer row, string labelKey, float height, int fontSize, bool registerScale)
    {
        var col = new VBoxContainer { SizeFlagsHorizontal = SizeFlags.ExpandFill };
        col.AddThemeConstantOverride("separation", 2);
        row.AddChild(col);
        return CreateVerticalLiveryDropdown(col, labelKey, height, fontSize, registerScale);
    }

    private (Label Label, OptionButton Option) CreateVerticalLiveryDropdown(
        VBoxContainer col, string labelKey, float height, int fontSize, bool registerScale = true)
    {
        var label = new Label { Text = LocalizationService.Tr(labelKey) };
        if (registerScale) RegisterFontScale(label, 12);
        else label.AddThemeFontSizeOverride("font_size", 12);
        label.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        col.AddChild(label);

        var option = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, height),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            FitToLongestItem = false,
            ClipText = true,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        if (registerScale) RegisterFontScale(option, fontSize);
        else option.AddThemeFontSizeOverride("font_size", fontSize);
        col.AddChild(option);
        return (label, option);
    }

    private void ResetPlayerLiveryToDefault()
    {
        string aircraftId = GameSettings.PlayerAircraft;
        if (!AircraftLiveryRuntime.TryGetConfig(aircraftId, out AircraftLiveryConfig cfg))
        {
            return;
        }

        GameSettings.SetAircraftLivery(aircraftId, cfg.DefaultSelection);
        GameSettings.Save();
        SyncLiveryPickers();
        OnPlayerLiveryChanged();
    }

    private void UpdatePlayerLivery(Func<AircraftLiverySelection, AircraftLiverySelection> mutator)
    {
        string aircraftId = GameSettings.PlayerAircraft;
        bool historicalOnly = GameSettings.LiveryHistoricalFilter;
        AircraftLiverySelection baseSel = AircraftLiveryRuntime.TryCoerce(
            aircraftId, GameSettings.GetAircraftLivery(aircraftId), historicalOnly, out AircraftLiverySelection coercedBase)
            ? coercedBase
            : GameSettings.GetAircraftLivery(aircraftId);
        if (!AircraftLiveryRuntime.TryResolve(aircraftId, baseSel, out ResolvedAircraftLivery current))
        {
            return;
        }

        AircraftLiverySelection updated = mutator(current.Selection);
        if (AircraftLiveryRuntime.TryCoerce(aircraftId, updated, historicalOnly, out AircraftLiverySelection coercedNext))
        {
            updated = coercedNext;
        }

        GameSettings.SetAircraftLivery(aircraftId, updated);
        GameSettings.Save();
        SyncLiveryPickers();
        OnPlayerLiveryChanged();
    }

    private void OnPlayerLiveryChanged()
    {
        RefreshAircraftDialogDetails(reloadPreview: false);
    }

    private void SyncLiveryPickers()
    {
        if (_liveryGroups.Count == 0)
        {
            return;
        }

        string aircraftId = GameSettings.PlayerAircraft;
        bool historicalOnly = GameSettings.LiveryHistoricalFilter;
        AircraftLiverySelection effective = GameSettings.GetEffectiveLivery(aircraftId);
        ResolvedAircraftLivery? resolved = null;
        bool supported = AircraftLiveryRuntime.TryGetConfig(aircraftId, out _)
            && AircraftLiveryRuntime.TryResolve(aircraftId, effective, out resolved);

        _syncingLiveryPickers = true;
        try
        {
            if (!supported || resolved is null)
            {
                for (int g = 0; g < _liveryGroups.Count; g++)
                {
                    _liveryGroups[g].Container.Visible = false;
                }

                return;
            }

            AircraftLiveryCatalog catalog = AircraftLiveryRuntime.Catalog;
            AircraftLiverySelection sel = resolved!.Selection;
            IReadOnlyList<LiveryMarkingsEntry> allowedMarkings = catalog.GetAllowedMarkings(aircraftId, historicalOnly);
            IReadOnlyList<LiveryCamouflageEntry> allowedCamos = catalog.GetAllowedCamouflages(aircraftId, sel.MarkingsId, historicalOnly);
            IReadOnlyList<LiveryImmatriculationEntry> allowedImmats = catalog.GetAllowedImmatriculations(aircraftId, sel.MarkingsId, historicalOnly);
            bool isCustom = string.Equals(sel.ImmatriculationId, AircraftLiverySelection.CustomImmatriculationId, StringComparison.Ordinal);

            for (int g = 0; g < _liveryGroups.Count; g++)
            {
                LiveryPickerGroup group = _liveryGroups[g];
                group.Container.Visible = true;
                group.HistoricalFilterCheck.ButtonPressed = historicalOnly;

                PopulateLiveryOption(group.MarkingsOption, allowedMarkings, m => (m.Id, m.DisplayName), sel.MarkingsId);
                PopulateLiveryOption(group.CamoOption, allowedCamos, c => (c.Id, c.DisplayName), sel.CamouflageId);
                PopulateLiveryOption(group.ImmatOption, allowedImmats, i => (i.Id, i.DisplayName), sel.ImmatriculationId);

                group.CustomRow.Visible = isCustom;
                if (!string.Equals(group.CustomCodeInput.Text, sel.CustomCode, StringComparison.Ordinal))
                {
                    group.CustomCodeInput.Text = sel.CustomCode;
                }

                PopulateCustomColorOption(group.CustomColorOption, sel.CustomColor);
            }
        }
        finally
        {
            _syncingLiveryPickers = false;
        }
    }

    private void ApplyLiveryLocalizedTexts()
    {
        for (int g = 0; g < _liveryGroups.Count; g++)
        {
            LiveryPickerGroup group = _liveryGroups[g];
            group.HistoricalFilterCheck.Text = LocalizationService.Tr("livery.historical_filter");
            group.HistoricalFilterCheck.TooltipText = LocalizationService.Tr("livery.historical_filter_tooltip");
            group.CamoLabel.Text = LocalizationService.Tr("livery.camouflage");
            group.MarkingsLabel.Text = LocalizationService.Tr("livery.markings");
            group.ImmatLabel.Text = LocalizationService.Tr("livery.immatriculation");
            group.CustomCodeLabel.Text = LocalizationService.Tr("livery.custom_code");
            group.CustomCodeInput.PlaceholderText = LocalizationService.Tr("livery.custom_code_placeholder");
            group.CustomColorLabel.Text = LocalizationService.Tr("livery.custom_color");
            if (group.ResetButton is not null)
            {
                group.ResetButton.Text = LocalizationService.Tr("livery.reset");
            }
        }

        SyncLiveryPickers();
    }

    private static void PopulateLiveryOption<T>(
        OptionButton option,
        IReadOnlyList<T> items,
        Func<T, (string Id, string Label)> selector,
        string selectedId)
    {
        option.Clear();
        int selectedIdx = 0;
        for (int i = 0; i < items.Count; i++)
        {
            (string id, string label) = selector(items[i]);
            option.AddItem(label);
            option.SetItemMetadata(i, id);
            if (string.Equals(id, selectedId, StringComparison.Ordinal))
            {
                selectedIdx = i;
            }
        }

        if (option.ItemCount > 0)
        {
            option.Selected = selectedIdx;
        }
    }

    private static void PopulateCustomColorOption(OptionButton option, string selectedColor)
    {
        option.Clear();
        int selectedIdx = 0;
        for (int i = 0; i < AircraftLiverySelection.CustomColorIds.Length; i++)
        {
            string colorId = AircraftLiverySelection.CustomColorIds[i];
            option.AddItem(LocalizationService.Tr($"livery.color.{colorId}"));
            option.SetItemMetadata(i, colorId);
            if (string.Equals(colorId, selectedColor, StringComparison.Ordinal))
            {
                selectedIdx = i;
            }
        }

        if (option.ItemCount > 0)
        {
            option.Selected = selectedIdx;
        }
    }
}
