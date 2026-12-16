using System.Buffers.Binary;
using System.Runtime.CompilerServices;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Ai;

/// <summary>Activation function applied to a dense policy layer (ADR-0027 / <c>ISPN</c> v1).</summary>
public enum PolicyActivation : uint
{
    Linear = 0,
    Tanh = 1,
    ReLU = 2,
}

/// <summary>One dense layer inside an immutable <see cref="PolicyNetwork"/>.</summary>
public sealed class PolicyLayer
{
    public int InDim { get; }
    public int OutDim { get; }
    public PolicyActivation Activation { get; }
    internal double[] Weights { get; }
    internal double[] Biases { get; }

    public PolicyLayer(int inDim, int outDim, PolicyActivation activation, double[] weights, double[] biases)
    {
        if (inDim <= 0 || outDim <= 0)
        {
            throw new ArgumentOutOfRangeException(nameof(inDim), "Layer dimensions must be positive.");
        }

        if (weights.Length != checked(outDim * inDim))
        {
            throw new ArgumentException($"Expected {outDim * inDim} weights, got {weights.Length}.", nameof(weights));
        }

        if (biases.Length != outDim)
        {
            throw new ArgumentException($"Expected {outDim} biases, got {biases.Length}.", nameof(biases));
        }

        for (int i = 0; i < weights.Length; i++)
        {
            if (!double.IsFinite(weights[i]))
            {
                throw new InvalidDataException($"Non-finite weight at index {i}.");
            }
        }

        for (int i = 0; i < biases.Length; i++)
        {
            if (!double.IsFinite(biases[i]))
            {
                throw new InvalidDataException($"Non-finite bias at index {i}.");
            }
        }

        InDim = inDim;
        OutDim = outDim;
        Activation = activation;
        Weights = (double[])weights.Clone();
        Biases = (double[])biases.Clone();
    }
}

/// <summary>
/// Deterministic, engine-free feedforward neural policy loaded from the versioned <c>ISPN</c> v1
/// binary format (ADR-0027 / Spec 0036 Step 5). Executes in strict ascending loop order using scalar
/// IEEE 754 <c>double</c> and <see cref="DeterministicMath.Tanh"/> with zero heap allocations.
/// </summary>
public sealed class PolicyNetwork
{
    public const uint FormatVersion = 1;
    public const uint FlagHasInputNorm = 1u;
    private const uint MagicI32 = 0x4E505349; // "ISPN" little-endian
    private const ulong FnvOffsetBasis = 0xCBF29CE484222325UL;
    private const ulong FnvPrime = 0x100000001B3UL;
    private const int HeaderBytes = 32; // magic(4) + ver(4) + obs(4) + act(4) + layers(4) + flags(4) + hash(8)

    private readonly PolicyLayer[] _layers;
    private readonly double[]? _obsMean;
    private readonly double[]? _obsInvStd;
    private readonly double[] _scratchA;
    private readonly double[] _scratchB;

    public int ObsDim { get; }
    public int ActDim { get; }
    public int LayerCount => _layers.Length;
    public int MaxLayerWidth { get; }
    public bool HasInputNormalization => _obsMean is not null && _obsInvStd is not null;
    public ulong AircraftDataHash { get; }

