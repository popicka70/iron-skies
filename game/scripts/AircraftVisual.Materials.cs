using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.Game;

public sealed partial class AircraftVisual : Node3D
{
    private const string ExteriorPbrShaderPath = "res://assets/shaders/airframe_exterior_pbr.gdshader";
    private const string DamagedPbrShaderPath = "res://assets/shaders/airframe_damaged.gdshader";

    private static readonly StringName MatParamAoTex = "ao_tex";
    private static readonly StringName MatParamHasAoTex = "has_ao_tex";
    private static readonly StringName MatParamSameOrmTex = "same_orm_tex";
    private static readonly StringName MatParamMaterialMode = "material_mode";
    private static readonly StringName MatParamFinishRough = "finish_rough_params";
    private static readonly StringName MatParamFinishCoat = "finish_coat_params";
    private static readonly StringName MatParamFinishSkin = "finish_skin_params";
    private static readonly StringName MatParamFinishWear = "finish_wear_params";
    private static readonly StringName MatParamFinishBounds = "finish_bounds";
    private static readonly StringName MatParamInstanceWear = "instance_wear";

    private readonly record struct ExteriorMaterialCacheKey(
        string AircraftId,
        string MaterialName,
        ulong AlbedoTexId,
        ulong RoughTexId,
        ulong NormalTexId,
        Color AlbedoColor,
        float Roughness,
        float Metallic,
        ExteriorSurfaceRole Role);

    private static Shader? s_exteriorPbrShader;
    private static Shader? s_damagedPbrShader;
    private static readonly Dictionary<ExteriorMaterialCacheKey, ShaderMaterial> s_exteriorPbrCache = new();
    private static readonly Dictionary<string, List<ShaderMaterial>> s_exteriorMaterialsByAircraft =
        new(StringComparer.Ordinal);
    private static readonly Dictionary<string, int> s_spawnSlotByAircraft = new(StringComparer.Ordinal);

    private bool _isWarmProbe;
    private ExteriorMaterialParams _exteriorFinishParams;
    private Vector4 _instanceWearVec = new(1.0f, 0.0f, 0.0f, 0.0f);
    private float _exteriorWetnessOverride;
    private readonly List<MeshInstance3D> _exteriorPbrMeshes = new();
    private readonly List<(MeshInstance3D Mesh, int SurfaceIndex, ShaderMaterial BaseMaterial)> _airframeLiverySlots = new();
    private readonly Dictionary<MeshInstance3D, Material?[]> _savedCutawayOverrides = new();
    private AircraftLiverySelection _activeLiverySelection = AircraftLiverySelection.Empty;

    public AircraftLiverySelection ActiveLiverySelection => _activeLiverySelection;

    private static Shader? EnsureExteriorPbrShader() =>
        s_exteriorPbrShader ??= ResourceLoader.Load<Shader>(ExteriorPbrShaderPath);

    private static Shader? EnsureDamagedPbrShader() =>
        s_damagedPbrShader ??= ResourceLoader.Load<Shader>(DamagedPbrShaderPath);

    internal static bool IsExteriorPbrShader(Shader? shader) =>
        shader is not null
        && (ReferenceEquals(shader, s_exteriorPbrShader) || ReferenceEquals(shader, s_damagedPbrShader));

