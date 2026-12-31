using System;
using System.Collections.Generic;
using System.IO;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.World;

/// <summary>
/// Lazy loader and cache for optional 2-4 m/px open-portal airfield ortho packs
/// (Spec 0047 C2-W2). Returns <c>null</c> from <see cref="TryLoadDefault"/> when no pack
/// manifest is installed so default installations pay zero disk/GPU overhead.
/// </summary>
internal sealed class AirfieldOrthoPack : IDisposable
{
    private const string ResDirectory = "res://assets/terrain/airfield-ortho-1944";
    private const string UserDirectory = "user://terrain/airfield-ortho-1944";

    private readonly string _directory;
    private readonly AirfieldOrthoPackCatalog _catalog;
    private readonly Dictionary<string, (Texture2D Texture, Vector4 Rect)> _textures =
        new(StringComparer.OrdinalIgnoreCase);
    private readonly Dictionary<string, Task<Texture2D?>> _loading = new(StringComparer.OrdinalIgnoreCase);
    private string? _lastNearestId;

    private AirfieldOrthoPack(string directory, AirfieldOrthoPackCatalog catalog)
    {
        _directory = directory;
        _catalog = catalog;
    }

    public static AirfieldOrthoPack? TryLoadDefault()
    {
        if (DisplayServer.GetName() == "headless")
        {
            return null;
        }

        return TryOpen(UserDirectory) ?? TryOpen(ResDirectory);
    }

    private static AirfieldOrthoPack? TryOpen(string directory)
    {
        string manifestPath = $"{directory}/manifest.json";
        if (!FileAccess.FileExists(manifestPath))
        {
            return null;
        }

        string? json = ReadText(manifestPath);
        if (string.IsNullOrWhiteSpace(json))
        {
            return null;
        }

        AirfieldOrthoPackCatalog catalog = AirfieldOrthoPackCatalog.ParseJson(json);
        return catalog.Count == 0 ? null : new AirfieldOrthoPack(directory, catalog);
    }

    public (Texture2D Texture, Vector4 Rect)? TryGetOrtho(
        string airfieldId, double specCenterEast, double specCenterNorth)
    {
        if (!TryFindEntry(airfieldId, specCenterEast, specCenterNorth, out AirfieldOrthoEntry entry))
        {
            return null;
        }

        if (_textures.TryGetValue(entry.Id, out (Texture2D Texture, Vector4 Rect) cached))
        {
            return cached;
        }

        Texture2D? texture = _loading.Remove(entry.Id, out Task<Texture2D?>? load)
            ? SlicedTexture.Finish(load)
            : LoadTexture(entry.FileName);
        if (texture is null)
        {
            return null;
        }

        (float minX, float minZ, float w, float h) = AirfieldOrthoPackCatalog.ComputeRect(in entry);
        var result = (Texture: texture, Rect: new Vector4(minX, minZ, w, h));
        _textures[entry.Id] = result;
        return result;
    }

    /// <summary>
    /// Starts loading the photograph of an airfield on a worker. Returns the unfinished load, or null when
    /// <see cref="TryGetOrtho"/> can answer without waiting. In flight call this first: reading, decoding and
    /// uploading 2048 x 2048 pixels takes far longer than a frame.
    /// </summary>
    public Task? Prepare(string airfieldId, double specCenterEast, double specCenterNorth)
    {
        if (!TryFindEntry(airfieldId, specCenterEast, specCenterNorth, out AirfieldOrthoEntry entry)
            || _textures.ContainsKey(entry.Id))
        {
            return null;
        }

        if (!_loading.TryGetValue(entry.Id, out Task<Texture2D?>? load))
        {
            string fileName = entry.FileName;
            load = Task.Run(() => LoadTexture(fileName));
            _loading[entry.Id] = load;
        }

        return load.IsCompleted ? null : load;
    }

    private bool TryFindEntry(
        string airfieldId, double specCenterEast, double specCenterNorth, out AirfieldOrthoEntry entry)
    {
        entry = default;
        return !string.IsNullOrWhiteSpace(airfieldId)
            && _catalog.TryGet(airfieldId, out entry)
            && Math.Abs(specCenterEast - entry.CenterEast) <= entry.ExtentMeters * 0.5
            && Math.Abs(specCenterNorth - entry.CenterNorth) <= entry.ExtentMeters * 0.5;
    }

