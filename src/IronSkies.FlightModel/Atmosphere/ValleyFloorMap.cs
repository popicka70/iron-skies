using System.Buffers.Binary;
using System.IO.Compression;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// Height of the lowest ground around each place, where fog collects (spec 0086). It ships with the game,
/// so server, AI and picture get the same answer whatever terrain packs are installed. Built by
/// <c>tools/build_valley_floors.py</c>, which describes the file. Immutable; safe for all threads.
/// </summary>
public sealed class ValleyFloorMap
{
    private const int HeaderBytes = 36;
    private readonly short[] _steps;
    private readonly int _width, _height, _stepM;
    private readonly double _spacingM, _westM, _southM;

    private ValleyFloorMap(short[] steps, int width, int height, int stepM, double spacingM, double westM, double southM)
    {
        (_steps, _width, _height, _stepM) = (steps, width, height, stepM);
        (_spacingM, _westM, _southM) = (spacingM, westM, southM);
    }

    /// <summary>Reads the gzip file.</summary>
    /// <exception cref="InvalidDataException">The data is no such map.</exception>
    public static ValleyFloorMap Parse(byte[] gzip)
    {
        ArgumentNullException.ThrowIfNull(gzip);
        using var unpacked = new MemoryStream();
        using (var stream = new GZipStream(new MemoryStream(gzip), CompressionMode.Decompress))
        {
            stream.CopyTo(unpacked);
        }

        ReadOnlySpan<byte> data = unpacked.GetBuffer().AsSpan(0, (int)unpacked.Length);
        if (data.Length < HeaderBytes || !data[..4].SequenceEqual("ISVF"u8)
            || BinaryPrimitives.ReadUInt16LittleEndian(data[4..]) != 1)
        {
            throw new InvalidDataException("Not a map of valley floors.");
        }

        int width = BinaryPrimitives.ReadUInt16LittleEndian(data[6..]);
        int height = BinaryPrimitives.ReadUInt16LittleEndian(data[8..]);
        int step = BinaryPrimitives.ReadUInt16LittleEndian(data[10..]);
        double spacing = BinaryPrimitives.ReadDoubleLittleEndian(data[12..]);
        double west = BinaryPrimitives.ReadDoubleLittleEndian(data[20..]);
        double south = BinaryPrimitives.ReadDoubleLittleEndian(data[28..]);
        if (width < 2 || height < 2 || !(spacing > 0.0) || !double.IsFinite(west + south)
            || data.Length != HeaderBytes + 2 * width * height)
        {
            throw new InvalidDataException("The map of valley floors is damaged.");
        }

        var steps = new short[width * height];
        for (int y = 0, i = 0; y < height; y++)
        {
            int value = 0;
            for (int x = 0; x < width; x++, i++)
            {
                value += BinaryPrimitives.ReadInt16LittleEndian(data[(HeaderBytes + 2 * i)..]);
                steps[i] = checked((short)value);
            }
        }

        return new ValleyFloorMap(steps, width, height, step, spacing, west, south);
    }

    /// <summary>Height of the floor above the sea and how steeply it climbs (metres per metre).</summary>
    public double At(double eastM, double northM, out double slope)
    {
        double x = DeterministicMath.Clamp((eastM - _westM) / _spacingM, 0.0, _width - 1.001);
        double y = DeterministicMath.Clamp((northM - _southM) / _spacingM, 0.0, _height - 1.001);
        int ix = (int)x, iy = (int)y;
        double fx = x - ix, fy = y - iy;
        int i = iy * _width + ix;
        double a = _steps[i], b = _steps[i + 1], c = _steps[i + _width], d = _steps[i + _width + 1];
        double south = a + (b - a) * fx, north = c + (d - c) * fx;
        double de = (b - a) * (1.0 - fy) + (d - c) * fy, dn = north - south;
        slope = DeterministicMath.Sqrt(de * de + dn * dn) * _stepM / _spacingM;
        return (south + (north - south) * fy) * _stepM;
    }

    /// <summary>Lowest and highest floor within a square.</summary>
    public void Range(double westM, double southM, double sizeM, out double lowestM, out double highestM)
    {
        int x0 = Index(westM - _westM, _width), x1 = Index(westM + sizeM - _westM + _spacingM, _width);
        int y0 = Index(southM - _southM, _height), y1 = Index(southM + sizeM - _southM + _spacingM, _height);
        int low = int.MaxValue, high = int.MinValue;
        for (int y = y0; y <= y1; y++)
        {
            for (int x = x0; x <= x1; x++)
            {
                int value = _steps[y * _width + x];
                low = value < low ? value : low;
                high = value > high ? value : high;
            }
        }

        (lowestM, highestM) = (low * (double)_stepM, high * (double)_stepM);
    }

    private int Index(double metres, int count) =>
        (int)DeterministicMath.Clamp(metres / _spacingM, 0.0, count - 1.0);
}
