using System;
using System.Collections.Generic;
using Godot;

namespace IronSkies.Game;

/// <summary>Rebindable flight controls. Keys are stored by action name in settings.cfg.</summary>
public enum FlightAction
{
    PitchUp,
    PitchDown,
    RollLeft,
    RollRight,
    RudderLeft,
    RudderRight,
    ThrottleUp,
    ThrottleDown,
    EngineStartStop,
    BlipSwitch,
    Fire,
    FireMachineGuns,
    FireCannons,
    FireRockets,
    Brake,
    BrakeLeft,
    BrakeRight,
    Flaps,
    Gear,
    CanopyToggle,
    RadiatorUp,
    RadiatorDown,
    MixtureRich,
    MixtureLean,
    SuperchargerToggle,
    TrimUp,
    TrimDown,
    TrimAileronLeft,
    TrimAileronRight,
    TrimRudderLeft,
    TrimRudderRight,
    TrimReset,
    Camera,
    Extinguish,
    Feather,
    Release,
    Jettison,
    Reset,
    CockpitFovWide,
    CockpitFovNormal,
    CockpitFovZoom,
    LookLeft,
    LookRight,
    LookUp,
    LookDown,
    LookCenter,
    HeadTrackToggle,
    BombBayToggle,
    BombAutopilotToggle,
    BombAutoReleaseToggle,
    BombsightStation,
    BombsightView,
    DiveBrakeToggle,
    ReleaseModeCycle,
    StationGroupCycle,
    FuzeModeCycle,
    TrainIntervalDown,
    TrainIntervalUp,
    BombsightCourseLeft,
    BombsightCourseRight,
    BombsightRateDown,
    BombsightRateUp,
    AutopilotToggle,
    RudderAssistToggle,
    GunnerStation,
    GunnerNextMount,
    CrewStationSchematic,
    CrewControlMode,
    GunnerPrevMount,
    GunnerReload,
    GunnerRoeCycle,
    GunnerRangeCycle,
    RadioRequestVector,
}

[Flags]
public enum FlightModifiers
{
    None = 0,
    Shift = 1,
    Ctrl = 2,
    Alt = 4,
    Meta = 8,
}

