using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Input;

namespace IronSkies.Game;

public enum HotasAxis
{
    Pitch,
    Roll,
    Yaw,
    Throttle,
    Radiator,
    TrimElevator,
    TrimAileron,
    TrimRudder,
    Mixture,
    Brake,
    BrakeLeft,
    BrakeRight,
    CameraYaw,
    CameraPitch,
    CockpitFov,
}

public enum HotasButton
{
    PitchUp,
    PitchDown,
    RollLeft,
    RollRight,
    RudderLeft,
    RudderRight,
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
    Camera,
    CameraLeft,
    CameraRight,
    CameraUp,
    CameraDown,
    CameraCenter,
    ThrottleUp,
    ThrottleDown,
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
    Extinguish,
    Feather,
    Release,
    Jettison,
    Reset,
    CockpitFovWide,
    CockpitFovNormal,
    CockpitFovZoom,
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

public sealed class HotasAxisBinding
{
    public bool Bound;
    public string DeviceGuid = "";
    public string DeviceName = "";
    public int DeviceIndex = -1;
    public int AxisIndex;
    public bool Invert;
    public double Min = -1.0;
    public double Max = 1.0;
    public bool Unipolar;
}

public sealed class HotasButtonBinding
{
    public bool Bound;
    public string DeviceGuid = "";
    public string DeviceName = "";
    public int DeviceIndex = -1;
    public int ButtonIndex;
    /// <summary>When >= 0 with <see cref="AxisDirection"/> != 0, binds a spring-centered axis half as a digital button.</summary>
    public int AxisIndex = -1;
    public int AxisDirection;
    public bool IsAxisDigital => AxisIndex >= 0 && AxisDirection != 0;
}

public readonly record struct HotasDevice(int Index, string Name, string Guid);

/// <summary>
/// Multi-device HOTAS layer. Every action can be bound to any axis/button on any
/// connected device; devices are resolved by SDL GUID so indexes may change.
/// </summary>
public static class HotasInput
{
    private static readonly Dictionary<HotasAxis, HotasAxisBinding> Axes = new();
    private static readonly Dictionary<HotasButton, HotasButtonBinding> Buttons = new();
    private static readonly Dictionary<HotasAxis, double> Values = new();
    private static readonly Dictionary<HotasButton, bool> PressedStates = new();
    private static readonly Dictionary<HotasButton, bool> PreviousStates = new();
    private static readonly Dictionary<HotasButton, bool> JustPressedStates = new();

    // Connected-device snapshot, refreshed about once a second. Calling
    // Input.GetConnectedJoypads()/GetJoyGuid()/GetJoyName() per binding per frame
    // allocates a Godot Array plus strings; with an unplugged HOTAS bound in the
    // settings that was the largest per-frame allocator in the game (spec 0009
    // remaining work 8). Resolution is a loop over at most a handful of pads.
    private static int[] _padIndices = Array.Empty<int>();
    private static string[] _padGuids = Array.Empty<string>();
    private static string[] _padNames = Array.Empty<string>();
    private static int _padCount;
    private const int DeviceRefreshFrames = 60;   // ~1 s at the 60 Hz physics tick
    private static int _refreshFrames = 1;
    private static string? _summary;

    static HotasInput()
    {
        ResetAll();
        RefreshDevices();
    }

    public static IReadOnlyDictionary<HotasAxis, HotasAxisBinding> AxisBindings => Axes;
    public static IReadOnlyDictionary<HotasButton, HotasButtonBinding> ButtonBindings => Buttons;

    public static int AxisCount => Axes.Count;

    public static bool IsUnipolar(HotasAxis action) => action switch
    {
        HotasAxis.Throttle => true,
        HotasAxis.Radiator => true,
        HotasAxis.Mixture => true,
        HotasAxis.Brake => true,
        HotasAxis.BrakeLeft => true,
        HotasAxis.BrakeRight => true,
        HotasAxis.CockpitFov => true,
        _ => false,
    };

    public static string AxisLocaleKey(HotasAxis action) => action switch
    {
        HotasAxis.Pitch => "input.axis.pitch",
        HotasAxis.Roll => "input.axis.roll",
        HotasAxis.Yaw => "input.axis.yaw",
        HotasAxis.Throttle => "input.axis.throttle",
        HotasAxis.Radiator => "input.axis.radiator",
        HotasAxis.TrimElevator => "input.axis.trim_elevator",
        HotasAxis.TrimAileron => "input.axis.trim_aileron",
        HotasAxis.TrimRudder => "input.axis.trim_rudder",
        HotasAxis.Mixture => "input.axis.mixture",
        HotasAxis.Brake => "input.axis.brake",
        HotasAxis.BrakeLeft => "input.axis.brake_left",
        HotasAxis.BrakeRight => "input.axis.brake_right",
        HotasAxis.CameraYaw => "input.axis.camera_yaw",
        HotasAxis.CameraPitch => "input.axis.camera_pitch",
        HotasAxis.CockpitFov => "input.axis.cockpit_fov",
        _ => string.Empty,
    };

