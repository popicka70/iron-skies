using System;
using System.Collections.Concurrent;
using System.Numerics;
using System.Threading;
using System.Threading.Tasks;
using Godot;

namespace IronSkies.Game.World;

/// <summary>
/// Sends a large picture to the graphics card in slices, one a frame. The card waits for every upload of a
/// frame before it draws, so the 85 MB of one 4096 x 4096 ground photograph made one frame 9 ms longer, on
/// whichever thread the upload was started. A slice of 4 MB costs about 0.4 ms.
/// </summary>
internal static partial class SlicedTexture
{
    private const int SliceBytes = 4 * 1024 * 1024;

    // No frame for this long: a loading screen or the end of the flight. The picture then goes up in one piece.
    private const int FrameTimeoutMs = 2_000;

    /// <summary>A texture that owns its memory on the card, unlike the plain <see cref="Texture2Drd"/>.</summary>
    private sealed partial class OwnedTexture : Texture2Drd
    {
        private Rid _memory;

        internal void Own(Rid memory)
        {
            _memory = memory;
            TextureRdRid = memory;
        }

        internal bool TryReleaseNative()
        {
            if (!IsInstanceValid(this))
            {
                return true;
            }

            if (GetReferenceCount() > 1)
            {
                return false;
            }

            base.Dispose(true);
            return true;
        }

        protected override void Dispose(bool disposing)
        {
            Rid memory = _memory;
            _memory = default;
            if (disposing)
            {
                if (memory.IsValid)
                {
                    // Do not call base.Dispose(true) while a ShaderMaterial or queued Node still
                    // holds a native reference: in Godot 4 C#, disposing a RefCounted subclass
                    // with refcount > 1 detaches the wrapper without dropping its native ref.
                    // Main-thread Step() disposes it once GetReferenceCount() == 1 and waits 6
                    // frames before freeing the GPU RID.
                    s_retirer.Enqueue(this, memory);
                }
                else
                {
                    base.Dispose(true);
                }

                return;
            }

            base.Dispose(false);
            if (memory.IsValid)
            {
                s_retirer.Enqueue(null, memory);
            }
        }
    }

    private sealed class Job
    {
        public int Width, Height, Levels;
        public Rid Target;
        public readonly TaskCompletionSource<Texture2D> Done = new(TaskCreationOptions.RunContinuationsAsynchronously);
    }

    /// <summary>One uploaded part of the picture. A null texture ends an abandoned job.</summary>
    private readonly record struct Slice(Job Job, Texture2D? Texture, int Row, int Level, bool Last);

    private static readonly ConcurrentQueue<Slice> s_uploaded = new();
    private static readonly DeferredTextureRetirer<OwnedTexture, Rid> s_retirer = new();
    private static readonly Func<OwnedTexture, bool> s_tryReleaseOwner = static owner => owner.TryReleaseNative();
    private static readonly Action<RenderingDevice, Rid> s_freeRid = FreeTextureRid;
    private static readonly SemaphoreSlim s_frame = new(0, 1);
    private static int s_mainThread = -1;
    private static bool s_supported;

    internal static int PendingRetiredCount => s_retirer.PendingCount;

    private static void FreeTextureRid(RenderingDevice device, Rid memory)
    {
        if (memory.IsValid)
        {
            device.FreeRid(memory);
            if (PerfTrace.Pacing)
            {
                GD.Print($"[texture] retired GPU texture freed (pending={s_retirer.PendingCount})");
            }
        }
    }

    /// <summary>Main thread on scene exit: frees any retired textures whose native owners are gone.</summary>
    internal static void FlushRetired()
    {
        RenderingDevice? device = RenderingServer.GetRenderingDevice();
        if (device is null)
        {
            return;
        }

        s_retirer.FlushDead(device, s_tryReleaseOwner, s_freeRid);
    }

    /// <summary>Main thread, once a frame: joins the slices that arrived and lets a worker send the next one.</summary>
    internal static void Step()
    {
        RenderingDevice? device = RenderingServer.GetRenderingDevice();
        s_mainThread = System.Environment.CurrentManagedThreadId;
        s_supported = device is not null;
        if (device is null)
        {
            return;
        }

        s_retirer.Step(device, s_tryReleaseOwner, s_freeRid);

        while (s_uploaded.TryDequeue(out Slice slice))
        {
            Join(device, in slice);
        }

        if (s_frame.CurrentCount == 0)
        {
            s_frame.Release();
        }
    }

    /// <summary>Waits on the main thread for a load that may be sending slices.</summary>
    internal static T Finish<T>(Task<T> load)
    {
        while (!load.IsCompleted)
        {
            Step();
            load.Wait(1);
        }

        return load.GetAwaiter().GetResult();
    }

