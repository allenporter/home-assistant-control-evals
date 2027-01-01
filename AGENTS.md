# Home Assistant Control Evals — Agent Guidelines & Design Context

Project context and engineering conventions for `home-assistant-control-evals`, an external evaluation repository built on top of [`home-assistant-datasets`](https://github.com/allenporter/home-assistant-datasets).

## Goal & North Star

Build a high-signal benchmark and baseline for **Home Assistant control tasks and harness experiments (especially tool search / deferred tool loading, tool retrieval, and description tuning)**.

- **Native-first, MCP-ready:** Start on Home Assistant's native conversation loop (`conversation.process` + `llm_hass_api`), reusing `home-assistant-datasets` model cards directly. Keep world setup, world diffing (`WorldDiffFixture`), dataset tasks, `ModelOutput`, and offline graders completely agnostic to the agent transport so an `MCPAgent` over `mcp_server` can be added later as a second `ConversationAgent` implementation for apples-to-apples comparisons.
- **Clean `collect` / `eval` separation:** Capture all observable state and telemetry during `collect` into `ModelOutput.context` (world registry diff, entity state diff, conversation trace, tool-pool counts, token/cache stats, latency) so `eval` runs deterministically offline without re-calling LLMs.
- **Separate model cards over `--variant`:** While comparing only a small number of configs, use separate model cards (and `--models-dir` / `MODELS_DIR`) rather than adding harness-variant abstractions. A/B test Core harness changes by swapping the editable `home-assistant/core` branch in `.venv` (`UV_PROJECT_ENVIRONMENT="$PWD/.venv" uv pip install -e /path/to/core`).

## Tool-Search Eval Design Principles (v0 Target: ~30–40 Tasks)

1. **Make the tool pool realistically large:** Load the full realistic set of `llm.py` tool-contributing HA components (`llm`, `config`, `automation`, `script`, `scene`, `history`, `system_log`, `system_health`, `repairs`, `trace`, `search`, etc.) and include tasks running with **both `assist` and `homeassistant`** APIs enabled. Tiny tool pools (~8 tools) make tool search look artificially worse by adding a round-trip with no distraction to relieve.
2. **Design balanced task slices targeting both wins and failure modes:**
   - **Direct lexical match (~20%):** Obvious phrasing ("Reload the Hue config entry", "Check the system log for errors") to verify search doesn't regress easy cases.
   - **Vocabulary mismatch / semantic gap (~30%):** User phrasing omits tool names (e.g. "Stop tracking that noisy Wi-Fi sensor" -> entity registry disable, not `turn_off`; "Why did the porch light turn on at 3am?" -> history/trace).
   - **Confusable neighbors (~20%):** Overlapping controls (disable vs hide vs remove entity; area vs floor vs label; automation vs script vs scene).
   - **Multi-tool chains (~20%):** Inspect -> act -> verify workflows that require discovering multiple tools across turns.
   - **Restraint / no-op (~10%):** Ambiguous, read-only, or impossible requests that must produce an empty `WorldDiff` and zero unexpected entity state changes.
3. **Track Pareto metrics, not just pass rate:** Record `total_tools_registered`, `tools_sent_per_turn`, tool-discovery recall, outcome accuracy, unintended-mutation rate, cache-adjusted input/output tokens, round-trips, and `duration_ms`.

## Repository Boundary (`home-assistant-datasets` as a Library)

- Use `home-assistant-datasets` strictly via its public library/CLI (`home-assistant-datasets collect`, `home-assistant-datasets eval`, `--models-dir` / `MODELS_DIR`, `DatasetCard`, `pytest_metrics`, `pytest_synthetic_home`).
- Keep prototype fixtures (like `control_evals/world_diff.py` and custom collectors) in this repo while iterating rapidly; upstream generic pieces (e.g. `observe_state: world_diff` or assist-pipeline `[eval]` extras) to `home-assistant-datasets` only once the interface settles.

## Engineering & Testing Conventions

- **Venv & scripts:** Always use `./script/lint`, `./script/test`, or `.venv/bin/<cmd>` (never bare `python3` or bare `uv run`).
- **Mocking:** Prefer `unittest.mock.patch` over pytest `monkeypatch` in tests.
- **Portability:** Use `Path.as_posix()` for serialized paths and test snapshots.
- **HA 2026.12 / 2027.1+ registry compatibility:** `device_reg.devices` is a `Collection[DeviceEntry]` in HA 2027.1+ (previously a `dict` in 2026.12); keep `Mapping` / `Collection` handling compatible with both (as in `control_evals/world_diff.py`).
- **Smoke-test end-to-end:** Verify harness changes locally with no API keys using `models/assistant.yaml` on `datasets/control_smoke`:
  ```bash
  .venv/bin/home-assistant-datasets collect --models=assistant --models-dir=models --dataset=datasets/control_smoke --model-output-dir=/tmp/smoke --count=1
  .venv/bin/home-assistant-datasets eval --model-output-dir=/tmp/smoke
  ```
