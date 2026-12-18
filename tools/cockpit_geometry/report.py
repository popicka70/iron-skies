"""Console and JSON report helpers."""

from __future__ import annotations

import json
from pathlib import Path


def ranked_defects(report: dict, limit: int = 20) -> list[dict]:
    defects: dict[tuple[str, str], dict] = {}
    for check in report["checks"]:
        details = check["details"]
        detail_lookup = {}
        if check["name"] == "glazing_fit":
            detail_lookup = {item["name"]: item for item in details.get("objects", [])}
        elif check["name"] == "frames_hug_glass":
            detail_lookup = {item["name"]: item for item in details.get("members", [])}
        elif check["name"] == "floating_parts":
            detail_lookup = {item["name"]: item for item in details.get("offenders", [])}
        elif check["name"] == "skin_penetration":
            detail_lookup = {
                item["name"]: item for item in details.get("cockpit_penetrations", [])
            }
        elif check["name"] == "sight_armour_clearance":
            detail_lookup = {
                item["name"]: item for item in details.get("penetrations", [])
            }
        elif check["name"] == "bezel_overlaps":
            detail_lookup = {
                item["name"]: item for item in details.get("overlaps", [])
            }
        for failure in check["failures"]:
            part = failure["part"]
            item = detail_lookup.get(part, {})
            unit = "mm"
            value = float(failure.get(
                "measured_mm", failure.get("measured_deg", failure.get(
                    "measured_m", failure.get("measured_count", 0.0)))))
            threshold = float(failure.get(
                "threshold_mm", failure.get("threshold_deg", failure.get(
                    "threshold_m", failure.get("threshold_count", 1.0)))))
            if "measured_deg" in failure:
                unit = "deg"
            elif "measured_m" in failure:
                unit = "m"
            elif "measured_count" in failure:
                unit = "count"
            defect = {
                "part": part,
                "check": check["name"],
                "value": value,
                "unit": unit,
                "threshold": threshold,
                "severity": value / threshold if threshold else 0.0,
                "message": failure["message"],
                "centroid_m": item.get("centroid_m"),
                "viewpoint_m": failure.get("viewpoint_m", item.get("viewpoint_m")),
            }
            key = (check["name"], part)
            if key not in defects or defect["severity"] > defects[key]["severity"]:
                defects[key] = defect
    return sorted(defects.values(), key=lambda item: (
        -item["severity"], -item["value"], item["part"]))[:limit]


def write_json(report: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def worst_value(check: dict) -> str:
    details = check["details"]
    if check["name"] == "glazing_fit" and details["objects"]:
        return f"{max(item['max_mm'] for item in details['objects']):.2f} mm"
    if check["name"] == "frames_hug_glass" and details["members"]:
        values = [max(item["gap_mm"], item["width_mm"], item["depth_mm"])
                  for item in details["members"]]
        return f"{max(values):.2f} mm"
    if check["name"] in {"floating_parts", "skin_penetration", "sight_armour_clearance", "bezel_overlaps"}:
        offenders = (
            details.get("offenders")
            or details.get("cockpit_penetrations")
            or details.get("penetrations")
            or details.get("overlaps")
            or []
        )
        if offenders:
            key = next(
                (k for k in ("gap_mm", "penetration_mm", "overlap_mm") if k in offenders[0]),
                None,
            )
            if key is not None:
                return f"{max(item[key] for item in offenders):.2f} mm"
    if check["name"] == "skin_penetration" and details.get("penetration_exception_count", 0) > details.get("max_penetration_exceptions", 8):
        return f"{details['penetration_exception_count']} exceptions"
    if check["name"] == "pilot_clearance_view":
        values = [value for key, value in details.items()
                  if key.endswith(("_mm", "_deg")) and isinstance(value, (int, float))]
        return max((f"{value:.2f}" for value in values), default="-", key=float)
    if check["name"] == "symmetry" and details.get("pairs"):
        return f"{max(pair['error_mm'] for pair in details['pairs']):.2f} mm"
    return "-"


def print_table(report: dict) -> None:
    print(f"{report['aircraft']}: cockpit geometry gate")
    print(f"{'CHECK':26s} {'RESULT':7s} {'FAIL':>5s} WORST")
    for check in report["checks"]:
        result = "PASS" if check["pass"] else "FAIL"
        print(f"{check['name']:26s} {result:7s} {len(check['failures']):5d} {worst_value(check)}")
        for failure in check["failures"][:8]:
            measured = ""
            for key in ("measured_mm", "measured_deg", "measured_m", "measured_count"):
                if key in failure:
                    measured = f" ({failure[key]:.2f} {key.split('_')[1]})" if key != "measured_count" else f" ({failure[key]} count)"
                    break
            print(f"  - {failure['part']}{measured}: {failure['message']}")
        if len(check["failures"]) > 8:
            print(f"  - ... {len(check['failures']) - 8} more")
    for warning in report.get("warnings", []):
        print(f"warning: {warning}")
    print(f"authored-part defects: {report.get('defect_count', report['failure_count'])}")