    private Texture2D? LoadTexture(string fileName)
    {
        string filePath = $"{_directory}/{fileName}";
        if (!FileAccess.FileExists(filePath))
        {
            return null;
        }

        byte[]? bytes = ReadBytes(filePath);
        if (bytes is null || bytes.Length == 0)
        {
            return null;
        }

        using var image = new Image();
        Error error = fileName.EndsWith(".png.bin", StringComparison.OrdinalIgnoreCase)
            || fileName.EndsWith(".png", StringComparison.OrdinalIgnoreCase)
            ? image.LoadPngFromBuffer(bytes)
            : image.LoadJpgFromBuffer(bytes);
        if (error != Error.Ok)
        {
            GD.PushWarning($"AirfieldOrthoPack: failed to decode '{filePath}' ({error}).");
            return null;
        }

        return SlicedTexture.Create(image);
    }

    /// <param name="wait">
    /// False in flight: while the photograph still loads on its worker the result is null and
    /// <paramref name="activeId"/> stays null, so the caller asks again in the next frame.
    /// </param>
    public (Texture2D Texture, Vector4 Rect)? TryGetNearestOrtho(
        double focusEast, double focusNorth, double maxDistanceMeters, bool wait, out string? activeId)
    {
        if (!_catalog.FindNearestWithin(focusEast, focusNorth, maxDistanceMeters, out AirfieldOrthoEntry entry))
        {
            if (_lastNearestId is not null)
            {
                Evict(_lastNearestId);
                _lastNearestId = null;
            }

            activeId = null;
            return null;
        }

        if (_lastNearestId is not null && !string.Equals(_lastNearestId, entry.Id, StringComparison.OrdinalIgnoreCase))
        {
            Evict(_lastNearestId);
        }

        _lastNearestId = entry.Id;
        if (!wait && Prepare(entry.Id, entry.CenterEast, entry.CenterNorth) is not null)
        {
            activeId = null;
            return null;
        }

        activeId = entry.Id;
        return TryGetOrtho(entry.Id, entry.CenterEast, entry.CenterNorth);
    }

    public void Evict(string airfieldId)
    {
        if (_loading.Remove(airfieldId, out Task<Texture2D?>? load))
        {
            load.ContinueWith(static done => done.Result?.Dispose(), TaskContinuationOptions.OnlyOnRanToCompletion);
        }

        if (_textures.Remove(airfieldId, out (Texture2D Texture, Vector4 Rect) cached))
        {
            cached.Texture.Dispose();
        }
    }

    public void Dispose()
    {
        foreach (Task<Texture2D?> load in _loading.Values)
        {
            load.ContinueWith(static done => done.Result?.Dispose(), TaskContinuationOptions.OnlyOnRanToCompletion);
        }

        _loading.Clear();
        foreach ((Texture2D Texture, Vector4 _) cached in _textures.Values)
        {
            cached.Texture.Dispose();
        }

        _textures.Clear();
        _lastNearestId = null;
    }

    private static string? ReadText(string path)
    {
        string global = ProjectSettings.GlobalizePath(path);
        if (!string.IsNullOrEmpty(global) && !global.StartsWith("res://", StringComparison.Ordinal)
            && !global.StartsWith("user://", StringComparison.Ordinal) && File.Exists(global))
        {
            return File.ReadAllText(global);
        }

        using FileAccess? file = FileAccess.Open(path, FileAccess.ModeFlags.Read);
        return file?.GetAsText();
    }

    private static byte[]? ReadBytes(string path)
    {
        string global = ProjectSettings.GlobalizePath(path);
        if (!string.IsNullOrEmpty(global) && !global.StartsWith("res://", StringComparison.Ordinal)
            && !global.StartsWith("user://", StringComparison.Ordinal) && File.Exists(global))
        {
            return File.ReadAllBytes(global);
        }

        return FileAccess.GetFileAsBytes(path);
    }
}
