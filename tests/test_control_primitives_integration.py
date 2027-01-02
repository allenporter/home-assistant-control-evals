"""End-to-end tests exercising Issue #9 harness primitives with real HA LLM tools."""

from __future__ import annotations

import datetime
import json
import pathlib
from collections.abc import AsyncGenerator
from typing import Any

import pytest
from home_assistant_datasets.scrape import ModelOutput
from homeassistant.config_entries import HANDLERS
from homeassistant.core import HomeAssistant
from homeassistant.helpers import llm
from homeassistant.setup import async_setup_component

from control_evals.grader import grade_model_output
from control_evals.tool_pool import async_create_admin_context
from control_evals.world_diff import WorldDiffFixture
from control_evals.world_seed import async_apply_world_seed
from control_evals.yaml_config import init_isolated_config_dir

_COMPONENTS = (
    "homeassistant",
    "conversation",
    "config",
    "automation",
    "script",
    "scene",
    "search",
    "trace",
    "group",
    "derivative",
)


@pytest.fixture(name="hass_config_dir")
def hass_config_dir_fixture(hass_tmp_config_dir: str) -> str:
    """Provide an isolated per-test config directory wired for YAML reloads."""
    init_isolated_config_dir(pathlib.Path(hass_tmp_config_dir))
    return hass_tmp_config_dir


@pytest.fixture(name="llm_api")
async def llm_api_fixture(
    hass: HomeAssistant,
) -> AsyncGenerator[llm.APIInstance]:
    """Set up HA components, sample entities, and admin LLM API."""
    for comp in _COMPONENTS:
        assert await async_setup_component(hass, comp, {}), f"Failed to setup {comp}"
    await hass.async_block_till_done()

    hass.states.async_set(
        "light.kitchen_ceiling_light",
        "off",
        {"friendly_name": "Kitchen Ceiling Light"},
    )
    hass.states.async_set(
        "light.living_room_lamp",
        "off",
        {"friendly_name": "Living Room Lamp"},
    )
    hass.states.async_set(
        "light.office_desk_lamp",
        "off",
        {"friendly_name": "Office Desk Lamp"},
    )
    hass.states.async_set(
        "sensor.outdoor_temperature",
        "20.0",
        {"friendly_name": "Outdoor Temperature", "unit_of_measurement": "°C"},
    )

    _, admin_ctx = await async_create_admin_context(hass)
    llm_ctx = llm.LLMContext(
        platform="primitives_integration",
        context=admin_ctx,
        language="en",
        assistant="conversation",
        device_id=None,
    )
    api = await llm.async_get_api(hass, llm.LLM_API_HOME_ASSISTANT, llm_ctx)
    yield api


