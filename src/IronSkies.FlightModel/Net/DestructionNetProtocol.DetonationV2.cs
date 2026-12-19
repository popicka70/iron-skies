using System.Buffers.Binary;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Net;

/// <summary>Decoded <see cref="DestructionNetProtocol.TypeStructDetonation"/> (type 23) cosmetic event.</summary>
public readonly struct NetStructureDetonation
{
    public Vec3 Position { get; init; }
    public float DamageRadiusM { get; init; }
    public float ExplosiveMassKg { get; init; }
    public bool IsEcef { get; init; }
    public WarheadClass Warhead { get; init; }
    public ExplosiveFillerKind Filler { get; init; }
    public ImpactMediumKind Medium { get; init; }
    public bool IsBuriedOrInterior { get; init; }
    public Vec3 ImpactDirection { get; init; }
    public float FuelMassKg { get; init; }
    public DetonationEventKind EventKind { get; init; }

    public bool HasExtendedFields =>
        Warhead != WarheadClass.GeneralPurpose
        || Filler != ExplosiveFillerKind.Tnt
        || Medium != ImpactMediumKind.SoilGrass
        || IsBuriedOrInterior
        || FuelMassKg > 0.0f
        || EventKind != DetonationEventKind.Explosive
        || ImpactDirection.LengthSquared > 1e-6;

    /// <summary>Converts an engine-free <see cref="DetonationEvent"/> into a compact wire struct (spec 0057).</summary>
    public static NetStructureDetonation FromEvent(in DetonationEvent det, bool isEcef) => new()
    {
        Position = det.Position,
        DamageRadiusM = (float)det.Radius,
        ExplosiveMassKg = (float)det.ExplosiveKg,
        IsEcef = isEcef,
        Warhead = det.Warhead,
        Filler = det.Filler,
        Medium = det.Medium,
        IsBuriedOrInterior = det.IsBuriedOrInterior,
        ImpactDirection = det.ImpactVelocity.NormalizedOrZero(),
        FuelMassKg = (float)det.FuelMassKg,
        EventKind = det.EventKind,
    };
}

public static partial class DestructionNetProtocol
{
    public const int DetonationExtendedPacketSize = 42;

    private const byte FlagDetonationExtended = 1 << 1;
    private const byte FlagDetonationBuried = 1 << 2;
    private const byte FlagDetonationKinetic = 1 << 3;
    private const byte FlagDetonationFuel = 1 << 4;
    private const byte ValidDetonationFlags =
        FlagDetonationEcef | FlagDetonationExtended | FlagDetonationBuried
        | FlagDetonationKinetic | FlagDetonationFuel;

