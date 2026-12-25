using System;
using System.Collections.Generic;
using System.Diagnostics;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class AircraftVisual : Node3D
{
    // Contract nodes the runtime animates (UpdateEngines / SetCockpitView): these stay
    // separate so the propellers, gear, flaps and ball turret still move. The control
    // surfaces are included so a future animation pass can drive them without a rebuild.
    private static readonly System.Collections.Generic.HashSet<string> ContractNodes =
        new(StringComparer.Ordinal)
        {
            "Propeller", "PropellerL", "PropellerR", "PropellerL1", "PropellerR1",
            "PropellerL2", "PropellerR2", "PropBlade0", "PropBlade1", "PropBlade2", "PropBlade3",
            "FlapL", "FlapR", "AileronL", "AileronR",
            "ElevatorL", "ElevatorR", "Rudder", "RudderL", "RudderR",
            "DragRudderUpperL", "DragRudderUpperR", "DragRudderLowerL", "DragRudderLowerR",
            "GearMainL",
            "GearMainR", "GearTail", "GearOleoL", "GearOleoR", "GearOleoPistonL", "GearOleoPistonR",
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

    /// <summary>
    /// Merges the static sibling mesh surfaces of every LOD into one surface per
    /// material (spec 0011 W2-09 follow-up, rework round 1). The runtime finds and
    /// animates the contract parent nodes (propellers, gear, flaps, ball turret) by
    /// name; only the static mesh children under them and the static airframe are
    /// merged, so animation is preserved. The merge bakes each child's local
    /// transform into the vertices and keeps the visibility range.
    ///
    /// Surfaces are grouped per (mesh, surface index) by that surface's own active
    /// material (rework defect 1: a multi-surface mesh must not be grouped by
    /// surface 0's material and have all its surfaces rendered with it). The merged
    /// ArrayMesh is cached per (aircraft id, LOD, node path) and shared by every
    /// instance (rework defect 2: 36-54 bombers must not each own private meshes --
    /// VRAM xN -- and a mid-flight spawn must not re-merge on the main thread). The
    /// first-merge (cache miss) cost is routed through StreamBudget/PerfTrace.
    /// </summary>
    private void MergeStaticSurfaces()
    {
        long start = Stopwatch.GetTimestamp();
        if (_model is not null)
        {
            MergeNode(_model, 0, "");
        }

        for (int i = 0; i < _lods.Count; i++)
        {
            MergeNode(_lods[i], i + 1, "");
        }

        LastMergeMilliseconds =
            (Stopwatch.GetTimestamp() - start) * 1000.0 / Stopwatch.Frequency;
        if (LastMergeMilliseconds > 0.0)
        {
            // The merge runs inside Build, which also happens when an AI aircraft
            // spawns mid-flight: charge the first (cache miss) cost to the shared
            // stream budget and the perf trace so a spawn stall names the merge.
            StreamBudget.Consume(LastMergeMilliseconds);
            PerfTrace.AddAircraftMerge(LastMergeMilliseconds);
        }
    }

    /// <summary>
    /// Shared merged-mesh cache (rework defect 2): the merged ArrayMesh for a
    /// (aircraft id, LOD, node path) is built once and shared by every instance, so
    /// instances share the same ArrayMesh resources (VRAM) and only the first
    /// instance pays the merge cost. The MeshInstance3D nodes stay per-instance.
    /// The tint is fallback-only (BuildFallback), so it is not part of the key.
    /// </summary>
    private static readonly Dictionary<(string Aircraft, int Lod, string Path), Mesh>
        MergedMeshCache = new();

    /// <summary>Total milliseconds the last Build spent merging (0 when disabled).</summary>
    public static double LastMergeMilliseconds { get; private set; }

    /// <summary>
    /// Types already pre-built by <see cref="Warm"/> this process. The merged-mesh cache
    /// and the LOD material copies are static, so a warmed type's first real
    /// <see cref="Build"/> is a cache hit: no GLB parse, no static-surface merge.
    /// </summary>
    private static readonly HashSet<string> _warmedTypes = new(StringComparer.Ordinal);

    private static readonly Dictionary<string, List<string>> _asyncPreloadPaths = new(StringComparer.Ordinal);

    /// <summary>True when <see cref="Warm"/> has already built this type this process.</summary>
    public static bool IsWarmed(string aircraftId) => _warmedTypes.Contains(aircraftId);

    /// <summary>
    /// Starts asynchronous Godot background loading of the GLB assets for
    /// <paramref name="aircraftId"/> so subsequent <see cref="PollAsyncPreload"/> can
    /// finish <see cref="Warm"/> without blocking the main thread on disk I/O (ADR-0044).
    /// </summary>
    public static void RequestAsyncPreload(string aircraftId)
    {
        if (string.IsNullOrEmpty(aircraftId)
            || DisplayServer.GetName() == "headless"
            || _warmedTypes.Contains(aircraftId)
            || _asyncPreloadPaths.ContainsKey(aircraftId))
        {
            return;
        }

        string[] candidates =
        {
            $"res://assets/aircraft/{aircraftId}/model/{aircraftId}_lod0.glb",
            $"res://assets/aircraft/{aircraftId}/model/{aircraftId}_lod1.glb",
            $"res://assets/aircraft/{aircraftId}/model/{aircraftId}_lod2.glb",
            $"res://assets/aircraft/{aircraftId}/model/{aircraftId}_pilot_lod0.glb",
            $"res://assets/aircraft/{aircraftId}/model/{aircraftId}_pilot_lod1.glb",
            $"res://assets/aircraft/{aircraftId}/model/{aircraftId}_stations.glb",
        };
        var requested = new List<string>(candidates.Length);
        for (int i = 0; i < candidates.Length; i++)
        {
            string path = candidates[i];
            if (!ResourceLoader.Exists(path))
            {
                continue;
            }

            if (ResourceLoader.LoadThreadedRequest(path) == Error.Ok)
            {
                requested.Add(path);
            }
        }

        _asyncPreloadPaths[aircraftId] = requested;
    }

    /// <summary>
    /// Polls an in-flight <see cref="RequestAsyncPreload"/>. Returns <c>true</c> once the
    /// type is warmed (or already warmed); returns <c>false</c> while background GLB reads
    /// are still running.
    /// </summary>
    public static bool PollAsyncPreload(string aircraftId)
    {
        if (_warmedTypes.Contains(aircraftId))
        {
            _asyncPreloadPaths.Remove(aircraftId);
            return true;
        }

        if (!_asyncPreloadPaths.TryGetValue(aircraftId, out List<string>? paths))
        {
            return false;
        }

        for (int i = 0; i < paths.Count; i++)
        {
            ResourceLoader.ThreadLoadStatus status = ResourceLoader.LoadThreadedGetStatus(paths[i]);
            if (status == ResourceLoader.ThreadLoadStatus.InProgress)
            {
                return false;
            }
        }

        // Keep loaded scenes alive across Warm(aircraftId) so ResourceLoader.Load hits cache cleanly.
        var scenes = new List<PackedScene>(paths.Count);
        for (int i = 0; i < paths.Count; i++)
        {
            if (ResourceLoader.LoadThreadedGetStatus(paths[i]) == ResourceLoader.ThreadLoadStatus.Loaded
                && ResourceLoader.LoadThreadedGet(paths[i]) is PackedScene scene)
            {
                scenes.Add(scene);
            }
        }

        _asyncPreloadPaths.Remove(aircraftId);
        Warm(aircraftId);
        scenes.Clear();
        return true;
    }

    /// <summary>
    /// Pre-builds one hidden instance of <paramref name="aircraftId"/> so the GLB load,
    /// the LOD build and the static-surface merge run at load (single-player) or when the
    /// type first becomes possible (multiplayer), not on the frame the first real instance
    /// is shown. The hidden node is freed immediately; the merged meshes and the LOD
    /// material copies are static and stay cached, so the next real Build is a cache hit.
    /// Idempotent (a second call for the same type is a no-op).
    /// </summary>
    public static void Warm(string aircraftId)
    {
        if (!_warmedTypes.Add(aircraftId))
        {
            return;
        }

        var warm = new AircraftVisual();
        warm.Build(aircraftId);
        warm.Free();
    }

    private void MergeNode(Node3D node, int lodLevel, string path)
    {
        for (int i = node.GetChildCount() - 1; i >= 0; i--)
        {
            if (node.GetChild(i) is Node3D child)
            {
                MergeNode(child, lodLevel, path + "/" + child.Name);
            }
        }

        // Collect the static (mesh, surface) pairs grouped by the surface's own
        // material. A multi-surface mesh contributes one entry per surface, so a
        // surface with a different material is never merged under surface 0's.
        var groups = new Dictionary<Material, List<(MeshInstance3D Mesh, int Surface)>>();
        var staticMeshes = new List<MeshInstance3D>();
        foreach (Node child in node.GetChildren())
        {
            if (child is not MeshInstance3D mesh
                || mesh.Mesh is not Mesh source
                || source.GetSurfaceCount() == 0)
            {
                continue;
            }

            // Keep the animated contract nodes, tracked prop blades (so cuffs never merge
            // into visible spinner/hub meshes), and runtime prop discs separate.
            if (ContractNodes.Contains(mesh.Name) || mesh == _twinSkin || _lightningCanopyFittings.Contains(mesh)
                || _ar234NoseFittings.Contains(mesh) || _b26bHiddenFittings.Contains(mesh) || _ju88HiddenFittings.Contains(mesh)
                || _he111HiddenFittings.Contains(mesh)
                || IsHe111Cutaway(mesh) || _c47HiddenFittings.Contains(mesh) || IsC47Cutaway(mesh)
                || _b17gHiddenFittings.Contains(mesh) || IsB17gCutaway(mesh)
                || _b24jHiddenFittings.Contains(mesh) || IsB24jCutaway(mesh)
                || _lancasterHiddenFittings.Contains(mesh) || IsLancasterCutaway(mesh)
                || _halifaxHiddenFittings.Contains(mesh) || IsHalifaxCutaway(mesh)
                || _ju52HiddenFittings.Contains(mesh) || IsJu52Cutaway(mesh)
                || IsBombBayCutaway(mesh)
                || IsProtectedCrewStationExteriorNode(mesh)
                || _propBladeNodeSet.Contains(mesh)
                || mesh.Name.ToString().StartsWith("PropDisc_", StringComparison.Ordinal))
            {
                continue;
            }

            for (int surface = 0; surface < source.GetSurfaceCount(); surface++)
            {
                Material? material = mesh.GetActiveMaterial(surface) as Material
                    ?? mesh.MaterialOverride;
                if (material is null)
                {
                    continue;
                }

                if (!groups.TryGetValue(material, out List<(MeshInstance3D, int)>? list))
                {
                    list = new List<(MeshInstance3D, int)>();
                    groups[material] = list;
                }

                list.Add((mesh, surface));
            }

            staticMeshes.Add(mesh);
        }

        if (staticMeshes.Count == 0)
        {
            return;
        }

        // Only merge when at least one material has 2+ surfaces (a real draw-call
        // win); a set of single-surface materials is left untouched.
        bool anyMerge = false;
        foreach (List<(MeshInstance3D, int)> list in groups.Values)
        {
            if (list.Count >= 2)
            {
                anyMerge = true;
                break;
            }
        }

        if (!anyMerge)
        {
            return;
        }

        Mesh mergedMesh;
        if (MergedMeshCache.TryGetValue((_aircraftId, lodLevel, path), out Mesh? cached))
        {
            mergedMesh = cached;
        }
        else
        {
            mergedMesh = BuildMergedMesh(groups);
            MergedMeshCache[(_aircraftId, lodLevel, path)] = mergedMesh;
        }

        // Replace the static children with one merged node. The visibility range is
        // uniform per LOD (ApplyLodRangeToModel / LoadLods set it on every mesh), so
        // the first mesh's range is the merged node's range.
        MeshInstance3D first = staticMeshes[0];
        var merged = new MeshInstance3D
        {
            Name = first.Name + "_merged",
            Mesh = mergedMesh,
            VisibilityRangeBegin = first.VisibilityRangeBegin,
            VisibilityRangeEnd = first.VisibilityRangeEnd,
            VisibilityRangeBeginMargin = first.VisibilityRangeBeginMargin,
            VisibilityRangeEndMargin = first.VisibilityRangeEndMargin,
            VisibilityRangeFadeMode = first.VisibilityRangeFadeMode,
            CastShadow = first.CastShadow,
        };
        node.AddChild(merged);
        foreach (MeshInstance3D instance in staticMeshes)
        {
            node.RemoveChild(instance);
            instance.QueueFree();
        }
    }

    /// <summary>
    /// Builds one surface per material from the grouped (mesh, surface) pairs, with
    /// each child's local transform baked into the vertices and the surface's own
    /// material set on the merged surface (so every merged surface keeps its
    /// original material). Materials are ordered by instance id for a deterministic
    /// cache image.
    /// </summary>
    private static Mesh BuildMergedMesh(
        Dictionary<Material, List<(MeshInstance3D Mesh, int Surface)>> groups)
    {
        var materials = new List<Material>(groups.Keys);
        materials.Sort((a, b) => a.GetInstanceId().CompareTo(b.GetInstanceId()));

        var merged = new ArrayMesh();
        for (int m = 0; m < materials.Count; m++)
        {
            // Godot 4.7 surfaces are System arrays (Vector3[]/Vector4[]/Color[]/
            // Vector2[]/int[]); read them with the Variant As*Array conversions (no
            // packed-array type in the C# API).
            var vertices = new List<Vector3>();
            var normals = new List<Vector3>();
            var tangents = new List<float>();
            var colors = new List<Color>();
            var uvs = new List<Vector2>();
            var uvs2 = new List<Vector2>();
            var indices = new List<int>();
            int baseIndex = 0;

            foreach ((MeshInstance3D instance, int surface) in groups[materials[m]])
            {
                Mesh mesh = instance.Mesh!;
                Transform3D xform = instance.Transform;
                Basis basis = xform.Basis;
                Godot.Collections.Array arrays = mesh.SurfaceGetArrays(surface);
                var v = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                var n = arrays[(int)Mesh.ArrayType.Normal].AsVector3Array();
                var t = arrays[(int)Mesh.ArrayType.Tangent].AsVector4Array();
                var c = arrays[(int)Mesh.ArrayType.Color].AsColorArray();
                var uv = arrays[(int)Mesh.ArrayType.TexUV].AsVector2Array();
                var uv2 = arrays[(int)Mesh.ArrayType.TexUV2].AsVector2Array();
                var idx = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
                for (int i = 0; i < v.Length; i++)
                {
                    vertices.Add(xform * v[i]);
                    normals.Add((basis * n[i]).Normalized());
                    Vector4 tan = t[i];
                    Vector3 tanXyz = new Vector3(tan.X, tan.Y, tan.Z);
                    tanXyz = basis * tanXyz;
                    // The tangent slot is a packed float array (4 floats per vertex).
                    tangents.Add(tanXyz.X);
                    tangents.Add(tanXyz.Y);
                    tangents.Add(tanXyz.Z);
                    tangents.Add(tan.W);
                    colors.Add(i < c.Length ? c[i] : Colors.White);
                    uvs.Add(i < uv.Length ? uv[i] : Vector2.Zero);
                    uvs2.Add(i < uv2.Length ? uv2[i] : Vector2.Zero);
                }

                for (int i = 0; i < idx.Length; i++)
                {
                    indices.Add(idx[i] + baseIndex);
                }

                baseIndex += v.Length;
            }

            var arraysOut = new Godot.Collections.Array();
            arraysOut.Resize((int)Mesh.ArrayType.Max);
            arraysOut[(int)Mesh.ArrayType.Vertex] = vertices.ToArray();
            arraysOut[(int)Mesh.ArrayType.Normal] = normals.ToArray();
            arraysOut[(int)Mesh.ArrayType.Tangent] = tangents.ToArray();
            arraysOut[(int)Mesh.ArrayType.Color] = colors.ToArray();
            arraysOut[(int)Mesh.ArrayType.TexUV] = uvs.ToArray();
            arraysOut[(int)Mesh.ArrayType.TexUV2] = uvs2.ToArray();
            arraysOut[(int)Mesh.ArrayType.Index] = indices.ToArray();
            merged.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arraysOut);
            merged.SurfaceSetMaterial(m, materials[m]);
        }

        return merged;
    }

    private void ResolveNodes()
    {
        _propellers.Clear();
        _propBladeGroups.Clear();
        _propBladeNodeSet.Clear();
        foreach (string name in new[] { "Propeller", "PropellerL", "PropellerR", "PropellerL1", "PropellerR1", "PropellerL2", "PropellerR2" })
        {
            if (FindChild(name, true, false) is Node3D propeller)
            {
                _propellers.Add(propeller);
                var blades = new List<Node3D>();
                if (!_isJet && _aircraftId != "spitfire-mk9")
                {
                    foreach (Node child in propeller.GetChildren())
                    {
                        if (child is Node3D child3D && FleetExhaustAndPropModel.IsPropellerBladeNodeName(child3D.Name))
                        {
                            blades.Add(child3D);
                            _propBladeNodeSet.Add(child3D);
                        }
                    }
                }
                _propBladeGroups.Add(blades.ToArray());
            }
        }
        _flapLeft = FindChild("FlapL", true, false) as Node3D;
        _flapRight = FindChild("FlapR", true, false) as Node3D;
        _gearMainLeft = FindChild("GearMainL", true, false) as Node3D;
        _gearMainRight = FindChild("GearMainR", true, false) as Node3D;
        _gearTail = FindChild("GearTail", true, false) as Node3D;
        _canopy = FindChild("Canopy", true, false) as Node3D;
        _legacyCanopyFrame = FindChild("CanopyFrameLegacy", true, false) as Node3D;
        _exteriorCanopyNodes.Clear();
        if (_model is not null)
        {
            foreach (string canopyName in new[]
                     {
                         "CanopyHood", "CanopyHoodGlass", "CanopyHoodFrame",
                         "WindscreenFrame", "WindscreenGlass", "RearCanopyFrame", "RearCanopyGlass",
                     })
            {
                if (_model.FindChild(canopyName, true, false) is Node3D canopyNode)
                {
                    _exteriorCanopyNodes.Add(canopyNode);
                }
            }
        }
        _fuselageCentre = FindChild("FuselageCenter", true, false) as Node3D;
        _cockpitInterior = FindChild("CockpitInterior", true, false) as Node3D;
        if (_aircraftId is "p38j" or "mosquito-fb6" or "ar234-b2" or "he111-h16")
        {
            _twinSkin = _model?.FindChild("ExteriorSkin", true, false) as MeshInstance3D;
        }
        else if (_aircraftId is "bf110-g4" or "a20g" or "b25j")
        {
            _twinSkin = _model?.FindChild("ExteriorStatic", true, false) as MeshInstance3D;
        }
        if (_aircraftId == "ju88-a4" && _model is not null)
        {
            foreach (string fittingName in new[] { "ExteriorGlass", "ExteriorFrame" })
            {
                if (_model.FindChild(fittingName, true, false) is Node3D fitting)
                {
                    _ju88HiddenFittings.Add(fitting);
                }
            }
        }
        if (_aircraftId == "b26b" && _model is not null)
        {
            foreach (string fittingName in new[] { "ExteriorGlass", "ExteriorCockpitFrame" })
            {
                if (_model.FindChild(fittingName, true, false) is Node3D fitting)
                {
                    _b26bHiddenFittings.Add(fitting);
                }
            }
        }
        if (_aircraftId == "ar234-b2" && _model is not null)
        {
            foreach (string fittingName in new[] { "ExteriorGlass", "ExteriorFrame" })
            {
                if (_model.FindChild(fittingName, true, false) is Node3D fitting)
                {
                    _ar234NoseFittings.Add(fitting);
                }
            }
        }
        if (_aircraftId == "he111-h16" && _model is not null)
        {
            foreach (string fittingName in new[]
                     {
                         "ExteriorInterior", "ExteriorPilotJacket", "ExteriorPilotMaeWest", "ExteriorPilotSkin",
                     })
            {
                if (_model.FindChild(fittingName, true, false) is Node3D fitting)
                {
                    _he111HiddenFittings.Add(fitting);
                }
            }
            foreach (string cutName in new[]
                     {
                         "ExteriorGlass", "ExteriorFrame", "ExteriorCockpitDark", "ExteriorLeather",
                         "ExteriorExhaustBore", "ExteriorMetalHub", "ExteriorMetalStrut",
                     })
            {
                if (_model.FindChild(cutName, true, false) is MeshInstance3D cutMesh && cutMesh.Mesh is Mesh extMesh)
                {
                    _he111Cutaways.Add((cutMesh, extMesh, null));
                }
            }
        }
        if (_aircraftId == "c47" && _model is not null)
        {
            foreach (string fittingName in new[]
                     {
                         "ExteriorInterior", "ExteriorLeather", "ExteriorPilotJacket",
                         "ExteriorPilotMaeWest", "ExteriorPilotSkin",
                     })
            {
                if (_model.FindChild(fittingName, true, false) is Node3D fitting)
                {
                    _c47HiddenFittings.Add(fitting);
                }
            }
            foreach (string cutName in new[]
                     {
                         "ExteriorGlass", "ExteriorFrame", "ExteriorCockpitDark",
                         "ExteriorDark", "ExteriorMetalHub", "ExteriorMetalStrut",
                     })
            {
                if (_model.FindChild(cutName, true, false) is MeshInstance3D cutMesh && cutMesh.Mesh is Mesh extMesh)
                {
                    _c47Cutaways.Add((cutMesh, extMesh, null));
                }
            }
        }
        if (_aircraftId == "b17g" && _model is not null)
        {
            foreach (string fittingName in new[]
                     {
                         "ExteriorInterior", "ExteriorPilotJacket",
                         "ExteriorPilotMaeWest", "ExteriorPilotSkin",
                     })
            {
                if (_model.FindChild(fittingName, true, false) is Node3D fitting)
                {
                    _b17gHiddenFittings.Add(fitting);
                }
            }
            foreach (string cutName in new[]
                     {
                         "ExteriorGlass", "ExteriorFrame", "ExteriorCockpitDark",
                         "ExteriorDark", "ExteriorLeather", "ExteriorMetalHub", "ExteriorMetalStrut",
                     })
            {
                if (_model.FindChild(cutName, true, false) is MeshInstance3D cutMesh && cutMesh.Mesh is Mesh extMesh)
                {
                    _b17gCutaways.Add((cutMesh, extMesh, null));
                }
            }
        }
        if (_aircraftId == "b24j" && _model is not null)
        {
            foreach (string fittingName in new[]
                     {
                         "ExteriorInterior", "ExteriorPilotJacket",
                         "ExteriorPilotMaeWest", "ExteriorPilotSkin",
                     })
            {
                if (_model.FindChild(fittingName, true, false) is Node3D fitting)
                {
                    _b24jHiddenFittings.Add(fitting);
                }
            }
            foreach (string cutName in new[]
                     {
                         "ExteriorGlass", "ExteriorFrame", "ExteriorCockpitDark",
                         "ExteriorLeather", "ExteriorMetalHub",
                     })
            {
                if (_model.FindChild(cutName, true, false) is MeshInstance3D cutMesh && cutMesh.Mesh is Mesh extMesh)
                {
                    _b24jCutaways.Add((cutMesh, extMesh, null));
                }
            }
        }
        if (_aircraftId == "lancaster-b1" && _model is not null)
        {
            foreach (string fittingName in new[]
                     {
                         "ExteriorInterior", "ExteriorPilotJacket",
                         "ExteriorPilotMaeWest", "ExteriorPilotSkin",
                     })
            {
                if (_model.FindChild(fittingName, true, false) is Node3D fitting)
                {
                    _lancasterHiddenFittings.Add(fitting);
                }
            }
            foreach (string cutName in new[]
                     {
                         "ExteriorGlass", "ExteriorFrame", "ExteriorCockpitDark",
                         "ExteriorDark", "ExteriorLeather", "ExteriorMetalHub",
                         "ExteriorMetalStrut",
                     })
            {
                if (_model.FindChild(cutName, true, false) is MeshInstance3D cutMesh && cutMesh.Mesh is Mesh extMesh)
                {
                    _lancasterCutaways.Add((cutMesh, extMesh, null));
                }
            }
        }
        if (_aircraftId == "halifax-b3" && _model is not null)
        {
            foreach (string fittingName in new[]
                     {
                         "ExteriorInterior", "ExteriorPilotJacket",
                         "ExteriorPilotMaeWest", "ExteriorPilotSkin",
                     })
            {
                if (_model.FindChild(fittingName, true, false) is Node3D fitting)
                {
                    _halifaxHiddenFittings.Add(fitting);
                }
            }
            foreach (string cutName in new[]
                     {
                         "ExteriorGlass", "ExteriorFrame", "ExteriorCockpitDark",
                         "ExteriorDark", "ExteriorLeather", "ExteriorMetalHub",
                         "ExteriorMetalStrut",
                     })
            {
                if (_model.FindChild(cutName, true, false) is MeshInstance3D cutMesh && cutMesh.Mesh is Mesh extMesh)
                {
                    _halifaxCutaways.Add((cutMesh, extMesh, null));
                }
            }
        }
        if (_aircraftId == "ju52-3m" && _model is not null)
        {
            foreach (string fittingName in new[]
                     {
                         "ExteriorInteriorRlm02", "ExteriorInteriorRlm66",
                         "ExteriorPilotJacket", "ExteriorPilotLifeVest", "ExteriorPilotSkin",
                     })
            {
                if (_model.FindChild(fittingName, true, false) is Node3D fitting)
                {
                    _ju52HiddenFittings.Add(fitting);
                }
            }
            foreach (string cutName in new[]
                     {
                         "ExteriorGlass", "ExteriorOpticalGlass", "ExteriorFrame",
                         "ExteriorCockpitDark", "ExteriorDark", "ExteriorLeather",
                         "ExteriorMetalHub", "ExteriorMetalStrut",
                     })
            {
                if (_model.FindChild(cutName, true, false) is MeshInstance3D cutMesh && cutMesh.Mesh is Mesh extMesh)
                {
                    _ju52Cutaways.Add((cutMesh, extMesh, null));
                }
            }
        }
        if (_aircraftId == "p38j")
        {
            foreach (Node child in _canopy?.GetParent().GetChildren() ?? [])
            {
                string name = child.Name;
                if (child is Node3D fitting && (name.StartsWith("CanopyFrame", StringComparison.Ordinal)
                    || name is "CanopyRailL" or "CanopyRailR" or "ExteriorGlass"))
                {
                    _lightningCanopyFittings.Add(fitting);
                }
            }
        }

        _needles.Clear();
        foreach (string name in new[]
                 {
                     "NeedleAirspeed", "NeedleAltimeter", "NeedleRpm",
                     "NeedleManifold", "NeedleCoolant", "NeedleFuel", "NeedleOil",
                 })
        {
            if (FindChild(name, true, false) is Node3D needle)
            {
                _needles[name] = needle;
            }
        }

        // Exterior views should not see the bare cockpit tub through the glass.
        if (_cockpitInterior is not null)
        {
            _cockpitInterior.Visible = false;
        }
        if (_model is not null
            && !_useShowcaseExterior
            && _aircraftId is not ("b24j" or "halifax-b3" or "mosquito-fb6" or "me262-a1a"))
        {
            BindGenericGear(_model);
        }
        RegisterBombBayCutaways();
        DiscoverCrewStationExteriorNodes(_model, clearExisting: true);
    }

    private void BindGenericGear(Node3D model)
    {
        var left = model.FindChild("GearMainL", true, false) as Node3D;
        var right = model.FindChild("GearMainR", true, false) as Node3D;
        var tail = model.FindChild("GearTail", true, false) as Node3D;
        if (left is not null || right is not null || tail is not null)
        {
            _genericGearLods.Add((left, right, tail));
        }
    }

    private static ShaderMaterial GetOrCreateExteriorCanopyMaterial(string aircraftId)
    {
        if (s_exteriorCanopyMaterials.TryGetValue(aircraftId, out ShaderMaterial? cached))
        {
            SyncExteriorCanopyAtmosphere();
            return cached;
        }

        s_canopyGlassShader ??= GD.Load<Shader>("res://assets/shaders/spitfire_canopy_glass.gdshader");
        FleetCanopyGlassModel.ExteriorGlassProfile profile =
            FleetCanopyGlassModel.GetExteriorGlassParams(aircraftId);

        var extGlass = new ShaderMaterial
        {
            Shader = s_canopyGlassShader,
            ResourceName = string.Equals(aircraftId, "spitfire-mk9", StringComparison.Ordinal)
                ? "spitfire_exterior_glass"
                : $"fleet_exterior_glass_{aircraftId}",
        };
        extGlass.SetShaderParameter(
            GlassParamOpticalTint,
            new Color(profile.OpticalTintR, profile.OpticalTintG, profile.OpticalTintB));
        extGlass.SetShaderParameter(GlassParamBaseOpacity, profile.BaseOpacity);
        extGlass.SetShaderParameter(GlassParamFresnelGain, profile.FresnelGain);
        extGlass.SetShaderParameter(GlassParamEnvReflStrength, profile.EnvReflectionStrength);
        extGlass.SetShaderParameter(GlassParamRoughness, profile.GlassRoughness);
        extGlass.SetShaderParameter(GlassParamEdgeStrength, profile.EdgeStrength);
        extGlass.SetShaderParameter(GlassParamGrimeStrength, profile.GrimeStrength);
        extGlass.SetShaderParameter(GlassParamReflector, false);
        extGlass.SetShaderParameter(GlassParamExteriorMode, true);
        if (profile.UseSpitfireLocalReflectionTex && profile.LocalReflectionStrength > 0.0f)
        {
            s_spitfireExtReflTex ??= ResourceLoader.Load<Texture2D>(
                "res://assets/aircraft/spitfire-mk9/model/textures/spitfire_canopy_refl_ext.png");
            if (s_spitfireExtReflTex is not null)
            {
                extGlass.SetShaderParameter(GlassParamLocalReflTex, s_spitfireExtReflTex);
                extGlass.SetShaderParameter(GlassParamLocalReflStrength, profile.LocalReflectionStrength);
            }
        }
        else
        {
            extGlass.SetShaderParameter(GlassParamLocalReflStrength, 0.0f);
        }

        World.SkyAtmosphereApplier.ApplyToCanopyMaterial(extGlass);
        s_exteriorCanopyMaterials[aircraftId] = extGlass;
        s_exteriorCanopyMaterialList.Add(extGlass);
        if (s_lastCanopyAtmosphereRevision != World.SkyAtmosphereModel.CurrentRevision)
        {
            SyncExteriorCanopyAtmosphere();
        }
        return extGlass;
    }

    /// <summary>
    /// Synchronizes all active fleet exterior Fresnel canopy materials whenever
    /// <see cref="World.SkyAtmosphereModel.CurrentRevision"/> advances. Zero cost and
    /// zero allocations in steady state.
    /// </summary>
    public static void SyncExteriorCanopyAtmosphere()
    {
        int rev = World.SkyAtmosphereModel.CurrentRevision;
        if (s_lastCanopyAtmosphereRevision == rev)
        {
            return;
        }

        s_lastCanopyAtmosphereRevision = rev;
        for (int i = 0; i < s_exteriorCanopyMaterialList.Count; i++)
        {
            World.SkyAtmosphereApplier.ApplyToCanopyMaterial(s_exteriorCanopyMaterialList[i]);
        }
    }

    private void ConfigureMaterials()
    {
        _exteriorCanopyMaterial = null;
        if (_model is null)
        {
            return;
        }

        foreach (Node node in _model.FindChildren("*", "MeshInstance3D", true, false))
        {
            if (node is not MeshInstance3D meshInstance || meshInstance.Mesh is null)
            {
                continue;
            }

            int surfaceCount = meshInstance.Mesh.GetSurfaceCount();
            bool anySurfaceCanopyGlass = false;
            bool allSurfacesCanopyGlass = surfaceCount > 0;
            for (int surface = 0; surface < surfaceCount; surface++)
            {
                if (meshInstance.GetActiveMaterial(surface) is not BaseMaterial3D material)
                {
                    allSurfacesCanopyGlass = false;
                    continue;
                }

                if (material.ResourceName.Contains("airframe", StringComparison.OrdinalIgnoreCase))
                {
                    // The model now ships a packed UV atlas with baked normal/AO/ORM
                    // maps, so the material must sample UVs. Triplanar would
                    // misalign those UV-space maps (it was a blockout shortcut).
                    material.CullMode = BaseMaterial3D.CullModeEnum.Back;
                    allSurfacesCanopyGlass = false;
                }
                else if (FleetCanopyGlassModel.IsExteriorCanopyGlassMaterial(_aircraftId, material.ResourceName))
                {
                    ShaderMaterial extGlass = GetOrCreateExteriorCanopyMaterial(_aircraftId);
                    _exteriorCanopyMaterial = extGlass;
                    meshInstance.SetSurfaceOverrideMaterial(surface, extGlass);
                    anySurfaceCanopyGlass = true;
                }
                else
                {
                    allSurfacesCanopyGlass = false;
                }
            }

            if (anySurfaceCanopyGlass && allSurfacesCanopyGlass && _exteriorCanopyMaterial is not null)
            {
                // Dedicated glazing mesh (Canopy, CanopyHoodGlass, ExteriorGlass, turrets):
                // bind MaterialOverride so bomber cockpit cutaway mesh swaps preserve the shader
                // and disable shadow casting on pure glass domes.
                meshInstance.MaterialOverride = _exteriorCanopyMaterial;
                meshInstance.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
            }
            else if (anySurfaceCanopyGlass
                && string.Equals(_aircraftId, "spitfire-mk9", StringComparison.Ordinal)
                && string.Equals(meshInstance.Name, "CanopyFrameLegacy", StringComparison.Ordinal))
            {
                // Preserve exact Spitfire LF Mk IX legacy shadow-casting parity.
                meshInstance.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
            }
        }
    }

    /// <summary>Collect the LOD0 materials so the material-less LOD meshes can reuse them.</summary>
    private void CacheLodMaterials()
    {
        _lodMaterials.Clear();
        _airframeMaterial = null;
        if (_model is null)
        {
            return;
        }
        foreach (Node node in _model.FindChildren("*", "MeshInstance3D", true, false))
        {
            if (node is not MeshInstance3D mesh || mesh.Mesh is null
                || mesh.Mesh.GetSurfaceCount() == 0)
            {
                continue;
            }
            if (mesh.GetActiveMaterial(0) is Material material)
            {
                _lodMaterials[mesh.Name] = material;
                if (material.ResourceName.Contains("airframe", StringComparison.OrdinalIgnoreCase))
                {
                    _airframeMaterial = material;
                }
            }
        }
    }

    private void LoadLods()
    {
        for (int level = 1; level <= 2; level++)
        {
            string path = $"res://assets/aircraft/{_aircraftId}/model/{_aircraftId}_lod{level}.glb";
            if (!ResourceLoader.Exists(path)
                || ResourceLoader.Load<PackedScene>(path) is not PackedScene scene)
            {
                continue;
            }
            if (scene is null)
            {
                continue;
            }
            Node3D lod = scene.Instantiate<Node3D>();
            AddChild(lod);
            _lods.Add(lod);
            DiscoverCrewStationExteriorNodes(lod, clearExisting: false);
            if (_aircraftId == "b24j")
            {
                BindLiberatorMechanisms(lod);
            }
            else if (_aircraftId is "halifax-b3" or "mosquito-fb6")
            {
                BindAftFoldingGear(lod);
            }
            else if (_aircraftId == "me262-a1a")
            {
                BindMe262Gear(lod);
            }
            else if (_useShowcaseExterior)
            {
                BindSpitfireExterior(lod);
            }
            else
            {
                BindGenericGear(lod);
            }

            if (_useFleetLivingExterior)
            {
                BindFleetControlRig(lod);
            }

            float begin = level == 1 ? 140.0f : 500.0f;
            float end = level == 1 ? 520.0f : 1700.0f;
            foreach (Node node in lod.FindChildren("*", "MeshInstance3D", true, false))
            {
                if (node is not MeshInstance3D mesh)
                {
                    continue;
                }
                Material? material = _lodMaterials.TryGetValue(mesh.Name, out Material? cached)
                    ? cached : _airframeMaterial;
                if (material is not null)
                {
                    mesh.MaterialOverride = LodMaterial(material);
                    if (_exteriorCanopyMaterial is not null
                        && ReferenceEquals(material, _exteriorCanopyMaterial))
                    {
                        mesh.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
                    }
                }
                ApplyLodRange(mesh, begin, end);
            }
        }
    }

    /// <summary>
    /// The decimated LOD meshes have inconsistent winding, so their shared
    /// material must not back-cull; duplicate it once per material and keep the
    /// textures. Shader materials (such as the fleet exterior Fresnel canopy shader,
    /// which already sets <c>cull_disabled</c>) are returned directly so LOD0/1/2
    /// share the exact live instance for atmosphere updates and merged-mesh caching.
    /// </summary>
    private static Material LodMaterial(Material source)
    {
        if (source is ShaderMaterial)
        {
            return source;
        }
        string key = source.ResourceName;
        if (_lodOverrides.TryGetValue(key, out Material? cached))
        {
            return cached;
        }
        Material copy = (Material)source.Duplicate();
        if (copy is BaseMaterial3D baseMaterial)
        {
            baseMaterial.CullMode = BaseMaterial3D.CullModeEnum.Disabled;
        }
        _lodOverrides[key] = copy;
        return copy;
    }

    private static void ApplyLodRange(GeometryInstance3D instance, float begin, float end)
    {
        instance.VisibilityRangeBegin = begin;
        instance.VisibilityRangeEnd = end;
        instance.VisibilityRangeBeginMargin = 30.0f;
        instance.VisibilityRangeEndMargin = 30.0f;
        instance.VisibilityRangeFadeMode =
            GeometryInstance3D.VisibilityRangeFadeModeEnum.Self;
    }

    private void LoadPilot()
    {
        if (!UsesShowcasePilot(_aircraftId))
        {
            return;
        }

        _pilotLod0 = LoadPilotLod(
            $"res://assets/aircraft/{_aircraftId}/model/{_aircraftId}_pilot.glb",
            "PilotLod0", 0.0f, 160.0f);
        _pilotLod1 = LoadPilotLod(
            $"res://assets/aircraft/{_aircraftId}/model/{_aircraftId}_pilot_lod1.glb",
            "PilotLod1", 140.0f, 520.0f);
    }

    private Node3D? LoadPilotLod(string path, string nodeName, float begin, float end)
    {
        if (!ResourceLoader.Exists(path)
            || ResourceLoader.Load<PackedScene>(path) is not PackedScene scene)
        {
            return null;
        }

        Node3D pilot = scene.Instantiate<Node3D>();
        pilot.Name = nodeName;
        pilot.Visible = !_cockpitView;
        AddChild(pilot);
        foreach (Node node in pilot.FindChildren("*", "MeshInstance3D", true, false))
        {
            if (node is GeometryInstance3D instance)
            {
                ApplyLodRange(instance, begin, end);
            }
        }
        return pilot;
    }

    private void ApplyLodRangeToModel()
    {
        if (_model is null)
        {
            return;
        }
        foreach (Node node in _model.FindChildren("*", "MeshInstance3D", true, false))
        {
            if (node is GeometryInstance3D instance)
            {
                ApplyLodRange(instance, 0.0f, 160.0f);
            }
        }
    }

}
