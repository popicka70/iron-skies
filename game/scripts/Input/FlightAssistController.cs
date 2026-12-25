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

    public AutopilotOrigin AutopilotOrigin => _assist.AutopilotOrigin;

    public double TargetAltitudeM => _assist.TargetAltitudeM;

    public void Reset() => _assist.Reset();

    internal bool EngageForTest(AircraftSimulator sim, in Controls pilot) =>
        _assist.EngageAutopilot(sim.State, sim.Telemetry, pilot);

    /// <summary>
    /// Automatically engages Spec 0069 straight-and-level autopilot when leaving the pilot seat
    /// for a dedicated crew station (ADR-0046 Pillar 2). Leaves any already-active manual,
    /// crew-handoff, or bombing autopilot untouched and returns false when nothing newly engaged.
    /// </summary>
    public bool TryEngageCrewHandoff(
        AircraftState state,
        in FlightTelemetry tel,
        in Controls pilot,
        bool bombingAutopilotEngaged,
        bool crashed = false)
    {
        if (!GameSettings.AutoLevelOnCrewStation
            || crashed
            || tel.OnGround
            || tel.SpeedMs < 20.0
            || _assist.AutopilotEngaged
            || bombingAutopilotEngaged)
        {
            return false;
        }

        return _assist.EngageCrewHandoff(state, in tel, in pilot);
    }

    /// <summary>Convenience overload forwarding simulator state, telemetry, and bombing-AP status.</summary>
    public bool TryEngageCrewHandoff(AircraftSimulator sim, in Controls pilot)
    {
        FlightTelemetry tel = sim.Telemetry;
        return TryEngageCrewHandoff(
            sim.State,
            in tel,
            in pilot,
            sim.BombingAutopilotState.Engaged,
            sim.Crashed);
    }

    /// <summary>
    /// Re-latches the stick breakout reference when the player returns to the pilot seat so
    /// Option B smooth stick breakout (&gt;20% deflection or F6) triggers cleanly with zero jerk.
    /// </summary>
    public void OnReturnedToPilotSeat(in Controls currentPilot) =>
        _assist.SyncStickReference(in currentPilot);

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
    /// Pass <paramref name="awayFromPilotSeat"/> = <see langword="true"/> while occupying a
    /// non-pilot crew station so noisy or off-center joystick axes cannot cancel autopilot.
    /// </summary>
    public Controls Apply(
        AircraftSimulator sim,
        in Controls pilot,
        double dt,
        out bool handedBack,
        bool awayFromPilotSeat = false)
    {
        bool wasEngaged = _assist.AutopilotEngaged;
        if (sim.Crashed || sim.BombingAutopilotState.Engaged)
        {
            _assist.Reset();
            handedBack = wasEngaged;
            return pilot;
        }

        _assist.RudderAssistEnabled = GameSettings.RudderAssistEnabled;
        Controls controls = _assist.Apply(
            sim.State, sim.Telemetry, pilot, dt, suppressStickBreakout: awayFromPilotSeat);
        handedBack = wasEngaged && !_assist.AutopilotEngaged;
        return controls;
    }

    public static string AutopilotOffMessage() => Status("hud.assist.autopilot", false);

    public static string AutopilotCrewEngagedMessage() =>
        LocalizationService.Tr("crew.hud.autopilot_engaged");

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
