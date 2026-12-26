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
    private readonly float[] _gearSpinRad = new float[3];
    private readonly float[] _gearSquatM = new float[3];
    private bool _gearSquatFromSim;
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

    /// <summary>False when the type has no <c>gear.json</c>; then the older gear code moves the legs.</summary>
    private bool TryBindGearRig(Node3D model)
    {
        if (_gearRigModel is null)
        {
            return false;
        }

        var legs = new Node3D?[_gearRigModel.Legs.Length][];
        for (int i = 0; i < legs.Length; i++)
        {
            string[] names = _gearRigModel.Legs[i].Nodes;
            legs[i] = new Node3D?[names.Length];
            for (int n = 0; n < names.Length; n++)
            {
                legs[i][n] = model.FindChild(names[n], true, false) as Node3D;
                if (legs[i][n] is null)
                {
                    GD.PushError($"[art] {_aircraftId}: gear node {names[n]} is not in the model");
                }
            }
        }

        _gearRigs.Add(new BoundGearRig(legs));
        _gearRigShown.Up = float.NaN;
        return true;
    }

    private FleetExteriorKinematicsModel.WheelSpec GearWheelSpec(
        LandingGearRigModel.LegSlot slot, FleetExteriorKinematicsModel.WheelSpec legacy) =>
        _gearRigModel?.Find(slot) is { WheelRadiusM: > 0.0f } leg
            ? new FleetExteriorKinematicsModel.WheelSpec(
                FleetExteriorKinematicsModel.Vec3F.UnitX, FleetExteriorKinematicsModel.Vec3F.Zero, leg.WheelRadiusM, true)
            : legacy;

    private void TakeGearSquat(AircraftSimulator sim)
    {
        _gearSquatFromSim = true;
        for (int i = 0; i < _gearSquatM.Length; i++)
        {
            _gearSquatM[i] = (float)sim.LastGearCompressionAt(i);
        }
    }

    /// <summary>A remote aircraft has no simulated oleos: the depth of its wheels below the ground is the compression.</summary>
    private void TakeGearSquatFromGround()
    {
        if (_gearSquatFromSim || _gearRigModel is null || _contactShadows is not { HasThreeWheels: true } wheels)
        {
            return;
        }
        for (int i = 0; i < _gearSquatM.Length; i++)
        {
            _gearSquatM[i] = Math.Clamp(-wheels.RestClearanceM[i], 0.0f, 0.6f);
        }
    }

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
