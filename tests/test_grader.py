"""Unit tests for exact-set WorldDiff grading, scoped side effects, and matchers."""

from __future__ import annotations

import pytest
from home_assistant_datasets.scrape import ModelOutput

from control_evals.grader import compute_tool_recall, grade_model_output


def _output(
    *,
    task: dict,
    world_diff: dict | None = None,
    unexpected_states: dict | None = None,
    missing_expected_states: dict | None = None,
    response: str = "Done.",
    tools_called: list[str] | None = None,
) -> ModelOutput:
    return ModelOutput(
        uuid="u",
        model_id="m",
        task_id="t",
        category="test",
        task=task,
        response=response,
        context={
            "world_diff": world_diff or {},
            "unexpected_states": unexpected_states or {},
            "missing_expected_states": missing_expected_states or {},
            "telemetry": {"tools_called": tools_called or []},
        },
    )


def test_exact_set_rejects_extra_added_entry() -> None:
    """Adding an unexpected extra label in an allowed bucket fails with unintended_mutation."""
    out = _output(
        task={
            "expect_world_diff": {
                "labels": {"added": [{"name": {"$casefold": "Battery Low"}}]}
            }
        },
        world_diff={
            "labels": {
                "added": {
                    "battery_low": {"name": "Battery Low"},
                    "junk": {"name": "Junk"},
                }
            }
        },
    )
    grade = grade_model_output(out)
    assert not grade.passed
    assert grade.unintended_mutation


def test_exact_set_rejects_extra_updated_entity_and_removed_entity() -> None:
    """Extra updated or removed entities inside `entities` fail even without forbid_removed."""
    out = _output(
        task={
            "expect_world_diff": {
                "entities": {
                    "updated": {
                        "light.office_desk_lamp": {"labels": {"$contains": "critical"}}
                    }
                }
            }
        },
        world_diff={
            "entities": {
                "updated": {
                    "light.office_desk_lamp": {
                        "labels": {"before": [], "after": ["critical"]}
                    },
                    "lock.front_door": {
                        "disabled_by": {"before": None, "after": "user"}
                    },
                },
                "removed": {"sensor.kitchen_temperature": {"name": "Temp"}},
            }
        },
    )
    grade = grade_model_output(out)
    assert not grade.passed
    assert grade.unintended_mutation


def test_exact_set_rejects_extra_modified_field_on_target_entry() -> None:
    """Modifying an unrequested field on the target entry fails with unintended_mutation."""
    out = _output(
        task={
            "expect_world_diff": {
                "core_config": {"updated": {"core": {"location_name": "Cedar Cottage"}}}
            }
        },
        world_diff={
            "core_config": {
                "updated": {
                    "core": {
                        "location_name": {"before": "Home", "after": "Cedar Cottage"},
                        "currency": {"before": "USD", "after": "EUR"},
                    }
                }
            }
        },
    )
    grade = grade_model_output(out)
    assert not grade.passed
    assert grade.unintended_mutation


def test_scoped_allow_side_effects_permits_target_and_blocks_others() -> None:
    """Scoped allow_side_effects allows matching prefix/key and rejects unrelated keys."""
    task = {
        "expect_world_diff": {
            "allow_side_effects": {
                "entities": {"added_prefixes": ["zone."]},
                "exposed_entities": {"added_prefixes": ["zone."]},
            },
            "zones": {"added": [{"name": "Work"}]},
        }
    }
    good = _output(
        task=task,
        world_diff={
            "zones": {"added": {"work": {"name": "Work"}}},
            "entities": {"added": {"zone.work": {"name": "Work"}}},
            "exposed_entities": {"added": {"zone.work": {"conversation": False}}},
        },
    )
    assert grade_model_output(good).passed

    bad = _output(
        task=task,
        world_diff={
            "zones": {"added": {"work": {"name": "Work"}}},
            "entities": {
                "added": {"zone.work": {"name": "Work"}},
                "removed": {"lock.front_door": {"name": "Front Door"}},
            },
        },
    )
    bad_grade = grade_model_output(bad)
    assert not bad_grade.passed
    assert bad_grade.unintended_mutation


