"""
Pipeline configuration.

Precedence (lowest to highest): built-in defaults < ``pipeline.yaml`` < ``--set key=value``.

All defaults reproduce the canonical notebook. Flags that deliberately preserve a
notebook quirk are documented in ``docs/DEVIATIONS.md`` (see the refactor plan, B5).
"""

from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, Mapping, Sequence

import yaml

from ..config import (
    H3_RESOLUTION,
    HUB_MERGE_THRESHOLD_M,
    HUB_MERGE_TOLERANCE_M,
    MODE_LINE_TRANSFORM,
    MODE_WEIGHTS,
    MONTE_CARLO_ITERATIONS,
    MONTE_CARLO_RANDOM_SEED,
    NATIONAL_HUB_DEMAND_TOLERANCE,
    REQUIRE_NON_RAIL_MODE,
    TERMINAL_PROXIMITY_DISTANCE_M,
)


class ConfigError(ValueError):
    """Raised for unknown keys or values that cannot be coerced."""


@dataclass(frozen=True)
class LineDropRule:
    """Drop lines whose ``Line_ModelName`` matches ``pattern`` within ``area`` and ``mode``.

    ``area`` matches the ``Area`` column of the lines file and ``mode`` its ``Mode_Planned``
    column; ``None`` means any. An empty ``pattern`` matches every line of the area / mode.
    """

    pattern: str
    area: str | None = None
    mode: str | None = None


