using System;
using Godot;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game;

public sealed partial class BombBayVisual : Node3D
{
    private readonly struct WingCellDoorPair
    {
        public readonly Node3D Left;
        public readonly Node3D Right;

        public WingCellDoorPair(Node3D left, Node3D right)
        {
            Left = left;
            Right = right;
        }
    }

    private readonly System.Collections.Generic.List<WingCellDoorPair> _wingCellDoors = new();
    private readonly System.Collections.Generic.List<WingCellDoorPair> _trapDoors = new();

    /// <summary>Converts an engine-free <see cref="IronSkies.FlightModel.Combat.BombBaySpec"/> from <c>bombing.json</c> into visual bounds/colors.</summary>
    public static BombBaySpec FromCombatSpec(IronSkies.FlightModel.Combat.BombBaySpec src)
    {
        BombBayDoorStyle style = src.Style switch
        {
            BombBayStyle.RollUp => BombBayDoorStyle.RollUp,
            BombBayStyle.VerticalCells => BombBayDoorStyle.VerticalCells,
            BombBayStyle.WingCells => BombBayDoorStyle.WingCells,
            _ => BombBayDoorStyle.Clamshell,
        };
        return new BombBaySpec(
            ZMin: (float)src.ZMin,
            ZMax: (float)src.ZMax,
            HalfWidth: (float)src.HalfWidth,
            BottomY: (float)src.BottomY,
            TopY: (float)src.TopY,
            DoorStyle: style,
            HasCenterCatwalk: src.HasCenterCatwalk,
            InteriorColor: new Color((float)src.InteriorColor.R, (float)src.InteriorColor.G, (float)src.InteriorColor.B),
            ExteriorColor: new Color((float)src.ExteriorColor.R, (float)src.ExteriorColor.G, (float)src.ExteriorColor.B),
            CameraPosLocal: new Vector3((float)src.CameraPosLocal.X, (float)src.CameraPosLocal.Y, (float)src.CameraPosLocal.Z),
            CameraLookLocal: new Vector3((float)src.CameraLookLocal.X, (float)src.CameraLookLocal.Y, (float)src.CameraLookLocal.Z),
            CameraFovDeg: (float)src.CameraFovDeg,
            WingCells: src.WingCells.Length > 0 ? src.WingCells : null);
    }

    private void BuildVerticalCellsInteriorAndDoors(
        float hw, float len, float height, float zMid, float yMid,
        Material interiorMat, Material frameMat, Material rackMat, Material doorOuterMat)
    {
        // Vertical magazine sleeves (He 111 ESAC 250/IX 2x4 grid, Ju 88 fore/aft, Ju 52 twin-row chutes).
        int cellRows = Math.Clamp((int)MathF.Round(len / 0.80f), 2, 5);
        float cellLen = len / cellRows;

        // Open centerline truss spine posts & upper divider beams (keeps sightline clear in bay cam).
        AddBox(this, new Vector3(0.045f, 0.14f, len),
            new Vector3(0.0f, _spec.TopY - 0.10f, zMid), frameMat);

        for (int i = 1; i < cellRows; i++)
        {
            float zDiv = _spec.ZMin + i * cellLen;
            AddBox(this, new Vector3(hw * 1.96f, 0.08f, 0.04f),
                new Vector3(0.0f, _spec.TopY - 0.10f, zDiv), frameMat);
            AddBox(this, new Vector3(0.04f, height * 0.72f, 0.04f),
                new Vector3(0.0f, _spec.TopY - height * 0.36f, zDiv), frameMat);
        }

        // Ribbed guide rails inside each vertical cell + individual hinged belly trap-door pairs.
        for (int i = 0; i < cellRows; i++)
        {
            float z0 = _spec.ZMin + i * cellLen;
            float zc = z0 + cellLen * 0.5f;
            for (int side = -1; side <= 1; side += 2)
            {
                float cx = side * hw * 0.50f;
                AddBox(this, new Vector3(0.04f, height * 0.86f, 0.04f),
                    new Vector3(cx - hw * 0.34f, yMid, zc), rackMat);
                AddBox(this, new Vector3(0.04f, height * 0.86f, 0.04f),
                    new Vector3(cx + hw * 0.34f, yMid, zc), rackMat);
                // Top suspension cross-pin bracket for nose-up vertical bombs.
                AddBox(this, new Vector3(hw * 0.72f, 0.04f, 0.05f),
                    new Vector3(cx, _spec.TopY - 0.09f, zc), rackMat);
            }

            float leafW = hw - 0.015f;
            var left = new Node3D
            {
                Name = $"TrapDoorL_{i}",
                Position = new Vector3(-hw, _spec.BottomY, zc),
            };
            var right = new Node3D
            {
                Name = $"TrapDoorR_{i}",
                Position = new Vector3(hw, _spec.BottomY, zc),
            };
            AddChild(left);
            AddChild(right);
            BuildDoorLeaf(left, isLeft: true, leafW + 0.01f, cellLen - 0.03f, 0.0f, interiorMat, frameMat, doorOuterMat);
            BuildDoorLeaf(right, isLeft: false, leafW + 0.01f, cellLen - 0.03f, 0.0f, interiorMat, frameMat, doorOuterMat);
            _trapDoors.Add(new WingCellDoorPair(left, right));
        }
    }

