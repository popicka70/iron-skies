using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// Builds persistent external attachment hardware (pylons, sway braces, <c>ETC</c>/<c>PVC</c>/<c>ER 4</c>/
/// <c>Wikingerschiff</c>, US <c>B-7</c>/<c>B-10</c>, RAF carriers &amp; flush slipper plates, <c>RP-3</c>
/// Mk III steel rails, <c>HVAR</c> zero-length stubs, <c>WGr 21</c> mortar launcher tubes, and wooden
/// <c>R4M</c> comb racks) on a dedicated non-released root so empty racks stay attached to the airframe
/// after bombs, rockets, and drop tanks drop (ADR-0015 / ADR-0030).
/// </summary>
public static class OrdnanceRackBuilder
{
    public static Node3D BuildPersistentRacks(
        LoadoutDefinition? loadout,
        IReadOnlyDictionary<string, StoreDefinition>? catalogue,
        string aircraftId)
    {
        var root = new Node3D { Name = "PersistentRacks" };
        if (loadout is null || catalogue is null)
        {
            return root;
        }

        bool er4Built = false;
        float r4mMinXLeft = float.PositiveInfinity, r4mMaxXLeft = float.NegativeInfinity;
        float r4mMinZLeft = float.PositiveInfinity, r4mMaxZLeft = float.NegativeInfinity;
        float r4mTopYLeft = float.NegativeInfinity;
        float r4mMinXRight = float.PositiveInfinity, r4mMaxXRight = float.NegativeInfinity;
        float r4mMinZRight = float.PositiveInfinity, r4mMaxZRight = float.NegativeInfinity;
        float r4mTopYRight = float.NegativeInfinity;

        float er4SumX = 0f, er4SumY = 0f, er4SumZ = 0f;
        int er4Count = 0;

        for (int s = 0; s < loadout.Stations.Length; s++)
        {
            StoreStation station = loadout.Stations[s];
            if (IsInternalStation(station))
            {
                continue;
            }
            if (!catalogue.TryGetValue(station.StoreId, out StoreDefinition? store))
            {
                continue;
            }

            string rackStyle = !string.IsNullOrWhiteSpace(station.RackStyle)
                ? station.RackStyle!
                : InferRackStyle(store, aircraftId);
            float r = (float)store.EffectiveVisualDiameterM * 0.5f;

            if (rackStyle.Equals("er4", StringComparison.OrdinalIgnoreCase))
            {
                Vector3 lp = BodyToLocal(station.PositionBody);
                er4SumX += lp.X;
                er4SumY += lp.Y + r;
                er4SumZ += lp.Z;
                er4Count++;
                // Small individual cradle clamp above each SC 50 / SD 50 bomb.
                AddEr4Cradle(root, lp, r);
                continue;
            }

            if (rackStyle.Equals("r4m-comb", StringComparison.OrdinalIgnoreCase))
            {
                Vector3 lp = BodyToLocal(station.PositionBody);
                float topY = lp.Y + r + 0.01f;
                if (lp.X < 0f)
                {
                    r4mMinXLeft = Mathf.Min(r4mMinXLeft, lp.X);
                    r4mMaxXLeft = Mathf.Max(r4mMaxXLeft, lp.X);
                    r4mMinZLeft = Mathf.Min(r4mMinZLeft, lp.Z);
                    r4mMaxZLeft = Mathf.Max(r4mMaxZLeft, lp.Z);
                    r4mTopYLeft = Mathf.Max(r4mTopYLeft, topY);
                }
                else
                {
                    r4mMinXRight = Mathf.Min(r4mMinXRight, lp.X);
                    r4mMaxXRight = Mathf.Max(r4mMaxXRight, lp.X);
                    r4mMinZRight = Mathf.Min(r4mMinZRight, lp.Z);
                    r4mMaxZRight = Mathf.Max(r4mMaxZRight, lp.Z);
                    r4mTopYRight = Mathf.Max(r4mTopYRight, topY);
                }
                continue;
            }

            for (int n = 0; n < station.Count; n++)
            {
                float lateral = (float)(n - (station.Count - 1) * 0.5)
                    * ((float)store.EffectiveVisualDiameterM + 0.06f);
                Vector3 local = BodyToLocal(station.PositionBody) + new Vector3(lateral, 0.0f, 0.0f);
                BuildSingleRack(root, rackStyle, local, store);
            }
        }

        if (er4Count > 0 && !er4Built)
        {
            er4Built = true;
            BuildEr4Adapter(root, new Vector3(er4SumX / er4Count, er4SumY / er4Count, er4SumZ / er4Count));
        }
        if (r4mMaxXLeft > r4mMinXLeft - 0.01f && float.IsFinite(r4mTopYLeft))
        {
            BuildR4mCombRack(root, r4mMinXLeft, r4mMaxXLeft, r4mMinZLeft, r4mMaxZLeft, r4mTopYLeft);
        }
        if (r4mMaxXRight > r4mMinXRight - 0.01f && float.IsFinite(r4mTopYRight))
        {
            BuildR4mCombRack(root, r4mMinXRight, r4mMaxXRight, r4mMinZRight, r4mMaxZRight, r4mTopYRight);
        }

        return root;
    }

