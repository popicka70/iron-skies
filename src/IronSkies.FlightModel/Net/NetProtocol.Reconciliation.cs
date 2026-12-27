using System;
using System.Buffers.Binary;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Net;

public sealed partial class NetSnapshot
{
    /// <summary>
    /// Last client input sequence processed by the server for <see cref="SelfId"/> when this
    /// snapshot was produced (<c>0</c> when decoded from a legacy server without reconciliation trailer).
    /// </summary>
    public uint AckInputSequence;

    /// <summary>
    /// True when the snapshot carries the additive ADR-0066 Pillar 2 sub-centimetre self-pose
    /// residual and high-resolution local angular velocity trailer.
    /// </summary>
    public bool HasHighPrecisionSelfPose;

    /// <summary>
    /// Full-precision authoritative position for <see cref="SelfId"/> (<c>0.5 mm</c> wire precision
    /// across <c>±16.38 m</c> relative to the quantized base position; equals quantized position when legacy).
    /// </summary>
    public Vec3 SelfExactPosition;

    /// <summary>
    /// High-resolution authoritative angular velocity (rad/s) for <see cref="SelfId"/>
    /// (<c>0.001 rad/s</c> wire precision across <c>±0.127 rad/s</c> relative to the base rate).
    /// </summary>
    public Vec3 SelfExactAngularVelocity;

    /// <summary>
    /// Exact wire-quantized self pose transmitted in this snapshot's base payload, cached by the
    /// encoder so subsequent delta snapshots with <c>MaskPosition == 0</c> or
    /// <c>MaskSelfAngular == 0</c> compute residuals against the exact baseline the client holds.
    /// </summary>
    internal bool HasWireSelfPose;
    internal Vec3 SelfWirePosition;
    internal Vec3 SelfWireAngularVelocity;
}

public static partial class NetProtocol
{
    /// <summary>
    /// Fixed 15-byte additive trailer appended to snapshots/deltas for the recipient's own aircraft
    /// only (&lt;= 16 B/snapshot, &lt;= 0.48 KB/s at 30 Hz; ADR-0066 Pillar 2):
    /// <c>[0xA6][0x01][uint32 AckInputSequence][3 x int16 pos residual @ 0.5 mm][3 x sbyte angVel residual @ 0.001 rad/s]</c>.
    /// Legacy decoders stop at the end of the player array and remain 100% compatible.
    /// </summary>
    public const int SelfReconcileTrailerSize = 15;
    private const byte SelfReconcileTag0 = 0xA6;
    private const byte SelfReconcileTag1 = 0x01;
    private const double SelfPositionResidualScale = 2000.0; // 0.5 mm resolution, +/-16.38 m range
    private const double SelfAngularResidualScale = 1000.0;  // 0.001 rad/s resolution, +/-0.127 rad/s range

    [ThreadStatic]
    private static NetPlayerState?[]? _deltaBaselineByPlayerId;

    private static NetPlayerState?[] RentDeltaBaselineLookup(NetSnapshot baseline)
    {
        NetPlayerState?[] table = _deltaBaselineByPlayerId ??= new NetPlayerState?[256];
        Array.Clear(table);
        for (int i = 0; i < baseline.Players.Length; i++)
        {
            NetPlayerState p = baseline.Players[i];
            table[p.PlayerId] = p;
        }
        return table;
    }

