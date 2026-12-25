"""Modular builders for Iron Skies' 96 ERA5 monthly continental weather presets (8 per month)."""

from .expanded_autumn import make_autumn_expanded_templates
from .expanded_spring import make_spring_expanded_templates
from .expanded_summer import make_summer_expanded_templates
from .expanded_winter import make_winter_expanded_templates
from .legacy_templates import make_legacy_monthly_templates
from .schema import (
    ALL_CLOUD_TYPES,
    ISA_LAPSE_C_PER_M,
    ISA_SEA_LEVEL_TEMP_C,
    MAX_PRESET_SLUG_LEN,
    MAX_REGIONS,
    MONTH_NAMES,
    PRESETS_PER_MONTH,
    STATION_BY_ID,
    STATIONS,
    TOTAL_MONTHLY_PRESETS,
    CloudLayerTemplate,
    MonthlyPresetTemplate,
    StationSpec,
    SynopticFeature,
    build_preset_json,
    circular_mean_deg,
    clamp,
    normalize_deg,
    percentile,
    round1,
    round2,
    season_for_month,
    validate_preset_dict,
)


def make_all_monthly_templates() -> list[MonthlyPresetTemplate]:
    """Return all 96 monthly continental presets (36 legacy v2 + 60 expanded v3; 8 per month)."""
    templates: list[MonthlyPresetTemplate] = []
    templates.extend(make_legacy_monthly_templates())
    templates.extend(make_winter_expanded_templates())
    templates.extend(make_spring_expanded_templates())
    templates.extend(make_summer_expanded_templates())
    templates.extend(make_autumn_expanded_templates())
    templates.sort(key=lambda t: (t.month, t.slug))
    return templates


__all__ = [
    "ALL_CLOUD_TYPES",
    "CloudLayerTemplate",
    "ISA_LAPSE_C_PER_M",
    "ISA_SEA_LEVEL_TEMP_C",
    "MAX_PRESET_SLUG_LEN",
    "MAX_REGIONS",
    "MONTH_NAMES",
    "MonthlyPresetTemplate",
    "PRESETS_PER_MONTH",
    "STATION_BY_ID",
    "STATIONS",
    "SynopticFeature",
    "StationSpec",
    "TOTAL_MONTHLY_PRESETS",
    "build_preset_json",
    "circular_mean_deg",
    "clamp",
    "make_all_monthly_templates",
    "normalize_deg",
    "percentile",
    "round1",
    "round2",
    "season_for_month",
    "validate_preset_dict",
]