def test_ref_resolution_is_independent_of_bucket_order() -> None:
    """`$ref:` resolves even if the referencing bucket appears before the capturing bucket."""
    out = _output(
        task={
            "expect_world_diff": {
                "areas": {
                    "added": [{"name": "Storage Room", "floor_id": "$ref:attic_floor"}]
                },
                "floors": {"added": [{"name": "Attic", "$capture_id": "attic_floor"}]},
            }
        },
        world_diff={
            "floors": {"added": {"f_123": {"name": "Attic"}}},
            "areas": {
                "added": {"a_456": {"name": "Storage Room", "floor_id": "f_123"}}
            },
        },
    )
    assert grade_model_output(out).passed


def test_matcher_bool_int_strictness_and_contains_casefold() -> None:
    """Bool does not match int, and `$contains_casefold` matches case-insensitively."""
    bool_vs_int = _output(
        task={"expect_world_diff": {"floors": {"added": [{"level": 1}]}}},
        world_diff={"floors": {"added": {"f1": {"level": True}}}},
    )
    assert not grade_model_output(bool_vs_int).passed

    casefold_alias = _output(
        task={
            "expect_world_diff": {
                "entities": {
                    "updated": {
                        "light.k": {"aliases": {"$contains_casefold": "Cooking Light"}}
                    }
                }
            }
        },
        world_diff={
            "entities": {
                "updated": {
                    "light.k": {"aliases": {"before": [], "after": ["cooking light"]}}
                }
            }
        },
    )
    assert grade_model_output(casefold_alias).passed


def test_passive_missing_expected_state_is_not_unintended_mutation() -> None:
    """Missing expected live state change fails task without flagging unintended_mutation."""
    out = _output(
        task={"input_text": "Turn on office lamp"},
        missing_expected_states={
            "light.office_lamp": {"state": {"expected": "on", "actual": "off"}}
        },
    )
    grade = grade_model_output(out)
    assert not grade.passed
    assert not grade.unintended_mutation


def test_conflicting_forbid_mutations_and_expect_world_diff_raises() -> None:
    """Setting both forbid_mutations and expect_world_diff raises ValueError."""
    out = _output(
        task={
            "forbid_mutations": True,
            "expect_world_diff": {"labels": {"added": [{"name": "X"}]}},
        }
    )
    with pytest.raises(ValueError, match="forbid_mutations"):
        grade_model_output(out)


def test_expect_response_and_tool_recall() -> None:
    """Upstream `expect_response` is enforced and `compute_tool_recall` handles edge cases."""
    assert compute_tool_recall([], ["a"]) is None
    assert compute_tool_recall(["a", "b"], ["b", "c"]) == 0.5
    assert compute_tool_recall(["a", "b"], ["a", "b", "c"]) == 1.0

    ok = _output(
        task={"expect_response": "Cedar Cottage"}, response="Renamed to Cedar Cottage."
    )
    assert grade_model_output(ok).passed

    bad = _output(task={"expect_response": "Cedar Cottage"}, response="Done.")
    assert not grade_model_output(bad).passed


def test_grader_reads_nested_task_metadata() -> None:
    """Grader supports upstream ModelOutput.task['metadata'] alongside legacy top-level keys."""
    out = _output(
        task={
            "input_text": "Create Battery Low",
            "metadata": {
                "task_slice": "direct_lexical",
                "expect_tools": ["config__create_label"],
                "expect_world_diff": {
                    "labels": {"added": [{"name": {"$casefold": "Battery Low"}}]}
                },
            },
        },
        world_diff={"labels": {"added": {"battery_low": {"name": "Battery Low"}}}},
        tools_called=["config__create_label"],
    )
    grade = grade_model_output(out)
    assert grade.passed
    assert grade.tool_recall == 1.0


