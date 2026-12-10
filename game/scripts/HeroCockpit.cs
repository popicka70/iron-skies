using Godot;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.Game;

/// <summary>A separate cockpit-view asset with its own moving parts and sensors.</summary>
internal interface IHeroCockpit
{
    Node3D Root { get; }

    void UpdateFrom(AircraftSimulator sim, double? trueHeadingDegrees);

    void SyncAtmosphere();
}