    /// <summary>
    /// Spawns a self-freeing 2-frame microscopic off-screen prewarm triangle carrying
    /// <c>airframe_damaged.gdshader</c> so its shadow/depth/MSAA Vulkan pipelines compile
    /// during loading instead of stalling mid-flight on the player's first battle-damage hit.
    /// </summary>
    internal static Node3D? CreateDamagePipelinePrewarmNode()
    {
        if (string.Equals(DisplayServer.GetName(), "headless", StringComparison.OrdinalIgnoreCase))
        {
            return null;
        }

        Shader? damagedShader = EnsureDamagedPbrShader();
        if (damagedShader is null)
        {
            return null;
        }

        var mesh = new ArrayMesh();
        var verts = new[]
        {
            new Vector3(0.0f, 0.0f, 0.0f),
            new Vector3(0.01f, 0.0f, 0.0f),
            new Vector3(0.0f, 0.01f, 0.0f),
        };
        var norms = new[] { Vector3.Up, Vector3.Up, Vector3.Up };
        var uvs = new[] { Vector2.Zero, Vector2.Right, Vector2.Down };
        var indices = new[] { 0, 1, 2 };

        using var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        arrays[(int)Mesh.ArrayType.Vertex] = verts;
        arrays[(int)Mesh.ArrayType.Normal] = norms;
        arrays[(int)Mesh.ArrayType.TexUV] = uvs;
        arrays[(int)Mesh.ArrayType.Index] = indices;
        mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        mesh.SurfaceSetMaterial(0, new ShaderMaterial { Shader = damagedShader });

        var guard = new DamagePipelinePrewarmGuard { Name = "AirframeDamagePipelinePrewarm" };
        guard.AddChild(new MeshInstance3D
        {
            Name = "DamagedPbrPrewarmTri",
            Mesh = mesh,
            Position = new Vector3(0.0f, -5000.0f, 0.0f),
            ExtraCullMargin = 1_000_000.0f,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.On,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
        });
        // Prewarm FX MultiMesh shaders & SpotLight specialization during loading so first
        // runway wheel dust, contrails/vortices, weapons, dusk nav lights, or cockpit floodlights
        // never trigger mid-flight Vulkan PSO compiles.
        AddFxMultiMeshPrewarm(guard, "res://assets/shaders/wheel_ground_fx.gdshader", useColors: true, useCustom: true);
        AddFxMultiMeshPrewarm(guard, "res://assets/shaders/spitfire_condensation.gdshader", useColors: false, useCustom: true);
        AddFxMultiMeshPrewarm(guard, "res://assets/shaders/fleet_condensation.gdshader", useColors: true, useCustom: true);
        AddFxMultiMeshPrewarm(guard, "res://assets/shaders/spitfire_fx_plume.gdshader", useColors: false, useCustom: true);
        AddFxMultiMeshPrewarm(guard, "res://assets/shaders/spitfire_muzzle_flash.gdshader", useColors: false, useCustom: true);
        AddFxMultiMeshPrewarm(guard, "res://assets/shaders/airfield_flare.gdshader", useColors: true, useCustom: true);
        AddFxMultiMeshPrewarm(guard, "res://assets/shaders/aircraft_silhouette.gdshader", useColors: true, useCustom: true);
        AddFxMultiMeshPrewarm(guard, "res://assets/shaders/aircraft_glint.gdshader", useColors: true, useCustom: true);
        AddFxMultiMeshPrewarm(guard, "res://assets/shaders/aircraft_ground_shadow.gdshader", useColors: true, useCustom: true);
        AddMeshShaderPrewarm(guard, mesh, "res://assets/shaders/spitfire_exhaust.gdshader");
        AddMeshShaderPrewarm(guard, mesh, "res://assets/shaders/spitfire_exhaust_smoke.gdshader");
        AddMeshShaderPrewarm(guard, mesh, "res://assets/shaders/spitfire_prop_blur.gdshader");
        guard.AddChild(new SpotLight3D
        {
            Name = "SpotLightPipelinePrewarm",
            Position = new Vector3(0.0f, -5000.0f, 0.0f),
            LightEnergy = 0.001f,
            SpotRange = 1.0f,
            ShadowEnabled = false,
            Visible = true,
        });
        guard.AddChild(new Decal
        {
            Name = "DecalPipelinePrewarm",
            Position = new Vector3(0.0f, -5000.0f, 0.0f),
            Size = new Vector3(0.05f, 0.05f, 0.05f),
            Visible = true,
        });
        DamageDecals.AddPrewarmMarks(guard);
        return guard;
    }