    public static string AxisLabel(HotasAxis action)
    {
        string key = AxisLocaleKey(action);
        if (key.Length > 0 && LocalizationService.Catalog.ContainsKey(key))
        {
            return LocalizationService.Tr(key);
        }

        return action switch
        {
            HotasAxis.Pitch => "Pitch",
            HotasAxis.Roll => "Roll",
            HotasAxis.Yaw => "Yaw",
            HotasAxis.Throttle => "Throttle",
            HotasAxis.Radiator => "Radiator",
            HotasAxis.TrimElevator => "Pitch trim",
            HotasAxis.TrimAileron => "Roll trim",
            HotasAxis.TrimRudder => "Yaw trim",
            HotasAxis.Mixture => "Mixture",
            HotasAxis.Brake => "Brake axis",
            HotasAxis.BrakeLeft => "Left brake axis",
            HotasAxis.BrakeRight => "Right brake axis",
            HotasAxis.CameraYaw => "Camera yaw",
            HotasAxis.CameraPitch => "Camera pitch",
            HotasAxis.CockpitFov => "Cockpit FOV",
            _ => action.ToString(),
        };
    }

    public static string ButtonLocaleKey(HotasButton action) => action switch
    {
        HotasButton.PitchUp => "input.action.pitch_up",
        HotasButton.PitchDown => "input.action.pitch_down",
        HotasButton.RollLeft => "input.action.roll_left",
        HotasButton.RollRight => "input.action.roll_right",
        HotasButton.RudderLeft => "input.action.rudder_left",
        HotasButton.RudderRight => "input.action.rudder_right",
        HotasButton.EngineStartStop => "input.action.engine_start_stop",
        HotasButton.BlipSwitch => "input.action.blip_switch",
        HotasButton.Fire => "input.action.fire",
        HotasButton.FireMachineGuns => "input.action.fire_machine_guns",
        HotasButton.FireCannons => "input.action.fire_cannons",
        HotasButton.FireRockets => "input.action.fire_rockets",
        HotasButton.Brake => "input.action.brake",
        HotasButton.BrakeLeft => "input.action.brake_left",
        HotasButton.BrakeRight => "input.action.brake_right",
        HotasButton.Flaps => "input.action.flaps",
        HotasButton.Gear => "input.action.gear",
        HotasButton.CanopyToggle => "input.action.canopy_toggle",
        HotasButton.Camera => "input.action.camera",
        HotasButton.CameraLeft => "input.action.look_left",
        HotasButton.CameraRight => "input.action.look_right",
        HotasButton.CameraUp => "input.action.look_up",
        HotasButton.CameraDown => "input.action.look_down",
        HotasButton.CameraCenter => "input.action.look_center",
        HotasButton.ThrottleUp => "input.action.throttle_up",
        HotasButton.ThrottleDown => "input.action.throttle_down",
        HotasButton.RadiatorUp => "input.action.radiator_up",
        HotasButton.RadiatorDown => "input.action.radiator_down",
        HotasButton.MixtureRich => "input.action.mixture_rich",
        HotasButton.MixtureLean => "input.action.mixture_lean",
        HotasButton.SuperchargerToggle => "input.action.supercharger_toggle",
        HotasButton.TrimUp => "input.action.trim_up",
        HotasButton.TrimDown => "input.action.trim_down",
        HotasButton.TrimAileronLeft => "input.action.trim_aileron_left",
        HotasButton.TrimAileronRight => "input.action.trim_aileron_right",
        HotasButton.TrimRudderLeft => "input.action.trim_rudder_left",
        HotasButton.TrimRudderRight => "input.action.trim_rudder_right",
        HotasButton.TrimReset => "input.action.trim_reset",
        HotasButton.Extinguish => "input.action.extinguish",
        HotasButton.Feather => "input.action.feather",
        HotasButton.Release => "input.action.release",
        HotasButton.Jettison => "input.action.jettison",
        HotasButton.Reset => "input.action.reset",
        HotasButton.CockpitFovWide => "input.action.cockpit_fov_wide",
        HotasButton.CockpitFovNormal => "input.action.cockpit_fov_normal",
        HotasButton.CockpitFovZoom => "input.action.cockpit_fov_zoom",
        HotasButton.HeadTrackToggle => "input.action.head_track_toggle",
        HotasButton.BombBayToggle => "input.action.bomb_bay_toggle",
        HotasButton.BombAutopilotToggle => "input.action.bomb_autopilot_toggle",
        HotasButton.BombAutoReleaseToggle => "input.action.bomb_auto_release_toggle",
        HotasButton.BombsightStation => "input.action.bombsight_station",
        HotasButton.BombsightView => "input.action.bombsight_view",
        HotasButton.DiveBrakeToggle => "input.action.dive_brake_toggle",
        HotasButton.ReleaseModeCycle => "input.action.release_mode_cycle",
        HotasButton.StationGroupCycle => "input.action.station_group_cycle",
        HotasButton.FuzeModeCycle => "input.action.fuze_mode_cycle",
        HotasButton.TrainIntervalDown => "input.action.train_interval_down",
        HotasButton.TrainIntervalUp => "input.action.train_interval_up",
        HotasButton.BombsightCourseLeft => "input.action.bombsight_course_left",
        HotasButton.BombsightCourseRight => "input.action.bombsight_course_right",
        HotasButton.BombsightRateDown => "input.action.bombsight_rate_down",
        HotasButton.BombsightRateUp => "input.action.bombsight_rate_up",
        HotasButton.AutopilotToggle => "input.action.autopilot_toggle",
        HotasButton.RudderAssistToggle => "input.action.rudder_assist_toggle",
        HotasButton.GunnerStation => "input.action.gunner_station",
        HotasButton.GunnerNextMount => "input.action.gunner_next_mount",
        HotasButton.CrewStationSchematic => "input.action.crew_station_schematic",
        HotasButton.CrewControlMode => "input.action.crew_control_mode",
        HotasButton.GunnerPrevMount => "input.action.gunner_prev_mount",
        HotasButton.GunnerReload => "input.action.gunner_reload",
        HotasButton.GunnerRoeCycle => "input.action.gunner_roe_cycle",
        HotasButton.GunnerRangeCycle => "input.action.gunner_range_cycle",
        HotasButton.RadioRequestVector => "input.action.radio_request_vector",
        _ => string.Empty,
    };