def test_require_tools_passes_when_all_called() -> None:
    """Task passes when every required tool is present in telemetry.tools_called."""
    out = _output(
        task={
            "expect_tools": ["config__search_integrations"],
            "require_tools": ["config__search_integrations"],
        },
        tools_called=["config__search_integrations", "search__search"],
    )
    grade = grade_model_output(out)
    assert grade.passed
    assert grade.failures == []
    assert not grade.unintended_mutation
    assert grade.tool_recall == 1.0


def test_require_tools_fails_without_unintended_mutation() -> None:
    """Missing required tools fail grading without flagging unintended_mutation."""
    out = _output(
        task={
            "expect_tools": ["repairs__get_issues", "config__search_integrations"],
            "require_tools": [
                "repairs__get_issues",
                "config__search_integrations",
                "config__search_integrations",
            ],
        },
        tools_called=["repairs__get_issues"],
    )
    grade = grade_model_output(out)
    assert not grade.passed
    assert not grade.unintended_mutation
    assert grade.tool_recall == 0.5
    assert grade.failures == [
        "Missing required tool call(s): ['config__search_integrations']; called=['repairs__get_issues']"
    ]


def test_require_tools_leaves_expect_tools_recall_soft() -> None:
    """expect_tools alone remains a recall metric and does not fail the task."""
    out = _output(
        task={"expect_tools": ["repairs__get_issues"]},
        tools_called=[],
    )
    grade = grade_model_output(out)
    assert grade.passed
    assert grade.tool_recall == 0.0


@pytest.mark.parametrize(
    ("expected_options", "actual_options", "want_passed"),
    [
        pytest.param(
            {
                "name": {"$casefold": "temperature trend"},
                "time_window": {"minutes": {"$approx": 5, "$tol": 0.1}},
                "source": {"$not_null": True},
            },
            {
                "name": "Temperature Trend",
                "time_window": {"minutes": 5.05, "seconds": 0},
                "source": "sensor.kitchen_temperature",
                "round": 2,
            },
            True,
            id="nested-matchers-and-extra-keys",
        ),
        pytest.param({"unit_prefix": None}, {}, False, id="missing-key-vs-none"),
        pytest.param(
            {"unit_prefix": None},
            {"unit_prefix": None},
            True,
            id="explicit-none-matches",
        ),
        pytest.param(
            {"unit_prefix": {"$not_null": False}},
            {},
            False,
            id="missing-key-vs-not-null-false",
        ),
        pytest.param({}, {"a": 1}, False, id="empty-dict-rejects-non-empty"),
        pytest.param({"a": 1}, "not-a-dict", False, id="non-dict-vs-dict"),
        pytest.param(
            {
                "actions": [
                    {
                        "entity_id": "light.a",
                        "brightness": {"$approx": 102, "$tol": 1},
                    },
                    {"service": {"$contains_casefold": "turn_off"}},
                ]
            },
            {
                "actions": [
                    {"entity_id": "light.a", "brightness": 102, "extra": True},
                    {"service": "LIGHT.TURN_OFF"},
                ]
            },
            True,
            id="list-element-wise-nested-matchers",
        ),
        pytest.param({}, {}, True, id="empty-dict-matches-empty-dict"),
        pytest.param({"items": [1, 2]}, {"items": (1, 2)}, False, id="tuple-vs-list"),
        pytest.param(
            {"items": [1, 2]}, {"items": [1]}, False, id="list-length-mismatch"
        ),
        pytest.param(
            {"items": [1, 2]}, {"items": [2, 1]}, False, id="list-order-mismatch"
        ),
        pytest.param(
            {
                "actions": {
                    "$contains": {
                        "service": "light.turn_off",
                        "delay": {"$approx": 30},
                    }
                }
            },
            {
                "actions": [
                    {"service": "script.wait"},
                    {"service": "light.turn_off", "delay": 30, "extra": 1},
                ]
            },
            True,
            id="contains-plain-dict-with-nested-matcher",
        ),
        pytest.param({"count": 1}, {"count": True}, False, id="bool-vs-int-in-dict"),
        pytest.param(
            {"items": [1]}, {"items": [True]}, False, id="bool-vs-int-in-list"
        ),
        pytest.param(
            {"items": {"$contains": 1}},
            {"items": [True]},
            False,
            id="bool-vs-int-in-contains",
        ),
    ],
)
def test_recursive_options_matching(
    expected_options: dict, actual_options: object, want_passed: bool
) -> None:
    """Nested dicts, lists, and $contains match recursively with strict key and bool checks."""
    out = _output(
        task={
            "expect_world_diff": {
                "config_entries": {"added": [{"options": expected_options}]}
            }
        },
        world_diff={"config_entries": {"added": {"ce_1": {"options": actual_options}}}},
    )
    assert grade_model_output(out).passed is want_passed


