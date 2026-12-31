using System;
using System.Collections.Concurrent;
using System.Collections.Generic;

namespace IronSkies.Game.World;

/// <summary>
/// Retires GPU textures backing a <c>Texture2Drd</c> only after every native reference
/// (<c>ShaderMaterial</c>, scene node) has been released so the wrapper can be disposed cleanly,
/// and a frame grace window has elapsed so in-flight GPU frames cannot read a freed RID.
/// </summary>
internal sealed class DeferredTextureRetirer<TOwner, TResource>
    where TOwner : class
{
    public const int DefaultGraceFrames = 6;

    private struct Entry
    {
        public TOwner? Owner;
        public TResource Resource;
        public long FreeAtFrame; // < 0 until Owner has been released
    }

    private readonly int _graceFrames;
    private readonly ConcurrentQueue<(TOwner? Owner, TResource Resource)> _incoming = new();
    private readonly List<Entry> _pending = new();
    private long _frame;

    public DeferredTextureRetirer(int graceFrames = DefaultGraceFrames)
    {
        if (graceFrames < 0)
        {
            throw new ArgumentOutOfRangeException(nameof(graceFrames));
        }

        _graceFrames = graceFrames;
    }

    public int PendingCount => _pending.Count + _incoming.Count;

    /// <summary>Thread-safe enqueue from the main thread, a worker, or a GC finalizer.</summary>
    public void Enqueue(TOwner? owner, TResource resource) =>
        _incoming.Enqueue((owner, resource));

    /// <summary>
    /// Advances one render frame on the main thread, releasing each owner once no external
    /// reference remains and calling <paramref name="free"/> after the grace window expires.
    /// Zero allocation in steady state when callers pass cached delegates.
    /// </summary>
    public void Step<TContext>(
        TContext context,
        Func<TOwner, bool> tryReleaseOwner,
        Action<TContext, TResource> free)
    {
        _frame++;
        DrainIncoming();

        for (int i = _pending.Count - 1; i >= 0; i--)
        {
            Entry entry = _pending[i];
            if (entry.FreeAtFrame < 0)
            {
                if (entry.Owner is not null)
                {
                    if (!tryReleaseOwner(entry.Owner))
                    {
                        continue;
                    }

                    entry.Owner = null;
                }

                entry.FreeAtFrame = _frame + _graceFrames;
                _pending[i] = entry;
            }

            if (_frame >= entry.FreeAtFrame)
            {
                _pending.RemoveAt(i);
                free(context, entry.Resource);
            }
        }
    }

    /// <summary>
    /// Immediately frees every queued resource whose owner can now be released without waiting
    /// for the remaining grace frames. Use during scene teardown after materials have unbound.
    /// </summary>
    public void FlushDead<TContext>(
        TContext context,
        Func<TOwner, bool> tryReleaseOwner,
        Action<TContext, TResource> free)
    {
        DrainIncoming();

        for (int i = _pending.Count - 1; i >= 0; i--)
        {
            Entry entry = _pending[i];
            if (entry.Owner is not null)
            {
                if (!tryReleaseOwner(entry.Owner))
                {
                    continue;
                }

                entry.Owner = null;
            }

            _pending.RemoveAt(i);
            free(context, entry.Resource);
        }
    }

    private void DrainIncoming()
    {
        while (_incoming.TryDequeue(out (TOwner? Owner, TResource Resource) item))
        {
            _pending.Add(new Entry
            {
                Owner = item.Owner,
                Resource = item.Resource,
                FreeAtFrame = -1,
            });
        }
    }
}
