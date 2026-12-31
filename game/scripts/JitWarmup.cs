using System;
using System.Diagnostics;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Threading;
using Godot;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.Game;

/// <summary>
/// Compiles the methods of the game and the flight model in the background while the menu or the loading
/// screen is up. Without it the runtime compiles a method when it is first called. In flight that is always
/// something new and sudden: the first hit on the own aircraft cost 6 ms for 88 methods, the first network
/// packet of a new kind 5 ms for 99.
/// </summary>
internal static class JitWarmup
{
    private const int WorkerCount = 3;

    private const BindingFlags Declared = BindingFlags.DeclaredOnly | BindingFlags.Instance | BindingFlags.Static
        | BindingFlags.Public | BindingFlags.NonPublic;

    private static int s_started;
    private static int s_next;
    private static int s_methods;
    private static int s_running;

    /// <summary>Starts the workers, once per process. Does not wait: what is not compiled in time compiles on use.</summary>
    internal static void Start()
    {
        if (Interlocked.Exchange(ref s_started, 1) != 0)
        {
            return;
        }

        long start = Stopwatch.GetTimestamp();
        Type[] types = [.. typeof(AircraftSimulator).Assembly.GetTypes(), .. typeof(JitWarmup).Assembly.GetTypes()];
        s_running = WorkerCount;
        for (int i = 0; i < WorkerCount; i++)
        {
            new System.Threading.Thread(() => CompileTypes(types, start))
            {
                IsBackground = true,
                Name = "jit-warmup",
                Priority = ThreadPriority.BelowNormal,
            }.Start();
        }
    }

    private static void CompileTypes(Type[] types, long start)
    {
        int compiled = 0;
        for (int i = Interlocked.Increment(ref s_next) - 1; i < types.Length; i = Interlocked.Increment(ref s_next) - 1)
        {
            if (types[i].ContainsGenericParameters)
            {
                continue;
            }

            foreach (MethodInfo method in types[i].GetMethods(Declared))
            {
                compiled += Compile(method);
            }

            foreach (ConstructorInfo constructor in types[i].GetConstructors(Declared))
            {
                compiled += Compile(constructor);
            }
        }

        Interlocked.Add(ref s_methods, compiled);
        if (Interlocked.Decrement(ref s_running) == 0)
        {
            GD.Print(FormattableString.Invariant(
                $"[jit] {s_methods} methods compiled in {Stopwatch.GetElapsedTime(start).TotalSeconds:F1} s in the background"));
        }
    }

    private static int Compile(MethodBase method)
    {
        if (method.IsAbstract || method.ContainsGenericParameters)
        {
            return 0;
        }

        try
        {
            RuntimeHelpers.PrepareMethod(method.MethodHandle);
            return 1;
        }
        catch (Exception)
        {
            return 0; // an extern or otherwise special method; there is nothing to compile
        }
    }
}
