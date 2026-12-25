using System;
using System.Buffers.Text;
using System.IO;
using Microsoft.Win32.SafeHandles;

namespace IronSkies.Game.World;

/// <summary>
/// How long the main thread has been ready to run while every CPU core was busy with something else. Tells a
/// long frame caused by other programs from one caused by the game. Linux only; reading allocates nothing.
/// </summary>
internal sealed class SchedulerWait : IDisposable
{
    private readonly SafeFileHandle? _file;

    internal SchedulerWait()
    {
        if (!OperatingSystem.IsLinux())
        {
            return;
        }

        try
        {
            // The first thread of a process has the process id.
            int id = Environment.ProcessId;
            _file = File.OpenHandle($"/proc/self/task/{id}/schedstat");
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            // A kernel without scheduler statistics: the column stays "nan".
        }
    }

    /// <summary>Total so far in milliseconds, NaN when unknown.</summary>
    internal double TotalMs()
    {
        if (_file is null)
        {
            return double.NaN;
        }

        Span<byte> text = stackalloc byte[96];
        try
        {
            return Parse(text[..RandomAccess.Read(_file, text, 0)]);
        }
        catch (IOException)
        {
            return double.NaN;
        }
    }

    /// <summary>"run_ns wait_ns slices": the second number, in milliseconds.</summary>
    internal static double Parse(ReadOnlySpan<byte> schedstat)
    {
        int space = schedstat.IndexOf((byte)' ');
        return space >= 0 && Utf8Parser.TryParse(schedstat[(space + 1)..], out long waitNs, out _)
            ? waitNs / 1e6
            : double.NaN;
    }

    public void Dispose() => _file?.Dispose();
}
