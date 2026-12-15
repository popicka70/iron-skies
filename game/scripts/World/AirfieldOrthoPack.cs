using System;
using System.Collections.Generic;
using System.IO;
using Godot;
using IronSkies.FlightModel.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.World;

/// <summary>
/// Lazy loader and cache for optional 2-4 m/px open-portal airfield ortho packs
/// (Spec 0047 C2-W2). Returns <c>null</c> from <see cref="TryLoadDefault"/> when no pack
/// manifest is installed so default installations pay zero disk/GPU overhead.
/// </summary>
internal sealed class AirfieldOrthoPack
{
    private const string ResDirectory = "res://assets/terrain/airfield-ortho-1944";
    private const string UserDirectory = "user://terrain/airfield-ortho-1944";

    private readonly string _directory;
    private readonly AirfieldOrthoPackCatalog _catalog;
    private readonly Dictionary<string, (Texture2D Texture, Vector4 Rect)> _textures =
        new(StringComparer.OrdinalIgnoreCase);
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
        if (string.IsNullOrWhiteSpace(airfieldId))
        {
            return null;
        }

        if (!_catalog.TryGet(airfieldId, out AirfieldOrthoEntry entry))
        {
            return null;
        }

        if (Math.Abs(specCenterEast - entry.CenterEast) > entry.ExtentMeters * 0.5
            || Math.Abs(specCenterNorth - entry.CenterNorth) > entry.ExtentMeters * 0.5)
        {
            return null;
        }

        if (_textures.TryGetValue(entry.Id, out (Texture2D Texture, Vector4 Rect) cached))
        {
            return cached;
        }

        string filePath = $"{_directory}/{entry.FileName}";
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
        Error error = entry.FileName.EndsWith(".png.bin", StringComparison.OrdinalIgnoreCase)
            || entry.FileName.EndsWith(".png", StringComparison.OrdinalIgnoreCase)
            ? image.LoadPngFromBuffer(bytes)
            : image.LoadJpgFromBuffer(bytes);
        if (error != Error.Ok)
        {
            GD.PushWarning($"AirfieldOrthoPack: failed to decode '{filePath}' ({error}).");
            return null;
        }

        image.GenerateMipmaps();
        ImageTexture texture = ImageTexture.CreateFromImage(image);
        (float minX, float minZ, float w, float h) = AirfieldOrthoPackCatalog.ComputeRect(in entry);
        var result = (Texture: (Texture2D)texture, Rect: new Vector4(minX, minZ, w, h));
        _textures[entry.Id] = result;
        return result;
    }

    public (Texture2D Texture, Vector4 Rect)? TryGetNearestOrtho(
        double focusEast, double focusNorth, double maxDistanceMeters, out string? activeId)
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
        activeId = entry.Id;
        return TryGetOrtho(entry.Id, entry.CenterEast, entry.CenterNorth);
    }

    public void Evict(string airfieldId)
    {
        if (_textures.Remove(airfieldId, out (Texture2D Texture, Vector4 Rect) cached))
        {
            cached.Texture.Dispose();
        }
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