    internal static bool IsInternalStation(StoreStation station)
    {
        if (station.Internal)
        {
            return true;
        }
        return station.BayGroup is not null
            && (station.BayGroup.Equals("fuselage-bay", StringComparison.OrdinalIgnoreCase)
                || station.BayGroup.Equals("wing-cell", StringComparison.OrdinalIgnoreCase)
                || station.BayGroup.Equals("vertical-cell", StringComparison.OrdinalIgnoreCase));
    }

    private static string InferRackStyle(StoreDefinition store, string aircraftId)
    {
        if (store.Kind == StoreKind.Rocket)
        {
            return store.Id switch
            {
                "rp3-60" => "rp3-rail",
                "hvar-5in" => "hvar-stub",
                "wgr-21" => "wgr21-tube",
                "r4m-orkan" => "r4m-comb",
                "rs-82" => "ro82-rail",
                "rs-132" => "ro132-rail",
                _ => "rp3-rail",
            };
        }
        if (store.Id.Contains("slipper", StringComparison.OrdinalIgnoreCase))
        {
            return "raf-slipper-flush";
        }
        if (store.Id.StartsWith("fab-", StringComparison.OrdinalIgnoreCase)
            || aircraftId.StartsWith("la5", StringComparison.Ordinal)
            || aircraftId.StartsWith("yak", StringComparison.Ordinal)
            || aircraftId.StartsWith("il2", StringComparison.Ordinal)
            || aircraftId.StartsWith("pe2", StringComparison.Ordinal)
            || aircraftId.StartsWith("tu2", StringComparison.Ordinal))
        {
            return "vvs-der";
        }
        if (aircraftId.StartsWith("ju88", StringComparison.Ordinal) || aircraftId.StartsWith("he111", StringComparison.Ordinal))
        {
            return "pvc-1006";
        }
        if (aircraftId.StartsWith("me262", StringComparison.Ordinal))
        {
            return "wikingerschiff";
        }
        if (aircraftId.StartsWith("fw190-a", StringComparison.Ordinal))
        {
            return "etc-501";
        }
        if (aircraftId.StartsWith("fw190-d", StringComparison.Ordinal) || aircraftId.StartsWith("ar234", StringComparison.Ordinal))
        {
            return "etc-503";
        }
        if (aircraftId.StartsWith("bf109", StringComparison.Ordinal) || aircraftId.StartsWith("bf110", StringComparison.Ordinal))
        {
            return "etc-500";
        }
        if (aircraftId.StartsWith("spitfire", StringComparison.Ordinal)
            || aircraftId.StartsWith("typhoon", StringComparison.Ordinal)
            || aircraftId.StartsWith("tempest", StringComparison.Ordinal)
            || aircraftId.StartsWith("mosquito", StringComparison.Ordinal))
        {
            return "raf-carrier";
        }
        return aircraftId.StartsWith("p38", StringComparison.Ordinal) ? "us-pylon-b10" : "us-pylon-b7";
    }