public static class FlightInput
{
    private static readonly Dictionary<FlightAction, Key> Defaults = new()
    {
        [FlightAction.PitchUp] = Key.Up,
        [FlightAction.PitchDown] = Key.Down,
        [FlightAction.RollLeft] = Key.Left,
        [FlightAction.RollRight] = Key.Right,
        [FlightAction.RudderLeft] = Key.A,
        [FlightAction.RudderRight] = Key.D,
        [FlightAction.ThrottleUp] = Key.W,
        [FlightAction.ThrottleDown] = Key.S,
        [FlightAction.EngineStartStop] = Key.E,
        [FlightAction.BlipSwitch] = Key.E,
        [FlightAction.Fire] = Key.Space,
        [FlightAction.FireMachineGuns] = Key.Key1,
        [FlightAction.FireCannons] = Key.Key2,
        [FlightAction.FireRockets] = Key.Space,
        [FlightAction.Brake] = Key.B,
        [FlightAction.BrakeLeft] = Key.Q,
        [FlightAction.BrakeRight] = Key.E,
        [FlightAction.Flaps] = Key.F,
        [FlightAction.Gear] = Key.G,
        [FlightAction.CanopyToggle] = Key.O,
        [FlightAction.RadiatorUp] = Key.L,
        [FlightAction.RadiatorDown] = Key.K,
        [FlightAction.MixtureRich] = Key.O,
        [FlightAction.MixtureLean] = Key.I,
        [FlightAction.SuperchargerToggle] = Key.U,
        [FlightAction.TrimUp] = Key.Period,
        [FlightAction.TrimDown] = Key.Comma,
        [FlightAction.TrimAileronRight] = Key.Period,
        [FlightAction.TrimAileronLeft] = Key.Comma,
        [FlightAction.TrimRudderRight] = Key.Period,
        [FlightAction.TrimRudderLeft] = Key.Comma,
        [FlightAction.TrimReset] = Key.Z,
        [FlightAction.Camera] = Key.C,
        [FlightAction.Extinguish] = Key.X,
        [FlightAction.Feather] = Key.J,
        // B is the wheel brakes and J feathers a damaged engine, so the store
        // release uses the next free keys (T/Y) rather than clashing (spec 0011 S5b).
        [FlightAction.Release] = Key.T,
        [FlightAction.Jettison] = Key.Y,
        [FlightAction.Reset] = Key.R,
        [FlightAction.CockpitFovWide] = Key.Bracketleft,
        [FlightAction.CockpitFovNormal] = Key.Backslash,
        [FlightAction.CockpitFovZoom] = Key.Bracketright,
        [FlightAction.LookLeft] = Key.Kp4,
        [FlightAction.LookRight] = Key.Kp6,
        [FlightAction.LookUp] = Key.Kp8,
        [FlightAction.LookDown] = Key.Kp2,
        [FlightAction.LookCenter] = Key.Kp5,
        [FlightAction.HeadTrackToggle] = Key.F8,
        // Spec 0061 WW2 bombing controls (verified conflict-free with M/H/F1-F5/F7-F12).
        [FlightAction.BombBayToggle] = Key.N,
        [FlightAction.BombAutopilotToggle] = Key.N,
        [FlightAction.BombAutoReleaseToggle] = Key.N,
        [FlightAction.BombsightStation] = Key.V,
        [FlightAction.BombsightView] = Key.V,
        [FlightAction.DiveBrakeToggle] = Key.P,
        [FlightAction.ReleaseModeCycle] = Key.T,
        [FlightAction.StationGroupCycle] = Key.T,
        [FlightAction.FuzeModeCycle] = Key.Y,
        [FlightAction.TrainIntervalDown] = Key.Bracketleft,
        [FlightAction.TrainIntervalUp] = Key.Bracketright,
        [FlightAction.BombsightCourseLeft] = Key.A,
        [FlightAction.BombsightCourseRight] = Key.D,
        [FlightAction.BombsightRateDown] = Key.S,
        [FlightAction.BombsightRateUp] = Key.W,
        // Spec 0069 flight aids: one free key, plain and shifted.
        [FlightAction.AutopilotToggle] = Key.F6,
        [FlightAction.RudderAssistToggle] = Key.F6,
        // Spec 0090 mouse-controlled defensive gunners: F7 / Shift+F7 (free function key).
        [FlightAction.GunnerStation] = Key.F7,
        [FlightAction.GunnerNextMount] = Key.F7,
        // Spec 0095 / 0131 non-pilot crew stations, mode toggle & AI gunner controls (verified conflict-free).
        [FlightAction.CrewStationSchematic] = Key.C,
        [FlightAction.CrewControlMode] = Key.Quoteleft,
        [FlightAction.GunnerPrevMount] = Key.F7,
        [FlightAction.GunnerReload] = Key.R,
        [FlightAction.GunnerRoeCycle] = Key.G,
        [FlightAction.GunnerRangeCycle] = Key.G,
        // Spec 0147 online GCI action guidance vector request (classic WW2 sim radio key).
        [FlightAction.RadioRequestVector] = Key.Tab,
    };

    private static readonly Dictionary<FlightAction, Key> Keys = new();
    private static readonly Dictionary<FlightAction, FlightModifiers> Modifiers = new();

