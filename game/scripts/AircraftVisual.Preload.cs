using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading.Tasks;
using Godot;
using IronSkies.Game.World;

namespace IronSkies.Game;

// Preloading an aircraft type in flight (ADR-0044, spec 0109).
//
// Building a type for the first time costs 30-85 ms on the main thread, so in flight it is spread out. Godot
// loads the files on its own threads. The mesh surfaces come from the local cache (AircraftMeshCache), read by a worker.
// Only when they are not cached, every surface is read back once, a few milliseconds a frame, a worker converts
// the arrays, and they are cached for the next time. Then the hidden aircraft is built one stage a frame, a worker computes the merged
// meshes, and they are uploaded one by one. The finished aircraft goes to the caller, who can fly it.
public sealed partial class AircraftVisual
{
    /// <summary>Main-thread time a preload step may use. One surface or stage is the smallest unit.</summary>
    private const double PreloadStepMilliseconds = 1.2;

    /// <summary>Frames a preload waits for the shared streaming budget before it takes its turn anyway.</summary>
    private const int PreloadMaxDeferredFrames = 4;

    private static readonly List<PreloadJob> s_preloads = new();
    private static int s_preloadDeferredFrames;

    /// <summary>Set while a preload builds this aircraft: merges to compute instead of doing them now.</summary>
    private List<((string Aircraft, int Lod, string Path) Key, MergedMeshPlan Plan)>? _deferredMerges;

    /// <summary>
    /// Starts loading <paramref name="aircraftId"/> in the background. <see cref="StepAsyncPreload"/> must then
    /// be called every frame until it reports the type.
    /// </summary>
    public static void RequestAsyncPreload(string aircraftId)
    {
        if (string.IsNullOrEmpty(aircraftId)
            || DisplayServer.GetName() == "headless"
            || _warmedTypes.Contains(aircraftId)
            || s_preloads.Exists(job => job.AircraftId == aircraftId))
        {
            return;
        }

        s_preloads.Add(new PreloadJob(aircraftId));
    }

    /// <summary>
    /// Advances the preloads by one small step. Returns true in the frame in which a type is finished;
    /// <paramref name="built"/> is then a complete aircraft outside the tree that the caller owns (null when
    /// somebody else built the type first).
    /// </summary>
    public static bool StepAsyncPreload(out string aircraftId, out AircraftVisual? built)
    {
        StepAsyncPreload(out aircraftId, out built, out bool finished);
        return finished;
    }

    /// <summary>
    /// Advances the preloads by one small step. Returns true if main-thread preload work ran
    /// this frame; <paramref name="finished"/> is true when a type completed.
    /// </summary>
    public static bool StepAsyncPreload(out string aircraftId, out AircraftVisual? built, out bool finished)
    {
        aircraftId = "";
        built = null;
        finished = false;
        if (s_preloads.Count == 0)
        {
            return false;
        }

        if (StreamBudget.IsRebaseSuppressed
            || (StreamBudget.RemainingMilliseconds < 0.75
                && s_preloadDeferredFrames < PreloadMaxDeferredFrames))
        {
            s_preloadDeferredFrames++;
            return false;
        }

        s_preloadDeferredFrames = 0;

        // One type at a time, whichever has its files first.
        PreloadJob? job = s_preloads.Find(static j => j.Started) ?? s_preloads.Find(static j => j.FilesLoaded());
        if (job is null)
        {
            return false;
        }

        long start = Stopwatch.GetTimestamp();
        finished = job.Step(PreloadStepMilliseconds);
        double spent = Stopwatch.GetElapsedTime(start).TotalMilliseconds;
        StreamBudget.Consume(spent);
        PerfTrace.AddAircraftMerge(spent);
        if (!finished)
        {
            return true;
        }

        s_preloads.Remove(job);
        aircraftId = job.AircraftId;
        built = job.TakeAircraft();
        return true;
    }

