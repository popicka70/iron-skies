using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.Game;

public sealed partial class AircraftVisual : Node3D
{
    private static readonly StringName DmgAlbedoTex = "albedo_tex", DmgNormalTex = "normal_tex";
    private static readonly StringName DmgRoughnessTex = "roughness_tex", DmgMetallicTex = "metallic_tex";
    private static readonly StringName DmgAlbedoColor = "albedo_color", DmgRoughnessVal = "roughness_val";
    private static readonly StringName DmgMetallicVal = "metallic_val", DmgNormalScale = "normal_scale";
    private static readonly StringName DmgHasAlbedoTex = "has_albedo_tex", DmgHasNormalTex = "has_normal_tex";
    private static readonly StringName DmgHasRoughnessTex = "has_roughness_tex", DmgHasMetallicTex = "has_metallic_tex";
    private static readonly StringName DmgDetachedMask = "detached_mask", DmgWingCutX = "wing_cut_x";
    private static readonly StringName DmgTailCutZY = "tail_cut_zy", DmgDamageScorch = "damage_scorch", DmgPanelDamage = "panel_damage", DmgTailShape = "tail_shape", DmgBoomX = "boom_x", DmgMeshOrigin = "mesh_origin", DmgMeshRotation = "mesh_rotation",
        GlassLostBehindZ = "lost_behind_z", DmgLostWireCount = "lost_wire_count", DmgLostWireFrom = "lost_wire_from",
        DmgLostWireTo = "lost_wire_to";
    private static readonly StringName ReflectorParam = "reflector";

    private static readonly Dictionary<string, AirframeHitboxLayout> s_remoteHitboxCache = new(StringComparer.Ordinal);
    private static readonly string[] ExcludedDamageMaterialTokens =
    {
        "glass", "lens", "interior", "cockpit", "gauge", "dial", "instrument",
        "pilot_skin", "prop", "exhaust", "smoke", "flame", "flare", "light", "bulb",
    };

    /// <summary>Of these, what sits on a wing or engine in the exterior: it must go with the panel it sits on.</summary>
    private static readonly string[] CuttableHardwareTokens = { "exhaust", "cockpit_dark", "radial", "lens" };

    private readonly record struct BoundContractPart(Node3D Node, AirframePartId Part);
    private readonly record struct SavedSurfaceMaterial(MeshInstance3D Mesh, int SurfaceIndex, Material? Original);

    private AirframeDamageState? _cachedDamageState;
    private readonly double[] _remoteJammedDeflections = new double[AirframeDamageState.MovableSurfaceCount];
    private bool _hasRemoteJammedOverrides;
    private ushort _uploadedDamageRevision = ushort.MaxValue;
    private ushort _uploadedExtRevision = ushort.MaxValue;
    private bool _hasUploadedDamage;
    private double _damageTimeSec, _damageSpeedMs;
    private double _lastExternalRpm, _lastExternalFlap, _lastExternalGear = 1.0;
    private bool _electricalFailed, _instrumentsFailed;
    private ShaderMaterial? _reflectorSightMat;
    private Node3D? _reflectorLookupRoot;
    private bool _hasAppliedReflectorState, _lastAppliedReflectorOn;

    /// <summary>A mesh of the exterior with its box in model space, and what to give back after a repair.</summary>
    private readonly record struct LosableMesh(
        MeshInstance3D Mesh, AirframeDamageVisualModel.Vec3F Min, AirframeDamageVisualModel.Vec3F Max,
        uint Layers, GeometryInstance3D.ShadowCastingSetting Shadow, bool LongGlass);

    private List<LosableMesh>? _losableMeshes;
    private bool _contractPartNodesBound;
    private List<BoundContractPart>? _boundContractParts;
    private bool _fractureMaterialsInstalled, _fractureShaderMissing;
    private List<ShaderMaterial>? _damageMaterials;
    private List<SavedSurfaceMaterial>? _savedSurfaceMaterials;

    private AirframeHitboxLayout? _cachedHitboxLayout;
    private AirframeDamageVisualModel.FractureBounds _fractureBounds;
    private bool _fractureBoundsReady;

    private readonly AirframeDamageVisualModel.BreakStubSpec[] _stubSpecs =
        new AirframeDamageVisualModel.BreakStubSpec[AirframeDamageVisualModel.MaxBreakStubs];
    private readonly MeshInstance3D?[] _breakStubMeshes =
        new MeshInstance3D?[AirframeDamageVisualModel.MaxBreakStubs];
    private Node3D? _breakStubRoot;
    private StandardMaterial3D? _stubChromateMat, _stubMetalMat;

    private bool IsDamagePartDetached(AirframePartId part) =>
        (_syncedDetachedMask & AirframePartHierarchy.Mask(part)) != 0u;

    private bool IsSurfaceDamaged(AirframePartId part) =>
        _cachedDamageState is { IsIntact: false } dmg
        && (dmg.IsDetached(part) || dmg.IsJammed(part) || dmg.IsFreeFloating(part) || IsDamagePartDetached(part));

