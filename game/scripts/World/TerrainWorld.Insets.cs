using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.World;

public sealed partial class TerrainWorld : Node3D
{
    private void ConfigureInsets()
    {
        DisposeInsets(disposePack: false);
        _airfieldOrthoPack ??= AirfieldOrthoPack.TryLoadDefault();
        _airfieldOrthoAppliedValid = false;
        _appliedAirfieldOrthoId = null;
        SyncInsets();
    }

    private void DisposeInsets(bool disposePack)
    {
        static void ClearInsetParams(ShaderMaterial? mat)
        {
            if (mat is null || !GodotObject.IsInstanceValid(mat))
            {
                return;
            }

            mat.SetShaderParameter("mid_tex", default);
            mat.SetShaderParameter("mid_enabled", 0.0f);
            mat.SetShaderParameter("local_tex", default);
            mat.SetShaderParameter("local_enabled", 0.0f);
            mat.SetShaderParameter(ParamAirfieldOrthoTex, default);
            mat.SetShaderParameter(ParamAirfieldOrthoEnabled, 0.0f);
        }

        ClearInsetParams(_material);
        ClearInsetParams(_lowlandMaterial);

        foreach ((_, Task<Texture2D?> task) in _pendingInsets.Values)
        {
            task.ContinueWith(
                static done => done.Result?.Dispose(),
                TaskContinuationOptions.OnlyOnRanToCompletion);
        }

        _pendingInsets.Clear();
        foreach (Inset inset in _insetCache.Values)
        {
            inset.Texture.Dispose();
        }

        _insetCache.Clear();
        _insets.Clear();
        _appliedMidInset = null;
        _appliedLocalInset = null;
        _insetAppliedValid = false;
        _appliedAirfieldOrthoId = null;
        _airfieldOrthoAppliedValid = false;
        if (disposePack)
        {
            _airfieldOrthoPack?.Dispose();
            _airfieldOrthoPack = null;
        }
    }

    /// <summary>
    /// Loads textures for newly resident layers and drops textures for unloaded ones,
    /// reusing already decoded textures. Called at build and when patches change.
    /// </summary>
    private void SyncInsets()
    {
        if (_material is null)
        {
            return;
        }

        var wanted = new HashSet<string>();
        foreach (TerrainLayer layer in _map.Layers)
        {
            if (layer.Map.SourceDirectory == _textureDirectory)
            {
                continue;
            }

            string id = layer.Map.Meta.Id;
            wanted.Add(id);
            if (_insetCache.TryGetValue(id, out Inset? cached))
            {
                cached.Layer = layer;
                continue;
            }

            string path = $"{layer.Map.SourceDirectory}/{layer.Map.Meta.OrthoFile}";
            if (!FileAccess.FileExists(path))
            {
                continue;
            }

            if (_ready)
            {
                if (!_pendingInsets.ContainsKey(id))
                {
                    string asyncPath = path;
                    _pendingInsets[id] = (layer, Task.Run(() => LoadTexture(asyncPath)));
                }
                continue;
            }

            Texture2D? texture = LoadTexture(path);
            if (texture is null)
            {
                continue;
            }

            _insetCache[id] = new Inset { Layer = layer, Texture = texture };
        }

        var stale = new List<string>();
        foreach (string id in _insetCache.Keys)
        {
            if (!wanted.Contains(id))
            {
                stale.Add(id);
            }
        }

        List<Texture2D>? evictedTextures = null;
        foreach (string id in stale)
        {
            if (_insetCache.Remove(id, out Inset? removed))
            {
                (evictedTextures ??= new List<Texture2D>()).Add(removed.Texture);
            }
        }

        var stalePending = new List<string>();
        foreach (string id in _pendingInsets.Keys)
        {
            if (!wanted.Contains(id))
            {
                stalePending.Add(id);
            }
        }

        foreach (string id in stalePending)
        {
            if (_pendingInsets.Remove(id, out (TerrainLayer _, Task<Texture2D?> Task) dropped))
            {
                dropped.Task.ContinueWith(
                    static done => done.Result?.Dispose(),
                    TaskContinuationOptions.OnlyOnRanToCompletion);
            }
        }

        _insets.Clear();
        _insets.AddRange(_insetCache.Values);
        _insetAppliedValid = false;
        UpdateInsets();
        if (evictedTextures is not null)
        {
            foreach (Texture2D tex in evictedTextures)
            {
                tex.Dispose();
            }
        }
    }