    /// <summary>
    /// Finishes every requested preload now, for use behind a loading screen. The files of all types load in
    /// parallel, so this is much faster than one <see cref="Warm"/> after the other.
    /// </summary>
    public static void FinishAsyncPreloads(Action<string, AircraftVisual?> onFinished)
    {
        while (s_preloads.Count > 0)
        {
            if (s_preloads.Find(static j => j.Started || j.FilesLoaded()) is not { } job)
            {
                // Poll. LoadThreadedGet would wait too, but it runs the deferred calls of the whole game
                // meanwhile, and an add_child among them fails while the scene is still in _Ready.
                System.Threading.Thread.Sleep(1);
                continue;
            }

            while (!job.Step(double.PositiveInfinity))
            {
                job.WaitForWorker();
            }

            s_preloads.Remove(job);
            onFinished(job.AircraftId, job.TakeAircraft());
        }
    }

    /// <summary>Drops every preload (the scene is closing).</summary>
    public static void CancelAsyncPreloads()
    {
        foreach (PreloadJob job in s_preloads)
        {
            job.Cancel();
        }

        s_preloads.Clear();
    }

    internal sealed class PreloadJob
    {
        private enum Phase { Load, Cache, Read, Convert, Build, Merge, Upload, Finish }

        private static readonly string[] PhaseNames =
        [
            "aircraft-load", "aircraft-cache", "aircraft-read", "aircraft-convert",
            "aircraft-build", "aircraft-merge", "aircraft-upload", "aircraft-finish",
        ];

        private readonly List<string> _paths = new();
        private readonly List<string> _models; // the files whose surfaces are read
        private readonly bool _cacheOnly;
        private readonly List<Resource> _files = new(); // keeps ResourceLoader.Load in the build a cache hit
        private readonly List<(Mesh Mesh, int Surface)> _surfaces = new();
        private readonly List<Godot.Collections.Array> _arrays = new();
        private readonly List<((string Aircraft, int Lod, string Path) Key, MergedMeshPlan Plan)> _merges = new();
        private MeshSurfaceData[] _converted = Array.Empty<MeshSurfaceData>();
        private AircraftVisual? _aircraft;
        private Task? _worker;
        private Task<MeshSurfaceData[]?>? _cached;
        private Phase _phase = Phase.Load;
        private bool _keeping;
        private bool _modelsComplete;
        private int _next;

        /// <param name="cacheOnly">Reads the surfaces, stores them in the cache, and builds nothing.</param>
        public PreloadJob(string aircraftId, bool cacheOnly = false)
        {
            AircraftId = aircraftId;
            _cacheOnly = cacheOnly;
            _models = AircraftMeshCache.ModelsOf(aircraftId);
            Request(_models);
            if (!cacheOnly)
            {
                string model = $"res://assets/aircraft/{aircraftId}/model/";
                Request([model + $"{aircraftId}_pilot.glb", model + $"{aircraftId}_pilot_lod1.glb", model + "imposter.png"]);
            }
        }

        private void Request(IReadOnlyList<string> paths)
        {
            foreach (string path in paths)
            {
                if (ResourceLoader.Exists(path) && ResourceLoader.LoadThreadedRequest(path) == Error.Ok)
                {
                    _paths.Add(path);
                }
            }
        }

        public string AircraftId { get; }

        public bool Started => _phase != Phase.Load;

        public bool FilesLoaded()
        {
            foreach (string path in _paths)
            {
                if (ResourceLoader.LoadThreadedGetStatus(path) == ResourceLoader.ThreadLoadStatus.InProgress)
                {
                    return false;
                }
            }

            return true;
        }

