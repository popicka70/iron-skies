using System.Collections.Generic;
using System.Diagnostics;
using System.Threading.Tasks;
using Godot;

namespace IronSkies.Game;

/// <summary>
/// Fills <see cref="AircraftMeshCache"/> while the player is in the menu: a few milliseconds a frame, one
/// aircraft type after the other. Does nothing when every file is there. Leaving the menu stops it, and the
/// next visit goes on.
/// </summary>
internal sealed partial class AircraftMeshCacheBuilder : Node
{
    private const double StartDelaySeconds = 2.0;
    private const double StepMilliseconds = 3.0;

    private readonly Queue<string> _missing = new();
    private Task<List<string>>? _search;
    private AircraftVisual.PreloadJob? _job;
    private double _waitedSeconds;
    private long _started;
    private int _built;

    public override void _Process(double delta)
    {
        if (_search is null)
        {
            _waitedSeconds += delta;
            if (_waitedSeconds >= StartDelaySeconds)
            {
                BeginSearch();
            }

            return;
        }

        if (!_search.IsCompleted)
        {
            return;
        }

        if (_started == 0)
        {
            _started = Stopwatch.GetTimestamp();
            foreach (string id in _search.GetAwaiter().GetResult())
            {
                _missing.Enqueue(id);
            }
        }

        if (_job is not null)
        {
            if ((_job.Started || _job.FilesLoaded()) && _job.Step(StepMilliseconds))
            {
                _job = null;
                _built++;
            }
        }
        else if (_missing.TryDequeue(out string? next))
        {
            _job = new AircraftVisual.PreloadJob(next, cacheOnly: true);
        }
        else
        {
            if (_built > 0)
            {
                GD.Print($"[mesh-cache] {_built} aircraft types cached in "
                    + $"{Stopwatch.GetElapsedTime(_started).TotalSeconds:F1} s");

                // C# wrappers still hold about 260 MB of textures.
                System.GC.Collect(System.GC.MaxGeneration, System.GCCollectionMode.Forced, blocking: false);
            }

            SetProcess(false);
        }
    }

    public override void _ExitTree()
    {
        _job?.Cancel();
        _job = null;
        _missing.Clear();
    }

    private void BeginSearch()
    {
        var types = new List<(string Id, List<string> Models)>();
        foreach (string id in DirAccess.GetDirectoriesAt("res://assets/aircraft"))
        {
            if (AircraftMeshCache.ModelsOf(id) is { Count: > 0 } models)
            {
                types.Add((id, models));
            }
        }

        _search = Task.Run(() =>
        {
            var missing = new List<string>();
            foreach ((string id, List<string> models) in types)
            {
                if (AircraftMeshCache.IsMissing(id, models))
                {
                    missing.Add(id);
                }
            }

            return missing;
        });
    }
}
