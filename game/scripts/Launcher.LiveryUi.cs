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
        public required Label CamoLabel;
        public required OptionButton CamoOption;
        public required Label MarkingsLabel;
        public required OptionButton MarkingsOption;
        public required Label ImmatLabel;
        public required OptionButton ImmatOption;
        public required Control CustomRow;
        public required Label CustomCodeLabel;
        public required LineEdit CustomCodeInput;
        public required Label CustomColorLabel;
        public required OptionButton CustomColorOption;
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
        int fontSize = compact ? 13 : 13;

        (Label camoLabel, OptionButton camoOpt) = CreateLiveryDropdown(row, "livery.camouflage", controlH, fontSize, compact);
        (Label markLabel, OptionButton markOpt) = CreateLiveryDropdown(row, "livery.markings", controlH, fontSize, compact);
        (Label immatLabel, OptionButton immatOpt) = CreateLiveryDropdown(row, "livery.immatriculation", controlH, fontSize, compact);

        var customRow = new HBoxContainer { Visible = false };
        customRow.AddThemeConstantOverride("separation", 8);
        outer.AddChild(customRow);

        var codeLabel = new Label
        {
            Text = LocalizationService.Tr("livery.custom_code"),
            VerticalAlignment = VerticalAlignment.Center,
        };
        if (compact) RegisterFontScale(codeLabel, 12);
        else codeLabel.AddThemeFontSizeOverride("font_size", 12);
        codeLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        customRow.AddChild(codeLabel);

        var codeInput = new LineEdit
        {
            PlaceholderText = LocalizationService.Tr("livery.custom_code_placeholder"),
            MaxLength = AircraftLiverySelection.MaxCustomCodeLength,
            CustomMinimumSize = new Vector2(128.0f, controlH),
        };
        if (compact) RegisterFontScale(codeInput, fontSize);
        else codeInput.AddThemeFontSizeOverride("font_size", fontSize);
        customRow.AddChild(codeInput);

        var colorLabel = new Label
        {
            Text = LocalizationService.Tr("livery.custom_color"),
            VerticalAlignment = VerticalAlignment.Center,
        };
        if (compact) RegisterFontScale(colorLabel, 12);
        else colorLabel.AddThemeFontSizeOverride("font_size", 12);
        colorLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        customRow.AddChild(colorLabel);

        var colorOpt = new OptionButton
        {
            CustomMinimumSize = new Vector2(124.0f, controlH),
        };
        if (compact) RegisterFontScale(colorOpt, fontSize);
        else colorOpt.AddThemeFontSizeOverride("font_size", fontSize);
        customRow.AddChild(colorOpt);

        var group = new LiveryPickerGroup
        {
            Container = outer,
            CamoLabel = camoLabel,
            CamoOption = camoOpt,
            MarkingsLabel = markLabel,
            MarkingsOption = markOpt,
            ImmatLabel = immatLabel,
            ImmatOption = immatOpt,
            CustomRow = customRow,
            CustomCodeLabel = codeLabel,
            CustomCodeInput = codeInput,
            CustomColorLabel = colorLabel,
            CustomColorOption = colorOpt,
        };
        _liveryGroups.Add(group);

        camoOpt.ItemSelected += idx =>
        {
            if (_syncingLiveryPickers) return;
            UpdatePlayerLivery(sel => sel with { CamouflageId = camoOpt.GetItemMetadata((int)idx).AsString() });
        };
        markOpt.ItemSelected += idx =>
        {
            if (_syncingLiveryPickers) return;
            UpdatePlayerLivery(sel => sel with { MarkingsId = markOpt.GetItemMetadata((int)idx).AsString() });
        };
        immatOpt.ItemSelected += idx =>
        {
            if (_syncingLiveryPickers) return;
            UpdatePlayerLivery(sel => sel with { ImmatriculationId = immatOpt.GetItemMetadata((int)idx).AsString() });
        };
        codeInput.TextChanged += text =>
        {
            if (_syncingLiveryPickers) return;
            UpdatePlayerLivery(sel => sel with
            {
                ImmatriculationId = AircraftLiverySelection.CustomImmatriculationId,
                CustomCode = AircraftLiverySelection.SanitizeCustomCode(text),
            });
        };
        colorOpt.ItemSelected += idx =>
        {
            if (_syncingLiveryPickers) return;
            UpdatePlayerLivery(sel => sel with { CustomColor = colorOpt.GetItemMetadata((int)idx).AsString() });
        };
    }

    private (Label Label, OptionButton Option) CreateLiveryDropdown(
        HBoxContainer row, string labelKey, float height, int fontSize, bool registerScale)
    {
        var col = new VBoxContainer { SizeFlagsHorizontal = SizeFlags.ExpandFill };
        col.AddThemeConstantOverride("separation", 2);
        row.AddChild(col);

        var label = new Label { Text = LocalizationService.Tr(labelKey) };
        if (registerScale) RegisterFontScale(label, 12);
        else label.AddThemeFontSizeOverride("font_size", 12);
        label.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        col.AddChild(label);

        var option = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, height),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            ClipText = true,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        if (registerScale) RegisterFontScale(option, fontSize);
        else option.AddThemeFontSizeOverride("font_size", fontSize);
        col.AddChild(option);
        return (label, option);
    }

    private void UpdatePlayerLivery(Func<AircraftLiverySelection, AircraftLiverySelection> mutator)
    {
        string aircraftId = GameSettings.PlayerAircraft;
        if (!AircraftLiveryRuntime.TryResolve(aircraftId, GameSettings.GetAircraftLivery(aircraftId), out ResolvedAircraftLivery current))
        {
            return;
        }

        AircraftLiverySelection updated = mutator(current.Selection);
        GameSettings.SetAircraftLivery(aircraftId, updated);
        GameSettings.Save();
        SyncLiveryPickers();
    }

    private void SyncLiveryPickers()
    {
        if (_liveryGroups.Count == 0)
        {
            return;
        }

        string aircraftId = GameSettings.PlayerAircraft;
        ResolvedAircraftLivery? resolved = null;
        bool supported = AircraftLiveryRuntime.TryGetConfig(aircraftId, out AircraftLiveryConfig cfg)
            && AircraftLiveryRuntime.TryResolve(aircraftId, GameSettings.GetAircraftLivery(aircraftId), out resolved);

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
            bool isCustom = string.Equals(sel.ImmatriculationId, AircraftLiverySelection.CustomImmatriculationId, StringComparison.Ordinal);

            for (int g = 0; g < _liveryGroups.Count; g++)
            {
                LiveryPickerGroup group = _liveryGroups[g];
                group.Container.Visible = true;

                PopulateLiveryOption(group.CamoOption, cfg!.Camouflages, c => (c.Id, c.DisplayName), sel.CamouflageId);
                PopulateLiveryOption(group.MarkingsOption, catalog.Markings, m => (m.Id, m.DisplayName), sel.MarkingsId);
                PopulateLiveryOption(group.ImmatOption, catalog.Immatriculations, i => (i.Id, i.DisplayName), sel.ImmatriculationId);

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
            group.CamoLabel.Text = LocalizationService.Tr("livery.camouflage");
            group.MarkingsLabel.Text = LocalizationService.Tr("livery.markings");
            group.ImmatLabel.Text = LocalizationService.Tr("livery.immatriculation");
            group.CustomCodeLabel.Text = LocalizationService.Tr("livery.custom_code");
            group.CustomCodeInput.PlaceholderText = LocalizationService.Tr("livery.custom_code_placeholder");
            group.CustomColorLabel.Text = LocalizationService.Tr("livery.custom_color");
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