    public PolicyNetwork(
        int obsDim,
        int actDim,
        PolicyLayer[] layers,
        double[]? obsMean = null,
        double[]? obsInvStd = null,
        ulong aircraftDataHash = 0UL)
    {
        if (obsDim <= 0 || actDim <= 0)
        {
            throw new ArgumentOutOfRangeException(nameof(obsDim), "Observation and action dims must be positive.");
        }

        if (layers.Length == 0)
        {
            throw new ArgumentException("PolicyNetwork requires at least one layer.", nameof(layers));
        }

        if ((obsMean is null) != (obsInvStd is null))
        {
            throw new ArgumentException("obsMean and obsInvStd must both be provided or both null.");
        }

        if (obsMean is not null && (obsMean.Length != obsDim || obsInvStd!.Length != obsDim))
        {
            throw new ArgumentException("obsMean and obsInvStd lengths must equal obsDim.");
        }

        if (obsMean is not null)
        {
            for (int i = 0; i < obsDim; i++)
            {
                if (!double.IsFinite(obsMean[i]) || !double.IsFinite(obsInvStd![i]) || obsInvStd[i] < 0.0)
                {
                    throw new InvalidDataException($"Invalid input normalization coefficient at index {i}.");
                }
            }
        }

        int expectedIn = obsDim;
        int maxWidth = obsDim;
        for (int i = 0; i < layers.Length; i++)
        {
            PolicyLayer layer = layers[i];
            if (layer.InDim != expectedIn)
            {
                throw new InvalidDataException(
                    $"Layer {i} inDim={layer.InDim} does not match expected {expectedIn}.");
            }

            if (layer.OutDim > maxWidth)
            {
                maxWidth = layer.OutDim;
            }

            expectedIn = layer.OutDim;
        }

        if (expectedIn != actDim)
        {
            throw new InvalidDataException($"Final layer outDim={expectedIn} does not match actDim={actDim}.");
        }

        ObsDim = obsDim;
        ActDim = actDim;
        AircraftDataHash = aircraftDataHash;
        _layers = (PolicyLayer[])layers.Clone();
        _obsMean = obsMean is not null ? (double[])obsMean.Clone() : null;
        _obsInvStd = obsInvStd is not null ? (double[])obsInvStd.Clone() : null;
        MaxLayerWidth = maxWidth;
        _scratchA = new double[maxWidth];
        _scratchB = new double[maxWidth];
    }

    public static PolicyNetwork Load(string path)
    {
        byte[] bytes = File.ReadAllBytes(path);
        return FromBytes(bytes);
    }

    public static PolicyNetwork FromBytes(ReadOnlySpan<byte> data)
    {
        if (data.Length < HeaderBytes + sizeof(ulong))
        {
            throw new InvalidDataException("ISPN buffer is too small.");
        }

        uint magic = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(0, 4));
        if (magic != MagicI32)
        {
            throw new InvalidDataException($"Invalid ISPN magic 0x{magic:X8}.");
        }

