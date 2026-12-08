using System;
using System.Globalization;
using System.IO;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Control;
using HttpClient = System.Net.Http.HttpClient;

namespace IronSkies.Game;

public readonly record struct DiagnosticExportResult(
    bool Ok,
    string JsonPath,
    string SummaryPath,
    string ErrorMessage,
    CrashReportBundle? Bundle);

/// <summary>
/// Runtime privacy-scrubbed diagnostic exporter, opt-in crash hook, and opt-in HTTP update
/// manifest checker. Defaults are strictly opt-in with zero background network traffic on launch.
/// </summary>
public static class CrashReporterService
{
    public const string UserCrashReportsDir = "user://crash_reports";

    private static readonly object Gate = new();
    private static readonly DiagnosticEventRing Ring = new(capacity: 128);
    private static readonly HttpClient UpdateHttp = CreateUpdateHttpClient();

    private static bool _initialized;
    private static long _simStepCount;
    private static double _simTimeSeconds;
    private static double _lastFrameMs;
    private static double _maxFrameMs;
    private static double _sumFrameMs;
    private static long _frameCount;
    private static int _nonFiniteStateCount;
    private static int _droppedFrameCount;

    private static HttpClient CreateUpdateHttpClient()
    {
        var handler = new SocketsHttpHandler
        {
            PooledConnectionLifetime = TimeSpan.FromMinutes(2),
            ConnectTimeout = TimeSpan.FromSeconds(3),
        };
        var client = new HttpClient(handler)
        {
            Timeout = TimeSpan.FromSeconds(5),
        };
        client.DefaultRequestHeaders.UserAgent.ParseAdd(UpdateCheckModel.UpdateCheckUserAgent);
        client.DefaultRequestHeaders.Accept.Add(new MediaTypeWithQualityHeaderValue("application/json"));
        return client;
    }

    public static void Initialize()
    {
        lock (Gate)
        {
            if (_initialized)
            {
                return;
            }

            _initialized = true;
            AppDomain.CurrentDomain.UnhandledException += OnUnhandledException;
            TaskScheduler.UnobservedTaskException += OnUnobservedTaskException;
            Ring.Record(0.0, DiagnosticSeverity.Info, "diagnostics", "service_initialized");
        }
    }

    public static void RecordEvent(
        double simTimeSeconds,
        DiagnosticSeverity severity,
        string category,
        string code,
        double valueA = 0.0,
        double valueB = 0.0)
    {
        lock (Gate)
        {
            Ring.Record(simTimeSeconds, severity, category, code, valueA, valueB);
        }
    }

    public static void RecordFrameMetrics(double frameMs, bool nonFiniteState = false, bool droppedFrame = false)
    {
        lock (Gate)
        {
            if (double.IsFinite(frameMs) && frameMs >= 0.0)
            {
                _lastFrameMs = frameMs;
                if (frameMs > _maxFrameMs)
                {
                    _maxFrameMs = frameMs;
                }

                _sumFrameMs += frameMs;
                _frameCount++;
            }

            if (nonFiniteState)
            {
                _nonFiniteStateCount++;
            }

            if (droppedFrame)
            {
                _droppedFrameCount++;
            }
        }
    }

    public static void RecordSimStep(double simTimeSeconds)
    {
        lock (Gate)
        {
            _simStepCount++;
            if (double.IsFinite(simTimeSeconds) && simTimeSeconds >= 0.0)
            {
                _simTimeSeconds = simTimeSeconds;
            }
        }
    }

    public static StabilityHealthReport BuildHealthReport()
    {
        StabilityHealthSample sample;
        lock (Gate)
        {
            double meanFrameMs = _frameCount > 0 ? _sumFrameMs / _frameCount : 0.0;
            sample = new StabilityHealthSample(
                SimStepCount: _simStepCount,
                SimTimeSeconds: _simTimeSeconds,
                LastFrameMs: _lastFrameMs,
                MaxFrameMs: _maxFrameMs,
                MeanFrameMs: meanFrameMs,
                ManagedHeapBytes: GC.GetTotalMemory(false),
                Gen0Collections: GC.CollectionCount(0),
                Gen1Collections: GC.CollectionCount(1),
                Gen2Collections: GC.CollectionCount(2),
                NonFiniteStateCount: _nonFiniteStateCount,
                DroppedFrameCount: _droppedFrameCount);
        }

        return StabilityHealthReport.Evaluate(sample);
    }

    public static CrashReportBundle BuildBundle(
        string reason,
        string mode,
        Exception? exception = null)
    {
        DiagnosticEvent[] events;
        lock (Gate)
        {
            events = Ring.SnapshotOrdered();
        }

        StabilityHealthReport health = BuildHealthReport();
        return CrashReportBundle.Create(
            appVersion: UpdateCheckModel.CurrentAppVersion,
            platform: OS.GetName(),
            runtimeDescription: RuntimeInformation.FrameworkDescription,
            theatre: GameSettings.Theatre,
            aircraft: GameSettings.PlayerAircraft,
            mode: mode,
            timestampUtc: DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ", CultureInfo.InvariantCulture),
            reason: reason,
            health: health,
            events: events,
            exceptionType: exception?.GetType().FullName ?? "",
            exceptionMessage: exception?.Message ?? "",
            stackTrace: exception?.StackTrace ?? "");
    }