    private static readonly Dictionary<FlightAction, FlightModifiers> DefaultModifiers = new()
    {
        [FlightAction.EngineStartStop] = FlightModifiers.Ctrl,
        [FlightAction.BlipSwitch] = FlightModifiers.Shift,
        [FlightAction.FireMachineGuns] = FlightModifiers.Ctrl,
        [FlightAction.FireCannons] = FlightModifiers.Ctrl,
        [FlightAction.FireRockets] = FlightModifiers.Shift,
        [FlightAction.CanopyToggle] = FlightModifiers.Ctrl,
        [FlightAction.TrimAileronLeft] = FlightModifiers.Shift,
        [FlightAction.TrimAileronRight] = FlightModifiers.Shift,
        [FlightAction.TrimRudderLeft] = FlightModifiers.Ctrl,
        [FlightAction.TrimRudderRight] = FlightModifiers.Ctrl,
        [FlightAction.BombAutopilotToggle] = FlightModifiers.Shift,
        [FlightAction.BombAutoReleaseToggle] = FlightModifiers.Ctrl,
        [FlightAction.BombsightView] = FlightModifiers.Shift,
        [FlightAction.ReleaseModeCycle] = FlightModifiers.Shift,
        [FlightAction.StationGroupCycle] = FlightModifiers.Ctrl,
        [FlightAction.FuzeModeCycle] = FlightModifiers.Shift,
        [FlightAction.TrainIntervalDown] = FlightModifiers.Shift,
        [FlightAction.TrainIntervalUp] = FlightModifiers.Shift,
        [FlightAction.BombsightCourseLeft] = FlightModifiers.Shift,
        [FlightAction.BombsightCourseRight] = FlightModifiers.Shift,
        [FlightAction.BombsightRateDown] = FlightModifiers.Shift,
        [FlightAction.BombsightRateUp] = FlightModifiers.Shift,
        [FlightAction.RudderAssistToggle] = FlightModifiers.Shift,
        [FlightAction.GunnerNextMount] = FlightModifiers.Shift,
        [FlightAction.CrewStationSchematic] = FlightModifiers.Ctrl,
        [FlightAction.GunnerPrevMount] = FlightModifiers.Ctrl,
        [FlightAction.GunnerReload] = FlightModifiers.Shift,
        [FlightAction.GunnerRoeCycle] = FlightModifiers.Shift,
        [FlightAction.GunnerRangeCycle] = FlightModifiers.Ctrl,
    };

    static FlightInput()
    {
        ResetDefaults();
    }

    public static IReadOnlyDictionary<FlightAction, Key> Bindings => Keys;

    public static Key Get(FlightAction action) =>
        Keys.TryGetValue(action, out Key key) ? key : Key.None;

    public static FlightModifiers GetModifiers(FlightAction action) =>
        Modifiers.TryGetValue(action, out FlightModifiers modifiers)
            ? modifiers
            : FlightModifiers.None;

    public static void Set(FlightAction action, Key key,
        FlightModifiers modifiers = FlightModifiers.None)
    {
        if (key != Key.None)
        {
            Keys[action] = key;
            Modifiers[action] = modifiers;
        }
    }

    public static void Clear(FlightAction action)
    {
        Keys[action] = Key.None;
        Modifiers[action] = FlightModifiers.None;
    }

    public static FlightAction? Find(
        FlightAction except, Key key, FlightModifiers modifiers)
    {
        if (key == Key.None)
        {
            return null;
        }

        foreach ((FlightAction action, Key bound) in Keys)
        {
            if (action != except && bound == key
                && GetModifiers(action) == modifiers)
            {
                return action;
            }
        }

        return null;
    }

    public static bool IsLookAction(FlightAction action) =>
        action is FlightAction.LookLeft
            or FlightAction.LookRight
            or FlightAction.LookUp
            or FlightAction.LookDown
            or FlightAction.LookCenter;

    /// <summary>
    /// True when <paramref name="key"/> is a pure modifier/lock key that must not finish
    /// a keyboard chord capture on its own (Spec 0132).
    /// </summary>
    public static bool IsStandaloneModifierKey(Key key) =>
        key is Key.Shift or Key.Ctrl or Key.Alt or Key.Meta
            or Key.Capslock or Key.Numlock or Key.Scrolllock;

    /// <summary>
    /// True when <paramref name="key"/> is reserved globally by <see cref="ScreenshotKey"/>
    /// (Print Screen and F12 always save a screenshot in every scene).
    /// </summary>
    public static bool IsReservedSystemKey(Key key) =>
        key is Key.Print or Key.F12;

