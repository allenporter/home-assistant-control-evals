# Home Assistant Control Evals — Results

Auto-generated Pareto evaluation summary across Home Assistant admin control
and tool-search benchmarks. Regenerate with `./script/build_leaderboard`.

_Note: `Tools` shows `avg tools sent per turn / total registered pool`. `$/100` is estimated cache-adjusted USD per 100 tasks from logged tokens (applying each model's cached-input read rate where reported; OpenAI cache hits and unlogged reasoning/thinking tokens are not yet exposed by HA). Output tokens are tracked in `pareto-report.yaml` but omitted here until HA exposes reasoning/thinking token counts._

## `control_assist_admin` (Home Assistant `2027.1.0b0`)

![control_assist_admin Pass Rate vs. Latency](control_assist_admin/2027.1.0b0/pareto.svg)

![control_assist_admin Pass Rate vs. Cost](control_assist_admin/2027.1.0b0/pareto-cost.svg)

Raw summary: [`pareto-report.yaml`](control_assist_admin/2027.1.0b0/pareto-report.yaml)

### Overall

| Model | Pass | Recall | Unint. | Tools | Calls | Turns | In Tok | Cache | $/100 | Latency |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [gemini-helium](control_assist_admin/2027.1.0b0/gemini-helium/) | 107/108 (99.1%) | 99% | 0% | 106/106 | 5.7 | 3.5 | 76.1k | 86.5% | $2.20 | 8.1s |
| [gemini-3.5-flash-lite-low](control_assist_admin/2027.1.0b0/gemini-3.5-flash-lite-low/) | 106/108 (98.1%) | 100% | 1.9% | 106/106 | 2.4 | 3.2 | 66.6k | 64.5% | $0.86 | 2.6s |
| [claude-sonnet-5-6](control_assist_admin/2027.1.0b0/claude-sonnet-5-6/) | 105/108 (97.2%) | 99% | 0% | 106/106 | 3.8 | 2.8 | 93.6k | 87.8% | $3.46 | 4.8s |
| [gemini-3.8-flash-low](control_assist_admin/2027.1.0b0/gemini-3.8-flash-low/) | 105/108 (97.2%) | 100% | 0.9% | 106/106 | 3.2 | 3.8 | 80.3k | 65.1% | $5.08 | 10.5s |
| [gpt-6.2-sol](control_assist_admin/2027.1.0b0/gpt-6.2-sol/) | 104/108 (96.3%) | 96.6% | 0% | 106/106 | 2.1 | 2.9 | 48.6k | 0% | $9.82 | 3.4s |
| [claude-haiku-5-5](control_assist_admin/2027.1.0b0/claude-haiku-5-5/) | 104/108 (96.3%) | 98% | 0% | 106/106 | 3.2 | 2.7 | 88.6k | 87.3% | $0.21 | 3.7s |
| [claude-opus-5-6-tool-search](control_assist_admin/2027.1.0b0/claude-opus-5-6-tool-search/) | 103/108 (95.4%) | 98% | 0% | 106/106 | 4.3 | 3.2 | 26.3k | 83.6% | $3.20 | 7.8s |
| [gpt-6.1-terra](control_assist_admin/2027.1.0b0/gpt-6.1-terra/) | 103/108 (95.4%) | 98.5% | 0% | 106/106 | 3.9 | 2.9 | 49.7k | 0% | $5.04 | 3.7s |
| [gemini-helium-minimal](control_assist_admin/2027.1.0b0/gemini-helium-minimal/) | 103/108 (95.4%) | 96.6% | 0% | 106/106 | 2.2 | 2.7 | 57.6k | 80.5% | $2.11 | 5.6s |
| [gemini-2.5-flash](control_assist_admin/2027.1.0b0/gemini-2.5-flash/) | 103/108 (95.4%) | 99% | 3.7% | 106/106 | 2.5 | 3.3 | 69.0k | 71.7% | $0.76 | 2.5s |
| [claude-sonnet-5-6-tool-search](control_assist_admin/2027.1.0b0/claude-sonnet-5-6-tool-search/) | 102/108 (94.4%) | 96.6% | 0% | 106/106 | 3.7 | 2.8 | 24.4k | 83.6% | $1.46 | 7.1s |
| [gemini-3.5-flash-lite](control_assist_admin/2027.1.0b0/gemini-3.5-flash-lite/) | 100/108 (92.6%) | 98% | 7.4% | 106/106 | 2.4 | 3.2 | 67.0k | 67.6% | $0.81 | 2.4s |
| [gpt-5.4-mini](control_assist_admin/2027.1.0b0/gpt-5.4-mini/) | 97/108 (89.8%) | 92.2% | 0.9% | 106/106 | 2.4 | 2.9 | 48.5k | 0% | $3.72 | 2.5s |
| [gpt-6-luna](control_assist_admin/2027.1.0b0/gpt-6-luna/) | 91/108 (84.3%) | 88.7% | 3.7% | 106/106 | 2.5 | 3.1 | 52.1k | 0% | $0.53 | 2.5s |
| [gpt-6-luna-none](control_assist_admin/2027.1.0b0/gpt-6-luna-none/) | 89/108 (82.4%) | 91.7% | 7.4% | 106/106 | 3.7 | 3.5 | 60.0k | 0% | $0.61 | 2.7s |
| [gemini-2.5-flash-lite](control_assist_admin/2027.1.0b0/gemini-2.5-flash-lite/) | 40/105 (38.1%) | 71.2% | 8.6% | 106/106 | 3.0 | 2.2 | 44.7k | 93.3% | $0.08 | 1.4s |

<details>
<summary>By Slice Breakdown</summary>

| Model | Slice | Pass | Recall | Unint. | Tools | Calls | Turns | In Tok | Cache | $/100 | Latency |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| claude-haiku-5-5 | assist_direct | 3/3 (100%) | 100% | 0% | 106/106 | 1 | 2 | 65.8k | 100% | $0.07 | 1.8s |
| claude-haiku-5-5 | confusable_neighbors | 24/24 (100%) | 100% | 0% | 106/106 | 2.1 | 2.8 | 92.5k | 87.6% | $0.21 | 3.9s |
| claude-haiku-5-5 | direct_lexical | 12/12 (100%) | 100% | 0% | 106/106 | 1 | 2 | 65.7k | 83.2% | $0.17 | 2.2s |
| claude-haiku-5-5 | multi_tool_chains | 23/24 (95.8%) | 100% | 0% | 106/106 | 8.5 | 3.5 | 119.4k | 89.4% | $0.27 | 5.5s |
| claude-haiku-5-5 | restraint_noop | 21/21 (100%) | 100% | 0% | 106/106 | 1.1 | 2 | 65.8k | 83.1% | $0.18 | 2.9s |
| claude-haiku-5-5 | semantic_gap | 21/24 (87.5%) | 91.7% | 0% | 106/106 | 2.2 | 2.7 | 88.2k | 87.1% | $0.21 | 3.5s |
| claude-opus-5-6-tool-search | assist_direct | 3/3 (100%) | 100% | 0% | 106/106 | 1 | 2 | 7.6k | 82.9% | $0.84 | 2.9s |
| claude-opus-5-6-tool-search | confusable_neighbors | 24/24 (100%) | 100% | 0% | 106/106 | 3.5 | 3.8 | 31.7k | 83.8% | $3.58 | 8.3s |
| claude-opus-5-6-tool-search | direct_lexical | 10/12 (83.3%) | 83.3% | 0% | 106/106 | 1.1 | 2.1 | 15.5k | 87.3% | $1.46 | 4.7s |
| claude-opus-5-6-tool-search | multi_tool_chains | 21/24 (87.5%) | 100% | 0% | 106/106 | 10 | 3.4 | 31.4k | 81.9% | $4.55 | 10.1s |
| claude-opus-5-6-tool-search | restraint_noop | 21/21 (100%) | 100% | 0% | 106/106 | 2.5 | 2.5 | 21.9k | 81.8% | $2.76 | 5.8s |
| claude-opus-5-6-tool-search | semantic_gap | 24/24 (100%) | 100% | 0% | 106/106 | 3.1 | 3.5 | 27.5k | 85.4% | $3.01 | 8.7s |
| claude-sonnet-5-6 | assist_direct | 3/3 (100%) | 100% | 0% | 106/106 | 1 | 2 | 65.7k | 83.3% | $2.85 | 2.3s |
| claude-sonnet-5-6 | confusable_neighbors | 24/24 (100%) | 100% | 0% | 106/106 | 2.8 | 3.1 | 103.4k | 89% | $3.51 | 4.9s |
| claude-sonnet-5-6 | direct_lexical | 12/12 (100%) | 100% | 0% | 106/106 | 1.2 | 2.2 | 74.0k | 85% | $2.98 | 3.1s |
| claude-sonnet-5-6 | multi_tool_chains | 21/24 (87.5%) | 95.8% | 0% | 106/106 | 9.4 | 3.3 | 111.4k | 89.4% | $4.05 | 6.9s |
| claude-sonnet-5-6 | restraint_noop | 21/21 (100%) | 100% | 0% | 106/106 | 1.6 | 2.3 | 75.4k | 85.2% | $3.09 | 3.6s |
| claude-sonnet-5-6 | semantic_gap | 24/24 (100%) | 100% | 0% | 106/106 | 2.8 | 2.9 | 95.3k | 88% | $3.44 | 4.7s |
| claude-sonnet-5-6-tool-search | assist_direct | 3/3 (100%) | 100% | 0% | 106/106 | 1 | 2 | 7.6k | 99.9% | $0.18 | 3.4s |
| claude-sonnet-5-6-tool-search | confusable_neighbors | 24/24 (100%) | 100% | 0% | 106/106 | 2.6 | 3.0 | 30.4k | 84.6% | $1.63 | 7.5s |
| claude-sonnet-5-6-tool-search | direct_lexical | 11/12 (91.7%) | 91.7% | 0% | 106/106 | 1.1 | 2.1 | 15.3k | 83.3% | $0.83 | 4.6s |
| claude-sonnet-5-6-tool-search | multi_tool_chains | 21/24 (87.5%) | 93.8% | 0% | 106/106 | 9.2 | 3.3 | 29.0k | 82.9% | $2.06 | 9.3s |
| claude-sonnet-5-6-tool-search | restraint_noop | 21/21 (100%) | 100% | 0% | 106/106 | 2.0 | 2.3 | 20.9k | 81.5% | $1.32 | 6.3s |
| claude-sonnet-5-6-tool-search | semantic_gap | 22/24 (91.7%) | 95.8% | 0% | 106/106 | 2.3 | 2.9 | 23.6k | 84.2% | $1.31 | 6.7s |
| gemini-2.5-flash | assist_direct | 3/3 (100%) | 100% | 0% | 106/106 | 1 | 2 | 41.1k | 90.2% | $0.24 | 1.5s |
| gemini-2.5-flash | confusable_neighbors | 21/24 (87.5%) | 100% | 12.5% | 106/106 | 2.2 | 3.1 | 64.6k | 63.7% | $0.86 | 2.4s |
| gemini-2.5-flash | direct_lexical | 12/12 (100%) | 100% | 0% | 106/106 | 1 | 2 | 41.2k | 75.2% | $0.41 | 1.6s |
| gemini-2.5-flash | multi_tool_chains | 22/24 (91.7%) | 95.8% | 4.2% | 106/106 | 4.2 | 4.7 | 98.7k | 65.6% | $1.25 | 3.5s |
| gemini-2.5-flash | restraint_noop | 21/21 (100%) | 100% | 0% | 106/106 | 2.3 | 3.2 | 65.8k | 80.2% | $0.57 | 2.4s |
| gemini-2.5-flash | semantic_gap | 24/24 (100%) | 100% | 0% | 106/106 | 2.1 | 3.1 | 63.7k | 79.1% | $0.57 | 2.2s |
| gemini-2.5-flash-lite | assist_direct | 3/3 (100%) | 100% | 0% | 106/106 | 1 | 2 | 39.9k | 79.7% | $0.11 | 1.1s |
| gemini-2.5-flash-lite | confusable_neighbors | 8/24 (33.3%) | 64.6% | 4.2% | 106/106 | 1.2 | 2.1 | 41.7k | 89.8% | $0.08 | 1.3s |
| gemini-2.5-flash-lite | direct_lexical | 6/12 (50%) | 100% | 25% | 106/106 | 1 | 2 | 40.0k | 95.5% | $0.06 | 1.1s |
| gemini-2.5-flash-lite | multi_tool_chains | 7/24 (29.2%) | 64.6% | 0% | 106/106 | 8.9 | 2.6 | 53.3k | 93.3% | $0.10 | 1.9s |
| gemini-2.5-flash-lite | restraint_noop | 6/18 (33.3%) | 75% | 11.1% | 106/106 | 1.1 | 1.9 | 37.7k | 95.6% | $0.05 | 1.0s |
| gemini-2.5-flash-lite | semantic_gap | 10/24 (41.7%) | 64.6% | 12.5% | 106/106 | 1.6 | 2.4 | 47.5k | 95.6% | $0.07 | 1.4s |
| gemini-3.5-flash-lite | assist_direct | 3/3 (100%) | 100% | 0% | 106/106 | 1 | 2 | 41.1k | 75.2% | $0.41 | 1.6s |
| gemini-3.5-flash-lite | confusable_neighbors | 21/24 (87.5%) | 100% | 12.5% | 106/106 | 2.5 | 3.3 | 69.0k | 65.3% | $0.89 | 2.6s |
| gemini-3.5-flash-lite | direct_lexical | 12/12 (100%) | 100% | 0% | 106/106 | 1 | 2 | 41.2k | 75.2% | $0.41 | 1.5s |
| gemini-3.5-flash-lite | multi_tool_chains | 21/24 (87.5%) | 91.7% | 12.5% | 106/106 | 3.8 | 4.3 | 89.9k | 57.1% | $1.35 | 3.2s |
| gemini-3.5-flash-lite | restraint_noop | 19/21 (90.5%) | 100% | 9.5% | 106/106 | 2.1 | 3.0 | 60.9k | 73.8% | $0.63 | 2.2s |
| gemini-3.5-flash-lite | semantic_gap | 24/24 (100%) | 100% | 0% | 106/106 | 2.1 | 3.1 | 63.7k | 76.7% | $0.61 | 2.2s |
| gemini-3.5-flash-lite-low | assist_direct | 3/3 (100%) | 100% | 0% | 106/106 | 1 | 2 | 41.1k | 75.2% | $0.41 | 1.6s |
| gemini-3.5-flash-lite-low | confusable_neighbors | 24/24 (100%) | 100% | 0% | 106/106 | 2.2 | 3.1 | 64.0k | 59.7% | $0.92 | 2.6s |
| gemini-3.5-flash-lite-low | direct_lexical | 12/12 (100%) | 100% | 0% | 106/106 | 1 | 2 | 41.2k | 75% | $0.41 | 1.7s |
| gemini-3.5-flash-lite-low | multi_tool_chains | 22/24 (91.7%) | 100% | 8.3% | 106/106 | 3.8 | 4.2 | 87.4k | 60.3% | $1.24 | 3.2s |
| gemini-3.5-flash-lite-low | restraint_noop | 21/21 (100%) | 100% | 0% | 106/106 | 2.4 | 3.2 | 66.8k | 68.9% | $0.78 | 2.5s |
| gemini-3.5-flash-lite-low | semantic_gap | 24/24 (100%) | 100% | 0% | 106/106 | 2.0 | 3.1 | 63.8k | 66.9% | $0.78 | 2.4s |
| gemini-3.8-flash-low | assist_direct | 3/3 (100%) | 100% | 0% | 106/106 | 1 | 2 | 41.2k | 75.1% | $2.03 | 4.7s |
| gemini-3.8-flash-low | confusable_neighbors | 23/24 (95.8%) | 100% | 4.2% | 106/106 | 2.8 | 3.6 | 75.5k | 61.7% | $5.13 | 10.2s |
| gemini-3.8-flash-low | direct_lexical | 12/12 (100%) | 100% | 0% | 106/106 | 1.2 | 2.2 | 46.5k | 76.5% | $2.21 | 5.4s |
| gemini-3.8-flash-low | multi_tool_chains | 22/24 (91.7%) | 100% | 0% | 106/106 | 5.2 | 4.8 | 104.2k | 70.4% | $5.88 | 14.4s |
| gemini-3.8-flash-low | restraint_noop | 21/21 (100%) | 100% | 0% | 106/106 | 3.5 | 4.4 | 91.6k | 65.9% | $5.68 | 12.1s |
| gemini-3.8-flash-low | semantic_gap | 24/24 (100%) | 100% | 0% | 106/106 | 2.5 | 3.5 | 73.0k | 55.8% | $5.53 | 8.6s |
| gemini-helium | assist_direct | 3/3 (100%) | 100% | 0% | 106/106 | 1 | 2 | 42.0k | 74.9% | $1.84 | 2.3s |
| gemini-helium | confusable_neighbors | 24/24 (100%) | 100% | 0% | 106/106 | 3.3 | 3.4 | 72.6k | 82.9% | $2.42 | 7.3s |
| gemini-helium | direct_lexical | 11/12 (91.7%) | 91.7% | 0% | 106/106 | 1.4 | 2.4 | 51.1k | 83.4% | $1.65 | 5.6s |
| gemini-helium | multi_tool_chains | 24/24 (100%) | 100% | 0% | 106/106 | 12.4 | 4.2 | 94.7k | 89.4% | $2.48 | 9.4s |
| gemini-helium | restraint_noop | 21/21 (100%) | 100% | 0% | 106/106 | 5.7 | 3.3 | 71.8k | 87% | $2.03 | 8.6s |
| gemini-helium | semantic_gap | 24/24 (100%) | 100% | 0% | 106/106 | 4.3 | 3.8 | 81.6k | 87.7% | $2.17 | 9.1s |
| gemini-helium-minimal | assist_direct | 3/3 (100%) | 100% | 0% | 106/106 | 1 | 2 | 41.9k | 75.1% | $1.83 | 2.8s |
| gemini-helium-minimal | confusable_neighbors | 24/24 (100%) | 100% | 0% | 106/106 | 2.5 | 3.1 | 66.0k | 77.8% | $2.67 | 6.1s |
| gemini-helium-minimal | direct_lexical | 10/12 (83.3%) | 83.3% | 0% | 106/106 | 1.1 | 2.1 | 43.8k | 75.6% | $1.89 | 4.2s |
| gemini-helium-minimal | multi_tool_chains | 24/24 (100%) | 100% | 0% | 106/106 | 3.5 | 3.3 | 70.5k | 81.9% | $2.47 | 6.4s |
| gemini-helium-minimal | restraint_noop | 21/21 (100%) | 100% | 0% | 106/106 | 1.3 | 2.1 | 45.0k | 80.1% | $1.67 | 4.5s |
| gemini-helium-minimal | semantic_gap | 21/24 (87.5%) | 93.8% | 0% | 106/106 | 2.0 | 2.7 | 56.2k | 84.5% | $1.73 | 6.1s |
| gpt-5.4-mini | assist_direct | 3/3 (100%) | 100% | 0% | 106/106 | 1 | 2 | 33.3k | 0% | $2.53 | 1.7s |
| gpt-5.4-mini | confusable_neighbors | 21/24 (87.5%) | 95.8% | 4.2% | 106/106 | 2.7 | 3 | 50.4k | 0% | $3.88 | 3.0s |
| gpt-5.4-mini | direct_lexical | 10/12 (83.3%) | 83.3% | 0% | 106/106 | 1.1 | 2.1 | 34.7k | 0% | $2.64 | 1.5s |
| gpt-5.4-mini | multi_tool_chains | 24/24 (100%) | 100% | 0% | 106/106 | 4.1 | 3.9 | 67.1k | 0% | $5.15 | 3.4s |
| gpt-5.4-mini | restraint_noop | 21/21 (100%) | 100% | 0% | 106/106 | 1.3 | 2 | 33.3k | 0% | $2.55 | 1.5s |
| gpt-5.4-mini | semantic_gap | 18/24 (75%) | 79.2% | 0% | 106/106 | 2.4 | 3 | 50.2k | 0% | $3.84 | 2.5s |
| gpt-6-luna | assist_direct | 3/3 (100%) | 100% | 0% | 106/106 | 1 | 2 | 33.3k | 0% | $0.34 | 1.6s |
| gpt-6-luna | confusable_neighbors | 18/24 (75%) | 87.5% | 12.5% | 106/106 | 1.9 | 2.9 | 48.1k | 0% | $0.49 | 2.3s |
| gpt-6-luna | direct_lexical | 12/12 (100%) | 100% | 0% | 106/106 | 1.2 | 2.2 | 37.5k | 0% | $0.38 | 1.9s |
| gpt-6-luna | multi_tool_chains | 23/24 (95.8%) | 95.8% | 0% | 106/106 | 5.1 | 4.5 | 76.2k | 0% | $0.77 | 3.9s |
| gpt-6-luna | restraint_noop | 21/21 (100%) | 100% | 0% | 106/106 | 1.4 | 2.2 | 37.3k | 0% | $0.38 | 1.6s |
| gpt-6-luna | semantic_gap | 14/24 (58.3%) | 68.8% | 4.2% | 106/106 | 2.2 | 3.2 | 54.4k | 0% | $0.55 | 2.4s |
| gpt-6-luna-none | assist_direct | 3/3 (100%) | 100% | 0% | 106/106 | 1 | 2 | 33.3k | 0% | $0.34 | 2.3s |
| gpt-6-luna-none | confusable_neighbors | 20/24 (83.3%) | 95.8% | 12.5% | 106/106 | 2.2 | 3.2 | 53.0k | 0% | $0.54 | 2.7s |
| gpt-6-luna-none | direct_lexical | 12/12 (100%) | 100% | 0% | 106/106 | 1.2 | 2.2 | 37.5k | 0% | $0.38 | 1.5s |
| gpt-6-luna-none | multi_tool_chains | 22/24 (91.7%) | 100% | 0% | 106/106 | 9.4 | 5.2 | 92.5k | 0% | $0.94 | 4.2s |
| gpt-6-luna-none | restraint_noop | 15/21 (71.4%) | 93.3% | 23.8% | 106/106 | 2.0 | 2.9 | 47.7k | 0% | $0.48 | 2.0s |
| gpt-6-luna-none | semantic_gap | 17/24 (70.8%) | 72.9% | 0% | 106/106 | 2.6 | 3.6 | 60.0k | 0% | $0.60 | 2.7s |
| gpt-6.1-terra | assist_direct | 3/3 (100%) | 100% | 0% | 106/106 | 1 | 2 | 33.3k | 0% | $3.35 | 2.3s |
| gpt-6.1-terra | confusable_neighbors | 24/24 (100%) | 100% | 0% | 106/106 | 2.5 | 3.2 | 53.0k | 0% | $5.36 | 3.7s |
| gpt-6.1-terra | direct_lexical | 9/12 (75%) | 91.7% | 0% | 106/106 | 1.2 | 2.2 | 36.1k | 0% | $3.63 | 2.3s |
| gpt-6.1-terra | multi_tool_chains | 23/24 (95.8%) | 100% | 0% | 106/106 | 10.7 | 4.0 | 71.8k | 0% | $7.33 | 6.4s |
| gpt-6.1-terra | restraint_noop | 21/21 (100%) | 100% | 0% | 106/106 | 1.1 | 2 | 33.3k | 0% | $3.36 | 2.2s |
| gpt-6.1-terra | semantic_gap | 23/24 (95.8%) | 97.9% | 0% | 106/106 | 2.5 | 2.8 | 47.5k | 0% | $4.80 | 3.2s |
| gpt-6.2-sol | assist_direct | 3/3 (100%) | 100% | 0% | 106/106 | 1 | 2 | 33.3k | 0% | $6.69 | 2.5s |
| gpt-6.2-sol | confusable_neighbors | 24/24 (100%) | 100% | 0% | 106/106 | 2.6 | 3.4 | 57.2k | 0% | $11.6 | 4.0s |
| gpt-6.2-sol | direct_lexical | 12/12 (100%) | 100% | 0% | 106/106 | 1.2 | 2.2 | 37.5k | 0% | $7.55 | 2.3s |
| gpt-6.2-sol | multi_tool_chains | 24/24 (100%) | 95.8% | 0% | 106/106 | 3.4 | 3.7 | 62.2k | 0% | $12.6 | 4.4s |
| gpt-6.2-sol | restraint_noop | 20/21 (95.2%) | 93.3% | 0% | 106/106 | 1.1 | 1.9 | 32.5k | 0% | $6.56 | 2.3s |
| gpt-6.2-sol | semantic_gap | 21/24 (87.5%) | 93.8% | 0% | 106/106 | 2.0 | 2.9 | 48.1k | 0% | $9.70 | 3.2s |

</details>

## `control_admin` (Home Assistant `2027.1.0b0`)

![control_admin Pass Rate vs. Latency](control_admin/2027.1.0b0/pareto.svg)

![control_admin Pass Rate vs. Cost](control_admin/2027.1.0b0/pareto-cost.svg)

Raw summary: [`pareto-report.yaml`](control_admin/2027.1.0b0/pareto-report.yaml)

### Overall

| Model | Pass | Recall | Unint. | Tools | Calls | Turns | In Tok | Cache | $/100 | Latency |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [gemini-2.5-flash](control_admin/2027.1.0b0/gemini-2.5-flash/) | 20/20 (100%) | 100% | 0% | 98/98 | 2.1 | 2.9 | 51.5k | 67% | $0.63 | 2.1s |
| [gemini-helium-minimal](control_admin/2027.1.0b0/gemini-helium-minimal/) | 20/20 (100%) | 100% | 0% | 98/98 | 2.2 | 2.9 | 53.7k | 59.5% | $3.58 | 4.4s |
| [gemini-3.5-flash-lite-minimal](control_admin/2027.1.0b0/gemini-3.5-flash-lite-minimal/) | 20/20 (100%) | 100% | 0% | 98/98 | 2.2 | 3 | 54.2k | 57.6% | $0.80 | 2.3s |
| [gemini-3.5-flash-lite-low](control_admin/2027.1.0b0/gemini-3.5-flash-lite-low/) | 20/20 (100%) | 100% | 0% | 98/98 | 2.2 | 3.0 | 55.1k | 62.5% | $0.74 | 2.2s |
| [gemini-helium](control_admin/2027.1.0b0/gemini-helium/) | 20/20 (100%) | 100% | 0% | 98/98 | 3.5 | 3.3 | 61.8k | 62.1% | $3.91 | 6.5s |
| [gemini-3.8-flash-low](control_admin/2027.1.0b0/gemini-3.8-flash-low/) | 20/20 (100%) | 100% | 0% | 98/98 | 3.2 | 3.6 | 67.3k | 65.7% | $4.20 | 9.2s |
| [gemini-3.8-flash](control_admin/2027.1.0b0/gemini-3.8-flash/) | 20/20 (100%) | 100% | 0% | 98/98 | 3.2 | 3.9 | 71.4k | 65.8% | $4.46 | 10.1s |
| [gemini-helium-low](control_admin/2027.1.0b0/gemini-helium-low/) | 19/20 (95%) | 94.7% | 0% | 98/98 | 2.4 | 3.0 | 54.7k | 60% | $3.61 | 5.6s |
| [gemini-3.5-flash-lite](control_admin/2027.1.0b0/gemini-3.5-flash-lite/) | 19/20 (95%) | 94.7% | 5% | 98/98 | 2.4 | 3.1 | 56.1k | 61.5% | $0.77 | 2.2s |
| [gemini-2.5-flash-lite](control_admin/2027.1.0b0/gemini-2.5-flash-lite/) | 12/20 (60%) | 78.9% | 5% | 98/98 | 1.2 | 2.1 | 37.4k | 95.7% | $0.05 | 1.2s |

<details>
<summary>By Slice Breakdown</summary>

| Model | Slice | Pass | Recall | Unint. | Tools | Calls | Turns | In Tok | Cache | $/100 | Latency |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gemini-2.5-flash | confusable_neighbors | 4/4 (100%) | 100% | 0% | 98/98 | 3 | 3.8 | 68.0k | 65.1% | $0.87 | 2.8s |
| gemini-2.5-flash | direct_lexical | 4/4 (100%) | 100% | 0% | 98/98 | 1 | 2 | 36.1k | 77.8% | $0.34 | 1.9s |
| gemini-2.5-flash | multi_tool_chains | 4/4 (100%) | 100% | 0% | 98/98 | 2.8 | 3 | 54.2k | 59.1% | $0.79 | 2.0s |
| gemini-2.5-flash | restraint_noop | 2/2 (100%) | 100% | 0% | 98/98 | 2.5 | 3 | 54.1k | 59.1% | $0.78 | 2.2s |
| gemini-2.5-flash | semantic_gap | 6/6 (100%) | 100% | 0% | 98/98 | 1.7 | 2.7 | 48.1k | 72.2% | $0.52 | 2.0s |
| gemini-2.5-flash-lite | confusable_neighbors | 1/4 (25%) | 87.5% | 0% | 98/98 | 1.5 | 2.5 | 43.4k | 88.3% | $0.09 | 1.5s |
| gemini-2.5-flash-lite | direct_lexical | 3/4 (75%) | 100% | 25% | 98/98 | 1 | 2 | 35.0k | 97.5% | $0.04 | 1.2s |
| gemini-2.5-flash-lite | multi_tool_chains | 2/4 (50%) | 62.5% | 0% | 98/98 | 1.8 | 2.5 | 43.4k | 98.1% | $0.05 | 1.4s |
| gemini-2.5-flash-lite | restraint_noop | 2/2 (100%) | 100% | 0% | 98/98 | 1 | 1.5 | 26.0k | 98.2% | $0.03 | 929ms |
| gemini-2.5-flash-lite | semantic_gap | 4/6 (66.7%) | 66.7% | 0% | 98/98 | 1 | 2 | 34.7k | 98.2% | $0.04 | 1.1s |
| gemini-3.5-flash-lite | confusable_neighbors | 3/4 (75%) | 75% | 25% | 98/98 | 3.2 | 4 | 72.6k | 66.4% | $0.90 | 2.8s |
| gemini-3.5-flash-lite | direct_lexical | 4/4 (100%) | 100% | 0% | 98/98 | 1 | 2 | 36.1k | 55.3% | $0.56 | 1.5s |
| gemini-3.5-flash-lite | multi_tool_chains | 4/4 (100%) | 100% | 0% | 98/98 | 2.5 | 2.8 | 49.7k | 56.4% | $0.76 | 2.0s |
| gemini-3.5-flash-lite | restraint_noop | 2/2 (100%) | 100% | 0% | 98/98 | 5 | 5.5 | 99.9k | 72.7% | $1.07 | 3.8s |
| gemini-3.5-flash-lite | semantic_gap | 6/6 (100%) | 100% | 0% | 98/98 | 1.7 | 2.7 | 48.1k | 55.4% | $0.74 | 1.8s |
| gemini-3.5-flash-lite-low | confusable_neighbors | 4/4 (100%) | 100% | 0% | 98/98 | 3.5 | 4.2 | 77.1k | 67.8% | $0.93 | 3.0s |
| gemini-3.5-flash-lite-low | direct_lexical | 4/4 (100%) | 100% | 0% | 98/98 | 1 | 2 | 36.1k | 44.2% | $0.66 | 1.4s |
| gemini-3.5-flash-lite-low | multi_tool_chains | 4/4 (100%) | 100% | 0% | 98/98 | 2.5 | 3 | 54.2k | 66.4% | $0.68 | 2.3s |
| gemini-3.5-flash-lite-low | restraint_noop | 2/2 (100%) | 100% | 0% | 98/98 | 3.5 | 4 | 72.3k | 77.5% | $0.68 | 2.7s |
| gemini-3.5-flash-lite-low | semantic_gap | 6/6 (100%) | 100% | 0% | 98/98 | 1.7 | 2.7 | 48.1k | 55.4% | $0.74 | 2.2s |
| gemini-3.5-flash-lite-minimal | confusable_neighbors | 4/4 (100%) | 100% | 0% | 98/98 | 3 | 3.8 | 68.0k | 59.1% | $0.98 | 2.8s |
| gemini-3.5-flash-lite-minimal | direct_lexical | 4/4 (100%) | 100% | 0% | 98/98 | 1 | 2 | 36.1k | 44.2% | $0.66 | 1.5s |
| gemini-3.5-flash-lite-minimal | multi_tool_chains | 4/4 (100%) | 100% | 0% | 98/98 | 2.5 | 3 | 54.2k | 59.1% | $0.78 | 2.3s |
| gemini-3.5-flash-lite-minimal | restraint_noop | 2/2 (100%) | 100% | 0% | 98/98 | 4 | 4.5 | 81.4k | 69% | $0.95 | 3.4s |
| gemini-3.5-flash-lite-minimal | semantic_gap | 6/6 (100%) | 100% | 0% | 98/98 | 1.7 | 2.7 | 48.1k | 55.4% | $0.74 | 2.0s |
| gemini-3.8-flash | confusable_neighbors | 4/4 (100%) | 100% | 0% | 98/98 | 5 | 5.2 | 99.8k | 72.1% | $5.39 | 15.4s |
| gemini-3.8-flash | direct_lexical | 4/4 (100%) | 100% | 0% | 98/98 | 1.8 | 2.8 | 50.2k | 56.3% | $3.77 | 8.1s |
| gemini-3.8-flash | multi_tool_chains | 4/4 (100%) | 100% | 0% | 98/98 | 3 | 3.2 | 59.3k | 61.3% | $4.07 | 8.5s |
| gemini-3.8-flash | restraint_noop | 2/2 (100%) | 100% | 0% | 98/98 | 6 | 6 | 112.6k | 74.3% | $5.79 | 11.0s |
| gemini-3.8-flash | semantic_gap | 6/6 (100%) | 100% | 0% | 98/98 | 2.3 | 3.3 | 61.0k | 61.9% | $4.12 | 8.5s |
| gemini-3.8-flash-low | confusable_neighbors | 4/4 (100%) | 100% | 0% | 98/98 | 4.2 | 4.8 | 89.4k | 70.3% | $5.03 | 15.0s |
| gemini-3.8-flash-low | direct_lexical | 4/4 (100%) | 100% | 0% | 98/98 | 1.2 | 2.2 | 40.8k | 49.2% | $3.45 | 5.2s |
| gemini-3.8-flash-low | multi_tool_chains | 4/4 (100%) | 100% | 0% | 98/98 | 2.8 | 3 | 54.6k | 59% | $3.91 | 6.3s |
| gemini-3.8-flash-low | restraint_noop | 2/2 (100%) | 100% | 0% | 98/98 | 8.5 | 6 | 112.3k | 74.3% | $5.76 | 16.2s |
| gemini-3.8-flash-low | semantic_gap | 6/6 (100%) | 100% | 0% | 98/98 | 2.5 | 3.5 | 63.8k | 67.4% | $3.83 | 7.8s |
| gemini-helium | confusable_neighbors | 4/4 (100%) | 100% | 0% | 98/98 | 4 | 4.2 | 80.2k | 68% | $4.38 | 9.5s |
| gemini-helium | direct_lexical | 4/4 (100%) | 100% | 0% | 98/98 | 1.2 | 2.2 | 41.6k | 49.6% | $3.35 | 4.2s |
| gemini-helium | multi_tool_chains | 4/4 (100%) | 100% | 0% | 98/98 | 3.2 | 3.2 | 60.5k | 61.7% | $3.85 | 4.7s |
| gemini-helium | restraint_noop | 2/2 (100%) | 100% | 0% | 98/98 | 8.5 | 3.5 | 67.0k | 63.8% | $4.21 | 8.8s |
| gemini-helium | semantic_gap | 6/6 (100%) | 100% | 0% | 98/98 | 3 | 3.3 | 62.2k | 62.3% | $3.90 | 6.4s |
| gemini-helium-low | confusable_neighbors | 4/4 (100%) | 100% | 0% | 98/98 | 2.8 | 3.5 | 65.0k | 63.1% | $3.98 | 6.0s |
| gemini-helium-low | direct_lexical | 3/4 (75%) | 75% | 0% | 98/98 | 1 | 2 | 36.9k | 44.1% | $3.25 | 4.0s |
| gemini-helium-low | multi_tool_chains | 4/4 (100%) | 100% | 0% | 98/98 | 2.8 | 3 | 55.6k | 58.9% | $3.75 | 4.6s |
| gemini-helium-low | restraint_noop | 2/2 (100%) | 100% | 0% | 98/98 | 3 | 3 | 55.5k | 58.9% | $3.78 | 9.7s |
| gemini-helium-low | semantic_gap | 6/6 (100%) | 100% | 0% | 98/98 | 2.7 | 3.2 | 58.8k | 65.2% | $3.44 | 5.6s |
| gemini-helium-minimal | confusable_neighbors | 4/4 (100%) | 100% | 0% | 98/98 | 2.8 | 3.5 | 65.0k | 63.2% | $3.98 | 5.2s |
| gemini-helium-minimal | direct_lexical | 4/4 (100%) | 100% | 0% | 98/98 | 1.2 | 2.2 | 41.5k | 49.1% | $3.37 | 3.7s |
| gemini-helium-minimal | multi_tool_chains | 4/4 (100%) | 100% | 0% | 98/98 | 2.8 | 3 | 55.6k | 59% | $3.75 | 4.4s |
| gemini-helium-minimal | restraint_noop | 2/2 (100%) | 100% | 0% | 98/98 | 2 | 2.5 | 46.2k | 53% | $3.54 | 4.2s |
| gemini-helium-minimal | semantic_gap | 6/6 (100%) | 100% | 0% | 98/98 | 2.2 | 3 | 55.5k | 64% | $3.34 | 4.5s |

</details>
