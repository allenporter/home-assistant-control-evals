"""Shared isolated YAML config helpers for automations, scripts, and scenes."""

from __future__ import annotations

import dataclasses
import pathlib
import re
from collections.abc import Mapping
from enum import Enum
from typing import Any

from homeassistant.config import (
    AUTOMATION_CONFIG_PATH,
    SCENE_CONFIG_PATH,
    SCRIPT_CONFIG_PATH,
)
from homeassistant.util.file import write_utf8_file_atomic
from homeassistant.util.yaml import dump, load_yaml

__all__ = [
    "ISOLATED_CONFIGURATION_YAML",
    "init_isolated_config_dir",
    "load_yaml_dict",
    "load_yaml_list",
    "sanitize_yaml_value",
    "verify_yaml_include",
    "write_yaml_file",
]

_EMPTY_CONFIG_FILES: dict[str, str] = {
    AUTOMATION_CONFIG_PATH: "[]\n",
    SCRIPT_CONFIG_PATH: "{}\n",
    SCENE_CONFIG_PATH: "[]\n",
}

_REQUIRED_INCLUDES: tuple[tuple[str, str], ...] = (
    ("automation", AUTOMATION_CONFIG_PATH),
    ("script", SCRIPT_CONFIG_PATH),
    ("scene", SCENE_CONFIG_PATH),
)

ISOLATED_CONFIGURATION_YAML = (
    f"automation: !include {AUTOMATION_CONFIG_PATH}\n"
    f"script: !include {SCRIPT_CONFIG_PATH}\n"
    f"scene: !include {SCENE_CONFIG_PATH}\n"
)


def verify_yaml_include(config_dir: pathlib.Path, domain: str, filename: str) -> None:
    """Ensure `configuration.yaml` maps `domain` via `!include <filename>`."""
    config_path = config_dir / "configuration.yaml"
    if not config_path.is_file():
        raise ValueError(
            f"Missing {config_path.as_posix()}; expected "
            f"'{domain}: !include {filename}'"
        )
    text = config_path.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"^{re.escape(domain)}:\s*!include\s+['\"]?{re.escape(filename)}['\"]?\s*(?:#.*)?$",
        re.MULTILINE,
    )
    if not pattern.search(text):
        raise ValueError(
            f"{config_path.as_posix()} must contain "
            f"'{domain}: !include {filename}' so reloads see seeded items"
        )


def init_isolated_config_dir(config_dir: pathlib.Path) -> None:
    """Initialize an isolated config directory with `!include` YAML stubs."""
    config_path = config_dir / "configuration.yaml"
    if config_path.exists():
        for domain, filename in _REQUIRED_INCLUDES:
            verify_yaml_include(config_dir, domain, filename)

    config_dir.mkdir(parents=True, exist_ok=True)
    for filename, empty_content in _EMPTY_CONFIG_FILES.items():
        target = config_dir / filename
        if not target.exists():
            target.write_text(empty_content, encoding="utf-8")

    if not config_path.exists():
        config_path.write_text(ISOLATED_CONFIGURATION_YAML, encoding="utf-8")


def load_yaml_list(path: str) -> list[dict[str, Any]]:
    """Load a YAML file expected to contain a list of mappings (or empty)."""
    if not pathlib.Path(path).is_file():
        return []
    data = load_yaml(path)
    if data is None:
        return []
    if not isinstance(data, list):
        raise TypeError(f"Expected YAML list in {path}, got {type(data).__name__}")
    result: list[dict[str, Any]] = []
    for idx, item in enumerate(data):
        if not isinstance(item, Mapping):
            raise TypeError(
                f"Expected mapping at index {idx} in {path}, got {type(item).__name__}"
            )
        result.append(dict(item))
    return result


def load_yaml_dict(path: str) -> dict[str, dict[str, Any]]:
    """Load a YAML file expected to contain a mapping of key to mapping (or empty)."""
    if not pathlib.Path(path).is_file():
        return {}
    data = load_yaml(path)
    if data is None:
        return {}
    if not isinstance(data, Mapping):
        raise TypeError(f"Expected YAML mapping in {path}, got {type(data).__name__}")
    result: dict[str, dict[str, Any]] = {}
    for key, value in data.items():
        if not isinstance(value, Mapping):
            raise TypeError(
                f"Expected mapping for key {key!r} in {path}, "
                f"got {type(value).__name__}"
            )
        result[str(key)] = dict(value)
    return result


def write_yaml_file(
    path: str, data: list[dict[str, Any]] | dict[str, dict[str, Any]]
) -> None:
    """Atomically dump YAML configuration matching HA's ConfigEditor format."""
    write_utf8_file_atomic(path, dump(data))


def sanitize_yaml_value(value: Any) -> Any:
    """Recursively normalize values to plain YAML-serializable Python types."""
    if value is None:
        return None
    if isinstance(value, Enum):
        return sanitize_yaml_value(value.value)
    if isinstance(value, Mapping):
        return {
            sanitize_yaml_value(k): sanitize_yaml_value(v) for k, v in value.items()
        }
    if isinstance(value, (set, frozenset)):
        normalized = [sanitize_yaml_value(v) for v in value]
        try:
            return sorted(normalized)
        except TypeError:
            return sorted(normalized, key=lambda v: (type(v).__name__, repr(v)))
    if isinstance(value, (list, tuple)):
        return [sanitize_yaml_value(v) for v in value]
    # Check bool before int since bool subclasses int.
    if isinstance(value, bool):
        return value
    # HA's load_yaml returns annotatedyaml subclasses (e.g. NodeStrClass) rejected by safe_dump.
    if isinstance(value, str):
        return value if type(value) is str else str(value)
    if isinstance(value, int):
        return value if type(value) is int else int(value)
    if isinstance(value, float):
        return value if type(value) is float else float(value)
    model_dump = getattr(value, "model_dump", None)
    if callable(model_dump):
        return sanitize_yaml_value(model_dump())
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: sanitize_yaml_value(getattr(value, field.name))
            for field in dataclasses.fields(value)
        }
    return value
