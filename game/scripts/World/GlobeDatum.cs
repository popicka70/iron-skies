using System;
using System.Buffers.Binary;
using System.IO;
using System.IO.Compression;
using System.Security.Cryptography;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

internal sealed class GlobeDatum
{
    internal const string PayloadHash = "8f9e8d8ffefaf67e6d7f9a18bb9ffb0e4f509c0c150a7cc09881021cc4e7f674";
    private const int Width = 2403, Height = 1131;
    private readonly short[] _cm = new short[Width * Height];

    internal GlobeDatum(byte[] compressed)
    {
        using var stream = new GZipStream(new MemoryStream(compressed, writable: false), CompressionMode.Decompress);
        byte[] payload = new byte[_cm.Length * sizeof(short)];
        stream.ReadExactly(payload);
        if (stream.ReadByte() != -1 ||
            !string.Equals(Convert.ToHexString(SHA256.HashData(payload)), PayloadHash, StringComparison.OrdinalIgnoreCase))
            throw new InvalidDataException("Unexpected EGM2008 Europe crop SHA-256.");

        for (int i = 0; i < _cm.Length; i++)
        {
            short value = BinaryPrimitives.ReadInt16LittleEndian(payload.AsSpan(i * 2, 2));
            _cm[i] = i % Width == 0 ? value : checked((short)(_cm[i - 1] + value));
        }
    }

    internal double Undulation(double latitude, double longitude, bool renderEdge = false)
    {
        if (!TryUndulation(latitude, longitude, out double undulation, renderEdge))
            throw new ArgumentOutOfRangeException(nameof(latitude), "Outside the EGM2008 Europe crop.");
        return undulation;
    }

    internal bool TryUndulation(double latitude, double longitude, out double undulation, bool renderEdge = false)
    {
        if (!double.IsFinite(latitude) || !double.IsFinite(longitude))
        {
            undulation = 0.0;
            return false;
        }

        double x = (longitude / Degrees + 50) * 24 + 1;
        double y = (72 - latitude / Degrees) * 24 + 1;
        // The old rectangular UTM render footprint can extend beyond the theatre crop.
        // Extend the boundary value for scenery only; phase 3 replaces that footprint.
        const double roundoff = 1e-9;
        if (!renderEdge && !(x >= -roundoff && x <= Width - 1 + roundoff &&
                             y >= -roundoff && y <= Height - 1 + roundoff))
        {
            undulation = 0.0;
            return false;
        }
        x = DeterministicMath.Clamp(x, 0, Width - 1);
        y = DeterministicMath.Clamp(y, 0, Height - 1);
        int i = System.Math.Min((int)x, Width - 2), j = System.Math.Min((int)y, Height - 2);
        int k = j * Width + i;
        undulation = 0.01 * DeterministicMath.Lerp(
            DeterministicMath.Lerp(_cm[k], _cm[k + 1], x - i),
            DeterministicMath.Lerp(_cm[k + Width], _cm[k + Width + 1], x - i), y - j);
        return true;
    }

    internal Geodetic ToEllipsoidal(Geodetic p) =>
        p with { Height = p.Height + Undulation(p.Latitude, p.Longitude) };

    internal double OrthometricHeight(Geodetic p) => p.Height - Undulation(p.Latitude, p.Longitude);

    internal bool TryOrthometricHeight(Geodetic p, out double height)
    {
        if (!double.IsFinite(p.Height) || !TryUndulation(p.Latitude, p.Longitude, out double undulation))
        {
            height = 0.0;
            return false;
        }

        height = p.Height - undulation;
        return true;
    }

    internal static double NormalGravity(double latitude, double ellipsoidalHeight)
    {
        const double equatorialGravity = 9.7803253359;
        const double somigliana = 0.00193185265241;
        const double rotation = 0.00344978650684;
        double s = DeterministicMath.Sin(latitude), s2 = s * s;
        double surface = equatorialGravity * (1 + somigliana * s2) / DeterministicMath.Sqrt(1 - E2 * s2);
        return surface * (1 - 2 * ellipsoidalHeight / A * (1 + F + rotation - 2 * F * s2));
    }

    internal static Vec3 Coriolis(Vec3 earthVelocity) =>
        Vec3.Cross(new Vec3(0, 0, -2 * 7.292115e-5), earthVelocity);

    internal static double GeopotentialAltitude(double latitude, double heightMsl, double undulation)
    {
        // Integrate the first-order normal-gravity profile from MSL and divide by standard g.
        return heightMsl * NormalGravity(latitude, undulation + heightMsl * 0.5) / Isa.Gravity;
    }
}
