using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>
/// Severity levels for bounded ring-buffer diagnostic events.
/// </summary>
public enum DiagnosticSeverity
{
    Info = 0,
    Warning = 1,
    Error = 2,
    Critical = 3,
}

/// <summary>
/// Fixed-layout diagnostic event stored inside <see cref="DiagnosticEventRing"/> without heap allocations.
/// </summary>
public readonly record struct DiagnosticEvent(
    long Sequence,
    double SimTimeSeconds,
    DiagnosticSeverity Severity,
    string Category,
    string Code,
    double ValueA,
    double ValueB);

/// <summary>
/// Bounded ring buffer for recording simulation and runtime diagnostic events with zero managed
/// allocations on the recording path.
/// </summary>
public sealed class DiagnosticEventRing
{
    private readonly DiagnosticEvent[] _buffer;
    private int _head;
    private int _count;
    private long _sequence;

    public DiagnosticEventRing(int capacity = 128)
    {
        if (capacity <= 0)
        {
            throw new ArgumentOutOfRangeException(nameof(capacity), "Capacity must be positive.");
        }

        _buffer = new DiagnosticEvent[capacity];
    }

    public int Capacity => _buffer.Length;
    public int Count => _count;
    public long TotalRecorded => _sequence;

    /// <summary>
    /// Appends a diagnostic event into the pre-allocated ring buffer without allocating memory.
    /// </summary>
    public void Record(
        double simTimeSeconds,
        DiagnosticSeverity severity,
        string category,
        string code,
        double valueA = 0.0,
        double valueB = 0.0)
    {
        long nextSeq = _sequence + 1;
        _sequence = nextSeq;
        _buffer[_head] = new DiagnosticEvent(
            nextSeq,
            simTimeSeconds,
            severity,
            category ?? "",
            code ?? "",
            valueA,
            valueB);
        int nextHead = _head + 1;
        _head = nextHead >= _buffer.Length ? 0 : nextHead;
        if (_count < _buffer.Length)
        {
            _count++;
        }
    }

    public void Clear()
    {
        Array.Clear(_buffer, 0, _buffer.Length);
        _head = 0;
        _count = 0;
        _sequence = 0;
    }

    /// <summary>
    /// Copies events in chronological order (oldest to newest) into <paramref name="destination"/>
    /// without allocating.
    /// </summary>
    public int CopyOrdered(Span<DiagnosticEvent> destination)
    {
        int toCopy = _count < destination.Length ? _count : destination.Length;
        int start = _count == _buffer.Length ? _head : 0;
        int offset = _count - toCopy;
        for (int i = 0; i < toCopy; i++)
        {
            int idx = (start + offset + i) % _buffer.Length;
            destination[i] = _buffer[idx];
        }

        return toCopy;
    }

    /// <summary>
    /// Returns a chronological snapshot of the buffered events (oldest to newest).
    /// </summary>
    public DiagnosticEvent[] SnapshotOrdered()
    {
        if (_count == 0)
        {
            return Array.Empty<DiagnosticEvent>();
        }

        var result = new DiagnosticEvent[_count];
        CopyOrdered(result);
        return result;
    }
}

/// <summary>
/// Overall runtime health classification produced by <see cref="StabilityHealthReport"/>.
/// </summary>
public enum HealthStatus
{
    Healthy = 0,
    Degraded = 1,
    Unhealthy = 2,
}

/// <summary>
/// Point-in-time counters evaluated by <see cref="StabilityHealthReport.Evaluate"/>.
/// </summary>
public readonly record struct StabilityHealthSample(
    long SimStepCount,
    double SimTimeSeconds,
    double LastFrameMs,
    double MaxFrameMs,
    double MeanFrameMs,
    long ManagedHeapBytes,
    int Gen0Collections,
    int Gen1Collections,
    int Gen2Collections,
    int NonFiniteStateCount,
    int DroppedFrameCount);

