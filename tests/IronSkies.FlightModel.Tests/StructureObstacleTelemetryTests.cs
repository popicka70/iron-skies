using System;
using System.IO;
using System.Threading;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0042 S0: synchronous obstacle-cell cache-miss telemetry.</summary>
public class StructureObstacleTelemetryTests
{
    private sealed class IdentityObstacleMapper : IObstacleCoordinateMapper
    {
        public bool TryToObstacleSpace(Vec3 callerPoint, out Vec3 obstaclePoint, out double horizontalScale)
        {
            obstaclePoint = callerPoint;
            horizontalScale = 1.0;
            return true;
        }
    }

    [Fact]
    public void SyncCellLoadCounters_TrackCacheMissesAndStayZeroWhenPrewarmed()
    {
        string tempRoot = Path.Combine(
            Path.GetTempPath(), $"iron-skies-obs-tel-{Guid.NewGuid():N}");
        string bundleDir = Path.Combine(tempRoot, "test-region", "structures");
        Directory.CreateDirectory(bundleDir);
        try
        {
            string fixtureBin = Path.Combine(
                AppContext.BaseDirectory, "structures", "obstacle-fixture.bin");
            File.Copy(fixtureBin, Path.Combine(bundleDir, "c_0_0.bin"));
            File.Copy(fixtureBin, Path.Combine(bundleDir, "c_1_0.bin"));

            File.WriteAllText(Path.Combine(bundleDir, "manifest.json"), """
                {
                  "version": 2,
                  "cellSizeMeters": 2000.0,
                  "registry": ["test-region"],
                  "cells": [
                    { "x": 0, "y": 0, "file": "c_0_0.bin" },
                    { "x": 1, "y": 0, "file": "c_1_0.bin" }
                  ]
                }
                """);

            using StructureObstacleField syncField = StructureObstacleField.Discover(
                tempRoot, FlatGround.Instance)!;
            Assert.NotNull(syncField);
            Assert.Equal(0L, syncField.SyncCellLoadCount);
            Assert.Equal(0.0, syncField.SyncCellLoadTotalMs);

            // Synchronous cache miss increments count and elapsed time once.
            _ = syncField.Intersects(new Vec3(100.0, 200.0, 10.0));
            Assert.Equal(1L, syncField.SyncCellLoadCount);
            Assert.True(syncField.SyncCellLoadTotalMs > 0.0);

            // Cache hit does not increment count.
            _ = syncField.Intersects(new Vec3(120.0, 200.0, 10.0));
            Assert.Equal(1L, syncField.SyncCellLoadCount);

            // Projected wrapper forwards underlying counters.
            var projected = new FrameProjectedObstacleField(syncField, new IdentityObstacleMapper());
            Assert.Equal(1L, projected.SyncCellLoadCount);
            Assert.Equal(syncField.SyncCellLoadTotalMs, projected.SyncCellLoadTotalMs);

            // Background prewarm followed by DrainPrewarmed leaves SyncCellLoadCount at zero.
            using StructureObstacleField asyncField = StructureObstacleField.Discover(
                tempRoot, FlatGround.Instance)!;
            asyncField.QueuePrewarm(1000.0, 200.0, 2500.0);
            DateTime deadline = DateTime.UtcNow.AddSeconds(5);
            while (asyncField.LoadedCells < 2 && DateTime.UtcNow < deadline)
            {
                asyncField.DrainPrewarmed();
                Thread.Sleep(5);
            }

            Assert.Equal(2, asyncField.LoadedCells);
            Assert.Equal(0L, asyncField.SyncCellLoadCount);
            _ = asyncField.Intersects(new Vec3(2100.0, 200.0, 10.0));
            Assert.Equal(0L, asyncField.SyncCellLoadCount);
        }
        finally
        {
            try
            {
                Directory.Delete(tempRoot, recursive: true);
            }
            catch
            {
                // Best-effort cleanup of temp fixture directory.
            }
        }
    }
}