    /// <summary>
    /// Combines <paramref name="modifiers"/> with the pressed standalone modifier key itself so
    /// live chord preview (e.g. <c>Ctrl+...</c>) displays on Windows where <c>WM_KEYDOWN</c> for
    /// a modifier key omits its own flag.
    /// </summary>
    public static FlightModifiers ModifiersIncludingKey(Key code, FlightModifiers modifiers) => code switch
    {
        Key.Shift => modifiers | FlightModifiers.Shift,
        Key.Ctrl => modifiers | FlightModifiers.Ctrl,
        Key.Alt => modifiers | FlightModifiers.Alt,
        Key.Meta => modifiers | FlightModifiers.Meta,
        _ => modifiers,
    };

    /// <summary>
    /// True when <paramref name="action"/> is a cockpit/chase look action still on its factory
    /// default binding so interactive rebinding can safely yield it without blocking the user.
    /// </summary>
    public static bool IsUncustomizedLookDefault(FlightAction action)
    {
        if (!IsLookAction(action) || !Defaults.TryGetValue(action, out Key defKey))
        {
            return false;
        }

        FlightModifiers defMods = DefaultModifiers.TryGetValue(action, out FlightModifiers m)
            ? m
            : FlightModifiers.None;
        return Get(action) == defKey && GetModifiers(action) == defMods;
    }

    public static bool ConflictsWithFlightAction(FlightAction lookAction)
    {
        if (!IsLookAction(lookAction))
        {
            return false;
        }

        Key key = Get(lookAction);
        if (key == Key.None)
        {
            return false;
        }

        FlightModifiers modifiers = GetModifiers(lookAction);
        foreach ((FlightAction other, Key bound) in Keys)
        {
            if (!IsLookAction(other)
                && bound == key
                && GetModifiers(other) == modifiers)
            {
                return true;
            }
        }

        return false;
    }

    public static void ResetDefaults()
    {
        Keys.Clear();
        Modifiers.Clear();
        foreach ((FlightAction action, Key key) in Defaults)
        {
            Keys[action] = key;
            Modifiers[action] = DefaultModifiers.TryGetValue(
                action, out FlightModifiers modifiers)
                ? modifiers
                : FlightModifiers.None;
        }
    }

    public static void Load(ConfigFile config)
    {
        ResetDefaults();
        foreach (FlightAction action in Defaults.Keys)
        {
            string keyName = action.ToString();
            if (!config.HasSectionKey("keys", keyName))
            {
                continue;
            }

            int code = (int)config.GetValue("keys", keyName, (int)Defaults[action]);
            if (Enum.IsDefined(typeof(Key), (long)code))
            {
                Keys[action] = (Key)code;
                int modifierCode = (int)config.GetValue(
                    "keys", $"{action}_modifiers", (int)Modifiers[action]);
                const int knownModifiers = (int)(FlightModifiers.Shift
                    | FlightModifiers.Ctrl | FlightModifiers.Alt | FlightModifiers.Meta);
                Modifiers[action] = (FlightModifiers)(modifierCode & knownModifiers);
            }
        }

        // Prevent uncustomized Look* defaults from firing alongside customized flight bindings (e.g. Kp2/4/6/8 trim).
        foreach (FlightAction action in Defaults.Keys)
        {
            if (IsLookAction(action)
                && !config.HasSectionKey("keys", action.ToString())
                && ConflictsWithFlightAction(action))
            {
                Keys[action] = Key.None;
            }
        }
    }

    public static void Save(ConfigFile config)
    {
        foreach ((FlightAction action, Key key) in Keys)
        {
            config.SetValue("keys", action.ToString(), (int)key);
            config.SetValue(
                "keys", $"{action}_modifiers", (int)GetModifiers(action));
        }
    }

    public static bool Pressed(FlightAction action)
    {
        Key key = Get(action);
        return key != Key.None
            && Input.IsPhysicalKeyPressed(key)
            && CurrentModifiers() == GetModifiers(action);
    }

    public static string KeyName(FlightAction action) =>
        FormatChord(Get(action), GetModifiers(action));

