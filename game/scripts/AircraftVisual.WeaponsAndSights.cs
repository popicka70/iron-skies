using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game;

/// <summary>
/// Runtime visibility toggling for optional WW1 exterior weapons (e.g. Nieuport 17 optional
/// fuselage Vickers Mk I &amp; overwing Lewis Mk II on Foster rail) and per-aircraft selectable
/// 3D gunsights across LOD0–2 and hero cockpits (Spec 0188).
/// </summary>
public sealed partial class AircraftVisual : Node3D
{
    private readonly List<Node3D> _optionalVickersNodes = new(3);
    private readonly List<Node3D> _optionalLewisNodes = new(3);
    private readonly List<Node3D> _sightOpticalTubeNodes = new(3);
    private readonly List<Node3D> _sightIronRingNodes = new(3);
    private readonly List<Node3D> _sightIronBackupNodes = new(3);
    private readonly List<Node3D> _sightIronMinimalNodes = new(3);

    private string _activeGunsightId = "";
    private bool _showOptionalVickers = true;
    private bool _showOptionalLewis;

    public string ActiveGunsightId => _activeGunsightId;

    private void DiscoverOptionalWeaponAndSightNodes(Node3D? root, bool clearExisting)
    {
        if (clearExisting)
        {
            _optionalVickersNodes.Clear();
            _optionalLewisNodes.Clear();
            _sightOpticalTubeNodes.Clear();
            _sightIronRingNodes.Clear();
            _sightIronBackupNodes.Clear();
            _sightIronMinimalNodes.Clear();
        }

        if (root is not null)
        {
            TryAddNode(root, "OptionalVickersGun", _optionalVickersNodes);
            TryAddNode(root, "OptionalLewisFoster", _optionalLewisNodes);
            TryAddNode(root, "SightOpticalTube", _sightOpticalTubeNodes);
            TryAddNode(root, "SightIronRing", _sightIronRingNodes);
            TryAddNode(root, "SightIronBackup", _sightIronBackupNodes);
            TryAddNode(root, "SightIronMinimal", _sightIronMinimalNodes);
        }

        ApplyOptionalGunNodeVisibility();
        ApplyGunsightNodeVisibility();
    }

    private static void TryAddNode(Node3D root, string childName, List<Node3D> target)
    {
        if (root.FindChild(childName, true, false) is Node3D node && !target.Contains(node))
        {
            target.Add(node);
        }
    }

    /// <summary>
    /// Selects the active WW1 gunsight (optical tube or iron sight) across all exterior LODs
    /// and forwards the optical aperture mode to the active hero cockpit.
    /// </summary>
    public void ApplyGunsight(string? sightId)
    {
        if (!AircraftGunsightModel.TryResolve(_aircraftId, sightId, out GunsightOption resolved))
        {
            _activeGunsightId = "";
            return;
        }

        _activeGunsightId = resolved.Id;
        ApplyGunsightNodeVisibility();
        _fighterCockpit?.ApplyWw1Gunsight(resolved);
    }

    /// <summary>
    /// Toggles optional exterior airframe weapon meshes (e.g. Nieuport 17 fuselage Vickers vs.
    /// overwing Lewis Mk II on Foster rail) strictly matching the selected loadout.
    /// </summary>
    public void ApplyOptionalLoadoutVisuals(LoadoutDefinition? loadout, string? loadoutName = null)
    {
        (_showOptionalVickers, _showOptionalLewis) =
            AircraftGunsightModel.ResolveOptionalGunVisibility(_aircraftId, loadout, loadoutName);
        ApplyOptionalGunNodeVisibility();
    }

    private void ApplyOptionalGunNodeVisibility()
    {
        SetNodeListVisible(_optionalVickersNodes, _showOptionalVickers);
        SetNodeListVisible(_optionalLewisNodes, _showOptionalLewis);
    }

    private void ApplyGunsightNodeVisibility()
    {
        if (!AircraftGunsightModel.TryResolve(_aircraftId, _activeGunsightId, out GunsightOption opt))
        {
            return;
        }

        _activeGunsightId = opt.Id;
        SetNodeListVisible(_sightOpticalTubeNodes, opt.ShowsOpticalTube);
        SetNodeListVisible(_sightIronRingNodes, opt.ShowsIronRing);
        SetNodeListVisible(_sightIronBackupNodes, opt.ShowsIronBackup);
        SetNodeListVisible(_sightIronMinimalNodes, opt.ShowsIronMinimal);
    }

    private static void SetNodeListVisible(List<Node3D> nodes, bool visible)
    {
        for (int i = 0; i < nodes.Count; i++)
        {
            if (IsInstanceValid(nodes[i]))
            {
                nodes[i].Visible = visible;
            }
        }
    }
}