    private AirframeDamageVisualModel.SurfaceVisualState EvalSurfaceVisual(
        AirframePartId part, double commandedNormalized, float maxDeflectionDeg, float droopBiasDeg)
    {
        AirframeDamageState dmg = _cachedDamageState!;
        int surfIdx = AirframePartHierarchy.MovableSurfaceIndex(part);
        double jammedDefl = _hasRemoteJammedOverrides && (uint)surfIdx < (uint)_remoteJammedDeflections.Length
            ? _remoteJammedDeflections[surfIdx]
            : dmg.JammedDeflection(part);
        return AirframeDamageVisualModel.ComputeSurfaceState(
            part, dmg.DetachedMask, dmg.JammedMask, dmg.FreeFloatingMask,
            commandedNormalized, jammedDefl, maxDeflectionDeg,
            _damageSpeedMs, _damageTimeSec, droopBiasDeg);
    }

    private void UpdateEquipmentFailureFlags(AirframeDamageState? damage)
    {
        bool prevElec = _electricalFailed;
        if (damage is null || damage.IsIntact)
        {
            _electricalFailed = false;
            _instrumentsFailed = false;
        }
        else
        {
            _electricalFailed = damage.IsEquipmentFailed(EquipmentFailureFlags.Electrical);
            _instrumentsFailed = damage.IsEquipmentFailed(EquipmentFailureFlags.Instruments);
        }

        if (prevElec != _electricalFailed || _electricalFailed || (_hasAppliedReflectorState && !_lastAppliedReflectorOn))
        {
            SyncReflectorSightPower();
        }
    }

    private void SyncReflectorSightPower()
    {
        bool reflectorOn = !_electricalFailed;
        if (reflectorOn && !_hasAppliedReflectorState)
        {
            return;
        }

        Node3D searchRoot = _heroCockpit?.Root ?? _fighterCockpit?.Root ?? this;
        bool rootChanged = !ReferenceEquals(_reflectorLookupRoot, searchRoot);
        if (rootChanged || (_reflectorSightMat is not null && !IsInstanceValid(_reflectorSightMat)))
        {
            _reflectorLookupRoot = searchRoot;
            _reflectorSightMat = FindReflectorSightMaterial(_heroCockpit?.Root)
                ?? FindReflectorSightMaterial(_fighterCockpit?.Root)
                ?? FindReflectorSightMaterial(this);
            _hasAppliedReflectorState = false;
        }

        if (_reflectorSightMat is null || (_hasAppliedReflectorState && _lastAppliedReflectorOn == reflectorOn))
        {
            return;
        }

        _reflectorSightMat.SetShaderParameter(ReflectorParam, reflectorOn);
        _hasAppliedReflectorState = true;
        _lastAppliedReflectorOn = reflectorOn;
    }

    private static ShaderMaterial? FindReflectorSightMaterial(Node3D? root) =>
        root is not null && IsInstanceValid(root)
            && root.FindChild("ReflectorPane", true, false) is MeshInstance3D pane
            && pane.MaterialOverride is ShaderMaterial mat
            ? mat
            : null;

    private void ClearDamageVisualState()
    {
        _cachedDamageState = null;
        _hasRemoteJammedOverrides = false;
        Array.Clear(_remoteJammedDeflections);
        _uploadedDamageRevision = ushort.MaxValue;
        _uploadedExtRevision = ushort.MaxValue;
        _hasUploadedDamage = false;
        UpdateEquipmentFailureFlags(null);
        _damageTimeSec = 0.0;
        _damageSpeedMs = 0.0;
        RestoreOriginalMaterials();
        if (_breakStubRoot is not null) _breakStubRoot.Visible = false;
        SyncLostMeshes(0u);
        _gearRigShown.Up = float.NaN;
        if (_boundContractParts is not null)
            for (int i = 0; i < _boundContractParts.Count; i++)
            {
                string nm = _boundContractParts[i].Node.NameText();
                if (!nm.StartsWith("PropDisc_", StringComparison.Ordinal) && !IsGearPoseNode(nm) && !nm.StartsWith("Propeller", StringComparison.Ordinal))
                    _boundContractParts[i].Node.Visible = true;
            }
    }

    /// <summary>Nodes whose visibility the retraction pose sets every frame; wheels, tyres and oleos are not among them.</summary>
    private static bool IsGearPoseNode(string name) =>
        name is "GearMainL" or "GearMainR" or "GearTail";