    /// <summary>
    /// Encodes a full snapshot with the optional 15-byte self-reconciliation trailer when
    /// <see cref="NetSnapshot.AckInputSequence"/> or <see cref="NetSnapshot.HasHighPrecisionSelfPose"/>
    /// is populated; otherwise returns the byte-identical legacy <see cref="EncodeSnapshot"/> layout.
    /// </summary>
    public static byte[] EncodeSnapshotWithReconciliation(NetSnapshot snapshot)
    {
        byte[] basePacket = EncodeSnapshot(snapshot);
        bool foundSelf = TryComputeKeyframeSelfWirePose(snapshot, out Vec3 wireSelfPos, out Vec3 wireSelfAng);
        snapshot.HasWireSelfPose = foundSelf;
        snapshot.SelfWirePosition = wireSelfPos;
        snapshot.SelfWireAngularVelocity = wireSelfAng;
        if (snapshot.AckInputSequence == 0 && !snapshot.HasHighPrecisionSelfPose)
        {
            return basePacket;
        }

        return AppendSelfReconcileTrailer(basePacket, snapshot, foundSelf, wireSelfPos, wireSelfAng);
    }

    /// <summary>
    /// Encodes a delta snapshot with the optional 15-byte self-reconciliation trailer when
    /// <see cref="NetSnapshot.AckInputSequence"/> or <see cref="NetSnapshot.HasHighPrecisionSelfPose"/>
    /// is populated, using a thread-local direct player-ID lookup table (zero Dictionary allocation).
    /// </summary>
    public static byte[] EncodeSnapshotDeltaWithReconciliation(NetSnapshot current, NetSnapshot baseline)
    {
        byte[] basePacket = EncodeSnapshotDeltaFast(current, baseline, out bool foundSelf, out Vec3 wireSelfPos, out Vec3 wireSelfAng);
        current.HasWireSelfPose = foundSelf;
        current.SelfWirePosition = wireSelfPos;
        current.SelfWireAngularVelocity = wireSelfAng;
        if (current.AckInputSequence == 0 && !current.HasHighPrecisionSelfPose)
        {
            return basePacket;
        }

        return AppendSelfReconcileTrailer(basePacket, current, foundSelf, wireSelfPos, wireSelfAng);
    }

    /// <summary>
    /// Decodes a full snapshot and, when present, its additive 15-byte ADR-0066 self-reconciliation
    /// trailer. Legacy packets without the trailer decode cleanly with <c>AckInputSequence == 0</c>
    /// and <c>HasHighPrecisionSelfPose == false</c>.
    /// </summary>
    public static bool TryDecodeSnapshotWithReconciliation(byte[] data, out NetSnapshot snapshot)
    {
        if (!TryDecodeSnapshot(data, out snapshot))
        {
            return false;
        }

        if (!TryMeasureSnapshotBodyLength(data, out int bodyLen))
        {
            return false;
        }

        return TryApplySelfReconcileTrailer(data, bodyLen, snapshot);
    }

    /// <summary>
    /// Decodes a delta snapshot and, when present, its additive 15-byte ADR-0066 self-reconciliation
    /// trailer. Keeps <c>snapshot.Players[self].Position</c> at its exact wire-quantized value so
    /// subsequent delta baselines stay synchronized with the server.
    /// </summary>
    public static bool TryDecodeSnapshotDeltaWithReconciliation(
        byte[] data, NetSnapshot baseline, out NetSnapshot current)
    {
        if (!TryDecodeSnapshotDelta(data, baseline, out current))
        {
            return false;
        }

        if (!TryMeasureSnapshotDeltaBodyLength(data, baseline, out int bodyLen))
        {
            return false;
        }

        return TryApplySelfReconcileTrailer(data, bodyLen, current);
    }