    public static string ButtonLabel(HotasButton action)
    {
        string key = ButtonLocaleKey(action);
        if (key.Length > 0 && LocalizationService.Catalog.ContainsKey(key))
        {
            return LocalizationService.Tr(key);
        }

        return action switch
        {
            HotasButton.PitchUp => "Pitch up",
            HotasButton.PitchDown => "Pitch down",
            HotasButton.RollLeft => "Roll left",
            HotasButton.RollRight => "Roll right",
            HotasButton.RudderLeft => "Rudder left",
            HotasButton.RudderRight => "Rudder right",
            HotasButton.EngineStartStop => "Engine start / stop",
            HotasButton.BlipSwitch => "Rotary blip switch",
            HotasButton.Fire => "Fire guns",
            HotasButton.FireMachineGuns => "Fire machine guns",
            HotasButton.FireCannons => "Fire cannons",
            HotasButton.FireRockets => "Fire rockets",
            HotasButton.Brake => "Wheel brakes",
            HotasButton.BrakeLeft => "Left wheel brake",
            HotasButton.BrakeRight => "Right wheel brake",
            HotasButton.Flaps => "Flaps",
            HotasButton.Gear => "Landing gear",
            HotasButton.CanopyToggle => "Open / close canopy",
            HotasButton.Camera => "Switch view",
            HotasButton.CameraLeft => "Camera look left",
            HotasButton.CameraRight => "Camera look right",
            HotasButton.CameraUp => "Camera look up",
            HotasButton.CameraDown => "Camera look down",
            HotasButton.CameraCenter => "Center cockpit view",
            HotasButton.ThrottleUp => "Throttle up",
            HotasButton.ThrottleDown => "Throttle down",
            HotasButton.RadiatorUp => "Radiator open",
            HotasButton.RadiatorDown => "Radiator close",
            HotasButton.MixtureRich => "Mixture rich",
            HotasButton.MixtureLean => "Mixture lean",
            HotasButton.SuperchargerToggle => "Supercharger stage",
            HotasButton.TrimUp => "Trim nose up",
            HotasButton.TrimDown => "Trim nose down",
            HotasButton.TrimAileronLeft => "Trim roll left",
            HotasButton.TrimAileronRight => "Trim roll right",
            HotasButton.TrimRudderLeft => "Trim yaw left",
            HotasButton.TrimRudderRight => "Trim yaw right",
            HotasButton.TrimReset => "Reset all trim",
            HotasButton.Extinguish => "Extinguish fire",
            HotasButton.Feather => "Feather damaged engine",
            HotasButton.Release => "Release bomb / rocket",
            HotasButton.Jettison => "Jettison stores",
            HotasButton.Reset => "Reset flight",
            HotasButton.CockpitFovWide => "Cockpit FOV wide",
            HotasButton.CockpitFovNormal => "Cockpit FOV normal",
            HotasButton.CockpitFovZoom => "Cockpit FOV zoom",
            HotasButton.HeadTrackToggle => "Toggle head tracking",
            HotasButton.BombBayToggle => "Toggle bomb bay doors",
            HotasButton.BombAutopilotToggle => "Toggle bombing autopilot",
            HotasButton.BombAutoReleaseToggle => "Toggle bombsight auto-release",
            HotasButton.BombsightStation => "Cycle bombardier station",
            HotasButton.BombsightView => "Toggle bombsight eyepiece",
            HotasButton.DiveBrakeToggle => "Toggle dive brakes",
            HotasButton.ReleaseModeCycle => "Cycle bomb release mode",
            HotasButton.StationGroupCycle => "Cycle station group",
            HotasButton.FuzeModeCycle => "Cycle bomb fuze mode",
            HotasButton.TrainIntervalDown => "Decrease stick interval",
            HotasButton.TrainIntervalUp => "Increase stick interval",
            HotasButton.BombsightCourseLeft => "Bombsight course left",
            HotasButton.BombsightCourseRight => "Bombsight course right",
            HotasButton.BombsightRateDown => "Bombsight rate down",
            HotasButton.BombsightRateUp => "Bombsight rate up",
            HotasButton.AutopilotToggle => "Toggle level autopilot",
            HotasButton.RudderAssistToggle => "Toggle rudder assistance",
            HotasButton.GunnerStation => "Gunner station / cycle",
            HotasButton.GunnerNextMount => "Next gunner turret",
            HotasButton.CrewStationSchematic => "Crew stations",
            HotasButton.CrewControlMode => "Crew mode: Weapon / Select",
            HotasButton.GunnerPrevMount => "Previous gunner station",
            HotasButton.GunnerReload => "Gunner reload",
            HotasButton.GunnerRoeCycle => "AI gunners: fire / hold",
            HotasButton.GunnerRangeCycle => "AI gunners: engagement range",
            HotasButton.RadioRequestVector => "Radio: request GCI vector",
            _ => action.ToString(),
        };
    }

