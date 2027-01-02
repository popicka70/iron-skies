using System.Buffers.Binary;
using System.Text;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Net;

public enum NetGlobeEntityKind : byte { Round, Store }

public readonly record struct NetGlobeEntity(
    NetGlobeEntityKind Kind, byte Owner, Vec3 Position, Vec3 Velocity);

/// <summary>Version 1 uses WGS84 ECEF metres and body-to-ECEF quaternions.</summary>
public static class GlobeNetProtocol
{
    public const byte Version = 1;
    public const byte TypeJoin = 15;
    public const byte TypeSnapshot = 16;
    public const byte TypeWelcome = 17;
    public const byte RequiresGlobe = 2;
    public const byte RequiresFlat = 3;
    public const byte WrongVersion = 4;
    public const byte GlobeSolomonsMode = 12;
    public const byte GlobeUniversalMode = 13;
    public const int MaxEntities = 48;
    private const int HeaderSize = 4;
    private const int EntitySize = 14;

    public static byte[] EncodeJoin(byte aircraftType) => [TypeJoin, Version, aircraftType];

    /// <summary>
    /// A globe join with the never-used version 0. Every server since version 1 refuses it before it
    /// checks a password or creates a player, and the reason tells which world frame it runs.
    /// </summary>
    public static byte[] EncodeModeQuery() => [TypeJoin, 0, 0];

    /// <summary>Reads the refusal of <see cref="EncodeModeQuery"/>; false for unrelated reasons.</summary>
    public static bool TryReadServerMode(byte authFailedReason, out bool globe) =>
        TryReadServerMode(authFailedReason, out globe, out _);

    /// <summary>Reads both world frame (flat/globe) and globe theatre hint from a mode-query refusal.</summary>
    public static bool TryReadServerMode(byte authFailedReason, out bool globe, out string theatreId)
    {
        if (authFailedReason == GlobeUniversalMode)
        {
            globe = true;
            theatreId = "earth-globe";
            return true;
        }
        if (authFailedReason == GlobeSolomonsMode)
        {
            globe = true;
            theatreId = "solomons-1942";
            return true;
        }
        if (authFailedReason == WrongVersion)
        {
            globe = true;
            theatreId = "europe-1944";
            return true;
        }
        if (authFailedReason == RequiresFlat)
        {
            globe = false;
            theatreId = string.Empty;
            return true;
        }

        globe = false;
        theatreId = string.Empty;
        return false;
    }

    public static byte[] EncodeWelcome(byte playerId, NetPlayerState state, string loadout)
    {
        byte[] pose = NetProtocol.EncodeWelcome(playerId, state);
        byte[] name = Encoding.UTF8.GetBytes(loadout);
        byte[] data = new byte[3 + pose.Length + name.Length];
        data[0] = TypeWelcome;
        data[1] = Version;
        data[2] = checked((byte)pose.Length);
        pose.CopyTo(data, 3);
        name.CopyTo(data, 3 + pose.Length);
        return data;
    }

    public static bool TryDecodeWelcome(byte[] data, out byte playerId,
        out NetPlayerState state, out string loadout)
    {
        playerId = 0;
        state = new NetPlayerState();
        loadout = "";
        if (data.Length < 3 || data[0] != TypeWelcome || data[1] != Version || data.Length < 3 + data[2]
            || !NetProtocol.TryDecodeWelcome(data.AsSpan(3, data[2]).ToArray(), out playerId, out state))
            return false;
        loadout = Encoding.UTF8.GetString(data.AsSpan(3 + data[2]));
        return true;
    }

    // Half-metre lattice points up to Earth's radius are exact in binary32.
    // Snap before making the baseline so both endpoints see the same position.
    public static Vec3 QuantizePosition(Vec3 p) =>
        new(System.Math.Round(p.X * 2) / 2, System.Math.Round(p.Y * 2) / 2,
            System.Math.Round(p.Z * 2) / 2);