    private static byte[] EncodeSnapshotDeltaFast(
        NetSnapshot current,
        NetSnapshot baseline,
        out bool foundSelf,
        out Vec3 wireSelfPos,
        out Vec3 wireSelfAng)
    {
        if (current.Players.Length > 255)
        {
            throw new ArgumentException("At most 255 players per snapshot.");
        }

        NetPlayerState?[] previous = RentDeltaBaselineLookup(baseline);
        bool multi = HasMultiEngine(current);
        int extra = 0;
        if (multi)
        {
            for (int i = 0; i < current.Players.Length; i++)
            {
                int size = EngineBlockSize(current.Players[i]);
                if (size > extra) extra = size;
            }
        }

        byte[] data = new byte[DeltaHeader + current.Players.Length * (DeltaPlayerMaxSize + extra)];
        Span<byte> span = data;
        span[0] = multi ? TypeSnapshotDeltaMulti : TypeSnapshotDelta;
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(1), current.Tick);
        span[5] = current.SelfId;
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(6), baseline.Tick);
        span[10] = (byte)current.Players.Length;
        float anchorX = (float)current.Anchor.X;
        float anchorY = (float)current.Anchor.Y;
        float anchorZ = (float)current.Anchor.Z;
        WriteFloat(span, 11, anchorX);
        WriteFloat(span, 15, anchorY);
        WriteFloat(span, 19, anchorZ);

        foundSelf = false;
        wireSelfPos = Vec3.Zero;
        wireSelfAng = Vec3.Zero;

        int offset = DeltaHeader;
        for (int i = 0; i < current.Players.Length; i++)
        {
            NetPlayerState player = current.Players[i];
            NetPlayerState? old = previous[player.PlayerId];
            byte mask = 0;
            if (old is not null)
            {
                if (System.Math.Abs(old.Health - player.Health) > 0.5) mask |= MaskHealth;
                if (!Near(old.Position, player.Position, 0.25)) mask |= MaskPosition;
                if (!Near(old.Orientation, player.Orientation, 1e-4)) mask |= MaskOrientation;
                if (System.Math.Abs(old.Rpm - player.Rpm) > 0.5) mask |= MaskRpm;
                if (System.Math.Abs(old.Flap - player.Flap) > 1.0 / 512.0) mask |= MaskFlap;
                if (System.Math.Abs(old.Gear - player.Gear) > 1.0 / 512.0) mask |= MaskGear;
                if (player.PlayerId == current.SelfId)
                {
                    if (!Near(old.Velocity, player.Velocity, 0.03)) mask |= MaskSelfVelocity;
                    if (!Near(old.AngularVelocity, player.AngularVelocity, 0.03)) mask |= MaskSelfAngular;
                }
            }
            else
            {
                mask = MaskHealth | MaskPosition | MaskOrientation | MaskRpm | MaskFlap | MaskGear;
                if (player.PlayerId == current.SelfId)
                {
                    mask |= MaskSelfVelocity | MaskSelfAngular;
                }
            }

            span[offset++] = PackPlayerIdWithFiring(player.PlayerId, player.WeaponsFiring);
            span[offset++] = mask;
            if (old is null)
            {
                span[offset++] = player.AircraftType;
            }

            span[offset++] = player.EngineDamage;
            span[offset++] = player.ControlDamage;
            span[offset++] = player.FuelDamage;
            span[offset++] = player.Fire;
            if ((mask & MaskHealth) != 0) WriteUShort(span, ref offset, player.Health);
            if ((mask & MaskPosition) != 0)
            {
                WriteShort(span, ref offset, player.Position.X - current.Anchor.X, PositionScale);
                WriteShort(span, ref offset, player.Position.Y - current.Anchor.Y, PositionScale);
                WriteShort(span, ref offset, player.Position.Z - current.Anchor.Z, PositionScale);
            }

            if ((mask & MaskOrientation) != 0) WriteQuat(span, ref offset, player.Orientation);
            if ((mask & MaskRpm) != 0) WriteUShort(span, ref offset, player.Rpm);
            if ((mask & MaskFlap) != 0) span[offset++] = ToByte(player.Flap);
            if ((mask & MaskGear) != 0) span[offset++] = ToByte(player.Gear);
            if ((mask & MaskSelfVelocity) != 0)
            {
                WriteShort(span, ref offset, player.Velocity.X, VelocityScale);
                WriteShort(span, ref offset, player.Velocity.Y, VelocityScale);
                WriteShort(span, ref offset, player.Velocity.Z, VelocityScale);
            }

            if ((mask & MaskSelfAngular) != 0)
            {
                WriteSByte(span, ref offset, player.AngularVelocity.X, RateScale);
                WriteSByte(span, ref offset, player.AngularVelocity.Y, RateScale);
                WriteSByte(span, ref offset, player.AngularVelocity.Z, RateScale);
            }

            if (multi)
            {
                WriteEngineBlock(span, ref offset, player);
            }

            if (player.PlayerId == current.SelfId)
            {
                foundSelf = true;
                if ((mask & MaskPosition) != 0)
                {
                    wireSelfPos = new Vec3(
                        anchorX + QuantizeShort(player.Position.X - current.Anchor.X, PositionScale) / PositionScale,
                        anchorY + QuantizeShort(player.Position.Y - current.Anchor.Y, PositionScale) / PositionScale,
                        anchorZ + QuantizeShort(player.Position.Z - current.Anchor.Z, PositionScale) / PositionScale);
                }
                else if (baseline.HasWireSelfPose)
                {
                    wireSelfPos = baseline.SelfWirePosition;
                }
                else if (old is not null)
                {
                    float baseAx = (float)baseline.Anchor.X;
                    float baseAy = (float)baseline.Anchor.Y;
                    float baseAz = (float)baseline.Anchor.Z;
                    wireSelfPos = new Vec3(
                        baseAx + QuantizeShort(old.Position.X - baseline.Anchor.X, PositionScale) / PositionScale,
                        baseAy + QuantizeShort(old.Position.Y - baseline.Anchor.Y, PositionScale) / PositionScale,
                        baseAz + QuantizeShort(old.Position.Z - baseline.Anchor.Z, PositionScale) / PositionScale);
                }
                else
                {
                    wireSelfPos = Vec3.Zero;
                }

                if ((mask & MaskSelfAngular) != 0)
                {
                    wireSelfAng = new Vec3(
                        QuantizeSByte(player.AngularVelocity.X, RateScale) / RateScale,
                        QuantizeSByte(player.AngularVelocity.Y, RateScale) / RateScale,
                        QuantizeSByte(player.AngularVelocity.Z, RateScale) / RateScale);
                }
                else if (baseline.HasWireSelfPose)
                {
                    wireSelfAng = baseline.SelfWireAngularVelocity;
                }
                else if (old is not null)
                {
                    wireSelfAng = new Vec3(
                        QuantizeSByte(old.AngularVelocity.X, RateScale) / RateScale,
                        QuantizeSByte(old.AngularVelocity.Y, RateScale) / RateScale,
                        QuantizeSByte(old.AngularVelocity.Z, RateScale) / RateScale);
                }
                else
                {
                    wireSelfAng = Vec3.Zero;
                }
            }
        }

        if (offset != data.Length)
        {
            byte[] trimmed = new byte[offset];
            Buffer.BlockCopy(data, 0, trimmed, 0, offset);
            return trimmed;
        }

        return data;
    }

    private static bool TryComputeKeyframeSelfWirePose(
        NetSnapshot snapshot, out Vec3 wirePos, out Vec3 wireAng)
    {
        float anchorX = (float)snapshot.Anchor.X;
        float anchorY = (float)snapshot.Anchor.Y;
        float anchorZ = (float)snapshot.Anchor.Z;
        for (int i = 0; i < snapshot.Players.Length; i++)
        {
            NetPlayerState player = snapshot.Players[i];
            if (player.PlayerId != snapshot.SelfId) continue;

            wirePos = new Vec3(
                anchorX + QuantizeShort(player.Position.X - snapshot.Anchor.X, PositionScale) / PositionScale,
                anchorY + QuantizeShort(player.Position.Y - snapshot.Anchor.Y, PositionScale) / PositionScale,
                anchorZ + QuantizeShort(player.Position.Z - snapshot.Anchor.Z, PositionScale) / PositionScale);
            wireAng = new Vec3(
                QuantizeSByte(player.AngularVelocity.X, RateScale) / RateScale,
                QuantizeSByte(player.AngularVelocity.Y, RateScale) / RateScale,
                QuantizeSByte(player.AngularVelocity.Z, RateScale) / RateScale);
            return true;
        }

        wirePos = Vec3.Zero;
        wireAng = Vec3.Zero;
        return false;
    }

    private static byte[] AppendSelfReconcileTrailer(
        byte[] basePacket,
        NetSnapshot snapshot,
        bool foundSelf,
        Vec3 wireSelfPos,
        Vec3 wireSelfAng)
    {
        byte[] result = new byte[basePacket.Length + SelfReconcileTrailerSize];
        Buffer.BlockCopy(basePacket, 0, result, 0, basePacket.Length);

        Span<byte> trailer = result.AsSpan(basePacket.Length, SelfReconcileTrailerSize);
        trailer[0] = SelfReconcileTag0;
        trailer[1] = SelfReconcileTag1;
        BinaryPrimitives.WriteUInt32LittleEndian(trailer.Slice(2), snapshot.AckInputSequence);

        if (snapshot.HasHighPrecisionSelfPose && foundSelf)
        {
            Vec3 posRes = snapshot.SelfExactPosition - wireSelfPos;
            int o = 6;
            WriteShort(trailer, ref o, posRes.X, SelfPositionResidualScale);
            WriteShort(trailer, ref o, posRes.Y, SelfPositionResidualScale);
            WriteShort(trailer, ref o, posRes.Z, SelfPositionResidualScale);

            Vec3 angRes = snapshot.SelfExactAngularVelocity - wireSelfAng;
            WriteSByte(trailer, ref o, angRes.X, SelfAngularResidualScale);
            WriteSByte(trailer, ref o, angRes.Y, SelfAngularResidualScale);
            WriteSByte(trailer, ref o, angRes.Z, SelfAngularResidualScale);
        }

        return result;
    }

    private static bool TryApplySelfReconcileTrailer(byte[] data, int bodyLen, NetSnapshot snapshot)
    {
        NetPlayerState? selfState = null;
        for (int i = 0; i < snapshot.Players.Length; i++)
        {
            if (snapshot.Players[i].PlayerId == snapshot.SelfId)
            {
                selfState = snapshot.Players[i];
                break;
            }
        }

        if (bodyLen == data.Length)
        {
            // Legacy snapshot without trailer.
            snapshot.AckInputSequence = 0;
            snapshot.HasHighPrecisionSelfPose = false;
            snapshot.SelfExactPosition = selfState?.Position ?? Vec3.Zero;
            snapshot.SelfExactAngularVelocity = selfState?.AngularVelocity ?? Vec3.Zero;
            return true;
        }

        if (bodyLen + SelfReconcileTrailerSize != data.Length
            || data[bodyLen] != SelfReconcileTag0
            || data[bodyLen + 1] != SelfReconcileTag1)
        {
            return false;
        }

        ReadOnlySpan<byte> trailer = data.AsSpan(bodyLen, SelfReconcileTrailerSize);
        snapshot.AckInputSequence = BinaryPrimitives.ReadUInt32LittleEndian(trailer.Slice(2));
        double rx = BinaryPrimitives.ReadInt16LittleEndian(trailer.Slice(6)) / SelfPositionResidualScale;
        double ry = BinaryPrimitives.ReadInt16LittleEndian(trailer.Slice(8)) / SelfPositionResidualScale;
        double rz = BinaryPrimitives.ReadInt16LittleEndian(trailer.Slice(10)) / SelfPositionResidualScale;
        double awx = (sbyte)trailer[12] / SelfAngularResidualScale;
        double awy = (sbyte)trailer[13] / SelfAngularResidualScale;
        double awz = (sbyte)trailer[14] / SelfAngularResidualScale;

        if (selfState is not null)
        {
            snapshot.HasHighPrecisionSelfPose = true;
            snapshot.SelfExactPosition = new Vec3(
                selfState.Position.X + rx,
                selfState.Position.Y + ry,
                selfState.Position.Z + rz);
            snapshot.SelfExactAngularVelocity = new Vec3(
                selfState.AngularVelocity.X + awx,
                selfState.AngularVelocity.Y + awy,
                selfState.AngularVelocity.Z + awz);
        }
        else
        {
            snapshot.HasHighPrecisionSelfPose = false;
            snapshot.SelfExactPosition = Vec3.Zero;
            snapshot.SelfExactAngularVelocity = Vec3.Zero;
        }

        return true;
    }

    private static bool TryMeasureSnapshotBodyLength(byte[] data, out int offset)
    {
        offset = 0;
        if (data.Length < SnapshotHeader
            || (data[0] != TypeSnapshot && data[0] != TypeSnapshotMulti))
        {
            return false;
        }

        bool multi = data[0] == TypeSnapshotMulti;
        int count = data[5];
        byte selfId = data[6];
        offset = SnapshotHeader;

        for (int i = 0; i < count; i++)
        {
            if (offset + CompactPlayerSize > data.Length) return false;
            UnpackPlayerIdAndFiring(data[offset], out byte playerId, out _);
            offset += CompactPlayerSize;
            if (multi)
            {
                if (offset >= data.Length) return false;
                int engines = data[offset++];
                if (offset + engines * 4 > data.Length) return false;
                offset += engines * 4;
            }
            if (playerId == selfId)
            {
                if (offset + SelfExtraSize > data.Length) return false;
                offset += SelfExtraSize;
            }
        }

        return true;
    }

    private static bool TryMeasureSnapshotDeltaBodyLength(
        byte[] data, NetSnapshot baseline, out int offset)
    {
        offset = 0;
        if (data.Length < DeltaHeader
            || (data[0] != TypeSnapshotDelta && data[0] != TypeSnapshotDeltaMulti))
        {
            return false;
        }

        bool multi = data[0] == TypeSnapshotDeltaMulti;
        int count = data[10];
        NetPlayerState?[] previous = RentDeltaBaselineLookup(baseline);
        offset = DeltaHeader;

        for (int i = 0; i < count; i++)
        {
            if (offset + 2 > data.Length) return false;
            UnpackPlayerIdAndFiring(data[offset++], out byte playerId, out _);
            byte mask = data[offset++];
            bool isNew = previous[playerId] is null;
            if (isNew && mask == 0) return false;
            if (isNew)
            {
                if (offset + 1 > data.Length) return false;
                offset++;
            }

            if (offset + 4 > data.Length) return false;
            offset += 4; // EngineDamage, ControlDamage, FuelDamage, Fire

            if ((mask & MaskHealth) != 0) offset += 2;
            if ((mask & MaskPosition) != 0) offset += 6;
            if ((mask & MaskOrientation) != 0) offset += 7;
            if ((mask & MaskRpm) != 0) offset += 2;
            if ((mask & MaskFlap) != 0) offset += 1;
            if ((mask & MaskGear) != 0) offset += 1;
            if ((mask & MaskSelfVelocity) != 0) offset += 6;
            if ((mask & MaskSelfAngular) != 0) offset += 3;
            if (offset > data.Length) return false;

            if (multi)
            {
                if (offset >= data.Length) return false;
                int engines = data[offset++];
                if (offset + engines * 4 > data.Length) return false;
                offset += engines * 4;
            }
        }

        return offset <= data.Length;
    }

    private static short QuantizeShort(double value, double scale) =>
        (short)System.Math.Clamp((int)System.Math.Round(value * scale), short.MinValue, short.MaxValue);

    private static sbyte QuantizeSByte(double value, double scale) =>
        (sbyte)System.Math.Clamp((int)System.Math.Round(value * scale), sbyte.MinValue, sbyte.MaxValue);
}