    /// <summary>
    /// Maps a <see cref="FlightAction"/> to its corresponding <see cref="HotasButton"/>
    /// so every action in Key Bindings can also be triggered by a joystick button.
    /// </summary>
    public static bool TryGetHotasButton(FlightAction action, out HotasButton button)
    {
        switch (action)
        {
            case FlightAction.PitchUp: button = HotasButton.PitchUp; return true;
            case FlightAction.PitchDown: button = HotasButton.PitchDown; return true;
            case FlightAction.RollLeft: button = HotasButton.RollLeft; return true;
            case FlightAction.RollRight: button = HotasButton.RollRight; return true;
            case FlightAction.RudderLeft: button = HotasButton.RudderLeft; return true;
            case FlightAction.RudderRight: button = HotasButton.RudderRight; return true;
            case FlightAction.ThrottleUp: button = HotasButton.ThrottleUp; return true;
            case FlightAction.ThrottleDown: button = HotasButton.ThrottleDown; return true;
            case FlightAction.EngineStartStop: button = HotasButton.EngineStartStop; return true;
            case FlightAction.BlipSwitch: button = HotasButton.BlipSwitch; return true;
            case FlightAction.Fire: button = HotasButton.Fire; return true;
            case FlightAction.FireMachineGuns: button = HotasButton.FireMachineGuns; return true;
            case FlightAction.FireCannons: button = HotasButton.FireCannons; return true;
            case FlightAction.FireRockets: button = HotasButton.FireRockets; return true;
            case FlightAction.Brake: button = HotasButton.Brake; return true;
            case FlightAction.BrakeLeft: button = HotasButton.BrakeLeft; return true;
            case FlightAction.BrakeRight: button = HotasButton.BrakeRight; return true;
            case FlightAction.Flaps: button = HotasButton.Flaps; return true;
            case FlightAction.Gear: button = HotasButton.Gear; return true;
            case FlightAction.CanopyToggle: button = HotasButton.CanopyToggle; return true;
            case FlightAction.RadiatorUp: button = HotasButton.RadiatorUp; return true;
            case FlightAction.RadiatorDown: button = HotasButton.RadiatorDown; return true;
            case FlightAction.MixtureRich: button = HotasButton.MixtureRich; return true;
            case FlightAction.MixtureLean: button = HotasButton.MixtureLean; return true;
            case FlightAction.SuperchargerToggle: button = HotasButton.SuperchargerToggle; return true;
            case FlightAction.TrimUp: button = HotasButton.TrimUp; return true;
            case FlightAction.TrimDown: button = HotasButton.TrimDown; return true;
            case FlightAction.TrimAileronLeft: button = HotasButton.TrimAileronLeft; return true;
            case FlightAction.TrimAileronRight: button = HotasButton.TrimAileronRight; return true;
            case FlightAction.TrimRudderLeft: button = HotasButton.TrimRudderLeft; return true;
            case FlightAction.TrimRudderRight: button = HotasButton.TrimRudderRight; return true;
            case FlightAction.TrimReset: button = HotasButton.TrimReset; return true;
            case FlightAction.Camera: button = HotasButton.Camera; return true;
            case FlightAction.Extinguish: button = HotasButton.Extinguish; return true;
            case FlightAction.Feather: button = HotasButton.Feather; return true;
            case FlightAction.Release: button = HotasButton.Release; return true;
            case FlightAction.Jettison: button = HotasButton.Jettison; return true;
            case FlightAction.Reset: button = HotasButton.Reset; return true;
            case FlightAction.CockpitFovWide: button = HotasButton.CockpitFovWide; return true;
            case FlightAction.CockpitFovNormal: button = HotasButton.CockpitFovNormal; return true;
            case FlightAction.CockpitFovZoom: button = HotasButton.CockpitFovZoom; return true;
            case FlightAction.LookLeft: button = HotasButton.CameraLeft; return true;
            case FlightAction.LookRight: button = HotasButton.CameraRight; return true;
            case FlightAction.LookUp: button = HotasButton.CameraUp; return true;
            case FlightAction.LookDown: button = HotasButton.CameraDown; return true;
            case FlightAction.LookCenter: button = HotasButton.CameraCenter; return true;
            case FlightAction.HeadTrackToggle: button = HotasButton.HeadTrackToggle; return true;
            case FlightAction.BombBayToggle: button = HotasButton.BombBayToggle; return true;
            case FlightAction.BombAutopilotToggle: button = HotasButton.BombAutopilotToggle; return true;
            case FlightAction.BombAutoReleaseToggle: button = HotasButton.BombAutoReleaseToggle; return true;
            case FlightAction.BombsightStation: button = HotasButton.BombsightStation; return true;
            case FlightAction.BombsightView: button = HotasButton.BombsightView; return true;
            case FlightAction.DiveBrakeToggle: button = HotasButton.DiveBrakeToggle; return true;
            case FlightAction.ReleaseModeCycle: button = HotasButton.ReleaseModeCycle; return true;
            case FlightAction.StationGroupCycle: button = HotasButton.StationGroupCycle; return true;
            case FlightAction.FuzeModeCycle: button = HotasButton.FuzeModeCycle; return true;
            case FlightAction.TrainIntervalDown: button = HotasButton.TrainIntervalDown; return true;
            case FlightAction.TrainIntervalUp: button = HotasButton.TrainIntervalUp; return true;
            case FlightAction.BombsightCourseLeft: button = HotasButton.BombsightCourseLeft; return true;
            case FlightAction.BombsightCourseRight: button = HotasButton.BombsightCourseRight; return true;
            case FlightAction.BombsightRateDown: button = HotasButton.BombsightRateDown; return true;
            case FlightAction.BombsightRateUp: button = HotasButton.BombsightRateUp; return true;
            case FlightAction.AutopilotToggle: button = HotasButton.AutopilotToggle; return true;
            case FlightAction.RudderAssistToggle: button = HotasButton.RudderAssistToggle; return true;
            case FlightAction.GunnerStation: button = HotasButton.GunnerStation; return true;
            case FlightAction.GunnerNextMount: button = HotasButton.GunnerNextMount; return true;
            case FlightAction.CrewStationSchematic: button = HotasButton.CrewStationSchematic; return true;
            case FlightAction.CrewControlMode: button = HotasButton.CrewControlMode; return true;
            case FlightAction.GunnerPrevMount: button = HotasButton.GunnerPrevMount; return true;
            case FlightAction.GunnerReload: button = HotasButton.GunnerReload; return true;
            case FlightAction.GunnerRoeCycle: button = HotasButton.GunnerRoeCycle; return true;
            case FlightAction.GunnerRangeCycle: button = HotasButton.GunnerRangeCycle; return true;
            case FlightAction.RadioRequestVector: button = HotasButton.RadioRequestVector; return true;
            default:
                button = default;
                return false;
        }
    }

