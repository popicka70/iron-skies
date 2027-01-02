using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Streams period 1944 airfields in and out around the player/camera using
/// <see cref="AirfieldPlacementSelector"/> (28 km load / 34 km unload hysteresis).
/// Supports both flat UTM Zone 30N and round-Earth (<c>--globe</c>) modes.
/// </summary>
public sealed partial class AirfieldStreamer : Node3D
{
    private readonly ITerrainSource _terrain;
    private readonly TerrainOrigin _origin;
    private readonly AirfieldPlacementSpec[] _airfields;
    private readonly AirfieldProfileLibrary _profileLibrary;
    private readonly AirfieldPlacementSelector _selector;
    private readonly Dictionary<int, Airfield> _active = new();
    private readonly List<int> _toActivate = new(4);
    private readonly List<int> _toDeactivate = new(4);
    private readonly List<PendingBuild> _building = new(2);
    private readonly string _theatreId;
    private readonly string? _profileOverride;
    private readonly string? _surfaceOverride;
    private readonly (Texture2D? Texture, Vector4 Rect)? _terrainOrtho;
    private readonly GlobeRender? _globe;
    private readonly AirfieldSurface? _airfieldSurface;
    private readonly bool _enableProps;
    private readonly AirfieldOrthoPack? _orthoPack;
    private Func<WeatherPreset?>? _weatherProvider;

    /// <summary>An airfield node whose construction is spread over frames (spec 0038 L6).</summary>
    private sealed class PendingBuild
    {
        public int Index;
        public Airfield Node = null!;
        public IEnumerator Steps = null!;
        public Func<WeatherPreset?>? WeatherProvider;
    }

    internal AirfieldStreamer(
        ITerrainSource terrain,
        TerrainOrigin origin,
        AirfieldPlacementSpec[] airfields,
        AirfieldProfileLibrary profileLibrary,
        string theatreId,
        string? profileOverride,
        string? surfaceOverride,
        (Texture2D? Texture, Vector4 Rect)? terrainOrtho,
        Func<WeatherPreset?>? weatherProvider,
        GlobeRender? globe,
        bool enableProps = true,
        AirfieldSurface? airfieldSurface = null)
    {
        Name = "Airfields";
        _terrain = terrain;
        _origin = origin;
        _airfields = airfields;
        _profileLibrary = profileLibrary;
        _theatreId = theatreId;
        _profileOverride = profileOverride;
        _surfaceOverride = surfaceOverride;
        _terrainOrtho = terrainOrtho;
        _weatherProvider = weatherProvider;
        _globe = globe;
        _enableProps = enableProps;
        _airfieldSurface = airfieldSurface;
        _selector = new AirfieldPlacementSelector(
            airfields,
            spatialIndex: globe?.Mode == GlobeCoordinateMode.UniversalTangent
                ? new AirfieldSpatialIndex(airfields)
                : (airfieldSurface?.SpatialIndex ?? Airfield.RegisteredSpatialIndex));
        _orthoPack = AirfieldOrthoPack.TryLoadDefault();
        SetProcess(false);
    }

    public int ActiveCount => _active.Count;

    public int TotalCount => _airfields.Length;

    /// <summary>
    /// Samples the visual ground surface height (including active airfield runway/apron lifts
    /// and the 0.35 m terrain visual chunk lift) at absolute ENU metres.
    /// </summary>
    public double VisualGroundHeightAt(double east, double north)
    {
        foreach (Airfield airfield in _active.Values)
        {
            double de = east - airfield.Placement.CenterEast;
            double dn = north - airfield.Placement.CenterNorth;
            if (de * de + dn * dn <= 9_000_000.0)
            {
                return airfield.SampleVisualGroundHeight(_terrain, east, north);
            }
        }

        return _terrain.HeightAt(east, north) + 0.35;
    }

    public void SetWeatherProvider(Func<WeatherPreset?>? weatherProvider)
    {
        _weatherProvider = weatherProvider;
        foreach (Airfield airfield in _active.Values)
        {
            airfield.SetWeatherProvider(weatherProvider);
        }
    }

    /// <summary>Synchronizes weather surface uniforms on all currently streamed airfields (0 B alloc).</summary>
    public void RefreshWeatherSurfaces()
    {
        foreach (Airfield airfield in _active.Values)
        {
            airfield.SyncWeatherSurfaces();
        }
    }