    private void DrainPendingInsets()
    {
        if (_pendingInsets.Count == 0)
        {
            return;
        }

        string? finishedId = null;
        foreach ((string id, (TerrainLayer _, Task<Texture2D?> task)) in _pendingInsets)
        {
            if (task.IsCompleted)
            {
                finishedId = id;
                break;
            }
        }

        if (finishedId is null)
        {
            return;
        }

        (TerrainLayer layer, Task<Texture2D?> doneTask) = _pendingInsets[finishedId];
        _pendingInsets.Remove(finishedId);
        if ((doneTask.IsCompletedSuccessfully ? doneTask.Result : null) is not { } texture)
        {
            return;
        }

        _insetCache[finishedId] = new Inset
        {
            Layer = layer,
            Texture = texture,
        };
        _insets.Clear();
        _insets.AddRange(_insetCache.Values);
        _insetAppliedValid = false;
        UpdateInsets();
    }

    private void UpdateInsets()
    {
        if (_material is null)
        {
            return;
        }

        UpdateAirfieldOrtho();
        if (_insets.Count == 0)
        {
            return;
        }

        double east = _focus.X;
        double north = -_focus.Z;
        Inset? mid = null;
        Inset? local = null;
        foreach (Inset inset in _insets)
        {
            TerrainLayer layer = inset.Layer;
            double half = layer.Map.HalfExtent;
            if (Math.Abs(east - layer.OffsetEast) > half
                || Math.Abs(north - layer.OffsetNorth) > half)
            {
                continue;
            }

            if (half <= 50_000.0)
            {
                if (IsBetterInset(local, inset, east, north))
                {
                    local = inset;
                }
            }
            else if (IsBetterInset(mid, inset, east, north))
            {
                mid = inset;
            }
        }

        if (_insetAppliedValid && ReferenceEquals(mid, _appliedMidInset) && ReferenceEquals(local, _appliedLocalInset))
        {
            return;
        }

        _insetAppliedValid = true;
        _appliedMidInset = mid;
        _appliedLocalInset = local;
        ApplyInset("mid", mid);
        ApplyInset("local", local);
    }

    /// <summary>
    /// Prefer the finest layer covering the focus. At equal extent (the 400 km regional
    /// and 400 km mountain layers) prefer the one whose centre is nearest, so a resident
    /// mountain patch wins over the regional background inside its coverage.
    /// </summary>
    private static bool IsBetterInset(
        Inset? current, Inset candidate, double east, double north)
    {
        if (current is null)
        {
            return true;
        }

        double half = candidate.Layer.Map.HalfExtent;
        double currentHalf = current.Layer.Map.HalfExtent;
        if (half < currentHalf)
        {
            return true;
        }

        if (half > currentHalf)
        {
            return false;
        }

        double spacing = candidate.Layer.Map.Spacing;
        double currentSpacing = current.Layer.Map.Spacing;
        if (spacing < currentSpacing)
        {
            return true;
        }

        if (spacing > currentSpacing)
        {
            return false;
        }

        double dx = east - candidate.Layer.OffsetEast;
        double dn = north - candidate.Layer.OffsetNorth;
        double cdx = east - current.Layer.OffsetEast;
        double cdn = north - current.Layer.OffsetNorth;
        return dx * dx + dn * dn < cdx * cdx + cdn * cdn;
    }

