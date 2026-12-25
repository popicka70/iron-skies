using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using Godot;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// The mesh surfaces of an aircraft type, kept on disk after the first readback (spec 0112). A readback makes
/// the frame wait for the GPU, about 15 ms at 4K Ultra; reading the file on a worker does not. The files are
/// made on this computer from the installed models, 1-2 MB per type, and may be deleted at any time.
/// <see cref="AircraftMeshCacheBuilder"/> makes the missing ones while the player is in the menu.
/// </summary>
internal static class AircraftMeshCache
{
    /// <summary>Raise when <see cref="MeshSurfaceData"/> or the order of the surfaces changes.</summary>
    private const int Format = 1;

    private static readonly string s_folder = ProjectSettings.GlobalizePath("user://cache/aircraft-mesh");

    private static readonly bool s_enabled = Array.IndexOf(OS.GetCmdlineUserArgs(), "--no-mesh-cache") < 0;

    public static bool Enabled => s_enabled && DisplayServer.GetName() != "headless";

    /// <summary>The model files of a type whose surfaces are cached, in this order.</summary>
    public static List<string> ModelsOf(string aircraftId)
    {
        var models = new List<string>(3);
        for (int lod = 0; lod < 3; lod++)
        {
            string path = $"res://assets/aircraft/{aircraftId}/model/{aircraftId}_lod{lod}.glb";
            if (ResourceLoader.Exists(path))
            {
                models.Add(path);
            }
        }

        return models;
    }

    /// <summary>True when the type has models and no valid file. Any thread.</summary>
    public static bool IsMissing(string aircraftId, IReadOnlyList<string> models) =>
        Fingerprint(models) is { } key && !ArrayCacheFile.IsCurrent(PathFor(aircraftId), Format, key);

    /// <summary>Reads the surfaces of a type on a worker; null when they are not cached. Never fails.</summary>
    public static Task<MeshSurfaceData[]?> ReadAsync(string aircraftId, IReadOnlyList<string> models) =>
        s_enabled
            ? Task.Run(() => Fingerprint(models) is { } key
                ? ArrayCacheFile.Load(PathFor(aircraftId), Format, key, Decode)
                : null)
            : Task.FromResult<MeshSurfaceData[]?>(null);

    /// <summary>Stores the surfaces. Call it on a worker.</summary>
    public static void Write(string aircraftId, IReadOnlyList<string> models, MeshSurfaceData[] surfaces)
    {
        if (!s_enabled || Fingerprint(models) is not { } key)
        {
            return;
        }

        var writer = new ArrayCacheFile.Writer();
        writer.Add(new[] { surfaces.Length });
        foreach (MeshSurfaceData surface in surfaces)
        {
            writer.Add(surface.Vertices);
            writer.Add(surface.Normals);
            writer.Add(surface.Tangents);
            writer.Add(surface.Colors);
            writer.Add(surface.Uv);
            writer.Add(surface.Uv2);
            writer.Add(surface.Indices);
        }

        writer.Save(PathFor(aircraftId), Format, key);
    }

    private static string PathFor(string aircraftId) => Path.Combine(s_folder, aircraftId + ".mesh");

    private static MeshSurfaceData[] Decode(ref ArrayCacheFile.Reader reader)
    {
        int[] count = reader.Next<int>();
        if (count.Length != 1 || count[0] is < 0 or > 100_000)
        {
            throw new InvalidDataException();
        }

        var surfaces = new MeshSurfaceData[count[0]];
        for (int i = 0; i < surfaces.Length; i++)
        {
            surfaces[i] = new MeshSurfaceData
            {
                Vertices = reader.Next<Vector3>(),
                Normals = reader.Next<Vector3>(),
                Tangents = reader.Next<Vector4>(),
                Colors = reader.Next<Color>(),
                Uv = reader.Next<Vector2>(),
                Uv2 = reader.Next<Vector2>(),
                Indices = reader.Next<int>(),
            };
        }

        return surfaces;
    }

    /// <summary>
    /// Hash of the imported models, which is what the game loads: a new model or other import settings make
    /// a new cache file. Null when an imported file cannot be found.
    /// </summary>
    private static byte[]? Fingerprint(IReadOnlyList<string> models)
    {
        if (models.Count == 0)
        {
            return null;
        }

        var text = new StringBuilder();
        foreach (string model in models)
        {
            using var import = new ConfigFile();
            if (import.Load(model + ".import") != Error.Ok
                || import.GetValue("remap", "path", "").AsString() is not { Length: > 0 } imported
                || Godot.FileAccess.GetSha256(imported) is not { Length: > 0 } hash)
            {
                return null;
            }

            text.Append(model).Append(' ').Append(hash).Append('\n');
        }

        return SHA256.HashData(Encoding.UTF8.GetBytes(text.ToString()));
    }
}
