# 0174 — Shorter garbage collections in flight

**Status:** done
**Updated:** 2026-12-31
**Area:** performance, rendering, world streaming, tools

> **Related:** [spec 0173](0173-smooth-frames-offline-and-online.md), [ADR-0007](../adr/0007-csharp-runtime.md), [spec 0094](0094-allocation-hunt.md)

## Goal

The garbage collector stopped the game for 2-8 ms every few seconds. Make these stops rarer and shorter,
with the same picture, the same trees and the same physics.

## Cause

`tools/alloc_stacks.py` reads the allocation stacks that the .NET runtime records in a flight. Two causes:

1. **Many small objects.** Only objects below 85 KB fill Gen0, and every 4 MB of them start a collection. The
   large vertex arrays, suspected in spec 0173, do not count. Over London 11 of 26 MB came from one small list
   per grid bucket in the index that keeps roadside trees off houses and roads.
2. **Engine wrappers that wait for their finalizer.** Each C# `StringName`, `Variant` with an array, `Array`,
   `Dictionary` or engine object is tracked by the collector and by Godot. A long stop had 3,400 to 13,400 of
   them waiting, a short one below 400. They came from code that runs every frame: the three compositor effects
   (new `RenderData` and `RenderSceneData` wrappers per frame), two cockpit parameters named by a string
   literal, and default arguments of `AddSurfaceFromArrays` for each terrain tile. An aircraft that joins left
   up to 9,000 more, because its build read the name of each node several times.

Longer online flights (45 s) also showed a stop without a collection: 27-38 ms, a frame of up to 46 ms, when a player
or traffic aircraft of a new type came. `DamageDecals` read the skin with `Mesh.GetFaces`, which waits for the
graphics card at each part and builds a search tree.

## Solution

| Part | Change |
| --- | --- |
| `BucketTable<T>` | Items by grid bucket in three flat arrays, filled from memory that each thread keeps. Used for roadside trees and water tiles |
| `FrameWrappers` | The effects of a frame share the wrappers, and the next frame gives them back |
| `MeshRelease.AddSurface` | One shared empty list of blend shapes and one of detail levels for all streamed meshes |
| Parameter names | `static readonly StringName` in all code that runs per frame or per streamed tile, in the cockpits of the whole fleet |
| `NodeNames.NameText` | The aircraft build reads a node name once and gives the wrapper back |
| `DamageDecals` | The main thread lists the parts, whose surfaces the preload already has; a worker does the geometry |
| Worker | One road polish plan per thread; no closure object per frame for the mountain shadow |

## Results

Ryzen 7 9700X, RX 9070 XT, 3840 x 2160, `Ultra`, VSync off, old and new build in turn.

| Garbage collection | London, 4 x 20 s, before | after | Online, 4 x 45 s, before | after |
| --- | ---: | ---: | ---: | ---: |
| Collections a minute | 20.3 | 14.3 | 9.3 | 7.3 |
| Stopped a minute | 45.5 ms | 16.6 ms | 27.7 ms | 16.9 ms |
| Longest stop | 6.2 ms | 2.1 ms | 5.8 ms | 4.8 ms |
| Hitches with a collection | not counted | not counted | 4 | 1 |

- Frame rate and p99 are the same (London 104 a second and 11.4-11.6 ms, online 101-103 and 11.3 ms).
- Hitches without a collection: 3 after, 5 before, from the same folder. Flights from two folders had shown more of them
  with the new build; that did not repeat, so compare builds in one folder, with only the program files swapped.
- First aircraft of a type: 2-4 ms in place of 27-38 ms, seldom 9-19 ms while the world still loads. The frame of 46 ms
  did not come back in three flights of 45 s.
- A type that is not in the local mesh cache (spec 0112) still costs about 15 frames of 15-22 ms. The menu fills that
  cache; the test flights skip the menu.

## Checks

- Tree planner, old against new code, on 960 real tiles of eight maps: 821,480 candidate trees and the answers at
  384,000 points are identical. It allocates a quarter of the memory.
- Damage marks and frame stubs of all 47 aircraft: bit for bit the same as with `Mesh.GetFaces`.
- Pictures over London, at Monte Cassino and online: the same mean colour (London and online to 0.03 of 255; the
  third flight ends inside a moving cloud).
- Exit messages about leaked engine objects: 8 instead of 37.

## Remaining work

None planned. A stop of 1-2 ms stays, online up to 5 ms after an aircraft was built; most likely it comes from the 34,000 to 50,000 engine handles that a loaded
world holds.
