"""Runtime and YAML-backed world seeders for automations, scripts, scenes, traces, flows, and users."""

from __future__ import annotations

import datetime
import pathlib
import re
import uuid
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

import probatio
from homeassistant.auth.const import GROUP_ID_ADMIN, GROUP_ID_USER
from homeassistant.auth.models import Credentials
from homeassistant.config import (
    AUTOMATION_CONFIG_PATH,
    SCENE_CONFIG_PATH,
    SCRIPT_CONFIG_PATH,
)
from homeassistant.config_entries import (
    SOURCE_IGNORE,
    SOURCE_RECONFIGURE,
    SOURCE_USER,
    ConfigEntry,
    ConfigEntryDisabler,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowContext,
)
from homeassistant.const import CONF_ID, STATE_UNAVAILABLE
from homeassistant.core import DOMAIN as HOMEASSISTANT_DOMAIN
from homeassistant.core import HomeAssistant, split_entity_id
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.llm import SHORT_ID_MIN_LENGTH
from homeassistant.util import dt as dt_util
from homeassistant.util import ulid as ulid_util

from control_evals.yaml_config import (
    load_yaml_dict,
    load_yaml_list,
    verify_yaml_include,
    write_yaml_file,
)

__all__ = [
    "expand_automation_entries",
    "seed_automations",
    "seed_config_entries",
    "seed_flows_in_progress",
    "seed_scenes",
    "seed_scripts",
    "seed_traces",
    "seed_users",
]

_REPEAT_INDEX_RE = re.compile(r"(?<!\{)\{i(?::([^{}]*))?\}(?!\})")
_RESERVED_SCRIPT_IDS = frozenset({"reload", "turn_off", "turn_on", "toggle"})


def _normalize_iso_timestamp(value: Any, fallback: str) -> str:
    """Format a datetime or ISO string with 'T' separator for trace ordering."""
    if value is None:
        return fallback
    if isinstance(value, datetime.datetime):
        return value.isoformat()
    return dt_util.parse_datetime(str(value), raise_on_error=True).isoformat()


