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
    private void MergeLod0()
    {
        if (_model is null)
        {
            return;
        }

        long start = Stopwatch.GetTimestamp();
        MergeNode(_model, 0, "");
        RecordMergeElapsed(start);
    }

    private void MergeLods1And2()
    {
        if (_lods.Count == 0)
        {
            return;
        }

        long start = Stopwatch.GetTimestamp();
        for (int i = 0; i < _lods.Count; i++)
        {
            MergeNode(_lods[i], i + 1, "");
        }

        RecordMergeElapsed(start);
    }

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

        RecordMergeElapsed(start);
    }

    private static void RecordMergeElapsed(long start)
    {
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

    /// <summary>True when this type has already been built once in this process.</summary>
    public static bool IsWarmed(string aircraftId) => _warmedTypes.Contains(aircraftId);

    /// <summary>
    /// Pre-builds one hidden instance of <paramref name="aircraftId"/> so the GLB load,
    /// the LOD build and the static-surface merge run at load (single-player) or when the
    /// type first becomes possible (multiplayer), not on the frame the first real instance
    /// is shown. The hidden node is freed immediately; the merged meshes and the LOD
    /// material copies are static and stay cached, so the next real Build is a cache hit.
    /// Idempotent (a second call for the same type is a no-op). Blocks for 0.6 s when the type is not
    /// loaded yet: in flight use <see cref="RequestAsyncPreload"/>.
    /// </summary>
    public static void Warm(string aircraftId)
    {
        if (!_warmedTypes.Add(aircraftId))
        {
            return;
        }

        MeshReadback.BeginKeep();
        try
        {
            var warm = new AircraftVisual { _isWarmProbe = true };
            warm.Build(aircraftId);
            warm.Free();
        }
        finally
        {
            MeshReadback.EndKeep();
        }
    }

    private void MergeNode(Node3D node, int lodLevel, string path)
    {
        int childCount = node.GetChildCount();
        if (childCount == 0)
        {
            return;
        }

        for (int i = childCount - 1; i >= 0; i--)
        {
            if (node.GetChild(i) is Node3D child)
            {
                MergeNode(child, lodLevel, path + "/" + child.NameText());
            }
        }

        // Fast path: when this (aircraft, LOD, path) is already in MergedMeshCache, skip
        // allocating material grouping dictionaries and querying per-surface active materials.
        bool hasCached = MergedMeshCache.TryGetValue((_aircraftId, lodLevel, path), out Mesh? cachedMesh);
        Dictionary<Material, List<(MeshInstance3D Mesh, int Surface)>>? groups = null;
        List<MeshInstance3D>? staticMeshes = null;
        int currentCount = node.GetChildCount();
        for (int i = 0; i < currentCount; i++)
        {
            if (node.GetChild(i) is not MeshInstance3D mesh
                || mesh.Mesh is not Mesh source
                || source.GetSurfaceCount() == 0)
            {
                continue;
            }

            // Keep the animated contract nodes, tracked prop blades (so cuffs never merge
            // into visible spinner/hub meshes), and runtime prop discs separate.
            string name = mesh.NameText();
            if (HullSkinModel.ContractNodes.Contains(name) || mesh == _twinSkin || _lightningCanopyFittings.Contains(mesh)
                || _ar234NoseFittings.Contains(mesh) || _b26bHiddenFittings.Contains(mesh) || _ju88HiddenFittings.Contains(mesh)
                || _he111HiddenFittings.Contains(mesh)
                || IsHe111Cutaway(mesh) || _c47HiddenFittings.Contains(mesh) || IsC47Cutaway(mesh)
                || _b17gHiddenFittings.Contains(mesh) || IsB17gCutaway(mesh)
                || _b24jHiddenFittings.Contains(mesh) || IsB24jCutaway(mesh)
                || _lancasterHiddenFittings.Contains(mesh) || IsLancasterCutaway(mesh)
                || _halifaxHiddenFittings.Contains(mesh) || IsHalifaxCutaway(mesh)
                || _ju52HiddenFittings.Contains(mesh) || IsJu52Cutaway(mesh)
                || IsBombBayCutaway(mesh)
                || IsProtectedCrewStationExteriorNode(mesh, name)
                || _propBladeNodeSet.Contains(mesh)
                || (_exteriorCanopyMaterial is not null && mesh.MaterialOverride == _exteriorCanopyMaterial)
                || name.StartsWith("PropDisc_", StringComparison.Ordinal))
            {
                continue;
            }
            if (_boundRigNodes.Contains(mesh))
            {
                GD.PushWarning($"[art] {_aircraftId}: bound rig mesh '{name}' is missing from HullSkinModel.ContractNodes; keeping unmerged.");
                continue;
            }

            if (!hasCached)
            {
                groups ??= new Dictionary<Material, List<(MeshInstance3D Mesh, int Surface)>>();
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
            }

            (staticMeshes ??= new List<MeshInstance3D>()).Add(mesh);
        }

        if (staticMeshes is null || staticMeshes.Count == 0)
        {
            return;
        }

        Mesh mergedMesh;
        if (hasCached)
        {
            mergedMesh = cachedMesh!;
        }
        else
        {
            // Only merge when at least one material has 2+ surfaces (a real draw-call
            // win); a set of single-surface materials is left untouched.
            bool anyMerge = false;
            if (groups is not null)
            {
                foreach (List<(MeshInstance3D, int)> list in groups.Values)
                {
                    if (list.Count >= 2)
                    {
                        anyMerge = true;
                        break;
                    }
                }
            }

            if (!anyMerge)
            {
                return;
            }

            var plan = new MergedMeshPlan(groups!);
            if (_deferredMerges is not null)
            {
                // A preload computes the mesh on a worker and then runs the merge again.
                _deferredMerges.Add(((_aircraftId, lodLevel, path), plan));
                return;
            }

            plan.Compute();
            mergedMesh = plan.Commit();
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

    private void ResolveNodes()
    {
        _propellers.Clear();
        _lodPropellerRigs.Clear();
        _propBladeNodeSet.Clear();
        Array.Clear(_propSpinAngles);
        if (_model is not null)
        {
            foreach (string name in FleetExhaustAndPropModel.PropellerContractNames)
            {
                if (_model.FindChild(name, true, false) is Node3D propeller)
                {
                    _propellers.Add(propeller);
                }
            }
            BindLodPropellers(_model);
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
        DiscoverOptionalWeaponAndSightNodes(_model, clearExisting: true);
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
                string name = child.NameText();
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
        RegisterBombBayCutaways();
        DiscoverCrewStationExteriorNodes(_model, clearExisting: true);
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

                if (FleetCanopyGlassModel.IsExteriorCanopyGlassMaterial(_aircraftId, material.ResourceName))
                {
                    ShaderMaterial extGlass = GetOrCreateExteriorCanopyMaterial(_aircraftId);
                    _exteriorCanopyMaterial = extGlass;
                    meshInstance.SetSurfaceOverrideMaterial(surface, extGlass);
                    anySurfaceCanopyGlass = true;
                }
                else if (material is StandardMaterial3D stdMat
                    && TryUpgradeExteriorMaterial(stdMat, out _) is { } exteriorPbr)
                {
                    meshInstance.SetSurfaceOverrideMaterial(surface, exteriorPbr);
                    allSurfacesCanopyGlass = false;
                }
                else if (material.ResourceName.Contains("airframe", StringComparison.OrdinalIgnoreCase))
                {
                    // Fallback when shader is unavailable: keep UV-mapped back-face culled skin.
                    material.CullMode = BaseMaterial3D.CullModeEnum.Back;
                    AddHullInside(material);
                    allSurfacesCanopyGlass = false;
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
                && string.Equals(meshInstance.NameText(), "CanopyFrameLegacy", StringComparison.Ordinal))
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
                _lodMaterials[mesh.NameText()] = material;
                if (material.ResourceName.Contains("airframe", StringComparison.OrdinalIgnoreCase))
                {
                    _airframeMaterial = material;
                }
            }
        }
    }

    private void BindLodPropellers(Node3D lodRoot)
    {
        int engineCount = _propellers.Count;
        if (engineCount == 0)
        {
            return;
        }

        bool hideBladesSeparately = FleetExhaustAndPropModel.ShouldHidePropellerBladesSeparateFromHub(_aircraftId, _isJet);
        var lodProps = new Node3D?[engineCount];
        var lodBlades = new Node3D[engineCount][];
        for (int i = 0; i < engineCount; i++)
        {
            Node3D? prop = ReferenceEquals(lodRoot, _model)
                ? _propellers[i]
                : lodRoot.FindChild(_propellers[i].Name, true, false) as Node3D;
            lodProps[i] = prop;
            if (prop is not null && hideBladesSeparately)
            {
                var blades = new List<Node3D>();
                foreach (Node child in prop.GetChildren())
                {
                    if (child is Node3D child3D && FleetExhaustAndPropModel.IsPropellerBladeNodeName(child3D.NameText()))
                    {
                        blades.Add(child3D);
                        _propBladeNodeSet.Add(child3D);
                    }
                }
                lodBlades[i] = blades.Count > 0 ? blades.ToArray() : Array.Empty<Node3D>();
            }
            else
            {
                lodBlades[i] = Array.Empty<Node3D>();
            }
        }

        _lodPropellerRigs.Add(new LodPropellerRig(lodProps, lodBlades));
    }

    private void LoadLodLevel(int level)
    {
        string path = $"res://assets/aircraft/{_aircraftId}/model/{_aircraftId}_lod{level}.glb";
        if (!ResourceLoader.Exists(path)
            || ResourceLoader.Load<PackedScene>(path) is not PackedScene scene)
        {
            return;
        }
        if (scene is null)
        {
            return;
        }
        Node3D lod = scene.Instantiate<Node3D>();
        AddChild(lod);
        _lods.Add(lod);
        DiscoverCrewStationExteriorNodes(lod, clearExisting: false);
        DiscoverOptionalWeaponAndSightNodes(lod, clearExisting: false);
        BindLodPropellers(lod);
        BindGearRig(lod);
        BindLiberatorBallTurret(lod);
        if (_useShowcaseExterior)
        {
            BindSpitfireExterior(lod);
        }

        if (_useFleetLivingExterior)
        {
            BindFleetControlRig(lod);
        }

        float begin = level == 1
            ? FleetExhaustAndPropModel.Lod1VisibilityBeginM
            : FleetExhaustAndPropModel.Lod2VisibilityBeginM;
        float end = level == 1
            ? FleetExhaustAndPropModel.Lod1VisibilityEndM
            : FleetExhaustAndPropModel.Lod2VisibilityEndM;
        foreach (Node node in lod.FindChildren("*", "MeshInstance3D", true, false))
        {
            if (node is not MeshInstance3D mesh)
            {
                continue;
            }
            Material? material = _lodMaterials.TryGetValue(mesh.NameText(), out Material? cached)
                ? cached : _airframeMaterial;
            if (material is not null)
            {
                mesh.MaterialOverride = LodMaterial(_aircraftId, material);
                if (_exteriorCanopyMaterial is not null
                    && ReferenceEquals(material, _exteriorCanopyMaterial))
                {
                    mesh.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
                }
            }
            ApplyLodRange(mesh, begin, end);
        }
    }

    /// <summary>
    /// The decimated LOD meshes have inconsistent winding, so their shared
    /// material must not back-cull; duplicate it once per material and keep the
    /// textures. Shader materials (such as the fleet exterior Fresnel canopy shader,
    /// which already sets <c>cull_disabled</c>) are returned directly so LOD0/1/2
    /// share the exact live instance for atmosphere updates and merged-mesh caching.
    /// </summary>
    private static Material LodMaterial(string aircraftId, Material source)
    {
        if (source is ShaderMaterial sm)
        {
            if (!IsExteriorPbrShader(sm.Shader))
            {
                return source;
            }

            string extKey = $"{aircraftId}:{source.ResourceName}:{source.GetInstanceId()}";
            if (_lodOverrides.TryGetValue(extKey, out Material? cachedExt))
            {
                return cachedExt;
            }

            var lodCopy = (ShaderMaterial)sm.Duplicate();
            if (EnsureDamagedPbrShader() is { } cullDisabledShader)
            {
                lodCopy.Shader = cullDisabledShader;
            }

            lodCopy.NextPass = null;
            _lodOverrides[extKey] = lodCopy;
            return lodCopy;
        }
        string key = $"{aircraftId}:{source.ResourceName}";
        if (_lodOverrides.TryGetValue(key, out Material? cached))
        {
            return cached;
        }
        Material copy = (Material)source.Duplicate();
        if (copy is BaseMaterial3D baseMaterial)
        {
            baseMaterial.CullMode = BaseMaterial3D.CullModeEnum.Disabled;
            baseMaterial.NextPass = null;
        }
        _lodOverrides[key] = copy;
        return copy;
    }

    private static void ApplyLodRange(GeometryInstance3D instance, float begin, float end)
    {
        instance.VisibilityRangeBegin = begin;
        instance.VisibilityRangeEnd = end;
        instance.VisibilityRangeBeginMargin = begin > 0.0f ? 30.0f : 0.0f;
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
                float end = FleetExhaustAndPropModel.ResolveLod0MeshVisibilityEndM(node.NameText());
                ApplyLodRange(instance, 0.0f, end);
            }
        }
    }

}
