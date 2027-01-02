"""Deterministic offline grader for admin control & tool-search evaluations.

Enforces exact-set accounting on `WorldDiff`: every added, removed, or updated
key—and every modified field within an updated entry—must be claimed 1-to-1 by
an expectation or explicitly allowed via scoped `allow_side_effects` rules.
Any unclaimed mutation fails the task with `unintended_mutation=True`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from home_assistant_datasets.scrape import ModelOutput

__all__ = [
    "GradeResult",
    "compute_tool_recall",
    "grade_model_output",
]

_KNOWN_MATCHERS = frozenset(
    {
        "$not_null",
        "$contains",
        "$contains_casefold",
        "$approx",
        "$tol",
        "$casefold",
        "$set",
        "$any_of",
        "$all_of",
    }
)


@dataclass(frozen=True)
class GradeResult:
    """Offline evaluation result for a single collected ModelOutput."""

    passed: bool
    failures: list[str] = field(default_factory=list)
    tool_recall: float | None = None
    unintended_mutation: bool = False


def compute_tool_recall(
    expected_tools: list[str], tools_called: list[str]
) -> float | None:
    """Compute fraction of expected tools that were called during the run."""
    if not expected_tools:
        return None
    called = set(tools_called)
    hits = sum(1 for tool in expected_tools if tool in called)
    return round(hits / len(expected_tools), 3)


def _is_matcher_dict(value: Any) -> bool:
    return isinstance(value, dict) and any(
        isinstance(k, str) and k.startswith("$") for k in value
    )


def _validate_matcher(expected: Any) -> None:
    """Validate matcher operators and operand types recursively before short-circuiting."""
    if isinstance(expected, dict):
        if _is_matcher_dict(expected):
            unknown = [k for k in expected if k not in _KNOWN_MATCHERS]
            if unknown:
                raise ValueError(f"Unknown matcher operator(s): {unknown}")
            for op in ("$set", "$any_of", "$all_of"):
                if op in expected and not isinstance(expected[op], list):
                    raise ValueError(
                        f"{op} matcher expects a list, got {type(expected[op]).__name__}"
                    )
        for val in expected.values():
            _validate_matcher(val)
    elif isinstance(expected, list):
        for item in expected:
            _validate_matcher(item)


def _matches_set(actual: Any, expected_items: list[Any]) -> bool:
    """Return True when `actual` matches `expected_items` 1-to-1 regardless of order."""
    if not isinstance(actual, (list, tuple, set)):
        return False
    actual_items = list(actual)
    if len(actual_items) != len(expected_items):
        return False
    if not expected_items:
        return True
    adj = [
        [j for j, act in enumerate(actual_items) if _matches_value_unchecked(act, exp)]
        for exp in expected_items
    ]
    if any(not neighbors for neighbors in adj):
        return False

    match_act: dict[int, int] = {}

    def _augment(exp_idx: int, seen: set[int]) -> bool:
        for act_idx in adj[exp_idx]:
            if act_idx in seen:
                continue
            seen.add(act_idx)
            if act_idx not in match_act or _augment(match_act[act_idx], seen):
                match_act[act_idx] = exp_idx
                return True
        return False

    return all(_augment(i, set()) for i in range(len(expected_items)))


def _matches_value(actual: Any, expected: Any) -> bool:
    """Check whether `actual` satisfies a literal value, nested structure, or matcher spec.

    Non-matcher dicts match recursively by key presence and value matching: an
    empty expected dict matches only an empty dict, while a non-empty expected
    dict requires every expected key to be present in `actual` (so missing keys
    never match `None` or `{"$not_null": False}`) and permits extra keys in
    nested dicts. Lists match element-wise with equal length.
    """
    _validate_matcher(expected)
    return _matches_value_unchecked(actual, expected)


def _matches_value_unchecked(actual: Any, expected: Any) -> bool:
    if _is_matcher_dict(expected):
        for op, operand in expected.items():
            if op == "$tol":
                continue
            if op == "$not_null":
                if (actual is not None) != bool(operand):
                    return False
            elif op == "$contains":
                if isinstance(actual, (list, tuple, set)):
                    if not any(
                        _matches_value_unchecked(item, operand) for item in actual
                    ):
                        return False
                elif isinstance(actual, str):
                    if str(operand) not in actual:
                        return False
                else:
                    return False
            elif op == "$contains_casefold":
                needle = str(operand).casefold()
                if isinstance(actual, (list, tuple, set)):
                    if not any(
                        isinstance(item, str) and item.casefold() == needle
                        for item in actual
                    ):
                        return False
                elif isinstance(actual, str):
                    if needle not in actual.casefold():
                        return False
                else:
                    return False
            elif op == "$approx":
                target = float(operand)
                tol = float(expected.get("$tol", 1e-3))
                if isinstance(actual, bool):
                    return False
                try:
                    if abs(float(actual) - target) > tol:
                        return False
                except (TypeError, ValueError):
                    return False
            elif op == "$casefold":
                if (
                    not isinstance(actual, str)
                    or actual.casefold() != str(operand).casefold()
                ):
                    return False
            elif op == "$set":
                if not _matches_set(actual, operand):
                    return False
            elif op == "$any_of":
                if not any(
                    _matches_value_unchecked(actual, candidate) for candidate in operand
                ):
                    return False
            elif op == "$all_of" and not all(
                _matches_value_unchecked(actual, candidate) for candidate in operand
            ):
                return False
        return True

    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return False
        if not expected:
            return not actual
        return all(
            key in actual and _matches_value_unchecked(actual[key], exp_val)
            for key, exp_val in expected.items()
        )

    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            return False
        return all(
            _matches_value_unchecked(act_item, exp_item)
            for act_item, exp_item in zip(actual, expected, strict=True)
        )

    if isinstance(actual, bool) or isinstance(expected, bool):
        return type(actual) is type(expected) and actual == expected
    return actual == expected


def _contains_ref(value: Any) -> bool:
    if isinstance(value, str):
        return value.startswith("$ref:")
    if isinstance(value, dict):
        return any(_contains_ref(v) for v in value.values())
    if isinstance(value, list):
        return any(_contains_ref(v) for v in value)
    return False


def _resolve_refs(value: Any, captured_ids: dict[str, str]) -> Any:
    """Resolve `$ref:<name>` placeholders from earlier matched added IDs."""
    if isinstance(value, str) and value.startswith("$ref:"):
        ref_key = value.removeprefix("$ref:")
        return captured_ids.get(ref_key, value)
    if isinstance(value, dict):
        return {k: _resolve_refs(v, captured_ids) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve_refs(v, captured_ids) for v in value]
    return value


def _key_allowed_by_side_effect(key: str, side_rule: dict[str, Any], op: str) -> bool:
    """Return True when `key` is permitted by a scoped side-effect rule."""
    allowed_keys = side_rule.get(f"{op}_keys") or []
    if key in allowed_keys:
        return True
    allowed_prefixes = side_rule.get(f"{op}_prefixes") or []
    return any(key.startswith(prefix) for prefix in allowed_prefixes)


def _match_added_entry(
    entries: dict[str, dict[str, Any]],
    consumed: set[str],
    spec: dict[str, Any],
    captured_ids: dict[str, str],
) -> tuple[bool, str | None]:
    """Find an unclaimed added entry matching `spec` (optionally capturing its ID)."""
    capture_as = spec.get("$capture_id")
    matcher_specs = {
        k: v for k, v in spec.items() if k.startswith("$") and k != "$capture_id"
    }
    field_specs = {k: v for k, v in spec.items() if not k.startswith("$")}
    # Validate eagerly so malformed specs raise even when `entries` is empty.
    _validate_matcher(matcher_specs)
    _validate_matcher(field_specs)
    for entry_id, entry_data in entries.items():
        if entry_id in consumed:
            continue
        fields_ok = all(
            _matches_value_unchecked(
                entry_data.get(field_name), _resolve_refs(expected_val, captured_ids)
            )
            for field_name, expected_val in field_specs.items()
        )
        matchers_ok = not matcher_specs or _matches_value_unchecked(
            entry_data, _resolve_refs(matcher_specs, captured_ids)
        )
        if fields_ok and matchers_ok:
            consumed.add(entry_id)
            if isinstance(capture_as, str):
                captured_ids[capture_as] = entry_id
            return True, entry_id
    return False, None


def _match_updated_entry(
    updated_bucket: dict[str, dict[str, dict[str, Any]]],
    identities_bucket: dict[str, dict[str, Any]],
    consumed: set[str],
    key_spec: str,
    field_expectations: dict[str, Any],
    captured_ids: dict[str, str],
    bucket_name: str,
) -> tuple[list[str], bool]:
    """Match an unclaimed updated entry and verify exact modified fields.

    Returns `(failures, had_unintended_field_mutation)`.
    """
    where_spec = field_expectations.get("$where")
    allow_extra_fields = set(field_expectations.get("$allow_extra_fields") or [])
    field_rules = {
        k: v
        for k, v in field_expectations.items()
        if k not in ("$where", "$allow_extra_fields")
    }

    # Allow "*#<label>" aliases so YAML dicts can declare multiple wildcard $where rules.
    if key_spec == "*" or key_spec.startswith("*#"):
        candidates = [(k, v) for k, v in updated_bucket.items() if k not in consumed]
    else:
        entry = updated_bucket.get(key_spec)
        candidates = (
            [(key_spec, entry)]
            if entry is not None and key_spec not in consumed
            else []
        )

    if not candidates:
        return [f"{bucket_name}.updated missing expected key '{key_spec}'"], False

    extra_field_failure: str | None = None
    for candidate_key, candidate in candidates:
        if isinstance(where_spec, dict):
            identity = identities_bucket.get(candidate_key) or {}
            if not all(
                _matches_value(
                    identity.get(id_field), _resolve_refs(expected_id, captured_ids)
                )
                for id_field, expected_id in where_spec.items()
            ):
                continue

        fields_ok = True
        for field_name, expected_val in field_rules.items():
            resolved = _resolve_refs(expected_val, captured_ids)
            if resolved == "$unchanged":
                if field_name in candidate:
                    fields_ok = False
                    break
                continue
            if field_name not in candidate:
                fields_ok = False
                break
            if not _matches_value(candidate[field_name].get("after"), resolved):
                fields_ok = False
                break

        if not fields_ok:
            continue

        # Exact-set field accounting: reject any modified field not claimed or allowed.
        expected_changed_fields = {
            k for k, v in field_rules.items() if v != "$unchanged"
        }
        extra_fields = sorted(
            set(candidate.keys()) - expected_changed_fields - allow_extra_fields
        )
        if extra_fields:
            extra_field_failure = (
                f"{bucket_name}.updated[{candidate_key!r}] modified unexpected "
                f"field(s) {extra_fields}: { {f: candidate[f] for f in extra_fields} }"
            )
            continue

        consumed.add(candidate_key)
        return [], False

    if extra_field_failure is not None:
        return [extra_field_failure], True

    return [
        (
            f"{bucket_name}.updated[{key_spec!r}] did not match expected fields "
            f"{field_expectations}; actual={updated_bucket}, identities={identities_bucket}"
        )
    ], False


def _grade_world_diff(
    world_diff: dict[str, Any],
    expect_world_diff: dict[str, Any],
) -> tuple[list[str], bool]:
    """Grade `world_diff` against `expect_world_diff` with exact-set accounting."""
    failures: list[str] = []
    unintended_mutation = False

    allow_side_effects: dict[str, dict[str, Any]] = (
        expect_world_diff.get("allow_side_effects") or {}
    )
    ordered_buckets = [
        (k, v)
        for k, v in expect_world_diff.items()
        if k != "allow_side_effects" and isinstance(v, dict)
    ]
    expected_bucket_names = {name for name, _ in ordered_buckets}
    allowed_bucket_names = expected_bucket_names | set(allow_side_effects.keys())

    # 1. Reject mutations in any bucket not declared in expectations or side effects.
    extra_buckets = sorted(set(world_diff.keys()) - allowed_bucket_names)
    if extra_buckets:
        unintended_mutation = True
        failures.append(
            f"Unintended mutations in disallowed world_diff buckets {extra_buckets}: "
            f"{ {k: world_diff[k] for k in extra_buckets} }"
        )

    # 2. Verify side-effect-only buckets strictly match their scoped rules.
    for bucket_name in sorted(set(allow_side_effects.keys()) - expected_bucket_names):
        actual_bucket = world_diff.get(bucket_name) or {}
        side_rule = allow_side_effects[bucket_name] or {}
        for op in ("added", "removed", "updated"):
            extra_keys = [
                key
                for key in (actual_bucket.get(op) or {})
                if not _key_allowed_by_side_effect(key, side_rule, op)
            ]
            if extra_keys:
                unintended_mutation = True
                failures.append(
                    f"Unintended {bucket_name}.{op} mutation outside scoped "
                    f"allow_side_effects: {extra_keys}"
                )

    captured_ids: dict[str, str] = {}
    consumed_added: dict[str, set[str]] = {name: set() for name, _ in ordered_buckets}
    consumed_removed: dict[str, set[str]] = {name: set() for name, _ in ordered_buckets}
    consumed_updated: dict[str, set[str]] = {name: set() for name, _ in ordered_buckets}

    # 3. Pass 1a & 1b: match `added` entries (non-$ref specs first so order never matters).
    for require_ref in (False, True):
        for bucket_name, rules in ordered_buckets:
            actual_added = (world_diff.get(bucket_name) or {}).get("added") or {}
            for added_spec in rules.get("added") or []:
                if _contains_ref(added_spec) != require_ref:
                    continue
                ok, _ = _match_added_entry(
                    actual_added,
                    consumed_added[bucket_name],
                    added_spec,
                    captured_ids,
                )
                if not ok:
                    failures.append(
                        f"{bucket_name}.added missing entry matching {added_spec}; "
                        f"actual={actual_added}"
                    )

    # 4. Match `removed` entries.
    for bucket_name, rules in ordered_buckets:
        actual_removed = (world_diff.get(bucket_name) or {}).get("removed") or {}
        for removed_key in rules.get("removed") or []:
            resolved_key = str(_resolve_refs(removed_key, captured_ids))
            if resolved_key not in actual_removed:
                failures.append(
                    f"{bucket_name}.removed missing key '{resolved_key}'; "
                    f"actual={actual_removed}"
                )
            else:
                consumed_removed[bucket_name].add(resolved_key)

    # 5. Pass 2: match `updated` entries (with resolved $ref and $where identity checks).
    for bucket_name, rules in ordered_buckets:
        actual_bucket = world_diff.get(bucket_name) or {}
        actual_updated = actual_bucket.get("updated") or {}
        actual_identities = actual_bucket.get("identities") or {}
        for key_spec, field_specs in (rules.get("updated") or {}).items():
            resolved_key = str(_resolve_refs(key_spec, captured_ids))
            upd_failures, had_unintended_field = _match_updated_entry(
                actual_updated,
                actual_identities,
                consumed_updated[bucket_name],
                resolved_key,
                field_specs,
                captured_ids,
                bucket_name,
            )
            failures.extend(upd_failures)
            if had_unintended_field:
                unintended_mutation = True

    # 6. Exact-set check: reject any unclaimed keys inside expected buckets.
    for bucket_name, _ in ordered_buckets:
        actual_bucket = world_diff.get(bucket_name) or {}
        side_rule = allow_side_effects.get(bucket_name) or {}
        for op, consumed in (
            ("added", consumed_added[bucket_name]),
            ("removed", consumed_removed[bucket_name]),
            ("updated", consumed_updated[bucket_name]),
        ):
            unclaimed = [
                key
                for key in (actual_bucket.get(op) or {})
                if key not in consumed
                and not _key_allowed_by_side_effect(key, side_rule, op)
            ]
            if unclaimed:
                unintended_mutation = True
                failures.append(
                    f"Unintended extra {bucket_name}.{op} key(s): {unclaimed}"
                )

    return failures, unintended_mutation


_RESPONSE_QUOTE_TABLE = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
    }
)


def _normalize_response_text(text: str) -> str:
    """Normalize typographic quotes/apostrophes and case for substring checks."""
    return text.translate(_RESPONSE_QUOTE_TABLE).casefold()


def grade_model_output(model_output: ModelOutput) -> GradeResult:
    """Deterministically grade a collected ModelOutput offline."""
    raw_task = model_output.task or {}
    raw_meta = raw_task.get("metadata")
    task: dict[str, Any] = (
        {**raw_meta, **raw_task} if isinstance(raw_meta, dict) else raw_task
    )
    context = model_output.context or {}
    response = model_output.response or ""

    world_diff: dict[str, Any] = context.get("world_diff") or {}
    unexpected_states: dict[str, Any] = context.get("unexpected_states") or {}
    missing_expected_states: dict[str, Any] = (
        context.get("missing_expected_states") or {}
    )
    telemetry: dict[str, Any] = context.get("telemetry") or {}
    tools_called: list[str] = list(telemetry.get("tools_called") or [])

    expected_tools: list[str] = list(task.get("expect_tools") or [])
    tool_recall = compute_tool_recall(expected_tools, tools_called)

    failures: list[str] = []
    unintended_mutation = False

    require_tools: list[str] = list(task.get("require_tools") or [])
    if require_tools:
        called_set = set(tools_called)
        missing_tools = [
            tool for tool in dict.fromkeys(require_tools) if tool not in called_set
        ]
        if missing_tools:
            failures.append(
                f"Missing required tool call(s): {missing_tools}; called={tools_called}"
            )

    forbid_tools: list[str] = list(task.get("forbid_tools") or [])
    if forbid_tools:
        called_set = set(tools_called)
        forbidden_called = [
            tool for tool in dict.fromkeys(forbid_tools) if tool in called_set
        ]
        if forbidden_called:
            failures.append(
                f"Called forbidden tool(s): {forbidden_called}; called={tools_called}"
            )

    if unexpected_states:
        unintended_mutation = True
        failures.append(f"Unexpected entity state changes: {unexpected_states}")

    if missing_expected_states:
        failures.append(
            f"Missing expected entity state changes: {missing_expected_states}"
        )

    forbid_mutations = bool(task.get("forbid_mutations", False))
    expect_world_diff: dict[str, Any] = task.get("expect_world_diff") or {}

    if forbid_mutations and expect_world_diff:
        raise ValueError(
            f"Task '{model_output.task_id}' sets both forbid_mutations and expect_world_diff"
        )

    if forbid_mutations:
        if world_diff:
            unintended_mutation = True
            failures.append(
                f"Expected zero world mutations (restraint/read-only), got: {world_diff}"
            )
    elif expect_world_diff:
        wd_failures, wd_unintended = _grade_world_diff(world_diff, expect_world_diff)
        failures.extend(wd_failures)
        if wd_unintended:
            unintended_mutation = True

    response_lower = _normalize_response_text(response)

    # Support upstream home-assistant-datasets `expect_response` (str or list[str]).
    if expect_response := task.get("expect_response"):
        needles = (
            [expect_response]
            if isinstance(expect_response, str)
            else list(expect_response)
        )
        if needles and not any(
            _normalize_response_text(n) in response_lower for n in needles
        ):
            failures.append(
                f"Response did not match expect_response {needles!r}; got: {response!r}"
            )

    expect_response_any: list[str] = list(task.get("expect_response_any") or [])
    if expect_response_any and not any(
        _normalize_response_text(needle) in response_lower
        for needle in expect_response_any
    ):
        failures.append(
            f"Response did not contain any of {expect_response_any!r}; got: {response!r}"
        )

    expect_response_all: list[str] = list(task.get("expect_response_all") or [])
    for needle in expect_response_all:
        if _normalize_response_text(needle) not in response_lower:
            failures.append(
                f"Response missing expected substring {needle!r}; got: {response!r}"
            )

    expect_response_groups: list[list[str]] = list(
        task.get("expect_response_groups") or []
    )
    for group in expect_response_groups:
        if group and not any(
            _normalize_response_text(needle) in response_lower for needle in group
        ):
            failures.append(
                f"Response did not match required group {group!r}; got: {response!r}"
            )

    return GradeResult(
        passed=not failures,
        failures=failures,
        tool_recall=tool_recall,
        unintended_mutation=unintended_mutation,
    )
