# Home Assistant Control Evals — Results

Auto-generated Pareto evaluation summary across Home Assistant admin control
and tool-search benchmarks. Regenerate with `./script/build_leaderboard`.

_Note: `Tools` shows `avg tools sent per turn / total registered pool`. Output tokens are tracked in `pareto-report.yaml` but omitted here until HA exposes reasoning/thinking token counts._

## `control_admin` (Home Assistant `2027.1.0b0`)

![control_admin Pareto chart](control_admin/2027.1.0b0/pareto.svg)

Raw summary: [`pareto-report.yaml`](control_admin/2027.1.0b0/pareto-report.yaml)

### Overall

| Model | Pass | Recall | Unint. | Tools | Calls | Turns | In Tok | Cache | Latency |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [gemini-2.5-flash](control_admin/2027.1.0b0/gemini-2.5-flash/) | 20/20 (100%) | 100% | 0% | 98/98 | 2.1 | 2.9 | 51.5k | 67% | 2.1s |
| [gemini-helium-minimal](control_admin/2027.1.0b0/gemini-helium-minimal/) | 20/20 (100%) | 100% | 0% | 98/98 | 2.2 | 2.9 | 53.7k | 59.5% | 4.4s |
| [gemini-3.5-flash-lite-minimal](control_admin/2027.1.0b0/gemini-3.5-flash-lite-minimal/) | 20/20 (100%) | 100% | 0% | 98/98 | 2.2 | 3 | 54.2k | 57.6% | 2.3s |
| [gemini-3.5-flash-lite-low](control_admin/2027.1.0b0/gemini-3.5-flash-lite-low/) | 20/20 (100%) | 100% | 0% | 98/98 | 2.2 | 3.0 | 55.1k | 62.5% | 2.2s |
| [gemini-helium](control_admin/2027.1.0b0/gemini-helium/) | 20/20 (100%) | 100% | 0% | 98/98 | 3.5 | 3.3 | 61.8k | 62.1% | 6.5s |
| [gemini-3.8-flash-low](control_admin/2027.1.0b0/gemini-3.8-flash-low/) | 20/20 (100%) | 100% | 0% | 98/98 | 3.2 | 3.6 | 67.3k | 65.7% | 9.2s |
| [gemini-3.8-flash](control_admin/2027.1.0b0/gemini-3.8-flash/) | 20/20 (100%) | 100% | 0% | 98/98 | 3.2 | 3.9 | 71.4k | 65.8% | 10.1s |
| [gemini-helium-low](control_admin/2027.1.0b0/gemini-helium-low/) | 19/20 (95%) | 94.7% | 0% | 98/98 | 2.4 | 3.0 | 54.7k | 60% | 5.6s |
| [gemini-3.5-flash-lite](control_admin/2027.1.0b0/gemini-3.5-flash-lite/) | 19/20 (95%) | 94.7% | 5% | 98/98 | 2.4 | 3.1 | 56.1k | 61.5% | 2.2s |
| [gemini-2.5-flash-lite](control_admin/2027.1.0b0/gemini-2.5-flash-lite/) | 12/20 (60%) | 78.9% | 5% | 98/98 | 1.2 | 2.1 | 37.4k | 95.7% | 1.2s |

<details>
<summary>By Slice Breakdown</summary>