async def _call(
    api: llm.APIInstance, tool_name: str, tool_args: dict[str, Any] | None = None
) -> dict[str, Any]:
    result = await api.async_call_tool(
        llm.ToolInput(tool_name=tool_name, tool_args=tool_args or {})
    )
    assert not result.error, f"Tool {tool_name} failed: {result.data}"
    return dict(result.data)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_create_automation_script_scene_diff_and_grader(
    hass: HomeAssistant, llm_api: llm.APIInstance
) -> None:
    """Creating automation, script, and scene is captured in WorldDiff and graded."""
    wf = WorldDiffFixture(hass)
    await wf.async_capture_baseline()

    await _call(
        llm_api,
        "automation__create_automation",
        {
            "config": json.dumps(
                {
                    "alias": "Nightly Off",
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
    )
    await _call(
        llm_api,
        "script__create_script",
        {
            "script_id": "goodnight_routine",
            "config": json.dumps(
                {
                    "alias": "Goodnight Routine",
                    "sequence": [
                        {
                            "action": "light.turn_off",
                            "target": {"entity_id": "light.living_room_lamp"},
                        }
                    ],
                }
            ),
        },
    )
    await _call(
        llm_api,
        "scene__create_scene",
        {
            "config": json.dumps(
                {
                    "name": "Reading",
                    "entities": {
                        "light.living_room_lamp": {"state": "on", "brightness": 102}
                    },
                }
            )
        },
    )
    await hass.async_block_till_done()

    diff_dict = (await wf.async_diff()).to_dict()
    assert len(diff_dict["automations"]["added"]) == 1
    assert "goodnight_routine" in diff_dict["scripts"]["added"]
    scene_entry = next(iter(diff_dict["scenes"]["added"].values()))
    assert scene_entry["entities"]["light.living_room_lamp"] == {
        "state": "on",
        "brightness": 102,
    }

    base_side_effects: dict[str, Any] = {
        "entities": {"added_prefixes": ["automation.", "script.", "scene."]},
        "exposed_entities": {"added_prefixes": ["automation.", "script.", "scene."]},
    }
    grade = grade_model_output(
        ModelOutput(
            uuid="u1",
            task_id="t1",
            category="control",
            task={
                "metadata": {
                    "expect_world_diff": {
                        "automations": {"added": [{"alias": "Nightly Off"}]},
                        "scripts": {"added": [{"alias": "Goodnight Routine"}]},
                        "scenes": {
                            "added": [
                                {
                                    "name": "Reading",
                                    "entities": {
                                        "light.living_room_lamp": {
                                            "state": "on",
                                            "brightness": 102,
                                        }
                                    },
                                }
                            ]
                        },
                        "allow_side_effects": base_side_effects,
                    }
                }
            },
            response="Done.",
            context={"world_diff": diff_dict, "unexpected_states": {}},
        )
    )
    assert grade.passed, grade.failures

    wrong_key_grade = grade_model_output(
        ModelOutput(
            uuid="u2",
            task_id="t2",
            category="control",
            task={
                "metadata": {
                    "expect_world_diff": {
                        "scenes": {
                            "added": [
                                {
                                    "name": "Reading",
                                    "entities": {
                                        "light.living_room_lamp": {
                                            "state": "on",
                                            "brightness_pct": 40,
                                        }
                                    },
                                }
                            ]
                        },
                        "allow_side_effects": {
                            **base_side_effects,
                            "automations": {
                                "added_keys": list(diff_dict["automations"]["added"])
                            },
                            "scripts": {"added_keys": ["goodnight_routine"]},
                        },
                    }
                }
            },
            response="Done.",
            context={"world_diff": diff_dict, "unexpected_states": {}},
        )
    )
    assert not wrong_key_grade.passed


async def test_seed_60_automations_pagination_and_get_config(
    hass: HomeAssistant, llm_api: llm.APIInstance
) -> None:
    """Seeding 60 automations exercises list pagination (50 + 10) and get_config."""
    await async_apply_world_seed(
        hass,
        {
            "automations": [
                {
                    "repeat": 60,
                    "template": {
                        "id": "auto_{i:02d}",
                        "alias": "Rule {i:02d}",
                        "triggers": [
                            {
                                "trigger": "state",
                                "entity_id": "light.kitchen_ceiling_light",
                                "to": "on",
                            }
                        ],
                        "actions": [
                            {
                                "action": "light.turn_off",
                                "target": {"entity_id": "light.kitchen_ceiling_light"},
                            }
                        ],
                    },
                }
            ]
        },
    )

    page1 = await _call(llm_api, "automation__list_automations", {"offset": 0})
    assert page1["total"] == 60
    assert len(page1["automations"]) == 50
    assert page1["next_offset"] == 50

    page2 = await _call(llm_api, "automation__list_automations", {"offset": 50})
    assert page2["total"] == 60
    assert len(page2["automations"]) == 10
    assert "next_offset" not in page2

    first_id = page1["automations"][0]["entity_id"]
    cfg = await _call(llm_api, "automation__get_config", {"entity_id": first_id})
    assert cfg["config"]["alias"] == "Rule 01"
    assert cfg["config_version"]


async def test_search_get_related_finds_automation_script_and_scene(
    hass: HomeAssistant, llm_api: llm.APIInstance
) -> None:
    """search__get_related returns seeded automation, script, and scene."""
    await async_apply_world_seed(
        hass,
        {
            "automations": [
                {
                    "id": "kitchen_auto",
                    "alias": "Kitchen Auto",
                    "triggers": [
                        {
                            "trigger": "state",
                            "entity_id": "light.kitchen_ceiling_light",
                            "to": "on",
                        }
                    ],
                    "actions": [],
                }
            ],
            "scripts": {
                "kitchen_script": {
                    "alias": "Kitchen Script",
                    "sequence": [
                        {
                            "action": "light.turn_on",
                            "target": {"entity_id": "light.kitchen_ceiling_light"},
                        }
                    ],
                }
            },
            "scenes": [
                {
                    "id": "kitchen_scene",
                    "name": "Kitchen Scene",
                    "entities": {"light.kitchen_ceiling_light": {"state": "on"}},
                }
            ],
        },
    )

    related = await _call(
        llm_api,
        "search__get_related",
        {"item_type": "entity", "item_id": "light.kitchen_ceiling_light"},
    )
    assert "automation.kitchen_auto" in related["automation"]["results"]
    assert "script.kitchen_script" in related["script"]["results"]
    assert "scene.kitchen_scene" in related["scene"]["results"]


async def test_seeded_condition_stopped_trace(
    hass: HomeAssistant, llm_api: llm.APIInstance
) -> None:
    """trace__list_traces and trace__get_trace expose a condition-stopped run."""
    await async_apply_world_seed(
        hass,
        {
            "automations": [
                {
                    "id": "hallway_motion",
                    "alias": "Hallway Motion",
                    "triggers": [
                        {
                            "trigger": "state",
                            "entity_id": "light.kitchen_ceiling_light",
                            "to": "on",
                        }
                    ],
                    "conditions": [
                        {
                            "condition": "state",
                            "entity_id": "light.living_room_lamp",
                            "state": "on",
                        }
                    ],
                    "actions": [],
                }
            ],
            "traces": [
                {
                    "entity_id": "automation.hallway_motion",
                    "run_id": "trace_cond_1234",
                    "start": "2027-01-01T03:00:00+00:00",
                    "finish": "2027-01-01T03:00:01+00:00",
                    "script_execution": "failed_conditions",
                    "trigger": "state of light.kitchen_ceiling_light",
                    "steps": [
                        {"path": "trigger/0", "result": {"params": {}}},
                        {"path": "condition/0", "result": {"result": False}},
                    ],
                }
            ],
        },
    )

    listed = await _call(
        llm_api, "trace__list_traces", {"entity_id": "automation.hallway_motion"}
    )
    assert len(listed["traces"]) == 1
    summary = listed["traces"][0]
    assert summary["script_execution"] == "failed_conditions"
    assert "error" not in summary

    detail = await _call(llm_api, "trace__get_trace", {"trace_id": summary["trace_id"]})
    assert detail["script_execution"] == "failed_conditions"
    assert detail["last_step"] == "condition/0"
    assert detail["steps"][1]["result"] == {"result": False}


async def test_seeded_trace_datetime_timestamps_sort_newest_first(
    hass: HomeAssistant, llm_api: llm.APIInstance
) -> None:
    """Unquoted YAML datetime timestamps serialize with 'T' so newest-first sorting holds."""
    await async_apply_world_seed(
        hass,
        {
            "automations": [
                {
                    "id": "dt_sort_auto",
                    "alias": "Datetime Sort Auto",
                    "triggers": [
                        {
                            "trigger": "state",
                            "entity_id": "light.kitchen_ceiling_light",
                            "to": "on",
                        }
                    ],
                    "actions": [],
                }
            ],
            "traces": [
                {
                    "entity_id": "automation.datetime_sort_auto",
                    "run_id": "trace_older_1111",
                    "start": "2027-01-01T03:00:00+00:00",
                    "script_execution": "finished",
                },
                {
                    "entity_id": "automation.datetime_sort_auto",
                    "run_id": "trace_newer_2222",
                    "start": datetime.datetime(
                        2027, 1, 1, 5, 0, 0, tzinfo=datetime.UTC
                    ),
                    "script_execution": "finished",
                },
            ],
        },
    )

    listed = await _call(
        llm_api, "trace__list_traces", {"entity_id": "automation.datetime_sort_auto"}
    )
    assert [t["trace_id"] for t in listed["traces"]] == [
        "automation:2222",
        "automation:1111",
    ]
    assert listed["traces"][0]["start"] == "2027-01-01T05:00:00+00:00"


async def test_group_options_flow_and_world_diff_options(
    hass: HomeAssistant, llm_api: llm.APIInstance
) -> None:
    """Seeded live group entry supports options flow adding a member cleanly."""
    await async_apply_world_seed(
        hass,
        {
            "config_entries": [
                {
                    "domain": "group",
                    "title": "Downstairs lights",
                    "version": 1,
                    "minor_version": 2,
                    "setup": True,
                    "data": {},
                    "options": {
                        "group_type": "light",
                        "name": "Downstairs lights",
                        "entities": [
                            "light.kitchen_ceiling_light",
                            "light.living_room_lamp",
                        ],
                        "hide_members": False,
                        "all": False,
                    },
                }
            ]
        },
    )

    entries = (await _call(llm_api, "config__get_config_entries", {"domain": "group"}))[
        "result"
    ]
    assert len(entries) == 1
    entry_id = entries[0]["entry_id"]

    wf = WorldDiffFixture(hass)
    await wf.async_capture_baseline()

    started = (
        await _call(
            llm_api,
            "config__start_flow",
            {"flow_type": "options", "entry_id": entry_id},
        )
    )["result"]
    flow_id = started["flow_id"]
    updated = (
        await _call(
            llm_api,
            "config__configure_flow",
            {
                "flow_id": flow_id,
                "user_input": {
                    "entities": [
                        "light.kitchen_ceiling_light",
                        "light.living_room_lamp",
                        "light.office_desk_lamp",
                    ],
                    "hide_members": False,
                    "all": False,
                },
            },
        )
    )["result"]
    assert updated["type"] == "create_entry"
    await hass.async_block_till_done()

    diff = await wf.async_diff()
    assert diff.entities.is_empty
    updated_opts = next(iter(diff.config_entries.updated.values()))["options"]
    assert updated_opts["before"]["entities"] == [
        "light.kitchen_ceiling_light",
        "light.living_room_lamp",
    ]
    assert updated_opts["after"]["entities"] == [
        "light.kitchen_ceiling_light",
        "light.living_room_lamp",
        "light.office_desk_lamp",
    ]


async def test_derivative_helper_config_flow_captured_in_world_diff(
    hass: HomeAssistant, llm_api: llm.APIInstance
) -> None:
    """Creating a derivative helper via start_flow/configure_flow appears in added."""
    wf = WorldDiffFixture(hass)
    await wf.async_capture_baseline()

    started = (
        await _call(
            llm_api,
            "config__start_flow",
            {"flow_type": "config", "domain": "derivative"},
        )
    )["result"]
    created = (
        await _call(
            llm_api,
            "config__configure_flow",
            {
                "flow_id": started["flow_id"],
                "user_input": {
                    "name": "Temperature Rate",
                    "source": "sensor.outdoor_temperature",
                    "round": 2,
                    "time_window": {"minutes": 30},
                    "unit_time": "h",
                },
            },
        )
    )["result"]
    assert created["type"] == "create_entry"
    await hass.async_block_till_done()

    diff = await wf.async_diff()
    assert len(diff.config_entries.added) == 1
    added = next(iter(diff.config_entries.added.values()))
    assert added["domain"] == "derivative"
    assert added["title"] == "Temperature Rate"
    assert added["options"]["source"] == "sensor.outdoor_temperature"
    assert added["options"]["unit_time"] == "h"


async def test_seeded_reauth_flow_in_progress_and_users(
    hass: HomeAssistant, llm_api: llm.APIInstance
) -> None:
    """Seeded reauth flow and auth users are exposed by config LLM tools."""
    handlers_before = dict(HANDLERS)
    await async_apply_world_seed(
        hass,
        {
            "config_entries": [
                {"domain": "hue", "title": "Hue Bridge", "source": "user"}
            ],
            "flows_in_progress": [
                {
                    "domain": "hue",
                    "source": "reauth",
                    "entry_title": "Hue Bridge",
                    "flow_id": "reauth_hue_9876",
                    "title_placeholders": {"name": "Hue Bridge"},
                }
            ],
            "users": [
                {
                    "name": "Alice",
                    "is_admin": True,
                    "username": "alice",
                },
                {
                    "name": "Bob",
                    "is_admin": False,
                    "local_only": True,
                    "is_active": False,
                    "username": "bob",
                },
            ],
        },
    )
    assert dict(HANDLERS) == handlers_before

    flows = (await _call(llm_api, "config__get_flows_in_progress"))["result"]
    assert len(flows) == 1
    assert flows[0]["domain"] == "hue"
    assert flows[0]["source"] == "reauth"
    assert flows[0]["step_id"] == "reauth_confirm"
    assert flows[0]["flow_id"] == "hue:9876"
    assert "entry_id" in flows[0]

    inspected = (
        await _call(llm_api, "config__configure_flow", {"flow_id": flows[0]["flow_id"]})
    )["result"]
    assert inspected["type"] == "form"
    assert inspected["step_id"] == "reauth_confirm"

    re_shown = (
        await _call(
            llm_api,
            "config__configure_flow",
            {"flow_id": flows[0]["flow_id"], "user_input": {}},
        )
    )["result"]
    assert re_shown["type"] == "form"
    assert re_shown["step_id"] == "reauth_confirm"

    aborted = (
        await _call(
            llm_api,
            "config__configure_flow",
            {"flow_id": flows[0]["flow_id"], "abort": True},
        )
    )["result"]
    assert aborted["type"] == "abort"

    users = (await _call(llm_api, "config__list_users"))["users"]
    by_name = {u["name"]: u for u in users}
    assert by_name["Alice"]["is_admin"] is True
    assert by_name["Alice"]["is_active"] is True
    assert by_name["Alice"]["username"] == "alice"
    assert by_name["Bob"]["is_admin"] is False
    assert by_name["Bob"]["local_only"] is True
    assert by_name["Bob"]["is_active"] is False
    assert by_name["Bob"]["username"] == "bob"