    public static void ResetAll()
    {
        _summary = null;
        Axes.Clear();
        Buttons.Clear();
        Values.Clear();
        PressedStates.Clear();
        PreviousStates.Clear();
        JustPressedStates.Clear();

        foreach (HotasAxis action in Enum.GetValues<HotasAxis>())
        {
            Axes[action] = new HotasAxisBinding { Unipolar = IsUnipolar(action) };
            Values[action] = 0.0;
        }

        foreach (HotasButton action in Enum.GetValues<HotasButton>())
        {
            Buttons[action] = new HotasButtonBinding();
            PressedStates[action] = false;
            PreviousStates[action] = false;
            JustPressedStates[action] = false;
        }
    }

    public static void Load(ConfigFile config)
    {
        ResetAll();
        foreach (HotasAxis action in Enum.GetValues<HotasAxis>())
        {
            string section = $"hotas_axis_{action}";
            if (!(bool)config.GetValue(section, "bound", false))
            {
                continue;
            }

            HotasAxisBinding binding = Axes[action];
            binding.Bound = true;
            binding.DeviceGuid = (string)config.GetValue(section, "guid", "");
            binding.DeviceName = RepairUtf8Mojibake((string)config.GetValue(section, "name", ""));
            binding.DeviceIndex = (int)config.GetValue(section, "device", -1);
            binding.AxisIndex = (int)config.GetValue(section, "axis", 0);
            binding.Invert = (bool)config.GetValue(section, "invert", false);
            binding.Min = (double)config.GetValue(section, "min", -1.0);
            binding.Max = (double)config.GetValue(section, "max", 1.0);
            binding.Unipolar = (bool)config.GetValue(
                section, "unipolar", IsUnipolar(action));
        }

        foreach (HotasButton action in Enum.GetValues<HotasButton>())
        {
            string section = $"hotas_button_{action}";
            if (!(bool)config.GetValue(section, "bound", false))
            {
                continue;
            }

            HotasButtonBinding binding = Buttons[action];
            binding.Bound = true;
            binding.DeviceGuid = (string)config.GetValue(section, "guid", "");
            binding.DeviceName = RepairUtf8Mojibake((string)config.GetValue(section, "name", ""));
            binding.DeviceIndex = (int)config.GetValue(section, "device", -1);
            binding.ButtonIndex = (int)config.GetValue(section, "button", 0);
            binding.AxisIndex = (int)config.GetValue(section, "axis", -1);
            binding.AxisDirection = (int)config.GetValue(section, "axis_dir", 0);
        }
    }

