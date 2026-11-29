using System;
using System.Buffers.Binary;
using System.IO;
using System.IO.Compression;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Decoder for world-structures cell files, format v2 (spec 0009, ADR-0011).
/// Mirrors <c>tools/mapgen/structures_common.py</c>; keep the two in sync.
/// Pure C#, safe to run on a worker thread.
/// </summary>
public static class StructureCell
{
    public const int FormatVersion = 2;
    private const int HeaderSize = 32;
    private const int LineHeaderSize = 12;
    private const int RecordSize = 32;
    private const int MeshHeaderSize = 24;

    public const int FlagLandmark = 1;
    public const int FlagProcedural = 2;
    public const int FlagDestructible = 4;
    public const int FlagExtruded = 8;
    public const int FlagMultipart = 16;

    public static readonly string[] Archetypes =
    {
        "house", "townhouse", "apartment", "farmhouse", "barn", "shed",
        "church", "chapel", "church_tower", "cathedral", "abbey",
        "castle", "chateau", "manor", "fort",
        "industrial", "hangar", "station", "lighthouse", "water_tower",
        "windmill", "chimney",
    };

    public enum Roof : byte
    {
        Flat, Gable, Hip, HalfHip, Mansard, Pyramid, Spire, Sawtooth, Shed, Barrel,
    }

    public const int RoofCount = 10;

    public enum LineKind : byte
    {
        Primary, Secondary, Tertiary, Rail, NarrowGauge, Minor, Lane, RailService,
    }

    public enum Bridge : byte
    {
        None, StoneArch, Viaduct, Truss, Girder, Bascule,
    }

    public const int LineBridge = 1;
    public const int LineDisused = 2;
    public const int LineMovable = 4;

    public sealed class Line
    {
        public LineKind Kind;
        public byte Flags;
        public Bridge Bridge;
        public float Width;
        public float[] Points = Array.Empty<float>();   // east/north pairs, cell-relative

        public bool IsRail => Kind is LineKind.Rail or LineKind.NarrowGauge or LineKind.RailService;
    }

    public struct Record
    {
        public ulong Id;
        public float East;       // cell-relative metres from the south-west corner
        public float North;
        public float Elevation;  // offline estimate; the runtime samples terrain
        public float Yaw;        // radians, long axis from east, counter-clockwise
        public float Length;
        public float Width;
        public float Eave;       // metres above the highest ground corner
        public Roof Roof;
        public byte Pitch;       // degrees
        public byte Archetype;
        public byte Variant;
        public byte Flags;
    }

    public sealed class Mesh
    {
        public ulong Id;
        public byte Archetype;
        public byte Variant;
        public byte Flags;
        public Roof Roof;
        public float Eave;
        public float Elevation;
        public int[] RingSizes = Array.Empty<int>();
        public float[] Points = Array.Empty<float>();  // east/north pairs, cell-relative
        public ushort[] Triangles = Array.Empty<ushort>();
    }

    public sealed class Data
    {
        public int X;
        public int Y;
        public Record[] Records = Array.Empty<Record>();
        public Mesh[] Meshes = Array.Empty<Mesh>();
        public Line[] Lines = Array.Empty<Line>();
    }