    private static void AddMeshShaderPrewarm(Node3D parent, ArrayMesh triMesh, string shaderPath)
    {
        Shader? shader = ResourceLoader.Load<Shader>(shaderPath);
        if (shader is null)
        {
            return;
        }

        parent.AddChild(new MeshInstance3D
        {
            Name = "MeshPrewarm_" + System.IO.Path.GetFileNameWithoutExtension(shaderPath),
            Mesh = triMesh,
            MaterialOverride = new ShaderMaterial { Shader = shader },
            Position = new Vector3(0.0f, -5000.0f, 0.0f),
            ExtraCullMargin = 1_000_000.0f,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
        });
    }

    private static void AddFxMultiMeshPrewarm(Node3D parent, string shaderPath, bool useColors, bool useCustom)
    {
        Shader? shader = ResourceLoader.Load<Shader>(shaderPath);
        if (shader is null)
        {
            return;
        }

        int stride = 12 + (useColors ? 4 : 0) + (useCustom ? 4 : 0);
        var buf = new float[stride];
        buf[0] = 0.01f;
        buf[5] = 0.01f;
        buf[10] = 0.01f;
        var bounds = new Aabb(new Vector3(-1.0f, -1.0f, -1.0f), new Vector3(2.0f, 2.0f, 2.0f));
        var mm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = useColors,
            UseCustomData = useCustom,
            Mesh = new QuadMesh { Size = new Vector2(0.01f, 0.01f) },
            CustomAabb = bounds,
            InstanceCount = 1,
            VisibleInstanceCount = 1,
            Buffer = buf,
        };
        parent.AddChild(new MultiMeshInstance3D
        {
            Name = "FxPrewarm_" + System.IO.Path.GetFileNameWithoutExtension(shaderPath),
            Multimesh = mm,
            MaterialOverride = new ShaderMaterial { Shader = shader },
            Position = new Vector3(0.0f, -5000.0f, 0.0f),
            ExtraCullMargin = 1_000_000.0f,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
        });
    }

    private sealed partial class DamagePipelinePrewarmGuard : Node3D
    {
        private int _framesLeft = 3;

        public override void _Process(double delta)
        {
            if (--_framesLeft <= 0)
            {
                QueueFree();
            }
        }
    }

    /// <summary>
    /// Overrides the deterministic squadron wear tier and mission seed for this aircraft instance
    /// (zero allocations in steady state, safe to call before or after adding to the scene tree).
    /// </summary>
    public void SetWearPreset(SquadronWearPreset? preset, ulong missionSeed = 0UL, int slotIndex = 0)
    {
        _exteriorFinishParams = AircraftMaterialFinishModel.Resolve(_aircraftId, preset, missionSeed, slotIndex);
        _instanceWearVec = new Vector4(
            (float)_exteriorFinishParams.WearScale,
            (float)_exteriorFinishParams.WearSeed,
            _exteriorWetnessOverride,
            0.0f);
        PushInstanceWearToMeshes();
    }

    /// <summary>
    /// Sets direct aircraft precipitation wetness in <c>[0, 1]</c> (dirty-checked, zero allocations).
    /// </summary>
    public void SetExteriorWetness(float wetness)
    {
        float clamped = Mathf.Clamp(wetness, 0.0f, 1.0f);
        if (MathF.Abs(clamped - _exteriorWetnessOverride) <= 0.004f)
        {
            return;
        }

        _exteriorWetnessOverride = clamped;
        _instanceWearVec.Z = clamped;
        PushInstanceWearToMeshes();
    }

    private void InitializeExteriorFinishState()
    {
        int slotIndex = 0;
        if (!_isWarmProbe && !string.IsNullOrEmpty(_aircraftId))
        {
            s_spawnSlotByAircraft.TryGetValue(_aircraftId, out slotIndex);
            s_spawnSlotByAircraft[_aircraftId] = slotIndex + 1;
        }

        ulong missionSeed = GameSettings.SingleWeatherSeed;
        _exteriorFinishParams = AircraftMaterialFinishModel.Resolve(
            _aircraftId,
            wearOverride: null,
            missionSeed: missionSeed,
            slotIndex: slotIndex);
        _instanceWearVec = new Vector4(
            (float)_exteriorFinishParams.WearScale,
            (float)_exteriorFinishParams.WearSeed,
            _exteriorWetnessOverride,
            0.0f);
    }

    private ShaderMaterial? TryUpgradeExteriorMaterial(StandardMaterial3D src, out ExteriorSurfaceRole role)
    {
        bool isWw1 = IronSkies.FlightModel.Combat.AircraftFactionResolver.IsWw1Aircraft(_aircraftId);
        role = AircraftMaterialFinishModel.ClassifyExteriorMaterial(
            src.ResourceName,
            isTransparent: src.Transparency != BaseMaterial3D.TransparencyEnum.Disabled
                || src.BlendMode != BaseMaterial3D.BlendModeEnum.Mix,
            isUnshaded: src.ShadingMode == BaseMaterial3D.ShadingModeEnum.Unshaded,
            hasEmission: src.EmissionEnabled,
            isWw1: isWw1);
        if (role == ExteriorSurfaceRole.Excluded)
        {
            return null;
        }

        Shader? shader = EnsureExteriorPbrShader();
        if (shader is null)
        {
            return null;
        }

        // Pre-warm the cull_disabled fracture variant shader resource during load/preload so
        // taking battle damage never stalls on shader load.
        EnsureDamagedPbrShader();

        var key = new ExteriorMaterialCacheKey(
            _aircraftId,
            src.ResourceName ?? string.Empty,
            src.AlbedoTexture?.GetInstanceId() ?? 0UL,
            src.RoughnessTexture?.GetInstanceId() ?? 0UL,
            src.NormalEnabled && src.NormalTexture is not null ? src.NormalTexture.GetInstanceId() : 0UL,
            src.AlbedoColor,
            src.Roughness,
            src.Metallic,
            role);

        if (s_exteriorPbrCache.TryGetValue(key, out ShaderMaterial? cached))
        {
            return cached;
        }

        ExteriorMaterialParams baseFinish = AircraftMaterialFinishModel.Resolve(_aircraftId, SquadronWearPreset.Used);
        var mat = new ShaderMaterial
        {
            Shader = shader,
            ResourceName = src.ResourceName,
        };

        CopyStandardToExteriorPbr(mat, src, role, in baseFinish, isWw1);
        if (role == ExteriorSurfaceRole.AirframeSkin)
        {
            AddHullInside(mat);
        }

        s_exteriorPbrCache[key] = mat;
        if (!s_exteriorMaterialsByAircraft.TryGetValue(_aircraftId, out List<ShaderMaterial>? list))
        {
            list = new List<ShaderMaterial>(8);
            s_exteriorMaterialsByAircraft[_aircraftId] = list;
        }

        list.Add(mat);
        return mat;
    }

    private static void CopyStandardToExteriorPbr(
        ShaderMaterial mat,
        StandardMaterial3D src,
        ExteriorSurfaceRole role,
        in ExteriorMaterialParams finish,
        bool isWw1)
    {
        mat.SetShaderParameter(DmgAlbedoColor, src.AlbedoColor);
        mat.SetShaderParameter(DmgRoughnessVal, src.Roughness);
        mat.SetShaderParameter(DmgMetallicVal, src.Metallic);
        mat.SetShaderParameter(DmgNormalScale, src.NormalEnabled ? src.NormalScale : 1.0f);

        mat.SetShaderParameter(DmgHasAlbedoTex, src.AlbedoTexture is not null);
        if (src.AlbedoTexture is not null)
        {
            mat.SetShaderParameter(DmgAlbedoTex, src.AlbedoTexture);
        }

        Texture2D? normalTex = src.NormalEnabled ? src.NormalTexture : null;
        mat.SetShaderParameter(DmgHasNormalTex, normalTex is not null);
        if (normalTex is not null)
        {
            mat.SetShaderParameter(DmgNormalTex, normalTex);
        }

        Texture2D? roughTex = src.RoughnessTexture;
        Texture2D? metalTex = src.MetallicTexture;
        Texture2D? aoTex = src.AOEnabled ? src.AOTexture : null;
        bool sameOrm = roughTex is not null
            && (ReferenceEquals(roughTex, metalTex) || metalTex is null)
            && (aoTex is null || ReferenceEquals(roughTex, aoTex));

        mat.SetShaderParameter(MatParamSameOrmTex, sameOrm);
        mat.SetShaderParameter(DmgHasRoughnessTex, roughTex is not null);
        if (roughTex is not null)
        {
            mat.SetShaderParameter(DmgRoughnessTex, roughTex);
        }

        mat.SetShaderParameter(DmgHasMetallicTex, metalTex is not null);
        if (metalTex is not null)
        {
            mat.SetShaderParameter(DmgMetallicTex, metalTex);
        }

        bool hasAo = aoTex is not null || (sameOrm && src.RoughnessTextureChannel == BaseMaterial3D.TextureChannel.Green);
        mat.SetShaderParameter(MatParamHasAoTex, hasAo);
        if (aoTex is not null)
        {
            mat.SetShaderParameter(MatParamAoTex, aoTex);
        }

        int mode = role switch
        {
            ExteriorSurfaceRole.AirframeSkin => 0,
            ExteriorSurfaceRole.PaintedHardware => 1,
            ExteriorSurfaceRole.MachinedMetal => 2,
            ExteriorSurfaceRole.RubberTyre => 3,
            ExteriorSurfaceRole.LaminatedWoodProp => 4,
            ExteriorSurfaceRole.VarnishedWood => 5,
            ExteriorSurfaceRole.WornLeather => 6,
            ExteriorSurfaceRole.FabricWheelCover => 7,
            _ => 1,
        };
        mat.SetShaderParameter(MatParamMaterialMode, mode);
        if (isWw1)
        {
            mat.SetShaderParameter("livery_surface_params", new Vector4(0.0f, 0.0f, 1.0f, 1.0f));
        }
        ApplyFinishUniforms(mat, in finish);
    }

    private static void ApplyFinishUniforms(ShaderMaterial mat, in ExteriorMaterialParams f)
    {
        mat.SetShaderParameter(
            MatParamFinishRough,
            new Vector4((float)f.RoughnessScale, (float)f.RoughnessMin, (float)f.RoughnessMax, (float)f.BareMetalRoughnessTarget));
        mat.SetShaderParameter(
            MatParamFinishCoat,
            new Vector4((float)f.ClearcoatStrength, (float)f.ClearcoatRoughness, (float)f.SpecularStrength, (float)f.SkyFresnelBoost));
        mat.SetShaderParameter(
            MatParamFinishSkin,
            new Vector4((float)f.SkinWavinessStrength, (float)f.SkinRibSpacingM, (float)f.PanelVariationStrength, (float)f.BrushedAnisotropyStrength));
        mat.SetShaderParameter(
            MatParamFinishWear,
            new Vector4((float)f.EdgeWearStrength, (float)f.ExhaustAndOilStrength, (float)f.GrimeStrength, (float)f.FabricControlBlend));
    }

    private void ApplyExteriorMaterialBounds(in FleetCombatFxModel.AirframeFxBounds fx)
    {
        if (!s_exteriorMaterialsByAircraft.TryGetValue(_aircraftId, out List<ShaderMaterial>? mats) || mats.Count == 0)
        {
            return;
        }

        float halfSpan = fx.HalfSpan > 0.5f ? fx.HalfSpan : 5.6f;
        float noseZ = fx.LengthM > 1.0f ? fx.MinZ : -3.2f;
        float tailZ = fx.LengthM > 1.0f ? fx.MaxZ : 5.5f;
        float wingRootX = Mathf.Clamp(halfSpan * 0.13f, 0.45f, 1.45f);
        // Rear tail control surfaces (rudder/elevators) begin near the aft quarter of the fuselage.
        float tailFabricZ = Mathf.Lerp(noseZ, tailZ, 0.72f);
        var boundsVec = new Vector4(wingRootX, noseZ, tailFabricZ, halfSpan);

        for (int i = 0; i < mats.Count; i++)
        {
            mats[i].SetShaderParameter(MatParamFinishBounds, boundsVec);
        }
    }

    /// <summary>
    /// Collects all exterior PBR meshes after static-surface merging and binds per-instance
    /// wear seed and local-frame placement uniforms (zero per-frame allocations).
    /// </summary>
    /// <summary>
    /// Applies a 3-layer modular livery (ADR-0073 / Spec 0178) to all LOD0/1/2 airframe-skin
    /// surfaces without rebuilding geometry. Safe to call before or after adding to the tree,
    /// and safe to call repeatedly for live showroom switching in the Gallery.
    /// </summary>
    public void ApplyLivery(AircraftLiverySelection selection)
    {
        _activeLiverySelection = selection;
        if (string.IsNullOrEmpty(_aircraftId) || _airframeLiverySlots.Count == 0)
        {
            return;
        }

        if (!AircraftLiveryRuntime.TryResolve(_aircraftId, selection, out ResolvedAircraftLivery resolved))
        {
            return;
        }

        // If damage fracture materials are installed, restore intact overrides first so livery swaps cleanly.
        bool hadDamage = _fractureMaterialsInstalled;
        if (hadDamage)
        {
            RestoreOriginalMaterials();
        }

        for (int i = 0; i < _airframeLiverySlots.Count; i++)
        {
            (MeshInstance3D mi, int surfaceIndex, ShaderMaterial baseMat) = _airframeLiverySlots[i];
            if (!IsInstanceValid(mi) || !IsInstanceValid(baseMat))
            {
                continue;
            }

            ShaderMaterial liveryMat = AircraftLiveryRuntime.GetOrCreateLiveryMaterial(baseMat, resolved);
            if (surfaceIndex < 0)
            {
                mi.MaterialOverride = liveryMat;
            }
            else
            {
                mi.SetSurfaceOverrideMaterial(surfaceIndex, liveryMat);
            }
        }
    }

    private void FinalizeExteriorPbrInstances()
    {
        _exteriorPbrMeshes.Clear();
        _airframeLiverySlots.Clear();
        if (_model is not null)
        {
            CollectExteriorPbrMeshes(_model, _model);
        }

        for (int i = 0; i < _lods.Count; i++)
        {
            CollectExteriorPbrMeshes(_lods[i], _lods[i]);
        }

        PushInstanceWearToMeshes();
        if (!_activeLiverySelection.IsEmpty || AircraftLiveryRuntime.HasLiverySupport(_aircraftId))
        {
            ApplyLivery(_activeLiverySelection);
        }
    }

    private void CollectExteriorPbrMeshes(Node node, Node3D lodRoot)
    {
        string name = node.NameText();
        if (IsExcludedDamageShaderSubtree(name))
        {
            return;
        }

        if (node is MeshInstance3D { Mesh: not null } mi && UsesExteriorPbrMaterial(mi))
        {
            _exteriorPbrMeshes.Add(mi);
            RecordAirframeLiverySlots(mi);
            Transform3D toRoot = TransformBelow(mi, lodRoot);
            if (!toRoot.IsEqualApprox(Transform3D.Identity))
            {
                Quaternion q = toRoot.Basis.GetRotationQuaternion();
                mi.SetInstanceShaderParameter(DmgMeshOrigin, toRoot.Origin);
                mi.SetInstanceShaderParameter(DmgMeshRotation, new Vector4(q.X, q.Y, q.Z, q.W));
            }
        }

        int childCount = node.GetChildCount();
        for (int i = 0; i < childCount; i++)
        {
            CollectExteriorPbrMeshes(node.GetChild(i), lodRoot);
        }
    }

    private void RecordAirframeLiverySlots(MeshInstance3D mi)
    {
        if (mi.MaterialOverride is ShaderMaterial ov
            && IsExteriorPbrShader(ov.Shader)
            && IsAirframeSkinShaderMaterial(ov))
        {
            _airframeLiverySlots.Add((mi, -1, ov));
            return;
        }

        if (mi.Mesh is null)
        {
            return;
        }

        int count = mi.Mesh.GetSurfaceCount();
        for (int s = 0; s < count; s++)
        {
            if (mi.GetActiveMaterial(s) is ShaderMaterial sm
                && IsExteriorPbrShader(sm.Shader)
                && IsAirframeSkinShaderMaterial(sm))
            {
                _airframeLiverySlots.Add((mi, s, sm));
            }
        }
    }

    private static bool IsAirframeSkinShaderMaterial(ShaderMaterial sm)
    {
        Variant mode = sm.GetShaderParameter(MatParamMaterialMode);
        return mode.VariantType == Variant.Type.Int && mode.AsInt32() == 0;
    }

    private static bool UsesExteriorPbrMaterial(MeshInstance3D mi)
    {
        if (mi.MaterialOverride is ShaderMaterial ov && IsExteriorPbrShader(ov.Shader))
        {
            return true;
        }

        if (mi.Mesh is null)
        {
            return false;
        }

        int count = mi.Mesh.GetSurfaceCount();
        for (int s = 0; s < count; s++)
        {
            if (mi.GetActiveMaterial(s) is ShaderMaterial sm && IsExteriorPbrShader(sm.Shader))
            {
                return true;
            }
        }

        return false;
    }

    private void PushInstanceWearToMeshes()
    {
        for (int i = 0; i < _exteriorPbrMeshes.Count; i++)
        {
            MeshInstance3D mi = _exteriorPbrMeshes[i];
            if (IsInstanceValid(mi))
            {
                mi.SetInstanceShaderParameter(MatParamInstanceWear, _instanceWearVec);
            }
        }
    }

    /// <summary>
    /// Swaps a mesh to a cutaway <see cref="ArrayMesh"/> whose surfaces already carry their
    /// active materials, temporarily clearing index-based surface overrides so dropped surfaces
    /// never shift override slots onto the wrong surface (and restoring them on exit).
    /// </summary>
    private void SwapMeshPreservingOverrides(MeshInstance3D node, Mesh targetMesh, bool toCutaway)
    {
        if (toCutaway)
        {
            if (!_savedCutawayOverrides.ContainsKey(node))
            {
                int overrideCount = node.GetSurfaceOverrideMaterialCount();
                if (overrideCount > 0)
                {
                    var saved = new Material?[overrideCount];
                    bool any = false;
                    for (int s = 0; s < overrideCount; s++)
                    {
                        saved[s] = node.GetSurfaceOverrideMaterial(s);
                        if (saved[s] is not null)
                        {
                            any = true;
                        }
                    }

                    if (any)
                    {
                        _savedCutawayOverrides[node] = saved;
                    }
                }
            }

            node.Mesh = targetMesh;
            int newCount = targetMesh.GetSurfaceCount();
            for (int s = 0; s < newCount; s++)
            {
                node.SetSurfaceOverrideMaterial(s, null);
            }
        }
        else
        {
            node.Mesh = targetMesh;
            if (_savedCutawayOverrides.TryGetValue(node, out Material?[]? saved))
            {
                int limit = Math.Min(saved.Length, targetMesh.GetSurfaceCount());
                for (int s = 0; s < limit; s++)
                {
                    node.SetSurfaceOverrideMaterial(s, saved[s]);
                }
            }
        }
    }
}