def _require_list(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise TypeError(f"{label} must be a list, got {type(value).__name__}")
    return value


def _require_mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise TypeError(f"{label} must be a mapping, got {type(value).__name__}")
    return value


def _substitute_repeat_index(value: Any, index: int) -> Any:
    """Substitute only `{i}` / `{i:<fmt>}` placeholders, preserving Jinja `{{ ... }}`."""
    if isinstance(value, str):
        return _REPEAT_INDEX_RE.sub(
            lambda match: format(index, match.group(1) or ""), value
        )
    if isinstance(value, Mapping):
        return {
            _substitute_repeat_index(k, index): _substitute_repeat_index(v, index)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_substitute_repeat_index(item, index) for item in value]
    return value


def expand_automation_entries(raw_items: list[Any]) -> list[dict[str, Any]]:
    """Expand explicit automation dicts and `{repeat, template}` blocks (1-indexed)."""
    expanded: list[dict[str, Any]] = []
    for idx, raw_item in enumerate(raw_items):
        item = _require_mapping(raw_item, f"world_seed.automations[{idx}]")
        if "repeat" in item or "template" in item:
            if set(item.keys()) != {"repeat", "template"}:
                raise ValueError(
                    f"world_seed.automations[{idx}] repeat entry must contain only "
                    f"'repeat' and 'template', got {sorted(item.keys())}"
                )
            repeat = item["repeat"]
            if isinstance(repeat, bool) or not isinstance(repeat, int) or repeat < 1:
                raise ValueError(
                    f"world_seed.automations[{idx}].repeat must be a positive integer, "
                    f"got {repeat!r}"
                )
            template = _require_mapping(
                item["template"], f"world_seed.automations[{idx}].template"
            )
            for i in range(1, repeat + 1):
                expanded.append(_substitute_repeat_index(dict(template), i))
        else:
            expanded.append(dict(item))
    return expanded


async def _prepare_yaml_domain(
    hass: HomeAssistant, domain: str, config_filename: str, seed_key: str
) -> str:
    """Verify component is loaded and `configuration.yaml` includes `config_filename`."""
    if domain not in hass.config.components:
        raise ValueError(f"{seed_key} specified but {domain!r} component is not loaded")
    await hass.async_add_executor_job(
        verify_yaml_include,
        pathlib.Path(hass.config.config_dir),
        domain,
        config_filename,
    )
    return hass.config.path(config_filename)


async def _reload_and_verify_yaml_entities(
    hass: HomeAssistant,
    domain: str,
    platform: str,
    item_ids: list[str],
    seed_key: str,
) -> None:
    """Reload a YAML-backed domain and verify every seeded item loaded cleanly."""
    # Wait for async setup tasks (notably scene platform registration) before reload.
    await hass.async_block_till_done()
    await hass.services.async_call(domain, "reload", blocking=True)
    await hass.async_block_till_done()

    ent_reg = er.async_get(hass)
    for item_id in item_ids:
        entity_id = ent_reg.async_get_entity_id(domain, platform, item_id)
        state = hass.states.get(entity_id) if entity_id is not None else None
        if entity_id is None or state is None or state.state == STATE_UNAVAILABLE:
            raise ValueError(
                f"{seed_key} failed to load item id={item_id!r} "
                f"(entity_id={entity_id!r}, state={state.state if state else None!r})"
            )


async def _seed_id_based_yaml(
    hass: HomeAssistant,
    *,
    domain: str,
    config_filename: str,
    platform: str,
    items: list[dict[str, Any]],
) -> None:
    """Merge ID-based items into YAML, reload once, and verify entities loaded."""
    seed_key = f"world_seed.{domain}s"
    target_path = await _prepare_yaml_domain(hass, domain, config_filename, seed_key)

    normalized_items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, raw_item in enumerate(items):
        item = dict(_require_mapping(raw_item, f"{seed_key}[{idx}]"))
        item_id = str(item.get(CONF_ID) or uuid.uuid4().hex)
        if item_id in seen_ids:
            raise ValueError(f"{seed_key} contains duplicate id {item_id!r}")
        seen_ids.add(item_id)
        item[CONF_ID] = item_id
        normalized_items.append(item)

    existing = await hass.async_add_executor_job(load_yaml_list, target_path)
    merged_by_id: dict[str, dict[str, Any]] = {}
    for idx, entry in enumerate(existing):
        raw_id = entry.get(CONF_ID)
        if raw_id is None or not str(raw_id):
            raise ValueError(
                f"{config_filename}[{idx}] is missing an 'id' field required "
                "for stable WorldDiff"
            )
        merged_by_id[str(raw_id)] = entry
    for item in normalized_items:
        merged_by_id[str(item[CONF_ID])] = item

    await hass.async_add_executor_job(
        write_yaml_file, target_path, list(merged_by_id.values())
    )
    await _reload_and_verify_yaml_entities(
        hass,
        domain,
        platform,
        [str(item[CONF_ID]) for item in normalized_items],
        seed_key,
    )


async def seed_automations(hass: HomeAssistant, raw_automations: Any) -> None:
    """Seed automation configs (including `{repeat, template}` blocks) and reload."""
    expanded = expand_automation_entries(
        _require_list(raw_automations, "world_seed.automations")
    )
    await _seed_id_based_yaml(
        hass,
        domain="automation",
        config_filename=AUTOMATION_CONFIG_PATH,
        platform="automation",
        items=expanded,
    )


async def seed_scenes(hass: HomeAssistant, raw_scenes: Any) -> None:
    """Seed scene configs into `scenes.yaml` and reload."""
    await _seed_id_based_yaml(
        hass,
        domain="scene",
        config_filename=SCENE_CONFIG_PATH,
        platform=HOMEASSISTANT_DOMAIN,
        items=_require_list(raw_scenes, "world_seed.scenes"),
    )


async def seed_scripts(hass: HomeAssistant, raw_scripts: Any) -> None:
    """Seed script configs (`script_id` -> config) into `scripts.yaml` and reload."""
    scripts_map = _require_mapping(raw_scripts, "world_seed.scripts")
    seed_key = "world_seed.scripts"
    target_path = await _prepare_yaml_domain(
        hass, "script", SCRIPT_CONFIG_PATH, seed_key
    )

    seeded: dict[str, dict[str, Any]] = {}
    for script_id, cfg in scripts_map.items():
        key = str(script_id)
        try:
            cv.slug(key)
        except probatio.Invalid as err:
            raise ValueError(f"{seed_key} invalid script_id {key!r}") from err
        if key in _RESERVED_SCRIPT_IDS:
            raise ValueError(f"{seed_key} invalid script_id {key!r}")
        seeded[key] = dict(_require_mapping(cfg, f"{seed_key}[{key!r}]"))

    existing = await hass.async_add_executor_job(load_yaml_dict, target_path)
    existing.update(seeded)
    await hass.async_add_executor_job(write_yaml_file, target_path, existing)
    await _reload_and_verify_yaml_entities(
        hass, "script", "script", list(seeded), seed_key
    )


async def seed_config_entries(hass: HomeAssistant, raw_entries: Any) -> None:
    """Seed fake registry entries or live set-up entries (`setup: true`)."""
    for raw_entry in _require_list(raw_entries, "world_seed.config_entries"):
        entry_cfg = _require_mapping(raw_entry, "world_seed.config_entries entry")
        disabled_by = entry_cfg.get("disabled_by")
        should_setup = bool(entry_cfg.get("setup", False))
        source = str(entry_cfg.get("source", SOURCE_USER))
        domain = str(entry_cfg.get("domain") or "").strip()
        title = str(entry_cfg.get("title") or "").strip()
        if not domain or not title:
            raise ValueError(
                "world_seed.config_entries entry requires non-empty 'domain' and 'title'"
            )
        raw_data = entry_cfg.get("data")
        raw_options = entry_cfg.get("options")
        entry = ConfigEntry(
            version=int(entry_cfg.get("version", 1)),
            minor_version=int(entry_cfg.get("minor_version", 1)),
            domain=domain,
            title=title,
            data=(
                dict(_require_mapping(raw_data, "world_seed.config_entries.data"))
                if raw_data is not None
                else {}
            ),
            options=(
                dict(_require_mapping(raw_options, "world_seed.config_entries.options"))
                if raw_options is not None
                else {}
            ),
            source=source,
            unique_id=entry_cfg.get("unique_id"),
            discovery_keys=MappingProxyType({}),
            subentries_data=None,
            disabled_by=ConfigEntryDisabler(disabled_by) if disabled_by else None,
        )
        if not should_setup:
            hass.config_entries._entries[entry.entry_id] = entry
            continue
        if domain not in hass.config.components:
            raise ValueError(
                f"world_seed.config_entries[{entry.title!r}] sets setup=true "
                f"but {domain!r} component is not loaded"
            )
        await hass.config_entries.async_add(entry)
        await hass.async_block_till_done()
        if (
            disabled_by is None
            and source != SOURCE_IGNORE
            and entry.state is not ConfigEntryState.LOADED
        ):
            raise ValueError(
                f"world_seed.config_entries[{entry.title!r}] failed to load "
                f"(state={entry.state.value!r})"
            )


def _resolve_trace_target(
    hass: HomeAssistant, trace_cfg: Mapping[str, Any], trace_domains: tuple[str, ...]
) -> tuple[str, str]:
    """Resolve `(domain, item_id)` from `entity_id` or explicit `domain` + `item_id`."""
    if (entity_id := trace_cfg.get("entity_id")) is not None:
        entity_id_str = str(entity_id)
        domain = split_entity_id(entity_id_str)[0]
        if domain not in trace_domains:
            raise ValueError(
                f"world_seed.traces unsupported domain {domain!r} for {entity_id_str!r}"
            )
        entry = er.async_get(hass).async_get(entity_id_str)
        if entry is None or entry.platform != domain:
            raise ValueError(
                f"world_seed.traces references unknown or non-traceable entity_id "
                f"{entity_id_str!r}"
            )
        return domain, entry.unique_id

    domain = str(trace_cfg.get("domain") or "")
    item_id = str(trace_cfg.get("item_id") or "")
    if domain not in trace_domains or not item_id:
        raise ValueError(
            "world_seed.traces entry must provide 'entity_id' or valid "
            f"'domain' (one of {trace_domains}) and non-empty 'item_id'"
        )
    return domain, item_id


def _build_trace_map(
    trace_cfg: Mapping[str, Any], default_timestamp: str
) -> dict[str, list[dict[str, Any]]]:
    """Build HA `extended_dict['trace']` mapping from `steps` or `trace`."""
    has_steps = "steps" in trace_cfg
    has_trace = "trace" in trace_cfg
    if has_steps and has_trace:
        raise ValueError(
            "world_seed.traces entry cannot specify both 'steps' and 'trace'"
        )
    if has_trace:
        raw_trace = _require_mapping(trace_cfg["trace"], "world_seed.traces 'trace'")
        trace_map: dict[str, list[dict[str, Any]]] = {}
        for path, elements in raw_trace.items():
            normalized_steps: list[dict[str, Any]] = []
            for idx, raw_element in enumerate(
                _require_list(elements, f"world_seed.traces.trace[{path!r}]")
            ):
                step_dict = dict(
                    _require_mapping(
                        raw_element, f"world_seed.traces.trace[{path!r}][{idx}]"
                    )
                )
                step_dict["path"] = str(path)
                step_dict["timestamp"] = _normalize_iso_timestamp(
                    step_dict.get("timestamp"), default_timestamp
                )
                normalized_steps.append(step_dict)
            trace_map[str(path)] = normalized_steps
        return trace_map

    trace_map = {}
    for step in trace_cfg.get("steps") or []:
        if not isinstance(step, Mapping) or not step.get("path"):
            raise ValueError(
                "world_seed.traces each step must be a mapping with 'path'"
            )
        step_dict = dict(step)
        path = str(step_dict["path"])
        step_dict["timestamp"] = _normalize_iso_timestamp(
            step_dict.get("timestamp"), default_timestamp
        )
        trace_map.setdefault(path, []).append(step_dict)
    return trace_map


async def seed_traces(hass: HomeAssistant, raw_traces: Any) -> None:
    """Seed stored automation/script traces into HA's `trace` component."""
    from homeassistant.components.trace.const import DATA_TRACE, TRACE_DOMAINS
    from homeassistant.components.trace.models import RestoredTrace
    from homeassistant.components.trace.util import (
        _async_store_restored_trace,
        async_restore_traces,
    )

    raw_trace_list = _require_list(raw_traces, "world_seed.traces")
    if "trace" not in hass.config.components or DATA_TRACE not in hass.data:
        raise ValueError(
            "world_seed.traces specified but 'trace' component is not loaded"
        )

    await async_restore_traces(hass)
    seen_suffixes: dict[str, set[str]] = {}
    for existing_key, existing_buckets in hass.data[DATA_TRACE].items():
        existing_domain = existing_key.split(".", 1)[0]
        seen_suffixes.setdefault(existing_domain, set()).update(
            existing_trace.run_id[-SHORT_ID_MIN_LENGTH:]
            for existing_trace in existing_buckets.all_traces()
        )

    for raw_trace_cfg in raw_trace_list:
        trace_cfg = _require_mapping(raw_trace_cfg, "world_seed.traces entry")
        domain, item_id = _resolve_trace_target(hass, trace_cfg, TRACE_DOMAINS)
        run_id = str(trace_cfg.get("run_id") or uuid.uuid4().hex)
        if len(run_id) < SHORT_ID_MIN_LENGTH:
            raise ValueError(
                f"world_seed.traces run_id {run_id!r} must be at least "
                f"{SHORT_ID_MIN_LENGTH} characters"
            )
        suffix = run_id[-SHORT_ID_MIN_LENGTH:]
        domain_suffixes = seen_suffixes.setdefault(domain, set())
        if suffix in domain_suffixes:
            raise ValueError(
                f"world_seed.traces duplicate short trace suffix {suffix!r} "
                f"for domain {domain!r}"
            )
        domain_suffixes.add(suffix)

        now_iso = dt_util.utcnow().isoformat()
        start_iso = _normalize_iso_timestamp(trace_cfg.get("start"), now_iso)
        finish_iso = _normalize_iso_timestamp(trace_cfg.get("finish"), start_iso)

        trace_map = _build_trace_map(trace_cfg, start_iso)
        last_step = trace_cfg.get("last_step")
        if last_step is None and trace_map:
            last_step = list(trace_map)[-1]

        short_dict: dict[str, Any] = {
            "last_step": last_step,
            "run_id": run_id,
            "state": str(trace_cfg.get("state", "stopped")),
            "script_execution": trace_cfg.get("script_execution"),
            "timestamp": {"start": start_iso, "finish": finish_iso},
            "domain": domain,
            "item_id": item_id,
        }
        if trace_cfg.get("trigger") is not None:
            short_dict["trigger"] = trace_cfg["trigger"]
        if trace_cfg.get("not_triggered"):
            short_dict["not_triggered"] = True
        # RestoredTrace checks `"error" in short_dict` to pick the error bucket.
        if trace_cfg.get("error") is not None:
            short_dict["error"] = str(trace_cfg["error"])

        raw_ctx_val = trace_cfg.get("context")
        raw_ctx = (
            _require_mapping(raw_ctx_val, "world_seed.traces.context")
            if raw_ctx_val is not None
            else {}
        )
        raw_cfg_val = trace_cfg.get("config")
        config_dict = (
            dict(_require_mapping(raw_cfg_val, "world_seed.traces.config"))
            if raw_cfg_val is not None
            else {}
        )
        context_dict = {
            "id": str(raw_ctx.get("id") or uuid.uuid4().hex),
            "user_id": raw_ctx.get("user_id"),
            "parent_id": raw_ctx.get("parent_id"),
        }
        extended_dict: dict[str, Any] = {
            **short_dict,
            "trace": trace_map,
            "config": config_dict,
            "blueprint_inputs": trace_cfg.get("blueprint_inputs"),
            "context": context_dict,
        }
        trace = RestoredTrace(
            {"short_dict": short_dict, "extended_dict": extended_dict}
        )
        _async_store_restored_trace(hass, trace)


# Do not pass `domain=` here or ConfigFlow.__init_subclass__ clobbers global HANDLERS.
class _SeededConfigFlow(ConfigFlow):
    """Lightweight in-progress config flow placeholder for seeded eval state."""


async def seed_flows_in_progress(hass: HomeAssistant, raw_flows: Any) -> None:
    """Register non-user-initiated config flows in `hass.config_entries.flow`."""
    raw_flow_list = _require_list(raw_flows, "world_seed.flows_in_progress")
    flow_mgr = hass.config_entries.flow
    seen_suffixes: dict[str, set[str]] = {}
    for existing in flow_mgr.async_progress(include_uninitialized=True):
        seen_suffixes.setdefault(existing["handler"], set()).add(
            existing["flow_id"][-SHORT_ID_MIN_LENGTH:]
        )

    for raw_flow_cfg in raw_flow_list:
        flow_cfg = _require_mapping(raw_flow_cfg, "world_seed.flows_in_progress entry")
        domain = str(flow_cfg.get("domain") or "").strip()
        source = str(flow_cfg.get("source") or "").strip()
        if not domain:
            raise ValueError("world_seed.flows_in_progress entry requires 'domain'")
        if not source or source in (SOURCE_USER, SOURCE_RECONFIGURE):
            raise ValueError(
                f"world_seed.flows_in_progress invalid source {source!r}; "
                "expected a non-user-initiated source (e.g. 'reauth' or 'discovery')"
            )

        flow_id = str(flow_cfg.get("flow_id") or ulid_util.secure_ulid_now())
        if len(flow_id) < SHORT_ID_MIN_LENGTH:
            raise ValueError(
                f"world_seed.flows_in_progress flow_id {flow_id!r} must be at least "
                f"{SHORT_ID_MIN_LENGTH} characters"
            )
        suffix = flow_id[-SHORT_ID_MIN_LENGTH:]
        handler_suffixes = seen_suffixes.setdefault(domain, set())
        if suffix in handler_suffixes:
            raise ValueError(
                f"world_seed.flows_in_progress duplicate short flow suffix {suffix!r} "
                f"for domain {domain!r}"
            )
        handler_suffixes.add(suffix)

        context: ConfigFlowContext = {"source": source}
        if (title_placeholders := flow_cfg.get("title_placeholders")) is not None:
            context["title_placeholders"] = dict(
                _require_mapping(
                    title_placeholders,
                    "world_seed.flows_in_progress.title_placeholders",
                )
            )

        entry_id = flow_cfg.get("entry_id")
        entry_title = flow_cfg.get("entry_title")
        if entry_id is not None and entry_title is not None:
            raise ValueError(
                "world_seed.flows_in_progress cannot specify both 'entry_id' and 'entry_title'"
            )
        if entry_id is not None:
            entry = hass.config_entries.async_get_entry(str(entry_id))
            if entry is None or entry.domain != domain:
                raise ValueError(
                    f"world_seed.flows_in_progress references unknown entry_id "
                    f"{entry_id!r} for domain {domain!r}"
                )
            context["entry_id"] = entry.entry_id
        elif entry_title is not None:
            matches = [
                candidate
                for candidate in hass.config_entries.async_entries(
                    domain, include_ignore=True, include_disabled=True
                )
                if candidate.title == str(entry_title)
            ]
            if len(matches) != 1:
                raise ValueError(
                    f"world_seed.flows_in_progress entry_title {entry_title!r} "
                    f"for domain {domain!r} matched {len(matches)} entries; expected 1"
                )
            context["entry_id"] = matches[0].entry_id

        step_id = str(
            flow_cfg.get("step_id")
            or ("reauth_confirm" if source == "reauth" else "confirm")
        )
        flow = _SeededConfigFlow()
        flow.hass = hass
        flow.handler = domain
        flow.flow_id = flow_id
        flow.context = context
        flow.init_data = None
        flow.cur_step = {
            "type": FlowResultType.FORM,
            "flow_id": flow_id,
            "handler": domain,
            "step_id": step_id,
        }

        async def _show_seeded_step(
            user_input: dict[str, Any] | None = None,
            *,
            _flow: _SeededConfigFlow = flow,
            _step_id: str = step_id,
        ) -> Any:
            return _flow.async_show_form(step_id=_step_id)

        setattr(flow, f"async_step_{step_id}", _show_seeded_step)
        flow_mgr._async_add_flow_progress(flow)


async def seed_users(hass: HomeAssistant, raw_users: Any) -> None:
    """Seed non-system Home Assistant auth users."""
    for raw_user_cfg in _require_list(raw_users, "world_seed.users"):
        user_cfg = _require_mapping(raw_user_cfg, "world_seed.users entry")
        name = str(user_cfg.get("name") or "").strip()
        if not name:
            raise ValueError("world_seed.users entry requires non-empty 'name'")
        is_admin = bool(user_cfg.get("is_admin", False))
        is_active = bool(user_cfg.get("is_active", True))
        local_only = bool(user_cfg.get("local_only", False))
        group_ids = [GROUP_ID_ADMIN] if is_admin else [GROUP_ID_USER]

        user = await hass.auth.async_create_user(
            name,
            group_ids=group_ids,
            local_only=local_only,
        )
        if username := user_cfg.get("username"):
            credentials = Credentials(
                auth_provider_type="homeassistant",
                auth_provider_id=None,
                data={"username": str(username)},
            )
            await hass.auth.async_link_user(user, credentials)
        if not is_active:
            if user.is_owner:
                raise ValueError(
                    f"world_seed.users cannot deactivate owner user {name!r}; "
                    "ensure an active user exists before seeding an inactive user"
                )
            await hass.auth.async_deactivate_user(user)
