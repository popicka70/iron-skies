using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game;

public enum BombBayDoorStyle
{
    Clamshell = 0,
    RollUp = 1,
    VerticalCells = 2,
    WingCells = 3,
}

public readonly record struct BombBaySpec(
    float ZMin,
    float ZMax,
    float HalfWidth,
    float BottomY,
    float TopY,
    BombBayDoorStyle DoorStyle,
    bool HasCenterCatwalk,
    Color InteriorColor,
    Color ExteriorColor,
    Vector3 CameraPosLocal,
    Vector3 CameraLookLocal,
    float CameraFovDeg,
    WingCellSpec[]? WingCells = null);

/// <summary>
/// Procedural WW2 bomber bomb-bay interior (bulkheads, side ribs, ceiling spar, transverse
/// shackle beams, optional centre catwalk, vertical cell magazines, Halifax inner-wing cells,
/// local bay illumination) and animated clamshell / roll-up / vertical-cell / wing-cell doors.
/// Supports all 11 internal-bay bombers (ADR-0015 / ADR-0030). Built lazily on first open.
/// </summary>
public sealed partial class BombBayVisual : Node3D
{
    private static readonly WingCellSpec[] HalifaxWingCells =
    {
        new() { XLocal = -1.80, YLocal = -0.96, ZLocal = -0.20, Width = 0.52, Length = 1.65 },
        new() { XLocal = 1.80, YLocal = -0.96, ZLocal = -0.20, Width = 0.52, Length = 1.65 },
        new() { XLocal = -2.35, YLocal = -0.94, ZLocal = -0.20, Width = 0.52, Length = 1.65 },
        new() { XLocal = 2.35, YLocal = -0.94, ZLocal = -0.20, Width = 0.52, Length = 1.65 },
        new() { XLocal = -2.90, YLocal = -0.92, ZLocal = -0.20, Width = 0.52, Length = 1.65 },
        new() { XLocal = 2.90, YLocal = -0.92, ZLocal = -0.20, Width = 0.52, Length = 1.65 },
    };