    public static string FormatChord(Key key, FlightModifiers modifiers)
    {
        if (key == Key.None)
        {
            return LocalizationService.Tr("input.not_bound");
        }

        string text = key == Key.Quoteleft ? "~" : OS.GetKeycodeString(key);
        if (string.IsNullOrEmpty(text))
        {
            text = key.ToString();
        }

        return FormatModifierPrefix(modifiers) + text;
    }

    public static string FormatModifierPrefix(FlightModifiers modifiers)
    {
        string prefix = "";
        if (modifiers.HasFlag(FlightModifiers.Ctrl)) prefix += "Ctrl+";
        if (modifiers.HasFlag(FlightModifiers.Shift)) prefix += "Shift+";
        if (modifiers.HasFlag(FlightModifiers.Alt)) prefix += "Alt+";
        if (modifiers.HasFlag(FlightModifiers.Meta)) prefix += "Meta+";
        return prefix;
    }

    public static FlightModifiers ModifiersFor(InputEventKey key)
    {
        FlightModifiers modifiers = FlightModifiers.None;
        if (key.ShiftPressed) modifiers |= FlightModifiers.Shift;
        if (key.CtrlPressed) modifiers |= FlightModifiers.Ctrl;
        if (key.AltPressed) modifiers |= FlightModifiers.Alt;
        if (key.MetaPressed) modifiers |= FlightModifiers.Meta;
        return modifiers;
    }

    private static FlightModifiers CurrentModifiers()
    {
        FlightModifiers modifiers = FlightModifiers.None;
        if (Input.IsPhysicalKeyPressed(Key.Shift) || Input.IsKeyPressed(Key.Shift)) modifiers |= FlightModifiers.Shift;
        if (Input.IsPhysicalKeyPressed(Key.Ctrl) || Input.IsKeyPressed(Key.Ctrl)) modifiers |= FlightModifiers.Ctrl;
        if (Input.IsPhysicalKeyPressed(Key.Alt) || Input.IsKeyPressed(Key.Alt)) modifiers |= FlightModifiers.Alt;
        if (Input.IsPhysicalKeyPressed(Key.Meta) || Input.IsKeyPressed(Key.Meta)) modifiers |= FlightModifiers.Meta;
        return modifiers;
    }

