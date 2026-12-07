using System;
using System.Collections.Generic;
using Godot;

namespace IronSkies.Game.World;

/// <summary>
/// A wartime 1944 airfield draped over the heightmap: a shaded, surface-typed runway
/// (concrete, tarmac, rolled grass, or Allied Normandy Sommerfeld Track / PSP matting)
/// with organically blended graded shoulders, dispersal aprons, a hangar, a control tower
/// and a windsock. Presentation only: ground-contact heights remain owned by
/// <see cref="AirfieldSurface"/> so flight-model physics and take-off goldens are unchanged.
/// </summary>
public sealed partial class Airfield : Node3D
{
    public const double East = 700.0;
    public const double North = 5900.0;
    public const double LengthMeters = 1200.0;
    public const double WidthMeters = 44.0;
    public const double ClearCorridorHalfWidth = 130.0;
    public const double ClearCorridorEnds = 550.0;
    public const double SouthThreshold = North - LengthMeters * 0.5;

    public const double GroundOffset = 1.0;
    private const float SurfaceLift = (float)GroundOffset;
    private const double ShoulderMeters = 22.0;
    private const float OuterSkirtSink = 0.08f;

    // West-side dispersal apron bays (exact multiples of the 10 m runway longitudinal grid
    // so the Runway and Apron meshes share a watertight, zero-overlap seam at x = -22 m).
    private readonly record struct ApronBay(
        double AlongStart, double AlongEnd,
        double DeckAlongStart, double DeckAlongEnd,
        double WestDeckEdge, double WestOuterEdge);

    private static readonly ApronBay[] WestApronBays =
    {
        // South run-up / marshalling dispersal pad beside the takeoff threshold (player spawns at along=120).
        new(AlongStart: 60.0, AlongEnd: 170.0,
            DeckAlongStart: 76.0, DeckAlongEnd: 154.0,
            WestDeckEdge: -54.0, WestOuterEdge: -74.0),
        // Main hangar hardstanding apron (hangar sits at x = -46, along = 530).
        new(AlongStart: 470.0, AlongEnd: 590.0,
            DeckAlongStart: 490.0, DeckAlongEnd: 570.0,
            WestDeckEdge: -66.0, WestOuterEdge: -84.0),
    };

    private static readonly double[] RunwayCrossStations =
    {
        -44.0, -36.0, -28.0, -23.0, -22.0, -14.0, -7.0, 0.0, 7.0, 14.0, 22.0, 23.0, 28.0, 36.0, 44.0,
    };

    private static readonly string[] DrapedMeshNames = { "Runway", "Apron" };

    /// <summary>True inside the runway plus its approach/departure corridor. OSM
    /// buildings and trees are filtered out here so the strip stays usable.</summary>
    public static bool IsInClearZone(double east, double north, double margin = 0.0)
    {
        double halfWidth = WidthMeters * 0.5 + ClearCorridorHalfWidth + margin;
        double south = SouthThreshold - ClearCorridorEnds - margin;
        double northLimit = SouthThreshold + LengthMeters + ClearCorridorEnds + margin;
        return System.Math.Abs(east - East) <= halfWidth
            && north >= south && north <= northLimit;
    }

    public static AirfieldProfileLibrary LoadProfileLibrary()
    {
        const string path = "res://assets/airfields/airfields.json";
        if (!FileAccess.FileExists(path))
        {
            return AirfieldProfileLibrary.Fallback;
        }

        try
        {
            return AirfieldProfileLibrary.Load(FileAccess.GetFileAsString(path));
        }
        catch (Exception error)
        {
            GD.PushError($"Could not load airfield profiles from {path}: {error.Message}");
            return AirfieldProfileLibrary.Fallback;
        }
    }

    public void Build(
        ITerrainSource map,
        AirfieldSurfaceProfile? profile = null,
        (Texture2D? Texture, Vector4 Rect)? terrainOrtho = null)
    {
        AirfieldSurfaceProfile active = profile ?? AirfieldSurfaceProfile.NormandyAlg;
        BuildStrip(map, active, terrainOrtho);
        BuildAprons(map, active, terrainOrtho);
        BuildStructures(map);
    }

