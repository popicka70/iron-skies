using System.Buffers.Binary;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Net;

/// <summary>Compact wire snapshot of bombing-system controls sent by clients (Spec 0061).</summary>
public readonly record struct BombingInputFrame(
    uint Sequence,
    bool BayOpen,
    bool DiveBrake,
    bool ApCoupled,
    bool AutoRelease,
    BombFuzeMode FuzeMode,
    ReleaseMode ReleaseMode,
    StationGroupFilter StationGroup,
    ushort TrainIntervalMs = 0,
    short CourseAdjustCentideg = 0,
    ushort ContactAltM = 0,
    BombingAutopilotMode AutopilotMode = BombingAutopilotMode.None);

/// <summary>
/// Standalone wire encoder/decoder for <see cref="TypeInputBombing"/> (30), keeping
/// <c>NetProtocol.cs</c> untouched at its line-size baseline (ADR-0030).
/// Legacy <c>TypeInputBrakes</c> (15) packets continue decoding unchanged.
/// </summary>
public static class BombingNetProtocol
{
    public const byte TypeInputBombing = 30;
    public const int PacketSize = 14;

    private const byte FlagBayOpen = 1 << 0;
    private const byte FlagDiveBrake = 1 << 1;
    private const byte FlagApCoupled = 1 << 2;
    private const byte FlagAutoRelease = 1 << 3;

    private const int FuzeMask = 0x07;
    private const int ReleaseShift = 3;
    private const int ReleaseMask = 0x03;
    private const int GroupShift = 5;
    private const int GroupMask = 0x03;

    /// <summary>Zero-allocation encode into a caller-provided span of at least <see cref="PacketSize"/> bytes.</summary>
    public static int Encode(in BombingInputFrame frame, Span<byte> destination)
    {
        if (destination.Length < PacketSize)
        {
            throw new ArgumentException($"Destination must be at least {PacketSize} bytes.", nameof(destination));
        }

        destination[0] = TypeInputBombing;
        BinaryPrimitives.WriteUInt32LittleEndian(destination[1..5], frame.Sequence);

        byte flags = 0;
        if (frame.BayOpen) flags |= FlagBayOpen;
        if (frame.DiveBrake) flags |= FlagDiveBrake;
        if (frame.ApCoupled) flags |= FlagApCoupled;
        if (frame.AutoRelease) flags |= FlagAutoRelease;
        destination[5] = flags;

        int fuze = (int)frame.FuzeMode & FuzeMask;
        int release = ((int)frame.ReleaseMode & ReleaseMask) << ReleaseShift;
        int group = ((int)frame.StationGroup & GroupMask) << GroupShift;
        destination[6] = (byte)(fuze | release | group);

        ushort trainMs = frame.TrainIntervalMs == 0
            ? (ushort)0
            : (ushort)DeterministicMath.Clamp(frame.TrainIntervalMs, 100.0, 2500.0);
        BinaryPrimitives.WriteUInt16LittleEndian(destination[7..9], trainMs);

        short course = (short)DeterministicMath.Clamp(frame.CourseAdjustCentideg, -18000.0, 18000.0);
        BinaryPrimitives.WriteInt16LittleEndian(destination[9..11], course);

        BinaryPrimitives.WriteUInt16LittleEndian(destination[11..13], frame.ContactAltM);
        destination[13] = (byte)frame.AutopilotMode;
        return PacketSize;
    }

    /// <summary>Allocating convenience wrapper matching <see cref="GlobeNetProtocol"/> helper style.</summary>
    public static byte[] EncodeToArray(in BombingInputFrame frame)
    {
        byte[] buffer = new byte[PacketSize];
        Encode(in frame, buffer);
        return buffer;
    }

    /// <summary>Zero-allocation decode validating message type, length, and enum ranges.</summary>
    public static bool TryDecode(ReadOnlySpan<byte> source, out BombingInputFrame frame)
    {
        frame = default;
        if (source.Length != PacketSize || source[0] != TypeInputBombing)
        {
            return false;
        }

        uint sequence = BinaryPrimitives.ReadUInt32LittleEndian(source[1..5]);
        byte flags = source[5];
        byte packed = source[6];
        int fuzeRaw = packed & FuzeMask;
        int releaseRaw = (packed >> ReleaseShift) & ReleaseMask;
        int groupRaw = (packed >> GroupShift) & GroupMask;
        byte apRaw = source[13];

        if (fuzeRaw > (int)BombFuzeMode.Skip
            || releaseRaw > (int)ReleaseMode.Train
            || groupRaw > (int)StationGroupFilter.ExternalRacks
            || apRaw > (int)BombingAutopilotMode.VirtualPilotPdi)
        {
            return false;
        }

        ushort trainMs = BinaryPrimitives.ReadUInt16LittleEndian(source[7..9]);
        if (trainMs != 0)
        {
            trainMs = (ushort)DeterministicMath.Clamp(trainMs, 100.0, 2500.0);
        }

        short course = (short)DeterministicMath.Clamp(
            BinaryPrimitives.ReadInt16LittleEndian(source[9..11]), -18000.0, 18000.0);
        ushort contactAltM = BinaryPrimitives.ReadUInt16LittleEndian(source[11..13]);

        frame = new BombingInputFrame(
            Sequence: sequence,
            BayOpen: (flags & FlagBayOpen) != 0,
            DiveBrake: (flags & FlagDiveBrake) != 0,
            ApCoupled: (flags & FlagApCoupled) != 0,
            AutoRelease: (flags & FlagAutoRelease) != 0,
            FuzeMode: (BombFuzeMode)fuzeRaw,
            ReleaseMode: (ReleaseMode)releaseRaw,
            StationGroup: (StationGroupFilter)groupRaw,
            TrainIntervalMs: trainMs,
            CourseAdjustCentideg: course,
            ContactAltM: contactAltM,
            AutopilotMode: (BombingAutopilotMode)apRaw);
        return true;
    }
}