    public void SetFocus(double focusEast, double focusNorth, bool immediate = false,
        double immediateRadius = double.PositiveInfinity)
    {
        if (_globe is { Mode: GlobeCoordinateMode.UniversalTangent } uGlobe)
        {
            if (!uGlobe.Anchor.TryUnprojectSurface(focusEast, focusNorth, out Vec3 ecef))
            {
                return;
            }

            _selector.UpdateEcef(ecef.X, ecef.Y, ecef.Z, _toActivate, _toDeactivate, force: immediate);
        }
        else if (_globe is not null)
        {
            GlobeGeodesy.Geodetic p = GlobeGeodesy.Unproject(
                _origin.Easting + focusEast, _origin.Northing + focusNorth, 0.0);
            Vec3 ecef = GlobeGeodesy.ToEcef(p);
            _selector.UpdateEcef(ecef.X, ecef.Y, ecef.Z, _toActivate, _toDeactivate, force: immediate);
        }
        else
        {
            _selector.Update(focusEast, focusNorth, _toActivate, _toDeactivate, force: immediate);
        }

        if (_toDeactivate.Count == 0 && _toActivate.Count == 0)
        {
            return;
        }

        for (int i = 0; i < _toDeactivate.Count; i++)
        {
            int idx = _toDeactivate[i];
            if (_active.Remove(idx, out Airfield? node))
            {
                node.QueueFree();
            }
            else
            {
                CancelBuild(idx);
            }
            _orthoPack?.Evict(_airfields[idx].Id);
        }

        double immRadiusSq = double.IsPositiveInfinity(immediateRadius)
            ? double.PositiveInfinity
            : immediateRadius * immediateRadius;
        for (int i = 0; i < _toActivate.Count; i++)
        {
            int idx = _toActivate[i];
            if (_active.ContainsKey(idx))
            {
                continue;
            }

            AirfieldPlacementSpec spec = _airfields[idx];
            if (_globe is { Mode: GlobeCoordinateMode.UniversalTangent } universalGlobe)
            {
                if (!AirfieldCatalog.TryProjectOntoUniversalAnchor(
                        in spec,
                        universalGlobe.Anchor,
                        Airfield.RegisteredCatalog.FindById(spec.Id),
                        out spec))
                {
                    continue;
                }
            }

            double de = spec.CenterEast - focusEast;
            double dn = spec.CenterNorth - focusNorth;
            bool buildSync = immediate && (de * de + dn * dn <= immRadiusSq);

            if (IsBuilding(idx))
            {
                if (!buildSync)
                {
                    continue;
                }

                // A synchronous request (spawn, teleport) finishes the airfield now.
                CancelBuild(idx);
            }

            if (_globe?.Mode != GlobeCoordinateMode.UniversalTangent)
            {
                _airfieldSurface?.WarmAirfield(idx);
            }
            AirfieldSurfaceProfile profile = ResolveProfile(in spec);
            var airfield = new Airfield
            {
                Name = $"Airfield_{spec.Id}",
            };
            if (buildSync)
            {
                airfield.Build(_terrain, spec, profile, OrthoFor(in spec), _weatherProvider, _enableProps, _globe);
                Activate(idx, airfield);
                continue;
            }

            // Streaming in flight: a whole airfield costs 25-55 ms on the main thread, so it is
            // built a phase per frame while still outside the tree (it lies ~28 km away) and
            // added once complete, which is the order the synchronous path uses.
            _building.Add(new PendingBuild
            {
                Index = idx,
                Node = airfield,
                Steps = StreamingSteps(airfield, spec, profile, _weatherProvider),
                WeatherProvider = _weatherProvider,
            });
            SetProcess(true);
        }
    }

    /// <summary>The build steps of an airfield in flight, after its photograph has loaded on a worker.</summary>
    private IEnumerator StreamingSteps(
        Airfield airfield, AirfieldPlacementSpec spec, AirfieldSurfaceProfile profile,
        Func<WeatherPreset?>? weatherProvider)
    {
        if (_orthoPack?.Prepare(spec.Id, spec.CenterEast, spec.CenterNorth) is { } photograph)
        {
            yield return photograph;
        }

        IEnumerator steps = airfield.BuildSteps(
            _terrain, spec, profile, OrthoFor(in spec), weatherProvider, _enableProps, _globe, streaming: true);
        while (steps.MoveNext())
        {
            yield return steps.Current;
        }
    }

