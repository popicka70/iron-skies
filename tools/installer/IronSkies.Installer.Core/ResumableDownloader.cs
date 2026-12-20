using System.Diagnostics;
using System.Net;
using System.Net.Http.Headers;

namespace IronSkies.Installer.Core;

public readonly record struct TransferProgress(
    long BytesTransferred,
    long TotalBytes,
    double BytesPerSecond,
    double? EtaSeconds);

public sealed class ResumableDownloader : IDisposable
{
    private const int BufferSize = 1024 * 1024; // 1 MiB
    private const int MaxRedirects = 6;
    private const int MaxAttempts = 4;

    private readonly HttpClient _http;
    private readonly bool _ownsClient;

    public ResumableDownloader(HttpMessageHandler? handler = null)
    {
        var effectiveHandler = handler ?? new SocketsHttpHandler
        {
            AllowAutoRedirect = false,
            PooledConnectionLifetime = TimeSpan.FromMinutes(10),
            ConnectTimeout = TimeSpan.FromSeconds(30)
        };
        _http = new HttpClient(effectiveHandler, disposeHandler: handler is null)
        {
            Timeout = Timeout.InfiniteTimeSpan
        };
        _http.DefaultRequestHeaders.UserAgent.ParseAdd(InstallerConstants.UserAgent);
        _ownsClient = true;
    }

    public void Dispose()
    {
        if (_ownsClient)
            _http.Dispose();
    }

    public async Task<string?> TryDownloadStringAsync(
        string url,
        string? githubToken,
        string? acceptHeader,
        CancellationToken ct)
    {
        using var response = await SendWithManualRedirectsAsync(
            HttpMethod.Get,
            url,
            githubToken,
            acceptHeader,
            rangeFrom: null,
            ct);

        if (response.StatusCode is HttpStatusCode.Unauthorized or HttpStatusCode.Forbidden or HttpStatusCode.NotFound)
            return null;

        response.EnsureSuccessStatusCode();
        return await response.Content.ReadAsStringAsync(ct);
    }

    public async Task<Uri?> TryResolveRedirectLocationAsync(string url, CancellationToken ct)
    {
        using var req = new HttpRequestMessage(HttpMethod.Get, url);
        req.Headers.UserAgent.ParseAdd(InstallerConstants.UserAgent);
        using var resp = await _http.SendAsync(req, HttpCompletionOption.ResponseHeadersRead, ct);
        if ((int)resp.StatusCode is >= 300 and < 400 && resp.Headers.Location is not null)
        {
            var loc = resp.Headers.Location;
            return loc.IsAbsoluteUri ? loc : new Uri(new Uri(url), loc);
        }
        if (resp.IsSuccessStatusCode)
            return resp.RequestMessage?.RequestUri;
        return null;
    }

