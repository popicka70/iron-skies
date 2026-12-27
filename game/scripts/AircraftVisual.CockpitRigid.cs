using Godot;

namespace IronSkies.Game;

public sealed partial class AircraftVisual : Node3D
{
    private CockpitRigidView? _cockpitRigidView;

    /// <summary>
    /// Tells the hero cockpit where the pilot's camera is, in numbers relative to the aircraft, so it
    /// is drawn without float32 tremble (see <see cref="CockpitRigidView"/>). Call after
    /// <see cref="SetCockpitPanelOffset"/> on every cockpit-view frame.
    /// </summary>
    public void SetCockpitCamera(Basis look, Basis airframe, Vector3 seat)
    {
        if (CockpitRigidView.DisabledForDiagnostics || !HasActiveHeroCockpit || (_heroCockpit?.Root ?? _fighterCockpit?.Root) is not { } root)
        {
            return;
        }

        _cockpitRigidView ??= new CockpitRigidView(root);
        _cockpitRigidView.Update(look, airframe, seat);
        if (_hullLiners is not null)
        {
            foreach ((MeshInstance3D _, MeshInstance3D liner, ShaderMaterial _) in _hullLiners)
            {
                _cockpitRigidView.PublishAircraftMesh(liner, TransformBelow(liner, this).Origin);
            }
        }
    }
}
