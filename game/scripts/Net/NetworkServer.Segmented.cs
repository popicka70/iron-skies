using System;
using System.Collections.Generic;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.Net;

public sealed partial class NetworkServer
{
    private const double SimFixedStepSeconds = 1.0 / 240.0;

    private readonly Dictionary<ulong, FloodChannel> _serverFloodChannels = new();
    private readonly List<ReservoirGrid> _serverReservoirs = new();

    internal void RegisterDamFloodChannels(Func<ulong, FloodChannel?>? _unused) { }

    /// <summary>
    /// Traces every dam's reservoir and flood valley, about a second on --globe. Runs before the
    /// server listens: on the first tick it froze the first player's join.
    /// </summary>
    private void InitServerHydrology()
    {
        if (_structureObstacles is null)
        {
            return;
        }

        foreach (LandmarkDefinition lm in _structureObstacles.DamLandmarks)
        {
            if (!DamConfigCatalog.TryGet(lm.Id, out DamConfig cfg) || lm.Ring.Length < 6)
            {
                continue;
            }

            DamGeometry.Plan plan = DamGeometry.Compute(
                lm.Ring, _map.HeightAt, lm.HeightMeters, lm.Style == "arch",
                lm.UpstreamDegrees, cfg.ReservoirWaterLevelM, cfg.CrestAltitudeM);
            if (plan.Segments.Count == 0)
            {
                continue;
            }

            DamGeometry.Segment first = plan.Segments[0];
            DamGeometry.Segment last = plan.Segments[^1];
            double wallE = (first.StartEast + last.EndEast) * 0.5;
            double wallN = (first.StartNorth + last.EndNorth) * 0.5;
            var res = ReservoirGrid.BuildContour(
                cfg, _map.HeightAt, wallE, wallN, plan.UpstreamEast, plan.UpstreamNorth);
            var chan = FloodChannel.TraceValley(
                cfg, _map.HeightAt, wallE, wallN, -plan.UpstreamEast, -plan.UpstreamNorth);
            _serverReservoirs.Add(res);
            _serverFloodChannels[lm.Key] = chan;
        }

        if (_damageResolver is not null)
        {
            _damageResolver.WaterLevelSampler = SampleServerDamWaterLevel;
        }
    }

    private double? SampleServerDamWaterLevel(double eastM, double northM)
    {
        if (_map is IWaterSurfaceProvider wp && wp.TryGetWaterSurface(eastM, northM, out double wz))
        {
            return wz;
        }

        for (int i = 0; i < _serverReservoirs.Count; i++)
        {
            if (_serverReservoirs[i].TryGetWaterLevel(eastM, northM, 0.0, out double rwz))
            {
                return rwz;
            }
        }

        return null;
    }

    private FloodChannel? LookupServerFloodChannel(ulong damKey) =>
        _serverFloodChannels.TryGetValue(damKey, out FloodChannel? chan) ? chan : null;

    private void StepServerSegmentedAndFire(uint simStep)
    {
        _destructionState.StepFire(simStep);
        _destructionState.StepSegmentedAndFloods(SimFixedStepSeconds, simStep);

        if (_damageResolver is not null && _serverFloodChannels.Count > 0 && (simStep % 24u) == 0u)
        {
            Span<ActiveDamFlood> floods = stackalloc ActiveDamFlood[8];
            _destructionState.CopyActiveDamFloods(floods, out int count);
            if (count > 0)
            {
                _damageResolver.StepDamFloodDestruction(
                    floods[..count], LookupServerFloodChannel, dtSeconds: 0.1, simStep);
            }
        }
    }
}
