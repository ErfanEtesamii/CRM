# Load test at production size

Data: 10,000 people, 20,000 deals (2,000 open), 100,000 activities, 3,700 products (`backend/scripts/loadtest.py`, run on a single sandbox core with PostgreSQL 16). Medians of 7 calls, HTTP through the full app stack.

| Screen | Median (s) | Target (s) |
|---|---|---|
| Kanban board, 2,000 open deals | 0.035 | 1.5 |
| Global search (name) | 0.025 | 0.3 |
| Global search (phone) | 0.036 | 0.3 |
| Deal page | 0.017 | 1.0 |
| People list | 0.019 | — |
| My day (owner with 9,109 overdue) | 0.095 | — |
| Report: incoming deals (whole year) | 0.56 | — |
| Report: funnel | 0.03 | — |
| Report: sales by user | 0.02 | — |
| Dashboard, whole-year period (20k deals) | 2.4 | — |

Notes
- My day was 0.98 s before the overdue list was capped at 300 (the screen shows the true total).
- A full analytics rebuild (nightly) takes ~9 s; it is chunked to stay under PostgreSQL's 32,767-parameter limit (a bug found by this test).
- The dashboard for a year-wide period is the slowest screen (rows are aggregated in Python); the default shorter periods are much faster. Moving that aggregation into SQL is the next optimization if users pick year-wide periods often.
- Numbers come from a sandbox, not the production server; repeat `python scripts/loadtest.py` there.