    public static DiagnosticExportResult ExportDiagnosticBundle(
        string? targetDir = null,
        string reason = "user_export",
        string mode = "runtime",
        Exception? exception = null)
    {
        try
        {
            bool explicitDir = !string.IsNullOrWhiteSpace(targetDir);
            string resolvedDir = explicitDir
                ? targetDir!.Trim()
                : ProjectSettings.GlobalizePath(UserCrashReportsDir);

            if (string.IsNullOrWhiteSpace(resolvedDir))
            {
                return new DiagnosticExportResult(false, "", "", "Empty diagnostic output directory.", null);
            }

            Directory.CreateDirectory(resolvedDir);
            CrashReportBundle bundle = BuildBundle(reason, mode, exception);

            string jsonName;
            string summaryName;
            if (explicitDir)
            {
                jsonName = "diagnostic-bundle.json";
                summaryName = "diagnostic-summary.txt";
            }
            else
            {
                string stamp = DateTime.UtcNow.ToString("yyyyMMdd-HHmmss", CultureInfo.InvariantCulture);
                jsonName = $"diagnostic-bundle-{stamp}.json";
                summaryName = $"diagnostic-summary-{stamp}.txt";
            }

            string jsonPath = Path.Combine(resolvedDir, jsonName);
            string summaryPath = Path.Combine(resolvedDir, summaryName);
            File.WriteAllText(jsonPath, bundle.ToJson(indented: true));
            File.WriteAllText(summaryPath, bundle.ToSummaryText());

            return new DiagnosticExportResult(true, jsonPath, summaryPath, "", bundle);
        }
        catch (Exception ex)
        {
            return new DiagnosticExportResult(
                false,
                "",
                "",
                CrashReportBundle.ScrubSensitiveText(ex.Message),
                null);
        }
    }

    public static async Task<UpdateCheckResult> FetchAndEvaluateUpdateAsync(
        string? manifestUrl,
        CancellationToken ct = default)
    {
        if (string.IsNullOrWhiteSpace(manifestUrl)
            || !Uri.TryCreate(manifestUrl.Trim(), UriKind.Absolute, out Uri? uri)
            || (uri.Scheme != Uri.UriSchemeHttp && uri.Scheme != Uri.UriSchemeHttps)
            || string.IsNullOrWhiteSpace(uri.Host))
        {
            return UpdateCheckModel.InvalidResult(
                UpdateCheckModel.CurrentAppVersion,
                "Invalid update manifest URL (expected http:// or https://).");
        }

        try
        {
            using var request = new HttpRequestMessage(HttpMethod.Get, uri);
            using HttpResponseMessage response = await UpdateHttp.SendAsync(request, ct).ConfigureAwait(false);
            if (!response.IsSuccessStatusCode)
            {
                return UpdateCheckModel.InvalidResult(
                    UpdateCheckModel.CurrentAppVersion,
                    $"HTTP {(int)response.StatusCode}");
            }

            string body = await response.Content.ReadAsStringAsync(ct).ConfigureAwait(false);
            return UpdateCheckModel.EvaluateManifest(UpdateCheckModel.CurrentAppVersion, body);
        }
        catch (OperationCanceledException)
        {
            return UpdateCheckModel.InvalidResult(UpdateCheckModel.CurrentAppVersion, "Update check canceled.");
        }
        catch (Exception ex)
        {
            return UpdateCheckModel.InvalidResult(UpdateCheckModel.CurrentAppVersion, ex.Message);
        }
    }

    private static void OnUnhandledException(object sender, UnhandledExceptionEventArgs e)
    {
        try
        {
            var ex = e.ExceptionObject as Exception;
            RecordEvent(_simTimeSeconds, DiagnosticSeverity.Critical, "runtime", "unhandled_exception");
            if (GameSettings.CrashReportingEnabled)
            {
                ExportDiagnosticBundle(
                    targetDir: null,
                    reason: e.IsTerminating ? "unhandled_terminating_exception" : "unhandled_exception",
                    mode: "runtime",
                    exception: ex);
            }
        }
        catch (Exception)
        {
            // Never throw inside an unhandled-exception hook.
        }
    }

    private static void OnUnobservedTaskException(object? sender, UnobservedTaskExceptionEventArgs e)
    {
        try
        {
            RecordEvent(_simTimeSeconds, DiagnosticSeverity.Error, "runtime", "unobserved_task_exception");
            if (GameSettings.CrashReportingEnabled)
            {
                ExportDiagnosticBundle(
                    targetDir: null,
                    reason: "unobserved_task_exception",
                    mode: "runtime",
                    exception: e.Exception);
            }
        }
        catch (Exception)
        {
            // Never throw inside an exception hook.
        }
    }
}