    public static Data Decode(byte[] compressed)
    {
        byte[] bytes;
        using (var input = new MemoryStream(compressed))
        using (var zlib = new ZLibStream(input, CompressionMode.Decompress))
        using (var output = new MemoryStream(compressed.Length * 4))
        {
            zlib.CopyTo(output);
            bytes = output.ToArray();
        }

        ReadOnlySpan<byte> span = bytes;
        if (span.Length < HeaderSize
            || span[0] != (byte)'I' || span[1] != (byte)'S'
            || span[2] != (byte)'S' || span[3] != (byte)'T')
        {
            throw new InvalidDataException("structure cell: bad magic");
        }

        int version = BinaryPrimitives.ReadUInt16LittleEndian(span[4..]);
        if (version != FormatVersion)
        {
            throw new InvalidDataException($"structure cell: version {version}");
        }

        var data = new Data
        {
            X = BinaryPrimitives.ReadInt32LittleEndian(span[8..]),
            Y = BinaryPrimitives.ReadInt32LittleEndian(span[12..]),
        };
        int count = (int)BinaryPrimitives.ReadUInt32LittleEndian(span[16..]);
        int meshCount = (int)BinaryPrimitives.ReadUInt32LittleEndian(span[20..]);
        int lineCount = (int)BinaryPrimitives.ReadUInt32LittleEndian(span[24..]);
        int offset = HeaderSize;
        data.Records = new Record[count];
        for (int i = 0; i < count; i++)
        {
            ReadOnlySpan<byte> r = span.Slice(offset, RecordSize);
            data.Records[i] = new Record
            {
                Id = BinaryPrimitives.ReadUInt64LittleEndian(r),
                East = BinaryPrimitives.ReadSingleLittleEndian(r[8..]),
                North = BinaryPrimitives.ReadSingleLittleEndian(r[12..]),
                Elevation = BinaryPrimitives.ReadSingleLittleEndian(r[16..]),
                Yaw = BinaryPrimitives.ReadUInt16LittleEndian(r[20..]) / 65535.0f
                    * MathF.PI,
                Length = BinaryPrimitives.ReadUInt16LittleEndian(r[22..]) / 10.0f,
                Width = BinaryPrimitives.ReadUInt16LittleEndian(r[24..]) / 10.0f,
                Eave = r[26] / 2.0f,
                Roof = (Roof)System.Math.Min((int)r[27], RoofCount - 1),
                Pitch = r[28],
                Archetype = r[29],
                Variant = r[30],
                Flags = r[31],
            };
            offset += RecordSize;
        }

        data.Meshes = new Mesh[meshCount];
        for (int i = 0; i < meshCount; i++)
        {
            ReadOnlySpan<byte> h = span.Slice(offset, MeshHeaderSize);
            var mesh = new Mesh
            {
                Id = BinaryPrimitives.ReadUInt64LittleEndian(h),
                Archetype = h[8],
                Variant = h[9],
                Flags = h[10],
                Roof = (Roof)System.Math.Min((int)h[11], RoofCount - 1),
                Eave = BinaryPrimitives.ReadSingleLittleEndian(h[12..]),
                Elevation = BinaryPrimitives.ReadSingleLittleEndian(h[16..]),
            };
            int rings = BinaryPrimitives.ReadUInt16LittleEndian(h[20..]);
            int triangles = BinaryPrimitives.ReadUInt16LittleEndian(h[22..]);
            offset += MeshHeaderSize;
            mesh.RingSizes = new int[rings];
            int points = 0;
            for (int k = 0; k < rings; k++)
            {
                mesh.RingSizes[k] = BinaryPrimitives.ReadUInt16LittleEndian(span[offset..]);
                points += mesh.RingSizes[k];
                offset += 2;
            }

            mesh.Points = new float[points * 2];
            for (int k = 0; k < points * 2; k++)
            {
                mesh.Points[k] = BinaryPrimitives.ReadSingleLittleEndian(span[offset..]);
                offset += 4;
            }

            mesh.Triangles = new ushort[triangles * 3];
            for (int k = 0; k < triangles * 3; k++)
            {
                mesh.Triangles[k] = BinaryPrimitives.ReadUInt16LittleEndian(span[offset..]);
                offset += 2;
            }

            data.Meshes[i] = mesh;
        }

        data.Lines = new Line[lineCount];
        for (int i = 0; i < lineCount; i++)
        {
            ReadOnlySpan<byte> h = span.Slice(offset, LineHeaderSize);
            var line = new Line
            {
                Kind = (LineKind)h[0],
                Flags = h[1],
                Bridge = (Bridge)System.Math.Min((int)h[2], (int)Bridge.Bascule),
                Width = BinaryPrimitives.ReadSingleLittleEndian(h[4..]),
            };
            int points = BinaryPrimitives.ReadUInt16LittleEndian(h[8..]);
            offset += LineHeaderSize;
            line.Points = new float[points * 2];
            for (int k = 0; k < points * 2; k++)
            {
                line.Points[k] = BinaryPrimitives.ReadSingleLittleEndian(span[offset..]);
                offset += 4;
            }

            data.Lines[i] = line;
        }

        if (offset != span.Length)
        {
            throw new InvalidDataException(
                $"structure cell {data.X},{data.Y}: {span.Length - offset} trailing bytes");
        }

        return data;
    }
}
