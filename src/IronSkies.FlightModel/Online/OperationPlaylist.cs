using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Text.Json;

namespace IronSkies.FlightModel.Online;

/// <summary>
/// Ordered Theatre Operation rotation playlist (ADR-0063 Phase 4 / Spec 0130).
/// Parses playlist JSON (<c>version</c>, <c>id</c>, <c>title</c>, <c>loop</c>, <c>operations</c>),
/// validates non-empty unique slug IDs, and tracks the active operation cursor with wrap-around
/// and direct selection for operator rotation commands.
/// </summary>
public sealed class OperationPlaylist
{
    public const int CurrentSchemaVersion = 1;
    public const int MaxPlaylistOperations = 64;
    public const int MaxPlaylistEntries = MaxPlaylistOperations;
    public const int MaxSlugLength = 64;
    public const int MaxTitleUtf8Bytes = 128;
    public const int MaxPlaylistFileBytes = 65_536;

    private static readonly UTF8Encoding StrictUtf8 = new(encoderShouldEmitUTF8Identifier: false, throwOnInvalidBytes: true);

    private readonly string[] _operations;
    private int _currentIndex;

    public OperationPlaylist(int version, string id, bool loop, string[] operations, string title = "")
    {
        if (version != CurrentSchemaVersion)
            throw new ArgumentOutOfRangeException(nameof(version), $"Unsupported playlist version {version} (expected {CurrentSchemaVersion}).");

        string cleanId = (id ?? string.Empty).Trim();
        if (!IsValidSlug(cleanId))
            throw new ArgumentException($"Invalid playlist id '{id}'.", nameof(id));

        string cleanTitle = ValidateOptionalTitle(title, nameof(title));
        string[] validatedOps = ValidateOperationIds(operations, throwJson: false);

        Version = version;
        Id = cleanId;
        Title = cleanTitle;
        Loop = loop;
        _operations = validatedOps;
        _currentIndex = 0;
    }

    public int Version { get; }
    public string Id { get; }
    public string Title { get; }
    public bool Loop { get; }

    /// <summary>Ordered operation slug IDs (kept compatible with <see cref="OperationCatalog.ResolvePlaylist"/>).</summary>
    public string[] Operations => _operations;

    /// <summary>Read-only view of ordered operation slug IDs in this playlist.</summary>
    public IReadOnlyList<string> OperationIds => _operations;

    /// <summary>Number of operations in this playlist (<c>1..64</c>).</summary>
    public int Count => _operations.Length;

    /// <summary>Zero-based index of the currently active operation.</summary>
    public int CurrentIndex => _currentIndex;

    /// <summary>True when <see cref="AdvanceNext"/> will move to another index or wrap around.</summary>
    public bool HasNext => Loop || _currentIndex + 1 < _operations.Length;

    /// <summary>Returns true for playlist manifest filenames (<c>*-playlist.json</c> / <c>playlist.json</c>).</summary>
    public static bool IsPlaylistFileName(string? pathOrFileName)
    {
        if (string.IsNullOrWhiteSpace(pathOrFileName)) return false;
        string name = Path.GetFileName(pathOrFileName.Trim());
        return name.EndsWith("-playlist.json", StringComparison.OrdinalIgnoreCase)
            || string.Equals(name, "playlist.json", StringComparison.OrdinalIgnoreCase);
    }