    internal void ProjectRunway(GlobeRender globe)
    {
        var anchor = globe.UnitAt(East, North).Basis;
        foreach (string name in DrapedMeshNames)
        {
            if (GetNodeOrNull<MeshInstance3D>(name) is not { } instance)
            {
                continue;
            }

            var arrays = instance.Mesh.SurfaceGetArrays(0);
            var positions = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
            var normals = arrays[(int)Mesh.ArrayType.Normal].AsVector3Array();
            globe.ProjectMesh(0, 0, anchor, positions, normals);
            arrays[(int)Mesh.ArrayType.Vertex] = positions;
            arrays[(int)Mesh.ArrayType.Normal] = normals;
            var mesh = new ArrayMesh();
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
            instance.Mesh = mesh;
            globe.Place(instance, East, North, exactMesh: true);
        }
    }

    private void BuildStrip(
        ITerrainSource map,
        AirfieldSurfaceProfile profile,
        (Texture2D? Texture, Vector4 Rect)? terrainOrtho)
    {
        double[] alongStations = BuildRunwayAlongStations();
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);

        for (int i = 0; i < alongStations.Length - 1; i++)
        {
            double a0 = alongStations[i];
            double a1 = alongStations[i + 1];
            double aMid = 0.5 * (a0 + a1);
            bool inWestBay = IsInsideWestBay(aMid);

            for (int j = 0; j < RunwayCrossStations.Length - 1; j++)
            {
                double x0 = RunwayCrossStations[j];
                double x1 = RunwayCrossStations[j + 1];

                // Leave west shoulder open where an ApronBay joins seamlessly along x = -22 m.
                if (inWestBay && x1 <= -WidthMeters * 0.5 + 1e-6)
                {
                    continue;
                }

                AddRunwayQuad(tool, map, x0, x1, a0, a1);
            }
        }

