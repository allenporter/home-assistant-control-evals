# Home Assistant Control Evals — Results

Auto-generated Pareto evaluation summary across Home Assistant admin control
and tool-search benchmarks. Regenerate with `./script/build_leaderboard`.

## `control_admin` (Home Assistant `2027.1.0b0`)

Raw summary: [`pareto-report.yaml`](control_admin/2027.1.0b0/pareto-report.yaml)

### Overall

| Model | Slice | Pass | Recall | Unint. Mut. | Pool | Tools/Turn | Calls | Turns | In Tok | Cache | Out Tok | ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [gemini-2.5-flash](control_admin/2027.1.0b0/gemini-2.5-flash/) | all | 20/20 (100.0%) | 100.0% | 0.0% | 98 | 98.0 | 2.1 | 2.9 | 51514.7 | 67.0% | 73.5 | 2145.8 |
| [gemini-helium](control_admin/2027.1.0b0/gemini-helium/) | all | 20/20 (100.0%) | 100.0% | 0.0% | 98 | 98.0 | 3.5 | 3.3 | 61806.2 | 62.1% | 139.2 | 6476.6 |
| [gemini-3.5-flash-lite](control_admin/2027.1.0b0/gemini-3.5-flash-lite/) | all | 19/20 (95.0%) | 94.7% | 5.0% | 98 | 98.0 | 2.4 | 3.1 | 56103.1 | 61.5% | 82.8 | 2176.0 |
| [gemini-2.5-flash-lite](control_admin/2027.1.0b0/gemini-2.5-flash-lite/) | all | 12/20 (60.0%) | 78.9% | 5.0% | 98 | 98.0 | 1.2 | 2.1 | 37353.8 | 95.7% | 55.9 | 1239.5 |

<details>
<summary>By Slice Breakdown</summary>

| Model | Slice | Pass | Recall | Unint. Mut. | Pool | Tools/Turn | Calls | Turns | In Tok | Cache | Out Tok | ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gemini-2.5-flash | confusable_neighbors | 4/4 (100.0%) | 100.0% | 0.0% | 98 | 98.0 | 3.0 | 3.8 | 68023.5 | 65.1% | 90.8 | 2822.4 |
| gemini-2.5-flash | direct_lexical | 4/4 (100.0%) | 100.0% | 0.0% | 98 | 98.0 | 1.0 | 2.0 | 36050.5 | 77.8% | 50.5 | 1864.4 |
| gemini-2.5-flash | multi_tool_chains | 4/4 (100.0%) | 100.0% | 0.0% | 98 | 98.0 | 2.8 | 3.0 | 54233.0 | 59.1% | 91.5 | 2017.3 |
| gemini-2.5-flash | restraint_noop | 2/2 (100.0%) | 100.0% | 0.0% | 98 | 98.0 | 2.5 | 3.0 | 54119.5 | 59.1% | 74.0 | 2191.7 |
| gemini-2.5-flash | semantic_gap | 6/6 (100.0%) | 100.0% | 0.0% | 98 | 98.0 | 1.7 | 2.7 | 48137.8 | 72.2% | 65.3 | 1952.6 |
| gemini-2.5-flash-lite | confusable_neighbors | 1/4 (25.0%) | 87.5% | 0.0% | 98 | 98.0 | 1.5 | 2.5 | 43368.8 | 88.3% | 64.0 | 1465.3 |
| gemini-2.5-flash-lite | direct_lexical | 3/4 (75.0%) | 100.0% | 25.0% | 98 | 98.0 | 1.0 | 2.0 | 34954.0 | 97.5% | 46.5 | 1213.6 |
| gemini-2.5-flash-lite | multi_tool_chains | 2/4 (50.0%) | 62.5% | 0.0% | 98 | 98.0 | 1.8 | 2.5 | 43409.2 | 98.1% | 70.2 | 1418.9 |
| gemini-2.5-flash-lite | restraint_noop | 2/2 (100.0%) | 100.0% | 0.0% | 98 | 98.0 | 1.0 | 1.5 | 26028.0 | 98.2% | 62.0 | 929.2 |
| gemini-2.5-flash-lite | semantic_gap | 4/6 (66.7%) | 66.7% | 0.0% | 98 | 98.0 | 1.0 | 2.0 | 34681.8 | 98.2% | 45.0 | 1090.0 |
| gemini-3.5-flash-lite | confusable_neighbors | 3/4 (75.0%) | 75.0% | 25.0% | 98 | 98.0 | 3.2 | 4.0 | 72607.2 | 66.4% | 115.0 | 2836.2 |
| gemini-3.5-flash-lite | direct_lexical | 4/4 (100.0%) | 100.0% | 0.0% | 98 | 98.0 | 1.0 | 2.0 | 36050.5 | 55.3% | 50.2 | 1460.6 |
| gemini-3.5-flash-lite | multi_tool_chains | 4/4 (100.0%) | 100.0% | 0.0% | 98 | 98.0 | 2.5 | 2.8 | 49683.5 | 56.4% | 85.0 | 1993.4 |
| gemini-3.5-flash-lite | restraint_noop | 2/2 (100.0%) | 100.0% | 0.0% | 98 | 98.0 | 5.0 | 5.5 | 99944.5 | 72.7% | 131.0 | 3821.7 |
| gemini-3.5-flash-lite | semantic_gap | 6/6 (100.0%) | 100.0% | 0.0% | 98 | 98.0 | 1.7 | 2.7 | 48134.7 | 55.4% | 65.3 | 1786.0 |
| gemini-helium | confusable_neighbors | 4/4 (100.0%) | 100.0% | 0.0% | 98 | 98.0 | 4.0 | 4.2 | 80183.0 | 68.0% | 162.8 | 9453.2 |
| gemini-helium | direct_lexical | 4/4 (100.0%) | 100.0% | 0.0% | 98 | 98.0 | 1.2 | 2.2 | 41615.8 | 49.6% | 61.2 | 4152.9 |
| gemini-helium | multi_tool_chains | 4/4 (100.0%) | 100.0% | 0.0% | 98 | 98.0 | 3.2 | 3.2 | 60476.2 | 61.7% | 127.8 | 4722.6 |
| gemini-helium | restraint_noop | 2/2 (100.0%) | 100.0% | 0.0% | 98 | 98.0 | 8.5 | 3.5 | 67035.5 | 63.8% | 323.0 | 8787.9 |
| gemini-helium | semantic_gap | 6/6 (100.0%) | 100.0% | 0.0% | 98 | 98.0 | 3.0 | 3.3 | 62158.8 | 62.3% | 121.8 | 6440.1 |

</details>
