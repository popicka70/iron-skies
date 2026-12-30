using System.Buffers.Binary;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Net;

public sealed partial class NetPlayerState
{
    /// <summary>
    /// Compact fixed-gun firing flag packed into bit 7 of the player-id byte in snapshots
    /// and deltas (0 B/s extra bullet bandwidth; ADR-0045 Pillar D, Spec 0093 Step 4).
    /// </summary>
    public bool WeaponsFiring;
}

public sealed partial class NetGunnerFire
{
    /// <summary>Optional cartridge caliber (mm); 0 when decoded from a legacy 51-byte packet.</summary>
    public float CaliberMm;

    /// <summary>Optional pyrotechnic tracer color for the fired round.</summary>
    public TracerColorKind TracerColor;
}

public static partial class NetProtocol
{
    private const byte PlayerIdMask = 0x7F;
    private const byte PlayerFiringBit = 0x80;
    private const int GunnerFireExtendedSize = GunnerFireSize + 3;
    public const int GunnerFireLegacyByteLength = GunnerFireSize;
    public const int GunnerFireExtendedByteLength = GunnerFireExtendedSize;

    /// <summary>
    /// Packs player id (<c>0..127</c>) and fixed-gun firing bit into one byte so every
    /// non-firing snapshot/delta stays bit-for-bit identical and firing costs 0 extra bytes.
    /// </summary>
    public static byte PackPlayerIdWithFiring(byte playerId, bool weaponsFiring) =>
        (byte)((playerId & PlayerIdMask) | (weaponsFiring ? PlayerFiringBit : 0));

    /// <summary>Unpacks player id (<c>0..127</c>) and fixed-gun firing bit from one wire byte.</summary>
    public static void UnpackPlayerIdAndFiring(byte packed, out byte playerId, out bool weaponsFiring)
    {
        playerId = (byte)(packed & PlayerIdMask);
        weaponsFiring = (packed & PlayerFiringBit) != 0;
    }

    /// <summary>Encodes <paramref name="fire"/> into a caller-owned buffer (0 B alloc).</summary>
    public static int EncodeGunnerFireInto(in NetGunnerFire fire, Span<byte> span)
    {
        bool hasBallistics = fire.CaliberMm > 0.0f || fire.TracerColor != TracerColorKind.None;
        int size = hasBallistics ? GunnerFireExtendedSize : GunnerFireSize;
        span[0] = TypeGunnerFire;
        span[1] = fire.ShooterId;
        span[2] = fire.MountIndex;
        BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(3), fire.MuzzlePosition.X);
        BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(11), fire.MuzzlePosition.Y);
        BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(19), fire.MuzzlePosition.Z);
        BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(27), fire.Direction.X);
        BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(35), fire.Direction.Y);
        BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(43), fire.Direction.Z);
        if (hasBallistics)
        {
            ushort calTenths = (ushort)System.Math.Clamp(
                System.Math.Round(System.Math.Clamp(fire.CaliberMm, 0.0f, 500.0f) * 10.0),
                0.0,
                ushort.MaxValue);
            BinaryPrimitives.WriteUInt16LittleEndian(span.Slice(51), calTenths);
            span[53] = (byte)fire.TracerColor;
        }
        return size;
    }

    private static byte[] EncodeGunnerFireBody(in NetGunnerFire fire)
    {
        bool hasBallistics = fire.CaliberMm > 0.0f || fire.TracerColor != TracerColorKind.None;
        byte[] data = new byte[hasBallistics ? GunnerFireExtendedSize : GunnerFireSize];
        EncodeGunnerFireInto(in fire, data);
        return data;
    }

    private static bool TryDecodeGunnerFireBody(byte[] data, out NetGunnerFire fire)
    {
        fire = new NetGunnerFire();
        if ((data.Length != GunnerFireSize && data.Length != GunnerFireExtendedSize)
            || data[0] != TypeGunnerFire)
        {
            return false;
        }

        Span<byte> span = data;
        fire.ShooterId = span[1];
        fire.MountIndex = span[2];
        fire.MuzzlePosition = new Vec3(
            BinaryPrimitives.ReadDoubleLittleEndian(span.Slice(3)),
            BinaryPrimitives.ReadDoubleLittleEndian(span.Slice(11)),
            BinaryPrimitives.ReadDoubleLittleEndian(span.Slice(19)));
        fire.Direction = new Vec3(
            BinaryPrimitives.ReadDoubleLittleEndian(span.Slice(27)),
            BinaryPrimitives.ReadDoubleLittleEndian(span.Slice(35)),
            BinaryPrimitives.ReadDoubleLittleEndian(span.Slice(43)));
        if (data.Length == GunnerFireExtendedSize)
        {
            fire.CaliberMm = BinaryPrimitives.ReadUInt16LittleEndian(span.Slice(51)) * 0.1f;
            byte rawColor = span[53];
            fire.TracerColor = rawColor <= (byte)TracerColorKind.DimRed
                ? (TracerColorKind)rawColor
                : TracerColorKind.None;
        }
        return true;
    }
}