    /// <summary>
    /// The texture of <paramref name="image"/> with mipmaps. On a worker this returns after some frames; on
    /// the main thread, for a small picture and without Vulkan it uploads at once. The image may be changed.
    /// </summary>
    internal static Texture2D Create(Image image, CancellationToken stop = default)
    {
        bool sliced = s_supported
            && System.Environment.CurrentManagedThreadId != s_mainThread
            && image.GetFormat() is Image.Format.Rgb8 or Image.Format.Rgba8
            && (long)image.GetWidth() * image.GetHeight() * 4 > SliceBytes;
        if (sliced && TrySend(image, stop) is { } texture)
        {
            return texture;
        }

        if (!image.HasMipmaps())
        {
            image.GenerateMipmaps();
        }

        return ImageTexture.CreateFromImage(image);
    }

    private static Texture2D? TrySend(Image image, CancellationToken stop)
    {
        if (image.HasMipmaps())
        {
            image.ClearMipmaps();
        }

        var job = new Job
        {
            Width = image.GetWidth(),
            Height = image.GetHeight(),
            Levels = BitOperations.Log2((uint)Math.Max(image.GetWidth(), image.GetHeight())) + 1,
        };
        Image level = image;
        try
        {
            int index = 0;
            for (; (long)level.GetWidth() * level.GetHeight() * 4 > SliceBytes; index++)
            {
                int width = level.GetWidth(), height = level.GetHeight();
                int rows = Math.Max(1, SliceBytes / (width * 4));
                for (int row = 0; row < height; row += rows)
                {
                    if (!WaitForFrame(stop))
                    {
                        s_uploaded.Enqueue(new Slice(job, null, 0, 0, Last: true));
                        return null;
                    }

                    using Image part = level.GetRegion(new Rect2I(0, row, width, Math.Min(rows, height - row)));
                    s_uploaded.Enqueue(new Slice(job, ImageTexture.CreateFromImage(part), row, index, Last: false));
                }

                Image half = level.GetRegion(new Rect2I(0, 0, width, height));
                half.ShrinkX2();
                if (!ReferenceEquals(level, image))
                {
                    level.Dispose();
                }

                level = half;
            }

            if (!WaitForFrame(stop))
            {
                s_uploaded.Enqueue(new Slice(job, null, 0, 0, Last: true));
                return null;
            }

            level.GenerateMipmaps();
            s_uploaded.Enqueue(new Slice(job, ImageTexture.CreateFromImage(level), 0, index, Last: true));
        }
        finally
        {
            if (!ReferenceEquals(level, image))
            {
                level.Dispose();
            }
        }

        return job.Done.Task.GetAwaiter().GetResult();
    }

    private static bool WaitForFrame(CancellationToken stop)
    {
        try
        {
            return s_frame.Wait(FrameTimeoutMs, stop);
        }
        catch (OperationCanceledException)
        {
            return false;
        }
    }

    private static void Join(RenderingDevice device, in Slice slice)
    {
        Job job = slice.Job;
        if (slice.Texture is null)
        {
            if (job.Target.IsValid)
            {
                s_retirer.Enqueue(null, job.Target);
            }

            return;
        }

        if (!job.Target.IsValid)
        {
            job.Target = CreateTarget(device, job);
        }

        Rid part = RenderingServer.TextureGetRdTexture(slice.Texture.GetRid());
        int width = slice.Texture.GetWidth(), height = slice.Texture.GetHeight();
        int levels = slice.Last ? job.Levels - slice.Level : 1;
        for (int i = 0; i < levels; i++)
        {
            device.TextureCopy(
                part, job.Target, Godot.Vector3.Zero, new Godot.Vector3(0.0f, slice.Row, 0.0f),
                new Godot.Vector3(Math.Max(1, width >> i), Math.Max(1, height >> i), 1.0f),
                (uint)i, (uint)(slice.Level + i), 0, 0);
        }

        slice.Texture.Dispose();
        if (slice.Last)
        {
            var texture = new OwnedTexture();
            texture.Own(job.Target);
            job.Done.SetResult(texture);
            if (PerfTrace.Pacing)
            {
                GD.Print($"[texture] {job.Width} x {job.Height} sent in slices");
            }
        }
    }

    private static Rid CreateTarget(RenderingDevice device, Job job)
    {
        using var format = new RDTextureFormat
        {
            Format = RenderingDevice.DataFormat.R8G8B8A8Unorm,
            Width = (uint)job.Width,
            Height = (uint)job.Height,
            Mipmaps = (uint)job.Levels,
            UsageBits = RenderingDevice.TextureUsageBits.SamplingBit
                | RenderingDevice.TextureUsageBits.CanCopyToBit
                | RenderingDevice.TextureUsageBits.CanCopyFromBit,
        };
        // The terrain shaders read the photographs as sRGB colour, other code as plain values.
        format.AddShareableFormat(RenderingDevice.DataFormat.R8G8B8A8Unorm);
        format.AddShareableFormat(RenderingDevice.DataFormat.R8G8B8A8Srgb);
        using var view = new RDTextureView();
        return device.TextureCreate(format, view);
    }
}
