using System;
using System.Buffers.Binary;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Net;

/// <summary>Sub-event kind packed into bits 0..2 of <see cref="AaaNetProtocolBallistic.TypeAaaBallisticEvent"/> (58).</summary>
public enum AaaBallisticEventSubKind : byte
{
    MuzzleHeavy = 0,
    MuzzleLightTracer = 1,
    AirburstHeavy = 2,
    SelfDestructLight = 3,
    SearchlightBeam = 4,
    CookOff = 5,
}

/// <summary>
/// Decoded Channel 3 ballistic AAA presentation event (<c>18 B</c> for bursts/cook-offs,
/// <c>24 B</c> for muzzle/tracer/searchlight events carrying packed velocity or beam aim vector; Spec 0164).
/// </summary>
public readonly record struct AaaBallisticNetEvent(
    AaaBallisticEventSubKind SubKind,
    bool IsEcef,
    AaaFaction Faction,
    byte CaliberCode,
    bool AuxFlag,
    ushort SiteId,
    byte UnitIndex,
    byte Seed,
    Vec3 Position,
    Vec3 Vector);

/// <summary>
/// Standalone zero-allocation wire encoder/decoder for <see cref="TypeAaaBallisticEvent"/> (<c>58</c>)
/// on ENet Channel 3 unreliable (Spec 0164 / ADR-0069 Pillar 4), keeping <c>NetProtocol.cs</c> and
/// legacy <see cref="AaaNetProtocol"/> (<c>32</c>/<c>33</c>) untouched and backward-compatible.
///
/// <para>Wire layout:</para>
/// <list type="bullet">
///   <item><c>[0]</c> = <c>58</c> (<see cref="TypeAaaBallisticEvent"/>)</item>
///   <item><c>[1]</c> = <c>SubKind[0..2] | IsEcef[3] | IsAxis[4] | CaliberCode[5..6] | AuxFlag[7]</c></item>
///   <item><c>[2..3]</c> = <c>SiteId</c> (or mobile entity tag)</item>
///   <item><c>[4]</c> = <c>UnitIndex</c></item>
///   <item><c>[5]</c> = <c>Seed</c></item>
///   <item><c>[6..17]</c> = <c>3 × int32</c> quantized position (<c>0.25 m</c> resolution)</item>
///   <item><c>[18..23]</c> (only for <c>MuzzleHeavy</c>, <c>MuzzleLightTracer</c>, <c>SearchlightBeam</c>) =
///         <c>3 × int16</c> packed velocity (<c>1/16 m/s</c>, range <c>±2,047.9 m/s</c>) or unit aim direction (<c>1/16384</c>)</item>
/// </list>
/// </summary>
public static class AaaNetProtocolBallistic
{
    public const byte TypeAaaBallisticEvent = 58;
    public const int Channel = EntityNetProtocol.EntityChannel; // Channel 3 unreliable
    public const int BurstEventPacketSize = 18;
    public const int KinematicEventPacketSize = 24;
    public const double InterestCullingRadiusM = 20_000.0;
    public const double MaxBytesPerSecondPerClient = 2_500.0;

    private const byte SubKindMask = 0x07;
    private const byte FlagIsEcef = 0x08;
    private const byte FlagIsAxis = 0x10;
    private const int CaliberShift = 5;
    private const byte CaliberMask = 0x03;
    private const byte FlagAux = 0x80;

    private const double QuarterMeterScale = 4.0;
    private const double InvQuarterMeterScale = 0.25;
    private const double VelScale = 16.0;
    private const double InvVelScale = 1.0 / 16.0;
    private const double DirScale = 16384.0;
    private const double InvDirScale = 1.0 / 16384.0;

    public static bool HasVectorPayload(AaaBallisticEventSubKind subKind) =>
        subKind is AaaBallisticEventSubKind.MuzzleHeavy
            or AaaBallisticEventSubKind.MuzzleLightTracer
            or AaaBallisticEventSubKind.SearchlightBeam;

    public static int ExpectedSize(AaaBallisticEventSubKind subKind) =>
        HasVectorPayload(subKind) ? KinematicEventPacketSize : BurstEventPacketSize;

