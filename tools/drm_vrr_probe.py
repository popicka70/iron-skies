#!/usr/bin/env python3
"""Read-only DRM probe: is the display's variable refresh (VRR) capable and engaged? (spec 0038, L4)

Lists, for every connector and CRTC of the primary DRM device, the VRR-related properties:
the connector's ``vrr_capable`` and the CRTC's ``VRR_ENABLED`` (the latter is 1 while the compositor has
switched the output to variable refresh, which KWin does for fullscreen windows with ``Vrr: Automatic``).
It only reads: ``drmModeGetResources`` / ``drmModeObjectGetProperties`` / ``drmModeGetProperty``; it never
sets a property, never takes DRM master and never probes connectors (no EDID re-read, no mode list).

    python3 tools/drm_vrr_probe.py [--device /dev/dri/card1] [--watch SECONDS] [--interval S]

With ``--watch`` it prints one line per sample so a fullscreen run can be observed from outside the game.
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.util
import glob
import os
import sys
import time

DRM_MODE_OBJECT_CRTC = 0xCCCCCCCC
DRM_MODE_OBJECT_CONNECTOR = 0xC0C0C0C0
DRM_CLIENT_CAP_ATOMIC = 3


class ModeRes(ctypes.Structure):
    _fields_ = [("count_fbs", ctypes.c_int), ("fbs", ctypes.POINTER(ctypes.c_uint32)),
                ("count_crtcs", ctypes.c_int), ("crtcs", ctypes.POINTER(ctypes.c_uint32)),
                ("count_connectors", ctypes.c_int), ("connectors", ctypes.POINTER(ctypes.c_uint32)),
                ("count_encoders", ctypes.c_int), ("encoders", ctypes.POINTER(ctypes.c_uint32)),
                ("min_width", ctypes.c_uint32), ("max_width", ctypes.c_uint32),
                ("min_height", ctypes.c_uint32), ("max_height", ctypes.c_uint32)]


class ObjectProperties(ctypes.Structure):
    _fields_ = [("count_props", ctypes.c_uint32), ("props", ctypes.POINTER(ctypes.c_uint32)),
                ("prop_values", ctypes.POINTER(ctypes.c_uint64))]


class PropertyRes(ctypes.Structure):
    _fields_ = [("prop_id", ctypes.c_uint32), ("flags", ctypes.c_uint32), ("name", ctypes.c_char * 32),
                ("count_values", ctypes.c_int), ("values", ctypes.POINTER(ctypes.c_uint64)),
                ("count_enums", ctypes.c_int), ("enums", ctypes.c_void_p),
                ("count_blobs", ctypes.c_int), ("blob_ids", ctypes.POINTER(ctypes.c_uint32))]


def load_libdrm() -> ctypes.CDLL:
    name = ctypes.util.find_library("drm") or "libdrm.so.2"
    lib = ctypes.CDLL(name)
    lib.drmModeGetResources.restype = ctypes.POINTER(ModeRes)
    lib.drmModeGetResources.argtypes = [ctypes.c_int]
    lib.drmModeFreeResources.argtypes = [ctypes.POINTER(ModeRes)]
    lib.drmModeObjectGetProperties.restype = ctypes.POINTER(ObjectProperties)
    lib.drmModeObjectGetProperties.argtypes = [ctypes.c_int, ctypes.c_uint32, ctypes.c_uint32]
    lib.drmModeFreeObjectProperties.argtypes = [ctypes.POINTER(ObjectProperties)]
    lib.drmModeGetProperty.restype = ctypes.POINTER(PropertyRes)
    lib.drmModeGetProperty.argtypes = [ctypes.c_int, ctypes.c_uint32]
    lib.drmModeFreeProperty.argtypes = [ctypes.POINTER(PropertyRes)]
    lib.drmSetClientCap.restype = ctypes.c_int
    lib.drmSetClientCap.argtypes = [ctypes.c_int, ctypes.c_uint64, ctypes.c_uint64]
    return lib


def read_props(lib: ctypes.CDLL, fd: int, obj_id: int, obj_type: int) -> dict[str, int]:
    props = lib.drmModeObjectGetProperties(fd, obj_id, obj_type)
    out: dict[str, int] = {}
    if not props:
        return out
    try:
        for i in range(props.contents.count_props):
            prop = lib.drmModeGetProperty(fd, props.contents.props[i])
            if not prop:
                continue
            try:
                out[prop.contents.name.decode("ascii", "replace")] = int(props.contents.prop_values[i])
            finally:
                lib.drmModeFreeProperty(prop)
    finally:
        lib.drmModeFreeObjectProperties(props)
    return out


def sample(lib: ctypes.CDLL, fd: int) -> list[tuple[str, int, dict[str, int]]]:
    res = lib.drmModeGetResources(fd)
    if not res:
        raise RuntimeError("drmModeGetResources failed (not a KMS device?)")
    rows = []
    try:
        for i in range(res.contents.count_connectors):
            cid = res.contents.connectors[i]
            props = read_props(lib, fd, cid, DRM_MODE_OBJECT_CONNECTOR)
            rows.append(("connector", cid, {k: v for k, v in props.items() if k in ("vrr_capable", "link-status")}))
        for i in range(res.contents.count_crtcs):
            cid = res.contents.crtcs[i]
            props = read_props(lib, fd, cid, DRM_MODE_OBJECT_CRTC)
            rows.append(("crtc", cid, {k: v for k, v in props.items() if k in ("VRR_ENABLED", "ACTIVE")}))
    finally:
        lib.drmModeFreeResources(res)
    return rows


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--device", help="DRM node (default: the first /dev/dri/card*)")
    parser.add_argument("--watch", type=float, default=0.0, help="keep sampling for this many seconds")
    parser.add_argument("--interval", type=float, default=1.0)
    args = parser.parse_args(argv)
    device = args.device or (sorted(glob.glob("/dev/dri/card*")) or [None])[0]
    if not device:
        print("no /dev/dri/card* node", file=sys.stderr)
        return 2
    fd = os.open(device, os.O_RDONLY | os.O_CLOEXEC)
    try:
        lib = load_libdrm()
        lib.drmSetClientCap(fd, DRM_CLIENT_CAP_ATOMIC, 1)  # per-fd: exposes atomic-only properties
        end = time.monotonic() + args.watch
        while True:
            stamp = time.strftime("%H:%M:%S")
            for kind, cid, props in sample(lib, fd):
                if props:
                    text = " ".join(f"{k}={v}" for k, v in props.items())
                    print(f"{stamp} {device} {kind} {cid}: {text}", flush=True)
            if time.monotonic() >= end:
                return 0
            time.sleep(args.interval)
    finally:
        os.close(fd)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