    public async Task<bool> DownloadFileAsync(
        string url,
        string destinationPath,
        long expectedSize,
        string? githubToken,
        string? apiAssetUrl,
        string? repoForGhFallback,
        string? tagForGhFallback,
        string? assetNameForGhFallback,
        IProgress<TransferProgress>? progress,
        CancellationToken ct)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(destinationPath))!);

        var useApiFirst = !string.IsNullOrWhiteSpace(githubToken) && !string.IsNullOrWhiteSpace(apiAssetUrl);
        var primaryUrl = useApiFirst ? apiAssetUrl! : url;
        var primaryAccept = useApiFirst ? "application/octet-stream" : null;

        var ok = await TryDownloadHttpWithRetriesAsync(
            primaryUrl,
            destinationPath,
            expectedSize,
            githubToken,
            primaryAccept,
            progress,
            ct);

        if (ok)
            return true;

        // If public URL failed with 401/403/404 and we have an API URL + token, try that.
        if (!useApiFirst && !string.IsNullOrWhiteSpace(githubToken) && !string.IsNullOrWhiteSpace(apiAssetUrl))
        {
            ok = await TryDownloadHttpWithRetriesAsync(
                apiAssetUrl!,
                destinationPath,
                expectedSize,
                githubToken,
                "application/octet-stream",
                progress,
                ct);
            if (ok)
                return true;
        }

        // Fall back to `gh release download` when installed and authenticated.
        if (!string.IsNullOrWhiteSpace(repoForGhFallback)
            && !string.IsNullOrWhiteSpace(tagForGhFallback)
            && !string.IsNullOrWhiteSpace(assetNameForGhFallback))
        {
            if (await TryDownloadViaGhCliAsync(
                    repoForGhFallback!,
                    tagForGhFallback!,
                    assetNameForGhFallback!,
                    destinationPath,
                    ct))
            {
                long size = new FileInfo(destinationPath).Length;
                progress?.Report(new TransferProgress(size, expectedSize > 0 ? expectedSize : size, 0, 0));
                return true;
            }
        }

        return false;
    }

    private async Task<bool> TryDownloadHttpWithRetriesAsync(
        string url,
        string destinationPath,
        long expectedSize,
        string? githubToken,
        string? acceptHeader,
        IProgress<TransferProgress>? progress,
        CancellationToken ct)
    {
        Exception? lastTransientError = null;

        for (int attempt = 1; attempt <= MaxAttempts; attempt++)
        {
            ct.ThrowIfCancellationRequested();

            long existing = File.Exists(destinationPath) ? new FileInfo(destinationPath).Length : 0;
            if (expectedSize > 0 && existing > expectedSize)
            {
                File.Delete(destinationPath);
                existing = 0;
            }
            if (expectedSize > 0 && existing == expectedSize)
            {
                progress?.Report(new TransferProgress(existing, expectedSize, 0, 0));
                return true;
            }

            try
            {
                using var response = await SendWithManualRedirectsAsync(
                    HttpMethod.Get,
                    url,
                    githubToken,
                    acceptHeader,
                    rangeFrom: existing > 0 ? existing : null,
                    ct);

                if (response.StatusCode is HttpStatusCode.Unauthorized or HttpStatusCode.Forbidden or HttpStatusCode.NotFound)
                    return false;

                if (response.StatusCode == HttpStatusCode.RequestedRangeNotSatisfiable)
                {
                    if (File.Exists(destinationPath))
                        File.Delete(destinationPath);
                    continue;
                }

                if ((int)response.StatusCode is 408 or 429 or >= 500)
                {
                    lastTransientError = new HttpRequestException(
                        $"Server returned HTTP {(int)response.StatusCode} ({response.ReasonPhrase}).");
                    await DelayBackoffAsync(attempt, ct);
                    continue;
                }

                response.EnsureSuccessStatusCode();

                bool resuming = existing > 0 && response.StatusCode == HttpStatusCode.PartialContent;
                long contentLen = response.Content.Headers.ContentLength ?? -1;
                long totalBytes = expectedSize > 0
                    ? expectedSize
                    : (contentLen > 0 ? (resuming ? existing + contentLen : contentLen) : 0);

                long written = resuming ? existing : 0;
                var fileMode = resuming ? FileMode.Append : FileMode.Create;

                await using var netStream = await response.Content.ReadAsStreamAsync(ct);
                await using var fileStream = new FileStream(
                    destinationPath,
                    fileMode,
                    FileAccess.Write,
                    FileShare.None,
                    BufferSize,
                    useAsync: true);

                var buffer = new byte[BufferSize];
                var sw = Stopwatch.StartNew();
                long sessionBytes = 0;
                double smoothedBps = 0;
                long lastReportMs = 0;

                while (true)
                {
                    using var readCts = CancellationTokenSource.CreateLinkedTokenSource(ct);
                    readCts.CancelAfter(TimeSpan.FromSeconds(120));
                    int read = await netStream.ReadAsync(buffer.AsMemory(0, buffer.Length), readCts.Token);
                    if (read == 0)
                        break;

                    await fileStream.WriteAsync(buffer.AsMemory(0, read), ct);
                    written += read;
                    sessionBytes += read;

                    long elapsedMs = sw.ElapsedMilliseconds;
                    if (elapsedMs - lastReportMs >= 150 || (totalBytes > 0 && written >= totalBytes))
                    {
                        double instantBps = elapsedMs > 0 ? sessionBytes * 1000.0 / elapsedMs : 0;
                        smoothedBps = smoothedBps <= 0 ? instantBps : (smoothedBps * 0.7 + instantBps * 0.3);
                        double? eta = (totalBytes > written && smoothedBps > 1024)
                            ? (totalBytes - written) / smoothedBps
                            : null;
                        progress?.Report(new TransferProgress(written, totalBytes, smoothedBps, eta));
                        lastReportMs = elapsedMs;
                    }
                }

                await fileStream.FlushAsync(ct);
                progress?.Report(new TransferProgress(written, totalBytes > 0 ? totalBytes : written, smoothedBps, 0));
                return true;
            }
            catch (OperationCanceledException) when (ct.IsCancellationRequested)
            {
                throw;
            }
            catch (Exception ex) when (ex is HttpRequestException or IOException or OperationCanceledException)
            {
                lastTransientError = ex;
                if (attempt == MaxAttempts)
                    break;
                await DelayBackoffAsync(attempt, ct);
            }
        }

        if (lastTransientError is not null)
            throw new IOException($"Download failed after {MaxAttempts} attempts: {lastTransientError.Message}", lastTransientError);
        return false;
    }

    private async Task<HttpResponseMessage> SendWithManualRedirectsAsync(
        HttpMethod method,
        string initialUrl,
        string? githubToken,
        string? acceptHeader,
        long? rangeFrom,
        CancellationToken ct)
    {
        var currentUri = new Uri(initialUrl);
        var initialHost = currentUri.Host;

        for (int hop = 0; hop <= MaxRedirects; hop++)
        {
            var req = new HttpRequestMessage(method, currentUri);
            req.Headers.UserAgent.ParseAdd(InstallerConstants.UserAgent);

            bool sameHost = string.Equals(currentUri.Host, initialHost, StringComparison.OrdinalIgnoreCase);
            if (sameHost && !string.IsNullOrWhiteSpace(githubToken))
                req.Headers.Authorization = new AuthenticationHeaderValue("Bearer", githubToken.Trim());

            if (sameHost && !string.IsNullOrWhiteSpace(acceptHeader))
                req.Headers.Accept.ParseAdd(acceptHeader);

            // Attach Range on non-API hosts, or on final target after redirect.
            bool isGitHubApiAsset = currentUri.Host.Equals("api.github.com", StringComparison.OrdinalIgnoreCase)
                                    && currentUri.AbsolutePath.Contains("/releases/assets/", StringComparison.OrdinalIgnoreCase);
            if (rangeFrom is > 0 && !isGitHubApiAsset)
                req.Headers.Range = new RangeHeaderValue(rangeFrom.Value, null);

            var resp = await _http.SendAsync(req, HttpCompletionOption.ResponseHeadersRead, ct);
            if ((int)resp.StatusCode is 301 or 302 or 303 or 307 or 308 && resp.Headers.Location is not null)
            {
                var next = resp.Headers.Location;
                currentUri = next.IsAbsoluteUri ? next : new Uri(currentUri, next);
                resp.Dispose();
                continue;
            }

            return resp;
        }

        throw new HttpRequestException($"Too many HTTP redirects while requesting {initialUrl}.");
    }

    private static Task DelayBackoffAsync(int attempt, CancellationToken ct)
    {
        int seconds = Math.Min(30, attempt * 3);
        return Task.Delay(TimeSpan.FromSeconds(seconds), ct);
    }

    public static async Task<(bool Ok, string Output)> TryRunGhCommandAsync(
        IEnumerable<string> arguments,
        CancellationToken ct)
    {
        try
        {
            var psi = new ProcessStartInfo
            {
                FileName = "gh",
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                UseShellExecute = false,
                CreateNoWindow = true
            };
            foreach (var arg in arguments)
                psi.ArgumentList.Add(arg);

            using var proc = Process.Start(psi);
            if (proc is null)
                return (false, "");

            var stdoutTask = proc.StandardOutput.ReadToEndAsync(ct);
            var stderrTask = proc.StandardError.ReadToEndAsync(ct);
            await proc.WaitForExitAsync(ct);
            var stdout = await stdoutTask;
            _ = await stderrTask;
            return (proc.ExitCode == 0, stdout);
        }
        catch
        {
            return (false, "");
        }
    }

    private static async Task<bool> TryDownloadViaGhCliAsync(
        string repo,
        string tag,
        string assetName,
        string destinationPath,
        CancellationToken ct)
    {
        string parent = Path.GetDirectoryName(Path.GetFullPath(destinationPath))!;
        string tempDir = Path.Combine(parent, $".gh-{Guid.NewGuid():N}");
        Directory.CreateDirectory(tempDir);
        try
        {
            var (ok, _) = await TryRunGhCommandAsync(
                ["release", "download", tag, "--repo", repo, "--pattern", assetName, "--dir", tempDir, "--clobber"],
                ct);
            string downloaded = Path.Combine(tempDir, assetName);
            if (ok && File.Exists(downloaded))
            {
                File.Move(downloaded, destinationPath, overwrite: true);
                return true;
            }
            return false;
        }
        finally
        {
            try
            {
                if (Directory.Exists(tempDir))
                    Directory.Delete(tempDir, recursive: true);
            }
            catch
            {
                // Best-effort cleanup of temp download dir.
            }
        }
    }
}