    /// <summary>Zero-alloc horizontal interest check (<c>&lt;= 20 km</c> default) per multiplayer peer.</summary>
    public static bool IsWithinInterestRadius(
        Vec3 eventPosLocalEnu,
        double peerEastM,
        double peerNorthM,
        double maxRadiusM = InterestCullingRadiusM)
    {
        double de = eventPosLocalEnu.X - peerEastM;
        double dn = eventPosLocalEnu.Y - peerNorthM;
        return de * de + dn * dn <= maxRadiusM * maxRadiusM;
    }

    /// <summary>Converts an authoritative <see cref="AaaFireRecord"/> into a wire <see cref="AaaBallisticNetEvent"/>.</summary>
    public static AaaBallisticNetEvent FromFireRecord(in AaaFireRecord rec, bool isEcef = false)
    {
        AaaBallisticEventSubKind subKind = rec.Kind switch
        {
            AaaFireEventKind.HeavyMuzzleFire => AaaBallisticEventSubKind.MuzzleHeavy,
            AaaFireEventKind.LightTracer => AaaBallisticEventSubKind.MuzzleLightTracer,
            AaaFireEventKind.HeavyAirburst => AaaBallisticEventSubKind.AirburstHeavy,
            AaaFireEventKind.LightSelfDestruct => AaaBallisticEventSubKind.SelfDestructLight,
            AaaFireEventKind.SearchlightLock => AaaBallisticEventSubKind.SearchlightBeam,
            _ => AaaBallisticEventSubKind.CookOff,
        };

        bool aux = subKind switch
        {
            AaaBallisticEventSubKind.SearchlightBeam => rec.RadiusCode != 0,
            AaaBallisticEventSubKind.AirburstHeavy => rec.RadiusCode >= 3 || rec.CaliberCode >= 3,
            _ => false,
        };

        Vec3 vec = subKind == AaaBallisticEventSubKind.SearchlightBeam
            ? rec.Velocity.NormalizedOrZero()
            : rec.Velocity;

        return new AaaBallisticNetEvent(
            subKind,
            isEcef,
            rec.Faction,
            (byte)(rec.CaliberCode & CaliberMask),
            aux,
            rec.SiteId,
            rec.UnitIndex,
            rec.Seed,
            rec.Position,
            vec);
    }

    /// <summary>Encodes one <see cref="AaaBallisticNetEvent"/> into 18 B (burst) or 24 B (kinematic) with zero allocations.</summary>
    public static int Encode(in AaaBallisticNetEvent evt, Span<byte> destination)
    {
        int needed = ExpectedSize(evt.SubKind);
        if (destination.Length < needed)
        {
            throw new ArgumentException($"Destination must be at least {needed} bytes.", nameof(destination));
        }

        byte flags = (byte)(((int)evt.SubKind & SubKindMask)
            | (evt.IsEcef ? FlagIsEcef : 0)
            | (evt.Faction == AaaFaction.Axis ? FlagIsAxis : 0)
            | (((int)evt.CaliberCode & CaliberMask) << CaliberShift)
            | (evt.AuxFlag ? FlagAux : 0));

        destination[0] = TypeAaaBallisticEvent;
        destination[1] = flags;
        BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(2), evt.SiteId);
        destination[4] = evt.UnitIndex;
        destination[5] = evt.Seed;
        BinaryPrimitives.WriteInt32LittleEndian(destination.Slice(6), QuantizeQuarterMeter(evt.Position.X));
        BinaryPrimitives.WriteInt32LittleEndian(destination.Slice(10), QuantizeQuarterMeter(evt.Position.Y));
        BinaryPrimitives.WriteInt32LittleEndian(destination.Slice(14), QuantizeQuarterMeter(evt.Position.Z));

