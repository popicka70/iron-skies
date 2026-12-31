using System;
using System.Globalization;
using System.Runtime;
using Godot;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// ADR-0066 Pillar 4 multiplayer client frame-pacing &amp; GC parity with single-player
/// (<c>Main.cs</c> / <c>Main.PostLoadCollection.cs</c> / Spec 0042):
/// compacting Gen2 + <see cref="GCLatencyMode.SustainedLowLatency"/> after spawn handoff,
/// 0.5 s background post-load Gen2 sweep, and once-per-frame obstacle prewarm / wind /
/// view-range updates moved out of 240 Hz <c>_PhysicsProcess</c>.
/// </summary>
public sealed partial class MultiplayerMain
{
    private const int MpClientObstacleLruCells = 128;
    private const double MpRemoteObstacleMaxRangeMeters = 15_000.0;
    private const double MpRemoteObstacleMaxAglMeters = 400.0;
    private const double MpPostLoadCollectionDelaySeconds = 0.5;

    private GCLatencyMode? _mpSavedGcLatencyMode;
    private bool _mpGcLatencySet;
    private double _mpPostLoadCollectionIn;
    private PacingTrace? _mpPacing;
    private int _mpOsmStallCount;

    private void InitializeMpPacingTrace()
    {
        if (_serverMode || _headlessClient)
        {
            return;
        }

        _mpPacing = PacingTrace.FromCommandLine(
            this, ReadOption, FillMpPacingSample, OnMpPacingTraceFinished);
    }

    private void FillMpPacingSample(ref PacingWorldSample sample)
    {
        sample.Tick = (int)_tick;
        if (_playerVisual is not null && _localSim is not null)
        {
            Transform3D aircraft = _playerVisual.GlobalTransform;
            sample.AircraftAbs = SimBridge.ToSim(aircraft.Origin, _renderOrigin);
            sample.Velocity = _localSim.State.VelocityEnu;
            if (_camera is not null)
            {
                Transform3D camera = _camera.GlobalTransform;
                sample.CameraAbs = SimBridge.ToSim(camera.Origin, _renderOrigin);
                Vector3 look = aircraft.Basis.Orthonormalized().Transposed() * -camera.Basis.Z;
                sample.ViewYawDeg = Mathf.RadToDeg(Math.Atan2(-look.X, -look.Z));
                sample.ViewPitchDeg = Mathf.RadToDeg(Math.Asin(Math.Clamp(look.Y, -1.0f, 1.0f)));
            }
        }

        sample.HtPacketsTotal = _headTrackingReceiver.PacketsReceived;
        sample.HtAgeMs = _headTrackingReceiver.TryCopyLatestSample(out HeadTrackingRawSample head)
            ? (OpenTrackUdpReceiver.GetTimestampSeconds() - head.TimestampSeconds) * 1000.0
            : -1.0;
        sample.PendChunks = _terrain?.PendingChunkCount ?? 0;
        sample.PendStruct = _structures?.PendingCount ?? 0;
        sample.PendForest = 0;
        sample.PendWater = _terrain?.PendingWaterCount ?? 0;
        sample.OriginEpoch = _renderOrigin.Epoch;
        if (_structureObstacles is { } obsField)
        {
            sample.ObsLoadsTotal = obsField.SyncCellLoadCount;
            sample.ObsLoadTotalMs = obsField.SyncCellLoadTotalMs;
        }
    }