    /// <summary>Validates an operation or playlist slug (<c>1..64</c> ASCII <c>[A-Za-z0-9_-]</c>).</summary>
    public static bool IsValidSlug(string? value)
    {
        if (string.IsNullOrWhiteSpace(value)) return false;
        string trimmed = value.Trim();
        if (trimmed.Length == 0 || trimmed.Length > MaxSlugLength) return false;
        for (int i = 0; i < trimmed.Length; i++)
        {
            char c = trimmed[i];
            if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '-' || c == '_'))
                return false;
        }

        return true;
    }

    /// <summary>Returns the currently selected operation slug ID.</summary>
    public string GetCurrentOperationId() => _operations[_currentIndex];

    /// <summary>
    /// Advances the active cursor to the next operation in the playlist, wrapping cleanly to index 0
    /// when <see cref="Loop"/> is true or clamping at the last operation when false.
    /// </summary>
    public string AdvanceNext()
    {
        int next = _currentIndex + 1;
        if (next >= _operations.Length) next = Loop ? 0 : _operations.Length - 1;
        _currentIndex = next;
        return _operations[_currentIndex];
    }

    /// <summary>Finds the zero-based index of <paramref name="operationId"/> (case-insensitive), or <c>-1</c>.</summary>
    public int FindOperationIndex(string? operationId)
    {
        if (string.IsNullOrWhiteSpace(operationId)) return -1;
        string trimmed = operationId.Trim();
        for (int i = 0; i < _operations.Length; i++)
            if (string.Equals(_operations[i], trimmed, StringComparison.OrdinalIgnoreCase)) return i;
        return -1;
    }

    /// <summary>Selects <paramref name="operationId"/> as current and returns true if present in the playlist.</summary>
    public bool TrySelectOperation(string? operationId) => TrySelectOperation(operationId, out _);

    /// <summary>
    /// Selects <paramref name="operationId"/> as current, outputting its zero-based index, or returns false if unknown.
    /// </summary>
    public bool TrySelectOperation(string? operationId, out int selectedIndex)
    {
        selectedIndex = FindOperationIndex(operationId);
        if (selectedIndex < 0) return false;
        _currentIndex = selectedIndex;
        return true;
    }

    /// <summary>Selects the operation at <paramref name="index"/> when within bounds.</summary>
    public bool TrySelectIndex(int index)
    {
        if (index < 0 || index >= _operations.Length) return false;
        _currentIndex = index;
        return true;
    }

    /// <summary>Creates a single-operation fallback playlist for servers started with <c>--operation &lt;id&gt;</c>.</summary>
    public static OperationPlaylist CreateSingleOperationFallback(string operationId, bool loop = true)
    {
        if (string.IsNullOrWhiteSpace(operationId))
            throw new ArgumentException("Operation id must not be empty.", nameof(operationId));
        string trimmed = operationId.Trim();
        if (!IsValidSlug(trimmed))
            throw new ArgumentException($"Invalid operation slug '{operationId}'.", nameof(operationId));
        return new OperationPlaylist(CurrentSchemaVersion, "single-operation", loop, new[] { trimmed }, trimmed);
    }

    /// <summary>Builds a playlist directly from an ordered list of unique operation slug IDs.</summary>
    public static OperationPlaylist FromIds(
        IEnumerable<string> operationIds, bool loop = true, string id = "inline", string title = "")
    {
        ArgumentNullException.ThrowIfNull(operationIds);
        var list = new List<string>();
        foreach (string raw in operationIds)
        {
            string trimmed = (raw ?? string.Empty).Trim();
            if (trimmed.Length == 0) continue;
            if (list.Count >= MaxPlaylistOperations)
                throw new ArgumentException($"Playlist exceeds {MaxPlaylistOperations} operations.", nameof(operationIds));
            list.Add(trimmed);
        }

        if (list.Count == 0)
            throw new ArgumentException("Playlist must contain at least one operation id.", nameof(operationIds));

        string cleanId = string.IsNullOrWhiteSpace(id) ? "inline" : id.Trim();
        return new OperationPlaylist(CurrentSchemaVersion, cleanId, loop, list.ToArray(), title);
    }

    public static bool TryLoadFromFile(string? path, out OperationPlaylist? playlist, out string error)
    {
        playlist = null;
        if (string.IsNullOrWhiteSpace(path))
        {
            error = "Playlist file path is empty.";
            return false;
        }

        string trimmed = path.Trim();
        if (!File.Exists(trimmed))
        {
            error = $"Playlist file not found: '{trimmed}'.";
            return false;
        }

        try
        {
            var info = new FileInfo(trimmed);
            if (info.Length > MaxPlaylistFileBytes)
            {
                error = $"Playlist file exceeds {MaxPlaylistFileBytes} bytes.";
                return false;
            }

            string json = File.ReadAllText(trimmed, StrictUtf8);
            return TryParseJson(json, out playlist, out error);
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or DecoderFallbackException)
        {
            error = ex.Message;
            return false;
        }
    }

    public static OperationPlaylist LoadFromFile(string path)
    {
        if (!TryLoadFromFile(path, out OperationPlaylist? playlist, out string error) || playlist is null)
            throw new InvalidDataException($"Failed to load playlist '{path}': {error}");
        return playlist;
    }

    public static bool TryParse(string json, out OperationPlaylist? playlist, out string error) =>
        TryParseJson(json, out playlist, out error);

    public static bool TryParseJson(string json, out OperationPlaylist? playlist, out string error)
    {
        try
        {
            playlist = ParseJson(json);
            error = string.Empty;
            return true;
        }
        catch (Exception ex) when (ex is JsonException or ArgumentException)
        {
            playlist = null;
            error = ex.Message;
            return false;
        }
    }

    public static OperationPlaylist Parse(string json) => ParseJson(json);

    public static OperationPlaylist ParseJson(string json)
    {
        if (string.IsNullOrWhiteSpace(json)) throw new JsonException("Playlist JSON is empty.");
        using JsonDocument doc = JsonDocument.Parse(json);
        JsonElement root = doc.RootElement;

        if (root.ValueKind == JsonValueKind.Array)
            return new OperationPlaylist(CurrentSchemaVersion, "default", loop: true, ReadIds(root));
        if (root.ValueKind != JsonValueKind.Object)
            throw new JsonException("Playlist JSON must be an object or array.");

        int version = CurrentSchemaVersion;
        if (root.TryGetProperty("version", out JsonElement vEl) && vEl.ValueKind != JsonValueKind.Null)
        {
            if (vEl.ValueKind != JsonValueKind.Number || !vEl.TryGetInt32(out version))
                throw new JsonException("Playlist 'version' must be an integer.");
        }

        if (version != CurrentSchemaVersion)
            throw new JsonException($"Unsupported playlist version {version} (expected {CurrentSchemaVersion}).");

        string id = "default";
        if (root.TryGetProperty("id", out JsonElement idEl) && idEl.ValueKind != JsonValueKind.Null)
        {
            if (idEl.ValueKind != JsonValueKind.String)
                throw new JsonException("Playlist 'id' must be a string.");
            id = (idEl.GetString() ?? string.Empty).Trim();
            if (!IsValidSlug(id))
                throw new JsonException($"Playlist 'id' value '{id}' is not a valid slug.");
        }

        string title = string.Empty;
        if (root.TryGetProperty("title", out JsonElement titleEl) && titleEl.ValueKind != JsonValueKind.Null)
        {
            if (titleEl.ValueKind != JsonValueKind.String)
                throw new JsonException("Playlist 'title' must be a string.");
            title = ValidateOptionalTitle(titleEl.GetString() ?? string.Empty, "title", throwJson: true);
        }

        bool loop = true;
        if (root.TryGetProperty("loop", out JsonElement lEl) && lEl.ValueKind != JsonValueKind.Null)
        {
            if (lEl.ValueKind is not (JsonValueKind.True or JsonValueKind.False))
                throw new JsonException("Playlist 'loop' must be a boolean.");
            loop = lEl.GetBoolean();
        }

        if (!root.TryGetProperty("operations", out JsonElement opsEl) || opsEl.ValueKind != JsonValueKind.Array)
            throw new JsonException("Playlist missing 'operations' array.");

        string[] ops = ReadIds(opsEl);
        return new OperationPlaylist(version, id, loop, ops, title);
    }

    private static string[] ReadIds(JsonElement arr)
    {
        int len = arr.GetArrayLength();
        if (len == 0) throw new JsonException("Playlist 'operations' array must not be empty.");
        if (len > MaxPlaylistOperations)
            throw new JsonException($"Playlist exceeds {MaxPlaylistOperations} operations.");

        var raw = new string[len];
        int i = 0;
        foreach (JsonElement el in arr.EnumerateArray())
        {
            if (el.ValueKind != JsonValueKind.String)
                throw new JsonException($"Playlist entry [{i}] must be a string.");
            raw[i++] = el.GetString() ?? string.Empty;
        }

        return ValidateOperationIds(raw, throwJson: true);
    }

    private static string[] ValidateOperationIds(string[]? operations, bool throwJson)
    {
        if (operations is null || operations.Length == 0)
            throw CreateValidationException("Playlist must contain at least one operation id.", throwJson);
        if (operations.Length > MaxPlaylistOperations)
            throw CreateValidationException($"Playlist exceeds {MaxPlaylistOperations} operations.", throwJson);

        var result = new string[operations.Length];
        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        for (int i = 0; i < operations.Length; i++)
        {
            string trimmed = (operations[i] ?? string.Empty).Trim();
            if (!IsValidSlug(trimmed))
                throw CreateValidationException($"Playlist entry [{i}] '{operations[i]}' is not a valid operation slug.", throwJson);
            if (!seen.Add(trimmed))
                throw CreateValidationException($"Playlist contains duplicate operation id '{trimmed}'.", throwJson);
            result[i] = trimmed;
        }

        return result;
    }

    private static string ValidateOptionalTitle(string? raw, string paramName, bool throwJson = false)
    {
        if (string.IsNullOrEmpty(raw)) return string.Empty;
        string trimmed = raw.Trim();
        if (StrictUtf8.GetByteCount(trimmed) > MaxTitleUtf8Bytes)
            throw CreateValidationException($"Playlist '{paramName}' exceeds {MaxTitleUtf8Bytes} UTF-8 bytes.", throwJson);
        for (int i = 0; i < trimmed.Length; i++)
            if (char.IsControl(trimmed[i]))
                throw CreateValidationException($"Playlist '{paramName}' contains control characters.", throwJson);
        return trimmed;
    }

    private static Exception CreateValidationException(string message, bool throwJson) =>
        throwJson ? new JsonException(message) : new ArgumentException(message);
}
