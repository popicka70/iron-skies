using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class StoreVisual : Node3D
{
    private Node3D? _internalAttachedRoot;
    private readonly List<AttachedNode> _internalAttachedNodes = new();
    private bool _bombBayOpen;
    private float _internalVerticalOffset;

    public void SetBombBayOpen(bool open)
    {
        _bombBayOpen = open;
        if (_internalAttachedRoot is not null)
        {
            _internalAttachedRoot.Visible = open;
        }
    }

    /// <summary>Optional vertical shift applied to stowed internal stores when grounded to a hull bay.</summary>
    public void SetInternalBayVerticalOffset(float deltaY)
    {
        if (MathF.Abs(_internalVerticalOffset - deltaY) < 1e-4f)
        {
            return;
        }
        float diff = deltaY - _internalVerticalOffset;
        _internalVerticalOffset = deltaY;
        for (int i = 0; i < _internalAttachedNodes.Count; i++)
        {
            Node3D node = _internalAttachedNodes[i].Node;
            node.Position += new Vector3(0.0f, diff, 0.0f);
        }
    }

    private void BuildInternalAttached()
    {
        _internalAttachedNodes.Clear();
        _internalAttachedRoot = new Node3D
        {
            Name = "InternalAttachedStores",
            Visible = _bombBayOpen,
        };
        AddChild(_internalAttachedRoot);
        if (_loadout is null || _catalogue is null)
        {
            return;
        }

        for (int s = 0; s < _loadout.Stations.Length; s++)
        {
            StoreStation station = _loadout.Stations[s];
            // Key strictly on Internal / BayGroup (never |Y| > 0.90!) so Halifax's 6 wing-cell bombs render.
            if (!OrdnanceRackBuilder.IsInternalStation(station))
            {
                continue;
            }
            if (!_catalogue.TryGetValue(station.StoreId, out StoreDefinition? store))
            {
                continue;
            }

            bool verticalNoseUp = string.Equals(station.Orientation, "vertical-nose-up", StringComparison.OrdinalIgnoreCase);
            float verticalLift = verticalNoseUp ? ((float)store.EffectiveVisualLengthM * 0.5f + 0.06f) : 0.0f;

            for (int n = 0; n < station.Count; n++)
            {
                Node3D node = BuildStoreNode(store);
                float lateral = (float)(n - (station.Count - 1) * 0.5)
                    * ((float)store.EffectiveVisualDiameterM + 0.06f);
                node.Position = BodyToLocal(station.PositionBody)
                    + new Vector3(lateral, verticalLift + _internalVerticalOffset, 0.0f);
                if (verticalNoseUp)
                {
                    // Nose (-Z) rotates around +X by +90° to point straight up (+Y) in ESAC/DSAC magazines.
                    node.RotationDegrees = new Vector3(90.0f, 0.0f, 0.0f);
                }
                node.Visible = true;
                ApplyAttachedVisibility(node);
                _internalAttachedRoot.AddChild(node);
                _internalAttachedNodes.Add(new AttachedNode(node, s, n));
            }
        }
    }

    private void SetInternalStationRemaining(int[] stationRemaining)
    {
        for (int i = 0; i < _internalAttachedNodes.Count; i++)
        {
            AttachedNode a = _internalAttachedNodes[i];
            bool loaded = a.Station < stationRemaining.Length
                && a.Within < stationRemaining[a.Station];
            if (a.Node.Visible != loaded)
            {
                a.Node.Visible = loaded;
            }
        }
    }

    private void UpdateReleasedByOrdinal(AircraftSimulator sim, RenderOrigin origin)
    {
        for (int i = 0; i < _released.Count; i++)
        {
            _released[i].Visible = false;
            _flares[i].Visible = false;
        }

        int count = Math.Min(sim.Stores.FallingCount, _released.Count);
        for (int i = 0; i < count; i++)
        {
            int ord = sim.Stores.FallingOrdinalAt(i);
            if ((uint)ord >= (uint)_released.Count)
            {
                ord = i;
            }

            Node3D node = _released[ord];
            MeshInstance3D flare = _flares[ord];
            Vec3 pos = sim.Stores.FallingPositionAt(i);
            Vec3 vel = sim.Stores.FallingVelocityAt(i);
            double age = sim.Stores.FallingAgeAt(i);
            if (RenderTimeOffsetSeconds != 0.0)
            {
                double shift = Math.Max(RenderTimeOffsetSeconds, -age);
                pos += vel * shift;
                age += shift;
            }

            StoreKind kind = ord < _releasedKinds.Count ? _releasedKinds[ord] : StoreKind.Bomb;
            node.Visible = true;
            Vector3 gpos = origin.Globe?.EcefPosition(pos) ?? SimBridge.ToGodot(pos, origin);
            Vector3 dir = vel.Length > 0.5
                ? (origin.Globe?.EcefVector(vel) ?? SimBridge.ToGodot(vel)).Normalized()
                : Vector3.Down;
            node.GlobalTransform = new Transform3D(BasisLooking(dir), gpos);

            bool burning = kind == StoreKind.Rocket && age < 1.0;
            flare.Visible = burning;
            if (burning)
            {
                flare.GlobalTransform = new Transform3D(
                    BasisLooking(dir), gpos - dir * 0.7f);
            }
        }
    }
}