    private void SyncDamageVisuals(
        AirframeDamageState damage, double delta, double speedMs, AirframeHitboxLayout? hitboxLayout, bool maskChanged)
    {
        if (damage.IsIntact)
        {
            if (_hasUploadedDamage || _cachedDamageState is not null) ClearDamageVisualState();
            return;
        }

        _cachedDamageState = damage;
        _damageTimeSec += delta > 0.0 && double.IsFinite(delta) ? Math.Min(delta, 0.1) : 0.0;
        _damageSpeedMs = double.IsFinite(speedMs) ? Math.Max(0.0, speedMs) : 0.0;
        UpdateEquipmentFailureFlags(damage);

        if (!_hasUploadedDamage && !AirframeDamageVisualModel.HasExteriorVisualDamage(damage))
        {
            return;
        }

        if (!_contractPartNodesBound)
        {
            _contractPartNodesBound = true;
            _boundContractParts = new List<BoundContractPart>(24);
            if (_model is not null) CollectContractPartNodes(_model, _boundContractParts);
            for (int i = 0; i < _lods.Count; i++) CollectContractPartNodes(_lods[i], _boundContractParts);
        }

        if (maskChanged && _boundContractParts is not null)
        {
            uint detached = damage.DetachedMask;
            for (int i = 0; i < _boundContractParts.Count; i++)
            {
                BoundContractPart entry = _boundContractParts[i];
                if ((detached & AirframePartHierarchy.Mask(entry.Part)) != 0u) entry.Node.Visible = false;
            }
        }

        EnsureFractureBounds(hitboxLayout);
        EnsureFractureMaterialsInstalled();

        if (!_hasUploadedDamage || damage.Revision != _uploadedDamageRevision || damage.ExtRevision != _uploadedExtRevision)
        {
            _uploadedDamageRevision = damage.Revision;
            _uploadedExtRevision = damage.ExtRevision;
            _hasUploadedDamage = true;
            UploadDamageShaderUniforms(damage); SyncBreakStubs(damage.DetachedMask);
            SyncLostMeshes(damage.DetachedMask);
        }
    }

    /// <summary>
    /// Hides what the shader cannot cut (glass, turrets, parts with their own pivot) once all of it has broken off.
    /// Uses layers, because the control rigs, gear and crew stations set <c>Visible</c> themselves.
    /// </summary>
    private void SyncLostMeshes(uint detachedMask)
    {
        if (_losableMeshes is null)
        {
            if (detachedMask == 0u) return;
            _losableMeshes = new List<LosableMesh>(64);
            if (_model is not null) CollectLosableMeshes(_model, Transform3D.Identity, _losableMeshes);
            for (int i = 0; i < _lods.Count; i++) CollectLosableMeshes(_lods[i], Transform3D.Identity, _losableMeshes);
            if (_diveBrakeRoot is not null) CollectLosableMeshes(_diveBrakeRoot, _diveBrakeRoot.Transform, _losableMeshes);
        }

        bool rearLost = (detachedMask & AirframePartHierarchy.Mask(AirframePartId.FuselageRear)) != 0u;
        for (int i = 0; i < _losableMeshes.Count; i++)
        {
            LosableMesh m = _losableMeshes[i];
            if (!IsInstanceValid(m.Mesh)) continue;
            bool lost = AirframeDamageVisualModel.IsBoxDetached(m.Min, m.Max, detachedMask, in _fractureBounds);
            m.Mesh.Layers = lost ? 0u : m.Layers;
            m.Mesh.CastShadow = lost ? GeometryInstance3D.ShadowCastingSetting.Off : m.Shadow;
            if (m.LongGlass) m.Mesh.SetInstanceShaderParameter(GlassLostBehindZ, rearLost ? _fractureBounds.TailCutZY.X : 1000.0f);
        }
        if (detachedMask == 0u) _losableMeshes = null;
    }

    private static void CollectLosableMeshes(Node node, Transform3D toModel, List<LosableMesh> dest, bool propeller = false)
    {
        propeller |= node.NameText().StartsWith("Prop", StringComparison.Ordinal);
        if (node is MeshInstance3D { Mesh: not null } mi)
        {
            Aabb box = toModel * mi.GetAabb();
            // The disc of a propeller reaches over the fuselage: its hub decides.
            if (propeller) box = new Aabb(box.GetCenter(), Vector3.Zero);
            Vector3 end = box.End;
            dest.Add(new LosableMesh(mi, new(box.Position.X, box.Position.Y, box.Position.Z), new(end.X, end.Y, end.Z),
                mi.Layers, mi.CastShadow, IsLongGlass(mi, toModel)));
        }
        int count = node.GetChildCount();
        for (int i = 0; i < count; i++)
        {
            Node child = node.GetChild(i);
            CollectLosableMeshes(child, child is Node3D n3d ? toModel * n3d.Transform : toModel, dest, propeller);
        }
    }

    /// <summary>One mesh for the glass of nose and tail (tu2, pe2, he111). A canopy belongs to the cockpit and stays.</summary>
    private static bool IsLongGlass(MeshInstance3D mi, Transform3D toModel)
    {
        if (s_canopyGlassShader is null || !toModel.IsEqualApprox(Transform3D.Identity)
            || mi.NameText().Contains("Canopy", StringComparison.Ordinal)) return false;
        for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
            if (mi.GetActiveMaterial(s) is ShaderMaterial mat && mat.Shader == s_canopyGlassShader) return true;
        return false;
    }

    private void ApplyRemoteDetachedAndSurfaceOverrides(double flapPosition, double gearPosition)
    {
        if (_cachedDamageState is null || _cachedDamageState.IsIntact) return;
        Span<double> jammed = stackalloc double[AirframeDamageState.MovableSurfaceCount];
        for (int i = 0; i < AirframeDamageState.MovableSurfaceCount; i++)
        {
            jammed[i] = _cachedDamageState.JammedDeflection(AirframePartHierarchy.MovableSurfacePart(i));
        }
        ApplyRemoteDetachedAndSurfaceOverrides(flapPosition, gearPosition, jammed);
    }