| Model | Slice | Pass | Recall | Unint. | Tools | Calls | Turns | In Tok | Cache | Latency |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gemini-2.5-flash | confusable_neighbors | 4/4 (100%) | 100% | 0% | 98/98 | 3 | 3.8 | 68.0k | 65.1% | 2.8s |
| gemini-2.5-flash | direct_lexical | 4/4 (100%) | 100% | 0% | 98/98 | 1 | 2 | 36.1k | 77.8% | 1.9s |
| gemini-2.5-flash | multi_tool_chains | 4/4 (100%) | 100% | 0% | 98/98 | 2.8 | 3 | 54.2k | 59.1% | 2.0s |
| gemini-2.5-flash | restraint_noop | 2/2 (100%) | 100% | 0% | 98/98 | 2.5 | 3 | 54.1k | 59.1% | 2.2s |
| gemini-2.5-flash | semantic_gap | 6/6 (100%) | 100% | 0% | 98/98 | 1.7 | 2.7 | 48.1k | 72.2% | 2.0s |
| gemini-2.5-flash-lite | confusable_neighbors | 1/4 (25%) | 87.5% | 0% | 98/98 | 1.5 | 2.5 | 43.4k | 88.3% | 1.5s |
| gemini-2.5-flash-lite | direct_lexical | 3/4 (75%) | 100% | 25% | 98/98 | 1 | 2 | 35.0k | 97.5% | 1.2s |
| gemini-2.5-flash-lite | multi_tool_chains | 2/4 (50%) | 62.5% | 0% | 98/98 | 1.8 | 2.5 | 43.4k | 98.1% | 1.4s |
| gemini-2.5-flash-lite | restraint_noop | 2/2 (100%) | 100% | 0% | 98/98 | 1 | 1.5 | 26.0k | 98.2% | 929ms |
| gemini-2.5-flash-lite | semantic_gap | 4/6 (66.7%) | 66.7% | 0% | 98/98 | 1 | 2 | 34.7k | 98.2% | 1.1s |
| gemini-3.5-flash-lite | confusable_neighbors | 3/4 (75%) | 75% | 25% | 98/98 | 3.2 | 4 | 72.6k | 66.4% | 2.8s |
| gemini-3.5-flash-lite | direct_lexical | 4/4 (100%) | 100% | 0% | 98/98 | 1 | 2 | 36.1k | 55.3% | 1.5s |
| gemini-3.5-flash-lite | multi_tool_chains | 4/4 (100%) | 100% | 0% | 98/98 | 2.5 | 2.8 | 49.7k | 56.4% | 2.0s |
| gemini-3.5-flash-lite | restraint_noop | 2/2 (100%) | 100% | 0% | 98/98 | 5 | 5.5 | 99.9k | 72.7% | 3.8s |
| gemini-3.5-flash-lite | semantic_gap | 6/6 (100%) | 100% | 0% | 98/98 | 1.7 | 2.7 | 48.1k | 55.4% | 1.8s |
| gemini-3.5-flash-lite-low | confusable_neighbors | 4/4 (100%) | 100% | 0% | 98/98 | 3.5 | 4.2 | 77.1k | 67.8% | 3.0s |
| gemini-3.5-flash-lite-low | direct_lexical | 4/4 (100%) | 100% | 0% | 98/98 | 1 | 2 | 36.1k | 44.2% | 1.4s |
| gemini-3.5-flash-lite-low | multi_tool_chains | 4/4 (100%) | 100% | 0% | 98/98 | 2.5 | 3 | 54.2k | 66.4% | 2.3s |
| gemini-3.5-flash-lite-low | restraint_noop | 2/2 (100%) | 100% | 0% | 98/98 | 3.5 | 4 | 72.3k | 77.5% | 2.7s |
| gemini-3.5-flash-lite-low | semantic_gap | 6/6 (100%) | 100% | 0% | 98/98 | 1.7 | 2.7 | 48.1k | 55.4% | 2.2s |
| gemini-3.5-flash-lite-minimal | confusable_neighbors | 4/4 (100%) | 100% | 0% | 98/98 | 3 | 3.8 | 68.0k | 59.1% | 2.8s |
| gemini-3.5-flash-lite-minimal | direct_lexical | 4/4 (100%) | 100% | 0% | 98/98 | 1 | 2 | 36.1k | 44.2% | 1.5s |
| gemini-3.5-flash-lite-minimal | multi_tool_chains | 4/4 (100%) | 100% | 0% | 98/98 | 2.5 | 3 | 54.2k | 59.1% | 2.3s |
| gemini-3.5-flash-lite-minimal | restraint_noop | 2/2 (100%) | 100% | 0% | 98/98 | 4 | 4.5 | 81.4k | 69% | 3.4s |
| gemini-3.5-flash-lite-minimal | semantic_gap | 6/6 (100%) | 100% | 0% | 98/98 | 1.7 | 2.7 | 48.1k | 55.4% | 2.0s |
| gemini-3.8-flash | confusable_neighbors | 4/4 (100%) | 100% | 0% | 98/98 | 5 | 5.2 | 99.8k | 72.1% | 15.4s |
| gemini-3.8-flash | direct_lexical | 4/4 (100%) | 100% | 0% | 98/98 | 1.8 | 2.8 | 50.2k | 56.3% | 8.1s |
| gemini-3.8-flash | multi_tool_chains | 4/4 (100%) | 100% | 0% | 98/98 | 3 | 3.2 | 59.3k | 61.3% | 8.5s |
| gemini-3.8-flash | restraint_noop | 2/2 (100%) | 100% | 0% | 98/98 | 6 | 6 | 112.6k | 74.3% | 11.0s |
| gemini-3.8-flash | semantic_gap | 6/6 (100%) | 100% | 0% | 98/98 | 2.3 | 3.3 | 61.0k | 61.9% | 8.5s |
| gemini-3.8-flash-low | confusable_neighbors | 4/4 (100%) | 100% | 0% | 98/98 | 4.2 | 4.8 | 89.4k | 70.3% | 15.0s |
| gemini-3.8-flash-low | direct_lexical | 4/4 (100%) | 100% | 0% | 98/98 | 1.2 | 2.2 | 40.8k | 49.2% | 5.2s |
| gemini-3.8-flash-low | multi_tool_chains | 4/4 (100%) | 100% | 0% | 98/98 | 2.8 | 3 | 54.6k | 59% | 6.3s |
| gemini-3.8-flash-low | restraint_noop | 2/2 (100%) | 100% | 0% | 98/98 | 8.5 | 6 | 112.3k | 74.3% | 16.2s |
| gemini-3.8-flash-low | semantic_gap | 6/6 (100%) | 100% | 0% | 98/98 | 2.5 | 3.5 | 63.8k | 67.4% | 7.8s |
| gemini-helium | confusable_neighbors | 4/4 (100%) | 100% | 0% | 98/98 | 4 | 4.2 | 80.2k | 68% | 9.5s |
| gemini-helium | direct_lexical | 4/4 (100%) | 100% | 0% | 98/98 | 1.2 | 2.2 | 41.6k | 49.6% | 4.2s |
| gemini-helium | multi_tool_chains | 4/4 (100%) | 100% | 0% | 98/98 | 3.2 | 3.2 | 60.5k | 61.7% | 4.7s |
| gemini-helium | restraint_noop | 2/2 (100%) | 100% | 0% | 98/98 | 8.5 | 3.5 | 67.0k | 63.8% | 8.8s |
| gemini-helium | semantic_gap | 6/6 (100%) | 100% | 0% | 98/98 | 3 | 3.3 | 62.2k | 62.3% | 6.4s |
| gemini-helium-low | confusable_neighbors | 4/4 (100%) | 100% | 0% | 98/98 | 2.8 | 3.5 | 65.0k | 63.1% | 6.0s |
| gemini-helium-low | direct_lexical | 3/4 (75%) | 75% | 0% | 98/98 | 1 | 2 | 36.9k | 44.1% | 4.0s |
| gemini-helium-low | multi_tool_chains | 4/4 (100%) | 100% | 0% | 98/98 | 2.8 | 3 | 55.6k | 58.9% | 4.6s |
| gemini-helium-low | restraint_noop | 2/2 (100%) | 100% | 0% | 98/98 | 3 | 3 | 55.5k | 58.9% | 9.7s |
| gemini-helium-low | semantic_gap | 6/6 (100%) | 100% | 0% | 98/98 | 2.7 | 3.2 | 58.8k | 65.2% | 5.6s |
| gemini-helium-minimal | confusable_neighbors | 4/4 (100%) | 100% | 0% | 98/98 | 2.8 | 3.5 | 65.0k | 63.2% | 5.2s |
| gemini-helium-minimal | direct_lexical | 4/4 (100%) | 100% | 0% | 98/98 | 1.2 | 2.2 | 41.5k | 49.1% | 3.7s |
| gemini-helium-minimal | multi_tool_chains | 4/4 (100%) | 100% | 0% | 98/98 | 2.8 | 3 | 55.6k | 59% | 4.4s |
| gemini-helium-minimal | restraint_noop | 2/2 (100%) | 100% | 0% | 98/98 | 2 | 2.5 | 46.2k | 53% | 4.2s |
| gemini-helium-minimal | semantic_gap | 6/6 (100%) | 100% | 0% | 98/98 | 2.2 | 3 | 55.5k | 64% | 4.5s |

