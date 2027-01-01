using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.Game;

public sealed partial class Gallery : Node3D
{
    private PanelContainer? _liveryCard;
    private CheckBox? _galleryHistoricalFilterCheck;
    private OptionButton? _galleryMarkingsOption;
    private OptionButton? _galleryCamoOption;
    private OptionButton? _galleryImmatOption;
    private Control? _galleryCustomRow;
    private LineEdit? _galleryCustomCodeInput;
    private OptionButton? _galleryCustomColorOption;
    private Label? _galleryGunsightLabel;
    private OptionButton? _galleryGunsightOption;
    private Label? _galleryArmamentLabel;
    private OptionButton? _galleryArmamentOption;
    private bool _syncingGalleryLivery;

    private void BuildLiveryCard(StyleBoxFlat baseStyle)
    {
        var card = new PanelContainer
        {
            AnchorLeft = 1.0f,
            AnchorRight = 1.0f,
            AnchorTop = 0.0f,
            AnchorBottom = 0.0f,
            OffsetLeft = -312.0f,
            OffsetRight = -14.0f,
            OffsetTop = 344.0f,
            CustomMinimumSize = new Vector2(298.0f, 0.0f),
            Visible = false,
        };
        var cardStyle = (StyleBoxFlat)baseStyle.Duplicate();
        cardStyle.BgColor = new Color(0.065f, 0.085f, 0.105f, 0.86f);
        cardStyle.BorderColor = new Color(0.32f, 0.38f, 0.35f, 0.90f);
        card.AddThemeStyleboxOverride("panel", cardStyle);
        _ui.AddChild(card);
        _liveryCard = card;

        var vbox = new VBoxContainer();
        vbox.AddThemeConstantOverride("separation", 4);
        card.AddChild(vbox);

        vbox.AddChild(CreateSectionHeader(LocalizationService.Tr("livery.section")));

        _galleryHistoricalFilterCheck = new CheckBox
        {
            Text = LocalizationService.Tr("livery.historical_filter"),
            TooltipText = LocalizationService.Tr("livery.historical_filter_tooltip"),
            ButtonPressed = GameSettings.LiveryHistoricalFilter,
            ClipText = true,
            CustomMinimumSize = new Vector2(0.0f, 22.0f),
        };
        _galleryHistoricalFilterCheck.AddThemeFontSizeOverride("font_size", 11);
        _galleryHistoricalFilterCheck.AddThemeColorOverride("font_color", new Color(0.84f, 0.90f, 0.84f));
        _galleryHistoricalFilterCheck.Toggled += OnGalleryHistoricalFilterToggled;
        vbox.AddChild(_galleryHistoricalFilterCheck);

        _galleryMarkingsOption = AddGalleryLiveryDropdown(vbox, LocalizationService.Tr("livery.markings"));
        _galleryCamoOption = AddGalleryLiveryDropdown(vbox, LocalizationService.Tr("livery.camouflage"));
        _galleryImmatOption = AddGalleryLiveryDropdown(vbox, LocalizationService.Tr("livery.immatriculation"));

        var customRow = new HBoxContainer { Visible = false };
        customRow.AddThemeConstantOverride("separation", 6);
        vbox.AddChild(customRow);
        _galleryCustomRow = customRow;

        _galleryCustomCodeInput = new LineEdit
        {
            PlaceholderText = LocalizationService.Tr("livery.custom_code_placeholder"),
            MaxLength = AircraftLiverySelection.MaxCustomCodeLength,
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(0.0f, 26.0f),
        };
        _galleryCustomCodeInput.AddThemeFontSizeOverride("font_size", 12);
        customRow.AddChild(_galleryCustomCodeInput);

        _galleryCustomColorOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(96.0f, 26.0f),
            FitToLongestItem = false,
            ClipText = true,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        _galleryCustomColorOption.AddThemeFontSizeOverride("font_size", 12);
        customRow.AddChild(_galleryCustomColorOption);

        var resetBtn = new Button
        {
            Text = LocalizationService.Tr("livery.reset"),
            CustomMinimumSize = new Vector2(0.0f, 26.0f),
        };
        resetBtn.AddThemeFontSizeOverride("font_size", 12);
        resetBtn.Pressed += OnGalleryLiveryReset;
        vbox.AddChild(resetBtn);

        (_galleryGunsightLabel, _galleryGunsightOption) = AddGalleryLabeledDropdown(vbox, LocalizationService.Tr("gunsight.label"));
        _galleryGunsightLabel.Visible = false;
        _galleryGunsightOption.Visible = false;
        _galleryGunsightOption.ItemSelected += idx =>
        {
            if (_syncingGalleryLivery) return;
            string acId = Aircraft[_aircraftIndex].Id;
            string sightId = _galleryGunsightOption.GetItemMetadata((int)idx).AsString();
            _visual?.ApplyGunsight(sightId);
            if (!_batchMode)
            {
                GameSettings.SetAircraftGunsight(acId, sightId);
                GameSettings.Save();
            }
        };

        (_galleryArmamentLabel, _galleryArmamentOption) = AddGalleryLabeledDropdown(vbox, LocalizationService.Tr("single.loadout"));
        _galleryArmamentLabel.Visible = false;
        _galleryArmamentOption.Visible = false;
        _galleryArmamentOption.ItemSelected += idx =>
        {
            if (_syncingGalleryLivery) return;
            string loadoutName = _galleryArmamentOption.GetItemMetadata((int)idx).AsString();
            _visual?.ApplyOptionalLoadoutVisuals(null, loadoutName);
        };

        _galleryMarkingsOption.ItemSelected += idx =>
        {
            if (_syncingGalleryLivery) return;
            UpdateGalleryLivery(sel => sel with { MarkingsId = _galleryMarkingsOption.GetItemMetadata((int)idx).AsString() });
        };
        _galleryCamoOption.ItemSelected += idx =>
        {
            if (_syncingGalleryLivery) return;
            UpdateGalleryLivery(sel => sel with { CamouflageId = _galleryCamoOption.GetItemMetadata((int)idx).AsString() });
        };
        _galleryImmatOption.ItemSelected += idx =>
        {
            if (_syncingGalleryLivery) return;
            UpdateGalleryLivery(sel => sel with { ImmatriculationId = _galleryImmatOption.GetItemMetadata((int)idx).AsString() });
        };
        _galleryCustomCodeInput.TextChanged += text =>
        {
            if (_syncingGalleryLivery) return;
            UpdateGalleryLivery(sel => sel with
            {
                ImmatriculationId = AircraftLiverySelection.CustomImmatriculationId,
                CustomCode = AircraftLiverySelection.SanitizeCustomCode(text),
            });
        };
        _galleryCustomColorOption.ItemSelected += idx =>
        {
            if (_syncingGalleryLivery) return;
            UpdateGalleryLivery(sel => sel with { CustomColor = _galleryCustomColorOption.GetItemMetadata((int)idx).AsString() });
        };
    }

