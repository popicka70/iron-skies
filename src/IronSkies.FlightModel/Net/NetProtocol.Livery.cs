using System;
using System.Text;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.FlightModel.Net;

public static partial class NetProtocol
{
    /// <summary>
    /// Client → server and server → clients reliable player livery selection
    /// (ADR-0073 / Spec 0178). Additive type 59 leaves all existing types 1..58 byte-identical.
    /// Wire layout: <c>[TypePlayerLivery (1 B), PlayerId (1 B), Length (1 B), UTF-8 spec]</c>.
    /// </summary>
    public const byte TypePlayerLivery = 59;
    public const int MaxLiverySpecUtf8Bytes = 128;

    public static byte[] EncodePlayerLivery(byte playerId, AircraftLiverySelection selection)
    {
        string spec = selection.ToConfigString();
        byte[] utf8 = Encoding.UTF8.GetBytes(spec);
        if (utf8.Length == 0 || utf8.Length > MaxLiverySpecUtf8Bytes)
        {
            throw new ArgumentException(
                $"Livery spec must be 1..{MaxLiverySpecUtf8Bytes} UTF-8 bytes.", nameof(selection));
        }

        byte[] data = new byte[3 + utf8.Length];
        data[0] = TypePlayerLivery;
        data[1] = playerId;
        data[2] = (byte)utf8.Length;
        utf8.CopyTo(data, 3);
        return data;
    }

    public static bool TryDecodePlayerLivery(
        byte[] data,
        out byte playerId,
        out AircraftLiverySelection selection)
    {
        playerId = 0;
        selection = AircraftLiverySelection.Empty;
        if (data.Length < 4 || data[0] != TypePlayerLivery)
        {
            return false;
        }

        playerId = data[1];
        int len = data[2];
        if (len < 1 || len > MaxLiverySpecUtf8Bytes || data.Length != 3 + len)
        {
            return false;
        }

        for (int i = 3; i < data.Length; i++)
        {
            if (data[i] < 0x20 || data[i] == 0x7F)
            {
                return false;
            }
        }

        string raw = Encoding.UTF8.GetString(data, 3, len);
        return AircraftLiverySelection.TryParseConfigString(raw, out selection);
    }
}