    public static string ActionLocaleKey(FlightAction action) => action switch
    {
        FlightAction.PitchUp => "input.action.pitch_up",
        FlightAction.PitchDown => "input.action.pitch_down",
        FlightAction.RollLeft => "input.action.roll_left",
        FlightAction.RollRight => "input.action.roll_right",
        FlightAction.RudderLeft => "input.action.rudder_left",
        FlightAction.RudderRight => "input.action.rudder_right",
        FlightAction.ThrottleUp => "input.action.throttle_up",
        FlightAction.ThrottleDown => "input.action.throttle_down",
        FlightAction.EngineStartStop => "input.action.engine_start_stop",
        FlightAction.BlipSwitch => "input.action.blip_switch",
        FlightAction.Fire => "input.action.fire",
        FlightAction.FireMachineGuns => "input.action.fire_machine_guns",
        FlightAction.FireCannons => "input.action.fire_cannons",
        FlightAction.FireRockets => "input.action.fire_rockets",
        FlightAction.Brake => "input.action.brake",
        FlightAction.BrakeLeft => "input.action.brake_left",
        FlightAction.BrakeRight => "input.action.brake_right",
        FlightAction.Flaps => "input.action.flaps",
        FlightAction.Gear => "input.action.gear",
        FlightAction.CanopyToggle => "input.action.canopy_toggle",
        FlightAction.RadiatorUp => "input.action.radiator_up",
        FlightAction.RadiatorDown => "input.action.radiator_down",
        FlightAction.MixtureRich => "input.action.mixture_rich",
        FlightAction.MixtureLean => "input.action.mixture_lean",
        FlightAction.SuperchargerToggle => "input.action.supercharger_toggle",
        FlightAction.TrimUp => "input.action.trim_up",
        FlightAction.TrimDown => "input.action.trim_down",
        FlightAction.TrimAileronLeft => "input.action.trim_aileron_left",
        FlightAction.TrimAileronRight => "input.action.trim_aileron_right",
        FlightAction.TrimRudderLeft => "input.action.trim_rudder_left",
        FlightAction.TrimRudderRight => "input.action.trim_rudder_right",
        FlightAction.TrimReset => "input.action.trim_reset",
        FlightAction.Camera => "input.action.camera",
        FlightAction.Extinguish => "input.action.extinguish",
        FlightAction.Feather => "input.action.feather",
        FlightAction.Release => "input.action.release",
        FlightAction.Jettison => "input.action.jettison",
        FlightAction.Reset => "input.action.reset",
        FlightAction.CockpitFovWide => "input.action.cockpit_fov_wide",
        FlightAction.CockpitFovNormal => "input.action.cockpit_fov_normal",
        FlightAction.CockpitFovZoom => "input.action.cockpit_fov_zoom",
        FlightAction.LookLeft => "input.action.look_left",
        FlightAction.LookRight => "input.action.look_right",
        FlightAction.LookUp => "input.action.look_up",
        FlightAction.LookDown => "input.action.look_down",
        FlightAction.LookCenter => "input.action.look_center",
        FlightAction.HeadTrackToggle => "input.action.head_track_toggle",
        FlightAction.BombBayToggle => "input.action.bomb_bay_toggle",
        FlightAction.BombAutopilotToggle => "input.action.bomb_autopilot_toggle",
        FlightAction.BombAutoReleaseToggle => "input.action.bomb_auto_release_toggle",
        FlightAction.BombsightStation => "input.action.bombsight_station",
        FlightAction.BombsightView => "input.action.bombsight_view",
        FlightAction.DiveBrakeToggle => "input.action.dive_brake_toggle",
        FlightAction.ReleaseModeCycle => "input.action.release_mode_cycle",
        FlightAction.StationGroupCycle => "input.action.station_group_cycle",
        FlightAction.FuzeModeCycle => "input.action.fuze_mode_cycle",
        FlightAction.TrainIntervalDown => "input.action.train_interval_down",
        FlightAction.TrainIntervalUp => "input.action.train_interval_up",
        FlightAction.BombsightCourseLeft => "input.action.bombsight_course_left",
        FlightAction.BombsightCourseRight => "input.action.bombsight_course_right",
        FlightAction.BombsightRateDown => "input.action.bombsight_rate_down",
        FlightAction.BombsightRateUp => "input.action.bombsight_rate_up",
        FlightAction.AutopilotToggle => "input.action.autopilot_toggle",
        FlightAction.RudderAssistToggle => "input.action.rudder_assist_toggle",
        FlightAction.GunnerStation => "input.action.gunner_station",
        FlightAction.GunnerNextMount => "input.action.gunner_next_mount",
        FlightAction.CrewStationSchematic => "input.action.crew_station_schematic",
        FlightAction.CrewControlMode => "input.action.crew_control_mode",
        FlightAction.GunnerPrevMount => "input.action.gunner_prev_mount",
        FlightAction.GunnerReload => "input.action.gunner_reload",
        FlightAction.GunnerRoeCycle => "input.action.gunner_roe_cycle",
        FlightAction.GunnerRangeCycle => "input.action.gunner_range_cycle",
        FlightAction.RadioRequestVector => "input.action.radio_request_vector",
        _ => string.Empty,
    };