    private static byte[] EncodeDetonationV2(in NetStructureDetonation detonation)
    {
        bool extended = detonation.HasExtendedFields;
        byte[] data = new byte[extended ? DetonationExtendedPacketSize : DetonationPacketSize];
        Span<byte> span = data;
        span[0] = TypeStructDetonation;
        span[1] = ProtocolVersion;
        byte flags = detonation.IsEcef ? FlagDetonationEcef : (byte)0;
        if (extended)
        {
            flags |= FlagDetonationExtended;
            if (detonation.IsBuriedOrInterior) flags |= FlagDetonationBuried;
            if (detonation.EventKind == DetonationEventKind.KineticImpact) flags |= FlagDetonationKinetic;
            else if (detonation.EventKind == DetonationEventKind.FuelDeflagration) flags |= FlagDetonationFuel;
        }
        span[2] = flags;
        BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(3), detonation.Position.X);
        BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(11), detonation.Position.Y);
        BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(19), detonation.Position.Z);
        BinaryPrimitives.WriteSingleLittleEndian(span.Slice(27), detonation.DamageRadiusM);
        BinaryPrimitives.WriteSingleLittleEndian(span.Slice(31), detonation.ExplosiveMassKg);
        if (extended)
        {
            span[35] = (byte)(((int)detonation.Warhead & 0x0F) | (((int)detonation.Filler & 0x0F) << 4));
            span[36] = (byte)((int)detonation.Medium & 0x0F);
            Vec3 dir = detonation.ImpactDirection.NormalizedOrZero();
            span[37] = unchecked((byte)QuantizeSByte(dir.X));
            span[38] = unchecked((byte)QuantizeSByte(dir.Y));
            span[39] = unchecked((byte)QuantizeSByte(dir.Z));
            double fuelScaled = float.IsFinite(detonation.FuelMassKg) && detonation.FuelMassKg > 0.0f
                ? detonation.FuelMassKg * 10.0
                : 0.0;
            ushort fuelQ = (ushort)DeterministicMath.Clamp(fuelScaled + 0.5, 0.0, 65535.0);
            BinaryPrimitives.WriteUInt16LittleEndian(span.Slice(40), fuelQ);
        }
        return data;
    }

    private static bool TryDecodeDetonationV2(ReadOnlySpan<byte> data, out NetStructureDetonation detonation)
    {
        detonation = default;
        if ((data.Length != DetonationPacketSize && data.Length != DetonationExtendedPacketSize)
            || data[0] != TypeStructDetonation
            || data[1] != ProtocolVersion)
        {
            return false;
        }

        byte flags = data[2];
        if ((flags & ~ValidDetonationFlags) != 0)
        {
            return false;
        }

        bool isExtended = (flags & FlagDetonationExtended) != 0;
        if (isExtended != (data.Length == DetonationExtendedPacketSize))
        {
            return false;
        }

        if (!isExtended && (flags & ~FlagDetonationEcef) != 0)
        {
            return false;
        }

        double x = BinaryPrimitives.ReadDoubleLittleEndian(data.Slice(3));
        double y = BinaryPrimitives.ReadDoubleLittleEndian(data.Slice(11));
        double z = BinaryPrimitives.ReadDoubleLittleEndian(data.Slice(19));
        float radius = BinaryPrimitives.ReadSingleLittleEndian(data.Slice(27));
        float mass = BinaryPrimitives.ReadSingleLittleEndian(data.Slice(31));

        if (!double.IsFinite(x) || !double.IsFinite(y) || !double.IsFinite(z)
            || !float.IsFinite(radius) || !float.IsFinite(mass)
            || radius < 0.0f || mass < 0.0f)
        {
            return false;
        }

        WarheadClass warhead = WarheadClass.GeneralPurpose;
        ExplosiveFillerKind filler = ExplosiveFillerKind.Tnt;
        ImpactMediumKind medium = ImpactMediumKind.SoilGrass;
        bool buried = false;
        Vec3 impactDir = Vec3.Zero;
        float fuelKg = 0.0f;
        DetonationEventKind eventKind = DetonationEventKind.Explosive;

        if (isExtended)
        {
            if ((flags & FlagDetonationKinetic) != 0 && (flags & FlagDetonationFuel) != 0)
            {
                return false;
            }
            byte wf = data[35];
            int wVal = wf & 0x0F;
            int fVal = (wf >> 4) & 0x0F;
            int mVal = data[36];
            if (wVal > (int)WarheadClass.FuelTank
                || fVal > (int)ExplosiveFillerKind.HydrocarbonFuel
                || mVal > (int)ImpactMediumKind.Water)
            {
                return false;
            }

            warhead = (WarheadClass)wVal;
            filler = (ExplosiveFillerKind)fVal;
            medium = (ImpactMediumKind)mVal;
            buried = (flags & FlagDetonationBuried) != 0;
            if ((flags & FlagDetonationKinetic) != 0) eventKind = DetonationEventKind.KineticImpact;
            else if ((flags & FlagDetonationFuel) != 0) eventKind = DetonationEventKind.FuelDeflagration;
            impactDir = new Vec3(
                unchecked((sbyte)data[37]) / 127.0,
                unchecked((sbyte)data[38]) / 127.0,
                unchecked((sbyte)data[39]) / 127.0);
            fuelKg = BinaryPrimitives.ReadUInt16LittleEndian(data.Slice(40)) * 0.1f;
        }

        detonation = new NetStructureDetonation
        {
            Position = new Vec3(x, y, z),
            DamageRadiusM = radius,
            ExplosiveMassKg = mass,
            IsEcef = (flags & FlagDetonationEcef) != 0,
            Warhead = warhead,
            Filler = filler,
            Medium = medium,
            IsBuriedOrInterior = buried,
            ImpactDirection = impactDir,
            FuelMassKg = fuelKg,
            EventKind = eventKind,
        };
        return true;
    }

    private static sbyte QuantizeSByte(double v) =>
        (sbyte)DeterministicMath.Clamp(v * 127.0, -127.0, 127.0);
}
