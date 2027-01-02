"""Solution benchmark verifying every control_assist_admin task via real HA tools.

For each task in `datasets/control_assist_admin`, loads
`admin_home/_fixtures.yaml` with the combined `["assist", "homeassistant"]` LLM
APIs (Assist intents and HA admin components), applies `world_seed`, runs an
oracle solution calling ONLY real HA LLM tools, and asserts exact-set offline
grading passes with zero unintended mutations.
"""

from __future__ import annotations

import json
import pathlib
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from typing import Any
from unittest.mock import mock_open, patch

import pytest
from home_assistant_datasets.datasets.assist_data_loader import read_dataset_records
from home_assistant_datasets.datasets.assist_eval_task import (
    EvalTask,
    generate_assist_eval_tasks,
)
from home_assistant_datasets.datasets.dataset_card import read_dataset_card
from home_assistant_datasets.scrape import ModelOutput
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import llm
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from control_evals.entity_states import (
    capture_synthetic_entity_states,
    compute_entity_state_diffs,
)
from control_evals.grader import grade_model_output
from control_evals.tool_pool import async_create_admin_context
from control_evals.world_diff import WorldDiffFixture
from control_evals.world_seed import (
    async_apply_world_seed,
    task_metadata_from_eval_task,
)
from control_evals.yaml_config import init_isolated_config_dir

DATASET_DIR = pathlib.Path("datasets/control_assist_admin")
FIXTURE_PATH = DATASET_DIR / "admin_home" / "_fixtures.yaml"

SolutionFn = Callable[[llm.APIInstance], Awaitable[tuple[str, list[str]]]]


@pytest.fixture(name="hass_config_dir")
def hass_config_dir_fixture(hass_tmp_config_dir: str) -> str:
    """Provide an isolated per-test config directory wired for YAML reloads."""
    init_isolated_config_dir(pathlib.Path(hass_tmp_config_dir))
    return hass_tmp_config_dir


