namespace IronSkies.FlightModel.Control;

/// <summary>
/// Single-producer, single-consumer ring of the most recent head-tracking packets, so the game
/// thread sees every packet that arrived since its last frame (spec 0038 L7), not only the newest:
/// at 250 Hz a 56 fps frame spans four or five packets, and interpolation needs the ones in between.
/// Lock-free and allocation-free after construction. The producer (the UDP receive thread) calls
/// <see cref="Publish"/>; the consumer (the game thread) calls <see cref="DrainInto"/> or
/// <see cref="TryCopyLatest"/>. A consumer that fell more than <see cref="Capacity"/> packets
/// behind skips to the newest <see cref="ResyncKeep"/> packets.
/// </summary>
public sealed class HeadTrackingSampleRing
{
    public const int Capacity = 64;

    /// <summary>Packets kept when a consumer that fell behind catches up.</summary>
    public const int ResyncKeep = HeadTrackingModel.TimelineCapacity;

    private const int Mask = Capacity - 1;

    private readonly HeadTrackingRawSample[] _slots = new HeadTrackingRawSample[Capacity];
    private long _written;
    private long _consumed;

    /// <summary>Packets published since construction or the last <see cref="Reset"/>.</summary>
    public long Written => Volatile.Read(ref _written);

    /// <summary>Producer side: stores a packet, then makes it visible.</summary>
    public void Publish(in HeadTrackingRawSample sample)
    {
        long index = Volatile.Read(ref _written);
        _slots[index & Mask] = sample;
        Volatile.Write(ref _written, index + 1);
    }

    /// <summary>
    /// Copies the newest packet without consuming anything. False when none arrived yet, or when the
    /// producer lapped the copy (four attempts).
    /// </summary>
    public bool TryCopyLatest(out HeadTrackingRawSample sample)
    {
        for (int attempt = 0; attempt < 4; attempt++)
        {
            long written = Volatile.Read(ref _written);
            if (written <= 0)
            {
                break;
            }

            long index = written - 1;
            HeadTrackingRawSample candidate = _slots[index & Mask];
            Thread.MemoryBarrier();
            if (Volatile.Read(ref _written) - index < Capacity)
            {
                sample = candidate;
                return true;
            }
        }

        sample = default;
        return false;
    }

    /// <summary>
    /// Consumer side: takes the oldest packet not yet taken. A consumer that fell more than
    /// <see cref="Capacity"/> - <see cref="ResyncKeep"/> packets behind skips to the newest
    /// <see cref="ResyncKeep"/>, so it never reads a slot the producer is about to overwrite.
    /// </summary>
    public bool TryDequeue(out HeadTrackingRawSample sample)
    {
        while (true)
        {
            long written = Volatile.Read(ref _written);
            long next = _consumed;
            if (next >= written)
            {
                sample = default;
                return false;
            }

            if (written - next > Capacity - ResyncKeep)
            {
                next = written - ResyncKeep;
            }

            HeadTrackingRawSample candidate = _slots[next & Mask];
            Thread.MemoryBarrier();
            if (Volatile.Read(ref _written) - next >= Capacity)
            {
                // The producer lapped the copy: take the newest packets instead.
                _consumed = Volatile.Read(ref _written) - ResyncKeep;
                continue;
            }

            _consumed = next + 1;
            sample = candidate;
            return true;
        }
    }

    /// <summary>
    /// Consumer side: hands every packet published since the last call to the model, oldest first
    /// (at most <see cref="Capacity"/> per call), and returns how many. Packets the producer
    /// overwrote before the consumer came are skipped; the model sees the jump as a gap.
    /// </summary>
    public int DrainInto(HeadTrackingModel model)
    {
        int delivered = 0;
        while (delivered < Capacity && TryDequeue(out HeadTrackingRawSample sample))
        {
            model.UpdateSample(in sample);
            delivered++;
        }

        return delivered;
    }

    /// <summary>Forgets everything. Only while the producer is stopped.</summary>
    public void Reset()
    {
        Volatile.Write(ref _written, 0);
        _consumed = 0;
        Array.Clear(_slots);
    }
}
