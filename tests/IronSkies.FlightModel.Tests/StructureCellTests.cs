using System;
using System.Buffers.Binary;
using System.IO;
using System.IO.Compression;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class StructureCellTests
{
    private static byte[] Compress(byte[] raw)
    {
        using var output = new MemoryStream();
        using (var zlib = new ZLibStream(output, CompressionLevel.Fastest, leaveOpen: true))
        {
            zlib.Write(raw, 0, raw.Length);
        }

        return output.ToArray();
    }

    private static byte[] BuildCellPayload(int x, int y, int recordCount, int meshCount, int lineCount)
    {
        using var ms = new MemoryStream();
        using var bw = new BinaryWriter(ms);
        bw.Write((byte)'I');
        bw.Write((byte)'S');
        bw.Write((byte)'S');
        bw.Write((byte)'T');
        bw.Write((ushort)StructureCell.FormatVersion);
        bw.Write((ushort)0);
        bw.Write(x);
        bw.Write(y);
        bw.Write((uint)recordCount);
        bw.Write((uint)meshCount);
        bw.Write((uint)lineCount);
        bw.Write((uint)0);

        for (int i = 0; i < recordCount; i++)
        {
            bw.Write((ulong)(1000 + i));
            bw.Write(10.0f + i);
            bw.Write(20.0f + i);
            bw.Write(50.0f);
            bw.Write((ushort)((i * 1234) & 0xFFFF));
            bw.Write((ushort)120);
            bw.Write((ushort)80);
            bw.Write((byte)14);
            bw.Write((byte)(i % StructureCell.RoofCount));
            bw.Write((byte)30);
            bw.Write((byte)(i % StructureCell.Archetypes.Length));
            bw.Write((byte)(i & 3));
            bw.Write((byte)StructureCell.FlagDestructible);
        }

        for (int i = 0; i < meshCount; i++)
        {
            bw.Write((ulong)(2000 + i));
            bw.Write((byte)0);
            bw.Write((byte)1);
            bw.Write((byte)StructureCell.FlagExtruded);
            bw.Write((byte)StructureCell.Roof.Flat);
            bw.Write(12.0f);
            bw.Write(42.0f);
            bw.Write((ushort)1);
            bw.Write((ushort)1);
            bw.Write((ushort)3);
            for (int p = 0; p < 6; p++)
            {
                bw.Write((float)(p + i));
            }
            bw.Write((ushort)0);
            bw.Write((ushort)1);
            bw.Write((ushort)2);
        }

        for (int i = 0; i < lineCount; i++)
        {
            bw.Write((byte)StructureCell.LineKind.Primary);
            bw.Write((byte)StructureCell.LineBridge);
            bw.Write((byte)StructureCell.Bridge.StoneArch);
            bw.Write((byte)0);
            bw.Write(8.5f);
            bw.Write((ushort)2);
            bw.Write((ushort)0);
            bw.Write(1.0f);
            bw.Write(2.0f);
            bw.Write(101.0f);
            bw.Write(102.0f);
        }

        return ms.ToArray();
    }

    private static void AssertEquivalent(StructureCell.Data expected, StructureCell.Data actual)
    {
        Assert.Equal(expected.X, actual.X);
        Assert.Equal(expected.Y, actual.Y);
        Assert.Equal(expected.Records.Length, actual.Records.Length);
        for (int i = 0; i < expected.Records.Length; i++)
        {
            Assert.Equal(expected.Records[i].Id, actual.Records[i].Id);
            Assert.Equal(expected.Records[i].East, actual.Records[i].East);
            Assert.Equal(expected.Records[i].North, actual.Records[i].North);
            Assert.Equal(expected.Records[i].Roof, actual.Records[i].Roof);
        }

        Assert.Equal(expected.Meshes.Length, actual.Meshes.Length);
        for (int i = 0; i < expected.Meshes.Length; i++)
        {
            Assert.Equal(expected.Meshes[i].Id, actual.Meshes[i].Id);
            Assert.Equal(expected.Meshes[i].RingSizes, actual.Meshes[i].RingSizes);
            Assert.Equal(expected.Meshes[i].Points, actual.Meshes[i].Points);
            Assert.Equal(expected.Meshes[i].Triangles, actual.Meshes[i].Triangles);
        }

        Assert.Equal(expected.Lines.Length, actual.Lines.Length);
        for (int i = 0; i < expected.Lines.Length; i++)
        {
            Assert.Equal(expected.Lines[i].Kind, actual.Lines[i].Kind);
            Assert.Equal(expected.Lines[i].Bridge, actual.Lines[i].Bridge);
            Assert.Equal(expected.Lines[i].Width, actual.Lines[i].Width);
            Assert.Equal(expected.Lines[i].Points, actual.Lines[i].Points);
        }
    }

    [Theory]
    [InlineData(0, 0, 0)]
    [InlineData(3, 1, 2)]
    [InlineData(250, 12, 18)] // exceeds initial 4*compressed heuristic to exercise pooled buffer growth
    public void PooledOverloadsMatchByteArrayDecode(int records, int meshes, int lines)
    {
        byte[] compressed = Compress(BuildCellPayload(-4, 17, records, meshes, lines));
        var padded = new byte[compressed.Length + 64];
        Array.Copy(compressed, padded, compressed.Length);
        padded[compressed.Length] = 0xFF;

        StructureCell.Data baseline = StructureCell.Decode(compressed);
        StructureCell.Data sliceResult = StructureCell.Decode(padded, compressed.Length);
        StructureCell.Data spanResult = StructureCell.Decode(padded.AsSpan(0, compressed.Length));

        Assert.Equal(-4, baseline.X);
        Assert.Equal(17, baseline.Y);
        Assert.Equal(records, baseline.Records.Length);
        Assert.Equal(meshes, baseline.Meshes.Length);
        Assert.Equal(lines, baseline.Lines.Length);
        AssertEquivalent(baseline, sliceResult);
        AssertEquivalent(baseline, spanResult);
    }
}