        uint version = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(4, 4));
        if (version != FormatVersion)
        {
            throw new InvalidDataException($"Unsupported ISPN version {version} (expected {FormatVersion}).");
        }

        int obsDim = checked((int)BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(8, 4)));
        int actDim = checked((int)BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(12, 4)));
        int layerCount = checked((int)BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(16, 4)));
        uint flags = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(20, 4));
        ulong dataHash = BinaryPrimitives.ReadUInt64LittleEndian(data.Slice(24, 8));

        if ((flags & ~FlagHasInputNorm) != 0)
        {
            throw new InvalidDataException($"Unsupported ISPN flags 0x{flags:X8}.");
        }

        if (obsDim <= 0 || actDim <= 0 || layerCount <= 0 || layerCount > 64)
        {
            throw new InvalidDataException("Invalid ISPN dimensions or layer count.");
        }

        int payloadEnd = data.Length - sizeof(ulong);
        ulong storedChecksum = BinaryPrimitives.ReadUInt64LittleEndian(data.Slice(payloadEnd, sizeof(ulong)));
        ulong computedChecksum = ComputeFnv1a64(data.Slice(0, payloadEnd));
        if (storedChecksum != computedChecksum)
        {
            throw new InvalidDataException(
                $"ISPN checksum mismatch: stored 0x{storedChecksum:X16}, computed 0x{computedChecksum:X16}.");
        }

        int offset = HeaderBytes;
        double[]? obsMean = null;
        double[]? obsInvStd = null;
        if ((flags & FlagHasInputNorm) != 0)
        {
            obsMean = ReadDoubles(data, ref offset, payloadEnd, obsDim);
            obsInvStd = ReadDoubles(data, ref offset, payloadEnd, obsDim);
        }

        var layers = new PolicyLayer[layerCount];
        for (int i = 0; i < layerCount; i++)
        {
            if (offset + 12 > payloadEnd)
            {
                throw new InvalidDataException("Truncated ISPN layer header.");
            }

            int inDim = checked((int)BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(offset, 4)));
            int outDim = checked((int)BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(offset + 4, 4)));
            uint actVal = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(offset + 8, 4));
            offset += 12;

            if (actVal > (uint)PolicyActivation.ReLU)
            {
                throw new InvalidDataException($"Unsupported layer activation id {actVal}.");
            }

            double[] weights = ReadDoubles(data, ref offset, payloadEnd, checked(outDim * inDim));
            double[] biases = ReadDoubles(data, ref offset, payloadEnd, outDim);
            layers[i] = new PolicyLayer(inDim, outDim, (PolicyActivation)actVal, weights, biases);
        }

        if (offset != payloadEnd)
        {
            throw new InvalidDataException($"Unexpected trailing bytes ({payloadEnd - offset}) in ISPN payload.");
        }

        return new PolicyNetwork(obsDim, actDim, layers, obsMean, obsInvStd, dataHash);
    }

    public byte[] ToBytes()
    {
        int payloadSize = HeaderBytes;
        if (HasInputNormalization)
        {
            payloadSize = checked(payloadSize + 2 * ObsDim * sizeof(double));
        }

        for (int i = 0; i < _layers.Length; i++)
        {
            PolicyLayer l = _layers[i];
            payloadSize = checked(payloadSize + 12 + (l.Weights.Length + l.Biases.Length) * sizeof(double));
        }

        var buffer = new byte[payloadSize + sizeof(ulong)];
        Span<byte> span = buffer;

        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(0, 4), MagicI32);
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(4, 4), FormatVersion);
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(8, 4), (uint)ObsDim);
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(12, 4), (uint)ActDim);
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(16, 4), (uint)_layers.Length);
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(20, 4), HasInputNormalization ? FlagHasInputNorm : 0u);
        BinaryPrimitives.WriteUInt64LittleEndian(span.Slice(24, 8), AircraftDataHash);

        int offset = HeaderBytes;
        if (HasInputNormalization)
        {
            WriteDoubles(span, ref offset, _obsMean!);
            WriteDoubles(span, ref offset, _obsInvStd!);
        }

        for (int i = 0; i < _layers.Length; i++)
        {
            PolicyLayer l = _layers[i];
            BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(offset, 4), (uint)l.InDim);
            BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(offset + 4, 4), (uint)l.OutDim);
            BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(offset + 8, 4), (uint)l.Activation);
            offset += 12;
            WriteDoubles(span, ref offset, l.Weights);
            WriteDoubles(span, ref offset, l.Biases);
        }

        ulong checksum = ComputeFnv1a64(span.Slice(0, payloadSize));
        BinaryPrimitives.WriteUInt64LittleEndian(span.Slice(payloadSize, sizeof(ulong)), checksum);
        return buffer;
    }

    /// <summary>
    /// Evaluates the policy using internal scratch buffers (for single-threaded owners).
    /// Zero heap allocations.
    /// </summary>
    public void Evaluate(ReadOnlySpan<double> obs, Span<double> actionOut) =>
        Evaluate(obs, actionOut, _scratchA, _scratchB);

    /// <summary>
    /// Thread-safe, zero-allocation deterministic evaluation using caller-owned ping-pong scratch
    /// buffers (each of length >= <see cref="MaxLayerWidth"/>).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    public void Evaluate(
        ReadOnlySpan<double> obs,
        Span<double> actionOut,
        Span<double> scratchA,
        Span<double> scratchB)
    {
        if (obs.Length < ObsDim)
        {
            throw new ArgumentException($"Observation span must have length >= {ObsDim}.", nameof(obs));
        }

        if (actionOut.Length < ActDim)
        {
            throw new ArgumentException($"Action span must have length >= {ActDim}.", nameof(actionOut));
        }

        if (scratchA.Length < MaxLayerWidth || scratchB.Length < MaxLayerWidth)
        {
            throw new ArgumentException(
                $"Scratch spans must each have length >= {MaxLayerWidth}.", nameof(scratchA));
        }

        if (_obsMean is not null && _obsInvStd is not null)
        {
            for (int i = 0; i < ObsDim; i++)
            {
                double x = double.IsFinite(obs[i]) ? obs[i] : 0.0;
                scratchA[i] = DeterministicMath.Clamp((x - _obsMean[i]) * _obsInvStd[i], -10.0, 10.0);
            }
        }
        else
        {
            for (int i = 0; i < ObsDim; i++)
            {
                scratchA[i] = double.IsFinite(obs[i]) ? obs[i] : 0.0;
            }
        }

        Span<double> curIn = scratchA;
        Span<double> curOut = scratchB;

        for (int layerIdx = 0; layerIdx < _layers.Length; layerIdx++)
        {
            PolicyLayer layer = _layers[layerIdx];
            int inDim = layer.InDim;
            int outDim = layer.OutDim;
            double[] w = layer.Weights;
            double[] b = layer.Biases;
            PolicyActivation act = layer.Activation;
            ReadOnlySpan<double> inSlice = curIn.Slice(0, inDim);

            for (int row = 0; row < outDim; row++)
            {
                double sum = b[row];
                ReadOnlySpan<double> wRow = w.AsSpan(row * inDim, inDim);
                for (int col = 0; col < inSlice.Length; col++)
                {
                    sum += wRow[col] * inSlice[col];
                }

                curOut[row] = ApplyActivation(sum, act);
            }

            Span<double> tmp = curIn;
            curIn = curOut;
            curOut = tmp;
        }

        for (int i = 0; i < ActDim; i++)
        {
            actionOut[i] = double.IsFinite(curIn[i]) ? curIn[i] : 0.0;
        }
    }

    public static ulong ComputeFnv1a64(ReadOnlySpan<byte> bytes)
    {
        ulong hash = FnvOffsetBasis;
        for (int i = 0; i < bytes.Length; i++)
        {
            hash ^= bytes[i];
            hash *= FnvPrime;
        }

        return hash;
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private static double ApplyActivation(double x, PolicyActivation act) => act switch
    {
        PolicyActivation.Linear => x,
        PolicyActivation.Tanh => DeterministicMath.Tanh(x),
        PolicyActivation.ReLU => x > 0.0 ? x : 0.0,
        _ => x,
    };

    private static double[] ReadDoubles(ReadOnlySpan<byte> data, ref int offset, int payloadEnd, int count)
    {
        int byteCount = checked(count * sizeof(double));
        if (offset + byteCount > payloadEnd)
        {
            throw new InvalidDataException("Truncated ISPN double array.");
        }

        var result = new double[count];
        for (int i = 0; i < count; i++)
        {
            long bits = BinaryPrimitives.ReadInt64LittleEndian(data.Slice(offset + i * sizeof(double), sizeof(double)));
            result[i] = BitConverter.Int64BitsToDouble(bits);
        }

        offset += byteCount;
        return result;
    }

    private static void WriteDoubles(Span<byte> span, ref int offset, double[] values)
    {
        for (int i = 0; i < values.Length; i++)
        {
            long bits = BitConverter.DoubleToInt64Bits(values[i]);
            BinaryPrimitives.WriteInt64LittleEndian(span.Slice(offset + i * sizeof(double), sizeof(double)), bits);
        }

        offset += values.Length * sizeof(double);
    }
}