    private void OnMpPacingTraceFinished()
    {
        int clutterCommits = 0;
        double clutterP50 = 0.0, clutterP99 = 0.0, clutterMax = 0.0;
        int clutterGrass = 0, clutterRocks = 0;
        if (_groundClutter is not null)
        {
            _groundClutter.GetMainThreadTimingSummary(out clutterCommits, out clutterP50, out clutterP99, out clutterMax);
            clutterGrass = _groundClutter.GrassVisibleCount;
            clutterRocks = _groundClutter.RockVisibleCount;
        }

        long syncObsLoads = _structureObstacles?.SyncCellLoadCount ?? 0;
        double syncObsMs = _structureObstacles?.SyncCellLoadTotalMs ?? 0.0;
        GD.Print(FormattableString.Invariant(
            $"[mp-pacing-summary] osmStalls={_mpOsmStallCount} clutterCommits={clutterCommits} clutterMs=(p50={clutterP50:F3},p99={clutterP99:F3},max={clutterMax:F3}) clutterVisible=({clutterGrass}g/{clutterRocks}r) reconcile=(deadband={_reconcileDeadbandCount},replay={_reconcileReplayCount},snap={_reconcileSnapCount},rttMs={_estimatedRttSeconds * 1000.0:F1}) syncObs=({syncObsLoads},{syncObsMs:F2}ms) remotes={_remotes.Count} traffic=(total={_onlineTrafficActiveCount},road={_onlineTrafficRoadCount},rail={_onlineTrafficRailCount},sea={_onlineTrafficSeaCount},air={_onlineTrafficAirCount})"));
        GetTree().Quit(0);
    }

    private void ConfigureMpClientObstacleCache()
    {
        if (!_serverMode && _structureObstacles is not null)
        {
            _structureObstacles.SetMaxLoadedCells(MpClientObstacleLruCells);
        }
    }

    private void CompactMpHeapForFlight()
    {
        if (_headlessClient || DisplayServer.GetName() == "headless")
        {
            return;
        }

        if (_mpGcLatencySet && _mpSavedGcLatencyMode is { } restoreMode)
        {
            GCSettings.LatencyMode = restoreMode;
        }

        Main.WarmDetonationAndDestructionJit();
        if (AircraftVisual.CreateDamagePipelinePrewarmNode() is { } damagePrewarm)
        {
            AddChild(damagePrewarm);
        }
        GC.Collect(2, GCCollectionMode.Forced, blocking: true, compacting: true);
        GC.WaitForPendingFinalizers();
        if (!_mpGcLatencySet)
        {
            _mpSavedGcLatencyMode = GCSettings.LatencyMode;
            _mpGcLatencySet = true;
        }

        GCSettings.LatencyMode = GCLatencyMode.SustainedLowLatency;
        _mpPostLoadCollectionIn = MpPostLoadCollectionDelaySeconds;
        _mpPacing?.MarkHandoff();
    }

    private void TickMpPostLoadCollection(double delta)
    {
        if (_mpPostLoadCollectionIn <= 0.0 || delta <= 0.0)
        {
            return;
        }

        _mpPostLoadCollectionIn -= delta;
        if (_mpPostLoadCollectionIn > 0.0)
        {
            return;
        }

        GC.Collect(2, GCCollectionMode.Forced, blocking: false);
    }

    private void RestoreMpGcLatencyOnExit()
    {
        if (_mpGcLatencySet && _mpSavedGcLatencyMode is { } restoreMode)
        {
            GCSettings.LatencyMode = restoreMode;
            _mpGcLatencySet = false;
        }
    }

    /// <summary>
    /// Runs once per rendered frame (never at 240 Hz): drains completed obstacle cells, queues
    /// only nearby low-AGL remotes (&lt; 15 km and &lt; 400 m AGL with <c>lowestZ</c>), and
    /// always queues the local player LAST so remote AI cannot evict the player's cells.
    /// </summary>
    private void UpdateMpObstaclesOncePerFrame()
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("obstacles");
        if (_structureObstacles is not { } obstacleField || _localSim is null)
        {
            return;
        }

        obstacleField.DrainPrewarmed();
        const double maxRemoteRangeSq = MpRemoteObstacleMaxRangeMeters * MpRemoteObstacleMaxRangeMeters;

