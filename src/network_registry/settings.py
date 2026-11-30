"""
Configuration of ``hubs network``.

Precedence (lowest to highest): built-in defaults < YAML file < ``--set key=value``.
Mirrors :mod:`src.compare.settings` and reuses the pipeline's ``ConfigError``.
"""

from __future__ import annotations

import dataclasses
import json
import math
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any, Mapping

import yaml

from ..pipeline.settings import ConfigError


@dataclass(frozen=True)
class RegistryConfig:
    """Tolerances of station formation, demand resolution and the build.

    Distances are metres (EPSG:2039); demand values are passengers per day.
    """

    # two packages of one numbering: the same number within this distance is the same node
    node_position_tolerance_m: float = 150.0
    # link-stations proposes a demand-only node to a network node within this distance
    station_link_tolerance_m: float = 300.0
    # candidates of one station whose max / min exceeds this are listed with the winner
    demand_ratio_warn: float = 3.0
    # candidates whose totals differ by at most this are the same value (no rule needed)
    demand_equal_tol: float = 0.5
    h3_resolution: int = 10

    def to_dict(self) -> dict[str, Any]:
        """Return the configuration as a plain dict."""
        return dataclasses.asdict(self)

    def to_json(self) -> str:
        """Return the configuration as indented JSON text."""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    def validate(self) -> None:
        """Check ranges.

        Raises:
            ConfigError: If a tolerance is not positive, ``demand_ratio_warn`` is below 1,
                ``demand_equal_tol`` is negative or ``h3_resolution`` is outside 0-15.
        """
        for name in ("node_position_tolerance_m", "station_link_tolerance_m"):
            if not getattr(self, name) > 0:
                raise ConfigError(f"{name} must be > 0")
        if self.demand_ratio_warn < 1:
            raise ConfigError("demand_ratio_warn must be >= 1")
        if self.demand_equal_tol < 0:
            raise ConfigError("demand_equal_tol must be >= 0")
        if not 0 <= self.h3_resolution <= 15:
            raise ConfigError("h3_resolution must be between 0 and 15")


_DEFAULTS = RegistryConfig()
REGISTRY_KEYS: tuple[str, ...] = tuple(f.name for f in fields(RegistryConfig))


def _coerce(name: str, value: Any) -> Any:
    """Coerce a YAML / CLI value to the type of the field's default."""
    if name not in REGISTRY_KEYS:
        raise ConfigError(f"unknown config key: {name}")
    default = getattr(_DEFAULTS, name)
    if isinstance(value, bool):
        raise ConfigError(f"{name}: expected a number, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{name}: expected a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ConfigError(f"{name}: expected a finite number, got {value!r}")
    if isinstance(default, int):
        if not number.is_integer():
            raise ConfigError(f"{name}: expected a whole number, got {value!r}")
        return int(number)
    return number


def load_registry_config(
    yaml_path: Path | str | None = None,
    overrides: Mapping[str, Any] | None = None,
) -> RegistryConfig:
    """Build a :class:`RegistryConfig` from defaults, an optional YAML file and overrides.

    Args:
        yaml_path: Optional YAML file with a flat mapping of config keys.
        overrides: Optional ``key -> value`` pairs (e.g. from ``parse_set_overrides``);
            they win over the YAML file.

    Returns:
        The validated configuration.

    Raises:
        ConfigError: On an unknown key, a value that cannot be coerced or a failed check.
    """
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
    cfg = RegistryConfig(**values)
    cfg.validate()
    return cfg