    private void BuildWingCellWellsAndDoors(Material interiorMat, Material frameMat, Material rackMat, Material doorOuterMat)
    {
        if (_spec.WingCells is null || _spec.WingCells.Length == 0)
        {
            return;
        }

        for (int i = 0; i < _spec.WingCells.Length; i++)
        {
            WingCellSpec wc = _spec.WingCells[i];
            float wx = (float)wc.XLocal;
            float wy = (float)wc.YLocal;
            float wz = (float)wc.ZLocal;
            float w = (float)wc.Width;
            float l = (float)wc.Length;
            float cellH = 0.42f;
            float yMid = wy + cellH * 0.5f;

            // Narrow inner-wing bomb cell enclosure (top beam + side walls + fore/aft bulkheads).
            AddBox(this, new Vector3(w + 0.04f, 0.03f, l + 0.04f), new Vector3(wx, wy + cellH, wz), interiorMat);
            AddBox(this, new Vector3(0.028f, cellH, l), new Vector3(wx - w * 0.5f, yMid, wz), interiorMat);
            AddBox(this, new Vector3(0.028f, cellH, l), new Vector3(wx + w * 0.5f, yMid, wz), interiorMat);
            AddBox(this, new Vector3(w, cellH, 0.03f), new Vector3(wx, yMid, wz - l * 0.5f), frameMat);
            AddBox(this, new Vector3(w, cellH, 0.03f), new Vector3(wx, yMid, wz + l * 0.5f), frameMat);
            // Overhead wing-cell release beam.
            AddBox(this, new Vector3(0.04f, 0.045f, l * 0.90f), new Vector3(wx, wy + cellH - 0.04f, wz), rackMat);

            // Twin hinged chordwise wing-cell door leaves.
            float hw = w * 0.5f;
            var left = new Node3D
            {
                Name = $"WingCellDoorL_{i}",
                Position = new Vector3(wx - hw, wy, wz),
            };
            var right = new Node3D
            {
                Name = $"WingCellDoorR_{i}",
                Position = new Vector3(wx + hw, wy, wz),
            };
            AddChild(left);
            AddChild(right);
            BuildDoorLeaf(left, isLeft: true, hw, l, 0.0f, interiorMat, frameMat, doorOuterMat);
            BuildDoorLeaf(right, isLeft: false, hw, l, 0.0f, interiorMat, frameMat, doorOuterMat);
            _wingCellDoors.Add(new WingCellDoorPair(left, right));
        }
    }

    private void AnimateSecondaryDoors(float f)
    {
        float swingTrap = f * Mathf.DegToRad(85.0f);
        for (int i = 0; i < _trapDoors.Count; i++)
        {
            _trapDoors[i].Left.Rotation = new Vector3(0.0f, 0.0f, -swingTrap);
            _trapDoors[i].Right.Rotation = new Vector3(0.0f, 0.0f, swingTrap);
        }

        float swingWing = f * Mathf.DegToRad(82.0f);
        for (int i = 0; i < _wingCellDoors.Count; i++)
        {
            _wingCellDoors[i].Left.Rotation = new Vector3(0.0f, 0.0f, -swingWing);
            _wingCellDoors[i].Right.Rotation = new Vector3(0.0f, 0.0f, swingWing);
        }
    }
}
