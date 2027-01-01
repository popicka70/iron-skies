using IronSkies.FlightModel.World;

namespace IronSkies.Game;

/// <summary>Carries the online join or single-player launch target from the launcher into gameplay.</summary>
public static class LaunchConfig
{
    public const int DefaultPort = 7777;

    public static string Address { get; set; } = "127.0.0.1";
    public static int Port { get; set; } = DefaultPort;
    public static string Password { get; set; } = "";

    /// <summary>World frame of the server that the launcher joins; null = the <c>--globe</c> flag decides.</summary>
    public static bool? ServerGlobe { get; set; }

    /// <summary>Globe theatre hinted by the probed server (e.g. <c>solomons-1942</c>); null = default.</summary>
    public static string? ServerTheatre { get; set; }
    public static string Mission { get; set; } = "";
    public static string MissionId { get; set; } = "";
    public static string Scenario { get; set; } = SingleMissionScenarioModel.DefaultKey;
    public static string Aircraft { get; set; } = "";
    public static string CurrentAircraft =>
        string.IsNullOrEmpty(Aircraft) ? GameSettings.PlayerAircraft : Aircraft;
    public static string Loadout { get; set; } = "";
    public static string CurrentLoadout =>
        Loadout.Length == 0 ? GameSettings.PlayerLoadout ?? "" : Loadout;
    public static string Weather { get; set; } = "calm";

    /// <summary>
    /// True after the player started a flight from the launcher. Until then the launcher offers the
    /// typical weather of the month and not the calm air that is the default without a launcher.
    /// </summary>
    public static bool WeatherChosen { get; set; }
    public static string Theatre { get; set; } = "";
    public static string CurrentTheatre =>
        string.IsNullOrEmpty(Theatre) ? GameSettings.Theatre : Theatre;
    public static string StartLocation { get; set; } = "";
    public static string CurrentStartLocation =>
        string.IsNullOrEmpty(StartLocation)
            ? GameSettings.StartLocation
            : StartLocation;
    public static bool Globe { get; set; }
    public static bool MapEditor { get; set; }
    public static bool OpenSinglePlayerSetup { get; set; }
    public static bool OpenOnlineSetup { get; set; }
    public static double? TimeOfDayUtcHours { get; set; }
    public static MissionDate? MissionDate { get; set; }
    public static int? Bandits { get; set; }
    public static int? Allies { get; set; }
    public static double? StartAltitudeAglMeters { get; set; }

    public static void Reset()
    {
        Address = "127.0.0.1";
        Port = DefaultPort;
        Password = "";
        ServerGlobe = null;
        ServerTheatre = null;
        Mission = "";
        MissionId = "";
        Scenario = SingleMissionScenarioModel.DefaultKey;
        Aircraft = GameSettings.PlayerAircraft;
        Loadout = GameSettings.PlayerLoadout ?? "";
        Weather = "calm";
        WeatherChosen = false;
        Theatre = GameSettings.Theatre;
        StartLocation = GameSettings.StartLocation;
        Globe = false;
        MapEditor = false;
        OpenSinglePlayerSetup = false;
        OpenOnlineSetup = false;
        TimeOfDayUtcHours = null;
        MissionDate = null;
        Bandits = null;
        Allies = null;
        StartAltitudeAglMeters = null;
    }
}