    public static byte[] Encode(NetSnapshot snapshot, NetSnapshot? baseline,
        IReadOnlyList<NetGlobeEntity> entities)
    {
        int count = System.Math.Min(entities.Count, MaxEntities);
        byte[] aircraft = baseline is null
            ? NetProtocol.EncodeSnapshotWithReconciliation(snapshot)
            : NetProtocol.EncodeSnapshotDeltaWithReconciliation(snapshot, baseline);
        byte[] data = new byte[HeaderSize + aircraft.Length + count * EntitySize];
        data[0] = TypeSnapshot;
        data[1] = Version;
        BinaryPrimitives.WriteUInt16LittleEndian(data.AsSpan(2), (ushort)aircraft.Length);
        aircraft.CopyTo(data, HeaderSize);
        for (int i = 0; i < count; i++)
        {
            NetGlobeEntity entity = entities[i];
            Span<byte> row = data.AsSpan(HeaderSize + aircraft.Length + i * EntitySize, EntitySize);
            row[0] = (byte)entity.Kind;
            row[1] = entity.Owner;
            WriteVector(row[2..], entity.Position - snapshot.Anchor, 2);
            WriteVector(row[8..], entity.Velocity, 10);
        }
        return data;
    }

    public static bool TryUnwrap(byte[] data, out byte[] aircraft)
    {
        aircraft = [];
        if (data.Length < HeaderSize || data[0] != TypeSnapshot || data[1] != Version)
            return false;
        int length = BinaryPrimitives.ReadUInt16LittleEndian(data.AsSpan(2));
        int remaining = data.Length - HeaderSize - length;
        if (length == 0 || remaining < 0 || remaining % EntitySize != 0
            || remaining / EntitySize > MaxEntities)
            return false;
        aircraft = data.AsSpan(HeaderSize, length).ToArray();
        return true;
    }

    // Called after TryUnwrap and after the aircraft snapshot establishes its anchor.
    public static NetGlobeEntity[] ReadEntities(byte[] data, int aircraftLength, Vec3 anchor)
    {
        int offset = HeaderSize + aircraftLength;
        var result = new NetGlobeEntity[(data.Length - offset) / EntitySize];
        for (int i = 0; i < result.Length; i++, offset += EntitySize)
        {
            ReadOnlySpan<byte> row = data.AsSpan(offset, EntitySize);
            result[i] = new((NetGlobeEntityKind)row[0], row[1],
                anchor + ReadVector(row[2..], 2), ReadVector(row[8..], 10));
        }
        return result;
    }

    /// <summary>Zero-allocation variant of <see cref="ReadEntities"/> filling a reused list.</summary>
    public static int ReadEntitiesInto(
        byte[] data, int aircraftLength, Vec3 anchor, List<NetGlobeEntity> destination)
    {
        destination.Clear();
        int offset = HeaderSize + aircraftLength;
        int count = (data.Length - offset) / EntitySize;
        for (int i = 0; i < count; i++, offset += EntitySize)
        {
            ReadOnlySpan<byte> row = data.AsSpan(offset, EntitySize);
            destination.Add(new((NetGlobeEntityKind)row[0], row[1],
                anchor + ReadVector(row[2..], 2), ReadVector(row[8..], 10)));
        }
        return count;
    }

    private static void WriteVector(Span<byte> data, Vec3 p, double scale)
    {
        WriteAxis(data, p.X, scale);
        WriteAxis(data[2..], p.Y, scale);
        WriteAxis(data[4..], p.Z, scale);
    }

    private static void WriteAxis(Span<byte> data, double value, double scale) =>
        BinaryPrimitives.WriteInt16LittleEndian(data, (short)System.Math.Clamp(
            System.Math.Round(value * scale), short.MinValue, short.MaxValue));

    private static Vec3 ReadVector(ReadOnlySpan<byte> data, double scale) =>
        new(BinaryPrimitives.ReadInt16LittleEndian(data) / scale,
            BinaryPrimitives.ReadInt16LittleEndian(data[2..]) / scale,
            BinaryPrimitives.ReadInt16LittleEndian(data[4..]) / scale);
}