    public void ApplyRemoteDetachedAndSurfaceOverrides(
        double flapPosition, double gearPosition, ReadOnlySpan<double> jammedDeflections)
    {
        if (_cachedDamageState is null || _cachedDamageState.IsIntact) return;
        int copyCount = Math.Min(jammedDeflections.Length, _remoteJammedDeflections.Length);
        for (int i = 0; i < copyCount; i++)
        {
            _remoteJammedDeflections[i] = jammedDeflections[i];
        }
        for (int i = copyCount; i < _remoteJammedDeflections.Length; i++)
        {
            _remoteJammedDeflections[i] = 0.0;
        }
        _hasRemoteJammedOverrides = copyCount > 0;

        if (_useShowcaseExterior)
        {
            UpdateShowcaseExterior(0.0, 0.0, 0.0, flapPosition, gearPosition, 70.0, false,
                _damageSpeedMs, 0.0, _lastExternalRpm, false, 0.5, 0.0,
                SpitfireExteriorMotionModel.StandingWheelLoadN, SpitfireExteriorMotionModel.StandingWheelLoadN, 0.0, 0.0);
        }
        else if (_useFleetLivingExterior)
        {
            UpdateFleetLivingExterior(0.0, 0.0, 0.0, flapPosition, gearPosition, 70.0, false,
                _damageSpeedMs, 0.0, _lastExternalRpm, 0.5, 0.0, 0.0, 0.0, 0.0, 0.0);
        }
        else
        {
            if (_flapLeft is not null && IsSurfaceDamaged(AirframePartId.FlapL))
            {
                var st = EvalSurfaceVisual(AirframePartId.FlapL, flapPosition, 45.0f, 0.0f);
                _flapLeft.Visible = st.Visible;
                _flapLeft.Rotation = new Vector3(Mathf.DegToRad(st.DeflectionDeg), 0.0f, 0.0f);
            }
            if (_flapRight is not null && IsSurfaceDamaged(AirframePartId.FlapR))
            {
                var st = EvalSurfaceVisual(AirframePartId.FlapR, flapPosition, 45.0f, 0.0f);
                _flapRight.Visible = st.Visible;
                _flapRight.Rotation = new Vector3(Mathf.DegToRad(st.DeflectionDeg), 0.0f, 0.0f);
            }
        }
    }

    private void EnsureFractureBounds(AirframeHitboxLayout? suppliedLayout)
    {
        if (suppliedLayout is not null && !ReferenceEquals(_cachedHitboxLayout, suppliedLayout))
        {
            _cachedHitboxLayout = suppliedLayout;
            _fractureBounds = AirframeDamageVisualModel.ComputeFractureBounds(suppliedLayout);
            _fractureBoundsReady = true;
            return;
        }
        if (_fractureBoundsReady) return;

        if (!s_remoteHitboxCache.TryGetValue(_aircraftId, out AirframeHitboxLayout? layout))
        {
            layout = TryLoadHitboxLayoutFromAssets(_aircraftId);
            if (layout is not null) s_remoteHitboxCache[_aircraftId] = layout;
        }
        if (layout is not null)
        {
            _cachedHitboxLayout = layout;
            _fractureBounds = AirframeDamageVisualModel.ComputeFractureBounds(layout);
            _fractureBoundsReady = true;
            return;
        }

        FleetCombatFxModel.AirframeFxBounds fx = ComputeOrGetFxBounds();
        float halfSpan = MathF.Max(4.0f, fx.HalfSpan), len = MathF.Max(7.5f, fx.LengthM);
        float inner = Math.Clamp(halfSpan * 0.14f, 0.45f, 1.4f);
        float outer = Math.Clamp(halfSpan * 0.48f, inner + 0.5f, halfSpan * 0.85f);
        _fractureBounds = new AirframeDamageVisualModel.FractureBounds(
            new AirframeDamageVisualModel.Vec4F(-inner, -outer, inner, outer),
            new AirframeDamageVisualModel.Vec4F(len * 0.24f, len * 0.40f, MathF.Max(0.45f, fx.MaxY * 0.30f), -len * 0.22f),
            outer - inner, halfSpan - outer, halfSpan * 0.28f, MathF.Max(0.5f, fx.MaxY * 0.6f), inner * 0.9f);
        _fractureBoundsReady = true;
    }

    /// <summary>Text of the aircraft's optional <c>damage.json</c> (measured hit volumes), or null.</summary>
    internal static string? ReadDamageJson(string aircraftDir)
    {
        string path = $"{aircraftDir}/damage.json";
        return FileAccess.FileExists(path) ? FileAccess.GetFileAsString(path) : null;
    }

