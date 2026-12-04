"""Console and JSON report helpers."""

from __future__ import annotations

import json
from pathlib import Path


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
    if check["name"] in {"floating_parts", "skin_penetration"}:
        offenders = details.get("offenders") or details.get("cockpit_penetrations") or []
        if offenders:
            key = "gap_mm" if "gap_mm" in offenders[0] else "penetration_mm"
            return f"{max(item[key] for item in offenders):.2f} mm"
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
            for key in ("measured_mm", "measured_deg", "measured_m"):
                if key in failure:
                    measured = f" ({failure[key]:.2f} {key.split('_')[1]})"
                    break
            print(f"  - {failure['part']}{measured}: {failure['message']}")
        if len(check["failures"]) > 8:
            print(f"  - ... {len(check['failures']) - 8} more")
    print(f"gate failures: {report['failure_count']}")