/// <summary>
/// Structured stability health report checking non-finite invariants, frame-time budgets,
/// and managed heap/GC counters.
/// </summary>
public sealed record StabilityHealthReport(
    HealthStatus Status,
    bool HasNonFiniteValues,
    bool FrameTimeWithinBudget,
    bool HeapWithinBudget,
    long SimStepCount,
    double SimTimeSeconds,
    double LastFrameMs,
    double MaxFrameMs,
    double MeanFrameMs,
    long ManagedHeapBytes,
    int Gen0Collections,
    int Gen1Collections,
    int Gen2Collections,
    int NonFiniteStateCount,
    int DroppedFrameCount,
    IReadOnlyList<string> Warnings)
{
    public const double DefaultFrameBudgetMs = 33.33;
    public const long DefaultMaxHeapBytes = 1024L * 1024L * 1024L;

    /// <summary>
    /// Verifies that 3D position, velocity, and orientation quaternion are all finite and that
    /// the quaternion norm is valid and non-zero. Allocates zero heap memory.
    /// </summary>
    public static bool CheckSimStateInvariants(
        double posX, double posY, double posZ,
        double velX, double velY, double velZ,
        double quatW, double quatX, double quatY, double quatZ)
    {
        if (!double.IsFinite(posX) || !double.IsFinite(posY) || !double.IsFinite(posZ)
            || !double.IsFinite(velX) || !double.IsFinite(velY) || !double.IsFinite(velZ)
            || !double.IsFinite(quatW) || !double.IsFinite(quatX) || !double.IsFinite(quatY)
            || !double.IsFinite(quatZ))
        {
            return false;
        }

        double normSq = quatW * quatW + quatX * quatX + quatY * quatY + quatZ * quatZ;
        if (!double.IsFinite(normSq) || normSq <= 1e-12)
        {
            return false;
        }

        double norm = DeterministicMath.Sqrt(normSq);
        return double.IsFinite(norm) && DeterministicMath.Abs(norm - 1.0) <= 1e-2;
    }

    public static StabilityHealthReport Evaluate(
        StabilityHealthSample sample,
        double frameBudgetMs = DefaultFrameBudgetMs,
        long maxHeapBytes = DefaultMaxHeapBytes)
    {
        var warnings = new List<string>();
        double effectiveBudgetMs = double.IsFinite(frameBudgetMs) && frameBudgetMs > 0.0
            ? frameBudgetMs
            : DefaultFrameBudgetMs;
        long effectiveMaxHeap = maxHeapBytes > 0 ? maxHeapBytes : DefaultMaxHeapBytes;

        bool metricsFinite = double.IsFinite(sample.SimTimeSeconds)
            && double.IsFinite(sample.LastFrameMs)
            && double.IsFinite(sample.MaxFrameMs)
            && double.IsFinite(sample.MeanFrameMs)
            && sample.SimTimeSeconds >= 0.0
            && sample.LastFrameMs >= 0.0
            && sample.MaxFrameMs >= 0.0
            && sample.MeanFrameMs >= 0.0;

        bool hasNonFinite = !metricsFinite || sample.NonFiniteStateCount > 0;
        if (hasNonFinite)
        {
            warnings.Add(sample.NonFiniteStateCount > 0
                ? "non_finite_sim_state"
                : "non_finite_or_negative_metric");
        }

        bool frameWithinBudget = metricsFinite
            && sample.MeanFrameMs <= effectiveBudgetMs
            && sample.MaxFrameMs <= effectiveBudgetMs * 3.0
            && sample.DroppedFrameCount <= 0;
        if (metricsFinite && !frameWithinBudget)
        {
            warnings.Add("frame_time_budget_exceeded");
        }

        bool heapWithinBudget = sample.ManagedHeapBytes >= 0
            && sample.ManagedHeapBytes <= effectiveMaxHeap
            && sample.Gen0Collections >= 0
            && sample.Gen1Collections >= 0
            && sample.Gen2Collections >= 0;
        if (!heapWithinBudget)
        {
            warnings.Add("heap_or_gc_budget_exceeded");
        }

        HealthStatus status = hasNonFinite
            ? HealthStatus.Unhealthy
            : (!frameWithinBudget || !heapWithinBudget)
                ? HealthStatus.Degraded
                : HealthStatus.Healthy;

        return new StabilityHealthReport(
            Status: status,
            HasNonFiniteValues: hasNonFinite,
            FrameTimeWithinBudget: frameWithinBudget,
            HeapWithinBudget: heapWithinBudget,
            SimStepCount: sample.SimStepCount < 0 ? 0 : sample.SimStepCount,
            SimTimeSeconds: double.IsFinite(sample.SimTimeSeconds) ? sample.SimTimeSeconds : 0.0,
            LastFrameMs: double.IsFinite(sample.LastFrameMs) ? sample.LastFrameMs : 0.0,
            MaxFrameMs: double.IsFinite(sample.MaxFrameMs) ? sample.MaxFrameMs : 0.0,
            MeanFrameMs: double.IsFinite(sample.MeanFrameMs) ? sample.MeanFrameMs : 0.0,
            ManagedHeapBytes: sample.ManagedHeapBytes < 0 ? 0 : sample.ManagedHeapBytes,
            Gen0Collections: sample.Gen0Collections < 0 ? 0 : sample.Gen0Collections,
            Gen1Collections: sample.Gen1Collections < 0 ? 0 : sample.Gen1Collections,
            Gen2Collections: sample.Gen2Collections < 0 ? 0 : sample.Gen2Collections,
            NonFiniteStateCount: sample.NonFiniteStateCount < 0 ? 0 : sample.NonFiniteStateCount,
            DroppedFrameCount: sample.DroppedFrameCount < 0 ? 0 : sample.DroppedFrameCount,
            Warnings: warnings);
    }
}