    private static AirframeHitboxLayout? TryLoadHitboxLayoutFromAssets(string aircraftId)
    {
        if (string.IsNullOrEmpty(aircraftId)) return null;
        string dir = $"res://assets/aircraft/{aircraftId}";
        string jsonPath = $"{dir}/aircraft.json";
        if (!FileAccess.FileExists(jsonPath)) return null;
        try
        {
            string csvPath = $"{dir}/aero.csv";
            string? csv = FileAccess.FileExists(csvPath) ? FileAccess.GetFileAsString(csvPath) : null;
            return AirframeHitboxLayout.FromDefinition(AircraftLoader.Parse(
                FileAccess.GetFileAsString(jsonPath), csv, ReadDamageJson(dir)));
        }
        catch (Exception) { return null; }
    }

    private void EnsureFractureMaterialsInstalled()
    {
        if (_fractureMaterialsInstalled || _fractureShaderMissing) return;
        Shader? shader = EnsureDamagedPbrShader();
        if (shader is null) { _fractureShaderMissing = true; return; }
        _fractureMaterialsInstalled = true;
        _damageMaterials = new List<ShaderMaterial>(4);
        _savedSurfaceMaterials = new List<SavedSurfaceMaterial>(16);
        var clonedBySource = new Dictionary<Material, ShaderMaterial>();
        if (_model is not null) InstallFractureMaterialsRecursive(_model, shader, clonedBySource);
        for (int i = 0; i < _lods.Count; i++) InstallFractureMaterialsRecursive(_lods[i], shader, clonedBySource);
    }

    private void InstallFractureMaterialsRecursive(
        Node node, Shader shader, Dictionary<Material, ShaderMaterial> clonedBySource)
    {
        string name = node.NameText();
        if (IsExcludedDamageShaderSubtree(name)) return;
        // MergeStaticSurfaces names its node after whichever mesh came first: the parent tells what it is.
        bool hardware = name == "RadialEngines" || name.StartsWith("Exterior", StringComparison.Ordinal)
            || (name.EndsWith("_merged", StringComparison.Ordinal)
                && node.GetParent() is Node3D root && (root == _model || _lods.Contains(root)));
        if (node is MeshInstance3D mi && mi.Mesh is Mesh mesh
            && (mi.Transform.Origin.LengthSquared() <= 0.25f || hardware))
        {
            // Other nodes with an origin of their own turn around it and keep the old rule.
            if (hardware)
            {
                Quaternion q = mi.Transform.Basis.GetRotationQuaternion();
                mi.SetInstanceShaderParameter(DmgMeshOrigin, mi.Transform.Origin);
                mi.SetInstanceShaderParameter(DmgMeshRotation, new Vector4(q.X, q.Y, q.Z, q.W));
            }
            if (mi.MaterialOverride is Material ovMat && IsExteriorDamageableSource(ovMat, hardware))
            {
                _savedSurfaceMaterials!.Add(new SavedSurfaceMaterial(mi, -1, ovMat));
                mi.MaterialOverride = GetOrCloneDamageMaterial(shader, ovMat, clonedBySource);
            }
            else if (mi.MaterialOverride is null)
            {
                int surfCount = mesh.GetSurfaceCount();
                for (int s = 0; s < surfCount; s++)
                {
                    if (mi.GetActiveMaterial(s) is Material surfMat && IsExteriorDamageableSource(surfMat, hardware))
                    {
                        _savedSurfaceMaterials!.Add(new SavedSurfaceMaterial(mi, s, mi.GetSurfaceOverrideMaterial(s)));
                        mi.SetSurfaceOverrideMaterial(s, GetOrCloneDamageMaterial(shader, surfMat, clonedBySource));
                    }
                }
            }
        }
        int childCount = node.GetChildCount();
        for (int i = 0; i < childCount; i++) InstallFractureMaterialsRecursive(node.GetChild(i), shader, clonedBySource);
    }

    private static bool IsExteriorDamageableSource(Material mat, bool hardware) =>
        mat is ShaderMaterial sm
            ? IsExteriorPbrShader(sm.Shader)
            : mat is StandardMaterial3D std && IsExteriorDamageableMaterial(std, hardware);

    private ShaderMaterial GetOrCloneDamageMaterial(
        Shader shader, Material src, Dictionary<Material, ShaderMaterial> cache)
    {
        if (cache.TryGetValue(src, out ShaderMaterial? existing)) return existing;
        ShaderMaterial mat;
        if (src is ShaderMaterial srcShader)
        {
            // Already a Spec 0080 exterior PBR material: duplicate to keep all textures & finish uniforms
            // bit-identical; keep cull_back intact shader until a part actually detaches.
            mat = (ShaderMaterial)srcShader.Duplicate();
            if (ReferenceEquals(srcShader.Shader, EnsureExteriorPbrShader())
                && (_cachedDamageState is null || _cachedDamageState.DetachedMask == 0u))
            {
                mat.Shader = srcShader.Shader;
                mat.NextPass = srcShader.NextPass;
            }
            else
            {
                mat.Shader = shader;
                mat.NextPass = null;
            }
            mat.ResourceName = string.IsNullOrEmpty(src.ResourceName) ? "airframe_damaged" : src.ResourceName + "_damaged";
        }
        else
        {
            StandardMaterial3D std = (StandardMaterial3D)src;
            mat = new ShaderMaterial
            {
                Shader = shader,
                ResourceName = string.IsNullOrEmpty(src.ResourceName) ? "airframe_damaged" : src.ResourceName + "_damaged",
            };
            CopyStandardToExteriorPbr(
                mat, std, ExteriorSurfaceRole.PaintedHardware, in _exteriorFinishParams,
                IronSkies.FlightModel.Combat.AircraftFactionResolver.IsWw1Aircraft(_aircraftId));
        }

        cache[src] = mat;
        _damageMaterials!.Add(mat);
        return mat;
    }

