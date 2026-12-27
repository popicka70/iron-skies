using System;
using System.Collections.Generic;
using Godot;

namespace IronSkies.Game.World;

public sealed partial class GroundVehicleRenderer
{
    public const int MaxModelVehiclesPerPool = 128;

    private sealed class ModelBatch
    {
        public required MultiMeshInstance3D Node;
        public required MultiMesh MeshBatch;
        public required Rid Rid;
        public required float[] Buffer;
        public required ShaderMaterial Material;
        public int Count;
        public int LastVisible;
    }

    private readonly Dictionary<string, ModelBatch?> _modelBatches = new(StringComparer.Ordinal);
    private readonly List<ModelBatch> _activeModelBatches = new(16);

    private static readonly VertexColorModelLoader.Style ModelStyle = new(
        "ground-vehicles", new Color(0.32f, 0.30f, 0.22f).SrgbToLinear(), 0.78f, 0.20f,
        UseVertexColors: true, SurfaceInUv2: false);

    /// <summary>
    /// Loads the authored models before the flight, because the first vehicle of a type otherwise costs a
    /// frame of 20-60 ms when it comes into range.
    /// </summary>
    public void PrewarmModelBatches(IEnumerable<string> modelPaths)
    {
        if (!_initialized)
        {
            return;
        }

        var missing = new List<string>();
        foreach (string path in modelPaths)
        {
            if (!string.IsNullOrEmpty(path) && !_modelBatches.ContainsKey(path) && !missing.Contains(path))
            {
                missing.Add(path);
            }
        }

        VertexColorModelLoader.Load(missing, ModelStyle, AddModelBatch);
    }

    private ModelBatch? GetOrCreateModelBatch(string modelPath)
    {
        if (_modelBatches.TryGetValue(modelPath, out ModelBatch? existing))
        {
            return existing;
        }

        VertexColorModelLoader.Load(new[] { modelPath }, ModelStyle, AddModelBatch);
        return _modelBatches[modelPath];
    }

    private void AddModelBatch(string modelPath, VertexColorModelLoader.Model? loaded)
    {
        if (loaded is not { } model)
        {
            _modelBatches[modelPath] = null;
            return;
        }

        ShaderMaterial mat = CreateVehicleDamageMaterial(
            Colors.White,
            Math.Clamp(model.AverageRoughness, 0.25f, 0.96f),
            Math.Clamp(model.AverageMetallic, 0.0f, 0.90f));
        var mm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            Mesh = model.Mesh,
            InstanceCount = MaxModelVehiclesPerPool,
            VisibleInstanceCount = 0,
        };
        var node = new MultiMeshInstance3D
        {
            Name = $"GroundVehicleModel_{System.IO.Path.GetFileNameWithoutExtension(modelPath)}",
            Multimesh = mm,
            MaterialOverride = mat,
            CustomAabb = SharedBounds,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.On,
            Visible = false,
        };
        AddChild(node);
        var batch = new ModelBatch
        {
            Node = node,
            MeshBatch = mm,
            Rid = mm.GetRid(),
            Buffer = new float[MaxModelVehiclesPerPool * MultiMeshBulkUpload.StrideTransformColorCustom],
            Material = mat,
        };
        _modelBatches[modelPath] = batch;
        _activeModelBatches.Add(batch);
    }
}