    public static void Save(ConfigFile config)
    {
        foreach ((HotasAxis action, HotasAxisBinding binding) in Axes)
        {
            string section = $"hotas_axis_{action}";
            config.SetValue(section, "bound", binding.Bound);
            if (!binding.Bound)
            {
                continue;
            }

            config.SetValue(section, "guid", binding.DeviceGuid);
            config.SetValue(section, "name", binding.DeviceName);
            config.SetValue(section, "device", binding.DeviceIndex);
            config.SetValue(section, "axis", binding.AxisIndex);
            config.SetValue(section, "invert", binding.Invert);
            config.SetValue(section, "min", binding.Min);
            config.SetValue(section, "max", binding.Max);
            config.SetValue(section, "unipolar", binding.Unipolar);
        }

        foreach ((HotasButton action, HotasButtonBinding binding) in Buttons)
        {
            string section = $"hotas_button_{action}";
            config.SetValue(section, "bound", binding.Bound);
            if (!binding.Bound)
            {
                continue;
            }

            config.SetValue(section, "guid", binding.DeviceGuid);
            config.SetValue(section, "name", binding.DeviceName);
            config.SetValue(section, "device", binding.DeviceIndex);
            config.SetValue(section, "button", binding.ButtonIndex);
            config.SetValue(section, "axis", binding.AxisIndex);
            config.SetValue(section, "axis_dir", binding.AxisDirection);
        }
    }

    public static void Update()
    {
        if (--_refreshFrames <= 0)
        {
            _refreshFrames = DeviceRefreshFrames;
            RefreshDevices();
        }

        foreach ((HotasAxis action, HotasAxisBinding binding) in Axes)
        {
            if (!binding.Bound)
            {
                Values[action] = 0.0;
                continue;
            }

            int device = Resolve(binding.DeviceGuid, binding.DeviceName, binding.DeviceIndex);
            if (device >= 0)
            {
                binding.DeviceIndex = device;
            }

            Values[action] = device >= 0
                ? AxisMapper.Map(
                    Input.GetJoyAxis(device, (JoyAxis)binding.AxisIndex),
                    binding.Min, binding.Max, binding.Invert, binding.Unipolar,
                    GameSettings.HotasDeadzone)
                : 0.0;
        }

        foreach ((HotasButton action, HotasButtonBinding binding) in Buttons)
        {
            bool pressed = false;
            if (binding.Bound)
            {
                int device = Resolve(binding.DeviceGuid, binding.DeviceName, binding.DeviceIndex);
                if (device >= 0)
                {
                    binding.DeviceIndex = device;
                    pressed = binding.IsAxisDigital
                        ? AxisDigitalTriggerModel.IsPressed(
                            Input.GetJoyAxis(device, (JoyAxis)binding.AxisIndex),
                            binding.AxisDirection,
                            PreviousStates[action])
                        : Input.IsJoyButtonPressed(device, (JoyButton)binding.ButtonIndex);
                }
            }
            else if (_padCount > 0 && TryGetDefaultHatButton(action, out JoyButton dpadButton))
            {
                // Out-of-the-box POV HAT fallback when CameraLeft/Right/Up/Down are unbound,
                // skipping any (device, dpad) explicitly claimed by another HotasButton.
                for (int i = 0; i < _padCount; i++)
                {
                    int device = _padIndices[i];
                    if (Input.IsJoyKnown(device)
                        && !IsDpadButtonBound(device, dpadButton)
                        && Input.IsJoyButtonPressed(device, dpadButton))
                    {
                        pressed = true;
                        break;
                    }
                }
            }

            JustPressedStates[action] = pressed && !PreviousStates[action];
            PreviousStates[action] = pressed;
            PressedStates[action] = pressed;
        }
    }

    public static double GetAxis(HotasAxis action) =>
        Values.TryGetValue(action, out double value) ? value : 0.0;

    public static bool HasAxis(HotasAxis action) => Axes[action].Bound;

    public static bool IsAxisAvailable(HotasAxis action) =>
        Axes[action].Bound
        && Resolve(Axes[action].DeviceGuid, Axes[action].DeviceName,
            Axes[action].DeviceIndex) >= 0;

    public static bool Pressed(HotasButton action) =>
        PressedStates.TryGetValue(action, out bool pressed) && pressed;

    public static bool JustPressed(HotasButton action) =>
        JustPressedStates.TryGetValue(action, out bool pressed) && pressed;

    /// <summary>
    /// The device name as Godot reports it, with UTF-8 mojibake repaired. On Linux some
    /// joypad names arrive as UTF-8 bytes decoded as Latin-1 (a VKB stick shows "Â©" for
    /// "©"); if every character fits in a byte and those bytes are valid multi-byte UTF-8,
    /// decode them as UTF-8, otherwise keep the name unchanged.
    /// </summary>
    internal static string JoyName(int device) => RepairUtf8Mojibake(Input.GetJoyName(device));

