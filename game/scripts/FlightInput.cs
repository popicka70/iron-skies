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
    Fire,
    Brake,
    BrakeLeft,
    BrakeRight,
    Flaps,
    Gear,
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
        [FlightAction.Fire] = Key.Space,
        [FlightAction.Brake] = Key.B,
        [FlightAction.BrakeLeft] = Key.Q,
        [FlightAction.BrakeRight] = Key.E,
        [FlightAction.Flaps] = Key.F,
        [FlightAction.Gear] = Key.G,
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
    };

    private static readonly Dictionary<FlightAction, Key> Keys = new();
    private static readonly Dictionary<FlightAction, FlightModifiers> Modifiers = new();

    private static readonly Dictionary<FlightAction, FlightModifiers> DefaultModifiers = new()
    {
        [FlightAction.TrimAileronLeft] = FlightModifiers.Shift,
        [FlightAction.TrimAileronRight] = FlightModifiers.Shift,
        [FlightAction.TrimRudderLeft] = FlightModifiers.Ctrl,
        [FlightAction.TrimRudderRight] = FlightModifiers.Ctrl,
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

    public static string KeyName(FlightAction action)
    {
        Key key = Get(action);
        if (key == Key.None)
        {
            return LocalizationService.Tr("input.not_bound");
        }

        string text = OS.GetKeycodeString(key);
        if (string.IsNullOrEmpty(text))
        {
            text = key.ToString();
        }

        FlightModifiers modifiers = GetModifiers(action);
        string prefix = "";
        if (modifiers.HasFlag(FlightModifiers.Ctrl)) prefix += "Ctrl+";
        if (modifiers.HasFlag(FlightModifiers.Shift)) prefix += "Shift+";
        if (modifiers.HasFlag(FlightModifiers.Alt)) prefix += "Alt+";
        if (modifiers.HasFlag(FlightModifiers.Meta)) prefix += "Meta+";
        return prefix + text;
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
        if (Input.IsPhysicalKeyPressed(Key.Shift)) modifiers |= FlightModifiers.Shift;
        if (Input.IsPhysicalKeyPressed(Key.Ctrl)) modifiers |= FlightModifiers.Ctrl;
        if (Input.IsPhysicalKeyPressed(Key.Alt)) modifiers |= FlightModifiers.Alt;
        if (Input.IsPhysicalKeyPressed(Key.Meta)) modifiers |= FlightModifiers.Meta;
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
        FlightAction.Fire => "input.action.fire",
        FlightAction.Brake => "input.action.brake",
        FlightAction.BrakeLeft => "input.action.brake_left",
        FlightAction.BrakeRight => "input.action.brake_right",
        FlightAction.Flaps => "input.action.flaps",
        FlightAction.Gear => "input.action.gear",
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
            FlightAction.Fire => "Fire guns",
            FlightAction.Brake => "Wheel brakes",
            FlightAction.BrakeLeft => "Left wheel brake",
            FlightAction.BrakeRight => "Right wheel brake",
            FlightAction.Flaps => "Flaps",
            FlightAction.Gear => "Landing gear",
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
            FlightAction.Release => "Release store",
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
            _ => action.ToString(),
        };
    }
}