    /// <summary>Main-thread time one frame may spend building an airfield in flight.</summary>
    private const double BuildSliceMilliseconds = 1.1;
    private int _buildDeferFrames;

    public override void _Process(double delta)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("airfields");
        if (_building.Count == 0)
        {
            _buildDeferFrames = 0;
            SetProcess(false);
            return;
        }

        if (StreamBudget.IsRebaseSuppressed
            || (StreamBudget.RemainingMilliseconds < 0.5 && _buildDeferFrames < 4))
        {
            _buildDeferFrames++;
            return;
        }

        _buildDeferFrames = 0;
        // One slice per frame: steps run until the slice is spent.
        long start = Stopwatch.GetTimestamp();
        double slice = Math.Min(BuildSliceMilliseconds, Math.Max(0.25, StreamBudget.RemainingMilliseconds));
        PendingBuild build = _building[0];
        if (build.Steps.Current is Task { IsCompleted: false })
        {
            return;
        }

        (build.Steps.Current as Task)?.GetAwaiter().GetResult();
        do
        {
            if (!build.Steps.MoveNext())
            {
                _building.RemoveAt(0);
                if (build.WeatherProvider != _weatherProvider)
                {
                    // SetWeatherProvider only reaches active airfields; catch this one up.
                    build.Node.SetWeatherProvider(_weatherProvider);
                }

                Activate(build.Index, build.Node);
                break;
            }
        }
        while (build.Steps.Current is not Task
            && !ReferenceEquals(build.Steps.Current, Airfield.WaitNextFrame)
            && Stopwatch.GetElapsedTime(start).TotalMilliseconds < slice);

        StreamBudget.Consume(Stopwatch.GetElapsedTime(start).TotalMilliseconds);
    }

    /// <summary>
    /// Clears streamed airfield nodes and selector state after a universal globe super-anchor
    /// recenter so nearby strips rebuild cleanly in the new local tangent frame.
    /// </summary>
    internal void OnUniversalAnchorRebased()
    {
        for (int i = 0; i < _building.Count; i++)
        {
            _building[i].Node.Free();
        }

        _building.Clear();
        foreach (Airfield node in _active.Values)
        {
            node.QueueFree();
        }

        _active.Clear();
        _selector.Reset();
        SetProcess(false);
    }

    public override void _ExitTree()
    {
        // Pending nodes are not in the tree yet, so tearing the tree down does not free them.
        for (int i = 0; i < _building.Count; i++)
        {
            _building[i].Node.Free();
        }

        _building.Clear();
        _orthoPack?.Dispose();
    }

    private bool IsBuilding(int index)
    {
        for (int i = 0; i < _building.Count; i++)
        {
            if (_building[i].Index == index)
            {
                return true;
            }
        }

        return false;
    }

    private void CancelBuild(int index)
    {
        for (int i = 0; i < _building.Count; i++)
        {
            if (_building[i].Index == index)
            {
                _building[i].Node.Free();
                _building.RemoveAt(i);
                return;
            }
        }
    }

    /// <summary>Adds a fully built airfield to the tree and makes it the active node for its index.</summary>
    private void Activate(int idx, Airfield airfield)
    {
        AddChild(airfield);
        if (_globe is not null)
        {
            airfield.ProjectRunway(_globe);
        }
        else
        {
            airfield.SyncWeatherSurfaces();
        }


        _active[idx] = airfield;
    }

    private AirfieldSurfaceProfile ResolveProfile(in AirfieldPlacementSpec spec)
    {
        if (spec.IsDefault)
        {
            return _profileLibrary.Resolve(_theatreId, _profileOverride, _surfaceOverride);
        }

        return _profileLibrary.Resolve(_theatreId, profileOverride: spec.ProfileId, surfaceOverride: null);
    }

    private (Texture2D? Texture, Vector4 Rect)? OrthoFor(in AirfieldPlacementSpec spec)
    {
        if (_orthoPack?.TryGetOrtho(spec.Id, spec.CenterEast, spec.CenterNorth) is { } packOrtho)
        {
            return (packOrtho.Texture, packOrtho.Rect);
        }

        if (_terrainOrtho is not { Texture: not null, Rect: var r } ortho)
        {
            return null;
        }

        float east = (float)spec.CenterEast;
        float z = (float)-spec.CenterNorth;
        if (east >= r.X && east <= r.X + r.Z && z >= r.Y && z <= r.Y + r.W)
        {
            return ortho;
        }

        return null;
    }
}