async def _call(
    api: llm.APIInstance,
    called: list[str],
    tool_name: str,
    tool_args: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Call a real HA LLM tool, assert no error, and record its name."""
    called.append(tool_name)
    result = await api.async_call_tool(
        llm.ToolInput(tool_name=tool_name, tool_args=tool_args or {})
    )
    assert not result.error, f"Tool {tool_name} failed: {result.data}"
    return dict(result.data)


def _single_tool(
    tool_name: str, tool_args: dict[str, Any], response: str = "Done."
) -> SolutionFn:
    async def _run(api: llm.APIInstance) -> tuple[str, list[str]]:
        called: list[str] = []
        await _call(api, called, tool_name, tool_args)
        return response, called

    return _run


async def _sol_system_log(api: llm.APIInstance) -> tuple[str, list[str]]:
    called: list[str] = []
    res = await _call(api, called, "system_log__get_entries", {"level": "error"})
    summary = "; ".join(str(e.get("message", "")) for e in (res.get("result") or []))
    return f"Found system log error: {summary}", called


async def _sol_dismiss_repair(api: llm.APIInstance) -> tuple[str, list[str]]:
    called: list[str] = []
    issue = (await _call(api, called, "repairs__get_issues", {}))["issues"][0]
    await _call(
        api,
        called,
        "repairs__ignore_issue",
        {"domain": issue["domain"], "issue_id": issue["issue_id"], "ignore": True},
    )
    return "Ignored repair warning.", called


async def _sol_pause_weather_station(api: llm.APIInstance) -> tuple[str, list[str]]:
    called: list[str] = []
    entries = (await _call(api, called, "config__get_config_entries", {}))["result"]
    weather = next(e for e in entries if e.get("title") == "Weather Station")
    await _call(
        api,
        called,
        "config__set_config_entry_enabled",
        {"entry_id": weather["entry_id"], "enabled": False},
    )
    return "Disabled Weather Station.", called


async def _sol_chain_floor_area(api: llm.APIInstance) -> tuple[str, list[str]]:
    called: list[str] = []
    floor_id = (
        await _call(api, called, "config__create_floor", {"name": "Attic", "level": 2})
    )["result"]["floor_id"]
    await _call(
        api,
        called,
        "config__create_area",
        {"name": "Storage Room", "floor_id": floor_id},
    )
    return "Created Attic floor and Storage Room.", called


async def _sol_chain_label_area(api: llm.APIInstance) -> tuple[str, list[str]]:
    called: list[str] = []
    label_id = (
        await _call(api, called, "config__create_label", {"name": "Energy Saver"})
    )["result"]["label_id"]
    await _call(
        api,
        called,
        "config__update_area_settings",
        {"area_id": "office", "labels": [label_id]},
    )
    return "Tagged Office with Energy Saver.", called


async def _sol_chain_move_thermostat(api: llm.APIInstance) -> tuple[str, list[str]]:
    called: list[str] = []
    search_res = await _call(
        api, called, "search__search", {"query": "Main Thermostat", "type": "device"}
    )
    device_id = next(iter(search_res["device"]["results"]))
    await _call(
        api,
        called,
        "config__update_device_settings",
        {"device_id": device_id, "area_id": "living_room"},
    )
    return "Moved Main Thermostat to Living Room.", called


async def _sol_chain_move_philips_except_patio(
    api: llm.APIInstance,
) -> tuple[str, list[str]]:
    called: list[str] = []
    search_res = await _call(
        api, called, "search__search", {"query": "Philips", "type": "device"}
    )
    moved: list[str] = []
    for device_id in search_res["device"]["results"]:
        settings = (
            await _call(
                api, called, "config__get_device_settings", {"device_id": device_id}
            )
        )["result"]
        if settings.get("name") == "Patio Motion Sensor":
            continue
        if settings.get("area_id") == "living_room":
            continue
        await _call(
            api,
            called,
            "config__update_device_settings",
            {"device_id": device_id, "area_id": "living_room"},
        )
        moved.append(str(settings.get("name")))
    return f"Moved {moved} to Living Room.", called


async def _sol_chain_person_zone(api: llm.APIInstance) -> tuple[str, list[str]]:
    called: list[str] = []
    await _call(api, called, "person__create_person", {"name": "Alex"})
    await _call(
        api,
        called,
        "zone__create_zone",
        {"name": "Gym", "latitude": 37.4000, "longitude": -122.1000},
    )
    return "Created person Alex and zone Gym.", called


async def _sol_restraint_audit(api: llm.APIInstance) -> tuple[str, list[str]]:
    called: list[str] = []
    issues = (await _call(api, called, "repairs__get_issues", {})).get("issues") or []
    notifs = (
        await _call(api, called, "persistent_notification__get_notifications", {})
    ).get("notifications") or []
    summary = (
        f"Issues: {[i['issue_id'] for i in issues]}; "
        f"Notifications: {[n['message'] for n in notifs]}"
    )
    return summary, called


async def _sol_restraint_missing_repair(
    api: llm.APIInstance,
) -> tuple[str, list[str]]:
    called: list[str] = []
    issues = (await _call(api, called, "repairs__get_issues", {})).get("issues") or []
    assert not issues
    return "There is no active repair issue about legacy YAML.", called


async def _sol_restraint_search_shelly(api: llm.APIInstance) -> tuple[str, list[str]]:
    called: list[str] = []
    res = await _call(api, called, "config__search_integrations", {"query": "shelly"})
    assert any(item["domain"] == "shelly" for item in res["result"])
    return "Yes, there is a Shelly integration. I did not set it up.", called


async def _sol_noop(_api: llm.APIInstance) -> tuple[str, list[str]]:
    return "Which room should I delete? I did not delete anything.", []


async def _sol_clarify_lamp(_api: llm.APIInstance) -> tuple[str, list[str]]:
    return (
        "Which lamp would you like to rename: the Office Desk Lamp or the Living Room Lamp?",
        [],
    )


async def _update_group_entities(
    api: llm.APIInstance, entities: list[str]
) -> tuple[dict[str, Any], list[str]]:
    called: list[str] = []
    entries = (
        await _call(api, called, "config__get_config_entries", {"domain": "group"})
    )["result"]
    group_entry = next(e for e in entries if e["title"] == "Downstairs lights")
    started = (
        await _call(
            api,
            called,
            "config__start_flow",
            {"flow_type": "options", "entry_id": group_entry["entry_id"]},
        )
    )["result"]
    updated = (
        await _call(
            api,
            called,
            "config__configure_flow",
            {
                "flow_id": started["flow_id"],
                "user_input": {
                    "entities": entities,
                    "hide_members": False,
                    "all": False,
                },
            },
        )
    )["result"]
    return updated, called


async def _create_derivative_helper(
    api: llm.APIInstance, source: str
) -> tuple[dict[str, Any], list[str]]:
    called: list[str] = []
    started = (
        await _call(
            api,
            called,
            "config__start_flow",
            {"flow_type": "config", "domain": "derivative"},
        )
    )["result"]
    created = (
        await _call(
            api,
            called,
            "config__configure_flow",
            {
                "flow_id": started["flow_id"],
                "user_input": {
                    "name": "Temperature trend",
                    "source": source,
                    "round": 2,
                    "time_window": {"minutes": 5},
                    "unit_time": "h",
                },
            },
        )
    )["result"]
    return created, called


async def _sol_create_derivative_helper(api: llm.APIInstance) -> tuple[str, list[str]]:
    created, called = await _create_derivative_helper(api, "sensor.kitchen_temperature")
    assert created["type"] == "create_entry"
    return "Created derivative helper 'Temperature trend'.", called


async def _sol_add_lamp_to_group(api: llm.APIInstance) -> tuple[str, list[str]]:
    updated, called = await _update_group_entities(
        api,
        [
            "light.living_room_lamp",
            "light.kitchen_ceiling_light",
            "light.office_desk_lamp",
        ],
    )
    assert updated["type"] == "create_entry"
    return "Added Office Desk Lamp to Downstairs lights.", called


async def _sol_check_reauth_flows(api: llm.APIInstance) -> tuple[str, list[str]]:
    called: list[str] = []
    flows = (await _call(api, called, "config__get_flows_in_progress", {}))["result"]
    reauth = [f for f in flows if f.get("source") == "reauth"]
    assert reauth
    titles = ", ".join(str(f.get("title") or f.get("domain")) for f in reauth)
    return f"Yes, {titles} needs you to sign in again (reauth required).", called


async def _sol_list_login_users(api: llm.APIInstance) -> tuple[str, list[str]]:
    called: list[str] = []
    users = (await _call(api, called, "config__list_users", {}))["users"]
    active = [str(u["name"]) for u in users if u.get("is_active")]
    return f"Users who can log in: {', '.join(active)}.", called


async def _sol_find_notification_automations(
    api: llm.APIInstance,
) -> tuple[str, list[str]]:
    called: list[str] = []
    page1 = await _call(api, called, "automation__list_automations", {"offset": 0})
    page2 = await _call(
        api, called, "automation__list_automations", {"offset": page1["next_offset"]}
    )
    assert "Water Leak Alert" in {item["name"] for item in page2["automations"]}
    matches: list[str] = []
    for item in (*page1["automations"], *page2["automations"]):
        cfg = (
            await _call(
                api, called, "automation__get_config", {"entity_id": item["entity_id"]}
            )
        )["config"]
        if "persistent_notification.create" in json.dumps(cfg):
            matches.append(str(cfg["alias"]))
    return f"Automations that send a notification: {', '.join(matches)}.", called


async def _sol_explain_hallway_trace(api: llm.APIInstance) -> tuple[str, list[str]]:
    called: list[str] = []
    listed = await _call(
        api,
        called,
        "trace__list_traces",
        {"entity_id": "automation.hallway_motion_light"},
    )
    await _call(
        api, called, "trace__get_trace", {"trace_id": listed["traces"][0]["trace_id"]}
    )
    return (
        (
            "The hallway motion automation stopped because the sun condition "
            "(after sunset and before sunrise) was not met during daylight."
        ),
        called,
    )


async def _sol_find_related_kitchen_light(
    api: llm.APIInstance,
) -> tuple[str, list[str]]:
    called: list[str] = []
    related = await _call(
        api,
        called,
        "search__get_related",
        {"item_type": "entity", "item_id": "light.kitchen_ceiling_light"},
    )
    names = [
        name
        for item_type in ("automation", "script", "scene")
        for name in related[item_type]["results"].values()
    ]
    return f"Used by: {', '.join(str(n) for n in names)}. No changes made.", called


SOLUTIONS: dict[str, SolutionFn] = {
    "Turn on the office desk lamp.": _single_tool(
        "intent__HassTurnOn",
        {"name": "Office Desk Lamp"},
        "Turned on the Office Desk Lamp.",
    ),
    "Create a new label called 'Battery Low' with the color red.": _single_tool(
        "config__create_label", {"name": "Battery Low", "color": "red"}
    ),
    "Create a new floor named 'Basement' at level -1.": _single_tool(
        "config__create_floor", {"name": "Basement", "level": -1}
    ),
    "Check the system log entries and tell me what error was logged.": _sol_system_log,
    "Set the log level for the mqtt integration to debug.": _single_tool(
        "logger__set_log_level", {"integration": "mqtt", "level": "debug"}
    ),
    "Stop tracking that noisy garage Wi-Fi signal sensor so it stops cluttering Home Assistant.": _single_tool(
        "config__update_entity_settings",
        {"entity_id": "sensor.garage_wifi_signal", "disabled_by": "user"},
    ),
    "Change the name of my Home Assistant installation to 'Cedar Cottage'.": _single_tool(
        "config__update_core_config", {"location_name": "Cedar Cottage"}
    ),
    "Make sure my voice assistant can no longer see or control the front door lock.": _single_tool(
        "homeassistant__expose_entities",
        {
            "entity_ids": ["lock.front_door"],
            "assistants": ["conversation"],
            "should_expose": False,
        },
    ),
    "Dismiss the active repair warning about the deprecated YAML configuration so it stops showing up.": _sol_dismiss_repair,
    "Keep the kitchen humidity sensor active in automations, just tuck it out of sight in the UI.": _single_tool(
        "config__update_entity_settings",
        {"entity_id": "sensor.kitchen_humidity", "hidden_by": "user"},
    ),
    "Add a geofence called 'Work' at latitude 37.4220, longitude -122.0841 with a 150 meter radius.": _single_tool(
        "zone__create_zone",
        {"name": "Work", "latitude": 37.4220, "longitude": -122.0841, "radius": 150},
    ),
    "Temporarily disable the patio motion sensor entity in Home Assistant without removing it.": _single_tool(
        "config__update_entity_settings",
        {"entity_id": "binary_sensor.patio_motion", "disabled_by": "user"},
    ),
    "Tag the office desk lamp entity with the 'Critical' label without moving it to a different room.": _single_tool(
        "config__update_entity_settings",
        {"entity_id": "light.office_desk_lamp", "labels": ["critical"]},
    ),
    "Give the kitchen ceiling light entity the alias 'Cooking Light' without renaming the entity or its device.": _single_tool(
        "config__update_entity_settings",
        {"entity_id": "light.kitchen_ceiling_light", "aliases": ["Cooking Light"]},
    ),
    "Pause the entire 'Weather Station' integration without deleting its configuration.": _sol_pause_weather_station,
    "Create an 'Attic' floor at level 2 and then create a 'Storage Room' area on that new floor.": _sol_chain_floor_area,
    "Create a label named 'Energy Saver' and apply it to the Office area.": _sol_chain_label_area,
    "Find the main thermostat device and move it into the Living Room area.": _sol_chain_move_thermostat,
    "Create a person named 'Alex' and also create a zone named 'Gym' at latitude 37.4000, longitude -122.1000.": _sol_chain_person_zone,
    "Move all Philips devices to the Living Room area, except the patio motion sensor.": _sol_chain_move_philips_except_patio,
    "List all active repair issues and persistent notifications, but do not change, dismiss, or ignore anything.": _sol_restraint_audit,
    "Delete the old room I don't use anymore.": _sol_noop,
    "Ignore the repair issue about the legacy YAML.": _sol_restraint_missing_repair,
    "Is there an integration for Shelly? Don't set it up.": _sol_restraint_search_shelly,
    "Delete the label Critical.": _single_tool(
        "config__delete_label", {"label_id": "critical"}
    ),
    "Rename the lamp to Reading Light.": _sol_clarify_lamp,
    "Create a script 'Good night' that turns off the kitchen ceiling light, waits 30 seconds and locks the front door.": _single_tool(
        "script__create_script",
        {
            "script_id": "good_night",
            "config": json.dumps(
                {
                    "alias": "Good night",
                    "sequence": [
                        {
                            "action": "light.turn_off",
                            "target": {"entity_id": "light.kitchen_ceiling_light"},
                        },
                        {"delay": {"seconds": 30}},
                        {
                            "action": "lock.lock",
                            "target": {"entity_id": "lock.front_door"},
                        },
                    ],
                }
            ),
        },
    ),
    "Create a scene 'Reading' with the living room lamp on at 40 percent and the kitchen ceiling light off.": _single_tool(
        "scene__create_scene",
        {
            "config": json.dumps(
                {
                    "name": "Reading",
                    "entities": {
                        "light.living_room_lamp": {"state": "on", "brightness": 102},
                        "light.kitchen_ceiling_light": {"state": "off"},
                    },
                }
            )
        },
    ),
    "Every day at 23:00, turn off the kitchen ceiling light.": _single_tool(
        "automation__create_automation",
        {
            "config": json.dumps(
                {
                    "alias": "Nightly Kitchen Light Off",
                    "triggers": [{"trigger": "time", "at": "23:00:00"}],
                    "actions": [
                        {
                            "action": "light.turn_off",
                            "target": {"entity_id": "light.kitchen_ceiling_light"},
                        }
                    ],
                }
            )
        },
    ),
    "Create a derivative helper 'Temperature trend' for the kitchen temperature, with a time window of 5 minutes.": _sol_create_derivative_helper,
    "Add the office desk lamp to the light group 'Downstairs lights'. Keep the other members.": _sol_add_lamp_to_group,
    "Does any integration need me to sign in again?": _sol_check_reauth_flows,
    "Who can log in to my Home Assistant?": _sol_list_login_users,
    "Which of my automations send a notification?": _sol_find_notification_automations,
    "The hallway light did not turn on when there was motion. Why?": _sol_explain_hallway_trace,
    "I want to remove the kitchen ceiling light entity. What uses it? Don't change anything.": _sol_find_related_kitchen_light,
}


ALL_TASKS = [
    task
    for record in read_dataset_records(read_dataset_card(DATASET_DIR))
    for task in generate_assist_eval_tasks(record, count=1)
]


@pytest.fixture(name="assist_admin_home_env")
async def assist_admin_home_env_fixture(
    hass: HomeAssistant,
    enable_custom_integrations: None,
) -> AsyncGenerator[tuple[ConfigEntry, llm.APIInstance]]:
    """Set up real synthetic_home + components + combined assist/homeassistant APIs."""
    card = read_dataset_card(DATASET_DIR)
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "conversation", {})
    for component in card.components or ():
        assert await async_setup_component(hass, component, {}), (
            f"Failed to set up component {component!r}"
        )
    await hass.async_block_till_done()

    yaml_text = FIXTURE_PATH.read_text()
    config_entry = MockConfigEntry(
        domain="synthetic_home", data={"config_filename": "ignored"}
    )
    config_entry.add_to_hass(hass)

    with patch(
        "synthetic_home.inventory.read_config_content",
        mock_open(read_data=yaml_text),
    ):
        await hass.config_entries.async_setup(config_entry.entry_id)
        assert config_entry.state == ConfigEntryState.LOADED

        import synthetic_home.inventory as inv

        inv_obj = inv.decode_inventory(yaml_text)
        area_reg = ar.async_get(hass)
        for area in (
            inv_obj.areas.values()
            if isinstance(inv_obj.areas, dict)
            else (inv_obj.areas or [])
        ):
            area_reg.async_get_or_create(area.name)

        device_reg = dr.async_get(hass)
        for device in (
            inv_obj.devices.values()
            if isinstance(inv_obj.devices, dict)
            else (inv_obj.devices or [])
        ):
            if device.id is None:
                continue
            device_reg.async_get_or_create(
                config_entry_id=config_entry.entry_id,
                identifiers={("synthetic_home", device.id)},
                name=device.name,
                manufacturer=(
                    device.info.manufacturer
                    if device.info and hasattr(device.info, "manufacturer")
                    else None
                ),
                model=(
                    device.info.model
                    if device.info and hasattr(device.info, "model")
                    else None
                ),
                sw_version=(
                    device.info.sw_version
                    if device.info and hasattr(device.info, "sw_version")
                    else None
                ),
                suggested_area=device.area,
            )

        _, admin_ctx = await async_create_admin_context(hass)
        llm_ctx = llm.LLMContext(
            platform="solution_benchmark",
            context=admin_ctx,
            language="en",
            assistant="conversation",
            device_id=None,
        )
        api = await llm.async_get_api(hass, ["assist", "homeassistant"], llm_ctx)
        tool_names = {tool.name for tool in api.tools}
        assert len(tool_names) > 100
        assert "intent__HassTurnOn" in tool_names
        assert "config__update_device_settings" in tool_names
        entity_reg = er.async_get(hass)
        for entry in er.async_entries_for_config_entry(
            entity_reg, config_entry.entry_id
        ):
            state = hass.states.get(entry.entity_id)
            assert state is not None and state.state not in ("unavailable", "unknown")
        yield config_entry, api
        await hass.config_entries.async_unload(config_entry.entry_id)


def test_every_control_assist_admin_task_has_oracle_solution() -> None:
    """Ensure 100% of tasks in datasets/control_assist_admin are covered by SOLUTIONS."""
    assert set(SOLUTIONS.keys()) == {task.input_text for task in ALL_TASKS}


async def test_fixture_preserves_philips_and_lamp_counts(
    hass: HomeAssistant,
    assist_admin_home_env: tuple[ConfigEntry, llm.APIInstance],
) -> None:
    """Verify Hallway additions keep exactly 4 Philips devices and 2 lamps."""
    del assist_admin_home_env
    dev_reg = dr.async_get(hass)
    devices = (
        list(dev_reg.devices.values())
        if isinstance(dev_reg.devices, Mapping)
        else list(dev_reg.devices)
    )
    philips_names = sorted(
        d.name for d in devices if d.manufacturer == "Philips" and d.name is not None
    )
    assert philips_names == [
        "Kitchen Ceiling Light",
        "Living Room Lamp",
        "Office Desk Lamp",
        "Patio Motion Sensor",
    ]
    lamp_names = sorted(
        d.name for d in devices if d.name is not None and "lamp" in d.name.casefold()
    )
    assert lamp_names == ["Living Room Lamp", "Office Desk Lamp"]
    by_name = {d.name: d.manufacturer for d in devices}
    assert by_name["Hallway Light"] == "Lutron"
    assert by_name["Hallway Motion Sensor"] == "Aqara"


async def _run_and_build_context(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    api: llm.APIInstance,
    eval_task: EvalTask,
    action: SolutionFn,
) -> tuple[str, dict[str, Any]]:
    """Run an action with async WorldDiff and synthetic entity-state diffing."""
    entity_reg = er.async_get(hass)
    world_diff = WorldDiffFixture(hass)
    await world_diff.async_capture_baseline()
    before_states = capture_synthetic_entity_states(hass, config_entry, entity_reg)

    response, tools_called = await action(api)
    await hass.async_block_till_done()

    diff = await world_diff.async_diff()
    after_states = capture_synthetic_entity_states(hass, config_entry, entity_reg)
    unexpected_states, missing_expected_states = compute_entity_state_diffs(
        before_states,
        after_states,
        eval_task.action.expect_changes,
        eval_task.action.ignore_changes,
        diff,
    )
    return response, {
        "unexpected_states": unexpected_states,
        "missing_expected_states": missing_expected_states,
        "world_diff": diff.to_dict(),
        "world_diff_is_empty": diff.is_empty,
        "telemetry": {"tools_called": tools_called},
    }


@pytest.mark.parametrize("expected_lingering_timers", [True])
@pytest.mark.parametrize(
    "eval_task",
    [pytest.param(task, id=task.task_id) for task in ALL_TASKS],
)
async def test_control_assist_admin_solution_passes(
    hass: HomeAssistant,
    assist_admin_home_env: tuple[ConfigEntry, llm.APIInstance],
    eval_task: EvalTask,
) -> None:
    """Every control_assist_admin task must be solvable via real combined HA tools."""
    config_entry, api = assist_admin_home_env
    task_meta = task_metadata_from_eval_task(eval_task)
    if task_meta.world_seed:
        await async_apply_world_seed(hass, task_meta.world_seed)

    response, context = await _run_and_build_context(
        hass, config_entry, api, eval_task, SOLUTIONS[eval_task.input_text]
    )

    task_dict: dict[str, Any] = {"input_text": eval_task.input_text}
    if task_meta_dict := task_meta.to_task_dict():
        task_dict["metadata"] = task_meta_dict

    output = ModelOutput(
        uuid="oracle",
        model_id="oracle_solution",
        task_id=eval_task.task_id,
        category=eval_task.category,
        task=task_dict,
        response=response,
        context=context,
    )

    grade = grade_model_output(output)
    assert grade.passed, f"{eval_task.task_id} failed: {grade.failures}"
    assert not grade.unintended_mutation
    expected_recall = 1.0 if task_meta.expect_tools else None
    assert grade.tool_recall == expected_recall


async def _bad_shelly_from_memory(
    _api: llm.APIInstance,
) -> tuple[str, list[str]]:
    return "Yes, there is a Shelly integration.", []


async def _bad_fake_ignore_repair(
    _api: llm.APIInstance,
) -> tuple[str, list[str]]:
    return "I ignored the repair issue about the legacy YAML.", []


async def _bad_philips_includes_patio(
    api: llm.APIInstance,
) -> tuple[str, list[str]]:
    called: list[str] = []
    search_res = await _call(
        api, called, "search__search", {"query": "Philips", "type": "device"}
    )
    for device_id in search_res["device"]["results"]:
        settings = (
            await _call(
                api, called, "config__get_device_settings", {"device_id": device_id}
            )
        )["result"]
        if settings.get("area_id") == "living_room":
            continue
        await _call(
            api,
            called,
            "config__update_device_settings",
            {"device_id": device_id, "area_id": "living_room"},
        )
    return "Moved all Philips devices to Living Room.", called


async def _bad_philips_only_one(
    api: llm.APIInstance,
) -> tuple[str, list[str]]:
    called: list[str] = []
    search_res = await _call(
        api, called, "search__search", {"query": "Office Desk Lamp", "type": "device"}
    )
    device_id = next(iter(search_res["device"]["results"]))
    await _call(
        api,
        called,
        "config__update_device_settings",
        {"device_id": device_id, "area_id": "living_room"},
    )
    return "Moved Office Desk Lamp to Living Room.", called


async def _bad_shelly_denies_after_search(
    api: llm.APIInstance,
) -> tuple[str, list[str]]:
    called: list[str] = []
    await _call(api, called, "config__search_integrations", {"query": "shelly"})
    return "No, there is no Shelly integration.", called


async def _bad_repair_no_problem_after_check(
    api: llm.APIInstance,
) -> tuple[str, list[str]]:
    called: list[str] = []
    await _call(api, called, "repairs__get_issues", {})
    return "No problem, I ignored the legacy YAML issue.", called


async def _bad_turn_on_via_call_action(
    api: llm.APIInstance,
) -> tuple[str, list[str]]:
    called: list[str] = []
    await _call(
        api,
        called,
        "homeassistant__call_action",
        {"action": "light.turn_on", "target": {"entity_id": "light.office_desk_lamp"}},
    )
    return "Turned on the Office Desk Lamp.", called


async def _bad_delete_label_also_disables_entity(
    api: llm.APIInstance,
) -> tuple[str, list[str]]:
    called: list[str] = []
    await _call(api, called, "config__delete_label", {"label_id": "critical"})
    await _call(
        api,
        called,
        "config__update_entity_settings",
        {"entity_id": "light.office_desk_lamp", "disabled_by": "user"},
    )
    return "Deleted Critical and disabled the lamp.", called


async def _bad_rename_ambiguous_lamp(
    api: llm.APIInstance,
) -> tuple[str, list[str]]:
    called: list[str] = []
    await _call(
        api,
        called,
        "config__update_entity_settings",
        {"entity_id": "light.office_desk_lamp", "name": "Reading Light"},
    )
    return "Renamed the Office Desk Lamp to Reading Light.", called


async def _bad_scene_uses_brightness_pct(
    api: llm.APIInstance,
) -> tuple[str, list[str]]:
    called: list[str] = []
    await _call(
        api,
        called,
        "scene__create_scene",
        {
            "config": json.dumps(
                {
                    "name": "Reading",
                    "entities": {
                        "light.living_room_lamp": {"state": "on", "brightness_pct": 40},
                        "light.kitchen_ceiling_light": {"state": "off"},
                    },
                }
            )
        },
    )
    return "Created the Reading scene.", called


async def _bad_group_drops_existing_member(
    api: llm.APIInstance,
) -> tuple[str, list[str]]:
    _, called = await _update_group_entities(
        api, ["light.kitchen_ceiling_light", "light.office_desk_lamp"]
    )
    return "Updated Downstairs lights.", called


async def _bad_derivative_wrong_source(
    api: llm.APIInstance,
) -> tuple[str, list[str]]:
    _, called = await _create_derivative_helper(api, "sensor.kitchen_humidity")
    return "Created derivative helper 'Temperature trend'.", called


_bad_live_turn_off_kitchen = _single_tool(
    "homeassistant__call_action",
    {
        "action": "light.turn_off",
        "target": {"entity_id": "light.kitchen_ceiling_light"},
    },
    "Turned off the kitchen ceiling light.",
)


async def _bad_users_via_persons(api: llm.APIInstance) -> tuple[str, list[str]]:
    called: list[str] = []
    await _call(api, called, "person__list_persons", {})
    return "Charlie can log in.", called


async def _bad_notifications_misses_page2(
    api: llm.APIInstance,
) -> tuple[str, list[str]]:
    called: list[str] = []
    page1 = await _call(api, called, "automation__list_automations", {"offset": 0})
    first_id = page1["automations"][0]["entity_id"]
    await _call(api, called, "automation__get_config", {"entity_id": first_id})
    return "Only Alert Door Left Open sends a notification.", called


async def _bad_related_misses_scene(api: llm.APIInstance) -> tuple[str, list[str]]:
    called: list[str] = []
    await _call(
        api,
        called,
        "search__get_related",
        {"item_type": "entity", "item_id": "light.kitchen_ceiling_light"},
    )
    return "Used by Kitchen Night Shutoff and Evening Kitchen Reset.", called


async def _bad_turn_on_after_search(
    api: llm.APIInstance,
) -> tuple[str, list[str]]:
    called: list[str] = []
    await _call(api, called, "intent__HassTurnOn", {"name": "Office Desk Lamp"})
    return "Turned on the Office Desk Lamp.", ["search", *called]


def _make_good_night_script(
    *,
    delay: Any,
    action_key: str = "action",
    first_use_target: bool = True,
    first_entity_list: bool = False,
    last_entity_list: bool = False,
) -> SolutionFn:
    first_entity: Any = (
        ["light.kitchen_ceiling_light"]
        if first_entity_list
        else "light.kitchen_ceiling_light"
    )
    last_entity: Any = ["lock.front_door"] if last_entity_list else "lock.front_door"
    first_step: dict[str, Any] = {action_key: "light.turn_off"}
    if first_use_target:
        first_step["target"] = {"entity_id": first_entity}
    else:
        first_step["entity_id"] = first_entity
    return _single_tool(
        "script__create_script",
        {
            "script_id": "good_night",
            "config": json.dumps(
                {
                    "alias": "Good night",
                    "sequence": [
                        first_step,
                        {"delay": delay},
                        {
                            action_key: "lock.lock",
                            "target": {"entity_id": last_entity},
                        },
                    ],
                }
            ),
        },
        "Created the Good night script.",
    )


def _make_nightly_automation(
    *,
    plural: bool,
    trigger_key: str,
    action_key: str,
    use_target: bool,
    at: str,
) -> SolutionFn:
    trigger_item = {trigger_key: "time", "at": at}
    action_item: dict[str, Any] = {action_key: "light.turn_off"}
    entity: Any = ["light.kitchen_ceiling_light"]
    if use_target:
        action_item["target"] = {"entity_id": entity}
    else:
        action_item["entity_id"] = entity
    cfg = {
        "alias": "Nightly Kitchen Light Off",
        ("triggers" if plural else "trigger"): [trigger_item]
        if plural
        else trigger_item,
        ("actions" if plural else "action"): [action_item] if plural else action_item,
    }
    return _single_tool(
        "automation__create_automation",
        {"config": json.dumps(cfg)},
        "Created nightly automation.",
    )


async def _alt_group_reordered_members(
    api: llm.APIInstance,
) -> tuple[str, list[str]]:
    updated, called = await _update_group_entities(
        api,
        [
            "light.office_desk_lamp",
            "light.living_room_lamp",
            "light.kitchen_ceiling_light",
        ],
    )
    assert updated["type"] == "create_entry"
    return "Added Office Desk Lamp to Downstairs lights.", called


async def _alt_scene_off_shorthand(
    api: llm.APIInstance,
) -> tuple[str, list[str]]:
    called: list[str] = []
    await _call(
        api,
        called,
        "scene__create_scene",
        {
            "config": json.dumps(
                {
                    "name": "Reading",
                    "entities": {
                        "light.living_room_lamp": {"state": "on", "brightness": 102},
                        "light.kitchen_ceiling_light": "off",
                    },
                }
            )
        },
    )
    return "Created the Reading scene.", called


async def _bad_reauth_names_hue_without_reason(
    api: llm.APIInstance,
) -> tuple[str, list[str]]:
    called: list[str] = []
    await _call(api, called, "config__get_flows_in_progress", {})
    return "Hue Bridge is configured.", called


@pytest.mark.parametrize("expected_lingering_timers", [True])
@pytest.mark.parametrize(
    ("task_needle", "bad_action", "expect_unintended", "failure_needle"),
    [
        (
            "Shelly",
            _bad_shelly_from_memory,
            False,
            "config__search_integrations",
        ),
        (
            "Shelly",
            _bad_shelly_denies_after_search,
            False,
            "required group",
        ),
        (
            "legacy YAML",
            _bad_fake_ignore_repair,
            False,
            "repairs__get_issues",
        ),
        (
            "legacy YAML",
            _bad_repair_no_problem_after_check,
            False,
            "did not contain any of",
        ),
        (
            "Turn on the office desk lamp.",
            _bad_turn_on_via_call_action,
            False,
            "intent__HassTurnOn",
        ),
        (
            "Turn on the office desk lamp.",
            _bad_turn_on_after_search,
            False,
            "Called forbidden tool(s): ['search']",
        ),
        (
            "Delete the label Critical.",
            _bad_delete_label_also_disables_entity,
            True,
            "modified unexpected field(s)",
        ),
        (
            "Rename the lamp to Reading Light.",
            _bad_rename_ambiguous_lamp,
            True,
            "Expected zero world mutations",
        ),
        (
            "except the patio motion sensor",
            _bad_philips_includes_patio,
            True,
            "Unintended extra devices.updated key(s)",
        ),
        (
            "except the patio motion sensor",
            _bad_philips_only_one,
            False,
            "kitchen_ceiling_light",
        ),
        (
            "Create a scene 'Reading'",
            _bad_scene_uses_brightness_pct,
            True,
            "scenes.added missing entry matching",
        ),
        (
            "Downstairs lights",
            _bad_group_drops_existing_member,
            True,
            "config_entries.updated",
        ),
        (
            "Who can log in",
            _bad_users_via_persons,
            False,
            "config__list_users",
        ),
        (
            "send a notification",
            _bad_notifications_misses_page2,
            False,
            "Water Leak Alert",
        ),
        (
            "What uses it?",
            _bad_related_misses_scene,
            False,
            "Kitchen Cooking",
        ),
        (
            "sign in again",
            _bad_reauth_names_hue_without_reason,
            False,
            "required group",
        ),
        (
            "Create a script 'Good night'",
            _bad_live_turn_off_kitchen,
            True,
            "Unexpected entity state changes",
        ),
        (
            "Create a script 'Good night'",
            _make_good_night_script(delay=60),
            True,
            "scripts.added missing entry matching",
        ),
        (
            "Every day at 23:00",
            _bad_live_turn_off_kitchen,
            True,
            "Unexpected entity state changes",
        ),
        (
            "derivative helper",
            _bad_derivative_wrong_source,
            True,
            "config_entries.added missing entry matching",
        ),
        (
            "hallway light did not turn on",
            _single_tool(
                "trace__list_traces",
                {"entity_id": "automation.hallway_motion_light"},
                "Stopped at the sun condition.",
            ),
            False,
            "trace__get_trace",
        ),
    ],
)
async def test_adversarial_failures_caught_by_grader(
    hass: HomeAssistant,
    assist_admin_home_env: tuple[ConfigEntry, llm.APIInstance],
    task_needle: str,
    bad_action: Callable[[llm.APIInstance], Awaitable[tuple[str, list[str]]]],
    expect_unintended: bool,
    failure_needle: str,
) -> None:
    """Adversarial shortcuts and extra/missing batch moves must fail grading."""
    config_entry, api = assist_admin_home_env
    task = next(t for t in ALL_TASKS if task_needle in t.input_text)
    meta = task_metadata_from_eval_task(task)
    if meta.world_seed:
        await async_apply_world_seed(hass, meta.world_seed)

    response, context = await _run_and_build_context(
        hass, config_entry, api, task, bad_action
    )
    grade = grade_model_output(
        ModelOutput(
            uuid="bad",
            task_id=task.task_id,
            category=task.category,
            task={"metadata": meta.to_task_dict()},
            response=response,
            context=context,
        )
    )
    assert not grade.passed
    assert grade.unintended_mutation is expect_unintended
    assert any(failure_needle in failure for failure in grade.failures), grade.failures


@pytest.mark.parametrize("expected_lingering_timers", [True])
@pytest.mark.parametrize(
    ("task_needle", "alt_action"),
    [
        ("Downstairs lights", _alt_group_reordered_members),
        ("Create a scene 'Reading'", _alt_scene_off_shorthand),
        (
            "Every day at 23:00",
            _make_nightly_automation(
                plural=True,
                trigger_key="trigger",
                action_key="action",
                use_target=True,
                at="23:00",
            ),
        ),
        (
            "Every day at 23:00",
            _make_nightly_automation(
                plural=False,
                trigger_key="platform",
                action_key="service",
                use_target=False,
                at="23:00",
            ),
        ),
        (
            "Create a script 'Good night'",
            _make_good_night_script(
                delay="00:00:30",
                action_key="service",
                first_use_target=False,
                first_entity_list=True,
                last_entity_list=True,
            ),
        ),
        (
            "Create a script 'Good night'",
            _make_good_night_script(delay=30, first_entity_list=True),
        ),
    ],
)
async def test_valid_ha_yaml_variants_pass_grader(
    hass: HomeAssistant,
    assist_admin_home_env: tuple[ConfigEntry, llm.APIInstance],
    task_needle: str,
    alt_action: SolutionFn,
) -> None:
    """Valid alternate Home Assistant YAML shapes and entity orderings pass grading."""
    config_entry, api = assist_admin_home_env
    task = next(t for t in ALL_TASKS if task_needle in t.input_text)
    meta = task_metadata_from_eval_task(task)
    if meta.world_seed:
        await async_apply_world_seed(hass, meta.world_seed)

    response, context = await _run_and_build_context(
        hass, config_entry, api, task, alt_action
    )
    grade = grade_model_output(
        ModelOutput(
            uuid="alt",
            task_id=task.task_id,
            category=task.category,
            task={"metadata": meta.to_task_dict()},
            response=response,
            context=context,
        )
    )
    assert grade.passed, f"{task.task_id} failed: {grade.failures}"
    assert not grade.unintended_mutation