    private static void BuildSingleRack(Node3D parent, string style, Vector3 storeCenter, StoreDefinition store)
    {
        float r = (float)store.EffectiveVisualDiameterM * 0.5f;
        float topY = storeCenter.Y + r;
        Material bodyMat = OrdnanceTextureFactory.PylonMaterialForStyle(style);
        Material steel = OrdnanceTextureFactory.DarkSteel;
        Material gun = OrdnanceTextureFactory.Gunmetal;

        switch (style.ToLowerInvariant())
        {
            case "rp3-rail":
                BuildRp3Rail(parent, storeCenter, r, bodyMat, steel);
                break;
            case "hvar-stub":
                BuildHvarStub(parent, storeCenter, r, steel);
                break;
            case "wgr21-tube":
                BuildWgr21Tube(parent, storeCenter, bodyMat, steel, gun);
                break;
            case "ro82-rail":
                BuildRoRail(parent, storeCenter, r, railLen: 0.82f, railWidth: 0.044f, bodyMat, steel);
                break;
            case "ro132-rail":
                BuildRoRail(parent, storeCenter, r, railLen: 1.08f, railWidth: 0.058f, bodyMat, steel);
                break;
            case "vvs-der":
            case "vvs-pylon":
                BuildStreamlinedPylon(parent, new Vector3(storeCenter.X, topY, storeCenter.Z), 0.68f, 0.14f, 0.14f, r, bodyMat, steel, isLuftwaffe: false);
                break;
            case "raf-slipper-flush":
                BuildSlipperFlushPlate(parent, storeCenter, r, steel, gun);
                break;
            case "raf-carrier":
                BuildStreamlinedPylon(parent, new Vector3(storeCenter.X, topY, storeCenter.Z), 0.72f, 0.13f, 0.15f, r, bodyMat, steel, isLuftwaffe: false);
                break;
            case "pvc-1006":
                BuildStreamlinedPylon(parent, new Vector3(storeCenter.X, topY, storeCenter.Z), 1.08f, 0.24f, 0.20f, r, bodyMat, steel, isLuftwaffe: true);
                break;
            case "etc-504":
                BuildStreamlinedPylon(parent, new Vector3(storeCenter.X, topY, storeCenter.Z), 0.86f, 0.19f, 0.18f, r, bodyMat, steel, isLuftwaffe: true);
                break;
            case "etc-503":
            case "etc-501":
            case "etc-500":
                BuildStreamlinedPylon(parent, new Vector3(storeCenter.X, topY, storeCenter.Z), 0.68f, 0.15f, 0.15f, r, bodyMat, steel, isLuftwaffe: true);
                break;
            case "wikingerschiff":
                BuildStreamlinedPylon(parent, new Vector3(storeCenter.X, topY, storeCenter.Z), 0.62f, 0.12f, 0.12f, r, bodyMat, steel, isLuftwaffe: true);
                break;
            case "us-pylon-b10":
                BuildStreamlinedPylon(parent, new Vector3(storeCenter.X, topY, storeCenter.Z), 0.86f, 0.17f, 0.24f, r, bodyMat, steel, isLuftwaffe: false);
                break;
            default: // us-pylon-b7 and any future external bomb pylon
                BuildStreamlinedPylon(parent, new Vector3(storeCenter.X, topY, storeCenter.Z), 0.74f, 0.15f, 0.19f, r, bodyMat, steel, isLuftwaffe: false);
                break;
        }
    }