    public static string Label(FlightAction action)
    {
        string key = ActionLocaleKey(action);
        if (key.Length > 0 && LocalizationService.Catalog.ContainsKey(key))
        {
            return LocalizationService.Tr(key);
        }

        return action switch
        {
            FlightAction.PitchUp => "Pitch up",
            FlightAction.PitchDown => "Pitch down",
            FlightAction.RollLeft => "Roll left",
            FlightAction.RollRight => "Roll right",
            FlightAction.RudderLeft => "Rudder left",
            FlightAction.RudderRight => "Rudder right",
            FlightAction.ThrottleUp => "Throttle up",
            FlightAction.ThrottleDown => "Throttle down",
            FlightAction.EngineStartStop => "Engine start / stop",
            FlightAction.BlipSwitch => "Rotary blip switch",
            FlightAction.Fire => "Fire guns",
            FlightAction.FireMachineGuns => "Fire machine guns",
            FlightAction.FireCannons => "Fire cannons",
            FlightAction.FireRockets => "Fire rockets",
            FlightAction.Brake => "Wheel brakes",
            FlightAction.BrakeLeft => "Left wheel brake",
            FlightAction.BrakeRight => "Right wheel brake",
            FlightAction.Flaps => "Flaps",
            FlightAction.Gear => "Landing gear",
            FlightAction.CanopyToggle => "Open / close canopy",
            FlightAction.RadiatorUp => "Radiator open",
            FlightAction.RadiatorDown => "Radiator close",
            FlightAction.MixtureRich => "Mixture rich",
            FlightAction.MixtureLean => "Mixture lean",
            FlightAction.SuperchargerToggle => "Supercharger stage",
            FlightAction.TrimUp => "Trim nose up",
            FlightAction.TrimDown => "Trim nose down",
            FlightAction.TrimAileronLeft => "Trim roll left",
            FlightAction.TrimAileronRight => "Trim roll right",
            FlightAction.TrimRudderLeft => "Trim yaw left",
            FlightAction.TrimRudderRight => "Trim yaw right",
            FlightAction.TrimReset => "Reset all trim",
            FlightAction.Camera => "Camera",
            FlightAction.Extinguish => "Extinguish fire",
            FlightAction.Feather => "Feather damaged engine",
            FlightAction.Release => "Release bomb / rocket",
            FlightAction.Jettison => "Jettison stores",
            FlightAction.Reset => "Reset flight",
            FlightAction.CockpitFovWide => "Cockpit FOV wide",
            FlightAction.CockpitFovNormal => "Cockpit FOV normal",
            FlightAction.CockpitFovZoom => "Cockpit FOV zoom",
            FlightAction.LookLeft => "Look left",
            FlightAction.LookRight => "Look right",
            FlightAction.LookUp => "Look up",
            FlightAction.LookDown => "Look down",
            FlightAction.LookCenter => "Center cockpit view",
            FlightAction.HeadTrackToggle => "Toggle head tracking",
            FlightAction.BombBayToggle => "Toggle bomb bay doors",
            FlightAction.BombAutopilotToggle => "Toggle bombing autopilot",
            FlightAction.BombAutoReleaseToggle => "Toggle bombsight auto-release",
            FlightAction.BombsightStation => "Cycle bombardier station",
            FlightAction.BombsightView => "Toggle bombsight eyepiece",
            FlightAction.DiveBrakeToggle => "Toggle dive brakes",
            FlightAction.ReleaseModeCycle => "Cycle bomb release mode",
            FlightAction.StationGroupCycle => "Cycle station group",
            FlightAction.FuzeModeCycle => "Cycle bomb fuze mode",
            FlightAction.TrainIntervalDown => "Decrease stick interval",
            FlightAction.TrainIntervalUp => "Increase stick interval",
            FlightAction.BombsightCourseLeft => "Bombsight course left",
            FlightAction.BombsightCourseRight => "Bombsight course right",
            FlightAction.BombsightRateDown => "Bombsight rate down",
            FlightAction.BombsightRateUp => "Bombsight rate up",
            FlightAction.AutopilotToggle => "Toggle level autopilot",
            FlightAction.RudderAssistToggle => "Toggle rudder assistance",
            FlightAction.GunnerStation => "Gunner station / cycle",
            FlightAction.GunnerNextMount => "Next gunner turret",
            FlightAction.CrewStationSchematic => "Crew stations",
            FlightAction.CrewControlMode => "Crew mode: Weapon / Select",
            FlightAction.GunnerPrevMount => "Previous gunner station",
            FlightAction.GunnerReload => "Gunner reload",
            FlightAction.GunnerRoeCycle => "AI gunners: fire / hold",
            FlightAction.GunnerRangeCycle => "AI gunners: engagement range",
            FlightAction.RadioRequestVector => "Radio: request GCI vector",
            _ => action.ToString(),
        };
    }
}
