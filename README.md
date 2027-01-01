# Home Assistant Control Evals

External evaluation repository for Home Assistant control and tool-search benchmarks, built on top of [`home-assistant-datasets`](https://github.com/allenporter/home-assistant-datasets).

## Quickstart

```bash
./script/bootstrap
./script/test
```

Run an end-to-end smoke collection and evaluation using the built-in local Home Assistant `assistant` baseline (no API keys required):

```bash
.venv/bin/home-assistant-datasets collect \
  --models=assistant \
  --models-dir=models \
  --dataset=datasets/control_smoke \
  --model-output-dir=reports/control_smoke/smoke \
  --count=1

.venv/bin/home-assistant-datasets eval \
  --dataset=datasets/control_smoke \
  --model-output-dir=reports/control_smoke/smoke
```

## Swapping in a Local `home-assistant/core` Branch

To A/B test a local Core branch (e.g. `dev` vs a tool-search feature branch):

```bash
UV_PROJECT_ENVIRONMENT="$PWD/.venv" uv pip install -e /path/to/core
```

And to reuse model cards from `home-assistant-datasets`:

```bash
export MODELS_DIR=/workspaces/home-assistant-datasets/models
```
