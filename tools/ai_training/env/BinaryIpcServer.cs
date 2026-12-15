using System.Buffers.Binary;
using System.Runtime.InteropServices;

namespace IronSkies.AiTrainingEnv;

/// <summary>
/// Little-endian binary IPC server over raw stdin/stdout (<c>ISAI</c> v1).
/// All diagnostics go strictly to stderr so stdout remains a clean binary pipe.
/// </summary>
public static class BinaryIpcServer
{
    private const uint Magic = 0x49415349u; // "ISAI" little-endian
    private const byte ProtocolVersion = 1;
    private const byte OpReset = 1;
    private const byte OpStep = 2;
    private const byte OpClose = 3;

    public static int Run(BatchRunner runner)
    {
        using Stream input = Console.OpenStandardInput();
        using Stream output = Console.OpenStandardOutput();

        int n = runner.NumEnvs;
        var initAck = new byte[12];
        BinaryPrimitives.WriteUInt32LittleEndian(initAck.AsSpan(0, 4), Magic);
        initAck[4] = ProtocolVersion;
        BinaryPrimitives.WriteUInt16LittleEndian(initAck.AsSpan(5, 2), (ushort)n);
        initAck[7] = (byte)TrainingConfig.ObsDim;
        initAck[8] = (byte)TrainingConfig.ActDim;
        output.Write(initAck);
        output.Flush();

        var opBuf = new byte[1];
        var seedBytes = new byte[n * sizeof(ulong)];
        var seeds = new ulong[n];
        var scenarios = new byte[n];
        var actionBytes = new byte[n * TrainingConfig.ActDim * sizeof(float)];
        var actions = new float[n * TrainingConfig.ActDim];

        while (ReadExact(input, opBuf))
        {
            byte op = opBuf[0];
            if (op == OpClose)
            {
                return 0;
            }

            if (op == OpReset)
            {
                if (!ReadExact(input, seedBytes) || !ReadExact(input, scenarios))
                {
                    return 1;
                }

                for (int i = 0; i < n; i++)
                {
                    seeds[i] = BinaryPrimitives.ReadUInt64LittleEndian(seedBytes.AsSpan(i * 8, 8));
                }

                runner.Reset(seeds, scenarios);
                WriteBytes(output, runner.Observations);
                WriteBytes(output, runner.Hashes);
                output.Flush();
            }
            else if (op == OpStep)
            {
                if (!ReadExact(input, actionBytes))
                {
                    return 1;
                }

                Buffer.BlockCopy(actionBytes, 0, actions, 0, actionBytes.Length);
                runner.Step(actions);
                WriteBytes(output, runner.Observations);
                WriteBytes(output, runner.Rewards);
                output.Write(runner.Terminated);
                output.Write(runner.Truncated);
                WriteBytes(output, runner.Hashes);
                output.Flush();
            }
            else
            {
                Console.Error.WriteLine($"[TrainingEnv] Unknown opcode {op}");
                return 2;
            }
        }

        return 0;
    }

    private static void WriteBytes<T>(Stream output, ReadOnlySpan<T> data) where T : struct =>
        output.Write(MemoryMarshal.AsBytes(data));

    private static bool ReadExact(Stream input, Span<byte> buffer)
    {
        int offset = 0;
        while (offset < buffer.Length)
        {
            int read = input.Read(buffer.Slice(offset));
            if (read <= 0)
            {
                return false;
            }

            offset += read;
        }

        return true;
    }
}