    private void UpdateAirfieldOrtho()
    {
        if (_airfieldOrthoPack is null)
        {
            if (!_airfieldOrthoAppliedValid)
            {
                _airfieldOrthoAppliedValid = true;
                SetTerrainParameter(ParamAirfieldOrthoTex, default);
                SetTerrainParameter(ParamAirfieldOrthoEnabled, 0.0f);
            }

            return;
        }

        double ox = _renderOrigin?.East ?? 0.0;
        double oz = _renderOrigin?.North ?? 0.0;
        (Texture2D Texture, Vector4 Rect)? found = _airfieldOrthoPack.TryGetNearestOrtho(
            _focus.X, -_focus.Z, maxDistanceMeters: 8000.0, wait: !_ready, out string? activeId);
        if (_airfieldOrthoAppliedValid
            && string.Equals(_appliedAirfieldOrthoId, activeId, StringComparison.OrdinalIgnoreCase)
            && ox == _appliedAirfieldOriginEast
            && oz == _appliedAirfieldOriginNorth)
        {
            return;
        }

        _airfieldOrthoAppliedValid = true;
        _appliedAirfieldOrthoId = activeId;
        _appliedAirfieldOriginEast = ox;
        _appliedAirfieldOriginNorth = oz;
        if (found is { Texture: { } tex, Rect: var r })
        {
            SetTerrainParameter(ParamAirfieldOrthoTex, tex);
            SetTerrainParameter(
                ParamAirfieldOrthoRect,
                new Vector4((float)(r.X - ox), (float)(r.Y + oz), r.Z, r.W));
            SetTerrainParameter(ParamAirfieldOrthoEnabled, 1.0f);
        }
        else
        {
            // Clear the texture binding so both terrain materials release their native ref to an
            // evicted Texture2Drd before SlicedTexture frees the underlying GPU RID.
            SetTerrainParameter(ParamAirfieldOrthoTex, default);
            SetTerrainParameter(ParamAirfieldOrthoEnabled, 0.0f);
        }
    }

    private void ApplyDetailOrtho()
    {
        if (_patchManager is null || _patchManager.DetailOrthoTexture is null)
        {
            SetTerrainParameter("detail_enabled", 0.0f);
            return;
        }

        Vector4 rect = _patchManager.DetailOrthoRect;
        float ox = (float)(_renderOrigin?.East ?? 0.0);
        float oz = (float)(_renderOrigin?.North ?? 0.0);
        SetTerrainParameter("detail_tex", _patchManager.DetailOrthoTexture);
        SetTerrainParameter(
            "detail_rect", new Vector4(rect.X - ox, rect.Y + oz, rect.Z, rect.W));
        SetTerrainParameter("ortho_tile_coverage", _patchManager.DetailOrthoCoverage);
        SetTerrainParameter("ortho_coarse_tiles", _patchManager.DetailOrthoCoarseCoverage);
        SetTerrainParameter("detail_enabled", 1.0f);
    }

    private void ApplyInset(string prefix, Inset? inset)
    {
        if (inset is null)
        {
            SetTerrainParameter($"{prefix}_tex", default);
            SetTerrainParameter($"{prefix}_enabled", 0.0f);
            return;
        }

        TerrainLayer layer = inset.Layer;
        float half = (float)layer.Map.HalfExtent;
        float ox = (float)(_renderOrigin?.East ?? 0.0);
        float oz = (float)(_renderOrigin?.North ?? 0.0);
        float centerX = (float)layer.OffsetEast - ox;
        float centerZ = (float)(-layer.OffsetNorth) + oz;
        SetTerrainParameter($"{prefix}_tex", inset.Texture);
        SetTerrainParameter(
            $"{prefix}_rect",
            new Vector4(centerX - half, centerZ - half, half * 2.0f, half * 2.0f));
        SetTerrainParameter($"{prefix}_enabled", 1.0f);
    }

    /// <summary>
    /// Reads, decodes and uploads one photograph. In flight this runs on a worker: the upload of
    /// 4096 x 4096 pixels from the main thread was one frame of 35-45 ms (<see cref="SlicedTexture"/>).
    /// </summary>
    private static Texture2D? LoadTexture(string path)
    {
        using Image? image = DecodeImage(path);
        return image is null ? null : SlicedTexture.Create(image);
    }

    private static Image? DecodeImage(string path)
    {
        // Plain .bin buffers are used instead of imported images so the source survives
        // export (imported .jpg/.png originals are not shipped in the PCK).
        string global = ProjectSettings.GlobalizePath(path);
        byte[] bytes = !string.IsNullOrEmpty(global)
            && !global.StartsWith("res://", StringComparison.Ordinal)
            && File.Exists(global)
            ? File.ReadAllBytes(global)
            : FileAccess.GetFileAsBytes(path);
        if (bytes.Length == 0)
        {
            GD.PushError($"Terrain texture missing or unreadable: {path}");
            return null;
        }

        var image = new Image();
        Error error = path.EndsWith(".jpg.bin")
            ? image.LoadJpgFromBuffer(bytes)
            : image.LoadPngFromBuffer(bytes);
        if (error != Error.Ok)
        {
            GD.PushError($"Terrain texture decode failed ({error}): {path}");
            return null;
        }

        image.GenerateMipmaps();
        return image;
    }

}
