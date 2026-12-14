using System;
using System.Collections.Generic;

namespace IronSkies.FlightModel.World;

public sealed partial class StructureObstacleField
{
    private List<LandmarkDefinition>? _damLandmarks;

    public IReadOnlyList<LandmarkDefinition> DamLandmarks =>
        (IReadOnlyList<LandmarkDefinition>?)_damLandmarks ?? Array.Empty<LandmarkDefinition>();

    private void RecordDamLandmark(LandmarkDefinition landmark)
    {
        if (string.Equals(landmark.Kind, "dam", StringComparison.OrdinalIgnoreCase))
        {
            _damLandmarks ??= new List<LandmarkDefinition>(8);
            _damLandmarks.Add(landmark);
        }
    }
}
