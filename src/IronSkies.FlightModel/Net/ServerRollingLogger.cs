using System;
using System.Buffers;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Text.Json;
using System.Threading;

namespace IronSkies.FlightModel.Net;

public enum ServerLogStream : byte
{
    Security = 0,
    Events = 1,
}

public readonly record struct LogField(string Key, string? StringValue, long? IntValue, bool IsInt)
{
    public static LogField Str(string key, string? value) => new(key, value ?? string.Empty, null, false);
    public static LogField Int(string key, long value) => new(key, null, value, true);
}

public sealed record ServerRollingLogConfig
{
    public const int DefaultMaxFileSizeMb = 10;
    public const int DefaultMaxFilesPerStream = 10;
    public const int DefaultMaxAgeDays = 30;
    public const int DefaultQueueCapacity = 4096;

    public required string LogDirectory { get; init; }
    public int MaxFileSizeMb { get; init; } = DefaultMaxFileSizeMb;
    public long? MaxFileSizeBytesOverride { get; init; }
    public int MaxFilesPerStream { get; init; } = DefaultMaxFilesPerStream;
    public int MaxAgeDays { get; init; } = DefaultMaxAgeDays;
    public int QueueCapacity { get; init; } = DefaultQueueCapacity;

    public long EffectiveMaxFileBytes =>
        MaxFileSizeBytesOverride is > 0
            ? MaxFileSizeBytesOverride.Value
            : (long)System.Math.Clamp(MaxFileSizeMb, 1, 256) * 1024L * 1024L;

    public int EffectiveMaxFilesPerStream => System.Math.Clamp(MaxFilesPerStream, 1, 100);
    public int EffectiveMaxAgeDays => System.Math.Clamp(MaxAgeDays, 1, 365);
    public int EffectiveQueueCapacity => System.Math.Clamp(QueueCapacity, 64, 65_536);
}

/// <summary>
/// Bounded asynchronous rolling JSONL logger for dedicated servers (Spec 0144).
/// Maintains separate <c>security.jsonl</c> (auto-flushed for fail2ban) and <c>events.jsonl</c>
/// streams with strict per-file size, rotated file count, and age-in-days retention so SSD usage
/// stays strictly capped and the simulation tick never blocks on disk I/O.
/// </summary>
public sealed class ServerRollingLogger : IDisposable
{
    private const int MaxFieldLength = 256;

    private sealed class StreamState : IDisposable
    {
        public readonly string Prefix;
        public readonly string ActivePath;
        public readonly bool AutoFlush;
        public FileStream? Stream;
        public long CurrentBytes;
        public int RotationSeq;

        public StreamState(string logDir, string prefix, bool autoFlush)
        {
            Prefix = prefix;
            ActivePath = Path.Combine(logDir, $"{prefix}.jsonl");
            AutoFlush = autoFlush;
        }

        public void CloseStream()
        {
            try
            {
                Stream?.Flush();
                Stream?.Dispose();
            }
            catch
            {
            }

            Stream = null;
        }

        public void Dispose() => CloseStream();
    }

    private readonly ServerRollingLogConfig _config;
    private readonly Func<DateTimeOffset> _utcNow;
    private readonly StreamState _security;
    private readonly StreamState _events;
    private readonly ConcurrentQueue<(ServerLogStream Stream, string Line)> _queue = new();
    private readonly AutoResetEvent _wake = new(false);
    private readonly ManualResetEventSlim _drained = new(true);
    private readonly object _writeLock = new();
    private readonly Thread _writerThread;
    private int _queuedCount;
    private long _droppedCount;
    private long _writtenCount;
    private long _lastPruneUnix;
    private volatile bool _stopping;
    private bool _disposed;

    public string LogDirectory { get; }
    public string SecurityLogPath => _security.ActivePath;
    public string EventsLogPath => _events.ActivePath;
    public long DroppedCount => Interlocked.Read(ref _droppedCount);
    public long WrittenCount => Interlocked.Read(ref _writtenCount);

    public ServerRollingLogger(ServerRollingLogConfig config, Func<DateTimeOffset>? utcNowProvider = null)
    {
        _config = config ?? throw new ArgumentNullException(nameof(config));
        if (string.IsNullOrWhiteSpace(config.LogDirectory))
        {
            throw new ArgumentException("LogDirectory must not be empty.", nameof(config));
        }

        _utcNow = utcNowProvider ?? (() => DateTimeOffset.UtcNow);
        LogDirectory = Path.GetFullPath(config.LogDirectory.Trim());
        Directory.CreateDirectory(LogDirectory);
        TrySetDirMode0700(LogDirectory);

        _security = new StreamState(LogDirectory, "security", autoFlush: true);
        _events = new StreamState(LogDirectory, "events", autoFlush: false);

        DateTimeOffset now = _utcNow();
        _lastPruneUnix = now.ToUnixTimeSeconds();
        lock (_writeLock)
        {
            OpenStream(_security);
            OpenStream(_events);
            PruneStreamLocked(_security, now);
            PruneStreamLocked(_events, now);
        }

        _writerThread = new Thread(WriterLoop)
        {
            IsBackground = true,
            Name = "IronSkies-RollingLog",
            Priority = ThreadPriority.BelowNormal,
        };
        _writerThread.Start();
    }

