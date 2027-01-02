"""Static config audit and Blender fleet measurement sweep for cockpit gates.

Pure-Python usage (no Blender required)::

    python3 tools/cockpit_geometry/fleet_audit.py --static

Blender fleet measurement sweep::

    flock -w 1800 /tmp/iron-skies-blender.lock timeout 900 blender --background \\
        --threads 6 --python-exit-code 1 --python tools/cockpit_geometry/fleet_audit.py -- \\
        --output build/cockpit_geometry/fleet_audit.json
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import math
from pathlib import Path
import struct
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

from cockpit_geometry.checks import GLAZING_NODE_PATTERNS  # noqa: E402
from cockpit_geometry.config import load_config  # noqa: E402
from cockpit_geometry.layout import KEYS as LAYOUT_KEYS, OTHER_KEYS as LAYOUT_OTHER_KEYS  # noqa: E402

OPEN_COCKPIT_SEE_THROUGH_EXEMPT = frozenset({
    "cr42", "i16", "po2", "fokker-dr1", "albatros-dva",
    "nieuport-17", "sopwith-triplane", "sopwith-camel",
})


def _matches(name: str, patterns: list[str] | tuple[str, ...]) -> bool:
    lowered = name.lower()
    return any(fnmatch.fnmatchcase(lowered, pattern.lower()) for pattern in patterns)


def _glb_mesh_nodes(path: Path) -> set[str]:
    data = path.read_bytes()
    if data[:4] != b"glTF":
        return set()
    json_len = struct.unpack_from("<I", data, 12)[0]
    document = json.loads(data[20:20 + json_len])
    return {node.get("name", "") for node in document.get("nodes", []) if "mesh" in node}


def audit_configs(root: Path = ROOT) -> dict:
    """Validate glazing, [see_through], [bar_ends], and [layout] coverage across all cockpit_geometry.toml files."""
    configs = sorted((root / "art/aircraft").glob("*/cockpit_geometry.toml"))
    entries = []
    errors = []
    for cfg_path in configs:
        aircraft = cfg_path.parent.name
        cfg = load_config(cfg_path)
        model_dir = root / "game/assets/aircraft" / aircraft / "model"
        parts_path = model_dir / f"{aircraft}_cockpit_parts.json"
        shipped_path = model_dir / f"{aircraft}_cockpit.glb"
        ac_errors = []

        if not parts_path.is_file():
            ac_errors.append(f"missing {parts_path.name}")
            parts_data = {}
        else:
            parts_data = json.loads(parts_path.read_text(encoding="utf-8"))
        part_names = sorted(set(str(v) for v in parts_data.get("parts", {}).values()))
        provenanced_meshes = set(parts_data.get("meshes", []))
        glb_nodes = _glb_mesh_nodes(shipped_path) if shipped_path.is_file() else set()

        # 1. Glazing coverage (raw nodes without _PART_ID + provenanced pane parts in parts.json).
        glz_patterns = cfg.get("glazing", {}).get("objects", [])
        for node_name in sorted(glb_nodes):
            if not _matches(node_name, GLAZING_NODE_PATTERNS):
                continue
            if node_name not in provenanced_meshes and not _matches(node_name, glz_patterns):
                ac_errors.append(f"raw glazing node {node_name} absent from [glazing].objects")
        pane_parts = [
            name for name in part_names
            if _matches(name, GLAZING_NODE_PATTERNS)
            or any(k in name.lower() for k in ("perspex quarter", "quartercheek_", "canopy glazing pane",
                                              "blown blister glazing", "quarter windscreen glazing",
                                              "blown hood glazing", "windscreen glazing",
                                              "windscreen front lower glazing"))
        ]
        skipped_panes = [name for name in pane_parts if not _matches(name, glz_patterns)]
        if skipped_panes:
            ac_errors.append(f"joined glazing parts unmatched by [glazing].objects: {skipped_panes}")

        # 2. [see_through] coverage.
        if "see_through" not in cfg:
            ac_errors.append("missing [see_through] section")
            matched_decks = []
            see_through_ext_gated = False
        else:
            st_cfg = cfg["see_through"]
            decks = st_cfg.get("deck_objects", [])
            matched_decks = [name for name in part_names if _matches(name, decks)]
            if decks and not matched_decks:
                ac_errors.append(f"[see_through].deck_objects {decks} matched no part")
            see_through_ext_gated = bool(st_cfg.get("require_extended_heads", False))
            if aircraft not in OPEN_COCKPIT_SEE_THROUGH_EXEMPT and not see_through_ext_gated:
                ac_errors.append("closed cockpit missing [see_through].require_extended_heads = true")

        # 3. [bar_ends] coverage.
        if "bar_ends" not in cfg:
            ac_errors.append("missing [bar_ends] section")
            matched_bars = []
            bar_gated = False
        else:
            be = cfg["bar_ends"]
            bar_gated = bool(be.get("gate", True))
            excludes = [
                *be.get("not_a_support", []),
                *be.get("exclude", []),
                *cfg.get("floating", {}).get("detail_objects", []),
                *cfg.get("frames", {}).get("excluded_objects", []),
                "*shadow*",
            ]
            matched_bars = [
                name for name in part_names
                if _matches(name, be.get("bars", [])) and not _matches(name, excludes)
            ]
            if not matched_bars:
                ac_errors.append(f"[bar_ends].bars {be.get('bars', [])} matched no non-detail bar")

        # 4. [layout] coverage (spec 0139).
        layout_cfg = cfg.get("layout")
        layout_items = layout_cfg.get("item", []) if isinstance(layout_cfg, dict) else []
        if not isinstance(layout_cfg, dict) or not isinstance(layout_items, list) or not layout_items:
            ac_errors.append("missing [layout] section or empty [[layout.item]] list")
            layout_count = 0
        else:
            layout_count = len(layout_items)
            all_cockpit_names = sorted(set(part_names) | glb_nodes)
            for idx, item in enumerate(layout_items):
                if not isinstance(item, dict):
                    ac_errors.append(f"[layout].item[{idx}] is not a table")
                    continue
                item_name = item.get("name", f"#{idx}")
                unknown = set(item) - LAYOUT_OTHER_KEYS - set(LAYOUT_KEYS)
                expected = {k: v for k, v in item.items() if k in LAYOUT_KEYS}
                if unknown or not expected or ("objects" in item) == bool(item.get("eye")):
                    ac_errors.append(
                        f"[layout].item[{idx}] ({item_name}): needs objects or eye and valid axis keys"
                    )
                    continue
                if not item.get("eye") and all_cockpit_names:
                    pats = item.get("objects", [])
                    if not any(_matches(name, pats) for name in all_cockpit_names):
                        ac_errors.append(
                            f"[layout].item ({item_name}) objects {pats} matched no cockpit part"
                        )

        entries.append({
            "aircraft": aircraft,
            "glazing_parts": len(pane_parts),
            "skipped_glazing_parts": skipped_panes,
            "see_through_decks": len(matched_decks),
            "see_through_extended_gated": see_through_ext_gated,
            "bar_ends_bars": len(matched_bars),
            "bar_ends_gated": bar_gated,
            "layout_items": layout_count,
            "errors": ac_errors,
        })
        for err in ac_errors:
            errors.append(f"{aircraft}: {err}")

    return {
        "aircraft_count": len(entries),
        "pass": not errors,
        "errors": errors,
        "entries": entries,
    }


def _run_blender_sweep(aircraft_ids: list[str], output_path: Path | None, step_deg: float) -> dict:
    sys.path.insert(0, str(ROOT / "tools/blender"))
    from check_cockpit_parts import geometry_hash  # noqa: E402
    from check_cockpit_geometry import (  # noqa: E402
        AIRCRAFT,
        BlenderBVH,
        extract,
        import_glb,
        reset,
    )
    from cockpit_geometry import bar_ends, see_through  # noqa: E402
    from cockpit_geometry.checks import _selected, check_glazing  # noqa: E402
    from cockpit_geometry.mesh import authored_parts  # noqa: E402

    targets = sorted(aircraft_ids) if aircraft_ids else sorted(AIRCRAFT)
    started = time.perf_counter()
    rows = []
    for aircraft in targets:
        t0 = time.perf_counter()
        cfg = load_config(ROOT / "art/aircraft" / aircraft / "cockpit_geometry.toml")
        model = ROOT / "game/assets/aircraft" / aircraft / "model"
        ext_path = model / f"{aircraft}_lod0.glb"
        shipped_path = model / f"{aircraft}_cockpit.glb"
        gate_path = ROOT / "build/cockpit_parts" / f"{aircraft}_cockpit.glb"
        parts_path = model / f"{aircraft}_cockpit_parts.json"
        registry = {
            int(k): v
            for k, v in json.loads(parts_path.read_text(encoding="utf-8")).get("parts", {}).items()
        } if parts_path.is_file() else {}

        has_provenance = False
        cockpit_path = shipped_path
        if gate_path.is_file():
            try:
                if geometry_hash(gate_path)[0] == geometry_hash(shipped_path)[0]:
                    has_provenance = True
                    cockpit_path = gate_path
            except ValueError:
                pass

        reset()
        exterior = extract(import_glb(ext_path))
        cockpit = extract(import_glb(cockpit_path))
        parts = authored_parts(cockpit, registry)
        canopy = _selected(exterior, cfg.get("exterior", {}).get("canopy_objects", ["Canopy"]))

        glz_cfg = cfg
        if not has_provenance and cfg.get("glazing", {}).get("internal_objects"):
            int_pats = cfg["glazing"]["internal_objects"]
            ext_only_objs = [p for p in cfg["glazing"].get("objects", []) if not _matches(p.rstrip("*"), int_pats)]
            glz_cfg = {**cfg, "glazing": {**cfg["glazing"], "objects": ext_only_objs, "internal_objects": [], "mount_objects": []}}
        glz = check_glazing(parts, canopy, glz_cfg, BlenderBVH, cockpit if has_provenance else None, registry)
        finite_max = [
            item["max_mm"] for item in glz["details"]["objects"]
            if item.get("max_mm") is not None and math.isfinite(item["max_mm"])
        ]
        glz_max = max(finite_max, default=0.0)

        st_cfg = cfg if has_provenance else {
            **cfg,
            "see_through": {**cfg.get("see_through", {}), "deck_objects": []},
        }
        st = see_through.measure(cockpit, exterior, parts, st_cfg, BlenderBVH, step_deg=step_deg)

        be = None
        if has_provenance and "bar_ends" in cfg:
            be = bar_ends.measure(parts, cfg, BlenderBVH)

        row = {
            "aircraft": aircraft,
            "has_provenance": has_provenance,
            "glazing_pass": glz["pass"],
            "glazing_max_mm": round(glz_max, 2),
            "glazing_skipped": [item["name"] for item in glz["details"].get("skipped_objects", [])],
            "glazing_failures": len(glz["failures"]),
            "see_through_base_deg2": st.get("baseline_area_deg2"),
            "see_through_ext_deg2": st.get("extended_area_deg2"),
            "see_through_all_deg2": st.get("all_heads_area_deg2"),
            "see_through_extended_gated": bool(cfg.get("see_through", {}).get("require_extended_heads", False)),
            "bar_ends_problems": be.get("problems") if be else None,
            "bar_ends_bars": be.get("bars") if be else None,
            "bar_ends_free": be.get("free_ends", []) if be else [],
            "bar_ends_gated": bool(cfg.get("bar_ends", {}).get("gate", True)),
            "elapsed_s": round(time.perf_counter() - t0, 2),
        }
        rows.append(row)
        print(
            f"{aircraft:15s} prov={int(has_provenance)} "
            f"glz={row['glazing_max_mm']:6.2f}mm({'OK' if row['glazing_pass'] else 'FAIL'}) "
            f"st_base={row['see_through_base_deg2']} st_ext={row['see_through_ext_deg2']} "
            f"bar_ends={row['bar_ends_problems']}",
            flush=True,
        )

    report = {
        "aircraft_count": len(rows),
        "elapsed_s": round(time.perf_counter() - started, 2),
        "rows": rows,
    }
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {output_path}")
    return report


def main() -> None:
    arguments = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--static", action="store_true",
                        help="run pure-Python config/provenance coverage check without Blender")
    parser.add_argument("--aircraft", nargs="*", default=[],
                        help="optional subset of aircraft IDs for Blender sweep")
    parser.add_argument("--step-deg", type=float, default=0.5,
                        help="angular ray grid step in degrees for see_through sweep")
    parser.add_argument("--output", type=Path, default=None,
                        help="optional JSON output path")
    options = parser.parse_args(arguments)

    if options.static:
        report = audit_configs(ROOT)
        print(
            f"fleet cockpit gate config audit: {report['aircraft_count']} aircraft, "
            f"{len(report['errors'])} errors"
        )
        for err in report["errors"]:
            print(f"  FAIL: {err}")
        if options.output is not None:
            options.output.parent.mkdir(parents=True, exist_ok=True)
            options.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        raise SystemExit(0 if report["pass"] else 1)

    _run_blender_sweep(options.aircraft, options.output, options.step_deg)


if __name__ == "__main__":
    main()