        public bool Step(double budgetMilliseconds)
        {
            if (_worker is { } worker)
            {
                if (!worker.IsCompleted)
                {
                    return false;
                }

                _worker = null;
                if (worker.Exception is { } failure)
                {
                    // Give up on the preload; the first real build then does the work itself.
                    GD.PushError($"[warmup] {AircraftId}: {failure.GetBaseException()}");
                    _warmedTypes.Add(AircraftId);
                    Release();
                    TakeAircraft()?.Free();
                    return true;
                }
            }

            using PerfTrace.MainSpan span = PerfTrace.Span(
                _phase == Phase.Build ? BuildStageNames[Math.Min(_next, BuildStageCount - 1)] : PhaseNames[(int)_phase]);
            switch (_phase)
            {
                case Phase.Load:
                    CollectFiles();
                    if (_cacheOnly)
                    {
                        _phase = Phase.Read;
                        return false;
                    }

                    _cached = AircraftMeshCache.ReadAsync(AircraftId, _models);
                    _worker = _cached;
                    _phase = Phase.Cache;
                    return false;
                case Phase.Cache:
                    _phase = Phase.Read;
                    if (_cached!.Result is { } cached && FitsSurfaces(cached))
                    {
                        _converted = cached;
                        _phase = Phase.Convert;
                    }

                    _cached = null;
                    return false;
                case Phase.Read:
                    ReadSurfaces(budgetMilliseconds);
                    return false;
                case Phase.Convert when _cacheOnly:
                    ReleaseFiles();
                    Release();
                    return true;
                case Phase.Convert:
                    KeepConvertedSurfaces();
                    _phase = Phase.Build;
                    _next = 0;
                    return false;
                case Phase.Build:
                    return !BuildStage();
                case Phase.Merge:
                    _phase = Phase.Upload;
                    _next = 0;
                    return false;
                case Phase.Upload:
                    UploadMerges(budgetMilliseconds);
                    return false;
                default:
                    _aircraft!._deferredMerges = null;
                    if (MergeEnabled)
                    {
                        _aircraft.MergeStaticSurfaces();
                    }

                    _aircraft.FinalizeExteriorPbrInstances();
                    _warmedTypes.Add(AircraftId);
                    Release();
                    return true;
            }
        }

        public void WaitForWorker()
        {
            if (_worker is { IsCompleted: false } worker)
            {
                ((IAsyncResult)worker).AsyncWaitHandle.WaitOne(); // Step reports a failure; do not throw here
            }
        }

        private void CollectFiles()
        {
            int loadedModels = 0;
            foreach (string path in _paths)
            {
                if (ResourceLoader.LoadThreadedGet(path) is not { } file)
                {
                    continue;
                }

                _files.Add(file);
                if (file is PackedScene scene && !path.Contains("_pilot", StringComparison.Ordinal))
                {
                    if (_models.Contains(path))
                    {
                        loadedModels++;
                    }
                    CollectSurfaces(scene);
                }
            }

            _modelsComplete = _models.Count > 0 && loadedModels == _models.Count;
        }

        private void CollectSurfaces(PackedScene scene)
        {
            Node root = scene.Instantiate();
            var instances = new List<MeshInstance3D>();
            TyreContactProbe.CollectMeshes(root, instances);
            var seen = new HashSet<ulong>();
            foreach (MeshInstance3D instance in instances)
            {
                if (instance.Mesh is not Mesh mesh || !seen.Add(mesh.GetInstanceId()))
                {
                    continue;
                }

                for (int s = 0; s < mesh.GetSurfaceCount(); s++)
                {
                    _surfaces.Add((mesh, s));
                }
            }

            root.Free();
        }

        /// <summary>A cheap last check that the cached surfaces are those of the loaded meshes.</summary>
        private bool FitsSurfaces(MeshSurfaceData[] cached)
        {
            if (cached.Length != _surfaces.Count)
            {
                return false;
            }

            for (int i = 0; i < cached.Length; i++)
            {
                if (_surfaces[i].Mesh is not ArrayMesh mesh
                    || mesh.SurfaceGetArrayLen(_surfaces[i].Surface) != cached[i].Vertices.Length
                    || mesh.SurfaceGetArrayIndexLen(_surfaces[i].Surface) != cached[i].Indices.Length)
                {
                    return false;
                }
            }

            return true;
        }