    private static void BuildStreamlinedPylon(
        Node3D parent, Vector3 contactTop, float length, float width, float height,
        float storeRadius, Material bodyMat, Material steel, bool isLuftwaffe)
    {
        var g = new Node3D { Position = contactTop };
        // Core faired pylon beam + tapered fore/aft cones.
        AddBox(g, new Vector3(width, height, length * 0.62f), new Vector3(0f, height * 0.5f, 0f), bodyMat);
        AddBox(g, new Vector3(width * 0.72f, height * 0.78f, length * 0.24f), new Vector3(0f, height * 0.58f, -length * 0.40f), bodyMat);
        AddBox(g, new Vector3(width * 0.64f, height * 0.70f, length * 0.28f), new Vector3(0f, height * 0.60f, length * 0.40f), bodyMat);
        // Recessed central hook crutch cavity & lug jaws.
        AddBox(g, new Vector3(width * 0.42f, 0.045f, isLuftwaffe ? 0.16f : 0.42f), new Vector3(0f, 0.015f, 0f), steel);
        // Four angled screw-down sway braces (Pendelstützen / B-7 sway pads) kissing store shoulders.
        float braceDrop = Mathf.Clamp(storeRadius * 0.34f, 0.03f, 0.11f);
        float spreadX = MathF.Max(width * 0.65f, storeRadius * 0.56f);
        float spreadZ = length * 0.24f;
        for (int sx = -1; sx <= 1; sx += 2)
        {
            for (int sz = -1; sz <= 1; sz += 2)
            {
                var brace = new MeshInstance3D
                {
                    Mesh = new BoxMesh { Size = new Vector3(0.022f, braceDrop * 1.45f, 0.028f) },
                    MaterialOverride = steel,
                    Position = new Vector3(sx * spreadX * 0.72f, -braceDrop * 0.30f + 0.03f, sz * spreadZ),
                    Rotation = new Vector3(0f, 0f, sx * 0.62f),
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                };
                g.AddChild(brace);
            }
        }
        parent.AddChild(g);
    }

    private static void BuildEr4Adapter(Node3D parent, Vector3 centerTop)
    {
        Material bodyMat = OrdnanceTextureFactory.PylonMaterialForStyle("er4");
        Material steel = OrdnanceTextureFactory.DarkSteel;
        var g = new Node3D { Position = centerTop + new Vector3(0f, 0.06f, 0f) };
        // Centerline ETC wedge fairing + broad cross trapeze plate spanning the 4 SC 50 stations.
        AddBox(g, new Vector3(0.22f, 0.14f, 0.72f), new Vector3(0f, 0.10f, 0f), bodyMat);
        AddBox(g, new Vector3(0.58f, 0.045f, 0.76f), new Vector3(0f, 0.01f, 0f), bodyMat);
        AddBox(g, new Vector3(0.56f, 0.025f, 0.04f), new Vector3(0f, -0.02f, -0.28f), steel);
        AddBox(g, new Vector3(0.56f, 0.025f, 0.04f), new Vector3(0f, -0.02f, 0.28f), steel);
        parent.AddChild(g);
    }

    private static void AddEr4Cradle(Node3D parent, Vector3 storeCenter, float r)
    {
        Material steel = OrdnanceTextureFactory.DarkSteel;
        AddBox(parent, new Vector3(0.08f, 0.045f, 0.16f), storeCenter + new Vector3(0f, r + 0.02f, 0f), steel);
    }

    private static void BuildSlipperFlushPlate(Node3D parent, Vector3 storeCenter, float r, Material steel, Material gun)
    {
        // Spitfire belly conformal slipper tank leaves ONLY a minimal flush quick-release plate & spigot.
        float topY = storeCenter.Y + r * 0.72f * 0.22f;
        AddBox(parent, new Vector3(0.24f, 0.022f, 0.56f), new Vector3(storeCenter.X, topY + 0.014f, storeCenter.Z), steel);
        AddBox(parent, new Vector3(0.05f, 0.032f, 0.08f), new Vector3(storeCenter.X, topY + 0.005f, storeCenter.Z - 0.12f), gun);
    }

