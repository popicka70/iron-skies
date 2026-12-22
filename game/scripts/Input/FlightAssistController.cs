using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

/// <summary>
/// Hotkeys and HUD text for the player aids (spec 0069), shared by single player and
/// multiplayer. The control laws live in the engine-free <see cref="FlightAssist"/>.
/// </summary>
internal sealed class FlightAssistController
{
    private readonly FlightAssist _assist = new();
    private Label? _indicator;
    private bool _prevRudderKey;
    private bool _prevAutopilotKey;
    private bool _shownRudder;
    private bool _shownAutopilot;

    public bool AutopilotEngaged => _assist.AutopilotEngaged;

    public double TargetAltitudeM => _assist.TargetAltitudeM;

    public void Reset() => _assist.Reset();

    internal bool EngageForTest(AircraftSimulator sim, in Controls pilot) =>
        _assist.EngageAutopilot(sim.State, sim.Telemetry, pilot);

    /// <summary>Reads both toggles. Returns a status message to flash, or null.</summary>
    public string? ReadHotkeys(AircraftSimulator sim, in Controls pilot)
    {
        string? message = null;
        bool rudderKey = FlightInput.Pressed(FlightAction.RudderAssistToggle)
            || HotasInput.Pressed(HotasButton.RudderAssistToggle);
        if (rudderKey && !_prevRudderKey)
        {
            GameSettings.RudderAssistEnabled = !GameSettings.RudderAssistEnabled;
            GameSettings.Save();
            message = Status("hud.assist.rudder", GameSettings.RudderAssistEnabled);
        }
        _prevRudderKey = rudderKey;

        bool autopilotKey = FlightInput.Pressed(FlightAction.AutopilotToggle)
            || HotasInput.Pressed(HotasButton.AutopilotToggle);
        if (autopilotKey && !_prevAutopilotKey)
        {
            if (_assist.AutopilotEngaged)
            {
                _assist.DisengageAutopilot();
                message = Status("hud.assist.autopilot", false);
            }
            else if (_assist.EngageAutopilot(sim.State, sim.Telemetry, pilot))
            {
                // One autopilot at a time: the bombing autopilot would override the stick.
                sim.BombingAutopilotState.Disengage();
                message = Status("hud.assist.autopilot", true);
            }
            else
            {
                message = LocalizationService.Tr("hud.assist.airborne_only");
            }
        }
        _prevAutopilotKey = autopilotKey;
        return message;
    }

    /// <summary>
    /// Applies the active aids for one fixed step. Returns true in <paramref name="handedBack"/>
    /// when the pilot's stick (or a landing or crash) has just switched the autopilot off.
    /// </summary>
    public Controls Apply(AircraftSimulator sim, in Controls pilot, double dt, out bool handedBack)
    {
        bool wasEngaged = _assist.AutopilotEngaged;
        if (sim.Crashed || sim.BombingAutopilotState.Engaged)
        {
            _assist.Reset();
            handedBack = wasEngaged;
            return pilot;
        }

        _assist.RudderAssistEnabled = GameSettings.RudderAssistEnabled;
        Controls controls = _assist.Apply(sim.State, sim.Telemetry, pilot, dt);
        handedBack = wasEngaged && !_assist.AutopilotEngaged;
        return controls;
    }

    public static string AutopilotOffMessage() => Status("hud.assist.autopilot", false);

    /// <summary>Small steady indicator so an engaged aid is never a hidden mode.</summary>
    public void BuildIndicator(CanvasLayer layer)
    {
        _indicator = new Label
        {
            Size = new Vector2(360.0f, HudBottomStack.IndicatorHeightPx),
            HorizontalAlignment = HorizontalAlignment.Center,
            Visible = false,
            MouseFilter = Control.MouseFilterEnum.Ignore,
        };
        _indicator.AddThemeFontSizeOverride("font_size", 13);
        _indicator.AddThemeColorOverride("font_color", new Color(0.75f, 0.96f, 0.80f, 0.85f));
        _indicator.AddThemeColorOverride("font_shadow_color", new Color(0.0f, 0.0f, 0.0f, 0.9f));
        layer.AddChild(_indicator);
    }

    public void UpdateIndicator(bool hudVisible, bool aidsAvailable, HudVisualCaptionsPanel? captions)
    {
        if (_indicator is null || captions is null)
        {
            return;
        }

        bool rudder = aidsAvailable && GameSettings.RudderAssistEnabled;
        bool autopilot = aidsAvailable && _assist.AutopilotEngaged;
        if (rudder != _shownRudder || autopilot != _shownAutopilot)
        {
            _shownRudder = rudder;
            _shownAutopilot = autopilot;
            string rudderText = rudder ? LocalizationService.Tr("hud.assist.rudder") : "";
            string autopilotText = autopilot ? LocalizationService.Tr("hud.assist.autopilot") : "";
            _indicator.Text = rudder && autopilot ? $"{autopilotText}  |  {rudderText}" : autopilotText + rudderText;
        }

        _indicator.Visible = hudVisible && (rudder || autopilot);
        if (_indicator.Visible)
        {
            Vector2 viewport = _indicator.GetViewportRect().Size;
            _indicator.Position = new Vector2(
                viewport.X * 0.5f - 180.0f,
                HudBottomStack.IndicatorTop(captions.TopEdge(viewport.Y)));
        }
    }

    private static string Status(string nameKey, bool on) =>
        LocalizationService.Tr(nameKey) + ": " + LocalizationService.Tr(on ? "hud.assist.on" : "hud.assist.off");
}