    private void RestoreOriginalMaterials()
    {
        if (_savedSurfaceMaterials is null) return;
        for (int i = 0; i < _savedSurfaceMaterials.Count; i++)
        {
            SavedSurfaceMaterial slot = _savedSurfaceMaterials[i];
            if (!IsInstanceValid(slot.Mesh)) continue;
            if (slot.SurfaceIndex < 0) slot.Mesh.MaterialOverride = slot.Original;
            else slot.Mesh.SetSurfaceOverrideMaterial(slot.SurfaceIndex, slot.Original);
        }
        _savedSurfaceMaterials.Clear();
        _damageMaterials?.Clear();
        _fractureMaterialsInstalled = false;
    }

    private void UploadDamageShaderUniforms(AirframeDamageState damage)
    {
        if (_damageMaterials is null || _damageMaterials.Count == 0) return;
        AirframeDamageVisualModel.DamageShaderUniforms u =
            AirframeDamageVisualModel.ComputeShaderUniforms(damage, in _fractureBounds);
        Vector4 wingCut = new(u.WingCutX.X, u.WingCutX.Y, u.WingCutX.Z, u.WingCutX.W);
        Vector4 tailCut = new(u.TailCutZY.X, u.TailCutZY.Y, u.TailCutZY.Z, u.TailCutZY.W);
        Vector4 tailShape = new(u.TailShape.X, u.TailShape.Y, u.TailShape.Z, u.TailShape.W);
        Vector4 scorch = new(u.DamageScorch.X, u.DamageScorch.Y, u.DamageScorch.Z, u.DamageScorch.W);
        Vector4 panel = new(u.PanelDamage.X, u.PanelDamage.Y, u.PanelDamage.Z, u.PanelDamage.W);
        (Vector3[] wireFrom, Vector3[] wireTo, int wires) = LostWires(u.DetachedMask);
        Shader? intactShader = EnsureExteriorPbrShader();
        Shader? fractureShader = EnsureDamagedPbrShader();
        for (int i = 0; i < _damageMaterials.Count; i++)
        {
            ShaderMaterial mat = _damageMaterials[i];
            if (u.DetachedMask != 0u && fractureShader is not null && !ReferenceEquals(mat.Shader, fractureShader))
            {
                mat.Shader = fractureShader;
                mat.NextPass = null;
            }
            else if (u.DetachedMask == 0u && intactShader is not null && mat.NextPass is not null && !ReferenceEquals(mat.Shader, intactShader))
            {
                mat.Shader = intactShader;
            }
            mat.SetShaderParameter(DmgLostWireCount, wires);
            if (wires > 0) { mat.SetShaderParameter(DmgLostWireFrom, wireFrom); mat.SetShaderParameter(DmgLostWireTo, wireTo); }
            mat.SetShaderParameter(DmgDetachedMask, u.DetachedMask); mat.SetShaderParameter(DmgWingCutX, wingCut);
            mat.SetShaderParameter(DmgTailCutZY, tailCut); mat.SetShaderParameter(DmgDamageScorch, scorch); mat.SetShaderParameter(DmgPanelDamage, panel);
            mat.SetShaderParameter(DmgTailShape, tailShape); mat.SetShaderParameter(DmgBoomX, u.BoomX);
        }
    }

    private static readonly Dictionary<string, AirframeDamageVisualModel.AerialWire[]> s_aerialWires = new(StringComparer.Ordinal);

    private (Vector3[] From, Vector3[] To, int Count) LostWires(uint detachedMask)
    {
        if (detachedMask == 0u) return ([], [], 0);
        if (!s_aerialWires.TryGetValue(_aircraftId, out AirframeDamageVisualModel.AerialWire[]? wires))
        {
            try { wires = AirframeDamageVisualModel.ParseAerialWires(ReadDamageJson($"res://assets/aircraft/{_aircraftId}")); }
            catch (Exception e) { GD.PushError($"Aerial wires of {_aircraftId} not read: {e.Message}"); wires = []; }
            s_aerialWires[_aircraftId] = wires;
        }
        const int Max = AirframeDamageVisualModel.MaxWireSegments;
        Span<AirframeDamageVisualModel.Vec3F> a = stackalloc AirframeDamageVisualModel.Vec3F[Max], b = stackalloc AirframeDamageVisualModel.Vec3F[Max];
        int count = AirframeDamageVisualModel.FillLostWires(wires, detachedMask, in _fractureBounds, a, b);
        if (count == 0) return ([], [], 0);
        var from = new Vector3[Max];
        var to = new Vector3[Max];
        for (int i = 0; i < count; i++) (from[i], to[i]) = (new(a[i].X, a[i].Y, a[i].Z), new(b[i].X, b[i].Y, b[i].Z));
        return (from, to, count);
    }