        private void ReadSurfaces(double budgetMilliseconds)
        {
            // The first read of a frame waits until the GPU is idle (3-8 ms), the next ones take 0.2 ms. So the
            // budget counts from the second one: few frames that wait are better than many.
            long start = 0;
            while (_next < _surfaces.Count)
            {
                (Mesh mesh, int surface) = _surfaces[_next++];
                _arrays.Add(mesh.SurfaceGetArrays(surface));
                if (start == 0)
                {
                    start = Stopwatch.GetTimestamp();
                }
                else if (Stopwatch.GetElapsedTime(start).TotalMilliseconds >= budgetMilliseconds)
                {
                    break;
                }
            }

            if (_next >= _surfaces.Count)
            {
                _phase = Phase.Convert;
                _worker = Task.Run(ConvertSurfaces);
            }
        }

        private void ConvertSurfaces()
        {
            _converted = new MeshSurfaceData[_arrays.Count];
            for (int i = 0; i < _converted.Length; i++)
            {
                _converted[i] = MeshSurfaceData.From(_arrays[i]);
                _arrays[i].Dispose(); // native memory; the collector would keep it for minutes
            }

            _arrays.Clear();
            MeshSurfaceData[] surfaces = _converted;
            if (_modelsComplete && surfaces.Length > 0)
            {
                _ = Task.Run(() => AircraftMeshCache.Write(AircraftId, _models, surfaces)); // nobody waits for it
            }
        }

        private void KeepConvertedSurfaces()
        {
            MeshReadback.BeginKeep();
            _keeping = true;
            for (int i = 0; i < _converted.Length; i++)
            {
                MeshReadback.Keep(_surfaces[i].Mesh, _surfaces[i].Surface, _converted[i]);
            }
        }

        /// <summary>False when the type has no model: then there is nothing left to do.</summary>
        private bool BuildStage()
        {
            if (_aircraft is null)
            {
                _aircraft = new AircraftVisual { _deferredMerges = _merges };
                if (!_aircraft.BeginBuild(AircraftId))
                {
                    _aircraft.BuildWithoutModel(null);
                    _warmedTypes.Add(AircraftId);
                    Release();
                    return false;
                }

                return true;
            }

            _aircraft.RunBuildStage(_next++);
            if (_next >= BuildStageCount)
            {
                _phase = Phase.Merge;
                _worker = Task.Run(ComputeMerges);
            }

            return true;
        }

        private void ComputeMerges()
        {
            foreach ((_, MergedMeshPlan plan) in _merges)
            {
                plan.Compute();
            }
        }

        private void UploadMerges(double budgetMilliseconds)
        {
            long start = Stopwatch.GetTimestamp();
            while (_next < _merges.Count)
            {
                ((string, int, string) key, MergedMeshPlan plan) = _merges[_next++];
                if (!MergedMeshCache.ContainsKey(key))
                {
                    MergedMeshCache[key] = plan.Commit();
                }

                if (Stopwatch.GetElapsedTime(start).TotalMilliseconds >= budgetMilliseconds)
                {
                    break;
                }
            }

            if (_next >= _merges.Count)
            {
                _phase = Phase.Finish;
            }
        }

        public AircraftVisual? TakeAircraft()
        {
            AircraftVisual? aircraft = _aircraft;
            _aircraft = null;
            return aircraft;
        }

        public void Cancel()
        {
            WaitForWorker();
            Release();
            TakeAircraft()?.Free();
        }

        /// <summary>
        /// Gives the model back at once. Only for the menu, where nobody else uses it: the collector would keep
        /// the textures of every type in video memory for minutes.
        /// </summary>
        private void ReleaseFiles()
        {
            foreach ((Mesh mesh, _) in _surfaces)
            {
                mesh.Dispose();
            }

            foreach (Resource file in _files)
            {
                file.Dispose();
            }
        }

        private void Release()
        {
            if (_keeping)
            {
                MeshReadback.EndKeep();
                _keeping = false;
            }

            foreach (Godot.Collections.Array arrays in _arrays)
            {
                arrays.Dispose();
            }

            _arrays.Clear();
            _converted = Array.Empty<MeshSurfaceData>();
            _merges.Clear();
            _surfaces.Clear();
            _files.Clear();
        }
    }
}