    private static readonly Dictionary<string, BombBaySpec> Specs = new(StringComparer.Ordinal)
    {
        ["b17g"] = new(
            ZMin: -1.55f, ZMax: 2.55f, HalfWidth: 0.72f, BottomY: -2.18f, TopY: -0.60f,
            DoorStyle: BombBayDoorStyle.Clamshell, HasCenterCatwalk: true,
            InteriorColor: new Color(0.70f, 0.72f, 0.73f),
            ExteriorColor: new Color(0.44f, 0.44f, 0.41f), // Neutral Gray #707068
            CameraPosLocal: new Vector3(0.12f, -1.28f, -1.32f),
            CameraLookLocal: new Vector3(0.0f, -3.50f, 0.90f), CameraFovDeg: 64.0f),
        ["b24j"] = new(
            ZMin: -0.65f, ZMax: 3.80f, HalfWidth: 0.84f, BottomY: -1.78f, TopY: -0.38f,
            DoorStyle: BombBayDoorStyle.RollUp, HasCenterCatwalk: true,
            InteriorColor: new Color(0.70f, 0.72f, 0.73f),
            ExteriorColor: new Color(0.75f, 0.77f, 0.78f), // Bare Aluminum #bfc5c8
            CameraPosLocal: new Vector3(0.12f, -1.02f, -0.42f),
            CameraLookLocal: new Vector3(0.0f, -3.40f, 1.55f), CameraFovDeg: 64.0f),
        ["lancaster-b1"] = new(
            ZMin: -3.15f, ZMax: 3.55f, HalfWidth: 0.68f, BottomY: -1.42f, TopY: -0.18f,
            DoorStyle: BombBayDoorStyle.Clamshell, HasCenterCatwalk: false,
            InteriorColor: new Color(0.12f, 0.12f, 0.13f),
            ExteriorColor: new Color(0.11f, 0.11f, 0.12f),
            CameraPosLocal: new Vector3(0.0f, -0.78f, -2.75f),
            CameraLookLocal: new Vector3(0.0f, -3.20f, 0.55f), CameraFovDeg: 66.0f),
        ["halifax-b3"] = new(
            ZMin: -3.30f, ZMax: 3.50f, HalfWidth: 0.68f, BottomY: -1.40f, TopY: -0.20f,
            DoorStyle: BombBayDoorStyle.Clamshell, HasCenterCatwalk: false,
            InteriorColor: new Color(0.12f, 0.12f, 0.13f),
            ExteriorColor: new Color(0.11f, 0.11f, 0.11f),
            CameraPosLocal: new Vector3(0.0f, -0.78f, -2.85f),
            CameraLookLocal: new Vector3(0.0f, -3.25f, 0.45f), CameraFovDeg: 66.0f,
            WingCells: HalifaxWingCells),
        ["b25j"] = new(
            ZMin: -1.75f, ZMax: 1.75f, HalfWidth: 0.78f, BottomY: -1.75f, TopY: -0.75f,
            DoorStyle: BombBayDoorStyle.Clamshell, HasCenterCatwalk: false,
            InteriorColor: new Color(0.66f, 0.68f, 0.67f),
            ExteriorColor: new Color(0.59f, 0.61f, 0.59f),
            CameraPosLocal: new Vector3(0.0f, -1.05f, -1.45f),
            CameraLookLocal: new Vector3(0.0f, -2.90f, 0.30f), CameraFovDeg: 64.0f),
        ["b26b"] = new(
            ZMin: -1.85f, ZMax: 1.85f, HalfWidth: 0.95f, BottomY: -1.85f, TopY: -0.70f,
            DoorStyle: BombBayDoorStyle.Clamshell, HasCenterCatwalk: false,
            InteriorColor: new Color(0.66f, 0.68f, 0.67f),
            ExteriorColor: new Color(0.44f, 0.44f, 0.41f),
            CameraPosLocal: new Vector3(0.0f, -1.05f, -1.55f),
            CameraLookLocal: new Vector3(0.0f, -3.00f, 0.30f), CameraFovDeg: 64.0f),
        ["he111-h16"] = new(
            ZMin: -1.65f, ZMax: 1.65f, HalfWidth: 0.72f, BottomY: -1.65f, TopY: -0.40f,
            DoorStyle: BombBayDoorStyle.VerticalCells, HasCenterCatwalk: false,
            InteriorColor: new Color(0.46f, 0.46f, 0.40f),
            ExteriorColor: new Color(0.10f, 0.11f, 0.12f),
            CameraPosLocal: new Vector3(0.0f, -0.82f, -1.38f),
            CameraLookLocal: new Vector3(0.0f, -2.85f, 0.25f), CameraFovDeg: 64.0f),
        ["he177"] = new(
            ZMin: -3.15f, ZMax: 3.45f, HalfWidth: 0.72f, BottomY: -1.34f, TopY: -0.22f,
            DoorStyle: BombBayDoorStyle.Clamshell, HasCenterCatwalk: true,
            InteriorColor: new Color(0.46f, 0.46f, 0.40f),
            ExteriorColor: new Color(0.47f, 0.57f, 0.63f),
            CameraPosLocal: new Vector3(0.22f, -1.25f, -2.10f),
            CameraLookLocal: new Vector3(0.0f, -3.20f, 0.65f), CameraFovDeg: 64.0f),
        ["g4m1"] = new(
            ZMin: -3.40f, ZMax: 2.00f, HalfWidth: 0.58f, BottomY: -1.35f, TopY: -0.25f,
            DoorStyle: BombBayDoorStyle.Clamshell, HasCenterCatwalk: false,
            InteriorColor: new Color(0.16f, 0.21f, 0.16f),
            ExteriorColor: new Color(0.61f, 0.63f, 0.59f),
            CameraPosLocal: new Vector3(0.18f, -1.25f, -2.20f),
            CameraLookLocal: new Vector3(0.0f, -3.10f, 0.55f), CameraFovDeg: 64.0f),
        ["ju88-a4"] = new(
            ZMin: -0.95f, ZMax: 0.75f, HalfWidth: 0.68f, BottomY: -1.45f, TopY: -0.40f,
            DoorStyle: BombBayDoorStyle.VerticalCells, HasCenterCatwalk: false,
            InteriorColor: new Color(0.46f, 0.46f, 0.40f),
            ExteriorColor: new Color(0.56f, 0.65f, 0.71f),
            CameraPosLocal: new Vector3(0.0f, -0.80f, -0.75f),
            CameraLookLocal: new Vector3(0.0f, -2.60f, 0.20f), CameraFovDeg: 62.0f),
        ["a20g"] = new(
            ZMin: -1.45f, ZMax: 1.05f, HalfWidth: 0.72f, BottomY: -1.55f, TopY: -0.65f,
            DoorStyle: BombBayDoorStyle.Clamshell, HasCenterCatwalk: false,
            InteriorColor: new Color(0.70f, 0.72f, 0.73f),
            ExteriorColor: new Color(0.44f, 0.44f, 0.41f),
            CameraPosLocal: new Vector3(0.0f, -0.95f, -1.20f),
            CameraLookLocal: new Vector3(0.0f, -2.75f, 0.10f), CameraFovDeg: 62.0f),
        ["mosquito-fb6"] = new(
            ZMin: 0.35f, ZMax: 1.85f, HalfWidth: 0.46f, BottomY: -0.92f, TopY: -0.35f,
            DoorStyle: BombBayDoorStyle.Clamshell, HasCenterCatwalk: false,
            InteriorColor: new Color(0.42f, 0.50f, 0.42f),
            ExteriorColor: new Color(0.61f, 0.62f, 0.62f),
            CameraPosLocal: new Vector3(0.0f, -0.58f, 0.52f),
            CameraLookLocal: new Vector3(0.0f, -2.20f, 1.35f), CameraFovDeg: 60.0f),
        ["ju52-3m"] = new(
            ZMin: -1.80f, ZMax: 1.80f, HalfWidth: 0.72f, BottomY: -1.55f, TopY: -0.40f,
            DoorStyle: BombBayDoorStyle.VerticalCells, HasCenterCatwalk: false,
            InteriorColor: new Color(0.46f, 0.46f, 0.40f),
            ExteriorColor: new Color(0.56f, 0.65f, 0.71f),
            CameraPosLocal: new Vector3(0.0f, -0.85f, -1.50f),
            CameraLookLocal: new Vector3(0.0f, -2.85f, 0.30f), CameraFovDeg: 64.0f),
        ["sm79"] = new(
            ZMin: 0.45f, ZMax: 2.85f, HalfWidth: 0.54f, BottomY: -0.64f, TopY: 0.55f,
            DoorStyle: BombBayDoorStyle.VerticalCells, HasCenterCatwalk: false,
            InteriorColor: new Color(0.31f, 0.35f, 0.33f),
            ExteriorColor: new Color(0.49f, 0.53f, 0.51f),
            CameraPosLocal: new Vector3(0.0f, -0.95f, 3.65f),
            CameraLookLocal: new Vector3(0.0f, -0.65f, 1.65f), CameraFovDeg: 64.0f),
        ["wellington-bx"] = new(
            ZMin: -2.60f, ZMax: 1.80f, HalfWidth: 0.64f, BottomY: -1.76f, TopY: -0.66f,
            DoorStyle: BombBayDoorStyle.Clamshell, HasCenterCatwalk: false,
            InteriorColor: new Color(0.12f, 0.12f, 0.13f),
            ExteriorColor: new Color(0.09f, 0.09f, 0.10f),
            CameraPosLocal: new Vector3(0.0f, -1.19f, -2.10f),
            CameraLookLocal: new Vector3(0.0f, -3.36f, 0.35f), CameraFovDeg: 65.0f),
        ["pe2"] = new(
            ZMin: -1.10f, ZMax: 1.50f, HalfWidth: 0.44f, BottomY: -0.82f, TopY: -0.18f,
            DoorStyle: BombBayDoorStyle.Clamshell, HasCenterCatwalk: false,
            InteriorColor: new Color(0.36f, 0.39f, 0.41f),
            ExteriorColor: new Color(0.45f, 0.62f, 0.72f),
            CameraPosLocal: new Vector3(0.0f, -0.58f, -0.90f),
            CameraLookLocal: new Vector3(0.0f, -2.30f, 0.45f), CameraFovDeg: 62.0f),
        ["il4"] = new(
            ZMin: -1.35f, ZMax: 1.45f, HalfWidth: 0.45f, BottomY: -0.62f, TopY: 0.04f,
            DoorStyle: BombBayDoorStyle.Clamshell, HasCenterCatwalk: false,
            InteriorColor: new Color(0.35f, 0.39f, 0.41f),
            ExteriorColor: new Color(0.45f, 0.60f, 0.71f),
            CameraPosLocal: new Vector3(0.12f, -0.18f, -1.20f),
            CameraLookLocal: new Vector3(0.0f, -2.50f, 0.30f), CameraFovDeg: 64.0f),
        ["tu2"] = new(
            ZMin: -1.45f, ZMax: 1.65f, HalfWidth: 0.48f, BottomY: -0.70f, TopY: -0.02f,
            DoorStyle: BombBayDoorStyle.Clamshell, HasCenterCatwalk: false,
            InteriorColor: new Color(0.35f, 0.39f, 0.41f),
            ExteriorColor: new Color(0.45f, 0.61f, 0.72f),
            CameraPosLocal: new Vector3(0.0f, -0.48f, -1.10f),
            CameraLookLocal: new Vector3(0.0f, -2.40f, 0.55f), CameraFovDeg: 64.0f),
    };