    private void SyncBreakStubs(uint detachedMask)
    {
        if (_cachedHitboxLayout is null || detachedMask == 0u)
        {
            if (_breakStubRoot is not null) _breakStubRoot.Visible = false;
            return;
        }
        int count = AirframeDamageVisualModel.FillBreakStubs(_stubSpecs, detachedMask, in _fractureBounds, _cachedHitboxLayout);
        bool anyVisible = false;
        for (int i = 0; i < count; i++)
        {
            ref readonly AirframeDamageVisualModel.BreakStubSpec spec = ref _stubSpecs[i];
            if (!spec.IsExposed) { if (_breakStubMeshes[i] is { } existing) existing.Visible = false; continue; }
            anyVisible = true;
            AirframeDamageVisualModel.BreakStubSpec fitted =
                _damageDecals is { FittedStubs: { } fits } && i < fits.Length ? fits[i] : spec;
            if (_breakStubRoot is null)
            {
                _breakStubRoot = new Node3D { Name = "BreakStubPool" };
                _stubChromateMat = new StandardMaterial3D { AlbedoColor = new Color(0.28f, 0.34f, 0.16f), Roughness = 0.78f, Metallic = 0.25f, CullMode = BaseMaterial3D.CullModeEnum.Disabled };
                _stubMetalMat = new StandardMaterial3D { AlbedoColor = new Color(0.56f, 0.58f, 0.60f), Roughness = 0.38f, Metallic = 0.85f, CullMode = BaseMaterial3D.CullModeEnum.Disabled };
                AddChild(_breakStubRoot);
            }
            if (_breakStubMeshes[i] is null)
            {
                var stubNode = new MeshInstance3D
                {
                    Name = $"BreakStub_{spec.PartId}",
                    Mesh = BuildBreakStubMesh(in fitted, _stubChromateMat!, _stubMetalMat!),
                    Position = new Vector3(fitted.CenterGodot.X, fitted.CenterGodot.Y, fitted.CenterGodot.Z),
                };
                _breakStubRoot.AddChild(stubNode);
                _breakStubMeshes[i] = stubNode;
            }
            _breakStubMeshes[i]!.Visible = true;
        }
        if (_breakStubRoot is not null) _breakStubRoot.Visible = anyVisible;
    }

    private static ArrayMesh BuildBreakStubMesh(in AirframeDamageVisualModel.BreakStubSpec spec, Material chromateMat, Material metalMat)
    {
        float sx = spec.SizeGodot.X, sy = spec.SizeGodot.Y, sz = spec.SizeGodot.Z;
        var mesh = new ArrayMesh();
        var web = new SurfaceTool(); web.Begin(Mesh.PrimitiveType.Triangles);
        AddBox(web, Vector3.Zero, new Vector3(sx * 0.55f, sy * 0.58f, sz * 0.55f));
        web.Commit(mesh); mesh.SurfaceSetMaterial(0, chromateMat);

        var metal = new SurfaceTool(); metal.Begin(Mesh.PrimitiveType.Triangles);
        if (spec.NormalAxis is AirframeDamageVisualModel.StubNormalAxis.NegX or AirframeDamageVisualModel.StubNormalAxis.PosX)
        {
            float ft = MathF.Max(0.025f, sy * 0.16f), rt = MathF.Max(0.02f, sz * 0.08f);
            AddBox(metal, new Vector3(0.0f, sy * 0.34f, 0.0f), new Vector3(sx, ft, sz * 0.85f));
            AddBox(metal, new Vector3(0.0f, -sy * 0.34f, 0.0f), new Vector3(sx, ft, sz * 0.85f));
            AddBox(metal, new Vector3(0.0f, 0.0f, -sz * 0.28f), new Vector3(sx * 0.9f, sy * 0.72f, rt));
            AddBox(metal, new Vector3(0.0f, 0.0f, sz * 0.28f), new Vector3(sx * 0.9f, sy * 0.72f, rt));
        }
        else if (spec.NormalAxis == AirframeDamageVisualModel.StubNormalAxis.PosY)
        {
            float rt = MathF.Max(0.025f, sz * 0.14f);
            AddBox(metal, new Vector3(0.0f, 0.0f, -sz * 0.25f), new Vector3(sx * 0.85f, sy, rt));
            AddBox(metal, new Vector3(0.0f, 0.0f, sz * 0.25f), new Vector3(sx * 0.85f, sy, rt));
        }
        else
        {
            float r = MathF.Max(0.03f, MathF.Min(sx, sy) * 0.14f);
            AddBox(metal, new Vector3(0.0f, sy * 0.36f, 0.0f), new Vector3(sx * 0.78f, r, sz));
            AddBox(metal, new Vector3(0.0f, -sy * 0.36f, 0.0f), new Vector3(sx * 0.78f, r, sz));
            AddBox(metal, new Vector3(-sx * 0.36f, 0.0f, 0.0f), new Vector3(r, sy * 0.78f, sz));
            AddBox(metal, new Vector3(sx * 0.36f, 0.0f, 0.0f), new Vector3(r, sy * 0.78f, sz));
        }
        metal.Commit(mesh); mesh.SurfaceSetMaterial(1, metalMat);
        return mesh;
    }

