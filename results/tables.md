# Benchmark results

```
CPU model      : 13th Gen Intel(R) Core(TM) i5-1345U
Physical cores : 10
Logical CPUs   : 12
RAM            : 15.7 GiB
OS             : Windows-11-10.0.26200-SP0
Python         : 3.14.4
Repetitions    : 5 (median reported)
```

All times are medians in seconds. Speed-up S = T(serial) / T(parallel), efficiency E = S / workers.

## A. Speed-up and efficiency (processes, map, 4 MB chunks)

| Lines | Workers | Time (s) | Speed-up | Efficiency |
|---|---|---|---|---|
| 250,000 | serial | 0.727 | 1.00 | 1.00 |
| 250,000 | 1 | 0.459 | 1.59 | 1.59 |
| 250,000 | 2 | 0.332 | 2.19 | 1.10 |
| 250,000 | 4 | 0.353 | 2.06 | 0.52 |
| 250,000 | 8 | 0.410 | 1.77 | 0.22 |
| 1,000,000 | serial | 2.526 | 1.00 | 1.00 |
| 1,000,000 | 1 | 1.354 | 1.87 | 1.87 |
| 1,000,000 | 2 | 1.104 | 2.29 | 1.14 |
| 1,000,000 | 4 | 1.040 | 2.43 | 0.61 |
| 1,000,000 | 8 | 1.066 | 2.37 | 0.30 |
| 2,000,000 | serial | 5.237 | 1.00 | 1.00 |
| 2,000,000 | 1 | 3.264 | 1.60 | 1.60 |
| 2,000,000 | 2 | 2.475 | 2.12 | 1.06 |
| 2,000,000 | 4 | 2.287 | 2.29 | 0.57 |
| 2,000,000 | 8 | 1.744 | 3.00 | 0.38 |

## B. Chunk size x workers (total time in seconds, 1,000,000 lines)

| Chunk size | 1 worker | 2 workers | 4 workers | 8 workers | 16 workers |
|---|---|---|---|---|---|
| 0.25 MB | 2.019 | 1.396 | 1.307 | 1.448 | 1.108 |
| 1 MB | 1.348 | 0.788 | 0.675 | 0.604 | 0.654 |
| 4 MB | 1.361 | 0.751 | 0.637 | 0.556 | 0.676 |
| 16 MB | 1.271 | 0.791 | 0.648 | 0.749 | 0.839 |

This machine has 10 physical cores; columns above that use more workers than cores.

## C. Pool methods (processes, 1 MB chunks, 1,000,000 lines)

| Method | Workers | Time (s) | Merge (s) |
|---|---|---|---|
| map | 4 | 0.692 | 0.0605 |
| imap_unordered | 4 | 0.629 | 0.0478 |
| map_async | 4 | 0.712 | 0.0619 |

## D. Threads vs processes (map, 4 MB chunks, 1,000,000 lines)

| Workers | Threads (s) | Processes (s) | Speed-up threads | Speed-up processes |
|---|---|---|---|---|
| serial | 2.526 | 2.526 | 1.00 | 1.00 |
| 1 | 2.715 | 1.354 | 0.93 | 1.87 |
| 2 | 3.732 | 1.104 | 0.68 | 2.29 |
| 4 | 3.380 | 1.040 | 0.75 | 2.43 |
| 8 | 3.086 | 1.066 | 0.82 | 2.37 |

## E. Where the time goes (1,000,000 lines, map, 4 MB chunks)

| Version | Total | Start-up | Read | Parse | Transfer/wait | Merge |
|---|---|---|---|---|---|---|
| serial | 2.526 | 0.000 | 0.078 | 2.369 | 0.000 | 0.014 |
| 1 worker | 1.354 | 0.018 | 0.037 | 1.114 | 0.160 | 0.021 |
| 2 workers | 1.104 | 0.029 | 0.024 | 0.860 | 0.153 | 0.020 |
| 4 workers | 1.040 | 0.073 | 0.017 | 0.698 | 0.234 | 0.022 |
| 8 workers | 1.066 | 0.116 | 0.014 | 0.633 | 0.300 | 0.023 |

Read and parse are for the busiest worker (workers run at the same time). Transfer/wait is everything else: sending tasks, returning results, and workers waiting at the end.
