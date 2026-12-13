# Contribution Log: Project 3, Access-Log Analytics with multiprocessing

Course: CSC-334 Parallel and Distributed Computing Lab (BCS-8B), Instructor: Miss Anum Zehra
Group of three (the lab manual allows teams of 2 to 3; the handout's Partner A / B split is extended to three roles below).

| Role | Name | Registration no. |
|---|---|---|
| Partner A | | |
| Partner B | | |
| Partner C | | |

## Responsibilities

**Partner A: data and baseline.** Log generator (`generate_logs.py`), line parsing and malformed-line handling (`parse_line`), report (`make_report`), serial baseline (`serial.py`), correctness check (`verify.py`).
*Must also explain:* how the parallel version splits and merges the work.

**Partner B: parallel pipeline.** Splitting on line boundaries (`make_chunks`), worker function (`analyse_chunk`), merging (`merge`), parallel version with `Pool`, `map` / `imap_unordered` / `map_async`, and the threads option (`parallel.py`).
*Must also explain:* how the log is generated and how the baseline defines a correct report.

**Partner C: measurement and analysis.** Benchmark harness (`benchmark.py`), time breakdown (read / parse / transfer / merge), chunk-size and worker experiments, threads vs processes, charts, tables, Amdahl analysis.
*Must also explain:* why no line is lost at a chunk boundary, and what each worker sends back.

**Together:** report format and definition of a malformed line (agreed first), timing method, analysis of results, design note, demo rehearsal.

## Log

| Date | Partner | Work done | Hours | Commit / file |
|---|---|---|---|---|
| | A, B, C | Agreed report format, malformed-line rule, timing method | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |

## Sources and adapted ideas

- Python documentation: `multiprocessing` (Pool, map, imap_unordered, map_async), `multiprocessing.pool.ThreadPool`, `collections.Counter`.
- AI assistance (Claude) was used to draft code and documents; all three partners reviewed, ran and can explain every part. *(Keep or edit this line to match your course's policy.)*

## Signatures

We confirm that this log is accurate and that each of us can explain the whole system.

Partner A: ____________________  Date: __________

Partner B: ____________________  Date: __________

Partner C: ____________________  Date: __________
