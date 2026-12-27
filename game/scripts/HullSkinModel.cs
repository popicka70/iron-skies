using System;
using System.Collections.Generic;

namespace IronSkies.Game;

/// <summary>
/// Engine-free rule for the parts of an exterior model that are the skin of the hull. The cockpit hull
/// liner and <c>--cockpit-audit</c> use it, and <c>HullSkinModelTests</c> checks it on every LOD0 model.
/// It goes by position and material, not by the name of a hull part: <c>MergeStaticSurfaces</c> names a
/// merged mesh after whichever part came first, and that mesh has one surface per material.
/// </summary>
public static class HullSkinModel
{
    /// <summary>
    /// Contract nodes the runtime animates or hides (UpdateEngines / SetCockpitView): the static merge
    /// keeps them separate so the propellers, gear, flaps and ball turret still move. The control
    /// surfaces are included so a future animation pass can drive them without a rebuild.
    /// </summary>
    public static readonly HashSet<string> ContractNodes =
        new(StringComparer.Ordinal)
        {
            "Propeller", "PropellerL", "PropellerR", "PropellerL1", "PropellerR1",
            "PropellerL2", "PropellerR2", "PropBlade0", "PropBlade1", "PropBlade2", "PropBlade3",
            "FlapL", "FlapR", "AileronL", "AileronR", "AileronLowerL", "AileronLowerR",
            "ElevatorL", "ElevatorR", "Rudder", "RudderL", "RudderR",
            "DragRudderUpperL", "DragRudderUpperR", "DragRudderLowerL", "DragRudderLowerR",
            "GearMainL",
            "GearMainR", "GearTail",
            "GearOleoL", "GearOleoR", "GearOleoPistonL", "GearOleoPistonR",
            "GearWheelL", "GearWheelR", "GearWheelTail", "GearTailWheel", "GearNoseWheel",
            "GearTyreMainL", "GearTyreMainR", "GearTyreTail",
            "GearTyreHubL", "GearTyreHubR", "GearTyreHubTail",
            "Canopy", "CanopyFrameLegacy", "CanopyHood",
            "CanopyHoodGlass", "CanopyHoodFrame",
            "WindscreenFrame", "WindscreenGlass", "RearCanopyFrame", "RearCanopyGlass",
            "RadiatorFlap", "RadiatorFlapL", "RadiatorFlapR",
            "FuselageCenter",
            "CockpitInterior", "NeedleAirspeed", "NeedleAltimeter", "NeedleRpm",
            "NeedleManifold", "NeedleCoolant", "NeedleFuel", "NeedleOil",
            "BallTurretLift", "DamageSmokeAnchor",
        };

    /// <summary>The one contract node that is hull: it carries the cockpit and stays in cockpit view.</summary>
    private const string FuselageCentre = "FuselageCenter";

    /// <summary>Painted skin. A model has other surfaces too: glass, frames, wheel wells, engines.</summary>
    public static bool IsAirframeMaterial(string? materialName) =>
        materialName is not null && materialName.Contains("airframe", StringComparison.OrdinalIgnoreCase);

    /// <summary>
    /// True for a surface of the fixed hull skin: painted, on a mesh directly below the model root, and
    /// not on a part that moves or comes off. Doors, covers and turrets hang below nodes of their own.
    /// </summary>
    public static bool IsHullSkin(string nodeName, bool isChildOfModelRoot, string? materialName) =>
        isChildOfModelRoot
        && IsAirframeMaterial(materialName)
        && (nodeName == FuselageCentre || !ContractNodes.Contains(nodeName));
}