    private static void BuildRp3Rail(Node3D parent, Vector3 storeCenter, float r, Material railMat, Material steel)
    {
        var g = new Node3D { Position = new Vector3(storeCenter.X, storeCenter.Y + r + 0.045f, storeCenter.Z) };
        // Mk III steel I-beam/U-channel launch rail (1.30 m long) + front/rear teardrop wing struts.
        AddBox(g, new Vector3(0.068f, 0.016f, 1.30f), new Vector3(0f, 0.020f, 0.04f), railMat);
        AddBox(g, new Vector3(0.026f, 0.042f, 1.30f), new Vector3(0f, 0.0f, 0.04f), railMat);
        AddBox(g, new Vector3(0.072f, 0.012f, 1.30f), new Vector3(0f, -0.020f, 0.04f), railMat);
        // Teardrop mounting struts attaching rail up into the wing lower skin.
        AddBox(g, new Vector3(0.036f, 0.11f, 0.14f), new Vector3(0f, 0.075f, -0.34f), steel);
        AddBox(g, new Vector3(0.036f, 0.11f, 0.14f), new Vector3(0f, 0.075f, 0.36f), steel);
        // Small firing pigtail lead bracket at aft edge.
        AddBox(g, new Vector3(0.014f, 0.055f, 0.014f), new Vector3(0.022f, -0.045f, 0.42f), steel);
        parent.AddChild(g);
    }

    private static void BuildRoRail(
        Node3D parent, Vector3 storeCenter, float r, float railLen, float railWidth, Material railMat, Material steel)
    {
        // Soviet RO-82 / RO-132 slotted underwing steel flute-beam launch rail + twin faired struts.
        var g = new Node3D { Position = new Vector3(storeCenter.X, storeCenter.Y + r + 0.032f, storeCenter.Z) };
        AddBox(g, new Vector3(railWidth, 0.014f, railLen), new Vector3(0f, 0.016f, 0.02f), railMat);
        AddBox(g, new Vector3(railWidth * 0.42f, 0.032f, railLen), new Vector3(0f, 0.0f, 0.02f), railMat);
        AddBox(g, new Vector3(railWidth * 1.06f, 0.010f, railLen), new Vector3(0f, -0.016f, 0.02f), railMat);
        float strutOffset = railLen * 0.30f;
        AddBox(g, new Vector3(0.028f, 0.095f, 0.11f), new Vector3(0f, 0.064f, -strutOffset), steel);
        AddBox(g, new Vector3(0.028f, 0.095f, 0.11f), new Vector3(0f, 0.064f, strutOffset), steel);
        AddBox(g, new Vector3(0.012f, 0.038f, 0.016f), new Vector3(railWidth * 0.4f, -0.028f, railLen * 0.38f), steel);
        parent.AddChild(g);
    }

    private static void BuildHvarStub(Node3D parent, Vector3 storeCenter, float r, Material steel)
    {
        // Zero-length cast-steel keyhole mounting stub posts spaced 0.38 m apart (NOT a long rail!).
        float baseY = storeCenter.Y + r;
        AddBox(parent, new Vector3(0.038f, 0.11f, 0.065f), new Vector3(storeCenter.X, baseY + 0.055f, storeCenter.Z - 0.19f), steel);
        AddBox(parent, new Vector3(0.038f, 0.11f, 0.065f), new Vector3(storeCenter.X, baseY + 0.055f, storeCenter.Z + 0.19f), steel);
        AddBox(parent, new Vector3(0.055f, 0.018f, 0.10f), new Vector3(storeCenter.X, baseY + 0.105f, storeCenter.Z - 0.19f), steel);
        AddBox(parent, new Vector3(0.055f, 0.018f, 0.10f), new Vector3(storeCenter.X, baseY + 0.105f, storeCenter.Z + 0.19f), steel);
    }

