using System;
using Godot;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

public sealed partial class Launcher : Control
{
    private PanelContainer _languageBarPanel = null!;

    private void BuildLanguageBar()
    {
        _languageBarPanel = new PanelContainer
        {
            AnchorLeft = 1.0f,
            AnchorTop = 0.0f,
            AnchorRight = 1.0f,
            AnchorBottom = 0.0f,
            GrowHorizontal = GrowDirection.Begin,
            OffsetLeft = -270.0f,
            OffsetTop = 8.0f,
            OffsetRight = -16.0f,
            OffsetBottom = 42.0f,
        };
        _languageBarPanel.AddThemeStyleboxOverride(
            "panel",
            UiAccessibility.CreatePanelStyle(
                GameSettings.CurrentPalette, GameSettings.HudHighContrast, 12.0f, 5.0f));
        AddChild(_languageBarPanel);

        var row = new HBoxContainer();
        row.AddThemeConstantOverride("separation", 8);
        _languageBarPanel.AddChild(row);

        _settingsLanguageLabel = new Label
        {
            Text = LocalizationService.Tr("settings.language"),
            SizeFlagsVertical = SizeFlags.ShrinkCenter,
        };
        RegisterFontScale(_settingsLanguageLabel, 13);
        _settingsLanguageLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.74f));
        row.AddChild(_settingsLanguageLabel);

        _languageOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(168.0f, 26.0f),
            FocusMode = FocusModeEnum.All,
        };
        RegisterFontScale(_languageOption, 13);
        PopulateLanguageOptions();
        _languageOption.ItemSelected += index =>
        {
            if (_syncingSettings)
            {
                return;
            }

            string code = _languageOption.GetItemMetadata((int)index).AsString();
            GameSettings.Language = LocalizationCatalog.NormalizeOrDefault(code);
            GameSettings.Save();
            LocalizationService.SetLanguage(GameSettings.Language);
        };
        row.AddChild(_languageOption);
    }
}