    private static void AddBox(SurfaceTool st, Vector3 center, Vector3 size)
    {
        Vector3 h = size * 0.5f;
        ReadOnlySpan<Vector3> normals = stackalloc Vector3[]
            { Vector3.Right, Vector3.Left, Vector3.Up, Vector3.Down, Vector3.Back, Vector3.Forward };
        for (int f = 0; f < 6; f++)
        {
            Vector3 n = normals[f], u = f < 2 ? Vector3.Forward : Vector3.Right, v = n.Cross(u);
            Vector3 c = center + n * h, du = u * h, dv = v * h;
            st.SetNormal(n); st.AddVertex(c - du - dv); st.SetNormal(n); st.AddVertex(c + du - dv); st.SetNormal(n); st.AddVertex(c + du + dv);
            st.SetNormal(n); st.AddVertex(c - du - dv); st.SetNormal(n); st.AddVertex(c + du + dv); st.SetNormal(n); st.AddVertex(c - du + dv);
        }
    }

    private static void CollectContractPartNodes(Node node, List<BoundContractPart> dest)
    {
        if (node is Node3D n3d && TryMapContractNodeToPart(n3d.NameText(), out AirframePartId part))
            dest.Add(new BoundContractPart(n3d, part));
        int count = node.GetChildCount();
        for (int i = 0; i < count; i++) CollectContractPartNodes(node.GetChild(i), dest);
    }

    private static bool TryMapContractNodeToPart(string name, out AirframePartId part)
    {
        AirframePartId? mapped = name switch
        {
            "AileronL" => AirframePartId.AileronL, "AileronR" => AirframePartId.AileronR,
            "FlapL" => AirframePartId.FlapL, "FlapR" => AirframePartId.FlapR,
            "ElevatorL" => AirframePartId.ElevatorL, "ElevatorR" => AirframePartId.ElevatorR,
            "Rudder" or "RudderL" or "RudderR" => AirframePartId.Rudder,
            "DragRudderUpperL" or "DragRudderLowerL" => AirframePartId.WingOuterL,
            "DragRudderUpperR" or "DragRudderLowerR" => AirframePartId.WingOuterR,
            "GearMainL" or "GearOleoL" or "GearOleoPistonL" or "GearWheelL" or "GearTyreMainL" or "GearTyreHubL" => AirframePartId.GearMainL,
            "GearMainR" or "GearOleoR" or "GearOleoPistonR" or "GearWheelR" or "GearTyreMainR" or "GearTyreHubR" => AirframePartId.GearMainR,
            "GearTail" or "GearWheelTail" or "GearTailWheel" or "GearNoseWheel" or "GearTyreTail" or "GearTyreHubTail" => AirframePartId.GearTailOrNose,
            "Propeller" or "PropellerL" or "PropellerL1" or "PropDisc_Propeller" or "PropDisc_PropellerL" or "PropDisc_PropellerL1" => AirframePartId.Propeller0,
            "PropellerR" or "PropellerL2" or "PropDisc_PropellerR" or "PropDisc_PropellerL2" => AirframePartId.Propeller1,
            "PropellerR1" or "PropDisc_PropellerR1" => AirframePartId.Propeller2,
            "PropellerR2" or "PropDisc_PropellerR2" => AirframePartId.Propeller3,
            _ => null,
        };
        part = mapped.GetValueOrDefault();
        return mapped.HasValue;
    }

    private static bool IsExcludedDamageShaderSubtree(string name) =>
        name is "CockpitInterior" or "PilotLod0" or "PilotLod1" or "BreakStubPool" or "AirframeDebrisPool"
            or "Canopy" or "CanopyHoodGlass" or "WindscreenGlass" or "RearCanopyGlass"
            or "ExteriorGlass" or "ExteriorOpticalGlass"
        || name.StartsWith("PropDisc_", StringComparison.Ordinal) || name.StartsWith("Needle", StringComparison.Ordinal);

    private static bool IsExteriorDamageableMaterial(StandardMaterial3D mat, bool hardware)
    {
        if (hardware && mat.ResourceName == "window") return true; // near-black panes: opaque looks the same
        if (mat.Transparency != BaseMaterial3D.TransparencyEnum.Disabled
            || mat.ShadingMode == BaseMaterial3D.ShadingModeEnum.Unshaded
            || mat.BlendMode != BaseMaterial3D.BlendModeEnum.Mix) return false;
        string r = mat.ResourceName;
        if (string.IsNullOrEmpty(r)) return true;
        if (hardware && !mat.EmissionEnabled)
        {
            for (int i = 0; i < CuttableHardwareTokens.Length; i++)
                if (r.Contains(CuttableHardwareTokens[i], StringComparison.OrdinalIgnoreCase)) return true;
        }
        for (int i = 0; i < ExcludedDamageMaterialTokens.Length; i++)
            if (r.Contains(ExcludedDamageMaterialTokens[i], StringComparison.OrdinalIgnoreCase)) return false;
        return true;
    }
}