    public static bool TryGetSpec(string aircraftId, out BombBaySpec spec) =>
        Specs.TryGetValue(aircraftId, out spec);

    private readonly BombBaySpec _spec;
    private readonly bool _isCorrugatedJu52;
    private Node3D? _leftDoorPivot;
    private Node3D? _rightDoorPivot;
    private float _openFraction;

    public BombBaySpec Spec => _spec;

    public BombBayVisual(BombBaySpec spec, bool corrugatedSkin = false)
    {
        _spec = spec;
        _isCorrugatedJu52 = corrugatedSkin;
        Name = "BombBayVisual";
        BuildGeometry();
        Visible = false;
    }

    public void SetOpenFraction(float fraction)
    {
        float f = Mathf.Clamp(fraction, 0.0f, 1.0f);
        _openFraction = f;
        Visible = f > 0.005f;
        if (!Visible)
        {
            return;
        }

        if (_spec.DoorStyle == BombBayDoorStyle.RollUp)
        {
            // B-24 corrugated tambour curtains retract upward along curved outer bay wall tracks.
            float bayH = MathF.Max(0.40f, _spec.TopY - _spec.BottomY);
            float lift = f * MathF.Min(0.75f, bayH * 0.56f);
            float roll = f * Mathf.DegToRad(88.0f);
            if (_leftDoorPivot is not null)
            {
                _leftDoorPivot.Position = new Vector3(-_spec.HalfWidth - 0.02f, _spec.BottomY + lift, 0.0f);
                _leftDoorPivot.Rotation = new Vector3(0.0f, 0.0f, roll);
            }
            if (_rightDoorPivot is not null)
            {
                _rightDoorPivot.Position = new Vector3(_spec.HalfWidth + 0.02f, _spec.BottomY + lift, 0.0f);
                _rightDoorPivot.Rotation = new Vector3(0.0f, 0.0f, -roll);
            }
        }
        else if (_spec.DoorStyle != BombBayDoorStyle.VerticalCells)
        {
            float swing = f * Mathf.DegToRad(84.0f);
            if (_leftDoorPivot is not null)
            {
                _leftDoorPivot.Rotation = new Vector3(0.0f, 0.0f, -swing);
            }
            if (_rightDoorPivot is not null)
            {
                _rightDoorPivot.Rotation = new Vector3(0.0f, 0.0f, swing);
            }
        }

        AnimateSecondaryDoors(f);
    }

