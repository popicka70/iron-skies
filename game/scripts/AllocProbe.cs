using System;
using System.Text;
using Godot;

namespace IronSkies.Game;

/// <summary>
/// TEMPORARY allocation probe (spec 0009 remaining work 8 audit). Not for commit.
/// Accumulates main-thread managed allocation per named section between samples.
/// </summary>
public static class AllocProbe
{
    public const int Input = 0;
    public const int Sim = 1;
    public const int Visuals = 2;
    public const int Audio = 3;
    public const int Streamers = 4;
    public const int Camera = 5;
    public const int Mission = 6;
    public const int Telemetry = 7;
    public const int Hud = 8;
    public const int Structures = 9;
    public const int Terrain = 10;
    public const int Osm = 11;
    public const int Combat = 12;
    public const int Cockpit = 13;
    public const int EngineAudio = 14;
    public const int PhysicsOther = 15;
    public const int StructuresDeque = 16;
    public const int StructuresPrepare = 17;
    public const int StructuresSteps = 18;
    public const int StructuresLandmark = 19;
    public const int StructuresSliceEncode = 20;
    public const int StructuresRegionUpload = 21;
    public const int StructuresSurface = 22;
    public const int StructuresMultiMesh = 23;
    public const int Count = 24;

    private static readonly string[] Names =
    {
        "input/hotas", "sim step", "aircraft visuals", "audio update",
        "focus/streamers", "camera", "mission", "telemetry",
        "hud", "structures._Process", "terrain._Process", "osm._Process",
        "combat._Process", "cockpit._Process", "engine audio._Process",
        "physics other", "struct dequeue", "struct prepare", "struct steps",
        "struct landmark", "slice encode", "region upload", "surface add",
        "multimesh add",
    };

    private static readonly long[] Bytes = new long[Count];
    private static int _frames;
    private static long _lastTotal;
    private static bool _started;

    public static bool Enabled;

    public static long Mark() =>
        Enabled ? GC.GetAllocatedBytesForCurrentThread() : 0;

    public static void Add(int section, long mark)
    {
        if (Enabled)
        {
            Bytes[section] += GC.GetAllocatedBytesForCurrentThread() - mark;
        }
    }

    public static void Frame() => _frames++;

    public static bool Sample()
    {
        if (!Enabled)
        {
            return false;
        }

        long total = GC.GetAllocatedBytesForCurrentThread();
        if (!_started)
        {
            _started = true;
            _lastTotal = total;
            return false;
        }

        long allocated = total - _lastTotal;
        _lastTotal = total;
        var order = new int[Count];
        for (int i = 0; i < Count; i++)
        {
            order[i] = i;
        }

        Array.Sort(order, (a, b) => Bytes[b].CompareTo(Bytes[a]));
        long sections = 0;
        for (int i = 0; i < Count; i++)
        {
            sections += Bytes[i];
        }

        var text = new StringBuilder(1024);
        text.Append($"[alloc] total {allocated / 1048576.0:0.000} MB/s ")
            .Append($"{allocated / Math.Max(1, _frames) / 1024.0:0.0} KiB/frame ")
            .Append($"frames={_frames} sections={sections / 1048576.0:0.000} MB/s");
        GD.Print(text.ToString());
        for (int i = 0; i < 12 && Bytes[order[i]] > 0; i++)
        {
            int section = order[i];
            GD.Print($"[alloc]   {Names[section],-22} "
                + $"{Bytes[section] / 1048576.0:0.000} MB/s "
                + $"{Bytes[section] / Math.Max(1, _frames) / 1024.0:0.0} KiB/frame");
        }

        Array.Clear(Bytes);
        _frames = 0;
        return true;
    }
}