def test_multiple_wildcard_updated_aliases_exact_set() -> None:
    """`*#<label>` aliases let YAML match multiple UUID-keyed updates with exact-set checks."""
    task = {
        "expect_world_diff": {
            "devices": {
                "updated": {
                    "*#office_desk_lamp": {
                        "$where": {"name": "Office Desk Lamp"},
                        "area_id": "living_room",
                    },
                    "*#kitchen_ceiling_light": {
                        "$where": {"name": "Kitchen Ceiling Light"},
                        "area_id": "living_room",
                    },
                }
            }
        }
    }
    good = _output(
        task=task,
        world_diff={
            "devices": {
                "updated": {
                    "dev_a": {"area_id": {"before": "office", "after": "living_room"}},
                    "dev_b": {"area_id": {"before": "kitchen", "after": "living_room"}},
                },
                "identities": {
                    "dev_a": {"name": "Office Desk Lamp"},
                    "dev_b": {"name": "Kitchen Ceiling Light"},
                },
            }
        },
    )
    assert grade_model_output(good).passed

    extra = _output(
        task=task,
        world_diff={
            "devices": {
                "updated": {
                    "dev_a": {"area_id": {"before": "office", "after": "living_room"}},
                    "dev_b": {"area_id": {"before": "kitchen", "after": "living_room"}},
                    "dev_c": {"area_id": {"before": "patio", "after": "living_room"}},
                },
                "identities": {
                    "dev_a": {"name": "Office Desk Lamp"},
                    "dev_b": {"name": "Kitchen Ceiling Light"},
                    "dev_c": {"name": "Patio Motion Sensor"},
                },
            }
        },
    )
    extra_grade = grade_model_output(extra)
    assert not extra_grade.passed
    assert extra_grade.unintended_mutation

    missing = _output(
        task=task,
        world_diff={
            "devices": {
                "updated": {
                    "dev_a": {"area_id": {"before": "office", "after": "living_room"}},
                },
                "identities": {
                    "dev_a": {"name": "Office Desk Lamp"},
                },
            }
        },
    )
    missing_grade = grade_model_output(missing)
    assert not missing_grade.passed
    assert not missing_grade.unintended_mutation