    internal static string RepairUtf8Mojibake(string name)
    {
        if (string.IsNullOrEmpty(name))
        {
            return name;
        }

        var bytes = new byte[name.Length];
        bool multiByte = false;
        for (int i = 0; i < name.Length; i++)
        {
            char c = name[i];
            if (c > 0xFF)
            {
                return name;
            }

            bytes[i] = (byte)c;
            multiByte |= c >= 0x80;
        }

        if (!multiByte)
        {
            return name;
        }

        try
        {
            return new System.Text.UTF8Encoding(false, throwOnInvalidBytes: true).GetString(bytes);
        }
        catch (System.ArgumentException)
        {
            return name;
        }
    }

    public static bool BindAxis(HotasAxis action, int device, JoyAxis axis)
    {
        _summary = null;
        HotasAxisBinding binding = Axes[action];
        binding.Bound = true;
        binding.DeviceIndex = device;
        binding.DeviceGuid = Input.GetJoyGuid(device);
        binding.DeviceName = JoyName(device);
        binding.AxisIndex = (int)axis;
        binding.Invert = false;
        binding.Min = -1.0;
        binding.Max = 1.0;
        binding.Unipolar = IsUnipolar(action);
        return true;
    }

    public static void BindButton(HotasButton action, int device, JoyButton button)
    {
        _summary = null;
        HotasButtonBinding binding = Buttons[action];
        binding.Bound = true;
        binding.DeviceIndex = device;
        binding.DeviceGuid = Input.GetJoyGuid(device);
        binding.DeviceName = JoyName(device);
        binding.ButtonIndex = (int)button;
        binding.AxisIndex = -1;
        binding.AxisDirection = 0;
    }

    public static void BindButtonAxis(HotasButton action, int device, JoyAxis axis, int direction)
    {
        _summary = null;
        HotasButtonBinding binding = Buttons[action];
        binding.Bound = true;
        binding.DeviceIndex = device;
        binding.DeviceGuid = Input.GetJoyGuid(device);
        binding.DeviceName = JoyName(device);
        binding.ButtonIndex = -1;
        binding.AxisIndex = (int)axis;
        binding.AxisDirection = direction >= 0 ? 1 : -1;
    }

    public static void ClearAxis(HotasAxis action)
    {
        _summary = null;
        HotasAxisBinding binding = Axes[action];
        binding.Bound = false;
        binding.DeviceGuid = "";
        binding.DeviceName = "";
        binding.DeviceIndex = -1;
        Values[action] = 0.0;
    }

    public static void ClearButton(HotasButton action)
    {
        _summary = null;
        HotasButtonBinding binding = Buttons[action];
        binding.Bound = false;
        binding.DeviceGuid = "";
        binding.DeviceName = "";
        binding.DeviceIndex = -1;
        binding.ButtonIndex = -1;
        binding.AxisIndex = -1;
        binding.AxisDirection = 0;
        PressedStates[action] = false;
        PreviousStates[action] = false;
        JustPressedStates[action] = false;
    }

    public static HotasButton? FindButtonConflict(
        HotasButton except, int device, JoyButton button)
    {
        string guid = Input.GetJoyGuid(device);
        string name = JoyName(device);
        int targetIndex = (int)button;
        foreach ((HotasButton action, HotasButtonBinding binding) in Buttons)
        {
            if (action == except || !binding.Bound || binding.IsAxisDigital || binding.ButtonIndex != targetIndex)
            {
                continue;
            }

            if (JoystickButtonBindingModel.IsSameDevice(
                    binding.DeviceGuid, binding.DeviceName, binding.DeviceIndex,
                    guid, name, device))
            {
                return action;
            }
        }

        return null;
    }

    public static HotasButton? FindAxisDigitalConflict(
        HotasButton except, int device, JoyAxis axis, int direction)
    {
        string guid = Input.GetJoyGuid(device);
        string name = JoyName(device);
        int targetAxis = (int)axis;
        int targetDir = direction >= 0 ? 1 : -1;
        foreach ((HotasButton action, HotasButtonBinding binding) in Buttons)
        {
            if (action == except || !binding.Bound || !binding.IsAxisDigital
                || binding.AxisIndex != targetAxis || binding.AxisDirection != targetDir)
            {
                continue;
            }

            if (JoystickButtonBindingModel.IsSameDevice(
                    binding.DeviceGuid, binding.DeviceName, binding.DeviceIndex,
                    guid, name, device))
            {
                return action;
            }
        }

        return null;
    }

    public static void SnapshotAllAxisValues(Dictionary<(int Device, int Axis), double> target)
    {
        target.Clear();
        foreach (int device in Input.GetConnectedJoypads())
        {
            for (int axis = 0; axis < (int)JoyAxis.Max; axis++)
            {
                target[(device, axis)] = Input.GetJoyAxis(device, (JoyAxis)axis);
            }
        }
    }

    public static string AxisBindingLabel(HotasAxis action)
    {
        HotasAxisBinding binding = Axes[action];
        if (!binding.Bound)
        {
            return "Not bound";
        }

        string name = string.IsNullOrEmpty(binding.DeviceName)
            ? LocalizationService.Tr("input.device_fmt", binding.DeviceIndex)
            : binding.DeviceName;
        string suffix = IsAxisAvailable(action) ? "" : $" {LocalizationService.Tr("input.disconnected")}";
        return LocalizationService.Tr("input.axis_fmt", name, binding.AxisIndex + 1) + suffix;
    }

