# Access-Log Analytics at Scale with multiprocessing

CSC-334 Parallel and Distributed Computing Lab, Term Project 3 (BCS-8B)

A university web team needs a daily report from millions of access-log lines: the most
requested pages, the error rate per hour, the busiest clients and the slowest endpoints.
This project produces that report serially and in parallel with Python `multiprocessing`,
proves the two reports are identical, and measures where the time goes.

Plain Python 3.10+ with the standard library only. `matplotlib` is needed just for the charts.

## Files

| File | What it does |
|---|---|
| `generate_logs.py` | Makes a realistic log with a fixed seed, including about 0.5% damaged lines |
| `loganalysis.py` | The analysis, shared by both versions: split the file, parse lines, count, merge, report |
| `serial.py` | Serial baseline: one process analyses every chunk in turn |
| `parallel.py` | Parallel version: a `Pool` of worker processes analyses the chunks |
| `verify.py` | Correctness check: parallel report == serial report, nothing lost or counted twice |
| `benchmark.py` | All measurements: speed-up, chunk size x workers, pool methods, threads vs processes, time breakdown |
| `DESIGN_NOTE.md` | One-page design note |
| `CONTRIBUTION_LOG.md` | Who did what (sign before submitting) |
| `VIVA_PREP.md` | Likely viva questions with answers |

## Setup (once)

```
pip install matplotlib
```

## Run (VS Code terminal, inside the project folder)

**1. Make the log** (1,000,000 lines, about 55 MB, seed 334, a few seconds):
```
python generate_logs.py
```
Options: `--lines 2000000`, `--seed 334`, `--out data/access.log`. The same seed always
gives the same file, so the log does not need to be submitted: this command recreates it.

**2. Serial baseline:**
```
python serial.py data/access.log
```

**3. Parallel version:**
```
python parallel.py data/access.log                         # 4 processes, 4 MB chunks, map
python parallel.py data/access.log --workers 8 --chunk-mb 1
python parallel.py data/access.log --method imap_unordered  # or map_async
python parallel.py data/access.log --threads               # threads instead of processes
```

Both write the report to `reports/` as `.json` (exact, used for checking) and `.txt`
(readable), and print a time breakdown, for example:
```
Total 0.944 s  |  split 0.000  startup 0.020  read 0.016  parse 0.871  transfer/wait 0.026  merge 0.008  report 0.004  (14 chunks)
```

**4. Correctness check** (about 30 seconds):
```
python verify.py
```
Expected last line: `Summary: 35 passed, 0 failed`. Saved to `results/verify_log.txt`.

**5. Benchmarks** (about 5–10 minutes; plug in the charger, close other programs):
```
python benchmark.py
```
Writes `results/tables.md`, `results/hardware.txt`, `results/benchmark_raw.csv` and the
charts `speedup.png`, `breakdown.png`, `chunks.png`, `threads_vs_processes.png`, `methods.png`.
`python benchmark.py --quick --reps 1` is a 20-second test that everything works.

## What the report contains

- total, valid and malformed line counts (malformed lines are counted and skipped)
- top 10 pages by number of requests
- top 10 clients by number of requests
- requests, errors (status 400 or higher) and error rate for each hour
- top 10 slowest pages by average response time

## Timing rules

Both versions time the same work: splitting, reading, parsing, merging and building the
report. Generating the log and writing report files are not timed. The parallel version also
counts starting the worker pool, because a real user pays for it. Every benchmark figure is
the median of 5 runs, on one machine, with its hardware in `results/hardware.txt`.