/// <summary>
/// Privacy-scrubbed structured crash and diagnostic bundle with deterministic JSON serialization.
/// </summary>
public sealed record CrashReportBundle(
    int SchemaVersion,
    string AppVersion,
    string Platform,
    string RuntimeDescription,
    string Theatre,
    string Aircraft,
    string Mode,
    string TimestampUtc,
    string Reason,
    string ExceptionType,
    string ExceptionMessage,
    string StackTrace,
    StabilityHealthReport Health,
    IReadOnlyList<DiagnosticEvent> Events)
{
    public const int CurrentSchemaVersion = 1;

    private static readonly Regex UnixHomeRegex = new(
        @"(?<![A-Za-z0-9_])(/home/|/Users/)([^/\s""'<>:;]+)",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex WindowsUsersRegex = new(
        @"([A-Za-z]:)(\\{1,2}|/)Users\2([^\\/\s""'<>:;]+)",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex AuthHeaderRegex = new(
        @"(?i)\b(authorization\s*[:=]\s*)(?:bearer\s+|basic\s+)?([^\s,;""'}]+)",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex BearerBasicRegex = new(
        @"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9\-._~+/]+=*",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex SecretKeyValueRegex = new(
        @"(?i)\b(token|access_token|auth_token|api_key|apikey|secret|password|passwd|registry_token)\s*([:=])\s*(?:""[^""]*""|'[^']*'|[^\s,;""'&}]+)",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex EmailRegex = new(
        @"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex Ipv6Regex = new(
        @"(?<![A-Za-z0-9:])(?:"
        + @"(?:[0-9A-Fa-f]{1,4}:){7}[0-9A-Fa-f]{1,4}"
        + @"|(?:[0-9A-Fa-f]{1,4}:){1,7}:"
        + @"|(?:[0-9A-Fa-f]{1,4}:){1,6}:[0-9A-Fa-f]{1,4}"
        + @"|(?:[0-9A-Fa-f]{1,4}:){1,5}(?::[0-9A-Fa-f]{1,4}){1,2}"
        + @"|(?:[0-9A-Fa-f]{1,4}:){1,4}(?::[0-9A-Fa-f]{1,4}){1,3}"
        + @"|(?:[0-9A-Fa-f]{1,4}:){1,3}(?::[0-9A-Fa-f]{1,4}){1,4}"
        + @"|(?:[0-9A-Fa-f]{1,4}:){1,2}(?::[0-9A-Fa-f]{1,4}){1,5}"
        + @"|[0-9A-Fa-f]{1,4}:(?:(?::[0-9A-Fa-f]{1,4}){1,6})"
        + @"|:(?:(?::[0-9A-Fa-f]{1,4}){1,7}|:)"
        + @"|::[Ff]{4}(?::0{1,4})?:(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)"
        + @")(?:%[A-Za-z0-9_.\-]+)?(?![A-Za-z0-9:])",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    private static readonly Regex Ipv4Regex = new(
        @"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b",
        RegexOptions.Compiled | RegexOptions.CultureInvariant);

    /// <summary>
    /// Strips personal data and sensitive tokens from text before writing diagnostic reports:
    /// user home paths (<c>/home/&lt;user&gt;/</c>, <c>/Users/&lt;user&gt;/</c>, <c>C:\Users\&lt;user&gt;\</c>),
    /// e-mail addresses, IPv4/IPv6 addresses, and bearer/auth tokens.
    /// </summary>
    public static string ScrubSensitiveText(string? input)
    {
        if (string.IsNullOrEmpty(input))
        {
            return "";
        }

        string text = UnixHomeRegex.Replace(input, "$1<redacted>");
        text = WindowsUsersRegex.Replace(text, "$1$2Users$2<redacted>");
        text = AuthHeaderRegex.Replace(text, "$1<redacted>");
        text = BearerBasicRegex.Replace(text, "$1 <redacted>");
        text = SecretKeyValueRegex.Replace(text, "$1$2<redacted>");
        text = EmailRegex.Replace(text, "<redacted-email>");
        text = Ipv6Regex.Replace(text, "<redacted-ip>");
        text = Ipv4Regex.Replace(text, "<redacted-ip>");
        return text;
    }

    public static CrashReportBundle Create(
        string appVersion,
        string platform,
        string runtimeDescription,
        string theatre,
        string aircraft,
        string mode,
        string timestampUtc,
        string reason,
        StabilityHealthReport health,
        IReadOnlyList<DiagnosticEvent>? events = null,
        string? exceptionType = null,
        string? exceptionMessage = null,
        string? stackTrace = null)
    {
        ArgumentNullException.ThrowIfNull(health);

        DiagnosticEvent[] copiedEvents;
        if (events is null || events.Count == 0)
        {
            copiedEvents = Array.Empty<DiagnosticEvent>();
        }
        else
        {
            copiedEvents = new DiagnosticEvent[events.Count];
            for (int i = 0; i < events.Count; i++)
            {
                DiagnosticEvent ev = events[i];
                copiedEvents[i] = new DiagnosticEvent(
                    ev.Sequence,
                    ev.SimTimeSeconds,
                    ev.Severity,
                    ScrubSensitiveText(ev.Category),
                    ScrubSensitiveText(ev.Code),
                    ev.ValueA,
                    ev.ValueB);
            }
        }

        return new CrashReportBundle(
            SchemaVersion: CurrentSchemaVersion,
            AppVersion: ScrubSensitiveText(string.IsNullOrWhiteSpace(appVersion) ? UpdateCheckModel.CurrentAppVersion : appVersion),
            Platform: ScrubSensitiveText(platform),
            RuntimeDescription: ScrubSensitiveText(runtimeDescription),
            Theatre: ScrubSensitiveText(theatre),
            Aircraft: ScrubSensitiveText(aircraft),
            Mode: ScrubSensitiveText(mode),
            TimestampUtc: ScrubSensitiveText(timestampUtc),
            Reason: ScrubSensitiveText(reason),
            ExceptionType: ScrubSensitiveText(exceptionType),
            ExceptionMessage: ScrubSensitiveText(exceptionMessage),
            StackTrace: ScrubSensitiveText(stackTrace),
            Health: health,
            Events: copiedEvents);
    }

    /// <summary>
    /// Serializes the report deterministically to UTF-8 JSON, scrubbing all text fields and
    /// guarding non-finite doubles so serialization never throws.
    /// </summary>
    public string ToJson(bool indented = true)
    {
        using var buffer = new System.IO.MemoryStream();
        using (var writer = new Utf8JsonWriter(buffer, new JsonWriterOptions { Indented = indented }))
        {
            writer.WriteStartObject();
            writer.WriteNumber("schemaVersion", SchemaVersion);
            writer.WriteString("appVersion", ScrubSensitiveText(AppVersion));
            writer.WriteString("platform", ScrubSensitiveText(Platform));
            writer.WriteString("runtimeDescription", ScrubSensitiveText(RuntimeDescription));
            writer.WriteString("theatre", ScrubSensitiveText(Theatre));
            writer.WriteString("aircraft", ScrubSensitiveText(Aircraft));
            writer.WriteString("mode", ScrubSensitiveText(Mode));
            writer.WriteString("timestampUtc", ScrubSensitiveText(TimestampUtc));
            writer.WriteString("reason", ScrubSensitiveText(Reason));
            writer.WriteString("exceptionType", ScrubSensitiveText(ExceptionType));
            writer.WriteString("exceptionMessage", ScrubSensitiveText(ExceptionMessage));
            writer.WriteString("stackTrace", ScrubSensitiveText(StackTrace));

            writer.WritePropertyName("health");
            writer.WriteStartObject();
            writer.WriteString("status", Health.Status.ToString());
            writer.WriteBoolean("hasNonFiniteValues", Health.HasNonFiniteValues);
            writer.WriteBoolean("frameTimeWithinBudget", Health.FrameTimeWithinBudget);
            writer.WriteBoolean("heapWithinBudget", Health.HeapWithinBudget);
            writer.WriteNumber("simStepCount", Health.SimStepCount);
            WriteFiniteDouble(writer, "simTimeSeconds", Health.SimTimeSeconds);
            WriteFiniteDouble(writer, "lastFrameMs", Health.LastFrameMs);
            WriteFiniteDouble(writer, "maxFrameMs", Health.MaxFrameMs);
            WriteFiniteDouble(writer, "meanFrameMs", Health.MeanFrameMs);
            writer.WriteNumber("managedHeapBytes", Health.ManagedHeapBytes);
            writer.WriteNumber("gen0Collections", Health.Gen0Collections);
            writer.WriteNumber("gen1Collections", Health.Gen1Collections);
            writer.WriteNumber("gen2Collections", Health.Gen2Collections);
            writer.WriteNumber("nonFiniteStateCount", Health.NonFiniteStateCount);
            writer.WriteNumber("droppedFrameCount", Health.DroppedFrameCount);
            writer.WritePropertyName("warnings");
            writer.WriteStartArray();
            if (Health.Warnings is not null)
            {
                for (int i = 0; i < Health.Warnings.Count; i++)
                {
                    writer.WriteStringValue(ScrubSensitiveText(Health.Warnings[i]));
                }
            }
            writer.WriteEndArray();
            writer.WriteEndObject();

            writer.WritePropertyName("events");
            writer.WriteStartArray();
            if (Events is not null)
            {
                for (int i = 0; i < Events.Count; i++)
                {
                    DiagnosticEvent ev = Events[i];
                    writer.WriteStartObject();
                    writer.WriteNumber("sequence", ev.Sequence);
                    WriteFiniteDouble(writer, "simTimeSeconds", ev.SimTimeSeconds);
                    writer.WriteString("severity", ev.Severity.ToString());
                    writer.WriteString("category", ScrubSensitiveText(ev.Category));
                    writer.WriteString("code", ScrubSensitiveText(ev.Code));
                    WriteFiniteDouble(writer, "valueA", ev.ValueA);
                    WriteFiniteDouble(writer, "valueB", ev.ValueB);
                    writer.WriteEndObject();
                }
            }
            writer.WriteEndArray();

            writer.WriteEndObject();
        }

        return Encoding.UTF8.GetString(buffer.GetBuffer(), 0, (int)buffer.Length);
    }

    public string ToSummaryText()
    {
        var sb = new StringBuilder();
        sb.AppendLine("Iron Skies Diagnostic Summary");
        sb.AppendLine(string.Create(CultureInfo.InvariantCulture, $"Version:  {ScrubSensitiveText(AppVersion)}"));
        sb.AppendLine(string.Create(CultureInfo.InvariantCulture, $"Platform: {ScrubSensitiveText(Platform)} ({ScrubSensitiveText(RuntimeDescription)})"));
        sb.AppendLine(string.Create(CultureInfo.InvariantCulture, $"Mode:     {ScrubSensitiveText(Mode)} | Theatre: {ScrubSensitiveText(Theatre)} | Aircraft: {ScrubSensitiveText(Aircraft)}"));
        sb.AppendLine(string.Create(CultureInfo.InvariantCulture, $"UTC:      {ScrubSensitiveText(TimestampUtc)} | Reason: {ScrubSensitiveText(Reason)}"));
        sb.AppendLine(string.Create(CultureInfo.InvariantCulture,
            $"Health:   {Health.Status} | Steps={Health.SimStepCount} | MeanFrameMs={Health.MeanFrameMs:F2} | MaxFrameMs={Health.MaxFrameMs:F2} | HeapBytes={Health.ManagedHeapBytes} | NonFinite={Health.NonFiniteStateCount}"));
        if (!string.IsNullOrEmpty(ExceptionType) || !string.IsNullOrEmpty(ExceptionMessage))
        {
            sb.AppendLine(string.Create(CultureInfo.InvariantCulture,
                $"Error:    {ScrubSensitiveText(ExceptionType)}: {ScrubSensitiveText(ExceptionMessage)}"));
        }

        sb.AppendLine(string.Create(CultureInfo.InvariantCulture, $"Events:   {Events.Count}"));
        return sb.ToString();
    }

    private static void WriteFiniteDouble(Utf8JsonWriter writer, string propertyName, double value)
    {
        if (double.IsFinite(value))
        {
            writer.WriteNumber(propertyName, value);
        }
        else
        {
            writer.WriteNull(propertyName);
        }
    }
}

/// <summary>
/// Deterministic Semantic Versioning 2.0.0 parser and comparator.
/// </summary>
public readonly record struct SemanticVersion(
    int Major,
    int Minor,
    int Patch,
    string Prerelease) : IComparable<SemanticVersion>
{
    public static bool TryParse(string? raw, out SemanticVersion version)
    {
        version = default;
        if (string.IsNullOrWhiteSpace(raw))
        {
            return false;
        }

        string trimmed = raw.Trim();
        if (trimmed.StartsWith('v') || trimmed.StartsWith('V'))
        {
            trimmed = trimmed.Substring(1);
        }

        if (string.IsNullOrEmpty(trimmed))
        {
            return false;
        }

        int plusIdx = trimmed.IndexOf('+');
        if (plusIdx >= 0)
        {
            string buildMeta = trimmed.Substring(plusIdx + 1);
            if (!IsValidIdentifierList(buildMeta, allowLeadingZerosOnNumeric: true))
            {
                return false;
            }

            trimmed = trimmed.Substring(0, plusIdx);
        }

        string prerelease = "";
        int dashIdx = trimmed.IndexOf('-');
        if (dashIdx >= 0)
        {
            prerelease = trimmed.Substring(dashIdx + 1);
            if (!IsValidIdentifierList(prerelease, allowLeadingZerosOnNumeric: false))
            {
                return false;
            }

            trimmed = trimmed.Substring(0, dashIdx);
        }

        string[] coreParts = trimmed.Split('.');
        if (coreParts.Length != 3)
        {
            return false;
        }

        if (!TryParseCoreComponent(coreParts[0], out int major)
            || !TryParseCoreComponent(coreParts[1], out int minor)
            || !TryParseCoreComponent(coreParts[2], out int patch))
        {
            return false;
        }

        version = new SemanticVersion(major, minor, patch, prerelease);
        return true;
    }

    public int CompareTo(SemanticVersion other)
    {
        int cmp = Major.CompareTo(other.Major);
        if (cmp != 0) return cmp;
        cmp = Minor.CompareTo(other.Minor);
        if (cmp != 0) return cmp;
        cmp = Patch.CompareTo(other.Patch);
        if (cmp != 0) return cmp;

        bool aPre = !string.IsNullOrEmpty(Prerelease);
        bool bPre = !string.IsNullOrEmpty(other.Prerelease);
        if (!aPre && !bPre) return 0;
        if (!aPre) return 1;
        if (!bPre) return -1;

        string[] aParts = Prerelease.Split('.');
        string[] bParts = other.Prerelease.Split('.');
        int count = aParts.Length < bParts.Length ? aParts.Length : bParts.Length;
        for (int i = 0; i < count; i++)
        {
            string ap = aParts[i];
            string bp = bParts[i];
            bool aNum = TryParseUnsignedInt(ap, out long aVal);
            bool bNum = TryParseUnsignedInt(bp, out long bVal);

            if (aNum && bNum)
            {
                cmp = aVal.CompareTo(bVal);
            }
            else if (aNum != bNum)
            {
                cmp = aNum ? -1 : 1;
            }
            else
            {
                cmp = string.CompareOrdinal(ap, bp);
            }

            if (cmp != 0)
            {
                return cmp;
            }
        }

        return aParts.Length.CompareTo(bParts.Length);
    }

    public override string ToString() =>
        string.IsNullOrEmpty(Prerelease)
            ? string.Create(CultureInfo.InvariantCulture, $"{Major}.{Minor}.{Patch}")
            : string.Create(CultureInfo.InvariantCulture, $"{Major}.{Minor}.{Patch}-{Prerelease}");

    private static bool TryParseCoreComponent(string text, out int value)
    {
        value = 0;
        if (string.IsNullOrEmpty(text))
        {
            return false;
        }

        if (text.Length > 1 && text[0] == '0')
        {
            return false;
        }

        for (int i = 0; i < text.Length; i++)
        {
            if (text[i] < '0' || text[i] > '9')
            {
                return false;
            }
        }

        return int.TryParse(text, NumberStyles.None, CultureInfo.InvariantCulture, out value);
    }

    private static bool IsValidIdentifierList(string text, bool allowLeadingZerosOnNumeric)
    {
        if (string.IsNullOrEmpty(text))
        {
            return false;
        }

        string[] parts = text.Split('.');
        for (int i = 0; i < parts.Length; i++)
        {
            string part = parts[i];
            if (string.IsNullOrEmpty(part))
            {
                return false;
            }

            bool allDigits = true;
            for (int j = 0; j < part.Length; j++)
            {
                char ch = part[j];
                bool isDigit = ch >= '0' && ch <= '9';
                bool isValid = isDigit
                    || (ch >= 'a' && ch <= 'z')
                    || (ch >= 'A' && ch <= 'Z')
                    || ch == '-';
                if (!isValid)
                {
                    return false;
                }

                if (!isDigit)
                {
                    allDigits = false;
                }
            }

            if (!allowLeadingZerosOnNumeric && allDigits && part.Length > 1 && part[0] == '0')
            {
                return false;
            }
        }

        return true;
    }

    private static bool TryParseUnsignedInt(string text, out long value)
    {
        value = 0;
        if (string.IsNullOrEmpty(text))
        {
            return false;
        }

        for (int i = 0; i < text.Length; i++)
        {
            if (text[i] < '0' || text[i] > '9')
            {
                return false;
            }
        }

        return long.TryParse(text, NumberStyles.None, CultureInfo.InvariantCulture, out value);
    }
}

/// <summary>
/// Result status returned by <see cref="UpdateCheckModel.EvaluateManifest"/>.
/// </summary>
public enum UpdateCheckStatus
{
    UpToDate = 0,
    UpdateAvailable = 1,
    Invalid = 2,
}

/// <summary>
/// Parsed update-check manifest JSON payload.
/// </summary>
public sealed record UpdateManifest(
    string Version,
    string Tag,
    string NotesUrl,
    string Sha256,
    string MinSupportedVersion,
    string PublishedUtc);

/// <summary>
/// Evaluated update check outcome comparing current version against a release manifest.
/// </summary>
public sealed record UpdateCheckResult(
    UpdateCheckStatus Status,
    string CurrentVersion,
    string LatestVersion,
    string Tag,
    string NotesUrl,
    string Sha256,
    string MinSupportedVersion,
    string PublishedUtc,
    bool MeetsMinSupportedVersion,
    string ErrorMessage);

/// <summary>
/// Pure deterministic SemVer comparison and update manifest evaluation without network or engine dependencies.
/// </summary>
public static class UpdateCheckModel
{
    public const string CurrentAppVersion = "1.3.2";
    public const string UpdateCheckUserAgent = "IronSkies-UpdateCheck/1.0 (open-source flight sim; contact via repo)";

    public static int CompareVersions(SemanticVersion a, SemanticVersion b) => a.CompareTo(b);

    public static bool TryCompareVersions(string? a, string? b, out int comparison)
    {
        comparison = 0;
        if (!SemanticVersion.TryParse(a, out SemanticVersion va)
            || !SemanticVersion.TryParse(b, out SemanticVersion vb))
        {
            return false;
        }

        comparison = va.CompareTo(vb);
        return true;
    }

    public static UpdateCheckResult InvalidResult(string? currentVersion, string errorMessage) =>
        new(
            Status: UpdateCheckStatus.Invalid,
            CurrentVersion: currentVersion ?? "",
            LatestVersion: "",
            Tag: "",
            NotesUrl: "",
            Sha256: "",
            MinSupportedVersion: "",
            PublishedUtc: "",
            MeetsMinSupportedVersion: false,
            ErrorMessage: CrashReportBundle.ScrubSensitiveText(errorMessage));

    public static bool TryParseManifest(string? json, out UpdateManifest? manifest, out string error)
    {
        manifest = null;
        error = "";
        if (string.IsNullOrWhiteSpace(json))
        {
            error = "Manifest JSON is empty.";
            return false;
        }

        try
        {
            using JsonDocument doc = JsonDocument.Parse(json);
            JsonElement root = doc.RootElement;
            if (root.ValueKind != JsonValueKind.Object)
            {
                error = "Manifest root must be a JSON object.";
                return false;
            }

            if (!TryReadOptionalString(root, "version", out string rawVersion) || string.IsNullOrWhiteSpace(rawVersion))
            {
                error = "Manifest missing required 'version' string.";
                return false;
            }

            if (!SemanticVersion.TryParse(rawVersion, out SemanticVersion parsedLatest))
            {
                error = "Manifest 'version' is not a valid semantic version.";
                return false;
            }

            if (!TryReadOptionalString(root, "tag", out string tag)
                || !TryReadOptionalString(root, "notesUrl", out string notesUrl)
                || !TryReadOptionalString(root, "sha256", out string sha256)
                || !TryReadOptionalString(root, "minSupportedVersion", out string minSupportedRaw)
                || !TryReadOptionalString(root, "publishedUtc", out string publishedUtc))
            {
                error = "Manifest contains non-string metadata field.";
                return false;
            }

            if (!string.IsNullOrEmpty(notesUrl) && !IsSafeHttpUrl(notesUrl))
            {
                error = "Manifest 'notesUrl' must be an http:// or https:// URL.";
                return false;
            }

            string normalizedSha = sha256.Trim().ToLowerInvariant();
            if (!string.IsNullOrEmpty(normalizedSha) && !IsValidSha256Hex(normalizedSha))
            {
                error = "Manifest 'sha256' must be 64 hexadecimal characters.";
                return false;
            }

            string normalizedMinSupported = "";
            if (!string.IsNullOrWhiteSpace(minSupportedRaw))
            {
                if (!SemanticVersion.TryParse(minSupportedRaw, out SemanticVersion parsedMin))
                {
                    error = "Manifest 'minSupportedVersion' is not a valid semantic version.";
                    return false;
                }

                normalizedMinSupported = parsedMin.ToString();
            }

            string normalizedVersion = parsedLatest.ToString();
            string effectiveTag = string.IsNullOrWhiteSpace(tag) ? $"v{normalizedVersion}" : tag.Trim();

            manifest = new UpdateManifest(
                Version: normalizedVersion,
                Tag: effectiveTag,
                NotesUrl: notesUrl.Trim(),
                Sha256: normalizedSha,
                MinSupportedVersion: normalizedMinSupported,
                PublishedUtc: publishedUtc.Trim());
            return true;
        }
        catch (JsonException ex)
        {
            error = $"Invalid manifest JSON: {ex.Message}";
            return false;
        }
    }

    public static UpdateCheckResult EvaluateManifest(string? currentVersionRaw, string? manifestJson)
    {
        if (!SemanticVersion.TryParse(currentVersionRaw, out SemanticVersion current))
        {
            return InvalidResult(currentVersionRaw, "Current version is not a valid semantic version.");
        }

        if (!TryParseManifest(manifestJson, out UpdateManifest? manifest, out string error) || manifest is null)
        {
            return InvalidResult(current.ToString(), error);
        }

        return EvaluateManifest(current.ToString(), manifest);
    }

    public static UpdateCheckResult EvaluateManifest(string? currentVersionRaw, UpdateManifest? manifest)
    {
        if (!SemanticVersion.TryParse(currentVersionRaw, out SemanticVersion current))
        {
            return InvalidResult(currentVersionRaw, "Current version is not a valid semantic version.");
        }

        if (manifest is null || !SemanticVersion.TryParse(manifest.Version, out SemanticVersion latest))
        {
            return InvalidResult(current.ToString(), "Manifest or manifest version is invalid.");
        }

        if (!string.IsNullOrEmpty(manifest.NotesUrl) && !IsSafeHttpUrl(manifest.NotesUrl))
        {
            return InvalidResult(current.ToString(), "Manifest 'notesUrl' must be an http:// or https:// URL.");
        }

        if (!string.IsNullOrEmpty(manifest.Sha256) && !IsValidSha256Hex(manifest.Sha256))
        {
            return InvalidResult(current.ToString(), "Manifest 'sha256' must be 64 hexadecimal characters.");
        }

        bool meetsMin = true;
        string normalizedMin = "";
        if (!string.IsNullOrWhiteSpace(manifest.MinSupportedVersion))
        {
            if (!SemanticVersion.TryParse(manifest.MinSupportedVersion, out SemanticVersion minSupported))
            {
                return InvalidResult(current.ToString(), "Manifest 'minSupportedVersion' is invalid.");
            }

            normalizedMin = minSupported.ToString();
            meetsMin = current.CompareTo(minSupported) >= 0;
        }

        UpdateCheckStatus status = latest.CompareTo(current) > 0
            ? UpdateCheckStatus.UpdateAvailable
            : UpdateCheckStatus.UpToDate;

        return new UpdateCheckResult(
            Status: status,
            CurrentVersion: current.ToString(),
            LatestVersion: latest.ToString(),
            Tag: manifest.Tag,
            NotesUrl: manifest.NotesUrl,
            Sha256: manifest.Sha256.ToLowerInvariant(),
            MinSupportedVersion: normalizedMin,
            PublishedUtc: manifest.PublishedUtc,
            MeetsMinSupportedVersion: meetsMin,
            ErrorMessage: "");
    }

    private static bool TryReadOptionalString(JsonElement root, string name, out string value)
    {
        value = "";
        if (!root.TryGetProperty(name, out JsonElement prop) || prop.ValueKind == JsonValueKind.Null)
        {
            return true;
        }

        if (prop.ValueKind != JsonValueKind.String)
        {
            return false;
        }

        value = prop.GetString() ?? "";
        return true;
    }

    private static bool IsSafeHttpUrl(string raw)
    {
        if (!Uri.TryCreate(raw.Trim(), UriKind.Absolute, out Uri? uri))
        {
            return false;
        }

        return uri.Scheme == Uri.UriSchemeHttp || uri.Scheme == Uri.UriSchemeHttps;
    }

    private static bool IsValidSha256Hex(string hex)
    {
        if (hex.Length != 64)
        {
            return false;
        }

        for (int i = 0; i < hex.Length; i++)
        {
            char c = hex[i];
            bool ok = (c >= '0' && c <= '9')
                || (c >= 'a' && c <= 'f')
                || (c >= 'A' && c <= 'F');
            if (!ok)
            {
                return false;
            }
        }

        return true;
    }
}