    public static string ButtonBindingLabel(HotasButton action)
    {
        HotasButtonBinding binding = Buttons[action];
        if (!binding.Bound)
        {
            return LocalizationService.Tr("input.not_bound");
        }

        bool connected = Resolve(
            binding.DeviceGuid, binding.DeviceName, binding.DeviceIndex) >= 0;
        return JoystickButtonBindingModel.FormatFullLabel(
            binding.DeviceName, binding.DeviceIndex, binding.ButtonIndex,
            binding.AxisIndex, binding.AxisDirection, connected);
    }

    public static string CompactButtonBindingLabel(HotasButton action)
    {
        HotasButtonBinding binding = Buttons[action];
        if (!binding.Bound)
        {
            return LocalizationService.Tr("input.not_bound");
        }

        int resolved = Resolve(
            binding.DeviceGuid, binding.DeviceName, binding.DeviceIndex);
        bool connected = resolved >= 0;
        int displayIndex = resolved >= 0 ? resolved : binding.DeviceIndex;
        return JoystickButtonBindingModel.FormatCompactLabel(
            binding.DeviceName, displayIndex, binding.ButtonIndex,
            binding.AxisIndex, binding.AxisDirection,
            connected, multiDevice: _padCount > 1);
    }

    public static bool ReadRawAxis(HotasAxis action, out double raw)
    {
        raw = 0.0;
        HotasAxisBinding binding = Axes[action];
        if (!binding.Bound)
        {
            return false;
        }

        int device = Resolve(binding.DeviceGuid, binding.DeviceName, binding.DeviceIndex);
        if (device < 0)
        {
            return false;
        }

        raw = Input.GetJoyAxis(device, (JoyAxis)binding.AxisIndex);
        return true;
    }

    public static IReadOnlyList<HotasDevice> Devices()
    {
        RefreshDevices();
        var devices = new List<HotasDevice>();
        foreach (int device in Input.GetConnectedJoypads())
        {
            devices.Add(new HotasDevice(
                device, JoyName(device), Input.GetJoyGuid(device)));
        }

        return devices;
    }

    public static string Summary()
    {
        if (_summary is not null)
        {
            return _summary;
        }

        var names = new List<string>();
        foreach (HotasAxisBinding binding in Axes.Values)
        {
            if (binding.Bound && !string.IsNullOrEmpty(binding.DeviceName)
                && !names.Contains(binding.DeviceName))
            {
                names.Add(binding.DeviceName);
            }
        }

        foreach (HotasButtonBinding binding in Buttons.Values)
        {
            if (binding.Bound && !string.IsNullOrEmpty(binding.DeviceName)
                && !names.Contains(binding.DeviceName))
            {
                names.Add(binding.DeviceName);
            }
        }

        _summary = names.Count == 0 ? "keyboard" : string.Join(", ", names);
        return _summary;
    }

    private static void RefreshDevices()
    {
        Godot.Collections.Array<int> pads = Input.GetConnectedJoypads();
        if (pads.Count > _padIndices.Length)
        {
            int capacity = Math.Max(4, pads.Count);
            _padIndices = new int[capacity];
            _padGuids = new string[capacity];
            _padNames = new string[capacity];
        }

        int i = 0;
        foreach (int device in pads)
        {
            _padIndices[i] = device;
            _padGuids[i] = Input.GetJoyGuid(device);
            _padNames[i] = JoyName(device);
            i++;
        }

        _padCount = i;
    }

    private static int Resolve(string guid, string name, int index)
    {
        if (!string.IsNullOrEmpty(guid))
        {
            for (int i = 0; i < _padCount; i++)
            {
                if (_padGuids[i] == guid)
                {
                    return _padIndices[i];
                }
            }
        }

        if (!string.IsNullOrEmpty(name))
        {
            for (int i = 0; i < _padCount; i++)
            {
                if (_padNames[i] == name)
                {
                    return _padIndices[i];
                }
            }
        }

        for (int i = 0; i < _padCount; i++)
        {
            if (_padIndices[i] == index)
            {
                return index;
            }
        }

        return -1;
    }

    private static bool TryGetDefaultHatButton(HotasButton action, out JoyButton dpadButton)
    {
        switch (action)
        {
            case HotasButton.CameraLeft:
                dpadButton = JoyButton.DpadLeft;
                return true;
            case HotasButton.CameraRight:
                dpadButton = JoyButton.DpadRight;
                return true;
            case HotasButton.CameraUp:
                dpadButton = JoyButton.DpadUp;
                return true;
            case HotasButton.CameraDown:
                dpadButton = JoyButton.DpadDown;
                return true;
            default:
                dpadButton = default;
                return false;
        }
    }

    private static bool IsDpadButtonBound(int device, JoyButton dpadButton)
    {
        int targetIndex = (int)dpadButton;
        foreach (HotasButtonBinding other in Buttons.Values)
        {
            if (!other.Bound || other.IsAxisDigital || other.ButtonIndex != targetIndex)
            {
                continue;
            }

            if (Resolve(other.DeviceGuid, other.DeviceName, other.DeviceIndex) == device)
            {
                return true;
            }
        }

        return false;
    }
}
