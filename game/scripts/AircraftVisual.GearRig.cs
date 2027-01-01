using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.Game;

/// <summary>Plays the undercarriage of <c>gear.json</c> (spec 0136) on every LOD. The mathematics is in <see cref="LandingGearRigModel"/>.</summary>
public sealed partial class AircraftVisual
{
    /// <summary>One model per type: it is evaluated and applied at once on the main thread, so all instances share it.</summary>
    private static readonly Dictionary<string, LandingGearRigModel?> s_gearRigModels = new(StringComparer.Ordinal);

    private readonly record struct BoundGearRig(Node3D?[][] Nodes);

    private readonly List<BoundGearRig> _gearRigs = new();
    private readonly List<Node3D?[]> _plainGear = new();
    private readonly float[] _gearSpinRad = new float[3];
    private readonly float[] _gearSquatM = new float[3];
    private LandingGearRigModel? _gearRigModel;
    private (float Up, float S0, float S1, float S2, float W0, float W1, float W2, uint Lost) _gearRigShown =
        (float.NaN, 0, 0, 0, 0, 0, 0, 0u);

    private static LandingGearRigModel? LoadGearRigModel(string aircraftId)
    {
        if (s_gearRigModels.TryGetValue(aircraftId, out LandingGearRigModel? cached))
        {
            return cached;
        }

        LandingGearRigModel? model = null;
        string path = $"res://assets/aircraft/{aircraftId}/gear.json";
        if (FileAccess.FileExists(path))
        {
            try
            {
                model = LandingGearRigModel.Parse(FileAccess.GetFileAsString(path));
            }
            catch (Exception e)
            {
                GD.PushError($"[art] {path}: {e.Message}");
            }
        }

        s_gearRigModels[aircraftId] = model;
        return model;
    }

    /// <summary>
    /// Without a <c>gear.json</c> (fixed undercarriages and the simple fallback models) only <c>GearMainL</c>, <c>GearMainR</c>
    /// and <c>GearTail</c> are known: they stay as they are, or vanish when a retractable leg is up.
    /// </summary>
    private void BindGearRig(Node3D model)
    {
        if (_gearRigModel is null)
        {
            _plainGear.Add([
                ProtectRigNode(model.FindChild("GearMainL", true, false) as Node3D),
                ProtectRigNode(model.FindChild("GearMainR", true, false) as Node3D),
                ProtectRigNode(model.FindChild("GearTail", true, false) as Node3D)]);
            return;
        }

        var legs = new Node3D?[_gearRigModel.Legs.Length][];
        for (int i = 0; i < legs.Length; i++)
        {
            string[] names = _gearRigModel.Legs[i].Nodes;
            legs[i] = new Node3D?[names.Length];
            for (int n = 0; n < names.Length; n++)
            {
                legs[i][n] = ProtectRigNode(model.FindChild(names[n], true, false) as Node3D);
                if (legs[i][n] is null)
                {
                    GD.PushError($"[art] {_aircraftId}: gear node {names[n]} is not in the model");
                }
            }
        }

        _gearRigs.Add(new BoundGearRig(legs));
        _gearRigShown.Up = float.NaN;
    }

    private void UpdatePlainGear(double gearPosition)
    {
        bool left = !IsDamagePartDetached(AirframePartId.GearMainL) && (gearPosition > 0.04 || !_gearRetractable.MainLeft);
        bool right = !IsDamagePartDetached(AirframePartId.GearMainR) && (gearPosition > 0.04 || !_gearRetractable.MainRight);
        bool third = !IsDamagePartDetached(AirframePartId.GearTailOrNose) && (gearPosition > 0.04 || !_gearRetractable.Third);
        for (int i = 0; i < _plainGear.Count; i++)
        {
            Node3D?[] legs = _plainGear[i];
            if (legs[0] is { } l) l.Visible = left;
            if (legs[1] is { } r) r.Visible = right;
            if (legs[2] is { } t) t.Visible = third;
        }
    }

