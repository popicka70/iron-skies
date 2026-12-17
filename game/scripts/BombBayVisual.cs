using System;
using System.Collections.Generic;
using Godot;

namespace IronSkies.Game;

public enum BombBayDoorStyle
{
    Clamshell = 0,
    RollUp = 1,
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
    float CameraFovDeg);

/// <summary>
/// Procedural WW2 heavy-bomber bomb-bay interior (bulkheads, side ribs, ceiling spar,
/// transverse shackle beams, optional centre catwalk, local bay illumination) and
/// animated clamshell / roll-up bay doors. Built lazily when a bomb bay opens.
/// </summary>
public sealed partial class BombBayVisual : Node3D
{
    private static readonly Dictionary<string, BombBaySpec> Specs = new(StringComparer.Ordinal)
    {
        ["b17g"] = new(
            ZMin: -1.55f,
            ZMax: 2.55f,
            HalfWidth: 0.72f,
            BottomY: -2.18f,
            TopY: -0.60f,
            DoorStyle: BombBayDoorStyle.Clamshell,
            HasCenterCatwalk: true,
            InteriorColor: new Color(0.25f, 0.34f, 0.20f),
            ExteriorColor: new Color(0.24f, 0.27f, 0.20f),
            CameraPosLocal: new Vector3(0.14f, -0.92f, -1.32f),
            CameraLookLocal: new Vector3(0.0f, -3.20f, 1.35f),
            CameraFovDeg: 58.0f),
        ["lancaster-b1"] = new(
            ZMin: -3.15f,
            ZMax: 3.55f,
            HalfWidth: 0.68f,
            BottomY: -1.42f,
            TopY: -0.18f,
            DoorStyle: BombBayDoorStyle.Clamshell,
            HasCenterCatwalk: false,
            InteriorColor: new Color(0.32f, 0.37f, 0.31f),
            ExteriorColor: new Color(0.11f, 0.11f, 0.12f),
            CameraPosLocal: new Vector3(0.0f, -0.34f, -2.90f),
            CameraLookLocal: new Vector3(0.0f, -2.75f, 1.15f),
            CameraFovDeg: 60.0f),
        ["b24j"] = new(
            ZMin: -0.65f,
            ZMax: 3.80f,
            HalfWidth: 0.84f,
            BottomY: -1.78f,
            TopY: -0.38f,
            DoorStyle: BombBayDoorStyle.RollUp,
            HasCenterCatwalk: true,
            InteriorColor: new Color(0.27f, 0.35f, 0.21f),
            ExteriorColor: new Color(0.26f, 0.28f, 0.21f),
            CameraPosLocal: new Vector3(0.14f, -0.72f, -0.42f),
            CameraLookLocal: new Vector3(0.0f, -3.00f, 1.85f),
            CameraFovDeg: 60.0f),
        ["halifax-b3"] = new(
            ZMin: -2.60f,
            ZMax: 2.60f,
            HalfWidth: 0.68f,
            BottomY: -1.46f,
            TopY: -0.20f,
            DoorStyle: BombBayDoorStyle.Clamshell,
            HasCenterCatwalk: false,
            InteriorColor: new Color(0.32f, 0.37f, 0.31f),
            ExteriorColor: new Color(0.11f, 0.11f, 0.12f),
            CameraPosLocal: new Vector3(0.0f, -0.36f, -2.35f),
            CameraLookLocal: new Vector3(0.0f, -2.65f, 0.95f),
            CameraFovDeg: 60.0f),
    };

    public static bool TryGetSpec(string aircraftId, out BombBaySpec spec) =>
        Specs.TryGetValue(aircraftId, out spec);

    private readonly BombBaySpec _spec;
    private Node3D? _leftDoorPivot;
    private Node3D? _rightDoorPivot;
    private float _openFraction;

    public BombBaySpec Spec => _spec;

    public BombBayVisual(BombBaySpec spec)
    {
        _spec = spec;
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
            // B-24 corrugated doors retract upward and fold cleanly along the outer bay walls.
            float lift = f * 0.55f;
            float roll = f * Mathf.DegToRad(86.0f);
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
        else
        {
            // Hinged clamshell doors swing downward past vertical (0 -> 84 deg):
            // left leaf (+X from -hw) rotates -swing around +Z; right leaf (-X from +hw) rotates +swing.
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

        var interiorMat = new StandardMaterial3D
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
        var doorOuterMat = new StandardMaterial3D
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
            AddBox(this, new Vector3(0.18f, 0.03f, len * 0.96f),
                new Vector3(0.0f, plankY, zMid), rackMat);
            for (int i = 0; i <= 4; i++)
            {
                float zPost = Mathf.Lerp(_spec.ZMin + 0.24f, _spec.ZMax - 0.24f, i / 4.0f);
                AddBox(this, new Vector3(0.04f, 0.22f, 0.04f),
                    new Vector3(0.0f, _spec.TopY - 0.13f, zPost), frameMat);
            }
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

        // Hinged left & right doors (pivot along outer lower sill).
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

        // Subtle local bay light so internal racks, ribs, and bombs read clearly on film.
        var bayLight = new OmniLight3D
        {
            Name = "BombBayLight",
            Position = new Vector3(0.0f, _spec.TopY - 0.25f, zMid),
            LightColor = new Color(1.0f, 0.95f, 0.86f),
            LightEnergy = 0.55f,
            OmniRange = 7.5f,
            OmniAttenuation = 1.4f,
            ShadowEnabled = false,
        };
        AddChild(bayLight);
    }

    private static void BuildDoorLeaf(
        Node3D pivot,
        bool isLeft,
        float hw,
        float len,
        float zMid,
        Material interiorMat,
        Material frameMat,
        Material exteriorMat)
    {
        float sign = isLeft ? 1.0f : -1.0f;
        float leafWidth = hw - 0.01f;
        float cx = sign * (leafWidth * 0.5f);

        // Exterior skin + interior painted liner.
        AddBox(pivot, new Vector3(leafWidth, 0.016f, len),
            new Vector3(cx, -0.010f, zMid), exteriorMat);
        AddBox(pivot, new Vector3(leafWidth - 0.02f, 0.016f, len - 0.04f),
            new Vector3(cx, 0.006f, zMid), interiorMat);

        // Longitudinal stiffener stringers on the door interior.
        AddBox(pivot, new Vector3(0.025f, 0.030f, len - 0.06f),
            new Vector3(sign * leafWidth * 0.28f, 0.022f, zMid), frameMat);
        AddBox(pivot, new Vector3(0.025f, 0.030f, len - 0.06f),
            new Vector3(sign * leafWidth * 0.72f, 0.022f, zMid), frameMat);

        // Transverse door frames.
        int ribs = Math.Max(4, (int)MathF.Round(len / 0.75f));
        for (int i = 0; i <= ribs; i++)
        {
            float zPos = Mathf.Lerp(zMid - len * 0.46f, zMid + len * 0.46f, (float)i / ribs);
            AddBox(pivot, new Vector3(leafWidth - 0.02f, 0.028f, 0.03f),
                new Vector3(cx, 0.020f, zPos), frameMat);
        }
    }

    private static void AddBox(Node3D parent, Vector3 size, Vector3 pos, Material mat)
    {
        var mesh = new MeshInstance3D
        {
            Mesh = new BoxMesh { Size = size },
            MaterialOverride = mat,
            Position = pos,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
        parent.AddChild(mesh);
    }
}
