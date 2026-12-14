using System;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.Net;

public sealed partial class NetworkServer
{
    private const double SimFixedStepSeconds = 1.0 / 240.0;

    private Func<ulong, FloodChannel?>? _damFloodChannelLookup;

    internal void RegisterDamFloodChannels(Func<ulong, FloodChannel?>? channelLookup) =>
        _damFloodChannelLookup = channelLookup;

    private void StepServerSegmentedAndFire(uint simStep)
    {
        _destructionState.StepFire(simStep);
        _destructionState.StepSegmentedAndFloods(SimFixedStepSeconds, simStep);

        if (_damageResolver is not null && _damFloodChannelLookup is not null && (simStep % 24u) == 0u)
        {
            Span<ActiveDamFlood> floods = stackalloc ActiveDamFlood[8];
            _destructionState.CopyActiveDamFloods(floods, out int count);
            if (count > 0)
            {
                _damageResolver.StepDamFloodDestruction(
                    floods[..count], _damFloodChannelLookup, dtSeconds: 0.1, simStep);
            }
        }
    }
}