        AddMesh(tool, "Runway", CreateSurfaceMaterial(
            profile.Surface, profile.PaintedCentreline, profile.ThresholdMarkers, terrainOrtho));
    }

    private void BuildAprons(
        ITerrainSource map,
        AirfieldSurfaceProfile profile,
        (Texture2D? Texture, Vector4 Rect)? terrainOrtho)
    {
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);

        foreach (ApronBay bay in WestApronBays)
        {
            double[] xs = BuildApronCrossStations(bay);
            double[] alongs = BuildApronAlongStations(bay);

            for (int i = 0; i < alongs.Length - 1; i++)
            {
                double a0 = alongs[i];
                double a1 = alongs[i + 1];
                for (int j = 0; j < xs.Length - 1; j++)
                {
                    double x0 = xs[j];
                    double x1 = xs[j + 1];
                    AddApronQuad(tool, map, bay, x0, x1, a0, a1);
                }
            }
        }

        AddMesh(tool, "Apron", CreateSurfaceMaterial(
            profile.ApronSurface, paintedCentreline: false, thresholdMarkers: false, terrainOrtho));
    }

    private static ShaderMaterial CreateSurfaceMaterial(
        AirfieldSurfaceType surfaceType,
        bool paintedCentreline,
        bool thresholdMarkers,
        (Texture2D? Texture, Vector4 Rect)? terrainOrtho)
    {
        var material = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/airfield.gdshader"),
        };
        material.SetShaderParameter("surface_type", (int)surfaceType);
        material.SetShaderParameter("runway_length", (float)LengthMeters);
        material.SetShaderParameter("runway_half_width", (float)(WidthMeters * 0.5));
        material.SetShaderParameter("painted_centreline", paintedCentreline);
        material.SetShaderParameter("threshold_markers", thresholdMarkers);
        if (terrainOrtho is { Texture: { } tex, Rect: var rect })
        {
            material.SetShaderParameter("ortho_tex", tex);
            material.SetShaderParameter("ortho_rect", rect);
            material.SetShaderParameter("ortho_enabled", 1.0f);
        }
        else
        {
            material.SetShaderParameter("ortho_enabled", 0.0f);
        }

        return material;
    }

    private static double[] BuildRunwayAlongStations()
    {
        var stations = new List<double>(132)
        {
            -22.0, -14.0, -6.0,
        };
        for (int s = 0; s <= 120; s++)
        {
            stations.Add(s * 10.0);
        }

        stations.Add(LengthMeters + 6.0);
        stations.Add(LengthMeters + 14.0);
        stations.Add(LengthMeters + 22.0);
        return stations.ToArray();
    }

    private static double[] BuildApronCrossStations(ApronBay bay)
    {
        // Include -44, -36, -28, -23, -22 so the south/north bay boundaries share the exact
        // cross-track vertex stations with the adjacent runway shoulder.
        var list = new List<double> { bay.WestOuterEdge };
        double midOuter = 0.5 * (bay.WestOuterEdge + bay.WestDeckEdge);
        if (midOuter > bay.WestOuterEdge + 1.0 && midOuter < bay.WestDeckEdge - 1.0)
        {
            list.Add(midOuter);
        }

        list.Add(bay.WestDeckEdge);
        if (bay.WestDeckEdge < -52.0)
        {
            list.Add(-52.0);
        }

        list.Add(-44.0);
        list.Add(-36.0);
        list.Add(-28.0);
        list.Add(-23.0);
        list.Add(-22.0);
        list.Sort();
        return list.ToArray();
    }

    private static double[] BuildApronAlongStations(ApronBay bay)
    {
        var list = new List<double>();
        for (double a = bay.AlongStart; a <= bay.AlongEnd + 1e-6; a += 10.0)
        {
            list.Add(a);
        }

        return list.ToArray();
    }

    private static bool IsInsideWestBay(double along)
    {
        foreach (ApronBay bay in WestApronBays)
        {
            if (along > bay.AlongStart && along < bay.AlongEnd)
            {
                return true;
            }
        }

        return false;
    }

    private static float RunwayLiftAt(double x, double along)
    {
        double halfWidth = WidthMeters * 0.5;
        double lateral = System.Math.Abs(x);
        double longitudinal = along < 0.0
            ? -along
            : along > LengthMeters ? along - LengthMeters : 0.0;
        double lateralBlend = 1.0 - System.Math.Clamp((lateral - halfWidth) / ShoulderMeters, 0.0, 1.0);
        double longitudinalBlend = 1.0 - System.Math.Clamp(longitudinal / ShoulderMeters, 0.0, 1.0);
        double blend = System.Math.Min(lateralBlend, longitudinalBlend);
        float lift = (float)(GroundOffset * blend);
        if (blend < 0.05)
        {
            // Gently tuck the outermost terrain-matched skirt edge below terrain chunks.
            lift -= OuterSkirtSink * (float)(1.0 - blend / 0.05);
        }

        return lift;
    }

    private static float ApronLiftAt(ApronBay bay, double x, double along)
    {
        // Match RunwayLiftAt along the south/north bay seams and along x == -22 m so
        // Runway and Apron share a watertight boundary. Keep the entire apron deck at
        // SurfaceLift (1.0 m) — matching the runway deck — so coarse terrain triangles
        // never poke through the concrete/PSP pad; only taper down over the outer 20 m
        // terrain-matched verge skirt.
        float shoulderLift = RunwayLiftAt(x, along);
        double southRamp = System.Math.Clamp(
            (along - bay.AlongStart) / System.Math.Max(1.0, bay.DeckAlongStart - bay.AlongStart), 0.0, 1.0);
        double northRamp = System.Math.Clamp(
            (bay.AlongEnd - along) / System.Math.Max(1.0, bay.AlongEnd - bay.DeckAlongEnd), 0.0, 1.0);
        double alongBlend = System.Math.Min(southRamp, northRamp);
        double westBlend = System.Math.Clamp(
            (x - bay.WestOuterEdge) / System.Math.Max(1.0, bay.WestDeckEdge - bay.WestOuterEdge), 0.0, 1.0);
        double apronBlend = System.Math.Min(alongBlend, westBlend);
        float apronLift = (float)(GroundOffset * apronBlend);
        if (apronBlend < 0.05)
        {
            apronLift -= OuterSkirtSink * (float)(1.0 - apronBlend / 0.05);
        }

        // Preserve exact shoulderLift along the shared x = -44..-22 seam at AlongStart/AlongEnd.
        return System.Math.Max(shoulderLift, apronLift);
    }

    private static void AddRunwayQuad(
        SurfaceTool tool, ITerrainSource map, double x0, double x1, double a0, double a1)
    {
        // Godot front faces are clockwise when viewed from +Y (south-west -> north-west -> north-east).
        AddSurfaceVertex(tool, map, x0, a0, RunwayLiftAt(x0, a0), RunwayFlags(x0, a0));
        AddSurfaceVertex(tool, map, x0, a1, RunwayLiftAt(x0, a1), RunwayFlags(x0, a1));
        AddSurfaceVertex(tool, map, x1, a1, RunwayLiftAt(x1, a1), RunwayFlags(x1, a1));

        AddSurfaceVertex(tool, map, x0, a0, RunwayLiftAt(x0, a0), RunwayFlags(x0, a0));
        AddSurfaceVertex(tool, map, x1, a1, RunwayLiftAt(x1, a1), RunwayFlags(x1, a1));
        AddSurfaceVertex(tool, map, x1, a0, RunwayLiftAt(x1, a0), RunwayFlags(x1, a0));
    }

    private static void AddApronQuad(
        SurfaceTool tool, ITerrainSource map, ApronBay bay,
        double x0, double x1, double a0, double a1)
    {
        AddSurfaceVertex(tool, map, x0, a0, ApronLiftAt(bay, x0, a0), ApronFlags(bay, x0, a0));
        AddSurfaceVertex(tool, map, x0, a1, ApronLiftAt(bay, x0, a1), ApronFlags(bay, x0, a1));
        AddSurfaceVertex(tool, map, x1, a1, ApronLiftAt(bay, x1, a1), ApronFlags(bay, x1, a1));

        AddSurfaceVertex(tool, map, x0, a0, ApronLiftAt(bay, x0, a0), ApronFlags(bay, x0, a0));
        AddSurfaceVertex(tool, map, x1, a1, ApronLiftAt(bay, x1, a1), ApronFlags(bay, x1, a1));
        AddSurfaceVertex(tool, map, x1, a0, ApronLiftAt(bay, x1, a0), ApronFlags(bay, x1, a0));
    }

    private static Color RunwayFlags(double x, double along)
    {
        double absX = System.Math.Abs(x);
        double halfW = WidthMeters * 0.5;
        double latDeck = 1.0 - System.Math.Clamp((absX - (halfW - 1.5)) / 5.5, 0.0, 1.0);
        double endDist = along < 0.0 ? -along : along > LengthMeters ? along - LengthMeters : 0.0;
        double lonDeck = 1.0 - System.Math.Clamp((endDist + 1.0) / 7.0, 0.0, 1.0);
        if (along >= 2.0 && along <= LengthMeters - 2.0)
        {
            lonDeck = 1.0;
        }

        double deck = System.Math.Min(latDeck, lonDeck);
        double latShoulder = 1.0 - System.Math.Clamp((absX - (halfW + 1.0)) / 14.0, 0.0, 1.0);
        double lonShoulder = 1.0 - System.Math.Clamp(endDist / 16.0, 0.0, 1.0);
        double shoulder = System.Math.Min(latShoulder, lonShoulder);
        return new Color((float)deck, 0.0f, (float)shoulder, 1.0f);
    }

    private static Color ApronFlags(ApronBay bay, double x, double along)
    {
        // Deck fades completely to 0 within ~5 m outside the flat deck edge while the
        // graded shoulder is still ~0.75 m above bare terrain, eliminating any hard clip.
        double alongDeck = System.Math.Min(
            System.Math.Clamp((along - (bay.DeckAlongStart - 5.5)) / 5.5, 0.0, 1.0),
            System.Math.Clamp(((bay.DeckAlongEnd + 5.5) - along) / 5.5, 0.0, 1.0));
        double westDeck = System.Math.Clamp(
            (x - (bay.WestDeckEdge - 5.5)) / 5.5, 0.0, 1.0);
        double deck = alongDeck * westDeck;

        double alongShoulder = System.Math.Min(
            System.Math.Clamp((along - (bay.AlongStart + 3.0)) / 13.0, 0.0, 1.0),
            System.Math.Clamp(((bay.AlongEnd - 3.0) - along) / 13.0, 0.0, 1.0));
        double westShoulder = System.Math.Clamp(
            (x - (bay.WestOuterEdge + 4.0)) / System.Math.Max(1.0, bay.WestDeckEdge - (bay.WestOuterEdge + 4.0)),
            0.0, 1.0);
        double shoulder = alongShoulder * westShoulder;

        return new Color((float)deck, 1.0f, (float)shoulder, 1.0f);
    }

    private static void AddSurfaceVertex(
        SurfaceTool tool, ITerrainSource map, double x, double along, float lift, Color flags)
    {
        double east = East + x;
        double north = SouthThreshold + along;
        tool.SetColor(flags);
        tool.SetUV(new Vector2((float)x, (float)along));
        tool.SetUV2(new Vector2((float)east, (float)-north));
        tool.AddVertex(GodotPosition(map, east, north, lift));
    }

    private void BuildStructures(ITerrainSource map)
    {
        var hangarWall = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.22f, 0.23f, 0.20f),
            Roughness = 0.88f,
            Metallic = 0.08f,
        };
        var hangarRoof = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.24f, 0.26f, 0.22f),
            Roughness = 0.72f,
            Metallic = 0.22f,
        };
        var towerWall = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.36f, 0.34f, 0.30f),
            Roughness = 0.90f,
        };
        var towerGlass = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.14f, 0.19f, 0.22f),
            Roughness = 0.12f,
            Metallic = 0.25f,
        };
        var poleMat = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.28f, 0.28f, 0.27f),
            Roughness = 0.75f,
            Metallic = 0.35f,
        };
        var orange = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.82f, 0.34f, 0.14f),
            Roughness = 0.86f,
        };

        // Hangar west of the strip, seated cleanly on the hangar dispersal apron.
        float hangarBaseLift = ApronLiftAt(WestApronBays[1], -46.0, (North - 70.0) - SouthThreshold);
        AddBox(map, East - 46.0, North - 70.0, new Vector3(20.0f, 9.0f, 32.0f), hangarWall,
            heightOffset: hangarBaseLift - 0.15f);
        AddBox(map, East - 46.0, North - 70.0, new Vector3(20.8f, 1.4f, 32.8f), hangarRoof,
            heightOffset: hangarBaseLift + 8.85f);

        // Control tower east of the strip (RAF Watch Office proportions).
        AddBox(map, East + 38.0, North + 80.0, new Vector3(9.0f, 11.2f, 9.0f), towerWall);
        AddBox(map, East + 38.0, North + 80.0, new Vector3(9.4f, 2.4f, 9.4f), towerGlass,
            heightOffset: 11.2f);
        AddBox(map, East + 38.0, North + 80.0, new Vector3(11.2f, 1.2f, 11.2f), hangarRoof,
            heightOffset: 13.6f);

        // Windsock.
        var pole = new MeshInstance3D
        {
            Mesh = new CylinderMesh
            {
                TopRadius = 0.10f,
                BottomRadius = 0.14f,
                Height = 6.0f,
                RadialSegments = 8,
            },
            MaterialOverride = poleMat,
            Position = GodotPosition(map, East + 28.0, North - 60.0, 3.0f),
        };
        AddChild(pole);
        var sock = new MeshInstance3D
        {
            Mesh = new CylinderMesh
            {
                TopRadius = 0.15f,
                BottomRadius = 0.52f,
                Height = 2.4f,
                RadialSegments = 10,
            },
            MaterialOverride = orange,
            Position = GodotPosition(map, East + 28.0, North - 60.0, 6.4f),
            Rotation = new Vector3(0.0f, 0.0f, Mathf.DegToRad(90.0f)),
        };
        AddChild(sock);
    }

    private void AddBox(
        ITerrainSource map, double east, double north, Vector3 size, Material material,
        float heightOffset = 0.0f)
    {
        double ground = map.HeightAt(east, north);
        AddChild(new MeshInstance3D
        {
            Mesh = new BoxMesh { Size = size },
            MaterialOverride = material,
            Position = new Vector3(
                (float)east, (float)ground + size.Y * 0.5f + heightOffset, (float)-north),
        });
    }

    private void AddMesh(SurfaceTool tool, string name, Material material)
    {
        tool.GenerateNormals();
        ArrayMesh mesh = tool.Commit();
        if (mesh.GetSurfaceCount() == 0)
        {
            return;
        }

        AddChild(new MeshInstance3D
        {
            Name = name,
            Mesh = mesh,
            MaterialOverride = material,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        });
    }

    private static Vector3 GodotPosition(
        ITerrainSource map, double east, double north, float lift)
    {
        return new Vector3(
            (float)east, (float)map.HeightAt(east, north) + lift, (float)-north);
    }
}