@dataclass(frozen=True)
class PipelineConfig:
    # --- Part 1: network and grouping -------------------------------------------------
    h3_resolution: int = H3_RESOLUTION
    merge_threshold_m: float = HUB_MERGE_THRESHOLD_M
    merge_tolerance_m: float = HUB_MERGE_TOLERANCE_M
    drop_line_rules: tuple[LineDropRule, ...] = (
        LineDropRule(pattern=r"^m", area="Haifa"),  # old Metronit lines
        LineDropRule(pattern=r"^LRT15[12]$", area="Netanya"),
        LineDropRule(pattern="", area="Jerusalem", mode="Metro"),  # Jerusalem metro lines
        LineDropRule(pattern=r"^East-[NS]$"),  # eastern LRT (Tel Aviv)
    )
    # 'even' = notebook workaround (split Line_Nunique evenly across modes present);
    # 'exact' = count lines per mode from the node x line rows.
    per_mode_lines_method: str = "even"
    geocode: bool = False
    # A node whose rows disagree on position by at most this many metres is snapped to the
    # position most of its rows carry; a larger spread is a conflict between network
    # sources, reported ('warn') or fatal ('error'), resolved by node_position_overrides.csv.
    node_position_tolerance_m: float = 150.0
    on_node_position_conflict: str = "warn"

    # --- Part 2: demand -------------------------------------------------------------------
    overlay_regions: tuple[str, ...] = ("Hadera", "Haifa Metronit")

    # --- Part 3: terminals and influence area -------------------------------------------
    # 'h3_base' = look area/ring, terminals and pop/jobs up in the pre-allocated H3 table
    # written by `hubs prepare-base` (data/reference/h3_base.parquet);
    # 'shapefiles' = overlay the four polygon layers at run time (the legacy path).
    spatial_source: str = "h3_base"
    # h3_base only: 'fraction' weights a cell by the share of its polygon inside the ring
    # (within ~1 % of the polygon overlay); 'center' counts it wholly in the ring its
    # centre falls in (faster, coarser).
    influence_cell_rule: str = "fraction"
    # h3_base only: what to do when a reference shapefile present next to the layer no
    # longer matches the hash its manifest recorded ('error' stops, 'warn' continues).
    on_stale_base_layer: str = "error"
    terminal_buffer_m: float = TERMINAL_PROXIMITY_DISTANCE_M
    influence_rings: tuple[int, ...] = (500, 1000, 1500)
    # Distance-decay midpoints for the pop/jobs score. Empty = derived from influence_rings
    # (250/750/1250 for the defaults). The June 2026 notebook buffered at 600/1000/1200 but
    # decayed at 250/750/1250; set both to reproduce it.
    pop_emp_decay_midpoints: tuple[int, ...] = ()

    # --- Part 4: scoring ----------------------------------------------------------------
    apply_eligibility_filter: bool = True
    require_non_rail_mode: bool = REQUIRE_NON_RAIL_MODE
    mode_diversity_alpha: float = 0.1
    # 'sqrt' = mode weight x sqrt(lines of the mode); 'linear' = mode weight x lines (June 2026).
    mode_lines_transform: str = MODE_LINE_TRANSFORM
    # Changes to config.MODE_WEIGHTS as 'mode=weight' entries, e.g. ('BRT=4', 'Cable Line=3').
    mode_weight_overrides: tuple[str, ...] = ()
    # Share below the national minimum demand that still counts as national (0 = strict).
    national_demand_tolerance: float = NATIONAL_HUB_DEMAND_TOLERANCE
    distance_decay_beta: float = 1.5
    mc_iterations: int = MONTE_CARLO_ITERATIONS
    mc_seed: int = MONTE_CARLO_RANDOM_SEED
    mc_scope: str = "per_hubtype"  # or 'all_hubs'
    renormalize_globally: bool = False  # True reproduces the create_results_csv quirk

    # --- Output -------------------------------------------------------------------------
    output_basename: str = "hub_prioritization_results"
    output_sheet_name: str = "hubs_final_results"
    output_table_name: str = "טבלה1"
    extra_columns: tuple[str, ...] = ()
    # Calculation workbook for stakeholder review: eligibility, the five criteria, the
    # Monte Carlo weights, the final score and the ranks as live Excel formulas
    # (<calc_workbook_basename>.xlsx next to the display workbook; '' = not written).
    calc_workbook_basename: str = "hub_scoring_calculation"
    # Comparison inputs written next to the workbook ('' = not written): every hub group
    # before the eligibility filter, and the node x line rows with their hub group.
    all_groups_basename: str = "hub_groups_all"
    network_nodes_basename: str = "network_nodes"
    # Daily demand of each hub split by mode ('' = not written). A node served by several
    # modes is split between them by the number of lines of each mode at the node
    # ('lines') or equally ('even'); see src/pipeline/demand_by_mode.py.
    demand_by_mode_basename: str = "hub_demand_by_mode"
    demand_by_mode_split: str = "lines"
    # Rail modes (high-speed, interurban, suburban) in the demand by mode: 'all' reports them
    # as one 'Rail' mode; 'station' only at a node served by several of them; 'split' keeps
    # them apart, split by demand_by_mode_split like other modes.
    demand_by_mode_rail: str = "all"
    keep_intermediates: bool = False
    # Shareable H3 cell layer written next to the workbook (h3_base runs only):
    # format 'gpkg' | 'geojson' | 'parquet' (GeoParquet) | 'csv' (WKT) | 'none';
    # extent 'hubs' (hub cells), 'influence' (+ every cell within the outer ring of a
    # scored hub) or 'all' (every cell of the base layer; large).
    h3_layer_format: str = "gpkg"
    h3_layer_extent: str = "influence"

    # ------------------------------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)

    def mode_weights(self) -> dict[str, float]:
        """``config.MODE_WEIGHTS`` with ``mode_weight_overrides`` applied."""
        weights = dict(MODE_WEIGHTS)
        for item in self.mode_weight_overrides:
            mode, sep, value = str(item).partition("=")
            try:
                if not sep or mode.strip() not in MODE_WEIGHTS:
                    raise ValueError
                weights[mode.strip()] = float(value)
            except ValueError as exc:
                raise ConfigError(f"mode_weight_overrides: expected 'mode=weight' with a known mode, got {item!r}") from exc
        return weights

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    def validate(self) -> None:
        if self.per_mode_lines_method not in ("even", "exact"):
            raise ConfigError("per_mode_lines_method must be 'even' or 'exact'")
        if self.mode_lines_transform not in ("sqrt", "linear"):
            raise ConfigError("mode_lines_transform must be 'sqrt' or 'linear'")
        if not 0 <= self.national_demand_tolerance < 1:
            raise ConfigError("national_demand_tolerance must be in [0, 1)")
        self.mode_weights()
        if self.mc_scope not in ("per_hubtype", "all_hubs"):
            raise ConfigError("mc_scope must be 'per_hubtype' or 'all_hubs'")
        if self.spatial_source not in ("shapefiles", "h3_base"):
            raise ConfigError("spatial_source must be 'shapefiles' or 'h3_base'")
        if self.influence_cell_rule not in ("center", "fraction"):
            raise ConfigError("influence_cell_rule must be 'center' or 'fraction'")
        if self.on_stale_base_layer not in ("warn", "error"):
            raise ConfigError("on_stale_base_layer must be 'warn' or 'error'")
        if self.on_node_position_conflict not in ("warn", "error"):
            raise ConfigError("on_node_position_conflict must be 'warn' or 'error'")
        if self.node_position_tolerance_m < 0:
            raise ConfigError("node_position_tolerance_m must be >= 0")
        if self.demand_by_mode_rail not in ("all", "station", "split"):
            raise ConfigError("demand_by_mode_rail must be 'all', 'station' or 'split'")
        if self.demand_by_mode_split not in ("lines", "even"):
            raise ConfigError("demand_by_mode_split must be 'lines' or 'even'")
        for key in ("all_groups_basename", "network_nodes_basename", "demand_by_mode_basename"):
            if not isinstance(getattr(self, key), str):
                raise ConfigError(f"{key} must be a string ('' turns the output off)")
        if self.h3_layer_format not in ("gpkg", "geojson", "parquet", "csv", "none"):
            raise ConfigError("h3_layer_format must be one of gpkg, geojson, parquet, csv, none")
        if self.h3_layer_extent not in ("hubs", "influence", "all"):
            raise ConfigError("h3_layer_extent must be 'hubs', 'influence' or 'all'")
        rings = list(self.influence_rings)
        if len(rings) < 1 or rings != sorted(rings) or rings[0] <= 0 or len(set(rings)) != len(rings):
            raise ConfigError("influence_rings must be strictly increasing positive radii")
        if self.pop_emp_decay_midpoints and len(self.pop_emp_decay_midpoints) != len(rings):
            raise ConfigError("pop_emp_decay_midpoints must have one value per influence ring")
        if self.mc_iterations < 1:
            raise ConfigError("mc_iterations must be >= 1")
        if self.h3_resolution not in range(0, 16):
            raise ConfigError("h3_resolution must be between 0 and 15")