    /// <summary>
    /// Formats and enqueues a single-line JSONL record for <c>security.jsonl</c>.
    /// Note: <c>event</c> and <c>ip</c> are emitted first in canonical order so fail2ban
    /// regexes match strictly without risk of log injection.
    /// </summary>
    public bool LogSecurity(string eventName, string? normalizedIp, params LogField[] extraFields)
    {
        if (_stopping || _disposed) return false;
        string ipClean = ServerIngressGuard.NormalizeIp(normalizedIp);
        string line = FormatJsonLine(_utcNow(), eventName, ipClean, extraFields);
        return Enqueue(ServerLogStream.Security, line);
    }

    public bool LogEvent(string eventName, params LogField[] extraFields)
    {
        if (_stopping || _disposed) return false;
        string line = FormatJsonLine(_utcNow(), eventName, ipOrNull: null, extraFields);
        return Enqueue(ServerLogStream.Events, line);
    }

    public void Flush(int timeoutMs = 2000)
    {
        if (_disposed) return;
        _wake.Set();
        _drained.Wait(System.Math.Clamp(timeoutMs, 10, 30_000));
    }

    public void PruneNow()
    {
        if (_disposed) return;
        lock (_writeLock)
        {
            DateTimeOffset now = _utcNow();
            PruneStreamLocked(_security, now);
            PruneStreamLocked(_events, now);
            _lastPruneUnix = now.ToUnixTimeSeconds();
        }
    }

    public void FlushAndClose(int timeoutMs = 3000)
    {
        if (_disposed) return;
        _stopping = true;
        _wake.Set();
        try
        {
            _writerThread.Join(System.Math.Clamp(timeoutMs, 50, 30_000));
        }
        catch
        {
        }

        lock (_writeLock)
        {
            DrainAllLocked();
            _security.Dispose();
            _events.Dispose();
        }

        _disposed = true;
        _wake.Dispose();
        _drained.Dispose();
    }

    public void Dispose() => FlushAndClose();

    private bool Enqueue(ServerLogStream stream, string line)
    {
        int cap = _config.EffectiveQueueCapacity;
        int current = Interlocked.Increment(ref _queuedCount);
        if (current > cap)
        {
            Interlocked.Decrement(ref _queuedCount);
            Interlocked.Increment(ref _droppedCount);
            return false;
        }

        _drained.Reset();
        _queue.Enqueue((stream, line));
        _wake.Set();
        return true;
    }

    private void WriterLoop()
    {
        while (!_stopping)
        {
            _wake.WaitOne(1000);
            lock (_writeLock)
            {
                DrainAllLocked();
                DateTimeOffset now = _utcNow();
                long nowUnix = now.ToUnixTimeSeconds();
                if (nowUnix - _lastPruneUnix >= 3600)
                {
                    PruneStreamLocked(_security, now);
                    PruneStreamLocked(_events, now);
                    _lastPruneUnix = nowUnix;
                }
            }
        }

        lock (_writeLock)
        {
            DrainAllLocked();
        }
    }

    private void DrainAllLocked()
    {
        bool wroteEvents = false;
        while (_queue.TryDequeue(out (ServerLogStream Stream, string Line) item))
        {
            Interlocked.Decrement(ref _queuedCount);
            StreamState target = item.Stream == ServerLogStream.Security ? _security : _events;
            WriteLineLocked(target, item.Line);
            if (item.Stream == ServerLogStream.Events) wroteEvents = true;
            Interlocked.Increment(ref _writtenCount);
        }

        if (wroteEvents)
        {
            try
            {
                _events.Stream?.Flush();
            }
            catch
            {
            }
        }

        if (_queue.IsEmpty)
        {
            _drained.Set();
        }
    }

    private void WriteLineLocked(StreamState state, string line)
    {
        byte[] bytes = Encoding.UTF8.GetBytes(line + "\n");
        long maxBytes = _config.EffectiveMaxFileBytes;
        try
        {
            if (state.Stream is null)
            {
                OpenStream(state);
            }

            if (state.CurrentBytes > 0 && state.CurrentBytes + bytes.Length > maxBytes)
            {
                RotateLocked(state, _utcNow());
            }

            state.Stream!.Write(bytes, 0, bytes.Length);
            state.CurrentBytes += bytes.Length;
            if (state.AutoFlush)
            {
                state.Stream.Flush();
            }
        }
        catch
        {
            // Never crash the game server if disk fills or becomes temporarily read-only.
            state.CloseStream();
        }
    }

    private void OpenStream(StreamState state)
    {
        state.CloseStream();
        state.Stream = new FileStream(
            state.ActivePath,
            FileMode.Append,
            FileAccess.Write,
            FileShare.ReadWrite,
            bufferSize: 4096);
        state.CurrentBytes = state.Stream.Length;
        TrySetFileMode0600(state.ActivePath);
    }

