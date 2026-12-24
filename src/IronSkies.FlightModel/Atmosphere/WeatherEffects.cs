namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// What the weather does to aircraft besides average wind (spec 0087). The server decides and sends it with
/// the weather; a replay keeps the value of its recording.
/// </summary>
[Flags]
public enum WeatherEffects : byte
{
    /// <summary>As in recordings from before spec 0087.</summary>
    None = 0,

    /// <summary>Vertical and rough air of clouds, and the grip of wet or snowy ground.</summary>
    LocalAir = 1,

    /// <summary>Ice on the airframe.</summary>
    Icing = 2,

    All = LocalAir | Icing,
}