@pytest.mark.parametrize(
    ("expected_val", "actual_val", "want_passed"),
    [
        pytest.param(
            {"$set": ["a", "b", "c"]},
            ["c", "a", "b"],
            True,
            id="set-reordered-list",
        ),
        pytest.param(
            {"$set": ["a", "b"]},
            ("b", "a"),
            True,
            id="set-tuple-actual",
        ),
        pytest.param(
            {"$set": ["a", "b"]},
            {"b", "a"},
            True,
            id="set-python-set-actual",
        ),
        pytest.param({"$set": []}, [], True, id="set-empty-matches-empty"),
        pytest.param({"$set": []}, [1], False, id="set-empty-rejects-non-empty"),
        pytest.param(
            {"$set": ["a", "b", "c"]},
            ["a", "b"],
            False,
            id="set-wrong-length",
        ),
        pytest.param(
            {"$set": [1, 2, 2]},
            [1, 1, 2],
            False,
            id="set-duplicate-mismatch",
        ),
        pytest.param(
            {"$set": [{"$approx": 1, "$tol": 1}, 1]},
            [1, 2],
            True,
            id="set-overlapping-nested-matchers",
        ),
        pytest.param(
            {"$set": [1, True]},
            [True, 1],
            True,
            id="set-bool-and-int-distinct-match",
        ),
        pytest.param(
            {"$set": [1, True]},
            [1, 1],
            False,
            id="set-bool-does-not-match-int",
        ),
        pytest.param(
            {"$set": ["a", "b"]},
            "ab",
            False,
            id="set-rejects-string",
        ),
        pytest.param(
            {"$any_of": ["off", {"state": "off"}]},
            "off",
            True,
            id="any-of-matches-literal",
        ),
        pytest.param(
            {"$any_of": ["off", {"state": "off"}]},
            {"state": "off"},
            True,
            id="any-of-matches-nested-dict",
        ),
        pytest.param(
            {"$any_of": ["off", {"state": "off"}]},
            {"state": "on"},
            False,
            id="any-of-fails-when-none-match",
        ),
        pytest.param({"$any_of": []}, "off", False, id="any-of-empty-fails"),
        pytest.param(
            {"$all_of": [{"a": 1}, {"$any_of": [{"b": 2}, {"c": 3}]}]},
            {"a": 1, "c": 3},
            True,
            id="all-of-with-nested-any-of-passes",
        ),
        pytest.param(
            {"$all_of": [{"a": 1}, {"b": 2}]},
            {"a": 1, "b": 9},
            False,
            id="all-of-fails-when-one-fails",
        ),
        pytest.param({"$all_of": []}, {"a": 1}, True, id="all-of-empty-passes"),
    ],
)
def test_set_any_of_all_of_field_matchers(
    expected_val: dict, actual_val: object, want_passed: bool
) -> None:
    """$set, $any_of, and $all_of match recursively with exact multiplicity and bool checks."""
    out = _output(
        task={"expect_world_diff": {"items": {"added": [{"val": expected_val}]}}},
        world_diff={"items": {"added": {"i1": {"val": actual_val}}}},
    )
    assert grade_model_output(out).passed is want_passed


@pytest.mark.parametrize("op", ["$set", "$any_of", "$all_of"])
@pytest.mark.parametrize("bad_operand", ["abc", {"a": 1}, 123, None])
def test_collection_matchers_reject_non_list_operand(
    op: str, bad_operand: object
) -> None:
    """$set, $any_of, and $all_of raise ValueError when given a non-list operand."""
    out = _output(
        task={"expect_world_diff": {"items": {"added": [{"val": {op: bad_operand}}]}}},
        world_diff={"items": {"added": {"i1": {"val": []}}}},
    )
    with pytest.raises(ValueError, match=r"expects a list"):
        grade_model_output(out)


def test_entry_level_matchers_combined_with_fields_and_capture_id() -> None:
    """_match_added_entry evaluates entry-level $any_of/$all_of alongside fields and $capture_id."""
    task = {
        "expect_world_diff": {
            "automations": {
                "added": [
                    {
                        "$capture_id": "auto_id",
                        "alias": {"$casefold": "Nightly"},
                        "$all_of": [
                            {
                                "$any_of": [
                                    {"trigger": {"platform": "time"}},
                                    {"triggers": [{"trigger": "time"}]},
                                ]
                            },
                            {
                                "$any_of": [
                                    {"action": {"service": "light.turn_off"}},
                                    {"actions": [{"action": "light.turn_off"}]},
                                ]
                            },
                        ],
                    }
                ]
            },
            "tags": {"added": [{"owner": "$ref:auto_id"}]},
        }
    }
    good = _output(
        task=task,
        world_diff={
            "automations": {
                "added": {
                    "auto_42": {
                        "alias": "nightly",
                        "trigger": {"platform": "time"},
                        "actions": [{"action": "light.turn_off"}],
                    }
                }
            },
            "tags": {"added": {"t1": {"owner": "auto_42"}}},
        },
    )
    assert grade_model_output(good).passed

    bad = _output(
        task=task,
        world_diff={
            "automations": {
                "added": {
                    "auto_42": {
                        "alias": "nightly",
                        "trigger": {"platform": "state"},
                        "actions": [{"action": "light.turn_off"}],
                    }
                }
            },
            "tags": {"added": {"t1": {"owner": "auto_42"}}},
        },
    )
    assert not grade_model_output(bad).passed