    public void ComputeCameraLocal(out Vector3 posLocal, out Vector3 lookLocal, out float fovDeg)
    {
        posLocal = _spec.CameraPosLocal;
        lookLocal = _spec.CameraLookLocal;
        fovDeg = _spec.CameraFovDeg;
    }

    private void BuildGeometry()
    {
        float len = _spec.ZMax - _spec.ZMin;
        float zMid = 0.5f * (_spec.ZMin + _spec.ZMax);
        float height = _spec.TopY - _spec.BottomY;
        float yMid = 0.5f * (_spec.TopY + _spec.BottomY);
        float hw = _spec.HalfWidth;

        Material interiorMat = _isCorrugatedJu52
            ? OrdnanceTextureFactory.GetCorrugatedSkinMaterial(_spec.InteriorColor)
            : new StandardMaterial3D
            {
                AlbedoColor = _spec.InteriorColor,
                Roughness = 0.78f,
                Metallic = 0.18f,
            };
        var frameMat = new StandardMaterial3D
        {
            AlbedoColor = _spec.InteriorColor.Darkened(0.28f),
            Roughness = 0.65f,
            Metallic = 0.32f,
        };
        var rackMat = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.18f, 0.19f, 0.20f),
            Roughness = 0.50f,
            Metallic = 0.55f,
        };
        Material doorOuterMat = _spec.DoorStyle == BombBayDoorStyle.RollUp
            ? OrdnanceTextureFactory.GetCorrugatedDoorMaterial(_spec.ExteriorColor)
            : _isCorrugatedJu52
                ? OrdnanceTextureFactory.GetCorrugatedSkinMaterial(_spec.ExteriorColor)
                : new StandardMaterial3D
                {
                    AlbedoColor = _spec.ExteriorColor,
                    Roughness = 0.70f,
                    Metallic = 0.16f,
                };

        // Ceiling, left/right bay walls, and fore/aft pressure bulkheads.
        AddBox(this, new Vector3(hw * 2.0f + 0.06f, 0.04f, len + 0.04f),
            new Vector3(0.0f, _spec.TopY, zMid), interiorMat);
        AddBox(this, new Vector3(0.04f, height, len + 0.04f),
            new Vector3(-hw, yMid, zMid), interiorMat);
        AddBox(this, new Vector3(0.04f, height, len + 0.04f),
            new Vector3(hw, yMid, zMid), interiorMat);
        AddBox(this, new Vector3(hw * 2.0f + 0.04f, height, 0.05f),
            new Vector3(0.0f, yMid, _spec.ZMin), interiorMat);
        AddBox(this, new Vector3(hw * 2.0f + 0.04f, height, 0.05f),
            new Vector3(0.0f, yMid, _spec.ZMax), interiorMat);

        // Longitudinal keel/ceiling beam and optional open-truss upper catwalk (B-17 / B-24).
        AddBox(this, new Vector3(0.10f, 0.12f, len),
            new Vector3(0.0f, _spec.TopY - 0.06f, zMid), frameMat);
        if (_spec.HasCenterCatwalk)
        {
            float plankY = _spec.TopY - 0.24f;
            AddBox(this, new Vector3(0.20f, 0.03f, len * 0.96f),
                new Vector3(0.0f, plankY, zMid), rackMat);
            for (int i = 0; i <= 4; i++)
            {
                float zPost = Mathf.Lerp(_spec.ZMin + 0.24f, _spec.ZMax - 0.24f, i / 4.0f);
                AddBox(this, new Vector3(0.04f, 0.22f, 0.04f),
                    new Vector3(0.0f, _spec.TopY - 0.13f, zPost), frameMat);
            }
        }

        // B-24J dual bay central divider bulkhead.
        if (_spec.DoorStyle == BombBayDoorStyle.RollUp)
        {
            AddBox(this, new Vector3(hw * 1.96f, height * 0.94f, 0.06f),
                new Vector3(0.0f, yMid, zMid), frameMat);
        }

        // Transverse fuselage ribs and bomb-rack carrier crossbeams every ~0.85 m.
        int ribCount = Math.Max(3, (int)MathF.Round(len / 0.85f));
        for (int i = 0; i <= ribCount; i++)
        {
            float zPos = Mathf.Lerp(_spec.ZMin + 0.18f, _spec.ZMax - 0.18f, (float)i / ribCount);
            AddBox(this, new Vector3(0.05f, height - 0.04f, 0.045f),
                new Vector3(-hw + 0.03f, yMid, zPos), frameMat);
            AddBox(this, new Vector3(0.05f, height - 0.04f, 0.045f),
                new Vector3(hw - 0.03f, yMid, zPos), frameMat);
            AddBox(this, new Vector3(hw * 1.92f, 0.06f, 0.06f),
                new Vector3(0.0f, _spec.TopY - 0.10f, zPos), rackMat);
        }

        // Longitudinal bomb-shackle rails for port & starboard columns.
        float railOffset = hw * 0.56f;
        AddBox(this, new Vector3(0.06f, 0.07f, len * 0.94f),
            new Vector3(-railOffset, _spec.TopY - 0.14f, zMid), rackMat);
        AddBox(this, new Vector3(0.06f, 0.07f, len * 0.94f),
            new Vector3(railOffset, _spec.TopY - 0.14f, zMid), rackMat);

        if (_spec.DoorStyle == BombBayDoorStyle.VerticalCells)
        {
            BuildVerticalCellsInteriorAndDoors(hw, len, height, zMid, yMid, interiorMat, frameMat, rackMat, doorOuterMat);
        }
        else
        {
            _leftDoorPivot = new Node3D
            {
                Name = "BombBayDoorL",
                Position = new Vector3(-hw, _spec.BottomY, 0.0f),
            };
            _rightDoorPivot = new Node3D
            {
                Name = "BombBayDoorR",
                Position = new Vector3(hw, _spec.BottomY, 0.0f),
            };
            AddChild(_leftDoorPivot);
            AddChild(_rightDoorPivot);
            BuildDoorLeaf(_leftDoorPivot, isLeft: true, hw, len, zMid, interiorMat, frameMat, doorOuterMat);
            BuildDoorLeaf(_rightDoorPivot, isLeft: false, hw, len, zMid, interiorMat, frameMat, doorOuterMat);
        }

        if (_spec.WingCells is { Length: > 0 })
        {
            BuildWingCellWellsAndDoors(interiorMat, frameMat, rackMat, doorOuterMat);
        }

        // Local bay fill light so yellow HE bands, ribs, and racks read cleanly inside shadowed bays.
        AddChild(new OmniLight3D
        {
            Name = "BombBayLight",
            Position = new Vector3(0.0f, _spec.TopY - 0.25f, zMid),
            LightColor = new Color(1.0f, 0.96f, 0.88f),
            LightEnergy = 1.15f,
            OmniRange = 9.0f,
            OmniAttenuation = 1.15f,
            ShadowEnabled = false,
        });
    }

    private static void BuildDoorLeaf(
        Node3D pivot, bool isLeft, float hw, float len, float zMid,
        Material interiorMat, Material frameMat, Material exteriorMat)
    {
        float sign = isLeft ? 1.0f : -1.0f;
        float leafWidth = MathF.Max(0.08f, hw - 0.01f);
        float cx = sign * (leafWidth * 0.5f);

        AddBox(pivot, new Vector3(leafWidth, 0.016f, len),
            new Vector3(cx, -0.010f, zMid), exteriorMat);
        AddBox(pivot, new Vector3(MathF.Max(0.04f, leafWidth - 0.02f), 0.016f, MathF.Max(0.06f, len - 0.04f)),
            new Vector3(cx, 0.006f, zMid), interiorMat);
        AddBox(pivot, new Vector3(0.025f, 0.030f, MathF.Max(0.06f, len - 0.06f)),
            new Vector3(sign * leafWidth * 0.28f, 0.022f, zMid), frameMat);
        AddBox(pivot, new Vector3(0.025f, 0.030f, MathF.Max(0.06f, len - 0.06f)),
            new Vector3(sign * leafWidth * 0.72f, 0.022f, zMid), frameMat);

        int ribs = Math.Max(2, (int)MathF.Round(len / 0.75f));
        for (int i = 0; i <= ribs; i++)
        {
            float zPos = Mathf.Lerp(zMid - len * 0.46f, zMid + len * 0.46f, (float)i / ribs);
            AddBox(pivot, new Vector3(MathF.Max(0.04f, leafWidth - 0.02f), 0.028f, 0.03f),
                new Vector3(cx, 0.020f, zPos), frameMat);
        }
    }

    private static void AddBox(Node3D parent, Vector3 size, Vector3 pos, Material mat)
    {
        parent.AddChild(new MeshInstance3D
        {
            Mesh = new BoxMesh { Size = size },
            MaterialOverride = mat,
            Position = pos,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        });
    }
}
