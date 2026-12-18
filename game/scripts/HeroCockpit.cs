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

/// <summary>Hero cockpit with interactive animated flight controls, sliding hood, and showcase pose updates.</summary>
internal interface IShowcaseHeroCockpit : IHeroCockpit
{
    void SetActive(bool active);

    void SetPanelOffset(Vector3 offset);

    void SetCanopySlideOffset(float aftMeters);

    void UpdateFrom(AircraftSimulator sim, double delta, Controls controls, double? trueHeadingDegrees);

    void UpdateShowcaseIndicators(
        double elevator, double aileron, double rudder,
        double throttle, double rpm, double flapPosition, double gearPosition);
}

/// <summary>Cockpit hosting a live subviewport rear-view mirror driven by <see cref="CockpitMirrorDriver"/>.</summary>
internal interface IMirrorHostCockpit
{
    void StepMirror(double delta);

    void ReportMirror();
}

