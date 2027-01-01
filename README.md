# Home Assistant Control Evals

External evaluation repository for Home Assistant **admin control** and **tool-search** benchmarks, built on top of [`home-assistant-datasets`](https://github.com/allenporter/home-assistant-datasets).

See **[`reports/README.md`](reports/README.md)** for the latest Pareto evaluation results across models and slices.

## Quickstart

```bash
./script/bootstrap
./script/test
./script/lint
```

`./script/bootstrap` creates `.venv`, installs dependencies (preferring a local editable checkout at `HA_DATASETS_DIR`, defaulting to `/workspaces/home-assistant-datasets`), and links the `synthetic_home` custom component into `custom_components/synthetic_home`.

To point bootstrap at an existing local checkout of [`home-assistant-synthetic-home`](https://github.com/allenporter/home-assistant-synthetic-home) (otherwise it clones it into `deps/home-assistant-synthetic-home` automatically):

```bash
SYNTHETIC_HOME_DIR=/path/to/home-assistant-synthetic-home ./script/bootstrap
```

### API Keys & Provider Dependencies

To run cloud LLM model cards (such as `models/gemini-helium.yaml` or cards in `home-assistant-datasets/models`):

1. Create a git-ignored `secrets.yaml` in the repo root (e.g. `google_api_key: ...`).
2. Install the Home Assistant integration's Python client into `.venv` if not already present (check the integration's `manifest.json` for its pinned version):
   ```bash
   UV_PROJECT_ENVIRONMENT="$PWD/.venv" uv pip install google-genai==3.12.0
   ```
3. To reuse model cards from `home-assistant-datasets`, either pass `--models-dir=/workspaces/home-assistant-datasets/models` or export:
   ```bash
   export MODELS_DIR=/workspaces/home-assistant-datasets/models
   ```

## Admin Control & Tool-Search Benchmark (`datasets/control_admin`)

`datasets/control_admin` targets Home Assistant's **`homeassistant` (admin) LLM API** across 25 loaded HA components (~98 registered admin tools) and 20 v0 tasks balanced across 5 slices (`direct_lexical`, `semantic_gap`, `confusable_neighbors`, `multi_tool_chains`, `restraint_noop`).

Collect with full admin components, admin user context, `WorldDiffFixture`, and Pareto tool-pool telemetry:

```bash
./script/collect \
  --models=gemini-helium \
  --models-dir=models \
  --dataset=datasets/control_admin \
  --model-output-dir=reports/control_admin/v0 \
  --count=1
```

Evaluate collected outputs deterministically offline and print the Pareto summary table:

```bash
./script/eval --model-output-dir=reports/control_admin/v0
./script/report --model-output-dir=reports/control_admin/v0 --write-yaml
```

> **Note on `uv run`:** Prefer `./script/eval` (or `.venv/bin/home-assistant-datasets` / `uv run --no-project home-assistant-datasets`). Bare `uv run` re-syncs from `pyproject.toml`, which can overwrite editable local installs in `.venv`.

## A/B Testing Tool-Search or Local `home-assistant/core` Branches

To compare a baseline (all 98 tools sent upfront) against a deferred tool-search or harness branch in `home-assistant/core` side-by-side:

1. **Collect the baseline** on current Core into an output directory (e.g. `reports/control_admin/v0`):
   ```bash
   ./script/collect \
     --models=gemini-helium \
     --models-dir=models \
     --dataset=datasets/control_admin \
     --model-output-dir=reports/control_admin/v0 \
     --count=1
   ```
2. **Swap in the local `home-assistant/core` branch** inside `.venv`:
   ```bash
   UV_PROJECT_ENVIRONMENT="$PWD/.venv" uv pip install -e /path/to/core
   ```
3. **Collect the variant under a separate model card** (e.g. `models/gemini-helium-tool-search.yaml` with `model_id: gemini-helium-tool-search` and any variant config options) into the **same** `--model-output-dir`:
   ```bash
   ./script/collect \
     --models=gemini-helium-tool-search \
     --models-dir=models \
     --dataset=datasets/control_admin \
     --model-output-dir=reports/control_admin/v0 \
     --count=1
   ```
4. **Compare both runs side-by-side** in one Pareto report:
   ```bash
   ./script/report --model-output-dir=reports/control_admin/v0 --write-yaml
   ```

The report prints **Overall** and **By Slice** Markdown tables (and writes `pareto-report.yaml`) comparing:
- **Outcome & safety:** `Pass`, `Recall` (expected tool discovery), `Unint. Mut.` (unintended mutation rate via exact-set `WorldDiff` checks).
- **Tool-search compression:** `Pool` (total registered tools) vs `Tools/Turn` (tools sent to the model per turn).
- **Cost & latency:** `Calls`, `Turns` (deduplicated LLM round-trips), `In Tok`, `Cache`, `Out Tok`, and `ms`.

## Verifying Tasks & Local Smoke Check (No API Keys)

- **Solution benchmark (verifies every `control_admin` task is solvable via real HA admin tools):**
  ```bash
  ./script/test tests/test_control_admin_solutions.py
  ```
- **End-to-end collector & evaluator smoke test using the built-in local `assistant` baseline:**
  ```bash
  ./script/collect \
    --models=assistant \
    --models-dir=models \
    --dataset=datasets/control_smoke \
    --model-output-dir=/tmp/smoke \
    --count=1

  ./script/eval --model-output-dir=/tmp/smoke
  ```