        if (needed == KinematicEventPacketSize)
        {
            if (evt.SubKind == AaaBallisticEventSubKind.SearchlightBeam)
            {
                Vec3 dir = evt.Vector.NormalizedOrZero();
                BinaryPrimitives.WriteInt16LittleEndian(destination.Slice(18), QuantizeInt16(dir.X * DirScale));
                BinaryPrimitives.WriteInt16LittleEndian(destination.Slice(20), QuantizeInt16(dir.Y * DirScale));
                BinaryPrimitives.WriteInt16LittleEndian(destination.Slice(22), QuantizeInt16(dir.Z * DirScale));
            }
            else
            {
                BinaryPrimitives.WriteInt16LittleEndian(destination.Slice(18), QuantizeInt16(evt.Vector.X * VelScale));
                BinaryPrimitives.WriteInt16LittleEndian(destination.Slice(20), QuantizeInt16(evt.Vector.Y * VelScale));
                BinaryPrimitives.WriteInt16LittleEndian(destination.Slice(22), QuantizeInt16(evt.Vector.Z * VelScale));
            }
        }

        return needed;
    }

    /// <summary>Decodes one <see cref="TypeAaaBallisticEvent"/> packet with strict size validation and zero allocations.</summary>
    public static bool TryDecode(ReadOnlySpan<byte> source, out AaaBallisticNetEvent evt)
    {
        evt = default;
        if (source.Length < BurstEventPacketSize || source[0] != TypeAaaBallisticEvent)
        {
            return false;
        }

        byte flags = source[1];
        byte rawSub = (byte)(flags & SubKindMask);
        if (rawSub > (byte)AaaBallisticEventSubKind.CookOff)
        {
            return false;
        }

        var subKind = (AaaBallisticEventSubKind)rawSub;
        int expected = ExpectedSize(subKind);
        if (source.Length != expected)
        {
            return false;
        }

        bool isEcef = (flags & FlagIsEcef) != 0;
        AaaFaction faction = (flags & FlagIsAxis) != 0 ? AaaFaction.Axis : AaaFaction.Allied;
        byte calCode = (byte)((flags >> CaliberShift) & CaliberMask);
        bool auxFlag = (flags & FlagAux) != 0;
        ushort siteId = BinaryPrimitives.ReadUInt16LittleEndian(source.Slice(2));
        byte unitIndex = source[4];
        byte seed = source[5];

        double px = BinaryPrimitives.ReadInt32LittleEndian(source.Slice(6)) * InvQuarterMeterScale;
        double py = BinaryPrimitives.ReadInt32LittleEndian(source.Slice(10)) * InvQuarterMeterScale;
        double pz = BinaryPrimitives.ReadInt32LittleEndian(source.Slice(14)) * InvQuarterMeterScale;

        Vec3 vec = Vec3.Zero;
        if (expected == KinematicEventPacketSize)
        {
            double inv = subKind == AaaBallisticEventSubKind.SearchlightBeam ? InvDirScale : InvVelScale;
            double vx = BinaryPrimitives.ReadInt16LittleEndian(source.Slice(18)) * inv;
            double vy = BinaryPrimitives.ReadInt16LittleEndian(source.Slice(20)) * inv;
            double vz = BinaryPrimitives.ReadInt16LittleEndian(source.Slice(22)) * inv;
            vec = new Vec3(vx, vy, vz);
        }

        evt = new AaaBallisticNetEvent(
            subKind, isEcef, faction, calCode, auxFlag, siteId, unitIndex, seed, new Vec3(px, py, pz), vec);
        return true;
    }

    private static int QuantizeQuarterMeter(double meters)
    {
        if (!double.IsFinite(meters))
        {
            return 0;
        }

        double q = meters * QuarterMeterScale;
        double rounded = q >= 0.0 ? DeterministicMath.Floor(q + 0.5) : -DeterministicMath.Floor(-q + 0.5);
        return (int)DeterministicMath.Clamp(rounded, -2_000_000_000.0, 2_000_000_000.0);
    }

    private static short QuantizeInt16(double scaled)
    {
        if (!double.IsFinite(scaled))
        {
            return 0;
        }

        double rounded = scaled >= 0.0 ? DeterministicMath.Floor(scaled + 0.5) : -DeterministicMath.Floor(-scaled + 0.5);
        return (short)DeterministicMath.Clamp(rounded, short.MinValue, short.MaxValue);
    }
}
