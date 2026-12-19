using System;
using System.IO;
using System.Text;

namespace IronSkies.FlightModel.World;

public sealed partial class StructureObstacleField
{
    private readonly Func<string, byte[]?>? _fileReader;

    /// <summary>
    /// Joins a region directory and bundle-relative path while keeping forward slashes for
    /// virtual URIs (<c>res://</c>, <c>user://</c>) on every platform including Windows.
    /// </summary>
    internal static string CombineRegionPath(string directory, string relativePath)
    {
        if (directory.StartsWith("res://", StringComparison.OrdinalIgnoreCase)
            || directory.StartsWith("user://", StringComparison.OrdinalIgnoreCase))
        {
            string trimmedDir = directory.TrimEnd('/');
            string normalizedRel = relativePath.Replace('\\', '/').TrimStart('/');
            return $"{trimmedDir}/{normalizedRel}";
        }

        return Path.Combine(directory, relativePath);
    }

    private byte[]? ReadRegionBytes(string directory, string relativePath)
    {
        string path = CombineRegionPath(directory, relativePath);
        if (_fileReader is not null)
        {
            return _fileReader(path);
        }

        return File.Exists(path) ? File.ReadAllBytes(path) : null;
    }

    private string? ReadRegionText(string directory, string relativePath)
    {
        if (_fileReader is null)
        {
            string path = CombineRegionPath(directory, relativePath);
            return File.Exists(path) ? File.ReadAllText(path) : null;
        }

        byte[]? bytes = ReadRegionBytes(directory, relativePath);
        if (bytes is null || bytes.Length == 0)
        {
            return null;
        }

        int offset = bytes.Length >= 3
            && bytes[0] == 0xEF && bytes[1] == 0xBB && bytes[2] == 0xBF
            ? 3
            : 0;
        return Encoding.UTF8.GetString(bytes, offset, bytes.Length - offset);
    }
}
