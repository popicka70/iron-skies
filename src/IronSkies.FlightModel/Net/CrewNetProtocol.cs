using System.Buffers.Binary;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Net;

/// <summary>
/// Compact body-frame wire snapshot of a player's gunner/crew-station controls sent to the
/// authoritative multiplayer server (ADR-0046 Pillar 7 / Spec 0095).
/// </summary>
public readonly record struct GunnerInputFrame(
    uint Sequence,
    byte StationIdx,
    double AzimuthDeg,
    double ElevationDeg,
    bool Trigger,
    bool Reload,
    GunnerRoe Roe,
    GunnerRangeBand RangeBand,
    bool Ads);

/// <summary>
/// Standalone zero-allocation wire encoder/decoder for <see cref="TypeInputGunner"/> (41),
/// keeping <c>NetProtocol.cs</c> untouched at its line-size baseline (ADR-0046).
///
/// <para>Wire layout (exact 11 bytes, little-endian):
/// <c>[0]</c> Type (41), <c>[1]</c> StationIdx (<c>0xFF</c> = none/pilot),
/// <c>[2..3]</c> body-frame Azimuth (<c>short</c>, 0.01° units in <c>[-18000, +18000]</c>),
/// <c>[4..5]</c> body-frame Elevation (<c>short</c>, 0.01° units in <c>[-9000, +9000]</c>),
/// <c>[6]</c> packed flags (<c>Trigger | Reload | Ads | Roe | RangeBand</c>),
/// <c>[7..10]</c> <c>uint</c> Sequence.</para>
/// </summary>
public static class CrewNetProtocol
{
    /// <summary>Globally free packet type byte after <see cref="HazardNetProtocol.TypeStrategicCascadeEvent"/> (40).</summary>
    public const byte TypeInputGunner = 41;

    /// <summary>Fixed wire packet size in bytes (&lt;= 12 B).</summary>
    public const int PacketSize = 11;

    /// <summary>Sentinel <see cref="GunnerInputFrame.StationIdx"/> indicating no active manual gunner mount.</summary>
    public const byte NoStation = 0xFF;

    private const short MaxAzimuthCentideg = 18000;
    private const short MaxElevationCentideg = 9000;

    private const byte FlagTrigger = 1 << 0;
    private const byte FlagReload = 1 << 1;
    private const byte FlagAds = 1 << 2;
    private const byte FlagRoeHoldFire = 1 << 3;
    private const int RangeBandShift = 4;
    private const int RangeBandMask = 0x03;

    /// <summary>Quantizes body-frame azimuth (deg) into signed 0.01° units in <c>[-18000, +18000]</c>.</summary>
    public static short QuantizeAzimuthDeg(double azimuthDeg)
    {
        if (!double.IsFinite(azimuthDeg))
        {
            return 0;
        }

        double wrapped = azimuthDeg;
        while (wrapped > 180.0)
        {
            wrapped -= 360.0;
        }

        while (wrapped < -180.0)
        {
            wrapped += 360.0;
        }

        double scaled = wrapped * 100.0;
        double rounded = scaled >= 0.0
            ? DeterministicMath.Floor(scaled + 0.5)
            : -DeterministicMath.Floor(-scaled + 0.5);
        return (short)DeterministicMath.Clamp(rounded, -MaxAzimuthCentideg, MaxAzimuthCentideg);
    }

    /// <summary>Dequantizes signed 0.01° azimuth units into degrees in <c>[-180, +180]</c>.</summary>
    public static double DequantizeAzimuthDeg(short raw) =>
        DeterministicMath.Clamp(raw, -MaxAzimuthCentideg, MaxAzimuthCentideg) * 0.01;

    /// <summary>Quantizes body-frame elevation (deg) into signed 0.01° units in <c>[-9000, +9000]</c>.</summary>
    public static short QuantizeElevationDeg(double elevationDeg)
    {
        if (!double.IsFinite(elevationDeg))
        {
            return 0;
        }

        double clamped = DeterministicMath.Clamp(elevationDeg, -90.0, 90.0);
        double scaled = clamped * 100.0;
        double rounded = scaled >= 0.0
            ? DeterministicMath.Floor(scaled + 0.5)
            : -DeterministicMath.Floor(-scaled + 0.5);
        return (short)DeterministicMath.Clamp(rounded, -MaxElevationCentideg, MaxElevationCentideg);
    }