    private static OptionButton AddGalleryLiveryDropdown(VBoxContainer parent, string labelText) =>
        AddGalleryLabeledDropdown(parent, labelText).Option;

    private static (Label Label, OptionButton Option) AddGalleryLabeledDropdown(VBoxContainer parent, string labelText)
    {
        var label = new Label { Text = labelText };
        label.AddThemeFontSizeOverride("font_size", 11);
        label.AddThemeColorOverride("font_color", new Color(0.68f, 0.76f, 0.72f));
        parent.AddChild(label);

        var opt = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 26.0f),
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
            FitToLongestItem = false,
            ClipText = true,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        opt.AddThemeFontSizeOverride("font_size", 12);
        parent.AddChild(opt);
        return (label, opt);
    }

    private void ApplyAndSyncGalleryLivery(string aircraftId)
    {
        bool historicalOnly = GameSettings.LiveryHistoricalFilter
            && !(_batchMode || GameSettings.HasCliLiveryOverride);
        AircraftLiverySelection effective = GameSettings.GetEffectiveLivery(aircraftId);
        if (historicalOnly
            && AircraftLiveryRuntime.TryCoerce(aircraftId, effective, historicalOnly: true, out AircraftLiverySelection coerced))
        {
            effective = coerced;
        }

        _visual?.ApplyLivery(effective);
        string effectiveSight = GameSettings.GetEffectiveGunsight(aircraftId);
        _visual?.ApplyGunsight(effectiveSight);
        string galleryLoadout = !string.IsNullOrEmpty(GameSettings.CliGalleryLoadoutOverride)
            ? GameSettings.CliGalleryLoadoutOverride
            : (string.Equals(aircraftId, GameSettings.PlayerAircraft, StringComparison.Ordinal) && !_batchMode
                ? GameSettings.PlayerLoadout
                : "");
        _visual?.ApplyOptionalLoadoutVisuals(null, galleryLoadout);

        if (_liveryCard is null || _galleryHistoricalFilterCheck is null
            || _galleryCamoOption is null || _galleryMarkingsOption is null
            || _galleryImmatOption is null || _galleryCustomRow is null
            || _galleryCustomCodeInput is null || _galleryCustomColorOption is null)
        {
            return;
        }

        if (!AircraftLiveryRuntime.TryGetConfig(aircraftId, out _)
            || !AircraftLiveryRuntime.TryResolve(aircraftId, effective, out ResolvedAircraftLivery resolved))
        {
            _liveryCard.Visible = false;
            return;
        }

        _syncingGalleryLivery = true;
        try
        {
            _liveryCard.Visible = true;
            _galleryHistoricalFilterCheck.ButtonPressed = GameSettings.LiveryHistoricalFilter;
            AircraftLiveryCatalog catalog = AircraftLiveryRuntime.Catalog;
            AircraftLiverySelection sel = resolved.Selection;

            IReadOnlyList<LiveryMarkingsEntry> allowedMarkings = catalog.GetAllowedMarkings(aircraftId, historicalOnly);
            IReadOnlyList<LiveryCamouflageEntry> allowedCamos = catalog.GetAllowedCamouflages(aircraftId, sel.MarkingsId, historicalOnly);
            IReadOnlyList<LiveryImmatriculationEntry> allowedImmats = catalog.GetAllowedImmatriculations(aircraftId, sel.MarkingsId, historicalOnly);

            PopulateGalleryOption(_galleryMarkingsOption, allowedMarkings, m => (m.Id, m.DisplayName), sel.MarkingsId);
            PopulateGalleryOption(_galleryCamoOption, allowedCamos, c => (c.Id, c.DisplayName), sel.CamouflageId);
            PopulateGalleryOption(_galleryImmatOption, allowedImmats, i => (i.Id, i.DisplayName), sel.ImmatriculationId);

            bool isCustom = string.Equals(sel.ImmatriculationId, AircraftLiverySelection.CustomImmatriculationId, StringComparison.Ordinal);
            _galleryCustomRow.Visible = isCustom;
            if (!string.Equals(_galleryCustomCodeInput.Text, sel.CustomCode, StringComparison.Ordinal))
            {
                _galleryCustomCodeInput.Text = sel.CustomCode;
            }

            _galleryCustomColorOption.Clear();
            int colorIdx = 0;
            for (int i = 0; i < AircraftLiverySelection.CustomColorIds.Length; i++)
            {
                string colorId = AircraftLiverySelection.CustomColorIds[i];
                _galleryCustomColorOption.AddItem(LocalizationService.Tr($"livery.color.{colorId}"));
                _galleryCustomColorOption.SetItemMetadata(i, colorId);
                if (string.Equals(colorId, sel.CustomColor, StringComparison.Ordinal))
                {
                    colorIdx = i;
                }
            }

            if (_galleryCustomColorOption.ItemCount > 0)
            {
                _galleryCustomColorOption.Selected = colorIdx;
            }

            if (_galleryGunsightLabel is not null && _galleryGunsightOption is not null)
            {
                GunsightOption[] sightOpts = AircraftGunsightModel.GetOptions(aircraftId);
                bool hasSights = sightOpts.Length > 0;
                _galleryGunsightLabel.Visible = hasSights;
                _galleryGunsightOption.Visible = hasSights;
                if (hasSights)
                {
                    PopulateGalleryOption(
                        _galleryGunsightOption,
                        sightOpts,
                        s => (s.Id, LocalizationService.Tr(s.LocaleKey)),
                        effectiveSight);
                }
            }

            if (_galleryArmamentLabel is not null && _galleryArmamentOption is not null)
            {
                bool isNieuport = string.Equals(aircraftId, "nieuport-17", StringComparison.Ordinal);
                _galleryArmamentLabel.Visible = isNieuport;
                _galleryArmamentOption.Visible = isNieuport;
                if (isNieuport)
                {
                    var n17Opts = new (string Id, string Label)[]
                    {
                        ("", LocalizationService.Tr("gunsight.nieuport_vickers")),
                        ("lewis-overwing", LocalizationService.Tr("gunsight.nieuport_lewis")),
                        ("vickers+lewis", LocalizationService.Tr("gunsight.nieuport_both")),
                    };
                    PopulateGalleryOption(_galleryArmamentOption, n17Opts, o => o, galleryLoadout);
                }
            }
        }
        finally
        {
            _syncingGalleryLivery = false;
        }
    }

    private void OnGalleryHistoricalFilterToggled(bool pressed)
    {
        if (_syncingGalleryLivery)
        {
            return;
        }

        GameSettings.LiveryHistoricalFilter = pressed;
        string aircraftId = Aircraft[_aircraftIndex].Id;
        if (!_batchMode)
        {
            if (pressed
                && AircraftLiveryRuntime.TryCoerce(aircraftId, GameSettings.GetAircraftLivery(aircraftId), historicalOnly: true, out AircraftLiverySelection coerced))
            {
                GameSettings.SetAircraftLivery(aircraftId, coerced);
            }

            GameSettings.Save();
        }

        ApplyAndSyncGalleryLivery(aircraftId);
    }

    private void UpdateGalleryLivery(Func<AircraftLiverySelection, AircraftLiverySelection> mutator)
    {
        string aircraftId = Aircraft[_aircraftIndex].Id;
        bool historicalOnly = GameSettings.LiveryHistoricalFilter;
        AircraftLiverySelection current = _visual?.ActiveLiverySelection ?? GameSettings.GetEffectiveLivery(aircraftId);
        if (!AircraftLiveryRuntime.TryResolve(aircraftId, current, out ResolvedAircraftLivery resolved))
        {
            return;
        }

        AircraftLiverySelection next = mutator(resolved.Selection);
        if (historicalOnly
            && AircraftLiveryRuntime.TryCoerce(aircraftId, next, historicalOnly: true, out AircraftLiverySelection coerced))
        {
            next = coerced;
        }

        _visual?.ApplyLivery(next);
        if (!_batchMode)
        {
            GameSettings.SetAircraftLivery(aircraftId, next);
            GameSettings.Save();
        }

        ApplyAndSyncGalleryLivery(aircraftId);
    }

    private void OnGalleryLiveryReset()
    {
        string aircraftId = Aircraft[_aircraftIndex].Id;
        if (!AircraftLiveryRuntime.TryGetConfig(aircraftId, out AircraftLiveryConfig cfg))
        {
            return;
        }

        _visual?.ApplyLivery(cfg.DefaultSelection);
        if (!_batchMode)
        {
            GameSettings.SetAircraftLivery(aircraftId, cfg.DefaultSelection);
            GameSettings.Save();
        }

        ApplyAndSyncGalleryLivery(aircraftId);
    }

    private static void PopulateGalleryOption<T>(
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
}
