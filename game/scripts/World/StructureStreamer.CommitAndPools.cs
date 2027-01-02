using System;
using System.Buffers;
using System.Buffers.Binary;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Threading;
using Godot;
using FileAccess = Godot.FileAccess;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public sealed partial class StructureStreamer : Node3D
{
    private bool StepPartitionNetworkQuadrants(
        ref NetMesh source,
        ref NetMesh?[]? quadrants,
        ref float[]? minX,
        ref float[]? maxX,
        ref float[]? minZ,
        ref float[]? maxZ,
        ref int cursor,
        long start,
        double budgetMilliseconds)
    {
        if (source.Count < 3)
        {
            return true;
        }

        const int PartitionVerticesPerStep = 8_192 * 3;
        int count = source.Count;
        if (quadrants is null || minX is null)
        {
            quadrants ??= new NetMesh?[4];
            minX = new[] { float.MaxValue, float.MaxValue, float.MaxValue, float.MaxValue };
            maxX = new[] { float.MinValue, float.MinValue, float.MinValue, float.MinValue };
            minZ = new[] { float.MaxValue, float.MaxValue, float.MaxValue, float.MaxValue };
            maxZ = new[] { float.MinValue, float.MinValue, float.MinValue, float.MinValue };
            cursor = 0;
            ReadOnlySpan<Vector3> verts = System.Runtime.InteropServices.CollectionsMarshal.AsSpan(source.Vertices);
            Span<int> quadVerts = stackalloc int[4];
            for (int i = 0; i + 2 < count; i += 3)
            {
                Vector3 v0 = verts[i], v1 = verts[i + 1], v2 = verts[i + 2];
                float cx = (v0.X + v1.X + v2.X) * (1.0f / 3.0f);
                float cz = (v0.Z + v1.Z + v2.Z) * (1.0f / 3.0f);
                int q = (cx >= 0.0f ? 1 : 0) | (cz >= 0.0f ? 2 : 0);
                quadVerts[q] += 3;
            }
            for (int q = 0; q < 4; q++)
            {
                if (quadVerts[q] > 0)
                {
                    if (quadrants[q] is { } rented)
                    {
                        rented.EnsureCapacity(quadVerts[q]);
                    }
                    else
                    {
                        quadrants[q] = RentNetMesh(quadVerts[q]);
                    }
                }
            }
        }

        if (cursor < count)
        {
            int estimatedPerQuad = Math.Max(4_096, count / 4);
            while (cursor < count)
            {
                int end = Math.Min(count, cursor + PartitionVerticesPerStep);
                PartitionQuadrantsChunk(
                    source.Vertices, source.Uv, source.Uv2, source.Colors,
                    cursor, end,
                    quadrants, minX!, maxX!, minZ!, maxZ!, estimatedPerQuad);
                cursor = end;
                if (cursor < count && Elapsed(start) >= budgetMilliseconds)
                {
                    return false;
                }
            }

            ReturnNetMesh(source);
            source = EmptyNetMesh;
        }

        return true;
    }

    private void QueueNetworkQuadrants(
        Job job,
        NetMesh?[]? quadrants,
        float[]? minX,
        float[]? maxX,
        float[]? minZ,
        float[]? maxZ,
        string prefix,
        Material material,
        Vector4 networkFade,
        GlobeGeodesy.Unit? networkAnchor,
        double centreEast,
        double centreNorth,
        float agl,
        OpaqueMaterialKind opaqueKind)
    {
        if (quadrants is null)
        {
            return;
        }

        for (int q = 0; q < 4; q++)
        {
            if (quadrants[q] is not { } qMesh || qMesh.Count < 3)
            {
                continue;
            }

            job.QuadrantMeshes!.Add(qMesh);
            quadrants[q] = null;
            float spanX = MathF.Max(0.0f, maxX![q] - minX![q]);
            float spanZ = MathF.Max(0.0f, maxZ![q] - minZ![q]);
            float maxSide = MathF.Max(spanX, spanZ);
            float halfDiag = 0.5f * MathF.Sqrt(spanX * spanX + spanZ * spanZ);
            double quadCenterEast = centreEast + 0.5 * (minX[q] + maxX[q]);
            double quadCenterNorth = centreNorth - 0.5 * (minZ[q] + maxZ[q]);
            float quadRangeEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(
                EffectiveFarFadeEnd, maxSide, agl);
            QueueMeshUploads(job, qMesh.Vertices, qMesh.Uv, qMesh.Uv2, qMesh.Colors,
                $"{prefix}{q}", material, networkFade, false,
                0.0f, quadRangeEnd, true, VisibilityGroup.BlockNetwork,
                networkAnchor, centreEast, centreNorth, maxSide, 0.0f,
                quadCenterEast, quadCenterNorth, halfDiag, opaquePalette: null, opaqueKind);
        }
    }

    private void PartitionQuadrantsChunk(
        List<Vector3> srcVerts,
        List<Vector2> srcUv,
        List<Vector2> srcUv2,
        List<Color> srcColors,
        int from,
        int to,
        NetMesh?[] outMeshes,
        float[] minX,
        float[] maxX,
        float[] minZ,
        float[] maxZ,
        int estimatedPerQuad)
    {
        ReadOnlySpan<Vector3> vSpan = System.Runtime.InteropServices.CollectionsMarshal.AsSpan(srcVerts);
        ReadOnlySpan<Vector2> uvSpan = System.Runtime.InteropServices.CollectionsMarshal.AsSpan(srcUv);
        ReadOnlySpan<Vector2> uv2Span = System.Runtime.InteropServices.CollectionsMarshal.AsSpan(srcUv2);
        ReadOnlySpan<Color> cSpan = System.Runtime.InteropServices.CollectionsMarshal.AsSpan(srcColors);

        for (int i = from; i + 2 < to; i += 3)
        {
            Vector3 v0 = vSpan[i];
            Vector3 v1 = vSpan[i + 1];
            Vector3 v2 = vSpan[i + 2];
            float cx = (v0.X + v1.X + v2.X) * (1.0f / 3.0f);
            float cz = (v0.Z + v1.Z + v2.Z) * (1.0f / 3.0f);
            int q = (cx >= 0.0f ? 1 : 0) | (cz >= 0.0f ? 2 : 0);
            NetMesh dst = outMeshes[q] ??= RentNetMesh(estimatedPerQuad);

            dst.Vertices.Add(v0);
            dst.Vertices.Add(v1);
            dst.Vertices.Add(v2);
            dst.Uv.Add(uvSpan[i]);
            dst.Uv.Add(uvSpan[i + 1]);
            dst.Uv.Add(uvSpan[i + 2]);
            dst.Uv2.Add(uv2Span[i]);
            dst.Uv2.Add(uv2Span[i + 1]);
            dst.Uv2.Add(uv2Span[i + 2]);
            dst.Colors.Add(cSpan[i]);
            dst.Colors.Add(cSpan[i + 1]);
            dst.Colors.Add(cSpan[i + 2]);

            float triMinX = MathF.Min(v0.X, MathF.Min(v1.X, v2.X));
            float triMaxX = MathF.Max(v0.X, MathF.Max(v1.X, v2.X));
            float triMinZ = MathF.Min(v0.Z, MathF.Min(v1.Z, v2.Z));
            float triMaxZ = MathF.Max(v0.Z, MathF.Max(v1.Z, v2.Z));
            if (triMinX < minX[q]) minX[q] = triMinX;
            if (triMaxX > maxX[q]) maxX[q] = triMaxX;
            if (triMinZ < minZ[q]) minZ[q] = triMinZ;
            if (triMaxZ > maxZ[q]) maxZ[q] = triMaxZ;
        }
    }

    /// <summary>
    /// Creates one hidden mesh surface per ≤ <see cref="MaxVerticesPerSurface"/>
    /// vertices and patches it with ≤ <see cref="MaxVerticesPerUpload"/>-vertex
    /// region updates over later frames, then shows the single instance. Raw
    /// zero-filled buffers are used so positions and the interleaved colour/UV
    /// attribute buffer stay separate and can both be written by byte offset; the
    /// AABB is computed from the real vertices (a zero-filled surface has none)
    /// in a step of its own, before the allocation.
    /// </summary>
    private void QueueMeshUploads(Job job, List<Vector3> vertices, List<Vector2> uv,
        List<Vector2> uv2, List<Color> colors, string name, Material material, Vector4 fade,
        bool shadows, float rangeBegin, float rangeEnd, bool network, VisibilityGroup visibilityGroup,
        GlobeGeodesy.Unit? anchor, double east, double north, float rangeSizeMeters, float beginHalfDiagMeters,
        double opaqueCenterEast, double opaqueCenterNorth, float opaqueHalfDiagMeters,
        PaletteSet? opaquePalette, OpaqueMaterialKind opaqueKind)
    {
        if (job.PrebuiltSurfaces is { } prebuiltMap
            && prebuiltMap.TryGetValue(vertices, out ImmediateSurfaceData[]? prebuilt))
        {
            List<Action> prebuiltSteps = job.CommitSteps!;
            for (int s = 0; s < prebuilt.Length; s++)
            {
                ImmediateSurfaceData surf = prebuilt[s];
                string surfaceName = s == 0 ? name : $"{name}_{s}";
                int count = surf.VertexCount;
                job.GeometryInstances++;
                if (network)
                {
                    job.TrianglesNetwork += count / 3;
                }
                else
                {
                    job.TrianglesBaked += count / 3;
                }

                job.Bytes += count * 44L;
                prebuiltSteps.Add(() =>
                {
                    var mesh = new ArrayMesh();
                    MeshRelease.AddRawSurface(
                        mesh, _surfaceFormat, surf.VertexBytes, surf.AttributeBytes, count, surf.Bounds);
                    mesh.CustomAabb = surf.Bounds;
                    bool startOpaque = opaqueKind != OpaqueMaterialKind.None
                        && IsNodeStrictlyOpaque(visibilityGroup, opaqueCenterEast, opaqueCenterNorth,
                            opaqueHalfDiagMeters, _currentAgl);
                    Material effectiveMaterial = startOpaque
                        ? (ResolveMaterial(opaquePalette, opaqueKind, opaque: true) ?? material)
                        : material;
                    var instance = new MeshInstance3D
                    {
                        Name = surfaceName,
                        Layers = job.Decoded.Request.Kind == Kind.Block ? BlockLayer : VisualLayer,
                        Mesh = mesh,
                        MaterialOverride = effectiveMaterial,
                        CastShadow = shadows
                            ? GeometryInstance3D.ShadowCastingSetting.On
                            : GeometryInstance3D.ShadowCastingSetting.Off,
                        GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                        VisibilityRangeBegin = rangeBegin,
                        VisibilityRangeEnd = rangeEnd,
                        VisibilityRangeEndMargin = 200.0f,
                        Visible = true,
                    };
                    instance.SetInstanceShaderParameter(ParamFade, fade);
                    if (!network && job.Decoded.Request.Kind == Kind.Block)
                    {
                        instance.SetInstanceShaderParameter(ParamMergedBlock, true);
                        job.BlockMeshInstances?.Add(instance);
                    }
                    if (!network && job.Decoded.Request.Kind == Kind.Cell && job.ExtrudedInstances is not null)
                    {
                        job.ExtrudedInstances.Add(instance);
                    }
                    job.TrackedGeometries.Add(new TrackedGeometry(
                        instance, visibilityGroup, rangeSizeMeters, beginHalfDiagMeters,
                        opaqueCenterEast, opaqueCenterNorth, opaqueHalfDiagMeters,
                        opaquePalette, opaqueKind, startOpaque));
                    job.Node!.AddChild(instance);
                });
            }

            return;
        }

        int surfaceIndex = 0;
        for (int surfaceStart = 0; surfaceStart < vertices.Count;
             surfaceStart += MaxVerticesPerSurface)
        {
            int from = surfaceStart;
            int count = Math.Min(MaxVerticesPerSurface, vertices.Count - surfaceStart);
            string surfaceName = surfaceIndex == 0 ? name : $"{name}_{surfaceIndex}";
            surfaceIndex++;
            job.GeometryInstances++;
            if (network)
            {
                job.TrianglesNetwork += count / 3;
            }
            else
            {
                job.TrianglesBaked += count / 3;
            }

            job.Bytes += count * 44L;
            ArrayMesh? mesh = null;
            MeshInstance3D? instance = null;
            Aabb aabb = default;
            List<Action> steps = job.CommitSteps!;

            if (Globe is { } globe && anchor is { } unit)
            {
                const int projectionSlice = 1024;
                for (int i = from; i < from + count; i += projectionSlice)
                {
                    int first = i, length = Math.Min(projectionSlice, from + count - i);
                    steps.Add(() => ProjectOnGlobe(globe, east, north, unit.Basis,
                        System.Runtime.InteropServices.CollectionsMarshal.AsSpan(vertices).Slice(first, length),
                        scale: unit.MetresPerGridMetre));
                }
            }

            // The bounds scan is its own step: it is the second most expensive
            // part of the old allocation step, and the budget check after it
            // lets the allocation own a fresh frame when the scan overruns.
            steps.Add(() => aabb = SurfaceBounds(vertices, from, count));

            // One frame allocates the surface; the zero data is never rendered
            // because the instance stays hidden until every slice is patched.
            steps.Add(() =>
            {
                mesh = new ArrayMesh();
                MeshRelease.AddRawSurface(
                    mesh, _surfaceFormat,
                    count == MaxVerticesPerSurface
                        ? (Variant)(_zeroVertexBytes ??= new byte[MaxVerticesPerSurface * _vertexStride])
                        : (Variant)ZeroBytes(count * _vertexStride),
                    count == MaxVerticesPerSurface
                        ? (Variant)(_zeroAttributeBytes ??= new byte[MaxVerticesPerSurface * _attributeStride])
                        : (Variant)ZeroBytes(count * _attributeStride),
                    count, aabb);
                mesh.CustomAabb = aabb;
                bool startOpaque = opaqueKind != OpaqueMaterialKind.None
                    && IsNodeStrictlyOpaque(visibilityGroup, opaqueCenterEast, opaqueCenterNorth,
                        opaqueHalfDiagMeters, _currentAgl);
                Material effectiveMaterial = startOpaque
                    ? (ResolveMaterial(opaquePalette, opaqueKind, opaque: true) ?? material)
                    : material;
                instance = new MeshInstance3D
                {
                    Name = surfaceName,
                    Layers = job.Decoded.Request.Kind == Kind.Block ? BlockLayer : VisualLayer,
                    Mesh = mesh,
                    MaterialOverride = effectiveMaterial,
                    CastShadow = shadows
                        ? GeometryInstance3D.ShadowCastingSetting.On
                        : GeometryInstance3D.ShadowCastingSetting.Off,
                    GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                    VisibilityRangeBegin = rangeBegin,
                    VisibilityRangeEnd = rangeEnd,
                    VisibilityRangeEndMargin = 200.0f,
                    Visible = false,
                };
                instance.SetInstanceShaderParameter(ParamFade, fade);
                if (!network && job.Decoded.Request.Kind == Kind.Block)
                {
                    instance.SetInstanceShaderParameter(ParamMergedBlock, true);
                    job.BlockMeshInstances?.Add(instance);
                }
                if (!network && job.Decoded.Request.Kind == Kind.Cell && job.ExtrudedInstances is not null)
                    job.ExtrudedInstances.Add(instance);
                job.TrackedGeometries.Add(new TrackedGeometry(
                    instance, visibilityGroup, rangeSizeMeters, beginHalfDiagMeters,
                    opaqueCenterEast, opaqueCenterNorth, opaqueHalfDiagMeters,
                    opaquePalette, opaqueKind, startOpaque));
                job.Node!.AddChild(instance);
            });

            for (int start = 0; start < count; start += MaxVerticesPerUpload)
            {
                int sliceStart = start;
                int sliceCount = Math.Min(MaxVerticesPerUpload, count - start);
                steps.Add(() =>
                {
                    // Full-slice buffers, so every slice (the short last one of a surface
                    // included) rents the same two arrays; the span overloads upload only
                    // the filled part. An exact-length buffer per slice never recycled.
                    byte[] vertexData = RentBuffer(MaxVerticesPerUpload * _vertexStride);
                    byte[] attributeData = RentBuffer(MaxVerticesPerUpload * _attributeStride);
                    EncodeVertices(vertices, from + sliceStart, sliceCount, vertexData);
                    EncodeAttributes(uv, uv2, colors, from + sliceStart, sliceCount, attributeData);
                    RenderingServer.MeshSurfaceUpdateVertexRegion(mesh!.GetRid(), 0,
                        sliceStart * _vertexStride, vertexData.AsSpan(0, sliceCount * _vertexStride));
                    RenderingServer.MeshSurfaceUpdateAttributeRegion(mesh!.GetRid(), 0,
                        sliceStart * _attributeStride, attributeData.AsSpan(0, sliceCount * _attributeStride));
                    ReturnBuffer(vertexData);
                    ReturnBuffer(attributeData);
                });
            }

            steps.Add(() => instance!.Visible = true);
        }
    }

    /// <summary>
    /// Resolves the raw surface layout once: the same format the old
    /// <c>AddSurfaceFromArrays</c> path produced (positions, RGBA8 colour,
    /// float32 UV/UV2), plus the explicit current-version flag required by
    /// <c>MeshAddSurface</c>.
    /// </summary>
    private void InitSurfaceLayout()
    {
        _surfaceFormat = RenderingServer.ArrayFormat.FormatVertex
            | RenderingServer.ArrayFormat.FormatColor
            | RenderingServer.ArrayFormat.FormatTexUV
            | RenderingServer.ArrayFormat.FormatTexUV2
            | RenderingServer.ArrayFormat.FlagFormatCurrentVersion;
        _vertexStride = (int)RenderingServer.MeshSurfaceGetFormatVertexStride(_surfaceFormat, 0);
        _attributeStride = (int)RenderingServer.MeshSurfaceGetFormatAttributeStride(
            _surfaceFormat, 0);
        _colourOffset = (int)RenderingServer.MeshSurfaceGetFormatOffset(
            _surfaceFormat, 0, (int)Mesh.ArrayType.Color);
        _uvOffset = (int)RenderingServer.MeshSurfaceGetFormatOffset(
            _surfaceFormat, 0, (int)Mesh.ArrayType.TexUV);
        _uv2Offset = (int)RenderingServer.MeshSurfaceGetFormatOffset(
            _surfaceFormat, 0, (int)Mesh.ArrayType.TexUV2);
        if (_vertexStride != 12 || _attributeStride != 20 || _colourOffset != 0
            || _uvOffset != 4 || _uv2Offset != 12)
        {
            GD.PushError($"Structures: unexpected surface layout (vertex {_vertexStride}, "
                         + $"attribute {_attributeStride}, colour {_colourOffset}, "
                         + $"uv {_uvOffset}, uv2 {_uv2Offset}); geometry may be corrupted");
        }

        // Pre-allocate the shared zero-upload and slice staging buffers before
        // CompactHeapForFlight() so the first async streamed cell never pays a
        // 1.92 MiB LOH allocation in flight when immediate spawn uses PrebuiltSurfaces.
        int maxStride = Math.Max(_vertexStride, _attributeStride);
        if (maxStride > 0)
        {
            _zeroBytes ??= new byte[MaxVerticesPerSurface * maxStride];
            _zeroVertexBytes ??= new byte[MaxVerticesPerSurface * _vertexStride];
            _zeroAttributeBytes ??= new byte[MaxVerticesPerSurface * _attributeStride];
            ReturnBuffer(new byte[MaxVerticesPerUpload * _vertexStride]);
            ReturnBuffer(new byte[MaxVerticesPerUpload * _attributeStride]);
        }
    }

    private static Aabb SurfaceBounds(List<Vector3> vertices, int from, int count)
    {
        Vector3 min = vertices[from], max = min;
        for (int i = 1; i < count; i++)
        {
            Vector3 v = vertices[from + i];
            min = new Vector3(MathF.Min(min.X, v.X), MathF.Min(min.Y, v.Y),
                MathF.Min(min.Z, v.Z));
            max = new Vector3(MathF.Max(max.X, v.X), MathF.Max(max.Y, v.Y),
                MathF.Max(max.Z, v.Z));
        }

        return new Aabb(min, max - min);
    }

    /// <summary>Positions in the renderer's vertex buffer layout (3×float32).</summary>
    private void EncodeVertices(List<Vector3> vertices, int from, int count, byte[] bytes)
    {
        Span<byte> span = bytes;
        for (int i = 0; i < count; i++)
        {
            Vector3 v = vertices[from + i];
            int offset = i * _vertexStride;
            BinaryPrimitives.WriteSingleLittleEndian(span[offset..], v.X);
            BinaryPrimitives.WriteSingleLittleEndian(span[(offset + 4)..], v.Y);
            BinaryPrimitives.WriteSingleLittleEndian(span[(offset + 8)..], v.Z);
        }
    }

    /// <summary>
    /// Colour (RGBA8, same truncation as the engine), UV and UV2 (float32) in the
    /// renderer's interleaved attribute buffer layout.
    /// </summary>
    private void EncodeAttributes(List<Vector2> uv, List<Vector2> uv2,
        List<Color> colors, int from, int count, byte[] bytes)
    {
        Span<byte> span = bytes;
        for (int i = 0; i < count; i++)
        {
            int offset = i * _attributeStride;
            Color colour = colors[from + i];
            int c = offset + _colourOffset;
            span[c + 0] = (byte)Math.Clamp(colour.R * 255.0, 0.0, 255.0);
            span[c + 1] = (byte)Math.Clamp(colour.G * 255.0, 0.0, 255.0);
            span[c + 2] = (byte)Math.Clamp(colour.B * 255.0, 0.0, 255.0);
            span[c + 3] = (byte)Math.Clamp(colour.A * 255.0, 0.0, 255.0);
            Vector2 a = uv[from + i], b = uv2[from + i];
            BinaryPrimitives.WriteSingleLittleEndian(span[(offset + _uvOffset)..], a.X);
            BinaryPrimitives.WriteSingleLittleEndian(span[(offset + _uvOffset + 4)..], a.Y);
            BinaryPrimitives.WriteSingleLittleEndian(span[(offset + _uv2Offset)..], b.X);
            BinaryPrimitives.WriteSingleLittleEndian(span[(offset + _uv2Offset + 4)..], b.Y);
        }
    }

    /// <summary>
    /// Exact-length buffer from the recycling pool. Length must match because the
    /// rendering API infers the write size from <c>byte[].Length</c>.
    /// </summary>
    private byte[] RentBuffer(int length)
    {
        if (_bufferPool.TryGetValue(length, out Stack<byte[]>? free) && free.Count > 0)
        {
            byte[] buffer = free.Pop();
            _pooledBufferBytes -= buffer.Length;
            return buffer;
        }

        return new byte[length];
    }

    /// <summary>
    /// All-zero placeholder data for a new surface. The engine copies it and nothing writes
    /// to it, so one array serves every surface; a fresh exact-length array per surface
    /// (up to 3 MB) never recycled.
    /// </summary>
    private Span<byte> ZeroBytes(int length)
    {
        _zeroBytes ??= new byte[MaxVerticesPerSurface * Math.Max(_vertexStride, _attributeStride)];
        return _zeroBytes.AsSpan(0, length);
    }

    private void ReturnBuffer(byte[] buffer)
    {
        if (buffer.Length < MinPooledBufferBytes)
        {
            return;
        }

        if (!_bufferPool.TryGetValue(buffer.Length, out Stack<byte[]>? free))
        {
            if (_pooledBufferBytes + buffer.Length > PooledBufferBytes)
            {
                return;
            }

            free = new Stack<byte[]>(2);
            _bufferPool[buffer.Length] = free;
        }

        if (free.Count >= MaxPooledPerSize
            || _pooledBufferBytes + buffer.Length > PooledBufferBytes)
        {
            return;
        }

        free.Push(buffer);
        _pooledBufferBytes += buffer.Length;
    }

    private void FinishCommit(Job job, double centreEast, double centreNorth)
    {
        Request request = job.Decoded.Request;
        bool block = request.Kind == Kind.Block;
        if (!_resident.TryGetValue(job.Key, out Resident? resident))
        {
            resident = new Resident
            {
                Node = job.Node!,
                Kind = request.Kind,
                Centre = new Vector2((float)centreEast, (float)centreNorth),
                BridgeIds = job.BridgeIds,
                NearDetailActive = !block && job.StartedNear,
            };
            _resident[job.Key] = resident;
            _buildNodes.Remove(job.Key);
            if (block)
            {
                ResidentBlocks++;
            }
            else
            {
                ResidentCells++;
            }
        }

        // A border cell has one job per owning region; they all add their
        // geometry to the same node and are counted together.
        resident.Instances += job.Instances;
        resident.GeometryInstances += job.GeometryInstances;
        resident.TrianglesInstanced += job.TrianglesInstanced;
        resident.TrianglesBaked += job.TrianglesBaked;
        resident.TrianglesNetwork += job.TrianglesNetwork;
        resident.Bytes += job.Bytes;
        if (job.TrackedGeometries.Count > 0)
        {
            ApplyVisibilityToGeometries(job.TrackedGeometries, updateFadeAndBegin: true);
            double focusE = double.IsNaN(_focusEast) ? centreEast : _focusEast;
            double focusN = double.IsNaN(_focusNorth) ? centreNorth : _focusNorth;
            UpdateOpaqueMaterialsForGeometries(
                job.TrackedGeometries, resident, focusE, focusN, _currentAgl);
            resident.TrackedGeometries.AddRange(job.TrackedGeometries);
            job.TrackedGeometries.Clear();
        }
        ResidentInstances += job.Instances;
        ResidentGeometryInstances += job.GeometryInstances;
        ResidentTrianglesInstanced += job.TrianglesInstanced;
        ResidentTrianglesBaked += job.TrianglesBaked;
        ResidentTrianglesNetwork += job.TrianglesNetwork;
        if (job.Decoded.RoadsideBlock is { } rBlock)
        {
            if (!_roadsideBlocks.TryGetValue(job.Key, out List<RoadsideBlockData>? list))
            {
                list = new List<RoadsideBlockData>(1);
                _roadsideBlocks[job.Key] = list;
            }

            list.Add(rBlock);
            if (Math.Sqrt((centreEast - _focusEast) * (centreEast - _focusEast)
                    + (centreNorth - _focusNorth) * (centreNorth - _focusNorth)) <= 13_000.0)
            {
                RoadsideRevision++;
            }
        }

        if (job.Decoded.RoadsideCell is { } rCell)
        {
            if (!_roadsideCells.TryGetValue(job.Key, out List<RoadsideExclusionIndex>? list))
            {
                list = new List<RoadsideExclusionIndex>(1);
                _roadsideCells[job.Key] = list;
            }

            list.Add(rCell);
            if (Math.Sqrt((centreEast - _focusEast) * (centreEast - _focusEast)
                    + (centreNorth - _focusNorth) * (centreNorth - _focusNorth)) <= 8_000.0)
            {
                RoadsideRevision++;
            }
        }

        if (!block)
        {
            if (job.CellRoofInstances is { } cellRoofs)
            {
                resident.CellRoofInstances ??= new List<ResidentCellRoof>?[StructureCell.RoofCount];
                for (int r = 0; r < StructureCell.RoofCount; r++)
                {
                    if (cellRoofs[r] is { } inst)
                    {
                        (resident.CellRoofInstances[r] ??= new List<ResidentCellRoof>(1)).Add(
                            new ResidentCellRoof(inst, job.Buffers[r], job.Filled[r], job.CellRoofAabbs![r]));
                    }
                }
            }
            if (job.FurnitureBuffers is not null && job.FurnitureFilled is not null && job.FurnitureInstances is not null)
            {
                resident.FurnitureBatches ??= new List<ResidentFurnitureBatch>(1);
                resident.FurnitureBatches.Add(new ResidentFurnitureBatch
                {
                    Palette = PaletteOf(request),
                    Buffers = job.FurnitureBuffers,
                    Counts = job.FurnitureFilled,
                    Instances = job.FurnitureInstances,
                });
            }

            _groundMaskCache?.Plans.AddCell(request.X, request.Y, job.Decoded.Data);
            if (job.Decoded.GroundMaskMips is { } gmMips)
            {
                _groundMaskCache?.CommitCellMask(request.X, request.Y, gmMips);
                _groundMaskCache?.ReturnMipBuffer(gmMips);
                job.Decoded.GroundMaskMips = null;
            }
            if (job.RawRecords is not null)
            {
                var batch = new CellGeometryBatch
                {
                    CellX = request.X,
                    CellY = request.Y,
                    Palette = PaletteOf(request),
                    Fade = job.CommitFade,
                    RangeEnd = job.CommitRangeEnd,
                    RoofInstances = job.RoofInstances!,
                    RoofBuffers = job.Buffers,
                    RoofCounts = job.Filled,
                    FurnitureInstances = job.FurnitureInstances,
                    FurnitureBuffers = job.FurnitureBuffers,
                    FurnitureParentRecords = job.FurnitureParentRecords,
                    RawRecords = job.RawRecords,
                    ExtrudedInstances = job.ExtrudedInstances is { Count: > 0 }
                        ? job.ExtrudedInstances.ToArray()
                        : Array.Empty<MeshInstance3D>(),
                    ExtrudedUv = job.ExtrudedSlices is { Count: > 0 } ? job.Uv : null,
                    ExtrudedUv2 = job.ExtrudedSlices is { Count: > 0 } ? job.Uv2 : null,
                    ExtrudedColors = job.ExtrudedSlices is { Count: > 0 } ? job.Colors : null,
                    ExtrudedSlices = job.ExtrudedSlices is { Count: > 0 }
                        ? job.ExtrudedSlices.ToArray()
                        : Array.Empty<ResidentExtrudedSlice>(),
                };

                if (job.InitialHasDamage)
                {
                    var index = new StructureCellDamageIndex(batch.RawRecords, batch.ExtrudedSlices)
                    {
                        AppliedRevision = job.InitialRevision,
                        AppliedRazedMask = job.InitialRazedMask,
                    };
                    if (job.InitialStates is not null)
                    {
                        foreach (var st in job.InitialStates)
                        {
                            if (st.IsExtruded)
                            {
                                index.SetExtrudedState(st.ItemIndex, st.Stage, st.Scorch, st.Kind, st.OverlaySlot);
                            }
                            else
                            {
                                index.SetRecordState(st.ItemIndex, st.Stage, st.Scorch, st.Kind, st.OverlaySlot);
                            }
                        }
                    }
                    if (job.InitialOverlayLayers is not null)
                    {
                        Array.Copy(job.InitialOverlayLayers, batch.Overlays, 4);
                    }
                    batch.DamageIndex = index;
                }

                resident.Batches ??= new List<CellGeometryBatch>(1);
                resident.Batches.Add(batch);

                if (_visualProof && request.X == 0 && request.Y == -3 && _destructionState is not null)
                {
                    ApplyVisualProofPattern(job.Decoded.Data!, request.X, request.Y);
                }
                else if (_destructionState is not null
                    && (_destructionState.GetCellRevision(request.X, request.Y) != batch.AppliedRevision
                        || !_destructionState.GetRazedMask(request.X, request.Y).Equals(batch.AppliedRazedMask)))
                {
                    EnqueueDirtyCell(request.X, request.Y, job.Key);
                }

                if (_destructionState is not null || _destructionSync is not null)
                {
                    StructureBlockDamageMask.CellToBlock(request.X, request.Y, out int bx, out int by, out _, out _);
                    long bKey = Key(Kind.Block, bx, by);
                    if (_resident.ContainsKey(bKey) && HasAnyBlockDamage(bx, by))
                    {
                        EnqueueDirtyBlock(bx, by, bKey);
                    }
                }
            }

            UpdateShadows();
            bool wantNearNow = IsCellInNearDetailRange(request.X, request.Y);
            if (wantNearNow != resident.NearDetailActive || wantNearNow != job.StartedNear)
            {
                resident.NearDetailActive = wantNearNow;
                Vector4 furnFade = CurrentFurnitureFade();
                float furnRangeEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(
                    (float)Math.Max(EffectiveNearDetailRadius, 400.0), (float)_cellSize, _currentAgl);
                ApplyResidentNearDetail(resident, wantNearNow, furnFade, furnRangeEnd);
            }
        }
        else if (job.BlockMeshInstances is not null && job.BlockTowers is not null)
        {
            var blockBatch = new BlockGeometryBatch
            {
                BlockX = request.X,
                BlockY = request.Y,
                Palette = PaletteOf(request),
                RoofInstances = job.RoofInstances!,
                RoofBuffers = job.Buffers,
                BlockMeshInstances = job.BlockMeshInstances,
                Towers = job.BlockTowers,
            };
            resident.BlockBatches ??= new List<BlockGeometryBatch>(1);
            resident.BlockBatches.Add(blockBatch);

            if (HasAnyBlockDamage(request.X, request.Y))
            {
                EnqueueDirtyBlock(request.X, request.Y, job.Key);
            }
        }

        bool retainExtrudedAttrs = !block && job.RawRecords is not null && job.ExtrudedSlices is { Count: > 0 };
        ReturnJobBuffers(job, retainExtrudedAttrs);
    }

    private static int RoundPoolCapacity(int capacity)
    {
        if (capacity <= 256)
        {
            return 256;
        }

        // Round both small and large capacities up to power-of-2 buckets so pooled
        // Lists/NetMeshes converge to stable sizes instead of reallocating LOH arrays
        // every time a subsequent dense city block requests a few thousand more vertices.
        uint rounded = System.Numerics.BitOperations.RoundUpToPowerOf2((uint)capacity);
        return rounded > int.MaxValue ? capacity : (int)rounded;
    }

    private List<Vector3> RentVec3(int capacity)
    {
        if (capacity <= 0)
        {
            return new List<Vector3>(0);
        }

        int target = RoundPoolCapacity(capacity);
        BoundedPool<List<Vector3>> pool = target <= SmallScratchPoolThreshold ? _smallVec3Pool : _largeVec3Pool;
        if (pool.TryRent(out List<Vector3>? list) && list is not null)
        {
            if (list.Capacity < target)
            {
                list.Capacity = target;
            }
            return list;
        }

        return new List<Vector3>(target);
    }

    private void ReturnVec3(List<Vector3> list)
    {
        if (ReferenceEquals(list, EmptyVec3))
        {
            return;
        }

        int cap = list.Capacity;
        list.Clear();
        if (cap == 0)
        {
            return;
        }

        (cap <= SmallScratchPoolThreshold ? _smallVec3Pool : _largeVec3Pool).Return(list);
    }

    private List<Vector2> RentVec2(int capacity)
    {
        if (capacity <= 0)
        {
            return new List<Vector2>(0);
        }

        int target = RoundPoolCapacity(capacity);
        BoundedPool<List<Vector2>> pool = target <= SmallScratchPoolThreshold ? _smallVec2Pool : _largeVec2Pool;
        if (pool.TryRent(out List<Vector2>? list) && list is not null)
        {
            if (list.Capacity < target)
            {
                list.Capacity = target;
            }
            return list;
        }

        return new List<Vector2>(target);
    }

    private void ReturnVec2(List<Vector2> list)
    {
        if (ReferenceEquals(list, EmptyVec2))
        {
            return;
        }

        int cap = list.Capacity;
        list.Clear();
        if (cap == 0)
        {
            return;
        }

        (cap <= SmallScratchPoolThreshold ? _smallVec2Pool : _largeVec2Pool).Return(list);
    }

    private List<Color> RentColor(int capacity)
    {
        if (capacity <= 0)
        {
            return new List<Color>(0);
        }

        int target = RoundPoolCapacity(capacity);
        BoundedPool<List<Color>> pool = target <= SmallScratchPoolThreshold ? _smallColorPool : _largeColorPool;
        if (pool.TryRent(out List<Color>? list) && list is not null)
        {
            if (list.Capacity < target)
            {
                list.Capacity = target;
            }
            return list;
        }

        return new List<Color>(target);
    }

    private void ReturnColor(List<Color> list)
    {
        if (ReferenceEquals(list, EmptyColor))
        {
            return;
        }

        int cap = list.Capacity;
        list.Clear();
        if (cap == 0)
        {
            return;
        }

        (cap <= SmallScratchPoolThreshold ? _smallColorPool : _largeColorPool).Return(list);
    }

    private NetMesh RentNetMesh(int capacity)
    {
        if (capacity <= 0)
        {
            return new NetMesh(0);
        }

        int target = RoundPoolCapacity(capacity);
        BoundedPool<NetMesh> pool = target <= SmallScratchPoolThreshold ? _smallNetMeshPool : _largeNetMeshPool;
        if (pool.TryRent(out NetMesh? mesh) && mesh is not null)
        {
            mesh.EnsureCapacity(target);
            return mesh;
        }

        return new NetMesh(target);
    }

    private void ReturnNetMesh(NetMesh mesh)
    {
        if (ReferenceEquals(mesh, EmptyNetMesh))
        {
            return;
        }

        int cap = mesh.Vertices.Capacity;
        mesh.Clear();
        if (cap == 0)
        {
            return;
        }

        (cap <= SmallScratchPoolThreshold ? _smallNetMeshPool : _largeNetMeshPool).Return(mesh);
    }

    private void ReturnDecodedWaterArrays(Decoded decoded)
    {
        if (decoded.RecordInWater is { } rw)
        {
            decoded.RecordInWater = null;
            ArrayPool<bool>.Shared.Return(rw);
        }

        if (decoded.MeshInWater is { } mw)
        {
            decoded.MeshInWater = null;
            ArrayPool<bool>.Shared.Return(mw);
        }

        if (decoded.ClusterInfo is { } ci)
        {
            decoded.ClusterInfo = null;
            ArrayPool<RecordClusterInfo>.Shared.Return(ci);
        }

        if (decoded.Furniture is { } furn)
        {
            decoded.Furniture = null;
            ReturnFurnitureList(furn);
        }
    }

    private void ReturnDecodedBuffers(Decoded decoded)
    {
        ReturnVec3(decoded.Vertices);
        ReturnVec2(decoded.Uv);
        ReturnVec2(decoded.Uv2);
        ReturnColor(decoded.Colors);
        ReturnNetMesh(decoded.Roads);
        ReturnNetMesh(decoded.Bridges);
        ReturnQuadrantMeshes(decoded.BlockQuadrants);
        ReturnQuadrantMeshes(decoded.BridgeQuadrants);
        ReturnQuadrantMeshes(decoded.RoadQuadrants);
        ReturnDecodedWaterArrays(decoded);
        if (decoded.GroundMaskMips is { } gmMips)
        {
            _groundMaskCache?.ReturnMipBuffer(gmMips);
            decoded.GroundMaskMips = null;
        }
    }

    private void ReturnJobBuffers(Job job, bool retainExtrudedAttrs)
    {
        job.PrebuiltSurfaces = null;
        ReturnDecodedWaterArrays(job.Decoded);
        if (job.Decoded.GroundMaskMips is { } gmJobMips)
        {
            _groundMaskCache?.ReturnMipBuffer(gmJobMips);
            job.Decoded.GroundMaskMips = null;
        }
        ReturnVec3(job.Vertices);
        job.Vertices = EmptyVec3;
        if (!retainExtrudedAttrs)
        {
            ReturnVec2(job.Uv);
            ReturnVec2(job.Uv2);
            ReturnColor(job.Colors);
        }
        job.Uv = EmptyVec2;
        job.Uv2 = EmptyVec2;
        job.Colors = EmptyColor;

        ReturnNetMesh(job.Roads);
        job.Roads = EmptyNetMesh;
        ReturnNetMesh(job.Bridges);
        job.Bridges = EmptyNetMesh;

        ReturnQuadrantMeshes(job.BlockQuadrants);
        ReturnQuadrantMeshes(job.RoadQuadrants);
        ReturnQuadrantMeshes(job.BridgeQuadrants);

        if (job.QuadrantMeshes is { } quads)
        {
            for (int i = 0; i < quads.Count; i++)
            {
                ReturnNetMesh(quads[i]);
            }
            quads.Clear();
        }
    }

    private void ReturnQuadrantMeshes(NetMesh?[]? quads)
    {
        if (quads is null)
        {
            return;
        }

        for (int q = 0; q < quads.Length; q++)
        {
            if (quads[q] is { } qMesh)
            {
                ReturnNetMesh(qMesh);
                quads[q] = null;
            }
        }
    }

}