    private void RotateLocked(StreamState state, DateTimeOffset now)
    {
        state.CloseStream();
        if (File.Exists(state.ActivePath))
        {
            string stamp = now.UtcDateTime.ToString("yyyyMMdd-HHmmss", CultureInfo.InvariantCulture);
            string archivePath;
            do
            {
                state.RotationSeq++;
                archivePath = Path.Combine(
                    LogDirectory,
                    $"{state.Prefix}.{stamp}-{state.RotationSeq:D3}.jsonl");
            } while (File.Exists(archivePath));

            File.Move(state.ActivePath, archivePath, overwrite: false);
            TrySetFileMode0600(archivePath);
        }

        OpenStream(state);
        PruneStreamLocked(state, now);
    }

    private void PruneStreamLocked(StreamState state, DateTimeOffset now)
    {
        int maxArchives = System.Math.Max(0, _config.EffectiveMaxFilesPerStream - 1);
        DateTime cutoffUtc = now.UtcDateTime.AddDays(-_config.EffectiveMaxAgeDays);
        string pattern = $"{state.Prefix}.*.jsonl";

        string[] files;
        try
        {
            files = Directory.GetFiles(LogDirectory, pattern, SearchOption.TopDirectoryOnly);
        }
        catch
        {
            return;
        }

        if (files.Length == 0) return;

        var archives = new List<(string Path, DateTime LastWriteUtc)>(files.Length);
        for (int i = 0; i < files.Length; i++)
        {
            string path = files[i];
            DateTime mtime;
            try
            {
                mtime = File.GetLastWriteTimeUtc(path);
            }
            catch
            {
                continue;
            }

            if (mtime < cutoffUtc)
            {
                TryDeleteFile(path);
                continue;
            }

            archives.Add((path, mtime));
        }

        if (archives.Count <= maxArchives) return;

        // Sort oldest first (by mtime, then ordinal filename tiebreaker) and delete excess.
        archives.Sort((a, b) =>
        {
            int cmp = a.LastWriteUtc.CompareTo(b.LastWriteUtc);
            return cmp != 0 ? cmp : string.CompareOrdinal(a.Path, b.Path);
        });

        int toDelete = archives.Count - maxArchives;
        for (int i = 0; i < toDelete; i++)
        {
            TryDeleteFile(archives[i].Path);
        }
    }

    public static string FormatJsonLine(
        DateTimeOffset utcNow,
        string eventName,
        string? ipOrNull,
        ReadOnlySpan<LogField> extraFields)
    {
        var buffer = new ArrayBufferWriter<byte>(256);
        using (var writer = new Utf8JsonWriter(buffer, new JsonWriterOptions { Indented = false }))
        {
            writer.WriteStartObject();
            writer.WriteString("ts", utcNow.UtcDateTime.ToString("yyyy-MM-ddTHH:mm:ss.fffZ", CultureInfo.InvariantCulture));
            writer.WriteString("event", SanitizeField(eventName, 64));
            if (ipOrNull is not null)
            {
                writer.WriteString("ip", SanitizeField(ipOrNull, 64));
            }

            for (int i = 0; i < extraFields.Length; i++)
            {
                LogField f = extraFields[i];
                if (string.IsNullOrWhiteSpace(f.Key)) continue;
                string key = SanitizeField(f.Key, 48);
                if (f.IsInt && f.IntValue.HasValue)
                {
                    writer.WriteNumber(key, f.IntValue.Value);
                }
                else
                {
                    writer.WriteString(key, SanitizeField(f.StringValue, MaxFieldLength));
                }
            }

            writer.WriteEndObject();
            writer.Flush();
        }

        return Encoding.UTF8.GetString(buffer.WrittenSpan);
    }

    private static string SanitizeField(string? value, int maxLen)
    {
        if (string.IsNullOrEmpty(value)) return string.Empty;
        var sb = new StringBuilder(System.Math.Min(value.Length, maxLen));
        for (int i = 0; i < value.Length && sb.Length < maxLen; i++)
        {
            char c = value[i];
            if (c < 0x20 || c == 0x7F) continue;
            sb.Append(c);
        }

        return sb.ToString();
    }

    private static void TryDeleteFile(string path)
    {
        try
        {
            File.Delete(path);
        }
        catch
        {
        }
    }

    private static void TrySetFileMode0600(string path)
    {
        if (!OperatingSystem.IsLinux() && !OperatingSystem.IsMacOS()) return;
        try
        {
            File.SetUnixFileMode(path, UnixFileMode.UserRead | UnixFileMode.UserWrite);
        }
        catch
        {
        }
    }

    private static void TrySetDirMode0700(string path)
    {
        if (!OperatingSystem.IsLinux() && !OperatingSystem.IsMacOS()) return;
        try
        {
            File.SetUnixFileMode(
                path,
                UnixFileMode.UserRead | UnixFileMode.UserWrite | UnixFileMode.UserExecute);
        }
        catch
        {
        }
    }
}
