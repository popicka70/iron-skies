using System;
using Godot;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

public sealed partial class InGameMenu
{
    private Label _aircraftVisibilityLabel = null!;
    private OptionButton _aircraftVisibilityOption = null!;

    private void BuildAircraftVisibilitySetting(VBoxContainer body)
    {
        _aircraftVisibilityLabel = new Label { Text = LocalizationService.Tr("settings.aircraft_visibility") };
        RegisterFontScale(_aircraftVisibilityLabel, 14);
        body.AddChild(_aircraftVisibilityLabel);
        _aircraftVisibilityOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 32.0f) };
        RegisterFontScale(_aircraftVisibilityOption, 14);
        PopulateAircraftVisibilityOptions();
        _aircraftVisibilityOption.ItemSelected += index =>
        {
            if (_syncingSettings) return;
            GameSettings.AircraftVisibility =
                (AircraftVisibilityMode)_aircraftVisibilityOption.GetItemMetadata((int)index).AsInt32();
            GameSettings.Save();
            SettingsChanged?.Invoke();
        };
        body.AddChild(_aircraftVisibilityOption);
        _settingsFocusControls.Add(_aircraftVisibilityOption);
    }

    private void PopulateAircraftVisibilityOptions()
    {
        bool wasSyncing = _syncingSettings;
        _syncingSettings = true;
        _aircraftVisibilityOption.Clear();
        foreach (AircraftVisibilityMode mode in Enum.GetValues<AircraftVisibilityMode>())
        {
            int idx = _aircraftVisibilityOption.ItemCount;
            _aircraftVisibilityOption.AddItem(LocalizationService.Tr(
                "settings.aircraft_visibility." + AircraftVisibilityModel.ToConfigString(mode)));
            _aircraftVisibilityOption.SetItemMetadata(idx, (int)mode);
        }
        _aircraftVisibilityOption.Selected = (int)GameSettings.AircraftVisibility;
        _syncingSettings = wasSyncing;
    }

    private void SyncAircraftVisibilityOption()
    {
        if (_aircraftVisibilityOption is not null)
        {
            _aircraftVisibilityOption.Selected = (int)GameSettings.AircraftVisibility;
        }
    }

    private void RefreshAircraftVisibilityLocalization()
    {
        if (_aircraftVisibilityLabel is not null)
        {
            _aircraftVisibilityLabel.Text = LocalizationService.Tr("settings.aircraft_visibility");
            PopulateAircraftVisibilityOptions();
        }
    }
}