    /// <summary>Dequantizes signed 0.01° elevation units into degrees in <c>[-90, +90]</c>.</summary>
    public static double DequantizeElevationDeg(short raw) =>
        DeterministicMath.Clamp(raw, -MaxElevationCentideg, MaxElevationCentideg) * 0.01;

    /// <summary>Zero-allocation encode into a caller-provided span of at least <see cref="PacketSize"/> bytes.</summary>
    public static int Encode(in GunnerInputFrame frame, Span<byte> destination)
    {
        if (destination.Length < PacketSize)
        {
            throw new ArgumentException($"Destination must be at least {PacketSize} bytes.", nameof(destination));
        }

        destination[0] = TypeInputGunner;
        destination[1] = frame.StationIdx;
        BinaryPrimitives.WriteInt16LittleEndian(destination[2..4], QuantizeAzimuthDeg(frame.AzimuthDeg));
        BinaryPrimitives.WriteInt16LittleEndian(destination[4..6], QuantizeElevationDeg(frame.ElevationDeg));

        byte flags = 0;
        if (frame.Trigger) flags |= FlagTrigger;
        if (frame.Reload) flags |= FlagReload;
        if (frame.Ads) flags |= FlagAds;
        if (frame.Roe == GunnerRoe.HoldFire) flags |= FlagRoeHoldFire;
        int band = (int)frame.RangeBand & RangeBandMask;
        if (band > (int)GunnerRangeBand.Long)
        {
            band = (int)GunnerRangeBand.Normal;
        }

        flags |= (byte)(band << RangeBandShift);
        destination[6] = flags;
        BinaryPrimitives.WriteUInt32LittleEndian(destination[7..11], frame.Sequence);
        return PacketSize;
    }

    /// <summary>Allocating convenience wrapper matching <see cref="BombingNetProtocol"/> helper style.</summary>
    public static byte[] EncodeToArray(in GunnerInputFrame frame)
    {
        byte[] buffer = new byte[PacketSize];
        Encode(in frame, buffer);
        return buffer;
    }

    /// <summary>Zero-allocation decode validating message type, length, angle bounds, and enum ranges.</summary>
    public static bool TryDecode(ReadOnlySpan<byte> source, out GunnerInputFrame frame)
    {
        frame = default;
        if (source.Length != PacketSize || source[0] != TypeInputGunner)
        {
            return false;
        }

        byte stationIdx = source[1];
        short azRaw = BinaryPrimitives.ReadInt16LittleEndian(source[2..4]);
        short elRaw = BinaryPrimitives.ReadInt16LittleEndian(source[4..6]);
        if (azRaw < -MaxAzimuthCentideg || azRaw > MaxAzimuthCentideg
            || elRaw < -MaxElevationCentideg || elRaw > MaxElevationCentideg)
        {
            return false;
        }

        byte flags = source[6];
        int rangeBandRaw = (flags >> RangeBandShift) & RangeBandMask;
        if (rangeBandRaw > (int)GunnerRangeBand.Long)
        {
            return false;
        }

        uint sequence = BinaryPrimitives.ReadUInt32LittleEndian(source[7..11]);
        frame = new GunnerInputFrame(
            Sequence: sequence,
            StationIdx: stationIdx,
            AzimuthDeg: azRaw * 0.01,
            ElevationDeg: elRaw * 0.01,
            Trigger: (flags & FlagTrigger) != 0,
            Reload: (flags & FlagReload) != 0,
            Roe: (flags & FlagRoeHoldFire) != 0 ? GunnerRoe.HoldFire : GunnerRoe.FireAtWill,
            RangeBand: (GunnerRangeBand)rangeBandRaw,
            Ads: (flags & FlagAds) != 0);
        return true;
    }
}
