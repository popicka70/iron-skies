using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Runtime;
using System.Text;
using System.Text.Json;
using Godot;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Input;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Mission;
using IronSkies.FlightModel.Replay;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    /// <summary>
    /// One JSONL sample per second when <c>--telemetry</c> is set. The fields are the
    /// numbers the CI budget checker and nightly runs care about: frame time, hitches,
    /// resident terrain/OSM memory and the current flight state.
    /// </summary>
    private double GcPauseSinceLastSample()
    {
        TimeSpan total = GC.GetTotalPauseDuration();
        double pause = (total - _telemetryGcPause).TotalMilliseconds;
        _telemetryGcPause = total;
        return pause;
    }

    /// <summary>
    /// Starts the per-sample deltas at the end of loading, so the first sample does
    /// not report JIT/startup allocations and collections as if they happened in the
    /// first second of flight.
    /// </summary>
    private void ResetTelemetryCounters()
    {
        _telemetryGcPause = GC.GetTotalPauseDuration();
        _telemetryAllocatedBytes = GC.GetTotalAllocatedBytes(true);
        _telemetryGen0 = GC.CollectionCount(0);
        _telemetryGen1 = GC.CollectionCount(1);
        _telemetryGen2 = GC.CollectionCount(2);
        _telemetryTimer = 0.0;
    }

    /// <summary>
    /// Process-wide managed allocation and collection counts since the previous
    /// sample. The allocation rate is what drives the gen0/gen1 pauses that
    /// <c>gcPauseMs</c> records; keeping both in one place makes the audit
    /// self-checking (spec 0009 remaining work 8).
    /// </summary>
    private (double AllocMb, int Gen0, int Gen1, int Gen2) AllocationSinceLastSample()
    {
        long allocated = GC.GetTotalAllocatedBytes(true);
        double megabytes = (allocated - _telemetryAllocatedBytes) / 1048576.0;
        _telemetryAllocatedBytes = allocated;
        int gen0 = GC.CollectionCount(0);
        int gen1 = GC.CollectionCount(1);
        int gen2 = GC.CollectionCount(2);
        int delta0 = gen0 - _telemetryGen0;
        int delta1 = gen1 - _telemetryGen1;
        int delta2 = gen2 - _telemetryGen2;
        _telemetryGen0 = gen0;
        _telemetryGen1 = gen1;
        _telemetryGen2 = gen2;
        return (megabytes, delta0, delta1, delta2);
    }

    private void EmitTelemetry(double delta)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("telemetry");
        if (!_telemetryEnabled)
        {
            return;
        }

        _telemetryTimer += delta;
        if (_telemetryTimer < 1.0)
        {
            return;
        }

        _telemetryTimer = 0.0;
        (double allocMb, int gen0, int gen1, int gen2) = AllocationSinceLastSample();
        double gcPauseMs = GcPauseSinceLastSample();
        double detailMb = _patchManager?.ResidentDetailMegabytes ?? 0.0;
        double patchMb = _patchManager?.ResidentHeightmapMegabytes ?? 0.0;
        double osmMb = _osm?.ResidentMegabytes ?? 0.0;
        double ground = _ground.HeightAt(_sim.State.Position.X, _sim.State.Position.Y);
        var sample = new Dictionary<string, object>
        {
            ["tick"] = _tick,
            ["fps"] = Math.Round(Engine.GetFramesPerSecond(), 1),
            ["frameMs"] = Math.Round(delta * 1000.0, 2),
            ["hitches"] = _terrain.HitchCount,
            ["worstFrameMs"] = Math.Round(_terrain.WorstFrameMilliseconds, 1),
            ["focusWorstMs"] = Math.Round(
                _terrain.WorstFocusUpdateMilliseconds, 1),
            ["detailTiles"] = _patchManager?.ResidentDetailTileCount ?? 0,
            ["detailMb"] = Math.Round(detailMb, 1),
            ["patches"] = _patchManager?.ResidentPatchCount ?? 0,
            ["patchMb"] = Math.Round(patchMb, 1),
            ["osmTiles"] = _osm?.ResidentTiles ?? 0,
            ["osmMb"] = Math.Round(osmMb, 1),
            ["forestTiles"] = _forests?.ResidentTiles ?? 0,
            ["forestNear"] = _forests?.NearInstances ?? 0,
            ["forestMid"] = _forests?.MidInstances ?? 0,
            ["forestPending"] = _forests?.PendingCount ?? 0,
            ["forestMb"] = Math.Round(_forests?.ResidentMegabytes ?? 0.0, 1),
            ["forestBuildWorstMs"] = Math.Round(
                _forests?.WorstBuildMilliseconds ?? 0.0, 2),
            ["forestBuildAvgMs"] = Math.Round(
                _forests?.AverageBuildMilliseconds ?? 0.0, 2),
            ["forestWorkFrames"] = _forests?.WorkFrames ?? 0,
            ["structCells"] = _structures?.ResidentCells ?? 0,
            ["structBlocks"] = _structures?.ResidentBlocks ?? 0,
            ["structInstances"] = _structures?.ResidentInstances ?? 0,
            ["structGeoms"] = _structures?.ResidentGeometryInstances ?? 0,
            ["structTris"] = (_structures?.ResidentTrianglesInstanced ?? 0)
                + (_structures?.ResidentTrianglesBaked ?? 0)
                + (_structures?.ResidentTrianglesNetwork ?? 0),
            ["structTrisInstanced"] = _structures?.ResidentTrianglesInstanced ?? 0,
            ["structTrisBaked"] = _structures?.ResidentTrianglesBaked ?? 0,
            ["structTrisNetwork"] = _structures?.ResidentTrianglesNetwork ?? 0,
            ["structPending"] = _structures?.PendingCount ?? 0,
            ["structMb"] = Math.Round(_structures?.ResidentMegabytes ?? 0.0, 1),
            ["structCommitWorstMs"] = Math.Round(_structures?.WorstCommitMilliseconds ?? 0.0, 2),
            ["structCommitAvgMs"] = Math.Round(
                _structures?.AverageCommitMilliseconds ?? 0.0, 2),
            ["structWorkFrames"] = _structures?.WorkFrames ?? 0,
            // Runtime GC pause time during this sample (all threads stop). Global
            // pauses of 12-25 ms exist even with --no-structures (spec 0009 16c).
            ["gcPauseMs"] = Math.Round(gcPauseMs, 1),
            // Managed allocation rate and collection counts since the previous
            // sample; gc0/gc1/gc2 are deltas, not cumulative counts.
            ["allocMB"] = Math.Round(allocMb, 2),
            ["gc0"] = gen0,
            ["gc1"] = gen1,
            ["gc2"] = gen2,
            ["totalMb"] = Math.Round(detailMb + patchMb + osmMb, 1),
            // Renderer cost, for the aircraft LOD/perf pass (spec 0002 step 5).
            ["drawCalls"] = RenderingServer.GetRenderingInfo(
                RenderingServer.RenderingInfo.TotalDrawCallsInFrame),
            ["primitives"] = RenderingServer.GetRenderingInfo(
                RenderingServer.RenderingInfo.TotalPrimitivesInFrame),
            ["objects"] = RenderingServer.GetRenderingInfo(
                RenderingServer.RenderingInfo.TotalObjectsInFrame),
            ["videoMemMb"] = Math.Round(
                RenderingServer.GetRenderingInfo(
                    RenderingServer.RenderingInfo.VideoMemUsed) / 1048576.0, 1),
            ["textureMemMb"] = Math.Round(
                RenderingServer.GetRenderingInfo(
                    RenderingServer.RenderingInfo.TextureMemUsed) / 1048576.0, 1),
            ["east"] = Math.Round(_sim.State.Position.X, 1),
            ["north"] = Math.Round(_sim.State.Position.Y, 1),
            ["altitude"] = Math.Round(_sim.State.AltitudeMeters, 1),
            ["agl"] = Math.Round(_sim.State.AltitudeMeters - ground, 1),
            // Far terrain / view range (spec 0015).
            ["viewOuterKm"] = Math.Round(_terrain.OuterViewMeters / 1000.0, 1),
            ["farPlaneKm"] = Math.Round(_camera.Far / 1000.0, 1),
            ["farVerts"] = _terrain.FarTerrain?.VertexCount ?? 0,
            ["farTris"] = _terrain.FarTerrain?.TriangleCount ?? 0,
            ["farSampleMs"] = Math.Round(
                _terrain.FarTerrain?.LastSampleMilliseconds ?? 0.0, 1),
            ["farBuildMs"] = Math.Round(
                _terrain.FarTerrain?.LastBuildMilliseconds ?? 0.0, 1),
            ["farMb"] = Math.Round(_terrain.FarTerrain?.ResidentMegabytes ?? 0.0, 2),
            ["farRebuilds"] = _terrain.FarTerrain?.RebuildCount ?? 0,
            ["speedMs"] = Math.Round(_sim.Telemetry.SpeedMs, 1),
        };
        if (_globeFlight is { } flight)
            GlobeTelemetrySample.AddTo(sample, flight, _renderOrigin.Epoch);
        GD.Print("[telemetry] " + JsonSerializer.Serialize(sample));
    }

    private bool TryLoadStructuresPaths(string path, out string error)
    {
        try
        {
            string resolved = path;
            if (!System.IO.File.Exists(resolved))
            {
                // Godot may run with the project directory as CWD; the gate writes
                // paths.json in the repository root next to game/.
                string projectRoot = System.IO.Path.GetFullPath(
                    System.IO.Path.Combine(ProjectSettings.GlobalizePath("res://"), ".."));
                string candidate = System.IO.Path.GetFullPath(
                    System.IO.Path.Combine(projectRoot, path));
                if (System.IO.File.Exists(candidate))
                {
                    resolved = candidate;
                }
            }

            string text = System.IO.File.ReadAllText(resolved);
            using JsonDocument document = JsonDocument.Parse(text);
            JsonElement root = document.RootElement;
            string theatre = root.TryGetProperty("theatre", out JsonElement theatreElement)
                ? theatreElement.GetString() ?? "" : "";
            double agl = root.TryGetProperty("agl_m", out JsonElement aglElement)
                ? aglElement.GetDouble() : 150.0;
            double speed = root.TryGetProperty("speed_ms", out JsonElement speedElement)
                ? speedElement.GetDouble() : 120.0;
            if (agl <= 5.0 || speed <= 10.0)
            {
                error = $"invalid agl/speed ({agl}, {speed})";
                return false;
            }

            var paths = new List<StructuresFlightPath>();
            foreach (JsonElement entry in root.GetProperty("paths").EnumerateArray())
            {
                string name = entry.GetProperty("name").GetString() ?? "path";
                var points = new List<(double East, double North)>();
                foreach (JsonElement point in entry.GetProperty("points").EnumerateArray())
                {
                    if (point.GetArrayLength() < 2)
                    {
                        error = $"{name}: point needs [east, north]";
                        return false;
                    }

                    points.Add((point[0].GetDouble(), point[1].GetDouble()));
                }

                try
                {
                    paths.Add(StructuresFlightPath.Create(name, points));
                }
                catch (ArgumentException argumentError)
                {
                    error = argumentError.Message;
                    return false;
                }
            }

            if (paths.Count == 0)
            {
                error = "path file has no paths";
                return false;
            }

            _structuresPaths.Clear();
            _structuresPaths.AddRange(paths);
            _structuresAgl = agl;
            _structuresSpeed = speed;
            GD.Print($"[structures-test] loaded {paths.Count} paths "
                + $"theatre={theatre} agl={agl:F0} m speed={speed:F0} m/s");
            error = "";
            return true;
        }
        catch (Exception exception)
        {
            error = $"could not read {path}: {exception.Message}";
            return false;
        }
    }

    private void ConfigureTraversalPath()
    {
        double targetMeters = _traversalKm * 1000.0;
        var points = new List<(double East, double North)>();
        if (_globe || _heightmap.HalfExtent >= 100_000.0)
        {
            const double startEast = -20_000.0;
            const double startNorth = -8_000.0;
            points.Add((startEast, startNorth));
            points.Add((startEast + targetMeters + 1_500.0, startNorth));
        }
        else
        {
            double maxCoord = System.Math.Max(2_000.0, _heightmap.HalfExtent - 3_000.0);
            double southNorth = -System.Math.Min(14_000.0, maxCoord);
            double midNorth = -System.Math.Min(2_000.0, maxCoord * 0.25);
            double westEast = -maxCoord;
            double eastEast = maxCoord;
            (double East, double North)[] loop =
            {
                (westEast, southNorth),
                (eastEast, southNorth),
                (eastEast, midNorth),
                (westEast, midNorth),
            };
            points.Add(loop[0]);
            double accumulated = 0.0;
            int idx = 1;
            while (accumulated < targetMeters + 1_500.0)
            {
                (double East, double North) prev = points[^1];
                (double East, double North) next = loop[idx % loop.Length];
                double dx = next.East - prev.East;
                double dy = next.North - prev.North;
                accumulated += System.Math.Sqrt(dx * dx + dy * dy);
                points.Add(next);
                idx++;
            }
        }

        _structuresPaths.Clear();
        _structuresPaths.Add(StructuresFlightPath.Create("traversal-corridor", points));
        _structuresTest = true;
        _structuresAgl = _traversalAgl;
        _structuresSpeed = _traversalSpeed;
        GD.Print($"[traversal] configured {_traversalKm:F1} km corridor "
            + $"theatre={_heightmap.Meta.Id} globe={_globe} agl={_traversalAgl:F0} m speed={_traversalSpeed:F0} m/s");
    }

    private const int FrameDumpGpuFrames = 120;
    private const int FrameDumpGpuSettleFrames = 60;
    private readonly List<double> _frameDumpGpuMs = new(FrameDumpGpuFrames);

    /// <summary>
    /// Spec 0037 diagnostic: saves <c>--frame-dump-count</c> consecutive frames as PNG after
    /// <c>--frame-dump-start</c> flight frames. The warm-up frames sleep so asynchronous
    /// streaming settles in wall time while the fixed-step camera path stays identical.
    /// </summary>
    private void OnFrameDumpPostDraw()
    {
        if (_frameDumpDir is null || _tick <= 0 || _quitAfterInit)
        {
            return;
        }

        _frameDumpIndex++;
        if (_frameDumpIndex <= _frameDumpStart)
        {
            Rid viewport = GetViewport().GetViewportRid();
            if (_frameDumpIndex == 1)
            {
                DisplayServer.WindowSetVsyncMode(DisplayServer.VSyncMode.Disabled);
                RenderingServer.ViewportSetMeasureRenderTime(viewport, true);
            }
            // The last frames run at full speed: a GPU that waits lowers its clock and reads too slow.
            int left = _frameDumpStart - _frameDumpIndex;
            if (left >= FrameDumpGpuFrames + FrameDumpGpuSettleFrames)
            {
                OS.DelayMsec(20);
            }
            else if (left < FrameDumpGpuFrames)
            {
                _frameDumpGpuMs.Add(RenderingServer.ViewportGetMeasuredRenderTimeGpu(viewport));
            }
            return;
        }

        int n = _frameDumpIndex - _frameDumpStart;
        if (n == 1)
        {
            _frameDumpFirstTick = _tick;
        }
        if (_renderOrigin.Epoch != _frameDumpOriginEpoch)
        {
            if (n > 1)
            {
                GD.Print(FormattableString.Invariant(
                    $"[frame-dump] render-origin rebase before frame {n} (epoch {_renderOrigin.Epoch})"));
            }
            _frameDumpOriginEpoch = _renderOrigin.Epoch;
        }
        Image image = GetViewport().GetTexture().GetImage();
        Error error = image.SavePng(System.IO.Path.Combine(
            _frameDumpDir, string.Format(CultureInfo.InvariantCulture, "f{0:D4}.png", n)));
        if (error != Error.Ok)
        {
            GD.PushError($"Frame dump failed: {error}");
        }
        if (n >= _frameDumpCount || error != Error.Ok)
        {
            GD.Print(FormattableString.Invariant(
                $"[frame-dump] frames={n} size={image.GetWidth()}x{image.GetHeight()} firstTick={_frameDumpFirstTick} lastTick={_tick} dir={_frameDumpDir}"));
            if (_frameDumpGpuMs.Count > 0)
            {
                _frameDumpGpuMs.Sort();
                GD.Print(FormattableString.Invariant(
                    $"[frame-dump] gpu_ms p50={_frameDumpGpuMs[_frameDumpGpuMs.Count / 2]:F2} p95={_frameDumpGpuMs[_frameDumpGpuMs.Count * 95 / 100]:F2} frames={_frameDumpGpuMs.Count}"));
            }
            _quitAfterInit = true;
            GetTree().Quit(error == Error.Ok ? 0 : 1);
        }
    }

    private async void CaptureScreenshot(string path, bool quit = true)
    {
        await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
        Image image = GetViewport().GetTexture().GetImage();
        Error error = (path.EndsWith(".jpg", StringComparison.OrdinalIgnoreCase)
            || path.EndsWith(".jpeg", StringComparison.OrdinalIgnoreCase))
            ? image.SaveJpg(path, 0.90f)
            : image.SavePng(path);
        if (error != Error.Ok)
        {
            GD.PushError($"Screenshot failed: {error}");
        }
        else
        {
            if (_demoCockpitImpulseMode != CockpitCameraImpulseDemoMode.None)
            {
                CockpitCameraImpulseSample s = _cockpitImpulseModel.Current;
                GD.Print(string.Create(
                    CultureInfo.InvariantCulture,
                    $"[cockpit-impulse-demo] mode={_demoCockpitImpulseMode} active={s.Active} eye=({s.EyeOffsetRightM * 1000.0f:F2},{s.EyeOffsetUpM * 1000.0f:F2},{s.EyeOffsetFwdM * 1000.0f:F2})mm rot=({s.PitchOffsetDeg:F3},{s.RollOffsetDeg:F3},{s.YawOffsetDeg:F3})deg"));
            }
            GD.Print($"Screenshot written to {path}");
        }

        if (quit)
        {
            PrintGlobeProfile();
            GetTree().Quit();
        }
    }

    /// <summary>
    /// --lod-pair: the normal frame, then the same frozen frame with the structure LOD
    /// debug tint (<c>&lt;name&gt;-lod.png</c>), for tools/check_lod_continuity.py. The tree is
    /// paused between the two so camera and dither are pixel-identical.
    /// </summary>
    private async void CaptureLodPair(string path, bool forest = false)
    {
        await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
        Image normal = GetViewport().GetTexture().GetImage();
        GetTree().Paused = true;
        if (forest)
            _forests.SetLodDebug(true);
        else
            _structures.SetLodDebug(true);
        for (int i = 0; i < 3; i++)
            await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
        Image tinted = GetViewport().GetTexture().GetImage();
        string debugPath = System.IO.Path.ChangeExtension(path, null) + "-lod.png";
        Error a = normal.SavePng(path);
        Error b = tinted.SavePng(debugPath);
        if (a != Error.Ok || b != Error.Ok)
            GD.PushError($"LOD pair screenshot failed: {a} / {b}");
        else
            GD.Print($"LOD pair written to {path} and {debugPath}");
        GetTree().Quit();
    }

    private void PrintGlobeProfile()
    {
        PerfTrace.PrintGlobeStages();
        if (_globeProfileFrames is not { Count: > 0 } frames)
            return;
        int cells = _structures.CellLoadSamples.Count;
        string cellTimes = cells > 0 ?
            $"load={Percentiles(_structures.CellLoadSamples)} commit={Percentiles(_structures.CellCommitSamples)}"
            : "no completed cell jobs";
        GD.Print(FormattableString.Invariant(
            $"[globe-profile] elapsed={_quitAfterElapsed:F3}s vsync={DisplayServer.WindowGetVsyncMode()} maxFps={Engine.MaxFps} frame samples={frames.Count} frame={Percentiles(frames)} cell jobs={cells} {cellTimes}"));

        static string Percentiles(List<double> samples)
        {
            samples.Sort();
            double At(double p) => samples[(int)Math.Ceiling(p * samples.Count) - 1];
            return FormattableString.Invariant($"{At(0.50):F3}/{At(0.95):F3}/{At(0.99):F3}ms");
        }
    }

    /// <summary>
    /// Spec 0038 pacing trace: the drawn player-aircraft and camera poses (absolute, so render
    /// origin rebases cancel), the view direction relative to the airframe, head-tracking
    /// packets and streaming queue depths. Called once per frame at the end of the idle pass.
    /// </summary>
    private void FillPacingSample(ref PacingWorldSample sample)
    {
        Transform3D aircraft = _aircraft.GlobalTransform;
        Transform3D camera = _camera.GlobalTransform;
        sample.Tick = _tick;
        sample.AircraftAbs = SimBridge.ToSim(aircraft.Origin, _renderOrigin);
        sample.CameraAbs = SimBridge.ToSim(camera.Origin, _renderOrigin);
        sample.Velocity = _sim.State.VelocityEnu;
        Vector3 look = aircraft.Basis.Orthonormalized().Transposed() * -camera.Basis.Z;
        sample.ViewYawDeg = Mathf.RadToDeg(Math.Atan2(-look.X, -look.Z));
        sample.ViewPitchDeg = Mathf.RadToDeg(Math.Asin(Math.Clamp(look.Y, -1.0f, 1.0f)));
        sample.HtPacketsTotal = _headTrackingReceiver.PacketsReceived;
        sample.HtAgeMs = _headTrackingReceiver.TryCopyLatestSample(out HeadTrackingRawSample head)
            ? (OpenTrackUdpReceiver.GetTimestampSeconds() - head.TimestampSeconds) * 1000.0
            : -1.0;
        sample.PendChunks = _terrain.PendingChunkCount;
        sample.PendStruct = _structures.PendingCount;
        sample.PendForest = _forests.PendingCount;
        sample.PendWater = _terrain.PendingWaterCount;
        sample.OriginEpoch = _renderOrigin.Epoch;
        if (_obstacles is StructureObstacleField obstacleField)
        {
            sample.ObsLoadsTotal = obstacleField.SyncCellLoadCount;
            sample.ObsLoadTotalMs = obstacleField.SyncCellLoadTotalMs;
        }
        else if (_obstacles is FrameProjectedObstacleField projectedField)
        {
            sample.ObsLoadsTotal = projectedField.SyncCellLoadCount;
            sample.ObsLoadTotalMs = projectedField.SyncCellLoadTotalMs;
        }
        else
        {
            sample.ObsLoadsTotal = 0;
            sample.ObsLoadTotalMs = 0.0;
        }
    }

    private const double AllocProbeWarmupSeconds = 3.0;
    private bool _allocProbe;
    private double _allocProbeSeconds = 5.0;
    private double _allocProbeMaxBytes = -1.0;
    private double _allocProbeMaxSimBytes = -1.0;
    private bool _allocProbeRecording;
    private long _allocProbeWarmupStartTs;
    private long _allocProbeMeasureStartTs;
    private long _allocProbePrevEndBytes;
    private int _allocProbeStartGc0;
    private int _allocProbeStartGc1;
    private int _allocProbeStartGc2;
    private long _allocProbeFrames;
    private long _allocProbeTotalBytes;
    private long _allocProbeMaxFrameBytes;
    private long _allocProbePhysicsBytes;
    private long _allocProbeVisualsBytes;
    private long _allocProbeStreamersBytes;
    private long _allocProbeCombatBytes;
    private long _allocProbeHudBytes;
    private long _allocProbeOtherBytes;
    private long _allocProbeFramePhysicsAllBytes;
    private long _allocProbeFramePhysicsCombatBytes;
    private long _allocProbeFrameVisualAllBytes;
    private long _allocProbeFrameVisualCombatBytes;
    private long _allocProbeFrameStreamersBytes;
    private long _allocProbeFrameHudBytes;

    private void BeginAllocProbeFrame()
    {
        if (_allocProbeWarmupStartTs == 0L)
        {
            _allocProbeWarmupStartTs = Stopwatch.GetTimestamp();
            return;
        }

        if (!_allocProbeRecording)
        {
            double warmupElapsed = Stopwatch.GetElapsedTime(_allocProbeWarmupStartTs).TotalSeconds;
            if (warmupElapsed < AllocProbeWarmupSeconds)
            {
                return;
            }

            _allocProbeRecording = true;
            _allocProbeMeasureStartTs = Stopwatch.GetTimestamp();
            _allocProbeStartGc0 = GC.CollectionCount(0);
            _allocProbeStartGc1 = GC.CollectionCount(1);
            _allocProbeStartGc2 = GC.CollectionCount(2);
            _allocProbePrevEndBytes = GC.GetAllocatedBytesForCurrentThread();
        }

        _allocProbeFramePhysicsAllBytes = 0L;
        _allocProbeFramePhysicsCombatBytes = 0L;
        _allocProbeFrameVisualAllBytes = 0L;
        _allocProbeFrameVisualCombatBytes = 0L;
        _allocProbeFrameStreamersBytes = 0L;
        _allocProbeFrameHudBytes = 0L;
    }

    private void EndAllocProbeFrame()
    {
        if (!_allocProbeRecording)
        {
            return;
        }

        long endBytes = GC.GetAllocatedBytesForCurrentThread();
        long frameTotal = System.Math.Max(0L, endBytes - _allocProbePrevEndBytes);
        long physicsNet = System.Math.Max(0L, _allocProbeFramePhysicsAllBytes - _allocProbeFramePhysicsCombatBytes);
        long combatTotal = _allocProbeFramePhysicsCombatBytes + _allocProbeFrameVisualCombatBytes;
        long visualsNet = System.Math.Max(0L, _allocProbeFrameVisualAllBytes - _allocProbeFrameVisualCombatBytes);
        long accounted = physicsNet + combatTotal + visualsNet + _allocProbeFrameStreamersBytes + _allocProbeFrameHudBytes;
        long other = System.Math.Max(0L, frameTotal - accounted);

        _allocProbeFrames++;
        _allocProbeTotalBytes += frameTotal;
        if (frameTotal > _allocProbeMaxFrameBytes)
        {
            _allocProbeMaxFrameBytes = frameTotal;
        }
        _allocProbePhysicsBytes += physicsNet;
        _allocProbeVisualsBytes += visualsNet;
        _allocProbeStreamersBytes += _allocProbeFrameStreamersBytes;
        _allocProbeCombatBytes += combatTotal;
        _allocProbeHudBytes += _allocProbeFrameHudBytes;
        _allocProbeOtherBytes += other;

        if (Stopwatch.GetElapsedTime(_allocProbeMeasureStartTs).TotalSeconds >= _allocProbeSeconds)
        {
            double invFrames = 1.0 / System.Math.Max(1L, _allocProbeFrames);
            double avgB = _allocProbeTotalBytes * invFrames;
            double simCombatB = (_allocProbePhysicsBytes + _allocProbeCombatBytes) * invFrames;
            int gc0 = GC.CollectionCount(0) - _allocProbeStartGc0;
            int gc1 = GC.CollectionCount(1) - _allocProbeStartGc1;
            int gc2 = GC.CollectionCount(2) - _allocProbeStartGc2;
            GD.Print(FormattableString.Invariant(
                $"[alloc-probe] frames={_allocProbeFrames} avg_b_per_frame={avgB:F1} max_b_per_frame={_allocProbeMaxFrameBytes} physics={_allocProbePhysicsBytes * invFrames:F1} visuals={_allocProbeVisualsBytes * invFrames:F1} streamers={_allocProbeStreamersBytes * invFrames:F1} combat={_allocProbeCombatBytes * invFrames:F1} hud={_allocProbeHudBytes * invFrames:F1} other={_allocProbeOtherBytes * invFrames:F1} gc0={gc0} gc1={gc1} gc2={gc2}"));
            bool failed = (_allocProbeMaxBytes >= 0.0 && avgB > _allocProbeMaxBytes)
                || (_allocProbeMaxSimBytes >= 0.0 && (simCombatB > _allocProbeMaxSimBytes || gc0 > 0 || gc1 > 0 || gc2 > 0));
            _allocProbeRecording = false;
            _quitAfterInit = true;
            GetTree().Quit(failed ? 1 : 0);
            return;
        }

        _allocProbePrevEndBytes = GC.GetAllocatedBytesForCurrentThread();
    }

    private void RunMarshalProbeIfRequested()
    {
        if (!HasUserFlag("--marshal-probe"))
        {
            return;
        }

        const int smallInstances = 64;
        const int largeInstances = 4096;
        const int itersSmall = 2000;
        const int itersLarge = 200;
        const int itersXform = 10000;

        var mesh = new QuadMesh();
        var mmSmall = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = smallInstances,
            VisibleInstanceCount = smallInstances,
            Mesh = mesh,
        };
        var mmLarge = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = largeInstances,
            VisibleInstanceCount = largeInstances,
            Mesh = mesh,
        };
        var smallBuf = new float[smallInstances * 20];
        var largeBuf = new float[largeInstances * 20];
        var node = new Node3D();
        AddChild(node);
        Transform3D xform = Transform3D.Identity;

        // Warm JIT
        mmSmall.Buffer = smallBuf;
        mmLarge.Buffer = largeBuf;
        node.GlobalTransform = xform;

        long t0 = Stopwatch.GetTimestamp();
        for (int i = 0; i < itersSmall; i++)
        {
            smallBuf[0] = 1.0f + (i & 1) * 0.001f;
            mmSmall.Buffer = smallBuf;
        }
        double smallUs = Stopwatch.GetElapsedTime(t0).TotalMilliseconds * 1000.0 / itersSmall;

        long t1 = Stopwatch.GetTimestamp();
        for (int i = 0; i < itersLarge; i++)
        {
            largeBuf[0] = 1.0f + (i & 1) * 0.001f;
            mmLarge.Buffer = largeBuf;
        }
        double largeUs = Stopwatch.GetElapsedTime(t1).TotalMilliseconds * 1000.0 / itersLarge;

        long t2 = Stopwatch.GetTimestamp();
        for (int i = 0; i < itersXform; i++)
        {
            xform.Origin = new Vector3(i * 0.01f, 0.0f, 0.0f);
            node.GlobalTransform = xform;
        }
        double xformUs = Stopwatch.GetElapsedTime(t2).TotalMilliseconds * 1000.0 / itersXform;

        node.QueueFree();
        GD.Print(FormattableString.Invariant(
            $"[marshal-probe] mm64_us={smallUs:F3} mm4096_us={largeUs:F3} global_xform_us={xformUs:F3}"));
        _quitAfterInit = true;
        GetTree().Quit(0);
    }

    private void OnPacingTraceFinished()
    {
        PrintGlobeProfile();
        _quitAfterInit = true;
        GetTree().Quit();
    }

    private void BeginRecording()
    {
        _recordGlobe = _globeFlight?.CaptureReplay(_renderOrigin.Epoch, _replayTerrainIdentity,
            _sim.GearPosition, _sim.FlapPosition, _loadout?.Name ?? "");
        _recordGlobeInputs.Clear();
        _globeReplayRolling = 1469598103934665603UL;
        _recordInitial = _sim.State.Clone();
        _recordInitialHealth = _sim.Health;
        _recordStart = new ReplayStart(_sim.GearPosition, _sim.FlapPosition, _loadout?.Name ?? "");
        _recordFrames.Clear();
        _recordEngineFrames.Clear();
    }

    private void AccumulateReplayHash(GlobeFlight flight, int tick, int end)
    {
        ulong hash = flight.StateHash(_sim.State);
        _globeReplayRolling = unchecked((_globeReplayRolling ^ hash) * 1099511628211UL);
        if (tick != end)
            return;
        GD.Print($"[globe-replay-file] ticks={tick} final={hash:X16} rolling={_globeReplayRolling:X16}");
        if (!_replaying)
            WriteRecording();
        _quitAfterInit = true;
        GetTree().Quit();
    }

    private void WriteRecording()
    {
        if (_recordPath is null || _recordInitial is null || _recordFrames.Count == 0)
        {
            return;
        }

        try
        {
            var replay = new ReplayData
            {
                AircraftId = _definition.Id,
                InitialState = _recordInitial,
                InitialHealth = _recordInitialHealth,
                Dt = PhysicsDt,
                Frames = _recordFrames.ToArray(),
                Globe = _recordGlobe,
                Start = _recordGlobe is null ? _recordStart : null,
                Weather = WeatherNetProtocol.Encode(
                    _weatherPreset, _weatherSessionSeed, effects: AirWeather.Effects),
                GlobeInputs = _recordGlobe is null ? null : _recordGlobeInputs.ToArray(),
                EngineFrames = _recordEngineFrames.Count == _recordFrames.Count
                    ? _recordEngineFrames.ToArray()
                    : null,
            };
            string path = ProjectSettings.GlobalizePath(_recordPath);
            string? directory = System.IO.Path.GetDirectoryName(path);
            if (!string.IsNullOrEmpty(directory))
            {
                System.IO.Directory.CreateDirectory(directory);
            }

            System.IO.File.WriteAllBytes(path, ReplayCodec.Encode(replay));
            GD.Print($"[replay] wrote {_recordFrames.Count} frames to {path}");
            GD.Print(ReplayEndLine());
            _recordPath = null;
        }
        catch (Exception error)
        {
            GD.PushError($"Could not write replay: {error.Message}");
        }
    }


    /// <summary>
    /// One fixed-step advance of the scripted structures flight (spec 0010 P12,
    /// spec 0009 step 16b). The 6-DOF integrator runs one step so the engine, fuel
    /// burn and derived telemetry stay live, then the integrated pose is replaced
    /// by the kinematic pose on the path. Physics constants and
    /// <see cref="AircraftSimulator.Step"/> are untouched; this mode only exists
    /// outside the simulation step.
    /// </summary>
    private void AdvanceStructuresTest(double dt)
    {
        if (_quitAfterInit)
        {
            return;
        }

        // After the last path, hold the final focus until streaming has drained,
        // long enough for a telemetry sample to record pending 0 (spec 0009 16c
        // requires the budget sample to drain; a path can end on a live prefetch).
        if (_structuresFinished)
        {
            if (_traversalTest)
            {
                return;
            }

            _structuresDrainSeconds += dt;
            if ((_structures.PendingCount == 0
                && (!_forestsTest || _forests.PendingCount == 0)
                && _structuresDrainSeconds >= 1.25)
                || _structuresDrainSeconds >= 5.0)
            {
                GD.Print("[structures-test] complete");
                _quitAfterInit = true;
                GetTree().Quit();
            }

            return;
        }

        StructuresFlightPath path = _structuresPaths[_structuresPathIndex];
        Controls levelControls = new Controls(
            Throttle: 1.0,
            GearDown: 0.0,
            Flaps: 0.0,
            Radiator: 0.5,
            Mixture: 0.9);
        if (_globeFlight is { } globeFlight)
        {
            globeFlight.Step(_sim, levelControls, dt);
        }
        else
        {
            _sim.Step(levelControls, dt);
        }

        double gridScale = 1.0;
        if (_globeFlight is not null)
        {
            StructuresFlightPath.SamplePoint current = path.Sample(_structuresPathDistance);
            GlobeGeodesy.Geodetic geo = GlobeGeodesy.Unproject(
                _heightmap.Meta.Origin.Easting + current.East,
                _heightmap.Meta.Origin.Northing + current.North);
            gridScale = GlobeGeodesy.Project(geo).Scale;
        }

        StructuresFlightPath.FixedAglStep step = StructuresFlightPath.StepFixedAgl(
            path,
            _structuresPathDistance,
            _structuresAltitude,
            _structuresSpeed,
            _structuresAgl,
            dt,
            gridScale,
            _ground.HeightAt);

        _structuresPathDistance = step.Distance;
        _structuresAltitude = step.Altitude;
        if (_traversalTest)
        {
            _traversalDistanceMeters += _structuresSpeed * dt;
        }
        _sim.State.Position = new Vec3(step.East, step.North, step.Altitude);
        _sim.State.VelocityEnu = step.VelocityEnu;
        _sim.State.Orientation = step.Orientation;
        _sim.State.AngularVelocityBody = Vec3.Zero;
        _globeFlight?.ResetPoseFromGrid(_sim.State);

        if (!step.Finished)
        {
            return;
        }

        GD.Print($"[structures-test] path {path.Name} done");
        _structuresPathIndex++;
        if (_structuresPathIndex >= _structuresPaths.Count)
        {
            _structuresFinished = true;
            _structuresDrainSeconds = 0.0;
            return;
        }

        BeginStructuresPath(_structuresPathIndex);
    }

    /// <summary>Teleports the scripted flight to the start of the next path.</summary>
    private void BeginStructuresPath(int index)
    {
        StructuresFlightPath path = _structuresPaths[index];
        _structuresPathIndex = index;
        _structuresPathDistance = 0.0;
        _structuresFinished = false;
        _structuresDrainSeconds = 0.0;
        double ground = _ground.HeightAt(path.Points[0].East, path.Points[0].North);
        StructuresFlightPath.FixedAglPose start = StructuresFlightPath.StartFixedAgl(
            path, _structuresSpeed, _structuresAgl, ground);
        _structuresAltitude = start.Altitude;
        _sim.State.Position = new Vec3(start.East, start.North, start.Altitude);
        _sim.State.VelocityEnu = start.VelocityEnu;
        _sim.State.Orientation = start.Orientation;
        _sim.State.AngularVelocityBody = Vec3.Zero;
        _globeFlight?.ResetPoseFromGrid(_sim.State);
        GD.Print($"[structures-test] path {path.Name} start length={path.Length:F0} m");
    }

    private double TakeoffGearClearance()
    {
        double clearance = double.PositiveInfinity;
        foreach (GearLeg leg in _definition.GearLegs)
        {
            Vec3 point = _sim.State.Position + _sim.State.Orientation.Rotate(leg.ContactBody);
            clearance = System.Math.Min(clearance,
                point.Z - _ground.HeightAt(point.X, point.Y));
        }

        return clearance;
    }

    private void TrackTakeoffLiftOff(double rotateSpeedMs)
    {
        double clearance = _sim.Telemetry.OnGround ? 0.0 : TakeoffGearClearance();
        if (clearance <= 0.0)
        {
            _takeoffLiftOffCandidate = null;
        }
        else if (_takeoffLiftOffCandidate is { } candidate)
        {
            // Report the departure, not a hop over a runway height discontinuity.
            if ((_tick - candidate.Tick) * PhysicsDt >= 1.0)
            {
                GD.Print($"[takeoff] lift-off at {candidate.DistanceM:F0} m ({candidate.SpeedMs:F1} m/s)");
                _takeoffLiftOffReported = true;
            }
        }
        else if (_sim.Telemetry.SpeedMs >= rotateSpeedMs * 0.8
                 && _sim.State.VelocityEnu.Z > 0.0
                 && clearance > 0.05)
        {
            double distance = _sim.State.Position.Y - (Airfield.SouthThreshold + 120.0);
            _takeoffLiftOffCandidate = (_tick, distance, _sim.Telemetry.SpeedMs);
        }
    }

    private void TraceTakeoffTick(Controls controls, double frameDt, int stepInFrame)
    {
        var gear = new StringBuilder();
        for (int i = 0; i < _definition.GearLegs.Length; i++)
        {
            Vec3 point = _sim.State.Position
                + _sim.State.Orientation.Rotate(_definition.GearLegs[i].ContactBody);
            double ground = _ground.HeightAt(point.X, point.Y);
            if (i > 0)
            {
                gear.Append(',');
            }

            gear.Append(i.ToString(CultureInfo.InvariantCulture));
            gear.Append(':');
            gear.Append(point.Z.ToString("R", CultureInfo.InvariantCulture));
            gear.Append('/');
            gear.Append(ground.ToString("R", CultureInfo.InvariantCulture));
        }

        GD.Print(
            $"[takeoff-trace] tick={_tick} step={stepInFrame} "
            + $"frameDt={frameDt.ToString("R", CultureInfo.InvariantCulture)} "
            + $"simDt={PhysicsDt.ToString("R", CultureInfo.InvariantCulture)} "
            + $"controls={controls.Elevator.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{controls.Aileron.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{controls.Rudder.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{controls.Throttle.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{controls.Flaps.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{controls.GearDown.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{controls.Radiator.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{controls.Brake.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{controls.Mixture.ToString("R", CultureInfo.InvariantCulture)} "
            + $"vel={_sim.State.VelocityEnu.X.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.State.VelocityEnu.Y.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.State.VelocityEnu.Z.ToString("R", CultureInfo.InvariantCulture)} "
            + $"att={_sim.State.Orientation.X.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.State.Orientation.Y.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.State.Orientation.Z.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.State.Orientation.W.ToString("R", CultureInfo.InvariantCulture)} "
            + $"omega={_sim.State.AngularVelocityBody.X.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.State.AngularVelocityBody.Y.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.State.AngularVelocityBody.Z.ToString("R", CultureInfo.InvariantCulture)} "
            + $"moments={_sim.LastEngineRollMoment.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.LastGearRollMoment.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.LastAeroRollMoment.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.LastGyroRollMoment.ToString("R", CultureInfo.InvariantCulture)} "
            + $"gearMoments={_sim.LastGearVerticalRollMoment.ToString(
                "R", CultureInfo.InvariantCulture)},"
            + $"{_sim.LastGearLateralRollMoment.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.LastGearSteeringRollMoment.ToString("R", CultureInfo.InvariantCulture)} "
            + $"tunnel={_sim.LastTunnelCorrectionMeters.ToString("R", CultureInfo.InvariantCulture)} "
            + $"gear={gear} obstacleQueries={_takeoffObstacles?.Queries ?? 0} "
            + $"obstacleHits={_takeoffObstacles?.Hits ?? 0} "
            + $"crashed={_sim.Crashed} hash={_sim.State.StateHash():X16}");
    }

    /// <summary>
    /// <c>--warmup-test</c>: once the flight is ~20 s in, spawn each of the five probe
    /// types in turn (one every <see cref="WarmupSpawnIntervalSeconds"/>) and log the
    /// first-appearance cost: the build time (stopwatch) and the main-thread time of the
    /// spawn frame (PerfTrace.FrameElapsedMs, which includes the build). The scene then
    /// quits. Run with <c>--no-warmup</c> for the cold (pre-warm) baseline.
    /// </summary>
    private void RunWarmupTest(double delta)
    {
        _warmupTimer += delta;
        if (_warmupSpawnIndex < WarmupProbeTypes.Length)
        {
            double next = WarmupSpawnStartSeconds
                + _warmupSpawnIndex * WarmupSpawnIntervalSeconds;
            if (_warmupTimer >= next)
            {
                SpawnWarmupProbe(WarmupProbeTypes[_warmupSpawnIndex]);
                _warmupSpawnIndex++;
            }

            return;
        }

        double done = WarmupSpawnStartSeconds
            + WarmupProbeTypes.Length * WarmupSpawnIntervalSeconds + 2.0;
        if (_warmupTimer >= done)
        {
            GD.Print("[warmup-test] done");
            GetTree().Quit();
        }
    }

    /// <summary>Builds one probe visual of <paramref name="type"/> in front of the player
    /// and logs the build time and the spawn frame's main-thread time (which includes the
    /// build).</summary>
    private void SpawnWarmupProbe(string type)
    {
        var visual = new AircraftVisual();
        long start = Stopwatch.GetTimestamp();
        visual.Build(type);
        double buildMs =
            (Stopwatch.GetTimestamp() - start) * 1000.0 / Stopwatch.Frequency;
        AddChild(visual);
        _warmupProbes.Add(visual);

        // Show it in front of the player so the type is actually rendered.
        Vec3 forward = _sim.State.Orientation.Rotate(Vec3.UnitX);
        Vec3 position = _sim.State.Position + forward * 150.0;
        visual.GlobalTransform = SimBridge.ToGodot(
            _sim.State.Orientation, position, _renderOrigin);

        GD.Print($"[warmup-test] type={type} buildMs={buildMs:F2} "
            + $"frameMs={PerfTrace.FrameElapsedMs:F2}");
    }

    /// <summary>
    /// Render-stall: reads the five <c>Performance.Monitor.PipelineCompilations*</c>
    /// counters every frame and, once a second, logs the per-second delta of each
    /// (new pipeline compilations that second) next to the frame time and the elapsed
    /// time. A 33 ms frame whose second has a non-zero delta is a first-use pipeline
    /// compile; a stall with all-zero deltas rules the hypothesis out. The counters are
    /// RenderingServer-wide (not per-node), so they also cover the second spawn from
    /// <c>--perf-respawn</c>. Only called when <c>--perf-trace</c> is on.
    /// </summary>
    private void SamplePipelineMonitors(double delta)
    {
        double raw = 0.0;
        for (int i = 0; i < 5; i++)
        {
            raw += PipelineMonitor(i);
        }

        _pipeFrameCount++;
        _pipeFrameSumMs += delta * 1000.0;
        _pipeTimer += delta;
        if (_pipeTimer < 1.0)
        {
            return;
        }

        double frameMs = _pipeFrameSumMs / _pipeFrameCount;
        // The counters are cumulative totals; the per-second delta is the number of new
        // pipeline compilations in that second (the value that ties a stall to a compile).
        double newPipelines = raw - _pipePrevRaw;
        _pipePrevRaw = raw;
        GD.Print($"[pipe] t={PerfTrace.TotalSeconds:F1}s frameMs={frameMs:F2}"
            + $" new={newPipelines:F0} total={raw:F0}");
        _pipeTimer = 0.0;
        _pipeFrameCount = 0;
        _pipeFrameSumMs = 0.0;
    }

    private static double PipelineMonitor(int index) => index switch
    {
        0 => Performance.GetMonitor(Performance.Monitor.PipelineCompilationsMesh),
        1 => Performance.GetMonitor(Performance.Monitor.PipelineCompilationsSurface),
        2 => Performance.GetMonitor(Performance.Monitor.PipelineCompilationsDraw),
        3 => Performance.GetMonitor(Performance.Monitor.PipelineCompilationsCanvas),
        4 => Performance.GetMonitor(Performance.Monitor.PipelineCompilationsSpecialization),
        _ => 0.0,
    };
}