    private static void BuildWgr21Tube(Node3D parent, Vector3 storeCenter, Material tubeMat, Material steel, Material gun)
    {
        // Open-ended tubular steel BR 21 mortar launcher (0.24 m OD, 1.32 m long) built from 8 staves
        // so the front & rear bores are visibly hollow around the mortar shell!
        var g = new Node3D { Position = storeCenter };
        const int staves = 10;
        const float rTube = 0.116f;
        const float len = 1.32f;
        float staveW = MathF.Tau * rTube / staves * 1.06f;
        for (int i = 0; i < staves; i++)
        {
            float th = (i / (float)staves) * MathF.Tau;
            var stave = new MeshInstance3D
            {
                Mesh = new BoxMesh { Size = new Vector3(staveW, 0.014f, len) },
                MaterialOverride = i % 2 == 0 ? tubeMat : gun,
                Position = new Vector3(MathF.Sin(th) * rTube, MathF.Cos(th) * rTube, 0f),
                Rotation = new Vector3(0f, 0f, -th),
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            };
            g.AddChild(stave);
        }
        // Twin cradle ring bands + V-strut wing brackets mounting to lower wing skin.
        for (int sz = -1; sz <= 1; sz += 2)
        {
            float z = sz * 0.36f;
            AddBox(g, new Vector3(0.026f, 0.16f, 0.036f), new Vector3(-0.07f, rTube + 0.07f, z), steel);
            AddBox(g, new Vector3(0.026f, 0.16f, 0.036f), new Vector3(0.07f, rTube + 0.07f, z), steel);
            AddBox(g, new Vector3(0.20f, 0.022f, 0.07f), new Vector3(0f, rTube + 0.15f, z), steel);
        }
        parent.AddChild(g);
    }

    private static void BuildR4mCombRack(
        Node3D parent, float minX, float maxX, float minZ, float maxZ, float topY)
    {
        Material wood = OrdnanceTextureFactory.PylonMaterialForStyle("r4m-comb");
        Material steel = OrdnanceTextureFactory.DarkSteel;
        float cx = 0.5f * (minX + maxX);
        float cz = 0.5f * (minZ + maxZ);
        float width = MathF.Max(0.45f, (maxX - minX) + 0.24f);
        float depth = MathF.Max(0.55f, (maxZ - minZ) + 0.42f);

        // Plywood comb rack backing plate + front/rear slotted comb teeth bars + wing struts.
        AddBox(parent, new Vector3(width, 0.028f, depth), new Vector3(cx, topY + 0.024f, cz), wood);
        AddBox(parent, new Vector3(width, 0.045f, 0.035f), new Vector3(cx, topY - 0.012f, cz - depth * 0.34f), wood);
        AddBox(parent, new Vector3(width, 0.045f, 0.035f), new Vector3(cx, topY - 0.012f, cz + depth * 0.34f), wood);
        int teeth = Math.Max(4, (int)MathF.Round(width / 0.14f));
        for (int i = 0; i <= teeth; i++)
        {
            float tx = Mathf.Lerp(cx - width * 0.46f, cx + width * 0.46f, i / (float)teeth);
            AddBox(parent, new Vector3(0.014f, 0.052f, depth * 0.86f), new Vector3(tx, topY - 0.016f, cz), steel);
        }
        AddBox(parent, new Vector3(0.04f, 0.10f, 0.12f), new Vector3(cx - width * 0.32f, topY + 0.08f, cz), steel);
        AddBox(parent, new Vector3(0.04f, 0.10f, 0.12f), new Vector3(cx + width * 0.32f, topY + 0.08f, cz), steel);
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

    private static Vector3 BodyToLocal(Vec3 b) => new((float)b.Y, (float)-b.Z, (float)-b.X);
}
