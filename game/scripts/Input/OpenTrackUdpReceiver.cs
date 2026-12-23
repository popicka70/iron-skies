using System;
using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Threading;
using Godot;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

/// <summary>
/// Lock-free, zero-allocation OpenTrack UDP receiver (<c>0.0.0.0:4242</c> by default,
/// accepting both local loopback and LAN senders such as OpenTrack on another PC or SmoothTrack).
/// Reads 48-byte little-endian IEEE-754 <c>double[6]</c> datagrams on a background thread
/// and publishes every valid sample, stamped with its arrival time, into a lock-free ring
/// (<see cref="HeadTrackingSampleRing"/>): the game thread drains the packets that arrived since
/// its last frame (spec 0038 L7) or copies just the newest.
/// </summary>
public sealed class OpenTrackUdpReceiver : IDisposable
{
    public const int DefaultPort = 4242;
    public const int MinPort = 1024;
    public const int MaxPort = 65535;
    private const int ReceiveTimeoutMs = 250;

    private readonly object _lifecycleLock = new();
    private Thread? _thread;
    private Socket? _socket;
    private int _running;
    private int _configuredPort;
    private long _packetsReceived;
    private readonly HeadTrackingSampleRing _ring = new();

    public string? LastError { get; private set; }
    public bool IsRunning => Volatile.Read(ref _running) != 0;
    public int Port => Volatile.Read(ref _configuredPort);
    public long PacketsReceived => Volatile.Read(ref _packetsReceived);

    public static int ClampPort(int port) =>
        port < MinPort ? MinPort : port > MaxPort ? MaxPort : port;

    public static double GetTimestampSeconds() =>
        Stopwatch.GetTimestamp() / (double)Stopwatch.Frequency;

    public void Configure(bool enabled, int port)
    {
        int clampedPort = ClampPort(port);
        lock (_lifecycleLock)
        {
            if (!enabled)
            {
                StopLocked();
                return;
            }

            if (Volatile.Read(ref _running) != 0 && _configuredPort == clampedPort)
            {
                return;
            }

            StopLocked();
            LastError = null;
            _ring.Reset();
            Volatile.Write(ref _packetsReceived, 0);
            Volatile.Write(ref _configuredPort, clampedPort);

            Socket sock = new(AddressFamily.InterNetwork, SocketType.Dgram, ProtocolType.Udp);
            try
            {
                sock.ReceiveTimeout = ReceiveTimeoutMs;
                sock.Bind(new IPEndPoint(IPAddress.Any, clampedPort));
            }
            catch (SocketException ex)
            {
                sock.Dispose();
                LastError = ex.Message;
                GD.PrintErr($"[head-tracking] OpenTrack UDP bind 0.0.0.0:{clampedPort} failed: {ex.Message}");
                return;
            }

            _socket = sock;
            Volatile.Write(ref _running, 1);
            _thread = new Thread(() => ReceiveLoop(sock))
            {
                IsBackground = true,
                Name = "OpenTrackUdpReceiver",
            };
            _thread.Start();
        }
    }

    /// <summary>
    /// Copies the latest valid sample without blocking or allocating managed memory.
    /// </summary>
    public bool TryCopyLatestSample(out HeadTrackingRawSample sample) => _ring.TryCopyLatest(out sample);

    /// <summary>
    /// Hands every packet that arrived since the previous call to <paramref name="model"/>, oldest
    /// first, without blocking or allocating; returns how many.
    /// </summary>
    public int DrainInto(HeadTrackingModel model) => _ring.DrainInto(model);

    public void Stop()
    {
        lock (_lifecycleLock)
        {
            StopLocked();
        }
    }

    public void Dispose()
    {
        Stop();
    }

    private void StopLocked()
    {
        Volatile.Write(ref _running, 0);
        Socket? sock = _socket;
        _socket = null;
        if (sock is not null)
        {
            try
            {
                sock.Close();
            }
            catch
            {
                // Ignore socket close races during shutdown.
            }
            sock.Dispose();
        }

        Thread? thread = _thread;
        _thread = null;
        if (thread is not null && thread.IsAlive)
        {
            thread.Join(500);
        }
    }

    private void ReceiveLoop(Socket sock)
    {
        byte[] buffer = new byte[64];
        while (Volatile.Read(ref _running) != 0)
        {
            int received;
            try
            {
                received = sock.Receive(buffer, SocketFlags.None);
            }
            catch (SocketException ex) when (ex.SocketErrorCode == SocketError.TimedOut)
            {
                continue;
            }
            catch (SocketException) when (Volatile.Read(ref _running) == 0)
            {
                break;
            }
            catch (ObjectDisposedException)
            {
                break;
            }
            catch (SocketException ex)
            {
                LastError = ex.Message;
                GD.PrintErr($"[head-tracking] OpenTrack UDP receive error: {ex.Message}");
                break;
            }

            double nowSeconds = GetTimestampSeconds();
            if (!HeadTrackingPacketParser.TryParseOpenTrackUdp(
                    buffer.AsSpan(0, received), nowSeconds, out HeadTrackingRawSample sample))
            {
                continue;
            }

            _ring.Publish(in sample);
            Volatile.Write(ref _packetsReceived, Volatile.Read(ref _packetsReceived) + 1);
        }
    }
}