# ----------------------------------------------------------------------------------------
# Loading and overrides
# ----------------------------------------------------------------------------------------

_FIELD_TYPES = {f.name: f.type for f in fields(PipelineConfig)}


def _coerce(name: str, value: Any) -> Any:
    """Coerce a YAML / CLI value to the dataclass field's type."""
    if name not in _FIELD_TYPES:
        raise ConfigError(f"unknown config key: {name}")
    default = getattr(PipelineConfig(), name)

    if name == "drop_line_rules":
        return tuple(_coerce_rule(v) for v in _as_list(value))
    if isinstance(default, tuple):
        items = _as_list(value)
        if name in ("influence_rings", "pop_emp_decay_midpoints"):
            return tuple(int(x) for x in items)
        return tuple(str(x) for x in items)
    if isinstance(default, bool):
        if isinstance(value, bool):
            return value
        s = str(value).strip().lower()
        if s in ("1", "true", "yes", "on"):
            return True
        if s in ("0", "false", "no", "off"):
            return False
        raise ConfigError(f"{name}: expected a boolean, got {value!r}")
    try:
        if isinstance(default, int):
            return int(value)
        if isinstance(default, float):
            return float(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{name}: expected a number, got {value!r}") from exc
    return str(value)


def _as_list(value: Any) -> list:
    if isinstance(value, (list, tuple)):
        return list(value)
    if isinstance(value, str):
        s = value.strip()
        if s.startswith("["):
            return list(json.loads(s))
        return [x.strip() for x in s.split(",") if x.strip()]
    return [value]


def _coerce_rule(value: Any) -> LineDropRule:
    if isinstance(value, LineDropRule):
        return value
    if isinstance(value, Mapping):
        return LineDropRule(pattern=str(value.get("pattern", "")), area=value.get("area"), mode=value.get("mode"))
    if isinstance(value, str):
        # "Haifa:^m" or "^m"
        if ":" in value:
            area, pattern = value.split(":", 1)
            return LineDropRule(pattern=pattern, area=area or None)
        return LineDropRule(pattern=value)
    raise ConfigError(f"cannot parse drop_line_rules entry: {value!r}")


def parse_set_overrides(items: Sequence[str]) -> dict[str, str]:
    """Parse ``--set key=value`` pairs into a dict (values are coerced later)."""
    out: dict[str, str] = {}
    for item in items:
        if "=" not in item:
            raise ConfigError(f"--set expects key=value, got {item!r}")
        key, value = item.split("=", 1)
        out[key.strip()] = value.strip()
    return out


def load_config(
    yaml_path: Path | str | None = None,
    overrides: Mapping[str, Any] | None = None,
) -> PipelineConfig:
    """Build a :class:`PipelineConfig` from defaults, an optional YAML file and overrides."""
    values: dict[str, Any] = {}

    if yaml_path is not None:
        yaml_path = Path(yaml_path)
        with yaml_path.open("r", encoding="utf-8") as fh:
            loaded = yaml.safe_load(fh) or {}
        if not isinstance(loaded, Mapping):
            raise ConfigError(f"{yaml_path}: top level must be a mapping")
        for k, v in loaded.items():
            values[k] = _coerce(k, v)

    for k, v in (overrides or {}).items():
        values[k] = _coerce(k, v)

    cfg = PipelineConfig(**values)
    cfg.validate()
    return cfg


def default_yaml() -> str:
    """Return the defaults as YAML text (for ``hubs show-config --defaults``)."""
    d = PipelineConfig().to_dict()
    d["drop_line_rules"] = [dataclasses.asdict(r) for r in PipelineConfig().drop_line_rules]
    for k, v in d.items():
        if isinstance(v, tuple):
            d[k] = list(v)
    return yaml.safe_dump(d, allow_unicode=True, sort_keys=False)


# Keep a public name for the field list (used by the CLI help).
CONFIG_KEYS: tuple[str, ...] = tuple(_FIELD_TYPES)
__all__ = [
    "PipelineConfig",
    "LineDropRule",
    "ConfigError",
    "load_config",
    "parse_set_overrides",
    "default_yaml",
    "CONFIG_KEYS",
]
_ = field  # silence unused-import linters for dataclasses.field re-export
