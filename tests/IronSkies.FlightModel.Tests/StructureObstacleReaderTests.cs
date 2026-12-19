using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Text;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class StructureObstacleReaderTests
{
    private sealed class FlatGround : IGroundSurface
    {
        public static readonly FlatGround Instance = new();
        public double HeightAt(double east, double north) => 0.0;
        public Vec3 NormalAt(double east, double north) => new(0.0, 0.0, 1.0);
        public double RollingResistanceAt(double east, double north) => 0.02;
    }

    private static byte[] EncodeSingleBuildingCell(
        int cellX, int cellY, float east, float north, float lengthM, float widthM, float eaveM)
    {
        using var raw = new MemoryStream();
        using (var bw = new BinaryWriter(raw, Encoding.UTF8, leaveOpen: true))
        {
            bw.Write((byte)'I');
            bw.Write((byte)'S');
            bw.Write((byte)'S');
            bw.Write((byte)'T');
            bw.Write((ushort)StructureCell.FormatVersion);
            bw.Write((ushort)0);
            bw.Write(cellX);
            bw.Write(cellY);
            bw.Write((uint)1); // recordCount
            bw.Write((uint)0); // meshCount
            bw.Write((uint)0); // lineCount
            bw.Write((uint)0); // reserved

            bw.Write(42UL);
            bw.Write(east);
            bw.Write(north);
            bw.Write(0.0f);
            bw.Write((ushort)0); // yaw
            bw.Write((ushort)System.Math.Round(lengthM * 10.0f));
            bw.Write((ushort)System.Math.Round(widthM * 10.0f));
            bw.Write((byte)System.Math.Round(eaveM * 2.0f));
            bw.Write((byte)StructureCell.Roof.Gable);
            bw.Write((byte)30);
            bw.Write((byte)0);
            bw.Write((byte)0);
            bw.Write((byte)StructureCell.FlagDestructible);
        }

        using var compressed = new MemoryStream();
        using (var zlib = new ZLibStream(compressed, CompressionLevel.Fastest, leaveOpen: true))
        {
            byte[] rawBytes = raw.ToArray();
            zlib.Write(rawBytes, 0, rawBytes.Length);
        }

        return compressed.ToArray();
    }

    [Fact]
    public void CombineRegionPath_PreservesForwardSlashesForVirtualUris()
    {
        Assert.Equal(
            "res://assets/terrain/normandy-1944/structures/cells/c_0_0.bin",
            StructureObstacleField.CombineRegionPath(
                "res://assets/terrain/normandy-1944/structures/",
                @"cells\c_0_0.bin"));

        Assert.Equal(
            "user://terrain/paris-1944/structures/landmarks.json",
            StructureObstacleField.CombineRegionPath(
                "user://terrain/paris-1944/structures",
                "landmarks.json"));
    }

    [Fact]
    public void FromPreloaded_WithVirtualFileReader_LoadsCellsAndLandmarksWithoutFilesystem()
    {
        const string landmarksJson = """
            {
              "version": 1,
              "landmarks": [
                {
                  "id": "pck-tower",
                  "kind": "tower",
                  "style": "masonry",
                  "height_m": 60.0,
                  "centre": [500.0, 500.0],
                  "ring": [[495.0, 495.0], [505.0, 495.0], [505.0, 505.0], [495.0, 505.0]]
                }
              ]
            }
            """;

        var virtualFiles = new Dictionary<string, byte[]>(StringComparer.Ordinal)
        {
            ["res://assets/terrain/pck-region/structures/cells/c_0_0.bin"] =
                EncodeSingleBuildingCell(0, 0, east: 100.0f, north: 100.0f, lengthM: 20.0f, widthM: 10.0f, eaveM: 8.0f),
            ["res://assets/terrain/pck-region/structures/landmarks.json"] =
                Encoding.UTF8.GetBytes(landmarksJson),
        };

        var builder = new CompactStructureCatalog.Builder(isBlock: false);
        builder.Add(StructureObstacleField.MakeKey(0, 0), 0, 0, 0, "cells/c_0_0.bin");
        var regions = new[]
        {
            new StructureObstacleField.PreloadedRegion
            {
                Id = "pck-region",
                Directory = "res://assets/terrain/pck-region/structures",
                CellSizeMeters = 2000.0,
                Registry = new List<string> { "pck-region" },
            },
        };

        using StructureObstacleField? field = StructureObstacleField.FromPreloaded(
            regions,
            builder.Build(),
            FlatGround.Instance,
            fileReader: path => virtualFiles.TryGetValue(path, out byte[]? bytes) ? bytes : null);

        Assert.NotNull(field);
        Assert.Equal(1, field!.LandmarkCount);
        Assert.True(field.Intersects(new Vec3(100.0, 100.0, 4.0)));
        Assert.False(field.Intersects(new Vec3(100.0, 100.0, 25.0)));
        Assert.True(field.Intersects(new Vec3(500.0, 500.0, 30.0)));
        Assert.False(field.Intersects(new Vec3(500.0, 500.0, 75.0)));
    }
}