    private FleetExteriorKinematicsModel.WheelSpec GearWheelSpec(
        LandingGearRigModel.LegSlot slot, FleetExteriorKinematicsModel.WheelSpec legacy) =>
        _gearRigModel?.Find(slot) is { WheelRadiusM: > 0.0f } leg
            ? new FleetExteriorKinematicsModel.WheelSpec(
                FleetExteriorKinematicsModel.Vec3F.UnitX, FleetExteriorKinematicsModel.Vec3F.Zero, leg.WheelRadiusM, true)
            : legacy;

    /// <summary>
    /// The ground pushes each wheel into its leg. Measured at the wheel that is drawn, not taken from the simulated spring:
    /// it also works for remote aircraft, and the wheel stands on the ground whatever the attitude is.
    /// </summary>
    private void MeasureGearSquat(IGroundSurface ground, World.RenderOrigin origin, double gearPosition, double aglMeters)
    {
        if (_gearRigModel is null)
        {
            return;
        }

        bool near = gearPosition > 0.97 && aglMeters < 8.0;
        foreach (LandingGearRigModel.Leg leg in _gearRigModel.Legs)
        {
            float squat = 0.0f;
            if (near && leg.WheelRadiusM > 0.0f)
            {
                FlightModel.Math.Vec3 hub = SimBridge.ToSim(GlobalTransform * ToGodot(leg.WheelRest), origin);
                squat = Math.Clamp((float)(ground.HeightAt(hub.X, hub.Y) - hub.Z) + leg.WheelRadiusM, 0.0f, 0.6f);
            }
            _gearSquatM[(int)leg.Slot] = squat;
        }
    }

    /// <summary>The wheel itself when there is a rig: the leg node also carries doors, which would move the contact spot.</summary>
    private Node3D? WheelFxNode(LandingGearRigModel.LegSlot slot, Node3D? leg) =>
        _gearRigModel?.Find(slot) is { WheelNode: { } name } && _model?.FindChild(name, true, false) is Node3D wheel ? wheel : leg;

    private bool UpdateGearRig(double gearPosition)
    {
        if (_gearRigs.Count == 0 || _gearRigModel is null)
        {
            return false;
        }

        uint lost = (IsDamagePartDetached(AirframePartId.GearMainL) ? 1u : 0u)
            | (IsDamagePartDetached(AirframePartId.GearMainR) ? 2u : 0u)
            | (IsDamagePartDetached(AirframePartId.GearTailOrNose) ? 4u : 0u);
        float up = Math.Clamp(1.0f - (float)gearPosition, 0.0f, 1.0f);
        var now = (up, _gearSquatM[0], _gearSquatM[1], _gearSquatM[2], _gearSpinRad[0], _gearSpinRad[1], _gearSpinRad[2], lost);
        if (now == _gearRigShown)
        {
            return true;
        }

        _gearRigShown = now;
        for (int i = 0; i < _gearRigModel.Legs.Length; i++)
        {
            LandingGearRigModel.Leg leg = _gearRigModel.Legs[i];
            int slot = (int)leg.Slot;
            LandingGearRigModel.Evaluate(leg, new LandingGearRigModel.LegInput(up, _gearSquatM[slot], _gearSpinRad[slot]));
            bool shotAway = (lost & (1u << slot)) != 0u;
            for (int r = 0; r < _gearRigs.Count; r++)
            {
                Node3D?[] nodes = _gearRigs[r].Nodes[i];
                for (int n = 0; n < nodes.Length; n++)
                {
                    if (nodes[n] is not { } node) continue;
                    ref readonly LandingGearRigModel.NodePose pose = ref leg.Poses[n];
                    node.Transform = new Transform3D(ToGodot(pose.X), ToGodot(pose.Y), ToGodot(pose.Z), ToGodot(pose.Position));
                    node.Visible = pose.Visible && (!shotAway || leg.OnAirframe[n]);
                }
            }
        }
        return true;
    }

    private static Vector3 ToGodot(System.Numerics.Vector3 v) => new(v.X, v.Y, v.Z);
}