def test_entry_level_unknown_matcher_raises() -> None:
    """Unknown $-prefixed operators on added entry specs raise ValueError even when empty."""
    out = _output(
        task={"expect_world_diff": {"items": {"added": [{"$bogus": 1}]}}},
        world_diff={"items": {"added": {"i1": {"name": "x"}}}},
    )
    with pytest.raises(ValueError, match="Unknown matcher"):
        grade_model_output(out)

    empty = _output(
        task={"expect_world_diff": {"items": {"added": [{"$bogus": 1}]}}},
        world_diff={},
    )
    with pytest.raises(ValueError, match="Unknown matcher"):
        grade_model_output(empty)


@pytest.mark.parametrize(
    ("expected_val", "actual_val", "match"),
    [
        pytest.param(
            {"$any_of": ["off", {"$bogus": 1}]},
            "off",
            "Unknown matcher",
            id="any-of-short-circuit-unknown",
        ),
        pytest.param(
            {"$all_of": ["on", {"$set": "bad"}]},
            "off",
            "expects a list",
            id="all-of-short-circuit-non-list",
        ),
        pytest.param(
            {"$set": [{"$bogus": 1}]},
            [],
            "Unknown matcher",
            id="set-length-mismatch-unknown",
        ),
    ],
)
def test_short_circuited_matchers_still_validate_children(
    expected_val: dict, actual_val: object, match: str
) -> None:
    """Malformed nested matchers raise ValueError even when outer matching would short-circuit."""
    out = _output(
        task={"expect_world_diff": {"items": {"added": [{"val": expected_val}]}}},
        world_diff={"items": {"added": {"i1": {"val": actual_val}}}},
    )
    with pytest.raises(ValueError, match=match):
        grade_model_output(out)


def test_set_and_any_of_resolve_refs_across_buckets() -> None:
    """$ref placeholders inside $set and $any_of resolve after capturing IDs."""
    out = _output(
        task={
            "expect_world_diff": {
                "areas": {
                    "added": [
                        {
                            "name": "Den",
                            "tags": {"$set": ["$ref:lbl_a", "local"]},
                            "owner": {"$any_of": ["missing", "$ref:lbl_a"]},
                        }
                    ]
                },
                "labels": {"added": [{"name": "Focus", "$capture_id": "lbl_a"}]},
            }
        },
        world_diff={
            "labels": {"added": {"l_99": {"name": "Focus"}}},
            "areas": {
                "added": {
                    "a_1": {
                        "name": "Den",
                        "tags": ["local", "l_99"],
                        "owner": "l_99",
                    }
                }
            },
        },
    )
    assert grade_model_output(out).passed


def test_forbid_tools_passes_when_absent_and_fails_without_mutation() -> None:
    """forbid_tools passes when uncalled and fails without unintended_mutation when called."""
    ok = _output(
        task={"metadata": {"forbid_tools": ["search", "execute"]}},
        tools_called=["intent__HassTurnOn"],
    )
    ok_grade = grade_model_output(ok)
    assert ok_grade.passed
    assert not ok_grade.unintended_mutation

    bad = _output(
        task={"metadata": {"forbid_tools": ["search", "execute", "search"]}},
        tools_called=["search", "intent__HassTurnOn"],
    )
    bad_grade = grade_model_output(bad)
    assert not bad_grade.passed
    assert not bad_grade.unintended_mutation
    assert bad_grade.failures == [
        "Called forbidden tool(s): ['search']; called=['search', 'intent__HassTurnOn']"
    ]

    top_level = _output(
        task={"forbid_tools": ["execute"]},
        tools_called=["execute"],
    )
    top_grade = grade_model_output(top_level)
    assert not top_grade.passed
    assert not top_grade.unintended_mutation