</details>

## `control_assist_admin` (Home Assistant `2027.1.0b0`)

![control_assist_admin Pareto chart](control_assist_admin/2027.1.0b0/pareto.svg)

Raw summary: [`pareto-report.yaml`](control_assist_admin/2027.1.0b0/pareto-report.yaml)

### Overall

| Model | Pass | Recall | Unint. | Tools | Calls | Turns | In Tok | Cache | Latency |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [gemini-3.5-flash-lite](control_assist_admin/2027.1.0b0/gemini-3.5-flash-lite/) | 100/108 (92.6%) | 98% | 7.4% | 106/106 | 2.4 | 3.2 | 67.0k | 67.6% | 2.4s |

<details>
<summary>By Slice Breakdown</summary>

| Model | Slice | Pass | Recall | Unint. | Tools | Calls | Turns | In Tok | Cache | Latency |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gemini-3.5-flash-lite | assist_direct | 3/3 (100%) | 100% | 0% | 106/106 | 1 | 2 | 41.1k | 75.2% | 1.6s |
| gemini-3.5-flash-lite | confusable_neighbors | 21/24 (87.5%) | 100% | 12.5% | 106/106 | 2.5 | 3.3 | 69.0k | 65.3% | 2.6s |
| gemini-3.5-flash-lite | direct_lexical | 12/12 (100%) | 100% | 0% | 106/106 | 1 | 2 | 41.2k | 75.2% | 1.5s |
| gemini-3.5-flash-lite | multi_tool_chains | 21/24 (87.5%) | 91.7% | 12.5% | 106/106 | 3.8 | 4.3 | 89.9k | 57.1% | 3.2s |
| gemini-3.5-flash-lite | restraint_noop | 19/21 (90.5%) | 100% | 9.5% | 106/106 | 2.1 | 3.0 | 60.9k | 73.8% | 2.2s |
| gemini-3.5-flash-lite | semantic_gap | 24/24 (100%) | 100% | 0% | 106/106 | 2.1 | 3.1 | 63.7k | 76.7% | 2.2s |

</details>