        if (_localGlobe is { } localGlobe)
        {
            Vec3 localEcef = localGlobe.PositionEcef;
            foreach (RemotePlayer remote in _remotes.Values)
            {
                if (!remote.HasState)
                {
                    continue;
                }

                Vec3 remEcef = remote.Current.Position;
                if ((remEcef - localEcef).LengthSquared > maxRemoteRangeSq)
                {
                    continue;
                }

                Vec3 remLeadEcef = remEcef + remote.Motion.Velocity * 2.5;
                if (GlobeObstacleMapping.TryEcefToObstacleSpace(
                        remLeadEcef, localGlobe.Origin.Easting, localGlobe.Origin.Northing,
                        localGlobe.Datum, out Vec3 remObs, out double remScale))
                {
                    double groundH = _clientGlobeGround?.AirborneSurface is IAltitudeAwareGroundSurface aw
                        ? aw.HeightAtForAltitude(remObs.X, remObs.Y, remObs.Z)
                        : _ground.HeightAt(remObs.X, remObs.Y);
                    if (remObs.Z - groundH <= MpRemoteObstacleMaxAglMeters)
                    {
                        obstacleField.QueuePrewarm(
                            remObs.X,
                            remObs.Y,
                            remScale > 1.0 ? Math.Min(2500.0 * remScale, 5000.0) : 2500.0,
                            remObs.Z - 40.0);
                    }
                }
            }

            // Local player queued LAST so remote AI cannot evict local cells.
            if (localGlobe.TryIntegrationLocalToObstacleSpace(Vec3.Zero, out Vec3 obsPos, out double scale))
            {
                obstacleField.QueuePrewarm(
                    obsPos.X,
                    obsPos.Y,
                    scale > 1.0 ? Math.Min(3000.0 * scale, 5000.0) : 3000.0,
                    obsPos.Z - 40.0);
            }
            if (_localSim.State.VelocityEnu.LengthSquared > 1.0
                && localGlobe.TryIntegrationLocalToObstacleSpace(
                    _localSim.State.VelocityEnu * 2.5, out Vec3 leadObs, out double leadScale))
            {
                obstacleField.QueuePrewarm(
                    leadObs.X,
                    leadObs.Y,
                    leadScale > 1.0 ? Math.Min(3000.0 * leadScale, 5000.0) : 3000.0,
                    leadObs.Z - 40.0);
            }
        }
        else
        {
            Vec3 localPos = _localSim.State.Position;
            foreach (RemotePlayer remote in _remotes.Values)
            {
                if (!remote.HasState)
                {
                    continue;
                }

                Vec3 remPos = remote.Current.Position;
                if ((remPos - localPos).LengthSquared > maxRemoteRangeSq)
                {
                    continue;
                }

                double groundH = _ground.HeightAt(remPos.X, remPos.Y);
                if (remPos.Z - groundH <= MpRemoteObstacleMaxAglMeters)
                {
                    Vec3 remLead = remPos + remote.Motion.Velocity * 2.5;
                    obstacleField.QueuePrewarm(remLead.X, remLead.Y, 2500.0, remLead.Z - 40.0);
                }
            }

            // Local player queued LAST so remotes cannot evict local cells.
            double localLowestZ = localPos.Z - 40.0;
            obstacleField.QueuePrewarm(localPos.X, localPos.Y, 3000.0, localLowestZ);
            if (_localSim.State.VelocityEnu.LengthSquared > 1.0)
            {
                Vec3 leadPos = localPos + _localSim.State.VelocityEnu * 2.5;
                obstacleField.QueuePrewarm(leadPos.X, leadPos.Y, 3000.0, leadPos.Z - 40.0);
            }
        }
    }

    private void UpdateMpViewRangeAndWindOncePerFrame(double delta)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("view-range");
        if (!_weatherReceived || _localSim is null)
        {
            return;
        }

        if (_viewRange is not null)
        {
            _viewRange.Tick(delta);
            if (_renderOrigin.Globe is { } rangeGlobe)
            {
                _clouds?.SetOuterRange(
                    rangeGlobe, _renderOrigin.East, _renderOrigin.North, _viewRange.OuterMeters);
            }
        }

        if (_weatherPreset is not null && _terrain is not null)
        {
            (double windSpeedMs, double windDirectionDeg) = WeatherPresetDiscovery.SampleSurfaceWind(
                _weatherPreset,
                _localSim,
                _clientGlobeGround?.AirborneSurface ?? _ground,
                _map.Meta.Origin,
                WeatherTimeSec,
                _localGlobe);
            _terrain.SetWind(windSpeedMs, windDirectionDeg);
        }
    }
}
